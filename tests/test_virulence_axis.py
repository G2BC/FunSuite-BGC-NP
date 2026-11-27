"""T686 (board decision 79, T677 D1 = A and D3 = B): the virulence axis, policy P19, the gene ``virulence`` block, the Starship cargo position of a BGC and the exports.

``docs/bgc_annotate.md`` §6.2 P19 and §32.11, ``docs/data_dictionary.md`` §8.B3 and §8.E22. Reconciliation reads the rows of ``phibase`` (``phi_hit``), ``virulence_families`` (``virulence_family``), the two classifiers
(``effector_prediction``, ``virulence_prediction``: T682 and T683 are not built, so their rows here are synthetic and say how the annotators must write them) and ``context_ingest`` (the Starship cargo rows of T685), and
records a property of the gene BESIDE its role. The rows are built through the contract's own model, as ``test_annotation_reconcile.py`` does; nothing runs a tool and nothing reads a results tree but the small synthetic one of the
end-to-end cases and the trimmed real report of *A. fumigatus* Af293 chromosome 6 (``tests/fixtures/annotation/context_ingest/``).
"""

from __future__ import annotations

import csv
import functools
import json
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import virulence_axis as vax
from funsuite_bgc_np.bgc_annotate import virulence_family_table as vt
from funsuite_bgc_np.bgc_annotate.context_ingest import ContextIngest
from funsuite_bgc_np.bgc_annotate.export import ANNOTATION_FEATURE_COLUMNS, AnnotationFeature
from funsuite_bgc_np.bgc_annotate.reconcile import BgcContext, GeneInput, reconcile
from funsuite_bgc_np.consolidation.models import (
    BGC_ANNOTATION_EXPORT_FIELDS,
    BGC_HOST_LOCALIZATION_EXPORT_FIELDS,
    BGC_RESISTANCE_EXPORT_FIELDS,
    BGC_STARSHIP_EXPORT_FIELDS,
    GENE_ANNOTATION_EXPORT_FIELDS,
    VIRULENCE_EVIDENCE_KINDS,
    VIRULENCE_GENE_EXPORT_FIELDS,
    AnnotationEvidence,
    BgcAnnotationSummary,
    BgcStarshipCargo,
    GeneAnnotation,
    VirulenceAnnotation,
    bgc_annotation_export_facts,
    gene_annotation_export_facts,
    virulence_export_facts,
)
from funsuite_bgc_np.final_output import GENE_COLUMNS, bgc_summary_rows, gene_rows

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_annotation_context as context_tests  # noqa: E402
from test_annotation_reconcile import ALL_DONE, BGC, RESOURCES, done, ev, gene_of, key, resources_with  # noqa: E402
from test_annotation_secretion import SECRETION_RUNS, deeploc, resources as secretion_resources, sp  # noqa: E402
from test_annotation_virulence_families import stand_in  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
SHIPPED_POLICIES = (RESOURCES / rc.POLICIES_FILE).read_text(encoding="utf-8")


def unmeasured(text: str) -> str:
    """The shipped policies with T688's measurements and classifier constant taken out: the state T686 built (nothing is measured, the gate is closed, no classifier can rise). The tests of the
    rule build on it, so that they test the rule and not the numbers T688 measured; ``TestTheShippedGate`` tests those."""
    text, n = re.subn(r'      measurements:\n(?:        "\d\w*": [^\n]*\n)+', "      measurements: {}\n", text)
    assert n == 1, "T688's measurements are not where the test expects them"
    text, n = re.subn(r"      effector_prediction:\n        plant: \{[^\n]*\}\n        animal: null\n", "      effector_prediction: {plant: null, animal: null}\n", text)
    assert n == 1, "T688's classifier constant is not where the test expects it"
    text, n = re.subn(r"      virulence_prediction:\n        plant: null\n        animal: \{[^\n]*\}\n", "      virulence_prediction: {plant: null, animal: null}\n", text)
    assert n == 1, "T688's FunVFPred constant (measurement 3) is not where the test expects it"
    return text


POLICIES = unmeasured(SHIPPED_POLICIES)


@functools.cache
def unmeasured_resources() -> rc.Resources:
    return resources_with(policies=POLICIES)
FORBIDDEN = ("horizontally transferred", "acquired by horizontal transfer", "effector cargo")
RUNS = [*ALL_DONE, done("phibase"), done("virulence_families")]
CLASSIFIER_RUNS = [*RUNS, done("effector_predict"), done("funvfpred")]
EVERY_MEASUREMENT = ", ".join('"%d": {date: "2026-12-01", source: "T688 measurement %d (a test record)"}' % (n, n) for n in range(1, 6))


def recorded_measurements(ids: list[str]) -> str:
    """The ``measurements:`` line of the policies with these measurements of T688 recorded (a test's records)."""
    return "      measurements: {" + ", ".join('"%s": {date: "2026-12-01", source: "a test record"}' % n for n in ids) + "}\n"


# --------------------------------------------------------------------------- the rows


def phi(gene: str = "G1", *, polarity: str | None = "positive", level: str = "E3", accession: str = "P00001", phenotype: str = "reduced virulence", **extra: Any) -> AnnotationEvidence:
    """A ``phi_hit`` row as ``phibase`` writes it (T679, data dictionary §8.J6): one per claim, the polarity says whether it is a claim."""
    qualifiers: dict[str, Any] = {
        "phenotype": phenotype, "phenotype_class": phenotype.replace(" ", "_"), "pathogen_species": "Aspergillus fumigatus", "host_kingdom": "animal", "pubmed": "12345", "accession": accession,
    }
    if polarity is not None:
        qualifiers["polarity"] = polarity
    return ev("phibase", "phi_hit", f"phibase_animal:{accession}:{qualifiers['phenotype_class']}:same_genus", gene, level_hint=level, identity=0.62, q_coverage=0.9, t_coverage=0.9,
              db_name="phibase_animal", db_version="PHIbase_release_v4.19", qualifiers={**qualifiers, **extra})


def family(gene: str = "G1", *, klass: str = "virulence_associated", accession: str = "PF05730", label: str = "CFEM domain", level: str | None = None, **extra: Any) -> AnnotationEvidence:
    """A ``virulence_family`` row as ``virulence_families`` writes it (T680): the hint is the level without the secretion class."""
    without = level or {"context_only": "E5"}.get(klass, "E3")
    classical = {"effector_specific": "E2"}.get(klass, without) if level is None else without
    return ev("virulence_families", "virulence_family", accession, gene, level_hint=without, heuristic=True, feature_label=label,
              qualifiers={"family_class": klass, "level_without_secretion": without, "level_if_classically_secreted": classical, **extra})


def classifier(gene: str = "G1", *, feature_type: str = "effector_prediction", level: str = "E4", polarity: str | None = "positive", score: float | None = None, **extra: Any) -> AnnotationEvidence:
    """A classifier row as T682 and T683 must write it: ``polarity`` ``positive`` for a call and ``none`` for a non-effector call (a row with no polarity makes no claim)."""
    annotator = {"effector_prediction": "effector_predict", "virulence_prediction": "funvfpred"}[feature_type]
    qualifiers = dict(extra)
    if polarity is not None:
        qualifiers["polarity"] = polarity
    return ev(annotator, feature_type, "call", gene, level_hint=level, score=score, score_kind="probability" if score is not None else None, qualifiers=qualifiers)


def cargo(gene: str = "G1", *, element: str = "SSB900001.1", element_family: str | None = "Prometheus", locus_tags: list[str] | None = None, protein: str | None = None) -> AnnotationEvidence:
    """A ``starship_cargo_position`` row as ``context_ingest`` writes it (T685): a position at E5; it belongs to a protein, ``locus_tags`` names the genes it is the position of."""
    return AnnotationEvidence.create(
        locus_tag=gene, bgc_ids=[BGC], seq_key=key(protein or gene), annotator="context_ingest", tool="funsuite", tool_version="1", method="funsuite-heuristic:starship-cargo-position",
        feature_type="starship_cargo_position", feature_id=element, evidence_class="genomic_context", level_hint="E5",
        qualifiers={"element_id": element, "element_family": element_family, "assembly_accession": element, "assembly_accession_basis": "input_record", "locus_tags": locus_tags or [gene]},
    )


def bgc_cargo(*, containment: str = "contained", fraction: float | None = None, element: str = "SSB900001.1") -> AnnotationEvidence:
    return ev("context_ingest", "starship_cargo_bgc", element, heuristic=True, level_hint="E5", bgc_id=BGC,
              qualifiers={"element_id": element, "element_family": "Prometheus", "element_id_source": "starbase_accession", "containment": containment, "overlap_fraction": fraction,
                          "assembly_accession": element, "assembly_accession_basis": "input_record", "rule_version": "1"})


