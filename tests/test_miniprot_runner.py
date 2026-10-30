"""Step 0 · Gene Prediction: miniprot's alignment of the protein evidence (T558, ``docs/gene_prediction.md`` section 4.9).

The unit tier runs FunSuite's side of the contract against a stand-in ``miniprot`` command whose every output is a **real output of miniprot 0.18-r281**
(``tests/fixtures/gene_prediction/real/miniprot_af293_locus3k/``, ``tests/miniprot_testkit.py``): the two commands and their options, the environment, the time limit, the
extraction of the pre-selected OrthoDB proteins from the partition, the reading of the log, the tables, the track, the failures and the three paths (the command, the Snakemake adapter
and the strategy registry). The parse, the classes and the lesion rules have their own files (``test_miniprot_parse.py``, ``test_gene_prediction_lesions.py``). The integration tier at
the end runs the real miniprot in its helper environment (``FUNSUITE_MINIPROT_ENV``) on the six windows, at 1 and 4 threads.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np import cli
from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.models import GenePredictorRun
from funsuite_bgc_np.defaults import TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.gene_prediction.candidates import CANDIDATE_TSV_COLUMNS
from funsuite_bgc_np.gene_prediction import METAEUK_TOOLS, MINIPROT_TOOLS, STRATEGY_TOOLS, evidence as ev, miniprot as mp
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.strategies import PREDICTOR_RUNNERS
from funsuite_bgc_np.reporting import TimeLimit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_runner_testkit import policy_at_least  # noqa: E402
from miniprot_testkit import fake_miniprot_environment, read_calls, write_scenario  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL = REPO_ROOT / "tests" / "fixtures" / "gene_prediction" / "real"
WINDOWS = REAL / "miniprot_af293_locus3k"
LIGHT = REAL / "metaeuk_af293_frag60k"
CONTIG = "lesion_stop"
#: A miniature of the OrthoDB partition: four records in OrthoDB's own format (``>id<TAB>organism id``, the sequence on one line).
PARTITION_TEXT = (
    ">100_0:000001\t100_0\nMKLVAA\n"
    ">200_0:000002\t200_0\nMSTNPKPQRKTKRNTNRRPQDVKFPGG\n"
    ">200_0:000003\t200_0\nMAAAKK\n"
    ">300_0:000004\t300_0\nMGGGSS\n"
)


def limit(minutes: float = 30) -> TimeLimit:
    return TimeLimit.start("miniprot", minutes, tool="miniprot test")


def write_preselection(output_dir: Path, ids: list[str], *, contig: str = CONTIG, length: int = 3000, state: str = "answered") -> None:
    """What ``funsuite metaeuk`` leaves for miniprot: the pre-selection and MetaEuk's run record (only the parts miniprot reads)."""
    evidence = output_dir / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    rows = ["\t".join(ev.PRESELECTION_COLUMNS)] + [f"{identifier}\t{ev.orthodb_organism(identifier)}\t1\t100\t1e-20\tno" for identifier in ids]
    (evidence / "metaeuk_preselection.tsv").write_text("\n".join(rows) + "\n")
    record = {"run": {"state": state, "parameters": {"contig": contig, "input_length_bp": length}}}
    (evidence / "metaeuk.run.json").write_text(json.dumps(record))


@pytest.fixture
def window_file(tmp_path):
    """The window's FASTA copied alone: the input guard refuses a sequence with a GFF3 beside it, and the fixture directory holds miniprot's GFF3 of each window."""
    folder = tmp_path / "starship"
    folder.mkdir()
    return Path(shutil.copy(WINDOWS / f"{CONTIG}.fa", folder / f"{CONTIG}.fa"))


@pytest.fixture
def guard(window_file):
    return check_single_sequence_input(window_file, 1_192_580)


@pytest.fixture
def stage(tmp_path, monkeypatch):
    """A fake helper environment, the evidence stand-ins (the light set is the 16 proteins the windows hit, the partition a four-record miniature) and a scenario writer."""
    prefix = fake_miniprot_environment(tmp_path)
    monkeypatch.setenv("FUNSUITE_MINIPROT_ENV", str(prefix))
    partition = tmp_path / "orthodb" / "v13.0" / "Pezizomycotina_odb13.fa"
    partition.parent.mkdir(parents=True)
    partition.write_text(PARTITION_TEXT)
    monkeypatch.setattr(mp, "partition_path", lambda root=None: partition)
    monkeypatch.setattr(mp, "light_set_path", lambda root=None: LIGHT / "targets.faa")
    monkeypatch.setattr(mp, "light_table_path", lambda root=None: LIGHT / "light_set.subset.tsv")
    monkeypatch.setattr(mp, "orthodb_problems", lambda root=None, deep=False: [])
    monkeypatch.setattr(mp, "evidence_problems", lambda root=None, deep=False: [])
    calls = tmp_path / "calls.jsonl"
    scenario_file = tmp_path / "scenario.json"
    monkeypatch.setenv("FAKE_MINIPROT_SCENARIO", str(scenario_file))

    class Stage:
        env = prefix
        call_log = calls
        out = tmp_path / "out"
        partition_file = partition

        @staticmethod
        def scenario(gff: str = CONTIG, **overrides):
            scenario = {"calls": str(calls), "gff": gff if Path(gff).is_absolute() else str(WINDOWS / f"{gff}.gff"), "log": str(WINDOWS / "miniprot_log.txt")}
            scenario.update(overrides)
            return write_scenario(scenario_file, **scenario)

        @staticmethod
        def prepare(ids=("200_0:000002", "100_0:000001"), **kwargs):
            write_preselection(Stage.out, list(ids), **kwargs)

        @staticmethod
        def calls_made():
            return read_calls(calls)

    return Stage


