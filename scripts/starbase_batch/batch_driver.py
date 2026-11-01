"""Run FunSuite-BGC-NP over a list of Starships, one at a time, through a local FunSuite web server's job API: the route the six-Starship pilot of
2026-11-01 ran, with the pilot's options (Step 0 combined with NCBI host models; antiSMASH, f-BGM, FunBGCeX, icsBGC, starfish, CoreFinder; every
opt-in but eggNOG-mapper's sensitive search: PARAS, HIT-EC, ConTP, CUPP, CHAMOIS, Deep-PK) and DeepTMHMM2 left out of BGC Annotate (T655).

A Starship that fails is recorded and the batch goes on with the next one. A server that stops is started again, and Docker is waited for; neither
is counted against a Starship it did not touch. A re-run skips the Starships already completed and those that failed (--retry-failed runs those
again); one that was running when the batch was stopped runs again. Nothing here changes a result: every value is the pipeline's.

Run it through run_batch.sh, which activates the environment; README.md beside it says what it runs and on what. Files, under --batch-dir:
  results/<sample>/        each Starship's results tree (h_final_output/ is the final output)
  status.tsv               one line per event (started, completed, failed, interrupted), appended
  summary.tsv, failed.tsv  the latest state of every Starship, rewritten after each one
  collected/batch_*.tsv    the final-output tables of every completed Starship, concatenated
  logs/driver.log          this script's log; logs/jobs/<sample>.log the job's own log; logs/server-*.log the server's
  logs/environment-*.md    the machine, FunSuite commit, tool environments and databases, recorded at each start (also as .json)
  attempts/                a results tree of an earlier attempt, moved aside before a Starship runs again
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

POLL_SECONDS = 30
SERVER_START_SECONDS = 300
CANCEL_WAIT_SECONDS = 20 * 60
LOST_SERVER_POLLS = 10  # five minutes of polls that get no answer: the job is lost with the server
DEFAULT_BATCH_DIR = Path.home() / "funsuite-batch" / "starbase-curated"
HERE = Path(__file__).resolve().parent
COLLECTED_TABLES = ("genome_summary", "starship_summary", "bgc_summary", "compounds", "genes", "starship_components")

# The pilot's options (scratchpad pilot_drive.py of 2026-11-01). Standalone CASSIS takes no part: it needs anchor locus tags before the run, and
# Step 0 makes them. icsBGC still delimits its own anchors with cassis.pl.
JOB_OPTIONS = {
    "tools": "antismash,fbgm,funbgcex,icsbgc,starfish,corefinder",
    "icsbgc_skip_cassis": False,
    "chamois": True,
    "deeppk": True,
    "paras": True,
    "cupp": True,
    "hitec": True,
    "contp": True,
    "eggnog_sensitive": False,
    "gene_prediction": True,
    "gene_prediction_strategy": "combined",
    "gene_prediction_host_models": "ncbi",
}


# The packages the environment record names, in whichever FunSuite environment holds them (conda's own record, else the env's Python distributions).
ENV_PACKAGES = (
    "antismash", "bigscape", "chamois", "dbcan", "eggnog-mapper", "evidencemodeler", "kofamscan", "meme", "metaeuk", "miniprot", "minimap2",
    "genometools-genometools", "mmseqs2", "tsebra", "starfish", "funbgcex", "raichu", "pikachu-chem", "paras", "admet-ai", "chemprop", "geneml",
    "tiberius", "vipsania", "helixer", "fair-esm", "diamond", "hmmer", "blast", "bedtools", "nextflow", "openjdk", "rdkit", "tensorflow", "pytorch",
    "pytorch-lightning", "scikit-learn", "perl", "python",
)
# The fields of a database or model manifest that say which release it is (never a path).
MANIFEST_FIELDS = (
    "tool", "version", "tag", "commit", "release", "release_label", "database_release", "database_version", "data_release", "eggnog_db_version",
    "data_version", "snapshot_date", "library_version", "model", "mibig_version", "pfam_release", "self_reported_version",
)


def _norm(name: str) -> str:
    return name.lower().replace("_", "-")


def _run(argv: list[str], timeout: int = 60) -> str:
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except Exception as error:  # a record of the environment never stops the batch
        return f"not available ({error.__class__.__name__})"
    return done.stdout.strip() if done.returncode == 0 else "not available"


def env_prefixes() -> dict[str, Path]:
    """The FunSuite environments: this one, and every helper environment a FUNSUITE_*_ENV variable names (funsuite setup stores them)."""
    prefixes = {Path(sys.prefix).name: Path(sys.prefix)}
    for key, value in sorted(os.environ.items()):
        if key.startswith("FUNSUITE_") and key.endswith("_ENV") and value:
            path = Path(value)
            path = path.parent if path.name == "bin" else path
            if (path / "conda-meta").is_dir():
                prefixes.setdefault(path.name, path)
    return dict(sorted(prefixes.items()))


def env_packages(prefix: Path) -> dict[str, str]:
    found: dict[str, str] = {}
    python = prefix / "bin" / "python"
    if python.exists():
        listing = _run([str(python), "-I", "-c", "import importlib.metadata as m, json; print(json.dumps({d.metadata['Name']: d.version for d in m.distributions() if d.metadata['Name']}))"])
        try:
            found.update({_norm(k): v for k, v in json.loads(listing).items()})
        except ValueError:
            pass
    for record in (prefix / "conda-meta").glob("*.json"):  # name-version-build.json: conda's record wins over a Python distribution of the same name
        parts = record.stem.rsplit("-", 2)
        if len(parts) == 3:
            found[_norm(parts[0])] = parts[1]
    return {name: found[name] for name in ENV_PACKAGES if name in found}


def environment_record(export: Path | None = None) -> dict:
    """The machine, the FunSuite code, the tool environments, the upstream clones and the databases and models, as this Mac has them now."""
    from funsuite_bgc_np.provenance import current_provenance
    from funsuite_bgc_np.tool_assets import third_party_dir

    docker = _run(["docker", "version", "--format", "{{.Server.Platform.Name}} {{.Server.Version}}"])
    engine, engine_cpus, engine_memory = (_run(["docker", "info", "--format", "{{.OperatingSystem}}|{{.NCPU}}|{{.MemTotal}}"]).split("|") + ["", ""])[:3]
    memory = _run(["sysctl", "-n", "hw.memsize"])
    record: dict = {
        "recorded": time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "system": {
            "macos": f"{_run(['sw_vers', '-productVersion'])} ({_run(['sw_vers', '-buildVersion'])})",
            "model": _run(["sysctl", "-n", "hw.model"]),
            "chip": _run(["sysctl", "-n", "machdep.cpu.brand_string"]),
            "cores": f"{_run(['sysctl', '-n', 'hw.ncpu'])} ({_run(['sysctl', '-n', 'hw.perflevel0.physicalcpu'])} performance, "
                     f"{_run(['sysctl', '-n', 'hw.perflevel1.physicalcpu'])} efficiency)",
            "memory": f"{int(memory) / 2**30:.0f} GiB" if memory.isdigit() else memory,
            "container_engine": f"{docker} ({engine}, {engine_cpus} CPUs, "
                                f"{int(engine_memory) / 2**30:.1f} GiB)" if engine_memory.isdigit() else f"{docker} ({engine})",
            "conda": _run([os.environ.get("CONDA_EXE", "conda"), "--version"]),
        },
        "funsuite": current_provenance().record(),
        "environments": {name: env_packages(prefix) for name, prefix in env_prefixes().items()},
        "upstream_clones": {},
        "databases_and_models": {},
    }
    root = third_party_dir()
    for child in sorted(root.iterdir()) if root.is_dir() else []:
        if (child / ".git").exists():
            record["upstream_clones"][child.name] = _run(["git", "-C", str(child), "rev-parse", "--short=10", "HEAD"])
        elif child.name.startswith("interproscan-"):
            record["upstream_clones"][child.name] = child.name.removeprefix("interproscan-")
    for manifest in sorted(root.glob("**/*manifest*.json")) if root.is_dir() else []:
        if len(manifest.relative_to(root).parts) > 5:
            continue
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        fields = {k: (str(data[k])[:12] if k == "commit" else data[k]) for k in MANIFEST_FIELDS if isinstance(data.get(k), (str, int, float))}
        if fields:
            record["databases_and_models"][str(manifest.parent.relative_to(root))] = fields
    if export is not None and (export / "MANIFEST.tsv").is_file():
        import hashlib

        record["input"] = {"export": export.name, "manifest_sha256": hashlib.sha256((export / "MANIFEST.tsv").read_bytes()).hexdigest()}
    return record


def environment_markdown(record: dict) -> str:
    lines = [f"# Environment recorded {record['recorded']}", "", "| Item | Value |", "| --- | --- |"]
    labels = {"macos": "macOS", "model": "Mac model", "chip": "Chip", "cores": "CPU cores", "memory": "Memory", "container_engine": "Container engine",
              "conda": "Conda"}
    lines += [f"| {labels.get(key, key)} | {value} |" for key, value in record["system"].items()]
    code = record["funsuite"]
    lines += [f"| FunSuite-BGC-NP | {code.get('funsuite_version')}, commit {code.get('funsuite_commit')}, uncommitted changes: {code.get('funsuite_dirty')} |"]
    if "input" in record:
        lines += [f"| Input | {record['input']['export']}, MANIFEST.tsv sha256 {record['input']['manifest_sha256']} |"]
    lines += ["", "## Tool environments", "", "| Environment | Packages |", "| --- | --- |"]
    lines += [f"| {name} | {', '.join(f'{k} {v}' for k, v in packages.items()) or 'none of the listed packages'} |" for name, packages in record["environments"].items()]
    lines += ["", "## Upstream clones", "", "| Clone | Commit or version |", "| --- | --- |"]
    lines += [f"| {name} | {value} |" for name, value in record["upstream_clones"].items()]
    lines += ["", "## Databases and models", "", "| Asset | Release |", "| --- | --- |"]
    lines += [f"| {name} | {', '.join(f'{k} {v}' for k, v in fields.items())} |" for name, fields in record["databases_and_models"].items()]
    return "\n".join(lines) + "\n"


def stamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


class Batch:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.dir = args.batch_dir.resolve()
        self.results = self.dir / "results"
        self.uploads = self.dir / "uploads"
        self.logs = self.dir / "logs"
        self.job_logs = self.logs / "jobs"
        self.attempts = self.dir / "attempts"
        self.server_cwd = self.dir / "server_cwd"  # an empty working directory: the server's tool probes read nothing from it
        for path in (self.results, self.uploads, self.job_logs, self.attempts, self.server_cwd):
            path.mkdir(parents=True, exist_ok=True)
        self.status_file = self.dir / "status.tsv"
        self.base = f"http://127.0.0.1:{args.port}"
        self.server: subprocess.Popen | None = None
        self.cpus = args.cpus
        self.timings: list[tuple[int, float]] = []  # (length, minutes) of the Starships run to the end in this session

    def hours_left(self, lengths: list[int]) -> float:
        """minutes = a + b * length fitted on this session's runs (a Starship's time is mostly fixed overhead, so a per-base rate would not do)."""
        runs = [(n, m) for n, m in self.timings if m > 1]
        if not runs:
            return 0.0
        mean_n = sum(n for n, _ in runs) / len(runs)
        mean_m = sum(m for _, m in runs) / len(runs)
        spread = sum((n - mean_n) ** 2 for n, _ in runs)
        slope = max(0.0, sum((n - mean_n) * (m - mean_m) for n, m in runs) / spread) if len(runs) >= 5 and spread else 0.0
        base = max(0.0, mean_m - slope * mean_n)
        return sum(base + slope * n for n in lengths) / 60

    # ---------------------------------------------------------------- logging and state

    def log(self, message: str) -> None:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}"
        print(line, flush=True)
        with (self.logs / "driver.log").open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def record(self, sample: str, status: str, job_id: str = "", minutes: float | None = None, detail: str = "") -> None:
        new = not self.status_file.exists()
        with self.status_file.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
            if new:
                writer.writerow(["time", "sample", "status", "job_id", "minutes", "detail"])
            writer.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), sample, status, job_id, "" if minutes is None else f"{minutes:.1f}",
                             " ".join(detail.split())])

    def latest(self) -> dict[str, dict[str, str]]:
        state: dict[str, dict[str, str]] = {}
        if self.status_file.exists():
            with self.status_file.open(encoding="utf-8", newline="") as handle:
                for row in csv.DictReader(handle, delimiter="\t"):
                    state[row["sample"]] = row
        return state

    def final_json(self, sample: str) -> Path:
        return self.results / sample / "h_final_output" / f"{sample}.json"

    # ---------------------------------------------------------------- HTTP

    def request(self, path: str, body: bytes | None = None, content_type: str | None = None, timeout: int = 120) -> dict:
        req = urllib.request.Request(self.base + path, data=body, method="POST" if body is not None else "GET")
        if content_type:
            req.add_header("Content-Type", content_type)
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read())

    def post_json(self, path: str, payload: dict) -> dict:
        return self.request(path, json.dumps(payload).encode(), "application/json")

    def health(self) -> dict | None:
        try:
            return self.request("/api/health", timeout=10)
        except Exception:
            return None

    def upload(self, genome: Path) -> dict:
        boundary = uuid.uuid4().hex
        body = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{genome.name}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode()
            + genome.read_bytes()
            + f"\r\n--{boundary}--\r\n".encode()
        )
        return self.request("/api/upload", body, f"multipart/form-data; boundary={boundary}")

    # ---------------------------------------------------------------- server and Docker

    def start_server(self) -> bool:
        funsuite = Path(sys.executable).parent / "funsuite"
        log_path = self.logs / f"server-{stamp()}.log"
        handle = log_path.open("ab")
        self.server = subprocess.Popen(
            [str(funsuite), "view", str(self.results), "--upload-dir", str(self.uploads), "--host", "127.0.0.1", "--port", str(self.args.port),
             "--no-browser"],
            cwd=self.server_cwd, env={**os.environ, "BOKEH_BROWSER": "none"}, stdin=subprocess.DEVNULL, stdout=handle, stderr=subprocess.STDOUT,
            start_new_session=True,  # Ctrl-C in the terminal reaches this script, which stops the server itself
        )
        handle.close()
        deadline = time.time() + SERVER_START_SECONDS
        while time.time() < deadline:
            if self.server.poll() is not None:
                self.log(f"the server exited with code {self.server.returncode} while starting; see {log_path}")
                return False
            if self.health():
                self.log(f"server up on {self.base} (pid {self.server.pid}, log {log_path})")
                return True
            time.sleep(3)
        self.log(f"the server did not answer within {SERVER_START_SECONDS} s; see {log_path}")
        self.stop_server()
        return False

    def stop_server(self) -> None:
        if self.server is None or self.server.poll() is not None:
            self.server = None
            return
        # SIGTERM first: a terminated funsuite process stops the tools of every thread before it exits
        for sig, wait in ((signal.SIGTERM, 120), (signal.SIGKILL, 30)):
            try:
                os.killpg(self.server.pid, sig)
            except ProcessLookupError:
                break
            try:
                self.server.wait(timeout=wait)
                break
            except subprocess.TimeoutExpired:
                continue
        self.server = None

    def ensure_server(self) -> bool:
        """The server answers, or it is started again: three tries now, then every five minutes for an hour."""
        if self.server is not None and self.server.poll() is None and self.health():
            return True
        if self.server is not None:
            self.log("the server is not answering: starting it again")
            self.stop_server()
        deadline = time.time() + 3600
        attempt = 0
        while True:
            attempt += 1
            if self.start_server():
                return True
            if time.time() > deadline:
                return False
            time.sleep(60 if attempt < 3 else 300)

    def docker_ready(self) -> bool:
        try:
            return subprocess.run(["docker", "info"], capture_output=True, timeout=60).returncode == 0
        except Exception:
            return False

    def ensure_docker(self) -> None:
        """InterProScan runs in Docker: wait for it rather than fail every Starship while it is down."""
        if self.docker_ready():
            return
        self.log("Docker is not answering: opening Docker Desktop and waiting for it (InterProScan needs it)")
        subprocess.run(["open", "-a", "Docker"], capture_output=True)
        waited = 0
        while not self.docker_ready():
            time.sleep(30)
            waited += 30
            if waited % 600 == 0:
                self.log(f"still waiting for Docker ({waited // 60} min)")
        self.log("Docker is answering again")

    # ---------------------------------------------------------------- one Starship

    def save_job_log(self, sample: str, job_id: str) -> None:
        try:
            lines = self.request(f"/api/pipeline/logs?job_id={job_id}&offset=0").get("lines") or []
        except Exception:
            return
        with (self.job_logs / f"{sample}.log").open("w", encoding="utf-8") as handle:
            for line in lines:
                handle.write((line if isinstance(line, str) else json.dumps(line)) + "\n")

    def cancel(self, job_id: str) -> None:
        try:
            self.post_json("/api/pipeline/stop", {"job_id": job_id})
        except Exception:
            pass

    def run_one(self, sample: str, genome: Path) -> tuple[str, str, float, str]:
        """(status, job id, minutes, detail): status is completed or failed."""
        tree = self.results / sample
        if tree.exists():
            moved = self.attempts / f"{sample}-{stamp()}"
            shutil.move(str(tree), moved)
            self.log(f"{sample}: an earlier results tree was moved to {moved}")
        options = dict(JOB_OPTIONS, cpus=self.cpus)
        if not self.args.keep_deeptmhmm2:
            options["deeptmhmm2"] = False
        job_id = ""
        for attempt in (1, 2):
            try:
                staged = self.upload(genome)
                started = self.post_json("/api/pipeline/start", dict(options, sample_name=staged["sample_name"], input_folder=staged["staging_dir"]))
                job_id = started["job_id"]
                break
            except urllib.error.HTTPError as error:  # the server refused this Starship: a result to look at, not a server problem
                return "failed", "", 0.0, f"refused at start (HTTP {error.code}): {error.read().decode(errors='replace')[:800]}"
            except Exception as error:
                if attempt == 2 or not self.ensure_server():
                    return "failed", "", 0.0, f"the server did not take the job: {error!r}"
        self.record(sample, "started", job_id)
        t0 = time.time()
        limit = self.args.max_hours * 3600
        misses = 0
        payload: dict = {}
        while True:
            time.sleep(POLL_SECONDS)
            minutes = (time.time() - t0) / 60
            try:
                payload = self.request(f"/api/pipeline/status?job_id={job_id}", timeout=60)
                misses = 0
            except Exception as error:
                misses += 1
                server_gone = self.server is None or self.server.poll() is not None
                if server_gone or misses >= LOST_SERVER_POLLS:
                    self.ensure_server()
                    return "failed", job_id, minutes, f"the server stopped answering during the job ({error!r}); the partial tree is in {tree}"
                continue
            status = payload.get("status")
            if status not in ("running", "pending", "queued", "starting"):
                break
            if time.time() - t0 > limit:
                self.log(f"{sample}: still running after {self.args.max_hours} h: cancelling the job")
                self.cancel(job_id)
                ended = False
                for _ in range(int(CANCEL_WAIT_SECONDS // POLL_SECONDS)):
                    time.sleep(POLL_SECONDS)
                    try:
                        ended = self.request(f"/api/pipeline/status?job_id={job_id}", timeout=60).get("status") not in ("running", "pending")
                    except Exception:
                        break
                    if ended:
                        break
                self.save_job_log(sample, job_id)
                if not ended:
                    self.log(f"{sample}: the job did not end after the cancel: restarting the server")
                    self.stop_server()
                    self.ensure_server()
                return "failed", job_id, (time.time() - t0) / 60, f"ran longer than {self.args.max_hours} h and was cancelled"
        minutes = (time.time() - t0) / 60
        self.save_job_log(sample, job_id)
        job = payload.get("job") or {}
        levels = {stage: (entry or {}).get("level") for stage, entry in (job.get("stage_status") or {}).items()}
        not_complete = ", ".join(f"{stage} {level}" for stage, level in levels.items() if level and level != "complete")
        warnings = len(job.get("warnings") or [])
        if status == "completed":
            if not self.final_json(sample).is_file():
                return "failed", job_id, minutes, f"the job completed but wrote no final output ({self.final_json(sample)})"
            detail = f"steps not complete: {not_complete}" if not_complete else "every step complete"
            return "completed", job_id, minutes, f"{detail}; {warnings} warning(s)"
        error = job.get("error_message") or "the job record gives no error"
        return "failed", job_id, minutes, f"job {status}: {error}" + (f" [steps: {not_complete}]" if not_complete else "")

    # ---------------------------------------------------------------- summaries

    def write_summaries(self, plan: list[tuple[str, Path | None, int]]) -> None:
        state = self.latest()
        fields = ["sample", "length_bp", "status", "minutes", "job_id", "detail", "results"]
        rows = []
        for sample, _genome, length in plan:
            row = state.get(sample, {})
            status = row.get("status", "not run")
            if status == "started":
                status = "interrupted"
            rows.append({"sample": sample, "length_bp": length, "status": status, "minutes": row.get("minutes", ""), "job_id": row.get("job_id", ""),
                         "detail": row.get("detail", ""), "results": str(self.results / sample) if (self.results / sample).exists() else ""})
        for name, keep in (("summary.tsv", lambda r: True), ("failed.tsv", lambda r: r["status"] == "failed")):
            with (self.dir / name).open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
                writer.writeheader()
                writer.writerows(r for r in rows if keep(r))

    def collect(self, samples: list[str]) -> None:
        """Concatenate each final-output table over the completed Starships (one header: the union of the columns, in order of appearance)."""
        out_dir = self.dir / "collected"
        out_dir.mkdir(exist_ok=True)
        state = self.latest()
        done = [s for s in samples if state.get(s, {}).get("status") == "completed" and self.final_json(s).is_file()]
        for table in COLLECTED_TABLES:
            fieldnames: list[str] = []
            rows: list[dict] = []
            for sample in done:
                path = self.results / sample / "h_final_output" / f"{sample}.{table}.tsv"
                if not path.is_file():
                    continue
                with path.open(encoding="utf-8", newline="") as handle:
                    reader = csv.DictReader(handle, delimiter="\t")
                    for name in reader.fieldnames or []:
                        if name not in fieldnames:
                            fieldnames.append(name)
                    rows.extend(reader)
            if fieldnames:
                with (out_dir / f"batch_{table}.tsv").open("w", encoding="utf-8", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter="\t", lineterminator="\n", restval="")
                    writer.writeheader()
                    writer.writerows(rows)
        self.log(f"collected the final-output tables of {len(done)} completed Starship(s) in {out_dir}")


def read_plan(args: argparse.Namespace) -> list[tuple[str, Path | None, int]]:
    """(sample, genome or None, sequence length) for every listed id, the shortest first: a problem shows early, the longest run last."""
    ids = [line.strip() for line in args.ids.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
    unknown = [i for i in args.only or [] if i not in ids]
    if unknown:  # a stray word (an unquoted comment in zsh) must never become a failed Starship
        sys.exit(f"Not started: not in {args.ids.name}: {' '.join(unknown)}")
    manifest: dict[str, tuple[Path, int]] = {}
    with (args.export / "MANIFEST.tsv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            manifest[row["accession"]] = (args.export / row["path"], int(row["sequence_length"] or 0))
    plan = [(i, manifest[i][0] if i in manifest else None, manifest.get(i, (None, 0))[1]) for i in dict.fromkeys(ids)]
    return sorted(plan, key=lambda item: (item[2], item[0]))


def preflight(batch: Batch, args: argparse.Namespace) -> None:
    """What would make every Starship fail is checked once, before the first one, while you are at the terminal."""
    problems = []
    if shutil.which("docker") is None:
        problems.append("the docker command is not on PATH (InterProScan runs in Docker): install or start Docker Desktop")
    if batch.health() is not None:
        problems.append(f"something already answers on port {args.port}: stop it or choose another --port")
    free_gb = shutil.disk_usage(batch.dir).free / 1e9
    if free_gb < 40:
        problems.append(f"only {free_gb:.0f} GB free on the results disk; the 368 Starships need about 25 GB, keep 40 GB free")
    if problems:
        sys.exit("Not started:\n  - " + "\n  - ".join(problems))
    batch.ensure_docker()
    if not batch.start_server():
        sys.exit("Not started: the FunSuite server did not start; its log is in " + str(batch.logs))
    health = batch.health() or {}
    if health.get("env_warning"):
        batch.stop_server()
        sys.exit(f"Not started: the server's environment lacks stored variables:\n{health['env_warning']}")
    batch.cpus = min(args.cpus, int(health.get("cpus") or args.cpus))
    batch.log(f"FunSuite {health.get('version')} (commit {health.get('commit')}); {batch.cpus} CPUs per Starship; "
              f"DeepTMHMM2 {'kept' if args.keep_deeptmhmm2 else 'left out'}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--batch-dir", type=Path, default=DEFAULT_BATCH_DIR, help=f"where results and logs go (default: {DEFAULT_BATCH_DIR})")
    parser.add_argument("--export", type=Path, help="the Starbase GenBank export folder (holds MANIFEST.tsv and genomes/)")
    parser.add_argument("--ids", type=Path, default=HERE / "curated_ids.txt", help="one accession a line (default: curated_ids.txt beside this script)")
    parser.add_argument("--port", type=int, default=8710)
    parser.add_argument("--cpus", type=int, default=os.cpu_count() or 1, help="CPUs per Starship (default: every CPU)")
    parser.add_argument("--max-hours", type=float, default=12.0, help="a Starship still running after this is cancelled and recorded as failed")
    parser.add_argument("--retry-failed", action="store_true", help="run the Starships recorded as failed again")
    parser.add_argument("--keep-deeptmhmm2", action="store_true", help="keep DeepTMHMM2 in BGC Annotate (the default leaves it out)")
    parser.add_argument("--only", nargs="+", metavar="ID", help="run these accessions only")
    parser.add_argument("--collect-only", action="store_true", help="write summary.tsv, failed.tsv and collected/ from what is there, run nothing")
    parser.add_argument("--environment", action="store_true", help="print the environment record (Markdown) and run nothing")
    args = parser.parse_args()
    if args.environment:
        print(environment_markdown(environment_record(args.export)), end="")
        return 0
    if args.export is None:
        parser.error("--export is required (run_batch.sh passes $STARBASE_EXPORT)")
    plan = read_plan(args)  # before Batch(), which makes the folders: a refused --only leaves nothing behind
    batch = Batch(args)
    samples = [s for s, _g, _l in plan]
    if args.collect_only:
        batch.write_summaries(plan)
        batch.collect(samples)
        return 0

    preflight(batch, args)
    record = environment_record(args.export)
    env_stamp = stamp()
    (batch.logs / f"environment-{env_stamp}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    (batch.logs / f"environment-{env_stamp}.md").write_text(environment_markdown(record), encoding="utf-8")
    batch.log(f"environment recorded in {batch.logs / f'environment-{env_stamp}.md'}")
    if shutil.which("caffeinate"):
        subprocess.Popen(["caffeinate", "-dims", "-w", str(os.getpid())])  # the Mac does not sleep while the batch runs
    # Two ways to stop. `touch STOP` in the batch folder: the Starship that runs finishes, then the batch stops, nothing lost. Ctrl-C or
    # `kill $(cat batch.pid)`: at once; the Starship that runs is cancelled and runs again from the start on the next run.
    stop_file = batch.dir / "STOP"
    stop_file.unlink(missing_ok=True)  # a STOP left from an earlier run stops nothing
    pid_file = batch.dir / "batch.pid"
    pid_file.write_text(f"{os.getpid()}\n")

    def stop_now(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop_now)
    state = batch.latest()
    todo = []
    for sample, genome, length in plan:
        last = state.get(sample, {}).get("status")
        if batch.final_json(sample).is_file() and last in (None, "completed"):
            if last is None:
                batch.record(sample, "completed", detail="found complete in results/ (no earlier record)")
            continue
        if last == "failed" and not args.retry_failed:
            continue
        if args.only and sample not in args.only:
            continue
        todo.append((sample, genome, length))
    total_bp = sum(length for _s, _g, length in todo)
    batch.log(f"{len(plan)} Starships listed; {len(todo)} to run now ({total_bp / 1e6:.1f} Mb), the shortest first")
    current = None
    try:
        for index, (sample, genome, length) in enumerate(todo, start=1):
            if stop_file.exists():
                stop_file.unlink(missing_ok=True)
                batch.log(f"STOP file found: stopping before {sample}, with {len(todo) - index + 1} Starship(s) left; run the script again to resume")
                break
            current = (sample, "")
            if genome is None or not genome.is_file():
                batch.record(sample, "failed", detail=f"no genome file in the export for {sample}")
                batch.log(f"[{index}/{len(todo)}] {sample}: FAILED: no genome file in the export")
                continue
            try:
                batch.ensure_docker()
                if not batch.ensure_server():
                    batch.record(sample, "failed", detail="the FunSuite server could not be started for this Starship")
                    batch.log(f"[{index}/{len(todo)}] {sample}: FAILED: the server could not be started")
                    continue
                batch.log(f"[{index}/{len(todo)}] {sample}: starting ({length:,} bp)")
                status, job_id, minutes, detail = batch.run_one(sample, genome)
            except Exception as error:  # an error of this script (a full disk, a bug) fails this Starship only, never the batch
                job_id = (batch.latest().get(sample) or {}).get("job_id", "")
                if job_id:
                    batch.cancel(job_id)
                status, minutes, detail = "failed", 0.0, f"error in the batch script: {error!r}"
            batch.record(sample, status, job_id, minutes, detail)
            batch.timings.append((length, minutes))
            eta_h = batch.hours_left([length for _s, _g, length in todo[index:]])
            batch.log(f"[{index}/{len(todo)}] {sample}: {status.upper()} after {minutes:.1f} min: {detail[:300]} "
                      f"(about {eta_h:.0f} h left for {len(todo) - index} Starship(s))")
            try:
                batch.write_summaries(plan)
            except Exception as error:
                batch.log(f"could not write summary.tsv: {error!r}")
        current = None
    except KeyboardInterrupt:
        signal.signal(signal.SIGINT, signal.SIG_IGN)  # a second Ctrl-C must not leave the server running
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        batch.log("stopped at once (Ctrl-C or kill): cancelling the Starship that runs, it runs again on the next start")
        if current:
            jobs = batch.latest().get(current[0], {})
            if jobs.get("status") == "started":
                batch.cancel(jobs.get("job_id", ""))
                batch.record(current[0], "interrupted", jobs.get("job_id", ""), detail="the batch was stopped; it runs again on the next start")
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        pid_file.unlink(missing_ok=True)
        batch.stop_server()
        batch.write_summaries(plan)
        batch.collect(samples)
    state = batch.latest()
    counts: dict[str, int] = {}
    for sample in samples:
        status = state.get(sample, {}).get("status", "not run")
        counts[status] = counts.get(status, 0) + 1
    batch.log("batch ended: " + ", ".join(f"{n} {s}" for s, n in sorted(counts.items())))
    failed = [s for s in samples if state.get(s, {}).get("status") == "failed"]
    if failed:
        batch.log(f"{len(failed)} failed Starship(s) to revisit, with their reasons, in {batch.dir / 'failed.tsv'}: " + " ".join(failed))
    if shutil.which("osascript"):
        subprocess.run(["osascript", "-e", f'display notification "{counts}" with title "FunSuite batch ended"'], capture_output=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