def function_rows(gene: str = "G1") -> list[AnnotationEvidence]:
    """A gene with a characterized-reference E1 hit and an EC: something for the axis to leave alone."""
    return [ev("reference_homology", "ref_hit", "swissprot_fungi:Q00001", gene, level_hint="E1", identity=0.9, q_coverage=0.95, t_coverage=0.95, db_name="swissprot_fungi", db_version="1",
               qualifiers={"database": "swissprot_fungi", "name": "Cytochrome P450 monooxygenase", "e1_candidate": True, "experimental": True, "experimental_activity": True, "ec": ["1.14.14.1"],
                           "ec_transferable": ["1.14.14.1"], "mibig_category": [], "mite_reaction": []})]


def axis_run(rows: list[AnnotationEvidence], *, runs=None, host: str = "unknown", res: rc.Resources | None = None, genes: list[str] | None = None,
             keys: dict[str, str] | None = None, bgc_rows: dict[str, list[AnnotationEvidence]] | None = None, bgcs: dict[str, list[str]] | None = None, outside: set[str] = frozenset(), module: ModuleType | None = None):
    """Reconcile ``rows`` with the run's host context; ``keys`` ties genes to a protein (two loci, one protein); ``outside`` are genes no BGC lists (Gene Prediction); ``module`` a mutant of :mod:`vax`."""
    genes = genes or list(dict.fromkeys(row.locus_tag for row in rows if row.locus_tag)) or ["G1"]
    bgcs = bgcs or {BGC: [g for g in genes if g not in outside]}
    member_of = {tag: [b for b, tags in bgcs.items() if tag in tags] for tag in genes}
    by_key: dict[str, list[AnnotationEvidence]] = {}
    for row in rows:
        by_key.setdefault(str(row.seq_key), []).append(row)
    return reconcile(
        [GeneInput(tag, None, tuple(sorted(member_of[tag])), (keys or {}).get(tag, key(tag)), None) for tag in genes],
        [BgcContext(bgc_id, tuple(tags)) for bgc_id, tags in bgcs.items()],
        by_key,
        bgc_rows or {},
        RUNS if runs is None else runs,
        bgc_searchers={"antismash_harvest", "context_ingest"},
        res=res if res is not None else unmeasured_resources(),
        host_context=host,
    )


def gate_open() -> rc.Resources:
    """The package's resources with every measurement of T688 recorded (a test's records): the release gate open."""
    assert "      measurements: {}\n" in POLICIES
    return resources_with(policies=POLICIES.replace("      measurements: {}\n", f"      measurements: {{{EVERY_MEASUREMENT}}}\n"))


def with_constant(feature_type: str, track: str, constant: str, *, recorded: bool = True) -> rc.Resources:
    """The resources with one measured constant of a classifier (and, with ``recorded``, every measurement T688 makes): the thing D3 = B lets a classifier rise to."""
    old = f"      {feature_type}: {{plant: null, animal: null}}\n"
    assert POLICIES.count(old) == 1
    other = "animal" if track == "plant" else "plant"
    text = POLICIES.replace(old, f"      {feature_type}: {{{track}: {constant}, {other}: null}}\n")
    if recorded:
        text = text.replace("      measurements: {}\n", f"      measurements: {{{EVERY_MEASUREMENT}}}\n")
    return resources_with(policies=text)


def assert_the_axis_changes_only_the_role(before, after, resources: rc.Resources) -> int:
    """T826's statement of what the virulence rows can change (the user's decision of 2026-11-20, which reversed T677 D1 for one case): of every field of a gene, only its ``role``, and only to
    ``virulence``, only from ``supported``, only over the roles of ``role_move.from_roles``; the summary says so and the rows are cited. Returns how many genes moved."""
    moved = 0
    silent = {"evidence_ids", "predicted_product_evidence_ids", "virulence", "summary", "tools_run", "role"}
    for was, now in zip(before, after, strict=True):
        a, b = was.model_dump(mode="json"), now.model_dump(mode="json")
        for field in silent:
            a.pop(field), b.pop(field)
        assert a == b, was.locus_tag
        assert (was.level, was.protein_class, was.reaction_class, was.ec) == (now.level, now.protein_class, now.reaction_class, now.ec)
        if now.role != was.role:
            assert now.role == "virulence" and was.role in resources.virulence.move_from_roles, (was.locus_tag, was.role, now.role)
            assert now.virulence is not None and now.virulence.association == "supported"
            assert "the virulence axis" in now.summary and "(P19)" in now.summary
            moved += 1
    return moved


def block(result, tag: str = "G1") -> VirulenceAnnotation:
    found = gene_of(result, tag).virulence
    assert found is not None
    return found


# --------------------------------------------------------------------------- the policy is data


class TestThePolicy:
    def test_p19_is_data_with_the_gate_closed_and_no_classifier_constant(self):
        """T686's state, which the tests of the rule build on (T688's numbers are removed from the shipped policies: ``unmeasured``)."""
        res = unmeasured_resources()
        rule = res.virulence
        assert rule is not None and rule.rule_version == "1" and rule.method == "funsuite-heuristic:virulence-axis"
        assert res.policy("P19")["rule"] and set(res.policies["policies"]) == {f"P{n}" for n in range(1, 21)}
        assert rule.annotators == ("phibase", "virulence_families", "effector_predict", "funvfpred")
        # T688's release gate: nothing is recorded, so nothing can be supported and no classifier can rise
        assert dict(rule.gate.measurements) == {} and rule.gate.missing_for_supported("plant") == ("1", "2") and rule.gate.missing_for_supported("animal") == ("1", "3")
        assert rule.gate.missing_for_supported("both") == rule.gate.missing_for_supported("unknown") == ("1", "2", "3")
        assert rule.gate.missing_for_classifier("effector_prediction") == ("1", "2") and rule.gate.missing_for_classifier("virulence_prediction") == ("1", "3")
        assert rule.gate.missing_for_secretion_lowering() == ("4",)
        assert all(c is None for by_track in rule.calibration.values() for c in by_track.values()) and set(rule.calibration) == {"effector_prediction", "virulence_prediction"}

    def test_the_shipped_policies_record_t688s_measurements_1_2_and_3_and_t716s_1b(self):
        """Measurement 3 (FunVFPred on A. fumigatus, 2026-11-07) was the last one a host context's ``supported_requires`` names: with it every host context is met and every classifier may rise
        (to its measured constant, which is its cap for both: the measurements confirmed them). Measurements 4 and 5 are not recorded, so the secretion gate lowers nothing."""
        rule = rc.load_resources().virulence
        assert sorted(rule.gate.measurements) == ["1", "1b", "2", "3"]
        assert all(rule.gate.missing_for_supported(host) == () for host in ("plant", "animal", "both", "unknown"))
        assert rule.gate.missing_for_classifier("effector_prediction") == () and rule.gate.missing_for_classifier("virulence_prediction") == ()
        assert rule.gate.missing_for_secretion_lowering() == ("4",)
        assert (rule.calibration["effector_prediction"]["plant"].level, rule.calibration["virulence_prediction"]["animal"].level) == ("E4", "E5")
        assert rule.calibration["effector_prediction"]["animal"] is None and rule.calibration["virulence_prediction"]["plant"] is None

    def test_the_axis_reads_the_secretion_gate_t681_wrote_and_does_not_type_it_again(self):
        res = rc.load_resources()
        gate = res.policies["virulence"]["secretion_gate"]
        assert res.virulence.secretion_classes == frozenset(gate["raises"]["classes"]) == frozenset({"classical"})
        assert res.virulence.effector_secretion_classes == res.virulence.secretion_classes
        # nothing but the gate says which class raises: P19 has no list of its own
        p19 = res.policy("P19")
        assert "secretion_classes" not in p19 and "secretion_classes" not in p19["effector_candidate"]
        # a gate that disagrees with T680's level rule is refused, and so is one that decides existence
        for old, new, says in (
            ("from: E3, to: E2", "from: E3, to: E1", "agrees with virulence_family_table.family_level"),
            ("raises: {classes: [classical],", "raises: {classes: [classical, targetp_only],", "agrees with virulence_family_table.family_level"),
            ("never_decides_existence: true", "never_decides_existence: false", "never decides whether a row exists"),
        ):
            assert POLICIES.count(old) == 1
            with pytest.raises(rc.ReconciliationResourceError, match=says):
                resources_with(policies=POLICIES.replace(old, new))

    @pytest.mark.parametrize(
        "old, new, says",
        [
            ("annotator_of_kind: {curated_reference: phibase, family: virulence_families}", "annotator_of_kind: {curated_reference: nonesuch, family: virulence_families}", "annotator_of_kind"),
            ("candidate_floor: E4", "candidate_floor: E2", "candidate_floor is not stronger"),
            ("      effector_prediction: plant\n", "      effector_prediction: martian\n", "classifier_tracks"),
            ("        \"4\": the secretome recall penalty\n", "", "release_gate.names says what every measurement is"),
            ("      measurements: {}\n", "      measurements: {\"1\": {date: \"2026-12-01\"}}\n", "carries its date and its source"),
            ("      effector_prediction: {plant: null, animal: null}\n", "      effector_prediction: {plant: {level: E3}, animal: null}\n", "is {level, min_score, measured, source}"),
            ("      effector_prediction: {plant: null, animal: null}\n", "      effector_prediction: {plant: null}\n", "has a plant and an animal constant"),
            ("host_tracks: [plant, both]", "host_tracks: [plant, animal]", "plant-track only"),
        ],
    )
    def test_a_rule_that_breaks_its_own_rules_is_refused(self, old, new, says):
        assert POLICIES.count(old) == 1, old
        with pytest.raises(rc.ReconciliationResourceError, match=says):
            resources_with(policies=POLICIES.replace(old, new))

    def test_every_type_the_axis_reads_is_in_the_guard_list_and_no_class_of_the_map_names_one(self):
        res = rc.load_resources()
        never = set(res.policies["never_informs_level"]["feature_types"])
        assert set(res.virulence.kind_of) <= never, "a type the axis reads can raise a level"
        class_map = (RESOURCES / rc.CLASS_MAP_FILE).read_text(encoding="utf-8")
        assert not [t for t in res.virulence.kind_of if t in class_map]

    def test_the_version_follows_the_policy(self):
        assert rc.reconciliation_version(rc.load_resources(), rc.thresholds()) != rc.reconciliation_version(gate_open(), rc.thresholds())


