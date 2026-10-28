"""T452 on the server: the job record carries each stage's level, the log says it, the dataset the web loads carries each step's recorded
level, and the Progress page's tool cards quote the message the step recorded (T429's finding)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from funsuite_bgc_np import step_status
from funsuite_bgc_np.consolidation.models import (
    ChemicalClassification,
    ChemicalClassificationReport,
    StepStatus,
    StepToolStatus,
)
from funsuite_bgc_np.pipeline_steps import BGC_MINING, CHEMICAL_CLASSIFICATION
from funsuite_bgc_np.server import JobManager, pipeline_runner
from funsuite_bgc_np.server.job_manager import ALL_PIPELINE_TOOLS, STAGE_IDS, stage_of

CLASSYFIRE_500 = (
    "ClassyFire gave no usable answer for query submission for BSYNRYMUTXBXSQ-UHFFFAOYSA-N after 3 attempt(s): "
    "HTTP 500 from ClassyFire for query submission, body '{\"status\": 500, \"error\": \"Internal Server Error\"}'"
)


def _degraded() -> StepStatus:
    return step_status.build_status(
        [
            StepToolStatus(
                tool="classyfire",
                label="ClassyFire",
                state="failed",
                eligible=4,
                answered=0,
                missing=4,
                reasons=[{"reason": CLASSYFIRE_500, "http_status": 500, "count": 4}],
            ),
            StepToolStatus(tool="npclassifier", label="NP-Classifier", state="answered", eligible=4, answered=4, missing=0),
        ]
    )


def _job() -> tuple[JobManager, str]:
    manager = JobManager()
    manager.create_job(job_id="j", sample_name="S", input_path="in", output_dir="out")
    manager.start_job("j")
    return manager, "j"


class TestJobRecord:
    def test_a_finished_stage_keeps_the_level_its_report_recorded(self) -> None:
        manager, job_id = _job()
        stage = stage_of(CHEMICAL_CLASSIFICATION)
        manager.set_stage_running(job_id, stage, 70)
        manager.set_stage_done(job_id, stage, 80, _degraded())
        record = manager.get_job(job_id).to_dict()
        assert list(record["stage_status"]) == [stage]
        assert record["stage_status"][stage]["level"] == "degraded"
        assert StepStatus.model_validate(record["stage_status"][stage]).tools[0].reasons[0].http_status == 500
        # a stage whose report holds no level records none: "not recorded", never complete
        other = stage_of(BGC_MINING)
        manager.set_stage_running(job_id, other, 10)
        manager.set_stage_done(job_id, other, 20, None)
        assert other not in manager.get_job(job_id).to_dict()["stage_status"]

    def test_the_stage_status_follows_the_stage_order_of_the_catalogue(self) -> None:
        manager, job_id = _job()
        for stage in reversed(STAGE_IDS):
            manager.set_stage_running(job_id, stage)
            manager.set_stage_done(job_id, stage, None, step_status.build_status([]))
        assert list(manager.get_job(job_id).to_dict()["stage_status"]) == list(STAGE_IDS)

    def test_a_job_that_failed_marks_the_stages_it_stopped_in_failed_with_its_own_error(self) -> None:
        manager, job_id = _job()
        stage = stage_of(CHEMICAL_CLASSIFICATION)
        manager.set_stage_running(job_id, stage, 70)
        manager.fail_job(job_id, "Chemical Classification failed: boom")
        status = manager.get_job(job_id).to_dict()["stage_status"][stage]
        assert status["level"] == "failed" and status["summary"] == "Chemical Classification failed: boom" and status["tools"] == []

    def test_a_cancelled_job_is_not_a_failed_step(self) -> None:
        manager, job_id = _job()
        stage = stage_of(CHEMICAL_CLASSIFICATION)
        manager.set_stage_running(job_id, stage, 70)
        assert manager.cancel_job(job_id)
        assert manager.get_job(job_id).to_dict()["stage_status"] == {}

    def test_a_stage_that_ended_with_a_level_keeps_it_when_the_job_fails_later(self) -> None:
        manager, job_id = _job()
        stage = stage_of(CHEMICAL_CLASSIFICATION)
        manager.set_stage_running(job_id, stage, 70)
        manager.set_stage_done(job_id, stage, 80, _degraded())
        manager.fail_job(job_id, "a later step failed")
        assert manager.get_job(job_id).to_dict()["stage_status"][stage]["level"] == "degraded"

    def test_the_runners_reporter_says_the_level_in_the_job_log_and_records_it(self, tmp_path: Path) -> None:
        manager, job_id = _job()
        reporter = pipeline_runner.JobPipelineReporter(job_id, manager, tmp_path)
        stage = stage_of(CHEMICAL_CLASSIFICATION)
        manager.set_stage_running(job_id, stage, 70)
        reporter.complete_step(CHEMICAL_CLASSIFICATION, _degraded())
        log = "\n".join(manager.get_logs(job_id))
        assert "⚠ Step 4/5 degraded — Chemical Classification: ClassyFire answered 0 of 4 BGCs" in log
        assert "Successfully finished Step 4/5" not in log
        assert manager.get_job(job_id).to_dict()["stage_status"][stage]["level"] == "degraded"
        # complete, and a step with no recorded level, keep the line the log always had
        reporter.complete_step(CHEMICAL_CLASSIFICATION, step_status.build_status([]))
        reporter.complete_step(BGC_MINING)
        assert "✓ Successfully finished Step 1/5" in "\n".join(manager.get_logs(job_id))


class TestProgressCards:
    """T429's finding: the ClassyFire card said `failed` with a count and the hosts, not the message the step recorded."""

    def _card(self, meta: dict[str, Any], tool: str = "classyfire") -> tuple[str, str]:
        manager, job_id = _job()
        if tool == "classyfire":
            pipeline_runner._report_classyfire_status(manager, job_id, meta, Path("r.json"))
        else:
            pipeline_runner._report_npclassifier_status(manager, job_id, meta, Path("r.json"))
        card = manager.get_job(job_id).tools[tool]
        return card.status, card.log_snippet

    def test_a_failed_classyfire_card_quotes_the_recorded_message(self) -> None:
        status, snippet = self._card(
            {
                "classyfire_unique_smiles": 4,
                "classyfire_classified": 0,
                "classyfire_mirror": "https://m",
                "classyfire_endpoint": "http://o",
                "classyfire_warnings": [{"smiles": f"C{n}", "message": CLASSYFIRE_500, "http_status": 500} for n in range(4)],
            }
        )
        assert status == "failed"
        assert snippet.startswith("All 4 SMILES unclassified or failed at https://m, http://o. Recorded: ClassyFire gave no usable answer")
        assert "HTTP 500 from ClassyFire" in snippet

    def test_a_classyfire_card_that_completed_with_misses_says_why_too_and_a_clean_one_adds_nothing(self) -> None:
        status, snippet = self._card(
            {
                "classyfire_unique_smiles": 3,
                "classyfire_classified": 2,
                "classyfire_warnings": [{"smiles": "C", "message": "no ClassyFire entity for InChIKey X; not submitted", "http_status": None}],
            }
        )
        assert status == "completed" and snippet.endswith("Recorded: no ClassyFire entity for InChIKey X; not submitted")
        _, clean = self._card({"classyfire_unique_smiles": 3, "classyfire_classified": 3, "classyfire_warnings": []})
        assert "Recorded" not in clean

    def test_a_structure_withheld_on_purpose_is_not_a_recorded_failure(self) -> None:
        _, snippet = self._card(
            {
                "classyfire_unique_smiles": 2,
                "classyfire_classified": 2,
                "classyfire_warnings": [{"smiles": "C[*]", "message": "incomplete structure; nothing was sent", "withheld": True}],
            }
        )
        assert "Recorded" not in snippet

    def test_a_long_message_is_cut_for_the_card_and_whole_in_the_report(self) -> None:
        long = "HTTP 500 " + "x" * 600
        _, snippet = self._card(
            {"classyfire_unique_smiles": 1, "classyfire_classified": 0, "classyfire_warnings": [{"smiles": "C", "message": long}]}
        )
        assert snippet.endswith("…") and len(snippet.split("Recorded: ")[1]) == pipeline_runner.CARD_MESSAGE_CHARS

    def test_the_npclassifier_card_quotes_its_recorded_message_the_same_way(self) -> None:
        status, snippet = self._card(
            {"npclassifier_unique_smiles": 2, "npclassifier_classified": 0, "npclassifier_warnings": [{"smiles": "C", "message": "RuntimeError: boom"}]},
            tool="npclassifier",
        )
        assert status == "failed" and snippet.endswith("Recorded: RuntimeError: boom")


