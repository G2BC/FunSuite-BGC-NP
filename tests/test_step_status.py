"""T452: each step reports a status level (complete, degraded, failed), from what the step recorded.

The rule is :func:`funsuite_bgc_np.consolidation.models.level_for_tools`; the derivations are in ``step_status.py``. The web draws its own
per-cluster states from the same records (``web/src/utils/toolStates.ts``, decision 52): ``stepStatus.golden.json`` holds the counts the web
reads over the real records of the T429 and T430 scenario trees, ``web/src/tests/stepStatus.test.mjs`` pins the golden to the web's helper and
this file pins ``step_status.py`` to the golden, so the level a step writes and the states the web draws cannot drift.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from funsuite_bgc_np import step_status
from funsuite_bgc_np.bgc_annotate.reconcile import RECONCILE_ANNOTATOR
from funsuite_bgc_np.consolidation.models import (
    REST_NOT_REPRODUCIBLE_NOTE,
    AnnotationToolRun,
    BgcAnnotateReport,
    BioactivityProperties,
    BioactivityPropertiesReport,
    ChemicalClassification,
    ChemicalClassificationReport,
    ChemicalStructureReport,
    ConsolidatedSampleReport,
    RestResponse,
    StepStatus,
    StepToolStatus,
    TierAStructurePrediction,
    level_for_tools,
)
from funsuite_bgc_np.pipeline_steps import BGC_ANNOTATE, BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION
from funsuite_bgc_np.reporting import STEP_STATUS_LOG, PipelineReporter

REPO = Path(__file__).resolve().parents[1]
WEB_TESTS = REPO / "web" / "src" / "tests"


def tool(state: str, *, eligible: int | None = None, answered: int | None = None, **extra: Any) -> StepToolStatus:
    """A tool entry with consistent counts: ``eligible``/``answered`` decide ``missing``."""
    counts: dict[str, Any] = {}
    if eligible is not None:
        counts = {"eligible": eligible, "answered": answered or 0, "missing": eligible - (answered or 0)}
    return StepToolStatus(tool=extra.pop("name", "t"), label=extra.pop("label", "T"), state=state, **counts, **extra)


# ---------------------------------------------------------------------------------------------------------------------
# The rule
# ---------------------------------------------------------------------------------------------------------------------


class TestLevelRule:
    def test_every_asked_tool_answering_every_eligible_item_is_complete(self) -> None:
        assert level_for_tools([tool("answered", eligible=4, answered=4), tool("answered", eligible=2, answered=2)]) == "complete"

    def test_one_item_without_a_result_from_an_asked_tool_is_degraded(self) -> None:
        tools = [tool("degraded", eligible=4, answered=3), tool("answered", eligible=4, answered=4)]
        assert level_for_tools(tools) == "degraded"

    def test_clasyfire_answering_none_of_four_is_degraded_when_another_tool_answered(self) -> None:
        """The audit's case (C19): ClassyFire classified 0 of 4 SMILES and the step still said it succeeded."""
        classyfire = tool("failed", eligible=4, answered=0, name="classyfire", label="ClassyFire")
        npclassifier = tool("answered", eligible=4, answered=4, name="npclassifier", label="NP-Classifier")
        assert level_for_tools([classyfire, npclassifier]) == "degraded"

    def test_no_asked_tool_answering_anything_is_failed(self) -> None:
        assert level_for_tools([tool("failed", eligible=4, answered=0), tool("failed", eligible=2, answered=0)]) == "failed"

    def test_a_required_tool_that_failed_is_failed_whatever_the_others_did(self) -> None:
        routing = tool("failed", eligible=9, answered=0, required=True)
        assert level_for_tools([routing, tool("answered", eligible=9, answered=9)]) == "failed"

    def test_a_required_tool_that_missed_some_items_is_only_degraded(self) -> None:
        assert level_for_tools([tool("degraded", eligible=9, answered=8, required=True)]) == "degraded"

    def test_a_tool_not_asked_never_degrades(self) -> None:
        tools = [tool("answered", eligible=2, answered=2), tool("not_requested", eligible=0, answered=0), tool("no_items", eligible=0, answered=0)]
        assert level_for_tools(tools) == "complete"

    def test_nothing_eligible_is_complete_and_a_genome_with_no_bgc_is_a_result(self) -> None:
        assert level_for_tools([]) == "complete"
        assert level_for_tools([tool("no_items", eligible=0, answered=0)]) == "complete"

    def test_a_supporting_tool_does_not_count_as_the_step_having_made_something(self) -> None:
        """BGC Annotate: every annotator failed but reconciliation (which only works on their rows) finished: the step made nothing."""
        annotator = tool("failed", name="a", label="A")
        reconcile = tool("answered", name="r", label="R", required=True, supporting=True)
        assert level_for_tools([annotator, reconcile]) == "failed"
        assert level_for_tools([tool("answered", name="a", label="A"), reconcile]) == "complete"

    def test_the_model_refuses_a_level_the_tools_do_not_give(self) -> None:
        with pytest.raises(ValidationError, match="does not follow from the tools"):
            StepStatus(level="complete", summary="x", tools=[tool("failed", eligible=1, answered=0)])
        StepStatus(level="failed", summary="the step stopped")  # no tools: the job's record of a step that wrote no report

    def test_the_model_refuses_counts_that_do_not_add_up_or_a_state_that_contradicts_them(self) -> None:
        with pytest.raises(ValidationError, match="answered \\+ missing"):
            StepToolStatus(tool="t", label="T", state="answered", eligible=4, answered=3, missing=3)
        with pytest.raises(ValidationError, match="recorded together"):
            StepToolStatus(tool="t", label="T", state="answered", eligible=4)
        with pytest.raises(ValidationError, match="is degraded, not answered"):
            StepToolStatus(tool="t", label="T", state="answered", eligible=4, answered=3, missing=1)

    def test_a_response_hash_is_64_lower_case_hex_digits(self) -> None:
        with pytest.raises(ValidationError):
            RestResponse(service="ClassyFire", response_sha256="ABC")
        assert RestResponse(service="ClassyFire").reproducible is False
        with pytest.raises(ValidationError):
            RestResponse(service="ClassyFire", reproducible=True)


