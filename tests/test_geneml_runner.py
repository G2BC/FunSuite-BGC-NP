"""Gene Prediction: the geneML runner, ``funsuite geneml`` and the single-predictor strategy ``geneml`` (T549, ``docs/gene_prediction.md`` §4.2).

The unit tier runs FunSuite's side of the contract against a stand-in ``geneml`` command that writes files in the format of the real tool
(``tests/gene_prediction_runner_testkit.py``): the command line, the environment, the time limit, the facts read from geneML's log (all three
threshold modes), the normalised copy of its GFF3, the candidates and the proteins they translate to, the failures and the three paths (the
standalone command, the Snakemake adapter and the strategy). The integration tier at the end runs the real geneML 1.3.2 in its helper environment
(``FUNSUITE_GENEML_ENV``) on the T546 synthetic sequence and on a 60 kb fragment of *Aspergillus fumigatus* Af293 chromosome 1, with the network
denied by the operating system where the platform allows it.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.genome_io import read_gff3_gene_models
from funsuite_bgc_np.consolidation.models import GenePredictorRun
from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.gene_prediction import geneml as gm
from funsuite_bgc_np.gene_prediction.candidates import (
    CANDIDATE_TSV_COLUMNS,
    CandidateError,
    candidates_from_models,
    gene_line_count,
    normalise_gff3,
)
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.runner import (
    CONSOLE_FILE,
    PredictorError,
    fasta_text,
    read_fasta,
    safe_file_name,
    write_guarded_sequence,
)
from funsuite_bgc_np.gene_prediction.strategies import PREDICTOR_RUNNERS, run_single_predictor_strategy, runnable_strategies
from funsuite_bgc_np.reporting import TimeLimit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_runner_testkit import (  # noqa: E402
    DYNAMIC_LINE,
    FEW_LOCI_LINE,
    NO_PEAKS_LINE,
    NO_VALLEY_LINE,
    SMALL_INPUT_WARNING,
    fake_geneml_environment,
    geneml_gff3,
    geneml_log,
    make_sequence,
    protein_fasta,
    translate_segments,
    write_scenario,
)

# Gene Prediction always runs starfish's six gene families (T628, board decision 72): the chain is stood in for in every test of this module
pytestmark = pytest.mark.usefixtures("starfish_stand_in")

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "gene_prediction"
REAL = FIXTURES / "real"  # real data and the logs of real runs (README.md there)
SEQID = "SYN000001.1"


# --------------------------------------------------------------------------------------------------------------------
# Fixtures


def _write_fasta(directory: Path, sequence: str, seqid: str = SEQID, name: str = "input.fa") -> Path:
    path = directory / name
    path.write_text(f">{seqid} test input\n{sequence}\n", encoding="utf-8")
    return path


@pytest.fixture
def sequence_and_genes():
    return make_sequence()


@pytest.fixture
def guard(tmp_path, sequence_and_genes):
    sequence, _genes = sequence_and_genes
    return check_single_sequence_input(_write_fasta(tmp_path, sequence), 1_192_580)


@pytest.fixture
def fake(tmp_path, monkeypatch, sequence_and_genes):
    """A fake helper environment, FUNSUITE_GENEML_ENV pointing at it, the model pin replaced by the fake model's own, and a scenario writer."""
    prefix = fake_geneml_environment(tmp_path)
    monkeypatch.setenv("FUNSUITE_GENEML_ENV", str(prefix))
    model = tmp_path / "model.keras"
    model.write_bytes(b"a stand-in model")
    monkeypatch.setattr(gm, "GENEML_MODEL", (model.stat().st_size, hashlib.sha256(model.read_bytes()).hexdigest()))
    monkeypatch.setattr(gm, "geneml_model_path", lambda python=None: model)
    calls = tmp_path / "calls.jsonl"
    scenario_file = tmp_path / "scenario.json"
    monkeypatch.setenv("FAKE_PREDICTOR_SCENARIO", str(scenario_file))
    sequence, genes = sequence_and_genes

    class Fake:
        env = prefix
        model_file = model
        call_log = calls

        @staticmethod
        def scenario(**changes: Any) -> Path:
            proteins = {f"GML{index:06d}_mRNA1": gene.protein for index, gene in enumerate(genes, start=1)}
            scenario: dict[str, Any] = {
                "tool": "geneml",
                "calls": str(calls),
                "gff3": geneml_gff3(SEQID, len(sequence), genes),
                "faa": protein_fasta(proteins),
                "fna": ">x\nATG\n",
                "log": geneml_log(
                    threshold_lines=(("WARNING", SMALL_INPUT_WARNING.format(length=len(sequence))),),
                    transcripts=2,
                    genes=2,
                    inpath="input.fa",
                ),
            }
            scenario.update(changes)
            return write_scenario(scenario_file, **scenario)

        @staticmethod
        def calls_made() -> list[dict[str, Any]]:
            return [json.loads(line) for line in calls.read_text().splitlines()] if calls.is_file() else []

    return Fake


def limit(minutes: float = 5) -> TimeLimit:
    return TimeLimit.start("geneml", minutes, tool="geneML (test)")


def run(guard_result, out: Path, *, cpus: int = 2, minutes: float = 5, required: bool = True):
    return gm.run_geneml(guard_result, out, cpus=cpus, limit=limit(minutes), required=required)


# --------------------------------------------------------------------------------------------------------------------
# The log: all three threshold modes


