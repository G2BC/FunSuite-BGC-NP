"""A Gene Prediction Starship that no BGC Mining tool called is analysed as ONE BGC spanning the whole sequence (T589).

The user's rule of 2026-10-30: "For Starships that run step 0, even if no BGC can be predicted for the starship, the downstream analysis must run
normally considering the whole sequence as a BGC." The rule (``consolidation/whole_sequence.py``) applies only to an input that came from Gene Prediction (T552),
only while ``TOOL_DEFAULTS["whole_starship_bgc"]["enabled"]`` is true and only when the consolidation finds no BGC from any tool. These tests run the real
consolidation on the Gene Prediction trees the step's own writer makes (a synthetic sequence, no predictor) and on a detector prediction made by the real parser.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np import mining
from funsuite_bgc_np.cli import main
from funsuite_bgc_np.consolidation import consolidate_sample
from funsuite_bgc_np.consolidation.corefinder_evidence import (
    COREFINDER_EVIDENCE_KEY,
    EVIDENCE_ONLY_RULE_VERSION,
    bgc_annotator_names,
    corefinder_evidence_of,
    corefinder_evidence_record,
    evidence_only_bgc_ids,
    evidence_only_reason,
)
from funsuite_bgc_np.consolidation.etl import BIGSCAPE_STEP_0_REASON
from funsuite_bgc_np.consolidation.models import (
    COREFINDER_EVIDENCE_ONLY_METHOD,
    COREFINDER_WHOLE_SEQUENCE_SCOPE,
    WHOLE_STARSHIP_BGC_METHOD,
    ConsolidatedSampleReport,
    CorefinderEvidenceOnly,
    CorefinderMetadata,
    WholeSequenceBgc,
    WholeStarshipRuleMetadata,
)
from funsuite_bgc_np.consolidation.whole_sequence import (
    STEP_0_INPUT,
    WHOLE_STARSHIP_RULE_VERSION,
    from_step_0,
    whole_sequence_enabled,
    whole_sequence_record,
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

# With Gene Prediction CoreFinder always runs (T614): the BGC-Finder process is stood in for in every test of this module
pytestmark = pytest.mark.usefixtures("corefinder_stand_in")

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
        assert (bgc.consensus_class, bgc.consensus_tier) == ("Other", "no_detector")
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
        assert report.tier_summary == {"multi_evidence": 0, "single_evidence": 0, "anchor_only": 0, "no_detector": 1} and report.class_summary == {"Other": 1}
        assert report.metadata["total_raw_predictions"] == 0

    def test_it_is_never_a_tool_prediction_or_a_detector(self, tmp_path):
        step = Step0(tmp_path)
        report = consolidated(step)
        # CoreFinder annotates and always runs with Gene Prediction (T614): it is listed once its labels reached a gene, and it is no detector
        assert report.tools_detected == ["CoreFinder"] and report.bgcs[0].tool_predictions == []
        assert all(not gene.origins for gene in report.bgcs[0].genes)
        assert report.metadata["gene_support"]["detector_types"] == {}

    def test_the_search_says_it_did_not_see_it_and_bigscape_is_never_run_with_step_0(self, tmp_path):
        step = Step0(tmp_path)
        report = consolidate_sample(
            sample_dir=step.sample_dir, assembly_path=step.genbank, input_from_step=STEP_0,
            run_mibig_blast=True, skip_mibig_blast=False, run_bigscape=True, skip_bigscape=False,
        )
        assert report.total_consolidated_bgcs == 1
        record = report.metadata["mibig_blast"]
        assert record["status"] == "skipped" and "no candidate BGCs" in record["reason"] and "not a prediction" in record["reason"]
        # BiG-SCAPE is never run on a Gene Prediction input (T616, decided 2026-10-31): its record names that rule, not the missing candidates
        assert report.metadata["bigscape"] == {"status": "skipped", "reason": BIGSCAPE_STEP_0_REASON}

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


def write_fbgm_call(step: Step0, labels: tuple[str, ...] = ("PKS",)) -> None:
    """An f-BGM run whose CSV calls one BGC over the first gene (the real parser reads it: the report then has a BGC a detector called). ``labels`` are the
    core-enzyme labels f-BGM gives the gene, which are the BGC's class: none (``()``) makes it ``Other``, the class a detector says when it names none."""
    import csv

    from funsuite_bgc_np.consolidation.parsers.fbgm import FBGM_CSV_COLUMNS

    run = step.sample_dir / "fbgm" / "prediction_result" / "1790000000"
    (run / "putative_BGC_detail").mkdir(parents=True)
    tag = f"{step_record_id()}_g00010"
    with (run / "putative_BGC.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(FBGM_CSV_COLUMNS)
        core = f"{{'{tag}': {list(labels)!r}}}" if labels else "{}"
        writer.writerow(["BGC_1", step_record_id(), "100", "900", "1", f"['{tag}']", core, "{}", "0.9", "0.9"])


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

    def test_funsuite_consolidate_from_gene_prediction_does_the_same(self, tmp_path, monkeypatch):
        # CoreFinder always runs with Gene Prediction (T614), so the command's pre-flight asks for it: the stand-in of its process answers that too
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *args, **kwargs: None)
        monkeypatch.setattr("funsuite_bgc_np.cli.prepare_corefinder", lambda *args, **kwargs: None)
        step = Step0(tmp_path)
        step.sample_dir.joinpath("antismash").mkdir()
        code = main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        report = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert report["total_consolidated_bgcs"] == 1 and report["bgcs"][0]["method"] == WHOLE_STARSHIP_BGC_METHOD

    def test_funsuite_consolidate_asked_tools_writes_the_tokens_the_cli_and_the_web_job_write(self, tmp_path, monkeypatch):
        """T627: as the Snakemake rule runs it (``--asked-tools``), the report says ``antismash``, not the parser's display name."""
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *args, **kwargs: None)
        monkeypatch.setattr("funsuite_bgc_np.cli.prepare_corefinder", lambda *args, **kwargs: None)
        step = Step0(tmp_path)
        args = ["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")]
        assert main([*args, "--asked-tools", "antismash,fbgm"]) in (0, None)
        report = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert report["bgcs"][0]["whole_sequence"]["detectors_asked"] == ["antismash", "fbgm"]
        with pytest.raises(SystemExit):  # a name that is no BGC Mining tool is a usage error, never recorded
            main([*args, "--asked-tools", "antiSMASH_8"])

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