class TestReportsWrittenBeforeTheField:
    """A report written before T452 loads, and its status is 'not recorded' (None), never inferred as complete."""

    def test_the_five_reports_load_without_a_step_status(self) -> None:
        assert ChemicalClassificationReport.model_validate({"sample_id": "s", "created_at": "t"}).step_status is None
        assert BioactivityPropertiesReport.model_validate({"sample_id": "s", "created_at": "t"}).step_status is None
        assert ChemicalStructureReport.model_validate({"sample_id": "s", "created_at": "t"}).step_status is None
        assert ConsolidatedSampleReport.model_validate({"sample_id": "s", "created_at": "t"}).step_status is None
        annotate = BgcAnnotateReport.model_validate(
            {"sample_id": "s", "created_at": "t", "status": "no_annotator_run", "vocabulary_version": "1.4.0"}
        )
        assert annotate.step_status is None

    def test_a_status_round_trips_through_json(self) -> None:
        report = ChemicalClassificationReport(sample_id="s", created_at="t", step_status=step_status.build_status([tool("answered", eligible=1, answered=1)]))
        again = ChemicalClassificationReport.model_validate(json.loads(json.dumps(report.model_dump())))
        assert again.step_status == report.step_status and again.step_status is not None and again.step_status.level == "complete"


# ---------------------------------------------------------------------------------------------------------------------
# The producers' words: the prefixes this module reads are the producers' own
# ---------------------------------------------------------------------------------------------------------------------


