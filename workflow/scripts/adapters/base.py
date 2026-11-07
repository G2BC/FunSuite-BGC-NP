"""Base adapter interface for external bioinformatics CLI tools in FunSuite-BGC-NP.

Implements the Adapter design pattern (GoF) to expose a consistent, uniform
interface (run(input_path, output_dir, config, threads, log_file) -> Path)
across diverse external command-line tools regardless of their individual
CLI arguments, environment variables, or formatting quirks.
"""

from __future__ import annotations

import logging
import os
import signal
import subprocess
import sys
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Iterable
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Directories present on every POSIX host, appended after the environment prefix so
# that coreutils resolve. The PATH of the process that launched Snakemake is never used.
SYSTEM_PATH_DIRS: tuple[str, ...] = ("/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin")

# Every command a rule starts says that Snakemake started it (T448): the `funsuite` command then records `funsuite-snakemake`, not `funsuite-cli`, as the source of the
# parameters it writes. The adapters never import the package, so the name is spelt here too (`funsuite_bgc_np.run_record.RUN_ENTRY_VARIABLE`, kept equal by a test).
RUN_ENTRY_VARIABLE = "FUNSUITE_RUN_ENTRY"
RUN_ENTRY_SNAKEMAKE = "snakemake"

# Interpreter variables that would let a tool import packages from another environment.
_LEAKY_VARS: tuple[str, ...] = ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP")


def active_env_prefix() -> Path:
    """Prefix of the environment this adapter runs in.

    Snakemake activates a rule's ``conda:`` environment before running its ``script:``,
    so ``CONDA_PREFIX`` names that environment. Outside conda the interpreter prefix is
    used, which is the same directory for a conda-installed Python.
    """
    return Path(os.environ.get("CONDA_PREFIX") or sys.prefix)


def active_env_name(prefix: Path | None = None) -> str:
    """Human-readable name of the activated environment (for diagnostics)."""
    prefix = prefix or active_env_prefix()
    return os.environ.get("CONDA_DEFAULT_ENV") or prefix.name


def build_subprocess_env(
    extra: dict[str, str] | None = None, prefix: Path | None = None
) -> dict[str, str]:
    """Environment for a tool subprocess, built from the activated prefix only.

    Variables set by the environment's activation scripts (``PERL5LIB``, ``JAVA_HOME``,
    the ``FUNSUITE_*`` / ``AUGUSTUS_CONFIG_PATH`` overrides, ...) are inherited, but
    ``PATH`` is rebuilt as ``<prefix>/bin`` followed by :data:`SYSTEM_PATH_DIRS` and the
    Python import variables are dropped. A binary missing from the rule's environment
    therefore fails loudly instead of being picked up from the environment that launched
    Snakemake. ``extra`` is applied last and wins.
    """
    prefix = prefix or active_env_prefix()
    env = {k: v for k, v in os.environ.items() if k not in _LEAKY_VARS}
    env["PATH"] = os.pathsep.join([str(prefix / "bin"), *SYSTEM_PATH_DIRS])
    env["CONDA_PREFIX"] = str(prefix)
    if extra:
        env.update(extra)
    return env


# Seconds a terminated process group gets before it is killed. Longer than the grace of the
# `funsuite` command itself (funsuite_bgc_np.reporting.TERMINATE_GRACE_S, 10 s), so that command
# first stops the tool it runs in its own process group.
TERMINATE_GRACE_S = 30.0


class CommandTimeoutError(RuntimeError):
    """A rule's command ran past ``timeouts.<key>``; its process group was killed (T88)."""


def terminate_process_group(proc: subprocess.Popen, grace_s: float = TERMINATE_GRACE_S) -> None:
    """SIGTERM the process group led by ``proc``; SIGKILL what is left after ``grace_s``."""
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        return
    deadline = time.monotonic() + grace_s
    while time.monotonic() < deadline:
        proc.poll()
        try:
            os.killpg(proc.pid, 0)
        except (ProcessLookupError, PermissionError):
            return
        time.sleep(0.1)
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def _raise_system_exit(signum: int, _frame: object) -> None:
    raise SystemExit(128 + signum)


