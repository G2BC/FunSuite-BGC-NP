"""Clean terminal progress, structured per-run command logging and bounded tool commands.

Every external command a FunSuite step runs goes through :func:`run_process` or
:meth:`PipelineReporter.run_command` with a :class:`TimeLimit` (T88): the command runs in its
own process group, and when the limit expires the whole group is terminated and
:class:`ToolTimeoutError` names the tool, the limit and how to raise it.

A command runs in a session of its own, which makes it the leader of its process group; a
command started with ``new_session=False`` (antiSMASH, T258) is the leader of its own process
group inside this session instead (:func:`process_group_options`), because it calls
``os.setpgid(0, 0)`` itself, which a session leader may not do. Either way the group it leads is
what a time limit or a stop terminates.

A ``funsuite`` command stops the tools it runs when it is itself stopped (T305): :func:`stop_commands_on_sigterm`, which
``cli.main`` holds for the whole command, turns a SIGTERM into the termination of the process group of every command
still running, whatever thread started it, and of any started after it, then ``SystemExit(143)``. A web job's BGC
Annotate runs its annotators' tools in a thread pool, so a group killed from outside (a time limit, the job's
:class:`ProcessStop`) would otherwise leave them running in sessions of their own. Whoever stops a ``funsuite`` command
gives it :data:`FUNSUITE_COMMAND_GRACE_S`, longer than the :data:`TERMINATE_GRACE_S` it gives its own tools.

Both start the command with a closed standard input (``stdin=subprocess.DEVNULL``, T117): no
wrapped tool is meant to read the terminal, and one that asks a question there (FunBGCeX's "Do
you want to check the available protein family names? y/n") would otherwise wait for an answer
its captured output never shows. A reader gets end-of-file at once. ``stdin=None`` hands the
caller's own standard input to the command; no tool FunSuite runs needs it.
"""

from __future__ import annotations

import atexit
import logging
import os
import platform
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any

from .defaults import INSTALL_TIMEOUT_S, PROBE_TIMEOUT_S, TOOL_TIMEOUTS_MIN
from .pipeline_steps import (
    pipeline_step,
    step_heading,
    step_position,
)

if TYPE_CHECKING:
    from .consolidation.models import StepStatus

#: The file a step's level line is appended to, in the step's folder of the run directory (T452).
STEP_STATUS_LOG = "step_status.log"

# Seconds a terminated process group gets to exit before it is killed.
TERMINATE_GRACE_S = 10.0
# Seconds a `funsuite` command started as a subprocess (a web job's BGC Annotate and Chemical Structure) gets once it is
# terminated (T305): longer than TERMINATE_GRACE_S, which that command gives the tools it runs in process groups of their
# own (stop_commands_on_sigterm), so they are gone before it is killed. The Snakemake adapters give it the same 30 s
# (TERMINATE_GRACE_S of workflow/scripts/adapters/base.py).
FUNSUITE_COMMAND_GRACE_S = 30.0


