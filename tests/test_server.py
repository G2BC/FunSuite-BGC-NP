"""Unit tests for FunSuite-BGC-NP client-server platform and REST API."""

from __future__ import annotations

import hashlib
import http.client
import inspect
import io
import json
import os
import random
import select
import socket
import tarfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import pytest

from funsuite_bgc_np.defaults import available_cpus
from funsuite_bgc_np.pipeline_steps import STEPS, pipeline_step
from funsuite_bgc_np.server import (
    FunSuiteServerHandler,
    JobManager,
    is_allowed_bgc_mining_file,
)
from funsuite_bgc_np.server.app import SERVER_LISTEN_BACKLOG, FunSuiteHTTPServer
from funsuite_bgc_np.server.job_manager import INTERRUPTED_SNIPPET
from funsuite_bgc_np.server.pipeline_runner import _preflight as REAL_PREFLIGHT
from funsuite_bgc_np.server.pipeline_runner import (
    load_merged_dataset,
    merge_step_reports,
    sample_dir_of,
    write_merged_dataset,
)
from funsuite_bgc_np.step_reports import MERGED_DATASET_REPORT


def merged_file(consolidated: Path) -> Path:
    """Where ``write_merged_dataset`` writes the dataset of a consolidated report (T368): ``<sample>/merged/fungi_bgc_merged.json``."""
    return sample_dir_of(consolidated) / MERGED_DATASET_REPORT


class TestExtensionValidation:
    """Test strict BGC Mining upload file extension validation."""

    def test_allowed_extensions(self):
        valid = [
            "genome.gbk",
            "sample.gbff",
            "cluster.gb",
            "fungus.genbank",
            "assembly.fasta",
            "contigs.fna",
            "scaffolds.fa",
            "annotations.gff",
            "genes.gff3",
            "dataset.zip",
            "bundle.tar.gz",
            "bundle.tgz",
            "GENOME.GBK",
            "DATASET.ZIP",
        ]
        for fn in valid:
            assert is_allowed_bgc_mining_file(fn) is True, f"Expected {fn} to be allowed"

    def test_rejected_extensions(self):
        invalid = [
            "fungi_bgc_consolidated.json",
            "results.json",
            "table.csv",
            "report.pdf",
            "notes.txt",
            "alignment.bam",
            "script.py",
            "image.png",
            "archive.rar",
            "data.xml",
        ]
        for fn in invalid:
            assert is_allowed_bgc_mining_file(fn) is False, f"Expected {fn} to be rejected"


class TestJobManager:
    """Test thread-safe JobManager state transitions and log buffering."""

    def test_job_lifecycle(self, tmp_path):
        jm = JobManager(max_logs=100)
        job = jm.create_job(
            job_id="test-job-01",
            sample_name="Penicillium_test",
            input_path=str(tmp_path / "inputs"),
            output_dir=str(tmp_path / "results"),
        )
        assert job.status == "pending"
        # The job record names its stages by step id and says its layout (T253, decision 39); no stage runs yet.
        assert job.pipeline_layout == 5 and job.running_stages == []
        assert len(job.tools) == 25  # InterProScan and SMIPS left BGC Mining's cards (decision 41, T316); BGC-MAC's card left too (decision 55, T455); opt-in Gene Prediction has two (T553)
        assert "interproscan" not in job.tools and "smips" not in job.tools
        assert "toucan" not in job.tools  # the Pfam-window classifier was removed
        # BGC Annotate's runner has a card of its own (T266): the stage a web job runs beside Chemical Structure.
        assert job.tools["bgc_annotate"].stage == "bgc-annotate" and job.tools["bgc_annotate"].status == "pending"
        assert job.tools["bgc_annotate"].name.startswith("Annotation runner")
        # The MIBiG DIAMOND search has a BGC Mining card of its own (T168), before BiG-SCAPE's.
        assert job.tools["mibig_blast"].stage == "bgc-mining" and job.tools["mibig_blast"].status == "pending"
        assert job.tools["mibig_blast"].name == "MIBiG DIAMOND search (KnownClusterBlast scoring)"
        assert "icsbgc" in job.tools
        assert "bgcmac" not in job.tools  # BGC-MAC is retired from the web (decision 55, T455)
        assert "bgcmap" in job.tools  # BGC-MAP stays (the user's decision of 2026-10-28)
        # NPClassifier (T38, a local run since T191) and ClassyFire (T39, a REST service) get a card each.
        assert "npclassifier" in job.tools
        assert job.tools["npclassifier"].stage == "chemical-classification"
        assert "classyfire" in job.tools
        assert job.tools["classyfire"].stage == "chemical-classification"
        # Bioactivity & Properties runs PIKAChU and ADMET-AI (T40). Deep-PK (T95) has a card in every job, but it runs
        # only when the launcher's box is ticked: the runner turns the card `bypassed` ("not
        # requested") otherwise, so a card never claims it ran when nothing was sent.
        assert "pikachu" in job.tools
        assert "admet_ai" in job.tools
        assert job.tools["admet_ai"].stage == "bioactivity-properties"
        assert "deeppk" in job.tools and job.tools["deeppk"].stage == "bioactivity-properties"
        assert job.tools["deeppk"].status == "pending"
        assert job.tools["deeppk"].name.startswith("Deep-PK")
        # CHAMOIS (T101) has a Chemical Classification card in every job too; it runs only when the box is ticked.
        assert "chamois" in job.tools and job.tools["chamois"].stage == "chemical-classification"
        assert job.tools["chamois"].status == "pending"
        assert job.tools["chamois"].name.startswith("CHAMOIS")

        # Start job
        jm.start_job("test-job-01")
        assert job.status == "running"
        assert len(job.logs) >= 1

        # Start and end stages & update tools: two stages may run at once (BGC Annotate and Chemical Structure, §5)
        jm.set_stage_running("test-job-01", "bgc-mining", 10)
        jm.set_stage_done("test-job-01", "bgc-mining", 35)
        jm.set_stage_running("test-job-01", "chemical-structure", 45)
        jm.set_stage_running("test-job-01", "bgc-annotate")
        assert job.running_stages == ["chemical-structure", "bgc-annotate"]
        assert job.progress_percent == 45
        assert set(job.stage_durations) == {"bgc-mining"}
        with pytest.raises(ValueError, match="unknown pipeline stage"):
            jm.set_stage_running("test-job-01", "step2")
        jm.set_stage_done("test-job-01", "bgc-annotate")
        jm.set_stage_done("test-job-01", "chemical-structure", 65)
        assert job.running_stages == [] and job.progress_percent == 65

        jm.update_tool_status(
            "test-job-01",
            "antismash",
            "completed",
            snippet="Identified 12 regions",
            artifact="antismash/test.gbk",
        )
        assert job.tools["antismash"].status == "completed"
        assert "12 regions" in job.tools["antismash"].log_snippet

        # Append logs and test offset retrieval
        jm.append_log("test-job-01", "Running RAIChU synthesis...")
        jm.append_log("test-job-01", "RAIChU completed.")
        logs = jm.get_logs("test-job-01", offset=0)
        assert any("RAIChU synthesis" in l for l in logs)

        offset_logs = jm.get_logs("test-job-01", offset=len(logs) - 1)
        assert len(offset_logs) == 1
        assert "RAIChU completed" in offset_logs[0]

        # Complete job
        jm.complete_job("test-job-01", results_path="/path/to/results.json")
        assert job.status == "completed"
        assert job.progress_percent == 100
        assert job.results_path == "/path/to/results.json"

    def test_cancel_job(self, tmp_path):
        jm = JobManager()
        jm.create_job("job-cancel", "Sample1", str(tmp_path), str(tmp_path))
        jm.start_job("job-cancel")
        success = jm.cancel_job("job-cancel")
        assert success is True
        job = jm.get_job("job-cancel")
        assert job.status == "cancelled"
        assert job.cancel_requested is True

    def test_stage_cards_have_no_duration_of_their_own_and_the_stage_has_its_time(self, tmp_path):
        """T122: Chemical Structure runs as one process and the two steps after it as one call each, so their cards
        start and end together: none carries a duration (five equal numbers would read as five runs); the stage's own
        time is in `stage_durations` (T253: by stage id). A BGC Mining tool is timed by its own run, and a later update of
        the same card does not re-time it."""
        jm = JobManager()
        job = jm.create_job("job-t", "S", str(tmp_path), str(tmp_path))
        jm.start_job("job-t")
        jm.set_stage_running("job-t", "bgc-mining", 10)
        job.stage_started["bgc-mining"] -= 90  # BGC Mining has been running for 90 s
        jm.update_tool_status("job-t", "antismash", "running")
        job.tools["antismash"].start_time -= 65
        jm.update_tool_status("job-t", "antismash", "completed")
        assert job.tools["antismash"].duration == "1m 05s"
        job.tools["antismash"].start_time -= 600  # a later update, long after the card ended
        jm.update_tool_status("job-t", "antismash", "completed", snippet="final marking")
        assert job.tools["antismash"].duration == "1m 05s", "a later update never re-times a card"
        assert job.tools["antismash"].log_snippet == "final marking"

        jm.set_stage_done("job-t", "bgc-mining", 35)
        jm.set_stage_running("job-t", "chemical-structure", 40)
        assert job.stage_durations == {"bgc-mining": "1m 30s"}
        for tool in ("tractability", "raichu"):
            jm.update_tool_status("job-t", tool, "running")
            job.tools[tool].start_time -= 200
            jm.update_tool_status("job-t", tool, "completed")
        assert job.tools["tractability"].duration == job.tools["raichu"].duration == ""
        job.stage_started["chemical-structure"] -= 125
        jm.set_stage_done("job-t", "chemical-structure", 65)
        jm.set_stage_running("job-t", "chemical-classification", 70)
        assert job.stage_durations == {"bgc-mining": "1m 30s", "chemical-structure": "2m 05s"}
        sent = job.to_dict()
        assert sent["stage_durations"] == {"bgc-mining": "1m 30s", "chemical-structure": "2m 05s"}
        assert sent["running_stages"] == ["chemical-classification"] and sent["pipeline_layout"] == 5
        assert {t["id"]: t["duration"] for t in sent["tools"] if t["id"] in ("antismash", "raichu")} == {
            "antismash": "1m 05s",
            "raichu": "",
        }
        # A stage that is still running has no time yet; a failure closes it and keeps it where the job stopped.
        assert "chemical-classification" not in sent["stage_durations"]
        jm.fail_job("job-t", "boom")
        assert set(job.stage_durations) == {"bgc-mining", "chemical-structure", "chemical-classification"}
        assert job.running_stages == ["chemical-classification"]
        # A job that stopped keeps its stages and their times when its worker goes on (it may finish a step).
        before = dict(job.stage_durations)
        jm.set_stage_done("job-t", "chemical-classification", 85)
        jm.set_stage_running("job-t", "bioactivity-properties", 88)
        assert job.stage_durations == before and job.running_stages == ["chemical-classification"]

    def test_cards_carry_the_opt_in_flag_only_for_chamois_deeppk_and_step_0(self, tmp_path):
        """PARAS is on by default since T453 (board decision 56): its card is no longer opt-in. Opt-in Gene Prediction's two cards are (T553)."""
        job = JobManager().create_job("job-o", "S", str(tmp_path), str(tmp_path))
        assert {t["id"] for t in job.to_dict()["tools"] if t["optIn"]} == {"chamois", "deeppk", "gene_prediction", "host_models"}

    def test_tool_order_corefinder_after_bigscape(self, tmp_path):
        """Verify that CoreFinder is ordered after BiG-SCAPE in the pipeline tool sequence."""
        jm = JobManager()
        job = jm.create_job("job-order", "SampleOrder", str(tmp_path), str(tmp_path))
        tool_ids = [t["id"] for t in job.to_dict()["tools"]]
        assert "bigscape" in tool_ids
        assert "corefinder" in tool_ids
        bigscape_idx = tool_ids.index("bigscape")
        corefinder_idx = tool_ids.index("corefinder")
        assert corefinder_idx == bigscape_idx + 1, "CoreFinder must immediately follow BiG-SCAPE"
        # The MIBiG search runs before BiG-SCAPE (T168) and its card comes before BiG-SCAPE's.
        assert tool_ids.index("mibig_blast") == bigscape_idx - 1

    def test_a_failed_job_leaves_no_card_running(self, tmp_path):
        """T153: the tool that was running when the job failed is `failed` (with the time it ran, when
        its card is timed on its own), not `running` beside a failed job; the other cards are untouched."""
        jm = JobManager()
        job = jm.create_job("job-f", "S", str(tmp_path), str(tmp_path))
        jm.update_tool_status("job-f", "antismash", "completed")
        jm.update_tool_status("job-f", "bigscape", "running")
        job.tools["bigscape"].start_time -= 65
        jm.update_tool_status("job-f", "raichu", "running")  # Chemical Structure: its cards share the stage's time
        jm.fail_job("job-f", "BiG-SCAPE exited with status 1")
        assert (job.tools["bigscape"].status, job.tools["bigscape"].duration) == ("failed", "1m 05s")
        assert job.tools["bigscape"].log_snippet == INTERRUPTED_SNIPPET
        assert (job.tools["raichu"].status, job.tools["raichu"].duration) == ("failed", "")
        assert job.tools["antismash"].status == "completed" and job.tools["antismash"].log_snippet == ""
        assert job.tools["corefinder"].status == "pending"
        assert job.status == "failed" and job.error_message == "BiG-SCAPE exited with status 1"


def build_server(tmp_path: Path):
    """``(httpd, base url, upload dir, job manager, results dir)`` of the SHIPPED server class (T514) with the real
    handler over a scratch dist / results / uploads tree. The socket is bound and listening (the kernel already queues
    connections for it) but ``serve_forever`` is not running: the caller starts the accept loop, or holds it."""
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>FunSuite UI</body></html>", encoding="utf-8")
    data_dir = dist_dir / "data"
    data_dir.mkdir()
    (data_dir / "demo_sample.json").write_text(json.dumps({"sample_id": "demo_sample", "bgcs": []}), encoding="utf-8")

    results_dir = tmp_path / "results"
    results_dir.mkdir()
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()

    jm = JobManager()

    def handler(*args, **kwargs):
        return FunSuiteServerHandler(
            *args,
            dist_dir=dist_dir,
            results_dir=results_dir,
            upload_dir=upload_dir,
            job_manager=jm,
            **kwargs,
        )

    httpd = FunSuiteHTTPServer(("127.0.0.1", 0), handler)  # port 0: the kernel picks a free one, no race with another process
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}", upload_dir, jm, results_dir


