"""T204's iterative-PKS rule, retired as a gate (T233): its cases survive as route tests.

T204 bypassed a cluster whose class would run when ANY tool's raw class had a label ``HR-PKS`` or ``NR-PKS``, because the
consolidation folds both into ``PKS`` (a collinear class). T233 retires the rule as a gate: an HR-, NR- or PR-PKS reaches
``B_HOMOLOGY`` through the approved label mapping (``routing_mapping.py``), the fused PKS-NRPS and the hybrids T204 left
Tier A route by decision D5, and the record keeps ``metadata.reason``, ``metadata.gate_rule`` and
``metadata.iterative_pks_evidence`` (derived from the route evidence, ``structure_routing.iterative_pks_evidence``) so that
the web's bypass note keeps saying who named the enzyme until phase 3.

Every label spelling of T204's table and every real cluster of its second table is covered below with the decision it
now has. Four differences from T204 are decisions, not accidents, and each test says which: (1) ``PR-PKS`` is evidence and
routes ``B_HOMOLOGY``; (2) ``PKS-NRPS`` / ``NRPS-PKS`` route ``B_HOMOLOGY`` (not Tier A) without being "iterative"
evidence; (3) a label the approved mapping has no row for (``HR_PKS``, ``HR-PKS-like`` ...) is never read as a class: its
core is ``REVIEW`` with a warning; (4) the roll-up (D5) decides a mixed locus, so a terpene synthase beside an HR-PKS makes
the locus ``B_CLASS`` and a RiPP beside one ``B_HOMOLOGY``.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from unittest import mock

import pytest
from routing_testkit import core, evidence, nrps_line, nrps_like

from funsuite_bgc_np import routing_mapping as mapping
from funsuite_bgc_np import structure_routing as routing
from funsuite_bgc_np.consolidation.models import (
    ADomainFeature,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    CoreEvidence,
    CoreSourceLabel,
    IterativePksEvidence,
    MobilomeContext,
    TierAStructurePrediction,
    ToolEvidence,
)
from funsuite_bgc_np.consolidation.ontology import standardize_product_class, synthesize_consensus_class
from funsuite_bgc_np.server import pipeline_runner
from funsuite_bgc_np.chemical_structure import ChemicalStructurePredictor, TractabilityGate

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "routing"
A_ASSEMBLE, A_PARTIAL, B_HOMOLOGY, B_CLASS, REVIEW, SKIP = mapping.ROUTES
BYPASSED = TractabilityGate.STATUS_BYPASSED
ELIGIBLE = TractabilityGate.STATUS_ELIGIBLE
RIPP = TractabilityGate.STATUS_RIPP
FUNBGCEX = mapping.TOOL_FUNBGCEX


def bgc(consensus_class: str, *tool_classes: tuple[str, str], bgc_id: str = "BGC_001_s1") -> ConsolidatedBGC:
    """A consolidated BGC whose tool predictions are ``(tool name, raw class)`` pairs, in that order."""
    return ConsolidatedBGC(
        consolidated_id=bgc_id,
        scaffold="s1",
        consensus_class=consensus_class,
        consensus_tier="High",
        max_start=1,
        max_end=9000,
        tool_predictions=[
            ToolEvidence(tool_name=tool, original_id=f"orig{i}", raw_class=raw, start=1, end=9000)
            for i, (tool, raw) in enumerate(tool_classes, start=1)
        ],
        mobilome=MobilomeContext(),
    )


def funbgcex_cores(raw_class: str | None, original_id: str = "orig1") -> list[CoreEvidence]:
    """The cores FunBGCeX's ``Core enzymes`` string stands for: one protein per label, nominated by that label."""
    labels = [part.strip() for part in re.split(r"[,;]", raw_class or "") if part.strip()]
    return [
        CoreEvidence(
            locus_tag=f"P{i}",
            start=1000 + 5000 * i,
            end=5000 + 5000 * i,
            strand=1,
            source_labels=[CoreSourceLabel(tool=FUNBGCEX, label=label, original_id=original_id)],
        )
        for i, label in enumerate(labels, start=1)
    ]


def route_of(cores: list[CoreEvidence], **kwargs) -> routing.RoutingResult:
    return routing.route_locus(routing.RoutingInputs(cores=cores, **kwargs))