class TestTheRun:
    def test_a_run_aligns_the_evidence_and_leaves_the_layout_and_an_answered_record(self, stage, guard):
        stage.scenario()
        stage.prepare()
        result = mp.run_miniprot(guard, stage.out, cpus=3, limit=limit())
        assert result.answered, result.reason
        run = result.run
        assert (run.tool, run.label, run.role, run.state, run.required) == ("miniprot", "miniprot", "protein_evidence", "answered", True)
        assert (run.method, run.version, run.commit) == ("upstream:miniprot@0.18-r281", "0.18-r281", mp.MINIPROT_COMMIT)
        assert run.genes_called is None and run.raw_dir == "raw/miniprot" and run.wall_time_s is not None
        for relative in (
            "input/lesion_stop.fa", "raw/miniprot/alignments.gff", "raw/miniprot/console.txt", "evidence/miniprot_orthodb_proteins.faa", "evidence/miniprot_alignments.tsv",
            "evidence/miniprot_lesions.tsv", "evidence/miniprot_protein_alignments.gff3", "evidence/miniprot.run.json", "candidates/miniprot.tsv",
        ):
            assert (stage.out / relative).is_file(), relative
        assert not (stage.out / "raw" / "miniprot" / "work").exists()  # the index is removed
        assert (stage.out / "raw" / "miniprot" / "alignments.gff").read_text() == (WINDOWS / "lesion_stop.gff").read_text()  # miniprot's own file, unchanged
        assert set(result.files) >= {"alignments_tsv", "lesions_tsv", "evm_track_gff3", "candidates_tsv", "run_json", "orthodb_proteins", "raw_alignments"}
        recorded = json.loads((stage.out / "evidence" / "miniprot.run.json").read_text())
        assert GenePredictorRun.model_validate(recorded["run"]) == run and recorded["alignments"] == 11

    def test_the_two_commands_and_their_options(self, stage, guard):
        stage.scenario()
        stage.prepare()
        result = mp.run_miniprot(guard, stage.out, cpus=3, limit=limit())
        index, align = stage.calls_made()
        binary = str(stage.env / "bin" / "miniprot")
        assert result.run.argv == [binary, *align["argv"]]
        mpi = str(stage.out / "raw" / "miniprot" / "work" / "genome.mpi")
        assert index["argv"] == ["-t", "3", "-T", "1", "-d", mpi, str(stage.out / "input" / "lesion_stop.fa")]
        assert align["argv"] == [
            "-t", "3", "--gff", "--outs", "0.3", "-p", "0.3", "-N", "100", "--outn", "100", "-G", "10000", mpi, str(LIGHT / "targets.faa"),
            str(stage.out / "evidence" / "miniprot_orthodb_proteins.faa"),
        ]
        joined = " ".join(align["argv"] + index["argv"])
        assert "--min-intron" not in joined and " -I" not in joined and "--aln" not in joined  # the intron size is -G, named; MetaEuk's --min-intron 1 appears nowhere
        assert Path(index["cwd"]) == stage.out / "raw" / "miniprot"
        assert index["env"]["PATH"].split(os.pathsep)[0] == str(stage.env / "bin") and "PYTHONPATH" not in index["env"] and index["env"]["OMP_NUM_THREADS"] == "3"

    def test_the_options_are_recorded_with_their_reasons(self, stage, guard):
        stage.scenario()
        stage.prepare()
        parameters = mp.run_miniprot(guard, stage.out, cpus=2, limit=limit()).run.parameters
        options = {item["option"]: item for item in parameters["options"]}
        assert set(options) == {"-T", "--outs", "-p", "-N", "--outn", "-G"} and options["-G"]["value"] == "10000" and "3,478" in options["-G"]["why"]
        assert parameters["translation_table"] == 1 and parameters["threads"] == 2 and parameters["contig"] == CONTIG and parameters["input_length_bp"] == 3000
        assert parameters["miniprot_log"] == {"version": "0.18-r281", "real_time_s": 0.066, "cpu_time_s": 0.062, "peak_rss_gb": 0.067}
        assert set(parameters["commands"]) == {"index", "align"} and set(parameters["wall_time_s"]) == {"index", "align"}

    def test_the_tables_the_track_and_the_counts(self, stage, guard):
        stage.scenario()
        stage.prepare()
        result = mp.run_miniprot(guard, stage.out, cpus=2, limit=limit())
        p = result.run.parameters
        assert (p["alignments"], p["proteins_aligned"]) == (11, 11)
        # the 11 alignments are partial hits of long proteins (0.50 to 0.62 of them), so none reaches the 0.8 that makes an alignment intact; two are flagged only by single-reference sites
        assert p["alignments_by_class"] == {"intact": 0, "partial": 3, "lesion_called": 6, "lesion_unconfirmed": 2}
        assert p["alignments_by_set"] == {"light_set": 11}
        lesions = p["lesions"]
        assert (lesions["min_organisms"], lesions["window_nt"], lesions["min_fraction"], lesions["flagged_alignments"], lesions["sites"], lesions["sites_in_calls"], lesions["sites_unconfirmed"]) == (
            2, 10, 0.5, 8, 9, 6, 3,
        )
        assert (lesions["candidate_calls"], lesions["sites_low_fraction"], lesions["calls_under_fraction"]) == (1, 0, [])
        assert lesions["calls"] == [
            {"id": "LC001", "start": 1906, "end": 1908, "strand": 1, "signals": ["internal_stop"], "organisms": 4, "sites": 6, "alignments_flagging": 6, "alignments_covering": 11, "fraction": 0.5455}
        ]
        assert lesions["lesion_alignments"] == 6 == len(result.lesion_alignments) and len(result.lesion_calls) == 1
        rows = [line.split("\t") for line in (stage.out / "evidence" / "miniprot_alignments.tsv").read_text().splitlines()]
        assert tuple(rows[0]) == mp.ALIGNMENT_COLUMNS and len(rows) == 12 and all(len(row) == len(mp.ALIGNMENT_COLUMNS) for row in rows)
        classes = [row[rows[0].index("class")] for row in rows[1:]]
        assert classes.count("partial") == 3 and classes.count("lesion_called") == 6 and classes.count("lesion_unconfirmed") == 2
        called = [row for row in rows[1:] if row[rows[0].index("lesion_calls")]]
        assert len(called) == 6 and {row[rows[0].index("lesion_calls")] for row in called} == {"LC001"}
        sites = [line.split("\t") for line in (stage.out / "evidence" / "miniprot_lesions.tsv").read_text().splitlines()]
        assert tuple(sites[0]) == mp.LESION_COLUMNS and len(sites) == 10
        assert sum(1 for row in sites[1:] if row[0] == "LC001") == 6 and sum(1 for row in sites[1:] if not row[0]) == 3
        assert sites[1][sites[0].index("call_flagging")] in ("", "6") and {row[sites[0].index("call_covering")] for row in sites[1:] if row[0]} == {"11"}
        status = sites[0].index("status")
        assert [row[status] for row in sites[1:]].count("called") == 6 and [row[status] for row in sites[1:]].count("unconfirmed_few_organisms") == 3
        assert {row[sites[0].index("call_fraction")] for row in sites[1:] if row[0]} == {"0.5455"} and {row[sites[0].index("candidate")] for row in sites[1:] if row[0]} == {"LC001"}
        track = (stage.out / "evidence" / "miniprot_protein_alignments.gff3").read_text().splitlines()
        assert track == ["##gff-version 3"]  # no intact alignment, so no row
        assert (stage.out / "candidates" / "miniprot.tsv").read_text().splitlines() == ["\t".join(CANDIDATE_TSV_COLUMNS)]  # no alignment of these windows reaches a stop codon

    def test_a_candidate_under_the_support_fraction_is_unconfirmed_with_its_fraction_recorded(self, stage, tmp_path):
        """T580 on the real deleted-base window: the first call is flagged by 8 of the 11 alignments that span it, the second by 3 of 11."""
        folder = tmp_path / "frameshift_window"
        folder.mkdir()
        shutil.copy(WINDOWS / "lesion_frameshift.fa", folder / "lesion_frameshift.fa")
        guard = check_single_sequence_input(folder / "lesion_frameshift.fa", 1_192_580)
        stage.scenario("lesion_frameshift")
        stage.prepare(contig="lesion_frameshift", length=2999)
        result = mp.run_miniprot(guard, stage.out, cpus=1, limit=limit())
        assert result.answered, result.reason
        lesions = result.run.parameters["lesions"]
        assert [(c["id"], c["alignments_flagging"], c["alignments_covering"], c["fraction"]) for c in lesions["calls"]] == [("LC001", 8, 11, 0.7273)]
        assert [(c["id"], c["start"], c["end"], c["organisms"], c["alignments_flagging"], c["alignments_covering"], c["fraction"]) for c in lesions["calls_under_fraction"]] == [
            ("LC002", 1306, 1307, 3, 3, 11, 0.2727)
        ]
        assert (lesions["candidate_calls"], lesions["sites_in_calls"], lesions["sites_low_fraction"], lesions["sites_unconfirmed"], lesions["lesion_alignments"]) == (2, 8, 3, 5, 8)
        assert result.run.parameters["alignments_by_class"]["lesion_called"] == 8 and result.run.parameters["alignments_by_class"]["lesion_unconfirmed"] == 3
        assert [call.call_id for call in result.lesion_calls] == ["LC001"] and len(result.lesion_alignments) == 8  # the gate is given the confirmed call alone
        assert "1 candidate call(s) under the support fraction 0.5" in (result.run.note or "")
        table = [line.split("\t") for line in (stage.out / "evidence" / "miniprot_lesions.tsv").read_text().splitlines()]
        header = table[0]
        under = [row for row in table[1:] if row[header.index("status")] == "unconfirmed_low_fraction"]
        assert len(under) == 3 and {(r[header.index("call")], r[header.index("candidate")], r[header.index("call_fraction")]) for r in under} == {("", "LC002", "0.2727")}
        alignments = [line.split("\t") for line in (stage.out / "evidence" / "miniprot_alignments.tsv").read_text().splitlines()]
        assert {row[alignments[0].index("lesion_calls")] for row in alignments[1:]} == {"", "LC001"}  # no alignment names the candidate that was not confirmed

    def test_a_fraction_of_zero_is_the_rule_of_the_card_t558_alone(self, stage, tmp_path, monkeypatch):
        folder = tmp_path / "frameshift_window"
        folder.mkdir()
        shutil.copy(WINDOWS / "lesion_frameshift.fa", folder / "lesion_frameshift.fa")
        guard = check_single_sequence_input(folder / "lesion_frameshift.fa", 1_192_580)
        stage.scenario("lesion_frameshift")
        stage.prepare(contig="lesion_frameshift", length=2999)
        monkeypatch.setitem(TOOL_DEFAULTS["gene_prediction"]["miniprot"], "lesion_min_fraction", 0.0)
        result = mp.run_miniprot(guard, stage.out, cpus=1, limit=limit())
        lesions = result.run.parameters["lesions"]
        assert [c["id"] for c in lesions["calls"]] == ["LC001", "LC002"] and lesions["calls_under_fraction"] == [] and lesions["min_fraction"] == 0.0
        assert len(result.lesion_alignments) == 11 and result.run.parameters["alignments_by_class"]["lesion_unconfirmed"] == 0

    def test_the_coverage_that_makes_an_alignment_intact_is_a_setting(self, stage, tmp_path, monkeypatch):
        folder = tmp_path / "intact_window"
        folder.mkdir()
        shutil.copy(WINDOWS / "lesion_intact.fa", folder / "lesion_intact.fa")
        guard = check_single_sequence_input(folder / "lesion_intact.fa", 1_192_580)
        stage.scenario("lesion_intact")
        stage.prepare(contig="lesion_intact", length=3000)
        monkeypatch.setitem(TOOL_DEFAULTS["gene_prediction"]["miniprot"], "intact_min_query_coverage", 0.5)
        result = mp.run_miniprot(guard, stage.out, cpus=1, limit=limit())
        assert result.run.parameters["alignments_by_class"]["intact"] == 10 and result.run.parameters["intact_min_query_coverage"] == 0.5
        track = (stage.out / "evidence" / "miniprot_protein_alignments.gff3").read_text().splitlines()
        assert len(track) - 1 == sum(len(a.exons) for a in result.alignments if result.classes[a.alignment_id] == "intact") > 10

    def test_the_orthodb_proteins_are_those_of_the_preselection_verbatim_in_its_order(self, stage, guard):
        stage.scenario()
        stage.prepare(("300_0:000004", "100_0:000001"))
        result = mp.run_miniprot(guard, stage.out, cpus=1, limit=limit())
        faa = (stage.out / "evidence" / "miniprot_orthodb_proteins.faa").read_text()
        assert faa == ">300_0:000004\t300_0\nMGGGSS\n>100_0:000001\t100_0\nMKLVAA\n"
        evidence = result.run.parameters["evidence"]
        assert (evidence["orthodb_proteins"], evidence["orthodb_residues"], evidence["light_set_proteins"]) == (2, 12, 16)
        assert evidence["orthodb_file_sha256"] == hashlib.sha256(faa.encode()).hexdigest()
        assert evidence["light_set_sha256"] == hashlib.sha256((LIGHT / "targets.faa").read_bytes()).hexdigest()

    def test_a_rerun_removes_what_the_earlier_run_left(self, stage, guard):
        stage.scenario()
        stage.prepare()
        assert mp.run_miniprot(guard, stage.out, cpus=1, limit=limit()).answered
        stale = stage.out / "evidence" / "miniprot_lesions.tsv"
        stage.scenario(exit=3, stderr="miniprot exploded\n")
        failed = mp.run_miniprot(guard, stage.out, cpus=1, limit=limit())
        assert not failed.answered and "miniprot exploded" in failed.reason and "exited with status 3" in failed.reason
        assert not stale.exists() and not (stage.out / "candidates" / "miniprot.tsv").exists() and not (stage.out / "raw" / "miniprot" / "work").exists()
        assert failed.run.state == "failed" and failed.run.genes_called is None and failed.alignments == ()