class TestServerEndpoints:
    """Integration test for HTTP server and REST endpoints."""

    @pytest.fixture
    def server(self, tmp_path):
        httpd, base_url, upload_dir, jm, results_dir = build_server(tmp_path)
        server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        server_thread.start()

        yield base_url, upload_dir, jm, results_dir

        httpd.shutdown()
        httpd.server_close()

    def test_health_endpoint(self, server):
        base_url, _, _, _ = server
        with urllib.request.urlopen(f"{base_url}/api/health") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["status"] == "healthy"
            # The most threads a job may use and its default (T100): the launcher's slider maximum.
            assert data["cpus"] == available_cpus() and data["cpus"] >= 1
            # Which licensed tools this installation uses (T668): none chosen on a fresh checkout, no path in the answer
            assert [row["tool"] for row in data["licensed_tools"]] == ["signalp6", "deeploc2", "phobius", "targetp"]
            assert not any(row["used"] for row in data["licensed_tools"])
            assert all(set(row) == {"tool", "label", "licensor", "used", "choice", "installed", "decided_at"} for row in data["licensed_tools"])

    def test_health_endpoint_says_which_licensed_tools_the_installation_uses(self, server):
        from funsuite_bgc_np import licensed_tools

        base_url, _, _, _ = server
        licensed_tools.record_choice("phobius", True, decided_by="prompt")
        licensed_tools.record_choice("deeploc2", False, decided_by="prompt")
        with urllib.request.urlopen(f"{base_url}/api/health") as resp:
            rows = {row["tool"]: row for row in json.loads(resp.read().decode("utf-8"))["licensed_tools"]}
        assert rows["phobius"]["used"] is True and rows["phobius"]["choice"] == "chosen" and rows["phobius"]["decided_at"]
        assert rows["deeploc2"]["used"] is False and rows["deeploc2"]["choice"] == "declined"
        assert rows["signalp6"]["used"] is False and rows["signalp6"]["choice"] == "undecided"

    def test_samples_endpoint_starts_empty_and_loads_processed(self, server):
        base_url, _, _, results_dir = server

        # 1. Initially results_dir is empty: /api/samples must return [] (no bundled benchmarks)
        with urllib.request.urlopen(f"{base_url}/api/samples") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert "samples" in data
            assert data["samples"] == []

        # 2. When a real sample is processed in results_dir:
        sample_path = results_dir / "sample_real" / "consolidated"
        sample_path.mkdir(parents=True)
        (sample_path / "fungi_bgc_consolidated.json").write_text(
            json.dumps({"sample_id": "sample_real", "bgcs": []}), encoding="utf-8"
        )

        with urllib.request.urlopen(f"{base_url}/api/samples") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert any(s["id"] == "sample_real" for s in data["samples"])

    @staticmethod
    def _write_consolidated(results_dir: Path, sample: str) -> Path:
        sample_path = results_dir / sample / "consolidated"
        sample_path.mkdir(parents=True)
        out = sample_path / "fungi_bgc_consolidated.json"
        out.write_text(json.dumps({"sample_id": sample, "bgcs": []}), encoding="utf-8")
        return out

    def test_results_without_sample_returns_404(self, server):
        """A missing 'sample' parameter is never resolved to the most recent run: 404 even when runs exist."""
        base_url, _, _, results_dir = server
        self._write_consolidated(results_dir, "sample_latest")
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(f"{base_url}/api/results")
        assert exc_info.value.code == 404

    def test_results_resolve_sample_by_exact_directory_name_only(self, server):
        """Only the exact results/<sample> directory is served; prefixes, suffixes and traversal are 404."""
        base_url, _, _, results_dir = server
        self._write_consolidated(results_dir, "GCA_000001.1")

        with urllib.request.urlopen(f"{base_url}/api/results?sample=GCA_000001.1") as resp:
            assert resp.status == 200
            assert json.loads(resp.read().decode("utf-8"))["sample_id"] == "GCA_000001.1"

        for name in (
            "GCA_000001",  # prefix of an existing directory
            "GCA_000001.1_genomic",  # existing directory plus an upload suffix
            "GCA",  # substring
            "gca_000001.1",  # case differs
            "..",
            "../GCA_000001.1",
            "GCA_000001.1/consolidated",
        ):
            url = f"{base_url}/api/results?sample={urllib.parse.quote(name, safe='')}"
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                urllib.request.urlopen(url)
            assert exc_info.value.code == 404, name

    def test_results_ignore_active_job_when_sample_directory_is_missing(self, server):
        """A completed job whose sample directory no longer exists is not served through the job record."""
        base_url, _, jm, results_dir = server
        cons = self._write_consolidated(results_dir, "job_sample")
        job = jm.create_job(
            job_id="job-results-fallback",
            sample_name="job_sample",
            input_path="/tmp/inputs",
            output_dir=str(results_dir / "job_sample"),
        )
        jm.complete_job(job.id, results_path=str(cons))

        # Explicit name resolves via the directory, not the job record.
        with urllib.request.urlopen(f"{base_url}/api/results?sample=job_sample") as resp:
            assert resp.status == 200

        # Once the directory is gone, neither the bare endpoint nor a wrong name is rescued by the job.
        import shutil

        shutil.rmtree(results_dir / "job_sample")
        for query in ("", "?sample=job_sample", "?sample=job"):
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                urllib.request.urlopen(f"{base_url}/api/results{query}")
            assert exc_info.value.code == 404, query

    def test_results_serve_the_chemical_classification_and_bioactivity_properties_files_the_cli_writes(self, server):
        """A sample laid out by `funsuite chemical-classification` + `funsuite bioactivity-properties` (the paths the Snakemake
        rules declare too) is served with its Chemical Classification and Bioactivity & Properties records, no file renamed (T84)."""
        from funsuite_bgc_np.chemical_classification import ChemicalClassifier
        from funsuite_bgc_np.bioactivity_properties import BioactivityPropertiesPredictor

        base_url, _, _, results_dir = server
        sample = "GCA_000084.1"
        sample_dir = results_dir / sample
        (sample_dir / "consolidated").mkdir(parents=True)
        (sample_dir / "chemical_structure").mkdir()
        (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").write_text(
            json.dumps(
                {
                    "sample_id": sample,
                    "bgcs": [
                        {"consolidated_id": "BGC_1", "consensus_class": "NRPS"},
                        {"consolidated_id": "BGC_2", "consensus_class": "Terpene"},
                    ],
                }
            ),
            encoding="utf-8",
        )
        (sample_dir / "chemical_structure" / "chemical_structure.json").write_text(
            json.dumps(
                {
                    "sample_id": sample,
                    "predictions": [
                        {"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": "NCC(=O)NC(C)C(=O)O"},
                        {"bgc_id": "BGC_2", "consensus_class": "Terpene"},
                    ],
                }
            ),
            encoding="utf-8",
        )
        # The CLI defaults, offline: no BGC-MAC (opt-in since decision 55), CHAMOIS, NPClassifier, ClassyFire or ADMET-AI call.
        ChemicalClassifier().process_sample(
            sample_dir, skip_npclassifier=True, skip_classyfire=True
        )
        BioactivityPropertiesPredictor(skip_admet_ai=True).process_sample(sample_dir)
        chemical_classification = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        bioactivity_properties = json.loads((sample_dir / "bioactivity_properties" / "bioactivity_properties.json").read_text(encoding="utf-8"))
        assert (sample_dir / "bioactivity_properties" / "bioactivity_predictions.tsv").is_file()

        with urllib.request.urlopen(f"{base_url}/api/results?sample={sample}") as resp:
            served = {b["consolidated_id"]: b for b in json.loads(resp.read().decode("utf-8"))["bgcs"]}

        for record in chemical_classification["classifications"]:
            assert served[record["bgc_id"]]["chemical_classification"] == record
        for record in bioactivity_properties["predictions"]:
            assert served[record["bgc_id"]]["bioactivity_properties"] == record
        assert served["BGC_1"]["bioactivity_properties"]["molecular_weight"] == 146.15
        assert served["BGC_1"]["bioactivity_properties"]["method"].startswith("upstream:pikachu-chem@")
        assert served["BGC_2"]["bioactivity_properties"]["molecular_weight"] is None

    def test_download_results_zip(self, server):
        base_url, _, jm, results_dir = server

        # Create mock processed sample in results_dir
        sample_path = results_dir / "sample_zip_test" / "consolidated"
        sample_path.mkdir(parents=True)
        (sample_path / "fungi_bgc_consolidated.json").write_text(
            json.dumps({"sample_id": "sample_zip_test", "bgcs": [{"bgc_id": "BGC01"}]}),
            encoding="utf-8",
        )

        # Attach mock job with logs
        jm.create_job(
            job_id="job-zip-test",
            sample_name="sample_zip_test",
            input_path="/tmp/inputs",
            output_dir=str(results_dir / "sample_zip_test"),
        )
        jm.append_log("job-zip-test", "Pipeline initialized")
        jm.append_log("job-zip-test", "BGC Mining complete")
        jm.complete_job("job-zip-test", results_path=str(sample_path / "fungi_bgc_consolidated.json"))

        url = f"{base_url}/api/results/download?sample=sample_zip_test&job_id=job-zip-test"
        with urllib.request.urlopen(url) as resp:
            assert resp.status == 200
            assert resp.headers["Content-Type"] == "application/zip"
            assert "sample_zip_test_results_and_logs.zip" in resp.headers["Content-Disposition"]
            zip_bytes = resp.read()
            assert len(zip_bytes) > 0

            with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
                names = zf.namelist()
                assert "sample_zip_test/consolidated/fungi_bgc_consolidated.json" in names
                assert "sample_zip_test/logs/pipeline_execution.log" in names
                log_data = zf.read("sample_zip_test/logs/pipeline_execution.log").decode("utf-8")
                assert "Pipeline initialized" in log_data

    def test_download_results_zip_carries_the_tool_logs_of_the_jobs_run_directory(self, server):
        """T129: a job's tool logs are in `<sample>/logs/run-<second>-<pid>/` from the start, so the
        archive of the sample packs them next to `pipeline_execution.log`."""
        base_url, _, jm, results_dir = server
        sample_dir = results_dir / "zip_logs_sample"
        (sample_dir / "consolidated").mkdir(parents=True)
        (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").write_text(
            json.dumps({"sample_id": "zip_logs_sample", "bgcs": []}), encoding="utf-8"
        )
        run_dir = sample_dir / "logs" / "run-20261001T000000Z-1"
        (run_dir / "bgc_mining").mkdir(parents=True)
        (run_dir / "initialization.log").write_text("started\n", encoding="utf-8")
        (run_dir / "bgc_mining" / "tool_01_antismash.log").write_text("antismash output\n", encoding="utf-8")
        jm.create_job(job_id="job-zip-logs", sample_name="zip_logs_sample", input_path="/tmp/in", output_dir=str(sample_dir))
        jm.append_log("job-zip-logs", "Pipeline initialized")

        with urllib.request.urlopen(f"{base_url}/api/results/download?sample=zip_logs_sample&job_id=job-zip-logs") as resp:
            with zipfile.ZipFile(io.BytesIO(resp.read()), "r") as zf:
                names = set(zf.namelist())
                assert "zip_logs_sample/logs/run-20261001T000000Z-1/initialization.log" in names
                assert "zip_logs_sample/logs/run-20261001T000000Z-1/bgc_mining/tool_01_antismash.log" in names
                # the job's own log is added when the run did not save it
                assert "zip_logs_sample/logs/pipeline_execution.log" in names

    def test_download_nonexistent_sample_returns_404(self, server):
        base_url, _, _, _ = server
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(f"{base_url}/api/results/download?sample=does_not_exist")
        assert exc_info.value.code == 404

    def test_download_zip_survives_a_dangling_link_and_carries_a_directory_link(self, server):
        """A tree moved after f-BGM wrote absolute links answered 500 (T138): the ZIP is served, holds
        what the links reach and says what they do not."""
        base_url, _, _, results_dir = server
        fbgm = results_dir / "S2" / "fbgm"
        run = fbgm / "prediction_result" / "1790000000"
        (run / "putative_BGC_detail").mkdir(parents=True)
        (run / "putative_BGC.csv").write_text("csv\n", encoding="utf-8")
        (run / "putative_BGC_detail" / "BGC_1.txt").write_text("detail\n", encoding="utf-8")
        (fbgm / "ok.txt").write_text("ok\n", encoding="utf-8")
        (fbgm / "putative_BGC_detail").symlink_to(
            "prediction_result/1790000000/putative_BGC_detail", target_is_directory=True
        )
        (fbgm / "putative_BGC.csv").symlink_to("/nonexistent/old-tree/putative_BGC.csv")

        with urllib.request.urlopen(f"{base_url}/api/results/download?sample=S2") as resp:
            assert resp.status == 200
            assert resp.headers["Content-Type"] == "application/zip"
            with zipfile.ZipFile(io.BytesIO(resp.read())) as zf:
                names = set(zf.namelist())
                assert zf.testzip() is None
                assert zf.read("S2/fbgm/putative_BGC_detail/BGC_1.txt") == b"detail\n"
                notice = zf.read("S2/MISSING.txt").decode("utf-8")
        assert {
            "S2/fbgm/ok.txt",
            "S2/fbgm/prediction_result/1790000000/putative_BGC.csv",
            "S2/fbgm/prediction_result/1790000000/putative_BGC_detail/BGC_1.txt",
            "S2/fbgm/putative_BGC_detail/BGC_1.txt",
            "S2/MISSING.txt",
        } <= names
        assert "S2/fbgm/putative_BGC.csv" not in names
        assert "fbgm/putative_BGC.csv -> /nonexistent/old-tree/putative_BGC.csv (a link to nothing)" in notice
        assert "1 entry of results/S2" in notice

    def test_download_zip_of_an_intact_tree_has_no_notice(self, server):
        base_url, _, _, results_dir = server
        (results_dir / "S3").mkdir()
        (results_dir / "S3" / "a.txt").write_text("a\n", encoding="utf-8")
        with urllib.request.urlopen(f"{base_url}/api/results/download?sample=S3") as resp:
            with zipfile.ZipFile(io.BytesIO(resp.read())) as zf:
                assert zf.namelist() == ["S3/a.txt"]

    def test_download_zip_carries_the_chemical_structure_outputs_including_the_routes_table(self, server):
        """T235: the results ZIP archives every file of the sample, so `chemical_structure/structure_routes.tsv` (a file the Chemical Structure
        run wrote beside its report, with no list anywhere naming it) is in it, byte for byte."""
        from funsuite_bgc_np.structure_routing import ROUTES_TSV_NAME

        base_url, _, _, results_dir = server
        structures = results_dir / "S4" / "chemical_structure"
        structures.mkdir(parents=True)
        for name in ("chemical_structure.json", "stachelhaus_nn_predictions.tsv", ROUTES_TSV_NAME):
            (structures / name).write_bytes(f"{name}\n".encode())
        with urllib.request.urlopen(f"{base_url}/api/results/download?sample=S4") as resp:
            with zipfile.ZipFile(io.BytesIO(resp.read())) as zf:
                assert f"S4/chemical_structure/{ROUTES_TSV_NAME}" in zf.namelist()
                assert zf.read(f"S4/chemical_structure/{ROUTES_TSV_NAME}") == b"structure_routes.tsv\n"
                assert {f"S4/chemical_structure/{n}" for n in ("chemical_structure.json", "stachelhaus_nn_predictions.tsv")} <= set(zf.namelist())

    def test_download_zip_carries_the_bgc_annotate_outputs(self, server):
        """T266: a web job writes BGC Annotate's report, evidence tables, tools' own files and cache under
        `bgc_annotate/`; the results ZIP archives every file of the sample, so all of them are in it, byte for byte."""
        base_url, _, _, results_dir = server
        annotate = results_dir / "S5" / "bgc_annotate"
        files = ("bgc_annotate.json", "evidence/dbcan.tsv", "raw/dbcan/chunk/out.txt", "cache/dbcan/manifest.json")
        for name in files:
            (annotate / name).parent.mkdir(parents=True, exist_ok=True)
            (annotate / name).write_bytes(f"{name}\n".encode())
        with urllib.request.urlopen(f"{base_url}/api/results/download?sample=S5") as resp:
            with zipfile.ZipFile(io.BytesIO(resp.read())) as zf:
                for name in files:
                    assert zf.read(f"S5/bgc_annotate/{name}") == f"{name}\n".encode()

    def test_upload_rejects_json(self, server):
        base_url, _, _, _ = server
        boundary = "----WebKitFormBoundaryTest123"
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="invalid_sample.json"\r\n'
            f"Content-Type: application/json\r\n\r\n"
            f'{{"test": "data"}}\r\n'
            f"--{boundary}--\r\n"
        ).encode("utf-8")

        req = urllib.request.Request(
            f"{base_url}/api/upload",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req)
        assert exc_info.value.code == 400
        err_data = json.loads(exc_info.value.read().decode("utf-8"))
        assert "Invalid file format" in err_data["error"]
        assert ".gbk" in err_data["error"]

    def test_upload_accepts_genbank(self, server):
        base_url, upload_dir, _, _ = server
        boundary = "----WebKitFormBoundaryTest456"
        gbk_content = b"LOCUS       test_locus 100 bp DNA linear BCT 01-JAN-2026\n//\n"
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="Aspergillus_niger.gbk"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8") + gbk_content + f"\r\n--{boundary}--\r\n".encode("utf-8")

        req = urllib.request.Request(
            f"{base_url}/api/upload",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["success"] is True
            assert data["sample_name"] == "Aspergillus_niger"
            assert data["detected_format"] == "GenBank"
            assert "Aspergillus_niger.gbk" in data["files"]

    def test_upload_strips_sequence_suffix_and_sets_clean_sample_name(self, server):
        base_url, upload_dir, _, _ = server
        boundary = "----WebKitFormBoundaryTestSeq789"
        gbk_content = b"LOCUS       test_locus 100 bp DNA linear BCT 01-JAN-2026\n//\n"
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="NC_007194.1_sequence.gbk"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8") + gbk_content + f"\r\n--{boundary}--\r\n".encode("utf-8")

        req = urllib.request.Request(
            f"{base_url}/api/upload",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["success"] is True
            # Ensures NC_007194.1_sequence.gbk automatically resolves to clean sample NC_007194.1
            assert data["sample_name"] == "NC_007194.1"

    def test_pipeline_status_and_logs(self, server):
        base_url, _, jm, _ = server
        jm.create_job("job-live", "TestLive", "/in", "/out")
        jm.start_job("job-live")
        jm.append_log("job-live", "BGC Mining started")

        with urllib.request.urlopen(f"{base_url}/api/pipeline/status?job_id=job-live") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["status"] == "running"
            assert data["job"]["id"] == "job-live"
            assert data["job"]["pipeline_layout"] == 5

        with urllib.request.urlopen(f"{base_url}/api/pipeline/logs?job_id=job-live&offset=0") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert any("BGC Mining started" in l for l in data["lines"])

    def test_pipeline_tools_endpoint_is_the_list_every_job_is_built_from(self, server):
        """T122: the progress page shows its cards before a job exists from this list, so it can not
        drift from the cards a job has (it used to keep its own, with file names no code wrote)."""
        base_url, _, jm, _ = server
        with urllib.request.urlopen(f"{base_url}/api/pipeline/tools") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
        job = jm.create_job("job-cat", "S", "/in", "/out")
        sent = job.to_dict()["tools"]
        # The same cards, in the same order, with the same names and stages.
        assert [(t["id"], t["name"], t["stage"]) for t in data["tools"]] == [(t["id"], t["name"], t["stage"]) for t in sent]
        ids = {t["id"] for t in data["tools"]}
        assert {"npclassifier", "classyfire", "chamois", "deeppk", "stachelhaus_nn"} <= ids
        assert next(t for t in data["tools"] if t["id"] == "ripp")["name"] == "Fungal RiPP Hunter (FunSuite heuristic)"
        assert {t["id"] for t in data["tools"] if t.get("optIn")} == {"chamois", "deeppk", "gene_prediction", "host_models"}
        # Six stages, one per step, from the one step map (T253, `pipeline_steps.STEPS`): the kebab id, the number as the order and the
        # badge, the title, what each waits for, and what it runs without a card. Opt-in Gene Prediction (T546, T553) is the first and
        # the only `optIn` one; BGC Mining waits for it in the web's catalogue (the page drops that edge for a job that did not request Gene Prediction).
        assert data["pipeline_layout"] == 5 and "steps" not in data
        assert [(s["id"], s["order"], s["badge"], s["title"], s["after"]) for s in data["stages"]] == [
            (step.kebab, step.number, f"Step {step.number}", step.title, [pipeline_step(a).kebab for a in step.after] or ([] if step.id != "bgc_mining" else ["gene-prediction"]))
            for step in STEPS
        ]
        assert [s["id"] for s in data["stages"] if s["optIn"]] == ["gene-prediction"]
        # BGC Annotate and Chemical Structure wait for BGC Mining only: they run side by side (§5).
        after = {s["id"]: s["after"] for s in data["stages"]}
        assert after["bgc-annotate"] == after["chemical-structure"] == ["bgc-mining"]
        # Every card belongs to a stage, and every stage has a card: a web job runs the five steps (BGC Annotate since T266).
        assert {t["stage"] for t in data["tools"]} == {s["id"] for s in data["stages"]}
        assert [t["id"] for t in data["tools"] if t["stage"] == "bgc-annotate"] == ["bgc_annotate"]
        also = {s["id"]: s["alsoRuns"] for s in data["stages"]}
        assert also["chemical-classification"] == ["MIBiG-hit class", "FunSuite rule class"]
        # BGC Mining runs nothing without a card: the MIBiG DIAMOND search it used to list has one (T168),
        # so the page lists it once, from the cards, and a new card needs no web list.
        assert also["bgc-mining"] == [] and also["bgc-annotate"] == []
        assert "mibig_blast" in ids

    def test_pipeline_tools_endpoint_answers_get_only(self, server):
        base_url, _, _, _ = server
        status, data = _request(f"{base_url}/api/pipeline/tools", payload={})
        assert status == 404 and "Endpoint not found" in data["error"]

    def test_pipeline_start_endpoint(self, server, tmp_path, monkeypatch):
        base_url, upload_dir, jm, results_dir = server
        staged_dir = upload_dir / "staged_sample"
        staged_dir.mkdir(parents=True)
        (staged_dir / "sample.gbk").write_text("dummy")

        launched_kwargs = {}
        def mock_launch(**kwargs):
            launched_kwargs.update(kwargs)
            return "job-test-123"

        monkeypatch.setattr("funsuite_bgc_np.server.app.launch_pipeline_async", mock_launch)

        payload = {
            "sample_name": "SampleStartTest",
            "input_folder": str(staged_dir),
            "tools": "antismash,starfish",
            "cpus": 4,
        }
        req = urllib.request.Request(
            f"{base_url}/api/pipeline/start",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["success"] is True
            assert data["job_id"] == "job-test-123"
            assert data["sample_name"] == "SampleStartTest"

        assert launched_kwargs["sample_name"] == "SampleStartTest"
        assert launched_kwargs["input_folder"] == staged_dir.resolve()
        assert launched_kwargs["skip_corefinder"] is True
        # BiG-SCAPE defaults to running after consensus
        assert launched_kwargs["skip_bigscape"] is False

        # Test passing bigscape in tools string: stripped from candidate tools
        payload2 = {
            "sample_name": "SampleStartTest2",
            "input_folder": str(staged_dir),
            "tools": "antismash,bigscape,starfish",
            "cpus": 2,
            "skip_bigscape": True,
        }
        req2 = urllib.request.Request(
            f"{base_url}/api/pipeline/start",
            data=json.dumps(payload2).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req2) as resp:
            assert resp.status == 200
        assert launched_kwargs["tools"] == "antismash,starfish"
        assert launched_kwargs["skip_bigscape"] is True

    def test_matplotlib_thread_safety(self):
        """Verify that matplotlib uses the headless Agg backend in background threads without NSWindow GUI errors."""
        import matplotlib
        import matplotlib.pyplot as plt

        backend_in_thread = []
        worker_error = []

        def worker():
            try:
                backend_in_thread.append(matplotlib.get_backend().lower())
                fig, ax = plt.subplots()
                ax.plot([1, 2, 3], [4, 5, 6])
                plt.close(fig)
            except Exception as e:  # kept blind on purpose: an exception in a thread does not fail pytest, so it is collected here and asserted after join()
                worker_error.append(str(e))

        t = threading.Thread(target=worker)
        t.start()
        t.join()

        assert not worker_error, f"Matplotlib thread worker crashed with: {worker_error}"
        assert backend_in_thread == ["agg"]


class TestEnrichmentAndEmptyServe:
    """Test clean empty serve initialization and Chemical Structure, Chemical Classification and Bioactivity & Properties JSON enrichment."""

    def test_write_merged_dataset_with_chemical_structure_chemical_classification_bioactivity_properties(self, tmp_path):
        sample_dir = tmp_path / "results" / "test_fungus"
        cons_dir = sample_dir / "consolidated"
        cons_dir.mkdir(parents=True)
        cons_file = cons_dir / "fungi_bgc_consolidated.json"

        # BGC Mining base data with consolidated_id
        cons_data = {
            "sample_id": "test_fungus",
            "total_consolidated_bgcs": 1,
            "bgcs": [
                {
                    "consolidated_id": "BGC_001_scaffold_1",
                    "scaffold": "scaffold_1",
                    "consensus_class": "NRPS",
                    "consensus_tier": "High",
                    "max_start": 1000,
                    "max_end": 50000,
                    "genes": [],
                    "tool_predictions": [],
                    "mobilome": {},
                }
            ],
        }
        cons_file.write_text(json.dumps(cons_data), encoding="utf-8")

        # Chemical Structure structure prediction
        struct_dir = sample_dir / "chemical_structure"
        svg_dir = struct_dir / "raichu"
        svg_dir.mkdir(parents=True)
        prod_svg = svg_dir / "BGC_001_scaffold_1_raichu_product.svg"
        prod_svg.write_text('<svg id="prod">Product SVG</svg>', encoding="utf-8")

        chemical_structure_file = struct_dir / "chemical_structure.json"
        chemical_structure_data = {
            "sample_id": "test_fungus",
            "predictions": [
                {
                    "bgc_id": "BGC_001_scaffold_1",
                    "consensus_class": "NRPS",
                    "tractability_tier": "Tier A",
                    "status": "Tier A eligible",
                    "predicted_monomer_sequence": ["D-Ala", "L-Val"],
                    "predicted_structure_smiles": "CC(=O)NC(C)C(=O)O",
                    "raichu_product_svg": str(prod_svg),
                }
            ],
        }
        chemical_structure_file.write_text(json.dumps(chemical_structure_data), encoding="utf-8")

        # Chemical Classification chemical classification
        class_dir = sample_dir / "chemical_classification"
        class_dir.mkdir(parents=True)
        chemical_classification_file = class_dir / "chemical_classification.json"
        chemical_classification_data = {
            "sample_id": "test_fungus",
            "classifications": [
                {
                    "bgc_id": "BGC_001_scaffold_1",
                    "classyfire_class": None,
                    "npclassifier_pathway": None,
                    "funsuite_rule_based_class": "NRP",
                    "method": "funsuite-heuristic:class-rule",
                    "bgc_mac_prediction": "NRP",
                }
            ],
        }
        chemical_classification_file.write_text(json.dumps(chemical_classification_data), encoding="utf-8")

        # Bioactivity & Properties bioactivity
        bio_dir = sample_dir / "bioactivity_properties"
        bio_dir.mkdir(parents=True)
        bioactivity_properties_file = bio_dir / "bioactivity_properties.json"
        bioactivity_properties_data = {
            "sample_id": "test_fungus",
            "predictions": [
                {
                    "bgc_id": "BGC_001_scaffold_1",
                    "molecular_weight": 342.1,
                    "logp": 1.25,
                    "tpsa": 65.4,
                    "qed": 0.72,
                    "lipinski_violations": 0,
                    "antibacterial_score": 0.85,
                }
            ],
        }
        bioactivity_properties_file.write_text(json.dumps(bioactivity_properties_data), encoding="utf-8")

        # Execute the merge: the dataset goes to merged/, consolidated/ stays as BGC Mining wrote it (T368)
        cons_before = cons_file.read_bytes()
        enrichment = write_merged_dataset(cons_file)
        assert enrichment.failures == [] and enrichment.save_error is None
        assert cons_file.read_bytes() == cons_before
        assert merged_file(cons_file) == sample_dir / "merged" / "fungi_bgc_merged.json"

        # Verify the merge into the merged dataset
        enriched = json.loads(merged_file(cons_file).read_text(encoding="utf-8"))
        bgc = enriched["bgcs"][0]
        assert "structure_prediction" in bgc
        assert bgc["structure_prediction"]["predicted_structure_smiles"] == "CC(=O)NC(C)C(=O)O"
        assert bgc["structure_prediction"]["raichu_product_svg_content"] == '<svg id="prod">Product SVG</svg>'
        assert bgc["structure_prediction"]["raichu_svg"] == '<svg id="prod">Product SVG</svg>'

        assert "chemical_classification" in bgc
        assert bgc["chemical_classification"]["funsuite_rule_based_class"] == "NRP"
        assert bgc["chemical_classification"]["method"] == "funsuite-heuristic:class-rule"
        assert bgc["chemical_classification"]["bgc_mac_prediction"] == "NRP"
        assert bgc["chemical_classification"]["classyfire_class"] is None
        assert bgc["chemical_classification"]["npclassifier_pathway"] is None

        assert "bioactivity_properties" in bgc
        assert bgc["bioactivity_properties"]["molecular_weight"] == 342.1
        assert bgc["bioactivity_properties"]["antibacterial_score"] == 0.85

    def test_enrichment_reads_only_the_output_contract_names(self, tmp_path):
        """The names web runs wrote before T84 are not a second lookup. A finished older web run
        carries its Step 3/4 payloads in the consolidated JSON already, and they stay."""
        sample_dir = tmp_path / "results" / "old_web_run"
        cons_file = sample_dir / "consolidated" / "fungi_bgc_consolidated.json"
        cons_file.parent.mkdir(parents=True)
        embedded = {"bgc_id": "BGC_1", "molecular_weight": 146.15}
        cons_file.write_text(
            json.dumps({"sample_id": "old_web_run", "bgcs": [{"consolidated_id": "BGC_1", "bioactivity_properties": embedded}]}),
            encoding="utf-8",
        )
        for rel, key, record in (
            ("chemical_classification/step3_chemical_classifications.json", "classifications", {"bgc_id": "BGC_1", "funsuite_rule_based_class": "NRP"}),
            ("bioactivity_properties/step4_bioactivity_properties.json", "predictions", {"bgc_id": "BGC_1", "molecular_weight": 999.0}),
        ):
            legacy = sample_dir / rel
            legacy.parent.mkdir(parents=True)
            legacy.write_text(json.dumps({key: [record]}), encoding="utf-8")

        write_merged_dataset(cons_file)

        bgc = json.loads(merged_file(cons_file).read_text(encoding="utf-8"))["bgcs"][0]
        assert "chemical_classification" not in bgc
        assert bgc["bioactivity_properties"] == embedded

    def test_discover_bgcs_honors_explicit_sample_name(self, tmp_path, monkeypatch):
        """Verify discover_bgcs creates output folders under explicit sample_name when provided."""
        from funsuite_bgc_np.mining import AntiSMASHTool, discover_bgcs

        input_dir = tmp_path / "uploads" / "NC_007194.1_sequence"
        input_dir.mkdir(parents=True)
        (input_dir / "sample.gbk").write_text("LOCUS test 100 bp DNA linear\n//\n")

        results_dir = tmp_path / "results"
        results_dir.mkdir(parents=True)

        def mock_run(self_tool, genome, output_dir, **kwargs):
            out_p = Path(output_dir)
            out_p.mkdir(parents=True, exist_ok=True)
            return out_p

        monkeypatch.setattr(AntiSMASHTool, "run", mock_run)

        consolidated_calls = []
        def mock_consolidate(sample_dir, **kwargs):
            consolidated_calls.append(Path(sample_dir))
            cons_dir = Path(sample_dir) / "consolidated"
            cons_dir.mkdir(parents=True, exist_ok=True)
            (cons_dir / "fungi_bgc_consolidated.json").write_text('{"sample_id": "NC_007194.1", "bgcs": []}')

        monkeypatch.setattr("funsuite_bgc_np.consolidation.consolidate_sample", mock_consolidate)

        discover_bgcs(
            [str(input_dir)],
            output_dir=results_dir,
            tools="antismash",
            sample_name="NC_007194.1",
            consolidate=True,
        )

        assert (results_dir / "NC_007194.1").is_dir()
        assert (results_dir / "NC_007194.1" / "antismash").is_dir()
        assert not (results_dir / "NC_007194.1_sequence").exists()
        assert len(consolidated_calls) == 1
        assert consolidated_calls[0].name == "NC_007194.1"




# ------------------------------------------------------------------------------
# SMIPS and CASSIS in the launcher (T70)
# ------------------------------------------------------------------------------

IPR_ROW = "\t".join(
    ["G1", "md5", "300", "Pfam", "PF00109", "Beta-ketoacyl synthase", "10", "250", "1e-50", "T",
     "25-09-2026", "IPR014030", "Beta-ketoacyl synthase, N-terminal", "-", "-"]
)


def _multipart(filename: str, content: bytes) -> tuple[bytes, str]:
    boundary = "----FunSuiteLauncherTest"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
    return body, f"multipart/form-data; boundary={boundary}"


def _request(url: str, *, body: bytes | None = None, content_type: str | None = None, payload=None):
    """``(status, json)`` of a request; HTTP errors are returned, not raised."""
    if payload is not None:
        body, content_type = json.dumps(payload).encode("utf-8"), "application/json"
    headers = {"Content-Type": content_type} if content_type else {}
    req = urllib.request.Request(url, data=body, headers=headers, method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


class TestAnchorToolsLauncher:
    server = TestServerEndpoints.server

    @pytest.fixture
    def launched(self, monkeypatch):
        calls: list[dict] = []

        def mock_launch(**kwargs):
            calls.append(kwargs)
            return "job-t70"

        monkeypatch.setattr("funsuite_bgc_np.server.app.launch_pipeline_async", mock_launch)
        return calls

    def test_availability_endpoint_reports_the_server_checks(self, server, monkeypatch):
        base_url, _, _, _ = server
        report = {
            "cassis": {"ready": True, "errors": []},
            "bgc_annotate": {"ready": False, "errors": ["no container engine"]},
            "icsbgc": {
                "delimit_ready": False,
                "delimit_errors": ["meme not found"],
                "anchor_scan_ready": True,
                "anchor_scan_errors": [],
            },
            "deeppk": {"ready": False, "errors": ["Deep-PK cache directory is not writable"]},
            "chamois": {"ready": False, "errors": ["Required binary 'chamois' not found"]},
            "paras": {"ready": True, "errors": []},
            "cupp": {"ready": False, "errors": ["CUPP is not installed in third_party/cupp"]},
            "hitec": {"ready": True, "errors": []},
            "contp": {"ready": True, "errors": []},
        }
        monkeypatch.setattr("funsuite_bgc_np.server.app.cached_launcher_tool_availability", lambda: report)
        status, data = _request(f"{base_url}/api/tools/availability")
        assert status == 200 and data == {"tools": report}

    def test_the_interproscan_tsv_upload_route_is_gone(self, server):
        """SMIPS's uploaded TSV went with SMIPS's place in BGC Mining (decision 41, T316)."""
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        body, ctype = _multipart("proteins.fasta.tsv", (IPR_ROW + "\n").encode("utf-8"))
        status, _data = _request(f"{base_url}/api/upload/interproscan-tsv?sample=S1", body=body, content_type=ctype)
        assert status == 404
        assert not (upload_dir / ".launcher_inputs").exists()

    def test_pipeline_start_refuses_tool_locations_and_paths(self, server, launched, tmp_path):
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        for field, value in (
            ("smips_interproscan", "/opt/interproscan"),
            ("interproscan_tsv", "/etc/passwd"),
            ("cassis_meme_bin_dir", "/tmp/evil/bin"),
            ("icsbgc_meme_bin_dir", "/tmp/evil/bin"),
            ("cassis_anchors_file", "/etc/hosts"),
        ):
            payload = {"sample_name": "S1", "input_folder": str(upload_dir / "S1"), "tools": "antismash", field: value}
            status, data = _request(f"{base_url}/api/pipeline/start", payload=payload)
            assert status == 400 and field in data["error"], field
        assert launched == []

    def test_pipeline_start_forwards_the_cassis_anchor_ids(self, server, launched):
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "Renamed", "input_folder": str(upload_dir / "S1")}
        status, _ = _request(start, payload={**base, "tools": "cassis", "cassis_anchor_source": "ids",
                                             "cassis_anchors": "AFUA_6G09660, AFUA_5G02660\nAFUA_1G00010"})
        assert status == 200
        assert launched[-1]["cassis_anchors"] == ["AFUA_6G09660", "AFUA_5G02660", "AFUA_1G00010"]
        assert "cassis_anchors_from_smips" not in launched[-1] and "smips_interproscan_tsv" not in launched[-1]
        # `ids` is the source when none is named
        status, _ = _request(start, payload={**base, "tools": "antismash,cassis", "cassis_anchors": ["AFUA_6G09660"]})
        assert status == 200 and launched[-1]["cassis_anchors"] == ["AFUA_6G09660"]

    def test_pipeline_start_forwards_the_icsbgc_anchor_scan_toggle(self, server, launched):
        """T71: off unless the request sends true; only a JSON boolean; only with icsbgc."""
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1")}

        assert _request(start, payload={**base, "tools": "antismash,icsbgc"})[0] == 200
        assert launched[-1]["icsbgc_skip_cassis"] is False
        assert _request(start, payload={**base, "tools": "antismash,icsbgc", "icsbgc_skip_cassis": True})[0] == 200
        assert launched[-1]["icsbgc_skip_cassis"] is True and launched[-1]["tools"] == "antismash,icsbgc"
        assert _request(start, payload={**base, "tools": "antismash", "icsbgc_skip_cassis": True})[0] == 200
        assert launched[-1]["icsbgc_skip_cassis"] is False  # no icsbgc, nothing to skip

        count = len(launched)
        for value in ("true", 1, None, "yes"):
            status, data = _request(start, payload={**base, "tools": "icsbgc", "icsbgc_skip_cassis": value})
            assert status == 400 and "icsbgc_skip_cassis must be true or false" in data["error"], value
        assert len(launched) == count

    def test_pipeline_start_forwards_the_deeppk_box_only_as_a_json_boolean(self, server, launched):
        """T95 (decision 15): Deep-PK is off unless the request sends true; nothing else is coerced."""
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1"), "tools": "antismash"}

        assert _request(start, payload=base)[0] == 200
        assert launched[-1]["deeppk"] is False
        assert _request(start, payload={**base, "deeppk": False})[0] == 200
        assert launched[-1]["deeppk"] is False
        assert _request(start, payload={**base, "deeppk": True})[0] == 200
        assert launched[-1]["deeppk"] is True
        # The launcher sends no endpoint, cache path or credential: Deep-PK's settings are the server's.
        assert _request(start, payload={**base, "deeppk": True, "deeppk_endpoint": "http://evil.example/"})[0] == 200
        assert "deeppk_endpoint" not in launched[-1] and launched[-1]["deeppk"] is True

        count = len(launched)
        for value in ("true", 1, 0, None, "yes", [True], {}):
            status, data = _request(start, payload={**base, "deeppk": value})
            assert status == 400 and "deeppk must be true or false" in data["error"], value
        assert len(launched) == count

    def test_pipeline_start_forwards_the_chamois_box_only_as_a_json_boolean(self, server, launched):
        """T101 (decision 15): CHAMOIS is off unless the request sends true; nothing else is coerced."""
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1"), "tools": "antismash"}

        assert _request(start, payload=base)[0] == 200
        assert launched[-1]["chamois"] is False
        assert _request(start, payload={**base, "chamois": False})[0] == 200
        assert launched[-1]["chamois"] is False
        assert _request(start, payload={**base, "chamois": True})[0] == 200
        assert launched[-1]["chamois"] is True
        # The launcher sends no binary, environment or path: CHAMOIS is reached through the server's own env.
        assert _request(start, payload={**base, "chamois": True, "chamois_env": "/tmp/evil"})[0] == 200
        assert "chamois_env" not in launched[-1] and launched[-1]["chamois"] is True

        count = len(launched)
        for value in ("true", 1, 0, None, "yes", [True], {}):
            status, data = _request(start, payload={**base, "chamois": value})
            assert status == 400 and "chamois must be true or false" in data["error"], value
        assert len(launched) == count

    def test_pipeline_start_forwards_the_paras_box_only_as_a_json_boolean(self, server, launched):
        """T243, T453: PARAS is ON unless the request sends false (board decision 56); nothing else is coerced, and no model or path is
        taken from the client (the web job asks the standard model only)."""
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1"), "tools": "antismash"}

        assert _request(start, payload=base)[0] == 200
        assert launched[-1]["paras"] is True
        assert _request(start, payload={**base, "paras": False})[0] == 200
        assert launched[-1]["paras"] is False
        assert _request(start, payload={**base, "paras": True})[0] == 200
        assert launched[-1]["paras"] is True
        assert _request(start, payload={**base, "paras": True, "paras_model": "paras-all-substrates", "paras_env": "/tmp/x"})[0] == 200
        assert "paras_model" not in launched[-1] and "paras_env" not in launched[-1] and launched[-1]["paras"] is True

        count = len(launched)
        for value in ("true", 1, 0, None, "yes", [True], {}):
            status, data = _request(start, payload={**base, "paras": value})
            assert status == 400 and "paras must be true or false" in data["error"], value
        assert len(launched) == count

    def test_pipeline_start_forwards_the_cupp_option_only_as_a_json_boolean(self, server, launched):
        """T339: BGC Annotate's opt-in CUPP annotator is off unless the request sends true; nothing else is coerced, and no
        path or library is taken from the client (the server's own installation is used)."""
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1"), "tools": "antismash"}

        assert _request(start, payload=base)[0] == 200
        assert launched[-1]["cupp"] is False
        assert _request(start, payload={**base, "cupp": True, "cupp_dir": "/tmp/x"})[0] == 200
        assert launched[-1]["cupp"] is True and "cupp_dir" not in launched[-1]

        count = len(launched)
        for value in ("true", 1, 0, None, "yes", [True], {}):
            status, data = _request(start, payload={**base, "cupp": value})
            assert status == 400 and "cupp must be true or false" in data["error"], value
        assert len(launched) == count

    def test_pipeline_start_forwards_the_structure_search_options_only_as_json(self, server, launched):
        """T287 split (b): BGC Annotate's opt-in structure search is off unless the request sends true, its scope is the JSON string 'all' or 'dark' and means something
        only with the box; nothing else is coerced, and no path, database or setting is taken from the client."""
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1"), "tools": "antismash"}

        assert _request(start, payload=base)[0] == 200
        assert launched[-1]["structure_search"] is False and launched[-1]["structure_search_scope"] == "all"
        assert _request(start, payload={**base, "structure_search": True, "baktfold_dir": "/tmp/x", "structure_search_settings": {"min_bits": 1}})[0] == 200
        assert launched[-1]["structure_search"] is True and launched[-1]["structure_search_scope"] == "all"
        assert "baktfold_dir" not in launched[-1] and "structure_search_settings" not in launched[-1]
        assert _request(start, payload={**base, "structure_search": True, "structure_search_scope": "dark"})[0] == 200
        assert launched[-1]["structure_search"] is True and launched[-1]["structure_search_scope"] == "dark"

        count = len(launched)
        for value in ("true", 1, 0, None, "yes", [True], {}):
            status, data = _request(start, payload={**base, "structure_search": value})
            assert status == 400 and "structure_search must be true or false" in data["error"], value
        for value in ("everything", "", "DARK", 1, None, ["dark"]):
            status, data = _request(start, payload={**base, "structure_search": True, "structure_search_scope": value})
            assert status == 400 and "structure_search_scope" in data["error"], value
        status, data = _request(start, payload={**base, "structure_search_scope": "dark"})  # a scope without the box
        assert status == 400 and "send structure_search: true" in data["error"]
        assert len(launched) == count

    def test_pipeline_start_forwards_the_eggnog_sensitive_option_only_as_a_json_boolean(self, server, launched):
        """T594: eggNOG-mapper's opt-in sensitive search is off unless the request sends true; nothing else is coerced, and no
        database or path is taken from the client (the search is always of the Fungi-only database)."""
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1"), "tools": "antismash"}

        assert _request(start, payload=base)[0] == 200
        assert launched[-1]["eggnog_sensitive"] is False
        assert _request(start, payload={**base, "eggnog_sensitive": True, "eggnog_db": "/tmp/whole.dmnd"})[0] == 200
        assert launched[-1]["eggnog_sensitive"] is True and "eggnog_db" not in launched[-1]

        count = len(launched)
        for value in ("true", 1, 0, None, "yes", [True], {}):
            status, data = _request(start, payload={**base, "eggnog_sensitive": value})
            assert status == 400 and "eggnog_sensitive must be true or false" in data["error"], value
        assert len(launched) == count

    def test_pipeline_start_forwards_the_hitec_option_only_as_a_json_boolean(self, server, launched):
        """T471: BGC Annotate's default-on HIT-EC annotator stays on unless the request sends false; nothing else is coerced, and
        no path or environment is taken from the client (the server's own installation is used)."""
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1"), "tools": "antismash"}

        assert _request(start, payload=base)[0] == 200
        assert launched[-1]["hitec"] is True
        assert _request(start, payload={**base, "hitec": False, "hitec_dir": "/tmp/x"})[0] == 200
        assert launched[-1]["hitec"] is False and "hitec_dir" not in launched[-1]

        count = len(launched)
        for value in ("false", 1, 0, None, "no", [False], {}):
            status, data = _request(start, payload={**base, "hitec": value})
            assert status == 400 and "hitec must be true or false" in data["error"], value
        assert len(launched) == count

    def test_pipeline_start_forwards_the_contp_option_only_as_a_json_boolean(self, server, launched):
        """T540: BGC Annotate's default-on ConTP annotator (a non-commercial licence) stays on unless the request sends false; nothing else
        is coerced, and no path or environment is taken from the client."""
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1"), "tools": "antismash"}

        assert _request(start, payload=base)[0] == 200
        assert launched[-1]["contp"] is True and launched[-1]["hitec"] is True
        assert _request(start, payload={**base, "contp": False, "contp_dir": "/tmp/x"})[0] == 200
        assert launched[-1]["contp"] is False and launched[-1]["hitec"] is True and "contp_dir" not in launched[-1]

        count = len(launched)
        for value in ("false", 1, 0, None, "no", [False], {}):
            status, data = _request(start, payload={**base, "contp": value})
            assert status == 400 and "contp must be true or false" in data["error"], value
        assert len(launched) == count

    def test_pipeline_start_forwards_the_deeptmhmm2_option_only_as_a_json_boolean(self, server, launched):
        """T655: DeepTMHMM2 in BGC Annotate's InterProScan run stays on unless the request sends false (a batch script sends
        ``{"deeptmhmm2": false}``); nothing else is coerced, and no member list, image or path is taken from the client."""
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1"), "tools": "antismash"}

        assert _request(start, payload=base)[0] == 200
        assert launched[-1]["deeptmhmm2"] is True
        assert _request(start, payload={**base, "deeptmhmm2": True})[0] == 200 and launched[-1]["deeptmhmm2"] is True
        assert _request(start, payload={**base, "deeptmhmm2": False, "deeptmhmm2_applications": "Pfam"})[0] == 200
        assert launched[-1]["deeptmhmm2"] is False and "deeptmhmm2_applications" not in launched[-1]
        assert launched[-1]["hitec"] is True and launched[-1]["contp"] is True  # the other switches are as they were

        count = len(launched)
        for value in ("false", 1, 0, None, "no", [False], {}):
            status, data = _request(start, payload={**base, "deeptmhmm2": value})
            assert status == 400 and "deeptmhmm2 must be true or false" in data["error"], value
        assert len(launched) == count

    def test_pipeline_start_forwards_the_host_context_only_as_one_of_its_four_strings(self, server, launched):
        """T677 D2 (decision 79): ``host_context`` is ``unknown`` unless the request names ``plant``, ``animal`` or ``both``; a boolean, a number,
        another spelling or a list is refused (HTTP 400, nothing launched), never coerced, and the other switches are as they were."""
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1"), "tools": "antismash"}

        assert _request(start, payload=base)[0] == 200
        assert launched[-1]["host_context"] == "unknown" and launched[-1]["deeptmhmm2"] is True
        for value in ("plant", "animal", "both", "unknown"):
            assert _request(start, payload={**base, "host_context": value})[0] == 200 and launched[-1]["host_context"] == value
        assert launched[-1]["hitec"] is True and launched[-1]["contp"] is True

        count = len(launched)
        for value in ("Plant", "plants", "", "mars", True, False, 1, 0, None, ["plant"], {}):
            status, data = _request(start, payload={**base, "host_context": value})
            assert status == 400 and "host_context must be one of unknown, plant, animal, both" in data["error"], value
        assert len(launched) == count

    def test_pipeline_start_refuses_smips_interproscan_and_cassis_without_anchors(self, server, launched):
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1")}
        refusals = [
            # SMIPS and InterProScan run in every job's BGC Annotate on the BGC proteins (decision 41, T316)
            ({"tools": "antismash,smips"}, "no longer run in BGC Mining: every job's BGC Annotate runs InterProScan"),
            ({"tools": "interproscan,antismash"}, "no longer run in BGC Mining: every job's BGC Annotate runs InterProScan"),
            ({"tools": ["smips"]}, "no longer run in BGC Mining: every job's BGC Annotate runs InterProScan"),
            ({"tools": "cassis"}, "at least one anchor"),
            ({"tools": "cassis", "cassis_anchor_source": "smips"}, "SMIPS lists no anchor in BGC Mining"),
            ({"tools": "cassis", "cassis_anchor_source": "ids", "cassis_anchors": ""}, "at least one anchor"),
            ({"tools": "cassis", "cassis_anchor_source": "ids", "cassis_anchors": ["bad__id"]}, "rejected by cassis.pl"),
        ]
        for extra, message in refusals:
            status, data = _request(start, payload={**base, **extra})
            assert status == 400 and message in data["error"], (extra, data)
        assert launched == []


def test_cassis_has_a_card_and_smips_and_interproscan_none() -> None:
    """Decision 41 (T316): SMIPS and InterProScan run inside BGC Annotate's runner, whose card says what they did."""
    from funsuite_bgc_np.server.pipeline_runner import JobPipelineReporter

    reporter = JobPipelineReporter.__new__(JobPipelineReporter)
    assert reporter._map_tool_id("CASSIS (S1)") == "cassis"
    assert reporter._map_tool_id("SMIPS (S1)") is None
    assert reporter._map_tool_id("InterProScan (S1)") is None
    job = JobManager().create_job("j", "S1", "/in", "/out")
    assert "cassis" in job.tools and not {"smips", "interproscan"} & set(job.tools)
    # Opt-in Gene Prediction's cards come first, as the step does (T553); BGC Mining's engines follow.
    assert list(job.tools)[:3] == ["gene_prediction", "host_models", "antismash"]


def test_chemical_structure_log_names_reach_the_matcher_card_never_a_maspr_one() -> None:
    """The Stachelhaus-NN matcher has its own card (T68); upstream MASPR has none, so a MASPR
    name is credited to no card, neither the matcher's nor RAIChU's."""
    from funsuite_bgc_np.server.pipeline_runner import JobPipelineReporter

    reporter = JobPipelineReporter.__new__(JobPipelineReporter)
    assert reporter._map_tool_id("Stachelhaus-NN matcher") == "stachelhaus_nn"
    assert reporter._map_tool_id("Structure Prediction (funsuite chemical-structure)") == "raichu"
    assert reporter._map_tool_id("MASPR (upstream maspr_server.py)") is None
    job = JobManager().create_job("j", "S1", "/in", "/out")
    assert "stachelhaus_nn" in job.tools and "maspr" not in job.tools
    assert job.tools["stachelhaus_nn"].name.startswith("Stachelhaus-NN")


def test_launcher_availability_comes_from_the_preflight_checks(monkeypatch) -> None:
    from funsuite_bgc_np.server import pipeline_runner

    health = {
        "cassis": {"ready": False, "errors": ["perl modules missing"]},
        "interproscan": {"ready": False, "errors": ["InterProScan not installed"]},
        "smips": {"ready": False, "errors": ["smips.pl does not compile", "InterProScan not installed"]},
        "icsbgc": {"ready": False, "errors": ["CASSIS boundary calling: meme not found"]},
        "deeppk": {"ready": False, "errors": ["Deep-PK cache directory /ro is not writable"]},
        "chamois": {"ready": False, "errors": ["chamois: env FUNSUITE_CHAMOIS_ENV names a missing prefix"]},
        "paras": {"ready": False, "errors": ["PARAS file missing or truncated: model.paras.gz"]},
        "cupp": {"ready": False, "errors": ["CUPP is not installed in third_party/cupp. Run 'funsuite setup --tools cupp'."]},
        "hitec": {"ready": False, "errors": ["HIT-EC checkpoint missing or truncated: model.ckpt. Run 'funsuite setup --tools hitec'."]},
        "contp": {"ready": False, "errors": ["ConTP file missing or changed: x. Run 'funsuite setup --tools contp'."]},
        "baktfold": {"ready": False, "errors": ["Baktfold database missing. Run 'funsuite setup --tools baktfold'."]},
        "baktfold_labels": {"ready": False, "errors": ["The Baktfold label tables are not built. Run 'funsuite setup --tools baktfold_labels'."]},
        "geneml": {"ready": False, "errors": ["geneML helper environment not configured"]},
        "tiberius": {"ready": True, "errors": []},
        "minimap2": {"ready": False, "errors": ["The minimap2 environment is not configured"]},
    }
    # T559: every setup tool of every Gene Prediction strategy is checked (the launcher blocks a start the pre-flight would refuse); a tool not listed above is ready
    from funsuite_bgc_np.gene_prediction import STRATEGY_TOOLS

    for tool in dict.fromkeys(tool for tools in STRATEGY_TOOLS.values() for tool in tools):
        health.setdefault(tool, {"ready": True, "errors": []})
    asked: list[str] = []
    scan_only: list[bool] = []
    # T655: InterProScan is also checked for the run that leaves DeepTMHMM2 out (`deeptmhmm2=False`), which here is ready (its member's image is what is missing)
    without_deeptmhmm2 = {**health, "interproscan": {"ready": True, "errors": []}}
    monkeypatch.setattr(
        pipeline_runner,
        "check_tool_health",
        lambda tool, **options: asked.append(tool) or (without_deeptmhmm2 if options.get("deeptmhmm2") is False else health)[tool],
    )
    monkeypatch.setattr(
        pipeline_runner, "verify_icsbgc_dependencies", lambda skip_cassis: scan_only.append(skip_cassis) or []
    )
    assert pipeline_runner.launcher_tool_availability() == {
        "cassis": {"ready": False, "errors": ["perl modules missing"]},
        # BGC Annotate's InterProScan and SMIPS on the BGC proteins (decision 41, T316): both checks, each error once
        "bgc_annotate": {"ready": False, "errors": ["InterProScan not installed", "smips.pl does not compile"]},
        # the same run without DeepTMHMM2 (T655: the launcher's box unticked): InterProScan ready, SMIPS's own errors (it reads InterProScan's five members) as they are
        "bgc_annotate_without_deeptmhmm2": {"ready": False, "errors": ["smips.pl does not compile", "InterProScan not installed"]},
        # icsbgc's two modes: its full gate (with the CASSIS stack) and the anchor scan alone (T71).
        "icsbgc": {
            "delimit_ready": False,
            "delimit_errors": ["CASSIS boundary calling: meme not found"],
            "anchor_scan_ready": True,
            "anchor_scan_errors": [],
        },
        # Deep-PK (T95): the offline health check only (settings, cache directory, rdkit).
        "deeppk": {"ready": False, "errors": ["Deep-PK cache directory /ro is not writable"]},
        # CHAMOIS (T101): the local health check (binary, packages, bundled model); nothing is sent anywhere.
        "chamois": {"ready": False, "errors": ["chamois: env FUNSUITE_CHAMOIS_ENV names a missing prefix"]},
        # PARAS (T243): its local pre-flight (helper env, programs, packages, the pinned model files); no model is loaded.
        "paras": {"ready": False, "errors": ["PARAS file missing or truncated: model.paras.gz"]},
        # CUPP (T394, BGC Annotate's opt-in annotator): its installation and this platform's binary, the pre-flight's own check.
        "cupp": {"ready": False, "errors": ["CUPP is not installed in third_party/cupp. Run 'funsuite setup --tools cupp'."]},
        # The structure search (T287 split (b), BGC Annotate's opt-in annotator): Baktfold's database and the label tables of its hits, each error once, both the pre-flight's own check.
        "structure_search": {
            "ready": False,
            "errors": ["Baktfold database missing. Run 'funsuite setup --tools baktfold'.", "The Baktfold label tables are not built. Run 'funsuite setup --tools baktfold_labels'."],
        },
        # HIT-EC (T471, BGC Annotate's default-on EC predictor): its checkpoint, code and helper environment, the pre-flight's own check.
        "hitec": {"ready": False, "errors": ["HIT-EC checkpoint missing or truncated: model.ckpt. Run 'funsuite setup --tools hitec'."]},
        # ConTP (T540, BGC Annotate's default-on transporter annotator): its files, ESM-2 650M and helper environment, the pre-flight's own check.
        "contp": {"ready": False, "errors": ["ConTP file missing or changed: x. Run 'funsuite setup --tools contp'."]},
        # Opt-in Gene Prediction (T553, T559, T566): every setup tool of every strategy (the predictors, MetaEuk, miniprot, the evidence, the taxonomy of the related-species projection, TSEBRA, EVidenceModeler), and minimap2 for the host-genome models.
        "gene_prediction": {
            "geneml": {"ready": False, "errors": ["geneML helper environment not configured"]},
            "tiberius": {"ready": True, "errors": []},
            **{tool: {"ready": True, "errors": []} for tool in ("vipsania", "helixer", "annevo", "metaeuk", "gene_evidence", "miniprot", "orthodb_pezizomycotina", "taxdump", "pfam", "tsebra", "evm")},
            "minimap2": {"ready": False, "errors": ["The minimap2 environment is not configured"]},
        },
    }
    assert scan_only == [True]
    assert {"deeppk", "chamois", "paras", "cupp", "baktfold", "baktfold_labels", "hitec", "contp", "interproscan", "smips", "geneml", "tiberius", "minimap2", "tsebra", "evm", "metaeuk", "miniprot"} <= set(asked)
    health["interproscan"] = {"ready": True, "errors": []}
    health["smips"] = {"ready": True, "errors": []}
    assert pipeline_runner.launcher_tool_availability()["bgc_annotate"] == {"ready": True, "errors": []}


class TestLauncherAvailabilityCache:
    """``GET /api/tools/availability`` reuses one run of the pre-flight checks for 30 s (T140)."""

    server = TestServerEndpoints.server

    @pytest.fixture
    def runs(self, monkeypatch):
        """A fake clock and a counting ``launcher_tool_availability``, with an empty cache."""
        from types import SimpleNamespace

        from funsuite_bgc_np.server import pipeline_runner

        clock = {"now": 1000.0}
        calls: list[int] = []
        monkeypatch.setattr(pipeline_runner, "time", SimpleNamespace(monotonic=lambda: clock["now"]))
        monkeypatch.setattr(pipeline_runner, "_availability_cache", None)

        def fake() -> dict:
            calls.append(1)
            return {"cassis": {"ready": len(calls) % 2 == 1, "errors": []}}

        monkeypatch.setattr(pipeline_runner, "launcher_tool_availability", fake)
        return pipeline_runner, clock, calls

    def test_a_second_ask_within_the_window_runs_no_check(self, runs):
        pipeline_runner, clock, calls = runs
        first = pipeline_runner.cached_launcher_tool_availability()
        clock["now"] += pipeline_runner.AVAILABILITY_MAX_AGE_SECONDS - 0.1
        assert pipeline_runner.cached_launcher_tool_availability() == first
        assert len(calls) == 1

    def test_an_older_answer_is_asked_again(self, runs):
        pipeline_runner, clock, calls = runs
        first = pipeline_runner.cached_launcher_tool_availability()
        clock["now"] += pipeline_runner.AVAILABILITY_MAX_AGE_SECONDS
        second = pipeline_runner.cached_launcher_tool_availability()
        assert len(calls) == 2
        assert (first, second) == (
            {"cassis": {"ready": True, "errors": []}},
            {"cassis": {"ready": False, "errors": []}},
        ), "the second run's answer replaces the first, never a stale copy"

    def test_a_failed_run_is_not_cached(self, runs, monkeypatch):
        pipeline_runner, _, calls = runs

        def boom() -> dict:
            calls.append(1)
            raise RuntimeError("probe failed")

        monkeypatch.setattr(pipeline_runner, "launcher_tool_availability", boom)
        for _ in range(2):
            with pytest.raises(RuntimeError, match="probe failed"):
                pipeline_runner.cached_launcher_tool_availability()
        assert len(calls) == 2

    def test_concurrent_requests_share_one_run(self, runs, monkeypatch):
        pipeline_runner, _, calls = runs
        started = threading.Event()
        release = threading.Event()

        def slow() -> dict:
            calls.append(1)
            started.set()
            assert release.wait(5)
            return {"cassis": {"ready": True, "errors": []}}

        monkeypatch.setattr(pipeline_runner, "launcher_tool_availability", slow)
        answers: list[dict] = []
        threads = [
            threading.Thread(target=lambda: answers.append(pipeline_runner.cached_launcher_tool_availability()))
            for _ in range(4)
        ]
        threads[0].start()
        assert started.wait(5)
        for thread in threads[1:]:
            thread.start()
        release.set()
        for thread in threads:
            thread.join(5)
        assert len(calls) == 1
        assert answers == [{"cassis": {"ready": True, "errors": []}}] * 4

    def test_the_endpoint_answers_with_the_cached_report_unchanged(self, server, runs):
        base_url, _, _, _ = server
        _, _, calls = runs
        status, first = _request(f"{base_url}/api/tools/availability")
        status2, second = _request(f"{base_url}/api/tools/availability")
        assert (status, status2) == (200, 200)
        assert first == second == {"tools": {"cassis": {"ready": True, "errors": []}}}
        assert len(calls) == 1


class TestWorkerAnchorTools:
    """The web runner's BGC Mining pre-flight and forwarding for SMIPS and CASSIS (T70)."""

    @pytest.fixture
    def worker(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.server import pipeline_runner

        record: dict = {"preflight": [], "prepare_icsbgc": [], "discover": []}
        # BGC Mining's gate only (BGC Annotate's follows it: its tools are its annotators', T316's InterProScan and SMIPS).
        monkeypatch.setattr(
            pipeline_runner,
            "_preflight",
            lambda jm, jid, rep, step, tools: record["preflight"].append(list(tools)) if step == "bgc_mining" else None,
        )
        monkeypatch.setattr(pipeline_runner, "prepare_icsbgc", lambda **kw: record["prepare_icsbgc"].append(kw))

        def fake_discover(genomes, **kwargs):
            record["discover"].append(kwargs)
            # T104: every option the runner passes is one a BGC Mining tool or the consolidation takes.
            from funsuite_bgc_np import mining

            options = inspect.signature(mining.discover_bgcs).bind(genomes, **kwargs).arguments
            mining.register_bgc_mining_tools()
            mining.check_bgc_mining_options(options.get("kwargs", {}))
            raise RuntimeError("stopped after the BGC Mining dispatch")

        monkeypatch.setattr(pipeline_runner, "discover_bgcs", fake_discover)
        jm = JobManager()

        def run(job_id: str, **kwargs):
            # The reporter makes logs/run-<second>-<pid>/ in the sample's directory (T129): a second job of
            # S1 in the same second would share the name, so each job logs in a directory of its own.
            (tmp_path / job_id).mkdir()
            monkeypatch.setenv("FUNSUITE_LOG_DIR", str(tmp_path / job_id))
            jm.create_job(job_id, "S1", str(tmp_path), str(tmp_path / "results"))
            pipeline_runner.run_pipeline_worker(
                job_id, "S1", tmp_path, tmp_path / "results", skip_bigscape=True, skip_mibig_blast=True,
                job_manager=jm, **{"paras": False, **kwargs},  # PARAS is on by default (T453): these jobs are about the mining tools
            )
            return jm.get_job(job_id)

        return run, record

    def test_smips_and_interproscan_are_no_mining_tools_of_a_job(self, worker):
        """Decision 41 (T316): the runner drops them from BGC Mining (the server refuses them before a job exists)."""
        run, record = worker
        run("j2", tools="antismash,interproscan,smips")
        assert record["preflight"] == [["antismash", "consolidate"]]
        assert record["discover"][0]["tools"] == "antismash"

    def test_cassis_without_anchors_fails_before_any_tool_runs(self, worker):
        run, record = worker
        job = run("j3", tools="cassis")
        assert job.status == "failed" and "CASSIS needs anchor genes" in job.error_message
        assert record["discover"] == []
        job = run("j5", tools="cassis", cassis_anchors=["AFUA_6G09660"])
        assert record["discover"][0]["cassis_anchors"] == ["AFUA_6G09660"]

    def test_icsbgc_keeps_the_cassis_stack_in_its_gate_unless_asked(self, worker):
        """T71: like `funsuite bgc-mining`, icsbgc is gated with cassis.pl unless the toggle is on."""
        run, record = worker
        run("j6", tools="antismash,icsbgc")
        assert record["preflight"] == [["antismash", "icsbgc", "consolidate"]]
        assert record["prepare_icsbgc"] == []
        assert record["discover"][0]["icsbgc_skip_cassis"] is False

        job = run("j7", tools="antismash,icsbgc", icsbgc_skip_cassis=True)
        assert record["preflight"][-1] == ["antismash", "consolidate"]
        assert [kw["skip_cassis"] for kw in record["prepare_icsbgc"]] == [True]
        assert record["discover"][-1]["icsbgc_skip_cassis"] is True
        assert any("icsBGC anchor scan only (cassis.pl not run)" in line for line in job.logs)

    def test_icsbgc_fails_the_preflight_without_the_cassis_stack(self, worker, monkeypatch):
        from funsuite_bgc_np.server import pipeline_runner

        run, record = worker
        checked: list[str] = []

        def ensure(tool, reporter=None, auto_download=False):
            checked.append(tool)
            if tool == "icsbgc":
                raise RuntimeError("Tool 'icsbgc' failed pre-flight verification: meme not found")

        monkeypatch.setattr(pipeline_runner, "_preflight", REAL_PREFLIGHT)
        monkeypatch.setattr(pipeline_runner, "ensure_tool_ready", ensure)
        job = run("j8", tools="icsbgc")
        assert job.status == "failed" and "meme not found" in job.error_message
        assert record["discover"] == []  # no silent anchor-only run

        checked.clear()
        run("j9", tools="icsbgc", icsbgc_skip_cassis=True)
        assert "icsbgc" not in checked and record["discover"][-1]["icsbgc_skip_cassis"] is True


# ------------------------------------------------------------------------------
# Web server security (T61)
# ------------------------------------------------------------------------------

GBK = b"LOCUS       test_locus 100 bp DNA linear BCT 01-JAN-2026\n//\n"


def _send(url: str, *, body: bytes | None = None, headers: dict | None = None, method: str | None = None):
    """``(status, json or None, headers)`` of a request; HTTP errors are returned, not raised."""
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        resp = urllib.request.urlopen(req)
    except urllib.error.HTTPError as err:
        resp = err
    with resp:
        raw = resp.read()
        data = json.loads(raw) if "json" in (resp.headers.get("Content-Type") or "") else None
        return resp.getcode(), data, resp.headers


def _zip_bytes(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in members.items():
            zf.writestr(name, content)
    return buf.getvalue()


def _tar_gz_bytes(members: list[tuple[str, bytes | None, str | None]]) -> bytes:
    """``(name, content, symlink target)``: a regular file when ``content`` is given, else a link."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, content, link in members:
            info = tarfile.TarInfo(name)
            if content is None:
                info.type, info.linkname = tarfile.SYMTYPE, link
                tar.addfile(info)
            else:
                info.size = len(content)
                tar.addfile(info, io.BytesIO(content))
    return buf.getvalue()


def test_upload_file_name_keeps_only_the_last_component() -> None:
    from funsuite_bgc_np.server.app import upload_file_name

    for raw in ("x.gbk", "../x.gbk", "../../x.gbk", "/etc/x.gbk", "C:\\Users\\me\\x.gbk", "a/b\\x.gbk"):
        assert upload_file_name(raw) == "x.gbk", raw
    for raw in ("", ".", "..", "../", "a/..", "x\x00.gbk", "x\n.gbk"):
        assert upload_file_name(raw) is None, raw


def test_plain_name_rule() -> None:
    from funsuite_bgc_np.server.pipeline_runner import plain_name

    for name in ("NC_007194.1", "GCA_000001.1", "Aspergillus niger", "S1"):
        assert plain_name(name) == name
    for name in ("", ".", "..", ".hidden", ".launcher_inputs", "../x", "a/b", "a\\b", "/abs", " padded",
                 "tab\tname", "nul\x00", None, 5, ["S1"]):
        assert plain_name(name) is None, name


class TestServerSecurity:
    """Upload names, archives, run paths, request bounds and request origin (T61)."""

    server = TestServerEndpoints.server

    @pytest.fixture
    def launched(self, monkeypatch):
        calls: list[dict] = []

        def mock_launch(**kwargs):
            calls.append(kwargs)
            return "job-t61"

        monkeypatch.setattr("funsuite_bgc_np.server.app.launch_pipeline_async", mock_launch)
        return calls

    @staticmethod
    def _upload(base_url: str, filename: str, content: bytes, headers: dict | None = None):
        body, ctype = _multipart(filename, content)
        return _send(f"{base_url}/api/upload", body=body, headers={"Content-Type": ctype, **(headers or {})})

    @staticmethod
    def _start(base_url: str, payload, headers: dict | None = None):
        return _send(
            f"{base_url}/api/pipeline/start",
            body=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", **(headers or {})},
        )

    def test_traversing_and_absolute_upload_names_stay_in_the_staging_folder(self, server, tmp_path):
        base_url, upload_dir, _, _ = server
        absolute = tmp_path / "escaped.gbk"
        for name in ("../escaped.gbk", "../../escaped.gbk", "uploads/../../escaped.gbk", str(absolute)):
            status, data, _ = self._upload(base_url, name, GBK)
            assert status == 200, (name, data)
            assert (data["sample_name"], data["files"]) == ("escaped", ["escaped.gbk"]), name
            assert (upload_dir / "escaped" / "escaped.gbk").read_bytes() == GBK
        assert not absolute.exists()
        assert sorted(p.name for p in tmp_path.iterdir()) == ["dist", "results", "uploads"]
        assert sorted(p.name for p in upload_dir.iterdir()) == ["escaped"]

    def test_upload_names_without_a_usable_name_or_sample_are_refused(self, server):
        base_url, upload_dir, _, _ = server
        for name, message in (
            ("..", "Invalid upload file name"),
            ("../", "Invalid upload file name"),
            ("..gbk", "Invalid file format"),  # no extension for os.path.splitext
            ("..tar.gz", "Cannot name a sample"),  # stem '.'
            ("...tar.gz", "Cannot name a sample"),  # stem '..'
            (".launcher_inputs.gbk", "Cannot name a sample"),
        ):
            status, data, _ = self._upload(base_url, name, GBK)
            assert status == 400 and message in data["error"], (name, data)
        assert list(upload_dir.iterdir()) == []

    def test_tar_members_that_escape_are_refused_and_nothing_stays_staged(self, server, tmp_path):
        base_url, upload_dir, _, _ = server
        for members in (
            [("genome.gbk", GBK, None), ("../escaped.gbk", GBK, None)],
            [("genome.gbk", GBK, None), ("link.gbk", None, str(tmp_path / "target.gbk"))],
            [("genome.gbk", GBK, None), ("link.gbk", None, "../../target.gbk")],
        ):
            status, data, _ = self._upload(base_url, "bundle.tar.gz", _tar_gz_bytes(members))
            assert status == 400 and "Refused archive 'bundle.tar.gz'" in data["error"], (members, data)
            assert not (upload_dir / "bundle").exists()
        assert not (upload_dir / "escaped.gbk").exists() and not (tmp_path / "escaped.gbk").exists()

    def test_absolute_tar_members_are_extracted_inside_the_staging_folder(self, server, tmp_path):
        base_url, upload_dir, _, _ = server
        absolute = tmp_path / "abs_escape.gbk"
        status, data, _ = self._upload(base_url, "bundle.tgz", _tar_gz_bytes([(str(absolute), GBK, None)]))
        assert status == 200, data
        assert not absolute.exists()
        staged = [p for p in (upload_dir / "bundle").rglob("abs_escape.gbk")]
        assert len(staged) == 1 and (upload_dir / "bundle").resolve() in staged[0].resolve().parents

    def test_archives_over_the_member_or_size_bound_are_refused(self, server, monkeypatch):
        base_url, upload_dir, _, _ = server
        monkeypatch.setattr("funsuite_bgc_np.server.app.MAX_ARCHIVE_UNCOMPRESSED_BYTES", 4096)
        monkeypatch.setattr("funsuite_bgc_np.server.app.MAX_ARCHIVE_MEMBERS", 3)
        big = b"A" * 5000  # deflates to a few bytes
        for filename, archive, message in (
            ("big.zip", _zip_bytes({"genome.fasta": big}), "expands to more than 4 KiB"),
            ("big.tar.gz", _tar_gz_bytes([("genome.fasta", big, None)]), "expands to more than 4 KiB"),
            ("many.zip", _zip_bytes({f"c{i}.fasta": b">c\nACGT\n" for i in range(4)}), "more than 3 members"),
            ("many.tar.gz", _tar_gz_bytes([(f"c{i}.fasta", b">c\nACGT\n", None) for i in range(4)]),
             "more than 3 members"),
        ):
            assert len(archive) < 4096, filename
            status, data, _ = self._upload(base_url, filename, archive)
            assert status == 400 and message in data["error"], (filename, data)
        assert list(upload_dir.iterdir()) == []

        # Within the bounds, the same kind of archive is staged.
        status, data, _ = self._upload(base_url, "ok.zip", _zip_bytes({"genome.fasta": b">c\nACGT\n"}))
        assert status == 200 and "genome.fasta" in data["files"], data

    def test_request_bodies_over_the_limit_are_refused_before_reading(self, server, launched, monkeypatch):
        base_url, upload_dir, _, _ = server
        monkeypatch.setattr("funsuite_bgc_np.server.app.MAX_UPLOAD_BYTES", 100)
        status, data, _ = self._upload(base_url, "S1.gbk", GBK)
        assert status == 413 and "exceeds this server's limit of 100 bytes" in data["error"]
        assert list(upload_dir.iterdir()) == []

        (upload_dir / "S1").mkdir()
        monkeypatch.setattr("funsuite_bgc_np.server.app.MAX_JSON_BODY_BYTES", 10)
        status, data, _ = self._start(base_url, {"sample_name": "S1", "input_folder": str(upload_dir / "S1")})
        assert status == 413 and launched == []

    def test_start_refuses_an_input_folder_that_is_not_a_staged_genome(self, server, launched, tmp_path):
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1" / "sub").mkdir(parents=True)
        (upload_dir / ".launcher_inputs" / "S1").mkdir(parents=True)
        (tmp_path / "elsewhere").mkdir()
        for folder in (
            str(tmp_path / "elsewhere"),
            "../elsewhere",
            str(upload_dir),
            str(upload_dir / "S1" / "sub"),
            str(upload_dir / "S1" / ".."),
            str(upload_dir / ".launcher_inputs"),
            ".launcher_inputs",
            str(upload_dir / "missing"),
            "/",
            ["S1"],
        ):
            status, data, _ = self._start(base_url, {"sample_name": "S1", "input_folder": folder})
            assert status == 400 and "is not a staged genome" in data["error"], (folder, data)
        assert launched == []

        for folder in (str(upload_dir / "S1"), "S1"):  # a relative name resolves under the upload root
            status, data, _ = self._start(base_url, {"sample_name": "S1", "input_folder": folder})
            assert status == 200, (folder, data)
            assert launched[-1]["input_folder"] == (upload_dir / "S1").resolve()

    def test_start_refuses_a_sample_name_that_leaves_the_results_root(self, server, launched):
        base_url, upload_dir, _, results_dir = server
        (upload_dir / "S1").mkdir()
        for name in ("../evil", "/tmp/evil", "a/b", "a\\b", "..", ".", ".hidden", " padded", "line\nbreak", 5):
            status, data, _ = self._start(base_url, {"sample_name": name, "input_folder": str(upload_dir / "S1")})
            assert status == 400 and "Invalid sample_name" in data["error"], (name, data)
        assert launched == [] and list(results_dir.iterdir()) == []

    def test_cpus_must_be_positive_and_is_capped_at_the_cpu_count(self, server, launched):
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1")}
        for cpus in (0, -4, "many", True, None, [4]):
            status, data, _ = self._start(base_url, {**base, "cpus": cpus})
            assert status == 400 and "cpus must be a positive integer" in data["error"], cpus
        assert launched == []
        status, data, _ = self._start(base_url, {**base, "cpus": 10**6})
        assert status == 200 and data["cpus"] == launched[-1]["cpus"] == available_cpus()
        status, data, _ = self._start(base_url, {**base, "cpus": 1})
        assert status == 200 and launched[-1]["cpus"] == 1
        # A request that names no count runs on every CPU this server may use (T100).
        status, data, _ = self._start(base_url, base)
        assert status == 200 and data["cpus"] == launched[-1]["cpus"] == available_cpus()

    def test_cross_origin_writes_are_refused(self, server, launched):
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        payload = {"sample_name": "S1", "input_folder": str(upload_dir / "S1")}
        for origin in ("http://evil.example", "http://localhost:1", "null", f"{base_url}.evil.example"):
            status, data, _ = self._start(base_url, payload, headers={"Origin": origin})
            assert status == 403 and "Cross-origin request refused" in data["error"], origin
            status, data, _ = self._upload(base_url, "S2.gbk", GBK, headers={"Origin": origin})
            assert status == 403, origin
            status, _, _ = _send(
                f"{base_url}/api/pipeline/stop", body=b"{}",
                headers={"Content-Type": "application/json", "Origin": origin},
            )
            assert status == 403, origin
        assert launched == [] and sorted(p.name for p in upload_dir.iterdir()) == ["S1"]

        # The server's own origin, and a client that sends none (curl, scripts), are accepted.
        assert self._start(base_url, payload, headers={"Origin": base_url})[0] == 200
        assert self._start(base_url, payload)[0] == 200
        assert self._upload(base_url, "S2.gbk", GBK, headers={"Origin": base_url})[0] == 200

    def test_json_endpoints_refuse_a_body_that_is_not_application_json(self, server, launched):
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        body = json.dumps({"sample_name": "S1", "input_folder": str(upload_dir / "S1")}).encode("utf-8")
        for headers in ({"Content-Type": "text/plain"}, {"Content-Type": "application/x-www-form-urlencoded"}, {}):
            status, data, _ = _send(f"{base_url}/api/pipeline/start", body=body, headers=headers)
            assert status == 415 and "application/json" in data["error"], headers
            status, _, _ = _send(f"{base_url}/api/pipeline/stop", body=b"{}", headers=headers)
            assert status == 415, headers
        assert launched == []
        status, _, _ = _send(
            f"{base_url}/api/pipeline/start", body=body, headers={"Content-Type": "application/json; charset=utf-8"}
        )
        assert status == 200

    def test_a_loopback_server_answers_only_loopback_host_names(self, server):
        base_url, _, _, _ = server
        port = urllib.parse.urlsplit(base_url).port
        for host in (f"evil.example:{port}", f"192.168.1.10:{port}", "evil.example"):
            status, data, _ = _send(f"{base_url}/api/health", headers={"Host": host})
            assert status == 403 and "DNS rebinding" in data["error"], host
            assert _send(f"{base_url}/", headers={"Host": host})[0] == 403, host
        for host in (f"localhost:{port}", f"127.0.0.1:{port}", f"[::1]:{port}"):
            assert _send(f"{base_url}/api/health", headers={"Host": host})[0] == 200, host

    def test_no_cors_header_is_sent(self, server):
        base_url, _, _, results_dir = server
        _, _, headers = _send(f"{base_url}/api/health")
        assert headers.get("Access-Control-Allow-Origin") is None
        assert _send(f"{base_url}/api/pipeline/start", method="OPTIONS")[0] == 501  # no preflight is answered

        (results_dir / "S1" / "consolidated").mkdir(parents=True)
        (results_dir / "S1" / "consolidated" / "fungi_bgc_consolidated.json").write_text("{}", encoding="utf-8")
        status, _, headers = _send(f"{base_url}/api/results/download?sample=S1")
        assert status == 200 and headers.get_all("Access-Control-Allow-Origin") is None

    def test_download_serves_only_a_sample_directory(self, server):
        """'..' used to pass the basename check and zip the results root's parent."""
        base_url, _, _, results_dir = server
        (results_dir / "S1").mkdir()
        for sample in ("..", ".", "S1/..", "../S1", ".hidden", "/etc"):
            url = f"{base_url}/api/results/download?sample={urllib.parse.quote(sample, safe='')}"
            status, data, _ = _send(url)
            assert status == 404 and "No results directory" in data["error"], sample
        assert _send(f"{base_url}/api/results/download?sample=S1")[0] == 200


def _zip_of(sample: Path, arc_root: str = "S") -> tuple[dict[str, bytes], list[str]]:
    from funsuite_bgc_np.server.app import zip_results_tree

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        unarchived = zip_results_tree(zf, sample, arc_root)
    with zipfile.ZipFile(io.BytesIO(buffer.getvalue())) as zf:
        return {name: zf.read(name) for name in zf.namelist()}, unarchived


def test_zip_results_tree_follows_links_once_and_reports_what_it_cannot_reach(tmp_path) -> None:
    sample = tmp_path / "S"
    run = sample / "fbgm" / "prediction_result" / "1790000000"
    (run / "putative_BGC_detail").mkdir(parents=True)
    (run / "putative_BGC.csv").write_text("csv\n")
    (run / "putative_BGC_detail" / "BGC_1.txt").write_text("detail\n")
    fbgm = sample / "fbgm"
    (fbgm / "putative_BGC.csv").symlink_to("prediction_result/1790000000/putative_BGC.csv")
    (fbgm / "putative_BGC_detail").symlink_to(
        "prediction_result/1790000000/putative_BGC_detail", target_is_directory=True
    )
    (fbgm / "gone.csv").symlink_to("/nonexistent/old-tree/gone.csv")
    (fbgm / "itself").symlink_to("itself")  # ELOOP: neither a file nor a directory
    (fbgm / "up").symlink_to("..", target_is_directory=True)  # the sample directory, which contains it

    members, unarchived = _zip_of(sample)

    assert members == {
        "S/fbgm/putative_BGC.csv": b"csv\n",
        "S/fbgm/putative_BGC_detail/BGC_1.txt": b"detail\n",
        "S/fbgm/prediction_result/1790000000/putative_BGC.csv": b"csv\n",
        "S/fbgm/prediction_result/1790000000/putative_BGC_detail/BGC_1.txt": b"detail\n",
    }
    assert unarchived == [
        "fbgm/gone.csv -> /nonexistent/old-tree/gone.csv (a link to nothing)",
        "fbgm/itself -> itself (a link to nothing)",
        "fbgm/up (a link to a directory that contains it; not followed)",
    ]


def test_zip_results_tree_follows_a_link_to_a_directory_outside_the_sample(tmp_path) -> None:
    (tmp_path / "bigger-disk").mkdir()
    (tmp_path / "bigger-disk" / "x.txt").write_text("x\n")
    sample = tmp_path / "S"
    sample.mkdir()
    (sample / "antismash").symlink_to(tmp_path / "bigger-disk", target_is_directory=True)
    (tmp_path / "bigger-disk" / "back").symlink_to(sample, target_is_directory=True)  # a circle through the link

    members, unarchived = _zip_of(sample)

    assert members == {"S/antismash/x.txt": b"x\n"}
    assert unarchived == ["antismash/back (a link to a directory that contains it; not followed)"]


def test_zip_results_tree_reports_a_directory_it_cannot_list_and_still_raises_on_an_unreadable_file(
    tmp_path, monkeypatch
) -> None:
    import os

    sample = tmp_path / "S"
    (sample / "locked").mkdir(parents=True)
    (sample / "locked" / "hidden.txt").write_text("h\n")
    (sample / "a.txt").write_text("a\n")
    real_listdir = os.listdir

    def listdir(path="."):
        if Path(path).name == "locked":
            raise PermissionError(13, "Permission denied")
        return real_listdir(path)

    monkeypatch.setattr(os, "listdir", listdir)
    members, unarchived = _zip_of(sample)
    assert members == {"S/a.txt": b"a\n"}
    assert unarchived == ["locked (directory cannot be listed: Permission denied)"]

    monkeypatch.undo()
    (sample / "locked" / "hidden.txt").chmod(0)
    if os.access(sample / "locked" / "hidden.txt", os.R_OK):  # root reads everything
        return
    with pytest.raises(PermissionError):
        _zip_of(sample)


def test_the_runner_refuses_a_sample_name_that_is_not_plain(tmp_path, monkeypatch) -> None:
    from funsuite_bgc_np.server import pipeline_runner

    monkeypatch.chdir(tmp_path)
    jm = JobManager()
    with pytest.raises(ValueError, match="Invalid sample name"):
        pipeline_runner.launch_pipeline_async("../escape", tmp_path, tmp_path / "results", job_manager=jm)
    assert jm.get_active_job() is None

    jm.create_job("j-bad", "../escape", str(tmp_path), str(tmp_path / "results"))
    pipeline_runner.run_pipeline_worker("j-bad", "../escape", tmp_path, tmp_path / "results", job_manager=jm)
    job = jm.get_job("j-bad")
    assert job.status == "failed" and "Invalid sample name" in job.error_message
    assert list(tmp_path.iterdir()) == []  # no logs/, no results/, nothing beside them


def test_the_corefinder_card_links_the_run_consolidation_integrated(tmp_path, monkeypatch) -> None:
    """T105: the CoreFinder card links the summary of the run named by metadata.corefinder
    (consolidated/corefinder/), never a fixed results/<sample>/corefinder/, which holds the
    corefinder_annotation rule's run of other files."""
    from funsuite_bgc_np.server import pipeline_runner

    monkeypatch.chdir(tmp_path)
    out_root = tmp_path / "results"
    own = out_root / "S1" / "consolidated" / "corefinder"
    rule = out_root / "S1" / "corefinder"

    def fake_discover(genomes, **kwargs):
        for run_dir in (own, rule):
            run_dir.mkdir(parents=True)
            (run_dir / "S1_corefinder_summary.tsv").write_text("sample\n", encoding="utf-8")
        metadata = {"corefinder": {"status": "completed", "reused": False, "reused_from": None, "output_dir": str(own), "bgcs_enriched": 2}}
        (own.parent / "fungi_bgc_consolidated.json").write_text(json.dumps({"metadata": metadata}), encoding="utf-8")

    def preflight(jm, jid, rep, step, tools, **kwargs):
        if step == "chemical_structure":
            raise RuntimeError("stopped before Chemical Structure")

    monkeypatch.setattr(pipeline_runner, "discover_bgcs", fake_discover)
    monkeypatch.setattr(pipeline_runner, "_preflight", preflight)
    jm = JobManager()
    jm.create_job("j-cf", "S1", str(tmp_path), str(out_root))
    pipeline_runner.run_pipeline_worker(
        "j-cf", "S1", tmp_path, out_root, skip_corefinder=False, skip_bigscape=True, skip_mibig_blast=True, paras=False, job_manager=jm
    )  # PARAS is on by default (T453): its pre-flight would stop the job before BGC Mining, and this test is about CoreFinder
    job = jm.get_job("j-cf")
    assert job.status == "failed" and "stopped before Chemical Structure" in job.error_message
    card = job.tools["corefinder"]
    assert (card.status, card.output_artifact) == ("completed", str(own / "S1_corefinder_summary.tsv"))


def test_the_server_binds_localhost_by_default(tmp_path, monkeypatch, capsys) -> None:
    from funsuite_bgc_np.cli import build_parser
    from funsuite_bgc_np.server import app as app_module

    for command in ("view", "serve", "server"):
        assert build_parser().parse_args([command]).host == "127.0.0.1"

    bound: list[tuple[str, int]] = []

    class FakeServer:
        def __init__(self, address, handler):
            bound.append(address)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def serve_forever(self):
            raise KeyboardInterrupt

    monkeypatch.setattr(app_module, "FunSuiteHTTPServer", FakeServer)
    monkeypatch.setattr(app_module, "env_variables_warning", lambda: None)  # what this host stored is not measured here
    monkeypatch.chdir(tmp_path)
    (tmp_path / "web" / "dist").mkdir(parents=True)  # used only when the checkout has no build
    kwargs = {"results_dir": tmp_path / "r", "upload_dir": tmp_path / "u", "no_browser": True}

    assert app_module.run_server(port=8099, **kwargs) == 0
    out = capsys.readouterr().out
    assert bound == [("127.0.0.1", 8099)]
    assert "http://127.0.0.1:8099" in out and "WARNING" not in out

    assert app_module.run_server(port=8099, host="0.0.0.0", **kwargs) == 0
    out = capsys.readouterr().out
    assert bound[-1] == ("0.0.0.0", 8099)
    assert "http://localhost:8099" in out and "WARNING: bound to 0.0.0.0" in out


def test_the_server_warns_at_startup_when_its_shell_lacks_the_stored_variables(tmp_path, monkeypatch, capsys) -> None:
    """A `funsuite view` started from a shell that predates `funsuite setup` says so in its banner,
    naming the variables and the step that works, instead of letting the first job fail (fix-e2e-web)."""
    from funsuite_bgc_np.server import app as app_module

    class FakeServer:
        def __init__(self, address, handler):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def serve_forever(self):
            raise KeyboardInterrupt

    warning = (
        "15 variable(s) that 'funsuite setup' stored in this conda environment are not set in this shell "
        "(FUNSUITE_ANTISMASH_ENV, FUNSUITE_CASSIS_ENV): Run 'conda deactivate && conda activate funsuite-bgc-np'"
    )
    monkeypatch.setattr(app_module, "FunSuiteHTTPServer", FakeServer)
    monkeypatch.setattr(app_module, "env_variables_warning", lambda: warning)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "web" / "dist").mkdir(parents=True)
    kwargs = {"results_dir": tmp_path / "r", "upload_dir": tmp_path / "u", "no_browser": True}
    assert app_module.run_server(port=8099, **kwargs) == 0
    out = capsys.readouterr().out
    assert f"  WARNING: {warning}" in out and "conda deactivate && conda activate funsuite-bgc-np" in out
    assert out.index("Server active at") < out.index("WARNING: 15 variable(s)") < out.index("Press Ctrl+C")


class TestSourceOffer:
    """The offer of this version's source that AGPL-3.0 section 13 asks of a network service (T65)."""

    def test_health_reports_the_variables_the_server_lacks_and_none_when_it_has_them(self, tmp_path, monkeypatch):
        warning = "2 variable(s) ... Run 'conda deactivate && conda activate funsuite-bgc-np' and start the command again."
        for index, value in enumerate((warning, None)):
            monkeypatch.setattr("funsuite_bgc_np.server.app.env_variables_warning", lambda value=value: value)
            (tmp_path / str(index)).mkdir()
            httpd, base_url = self._serve(tmp_path / str(index))
            try:
                status, data, _ = _send(f"{base_url}/api/health")
            finally:
                httpd.shutdown()
                httpd.server_close()
            assert status == 200 and data["env_warning"] == value

    @staticmethod
    def _serve(tmp_path, **handler_kwargs):
        dist_dir = tmp_path / "dist"
        dist_dir.mkdir()
        (dist_dir / "index.html").write_text("<html></html>", encoding="utf-8")
        (tmp_path / "results").mkdir()
        (tmp_path / "uploads").mkdir()

        def handler(*args, **kwargs):
            return FunSuiteServerHandler(
                *args,
                dist_dir=dist_dir,
                results_dir=tmp_path / "results",
                upload_dir=tmp_path / "uploads",
                job_manager=JobManager(),
                **handler_kwargs,
                **kwargs,
            )

        httpd = FunSuiteHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"

    def test_health_names_the_licence_version_and_the_project_repository_by_default(self, tmp_path):
        import funsuite_bgc_np
        from funsuite_bgc_np.server import DEFAULT_SOURCE_URL

        httpd, base_url = self._serve(tmp_path)
        try:
            status, data, headers = _send(f"{base_url}/api/health")
        finally:
            httpd.shutdown()
            httpd.server_close()
        assert status == 200 and data["status"] == "healthy"
        assert data["license"] == "AGPL-3.0-or-later"
        assert data["source_url"] == DEFAULT_SOURCE_URL
        assert data["version"] == funsuite_bgc_np.__version__
        assert data["commit"] is None  # no revision unless run_server found a git checkout
        assert headers.get("Access-Control-Allow-Origin") is None

    def test_health_reports_the_source_url_and_revision_a_modified_version_was_given(self, tmp_path):
        httpd, base_url = self._serve(tmp_path, source_url="https://git.example.org/lab/funsuite-fork", revision="0123456789ab-dirty")
        try:
            _, data, headers = _send(f"{base_url}/api/health")
            # The offer is a read-only GET behind the same Host guard as every other route.
            port = urllib.parse.urlsplit(base_url).port
            status, refused, _ = _send(f"{base_url}/api/health", headers={"Host": f"evil.example:{port}"})
        finally:
            httpd.shutdown()
            httpd.server_close()
        assert data["source_url"] == "https://git.example.org/lab/funsuite-fork"
        assert data["commit"] == "0123456789ab-dirty"
        assert headers.get("Access-Control-Allow-Origin") is None
        assert status == 403 and "source_url" not in refused

    def test_the_default_address_is_the_repository_declared_in_pyproject(self):
        try:
            import tomllib
        except ImportError:  # Python 3.10 (T449a): the same parser, packaged as tomli
            import tomli as tomllib

        import funsuite_bgc_np
        from funsuite_bgc_np.server import DEFAULT_SOURCE_URL
        from funsuite_bgc_np.server.app import LICENSE_SPDX

        repo_root = Path(__file__).resolve().parents[1]
        project = tomllib.loads((repo_root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        assert DEFAULT_SOURCE_URL == project["urls"]["Repository"]
        assert funsuite_bgc_np.__version__ == project["version"]
        assert project["license"] == LICENSE_SPDX == "AGPL-3.0-or-later"
        assert project["license-files"] == ["LICENSE", "NOTICE"]

    @pytest.mark.parametrize("value", ["https://example.org/src", "http://localhost:8000/repo", " https://example.org/x "])
    def test_a_web_address_is_accepted(self, value):
        from funsuite_bgc_np.server import validate_source_url

        assert validate_source_url(value) == value.strip()

    @pytest.mark.parametrize(
        "value",
        ["", "javascript:alert(1)", "data:text/html,x", "ftp://example.org/src", "example.org/src", "https://", "https://exa mple.org", "//example.org"],
    )
    def test_anything_else_is_refused_because_it_becomes_an_href(self, value):
        from funsuite_bgc_np.server import validate_source_url

        with pytest.raises(ValueError, match="http"):
            validate_source_url(value)

    def test_the_view_command_takes_a_source_url_and_refuses_a_bad_one(self, capsys):
        from funsuite_bgc_np.cli import build_parser
        from funsuite_bgc_np.server import DEFAULT_SOURCE_URL

        for command in ("view", "serve", "server"):
            assert build_parser().parse_args([command]).source_url == DEFAULT_SOURCE_URL
        args = build_parser().parse_args(["view", "--source-url", "https://git.example.org/fork"])
        assert args.source_url == "https://git.example.org/fork"
        with pytest.raises(SystemExit) as exit_info:
            build_parser().parse_args(["view", "--source-url", "javascript:alert(1)"])
        assert exit_info.value.code == 2
        assert "not an http(s) URL" in capsys.readouterr().err

    def test_the_banner_offers_the_source_and_the_url_reaches_the_handler(self, tmp_path, monkeypatch, capsys):
        from funsuite_bgc_np.server import DEFAULT_SOURCE_URL
        from funsuite_bgc_np.server import app as app_module

        served: list[dict] = []

        class FakeServer:
            def __init__(self, address, handler):
                served.append({"handler": handler})

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def serve_forever(self):
                raise KeyboardInterrupt

        monkeypatch.setattr(app_module, "FunSuiteHTTPServer", FakeServer)
        monkeypatch.chdir(tmp_path)
        (tmp_path / "web" / "dist").mkdir(parents=True)  # used only when the checkout has no build
        kwargs = {"results_dir": tmp_path / "r", "upload_dir": tmp_path / "u", "no_browser": True}

        assert app_module.run_server(port=8099, **kwargs) == 0
        out = capsys.readouterr().out
        assert f"Source code:      {DEFAULT_SOURCE_URL}" in out and "AGPL-3.0-or-later, section 13" in out
        assert served[-1]["handler"].keywords["source_url"] == DEFAULT_SOURCE_URL

        assert app_module.run_server(port=8099, source_url="https://git.example.org/fork", **kwargs) == 0
        out = capsys.readouterr().out
        assert "Source code:      https://git.example.org/fork" in out and DEFAULT_SOURCE_URL not in out
        assert served[-1]["handler"].keywords["source_url"] == "https://git.example.org/fork"

        with pytest.raises(ValueError, match="http"):
            app_module.run_server(port=8099, source_url="javascript:alert(1)", **kwargs)

    def test_the_revision_is_the_git_commit_of_the_checkout_and_marks_local_changes(self, tmp_path):
        import re
        import subprocess

        from funsuite_bgc_np.server.app import source_revision

        assert source_revision(tmp_path) is None  # not a git checkout
        (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        assert source_revision(tmp_path) is None  # a project folder, but no .git

        def git(*args: str) -> None:
            subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

        git("init", "-q")
        git("add", "pyproject.toml")
        git("-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-q", "-m", "x")
        revision = source_revision(tmp_path)
        assert revision is not None and re.fullmatch(r"[0-9a-f]{12}", revision)
        (tmp_path / "pyproject.toml").write_text("[project]\nname = 'changed'\n", encoding="utf-8")
        assert source_revision(tmp_path) == f"{revision}-dirty"


# ------------------------------------------------------------------------------
# A failure is loud, or recorded where the reader sees it (T116)
# ------------------------------------------------------------------------------

STEP_REPORTS = {
    "chemical_structure/chemical_structure.json": {"predictions": [{"bgc_id": "BGC_1", "predicted_structure_smiles": "CC(=O)O"}]},
    "chemical_classification/chemical_classification.json": {
        "classifications": [{"bgc_id": "BGC_1", "funsuite_rule_based_class": "NRP"}]
    },
    "bioactivity_properties/bioactivity_properties.json": {"predictions": [{"bgc_id": "BGC_1", "molecular_weight": 60.05}]},
}


def _sample_tree(root: Path, sample: str = "S1") -> tuple[Path, Path]:
    """``(sample dir, consolidated JSON)`` of a sample with one BGC and its three Chemical Structure, Chemical Classification and Bioactivity & Properties reports."""
    sample_dir = root / sample
    consolidated = sample_dir / "consolidated" / "fungi_bgc_consolidated.json"
    consolidated.parent.mkdir(parents=True)
    consolidated.write_text(json.dumps({"sample_id": sample, "bgcs": [{"consolidated_id": "BGC_1"}]}), encoding="utf-8")
    for rel, payload in STEP_REPORTS.items():
        (sample_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        (sample_dir / rel).write_text(json.dumps(payload), encoding="utf-8")
    return sample_dir, consolidated


class TestEnrichmentIsNeverSilent:
    """``write_merged_dataset`` (the one write of the merged dataset: a web job, ``funsuite merge-reports``, the Snakemake rule) used to log a
    failed merge at WARNING and write the dataset anyway, so a job whose Chemical Structure, Chemical Classification and Bioactivity & Properties results never
    reached it finished as "completed". The merge itself, which ``GET /api/results`` runs without
    writing, is covered in ``TestOpeningASampleWritesNothing``."""

    @pytest.mark.parametrize(
        ("report", "content", "label", "reason"),
        [
            ("chemical_classification/chemical_classification.json", b'{"classifications": [{"bgc_id": ', "Chemical Classification", "Expecting"),
            ("chemical_classification/chemical_classification.json", b"\xff\xfe\x00 not utf-8", "Chemical Classification", "codec"),
            ("chemical_structure/chemical_structure.json", b'{"predictions": "BGC_1"}', "Chemical Structure", "not a list"),
            ("bioactivity_properties/bioactivity_properties.json", b'{"predictions": [7]}', "Bioactivity & Properties", "entry 0 of 'predictions' is a int"),
            ("bioactivity_properties/bioactivity_properties.json", b"", "Bioactivity & Properties", "Expecting"),
        ],
    )
    def test_a_report_that_exists_and_cannot_be_merged_is_a_failure_and_nothing_is_written(
        self, tmp_path, report, content, label, reason
    ):
        sample_dir, consolidated = _sample_tree(tmp_path)
        (sample_dir / report).write_bytes(content)
        before = consolidated.read_bytes()

        enrichment = write_merged_dataset(consolidated)

        assert len(enrichment.failures) == 1
        assert enrichment.failures[0].startswith(f"{label} report {sample_dir / report} exists but cannot be merged")
        assert reason in enrichment.failures[0]
        # No half-merged dataset: nothing is written (the consolidated report is what BGC Mining wrote), and no temporary file is left.
        assert consolidated.read_bytes() == before
        assert [p.name for p in consolidated.parent.iterdir()] == [consolidated.name]
        assert not merged_file(consolidated).parent.exists()

    def test_every_failing_report_is_named_and_the_others_are_not_blamed(self, tmp_path):
        sample_dir, consolidated = _sample_tree(tmp_path)
        (sample_dir / "chemical_structure/chemical_structure.json").write_text("{", encoding="utf-8")
        (sample_dir / "bioactivity_properties/bioactivity_properties.json").write_text("[1]", encoding="utf-8")
        enrichment = write_merged_dataset(consolidated)
        assert [f.split(" report ")[0] for f in enrichment.failures] == ["Chemical Structure", "Bioactivity & Properties"]

    def test_a_report_that_does_not_exist_is_a_step_that_has_not_run_not_a_failure(self, tmp_path):
        sample_dir, consolidated = _sample_tree(tmp_path)
        (sample_dir / "chemical_classification/chemical_classification.json").unlink()
        (sample_dir / "bioactivity_properties/bioactivity_properties.json").unlink()
        enrichment = write_merged_dataset(consolidated)
        assert enrichment.failures == [] and enrichment.warnings == []
        bgc = json.loads(merged_file(consolidated).read_text(encoding="utf-8"))["bgcs"][0]
        assert "structure_prediction" in bgc and "chemical_classification" not in bgc

    def test_a_dataset_that_cannot_be_read_raises_with_the_file_and_the_reason(self, tmp_path):
        from funsuite_bgc_np.server.pipeline_runner import EnrichmentError

        _, consolidated = _sample_tree(tmp_path)
        for content, reason in (
            (b'{"sample_id": "S1", "bgcs": [', "cannot be read"),
            (b"\xff\xfe\x00", "cannot be read"),
            (b"[1, 2]", "is not a BGC report"),
            (b'{"bgcs": {"a": 1}}', "is not a BGC report"),
        ):
            consolidated.write_bytes(content)
            with pytest.raises(EnrichmentError, match=reason) as caught:
                write_merged_dataset(consolidated)
            assert str(consolidated) in str(caught.value)
            assert consolidated.read_bytes() == content

    def test_a_dataset_that_cannot_be_saved_is_a_save_error_and_the_merged_data_is_still_returned(self, tmp_path, monkeypatch):
        _, consolidated = _sample_tree(tmp_path)
        before = consolidated.read_bytes()

        def refuse(src, dst):
            raise PermissionError(13, "Permission denied", str(dst))

        monkeypatch.setattr("funsuite_bgc_np.server.pipeline_runner.os.replace", refuse)
        enrichment = write_merged_dataset(consolidated)
        assert enrichment.failures == []
        assert "could not be saved" in enrichment.save_error and "Permission denied" in enrichment.save_error
        assert str(merged_file(consolidated)) in enrichment.save_error
        assert enrichment.data["bgcs"][0]["structure_prediction"]["bgc_id"] == "BGC_1"
        assert consolidated.read_bytes() == before
        assert [p.name for p in consolidated.parent.iterdir()] == [consolidated.name]
        assert list(merged_file(consolidated).parent.iterdir()) == []  # no merged file, no .tmp left

    def test_the_dataset_is_replaced_atomically_and_a_link_is_written_through(self, tmp_path):
        sample_dir, consolidated = _sample_tree(tmp_path)
        real = tmp_path / "elsewhere.json"
        real.write_text("{}", encoding="utf-8")
        merged = merged_file(consolidated)
        merged.parent.mkdir()
        merged.symlink_to(real)

        enrichment = write_merged_dataset(consolidated)

        assert enrichment.failures == []
        assert merged.is_symlink(), "the link stays a link"
        assert json.loads(real.read_text(encoding="utf-8"))["bgcs"][0]["structure_prediction"]["bgc_id"] == "BGC_1"
        assert [p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")] == []
        assert [p.name for p in merged.parent.iterdir()] == [merged.name]

    def test_the_consolidated_report_is_never_written_and_a_second_write_gives_the_same_bytes(self, tmp_path):
        """T368, board decision 51: ``consolidated/`` is an input of Chemical Structure and BGC Annotate, so a rewrite of it makes
        Snakemake plan both again. The merged dataset is the same file whoever writes it (a job, the command, the rule)."""
        sample_dir, consolidated = _sample_tree(tmp_path)
        before = consolidated.read_bytes()
        mtime = consolidated.stat().st_mtime_ns
        write_merged_dataset(consolidated)
        first = merged_file(consolidated).read_bytes()
        write_merged_dataset(consolidated)
        assert consolidated.read_bytes() == before and consolidated.stat().st_mtime_ns == mtime
        assert merged_file(consolidated).read_bytes() == first
        assert json.loads(first) == load_merged_dataset(consolidated).data  # what GET /api/results serves, on disk
        explicit = tmp_path / "elsewhere" / "dataset.json"
        write_merged_dataset(consolidated, output_path=explicit)
        assert explicit.read_bytes() == first

    def test_a_diagram_that_exists_and_cannot_be_read_is_a_warning_and_the_structure_stays(self, tmp_path):
        sample_dir, consolidated = _sample_tree(tmp_path)
        svg_dir = sample_dir / "chemical_structure" / "raichu"
        svg_dir.mkdir()
        (svg_dir / "BGC_1_raichu_product.svg").write_bytes(b"\xff\xfe\x00<svg")  # not UTF-8
        (svg_dir / "BGC_1_raichu_pathway.svg").write_bytes(b"\xff\xfe\x00<svg")
        (svg_dir / "BGC_1_raichu.svg").write_text("<svg>next candidate</svg>", encoding="utf-8")

        enrichment = write_merged_dataset(consolidated)

        assert enrichment.failures == []
        assert len(enrichment.warnings) == 2
        assert str(svg_dir / "BGC_1_raichu_product.svg") in enrichment.warnings[0] and "product" in enrichment.warnings[0]
        assert str(svg_dir / "BGC_1_raichu_pathway.svg") in enrichment.warnings[1] and "pathway" in enrichment.warnings[1]
        prediction = json.loads(merged_file(consolidated).read_text(encoding="utf-8"))["bgcs"][0]["structure_prediction"]
        assert prediction["predicted_structure_smiles"] == "CC(=O)O"
        assert prediction["raichu_svg"] == "<svg>next candidate</svg>"  # the unreadable one does not stop the next
        assert "raichu_pathway_svg_content" not in prediction

    def test_a_diagram_that_is_not_there_is_no_warning(self, tmp_path):
        sample_dir, consolidated = _sample_tree(tmp_path)
        prediction = STEP_REPORTS["chemical_structure/chemical_structure.json"]["predictions"][0]
        (sample_dir / "chemical_structure/chemical_structure.json").write_text(
            json.dumps({"predictions": [{**prediction, "raichu_product_svg": str(tmp_path / "gone.svg")}]}), encoding="utf-8"
        )
        enrichment = write_merged_dataset(consolidated)
        assert enrichment.failures == [] and enrichment.warnings == []


class TestJobWarnings:
    def test_a_warning_is_kept_in_the_job_state_and_the_log_once(self, tmp_path):
        jm = JobManager()
        jm.create_job("j", "S1", str(tmp_path), str(tmp_path))
        jm.start_job("j")
        assert jm.get_job("j").to_dict()["warnings"] == []
        jm.add_warning("j", "RAIChU product diagram /r/a.svg exists but cannot be read")
        jm.add_warning("j", "RAIChU product diagram /r/a.svg exists but cannot be read")
        jm.add_warning("unknown-job", "goes nowhere")
        job = jm.get_job("j")
        assert job.to_dict()["warnings"] == ["RAIChU product diagram /r/a.svg exists but cannot be read"]
        assert sum("WARNING: RAIChU product diagram" in line for line in job.logs) == 1
        jm.complete_job("j", results_path="/r/x.json")
        assert "Pipeline completed with 1 warning(s)!" in job.logs[-1]
        assert job.status == "completed"  # still completed: the results are in the dataset

    def test_a_job_without_warnings_says_successfully_completed(self, tmp_path):
        jm = JobManager()
        jm.create_job("j", "S1", str(tmp_path), str(tmp_path))
        jm.complete_job("j", results_path="/r/x.json")
        assert "Pipeline successfully completed!" in jm.get_job("j").logs[-1]


class TestUnreadableSamples:
    server = TestServerEndpoints.server

    def test_a_sample_whose_dataset_cannot_be_read_is_listed_as_unreadable_with_the_reason(self, server, caplog):
        base_url, _, _, results_dir = server
        _sample_tree(results_dir, "fine")
        (results_dir / "fine" / "consolidated" / "fungi_bgc_consolidated.json").write_text(
            json.dumps({"sample_id": "fine", "organism": "Aspergillus fumigatus", "metadata": {"strain": "Af293"}, "bgcs": []}),
            encoding="utf-8",
        )
        _sample_tree(results_dir, "cut")
        (results_dir / "cut" / "consolidated" / "fungi_bgc_consolidated.json").write_text('{"sample_id": "cut", "bgcs": [', encoding="utf-8")
        _sample_tree(results_dir, "binary")
        (results_dir / "binary" / "consolidated" / "fungi_bgc_consolidated.json").write_bytes(b"\xff\xfe\x00")
        _sample_tree(results_dir, "list")
        (results_dir / "list" / "consolidated" / "fungi_bgc_consolidated.json").write_text("[1]", encoding="utf-8")

        with caplog.at_level("WARNING"):
            status, data, _ = _send(f"{base_url}/api/samples")

        assert status == 200
        samples = {s["id"]: s for s in data["samples"]}
        assert set(samples) == {"fine", "cut", "binary", "list"}
        assert samples["fine"]["unreadable"] is False and samples["fine"]["error"] is None
        assert (samples["fine"]["organism"], samples["fine"]["strain"]) == ("Aspergillus fumigatus", "Af293")
        for name, reason in (("cut", "JSONDecodeError"), ("binary", "UnicodeDecodeError"), ("list", "not a BGC report")):
            assert samples[name]["unreadable"] is True, name
            assert reason in samples[name]["error"], (name, samples[name]["error"])
            assert (samples[name]["organism"], samples[name]["strain"]) == ("", ""), name
        assert sum("cannot be read" in r.getMessage() for r in caplog.records) == 3

    def test_opening_an_unreadable_sample_is_a_500_that_names_the_file_not_a_404(self, server):
        base_url, _, _, results_dir = server
        _, consolidated = _sample_tree(results_dir, "cut")
        consolidated.write_text('{"sample_id": "cut", "bgcs": [', encoding="utf-8")
        status, data, _ = _send(f"{base_url}/api/results?sample=cut")
        assert status == 500 and data["status"] == 500
        assert "Sample 'cut' cannot be loaded" in data["error"] and str(consolidated) in data["error"]

    def test_opening_a_sample_with_a_report_it_cannot_merge_is_a_500_not_a_dataset_with_an_empty_step(self, server):
        base_url, _, _, results_dir = server
        sample_dir, consolidated = _sample_tree(results_dir, "half")
        (sample_dir / "chemical_classification/chemical_classification.json").write_text('{"classifications": [', encoding="utf-8")
        before = consolidated.read_bytes()
        status, data, _ = _send(f"{base_url}/api/results?sample=half")
        assert status == 500
        assert "Chemical Classification report" in data["error"] and "chemical_classification.json" in data["error"]
        assert consolidated.read_bytes() == before

        (sample_dir / "chemical_classification/chemical_classification.json").unlink()  # the step has not run: served
        status, data, _ = _send(f"{base_url}/api/results?sample=half")
        assert status == 200 and data["bgcs"][0]["structure_prediction"]["bgc_id"] == "BGC_1"

    def test_the_bgc_annotate_report_a_web_job_writes_is_merged_when_the_sample_opens(self, server):
        """T266: `GET /api/results` reads the BGC Annotate report beside the other step reports. A report of no annotator
        (what every job writes until an annotator is built) is served and places nothing; one that breaks the contract is
        a 500 naming it, never a dataset that silently lacks the step."""
        base_url, _, _, results_dir = server
        sample_dir, consolidated = _sample_tree(results_dir, "annotated")
        report = sample_dir / "bgc_annotate" / "bgc_annotate.json"
        report.parent.mkdir(parents=True)
        report.write_text(
            json.dumps({"sample_id": "annotated", "created_at": "2026-10-19T00:00:00+00:00", "status": "no_annotator_run", "vocabulary_version": "1.0.0"}),
            encoding="utf-8",
        )
        before = consolidated.read_bytes()
        status, data, _ = _send(f"{base_url}/api/results?sample=annotated")
        assert status == 200 and data["bgcs"][0]["structure_prediction"]["bgc_id"] == "BGC_1"
        assert "annotation" not in data["bgcs"][0]
        report.write_text('{"sample_id": "annotated", "status": "annotated"}', encoding="utf-8")
        status, data, _ = _send(f"{base_url}/api/results?sample=annotated")
        assert status == 500 and "BGC Annotate report" in data["error"] and "bgc_annotate.json" in data["error"]
        assert consolidated.read_bytes() == before

    def test_a_diagram_that_cannot_be_read_is_logged_at_warning_and_the_sample_is_served(self, server, caplog):
        base_url, _, _, results_dir = server
        sample_dir, _ = _sample_tree(results_dir, "svg")
        (sample_dir / "chemical_structure" / "raichu").mkdir()
        (sample_dir / "chemical_structure" / "raichu" / "BGC_1_raichu_product.svg").write_bytes(b"\xff\xfe\x00")
        with caplog.at_level("WARNING"):
            status, data, _ = _send(f"{base_url}/api/results?sample=svg")
        assert status == 200 and data["bgcs"][0]["structure_prediction"]["predicted_structure_smiles"] == "CC(=O)O"
        assert any("exists but cannot be read" in r.getMessage() and r.levelname == "WARNING" for r in caplog.records)


class TestUploadAndInternalErrors:
    server = TestServerEndpoints.server

    @staticmethod
    def _upload(base_url: str, filename: str, content: bytes):
        body, ctype = _multipart(filename, content)
        return _send(f"{base_url}/api/upload", body=body, headers={"Content-Type": ctype})

    @pytest.mark.parametrize(
        ("filename", "content"),
        [
            ("notazip.zip", b"this is plain text, not a zip"),
            ("empty.zip", b"\x00"),
            ("cut.zip", _zip_bytes({"genome.fasta": b">c\nACGT\n" * 500})[:60]),
            ("notgz.tar.gz", b"plain text, not gzip"),
            ("cut.tgz", _tar_gz_bytes([("genome.fasta", b">c\nACGT\n" * 500, None)])[:40]),  # EOFError
        ],
    )
    def test_a_file_that_is_not_an_archive_is_a_400_and_nothing_stays_staged(self, server, filename, content):
        base_url, upload_dir, _, _ = server
        status, data, _ = self._upload(base_url, filename, content)
        assert status == 400 and f"Refused archive '{filename}'" in data["error"], data
        assert list(upload_dir.iterdir()) == []

    def test_an_encrypted_zip_and_corrupt_data_are_400s_too(self, server):
        base_url, upload_dir, _, _ = server
        good = bytearray(_zip_bytes({"genome.fasta": b">c\nACGT\n" * 500}))
        encrypted = bytearray(good)
        for signature, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            encrypted[encrypted.find(signature) + offset] |= 1
        status, data, _ = self._upload(base_url, "locked.zip", bytes(encrypted))
        assert status == 400 and "is encrypted" in data["error"], data

        corrupt = bytearray(good)
        start = corrupt.find(b"PK\x03\x04") + 30 + len("genome.fasta")
        for i in range(start, start + 6):
            corrupt[i] ^= 0xFF
        status, data, _ = self._upload(base_url, "corrupt.zip", bytes(corrupt))
        assert status == 400 and "Refused archive 'corrupt.zip'" in data["error"], data
        assert list(upload_dir.iterdir()) == []

    def test_a_member_name_the_file_system_cannot_store_is_the_archives_fault(self, server):
        base_url, upload_dir, _, _ = server
        status, data, _ = self._upload(base_url, "deep.zip", _zip_bytes({"d" * 300 + "/genome.fasta": b">c\nACGT\n"}))
        assert status == 400 and "Refused archive 'deep.zip'" in data["error"], data
        assert list(upload_dir.iterdir()) == []

    def test_an_internal_error_while_unpacking_is_a_500_with_a_traceback_in_the_server_log(self, server, monkeypatch, caplog):
        base_url, upload_dir, _, _ = server

        def broken(archive, dest):
            (dest / "half.fasta").write_text(">c\n", encoding="utf-8")  # a half-extracted archive
            raise KeyError("programming error")

        monkeypatch.setattr("funsuite_bgc_np.server.app.extract_zip", broken)
        with caplog.at_level("ERROR"):
            status, data, _ = self._upload(base_url, "ok.zip", _zip_bytes({"genome.fasta": b">c\nACGT\n"}))
        assert status == 500 and data["status"] == 500, data
        assert "KeyError" in data["error"] and "server log" in data["error"]
        assert "Refused archive" not in data["error"], "an internal error must not blame the archive"
        assert "programming error" not in data["error"], "no exception text is sent to the client"
        assert list(upload_dir.iterdir()) == [], "a half-extracted archive is not left staged"
        logged = [r for r in caplog.records if "Unhandled error serving POST /api/upload" in r.getMessage()]
        assert len(logged) == 1 and logged[0].exc_info and logged[0].exc_info[0] is KeyError

    def test_a_full_disk_while_unpacking_is_a_500_not_a_refused_archive(self, server, monkeypatch):
        import errno

        base_url, upload_dir, _, _ = server

        def full(archive, dest):
            raise OSError(errno.ENOSPC, "No space left on device")

        monkeypatch.setattr("funsuite_bgc_np.server.app.extract_zip", full)
        status, data, _ = self._upload(base_url, "ok.zip", _zip_bytes({"genome.fasta": b">c\nACGT\n"}))
        assert status == 500 and "OSError" in data["error"], data
        assert list(upload_dir.iterdir()) == []

    def test_an_unhandled_error_in_a_get_route_is_a_500_too(self, server, monkeypatch, caplog):
        from funsuite_bgc_np.server.app import FunSuiteServerHandler

        base_url, _, _, _ = server

        def broken(self):
            raise RuntimeError("listing exploded")

        monkeypatch.setattr(FunSuiteServerHandler, "_list_available_samples", broken)
        with caplog.at_level("ERROR"):
            status, data, _ = _send(f"{base_url}/api/samples")
        assert status == 500 and "RuntimeError" in data["error"] and "/api/samples" in data["error"]
        assert any(r.exc_info and r.exc_info[0] is RuntimeError for r in caplog.records)
        assert _send(f"{base_url}/api/health")[0] == 200, "the server keeps serving"

    def test_a_json_body_that_does_not_parse_is_a_400_and_anything_else_is_not(self, server, monkeypatch, caplog):
        from funsuite_bgc_np.server.app import FunSuiteServerHandler

        base_url, _, _, _ = server
        headers = {"Content-Type": "application/json"}
        for body in (b'{"sample_name": ', b"\xff\xfe\x00{}", b"[]"):
            status, data, _ = _send(f"{base_url}/api/pipeline/start", body=body, headers=headers)
            assert status == 400 and "Invalid JSON body" in data["error"], (body, data)

        def broken(self):
            raise RuntimeError("handler bug")

        monkeypatch.setattr(FunSuiteServerHandler, "_handle_pipeline_start", broken)
        with caplog.at_level("ERROR"):
            status, data, _ = _send(f"{base_url}/api/pipeline/start", body=b"{}", headers=headers)
        assert status == 500 and "RuntimeError" in data["error"]


def test_the_extraction_helpers_tell_the_archives_fault_from_the_servers() -> None:
    import errno
    import lzma
    import zlib

    from funsuite_bgc_np.server.app import is_archive_fault

    for err in (
        zipfile.BadZipFile("x"),
        tarfile.ReadError("x"),
        EOFError("cut"),
        zlib.error("x"),
        lzma.LZMAError("x"),
        NotImplementedError("compression"),
        ValueError("over the bounds"),
        OSError(errno.ENAMETOOLONG, "File name too long"),
        OSError("Invalid data stream"),  # bz2: an OSError with no number
    ):
        assert is_archive_fault(err), repr(err)
    for err in (
        OSError(errno.ENOSPC, "No space left on device"),
        OSError(errno.EACCES, "Permission denied"),
        OSError(errno.EROFS, "Read-only file system"),
        KeyError("bug"),
        AttributeError("bug"),
        RuntimeError("bug"),
        KeyboardInterrupt(),
    ):
        assert not is_archive_fault(err), repr(err)


# ------------------------------------------------------------------------------
# Uploads: the message from the allow-list, and bodies streamed to disk (T123)
# ------------------------------------------------------------------------------


def _raw_post(base_url: str, path: str, headers: dict, body: bytes, *, shutdown: bool = False, wait: float = 15.0):
    """``(status, json or None)`` of a raw POST; ``(None, None)`` when the server sent nothing back."""
    host, port = urllib.parse.urlsplit(base_url).netloc.split(":")
    head = [f"POST {path} HTTP/1.1", f"Host: {host}:{port}"] + [f"{k}: {v}" for k, v in headers.items()]
    with socket.create_connection((host, int(port)), timeout=wait) as sock:
        sock.sendall(("\r\n".join(head) + "\r\n\r\n").encode("latin-1"))
        sock.sendall(body)  # a separate call: no copy of a large body in this process
        if shutdown:
            sock.shutdown(socket.SHUT_WR)
        data = b""
        try:
            while piece := sock.recv(65536):
                data += piece
        except (TimeoutError, ConnectionError):
            pass
    if not data.startswith(b"HTTP/"):
        return None, None
    head_bytes, _, payload = data.partition(b"\r\n\r\n")
    return int(head_bytes.split()[1]), json.loads(payload) if payload.strip().startswith(b"{") else None


def _multipart_body(parts: list[tuple[str, bytes]], boundary: str = "FunSuiteLauncherTest") -> tuple[bytes, dict]:
    body = b""
    for filename, content in parts:
        body += (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode() + content + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    return body, {"Content-Type": f"multipart/form-data; boundary={boundary}", "Content-Length": str(len(body))}


def _wait_until(condition, seconds: float = 5.0) -> bool:
    import time

    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return condition()


class TestUploadMessageFromTheAllowList:
    server = TestServerEndpoints.server

    def test_the_message_lists_exactly_the_extensions_the_allow_list_accepts(self):
        import re

        from funsuite_bgc_np.server.app import BGC_MINING_ALLOWED_EXTENSIONS, bgc_mining_rejection_message

        message = bgc_mining_rejection_message("notes.txt")
        listed = {ext.strip() for group in re.findall(r"\(([^)]*)\)", message) for ext in group.split(",")}
        assert listed == set(BGC_MINING_ALLOWED_EXTENSIONS), "the message and the allow-list disagree"
        assert {".gb", ".genbank", ".tgz"} <= listed  # accepted since T61, never named before T123
        for extension in BGC_MINING_ALLOWED_EXTENSIONS:
            assert is_allowed_bgc_mining_file(f"genome{extension}"), extension
        # By kind: GenBank, FASTA with optional GFF, archive.
        assert "GenBank (.gbk, .gbff, .gb, .genbank)" in message
        assert "FASTA (.fasta, .fna, .fa) with optional GFF (.gff, .gff3)" in message
        assert "archive (.zip, .tar.gz, .tgz)" in message

    def test_the_message_follows_the_table_it_is_built_from(self, monkeypatch):
        from funsuite_bgc_np.server import app

        monkeypatch.setattr(app, "BGC_MINING_EXTENSION_GROUPS", (*app.BGC_MINING_EXTENSION_GROUPS, ("other", (".new",))))
        assert ".new" not in app.bgc_mining_rejection_message("x.txt"), "only the four kinds are worded"
        monkeypatch.setattr(
            app, "BGC_MINING_EXTENSION_GROUPS",
            tuple((kind, (*exts, ".extra") if kind == "GFF" else exts) for kind, exts in app.BGC_MINING_EXTENSION_GROUPS),
        )
        assert "GFF (.gff, .gff3, .extra)" in app.bgc_mining_rejection_message("x.txt")

    def test_the_refusal_over_http_names_every_accepted_extension(self, server):
        from funsuite_bgc_np.server.app import BGC_MINING_ALLOWED_EXTENSIONS

        base_url, upload_dir, _, _ = server
        body, headers = _multipart_body([("results.json", b'{"a": 1}')])
        status, data = _raw_post(base_url, "/api/upload", headers, body)
        assert status == 400 and data["error"].startswith("Invalid file format 'results.json'.")
        assert all(ext in data["error"] for ext in BGC_MINING_ALLOWED_EXTENSIONS)
        assert data["error"].endswith("Raw JSON and other formats cannot be mined.")
        assert list(upload_dir.iterdir()) == []

    @pytest.mark.parametrize(
        ("filename", "expected"),
        [("a.gb", "GenBank"), ("a.genbank", "GenBank"), ("a.gbff", "GenBank"), ("a.fa", "FASTA / GFF"), ("a.gff3", "GenBank")],
    )
    def test_every_accepted_extension_is_staged(self, server, filename, expected):
        base_url, upload_dir, _, _ = server
        body, headers = _multipart_body([(filename, GBK)])
        status, data = _raw_post(base_url, "/api/upload", headers, body)
        assert status == 200 and data["detected_format"] == expected and data["files"] == [filename], data
        assert (upload_dir / "a" / filename).read_bytes() == GBK

    def test_a_tgz_is_unpacked(self, server):
        base_url, upload_dir, _, _ = server
        body, headers = _multipart_body([("bundle.tgz", _tar_gz_bytes([("genome.gbk", GBK, None)]))])
        status, data = _raw_post(base_url, "/api/upload", headers, body)
        assert status == 200 and data["detected_format"] == "Tar.gz Archive", data
        assert (upload_dir / "bundle" / "genome.gbk").read_bytes() == GBK


class TestUploadStreaming:
    server = TestServerEndpoints.server

    @staticmethod
    def _leftovers(upload_dir: Path) -> list[str]:
        return sorted(p.name for p in upload_dir.iterdir() if p.name.startswith(".incoming-"))

    def test_a_large_upload_is_stored_byte_for_byte_across_chunk_edges(self, server):
        from funsuite_bgc_np.server.multipart import CHUNK_SIZE

        base_url, upload_dir, _, _ = server
        boundary = "FunSuiteLauncherTest"
        head_length = len(
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="big.fasta"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        )
        trap = b"\r\n--" + boundary.encode()[:-1] + b"X\r\n--FunSuiteLauncher\r\n"  # looks like a delimiter, is not
        filler = bytes(random.Random(7).choices(b"ACGT\n", k=3 * CHUNK_SIZE + 12_345))
        at = CHUNK_SIZE - head_length - len(trap) // 2  # the trap straddles the first chunk edge
        content = filler[:at] + trap + filler[at : 2 * CHUNK_SIZE - head_length - 3] + trap + filler[2 * CHUNK_SIZE - head_length - 3 :]
        body, headers = _multipart_body([("big.fasta", content), ("big.gff3", b"##gff-version 3\r\n")])
        status, data = _raw_post(base_url, "/api/upload", headers, body, wait=60)
        assert status == 200 and data["sample_name"] == "big" and data["size_bytes"] == len(content), data
        assert (upload_dir / "big" / "big.fasta").read_bytes() == content
        assert (upload_dir / "big" / "big.gff3").read_bytes() == b"##gff-version 3\r\n"
        assert self._leftovers(upload_dir) == []

    def test_no_temporary_file_stays_after_any_answer(self, server):
        base_url, upload_dir, _, _ = server
        cases = [
            _multipart_body([("a.gbk", GBK), ("b.exe", b"MZ")]),  # second file refused
            _multipart_body([("..", GBK)]),  # no usable name
            _multipart_body([("..tar.gz", GBK)]),  # no sample name
            _multipart_body([("bad.zip", b"not a zip")]),  # refused archive
        ]
        for body, headers in cases:
            status, _ = _raw_post(base_url, "/api/upload", headers, body)
            assert status == 400
            assert list(upload_dir.iterdir()) == [], "refused: nothing staged, nothing left over"

    def test_a_refused_upload_is_answered_after_the_whole_body_is_read(self, server):
        """The browser is still sending when the server finds the extension wrong: the answer must
        arrive (a closed connection would reach ``fetch`` as a network error, not the message)."""
        base_url, upload_dir, _, _ = server
        body, headers = _multipart_body([("big.exe", b"MZ" * (4 * 1024 * 1024))])  # 8 MiB
        status, data, _ = _send(f"{base_url}/api/upload", body=body, headers={"Content-Type": headers["Content-Type"]})
        assert status == 400 and "Invalid file format 'big.exe'" in data["error"]
        assert list(upload_dir.iterdir()) == []

    def test_an_empty_file_is_skipped_and_no_file_at_all_is_a_400(self, server):
        base_url, upload_dir, _, _ = server
        body, headers = _multipart_body([("empty.exe", b""), ("a.gbk", GBK)])
        status, data = _raw_post(base_url, "/api/upload", headers, body)
        assert status == 200 and data["files"] == ["a.gbk"], data
        for parts in ([("empty.gbk", b"")], [("", b"x")]):
            body, headers = _multipart_body(parts)
            status, data = _raw_post(base_url, "/api/upload", headers, body)
            assert (status, data["error"]) == (400, "No files found in upload payload"), parts
        status, data = _raw_post(base_url, "/api/upload", {"Content-Type": "multipart/form-data; boundary=x", "Content-Length": "0"}, b"")
        assert (status, data["error"]) == (400, "Empty request payload")
        status, data = _raw_post(
            base_url, "/api/upload", {"Content-Type": "multipart/form-data; boundary=x", "Transfer-Encoding": "chunked"}, b"0\r\n\r\n"
        )
        assert (status, data["error"]) == (400, "Empty request payload"), "no Content-Length: nothing is read"

    def test_a_body_cut_short_is_a_400_and_stages_nothing(self, server):
        base_url, upload_dir, _, _ = server
        body, headers = _multipart_body([("trunc.gbk", GBK * 2000)])
        status, data = _raw_post(base_url, "/api/upload", headers, body[: len(body) * 6 // 10], shutdown=True)
        assert status == 400 and "cut short" in data["error"], data
        assert list(upload_dir.iterdir()) == []

    def test_a_client_that_hangs_up_leaves_nothing_behind(self, server):
        base_url, upload_dir, _, _ = server
        body, headers = _multipart_body([("gone.gbk", GBK * 2000)])
        host, port = urllib.parse.urlsplit(base_url).netloc.split(":")
        head = "POST /api/upload HTTP/1.1\r\nHost: {}:{}\r\n".format(host, port) + "".join(f"{k}: {v}\r\n" for k, v in headers.items())
        with socket.create_connection((host, int(port)), timeout=5) as sock:
            sock.sendall(head.encode() + b"\r\n" + body[: len(body) // 2])
        assert _wait_until(lambda: not any(upload_dir.iterdir())), list(upload_dir.iterdir())

    def test_a_client_that_goes_silent_is_answered_408_and_leaves_nothing_behind(self, server, monkeypatch):
        monkeypatch.setattr("funsuite_bgc_np.server.app.UPLOAD_READ_TIMEOUT_SECONDS", 1)
        base_url, upload_dir, _, _ = server
        body, headers = _multipart_body([("slow.gbk", GBK * 2000)])
        host, port = urllib.parse.urlsplit(base_url).netloc.split(":")
        head = "POST /api/upload HTTP/1.1\r\nHost: {}:{}\r\n".format(host, port) + "".join(f"{k}: {v}\r\n" for k, v in headers.items())
        with socket.create_connection((host, int(port)), timeout=20) as sock:
            sock.sendall(head.encode() + b"\r\n" + body[: len(body) // 3])  # ... and then nothing, connection open
            data = b""
            while piece := sock.recv(65536):
                data += piece
        assert data.startswith(b"HTTP/1.0 408") or data.startswith(b"HTTP/1.1 408"), data[:80]
        assert b"The upload stalled" in data
        assert list(upload_dir.iterdir()) == []
        assert _send(f"{base_url}/api/health")[0] == 200, "the server keeps serving"

    @pytest.mark.parametrize(
        ("content_type", "body", "message"),
        [
            ("multipart/form-data", b"--x\r\n\r\ny\r\n--x--\r\n", "no boundary parameter"),
            ("multipart/form-data; boundary=XBOUND", b"this is not multipart at all\r\n", "no multipart boundary"),
            ("multipart/form-data; boundary=XBOUND", b"--XBOUND\r\n" + b'Content-Disposition: form-data; name="f"; filename="a.gbk"\r\n\r\nLOCUS', "closing boundary"),
        ],
    )
    def test_a_malformed_multipart_body_is_a_400_never_a_hang_or_a_500(self, server, content_type, body, message):
        base_url, upload_dir, _, _ = server
        status, data = _raw_post(base_url, "/api/upload", {"Content-Type": content_type, "Content-Length": str(len(body))}, body)
        assert status == 400 and "Malformed multipart/form-data request" in data["error"] and message in data["error"], data
        assert list(upload_dir.iterdir()) == []

    def test_the_number_of_parts_is_bounded(self, server, monkeypatch):
        monkeypatch.setattr("funsuite_bgc_np.server.app.MAX_UPLOAD_PARTS", 3)
        base_url, upload_dir, _, _ = server
        body, headers = _multipart_body([(f"f{i}.fasta", b">c\nACGT\n") for i in range(3)])
        assert _raw_post(base_url, "/api/upload", headers, body)[0] == 200
        body, headers = _multipart_body([(f"f{i}.fasta", b">c\nACGT\n") for i in range(4)])
        status, data = _raw_post(base_url, "/api/upload", headers, body)
        assert status == 400 and "more than 3 parts" in data["error"], data

    def test_a_file_part_over_the_cap_is_a_413_before_it_is_stored(self, server, monkeypatch):
        """The body cap bounds the request first; the same figure bounds one file, which
        ``receive_files`` enforces mid-stream (``tests/test_multipart.py``): a lower file cap here
        refuses the part while the request is still being read."""
        from funsuite_bgc_np.server import app

        base_url, upload_dir, _, _ = server
        real = app.receive_files
        monkeypatch.setattr(app, "receive_files", lambda *a, **kw: real(*a, **{**kw, "max_part_bytes": 1000}))
        body, headers = _multipart_body([("a.gbk", b"A" * 5000)])
        status, data = _raw_post(base_url, "/api/upload", headers, body)
        assert status == 413 and "'a.gbk' exceeds this server's limit of 1000 bytes per file" in data["error"], data
        assert list(upload_dir.iterdir()) == []

    def test_a_base64_part_is_refused_not_stored_encoded(self, server):
        base_url, upload_dir, _, _ = server
        body = (
            b"--B\r\nContent-Disposition: form-data; name=file; filename=a.fasta\r\n"
            b"Content-Transfer-Encoding: base64\r\n\r\nPmMKQUNHVAo=\r\n--B--\r\n"
        )
        status, data = _raw_post(
            base_url, "/api/upload", {"Content-Type": "multipart/form-data; boundary=B", "Content-Length": str(len(body))}, body
        )
        assert status == 400 and "Content-Transfer-Encoding 'base64'" in data["error"], data
        assert list(upload_dir.iterdir()) == []

    def test_the_memory_of_a_request_does_not_grow_with_its_upload(self, server):
        """The server runs in this process: 64 MiB goes through ``/api/upload`` while ``tracemalloc``
        watches every allocation of the handler thread (the base held the body, the parser's
        copy and the payload: several times the upload)."""
        import tracemalloc

        base_url, upload_dir, _, _ = server
        mib = 1024 * 1024
        block = (b">c1\n" + b"ACGT" * 262_143 + b"\n")[:mib]  # exactly 1 MiB of FASTA-like text
        body, headers = _multipart_body([("big.fasta", block * 64)])
        tracemalloc.start()
        try:
            status, data = _raw_post(base_url, "/api/upload", headers, body, wait=60)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert status == 200 and data["size_bytes"] == 64 * mib, data
        assert peak < 16 * mib, f"a 64 MiB upload peaked at {peak / mib:.1f} MiB of traced memory"
        assert (upload_dir / "big" / "big.fasta").stat().st_size == 64 * mib

    def test_a_full_disk_while_receiving_is_a_500_that_names_the_type_and_leaves_nothing(self, server, monkeypatch, caplog):
        import errno

        from funsuite_bgc_np.server import app

        base_url, upload_dir, _, _ = server

        def full(*args, **kwargs):
            (upload_dir / ".incoming-probe").mkdir()  # something the request would have to clean
            raise OSError(errno.ENOSPC, "No space left on device")

        monkeypatch.setattr(app, "receive_files", full)
        body, headers = _multipart_body([("a.gbk", GBK)])
        with caplog.at_level("ERROR"):
            status, data = _raw_post(base_url, "/api/upload", headers, body)
        assert status == 500 and "OSError" in data["error"] and "No space left" not in data["error"], data
        assert any(r.exc_info and r.exc_info[0] is OSError for r in caplog.records), "the traceback is in the log"
        assert [p.name for p in upload_dir.iterdir()] == [".incoming-probe"], "only the planted probe: the request's own dir is gone"

    def test_a_staged_file_has_the_mode_a_plain_write_gives_it(self, server, tmp_path):
        """The files are written like any other (the process umask), not as a private temporary
        file: the tools that read them run as the same user, but a mode of 0600 would still
        change what ``ls`` and a shared upload folder show."""
        base_url, upload_dir, _, _ = server
        plain = tmp_path / "plain.txt"
        plain.write_bytes(b"x")
        body, headers = _multipart_body([("a.gbk", GBK), ("b.gff3", b"##gff-version 3\n")])
        assert _raw_post(base_url, "/api/upload", headers, body)[0] == 200
        modes = {p.name: p.stat().st_mode & 0o777 for p in (upload_dir / "a").iterdir()}
        assert modes == {"a.gbk": plain.stat().st_mode & 0o777, "b.gff3": plain.stat().st_mode & 0o777}

    def test_the_incoming_directory_is_never_a_genome_to_run(self, server, monkeypatch):
        base_url, upload_dir, _, _ = server
        launched: list[dict] = []
        monkeypatch.setattr("funsuite_bgc_np.server.app.launch_pipeline_async", lambda **kw: launched.append(kw) or "job")
        (upload_dir / ".incoming-1-abc").mkdir()
        status, data, _ = _send(
            f"{base_url}/api/pipeline/start",
            body=json.dumps({"sample_name": "S1", "input_folder": str(upload_dir / ".incoming-1-abc")}).encode(),
            headers={"Content-Type": "application/json"},
        )
        assert status == 400 and "is not a staged genome" in data["error"] and launched == []

    def test_the_guards_of_t61_still_run_before_a_byte_is_read(self, server):
        base_url, upload_dir, _, _ = server
        body, headers = _multipart_body([("a.gbk", GBK)])
        for extra, status in (({"Origin": "http://evil.example"}, 403), ({"Host": "evil.example"}, 403)):
            sent = {**headers, **extra}
            host, port = urllib.parse.urlsplit(base_url).netloc.split(":")
            lines = ["POST /api/upload HTTP/1.1", f"Host: {sent.pop('Host', f'{host}:{port}')}"] + [f"{k}: {v}" for k, v in sent.items()]
            with socket.create_connection((host, int(port)), timeout=10) as sock:
                sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode() + body)
                answer = b""
                while piece := sock.recv(65536):
                    answer += piece
            assert answer.split()[1] == str(status).encode(), (extra, answer[:80])
        assert list(upload_dir.iterdir()) == []
        # No CORS header on any answer of the upload route.
        status, _, response_headers = _send(f"{base_url}/api/upload", body=body, headers={"Content-Type": headers["Content-Type"]})
        assert status == 200 and not any(k.lower().startswith("access-control-") for k in response_headers)


class TestStaleIncomingDirectories:
    def test_a_directory_left_by_a_server_that_is_gone_is_removed_at_start(self, tmp_path):
        import os
        import subprocess
        import sys

        from funsuite_bgc_np.server.app import INCOMING_PREFIX, sweep_stale_incoming

        gone = subprocess.Popen([sys.executable, "-c", "pass"])
        gone.wait()
        keep = [
            f"{INCOMING_PREFIX}{os.getpid()}-mine",  # this process (an upload may be running)
            f"{INCOMING_PREFIX}{os.getppid()}-parent",  # another process that is alive
            f"{INCOMING_PREFIX}notapid-x",
            "S1",
            ".launcher_inputs",
        ]
        for name in keep:
            (tmp_path / name).mkdir()
        (tmp_path / f"{INCOMING_PREFIX}{gone.pid}-file").write_text("a file is not a leftover upload", encoding="utf-8")
        stale = f"{INCOMING_PREFIX}{gone.pid}-abc"
        (tmp_path / stale).mkdir()
        (tmp_path / stale / "1.part").write_bytes(b"x" * 100)

        assert sweep_stale_incoming(tmp_path) == [stale]
        assert sorted(p.name for p in tmp_path.iterdir()) == sorted([*keep, f"{INCOMING_PREFIX}{gone.pid}-file"])


def _snapshot(root: Path) -> dict[str, tuple[int, int, str | None]]:
    """Every file and directory under ``root`` (and ``root``): ``(mtime_ns, size, sha256 of a file)``.
    A rewritten file changes its mtime or its bytes, and a temporary file made and renamed changes
    its directory's mtime, so two equal snapshots mean nothing was written."""
    state: dict[str, tuple[int, int, str | None]] = {}
    for path in [root, *sorted(root.rglob("*"))]:
        stat = path.lstat()
        digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        state[str(path.relative_to(root))] = (stat.st_mtime_ns, stat.st_size, digest)
    return state


def _age(path: Path, seconds: int = 1_000_000_000) -> None:
    """Give ``path`` a modification time far in the past, so any later write is visible."""
    os.utime(path, ns=(seconds * 10**9, seconds * 10**9))


class HeldServer:
    """The shipped server (``build_server``) whose accept loop does not run until ``release()`` (T514).

    The socket is listening from the start, so a client that connects now waits in the kernel's accept queue,
    exactly where a burst of connections waits while a busy server has not reached ``accept()`` yet."""

    def __init__(self, tmp_path: Path) -> None:
        self.httpd, self.base_url, self.upload_dir, self.jm, self.results_dir = build_server(tmp_path)
        self._loop: threading.Thread | None = None

    def release(self) -> None:
        self._loop = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._loop.start()

    def close(self) -> None:
        if self._loop is not None:  # shutdown() waits for a loop that was started
            self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def held_server(tmp_path):
    held = HeldServer(tmp_path)
    yield held
    held.close()


def _queue_connections(address: tuple[str, int], count: int) -> list[socket.socket]:
    """Open ``count`` TCP connections to a server whose accept loop is held and return them, not yet used.

    The connects do not block: a kernel that drops the SYN of a connection the full queue cannot take (Linux)
    completes it only once the loop runs, while one that finishes the handshake and resets it later (macOS) has
    already decided by the time ``connect_ex`` returns. Either way the outcome does not depend on the host's load."""
    sockets = []
    for _ in range(count):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setblocking(False)
        sock.connect_ex(address)
        sockets.append(sock)
    return sockets


def _get_json_on(sock: socket.socket, base_url: str, path: str, timeout: float = 20.0) -> tuple[int, object]:
    """``(status, parsed body)`` of one GET sent on a connection opened earlier by ``_queue_connections``."""
    if not select.select([], [sock], [], timeout)[1]:
        raise TimeoutError(f"the connection was not completed within {timeout} s")
    error = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
    if error:
        raise OSError(error, os.strerror(error))
    sock.setblocking(True)
    sock.settimeout(timeout)
    address = urllib.parse.urlsplit(base_url)
    connection = http.client.HTTPConnection(address.hostname, address.port, timeout=timeout)
    connection.sock = sock  # http.client opens no connection of its own when it has one
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def _get_on_queued_connections(
    sockets: list[socket.socket], base_url: str, path: str
) -> tuple[list[tuple[int, object]], list[str]]:
    """One thread per connection, all started together: ``(answers, errors)``. A request that fails names its thread
    and its error here; before T514 its thread died without a word and the test only counted 5 answers of 8."""
    answers: list[tuple[int, object]] = []
    errors: list[str] = []
    lock = threading.Lock()

    def get(index: int, sock: socket.socket) -> None:
        try:
            answer = _get_json_on(sock, base_url, path)
        except Exception as err:  # recorded, never lost with the thread
            with lock:
                errors.append(f"request {index}: {type(err).__name__}: {err}")
        else:
            with lock:
                answers.append(answer)
        finally:
            sock.close()

    threads = [threading.Thread(target=get, args=(index, sock)) for index, sock in enumerate(sockets)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return answers, errors


class TestListenBacklog:
    """T514: ``ThreadingHTTPServer`` listens with ``socketserver.TCPServer.request_queue_size`` = 5. The handler speaks
    HTTP/1.0 (a new connection per request) and a browser opens several at once, so while the accept loop is busy the
    sixth and later connections overflowed the kernel's queue and were lost (on macOS: reset after the handshake). The
    tests hold the accept loop, so the outcome is the queue's and not the host's load."""

    def test_the_shipped_server_is_the_standard_one_with_a_deeper_backlog(self):
        from http.server import ThreadingHTTPServer

        assert issubclass(FunSuiteHTTPServer, ThreadingHTTPServer)
        assert FunSuiteHTTPServer.request_queue_size == SERVER_LISTEN_BACKLOG
        assert SERVER_LISTEN_BACKLOG >= 128 > ThreadingHTTPServer.request_queue_size  # the stdlib's 5 lost connections
        assert {name for name in vars(FunSuiteHTTPServer) if not name.startswith("__")} == {"request_queue_size"}
        # what the server had before the class, still true: a daemon thread per connection, a reusable address
        assert FunSuiteHTTPServer.daemon_threads is True and FunSuiteHTTPServer.allow_reuse_address
        assert FunSuiteHTTPServer.address_family == socket.AF_INET

    def test_no_server_of_the_package_or_its_tests_is_built_from_the_standard_class(self):
        """The tests exercise what ships: a server built straight from ``ThreadingHTTPServer`` has the backlog of 5."""
        import re

        from funsuite_bgc_np.server import app as app_module

        pattern = re.compile(r"\bThreadingHTTPServer\(\(")
        files = sorted(Path(app_module.__file__).parent.rglob("*.py")) + sorted(Path(__file__).parent.glob("*.py"))
        assert files and [str(path) for path in files if pattern.search(path.read_text(encoding="utf-8"))] == []

    def test_connections_queued_while_the_accept_loop_is_held_are_all_answered(self, held_server):
        sockets = _queue_connections(held_server.httpd.server_address, 32)
        held_server.release()

        answers, errors = _get_on_queued_connections(sockets, held_server.base_url, "/api/health")

        assert errors == []
        assert [status for status, _ in answers] == [200] * 32
        assert {data["status"] for _, data in answers} == {"healthy"}


class TestOpeningASampleWritesNothing:
    """T151: ``GET /api/results`` merged the Chemical Structure, Chemical Classification and Bioactivity & Properties reports into ``fungi_bgc_consolidated.json`` and
    wrote it back, so the input of Snakemake's Chemical Structure, Chemical Classification and Bioactivity & Properties became newer than their outputs, the BGC Mining
    product depended on who had opened it, and a read-only tree logged a save that was never needed.
    The merge is now in memory; the web job alone writes the dataset, once, after Bioactivity & Properties."""

    server = TestServerEndpoints.server

    def test_opening_a_sample_serves_the_merged_dataset_and_changes_no_file_under_it(self, server):
        base_url, _, _, results_dir = server
        sample_dir, consolidated = _sample_tree(results_dir, "S1")
        (sample_dir / "chemical_structure" / "raichu").mkdir()
        (sample_dir / "chemical_structure" / "raichu" / "BGC_1_raichu_product.svg").write_text("<svg>p</svg>", encoding="utf-8")
        _age(consolidated)
        before = _snapshot(sample_dir)
        before_results_root = _snapshot(results_dir)

        status, data, _ = _send(f"{base_url}/api/results?sample=S1")

        assert status == 200
        bgc = data["bgcs"][0]
        assert bgc["structure_prediction"]["predicted_structure_smiles"] == "CC(=O)O"
        assert bgc["structure_prediction"]["raichu_product_svg_content"] == "<svg>p</svg>"
        assert bgc["chemical_classification"]["funsuite_rule_based_class"] == "NRP"
        assert bgc["bioactivity_properties"]["molecular_weight"] == 60.05
        assert _snapshot(sample_dir) == before  # content, size and mtime of every file and directory
        assert _snapshot(results_dir) == before_results_root
        assert "structure_prediction" not in json.loads(consolidated.read_text(encoding="utf-8"))["bgcs"][0]

    def test_a_report_that_points_out_of_its_tree_serves_its_own_drawing_and_never_the_file(self, server, tmp_path, caplog):
        """T248: `raichu_product_svg` / `raichu_pathway_svg` were read wherever they pointed, so an edited report made
        `GET /api/results` send any UTF-8 file the user can read."""
        base_url, _, _, results_dir = server
        sample_dir, _ = _sample_tree(results_dir, "S1")
        (sample_dir / "chemical_structure" / "raichu").mkdir()
        (sample_dir / "chemical_structure" / "raichu" / "BGC_1_raichu_product.svg").write_text("<svg>p</svg>", encoding="utf-8")
        secret = tmp_path / "secret.txt"
        secret.write_text("TOP SECRET", encoding="utf-8")
        prediction = STEP_REPORTS["chemical_structure/chemical_structure.json"]["predictions"][0]
        (sample_dir / "chemical_structure/chemical_structure.json").write_text(
            json.dumps({"predictions": [{**prediction, "raichu_product_svg": str(secret), "raichu_pathway_svg": str(secret)}]}),
            encoding="utf-8",
        )

        with caplog.at_level("WARNING"):
            status, data, _ = _send(f"{base_url}/api/results?sample=S1")

        assert status == 200
        assert "TOP SECRET" not in json.dumps(data)
        assert data["bgcs"][0]["structure_prediction"]["raichu_product_svg_content"] == "<svg>p</svg>"  # the tree's own
        assert "raichu_pathway_svg_content" not in data["bgcs"][0]["structure_prediction"]
        refused = [r.getMessage() for r in caplog.records if str(secret) in r.getMessage()]
        assert len(refused) == 2 and all("is not read" in message for message in refused)

    def test_what_is_served_is_what_the_web_job_embeds_in_the_dataset(self, server, tmp_path):
        """One merge, two callers: the opened sample and the job's dataset hold the same data."""
        base_url, _, _, results_dir = server
        _sample_tree(results_dir, "S1")
        _, job_consolidated = _sample_tree(tmp_path / "job", "S1")
        write_merged_dataset(job_consolidated)

        _, served, _ = _send(f"{base_url}/api/results?sample=S1")

        assert served == json.loads(merged_file(job_consolidated).read_text(encoding="utf-8"))

    def test_concurrent_opens_all_serve_the_same_dataset_and_write_nothing(self, held_server):
        """Eight opens of one sample. They are queued while the accept loop is held and answered once it runs, so the
        test no longer depends on how busy the host is (T514: with the standard class's backlog of 5, three of the
        eight were lost on a loaded Mac, whatever the sample). A request that fails is reported with its error."""
        sample_dir, consolidated = _sample_tree(held_server.results_dir, "S1")
        _age(consolidated)
        before = _snapshot(sample_dir)
        sockets = _queue_connections(held_server.httpd.server_address, 8)
        held_server.release()

        answers, errors = _get_on_queued_connections(sockets, held_server.base_url, "/api/results?sample=S1")

        assert errors == []
        assert len(answers) == 8 and {status for status, _ in answers} == {200}
        assert all(data == answers[0][1] for _, data in answers)
        assert _snapshot(sample_dir) == before

    def test_opening_never_calls_the_atomic_write(self, server, monkeypatch):
        base_url, _, _, results_dir = server
        _sample_tree(results_dir, "S1")

        def forbidden(path, data):
            raise AssertionError(f"GET /api/results wrote {path}")

        monkeypatch.setattr("funsuite_bgc_np.server.pipeline_runner._write_json_atomic", forbidden)
        status, data, _ = _send(f"{base_url}/api/results?sample=S1")
        assert status == 200 and data["bgcs"][0]["structure_prediction"]["bgc_id"] == "BGC_1"

    def test_a_read_only_results_tree_opens_without_a_warning_about_a_save_never_attempted(self, server, caplog):
        base_url, _, _, results_dir = server
        sample_dir, consolidated = _sample_tree(results_dir, "ro")
        locked = [consolidated, consolidated.parent, sample_dir]
        modes = {path: path.stat().st_mode for path in locked}
        try:
            consolidated.chmod(0o444)
            consolidated.parent.chmod(0o555)
            sample_dir.chmod(0o555)
            with caplog.at_level("DEBUG"):
                status, data, _ = _send(f"{base_url}/api/results?sample=ro")
        finally:
            for path in locked:  # unlock so that the temporary directory can be removed
                path.chmod(modes[path] & 0o7777)

        assert status == 200 and data["bgcs"][0]["structure_prediction"]["predicted_structure_smiles"] == "CC(=O)O"
        assert [r.getMessage() for r in caplog.records if r.levelname in ("WARNING", "ERROR")] == []
        assert not any("saved" in r.getMessage() for r in caplog.records)

    def test_a_report_that_cannot_be_merged_is_still_a_500_and_still_writes_nothing(self, server):
        base_url, _, _, results_dir = server
        sample_dir, consolidated = _sample_tree(results_dir, "half")
        (sample_dir / "chemical_classification/chemical_classification.json").write_text('{"classifications": [', encoding="utf-8")
        _age(consolidated)
        before = _snapshot(sample_dir)
        status, data, _ = _send(f"{base_url}/api/results?sample=half")
        assert status == 500 and "Chemical Classification report" in data["error"]
        assert _snapshot(sample_dir) == before

    def test_a_payload_embedded_by_an_older_web_run_is_kept_when_no_report_is_found(self, server):
        base_url, _, _, results_dir = server
        sample_dir = results_dir / "old_web_run"
        consolidated = sample_dir / "consolidated" / "fungi_bgc_consolidated.json"
        consolidated.parent.mkdir(parents=True)
        embedded = {"bgc_id": "BGC_1", "molecular_weight": 146.15}
        consolidated.write_text(
            json.dumps({"sample_id": "old_web_run", "bgcs": [{"consolidated_id": "BGC_1", "bioactivity_properties": embedded}]}),
            encoding="utf-8",
        )
        status, data, _ = _send(f"{base_url}/api/results?sample=old_web_run")
        assert status == 200 and data["bgcs"][0]["bioactivity_properties"] == embedded

    def test_load_merged_dataset_keeps_the_t116_contract_and_writes_nothing(self, tmp_path):
        from funsuite_bgc_np.server.pipeline_runner import EnrichmentError

        sample_dir, consolidated = _sample_tree(tmp_path)
        svg_dir = sample_dir / "chemical_structure" / "raichu"
        svg_dir.mkdir()
        (svg_dir / "BGC_1_raichu_product.svg").write_bytes(b"\xff\xfe\x00<svg")  # exists, not UTF-8
        (sample_dir / "chemical_classification/chemical_classification.json").write_text("{", encoding="utf-8")
        _age(consolidated)
        before = _snapshot(sample_dir)

        enrichment = load_merged_dataset(consolidated)

        assert [f.split(" report ")[0] for f in enrichment.failures] == ["Chemical Classification"]  # exists, cannot be merged
        assert len(enrichment.warnings) == 1 and "product diagram" in enrichment.warnings[0]  # unreadable diagram
        assert enrichment.save_error is None
        bgc = enrichment.data["bgcs"][0]
        assert "chemical_classification" not in bgc  # nothing of a failed step is merged
        assert bgc["structure_prediction"]["predicted_structure_smiles"] == "CC(=O)O"
        assert bgc["bioactivity_properties"]["molecular_weight"] == 60.05
        assert _snapshot(sample_dir) == before

        (sample_dir / "chemical_classification/chemical_classification.json").unlink()  # the step has not run: no failure
        assert load_merged_dataset(consolidated).failures == []
        assert load_merged_dataset(tmp_path / "gone.json").data == {}  # no file, nothing to merge

        consolidated.write_text('{"sample_id": "S1", "bgcs": [', encoding="utf-8")
        with pytest.raises(EnrichmentError, match="cannot be read"):
            load_merged_dataset(consolidated)

    def test_merge_step_reports_merges_into_the_dict_it_is_given_and_creates_no_file(self, tmp_path):
        sample_dir, consolidated = _sample_tree(tmp_path)
        listing = sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*"))
        data = {"sample_id": "S1", "bgcs": [{"consolidated_id": "BGC_1"}, {"consolidated_id": "BGC_2"}]}

        enrichment = merge_step_reports(data, sample_dir)

        assert enrichment.data is data
        assert data["bgcs"][0]["structure_prediction"]["bgc_id"] == "BGC_1"
        assert "structure_prediction" not in data["bgcs"][1]  # a BGC without a record keeps none
        assert sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*")) == listing

    def test_a_flat_legacy_dataset_is_merged_with_the_reports_beside_it(self, tmp_path):
        sample_dir, consolidated = _sample_tree(tmp_path)
        flat = sample_dir / "fungi_bgc_consolidated.json"
        flat.write_bytes(consolidated.read_bytes())
        consolidated.unlink()
        assert load_merged_dataset(flat).data["bgcs"][0]["structure_prediction"]["bgc_id"] == "BGC_1"