def iterative_labels(raw_class: str | None) -> list[str]:
    """The iterative-PKS labels T204's evidence would carry for a FunBGCeX ``raw_class``, read from the route evidence."""
    prediction = ToolEvidence(tool_name=FUNBGCEX, original_id="orig1", raw_class=raw_class or "", start=1, end=9000)
    result = route_of(funbgcex_cores(raw_class))
    entries = routing.iterative_pks_evidence(result.cores, [prediction])
    return [label for entry in entries for label in entry.iterative_pks_classes]


# ---------------------------------------------------------------------------------------------
# Every spelling a tool writes, and the ones it must not match: T204's LABEL_TABLE, on the route
# ---------------------------------------------------------------------------------------------

#: (FunBGCeX ``Core enzymes`` string, the iterative-PKS labels it gives as evidence, the locus route). The evidence column is
#: T204's own expectation wherever the spelling is a FunBGCeX label; the route column is what the approved mapping and the
#: roll-up (D5: REVIEW > B_CLASS > B_HOMOLOGY > A_PARTIAL) make of the whole string.
LABEL_TABLE = [
    ("HR-PKS", ["HR-PKS"], B_HOMOLOGY),
    ("NR-PKS", ["NR-PKS"], B_HOMOLOGY),
    ("HR-PKS, TC (Pyr4), PT (UbiA)", ["HR-PKS"], B_CLASS),  # the demo's BGC_009: the terpene synthase outranks the PKS (D5)
    ("NR-PKS, TC (SHC/OSC), PT (DMATS)", ["NR-PKS"], B_CLASS),  # a slash inside one label is not a separator
    ("HR-PKS, PKS-like", ["HR-PKS"], B_HOMOLOGY),  # FunBGCeX's `PKS-like` is an unresolved type I PKS (antiSMASH's is the bacterial-type one, item 29)
    ("PKS-like, HR-PKS", ["HR-PKS"], B_HOMOLOGY),
    ("HR-PKS, HR-PKS", ["HR-PKS"], B_HOMOLOGY),  # two enzymes of the same class: one label
    ("HR-PKS, NR-PKS", ["HR-PKS", "NR-PKS"], B_HOMOLOGY),  # in the order written
    ("NR-PKS, HR-PKS", ["NR-PKS", "HR-PKS"], B_HOMOLOGY),
    ("HR-PKS, RiPP PP", ["HR-PKS"], B_HOMOLOGY),  # a RiPP beside an iterative PKS no longer wins (D5: the worst route)
    ("HR-PKS, NRPS", ["HR-PKS"], REVIEW),  # a lone NRPS core without module evidence is REVIEW, which outranks B_HOMOLOGY
    # case and spacing, as the mapping folds a label it does not find exactly
    ("hr-pks", ["HR-PKS"], B_HOMOLOGY),
    ("Nr-Pks", ["NR-PKS"], B_HOMOLOGY),
    ("  HR-PKS  ", ["HR-PKS"], B_HOMOLOGY),
    ("hr-pks,TC (Pyr4)", ["HR-PKS"], B_CLASS),  # no space after the comma
    ("HR-PKS;TC (Pyr4)", ["HR-PKS"], B_CLASS),  # a semicolon separates too
    (" , HR-PKS ,, ", ["HR-PKS"], B_HOMOLOGY),  # empty labels are dropped
    # what says nothing of an iterative enzyme
    ("T3PKS", [], B_HOMOLOGY),
    ("NRPS", [], REVIEW),
    ("NRPS-like", [], A_PARTIAL),
    ("TC (Pyr4)", [], B_CLASS),
    ("PT (UbiA)", [], REVIEW),  # a lone tailoring prenyltransferase (item 21)
    ("PPPS", [], SKIP),
    ("ICS", [], B_CLASS),
    ("", [], SKIP),
    (",", [], SKIP),
    (None, [], SKIP),
    # difference (1): PR-PKS (the partially reducing PKS) is iterative too; T204 left it Tier A "until the user opens a card"
    ("PR-PKS", ["PR-PKS"], B_HOMOLOGY),
    # difference (2): the hybrids T204 left Tier A are B_HOMOLOGY (decision D5), and are not iterative evidence
    ("PKS-NRPS", [], B_HOMOLOGY),
    ("NRPS-PKS", [], B_HOMOLOGY),
    # difference (3): a spelling that is no label of the approved table is never read as a class (item 7): REVIEW and a warning
    ("HR-PKS-like", [], REVIEW),
    ("HR-PKS-ish, NR-PKS-like", [], REVIEW),
    ("XHR-PKS", [], REVIEW),
    ("HR-PKSX", [], REVIEW),
    ("PKS-HR", [], REVIEW),
    ("HRPKS", [], REVIEW),
    ("NRPKS", [], REVIEW),
    ("HR-PKS/NRPS", [], REVIEW),
    ("NR-PKS/NR-PKS", [], REVIEW),
    ("not an HR-PKS at all", [], REVIEW),
    ("HR-PKS (putative)", [], REVIEW),
    ("HR - PKS", [], REVIEW),
    ("HR_PKS", [], REVIEW),  # T204 folded underscores and tabs like normalize_class; no tool writes them
    ("HR PKS", [], REVIEW),
]