class TestTheLog:
    def test_a_sequence_under_100_kb_has_the_fixed_threshold(self):
        log = gm.parse_geneml_log(
            geneml_log(threshold_lines=(("WARNING", SMALL_INPUT_WARNING.format(length=60000)),), transcripts=36, genes=22)
        )
        assert (log.threshold_mode, log.threshold_value, log.label) == ("fixed", 0.5, "fixed 0.5 (<100 kb)")
        assert log.threshold_gene_loci is None and log.threshold_fallback_reason is None
        assert (log.version, log.transcripts, log.genes) == ("1.3.2", 36, 22)
        assert log.threshold_line.startswith("Input sequence is too small (60000 bp)")
        assert log.warnings and log.warnings[0].startswith("Input sequence is too small")

    def test_the_dynamic_threshold_and_its_gene_loci(self):
        log = gm.parse_geneml_log(
            geneml_log(threshold_lines=(("INFO", DYNAMIC_LINE.format(value="0.45", loci=212)),), transcripts=300, genes=210)
        )
        assert (log.threshold_mode, log.threshold_value, log.label) == ("dynamic", 0.45, "dynamic")
        assert log.threshold_gene_loci == 212 and log.threshold_fallback_reason is None
        assert log.warnings == ()

    @pytest.mark.parametrize(
        ("line", "reason", "loci"),
        [
            (FEW_LOCI_LINE.format(loci=61), "insufficient_gene_loci", 61),
            (NO_PEAKS_LINE, "no_multimodal_distribution", None),
            (NO_VALLEY_LINE, "no_valley_in_range", None),
        ],
    )
    def test_each_reason_for_the_fallback_is_the_fallback_mode(self, line, reason, loci):
        log = gm.parse_geneml_log(geneml_log(threshold_lines=(("WARNING", line),)))
        assert (log.threshold_mode, log.threshold_value) == ("fallback", 0.5)
        assert log.label == "fallback 0.5 (no bimodal scores)"
        assert (log.threshold_fallback_reason, log.threshold_gene_loci) == (reason, loci)
        assert log.threshold_line == line

    def test_the_parameters_geneml_printed_are_read(self):
        log = gm.parse_geneml_log(geneml_log(threshold_lines=(("INFO", DYNAMIC_LINE.format(value="0.30", loci=150)),), cores=4))
        assert log.parameters["model"]["context_length"] == "800"
        assert log.parameters["gene_calling"]["max_transcripts"] == "5"
        assert log.parameters["thresholds"]["dynamic_scoring"] == "True"
        assert log.parameters["runtime"]["num_cores"] == "4"

    @pytest.mark.parametrize(
        ("kwargs", "message"),
        [
            ({"version": None}, "does not say which version ran"),
            ({"threshold_lines": ()}, "states 0 score thresholds"),
            (
                {"threshold_lines": (("INFO", DYNAMIC_LINE.format(value="0.45", loci=212)), ("WARNING", NO_PEAKS_LINE))},
                "states 2 score thresholds",
            ),
            ({"threshold_lines": (("INFO", DYNAMIC_LINE.format(value="0.45", loci=212)),), "finished": False}, "did not complete"),
        ],
    )
    def test_a_log_geneml_does_not_account_for_is_refused_never_guessed(self, kwargs, message):
        with pytest.raises(PredictorError, match=message):
            gm.parse_geneml_log(geneml_log(**kwargs))

    def test_a_real_log_is_read(self):
        """The log of the real run on the 60 kb fragment of Af293 chromosome 1 (2026-10-29), as geneML 1.3.2 wrote it."""
        real = (REAL / "geneml_real_60kb_log.txt").read_text(encoding="utf-8")
        log = gm.parse_geneml_log(real)
        assert (log.version, log.threshold_mode, log.threshold_value) == ("1.3.2", "fixed", 0.5)
        assert (log.transcripts, log.genes) == (36, 22)
        assert log.parameters["model"]["context_length"] == "800"


# --------------------------------------------------------------------------------------------------------------------
# The command line and the pins


class TestTheCommand:
    def test_the_command_is_the_cards_and_passes_no_other_option(self, tmp_path):
        command = gm.geneml_command(Path("/env/bin"), Path("/in/s.fa"), Path("/out/raw/geneml"), 4)
        assert command == [
            "/env/bin/geneml",
            "/in/s.fa",
            "-o",
            "/out/raw/geneml/geneml.gff3",
            "-p",
            "/out/raw/geneml/geneml.faa",
            "-g",
            "/out/raw/geneml/geneml.fna",
            "-c",
            "4",
        ]
        # every threshold is geneML's default: none of its tuning options, and never a model of our own
        for option in ("-m", "--model", "--min-gene-score", "--yeast", "--mask-repeats", "--strand", "-cl", "--max-transcripts"):
            assert option not in command

    def test_the_flags_are_the_ones_geneml_1_3_2_has(self):
        """Read from ``geneml --help`` at 1.3.2: -o OUTPUT, -p PROTEINS, -g GENES, -c CORES."""
        accepted = {"-o", "--output", "-p", "--proteins", "-g", "--genes", "-c", "--cores"}
        command = gm.geneml_command(Path("/e"), Path("/s.fa"), Path("/r"), 1)
        used = {part for part in command[2:] if part.startswith("-") and not part[1:].isdigit()}
        assert used <= accepted


# --------------------------------------------------------------------------------------------------------------------
# The normalised copy and the candidates


class TestTheNormalisedCopy:
    def test_the_reserved_attribute_is_renamed_and_the_raw_file_is_kept(self, tmp_path, sequence_and_genes):
        sequence, genes = sequence_and_genes
        raw = tmp_path / "raw.gff3"
        raw.write_text(geneml_gff3(SEQID, len(sequence), genes, variants=("PRIMARY", "ALT_LAST_EXON")), encoding="utf-8")
        before = raw.read_bytes()
        result = normalise_gff3(raw, tmp_path / "norm" / "geneml.gff3", rename={"TranscriptVariant": "transcript_variant"})
        text = result.path.read_text(encoding="utf-8")
        assert "TranscriptVariant" not in text and "transcript_variant=PRIMARY" in text and "transcript_variant=ALT_LAST_EXON" in text
        assert raw.read_bytes() == before
        assert result.renamed_attributes == 4  # two genes, two transcripts each
        assert result.scores == {"GML000001_mRNA1": 0.65, "GML000001_mRNA2": 0.55, "GML000002_mRNA1": 0.65, "GML000002_mRNA2": 0.55}

    def test_the_cds_lines_of_a_transcript_share_one_id_so_the_reader_sees_one_cds(self, tmp_path, sequence_and_genes):
        sequence, genes = sequence_and_genes
        raw = tmp_path / "raw.gff3"
        raw.write_text(geneml_gff3(SEQID, len(sequence), genes), encoding="utf-8")
        # as written, every exon is a CDS of its own for FunSuite's reader (T409)
        assert len(read_gff3_gene_models(raw).cds_groups) == 4
        normalised = normalise_gff3(raw, tmp_path / "geneml.gff3", rename={"TranscriptVariant": "transcript_variant"})
        models = read_gff3_gene_models(normalised.path)
        assert sorted(models.cds_groups) == ["GML000001_mRNA1_CDS", "GML000002_mRNA1_CDS"]
        assert [len(parts) for parts in models.cds_groups.values()] == [2, 2]
        assert models.transcripts_with_several_cds() == []
        assert normalised.shared_cds_ids == 4
        # nothing else changed: the comments and every other column are copied
        for old, new in zip(raw.read_text().splitlines(), normalised.path.read_text().splitlines(), strict=True):
            assert old.startswith("#") == new.startswith("#")
            assert old.split("\t")[:8] == new.split("\t")[:8]

    def test_a_cds_with_no_parent_is_not_gene_models(self, tmp_path):
        raw = tmp_path / "raw.gff3"
        raw.write_text(f"##gff-version 3\n{SEQID}\tgeneML\tCDS\t10\t99\t.\t+\t0\tID=orphan\n", encoding="utf-8")
        with pytest.raises(CandidateError, match="no Parent transcript"):
            normalise_gff3(raw, tmp_path / "n.gff3", tool="geneML")


