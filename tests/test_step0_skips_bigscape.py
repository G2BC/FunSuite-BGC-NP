"""With Gene Prediction, BGC Mining always skips BiG-SCAPE (T616, ``docs/bgc_mining.md`` §2.2, ``docs/gene_prediction.md`` §3).

The user's instruction of 2026-10-31: "when execute step 0, always skip big-scape", the mirror of CoreFinder always running with Gene Prediction (T614). The
consolidation applies the rule itself from ``input_from_step`` and records ``metadata.bigscape`` as ``skipped`` with a reason that names it (the web words the
recorded reason unchanged); ``discover_bgcs`` and the CLI refuse an explicit request for BiG-SCAPE together with Gene Prediction; the pre-flight lists no ``bigscape``; the
web job forces the skip and records it in ``metadata.parameters`` (``tests/test_server_gene_prediction.py``); the workflow plans no job (``tests/test_workflow_config.py``).
An input of a genome is unchanged. The trees are the Gene Prediction trees the step's own writer makes (a synthetic sequence, no predictor); the BGC-Finder process of CoreFinder is
stood in for (``tests/corefinder_testkit.py``, which every Gene Prediction consolidation needs) and so is the BiG-SCAPE stage, so a run that started it would fail the test.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np import mining
from funsuite_bgc_np.base import BaseTool, registry
from funsuite_bgc_np.cli import main
from funsuite_bgc_np.consolidation import consolidate_sample
from funsuite_bgc_np.consolidation.etl import (
    BIGSCAPE_SKIPPED_REASON,
    BIGSCAPE_STEP_0_REASON,
    BIGSCAPE_STEP_0_REFUSAL,
    ConsolidationEngine,
)
from funsuite_bgc_np.consolidation.models import BigscapeMetadata, ConsolidatedSampleReport
from funsuite_bgc_np.reporting import PipelineReporter
from funsuite_bgc_np.setup_tools import required_tools_for_consolidation

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bgc_mining_from_gene_prediction import Step0  # noqa: E402
from test_whole_starship_bgc import STEP_0, write_fbgm_call  # noqa: E402

# With Gene Prediction CoreFinder always runs (T614): the BGC-Finder process is stood in for in every test of this module
pytestmark = pytest.mark.usefixtures("corefinder_stand_in")

#: The one place a test finds what the stage did: BiG-SCAPE is never started for real (a start fails the test), and the stage that would make its record is a spy.
RECORD = {
    "status": "completed",
    "method": "upstream:big-scape@2.0.3",
    "run_label": "funsuite_candidates_2026-10-31_12-00-00",
    "cutoff": 0.3,
    "gcf_count": 1,
    "edges": [],
}


@pytest.fixture
def bigscape(monkeypatch) -> list[int]:
    """The BiG-SCAPE stage as a spy: each call is recorded (the number of candidate BGCs it was given) and answers a completed record."""
    calls: list[int] = []

    def stage(self_engine, raw_bgcs, **kwargs):
        calls.append(len(raw_bgcs))
        return dict(RECORD)

    monkeypatch.setattr(ConsolidationEngine, "run_and_integrate_bigscape", stage)
    monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.run_bigscape", lambda *args, **kwargs: pytest.fail("a BiG-SCAPE process was started"))
    return calls


class StageRecorder(PipelineReporter):
    """A reporter that lists the stages it is told of and the progress lines it prints."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.started: list[tuple[str, int, int]] = []
        self.lines: list[str] = []

    def start_tool(self, step, tool, tool_count, name):
        self.started.append((name, tool, tool_count))
        return super().start_tool(step, tool, tool_count, name)

    def progress(self, message, *args, **kwargs):
        self.lines.append(str(message))
        return super().progress(message, *args, **kwargs)


def sample_with_a_candidate(root: Path) -> Step0:
    """A Gene Prediction sample whose first gene f-BGM calls a BGC over: BiG-SCAPE has a candidate to cluster, so only the rule can stop it."""
    step = Step0(root)
    write_fbgm_call(step)
    return step


def consolidated(step: Step0, input_from_step=STEP_0, **kwargs) -> ConsolidatedSampleReport:
    options = {"run_mibig_blast": False, "skip_mibig_blast": True, "asked_tools": ["fbgm"], **kwargs}
    return consolidate_sample(sample_dir=step.sample_dir, assembly_path=step.genbank, input_from_step=input_from_step, **options)


