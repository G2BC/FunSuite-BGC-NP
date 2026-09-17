"""Unit tests for FunSuite-BGC-NP client-server platform and REST API."""

from __future__ import annotations

import io
import json
import socket
import threading
import time
import urllib.error
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from funsuite_bgc_np.server import (
    FunSuiteServerHandler,
    JobManager,
    is_allowed_step1_file,
)


class TestExtensionValidation:
    """Test strict Step 1 upload file extension validation."""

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
            assert is_allowed_step1_file(fn) is True, f"Expected {fn} to be allowed"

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
            assert is_allowed_step1_file(fn) is False, f"Expected {fn} to be rejected"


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
        assert job.current_step == 1
        assert len(job.tools) == 20

        # Start job
        jm.start_job("test-job-01")
        assert job.status == "running"
        assert len(job.logs) >= 1

        # Advance step & update tools
        jm.set_current_step("test-job-01", 2, 45)
        assert job.current_step == 2
        assert job.progress_percent == 45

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


def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        return s.getsockname()[1]


class TestServerEndpoints:
    """Integration test for HTTP server and REST endpoints."""

    @pytest.fixture
    def server(self, tmp_path):
        port = get_free_port()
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

        httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
        server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        server_thread.start()

        yield f"http://127.0.0.1:{port}", upload_dir, jm

        httpd.shutdown()
        httpd.server_close()

    def test_health_endpoint(self, server):
        base_url, _, _ = server
        with urllib.request.urlopen(f"{base_url}/api/health") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["status"] == "healthy"

    def test_samples_endpoint(self, server):
        base_url, _, _ = server
        with urllib.request.urlopen(f"{base_url}/api/samples") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert "samples" in data
            assert any(s["id"] == "demo_sample" for s in data["samples"])

    def test_upload_rejects_json(self, server):
        base_url, _, _ = server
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
        base_url, upload_dir, _ = server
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

    def test_pipeline_status_and_logs(self, server):
        base_url, _, jm = server
        job = jm.create_job("job-live", "TestLive", "/in", "/out")
        jm.start_job("job-live")
        jm.append_log("job-live", "Step 1 started")

        with urllib.request.urlopen(f"{base_url}/api/pipeline/status?job_id=job-live") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["status"] == "running"
            assert data["job"]["id"] == "job-live"

        with urllib.request.urlopen(f"{base_url}/api/pipeline/logs?job_id=job-live&offset=0") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert any("Step 1 started" in l for l in data["lines"])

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
            except Exception as e:
                worker_error.append(str(e))

        t = threading.Thread(target=worker)
        t.start()
        t.join()

        assert not worker_error, f"Matplotlib thread worker crashed with: {worker_error}"
        assert backend_in_thread == ["agg"]

