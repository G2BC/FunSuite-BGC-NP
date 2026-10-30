"""A Step 0 Starship that no BGC Mining tool called is analysed as ONE BGC spanning the whole sequence (T589).

The user's rule of 2026-10-30: "For Starships that run step 0, even if no BGC can be predicted for the starship, the downstream analysis must run
normally considering the whole sequence as a BGC." The rule (``consolidation/whole_sequence.py``) applies only to an input that came from Step 0 (T552),
only while ``TOOL_DEFAULTS["whole_starship_bgc"]["enabled"]`` is true and only when the consolidation finds no BGC from any tool. These tests run the real
consolidation on the Step 0 trees the step's own writer makes (a synthetic sequence, no predictor) and on a detector prediction made by the real parser.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


from funsuite_bgc_np import mining
from funsuite_bgc_np.cli import main
from funsuite_bgc_np.consolidation import consolidate_sample
from funsuite_bgc_np.consolidation.models import (
    WHOLE_STARSHIP_BGC_METHOD,
    ConsolidatedSampleReport,
    WholeSequenceBgc,
    WholeStarshipRuleMetadata,
)
from funsuite_bgc_np.consolidation.whole_sequence import (
    STEP_0_INPUT,
    WHOLE_STARSHIP_RULE_VERSION,
    from_step_0,
    whole_sequence_enabled,
)
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction.hand_off import INPUT_FROM_STEP, resolve_hand_off

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bgc_mining_from_gene_prediction import (  # noqa: E402
    Step0,
    _consolidation_options,
    mock_tool,  # noqa: F401  (a fixture)
    step_record_id,
)

STEP_0 = {"input_from_step": "gene_prediction"}
OPTIONS = {"run_mibig_blast": False, "skip_mibig_blast": True, "run_bigscape": False, "skip_bigscape": True}


def consolidated(step: Step0, **kwargs):
    return consolidate_sample(
        sample_dir=step.sample_dir, assembly_path=step.genbank, input_from_step=kwargs.pop("input_from_step", STEP_0), **OPTIONS, **kwargs
    )


def write_antismash_free_run(step: Step0) -> None:
    """A BGC Mining tool directory that predicted nothing (the parser of f-BGM finds its answer and returns no BGC)."""
    from funsuite_bgc_np.consolidation.parsers.fbgm import FBGM_NO_BGC_MESSAGE, FBGM_RESULT_NO_BGC

    run = step.sample_dir / "fbgm" / "prediction_result" / "1790000000"
    (run / "putative_BGC_detail").mkdir(parents=True)
    (step.sample_dir / "fbgm" / "fbgm_manifest.json").write_text(
        json.dumps({"run_dir": "prediction_result/1790000000", "result": FBGM_RESULT_NO_BGC, "upstream_message": FBGM_NO_BGC_MESSAGE, "source_commit": "1d5430b6c419f88af60b3b2c35fc28cf8f9e6c4f"}),
        encoding="utf-8",
    )


class TestTheRuleMakesOneBgcOfTheWholeSequence:
    def test_no_tool_called_a_bgc_on_a_step_0_input(self, tmp_path):
        step = Step0(tmp_path)
        report = consolidated(step, asked_tools=["antismash", "fbgm"])
        assert report.total_consolidated_bgcs == 1 and len(report.bgcs) == 1
        bgc = report.bgcs[0]
        assert bgc.consolidated_id == f"BGC_001_{step_record_id()}"
        assert bgc.method == WHOLE_STARSHIP_BGC_METHOD == "funsuite-heuristic:whole-starship-bgc"
        from Bio import SeqIO

        length = len(next(SeqIO.parse(step.genbank, "genbank")).seq)
        assert (bgc.max_start, bgc.max_end) == (1, length)
        assert {gene.locus_tag for gene in bgc.genes} == {f"{step_record_id()}_g00010", f"{step_record_id()}_g00020"}
        # no detector called it: said truthfully everywhere the report can say it
        assert bgc.tool_predictions == [] and bgc.metadata["tool_count"] == 0 and bgc.metadata["tools"] == []
        assert (bgc.consensus_class, bgc.consensus_tier) == ("Other", "Low")
        assert bgc.core is not None and bgc.core.status == "empty" and "no detector support" in (bgc.core.reason or "")
        assert all(gene.detector_support.detectors == [] and gene.detector_support.in_core is False for gene in bgc.genes)
        assert bgc.anchors == [] and bgc.split_from is None
        record = bgc.whole_sequence
        assert isinstance(record, WholeSequenceBgc)
        assert (record.start, record.end, record.gene_count, record.detector_predictions) == (1, bgc.max_end, 2, 0)
        assert record.detectors_asked == ["antismash", "fbgm"] and record.input_from_step == "gene_prediction"
        assert record.rule_version == WHOLE_STARSHIP_RULE_VERSION and record.method == WHOLE_STARSHIP_BGC_METHOD
        assert "not a detection" in record.reason and "Gene Prediction" in record.reason and "antismash, fbgm" in record.reason

    def test_the_report_records_the_rule_and_that_it_applied(self, tmp_path):
        step = Step0(tmp_path)
        report = consolidated(step)
        rule = WholeStarshipRuleMetadata.model_validate(report.metadata["whole_starship_bgc"])
        assert (rule.enabled, rule.applied, rule.rule_version, rule.method) == (True, True, WHOLE_STARSHIP_RULE_VERSION, WHOLE_STARSHIP_BGC_METHOD)
        assert report.tier_summary == {"High": 0, "Medium": 0, "Low": 1} and report.class_summary == {"Other": 1}
        assert report.metadata["total_raw_predictions"] == 0

    def test_it_is_never_a_tool_prediction_or_a_detector(self, tmp_path):
        step = Step0(tmp_path)
        report = consolidated(step)
        assert report.tools_detected == []
        assert all(not gene.origins for gene in report.bgcs[0].genes)
        assert report.metadata["gene_support"]["detector_types"] == {}

    def test_the_search_and_clustering_say_they_did_not_see_it(self, tmp_path):
        step = Step0(tmp_path)
        report = consolidate_sample(
            sample_dir=step.sample_dir, assembly_path=step.genbank, input_from_step=STEP_0,
            run_mibig_blast=True, skip_mibig_blast=False, run_bigscape=True, skip_bigscape=False,
        )
        assert report.total_consolidated_bgcs == 1
        for key in ("mibig_blast", "bigscape"):
            record = report.metadata[key]
            assert record["status"] == "skipped"
            assert "no candidate BGCs" in record["reason"] and "not a prediction" in record["reason"]

    def test_the_outputs_carry_it_as_a_bgc(self, tmp_path):
        step = Step0(tmp_path)
        consolidated(step)
        out = step.sample_dir / "consolidated"
        data = json.loads((out / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        loaded = ConsolidatedSampleReport.model_validate(data)  # the contract round-trips
        assert loaded.bgcs[0].whole_sequence is not None and loaded.metadata["whole_starship_bgc"]["applied"] is True
        tsv = (out / "fungi_bgc_consolidated.tsv").read_text(encoding="utf-8").splitlines()
        assert len(tsv) == 2 and f"BGC_001_{step_record_id()}" in tsv[1]
        assert f"BGC_001_{step_record_id()}" in (out / "fungi_bgc_consolidated.gff3").read_text(encoding="utf-8")
        assert f"{step_record_id()}_g00010" in (out / "fungi_bgc_consolidated.gbk").read_text(encoding="utf-8")


def write_fbgm_call(step: Step0) -> None:
    """An f-BGM run whose CSV calls one BGC over the first gene (the real parser reads it: the report then has a BGC a detector called)."""
    import csv

    from funsuite_bgc_np.consolidation.parsers.fbgm import FBGM_CSV_COLUMNS

    run = step.sample_dir / "fbgm" / "prediction_result" / "1790000000"
    (run / "putative_BGC_detail").mkdir(parents=True)
    tag = f"{step_record_id()}_g00010"
    with (run / "putative_BGC.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(FBGM_CSV_COLUMNS)
        writer.writerow(["BGC_1", step_record_id(), "100", "900", "1", f"['{tag}']", f"{{'{tag}': ['PKS']}}", "{}", "0.9", "0.9"])


class TestTheRuleKeepsEveryOtherCaseAsItWas:
    def test_a_report_with_a_bgc_a_detector_called_has_no_whole_sequence_bgc_and_says_why(self, tmp_path):
        step = Step0(tmp_path)
        write_fbgm_call(step)
        report = consolidated(step, asked_tools=["fbgm"])
        assert report.total_consolidated_bgcs == 1 and report.bgcs[0].whole_sequence is None
        assert report.bgcs[0].method != WHOLE_STARSHIP_BGC_METHOD and report.bgcs[0].tool_predictions
        rule = WholeStarshipRuleMetadata.model_validate(report.metadata["whole_starship_bgc"])
        assert (rule.enabled, rule.applied) == (True, False) and "1 BGC(s) were called by BGC Mining tools" in rule.reason

    def test_an_input_that_did_not_come_from_step_0_stays_a_zero_bgc_report(self, tmp_path):
        step = Step0(tmp_path)
        report = consolidated(step, input_from_step=None)
        assert report.total_consolidated_bgcs == 0 and report.bgcs == []
        assert "whole_starship_bgc" not in report.metadata  # the rule never touches it, and says nothing of it

    def test_a_report_of_another_step_is_not_step_0(self):
        assert from_step_0(None) is False and from_step_0({}) is False and from_step_0({"input_from_step": "other"}) is False
        assert from_step_0(STEP_0) is True and STEP_0_INPUT == INPUT_FROM_STEP

    def test_the_switch_off_keeps_a_zero_bgc_report_and_says_why(self, tmp_path, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["whole_starship_bgc"], "enabled", False)
        assert whole_sequence_enabled() is False
        report = consolidated(Step0(tmp_path))
        assert report.bgcs == [] and report.total_consolidated_bgcs == 0
        rule = WholeStarshipRuleMetadata.model_validate(report.metadata["whole_starship_bgc"])
        assert (rule.enabled, rule.applied) == (False, False) and "switched off" in rule.reason

    def test_the_switch_is_a_constant_of_the_code_default_on(self):
        assert TOOL_DEFAULTS["whole_starship_bgc"] == {"enabled": True} and "whole_starship_bgc" in FIXED_SECTIONS

    def test_a_bgc_a_detector_called_is_the_only_bgc(self, tmp_path):
        from Bio import SeqIO

        from funsuite_bgc_np.consolidation.parsers.base import RawBGC

        step = Step0(tmp_path)
        assembly = {record.id: record for record in SeqIO.parse(step.genbank, "genbank")}
        called = RawBGC(
            tool_name="antiSMASH_8", original_id="region001", scaffold=step_record_id(), start=100, end=900, raw_class="T1PKS",
            core_genes=[f"{step_record_id()}_g00010"], all_genes=[f"{step_record_id()}_g00010"],
        )
        from funsuite_bgc_np.consolidation.merger import ConsensusMerger

        bgcs = ConsensusMerger().merge([called], assembly_record=assembly)
        assert len(bgcs) == 1 and bgcs[0].whole_sequence is None and bgcs[0].method != WHOLE_STARSHIP_BGC_METHOD
        assert bgcs[0].tool_predictions and bgcs[0].core is not None

    def test_a_step_0_that_kept_no_gene_makes_no_whole_sequence_bgc(self, tmp_path):
        report = consolidated(Step0(tmp_path, kept=False))
        assert report.bgcs == [] and report.total_consolidated_bgcs == 0
        rule = WholeStarshipRuleMetadata.model_validate(report.metadata["whole_starship_bgc"])
        assert (rule.enabled, rule.applied) == (True, False) and "kept no gene" in rule.reason

    def test_more_than_one_record_makes_no_whole_sequence_bgc(self, tmp_path):
        from Bio.Seq import Seq
        from Bio.SeqRecord import SeqRecord

        from funsuite_bgc_np.consolidation.merger import ConsensusMerger

        records = [SeqRecord(Seq("ACGT" * 10), id="a.1"), SeqRecord(Seq("ACGT" * 10), id="b.1")]
        bgcs, why = ConsensusMerger().whole_sequence_bgcs({r.id: r for r in records})
        assert bgcs == [] and "2 sequence record" in (why or "")
        bgcs, why = ConsensusMerger().whole_sequence_bgcs(None)
        assert bgcs == [] and "0 sequence record" in (why or "")


class TestTheStepsAfterBgcMiningRead_It:
    def test_funsuite_bgc_mining_from_gene_prediction_ends_with_one_bgc(self, tmp_path, mock_tool):  # noqa: F811
        step = Step0(tmp_path)
        mining.discover_bgcs([step.input_dir], output_dir=step.results, tools=["mockhand"], from_gene_prediction=True, **_consolidation_options())
        report = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert report["total_consolidated_bgcs"] == 1
        assert report["bgcs"][0]["whole_sequence"]["detectors_asked"] == ["mockhand"]
        assert report["metadata"]["input_from_step"] == "gene_prediction"

    def test_funsuite_consolidate_from_gene_prediction_does_the_same(self, tmp_path):
        step = Step0(tmp_path)
        step.sample_dir.joinpath("antismash").mkdir()
        code = main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        report = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert report["total_consolidated_bgcs"] == 1 and report["bgcs"][0]["method"] == WHOLE_STARSHIP_BGC_METHOD

    def test_the_f_bgm_empty_answer_and_the_rule_together(self, tmp_path):
        """The user's case: f-BGM ran and identified no BGC, antiSMASH found no region: the report has f-BGM as ran_empty and one whole-sequence BGC."""
        step = Step0(tmp_path)
        write_antismash_free_run(step)
        report = consolidated(step, asked_tools=["antismash", "fbgm"])
        run = report.metadata["tool_runs"]["f-BGM"]
        assert run["predictions"] == 0 and any("No BGC identified" in note for note in run["notes"])
        assert "f-BGM" in report.tools_detected and report.total_consolidated_bgcs == 1
        # BGC Mining's own status is not "failed": f-BGM answered
        assert report.step_status is not None
        fbgm = next(tool for tool in report.step_status.tools if tool.tool == "fbgm")
        assert fbgm.state == "answered"

    def test_the_hand_off_metadata_is_what_the_rule_reads(self, tmp_path):
        step = Step0(tmp_path)
        assert from_step_0(resolve_hand_off(step.sample_dir).metadata()) is True
