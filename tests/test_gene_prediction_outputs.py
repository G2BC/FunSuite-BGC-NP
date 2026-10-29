"""Step 0 · Gene Prediction: the files of the step and its report (T551, ``docs/gene_prediction.md`` §6-§7).

The GenBank is the input record with the genes added (its ``source`` feature, structured comment and sequence kept), the GFF3 gives the ``CDS``
lines of one protein one ``ID`` and no ``Name``, the proteins carry FunSuite's sequence key, the rejections go to a table with the rule and the value,
and ``finish_step`` builds the report, closes it last and removes the files of an earlier run. Decision 34: nothing but identity, the translation
and the prediction's provenance is written.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sys
from pathlib import Path

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.consolidation.genome_io import (
    derive_cds_translation,
    feature_has_translation,
    feature_is_pseudo,
)
from funsuite_bgc_np.consolidation.models import GenePredictionMember, GenePredictionReport, GenePredictorRun
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction import gate as gate_module
from funsuite_bgc_np.gene_prediction.gate import apply_gate
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.locus_tags import assign_locus_tags
from funsuite_bgc_np.gene_prediction.outputs import (
    PROTEIN_LINE_WIDTH,
    REJECTED_COLUMNS,
    gene_features,
    gff3_lines,
    output_files,
    protein_fasta,
)
from funsuite_bgc_np.gene_prediction.step import finish_step, predicted_gene

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_gate_testkit import SEQID, Genome, coding, intron, orf  # noqa: E402

LABELS = {"geneml": "geneML", "tiberius": "Tiberius"}
NO_FUNCTION_QUALIFIERS = {"note", "product", "gene", "function", "EC_number", "db_xref", "pseudo", "pseudogene", "protein_id", "exception"}


def make_genome():
    """A 9 kb sequence with five intact genes (plus and minus strand, one and two exons), a gene cut at the sequence's start and a bad one."""
    genome = Genome(9000)
    cds = orf(80)
    placed = {
        "plus1": genome.gene(1, "GC" + orf(60, seed=2), first_phase=2, gene_id="P0"),  # 5' partial (the sequence's start), phase 2
        "plus2": genome.gene(900, cds, exons=[120, len(cds) - 120], introns=[intron(50)], gene_id="P1"),
        "minus1": genome.gene(2000, orf(70, seed=4), strand=-1, gene_id="M1"),
        "minus2": genome.gene(3000, cds, exons=[90, 50, len(cds) - 140], introns=[intron(40, "GC", "AG"), intron(30, "AT", "AC")], strand=-1, gene_id="M2"),
        "plus3": genome.gene(5000, "ATG" + coding(10) + "ANG" + coding(10) + "TAA", gene_id="P3"),  # an ambiguity code
        "end": genome.gene(9000 - len(orf(40, stop="")) + 1, orf(40, stop=""), gene_id="P4"),  # no stop codon and the sequence ends: 3' partial
        "bad": genome.gene(6000, "ATG" + coding(20) + "TGA" + coding(20) + "TAA", gene_id="B1"),
    }
    return genome, placed


def write_inputs(directory: Path, genome: Genome, *, fmt: str = "genbank", record_id: str = SEQID) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    if fmt == "fasta":
        path = directory / f"{record_id}.fasta"
        path.write_text(f">{record_id} a synthetic Starship-like record\n{genome.sequence}\n", encoding="utf-8")
        return path
    record = SeqRecord(
        Seq(genome.sequence), id=record_id, name=record_id, description="Synthetic Starship-like record, no real data",
        annotations={
            "molecule_type": "DNA", "topology": "linear", "organism": "synthetic construct", "source": "synthetic construct",
            "taxonomy": ["other sequences", "artificial sequences"], "data_file_division": "SYN", "date": "29-OCT-2026",
            "structured_comment": {"Starbase-Export-Data": {"Starbase_version": "0.4.0-pre", "Element_ID": record_id}},
        },
    )
    record.features.append(
        SeqFeature(
            FeatureLocation(0, len(genome.sequence), strand=1),
            type="source",
            qualifiers={"organism": ["synthetic construct"], "mol_type": ["genomic DNA"], "db_xref": ["taxon:32630"]},
        )
    )
    path = directory / f"{record_id}.gbk"
    SeqIO.write([record], str(path), "genbank")
    return path


