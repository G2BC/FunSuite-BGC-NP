"""T474: the EC consensus, policy P17 (``docs/bgc_annotate.md`` §6.2 P17 and §23.12; board decision 58, U2).

``GeneAnnotation.ec`` holds an EC only when at least two independent method families support it; every other EC stays a vote
(``ec_votes``). The tests run reconciliation on synthetic evidence rows built through the contract's own model, with the ENZYME
checks stamped the way the runner stamps them (T489, :func:`ec_nomenclature.stamp_row`) against a small synthetic release, and
they cover: the card's example, each family and the REF depth table, the three vetoes, the T493 tie of an eggNOG EC to a
withheld KEGG ortholog, the contract (old reports load), the exports and the run summary. Mutants of ``ec_consensus.py`` that
each test class must catch close the file. Nothing here runs a tool or reads a results tree.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml
from enzyme_testkit import CLASSES, ENTRIES, entries_text

from funsuite_bgc_np import ec_nomenclature as ecn
from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import ec_consensus as ec_con
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate.annotator import ANNOTATORS
from funsuite_bgc_np.bgc_annotate.reconcile import BgcContext, GeneInput, reconcile
from funsuite_bgc_np.consolidation.models import (
    EC_CONSENSUS_METHOD,
    AnnotationEvidence,
    AnnotationToolRun,
    EcVote,
    EcVoteSource,
    GeneAnnotation,
    ec_support_words,
    gene_annotation_export_facts,
)
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

REPO = Path(__file__).resolve().parents[1]
RESOURCES = REPO / "src" / "funsuite_bgc_np" / "resources"
BGC = "BGC_001_NC_TEST.1"

#: The synthetic ENZYME release of T489's tests plus the numbers these tests use (their names are ENZYME's).
EXTRA_ENTRIES = (
    ("1.1.1.100", ("3-oxoacyl-[acyl-carrier-protein] reductase.",)),
    ("1.14.14.1", ("unspecific monooxygenase.",)),
    ("1.2.8.2", ("TEMPLATE: aldehyde dehydrogenase (FAD-independent).",)),  # as ENZYME's release of 04-Nov-2026 writes it (T751): a drafting marker
    ("2.3.1.85", ("fatty-acid synthase system.",)),
    ("2.3.1.86", ("fatty-acyl-CoA synthase system.",)),
    ("2.3.1.99", ("Deleted entry.",)),
    ("3.2.1.4", ("cellulase.",)),
    ("3.2.1.78", ("mannan endo-1,4-beta-mannosidase.",)),
    ("4.4.1.14", ("1-aminocyclopropane-1-carboxylate synthase.",)),
)
EXTRA_CLASSES = "1.14.14.-    With reduced flavin or flavoprotein as one donor, and incorporation of one atom of oxygen.\n"
NOM = ecn.Nomenclature.from_text(entries_text(ENTRIES + EXTRA_ENTRIES), CLASSES.replace("2. -. -.-  Transferases.", EXTRA_CLASSES + "2. -. -.-  Transferases.", 1))


def key(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()


def _evidence_class(annotator: str, feature_type: str) -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[feature_type].emitters if e.annotator == annotator)


def ev(annotator: str, feature_type: str, feature_id: str, gene: str = "G1", *, level_hint: str = "E3", qualifiers: dict[str, Any] | None = None, heuristic: bool = False, tool: str = "tool", **fields: Any) -> AnnotationEvidence:
    tool, method = ("funsuite", "funsuite-heuristic:test") if heuristic else (tool, f"upstream:{tool}@1")
    return AnnotationEvidence.create(
        locus_tag=gene,
        bgc_ids=[BGC],
        seq_key=key(gene),
        annotator=annotator,
        tool=tool,
        tool_version="1",
        method=method,
        feature_type=feature_type,
        feature_id=feature_id,
        evidence_class=_evidence_class(annotator, feature_type),
        level_hint=level_hint,
        qualifiers=qualifiers or {},
        **fields,
    )


def stamped(feature_id: str, qualifiers: dict[str, Any], places: tuple[str, ...], nomenclature: ecn.Nomenclature = NOM) -> dict[str, Any]:
    """The qualifiers of a row after the runner's ENZYME check (T489), made by the runner's own function."""
    row, _ = ecn.stamp_row({"feature_id": feature_id, "qualifiers": dict(qualifiers)}, places, nomenclature)
    return row["qualifiers"]


# ---- the rows of the four families ------------------------------------------------------------------------------------


def egg_ec(ec: str, gene: str = "G1") -> AnnotationEvidence:
    """ORTH: an eggNOG-mapper ``ec_number`` row (``EC:<number>``), checked against the synthetic release."""
    return ev("eggnog_mapper", "ec_number", f"EC:{ec}", gene, qualifiers=stamped(f"EC:{ec}", {}, ("feature_id",)))


def hitec_ec(ec: str, probability: float = 0.9, gene: str = "G1") -> AnnotationEvidence:
    """ML: a HIT-EC ``ec_prediction`` row (a complete EC, or a partial one: ``3.2.1.-``)."""
    return ev(
        "ec_predictor_hitec",
        "ec_prediction",
        f"EC:{ec}",
        gene,
        level_hint="E4",
        score=probability,
        score_kind="probability",
        qualifiers=stamped(f"EC:{ec}", {"ec": ec}, ("feature_id",)),
    )


def ref_ec(
    ecs: list[str],
    identity: float,
    gene: str = "G1",
    *,
    coverage: float = 0.9,
    accession: str = "P00001",
    database: str = "swissprot_fungi",
    experimental_ecs: list[str] | None = None,
    activity: bool = True,
    transferable: list[str] | None = None,
    experimental: bool | None = None,
    withheld: str | None = None,
    relation: str | None = None,
) -> AnnotationEvidence:
    """REF: a Swiss-Prot Fungi ``ref_hit`` with ECs (the E3 identity and coverages, not an E1 candidate). ``activity`` is T468's function
    flag (a shown activity: every EC transfers); without one, ``transferable`` lists the ECs that transfer (default: the experimental
    ones, ``experimental_ecs``); ``experimental`` is the level flag (default: an activity or an experimental EC); ``relation`` (T437) the
    ``taxon_relation`` the annotator writes (``None``: a row written before the card)."""
    if transferable is None:
        transferable = list(ecs) if activity else list(experimental_ecs or [])
    if experimental is None:
        experimental = activity or bool(experimental_ecs)
    return ev(
        "reference_homology",
        "ref_hit",
        f"{database}:{accession}",
        gene,
        level_hint="E3" if identity >= 0.30 else "E4",
        identity=identity,
        q_coverage=coverage,
        t_coverage=coverage,
        db_name=database,
        db_version="1",
        qualifiers=stamped(
            f"{database}:{accession}",
            {
                "database": "Swiss-Prot Fungi",
                "name": f"reference {accession}",
                "e1_candidate": False,
                "experimental": experimental,
                "experimental_activity": activity,
                "ec_transferable": transferable,
                **({"function_withheld": withheld} if withheld else {}),
                **({"taxon_relation": relation} if relation else {}),
                "ec": ecs,
                "ec_evidence": {ec: ["ECO:0000269"] for ec in experimental_ecs or []},
                "ec_experimental": experimental_ecs or [],
                "mibig_category": [],
                "mite_reaction": [],
            },
            ("qualifiers.ec",),
        ),
    )


def dbcan_sub(family: str, ecs: list[str], gene: str = "G1") -> AnnotationEvidence:
    """FAM: a dbCAN-sub ``cazy_subfamily`` row with its characterised members' ECs."""
    q = {"family": family.split("_")[0], "substrates": [], "ec": [{"ec": ec, "count": 3} for ec in ecs], "composition": []}
    return ev("dbcan", "cazy_subfamily", family, gene, q_start=10, q_end=200, qualifiers=stamped(family, q, ("qualifiers.ec",)))


def cupp_ec(group: str, family: str, ecs: list[str], gene: str = "G1") -> AnnotationEvidence:
    """FAM: a CUPP ``cupp_group`` row; CUPP writes its ECs as ``<family>:<number>``."""
    q = {"family": family, "ec_best": [f"{family}:{ec}" for ec in ecs[:1]], "ec_full": [f"{family}:{ec}" for ec in ecs]}
    return ev("cupp", "cupp_group", group, gene, q_start=10, q_end=200, qualifiers=stamped(group, q, ("qualifiers.ec_best", "qualifiers.ec_full")))


def pfam(accession: str, gene: str = "G1", start: int = 10, end: int = 200) -> AnnotationEvidence:
    return ev("interproscan_ingest", "domain", accession, gene, q_start=start, q_end=end, qualifiers={"member": "Pfam"})


def integrity(accession: str, status: str, gene: str = "G1") -> AnnotationEvidence:
    return ev("catalytic_integrity", "integrity_status", f"{accession}:{status}", gene, heuristic=True)