# --------------------------------------------------------------------------------------------------------------------
# CoreFinder's answer for a BGC no detector called is evidence only (T611)


def _mock_corefinder(monkeypatch, tmp_path: Path, product: str, *, commands: list | None = None) -> None:
    """Stand in for the BGC-Finder process only (``corefinder.run_process``, as ``test_consolidation`` does): the real consolidation
    exports the cluster GenBank, ``annotate_with_corefinder`` runs its checks, reads the ``<input>_annotations.pkl`` this leaves and writes
    the summary (with its run record, so a second consolidation can reuse it), and the consolidation integrates that summary."""
    import pickle

    from Bio import SeqIO
    from test_consolidation import _fake_corefinder_assets

    _fake_corefinder_assets(tmp_path / "cf_assets", monkeypatch)

    def run(command, **_kwargs):
        if commands is not None:
            commands.append(list(command))
        source = Path(command[command.index("-i") + 1])
        destination = Path(command[command.index("-o") + 1])
        names = [f.qualifiers["locus_tag"][0] for rec in SeqIO.parse(str(source), "genbank") for f in rec.features if f.type == "CDS"]
        labels = ["biosynthetic"] + ["biosynthetic-additional"] * min(1, len(names) - 1) + ["other"] * max(0, len(names) - 2)
        with (destination / f"{source.name}_annotations.pkl").open("wb") as handle:
            pickle.dump({"product": product, "gene_function": labels, "gene_name": names}, handle)

    monkeypatch.setattr("funsuite_bgc_np.corefinder.run_process", run)