@pytest.mark.parametrize(("raw_class", "labels", "route"), LABEL_TABLE, ids=[repr(raw) for raw, _, _ in LABEL_TABLE])
def test_the_labels_of_a_raw_class_route_as_the_rule_decided(raw_class: str | None, labels: list[str], route: str) -> None:
    result = route_of(funbgcex_cores(raw_class))
    assert result.structure_route == route, (raw_class, [(c.canonical_class, c.structure_route) for c in result.cores])
    assert iterative_labels(raw_class) == labels
    assert routing.tractability_tier_for(route) == ("Tier A" if route == A_PARTIAL else "Bypassed")


#: The spellings of the table that are no label of the approved mapping (difference 3), not the labels it classes as REVIEW.
NOT_A_LABEL = [
    raw for raw, _, _ in LABEL_TABLE
    if raw and any(mapping.classify_label(FUNBGCEX, part.strip()) is None for part in re.split(r"[,;]", raw) if part.strip())
]


@pytest.mark.parametrize("raw_class", NOT_A_LABEL, ids=[repr(r) for r in NOT_A_LABEL])
def test_a_spelling_the_mapping_has_no_row_for_is_review_with_the_unclassified_reason_never_a_guessed_class(raw_class: str) -> None:
    result = route_of(funbgcex_cores(raw_class))
    assert result.unclassified and all(item.tool == FUNBGCEX for item in result.unclassified)
    assert any(r.code.startswith("unclassified_label:") for r in result.route_reasons)


def test_a_raw_class_is_split_on_commas_and_semicolons_only() -> None:
    assert [c.source_labels[0].label for c in funbgcex_cores("HR-PKS, TC (Pyr4), PT (UbiA)")] == ["HR-PKS", "TC (Pyr4)", "PT (UbiA)"]
    assert [c.source_labels[0].label for c in funbgcex_cores("NR-PKS;TC (SHC/OSC)")] == ["NR-PKS", "TC (SHC/OSC)"]
    assert funbgcex_cores("") == [] and funbgcex_cores(None) == []


def test_the_iterative_labels_are_the_classes_of_the_approved_mapping() -> None:
    """The rule retired as a gate keeps no list of its own: the iterative PKS are the mapping's PKS_HR, PKS_NR and PKS_PR."""
    iterative = {row.label for row in mapping.FUNBGCEX_LABELS if set(row.classes) & {"PKS_HR", "PKS_NR", "PKS_PR"}}
    assert iterative == {"HR-PKS", "NR-PKS", "PR-PKS"}
    assert not hasattr(TractabilityGate, "ITERATIVE_PKS_CLASSES") and not hasattr(TractabilityGate, "iterative_pks_evidence")
    guide = (REPO_ROOT / "docs" / "chemical_structure.md").read_text(encoding="utf-8")
    section = guide[guide.index("### 2.1") : guide.index("### 2.2")]
    assert "Iterative Fungal PKS (HR-PKS and NR-PKS)" in section  # the sentence the web's bypass note quotes (T188) stays
    assert "retired" in section.lower() and "B_HOMOLOGY" in section


# ---------------------------------------------------------------------------------------------
# The premise: the consolidated class cannot bypass an iterative PKS; the route reads the labels
# ---------------------------------------------------------------------------------------------


