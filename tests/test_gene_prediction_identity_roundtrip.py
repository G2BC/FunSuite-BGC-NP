"""Step 0 · Gene Prediction: the identity of a predicted gene survives FunSuite's own readers on both routes (T551, decision 34).

BGC Mining reads Step 0's genes from the GenBank (``extract_gene_identity`` and ``load_or_synthesize_genome_records`` on a GenBank) or from the
input FASTA and the GFF3 (``read_gff3_gene_models`` and ``create_records_from_fasta_gff``). "The same" means the locus tag, the coordinates, the
strand, the CDS segments and the translation; no ``translation unavailable`` note, no ``/pseudo`` and no transcript with more than one ID may appear.
The synthetic genes cover both strands, one to three exons, a model cut at each end of the sequence and an ambiguity code; the real fragment of *A.
fumigatus* Af293 (60 kb, the recorded CDS structures of geneML and Tiberius in ``fixtures/gene_prediction/real/``) runs through the same check.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import pytest
from Bio import SeqIO

from funsuite_bgc_np.consolidation.genome_io import (
    TRANSLATION_UNAVAILABLE_NOTE,
    GenomeSources,
    create_records_from_fasta_gff,
    derive_cds_translation,
    extract_gene_identity,
    feature_is_pseudo,
    load_or_synthesize_genome_records,
    read_gff3_gene_models,
)
from funsuite_bgc_np.consolidation.models import GenePredictionMember, GenePredictorRun
from funsuite_bgc_np.gene_prediction.candidates import CandidateSegment, GeneCandidate
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.step import StepOutcome, finish_step

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_gate_testkit import SEQID, Genome  # noqa: E402
from test_gene_prediction_outputs import LABELS, make_genome, write_inputs  # noqa: E402

REAL = Path(__file__).resolve().parent / "fixtures" / "gene_prediction" / "real"


def genes_of(records, record_id: str) -> dict[str, tuple]:
    """``locus tag -> (start, end, strand, ascending segments, translation)`` of the CDS of a record, read the way the pipeline reads them."""
    record = records[record_id]
    by_tag_gene = {f.qualifiers["locus_tag"][0]: f for f in record.features if f.type == "gene"}
    found: dict[str, tuple] = {}
    for feature in record.features:
        if feature.type != "CDS":
            continue
        assert not feature_is_pseudo(feature), feature.qualifiers
        assert not any(str(note).startswith(TRANSLATION_UNAVAILABLE_NOTE) for note in feature.qualifiers.get("note", [])), feature.qualifiers
        identity = extract_gene_identity(feature, by_tag_gene.get(feature.qualifiers["locus_tag"][0]))
        translation, reason = derive_cds_translation(feature, record.seq)
        assert reason is None and translation is not None, (identity["locus_tag"], reason)
        if "translation" in feature.qualifiers:
            assert feature.qualifiers["translation"][0] == translation
        segments = tuple(sorted((int(part.start) + 1, int(part.end)) for part in feature.location.parts))
        assert identity["locus_tag"] not in found, "one CDS for a locus tag"
        found[identity["locus_tag"]] = (identity["start"], identity["end"], identity["strand"], segments, translation)
    return found


def both_routes(outcome: StepOutcome, source_fasta: Path, record_id: str) -> tuple[dict, dict]:
    """The genes of the GenBank the step wrote, and those of the input FASTA with the GFF3 the step wrote."""
    gbk_records, _, synthesized = load_or_synthesize_genome_records(GenomeSources(sample_name="s", gbk_path=outcome.files["genbank"]))
    assert not synthesized
    gff_records = create_records_from_fasta_gff(source_fasta, outcome.files["gff3"])
    models = read_gff3_gene_models(outcome.files["gff3"])
    assert models.transcripts_with_several_cds() == []  # no "more than one ID" note
    return genes_of(gbk_records, record_id), genes_of(gff_records, record_id)


def expected(outcome: StepOutcome) -> dict[str, tuple]:
    return {
        tag: (model.start, model.end, model.strand, model.segments, model.protein)
        for tag, model in outcome.tagged
    }


def fasta_of(directory: Path, sequence: str, record_id: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "route.fasta"
    path.write_text(f">{record_id}\n{sequence}\n", encoding="utf-8")
    return path


def step(tmp_path: Path, genome: Genome, candidates, *, fmt: str = "genbank", record_id: str = SEQID) -> StepOutcome:
    guard = check_single_sequence_input(write_inputs(tmp_path / "in", genome, fmt=fmt, record_id=record_id), 1_192_580)
    assert guard.accepted, guard.messages()
    return finish_step(
        guard, tmp_path / "out", sample_id="Sample", strategy="geneml",
        members=[GenePredictionMember(tool="geneml", label="geneML", role="predictor", installed=True, run=True)],
        runs=[GenePredictorRun(tool="geneml", label="geneML", role="predictor", state="answered", required=True, genes_called=len(candidates))],
        candidates=candidates, labels=LABELS,
    )


class TestTheSyntheticGenes:
    @pytest.mark.parametrize("fmt", ["genbank", "fasta"])
    def test_both_routes_read_the_same_genes_as_the_step_kept(self, tmp_path, fmt):
        genome, placed = make_genome()
        outcome = step(tmp_path, genome, [item.candidate for item in placed.values()], fmt=fmt)
        assert len(outcome.tagged) == 6
        by_genbank, by_gff3 = both_routes(outcome, fasta_of(tmp_path / "route", genome.sequence, SEQID), SEQID)
        assert by_genbank == by_gff3 == expected(outcome)

    def test_the_translations_are_the_proteins_of_the_faa_and_the_report(self, tmp_path):
        genome, placed = make_genome()
        outcome = step(tmp_path, genome, [item.candidate for item in placed.values()])
        by_genbank, _ = both_routes(outcome, fasta_of(tmp_path / "route", genome.sequence, SEQID), SEQID)
        faa = {record.id: str(record.seq) for record in SeqIO.parse(str(outcome.files["proteins"]), "fasta")}
        assert {tag: values[4] for tag, values in by_genbank.items()} == faa

    def test_a_locus_tag_is_not_cut_by_the_fasta_gff3_reader_even_when_the_record_id_holds_its_pairs(self, tmp_path):
        """``create_records_from_fasta_gff`` cuts a tag at ``-T`` and ``.t``; the scheme gives the record id's pairs another separator, so the routes agree."""
        genome, placed = make_genome()
        record_id = "Scaf-T9.t4"
        outcome = step(tmp_path, genome, [item.candidate for item in placed.values()], record_id=record_id)
        assert all(tag.startswith("Scaf_T9_t4_g") for tag, _ in outcome.tagged)
        by_genbank, by_gff3 = both_routes(outcome, fasta_of(tmp_path / "route", genome.sequence, record_id), record_id)
        assert by_genbank == by_gff3 == expected(outcome)

    def test_the_record_with_dots_in_its_id_keeps_them_in_every_tag(self, tmp_path):
        genome, placed = make_genome()
        outcome = step(tmp_path, genome, [item.candidate for item in placed.values()], record_id="SSB000001.1")
        by_genbank, by_gff3 = both_routes(outcome, fasta_of(tmp_path / "route", genome.sequence, "SSB000001.1"), "SSB000001.1")
        assert set(by_genbank) == set(by_gff3) == {f"SSB000001.1_g{n:05d}" for n in range(10, 70, 10)}

    def test_no_exported_cds_has_an_internal_stop(self, tmp_path):
        genome, placed = make_genome()
        outcome = step(tmp_path, genome, [item.candidate for item in placed.values()])
        by_genbank, _ = both_routes(outcome, fasta_of(tmp_path / "route", genome.sequence, SEQID), SEQID)
        assert by_genbank and all("*" not in values[4] for values in by_genbank.values())
        text = outcome.files["genbank"].read_text(encoding="utf-8")
        assert "/pseudo" not in text and TRANSLATION_UNAVAILABLE_NOTE not in text and "/exception" not in text

    def test_a_gene_cut_by_the_start_reads_back_with_its_codon_start_on_both_routes(self, tmp_path):
        genome, placed = make_genome()
        outcome = step(tmp_path, genome, [placed["plus1"].candidate])
        gbk_records, _, _ = load_or_synthesize_genome_records(GenomeSources(sample_name="s", gbk_path=outcome.files["genbank"]))
        gff_records = create_records_from_fasta_gff(fasta_of(tmp_path / "route", genome.sequence, SEQID), outcome.files["gff3"])
        for records in (gbk_records, gff_records):
            (cds,) = [f for f in records[SEQID].features if f.type == "CDS"]
            assert cds.qualifiers["codon_start"] == ["3"]


