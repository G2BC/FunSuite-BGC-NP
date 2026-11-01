"""scripts/starbase_batch/batch_driver.py: the batch over the curated Starbase Starships goes on past every failure, resumes, refuses a stray
--only word and stops on request.

The driver runs against a stand-in of the FunSuite job API on 127.0.0.1 (no pipeline, no Docker, no tool runs); POLL_SECONDS is cut so a
Starship ends in a few hundredths of a second.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import signal
import sys
import threading
from collections import namedtuple
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import pytest

from funsuite_bgc_np.server.app import FunSuiteHTTPServer

DRIVER = Path(__file__).resolve().parents[1] / "scripts" / "starbase_batch" / "batch_driver.py"
# completed / failed (the job fails) / refused (HTTP 400 at start) / missing (no genome in the export)
BEHAVIOUR = {"S1": "completed", "S2": "failed", "S3": "refused", "S4": "missing", "S5": "completed"}


def _load():
    spec = importlib.util.spec_from_file_location("starbase_batch_driver", DRIVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.POLL_SECONDS = 0.01
    return module


def _handler(batch, state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, code, payload):
            body = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.startswith("/api/health"):
                return self.send(200, {"status": "healthy", "version": "stub", "commit": "stub", "cpus": 4, "env_warning": None})
            if self.path.startswith("/api/pipeline/logs"):
                return self.send(200, {"lines": ["the job's log"]})
            job = state["jobs"][self.path.split("job_id=")[1]]
            job["polls"] += 1
            sample = job["sample"]
            if state.get("stop_during") == sample:
                (batch.dir / "STOP").write_text("")
            if job["polls"] < 2:
                return self.send(200, {"status": "running", "job": {}})
            if BEHAVIOUR[sample] == "completed":
                out = batch.results / sample / "h_final_output"
                out.mkdir(parents=True, exist_ok=True)
                (out / f"{sample}.json").write_text("{}")
                (out / f"{sample}.genome_summary.tsv").write_text(f"sample\tgenes_kept\n{sample}\t3\n")
                return self.send(200, {"status": "completed", "job": {"stage_status": {"gene-prediction": {"level": "complete"}}}})
            return self.send(200, {"status": "failed", "job": {"error_message": "InterProScan exited 1", "stage_status": {"bgc-annotate": {"level": "failed"}}}})

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.path == "/api/upload":
                name = body.split(b'filename="')[1].split(b'"')[0].decode().rsplit(".", 1)[0]
                (batch.results / name).mkdir(parents=True, exist_ok=True)
                return self.send(200, {"sample_name": name, "staging_dir": str(batch.uploads / name)})
            if self.path == "/api/pipeline/start":
                data = json.loads(body)
                state["options"] = data
                if BEHAVIOUR[data["sample_name"]] == "refused":
                    return self.send(400, {"error": "Step 0 input guard: two records in one file"})
                job_id = f"job-{len(state['jobs']) + 1}"
                state["jobs"][job_id] = {"sample": data["sample_name"], "polls": 0}
                state["started"].append(data["sample_name"])
                return self.send(200, {"job_id": job_id})
            return self.send(200, {"success": True})

    return Handler


@pytest.fixture
def run(tmp_path, monkeypatch):
    """run(*args) runs the driver's main() against the stand-in and returns (module, state, batch dir)."""
    export = tmp_path / "export"
    rows = ["accession\tpath\tbytes\tsha256\tsequence_length\tsequence_sha256"]
    for i, sample in enumerate(BEHAVIOUR, start=1):
        if BEHAVIOUR[sample] != "missing":
            (export / "genomes" / sample).mkdir(parents=True)
            (export / "genomes" / sample / f"{sample}.gbk").write_text("LOCUS x\n//\n")
        rows.append(f"{sample}\tgenomes/{sample}/{sample}.gbk\t10\tx\t{i * 1000}\tx")
    (export / "MANIFEST.tsv").write_text("\n".join(rows) + "\n")
    ids = tmp_path / "ids.txt"
    ids.write_text("# test list\n" + "\n".join(BEHAVIOUR) + "\n")
    batch_dir = tmp_path / "batch"
    state: dict = {"jobs": {}, "started": []}
    handlers = (signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM))

    def go(*args: str):
        module = _load()

        class StubBatch(module.Batch):
            def start_server(self):
                self._stub = FunSuiteHTTPServer(("127.0.0.1", 0), _handler(self, state))
                self.base = f"http://127.0.0.1:{self._stub.server_address[1]}"
                threading.Thread(target=self._stub.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
                self.server = type("Process", (), {"pid": 0, "poll": lambda _self: None})()
                return True

            def stop_server(self):
                if getattr(self, "_stub", None):
                    self._stub.shutdown()
                    self._stub.server_close()
                    self._stub = None
                self.server = None

            def docker_ready(self):
                return True

        monkeypatch.setattr(module, "Batch", StubBatch)
        monkeypatch.setattr(module.shutil, "which", lambda name: "/usr/bin/docker" if name == "docker" else None)
        monkeypatch.setattr(module.shutil, "disk_usage", lambda path: namedtuple("Usage", "total used free")(1 << 50, 0, 1 << 50))
        monkeypatch.setattr(module, "environment_record", lambda export=None: {"recorded": "now", "system": {}, "funsuite": {}, "environments": {},
                                                                             "upstream_clones": {}, "databases_and_models": {}})
        monkeypatch.setattr(sys, "argv", ["batch_driver.py", "--batch-dir", str(batch_dir), "--export", str(export), "--ids", str(ids), *args])
        try:
            return module.main()
        finally:
            signal.signal(signal.SIGINT, handlers[0])  # main() ignores both while it cleans up
            signal.signal(signal.SIGTERM, handlers[1])

    yield go, state, batch_dir


def _table(path: Path) -> dict[str, dict[str, str]]:
    with path.open(newline="") as handle:
        return {row["sample"]: row for row in csv.DictReader(handle, delimiter="\t")}


def test_a_failed_starship_is_recorded_and_the_batch_goes_on(run):
    go, state, batch_dir = run
    assert go("--cpus", "8") == 0  # 8 asked, the server offers 4: the job gets 4 on any machine (a CI runner has 2 cores)
    summary = _table(batch_dir / "summary.tsv")
    assert {s: r["status"] for s, r in summary.items()} == {"S1": "completed", "S2": "failed", "S3": "failed", "S4": "failed", "S5": "completed"}
    failed = _table(batch_dir / "failed.tsv")
    assert failed["S2"]["detail"] == "job failed: InterProScan exited 1 [steps: bgc-annotate failed]"
    assert failed["S3"]["detail"].startswith("refused at start (HTTP 400)")
    assert failed["S4"]["detail"] == "no genome file in the export for S4"
    assert state["started"] == ["S1", "S2", "S5"]  # the shortest first; S3 refused at start, S4 never sent
    assert state["options"]["deeptmhmm2"] is False and state["options"]["gene_prediction"] is True and state["options"]["cpus"] == 4
    assert list(_table(batch_dir / "collected" / "batch_genome_summary.tsv")) == ["S1", "S5"]
    assert (batch_dir / "logs" / "jobs" / "S2.log").read_text() == "the job's log\n"
    assert not (batch_dir / "batch.pid").exists()


def test_a_rerun_skips_completed_and_failed_starships_and_retry_failed_runs_the_failed_again(run):
    go, state, batch_dir = run
    go()
    go()
    assert state["started"] == ["S1", "S2", "S5"]  # nothing new
    go("--retry-failed", "--only", "S2")
    assert state["started"] == ["S1", "S2", "S5", "S2"]
    assert [p.name.split("-")[0] for p in (batch_dir / "attempts").iterdir()] == ["S2"]  # the earlier tree, moved aside
    assert _table(batch_dir / "summary.tsv")["S1"]["status"] == "completed"  # --only never narrows the summary


def test_an_only_accession_not_in_the_list_is_refused_before_anything_is_made(run):
    go, state, batch_dir = run
    with pytest.raises(SystemExit, match="Not started: not in ids.txt: # first check"):
        go("--only", "S1", "#", "first", "check")
    assert not batch_dir.exists() and state["started"] == []


def test_a_stop_file_ends_the_batch_after_the_running_starship(run):
    go, state, batch_dir = run
    state["stop_during"] = "S1"
    go()
    summary = _table(batch_dir / "summary.tsv")
    assert summary["S1"]["status"] == "completed" and summary["S2"]["status"] == "not run"
    assert not (batch_dir / "STOP").exists()


def test_the_time_left_is_fitted_on_length_not_a_per_base_rate():
    module = _load()
    batch = object.__new__(module.Batch)
    batch.timings = [(10_000, 20.0), (20_000, 25.0), (40_000, 35.0), (80_000, 55.0), (160_000, 95.0)]
    assert batch.hours_left([100_000, 100_000]) == pytest.approx(2 * (15 + 100_000 * 0.0005) / 60)  # 15 min + 0.5 min per kb
    batch.timings = []
    assert batch.hours_left([100_000]) == 0.0


def test_the_environment_record_reads_as_one_table_per_part_and_names_no_path():
    module = _load()
    record = {
        "recorded": "2026-11-01 16:37:02 +0100",
        "system": {"macos": "27.2 (26B123)", "chip": "Apple M5"},
        "funsuite": {"funsuite_version": "0.1.0", "funsuite_commit": "abc", "funsuite_dirty": False},
        "environments": {"funsuite-antismash": {"antismash": "8.0.4"}, "funsuite-kcb": {}},
        "upstream_clones": {"cassis": "aacb854084"},
        "databases_and_models": {"merops": {"tool": "merops", "release": "12.5"}},
    }
    text = module.environment_markdown(record)
    assert "| macOS | 27.2 (26B123) |" in text and "| FunSuite-BGC-NP | 0.1.0, commit abc, uncommitted changes: False |" in text
    assert "| funsuite-antismash | antismash 8.0.4 |" in text and "| funsuite-kcb | none of the listed packages |" in text
    assert "| merops | tool merops, release 12.5 |" in text and "/" not in text.split("## Upstream clones")[1].replace("| --- |", "")
