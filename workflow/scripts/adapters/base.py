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
        """Helper to run subprocess commands with consistent logging and error handling."""
        merged_env = os.environ.copy()
        if env:
            merged_env.update(env)

        cmd_str = " ".join(str(x) for x in cmd)
        logger.info(f"[{self.name}] Executing: {cmd_str}")

        if log_file:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(f"\n--- [{self.name}] Starting: {cmd_str} ---\n")
                f.flush()
                proc = subprocess.run(
                    cmd,
                    stdout=f,
                    stderr=subprocess.STDOUT,
                    env=merged_env,
                    cwd=cwd,
                    check=False,
                )
        else:
            proc = subprocess.run(
                cmd,
                capture_output=False,
                env=merged_env,
                cwd=cwd,
                check=False,
            )

        if proc.returncode != 0:
            err_msg = (
                f"Tool '{self.name}' failed with return code {proc.returncode}.\n"
                f"Command: {cmd_str}\n"
            )
            if log_file and log_file.is_file():
                err_msg += f"Inspect log file for details: {log_file}\n"
            logger.error(err_msg)
            raise RuntimeError(err_msg)