class TestWhatIsRefused:
    def test_no_metaeuk_run_in_the_output_directory(self, stage, guard):
        stage.scenario()
        result = mp.run_miniprot(guard, stage.out, cpus=1, limit=limit())
        assert not result.answered and "run 'funsuite metaeuk' on this sequence" in result.reason and stage.calls_made() == []

    def test_a_metaeuk_run_of_another_sequence(self, stage, guard):
        stage.scenario()
        stage.prepare(contig="other_contig")
        result = mp.run_miniprot(guard, stage.out, cpus=1, limit=limit())
        assert not result.answered and "searched 'other_contig'" in result.reason
        stage.prepare(length=2999)
        assert "(2999 bp), not this sequence" in mp.run_miniprot(guard, stage.out, cpus=1, limit=limit()).reason

    def test_a_metaeuk_run_that_failed(self, stage, guard):
        stage.scenario()
        stage.prepare(state="failed")
        assert "did not answer" in mp.run_miniprot(guard, stage.out, cpus=1, limit=limit()).reason

    def test_a_preselected_protein_the_partition_does_not_hold(self, stage, guard):
        stage.scenario()
        stage.prepare(("100_0:000001", "100_0:999999"))
        result = mp.run_miniprot(guard, stage.out, cpus=1, limit=limit())
        assert not result.answered and "1 OrthoDB protein(s) of the pre-selection are not in" in result.reason and "100_0:999999" in result.reason and stage.calls_made() == []

    def test_a_partition_header_that_names_another_organism(self, stage, guard):
        stage.scenario()
        stage.partition_file.write_text(PARTITION_TEXT.replace(">100_0:000001\t100_0", ">100_0:000001\t999_0"))
        stage.prepare(("100_0:000001",))
        assert "names the organism '999_0'" in mp.run_miniprot(guard, stage.out, cpus=1, limit=limit()).reason

    def test_a_record_the_partition_holds_twice(self, stage, guard):
        stage.scenario()
        stage.partition_file.write_text(">100_0:000001\t100_0\nMKLVAA\n" + PARTITION_TEXT)  # the scan stops once the set is complete, so the second copy is met first
        stage.prepare(("100_0:000001", "200_0:000002"))
        assert "holds the record 100_0:000001 twice" in mp.run_miniprot(guard, stage.out, cpus=1, limit=limit()).reason

    def test_a_preselection_that_lists_a_protein_twice(self, stage, guard):
        stage.scenario()
        stage.prepare(("100_0:000001", "100_0:000001"))
        assert "lists a protein twice" in mp.run_miniprot(guard, stage.out, cpus=1, limit=limit()).reason

    def test_a_protein_in_both_sets(self, stage, guard, monkeypatch):
        stage.scenario()
        stage.prepare(("100_0:000001",))
        table = LIGHT / "light_set.subset.tsv"
        original = mp.read_light_set_origins
        monkeypatch.setattr(mp, "read_light_set_origins", lambda path: {**original(table), "100_0:000001": mp.ProteinOrigin("100_0:000001", "light_set", "1", "")})
        assert "also in the light set" in mp.run_miniprot(guard, stage.out, cpus=1, limit=limit()).reason

    def test_evidence_that_is_not_installed(self, stage, guard, monkeypatch):
        stage.scenario()
        stage.prepare()
        monkeypatch.setattr(mp, "evidence_problems", lambda root=None, deep=False: ["The light set is missing. Run 'funsuite setup --tools gene_evidence'."])
        result = mp.run_miniprot(guard, stage.out, cpus=1, limit=limit())
        assert not result.answered and "The protein evidence is not usable" in result.reason and "gene_evidence" in result.reason

    def test_a_missing_environment_is_a_failed_run_naming_setup(self, stage, guard, monkeypatch):
        stage.prepare()
        monkeypatch.delenv("FUNSUITE_MINIPROT_ENV")
        result = mp.run_miniprot(guard, stage.out, cpus=1, limit=limit())
        assert not result.answered and "funsuite setup --tools miniprot" in result.reason

    def test_miniprot_of_another_version(self, stage, guard):
        stage.scenario(log_replace=[["Version: 0.18-r281", "Version: 0.19-r300"]])
        stage.prepare()
        result = mp.run_miniprot(guard, stage.out, cpus=1, limit=limit())
        assert not result.answered and "miniprot 0.19-r300 ran, but 0.18-r281 is pinned" in result.reason

    def test_a_log_without_a_version_fails_the_run(self, stage, guard):
        stage.scenario(log=None)  # miniprot wrote no log at all: the version line is missing
        stage.prepare()
        assert "no '[M::main] Version:' line" in mp.run_miniprot(guard, stage.out, cpus=1, limit=limit()).reason

    def test_an_alignment_to_a_protein_that_was_not_given_to_miniprot(self, stage, guard, monkeypatch):
        stage.scenario()
        stage.prepare()
        table = mp.read_light_set_origins(LIGHT / "light_set.subset.tsv")
        table.pop("O60177")
        monkeypatch.setattr(mp, "read_light_set_origins", lambda path: dict(table))
        assert "aligned 1 protein(s) that are in neither evidence set, the first O60177" in mp.run_miniprot(guard, stage.out, cpus=1, limit=limit()).reason

    def test_an_alignment_to_another_contig(self, stage, guard, tmp_path):
        other = tmp_path / "other.gff"
        other.write_text((WINDOWS / "lesion_stop.gff").read_text().replace("lesion_stop\t", "elsewhere\t"))
        stage.scenario(gff=str(other))
        stage.prepare()
        assert "aligned to 'elsewhere', not to the input sequence 'lesion_stop'" in mp.run_miniprot(guard, stage.out, cpus=1, limit=limit()).reason

    def test_a_cigar_that_disagrees_with_miniprots_counts_stops_the_run(self, stage, guard, tmp_path):
        broken = tmp_path / "broken.gff"
        broken.write_text((WINDOWS / "lesion_stop.gff").read_text().replace("StopCodon=1;Target=O13762", "StopCodon=2;Target=O13762", 1).replace("st:i:1", "st:i:2", 1))
        stage.scenario(gff=str(broken))
        stage.prepare()
        result = mp.run_miniprot(guard, stage.out, cpus=1, limit=limit())
        assert not result.answered and "the positions cannot be trusted" in result.reason

    def test_the_time_limit_stops_miniprot(self, stage, guard):
        stage.scenario(sleep=30)
        stage.prepare()
        result = mp.run_miniprot(guard, stage.out, cpus=1, limit=TimeLimit.start("miniprot", 0.02, tool="miniprot test"))
        assert not result.answered and "miniprot" in result.reason.lower()

    def test_a_thread_count_below_one(self, stage, guard):
        stage.scenario()
        stage.prepare()
        assert "-t must be at least 1" in mp.run_miniprot(guard, stage.out, cpus=0, limit=limit()).reason


