"""T252: the results tree and the report fields are named by function, and a tree written before the five-step
renumbering is not read (decisions 30 and 39, ``docs/pipeline_five_steps.md`` §3.6 and §4)."""

from __future__ import annotations

import io
import json
import re
import socket
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

from funsuite_bgc_np import chemical_structure as chemical_structure_module
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.bioactivity_properties import read_bioactivity_properties_input
from funsuite_bgc_np.chemical_classification import ChemicalClassifier
from funsuite_bgc_np.cli import main
from funsuite_bgc_np.pipeline_steps import (
    ANALYSIS_STEP_IDS,
    BGC_ANNOTATE,
    BGC_MINING,
    BIOACTIVITY_PROPERTIES,
    CHEMICAL_CLASSIFICATION,
    CHEMICAL_STRUCTURE,
    GENE_PREDICTION,
    STEP_IDS,
)
from funsuite_bgc_np.reporting import PipelineReporter
from funsuite_bgc_np.server import pipeline_runner
from funsuite_bgc_np.server.app import FunSuiteHTTPServer, FunSuiteServerHandler
from funsuite_bgc_np.server.job_manager import JobManager
from funsuite_bgc_np.step_reports import (
    BIOACTIVITY_PROPERTIES_REPORT,
    CHEMICAL_CLASSIFICATION_REPORT,
    CHEMICAL_STRUCTURE_REPORT,
    PRE_FIVE_STEP_REPORTS,
    PreFiveStepTreeError,
    pre_five_step_problem,
    sample_dir_of_report,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
OLD_STRUCTURE = Path("structures") / "step2_predictions.json"
OLD_CLASSIFICATION = Path("classification") / "step3_classification.json"
OLD_BIOACTIVITY = Path("bioactivity") / "step4_bioactivity.json"


def _write(path: Path, content: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return path


def _sample(root: Path, *relative: Path, name: str = "S1") -> Path:
    """A sample directory with a BGC Mining report and each of ``relative`` (an empty report of its kind)."""
    sample = root / name
    _write(sample / step_reports.BGC_MINING_REPORT, {"sample_id": name, "bgcs": []})
    for path in relative:
        key = "predictions" if path.name in ("chemical_structure.json", "step2_predictions.json") else (
            "classifications" if "classification" in path.name else "predictions"
        )
        _write(sample / path, {key: []})
    return sample


def _old_tree(root: Path, name: str = "S1") -> Path:
    """A tree as the build before the renumbering left it: every step report under its old name, each one a file that
    is not JSON, so a reader that opened one would fail on it (none may)."""
    sample = _sample(root, name=name)
    for old in (OLD_STRUCTURE, OLD_CLASSIFICATION, OLD_BIOACTIVITY):
        _write(sample / old, "{ not read")
    return sample


class TestTheResultsTreeIsNamedByFunction:
    def test_each_step_directory_and_report_is_named_after_its_step(self):
        assert step_reports.BGC_ANNOTATE_DIR == Path(BGC_ANNOTATE)
        for step, report in (
            (BGC_ANNOTATE, step_reports.BGC_ANNOTATE_REPORT),
            (CHEMICAL_STRUCTURE, CHEMICAL_STRUCTURE_REPORT),
            (CHEMICAL_CLASSIFICATION, CHEMICAL_CLASSIFICATION_REPORT),
            (BIOACTIVITY_PROPERTIES, BIOACTIVITY_PROPERTIES_REPORT),
        ):
            assert report == Path(step) / f"{step}.json"
        # BGC Mining's report keeps its name (§3.6): the consolidation output.
        assert step_reports.BGC_MINING_REPORT == Path("consolidated") / "fungi_bgc_consolidated.json"
        assert step_reports.BGC_MINING_WITH_STRUCTURES_REPORT == Path(CHEMICAL_STRUCTURE) / "fungi_bgc_consolidated_with_structures.json"
        # opt-in Gene Prediction (T547): its directory and report are named after the step too
        assert step_reports.GENE_PREDICTION_REPORT == Path(GENE_PREDICTION) / f"{GENE_PREDICTION}.json"
        assert step_reports.REPORT_DIRECTORIES == {"consolidated", GENE_PREDICTION, *(s for s in ANALYSIS_STEP_IDS if s != BGC_MINING)}

    def test_the_sample_of_a_report_is_the_parent_of_its_step_directory(self, tmp_path):
        for report in (
            CHEMICAL_STRUCTURE_REPORT,
            CHEMICAL_CLASSIFICATION_REPORT,
            BIOACTIVITY_PROPERTIES_REPORT,
            step_reports.BGC_MINING_REPORT,
            step_reports.GENE_PREDICTION_REPORT,
        ):
            assert sample_dir_of_report(tmp_path / "S1" / report) == tmp_path / "S1"
        # an old directory is no step directory any more: its file is read as a loose report
        assert sample_dir_of_report(tmp_path / "S1" / OLD_STRUCTURE) == tmp_path / "S1" / "structures"
        assert sample_dir_of_report(tmp_path / "loose.json") == tmp_path

    def test_the_web_runner_writes_and_reads_the_same_names(self):
        assert pipeline_runner.BGC_ANNOTATE_JSON is step_reports.BGC_ANNOTATE_REPORT
        assert pipeline_runner.CHEMICAL_STRUCTURE_JSON is CHEMICAL_STRUCTURE_REPORT
        assert pipeline_runner.CHEMICAL_CLASSIFICATION_JSON is CHEMICAL_CLASSIFICATION_REPORT
        assert pipeline_runner.BIOACTIVITY_PROPERTIES_JSON is BIOACTIVITY_PROPERTIES_REPORT
        assert pipeline_runner.GENE_PREDICTION_JSON is step_reports.GENE_PREDICTION_REPORT
        assert pipeline_runner.STRUCTURE_OF_RECORD_JSON is step_reports.STRUCTURE_OF_RECORD_REPORT
        assert pipeline_runner.CURATED_VS_PREDICTED_TSV is step_reports.CURATED_VS_PREDICTED_TABLE
        for name in ("CHEMICAL_STRUCTURE_STACHELHAUS_TSV", "CHEMICAL_STRUCTURE_ROUTES_TSV", "CHEMICAL_STRUCTURE_SVG_DIR"):
            assert getattr(pipeline_runner, name).parent == step_reports.CHEMICAL_STRUCTURE_DIR
        assert pipeline_runner.CHEMICAL_CLASSIFICATION_TSV.parent == step_reports.CHEMICAL_CLASSIFICATION_DIR
        assert pipeline_runner.BIOACTIVITY_PROPERTIES_TSV.parent == step_reports.BIOACTIVITY_PROPERTIES_DIR

    def test_the_snakemake_rules_spell_the_same_paths(self):
        """The rules cannot import the package: they spell the paths, and every one of them is a name of step_reports."""
        texts = {path.name: path.read_text(encoding="utf-8") for path in (REPO_ROOT / "workflow" / "rules").glob("*.smk")}
        texts["Snakefile"] = (REPO_ROOT / "workflow" / "Snakefile").read_text(encoding="utf-8")
        spelled = {
            match
            for text in texts.values()
            for match in re.findall(
                r'results/\{sample\}/((?:bgc_annotate|chemical_structure|chemical_classification|bioactivity_properties)/[^"\s]+)"', text
            )
        }
        allowed = {
            step_reports.BGC_ANNOTATE_REPORT.as_posix(),
            CHEMICAL_STRUCTURE_REPORT.as_posix(),
            pipeline_runner.CHEMICAL_STRUCTURE_STACHELHAUS_TSV.as_posix(),
            pipeline_runner.CHEMICAL_STRUCTURE_ROUTES_TSV.as_posix(),
            step_reports.STRUCTURE_OF_RECORD_REPORT.as_posix(),  # T602: the join of BGC Annotate and Chemical Structure
            step_reports.CURATED_VS_PREDICTED_TABLE.as_posix(),
            CHEMICAL_CLASSIFICATION_REPORT.as_posix(),
            pipeline_runner.CHEMICAL_CLASSIFICATION_TSV.as_posix(),
            BIOACTIVITY_PROPERTIES_REPORT.as_posix(),
            pipeline_runner.BIOACTIVITY_PROPERTIES_TSV.as_posix(),
        }
        assert spelled == allowed
        # `rule all` asks for each step's report under its new name only.
        for report in (step_reports.BGC_ANNOTATE_REPORT, CHEMICAL_STRUCTURE_REPORT, CHEMICAL_CLASSIFICATION_REPORT, BIOACTIVITY_PROPERTIES_REPORT):
            assert f"results/{{sample}}/{report.as_posix()}" in texts["Snakefile"]

    def test_the_steps_write_their_reports_under_the_new_names(self, tmp_path, capsys):
        sample = _sample(tmp_path, CHEMICAL_STRUCTURE_REPORT)
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"):
            assert main(["chemical-classification", str(sample), "--skip-npclassifier", "--skip-classyfire",
                         "--log-dir", str(tmp_path / "logs1")]) == 0
            assert main(["bioactivity-properties", str(sample), "--skip-admet-ai", "--log-dir", str(tmp_path / "logs2")]) == 0
        written = sorted(p.relative_to(sample).as_posix() for p in sample.rglob("*") if p.is_file())
        assert CHEMICAL_CLASSIFICATION_REPORT.as_posix() in written and BIOACTIVITY_PROPERTIES_REPORT.as_posix() in written
        assert not [p for p in written if p.split("/")[0] in ("structures", "classification", "bioactivity")]
        # the run logs of each step go to a directory named after its id
        assert {p.parent.name for p in (tmp_path / "logs1").rglob("tool_*.log")} == {CHEMICAL_CLASSIFICATION}
        assert {p.parent.name for p in (tmp_path / "logs2").rglob("tool_*.log")} == {BIOACTIVITY_PROPERTIES}


class TestTheReportFieldsAreNamedByFunction:
    def test_the_run_log_directory_of_every_step_is_its_id(self, tmp_path):
        reporter = PipelineReporter(tmp_path)
        for step in STEP_IDS:
            log = reporter.start_tool(step, 1, 1, f"probe {step}")
            assert log.parent == reporter.run_dir / step
        with pytest.raises(ValueError, match="unknown pipeline step"):
            reporter.start_tool("step2", 1, 1, "an old id")

    def test_a_web_job_records_its_parameters_by_step_id(self):
        record = pipeline_runner.job_parameters(
            mining_tools=["antismash"], cpus=1, skip_corefinder=True, skip_bigscape=True, skip_mibig_blast=True,
            starfish_sketch_merge_bp=1, icsbgc_skip_cassis=False, deeppk=False, chamois=False,
        )
        # BGC Annotate's too since its web runner (T266); and Gene Prediction's, which says `{"requested": false}` when the launcher's box was not ticked (T553)
        assert set(record) == {"source", "basis", "cpus", *ANALYSIS_STEP_IDS, GENE_PREDICTION}
        assert record[GENE_PREDICTION] == {"requested": False}
        assert "routing" in record[CHEMICAL_STRUCTURE] and "paras" in record[CHEMICAL_STRUCTURE]
        lines = pipeline_runner.describe_job_parameters(record)
        assert any(line.startswith("bgc_mining antismash: ") for line in lines)
        assert not any(re.match(r"step\d", line) for line in lines)

    def test_the_producer_writes_the_renamed_fields_and_values(self):
        source = (REPO_ROOT / "src" / "funsuite_bgc_np" / "chemical_structure.py").read_text(encoding="utf-8")
        for key in ('"chemical_structure_warnings": list(self.chemical_structure_warnings)',
                    '"chemical_structure_warnings_by_stage": dict(',
                    '"chemical_structure_start": start', '"chemical_structure_end": end'):
            assert key in source
        assert chemical_structure_module.SUBSTRATE_SOURCE_DOMAIN_CALL == "chemical-structure-domain-call"
        assert chemical_structure_module.SUBSTRATE_SOURCE_FIRST_DRAWABLE == "chemical-structure-first-drawable-call"
        assert chemical_structure_module.DEFAULT_DOMAIN_SOURCE == "BgcMining_Domain"  # T301, decision 42

    def test_the_data_contract_names_them_in_its_four_places(self):
        types = (REPO_ROOT / "web" / "src" / "types" / "bgc.ts").read_text(encoding="utf-8")
        dictionary = (REPO_ROOT / "docs" / "data_dictionary.md").read_text(encoding="utf-8")
        ingestion = (REPO_ROOT / "web" / "src" / "tests" / "dataIngestion.test.mjs").read_text(encoding="utf-8")
        for key in ("bgc_mining", "chemical_structure", "chemical_classification", "bioactivity_properties"):
            assert re.search(rf"\n  {key}\??: JsonObject", types), key  # optional since T448: a CLI or Snakemake record has the BGC Mining section only
            assert f"| `{key}` | `object` |" in dictionary, key
        for text in (types, dictionary):
            assert "chemical_structure_warnings" in text and "chemical-structure-first-drawable-call" in text
        assert "chemical_structure_start" in dictionary and "'chemical_structure_start'" in ingestion

    #: Every old persisted name (§3.6). The one place that spells the old report paths is `step_reports.py`
    #: (`PRE_FIVE_STEP_REPORTS`, only looked for) and, for the same reason, the web tests' copy of that table.
    OLD_NAMES = re.compile(
        r"step2_predictions|step3_classification\.json|step4_bioactivity\.json|\bstep2_warnings|\bstep2_start\b|\bstep2_end\b"
        r"|step2-domain-call|step2-first-drawable-call|step_0[1-4]_(?:bgc_mining|structure_prediction|chemical_classification"
        r"|bioactivity_and_properties)/|STEP_DIR_NAMES|\bStep1_Domain\b"
    )
    #: (file, line fragment) pairs that name an old name on purpose: the layout check, and the docs that state the rule.
    ON_PURPOSE = (
        ("src/funsuite_bgc_np/step_reports.py", "PRE_FIVE_STEP_REPORTS"),
        ("src/funsuite_bgc_np/step_reports.py", '(Path("'),
        ("web/src/tests/dataIngestion.test.mjs", "['structures/step2_predictions.json'"),
        ("web/src/tests/dataIngestion.test.mjs", "['classification/step3_classification.json'"),
        ("web/src/tests/dataIngestion.test.mjs", "['bioactivity/step4_bioactivity.json'"),
        ("docs/data_dictionary.md", "predates the five-step layout"),
        ("docs/data_dictionary.md", "`Step1_Domain` before"),
        ("README.md", "predates the five-step layout"),
        ("README.md", "Web runs before T84 wrote"),
        ("CLAUDE.md", "predates the five-step layout"),
    )

    def _files(self):
        for root in ("src", "workflow", "config", "web/src", ".claude", "tests"):
            for path in (REPO_ROOT / root).rglob("*"):
                if path.is_file() and path.suffix in {".py", ".smk", ".yaml", ".md", ".ts", ".tsx", ".mjs"} and "node_modules" not in path.parts:
                    yield path
        yield REPO_ROOT / "workflow" / "Snakefile"
        yield from (REPO_ROOT / name for name in ("README.md", "CLAUDE.md", "AGENTS.md"))
        yield from (path for path in (REPO_ROOT / "docs").glob("*.md") if path.name != "pipeline_five_steps.md")

    def test_no_old_persisted_name_is_written_read_or_documented(self):
        this_file = Path(__file__).resolve()
        found = []
        for path in self._files():
            if path.resolve() == this_file:
                continue
            relative = path.relative_to(REPO_ROOT).as_posix()
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if self.OLD_NAMES.search(line) and not any(relative == f and fragment in line for f, fragment in self.ON_PURPOSE):
                    found.append(f"{relative}:{number}: {line.strip()[:140]}")
        assert found == []

    def test_the_scan_sees_an_old_name(self):
        for line in ('out_dir / "step2_predictions.json"', 'metadata["step2_warnings"]', '"step2_start": start',
                     "SUBSTRATE = 'step2-first-drawable-call'", "run-1/step_02_structure_prediction/tool_01.log",
                     'dom_source = dom.get("source", "Step1_Domain")'):
            assert self.OLD_NAMES.search(line), line


class TestATreeWrittenBeforeTheFiveStepsIsNotRead:
    def test_the_one_message_names_the_tree_and_the_two_files(self, tmp_path):
        sample = _old_tree(tmp_path)
        assert pre_five_step_problem(sample) == (
            f"{sample}: this results tree predates the five-step layout (structures/step2_predictions.json found, "
            "chemical_structure/chemical_structure.json missing); re-run the pipeline on this sample."
        )
        with pytest.raises(PreFiveStepTreeError, match="predates the five-step layout"):
            step_reports.require_five_step_layout(sample)

    def test_a_new_tree_a_tree_re_run_in_place_and_a_bare_tree_are_read(self, tmp_path):
        assert pre_five_step_problem(_sample(tmp_path, CHEMICAL_STRUCTURE_REPORT, name="new")) is None
        assert pre_five_step_problem(_sample(tmp_path, name="bare")) is None
        both = _old_tree(tmp_path, name="both")
        for report in (CHEMICAL_STRUCTURE_REPORT, CHEMICAL_CLASSIFICATION_REPORT, BIOACTIVITY_PROPERTIES_REPORT):
            _write(both / report, {"predictions": []})
        assert pre_five_step_problem(both) is None

    def test_a_reader_asks_only_about_the_reports_it_reads(self, tmp_path):
        """A tree re-run step by step: the structure report is new, the classification report still old."""
        sample = _old_tree(tmp_path)
        _write(sample / CHEMICAL_STRUCTURE_REPORT, {"predictions": []})
        assert pre_five_step_problem(sample, (CHEMICAL_STRUCTURE,)) is None
        assert "step3_classification.json found" in pre_five_step_problem(sample, (CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE))
        assert ChemicalClassifier.read_input(sample).source_json == sample / CHEMICAL_STRUCTURE_REPORT
        with pytest.raises(PreFiveStepTreeError):
            read_bioactivity_properties_input(sample)

    @pytest.mark.parametrize("target", ["directory", "old report", "consolidated report"])
    def test_chemical_classification_is_a_usage_error_and_writes_nothing(self, tmp_path, capsys, target):
        sample = _old_tree(tmp_path)
        argument = {"directory": sample, "old report": sample / OLD_STRUCTURE,
                    "consolidated report": sample / step_reports.BGC_MINING_REPORT}[target]
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), pytest.raises(SystemExit) as exit_info:
            main(["chemical-classification", str(argument), "--skip-npclassifier", "--skip-classyfire",
                  "--log-dir", str(tmp_path / "logs")])
        assert exit_info.value.code == 2
        err = capsys.readouterr().err
        assert "this results tree predates the five-step layout (structures/step2_predictions.json found" in err
        assert "Traceback" not in err and "Cannot read" not in err  # the old file is never opened
        assert not (sample / step_reports.CHEMICAL_CLASSIFICATION_DIR).exists() and not (tmp_path / "logs").exists()

    def test_bioactivity_properties_is_a_usage_error_and_writes_nothing(self, tmp_path, capsys):
        sample = _old_tree(tmp_path)
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), pytest.raises(SystemExit) as exit_info:
            main(["bioactivity-properties", str(sample), "--skip-admet-ai", "--log-dir", str(tmp_path / "logs")])
        assert exit_info.value.code == 2
        err = capsys.readouterr().err
        assert "this results tree predates the five-step layout (classification/step3_classification.json found" in err
        assert not (sample / step_reports.BIOACTIVITY_PROPERTIES_DIR).exists() and not (tmp_path / "logs").exists()

    def test_the_server_merges_nothing_of_it(self, tmp_path):
        sample = _old_tree(tmp_path)
        with pytest.raises(pipeline_runner.PreFiveStepTreeDataset, match="predates the five-step layout"):
            pipeline_runner.load_merged_dataset(sample / step_reports.BGC_MINING_REPORT)
        # the one write of the merged dataset (a web job, `funsuite merge-reports`) refuses it the same way, before anything is written
        before = (sample / step_reports.BGC_MINING_REPORT).read_bytes()
        with pytest.raises(pipeline_runner.PreFiveStepTreeDataset):
            pipeline_runner.write_merged_dataset(sample / step_reports.BGC_MINING_REPORT)
        assert (sample / step_reports.BGC_MINING_REPORT).read_bytes() == before
        assert not (sample / step_reports.MERGED_DIR).exists()

    def test_merge_reports_is_a_usage_error_and_writes_nothing(self, tmp_path, capsys):
        sample = _old_tree(tmp_path)
        with pytest.raises(SystemExit) as exit_info:
            main(["merge-reports", str(sample), "--log-dir", str(tmp_path / "logs")])
        assert exit_info.value.code == 2
        assert "this results tree predates the five-step layout" in capsys.readouterr().err
        assert not (sample / step_reports.MERGED_DIR).exists() and not (tmp_path / "logs").exists()

    def test_every_old_report_is_one_the_layout_check_knows(self):
        assert {old for old, _ in PRE_FIVE_STEP_REPORTS.values()} == {OLD_STRUCTURE, OLD_CLASSIFICATION, OLD_BIOACTIVITY}
        assert {new for _, new in PRE_FIVE_STEP_REPORTS.values()} == {
            CHEMICAL_STRUCTURE_REPORT, CHEMICAL_CLASSIFICATION_REPORT, BIOACTIVITY_PROPERTIES_REPORT
        }


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def server(tmp_path):
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html></html>", encoding="utf-8")
    results_dir = tmp_path / "results"
    results_dir.mkdir()
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    jm = JobManager()

    def handler(*args, **kwargs):
        return FunSuiteServerHandler(*args, dist_dir=dist_dir, results_dir=results_dir, upload_dir=upload_dir, job_manager=jm, **kwargs)

    httpd = FunSuiteHTTPServer(("127.0.0.1", _free_port()), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}", results_dir
    httpd.shutdown()
    httpd.server_close()