# --------------------------------------------------------------------------- the association


class TestTheAssociation:
    def test_a_phi_hit_and_a_family_at_e3_are_supported_once_the_gate_is_open(self):
        found = block(axis_run([phi(), family()], res=gate_open()))
        assert (found.association, found.association_level, found.evidence_kinds) == ("supported", "E3", ["curated_reference", "family"])
        assert found.association_withheld is None and found.independent_supports == 2 and found.host_track == "unknown"
        assert (found.reference_phenotype, found.reference_species, found.reference_host_kingdom, found.reference_pubmed) == ("reduced virulence", "Aspergillus fumigatus", "animal", "12345")
        assert found.predicted_virulence_role == "CFEM domain" and found.conflicts_with_tested_negative is False
        assert len(found.evidence_ids) == 2

    def test_with_the_gate_closed_the_same_gene_is_a_candidate_that_says_why(self):
        found = block(axis_run([phi(), family()]))
        assert (found.association, found.association_level, found.evidence_kinds) == ("candidate", "E3", ["curated_reference", "family"])
        assert "release gate" in found.association_withheld and "the calibration measurement(s)" in found.association_withheld and "unknown host track" in found.association_withheld
        assert "T688" not in found.association_withheld and "decision" not in found.association_withheld and "T688" not in found.summary, "a sentence the page prints names no internal card"
        assert "PHI-base transfer thresholds" in found.association_withheld and "FunVFPred" in found.association_withheld
        assert "Supported is withheld by the release gate" in found.summary

    @pytest.mark.parametrize("host, needs", [("plant", ["1", "2"]), ("animal", ["1", "3"]), ("both", ["1", "2", "3"]), ("unknown", ["1", "2", "3"])])
    def test_each_host_track_needs_its_own_measurements_and_nothing_less_opens_it(self, host, needs):
        recorded = resources_with(policies=POLICIES.replace("      measurements: {}\n", recorded_measurements(needs)))
        assert block(axis_run([phi()], host=host, res=recorded)).association == "supported"
        short = resources_with(policies=POLICIES.replace("      measurements: {}\n", recorded_measurements(needs[:-1])))
        assert block(axis_run([phi()], host=host, res=short)).association == "candidate"

    def test_a_phi_hit_at_e2_is_supported_at_e2_and_an_e4_phi_hit_alone_is_a_candidate(self):
        assert block(axis_run([phi(level="E2")], res=gate_open())).association_level == "E2"
        weak = block(axis_run([phi(level="E4")], res=gate_open()))
        assert (weak.association, weak.association_level, weak.association_withheld) == ("candidate", "E4", None)

    def test_only_classifier_rows_make_a_candidate_whatever_their_level_and_never_a_supported(self):
        for feature_type, level, expected in (("effector_prediction", "E4", "E4"), ("virulence_prediction", "E5", "E5"), ("effector_prediction", "E3", "E4")):
            found = block(axis_run([classifier(feature_type=feature_type, level=level)], runs=CLASSIFIER_RUNS, res=gate_open()))
            assert (found.association, found.association_level, found.evidence_kinds) == ("candidate", expected, ["classifier"]), (feature_type, level)
            assert found.association_withheld is None  # the gate withheld nothing: a classifier is never supported
        # a classifier beside a supported-grade row does not change what the supported rests on
        assert block(axis_run([phi(), classifier()], runs=CLASSIFIER_RUNS, res=gate_open())).evidence_kinds == ["curated_reference", "classifier"]

    def test_a_row_below_the_floor_that_is_no_classifier_makes_no_association_and_a_row_with_no_claim_none(self):
        context_only = block(axis_run([family(klass="context_only", accession="PF00293", label="NUDIX domain")]))
        assert (context_only.association, context_only.association_level, context_only.evidence_kinds, context_only.predicted_virulence_role) == ("none", None, [], None)
        assert len(context_only.evidence_ids) == 1  # recorded, counted nowhere
        # an E5 context-only family does not even turn a PHI-base E4 candidate into more
        assert block(axis_run([phi(level="E4"), family(klass="context_only", accession="PF00293")])).association == "candidate"
        for no_claim in (phi(polarity="none", level="E4", phenotype="lethal"), phi(polarity=None), classifier(polarity="none"), classifier(polarity=None)):
            found = block(axis_run([no_claim], runs=CLASSIFIER_RUNS))
            assert (found.association, found.evidence_kinds, found.reference_phenotype) == ("none", [], None), no_claim.feature_type

    def test_a_tested_negative_alone_is_tested_negative_and_beside_a_positive_row_it_is_a_conflict(self):
        negative = phi(polarity="negative", phenotype="unaffected pathogenicity", accession="P00002")
        alone = block(axis_run([negative]))
        assert (alone.association, alone.association_level, alone.evidence_kinds, alone.conflicts_with_tested_negative) == ("tested_negative", None, ["curated_reference"], True)
        assert (alone.reference_phenotype, alone.independent_supports) == ("unaffected pathogenicity", 0) and "tested negative" in alone.summary
        both = block(axis_run([phi(), negative], res=gate_open()))
        assert (both.association, both.conflicts_with_tested_negative) == ("supported", True) and "tested negative also exists" in both.summary
        assert both.reference_phenotype == "reduced virulence"  # the strongest claim is the positive one
        # a classifier beside the negative: a candidate with the conflict (no positive family, structure or reference row exists, but a positive row does)
        assert block(axis_run([negative, classifier()], runs=CLASSIFIER_RUNS)).association == "candidate"
        # PHI-base did not run: nothing is known of a tested negative
        assert block(axis_run([family()], runs=[*ALL_DONE, done("virulence_families")])).conflicts_with_tested_negative is None

    def test_a_gene_the_axis_did_not_reach_has_no_block_and_a_run_with_no_annotator_of_it_does_not_assess(self):
        assert gene_of(axis_run([phi()], runs=ALL_DONE)).virulence is None  # phibase did not finish: its rows are not read
        only_cargo = block(axis_run([cargo()], runs=[*ALL_DONE]))
        assert (only_cargo.association, only_cargo.evidence_kinds, only_cargo.cargo_element_id) == (None, ["cargo_position"], "SSB900001.1")
        assert only_cargo.independent_supports is None and "not assessed" in only_cargo.summary
        assert gene_of(axis_run([phi()], runs=[])).virulence is None  # no annotator ran at all
        assert gene_of(axis_run([function_rows()[0]], runs=RUNS), "G1").virulence.association == "none"  # an annotator of the axis ran and found nothing

    def test_the_host_track_is_the_runs_host_context_and_an_unknown_value_is_unknown(self):
        for host in ("plant", "animal", "both", "unknown"):
            assert block(axis_run([phi()], host=host)).host_track == host
        assert block(axis_run([phi()], host="martian")).host_track == "unknown"