class TestThePreflight:
    def test_the_environment_is_checked_for_the_binary_and_the_pinned_version(self, stage):
        stage.scenario()
        health = mp.check_miniprot_health()
        assert health["ready"] and health["version"] == "0.18-r281" and health["binaries"] == {"miniprot": True} and health["errors"] == []

    def test_a_version_other_than_the_pin_is_not_ready(self, stage):
        stage.scenario(version="0.19-r300")
        health = mp.check_miniprot_health()
        assert not health["ready"] and "0.19-r300" in health["errors"][0] and "workflow/envs/miniprot.yaml" in health["errors"][0]

    def test_an_unset_variable_and_a_directory_without_the_binary(self, tmp_path, monkeypatch):
        monkeypatch.delenv("FUNSUITE_MINIPROT_ENV", raising=False)
        health = mp.check_miniprot_health()
        assert not health["ready"] and health["binaries"] == {"miniprot": False} and "FUNSUITE_MINIPROT_ENV" in health["errors"][0] and "funsuite setup --tools miniprot" in health["errors"][0]
        (tmp_path / "empty" / "bin").mkdir(parents=True)
        monkeypatch.setenv("FUNSUITE_MINIPROT_ENV", str(tmp_path / "empty"))
        assert "lacks 'miniprot'" in mp.check_miniprot_health()["errors"][0]

    def test_it_is_a_setup_step_with_its_environment(self):
        from funsuite_bgc_np import setup_envs, setup_tools

        assert "miniprot" in setup_tools.SETUP_STEP_BY_TOOL and setup_tools.SETUP_STEP_BY_TOOL["miniprot"].helpers == ("miniprot",)
        spec = setup_envs.TOOL_ENVS["miniprot"]
        assert (spec.file, spec.name, spec.variable, spec.carries_funsuite) == (mp.MINIPROT_ENV_FILE, "funsuite-miniprot", "FUNSUITE_MINIPROT_ENV", False)
        text = (REPO_ROOT / mp.MINIPROT_ENV_FILE).read_text()
        assert "miniprot=0.18" in text and "name: funsuite-miniprot" in text

    def test_the_pin_is_what_the_environment_file_and_the_documentation_state(self):
        assert mp.MINIPROT_VERSION == "0.18-r281" and mp.MINIPROT_RELEASE == "0.18" and f"miniprot={mp.MINIPROT_RELEASE}" in (REPO_ROOT / mp.MINIPROT_ENV_FILE).read_text()
        for document in ("docs/gene_prediction.md", "NOTICE", "docs/third_party_licenses.md"):
            assert mp.MINIPROT_COMMIT in (REPO_ROOT / document).read_text(), document