def test_the_consolidation_folds_the_iterative_pks_into_pks_and_the_route_reads_the_labels_instead() -> None:
    for raw in ("HR-PKS", "NR-PKS", "HR-PKS, TC (Pyr4), PT (UbiA)", "T1PKS", "PKS"):
        assert standardize_product_class(raw) == "PKS", raw
    # the demo's BGC_009: the raw classes of its six tool predictions give the consolidated class PKS ...
    demo_bgc_009 = ["T1PKS, terpene", "trans-AT", "HR-PKS, TC (Pyr4), PT (UbiA)", "PKS, TC", "PKS", "DMATS"]
    assert synthesize_consensus_class(demo_bgc_009) == "PKS"
    # ... which says nothing of iterativeness: the route does, from the FunBGCeX label of the protein (B_CLASS here, because
    # a terpene synthase core outranks the PKS core in the roll-up, D5)
    assert route_of(funbgcex_cores("HR-PKS, TC (Pyr4), PT (UbiA)")).structure_route == B_CLASS


# ---------------------------------------------------------------------------------------------
# The decision, on the real clusters of the demo and two other real samples (T204's REAL table)
# ---------------------------------------------------------------------------------------------

CASES = {case["case"]: case for case in json.loads((FIXTURES / "routing_cases.json").read_text(encoding="utf-8"))}

#: (case, the iterative labels it gives as evidence, the route, the alias). The first five are T204's bypassed clusters: all
#: still bypassed, with the same evidence. The rest are T204's clusters left Tier A: PKS-NRPS (decision D5) and the NRPS of the
#: demo's BGC_007, whose terpene synthase core outranks it (D5), are bypassed now; the others keep the alias.
REAL = [
    ("demo_BGC_009_hrpks_terpene_pt", ["HR-PKS"], B_CLASS, "Bypassed"),
    ("rick_BGC_003_hrpks_pkslike", ["HR-PKS"], B_HOMOLOGY, "Bypassed"),
    ("rick_BGC_006_nrpks_terpene", ["NR-PKS"], B_CLASS, "Bypassed"),
    ("rick_BGC_014_hrpks_ripp", ["HR-PKS"], B_HOMOLOGY, "Bypassed"),
    ("gcf_BGC_014_dmats_pt_excluded", ["NR-PKS"], B_CLASS, "Bypassed"),
    ("rick_BGC_007_fused_pks_nrps", [], B_HOMOLOGY, "Bypassed"),  # T204: Tier A; D5: B_HOMOLOGY, not an iterative label
    ("demo_BGC_007_nrps_and_terpene", [], B_CLASS, "Bypassed"),  # T204: Tier A; two assembled cores in a class-only locus
    ("demo_BGC_003_nrps_like", [], A_PARTIAL, "Tier A"),
    ("demo_BGC_008_collinear_nrps", [], A_ASSEMBLE, "Tier A"),
    ("demo_BGC_002_ripp_only", [], A_PARTIAL, "Tier A"),
    ("gcf_BGC_019_metallophore", [], B_HOMOLOGY, "Bypassed"),  # G3: the NRP-metallophore label, not an iterative PKS
]


def case_prediction_evidence(case: dict) -> list[IterativePksEvidence]:
    """T204's evidence for a real case: the FunBGCeX tool predictions the cores' labels came from, with the label as raw class."""
    cores = [CoreEvidence.model_validate(c) for c in case["cores"]]
    predictions = [
        ToolEvidence(tool_name=label.tool, original_id=label.original_id or "x", raw_class=label.label, start=1, end=9000)
        for c in cores
        for label in c.source_labels
        if label.tool == FUNBGCEX
    ]
    result = routing.route_locus(
        routing.RoutingInputs(cores=cores, mibig_top_hit=case["mibig_top_hit"], a_domains=lambda: [])
    )
    return routing.iterative_pks_evidence(result.cores, predictions)


@pytest.mark.parametrize(("name", "labels", "route", "tier"), REAL, ids=[r[0] for r in REAL])
def test_the_route_on_the_tool_classes_of_real_clusters(name: str, labels: list[str], route: str, tier: str) -> None:
    case = CASES[name]
    assert case["approved"]["structure_route"] == route  # the approved appendix
    evidence_entries = case_prediction_evidence(case)
    assert [label for entry in evidence_entries for label in entry.iterative_pks_classes] == labels, name
    assert routing.tractability_tier_for(route) == tier