def run_logged_command(
    cmd: list[str],
    *,
    name: str,
    log_file: Path | None = None,
    timeout_min: float | None = None,
    timeout_key: str | None = None,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> int:
    """Run ``cmd`` in its own process group and return its exit code (T88).

    stdout/stderr are appended to ``log_file`` (else inherited). With ``timeout_min`` (the
    ``timeouts.<timeout_key>`` config value) the command is stopped past that many minutes: its
    whole process group gets SIGTERM, then SIGKILL after :data:`TERMINATE_GRACE_S`, and
    :class:`CommandTimeoutError` names the tool, the limit and the config key. ``None`` sets no
    limit here; the ``funsuite`` command still applies its own default. Ctrl-C or SIGTERM while
    waiting stops the group too. ``env=None`` inherits this process's environment; either way the command is told Snakemake started it (:data:`RUN_ENTRY_VARIABLE`).
    """
    cmd = [str(x) for x in cmd]
    timeout_s = None if timeout_min is None else float(timeout_min) * 60
    if timeout_s is not None and not timeout_s > 0:
        raise ValueError(
            f"timeouts.{timeout_key or name} must be a positive number of minutes, got {timeout_min!r}"
        )
    run_env = dict(os.environ if env is None else env)
    run_env.setdefault(RUN_ENTRY_VARIABLE, RUN_ENTRY_SNAKEMAKE)
    handle = None
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handle = open(log_file, "a", encoding="utf-8")  # noqa: SIM115  (closed below)
        handle.write(f"\n--- [{name}] Starting: {' '.join(cmd)} ---\n")
        handle.flush()
    main_thread = threading.current_thread() is threading.main_thread()
    restore_sigterm = main_thread and signal.getsignal(signal.SIGTERM) is signal.SIG_DFL
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=handle,
            stderr=subprocess.STDOUT if handle else None,
            env=run_env,
            cwd=cwd,
            start_new_session=True,
        )
        if restore_sigterm:
            signal.signal(signal.SIGTERM, _raise_system_exit)
        try:
            return proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            terminate_process_group(proc)
            proc.wait()
            limit = f"{timeout_min:g} min"
            message = (
                f"Tool '{name}' did not finish within its time limit of {limit} "
                f"(timeouts.{timeout_key or name} in config/config.yaml) and was stopped; its "
                "process group was killed and its output is incomplete. To allow more time, raise "
                f"timeouts.{timeout_key or name}.\nCommand: {' '.join(cmd)}\n"
            )
            if handle:
                handle.write(f"\n--- [{name}] Stopped: time limit of {limit} reached ---\n")
                message += f"Inspect log file for details: {log_file}\n"
            logger.error(message)
            raise CommandTimeoutError(message) from None
        except BaseException:
            terminate_process_group(proc)
            raise
    finally:
        if restore_sigterm:
            signal.signal(signal.SIGTERM, signal.SIG_DFL)
        if handle:
            handle.close()


def rule_timeout_min(smk: object, key: str) -> float | None:
    """``timeouts.<key>`` of the config a Snakemake job runs with, in minutes (``None``: unset).

    Read from ``snakemake.config`` rather than declared as a rule param, so changing a time limit
    never makes Snakemake rerun a finished job (T88).
    """
    config = getattr(smk, "config", None) or {}
    value = (config.get("timeouts") or {}).get(key)
    return None if value is None else float(value)


def rule_threads(smk: object) -> int | None:
    """The ``threads`` of the Snakemake job a script runs (``None``: the object carries none).

    It is the rule's ``threads``: ``workflow.cores`` capped by ``--cores`` for the heavy rules
    (``rule_cpus`` in ``workflow/rules/common.smk``, T100), or the ``threads:`` override of
    that rule's config section.
    """
    value = getattr(smk, "threads", None)
    return None if value is None else int(value)