class TestTheCandidates:
    def _candidates(self, tmp_path, sequence, genes, **kwargs):
        raw = tmp_path / "raw.gff3"
        raw.write_text(geneml_gff3(SEQID, len(sequence), genes, variants=("PRIMARY", "ALT_LAST_EXON")), encoding="utf-8")
        normalised = normalise_gff3(raw, tmp_path / "geneml.gff3", rename={"TranscriptVariant": "transcript_variant"})
        models = read_gff3_gene_models(normalised.path)
        proteins = {f"GML{index:06d}_mRNA1": gene.protein for index, gene in enumerate(genes, start=1)}
        found = candidates_from_models(
            models,
            tool="geneml",
            method="upstream:geneml@1.3.2",
            seqid=kwargs.pop("seqid", SEQID),
            length=kwargs.pop("length", len(sequence)),
            source=normalised.path,
            scores=normalised.scores,
            proteins=proteins,
            keep_attributes=("transcript_variant",),
        )
        return found, models

    def test_every_transcript_is_a_candidate_with_the_tools_score_and_variant(self, tmp_path, sequence_and_genes):
        sequence, genes = sequence_and_genes
        found, models = self._candidates(tmp_path, sequence, genes)
        assert [c.candidate_id for c in found] == ["GML000001_mRNA1", "GML000001_mRNA2", "GML000002_mRNA1", "GML000002_mRNA2"]
        assert [c.gene_id for c in found] == ["GML000001", "GML000001", "GML000002", "GML000002"]
        assert gene_line_count(models) == 2
        assert [c.attributes["transcript_variant"] for c in found] == ["PRIMARY", "ALT_LAST_EXON"] * 2
        assert [c.score for c in found] == [0.65, 0.55, 0.65, 0.55]
        assert all(c.method == "upstream:geneml@1.3.2" and c.tool == "geneml" for c in found)

    def test_coordinates_strand_and_segments_are_one_based_inclusive_and_ascending(self, tmp_path, sequence_and_genes):
        sequence, genes = sequence_and_genes
        found, _ = self._candidates(tmp_path, sequence, genes)
        plus, _, minus, _ = found
        for candidate, gene in ((plus, genes[0]), (minus, genes[1])):
            assert candidate.strand == gene.strand
            assert [(s.start, s.end) for s in candidate.segments] == list(gene.segments)
            assert (candidate.start, candidate.end) == (gene.segments[0][0], gene.segments[-1][1])
        # the GFF3 phase of the tool is kept as written: the second part of the plus gene starts one base into a codon (the first part is 184 long)
        assert [s.phase for s in plus.segments] == [0, 2]
        assert minus.segments[0].phase is not None

    def test_the_candidates_translate_to_the_proteins_the_tool_reported(self, tmp_path, sequence_and_genes):
        """The strongest check of the coordinates, the strand and the phase handling: the CDS of each candidate, cut from the guarded sequence by
        code written here and not by the code under test, is the protein geneML's own file holds."""
        sequence, genes = sequence_and_genes
        found, _ = self._candidates(tmp_path, sequence, genes)
        for candidate, gene in zip((found[0], found[2]), genes, strict=True):
            derived = translate_segments(sequence, candidate.strand, [(s.start, s.end) for s in candidate.segments])
            assert derived == candidate.protein == gene.protein

    @pytest.mark.parametrize(
        ("kwargs", "message"),
        [
            ({"seqid": "OTHER.1"}, "not on the input sequence"),
            ({"length": 400}, "outside the input"),
        ],
    )
    def test_a_transcript_off_the_input_sequence_is_refused(self, tmp_path, sequence_and_genes, kwargs, message):
        sequence, genes = sequence_and_genes
        with pytest.raises(CandidateError, match=message):
            self._candidates(tmp_path, sequence, genes, **kwargs)

    def test_a_cds_without_a_strand_is_refused(self, tmp_path, sequence_and_genes):
        sequence, genes = sequence_and_genes
        raw = tmp_path / "raw.gff3"
        raw.write_text(geneml_gff3(SEQID, len(sequence), genes).replace("\t+\t", "\t.\t"), encoding="utf-8")
        normalised = normalise_gff3(raw, tmp_path / "geneml.gff3")
        with pytest.raises(CandidateError, match="no single strand"):
            candidates_from_models(
                read_gff3_gene_models(normalised.path), tool="geneml", method="upstream:geneml@1.3.2", seqid=SEQID, length=len(sequence), source=raw
            )

    def test_a_transcript_whose_cds_lines_have_different_ids_is_refused(self, tmp_path, sequence_and_genes):
        """The guard against a copy that was not normalised: one transcript under two IDs would be two proteins."""
        sequence, genes = sequence_and_genes
        raw = tmp_path / "raw.gff3"
        raw.write_text(geneml_gff3(SEQID, len(sequence), genes), encoding="utf-8")
        with pytest.raises(CandidateError, match="more than one ID"):
            candidates_from_models(
                read_gff3_gene_models(raw), tool="geneml", method="upstream:geneml@1.3.2", seqid=SEQID, length=len(sequence), source=raw
            )

    def test_the_candidates_table_has_the_documented_columns(self, tmp_path, sequence_and_genes):
        from funsuite_bgc_np.gene_prediction.candidates import write_candidates_tsv

        sequence, genes = sequence_and_genes
        found, _ = self._candidates(tmp_path, sequence, genes)
        path = write_candidates_tsv(found, tmp_path / "candidates.tsv")
        rows = [line.split("\t") for line in path.read_text().splitlines()]
        assert tuple(rows[0]) == CANDIDATE_TSV_COLUMNS
        assert len(rows) == 5 and rows[1][2] == "GML000001_mRNA1" and rows[1][7] == "+" and rows[3][7] == "-"
        assert rows[1][9] == f"{genes[0].segments[0][0]}-{genes[0].segments[0][1]}:0,{genes[0].segments[1][0]}-{genes[0].segments[1][1]}:2"


# --------------------------------------------------------------------------------------------------------------------
# The guarded sequence