def test_any_tool_is_enough_and_no_other_tool_can_clear_it() -> None:
    """The union rule (item 1): a core named by ANY routing tool is routed; another tool's silence, or its different word for the
    same protein, clears nothing. The demo's BGC_009 has antiSMASH T1PKS, f-BGM PKS and one FunBGCeX HR-PKS on one protein."""
    protein = core("P1", "AS:T1PKS", "FG:PKS")
    assert route_of([protein]).structure_route == B_HOMOLOGY  # a modular-or-iterative type I PKS: B_HOMOLOGY by class ...
    assert iterative_labels(None) == []  # ... but no tool named it iterative
    with_hr = core("P1", "AS:T1PKS", "FG:PKS", "FB:HR-PKS")
    result = route_of([with_hr])
    assert result.structure_route == B_HOMOLOGY and result.cores[0].canonical_class == "PKS_HR"  # the specific class replaces the unresolved one
    assert [c.contributions[0].canonical_class for c in result.cores] == ["PKS_HR"]


def test_antismash_t1pks_alone_is_never_iterative_evidence() -> None:
    """T1PKS covers modular and iterative type I PKS alike: on its own it is `PKS_T1_UNRESOLVED` (B_HOMOLOGY), and no evidence."""
    for rule in ("T1PKS", "t1pks"):
        result = route_of([core("P1", f"AS:{rule}")])
        assert result.structure_route == B_HOMOLOGY and result.cores[0].canonical_class == "PKS_T1_UNRESOLVED", rule
        prediction = ToolEvidence(tool_name="antiSMASH_8", original_id="x", raw_class="T1PKS", start=1, end=9000)
        assert routing.iterative_pks_evidence(result.cores, [prediction]) == []


def test_a_ripp_beside_an_iterative_pks_is_no_longer_routed_first() -> None:
    """T204: a RiPP goes to the precursor branch whatever a tool called another gene. D5: the worst route wins, B_HOMOLOGY here;
    the RiPP core keeps its A_PARTIAL route and the locus is mixed."""
    cores = [core("P1", "FB:RiPP PP"), core("P2", "FB:HR-PKS", start=9000)]
    result = route_of(cores)
    assert (result.structure_route, result.mixed_locus) == (B_HOMOLOGY, True)
    assert {c.locus_tag: c.structure_route for c in result.cores} == {"P1": A_PARTIAL, "P2": B_HOMOLOGY}


# ---------------------------------------------------------------------------------------------
# What the record holds
# ---------------------------------------------------------------------------------------------


def test_the_evidence_is_each_tool_prediction_that_named_an_iterative_pks_in_report_order() -> None:
    cluster = bgc(
        "PKS",
        ("antiSMASH_8", "T1PKS, terpene"),
        ("FunBGCeX", "HR-PKS, TC (Pyr4), PT (UbiA)"),
        ("f-BGM", "PKS, TC"),
        ("FunBGCeX", "NR-PKS, HR-PKS, NR-PKS"),
    )
    cores = [
        core("P1", "FB:HR-PKS").model_copy(update={"source_labels": [CoreSourceLabel(tool=FUNBGCEX, label="HR-PKS", original_id="orig2")]}),
        core("P2", "FB:NR-PKS").model_copy(update={"source_labels": [CoreSourceLabel(tool=FUNBGCEX, label="NR-PKS", original_id="orig4")]}),
        core("P3", "AS:T1PKS"),
    ]
    result = route_of(cores)
    entries = routing.iterative_pks_evidence(result.cores, cluster.tool_predictions)
    assert [e.model_dump() for e in entries] == [
        {"tool_name": "FunBGCeX", "original_id": "orig2", "raw_class": "HR-PKS, TC (Pyr4), PT (UbiA)", "iterative_pks_classes": ["HR-PKS"]},
        {"tool_name": "FunBGCeX", "original_id": "orig4", "raw_class": "NR-PKS, HR-PKS, NR-PKS", "iterative_pks_classes": ["NR-PKS", "HR-PKS"]},
    ]
    assert routing.iterative_pks_evidence(route_of([core("P1", "AS:T1PKS")]).cores, cluster.tool_predictions) == []


def predict(cluster: ConsolidatedBGC, cores: list[CoreEvidence], monkeypatch: pytest.MonkeyPatch, **kwargs) -> TierAStructurePrediction:
    monkeypatch.setattr(ChemicalStructurePredictor, "_routing_evidence", lambda self, *a, **k: evidence(cores))
    return ChemicalStructurePredictor().predict_bgc(cluster, skip_raichu=True, skip_bgc_map=True, **kwargs)


