"""A BGC exists only when a BGC Mining detector called it (T823, the user's rule of 2026-11-21).

"BGC only can be found by a BGC prediction tool; starships without BGCs are just sequences with genes to be annotated." Until T823 a Gene Prediction Starship that no tool called was
analysed as ONE BGC spanning the whole sequence (T589, ``consolidation/whole_sequence.py``): a unit of analysis that was not a detection, and that BGC Annotate's rules (P4 and P13's edge, P20,
P1's cluster membership) had to learn to ignore. That rule is gone: such a Starship has zero BGCs and every gene is outside every BGC (``genes_outside_bgcs``), annotated like any other gene. CoreFinder
runs only over the cluster GenBank of a BGC a detector called, switched on and off as for a genome, never forced on and never over a whole sequence. These tests run the real consolidation on the
Gene Prediction trees the step's own writer makes (a synthetic sequence, no predictor) and on a detector prediction made by the real parser.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np import mining
from funsuite_bgc_np.captain_words import STEP_0_INPUT, reads_step_zero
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
from funsuite_bgc_np.consolidation.models import ConsolidatedBGC, ConsolidatedSampleReport, CorefinderMetadata, OutsideBgcGene
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction.hand_off import INPUT_FROM_STEP, resolve_hand_off

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bgc_mining_from_gene_prediction import (  # noqa: E402
    Step0,
    _consolidation_options,
    mock_tool,  # noqa: F401  (a fixture)
    step_record_id,
)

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


class TestAStarshipNoDetectorCalledHasNoBgc:
    def test_no_tool_called_a_bgc_on_a_step_0_input(self, tmp_path):
        step = Step0(tmp_path)
        report = consolidated(step, asked_tools=["antismash", "fbgm"])
        assert report.total_consolidated_bgcs == 0 and report.bgcs == []
        assert report.tier_summary == {"multi_evidence": 0, "single_evidence": 0, "anchor_only": 0} and report.class_summary == {}
        assert report.metadata["total_raw_predictions"] == 0
        # a rule that made a BGC of the sequence is gone, and says nothing of itself
        assert "whole_starship_bgc" not in report.metadata

    def test_every_gene_is_outside_every_bgc_and_recorded_for_bgc_annotate(self, tmp_path):
        step = Step0(tmp_path)
        report = consolidated(step)
        assert [gene.locus_tag for gene in report.genes_outside_bgcs or []] == [f"{step_record_id()}_g00010", f"{step_record_id()}_g00020"]
        assert all(isinstance(gene, OutsideBgcGene) and gene.scaffold == step_record_id() for gene in report.genes_outside_bgcs or [])
        assert all(gene.detector_support is not None and gene.detector_support.detectors == [] and gene.origins == [] for gene in report.genes_outside_bgcs or [])
        assert report.metadata["gene_support"]["detector_types"] == {}

    def test_corefinder_is_not_run_on_a_sequence_with_no_bgc(self, tmp_path, corefinder_stand_in):
        step = Step0(tmp_path)
        report = consolidated(step, run_corefinder=True)
        assert corefinder_stand_in.commands == [] and "corefinder" not in report.metadata
        assert report.tools_detected == [] and not (step.sample_dir / "consolidated" / "sequences").exists()
        assert all("corefinder_function" not in gene.annotations for gene in report.genes_outside_bgcs or [])

    def test_corefinder_is_not_forced_on_either(self, tmp_path, corefinder_stand_in):
        """T614 made CoreFinder run over each whole sequence whatever the flags said: gone. A Starship with a BGC is switched on and off as a genome is."""
        step = Step0(tmp_path)
        write_fbgm_call(step)
        report = consolidated(step, asked_tools=["fbgm"])
        assert corefinder_stand_in.commands == [] and "corefinder" not in report.metadata
        assert report.bgcs and all(p.tool_name != "CoreFinder" for bgc in report.bgcs for p in bgc.tool_predictions)

    def test_the_search_and_bigscape_are_not_run_for_a_sequence_with_no_bgc(self, tmp_path):
        step = Step0(tmp_path)
        report = consolidate_sample(
            sample_dir=step.sample_dir, assembly_path=step.genbank, input_from_step=STEP_0,
            run_mibig_blast=True, skip_mibig_blast=False, run_bigscape=True, skip_bigscape=False,
        )
        assert report.total_consolidated_bgcs == 0
        record = report.metadata["mibig_blast"]
        assert record["status"] == "skipped" and record["reason"] == "no candidate BGCs to search"
        # BiG-SCAPE is never run on a Gene Prediction input (T616, decided 2026-10-31): its record names that rule, not the missing candidates
        assert report.metadata["bigscape"] == {"status": "skipped", "reason": BIGSCAPE_STEP_0_REASON}

    def test_the_outputs_carry_every_gene_and_no_bgc(self, tmp_path):
        step = Step0(tmp_path)
        consolidated(step)
        out = step.sample_dir / "consolidated"
        data = json.loads((out / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        loaded = ConsolidatedSampleReport.model_validate(data)  # the contract round-trips
        assert loaded.bgcs == [] and len(loaded.genes_outside_bgcs or []) == 2
        tsv = (out / "fungi_bgc_consolidated.tsv").read_text(encoding="utf-8").splitlines()
        assert len(tsv) == 1  # the header alone
        gff3 = (out / "fungi_bgc_consolidated.gff3").read_text(encoding="utf-8")
        assert "biosynthetic_gene_cluster" not in gff3
        for tag in (f"{step_record_id()}_g00010", f"{step_record_id()}_g00020"):  # every gene is in the GFF3 (it had none when only a BGC's genes were written)
            assert f"ID={tag};" in gff3
        assert f"{step_record_id()}_g00010" in (out / "fungi_bgc_consolidated.gbk").read_text(encoding="utf-8")

    def test_the_f_bgm_empty_answer_leaves_a_report_with_no_bgc_and_a_step_that_did_not_fail(self, tmp_path):
        """The user's case: f-BGM ran and identified no BGC, antiSMASH found no region: the report has f-BGM as ran_empty and no BGC."""
        step = Step0(tmp_path)
        write_antismash_free_run(step)
        report = consolidated(step, asked_tools=["antismash", "fbgm"])
        run = report.metadata["tool_runs"]["f-BGM"]
        assert run["predictions"] == 0 and any("No BGC identified" in note for note in run["notes"])
        assert "f-BGM" in report.tools_detected and report.total_consolidated_bgcs == 0
        # BGC Mining's own status is not "failed": f-BGM answered
        assert report.step_status is not None
        fbgm = next(tool for tool in report.step_status.tools if tool.tool == "fbgm")
        assert fbgm.state == "answered"

    def test_a_bgc_a_detector_called_is_the_only_bgc(self, tmp_path):
        from Bio import SeqIO

        from funsuite_bgc_np.consolidation.merger import ConsensusMerger
        from funsuite_bgc_np.consolidation.parsers.base import RawBGC

        step = Step0(tmp_path)
        assembly = {record.id: record for record in SeqIO.parse(step.genbank, "genbank")}
        called = RawBGC(
            tool_name="antiSMASH_8", original_id="region001", scaffold=step_record_id(), start=100, end=900, raw_class="T1PKS",
            core_genes=[f"{step_record_id()}_g00010"], all_genes=[f"{step_record_id()}_g00010"],
        )
        bgcs = ConsensusMerger().merge([called], assembly_record=assembly)
        assert len(bgcs) == 1 and bgcs[0].tool_predictions and bgcs[0].core is not None
        assert bgcs[0].consensus_tier in ("multi_evidence", "single_evidence", "anchor_only")
        outside = ConsensusMerger().genes_outside_bgcs(assembly, bgcs)
        assert [gene.locus_tag for gene in outside] == [f"{step_record_id()}_g00020"]

    def test_a_step_0_that_kept_no_gene_has_no_bgc_and_no_gene(self, tmp_path):
        report = consolidated(Step0(tmp_path, kept=False))
        assert report.bgcs == [] and report.total_consolidated_bgcs == 0 and report.genes_outside_bgcs == []

    def test_an_input_that_did_not_come_from_step_0_is_a_zero_bgc_report_as_it_always_was(self, tmp_path):
        step = Step0(tmp_path)
        report = consolidated(step, input_from_step=None)
        assert report.total_consolidated_bgcs == 0 and report.bgcs == [] and report.genes_outside_bgcs is None

    def test_the_whole_sequence_rule_and_its_switch_are_gone(self):
        assert "whole_starship_bgc" not in TOOL_DEFAULTS and "whole_starship_bgc" not in FIXED_SECTIONS
        assert "corefinder" not in TOOL_DEFAULTS  # the window size of T637 went with the windows
        with pytest.raises(ModuleNotFoundError):
            __import__("funsuite_bgc_np.consolidation.whole_sequence")
        with pytest.raises(ModuleNotFoundError):
            __import__("funsuite_bgc_np.consolidation.corefinder_windows")