# --------------------------------------------------------------------------- secretion gates strength, never existence


class TestTheSecretionGate:
    def secreted(self, rows: list[AnnotationEvidence], **kwargs):
        return axis_run([sp(), deeploc("G1", "Extracellular"), *rows], runs=[*SECRETION_RUNS, done("phibase"), done("virulence_families")], res=kwargs.pop("res", secretion_resources()), **kwargs)

    def test_an_effector_specific_family_is_e2_on_a_classically_secreted_gene_and_e3_otherwise_and_the_row_exists_either_way(self):
        toxa = family(klass="effector_specific", accession="PF11584", label="Host-selective toxin ToxA")
        secreted = self.secreted([toxa], host="plant")
        assert gene_of(secreted).secretion_class == "classical"
        found = block(secreted)
        assert (found.association_level, found.level_raised_by_secretion, found.evidence_kinds) == ("E2", "classical", ["family", "secretion"])
        assert "raised by the secretion class (classical)" in found.summary
        plain = block(axis_run([toxa], host="plant"))  # no SignalP: the secretion class is not assessed, never "not secreted"
        assert (plain.association_level, plain.level_raised_by_secretion, plain.evidence_kinds) == ("E3", None, ["family"])
        not_secreted = block(axis_run([deeploc("G1", "Cytoplasm"), toxa], runs=[*SECRETION_RUNS, done("phibase"), done("virulence_families")], host="plant", res=secretion_resources()))
        # this run uses the shipped resources, whose release gate is open on the plant track since T688 (measurements 1 and 2): the family is supported
        assert (not_secreted.association, not_secreted.association_level, not_secreted.evidence_kinds) == ("supported", "E3", ["family"])

    def test_a_signal_peptide_only_one_of_two_tools_finds_raises_nothing(self):
        # the class the gate does not raise for is read from the gate's data: targetp_only is no `classical`
        res = rc.load_resources()
        assert "targetp_only" not in res.virulence.secretion_classes
        assert vt.family_level("effector_specific", "targetp_only") == "E3"

    def test_a_virulence_associated_family_is_e3_on_any_gene_and_the_class_is_only_a_kind_of_evidence(self):
        found = block(self.secreted([family()]))
        assert (found.association_level, found.level_raised_by_secretion, found.evidence_kinds) == ("E3", None, ["family", "secretion"])

    def test_the_secretion_class_alone_makes_no_association(self):
        secreted = self.secreted([])
        assert gene_of(secreted).secretion_class == "classical" and block(secreted).association == "none" and block(secreted).evidence_kinds == []

    def test_effector_candidate_is_plant_track_only(self):
        toxa = family(klass="effector_specific", accession="PF11584", label="Host-selective toxin ToxA")
        assert block(self.secreted([toxa], host="plant")).effector_candidate is True
        assert block(self.secreted([toxa], host="both")).effector_candidate is True
        assert block(self.secreted([family()], host="plant")).effector_candidate is False  # assessed: no effector-specific family
        assert block(axis_run([toxa], host="plant")).effector_candidate is False  # not classically secreted
        for host in ("animal", "unknown"):
            assert block(self.secreted([toxa], host=host)).effector_candidate is None, host
        # the family annotator did not run: not assessed
        assert block(axis_run([phi()], host="plant", runs=[*ALL_DONE, done("phibase")])).effector_candidate is None
        with pytest.raises(ValueError, match="plant-track only"):
            VirulenceAnnotation(association="none", effector_candidate=True, host_track="animal", summary="x", rule_version="1", method="funsuite-heuristic:virulence-axis")

    def test_no_level_is_lowered_and_none_may_be_until_measurement_4(self):
        summary = axis_run([phi(), family()]).summary["virulence"]["secretion_gate"]
        assert summary["rows_lowered"] == 0 and summary["lowering_allowed"] is False and summary["lowering_requires"] == ["4"] and summary["raises_for"] == ["classical"]


# --------------------------------------------------------------------------- D3 = B: a classifier starts at its cap and rises only to a measured constant


class TestTheClassifierRises:
    CONSTANT = '{level: E3, min_score: 0.8, measured: "2026-12-01", source: "T688 measurement 2 (a test record)"}'

    def test_without_a_constant_a_classifier_stays_at_its_cap(self):
        assert block(axis_run([classifier(level="E4", score=0.99)], runs=CLASSIFIER_RUNS, res=gate_open())).association_level == "E4"
        assert axis_run([classifier(score=0.99)], runs=CLASSIFIER_RUNS).summary["virulence"]["classifier_calibration"]["rows_raised"] == 0

    def test_a_measured_constant_raises_the_row_to_its_level_from_its_score_and_never_to_supported(self):
        res = with_constant("effector_prediction", "plant", self.CONSTANT)
        raised = axis_run([classifier(score=0.9, track="plant")], runs=CLASSIFIER_RUNS, host="plant", res=res)
        found = block(raised)
        assert (found.association, found.association_level, found.association_withheld) == ("candidate", "E3", None)  # a classifier raises association_level only
        assert raised.summary["virulence"]["classifier_calibration"]["rows_raised"] == 1
        assert (gene_of(raised).role, gene_of(raised).level) == ("unknown", "E5")  # and never the gene's role or level
        below = block(axis_run([classifier(score=0.5)], runs=CLASSIFIER_RUNS, host="plant", res=res))
        assert below.association_level == "E4"  # under the constant's min_score
        assert block(axis_run([classifier(score=None)], runs=CLASSIFIER_RUNS, host="plant", res=res)).association_level == "E4"
        # the animal track's constant is another constant
        assert block(axis_run([classifier(score=0.9, track="animal")], runs=CLASSIFIER_RUNS, host="plant", res=res)).association_level == "E4"

    def test_a_constant_counts_only_while_the_measurements_it_needs_are_recorded(self):
        res = with_constant("effector_prediction", "plant", self.CONSTANT, recorded=False)
        assert block(axis_run([classifier(score=0.9)], runs=CLASSIFIER_RUNS, host="plant", res=res)).association_level == "E4"

    def test_a_constant_never_lowers_a_classifier_below_its_cap(self):
        res = with_constant("effector_prediction", "plant", '{level: E5, min_score: null, measured: "2026-12-01", source: "t"}')
        assert block(axis_run([classifier()], runs=CLASSIFIER_RUNS, host="plant", res=res)).association_level == "E4"


# --------------------------------------------------------------------------- correlated sources count once


class TestCorrelatedSourcesCountOnce:
    def test_an_effectorp_row_and_a_row_tied_to_the_same_observation_are_one_support(self):
        rows = [classifier(feature_type="effector_prediction", correlated_with=["sscp_features"]), classifier(feature_type="virulence_prediction", level="E5", correlated_with=["sscp_features"])]
        found = block(axis_run(rows, runs=CLASSIFIER_RUNS))
        assert found.independent_supports == 1 and len(found.correlated_evidence_ids) == 1
        weaker = next(r for r in rows if r.feature_type == "virulence_prediction")
        assert found.correlated_evidence_ids == [weaker.evidence_id] and "1 correlated row(s) counted once" in found.summary
        # the strongest row of the pair is the one that counts
        assert found.association_level == "E4"

    def test_naming_the_other_annotator_ties_the_rows_in_either_direction(self):
        a = classifier(feature_type="effector_prediction")
        b = classifier(feature_type="virulence_prediction", level="E5", correlated_with=["effector_predict"])
        assert block(axis_run([a, b], runs=CLASSIFIER_RUNS)).independent_supports == 1
        c = classifier(feature_type="effector_prediction", correlated_with=["funvfpred"])
        d = classifier(feature_type="virulence_prediction", level="E5")
        assert block(axis_run([c, d], runs=CLASSIFIER_RUNS)).independent_supports == 1

    def test_rows_that_claim_independence_or_say_nothing_stay_separate(self):
        found = block(axis_run([classifier(), classifier(feature_type="virulence_prediction", level="E5"), phi(), family()], runs=CLASSIFIER_RUNS))
        assert found.independent_supports == 4 and found.correlated_evidence_ids == []
        # three families one protein carries are three supports
        three = block(axis_run([family(accession="PF05730"), family(accession="PF07249", label="Cerato-platanin"), family(accession="PF11327", label="Egh16-like virulence factor")]))
        assert three.independent_supports == 3

    def test_two_claims_of_one_phi_base_protein_are_one_support_and_two_proteins_are_two(self):
        one = block(axis_run([phi(accession="P1"), phi(accession="P1", phenotype="loss of pathogenicity", level="E2")]))
        assert one.independent_supports == 1 and len(one.correlated_evidence_ids) == 1
        assert block(axis_run([phi(accession="P1"), phi(accession="P2")])).independent_supports == 2

    def test_a_correlation_never_changes_the_association_or_the_level(self):
        rows = [phi(), classifier(correlated_with=["phibase"])]
        found = block(axis_run(rows, runs=CLASSIFIER_RUNS))
        assert found.independent_supports == 1 and found.association == "candidate" and found.association_level == "E3"


