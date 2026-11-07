"""BGC Annotate: the ``not_requested`` reason of a default annotator names the switch that left it out (T527) and the BGC Mining input it lacks (T436 item 2).

The three execution paths (the CLI, Snakemake, a web job) reach the runner as one annotator list, so the runner cannot tell which switch was used: the producer's
reason names every switch the annotator has (``Annotator.switch``), and the web prints the recorded sentence unchanged. Tests are synthetic: a tiny tree, an empty
annotator list (every built annotator is then ``not_requested``), no tool runs.
"""

from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate.runner import (
    NOT_REQUESTED_REASON,
    OPT_IN_NOT_REQUESTED_REASON,
    SWITCH_NOT_REQUESTED_REASON,
    not_requested_reason,
)
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.server.pipeline_runner import job_parameters
from test_annotation_runner import _parse_common, _write_tree

REPO = Path(__file__).resolve().parents[1]
#: The reasons the web test reads (``annotateStates.switchReasons.json``): a real producer sentence, kept equal to what the code writes.
WEB_RECORD = REPO / "web" / "src" / "tests" / "annotateStates.switchReasons.json"
WITH_SWITCH = ("ec_predictor_hitec", "contp")


def _switched() -> dict[str, object]:
    return {name: ANNOTATORS[name].switch for name in ANNOTATORS if ANNOTATORS[name].switch is not None}


class TestTheReason:
    def test_exactly_two_default_annotators_have_a_switch(self):
        assert sorted(_switched()) == sorted(WITH_SWITCH)
        assert all(vocabulary().annotators[name].get("default") for name in WITH_SWITCH)

    def test_a_default_annotator_with_a_switch_names_all_three_paths_after_the_generic_reason(self):
        hitec = not_requested_reason("ec_predictor_hitec")
        assert hitec.startswith(NOT_REQUESTED_REASON + ", or switched off with ")
        for word in ("--no-hitec", "bgc_annotate.hitec.enabled: false", "hitec: false", "Predict EC numbers with HIT-EC"):
            assert word in hitec
        contp = not_requested_reason("contp")
        assert contp.startswith(NOT_REQUESTED_REASON)
        for word in ("--no-contp", "bgc_annotate.contp.enabled: false", "contp: false", "Vote for transporters with ConTP"):
            assert word in contp
        assert hitec != contp and "contp" not in hitec and "hitec" not in contp

    def test_every_other_reason_is_byte_for_byte_what_it_was(self):
        for name in ANNOTATORS:
            if name in WITH_SWITCH:
                continue
            if vocabulary().annotators[name].get("default"):
                assert not_requested_reason(name) == NOT_REQUESTED_REASON, name
            else:
                assert not_requested_reason(name) == OPT_IN_NOT_REQUESTED_REASON.format(name=name)
        assert NOT_REQUESTED_REASON == "not in this run's annotator list (tools.bgc_annotate in the config, --annotators on the CLI)"
        assert not_requested_reason("cupp").startswith("opt-in, not asked for: funsuite bgc-annotate --cupp")

    def test_the_wording_is_one_template(self):
        assert SWITCH_NOT_REQUESTED_REASON.format(generic="G", switches="S") == "G, or switched off with S"

    def test_a_host_gated_annotator_keeps_its_own_gate_reason(self):
        # the host gate is the annotator's own tool run (T677): the runner's reason is not written for a run that lists the annotator
        for name in ("effector_predict", "funvfpred", "phibase", "virulence_families"):
            assert ANNOTATORS[name].switch is None and not_requested_reason(name) == NOT_REQUESTED_REASON

    def test_the_web_record_is_what_the_code_writes(self):
        record = json.loads(WEB_RECORD.read_text(encoding="utf-8"))
        assert record == {
            **{name: not_requested_reason(name) for name in WITH_SWITCH},
            "antismash_harvest_without_antismash": not_requested_reason("antismash_harvest", ["fbgm", "funbgcex"]),
        }