class TestTheConsolidationAppliesTheRule:
    def test_a_step_0_input_records_it_skipped_with_the_rule_and_starts_nothing(self, tmp_path, bigscape):
        step = sample_with_a_candidate(tmp_path)
        report = consolidated(step, run_bigscape=True, skip_bigscape=False)
        assert report.total_consolidated_bgcs == 1  # a candidate was there for BiG-SCAPE to cluster
        assert bigscape == []
        assert report.metadata["bigscape"] == {"status": "skipped", "reason": BIGSCAPE_STEP_0_REASON}
        assert BigscapeMetadata.model_validate(report.metadata["bigscape"]).reason == BIGSCAPE_STEP_0_REASON  # the contract the web reads
        assert not (step.sample_dir / "consolidated" / "bigscape").exists() and not (step.sample_dir / "consolidated" / "predicted_bgcs").exists()
        on_disk = json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))
        assert on_disk["metadata"]["bigscape"] == report.metadata["bigscape"]
        assert on_disk["bgcs"][0].get("gcf_id") is None and on_disk["bgcs"][0].get("reference_family") is None  # no family, no reference family: nothing was clustered

    def test_the_reason_names_the_rule_and_the_step_by_its_function(self):
        assert "Gene Prediction" in BIGSCAPE_STEP_0_REASON and "always skips" in BIGSCAPE_STEP_0_REASON
        assert BIGSCAPE_STEP_0_REASON != BIGSCAPE_SKIPPED_REASON and "--skip-bigscape" not in BIGSCAPE_STEP_0_REASON
        assert "Gene Prediction" in BIGSCAPE_STEP_0_REFUSAL and "always skips BiG-SCAPE" in BIGSCAPE_STEP_0_REFUSAL

    def test_the_rule_names_itself_even_when_the_caller_also_asked_to_skip(self, tmp_path, bigscape):
        step = sample_with_a_candidate(tmp_path)
        report = consolidated(step, run_bigscape=False, skip_bigscape=True)
        assert bigscape == [] and report.metadata["bigscape"] == {"status": "skipped", "reason": BIGSCAPE_STEP_0_REASON}

    def test_the_rule_stops_it_with_no_candidate_too_and_the_reason_is_still_the_rules(self, tmp_path, bigscape):
        step = Step0(tmp_path)  # no detector called anything: the whole-sequence BGC of T589 is no prediction, so BiG-SCAPE never sees it either
        report = consolidated(step, asked_tools=["fbgm"])
        assert report.total_consolidated_bgcs == 1 and report.bgcs[0].whole_sequence is not None
        assert bigscape == [] and report.metadata["bigscape"] == {"status": "skipped", "reason": BIGSCAPE_STEP_0_REASON}

    def test_the_stage_is_not_planned_and_the_log_says_the_rule(self, tmp_path, bigscape):
        step = sample_with_a_candidate(tmp_path)
        reporter = StageRecorder(tmp_path / "logs")
        consolidated(step, reporter=reporter, run_bigscape=True, skip_bigscape=False)
        assert BIGSCAPE_STEP_0_REASON in reporter.lines
        assert "BiG-SCAPE Clustering" not in [name for name, _, _ in reporter.started]
        assert {count for _, _, count in reporter.started} == {2}  # the consensus merge and CoreFinder: the stages the numbers count

    def test_the_step_status_counts_it_as_not_requested_never_as_a_failure(self, tmp_path, bigscape):
        step = sample_with_a_candidate(tmp_path)
        report = consolidated(step)
        assert report.step_status is not None
        tool = next(item for item in report.step_status.tools if item.tool == "bigscape")
        assert tool.state == "not_requested" and tool.reasons[0].reason == BIGSCAPE_STEP_0_REASON
        assert report.step_status.level != "failed"

    def test_a_genome_input_still_runs_it_when_asked(self, tmp_path, bigscape):
        step = sample_with_a_candidate(tmp_path)
        report = consolidated(step, input_from_step=None, run_bigscape=True, skip_bigscape=False)
        assert bigscape == [1]  # the same tree, the same candidate: only the Gene Prediction record differs
        assert report.metadata["bigscape"]["status"] == "completed" and "input_from_step" not in report.metadata

    def test_a_genome_input_skipped_on_request_keeps_its_own_reason(self, tmp_path, bigscape):
        step = sample_with_a_candidate(tmp_path)
        report = consolidated(step, input_from_step=None, run_bigscape=False, skip_bigscape=True)
        assert bigscape == [] and report.metadata["bigscape"] == {"status": "skipped", "reason": BIGSCAPE_SKIPPED_REASON}

    def test_another_step_is_not_step_0(self, tmp_path, bigscape):
        step = sample_with_a_candidate(tmp_path)
        report = consolidated(step, input_from_step={"input_from_step": "something_else"}, run_bigscape=True, skip_bigscape=False)
        assert bigscape == [1] and report.metadata["bigscape"]["status"] == "completed"