class TestTheCommand:
    @pytest.fixture(autouse=True)
    def _preflight(self, monkeypatch):
        self.checked: list[str] = []
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, **kwargs: self.checked.append(tool))

    def _main(self, capsys, tmp_path, *argv: str):
        logs = tmp_path / f"logs{len(list(tmp_path.glob('logs*')))}"
        code = main([*argv, "--log-dir", str(logs)])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    def test_funsuite_miniprot_verifies_its_tools_runs_the_alignment_and_says_what_it_wrote(self, capsys, tmp_path, stage, window_file):
        stage.scenario()
        stage.prepare()
        code, stdout, stderr = self._main(capsys, tmp_path, "miniprot", "--assembly", str(window_file), "--output-dir", str(stage.out), "--cpus", "2")
        assert code == 0, stderr
        assert self.checked == ["miniprot", "orthodb_pezizomycotina", "gene_evidence"] == list(MINIPROT_TOOLS)
        assert "Step 0/5 — Gene Prediction" in stdout and "11 alignment(s) of 11 protein(s)" in stdout and "upstream:miniprot@0.18-r281" in stdout
        assert "0 intact" in stdout and "3 partial" in stdout and "1 lesion call(s)" in stdout and "miniprot_alignments.tsv" in stdout and "miniprot_protein_alignments.gff3" in stdout
        assert "never genes" in stderr
        assert (stage.out / "evidence" / "miniprot_alignments.tsv").is_file()
        assert (tmp_path / "logs0").is_dir()

    def test_a_failed_alignment_fails_the_step_with_exit_1_and_the_reason(self, capsys, tmp_path, stage, window_file):
        stage.scenario(exit=2, stderr="miniprot exploded\n")
        stage.prepare()
        code, stdout, stderr = self._main(capsys, tmp_path, "miniprot", "--assembly", str(window_file), "--output-dir", str(stage.out))
        assert code == 1 and "miniprot failed" in stderr and "miniprot exploded" in stderr
        assert "Step 0/5 failed — Gene Prediction" in stdout

    def test_a_missing_metaeuk_run_is_said_in_the_reason(self, capsys, tmp_path, stage, window_file):
        stage.scenario()
        code, _, stderr = self._main(capsys, tmp_path, "miniprot", "--assembly", str(window_file), "--output-dir", str(stage.out))
        assert code == 1 and "funsuite metaeuk" in stderr

    def test_a_refused_input_stops_at_the_guard(self, capsys, tmp_path, stage):
        stage.scenario()
        code, _, stderr = self._main(capsys, tmp_path, "miniprot", "--assembly", str(REAL.parent / "synthetic_two_records.fasta"), "--output-dir", str(tmp_path / "o"))
        assert code == 1 and "2 records" in stderr and stage.calls_made() == []

    def test_the_command_needs_one_input_and_an_output_dir(self, capsys, tmp_path):
        for argv in (["miniprot"], ["miniprot", "--assembly", "x.fa"], ["miniprot", "folder", "--assembly", "x.fa", "--output-dir", "o"]):
            with pytest.raises(SystemExit) as stop:
                main([*argv, "--log-dir", str(tmp_path / "l")])
            assert stop.value.code == 2
            capsys.readouterr()

    def test_the_command_takes_its_time_limit_from_the_table_and_offers_no_alignment_option(self):
        parser = build_parser()
        assert parser.parse_args(["miniprot", "f", "--output-dir", "o"]).timeout_min == TOOL_TIMEOUTS_MIN["miniprot"] == 1440
        subparser = next(action for action in parser._actions if hasattr(action, "choices") and action.choices and "miniprot" in action.choices).choices["miniprot"]
        options = " ".join(option for action in subparser._actions for option in action.option_strings)
        assert "intron" not in options and "--outs" not in options and "-G" not in options  # every number is TOOL_DEFAULTS', none a flag