# --------------------------------------------------------------------------- the Starship cargo position


class TestTheStarshipPosition:
    def test_the_conjunction_is_in_exactly_the_shape_the_card_fixes_and_only_for_a_claim(self):
        result = axis_run([cargo(), phi(), family()])
        gene = gene_of(result)
        assert gene.summary.endswith(" Lies within Starship element SSB900001.1 (Prometheus) and carries sequence_similarity at E3 and sequence_model_match at E3.")
        found = block(result)
        assert found.cargo_element_id == "SSB900001.1" and found.cargo_element_family == "Prometheus" and found.cargo_assembly_accession == "SSB900001.1"
        assert found.evidence_kinds == ["curated_reference", "family", "cargo_position"] and len(found.evidence_ids) == 3
        # no family on the element: the parentheses go
        assert gene_of(axis_run([cargo(element_family=None), phi()])).summary.endswith("Lies within Starship element SSB900001.1 and carries sequence_similarity at E3.")
        # a cargo gene with no claim says its position in the block and not in the gene's summary, which is what it was
        without_claim = axis_run([cargo()])
        assert "Starship" not in gene_of(without_claim).summary and "Lies within Starship element SSB900001.1 (Prometheus)." in block(without_claim).summary
        assert gene_of(without_claim).summary == gene_of(axis_run([], genes=["G1"])).summary  # the gene's own text is what a gene with no row at all says
        # a tested negative is a claim against: no sentence of "carries"
        negative = axis_run([cargo(), phi(polarity="negative", phenotype="unaffected pathogenicity")])
        assert "carries" not in gene_of(negative).summary and "Lies within Starship element" in block(negative).summary

    def test_a_row_belongs_to_a_protein_and_a_gene_takes_its_own_by_locus_tag(self):
        # G1 and G2 carry one protein: the row names G1 only
        rows = [cargo("G1", locus_tags=["G1"]), cargo("G2", locus_tags=["G1"], protein="G1"), phi("G1")]
        result = axis_run(rows, genes=["G1", "G2"], keys={"G2": key("G1")})
        assert block(result, "G1").cargo_element_id == "SSB900001.1"
        assert block(result, "G2").cargo_element_id is None and "cargo_position" not in block(result, "G2").evidence_kinds
        assert block(result, "G2").association == block(result, "G1").association  # the virulence rows are the protein's
        # a row that names no locus is nobody's
        nobody = cargo("G1")
        nobody = nobody.model_copy(update={"qualifiers": {k: v for k, v in nobody.qualifiers.items() if k != "locus_tags"}})
        assert gene_of(axis_run([nobody, phi()])).virulence.cargo_element_id is None

    def test_a_gene_no_bgc_lists_has_its_block_like_any_other(self):
        result = axis_run([cargo("G1"), phi("G1")], genes=["G1"], outside={"G1"}, bgcs={BGC: []})
        gene = gene_of(result)
        assert gene.bgc_ids == [] and gene.virulence.cargo_element_id and gene.virulence.association == "candidate"

    def test_the_position_is_no_reason_of_any_decision(self):
        rows = [*function_rows(), phi(), family()]
        with_cargo = axis_run([*rows, cargo()])
        for gene in with_cargo.genes:
            text = json.dumps([gene.role, gene.summary, [c.model_dump(mode="json") for c in gene.conflicts], [f.model_dump(mode="json") for f in gene.flags]]).lower()
            assert "cargo" not in text, text
        assert block(with_cargo).cargo_element_id and block(with_cargo).association == "candidate"

    def test_a_bgc_takes_the_position_of_its_row_and_a_bgc_with_no_row_has_none(self):
        result = axis_run([phi()], bgc_rows={"context_ingest": [bgc_cargo()]})
        (summary,) = result.bgcs
        cargo_block = summary.starship_cargo
        assert isinstance(cargo_block, BgcStarshipCargo)
        assert (cargo_block.element, cargo_block.family, cargo_block.containment, cargo_block.element_source) == ("SSB900001.1", "Prometheus", "contained", "starbase_accession")
        # a report written before T823 carries the key of the removed whole-sequence BGC: the model ignores it rather than refuse the report
        assert "whole_sequence" not in BgcStarshipCargo.model_fields and BgcStarshipCargo.model_validate({**cargo_block.model_dump(mode="json"), "whole_sequence": True}) == cargo_block
        assert cargo_block.evidence_id in summary.context_rows and cargo_block.method == "funsuite-heuristic:test"
        assert result.summary["virulence"]["starship"]["bgcs_with_cargo_row"] == 1
        partial = axis_run([phi()], bgc_rows={"context_ingest": [bgc_cargo(containment="partial", fraction=0.4)]}).bgcs[0].starship_cargo
        assert (partial.containment, partial.overlap_fraction) == ("partial", 0.4)
        assert axis_run([phi()]).bgcs[0].starship_cargo is None  # a genome input is not assessable: no row, never "not cargo"
        with pytest.raises(ValueError, match="records the overlapping fraction"):
            BgcStarshipCargo(element="X", containment="partial", evidence_id="a" * 20, method="funsuite-heuristic:x")

    def test_a_bgc_that_is_cargo_changes_no_class_tier_detector_or_role(self):
        with_row = axis_run([phi()], bgc_rows={"context_ingest": [bgc_cargo()]})
        without = axis_run([phi()])
        a, b = with_row.bgcs[0].model_dump(mode="json"), without.bgcs[0].model_dump(mode="json")
        for field in ("starship_cargo", "context_rows"):
            a.pop(field), b.pop(field)
        assert a == b and [g.model_dump(mode="json") for g in with_row.genes] == [g.model_dump(mode="json") for g in without.genes]

    def test_no_sentence_the_axis_writes_says_the_forbidden_things(self):
        rows = [cargo(), phi(), family(), phi(polarity="negative", phenotype="unaffected pathogenicity", accession="P2"), classifier(correlated_with=["sscp_features"])]
        result = axis_run(rows, runs=CLASSIFIER_RUNS, bgc_rows={"context_ingest": [bgc_cargo()]})
        generated = [gene_of(result).summary, block(result).summary, block(result).association_withheld, json.dumps(result.summary["virulence"])]
        generated += [v for name, v in vars(vax).items() if isinstance(v, str)]
        generated += [text for text in _strings(yaml.safe_load(POLICIES)["policies"]["P19"])]
        for text in generated:
            for phrase in FORBIDDEN:
                assert phrase not in str(text).lower(), (phrase, text)
        assert "effector because" not in block(result).summary.lower()


def _strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)


# --------------------------------------------------------------------------- the axis sits beside the role


