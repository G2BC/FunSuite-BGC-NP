"""An f-BGM call that nothing supports is evidence, not a BGC, on a Gene Prediction Starship (T641).

The user's decision of 2026-11-01, "Rule now, calibrate later": for an input that came from Gene Prediction, an f-BGM call that no other BGC Mining detector supports and that
holds no putative core enzyme is kept as evidence in ``metadata.fbgm_evidence_only`` and is not made a BGC; f-BGM itself and every genome input are unchanged
(``consolidation/fbgm_evidence.py``). The real consolidation runs on the Gene Prediction trees the step's own writer makes (a synthetic sequence of two genes, no predictor) and
on an f-BGM ``putative_BGC.csv`` read by the real parser; another detector's call is added to the raw predictions in the one place a test may (``extract_predictions``).
The cases of SSB000352.1 and SSB000034.1 of the review no longer exist as trees: the lone ankyrin-peptide call and the "no f-BGM call" case are these synthetic ones.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np.consolidation import consolidate_sample
from funsuite_bgc_np.consolidation.etl import ConsolidationEngine
from funsuite_bgc_np.consolidation.fbgm_evidence import (
    FBGM_EVIDENCE_KEY,
    FBGM_EVIDENCE_ONLY_RULE_VERSION,
    fbgm_evidence_only_enabled,
    is_evidence_only_group,
    set_aside_fbgm_calls,
)
from funsuite_bgc_np.consolidation.models import (
    FBGM_EVIDENCE_ONLY_METHOD,
    ConsolidatedSampleReport,
    FbgmEvidenceOnlyMetadata,
    WholeStarshipRuleMetadata,
)
from funsuite_bgc_np.consolidation.parsers.base import RawBGC
from funsuite_bgc_np.consolidation.parsers.fbgm import FBGM_CSV_COLUMNS
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bgc_mining_from_gene_prediction import Step0, step_record_id  # noqa: E402
from test_whole_starship_bgc import OPTIONS, STEP_0  # noqa: E402

pytestmark = pytest.mark.usefixtures("corefinder_stand_in")

G1 = f"{step_record_id()}_g00010"
G2 = f"{step_record_id()}_g00020"
FBGM_METHOD = "upstream:f-bgm@1d5430b"


def consolidated(step: Step0, **kwargs) -> ConsolidatedSampleReport:
    return consolidate_sample(
        sample_dir=step.sample_dir, assembly_path=step.genbank, input_from_step=kwargs.pop("input_from_step", STEP_0), **OPTIONS, **kwargs
    )


def write_fbgm_run(step: Step0, rows: list[dict]) -> None:
    """An f-BGM run whose ``putative_BGC.csv`` has ``rows`` (the real parser reads it, with the manifest the wrapper writes)."""
    import json

    run = step.sample_dir / "fbgm" / "prediction_result" / "1790000000"
    (run / "putative_BGC_detail").mkdir(parents=True)
    (step.sample_dir / "fbgm" / "fbgm_manifest.json").write_text(json.dumps({"source_commit": "1d5430b6c419f88af60b3b2c35fc28cf8f9e6c4f"}), encoding="utf-8")
    with (run / "putative_BGC.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(FBGM_CSV_COLUMNS)
        for row in rows:
            core = f"{{'{row['gene']}': {list(row['core'])!r}}}" if row.get("core") else "{}"
            pfam = f"{{'{row['gene']}': {list(row['pfam'])!r}}}" if row.get("pfam") else "{}"
            writer.writerow([row.get("id", "BGC_1"), step_record_id(), row["start"], row["end"], "1", f"['{row['gene']}']", core, pfam, row["mean"], row["max"]])


def lone_call(**kwargs) -> dict:
    """The user's SSB000756.1 case: one DDE transposase peptide, confidence 0.0006, no core enzyme."""
    return {"gene": G1, "start": 100, "end": 900, "mean": "0.0006", "max": "0.0006", "pfam": ["HTH_32", "HTH_33", "DDE_3"], **kwargs}


def antismash(start: int, end: int, genes: list[str]) -> RawBGC:
    return RawBGC(tool_name="antiSMASH_8", original_id="region001", scaffold=step_record_id(), start=start, end=end, raw_class="T1PKS", core_genes=genes, all_genes=genes)


def with_extra_predictions(monkeypatch, *extra: RawBGC) -> None:
    """Add detector predictions to what the real parsers read (the only place a unit test stands in for another detector's output)."""
    original = ConsolidationEngine.extract_predictions

    def wrapped(self, *args, **kwargs):
        raw, captains, detected = original(self, *args, **kwargs)
        return [*raw, *extra], captains, [*detected, *{p.tool_name for p in extra}]

    monkeypatch.setattr(ConsolidationEngine, "extract_predictions", wrapped)