class TestThePreflight:
    def test_bigscape_is_never_listed_for_a_step_0_input(self):
        for skip in (False, True):
            assert "bigscape" not in required_tools_for_consolidation(skip_bigscape=skip, from_gene_prediction=True)
        assert required_tools_for_consolidation(from_gene_prediction=True, run_corefinder=True) == ["mibig_blast", "corefinder"]
        assert required_tools_for_consolidation(from_gene_prediction=True, skip_mibig_blast=True) == []

    def test_without_step_0_the_list_is_what_it_was(self):
        assert required_tools_for_consolidation() == ["mibig_blast", "bigscape"]
        assert required_tools_for_consolidation(run_corefinder=True) == ["mibig_blast", "bigscape", "corefinder"]
        assert required_tools_for_consolidation(skip_bigscape=True) == ["mibig_blast"]
        assert required_tools_for_consolidation(from_gene_prediction=False, skip_mibig_blast=True) == ["bigscape"]


class RecordingTool(BaseTool):
    """A mining tool that makes no prediction and records that it was run."""

    name = "mockbs616"
    step = "bgc_mining"
    step_name = "BGC Identification"
    description = "Mock tool (T616)"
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
    registry._tools.pop(RecordingTool.name, None)


def consolidated_json(step: Step0) -> dict:
    return json.loads((step.sample_dir / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))


class TestDiscoverBgcs:
    def test_with_step_0_it_records_the_skip_and_starts_no_bigscape(self, tmp_path, mock_tool, bigscape):
        step = Step0(tmp_path)
        mining.discover_bgcs([step.input_dir], output_dir=step.results, tools=[mock_tool.name], from_gene_prediction=True, skip_mibig_blast=True)
        assert mock_tool.seen == [step.directory] and bigscape == []
        assert consolidated_json(step)["metadata"]["bigscape"] == {"status": "skipped", "reason": BIGSCAPE_STEP_0_REASON}

    def test_skip_bigscape_false_is_the_default_every_caller_passes_and_no_request(self, tmp_path, mock_tool, bigscape):
        step = Step0(tmp_path)
        mining.discover_bgcs(
            [step.input_dir], output_dir=step.results, tools=[mock_tool.name], from_gene_prediction=True, skip_bigscape=False, skip_mibig_blast=True
        )
        assert bigscape == [] and consolidated_json(step)["metadata"]["bigscape"]["reason"] == BIGSCAPE_STEP_0_REASON

    def test_skipping_it_with_step_0_is_accepted_and_says_the_same(self, tmp_path, mock_tool, bigscape):
        step = Step0(tmp_path)
        mining.discover_bgcs(
            [step.input_dir], output_dir=step.results, tools=[mock_tool.name], from_gene_prediction=True, skip_bigscape=True, skip_mibig_blast=True
        )
        assert consolidated_json(step)["metadata"]["bigscape"]["reason"] == BIGSCAPE_STEP_0_REASON

    @pytest.mark.parametrize(
        ("tools", "options"),
        [
            (["mockbs616"], {"run_bigscape": True}),
            (["mockbs616", "bigscape"], {}),
            ("mockbs616,BigScape", {}),
        ],
        ids=["run_bigscape", "bigscape-in-the-tool-list", "bigscape-in-the-tool-string"],
    )
    def test_asking_for_it_with_step_0_is_refused_naming_the_rule_before_any_tool_runs(self, tmp_path, mock_tool, bigscape, tools, options):
        step = Step0(tmp_path)
        before = sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*"))
        with pytest.raises(ValueError, match=r"BiG-SCAPE cannot be asked for together with Gene Prediction"):
            mining.discover_bgcs([step.input_dir], output_dir=step.results, tools=tools, from_gene_prediction=True, skip_mibig_blast=True, **options)
        assert mock_tool.seen == [] and bigscape == []
        assert sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*")) == before  # nothing is made

    def test_without_step_0_the_request_is_taken_and_bigscape_is_attempted(self, tmp_path, mock_tool, bigscape):
        step = Step0(tmp_path)
        mining.discover_bgcs([step.input_dir], output_dir=step.results, tools=[mock_tool.name], run_bigscape=True, skip_mibig_blast=True)
        # the mock tool called no BGC: the stage was reached and had no candidate to cluster, which is not the rule's reason
        assert consolidated_json(step)["metadata"]["bigscape"] == {"status": "skipped", "reason": "no candidate BGCs to cluster"}
        assert "input_from_step" not in consolidated_json(step)["metadata"]

    def test_the_docstring_states_the_rule(self):
        assert "BiG-SCAPE is never run" in (mining.discover_bgcs.__doc__ or "")