class TestTheNumbersAndTheStrategies:
    def test_every_number_lives_in_the_defaults(self):
        settings = TOOL_DEFAULTS["gene_prediction"]["miniprot"]
        assert settings == {
            "outs": 0.3, "secondary_ratio": 0.3, "max_secondary": 100, "outn": 100, "max_intron_nt": 10_000,
            "intact_min_query_coverage": 0.8, "lesion_min_organisms": 2, "lesion_window_nt": 10, "lesion_min_fraction": 0.5,
        }
        assert policy_at_least(1, 9, 0)  # T580 moved the policy version to 1.9.0 (1.7.0 was T558's, 1.8.0 is T569's); a later card moves it again, so this reads it as "at least"

    def test_the_default_strategy_needs_miniprot_and_its_evidence_once_each(self):
        assert MINIPROT_TOOLS == ("miniprot", "orthodb_pezizomycotina", "gene_evidence")
        combined = list(STRATEGY_TOOLS["combined"])
        assert len(combined) == len(set(combined)) and set(METAEUK_TOOLS) | set(MINIPROT_TOOLS) <= set(combined)
        assert "miniprot" not in STRATEGY_TOOLS and "miniprot" not in PREDICTOR_RUNNERS  # miniprot is evidence, not a predictor

    def test_the_miniprot_command_is_the_one_evidence_runner_that_takes_the_pre_selection(self):
        assert list(inspect.signature(mp.run_miniprot).parameters)[:2] == ["guard", "output_dir"]


