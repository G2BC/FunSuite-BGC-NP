"""T694 (board decisions 79 and 80, T689 D1 = A): policy P6 as the resistance track's contract, the gene ``self_resistance`` block, the BGC ``resistance_candidates`` block and the exports.

``docs/bgc_annotate.md`` §6.2 P6 and §33.10, ``docs/data_dictionary.md`` §8.B4 and §8.E23-E25. The rows of the resistance track (``bacterial_amr_model_hit`` R1, ``self_resistance_candidate`` R2,
``bgc_colocation``) flag a CLUSTER and sit beside the role. The central guarantee, ``TestNoRowOfTheTrackCanGiveAResistanceRole``, is that none of the three can produce
``role: resistance_immunity``: it is checked on the rows at their strongest hint, on the data (the loader refuses a policies file or class map that would let one) and by mutants of the data and of the
module. Small and fast (AGENTS.md): synthetic rows built through the contract's own model, the twenty-marker synthetic BUSCO genome of the ``self_resistance`` tests for the end-to-end cases, and the
trimmed real report of *A. fumigatus* Af293 chromosome 6 for the real-tree invariant. Nothing runs a tool.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import self_resistance_testkit as kit  # noqa: E402
import test_annotation_context as context_tests  # noqa: E402
from test_annotation_runner import _run  # noqa: E402
from test_annotation_reconcile import ALL_DONE, BGC, RESOURCES, done, ev, gene_of, key, pfam, ref, resources_with  # noqa: E402
from test_annotation_self_resistance import FakeTaxonomy, _gene_view, _matched_candidates, _roles, _rows, _tree, _tool_run  # noqa: E402
from test_annotation_self_resistance_targets import DOMAINS, StandInInterproscan, panel_run  # noqa: E402
from test_annotation_virulence_families import domain  # noqa: E402

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, Annotator, AnnotatorDescription, load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import resistance_block as rb
from funsuite_bgc_np.bgc_annotate import self_resistance as sr
from funsuite_bgc_np.bgc_annotate import self_resistance_panel as sp
from funsuite_bgc_np.bgc_annotate.context_ingest import ContextIngest
from funsuite_bgc_np.bgc_annotate.export import ANNOTATION_FEATURE_COLUMNS, AnnotationFeature
from funsuite_bgc_np.bgc_annotate.reconcile import BgcContext, GeneInput, reconcile
from funsuite_bgc_np.consolidation.models import (
    BGC_ANNOTATION_EXPORT_FIELDS,
    BGC_HOST_LOCALIZATION_EXPORT_FIELDS,
    BGC_RESISTANCE_EXPORT_FIELDS,
    GENE_ANNOTATION_EXPORT_FIELDS,
    RESISTANCE_GENE_EXPORT_FIELDS,
    AnnotationEvidence,
    AnnotationToolRun,
    BgcAnnotationSummary,
    BgcResistanceCandidates,
    GeneAnnotation,
    SelfResistanceAnnotation,
    bgc_annotation_export_facts,
    gene_annotation_export_facts,
    self_resistance_export_facts,
)
from funsuite_bgc_np.final_output import GENE_COLUMNS, bgc_summary_rows, gene_rows

REPO_ROOT = Path(__file__).resolve().parents[1]
POLICIES = (RESOURCES / rc.POLICIES_FILE).read_text(encoding="utf-8")
CLASS_MAP = (RESOURCES / rc.CLASS_MAP_FILE).read_text(encoding="utf-8")
R_TYPES = ("bacterial_amr_model_hit", "self_resistance_candidate", "bgc_colocation")
#: T695's list of sentences no resistance-track output may contain (plus the words T690 refused for the R1 row)
FORBIDDEN = ("resistant to", "antifungal resistance", "confers resistance", "mechanism of action", "resistance gene")
PANEL = sp.load_panel()
INDEX = sp.PanelIndex.of(PANEL)
RUNS = [*ALL_DONE, done("self_resistance")]
NOT_ASSESSABLE_REASON = f"not_assessable: {sr.NOT_ASSESSABLE}: {sr.NOT_ASSESSABLE_SENTENCE}"


@pytest.fixture(scope="session")
def dataset_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The synthetic BUSCO datasets of the ``self_resistance`` tests (the class set and the phylum fallback, twenty markers each), built once."""
    root = tmp_path_factory.mktemp("busco_synthetic_t694")
    kit.write_dataset(root, kit.DATASET, kit.CLASS_TAXID)
    kit.write_dataset(root, kit.FALLBACK, kit.PHYLUM_TAXID)
    return root


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, dataset_root: Path) -> FakeTaxonomy:
    monkeypatch.setenv("FUNSUITE_BUSCO_LINEAGES_DIR", str(dataset_root))
    taxonomy = FakeTaxonomy()
    monkeypatch.setattr(sr.Taxonomy, "open_installed", classmethod(lambda cls: taxonomy))
    return taxonomy


@pytest.fixture
def registry():
    """The annotator registry, emptied for the test and restored after it."""
    saved = dict(ANNOTATORS)
    ANNOTATORS.clear()
    yield ANNOTATORS
    ANNOTATORS.clear()
    ANNOTATORS.update(saved)


def not_assessable_run() -> AnnotationToolRun:
    return AnnotationToolRun(annotator="self_resistance", tool="funsuite", tool_version="1", version_source="live", status="not_requested", reason=NOT_ASSESSABLE_REASON)


# --------------------------------------------------------------------------- the rows


def panel_qualifiers(status: str | None, seq_key: str = "k") -> dict[str, Any]:
    """The qualifiers T693 adds to a candidate row, made by its own functions: ``matched`` (a CYP51 protein), ``no_match``, ``not_read``, or none (a row written before T693)."""
    if status == "matched":
        matches = sp.protein_matches(INDEX, {"interproscan_ingest": {seq_key: [domain("PTHR24304", 5, 80, member="PANTHER", interpro="IPR050529")]}}, seq_key)
        return sp.row_qualifiers(PANEL, matches, seq_key, rows_read=True)
    if status == "no_match":
        return sp.row_qualifiers(PANEL, [], seq_key, rows_read=True)
    if status == "not_read":
        return sp.row_qualifiers(PANEL, None, seq_key, rows_read=False)
    return {}


def r2_row(
    gene: str = "G1",
    *,
    candidate: bool = True,
    marker: str = "1000at147545",
    outside: int | None = None,
    distance: int | None = 1234,
    side: str = "start",
    bgc: str = BGC,
    panel: str | None = "matched",
    level_hint: str | None = None,
    contexts: list[dict[str, Any]] | None = None,
    **extra: Any,
) -> AnnotationEvidence:
    """A ``self_resistance_candidate`` (or ``bgc_colocation``) row as T692 writes it (data dictionary §8.J5) with T693's panel qualifiers."""
    outside = (2 if candidate else 0) if outside is None else outside
    copies = [{"role": "in_bgc", "locus_tag": gene, "bgc_ids": [bgc]}] + [
        {"role": "outside_bgcs", "locus_tag": f"OUT{n}", "scaffold": "S1", "distance_to_row_bgc_bp": 50_000 + n} for n in range(outside)
    ]
    qualifiers: dict[str, Any] = {
        "rule": "two_allele_core_duplication",
        "rule_version": "1",
        "busco_marker": marker,
        "busco_dataset": "eurotiomycetes_odb12.2",
        "genome_copy_count": len(copies),
        "in_bgc_copy_count": 1,
        "out_of_bgc_copy_count": outside,
        "copies": copies,
        "contexts": contexts
        if contexts is not None
        else [{"bgc_id": bgc, "locus_tag": gene, "boundary_distance_bp": distance, "boundary_side": side, "genes_from_boundary": 0, "bgc_gene_count": 3, "in_core_extent": None}],
        **(panel_qualifiers(panel) if candidate else {}),
        **extra,
    }
    return ev(
        "self_resistance",
        "self_resistance_candidate" if candidate else "bgc_colocation",
        marker,
        gene,
        level_hint=level_hint or ("E3" if candidate else "E4"),
        heuristic=True,
        feature_label=f"BUSCO marker {marker}",
        qualifiers=qualifiers,
    )


def amr_row(gene: str = "G1", profile: str = "ABC_efflux", *, level_hint: str = "E5") -> AnnotationEvidence:
    return ev("antismash_harvest", "bacterial_amr_model_hit", profile, gene, level_hint=level_hint, feature_label=f"matches bacterial AMR profile {profile}", qualifiers={"profile": profile, "model_set": "Resfams (bacterial clinical AMR)"})


def block_run(rows, *, runs=None, genes=None, bgcs=None, outside: set[str] = frozenset(), res: rc.Resources | None = None, keys: dict[str, str] | None = None):
    """Reconcile ``rows`` (the genes they name, in one BGC unless ``bgcs`` says otherwise; ``outside`` are genes no BGC lists)."""
    genes = genes or list(dict.fromkeys(row.locus_tag for row in rows if row.locus_tag)) or ["G1"]
    bgcs = bgcs if bgcs is not None else {BGC: [g for g in genes if g not in outside]}
    member_of = {tag: [b for b, tags in bgcs.items() if tag in tags] for tag in genes}
    by_key: dict[str, list[AnnotationEvidence]] = {}
    for row in rows:
        by_key.setdefault(str(row.seq_key), []).append(row)
    return reconcile(
        [GeneInput(tag, None, tuple(sorted(member_of[tag])), (keys or {}).get(tag, key(tag)), None) for tag in genes],
        [BgcContext(bgc_id, tuple(tags)) for bgc_id, tags in bgcs.items()],
        by_key,
        {},
        RUNS if runs is None else runs,
        bgc_searchers={"antismash_harvest", "context_ingest"},
        res=res,
    )


