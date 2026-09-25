"""Clean terminal progress and structured per-run command logging."""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from collections import deque
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

STEPS = (
    "BGC Mining (Identification and Annotation)",
    "Chemical Structure Prediction",
    "Chemical Classification",
    "Bioactivity and Properties",
)

STEP_DIR_NAMES = {
    1: "step_01_bgc_mining",
    2: "step_02_structure_prediction",
    3: "step_03_chemical_classification",
    4: "step_04_bioactivity_and_properties",
}


class PipelineReporter:
    """Report pipeline status without flooding the terminal with tool output."""

    def __init__(self, log_root: str | Path = "logs", stage: str = "Initialization") -> None:
        """``stage`` names what the setup messages belong to: ``Initialization`` (the pre-flight
        of a run) or ``Installation`` (``funsuite setup`` and the ``bootstrap-*`` commands)."""
        self.stage = stage
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        self.run_dir = Path(log_root).resolve() / f"run-{timestamp}-{os.getpid()}"
        self.run_dir.mkdir(parents=True, exist_ok=False)
        self.initialization_log = self.run_dir / "initialization.log"
        self.current_step: int | None = None
        self._write(
            self.initialization_log,
            f"FunSuite run started: {datetime.now(UTC).isoformat()}\n",
        )
        self._write(
            self.initialization_log,
            f"Python: {sys.version}\nPlatform: {platform.platform()}\n",
        )
        print(f"FunSuite-BGC-NP  •  logs: {self.run_dir}")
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
            self.initialization_log, f"[{datetime.now(UTC).isoformat()}] {message}\n"
        )

    def complete_initialization(
        self, message: str = "All pre-flight checks passed; tools and assets ready"
    ) -> None:
        self.initialization(message, complete=True)

    def version(self, label: str, command: Sequence[str]) -> None:
        """Record a tool version without displaying its raw output."""
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        output = (result.stdout or result.stderr).strip().replace("\n", " | ")
        self.initialization(f"{label} version: {output or 'unavailable'}")

    def start_tool(self, step: int, tool: int, tool_count: int, name: str) -> Path:
        step_name = STEPS[step - 1]
        if self.current_step != step:
            print(f"\nStep {step}/4 — {step_name}")
            self.current_step = step
        print(f"  → Tool {tool}/{tool_count}: {name}")

        clean_name = "".join(
            c if c.isalnum() or c in ("-", "_") else "_" for c in name.lower()
        )
        while "__" in clean_name:
            clean_name = clean_name.replace("__", "_")
        clean_name = clean_name.strip("_")

        step_folder = STEP_DIR_NAMES.get(
            step, f"step_{step:02d}_{step_name.lower().replace(' ', '_')}"
        )
        log_file = (
            self.run_dir
            / step_folder
            / f"tool_{tool:02d}_{clean_name}.log"
        )
        self.record(
            log_file,
            f"Started tool: {name} (Step {step}/4, Tool {tool}/{tool_count})",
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
        step: int,
        tool: int,
        tool_count: int,
        name: str,
        details: str | None = None,
    ) -> None:
        suffix = f" -> {details}" if details else ""
        print(f"  ✓ Tool {tool}/{tool_count}: {name}{suffix}")

    def complete_step(self, step: int) -> None:
        print(f"✓ Step {step}/4 complete — {STEPS[step - 1]}")
        self.current_step = None

    def record(self, log_file: Path, message: str) -> None:
        self._write(log_file, f"[{datetime.now(UTC).isoformat()}] {message}\n")

    def run_command(
        self,
        command: Sequence[str],
        *,
        log_file: Path,
        cwd: str | Path | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        """Run a tool, recording merged stdout/stderr to its dedicated log.

        A non-zero exit raises ``CalledProcessError`` whose ``output`` holds the last lines.
        """
        self.record(log_file, "$ " + " ".join(command))
        tail: deque[str] = deque(maxlen=12)
        with log_file.open("a", encoding="utf-8") as handle:
            process = subprocess.Popen(
                command,
                cwd=cwd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            assert process.stdout is not None
            for line in process.stdout:
                handle.write(line)
                tail.append(line)
            exit_code = process.wait()
        self.record(log_file, f"Exit code: {exit_code}")
        if exit_code:
            raise subprocess.CalledProcessError(exit_code, command, output="".join(tail))

    def close(self, ok: bool = True) -> None:
        """End the run; ``ok=False`` when it finished with errors (``funsuite setup`` exits 1)."""
        print("✓ Run complete" if ok else "✗ Run finished with errors (see above)")
        self._write(
            self.initialization_log,
            f"FunSuite run {'completed' if ok else 'finished with errors'}: "
            f"{datetime.now(UTC).isoformat()}\n",
        )
