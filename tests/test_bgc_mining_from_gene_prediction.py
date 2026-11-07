"""BGC Mining reads Gene Prediction's annotated GenBank when it is asked to, and refuses a stale one (T552, ``docs/gene_prediction.md`` §3).

``funsuite bgc-mining --from-gene-prediction`` and ``funsuite consolidate --from-gene-prediction`` read
``<results>/<sample>/gene_prediction/<sample>.gbk`` by name (the mining tools are given Gene Prediction's folder, which holds only that file), check
it against the report that wrote it and against the sample's own input, and record ``metadata.input_from_step``, the sha256 of the report and
the sha256 of the original input. A missing, failed, edited or stale output is refused before any tool runs, naming ``funsuite
gene-prediction``. Without the flag nothing changes. The Gene Prediction trees here are made by the step's own writer (``finish_step``) on a synthetic
sequence; no predictor runs.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from argparse import Namespace
from pathlib import Path

import pytest

from funsuite_bgc_np import mining
from funsuite_bgc_np.base import BaseTool, extract_sample_name, registry
from funsuite_bgc_np.cli import _gene_prediction_sample_id, build_parser, main
from funsuite_bgc_np.consolidation.models import GenePredictionMember, GenePredictorRun
from funsuite_bgc_np.gene_prediction.hand_off import (
    HAND_OFF_METHOD,
    INPUT_FROM_STEP,
    REFUSAL_CODES,
    HandOffRefused,
    hand_off_files,
    resolve_for_genome,
    resolve_hand_off,
)
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.step import finish_step
from funsuite_bgc_np.step_reports import GENE_PREDICTION_DIR, GENE_PREDICTION_REPORT

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_gate_testkit import Genome, orf  # noqa: E402
from test_gene_prediction_outputs import LABELS, write_inputs  # noqa: E402

# With Gene Prediction CoreFinder always runs (T614): the BGC-Finder process is stood in for in every test of this module
pytestmark = pytest.mark.usefixtures("corefinder_stand_in")

SAMPLE = "Sample1"


class Step0:
    """A sample's input and the Gene Prediction output made from it, in a temporary directory: ``data/genomes/<sample>/`` and
    ``results/<sample>/gene_prediction/``."""

    def __init__(self, root: Path, sample: str = SAMPLE, *, kept: bool = True) -> None:
        self.root, self.sample = root, sample
        self.genome = Genome(3000)
        candidates = [self.genome.gene(200, orf(60), gene_id="G1").candidate, self.genome.gene(1500, orf(50, seed=4), strand=-1, gene_id="G2").candidate]
        self.input_dir = root / "data" / "genomes" / sample
        self.input_file = write_inputs(self.input_dir, self.genome)  # after the genes are placed: the input holds their sequence
        self.results = root / "results"
        self.sample_dir = self.results / sample
        self.directory = self.sample_dir / GENE_PREDICTION_DIR
        self.write(candidates if kept else [])

    def write(self, candidates, *, state: str = "answered"):
        guard = check_single_sequence_input(self.input_dir, 1_192_580)
        assert guard.accepted, guard.messages()
        run = GenePredictorRun(tool="geneml", label="geneML", role="predictor", state=state, required=True, method="upstream:geneml@1.3.2", version="1.3.2", genes_called=len(candidates))
        if state == "failed":
            run = GenePredictorRun(tool="geneml", label="geneML", role="predictor", state="failed", required=True, reasons=[{"reason": "geneML exited with status 2", "count": 1}])  # type: ignore[list-item]
        return finish_step(
            guard, self.directory, sample_id=self.sample, strategy="geneml",
            members=[GenePredictionMember(tool="geneml", label="geneML", role="predictor", installed=True, run=True)],
            runs=[run], candidates=candidates, labels=LABELS,
        )

    @property
    def genbank(self) -> Path:
        return self.directory / f"{self.sample}.gbk"

    @property
    def report(self) -> Path:
        return self.sample_dir / GENE_PREDICTION_REPORT


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------------------------------------------------
# What is read, and what a report records of it


class TestACurrentOutputIsRead:
    def test_the_genbank_is_named_by_the_sample_and_checked_against_the_report(self, tmp_path):
        step = Step0(tmp_path)
        hand_off = resolve_hand_off(step.sample_dir, sample_input=step.input_dir)
        assert hand_off.sample == SAMPLE and hand_off.genbank == step.genbank == hand_off_files(step.sample_dir, SAMPLE)[0]
        assert hand_off.directory == step.directory and hand_off.report_path == step.report == hand_off_files(step.sample_dir, SAMPLE)[1]
        assert (hand_off.strategy, hand_off.gene_count, hand_off.original_input_checked) == ("geneml", 2, True)
        assert hand_off.genbank_sha256 == sha256(step.genbank) and hand_off.report_sha256 == sha256(step.report)
        assert hand_off.original_input_sha256 == sha256(step.input_file)

    def test_what_a_report_records(self, tmp_path):
        step = Step0(tmp_path)
        assert resolve_hand_off(step.sample_dir, sample_input=step.input_dir).metadata() == {
            "input_from_step": "gene_prediction",
            "gene_prediction_report_sha256": sha256(step.report),
            "original_input_sha256": sha256(step.input_file),
            "original_input_checked": True,
        }
        assert INPUT_FROM_STEP == GENE_PREDICTION_DIR.name and HAND_OFF_METHOD.startswith("funsuite-heuristic:")

    def test_without_the_sample_input_the_hash_is_the_reports_and_the_record_says_it_was_not_compared(self, tmp_path):
        step = Step0(tmp_path)
        hand_off = resolve_hand_off(step.sample_dir)
        assert hand_off.original_input_checked is False and hand_off.metadata()["original_input_checked"] is False
        assert hand_off.original_input_sha256 == sha256(step.input_file)

    def test_the_input_may_be_the_file_or_its_folder(self, tmp_path):
        step = Step0(tmp_path)
        assert resolve_hand_off(step.sample_dir, sample_input=step.input_file).original_input_checked
        assert resolve_hand_off(step.sample_dir, sample_input=step.input_dir).original_input_checked

    def test_a_step_0_that_kept_no_gene_is_still_a_current_output(self, tmp_path):
        step = Step0(tmp_path, kept=False)
        assert resolve_hand_off(step.sample_dir, sample_input=step.input_dir).gene_count == 0

    def test_the_sample_is_the_directory_above_the_step_0_folder(self, tmp_path):
        step = Step0(tmp_path)
        assert extract_sample_name(step.directory) == extract_sample_name(step.sample_dir) == SAMPLE
        assert extract_sample_name(step.directory / "no-such") == "no-such"  # only the step's own directory is read so

    def test_a_genome_given_to_bgc_mining_finds_its_step_0_under_the_output_directory(self, tmp_path):
        step = Step0(tmp_path)
        hand_off = resolve_for_genome(step.input_dir, step.results)
        assert hand_off.genbank == step.genbank and hand_off.original_input_checked
        assert resolve_for_genome(step.input_dir, step.sample_dir).genbank == step.genbank  # an output directory already named after the sample
        assert not resolve_for_genome(step.input_dir, step.results, check_input=False).original_input_checked


# --------------------------------------------------------------------------------------------------------------------
# What is refused: a Gene Prediction output that may not stand for the sample


def _drop_report(step: Step0) -> None:
    step.report.unlink()


def _break_report(step: Step0) -> None:
    step.report.write_text("{not json", encoding="utf-8")


def _other_sample(step: Step0) -> None:
    report = json.loads(step.report.read_text(encoding="utf-8"))
    report["sample_id"] = "Elsewhere"
    step.report.write_text(json.dumps(report), encoding="utf-8")


def _fail_the_step(step: Step0) -> None:
    step.write([], state="failed")


def _drop_genbank(step: Step0) -> None:
    step.genbank.unlink()


def _edit_genbank(step: Step0) -> None:
    step.genbank.write_text(step.genbank.read_text(encoding="utf-8") + "\n", encoding="utf-8")


def _add_a_genbank(step: Step0) -> None:
    shutil.copy(step.genbank, step.directory / "a_first_by_name.gbk")


def _add_a_fasta(step: Step0) -> None:
    (step.directory / "b.fasta").write_text(">b\nACGT\n", encoding="utf-8")


def _change_the_input(step: Step0) -> None:
    step.input_file.write_text(step.input_file.read_text(encoding="utf-8").replace("ORIGIN", "ORIGIN ", 1) + "\n", encoding="utf-8")


def _add_a_second_input(step: Step0) -> None:
    shutil.copy(step.input_file, step.input_dir / "second.gbk")


REFUSALS = [
    ("no_report", _drop_report),
    ("unreadable_report", _break_report),
    ("other_sample", _other_sample),
    ("step_failed", _fail_the_step),
    ("no_genbank", _drop_genbank),
    ("genbank_changed", _edit_genbank),
    ("other_sequence_files", _add_a_genbank),
    ("other_sequence_files", _add_a_fasta),
    ("input_changed", _change_the_input),
    ("input_refused", _add_a_second_input),
]


class TestAStaleOutputIsRefused:
    @pytest.mark.parametrize(("code", "spoil"), REFUSALS, ids=[f"{code}-{spoil.__name__}" for code, spoil in REFUSALS])
    def test_each_refusal_names_the_cause_and_funsuite_gene_prediction(self, tmp_path, code, spoil):
        step = Step0(tmp_path)
        resolve_hand_off(step.sample_dir, sample_input=step.input_dir)  # current before it is spoiled
        spoil(step)
        with pytest.raises(HandOffRefused) as caught:
            resolve_hand_off(step.sample_dir, sample_input=step.input_dir)
        assert caught.value.code == code and code in REFUSAL_CODES
        message = str(caught.value)
        assert SAMPLE in message
        if code != "other_sequence_files":
            assert "funsuite gene-prediction" in message  # names the command that makes a current output

    def test_every_refusal_code_is_exercised(self):
        assert {code for code, _ in REFUSALS} == set(REFUSAL_CODES)

    def test_the_input_is_compared_only_when_the_caller_knows_it(self, tmp_path):
        step = Step0(tmp_path)
        _change_the_input(step)
        assert resolve_hand_off(step.sample_dir).original_input_checked is False  # `funsuite consolidate` without --sample-input
        with pytest.raises(HandOffRefused, match="stale"):
            resolve_hand_off(step.sample_dir, sample_input=step.input_dir)

    def test_the_message_of_a_changed_input_gives_both_hashes_and_the_command_to_run(self, tmp_path):
        step = Step0(tmp_path)
        _change_the_input(step)
        with pytest.raises(HandOffRefused) as caught:
            resolve_hand_off(step.sample_dir, sample_input=step.input_dir)
        message = str(caught.value)
        assert sha256(step.input_file)[:12] in message and sha256_of_report_input(step)[:12] in message
        assert f"funsuite gene-prediction {step.input_dir} --output-dir {step.directory}" in message

    def test_a_failed_step_writes_no_genbank_and_the_report_says_why(self, tmp_path):
        step = Step0(tmp_path)
        _fail_the_step(step)
        assert not step.genbank.exists()
        with pytest.raises(HandOffRefused) as caught:
            resolve_hand_off(step.sample_dir)
        assert caught.value.code == "step_failed"


def sha256_of_report_input(step: Step0) -> str:
    return json.loads(step.report.read_text(encoding="utf-8"))["input"]["file_sha256"]


# --------------------------------------------------------------------------------------------------------------------
# discover_bgcs: the tools are given Gene Prediction's folder, the consolidation its GenBank, and the report records it


class RecordingTool(BaseTool):
    """A mining tool that makes no prediction and records what it was given."""

    name = "mockhand"
    step = "bgc_mining"
    step_name = "BGC Identification"
    description = "Mock tool (T552)"
    seen: list[Path] = []

    def check_dependencies(self) -> bool:
        return True

    def bootstrap(self, reporter=None):
        pass

    def run(self, input_path, output_dir, reporter=None, log_file=None, **kwargs):
        self.seen.append(Path(input_path))
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        return out


@pytest.fixture
def mock_tool():
    RecordingTool.seen = []
    registry.register(RecordingTool())
    yield RecordingTool
    registry._tools.pop("mockhand", None)


def _consolidation_options():
    return {"skip_bigscape": True, "skip_mibig_blast": True}


class TestDiscoverBgcs:
    def test_the_tools_get_the_folder_and_the_consolidation_the_genbank_and_the_report_records_it(self, tmp_path, mock_tool):
        step = Step0(tmp_path)
        mining.discover_bgcs(
            [step.input_dir], output_dir=step.results, tools=["mockhand"], from_gene_prediction=True, **_consolidation_options()
        )
        assert mock_tool.seen == [step.directory]  # a folder: the mining tools take a genome folder, and this one holds the one GenBank
        report = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert report["sample_id"] == SAMPLE
        assert {key: report["metadata"][key] for key in ("input_from_step", "gene_prediction_report_sha256", "original_input_sha256", "original_input_checked")} == {
            "input_from_step": "gene_prediction",
            "gene_prediction_report_sha256": sha256(step.report),
            "original_input_sha256": sha256(step.input_file),
            "original_input_checked": True,
        }
        # the consolidation read Gene Prediction's GenBank, not the input: the GenBank it exports carries Gene Prediction's locus tags (the input has no gene)
        exported = (step.sample_dir / "consolidated" / "fungi_bgc_consolidated.gbk").read_text(encoding="utf-8")
        assert f"{step_record_id()}_g00010" in exported and f"{step_record_id()}_g00020" in exported

    def test_without_the_flag_nothing_changes(self, tmp_path, mock_tool):
        step = Step0(tmp_path)
        mining.discover_bgcs([step.input_dir], output_dir=step.results, tools=["mockhand"], **_consolidation_options())
        assert mock_tool.seen == [step.input_dir]  # the genome as given
        report = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert not {"input_from_step", "gene_prediction_report_sha256", "original_input_sha256", "original_input_checked"} & set(report["metadata"])

    def test_a_stale_output_is_refused_before_any_tool_runs_and_nothing_is_made(self, tmp_path, mock_tool):
        step = Step0(tmp_path)
        _change_the_input(step)
        before = sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*"))
        with pytest.raises(HandOffRefused) as caught:
            mining.discover_bgcs([step.input_dir], output_dir=step.results, tools=["mockhand"], from_gene_prediction=True, **_consolidation_options())
        assert caught.value.code == "input_changed" and mock_tool.seen == []
        assert sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*")) == before

    def test_the_flag_is_an_argument_of_discover_bgcs_and_the_provenance_is_no_option(self):
        assert "from_gene_prediction" in mining.discover_bgcs.__code__.co_varnames
        with pytest.raises(TypeError, match="input_from_step"):
            mining.check_bgc_mining_options({"input_from_step": {}})


def step_record_id() -> str:
    from gene_prediction_gate_testkit import SEQID

    return SEQID


# --------------------------------------------------------------------------------------------------------------------
# The commands


class TestFunsuiteBgcMining:
    def test_the_flag_is_off_by_default(self):
        parser = build_parser()
        assert parser.parse_args(["bgc-mining", "genomes"]).from_gene_prediction is False
        assert parser.parse_args(["bgc-mining", "genomes", "--from-gene-prediction"]).from_gene_prediction is True

    def test_a_stale_output_exits_1_naming_the_command_and_makes_nothing(self, tmp_path, capsys):
        step = Step0(tmp_path)
        _edit_genbank(step)
        before = sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*"))
        code = main(["bgc-mining", str(step.input_dir), "--from-gene-prediction", "--output-dir", str(step.results), "--tools", "funbgcex"])
        error = capsys.readouterr().err
        assert code == 1 and error.startswith("error: ") and "funsuite gene-prediction" in error and "not the file Gene Prediction wrote" in error
        assert sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*")) == before  # no logs/, no tool directory

    def test_a_sample_with_no_step_0_exits_1(self, tmp_path, capsys):
        genome = tmp_path / "data" / "genomes" / "Lonely"
        genome.mkdir(parents=True)
        shutil.copy(Step0(tmp_path / "other").input_file, genome / "Lonely.gbk")
        code = main(["bgc-mining", str(genome), "--from-gene-prediction", "--output-dir", str(tmp_path / "results"), "--tools", "funbgcex"])
        assert code == 1 and "no Gene Prediction output to read" in capsys.readouterr().err and not (tmp_path / "results").exists()


class TestFunsuiteConsolidate:
    ARGS = ["--skip-bigscape", "--skip-mibig-blast"]

    def test_the_flag_reads_step_0s_genbank_and_the_report_records_it(self, tmp_path):
        step = Step0(tmp_path)
        step.sample_dir.joinpath("antismash").mkdir()
        code = main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--sample-input", str(step.input_dir), *self.ARGS, "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        report = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert report["metadata"]["input_from_step"] == "gene_prediction" and report["metadata"]["original_input_checked"] is True
        assert report["metadata"]["gene_prediction_report_sha256"] == sha256(step.report)

    def test_without_the_sample_input_the_record_says_the_input_was_not_compared(self, tmp_path):
        step = Step0(tmp_path)
        code = main(["consolidate", str(step.sample_dir), "--from-gene-prediction", *self.ARGS, "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        report = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert report["metadata"]["input_from_step"] == "gene_prediction" and report["metadata"]["original_input_checked"] is False

    def test_without_the_flag_the_report_records_nothing_of_step_0(self, tmp_path):
        step = Step0(tmp_path)
        code = main(["consolidate", str(step.sample_dir), "--assembly", str(step.genbank), *self.ARGS, "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        report = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert "input_from_step" not in report["metadata"]

    def test_a_stale_output_exits_1(self, tmp_path, capsys):
        step = Step0(tmp_path)
        _change_the_input(step)
        code = main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--sample-input", str(step.input_dir), *self.ARGS, "--log-dir", str(tmp_path / "logs")])
        assert code == 1 and "stale" in capsys.readouterr().err and not (step.sample_dir / "consolidated").exists()

    @pytest.mark.parametrize(
        "extra",
        [["--assembly", "x.gbk"], ["--fasta", "x.fa"], ["--gff", "x.gff3"]],
    )
    def test_the_assembly_is_named_by_the_flag_alone(self, tmp_path, capsys, extra):
        step = Step0(tmp_path)
        with pytest.raises(SystemExit) as caught:
            main(["consolidate", str(step.sample_dir), "--from-gene-prediction", *extra, *self.ARGS, "--log-dir", str(tmp_path / "logs")])
        assert caught.value.code == 2 and "names the assembly itself" in capsys.readouterr().err

    def test_the_sample_input_belongs_to_the_flag(self, tmp_path, capsys):
        step = Step0(tmp_path)
        with pytest.raises(SystemExit) as caught:
            main(["consolidate", str(step.sample_dir), "--sample-input", str(step.input_dir), *self.ARGS, "--log-dir", str(tmp_path / "logs")])
        assert caught.value.code == 2 and "belongs to --from-gene-prediction" in capsys.readouterr().err


class TestFunsuiteGenePredictionSampleId:
    def test_the_outputs_are_named_after_the_sample_id_when_given(self, tmp_path):
        folder = tmp_path / "FolderName"
        folder.mkdir()
        parser = build_parser()
        named = parser.parse_args(["gene-prediction", str(folder), "--output-dir", "o", "--sample-id", "af293.1"])
        plain = parser.parse_args(["gene-prediction", str(folder), "--output-dir", "o"])
        assert _gene_prediction_sample_id(named) == "af293.1" and _gene_prediction_sample_id(plain) == "FolderName"
        assert _gene_prediction_sample_id(Namespace(sample_dir=None, assembly=str(tmp_path / "SSB000004.1.gbk"))) == "SSB000004.1"  # the standalone commands have none

    @pytest.mark.parametrize("bad", ["", "a b", "a/b", "Ä"])
    def test_an_id_the_step_would_change_is_refused_not_changed(self, tmp_path, capsys, bad):
        folder = tmp_path / "S"
        folder.mkdir()
        with pytest.raises(SystemExit) as caught:
            main(["gene-prediction", str(folder), "--output-dir", str(tmp_path / "o"), "--sample-id", bad, "--check-input"])
        assert caught.value.code == 2 and "--sample-id" in capsys.readouterr().err

    def test_the_command_and_the_hand_off_agree_on_the_name_of_the_genbank_and_the_report(self):
        """`funsuite gene-prediction` writes `<sample>.gbk` and `gene_prediction.json`; the hand-off, the rule and `run_gene_prediction.py` read them."""
        from funsuite_bgc_np.gene_prediction.outputs import output_files

        written = output_files(Path("d"), "S.1")
        genbank, report = hand_off_files(Path("r/S"), "S.1")
        assert (genbank, report) == (Path("r/S") / GENE_PREDICTION_DIR / written["genbank"].name, Path("r/S") / GENE_PREDICTION_DIR / written["report"].name)
        assert report == Path("r/S") / GENE_PREDICTION_REPORT