def block_of(result, tag: str = "G1") -> SelfResistanceAnnotation:
    found = gene_of(result, tag).self_resistance
    assert found is not None
    return found


def function_of(result) -> list[dict[str, Any]]:
    """Everything reconciliation decided about the genes but the resistance block itself (the track changes nothing else, not even a summary's text)."""
    return [{k: v for k, v in gene.model_dump(mode="json").items() if k != "self_resistance"} for gene in result.genes]


def strings_of(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings_of(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from strings_of(item)


# --------------------------------------------------------------------------- the policy is data, and its guarantee is checked when it loads


class TestThePolicy:
    def test_p6_states_the_block_as_data_and_the_version_moved(self):
        res = rc.load_resources()
        rule = res.resistance
        assert rule is not None and rule.rule_version == "1" and rule.method == "funsuite-heuristic:resistance-candidates" and rule.annotator == "self_resistance"
        assert dict(rule.max_levels) == {"bacterial_amr_model_hit": "E5", "self_resistance_candidate": "E3", "bgc_colocation": "E4"}
        assert (rule.candidate_type, rule.colocation_type, rule.amr_type, rule.role) == ("self_resistance_candidate", "bgc_colocation", "bacterial_amr_model_hit", "resistance_immunity")
        # the rule names the two sources of such a reference (a MIBiG Resistance/immunity function, a curated Swiss-Prot entry that documents self-protection)
        assert res.policy("P6")["rule"].startswith("resistance_immunity needs a confirmed E1 reference whose own role is resistance: ")
        assert "uniprot:self-protection" in res.policy("P6")["rule"] and "No computational duplication, proximity or AMR-model signal sets this role" in res.policy("P6")["rule"]
        assert tuple(int(part) for part in res.versions["policies"].split(".")) >= (1, 37, 0)  # T694 took 1.37.0
        assert set(res.policies["policies"]) == {f"P{n}" for n in range(1, 21)}

    def test_every_type_of_the_track_is_guarded_capped_and_named_by_no_class(self):
        res = rc.load_resources()
        never = set(res.policies["never_informs_level"]["feature_types"])
        caps = {cap["feature_type"]: cap["max"] for cap in res.policies["caps"] if cap.get("feature_type") in R_TYPES and not cap.get("qualifier")}
        assert set(R_TYPES) <= never and caps == {"bacterial_amr_model_hit": "E5", "self_resistance_candidate": "E3", "bgc_colocation": "E4"}
        assert not [t for t in R_TYPES if t in CLASS_MAP]
        assert rc._class_feature_types(res.classes).isdisjoint(R_TYPES)

    @pytest.mark.parametrize(
        "old, new, says",
        [
            ("    - self_resistance_candidate\n", "", "self_resistance_candidate is not in never_informs_level"),
            ("    - bgc_colocation\n", "", "bgc_colocation is not in never_informs_level"),
            ("    - bacterial_amr_model_hit\n", "", "bacterial_amr_model_hit is not in never_informs_level"),
            ("  - {policy: P6, feature_type: self_resistance_candidate, max: E3}\n", "", "self_resistance_candidate has no cap"),
            ("  - {policy: P6, feature_type: self_resistance_candidate, max: E3}\n", "  - {policy: P6, feature_type: self_resistance_candidate, max: E1}\n", "self_resistance_candidate has no cap"),
            ("  - {policy: P15, feature_type: bacterial_amr_model_hit, max: E5}\n", "", "bacterial_amr_model_hit has no cap"),
            ("      candidate_type: self_resistance_candidate\n", "      candidate_type: bgc_colocation\n", "the three types, once each"),
            ("        bgc_colocation: E4\n", "        bgc_colocation: E9\n", "no evidence level"),
            ("      panel_statuses: [matched, no_match, not_read]\n", "      panel_statuses: [matched, no_match]\n", "three panel statuses"),
            ("      method: funsuite-heuristic:resistance-candidates\n", "      method: upstream:resistance@1\n", "funsuite-heuristic"),
            ("      not_assessable_prefix: \"not_assessable: \"\n", "      not_assessable_prefix: \"nothing: \"\n", "starts with not_assessable"),
        ],
    )
    def test_a_policy_that_lets_a_row_of_the_track_raise_a_level_or_breaks_its_own_rules_is_refused(self, old, new, says):
        assert POLICIES.count(old) == 1, old
        with pytest.raises(rc.ReconciliationResourceError, match=says):
            resources_with(policies=POLICIES.replace(old, new))

    @pytest.mark.parametrize("feature_type", R_TYPES)
    def test_a_class_of_the_map_that_names_a_row_of_the_track_is_refused(self, feature_type):
        old = "        feature: [{type: starship_captain}]\n"
        assert CLASS_MAP.count(old) == 1
        with pytest.raises(rc.ReconciliationResourceError, match=f"a class of the class map names {feature_type}"):
            resources_with(class_map=CLASS_MAP.replace(old, f"        feature: [{{type: starship_captain}}, {{type: {feature_type}}}]\n"))

    def test_the_reference_feature_type_may_not_be_one_of_the_track(self):
        rule = rc.load_resources().policies["policies"]["P6"]
        res = rc.load_resources()
        with pytest.raises(rb.ResistanceRuleError, match="is the feature type of P1's reference votes"):
            rb.parse_rule(
                rule,
                feature_types=rc.vocabulary().feature_types,
                annotators=rc.vocabulary().annotators,
                roles=rc.vocabulary().roles,
                never_informs_level=res.policies["never_informs_level"]["feature_types"],
                caps=res.policies["caps"],
                class_feature_types=(),
                reference_feature_type="bgc_colocation",
            )


# --------------------------------------------------------------------------- the central guarantee


def contract_rows(gene: str, level: str) -> list[AnnotationEvidence]:
    """Every row of the track at ``level`` as a hint (the strongest a row can claim is E1), with the qualifiers an E1 reference would carry and a resistance word everywhere a row can hold one."""
    adversarial = {"e1_candidate": True, "experimental": True, "experimental_activity": True, "mibig_category": ["Resistance/immunity"], "function": "resistance", "database": "MIBiG", "ec": ["1.14.14.1"]}
    # T826: the candidate's documented-target panel did NOT match (a candidate whose panel matched gives the role: TestACandidateWithAMatchedPanelGivesTheRole); nothing else of the track ever does
    return [
        r2_row(gene, candidate=True, level_hint=level, panel="no_match", **adversarial),
        r2_row(gene, candidate=False, level_hint=level, **adversarial),
        amr_row(gene, level_hint=level),
        ev("antismash_harvest", "bacterial_amr_model_hit", "msbA", gene, level_hint=level, qualifiers={**adversarial, "profile": "msbA"}),
    ]


def check_contract(res: rc.Resources, *, gene_rows_: tuple[str, ...] = ("pfam", "ref", "bare")) -> None:
    """Assert the guarantee for ``res``: with the rows of the track on a gene -- bare, with a P450 domain, with a (non-resistance) reference -- at every hint, the gene's role, class, reaction class, EC and
    level are what they are without the rows, and no gene of any run has the role. Raises ``AssertionError`` when the resources let one of them move."""
    bases = {
        "bare": [],
        "pfam": [pfam("PF00067")],
        "ref": [ref(database="Swiss-Prot Fungi", accession="P00002", ec=["1.14.14.1"])],
    }
    for name in gene_rows_:
        base = bases[name]
        without = block_run(base, genes=["G1"], res=res)
        for level in ("E1", "E2", "E3", "E4", "E5"):
            with_rows = block_run([*base, *contract_rows("G1", level)], res=res)
            gene = gene_of(with_rows)
            assert gene.role != "resistance_immunity", f"{name}/{level}: a row of the resistance track gave the role resistance_immunity"
            before = gene_of(without)
            assert (gene.role, gene.protein_class, gene.reaction_class, gene.ec, gene.level) == (before.role, before.protein_class, before.reaction_class, before.ec, before.level), f"{name}/{level}"
            assert not [g for g in with_rows.genes if g.role == "resistance_immunity"]


class TestNoRowOfTheTrackCanGiveAResistanceRole:
    """Card T694 item 4, the central guarantee of the R-track: this must fail loudly if a future change breaks it."""

    def test_no_row_of_the_three_types_gives_the_role_or_moves_a_level_at_any_hint_alone_or_beside_other_evidence(self):
        check_contract(rc.load_resources())

    def test_the_harness_can_see_the_role_a_confirmed_e1_reference_does_give(self):
        resistance = ref(database="MIBiG", accession="BGC1:R", category=["Resistance/immunity"])
        confirmed = gene_of(block_run([pfam("PF07690"), resistance]))
        assert confirmed.role == "resistance_immunity" and confirmed.level == "E1"
        # and the rows of the track beside that reference change neither
        beside = gene_of(block_run([pfam("PF07690"), resistance, *contract_rows("G1", "E1")]))
        assert (beside.role, beside.level, beside.reaction_class) == (confirmed.role, confirmed.level, confirmed.reaction_class)

    def test_the_rows_of_the_track_are_in_no_evidence_id_of_the_gene_and_no_flag_conflict_or_summary_changes(self):
        base = [pfam("PF00067")]
        without = block_run(base)
        with_rows = block_run([*base, *contract_rows("G1", "E1")])
        assert function_of(with_rows) == function_of(without)
        cited = {i for g in with_rows.genes for i in g.evidence_ids}
        assert not cited & {row.evidence_id for row in contract_rows("G1", "E1")}

    @pytest.mark.parametrize(
        "name, mutate",
        [
            ("a type taken out of never_informs_level", lambda text: text.replace("    - bgc_colocation\n", "", 1)),
            ("the candidate type taken out of never_informs_level", lambda text: text.replace("    - self_resistance_candidate\n", "", 1)),
            (
                "the AMR type taken out of never_informs_level and of the caps",
                lambda text: text.replace("    - bacterial_amr_model_hit\n", "", 1).replace("  - {policy: P15, feature_type: bacterial_amr_model_hit, max: E5}\n", "", 1),
            ),
            ("the candidate type's cap raised and the guard removed", lambda text: text.replace("    - self_resistance_candidate\n", "", 1).replace("feature_type: self_resistance_candidate, max: E3", "feature_type: self_resistance_candidate, max: E1", 1)),
        ],
    )
    def test_the_contract_test_fails_loudly_on_a_mutant_of_the_data_that_the_loader_is_made_blind_to(self, name, mutate, monkeypatch):
        """The loader refuses these (above). With its guard disarmed, so that the mutated data loads, the behaviour test itself must catch the change: a level moves."""
        real = rb.parse_rule

        def blind(policy, **kwargs):
            return real(policy, **{**kwargs, "never_informs_level": R_TYPES, "caps": [{"feature_type": t, "max": "E5"} for t in R_TYPES], "class_feature_types": (), "reference_feature_type": ""})

        monkeypatch.setattr(rb, "parse_rule", blind)
        mutated = resources_with(policies=mutate(POLICIES))
        with pytest.raises(AssertionError):
            check_contract(mutated)

    def test_the_guard_list_and_the_cap_each_hold_an_amr_row_at_e5_alone_so_either_missing_is_not_enough_to_move_a_level(self, monkeypatch):
        """Defence in depth: with the loader blind, the AMR type out of never_informs_level is still capped at E5, which informs no level."""
        real = rb.parse_rule
        monkeypatch.setattr(rb, "parse_rule", lambda policy, **kwargs: real(policy, **{**kwargs, "never_informs_level": R_TYPES, "caps": [{"feature_type": t, "max": "E5"} for t in R_TYPES], "class_feature_types": ()}))
        check_contract(resources_with(policies=POLICIES.replace("    - bacterial_amr_model_hit\n", "", 1)))

    def test_the_contract_test_fails_loudly_on_a_class_that_names_a_row_of_the_track(self, monkeypatch):
        """A class of the map that matches a candidate row and gives a role, with the loader's guard disarmed: the role appears and the contract test says so."""
        monkeypatch.setattr(rb, "parse_rule", lambda policy, **kwargs: rc.load_resources().resistance)
        extra = (
            "  - id: resistance_probe_class\n    label: probe\n    role: resistance_immunity\n    product_name: null\n    enzyme: true\n    match:\n      any:\n"
            "        feature: [{type: self_resistance_candidate}]\n"
        )
        # the probe class is appended to the map (the lowest precedence); the loader's other checks pass. The row must also inform a level for a class to match it, so the guard list and the cap of
        # the type are taken away too: three defences, each of which the loader checks, and the behaviour test sees the role when they are all gone
        policies = POLICIES.replace("    - self_resistance_candidate\n", "", 1).replace("  - {policy: P6, feature_type: self_resistance_candidate, max: E3}\n", "", 1)
        mutated = resources_with(policies=policies, class_map=CLASS_MAP.rstrip("\n") + "\n" + extra)
        with pytest.raises(AssertionError, match="gave the role resistance_immunity"):
            check_contract(mutated)

    def test_a_disarmed_guard_with_good_data_still_passes_so_the_failures_above_come_from_the_mutant(self, monkeypatch):
        real = rb.parse_rule
        monkeypatch.setattr(rb, "parse_rule", lambda policy, **kwargs: real(policy, **kwargs))
        check_contract(resources_with())


# --------------------------------------------------------------------------- the blocks


class TestACandidate:
    def test_a_two_allele_candidate_is_in_the_bgc_block_with_its_counts_and_boundary_distance_and_the_role_is_unchanged(self):
        base = [pfam("PF00067")]
        without = block_run(base)
        result = block_run([*base, r2_row(panel="no_match")], runs=RUNS)
        assert function_of(result) == function_of(without)
        (bgc,) = result.bgcs
        block = bgc.resistance_candidates
        assert block is not None and (block.status, block.candidate_count, block.colocated_gene_count) == ("assessed", 1, 0)
        (c,) = block.candidates
        assert (c.locus_tag, c.busco_model, c.busco_dataset, c.level) == ("G1", "1000at147545", "eurotiomycetes_odb12.2", "E3")
        assert (c.copies_total, c.copies_in_bgc, c.copies_outside_bgc, c.outside_copy_locus_tags) == (3, 1, 2, ["OUT0", "OUT1"])
        assert (c.nearest_boundary_distance, c.boundary_side, c.genes_from_boundary, c.in_core_extent) == (1234, "start", 0, None)
        assert (c.target_panel_status, c.predicted_target) == ("no_match", None)
        gene = block_of(result)
        assert (gene.candidate, gene.busco_model, gene.copies_total, gene.copies_outside_bgc, gene.nearest_boundary_distance, gene.target_family) == (True, "1000at147545", 3, 2, 1234, None)
        assert gene.evidence_ids == sorted({e.evidence_id for e in [r2_row(panel="no_match")]})
        assert gene_of(result).role == gene_of(without).role and gene_of(result).level == gene_of(without).level == "E3"
        assert "BGC_001" in gene.summary and "flags the cluster and sets no role, level or class (P6)" in gene.summary and block.summary.startswith("Self-resistance candidates of")

    def test_a_hint_above_the_ceiling_never_shows_and_a_colocation_is_not_a_candidate(self):
        result = block_run([r2_row(level_hint="E1"), r2_row("G2", candidate=False, level_hint="E1", marker="1001at147545")], genes=["G1", "G2"])
        (bgc,) = result.bgcs
        assert [c.level for c in bgc.resistance_candidates.candidates] == ["E3"]
        assert (bgc.resistance_candidates.candidate_count, bgc.resistance_candidates.colocated_gene_count) == (1, 1)
        g2 = block_of(result, "G2")
        assert (g2.candidate, g2.copies_outside_bgc, g2.target_family, g2.target_panel_status) == (False, 0, None, None)
        assert "never a candidate and never a role" in g2.summary

    def test_assessed_with_no_candidate_is_told_apart_from_not_recorded(self):
        pure = block_run([pfam("PF00067")], runs=RUNS)
        assert pure.bgcs[0].resistance_candidates.status == "assessed" and pure.bgcs[0].resistance_candidates.candidate_count == 0
        assert "none among the 1 gene(s) tested" in pure.bgcs[0].resistance_candidates.summary
        assert gene_of(pure).self_resistance is None  # an assessed gene with no row has no block: the BGC's block says that the test ran
        for runs in (ALL_DONE, [*ALL_DONE, AnnotationToolRun(annotator="self_resistance", tool="funsuite", status="failed", reason="boom")]):
            not_recorded = block_run([pfam("PF00067"), r2_row()], runs=runs)
            assert not_recorded.bgcs[0].resistance_candidates is None and gene_of(not_recorded).self_resistance is None, "an annotator that did not finish leaves the block unrecorded"
            assert "resistance" not in not_recorded.summary or not_recorded.summary["resistance"]["status"] == "not_recorded"

    def test_a_gene_of_two_bgcs_has_its_own_distance_in_each_and_the_nearest_on_the_gene(self):
        contexts = [
            {"bgc_id": "BGC_A", "locus_tag": "G1", "boundary_distance_bp": 100, "boundary_side": "end", "genes_from_boundary": 2, "in_core_extent": True},
            {"bgc_id": "BGC_B", "locus_tag": "G1", "boundary_distance_bp": 40, "boundary_side": "start", "genes_from_boundary": 0, "in_core_extent": False},
        ]
        result = block_run([r2_row(contexts=contexts)], bgcs={"BGC_A": ["G1"], "BGC_B": ["G1"]})
        by_bgc = {b.bgc_id: b.resistance_candidates.candidates[0] for b in result.bgcs}
        assert (by_bgc["BGC_A"].nearest_boundary_distance, by_bgc["BGC_A"].boundary_side, by_bgc["BGC_A"].in_core_extent) == (100, "end", True)
        assert (by_bgc["BGC_B"].nearest_boundary_distance, by_bgc["BGC_B"].boundary_side, by_bgc["BGC_B"].in_core_extent) == (40, "start", False)
        assert block_of(result).nearest_boundary_distance == 40
        assert block_of(result).in_core_extent is False, "the gene's block carries the core position of the nearest context, lifted and not recomputed (T718 item 3)"

    def test_a_gene_outside_the_core_extent_is_the_same_candidate_at_the_same_level(self):
        inside = block_run([r2_row(contexts=[{"bgc_id": BGC, "locus_tag": "G1", "boundary_distance_bp": 100, "boundary_side": "end", "genes_from_boundary": 2, "in_core_extent": True}])])
        outside = block_run([r2_row(contexts=[{"bgc_id": BGC, "locus_tag": "G1", "boundary_distance_bp": 26400, "boundary_side": "end", "genes_from_boundary": 9, "in_core_extent": False}])])
        unknown = block_run([r2_row(contexts=[{"bgc_id": BGC, "locus_tag": "G1", "boundary_distance_bp": 100, "boundary_side": "end", "genes_from_boundary": 2, "in_core_extent": None}])])
        shown = [(block_of(r).in_core_extent, r.bgcs[0].resistance_candidates.candidates[0].in_core_extent, r.bgcs[0].resistance_candidates.candidates[0].level, block_of(r).candidate) for r in (inside, outside, unknown)]
        assert shown == [(True, True, "E3", True), (False, False, "E3", True), (None, None, "E3", True)], "a gene outside the core is a candidate at E3 like one inside; no core recorded is null, never outside"
        assert gene_of(inside).role == gene_of(outside).role and gene_of(inside).level == gene_of(outside).level

    def test_a_row_whose_contexts_do_not_list_the_gene_gives_the_gene_nothing_and_no_distance_is_invented(self):
        row = r2_row("G1", contexts=[{"bgc_id": BGC, "locus_tag": "OTHER", "boundary_distance_bp": 5, "boundary_side": "start", "genes_from_boundary": 0, "in_core_extent": None}])
        result = block_run([row], keys={"G1": row.seq_key})
        assert result.bgcs[0].resistance_candidates.candidate_count == 0 and gene_of(result).self_resistance is None

    def test_a_boundary_distance_the_row_does_not_record_stays_null_never_zero(self):
        result = block_run([r2_row(distance=None)])
        assert result.bgcs[0].resistance_candidates.candidates[0].nearest_boundary_distance is None and block_of(result).nearest_boundary_distance is None


class TestThePanel:
    def test_a_matched_family_says_its_gene_takes_the_role_and_an_unmatched_candidate_says_it_sets_none(self):
        """T827: since T826 a candidate whose protein belongs to a documented target family also gives its gene the role resistance_immunity, so the sentences no longer say that no candidate sets a role."""
        matched = block_run([r2_row(panel="matched")])
        gene, cluster = block_of(matched), matched.bgcs[0].resistance_candidates
        assert "sets no level or class; its documented target family also gives the gene the role resistance / immunity" in gene.summary and "sets no role" not in gene.summary
        assert "a candidate with a documented target family also gives its gene the role resistance / immunity" in cluster.summary and "set no role" not in cluster.summary
        assert "sets no role" not in sp.PANEL_CLAIM and "rests on the family, not on this cluster's product" in sp.PANEL_CLAIM and sp.RULE_VERSION == "2"
        unmatched = block_run([r2_row(panel="no_match")])
        assert "flags the cluster and sets no role, level or class (P6)" in block_of(unmatched).summary
        assert "They flag the cluster and set no role, level or class of any gene" in unmatched.bgcs[0].resistance_candidates.summary

    def test_a_matched_family_is_lifted_verbatim_with_its_evidence_type_beside_it(self):
        row = r2_row(panel="matched")
        result = block_run([row])
        (c,) = result.bgcs[0].resistance_candidates.candidates
        assert c.target_panel_status == "matched" and c.predicted_target is not None
        q = row.qualifiers
        target = c.predicted_target
        assert target.claim == q["target_panel_claim"] == sp.PANEL_CLAIM
        assert (target.panel_version, target.panel_sha256, target.panel_rule_version) == (q["target_panel_version"], q["target_panel_sha256"], q["target_panel_rule_version"])
        (family,) = target.families
        (match,) = q["target_matches"]
        assert family.family == match["target_family"] == "CYP51/ERG11" and family.family_id == match["target_family_id"] and family.enzyme == match["target_enzyme"] and family.ec == match["target_ec"]
        for name in ("documented_compounds", "documented_species", "evidence_type", "evidence_types", "documented_words", "match_basis", "references", "documented_cases"):
            assert json.loads(json.dumps(getattr(family, name), default=lambda m: m.model_dump(mode="json"))) == match[name], name
        assert family.evidence_type == "experimental_self_resistance" and family.evidence_types == ["experimental_self_resistance", "inferred_from_cluster_content"]
        assert family.documented_words.startswith("A configuration documented elsewhere") and "does not say that the product of this cluster acts on CYP51/ERG11" in family.documented_words
        assert {case.evidence_type for case in family.documented_cases} == {"experimental_self_resistance", "inferred_from_cluster_content"}
        gene = block_of(result)
        assert (gene.target_family, gene.target_panel_status) == ("CYP51/ERG11", "matched")
        assert "configuration documented elsewhere (not this cluster's mode of action)" in gene.summary and "configuration documented elsewhere" in result.bgcs[0].resistance_candidates.summary

    def test_no_match_and_not_read_are_two_statements_and_neither_has_a_target(self):
        for status in ("no_match", "not_read"):
            result = block_run([r2_row(panel=status)])
            (c,) = result.bgcs[0].resistance_candidates.candidates
            assert (c.target_panel_status, c.predicted_target) == (status, None)
            gene = block_of(result)
            assert (gene.target_panel_status, gene.target_family) == (status, None)

    def test_a_row_written_before_the_panel_has_no_status_and_no_family_is_inferred_from_the_marker(self):
        result = block_run([r2_row(panel=None, marker="1000at147545", orthodb_group_description="Lanosterol 14-alpha demethylase")])
        (c,) = result.bgcs[0].resistance_candidates.candidates
        assert (c.target_panel_status, c.predicted_target) == (None, None) and block_of(result).target_family is None

    def test_the_panel_interprets_a_candidate_only_a_colocation_carries_no_status(self):
        result = block_run([r2_row(candidate=False, panel="matched")])
        gene = block_of(result)
        assert gene.candidate is False and gene.target_panel_status is None and gene.target_family is None

    def test_a_panel_record_the_contract_does_not_know_is_a_loud_error_not_a_silent_drop(self):
        row = r2_row(panel="matched")
        q = dict(row.qualifiers)
        q["target_matches"] = [{**q["target_matches"][0], "a_new_field": 1}]
        bad = ev("self_resistance", "self_resistance_candidate", "1000at147545", "G1", heuristic=True, qualifiers=q)
        with pytest.raises(Exception, match="a_new_field|Extra inputs"):
            block_run([bad])


class TestNotAssessable:
    def test_a_step_0_single_sequence_input_is_undefined_not_negative_in_the_bgc_and_in_the_genes(self):
        result = block_run([pfam("PF00067"), pfam("PF00067", "G2")], genes=["G1", "G2", "OUT"], bgcs={BGC: ["G1", "G2"]}, runs=[*ALL_DONE, not_assessable_run()])
        (bgc,) = result.bgcs
        block = bgc.resistance_candidates
        assert block is not None and block.status == "not_assessable" and block.not_assessable_reason == "single_sequence_input"
        assert block.candidates == [] and block.candidate_count == 0 and block.colocated_gene_count == 0
        assert block.reason == sr.NOT_ASSESSABLE_SENTENCE and "Undefined is not negative" in block.summary and "none among" not in block.summary
        for tag in ("G1", "G2"):
            gene = block_of(result, tag)
            assert (gene.candidate, gene.not_assessable_reason, gene.busco_model, gene.copies_total) == (None, "single_sequence_input", None, None)
            assert "undefined, not negative" in gene.summary
        assert gene_of(result, "OUT").self_resistance is None  # the test concerns the genes of BGCs
        assert result.summary["resistance"]["status"] == "not_assessable" and result.summary["resistance"]["not_assessable_reason"] == "single_sequence_input"
        assert function_of(result) == function_of(block_run([pfam("PF00067"), pfam("PF00067", "G2")], genes=["G1", "G2", "OUT"], bgcs={BGC: ["G1", "G2"]}, runs=ALL_DONE))

    def test_a_reason_without_the_word_or_for_another_status_is_not_a_state(self):
        for status, reason in (("not_requested", "an opt-in tool left off"), ("failed", NOT_ASSESSABLE_REASON), ("not_requested", "not_assessable: ")):
            run = AnnotationToolRun(annotator="self_resistance", tool="funsuite", tool_version="1", version_source="live", status=status, reason=reason)
            assert rb.run_state(rc.load_resources().resistance, [run]) is None, (status, reason)


class TestTheBacterialAmrProfile:
    def test_the_gene_records_the_profile_in_the_words_of_t690_and_nothing_else_changes(self):
        base = [pfam("PF00067")]
        without = block_run(base, runs=ALL_DONE)
        result = block_run([*base, amr_row()], runs=ALL_DONE)
        assert function_of(result) == function_of(without)
        gene = block_of(result)
        assert (gene.candidate, gene.bacterial_amr_profile, gene.busco_model) == (None, "ABC_efflux", None)
        assert "matches bacterial AMR profile ABC_efflux" in gene.summary and "informs no level and sets no role (R1, P6)" in gene.summary
        assert gene.evidence_ids == [amr_row().evidence_id]
        assert result.bgcs[0].resistance_candidates is None  # R1 is no candidate and the test was not run in this run

    def test_a_candidate_with_a_profile_carries_both_sentences_and_both_rows(self):
        result = block_run([r2_row(panel="no_match"), amr_row()])
        gene = block_of(result)
        assert gene.candidate is True and gene.bacterial_amr_profile == "ABC_efflux" and len(gene.evidence_ids) == 2
        assert gene.summary.index("Duplicated conserved gene") < gene.summary.index("matches bacterial AMR profile")


class TestNoSentenceSaysTheForbiddenThings:
    def test_every_string_the_blocks_write_is_free_of_the_words_t695_refuses(self):
        scenarios = [
            block_run([r2_row(panel="matched"), amr_row()]),
            block_run([r2_row(candidate=False)]),
            block_run([r2_row(panel="not_read")]),
            block_run([pfam("PF00067")], runs=[*ALL_DONE, not_assessable_run()]),
        ]
        seen = 0
        for result in scenarios:
            blocks = [g.self_resistance.model_dump(mode="json") for g in result.genes if g.self_resistance] + [b.resistance_candidates.model_dump(mode="json") for b in result.bgcs if b.resistance_candidates]
            for text in strings_of(blocks):
                seen += 1
                assert not [w for w in FORBIDDEN if w in text.casefold()], text
        assert seen > 60


# --------------------------------------------------------------------------- the track changes nothing of the function


class TestTheTrackChangesNothingOfTheFunction:
    @pytest.mark.parametrize("runs", ["assessed", "not_recorded", "not_assessable"])
    def test_every_field_of_the_function_is_what_it_is_without_the_rows(self, runs):
        run_set = {"assessed": RUNS, "not_recorded": ALL_DONE, "not_assessable": [*ALL_DONE, not_assessable_run()]}[runs]
        function = [pfam("PF00067", "G1"), ref("G2", database="Swiss-Prot Fungi", accession="P00003", ec=["1.14.14.1"]), pfam("PF07690", "G3")]
        track = [r2_row("G1", panel="no_match"), r2_row("G2", candidate=False, marker="1001at147545"), amr_row("G3"), amr_row("G1", "msbA")]  # T826: a matched panel would give G1 a role
        genes = ["G1", "G2", "G3", "G4"]
        without = block_run(function, genes=genes, runs=run_set)
        with_rows = block_run([*function, *track], genes=genes, runs=run_set)
        assert function_of(with_rows) == function_of(without)
        for a, b in zip(without.bgcs, with_rows.bgcs, strict=True):
            da, db = a.model_dump(mode="json"), b.model_dump(mode="json")
            da.pop("resistance_candidates"), db.pop("resistance_candidates")
            assert da == db
        a, b = dict(without.summary), dict(with_rows.summary)
        a.pop("resistance", None), b.pop("resistance", None)
        assert a == b

    def test_the_reconciliation_version_follows_the_policy(self):
        assert rc.reconciliation_version(rc.load_resources(), rc.thresholds()) != rc.reconciliation_version(resources_with(policies=POLICIES.replace('rule_version: "1"\n      method: funsuite-heuristic:resistance-candidates', 'rule_version: "2"\n      method: funsuite-heuristic:resistance-candidates')), rc.thresholds())


# --------------------------------------------------------------------------- the run summary


class TestTheRunSummary:
    def test_it_counts_the_blocks_and_states_the_contract_as_applied(self):
        result = block_run([r2_row("G1", panel="matched"), r2_row("G2", panel="no_match", marker="1002at147545"), r2_row("G3", candidate=False, marker="1001at147545"), amr_row("G1")], genes=["G1", "G2", "G3", "G4"])
        summary = result.summary["resistance"]
        assert summary["status"] == "assessed" and summary["policy"] == "P6" and summary["rule_version"] == "1" and summary["annotator"] == {"name": "self_resistance", "state": "ran", "reasons": []}
        assert (summary["candidate_genes"], summary["colocated_genes"], summary["bgcs_with_block"], summary["bgcs_with_candidates"], summary["genes_with_bacterial_amr_profile"]) == (2, 1, 1, 1, 1)
        assert summary["candidates_by_target_panel_status"] == {"matched": 1, "no_match": 1, "not_read": 0, "not_recorded": 0}
        contract = summary["contract"]
        assert contract["role_guarded"] == "resistance_immunity" and set(contract["types"]) == set(R_TYPES)
        assert all(t["never_informs_level"] and t["capped_at"] and not t["named_by_a_class"] for t in contract["types"].values())
        assert contract["types"]["bgc_colocation"]["capped_at"] == "E4"

    def test_a_run_whose_annotator_did_not_finish_is_not_recorded_and_says_why(self):
        failed = AnnotationToolRun(annotator="self_resistance", tool="funsuite", status="failed", reason="the BUSCO dataset is not installed")
        summary = block_run([pfam("PF00067")], runs=[*ALL_DONE, failed]).summary["resistance"]
        assert summary["status"] == "not_recorded" and summary["annotator"] == {"name": "self_resistance", "state": "failed", "reasons": ["the BUSCO dataset is not installed"]}
        assert block_run([pfam("PF00067")], runs=ALL_DONE).summary["resistance"]["annotator"]["state"] == "not_in_run"


# --------------------------------------------------------------------------- the decision of 2026-11-05: antiSMASH's generic rows for a Resfams hit


class TestTheResfamsGenericRowsAreCappedAtE5:
    def test_the_loader_holds_both_rows_at_e5_and_refuses_a_policy_that_takes_the_cap_away(self):
        res = rc.load_resources()
        for probe in rc._RESFAMS_GENERIC_ROWS:
            assert rc._apply_caps("E3", probe, res)[0] == "E5", probe.feature_type
        for old in (
            "  - {policy: P15, feature_type: antismash_gene_function, qualifier: {genefunctions_tool: [resist]}, max: E5}\n",
            "  - {policy: P15, feature_type: antismash_gene_kind, feature_ids: [resistance], max: E5}\n",
        ):
            assert POLICIES.count(old) == 1
            with pytest.raises(rc.ReconciliationResourceError, match="no longer hold antiSMASH's generic row of a Resfams hit"):
                resources_with(policies=POLICIES.replace(old, ""))

    def test_a_gene_whose_only_evidence_is_a_resfams_hit_is_e5_and_other_function_rows_keep_their_e4(self):
        resist = ev("antismash_harvest", "antismash_gene_function", "ABC_efflux", level_hint="E4", qualifiers={"genefunctions_tool": "resist", "function": "resistance"})
        kind = ev("antismash_harvest", "antismash_gene_kind", "resistance", level_hint="E4")
        for rows in ([resist], [kind], [resist, kind]):
            gene = gene_of(block_run(rows))
            assert (gene.role, gene.level) == ("unknown", "E5")
        extras = ev("antismash_harvest", "antismash_gene_function", "x", level_hint="E4", qualifiers={"genefunctions_tool": "extras"})
        transport = ev("antismash_harvest", "antismash_gene_kind", "transport", level_hint="E4")
        assert gene_of(block_run([extras])).level == "E4" and gene_of(block_run([transport])).level == "E4"

    def test_it_moves_no_gene_that_has_other_evidence(self):
        resist = ev("antismash_harvest", "antismash_gene_function", "ABC_efflux", level_hint="E4", qualifiers={"genefunctions_tool": "resist", "function": "resistance"})
        kind = ev("antismash_harvest", "antismash_gene_kind", "resistance", level_hint="E4")
        for others in ([pfam("PF07690")], [pfam("PF00067")], [ref(database="Swiss-Prot Fungi", accession="P00009", ec=["1.14.14.1"])]):
            with_rows, without = block_run([*others, resist, kind]), block_run(others)
            assert function_of(with_rows)[0]["level"] == function_of(without)[0]["level"] and gene_of(with_rows).role == gene_of(without).role

    def test_a_resfams_row_informs_no_level_while_the_other_function_rows_still_do(self):
        res, values = rc.load_resources(), rc.thresholds()
        resist = rc.Row.of(ev("antismash_harvest", "antismash_gene_function", "ABC_efflux", level_hint="E4", qualifiers={"genefunctions_tool": "resist"}))
        kind = rc.Row.of(ev("antismash_harvest", "antismash_gene_kind", "resistance", level_hint="E4"))
        extras = rc.Row.of(ev("antismash_harvest", "antismash_gene_function", "x", level_hint="E4", qualifiers={"genefunctions_tool": "extras"}))
        for row in (resist, kind):
            level, capped = rc.row_level(row, res, values)
            assert (level, rc.informs_level(row, level, res), "P15" in capped) == ("E5", False, True), row.feature_type
        level, capped = rc.row_level(extras, res, values)
        assert (level, rc.informs_level(extras, level, res)) == ("E4", True)


# --------------------------------------------------------------------------- the contract (the four places) and the exports


class TestTheContract:
    def test_the_models_refuse_what_the_track_cannot_say(self):
        base = {"summary": "s", "rule_version": "1", "method": "funsuite-heuristic:resistance-candidates"}
        SelfResistanceAnnotation(bacterial_amr_profile="ABC_efflux", **base)  # an R1 hit alone is a block
        for bad, says in (
            ({}, "says nothing"),
            ({"candidate": True}, "names its BUSCO model"),
            ({"candidate": True, "busco_model": "m", "copies_total": 2, "copies_outside_bgc": 0}, "second allele"),
            ({"candidate": True, "busco_model": "m", "copies_total": 1, "copies_outside_bgc": 2}, "part of copies_total"),
            ({"busco_model": "m", "bacterial_amr_profile": "x"}, "no R2 row carries"),
            ({"candidate": True, "busco_model": "m", "copies_total": 2, "copies_outside_bgc": 1, "target_family": "x"}, "exactly when the panel matched"),
            ({"candidate": False, "busco_model": "m", "copies_total": 2, "copies_outside_bgc": 0, "target_panel_status": "no_match"}, "interprets a candidate"),
            ({"not_assessable_reason": "single_sequence_input", "candidate": True, "busco_model": "m", "copies_total": 2, "copies_outside_bgc": 1}, "no R2 row"),
            ({"bacterial_amr_profile": "x", "evidence_ids": ["b" * 20, "a" * 20]}, "sorted"),
            ({"bacterial_amr_profile": "x", "method": "upstream:tool@1"}, "funsuite-heuristic"),
            ({"bacterial_amr_profile": "x", "summary": ""}, "template text"),
        ):
            with pytest.raises(ValueError, match=says):
                SelfResistanceAnnotation(**{**base, **bad})
        common = {"summary": "s", "rule_version": "1", "method": "funsuite-heuristic:resistance-candidates"}
        BgcResistanceCandidates(status="assessed", candidate_count=0, **common)
        for bad, says in (
            ({"status": "assessed", "candidate_count": 1}, "number of candidates"),
            ({"status": "not_assessable", "candidate_count": 0}, "says why"),
            ({"status": "not_assessable", "candidate_count": 0, "not_assessable_reason": "x", "reason": "y", "colocated_gene_count": 1}, "no candidate and no co-location"),
            ({"status": "assessed", "candidate_count": 0, "reason": "y"}, "belong to a test that is not assessable"),
            ({"status": "assessed", "candidate_count": 0, "method": "upstream:x@1"}, "funsuite-heuristic"),
            ({"status": "undefined", "candidate_count": 0}, "status"),
        ):
            with pytest.raises(ValueError, match=says):
                BgcResistanceCandidates(**{**common, **bad})

    def test_real_older_summaries_load_unchanged_with_both_blocks_null_and_export_nothing_of_them(self):
        records = json.loads((REPO_ROOT / "web" / "src" / "tests" / "localizationSecretion.records.json").read_text(encoding="utf-8"))
        genes: list[dict[str, Any]] = []

        def walk(node: Any) -> None:
            if isinstance(node, dict):
                if {"locus_tag", "role", "level", "summary", "method"} <= set(node):
                    genes.append(node)
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        walk(records)
        assert len(genes) >= 90, "the real Af293 summaries of the web tests"
        for raw in genes:
            assert "self_resistance" not in raw
            gene = GeneAnnotation.model_validate(raw)
            assert gene.self_resistance is None
            assert not set(gene_annotation_export_facts(gene)) & set(RESISTANCE_GENE_EXPORT_FIELDS)
            cells = dict(zip(ANNOTATION_FEATURE_COLUMNS, AnnotationFeature.of("S", "B", gene).cells(), strict=True))
            assert (cells["self_resistance_candidate"], cells["busco_model"], cells["target_family"]) == ("", "", "")
        bgc = BgcAnnotationSummary.model_validate({"bgc_id": "B", "locus_tags": [], "role_counts": {r: 0 for r in rc.ROLE_WORDS}, "level_counts": {f"E{n}": 0 for n in range(1, 6)}, "method": "funsuite-heuristic:annotation-reconcile"})
        assert bgc.resistance_candidates is None and not set(BGC_RESISTANCE_EXPORT_FIELDS) & set(bgc_annotation_export_facts(bgc))

    def test_the_export_names_are_declared_once(self):
        assert RESISTANCE_GENE_EXPORT_FIELDS == ("fs_self_resistance_candidate", "fs_busco_model", "fs_target_family")
        assert set(RESISTANCE_GENE_EXPORT_FIELDS) <= set(GENE_ANNOTATION_EXPORT_FIELDS) and GENE_ANNOTATION_EXPORT_FIELDS[-1] == "fs_method"
        assert BGC_RESISTANCE_EXPORT_FIELDS == ("resistance_candidate_state", "resistance_candidate_count", "resistance_candidate_genes") and BGC_ANNOTATION_EXPORT_FIELDS[-1] == "annotation_method"
        assert {"self_resistance_candidate", "busco_model", "target_family"} <= set(ANNOTATION_FEATURE_COLUMNS) and {"self_resistance_candidate", "busco_model", "target_family"} <= set(GENE_COLUMNS)

    def test_a_gene_and_a_bgc_export_the_blocks_in_every_format(self):
        result = block_run([r2_row("G1", panel="matched"), r2_row("G2", candidate=False, marker="1001at147545"), pfam("PF00067", "G3")], genes=["G1", "G2", "G3"])
        g1, g2, g3 = (gene_of(result, t) for t in ("G1", "G2", "G3"))
        assert self_resistance_export_facts(g1) == {"fs_self_resistance_candidate": "true", "fs_busco_model": "1000at147545", "fs_target_family": "CYP51/ERG11"}
        assert self_resistance_export_facts(g2) == {"fs_self_resistance_candidate": "false", "fs_busco_model": "1001at147545"}
        assert self_resistance_export_facts(g3) == {} and "fs_self_resistance_candidate" not in gene_annotation_export_facts(g3)
        facts = gene_annotation_export_facts(g1)
        assert list(facts)[-4:] == ["fs_self_resistance_candidate", "fs_busco_model", "fs_target_family", "fs_method"]
        cells = dict(zip(ANNOTATION_FEATURE_COLUMNS, AnnotationFeature.of("S", BGC, g1).cells(), strict=True))
        assert (cells["self_resistance_candidate"], cells["busco_model"], cells["target_family"]) == ("true", "1000at147545", "CYP51/ERG11")
        bgc_facts = bgc_annotation_export_facts(result.bgcs[0])
        assert (bgc_facts["resistance_candidate_state"], bgc_facts["resistance_candidate_count"], bgc_facts["resistance_candidate_genes"]) == ("assessed", "1", "G1")
        none_found = bgc_annotation_export_facts(block_run([pfam("PF00067")], runs=RUNS).bgcs[0])
        assert (none_found["resistance_candidate_state"], none_found["resistance_candidate_count"], none_found["resistance_candidate_genes"]) == ("assessed", "0", "")
        # the final output's rows, from the dataset's dict
        data = {
            "sample_id": "S",
            "bgcs": [{"consolidated_id": BGC, "genes": [{"locus_tag": t, "annotation": gene_of(result, t).model_dump(mode="json")} for t in ("G1", "G2", "G3")], "annotation": result.bgcs[0].model_dump(mode="json")}],
            "genes_outside_bgcs": [],
        }
        rows = {r["locus_tag"]: r for r in gene_rows(data)}
        assert (rows["G1"]["self_resistance_candidate"], rows["G1"]["busco_model"], rows["G1"]["target_family"]) == ("true", "1000at147545", "CYP51/ERG11")
        assert (rows["G2"]["self_resistance_candidate"], rows["G2"]["target_family"]) == ("false", None) and rows["G3"]["self_resistance_candidate"] is None
        (bgc_row,) = bgc_summary_rows(data, {})
        assert (bgc_row["resistance_candidate_state"], bgc_row["resistance_candidates"]) == ("assessed", "G1")

    def test_a_test_that_is_not_assessable_is_exported_as_such_and_never_as_false(self):
        result = block_run([pfam("PF00067")], runs=[*ALL_DONE, not_assessable_run()])
        gene = gene_of(result)
        assert self_resistance_export_facts(gene) == {"fs_self_resistance_candidate": "not_assessable"}
        facts = bgc_annotation_export_facts(result.bgcs[0])
        assert facts["resistance_candidate_state"] == "not_assessable" and "resistance_candidate_count" not in facts and "resistance_candidate_genes" not in facts
        data = {"sample_id": "S", "bgcs": [{"consolidated_id": BGC, "genes": [{"locus_tag": "G1", "annotation": gene.model_dump(mode="json")}], "annotation": result.bgcs[0].model_dump(mode="json")}], "genes_outside_bgcs": []}
        assert gene_rows(data)[0]["self_resistance_candidate"] == "not_assessable" and bgc_summary_rows(data, {})[0]["resistance_candidates"] is None


# --------------------------------------------------------------------------- mutants a test must catch


def mutant_block(monkeypatch, old: str, new: str) -> ModuleType:
    """:mod:`rb` with ``old`` replaced by ``new`` in its source (once), loaded as a module of its own and put in reconciliation's place."""
    source = Path(rb.__file__).read_text(encoding="utf-8")
    assert source.count(old) == 1, f"the mutant's text is not in resistance_block.py once: {old!r}"
    name = "funsuite_bgc_np.bgc_annotate._resistance_block_mutant"
    module = ModuleType(name)
    module.__package__ = "funsuite_bgc_np.bgc_annotate"
    module.__file__ = rb.__file__
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source.replace(old, new), rb.__file__, "exec"), module.__dict__)
    monkeypatch.setattr(rc, "rb", module)
    return module


