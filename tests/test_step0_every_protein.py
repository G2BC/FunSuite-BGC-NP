"""With Gene Prediction, BGC Annotate annotates every protein Gene Prediction kept, in a BGC or not (T614, narrowed by T823; ``docs/bgc_annotate.md`` §1, ``docs/bgc_mining.md`` §2.3).

The user's request of 2026-10-31 (every predicted protein is annotated by BGC Annotate): the scope of BGC Annotate is every protein Gene Prediction kept (the genes of the
BGCs and the genes no BGC lists). CoreFinder is NOT part of it (T823, the user's rule of 2026-11-21): it is switched on and off as for a genome and reads the cluster GenBank of a BGC a detector
called, so a gene outside every BGC carries no CoreFinder label; an input that did not come from Gene Prediction is annotated exactly as before. These tests run the real consolidation on the
Gene Prediction trees the step's own writer makes (a synthetic sequence, no predictor) with only the BGC-Finder process stood in for (``tests/corefinder_testkit.py``), and the real BGC Annotate runner
with the annotator that reads the consolidated report (``context_ingest``; the other annotators are scope-agnostic: they annotate ``AnnotationScope.proteins``).
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import sequence_key as protein_sequence_key
from funsuite_bgc_np.bgc_annotate import load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate.context_ingest import ContextIngest
from funsuite_bgc_np.bgc_annotate.export import ANNOTATED_GENES_TSV, ANNOTATED_GFF3, load_annotation_features
from funsuite_bgc_np.bgc_annotate.runner import GENES_OUTSIDE_BGCS_NOT_RECORDED
from funsuite_bgc_np.consolidation import consolidate_sample
from funsuite_bgc_np.consolidation.models import (
    AnnotationEvidence,
    BgcAnnotateReport,
    ConsolidatedSampleReport,
    CorefinderMetadata,
    OutsideBgcGene,
)
from funsuite_bgc_np.server import pipeline_runner

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_a_bgc_needs_a_detector import OPTIONS, STEP_0, write_fbgm_call  # noqa: E402
from test_bgc_mining_from_gene_prediction import (  # noqa: E402
    Step0,
    _consolidation_options,
    mock_tool,  # noqa: F401  (a fixture)
    step_record_id,
)

pytestmark = pytest.mark.usefixtures("corefinder_stand_in")


def consolidated(step: Step0, **kwargs) -> ConsolidatedSampleReport:
    return consolidate_sample(
        sample_dir=step.sample_dir, assembly_path=step.genbank, input_from_step=kwargs.pop("input_from_step", STEP_0), **OPTIONS, **kwargs
    )


def two_gene_sample(tmp_path: Path) -> tuple[Step0, str, str]:
    """A Gene Prediction sample whose first gene f-BGM calls a BGC over: the second gene is no BGC's."""
    step = Step0(tmp_path)
    write_fbgm_call(step)
    return step, f"{step_record_id()}_g00010", f"{step_record_id()}_g00020"


def annotate(step: Step0) -> BgcAnnotateReport:
    scope = load_scope(step.sample_dir / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, step.sample_dir / step_reports.BGC_ANNOTATE_REPORT, [ContextIngest()], cpus=2)


