"""Gene Prediction's input guard and the skeleton of ``funsuite gene-prediction`` (T546).

``docs/gene_prediction.md`` §2 and §3. Synthetic inputs only (``tests/fixtures/gene_prediction/``, written by
``make_synthetic_fixtures.py``): the 81,849 bp and 1,192,581 bp cases are generated here. Nothing downloads and no tool runs.
"""

from __future__ import annotations

import hashlib
import importlib.util
import math
import re
import shutil
from pathlib import Path

import pytest

from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction import DEFAULT_STRATEGY, check_single_sequence_input
from funsuite_bgc_np.gene_prediction.input_guard import (
    GUARD_METHOD,
    IUPAC_DNA,
    REFUSAL_CODES,
    GuardResult,
)

# Gene Prediction always runs starfish's six gene families (T628, board decision 72): the chain is stood in for in every test of this module
pytestmark = pytest.mark.usefixtures("starfish_stand_in")

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "gene_prediction"
DEFAULT_LIMIT = TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"]


def _load_generator():
    spec = importlib.util.spec_from_file_location("make_synthetic_fixtures", FIXTURES / "make_synthetic_fixtures.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GENERATOR = _load_generator()


def _genbank(tmp_path: Path, length: int, name: str = "starship.gbk", seed: int = 7) -> tuple[Path, str]:
    sequence = GENERATOR.synthetic_sequence(length, seed)
    path = tmp_path / name
    GENERATOR.write_genbank(path, GENERATOR.genbank_record("SYN000010.1", sequence))
    return path, sequence


def _codes(result: GuardResult) -> list[str]:
    return [refusal.code for refusal in result.refusals]


# --------------------------------------------------------------------------------------------------------------------
# The limit and the defaults


class TestTheLimit:
    def test_the_default_is_one_and_a_half_times_the_largest_starship_rounded_up(self):
        """SSB002339.1, 795,053 bp, Starbase 0.4.0-pre: ceil(1.5 x 795,053) = ceil(1,192,579.5) (U3, the user's rule of 2026-10-29)."""
        assert DEFAULT_LIMIT == math.ceil(1.5 * 795_053) == 1_192_580
        assert re.fullmatch(r"\d+\.\d+\.\d+", TOOL_DEFAULTS["gene_prediction"]["policy_version"])  # moved by each card that changes a rule (T562: 1.1.0)
        # a constant of the code: the one setting the config has is `gene_prediction.max_sequence_bp` (T552, SETTABLE_KEYS_OF_FIXED_SECTIONS)
        assert "gene_prediction" in FIXED_SECTIONS

    def test_the_cli_option_takes_its_default_from_the_table(self):
        parser = build_parser()
        args = parser.parse_args(["gene-prediction", "folder", "--output-dir", "out"])
        assert args.max_sequence_bp == DEFAULT_LIMIT and args.strategy == DEFAULT_STRATEGY == "combined"
        for bad in ("0", "-5", "abc", "1.5"):
            with pytest.raises(SystemExit):
                parser.parse_args(["gene-prediction", "folder", "--output-dir", "out", "--max-sequence-bp", bad])

    @pytest.mark.parametrize("bad", [0, -1, True, 1.5, "1000"])
    def test_a_limit_below_one_is_a_caller_error_not_a_refusal(self, bad):
        with pytest.raises(ValueError, match="max_sequence_bp"):
            check_single_sequence_input(FIXTURES / "synthetic_single.gbk", bad)  # type: ignore[arg-type]


# --------------------------------------------------------------------------------------------------------------------
# The cases of the card's acceptance


class TestAcceptance:
    def test_an_81849_bp_record_passes(self, tmp_path):
        path, sequence = _genbank(tmp_path, 81_849)
        result = check_single_sequence_input(path, DEFAULT_LIMIT)
        assert result.accepted and result.refusals == () and result.messages() == []
        assert result.length == 81_849 and result.record_id == "SYN000010.1" and result.file_format == "genbank"
        assert result.sequence == sequence.upper() and result.sequence_sha256 == hashlib.sha256(sequence.upper().encode()).hexdigest()
        assert result.file_sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
        assert result.max_sequence_bp == DEFAULT_LIMIT and result.method == GUARD_METHOD
        assert result.sequence_file == path and result.given == path
        assert result.non_acgt_bp == 0

    def test_a_two_record_fasta_is_refused_and_its_count_is_named(self):
        path = FIXTURES / "synthetic_two_records.fasta"
        result = check_single_sequence_input(path, DEFAULT_LIMIT)
        assert not result.accepted and _codes(result) == ["record_count"]
        refusal = result.refusals[0]
        assert refusal.measured.startswith("2 records") and "SYN000002.1" in refusal.measured and "4,000 bp in all" in refusal.measured
        assert refusal.limit == "exactly 1 record" and refusal.option is None
        assert str(path) in refusal.message and "2 records" in refusal.message and "no option changes this rule" in refusal.message.lower()
        assert result.sequence is None and result.sequence_sha256 is None

    def test_a_1192581_bp_record_is_refused_at_the_default_and_passes_with_a_higher_limit(self, tmp_path):
        path, _ = _genbank(tmp_path, DEFAULT_LIMIT + 1)
        refused = check_single_sequence_input(path, DEFAULT_LIMIT)
        assert _codes(refused) == ["too_long"]
        refusal = refused.refusals[0]
        assert refusal.measured == "1,192,581 bp" and "1,192,580 bp" in refusal.limit
        assert refusal.option is not None and "--max-sequence-bp" in refusal.option
        # the message names the file, the measured value, the limit and the option that changes it
        for fragment in (str(path), "1,192,581 bp", "1,192,580 bp", "--max-sequence-bp"):
            assert fragment in refusal.message, fragment
        assert refused.length == DEFAULT_LIMIT + 1 and refused.max_sequence_bp == DEFAULT_LIMIT and refused.sequence is None
        passed = check_single_sequence_input(path, 1_200_000)
        assert passed.accepted and passed.length == DEFAULT_LIMIT + 1
        assert passed.max_sequence_bp == 1_200_000  # the value used is reported

    def test_the_limit_is_inclusive(self, tmp_path):
        exact, _ = _genbank(tmp_path, DEFAULT_LIMIT, name="exact.gbk", seed=1)
        assert check_single_sequence_input(exact, DEFAULT_LIMIT).accepted
        assert _codes(check_single_sequence_input(exact, DEFAULT_LIMIT - 1)) == ["too_long"]

    def test_an_annotated_genbank_is_refused(self):
        result = check_single_sequence_input(FIXTURES / "synthetic_annotated.gbk", DEFAULT_LIMIT)
        assert _codes(result) == ["existing_gene_models"]
        assert "1 gene, 1 mRNA, 1 CDS" in result.refusals[0].measured and "gene models" in result.refusals[0].message

    def test_a_folder_with_two_fasta_files_is_refused_and_the_first_is_not_picked(self, tmp_path):
        shutil.copy(FIXTURES / "synthetic_single.fasta", tmp_path / "a.fasta")
        shutil.copy(FIXTURES / "synthetic_single.fasta", tmp_path / "b.fasta")
        result = check_single_sequence_input(tmp_path, DEFAULT_LIMIT)
        assert _codes(result) == ["several_sequence_files"]
        refusal = result.refusals[0]
        assert "2 files (a.fasta, b.fasta)" in refusal.measured and "exactly 1" in refusal.limit
        assert refusal.option is not None and "--assembly" in refusal.option and str(tmp_path) in refusal.message
        assert result.sequence_file is None and result.sequence is None

    def test_iupac_codes_pass_in_either_case_and_the_sequence_is_uppercased(self):
        result = check_single_sequence_input(FIXTURES / "synthetic_iupac.fasta", DEFAULT_LIMIT)
        assert result.accepted
        assert result.sequence is not None and result.sequence == result.sequence.upper()
        assert result.sequence.startswith("ACGTNNRYSWKMBDHVACGTACGT")
        assert set(result.sequence) <= IUPAC_DNA and "NNNNNNNNNN" in result.sequence
        assert result.non_acgt_bp is not None and result.non_acgt_bp == sum(c not in "ACGT" for c in result.sequence)
        assert result.non_acgt_bp >= 10 + 8 + 2  # the ten Ns, RYSWKMBDHV and the two Ns of the start

    def test_a_protein_fasta_is_refused(self):
        result = check_single_sequence_input(FIXTURES / "synthetic_protein.fasta", DEFAULT_LIMIT)
        assert _codes(result) == ["alphabet"]
        refusal = result.refusals[0]
        assert "'L' at position 3" in refusal.measured  # M, K are IUPAC codes; L is the first amino acid that is not
        assert "amino acids" in refusal.message and "IUPAC DNA" in refusal.limit and refusal.option is None


# --------------------------------------------------------------------------------------------------------------------
# More rules, one by one


class TestFiles:
    def test_a_missing_path_is_refused_naming_it(self, tmp_path):
        result = check_single_sequence_input(tmp_path / "nowhere.gbk", DEFAULT_LIMIT)
        assert _codes(result) == ["not_found"] and str(tmp_path / "nowhere.gbk") in result.refusals[0].message

    def test_an_empty_folder_is_refused_and_a_folder_with_one_file_passes(self, tmp_path):
        folder = tmp_path / "sample"
        folder.mkdir()
        assert _codes(check_single_sequence_input(folder, DEFAULT_LIMIT)) == ["no_sequence_file"]
        (folder / "notes.txt").write_text("not a sequence file")
        assert _codes(check_single_sequence_input(folder, DEFAULT_LIMIT)) == ["no_sequence_file"]
        shutil.copy(FIXTURES / "synthetic_single.gbk", folder / "genome.GBK")  # the extension's case is ignored
        result = check_single_sequence_input(folder, DEFAULT_LIMIT)
        assert result.accepted and result.sequence_file == folder / "genome.GBK" and result.given == folder

    def test_a_genbank_and_a_fasta_in_one_folder_are_two_candidates(self, tmp_path):
        shutil.copy(FIXTURES / "synthetic_single.gbk", tmp_path / "x.gbk")
        shutil.copy(FIXTURES / "synthetic_single.fasta", tmp_path / "x.fasta")
        assert _codes(check_single_sequence_input(tmp_path, DEFAULT_LIMIT)) == ["several_sequence_files"]
        # --assembly names the one to read
        assert check_single_sequence_input(tmp_path / "x.fasta", DEFAULT_LIMIT).accepted

    def test_the_same_sequence_in_either_format_has_the_same_sha256(self):
        genbank = check_single_sequence_input(FIXTURES / "synthetic_single.gbk", DEFAULT_LIMIT)
        fasta = check_single_sequence_input(FIXTURES / "synthetic_single.fasta", DEFAULT_LIMIT)
        assert genbank.accepted and fasta.accepted and genbank.sequence == fasta.sequence
        assert genbank.sequence_sha256 == fasta.sequence_sha256 and genbank.file_sha256 != fasta.file_sha256

    def test_an_unknown_extension_is_refused(self, tmp_path):
        path = tmp_path / "genome.txt"
        shutil.copy(FIXTURES / "synthetic_single.fasta", path)
        result = check_single_sequence_input(path, DEFAULT_LIMIT)
        assert _codes(result) == ["unknown_format"] and ".txt" in result.refusals[0].message

    def test_a_gff3_beside_a_fasta_is_refused_in_both_input_modes(self, tmp_path):
        shutil.copy(FIXTURES / "synthetic_single.fasta", tmp_path / "genome.fasta")
        (tmp_path / "genome.gff3").write_text("##gff-version 3\n")
        by_folder = check_single_sequence_input(tmp_path, DEFAULT_LIMIT)
        by_file = check_single_sequence_input(tmp_path / "genome.fasta", DEFAULT_LIMIT)
        for result in (by_folder, by_file):
            assert _codes(result) == ["existing_gene_models"] and "genome.gff3" in result.refusals[0].measured
            assert result.sequence is None
        # a GFF3 of another name, beside an explicit --assembly file, is not that file's
        (tmp_path / "genome.gff3").rename(tmp_path / "other.gff3")
        assert check_single_sequence_input(tmp_path / "genome.fasta", DEFAULT_LIMIT).accepted
        assert _codes(check_single_sequence_input(tmp_path, DEFAULT_LIMIT)) == ["existing_gene_models"]  # but a folder's is

    def test_the_guard_changes_nothing(self, tmp_path):
        folder = tmp_path / "sample"
        folder.mkdir()
        shutil.copy(FIXTURES / "synthetic_single.gbk", folder / "genome.gbk")
        before = {p.name: p.read_bytes() for p in folder.iterdir()}
        check_single_sequence_input(folder, DEFAULT_LIMIT)
        assert {p.name: p.read_bytes() for p in folder.iterdir()} == before


class TestRecords:
    @pytest.mark.parametrize("name", ["empty.fasta", "empty.gbk"])
    def test_an_empty_file_has_no_record(self, tmp_path, name):
        path = tmp_path / name
        path.write_text("")
        result = check_single_sequence_input(path, DEFAULT_LIMIT)
        assert _codes(result) == ["record_count"] and result.refusals[0].measured == "0 records"

    def test_a_header_with_no_sequence_is_an_empty_record(self, tmp_path):
        path = tmp_path / "header_only.fasta"
        path.write_text(">SYN000099.1 nothing below\n")
        result = check_single_sequence_input(path, DEFAULT_LIMIT)
        assert _codes(result) == ["empty_sequence"] and result.refusals[0].measured == "0 bp"

    def test_a_genbank_record_whose_sequence_is_only_a_contig_line_has_no_sequence_data(self, tmp_path):
        """A CONTIG line in place of ORIGIN gives Biopython a record of the LOCUS length with no letters (UndefinedSequenceError)."""
        full, _ = _genbank(tmp_path, 500, name="full.gbk")
        text = full.read_text()
        path = tmp_path / "contig.gbk"
        path.write_text(text[: text.index("ORIGIN")] + "CONTIG      join(SYN000099.1:1..500)\n//\n")
        result = check_single_sequence_input(path, DEFAULT_LIMIT)
        assert _codes(result) == ["no_sequence"] and result.length == 500
        assert "no sequence data" in result.refusals[0].message and result.sequence is None

    def test_a_genbank_record_with_neither_origin_nor_contig_is_unreadable(self, tmp_path):
        full, _ = _genbank(tmp_path, 500, name="full.gbk")
        text = full.read_text()
        path = tmp_path / "truncated.gbk"
        path.write_text(text[: text.index("ORIGIN")] + "//\n")
        assert _codes(check_single_sequence_input(path, DEFAULT_LIMIT)) == ["unreadable"]

    def test_a_whole_genome_of_many_records_is_refused_with_its_count_and_total(self, tmp_path):
        path = tmp_path / "genome.fna"
        GENERATOR.write_fasta(path, [(f"chr{i}", "contig", GENERATOR.synthetic_sequence(1_000, i)) for i in range(1, 15)])
        result = check_single_sequence_input(path, DEFAULT_LIMIT)
        assert _codes(result) == ["record_count"]
        assert result.refusals[0].measured.startswith("14 records (chr1, chr2, chr3, ...; 14,000 bp in all)")

    def test_a_multi_record_genbank_is_refused(self, tmp_path):
        first, _ = _genbank(tmp_path, 1_000, name="first.gbk", seed=1)
        second, _ = _genbank(tmp_path, 1_000, name="second.gbk", seed=2)
        both = tmp_path / "both.gbk"
        both.write_text(first.read_text() + second.read_text())
        result = check_single_sequence_input(both, DEFAULT_LIMIT)
        assert _codes(result) == ["record_count"] and result.refusals[0].measured.startswith("2 records")

    def test_a_file_that_cannot_be_decoded_is_unreadable_and_a_refusal_not_a_crash(self, tmp_path):
        path = tmp_path / "binary.fasta"
        path.write_bytes(b">x\n\xff\xfe\x00ACGT\n")
        result = check_single_sequence_input(path, DEFAULT_LIMIT)
        assert _codes(result) == ["unreadable"] and "binary.fasta" in result.refusals[0].message


class TestAlphabet:
    def test_the_alphabet_is_the_iupac_dna_codes(self):
        assert set(IUPAC_DNA) == set("ACGTRYSWKMBDHVN")

    def test_the_first_offending_character_and_its_position_are_named(self, tmp_path):
        path = tmp_path / "bad.fasta"
        GENERATOR.write_fasta(path, [("SYN000097.1", "a digit and a star", "ACGTACGT5ACGT*ACGT")])
        result = check_single_sequence_input(path, DEFAULT_LIMIT)
        assert _codes(result) == ["alphabet"]
        assert result.refusals[0].measured == "2 character(s), the first '5' at position 9"
        assert "amino acids" not in result.refusals[0].message  # a digit and a star are not a protein

    def test_rna_is_refused_and_called_rna(self, tmp_path):
        path = tmp_path / "rna.fasta"
        GENERATOR.write_fasta(path, [("SYN000096.1", "RNA", "ACGUACGUACGU")])
        result = check_single_sequence_input(path, DEFAULT_LIMIT)
        assert _codes(result) == ["alphabet"] and "U is RNA" in result.refusals[0].message

    def test_a_record_of_only_n_has_no_a_c_g_or_t(self, tmp_path):
        path = tmp_path / "ns.fasta"
        GENERATOR.write_fasta(path, [("SYN000095.1", "all N", "N" * 500)])
        result = check_single_sequence_input(path, DEFAULT_LIMIT)
        assert _codes(result) == ["no_nucleotide"] and "no A, C, G or T" in result.refusals[0].message


class TestSeveralReasonsAtOnce:
    def test_a_too_long_annotated_record_lists_both_reasons(self, tmp_path):
        sequence = GENERATOR.synthetic_sequence(2_000, 3)
        path = tmp_path / "long_annotated.gbk"
        GENERATOR.write_genbank(path, GENERATOR.genbank_record("SYN000094.1", sequence, gene_models=True))
        result = check_single_sequence_input(path, 1_000)
        assert _codes(result) == ["too_long", "existing_gene_models"] and len(result.messages()) == 2

    def test_every_refusal_names_the_file_a_measured_value_a_limit_and_an_option_or_none(self, tmp_path):
        cases = [
            FIXTURES / "synthetic_two_records.fasta",
            FIXTURES / "synthetic_annotated.gbk",
            FIXTURES / "synthetic_protein.fasta",
            tmp_path / "nowhere.gbk",
        ]
        for case in cases:
            for refusal in check_single_sequence_input(case, DEFAULT_LIMIT).refusals:
                assert refusal.code in REFUSAL_CODES
                assert str(case) in refusal.message
                assert refusal.measured and refusal.limit and f"Measured: {refusal.measured}" in refusal.message
                assert f"Limit: {refusal.limit}" in refusal.message
                assert (f"Option: {refusal.option}" in refusal.message) if refusal.option else ("No option changes this rule." in refusal.message)


class TestTheOrganism:
    def test_a_genbank_gives_its_organism_fields_as_read(self):
        result = check_single_sequence_input(FIXTURES / "synthetic_single.gbk", DEFAULT_LIMIT)
        assert result.organism == {
            "organism": "synthetic construct",
            "taxonomy": ["other sequences", "artificial sequences"],
            "strain": "SYN-1",
            "tax_id": "taxon:32630",
        }

    def test_a_fasta_gives_none_and_nothing_is_taken_from_the_header(self):
        result = check_single_sequence_input(FIXTURES / "synthetic_single.fasta", DEFAULT_LIMIT)
        assert result.organism == {"organism": None, "taxonomy": [], "strain": None, "tax_id": None}


class TestTheFixtures:
    def test_the_committed_files_are_what_the_generator_writes(self, tmp_path):
        written = GENERATOR.write_all(tmp_path)
        assert sorted(p.name for p in written) == sorted(p.name for p in FIXTURES.iterdir() if p.suffix in {".gbk", ".fasta"})
        for path in written:
            assert (FIXTURES / path.name).read_bytes() == path.read_bytes(), path.name

    def test_the_generator_is_deterministic(self):
        assert GENERATOR.synthetic_sequence(500, 546) == GENERATOR.synthetic_sequence(500, 546)
        assert GENERATOR.synthetic_sequence(500, 546) != GENERATOR.synthetic_sequence(500, 547)


# --------------------------------------------------------------------------------------------------------------------
# The command


class TestTheCommand:
    def _run(self, capsys, tmp_path, *argv: str):
        # a run directory is named by the second and the process: one log directory per command, as one process runs several
        logs = tmp_path / f"logs{len(list(tmp_path.glob('logs*')))}"
        code = main(["gene-prediction", *argv, "--log-dir", str(logs)])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    def test_check_input_accepts_the_single_sequence_and_needs_no_output_dir(self, capsys, tmp_path):
        code, out, err = self._run(capsys, tmp_path, "--assembly", str(FIXTURES / "synthetic_single.gbk"), "--check-input")
        assert code == 0 and err == ""
        assert "Step 0/5 — Gene Prediction" in out and "SYN000001.1" in out and "6,000 bp" in out
        assert f"limit {DEFAULT_LIMIT:,} bp" in out and "sha256" in out
        assert "Step 0/5 complete" not in out  # the check is not a Gene Prediction run
        assert (tmp_path / "logs0").is_dir()

    def test_check_input_refuses_with_exit_1_and_each_reason_on_stderr(self, capsys, tmp_path):
        code, out, err = self._run(capsys, tmp_path, "--assembly", str(FIXTURES / "synthetic_two_records.fasta"), "--check-input")
        assert code == 1
        assert "2 records" in err and "synthetic_two_records.fasta" in err and "Limit: exactly 1 record" in err
        assert "Step 0/5 failed — Gene Prediction" in out and "record_count" in out

    def test_check_input_reports_the_limit_it_was_given(self, capsys, tmp_path):
        small = ["--max-sequence-bp", "5000"]
        code, _, err = self._run(capsys, tmp_path, "--assembly", str(FIXTURES / "synthetic_single.gbk"), "--check-input", *small)
        assert code == 1 and "6,000 bp" in err and "5,000 bp" in err and "--max-sequence-bp" in err
        code, out, _ = self._run(capsys, tmp_path, "--assembly", str(FIXTURES / "synthetic_single.gbk"), "--check-input", "--max-sequence-bp", "6000")
        assert code == 0 and "limit 6,000 bp" in out

    def test_the_default_strategy_verifies_its_tools_before_anything_runs(self, capsys, tmp_path):
        """T559 built ``combined``: a run of it with the tools not installed fails upfront naming ``funsuite setup``, before the guard and before any prediction."""
        output = tmp_path / "gp"
        with pytest.raises(RuntimeError, match="funsuite setup"):
            self._run(capsys, tmp_path, "--assembly", str(FIXTURES / "synthetic_single.fasta"), "--output-dir", str(output))
        assert not output.exists()

    def test_a_run_of_a_strategy_with_no_runner_checks_the_input_then_fails(self, capsys, tmp_path, monkeypatch):
        """A registered strategy with no runner (none is left, so one is simulated): the guard runs, then the step fails and writes nothing."""
        monkeypatch.setattr("funsuite_bgc_np.cli.runnable_strategies", lambda: ("geneml",))
        output = tmp_path / "gp"
        code, out, err = self._run(capsys, tmp_path, "--assembly", str(FIXTURES / "synthetic_single.fasta"), "--output-dir", str(output))
        assert code == 1
        assert "SYN000001.1" in out  # the guard accepted the input
        assert "'combined' cannot run" in err and "has no runner" in err and "strategies that can run: geneml" in err
        assert "Step 0/5 failed — Gene Prediction" in out
        assert not output.exists()  # nothing is predicted and nothing is written but the run log

    def test_a_run_with_a_refused_input_stops_at_the_guard(self, capsys, tmp_path, monkeypatch):
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *a, **k: None)  # the tools of `combined` are not installed here: the guard is what is tested
        code, out, err = self._run(capsys, tmp_path, "--assembly", str(FIXTURES / "synthetic_annotated.gbk"), "--output-dir", str(tmp_path / "gp"))
        assert code == 1 and "gene models" in err and "no gene-prediction strategy" not in err

    def test_a_sample_folder_is_the_input(self, capsys, tmp_path):
        folder = tmp_path / "sample"
        folder.mkdir()
        shutil.copy(FIXTURES / "synthetic_single.gbk", folder / "genome.gbk")
        code, out, _ = self._run(capsys, tmp_path, str(folder), "--check-input")
        assert code == 0 and "genome.gbk" in out
        shutil.copy(FIXTURES / "synthetic_single.fasta", folder / "genome.fasta")
        code, _, err = self._run(capsys, tmp_path, str(folder), "--check-input")
        assert code == 1 and "2 files (genome.fasta, genome.gbk)" in err

    def test_a_mistyped_input_makes_no_results_directory_for_its_logs(self, capsys, tmp_path, monkeypatch):
        """As for the other commands (T129): the run logs go beside ``--output-dir`` only once the input exists; a mistyped input
        logs to logs/ in the current directory and leaves the output directory unmade."""
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *a, **k: None)  # the tools of `combined` are not installed here: the guard is what is tested
        monkeypatch.delenv("FUNSUITE_LOG_DIR", raising=False)
        output = tmp_path / "gp"
        code = main(["gene-prediction", "--assembly", str(tmp_path / "nowhere.gbk"), "--output-dir", str(output)])
        err = capsys.readouterr().err
        assert code == 1 and "does not exist" in err
        assert not output.exists() and (tmp_path / "logs").is_dir()

    @pytest.mark.parametrize(
        "argv",
        [
            [],  # neither a folder nor --assembly
            ["folder", "--assembly", "file.gbk", "--check-input"],  # both
            ["--assembly", "file.gbk"],  # no --output-dir and no --check-input
        ],
    )
    def test_a_usage_error_exits_2_before_any_work(self, capsys, tmp_path, argv):
        with pytest.raises(SystemExit) as stop:
            main(["gene-prediction", *argv, "--log-dir", str(tmp_path / "logs")])
        assert stop.value.code == 2
        capsys.readouterr()
        assert not (tmp_path / "logs").exists()

    def test_the_command_is_step_0s_and_its_help_starts_with_the_title(self):
        subcommands = next(a for a in build_parser()._actions if hasattr(a, "_choices_actions"))
        helps = {action.dest: action.help for action in subcommands._choices_actions}
        assert helps["gene-prediction"].startswith("Gene Prediction: ")
        assert next(iter(subcommands.choices)) == "gene-prediction"