class TestTheGuardedSequence:
    def test_it_is_the_uppercased_single_record_fasta_the_report_records(self, tmp_path):
        source = tmp_path / "lower.fa"
        source.write_text(">low description here\nacgtnacgtnacgtacgt\n", encoding="utf-8")
        guard_result = check_single_sequence_input(source, 1000)
        path = write_guarded_sequence(guard_result, tmp_path / "out")
        assert path == tmp_path / "out" / "input" / "low.fa"
        text = path.read_text()
        assert text == ">low\nACGTNACGTNACGTACGT\n"  # the header keeps the id only; nothing of the description
        assert hashlib.sha256(text.splitlines()[1].encode()).hexdigest() == guard_result.sequence_sha256

    def test_a_long_sequence_is_wrapped_and_a_refused_input_has_nothing_to_write(self, tmp_path):
        assert fasta_text("s", "A" * 130).splitlines() == [">s", "A" * 60, "A" * 60, "A" * 10]
        refused = check_single_sequence_input(FIXTURES / "synthetic_two_records.fasta", 10_000)
        with pytest.raises(ValueError, match="guard accepted"):
            write_guarded_sequence(refused, tmp_path)

    def test_a_record_id_is_a_safe_file_name(self):
        assert safe_file_name("SSB002260.1") == "SSB002260.1"
        assert safe_file_name("a/b c|d") == "a_b_c_d"

    def test_the_gzip_form_has_the_same_bytes_every_time(self, tmp_path, guard):
        import gzip

        first = write_guarded_sequence(guard, tmp_path / "a", compressed=True)
        second = write_guarded_sequence(guard, tmp_path / "b", compressed=True)
        assert first.read_bytes() == second.read_bytes()
        assert gzip.decompress(first.read_bytes()).decode() == fasta_text(guard.record_id, guard.sequence)

    def test_read_fasta_keys_by_the_first_word(self, tmp_path):
        path = tmp_path / "p.faa"
        path.write_text(">a first\nMK\nLV\n>b\nMM\n")
        assert read_fasta(path) == {"a": "MKLV", "b": "MM"}


# --------------------------------------------------------------------------------------------------------------------
# The run