class TestProducerWordsPinned:
    def test_the_skipped_prefix_is_the_one_every_producer_writes(self) -> None:
        from funsuite_bgc_np.bioactivity_properties import ADMET_AI_SKIPPED_REASON
        from funsuite_bgc_np.chemical_classification import (
            BGC_MAC_SKIPPED_REASON,
            NO_SMILES_REASON,
            skipped_reason,
        )
        from funsuite_bgc_np.chemical_structure import (
            BGC_MAP_SKIPPED_REASON,
            RAICHU_SKIPPED_REASON,
            RIPP_HUNTER_SKIPPED_REASON,
            raichu_not_run_reason,
        )

        for reason in (
            skipped_reason("classyfire"),
            skipped_reason("npclassifier"),
            BGC_MAC_SKIPPED_REASON,
            ADMET_AI_SKIPPED_REASON,
            BGC_MAP_SKIPPED_REASON,
            RAICHU_SKIPPED_REASON,
            raichu_not_run_reason(False, "maspr"),
            RIPP_HUNTER_SKIPPED_REASON,
        ):
            assert reason.startswith(step_status.SKIPPED_PREFIX), reason
        assert step_status.NO_SMILES_REASON == NO_SMILES_REASON

    def test_the_required_reconciliation_tool_is_the_annotator_the_runner_records(self) -> None:
        assert step_status.REQUIRED_TOOLS[BGC_ANNOTATE] == (RECONCILE_ANNOTATOR,) or RECONCILE_ANNOTATOR in step_status.REQUIRED_TOOLS[BGC_ANNOTATE]

    def test_the_mining_not_found_sentence_is_the_webs(self) -> None:
        text = (REPO / "web" / "src" / "utils" / "toolStates.ts").read_text(encoding="utf-8")
        assert f"MINING_NOT_FOUND_TEXT = '{step_status.MINING_NOT_FOUND_REASON}'" in text


# ---------------------------------------------------------------------------------------------------------------------
# The same counts as the web's own states, over the real records of the T429 and T430 trees
# ---------------------------------------------------------------------------------------------------------------------

GOLDEN = json.loads((WEB_TESTS / "stepStatus.golden.json").read_text(encoding="utf-8"))
TOOL_SCENARIOS = json.loads((WEB_TESTS / "toolStates.scenarios.json").read_text(encoding="utf-8"))
STRUCTURE_SCENARIOS = json.loads((WEB_TESTS / "chemicalStructure.scenarios.json").read_text(encoding="utf-8"))


def _dataset(name: str) -> dict[str, Any]:
    source, scenario = name.split("/", 1)
    return (TOOL_SCENARIOS if source == "toolStates" else STRUCTURE_SCENARIOS)[scenario]


def _status_of(name: str, step: str) -> StepStatus:
    bgcs = _dataset(name)["bgcs"]
    if step == "chemical_classification":
        records = [ChemicalClassification.model_validate(b["chemical_classification"]) for b in bgcs if b.get("chemical_classification")]
        return step_status.classification_status(ChemicalClassificationReport(sample_id="s", created_at="t", classifications=records))
    if step == "bioactivity_properties":
        records = [BioactivityProperties.model_validate(b["bioactivity_properties"]) for b in bgcs if b.get("bioactivity_properties")]
        return step_status.bioactivity_status(BioactivityPropertiesReport(sample_id="s", created_at="t", predictions=records))
    records = [TierAStructurePrediction.model_validate(b["structure_prediction"]) for b in bgcs if b.get("structure_prediction")]
    return step_status.structure_status(ChemicalStructureReport(sample_id="s", created_at="t", predictions=records))


CASES = [(name, step, tools) for name, steps in GOLDEN.items() for step, tools in steps.items()]


