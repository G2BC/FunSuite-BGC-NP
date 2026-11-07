"""Gene Prediction: the Tiberius runner, ``funsuite tiberius`` and the single-predictor strategy ``tiberius`` (T550, ``docs/gene_prediction.md`` §4.2).

The runner follows the shape T549 set for geneML (``tests/test_geneml_runner.py``). The unit tier runs FunSuite's side of the contract against a stand-in
``python`` in a fake helper environment that writes files in the format of the real tool (``tests/gene_prediction_runner_testkit.py``): the command line (the
local-weights form, never ``--model_cfg``), the gzip input, the environment, the guards on the chunk length (the clamp that Tiberius applies to a plain file
shorter than its ``seq_len``), the normalised copy, the candidates and the proteins they translate to, the failures and the three paths. The integration tier at
the end runs the real Tiberius v2.0.9 in its helper environment (``FUNSUITE_TIBERIUS_ENV``, weights in ``FUNSUITE_TIBERIUS_DIR``) on the T546 synthetic sequence
and on a 60 kb fragment of *Aspergillus fumigatus* Af293 chromosome 1, shows that a plain 50 kb file *is* clamped (so the guard is needed) and that the gzip
copy is not, and denies the network to the process by the operating system where the platform allows it.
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
from funsuite_bgc_np.gene_prediction import tiberius as tb
from funsuite_bgc_np.gene_prediction.candidates import candidates_from_models, normalise_gff3
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.runner import CONSOLE_FILE, PredictorError, fasta_text, read_fasta
from funsuite_bgc_np.gene_prediction.strategies import PREDICTOR_RUNNERS, run_single_predictor_strategy, runnable_strategies
from funsuite_bgc_np.reporting import TimeLimit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_runner_testkit import (  # noqa: E402
    CLAMP_CONSOLE,
    fake_tiberius_environment,
    make_sequence,
    tiberius_gff3,
    tiberius_log,
    tiberius_proteins,
    translate_segments,
    write_scenario,
)

# Gene Prediction always runs starfish's six gene families (T628, board decision 72): the chain is stood in for in every test of this module
pytestmark = pytest.mark.usefixtures("starfish_stand_in")

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "gene_prediction"
REAL = FIXTURES / "real"
SEQID = "SYN000001.1"
SEQ_LEN = 100_080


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
    """A fake helper environment (FUNSUITE_TIBERIUS_ENV), fake weights with their own pin, the model's configuration, and a scenario writer."""
    prefix = fake_tiberius_environment(tmp_path)
    monkeypatch.setenv("FUNSUITE_TIBERIUS_ENV", str(prefix))
    weights = tmp_path / "fungi" / "weights.h5"
    weights.parent.mkdir()
    weights.write_bytes(b"stand-in weights")
    monkeypatch.setattr(tb, "weights_path", lambda root=None: weights)
    pins = dict(tb.TIBERIUS_MODEL_FILES)
    pins[tb.TIBERIUS_WEIGHTS_FILE] = (weights.stat().st_size, hashlib.sha256(weights.read_bytes()).hexdigest())
    monkeypatch.setattr(tb, "TIBERIUS_MODEL_FILES", pins)
    monkeypatch.setattr(tb, "tiberius_model_arguments", lambda root=None: ["--model", str(weights.parent), "--seq_len", str(SEQ_LEN), "--no_softmasking"])
    monkeypatch.setattr(tb, "read_model_config", lambda root=None: {"default_seq_len": SEQ_LEN, "softmasking": False, "clamsa": False, "weights_url": "x"})
    monkeypatch.setattr(tb, "distribution_version", lambda python, distribution: tb.TIBERIUS_VERSION)
    calls = tmp_path / "calls.jsonl"
    scenario_file = tmp_path / "scenario.json"
    monkeypatch.setenv("FAKE_PREDICTOR_SCENARIO", str(scenario_file))
    sequence, genes = sequence_and_genes

    class Fake:
        env = prefix
        weights_file = weights
        call_log = calls

        @staticmethod
        def scenario(**changes: Any) -> Path:
            scenario: dict[str, Any] = {
                "tool": "tiberius",
                "calls": str(calls),
                "gff3": tiberius_gff3(SEQID, genes),
                "gtf": "# gtf\n",
                "faa": tiberius_proteins(SEQID, genes),
                "fna": ">g1_t1\nATG\n",
                "console": "2026-10-29 22:48:38,373 - nvidia-smi not found. Cannot auto-detect GPU memory.\nBatch size is set to the default value of 16.\n",
                "log": tiberius_log(genes=2, nucleotides=len(sequence), seqid=SEQID),
            }
            scenario.update(changes)
            return write_scenario(scenario_file, **scenario)

        @staticmethod
        def calls_made() -> list[dict[str, Any]]:
            return [json.loads(line) for line in calls.read_text().splitlines()] if calls.is_file() else []

    return Fake


def limit(minutes: float = 5) -> TimeLimit:
    return TimeLimit.start("tiberius", minutes, tool="Tiberius (test)")


def run(guard_result, out: Path, *, cpus: int = 2, minutes: float = 5, required: bool = True):
    return tb.run_tiberius(guard_result, out, cpus=cpus, limit=limit(minutes), required=required)


# --------------------------------------------------------------------------------------------------------------------
# The log and the guards on the chunk length