def dbcan_family(family: str, gene: str = "G1") -> AnnotationEvidence:
    return ev("dbcan", "cazy_family", family, gene, qualifiers={"family": family})


def tf_candidate(gene: str = "G1") -> AnnotationEvidence:
    return ev("transcription_factors", "tf_candidate", "tf", gene, qualifiers={}, level_hint="E3")


def egg_ko(ko: str, gene: str = "G1") -> AnnotationEvidence:
    return ev("eggnog_mapper", "kegg_ko", ko, gene)


def kofam_ko(ko: str, gene: str = "G1", *, ratio: float | None, ecs: list[str] | None = None, definition: str = "") -> AnnotationEvidence:
    """A KofamScan row of ``ko``: an assigned ``kegg_ko`` at a ratio of 1.0 or more (its definition's ECs stamped), else a
    ``kegg_ko_candidate`` (``None``: KOfam gives the KO no threshold)."""
    assigned = ratio is not None and ratio >= 1.0
    q = {"assigned": assigned, "threshold": None if ratio is None else round(300.0 / ratio, 2), "score_ratio": ratio, "ko_definition": definition, "ec_from_definition": ecs or []}
    if assigned:
        q = stamped(ko, q, ("qualifiers.ec_from_definition",))
    return ev("kofamscan", "kegg_ko" if assigned else "kegg_ko_candidate", ko, gene, level_hint="E3" if assigned else "E4", score=300.0, score_kind="bitscore", qualifiers=q)


def done(annotator: str, tool: str = "tool") -> AnnotationToolRun:
    return AnnotationToolRun(annotator=annotator, tool=tool, tool_version="1", version_source="live", keys_searched=1, keys_with_rows=1, status="done")


ALL_DONE = [
    done(name)
    for name in (
        "antismash_harvest",
        "interproscan_ingest",
        "context_ingest",
        "reference_homology",
        "eggnog_mapper",
        "kofamscan",
        "dbcan",
        "cupp",
        "ec_predictor_hitec",
        "merops",
        "tcdb",
        "transcription_factors",
        "catalytic_integrity",
        "p450",
    )
]


def run(rows: list[AnnotationEvidence], genes: list[str] | None = None, *, tool_runs: list[AnnotationToolRun] | None = None, nomenclature: ecn.Nomenclature | None = NOM, res: rc.Resources | None = None):
    genes = genes or list(dict.fromkeys(row.locus_tag for row in rows)) or ["G1"]
    by_key: dict[str, list[AnnotationEvidence]] = {}
    for row in rows:
        by_key.setdefault(str(row.seq_key), []).append(row)
    return reconcile(
        [GeneInput(tag, None, (BGC,), key(tag), None) for tag in genes],
        [BgcContext(BGC, tuple(genes), None)],
        by_key,
        {},
        ALL_DONE if tool_runs is None else tool_runs,
        bgc_searchers={"antismash_harvest", "context_ingest"},
        res=res,
        nomenclature=nomenclature,
    )


def gene_of(result, tag: str = "G1") -> GeneAnnotation:
    return next(gene for gene in result.genes if gene.locus_tag == tag)


def votes_of(gene: GeneAnnotation) -> dict[str, EcVote]:
    return {vote.ec: vote for vote in gene.ec_votes}


def triple(gene: GeneAnnotation) -> list[tuple[str, str, str]]:
    return [(vote.ec, vote.status, "+".join(vote.families)) for vote in gene.ec_votes]


@pytest.fixture(autouse=True)
def _defaults(monkeypatch):
    """Each test starts from the settings as the defaults set them."""
    for name, value in (
        ("reconcile_merops_min_unit_coverage", 0.5),
        ("reconcile_class_from_capped_rows", False),
        ("reconcile_p7_family_level", True),
        ("reconcile_ignored_reference_databases", []),
        ("reconcile_ignored_annotators", []),
        ("reconcile_ignored_interproscan_members", []),
        ("ec_consensus_min_families", 2),
        ("ec_consensus_min_depth", 3),
        ("ec_consensus_block_on_degraded", True),
        ("ec_ml_min_probability", 0.4),
        ("ec_ref_min_coverage", 0.80),
        ("ec_ref_require_shown_activity", True),
        ("ec_depth_default_relation", "R4"),
    ):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], name, value)


# --------------------------------------------------------------------------- the rule as data


class TestTheRuleIsData:
    def test_p17_is_in_the_policies_with_its_four_families_in_order(self):
        res = rc.load_resources()
        assert res.ec_rule is not None
        assert res.ec_rule.method == EC_CONSENSUS_METHOD == "funsuite-heuristic:ec-consensus" and res.ec_rule.rule_version == "2"
        assert [f.id for f in res.ec_rule.families] == ["ORTH", "REF", "ML", "FAM"]
        assert [f.kind for f in res.ec_rule.families] == ["orthology", "reference", "prediction", "family"]
        version = yaml.safe_load((RESOURCES / rc.POLICIES_FILE).read_text())["version"]
        assert res.policy("P17")["rule"] and tuple(int(part) for part in version.split(".")) >= (1, 15, 0)  # P17 came with 1.15.0

    def test_every_member_names_the_places_its_annotator_declares_in_ec_fields(self):
        """The runner stamps the places an annotator declares; the policies read those same places."""
        from funsuite_bgc_np import bgc_annotate  # noqa: F401  (registers the annotators)

        res = rc.load_resources()
        for family in res.ec_rule.families:
            for member in family.members:
                declared = ANNOTATORS[member.annotator].ec_fields
                assert declared.get(member.feature_type) == member.places, (family.id, member.annotator)

    def test_the_numbers_are_the_settings_and_they_enter_the_version(self, monkeypatch):
        res = rc.load_resources()
        before = rc.reconciliation_version(res, rc.thresholds())
        keys = ("ec_consensus_min_families", "ec_consensus_min_depth", "ec_consensus_block_on_degraded", "ec_ml_min_probability", "ec_ref_min_coverage", "ec_ref_require_shown_activity", "ec_depth_default_relation", "ec_depth_by_relation")
        assert set(keys) <= set(rc.THRESHOLD_KEYS)
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "ec_ml_min_probability", 0.5)
        assert rc.reconciliation_version(res, rc.thresholds()) != before

    def test_decision_56s_depth_table_is_in_the_defaults_exactly(self):
        table = TOOL_DEFAULTS["bgc_annotate"]["ec_depth_by_relation"]
        assert table == {
            "R0": [[0.98, 4]],
            "R1": [[0.80, 4], [0.60, 3]],
            "R2": [[0.70, 4], [0.50, 3], [0.40, 2]],
            "R3": [[0.70, 4], [0.50, 3], [0.40, 2]],
            "R4": [[0.60, 3], [0.40, 2]],
        }
        assert TOOL_DEFAULTS["bgc_annotate"]["ec_depth_default_relation"] == "R4"

    @pytest.mark.parametrize(
        ("relation", "identity", "digits"),
        [
            ("R0", 1.0, 4), ("R0", 0.98, 4),
            ("R1", 0.95, 4), ("R1", 0.80, 4), ("R1", 0.79, 3), ("R1", 0.60, 3), ("R1", 0.59, 0),
            ("R2", 0.70, 4), ("R2", 0.69, 3), ("R2", 0.50, 3), ("R2", 0.49, 2), ("R2", 0.40, 2), ("R2", 0.39, 0),
            ("R3", 0.70, 4), ("R3", 0.45, 2),
            ("R4", 0.99, 3), ("R4", 0.60, 3), ("R4", 0.59, 2), ("R4", 0.40, 2), ("R4", 0.39, 0),
            ("not_assessed", 1.0, 3), ("not_assessed", 0.55, 2), ("not_assessed", 0.30, 0),  # no relation recorded: the R4 row
            ("R5", 0.99, 3),  # decision 56 gives R5 no row: the default relation's
        ],
    )
    def test_the_reference_depth_follows_decision_56(self, relation, identity, digits):
        values = TOOL_DEFAULTS["bgc_annotate"]
        assert ec_con.reference_digits(identity, relation, values["ec_depth_by_relation"], values["ec_depth_default_relation"]) == digits

    def test_a_policy_that_breaks_its_own_rules_is_refused(self):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        for old, new, message in (
            ("annotator: ec_predictor_hitec, feature_type: ec_prediction", "annotator: nobody, feature_type: ec_prediction", "no annotator"),
            ("kind: prediction", "kind: guess", "kind is one of"),
            ("min_families: ec_consensus_min_families", "min_families: nothing", "min_families names no setting"),
            ("class_level: E3", "class_level: E9", "vetoes.class_level"),
            ("database: swissprot_fungi}", "}", "names its database"),
            ("ORTH:\n        label: orthology", "orth:\n        label: orthology", "2 to 8 capital letters"),
            ("method: funsuite-heuristic:ec-consensus", "method: funsuite-heuristic:other", "P17 method"),
        ):
            assert old in text, old
            with pytest.raises(rc.ReconciliationResourceError, match=message):
                rc.parse_resources(
                    text.replace(old, new, 1),
                    (RESOURCES / rc.CLASS_MAP_FILE).read_text(),
                    (RESOURCES / rc.KO_FILE).read_text(),
                    (RESOURCES / "tf" / "te_domains.tsv").read_text(),
                    (RESOURCES / "kegg" / "ko_specificity.tsv").read_text(),
                )


