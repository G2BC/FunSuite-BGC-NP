"""With Gene Prediction, BGC Annotate annotates every protein Gene Prediction kept, CoreFinder included (T614, ``docs/bgc_annotate.md`` §1, ``docs/bgc_mining.md`` §2.3).

The user's request of 2026-10-31: "if execute step 0, all predicted proteins must be annotated in step 2, including corefinder", decided as: the scope of
BGC Annotate is every protein Gene Prediction kept (the genes of the BGCs and the genes no BGC lists); CoreFinder always runs with Gene Prediction, one input per Gene Prediction
sequence (the whole record, every CDS); a sequence with more than 127 CDS skips CoreFinder with the reason recorded and is never split; an input that did not
come from Gene Prediction is annotated exactly as before. These tests run the real consolidation on the Gene Prediction trees the step's own writer makes (a synthetic
sequence, no predictor) with only the BGC-Finder process stood in for (``tests/corefinder_testkit.py``), and the real BGC Annotate runner with the annotator that
reads the consolidated report (``context_ingest``; the other annotators are scope-agnostic: they annotate ``AnnotationScope.proteins``).
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import sequence_key as protein_sequence_key
from funsuite_bgc_np.bgc_annotate import load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate.context_ingest import ContextIngest
from funsuite_bgc_np.bgc_annotate.export import ANNOTATED_GENES_TSV, ANNOTATED_GFF3, load_annotation_features
from funsuite_bgc_np.bgc_annotate.runner import GENES_OUTSIDE_BGCS_NOT_RECORDED
from funsuite_bgc_np.consolidation import consolidate_sample
from funsuite_bgc_np.consolidation.corefinder_evidence import COREFINDER_EVIDENCE_KEY
from funsuite_bgc_np.consolidation.etl import CLASS_KEPT_NO_BIOSYNTHETIC_GENE, ConsolidationEngine
from funsuite_bgc_np.consolidation.genome_io import SEQUENCES_DIR
from funsuite_bgc_np.consolidation.models import (
    AnnotationEvidence,
    BgcAnnotateReport,
    COREFINDER_WHOLE_SEQUENCE_SCOPE,
    ConsolidatedSampleReport,
    CorefinderMetadata,
    OutsideBgcGene,
)
from funsuite_bgc_np.corefinder import MAX_CDS_PER_INPUT
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.server import pipeline_runner

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bgc_mining_from_gene_prediction import Step0, step_record_id  # noqa: E402
from test_whole_starship_bgc import OPTIONS, STEP_0, write_fbgm_call  # noqa: E402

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


class TestTheConsolidationRecordsEveryGeneAndCoreFinderLabelsThem:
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

    def test_every_gene_of_the_sequence_gets_corefinders_label_in_bgcs_and_outside(self, tmp_path):
        step, in_bgc, outside = two_gene_sample(tmp_path)
        report = consolidated(step, asked_tools=["fbgm"])
        (bgc,) = report.bgcs
        assert bgc.genes[0].annotations["corefinder_function"] == "biosynthetic"
        gene = (report.genes_outside_bgcs or [])[0]
        assert gene.annotations["corefinder_function"] == "biosynthetic-additional" and gene.is_tailoring is True and gene.function == "biosynthetic-additional"
        meta = CorefinderMetadata.model_validate(report.metadata["corefinder"])
        assert meta.status == "completed" and meta.scope == "sequence" and meta.sequences is not None
        (run,) = meta.sequences
        assert (run.sequence_id, run.status, run.cds_count, run.cap) == (step_record_id(), "ran", 2, MAX_CDS_PER_INPUT)
        assert (run.genes_labelled, run.genes_labelled_in_bgcs, run.genes_labelled_outside_bgcs) == (2, 1, 1)
        assert run.core_genes == [in_bgc] and run.tailoring_genes == [outside] and (run.method or "").startswith("upstream:bgc-finder@")

    def test_corefinder_reads_the_whole_sequence_once_never_a_cluster(self, tmp_path, corefinder_stand_in):
        step, in_bgc, outside = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        assert len(corefinder_stand_in.commands) == 1
        source, names = corefinder_stand_in.inputs[0]
        assert source.parent.name == SEQUENCES_DIR and source.name == f"{step_record_id()}.gbk" and names == [in_bgc, outside]
        assert not (step.sample_dir / "consolidated" / "clusters").exists()  # no cluster is exported with Gene Prediction

    def test_a_bgc_a_detector_called_takes_the_sequence_s_class_as_a_tool_prediction_that_says_so(self, tmp_path, corefinder_stand_in):
        """The user's decision of 2026-10-31 ("Yes, for detector BGCs"): the BGC takes CoreFinder's whole-sequence answer as a genome input's BGC takes its cluster's."""
        corefinder_stand_in.product = "Terpene"
        step, in_bgc, _ = two_gene_sample(tmp_path)
        report = consolidated(step, asked_tools=["fbgm"])
        (bgc,) = report.bgcs
        assert [p.tool_name for p in bgc.tool_predictions] == ["f-BGM", "CoreFinder"] and bgc.consensus_class == "PKS"  # f-BGM named a class: kept
        prediction = bgc.tool_predictions[1]
        sequence_length = len(SeqIO.read(step.genbank, "genbank").seq)
        # it is the answer for the whole sequence: its id, its span (the span CoreFinder read, never the BGC's) and the scope in the metadata
        assert (prediction.original_id, prediction.raw_class, prediction.start, prediction.end) == (step_record_id(), "Terpene", 1, sequence_length)
        assert prediction.metadata == {
            "core_genes": [in_bgc], "tailoring_genes": [], "scope": COREFINDER_WHOLE_SEQUENCE_SCOPE, "sequence_id": step_record_id(),
            "sequence_length": sequence_length, "class_replaced": False,
        }
        assert COREFINDER_EVIDENCE_KEY not in bgc.metadata and "CoreFinder" in report.tools_detected
        meta = CorefinderMetadata.model_validate(report.metadata["corefinder"])
        assert meta.sequences is not None and (meta.sequences[0].raw_class, meta.sequences[0].mapped_class) == ("Terpene", "Terpene")

    def test_a_bgc_whose_detectors_said_other_takes_the_class(self, tmp_path, corefinder_stand_in, monkeypatch):
        # a lone f-BGM call that names no core enzyme is evidence only on a Gene Prediction input (T641): the rule is off here, this is about CoreFinder's class for a BGC detectors said Other
        monkeypatch.setitem(TOOL_DEFAULTS["fbgm_step0_evidence_only"], "enabled", False)
        corefinder_stand_in.product = "Terpene"
        step = Step0(tmp_path)
        write_fbgm_call(step, labels=())
        (bgc,) = consolidated(step, asked_tools=["fbgm"]).bgcs
        assert bgc.consensus_class == "Terpene" and bgc.tool_predictions[1].metadata["class_replaced"] is True

    def test_the_prediction_is_exported_with_the_span_of_the_sequence_and_its_scope(self, tmp_path, corefinder_stand_in):
        corefinder_stand_in.product = "Terpene"
        step, _, _ = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        record = SeqIO.read(step.sample_dir / "consolidated" / "fungi_bgc_consolidated.gbk", "genbank")
        (feature,) = [f for f in record.features if f.type == "cand_cluster" and f.qualifiers["tool_name"] == ["CoreFinder"]]
        assert (int(feature.location.start) + 1, int(feature.location.end)) == (1, len(record.seq))
        assert feature.qualifiers["scope"] == [COREFINDER_WHOLE_SEQUENCE_SCOPE] and feature.qualifiers["original_id"] == [step_record_id()]
        assert feature.qualifiers["detection_class"] == ["Terpene"]
        (other,) = [f for f in record.features if f.type == "cand_cluster" and f.qualifiers["tool_name"] != ["CoreFinder"]]
        assert "scope" not in other.qualifiers  # a detector's own prediction says nothing of a scope

    def test_the_whole_sequence_bgc_keeps_its_evidence_record_with_the_sequence_as_input(self, tmp_path, corefinder_stand_in):
        corefinder_stand_in.product = "Alkaloid"
        step = Step0(tmp_path)
        report = consolidated(step)
        (bgc,) = report.bgcs
        assert bgc.whole_sequence is not None and bgc.tool_predictions == [] and (bgc.consensus_class, bgc.consensus_tier) == ("Other", "no_detector")
        record = bgc.metadata[COREFINDER_EVIDENCE_KEY]
        assert (record["original_id"], record["raw_class"], record["bgc_id"]) == (step_record_id(), "Alkaloid", bgc.consolidated_id)
        assert report.genes_outside_bgcs == []  # every gene is in the one BGC: recorded as none outside, not as "not recorded"

    def test_a_second_consolidation_reuses_the_run(self, tmp_path, corefinder_stand_in):
        step, _, _ = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        second = consolidated(step, asked_tools=["fbgm"])
        assert len(corefinder_stand_in.commands) == 1 and second.metadata["corefinder"]["reused"] is True
        assert second.metadata["corefinder"]["scope"] == "sequence" and second.metadata["corefinder"]["sequences"][0]["status"] == "ran"

    def test_the_flags_cannot_turn_it_off(self, tmp_path, corefinder_stand_in):
        step, _, _ = two_gene_sample(tmp_path)
        report = consolidated(step, asked_tools=["fbgm"], run_corefinder=False, skip_corefinder=True)
        assert report.metadata["corefinder"]["status"] == "completed" and len(corefinder_stand_in.commands) == 1

    def test_no_bgc_at_all_still_labels_every_gene(self, tmp_path, corefinder_stand_in, monkeypatch):
        """The whole-sequence rule switched off leaves a zero-BGC report: the sequence is still read, and every gene is outside."""
        monkeypatch.setitem(__import__("funsuite_bgc_np.defaults", fromlist=["TOOL_DEFAULTS"]).TOOL_DEFAULTS["whole_starship_bgc"], "enabled", False)
        step = Step0(tmp_path)
        report = consolidated(step)
        assert report.bgcs == [] and len(report.genes_outside_bgcs or []) == 2
        assert all(gene.annotations.get("corefinder_function") for gene in report.genes_outside_bgcs or [])
        assert report.metadata["corefinder"]["status"] == "completed" and len(corefinder_stand_in.commands) == 1

    def test_a_genome_input_is_untouched(self, tmp_path, corefinder_stand_in):
        """Not from Gene Prediction: no genes outside the BGCs, no CoreFinder unless asked, and the JSON has not even the key (its bytes are the old ones)."""
        step, _, _ = two_gene_sample(tmp_path)
        report = consolidated(step, input_from_step=None, asked_tools=["fbgm"])
        assert report.genes_outside_bgcs is None and "corefinder" not in report.metadata and corefinder_stand_in.commands == []
        text = (step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8")
        assert "genes_outside_bgcs" not in text and "input_from_step" not in text


def skip_every_sequence(monkeypatch) -> None:
    """The only sequence CoreFinder is still skipped on (T637 reads a long one in windows): a record with no CDS that carries a translation. The export says so."""
    from funsuite_bgc_np.consolidation.genome_io import SequenceExportResult

    monkeypatch.setattr(
        "funsuite_bgc_np.consolidation.etl.export_sequence_genbanks",
        lambda records, out, **_kw: SequenceExportResult(excluded={step_record_id(): "no CDS feature with a derivable translation"}),
    )


def long_sequence(cds: int) -> dict[str, SeqRecord]:
    """A synthetic record of ``cds`` CDS (a translation each), as the assembly the consolidation loaded."""
    features = []
    for number in range(cds):
        start = 1 + number * 30
        features.append(
            SeqFeature(
                FeatureLocation(start - 1, start + 29, strand=1),
                type="CDS",
                qualifiers={"locus_tag": [f"L_{number:04d}"], "translation": ["MKV"]},
            )
        )
    record = SeqRecord(Seq("ATG" * (10 * cds + 5)), id="longseq", name="longseq", features=features)
    record.annotations["molecule_type"] = "DNA"
    return {"longseq": record}


def sequence_report(cds: int, *, bgcs: list | None = None) -> tuple[dict[str, SeqRecord], ConsolidatedSampleReport]:
    """The records of a ``cds``-CDS sequence and a report that lists each of its genes as one no BGC lists (plus the ``bgcs``, which list genes of their own)."""
    records = long_sequence(cds)
    outside = [OutsideBgcGene(locus_tag=f"L_{n:04d}", start=1 + n * 30, end=30 + n * 30, strand=1, scaffold="longseq") for n in range(cds)]
    return records, ConsolidatedSampleReport(sample_id="S", created_at="now", genes_outside_bgcs=outside, bgcs=bgcs or [])


def read_in_windows(tmp_path, cds: int, *, bgcs: list | None = None) -> ConsolidatedSampleReport:
    records, report = sequence_report(cds, bgcs=bgcs)
    out = tmp_path / "consolidated"
    out.mkdir(exist_ok=True)
    ConsolidationEngine().run_and_integrate_corefinder(report, records, tmp_path, out, "S", sequence_scope=True)
    return report


class TestALongSequenceIsReadInWindows:
    """T637 (the user's decision of 2026-11-01, D1 = B "Non-overlapping windows"): BGC-Finder scores at most 127 CDS per input, so a Gene Prediction sequence of more is cut into
    ceil(n / 127) windows of consecutive CDS in coordinate order, as equal as possible, and every gene is labelled once by its window; a sequence of 127 CDS or fewer is
    one input, the whole sequence, as before."""

    @pytest.mark.parametrize(
        ("cds", "sizes"),
        [(1, [1]), (127, [127]), (128, [64, 64]), (129, [65, 64]), (254, [127, 127]), (255, [85, 85, 85]), (300, [100, 100, 100]), (1000, [125] * 8)],
    )
    def test_the_plan_of_the_windows(self, cds, sizes):
        from funsuite_bgc_np.consolidation.corefinder_windows import plan_window_sizes

        assert plan_window_sizes(cds) == sizes

    def test_every_plan_covers_every_cds_once_within_the_cap_and_as_equal_as_possible(self):
        from funsuite_bgc_np.consolidation.corefinder_windows import plan_window_sizes

        for cds in list(range(1, 400)) + [999, 1000, 1001, 2000]:
            sizes = plan_window_sizes(cds)
            assert sum(sizes) == cds and max(sizes) <= MAX_CDS_PER_INPUT and max(sizes) - min(sizes) <= 1 and len(sizes) == -(-cds // MAX_CDS_PER_INPUT), cds
            assert sizes == sorted(sizes, reverse=True)

    def test_the_cap_is_the_classifiers_and_a_constant_of_the_code(self):
        from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS

        assert TOOL_DEFAULTS["corefinder"] == {"window_cds_max": MAX_CDS_PER_INPUT} and "corefinder" in FIXED_SECTIONS

    def test_the_export_writes_each_window_with_only_its_own_cds(self, tmp_path):
        from funsuite_bgc_np.consolidation.genome_io import export_sequence_genbanks

        export = export_sequence_genbanks(long_sequence(10), tmp_path, window_cds_max=4)
        (windows,) = export.windows.values()
        assert [(w.index, w.count, len(w.locus_tags)) for w in windows] == [(1, 3, 4), (2, 3, 3), (3, 3, 3)]
        assert sorted(path.name for path in export.files) == ["longseq__w1.gbk", "longseq__w2.gbk", "longseq__w3.gbk"] and set(export.files.values()) == {"longseq"}
        tags = []
        for window in windows:
            record = SeqIO.read(str(window.path), "genbank")
            in_file = [f.qualifiers["locus_tag"][0] for f in record.features if f.type == "CDS"]
            assert in_file == list(window.locus_tags) and all(f.qualifiers["translation"] for f in record.features if f.type == "CDS")
            assert (window.start, window.end) == (1 + int(window.locus_tags[0][2:]) * 30, 30 + int(window.locus_tags[-1][2:]) * 30)
            tags += in_file
        assert tags == [f"L_{n:04d}" for n in range(10)] and export.cds_counts == {"longseq": 10}

    def test_a_cds_nested_inside_another_windows_span_stays_in_its_own_window(self, tmp_path):
        from funsuite_bgc_np.consolidation.genome_io import export_sequence_genbanks

        record = long_sequence(3)["longseq"]
        record.seq = Seq("ATG" * 200)
        record.features[1] = SeqFeature(FeatureLocation(40, 60, strand=1), type="CDS", qualifiers={"locus_tag": ["L_nested"], "translation": ["MKV"]})
        record.features[0] = SeqFeature(FeatureLocation(0, 300, strand=1), type="CDS", qualifiers={"locus_tag": ["L_big"], "translation": ["MKV"]})
        export = export_sequence_genbanks({"longseq": record}, tmp_path, window_cds_max=1)
        in_files = [[f.qualifiers["locus_tag"][0] for f in SeqIO.read(str(w.path), "genbank").features if f.type == "CDS"] for w in export.windows["longseq"]]
        assert in_files == [["L_big"], ["L_nested"], ["L_0002"]]

    def test_a_sequence_of_127_cds_is_one_input_the_whole_sequence(self, tmp_path, corefinder_stand_in):
        report = read_in_windows(tmp_path, MAX_CDS_PER_INPUT)
        (run,) = CorefinderMetadata.model_validate(report.metadata["corefinder"]).sequences or []
        assert len(corefinder_stand_in.commands) == 1 and corefinder_stand_in.inputs[0][0].name == "longseq.gbk"
        assert run.windows is None and run.window_rule is None and run.raw_class == "Other" and run.genes_labelled == run.cds_count == MAX_CDS_PER_INPUT
        assert all(gene.annotations.get("corefinder_function") and "corefinder_window" not in gene.annotations for gene in report.genes_outside_bgcs or [])

    def test_128_cds_make_two_windows_of_64_and_every_gene_is_labelled_once(self, tmp_path, corefinder_stand_in):
        report = read_in_windows(tmp_path, MAX_CDS_PER_INPUT + 1)
        meta = CorefinderMetadata.model_validate(report.metadata["corefinder"])
        assert meta.status == "completed" and meta.scope == "sequence" and [len(names) for _, names in corefinder_stand_in.inputs] == [64, 64]
        (run,) = meta.sequences or []
        assert run.cds_count == run.genes_labelled == MAX_CDS_PER_INPUT + 1 and [w.cds_count for w in run.windows or []] == [64, 64]

    def test_the_windows_are_labelled_by_their_own_input_and_recorded(self, tmp_path, corefinder_stand_in, monkeypatch):
        from funsuite_bgc_np.consolidation.corefinder_windows import WINDOW_RULE, WINDOW_RULE_VERSION
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        monkeypatch.setitem(TOOL_DEFAULTS["corefinder"], "window_cds_max", 4)
        corefinder_stand_in.products = {"longseq__w2.gbk": "Terpene"}
        report = read_in_windows(tmp_path, 10)
        assert [path.name for path, _ in corefinder_stand_in.inputs] == ["longseq__w1.gbk", "longseq__w2.gbk", "longseq__w3.gbk"]
        meta = CorefinderMetadata.model_validate(report.metadata["corefinder"])
        (run,) = meta.sequences or []
        # a sequence of 10 genes: every gene labelled, exactly once, and the sequence has no class of its own (each window's is evidence of that window)
        assert (run.status, run.cds_count, run.genes_labelled, run.genes_labelled_outside_bgcs, run.genes_labelled_in_bgcs) == ("ran", 10, 10, 10, 0)
        assert (run.raw_class, run.mapped_class) == (None, None) and run.cap == MAX_CDS_PER_INPUT
        assert (run.window_cds_max, run.window_rule, run.window_rule_version) == (4, WINDOW_RULE, WINDOW_RULE_VERSION) and WINDOW_RULE == "funsuite-heuristic:corefinder-windows"
        assert [(w.index, w.input, w.first_locus_tag, w.last_locus_tag, w.cds_count, w.raw_class, w.mapped_class) for w in run.windows or []] == [
            (1, "longseq__w1.gbk", "L_0000", "L_0003", 4, "Other", "Other"),
            (2, "longseq__w2.gbk", "L_0004", "L_0006", 3, "Terpene", "Terpene"),
            (3, "longseq__w3.gbk", "L_0007", "L_0009", 3, "Other", "Other"),
        ]
        assert [(w.start, w.end) for w in run.windows or []] == [(1, 120), (121, 210), (211, 300)]
        assert [w.core_genes for w in run.windows or []] == [["L_0000"], ["L_0004"], ["L_0007"]] and run.core_genes == ["L_0000", "L_0004", "L_0007"]
        genes = {gene.locus_tag: gene for gene in report.genes_outside_bgcs or []}
        assert {tag: gene.annotations["corefinder_window"] for tag, gene in genes.items()} == {f"L_{n:04d}": 1 + (n >= 4) + (n >= 7) for n in range(10)}
        assert genes["L_0004"].annotations["corefinder_function"] == "biosynthetic" and genes["L_0005"].annotations["corefinder_function"] == "biosynthetic-additional"
        assert all(w.locus_tags == [f"L_{n:04d}" for n in range(int(w.first_locus_tag[2:]), int(w.last_locus_tag[2:]) + 1)] for w in run.windows or [])

    def test_a_second_consolidation_reuses_the_windowed_run(self, tmp_path, corefinder_stand_in, monkeypatch):
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        monkeypatch.setitem(TOOL_DEFAULTS["corefinder"], "window_cds_max", 4)
        read_in_windows(tmp_path, 10)
        second = read_in_windows(tmp_path, 10)
        assert len(corefinder_stand_in.commands) == 3 and second.metadata["corefinder"]["reused"] is True
        assert len(second.metadata["corefinder"]["sequences"][0]["windows"]) == 3

    def test_another_window_plan_is_another_run(self, tmp_path, corefinder_stand_in, monkeypatch):
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        monkeypatch.setitem(TOOL_DEFAULTS["corefinder"], "window_cds_max", 4)
        read_in_windows(tmp_path, 10)
        monkeypatch.setitem(TOOL_DEFAULTS["corefinder"], "window_cds_max", 5)
        second = read_in_windows(tmp_path, 10)
        assert len(corefinder_stand_in.commands) == 5 and second.metadata["corefinder"]["reused"] is False

    def test_a_cluster_scope_run_still_refuses_a_cluster_of_more_than_127_cds(self, tmp_path):
        """Windows are for Gene Prediction sequences only: a genome input's cluster over the classifier's cap is refused as upstream does."""
        from funsuite_bgc_np.corefinder import inspect_corefinder_input

        path = tmp_path / "cluster.gbk"
        records = long_sequence(MAX_CDS_PER_INPUT + 1)
        SeqIO.write(list(records.values()), str(path), "genbank")
        with pytest.raises(RuntimeError, match="cap"):
            inspect_corefinder_input(path)


class TestACorefinderClassOfAWindowNamesABgcsClassOnlyWithItsBiosyntheticGenes:
    """T642 with windows (the user's decision of 2026-11-01): the class used is that of the window holding the BGC's ``biosynthetic`` genes; if those genes lie in windows
    whose classes differ, no class is named (evidence only, reason recorded). Windows of 4, 3 and 3 CDS: the stand-in labels the first CDS of a window ``biosynthetic`` and
    the second ``biosynthetic-additional`` (L_0000 / L_0001, L_0004 / L_0005, L_0007 / L_0008); window 1 answers Polyketide, windows 2 and 3 Terpene."""

    @staticmethod
    def bgc(name: str, tags: list[str], *, detected: bool = True):
        from funsuite_bgc_np.consolidation.models import ConsolidatedBGC, GeneFeature, MobilomeContext, ToolEvidence

        number = {t: int(t[2:]) for t in tags}
        return ConsolidatedBGC(
            consolidated_id=name, scaffold="longseq", consensus_class="Other", consensus_tier="Low", max_start=1, max_end=300, mobilome=MobilomeContext(),
            genes=[GeneFeature(locus_tag=t, start=1 + n * 30, end=30 + n * 30, strand=1) for t, n in number.items()],
            tool_predictions=[ToolEvidence(tool_name="f-BGM", original_id="f", raw_class="Other", start=1, end=300)] if detected else [],
        )

    @pytest.fixture
    def read(self, tmp_path, corefinder_stand_in, monkeypatch):
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        monkeypatch.setitem(TOOL_DEFAULTS["corefinder"], "window_cds_max", 4)
        corefinder_stand_in.products = {"longseq__w1.gbk": "Polyketide", "longseq__w2.gbk": "Terpene", "longseq__w3.gbk": "Terpene"}
        bgcs = {
            "no_biosynthetic": self.bgc("B1", ["L_0005", "L_0006"]),
            "biosynthetic_one_window": self.bgc("B2", ["L_0004", "L_0005"]),
            "biosynthetic_in_the_next_window": self.bgc("B3", ["L_0003", "L_0004"]),
            "windows_differ": self.bgc("B4", ["L_0000", "L_0004"]),
            "windows_agree": self.bgc("B5", ["L_0004", "L_0007"]),
            "no_detector": self.bgc("B6", ["L_0001", "L_0005"], detected=False),
        }
        read_in_windows(tmp_path, 10, bgcs=list(bgcs.values()))
        return bgcs

    @staticmethod
    def entry(bgc):
        (prediction,) = [p for p in bgc.tool_predictions if p.tool_name == "CoreFinder"]
        return prediction

    def test_a_bgc_with_no_biosynthetic_gene_keeps_its_class_and_the_window_s_answer_is_evidence(self, read):
        from funsuite_bgc_np.consolidation.etl import CLASS_KEPT_NO_BIOSYNTHETIC_GENE

        bgc = read["no_biosynthetic"]
        entry = self.entry(bgc)
        assert bgc.consensus_class == "Other" and (entry.raw_class, entry.start, entry.end) == ("Terpene", 121, 210)
        assert entry.metadata["scope"] == "window" and entry.metadata["windows"] == [2] and entry.metadata["window_count"] == 3
        assert entry.metadata["class_replaced"] is False and entry.metadata["class_kept_as_evidence"] == CLASS_KEPT_NO_BIOSYNTHETIC_GENE
        assert entry.original_id == "longseq" and entry.metadata["sequence_id"] == "longseq"

    def test_the_class_is_the_one_of_the_window_holding_the_biosynthetic_gene(self, read):
        for name in ("biosynthetic_one_window", "biosynthetic_in_the_next_window"):
            bgc = read[name]
            entry = self.entry(bgc)
            # the BGC of the second has genes in windows 1 and 2, its biosynthetic gene is in window 2: that window's class and span
            assert bgc.consensus_class == "Terpene" and entry.metadata["class_replaced"] is True and entry.metadata["windows"] == [2], name
            assert (entry.raw_class, entry.start, entry.end) == ("Terpene", 121, 210) and "class_kept_as_evidence" not in entry.metadata, name

    def test_windows_that_hold_biosynthetic_genes_with_different_classes_name_no_class(self, read):
        bgc = read["windows_differ"]
        entry = self.entry(bgc)
        assert bgc.consensus_class == "Other" and entry.metadata["class_replaced"] is False and entry.metadata["windows"] == [1, 2]
        assert entry.raw_class == "Polyketide, Terpene" and (entry.start, entry.end) == (1, 210)
        assert entry.metadata["class_kept_as_evidence"] == (
            "the windows holding this BGC's biosynthetic genes answered different classes (window 1: Polyketide; window 2: Terpene)"
        )

    def test_windows_that_agree_name_the_class(self, read):
        bgc = read["windows_agree"]
        entry = self.entry(bgc)
        assert bgc.consensus_class == "Terpene" and entry.raw_class == "Terpene" and entry.metadata["windows"] == [2, 3] and (entry.start, entry.end) == (121, 300)

    def test_a_bgc_no_detector_called_keeps_the_windows_answers_as_evidence_only(self, read):
        from funsuite_bgc_np.consolidation.corefinder_evidence import COREFINDER_EVIDENCE_KEY

        bgc = read["no_detector"]
        record = bgc.metadata[COREFINDER_EVIDENCE_KEY]
        assert bgc.tool_predictions == [] and bgc.consensus_class == "Other"
        assert (record["original_id"], record["raw_class"], record["mapped_class"], record["start"], record["end"]) == ("longseq", "Polyketide, Terpene", "PKS, Terpene", 1, 210)

    def test_a_window_entry_casts_no_vote_on_the_locus_and_is_exported_with_its_scope(self, read):
        from funsuite_bgc_np.structure_routing import corefinder_votes

        assert corefinder_votes(read["windows_agree"].tool_predictions) == []
        assert TestTheSequencesClassIsNoVoteOnOneLocus.entry("Polyketide", "window") and corefinder_votes([TestTheSequencesClassIsNoVoteOnOneLocus.entry("Polyketide", "window")]) == []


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

    def test_every_protein_has_a_gene_annotation_and_corefinders_label_as_evidence(self, tmp_path, corefinder_stand_in):
        corefinder_stand_in.product = "Alkaloid"
        step, in_bgc, outside = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        report = annotate(step)
        genes = {gene.locus_tag: gene for gene in report.genes}
        assert set(genes) == {in_bgc, outside}
        assert genes[outside].bgc_ids == [] and genes[in_bgc].bgc_ids == [f"BGC_001_{step_record_id()}"]
        # BGC Annotate's tables hold CoreFinder's label of the gene no BGC lists, as evidence of its own, with no BGC
        with open(step.sample_dir / step_reports.bgc_annotate_evidence_table("context_ingest"), encoding="utf-8", newline="") as handle:
            rows = {row["locus_tag"]: row for row in csv.DictReader(handle, delimiter="\t") if row["feature_type"] == "corefinder_gene_role"}
        assert rows[outside]["feature_id"] == "biosynthetic-additional" and rows[outside]["bgc_ids"] == "" and rows[in_bgc]["feature_id"] == "biosynthetic"
        source = json.loads(rows[outside]["qualifiers"])["sources"][0]
        assert source["scope"] == "sequence" and source["evidence_only"] is True and source["bgc"] is None
        # the BGC's summary counts its own genes alone
        (bgc,) = report.bgcs
        assert bgc.locus_tags == [in_bgc]
        # a BGC a detector called has CoreFinder's product class of the sequence as a row of its own, whose source says whose answer it is
        (product_row,) = [row for row in bgc.context_rows.values() if row.feature_type == "corefinder_product_class"]
        source = product_row.qualifiers["sources"][0]
        assert (product_row.feature_id, source["corefinder_input"], source["scope"]) == ("Alkaloid", step_record_id(), "whole_sequence")
        assert "evidence_only" not in source  # a prediction of the BGC, not evidence only
        in_bgc_source = json.loads(rows[in_bgc]["qualifiers"])["sources"][0]
        assert in_bgc_source["scope"] == "whole_sequence" and in_bgc_source["corefinder_input"] == step_record_id()

    def test_the_whole_sequence_bgc_keeps_the_class_as_evidence_only_and_the_row_says_it_is_the_sequence_s(self, tmp_path, corefinder_stand_in):
        corefinder_stand_in.product = "Alkaloid"
        step = Step0(tmp_path)
        (bgc,) = consolidated(step).bgcs
        assert bgc.whole_sequence is not None and bgc.tool_predictions == [] and bgc.consensus_class == "Other"  # T611, unchanged
        (annotated,) = annotate(step).bgcs
        (row,) = [r for r in annotated.context_rows.values() if r.feature_type == "corefinder_product_class"]
        source = row.qualifiers["sources"][0]
        assert (row.feature_id, source["corefinder_input"], source["scope"], source["evidence_only"]) == ("Alkaloid", step_record_id(), "whole_sequence", True)

    def test_a_windowed_sequence_gives_one_class_row_per_window_and_says_so(self, tmp_path, corefinder_stand_in, monkeypatch):
        """T637 end to end: the two genes of the sample are two windows (cap 1); the whole-sequence BGC keeps both windows' classes as evidence only, a row each."""
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        monkeypatch.setitem(TOOL_DEFAULTS["corefinder"], "window_cds_max", 1)
        corefinder_stand_in.products = {f"{step_record_id()}__w1.gbk": "Terpene", f"{step_record_id()}__w2.gbk": "Alkaloid"}
        step = Step0(tmp_path)
        (bgc,) = consolidated(step).bgcs
        assert bgc.whole_sequence is not None and bgc.tool_predictions == [] and bgc.metadata[COREFINDER_EVIDENCE_KEY]["raw_class"] == "Terpene, Alkaloid"
        assert [path.name for path, _ in corefinder_stand_in.inputs] == [f"{step_record_id()}__w1.gbk", f"{step_record_id()}__w2.gbk"]
        (annotated,) = annotate(step).bgcs
        rows = [r for r in annotated.context_rows.values() if r.feature_type == "corefinder_product_class"]
        assert sorted(r.feature_id for r in rows) == ["Alkaloid", "Terpene"]
        assert {(r.qualifiers["sources"][0]["scope"], r.qualifiers["sources"][0]["evidence_only"]) for r in rows} == {("window", True)}

    def test_a_windowed_bgc_s_entry_is_exported_with_the_window_scope(self, tmp_path, corefinder_stand_in, monkeypatch):
        from funsuite_bgc_np.defaults import TOOL_DEFAULTS

        monkeypatch.setitem(TOOL_DEFAULTS["corefinder"], "window_cds_max", 1)
        corefinder_stand_in.products = {f"{step_record_id()}__w1.gbk": "Terpene"}
        step, in_bgc, _ = two_gene_sample(tmp_path)
        (bgc,) = consolidated(step, asked_tools=["fbgm"]).bgcs
        prediction = bgc.tool_predictions[1]
        assert prediction.metadata["scope"] == "window" and prediction.metadata["windows"] == [1] and bgc.genes[0].annotations["corefinder_window"] == 1
        record = SeqIO.read(step.sample_dir / "consolidated" / "fungi_bgc_consolidated.gbk", "genbank")
        (feature,) = [f for f in record.features if f.type == "cand_cluster" and f.qualifiers["tool_name"] == ["CoreFinder"]]
        assert feature.qualifiers["scope"] == ["window"] and feature.qualifiers["original_id"] == [step_record_id()]

    def test_the_report_counts_the_genes_of_the_bgcs_and_the_others_apart(self, tmp_path):
        step, _, _ = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        report = annotate(step)
        assert report.metadata["scope"]["genes_outside_bgcs"] == 1 and report.metadata["scope"]["genes_in_bgcs"] == 1
        summary = report.metadata["reconciliation"]
        assert summary["genes"] == 2
        assert (summary["scope"]["genes_in_bgcs"], summary["scope"]["genes_outside_bgcs"]) == (1, 1)
        assert sum(summary["scope"]["outside_bgcs"]["by_level"].values()) == 1 and "no BGC context" in summary["scope"]["note"]
        summary_of_ingest = report.metadata["annotator_summaries"]["context_ingest"]["sources"]["corefinder"]
        assert summary_of_ingest["scope"] == "sequence" and summary_of_ingest["genes_labelled_outside_bgcs"] == 1 and summary_of_ingest["genes_labelled"] == 2

    def test_a_skipped_corefinder_is_said_and_labels_nothing(self, tmp_path, monkeypatch):
        step, _, _ = two_gene_sample(tmp_path)
        skip_every_sequence(monkeypatch)
        consolidated(step, asked_tools=["fbgm"])
        report = annotate(step)
        assert set(gene.locus_tag for gene in report.genes) == {f"{step_record_id()}_g00010", f"{step_record_id()}_g00020"}
        ingest = report.metadata["annotator_summaries"]["context_ingest"]["sources"]["corefinder"]
        assert ingest["status"] == "skipped" and ingest["consolidation_run"]["scope"] == "sequence" and "CoreFinder is not run on it" in ingest["consolidation_run"]["reason"]
        assert ingest["genes_labelled"] == 0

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

    def test_the_consolidated_gff3_is_not_changed(self, tmp_path):
        step, _, outside = two_gene_sample(tmp_path)
        consolidated(step, asked_tools=["fbgm"])
        assert outside not in (step.sample_dir / "consolidated" / "fungi_bgc_consolidated.gff3").read_text(encoding="utf-8")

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
        assert any(row.feature_type == "corefinder_gene_role" and row.feature_id == "biosynthetic-additional" for row in rows)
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


class TestCoreFinderAlwaysRunsWithStep0OnEveryPath:
    """CLI, library, Snakemake and web job: with Gene Prediction CoreFinder is part of the run, verified before anything runs, and cannot be switched off."""

    def test_the_consolidate_command_refuses_skip_corefinder_with_from_gene_prediction(self, tmp_path):
        step = Step0(tmp_path)
        with pytest.raises(SystemExit) as caught:
            from funsuite_bgc_np.cli import main

            main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-corefinder", "--log-dir", str(tmp_path / "logs")])
        assert caught.value.code == 2

    def test_the_consolidate_command_verifies_corefinder_before_it_reads_anything(self, tmp_path, monkeypatch):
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
        assert asked and asked[0]["run_corefinder"] is True
        # without the flag the command is what it was: CoreFinder is verified only when asked for
        monkeypatch.setattr("funsuite_bgc_np.cli.required_tools_for_consolidation", spy)
        plain = Step0(tmp_path / "plain")
        asked.clear()
        main(["consolidate", str(plain.sample_dir), "--assembly", str(plain.genbank), "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs2")])
        assert asked and asked[0]["run_corefinder"] is False

    def test_discover_bgcs_refuses_to_skip_it_with_step_0(self, tmp_path):
        from funsuite_bgc_np import mining

        step = Step0(tmp_path)
        for options in ({"skip_corefinder": True}, {"run_corefinder": False}):
            with pytest.raises(ValueError, match="CoreFinder always runs with Gene Prediction"):
                mining.discover_bgcs([step.input_dir], output_dir=step.results, tools=["antismash"], from_gene_prediction=True, **options)

    def test_a_web_job_with_step_0_records_corefinder_as_always_on(self):
        from funsuite_bgc_np.server.gene_prediction_job import GenePredictionRequest

        base = dict(
            mining_tools=["antismash"], cpus=2, skip_corefinder=True, skip_bigscape=True, skip_mibig_blast=True, starfish_sketch_merge_bp=1000,
            icsbgc_skip_cassis=False, deeppk=False, chamois=False,
        )
        with_step = pipeline_runner.job_parameters(**base, gene_prediction=GenePredictionRequest(strategy="geneml"))
        assert with_step["bgc_mining"]["corefinder"] == {"run": True, "always_with_step_0": True, "scope": "sequence", "max_cds_per_input": MAX_CDS_PER_INPUT}
        assert pipeline_runner.job_parameters(**base)["bgc_mining"]["corefinder"] == {"run": False}

    def test_the_workflow_runs_it_with_step_0_and_refuses_to_skip_it(self):
        from test_config_step_keys import _parse_common, _refusal

        enabled = {"gene_prediction": {"enabled": True, "strategy": "geneml"}}
        assert _parse_common(enabled)["GENE_PREDICTION_ENABLED"] is True
        message = _refusal({**enabled, "consolidation": {"skip_corefinder": True}})
        assert "'consolidation.skip_corefinder' is true but Gene Prediction is enabled" in message and "CoreFinder always runs with Gene Prediction" in message
        # without Gene Prediction the key is the user's, as it always was; and Gene Prediction alone needs no antiSMASH region files for CoreFinder
        assert _parse_common({"consolidation": {"skip_corefinder": True}})["GENE_PREDICTION_ENABLED"] is False
        assert _parse_common({**enabled, "tools": {"bgc_mining": ["fbgm", "consolidate"]}})["GENE_PREDICTION_ENABLED"] is True

    def test_the_step_status_says_a_skipped_sequence_and_the_step_is_degraded_never_failed(self, tmp_path, monkeypatch):
        step, _, _ = two_gene_sample(tmp_path)
        skip_every_sequence(monkeypatch)
        report = consolidated(step, asked_tools=["fbgm"])
        assert report.step_status is not None and report.step_status.level == "degraded"
        tool = next(item for item in report.step_status.tools if item.tool == "corefinder")
        assert tool.state == "failed" and "no CDS feature with a derivable translation" in tool.reasons[0].reason


class TestTheSequencesClassIsNoVoteOnOneLocus:
    """Gate G6 of the structure routing reads CoreFinder's class as a vote on the locus: the class of a whole Gene Prediction sequence, which holds loci of other classes, is none."""

    @staticmethod
    def entry(raw_class: str, scope: str | None):
        from funsuite_bgc_np.consolidation.models import ToolEvidence

        return ToolEvidence(
            tool_name="CoreFinder", original_id="x", raw_class=raw_class, start=1, end=10, metadata={"scope": scope} if scope else {}
        )

    def test_a_whole_sequence_entry_votes_nothing_and_a_genome_input_s_entry_votes_as_it_did(self):
        from funsuite_bgc_np.structure_routing import conflicting_votes, corefinder_votes

        assert corefinder_votes([self.entry("Polyketide", COREFINDER_WHOLE_SEQUENCE_SCOPE)]) == []
        assert corefinder_votes([self.entry("Polyketide", None)]) == ["Polyketide"]
        assert corefinder_votes([self.entry("Polyketide", COREFINDER_WHOLE_SEQUENCE_SCOPE), self.entry("Terpene", None)]) == ["Terpene"]
        # the vote that would have sent an NRPS locus to REVIEW
        assert conflicting_votes(["Polyketide"], ["NRPS_MODULAR"]) == ["Polyketide"]

    def test_the_routing_inputs_of_a_step_0_bgc_carry_no_whole_sequence_vote(self, tmp_path, corefinder_stand_in):
        from funsuite_bgc_np.structure_routing import corefinder_votes

        corefinder_stand_in.product = "Terpene"
        step, _, _ = two_gene_sample(tmp_path)
        (bgc,) = consolidated(step, asked_tools=["fbgm"]).bgcs
        assert any(p.tool_name == "CoreFinder" for p in bgc.tool_predictions) and corefinder_votes(bgc.tool_predictions) == []


class TestOneRuleNamesTheClassForBothRuns:
    @staticmethod
    def bgc(consensus_class: str = "Other", **metadata):
        from funsuite_bgc_np.consolidation.models import ConsolidatedBGC, MobilomeContext

        return ConsolidatedBGC(
            consolidated_id="BGC_001_x", scaffold="x", consensus_class=consensus_class, consensus_tier="Low", max_start=1, max_end=500,
            mobilome=MobilomeContext(), metadata=metadata,
        )

    def test_a_class_replaces_other_and_never_a_class_a_detector_named(self):
        from funsuite_bgc_np.consolidation.etl import corefinder_names_the_class

        assert corefinder_names_the_class(bgc := self.bgc(), "Terpene") and bgc.consensus_class == "Terpene"
        assert not corefinder_names_the_class(bgc := self.bgc("PKS"), "Terpene") and bgc.consensus_class == "PKS"
        for product in ("Other", "other", ""):
            assert not corefinder_names_the_class(bgc := self.bgc(), product) and bgc.consensus_class == "Other"

    def test_a_part_of_a_split_bgc_keeps_its_class_basis_true_and_says_whose_answer_it_took(self):
        from funsuite_bgc_np.consolidation.etl import corefinder_names_the_class

        part = self.bgc(class_basis={"method": "funsuite-heuristic:anchor-classes", "anchors": {"g1": ["TERPENE_SYNTHASE"]}})
        assert corefinder_names_the_class(part, "Terpene", {"corefinder_scope": COREFINDER_WHOLE_SEQUENCE_SCOPE, "corefinder_sequence": "x"})
        assert part.metadata["class_basis"] == {
            "method": "funsuite-heuristic:anchor-classes", "anchors": {"g1": ["TERPENE_SYNTHASE"]}, "anchor_class": "Other", "replaced_by": "CoreFinder",
            "corefinder_scope": "whole_sequence", "corefinder_sequence": "x",
        }
        whole = self.bgc()  # a BGC that is no part has no class_basis and gets none
        corefinder_names_the_class(whole, "Terpene")
        assert "class_basis" not in whole.metadata


class TestCoreFinderNamesTheClassOnlyWithABiosyntheticGene:
    """T642 (the user's decision of 2026-11-01, D1 = B "Only with a biosynthetic gene"): CoreFinder's input is the whole sequence, larger than the BGC, so its class
    names a BGC's class only when it labelled at least one gene of that BGC exactly ``biosynthetic``; otherwise the answer is evidence and the BGC keeps its detectors' class."""

    @pytest.fixture(autouse=True)
    def _fbgm_call_stays_a_bgc(self, monkeypatch):
        """The detector BGC of these tests is a lone f-BGM call with no core enzyme, which T641 keeps as evidence on a Gene Prediction input; its rule is switched off so the
        call stays the detector BGC whose class T642's rule decides."""
        monkeypatch.setitem(TOOL_DEFAULTS["fbgm_step0_evidence_only"], "enabled", False)

    @staticmethod
    def one_gene_bgc(tmp_path, corefinder_stand_in, label: str, product: str = "Terpene"):
        """The BGC f-BGM calls over the first gene of the Gene Prediction sample, its detectors saying ``Other``; CoreFinder labels that gene ``label``."""
        corefinder_stand_in.product = product
        corefinder_stand_in.labels = {f"{step_record_id()}_g00010": label}
        step = Step0(tmp_path)
        write_fbgm_call(step, labels=())
        (bgc,) = consolidated(step, asked_tools=["fbgm"]).bgcs
        return bgc, step

    @pytest.mark.parametrize("label", ["other", "biosynthetic-additional"])
    def test_a_gene_not_labelled_biosynthetic_keeps_other_and_the_answer_stays_evidence(self, tmp_path, corefinder_stand_in, label):
        bgc, step = self.one_gene_bgc(tmp_path, corefinder_stand_in, label)
        assert bgc.consensus_class == "Other"
        (prediction,) = [p for p in bgc.tool_predictions if p.tool_name == "CoreFinder"]
        sequence_length = len(SeqIO.read(step.genbank, "genbank").seq)
        # the answer is recorded with its scope and span (the sequence's), it names nothing, and says why
        assert (prediction.raw_class, prediction.start, prediction.end) == ("Terpene", 1, sequence_length)
        assert prediction.metadata["scope"] == COREFINDER_WHOLE_SEQUENCE_SCOPE and prediction.metadata["class_replaced"] is False
        assert prediction.metadata["class_kept_as_evidence"] == CLASS_KEPT_NO_BIOSYNTHETIC_GENE
        assert prediction.metadata["core_genes"] == []

    def test_a_gene_labelled_biosynthetic_names_the_class_and_has_no_reason_to_keep_it(self, tmp_path, corefinder_stand_in):
        bgc, _ = self.one_gene_bgc(tmp_path, corefinder_stand_in, "biosynthetic")
        assert bgc.consensus_class == "Terpene"
        (prediction,) = [p for p in bgc.tool_predictions if p.tool_name == "CoreFinder"]
        assert prediction.metadata["class_replaced"] is True and "class_kept_as_evidence" not in prediction.metadata

    def test_a_cluster_scope_run_still_names_the_class_whatever_its_genes_are_labelled(self):
        """A genome input's CoreFinder input is the cluster itself: decision 5 of T614 is unchanged there."""
        from funsuite_bgc_np.consolidation.models import ConsolidatedBGC, GeneFeature, MobilomeContext, ToolEvidence

        bgc = ConsolidatedBGC(
            consolidated_id="B1", scaffold="s", consensus_class="Other", consensus_tier="Low", max_start=1, max_end=500, mobilome=MobilomeContext(),
            genes=[GeneFeature(locus_tag="g1", start=1, end=300, strand=1)],
            tool_predictions=[ToolEvidence(tool_name="f-BGM", original_id="f1", raw_class="Other", start=1, end=500)],
        )
        report = ConsolidatedSampleReport(sample_id="S", created_at="now", bgcs=[bgc])
        regions = {"regions": {"B1": {"product": "Polyketide", "genes": [{"locus_tag": "g1", "gene_function": "other"}]}}}
        assert ConsolidationEngine().integrate_corefinder_results(report, regions) == 1
        assert bgc.consensus_class == "PKS" and "class_kept_as_evidence" not in bgc.tool_predictions[-1].metadata
