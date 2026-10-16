"""The Tractability Gate bypasses an iterative fungal PKS by the raw class a tool wrote (T204).

The guide (``docs/step_02_structure_prediction.md`` section 2.1) says HR-PKS and NR-PKS are iterative
single enzymes with no collinear domain order and are bypassed. The consolidation folds ``HR-PKS``,
``NR-PKS`` and ``T1PKS`` into the one class ``PKS`` (a collinear class), so the consolidated class can
never say it: the gate reads the raw class of each tool prediction instead. The rule, in one place
(``TractabilityGate.iterative_pks_evidence``): a cluster whose class would run is bypassed when ANY tool's
raw class has a label ``HR-PKS`` or ``NR-PKS``; antiSMASH's ``T1PKS``, f-BGM's ``PKS`` and the like do not
trigger it.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from unittest import mock

import pytest

from funsuite_bgc_np.consolidation.models import (
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    IterativePksEvidence,
    MobilomeContext,
    TierAStructurePrediction,
    ToolEvidence,
)
from funsuite_bgc_np.consolidation.ontology import standardize_product_class, synthesize_consensus_class
from funsuite_bgc_np.server import pipeline_runner
from funsuite_bgc_np.step2_structure_predictor import Step2StructurePredictor, TractabilityGate

REPO_ROOT = Path(__file__).resolve().parent.parent
BYPASSED = TractabilityGate.STATUS_BYPASSED
ELIGIBLE = TractabilityGate.STATUS_ELIGIBLE
RIPP = TractabilityGate.STATUS_RIPP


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


# ---------------------------------------------------------------------------------------------
# Every spelling a tool writes, and the ones it must not match
# ---------------------------------------------------------------------------------------------

LABEL_TABLE = [
    # FunBGCeX's `Core enzymes` column (comma + space), as the real output writes it
    ("HR-PKS", ["HR-PKS"]),
    ("NR-PKS", ["NR-PKS"]),
    ("HR-PKS, TC (Pyr4), PT (UbiA)", ["HR-PKS"]),  # the demo's BGC_009 (tests/fixtures/funbgcex/allBGCs.csv, BGC10)
    ("NR-PKS, TC (SHC/OSC), PT (DMATS)", ["NR-PKS"]),  # a slash inside one label is not a separator
    ("HR-PKS, PKS-like", ["HR-PKS"]),
    ("PKS-like, HR-PKS", ["HR-PKS"]),
    ("HR-PKS, HR-PKS", ["HR-PKS"]),  # two enzymes of the same class: one label
    ("HR-PKS, NR-PKS", ["HR-PKS", "NR-PKS"]),  # in the order written
    ("NR-PKS, HR-PKS", ["NR-PKS", "HR-PKS"]),
    ("HR-PKS, RiPP PP", ["HR-PKS"]),
    ("HR-PKS, NRPS", ["HR-PKS"]),  # a hybrid cluster: the iterative enzyme is still named
    # case, spacing and the separators the gate's own `normalize_class` folds
    ("hr-pks", ["HR-PKS"]),
    ("Nr-Pks", ["NR-PKS"]),
    ("  HR-PKS  ", ["HR-PKS"]),
    ("HR_PKS", ["HR-PKS"]),
    ("HR PKS", ["HR-PKS"]),
    ("hr-pks,TC (Pyr4)", ["HR-PKS"]),  # no space after the comma
    ("T1PKS,HR-PKS", ["HR-PKS"]),
    ("T1PKS; HR-PKS", ["HR-PKS"]),  # a semicolon separates too
    (" , HR-PKS ,, ", ["HR-PKS"]),  # empty labels are dropped
    # what says nothing of an iterative enzyme: antiSMASH, f-BGM, SMIPS, CoreFinder, CASSIS, icsBGC, starfish
    ("T1PKS", []),
    ("T1PKS, terpene", []),
    ("T1PKS, indole, terpene", []),
    ("T2PKS", []),
    ("T3PKS", []),
    ("transAT-PKS", []),
    ("PKS", []),
    ("PKS, TC", []),
    ("PKS-like", []),
    ("Polyketide", []),
    ("trans-AT", []),
    ("KS-only", []),
    ("NRPS", []),
    ("NRPS-like*", []),
    ("NRPS-PKS hybrid", []),
    ("PKS-NRPS", []),
    ("NRPS-PKS", []),
    ("PKS/NRPS", []),
    ("terpene", []),
    ("DMATS", []),
    ("Isocyanide", []),
    ("Other", []),
    ("starship-unclassified", []),
    ("", []),
    (",", []),
    (None, []),
    # PR-PKS (FunBGCeX's partially reducing PKS) is iterative too, but the guide names HR-PKS and NR-PKS only,
    # and the PKS-NRPS / NRPS-PKS rows above are Tier A in its section 2.2: they are intentionally left Tier A
    # (the user will open a card on that subject)
    ("PR-PKS", []),
    # a label is a whole entry of the list, never a piece of free text
    ("HR-PKS-like", []),
    ("HR-PKS-ish, NR-PKS-like", []),
    ("XHR-PKS", []),
    ("HR-PKSX", []),
    ("PKS-HR", []),
    ("HRPKS", []),
    ("NRPKS", []),
    ("HR-PKS/NRPS", []),
    ("NR-PKS/NR-PKS", []),
    ("not an HR-PKS at all", []),
    ("HR-PKS (putative)", []),
    ("HR - PKS", []),
]


@pytest.mark.parametrize(("raw_class", "expected"), LABEL_TABLE, ids=[repr(raw) for raw, _ in LABEL_TABLE])
def test_the_labels_of_a_raw_class_that_name_an_iterative_pks(raw_class: str | None, expected: list[str]) -> None:
    assert TractabilityGate.iterative_pks_labels(raw_class) == expected


def test_a_raw_class_is_split_on_commas_and_semicolons_only() -> None:
    assert TractabilityGate.raw_class_labels("HR-PKS, TC (Pyr4), PT (UbiA)") == ["HR-PKS", "TC (PYR4)", "PT (UBIA)"]
    assert TractabilityGate.raw_class_labels("NR-PKS;TC (SHC/OSC)") == ["NR-PKS", "TC (SHC/OSC)"]
    assert TractabilityGate.raw_class_labels("hr_pks") == ["HR PKS"]  # normalised like a class
    assert TractabilityGate.raw_class_labels("") == [] and TractabilityGate.raw_class_labels(None) == []


def test_the_iterative_labels_are_the_two_the_guide_names() -> None:
    assert TractabilityGate.ITERATIVE_PKS_CLASSES == ("HR-PKS", "NR-PKS")
    guide = (REPO_ROOT / "docs" / "step_02_structure_prediction.md").read_text(encoding="utf-8")
    section = guide[guide.index("### 2.1") : guide.index("### 2.2")]
    assert "Iterative Fungal PKS (HR-PKS and NR-PKS)" in section
    # the rule is stated where the gate's reader looks, in the words the code uses
    assert "any" in section.lower() and "raw class" in section.lower() and "T1PKS" in section


# ---------------------------------------------------------------------------------------------
# The premise: the consolidated class cannot bypass an iterative PKS
# ---------------------------------------------------------------------------------------------


def test_the_consolidation_folds_the_iterative_pks_into_pks_which_the_gate_processes() -> None:
    for raw in ("HR-PKS", "NR-PKS", "HR-PKS, TC (Pyr4), PT (UbiA)", "T1PKS", "PKS"):
        assert standardize_product_class(raw) == "PKS", raw
    # the demo's BGC_009: the raw classes of its six tool predictions give the consolidated class PKS ...
    demo_bgc_009 = ["T1PKS, terpene", "trans-AT", "HR-PKS, TC (Pyr4), PT (UbiA)", "PKS, TC", "PKS", "DMATS"]
    assert synthesize_consensus_class(demo_bgc_009) == "PKS"
    # ... which is a Tier A class: by class alone it ran, and by class alone it always will
    assert TractabilityGate.is_tier_a_eligible("PKS") is True


# ---------------------------------------------------------------------------------------------
# The decision, on the real tool classes of the demo and two other real samples
# ---------------------------------------------------------------------------------------------

REAL = [
    # (where, consensus class, tool predictions as the report holds them, bypassed?)
    ("demo NC_007199.1 BGC_009", "PKS",
     [("antiSMASH_8", "T1PKS, terpene"), ("SMIPS", "trans-AT"), ("FunBGCeX", "HR-PKS, TC (Pyr4), PT (UbiA)"),
      ("f-BGM", "PKS, TC"), ("SMIPS", "PKS"), ("SMIPS", "DMATS")], True),
    ("demo NC_007199.1 BGC_003 NRPS-like", "NRPS",
     [("antiSMASH_8", "NRPS-like"), ("FunBGCeX", "NRPS-like"), ("CASSIS", ""), ("SMIPS", "NRPS-like*")], False),
    ("demo NC_007199.1 BGC_007 NRPS", "NRPS",
     [("antiSMASH_8", "NRPS, terpene"), ("FunBGCeX", "NRPS"), ("SMIPS", "NRPS"), ("FunBGCeX", "NRPS, chimeric TS"),
      ("f-BGM", "NRPS"), ("f-BGM", "Other")], False),
    ("demo NC_007199.1 BGC_002 RiPP", "RiPP", [("FunBGCeX", "RiPP PP")], False),
    ("Rickiella_edulis BGC_003 T1PKS + HR-PKS, PKS-like", "PKS",
     [("antiSMASH_8", "T1PKS"), ("FunBGCeX", "HR-PKS, PKS-like")], True),
    ("Rickiella_edulis BGC_006 NR-PKS", "PKS",
     [("antiSMASH_8", "terpene, T1PKS"), ("FunBGCeX", "NR-PKS, TC (PbcA)")], True),
    ("Rickiella_edulis BGC_007 PKS-NRPS hybrid", "Hybrid PKS-NRPS",
     [("antiSMASH_8", "NRPS, T1PKS"), ("FunBGCeX", "PKS-NRPS")], False),
    ("Rickiella_edulis BGC_014 HR-PKS, RiPP PP", "PKS",
     [("antiSMASH_8", "T1PKS"), ("FunBGCeX", "HR-PKS, RiPP PP")], True),
    ("Rickiella_edulis BGC_024 HR-PKS twice", "PKS",
     [("antiSMASH_8", "T1PKS"), ("FunBGCeX", "HR-PKS, HR-PKS")], True),
    ("Rickiella_edulis BGC_030 T1PKS + PKS-like", "PKS",
     [("antiSMASH_8", "T1PKS"), ("FunBGCeX", "PKS-like")], False),
    ("GCF_000585535.1 BGC_012 five tools", "PKS",
     [("antiSMASH_8", "T1PKS"), ("f-BGM", "PKS"), ("CASSIS", ""), ("CASSIS", ""), ("FunBGCeX", "NR-PKS"),
      ("SMIPS", "PKS"), ("CoreFinder", "Polyketide")], True),
    ("GCF_000585535.1 BGC_014 NR-PKS, TC (SHC/OSC), PT (DMATS)", "PKS",
     [("antiSMASH_8", "T1PKS, indole, terpene"), ("FunBGCeX", "NR-PKS, TC (SHC/OSC), PT (DMATS)"),
      ("f-BGM", "PKS, PT"), ("SMIPS", "PKS"), ("SMIPS", "DMATS"), ("CoreFinder", "Polyketide")], True),
    # a consolidated Hybrid whose only iterative evidence is one tool's HR-PKS (SMIPS calls the anchor "NRPS-PKS
    # hybrid"): bypassed, the rule's one judgment call, reported on the card. Its record under the old gate was one
    # AT domain and the fragment OC(=O)C[*], the same non-structure as BGC_009's.
    ("GCF_000585535.1 BGC_038 Hybrid with HR-PKS", "Hybrid PKS-NRPS",
     [("antiSMASH_8", "T1PKS"), ("FunBGCeX", "HR-PKS"), ("f-BGM", "Other"), ("SMIPS", "NRPS-PKS hybrid"),
      ("CoreFinder", "Terpene")], True),
    ("GCF_000585535.1 BGC_064 trans-AT", "PKS",
     [("SMIPS", "trans-AT"), ("SMIPS", "PKS"), ("CoreFinder", "Other")], False),
    ("GCF_000585535.1 BGC_027 trans-AT", "PKS", [("SMIPS", "trans-AT"), ("CoreFinder", "Polyketide")], False),
    ("GCF_000585535.1 BGC_045 T3PKS", "PKS",
     [("antiSMASH_8", "T3PKS"), ("FunBGCeX", "T3PKS"), ("f-BGM", "Other"), ("CoreFinder", "Terpene")], False),
    ("GCF_000585535.1 BGC_019 NRPS", "NRPS",
     [("antiSMASH_8", "NRP-metallophore, NRPS"), ("FunBGCeX", "NRPS"), ("f-BGM", "NRPS"), ("SMIPS", "NRPS"),
      ("CoreFinder", "NRP")], False),
    ("GCF_000585535.1 BGC_043 RiPP", "RiPP", [("FunBGCeX", "RiPP PP"), ("CoreFinder", "RiPP")], False),
]


@pytest.mark.parametrize(("where", "consensus_class", "tools", "bypassed"), REAL, ids=[r[0] for r in REAL])
def test_the_gate_on_the_tool_classes_of_real_clusters(
    where: str, consensus_class: str, tools: list[tuple[str, str]], bypassed: bool
) -> None:
    cluster = bgc(consensus_class, *tools)
    eligible, status = TractabilityGate.route_bgc(cluster)
    if consensus_class == "RiPP":
        assert (eligible, status) == (True, RIPP)
    else:
        assert (eligible, status) == ((False, BYPASSED) if bypassed else (True, ELIGIBLE)), where
    assert bool(TractabilityGate.iterative_pks_evidence(cluster)) is bypassed, where


def test_any_tool_is_enough_and_no_other_tool_can_clear_it() -> None:
    """The rule is `any`: the demo's BGC_009 has a SMIPS `trans-AT`, f-BGM and SMIPS `PKS`, antiSMASH `T1PKS`,
    and one FunBGCeX `HR-PKS`; an `all` rule would have kept it (a measured counter-example, card T204)."""
    tools = [("antiSMASH_8", "T1PKS"), ("SMIPS", "trans-AT"), ("f-BGM", "PKS"), ("SMIPS", "PKS")]
    assert TractabilityGate.route_bgc(bgc("PKS", *tools)) == (True, ELIGIBLE)
    for position in range(len(tools) + 1):
        tools_with = [*tools[:position], ("FunBGCeX", "HR-PKS"), *tools[position:]]
        assert TractabilityGate.route_bgc(bgc("PKS", *tools_with)) == (False, BYPASSED), position
    assert TractabilityGate.route_bgc(bgc("PKS", ("FunBGCeX", "NR-PKS"))) == (False, BYPASSED)


def test_antismash_t1pks_alone_never_triggers_the_rule() -> None:
    """T1PKS covers modular and iterative type I PKS: on its own it says nothing, whatever else is in the string."""
    for raw in ("T1PKS", "T1PKS, terpene", "T1PKS, T1PKS", "t1pks", "T1PKS, NRPS"):
        assert TractabilityGate.route_bgc(bgc("PKS", ("antiSMASH_8", raw))) == (True, ELIGIBLE), raw


def test_the_gate_keeps_its_old_answers_where_no_tool_names_an_iterative_pks() -> None:
    """Every class the gate bypassed or ran before still goes the same way without iterative evidence."""
    for cls, eligible in [("NRPS", True), ("PKS", True), ("Hybrid PKS-NRPS", True), ("Terpene", False),
                          ("Alkaloid", False), ("Isocyanide", False), ("Saccharide", False), ("Other", False)]:
        assert TractabilityGate.route_bgc(bgc(cls))[0] is eligible, cls
        assert TractabilityGate.route_bgc(bgc(cls, ("antiSMASH_8", "T1PKS"), ("f-BGM", "PKS")))[0] is eligible, cls
    # a report with no tool predictions at all (an older one) is decided by its class alone
    assert TractabilityGate.route_bgc(bgc("PKS")) == (True, ELIGIBLE)


def test_a_ripp_goes_to_the_precursor_branch_whatever_a_tool_called_another_gene() -> None:
    cluster = bgc("RiPP", ("FunBGCeX", "RiPP PP"), ("FunBGCeX", "HR-PKS"))
    assert TractabilityGate.route_bgc(cluster) == (True, RIPP)
    assert TractabilityGate.iterative_pks_evidence(cluster)  # the evidence exists; the RiPP branch does not use it


def test_a_class_the_gate_bypassed_keeps_its_old_reason_even_with_iterative_evidence() -> None:
    cluster = bgc("Terpene", ("antiSMASH_8", "terpene"), ("FunBGCeX", "HR-PKS, TC (Pyr4)"))
    assert TractabilityGate.route_bgc(cluster) == (False, BYPASSED)
    assert TractabilityGate.bypass_metadata(cluster) == {"reason": TractabilityGate.REASON_CLASS}


# ---------------------------------------------------------------------------------------------
# What the record holds
# ---------------------------------------------------------------------------------------------


def test_the_evidence_is_each_tool_prediction_that_names_one_in_report_order() -> None:
    cluster = bgc(
        "PKS",
        ("antiSMASH_8", "T1PKS, terpene"),
        ("FunBGCeX", "HR-PKS, TC (Pyr4), PT (UbiA)"),
        ("f-BGM", "PKS, TC"),
        ("FunBGCeX", "NR-PKS, HR-PKS, NR-PKS"),
    )
    evidence = TractabilityGate.iterative_pks_evidence(cluster)
    assert [e.model_dump() for e in evidence] == [
        {"tool_name": "FunBGCeX", "original_id": "orig2", "raw_class": "HR-PKS, TC (Pyr4), PT (UbiA)",
         "iterative_pks_classes": ["HR-PKS"]},
        {"tool_name": "FunBGCeX", "original_id": "orig4", "raw_class": "NR-PKS, HR-PKS, NR-PKS",
         "iterative_pks_classes": ["NR-PKS", "HR-PKS"]},
    ]
    assert TractabilityGate.iterative_pks_evidence(bgc("PKS", ("antiSMASH_8", "T1PKS"))) == []


def test_the_bypass_metadata_names_the_reason_the_rule_and_the_evidence() -> None:
    by_class = TractabilityGate.bypass_metadata(bgc("Terpene", ("antiSMASH_8", "terpene")))
    assert by_class == {"reason": "Class does not follow collinear assembly-line logic"}
    cluster = bgc("PKS", ("antiSMASH_8", "T1PKS"), ("FunBGCeX", "HR-PKS, TC (Pyr4), PT (UbiA)"))
    metadata = TractabilityGate.bypass_metadata(cluster)
    assert set(metadata) == {"reason", "gate_rule", "iterative_pks_evidence"}
    assert metadata["reason"] == TractabilityGate.REASON_ITERATIVE_PKS
    assert metadata["reason"] != by_class["reason"]
    assert metadata["gate_rule"] == "funsuite-heuristic:iterative-pks-raw-class"  # FunSuite's reading of the tool's string
    assert [IterativePksEvidence.model_validate(e) for e in metadata["iterative_pks_evidence"]]
    json.dumps(metadata)  # the record is written as JSON


def test_a_bypassed_prediction_of_an_iterative_pks_is_the_record_the_page_and_the_steps_read() -> None:
    cluster = bgc("PKS", ("antiSMASH_8", "T1PKS"), ("FunBGCeX", "HR-PKS, TC (Pyr4), PT (UbiA)"), bgc_id="BGC_009_s1")
    prediction = Step2StructurePredictor().predict_bgc(cluster)
    assert prediction.tractability_tier == "Bypassed" and prediction.status == BYPASSED
    assert prediction.consensus_class == "PKS"  # the consolidated class is not rewritten
    assert prediction.a_domains == [] and prediction.predicted_monomer_sequence == []
    assert prediction.predicted_structure_smiles is None and prediction.structure_completeness is None
    assert prediction.raichu_product_svg is None and prediction.bgc_map_match_score is None and prediction.method is None
    assert prediction.metadata == TractabilityGate.bypass_metadata(cluster)
    assert "withheld" not in prediction.metadata  # nothing was offered to a scorer, so nothing is withheld
    assert cluster.structure_prediction is prediction
    # the report writes and reads it back unchanged
    again = TierAStructurePrediction.model_validate_json(prediction.model_dump_json())
    assert again == prediction


def test_a_sample_run_counts_it_bypassed_and_records_the_evidence_through_process_sample(tmp_path: Path) -> None:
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
    result = Step2StructurePredictor().process_sample(
        input_path=consolidated, output_path=tmp_path / "step2.json", skip_raichu=True, skip_bgc_map=True
    )
    assert (result.tier_a_eligible_count, result.tier_a_bypassed_count) == (0, 2)
    written = json.loads((tmp_path / "step2.json").read_text(encoding="utf-8"))
    by_id = {p["bgc_id"]: p for p in written["predictions"]}
    assert by_id["BGC_001_s1"]["metadata"]["iterative_pks_evidence"][0]["raw_class"] == "NR-PKS, TC (PbcA)"
    assert by_id["BGC_002_s1"]["metadata"] == {"reason": TractabilityGate.REASON_CLASS}


def test_every_step2_route_asks_the_same_gate() -> None:
    """`funsuite structure` (`predict_bgc`), `funsuite maspr` (`predict_sample_with_maspr`) and the MASPR batch
    (`process_sample`) all decide through `TractabilityGate.route_bgc`: a cluster the gate bypasses sends no
    domain to MASPR either."""
    import inspect

    from funsuite_bgc_np import step2_structure_predictor as module

    # `predict_bgc` records the structure route beside the gate's decision (T228) and leaves the decision to
    # `_predict_bgc_gated`, which holds the unchanged body that asks the gate.
    for function in (module.predict_sample_with_maspr, Step2StructurePredictor._predict_bgc_gated, Step2StructurePredictor.process_sample):
        assert "TractabilityGate.route_bgc(" in inspect.getsource(function), function.__qualname__
    assert "self._predict_bgc_gated(" in inspect.getsource(Step2StructurePredictor.predict_bgc)


# ---------------------------------------------------------------------------------------------
# The real FunBGCeX output the label spelling rests on
# ---------------------------------------------------------------------------------------------


def test_the_real_funbgcex_row_of_the_demo_reads_as_iterative(tmp_path: Path) -> None:
    from funsuite_bgc_np.consolidation.parsers.funbgcex import FunBGCeXParser

    tool_dir = tmp_path / "funbgcex"
    tool_dir.mkdir()
    (tool_dir / "funbgcex_manifest.json").write_text('{"version": "1.0.1"}', encoding="utf-8")
    (tool_dir / "allBGCs.csv").write_bytes((REPO_ROOT / "tests" / "fixtures" / "funbgcex" / "allBGCs.csv").read_bytes())
    rows = {b.original_id: b.raw_class for b in FunBGCeXParser().parse(tool_dir, "NC_007199.1")}
    assert rows["BGC10"] == "HR-PKS, TC (Pyr4), PT (UbiA)"
    iterative = {original_id for original_id, raw in rows.items() if TractabilityGate.iterative_pks_labels(raw)}
    assert iterative == {"BGC10"}  # the one iterative PKS of the real run; BGC9 `NRPS, NRPS` and the others are not


# ---------------------------------------------------------------------------------------------
# One code path: the CLI, the web job and the Snakemake rule
# ---------------------------------------------------------------------------------------------


def test_the_web_job_and_the_snakemake_rule_both_run_funsuite_structure(tmp_path: Path) -> None:
    """Both paths shell out to `funsuite structure`, which calls `Step2StructurePredictor.process_sample`, which asks
    `TractabilityGate.route_bgc`: neither carries a gate of its own."""
    web = pipeline_runner.step2_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path, 2)
    assert web[1:4] == ["-m", "funsuite_bgc_np.cli", "structure"]

    scripts = str(REPO_ROOT / "workflow" / "scripts")
    sys.path.insert(0, scripts)
    try:
        from strategies import structure_strategies
    finally:
        sys.path.remove(scripts)
    seen: list[list[str]] = []
    with mock.patch.object(structure_strategies, "run_step_command", side_effect=lambda cmd, **kw: seen.append(cmd)):
        structure_strategies.EnsembleStructureStrategy().predict(tmp_path / "c.json", tmp_path / "o.json", tmp_path / "o.tsv")
    assert seen and seen[0][:2] == ["funsuite", "structure"]
    cli_source = (REPO_ROOT / "src" / "funsuite_bgc_np" / "cli.py").read_text(encoding="utf-8")
    assert "Step2StructurePredictor" in cli_source and ".process_sample(" in cli_source


def test_the_gate_decision_is_made_in_one_module() -> None:
    """No other file decides what is iterative: the labels, the rule and the class test live in the gate."""
    gate = REPO_ROOT / "src" / "funsuite_bgc_np" / "step2_structure_predictor.py"
    owners = {"is_tier_a_eligible(", "iterative_pks_labels(", "iterative_pks_evidence(", "ITERATIVE_PKS_CLASSES", "TIER_A_CLASSES"}
    spelling = re.compile(r"""["'](?:HR|NR)[-_ ]PKS["']""", re.IGNORECASE)
    stray = []
    for root in (REPO_ROOT / "src", REPO_ROOT / "workflow"):
        for path in sorted(root.rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            if path == gate:
                continue
            for owner in owners:
                if owner in text:
                    stray.append(f"{path.relative_to(REPO_ROOT)} uses {owner}")
            for match in spelling.finditer(text):
                # ontology.py: the class vocabulary that folds the labels into PKS; routing_mapping.py: the approved table of the
                # labels each tool writes (T228), which names FunBGCeX's own HR-PKS / NR-PKS rows. The gate's rule retires in T233.
                if path.name not in ("ontology.py", "routing_mapping.py"):
                    stray.append(f"{path.relative_to(REPO_ROOT)} spells {match.group(0)}")
    assert stray == []


# ---------------------------------------------------------------------------------------------
# A stale diagram of a cluster that is now bypassed is not shown beside "no structure"
# ---------------------------------------------------------------------------------------------


def _sample_with_old_diagrams(tmp_path: Path, tier: str) -> tuple[Path, dict]:
    sample = tmp_path / "s1"
    (sample / "structures" / "raichu").mkdir(parents=True)
    for suffix in ("product", "pathway"):
        (sample / "structures" / "raichu" / f"BGC_1_raichu_{suffix}.svg").write_text("<svg>old</svg>", encoding="utf-8")
    prediction = {"bgc_id": "BGC_1", "consensus_class": "PKS", "tractability_tier": tier,
                  "status": BYPASSED if tier == "Bypassed" else ELIGIBLE, "a_domains": [], "predicted_monomer_sequence": []}
    (sample / "structures" / "step2_predictions.json").write_text(json.dumps({"predictions": [prediction]}), encoding="utf-8")
    return sample, {"sample_id": "s1", "bgcs": [{"consolidated_id": "BGC_1"}]}


def test_a_bypassed_record_embeds_no_diagram_left_by_an_earlier_run(tmp_path: Path) -> None:
    """Step 2 reruns in the same results directory keep the old `<id>_raichu_*.svg`; the record says no structure."""
    sample, data = _sample_with_old_diagrams(tmp_path, "Bypassed")
    enrichment = pipeline_runner.merge_step_reports(data, sample)
    record = enrichment.data["bgcs"][0]["structure_prediction"]
    assert record["tractability_tier"] == "Bypassed"
    assert "raichu_product_svg_content" not in record and "raichu_svg" not in record
    assert "raichu_pathway_svg_content" not in record
    assert enrichment.failures == [] and enrichment.warnings == []


def test_a_tier_a_record_still_embeds_its_diagrams(tmp_path: Path) -> None:
    sample, data = _sample_with_old_diagrams(tmp_path, "Tier A")
    record = pipeline_runner.merge_step_reports(data, sample).data["bgcs"][0]["structure_prediction"]
    assert record["raichu_product_svg_content"] == "<svg>old</svg>"
    assert record["raichu_pathway_svg_content"] == "<svg>old</svg>"