# --------------------------------------------------------------------------- the card's rule on synthetic rows


class TestTheConsensus:
    def test_the_cards_example_the_partial_ec_is_accepted_and_the_compound_specific_ec_is_not(self):
        """ORTH proposes 2.3.1.161, ML 2.3.1.86 and REF (identity 0.65, R4) 2.3.1.85 cut to 2.3.1.-: the accepted EC is 2.3.1.-."""
        rows = [pfam("PF00109"), egg_ec("2.3.1.161"), hitec_ec("2.3.1.86"), ref_ec(["2.3.1.85"], 0.65)]
        gene = gene_of(run(rows))
        assert gene.ec == ["EC:2.3.1.-"] and gene.ec_rule_version == "2"
        assert triple(gene) == [("EC:2.3.1.-", "accepted", "ORTH+REF+ML"), ("EC:2.3.1.86", "single_family", "ML"), ("EC:2.3.1.161", "single_family", "ORTH")]
        accepted = votes_of(gene)["EC:2.3.1.-"]
        assert accepted.depth == 3 and accepted.enzyme_name == "Transferring groups other than amino-acyl groups"
        assert {(s.family, s.ec) for s in accepted.sources} == {("ORTH", "EC:2.3.1.161"), ("REF", "EC:2.3.1.-"), ("ML", "EC:2.3.1.86")}
        assert all(len(s.evidence_id) == 20 for s in accepted.sources)
        assert set(gene.evidence_ids) >= {s.evidence_id for vote in gene.ec_votes for s in vote.sources}
        assert "EC numbers (P17 consensus): EC:2.3.1.- (ORTH+REF+ML)." in gene.summary and "Not accepted (one family): EC:2.3.1.86 (ML), EC:2.3.1.161 (ORTH)." in gene.summary

    def test_an_ec_never_raises_a_level_or_gives_a_role(self):
        with_ec = gene_of(run([pfam("PF00109"), egg_ec("2.3.1.161"), hitec_ec("2.3.1.161")]))
        without = gene_of(run([pfam("PF00109")]))
        assert with_ec.ec == ["EC:2.3.1.161"]
        assert (with_ec.role, with_ec.level, with_ec.protein_class, with_ec.reaction_class, with_ec.integrity) == (without.role, without.level, without.protein_class, without.reaction_class, without.integrity)
        only_ec = gene_of(run([egg_ec("2.3.1.161"), hitec_ec("2.3.1.161")]))
        assert only_ec.ec == ["EC:2.3.1.161"] and (only_ec.role, only_ec.level) == ("unknown", "E5")  # nothing informs the level

    def test_orthology_alone_gives_no_ec_however_many_of_its_members_agree(self):
        rows = [egg_ec("3.2.1.4"), kofam_ko("K00001", ratio=1.5, ecs=["3.2.1.4"])]
        gene = gene_of(run(rows))
        assert gene.ec == [] and triple(gene) == [("EC:3.2.1.4", "single_family", "ORTH")]
        assert {s.annotator for s in gene.ec_votes[0].sources} == {"eggnog_mapper", "kofamscan"}  # two members, one vote

    def test_orthology_and_ml_agreeing_on_a_complete_ec_accept_it_and_name_it(self):
        gene = gene_of(run([pfam("PF00067"), egg_ec("1.14.14.1"), hitec_ec("1.14.14.1")]))
        assert gene.ec == ["EC:1.14.14.1"]
        vote = gene.ec_votes[0]
        assert (vote.status, vote.families, vote.depth, vote.enzyme_name) == ("accepted", ["ORTH", "ML"], 4, "unspecific monooxygenase")
        assert ec_support_words(gene) == ["EC:1.14.14.1[ORTH+ML]"]

    def test_the_family_of_a_kofamscan_assigned_ko_is_orthology_too(self):
        gene = gene_of(run([pfam("PF00067"), kofam_ko("K00493", ratio=2.0, ecs=["1.14.14.1"]), hitec_ec("1.14.14.1")]))
        assert triple(gene) == [("EC:1.14.14.1", "accepted", "ORTH+ML")]

    def test_a_support_comes_from_a_descendant_too_so_two_families_on_different_numbers_accept_their_parent(self):
        gene = gene_of(run([pfam("PF00109"), egg_ec("2.3.1.161"), hitec_ec("2.3.1.86")]))
        assert gene.ec == ["EC:2.3.1.-"]
        assert [(v.ec, v.status) for v in gene.ec_votes] == [("EC:2.3.1.-", "accepted"), ("EC:2.3.1.86", "single_family"), ("EC:2.3.1.161", "single_family")]

    def test_an_accepted_complete_ec_covers_its_accepted_parent(self):
        gene = gene_of(run([pfam("PF00109"), egg_ec("2.3.1.161"), hitec_ec("2.3.1.161"), ref_ec(["2.3.1.161"], 0.9)]))
        assert gene.ec == ["EC:2.3.1.161"]  # the depth-3 node REF gives is covered by the complete EC two others also name
        assert triple(gene) == [("EC:2.3.1.161", "accepted", "ORTH+ML")]

    def test_a_gene_keeps_each_of_two_unrelated_accepted_ecs(self):
        rows = [pfam("PF00109"), pfam("PF00106"), egg_ec("2.3.1.161"), hitec_ec("2.3.1.161"), egg_ec("1.1.1.100"), hitec_ec("1.1.1.100")]
        assert gene_of(run(rows)).ec == ["EC:1.1.1.100", "EC:2.3.1.161"]

    def test_a_partial_ec_of_three_fields_from_ml_counts_and_one_of_two_never_does(self):
        gene = gene_of(run([egg_ec("3.2.1.4"), hitec_ec("3.2.1.-")]))
        assert gene.ec == ["EC:3.2.1.-"] and gene.ec_votes[0].enzyme_name == "Glycosidases, i.e. enzymes hydrolyzing O- and S-glycosyl compounds"
        shallow = gene_of(run([egg_ec("3.2.1.4"), hitec_ec("3.2.-.-")]))
        assert shallow.ec == [] and triple(shallow) == [("EC:3.2.1.4", "single_family", "ORTH")]  # 3.2.-.- is never reported, nor listed

    def test_the_minimum_number_of_families_is_a_setting(self, monkeypatch):
        rows = [pfam("PF00067"), egg_ec("1.14.14.1"), hitec_ec("1.14.14.1"), dbcan_sub("GH5_7", ["1.14.14.1"])]
        assert gene_of(run(rows)).ec == ["EC:1.14.14.1"]
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "ec_consensus_min_families", 3)
        three = gene_of(run(rows))
        assert three.ec == ["EC:1.14.14.1"] and triple(three) == [("EC:1.14.14.1", "accepted", "ORTH+ML+FAM")]
        two = gene_of(run(rows[:3]))
        assert two.ec == [] and triple(two) == [("EC:1.14.14.1", "single_family", "ORTH+ML")]  # fewer than the three now needed
        assert "Not accepted (fewer than 3 families): EC:1.14.14.1 (ORTH+ML)." in two.summary
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "ec_consensus_min_families", 1)
        with pytest.raises(rc.ReconciliationResourceError, match="at least 2 families"):
            rc.parse_resources(
                (RESOURCES / rc.POLICIES_FILE).read_text(), (RESOURCES / rc.CLASS_MAP_FILE).read_text(), (RESOURCES / rc.KO_FILE).read_text(),
                (RESOURCES / "tf" / "te_domains.tsv").read_text(), (RESOURCES / "kegg" / "ko_specificity.tsv").read_text(),
            )

    def test_the_minimum_depth_is_a_setting(self, monkeypatch):
        rows = [egg_ec("3.2.1.4"), hitec_ec("3.2.-.-")]
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "ec_consensus_min_depth", 2)
        assert gene_of(run(rows)).ec == ["EC:3.2.-.-"]

    def test_a_row_is_deterministic_whatever_the_order_of_the_rows(self):
        rows = [pfam("PF00109"), egg_ec("2.3.1.161"), hitec_ec("2.3.1.86"), ref_ec(["2.3.1.85"], 0.65), dbcan_sub("GH5_7", ["3.2.1.4"])]
        first = gene_of(run(rows)).model_dump_json()
        assert gene_of(run(list(reversed(rows)))).model_dump_json() == first
        assert gene_of(run(rows)).model_dump_json() == first