class TestTheInputKind:
    def test_a_report_of_another_step_is_not_step_0(self):
        assert reads_step_zero(None) is False and reads_step_zero({}) is False and reads_step_zero({"input_from_step": "other"}) is False
        assert reads_step_zero(STEP_0) is True and STEP_0_INPUT == INPUT_FROM_STEP

    def test_the_hand_off_metadata_is_what_the_rule_reads(self, tmp_path):
        step = Step0(tmp_path)
        assert reads_step_zero(resolve_hand_off(step.sample_dir).metadata()) is True


class TestTheStepsAfterBgcMiningReadIt:
    def test_funsuite_bgc_mining_from_gene_prediction_ends_with_no_bgc(self, tmp_path, mock_tool):  # noqa: F811
        step = Step0(tmp_path)
        mining.discover_bgcs([step.input_dir], output_dir=step.results, tools=["mockhand"], from_gene_prediction=True, **_consolidation_options())
        report = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert report["total_consolidated_bgcs"] == 0 and report["bgcs"] == [] and len(report["genes_outside_bgcs"]) == 2
        assert report["metadata"]["input_from_step"] == "gene_prediction"

    def test_funsuite_consolidate_from_gene_prediction_does_the_same(self, tmp_path, monkeypatch):
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *args, **kwargs: None)
        step = Step0(tmp_path)
        step.sample_dir.joinpath("antismash").mkdir()
        code = main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        report = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert report["total_consolidated_bgcs"] == 0 and len(report["genes_outside_bgcs"]) == 2 and "corefinder" not in report["metadata"]

    def test_funsuite_consolidate_asked_tools_is_checked_and_not_recorded_as_detectors_asked(self, tmp_path, monkeypatch):
        """T627: as the Snakemake rule runs it (``--asked-tools``): the tokens are the names of BGC Mining tools; a name that is none is a usage error."""
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *args, **kwargs: None)
        step = Step0(tmp_path)
        args = ["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")]
        assert main([*args, "--asked-tools", "antismash,fbgm"]) in (0, None)
        report = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert report["total_consolidated_bgcs"] == 0
        with pytest.raises(SystemExit):  # a name that is no BGC Mining tool is a usage error
            main([*args, "--asked-tools", "antiSMASH_8"])


