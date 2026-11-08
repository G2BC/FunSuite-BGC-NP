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

from gene_prediction_testkit import (
    complete_report,
    degraded_report,
    failed_report,
    failure,
    gene,
    input_block,
    member,
    opted_out,
    run,
    zero_genes_report,
)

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
    GenePredictionReport,
    RestResponse,
    StepStatus,
    StepToolStatus,
    TierAStructurePrediction,
    level_for_tools,
)
from funsuite_bgc_np.gene_prediction import finalize_report
from funsuite_bgc_np.pipeline_steps import BGC_ANNOTATE, BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, GENE_PREDICTION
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
            CHAMOIS_NO_ANTISMASH_REGION_REASON,
            CHAMOIS_NO_ANTISMASH_REGION_SAMPLE_REASON,
            NO_SMILES_REASON,
            skipped_reason,
        )
        from funsuite_bgc_np.chemical_structure import (
            BGC_MAP_SKIPPED_REASON,
            RAICHU_SKIPPED_REASON,
            RIPP_HUNTER_NO_ANTISMASH_REGION_REASON,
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
            CHAMOIS_NO_ANTISMASH_REGION_REASON,  # T631: step_status leaves such a BGC out of CHAMOIS's eligible items
            CHAMOIS_NO_ANTISMASH_REGION_SAMPLE_REASON,
            RIPP_HUNTER_NO_ANTISMASH_REGION_REASON,  # T765: the same rule for the RiPP precursor hunter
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


def _ripp_record(bgc_id: str, error: str | None) -> TierAStructurePrediction:
    """A RiPP record on the Partial route whose precursor hunter did not run (``ripp_hunter_method`` is written exactly then)."""
    metadata: dict[str, Any] = {"ripp_hunter_method": "not_computed"}
    if error is not None:
        metadata["ripp_hunter_error"] = error
    return TierAStructurePrediction(
        bgc_id=bgc_id, consensus_class="RiPP", status="Eligible - RiPP", structure_route="A_PARTIAL", metadata=metadata
    )


def test_a_ripp_hunter_skipped_where_antismash_predicted_nothing_is_not_a_missing_result() -> None:
    """T765 (the user's answer of 2026-11-08, "Skipped, like CHAMOIS"): such a BGC is not an eligible item of the hunter, as CHAMOIS's is not of
    CHAMOIS: the hunter is `not_requested` when every RiPP record is skipped, and `answered` over the others when some read a region."""
    from funsuite_bgc_np.chemical_structure import RIPP_HUNTER_NO_ANTISMASH_REGION_REASON

    def hunter(*records: TierAStructurePrediction) -> StepToolStatus:
        status = step_status.structure_status(ChemicalStructureReport(sample_id="s", created_at="t", predictions=list(records)))
        return {entry.tool: entry for entry in status.tools}["ripp_hunter"]

    skipped = hunter(_ripp_record("A", RIPP_HUNTER_NO_ANTISMASH_REGION_REASON), _ripp_record("B", RIPP_HUNTER_NO_ANTISMASH_REGION_REASON))
    assert (skipped.state, skipped.eligible, skipped.missing) == ("not_requested", 0, 0)
    failed = hunter(_ripp_record("A", "RiPP precursor search not run, no antiSMASH region GenBank to read: no antiSMASH directory given"))
    assert (failed.state, failed.eligible, failed.missing) == ("failed", 1, 1)
    # a skipped BGC beside one the hunter was asked about changes neither the count nor the level of the other
    mixed = hunter(_ripp_record("A", RIPP_HUNTER_NO_ANTISMASH_REGION_REASON), _ripp_record("B", "RiPP precursor search not run, no antiSMASH region GenBank to read: x"))
    assert (mixed.state, mixed.eligible, mixed.answered, mixed.missing) == ("failed", 1, 0, 1)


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


# ---------------------------------------------------------------------------------------------------------------------
# Gene Prediction (T547): failed, degraded, complete and zero genes
# ---------------------------------------------------------------------------------------------------------------------


def _report(strategy: str, members: list[Any], runs: list[Any], genes: list[Any] | None = None) -> GenePredictionReport:
    """A Gene Prediction report that is not closed: no status and no flag, so ``gene_prediction_status`` is asked about what the tools did."""
    return GenePredictionReport(
        sample_id="S",
        created_at="t",
        input=input_block(),
        max_sequence_bp_used=1_192_580,
        strategy=strategy,
        policy_version="1.0.0",
        strategy_members=members,
        predictors=runs,
        genes=genes or [],
    )


def _kept(tag: str = "S_g1") -> Any:
    return gene(tag, 10, 400, 1, "MKVLAAGIV")


class TestGenePredictionStatus:
    def test_every_asked_tool_answering_is_complete_and_the_line_says_so(self) -> None:
        report = _report("combined", [member("geneml", "geneML"), member("tiberius", "Tiberius")], [run("geneml", "geneML", genes_called=1), run("tiberius", "Tiberius", genes_called=1)], [_kept()])
        status = step_status.gene_prediction_status(report)
        assert status.level == "complete" and status.unit == "tool_run" and status.method == "funsuite-heuristic:step-status"
        assert status.summary == "Every asked tool answered every eligible item (geneML, Tiberius). 1 intact gene model(s) kept."
        line = step_status.status_line(GENE_PREDICTION, status)
        assert line.startswith("✓ Step 0/5 complete — Gene Prediction: Every asked tool answered") and "1 intact gene model(s) kept." in line
        assert [(tool.tool, tool.state, tool.note) for tool in status.tools] == [("geneml", "answered", "1 gene model(s) proposed"), ("tiberius", "answered", "1 gene model(s) proposed")]

    def test_the_status_is_a_valid_step_status_that_survives_a_round_trip(self) -> None:
        status = step_status.gene_prediction_status(complete_report())
        assert StepStatus.model_validate(status.model_dump(mode="json")) == status

    def test_a_predictor_that_failed_while_another_made_models_is_degraded_with_the_recorded_reason(self) -> None:
        status = degraded_report().step_status
        assert status is not None and status.level == "degraded"
        assert status.summary.startswith("Tiberius failed (tiberius exited with status 1: out of memory). Answered every eligible item: geneML.")
        line = step_status.status_line(GENE_PREDICTION, status)
        assert line.startswith("⚠ Step 0/5 degraded — Gene Prediction: Tiberius failed (tiberius exited with status 1")
        tiberius = next(tool for tool in status.tools if tool.tool == "tiberius")
        assert tiberius.state == "failed" and tiberius.reasons[0].reason == "tiberius exited with status 1: out of memory"

    def test_a_starship_with_no_sequenced_host_is_complete_and_the_line_names_the_assemblies(self) -> None:
        """T653: the host step answered "no sequenced host holds this sequence"; the step is complete and its sentence carries the note."""
        from funsuite_bgc_np.consolidation.models import HostLookupAttempt, HostModelsRecord

        note = "no sequenced host holds this sequence: the 1 assembly of its organism found by name (GCF_1.1) did not place it at identity >= 0.99, so the genes were predicted without host-genome models"
        report = _report(
            "combined",
            [member("geneml", "geneML"), member("host_models", "Host-genome models (NCBI)", "host_curation")],
            [run("geneml", "geneML", genes_called=1), run("host_models", "Host-genome models (NCBI)", "host_curation", note=note, genes_called=0)],
            [_kept()],
        ).model_copy(update={"host_models": HostModelsRecord(
            source="ncbi", status="placement_failed", reason="organism_name GCF_1.1: assembly: the input did not place at identity >= 0.99",
            lookup=[HostLookupAttempt(source="organism_name", value="GCF_1.1", outcome="placement_failed", reason="assembly: the input did not place at identity >= 0.99")],
        )})
        status = step_status.gene_prediction_status(report)
        assert status.level == "complete"
        assert status.summary.endswith(f"1 intact gene model(s) kept. Host-genome models: {note}.")
        assert step_status.status_line(GENE_PREDICTION, status).startswith("✓ Step 0/5 complete — Gene Prediction:")

    def test_a_supporting_tool_that_failed_degrades_the_step_but_does_not_fail_it(self) -> None:
        report = _report(
            "combined",
            [member("geneml", "geneML"), member("miniprot", "miniprot", "protein_evidence")],
            [run("geneml", "geneML", genes_called=1), run("miniprot", "miniprot", "protein_evidence", state="failed", reasons=failure("miniprot exited with status 1"))],
            [_kept()],
        )
        status = step_status.gene_prediction_status(report)
        assert status.level == "degraded" and "miniprot failed (miniprot exited with status 1)" in status.summary

    def test_the_required_tool_of_the_strategy_failing_fails_the_step_whatever_else_answered(self) -> None:
        report = _report(
            "combined",
            [member("geneml", "geneML"), member("tsebra", "TSEBRA", "consensus")],
            [run("geneml", "geneML", genes_called=3), run("tsebra", "TSEBRA", "consensus", state="failed", required=True, reasons=failure("TSEBRA wrote no output"))],
        )
        status = step_status.gene_prediction_status(report)
        assert status.level == "failed" and "TSEBRA failed (TSEBRA wrote no output)" in status.summary
        assert "gene model(s) kept" not in status.summary and "no_gene_predicted" not in status.summary  # a failed step claims no result

    def test_the_one_predictor_of_a_single_predictor_strategy_failing_is_failed(self) -> None:
        status = failed_report().step_status
        assert status is not None and status.level == "failed" and status.tools[0].required
        assert step_status.status_line(GENE_PREDICTION, status).startswith("✗ Step 0/5 failed — Gene Prediction: Tiberius failed (the model clamped")

    def test_every_predictor_failing_is_failed_even_when_none_is_required(self) -> None:
        report = _report(
            "combined",
            [member("geneml", "geneML"), member("tiberius", "Tiberius")],
            [run("geneml", "geneML", state="failed", reasons=failure("a")), run("tiberius", "Tiberius", state="failed", reasons=failure("b"))],
        )
        assert step_status.gene_prediction_status(report).level == "failed"

    def test_no_predictor_answering_because_none_was_asked_is_failed_and_says_so(self) -> None:
        """Every predictor opted out, or only supporting tools asked: no predictor answered (spec §7)."""
        for members, runs in (
            ([opted_out("annevo", "ANNEVO")], []),
            ([opted_out("annevo", "ANNEVO"), member("miniprot", "miniprot", "protein_evidence")], [run("miniprot", "miniprot", "protein_evidence")]),
            ([], []),
        ):
            status = step_status.gene_prediction_status(_report("combined", members, runs))
            assert status.level == "failed", members
            assert [tool.tool for tool in status.tools if tool.state == "failed"] == ["predictors"]
            assert status.tools[-1].reasons[0].reason == step_status.GENE_PREDICTION_NO_PREDICTOR_REASON
            assert step_status.GENE_PREDICTION_NO_PREDICTOR_REASON in status.summary

    def test_a_member_the_user_opted_out_of_is_not_requested_and_never_a_failure(self) -> None:
        status = complete_report().step_status
        assert status is not None and status.level == "complete"
        annevo = next(tool for tool in status.tools if tool.tool == "annevo")
        assert annevo.state == "not_requested" and annevo.label == "ANNEVO"
        assert annevo.reasons[0].reason == step_status.GENE_PREDICTION_OPTED_OUT_REASON
        assert "Not requested: ANNEVO." in status.summary

    def test_opting_out_of_one_predictor_does_not_make_the_step_fail_when_another_answers(self) -> None:
        report = _report("combined", [member("geneml", "geneML"), opted_out("annevo", "ANNEVO")], [run("geneml", "geneML", genes_called=0)])
        assert step_status.gene_prediction_status(report).level == "complete"

    def test_a_tool_the_strategy_did_not_ask_for_in_this_run_is_not_requested(self) -> None:
        report = _report(
            "combined",
            [member("geneml", "geneML"), member("hostcuration", "Host curation", "host_curation", run=False)],
            [run("geneml", "geneML", genes_called=1), run("hostcuration", "Host curation", "host_curation", state="not_requested", reasons=failure("no host found"))],
            [_kept()],
        )
        status = step_status.gene_prediction_status(report)
        assert status.level == "complete" and "Not requested: Host curation." in status.summary

    def test_zero_genes_is_a_complete_result_flagged_no_gene_predicted(self) -> None:
        report = zero_genes_report()
        assert report.step_status is not None and report.step_status.level == "complete"
        assert report.flags == ["no_gene_predicted"] and report.genes == []
        assert report.step_status.summary.endswith("No gene was predicted (no_gene_predicted).")
        assert step_status.status_line(GENE_PREDICTION, report.step_status).startswith("✓ Step 0/5 complete — Gene Prediction:")

    def test_zero_genes_with_a_failed_member_is_degraded_and_flagged(self) -> None:
        report = finalize_report(
            _report("combined", [member("geneml", "geneML"), member("tiberius", "Tiberius")], [run("geneml", "geneML", genes_called=0), run("tiberius", "Tiberius", state="failed", reasons=failure("boom"))])
        )
        assert report.step_status is not None and report.step_status.level == "degraded" and report.flags == ["no_gene_predicted"]

    def test_the_level_follows_the_tools_by_the_one_rule(self) -> None:
        for built in (complete_report(), degraded_report(), zero_genes_report(), failed_report()):
            assert built.step_status is not None
            assert built.step_status.level == level_for_tools(built.step_status.tools)

    def test_a_failed_tool_with_no_recorded_reason_is_said_without_inventing_one(self) -> None:
        report = _report("combined", [member("geneml", "geneML"), member("tiberius", "Tiberius")], [run("geneml", "geneML", genes_called=1), run("tiberius", "Tiberius", state="failed")], [_kept()])
        status = step_status.gene_prediction_status(report)
        assert status.level == "degraded" and status.summary.startswith("Tiberius failed. Answered every eligible item: geneML.")
        assert [tool.reasons for tool in status.tools if tool.tool == "tiberius"] == [[]]  # no reason recorded: none is made up

    def test_the_reporter_prints_the_step_0_line_and_appends_it_to_the_steps_log(self, tmp_path: Path, capsys) -> None:
        reporter = PipelineReporter(tmp_path)
        reporter.start_tool(GENE_PREDICTION, 1, 1, "x")
        reporter.complete_step(GENE_PREDICTION, degraded_report().step_status)
        assert "⚠ Step 0/5 degraded — Gene Prediction: Tiberius failed" in capsys.readouterr().out
        log = reporter.run_dir / GENE_PREDICTION / STEP_STATUS_LOG
        assert "degraded — Gene Prediction" in log.read_text(encoding="utf-8")
        reporter.complete_step(GENE_PREDICTION)  # no status: the plain line, nothing claimed
        assert "✓ Step 0/5 complete — Gene Prediction\n" in capsys.readouterr().out