def hr_pks_cluster() -> tuple[ConsolidatedBGC, list[CoreEvidence]]:
    cluster = bgc("PKS", ("antiSMASH_8", "T1PKS"), ("FunBGCeX", "HR-PKS, TC (Pyr4), PT (UbiA)"), bgc_id="BGC_009_s1")
    protein = core("P1", "AS:T1PKS").model_copy(
        update={"source_labels": [CoreSourceLabel(tool=FUNBGCEX, label="HR-PKS", original_id="orig2")]}
    )
    return cluster, [protein]


def test_the_bypass_metadata_names_the_reason_the_rule_and_the_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    cluster, cores = hr_pks_cluster()
    metadata = predict(cluster, cores, monkeypatch).metadata
    # every record also says which genes it was read from (T443 part b: `gene_scope`, tested in test_chemical_structure_gene_scope.py)
    assert set(metadata) == {"reason", "gate_rule", "iterative_pks_evidence", "gene_scope"}
    assert metadata["reason"] == TractabilityGate.REASON_ITERATIVE_PKS
    assert metadata["gate_rule"] == routing.ROUTE_METHOD  # FunSuite's reading of the label; the string is the tool's
    assert [IterativePksEvidence.model_validate(e) for e in metadata["iterative_pks_evidence"]]
    json.dumps(metadata)  # the record is written as JSON
    # a locus with no iterative PKS holds the route's own words and nothing else
    other = predict(bgc("Terpene", ("antiSMASH_8", "terpene")), [core("T1", "AS:terpene")], monkeypatch).metadata
    assert set(other) == {"reason", "gene_scope"} and "TERPENE_SYNTHASE: B_CLASS" in other["reason"]


def test_a_bypassed_prediction_of_an_iterative_pks_is_the_record_the_page_and_the_steps_read(monkeypatch: pytest.MonkeyPatch) -> None:
    cluster, cores = hr_pks_cluster()
    prediction = predict(cluster, cores, monkeypatch)
    assert prediction.structure_route == B_HOMOLOGY and prediction.structure_source == "none"
    assert prediction.tractability_tier == "Bypassed" and prediction.status == BYPASSED
    assert prediction.consensus_class == "PKS"  # the consolidated class is not rewritten
    assert prediction.a_domains == [] and prediction.predicted_monomer_sequence == []
    assert prediction.predicted_structure_smiles is None and prediction.structure_completeness is None
    assert prediction.raichu_product_svg is None and prediction.bgc_map_match_score is None and prediction.method is None
    assert "withheld" not in prediction.metadata  # nothing was offered to a scorer, so nothing is withheld
    assert cluster.structure_prediction is prediction
    # the report writes and reads it back unchanged
    assert TierAStructurePrediction.model_validate_json(prediction.model_dump_json()) == prediction