class TestTheConsolidationRecordsEveryGene:
    def test_the_genes_no_bgc_lists_are_recorded_and_are_the_input_s_own(self, tmp_path):
        step, in_bgc, outside = two_gene_sample(tmp_path)
        report = consolidated(step, asked_tools=["fbgm"])
        (bgc,) = report.bgcs
        assert [gene.locus_tag for gene in bgc.genes] == [in_bgc]
        assert [gene.locus_tag for gene in report.genes_outside_bgcs or []] == [outside]
        gene = (report.genes_outside_bgcs or [])[0]
        assert isinstance(gene, OutsideBgcGene) and gene.scaffold == step_record_id() and gene.start < gene.end and gene.strand in (1, -1)
        # no detector put it inside a prediction: a record of that, never an invented one
        assert gene.detector_support is not None and gene.detector_support.detectors == [] and gene.origins == []

    def test_a_sequence_with_no_bgc_has_every_gene_outside_and_is_annotated_all_the_same(self, tmp_path):
        step = Step0(tmp_path)
        report = consolidated(step)
        assert report.bgcs == [] and len(report.genes_outside_bgcs or []) == 2
        annotated = annotate(step)
        assert {gene.locus_tag for gene in annotated.genes} == {f"{step_record_id()}_g00010", f"{step_record_id()}_g00020"}
        assert all(gene.bgc_ids == [] for gene in annotated.genes) and annotated.bgcs == []

    def test_corefinder_labels_only_the_genes_of_a_bgc_it_was_asked_about(self, tmp_path, corefinder_stand_in):
        step, in_bgc, outside = two_gene_sample(tmp_path)
        report = consolidated(step, asked_tools=["fbgm"], run_corefinder=True)
        (bgc,) = report.bgcs
        assert bgc.genes[0].annotations["corefinder_function"] == "biosynthetic"
        (gene,) = report.genes_outside_bgcs or []
        assert "corefinder_function" not in gene.annotations and gene.is_tailoring is False
        meta = CorefinderMetadata.model_validate(report.metadata["corefinder"])
        assert meta.status == "completed" and meta.bgcs_enriched == 1
        # CoreFinder read the BGC's cluster GenBank once, never the sequence
        assert len(corefinder_stand_in.commands) == 1
        source, names = corefinder_stand_in.inputs[0]
        assert source.parent.name == "clusters" and source.name == f"{bgc.consolidated_id}.gbk" and names == [in_bgc]

    def test_a_second_consolidation_reuses_the_run(self, tmp_path, corefinder_stand_in):
        step, _, _ = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"], run_corefinder=True)
        second = consolidated(step, asked_tools=["fbgm"], run_corefinder=True)
        assert len(corefinder_stand_in.commands) == 1 and second.metadata["corefinder"]["reused"] is True

    def test_a_genome_input_is_untouched(self, tmp_path, corefinder_stand_in):
        """Not from Gene Prediction: no genes outside the BGCs, no CoreFinder unless asked, and the JSON has not even the key (its bytes are the old ones)."""
        step, _, _ = two_gene_sample(tmp_path)
        report = consolidated(step, input_from_step=None, asked_tools=["fbgm"])
        assert report.genes_outside_bgcs is None and "corefinder" not in report.metadata and corefinder_stand_in.commands == []
        text = (step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8")
        assert "genes_outside_bgcs" not in text and "input_from_step" not in text


class TestBgcAnnotateAnnotatesEveryProteinStep0Kept:
    def test_the_scope_holds_the_genes_of_the_bgcs_and_the_others_each_with_its_own_bgcs(self, tmp_path):
        step, in_bgc, outside = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        scope = load_scope(step.sample_dir / step_reports.BGC_MINING_REPORT)
        assert set(scope.genes) == {in_bgc, outside}
        assert scope.genes[in_bgc].bgc_ids == (f"BGC_001_{step_record_id()}",) and scope.genes[outside].bgc_ids == ()
        assert scope.genes[outside].seq_key is not None and len(scope.proteins) == 2  # a protein of its own, read from Gene Prediction's GenBank
        assert scope.genes_outside_bgcs == 1
        described = scope.description()
        assert (described["input_from_step"], described["genes"], described["genes_in_bgcs"], described["genes_outside_bgcs"]) == ("gene_prediction", 2, 1, 1)
        # the place of each gene is carried (P12's possible_split_tf reads the neighbour on the sequence, T823 D2)
        assert (scope.genes[in_bgc].scaffold, scope.genes[outside].scaffold) == (step_record_id(), step_record_id())
        assert scope.genes[in_bgc].start < scope.genes[outside].start and scope.genes[outside].end > scope.genes[outside].start

    def test_every_protein_has_a_gene_annotation_and_corefinders_label_of_a_bgc_gene_as_evidence(self, tmp_path, corefinder_stand_in):
        corefinder_stand_in.product = "Alkaloid"
        step, in_bgc, outside = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"], run_corefinder=True)
        report = annotate(step)
        genes = {gene.locus_tag: gene for gene in report.genes}
        assert set(genes) == {in_bgc, outside}
        assert genes[outside].bgc_ids == [] and genes[in_bgc].bgc_ids == [f"BGC_001_{step_record_id()}"]
        # BGC Annotate's tables hold CoreFinder's label of the gene of the BGC alone: it never read the gene no BGC lists
        with open(step.sample_dir / step_reports.bgc_annotate_evidence_table("context_ingest"), encoding="utf-8", newline="") as handle:
            rows = {row["locus_tag"]: row for row in csv.DictReader(handle, delimiter="\t") if row["feature_type"] == "corefinder_gene_role"}
        assert set(rows) == {in_bgc} and rows[in_bgc]["feature_id"] == "biosynthetic"
        source = json.loads(rows[in_bgc]["qualifiers"])["sources"][0]
        assert "scope" not in source and source["corefinder_input"] == f"BGC_001_{step_record_id()}"
        # the BGC's summary counts its own genes alone
        (bgc,) = report.bgcs
        assert bgc.locus_tags == [in_bgc]
        # a BGC a detector called has CoreFinder's product class of its own cluster as a row of its own
        (product_row,) = [row for row in bgc.context_rows.values() if row.feature_type == "corefinder_product_class"]
        source = product_row.qualifiers["sources"][0]
        assert (product_row.feature_id, source["corefinder_input"]) == ("Alkaloid", f"BGC_001_{step_record_id()}")
        assert "scope" not in source and "evidence_only" not in source

    def test_the_report_counts_the_genes_of_the_bgcs_and_the_others_apart(self, tmp_path):
        step, _, _ = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        report = annotate(step)
        assert report.metadata["scope"]["genes_outside_bgcs"] == 1 and report.metadata["scope"]["genes_in_bgcs"] == 1
        summary = report.metadata["reconciliation"]
        assert summary["genes"] == 2
        assert (summary["scope"]["genes_in_bgcs"], summary["scope"]["genes_outside_bgcs"]) == (1, 1)
        assert sum(summary["scope"]["outside_bgcs"]["by_level"].values()) == 1 and "no BGC context" in summary["scope"]["note"]
        corefinder = report.metadata["annotator_summaries"]["context_ingest"]["sources"]["corefinder"]
        assert corefinder["status"] == "not_run" and "scope" not in corefinder and "genes_labelled_outside_bgcs" not in corefinder

    def test_a_sequence_with_no_bgc_is_counted_as_all_outside(self, tmp_path):
        step = Step0(tmp_path)
        consolidated(step)
        report = annotate(step)
        summary = report.metadata["reconciliation"]
        assert summary["genes"] == 2 and (summary["scope"]["genes_in_bgcs"], summary["scope"]["genes_outside_bgcs"]) == (0, 2)
        e1 = summary["donor_independence"]["e1"]
        assert e1["in_bgcs"]["all_genes"] == 0 and e1["all_genes"] == e1["outside_bgcs"]["all_genes"]

    def test_a_step_0_report_written_before_the_genes_were_recorded_keeps_the_bgc_genes_and_says_so(self, tmp_path):
        step, in_bgc, _ = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        path = step.sample_dir / step_reports.BGC_MINING_REPORT
        data = json.loads(path.read_text(encoding="utf-8"))
        data.pop("genes_outside_bgcs")
        path.write_text(json.dumps(data), encoding="utf-8")
        scope = load_scope(path)
        assert set(scope.genes) == {in_bgc} and scope.genes_outside_bgcs is None
        described = scope.description()
        assert described["genes_outside_bgcs"] is None and described["genes_outside_bgcs_reason"] == GENES_OUTSIDE_BGCS_NOT_RECORDED

    def test_a_genome_input_s_scope_is_what_it_always_was(self, tmp_path):
        step, in_bgc, _ = two_gene_sample(tmp_path)
        consolidated(step, input_from_step=None, asked_tools=["fbgm"])
        scope = load_scope(step.sample_dir / step_reports.BGC_MINING_REPORT)
        assert set(scope.genes) == {in_bgc}
        assert set(scope.description()) == {"bgcs", "genes", "distinct_sequence_keys", "genbank", "genes_without_usable_translation"}  # no key of T614


class TestExportsAndReaders:
    def test_the_gene_table_and_the_gff3_carry_the_genes_no_bgc_lists_and_no_genbank_does(self, tmp_path):
        step, in_bgc, outside = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        annotate(step)
        exports = step.sample_dir / step_reports.BGC_ANNOTATE_REPORT.parent / "exports"
        with open(exports / ANNOTATED_GENES_TSV, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert [(row["locus_tag"], row["bgc_id"]) for row in rows] == [(in_bgc, f"BGC_001_{step_record_id()}"), (outside, "")]
        gff = (exports / ANNOTATED_GFF3).read_text(encoding="utf-8").splitlines()
        line = next(item for item in gff if "\tCDS\t" in item and f"ID={outside}.cds;" in item)  # the summary is on the first CDS segment (T627)
        assert "Parent=" + outside + ".mRNA" in line and "fs_role=" in line and "Note=" in line
        gene_line = next(item for item in gff if "\tgene\t" in item and f"ID={outside};" in item)
        assert "Parent=" not in gene_line and f"locus_tag={outside}" in gene_line
        assert [path.name for path in (exports / "clusters").glob("*.gbk")] == [f"BGC_001_{step_record_id()}.gbk"]  # no GenBank for a gene no BGC lists
        recorded = json.loads((step.sample_dir / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))["metadata"]["exports"]
        assert recorded["status"] == "written" and recorded["gene_rows"] == 2 and recorded["genes_outside_bgcs"] == 1

    def test_the_consolidated_gff3_lists_the_genes_no_bgc_lists_of_a_gene_prediction_input_and_a_genome_input_keeps_its_bytes(self, tmp_path):
        """T823: a Starship no detector called has no BGC, so its GFF3 would hold no gene at all if it listed the genes of the BGCs alone."""
        step, _, outside = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        text = (step.sample_dir / "consolidated" / "fungi_bgc_consolidated.gff3").read_text(encoding="utf-8")
        assert f"ID={outside};" in text and f"ID=BGC_001_{step_record_id()}_{step_record_id()}_g00010;" in text
        genome = Step0(tmp_path / "genome")
        write_fbgm_call(genome)
        consolidated(genome, input_from_step=None, asked_tools=["fbgm"])
        assert outside not in (genome.sample_dir / "consolidated" / "fungi_bgc_consolidated.gff3").read_text(encoding="utf-8")

    def test_the_reader_of_the_steps_after_gives_the_row_with_an_empty_bgc(self, tmp_path):
        step, in_bgc, outside = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        annotate(step)
        features = load_annotation_features(step.sample_dir)
        assert features.available and [gene.locus_tag for gene in features.outside_bgcs()] == [outside]
        assert features.gene(outside) is not None and features.gene(outside).bgc_id == ""
        assert [gene.locus_tag for gene in features.for_bgc(f"BGC_001_{step_record_id()}")] == [in_bgc]

    def test_a_report_for_another_consolidation_is_stale(self, tmp_path):
        """BGC Annotate ran, then BGC Mining recorded the genes outside the BGCs again: the old report lacks them, so the reader refuses it."""
        step, in_bgc, outside = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        annotate(step)
        path = step.sample_dir / step_reports.BGC_MINING_REPORT
        data = json.loads(path.read_text(encoding="utf-8"))
        data["genes_outside_bgcs"] = [*data["genes_outside_bgcs"], {**data["genes_outside_bgcs"][0], "locus_tag": "another_gene"}]
        path.write_text(json.dumps(data), encoding="utf-8")
        features = load_annotation_features(step.sample_dir)
        assert features.status == "stale" and "another_gene" in (features.reason or "")

    def test_the_servers_merge_puts_the_summary_on_the_gene_outside_every_bgc(self, tmp_path):
        step, in_bgc, outside = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        annotate(step)
        enrichment = pipeline_runner.load_merged_dataset(step.sample_dir / step_reports.BGC_MINING_REPORT)
        data = enrichment.data
        assert enrichment.failures == [] and enrichment.warnings == []
        (gene,) = data["genes_outside_bgcs"]
        assert gene["locus_tag"] == outside and gene["annotation"]["locus_tag"] == outside and gene["annotation"]["bgc_ids"] == []
        assert data["bgcs"][0]["genes"][0]["annotation"]["locus_tag"] == in_bgc
        assert data["metadata"]["bgc_annotate"]["not_placed"] is None

    def test_a_summary_the_dataset_does_not_hold_is_not_placed_and_is_said(self, tmp_path):
        step, _, outside = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        report = annotate(step)
        warnings = pipeline_runner.attach_bgc_annotation({}, report, Path("bgc_annotate.json"), outside=[])
        assert warnings and f"{outside} outside every BGC" not in warnings[0] and "gene(s)" in warnings[0]
        assert pipeline_runner._place_annotation({}, report, [])[1].count(f"{outside} outside every BGC") == 1


class TestTheServerAnswersTheRowsBehindTheGenesNoBgcLists:
    def test_the_reserved_key_gives_the_rows_of_the_genes_with_no_bgc(self, tmp_path):
        from funsuite_bgc_np.consolidation.models import OUTSIDE_BGCS_KEY, BgcGeneEvidenceRows
        from funsuite_bgc_np.server.annotation_rows import gene_evidence_rows

        step, in_bgc, outside = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        annotate(step)
        body = BgcGeneEvidenceRows.model_validate(gene_evidence_rows(step.sample_dir, OUTSIDE_BGCS_KEY))  # the model checks every row has no BGC
        assert body.bgc_id == OUTSIDE_BGCS_KEY and set(body.gene_rows) == {outside}
        rows = list(body.gene_rows[outside].values())
        assert rows and all(row.bgc_ids == [] and row.locus_tag == outside for row in rows)
        assert any(row.feature_type == "starship_cargo_position" for row in rows)  # CoreFinder never read the gene (T823): its row is the element's position
        # the gene of the BGC is that BGC's, never "outside"
        bgc = BgcGeneEvidenceRows.model_validate(gene_evidence_rows(step.sample_dir, f"BGC_001_{step_record_id()}"))
        assert set(bgc.gene_rows) == {in_bgc} and all(in_bgc == row.locus_tag and row.bgc_ids for rows in bgc.gene_rows.values() for row in rows.values())

    def test_a_row_of_a_bgc_is_refused_as_an_outside_row(self):
        from funsuite_bgc_np.consolidation.models import OUTSIDE_BGCS_KEY, BgcGeneEvidenceRows

        row = TestTheEvidenceRowOfAGeneNoBgcLists().row(["BGC_001"])
        with pytest.raises(ValueError, match="own gene rows"):
            BgcGeneEvidenceRows(sample="s", bgc_id=OUTSIDE_BGCS_KEY, count=1, gene_rows={"g1": {row.evidence_id: row}}, tables=[])


class TestTheEvidenceRowOfAGeneNoBgcLists:
    def row(self, bgc_ids):
        key = protein_sequence_key("MKVLAAGIC")
        return AnnotationEvidence.create(
            locus_tag="g1", protein_id=None, bgc_ids=bgc_ids, seq_key=key, annotator="context_ingest", tool="bgc-finder", tool_version="abc",
            method="upstream:bgc-finder@abc", feature_type="corefinder_gene_role", feature_id="other", evidence_class="ml_prediction", level_hint="E4",
        )

    def test_a_gene_row_may_name_no_bgc(self):
        assert self.row([]).bgc_ids == [] and self.row(["BGC_001"]).bgc_ids == ["BGC_001"]

    def test_the_row_round_trips_through_its_table_with_an_empty_cell(self):
        row = self.row([])
        assert AnnotationEvidence.from_tsv_values(list(row.tsv_values())) == row


class TestCoreFinderIsSwitchedAsForAGenomeOnEveryPath:
    """CLI, library, Snakemake and web job: with Gene Prediction CoreFinder is neither forced on nor refused (T823; T614 had made it always run)."""

    def test_the_consolidate_command_accepts_skip_corefinder_with_from_gene_prediction(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.cli import main

        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *args, **kwargs: None)
        step = Step0(tmp_path)
        assert main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-corefinder", "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")]) in (0, None)

    def test_the_consolidate_command_verifies_corefinder_only_when_asked_for(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.cli import main

        asked: list[dict] = []
        real = __import__("funsuite_bgc_np.setup_tools", fromlist=["required_tools_for_consolidation"]).required_tools_for_consolidation

        def spy(**kwargs):
            asked.append(kwargs)
            return real(**kwargs)

        monkeypatch.setattr("funsuite_bgc_np.cli.required_tools_for_consolidation", spy)
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *args, **kwargs: None)
        monkeypatch.setattr("funsuite_bgc_np.cli.prepare_corefinder", lambda *args, **kwargs: None)
        step = Step0(tmp_path)
        main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")])
        assert asked and asked[0]["run_corefinder"] is False  # not forced on with Gene Prediction
        asked.clear()
        other = Step0(tmp_path / "other")
        main(["consolidate", str(other.sample_dir), "--from-gene-prediction", "--run-corefinder", "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs2")])
        assert asked and asked[0]["run_corefinder"] is True

    def test_discover_bgcs_does_not_refuse_to_skip_it_with_step_0(self, tmp_path, mock_tool):  # noqa: F811
        from funsuite_bgc_np import mining

        step = Step0(tmp_path)
        for options in ({"skip_corefinder": True}, {"run_corefinder": False}):
            mining.discover_bgcs([step.input_dir], output_dir=step.results, tools=["mockhand"], from_gene_prediction=True, **{**_consolidation_options(), **options})
        report = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert "corefinder" not in report["metadata"]

    def test_a_web_job_with_step_0_records_corefinder_as_asked(self):
        from funsuite_bgc_np.server.gene_prediction_job import GenePredictionRequest

        base = dict(
            mining_tools=["antismash"], cpus=2, skip_corefinder=True, skip_bigscape=True, skip_mibig_blast=True, starfish_sketch_merge_bp=1000,
            icsbgc_skip_cassis=False, deeppk=False, chamois=False,
        )
        with_step = pipeline_runner.job_parameters(**base, gene_prediction=GenePredictionRequest(strategy="geneml"))
        assert with_step["bgc_mining"]["corefinder"] == {"run": False}
        base["skip_corefinder"] = False
        assert pipeline_runner.job_parameters(**base, gene_prediction=GenePredictionRequest(strategy="geneml"))["bgc_mining"]["corefinder"] == {"run": True}

    def test_the_workflow_does_not_refuse_skip_corefinder_with_step_0(self):
        from test_config_step_keys import _parse_common

        enabled = {"gene_prediction": {"enabled": True, "strategy": "geneml"}}
        assert _parse_common(enabled)["GENE_PREDICTION_ENABLED"] is True
        assert _parse_common({**enabled, "consolidation": {"skip_corefinder": True}})["GENE_PREDICTION_ENABLED"] is True
        assert _parse_common({**enabled, "tools": {"bgc_mining": ["fbgm", "consolidate"]}})["GENE_PREDICTION_ENABLED"] is True


class TestOneRuleNamesTheClassForTheClusterRun:
    @staticmethod
    def bgc(consensus_class: str = "Other", **metadata):
        from funsuite_bgc_np.consolidation.models import ConsolidatedBGC, MobilomeContext

        return ConsolidatedBGC(
            consolidated_id="BGC_001_x", scaffold="x", consensus_class=consensus_class, consensus_tier="single_evidence", max_start=1, max_end=500,
            mobilome=MobilomeContext(), metadata=metadata,
        )

    def test_a_class_replaces_other_and_never_a_class_a_detector_named(self):
        from funsuite_bgc_np.consolidation.etl import corefinder_names_the_class

        assert corefinder_names_the_class(bgc := self.bgc(), "Terpene") and bgc.consensus_class == "Terpene"
        assert not corefinder_names_the_class(bgc := self.bgc("PKS"), "Terpene") and bgc.consensus_class == "PKS"
        for product in ("Other", "other", ""):
            assert not corefinder_names_the_class(bgc := self.bgc(), product) and bgc.consensus_class == "Other"

    def test_a_part_of_a_split_bgc_keeps_its_class_basis_true(self):
        from funsuite_bgc_np.consolidation.etl import corefinder_names_the_class

        part = self.bgc(class_basis={"method": "funsuite-heuristic:anchor-classes", "anchors": {"g1": ["TERPENE_SYNTHASE"]}})
        assert corefinder_names_the_class(part, "Terpene")
        assert part.metadata["class_basis"] == {
            "method": "funsuite-heuristic:anchor-classes", "anchors": {"g1": ["TERPENE_SYNTHASE"]}, "anchor_class": "Other", "replaced_by": "CoreFinder",
        }
        whole = self.bgc()  # a BGC that is no part has no class_basis and gets none
        corefinder_names_the_class(whole, "Terpene")
        assert "class_basis" not in whole.metadata

    def test_a_cluster_scope_run_names_the_class_whatever_its_genes_are_labelled(self):
        """CoreFinder's input is the cluster itself: the class names the BGC's class whatever its genes are labelled (T642's rule was for a run over a sequence and is gone)."""
        from funsuite_bgc_np.consolidation.etl import ConsolidationEngine
        from funsuite_bgc_np.consolidation.models import ConsolidatedBGC, GeneFeature, MobilomeContext, ToolEvidence

        bgc = ConsolidatedBGC(
            consolidated_id="B1", scaffold="s", consensus_class="Other", consensus_tier="single_evidence", max_start=1, max_end=500, mobilome=MobilomeContext(),
            genes=[GeneFeature(locus_tag="g1", start=1, end=300, strand=1)],
            tool_predictions=[ToolEvidence(tool_name="f-BGM", original_id="f1", raw_class="Other", start=1, end=500)],
        )
        report = ConsolidatedSampleReport(sample_id="S", created_at="now", bgcs=[bgc])
        regions = {"regions": {"B1": {"product": "Polyketide", "genes": [{"locus_tag": "g1", "gene_function": "other"}]}}}
        assert ConsolidationEngine().integrate_corefinder_results(report, regions) == 1
        assert bgc.consensus_class == "PKS"