# --------------------------------------------------------------------------------------------------------------------
# CoreFinder runs only over the cluster GenBank of a BGC a detector called, as for a genome (T823, D1)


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


class TestCoreFinderReadsTheClusterOfABgcADetectorCalled:
    def test_a_starship_with_a_bgc_runs_corefinder_over_that_clusters_genbank_only(self, tmp_path, monkeypatch):
        commands: list = []
        _mock_corefinder(monkeypatch, tmp_path, "Terpene", commands=commands)
        step = Step0(tmp_path)
        write_fbgm_call(step)
        report = consolidated(step, asked_tools=["fbgm"], run_corefinder=True)
        (bgc,) = report.bgcs
        assert len(commands) == 1
        source = Path(commands[0][commands[0].index("-i") + 1])
        assert source.parent.name == "clusters" and source.name == f"{bgc.consolidated_id}.gbk"  # the BGC's cluster GenBank, never a sequence
        assert not (step.sample_dir / "consolidated" / "sequences").exists()
        # the BGC takes the answer as a genome input's BGC does: one tool prediction, with no scope (it is the cluster's answer), and its genes are labelled
        (prediction,) = [p for p in bgc.tool_predictions if p.tool_name == "CoreFinder"]
        assert prediction.raw_class == "Terpene" and prediction.original_id == bgc.consolidated_id and "scope" not in prediction.metadata
        assert (prediction.start, prediction.end) == (bgc.max_start, bgc.max_end)
        assert bgc.genes[0].annotations["corefinder_function"] == "biosynthetic"
        meta = CorefinderMetadata.model_validate(report.metadata["corefinder"])
        assert meta.status == "completed" and meta.bgcs_enriched == 1
        assert "scope" not in report.metadata["corefinder"] and "sequences" not in report.metadata["corefinder"]
        # a gene outside every BGC has no label: CoreFinder never read it
        (outside,) = report.genes_outside_bgcs or []
        assert "corefinder_function" not in outside.annotations

    def test_the_consolidated_genbank_has_no_scope_on_the_corefinder_prediction(self, tmp_path, monkeypatch):
        from Bio import SeqIO

        _mock_corefinder(monkeypatch, tmp_path, "Terpene")
        step = Step0(tmp_path)
        write_fbgm_call(step)
        consolidated(step, asked_tools=["fbgm"], run_corefinder=True)
        record = SeqIO.read(step.sample_dir / "consolidated" / "fungi_bgc_consolidated.gbk", "genbank")
        features = [f for f in record.features if f.type == "cand_cluster"]
        assert all("scope" not in f.qualifiers for f in features)
        (core,) = [f for f in features if f.qualifiers["tool_name"] == ["CoreFinder"]]
        assert (int(core.location.start) + 1, int(core.location.end)) == (100, 900)  # the BGC's span, not the sequence's

    def test_a_reused_run_gives_the_same_report(self, tmp_path, monkeypatch):
        runs: list = []
        _mock_corefinder(monkeypatch, tmp_path, "Terpene", commands=runs)
        step = Step0(tmp_path)
        write_fbgm_call(step)
        first = consolidated(step, asked_tools=["fbgm"], run_corefinder=True)
        second = consolidated(step, asked_tools=["fbgm"], run_corefinder=True)
        assert len(runs) == 1 and second.metadata["corefinder"]["reused"] is True
        assert [p.raw_class for p in second.bgcs[0].tool_predictions] == [p.raw_class for p in first.bgcs[0].tool_predictions]

    def test_skipping_it_is_a_choice_as_for_a_genome(self, tmp_path, monkeypatch):
        """T614 refused ``--skip-corefinder`` with Gene Prediction; T823 gives it back."""
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *args, **kwargs: None)
        step = Step0(tmp_path)
        code = main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-corefinder", "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        assert "corefinder" not in json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))["metadata"]

    def test_a_bgc_whose_detectors_said_other_takes_the_class_as_a_genome_input_s_bgc_does(self, tmp_path, monkeypatch):
        # a lone f-BGM call that names no core enzyme is evidence only on a Gene Prediction input (T641): the rule is off here, this is about CoreFinder's class for a BGC detectors said Other
        monkeypatch.setitem(TOOL_DEFAULTS["fbgm_step0_evidence_only"], "enabled", False)
        _mock_corefinder(monkeypatch, tmp_path, "Terpene")
        step = Step0(tmp_path)
        write_fbgm_call(step, labels=())
        (bgc,) = consolidated(step, asked_tools=["fbgm"], run_corefinder=True).bgcs
        assert bgc.consensus_class == "Terpene" and sorted(p.tool_name for p in bgc.tool_predictions) == ["CoreFinder", "f-BGM"]
        # the same BGC on a genome input (one cluster, one answer) takes the same class by the same rule
        genome_step = Step0(tmp_path / "genome")
        write_fbgm_call(genome_step, labels=())
        _mock_corefinder(monkeypatch, tmp_path / "genome", "Terpene")
        (on_genome,) = consolidated(genome_step, input_from_step=None, asked_tools=["fbgm"], run_corefinder=True).bgcs
        assert on_genome.consensus_class == bgc.consensus_class

    def test_a_class_of_other_names_no_class_but_is_still_the_bgcs_prediction(self, tmp_path, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["fbgm_step0_evidence_only"], "enabled", False)  # as above (T641)
        _mock_corefinder(monkeypatch, tmp_path, "Other")
        step = Step0(tmp_path)
        write_fbgm_call(step, labels=())
        (bgc,) = consolidated(step, asked_tools=["fbgm"], run_corefinder=True).bgcs
        assert bgc.consensus_class == "Other" and sorted(p.tool_name for p in bgc.tool_predictions) == ["CoreFinder", "f-BGM"]
        assert all(p.raw_class == "Other" for p in bgc.tool_predictions if p.tool_name == "CoreFinder")