class TestTheWorkflowSide:
    @pytest.fixture(autouse=True)
    def _scripts_on_the_path(self, monkeypatch):
        monkeypatch.syspath_prepend(str(REPO_ROOT / "workflow" / "scripts"))

    def test_the_adapter_is_registered_and_runs_funsuite_miniprot(self, tmp_path):
        from unittest import mock

        from factory import ToolAdapterFactory

        assert "miniprot" in ToolAdapterFactory.list_tools()
        adapter = ToolAdapterFactory.get_adapter("miniprot", timeout_min=45)
        source = tmp_path / "starship.fa"
        source.write_text(">s\nACGT\n")
        with mock.patch.object(adapter, "_execute_command") as execute:
            result = adapter.run(source, tmp_path / "out", config={"max_sequence_bp": 5000}, threads=3, log_file=tmp_path / "logs" / "miniprot.log")
        command = execute.call_args.args[0]
        assert command[:3] == ["funsuite", "miniprot", "--assembly"] and command[-2:] == ["--log-dir", str(tmp_path / "logs")]
        args = build_parser().parse_args(command[1:])
        assert (args.command, args.cpus, args.timeout_min, args.max_sequence_bp, args.assembly) == ("miniprot", 3, 45.0, 5000, str(source))
        assert result == tmp_path / "out" / "evidence" / "miniprot_alignments.tsv"
        with mock.patch.object(adapter, "_execute_command") as execute:
            adapter.run(tmp_path, tmp_path / "out2", threads=None)
        assert execute.call_args.args[0][:4] == ["funsuite", "miniprot", str(tmp_path), "--output-dir"] and "--cpus" not in execute.call_args.args[0]