def config_options(cfg: dict[str, Any], flags: dict[str, str]) -> list[str]:
    """``[flag, value, ...]`` for every key of ``flags`` that ``cfg`` sets (not ``None``).

    An absent key adds nothing, so the ``funsuite`` command applies its own default, which
    comes from ``funsuite_bgc_np.defaults.TOOL_DEFAULTS``: adapters keep no copy of a
    threshold (T62), and they never import the package.
    """
    options: list[str] = []
    for key, flag in flags.items():
        if cfg.get(key) is not None:
            options += [flag, str(cfg[key])]
    return options


def sample_root_of(tool_dir: str | os.PathLike[str]) -> Path:
    """The sample directory a mining tool's output directory belongs to: ``results/<sample>/<tool>`` (layout 1) or
    ``results/<sample>/c_step1_bgc_mining/tools/<tool>`` (layout 2, T623). The adapters never import the package, so the two names are spelt here
    (``tests/test_workflow_patterns.py`` keeps them equal to ``funsuite_bgc_np.results_layout``)."""
    parent = Path(tool_dir).parent
    if parent.name == "tools" and parent.parent.name == "c_step1_bgc_mining":
        return parent.parent.parent
    return parent


def declared_subdirectories(sample_dir: Path, declared: Iterable[str | os.PathLike[str]]) -> list[str]:
    """The rule's declared input directories as names relative to ``sample_dir`` (``--only``).

    ``bigscape_clustering`` and ``mibig_blast`` declare the active mining tools' output directories
    (``get_primary_mining_dirs``) and ``bgc_consolidation`` those plus the annotation tools'
    (``get_sample_mining_dirs``); each rule script passes exactly what its rule declares to its
    command as ``--only`` (T133, T146, T148), so a directory an earlier run left under the sample
    is not read. The names are what ``funsuite bigscape`` / ``consolidate`` / ``mibig-blast``
    resolve below the sample.

    Raises:
        ValueError: If a declared directory lies outside ``sample_dir``.
    """
    paths = [os.fspath(path) for path in declared]
    names = [os.path.relpath(path, sample_dir) for path in paths]
    outside = [path for path, name in zip(paths, names, strict=True) if name.split(os.sep)[0] == os.pardir]
    if outside:
        raise ValueError(f"Declared input(s) outside {sample_dir}: {', '.join(outside)}")
    return names


def only_options(cfg: dict[str, Any]) -> list[str]:
    """``["--only", "a,b"]`` for ``cfg["only"]``, the directories of the sample a rule declares.

    Nothing when the key is absent, ``None`` or empty: the command then reads every directory of
    the sample, as it does when it is run by hand (``funsuite bigscape`` / ``consolidate`` /
    ``mibig-blast``).
    """
    names = [str(name) for name in cfg.get("only") or []]
    return ["--only", ",".join(names)] if names else []


def cpus_options(threads: int | None, flag: str = "--cpus") -> list[str]:
    """``[flag, threads]`` for the rule's ``threads``, nothing when it is ``None``.

    The value reaches the command's own CPU option (``funsuite <tool> --cpus``), which passes it
    on to the tool's parallelism option or thread pools. Without it the command's default
    applies, and that is every available CPU (T100), never a number kept here.
    """
    return [] if threads is None else [flag, str(int(threads))]


def log_dir_options(log_file: Path | str | None) -> list[str]:
    """``["--log-dir", <directory of the rule's log>]``, nothing when the rule has no log (T129).

    Every ``funsuite`` command a rule runs writes its structured run logs
    (``run-<timestamp>-<pid>/``) into the directory of the rule's own log, next to it, so no job
    leaves ``logs/run-*`` in Snakemake's working directory. With no ``log_file`` (a standalone call
    of a script) the command resolves its own log directory: ``FUNSUITE_LOG_DIR``, else beside its
    results (``funsuite_bgc_np.reporting.resolve_log_root``). The adapters never import the package.
    """
    return [] if not log_file else ["--log-dir", str(Path(log_file).parent)]