@pytest.mark.parametrize(("name", "step", "tools"), CASES, ids=[f"{n}:{s}" for n, s, _ in CASES])
def test_the_counts_equal_the_web_states_over_the_real_records(name: str, step: str, tools: dict[str, dict[str, int]]) -> None:
    status = _status_of(name, step)
    by_tool = {entry.tool: entry for entry in status.tools}
    for tool_id, counts in tools.items():
        entry = by_tool[tool_id]
        eligible = counts["answered"] + counts["failed"] + counts["no_answer"]
        assert (entry.eligible, entry.answered, entry.missing) == (eligible, counts["answered"], counts["failed"] + counts["no_answer"]), (
            f"{name}:{tool_id}"
        )
        if eligible == 0:
            assert entry.state == ("not_requested" if counts["skipped"] or counts["not_requested"] else "no_items"), f"{name}:{tool_id}"
        # a tool that did not answer for a reason the web calls Failed says that reason, verbatim
        if counts["failed"]:
            assert any(reason.reason for reason in entry.reasons), f"{name}:{tool_id}"


def test_the_real_cfdown_tree_is_degraded_and_says_which_tool_and_why() -> None:
    """T429's real tree: ClassyFire's server answered HTTP 500 for the one structure, NP-Classifier answered it, BGC-MAC was skipped."""
    status = _status_of("toolStates/cfdown", "chemical_classification")
    by_tool = {entry.tool: entry for entry in status.tools}
    assert by_tool["classyfire"].state == "failed" and (by_tool["classyfire"].eligible, by_tool["classyfire"].answered) == (1, 0)
    assert by_tool["classyfire"].reasons[0].http_status == 500 and "HTTP 500" in (by_tool["classyfire"].reasons[0].reason or "")
    assert by_tool["npclassifier"].state == "answered"
    assert by_tool["bgc_mac"].state == "not_requested" and by_tool["chamois"].state == "not_requested"
    assert status.level == "degraded"
    assert "ClassyFire answered 0 of 1 BGC" in status.summary and "HTTP 500" in status.summary
    assert "Not requested: BGC-MAC, CHAMOIS." in status.summary


def test_every_skipped_tool_is_not_requested_and_the_step_is_complete() -> None:
    """T429's `skipall` tree: every tool was skipped by the run, which asked for none of them: complete, not degraded."""
    for step in ("chemical_classification", "bioactivity_properties"):
        status = _status_of("toolStates/skipall", step)
        assert status.level == "complete", (step, status.summary)
        # PIKAChU has no skip flag: it answered its one structure; every tool the run skipped is not requested
        assert all(entry.state in ("not_requested", "no_items", "answered") for entry in status.tools)
        assert {entry.tool for entry in status.tools if entry.state == "not_requested"} >= {"classyfire", "bgc_mac"} or step == "bioactivity_properties"


# ---------------------------------------------------------------------------------------------------------------------
# BGC Annotate and BGC Mining
# ---------------------------------------------------------------------------------------------------------------------


def _run(annotator: str, status: str, reason: str | None = None, tool_name: str = "t") -> AnnotationToolRun:
    extra: dict[str, Any] = {}
    if status == "done":
        extra = {"tool_version": "1.0", "version_source": "live", "keys_searched": 10, "keys_with_rows": 4}
    return AnnotationToolRun(annotator=annotator, tool=tool_name, status=status, reason=reason, **extra)


def _annotate(*runs: AnnotationToolRun) -> StepStatus:
    searched = any(run.status == "done" and run.annotator != RECONCILE_ANNOTATOR for run in runs)
    report = BgcAnnotateReport(
        sample_id="s",
        created_at="t",
        status="annotated" if searched else "no_annotator_run",
        vocabulary_version="1.4.0",
        tool_runs=list(runs),
    )
    return step_status.annotate_status(report)


