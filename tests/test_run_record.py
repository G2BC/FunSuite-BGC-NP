"""What a run was asked for, recorded by a CLI or Snakemake run as a web job's ``metadata.parameters`` is, and the ``run`` block of the manifest (T448).

The trees are the smallest that exercise the writers: the starfish fixture of the tests (a few kilobases of real output) with a two-row f-BGM table, a
stand-in object for the report of the pure helpers, and a layout-2 sample folder made by hand for the manifest. Nothing starts a tool.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from funsuite_bgc_np import run_record
from funsuite_bgc_np.cli import main
from funsuite_bgc_np.consolidation import consolidate_sample
from funsuite_bgc_np.consolidation.etl import BIGSCAPE_STEP_0_REASON, ConsolidationEngine
from funsuite_bgc_np.consolidation.models import ConsolidatedSampleReport
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.results_layout import FOLDERS, MANIFEST_NAME, refresh_manifest, verify_manifest
from funsuite_bgc_np.server import pipeline_runner
from funsuite_bgc_np.server.gene_prediction_job import GenePredictionRequest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "workflow" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
from adapters import base as adapters_base  # noqa: E402

STARFISH_FIXTURES = Path(__file__).parent / "fixtures" / "starfish"
SAMPLE = "GCF_000002655.1"
GLIOTOXIN = ("NC_007199.1", 2309538, 2410042)
NO_CODE = {"funsuite_commit": None, "funsuite_dirty": None, "funsuite_dirty_files": None}  # a step that did not record the code that wrote its report (T651)
JOB = dict(
    mining_tools=["fbgm", "starfish"], cpus=2, skip_corefinder=True, skip_bigscape=False, skip_mibig_blast=False,
    starfish_sketch_merge_bp=100, icsbgc_skip_cassis=False, deeppk=False, chamois=False,
)


def sample_dir(tmp_path: Path) -> Path:
    """The starfish fixture and one f-BGM call on its contig: two tools, the smallest mining tree that consolidates."""
    root = tmp_path / SAMPLE
    shutil.copytree(STARFISH_FIXTURES, root / "starfish", ignore=shutil.ignore_patterns("no_gene_models"))
    run_dir = root / "fbgm" / "prediction_result" / "1790000000"
    run_dir.mkdir(parents=True)
    header = "BGC_id,contig,start,end,#pep,pep_id,putative_core_enzyme,pfam_description,confidence_score (mean),confidence_score (max)\n"
    row = f"BGC_1,{GLIOTOXIN[0]},{GLIOTOXIN[1]},{GLIOTOXIN[2]},1,['g1'],\"{{'g1': [np.str_('NRPS')]}}\",{{}},0.9,0.9\n"
    (run_dir / "putative_BGC.csv").write_text(header + row, encoding="utf-8")
    return root


def consolidated(root: Path) -> dict:
    return json.loads((root / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))


class TestWhoWritesTheRecord:
    def test_a_command_is_the_cli_unless_snakemake_started_it(self, monkeypatch) -> None:
        assert run_record.run_source() == run_record.CLI_SOURCE == "funsuite-cli"
        monkeypatch.setenv(run_record.RUN_ENTRY_VARIABLE, "snakemake")
        assert run_record.run_source() == run_record.SNAKEMAKE_SOURCE == "funsuite-snakemake"
        monkeypatch.setenv(run_record.RUN_ENTRY_VARIABLE, "something else")
        assert run_record.run_source() == run_record.CLI_SOURCE  # only the name Snakemake's adapters set is read

    def test_the_workflow_spells_the_same_variable_and_the_web_job_the_same_source(self) -> None:
        assert adapters_base.RUN_ENTRY_VARIABLE == run_record.RUN_ENTRY_VARIABLE
        assert adapters_base.RUN_ENTRY_SNAKEMAKE == run_record.SNAKEMAKE_ENTRY
        assert pipeline_runner.JOB_PARAMETERS_SOURCE == run_record.WEB_SOURCE == "funsuite-web"
        assert set(run_record.SOURCES) == {"funsuite-web", "funsuite-cli", "funsuite-snakemake"}

    def test_a_command_started_by_a_rule_is_told_so_and_one_started_by_hand_is_not(self, tmp_path, monkeypatch) -> None:
        """The adapters never import the package: the command they start finds the variable in its environment, whatever environment it was given."""
        probe = [sys.executable, "-c", "import os; print(os.environ.get('FUNSUITE_RUN_ENTRY', 'unset'))"]
        monkeypatch.delenv(run_record.RUN_ENTRY_VARIABLE, raising=False)
        for env in (None, {"PATH": "/usr/bin"}):
            log = tmp_path / f"probe-{env is None}.log"
            assert adapters_base.run_logged_command(probe, name="probe", log_file=log, env=env) == 0
            assert log.read_text(encoding="utf-8").splitlines()[-1] == "snakemake"
        assert run_record.run_source() == run_record.CLI_SOURCE  # this process was not marked: only the commands it starts are


class TestTheCommandRecordHasTheShapeOfAWebJobs:
    def stub(self) -> SimpleNamespace:
        return SimpleNamespace(bgcs=[], metadata={})

    def record(self, **kwargs):
        options = dict(
            asked_tools=["fbgm", "starfish"], mibig_run=True, mibig_evalue=TOOL_DEFAULTS["mibig_blast"]["evalue"], bigscape_run=True,
            bigscape_cutoff=TOOL_DEFAULTS["bigscape"]["cutoff"], bigscape_classify=TOOL_DEFAULTS["bigscape"]["classify"], corefinder_run=False,
            step_0=False, cpus=2,
        )
        options.update(kwargs)
        return ConsolidationEngine()._command_parameters(self.stub(), **options)

    def test_every_section_it_shares_with_a_web_job_has_the_web_jobs_keys_and_values(self) -> None:
        web = pipeline_runner.job_parameters(**{**JOB, "skip_corefinder": False})
        mine = self.record(corefinder_run=True)
        assert mine["source"] == "funsuite-cli" and mine["cpus"] == 2 and mine["bgc_mining"]["mining_tools"] == web["bgc_mining"]["mining_tools"]
        for stage in ("consolidation", "mibig_blast", "bigscape", "corefinder"):
            assert mine["bgc_mining"][stage] == web["bgc_mining"][stage], stage
        assert set(mine) <= set(web) | {"tool_methods"}  # nothing the web record lacks (`tool_methods` is added to it by record_job_parameters)

    def test_a_stage_that_was_not_run_says_so_and_carries_no_number(self) -> None:
        stages = self.record(mibig_run=False, bigscape_run=False)["bgc_mining"]
        assert stages["mibig_blast"] == {"run": False} and stages["bigscape"] == {"run": False} and stages["corefinder"] == {"run": False}

    def test_a_step_0_input_never_runs_bigscape_and_corefinder_is_the_user_s_choice_as_for_a_genome(self) -> None:
        web = pipeline_runner.job_parameters(**JOB, gene_prediction=GenePredictionRequest(strategy="geneml"))["bgc_mining"]
        mine = self.record(bigscape_run=False, step_0=True)["bgc_mining"]
        assert mine["bigscape"] == web["bigscape"] == {"run": False, "skipped_with_step_0": True, "reason": BIGSCAPE_STEP_0_REASON}
        # CoreFinder is neither forced on nor refused with Gene Prediction (T823): the record says what was asked, as it does for a genome
        assert mine["corefinder"] == {"run": False} and web["corefinder"] == {"run": not JOB["skip_corefinder"]}
        assert "always_with_step_0" not in mine["corefinder"] and "always_with_step_0" not in web["corefinder"]

    def test_a_command_that_was_not_told_the_tools_records_no_list_so_a_reader_cannot_mistake_the_silence_for_no_tools(self) -> None:
        record = self.record(asked_tools=None)
        assert "mining_tools" not in record["bgc_mining"] and record["bgc_mining"]["mibig_blast"]["run"] is True
        assert self.record(asked_tools=[])["bgc_mining"]["mining_tools"] == []  # told that none was asked: said

    def test_the_cpus_are_the_one_count_the_threads_agree_on(self) -> None:
        assert run_record.agreed_cpus(4, 4, None) == 4
        assert run_record.agreed_cpus(None, None, None) is None and run_record.agreed_cpus(2, 4, None) is None

    def test_tool_labels_are_read_from_models_and_from_the_json_alike(self) -> None:
        evidence = {"tool_name": "f-BGM", "method": "upstream:f-bgm@1d5430b"}
        bgc = {"tool_predictions": [evidence, {"tool_name": "antiSMASH_8"}], "metadata": {"corefinder_evidence": {"tool_name": "CoreFinder", "method": "upstream:corefinder@x"}}}
        as_model = SimpleNamespace(tool_predictions=[SimpleNamespace(**evidence), SimpleNamespace(tool_name="antiSMASH_8", method=None)], metadata=bgc["metadata"])
        metadata = {"bigscape": {"method": "upstream:big-scape@2.0.3"}}
        expected = {"BiG-SCAPE": ["upstream:big-scape@2.0.3"], "CoreFinder": ["upstream:corefinder@x"], "f-BGM": ["upstream:f-bgm@1d5430b"]}
        assert run_record.recorded_tool_methods([bgc], metadata) == run_record.recorded_tool_methods([as_model], metadata) == expected
        assert pipeline_runner._recorded_tool_methods({"bgcs": [bgc], "metadata": metadata}) == expected  # the web job writes the same labels it always wrote


class TestWhatTheCommandsWrite:
    def test_funsuite_consolidate_records_the_tools_snakemake_passes_and_the_cli_flags_it_was_given(self, tmp_path) -> None:
        root = sample_dir(tmp_path)
        code = main(["consolidate", str(root), "--skip-mibig-blast", "--skip-bigscape", "--asked-tools", "fbgm,starfish", "--cpus", "2", "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        parameters = consolidated(root)["metadata"]["parameters"]
        assert parameters["source"] == "funsuite-cli" and parameters["cpus"] == 2
        mining = parameters["bgc_mining"]
        assert mining["mining_tools"] == ["fbgm", "starfish"] and mining["mibig_blast"] == {"run": False} and mining["bigscape"] == {"run": False}
        assert set(parameters["tool_methods"]) == {"f-BGM"} and parameters["tool_methods"]["f-BGM"][0].startswith("upstream:f-bgm")

    @pytest.mark.parametrize(
        ("name", "entry", "extra"),
        [("cli", None, ["--asked-tools", "fbgm,starfish"]), ("snakemake", "snakemake", ["--asked-tools", "fbgm,starfish"]), ("untold", None, [])],
    )
    def test_the_records_the_web_tests_read_are_what_the_commands_write(self, tmp_path, monkeypatch, name, entry, extra) -> None:
        """`web/src/tests/miningStates.cli.records.json` is read by `miningStates.test.mjs`: it must be the record the real command writes."""
        if entry:
            monkeypatch.setenv(run_record.RUN_ENTRY_VARIABLE, entry)
        root = sample_dir(tmp_path)
        main(["consolidate", str(root), "--skip-mibig-blast", "--skip-bigscape", "--cpus", "2", *extra, "--log-dir", str(tmp_path / "logs")])
        kept = json.loads((REPO_ROOT / "web" / "src" / "tests" / "miningStates.cli.records.json").read_text(encoding="utf-8"))
        assert consolidated(root)["metadata"]["parameters"] == kept[name]

    def test_a_rule_started_command_records_snakemake_as_the_source(self, tmp_path, monkeypatch) -> None:
        monkeypatch.setenv(run_record.RUN_ENTRY_VARIABLE, run_record.SNAKEMAKE_ENTRY)
        root = sample_dir(tmp_path)
        assert main(["consolidate", str(root), "--skip-mibig-blast", "--skip-bigscape", "--asked-tools", "fbgm", "--log-dir", str(tmp_path / "logs")]) in (0, None)
        assert consolidated(root)["metadata"]["parameters"]["source"] == "funsuite-snakemake"

    def test_funsuite_consolidate_without_the_list_of_tools_records_none_and_the_web_still_says_it_cannot_tell(self, tmp_path) -> None:
        root = sample_dir(tmp_path)
        assert main(["consolidate", str(root), "--skip-mibig-blast", "--skip-bigscape", "--log-dir", str(tmp_path / "logs")]) in (0, None)
        assert "mining_tools" not in consolidated(root)["metadata"]["parameters"]["bgc_mining"]

    def test_the_report_with_the_record_loads_and_one_written_before_it_loads_unchanged(self, tmp_path) -> None:
        root = sample_dir(tmp_path)
        report = consolidate_sample(sample_dir=root, run_mibig_blast=False, run_bigscape=False, asked_tools=["fbgm"])
        raw = consolidated(root)
        assert ConsolidatedSampleReport.model_validate(raw).metadata["parameters"] == report.metadata["parameters"]
        del raw["metadata"]["parameters"]
        assert "parameters" not in ConsolidatedSampleReport.model_validate(raw).metadata

    def test_a_web_job_replaces_the_command_record_with_its_own(self, tmp_path) -> None:
        root = sample_dir(tmp_path)
        consolidate_sample(sample_dir=root, run_mibig_blast=False, run_bigscape=False, asked_tools=["fbgm"])
        path = root / "consolidated" / "fungi_bgc_consolidated.json"
        data = consolidated(root)
        assert data["metadata"]["parameters"]["source"] == "funsuite-cli"
        pipeline_runner.record_job_parameters(path, data, pipeline_runner.job_parameters(**JOB))
        written = consolidated(root)["metadata"]["parameters"]
        assert written["source"] == "funsuite-web" and written["bgc_mining"]["mining_tools"] == ["fbgm", "starfish"] and "basis" in written


class TestTheManifestRunBlock:
    def dataset(self) -> dict:
        return {
            "bgcs": [{"tool_predictions": [{"tool_name": "f-BGM", "method": "upstream:f-bgm@1d5430b"}]}],
            "metadata": {
                "parameters": {"source": "funsuite-cli", "bgc_mining": {"mining_tools": ["fbgm"]}},
                "step_status": {"bgc_mining": {"level": "complete"}, "bgc_annotate": {"level": "degraded", "summary": "x"}},
                "bgc_annotate": {"tool_runs": [{"annotator": "dbcan", "tool": "run_dbcan", "tool_version": "5.2.9", "status": "done", "reason": None, "keys_searched": 3}]},
            },
        }

    def test_the_block_is_copied_from_what_the_reports_record(self) -> None:
        block = run_record.run_block(self.dataset())
        assert block["method"] == "funsuite-heuristic:run-record"
        assert block["parameters"]["source"] == "funsuite-cli" and block["tool_methods"] == {"f-BGM": ["upstream:f-bgm@1d5430b"]}
        assert block["annotators"] == [{"annotator": "dbcan", "tool": "run_dbcan", "tool_version": "5.2.9", "status": "done"}]
        # no step recorded the code that wrote its report (T651): the keys are null, and so are the three summaries of the commits
        assert block["steps"] == {"bgc_mining": {"level": "complete", **NO_CODE}, "bgc_annotate": {"level": "degraded", **NO_CODE}}
        assert (block["commits"], block["mixed_commits"], block["dirty_steps"]) == (None, None, None)

    def test_what_a_report_does_not_record_is_null_never_inferred(self) -> None:
        assert run_record.run_block(None) == {
            "method": "funsuite-heuristic:run-record", "parameters": None, "tool_methods": None, "annotators": None, "steps": None, "commits": None, "mixed_commits": None, "dirty_steps": None,
            "environments": None, "databases": None,  # T745
        }
        assert run_record.run_block({"metadata": {}, "bgcs": []})["tool_methods"] == {}  # recorded: no BGC carried a label
        bgc_mining_only = run_record.run_block({"bgcs": [], "step_status": {"level": "complete"}, "metadata": {}})
        assert bgc_mining_only["steps"] == {"bgc_mining": {"level": "complete", **NO_CODE}} and bgc_mining_only["annotators"] is None

    def layout2(self, tmp_path: Path) -> Path:
        root = tmp_path / SAMPLE
        (root / FOLDERS["bgc_mining"]).mkdir(parents=True)
        (root / FOLDERS["bgc_mining"] / "bgc_mining.json").write_text(json.dumps({"bgcs": [], "step_status": {"level": "complete"}, "metadata": {"parameters": {"source": "funsuite-cli"}}}), encoding="utf-8")
        (root / MANIFEST_NAME).write_text(json.dumps({"layout_version": 2}), encoding="utf-8")
        return root

    def test_the_end_of_a_run_writes_the_block_into_the_one_manifest_and_the_tree_still_verifies(self, tmp_path) -> None:
        root = self.layout2(tmp_path)
        assert refresh_manifest(root) == root / MANIFEST_NAME
        manifest = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
        assert manifest["run"]["parameters"] == {"source": "funsuite-cli"} and manifest["run"]["steps"] == {"bgc_mining": {"level": "complete", **NO_CODE}}
        assert manifest["run"]["annotators"] is None and [entry["path"] for entry in manifest["files"]] == [f"{FOLDERS['bgc_mining']}/bgc_mining.json"]
        assert verify_manifest(root) == {"missing": [], "changed": [], "added": []}

    def test_the_merged_report_the_export_holds_wins_over_the_one_on_disk(self, tmp_path) -> None:
        root = self.layout2(tmp_path)
        refresh_manifest(root, self.dataset())
        manifest = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
        assert manifest["run"]["parameters"]["bgc_mining"]["mining_tools"] == ["fbgm"] and manifest["run"]["annotators"][0]["tool"] == "run_dbcan"

    def test_a_manifest_written_before_it_has_no_run_and_verifies_as_before(self, tmp_path) -> None:
        root = self.layout2(tmp_path)
        refresh_manifest(root)
        manifest = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
        del manifest["run"]
        (root / MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")
        assert verify_manifest(root) == {"missing": [], "changed": [], "added": []}

    def test_a_layout_1_tree_gets_no_manifest(self, tmp_path) -> None:
        root = tmp_path / SAMPLE
        (root / "consolidated").mkdir(parents=True)
        assert refresh_manifest(root) is None and not (root / MANIFEST_NAME).exists()

    def test_funsuite_results_manifest_writes_the_block_too(self, tmp_path) -> None:
        root = self.layout2(tmp_path)
        (root / MANIFEST_NAME).unlink()
        assert main(["results", "manifest", str(root)]) in (0, None)
        assert json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))["run"]["parameters"] == {"source": "funsuite-cli"}


class TestTheOldReaders:
    def test_the_annotators_reason_names_a_web_job_only_for_a_web_job_s_record(self) -> None:
        from funsuite_bgc_np.bgc_annotate.runner import _recorded_mining_tools

        cli = {"parameters": {"source": "funsuite-cli", "bgc_mining": {"mining_tools": ["fbgm"]}}}
        web = {"parameters": {"source": "funsuite-web", "bgc_mining": {"mining_tools": ["fbgm"]}}}
        assert _recorded_mining_tools(cli) is None  # the reason says "a web job lists it only when ...": a CLI report keeps the generic reason
        assert _recorded_mining_tools(web) == ("fbgm",) and _recorded_mining_tools({}) is None


def test_the_dictionary_documents_the_command_record() -> None:
    text = (REPO_ROOT / "docs" / "data_dictionary.md").read_text(encoding="utf-8")
    section = text.split("### C. Sub-Entity: `JobParameters`", 1)[1].split("\n### D.", 1)[0]
    for word in ("funsuite-cli", "funsuite-snakemake", "FUNSUITE_RUN_ENTRY", "results_manifest.json"):
        assert word in section, word