@dataclass(frozen=True)
class TimeLimit:
    """Wall-clock budget of one tool run (T88): every command of the run shares its deadline.

    ``tool`` names what is limited in the error, ``setting`` says how to raise the limit.
    """

    tool: str
    minutes: float
    setting: str
    deadline: float

    @classmethod
    def start(cls, key: str, minutes: float | None = None, *, tool: str | None = None) -> TimeLimit:
        """Start the budget of ``key`` (a :data:`~funsuite_bgc_np.defaults.TOOL_TIMEOUTS_MIN`
        key): ``minutes`` when given (the command's ``--timeout-min``), else the table value."""
        value = float(TOOL_TIMEOUTS_MIN[key] if minutes is None else minutes)
        if not value > 0:
            raise ValueError(
                f"the time limit of {tool or key} must be a positive number of minutes, got {minutes!r} "
                f"(--timeout-min / timeouts.{key})"
            )
        return cls(
            tool=tool or key,
            minutes=value,
            setting=f"--timeout-min, or timeouts.{key} in config/config.yaml",
            deadline=time.monotonic() + value * 60,
        )

    @classmethod
    def fixed(cls, tool: str, seconds: float, setting: str) -> TimeLimit:
        """A fixed limit that no option changes (installation commands, probes)."""
        return cls(tool=tool, minutes=seconds / 60, setting=setting, deadline=time.monotonic() + seconds)

    @classmethod
    def probe(cls, what: str, seconds: float = PROBE_TIMEOUT_S) -> TimeLimit:
        """The limit of one short probe (a version, a module lookup in another interpreter, a
        health check), fixed at ``seconds`` (``PROBE_TIMEOUT_S``; a health check passes
        ``HEALTH_CHECK_TIMEOUT_S``): the probe runs in its own process group, so what it started
        dies with it, and nothing raises the limit."""
        return cls.fixed(
            what,
            seconds,
            "nothing: probes have a fixed limit (PROBE_TIMEOUT_S and HEALTH_CHECK_TIMEOUT_S in "
            "funsuite_bgc_np/defaults.py)",
        )

    @classmethod
    def installation(cls, tool: str) -> TimeLimit:
        """The limit of one installation command (a clone, a download, an environment build)."""
        return cls.fixed(
            tool,
            INSTALL_TIMEOUT_S,
            "nothing: installation commands have a fixed limit (INSTALL_TIMEOUT_S in "
            "funsuite_bgc_np/defaults.py); check the network and rerun 'funsuite setup'",
        )

    def remaining_s(self) -> float:
        return max(0.0, self.deadline - time.monotonic())


def format_limit(minutes: float) -> str:
    """``1440 min`` / ``30 s``: a time limit as the errors state it."""
    return f"{minutes:g} min" if minutes >= 1 else f"{minutes * 60:g} s"


class ToolTimeoutError(RuntimeError):
    """A command ran past its :class:`TimeLimit`; its whole process group was killed."""

    def __init__(self, limit: TimeLimit, command: Sequence[str]) -> None:
        self.limit = limit
        self.command = [str(part) for part in command]
        super().__init__(
            f"{limit.tool} did not finish within its time limit of {format_limit(limit.minutes)} and was "
            f"stopped; its process group was killed and its output is incomplete. "
            f"Command: {' '.join(self.command)}. To allow more time, raise {limit.setting}."
        )


# Commands running under guard_process, with the grace each gets once terminated: stopped by a SIGTERM to this
# process (stop_commands_on_sigterm) and at interpreter exit (a web job's daemon thread).
_LIVE_PROCESSES: dict[subprocess.Popen[Any], float] = {}
# Set by the first SIGTERM stop_commands_on_sigterm receives: a command started after it is terminated at once.
_TERMINATING = threading.Event()


def process_group_options(new_session: bool = True) -> dict[str, Any]:
    """The ``subprocess.Popen`` keywords that make a command the leader of a process group of its own.

    ``new_session`` (the default): a session of its own (``start_new_session=True``), as every
    command has run since T88. ``False`` (T258): a process group of its own inside this session
    (``process_group=0``; ``preexec_fn=os.setpgrp`` before Python 3.11). antiSMASH 8.0.4 needs it:
    its CASSIS starts MEME and FIMO through ``parallel_execute``
    (``antismash/common/subprocessing/base.py``), which first calls ``os.setpgid(0, 0)``, and
    ``setpgid`` refuses a session leader (``PermissionError: [Errno 1] Operation not permitted``,
    seen on the first ``--cassis`` run). A group leader that is not a session leader may make that
    call (it already leads its group), and :func:`terminate_process_group` kills the group the same way.
    """
    if new_session:
        return {"start_new_session": True}
    if sys.version_info >= (3, 11):
        return {"process_group": 0}
    return {"preexec_fn": os.setpgrp}  # Python 3.10 has no process_group; FunSuite's envs run 3.11 or later