class TestBgcAnnotate:
    def test_every_annotator_done_is_complete(self) -> None:
        status = _annotate(_run("dbcan", "done"), _run("merops", "done"), _run(RECONCILE_ANNOTATOR, "done", tool_name="funsuite"))
        assert status.level == "complete" and status.unit == "tool_run"
        assert {tool.tool for tool in status.tools} == {"dbcan", "merops", RECONCILE_ANNOTATOR}
        assert next(tool for tool in status.tools if tool.tool == "dbcan").note == "4 of 10 protein(s) with a row"

    def test_a_failed_annotator_is_degraded_with_its_recorded_reason(self) -> None:
        status = _annotate(_run("dbcan", "done"), _run("merops", "failed", "DIAMOND died"), _run(RECONCILE_ANNOTATOR, "done", tool_name="funsuite"))
        assert status.level == "degraded"
        assert "merops failed (DIAMOND died)" in status.summary and "Answered every eligible item: dbcan" in status.summary

    def test_an_annotator_the_run_did_not_ask_for_does_not_degrade(self) -> None:
        status = _annotate(
            _run("dbcan", "done"), _run("cupp", "not_requested", "not requested (opt-in)"), _run(RECONCILE_ANNOTATOR, "done", tool_name="funsuite")
        )
        assert status.level == "complete" and "Not requested: cupp." in status.summary

    def test_every_annotator_failed_is_failed_though_reconciliation_ran(self) -> None:
        status = _annotate(_run("dbcan", "failed", "boom"), _run(RECONCILE_ANNOTATOR, "done", tool_name="funsuite"))
        assert status.level == "failed"

    def test_reconciliation_failing_is_failed_whatever_the_annotators_did(self) -> None:
        status = _annotate(_run("dbcan", "done"), _run(RECONCILE_ANNOTATOR, "failed", "policies broken", tool_name="funsuite"))
        assert status.level == "failed" and "Reconciliation failed (policies broken)" in status.summary

    def test_a_tool_of_an_annotator_that_runs_several_is_named_by_both(self) -> None:
        status = _annotate(_run("localization", "done", tool_name="SignalP"), _run("localization", "not_requested", "not installed", tool_name="DeepLoc"))
        assert {tool.tool for tool in status.tools} == {"localization/SignalP", "localization/DeepLoc"}
        assert status.level == "complete"

    def test_a_failed_export_degrades_and_a_written_one_is_listed(self) -> None:
        report = BgcAnnotateReport(
            sample_id="s",
            created_at="t",
            status="annotated",
            vocabulary_version="1.4.0",
            tool_runs=[_run("dbcan", "done")],
            metadata={"exports": {"status": "failed", "reason": "exports not written: OSError"}},
        )
        status = step_status.annotate_status(report)
        assert status.level == "degraded" and "Exports (TSV, GFF3, GenBank) failed (exports not written: OSError)" in status.summary


def _mining_report(**metadata: Any) -> ConsolidatedSampleReport:
    return ConsolidatedSampleReport(
        sample_id="s",
        created_at="t",
        tools_detected=metadata.pop("tools_detected", []),
        metadata=metadata,
    )