class TestTheReferenceFamily:
    """REF: the best Swiss-Prot Fungi hit with both coverages at 0.80, its ECs cut to decision 56's depth (R4 row for a hit with no taxon relation)."""

    def test_at_identity_065_the_reference_supports_depth_three_only(self):
        gene = gene_of(run([pfam("PF00067"), egg_ec("1.14.14.1"), ref_ec(["1.14.14.1"], 0.65)]))
        assert gene.ec == ["EC:1.14.14.-"]
        by_ec = votes_of(gene)
        assert by_ec["EC:1.14.14.-"].families == ["ORTH", "REF"] and by_ec["EC:1.14.14.1"].status == "single_family"
        ref_source = next(s for s in by_ec["EC:1.14.14.-"].sources if s.family == "REF")
        assert ref_source.ec == "EC:1.14.14.-" and "3 EC field(s) by the EC depth table's R4 row (taxon relation not assessed)" in (ref_source.note or "")
        assert "1.14.14.1 cut to 1.14.14.-" in (ref_source.note or "")

    def test_a_self_hit_at_identity_one_still_gives_three_fields_until_the_taxon_relation_is_built(self):
        """The R4 row applies while the relation is ``not_assessed``: even a hit at 1.0 proposes 1.14.14.-, so with ML naming
        the complete EC the accepted node is the parent REF and ML both support, and the complete EC stays a single-family vote."""
        gene = gene_of(run([pfam("PF00067"), ref_ec(["1.14.14.1"], 1.0), hitec_ec("1.14.14.1")]))
        assert gene.ec == ["EC:1.14.14.-"]
        assert triple(gene) == [("EC:1.14.14.-", "accepted", "REF+ML"), ("EC:1.14.14.1", "single_family", "ML")]
        with_orth = gene_of(run([pfam("PF00067"), ref_ec(["1.14.14.1"], 1.0), hitec_ec("1.14.14.1"), egg_ec("1.14.14.1")]))
        assert with_orth.ec == ["EC:1.14.14.1"]  # a second family on the complete EC accepts it; the parent is covered

    @pytest.mark.parametrize(
        ("relation", "identity", "fields"),
        [
            ("R0", 0.99, 4),  # the genome's own record
            ("R1", 0.85, 4),
            ("R1", 0.65, 3),
            ("R2", 0.75, 4),
            ("R3", 0.55, 3),
            ("R4", 0.65, 3),  # another family: three fields only from 0.60
            ("R5", 0.99, 3),  # no row of its own: the default relation's (R4)
            ("not_assessed", 0.99, 3),
        ],
    )
    def test_the_depth_follows_the_taxon_relation_of_the_row_t437(self, relation, identity, fields):
        """T437: the hit's ``taxon_relation`` qualifier picks decision 56's row; the same hit at the same identity gives more fields to the
        genome's own record or species than to a distant relative, and the note says which row and which relation."""
        gene = gene_of(run([pfam("PF00067"), ref_ec(["1.14.14.1"], identity, relation=relation), hitec_ec("1.14.14.1")]))
        source = next(s for vote in gene.ec_votes for s in vote.sources if s.family == "REF")
        assert ec_con.ecn.depth(source.ec) == fields
        words = {"R5": "R4 row (relation R5, other, has no row of its own)", "not_assessed": "R4 row (taxon relation not assessed)"}
        assert words.get(relation, f"{relation} row (") in (source.note or "")

    def test_the_depth_two_row_proposes_nothing_reportable(self):
        gene = gene_of(run([egg_ec("1.14.14.1"), ref_ec(["1.14.14.1"], 0.55)]))
        assert gene.ec == [] and [v.ec for v in gene.ec_votes] == ["EC:1.14.14.1"]
        result = run([egg_ec("1.14.14.1"), ref_ec(["1.14.14.1"], 0.55)])
        assert result.summary["ec_consensus"]["proposals_under_min_depth"] == 1

    def test_under_identity_040_the_reference_proposes_nothing(self):
        gene = gene_of(run([pfam("PF00067"), egg_ec("1.14.14.1"), ref_ec(["1.14.14.1"], 0.35)]))
        assert gene.ec == [] and triple(gene) == [("EC:1.14.14.1", "single_family", "ORTH")]

    def test_a_hit_under_the_coverage_floor_is_not_the_best_hit_that_votes(self):
        gene = gene_of(run([pfam("PF00067"), egg_ec("1.14.14.1"), ref_ec(["1.14.14.1"], 0.9, coverage=0.79)]))
        assert gene.ec == []
        better = gene_of(run([pfam("PF00067"), egg_ec("1.14.14.1"), ref_ec(["1.14.14.1"], 0.9, coverage=0.79), ref_ec(["1.14.14.1"], 0.62, accession="P2")]))
        assert better.ec == ["EC:1.14.14.-"]

    def test_only_the_best_hit_votes_and_a_hit_without_an_ec_proposes_nothing(self):
        rows = [pfam("PF00067"), egg_ec("1.14.14.1"), ref_ec([], 0.9, accession="P1"), ref_ec(["1.14.14.1"], 0.7, accession="P2")]
        assert gene_of(run(rows)).ec == []  # the closest characterised protein is no enzyme with an EC: the weaker hit does not stand in
        assert gene_of(run([pfam("PF00067"), egg_ec("1.14.14.1"), ref_ec(["1.14.14.1"], 0.7, accession="P2")])).ec == ["EC:1.14.14.-"]

    def test_only_swiss_prot_fungi_votes(self):
        rows = [pfam("PF00067"), egg_ec("1.14.14.1"), ref_ec(["1.14.14.1"], 0.9, database="mite")]
        assert gene_of(run(rows)).ec == []

    def test_the_evidence_codes_of_the_references_ec_are_recorded(self):
        gene = gene_of(run([pfam("PF00067"), egg_ec("1.14.14.1"), ref_ec(["1.14.14.1"], 0.7, experimental_ecs=["1.14.14.1"])]))
        note = next(s.note for s in votes_of(gene)["EC:1.14.14.-"].sources if s.family == "REF")
        assert "experimental in Swiss-Prot" in note and "ECO:0000269" in note

    def test_a_reference_that_shows_no_activity_proposes_no_ec_and_the_summary_says_why(self):
        """T468 (decision 61): the REF family proposes only the ECs that transfer. A reference that gives the level E1 on a phenotype
        proposes none, so an EC that only ORTH proposes is no consensus."""
        why = "its Swiss-Prot entry has experimental evidence of a phenotype, not of an activity"
        reference = ref_ec(["1.14.14.1"], 0.7, activity=False, experimental=True, withheld=why)
        result = run([pfam("PF00067"), egg_ec("1.14.14.1"), reference])
        gene = gene_of(result)
        assert gene.ec == [] and triple(gene) == [("EC:1.14.14.1", "single_family", "ORTH")]
        assert "states EC 1.14.14.1, which the characterised-reference family does not propose: " + why in gene.summary
        assert "(policy P17)." in gene.summary
        # a reference with no experimental evidence at all (similarity only) is not remarked on: nothing was expected of it
        quiet = gene_of(run([pfam("PF00067"), egg_ec("1.14.14.1"), ref_ec(["1.14.14.1"], 0.7, activity=False, experimental=False)]))
        assert quiet.ec == [] and "does not propose" not in quiet.summary

    def test_an_ec_with_experimental_evidence_of_its_own_transfers_from_a_reference_that_shows_no_activity(self):
        reference = ref_ec(["1.14.14.1", "1.14.13.-"], 0.7, activity=False, experimental_ecs=["1.14.14.1"])
        gene = gene_of(run([pfam("PF00067"), egg_ec("1.14.14.1"), reference]))
        assert gene.ec == ["EC:1.14.14.-"]
        assert {s.ec for v in gene.ec_votes if v.status == "accepted" for s in v.sources if s.family == "REF"} == {"EC:1.14.14.-"}

    def test_the_switch_gives_back_every_ec_of_the_best_hit(self, monkeypatch):
        reference = ref_ec(["1.14.14.1"], 0.7, activity=False, experimental=True, withheld="its Swiss-Prot entry has experimental evidence of a phenotype, not of an activity")
        rows = [pfam("PF00067"), egg_ec("1.14.14.1"), reference]
        assert gene_of(run(rows)).ec == []
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "ec_ref_require_shown_activity", False)
        assert gene_of(run(rows)).ec == ["EC:1.14.14.-"]  # T474's reading: the REF family does not ask whether the EC transfers

    def test_a_row_that_records_no_transferable_list_proposes_all_its_ecs(self):
        """A row written before T468 has no ``ec_transferable``: nothing is inferred, its ECs are read as before."""
        row = ref_ec(["1.14.14.1"], 0.7)
        qualifiers = {k: v for k, v in row.qualifiers.items() if k != "ec_transferable"}
        gene = gene_of(run([pfam("PF00067"), egg_ec("1.14.14.1"), row.model_copy(update={"qualifiers": qualifiers})]))
        assert gene.ec == ["EC:1.14.14.-"]

    def test_the_default_relation_row_is_a_setting(self, monkeypatch):
        rows = [pfam("PF00067"), egg_ec("1.14.14.1"), ref_ec(["1.14.14.1"], 0.65)]
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "ec_depth_default_relation", "R2")
        assert gene_of(run(rows)).ec == ["EC:1.14.14.-"]  # R2 at 0.65 is also three fields
        rows = [pfam("PF00067"), egg_ec("1.14.14.1"), ref_ec(["1.14.14.1"], 0.75)]
        assert gene_of(run(rows)).ec == ["EC:1.14.14.1"]  # R2 at 0.75 is four