class ToolAdapter(ABC):
    """Abstract base class defining the uniform tool adapter interface.

    ``timeout_min`` is the rule's ``timeouts.<name>`` config value (T88): :meth:`_execute_command`
    stops the command past it, and :meth:`timeout_options` forwards it as ``--timeout-min`` so the
    ``funsuite`` command bounds the tool it runs by the same value. ``None`` (no config key) sets
    no limit in the adapter and passes no flag: the command applies its own default.
    """

    name: str = "base_tool"

    def __init__(self, name: str | None = None, timeout_min: float | None = None) -> None:
        if name:
            self.name = name
        self.timeout_min = timeout_min

    #: ``[flag, threads]`` for the rule's threads (see :func:`cpus_options`).
    cpus_options = staticmethod(cpus_options)
    #: ``["--log-dir", <the rule log's directory>]`` (see :func:`log_dir_options`).
    log_dir_options = staticmethod(log_dir_options)

    def timeout_options(self) -> list[str]:
        """``["--timeout-min", <value>]`` when a time limit is configured, else nothing."""
        return [] if self.timeout_min is None else ["--timeout-min", str(self.timeout_min)]

    @abstractmethod
    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        """Execute the tool CLI or Python wrapper behind a standardized interface.

        Args:
            input_path: Path to input genome folder or prerequisite artifact.
            output_dir: Target directory where output artifacts should be written.
            config: Tool-specific configuration dictionary (parameters, thresholds, flags).
            threads: Number of CPU threads/cores allocated for execution: the rule's `threads`
                (Snakemake's value, at most `--cores`). ``None`` passes no CPU flag, so the
                ``funsuite`` command applies its own default: every available CPU (T100).
            log_file: Optional log file path for capturing stdout/stderr.

        Returns:
            Path to the primary generated artifact or output directory.
        """
        pass

    def _execute_command(
        self,
        cmd: list[str],
        log_file: Path | None = None,
        env: dict[str, str] | None = None,
        cwd: Path | None = None,
    ) -> None:
        """Run a tool binary inside the activated environment with consistent logging.

        The subprocess environment comes from :func:`build_subprocess_env`: the binary
        must live in the rule's own environment. Raises ``RuntimeError`` when it is not
        present there or when it exits non-zero, and :class:`CommandTimeoutError` past
        ``timeout_min``; nothing is downloaded or substituted.
        """
        prefix = active_env_prefix()
        run_env = build_subprocess_env(env, prefix=prefix)
        cmd = [str(x) for x in cmd]
        cmd_str = " ".join(cmd)
        logger.info(f"[{self.name}] Executing in {prefix}: {cmd_str}")

        try:
            returncode = run_logged_command(
                cmd,
                name=self.name,
                log_file=log_file,
                timeout_min=self.timeout_min,
                env=run_env,
                cwd=cwd,
            )
        except FileNotFoundError as exc:
            if cwd is not None and not Path(cwd).is_dir():
                raise RuntimeError(
                    f"Tool '{self.name}': working directory '{cwd}' does not exist.\n"
                    f"Command: {cmd_str}\n"
                ) from exc
            err_msg = (
                f"Tool '{self.name}': binary '{cmd[0]}' is not present in environment "
                f"'{active_env_name(prefix)}' ({prefix}).\n"
                "Nothing is downloaded at run time: install it into that environment "
                "(see 'funsuite setup' and workflow/envs/) and rerun.\n"
                f"Command: {cmd_str}\n"
            )
            logger.error(err_msg)
            raise RuntimeError(err_msg) from exc

        if returncode != 0:
            err_msg = (
                f"Tool '{self.name}' failed with return code {returncode}.\n"
                f"Command: {cmd_str}\n"
            )
            if log_file and log_file.is_file():
                err_msg += f"Inspect log file for details: {log_file}\n"
            logger.error(err_msg)
            raise RuntimeError(err_msg)
