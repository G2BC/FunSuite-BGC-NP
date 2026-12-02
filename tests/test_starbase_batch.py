"""scripts/starbase_batch/batch_driver.py: the batch over the curated Starbase Starships goes on past every failure, resumes, refuses a stray
--only word and stops on request, one Starship at a time or several at once (--workers), on macOS or Linux, from the curated list or the whole export (--whole-export).

The driver runs against stand-ins of the FunSuite job API on 127.0.0.1, one for each worker (no pipeline, no container engine, no tool runs);
POLL_SECONDS and WAIT_SECONDS are cut so a Starship ends in a few hundredths of a second, and every run asks for --cpus 8 whatever the host has.
The Linux record is read from injected file contents and command outputs, never from this host's /proc.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections import namedtuple
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from types import SimpleNamespace

import pytest

from funsuite_bgc_np.server.app import FunSuiteHTTPServer

DRIVER = Path(__file__).resolve().parents[1] / "scripts" / "starbase_batch" / "batch_driver.py"
RUN_BATCH = DRIVER.with_name("run_batch.sh")  # the file the launcher tests copy
# completed / failed (the job fails) / refused (HTTP 400 at start) / missing (no genome in the export) / hang (never ends: only a cancel does) /
# server_dies (the worker's server stops answering during the job)
BEHAVIOUR = {"S1": "completed", "S2": "failed", "S3": "refused", "S4": "missing", "S5": "completed"}
BOTH = {"S1", "S2"}  # the two Starships the first two workers take: state["barrier_samples"] holds both until each has seen the other running


def _load():
    spec = importlib.util.spec_from_file_location("starbase_batch_driver", DRIVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.POLL_SECONDS = 0.01
    module.WAIT_SECONDS = 0.01
    return module


def _handler(batch, state, worker):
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
            behaviour = state["behaviour"][sample]
            if job["polls"] == 1:
                with state["lock"]:
                    state["active"].add(sample)
                    state["max_active"] = max(state["max_active"], len(state["active"]))
                if sample in state["barrier_samples"]:
                    try:
                        state["barrier"].wait()  # the other Starship is running too
                    except threading.BrokenBarrierError:  # the other never came: the fixture fails the test, it never hangs
                        state["broken_barrier"].append(sample)
                if state.get("stop_during") == sample:
                    (batch.dir / "STOP").write_text("")
                if state.get("interrupt_during") == sample:
                    signal.raise_signal(signal.SIGINT)
                if behaviour == "server_dies":
                    threading.Thread(target=worker.crash).start()
            if behaviour == "hang" and time.monotonic() - job["since"] > state["hang_limit_s"]:  # no cancel came: fail, never hang the run
                return self.send(200, {"status": "failed", "job": {"error_message": "stand-in: a hanging job was never cancelled"}})
            if behaviour in ("hang", "server_dies") or job["polls"] < 2:
                return self.send(200, {"status": "running", "job": {}})
            with state["lock"]:
                state["active"].discard(sample)
            if behaviour == "completed":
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
                return self.send(200, {"sample_name": name, "staging_dir": str(batch.dir / "uploads" / name)})
            if self.path == "/api/pipeline/start":
                data = json.loads(body)
                state["options"] = data
                if state["behaviour"][data["sample_name"]] == "refused":
                    return self.send(400, {"error": "Gene Prediction input guard: two records in one file"})
                with state["lock"]:
                    job_id = f"job-{len(state['jobs']) + 1}"
                    state["jobs"][job_id] = {"sample": data["sample_name"], "polls": 0, "since": time.monotonic()}
                    state["started"].append(data["sample_name"])
                return self.send(200, {"job_id": job_id})
            if self.path == "/api/pipeline/stop":
                state["cancelled"].append(json.loads(body)["job_id"])
            return self.send(200, {"success": True})

    return Handler


@pytest.fixture
def run(tmp_path, monkeypatch):
    """(go, state, batch dir): go(*args) runs the driver's main() against stand-in servers; state is what they saw and what they are told to do."""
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
    (tmp_path / "tmp").mkdir()
    monkeypatch.setenv("TMPDIR", str(tmp_path / "tmp"))
    state: dict = {
        "jobs": {}, "started": [], "behaviour": dict(BEHAVIOUR), "lock": threading.Lock(), "active": set(), "max_active": 0, "cancelled": [],
        "barrier_samples": set(), "barrier": threading.Barrier(2, timeout=60), "broken_barrier": [], "hang_limit_s": 120, "server_starts": 0, "server_stops": 0, "engine": "native", "engine_probes": [],
        "free_gb": {},  # a path -> the GB the stand-in disk says are free there
        "export": export, "ids": ids, "listed": None,  # the files the run reads, and the list the environment record was given
    }
    handlers = (signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM))

    def go(*args: str):
        module = _load()

        class StubWorker(module.Worker):
            def start_server(self):
                state["server_starts"] += 1
                if state.get("start_fails") == state["server_starts"]:  # this start-up is interrupted, or fails
                    if state.get("start_interrupted"):
                        raise KeyboardInterrupt
                    return False
                self._stub = FunSuiteHTTPServer(("127.0.0.1", 0), _handler(self.batch, state, self))
                self.base = f"http://127.0.0.1:{self._stub.server_address[1]}"
                threading.Thread(target=self._stub.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
                self.server = type("Process", (), {"pid": 0, "poll": lambda _self: None})()
                return True

            def health(self):  # only this worker's own stand-in answers: whatever listens on the real port (a real batch, a real server) is never asked
                return super().health() if getattr(self, "_stub", None) else None

            def stop_server(self):
                if getattr(self, "_stub", None):
                    state["server_stops"] += 1
                    self._stub.shutdown()
                    self._stub.server_close()
                    self._stub = None
                self.server = None

            def crash(self):  # the server process dies in the middle of a job
                stub, self._stub = self._stub, None
                self.server = type("Process", (), {"pid": 0, "poll": lambda _self: 1, "returncode": 1})()
                stub.shutdown()
                stub.server_close()

        class StubBatch(module.Batch):
            def engine_ready(self):
                state["engine_probes"].append(self.engine)
                return True

        def disk_usage(path):
            free = state["free_gb"].get(str(path), 1 << 40)  # the GB free at exactly this path, else plenty
            return namedtuple("Usage", "total used free")(1 << 50, 0, int(free * 1e9))

        monkeypatch.setattr(module, "Worker", StubWorker)
        monkeypatch.setattr(module, "Batch", StubBatch)
        monkeypatch.setattr(module, "interproscan_execution", lambda: (state["engine"], f"install record: container_engine {state['engine']!r}"))
        monkeypatch.setattr(module, "raise_open_files_limit", lambda *a, **k: None)
        monkeypatch.setattr(module.shutil, "which", lambda name: f"/usr/bin/{name}" if name in state.get("on_path", ("docker", "podman")) else None)
        monkeypatch.setattr(module.shutil, "disk_usage", disk_usage)
        def environment_record(export=None, batch_dir=None, listed=None):
            state["listed"] = listed
            return {"recorded": "now", "system": {}, "funsuite": {}, "environments": {}, "upstream_clones": {}, "databases_and_models": {}}

        monkeypatch.setattr(module, "environment_record", environment_record)
        extra = [] if "--cpus" in args else ["--cpus", "8"]  # 8 asked, the stand-in server offers 4: the job gets 4 on any machine (CI has 2 cores)
        list_args = [] if "--whole-export" in args else ["--ids", str(ids)]  # the two ways to name the Starships exclude each other
        monkeypatch.setattr(sys, "argv", ["batch_driver.py", "--batch-dir", str(batch_dir), "--export", str(export), *list_args, *extra, *args])
        try:
            return module.main()
        finally:
            signal.signal(signal.SIGINT, handlers[0])  # main() ignores both while it cleans up
            signal.signal(signal.SIGTERM, handlers[1])

    yield go, state, batch_dir
    # A loaded machine (a 2-core CI runner, a Mac running a batch) made a worker come late once: the barrier then broke and a
    # hanging job, which only a Ctrl-C ends, kept the whole test run waiting for hours. Both now end the test with a message.
    assert not state["broken_barrier"], f"the two workers did not run at once within 60 s: {state['broken_barrier']}"


def _table(path: Path) -> dict[str, dict[str, str]]:
    with path.open(newline="") as handle:
        return {row["sample"]: row for row in csv.DictReader(handle, delimiter="\t")}


def _statuses(batch_dir: Path) -> dict[str, str]:
    return {sample: row["status"] for sample, row in _table(batch_dir / "summary.tsv").items()}


# ---------------------------------------------------------------- one Starship at a time (the macOS behaviour, unchanged)


def test_a_failed_starship_is_recorded_and_the_batch_goes_on(run):
    go, state, batch_dir = run
    assert go() == 0
    assert _statuses(batch_dir) == {"S1": "completed", "S2": "failed", "S3": "failed", "S4": "failed", "S5": "completed"}
    failed = _table(batch_dir / "failed.tsv")
    assert failed["S2"]["detail"] == "job failed: InterProScan exited 1 [steps: bgc-annotate failed]"
    assert failed["S3"]["detail"].startswith("refused at start (HTTP 400)")
    assert failed["S4"]["detail"] == "no genome file in the export for S4"
    assert state["started"] == ["S1", "S2", "S5"]  # the shortest first; S3 refused at start, S4 never sent
    assert state["options"]["deeptmhmm2"] is False and state["options"]["gene_prediction"] is True and state["options"]["cpus"] == 4
    assert list(_table(batch_dir / "collected" / "batch_genome_summary.tsv")) == ["S1", "S5"]
    assert (batch_dir / "logs" / "jobs" / "S2.log").read_text() == "the job's log\n"
    assert not (batch_dir / "batch.pid").exists()
    log = (batch_dir / "logs" / "driver.log").read_text()
    assert "worker" not in log and "[1/5] S1: starting (1,000 bp)" in log  # one worker: the log is what v0.1.0 wrote
    assert _table(batch_dir / "status.tsv")["S1"]["detail"] == "every step complete; 0 warning(s)"
    assert state["server_starts"] == 1 and (batch_dir / "uploads").is_dir() and (batch_dir / "server_cwd").is_dir()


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


# ---------------------------------------------------------------- the list: curated_ids.txt, a file named by --ids, or every accession of the export


def test_whole_export_runs_every_accession_of_the_manifest_whatever_an_ids_file_holds(run):
    go, state, batch_dir = run
    state["ids"].write_text("S1\n")  # --whole-export never reads a list
    assert go("--whole-export") == 0
    assert _statuses(batch_dir) == {"S1": "completed", "S2": "failed", "S3": "failed", "S4": "failed", "S5": "completed"}
    assert state["started"] == ["S1", "S2", "S5"]  # as the five-record list: S3 refused at start, S4 has no genome file
    assert state["listed"] == {"list": "MANIFEST.tsv (every accession, --whole-export)", "records": 5}


def test_the_log_and_the_environment_record_say_which_list_was_run_and_how_many_records_it_holds(run):
    go, state, batch_dir = run
    go("--whole-export", "--only", "S1")
    log = (batch_dir / "logs" / "driver.log").read_text()
    assert "5 Starships listed from MANIFEST.tsv (every accession, --whole-export); 1 to run now (0.0 Mb)" in log
    assert state["listed"] == {"list": "MANIFEST.tsv (every accession, --whole-export)", "records": 5}
    go("--only", "S5")
    assert "5 Starships listed from ids.txt; 1 to run now" in (batch_dir / "logs" / "driver.log").read_text()
    assert state["listed"] == {"list": "ids.txt", "records": 5}


def test_the_environment_record_carries_the_list_beside_the_manifest_hash(tmp_path, monkeypatch):
    import funsuite_bgc_np.provenance as provenance
    import funsuite_bgc_np.tool_assets as tool_assets

    module = _load()
    monkeypatch.setattr(provenance, "current_provenance", lambda: SimpleNamespace(record=lambda: {}))  # no git call, nothing read from this host
    monkeypatch.setattr(tool_assets, "third_party_dir", lambda: tmp_path / "third_party")
    monkeypatch.setattr(module, "system_record", lambda batch_dir=None: {})
    monkeypatch.setattr(module, "env_prefixes", lambda: {})
    export = tmp_path / "export"
    export.mkdir()
    (export / "MANIFEST.tsv").write_text("accession\tpath\tsequence_length\n")
    listed = {"list": "MANIFEST.tsv (every accession, --whole-export)", "records": 4673}
    record = module.environment_record(export, tmp_path, listed)
    assert record["input"]["records"] == 4673 and record["input"]["list"] == listed["list"] and len(record["input"]["manifest_sha256"]) == 64
    assert "| Starships run | MANIFEST.tsv (every accession, --whole-export): 4,673 records |" in module.environment_markdown(record)
    assert "list" not in module.environment_record(export, tmp_path)["input"]  # --environment runs nothing: no list


def test_whole_export_cannot_be_given_with_ids(run, monkeypatch, capsys):
    _go, state, batch_dir = run
    monkeypatch.setattr(sys, "argv", ["batch_driver.py", "--batch-dir", str(batch_dir), "--export", str(state["export"]), "--whole-export",
                                      "--ids", str(state["ids"])])
    with pytest.raises(SystemExit) as stopped:
        _load().main()
    assert stopped.value.code == 2
    assert "argument --ids: not allowed with argument --whole-export" in capsys.readouterr().err
    assert not batch_dir.exists() and state["started"] == []


def test_an_only_accession_not_in_the_manifest_is_refused_naming_it(run):
    go, state, batch_dir = run
    with pytest.raises(SystemExit, match="Not started: not in MANIFEST.tsv: S9"):
        go("--whole-export", "--only", "S1", "S9")
    assert not batch_dir.exists() and state["started"] == []


def test_the_whole_export_has_its_own_default_folder_apart_from_the_curated_batchs(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    export = tmp_path / "export"
    export.mkdir()
    (export / "MANIFEST.tsv").write_text("accession\tpath\tsequence_length\nS1\tg/1.gbk\t100\n")
    ids = tmp_path / "ids.txt"
    ids.write_text("S1\n")
    for extra, folder in ((["--whole-export"], "starbase-whole-export"), (["--ids", str(ids)], "starbase-curated")):
        monkeypatch.setattr(sys, "argv", ["batch_driver.py", "--export", str(export), "--collect-only", *extra])
        assert _load().main() == 0
        assert (tmp_path / "home" / "funsuite-batch" / folder / "results").is_dir()
    assert sorted(path.name for path in (tmp_path / "home" / "funsuite-batch").iterdir()) == ["starbase-curated", "starbase-whole-export"]


def test_a_stop_file_ends_the_batch_after_the_running_starship(run):
    go, state, batch_dir = run
    state["stop_during"] = "S1"
    go()
    assert _statuses(batch_dir)["S1"] == "completed" and _statuses(batch_dir)["S2"] == "not run"
    assert not (batch_dir / "STOP").exists()
    assert "STOP file found: stopping before S2, with 4 Starship(s) left; run the script again to resume" in (batch_dir / "logs" / "driver.log").read_text()


@pytest.mark.parametrize(
    "record, engine, said",
    [
        ({"execution": "native", "container_engine": None}, "native", "execution 'native'"),  # the native route's record
        ({"execution": "container", "container_engine": "docker"}, "docker", "container_engine 'docker'"),
        ({"container_engine": "docker"}, "docker", "container_engine 'docker'"),  # a record written before the native route
        (None, None, "no install record"),
    ],
)
def test_interproscan_execution_reads_the_install_record_of_either_route(monkeypatch, tmp_path, record, engine, said):
    import funsuite_bgc_np.interproscan as interproscan

    monkeypatch.setattr(interproscan, "interproscan_dir", lambda: tmp_path)
    monkeypatch.setattr(interproscan, "interproscan_install_record", lambda install: record)
    found, how = _load().interproscan_execution()
    assert found == engine
    assert said in how


def test_the_time_left_is_fitted_on_length_not_a_per_base_rate_and_spread_over_the_workers():
    module = _load()
    batch = object.__new__(module.Batch)
    batch.timings = [(10_000, 20.0), (20_000, 25.0), (40_000, 35.0), (80_000, 55.0), (160_000, 95.0)]
    assert batch.hours_left([100_000, 100_000]) == pytest.approx(2 * (15 + 100_000 * 0.0005) / 60)  # 15 min + 0.5 min per kb
    assert batch.hours_left([100_000, 100_000], workers=4) == pytest.approx(batch.hours_left([100_000, 100_000]) / 4)
    batch.timings = []
    assert batch.hours_left([100_000]) == 0.0


# ---------------------------------------------------------------- several Starships at once


def test_two_workers_run_two_starships_at_the_same_time_each_on_its_own_server(run):
    go, state, batch_dir = run
    state["behaviour"]["S2"] = "completed"
    state["barrier_samples"] = set(BOTH)  # a worker's first poll waits for the other worker's: they run at once or the test fails
    assert go("--workers", "2") == 0
    assert state["max_active"] == 2
    assert _statuses(batch_dir) == {"S1": "completed", "S2": "completed", "S3": "failed", "S4": "failed", "S5": "completed"}
    assert sorted(state["started"]) == ["S1", "S2", "S5"] and state["server_starts"] == 2
    assert all((batch_dir / "uploads" / f"worker-{n}").is_dir() and (batch_dir / "server_cwd" / f"worker-{n}").is_dir() for n in (1, 2))
    log = (batch_dir / "logs" / "driver.log").read_text()
    assert "[worker 1]" in log and "[worker 2]" in log and "2 at a time" in log
    started = [row for row in csv.DictReader((batch_dir / "status.tsv").open(), delimiter="\t") if row["status"] == "started"]
    assert {row["detail"] for row in started} >= {"worker 1 (port 8710)", "worker 2 (port 8711)"}
    assert list(_table(batch_dir / "collected" / "batch_genome_summary.tsv")) == ["S1", "S2", "S5"]


def test_a_batch_with_fewer_starships_than_workers_starts_only_the_servers_it_needs(run):
    go, state, batch_dir = run
    go("--workers", "4", "--only", "S1")
    assert state["server_starts"] == 1 and state["started"] == ["S1"]
    assert "worker" not in (batch_dir / "logs" / "driver.log").read_text()


def test_a_stop_file_with_two_starships_running_lets_both_finish_and_takes_no_more(run):
    go, state, batch_dir = run
    state["behaviour"]["S2"] = "completed"
    state["barrier_samples"] = set(BOTH)
    state["stop_during"] = "S1"
    go("--workers", "2")
    assert _statuses(batch_dir) == {"S1": "completed", "S2": "completed", "S3": "not run", "S4": "not run", "S5": "not run"}
    assert sorted(state["started"]) == ["S1", "S2"] and not (batch_dir / "STOP").exists()
    log = (batch_dir / "logs" / "driver.log").read_text()
    assert log.count("STOP file found") == 1  # seen once: the file is removed, the other worker stops on the flag
    assert "STOP file found: stopping before S3, with 3 Starship(s) left (the Starships that run finish first)" in log


def test_a_rerun_after_a_partial_run_takes_up_where_it_stopped(run):
    go, state, batch_dir = run
    state["behaviour"]["S2"] = "completed"
    state["barrier_samples"] = set(BOTH)
    state["stop_during"] = "S1"
    go("--workers", "2")
    state["barrier_samples"], state["stop_during"] = set(), None
    go("--workers", "2")
    assert sorted(state["started"][:2]) == ["S1", "S2"] and state["started"][2:] == ["S5"]  # S1 and S2 are not run again
    assert _statuses(batch_dir) == {"S1": "completed", "S2": "completed", "S3": "failed", "S4": "failed", "S5": "completed"}
    assert not (batch_dir / "attempts").exists() or not list((batch_dir / "attempts").iterdir())


def test_a_failure_stays_with_its_worker(run):
    go, state, batch_dir = run
    state["behaviour"]["S2"] = "server_dies"  # whichever worker takes S2 loses its server mid-job; the other one runs S1 to the end
    state["barrier_samples"] = set(BOTH)
    go("--workers", "2")
    statuses = _statuses(batch_dir)
    assert statuses["S1"] == "completed" and statuses["S5"] == "completed" and statuses["S2"] == "failed"
    assert "the server stopped answering during the job" in _table(batch_dir / "failed.tsv")["S2"]["detail"]
    assert state["server_starts"] == 3  # two at the start and one more: only the worker that lost its server restarted it
    assert "[worker" in (batch_dir / "logs" / "driver.log").read_text() and state["cancelled"] == []


def test_ctrl_c_with_two_starships_running_cancels_both_and_they_run_again_on_the_next_start(run):
    go, state, batch_dir = run
    state["behaviour"].update(S1="hang", S2="hang")
    state["barrier_samples"] = set(BOTH)
    state["interrupt_during"] = "S1"
    assert go("--workers", "2") == 0
    assert _statuses(batch_dir) == {"S1": "interrupted", "S2": "interrupted", "S3": "not run", "S4": "not run", "S5": "not run"}
    assert sorted(state["cancelled"]) == ["job-1", "job-2"] and not (batch_dir / "batch.pid").exists()
    state["behaviour"].update(S1="completed", S2="completed")
    state["barrier_samples"], state["interrupt_during"] = set(), None
    go("--workers", "2")
    assert sorted(p.name.split("-")[0] for p in (batch_dir / "attempts").iterdir()) == ["S1", "S2"]  # their partial trees, moved aside
    assert _statuses(batch_dir)["S1"] == _statuses(batch_dir)["S2"] == "completed"


def test_servers_that_are_up_are_stopped_when_a_later_one_does_not_start_or_a_ctrl_c_comes_during_the_start(run):
    go, state, batch_dir = run
    state["start_fails"] = 2
    with pytest.raises(SystemExit, match=r"the FunSuite server of worker 2 \(port 8711\) did not start"):
        go("--workers", "2")
    assert state["server_stops"] == 1 and state["started"] == []
    state.update(start_interrupted=True, server_starts=0, server_stops=0)
    with pytest.raises(SystemExit, match=r"stopped \(Ctrl-C or kill\) while starting"):
        go("--workers", "2")
    assert state["server_stops"] == 1 and state["started"] == [] and not (batch_dir / "batch.pid").exists()


def test_a_running_starship_is_shown_running_not_interrupted_while_the_batch_runs(tmp_path):
    module = _load()
    batch = module.Batch(SimpleNamespace(batch_dir=tmp_path / "batch", workers=2, cpus=8, port=8710))
    plan = [("S1", None, 1000), ("S2", None, 2000)]
    batch.record("S1", "started", "job-1")
    batch.running.add("S1")
    batch.write_summaries(plan)
    assert _statuses(tmp_path / "batch") == {"S1": "running", "S2": "not run"}
    batch.running.clear()  # the batch was stopped: what was running is what the next start runs again
    batch.write_summaries(plan)
    assert _statuses(tmp_path / "batch")["S1"] == "interrupted"


def test_the_state_files_hold_whole_rows_when_workers_write_at_once(tmp_path):
    module = _load()
    batch = module.Batch(SimpleNamespace(batch_dir=tmp_path / "batch", workers=8, cpus=8, port=8710))
    threads = [threading.Thread(target=lambda n=n: [batch.record(f"S{n}", "started", f"job-{k}", detail=f"line {k}") for k in range(60)]) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    with (tmp_path / "batch" / "status.tsv").open(newline="") as handle:
        rows = list(csv.reader(handle, delimiter="\t"))
    assert rows[0][:2] == ["time", "sample"] and len(rows) == 8 * 60 + 1 and {len(row) for row in rows} == {6}


# ---------------------------------------------------------------- the container engine, only where InterProScan runs in one


def test_no_container_engine_is_checked_or_waited_for_when_interproscan_runs_natively(run):
    go, state, batch_dir = run
    state["on_path"] = ()  # no docker, no podman
    go("--workers", "2")
    assert state["engine_probes"] == [] and _statuses(batch_dir)["S1"] == "completed"
    assert "InterProScan needs no container engine here, none is checked" in (batch_dir / "logs" / "driver.log").read_text()


@pytest.mark.parametrize("engine", ["apptainer", "singularity", None])
def test_apptainer_singularity_and_an_absent_install_record_need_no_daemon_either(run, engine):
    go, state, batch_dir = run
    state["engine"], state["on_path"] = engine, ()
    go("--only", "S1")
    assert state["engine_probes"] == [] and _statuses(batch_dir)["S1"] == "completed"


@pytest.mark.parametrize("engine", ["docker", "podman"])
def test_docker_and_podman_are_probed_before_the_first_starship_and_before_each_one(run, engine):
    go, state, batch_dir = run
    state["engine"] = engine
    go("--only", "S1", "S5")
    assert state["engine_probes"] == [engine] * 3  # the pre-flight and one for each Starship
    assert f"InterProScan runs in {engine}: it is waited for when it does not answer" in (batch_dir / "logs" / "driver.log").read_text()


def test_a_missing_docker_command_stops_a_batch_whose_interproscan_runs_in_docker(run):
    go, state, batch_dir = run
    state["engine"], state["on_path"] = "docker", ()
    with pytest.raises(SystemExit, match="the docker command is not on PATH"):
        go("--only", "S1")
    assert state["server_starts"] == 0


def test_a_linux_wait_for_the_engine_opens_no_application_and_ends_when_it_answers(monkeypatch):
    module = _load()
    answers = iter([False, False, True])
    batch = object.__new__(module.Batch)
    batch.engine, batch.engine_lock, batch.logged = "docker", threading.Lock(), []
    batch.log, batch.sleep, batch.engine_ready = batch.logged.append, lambda seconds: False, lambda: next(answers)
    monkeypatch.setattr(module.sys, "platform", "linux")
    monkeypatch.setattr(module.subprocess, "run", lambda *a, **k: pytest.fail("a Linux wait starts nothing"))
    batch.ensure_engine()
    assert batch.logged == ["Docker is not answering: waiting for it (InterProScan needs it)", "Docker is answering again"]


# ---------------------------------------------------------------- the disks and the file limit


def test_a_temporary_folder_with_little_free_space_stops_the_batch_naming_tmpdir_and_the_host_profile(run, tmp_path):
    go, state, batch_dir = run
    state["free_gb"] = {str(tmp_path / "tmp"): 0.7}
    with pytest.raises(SystemExit) as stopped:
        go("--only", "S1")
    message = str(stopped.value)
    assert "only 0.7 GB free in" in message and "(TMPDIR)" in message and "at least 5 GB" in message and "scripts/linux_host/funsuite-host.sh" in message
    assert state["server_starts"] == 0 and not (batch_dir / "status.tsv").exists()


def test_an_unset_tmpdir_is_read_as_tmp(run, monkeypatch):
    go, state, batch_dir = run
    monkeypatch.delenv("TMPDIR")
    state["free_gb"] = {"/tmp": 0.7}
    with pytest.raises(SystemExit, match=r"only 0\.7 GB free in /tmp \(TMPDIR is unset, so /tmp\)"):
        go("--only", "S1")


def test_a_batch_folder_with_under_40_gb_free_still_stops_the_batch(run):
    go, state, batch_dir = run
    state["free_gb"] = {str(batch_dir): 30}
    with pytest.raises(SystemExit, match="only 30 GB free on the results disk"):
        go("--only", "S1")


def test_the_free_space_the_results_need_is_the_greater_of_40_gb_and_what_the_starships_to_run_take_with_the_margin():
    module = _load()
    assert module.MIN_BATCH_FREE_GB == 40 and module.RESULTS_GB_PER_MB == 0.33 and module.RESULTS_MARGIN == 1.25
    assert module.results_space_gb(0) == 40 and module.results_space_gb(0.005) == 40  # a few small Starships: the floor
    assert module.results_space_gb(52.7) == 40  # the 368 curated Starships: 52.7 Mb x 0.33 x 1.25 = 21.7 GB, so the floor
    assert module.results_space_gb(96.9) == 40 and module.results_space_gb(100) == 42  # the floor ends where the estimate passes it, near 97 Mb (rounded up)
    assert module.results_space_gb(329.703) == 137  # the whole export, 4,673 records: 136.0 GB, rounded up


def test_the_free_space_asked_for_grows_with_the_starships_left_and_the_refusal_says_how_much_is_needed_and_how_much_is_free(run):
    go, state, batch_dir = run
    manifest = state["export"] / "MANIFEST.tsv"
    rows = manifest.read_text().splitlines()
    manifest.write_text("\n".join(rows[:1] + ["S1\tgenomes/S1/S1.gbk\t10\tx\t300000000\tx", "S2\tgenomes/S2/S2.gbk\t10\tx\t100000\tx"]) + "\n")  # 300.1 Mb
    state["free_gb"] = {str(batch_dir): 100}
    with pytest.raises(SystemExit) as stopped:
        go("--whole-export")
    message = str(stopped.value)
    assert "only 100 GB free on the results disk" in message and "the 2 Starship(s) still to run (300.1 Mb) need 124 GB free" in message
    assert "about 99 GB (0.33 GB per Mb), with a 25% margin, and 40 GB is the least" in message and "--batch-dir" in message
    assert state["server_starts"] == 0 and not (batch_dir / "status.tsv").exists()
    state["free_gb"] = {str(batch_dir): 125}
    go("--whole-export", "--only", "S2")  # one 0.1 Mb Starship left to run: 40 GB, and 125 is plenty
    assert state["started"] == ["S2"]


def test_a_resumed_batch_asks_for_the_space_of_the_starships_still_to_run_only(run):
    go, state, batch_dir = run
    manifest = state["export"] / "MANIFEST.tsv"
    rows = manifest.read_text().splitlines()
    manifest.write_text("\n".join(rows[:1] + ["S1\tgenomes/S1/S1.gbk\t10\tx\t300000000\tx", "S2\tgenomes/S2/S2.gbk\t10\tx\t1000\tx"]) + "\n")
    state["free_gb"] = {str(batch_dir): 50}
    with pytest.raises(SystemExit, match=r"only 50 GB free .* need 124 GB free"):
        go("--whole-export")
    state["free_gb"] = {}
    go("--whole-export", "--only", "S1")  # the 300 Mb Starship completes
    state["free_gb"] = {str(batch_dir): 50}
    go("--whole-export")  # what is left is one 1 kb Starship: 40 GB is enough
    assert state["started"] == ["S1", "S2"]


def test_the_open_files_limit_is_raised_on_linux_only_and_never_above_the_hard_limit():
    module = _load()

    class Resource:
        RLIMIT_NOFILE, RLIM_INFINITY = 7, -1

        def __init__(self, soft, hard):
            self.limits, self.set = (soft, hard), None

        def getrlimit(self, which):
            return self.limits

        def setrlimit(self, which, limits):
            self.set = limits

    stock = Resource(1024, 1048576)
    assert module.raise_open_files_limit(platform_name="linux", resource_module=stock) == (
        "open files limit raised from 1024 to 8192 (hard limit 1048576) for the servers and their tools") and stock.set == (8192, 1048576)
    capped = Resource(256, 4096)
    module.raise_open_files_limit(platform_name="linux", resource_module=capped)
    assert capped.set == (4096, 4096)
    roomy = Resource(65536, 65536)
    assert module.raise_open_files_limit(platform_name="linux", resource_module=roomy) is None and roomy.set is None
    mac = Resource(256, -1)
    assert module.raise_open_files_limit(platform_name="darwin", resource_module=mac) is None and mac.set is None


# ---------------------------------------------------------------- the environment record, by platform

# What the EBC workstation (Ubuntu 22.04, 2 x Xeon Gold 6126) says, cut to the lines the record reads.
LINUX_FILES = {
    "/etc/os-release": 'NAME="Ubuntu"\nVERSION_ID="22.04"\nPRETTY_NAME="Ubuntu 22.04.5 LTS"\n',
    "/proc/cpuinfo": ("processor\t: 0\nmodel name\t: Intel(R) Xeon(R) Gold 6126 CPU @ 2.60GHz\nphysical id\t: 0\nsiblings\t: 24\ncpu cores\t: 12\n"
                      "flags\t\t: fpu vme sse4_2 avx avx2 avx512f avx512dq\n\nprocessor\t: 1\nmodel name\t: Intel(R) Xeon(R) Gold 6126 CPU @ 2.60GHz\n"
                      "physical id\t: 1\nsiblings\t: 24\ncpu cores\t: 12\nflags\t\t: fpu vme sse4_2 avx avx2 avx512f avx512dq\n"),
    "/proc/meminfo": "MemTotal:       527391744 kB\nMemFree:        20000000 kB\nMemAvailable:   515899392 kB\n",
    "/proc/loadavg": "12.31 11.90 11.40 3/1500 123456\n",
    "/proc/mounts": ("/dev/sdb2 / ext4 rw,relatime 0 0\n/dev/sda1 /mnt/sda ext4 rw,relatime 0 0\ntmpfs /run tmpfs rw 0 0\n"
                     "/dev/sda1 /mnt/sda/with\\040space ext4 rw 0 0\n"),
}
LINUX_COMMANDS = {
    "lscpu": "Architecture: x86_64\nCPU(s): 48\nThread(s) per core: 2\nCore(s) per socket: 12\nSocket(s): 2\nModel name: Intel(R) Xeon(R) Gold 6126\n",
    "uname -sr": "Linux 5.15.0-181-generic",
    "uname -m": "x86_64",
    "ldd --version": "ldd (Ubuntu GLIBC 2.35-0ubuntu3.15) 2.35\nCopyright (C) 2022 Free Software Foundation, Inc.",
    "conda --version": "conda 26.7.3",
}
DISKS = {"/mnt/sda": (50.7e12, 36.6e12), "/": (117.0e9, 0.727e9)}


def _linux(**changes):
    module = _load()
    asked = []

    def run(argv, timeout=60):
        asked.append(argv[0])
        return changes.get("commands", LINUX_COMMANDS).get(" ".join(argv), "not available")

    def usage(path):
        total, free = next(sizes for point, sizes in DISKS.items() if path == point or path.startswith(point + "/")) if path != "/tmp" else DISKS["/"]
        return namedtuple("Usage", "total used free")(total, total - free, free)

    system = module.linux_system(
        changes.get("batch_dir", "/mnt/sda/funsuite/funsuite-batch/starbase-curated"),
        read=lambda path: changes.get("files", LINUX_FILES).get(path, ""), run=run, usage=usage, environ=changes.get("environ", {}),
        open_files=lambda: (1024, 1048576), usable_cpus=lambda: 48,
        interproscan=lambda: ("native", "install record funsuite_install.json: container_engine 'native'"))
    return module, system, asked


def test_the_linux_record_reads_the_host_from_its_files_and_commands_and_calls_neither_docker_nor_the_mac_tools():
    module, system, asked = _linux()
    assert system == {
        "os": "Ubuntu 22.04.5 LTS",
        "kernel": "Linux 5.15.0-181-generic x86_64",
        "glibc": "ldd (Ubuntu GLIBC 2.35-0ubuntu3.15) 2.35",
        "cpu": "Intel(R) Xeon(R) Gold 6126 CPU @ 2.60GHz",
        "cpu_topology": "2 sockets x 12 cores x 2 threads (48 logical CPUs)",
        "avx512": "yes (avx512f)",
        "cpus_usable": "48 (the affinity of this process)",
        "memory": "503 GiB total, 492 GiB available",
        "load_average": "12.31 11.90 11.40 (1, 5 and 15 minutes, at the start)",
        "batch_dir": "/mnt/sda/funsuite/funsuite-batch/starbase-curated on /dev/sda1 (ext4), 36.6 TB free of 50.7 TB",
        "tmpdir": "TMPDIR unset, /tmp: /tmp on /dev/sdb2 (ext4), 0.7 GB free of 117.0 GB",
        "open_files": "1024 soft, 1048576 hard",
        "interproscan": "native (install record funsuite_install.json: container_engine 'native')",
        "conda": "conda 26.7.3",
    }
    assert set(asked) <= {"lscpu", "uname", "ldd", "conda"} and not {"docker", "sw_vers", "sysctl"} & set(asked)
    text = module.environment_markdown({"recorded": "now", "system": system, "funsuite": {}, "environments": {}, "upstream_clones": {},
                                        "databases_and_models": {}})
    assert "| Operating system | Ubuntu 22.04.5 LTS |" in text and "| CPU topology | 2 sockets x 12 cores x 2 threads (48 logical CPUs) |" in text
    assert "| InterProScan runs in | native (install record" in text and "| Open files limit (ulimit -n) | 1024 soft, 1048576 hard |" in text


def test_the_linux_record_reads_a_tmpdir_that_is_set_and_a_batch_folder_inside_a_mount_with_a_space():
    _module, system, _asked = _linux(environ={"TMPDIR": "/mnt/sda/tmp"}, batch_dir="/mnt/sda/with space/batch")
    assert system["tmpdir"] == "TMPDIR=/mnt/sda/tmp: /mnt/sda/tmp on /dev/sda1 (ext4), 36.6 TB free of 50.7 TB"
    assert system["batch_dir"].startswith("/mnt/sda/with space/batch on /dev/sda1 (ext4)")


def test_the_linux_record_falls_back_to_cpuinfo_for_the_topology_and_says_not_available_for_what_the_host_does_not_give():
    commands = {key: value for key, value in LINUX_COMMANDS.items() if key != "lscpu"}
    _module, system, _asked = _linux(commands=commands)
    assert system["cpu_topology"] == "2 sockets x 12 cores x 2 threads (2 logical CPUs)"  # the two processors the cut-down file lists
    _module, empty, _asked = _linux(files={}, commands={}, batch_dir=None)
    assert empty["os"] == empty["kernel"] == empty["glibc"] == empty["cpu"] == empty["memory"] == empty["load_average"] == "not available"
    assert empty["avx512"] == "no" and "batch_dir" not in empty


def test_the_environment_record_is_the_platforms_own_and_the_macos_record_is_what_v010_wrote(monkeypatch):
    module = _load()
    outputs = {
        "docker version --format {{.Server.Platform.Name}} {{.Server.Version}}": "Docker Engine - Community 29.8.2",
        "docker info --format {{.OperatingSystem}}|{{.NCPU}}|{{.MemTotal}}": "OrbStack|10|25232932864",
        "sysctl -n hw.memsize": "34359738368", "sw_vers -productVersion": "27.2", "sw_vers -buildVersion": "26B123", "sysctl -n hw.model": "Mac17,2",
        "sysctl -n machdep.cpu.brand_string": "Apple M5", "sysctl -n hw.ncpu": "10", "sysctl -n hw.perflevel0.physicalcpu": "4",
        "sysctl -n hw.perflevel1.physicalcpu": "6", "conda --version": "conda 26.7.3",
    }
    monkeypatch.setattr(module, "_run", lambda argv, timeout=60: outputs.get(" ".join(argv), "not available"))
    monkeypatch.delenv("CONDA_EXE", raising=False)
    assert module.system_record(platform_name="darwin") == {
        "macos": "27.2 (26B123)", "model": "Mac17,2", "chip": "Apple M5", "cores": "10 (4 performance, 6 efficiency)", "memory": "32 GiB",
        "container_engine": "Docker Engine - Community 29.8.2 (OrbStack, 10 CPUs, 23.5 GiB)", "conda": "conda 26.7.3",
    }
    monkeypatch.setattr(module, "linux_system", lambda batch_dir=None: {"os": "the Linux record", "batch_dir": str(batch_dir)})
    assert module.system_record("/some/folder", platform_name="linux") == {"os": "the Linux record", "batch_dir": "/some/folder"}
    assert module.system_record(platform_name="freebsd14").keys() == {"system"}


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


# ---------------------------------------------------------------- run_batch.sh (bash 3.2 on macOS, bash 5 on Linux), against a stand-in conda


@pytest.fixture
def launcher(tmp_path):
    """launch(*args, where=..., export=..., active=...) runs a copy of run_batch.sh (in a folder that is no git checkout, so it does no git work) with a
    conda that only records its calls and a `python` that prints its arguments; returns (the completed process, the conda calls, the python's arguments)."""
    script = tmp_path / "checkout" / "scripts" / "starbase_batch" / "run_batch.sh"
    script.parent.mkdir(parents=True)
    shutil.copy(RUN_BATCH, script)
    fake = tmp_path / "fake"
    (fake / "env" / "bin").mkdir(parents=True)
    calls = tmp_path / "conda_calls"
    conda = fake / "bin" / "conda"
    conda.parent.mkdir()
    conda.write_text(f"""#!/bin/sh
if [ "$1" = shell.bash ]; then
cat <<'HOOK'
conda() {{
  echo "conda $*" >> "{calls}"
  case "$1" in
    activate) export CONDA_PREFIX="{fake}/env"; PATH="{fake}/env/bin:$PATH" ;;
    deactivate) unset CONDA_PREFIX ;;
  esac
}}
HOOK
fi
""")
    python = fake / "env" / "bin" / "python"
    python.write_text('#!/bin/sh\nprintf \'%s\\n\' "$@"\n')
    for tool in (conda, python):
        tool.chmod(0o755)

    # Only the commands run_batch.sh and the stand-ins use, linked into a folder of their own: a host's own conda (a GitHub runner has
    # one in /usr/bin's reach) must never be found in place of the stand-in.
    system_bin = tmp_path / "system_bin"
    system_bin.mkdir()
    for command in ("bash", "sh", "dirname", "cat", "git"):
        if found := shutil.which(command):
            (system_bin / command).symlink_to(found)
    bash = str(system_bin / "bash")

    def launch(*args, where="CONDA_EXE", export=None, active=False):
        home = tmp_path / "home"
        env = {"PATH": str(system_bin), "HOME": str(home)}
        if where == "CONDA_EXE":
            env["CONDA_EXE"] = str(conda)
        elif where == "PATH":
            env["PATH"] = f"{conda.parent}:{system_bin}"
        elif where == "HOME":
            (home / "miniforge3" / "bin").mkdir(parents=True, exist_ok=True)
            shutil.copy(conda, home / "miniforge3" / "bin" / "conda")
        if export:
            env["STARBASE_EXPORT"] = export
        if active:
            env["CONDA_PREFIX"] = "/some/other/env"
        done = subprocess.run([bash, str(script), *args], env=env, capture_output=True, text=True, timeout=60)
        return done, (calls.read_text().splitlines() if calls.exists() else []), done.stdout.splitlines()

    launch.driver = script.with_name("batch_driver.py")
    return launch


@pytest.mark.parametrize("where", ["CONDA_EXE", "PATH", "HOME"])
def test_run_batch_finds_conda_activates_the_environment_afresh_and_passes_its_arguments_on(launcher, where):
    done, conda_calls, python_args = launcher("--workers", "2", "--cpus", "8", where=where, export="/data/starbase export")
    assert done.returncode == 0, done.stderr
    assert conda_calls == ["conda activate funsuite-bgc-np"]
    assert python_args == ["-I", str(launcher.driver), "--export", "/data/starbase export", "--workers", "2", "--cpus", "8"]
    assert done.stderr.startswith("FunSuite checkout: ")


def test_run_batch_leaves_an_environment_that_is_already_active_first_and_adds_no_export_without_one(launcher):
    done, conda_calls, python_args = launcher("--only", "SSB000003.1", active=True)  # the empty export list must not trip 'set -u' in bash 3.2
    assert done.returncode == 0, done.stderr
    assert conda_calls == ["conda deactivate", "conda activate funsuite-bgc-np"]
    assert python_args == ["-I", str(launcher.driver), "--only", "SSB000003.1"]


def test_run_batch_without_conda_says_where_it_looked_and_runs_nothing(launcher):
    done, conda_calls, python_args = launcher(where="nowhere")
    assert done.returncode == 1 and python_args == [] and conda_calls == []
    assert "conda was not found: set CONDA_EXE, put conda on PATH or install Miniforge in" in done.stderr


@pytest.mark.parametrize("longest_first, expected", [(False, ["SSB2", "SSB3", "SSB1"]), (True, ["SSB1", "SSB3", "SSB2"])])
def test_the_queue_runs_the_shortest_first_or_with_longest_first_the_longest(tmp_path, longest_first, expected):
    import argparse

    ids = tmp_path / "ids.txt"
    ids.write_text("SSB1\nSSB2\nSSB3\n", encoding="utf-8")
    export = tmp_path / "export"
    export.mkdir()
    (export / "MANIFEST.tsv").write_text(
        "accession\tpath\tsequence_length\nSSB1\tg/1.gbk\t300\nSSB2\tg/2.gbk\t100\nSSB3\tg/3.gbk\t200\n", encoding="utf-8"
    )
    args = argparse.Namespace(ids=ids, export=export, only=None, longest_first=longest_first)
    assert [sample for sample, _genome, _length in _load().read_plan(args)] == expected


def _ignore_sigint_below_python() -> None:
    """Set SIGINT to SIG_IGN with sigaction, as a C library loaded in the process can, while Python still reports its own handler.
    In the full unit tier a library loaded by a Chemical Classification test replaced it like this, and the Ctrl-C tests below waited."""
    import ctypes

    if sys.platform == "darwin":
        fields = [("handler", ctypes.c_void_p), ("mask", ctypes.c_uint32), ("flags", ctypes.c_int)]
    else:  # glibc: sa_handler, a 1024-bit sa_mask, sa_flags, sa_restorer
        fields = [("handler", ctypes.c_void_p), ("mask", ctypes.c_ulong * 16), ("flags", ctypes.c_int), ("restorer", ctypes.c_void_p)]
    action = type("SigAction", (ctypes.Structure,), {"_fields_": fields})()
    action.handler = 1  # SIG_IGN
    assert ctypes.CDLL(None, use_errno=True).sigaction(signal.SIGINT, ctypes.byref(action), None) == 0
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler  # Python does not see it


def test_ctrl_c_still_works_when_a_library_replaced_pythons_handler_below_python(run):
    go, state, batch_dir = run
    state["behaviour"].update(S1="hang")
    state["interrupt_during"] = "S1"
    state["hang_limit_s"] = 20  # without main()'s re-install the signal is lost: the stand-in fails the job after 20 s, never a hang
    _ignore_sigint_below_python()
    assert go("--only", "S1") == 0
    assert _statuses(batch_dir)["S1"] == "interrupted"
