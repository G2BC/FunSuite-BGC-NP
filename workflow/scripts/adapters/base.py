"""Base adapter interface for external bioinformatics CLI tools in FunSuite-BGC-NP.

Implements the Adapter design pattern (GoF) to expose a consistent, uniform
interface (run(input_path, output_dir, config, threads, log_file) -> Path)
across diverse external command-line tools regardless of their individual
CLI arguments, environment variables, or formatting quirks.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Directories present on every POSIX host, appended after the environment prefix so
# that coreutils resolve. The PATH of the process that launched Snakemake is never used.
SYSTEM_PATH_DIRS: tuple[str, ...] = ("/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin")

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


class ToolAdapter(ABC):
    """Abstract base class defining the uniform tool adapter interface."""

    name: str = "base_tool"

    def __init__(self, name: str | None = None) -> None:
        if name:
            self.name = name

    @abstractmethod
    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 1,
        log_file: Path | None = None,
    ) -> Path:
        """Execute the tool CLI or Python wrapper behind a standardized interface.

        Args:
            input_path: Path to input genome folder or prerequisite artifact.
            output_dir: Target directory where output artifacts should be written.
            config: Tool-specific configuration dictionary (parameters, thresholds, flags).
            threads: Number of CPU threads/cores allocated for execution.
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
        present there or when it exits non-zero; nothing is downloaded or substituted.
        """
        prefix = active_env_prefix()
        run_env = build_subprocess_env(env, prefix=prefix)
        cmd = [str(x) for x in cmd]
        cmd_str = " ".join(cmd)
        logger.info(f"[{self.name}] Executing in {prefix}: {cmd_str}")

        try:
            if log_file:
                log_file.parent.mkdir(parents=True, exist_ok=True)
                with open(log_file, "a", encoding="utf-8") as f:
                    f.write(f"\n--- [{self.name}] Starting: {cmd_str} ---\n")
                    f.flush()
                    proc = subprocess.run(
                        cmd,
                        stdout=f,
                        stderr=subprocess.STDOUT,
                        env=run_env,
                        cwd=cwd,
                        check=False,
                    )
            else:
                proc = subprocess.run(cmd, env=run_env, cwd=cwd, check=False)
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

        if proc.returncode != 0:
            err_msg = (
                f"Tool '{self.name}' failed with return code {proc.returncode}.\n"
                f"Command: {cmd_str}\n"
            )
            if log_file and log_file.is_file():
                err_msg += f"Inspect log file for details: {log_file}\n"
            logger.error(err_msg)
            raise RuntimeError(err_msg)