class TestALoneFbgmCallWithNoCoreEnzymeOnAStep0SequenceIsEvidence:
    def test_it_is_no_bgc_and_the_whole_sequence_rule_applies(self, tmp_path):
        step = Step0(tmp_path)
        write_fbgm_run(step, [lone_call()])
        report = consolidated(step, asked_tools=["antismash", "fbgm"])
        assert report.total_consolidated_bgcs == 1 and len(report.bgcs) == 1
        (bgc,) = report.bgcs
        # the one BGC is the whole-sequence BGC (T589), which no tool called: f-BGM's call is not a tool prediction of it
        assert bgc.whole_sequence is not None and bgc.tool_predictions == [] and bgc.consolidated_id == f"BGC_001_{step_record_id()}"
        assert "f-BGM" not in bgc.metadata["tools"] and bgc.metadata["tool_count"] == 0
        assert all(not gene.origins for gene in bgc.genes)  # f-BGM's call left no origin on the gene it covered
        assert report.total_consolidated_bgcs == 1 and report.metadata["total_raw_predictions"] == 0
        rule = WholeStarshipRuleMetadata.model_validate(report.metadata["whole_starship_bgc"])
        assert rule.applied is True
        assert "f-BGM's 1 call(s)" in bgc.whole_sequence.reason and "metadata.fbgm_evidence_only" in bgc.whole_sequence.reason
        assert "not a detection" in bgc.whole_sequence.reason and "antismash, fbgm" in bgc.whole_sequence.reason

    def test_the_call_is_kept_with_everything_f_bgm_wrote_for_it(self, tmp_path):
        step = Step0(tmp_path)
        write_fbgm_run(step, [lone_call()])
        report = consolidated(step)
        record = FbgmEvidenceOnlyMetadata.model_validate(report.metadata[FBGM_EVIDENCE_KEY])
        assert (record.enabled, record.rule_version, record.method) == (True, FBGM_EVIDENCE_ONLY_RULE_VERSION, FBGM_EVIDENCE_ONLY_METHOD)
        assert FBGM_EVIDENCE_ONLY_METHOD == "funsuite-heuristic:fbgm-step0-evidence-only" and "no putative core enzyme" in record.rule
        (call,) = record.records
        assert (call.tool_name, call.original_id, call.scaffold, call.start, call.end) == ("f-BGM", "BGC_1", step_record_id(), 100, 900)
        assert call.genes == [G1] and call.pep_count == 1
        assert (call.confidence_score_mean, call.confidence_score_max) == (0.0006, 0.0006)
        assert call.putative_core_enzyme == {} and call.pfam_domains == {G1: ["HTH_32", "HTH_33", "DDE_3"]} and call.raw_class == "Other"
        assert call.tool_method == FBGM_METHOD and call.run_dir == "prediction_result/1790000000"
        assert (call.method, call.rule_version) == (FBGM_EVIDENCE_ONLY_METHOD, FBGM_EVIDENCE_ONLY_RULE_VERSION) and "not a detection" in call.reason

    def test_f_bgm_is_still_a_tool_that_ran_and_answered_never_failed(self, tmp_path):
        step = Step0(tmp_path)
        write_fbgm_run(step, [lone_call()])
        report = consolidated(step, asked_tools=["antismash", "fbgm"])
        run = report.metadata["tool_runs"]["f-BGM"]
        assert run["predictions"] == 1 and any("kept as evidence only" in note and "BGC_1" in note for note in run["notes"])
        assert "f-BGM" in report.tools_detected
        assert report.step_status is not None
        fbgm = next(tool for tool in report.step_status.tools if tool.tool == "fbgm")
        assert fbgm.state == "answered"
        assert report.step_status.level != "failed"

    def test_the_outputs_and_the_reloaded_report_keep_the_record(self, tmp_path):
        step = Step0(tmp_path)
        write_fbgm_run(step, [lone_call()])
        consolidated(step)
        import json

        data = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        loaded = ConsolidatedSampleReport.model_validate(data)  # the contract round-trips
        assert len(loaded.metadata[FBGM_EVIDENCE_KEY]["records"]) == 1
        tsv = (step.sample_dir / "consolidated" / "fungi_bgc_consolidated.tsv").read_text(encoding="utf-8").splitlines()
        assert len(tsv) == 2 and "f-BGM" not in tsv[1].split("\t")  # one BGC: the whole-sequence one, with no tool

    def test_every_other_region_goes_on_exactly_as_before_and_ids_have_no_gap(self, tmp_path, monkeypatch):
        """f-BGM's lone call and a region another detector called: the call is aside, the region is ``BGC_001`` (the counter never saw the call)."""
        step = Step0(tmp_path)
        write_fbgm_run(step, [lone_call()])
        with_extra_predictions(monkeypatch, antismash(1400, 2000, [G2]))
        report = consolidated(step)
        (bgc,) = report.bgcs
        assert bgc.consolidated_id == f"BGC_001_{step_record_id()}" and bgc.whole_sequence is None
        assert bgc.metadata["tools"] == ["antiSMASH_8"] and (bgc.max_start, bgc.max_end) == (1400, 2000)
        assert [call.original_id for call in FbgmEvidenceOnlyMetadata.model_validate(report.metadata[FBGM_EVIDENCE_KEY]).records] == ["BGC_1"]
        assert report.metadata["total_raw_predictions"] == 1
        assert report.metadata["whole_starship_bgc"]["applied"] is False