def _signal_group(proc: subprocess.Popen[Any], sig: int) -> bool:
    """Send ``sig`` to the process group led by ``proc``; ``False`` when the group is gone."""
    try:
        os.killpg(proc.pid, sig)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def terminate_process_groups(procs: Sequence[subprocess.Popen[Any]], grace_s: float = TERMINATE_GRACE_S) -> None:
    """SIGTERM the process group led by each of ``procs``, all at once; SIGKILL what is left of them after ``grace_s``."""
    left = [proc for proc in procs if _signal_group(proc, signal.SIGTERM)]
    deadline = time.monotonic() + grace_s
    while left and time.monotonic() < deadline:
        for proc in left:
            proc.poll()  # reaps the leader when this thread may; never blocks
        left = [proc for proc in left if _signal_group(proc, 0)]
        if left:
            time.sleep(0.1)
    for proc in left:
        _signal_group(proc, signal.SIGKILL)


def terminate_process_group(proc: subprocess.Popen[Any], grace_s: float = TERMINATE_GRACE_S) -> None:
    """SIGTERM the process group led by ``proc``; SIGKILL what is left after ``grace_s``."""
    terminate_process_groups([proc], grace_s)


@atexit.register
def _stop_live_processes() -> None:
    terminate_process_groups(list(_LIVE_PROCESSES), grace_s=2.0)


def _stop_commands_and_exit(signum: int, _frame: object) -> None:
    """The SIGTERM handler of :func:`stop_commands_on_sigterm`: terminate every command still running, then exit."""
    if _TERMINATING.is_set():
        return  # a second SIGTERM while the first one stops the commands
    _TERMINATING.set()
    live = dict(_LIVE_PROCESSES)
    if live:
        terminate_process_groups(list(live), grace_s=max(live.values()))
    raise SystemExit(128 + signum)


@contextmanager
def stop_commands_on_sigterm() -> Iterator[None]:
    """While the block runs, a SIGTERM to this process stops the commands it runs before it ends (T88, T305).

    The process group of every command still running under :func:`guard_process`, whatever thread started it, is
    terminated (SIGTERM at once, SIGKILL after its grace), a command started after the signal is terminated as soon as it
    starts, and ``SystemExit(143)`` is raised in the main thread. Without it a SIGTERM kills this process at once and the
    commands, each the leader of a session of its own, run on: a web job's ``funsuite bgc-annotate`` runs its annotators'
    tools in a thread pool. ``cli.main`` holds it for the whole command; :func:`guard_process` holds it while a command
    runs in the main thread. Only the main thread may install a signal handler, and a handler already in place (another
    block, the caller's own) is kept: elsewhere the block does nothing.
    """
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    try:
        previous = signal.getsignal(signal.SIGTERM)
    except ValueError:
        previous = None
    if previous is not signal.SIG_DFL:
        yield
        return
    signal.signal(signal.SIGTERM, _stop_commands_and_exit)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        _TERMINATING.clear()


class CommandStopped(RuntimeError):
    """A command that a :class:`ProcessStop` stopped before it ended: its process group was terminated, and
    ``reason`` says why (another part of the same run failed)."""

    def __init__(self, reason: str, command: Sequence[str]) -> None:
        self.reason = reason
        self.command = [str(part) for part in command]
        super().__init__(f"stopped because {reason}; its process group was terminated. Command: {' '.join(self.command)}")