class TestTheLog:
    def test_a_finished_run_gives_its_settings_and_counts(self):
        log = tb.parse_tiberius_log(tiberius_log(genes=13, nucleotides=50_000))
        assert (log.maximal_chunk_length, log.chunk_length, log.clamped_chunk_length) == (SEQ_LEN, SEQ_LEN, None)
        assert (log.batch_size, log.minimum_sequence_length, log.softmasking, log.hmm_parallel_factor) == (16, 1000, "False", 278)
        assert (log.genes_predicted, log.genes_after_postprocessing, log.annotated_sequences, log.annotated_nt) == (13, 13, 1, 50_000)
        assert log.group_chunk_lengths == (SEQ_LEN,) and log.peak_memory_gib == 1.24
        assert log.model_path == "/assets/tiberius/fungi"

    def test_a_short_sequence_has_a_shorter_group_chunk_which_is_not_the_clamp(self):
        """``annotate_genome`` pads a short sequence to a divisor-friendly length of its own (5,004 for 3,000 bp, measured); the settings stay 100,080."""
        log = tb.parse_tiberius_log(tiberius_log(genes=0, nucleotides=3000, group_chunk=5004))
        assert log.group_chunk_lengths == (5004,) and log.chunk_length == log.maximal_chunk_length == SEQ_LEN
        assert tb.chunk_length_problems(log, "", SEQ_LEN) == []

    def test_a_skipped_sequence_is_zero_annotated_sequences(self):
        log = tb.parse_tiberius_log(tiberius_log(sequences=0, nucleotides=0))
        assert (log.annotated_sequences, log.annotated_nt, log.genes_after_postprocessing, log.group_chunk_lengths) == (0, 0, 0, ())

    @pytest.mark.parametrize(
        "text",
        [tiberius_log(finished=False), "", "> chunk length: 100080\n"],
    )
    def test_a_log_that_is_not_a_finished_run_is_refused(self, text):
        with pytest.raises(PredictorError, match="not that of a finished run"):
            tb.parse_tiberius_log(text)

    def test_a_real_log_is_read(self):
        """The log of the real run on the 60 kb fragment of Af293 chromosome 1 (2026-10-29), as Tiberius v2.0.9 wrote it (the run's paths replaced by /run)."""
        log = tb.parse_tiberius_log((REAL / "tiberius_real_60kb_log.txt").read_text(encoding="utf-8"))
        assert (log.maximal_chunk_length, log.chunk_length, log.clamped_chunk_length, log.batch_size) == (SEQ_LEN, SEQ_LEN, None, 16)
        assert (log.genes_after_postprocessing, log.annotated_sequences, log.annotated_nt) == (14, 1, 60_000)
        assert tb.chunk_length_problems(log, "", SEQ_LEN) == []


class TestTheClampGuard:
    GOOD = tiberius_log(genes=2)

    def test_a_run_at_the_models_chunk_length_has_no_problem(self):
        assert tb.chunk_length_problems(tb.parse_tiberius_log(self.GOOD), "Batch size is set to the default value of 16.\n", SEQ_LEN) == []

    def test_the_clamp_message_of_the_console_is_a_problem(self):
        console = CLAMP_CONSOLE.format(length=50_000, clamped=49_986)
        problems = tb.chunk_length_problems(tb.parse_tiberius_log(self.GOOD), console, SEQ_LEN)
        assert len(problems) == 1 and "clamped its chunk length" in problems[0] and "clamping seq_len to 49986" in problems[0]

    def test_a_clamped_log_is_a_problem_by_each_of_its_signs(self):
        log = tb.parse_tiberius_log(tiberius_log(genes=2, maximal_chunk=49_986, clamped=49_986))
        problems = tb.chunk_length_problems(log, CLAMP_CONSOLE.format(length=50_000, clamped=49_986), SEQ_LEN)
        text = "\n".join(problems)
        assert "clamped its chunk length" in text and "clamped to 49986" in text and "maximal chunk length of 49986, not the model's default_seq_len 100080" in text
        assert len(problems) == 3

    def test_a_chunk_length_other_than_the_models_is_a_problem_even_without_a_clamp(self):
        log = tb.parse_tiberius_log(tiberius_log(genes=2, maximal_chunk=SEQ_LEN, chunk=200_160))
        (problem,) = tb.chunk_length_problems(log, "", SEQ_LEN)
        assert "chunk length of 200160, not the model's default_seq_len 100080" in problem

    def test_the_message_and_the_log_line_are_what_tiberius_v2_0_9_says(self):
        """Read from ``tiberius/main.py`` at the tag (``clamp_seq_len_to_genome`` and ``run_tiberius``)."""
        assert tb.CLAMP_MESSAGE == "clamping seq_len" and tb.CLAMPED_LOG_LINE == "chunk length (clamped to longest contig)"


# --------------------------------------------------------------------------------------------------------------------
# The command line


class TestTheCommand:
    def test_the_command_is_the_local_weights_form_and_never_model_cfg(self):
        arguments = ["--model", "/assets/fungi", "--seq_len", "100080", "--no_softmasking"]
        command = tb.tiberius_python_command(Path("/env/bin/python"), Path("/in/s.fa.gz"), Path("/out/raw/tiberius"), arguments)
        assert command == [
            "/env/bin/python", "-I", "-m", "tiberius.main", "--genome", "/in/s.fa.gz", *arguments,
            "--out", "/out/raw/tiberius/tiberius.gff3", "/out/raw/tiberius/tiberius.gtf",
            "--protseq", "/out/raw/tiberius/tiberius.faa", "--codingseq", "/out/raw/tiberius/tiberius.cds.fna",
        ]  # fmt: skip
        assert "--model_cfg" not in command and "--batch_size" not in command and "--min_genome_seqlen" not in command

    def test_the_flags_are_the_ones_tiberius_v2_0_9_has(self):
        """Read from ``python -m tiberius.main --help`` at v2.0.9: --genome, --model, --out (several paths), --protseq, --codingseq, --seq_len, --no_softmasking."""
        accepted = {"--genome", "--model", "--out", "--protseq", "--codingseq", "--seq_len", "--no_softmasking"}
        command = tb.tiberius_python_command(Path("/p"), Path("/g.fa.gz"), Path("/r"), ["--model", "/m", "--seq_len", "100080", "--no_softmasking"])
        assert {part for part in command if part.startswith("--")} == accepted


