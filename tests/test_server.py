"""Unit tests for FunSuite-BGC-NP client-server platform and REST API."""

from __future__ import annotations

import io
import json
import socket
import threading
import time
import urllib.error
import urllib.parse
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
from funsuite_bgc_np.server.pipeline_runner import enrich_consolidated_json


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
        assert "toucan" not in job.tools  # the Pfam-window classifier was removed
        assert "icsbgc" in job.tools
        assert "bgcmac" in job.tools
        # NPClassifier (T38) and ClassyFire (T39) are real REST calls and get a card each.
        assert "npclassifier" in job.tools
        assert job.tools["npclassifier"].step == 3
        assert "classyfire" in job.tools
        assert job.tools["classyfire"].step == 3
        # Step 4 runs PIKAChU and ADMET-AI (T40); no Deep-PK / Riedling predictor is wired (T11).
        assert "pikachu" in job.tools
        assert "admet_ai" in job.tools
        assert job.tools["admet_ai"].step == 4
        assert "deeppk" not in job.tools
        assert "riedling" not in job.tools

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

        yield f"http://127.0.0.1:{port}", upload_dir, jm, results_dir

        httpd.shutdown()
        httpd.server_close()

    def test_health_endpoint(self, server):
        base_url, _, _, _ = server
        with urllib.request.urlopen(f"{base_url}/api/health") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["status"] == "healthy"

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
        job = jm.create_job(
            job_id="job-zip-test",
            sample_name="sample_zip_test",
            input_path="/tmp/inputs",
            output_dir=str(results_dir / "sample_zip_test"),
        )
        jm.append_log("job-zip-test", "Pipeline initialized")
        jm.append_log("job-zip-test", "Step 1 complete")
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

    def test_download_nonexistent_sample_returns_404(self, server):
        base_url, _, _, _ = server
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(f"{base_url}/api/results/download?sample=does_not_exist")
        assert exc_info.value.code == 404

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
            except Exception as e:
                worker_error.append(str(e))

        t = threading.Thread(target=worker)
        t.start()
        t.join()

        assert not worker_error, f"Matplotlib thread worker crashed with: {worker_error}"
        assert backend_in_thread == ["agg"]