class TestTheMlFamily:
    def test_a_hitec_row_under_the_floor_does_not_vote(self, monkeypatch):
        rows = [pfam("PF00067"), egg_ec("1.14.14.1"), hitec_ec("1.14.14.1", 0.45)]
        assert gene_of(run(rows)).ec == ["EC:1.14.14.1"]
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "ec_ml_min_probability", 0.5)
        assert gene_of(run(rows)).ec == []

    def test_an_ignored_annotator_votes_for_nothing(self, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "reconcile_ignored_annotators", ["ec_predictor_hitec"])
        assert gene_of(run([pfam("PF00067"), egg_ec("1.14.14.1"), hitec_ec("1.14.14.1")])).ec == []

    def test_an_annotator_that_did_not_run_votes_for_nothing(self):
        runs = [r for r in ALL_DONE if r.annotator != "ec_predictor_hitec"]
        result = run([pfam("PF00067"), egg_ec("1.14.14.1"), hitec_ec("1.14.14.1")], tool_runs=runs)
        assert gene_of(result).ec == []
        summary = result.summary["ec_consensus"]
        assert [f["id"] for f in summary["families"] if f["ran"]] == ["ORTH", "REF", "FAM"]

    def test_a_run_where_fewer_than_two_families_could_vote_says_so(self):
        only = [done("interproscan_ingest"), done("eggnog_mapper")]
        result = run([pfam("PF00067"), egg_ec("1.14.14.1")], tool_runs=only)
        assert gene_of(result).ec == []
        assert "1 of 4 method families could vote" in result.summary["ec_consensus"]["note"] and "no EC can be accepted" in result.summary["ec_consensus"]["note"]


class TestTheFamilyClassifier:
    def test_fam_and_ml_accept_the_ec_of_a_cazyme_whatever_its_class_says(self):
        rows = [dbcan_family("GH5"), dbcan_sub("GH5_7", ["3.2.1.4", "3.2.1.78"]), hitec_ec("3.2.1.4")]
        gene = gene_of(run(rows))
        assert gene.protein_class == "carbohydrate_active_enzyme" and gene.ec == ["EC:3.2.1.4"]
        vote = votes_of(gene)["EC:3.2.1.4"]
        assert (vote.families, vote.status, vote.enzyme_name) == (["ML", "FAM"], "accepted", "cellulase")
        assert votes_of(gene)["EC:3.2.1.78"].status == "single_family"

    def test_cupp_and_dbcan_are_one_family_and_one_vote(self):
        rows = [dbcan_family("GH5"), dbcan_sub("GH5_7", ["3.2.1.4"]), cupp_ec("GH5:36.1", "GH5", ["3.2.1.4"])]
        gene = gene_of(run(rows))
        assert gene.ec == [] and triple(gene) == [("EC:3.2.1.4", "single_family", "FAM")]
        assert {s.annotator for s in gene.ec_votes[0].sources} == {"cupp", "dbcan"}


class TestTheEnzymeCheck:
    def test_a_transferred_ec_is_proposed_as_its_target(self):
        gene = gene_of(run([pfam("PF00106"), egg_ec("1.1.1.32"), hitec_ec("1.1.1.1")]))
        assert gene.ec == ["EC:1.1.1.1"]
        source = next(s for s in gene.ec_votes[0].sources if s.family == "ORTH")
        assert source.ec == "EC:1.1.1.1" and "1.1.1.32 was transferred to 1.1.1.1" in (source.note or "")

    def test_a_deleted_ec_is_a_rejected_vote_whatever_the_families_that_name_it(self):
        gene = gene_of(run([pfam("PF00109"), egg_ec("2.3.1.99"), hitec_ec("2.3.1.99")]))
        assert gene.ec == []
        vote = votes_of(gene)["EC:2.3.1.99"]
        assert vote.status == "rejected" and vote.families == ["ORTH", "ML"] and "lists 2.3.1.99 as deleted" in (vote.reason or "")
        assert "Rejected: EC:2.3.1.99" in gene.summary

    def test_an_ec_the_release_does_not_hold_and_an_ambiguous_transfer_are_rejected(self):
        gene = gene_of(run([pfam("PF00109"), egg_ec("2.3.1.222"), hitec_ec("2.3.1.222"), egg_ec("1.1.1.5")]))
        assert gene.ec == []
        assert {ec: v.status for ec, v in votes_of(gene).items()} == {"EC:2.3.1.222": "rejected", "EC:1.1.1.5": "rejected"}
        assert "unknown" in votes_of(gene)["EC:2.3.1.222"].reason and "ambiguous transfer" in votes_of(gene)["EC:1.1.1.5"].reason

    def test_a_row_written_before_the_check_gives_its_ec_as_written(self):
        old = ev("eggnog_mapper", "ec_number", "EC:2.3.1.161", "G1")  # no ec_status
        gene = gene_of(run([pfam("PF00109"), old, hitec_ec("2.3.1.161")]))
        assert gene.ec == ["EC:2.3.1.161"]


class TestTheVetoes:
    def test_a_class_that_is_no_enzyme_family_contradicts_every_ec(self):
        rows = [tf_candidate(), egg_ec("3.2.1.4"), hitec_ec("3.2.1.4")]
        gene = gene_of(run(rows))
        assert gene.protein_class == "transcription_factor" and gene.ec == []
        vote = votes_of(gene)["EC:3.2.1.4"]
        assert vote.status == "rejected" and "no EC number: it is no enzyme family" in vote.reason and vote.families == ["ORTH", "ML"]
        assert [c.policy for c in gene.conflicts] == ["P17"]
        assert {s.evidence_id for s in vote.sources} <= set(gene.conflicts[0].evidence_ids)
        assert "Conflicts: P17." in gene.summary

    def test_a_pks_rejects_an_ec_of_another_class_and_keeps_its_own(self):
        rows = [pfam("PF00109"), egg_ec("3.2.1.4"), hitec_ec("3.2.1.4"), egg_ec("2.3.1.161"), hitec_ec("2.3.1.161")]
        gene = gene_of(run(rows))
        assert gene.ec == ["EC:2.3.1.161"]
        assert votes_of(gene)["EC:3.2.1.4"].status == "rejected" and "type I polyketide synthase (EC 2.3.1.)" in votes_of(gene)["EC:3.2.1.4"].reason
        assert [c.policy for c in gene.conflicts] == ["P17"]

    def test_a_pks_keeps_a_kr_domain_ec_through_its_secondary_class(self):
        """The PKS class allows 2.3.1.; the short-chain dehydrogenase class its KR domain belongs to allows 1.: both count."""
        rows = [pfam("PF00109"), pfam("PF00106", start=300, end=450), egg_ec("1.1.1.100"), hitec_ec("1.1.1.100")]
        gene = gene_of(run(rows))
        assert gene.ec == ["EC:1.1.1.100"] and gene.conflicts == []
        assert gene.protein_class == "polyketide_synthase" and "short-chain dehydrogenase/reductase" in gene.summary  # its secondary class
        assert gene_of(run([pfam("PF00109"), egg_ec("1.1.1.100"), hitec_ec("1.1.1.100")])).ec == []  # without the KR domain's class the EC is the PKS class's to contradict

    def test_a_gene_with_no_class_has_nothing_to_contradict_its_ec(self):
        gene = gene_of(run([egg_ec("3.2.1.4"), hitec_ec("3.2.1.4")]))
        assert gene.protein_class is None and gene.ec == ["EC:3.2.1.4"] and gene.conflicts == []

    def test_a_degraded_catalytic_domain_blocks_the_ecs_of_its_class(self):
        rows = [pfam("PF00109"), integrity("PF00109", "degraded"), egg_ec("2.3.1.161"), hitec_ec("2.3.1.161")]
        gene = gene_of(run(rows))
        assert gene.integrity == "degraded" and gene.ec == []
        vote = votes_of(gene)["EC:2.3.1.161"]
        assert vote.status == "rejected" and "catalytic domain is degraded" in vote.reason and "PF00109" in vote.reason
        assert gene.conflicts == []  # a degraded domain is a note, a class mismatch a conflict

    def test_a_degraded_domain_does_not_block_an_ec_another_class_carries(self):
        rows = [pfam("PF00109"), pfam("PF00106", start=300, end=450), integrity("PF00109", "degraded"), integrity("PF00106", "competent"), egg_ec("1.1.1.100"), hitec_ec("1.1.1.100")]
        assert gene_of(run(rows)).ec == ["EC:1.1.1.100"]

    def test_the_degraded_veto_is_a_switch(self, monkeypatch):
        rows = [pfam("PF00109"), integrity("PF00109", "degraded"), egg_ec("2.3.1.161"), hitec_ec("2.3.1.161")]
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "ec_consensus_block_on_degraded", False)
        assert gene_of(run(rows)).ec == ["EC:2.3.1.161"]

    def test_integrity_not_run_blocks_nothing(self):
        runs = [r for r in ALL_DONE if r.annotator != "catalytic_integrity"]
        assert gene_of(run([pfam("PF00109"), egg_ec("2.3.1.161"), hitec_ec("2.3.1.161")], tool_runs=runs)).ec == ["EC:2.3.1.161"]