# --------------------------------------------------------------------------------------------------------------------
# The integration tier: the real miniprot 0.18-r281


def _miniprot_env() -> Path | None:
    value = os.environ.get("FUNSUITE_MINIPROT_ENV")
    if not value:
        return None
    prefix = Path(value)
    prefix = prefix.parent if prefix.name == "bin" else prefix
    return prefix if (prefix / "bin" / "miniprot").is_file() else None


@pytest.mark.integration
class TestTheRealMiniprot:
    """The real miniprot on the six windows against the 16 proteins they hit (a fraction of a second each): its GFF3 is the committed one byte for byte, and 1 and 4 threads write the
    same bytes. The commands are the runner's own (:func:`~funsuite_bgc_np.gene_prediction.miniprot.index_command`, ``align_command``)."""

    @pytest.fixture(autouse=True)
    def _installed(self, monkeypatch):
        environment = _miniprot_env()
        if environment is None:
            pytest.skip("FUNSUITE_MINIPROT_ENV does not name a helper environment with miniprot (funsuite setup --tools miniprot)")
        monkeypatch.setenv("FUNSUITE_MINIPROT_ENV", str(environment))

    def _align(self, tmp_path, name: str, threads: int) -> str:
        env = mp.predictor_environment(mp.miniprot_env_bin(), threads)
        index = tmp_path / f"{name}.mpi"
        subprocess.run(mp.index_command(WINDOWS / f"{name}.fa", index, threads), check=True, env=env, capture_output=True)
        done = subprocess.run(mp.align_command(index, [LIGHT / "targets.faa"], threads), check=True, env=env, capture_output=True, text=True)
        return done.stdout

    @pytest.mark.parametrize("name", ["lesion_intact", "lesion_frameshift", "lesion_stop", "lesion_stop_minus"])
    def test_the_alignments_are_the_committed_ones(self, tmp_path, name):
        assert self._align(tmp_path, name, 2) == (WINDOWS / f"{name}.gff").read_text()

    def test_one_and_four_threads_write_the_same_bytes(self, tmp_path):
        assert self._align(tmp_path, "lesion_frameshift_minus", 1) == self._align(tmp_path, "lesion_frameshift_minus", 4)

    def test_the_version_is_the_pin(self):
        assert mp.check_miniprot_health()["ready"]
        assert re.fullmatch(r"0\.18-r281", mp.miniprot_version(TimeLimit.probe("miniprot --version")))