def observed() -> dict[str, Any]:
    """What the blocks say in the scenarios the mutants must not change (compared with the same scenarios under the package's module)."""
    out: dict[str, Any] = {}
    matched = block_run([r2_row("G1", panel="matched", level_hint="E1"), r2_row("G2", candidate=False, marker="1001at147545"), amr_row("G3")], genes=["G1", "G2", "G3", "G4"])
    c = matched.bgcs[0].resistance_candidates
    out["candidate"] = [c.status, c.candidate_count, c.colocated_gene_count, [(x.locus_tag, x.level, x.copies_outside_bgc, x.nearest_boundary_distance, x.target_panel_status, x.predicted_target is not None) for x in c.candidates]]
    out["genes"] = {t: (None if gene_of(matched, t).self_resistance is None else (gene_of(matched, t).self_resistance.candidate, gene_of(matched, t).self_resistance.target_family, gene_of(matched, t).self_resistance.bacterial_amr_profile)) for t in ("G1", "G2", "G3", "G4")}
    for status in ("no_match", "not_read", None):
        r = block_run([r2_row(panel=status)])
        x = r.bgcs[0].resistance_candidates.candidates[0]
        out[f"panel_{status}"] = (x.target_panel_status, x.predicted_target is None, block_of(r).target_family)
    two = block_run([r2_row(contexts=[{"bgc_id": "A", "locus_tag": "G1", "boundary_distance_bp": 100, "boundary_side": "end", "genes_from_boundary": 1, "in_core_extent": None}, {"bgc_id": "B", "locus_tag": "G1", "boundary_distance_bp": 40, "boundary_side": "start", "genes_from_boundary": 0, "in_core_extent": None}])], bgcs={"A": ["G1"], "B": ["G1"]})
    out["two"] = [block_of(two).nearest_boundary_distance, [b.resistance_candidates.candidates[0].nearest_boundary_distance for b in two.bgcs]]
    na = block_run([pfam("PF00067")], runs=[*ALL_DONE, not_assessable_run()])
    out["not_assessable"] = [na.bgcs[0].resistance_candidates.status, na.bgcs[0].resistance_candidates.candidate_count, block_of(na).not_assessable_reason, block_of(na).candidate]
    out["none"] = [block_run([pfam("PF00067")], runs=RUNS).bgcs[0].resistance_candidates.status, block_run([pfam("PF00067")], runs=ALL_DONE).bgcs[0].resistance_candidates]
    unmatched = block_run([r2_row(panel="no_match")])  # T827: a candidate with no matched family has its own sentence (it sets no role), a matched one another (its family gives the role)
    text = " ".join(
        strings_of(
            [g.self_resistance.model_dump(mode="json") for run in (matched, unmatched) for g in run.genes if g.self_resistance]
            + [b.resistance_candidates.model_dump(mode="json") for run in (matched, unmatched) for b in run.bgcs]
        )
    )
    out["forbidden"] = [w for w in FORBIDDEN if w in text.casefold()]
    foreign = r2_row("G1", contexts=[{"bgc_id": BGC, "locus_tag": "OTHER", "boundary_distance_bp": 5, "boundary_side": "start", "genes_from_boundary": 0, "in_core_extent": None}])
    other = block_run([foreign], keys={"G1": foreign.seq_key})
    out["foreign_context"] = [other.bgcs[0].resistance_candidates.candidate_count, gene_of(other).self_resistance is None]
    return out