# --------------------------------------------------------------------------------------------------------------------
# The normalised copy and the candidates


class TestTheCandidates:
    def _models(self, tmp_path, sequence, genes):
        raw = tmp_path / "raw.gff3"
        raw.write_text(tiberius_gff3(SEQID, genes), encoding="utf-8")
        assert len(read_gff3_gene_models(raw).cds_groups) == 4  # as written, every exon is a CDS of its own for FunSuite's reader (T409)
        normalised = normalise_gff3(raw, tmp_path / "tiberius.gff3", tool="Tiberius")
        return normalised, read_gff3_gene_models(normalised.path)

    def test_the_cds_lines_of_a_transcript_share_one_id_and_nothing_else_changes(self, tmp_path, sequence_and_genes):
        sequence, genes = sequence_and_genes
        normalised, models = self._models(tmp_path, sequence, genes)
        assert sorted(models.cds_groups) == ["g1_t1_CDS", "g2_t1_CDS"] and models.transcripts_with_several_cds() == []
        assert normalised.renamed_attributes == 0 and normalised.shared_cds_ids == 4 and normalised.scores == {}  # Tiberius gives no score
        raw_lines = (tmp_path / "raw.gff3").read_text().splitlines()
        for old, new in zip(raw_lines, normalised.path.read_text().splitlines(), strict=True):
            assert old.split("\t")[:8] == new.split("\t")[:8]

    def test_the_candidates_translate_to_the_proteins_the_tool_reported(self, tmp_path, sequence_and_genes):
        sequence, genes = sequence_and_genes
        normalised, models = self._models(tmp_path, sequence, genes)
        proteins_file = tmp_path / "tiberius.faa"
        proteins_file.write_text(tiberius_proteins(SEQID, genes))
        proteins = read_fasta(proteins_file, key=tb._transcript_key)
        assert list(proteins) == ["g1_t1", "g2_t1"]
        found = candidates_from_models(
            models, tool="tiberius", method="upstream:tiberius@2.0.9", seqid=SEQID, length=len(sequence), source=normalised.path, proteins=proteins
        )
        assert [(c.candidate_id, c.gene_id, c.strand, c.score) for c in found] == [("g1_t1", "g1", 1, None), ("g2_t1", "g2", -1, None)]
        for candidate, gene in zip(found, genes, strict=True):
            assert [(s.start, s.end) for s in candidate.segments] == list(gene.segments)
            derived = translate_segments(sequence, candidate.strand, [(s.start, s.end) for s in candidate.segments])
            assert derived == candidate.protein == gene.protein

    def test_the_protein_key_is_the_transcript_of_tiberius_header(self):
        assert tb._transcript_key("g12|g12_t1|Af293_chr1_200001_260000:4856-6096(+)") == "g12_t1"
        assert tb._transcript_key("plain") == "plain"


# --------------------------------------------------------------------------------------------------------------------
# The run