class TestMergedDataset:
    def _sample(self, tmp_path: Path, *, with_status: bool = True) -> Path:
        sample = tmp_path / "S"
        (sample / "consolidated").mkdir(parents=True)
        (sample / "chemical_classification").mkdir()
        report = ChemicalClassificationReport(
            sample_id="S",
            created_at="t",
            classifications=[ChemicalClassification(bgc_id="B1")],
            step_status=_degraded() if with_status else None,
        )
        (sample / "chemical_classification" / "chemical_classification.json").write_text(json.dumps(report.model_dump()), encoding="utf-8")
        return sample

    def test_the_dataset_carries_each_steps_recorded_level_by_step_id(self, tmp_path: Path) -> None:
        sample = self._sample(tmp_path)
        mining = step_status.build_status([StepToolStatus(tool="antismash", label="antiSMASH", state="answered")], unit="tool_run")
        data = {"sample_id": "S", "bgcs": [{"consolidated_id": "B1"}], "step_status": mining.model_dump(mode="json")}
        enrichment = pipeline_runner.merge_step_reports(data, sample)
        assert enrichment.failures == [] and enrichment.warnings == []
        recorded = enrichment.data["metadata"][pipeline_runner.STEP_STATUS_KEY]
        assert set(recorded) == {"bgc_mining", "chemical_classification"}
        assert recorded["chemical_classification"]["level"] == "degraded" and recorded["bgc_mining"]["level"] == "complete"
        assert StepStatus.model_validate(recorded["chemical_classification"]) == _degraded()

    def test_a_report_written_before_the_field_has_no_entry_and_nothing_is_made_up(self, tmp_path: Path) -> None:
        sample = self._sample(tmp_path, with_status=False)
        enrichment = pipeline_runner.merge_step_reports({"sample_id": "S", "bgcs": [{"consolidated_id": "B1"}]}, sample)
        assert pipeline_runner.STEP_STATUS_KEY not in enrichment.data.get("metadata", {})
        assert enrichment.data["bgcs"][0]["chemical_classification"]["bgc_id"] == "B1"  # the records still merge

    def test_a_status_that_breaks_the_contract_is_a_warning_and_is_not_merged(self, tmp_path: Path) -> None:
        sample = self._sample(tmp_path)
        path = sample / "chemical_classification" / "chemical_classification.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["step_status"]["level"] = "complete"  # its tools say degraded
        path.write_text(json.dumps(payload), encoding="utf-8")
        enrichment = pipeline_runner.merge_step_reports({"sample_id": "S", "bgcs": [{"consolidated_id": "B1"}]}, sample)
        assert any("Chemical Classification: its recorded status level does not follow the contract" in w for w in enrichment.warnings)
        assert pipeline_runner.STEP_STATUS_KEY not in enrichment.data.get("metadata", {})


def test_every_stage_has_a_status_slot_and_no_card_was_lost() -> None:
    assert {tool["stage"] for tool in ALL_PIPELINE_TOOLS} == set(STAGE_IDS)