class TestEveryOtherCaseKeepsTheBgc:
    def test_a_core_enzyme_keeps_it(self, tmp_path):
        step = Step0(tmp_path)
        write_fbgm_run(step, [lone_call(core=["PKS"], mean="0.9", max="0.9")])
        report = consolidated(step, asked_tools=["fbgm"])
        (bgc,) = report.bgcs
        assert bgc.whole_sequence is None and bgc.metadata["tools"] == ["f-BGM"] and bgc.tool_predictions
        assert FbgmEvidenceOnlyMetadata.model_validate(report.metadata[FBGM_EVIDENCE_KEY]).records == []
        assert report.metadata["whole_starship_bgc"]["applied"] is False

    def test_a_low_confidence_call_with_a_core_enzyme_is_kept_too(self, tmp_path):
        """No confidence floor (the user's decision): the core enzyme alone keeps a call, whatever its confidence."""
        step = Step0(tmp_path)
        write_fbgm_run(step, [lone_call(core=["NRPS"])])
        report = consolidated(step)
        assert [bgc.metadata["tools"] for bgc in report.bgcs] == [["f-BGM"]] and report.bgcs[0].whole_sequence is None

    def test_another_detector_that_overlaps_it_keeps_both(self, tmp_path, monkeypatch):
        step = Step0(tmp_path)
        write_fbgm_run(step, [lone_call()])
        with_extra_predictions(monkeypatch, antismash(150, 950, [G1]))
        report = consolidated(step)
        (bgc,) = report.bgcs
        assert bgc.whole_sequence is None and bgc.metadata["tools"] == ["antiSMASH_8", "f-BGM"]
        assert FbgmEvidenceOnlyMetadata.model_validate(report.metadata[FBGM_EVIDENCE_KEY]).records == []

    def test_a_genome_input_keeps_the_same_lone_call_and_records_nothing(self, tmp_path):
        step = Step0(tmp_path)
        write_fbgm_run(step, [lone_call()])
        report = consolidated(step, input_from_step=None, asked_tools=["fbgm"])
        (bgc,) = report.bgcs
        assert bgc.whole_sequence is None and bgc.metadata["tools"] == ["f-BGM"] and bgc.tool_predictions
        assert FBGM_EVIDENCE_KEY not in report.metadata and "whole_starship_bgc" not in report.metadata
        assert report.metadata["total_raw_predictions"] == 1
        assert not any("kept as evidence only" in note for note in report.metadata["tool_runs"]["f-BGM"]["notes"])

    def test_no_f_bgm_call_at_all_records_an_empty_rule(self, tmp_path):
        step = Step0(tmp_path)  # no f-BGM directory: the sample SSB000034.1 case (f-BGM called no BGC)
        report = consolidated(step)
        record = FbgmEvidenceOnlyMetadata.model_validate(report.metadata[FBGM_EVIDENCE_KEY])
        assert record.enabled is True and record.records == []
        assert "f-BGM" not in report.metadata["tool_runs"]

    def test_the_switch_off_keeps_the_call_as_a_bgc_and_says_so(self, tmp_path, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["fbgm_step0_evidence_only"], "enabled", False)
        assert fbgm_evidence_only_enabled() is False
        step = Step0(tmp_path)
        write_fbgm_run(step, [lone_call()])
        report = consolidated(step)
        (bgc,) = report.bgcs
        assert bgc.whole_sequence is None and bgc.metadata["tools"] == ["f-BGM"]
        record = FbgmEvidenceOnlyMetadata.model_validate(report.metadata[FBGM_EVIDENCE_KEY])
        assert (record.enabled, record.records) == (False, [])


