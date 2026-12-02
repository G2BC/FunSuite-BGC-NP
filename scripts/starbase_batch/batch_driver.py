"""Run FunSuite-BGC-NP over a list of Starships through local FunSuite web servers' job API: the route the six-Starship pilot of 2026-11-01 ran,
with the pilot's options (Gene Prediction combined with NCBI host models; antiSMASH, f-BGM, FunBGCeX, icsBGC, starfish, CoreFinder; every opt-in but
eggNOG-mapper's sensitive search: PARAS, HIT-EC, ConTP, CUPP, CHAMOIS, Deep-PK) and DeepTMHMM2 left out of BGC Annotate.

The Starships are the accessions of --ids (default: curated_ids.txt, the 368 curated Starships) or, with --whole-export, every accession of the
export's MANIFEST.tsv. One Starship runs at a time by default; --workers N starts N servers on consecutive ports and runs one Starship on each at the
same time, from one queue, the shortest first (the Linux workstation runs 12 at a time with 4 threads each). A Starship that fails is recorded and the batch goes on
with the next one. A server that stops is started again, and the container engine is waited for where InterProScan runs in one (its install record
names docker or podman; on Linux it runs natively and nothing is waited for); neither is counted against a Starship it did not touch. A re-run
skips the Starships already completed and those that failed (--retry-failed runs those again); one that was running when the batch was stopped runs
again. Nothing here changes a result: every value is the pipeline's.

Run it through run_batch.sh, which activates the environment; README.md beside it says what it runs and on what. Files, under --batch-dir:
  results/<sample>/        each Starship's results tree (h_final_output/ is the final output)
  status.tsv               one line per event (started, completed, failed, interrupted), appended
  summary.tsv, failed.tsv  the latest state of every Starship, rewritten after each one
  collected/batch_*.tsv    the final-output tables of every completed Starship, concatenated
  logs/driver.log          this script's log; logs/jobs/<sample>.log the job's own log; logs/server-*.log the servers' (one per worker)
  logs/environment-*.md    the machine, FunSuite commit, tool environments and databases, recorded at each start (also as .json)
  attempts/                a results tree of an earlier attempt, moved aside before a Starship runs again
  uploads/, server_cwd/    each server's staging and working folders (one subfolder per worker with --workers above 1)
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from pathlib import Path

POLL_SECONDS = 30
WAIT_SECONDS = 1.0  # how often the main thread looks up from waiting for the workers, to take a Ctrl-C
INTERRUPT_JOIN_SECONDS = 180  # after a Ctrl-C: how long the workers get to cancel their jobs
SERVER_START_SECONDS = 300
CANCEL_WAIT_SECONDS = 20 * 60
LOST_SERVER_POLLS = 10  # five minutes of polls that get no answer: the job is lost with the server
MIN_BATCH_FREE_GB = 40  # free space the results disk keeps, however few Starships are left to run
# What the results of a Starship take. The 368 curated Starships (52.7 Mb) left 17.1 GB of results with v0.2.0 (0.325 GB per Mb; counted in disk blocks,
# 17.4 GB or 0.33 GB per Mb, the figure used here). A straight-line fit of the size on the length also holds 5 MB per Starship that no length explains,
# which the margin covers for a list of shorter Starships than those (the whole export, 329.7 Mb in 4,673 records, needs 119 GB by that fit, 123 GB in disk blocks).
RESULTS_GB_PER_MB = 0.33
RESULTS_MARGIN = 1.25  # of free space over what the Starships left to run are expected to take
MIN_TMP_FREE_GB = 5  # where the tools put their temporary files: TMPDIR, else /tmp
OPEN_FILES_WANTED = 8192  # the soft `ulimit -n` the servers and their tools get on Linux, where it is 1024 by default (never above the hard limit)
DAEMON_ENGINES = ("docker", "podman")  # the InterProScan container engines that need a daemon to answer; any other value needs none
INSTALL_RECORD = "funsuite_install.json"
HOST_PROFILE = "scripts/linux_host/funsuite-host.sh"
DEFAULT_BATCH_DIR = Path.home() / "funsuite-batch" / "starbase-curated"
DEFAULT_WHOLE_EXPORT_DIR = Path.home() / "funsuite-batch" / "starbase-whole-export"  # apart from the curated batch's: a re-run resumes what a folder holds
HERE = Path(__file__).resolve().parent
CURATED_IDS = HERE / "curated_ids.txt"
MANIFEST = "MANIFEST.tsv"
COLLECTED_TABLES = ("genome_summary", "starship_summary", "bgc_summary", "compounds", "genes", "starship_components")

# The pilot's options (scratchpad pilot_drive.py of 2026-11-01). Standalone CASSIS takes no part: it needs anchor locus tags before the run, and
# Gene Prediction makes them. icsBGC still delimits its own anchors with cassis.pl.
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


def _read_text(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _usable(text: str) -> bool:
    """False for what _run and _read_text give where a command or file is not there."""
    return bool(text) and not text.startswith("not available")


def interproscan_execution() -> tuple[str | None, str]:
    """(the container engine the InterProScan install record names, or None; how that was read): ``docker`` or ``podman`` need a daemon that answers,
    anything else (``native`` on Linux, ``apptainer``, ``singularity``) and an absent record need none."""
    try:
        from funsuite_bgc_np.interproscan import interproscan_dir, interproscan_install_record

        install = interproscan_dir()
        record = interproscan_install_record(install)
    except Exception as error:  # a record of the environment never stops the batch
        return None, f"not read ({error.__class__.__name__})"
    if record is None:
        return None, f"no install record ({INSTALL_RECORD}) in {install}"
    if record.get("execution") == "native":  # the member tools installed natively, no container engine (container_engine is None)
        return "native", f"install record {install}/{INSTALL_RECORD}: execution 'native'"
    engine = record.get("container_engine")
    return (str(engine) if engine else None), f"install record {install}/{INSTALL_RECORD}: container_engine {engine!r}"


def _words(value: int, word: str) -> str:
    return f"{value} {word}{'' if value == 1 else 's'}"


def _size(n_bytes: float) -> str:
    return f"{n_bytes / 1e12:.1f} TB" if n_bytes >= 1e12 else f"{n_bytes / 1e9:.1f} GB"


def _gib(kib: int) -> str:
    return f"{kib / 2**20:.0f} GiB"


def _fields(text: str, separator: str = ":") -> dict[str, str]:
    """The first value of every ``key: value`` line (lscpu, /proc/cpuinfo, /proc/meminfo, /etc/os-release uses ``=``)."""
    found: dict[str, str] = {}
    for line in text.splitlines():
        key, _, value = line.partition(separator)
        found.setdefault(key.strip(), value.strip())
    return found


def _mount_of(path: str, mounts: str) -> tuple[str, str, str] | None:
    """(device, mount point, filesystem type) of the longest mount point holding ``path``, from the text of /proc/mounts."""
    best = None
    for line in mounts.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        point = parts[1].replace("\\040", " ")
        if (point == "/" or path == point or path.startswith(point.rstrip("/") + "/")) and (best is None or len(point) > len(best[1])):
            best = (parts[0], point, parts[2])
    return best


def _place(path: str, mounts: str, usage: Callable) -> str:
    """``<path> on <device> (<filesystem>), <free> free of <total>``."""
    mount = _mount_of(path, mounts)
    on = f" on {mount[0]} ({mount[2]})" if mount else ""
    try:
        disk = usage(path)
        return f"{path}{on}, {_size(disk.free)} free of {_size(disk.total)}"
    except OSError as error:
        return f"{path}{on}, free space not available ({error.__class__.__name__})"


def _open_files_limit() -> tuple[int | None, int | None]:
    """(soft, hard) `ulimit -n`; None is unlimited."""
    import resource

    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    return tuple(None if value == resource.RLIM_INFINITY else value for value in (soft, hard))  # type: ignore[return-value]


def _usable_cpus() -> int:
    try:
        return len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        return os.cpu_count() or 1


def raise_open_files_limit(wanted: int = OPEN_FILES_WANTED, platform_name: str | None = None, resource_module=None) -> str | None:
    """Linux: raise the soft `ulimit -n` (1024 on a stock Ubuntu) to ``wanted``, at most the hard limit, for the servers and the tools they start
    (children inherit it). Returns the log line, or None when nothing changed (macOS and the other platforms are left as they are)."""
    if not (platform_name or sys.platform).startswith("linux"):
        return None
    if resource_module is None:
        import resource as resource_module
    soft, hard = resource_module.getrlimit(resource_module.RLIMIT_NOFILE)
    infinity = resource_module.RLIM_INFINITY
    target = wanted if hard == infinity else min(wanted, hard)
    if soft == infinity or soft >= target:
        return None
    resource_module.setrlimit(resource_module.RLIMIT_NOFILE, (target, hard))
    return f"open files limit raised from {soft} to {target} (hard limit {'unlimited' if hard == infinity else hard}) for the servers and their tools"


def macos_system() -> dict[str, str]:
    docker = _run(["docker", "version", "--format", "{{.Server.Platform.Name}} {{.Server.Version}}"])
    engine, engine_cpus, engine_memory = (_run(["docker", "info", "--format", "{{.OperatingSystem}}|{{.NCPU}}|{{.MemTotal}}"]).split("|") + ["", ""])[:3]
    memory = _run(["sysctl", "-n", "hw.memsize"])
    return {
        "macos": f"{_run(['sw_vers', '-productVersion'])} ({_run(['sw_vers', '-buildVersion'])})",
        "model": _run(["sysctl", "-n", "hw.model"]),
        "chip": _run(["sysctl", "-n", "machdep.cpu.brand_string"]),
        "cores": f"{_run(['sysctl', '-n', 'hw.ncpu'])} ({_run(['sysctl', '-n', 'hw.perflevel0.physicalcpu'])} performance, "
                 f"{_run(['sysctl', '-n', 'hw.perflevel1.physicalcpu'])} efficiency)",
        "memory": f"{int(memory) / 2**30:.0f} GiB" if memory.isdigit() else memory,
        "container_engine": f"{docker} ({engine}, {engine_cpus} CPUs, "
                            f"{int(engine_memory) / 2**30:.1f} GiB)" if engine_memory.isdigit() else f"{docker} ({engine})",
        "conda": _run([os.environ.get("CONDA_EXE", "conda"), "--version"]),
    }


def linux_system(batch_dir: Path | str | None = None, *, read: Callable[[str], str] = _read_text, run: Callable[..., str] = _run,
                 usage: Callable = shutil.disk_usage, environ: dict[str, str] | None = None, open_files: Callable | None = None,
                 usable_cpus: Callable[[], int] | None = None, interproscan: Callable[[], tuple[str | None, str]] | None = None) -> dict[str, str]:
    """The Linux host as /etc/os-release, uname, ldd, lscpu, /proc and the filesystems say it. Everything is read through the arguments (a test
    gives it file contents and command outputs); no command here is docker, sw_vers or sysctl, and nothing the host lacks stops the record."""
    environ = os.environ if environ is None else environ
    release = _fields(read("/etc/os-release"), "=")
    cpuinfo = read("/proc/cpuinfo")
    cpu = _fields(cpuinfo)
    flags = set(next((line.partition(":")[2].split() for line in cpuinfo.splitlines() if line.startswith("flags")), []))
    lscpu_text = run(["lscpu"])
    lscpu = _fields(lscpu_text) if _usable(lscpu_text) else {}
    logical = lscpu.get("CPU(s)") or str(sum(1 for line in cpuinfo.splitlines() if line.startswith("processor")) or "")
    if all(lscpu.get(key, "").isdigit() for key in ("Socket(s)", "Core(s) per socket", "Thread(s) per core")):
        topology = (f"{_words(int(lscpu['Socket(s)']), 'socket')} x {_words(int(lscpu['Core(s) per socket']), 'core')} x "
                    f"{_words(int(lscpu['Thread(s) per core']), 'thread')} ({logical} logical CPUs)")
    else:  # no lscpu: /proc/cpuinfo's own physical ids, "cpu cores" and "siblings"
        sockets = len({line.partition(":")[2].strip() for line in cpuinfo.splitlines() if line.startswith("physical id")})
        cores, siblings = cpu.get("cpu cores", ""), cpu.get("siblings", "")
        topology = (f"{_words(sockets, 'socket')} x {_words(int(cores), 'core')} x {_words(int(siblings) // int(cores), 'thread')} ({logical} logical CPUs)"
                    if sockets and cores.isdigit() and siblings.isdigit() and int(cores) else f"{logical} logical CPUs")
    memory = _fields(read("/proc/meminfo"))
    total, available = (int(memory.get(key, "0 kB").split()[0]) for key in ("MemTotal", "MemAvailable"))
    mounts = read("/proc/mounts")
    kernel, machine = run(["uname", "-sr"]), run(["uname", "-m"])
    ldd = run(["ldd", "--version"]).splitlines()
    load = read("/proc/loadavg").split()[:3]
    soft, hard = (open_files or _open_files_limit)()
    engine, how = (interproscan or interproscan_execution)()
    tmp = environ.get("TMPDIR") or "/tmp"
    system = {
        "os": release.get("PRETTY_NAME", "").strip('"') or "not available",
        "kernel": f"{kernel} {machine}" if _usable(kernel) else "not available",
        "glibc": ldd[0] if ldd and _usable(ldd[0]) else "not available",
        "cpu": cpu.get("model name", "not available"),
        "cpu_topology": topology,
        "avx512": "yes (avx512f)" if "avx512f" in flags else "no",
        "cpus_usable": f"{(usable_cpus or _usable_cpus)()} (the affinity of this process)",
        "memory": f"{_gib(total)} total, {_gib(available)} available" if total else "not available",
        "load_average": " ".join(load) + " (1, 5 and 15 minutes, at the start)" if load else "not available",
    }
    if batch_dir is not None:
        system["batch_dir"] = _place(str(batch_dir), mounts, usage)
    system["tmpdir"] = (f"TMPDIR={tmp}" if environ.get("TMPDIR") else "TMPDIR unset, /tmp") + ": " + _place(tmp, mounts, usage)
    system["open_files"] = f"{'unlimited' if soft is None else soft} soft, {'unlimited' if hard is None else hard} hard"
    system["interproscan"] = f"{engine or 'no container engine'} ({how})"
    system["conda"] = run([environ.get("CONDA_EXE", "conda"), "--version"])
    return system


def system_record(batch_dir: Path | str | None = None, platform_name: str | None = None) -> dict[str, str]:
    """The machine part of the environment record, by platform: macOS as v0.1.0 recorded it, Linux as linux_system reads it."""
    name = platform_name or sys.platform
    if name == "darwin":
        return macos_system()
    if name.startswith("linux"):
        return linux_system(batch_dir)
    return {"system": platform.platform()}


def environment_record(export: Path | None = None, batch_dir: Path | None = None, listed: dict | None = None) -> dict:
    """The machine, the FunSuite code, the tool environments, the upstream clones and the databases and models, as this host has them now; with
    ``listed`` (list_record's), the list the Starships came from."""
    from funsuite_bgc_np.provenance import current_provenance
    from funsuite_bgc_np.tool_assets import third_party_dir

    record: dict = {
        "recorded": time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "system": system_record(batch_dir),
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
    if export is not None and (export / MANIFEST).is_file():
        import hashlib

        record["input"] = {"export": export.name, "manifest_sha256": hashlib.sha256((export / MANIFEST).read_bytes()).hexdigest(), **(listed or {})}
    return record


def environment_markdown(record: dict) -> str:
    lines = [f"# Environment recorded {record['recorded']}", "", "| Item | Value |", "| --- | --- |"]
    labels = {"macos": "macOS", "model": "Mac model", "chip": "Chip", "cores": "CPU cores", "memory": "Memory", "container_engine": "Container engine",
              "conda": "Conda", "os": "Operating system", "kernel": "Kernel", "glibc": "glibc", "cpu": "CPU", "cpu_topology": "CPU topology",
              "avx512": "AVX-512", "cpus_usable": "CPUs this process may use", "load_average": "Load average", "batch_dir": "Batch folder",
              "tmpdir": "Temporary files", "open_files": "Open files limit (ulimit -n)", "interproscan": "InterProScan runs in"}
    lines += [f"| {labels.get(key, key)} | {value} |" for key, value in record["system"].items()]
    code = record["funsuite"]
    lines += [f"| FunSuite-BGC-NP | {code.get('funsuite_version')}, commit {code.get('funsuite_commit')}, uncommitted changes: {code.get('funsuite_dirty')} |"]
    if "input" in record:
        lines += [f"| Input | {record['input']['export']}, MANIFEST.tsv sha256 {record['input']['manifest_sha256']} |"]
        if "list" in record["input"]:
            lines += [f"| Starships run | {record['input']['list']}: {record['input']['records']:,} records |"]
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
    """What every worker shares: the folders, the queue, the state files (written one at a time, under one lock), the log and the stop switches."""

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.dir = args.batch_dir.resolve()
        self.workers_n = getattr(args, "workers", 1)
        self.results = self.dir / "results"
        self.logs = self.dir / "logs"
        self.job_logs = self.logs / "jobs"
        self.attempts = self.dir / "attempts"
        for path in (self.results, self.job_logs, self.attempts):
            path.mkdir(parents=True, exist_ok=True)
        self.status_file = self.dir / "status.tsv"
        self.stop_file = self.dir / "STOP"
        self.cpus = args.cpus
        self.engine: str | None = None  # the container engine InterProScan runs in and that must answer (docker, podman), else None
        self.timings: list[tuple[int, float]] = []  # (length, minutes) of the Starships run to the end in this session
        self.lock = threading.RLock()  # the state files, the log and the queue
        self.engine_lock = threading.Lock()  # one worker waits for the container engine, the others wait behind it
        self.abort = threading.Event()  # Ctrl-C or SIGTERM: every worker cancels its job at once
        self.stop_event = threading.Event()  # the STOP file was seen: no worker takes another Starship
        self.plan: list[tuple[str, Path | None, int]] = []
        self.todo: list[tuple[str, Path | None, int]] = []  # the queue, the shortest first
        self.next_index = 0
        self.finished: set[str] = set()
        self.running: set[str] = set()

    def hours_left(self, lengths: list[int], workers: int = 1) -> float:
        """minutes = a + b * length fitted on this session's runs (a Starship's time is mostly fixed overhead, so a per-base rate would not do);
        the Starships left are spread over the workers, each of whose times already holds the others' load."""
        runs = [(n, m) for n, m in self.timings if m > 1]
        if not runs:
            return 0.0
        mean_n = sum(n for n, _ in runs) / len(runs)
        mean_m = sum(m for _, m in runs) / len(runs)
        spread = sum((n - mean_n) ** 2 for n, _ in runs)
        slope = max(0.0, sum((n - mean_n) * (m - mean_m) for n, m in runs) / spread) if len(runs) >= 5 and spread else 0.0
        base = max(0.0, mean_m - slope * mean_n)
        return sum(base + slope * n for n in lengths) / 60 / max(1, workers)

    def sleep(self, seconds: float) -> bool:
        """Wait; True when the batch is being stopped at once (the wait ends early then)."""
        return self.abort.wait(seconds)

    # ---------------------------------------------------------------- logging and state

    def log(self, message: str) -> None:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}"
        with self.lock:
            print(line, flush=True)
            with (self.logs / "driver.log").open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")

    def record(self, sample: str, status: str, job_id: str = "", minutes: float | None = None, detail: str = "") -> None:
        with self.lock:
            new = not self.status_file.exists()
            with self.status_file.open("a", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
                if new:
                    writer.writerow(["time", "sample", "status", "job_id", "minutes", "detail"])
                writer.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), sample, status, job_id, "" if minutes is None else f"{minutes:.1f}",
                                 " ".join(detail.split())])

    def latest(self) -> dict[str, dict[str, str]]:
        state: dict[str, dict[str, str]] = {}
        with self.lock:
            if self.status_file.exists():
                with self.status_file.open(encoding="utf-8", newline="") as handle:
                    for row in csv.DictReader(handle, delimiter="\t"):
                        state[row["sample"]] = row
        return state

    def final_json(self, sample: str) -> Path:
        return self.results / sample / "h_final_output" / f"{sample}.json"

    # ---------------------------------------------------------------- the queue

    def take(self) -> tuple[int, str, Path | None, int] | None:
        """The next Starship (its 1-based place in the queue, id, genome, length), or None: the queue is empty, the batch is being stopped at once, or
        the STOP file was found (by this call or an earlier one: the file is removed when first seen, and no worker takes another Starship)."""
        with self.lock:
            if self.abort.is_set() or self.next_index >= len(self.todo):
                return None
            if self.stop_event.is_set() or self.stop_file.exists():
                if not self.stop_event.is_set():
                    self.stop_file.unlink(missing_ok=True)
                    self.stop_event.set()
                    self.log(f"STOP file found: stopping before {self.todo[self.next_index][0]}, with {len(self.todo) - self.next_index} Starship(s) left"
                             f"{' (the Starships that run finish first)' if self.workers_n > 1 else ''}; run the script again to resume")
                return None
            item = (self.next_index + 1, *self.todo[self.next_index])
            self.next_index += 1
            return item

    def set_running(self, sample: str, running: bool) -> None:
        with self.lock:
            (self.running.add if running else self.running.discard)(sample)

    def mark_finished(self, sample: str) -> None:
        with self.lock:
            self.finished.add(sample)

    def lengths_left(self) -> list[int]:
        with self.lock:
            return [length for sample, _genome, length in self.todo if sample not in self.finished]

    # ---------------------------------------------------------------- the container engine

    def engine_ready(self) -> bool:
        try:
            return subprocess.run([str(self.engine), "info"], capture_output=True, timeout=60).returncode == 0
        except Exception:
            return False

    def ensure_engine(self) -> None:
        """InterProScan runs in a container where its install record says docker or podman: wait for the engine rather than fail every Starship
        while it is down. Nothing is probed or waited for with any other engine (on Linux InterProScan runs natively)."""
        if self.engine is None:
            return
        name = self.engine.capitalize()
        with self.engine_lock:
            if self.engine_ready():
                return
            if self.engine == "docker" and sys.platform == "darwin":
                self.log("Docker is not answering: opening Docker Desktop and waiting for it (InterProScan needs it)")
                subprocess.run(["open", "-a", "Docker"], capture_output=True)
            else:
                self.log(f"{name} is not answering: waiting for it (InterProScan needs it)")
            waited = 0
            while not self.engine_ready():
                if self.sleep(30):
                    return
                waited += 30
                if waited % 600 == 0:
                    self.log(f"still waiting for {name} ({waited // 60} min)")
            self.log(f"{name} is answering again")

    # ---------------------------------------------------------------- summaries

    def write_summaries(self, plan: list[tuple[str, Path | None, int]]) -> None:
        with self.lock:
            state = self.latest()
            fields = ["sample", "length_bp", "status", "minutes", "job_id", "detail", "results"]
            rows = []
            for sample, _genome, length in plan:
                row = state.get(sample, {})
                status = row.get("status", "not run")
                if status == "started":  # a Starship a worker runs now, else one a batch that was stopped left running
                    status = "running" if sample in self.running else "interrupted"
                rows.append({"sample": sample, "length_bp": length, "status": status, "minutes": row.get("minutes", ""), "job_id": row.get("job_id", ""),
                             "detail": row.get("detail", ""), "results": str(self.results / sample) if (self.results / sample).exists() else ""})
            for name, keep in (("summary.tsv", lambda r: True), ("failed.tsv", lambda r: r["status"] == "failed")):
                target = self.dir / name
                temp = target.with_name(name + ".part")  # whole or not at all: someone may be reading the file while the batch runs
                with temp.open("w", encoding="utf-8", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
                    writer.writeheader()
                    writer.writerows(r for r in rows if keep(r))
                os.replace(temp, target)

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


class Worker:
    """One FunSuite server on its own port and at most one Starship at a time on it, from the batch's queue."""

    def __init__(self, batch: Batch, index: int) -> None:
        self.batch = batch
        self.index = index
        self.port = batch.args.port + index
        self.base = f"http://127.0.0.1:{self.port}"
        many = batch.workers_n > 1
        self.name = f"worker {index + 1}"
        self.tag = f"[{self.name}] " if many else ""
        folder = f"worker-{index + 1}"
        self.uploads = batch.dir / "uploads" / folder if many else batch.dir / "uploads"
        self.server_cwd = batch.dir / "server_cwd" / folder if many else batch.dir / "server_cwd"  # empty: the server's tool probes read nothing from it
        for path in (self.uploads, self.server_cwd):
            path.mkdir(parents=True, exist_ok=True)
        self.server: subprocess.Popen | None = None

    def log(self, message: str) -> None:
        self.batch.log(f"{self.tag}{message}")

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

    # ---------------------------------------------------------------- the server

    def start_server(self) -> bool:
        funsuite = Path(sys.executable).parent / "funsuite"
        who = self.name.replace(" ", "-") + "-" if self.batch.workers_n > 1 else ""
        log_path = self.batch.logs / f"server-{who}{stamp()}.log"
        handle = log_path.open("ab")
        self.server = subprocess.Popen(
            [str(funsuite), "view", str(self.batch.results), "--upload-dir", str(self.uploads), "--host", "127.0.0.1", "--port", str(self.port),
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
            if self.batch.sleep(3):
                self.stop_server()
                return False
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
            if time.time() > deadline or self.batch.sleep(60 if attempt < 3 else 300):
                return False

    # ---------------------------------------------------------------- one Starship

    def save_job_log(self, sample: str, job_id: str) -> None:
        try:
            lines = self.request(f"/api/pipeline/logs?job_id={job_id}&offset=0").get("lines") or []
        except Exception:
            return
        with (self.batch.job_logs / f"{sample}.log").open("w", encoding="utf-8") as handle:
            for line in lines:
                handle.write((line if isinstance(line, str) else json.dumps(line)) + "\n")

    def cancel(self, job_id: str) -> None:
        try:
            self.post_json("/api/pipeline/stop", {"job_id": job_id})
        except Exception:
            pass

    def run_one(self, sample: str, genome: Path) -> tuple[str, str, float, str]:
        """(status, job id, minutes, detail): status is completed, failed, or interrupted (the batch was stopped at once while the job ran)."""
        batch = self.batch
        tree = batch.results / sample
        if tree.exists():
            moved = batch.attempts / f"{sample}-{stamp()}"
            shutil.move(str(tree), moved)
            self.log(f"{sample}: an earlier results tree was moved to {moved}")
        options = dict(JOB_OPTIONS, cpus=batch.cpus)
        if not batch.args.keep_deeptmhmm2:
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
        batch.record(sample, "started", job_id, detail=f"{self.name} (port {self.port})" if batch.workers_n > 1 else "")
        t0 = time.time()
        limit = batch.args.max_hours * 3600
        misses = 0
        payload: dict = {}
        while True:
            if batch.sleep(POLL_SECONDS):
                return "interrupted", job_id, (time.time() - t0) / 60, ""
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
                self.log(f"{sample}: still running after {batch.args.max_hours} h: cancelling the job")
                self.cancel(job_id)
                ended = False
                for _ in range(int(CANCEL_WAIT_SECONDS // POLL_SECONDS)):
                    if batch.sleep(POLL_SECONDS):
                        break
                    try:
                        ended = self.request(f"/api/pipeline/status?job_id={job_id}", timeout=60).get("status") not in ("running", "pending")
                    except Exception:
                        break
                    if ended:
                        break
                self.save_job_log(sample, job_id)
                if not ended and not batch.abort.is_set():
                    self.log(f"{sample}: the job did not end after the cancel: restarting the server")
                    self.stop_server()
                    self.ensure_server()
                return "failed", job_id, (time.time() - t0) / 60, f"ran longer than {batch.args.max_hours} h and was cancelled"
        minutes = (time.time() - t0) / 60
        self.save_job_log(sample, job_id)
        job = payload.get("job") or {}
        levels = {stage: (entry or {}).get("level") for stage, entry in (job.get("stage_status") or {}).items()}
        not_complete = ", ".join(f"{stage} {level}" for stage, level in levels.items() if level and level != "complete")
        warnings = len(job.get("warnings") or [])
        if status == "completed":
            if not batch.final_json(sample).is_file():
                return "failed", job_id, minutes, f"the job completed but wrote no final output ({batch.final_json(sample)})"
            detail = f"steps not complete: {not_complete}" if not_complete else "every step complete"
            return "completed", job_id, minutes, f"{detail}; {warnings} warning(s)"
        error = job.get("error_message") or "the job record gives no error"
        return "failed", job_id, minutes, f"job {status}: {error}" + (f" [steps: {not_complete}]" if not_complete else "")

    def process(self, index: int, sample: str, genome: Path | None, length: int) -> None:
        """One Starship, from the queue to its record: it ends completed or failed (never an exception), or interrupted when the batch is stopped."""
        batch = self.batch
        head = f"{self.tag}[{index}/{len(batch.todo)}] {sample}"
        if genome is None or not genome.is_file():
            batch.record(sample, "failed", detail=f"no genome file in the export for {sample}")
            batch.log(f"{head}: FAILED: no genome file in the export")
            batch.mark_finished(sample)
            return
        batch.set_running(sample, True)
        job_id = ""
        try:
            batch.ensure_engine()
            if batch.abort.is_set():
                return
            if not self.ensure_server():
                if batch.abort.is_set():
                    return
                batch.record(sample, "failed", detail="the FunSuite server could not be started for this Starship")
                batch.log(f"{head}: FAILED: the server could not be started")
                batch.mark_finished(sample)
                return
            batch.log(f"{head}: starting ({length:,} bp)")
            status, job_id, minutes, detail = self.run_one(sample, genome)
        except Exception as error:  # an error of this script (a full disk, a bug) fails this Starship only, never the batch
            job_id = (batch.latest().get(sample) or {}).get("job_id", "")
            if job_id:
                self.cancel(job_id)
            status, minutes, detail = "failed", 0.0, f"error in the batch script: {error!r}"
        finally:
            batch.set_running(sample, False)
        if status == "interrupted" or (batch.abort.is_set() and status != "completed"):  # stopped at once: it runs again on the next start
            if job_id:
                self.cancel(job_id)
                batch.record(sample, "interrupted", job_id, detail="the batch was stopped; it runs again on the next start")
                batch.log(f"{head}: interrupted: the job was cancelled, the Starship runs again on the next start")
            return
        batch.record(sample, status, job_id, minutes, detail)
        batch.mark_finished(sample)
        with batch.lock:
            batch.timings.append((length, minutes))
        left = batch.lengths_left()
        batch.log(f"{head}: {status.upper()} after {minutes:.1f} min: {detail[:300]} "
                  f"(about {batch.hours_left(left, batch.workers_n):.0f} h left for {len(left)} Starship(s))")
        try:
            batch.write_summaries(batch.plan)
        except Exception as error:
            batch.log(f"could not write summary.tsv: {error!r}")

    def loop(self) -> None:
        """Take Starships from the queue until it is empty or the batch is stopped."""
        try:
            while True:
                item = self.batch.take()
                if item is None:
                    return
                self.process(*item)
        except Exception as error:  # a bug of this script: this worker ends, the others go on
            self.log(f"worker ended by an error of the batch script: {error!r}")


def read_plan(args: argparse.Namespace) -> list[tuple[str, Path | None, int]]:
    """(sample, genome or None, sequence length) for every listed id, the shortest first: a problem shows early, the longest run last.
    The ids are those of ``args.ids``, or with ``--whole-export`` every accession of the export's MANIFEST.tsv.
    With ``--longest-first`` the longest come first: with several workers the long Starships then do not run together at the end
    while the other workers wait (the time to finish is shorter)."""
    whole = getattr(args, "whole_export", False)
    manifest: dict[str, tuple[Path, int]] = {}
    with (args.export / MANIFEST).open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            manifest[row["accession"]] = (args.export / row["path"], int(row["sequence_length"] or 0))
    ids = list(manifest) if whole else [line.strip() for line in args.ids.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
    unknown = [i for i in args.only or [] if i not in ids]
    if unknown:  # a stray word (an unquoted comment in zsh) must never become a failed Starship
        sys.exit(f"Not started: not in {MANIFEST if whole else args.ids.name}: {' '.join(unknown)}")
    plan = [(i, manifest[i][0] if i in manifest else None, manifest.get(i, (None, 0))[1]) for i in dict.fromkeys(ids)]
    if getattr(args, "longest_first", False):
        return sorted(plan, key=lambda item: (-item[2], item[0]))
    return sorted(plan, key=lambda item: (item[2], item[0]))


def list_record(args: argparse.Namespace, plan: list[tuple[str, Path | None, int]]) -> dict[str, str | int]:
    """Which list the Starships came from and how many records it holds: what the log and the environment record say of the batch's input."""
    name = f"{MANIFEST} (every accession, --whole-export)" if getattr(args, "whole_export", False) else args.ids.name
    return {"list": name, "records": len(plan)}


def results_space_gb(megabases: float) -> int:
    """The free GB (rounded up) the results disk must have to run ``megabases`` Mb of Starships: what their results are expected to take, with the
    margin, never under MIN_BATCH_FREE_GB."""
    return max(MIN_BATCH_FREE_GB, math.ceil(megabases * RESULTS_GB_PER_MB * RESULTS_MARGIN))


def pending(batch: Batch, plan: list[tuple[str, Path | None, int]], args: argparse.Namespace) -> tuple[list[tuple[str, Path | None, int]], list[str]]:
    """(the Starships to run now, those found complete in results/ with no record of it): completed and failed ones are skipped (a re-run resumes)."""
    state = batch.latest()
    todo, found = [], []
    for sample, genome, length in plan:
        last = state.get(sample, {}).get("status")
        if batch.final_json(sample).is_file() and last in (None, "completed"):
            if last is None:
                found.append(sample)
            continue
        if last == "failed" and not args.retry_failed:
            continue
        if args.only and sample not in args.only:
            continue
        todo.append((sample, genome, length))
    return todo, found


def tmp_dir() -> Path:
    """Where the tools put their temporary files: TMPDIR, else /tmp."""
    return Path(os.environ.get("TMPDIR") or "/tmp")


def preflight(batch: Batch, workers: list[Worker], args: argparse.Namespace, todo: list[tuple[str, Path | None, int]]) -> None:
    """What would make every Starship fail is checked once, before the first one, while you are at the terminal. ``todo`` is what is left to run."""
    problems = []
    engine, how = interproscan_execution()
    batch.engine = engine if engine in DAEMON_ENGINES else None
    if batch.engine and shutil.which(batch.engine) is None:
        problems.append(f"the {batch.engine} command is not on PATH (InterProScan runs in {batch.engine}): install or start it")
    for worker in workers:
        if worker.health() is not None:
            problems.append(f"something already answers on port {worker.port}: stop it or choose another --port")
    free_gb = shutil.disk_usage(batch.dir).free / 1e9
    megabases = sum(length for _sample, _genome, length in todo) / 1e6
    needed_gb = results_space_gb(megabases)
    if free_gb < needed_gb:
        problems.append(f"only {free_gb:.0f} GB free on the results disk; the {len(todo)} Starship(s) still to run ({megabases:.1f} Mb) need {needed_gb} GB free: "
                        f"their results take about {megabases * RESULTS_GB_PER_MB:.0f} GB ({RESULTS_GB_PER_MB} GB per Mb), with a {round((RESULTS_MARGIN - 1) * 100)}% margin, "
                        f"and {MIN_BATCH_FREE_GB} GB is the least that is kept free; free some space or name a larger disk with --batch-dir")
    tmp = tmp_dir()
    try:
        tmp_free_gb = shutil.disk_usage(tmp).free / 1e9
    except OSError as error:
        problems.append(f"the temporary folder {tmp} cannot be read ({error.__class__.__name__}): set TMPDIR to a folder that exists")
    else:
        if tmp_free_gb < MIN_TMP_FREE_GB:
            problems.append(f"only {tmp_free_gb:.1f} GB free in {tmp} ({'TMPDIR' if os.environ.get('TMPDIR') else 'TMPDIR is unset, so /tmp'}), "
                            f"where the tools put their temporary files; set TMPDIR to a folder on a disk with at least {MIN_TMP_FREE_GB} GB free "
                            f"(on the EBC workstation, source {HOST_PROFILE} first, when your checkout has it)")
    if problems:
        sys.exit("Not started:\n  - " + "\n  - ".join(problems))
    raised = raise_open_files_limit()
    if raised:
        batch.log(raised)
    batch.log(f"InterProScan runs in {batch.engine}: it is waited for when it does not answer ({how})" if batch.engine
              else f"InterProScan needs no container engine here, none is checked ({how})")
    batch.ensure_engine()
    started = []
    for worker in workers:
        if not worker.start_server():
            for other in started:
                other.stop_server()
            sys.exit(f"Not started: the FunSuite server of {worker.name} (port {worker.port}) did not start; its log is in {batch.logs}")
        started.append(worker)
    health = workers[0].health() or {}
    if health.get("env_warning"):
        for worker in workers:
            worker.stop_server()
        sys.exit(f"Not started: the server's environment lacks stored variables:\n{health['env_warning']}")
    batch.cpus = min(args.cpus, int(health.get("cpus") or args.cpus))
    together = f"; {len(workers)} Starships at a time, {len(workers) * batch.cpus} threads in all" if len(workers) > 1 else ""
    batch.log(f"FunSuite {health.get('version')} (commit {health.get('commit')}); {batch.cpus} CPUs per Starship{together}; "
              f"DeepTMHMM2 {'kept' if args.keep_deeptmhmm2 else 'left out'}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--batch-dir", type=Path,
                        help=f"where results and logs go (default: {DEFAULT_BATCH_DIR}, or {DEFAULT_WHOLE_EXPORT_DIR} with --whole-export, so that the two never share a folder)")
    parser.add_argument("--export", type=Path, help=f"the Starbase GenBank export folder (holds {MANIFEST} and genomes/)")
    lists = parser.add_mutually_exclusive_group()
    lists.add_argument("--ids", type=Path, help="one accession a line (default: curated_ids.txt beside this script, the 368 curated Starships)")
    lists.add_argument("--whole-export", action="store_true", help=f"run every accession of the export's {MANIFEST} instead of a list (cannot be given with --ids)")
    parser.add_argument("--port", type=int, default=8710, help="the first server's port; worker N uses this port + N - 1")
    parser.add_argument("--workers", type=int, default=1, help="Starships run at the same time, each on a server of its own (default: 1, one at a time)")
    parser.add_argument("--longest-first", action="store_true",
                        help="run the longest Starships first (default: the shortest first); with several --workers the batch then ends sooner")
    parser.add_argument("--cpus", type=int, help="CPUs per Starship (default: every CPU, divided by --workers)")
    parser.add_argument("--max-hours", type=float, default=12.0, help="a Starship still running after this is cancelled and recorded as failed")
    parser.add_argument("--retry-failed", action="store_true", help="run the Starships recorded as failed again")
    parser.add_argument("--keep-deeptmhmm2", action="store_true", help="keep DeepTMHMM2 in BGC Annotate (the default leaves it out)")
    parser.add_argument("--only", nargs="+", metavar="ID", help="run these accessions only")
    parser.add_argument("--collect-only", action="store_true", help="write summary.tsv, failed.tsv and collected/ from what is there, run nothing")
    parser.add_argument("--environment", action="store_true", help="print the environment record (Markdown) and run nothing")
    args = parser.parse_args()
    if args.ids is None and not args.whole_export:
        args.ids = CURATED_IDS
    if args.batch_dir is None:
        args.batch_dir = DEFAULT_WHOLE_EXPORT_DIR if args.whole_export else DEFAULT_BATCH_DIR
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    if args.port < 1 or args.port + args.workers - 1 > 65535:
        parser.error(f"--port {args.port} with --workers {args.workers} needs ports up to {args.port + args.workers - 1}, which do not exist")
    if args.cpus is None:
        args.cpus = max(1, (os.cpu_count() or 1) // args.workers)
    elif args.cpus < 1:
        parser.error("--cpus must be at least 1")
    if args.environment:
        here = args.batch_dir.resolve()
        while not here.exists() and here != here.parent:  # the folder may not exist yet: its disk is the nearest folder that does
            here = here.parent
        print(environment_markdown(environment_record(args.export, here)), end="")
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

    todo, found = pending(batch, plan, args)
    batch.workers_n = max(1, min(args.workers, len(todo)))  # no server for a worker that would have nothing to run
    workers = [Worker(batch, index) for index in range(batch.workers_n)]
    pid_file = batch.dir / "batch.pid"

    def stop_now(signum, frame):
        raise KeyboardInterrupt

    if signal.getsignal(signal.SIGINT) is signal.default_int_handler:  # not deliberately ignored: put Python's own Ctrl-C handler back at the
        signal.signal(signal.SIGINT, signal.default_int_handler)       # C level, in case a library loaded in this process replaced it there
    signal.signal(signal.SIGTERM, stop_now)
    try:  # a servers' own session does not get the terminal's Ctrl-C: whatever ends the start-up, the servers that are up are stopped
        preflight(batch, workers, args, todo)
        listed = list_record(args, plan)
        record = environment_record(args.export, batch.dir, listed)
        env_stamp = stamp()
        (batch.logs / f"environment-{env_stamp}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        (batch.logs / f"environment-{env_stamp}.md").write_text(environment_markdown(record), encoding="utf-8")
        batch.log(f"environment recorded in {batch.logs / f'environment-{env_stamp}.md'}")
        if shutil.which("caffeinate"):
            subprocess.Popen(["caffeinate", "-dims", "-w", str(os.getpid())])  # the Mac does not sleep while the batch runs
        # Two ways to stop. `touch STOP` in the batch folder: every Starship that runs finishes, then the batch stops, nothing lost. Ctrl-C or
        # `kill $(cat batch.pid)`: at once; every Starship that runs is cancelled and runs again from the start on the next run.
        batch.stop_file.unlink(missing_ok=True)  # a STOP left from an earlier run stops nothing
        pid_file.write_text(f"{os.getpid()}\n")
        for sample in found:
            batch.record(sample, "completed", detail="found complete in results/ (no earlier record)")
        batch.plan, batch.todo = plan, todo
        total_bp = sum(length for _s, _g, length in todo)
        batch.log(f"{listed['records']:,} Starships listed from {listed['list']}; {len(todo)} to run now ({total_bp / 1e6:.1f} Mb), the {'longest' if args.longest_first else 'shortest'} first"
                  + (f", {batch.workers_n} at a time" if batch.workers_n > 1 else ""))
    except BaseException as error:
        for worker in workers:
            worker.stop_server()
        pid_file.unlink(missing_ok=True)
        if isinstance(error, KeyboardInterrupt):
            sys.exit("Not started: stopped (Ctrl-C or kill) while starting; the servers that were up are stopped and no Starship ran")
        raise
    threads = [threading.Thread(target=worker.loop, name=worker.name, daemon=True) for worker in workers]
    try:
        for thread in threads:
            thread.start()
        while any(thread.is_alive() for thread in threads):
            time.sleep(WAIT_SECONDS)  # the main thread is the one that takes Ctrl-C and SIGTERM
    except KeyboardInterrupt:
        signal.signal(signal.SIGINT, signal.SIG_IGN)  # a second Ctrl-C must not leave the servers running
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        batch.log("stopped at once (Ctrl-C or kill): cancelling the Starship" + ("s that run, they run" if batch.workers_n > 1 else " that runs, it runs")
                  + " again on the next start")
        batch.abort.set()  # each worker cancels its own job and records it interrupted
        deadline = time.time() + INTERRUPT_JOIN_SECONDS
        for thread in threads:
            thread.join(timeout=max(0.0, deadline - time.time()))
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        pid_file.unlink(missing_ok=True)
        for worker in workers:
            worker.stop_server()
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