class TestTheWebServerSaysSo:
    def _refusal(self, url: str) -> tuple[int, str]:
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(url)
        return error.value.code, json.loads(error.value.read().decode("utf-8"))["error"]

    def test_results_and_the_zip_answer_409_with_the_one_message(self, server):
        base_url, results_dir = server
        sample = _old_tree(results_dir, name="old_tree")
        for path in ("/api/results?sample=old_tree", "/api/results/download?sample=old_tree"):
            status, message = self._refusal(base_url + path)
            assert status == 409
            assert f"{sample.resolve() if 'download' in path else sample}: this results tree predates the five-step layout" in message
            assert "re-run the pipeline on this sample." in message

    def test_the_sample_list_shows_it_unreadable_with_the_message(self, server):
        base_url, results_dir = server
        _old_tree(results_dir, name="old_tree")
        _sample(results_dir, CHEMICAL_STRUCTURE_REPORT, name="new_tree")
        with urllib.request.urlopen(f"{base_url}/api/samples") as response:
            listed = {s["id"]: s for s in json.loads(response.read().decode("utf-8"))["samples"]}
        assert listed["old_tree"]["unreadable"] is True
        assert listed["old_tree"]["error"] == "This results tree predates the five-step layout; re-run the pipeline on this sample."
        assert listed["new_tree"]["unreadable"] is False and listed["new_tree"]["error"] is None

    def test_a_new_tree_is_served_and_zipped(self, server):
        base_url, results_dir = server
        sample = _sample(results_dir, CHEMICAL_STRUCTURE_REPORT, name="new_tree")
        with urllib.request.urlopen(f"{base_url}/api/results?sample=new_tree") as response:
            assert json.loads(response.read().decode("utf-8"))["sample_id"] == "new_tree"
        with urllib.request.urlopen(f"{base_url}/api/results/download?sample=new_tree") as response:
            names = zipfile.ZipFile(io.BytesIO(response.read())).namelist()
        assert f"new_tree/{CHEMICAL_STRUCTURE_REPORT.as_posix()}" in names
        assert (sample / CHEMICAL_STRUCTURE_REPORT).is_file()