class TestTheSwitchesAreTheRealOnes:
    """Each word of a switch is an option, a config key, a job argument and a launcher label that exists."""

    def test_the_cli_flags_parse(self):
        parser = build_parser()
        assert parser.parse_args(["bgc-annotate", "x", "--no-hitec"]).no_hitec is True
        assert parser.parse_args(["bgc-annotate", "x", "--no-contp"]).no_contp is True
        for name in WITH_SWITCH:
            assert ANNOTATORS[name].switch.cli == f"funsuite bgc-annotate --no-{'hitec' if name == 'ec_predictor_hitec' else name}"

    def test_the_config_keys_are_sections_of_the_workflow(self):
        sections = _parse_common({})["CONFIG_SECTION_KEYS"]
        for name, section in (("ec_predictor_hitec", "bgc_annotate.hitec"), ("contp", "bgc_annotate.contp")):
            assert "enabled" in sections[section]
            assert ANNOTATORS[name].switch.config == f"{section}.enabled: false"

    def test_the_job_arguments_exist(self):
        arguments = inspect.signature(job_parameters).parameters
        assert "hitec" in arguments and "contp" in arguments
        assert "a web job's hitec: false" in ANNOTATORS["ec_predictor_hitec"].switch.web
        assert "a web job's contp: false" in ANNOTATORS["contp"].switch.web

    def test_the_launcher_boxes_carry_the_labels_named(self):
        home = (REPO / "web" / "src" / "pages" / "HomePage.tsx").read_text(encoding="utf-8")
        for name, label in (("ec_predictor_hitec", "Predict EC numbers with HIT-EC"), ("contp", "Vote for transporters with ConTP")):
            assert f'"{label}"' in ANNOTATORS[name].switch.web
            assert f"<span>{label}" in home


def _tree(tmp_path: Path, mining_tools: list[str] | None) -> Path:
    """A tiny BGC Mining report; ``mining_tools`` is the web job's record (``metadata.parameters.bgc_mining.mining_tools``), ``None``: the report holds no job parameters."""
    sample = _write_tree(tmp_path)
    path = sample / step_reports.BGC_MINING_REPORT
    report = json.loads(path.read_text(encoding="utf-8"))
    if mining_tools is not None:
        report["metadata"] = {"parameters": {"source": "funsuite-web", "bgc_mining": {"mining_tools": mining_tools}}}
    path.write_text(json.dumps(report), encoding="utf-8")
    return sample


def _reasons(sample: Path) -> dict[str, str]:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [], cpus=1)
    report = BgcAnnotateReport.model_validate_json((sample / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))
    return {run.annotator: run.reason for run in report.tool_runs if run.status == "not_requested"}


class TestTheMiningInput:
    def test_a_job_without_antismash_says_antismash_harvest_lacks_its_input(self, tmp_path):
        reasons = _reasons(_tree(tmp_path, ["fbgm", "funbgcex"]))
        reason = reasons["antismash_harvest"]
        assert reason.startswith(NOT_REQUESTED_REASON + "; it reads the output of BGC Mining's antismash")
        assert "fbgm, funbgcex" in reason and "only when antismash ran" in reason
        assert reasons["context_ingest"] == NOT_REQUESTED_REASON  # reads no BGC Mining tool: the generic reason

    def test_a_job_with_antismash_keeps_the_generic_reason(self, tmp_path):
        assert _reasons(_tree(tmp_path, ["ANTISMASH", "fbgm"]))["antismash_harvest"] == NOT_REQUESTED_REASON

    def test_a_report_that_records_no_tools_keeps_the_generic_reason(self, tmp_path):
        reasons = _reasons(_tree(tmp_path, None))
        assert reasons["antismash_harvest"] == NOT_REQUESTED_REASON
        assert load_scope(tmp_path / "NC_TEST.1" / step_reports.BGC_MINING_REPORT).bgc_mining_tools is None

    @pytest.mark.parametrize("source", ["funsuite-cli", "funsuite-snakemake"])
    def test_a_cli_or_snakemake_record_of_the_tools_keeps_the_generic_reason(self, tmp_path, source):
        """T448: those commands record `mining_tools` too, but the sentence built from it names a web job, so only a `funsuite-web` record is read."""
        sample = _tree(tmp_path, ["fbgm", "funbgcex"])
        path = sample / step_reports.BGC_MINING_REPORT
        report = json.loads(path.read_text(encoding="utf-8"))
        report["metadata"]["parameters"]["source"] = source
        path.write_text(json.dumps(report), encoding="utf-8")
        assert load_scope(path).bgc_mining_tools is None
        assert _reasons(sample)["antismash_harvest"] == NOT_REQUESTED_REASON

    def test_a_job_that_ran_no_tool_says_none(self, tmp_path):
        assert "(none)" in _reasons(_tree(tmp_path, []))["antismash_harvest"]

    @pytest.mark.parametrize("bad", [None, "antismash", [1, 2], {"antismash": True}])
    def test_a_record_that_is_no_list_of_names_is_not_read(self, tmp_path, bad):
        sample = _tree(tmp_path, None)
        path = sample / step_reports.BGC_MINING_REPORT
        report = json.loads(path.read_text(encoding="utf-8"))
        report["metadata"] = {"parameters": {"bgc_mining": {"mining_tools": bad}}}
        path.write_text(json.dumps(report), encoding="utf-8")
        assert load_scope(path).bgc_mining_tools is None
        assert _reasons(sample)["antismash_harvest"] == NOT_REQUESTED_REASON