EXPECTED = {
    "candidate": ["assessed", 1, 1, [("G1", "E3", 2, 1234, "matched", True)]],
    "genes": {"G1": (True, "CYP51/ERG11", None), "G2": (False, None, None), "G3": (None, None, "ABC_efflux"), "G4": None},
    "panel_no_match": ("no_match", True, None),
    "panel_not_read": ("not_read", True, None),
    "panel_None": (None, True, None),
    "two": [40, [100, 40]],
    "not_assessable": ["not_assessable", 0, "single_sequence_input", None],
    "none": ["assessed", None],
    "forbidden": [],
    "foreign_context": [0, True],
}

MUTANTS = {
    "the hint's ceiling is not applied": ("    return ceiling if _rank(row.level_hint) < _rank(ceiling) else row.level_hint", "    return row.level_hint"),
    "a co-location is a candidate": ("is_candidate = row.feature_type == rule.candidate_type", "is_candidate = True"),
    "a family is lifted whatever the status": ('    if panel_status(rule, row) != "matched":\n        return None\n', ""),
    "a no-match is a match": ('return str(value) if value in rule.panel_statuses else None', 'return "matched" if value in rule.panel_statuses else None'),
    "the gene takes the farthest boundary": ('key=lambda context: (int(context["boundary_distance_bp"]), str(context.get("bgc_id")))', 'key=lambda context: (-int(context["boundary_distance_bp"]), str(context.get("bgc_id")))'),
    "undefined is negative": ('    if state.status == "not_assessable":\n        return BgcResistanceCandidates(', '    if False:\n        return BgcResistanceCandidates('),
    "not assessable is not read from the tool run": ('if run.status == "not_requested" and reason.startswith(rule.not_assessable_prefix):', "if False:"),
    "an annotator that did not run is read as assessed": ("    if state is None:\n        return None\n    if state.status", "    if state.status"),
    "a gene with another locus tag's context gets the row": ("and context.get(\"locus_tag\") == locus_tag and (bgc_id is None", "and (bgc_id is None"),
    "the colocation is counted as a candidate": ("        if row.feature_type == rule.colocation_type:\n            colocated += 1\n            continue\n", ""),
    "a forbidden sentence": ("It flags the cluster and sets no role, level or class", "It confers resistance and sets no role, level or class"),
    "a forbidden sentence on a candidate with a matched family": ("It flags the cluster and sets no level or class; its documented target family", "It confers resistance and sets no level or class; its documented target family"),
}