class TestTheCommands:
    @staticmethod
    def _preflight(monkeypatch) -> tuple[list[dict], list[str]]:
        """Spy on the pre-flight of ``funsuite consolidate``: what it asked ``required_tools_for_consolidation`` and which tools it verified (nothing is run)."""
        asked: list[dict] = []
        verified: list[str] = []
        real = required_tools_for_consolidation

        def spy(**kwargs):
            asked.append(kwargs)
            return real(**kwargs)

        monkeypatch.setattr("funsuite_bgc_np.cli.required_tools_for_consolidation", spy)
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda tool, *args, **kwargs: verified.append(tool))
        monkeypatch.setattr("funsuite_bgc_np.cli.prepare_corefinder", lambda *args, **kwargs: None)
        return asked, verified

    def test_consolidate_with_step_0_verifies_no_bigscape_and_records_the_skip(self, tmp_path, monkeypatch, bigscape):
        asked, verified = self._preflight(monkeypatch)
        step = sample_with_a_candidate(tmp_path)
        code = main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        assert asked[0]["from_gene_prediction"] is True and asked[0]["skip_bigscape"] is False
        assert "bigscape" not in verified and bigscape == []
        assert consolidated_json(step)["metadata"]["bigscape"] == {"status": "skipped", "reason": BIGSCAPE_STEP_0_REASON}

    def test_consolidate_with_step_0_and_skip_bigscape_is_accepted(self, tmp_path, monkeypatch, bigscape):
        self._preflight(monkeypatch)
        step = sample_with_a_candidate(tmp_path)
        code = main(["consolidate", str(step.sample_dir), "--from-gene-prediction", "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None) and consolidated_json(step)["metadata"]["bigscape"]["reason"] == BIGSCAPE_STEP_0_REASON

    def test_consolidate_of_a_genome_still_verifies_and_runs_it(self, tmp_path, monkeypatch, bigscape):
        asked, verified = self._preflight(monkeypatch)
        step = sample_with_a_candidate(tmp_path)
        code = main(["consolidate", str(step.sample_dir), "--assembly", str(step.genbank), "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        assert asked[0]["from_gene_prediction"] is False and "bigscape" in verified
        assert bigscape == [1] and consolidated_json(step)["metadata"]["bigscape"]["status"] == "completed"

    def test_bgc_mining_refuses_bigscape_in_the_tools_with_step_0_naming_the_rule(self, tmp_path, capsys):
        step = Step0(tmp_path)
        with pytest.raises(SystemExit) as caught:
            main(["bgc-mining", str(step.input_dir), "--from-gene-prediction", "--output-dir", str(step.results), "--tools", "funbgcex,bigscape"])
        assert caught.value.code == 2
        error = capsys.readouterr().err
        assert "--tools:" in error and "BiG-SCAPE cannot be asked for together with Gene Prediction" in error
        assert not (step.sample_dir / "funbgcex").exists() and not (step.sample_dir / "consolidated").exists()  # no tool ran, nothing was consolidated

    def test_bgc_mining_says_the_rule_in_its_help(self, capsys):
        with pytest.raises(SystemExit):
            main(["bgc-mining", "--help"])
        text = " ".join(capsys.readouterr().out.split())
        assert "BiG-SCAPE is never run" in text and "--from-gene-prediction" in text

    def test_consolidate_says_the_rule_in_its_help(self, capsys):
        with pytest.raises(SystemExit):
            main(["consolidate", "--help"])
        text = " ".join(capsys.readouterr().out.split())
        assert "BiG-SCAPE is never run" in text


class TestTheRecordsTheWebTestsRead:
    """``web/src/tests/bigscapeStep0.records.json`` holds the two records the web reads, as the code writes them: ``metadata.bigscape`` of a real consolidation of a Gene Prediction input
    and ``metadata.parameters.bgc_mining.bigscape`` of the web job's own ``job_parameters`` with Gene Prediction asked; this keeps both equal to what the code writes now."""

    FILE = Path(__file__).resolve().parents[1] / "web" / "src" / "tests" / "bigscapeStep0.records.json"

    @staticmethod
    def written(tmp_path, bigscape) -> dict:
        from funsuite_bgc_np.server import pipeline_runner
        from funsuite_bgc_np.server.gene_prediction_job import GenePredictionRequest

        step = sample_with_a_candidate(tmp_path)
        report = consolidated(step, run_bigscape=True, skip_bigscape=False)
        parameters = pipeline_runner.job_parameters(
            mining_tools=["antismash"], cpus=2, skip_corefinder=False, skip_bigscape=False, skip_mibig_blast=False,
            starfish_sketch_merge_bp=pipeline_runner.STARFISH_DEFAULT_SKETCH_MERGE_BP, icsbgc_skip_cassis=False, deeppk=False, chamois=False,
            gene_prediction=GenePredictionRequest(strategy="geneml"),
        )
        return {"metadata_bigscape": report.metadata["bigscape"], "parameters_bigscape": parameters["bgc_mining"]["bigscape"]}

    def test_the_file_is_what_the_code_writes(self, tmp_path, bigscape):
        assert json.loads(self.FILE.read_text(encoding="utf-8")) == self.written(tmp_path, bigscape)