def candidates_from_table(path: Path, tool: str, version: str, seqid: str) -> list[GeneCandidate]:
    """The candidates the recorded CDS structures of a real predictor run describe (``fixtures/gene_prediction/real/*.cds_structures.txt``)."""
    found = []
    with open(path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            segments = []
            for part in row["segments"].split(","):
                span, phase = part.split(":")
                start, end = span.split("-")
                segments.append(CandidateSegment(int(start), int(end), None if phase == "." else int(phase)))
            found.append(
                GeneCandidate(
                    tool=tool, method=f"upstream:{tool}@{version}", candidate_id=row["candidate_id"], gene_id=row["gene_id"], seqid=seqid,
                    start=segments[0].start, end=segments[-1].end, strand=1 if row["strand"] == "+" else -1, segments=tuple(segments),
                )
            )
    return found


class _RealFragment:
    """The 60 kb fragment of Af293 chromosome 1 as a GenBank record (made here from the FASTA fixture) and the genes the recorded structures describe."""

    record_id = "Af293_chr1_200001_260000"
    fasta = REAL / "af293_chr1_frag60k.fasta"

    @classmethod
    def genome(cls) -> Genome:
        genome = Genome(1)
        sequence = str(next(SeqIO.parse(str(cls.fasta), "fasta")).seq).upper()
        genome._bases = list(sequence)
        genome.length = len(sequence)
        return genome


class TestTheRealFragment:
    """The recorded CDS structures of geneML (36 transcripts in 22 genes) and Tiberius (14 genes) on 60 kb of Af293 chromosome 1."""

    @pytest.mark.parametrize(("tool", "version", "table"), [
        ("geneml", "1.3.2", "geneml_af293_chr1_frag60k.cds_structures.txt"),
        ("tiberius", "2.0.9", "tiberius_af293_chr1_frag60k.cds_structures.txt"),
    ])
    def test_both_routes_read_the_same_genes(self, tmp_path, tool, version, table):
        genome = _RealFragment.genome()
        candidates = candidates_from_table(REAL / table, tool, version, _RealFragment.record_id)
        outcome = step(tmp_path, genome, candidates, fmt="fasta", record_id=_RealFragment.record_id)
        assert outcome.tagged
        by_genbank, by_gff3 = both_routes(outcome, _RealFragment.fasta, _RealFragment.record_id)
        assert by_genbank == by_gff3 == expected(outcome)
        assert all("*" not in values[4] for values in by_genbank.values())

    def test_the_gate_on_geneml_keeps_one_transcript_per_gene_and_rejects_the_others_by_that_rule(self, tmp_path):
        outcome = step(
            tmp_path, _RealFragment.genome(), candidates_from_table(REAL / "geneml_af293_chr1_frag60k.cds_structures.txt", "geneml", "1.3.2", _RealFragment.record_id),
            fmt="fasta", record_id=_RealFragment.record_id,
        )
        assert (outcome.gate.candidates, outcome.gate.genes, len(outcome.gate.kept), len(outcome.gate.rejected)) == (36, 22, 22, 14)
        assert outcome.gate.rejected_by_rule() == {"non_representative_transcript": 14}
        assert all(model.candidate.candidate_id.endswith("_mRNA1") for model in outcome.gate.kept)  # geneML's PRIMARY: its first rank, the longest CDS
        assert outcome.report.step_status.level == "complete" and outcome.report.flags == []

    def test_the_gate_on_tiberius_rejects_the_gene_with_a_19_nt_intron(self, tmp_path):
        """A real case of D3: Tiberius' g2_t1 (minus strand, 10663-11854) has an intron of 19 nt at 11328-11346."""
        outcome = step(
            tmp_path, _RealFragment.genome(), candidates_from_table(REAL / "tiberius_af293_chr1_frag60k.cds_structures.txt", "tiberius", "2.0.9", _RealFragment.record_id),
            fmt="fasta", record_id=_RealFragment.record_id,
        )
        assert (outcome.gate.candidates, len(outcome.gate.kept)) == (14, 13)
        (rejection,) = outcome.gate.rejected
        assert (rejection.candidate_id, rejection.rule, rejection.value) == ("g2_t1", "intron_too_short", "19 nt at 11328-11346")