class TestTheRun:
    def test_a_run_answers_with_the_candidates_and_the_files(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        result = run(guard, out, cpus=3)
        assert result.answered and result.transcripts == 2 and result.genes == 2 and len(result.candidates) == 2
        raw = out / "raw" / "tiberius"
        for name in ("tiberius.gff3", "tiberius.gtf", "tiberius.faa", "tiberius.cds.fna", "tiberius.log", CONSOLE_FILE):
            assert (raw / name).is_file(), name
        for name in ("tiberius.gff3", "tiberius.tsv", "tiberius.run.json"):
            assert (out / "candidates" / name).is_file(), name
        assert "ID=g1_t1.CDS.1" in (raw / "tiberius.gff3").read_text()  # Tiberius' own file is kept as written
        assert "ID=g1_t1_CDS;" in (out / "candidates" / "tiberius.gff3").read_text()
        assert not (raw / "tmp").exists()  # the directory Tiberius extracts its genome into is removed
        assert set(result.files) >= {"sequence", "raw_gff3", "raw_gtf", "raw_proteins", "raw_coding", "raw_log", "normalised_gff3", "candidates_tsv", "run_json"}

    def test_the_genome_is_given_as_a_gzip_file_with_the_same_bytes_every_time(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        run(guard, out)
        run(guard, out)
        first, second = fake.calls_made()
        info = first["genome"]
        assert info["gzip"] and info["genome"].endswith(f"{SEQID}.fa.gz")
        assert info["text"] == fasta_text(guard.record_id, guard.sequence)  # the guard's uppercased sequence, nothing else
        assert second["genome"]["sha256"] == info["sha256"]
        header = (out / "input" / f"{SEQID}.fa.gz").read_bytes()
        assert header[:4] == b"\x1f\x8b\x08\x00" and header[4:8] == b"\x00\x00\x00\x00"  # no name flag, mtime 0

    def test_the_run_record_is_the_reports_and_carries_the_provenance(self, tmp_path, fake, guard):
        fake.scenario()
        result = run(guard, tmp_path / "out", cpus=3)
        record = result.run
        assert isinstance(record, GenePredictorRun)
        assert (record.tool, record.label, record.role, record.state, record.required) == ("tiberius", "Tiberius", "predictor", "answered", True)
        assert record.method == "upstream:tiberius@2.0.9" and record.version == "2.0.9" and record.commit == tb.TIBERIUS_COMMIT
        assert record.model_name == "fungi" and record.model_sha256 == hashlib.sha256(fake.weights_file.read_bytes()).hexdigest()
        assert record.genes_called == 2 and record.raw_dir == "raw/tiberius" and record.wall_time_s is not None
        assert record.argv[1:4] == ["-I", "-m", "tiberius.main"] and "--model_cfg" not in record.argv
        facts = record.parameters
        assert (facts["chunk_length"], facts["maximal_chunk_length"], facts["default_seq_len"], facts["clamped"]) == (SEQ_LEN, SEQ_LEN, SEQ_LEN, False)
        assert (facts["batch_size"], facts["group_chunk_lengths"], facts["input_format"]) == (16, [SEQ_LEN], "fasta.gz")
        assert facts["genes_after_postprocessing"] == 2 and facts["annotated_sequences"] == 1 and facts["transcripts"] == 2
        assert facts["normalisation"]["cds_lines_given_a_transcript_id"] == 4 and facts["input_sha256"] == hashlib.sha256((tmp_path / "out" / "input" / f"{SEQID}.fa.gz").read_bytes()).hexdigest()
        assert "chunk length 100080" in (record.note or "") and "batch size 16" in (record.note or "")
        assert GenePredictorRun.model_validate(json.loads(json.dumps(record.model_dump(mode="json")))) == record

    def test_the_candidates_translate_to_the_proteins_of_the_run(self, tmp_path, fake, guard, sequence_and_genes):
        sequence, genes = sequence_and_genes
        fake.scenario()
        result = run(guard, tmp_path / "out")
        for candidate, gene in zip(result.candidates, genes, strict=True):
            assert translate_segments(sequence, candidate.strand, [(s.start, s.end) for s in candidate.segments]) == candidate.protein == gene.protein

    def test_the_process_environment(self, tmp_path, fake, guard):
        fake.scenario(tmp_leftover=True)
        out = tmp_path / "out"
        run(guard, out, cpus=3)
        (call,) = fake.calls_made()
        raw = out / "raw" / "tiberius"
        env = call["env"]
        assert env["PATH"].split(os.pathsep)[0] == str(fake.env / "bin")
        assert "PYTHONPATH" not in env and "PYTHONHOME" not in env
        assert env["OMP_NUM_THREADS"] == "3" and env["TF_NUM_INTRAOP_THREADS"] == "3" and env["TF_NUM_INTEROP_THREADS"] == "3"
        assert env["TMPDIR"] == str(raw / "tmp") and not (raw / "tmp" / "leftover.tmp").exists()
        assert call["cwd"] in (str(raw), str(raw.resolve()))
        assert call["argv"][:3] == ["-I", "-m", "tiberius.main"] and "--model_cfg" not in call["argv"]

    def test_a_rerun_holds_only_its_own_files_and_its_outputs_are_identical(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        run(guard, out)
        first = {p: p.read_bytes() for p in (out / "candidates").glob("tiberius.*") if p.suffix != ".json"}
        (out / "raw" / "tiberius" / "stale.txt").write_text("from an earlier run")
        (out / "candidates" / "tiberius.old").write_text("from an earlier run")
        run(guard, out)
        assert not (out / "raw" / "tiberius" / "stale.txt").exists() and not (out / "candidates" / "tiberius.old").exists()
        assert {p: p.read_bytes() for p in (out / "candidates").glob("tiberius.*") if p.suffix != ".json"} == first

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
                if p.is_file() and p.name not in (CONSOLE_FILE, "tiberius.run.json")
            }
        assert outputs[1] == outputs[4]
        threads = [call["env"]["TF_NUM_INTRAOP_THREADS"] for call in fake.calls_made()]
        assert threads == ["1", "4"]  # the CPUs asked for did reach the process; the output did not depend on them

    def test_the_run_opens_no_connection(self, tmp_path, fake, guard, monkeypatch):
        def refuse(*args, **kwargs):
            raise AssertionError(f"network access attempted: {args!r}")

        monkeypatch.setattr(socket.socket, "connect", refuse)
        monkeypatch.setattr(socket.socket, "connect_ex", refuse)
        monkeypatch.setattr(socket, "create_connection", refuse)
        monkeypatch.setattr(socket, "getaddrinfo", refuse)
        monkeypatch.setattr(urllib.request, "urlopen", refuse)
        fake.scenario()
        assert run(guard, tmp_path / "out").answered

    def test_no_gene_is_an_answer_a_gff3_with_its_header_only(self, tmp_path, fake, guard):
        """Checked on a poly-A input: exit 0, the log says 0 genes in 1 annotated sequence, the GFF3 holds ``##gff-version 3`` and the protein file is empty."""
        fake.scenario(gff3="##gff-version 3\n", faa="", log=tiberius_log(genes=0, nucleotides=3000, group_chunk=5004))
        result = run(guard, tmp_path / "out")
        assert result.answered and result.candidates == () and result.run.genes_called == 0
        assert result.run.parameters["group_chunk_lengths"] == [5004]

    def test_the_two_formats_tiberius_writes_are_both_kept(self, tmp_path, fake, guard):
        fake.scenario()
        result = run(guard, tmp_path / "out")
        assert result.files["raw_gtf"].read_text() == "# gtf\n"


class TestFailures:
    def _failed(self, result, *needles: str):
        assert not result.answered and result.run.state == "failed" and result.candidates == ()
        for needle in needles:
            assert needle in result.reason, (needle, result.reason)
        assert result.run.required is True and result.run.method == "upstream:tiberius@2.0.9" and result.run.genes_called is None
        return result

    def test_a_non_zero_exit_fails_the_run_with_the_last_lines(self, tmp_path, fake, guard):
        fake.scenario(exit=1, console="2026-10-29 - The model weights could not be downloaded\n")
        self._failed(run(guard, tmp_path / "out"), "exited with status 1", "could not be downloaded")
        assert json.loads((tmp_path / "out" / "candidates" / "tiberius.run.json").read_text())["run"]["state"] == "failed"
        assert not (tmp_path / "out" / "raw" / "tiberius" / "tmp").exists()

    def test_the_time_limit_kills_the_run_and_names_its_key(self, tmp_path, fake, guard):
        fake.scenario(sleep=30)
        self._failed(run(guard, tmp_path / "out", minutes=0.02), "did not finish within its time limit", "was stopped")

    def test_a_clamped_run_fails_even_though_the_input_was_gzip(self, tmp_path, fake, guard):
        """The guard on the run: if Tiberius clamped, the result depends on the input's length and is not used."""
        fake.scenario(
            console=CLAMP_CONSOLE.format(length=guard.length, clamped=2988),
            log=tiberius_log(genes=2, maximal_chunk=2988, clamped=2988),
        )
        result = self._failed(run(guard, tmp_path / "out"), "clamped its chunk length", "clamping seq_len to 2988")
        assert result.run.parameters["clamped"] is True and result.run.parameters["maximal_chunk_length"] == 2988

    def test_a_chunk_length_other_than_the_models_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(log=tiberius_log(genes=2, maximal_chunk=SEQ_LEN, chunk=50_040))
        self._failed(run(guard, tmp_path / "out"), "chunk length of 50040, not the model's default_seq_len 100080")

    def test_a_sequence_tiberius_skipped_is_not_an_answer(self, tmp_path, fake, guard):
        """Under ``--min_genome_seqlen`` (1000 bp) Tiberius exits 0, writes no GFF3 and logs ``annotated sequences: 0``."""
        fake.scenario(gff3=None, faa="", log=tiberius_log(sequences=0, nucleotides=0))
        self._failed(run(guard, tmp_path / "out"), "annotated 0 sequence(s)", "minimum size of 1,000 bp", "was not predicted on")

    def test_a_log_that_cannot_be_accounted_for_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(log=tiberius_log(genes=2, finished=False))
        self._failed(run(guard, tmp_path / "out"), "not that of a finished run")

    def test_a_missing_log_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(log=None)
        self._failed(run(guard, tmp_path / "out"), "wrote no log")

    def test_counts_that_disagree_with_the_gff3_fail_the_run(self, tmp_path, fake, guard):
        fake.scenario(log=tiberius_log(genes=5, after=5, nucleotides=guard.length))
        self._failed(run(guard, tmp_path / "out"), "reports 5 genes after postprocessing", "holds 2 genes with 2 transcripts")

    def test_a_missing_gff3_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(gff3=None, log=tiberius_log(genes=2, nucleotides=guard.length))
        self._failed(run(guard, tmp_path / "out"), "wrote no GFF3")

    def test_a_transcript_on_another_sequence_fails_the_run(self, tmp_path, fake, guard, sequence_and_genes):
        _, genes = sequence_and_genes
        fake.scenario(gff3=tiberius_gff3("OTHER.1", genes))
        self._failed(run(guard, tmp_path / "out"), "not on the input sequence")

    def test_the_weights_are_checked_by_their_sha256(self, tmp_path, fake, guard):
        fake.scenario()
        fake.weights_file.write_bytes(b"other weights!!!!")
        result = self._failed(run(guard, tmp_path / "out"), "not the pinned")
        assert "funsuite setup --tools tiberius" in result.reason and fake.calls_made() == []

    def test_a_different_version_than_the_pinned_one_fails_the_run(self, tmp_path, fake, guard, monkeypatch):
        fake.scenario()
        monkeypatch.setattr(tb, "distribution_version", lambda python, distribution: "2.1.0")
        result = self._failed(run(guard, tmp_path / "out"), "2.1.0 is in the helper environment, but 2.0.9 is pinned")
        assert result.run.version == "2.1.0" and fake.calls_made() == []

    def test_missing_weights_are_a_failed_run_naming_the_setup_command(self, tmp_path, fake, guard, monkeypatch):
        def refuse(root=None):
            raise RuntimeError("Tiberius is not installed:\n  - The Tiberius weights file is missing. Run 'funsuite setup --tools tiberius'")

        monkeypatch.setattr(tb, "tiberius_model_arguments", refuse)
        self._failed(run(guard, tmp_path / "out"), "funsuite setup --tools tiberius")
        assert fake.calls_made() == []

    def test_an_unset_environment_is_a_failed_run_naming_the_setup_command(self, tmp_path, guard, monkeypatch):
        monkeypatch.delenv("FUNSUITE_TIBERIUS_ENV", raising=False)
        result = run(guard, tmp_path / "out")
        assert not result.answered and "funsuite setup --tools tiberius" in result.reason and "FUNSUITE_TIBERIUS_ENV" in result.reason

    def test_a_required_flag_is_recorded(self, tmp_path, fake, guard):
        fake.scenario(exit=1)
        assert run(guard, tmp_path / "out", required=False).run.required is False


# --------------------------------------------------------------------------------------------------------------------
# The strategy, the command and the Snakemake side


class TestTheStrategy:
    def test_tiberius_is_a_single_predictor_strategy_that_can_run(self):
        assert "tiberius" in runnable_strategies() and PREDICTOR_RUNNERS["tiberius"] is tb.run_tiberius

    def test_the_strategy_marks_its_predictor_required(self, tmp_path, fake, guard):
        fake.scenario()
        result = run_single_predictor_strategy("tiberius", guard, tmp_path / "out", cpus=2, limit=limit())
        assert result.answered and result.run.required is True

    def test_the_time_limit_key_exists(self):
        assert TOOL_TIMEOUTS_MIN["tiberius"] == 1440


class TestTheCommands:
    def _main(self, capsys, tmp_path, *argv: str):
        logs = tmp_path / f"logs{len(list(tmp_path.glob('logs*')))}"
        code = main([*argv, "--log-dir", str(logs)])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    @pytest.fixture(autouse=True)
    def _preflight(self, monkeypatch):
        from funsuite_bgc_np import cli

        self.checked: list[str] = []
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, **kwargs: self.checked.append(tool))

    def test_funsuite_tiberius_runs_the_predictor_and_writes_the_candidates(self, capsys, tmp_path, fake):
        fake.scenario()
        out = tmp_path / "out"
        source = _write_fasta(tmp_path, make_sequence()[0])
        code, stdout, stderr = self._main(capsys, tmp_path, "tiberius", "--assembly", str(source), "--output-dir", str(out), "--cpus", "2")
        assert code == 0, stderr
        assert self.checked == ["tiberius"]
        assert "Step 0/5 — Gene Prediction" in stdout and "Tiberius 2.0.9 proposed 2 transcript(s) in 2 gene(s)" in stdout
        assert "chunk length 100080, batch size 16, not clamped" in stdout and "upstream:tiberius@2.0.9" in stdout
        assert "alone stops at its candidates" in stderr  # the standalone command gates nothing: it says so and names the command that does
        assert (out / "candidates" / "tiberius.tsv").is_file() and (out / "raw" / "tiberius" / "tiberius.gff3").is_file()

    def test_gene_prediction_with_the_strategy_tiberius_runs_the_same_predictor(self, capsys, tmp_path, fake):
        fake.scenario()
        out = tmp_path / "out"
        source = _write_fasta(tmp_path, make_sequence()[0])
        code, stdout, _ = self._main(capsys, tmp_path, "gene-prediction", "--assembly", str(source), "--output-dir", str(out), "--strategy", "tiberius")
        assert code == 0 and self.checked == ["tiberius", "starfish"] and "2 transcript(s) in 2 gene(s)" in stdout
        assert (out / "candidates" / "tiberius.tsv").is_file()
        # the strategy goes on to the gate (T551): both stand-in genes are intact, so they are kept, tagged and written with the report
        report = json.loads((out / "gene_prediction.json").read_text())
        assert report["strategy"] == "tiberius" and [g["locus_tag"] for g in report["genes"]] == ["SYN000001.1_g00010", "SYN000001.1_g00020"]
        assert report["predictors"][0]["label"] == "Tiberius" and report["step_status"]["level"] == "complete"
        assert (out / "input.gbk").is_file() and (out / "input.gff3").is_file() and (out / "input.faa").is_file()

    def test_a_clamped_run_fails_the_step_with_exit_1_and_the_reason(self, capsys, tmp_path, fake):
        sequence = make_sequence()[0]
        fake.scenario(console=CLAMP_CONSOLE.format(length=len(sequence), clamped=2988), log=tiberius_log(genes=2, maximal_chunk=2988, clamped=2988))
        out = tmp_path / "out"
        code, stdout, stderr = self._main(capsys, tmp_path, "tiberius", "--assembly", str(_write_fasta(tmp_path, sequence)), "--output-dir", str(out))
        assert code == 1 and "Tiberius failed" in stderr and "clamped its chunk length" in stderr
        assert "Step 0/5 failed — Gene Prediction" in stdout

    def test_the_commands_take_their_time_limits_from_the_table(self):
        parser = build_parser()
        assert parser.parse_args(["tiberius", "f", "--output-dir", "o"]).timeout_min == TOOL_TIMEOUTS_MIN["tiberius"]

    def test_the_standalone_command_needs_one_input_and_an_output_dir(self, capsys, tmp_path):
        for argv in (["tiberius"], ["tiberius", "--assembly", "x.fa"], ["tiberius", "folder", "--assembly", "x.fa", "--output-dir", "o"]):
            with pytest.raises(SystemExit) as stop:
                main([*argv, "--log-dir", str(tmp_path / "l")])
            assert stop.value.code == 2
            capsys.readouterr()


class TestTheWorkflowSide:
    @pytest.fixture(autouse=True)
    def _scripts_on_the_path(self, monkeypatch):
        monkeypatch.syspath_prepend(str(REPO_ROOT / "workflow" / "scripts"))

    def test_the_adapter_and_the_strategy_are_registered(self):
        from factory import StrategyFactory, ToolAdapterFactory

        assert "tiberius" in ToolAdapterFactory.list_tools()
        assert StrategyFactory.list_gene_prediction_strategies() == ["annevo", "combined", "combined_evm", "geneml", "helixer", "tiberius", "vipsania"]
        assert StrategyFactory.get_gene_prediction_strategy("tiberius").name == "tiberius"

    def test_the_adapter_runs_funsuite_tiberius_and_the_cli_accepts_what_it_emits(self, tmp_path):
        from unittest import mock

        from factory import ToolAdapterFactory

        adapter = ToolAdapterFactory.get_adapter("tiberius", timeout_min=45)
        source = tmp_path / "starship.fa"
        source.write_text(">s\nACGT\n")
        with mock.patch.object(adapter, "_execute_command") as execute:
            result = adapter.run(source, tmp_path / "out", config={"max_sequence_bp": 5000}, threads=3, log_file=tmp_path / "logs" / "tiberius.log")
        command = execute.call_args.args[0]
        assert command[:3] == ["funsuite", "tiberius", "--assembly"] and command[-2:] == ["--log-dir", str(tmp_path / "logs")]
        args = build_parser().parse_args(command[1:])
        assert (args.command, args.cpus, args.timeout_min, args.max_sequence_bp, args.assembly) == ("tiberius", 3, 45.0, 5000, str(source))
        assert result == tmp_path / "out" / "candidates" / "tiberius.tsv"

    def test_the_strategy_runs_funsuite_gene_prediction_with_its_name(self, tmp_path):
        from unittest import mock

        from factory import StrategyFactory

        strategy = StrategyFactory.get_gene_prediction_strategy("tiberius")
        source = tmp_path / "starship.fa"
        source.write_text(">s\nACGT\n")
        with mock.patch("strategies.base.run_logged_command", return_value=0) as run_logged:
            result = strategy.predict(source, tmp_path / "out", config={"timeout_min": 30}, threads=2, log_file=tmp_path / "logs" / "gp.log")
        command = run_logged.call_args.args[0]
        assert command[:3] == ["funsuite", "gene-prediction", "--assembly"] and command[command.index("--strategy") + 1] == "tiberius"
        args = build_parser().parse_args(command[1:])
        assert (args.command, args.strategy, args.cpus, args.timeout_min) == ("gene-prediction", "tiberius", 2, 30.0)
        assert result == tmp_path / "out" / "candidates" / "tiberius.tsv"


# --------------------------------------------------------------------------------------------------------------------
# The integration tier: the real Tiberius v2.0.9 in its helper environment
#
# `FUNSUITE_TIBERIUS_ENV` names the environment `funsuite setup --tools tiberius` creates and `FUNSUITE_TIBERIUS_DIR` the weights it installs. The sequences are
# small on purpose (the 6 kb synthetic fixture, a poly-A input, and the 60 kb fragment of Af293 chromosome 1 with a 50 kb slice of it).


@pytest.fixture
def real_tiberius(monkeypatch):
    if not os.environ.get("FUNSUITE_TIBERIUS_ENV"):
        pytest.skip("FUNSUITE_TIBERIUS_ENV is not set: run `funsuite setup --tools tiberius` and activate the environment afresh")
    from funsuite_bgc_np.setup_tools import check_tool_health

    health = check_tool_health("tiberius")
    if not health["ready"]:
        pytest.skip(f"Tiberius is not ready: {health['errors']}")


def _guard_of(path: Path):
    result = check_single_sequence_input(path, 1_192_580)
    assert result.accepted, result.messages()
    return result


def _outputs(out: Path) -> dict[str, bytes]:
    """The files a run's content is judged by: Tiberius' GFF3, GTF, proteins and coding sequences, the normalised copy and the candidates table (not its log,
    which names the temporary directory)."""
    names = [out / "raw" / "tiberius" / n for n in ("tiberius.gff3", "tiberius.gtf", "tiberius.faa", "tiberius.cds.fna")]
    names += [out / "candidates" / n for n in ("tiberius.gff3", "tiberius.tsv")]
    return {p.name + ("" if p.parent.name == "tiberius" else ".normalised"): p.read_bytes() for p in names if p.is_file()}


@pytest.mark.integration
class TestTheRealTiberius:
    def test_the_60_kb_fragment_runs_at_the_models_chunk_length_and_translates_to_tiberius_proteins(self, tmp_path, real_tiberius):
        guard_result = _guard_of(REAL / "af293_chr1_frag60k.fasta")
        result = tb.run_tiberius(guard_result, tmp_path / "out", cpus=2, limit=limit(15))
        assert result.answered, result.reason
        facts = result.run.parameters
        assert (facts["chunk_length"], facts["maximal_chunk_length"], facts["clamped"]) == (SEQ_LEN, SEQ_LEN, False)  # 60 kb < 100,080 and still no clamp
        assert "clamping seq_len" not in (tmp_path / "out" / "raw" / "tiberius" / CONSOLE_FILE).read_text()
        assert facts["batch_size"] == 16 and facts["annotated_sequences"] == 1
        assert (result.transcripts, result.genes) == (14, 14) and result.run.method == "upstream:tiberius@2.0.9"
        assert result.run.model_sha256 == tb.TIBERIUS_MODEL_FILES[tb.TIBERIUS_WEIGHTS_FILE][1]
        for candidate in result.candidates:
            derived = translate_segments(guard_result.sequence, candidate.strand, [(s.start, s.end) for s in candidate.segments])
            assert derived == candidate.protein, candidate.candidate_id
        assert not (tmp_path / "out" / "raw" / "tiberius" / "tmp").exists()

    def test_a_plain_file_of_50_kb_is_clamped_and_its_gzip_copy_is_not(self, tmp_path, real_tiberius):
        """Shows the guard is needed: the same sequence, plain, makes Tiberius clamp ``seq_len`` to its length (issue #115); the runner's gzip copy does not."""
        guard_result = _guard_of(_write_slice(tmp_path, REAL / "af293_chr1_frag60k.fasta", 50_000))
        plain = tmp_path / "plain" / "s50k.fa"
        plain.parent.mkdir()
        plain.write_text(fasta_text(guard_result.record_id, guard_result.sequence))
        done, log, console = _tiberius_directly(tmp_path / "plain", plain)
        assert done.returncode == 0 and tb.CLAMP_MESSAGE in console and "clamping seq_len to 49986" in console
        parsed = tb.parse_tiberius_log(log)
        assert parsed.clamped_chunk_length == 49_986 and parsed.maximal_chunk_length == 49_986
        problems = tb.chunk_length_problems(parsed, console, SEQ_LEN)
        assert problems, "the guard must fail the run that clamped"
        # the runner gives the gzip copy: no clamp, the model's chunk length
        result = tb.run_tiberius(guard_result, tmp_path / "gz", cpus=2, limit=limit(15))
        assert result.answered, result.reason
        assert result.run.parameters["maximal_chunk_length"] == SEQ_LEN and not result.run.parameters["clamped"]

    def test_a_sequence_without_a_gene_is_an_answer_and_a_sequence_under_1000_bp_is_not(self, tmp_path, real_tiberius):
        polya = tmp_path / "polya.fa"
        polya.write_text(">polyA\n" + "A" * 3000 + "\n")
        result = tb.run_tiberius(_guard_of(polya), tmp_path / "polya_out", cpus=1, limit=limit(10))
        assert result.answered and result.candidates == () and result.run.genes_called == 0
        tiny = tmp_path / "tiny.fa"
        tiny.write_text(">tiny\n" + "ACGTTGCAAC" * 80 + "\n")
        skipped = tb.run_tiberius(_guard_of(tiny), tmp_path / "tiny_out", cpus=1, limit=limit(10))
        assert not skipped.answered and "annotated 0 sequence(s)" in skipped.reason and "minimum size of 1,000 bp" in skipped.reason

    def test_a_rerun_is_identical_and_so_are_one_and_four_cpus(self, tmp_path, real_tiberius):
        guard_result = _guard_of(REAL / "af293_chr1_frag60k.fasta")
        runs = {}
        for name, cpus in (("one", 1), ("again", 1), ("four", 4)):
            result = tb.run_tiberius(guard_result, tmp_path / name, cpus=cpus, limit=limit(15))
            assert result.answered, result.reason
            runs[name] = _outputs(tmp_path / name)
        assert set(runs["one"]) == {"tiberius.gff3", "tiberius.gtf", "tiberius.faa", "tiberius.cds.fna", "tiberius.gff3.normalised", "tiberius.tsv.normalised"}
        assert runs["again"] == runs["one"], "a rerun differs"
        assert runs["four"] == runs["one"], "4 CPUs differ from 1 (decision 17)"

    def test_the_run_needs_no_network(self, tmp_path, real_tiberius):
        if sys.platform != "darwin" or not shutil.which("sandbox-exec"):
            pytest.skip("the operating system's network sandbox (sandbox-exec) is available on macOS only")
        profile = tmp_path / "deny-net.sb"
        profile.write_text("(version 1)\n(allow default)\n(deny network*)\n")
        out = tmp_path / "out"
        out.mkdir()
        script = tmp_path / "inner.py"
        script.write_text(
            "import sys\nfrom pathlib import Path\n"
            "from funsuite_bgc_np.gene_prediction import tiberius\nfrom funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input\n"
            "from funsuite_bgc_np.reporting import TimeLimit\n"
            "g = check_single_sequence_input(Path(sys.argv[1]), 1192580)\n"
            "r = tiberius.run_tiberius(g, Path(sys.argv[2]), cpus=1, limit=TimeLimit.start('tiberius', 10, tool='Tiberius'))\n"
            "print('ANSWERED' if r.answered else 'FAILED: ' + r.reason)\n"
        )
        done = subprocess.run(
            ["sandbox-exec", "-f", str(profile), sys.executable, str(script), str(FIXTURES / "synthetic_single.fasta"), str(out)],
            capture_output=True, text=True, timeout=600, env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
        )  # fmt: skip
        assert "ANSWERED" in done.stdout, done.stdout + done.stderr


def _write_slice(directory: Path, source: Path, length: int) -> Path:
    """The first ``length`` bases of the one record of ``source`` as a FASTA file named ``s50k``."""
    sequence = "".join(source.read_text().split("\n", 1)[1].split())[:length]
    path = directory / "slice.fasta"
    path.write_text(fasta_text("s50k", sequence))
    return path


def _tiberius_directly(directory: Path, genome: Path) -> tuple[subprocess.CompletedProcess, str, str]:
    """Tiberius started by hand with the arguments of the runner on a plain file (what the runner never does): its console and log."""
    python = tb.tiberius_env_python()
    assert python is not None
    arguments = tb.tiberius_model_arguments()
    raw = directory / "raw"
    raw.mkdir(exist_ok=True)
    (raw / "tmp").mkdir(exist_ok=True)
    from funsuite_bgc_np.gene_prediction.runner import predictor_environment

    done = subprocess.run(
        tb.tiberius_python_command(python, genome, raw, arguments),
        env=predictor_environment(python.parent, 2, {"TMPDIR": str(raw / "tmp")}),
        cwd=raw, capture_output=True, text=True, timeout=900,
    )  # fmt: skip
    return done, (raw / "tiberius.log").read_text(), done.stdout + done.stderr