class TestTheAxisChangesNothingOfTheFunction:
    ROWS_OF_THE_AXIS = staticmethod(lambda gene="G1": [phi(gene), phi(gene, polarity="negative", phenotype="unaffected pathogenicity", accession="P9"), family(gene), family(gene, klass="effector_specific", accession="PF11584", label="ToxA"),
                                                        family(gene, klass="context_only", accession="PF00293"), classifier(gene), classifier(gene, feature_type="virulence_prediction", level="E5"), cargo(gene)])

    @pytest.mark.parametrize("host", ["unknown", "plant", "animal", "both"])
    @pytest.mark.parametrize("res", ["shipped", "gate_open"])
    def test_every_field_of_the_function_is_what_it_is_without_the_rows(self, host, res):
        resources = rc.load_resources() if res == "shipped" else gate_open()
        function = [*function_rows("G1"), *function_rows("G2")[:0], ev("interproscan_ingest", "domain", "PF00067", "G2", q_start=10, q_end=300, qualifiers={"member": "Pfam"})]
        extra = [*self.ROWS_OF_THE_AXIS("G1"), *self.ROWS_OF_THE_AXIS("G2")]
        genes = ["G1", "G2", "G3"]
        without = axis_run(function, genes=genes, runs=CLASSIFIER_RUNS, host=host, res=resources)
        with_axis = axis_run([*function, *extra], genes=genes, runs=CLASSIFIER_RUNS, host=host, res=resources)
        # T826: the only field the axis can change is the role, to `virulence`, from `supported` (G1: a gene with a confirmed E1 reference, a PHI-base hit and a family at E3; G2 is a P450, a role virulence never replaces)
        moved = assert_the_axis_changes_only_the_role(without.genes, with_axis.genes, resources)
        assert gene_of(with_axis, "G1").level == "E1" and gene_of(with_axis, "G2").virulence is not None
        assert moved == 1 and gene_of(with_axis, "G1").role == "virulence" and gene_of(without, "G1").role == "other_cellular"  # a confirmed E1 reference with no reaction class (the stand-in's database is not Swiss-Prot Fungi): P20 step 4d
        assert gene_of(with_axis, "G2").role == gene_of(without, "G2").role == "tailoring"
        # the BGC's counts of levels are the same too, and its counts of roles move the one gene
        assert [b.level_counts for b in without.bgcs] == [b.level_counts for b in with_axis.bgcs]

    def test_the_summary_text_is_the_functions_for_every_gene_without_a_cargo_conjunction(self):
        function = function_rows("G1")
        without = axis_run(function, runs=CLASSIFIER_RUNS)
        with_axis = axis_run([*function, *self.ROWS_OF_THE_AXIS()[:-1]], runs=CLASSIFIER_RUNS)
        assert gene_of(without).summary == gene_of(with_axis).summary

    def test_the_run_summary_is_the_same_but_for_its_own_virulence_block(self):
        function = function_rows("G1")
        a = axis_run(function, runs=CLASSIFIER_RUNS).summary
        b = axis_run([*function, *self.ROWS_OF_THE_AXIS()], runs=CLASSIFIER_RUNS).summary
        for name in ("by_role", "by_level", "by_class", "flags", "conflicts", "with_reaction_class"):
            assert a[name] == b[name], name


# --------------------------------------------------------------------------- the run summary


class TestTheRunSummary:
    def test_it_counts_by_association_and_kind_and_says_the_gate_and_the_host(self):
        rows = [phi("G1"), family("G1"), phi("G2", polarity="negative", phenotype="unaffected pathogenicity"), cargo("G3"), classifier("G4")]
        summary = axis_run(rows, genes=["G1", "G2", "G3", "G4", "G5"], runs=CLASSIFIER_RUNS, host="both").summary["virulence"]
        assert summary["status"] == "assessed" and summary["host_context"] == "both" and summary["policy"] == "P19" and summary["genes_with_block"] == 5
        assert summary["by_association"] == {"supported": 0, "candidate": 2, "tested_negative": 1, "none": 2, "not_assessed": 0}
        assert summary["by_evidence_kind"] == {"curated_reference": 2, "family": 1, "classifier": 1, "secretion": 0, "cargo_position": 1}
        gate = summary["release_gate"]
        assert gate["open"] is False and gate["host_track"] == "both" and gate["requires"] == ["1", "2", "3"] and gate["missing"] == ["1", "2", "3"] and gate["recorded"] == []
        assert gate["supported_withheld_genes"] == 1 and "no gene is supported" in gate["note"]
        assert summary["starship"] == {"genes_with_cargo_row": 1, "genes_with_cargo_and_a_claim": 0, "bgcs_with_cargo_row": 0}
        opened = axis_run(rows, genes=["G1", "G2", "G3", "G4", "G5"], runs=CLASSIFIER_RUNS, host="both", res=gate_open()).summary["virulence"]
        assert opened["release_gate"]["open"] is True and opened["by_association"]["supported"] == 1 and opened["release_gate"]["supported_withheld_genes"] == 0

    def test_a_gated_annotator_is_explained_from_the_report_alone(self):
        runs = [*ALL_DONE, done("phibase"), done("virulence_families"),
                _tool_run("effector_predict", "not_requested", "host context is animal; EffectorP's positive class does not occur in this input"),
                _tool_run("funvfpred", "not_requested", "host context undeclared (declare it with --host-context)")]
        summary = axis_run([phi()], runs=runs, host="animal").summary["virulence"]
        assert summary["annotators_ran"] == ["phibase", "virulence_families"]
        assert summary["annotators"]["effector_predict"]["state"] == "not_requested" and summary["annotators"]["funvfpred"]["state"] == "not_requested"
        gated = {item["annotator"]: item["reasons"] for item in summary["not_run"]}
        assert gated == {"effector_predict": ["host context is animal; EffectorP's positive class does not occur in this input"], "funvfpred": ["host context undeclared (declare it with --host-context)"]}

    def test_a_run_with_no_annotator_of_the_axis_says_so(self):
        summary = axis_run([function_rows()[0]], runs=ALL_DONE).summary["virulence"]
        assert summary["status"] == "not_assessed" and summary["genes_with_block"] == 0 and summary["by_association"]["none"] == 0
        assert {s["state"] for s in summary["annotators"].values()} == {"not_in_run"}


def _tool_run(annotator: str, status: str, reason: str):
    from funsuite_bgc_np.consolidation.models import AnnotationToolRun

    return AnnotationToolRun(annotator=annotator, tool="tool", tool_version="1", version_source="live", status=status, reason=reason)


# --------------------------------------------------------------------------- the contract and the exports