class TestTheRun:
    def test_a_run_answers_with_the_candidates_and_the_files(self, tmp_path, fake, guard, sequence_and_genes):
        fake.scenario()
        out = tmp_path / "out"
        result = run(guard, out, cpus=3)
        assert result.answered and result.transcripts == 2 and result.genes == 2 and len(result.candidates) == 2
        raw = out / "raw" / "geneml"
        for name in ("geneml.gff3", "geneml.faa", "geneml.fna", "geneml.log", CONSOLE_FILE):
            assert (raw / name).is_file(), name
        for name in ("geneml.gff3", "geneml.tsv", "geneml.run.json"):
            assert (out / "candidates" / name).is_file(), name
        assert (out / "input" / f"{SEQID}.fa").is_file()
        # geneML's own file is kept exactly as written, the copy is the normalised one
        assert "TranscriptVariant=PRIMARY" in (raw / "geneml.gff3").read_text()
        assert "transcript_variant=PRIMARY" in (out / "candidates" / "geneml.gff3").read_text()
        assert set(result.files) >= {"raw_gff3", "raw_proteins", "raw_log", "normalised_gff3", "candidates_tsv", "run_json", "sequence"}

    def test_the_run_record_is_the_reports_and_carries_the_provenance(self, tmp_path, fake, guard):
        fake.scenario()
        result = run(guard, tmp_path / "out", cpus=3)
        record = result.run
        assert isinstance(record, GenePredictorRun)
        assert (record.tool, record.label, record.role, record.state, record.required) == ("geneml", "geneML", "predictor", "answered", True)
        assert record.method == "upstream:geneml@1.3.2" and record.version == "1.3.2" and record.commit == gm.GENEML_COMMIT
        assert record.model_name == "geneML_default.keras" and record.model_sha256 == gm.GENEML_MODEL[1]
        assert record.genes_called == 2 and record.raw_dir == "raw/geneml" and record.wall_time_s is not None and record.wall_time_s >= 0
        assert record.argv[1:2] == [str(tmp_path / "out" / "input" / f"{SEQID}.fa")] and record.argv[-2:] == ["-c", "3"]
        facts = record.parameters
        assert (facts["threshold_mode"], facts["threshold_label"], facts["threshold_value"]) == ("fixed", "fixed 0.5 (<100 kb)", 0.5)
        assert facts["input_length_bp"] == guard.length and facts["context_length"] == 800 and facts["transcripts"] == 2
        assert facts["normalisation"]["renamed_attributes"] == 2 and facts["normalisation"]["cds_lines_given_a_transcript_id"] == 4
        # the record round-trips through the report's model and is what the run.json holds
        assert GenePredictorRun.model_validate(json.loads(json.dumps(record.model_dump(mode="json")))) == record
        saved = json.loads((tmp_path / "out" / "candidates" / "geneml.run.json").read_text())
        assert saved["candidates"] == 2 and saved["run"]["method"] == "upstream:geneml@1.3.2"

    def test_the_candidates_are_the_tools_proposals_and_translate_to_its_proteins(self, tmp_path, fake, guard, sequence_and_genes):
        sequence, genes = sequence_and_genes
        fake.scenario()
        result = run(guard, tmp_path / "out")
        assert [c.method for c in result.candidates] == ["upstream:geneml@1.3.2"] * 2
        for candidate, gene in zip(result.candidates, genes, strict=True):
            assert translate_segments(sequence, candidate.strand, [(s.start, s.end) for s in candidate.segments]) == candidate.protein == gene.protein

    def test_the_process_is_started_as_the_cards_command_in_the_helper_environment(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        run(guard, out, cpus=3)
        (call,) = fake.calls_made()
        raw = out / "raw" / "geneml"
        assert call["argv"] == [
            str(out / "input" / f"{SEQID}.fa"), "-o", str(raw / "geneml.gff3"), "-p", str(raw / "geneml.faa"),
            "-g", str(raw / "geneml.fna"), "-c", "3",
        ]  # fmt: skip
        assert call["cwd"] == str(raw.resolve()) or call["cwd"] == str(raw)
        env = call["env"]
        assert env["PATH"].split(os.pathsep)[0] == str(fake.env / "bin")  # the helper environment first
        assert "PYTHONPATH" not in env and "PYTHONHOME" not in env  # none of FunSuite's packages can reach geneML
        assert env["OMP_NUM_THREADS"] == "3"

    def test_a_rerun_holds_only_its_own_files_and_its_outputs_are_identical(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        run(guard, out)
        first = {p: p.read_bytes() for p in (out / "candidates").glob("geneml.*") if p.suffix != ".json"}
        (out / "raw" / "geneml" / "stale.txt").write_text("from an earlier run")
        (out / "candidates" / "geneml.old").write_text("from an earlier run")
        run(guard, out)
        assert not (out / "raw" / "geneml" / "stale.txt").exists() and not (out / "candidates" / "geneml.old").exists()
        assert {p: p.read_bytes() for p in (out / "candidates").glob("geneml.*") if p.suffix != ".json"} == first

    def test_cpus_one_and_many_give_identical_outputs(self, tmp_path, fake, guard):
        """Decision 17: the number of CPUs never changes what is written (the real tool is checked in the integration tier)."""
        fake.scenario()
        outputs = {}
        for cpus in (1, 4):
            out = tmp_path / f"cpus{cpus}"
            run(guard, out, cpus=cpus)
            outputs[cpus] = {
                str(p.relative_to(out)): p.read_bytes()
                for p in sorted(out.rglob("*"))
                if p.is_file() and p.name not in (CONSOLE_FILE, "geneml.run.json") and "calls" not in p.name
            }
        assert outputs[1].keys() == outputs[4].keys() and outputs[1] == outputs[4]
        # but the log geneML wrote is geneML's own, and the argv records the CPUs asked for
        assert json.loads((tmp_path / "cpus4" / "candidates" / "geneml.run.json").read_text())["run"]["argv"][-1] == "4"

    def test_the_run_opens_no_connection(self, tmp_path, fake, guard, monkeypatch):
        def refuse(*args, **kwargs):
            raise AssertionError(f"network access attempted: {args!r}")

        for target in (socket.socket, ):
            monkeypatch.setattr(target, "connect", refuse)
            monkeypatch.setattr(target, "connect_ex", refuse)
        monkeypatch.setattr(socket, "create_connection", refuse)
        monkeypatch.setattr(socket, "getaddrinfo", refuse)
        monkeypatch.setattr(urllib.request, "urlopen", refuse)
        fake.scenario()
        assert run(guard, tmp_path / "out").answered

    @pytest.mark.parametrize(
        ("lines", "mode"),
        [
            ((("INFO", DYNAMIC_LINE.format(value="0.41", loci=130)),), "dynamic"),
            ((("WARNING", NO_PEAKS_LINE),), "fallback"),
        ],
    )
    def test_the_other_threshold_modes_reach_the_run_record(self, tmp_path, fake, guard, lines, mode):
        fake.scenario(log=geneml_log(threshold_lines=lines, transcripts=2, genes=2))
        facts = run(guard, tmp_path / "out").run.parameters
        assert facts["threshold_mode"] == mode and facts["threshold_log_line"] == lines[0][1]
        assert facts["threshold_label"] == ("dynamic" if mode == "dynamic" else "fallback 0.5 (no bimodal scores)")

    def test_no_gene_is_an_answer_geneml_writes_no_file_for_it(self, tmp_path, fake, guard):
        """Checked on a poly-A input: exit 0, a log with 0 transcripts in 0 genes, and no GFF3, protein or gene file at all."""
        fake.scenario(gff3=None, faa=None, fna=None, log=geneml_log(threshold_lines=(("WARNING", SMALL_INPUT_WARNING.format(length=3000)),)))
        result = run(guard, tmp_path / "out")
        assert result.answered and result.candidates == () and result.run.genes_called == 0
        assert not (tmp_path / "out" / "raw" / "geneml" / "geneml.gff3").exists()
        assert (tmp_path / "out" / "candidates" / "geneml.tsv").read_text().splitlines() == ["\t".join(CANDIDATE_TSV_COLUMNS)]

    def test_a_stale_gff3_is_never_read_as_the_answer_of_a_run_without_genes(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        assert run(guard, out).transcripts == 2
        fake.scenario(gff3=None, faa=None, fna=None, log=geneml_log(threshold_lines=(("WARNING", SMALL_INPUT_WARNING.format(length=3000)),)))
        again = run(guard, out)
        assert again.answered and again.candidates == ()


class TestFailures:
    def _failed(self, result, *needles: str):
        assert not result.answered and result.run.state == "failed" and result.candidates == ()
        for needle in needles:
            assert needle in result.reason, (needle, result.reason)
        assert result.run.required is True and result.run.method == "upstream:geneml@1.3.2" and result.run.genes_called is None
        return result

    def test_a_non_zero_exit_fails_the_run_with_the_last_lines(self, tmp_path, fake, guard):
        fake.scenario(exit=3, console="Traceback (most recent call last):\n  boom\n")
        result = self._failed(run(guard, tmp_path / "out"), "exited with status 3", "boom")
        saved = json.loads((tmp_path / "out" / "candidates" / "geneml.run.json").read_text())
        assert saved["run"]["state"] == "failed" and saved["candidates"] == 0
        assert result.run.argv  # what was started is recorded

    def test_the_time_limit_kills_the_run_and_names_its_key(self, tmp_path, fake, guard):
        fake.scenario(sleep=30)
        result = self._failed(run(guard, tmp_path / "out", minutes=0.02), "did not finish within its time limit", "was stopped")
        assert result.run.wall_time_s is None

    def test_a_log_that_cannot_be_accounted_for_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(log=geneml_log(threshold_lines=()))
        self._failed(run(guard, tmp_path / "out"), "states 0 score thresholds")

    def test_a_different_version_than_the_pinned_one_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(log=geneml_log(version="1.4.0", threshold_lines=(("WARNING", SMALL_INPUT_WARNING.format(length=3000)),), transcripts=2, genes=2))
        result = self._failed(run(guard, tmp_path / "out"), "1.4.0 ran, but 1.3.2 is pinned")
        assert result.run.version == "1.4.0"

    def test_counts_that_disagree_with_the_gff3_fail_the_run(self, tmp_path, fake, guard):
        fake.scenario(log=geneml_log(threshold_lines=(("WARNING", SMALL_INPUT_WARNING.format(length=3000)),), transcripts=5, genes=3))
        self._failed(run(guard, tmp_path / "out"), "reports 5 transcripts in 3 genes", "holds 2 transcripts in 2 genes")

    def test_a_missing_gff3_with_genes_in_the_log_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(gff3=None)
        self._failed(run(guard, tmp_path / "out"), "wrote no GFF3")

    def test_a_transcript_on_another_sequence_fails_the_run(self, tmp_path, fake, guard, sequence_and_genes):
        sequence, genes = sequence_and_genes
        fake.scenario(gff3=geneml_gff3("OTHER.1", len(sequence), genes))
        self._failed(run(guard, tmp_path / "out"), "not on the input sequence")

    def test_the_model_is_checked_by_its_sha256(self, tmp_path, fake, guard):
        fake.scenario()
        fake.model_file.write_bytes(b"a different model")
        result = self._failed(run(guard, tmp_path / "out"), "not the pinned")
        assert "funsuite setup --tools geneml" in result.reason
        assert fake.calls_made() == []  # nothing was started

    def test_an_unset_environment_is_a_failed_run_naming_the_setup_command(self, tmp_path, guard, monkeypatch):
        monkeypatch.delenv("FUNSUITE_GENEML_ENV", raising=False)
        result = run(guard, tmp_path / "out")
        assert not result.answered and "funsuite setup --tools geneml" in result.reason and "FUNSUITE_GENEML_ENV" in result.reason

    def test_a_required_flag_is_recorded(self, tmp_path, fake, guard):
        fake.scenario(exit=1)
        assert run(guard, tmp_path / "out", required=False).run.required is False


# --------------------------------------------------------------------------------------------------------------------
# The strategy, the command and the Snakemake side


class TestTheStrategy:
    def test_geneml_is_the_one_single_predictor_strategy_that_can_run(self):
        assert "geneml" in runnable_strategies() and PREDICTOR_RUNNERS["geneml"] is gm.run_geneml

    def test_the_strategy_marks_its_predictor_required(self, tmp_path, fake, guard):
        fake.scenario()
        result = run_single_predictor_strategy("geneml", guard, tmp_path / "out", cpus=2, limit=limit())
        assert result.answered and result.run.required is True

    def test_an_unknown_strategy_names_those_that_can_run(self, tmp_path, guard):
        with pytest.raises(ValueError, match="no runner yet.*geneml"):
            run_single_predictor_strategy("combined", guard, tmp_path, cpus=1, limit=limit())

    def test_the_time_limit_key_exists(self):
        assert TOOL_TIMEOUTS_MIN["gene_prediction"] == 1440 and TOOL_TIMEOUTS_MIN["geneml"] == 1440


class TestTheCommands:
    def _main(self, capsys, tmp_path, *argv: str):
        logs = tmp_path / f"logs{len(list(tmp_path.glob('logs*')))}"
        code = main([*argv, "--log-dir", str(logs)])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    @pytest.fixture(autouse=True)
    def _preflight(self, monkeypatch):
        """The pre-flight (``ensure_tool_ready``) is the setup tests' subject: here it is recorded, not run."""
        from funsuite_bgc_np import cli

        self.checked: list[str] = []
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, **kwargs: self.checked.append(tool))

    def test_funsuite_geneml_runs_the_predictor_and_writes_the_candidates(self, capsys, tmp_path, fake):
        fake.scenario()
        out = tmp_path / "out"
        code, stdout, stderr = self._main(capsys, tmp_path, "geneml", "--assembly", str(_write_fasta(tmp_path, make_sequence()[0])), "--output-dir", str(out), "--cpus", "2")
        assert code == 0, stderr
        assert self.checked == ["geneml"]
        assert "Step 0/5 — Gene Prediction" in stdout and "geneML 1.3.2 proposed 2 transcript(s) in 2 gene(s)" in stdout
        assert "fixed 0.5 (<100 kb)" in stdout and "upstream:geneml@1.3.2" in stdout
        assert "alone stops at its candidates" in stderr  # the standalone command gates nothing: it says so and names the command that does
        assert (out / "candidates" / "geneml.tsv").is_file() and (out / "raw" / "geneml" / "geneml.gff3").is_file()
        assert (tmp_path / "logs0").is_dir()  # the run logs go where --log-dir says
        # the standalone command gates nothing (T551): no gene file and no report, and it names the command that does
        assert not (out / "gene_prediction.json").exists() and not list(out.glob("*.gbk")) and "funsuite gene-prediction --strategy geneml" in stderr

    def test_gene_prediction_with_the_strategy_geneml_runs_the_same_predictor(self, capsys, tmp_path, fake):
        fake.scenario()
        out = tmp_path / "out"
        source = _write_fasta(tmp_path, make_sequence()[0])
        code, stdout, _ = self._main(capsys, tmp_path, "gene-prediction", "--assembly", str(source), "--output-dir", str(out), "--strategy", "geneml")
        assert code == 0 and self.checked == ["geneml", "starfish"] and "2 transcript(s) in 2 gene(s)" in stdout
        assert (out / "candidates" / "geneml.tsv").is_file()

    def test_gene_prediction_with_the_strategy_geneml_gates_the_candidates_and_writes_the_genes_and_the_report(self, capsys, tmp_path, fake):
        from Bio import SeqIO

        from funsuite_bgc_np.consolidation.models import GenePredictionReport

        fake.scenario()
        out = tmp_path / "out"
        sequence, genes = make_sequence()
        source = _write_fasta(tmp_path, sequence, name="Sample7.fa")
        code, stdout, stderr = self._main(capsys, tmp_path, "gene-prediction", "--assembly", str(source), "--output-dir", str(out), "--strategy", "geneml")
        assert code == 0, stderr
        assert "Tool 4/4: Intact-model gate, locus tags and outputs" in stdout
        assert "Kept 2 intact gene model(s) of 2 candidate transcript(s) in 2 gene(s); rejected 0 (none); locus tags SYN000001.1_g<NNNNN>" in stdout
        assert "Step 0/5 complete — Gene Prediction" in stdout
        assert sorted(path.name for path in out.glob("*")) == ["Sample7.faa", "Sample7.gbk", "Sample7.gff3", "candidates", "evidence", "gene_prediction.json", "input", "raw", "rejected_models.tsv", "starfish"]  # starfish always runs (T628)
        report = GenePredictionReport.model_validate_json((out / "gene_prediction.json").read_text(encoding="utf-8"))
        assert report.sample_id == "Sample7" and report.strategy == "geneml" and [g.locus_tag for g in report.genes] == ["SYN000001.1_g00010", "SYN000001.1_g00020"]
        assert report.step_status is not None and report.step_status.level == "complete" and report.metadata["command"] == "funsuite gene-prediction"
        record = SeqIO.read(str(out / "Sample7.gbk"), "genbank")
        proteins = [f.qualifiers["translation"][0] for f in record.features if f.type == "CDS"]
        assert sorted(proteins) == sorted(gene.protein for gene in genes)  # the proteins the stand-in reported, derived here from the genes' coordinates

    def test_a_predictor_that_failed_fails_the_step_with_exit_1_and_the_reason(self, capsys, tmp_path, fake):
        fake.scenario(exit=2, console="geneML exploded\n")
        out = tmp_path / "out"
        source = _write_fasta(tmp_path, make_sequence()[0])
        code, stdout, stderr = self._main(capsys, tmp_path, "gene-prediction", "--assembly", str(source), "--output-dir", str(out), "--strategy", "geneml")
        assert code == 1 and "geneML failed" in stderr and "geneML exploded" in stderr
        assert "Step 0/5 failed — Gene Prediction" in stdout
        assert json.loads((out / "candidates" / "geneml.run.json").read_text())["run"]["state"] == "failed"
        # the report says the step failed and why; no gene file is written (T551)
        report = json.loads((out / "gene_prediction.json").read_text())
        assert report["step_status"]["level"] == "failed" and report["genes"] == [] and report["flags"] == []
        assert "geneML exploded" in json.dumps(report["predictors"][0]["reasons"]) and not list(out.glob("*.gbk"))

    def test_a_strategy_with_no_runner_fails_after_the_guard_and_nothing_is_written(self, capsys, tmp_path, fake, monkeypatch):
        """``combined`` has had a runner since T559, so a strategy with none is simulated."""
        monkeypatch.setattr("funsuite_bgc_np.cli.runnable_strategies", lambda: ("geneml", "tiberius"))
        out = tmp_path / "out"
        source = _write_fasta(tmp_path, make_sequence()[0])
        code, stdout, stderr = self._main(capsys, tmp_path, "gene-prediction", "--assembly", str(source), "--output-dir", str(out))
        assert code == 1 and "'combined' cannot run" in stderr and "has no runner" in stderr
        assert "SYN000001.1" in stdout and not out.exists() and self.checked == []

    def test_an_unknown_strategy_is_a_usage_error(self, capsys, tmp_path):
        source = _write_fasta(tmp_path, make_sequence()[0])
        with pytest.raises(SystemExit) as stop:
            main(["gene-prediction", "--assembly", str(source), "--output-dir", str(tmp_path / "o"), "--strategy", "nope", "--log-dir", str(tmp_path / "l")])
        assert stop.value.code == 2
        assert "Unknown gene-prediction strategy 'nope'" in capsys.readouterr().err

    def test_a_refused_input_stops_at_the_guard_for_the_standalone_command_too(self, capsys, tmp_path, fake):
        fake.scenario()
        code, _, stderr = self._main(capsys, tmp_path, "geneml", "--assembly", str(FIXTURES / "synthetic_two_records.fasta"), "--output-dir", str(tmp_path / "o"))
        assert code == 1 and "2 records" in stderr and fake.calls_made() == []

    def test_the_standalone_command_needs_one_input_and_an_output_dir(self, capsys, tmp_path):
        for argv in (["geneml"], ["geneml", "--assembly", "x.fa"], ["geneml", "folder", "--assembly", "x.fa", "--output-dir", "o"]):
            with pytest.raises(SystemExit) as stop:
                main([*argv, "--log-dir", str(tmp_path / "l")])
            assert stop.value.code == 2
            capsys.readouterr()

    def test_check_input_runs_no_predictor(self, capsys, tmp_path, fake):
        fake.scenario()
        code, _, _ = self._main(capsys, tmp_path, "gene-prediction", "--assembly", str(FIXTURES / "synthetic_single.gbk"), "--check-input", "--strategy", "geneml")
        assert code == 0 and fake.calls_made() == [] and self.checked == []

    def test_the_commands_take_their_time_limits_from_the_table(self):
        parser = build_parser()
        assert parser.parse_args(["geneml", "f", "--output-dir", "o"]).timeout_min == TOOL_TIMEOUTS_MIN["geneml"]
        assert parser.parse_args(["gene-prediction", "f", "--output-dir", "o"]).timeout_min == TOOL_TIMEOUTS_MIN["gene_prediction"]


class TestTheWorkflowSide:
    @pytest.fixture(autouse=True)
    def _scripts_on_the_path(self, monkeypatch):
        monkeypatch.syspath_prepend(str(REPO_ROOT / "workflow" / "scripts"))

    def test_the_adapter_and_the_strategy_are_registered(self):
        from factory import StrategyFactory, ToolAdapterFactory

        assert "geneml" in ToolAdapterFactory.list_tools()
        assert StrategyFactory.list_gene_prediction_strategies() == ["annevo", "combined", "combined_evm", "geneml", "helixer", "tiberius", "vipsania"]
        assert StrategyFactory.get_gene_prediction_strategy("geneml").name == "geneml"
        assert StrategyFactory.get_gene_prediction_strategy("combined").name == "combined"  # built by T559
        with pytest.raises(ValueError, match="gene_prediction.strategy.*geneml"):
            StrategyFactory.get_gene_prediction_strategy("nope")

    def test_the_adapter_runs_funsuite_geneml_and_the_cli_accepts_what_it_emits(self, tmp_path):
        from unittest import mock

        from factory import ToolAdapterFactory

        adapter = ToolAdapterFactory.get_adapter("geneml", timeout_min=45)
        source = tmp_path / "starship.fa"
        source.write_text(">s\nACGT\n")
        with mock.patch.object(adapter, "_execute_command") as execute:
            result = adapter.run(source, tmp_path / "out", config={"max_sequence_bp": 5000}, threads=3, log_file=tmp_path / "logs" / "geneml.log")
        command = execute.call_args.args[0]
        assert command[:3] == ["funsuite", "geneml", "--assembly"] and "--max-sequence-bp" in command and command[-2:] == ["--log-dir", str(tmp_path / "logs")]
        args = build_parser().parse_args(command[1:])
        assert (args.command, args.cpus, args.timeout_min, args.max_sequence_bp, args.assembly) == ("geneml", 3, 45.0, 5000, str(source))
        assert result == tmp_path / "out" / "candidates" / "geneml.tsv"
        # a sample folder is the folder argument, not --assembly
        with mock.patch.object(adapter, "_execute_command") as execute:
            adapter.run(tmp_path, tmp_path / "out2", threads=None)
        assert execute.call_args.args[0][:4] == ["funsuite", "geneml", str(tmp_path), "--output-dir"] and "--cpus" not in execute.call_args.args[0]

    def test_the_strategy_runs_funsuite_gene_prediction_with_its_name(self, tmp_path):
        from unittest import mock

        from factory import StrategyFactory

        strategy = StrategyFactory.get_gene_prediction_strategy("geneml")
        source = tmp_path / "starship.fa"
        source.write_text(">s\nACGT\n")
        with mock.patch("strategies.base.run_logged_command", return_value=0) as run_logged:
            result = strategy.predict(source, tmp_path / "out", config={"timeout_min": 30, "max_sequence_bp": 9000}, threads=2, log_file=tmp_path / "logs" / "gp.log")
        command = run_logged.call_args.args[0]
        assert command[:3] == ["funsuite", "gene-prediction", "--assembly"] and command[command.index("--strategy") + 1] == "geneml"
        assert run_logged.call_args.kwargs["timeout_key"] == "gene_prediction" and run_logged.call_args.kwargs["timeout_min"] == 30
        args = build_parser().parse_args(command[1:])
        assert (args.command, args.strategy, args.cpus, args.timeout_min, args.max_sequence_bp) == ("gene-prediction", "geneml", 2, 30.0, 9000)
        assert result == tmp_path / "out" / "candidates" / "geneml.tsv"


# --------------------------------------------------------------------------------------------------------------------
# The integration tier: the real geneML 1.3.2 in its helper environment
#
# `FUNSUITE_GENEML_ENV` names the environment `funsuite setup --tools geneml` creates. The sequences are small on purpose (the 6 kb synthetic
# fixture and a 60 kb fragment of Af293 chromosome 1, `tests/fixtures/gene_prediction/real/af293_chr1_frag60k.fasta`); the network is denied by the
# operating system where the platform has a sandbox for it.


def _real_environment() -> Path:
    raw = os.environ.get("FUNSUITE_GENEML_ENV")
    if not raw:
        pytest.skip("FUNSUITE_GENEML_ENV is not set: run `funsuite setup --tools geneml` and activate the environment afresh")
    return Path(raw)


@pytest.fixture
def real_geneml(monkeypatch):
    prefix = _real_environment()
    monkeypatch.setenv("FUNSUITE_GENEML_ENV", str(prefix))
    from funsuite_bgc_np.setup_tools import check_tool_health

    health = check_tool_health("geneml")
    if not health["ready"]:
        pytest.skip(f"geneML is not ready: {health['errors']}")
    return prefix


def _guard_of(path: Path):
    result = check_single_sequence_input(path, 1_192_580)
    assert result.accepted, result.messages()
    return result


def _outputs(out: Path) -> dict[str, bytes]:
    """The files a run's content is judged by: geneML's own GFF3, proteins and genes, the normalised copy and the candidates table."""
    names = [out / "raw" / "geneml" / n for n in ("geneml.gff3", "geneml.faa", "geneml.fna")]
    names += [out / "candidates" / n for n in ("geneml.gff3", "geneml.tsv")]
    return {p.name + ("" if p.parent.name == "geneml" else ".normalised"): p.read_bytes() for p in names if p.is_file()}


@pytest.mark.integration
class TestTheRealGeneml:
    def test_the_synthetic_sequence_gives_candidates_that_agree_with_the_log(self, tmp_path, real_geneml):
        guard_result = _guard_of(FIXTURES / "synthetic_single.fasta")
        result = gm.run_geneml(guard_result, tmp_path / "out", cpus=1, limit=limit(10))
        assert result.answered, result.reason
        assert result.run.method == "upstream:geneml@1.3.2" and result.run.model_sha256 == gm.GENEML_MODEL[1]
        assert result.run.parameters["threshold_mode"] == "fixed"  # 6,000 bp is under 100 kb
        assert result.transcripts == len(result.candidates) and result.genes == result.run.genes_called

    def test_a_sequence_with_no_gene_is_an_answer(self, tmp_path, real_geneml):
        source = tmp_path / "polya.fa"
        source.write_text(">polyA\n" + "A" * 3000 + "\n")
        result = gm.run_geneml(_guard_of(source), tmp_path / "out", cpus=1, limit=limit(10))
        assert result.answered and result.candidates == () and result.run.genes_called == 0

    def test_the_60_kb_fragment_candidates_translate_to_geneml_own_proteins(self, tmp_path, real_geneml):
        guard_result = _guard_of(REAL / "af293_chr1_frag60k.fasta")
        result = gm.run_geneml(guard_result, tmp_path / "out", cpus=2, limit=limit(15))
        assert result.answered, result.reason
        assert (result.transcripts, result.genes) == (36, 22)
        assert result.run.parameters["threshold_label"] == "fixed 0.5 (<100 kb)"
        checked = 0
        for candidate in result.candidates:
            derived = translate_segments(guard_result.sequence, candidate.strand, [(s.start, s.end) for s in candidate.segments])
            assert derived == candidate.protein, candidate.candidate_id
            checked += 1
        assert checked == 36
        variants = {c.attributes["transcript_variant"] for c in result.candidates}
        assert "PRIMARY" in variants and len(variants) > 1  # geneML's own classification, kept

    def test_a_rerun_is_identical_and_so_are_one_and_four_cpus(self, tmp_path, real_geneml):
        guard_result = _guard_of(REAL / "af293_chr1_frag60k.fasta")
        runs = {}
        for name, cpus in (("one", 1), ("again", 1), ("four", 4)):
            result = gm.run_geneml(guard_result, tmp_path / name, cpus=cpus, limit=limit(15))
            assert result.answered, result.reason
            runs[name] = _outputs(tmp_path / name)
        assert set(runs["one"]) == {"geneml.gff3", "geneml.faa", "geneml.fna", "geneml.gff3.normalised", "geneml.tsv.normalised"}
        assert runs["again"] == runs["one"], "a rerun differs"
        assert runs["four"] == runs["one"], "-c 4 differs from -c 1 (decision 17)"

    def test_the_run_needs_no_network(self, tmp_path, real_geneml):
        if sys.platform != "darwin" or not shutil.which("sandbox-exec"):
            pytest.skip("the operating system's network sandbox (sandbox-exec) is available on macOS only")
        profile = tmp_path / "deny-net.sb"
        profile.write_text("(version 1)\n(allow default)\n(deny network*)\n")
        out = tmp_path / "out"
        out.mkdir()
        script = tmp_path / "inner.py"
        script.write_text(
            "import sys\nfrom pathlib import Path\n"
            "from funsuite_bgc_np.gene_prediction import geneml\nfrom funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input\n"
            "from funsuite_bgc_np.reporting import TimeLimit\n"
            "g = check_single_sequence_input(Path(sys.argv[1]), 1192580)\n"
            "r = geneml.run_geneml(g, Path(sys.argv[2]), cpus=1, limit=TimeLimit.start('geneml', 10, tool='geneML'))\n"
            "print('ANSWERED' if r.answered else 'FAILED: ' + r.reason)\n"
        )
        done = subprocess.run(
            ["sandbox-exec", "-f", str(profile), sys.executable, str(script), str(FIXTURES / "synthetic_single.fasta"), str(out)],
            capture_output=True, text=True, timeout=600, env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
        )  # fmt: skip
        assert "ANSWERED" in done.stdout, done.stdout + done.stderr