class TestEnrichmentAndEmptyServe:
    """Test clean empty serve initialization and Step 2-4 JSON enrichment."""

    def test_enrich_consolidated_json_with_step2_3_4(self, tmp_path):
        sample_dir = tmp_path / "results" / "test_fungus"
        cons_dir = sample_dir / "consolidated"
        cons_dir.mkdir(parents=True)
        cons_file = cons_dir / "fungi_bgc_consolidated.json"

        # Step 1 base data with consolidated_id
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
                    "mobilome": {"is_starship_linked": False, "distance_to_bgc": 0},
                }
            ],
        }
        cons_file.write_text(json.dumps(cons_data), encoding="utf-8")

        # Step 2 structure prediction
        struct_dir = sample_dir / "structures"
        svg_dir = struct_dir / "raichu"
        svg_dir.mkdir(parents=True)
        prod_svg = svg_dir / "BGC_001_scaffold_1_raichu_product.svg"
        prod_svg.write_text('<svg id="prod">Product SVG</svg>', encoding="utf-8")

        step2_file = struct_dir / "step2_predictions.json"
        step2_data = {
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
        step2_file.write_text(json.dumps(step2_data), encoding="utf-8")

        # Step 3 chemical classification
        class_dir = sample_dir / "classification"
        class_dir.mkdir(parents=True)
        step3_file = class_dir / "step3_chemical_classifications.json"
        step3_data = {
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
        step3_file.write_text(json.dumps(step3_data), encoding="utf-8")

        # Step 4 bioactivity
        bio_dir = sample_dir / "bioactivity"
        bio_dir.mkdir(parents=True)
        step4_file = bio_dir / "step4_bioactivity_properties.json"
        step4_data = {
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
        step4_file.write_text(json.dumps(step4_data), encoding="utf-8")

        # Execute enrichment
        enrich_consolidated_json(cons_file)

        # Verify enrichment into consolidated JSON
        enriched = json.loads(cons_file.read_text(encoding="utf-8"))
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

    def _upload_tsv(self, base_url: str, sample: str, content: bytes, filename: str = "proteins.fasta.tsv"):
        body, ctype = _multipart(filename, content)
        return _request(
            f"{base_url}/api/upload/interproscan-tsv?sample={urllib.parse.quote(sample)}",
            body=body,
            content_type=ctype,
        )

    def test_availability_endpoint_reports_the_server_checks(self, server, monkeypatch):
        base_url, _, _, _ = server
        report = {
            "cassis": {"ready": True, "errors": []},
            "smips": {
                "interproscan_ready": False,
                "interproscan_errors": ["no container engine"],
                "tsv_ready": True,
                "tsv_errors": [],
            },
        }
        monkeypatch.setattr("funsuite_bgc_np.server.app.launcher_tool_availability", lambda: report)
        status, data = _request(f"{base_url}/api/tools/availability")
        assert status == 200 and data == {"tools": report}

    def test_interproscan_tsv_is_stored_outside_the_genome_folder(self, server):
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        status, data = self._upload_tsv(base_url, "S1", (IPR_ROW + "\n" + IPR_ROW + "\n").encode("utf-8"))
        assert status == 200, data
        assert (data["rows"], data["proteins"], data["sample_name"]) == (2, 1, "S1")
        assert (upload_dir / ".launcher_inputs" / "S1" / "interproscan.tsv").is_file()
        assert list((upload_dir / "S1").iterdir()) == []  # no mining tool ever sees it

    def test_interproscan_tsv_upload_rejections(self, server):
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        good = (IPR_ROW + "\n").encode("utf-8")
        assert self._upload_tsv(base_url, "missing", good)[0] == 404
        assert self._upload_tsv(base_url, "../S1", good)[0] == 400
        assert self._upload_tsv(base_url, "S1", good, filename="proteins.txt")[0] == 400
        status, data = self._upload_tsv(base_url, "S1", b"G1\tPfam\tPF00109\n")
        assert status == 400 and "11 to 15" in data["error"]
        assert not (upload_dir / ".launcher_inputs").exists()

    def test_a_new_genome_upload_drops_the_tsv_of_an_earlier_one(self, server):
        base_url, upload_dir, _, _ = server
        body, ctype = _multipart("S2.gbk", b"LOCUS       S2 100 bp DNA linear BCT 01-JAN-2026\n//\n")
        assert _request(f"{base_url}/api/upload", body=body, content_type=ctype)[0] == 200
        assert self._upload_tsv(base_url, "S2", (IPR_ROW + "\n").encode("utf-8"))[0] == 200
        assert _request(f"{base_url}/api/upload", body=body, content_type=ctype)[0] == 200
        assert not (upload_dir / ".launcher_inputs" / "S2" / "interproscan.tsv").exists()

    def test_pipeline_start_refuses_tool_locations_and_paths(self, server, launched, tmp_path):
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        for field, value in (
            ("smips_interproscan", "/opt/interproscan"),
            ("interproscan_tsv", "/etc/passwd"),
            ("cassis_meme_bin_dir", "/tmp/evil/bin"),
            ("cassis_anchors_file", "/etc/hosts"),
        ):
            payload = {"sample_name": "S1", "input_folder": str(upload_dir / "S1"), "tools": "smips", field: value}
            status, data = _request(f"{base_url}/api/pipeline/start", payload=payload)
            assert status == 400 and field in data["error"], field
        assert launched == []

    def test_pipeline_start_forwards_the_smips_and_cassis_inputs(self, server, launched):
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        assert self._upload_tsv(base_url, "S1", (IPR_ROW + "\n").encode("utf-8"))[0] == 200
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "Renamed", "input_folder": str(upload_dir / "S1")}

        status, _ = _request(start, payload={**base, "tools": "antismash,smips,cassis",
                                             "smips_input": "uploaded_tsv", "cassis_anchor_source": "smips"})
        assert status == 200
        assert launched[-1]["tools"] == "antismash,cassis,smips"
        assert launched[-1]["smips_interproscan_tsv"] == (upload_dir / ".launcher_inputs" / "S1" / "interproscan.tsv").resolve()
        assert launched[-1]["cassis_anchors_from_smips"] is True and launched[-1]["cassis_anchors"] is None

        status, _ = _request(start, payload={**base, "tools": "cassis", "cassis_anchor_source": "ids",
                                             "cassis_anchors": "AFUA_6G09660, AFUA_5G02660\nAFUA_1G00010"})
        assert status == 200
        assert launched[-1]["cassis_anchors"] == ["AFUA_6G09660", "AFUA_5G02660", "AFUA_1G00010"]
        assert launched[-1]["cassis_anchors_from_smips"] is False

        status, _ = _request(start, payload={**base, "tools": "smips"})  # the server's InterProScan
        assert status == 200 and launched[-1]["smips_interproscan_tsv"] is None

    def test_pipeline_start_refuses_smips_and_cassis_without_their_inputs(self, server, launched):
        base_url, upload_dir, _, _ = server
        (upload_dir / "S1").mkdir()
        start = f"{base_url}/api/pipeline/start"
        base = {"sample_name": "S1", "input_folder": str(upload_dir / "S1")}
        refusals = [
            ({"tools": "smips", "smips_input": "uploaded_tsv"}, "none was uploaded"),
            ({"tools": "smips", "smips_input": "/opt/ipr"}, "smips_input must be one of"),
            ({"tools": "cassis"}, "CASSIS needs anchor genes"),
            ({"tools": "cassis", "cassis_anchor_source": "smips"}, "select SMIPS too"),
            ({"tools": "cassis", "cassis_anchor_source": "ids", "cassis_anchors": ""}, "at least one anchor"),
            ({"tools": "cassis", "cassis_anchor_source": "ids", "cassis_anchors": ["bad__id"]}, "rejected by cassis.pl"),
        ]
        for extra, message in refusals:
            status, data = _request(start, payload={**base, **extra})
            assert status == 400 and message in data["error"], (extra, data)
        assert launched == []


def test_tool_ids_of_smips_and_cassis_are_separate_cards() -> None:
    from funsuite_bgc_np.server.pipeline_runner import JobPipelineReporter

    reporter = JobPipelineReporter.__new__(JobPipelineReporter)
    assert reporter._map_tool_id("SMIPS (S1)") == "smips"
    assert reporter._map_tool_id("CASSIS (S1)") == "cassis"
    job = JobManager().create_job("j", "S1", "/in", "/out")
    assert {"smips", "cassis"} <= set(job.tools)


def test_launcher_availability_comes_from_the_preflight_checks(monkeypatch) -> None:
    from funsuite_bgc_np.server import pipeline_runner

    health = {
        "cassis": {"ready": False, "errors": ["perl modules missing"]},
        "smips": {"ready": False, "errors": ["InterProScan not installed"]},
    }
    monkeypatch.setattr(pipeline_runner, "check_tool_health", lambda tool: health[tool])
    monkeypatch.setattr(pipeline_runner, "smips_perl_problems", lambda: [])
    assert pipeline_runner.launcher_tool_availability() == {
        "cassis": {"ready": False, "errors": ["perl modules missing"]},
        "smips": {
            "interproscan_ready": False,
            "interproscan_errors": ["InterProScan not installed"],
            "tsv_ready": True,
            "tsv_errors": [],
        },
    }


class TestWorkerAnchorTools:
    """The web runner's Step 1 pre-flight and forwarding for SMIPS and CASSIS (T70)."""

    @pytest.fixture
    def worker(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.server import pipeline_runner

        record: dict = {"preflight": [], "prepare_smips": [], "discover": []}
        monkeypatch.setattr(
            pipeline_runner, "_preflight", lambda jm, jid, rep, step, tools: record["preflight"].append(list(tools))
        )
        monkeypatch.setattr(pipeline_runner, "prepare_smips", lambda **kw: record["prepare_smips"].append(kw))

        def fake_discover(genomes, **kwargs):
            record["discover"].append(kwargs)
            raise RuntimeError("stopped after the Step 1 dispatch")

        monkeypatch.setattr(pipeline_runner, "discover_bgcs", fake_discover)
        jm = JobManager()

        def run(job_id: str, **kwargs):
            # The reporter writes logs/run-<second>-<pid>/ under the working directory: one each.
            (tmp_path / job_id).mkdir()
            monkeypatch.chdir(tmp_path / job_id)
            jm.create_job(job_id, "S1", str(tmp_path), str(tmp_path / "results"))
            pipeline_runner.run_pipeline_worker(
                job_id, "S1", tmp_path, tmp_path / "results", skip_bigscape=True, skip_mibig_blast=True,
                job_manager=jm, **kwargs,
            )
            return jm.get_job(job_id)

        return run, record

    def test_smips_on_a_tsv_is_verified_without_interproscan_and_forwarded(self, worker, tmp_path):
        run, record = worker
        tsv = tmp_path / "interproscan.tsv"
        tsv.write_text(IPR_ROW + "\n", encoding="utf-8")
        job = run("j1", tools="smips,cassis", smips_interproscan_tsv=tsv, cassis_anchors_from_smips=True)
        assert record["preflight"] == [["cassis", "consolidate"]]  # no InterProScan gate for smips
        assert record["prepare_smips"][0]["interproscan_tsv"] == tsv
        kwargs = record["discover"][0]
        assert kwargs["tools"] == "smips,cassis"
        assert kwargs["smips_interproscan_tsv"] == str(tsv)
        assert kwargs["cassis_anchors_from_smips"] is True and kwargs["cassis_anchors"] is None
        assert job.status == "failed" and "stopped after the Step 1 dispatch" in job.error_message

    def test_smips_on_the_server_interproscan_is_gated_like_the_cli(self, worker):
        run, record = worker
        run("j2", tools="smips")
        assert record["preflight"] == [["smips", "consolidate"]] and record["prepare_smips"] == []
        assert record["discover"][0]["smips_interproscan_tsv"] is None

    def test_cassis_without_anchors_fails_before_any_tool_runs(self, worker):
        run, record = worker
        job = run("j3", tools="cassis")
        assert job.status == "failed" and "CASSIS needs anchor genes" in job.error_message
        job = run("j4", tools="cassis", cassis_anchors_from_smips=True)
        assert job.status == "failed" and "SMIPS is not part of this run" in job.error_message
        assert record["discover"] == []
        job = run("j5", tools="cassis", cassis_anchors=["AFUA_6G09660"])
        assert record["discover"][0]["cassis_anchors"] == ["AFUA_6G09660"]