class TestTheKoTie:
    """T493: an eggNOG EC that rests only on a pathway-specific KEGG ortholog nothing supports is left out of the orthology vote.
    The tie is KEGG's own definition (``resources/kegg/ko_specificity.tsv``: K20981 is "lovastatin nonaketide synthase
    [EC:2.3.1.161]"), never a guess."""

    LOVB = "K20981"

    def test_an_ec_in_the_definition_of_a_withheld_ko_is_left_out_of_orthology(self):
        rows = [pfam("PF00109"), egg_ec("2.3.1.161"), egg_ko(self.LOVB), hitec_ec("2.3.1.161")]
        gene = gene_of(run(rows))
        assert gene.ec == []  # ML alone
        vote = votes_of(gene)["EC:2.3.1.161"]
        assert (vote.status, vote.families) == ("single_family", ["ML"])
        assert "left out of the orthology vote" in vote.reason and self.LOVB in vote.reason and "R1, R2, R4" in vote.reason
        assert all(s.family == "ML" for s in vote.sources)

    def test_an_ec_that_only_orthology_names_and_is_left_out_is_a_rejected_vote(self):
        gene = gene_of(run([pfam("PF00109"), egg_ec("2.3.1.161"), egg_ko(self.LOVB)]))
        vote = votes_of(gene)["EC:2.3.1.161"]
        assert (vote.status, vote.families) == ("rejected", ["ORTH"]) and gene.ec == []
        assert gene.ec_votes[0].sources[0].family == "ORTH"

    def test_a_kofamscan_assignment_supports_the_ko_and_the_ec_stays(self):
        rows = [pfam("PF00109"), egg_ec("2.3.1.161"), egg_ko(self.LOVB), kofam_ko(self.LOVB, ratio=1.4, ecs=["2.3.1.161"]), hitec_ec("2.3.1.161")]
        gene = gene_of(run(rows))
        assert gene.ec == ["EC:2.3.1.161"] and votes_of(gene)["EC:2.3.1.161"].families == ["ORTH", "ML"]

    def test_a_hit_at_half_of_the_threshold_supports_it_and_one_under_half_does_not(self):
        keep = gene_of(run([pfam("PF00109"), egg_ec("2.3.1.161"), egg_ko(self.LOVB), kofam_ko(self.LOVB, ratio=0.6, ecs=["2.3.1.161"]), hitec_ec("2.3.1.161")]))
        assert keep.ec == ["EC:2.3.1.161"]
        drop = gene_of(run([pfam("PF00109"), egg_ec("2.3.1.161"), egg_ko(self.LOVB), kofam_ko(self.LOVB, ratio=0.3, ecs=["2.3.1.161"]), hitec_ec("2.3.1.161")]))
        assert drop.ec == [] and votes_of(drop)["EC:2.3.1.161"].families == ["ML"]

    def test_an_ec_another_asserted_ko_lists_is_not_resting_only_on_the_withheld_one(self):
        rows = [pfam("PF00109"), egg_ec("2.3.1.161"), egg_ko(self.LOVB), kofam_ko("K99999", ratio=2.0, ecs=["2.3.1.161"]), hitec_ec("2.3.1.161")]
        assert gene_of(run(rows)).ec == ["EC:2.3.1.161"]

    def test_an_ec_no_withheld_ko_lists_is_not_tied_and_stays(self):
        rows = [pfam("PF00109"), egg_ec("2.3.1.85"), egg_ko(self.LOVB), hitec_ec("2.3.1.85")]
        assert gene_of(run(rows)).ec == ["EC:2.3.1.85"]  # K20981's definition names 2.3.1.161 only

    def test_a_ko_nothing_is_known_of_neither_ties_nor_excludes(self):
        rows = [pfam("PF00109"), egg_ec("2.3.1.161"), egg_ko("K88888"), hitec_ec("2.3.1.161")]  # K88888: no flag, no definition
        assert gene_of(run(rows)).ec == ["EC:2.3.1.161"]

    def test_without_kofamscan_the_flagged_ko_is_withheld(self):
        runs = [r for r in ALL_DONE if r.annotator != "kofamscan"]
        gene = gene_of(run([pfam("PF00109"), egg_ec("2.3.1.161"), egg_ko(self.LOVB), hitec_ec("2.3.1.161")], tool_runs=runs))
        assert gene.ec == [] and "did not run" in votes_of(gene)["EC:2.3.1.161"].reason

    def test_the_run_summary_lists_the_ecs_left_out_with_their_ko(self):
        result = run([pfam("PF00109"), egg_ec("2.3.1.161"), egg_ko(self.LOVB), hitec_ec("2.3.1.161")])
        assert result.summary["ec_consensus"]["orthology_ecs_left_out_for_withheld_ko"] == [{"ec": "2.3.1.161", "ko": self.LOVB, "genes": 1}]


# --------------------------------------------------------------------------- the contract


class TestTheContract:
    def _gene(self, **fields: Any) -> dict[str, Any]:
        return {"locus_tag": "G1", "bgc_ids": [BGC], "role": "unknown", "level": "E5", "summary": "x", "method": "funsuite-heuristic:annotation-reconcile", **fields}

    def _vote(self, **fields: Any) -> dict[str, Any]:
        source = {"family": "ORTH", "annotator": "eggnog_mapper", "evidence_id": "a" * 20, "ec": "EC:1.1.1.1"}
        return {"ec": "EC:1.1.1.1", "depth": 4, "families": ["ORTH", "ML"], "sources": [source], "status": "accepted", **fields}

    def test_a_report_written_before_the_consensus_loads_unchanged(self):
        gene = GeneAnnotation.model_validate(self._gene(ec=["EC:1.1.1.1", "EC:9.9.9.9"]))  # the old union of eggNOG's ECs
        assert gene.ec_votes == [] and gene.ec_rule_version is None
        assert GeneAnnotation.model_validate(gene.model_dump()).ec == ["EC:1.1.1.1", "EC:9.9.9.9"]

    def test_the_new_fields_round_trip(self):
        gene = GeneAnnotation.model_validate(self._gene(ec=["EC:1.1.1.1"], ec_votes=[self._vote()], ec_rule_version="1"))
        assert GeneAnnotation.model_validate_json(gene.model_dump_json()) == gene

    @pytest.mark.parametrize(
        ("fields", "message"),
        [
            ({"ec": ["EC:1.1.1.1"], "ec_votes": [{}], "ec_rule_version": None}, "ec_votes come with"),
            ({"ec": ["EC:1.1.1.2"], "ec_rule_version": "1"}, "exactly the accepted"),
            ({"ec": [], "ec_votes": ["accepted"], "ec_rule_version": "1"}, "exactly the accepted"),
        ],
    )
    def test_the_gene_validator_keeps_ec_equal_to_the_accepted_votes(self, fields, message):
        fields = {**fields, "ec_votes": [self._vote() if v in ({}, "accepted") else v for v in fields.get("ec_votes", [])]}
        with pytest.raises(ValueError, match=message):
            GeneAnnotation.model_validate(self._gene(**fields))

    @pytest.mark.parametrize(
        ("change", "message"),
        [
            ({"families": ["ORTH"]}, "at least two independent families"),
            ({"status": "rejected"}, "carries the reason"),
            ({"depth": 3}, "has depth 4"),
            ({"ec": "1.1.1.1"}, "not an EC number"),
            ({"families": ["ORTH", "ORTH"]}, "each once"),
            ({"sources": []}, "evidence rows behind"),
            ({"status": "guessed"}, "accepted"),
        ],
    )
    def test_a_vote_that_breaks_its_rules_is_refused(self, change, message):
        with pytest.raises(ValueError, match=message):
            EcVote.model_validate(self._vote(**change))

    def test_a_source_names_a_real_annotator_family_and_ec(self):
        for change, message in (({"annotator": "nobody"}, "annotator"), ({"family": "orth"}, "family"), ({"ec": "x"}, "not an EC"), ({"evidence_id": "zz"}, "valid id")):
            with pytest.raises(ValueError, match=message):
                EcVoteSource.model_validate({"family": "ORTH", "annotator": "eggnog_mapper", "evidence_id": "a" * 20, "ec": "EC:1.1.1.1", **change})

    def test_p17_is_a_policy_a_conflict_may_name(self):
        from funsuite_bgc_np.consolidation.models import AnnotationConflict

        assert AnnotationConflict(policy="P17", evidence_ids=["a" * 20], note="x").policy == "P17"
        with pytest.raises(ValueError, match="P1 to P17"):
            AnnotationConflict(policy="P18", evidence_ids=["a" * 20], note="x")

    def test_the_export_facts_hold_the_accepted_ecs_and_their_families_only(self):
        result = run([pfam("PF00109"), egg_ec("2.3.1.161"), hitec_ec("2.3.1.86"), ref_ec(["2.3.1.85"], 0.65), pfam("PF00106", start=300, end=450), egg_ec("1.1.1.100"), hitec_ec("1.1.1.100")])
        facts = gene_annotation_export_facts(gene_of(result))
        assert facts["fs_ec"] == "EC:1.1.1.100,EC:2.3.1.-" and facts["fs_ec_support"] == "EC:1.1.1.100[ORTH+ML],EC:2.3.1.-[ORTH+REF+ML]"
        assert "2.3.1.161" not in json.dumps(facts)
        old = GeneAnnotation.model_validate(self._gene(ec=["EC:1.1.1.1"]))
        assert "fs_ec" not in gene_annotation_export_facts(old)  # an old summary's union is no accepted EC