class TestCoreFinderIsEvidenceOnlyForABgcNoDetectorCalled:
    """The user's report on ``SSB000082.1``: the whole-sequence BGC was exported as class ``Alkaloid`` with one tool prediction (CoreFinder's)."""

    def test_the_whole_sequence_bgc_keeps_no_prediction_class_other_and_no_detector_tier(self, tmp_path, monkeypatch):
        _mock_corefinder(monkeypatch, tmp_path, "Alkaloid")
        step = Step0(tmp_path)
        report = consolidated(step, run_corefinder=True)
        (bgc,) = report.bgcs
        assert bgc.whole_sequence is not None
        assert bgc.tool_predictions == []  # CoreFinder annotates: it adds no prediction to a BGC no detector called
        assert (bgc.consensus_class, bgc.consensus_tier) == ("Other", "no_detector")
        assert bgc.metadata["tool_count"] == 0 and bgc.metadata["tools"] == []
        assert "class_basis" not in bgc.metadata
        assert report.class_summary == {"Other": 1} and report.tier_summary == {"multi_evidence": 0, "single_evidence": 0, "anchor_only": 0, "no_detector": 1}

    def test_the_steps_after_bgc_mining_read_no_class_and_no_vote_from_it(self, tmp_path, monkeypatch):
        """What read the leaked class: Chemical Classification's rule-based class (``Alkaloid`` gave the class "Alkaloid") and Chemical Structure's
        CoreFinder votes (gate G6)."""
        from funsuite_bgc_np.chemical_classification import rule_based_class
        from funsuite_bgc_np.structure_routing import corefinder_votes

        _mock_corefinder(monkeypatch, tmp_path, "Alkaloid")
        (bgc,) = consolidated(Step0(tmp_path), run_corefinder=True).bgcs
        assert rule_based_class(bgc.consensus_class) is None
        assert corefinder_votes(bgc.tool_predictions) == []

    def test_its_answer_is_kept_as_evidence_with_the_bgc_id(self, tmp_path, monkeypatch):
        _mock_corefinder(monkeypatch, tmp_path, "Alkaloid")
        step = Step0(tmp_path)
        report = consolidated(step, run_corefinder=True)
        (bgc,) = report.bgcs
        record = CorefinderEvidenceOnly.model_validate(bgc.metadata[COREFINDER_EVIDENCE_KEY])
        assert (record.tool_name, record.role, record.bgc_id) == ("CoreFinder", "evidence_only", bgc.consolidated_id)
        assert (record.raw_class, record.mapped_class) == ("Alkaloid", "Alkaloid")
        assert (record.start, record.end) == (1, bgc.max_end)
        assert record.core_genes == [f"{step_record_id()}_g00010"] and record.tailoring_genes == [f"{step_record_id()}_g00020"]
        assert (record.method or "").startswith("upstream:bgc-finder@") and record.rule == COREFINDER_EVIDENCE_ONLY_METHOD
        assert record.rule_version == EVIDENCE_ONLY_RULE_VERSION and "evidence only" in record.reason and "whole-sequence" in record.reason
        assert corefinder_evidence_of(bgc) == record
        # the report says how many BGCs it concerns, apart from the BGCs CoreFinder enriched
        meta = CorefinderMetadata.model_validate(report.metadata["corefinder"])
        assert (meta.status, meta.bgcs_enriched, meta.bgcs_evidence_only) == ("completed", 1, 1)
        assert "CoreFinder" in report.tools_detected  # its labels did reach a BGC

    def test_its_labels_of_the_genes_still_reach_the_genes(self, tmp_path, monkeypatch):
        _mock_corefinder(monkeypatch, tmp_path, "Alkaloid")
        step = Step0(tmp_path)
        (bgc,) = consolidated(step, run_corefinder=True).bgcs
        genes = {gene.locus_tag: gene for gene in bgc.genes}
        core, tailoring = genes[f"{step_record_id()}_g00010"], genes[f"{step_record_id()}_g00020"]
        assert core.annotations["corefinder_function"] == "biosynthetic" and core.is_core is True and core.function == "biosynthetic"
        assert tailoring.annotations["corefinder_function"] == "biosynthetic-additional" and tailoring.is_tailoring is True
        # ... and that is all: they are no detector support and no core of the BGC
        assert all(gene.detector_support.detectors == [] and gene.detector_support.in_core is False for gene in bgc.genes)
        assert bgc.core is not None and bgc.core.status == "empty"

    def test_no_export_calls_it_a_prediction_or_gives_it_a_class(self, tmp_path, monkeypatch):
        _mock_corefinder(monkeypatch, tmp_path, "Alkaloid")
        step = Step0(tmp_path)
        consolidated(step, run_corefinder=True)
        out = step.sample_dir / "consolidated"
        data = json.loads((out / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert data["bgcs"][0]["consensus_class"] == "Other" and data["bgcs"][0]["tool_predictions"] == []
        assert ConsolidatedSampleReport.model_validate(data).bgcs[0].metadata[COREFINDER_EVIDENCE_KEY]["raw_class"] == "Alkaloid"
        header, row = (line.split("\t") for line in (out / "fungi_bgc_consolidated.tsv").read_text(encoding="utf-8").splitlines())
        cells = dict(zip(header, row, strict=True))
        assert cells["consensus_class"] == "Other" and cells["consensus_tier"] == "no_detector" and cells["tool_count"] == "0" and cells["tools"] == ""
        gff3 = (out / "fungi_bgc_consolidated.gff3").read_text(encoding="utf-8")
        (cluster,) = [line for line in gff3.splitlines() if "\tbiosynthetic_gene_cluster\t" in line]
        assert "consensus_class=Other" in cluster and "tools=" not in cluster and "annotators=CoreFinder" in cluster  # an annotator, not a detector
        assert "Alkaloid" not in gff3
        genbank = (out / "fungi_bgc_consolidated.gbk").read_text(encoding="utf-8")
        assert "cand_cluster" not in genbank and "Alkaloid" not in genbank and "/annotators=\"CoreFinder\"" in genbank
        assert "/product=\"Other\"" in genbank

    def test_a_reused_run_gives_the_same_record(self, tmp_path, monkeypatch):
        runs: list = []
        _mock_corefinder(monkeypatch, tmp_path, "Alkaloid", commands=runs)
        step = Step0(tmp_path)
        first = consolidated(step, run_corefinder=True)
        second = consolidated(step, run_corefinder=True)
        assert len(runs) == 1 and second.metadata["corefinder"]["reused"] is True
        assert second.metadata["corefinder"]["bgcs_evidence_only"] == 1
        assert second.bgcs[0].metadata[COREFINDER_EVIDENCE_KEY] == first.bgcs[0].metadata[COREFINDER_EVIDENCE_KEY]
        assert second.bgcs[0].tool_predictions == [] and second.bgcs[0].consensus_class == "Other"

    def test_a_class_of_other_is_kept_as_it_answered(self, tmp_path, monkeypatch):
        _mock_corefinder(monkeypatch, tmp_path, "Other")
        (bgc,) = consolidated(Step0(tmp_path), run_corefinder=True).bgcs
        record = corefinder_evidence_of(bgc)
        assert record is not None and (record.raw_class, record.mapped_class) == ("Other", "Other") and bgc.tool_predictions == []

    def test_a_bgc_a_detector_called_keeps_what_it_always_had_on_a_genome_input(self, tmp_path, monkeypatch):
        """On an input that did not come from Gene Prediction CoreFinder runs over each BGC as always: for a BGC f-BGM called its class stays one more tool prediction (an
        annotator's, never counted) and no evidence-only record is made (T611, unchanged by T614)."""
        _mock_corefinder(monkeypatch, tmp_path, "Terpene")
        step = Step0(tmp_path)
        write_fbgm_call(step)
        report = consolidated(step, input_from_step=None, asked_tools=["fbgm"], run_corefinder=True)
        (bgc,) = report.bgcs
        assert bgc.whole_sequence is None and COREFINDER_EVIDENCE_KEY not in bgc.metadata
        assert sorted(p.tool_name for p in bgc.tool_predictions) == ["CoreFinder", "f-BGM"]
        assert next(p for p in bgc.tool_predictions if p.tool_name == "CoreFinder").raw_class == "Terpene"
        assert bgc.metadata["tool_count"] == 1 and bgc.metadata["tools"] == ["f-BGM"]
        assert "bgcs_evidence_only" not in report.metadata["corefinder"] and "scope" not in report.metadata["corefinder"]
        assert report.genes_outside_bgcs is None
        assert evidence_only_reason(bgc) is None and bgc_annotator_names(bgc) == ["CoreFinder"]

    def test_a_bgc_a_detector_called_takes_corefinders_whole_sequence_answer_when_the_input_came_from_step_0(self, tmp_path, monkeypatch):
        """With Gene Prediction CoreFinder's input is the whole sequence, and a BGC a detector called takes its answer as a tool prediction, as a genome input's BGC takes its
        cluster's (T614, the user's decision of 2026-10-31): the entry says it is the sequence's, not the BGC's."""
        _mock_corefinder(monkeypatch, tmp_path, "Terpene")
        step = Step0(tmp_path)
        write_fbgm_call(step)
        report = consolidated(step, asked_tools=["fbgm"])
        (bgc,) = report.bgcs
        assert bgc.whole_sequence is None and COREFINDER_EVIDENCE_KEY not in bgc.metadata
        assert [p.tool_name for p in bgc.tool_predictions] == ["f-BGM", "CoreFinder"] and bgc.consensus_class != "Terpene"  # f-BGM named PKS: kept
        prediction = bgc.tool_predictions[1]
        assert (prediction.original_id, prediction.raw_class, prediction.start) == (step_record_id(), "Terpene", 1) and prediction.end > bgc.max_end
        assert prediction.metadata["scope"] == COREFINDER_WHOLE_SEQUENCE_SCOPE and prediction.metadata["sequence_id"] == step_record_id()
        assert prediction.metadata["sequence_length"] == prediction.end and prediction.metadata["class_replaced"] is False
        meta = CorefinderMetadata.model_validate(report.metadata["corefinder"])
        assert meta.scope == "sequence" and meta.sequences is not None and meta.sequences[0].mapped_class == "Terpene"
        assert bgc.metadata["tool_count"] == 1 and bgc.metadata["tools"] == ["f-BGM"] and "CoreFinder" in report.tools_detected  # an annotator is never counted as a detector

    def test_a_bgc_whose_detectors_said_other_takes_the_class_as_a_genome_input_s_bgc_does(self, tmp_path, monkeypatch):
        # a lone f-BGM call that names no core enzyme is evidence only on a Gene Prediction input (T641): the rule is off here, this is about CoreFinder's class for a BGC detectors said Other
        monkeypatch.setitem(TOOL_DEFAULTS["fbgm_step0_evidence_only"], "enabled", False)
        _mock_corefinder(monkeypatch, tmp_path, "Terpene")
        step = Step0(tmp_path)
        write_fbgm_call(step, labels=())
        (bgc,) = consolidated(step, asked_tools=["fbgm"]).bgcs
        assert bgc.consensus_class == "Terpene" and bgc.tool_predictions[1].metadata["class_replaced"] is True
        # the same BGC on a genome input (one cluster, one answer) takes the same class by the same rule
        genome_step = Step0(tmp_path / "genome")
        write_fbgm_call(genome_step, labels=())
        _mock_corefinder(monkeypatch, tmp_path / "genome", "Terpene")
        (on_genome,) = consolidated(genome_step, input_from_step=None, asked_tools=["fbgm"], run_corefinder=True).bgcs
        assert on_genome.consensus_class == bgc.consensus_class and "scope" not in on_genome.tool_predictions[1].metadata

    def test_a_class_of_other_names_no_class_but_is_still_the_bgcs_prediction(self, tmp_path, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["fbgm_step0_evidence_only"], "enabled", False)  # as above (T641)
        _mock_corefinder(monkeypatch, tmp_path, "Other")
        step = Step0(tmp_path)
        write_fbgm_call(step, labels=())
        (bgc,) = consolidated(step, asked_tools=["fbgm"]).bgcs
        assert bgc.consensus_class == "Other" and bgc.tool_predictions[1].raw_class == "Other" and bgc.tool_predictions[1].metadata["class_replaced"] is False


class TestTheRuleIsAboutTheBgc:
    """Whatever put a BGC in the report, one no detector called keeps CoreFinder's answer as evidence only (card T614 builds on it)."""

    @staticmethod
    def bgc(**kwargs):
        from funsuite_bgc_np.consolidation.models import ConsolidatedBGC, MobilomeContext

        return ConsolidatedBGC(
            consolidated_id="BGC_001_x", scaffold="x", consensus_class="Other", consensus_tier="Low", max_start=1, max_end=500, mobilome=MobilomeContext(), **kwargs
        )

    @staticmethod
    def evidence(tool: str):
        from funsuite_bgc_np.consolidation.models import ToolEvidence

        return ToolEvidence(tool_name=tool, original_id="r", raw_class="NRPS", start=1, end=500)

    def test_the_whole_sequence_bgc_and_a_bgc_with_no_detector_prediction_are_evidence_only(self):
        assert "whole-sequence" in (evidence_only_reason(self.bgc(whole_sequence=whole_sequence_record(detectors_asked=[], start=1, end=500, gene_count=3))) or "")
        assert "No BGC Mining detector predicted" in (evidence_only_reason(self.bgc()) or "")
        # annotators are not detectors (T447): a BGC with only CoreFinder, BiG-SCAPE or the MIBiG search on it was called by none
        assert evidence_only_reason(self.bgc(tool_predictions=[self.evidence("CoreFinder"), self.evidence("BiG-SCAPE")])) is not None

    def test_a_bgc_with_one_detector_prediction_is_not(self):
        for tool in ("antiSMASH_8", "FunBGCeX", "f-BGM", "CASSIS", "icsbgc"):
            assert evidence_only_reason(self.bgc(tool_predictions=[self.evidence(tool)])) is None, tool

    def test_the_annotators_of_the_exports_name_an_evidence_only_corefinder_once(self):
        bgc = self.bgc()
        assert bgc_annotator_names(bgc) == []
        bgc.metadata[COREFINDER_EVIDENCE_KEY] = corefinder_evidence_record(
            bgc, reason="r", raw_class="NRP", mapped_class="NRPS", core_genes=[], tailoring_genes=[], method=None
        ).model_dump(mode="json")
        assert bgc_annotator_names(bgc) == ["CoreFinder"]
        bgc.tool_predictions.append(self.evidence("BiG-SCAPE"))
        assert bgc_annotator_names(bgc) == ["BiG-SCAPE", "CoreFinder"]

    def test_a_report_written_before_the_record_loads_unchanged(self):
        bgc = self.bgc()
        assert corefinder_evidence_of(bgc) is None and evidence_only_bgc_ids([bgc]) == []

    def test_integrating_a_summary_into_a_loaded_report_drops_a_stale_corefinder_prediction(self):
        """An older report holds CoreFinder as the only prediction of the whole-sequence BGC (the bug): integrating again removes it."""
        from funsuite_bgc_np.consolidation.etl import ConsolidationEngine

        bgc = self.bgc(whole_sequence=whole_sequence_record(detectors_asked=[], start=1, end=500, gene_count=0))
        bgc.consensus_class = "Alkaloid"  # what the older consolidation wrote
        bgc.tool_predictions.append(self.evidence("CoreFinder"))
        report = ConsolidatedSampleReport(sample_id="S", created_at="2026-10-31T00:00:00Z", bgcs=[bgc])
        ConsolidationEngine().integrate_corefinder_results(report, {"regions": {"BGC_001_x": {"product": "Alkaloid", "core_genes": [], "tailoring_genes": []}}})
        assert bgc.tool_predictions == [] and corefinder_evidence_of(bgc) is not None