def test_a_sample_run_counts_the_alias_and_records_the_evidence_through_process_sample(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clusters = [
        bgc("PKS", ("antiSMASH_8", "T1PKS"), ("FunBGCeX", "NR-PKS, TC (PbcA)"), bgc_id="BGC_001_s1"),
        bgc("Terpene", ("antiSMASH_8", "terpene"), bgc_id="BGC_002_s1"),
    ]
    report = ConsolidatedSampleReport(
        sample_id="s1", assembly_id="A", created_at="2026-10-07T00:00:00Z", tools_detected=["antiSMASH", "FunBGCeX"],
        total_consolidated_bgcs=2, tier_summary={"High": 2}, class_summary={"PKS": 1, "Terpene": 1}, bgcs=clusters,
    )
    consolidated = tmp_path / "fungi_bgc_consolidated.json"
    consolidated.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    nr_pks = core("P1", "AS:T1PKS").model_copy(update={"source_labels": [CoreSourceLabel(tool=FUNBGCEX, label="NR-PKS", original_id="orig2")]})
    monkeypatch.setattr(
        ChemicalStructurePredictor, "_routing_evidence",
        lambda self, bgc_, *a, **k: evidence([nr_pks] if bgc_.consolidated_id == "BGC_001_s1" else [core("T1", "AS:terpene")]),
    )
    result = ChemicalStructurePredictor().process_sample(
        input_path=consolidated, output_path=tmp_path / "step2.json", skip_raichu=True, skip_bgc_map=True
    )
    assert (result.tier_a_eligible_count, result.tier_a_bypassed_count) == (0, 2)
    assert result.route_counts == {A_ASSEMBLE: 0, A_PARTIAL: 0, B_HOMOLOGY: 1, B_CLASS: 1, REVIEW: 0, SKIP: 0}
    written = json.loads((tmp_path / "step2.json").read_text(encoding="utf-8"))
    by_id = {p["bgc_id"]: p for p in written["predictions"]}
    assert by_id["BGC_001_s1"]["metadata"]["iterative_pks_evidence"][0]["raw_class"] == "NR-PKS, TC (PbcA)"
    assert set(by_id["BGC_002_s1"]["metadata"]) == {"reason", "gene_scope"}  # T443 b: the genes the record was read from


# ---------------------------------------------------------------------------------------------
# One code path: every route asks the same router
# ---------------------------------------------------------------------------------------------


def test_every_chemical_structure_route_asks_the_same_router() -> None:
    """`funsuite chemical-structure` (`predict_bgc`, `process_sample`) and `funsuite maspr` (`predict_sample_with_maspr`) decide through
    the one router (`route_locus` over `routing_inputs`): none carries a gate of its own, and the T204 gate is gone."""
    import inspect

    from funsuite_bgc_np import chemical_structure as module

    assert "self._route(" in inspect.getsource(ChemicalStructurePredictor._predict_routed)
    assert "route_locus(routing_inputs(" in inspect.getsource(ChemicalStructurePredictor._route) or "route_locus(" in inspect.getsource(ChemicalStructurePredictor._route)
    assert "self._maspr_domains(" in inspect.getsource(ChemicalStructurePredictor.process_sample)
    assert "_maspr_loci_for(" in inspect.getsource(module.predict_sample_with_maspr)
    assert "route_locus(routing_inputs(" in inspect.getsource(module._maspr_loci_for)
    assert "self.predict_bgc(" in inspect.getsource(ChemicalStructurePredictor.process_sample)
    source = inspect.getsource(module)
    for retired in ("route_bgc", "is_tier_a_eligible", "TIER_A_CLASSES", "iterative_pks_labels", "bypass_metadata", "ITERATIVE_PKS_CLASSES"):
        assert retired not in source, retired


def test_the_web_job_and_the_snakemake_rule_both_run_funsuite_structure(tmp_path: Path) -> None:
    """Both paths shell out to `funsuite chemical-structure`, which calls `ChemicalStructurePredictor.process_sample`, which asks the router:
    neither carries a gate of its own."""
    web = pipeline_runner.chemical_structure_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path, 2)
    assert web[1:4] == ["-m", "funsuite_bgc_np.cli", "chemical-structure"]

    scripts = str(REPO_ROOT / "workflow" / "scripts")
    sys.path.insert(0, scripts)
    try:
        from strategies import structure_strategies
    finally:
        sys.path.remove(scripts)
    seen: list[list[str]] = []
    with mock.patch.object(structure_strategies, "run_step_command", side_effect=lambda cmd, **kw: seen.append(cmd)):
        structure_strategies.EnsembleStructureStrategy().predict(tmp_path / "c.json", tmp_path / "o.json", tmp_path / "o.tsv")
    assert seen and seen[0][:2] == ["funsuite", "chemical-structure"]
    cli_source = (REPO_ROOT / "src" / "funsuite_bgc_np" / "cli.py").read_text(encoding="utf-8")
    assert "ChemicalStructurePredictor" in cli_source and ".process_sample(" in cli_source