# --------------------------------------------------------------------------- the run summary


class TestTheRunSummary:
    def test_it_tabulates_the_families_that_agree_as_the_edulis_table_does(self):
        rows = [
            pfam("PF00067", "G1"), egg_ec("1.14.14.1", "G1"), hitec_ec("1.14.14.1", gene="G1"),
            pfam("PF00109", "G2"), egg_ec("2.3.1.161", "G2"), hitec_ec("2.3.1.86", gene="G2"), ref_ec(["2.3.1.85"], 0.65, "G2"),
            egg_ec("3.2.1.4", "G3"),
        ]
        summary = run(rows, ["G1", "G2", "G3"]).summary["ec_consensus"]
        assert summary["method"] == EC_CONSENSUS_METHOD and summary["rule_version"] == "2" and summary["min_families"] == 2
        assert summary["genes_with_votes"] == 3 and summary["genes_with_ec"] == 2 and summary["genes_with_single_family_votes_only"] == 1
        assert summary["accepted_by_families"] == {"ORTH+ML": 1, "ORTH+REF+ML": 1}
        assert summary["single_family_by_family"] == {"ML": 1, "ORTH": 2}
        assert summary["accepted_votes"] == 2 and summary["accepted_distinct_ecs"] == 2
        assert summary["taxon_relation"].startswith("not_assessed") and summary["depth_by_relation"]["R4"] == [[0.6, 3], [0.4, 2]]
        assert [(f["id"], f["ran"]) for f in summary["families"]][:2] == [("ORTH", ["eggnog_mapper", "kofamscan"]), ("REF", ["reference_homology"])]

    def test_it_counts_the_rejected_by_reason(self):
        rows = [tf_candidate("G1"), egg_ec("3.2.1.4", "G1"), hitec_ec("3.2.1.4", gene="G1"), pfam("PF00109", "G2"), egg_ec("2.3.1.99", "G2"), hitec_ec("2.3.1.99", gene="G2")]
        summary = run(rows, ["G1", "G2"]).summary["ec_consensus"]
        assert summary["rejected_by_reason"] == {"class": 1, "enzyme": 1} and result_conflicts(rows) == {"P17": 1}

    def test_the_reconciliation_line_is_unchanged_for_a_report_with_the_consensus(self):
        result = run([pfam("PF00067"), egg_ec("1.14.14.1"), hitec_ec("1.14.14.1")])
        assert rc.reconciliation_line(SimpleReport(result)).startswith("Reconciliation: 1 gene(s)")


def result_conflicts(rows):
    return run(rows, list(dict.fromkeys(r.locus_tag for r in rows))).summary["conflicts"]


class SimpleReport:
    def __init__(self, result):
        self.genes, self.bgcs, self.metadata = result.genes, result.bgcs, {"reconciliation": result.summary}


# --------------------------------------------------------------------------- mutants of ec_consensus.py


def mutant(monkeypatch, old: str, new: str) -> ModuleType:
    """:mod:`ec_consensus` with ``old`` replaced by ``new`` in its source (once), loaded as a module of its own."""
    source = Path(ec_con.__file__).read_text(encoding="utf-8")
    assert source.count(old) == 1, f"the mutant's text is not in ec_consensus.py once: {old!r}"
    name = "funsuite_bgc_np.bgc_annotate._ec_consensus_mutant"
    module = ModuleType(name)
    module.__package__ = "funsuite_bgc_np.bgc_annotate"
    module.__file__ = ec_con.__file__
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source.replace(old, new), ec_con.__file__, "exec"), module.__dict__)
    return module


def decide_with(module: ModuleType, rows: list[AnnotationEvidence], classes=(), integrity_by_pfam=None, ko_assessments=None):
    res = rc.load_resources()
    rule = module.parse_rule(res.policy("P17"), vocabulary(), TOOL_DEFAULTS["bgc_annotate"])
    return module.decide(
        [rc.Row.of(r) for r in rows],
        rule,
        TOOL_DEFAULTS["bgc_annotate"],
        classes=classes,
        integrity_by_pfam=integrity_by_pfam,
        ko_assessments=ko_assessments,
        ko_table=res.ko_specificity,
        nomenclature=NOM,
    )


PKS = ec_con.ClassView("polyketide_synthase", "type I polyketide synthase", True, ("2.3.1.",), "E3", frozenset({"PF00109"}))
TF = ec_con.ClassView("transcription_factor", "transcription factor", False, (), "E3")


class TestMutants:
    """Each mutant breaks one line of the rule; the case that pins that line must fail on it (and pass on the real module)."""

    CASES = {
        "an_ancestor_supports_its_descendants_too": (
            "    accepted_by_count = {node for node, by_family in nodes.items() if len(by_family) >= min_families}",
            "    for _n in list(nodes):\n        for _p in proposals:\n            if ecn.depth(_p.ec) >= min_depth and ecn.is_ancestor(_p.ec, _n):\n                nodes[_n].setdefault(_p.family, []).append(_p)\n"
            "    accepted_by_count = {node for node, by_family in nodes.items() if len(by_family) >= min_families}",
        ),
        "one_family_is_enough": ("accepted_by_count = {node for node, by_family in nodes.items() if len(by_family) >= min_families}", "accepted_by_count = {node for node, by_family in nodes.items() if len(by_family) >= 1}"),
        "members_vote_separately": (
            "    accepted_by_count",
            "    for _node, _families in nodes.items():\n        for _family, _props in list(_families.items()):\n            for _p in _props:\n                _families[f'{_family}:{_p.annotator}'] = [_p]\n    accepted_by_count",
        ),
        "no_class_veto": ("        reason = _veto_class(node, strong)\n", "        reason = None\n"),
        "no_degraded_veto": ("        elif block_on_degraded and (reason := _veto_degraded", "        elif False and (reason := _veto_degraded"),
        "reference_depth_ignored": ("            ec = check.normalised if ecn.depth(check.normalised) <= digits else ecn.parent(check.normalised, digits)", "            ec = check.normalised"),
        "deleted_ec_proposed": ("                if check.normalised is None:\n                    dropped.append(Dropped(family.id, row.annotator", "                if False:\n                    dropped.append(Dropped(family.id, row.annotator"),
        "covered_parent_also_reported": ("            if has_descendant(node, live):\n                continue", "            if False:\n                continue"),
        "ko_tie_ignored": ("                if member.ko_check:", "                if False:"),
        "non_enzyme_class_allows": ("        return klass.enzyme\n", "        return True\n"),
    }

    def test_every_mutant_is_caught(self, monkeypatch):
        card = [pfam("PF00109"), egg_ec("2.3.1.161"), hitec_ec("2.3.1.86"), ref_ec(["2.3.1.85"], 0.65)]
        pair = [egg_ec("2.3.1.161"), hitec_ec("2.3.1.161")]
        lovb = [egg_ec("2.3.1.161"), egg_ko("K20981"), hitec_ec("2.3.1.161")]
        deleted = [egg_ec("2.3.1.99"), hitec_ec("2.3.1.99")]
        covered = [egg_ec("2.3.1.161"), hitec_ec("2.3.1.161"), ref_ec(["2.3.1.161"], 0.9)]
        solo = [egg_ec("2.3.1.161"), kofam_ko("K00001", ratio=2.0, ecs=["2.3.1.161"])]

        from funsuite_bgc_np.bgc_annotate import ko_evidence as ko_ev

        table = rc.load_resources().ko_specificity
        rule = rc.load_resources().ko_rule

        def assessments(rows):
            return ko_ev.assess([rc.Row.of(r) for r in rows], rule, table, min_ratio=0.5, support_ran=True)

        def seen(module: ModuleType, rows, *args, **kwargs):
            try:
                return [(v.ec, v.status) for v in decide_with(module, rows, *args, **kwargs).votes]
            except Exception as exc:  # a mutant the contract refuses is caught too
                return f"raised {type(exc).__name__}"

        def probe(module: ModuleType) -> dict[str, Any]:
            return {
                "card": seen(module, card, [PKS]),
                "veto_a": seen(module, pair, [TF]),
                "veto_b": seen(module, pair, [PKS], {"PF00109": "degraded"}),
                "deleted": seen(module, deleted, [PKS]),
                "covered": seen(module, covered, [PKS]),
                "lovb": seen(module, lovb, [PKS], ko_assessments=assessments(lovb)),
                "solo": seen(module, solo, [PKS]),
            }

        expected = probe(ec_con)
        assert expected["card"][0] == ("EC:2.3.1.-", "accepted") and expected["veto_a"] == [("EC:2.3.1.161", "rejected")]
        assert expected["veto_b"] == [("EC:2.3.1.161", "rejected")] and expected["deleted"] == [("EC:2.3.1.99", "rejected")]
        assert expected["covered"] == [("EC:2.3.1.161", "accepted")] and expected["lovb"] == [("EC:2.3.1.161", "single_family")]
        assert expected["solo"] == [("EC:2.3.1.161", "single_family")]
        survivors = [name for name, (old, new) in self.CASES.items() if probe(mutant(monkeypatch, old, new)) == expected]
        assert survivors == []