class TestTheContract:
    def test_the_models_refuse_what_the_axis_cannot_say(self):
        base = {"summary": "s", "rule_version": "1", "method": "funsuite-heuristic:virulence-axis"}
        VirulenceAnnotation(**base)  # every field is nullable
        for bad, says in (
            ({"association": "supported", "association_level": "E3", "evidence_kinds": ["classifier"]}, "not a classifier"),
            ({"association": "none", "association_level": "E3"}, "association_level"),
            ({"association": "candidate"}, "association_level"),
            ({"association": "supported", "association_level": "E3", "evidence_kinds": ["family"], "association_withheld": "x"}, "comes with candidate"),
            ({"evidence_kinds": ["family", "curated_reference"]}, "listed once each in the order"),
            ({"association": "none", "cargo_element_id": "X"}, "cargo_element_id"),
            ({"evidence_ids": ["b" * 20, "a" * 20]}, "sorted"),
            ({"correlated_evidence_ids": ["a" * 20]}, "rows of the block's evidence_ids"),
            ({"association": None, "independent_supports": 2}, "not assessed carries no support"),
            ({"level_raised_by_secretion": "classical"}, "level_raised_by_secretion"),
            ({"method": "upstream:tool@1"}, "funsuite-heuristic"),
            ({"summary": ""}, "template text"),
        ):
            with pytest.raises(ValueError, match=says):
                VirulenceAnnotation(**{**base, **bad})
        assert VIRULENCE_EVIDENCE_KINDS == ("curated_reference", "family", "classifier", "secretion", "cargo_position")

    def test_real_older_summaries_load_unchanged_with_the_block_null_and_export_nothing_of_it(self):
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
            assert "virulence" not in raw
            gene = GeneAnnotation.model_validate(raw)
            assert gene.virulence is None
            dumped = gene.model_dump(mode="json")
            assert {k: v for k, v in dumped.items() if k != "virulence"} == {k: dumped[k] for k in dumped if k != "virulence"}
            assert not set(gene_annotation_export_facts(gene)) & set(VIRULENCE_GENE_EXPORT_FIELDS)
            assert AnnotationFeature.of("S", "B", gene).cells()[ANNOTATION_FEATURE_COLUMNS.index("virulence_association") : ANNOTATION_FEATURE_COLUMNS.index("predicted_virulence_role") + 1] == ("", "", "", "", "")
        # a summary of a BGC without the block, and a dataset's BGC annotation read by the web's type
        bgc = BgcAnnotationSummary.model_validate({"bgc_id": "B", "locus_tags": [], "role_counts": {r: 0 for r in rc.ROLE_WORDS}, "level_counts": {f"E{n}": 0 for n in range(1, 6)}, "method": "funsuite-heuristic:annotation-reconcile"})
        assert bgc.starship_cargo is None and not {"starship_element", "starship_family", "starship_containment"} & set(bgc_annotation_export_facts(bgc))

    def test_the_gene_and_bgc_export_names_are_declared_once(self):
        assert VIRULENCE_GENE_EXPORT_FIELDS == ("fs_virulence_association", "fs_virulence_level", "fs_virulence_evidence_kinds", "fs_effector_candidate", "fs_predicted_virulence_role")
        assert set(VIRULENCE_GENE_EXPORT_FIELDS) <= set(GENE_ANNOTATION_EXPORT_FIELDS) and GENE_ANNOTATION_EXPORT_FIELDS[-1] == "fs_method"
        assert BGC_STARSHIP_EXPORT_FIELDS == ("starship_element", "starship_family", "starship_containment") and BGC_ANNOTATION_EXPORT_FIELDS[-1] == "annotation_method"
        assert {"virulence_association", "virulence_level", "virulence_evidence_kinds", "effector_candidate", "predicted_virulence_role"} <= set(ANNOTATION_FEATURE_COLUMNS)
        assert {"virulence_association", "virulence_level", "virulence_evidence_kinds", "effector_candidate", "predicted_virulence_role"} <= set(GENE_COLUMNS)

    def test_a_gene_and_a_bgc_export_the_block_in_every_format_and_say_nothing_for_an_axis_not_assessed(self):
        result = axis_run([cargo(), phi(), family(klass="effector_specific", accession="PF11584", label="Host-selective toxin ToxA")], host="plant", bgc_rows={"context_ingest": [bgc_cargo()]})
        gene = gene_of(result)
        facts = gene_annotation_export_facts(gene)
        assert facts["fs_virulence_association"] == "candidate" and facts["fs_virulence_level"] == "E3" and facts["fs_virulence_evidence_kinds"] == "curated_reference,family,cargo_position"
        assert facts["fs_effector_candidate"] == "false" and facts["fs_predicted_virulence_role"] == "Host-selective toxin ToxA" and facts["fs_method"] == gene.method
        assert list(virulence_export_facts(gene)) == [f for f in VIRULENCE_GENE_EXPORT_FIELDS]
        cells = dict(zip(ANNOTATION_FEATURE_COLUMNS, AnnotationFeature.of("S", BGC, gene).cells(), strict=True))
        assert (cells["virulence_association"], cells["virulence_level"], cells["virulence_evidence_kinds"], cells["effector_candidate"], cells["predicted_virulence_role"]) == (
            "candidate", "E3", "curated_reference;family;cargo_position", "false", "Host-selective toxin ToxA")
        bgc_facts = bgc_annotation_export_facts(result.bgcs[0])
        assert (bgc_facts["starship_element"], bgc_facts["starship_family"], bgc_facts["starship_containment"]) == ("SSB900001.1", "Prometheus", "contained")
        # the final output's rows, from the dataset's dict
        data = {"sample_id": "S", "bgcs": [{"consolidated_id": BGC, "genes": [{"locus_tag": "G1", "annotation": gene.model_dump(mode="json")}], "annotation": result.bgcs[0].model_dump(mode="json")}],
                "genes_outside_bgcs": []}
        (row,) = gene_rows(data)
        assert (row["virulence_association"], row["virulence_level"], row["virulence_evidence_kinds"], row["effector_candidate"], row["predicted_virulence_role"]) == (
            "candidate", "E3", "curated_reference;family;cargo_position", "false", "Host-selective toxin ToxA")
        (bgc_row,) = bgc_summary_rows(data, {})
        assert (bgc_row["starship_element"], bgc_row["starship_family"], bgc_row["starship_containment"]) == ("SSB900001.1", "Prometheus", "contained")
        # a block that assessed nothing writes no association (never "none" for "not assessed")
        position_only = gene_of(axis_run([cargo()], runs=ALL_DONE))
        assert gene_annotation_export_facts(position_only)["fs_virulence_evidence_kinds"] == "cargo_position" and "fs_virulence_association" not in gene_annotation_export_facts(position_only)
        assert (gene_rows({"sample_id": "S", "bgcs": [], "genes_outside_bgcs": [{"locus_tag": "G1", "annotation": position_only.model_dump(mode="json")}]})[0]["virulence_association"]) is None

    def test_a_gene_outside_every_bgc_exports_the_block_like_any_other(self):
        gene = gene_of(axis_run([cargo("G1"), phi("G1")], genes=["G1"], outside={"G1"}, bgcs={BGC: []}))
        (row,) = gene_rows({"sample_id": "S", "bgcs": [], "genes_outside_bgcs": [{"locus_tag": "G1", "annotation": gene.model_dump(mode="json")}]})
        assert row["bgc_id"] is None and row["in_bgc"] == "no" and row["virulence_association"] == "candidate" and row["virulence_evidence_kinds"] == "curated_reference;cargo_position"


# --------------------------------------------------------------------------- mutants a test must catch


def mutant_axis(monkeypatch, old: str, new: str) -> ModuleType:
    """:mod:`vax` with ``old`` replaced by ``new`` in its source (once), loaded as a module of its own and put in reconciliation's place."""
    source = Path(vax.__file__).read_text(encoding="utf-8")
    assert source.count(old) == 1, f"the mutant's text is not in virulence_axis.py once: {old!r}"
    name = "funsuite_bgc_np.bgc_annotate._virulence_axis_mutant"
    module = ModuleType(name)
    module.__package__ = "funsuite_bgc_np.bgc_annotate"
    module.__file__ = vax.__file__
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source.replace(old, new), vax.__file__, "exec"), module.__dict__)
    monkeypatch.setattr(rc, "vax", module)
    return module


MUTANTS = {
    "supported accepts a classifier": ("supported_rows = [r for r in positive if not r.classifier and _rank(r.level) <= ceiling]", "supported_rows = [r for r in positive if _rank(r.level) <= ceiling]"),
    "the release gate is ignored": ("        missing = rule.gate.missing_for_supported(host)\n        association =", "        missing = ()\n        association ="),
    "a tested negative is a positive row": ("positive = [r for r in axis if r.polarity == POSITIVE]", "positive = [r for r in axis if r.polarity in (POSITIVE, NEGATIVE)]"),
    "correlated sources are not folded": ("                or (a.reference_key is not None and a.reference_key == b.reference_key)\n", "                or False\n"),
    "a row below the floor makes a candidate": ("weak_rows = [r for r in positive if not r.classifier and ceiling < _rank(r.level) <= floor]", "weak_rows = [r for r in positive if not r.classifier and ceiling < _rank(r.level)]"),
    "effector_candidate on every host": ("if host in rule.effector_host_tracks and rule.family_annotator in tools_done:", "if rule.family_annotator in tools_done:"),
    "a row with no polarity is a claim": ("    return NO_CLAIM\n\n\ndef _row_level", "    return POSITIVE\n\n\ndef _row_level"),
    "a calibrated constant lowers a classifier": ("raised = _stronger(level, constant.level)", "raised = constant.level"),
    "the gene's own cargo row is any row of the protein": ('if rule.kind_of.get(row.feature_type) == "cargo_position" and locus_tag in (row.qualifiers.get("locus_tags") or ())', 'if rule.kind_of.get(row.feature_type) == "cargo_position"'),
    "the position is a kind of the association": ("kinds: set[str] = {\"cargo_position\"} if cargo is not None else set()", "kinds: set[str] = set()"),
}


class TestMutants:
    @pytest.mark.parametrize("name", sorted(MUTANTS))
    def test_a_mutant_of_the_rule_is_caught_by_the_tests_above(self, name, monkeypatch):
        """Each mutant changes one rule of ``virulence_axis.py``; the case that pins that rule gives a different answer under it."""
        old, new = MUTANTS[name]
        mutant_axis(monkeypatch, old, new)
        shipped = rc.load_resources()
        negative = phi(polarity="negative", phenotype="unaffected pathogenicity", accession="P2")
        outcomes = {
            # a classifier a measured constant raised to E3 is the one that could reach the supported grade
            "supported accepts a classifier": lambda: block(axis_run([classifier(score=0.9)], runs=CLASSIFIER_RUNS, host="plant", res=with_constant("effector_prediction", "plant", TestTheClassifierRises.CONSTANT))).association == "candidate",
            "the release gate is ignored": lambda: block(axis_run([phi()], res=shipped)).association == "candidate",
            "a tested negative is a positive row": lambda: block(axis_run([negative])).association == "tested_negative",
            "correlated sources are not folded": lambda: block(axis_run([phi(accession="P1"), phi(accession="P1", phenotype="loss of pathogenicity", level="E2")])).independent_supports == 1,
            "a row below the floor makes a candidate": lambda: block(axis_run([family(klass="context_only", accession="PF00293")])).association == "none",
            "effector_candidate on every host": lambda: block(axis_run([family(klass="effector_specific", accession="PF11584")], host="animal")).effector_candidate is None,
            "a row with no polarity is a claim": lambda: block(axis_run([phi(polarity=None)])).association == "none",
            "a calibrated constant lowers a classifier": lambda: block(axis_run([classifier()], runs=CLASSIFIER_RUNS, host="plant", res=with_constant("effector_prediction", "plant", '{level: E5, min_score: null, measured: "2026-12-01", source: "t"}'))).association_level == "E4",
            "the gene's own cargo row is any row of the protein": lambda: block(axis_run([cargo("G1", locus_tags=["G1"]), cargo("G2", locus_tags=["G1"], protein="G1"), phi("G1")], genes=["G1", "G2"], keys={"G2": key("G1")}), "G2").cargo_element_id is None,
            "the position is a kind of the association": lambda: block(axis_run([cargo()])).evidence_kinds == ["cargo_position"],
        }
        try:
            survived = outcomes[name]()
        except ValueError:  # the contract's own model refused what the mutant built: also a catch
            survived = False
        assert survived is False, f"the mutant {name!r} survived"