class ProcessStop:
    """One switch for the commands of a run whose parts end together (T266).

    A web job runs BGC Annotate and Chemical Structure at the same time after BGC Mining (decision 30); a failure in
    either stops the other's processes, and so does a cancel of the job (T305, decision 42; ``docs/pipeline_five_steps.md``
    §5). Each command started by :meth:`PipelineReporter.run_command` with ``stop=`` runs under :meth:`guard`;
    :meth:`stop` terminates the process group of every one still running (:func:`terminate_process_groups`, all at once,
    each given ``grace_s``) and of any started after it, and the command then raises :class:`CommandStopped`. Only the
    first call stops: it records the reason and returns ``True``.
    """

    def __init__(self, grace_s: float = TERMINATE_GRACE_S) -> None:
        self._lock = threading.Lock()
        self._live: set[subprocess.Popen[Any]] = set()
        self._reason: str | None = None
        self.grace_s = grace_s

    @property
    def reason(self) -> str | None:
        """Why the run was stopped, or ``None`` while it was not."""
        with self._lock:
            return self._reason

    @property
    def running(self) -> int:
        """How many commands run under this switch now."""
        with self._lock:
            return len(self._live)

    def stop(self, reason: str, *, wait: bool = True) -> bool:
        """Stop every command running under this switch, and every one started later, because ``reason``.

        The reason is recorded before this returns, so every command it ends raises :class:`CommandStopped`; with
        ``wait=False`` the process groups are terminated in a thread of their own and this returns at once (a web job's
        cancel, answered while the processes end)."""
        with self._lock:
            if self._reason is not None:
                return False
            self._reason = reason
            live = list(self._live)
        if live and wait:
            terminate_process_groups(live, self.grace_s)
        elif live:
            threading.Thread(
                target=terminate_process_groups, args=(live, self.grace_s), name="funsuite-process-stop", daemon=True
            ).start()
        return True

    @contextmanager
    def guard(self, proc: subprocess.Popen[Any]) -> Iterator[None]:
        """Keep ``proc`` (the leader of its own process group) under this switch while the block runs; a switch that
        was already thrown terminates it at once."""
        with self._lock:
            self._live.add(proc)
            stopped = self._reason is not None
        if stopped:
            terminate_process_group(proc, self.grace_s)
        try:
            yield
        finally:
            with self._lock:
                self._live.discard(proc)


@contextmanager
def guard_process(
    proc: subprocess.Popen[Any], limit: TimeLimit, command: Sequence[str], grace_s: float = TERMINATE_GRACE_S
) -> Iterator[None]:
    """Bound the wait for ``proc`` (the leader of its own process group) by ``limit``.

    When the limit expires the process group is terminated (SIGKILL after ``grace_s``), the wait inside the block
    returns, and ``ToolTimeoutError`` is raised on leaving the block. An exception inside the block (Ctrl-C, SIGTERM, an
    error while reading the output) terminates the group too, and so does a SIGTERM to this process under
    :func:`stop_commands_on_sigterm` from any thread; a command started after that SIGTERM is terminated at once.
    """
    expired = threading.Event()

    def expire() -> None:
        expired.set()
        terminate_process_group(proc, grace_s)

    timer = threading.Timer(limit.remaining_s(), expire)
    timer.daemon = True
    _LIVE_PROCESSES[proc] = grace_s
    if _TERMINATING.is_set():  # this process is being stopped: a command it starts now does not run
        terminate_process_group(proc, grace_s)
    timer.start()
    try:
        with stop_commands_on_sigterm():
            yield
    except BaseException as exc:
        timer.cancel()
        terminate_process_group(proc, grace_s)
        if expired.is_set() and isinstance(exc, Exception):
            timer.join()
            raise ToolTimeoutError(limit, command) from exc  # the stop caused the error
        raise
    finally:
        timer.cancel()
        _LIVE_PROCESSES.pop(proc, None)
    if expired.is_set():
        timer.join()  # the group is gone before the error is raised
        raise ToolTimeoutError(limit, command)


def run_process(
    command: Sequence[str],
    *,
    limit: TimeLimit,
    check: bool = False,
    capture_output: bool = False,
    stdin: int | IO[Any] | None = subprocess.DEVNULL,
    new_session: bool = True,
    **popen_kwargs: Any,
) -> subprocess.CompletedProcess[Any]:
    """``subprocess.run`` bounded by ``limit`` (T88), with a closed standard input (T117).

    The command runs in its own process group; past the limit the whole group (the tool and
    every worker it started) is terminated and :class:`ToolTimeoutError` is raised. ``stdin``
    is ``/dev/null`` unless the caller passes another value (``None`` inherits this process's
    input): a program that reads it gets end-of-file instead of waiting for a terminal. ``check``,
    ``capture_output`` and the other keyword arguments (``cwd``, ``env``, ``stdout``,
    ``stderr``, ``text``) behave as for ``subprocess.run``. ``new_session=False`` starts the
    command in a process group of its own instead of a session of its own
    (:func:`process_group_options`, T258).
    """
    args = [str(part) for part in command]
    if capture_output:
        popen_kwargs["stdout"] = popen_kwargs["stderr"] = subprocess.PIPE
    with subprocess.Popen(args, stdin=stdin, **process_group_options(new_session), **popen_kwargs) as proc:
        with guard_process(proc, limit, args):
            stdout, stderr = proc.communicate()
    result = subprocess.CompletedProcess(args, proc.returncode, stdout, stderr)
    if check:
        result.check_returncode()
    return result