# --------------------------------------------------------------------------- the calibration hook (task 6)


class TestTheCalibrationHook:
    """T474 builds the code path and the report structure for T441 and T282; the measurements wait for their ground truth."""

    @staticmethod
    def _cases():
        from funsuite_bgc_np.bgc_annotate import ec_calibration as cal

        def case(*rows):
            return cal.GeneCase(rows=[rc.Row.of(r) for r in rows], ko_table=rc.load_resources().ko_specificity)

        return {
            "G1": case(egg_ec("1.14.14.1", "G1"), hitec_ec("1.14.14.1", 0.45, "G1")),
            "G2": case(egg_ec("3.2.1.4", "G2"), hitec_ec("3.2.1.78", 0.9, "G2")),
            "G3": case(egg_ec("2.3.1.161", "G3")),
        }

    def _truth(self):
        from funsuite_bgc_np.bgc_annotate import ec_calibration as cal

        return [
            cal.Truth("G1", frozenset({"1.14.14.1"}), 0.82),
            cal.Truth("G2", frozenset({"3.2.1.4"}), 0.41),
            cal.Truth("G3", frozenset({"2.3.1.161"}), 0.2),
        ]

    def test_the_identity_bins_are_the_cards(self):
        from funsuite_bgc_np.bgc_annotate import ec_calibration as cal

        assert [cal.identity_bin(x) for x in (0.0, 0.29, 0.30, 0.49, 0.50, 0.69, 0.70, 1.0, None)] == ["<0.30", "<0.30", "0.30-0.50", "0.30-0.50", "0.50-0.70", "0.50-0.70", ">=0.70", ">=0.70", "no reference identity"]
        assert cal.DEPTHS == (3, 4) and cal.IDENTITY_EDGES == (0.30, 0.50, 0.70)

    def test_it_reports_precision_and_recall_per_method_bin_and_depth(self):
        from funsuite_bgc_np.bgc_annotate import ec_calibration as cal

        rule = rc.load_resources().ec_rule
        decisions = cal.decide_cases(self._cases(), rule, TOOL_DEFAULTS["bgc_annotate"])
        report = cal.calibrate(decisions, self._truth(), min_n=1)
        assert report["method"] == "funsuite-heuristic:ec-consensus-calibration" and report["methods"] == ["consensus", "ML", "ORTH"]
        high = report["cells"]["consensus"][">=0.70"]
        assert high["4"] == {"status": "assessed", "n": 1, "predicted": 1, "targets": 1, "true_positives": 1, "precision": 1.0, "recall": 1.0}
        assert high["3"]["precision"] == 1.0
        middle = report["cells"]["consensus"]["0.30-0.50"]  # G2: 3.2.1.- accepted (ORTH 3.2.1.4 + ML 3.2.1.78)
        assert middle["4"]["predicted"] == 0 and middle["4"]["precision"] is None and middle["4"]["recall"] == 0.0
        assert middle["3"]["true_positives"] == 1
        ml = report["cells"]["ML"]["0.30-0.50"]["4"]  # ML named 3.2.1.78, the truth is 3.2.1.4
        assert (ml["precision"], ml["recall"]) == (0.0, 0.0)
        low = report["cells"]["ORTH"]["<0.30"]["4"]  # G3: ORTH alone names the truth, the consensus does not accept it
        assert (low["precision"], low["recall"]) == (1.0, 1.0)
        assert report["cells"]["consensus"]["<0.30"]["4"]["recall"] == 0.0

    def test_a_cell_under_the_minimum_n_is_not_assessed_at_that_depth(self):
        from funsuite_bgc_np.bgc_annotate import ec_calibration as cal

        decisions = cal.decide_cases(self._cases(), rc.load_resources().ec_rule, TOOL_DEFAULTS["bgc_annotate"])
        report = cal.calibrate(decisions, self._truth(), min_n=2)
        cell = report["cells"]["consensus"][">=0.70"]["4"]
        assert cell["status"] == "not_assessed" and cell["n"] == 1 and "fewer than the 2" in cell["reason"] and "a cell needs" in cell["reason"]
        assert cell["text"] == "not assessed at this depth" and cell["min_n"] == 2
        assert "precision" not in cell
        with pytest.raises(ValueError, match="minimum n"):
            cal.calibrate(decisions, self._truth(), min_n=0)

    def test_the_hitec_sweep_decides_every_gene_again_for_each_probability(self):
        from funsuite_bgc_np.bgc_annotate import ec_calibration as cal

        report = cal.sweep(self._cases(), rc.load_resources().ec_rule, TOOL_DEFAULTS["bgc_annotate"], "ec_ml_min_probability", (0.4, 0.5, 0.7, 0.9), self._truth(), min_n=1)
        assert list(report) == ["0.4", "0.5", "0.7", "0.9"]
        recall = {value: cell["cells"]["consensus"][">=0.70"]["4"]["recall"] for value, cell in report.items()}
        assert recall == {"0.4": 1.0, "0.5": 0.0, "0.7": 0.0, "0.9": 0.0}  # G1's ML row has probability 0.45: it votes at 0.4 only
        with pytest.raises(KeyError):
            cal.sweep(self._cases(), rc.load_resources().ec_rule, TOOL_DEFAULTS["bgc_annotate"], "nothing", (1,), self._truth(), min_n=1)

    def test_the_sweep_leaves_the_defaults_alone(self):
        from funsuite_bgc_np.bgc_annotate import ec_calibration as cal

        before = dict(TOOL_DEFAULTS["bgc_annotate"])
        cal.sweep(self._cases(), rc.load_resources().ec_rule, TOOL_DEFAULTS["bgc_annotate"], "ec_ml_min_probability", (0.9,), self._truth(), min_n=1)
        assert dict(TOOL_DEFAULTS["bgc_annotate"]) == before


class TestTheRunnerNamesTheEcs:
    def test_the_release_is_opened_only_when_an_ec_annotator_finished(self, monkeypatch, tmp_path):
        from enzyme_testkit import install_for_unit_tests

        from funsuite_bgc_np.bgc_annotate import runner

        install_for_unit_tests(monkeypatch, tmp_path / "enzyme")
        said: list[str] = []
        assert runner._ec_names([done("antismash_harvest"), done("context_ingest")], said.append) is None
        assert runner._ec_names([done("eggnog_mapper")], said.append).accepted_name("2.3.1.161") == "lovastatin nonaketide synthase"
        assert runner._ec_names([done("ec_predictor_hitec")], said.append) is not None  # T474: HIT-EC declares ec_fields too
        failed = AnnotationToolRun(annotator="eggnog_mapper", tool="t", status="failed", reason="x")
        assert runner._ec_names([failed], said.append) is None and said == []

    def test_a_release_that_cannot_be_read_costs_the_names_only(self, monkeypatch, tmp_path):
        from funsuite_bgc_np.bgc_annotate import runner

        monkeypatch.setenv("FUNSUITE_ENZYME_DIR", str(tmp_path / "missing"))
        said: list[str] = []
        assert runner._ec_names([done("eggnog_mapper")], said.append) is None
        assert said and said[0].startswith("EC names not written: ")