class TestMutants:
    def test_the_scenarios_pin_the_package(self):
        assert observed() == EXPECTED

    @pytest.mark.parametrize("name", sorted(MUTANTS))
    def test_a_mutant_of_the_module_is_caught_by_the_scenarios(self, name, monkeypatch):
        old, new = MUTANTS[name]
        mutant_block(monkeypatch, old, new)
        try:
            survived = observed() == EXPECTED
        except Exception:  # the contract's own models refused what the mutant built: also a catch
            survived = False
        assert survived is False, f"the mutant {name!r} survived"


# --------------------------------------------------------------------------- the real annotator, the real runner, the real exports (the synthetic BUSCO genome of T692)


def silent_annotator() -> Annotator:
    return type("Silent", (sr.SelfResistance,), {"_rows": lambda self, raw_dir, proteins, context, state: {p.seq_key: [] for p in proteins}})()


class TestOnTheSyntheticGenome:
    def test_the_real_annotator_gives_the_blocks_the_exports_and_the_rows_endpoint_serve(self, tmp_path: Path, world, registry):
        sample = _tree(tmp_path / "a")
        report = panel_run(sample, registry)
        by_tag = {g.locus_tag: g for g in report.genes}
        first, second, third = by_tag["TST_0001"], by_tag["TST_0002"], by_tag["TST_0003"]
        assert first.self_resistance is not None and second.self_resistance is not None and third.self_resistance is None
        assert (first.self_resistance.candidate, first.self_resistance.busco_model, first.self_resistance.copies_total, first.self_resistance.copies_outside_bgc) == (True, kit.marker_id(0), 2, 1)
        assert (first.self_resistance.target_family, first.self_resistance.target_panel_status) == ("CYP51/ERG11", "matched")
        assert (second.self_resistance.candidate, second.self_resistance.copies_outside_bgc) == (False, 0)
        (bgc,) = [b for b in report.bgcs if b.resistance_candidates is not None and b.resistance_candidates.candidates]
        block = bgc.resistance_candidates
        (candidate,) = block.candidates
        assert (block.status, block.candidate_count, block.colocated_gene_count) == ("assessed", 1, 1)
        assert candidate.locus_tag == "TST_0001" and candidate.copies_outside_bgc == 1 and candidate.nearest_boundary_distance is not None and candidate.level == "E3"
        # the family is the panel's, lifted verbatim from the row the annotator wrote
        (row,) = [r for r in _rows(sample) if r["feature_type"] == "self_resistance_candidate"]
        q = json.loads(row["qualifiers"])
        assert candidate.evidence_id == row["evidence_id"] and candidate.predicted_target.families[0].documented_words == q["documented_words"]
        assert candidate.predicted_target.claim == sp.PANEL_CLAIM and candidate.predicted_target.families[0].evidence_types == q["evidence_types"]
        # the role, level, class and everything else of every gene is what a run whose annotator is silent gives (the stand-in InterProScan keeps its rows in both)
        ips = type("StandInIps", (StandInInterproscan,), {"by_translation": DOMAINS})()
        silent = silent_annotator()
        registry[ips.name], registry[silent.name] = type(ips), type(silent)
        quiet = _run(_tree(tmp_path / "b"), [ips, silent])
        assert _gene_view(report, drop=("role", "summary")) == _gene_view(quiet, drop=("role", "summary"))  # T826: but the role and its sentence of the one gene whose panel matched
        assert _matched_candidates(report) == {"TST_0001"} and _roles(report)["TST_0001"] == "resistance_immunity" and _roles(quiet)["TST_0001"] == "tailoring"
        # the exports
        exports = sample / "bgc_annotate" / "exports"
        with open(exports / "fungi_bgc_annotated_genes.tsv", encoding="utf-8", newline="") as handle:
            table = {r["locus_tag"]: r for r in csv.DictReader(handle, delimiter="\t")}
        assert (table["TST_0001"]["self_resistance_candidate"], table["TST_0001"]["busco_model"], table["TST_0001"]["target_family"]) == ("true", kit.marker_id(0), "CYP51/ERG11")
        assert (table["TST_0002"]["self_resistance_candidate"], table["TST_0002"]["target_family"]) == ("false", "") and table["TST_0003"]["self_resistance_candidate"] == ""
        gff3 = (exports / "fungi_bgc_annotated.gff3").read_text(encoding="utf-8")
        assert "fs_self_resistance_candidate=true" in gff3 and f"fs_busco_model={kit.marker_id(0)}" in gff3 and "fs_target_family=CYP51/ERG11" in gff3 and "fs_self_resistance_candidate=false" in gff3
        assert "resistance_candidate_state=assessed" in gff3 and "resistance_candidate_count=1" in gff3 and "resistance_candidate_genes=TST_0001" in gff3
        genbank = "".join(p.read_text(encoding="utf-8") for p in sorted((exports / "clusters").glob("*.gbk")))
        assert '/fs_self_resistance_candidate="true"' in genbank and '/fs_target_family="CYP51/ERG11"' in genbank
        with open(exports / "fungi_bgc_annotated.tsv", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        header = list(rows[0])
        # T831 put the host-localization columns after the resistance ones, before the method
        assert header[-7:] == [*BGC_RESISTANCE_EXPORT_FIELDS, *BGC_HOST_LOCALIZATION_EXPORT_FIELDS, "annotation_method"]
        assert {r["resistance_candidate_state"] for r in rows} == {"assessed"} and {r["resistance_candidate_count"] for r in rows} <= {"0", "1"}
        assert [r["resistance_candidate_genes"] for r in rows].count("TST_0001") == 1
        # the server serves the rows the blocks cite though no gene's own evidence_ids does
        from funsuite_bgc_np.server.annotation_rows import gene_evidence_rows

        assert row["evidence_id"] not in first.evidence_ids and row["evidence_id"] in first.self_resistance.evidence_ids
        served = gene_evidence_rows(sample, bgc.bgc_id)
        assert row["evidence_id"] in served["gene_rows"]["TST_0001"]

    def test_a_step_0_input_is_not_assessable_in_the_blocks_and_the_exports(self, tmp_path: Path, world, registry):
        sample = _tree(tmp_path, step_0=True)
        report = panel_run(sample, registry)
        assert _tool_run(report).status == "not_requested"
        blocks = [b.resistance_candidates for b in report.bgcs]
        assert blocks and all(b is not None and b.status == "not_assessable" and b.not_assessable_reason == "single_sequence_input" and not b.candidates for b in blocks)
        assert all(b.reason == sr.NOT_ASSESSABLE_SENTENCE for b in blocks)
        in_bgc = [g for g in report.genes if g.bgc_ids]
        assert in_bgc and all(g.self_resistance is not None and g.self_resistance.not_assessable_reason == "single_sequence_input" and g.self_resistance.candidate is None for g in in_bgc)
        assert report.metadata["reconciliation"]["resistance"]["status"] == "not_assessable"
        exports = sample / "bgc_annotate" / "exports"
        with open(exports / "fungi_bgc_annotated_genes.tsv", encoding="utf-8", newline="") as handle:
            assert {r["self_resistance_candidate"] for r in csv.DictReader(handle, delimiter="\t")} == {"not_assessable"}
        with open(exports / "fungi_bgc_annotated.tsv", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert {r["resistance_candidate_state"] for r in rows} == {"not_assessable"} and {r["resistance_candidate_count"] for r in rows} == {""}

    def test_a_run_without_interproscan_says_the_panel_was_not_read_and_a_run_without_the_annotator_has_no_block(self, tmp_path: Path, world, registry):
        report = panel_run(_tree(tmp_path / "a"), registry, with_ips=False)
        (candidate,) = [c for b in report.bgcs for c in b.resistance_candidates.candidates]
        assert (candidate.target_panel_status, candidate.predicted_target) == ("not_read", None)
        bare = _tree(tmp_path / "b")
        ips = type("StandInIps", (StandInInterproscan,), {"by_translation": {}})()
        registry[ips.name] = type(ips)
        report = _run(bare, [ips])
        assert all(b.resistance_candidates is None for b in report.bgcs) and all(g.self_resistance is None for g in report.genes)
        assert report.metadata["reconciliation"]["resistance"]["status"] == "not_recorded"
        with open(bare / "bgc_annotate" / "exports" / "fungi_bgc_annotated_genes.tsv", encoding="utf-8", newline="") as handle:
            assert {r["self_resistance_candidate"] for r in csv.DictReader(handle, delimiter="\t")} == {""}


# --------------------------------------------------------------------------- a real results tree (Af293 chromosome 6): every pre-card role and level is byte-identical


def planted_self_resistance() -> type[Annotator]:
    """A stand-in of ``self_resistance`` (its id, in tests only) that writes a candidate row for the first protein of two BGCs, a co-location for another and nothing for the rest,
    with the context a real row carries (the BGC of each gene that has the protein, the distance to its boundary): the rows a run with BUSCO installed would write."""

    class Planted(Annotator):
        name = "self_resistance"
        tool = "funsuite"

        def describe(self, context):
            return AnnotatorDescription(tool_version="1.0", version_source="pinned", parameters={"planted": "1"})

        def annotate(self, proteins, workdir, context):
            rows: dict[str, list[dict[str, Any]]] = {p.seq_key: [] for p in proteins}
            wanted = proteins[:3]
            for index, protein in enumerate(wanted):
                candidate = index != 1
                contexts = [
                    {"bgc_id": bgc.bgc_id, "locus_tag": tag, "boundary_distance_bp": 1000 * (index + 1), "boundary_side": "start", "genes_from_boundary": index, "in_core_extent": None}
                    for bgc in context.bgcs
                    for tag in bgc.locus_tags
                    if tag in protein.locus_tags
                ]
                marker = f"{2000 + index}at147545"
                rows[protein.seq_key].append(
                    {
                        "tool": "funsuite", "tool_version": "1", "method": "funsuite-heuristic:two-allele-core-duplication", "db_name": "eurotiomycetes_odb12.2", "db_version": "odb12.2 test",
                        "feature_type": "self_resistance_candidate" if candidate else "bgc_colocation", "feature_id": marker, "feature_label": f"BUSCO marker {marker}",
                        "evidence_class": "genomic_context", "level_hint": "E3" if candidate else "E4",
                        "qualifiers": {
                            "busco_marker": marker, "busco_dataset": "eurotiomycetes_odb12.2", "genome_copy_count": 2 if candidate else 1, "in_bgc_copy_count": 1, "out_of_bgc_copy_count": 1 if candidate else 0,
                            "copies": [{"role": "in_bgc", "locus_tag": protein.locus_tags[0]}] + ([{"role": "outside_bgcs", "locus_tag": "OUTSIDE_1"}] if candidate else []),
                            "contexts": contexts, **(panel_qualifiers("no_match") if candidate else {}),
                        },
                    }
                )
            return rows

    return Planted


class TestOnARealResultsTree:
    def run(self, sample: Path, registry, *, with_rows: bool):
        annotators: list[Any] = [ContextIngest()]
        if with_rows:
            annotators.append(planted_self_resistance()())
            registry["self_resistance"] = type(annotators[-1])
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, annotators, cpus=2)

    def test_every_pre_card_field_of_every_gene_and_bgc_of_the_real_tree_is_byte_identical_with_the_rows(self, tmp_path, registry):
        sample = context_tests._tree(tmp_path)
        before = self.run(sample, registry, with_rows=False)
        import shutil

        shutil.rmtree(sample / "bgc_annotate")
        after = self.run(sample, registry, with_rows=True)
        assert len(before.genes) == len(after.genes) >= 60
        for a, b in zip(before.genes, after.genes, strict=True):
            da, db = a.model_dump(mode="json"), b.model_dump(mode="json")
            for field in ("self_resistance", "tools_run"):
                da.pop(field), db.pop(field)
            # a summary counts the annotators that ran, and one more ran: the only word of it that moves
            da["summary"], db["summary"] = (re.sub(r"\d+ annotator\(s\)", "N annotator(s)", d["summary"]) for d in (da, db))
            assert da == db, a.locus_tag
            assert json.dumps([a.role, a.level, a.protein_class, a.reaction_class, a.ec]) == json.dumps([b.role, b.level, b.protein_class, b.reaction_class, b.ec])
        for a, b in zip(before.bgcs, after.bgcs, strict=True):
            da, db = a.model_dump(mode="json"), b.model_dump(mode="json")
            for field in ("resistance_candidates", "tools_run"):
                da.pop(field), db.pop(field)
            assert da == db
        assert not [g for g in after.genes if g.role == "resistance_immunity"]
        blocks = [g.self_resistance for g in after.genes if g.self_resistance is not None]
        assert {b.candidate for b in blocks} == {True, False} and all(g.self_resistance is None for g in before.genes)
        assert any(b.resistance_candidates and b.resistance_candidates.candidate_count for b in after.bgcs)
        summary = after.metadata["reconciliation"]["resistance"]
        assert summary["status"] == "assessed" and summary["candidate_genes"] >= 1 and summary["annotator"]["state"] == "ran"

    def test_the_gene_rows_endpoint_serves_the_rows_behind_the_blocks(self, tmp_path, registry):
        from funsuite_bgc_np.server.annotation_rows import gene_evidence_rows

        sample = context_tests._tree(tmp_path)
        after = self.run(sample, registry, with_rows=True)
        gene = next(g for g in after.genes if g.self_resistance is not None and g.self_resistance.candidate)
        assert not set(gene.self_resistance.evidence_ids) & set(gene.evidence_ids)  # the rows decide no value of the gene
        served = gene_evidence_rows(sample, gene.bgc_ids[0])
        assert set(gene.self_resistance.evidence_ids) <= set(served["gene_rows"][gene.locus_tag])