def run_installation(command: Sequence[str], *, what: str, **kwargs: Any) -> subprocess.CompletedProcess[Any]:
    """``subprocess.run`` of one installation command (a clone, a download, an archive
    extraction, an image pull, a conda environment build) under the fixed
    :data:`~funsuite_bgc_np.defaults.INSTALL_TIMEOUT_S` limit (T88).

    Past it the command is killed and ``RuntimeError`` names ``what``, the limit and the next
    step. The other keyword arguments are those of ``subprocess.run``.
    """
    try:
        return subprocess.run(list(command), timeout=INSTALL_TIMEOUT_S, **kwargs)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"{what} did not finish within its time limit of {format_limit(INSTALL_TIMEOUT_S / 60)} "
            f"and was stopped: {' '.join(str(part) for part in command)}. Installation commands "
            "have a fixed limit (INSTALL_TIMEOUT_S in funsuite_bgc_np/defaults.py); check the "
            "network or the disk and rerun 'funsuite setup'."
        ) from exc


def configure_step_logger(name: str, label: str, log_file: str | Path | None = None) -> logging.Logger:
    """The logger of a pipeline step (``funsuite.chemical_structure`` ...): stderr and ``log_file``, each record once (T119).

    The handlers of this logger write a record and nothing else does: ``propagate`` is off. PIKAChU
    calls the module-level ``logging.info()`` / ``logging.error()`` (``pikachu/chem/kekulisation.py``),
    which run ``logging.basicConfig()`` the first time the root logger has no handler; a propagating
    step logger would then print every later record a second time, in the root handler's own format
    (``INFO:funsuite.chemical_structure:...``), which is what ``funsuite chemical-structure`` used to do from its first
    RAIChU structure on.

    The logger keeps one handler on stderr and at most one on a file: the one of ``log_file``. A
    second call with the same path adds nothing, and a call with another path (or none) closes and
    removes the previous file handler, so a second run in the same process (the web runner, a test
    session) neither writes to the first run's file nor writes a record twice into its own.
    """
    log = logging.getLogger(name)
    log.setLevel(logging.INFO)
    log.propagate = False
    formatter = logging.Formatter(f"[%(asctime)s] [%(levelname)s] [{label}] %(message)s")
    # The handlers this function owns are of the exact types StreamHandler and FileHandler: a
    # subclass is somebody else's (pytest attaches its capture and file handlers to a logger that
    # does not propagate, and closing those would silence the test report).
    if not any(type(handler) is logging.StreamHandler for handler in log.handlers):
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        log.addHandler(stream_handler)
    wanted = Path(log_file).expanduser().resolve() if log_file else None
    kept = False
    for handler in list(log.handlers):
        if type(handler) is not logging.FileHandler:
            continue
        if wanted is not None and not kept and Path(handler.baseFilename).resolve() == wanted:
            kept = True
            continue
        log.removeHandler(handler)
        handler.close()
    if wanted is not None and not kept:
        wanted.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(wanted, encoding="utf-8")
        file_handler.setFormatter(formatter)
        log.addHandler(file_handler)
    return log


#: Environment variable that sets the directory of the run logs of every ``funsuite`` command that
#: is not given ``--log-dir`` (T129). Read only through :func:`resolve_log_root`.
LOG_DIR_VARIABLE = "FUNSUITE_LOG_DIR"