class TestTheGuardIsAboutTheBgc:
    """No consolidation makes a BGC with no detector prediction any more (T823), so CoreFinder's evidence-only record (T611) is a guard: a BGC that has none keeps CoreFinder's answer as evidence only."""

    @staticmethod
    def bgc(**kwargs):
        from funsuite_bgc_np.consolidation.models import MobilomeContext

        return ConsolidatedBGC(
            consolidated_id="BGC_001_x", scaffold="x", consensus_class="Other", consensus_tier="single_evidence", max_start=1, max_end=500, mobilome=MobilomeContext(), **kwargs
        )

    @staticmethod
    def evidence(tool: str):
        from funsuite_bgc_np.consolidation.models import ToolEvidence

        return ToolEvidence(tool_name=tool, original_id="r", raw_class="NRPS", start=1, end=500)

    def test_a_bgc_with_no_detector_prediction_is_evidence_only(self):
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
        assert EVIDENCE_ONLY_RULE_VERSION == "1"

    def test_a_report_written_before_the_record_loads_unchanged(self):
        bgc = self.bgc()
        assert corefinder_evidence_of(bgc) is None and evidence_only_bgc_ids([bgc]) == []

    def test_integrating_a_summary_keeps_it_out_of_the_predictions_of_a_bgc_no_detector_called(self):
        from funsuite_bgc_np.consolidation.etl import ConsolidationEngine

        bgc = self.bgc()
        bgc.tool_predictions.append(self.evidence("CoreFinder"))
        report = ConsolidatedSampleReport(sample_id="S", created_at="2026-10-31T00:00:00Z", bgcs=[bgc])
        ConsolidationEngine().integrate_corefinder_results(report, {"regions": {"BGC_001_x": {"product": "Alkaloid", "core_genes": [], "tailoring_genes": []}}})
        assert bgc.tool_predictions == [] and corefinder_evidence_of(bgc) is not None