class TestBgcMining:
    def test_every_asked_tool_found_is_complete_and_a_tool_that_called_nothing_is_an_answer(self) -> None:
        report = _mining_report(
            tools_detected=["antiSMASH", "f-BGM"],
            tool_runs={"antiSMASH": {"predictions": 5, "notes": []}, "f-BGM": {"predictions": 0, "notes": []}},
            mibig_blast={"status": "completed", "method": "upstream:diamond@2.1", "summary": "searched", "outcome": "ranked"},
            bigscape={"status": "skipped", "reason": "--skip-bigscape"},
        )
        status = step_status.mining_status(report, ["antismash", "fbgm"])
        assert status.level == "complete"
        by_tool = {tool.tool: tool for tool in status.tools}
        assert by_tool["fbgm"].note == "0 prediction(s)" and by_tool["bigscape"].state == "not_requested"
        assert by_tool["bigscape"].reasons[0].reason == "--skip-bigscape"

    def test_the_names_the_parsers_give_are_matched_to_the_tools_asked_for(self) -> None:
        """The antiSMASH parser's tool name is `antiSMASH_8`, FunBGCeX's `FunBGCeX`, icsBGC's `icsbgc`: all of them are answers to `--tools`."""
        runs = {name: {"predictions": 2, "notes": []} for name in ("antiSMASH_8", "f-BGM", "FunBGCeX", "icsbgc")}
        report = _mining_report(tools_detected=list(runs), tool_runs=runs)
        status = step_status.mining_status(report, ["antismash", "fbgm", "funbgcex", "icsbgc"])
        assert status.level == "complete" and [t.tool for t in status.tools] == ["antismash", "funbgcex", "fbgm", "icsbgc"]
        assert next(t for t in status.tools if t.tool == "antismash").note == "2 prediction(s)"

    def test_an_asked_tool_with_no_output_is_degraded_and_says_so_in_the_webs_words(self) -> None:
        report = _mining_report(tools_detected=["antiSMASH"], tool_runs={"antiSMASH": {"predictions": 5, "notes": []}})
        status = step_status.mining_status(report, ["antismash", "funbgcex"])
        assert status.level == "degraded"
        assert f"FunBGCeX failed ({step_status.MINING_NOT_FOUND_REASON})" in status.summary

    def test_without_the_list_of_asked_tools_only_the_tools_found_are_listed(self) -> None:
        report = _mining_report(tools_detected=["antiSMASH"], tool_runs={"antiSMASH": {"predictions": 1, "notes": []}})
        assert [tool.tool for tool in step_status.mining_status(report).tools] == ["antismash"]

    def test_corefinder_failing_degrades(self) -> None:
        report = _mining_report(
            tools_detected=["antiSMASH"],
            tool_runs={"antiSMASH": {"predictions": 1, "notes": []}},
            corefinder={"status": "failed", "error": "model missing"},
        )
        status = step_status.mining_status(report, ["antismash"])
        assert status.level == "degraded" and "CoreFinder failed (model missing)" in status.summary

    def test_no_asked_tool_found_is_failed(self) -> None:
        assert step_status.mining_status(_mining_report(), ["antismash", "fbgm"]).level == "failed"


# ---------------------------------------------------------------------------------------------------------------------
# The line a step ends with
# ---------------------------------------------------------------------------------------------------------------------


class TestStepEndLine:
    def _degraded(self) -> StepStatus:
        return step_status.build_status(
            [
                tool("failed", eligible=4, answered=0, name="classyfire", label="ClassyFire", reasons=[{"reason": "HTTP 500 from ClassyFire", "http_status": 500, "count": 4}]),
                tool("answered", eligible=4, answered=4, name="npclassifier", label="NP-Classifier"),
            ]
        )

    def test_the_line_says_the_level_the_tool_the_counts_and_the_reason(self) -> None:
        line = step_status.status_line(CHEMICAL_CLASSIFICATION, self._degraded())
        assert line.startswith("⚠ Step 4/5 degraded — Chemical Classification: ClassyFire answered 0 of 4 BGCs (HTTP 500 from ClassyFire)")
        assert step_status.status_line(CHEMICAL_CLASSIFICATION, None) == "✓ Step 4/5 complete — Chemical Classification"
        failed = step_status.status_line(BIOACTIVITY_PROPERTIES, step_status.failed_status("ADMET-AI broke"))
        assert failed == "✗ Step 5/5 failed — Bioactivity & Properties: ADMET-AI broke"

    def test_the_reporter_prints_the_line_and_appends_it_to_the_steps_log(self, tmp_path: Path, capsys) -> None:
        reporter = PipelineReporter(tmp_path)
        reporter.start_tool(CHEMICAL_CLASSIFICATION, 1, 1, "x")
        reporter.complete_step(CHEMICAL_CLASSIFICATION, self._degraded())
        out = capsys.readouterr().out
        assert "⚠ Step 4/5 degraded — Chemical Classification: ClassyFire answered 0 of 4 BGCs" in out
        log = reporter.run_dir / CHEMICAL_CLASSIFICATION / STEP_STATUS_LOG
        assert "degraded — Chemical Classification" in log.read_text(encoding="utf-8")
        # no status: the plain line, and nothing is claimed about the level
        reporter.complete_step(CHEMICAL_CLASSIFICATION)
        assert "✓ Step 4/5 complete — Chemical Classification\n" in capsys.readouterr().out

    def test_a_step_that_stopped_says_failed_on_the_terminal_and_in_its_log(self, tmp_path: Path, capsys) -> None:
        reporter = PipelineReporter(tmp_path)
        reporter.start_tool(BIOACTIVITY_PROPERTIES, 1, 1, "x")
        reporter.fail_step(BIOACTIVITY_PROPERTIES, "ADMET-AI did not run")
        assert "✗ Step 5/5 failed — Bioactivity & Properties: ADMET-AI did not run" in capsys.readouterr().out
        assert (reporter.run_dir / BIOACTIVITY_PROPERTIES / STEP_STATUS_LOG).is_file()
        assert reporter.current_step is None

    def test_a_status_a_part_of_the_step_recorded_is_printed_when_the_step_ends_the_worst_kept(self, tmp_path: Path, capsys) -> None:
        reporter = PipelineReporter(tmp_path)
        reporter.note_status("bgc_mining", step_status.build_status([tool("answered", eligible=1, answered=1)]))
        reporter.note_status("bgc_mining", self._degraded())
        reporter.note_status("bgc_mining", step_status.build_status([tool("answered", eligible=1, answered=1)]))
        reporter.complete_step("bgc_mining")
        assert "⚠ Step 1/5 degraded — BGC Mining" in capsys.readouterr().out
        reporter.complete_step("bgc_mining")  # taken once: the next ending is plain
        assert "✓ Step 1/5 complete — BGC Mining\n" in capsys.readouterr().out


