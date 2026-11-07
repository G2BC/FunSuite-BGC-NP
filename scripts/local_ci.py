#!/usr/bin/env python3
"""Run this repository's GitHub Actions workflow (`.github/workflows/ci.yml`) on this machine.

The project's GitHub Actions minutes ran out for November 2026 (the user, 2026-11-07: "no more CI test running in github.
everything must be done here"), so every pull request is checked here. The runner READS the workflow file, so it runs the
steps CI runs, in CI's order, and it refuses (exit 2) any construct it does not reproduce rather than skip it:

- every job runs in a fresh detached `git worktree` of one commit (GitHub checks out a commit per job), so uncommitted
  changes are never tested and one job's edits (the Python 3.10 job rewrites `environment.yml`) never reach another;
- `mamba-org/setup-micromamba` builds the job's environment from the job's own `environment.yml` with `conda env create`,
  into a prefix under the cache directory keyed by the sha256 of that file and the platform, and reuses it while the file
  is unchanged (CI's `cache-environment`); a reused environment's editable install is pointed at the job's worktree first;
- `actions/setup-node` checks that the node on PATH has the major version the workflow names;
- a `run` step runs with GitHub's shell options, in a clean environment (no `FUNSUITE_*`, `PYTHON*`, `CONDA_*`, no user
  profile; `CI=true`) with the job's environment activated by conda's own hook;
- a failed step ends its job (later steps are not run, as on GitHub); a `continue-on-error` step is reported as advisory;
- `timeout-minutes` bounds each job, multiplied by `--timeout-factor` (this host runs other work beside it).

What differs from GitHub, and is printed in the summary: the platform (CI runs `ubuntu-latest`; here it is this host's),
a login shell's profile is not read (`-l` is dropped: the user's profile would activate other environments), and the
environments are solved here, so a package missing from `environment.yml` but present on this host can still pass only
if it is in the solved environment (the long-lived root environment is never used).

Usage (with any Python that has PyYAML, e.g. the root environment's):
    python scripts/local_ci.py                     # every job, on HEAD of the checkout this script is in
    python scripts/local_ci.py --ref origin/main   # another commit
    python scripts/local_ci.py --jobs python,web   # some jobs
The logs and a `summary.md` are written under `<cache>/runs/<commit>-<time>/`; the exit code is 0 only when every
non-advisory step of every job run passed.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import fcntl
import hashlib
import os
import platform
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import yaml

WORKFLOW = Path(".github/workflows/ci.yml")
DEFAULT_CACHE = Path.home() / ".cache" / "funsuite-local-ci"
DEFAULT_TIMEOUT_FACTOR = 2.0
DEFAULT_JOB_TIMEOUT_MINUTES = 360.0  # GitHub's own default
KEPT_VARIABLES = ("HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TERM", "TMPDIR", "SHELL")
SYSTEM_PATH = ("/usr/bin", "/bin", "/usr/sbin", "/sbin")
COMPLETE_MARKER = ".local-ci-complete"
TAIL_LINES = 40

JOB_KEYS = {"name", "runs-on", "timeout-minutes", "defaults", "steps"}
DEFAULTS_RUN_KEYS = {"shell", "working-directory"}
STEP_KEYS = {"name", "uses", "with", "run", "shell", "working-directory", "continue-on-error"}
ACTION_INPUTS = {
    "actions/checkout": set(),
    "mamba-org/setup-micromamba": {"environment-file", "cache-environment"},
    "actions/setup-node": {"node-version", "cache", "cache-dependency-path"},
}


class UnsupportedWorkflow(Exception):
    """A construct of the workflow this runner does not reproduce: it fails loudly, never skips it."""


@dataclasses.dataclass(frozen=True)
class Step:
    index: int
    name: str
    kind: str  # "checkout" | "environment" | "node" | "run"
    script: str = ""
    shell: tuple[str, ...] = ()
    working_directory: str = "."
    advisory: bool = False
    environment_file: str = ""
    node_version: str = ""


@dataclasses.dataclass(frozen=True)
class Job:
    job_id: str
    name: str
    runs_on: str
    timeout_minutes: float
    steps: tuple[Step, ...]


@dataclasses.dataclass
class StepResult:
    step: Step
    status: str  # "passed" | "failed" | "advisory failure" | "timed out" | "not run"
    seconds: float = 0.0
    log: Path | None = None


def shell_argv(shell: str | None) -> tuple[str, ...]:
    """GitHub's `shell` keyword as a command, `{0}` standing for the script file.

    No keyword is GitHub's `bash -e {0}`; `bash` is `bash --noprofile --norc -eo pipefail {0}`; a custom `bash ...` command
    keeps its options but `-l` (a login shell reads the user's profile here, a clean image on GitHub) and never reads a
    profile. Any other shell is refused.
    """
    if shell is None:
        return ("bash", "--noprofile", "--norc", "-e", "{0}")
    if shell == "bash":
        return ("bash", "--noprofile", "--norc", "-eo", "pipefail", "{0}")
    words = shlex.split(shell)
    if not words or words[0] != "bash" or words.count("{0}") != 1:
        raise UnsupportedWorkflow(f"shell {shell!r} is not reproduced (only bash with a {{0}} script)")
    argv = ["bash", "--noprofile", "--norc"]
    for word in words[1:]:
        if word.startswith("-") and not word.startswith("--"):
            word = "-" + word[1:].replace("l", "")
            if word == "-":
                continue
        argv.append(word)
    return tuple(argv)


def _step_name(raw: dict, index: int) -> str:
    if raw.get("name"):
        return str(raw["name"])
    if raw.get("run"):
        return str(raw["run"]).strip().splitlines()[0]
    if raw.get("uses"):
        return f"uses {raw['uses']}"
    return f"step {index}"


def plan_job(job_id: str, spec: object) -> Job:
    """The job as steps this runner executes; anything it would not reproduce raises `UnsupportedWorkflow`."""
    if not isinstance(spec, dict):
        raise UnsupportedWorkflow(f"job {job_id}: not a mapping")
    unknown = set(spec) - JOB_KEYS
    if unknown:
        raise UnsupportedWorkflow(f"job {job_id}: keys not reproduced: {', '.join(sorted(unknown))}")
    defaults_run = ((spec.get("defaults") or {}).get("run")) or {}
    unknown = (set(spec.get("defaults") or {}) - {"run"}) | (set(defaults_run) - DEFAULTS_RUN_KEYS)
    if unknown:
        raise UnsupportedWorkflow(f"job {job_id}: defaults not reproduced: {', '.join(sorted(unknown))}")
    raw_steps = spec.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise UnsupportedWorkflow(f"job {job_id}: no steps")
    steps = []
    for index, raw in enumerate(raw_steps, start=1):
        if not isinstance(raw, dict):
            raise UnsupportedWorkflow(f"job {job_id}, step {index}: not a mapping")
        unknown = set(raw) - STEP_KEYS
        if unknown:
            raise UnsupportedWorkflow(f"job {job_id}, step {index}: keys not reproduced: {', '.join(sorted(unknown))}")
        if ("uses" in raw) == ("run" in raw):
            raise UnsupportedWorkflow(f"job {job_id}, step {index}: needs exactly one of uses and run")
        name = _step_name(raw, index)
        advisory = bool(raw.get("continue-on-error", False))
        if "run" in raw:
            if "with" in raw:
                raise UnsupportedWorkflow(f"job {job_id}, step {index}: a run step with inputs")
            steps.append(
                Step(
                    index=index,
                    name=name,
                    kind="run",
                    script=str(raw["run"]),
                    shell=shell_argv(raw.get("shell", defaults_run.get("shell"))),
                    working_directory=str(raw.get("working-directory", defaults_run.get("working-directory", "."))),
                    advisory=advisory,
                )
            )
            continue
        action = str(raw["uses"]).split("@", 1)[0]
        inputs = raw.get("with") or {}
        if action not in ACTION_INPUTS:
            raise UnsupportedWorkflow(f"job {job_id}, step {index}: action {raw['uses']} is not reproduced")
        unknown = set(inputs) - ACTION_INPUTS[action]
        if unknown:
            raise UnsupportedWorkflow(f"job {job_id}, step {index}: inputs of {action} not reproduced: {', '.join(sorted(unknown))}")
        if action == "actions/checkout":
            steps.append(Step(index=index, name=name, kind="checkout", advisory=advisory))
        elif action == "mamba-org/setup-micromamba":
            if "environment-file" not in inputs:
                raise UnsupportedWorkflow(f"job {job_id}, step {index}: setup-micromamba without an environment-file")
            steps.append(
                Step(index=index, name=name, kind="environment", environment_file=str(inputs["environment-file"]), advisory=advisory)
            )
        else:
            if "node-version" not in inputs:
                raise UnsupportedWorkflow(f"job {job_id}, step {index}: setup-node without a node-version")
            steps.append(Step(index=index, name=name, kind="node", node_version=str(inputs["node-version"]), advisory=advisory))
    if sum(step.kind == "environment" for step in steps) > 1:
        raise UnsupportedWorkflow(f"job {job_id}: more than one environment step")
    return Job(
        job_id=job_id,
        name=str(spec.get("name", job_id)),
        runs_on=str(spec.get("runs-on", "")),
        timeout_minutes=float(spec.get("timeout-minutes", DEFAULT_JOB_TIMEOUT_MINUTES)),
        steps=tuple(steps),
    )


def plan_workflow(document: object) -> list[Job]:
    if not isinstance(document, dict) or not isinstance(document.get("jobs"), dict) or not document["jobs"]:
        raise UnsupportedWorkflow("the workflow has no jobs")
    return [plan_job(str(job_id), spec) for job_id, spec in document["jobs"].items()]


def clean_environment(environ: dict[str, str], extra_path: tuple[str, ...] = ()) -> dict[str, str]:
    """The variables a step sees: a few of the user's, a system PATH, `CI=true`; nothing of FunSuite, Python or conda."""
    env = {name: environ[name] for name in KEPT_VARIABLES if name in environ}
    env["PATH"] = os.pathsep.join([*extra_path, *SYSTEM_PATH])
    env["CI"] = "true"
    return env


def environment_key(text: str, platform_tag: str) -> str:
    return hashlib.sha256(f"{platform_tag}\n{text}".encode("utf-8")).hexdigest()[:16]


def platform_tag() -> str:
    return f"{sys.platform}-{platform.machine()}"


def node_major(version_text: str) -> str:
    return version_text.strip().lstrip("v").split(".", 1)[0]


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def _find_conda() -> str:
    for candidate in (os.environ.get("CONDA_EXE"), str(Path.home() / "miniforge3" / "bin" / "conda"), shutil.which("conda")):
        if candidate and Path(candidate).is_file():
            return candidate
    raise SystemExit("local_ci: no conda found (CONDA_EXE, ~/miniforge3/bin/conda or PATH); the environments cannot be built")


def _tail(path: Path, lines: int = TAIL_LINES) -> str:
    try:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    except OSError:
        return ""


def _note(log: Path, text: str) -> None:
    with log.open("a", encoding="utf-8") as handle:
        handle.write(text)


def _run(argv: list[str], *, cwd: Path, env: dict[str, str], log: Path, deadline: float) -> str:
    """One process in its own session, output to `log`; returns "passed", "failed" or "timed out"."""
    with log.open("a", encoding="utf-8") as handle:
        handle.write(f"$ {shlex.join(argv)}\n")
        handle.flush()
        process = subprocess.Popen(argv, cwd=cwd, env=env, stdout=handle, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            code = process.wait(timeout=max(deadline - time.monotonic(), 1.0))
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            return "timed out"
        except BaseException:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            raise
    return "passed" if code == 0 else "failed"


class JobRunner:
    def __init__(self, *, repo: Path, commit: str, job: Job, cache: Path, run_dir: Path, conda: str, timeout_factor: float, keep: bool):
        self.repo, self.commit, self.job, self.cache, self.conda, self.keep = repo, commit, job, cache, conda, keep
        self.log_dir = run_dir / job.job_id
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.worktree = cache / "worktrees" / f"{commit[:12]}-{job.job_id}-{os.getpid()}"
        self.deadline = time.monotonic() + job.timeout_minutes * 60 * timeout_factor
        self.extra_path: tuple[str, ...] = ()
        self.prefix: Path | None = None
        self.lock = None

    def run(self) -> list[StepResult]:
        results: list[StepResult] = []
        self.worktree.parent.mkdir(parents=True, exist_ok=True)
        _git(self.repo, "worktree", "add", "--detach", str(self.worktree), self.commit)
        try:
            failed = False
            for step in self.job.steps:
                if failed:
                    results.append(StepResult(step, "not run"))
                    continue
                result = self._step(step)
                results.append(result)
                print(f"  [{result.status:>16}] {step.name} ({result.seconds:.0f} s)", flush=True)
                if result.status in ("failed", "timed out"):
                    if result.log:
                        print(_tail(result.log), flush=True)
                    failed = True
            return results
        finally:
            if self.lock is not None:
                self.lock.close()
            if not self.keep:
                subprocess.run(["git", "-C", str(self.repo), "worktree", "remove", "--force", str(self.worktree)], check=False)

    def _log(self, step: Step) -> Path:
        slug = "".join(c if c.isalnum() else "-" for c in step.name.lower())[:48].strip("-")
        return self.log_dir / f"{step.index:02d}-{slug}.log"

    def _step(self, step: Step) -> StepResult:
        started = time.monotonic()
        log = self._log(step)
        log.write_text(f"# {self.job.job_id} / {step.name}\n", encoding="utf-8")
        if step.kind == "checkout":
            _note(log, f"worktree {self.worktree} at {self.commit}\n")
            status = "passed"
        elif step.kind == "node":
            status = self._node(step, log)
        elif step.kind == "environment":
            status = self._environment(step, log)
        else:
            status = self._script(step, log)
        if status == "failed" and step.advisory:
            status = "advisory failure"
        return StepResult(step, status, time.monotonic() - started, log)

    def _node(self, step: Step, log: Path) -> str:
        node = shutil.which("node")
        if node is None:
            _note(log, "no node on PATH\n")
            return "failed"
        version = subprocess.run([node, "--version"], capture_output=True, text=True, check=False).stdout
        with log.open("a", encoding="utf-8") as handle:
            handle.write(f"{node} {version}")
            if node_major(version) != node_major(step.node_version):
                handle.write(f"the workflow asks for node {step.node_version}\n")
                return "failed"
        self.extra_path = (str(Path(node).parent), *self.extra_path)
        return "passed"

    def _environment(self, step: Step, log: Path) -> str:
        text = (self.worktree / step.environment_file).read_text(encoding="utf-8")
        key = environment_key(text, platform_tag())
        prefix = self.cache / "envs" / f"{self.job.job_id}-{key}"
        prefix.parent.mkdir(parents=True, exist_ok=True)
        self.lock = open(f"{prefix}.lock", "w")  # held until the job ends, so two runs never share a prefix at once
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        env = clean_environment(os.environ, self.extra_path)
        if (prefix / COMPLETE_MARKER).is_file():
            # CI's cache: the same file gives the same environment. Point its editable install at this worktree.
            status = _run(
                [str(prefix / "bin" / "python"), "-m", "pip", "install", "--no-deps", "--quiet", "-e", "."],
                cwd=self.worktree, env=env, log=log, deadline=self.deadline,
            )
        else:
            if prefix.exists():
                shutil.rmtree(prefix)  # an environment whose creation did not finish
            status = _run(
                [self.conda, "env", "create", "--quiet", "-p", str(prefix), "-f", str(self.worktree / step.environment_file)],
                cwd=self.worktree, env=env, log=log, deadline=self.deadline,
            )
            if status == "passed":
                (prefix / COMPLETE_MARKER).write_text(f"{datetime.datetime.now().isoformat()}\n{key}\n", encoding="utf-8")
        if status == "passed":
            self.prefix = prefix
        return status

    def _script(self, step: Step, log: Path) -> str:
        script = self.log_dir / f"{step.index:02d}.sh"
        lines = []
        if self.prefix is not None:
            lines.append(f'eval "$({shlex.quote(self.conda)} shell.bash hook)"')
            lines.append(f"conda activate {shlex.quote(str(self.prefix))}")
        lines.append(step.script)
        script.write_text("\n".join(lines) + "\n", encoding="utf-8")
        argv = [str(script) if word == "{0}" else word for word in step.shell]
        return _run(argv, cwd=self.worktree / step.working_directory, env=clean_environment(os.environ, self.extra_path), log=log, deadline=self.deadline)


def write_summary(path: Path, *, commit: str, ref: str, jobs: list[tuple[Job, list[StepResult]]]) -> str:
    lines = [
        f"# Local CI: {commit[:12]} ({ref})",
        "",
        f"Run {datetime.datetime.now().isoformat(timespec='seconds')} on {platform_tag()} with `scripts/local_ci.py`, from `.github/workflows/ci.yml`"
        " of that commit (GitHub runs `ubuntu-latest`; this is the host's platform).",
        "",
        "| Job | Step | Result | Seconds |",
        "| --- | --- | --- | ---: |",
    ]
    for job, results in jobs:
        for result in results:
            lines.append(f"| {job.job_id} | {result.step.name} | {result.status} | {result.seconds:.0f} |")
    text = "\n".join(lines) + "\n"
    path.write_text(text, encoding="utf-8")
    return text


def main(argv: list[str] | None = None) -> int:
    here = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--ref", default="HEAD", help="the commit to check (default: HEAD of the checkout this script is in)")
    parser.add_argument("--jobs", help="comma-separated job ids of the workflow (default: every job)")
    parser.add_argument("--cache-dir", type=Path, default=Path(os.environ.get("FUNSUITE_LOCAL_CI_DIR", DEFAULT_CACHE)))
    parser.add_argument("--timeout-factor", type=float, default=DEFAULT_TIMEOUT_FACTOR)
    parser.add_argument("--keep-worktrees", action="store_true", help="leave each job's worktree for inspection")
    args = parser.parse_args(argv)

    repo = Path(_git(here, "rev-parse", "--show-toplevel"))
    commit = _git(repo, "rev-parse", "--verify", f"{args.ref}^{{commit}}")
    if _git(repo, "status", "--porcelain", "--untracked-files=no"):
        print("local_ci: the checkout has uncommitted changes; they are NOT tested (each job checks out the commit)", flush=True)
    workflow_text = _git(repo, "show", f"{commit}:{WORKFLOW.as_posix()}")
    try:
        jobs = plan_workflow(yaml.safe_load(workflow_text))
    except UnsupportedWorkflow as exc:
        print(f"local_ci: {exc}", file=sys.stderr)
        return 2
    if args.jobs:
        wanted = [name.strip() for name in args.jobs.split(",") if name.strip()]
        missing = sorted(set(wanted) - {job.job_id for job in jobs})
        if missing:
            print(f"local_ci: no such job: {', '.join(missing)} (the workflow has {', '.join(job.job_id for job in jobs)})", file=sys.stderr)
            return 2
        jobs = [job for job in jobs if job.job_id in wanted]

    cache = args.cache_dir.expanduser().resolve()
    run_dir = cache / "runs" / f"{commit[:12]}-{datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}"
    run_dir.mkdir(parents=True, exist_ok=True)
    conda = _find_conda()
    done: list[tuple[Job, list[StepResult]]] = []
    for job in jobs:
        print(f"{job.job_id}: {job.name}", flush=True)
        runner = JobRunner(repo=repo, commit=commit, job=job, cache=cache, run_dir=run_dir, conda=conda,
                           timeout_factor=args.timeout_factor, keep=args.keep_worktrees)
        done.append((job, runner.run()))
    print(write_summary(run_dir / "summary.md", commit=commit, ref=args.ref, jobs=done))
    print(f"logs: {run_dir}")
    blocking = [r for _, results in done for r in results if r.status in ("failed", "timed out")]
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