def resolve_log_root(
    explicit: str | Path | None = None, *, beside: str | Path | None = None
) -> Path:
    """The directory a run's ``run-<timestamp>-<pid>/`` log directory is made in (T129).

    One order, for the CLI, the web runner and the Snakemake adapters alike:

    1. ``explicit``, the command's ``--log-dir``;
    2. the ``FUNSUITE_LOG_DIR`` environment variable (:data:`LOG_DIR_VARIABLE`; empty is unset);
    3. ``<beside>/logs``, where ``beside`` is the sample's results directory (or the output
       directory) the command works on, so a run's logs sit next to its results wherever the
       command is started from;
    4. ``logs/`` in the current directory, which only a command with nothing to be beside
       (``setup``, ``bootstrap-*``, a result printed to the terminal) reaches.

    The path is returned as given (``~`` expanded); :class:`PipelineReporter` makes it absolute.
    """
    if explicit is not None and str(explicit) != "":
        return Path(explicit).expanduser()
    from_environment = os.environ.get(LOG_DIR_VARIABLE, "").strip()
    if from_environment:
        return Path(from_environment).expanduser()
    if beside is not None:
        from .results_layout import write_path  # the tree's own layout: `i_logs/` in layout 2 (T623)

        return write_path(Path(beside).expanduser(), "logs")
    return Path("logs")


#: The longest tool name a log file carries (``tool_NN_<name>.log``); 255 bytes is the file-system limit, and the run directory's own path is not counted in it.
LOG_NAME_MAX_CHARS = 120