def fbgm(start: int, end: int, *, core: bool = False, scaffold: str = "s") -> RawBGC:
    genes = ["g1"] if core else []
    return RawBGC(
        tool_name="f-BGM", original_id="BGC_1", scaffold=scaffold, start=start, end=end, raw_class="PKS" if core else "Other", score=0.1,
        core_genes=genes, all_genes=["g1", "g2"], method=FBGM_METHOD,
        metadata={"pep_count": 2, "confidence_score_max": 0.2, "putative_core_enzyme": {"g1": ["PKS"]} if core else {}, "run_dir": "prediction_result/1"},
    )


def other(tool: str, start: int, end: int, scaffold: str = "s") -> RawBGC:
    return RawBGC(tool_name=tool, original_id="r", scaffold=scaffold, start=start, end=end, raw_class="NRPS")


def aside(predictions: list[RawBGC]) -> tuple[list[RawBGC], list[RawBGC]]:
    return set_aside_fbgm_calls(predictions, min_overlap_bp=1, min_overlap_fraction=0.0)


class TestTheRuleReadsTheConsensusGroups:
    def test_a_group_of_f_bgm_calls_with_no_core_enzyme_is_set_aside(self):
        call = fbgm(100, 500)
        assert is_evidence_only_group([call]) is True
        assert aside([call]) == ([], [call])

    def test_one_call_with_a_core_enzyme_keeps_every_f_bgm_call_that_overlaps_it(self):
        weak, strong = fbgm(100, 500), fbgm(400, 800, core=True)
        assert is_evidence_only_group([weak, strong]) is False
        assert aside([weak, strong]) == ([weak, strong], [])

    def test_any_other_detector_in_the_group_keeps_it_whatever_its_name(self):
        for tool in ("antiSMASH_8", "FunBGCeX", "CASSIS", "icsbgc"):
            call, detector = fbgm(100, 500), other(tool, 450, 900)
            assert aside([call, detector]) == ([call, detector], []), tool

    def test_an_annotator_is_no_detector_and_never_keeps_a_call(self):
        call, annotator = fbgm(100, 500), other("CoreFinder", 120, 480)
        kept, set_aside = aside([call, annotator])
        assert set_aside == [call] and kept == [annotator]  # only f-BGM's own call is set aside: nothing else is dropped silently

    def test_a_detector_on_another_scaffold_or_that_does_not_overlap_does_not_support_it(self):
        call = fbgm(100, 500)
        far, elsewhere = other("antiSMASH_8", 5000, 6000), other("antiSMASH_8", 100, 500, scaffold="t")
        kept, set_aside = aside([call, far, elsewhere])
        assert set_aside == [call] and kept == [far, elsewhere]

    def test_the_order_of_what_is_kept_is_the_order_given_and_a_prediction_with_no_span_is_left_alone(self):
        spanless = RawBGC(tool_name="f-BGM", original_id="x", scaffold="s", start=0, end=0, raw_class="Other")
        first, call, last = other("antiSMASH_8", 5000, 6000), fbgm(100, 500), other("FunBGCeX", 9000, 9500)
        assert aside([first, call, spanless, last]) == ([first, spanless, last], [call])

    def test_the_overlap_numbers_are_the_consensus_sweeps(self):
        call, near = fbgm(100, 500), other("antiSMASH_8", 501, 900)  # adjacent, no overlap
        assert aside([call, near]) == ([near], [call])
        assert set_aside_fbgm_calls([call, other("antiSMASH_8", 500, 900)], min_overlap_bp=1, min_overlap_fraction=0.0)[1] == []  # one base overlaps


class TestTheConstants:
    def test_the_switch_is_a_constant_of_the_code_default_on_and_numeric_free(self):
        assert TOOL_DEFAULTS["fbgm_step0_evidence_only"] == {"enabled": True} and "fbgm_step0_evidence_only" in FIXED_SECTIONS
        assert TOOL_DEFAULTS["fbgm"]["pred_score_top_ratio"] == 0.01  # f-BGM itself is unchanged: no threshold is invented

    def test_a_report_written_before_the_rule_loads_unchanged(self):
        report = ConsolidatedSampleReport(sample_id="S", created_at="2026-10-31T00:00:00Z", bgcs=[], metadata={})
        assert FBGM_EVIDENCE_KEY not in report.metadata
        with pytest.raises(ValueError):
            ConsolidatedSampleReport(sample_id="S", created_at="2026-10-31T00:00:00Z", bgcs=[], metadata={FBGM_EVIDENCE_KEY: {"rule_version": "1"}})