def run_step(tmp_path: Path, *, fmt: str = "genbank", record_id: str = SEQID):
    genome, placed = make_genome()
    source = write_inputs(tmp_path / "in", genome, fmt=fmt, record_id=record_id)
    guard = check_single_sequence_input(source, TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"])
    assert guard.accepted, guard.messages()
    candidates = [item.candidate for item in placed.values()]
    run = GenePredictorRun(tool="geneml", label="geneML", role="predictor", state="answered", required=True, method="upstream:geneml@1.3.2", version="1.3.2", genes_called=len(placed))
    outcome = finish_step(
        guard, tmp_path / "out", sample_id="Sample1", strategy="geneml",
        members=[GenePredictionMember(tool="geneml", label="geneML", role="predictor", installed=True, run=True)],
        runs=[run], candidates=candidates, labels=LABELS,
    )
    return genome, placed, guard, outcome


class TestTheGenBank:
    def test_it_is_the_input_record_with_the_genes_added(self, tmp_path):
        genome, _, guard, outcome = run_step(tmp_path)
        before = SeqIO.read(str(guard.sequence_file), "genbank")
        after = SeqIO.read(str(outcome.files["genbank"]), "genbank")
        assert (after.id, after.name, str(after.seq).upper(), after.description) == (before.id, before.name, genome.sequence, before.description)
        assert after.annotations["structured_comment"] == before.annotations["structured_comment"]
        assert (after.annotations["organism"], after.annotations["taxonomy"], after.annotations["date"]) == (
            before.annotations["organism"], before.annotations["taxonomy"], before.annotations["date"]
        )
        source = [f for f in after.features if f.type == "source"]
        assert len(source) == 1 and source[0].qualifiers == before.features[0].qualifiers and str(source[0].location) == str(before.features[0].location)

    def test_each_kept_gene_is_a_gene_an_mrna_and_a_cds_with_one_locus_tag(self, tmp_path):
        _, _, _, outcome = run_step(tmp_path)
        record = SeqIO.read(str(outcome.files["genbank"]), "genbank")
        genes = [f for f in record.features if f.type == "gene"]
        assert [f.type for f in record.features if f.type != "source"] == ["gene", "mRNA", "CDS"] * len(genes) and len(genes) == len(outcome.tagged) == 6
        for (tag, _), gene in zip(outcome.tagged, genes, strict=True):
            assert gene.qualifiers == {"locus_tag": [tag]}
        for feature in record.features:
            if feature.type in ("mRNA", "CDS"):
                assert feature.qualifiers["locus_tag"][0].startswith(f"{SEQID}_g")

    def test_the_cds_has_the_identity_the_translation_and_the_provenance_and_nothing_functional(self, tmp_path):
        _, _, _, outcome = run_step(tmp_path)
        record = SeqIO.read(str(outcome.files["genbank"]), "genbank")
        cds = [f for f in record.features if f.type == "CDS"]
        for feature in cds:
            assert set(feature.qualifiers) == {"locus_tag", "codon_start", "transl_table", "inference", "translation"}
            assert feature.qualifiers["transl_table"] == ["1"] and feature.qualifiers["inference"][0].startswith("ab initio prediction:geneML:1.3.2")
            assert not NO_FUNCTION_QUALIFIERS & set(feature.qualifiers) and not feature_is_pseudo(feature)
            assert feature_has_translation(feature) and "*" not in feature.qualifiers["translation"][0]
        for feature in record.features:
            if feature.type in ("gene", "mRNA"):
                assert set(feature.qualifiers) == {"locus_tag"}

    def test_every_translation_is_the_protein_the_later_steps_derive_from_the_location(self, tmp_path):
        _, _, _, outcome = run_step(tmp_path)
        record = SeqIO.read(str(outcome.files["genbank"]), "genbank")
        for feature in (f for f in record.features if f.type == "CDS"):
            derived, reason = derive_cds_translation(feature, record.seq)
            assert reason is None and derived == feature.qualifiers["translation"][0], feature.qualifiers["locus_tag"]

    def test_a_model_cut_by_the_sequences_end_has_the_partial_marks_and_a_codon_start(self, tmp_path):
        _, _, _, outcome = run_step(tmp_path)
        text = outcome.files["genbank"].read_text(encoding="utf-8")
        record = SeqIO.read(str(outcome.files["genbank"]), "genbank")
        first = next(f for f in record.features if f.type == "CDS")
        assert str(first.location).startswith("[<0:") and first.qualifiers["codon_start"] == ["3"]
        last = [f for f in record.features if f.type == "CDS"][-1]
        assert str(last.location).endswith(">9000](+)") and last.qualifiers["codon_start"] == ["1"]
        assert "CDS             <1..188" in text and "CDS             8878..>9000" in text

    def test_a_fasta_input_gives_a_record_made_from_the_fasta_alone(self, tmp_path):
        genome, _, guard, outcome = run_step(tmp_path, fmt="fasta")
        record = SeqIO.read(str(outcome.files["genbank"]), "genbank")
        assert record.id == SEQID and str(record.seq).upper() == genome.sequence and record.description.rstrip(".") == "a synthetic Starship-like record"
        assert record.annotations["molecule_type"] == "DNA" and record.annotations["topology"] == "linear"
        assert not [f for f in record.features if f.type == "source"]  # nothing is invented
        assert len([f for f in record.features if f.type == "CDS"]) == 6 and guard.file_format == "fasta"

    def test_a_record_id_longer_than_a_locus_name_is_still_written_and_read_back(self, tmp_path):
        _, _, _, outcome = run_step(tmp_path, fmt="fasta", record_id="Af293_chr1_200001_260000")
        assert SeqIO.read(str(outcome.files["genbank"]), "genbank").id == "Af293_chr1_200001_260000"

    def test_the_text_is_written_by_the_one_writer_and_has_no_note(self, tmp_path):
        _, _, _, outcome = run_step(tmp_path)
        text = outcome.files["genbank"].read_text(encoding="utf-8")
        for forbidden in ("/note", "/product", "/pseudo", "translation unavailable", "/EC_number", "/function", "/gene="):
            assert forbidden not in text


class TestTheGff3:
    def test_the_header_and_the_columns(self, tmp_path):
        _, _, _, outcome = run_step(tmp_path)
        lines = outcome.files["gff3"].read_text(encoding="utf-8").splitlines()
        assert lines[:2] == ["##gff-version 3", f"##sequence-region {SEQID} 1 9000"]
        for line in lines[2:]:
            columns = line.split("\t")
            assert len(columns) == 9 and columns[0] == SEQID and columns[1] == "FunSuite-GenePrediction" and columns[2] in ("gene", "mRNA", "CDS")
            assert columns[5] == "." and columns[6] in "+-" and (columns[7] == "." if columns[2] != "CDS" else columns[7] in "012")

    def test_the_cds_lines_of_one_protein_share_one_id_and_no_name_is_written(self, tmp_path):
        _, _, _, outcome = run_step(tmp_path)
        rows = [line.split("\t") for line in outcome.files["gff3"].read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
        for tag, _ in outcome.tagged:
            cds = [r for r in rows if r[2] == "CDS" and f"locus_tag={tag};" in r[8] + ";"]
            ids = {dict(item.split("=", 1) for item in r[8].split(";"))["ID"] for r in cds}
            assert ids == {f"{tag}_CDS"}
            assert {dict(item.split("=", 1) for item in r[8].split(";"))["Parent"] for r in cds} == {f"{tag}_mRNA"}
        assert not any("Name=" in r[8] for r in rows)
        ids = [dict(item.split("=", 1) for item in r[8].split(";"))["ID"] for r in rows if r[2] != "CDS"]
        assert len(ids) == len(set(ids))

    def test_the_phase_is_the_gff3_phase_in_transcript_order(self, tmp_path):
        genome, placed = make_genome()
        guard = check_single_sequence_input(write_inputs(tmp_path, genome), 1_192_580)
        result = apply_gate([placed["minus2"].candidate], genome.sequence)
        (tag, model), = assign_locus_tags(result.kept, SEQID)
        cds = [line.split("\t") for line in gff3_lines(tag, model, SEQID, labels=LABELS) if "\tCDS\t" in line]
        # a minus-strand gene: the lines are ascending, the phase of each part is counted from that part's 5' end (its high coordinate)
        assert [(int(r[3]), int(r[4]), int(r[7])) for r in cds] == [
            (segment.start, segment.end, segment.phase) for segment in placed["minus2"].candidate.segments
        ] and guard.accepted

    def test_a_partial_model_has_ncbis_partial_attributes_on_the_genomic_side_that_is_cut(self, tmp_path):
        _, _, _, outcome = run_step(tmp_path)
        rows = [line.split("\t") for line in outcome.files["gff3"].read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
        first_gene = next(r for r in rows if r[2] == "gene")
        assert "partial=true" in first_gene[8] and "start_range=.,1" in first_gene[8] and "end_range" not in first_gene[8]
        last_gene = [r for r in rows if r[2] == "gene"][-1]
        assert "partial=true" in last_gene[8] and f"end_range={last_gene[4]},." in last_gene[8] and "start_range" not in last_gene[8]
        middle = [r for r in rows if r[2] == "gene"][2]
        assert "partial" not in middle[8]

    def test_the_provenance_is_an_attribute_of_the_cds_and_values_are_percent_encoded(self, tmp_path):
        _, placed = make_genome()
        result = apply_gate([placed["plus2"].candidate], make_genome()[0].sequence)
        (tag, model), = assign_locus_tags(result.kept, "a,b;c=d")
        lines = gff3_lines(tag, model, "a,b;c=d", labels=LABELS)
        assert lines[0].startswith("a%2Cb%3Bc%3Dd\t") and "ID=a_b_c_d_g00010;" in lines[0]
        assert "inference=ab initio prediction:geneML:1.3.2" in lines[2]


class TestTheProteinsAndTheRejections:
    def test_the_headers_carry_the_sequence_key_and_the_sequence_has_no_stop(self, tmp_path):
        _, _, _, outcome = run_step(tmp_path)
        records = list(SeqIO.parse(str(outcome.files["proteins"]), "fasta"))
        assert [r.id for r in records] == [tag for tag, _ in outcome.tagged]
        for record, (tag, model) in zip(records, outcome.tagged, strict=True):
            assert record.description == f"{tag} seq_key={sequence_key(model.protein)}" and str(record.seq) == model.protein and "*" not in record.seq
        assert max(len(line) for line in outcome.files["proteins"].read_text().splitlines() if not line.startswith(">")) <= PROTEIN_LINE_WIDTH

    def test_the_key_in_the_report_is_the_key_in_the_header(self, tmp_path):
        _, _, _, outcome = run_step(tmp_path)
        headers = {r.id: r.description.split("seq_key=")[1] for r in SeqIO.parse(str(outcome.files["proteins"]), "fasta")}
        assert {gene.locus_tag: gene.protein_key for gene in outcome.report.genes} == headers

    def test_one_fasta_record(self):
        class Model:
            protein = "M" * 130
            protein_key = "0" * 64

        assert protein_fasta("T_g00010", Model()).splitlines() == [">T_g00010 seq_key=" + "0" * 64, "M" * 60, "M" * 60, "M" * 10]  # type: ignore[arg-type]

    def test_the_rejections_table_has_the_rule_the_value_and_the_coordinates(self, tmp_path):
        _, placed, _, outcome = run_step(tmp_path)
        rows = list(csv.reader(io.StringIO(outcome.files["rejected"].read_text(encoding="utf-8")), delimiter="\t"))
        assert tuple(rows[0]) == REJECTED_COLUMNS
        (row,) = rows[1:]
        bad = placed["bad"].candidate
        assert row[:6] == ["geneml", bad.candidate_id, str(bad.start), str(bad.end), "+", "internal_stop"] and row[6].startswith("residue 22") and "pseudogene" in row[7]

    def test_the_table_is_written_even_when_nothing_is_rejected(self, tmp_path):
        genome = Genome()
        candidate = genome.gene(100, orf(40)).candidate
        source = write_inputs(tmp_path / "in", genome)
        guard = check_single_sequence_input(source, 1_192_580)
        outcome = finish_step(
            guard, tmp_path / "out", sample_id="S", strategy="geneml",
            members=[GenePredictionMember(tool="geneml", label="geneML", role="predictor", installed=True, run=True)],
            runs=[GenePredictorRun(tool="geneml", label="geneML", role="predictor", state="answered", required=True, genes_called=1)],
            candidates=[candidate], labels=LABELS,
        )
        assert len(outcome.tagged) == 1 and outcome.files["rejected"].read_text(encoding="utf-8").splitlines() == ["\t".join(REJECTED_COLUMNS)]


class TestTheReport:
    def test_it_is_a_valid_report_that_names_the_input_the_policy_the_genes_and_what_was_rejected(self, tmp_path):
        _, _, guard, outcome = run_step(tmp_path)
        report = GenePredictionReport.model_validate_json(outcome.files["report"].read_text(encoding="utf-8"))
        assert report == outcome.report
        assert (report.sample_id, report.strategy, report.policy_version) == ("Sample1", "geneml", TOOL_DEFAULTS["gene_prediction"]["policy_version"])
        assert report.input.record_id == SEQID and report.input.sequence_sha256 == guard.sequence_sha256 and report.max_sequence_bp_used == 1_192_580
        assert [g.locus_tag for g in report.genes] == [f"{SEQID}_g{n:05d}" for n in range(10, 70, 10)]
        assert [(r.rule, r.candidate_id) for r in report.rejected] == [("internal_stop", "B1_t1")]
        assert report.step_status is not None and report.step_status.level == "complete" and report.flags == []

    def test_the_genes_carry_their_span_segments_phases_partial_ends_flags_and_source(self, tmp_path):
        _, placed, _, outcome = run_step(tmp_path)
        first, *_, last = outcome.report.genes
        assert (first.start, first.codon_start, first.partial_5, first.flags) == (1, 3, True, ["boundary_partial"])
        assert (last.end, last.partial_3, last.flags) == (9000, True, ["boundary_partial"])
        two_exon = next(g for g in outcome.report.genes if len(g.segments) == 2)
        assert [(s.start, s.end, s.phase) for s in two_exon.segments] == [(s.start, s.end, s.phase) for s in placed["plus2"].candidate.segments]
        ambiguous = next(g for g in outcome.report.genes if "ambiguous_residues" in g.flags)
        assert ambiguous.sources[0].tool == "geneml" and ambiguous.sources[0].method == "upstream:geneml@1.3.2" and ambiguous.support.predictors_agreeing == 1
        assert ambiguous.support.protein_alignments_intact is None  # a count the step did not make is not recorded as 0

    def test_a_gene_of_the_report_is_the_one_the_writers_wrote(self, tmp_path):
        _, _, _, outcome = run_step(tmp_path)
        assert outcome.report.genes == [predicted_gene(tag, model) for tag, model in outcome.tagged]

    def test_the_metadata_records_the_gate_the_locus_tags_and_the_checksum_of_each_file(self, tmp_path):
        _, _, _, outcome = run_step(tmp_path)
        meta = outcome.report.metadata
        assert meta["gate"]["kept"] == 6 and meta["gate"]["rejected_by_rule"] == {"internal_stop": 1} and meta["gate"]["parameters"]["min_intron_nt"] == 20
        assert meta["gate"]["boundary_partial"] == 2 and meta["gate"]["ambiguous_residues"] == 1
        assert meta["locus_tags"]["scheme"] == f"{SEQID}_g<NNNNN>" and meta["locus_tags"]["keep_dots"] is True and meta["locus_tags"]["ordered_by"] == "start position"
        for role, record in meta["outputs"].items():
            assert hashlib.sha256(outcome.files[role].read_bytes()).hexdigest() == record["sha256"] and record["file"] == outcome.files[role].name
        assert set(meta["outputs"]) == {"genbank", "gff3", "proteins", "rejected"}  # the report cannot hold its own checksum

    def test_zero_kept_genes_is_a_result_flagged_and_the_files_are_written(self, tmp_path):
        genome = Genome()
        guard = check_single_sequence_input(write_inputs(tmp_path / "in", genome), 1_192_580)
        outcome = finish_step(
            guard, tmp_path / "out", sample_id="S", strategy="geneml",
            members=[GenePredictionMember(tool="geneml", label="geneML", role="predictor", installed=True, run=True)],
            runs=[GenePredictorRun(tool="geneml", label="geneML", role="predictor", state="answered", required=True, genes_called=0)],
            candidates=[], labels=LABELS,
        )
        assert outcome.report.flags == ["no_gene_predicted"] and outcome.report.step_status.level == "complete"
        record = SeqIO.read(str(outcome.files["genbank"]), "genbank")
        assert [f.type for f in record.features] == ["source"] and outcome.files["proteins"].read_text() == ""
        assert outcome.files["gff3"].read_text().splitlines()[0] == "##gff-version 3"

    def test_a_step_in_which_the_predictor_failed_writes_the_report_and_no_gene_file_and_removes_the_old_ones(self, tmp_path):
        genome, placed, guard, outcome = run_step(tmp_path)
        assert outcome.files["genbank"].is_file()
        failed_run = GenePredictorRun(
            tool="geneml", label="geneML", role="predictor", state="failed", required=True,
            reasons=[{"reason": "geneML exited with status 2", "count": 1}],  # type: ignore[list-item]
        )
        again = finish_step(
            guard, tmp_path / "out", sample_id="Sample1", strategy="geneml",
            members=[GenePredictionMember(tool="geneml", label="geneML", role="predictor", installed=True, run=True)],
            runs=[failed_run], candidates=[], labels=LABELS,
        )
        assert again.failed and again.report.step_status.level == "failed" and again.report.flags == []
        files = output_files(tmp_path / "out", "Sample1")
        assert files["report"].is_file() and not any(files[role].exists() for role in ("genbank", "gff3", "proteins", "rejected"))
        assert json.loads(files["report"].read_text())["step_status"]["level"] == "failed"

    def test_a_refused_input_is_never_gated(self, tmp_path):
        guard = check_single_sequence_input(tmp_path / "nowhere.fasta", 1_192_580)
        with pytest.raises(ValueError, match="accepted"):
            finish_step(guard, tmp_path / "out", sample_id="S", strategy="geneml", members=[], runs=[], candidates=[], labels=LABELS)

    def test_two_runs_write_identical_files(self, tmp_path):
        _, _, _, first = run_step(tmp_path / "a")
        _, _, _, second = run_step(tmp_path / "b")
        for role in ("genbank", "gff3", "proteins", "rejected"):
            assert first.files[role].read_bytes() == second.files[role].read_bytes(), role


class TestFeatures:
    def test_the_gene_features_have_no_qualifier_beyond_identity(self):
        genome, placed = make_genome()
        result = apply_gate([placed["minus1"].candidate], genome.sequence)
        (tag, model), = assign_locus_tags(result.kept, SEQID)
        gene, mrna, cds = gene_features(tag, model, labels=LABELS, transl_table=1)
        assert (gene.type, mrna.type, cds.type) == ("gene", "mRNA", "CDS")
        assert gene.qualifiers == mrna.qualifiers == {"locus_tag": [tag]}
        assert list(cds.qualifiers) == ["locus_tag", "codon_start", "transl_table", "inference", "translation"]
        assert cds.location.strand == -1 and str(cds.location) == str(mrna.location)

    def test_the_rule_ids_in_a_rejection_table_are_the_gates(self):
        assert "internal_stop" in gate_module.GATE_RULES