class PipelineReporter:
    """Report pipeline status without flooding the terminal with tool output."""

    def __init__(self, log_root: str | Path | None = None, stage: str = "Initialization") -> None:
        """``log_root`` is the directory the run's own ``run-<timestamp>-<pid>/`` is made in;
        ``None`` resolves it as :func:`resolve_log_root` does without a directory to be beside
        (``FUNSUITE_LOG_DIR``, else ``logs/`` in the current directory).

        ``stage`` names what the setup messages belong to: ``Initialization`` (the pre-flight
        of a run) or ``Installation`` (``funsuite setup`` and the ``bootstrap-*`` commands)."""
        self.stage = stage
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.run_dir = resolve_log_root(log_root).resolve() / f"run-{timestamp}-{os.getpid()}"
        try:
            self.run_dir.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            raise
        except OSError as exc:
            raise OSError(
                exc.errno,
                f"cannot make the run-log directory {self.run_dir}: {exc.strerror or exc}. Name a "
                f"directory you can write with --log-dir or {LOG_DIR_VARIABLE}.",
            ) from exc
        self.initialization_log = self.run_dir / "initialization.log"
        self.current_step: str | None = None
        #: The level a step recorded before it ended (:meth:`note_status`), by step id: the one :meth:`complete_step` prints.
        self._noted_statuses: dict[str, StepStatus] = {}
        # T645: the code of every run is its commit, and a tree with uncommitted changes says so (imported here: provenance runs git through run_process of this module)
        from . import provenance

        code = provenance.current_provenance()
        self._write(
            self.initialization_log,
            f"FunSuite run started: {datetime.now(timezone.utc).isoformat()}\n{code.log_line()}\n",
        )
        self._write(
            self.initialization_log,
            f"Python: {sys.version}\nPlatform: {platform.platform()}\n",
        )
        print(f"FunSuite-BGC-NP  •  logs: {self.run_dir}")
        if code.dirty:
            print(f"  ⚠ {code.log_line()}")
        print(f"  ○ {stage}")

    @staticmethod
    def _write(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(text)

    def initialization(self, message: str, complete: bool = False) -> None:
        status = "✓" if complete else "→"
        print(f"  {status} {self.stage}: {message}")
        self._write(
            self.initialization_log, f"[{datetime.now(timezone.utc).isoformat()}] {message}\n"
        )

    def complete_initialization(
        self, message: str = "All pre-flight checks passed; tools and assets ready"
    ) -> None:
        self.initialization(message, complete=True)

    def version(self, label: str, command: Sequence[str]) -> None:
        """Record a tool version without displaying its raw output (a probe: fixed limit)."""
        # A plain subprocess.run is enough here (T117): the commands are one program's
        # `--version` (antiSMASH's, CoreFinder's), which starts no worker that could outlive
        # the timeout, so there is no process group to kill; stdin is closed as for every tool.
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=False,
                stdin=subprocess.DEVNULL,
                timeout=PROBE_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired:
            self.initialization(f"{label} version: unavailable (no answer within {PROBE_TIMEOUT_S} s)")
            return
        output = (result.stdout or result.stderr).strip().replace("\n", " | ")
        self.initialization(f"{label} version: {output or 'unavailable'}")

    def start_tool(self, step: str | None, tool: int, tool_count: int, name: str) -> Path:
        """Announce a tool of ``step`` (a step id of :mod:`~funsuite_bgc_np.pipeline_steps`) and return its log file.

        ``step=None`` is a command that belongs to no pipeline step (a ``bootstrap-*`` command): it
        prints no step heading and logs in the run directory itself.
        """
        if step is not None and self.current_step != step:
            print(f"\n{step_heading(step)}")
            self.current_step = step
        print(f"  → Tool {tool}/{tool_count}: {name}")

        clean_name = "".join(
            c if c.isalnum() or c in ("-", "_") else "_" for c in name.lower()
        )
        while "__" in clean_name:
            clean_name = clean_name.replace("__", "_")
        clean_name = clean_name.strip("_")
        # A file name is at most 255 bytes (macOS, most Linux file systems): the label of BGC Annotate's runner lists every annotator, and with the
        # 17th default annotator (T680) the name of its log was 261 characters and the step stopped with ENAMETOOLONG. The tool number keeps names apart.
        clean_name = clean_name[:LOG_NAME_MAX_CHARS].rstrip("_")

        # Each step logs in a directory named after its id (``run-*/chemical_structure/tool_NN_<tool>.log``, T252).
        step_folder = self.run_dir if step is None else self.run_dir / pipeline_step(step).id
        log_file = step_folder / f"tool_{tool:02d}_{clean_name}.log"
        where = "" if step is None else f"{step_position(step)}, "
        self.record(
            log_file,
            f"Started tool: {name} ({where}Tool {tool}/{tool_count})",
        )
        return log_file

    def progress(
        self,
        message: str,
        *,
        log_file: Path | None = None,
        stdout: bool = True,
    ) -> None:
        """Report a concise scientific progress bullet to stdout and/or tool log."""
        if stdout:
            print(f"      • {message}")
        if log_file:
            self.record(log_file, message)

    def warn(
        self,
        message: str,
        *,
        log_file: Path | None = None,
        stdout: bool = True,
    ) -> None:
        """Report a warning bullet to stdout and/or tool log."""
        if stdout:
            print(f"      ⚠ {message}")
        if log_file:
            self.record(log_file, f"WARNING: {message}")

    def warning(
        self,
        message: str,
        *,
        log_file: Path | None = None,
        stdout: bool = True,
    ) -> None:
        """Alias for warn."""
        self.warn(message, log_file=log_file, stdout=stdout)

    def complete_tool(
        self,
        step: str | None,
        tool: int,
        tool_count: int,
        name: str,
        details: str | None = None,
    ) -> None:
        suffix = f" -> {details}" if details else ""
        print(f"  ✓ Tool {tool}/{tool_count}: {name}{suffix}")

    def note_status(self, step: str, status: StepStatus) -> None:
        """Remember the ``status`` a part of ``step`` recorded (BGC Mining's consolidation of each sample, T452), for :meth:`complete_step`
        to print when the step ends. With several, the worst level is kept (``failed``, then ``degraded``, then ``complete``; the first
        of equal levels)."""
        order = ("complete", "degraded", "failed")
        known = self._noted_statuses.get(step)
        if known is None or order.index(status.level) > order.index(known.level):
            self._noted_statuses[step] = status

    def complete_step(self, step: str, status: StepStatus | None = None) -> None:
        """Close ``step`` (a step id): ``✓ Step 3/5 complete — Chemical Structure``.

        With the step's ``status`` (T452, :class:`~funsuite_bgc_np.consolidation.models.StepStatus`, the ``step_status`` of its report) the
        line says the level and why: ``⚠ Step 4/5 degraded — Chemical Classification: ClassyFire answered 0 of 4 BGCs (...)``, and the same
        line is appended to ``<run>/<step id>/step_status.log``. Without one (a command that writes no report) it is the plain line of
        before: it says nothing about the step's level."""
        from .step_status import status_line

        noted = self._noted_statuses.pop(step, None)
        status = status if status is not None else noted
        line = status_line(step, status)
        print(line)
        if status is not None:
            self._record_step_line(step, line)
        self.current_step = None

    def fail_step(self, step: str, reason: str) -> None:
        """Say that ``step`` (a step id) stopped before it wrote its report: ``✗ Step 4/5 failed — Chemical Classification: <reason>``,
        on the terminal and in ``<run>/<step id>/step_status.log`` (T452). The command's exit status is the caller's."""
        from .step_status import failed_status, status_line

        line = status_line(step, failed_status(reason))
        print(line)
        self._record_step_line(step, line)
        self.current_step = None

    def _record_step_line(self, step: str, line: str) -> None:
        self.record(self.run_dir / pipeline_step(step).id / STEP_STATUS_LOG, line)

    def record(self, log_file: Path, message: str) -> None:
        self._write(log_file, f"[{datetime.now(timezone.utc).isoformat()}] {message}\n")

    def run_command(
        self,
        command: Sequence[str],
        *,
        log_file: Path,
        limit: TimeLimit,
        cwd: str | Path | None = None,
        env: Mapping[str, str] | None = None,
        on_line: Callable[[str], None] | None = None,
        stdin: int | IO[Any] | None = subprocess.DEVNULL,
        stop: ProcessStop | None = None,
        new_session: bool = True,
        grace_s: float = TERMINATE_GRACE_S,
    ) -> None:
        """Run a tool, recording merged stdout/stderr to its dedicated log.

        ``on_line`` receives each non-blank output line as it arrives (the web job log). A
        non-zero exit raises ``CalledProcessError`` whose ``output`` holds the last lines; a run
        past ``limit`` raises :class:`ToolTimeoutError` once its process group is killed.
        ``stdin`` is ``/dev/null`` unless given (T117, as for :func:`run_process`): the output
        is captured, so a question the tool asked on the terminal would never be seen. With
        ``stop`` (T266) the command runs under that :class:`ProcessStop`: thrown, it terminates the
        command's process group, and a command it ended raises :class:`CommandStopped`.
        ``new_session=False`` starts the command in a process group of its own instead of a session
        of its own (:func:`process_group_options`, T258: antiSMASH). ``grace_s`` is how long the terminated command
        gets before it is killed (:data:`FUNSUITE_COMMAND_GRACE_S` for a ``funsuite`` command, T305).
        """
        command = [str(part) for part in command]
        self.record(log_file, "$ " + " ".join(command))
        tail: deque[str] = deque(maxlen=12)
        with log_file.open("a", encoding="utf-8") as handle:
            with subprocess.Popen(
                command,
                cwd=cwd,
                env=env,
                stdin=stdin,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                **process_group_options(new_session),
            ) as process:
                assert process.stdout is not None
                try:
                    with guard_process(process, limit, command, grace_s), (stop.guard(process) if stop is not None else nullcontext()):
                        for line in process.stdout:
                            handle.write(line)
                            tail.append(line)
                            if on_line is not None and line.strip():
                                on_line(line.rstrip())
                        exit_code = process.wait()
                except ToolTimeoutError:
                    handle.flush()
                    self.record(log_file, f"Stopped: time limit of {format_limit(limit.minutes)} reached")
                    raise
        self.record(log_file, f"Exit code: {exit_code}")
        reason = stop.reason if stop is not None else None
        if exit_code and reason is not None:
            self.record(log_file, f"Stopped: {reason}")
            raise CommandStopped(reason, command)
        if exit_code:
            raise subprocess.CalledProcessError(exit_code, command, output="".join(tail))

    def close(self, ok: bool = True) -> None:
        """End the run; ``ok=False`` when it finished with errors (``funsuite setup`` exits 1)."""
        print("✓ Run complete" if ok else "✗ Run finished with errors (see above)")
        self._write(
            self.initialization_log,
            f"FunSuite run {'completed' if ok else 'finished with errors'}: "
            f"{datetime.now(timezone.utc).isoformat()}\n",
        )
