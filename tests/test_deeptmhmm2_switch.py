"""BGC Annotate can leave DeepTMHMM2 out of its InterProScan run (T655, the user's decision of 2026-11-01).

Measured in the six-Starship pilot, DeepTMHMM2 (an amd64-only image, one CPU a protein) was the critical path of every run. The switch,
on by default (a run that does not use it is what it was): ``funsuite bgc-annotate --no-deeptmhmm2``, the Snakemake key
``bgc_annotate.deeptmhmm2.enabled: false`` and a web job's JSON boolean ``deeptmhmm2``. It reaches ``interproscan_ingest`` as
``AnnotatorContext.options["deeptmhmm2"]``; the application list is in the cache key; the run record and the summary say why the member
is absent; ``localization``'s ``DeepTMHMM2`` tool run is ``not_requested`` with that reason; DeepTMHMM2's engine-memory floor and
``results.deeptmhmm2`` are not demanded. Small synthetic inputs only: the 7-protein localization fixture and a stand-in InterProScan.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from test_annotation_localization import _fake, _rows, _tree
from test_interproscan import GIB, _preflight_install

from funsuite_bgc_np import cli, interproscan, step_reports
from funsuite_bgc_np.bgc_annotate import load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate.interproscan_ingest import InterProScanIngest
from funsuite_bgc_np.bgc_annotate.localization import Localization
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.interproscan import (
    DEEPTMHMM2,
    DEEPTMHMM2_LEFT_OUT_REASON,
    DEFAULT_APPLICATIONS,
    check_interproscan,
    check_interproscan_health,
    expected_applications,
    left_out_members,
    members_not_run,
    run_applications,
    run_parameters,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
OFF = {"interproscan_ingest": {"deeptmhmm2": False}}
SIGNALP = {"SignalP-Euk": {"mode": "fast"}}


# --------------------------------------------------------------------------- the member list, the record, the pre-flight


class TestTheMemberListAndTheRecord:
    def test_the_default_is_every_installed_member_and_nothing_changes(self):
        assert expected_applications({}) == list(DEFAULT_APPLICATIONS) and DEEPTMHMM2 in DEFAULT_APPLICATIONS
        assert expected_applications({}, deeptmhmm2=True) == expected_applications({})
        assert left_out_members() == left_out_members(True) == {}
        # the parameters of a run that leaves nothing out are what they always were: no key of this card
        assert "left_out" not in run_parameters(["Pfam"], cpus=2)
        assert run_parameters(["Pfam"], cpus=2, left_out={}) == run_parameters(["Pfam"], cpus=2)

    def test_without_deeptmhmm2_every_other_member_is_kept_the_licensed_ones_included(self):
        free = expected_applications({}, deeptmhmm2=False)
        assert free == [app for app in DEFAULT_APPLICATIONS if app != DEEPTMHMM2] and len(free) == len(DEFAULT_APPLICATIONS) - 1
        assert expected_applications(SIGNALP, deeptmhmm2=False) == [*free, "SignalP-Euk"]
        assert run_applications(None, licensed=SIGNALP, deeptmhmm2=False) == [*free, "SignalP-Euk"]
        # a list names its members itself: the switch is about the installed set
        assert run_applications("Pfam,DeepTMHMM2", deeptmhmm2=False) == ["Pfam", "DeepTMHMM2"]
        assert DEEPTMHMM2 not in interproscan.deep_learning_members() or DEEPTMHMM2 in DEFAULT_APPLICATIONS
        # its image is not pulled in the run's image list either
        assert "interpro/deeptmhmm2:0.1.0-ffccb76" in interproscan.interproscan_images(list(DEFAULT_APPLICATIONS))
        assert "interpro/deeptmhmm2:0.1.0-ffccb76" not in interproscan.interproscan_images(free)

    def test_the_record_says_it_was_left_out_at_the_users_request(self):
        reasons = members_not_run(expected_applications({}, deeptmhmm2=False), licensed={}, left_out=left_out_members(False))
        assert reasons[DEEPTMHMM2] == DEEPTMHMM2_LEFT_OUT_REASON
        assert "left out of this run at the user's request" in reasons[DEEPTMHMM2] and "--no-deeptmhmm2" in reasons[DEEPTMHMM2]
        assert "bgc_annotate.deeptmhmm2.enabled: false" in reasons[DEEPTMHMM2] and "deeptmhmm2: false" in reasons[DEEPTMHMM2]
        # without the left_out argument the generic reason, as before
        assert members_not_run(expected_applications({}, deeptmhmm2=False), licensed={})[DEEPTMHMM2].startswith("not in the applications asked for")
        params = run_parameters(["Pfam"], cpus=2, left_out=left_out_members(False))
        assert params["left_out"] == {DEEPTMHMM2: DEEPTMHMM2_LEFT_OUT_REASON}
        # the run is told from a run that left nothing out (the parameters are part of what a cached run is reused on)
        assert not interproscan._same_run_parameters(params, run_parameters(["Pfam"], cpus=2))

    def test_the_engine_memory_floor_is_not_demanded_of_a_run_without_it(self, monkeypatch, tmp_path):
        _preflight_install(monkeypatch, tmp_path)
        monkeypatch.setattr("funsuite_bgc_np.interproscan.engine_memory_bytes", lambda engine: 6 * GIB)
        # the default run is refused by an engine of 6 GB, naming the switch that leaves it out ...
        [problem] = check_interproscan()["interproscan_engine_memory"]
        assert "7680 MiB" in problem and "--no-deeptmhmm2" in problem
        assert problem in check_interproscan_health()["errors"]
        # ... and the run that leaves it out is not (the stand-in install's own TreeGrafter script is the one thing the health record still names)
        assert check_interproscan(deeptmhmm2=False)["interproscan_engine_memory"] == []
        health = check_interproscan_health(deeptmhmm2=False)
        assert DEEPTMHMM2 not in health["applications"] and not any("7680 MiB" in error for error in health["errors"])
        # the run's own check (what `prepare_interproscan` makes of the members it is given) is the same function
        assert interproscan.engine_memory_problem("docker", expected_applications(deeptmhmm2=False), engine_memory=6 * GIB) is None
        assert "7680 MiB" in interproscan.engine_memory_problem("docker", expected_applications(), engine_memory=6 * GIB)

    def test_every_pre_flight_route_verifies_the_run_that_is_made(self, monkeypatch):
        from funsuite_bgc_np import setup_tools

        seen: list[tuple[str, bool]] = []
        monkeypatch.setattr(
            setup_tools,
            "check_interproscan_health",
            lambda deeptmhmm2=True: seen.append(("interproscan", deeptmhmm2)) or {"ready": True, "errors": [], "assets": {}},
        )
        setup_tools.ensure_tool_ready("interproscan")
        setup_tools.ensure_tool_ready("interproscan", deeptmhmm2=False)
        setup_tools.check_tool_health("interproscan", deeptmhmm2=False)
        assert seen == [("interproscan", True), ("interproscan", False), ("interproscan", False)]
        # the gate of the workflow: only InterProScan is verified for it, the other tools as they were
        calls: list[tuple[str, dict[str, Any]]] = []
        monkeypatch.setattr(setup_tools, "ensure_tool_ready", lambda name, **kwargs: calls.append((name, kwargs)))
        setup_tools.preflight_check_tools({"bgc_annotate": ["interproscan", "smips"]}, deeptmhmm2=False)
        setup_tools.preflight_check_tools({"bgc_annotate": ["interproscan", "smips"]})
        assert [(n, k.get("deeptmhmm2", True)) for n, k in calls] == [("interproscan", False), ("smips", True), ("interproscan", True), ("smips", True)]
        # the switch is about InterProScan: any other tool refuses it
        with pytest.raises(ValueError, match="interproscan only"):
            setup_tools.check_tool_health("smips", deeptmhmm2=False)


# --------------------------------------------------------------------------- the annotators


def _run(sample: Path, options: dict[str, dict[str, Any]] | None = None, fake=None) -> tuple[BgcAnnotateReport, Any]:
    fake = fake or _fake()
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    with fake.active():
        report = run_bgc_annotate(
            scope,
            sample / step_reports.BGC_ANNOTATE_REPORT,
            [InterProScanIngest(), Localization()],
            cpus=2,
            annotator_options=options,
        )
    return report, fake


def _runs(report: BgcAnnotateReport, annotator: str) -> dict[str, Any]:
    return {run.tool: run for run in report.tool_runs if run.annotator == annotator}


@pytest.fixture(scope="module")
def trees(tmp_path_factory):
    """The same proteins annotated twice in ONE tree, by default and without DeepTMHMM2, so that the cache can be compared."""
    sample = _tree(tmp_path_factory.mktemp("deeptmhmm2"))
    default, fake_default = _run(sample)
    raw_default = sorted(p.name for p in (sample / "bgc_annotate" / "raw" / "interproscan_ingest").iterdir() if p.is_dir())
    default_record = interproscan.load_interproscan_run(sample / "bgc_annotate" / "interproscan")
    off, fake_off = _run(sample, OFF)
    return sample, default, fake_default, raw_default, default_record, off, fake_off


class TestTheAnnotators:
    def test_the_run_asks_for_every_installed_member_but_deeptmhmm2(self, trees):
        _sample, _default, fake_default, _raw, _record, _off, fake_off = trees
        (asked_default,) = fake_default.applications
        (asked_off,) = fake_off.applications  # the default run's chunk is not served: the application list is in the cache key
        assert DEEPTMHMM2 in asked_default and DEEPTMHMM2 not in asked_off
        assert asked_off == [app for app in asked_default if app != DEEPTMHMM2]

    def test_the_cache_key_differs_from_the_default_run(self, trees):
        sample, _default, _fake_default, raw_default, _record, off, _fake_off = trees
        raw_now = sorted(p.name for p in (sample / "bgc_annotate" / "raw" / "interproscan_ingest").iterdir() if p.is_dir())
        # the run without DeepTMHMM2 made a chunk of its own: the default run's chunk was not served to it
        assert len(raw_default) == 1 and len(raw_now) == 1 and raw_now != raw_default
        assert off.metadata["cache"]["interproscan_ingest"] != {}

    def test_the_description_holds_the_member_list_the_key_is_made_from(self):
        from funsuite_bgc_np.bgc_annotate.annotator import AnnotatorContext
        from funsuite_bgc_np.reporting import TimeLimit

        def describe(options: dict[str, Any]):
            with _fake().active():
                context = AnnotatorContext(
                    sample_id="s", sample_dir=Path("."), consolidated_report=Path("c.json"), cpus=2,
                    limit=TimeLimit.start("bgc_annotate", 5), log=lambda line: None, options=options,
                )
                return InterProScanIngest().describe(context)

        default, off = describe({}), describe(OFF["interproscan_ingest"])
        assert DEEPTMHMM2 in default.parameters["applications"] and DEEPTMHMM2 not in off.parameters["applications"]
        assert default.parameters != off.parameters
        assert "interpro/deeptmhmm2:0.1.0-ffccb76" in default.parameters["images"]
        assert "interpro/deeptmhmm2:0.1.0-ffccb76" not in off.parameters["images"]
        assert describe({"deeptmhmm2": True}).parameters == default.parameters  # asking for the default is the default

    def test_the_run_record_and_the_summary_say_why(self, trees):
        sample, default, _fake_default, _raw, default_record, off, _fake_off = trees
        record = interproscan.load_interproscan_run(sample / "bgc_annotate" / "interproscan")
        assert record["members"]["not_run"][DEEPTMHMM2] == DEEPTMHMM2_LEFT_OUT_REASON
        assert DEEPTMHMM2 not in record["members"]["run"] and record["parameters"]["left_out"] == {DEEPTMHMM2: DEEPTMHMM2_LEFT_OUT_REASON}
        assert DEEPTMHMM2 not in record["members"]["deep_learning"]
        # the engine's memory is not asked for: the pre-flight required nothing of it for this run
        assert record["scheduling"]["engine_memory_required_mb"] is None
        # DeepTMHMM2's full-length check is not made, and not demanded
        assert record["results"]["deeptmhmm2"]["status"] == "not_run" and record["results"]["deeptmhmm2"]["ran"] is False
        summary = off.metadata["annotator_summaries"]["interproscan_ingest"]
        assert summary["members"][DEEPTMHMM2] == {**summary["members"][DEEPTMHMM2], "status": "not_run", "why": DEEPTMHMM2_LEFT_OUT_REASON}
        assert DEEPTMHMM2 not in summary["run"]["members_run"]
        # the run that did not leave it out records none of this (the key of this card is not in it)
        assert "left_out" not in default_record["parameters"] and default_record["members"]["not_run"].get(DEEPTMHMM2) is None
        assert default_record["scheduling"]["engine_memory_required_mb"] == 7680

    def test_localizations_deeptmhmm2_tool_run_is_not_requested_with_the_reason(self, trees):
        sample, default, _fake_default, _raw, _record, off, _fake_off = trees
        runs = _runs(off, "localization")
        run = runs["DeepTMHMM2"]
        assert run.status == "not_requested" and run.reason == f"DeepTMHMM2 was not part of the InterProScan run: {DEEPTMHMM2_LEFT_OUT_REASON}"
        assert "failed" not in (run.reason or "") and "not installed" not in (run.reason or "")
        assert _runs(default, "localization")["DeepTMHMM2"].status == "done"
        # no row of DeepTMHMM2 is made up, and nothing else of the annotator is lost
        assert _rows(sample, tool="DeepTMHMM2") == []
        assert runs["SignalP"].status == "done" and runs["funsuite"].status == "done"
        assert off.status == "annotated" and BgcAnnotateReport.model_validate(off.model_dump())
        # the source says so in the annotator's own summary too
        assert off.metadata["annotator_summaries"]["localization"]["sources"]["DeepTMHMM2"]["status"] == "not_run"

    def test_the_step_is_not_degraded_by_it(self, trees):
        _sample, default, _fake_default, _raw, _record, off, _fake_off = trees
        assert default.step_status.level == "complete"
        assert off.step_status.level == "complete"
        assert not [w for w in off.bgc_annotate_warnings if "DeepTMHMM2" in w.message]  # no note, no warning: it was asked for
        assert [run for run in off.tool_runs if run.status == "failed"] == []


# --------------------------------------------------------------------------- the command line


def _cli(monkeypatch, tmp_path, *argv: str) -> dict[str, Any]:
    """``funsuite bgc-annotate`` with the runner and the pre-flight stubbed: what the runner and the pre-flight were given."""
    sample = _tree(tmp_path)
    seen: dict[str, Any] = {"ready": []}

    def fake_run(scope, out, annotators, **kwargs):
        seen["annotators"], seen["kwargs"] = [a.name for a in annotators], kwargs
        return SimpleNamespace(status="annotated", tool_runs=[], metadata={}, step_status=None)

    monkeypatch.setattr(cli, "run_bgc_annotate", fake_run)
    monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, **kwargs: seen["ready"].append((tool, kwargs)))
    cli.main(["bgc-annotate", str(sample), "--log-dir", str(tmp_path / "logs"), *argv])
    return seen


class TestTheCommandLine:
    def test_the_flag_is_off_by_default_and_reaches_the_annotator_as_an_option(self, monkeypatch, tmp_path):
        parser = cli.build_parser()
        assert parser.parse_args(["bgc-annotate", "x"]).no_deeptmhmm2 is False
        assert parser.parse_args(["bgc-annotate", "x", "--no-deeptmhmm2"]).no_deeptmhmm2 is True
        default = _cli(monkeypatch, tmp_path / "a")
        assert default["kwargs"]["annotator_options"] == {}
        assert all("deeptmhmm2" not in kwargs for _tool, kwargs in default["ready"])  # the pre-flight as it was
        asked = _cli(monkeypatch, tmp_path / "b", "--no-deeptmhmm2")
        assert asked["kwargs"]["annotator_options"] == {"interproscan_ingest": {"deeptmhmm2": False}}
        assert "interproscan_ingest" in asked["annotators"] and "localization" in asked["annotators"]

    def test_the_pre_flight_verifies_interproscan_without_it_and_no_other_tool_differently(self, monkeypatch, tmp_path):
        asked = _cli(monkeypatch, tmp_path, "--no-deeptmhmm2")
        by_tool = {tool: kwargs for tool, kwargs in asked["ready"]}
        assert by_tool["interproscan"] == {"reporter": by_tool["interproscan"]["reporter"], "auto_download": False, "deeptmhmm2": False}
        assert all("deeptmhmm2" not in kwargs for tool, kwargs in asked["ready"] if tool != "interproscan")
        assert "smips" in by_tool

    def test_asking_for_it_without_the_annotator_is_a_usage_error(self, monkeypatch, tmp_path, capsys):
        with pytest.raises(SystemExit) as error:
            _cli(monkeypatch, tmp_path, "--annotators", "context_ingest", "--no-deeptmhmm2")
        assert error.value.code == 2
        assert "--no-deeptmhmm2: the interproscan_ingest annotator is not in this run" in capsys.readouterr().err

    def test_the_help_states_what_is_lost_and_what_is_not_demanded(self):
        parser = cli.build_parser()
        subparsers = next(a for a in parser._actions if a.__class__.__name__ == "_SubParsersAction")
        text = " ".join(subparsers.choices["bgc-annotate"].format_help().split())
        for words in ("--no-deeptmhmm2", "critical path", "not assessed", "Phobius", "8 GB", "cache key"):
            assert words in text, words


# --------------------------------------------------------------------------- Snakemake


class TestSnakemake:
    def test_the_key_is_read_as_a_default_on_switch_and_refused_without_the_annotator(self):
        from test_annotation_runner import _parse_common, _WorkflowError

        assert _parse_common({})["_deeptmhmm2_switched_off"]() is False
        assert _parse_common({"bgc_annotate": {"deeptmhmm2": {"enabled": True}}})["_deeptmhmm2_switched_off"]() is False
        for off in (False, "false", "No", "off", "0"):
            namespace = _parse_common({"bgc_annotate": {"deeptmhmm2": {"enabled": off}}})
            assert namespace["_deeptmhmm2_switched_off"]() is True, off
            namespace["_check_bgc_annotate"]()  # interproscan_ingest is a default annotator
        with pytest.raises(_WorkflowError, match="deeptmhmm2.enabled' is false but 'tools.bgc_annotate' does not list interproscan_ingest"):
            _parse_common({"tools": {"bgc_annotate": ["context_ingest"]}, "bgc_annotate": {"deeptmhmm2": {"enabled": False}}})["_check_bgc_annotate"]()

    def test_the_section_is_a_known_key_of_the_config(self):
        namespace = __import__("test_annotation_runner")._parse_common({})
        assert "deeptmhmm2" in namespace["BGC_ANNOTATE_CONFIG_KEYS"]
        assert namespace["BGC_ANNOTATE_DEEPTMHMM2_KEYS"] == ("enabled",)
        assert namespace["CONFIG_SECTION_KEYS"]["bgc_annotate.deeptmhmm2"] == ("enabled",)

    def test_the_strategy_the_script_and_the_rule_pass_the_flag_only_when_off(self, tmp_path, monkeypatch):
        sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
        try:
            from strategies.annotation_strategies import EnsembleAnnotationStrategy
        finally:
            sys.path.pop(0)
        seen: list[list[str]] = []
        monkeypatch.setattr("strategies.annotation_strategies.run_step_command", lambda cmd, **kwargs: seen.append(list(cmd)))
        out = tmp_path / "s" / "bgc_annotate.json"
        for config in ({"timeout_min": 5}, {"timeout_min": 5, "deeptmhmm2": True}, {"timeout_min": 5, "deeptmhmm2": False}):
            EnsembleAnnotationStrategy().annotate(tmp_path / "c.json", out, ["interproscan_ingest"], config=config)
        assert "--no-deeptmhmm2" not in seen[0] and "--no-deeptmhmm2" not in seen[1]
        assert seen[2][-1] == "--no-deeptmhmm2" and seen[2][:-1] == seen[0]
        rule = (REPO_ROOT / "workflow" / "rules" / "bgc_annotate.smk").read_text(encoding="utf-8")
        assert "deeptmhmm2=lambda wildcards: not _deeptmhmm2_switched_off()," in rule
        script = (REPO_ROOT / "workflow" / "scripts" / "run_bgc_annotate.py").read_text(encoding="utf-8")
        assert 'deeptmhmm2=bool(_param(params, "deeptmhmm2", True))' in script and '"--no-deeptmhmm2"' in script

    def test_the_onstart_gate_verifies_interproscan_for_the_run_the_rule_makes(self):
        from test_workflow_patterns import TestOnstartChemicalStructureGate

        gate = TestOnstartChemicalStructureGate()
        base = {"tools": {"bgc_mining": [], "chemical_classification": [], "bioactivity_properties": [], "chemical_structure": []}}
        preflight, _ = gate._gate(base)
        assert preflight.call_args.kwargs["deeptmhmm2"] is True
        preflight, _ = gate._gate({**base, "bgc_annotate": {"deeptmhmm2": {"enabled": False}}})
        assert preflight.call_args.kwargs["deeptmhmm2"] is False
        assert "interproscan" in preflight.call_args.kwargs["tools"]["bgc_annotate"]

    def test_the_shipped_config_names_the_switch_on(self):
        import yaml

        config = yaml.safe_load((REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
        assert config["bgc_annotate"]["deeptmhmm2"] == {"enabled": True}


# --------------------------------------------------------------------------- the web job


def _job_kwargs() -> dict[str, Any]:
    return dict(
        mining_tools=["antismash"], cpus=2, skip_corefinder=True, skip_bigscape=True, skip_mibig_blast=True,
        starfish_sketch_merge_bp=100, icsbgc_skip_cassis=False, deeppk=False, chamois=False,
    )


class TestTheWebJob:
    def test_the_job_records_the_member_list_and_says_why_one_is_left_out(self):
        from funsuite_bgc_np.server import pipeline_runner

        default = pipeline_runner.job_parameters(**_job_kwargs())["bgc_annotate"][interproscan.INTERPROSCAN_TOOL]
        off = pipeline_runner.job_parameters(**_job_kwargs(), deeptmhmm2=False)["bgc_annotate"][interproscan.INTERPROSCAN_TOOL]
        assert DEEPTMHMM2 in default["applications"] and "deeptmhmm2" not in default  # the record of a default job is what it was
        assert DEEPTMHMM2 not in off["applications"] and off["deeptmhmm2"] == {"requested": False, "reason": DEEPTMHMM2_LEFT_OUT_REASON}
        assert [a for a in default["applications"] if a != DEEPTMHMM2] == off["applications"]

    def test_the_command_passes_the_flag_only_when_it_is_off(self, tmp_path):
        from funsuite_bgc_np.server import pipeline_runner

        def command(*extra: Any) -> list[str]:
            return pipeline_runner.bgc_annotate_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path / "logs", 3, ["interproscan_ingest"], *extra)

        plain = command()
        assert command(False, True) == plain and "--no-deeptmhmm2" not in plain
        asked = command(False, False)
        assert asked[-1] == "--no-deeptmhmm2" and asked[:-1] == plain

    def test_the_job_pre_flight_verifies_interproscan_for_the_run_it_makes(self, monkeypatch):
        from funsuite_bgc_np.server import pipeline_runner

        calls: list[tuple[str, dict[str, Any]]] = []
        monkeypatch.setattr(pipeline_runner, "ensure_tool_ready", lambda tool, **kwargs: calls.append((tool, kwargs)))
        manager = SimpleNamespace(append_log=lambda job_id, line: None)
        tools = ["interproscan", "smips"]
        pipeline_runner._preflight(manager, "j", None, "bgc_annotate", tools)
        pipeline_runner._preflight(manager, "j", None, "bgc_annotate", tools, deeptmhmm2=False)
        assert [(tool, kwargs.get("deeptmhmm2", True)) for tool, kwargs in calls] == [
            ("interproscan", True), ("smips", True), ("interproscan", False), ("smips", True),
        ]

    def test_the_launcher_asks_the_server_for_both_runs(self):
        text = (REPO_ROOT / "src" / "funsuite_bgc_np" / "server" / "pipeline_runner.py").read_text(encoding="utf-8")
        assert "check_tool_health(INTERPROSCAN_TOOL, deeptmhmm2=False)" in text and '"bgc_annotate_without_deeptmhmm2"' in text


def test_the_json_key_is_read_in_the_pipeline_start_handler_with_its_default():
    """The literal key a batch script sends (``{"deeptmhmm2": false}``): read like hitec's and contp's, ON when absent, 400 when not a boolean."""
    app = (REPO_ROOT / "src" / "funsuite_bgc_np" / "server" / "app.py").read_text(encoding="utf-8")
    assert 'deeptmhmm2 = data.get("deeptmhmm2", True)' in app
    assert "if not isinstance(deeptmhmm2, bool):" in app and "deeptmhmm2 must be true or false" in app