# --------------------------------------------------------------------------- a step run: the real annotator, the real runner, the real exports


@pytest.fixture
def registry():
    """The annotator registry, emptied for the test and restored after it: the stand-ins and the annotators under test are the only ones."""
    saved = dict(ANNOTATORS)
    ANNOTATORS.clear()
    yield ANNOTATORS
    ANNOTATORS.clear()
    ANNOTATORS.update(saved)


@pytest.fixture
def af293(tmp_path: Path) -> Path:
    """A results tree of the trimmed real Af293 chromosome 6 report (the context-ingest fixture), at layout 1."""
    return context_tests._tree(tmp_path)


def _planted_phibase(translations: list[str]) -> Any:
    """A stand-in of ``phibase`` (its id, in tests only): a positive PHI-base claim for the first proteins, a tested negative for one and a claim that is none for another."""

    def row(accession: str, phenotype: str, polarity: str, level: str) -> dict[str, Any]:
        return {
            "tool": "diamond", "tool_version": "2.2.8", "method": "upstream:diamond@2.2.8", "db_name": "phibase_animal", "db_version": "PHIbase_release_v4.19", "feature_type": "phi_hit",
            "feature_id": f"phibase_animal:{accession}:{phenotype.replace(' ', '_')}:same_genus", "feature_label": phenotype, "q_start": 5, "q_end": 90, "identity": 0.55, "q_coverage": 0.9, "t_coverage": 0.9,
            "evidence_class": "sequence_similarity", "level_hint": level,
            "qualifiers": {"polarity": polarity, "phenotype": phenotype, "phenotype_class": phenotype.replace(" ", "_"), "pathogen_species": "Aspergillus fumigatus", "host_kingdom": "animal", "pubmed": "9", "accession": accession},
        }

    by_translation = {
        translations[0]: [row("P1", "reduced virulence", "positive", "E3")],
        translations[1]: [row("P2", "unaffected pathogenicity", "negative", "E3")],
        translations[2]: [row("P3", "lethal", "none", "E4")],
    }
    return stand_in("phibase", by_translation)


class TestOnARealResultsTree:
    def run(self, sample: Path, registry, *, with_axis: bool, host: str = "unknown", first: tuple[str, ...] = ()):
        """``first``: locus tags whose proteins take the planted PHI-base claims (the fixture's order otherwise)."""
        records = list(context_tests.SeqIO.parse(str(context_tests.FIXTURE / "proteins.fasta"), "fasta"))
        records.sort(key=lambda r: r.id not in first)  # stable: the named genes first, each part in the fixture's order
        proteins = [str(r.seq) for r in records]
        annotators: list[Any] = [ContextIngest()]
        if with_axis:
            annotators.append(_planted_phibase(proteins))
            registry["phibase"] = type(annotators[-1])
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, annotators, cpus=2, host_context=host)

    def test_every_pre_card_role_level_class_and_ec_of_the_real_tree_is_byte_identical_with_the_axis_rows(self, af293, registry, tmp_path):
        before = self.run(af293, registry, with_axis=False)
        import shutil

        shutil.rmtree(af293 / "bgc_annotate")
        # T830: a gene BGC Mining calls a core gene keeps scaffold_biosynthesis, which the axis never replaces; the positive claim
        # goes to the first gene of the fixture whose role it may move
        movable = rc.load_resources().virulence.move_from_roles
        first = next(g.locus_tag for g in before.genes if g.role in movable)
        after = self.run(af293, registry, with_axis=True, host="both", first=(first,))
        assert len(before.genes) == len(after.genes) >= 60
        moved = assert_the_axis_changes_only_the_role(before.genes, after.genes, rc.load_resources())  # T826: the role, to virulence, from supported, and nothing else
        assert moved >= 1
        assert [x.level_counts for x in before.bgcs] == [x.level_counts for x in after.bgcs]
        blocks = [g.virulence for g in after.genes if g.virulence is not None]
        assert len(blocks) == len(after.genes)  # phibase finished: every gene is assessed
        # the shipped release gate is open for every host once measurement 3 is recorded (T688, 2026-11-07), so the planted PHI-base genes at E3 are `supported`, as they were `candidate` while it was closed
        assert {b.association for b in blocks} == {"supported", "tested_negative", "none"}
        assert all(g.virulence is None for g in before.genes if "phibase" not in g.tools_run)  # the baseline run reached no gene
        summary = after.metadata["reconciliation"]["virulence"]
        assert summary["host_context"] == "both" and summary["by_association"]["supported"] >= 1 and summary["annotators"]["phibase"]["state"] == "ran"
        assert summary["annotators"]["effector_predict"]["state"] == "not_in_run"

    def test_the_exports_carry_the_block_for_a_gene_of_a_bgc_and_nothing_for_a_tree_without_the_axis(self, af293, registry):
        after = self.run(af293, registry, with_axis=True)
        exports = af293 / "bgc_annotate" / "exports"
        with open(exports / "fungi_bgc_annotated_genes.tsv", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert list(rows[0])[: len(ANNOTATION_FEATURE_COLUMNS)] == list(ANNOTATION_FEATURE_COLUMNS)
        associations = {r["virulence_association"] for r in rows}
        assert {"supported", "tested_negative", "none"} <= associations
        supported = next(r for r in rows if r["virulence_association"] == "supported")
        assert supported["virulence_level"] == "E3" and supported["virulence_evidence_kinds"] == "curated_reference" and supported["effector_candidate"] == ""
        gff3 = (exports / "fungi_bgc_annotated.gff3").read_text(encoding="utf-8")
        assert "fs_virulence_association=supported" in gff3 and "fs_virulence_association=tested_negative" in gff3 and "fs_virulence_level=E3" in gff3
        genbank = "".join(p.read_text(encoding="utf-8") for p in sorted((exports / "clusters").glob("*.gbk")))
        assert '/fs_virulence_association="supported"' in genbank and '/fs_virulence_evidence_kinds="curated_reference"' in genbank
        with open(exports / "fungi_bgc_annotated.tsv", encoding="utf-8", newline="") as handle:
            header = next(csv.reader(handle, delimiter="\t"))
        # T694 put the resistance-candidate columns after the cargo position; T831 the host-localization ones after those
        assert header[-10:] == [*BGC_STARSHIP_EXPORT_FIELDS, *BGC_RESISTANCE_EXPORT_FIELDS, *BGC_HOST_LOCALIZATION_EXPORT_FIELDS, "annotation_method"]
        assert len(after.genes) == len(rows)

    def test_without_the_axis_nothing_of_it_is_exported_and_the_older_columns_are_what_they_were(self, af293, registry):
        self.run(af293, registry, with_axis=False)
        with open(af293 / "bgc_annotate" / "exports" / "fungi_bgc_annotated_genes.tsv", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert {r["virulence_association"] for r in rows} == {""} and {r["effector_candidate"] for r in rows} == {""}
        gff3 = (af293 / "bgc_annotate" / "exports" / "fungi_bgc_annotated.gff3").read_text(encoding="utf-8")
        assert "fs_virulence" not in gff3 and "fs_effector_candidate" not in gff3 and "fs_role=" in gff3


class TestTheServerCitesTheRowsOfTheBlock:
    def test_the_rows_endpoint_serves_the_rows_behind_the_axis_though_the_gene_cites_none_of_them(self, af293, registry):
        from funsuite_bgc_np.server.annotation_rows import gene_evidence_rows

        after = self.run_with_axis(af293, registry)
        gene = next(g for g in after.genes if g.virulence is not None and g.virulence.association == "supported")
        assert not set(gene.virulence.evidence_ids) & set(gene.evidence_ids)  # the axis rows decide no value of the gene
        served = gene_evidence_rows(af293, gene.bgc_ids[0])
        assert set(gene.virulence.evidence_ids) <= set(served["gene_rows"][gene.locus_tag])

    def run_with_axis(self, sample: Path, registry):
        return TestOnARealResultsTree().run(sample, registry, with_axis=True)