def test_the_route_decision_is_made_in_one_module() -> None:
    """No other file decides what is iterative: the labels live in the approved mapping, the alias in `tractability_tier_for`."""
    producer = REPO_ROOT / "src" / "funsuite_bgc_np" / "chemical_structure.py"
    spelling = re.compile(r"""["'](?:HR|NR|PR)[-_ ]PKS["']""", re.IGNORECASE)
    stray = []
    for root in (REPO_ROOT / "src", REPO_ROOT / "workflow"):
        for path in sorted(root.rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            for match in spelling.finditer(text):
                # ontology.py: the class vocabulary that folds the labels into PKS; routing_mapping.py: the approved table of the labels
                # each tool writes, which names FunBGCeX's own rows
                if path.name not in ("ontology.py", "routing_mapping.py"):
                    stray.append(f"{path.relative_to(REPO_ROOT)} spells {match.group(0)}")
    assert stray == []
    # the alias is derived in one place: every assignment of `tractability_tier=` in the producer calls `tractability_tier_for`
    assignments = re.findall(r"tractability_tier=([^\n,]+)", producer.read_text(encoding="utf-8"))
    assert assignments and all(a.startswith("tractability_tier_for(") for a in assignments), assignments


# ---------------------------------------------------------------------------------------------
# A stale diagram of a cluster that no longer holds a structure is not shown beside "no structure"
# ---------------------------------------------------------------------------------------------


def _sample_with_old_diagrams(tmp_path: Path, tier: str, route: str | None = None) -> tuple[Path, dict]:
    sample = tmp_path / "s1"
    (sample / "chemical_structure" / "raichu").mkdir(parents=True)
    for suffix in ("product", "pathway"):
        (sample / "chemical_structure" / "raichu" / f"BGC_1_raichu_{suffix}.svg").write_text("<svg>old</svg>", encoding="utf-8")
    prediction = {"bgc_id": "BGC_1", "consensus_class": "PKS", "tractability_tier": tier,
                  "status": BYPASSED if tier == "Bypassed" else ELIGIBLE, "a_domains": [], "predicted_monomer_sequence": []}
    if route is not None:
        prediction["structure_route"] = route
    (sample / "chemical_structure" / "chemical_structure.json").write_text(json.dumps({"predictions": [prediction]}), encoding="utf-8")
    return sample, {"sample_id": "s1", "bgcs": [{"consolidated_id": "BGC_1"}]}


def test_a_bypassed_record_embeds_no_diagram_left_by_an_earlier_run(tmp_path: Path) -> None:
    """Chemical Structure reruns in the same results directory keep the old `<id>_raichu_*.svg`; the record says no structure."""
    sample, data = _sample_with_old_diagrams(tmp_path, "Bypassed")
    enrichment = pipeline_runner.merge_step_reports(data, sample)
    record = enrichment.data["bgcs"][0]["structure_prediction"]
    assert record["tractability_tier"] == "Bypassed"
    assert "raichu_product_svg_content" not in record and "raichu_svg" not in record
    assert "raichu_pathway_svg_content" not in record
    assert enrichment.failures == [] and enrichment.warnings == []


def test_a_partial_record_embeds_no_diagram_either_though_it_is_tier_a(tmp_path: Path) -> None:
    """T233: an A_PARTIAL record (an NRPS-like enzyme, a RiPP) is Tier A by the alias and holds building blocks, never a SMILES: a
    diagram an earlier run drew for that BGC id is not shown beside it."""
    sample, data = _sample_with_old_diagrams(tmp_path, "Tier A", route=A_PARTIAL)
    record = pipeline_runner.merge_step_reports(data, sample).data["bgcs"][0]["structure_prediction"]
    assert record["tractability_tier"] == "Tier A" and record["structure_route"] == A_PARTIAL
    assert "raichu_product_svg_content" not in record and "raichu_svg" not in record and "raichu_pathway_svg_content" not in record


def test_an_assembled_record_still_embeds_its_diagrams(tmp_path: Path) -> None:
    sample, data = _sample_with_old_diagrams(tmp_path, "Tier A", route=A_ASSEMBLE)
    record = pipeline_runner.merge_step_reports(data, sample).data["bgcs"][0]["structure_prediction"]
    assert record["raichu_product_svg_content"] == "<svg>old</svg>"
    assert record["raichu_pathway_svg_content"] == "<svg>old</svg>"


def test_a_record_of_an_older_report_still_embeds_its_diagrams(tmp_path: Path) -> None:
    """A report written before T233 has no route: it is judged by its tier alone, as before."""
    sample, data = _sample_with_old_diagrams(tmp_path, "Tier A")
    record = pipeline_runner.merge_step_reports(data, sample).data["bgcs"][0]["structure_prediction"]
    assert record["raichu_product_svg_content"] == "<svg>old</svg>"
    assert record["raichu_pathway_svg_content"] == "<svg>old</svg>"


def test_nrps_helpers_of_the_kit_make_the_routes_they_say() -> None:
    """The builders the Chemical Structure tests share: a two-module NRPS line is A_ASSEMBLE once its A domains are called, an NRPS-like core
    is A_PARTIAL (a guard against a builder drifting from the router)."""
    called = [
        ADomainFeature(domain_id=f"{t}_A1", locus_tag=t, domain_type="A", tool="x", predicted_substrate="Leu")
        for t in ("N1", "N2")
    ]
    assert route_of(nrps_line("N1", "N2"), a_domains=lambda: called).structure_route == A_ASSEMBLE
    assert route_of([nrps_like("L1")]).structure_route == A_PARTIAL