# ---------------------------------------------------------------------------------------------------------------------
# REST provenance
# ---------------------------------------------------------------------------------------------------------------------


class TestRestProvenance:
    def test_the_hash_is_the_sha256_of_the_body_as_received_and_the_server_header_is_verbatim(self) -> None:
        body = b'{"classification_version": "2.1"}\n'
        record = step_status.rest_response(
            "ClassyFire",
            source="https://cfb.fiehnlab.ucdavis.edu",
            http_status=200,
            headers={"Server": "waitress", "Content-Type": "application/json"},
            body=body,
            service_version="2.1",
            retrieved_at="2026-10-28T00:00:00+00:00",
        )
        assert record["response_sha256"] == hashlib.sha256(body).hexdigest() and record["response_bytes"] == len(body)
        assert record["server_header"] == "waitress" and record["service_version"] == "2.1" and record["reproducible"] is False
        assert RestResponse.model_validate(record).service == "ClassyFire"

    def test_a_response_with_no_body_has_no_hash_and_never_a_made_up_one(self) -> None:
        record = step_status.rest_response("Deep-PK", source="https://x", http_status=None, headers=None, body=None, service_version=None, retrieved_at=None, note="old cache")
        assert record["response_sha256"] is None and record["response_bytes"] is None and record["server_header"] is None and record["note"] == "old cache"

    def test_the_summary_counts_the_answers_the_hashes_and_the_distinct_versions(self) -> None:
        answers = [
            {"response_sha256": "a" * 64, "service_version": "2.1", "server_header": "waitress", "source": "https://m"},
            {"response_sha256": None, "service_version": "2.1", "server_header": None, "source": "https://m"},
            None,
        ]
        summary = step_status.rest_summary("ClassyFire", answers)
        assert summary is not None
        assert (summary.answers, summary.answers_with_hash) == (2, 1)
        assert summary.service_versions == ["2.1"] and summary.server_headers == ["waitress"] and summary.sources == ["https://m"]
        assert summary.reproducible is False and summary.note == REST_NOT_REPRODUCIBLE_NOTE
        assert step_status.rest_summary("ClassyFire", []) is None
