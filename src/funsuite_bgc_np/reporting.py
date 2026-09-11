"""Clean terminal progress and structured per-run command logging."""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

STEPS = (
    "BGC Identification",
    "BGC Annotation",
    "Product Prediction",
    "Bioactivity Prediction",
)


class PipelineReporter:
    """Report pipeline status without flooding the terminal with tool output."""

    def __init__(self, log_root: str | Path = "logs") -> None:
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        self.run_dir = Path(log_root).resolve() / f"run-{timestamp}-{os.getpid()}"
        self.run_dir.mkdir(parents=True, exist_ok=False)
        self.initialization_log = self.run_dir / "initialization.log"
        self._write(
            self.initialization_log,
            f"FunSuite run started: {datetime.now(UTC).isoformat()}\n",
        )
        self._write(
            self.initialization_log,
            f"Python: {sys.version}\nPlatform: {platform.platform()}\n",
        )
        print(f"FunSuite-BGC-NP  •  logs: {self.run_dir}")
        print("  ○ Initialization")

    @staticmethod
    def _write(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(text)

    def initialization(self, message: str, complete: bool = False) -> None:
        status = "✓" if complete else "→"
        print(f"  {status} Initialization: {message}")
        self._write(
            self.initialization_log, f"[{datetime.now(UTC).isoformat()}] {message}\n"
        )

    def version(self, label: str, command: Sequence[str]) -> None:
        """Record a tool version without displaying its raw output."""
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        output = (result.stdout or result.stderr).strip().replace("\n", " | ")
        self.initialization(f"{label} version: {output or 'unavailable'}")

    def start_tool(self, step: int, tool: int, tool_count: int, name: str) -> Path:
        step_name = STEPS[step - 1]
        print(f"\nStep {step}/4 — {step_name}\n  → Tool {tool}/{tool_count}: {name}")
        return (
            self.run_dir
            / f"step_{step:02d}_{step_name.lower().replace(' ', '_')}"
            / f"tool_{tool:02d}_{name.lower().replace(' ', '_')}.log"
        )

    def complete_tool(self, step: int, tool: int, tool_count: int, name: str) -> None:
        print(f"  ✓ Tool {tool}/{tool_count}: {name}")

    def complete_step(self, step: int) -> None:
        print(f"✓ Step {step}/4 complete — {STEPS[step - 1]}")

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
        """Run a tool, recording merged stdout/stderr to its dedicated log."""
        self.record(log_file, "$ " + " ".join(command))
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
            exit_code = process.wait()
        self.record(log_file, f"Exit code: {exit_code}")
        if exit_code:
            raise subprocess.CalledProcessError(exit_code, command)

    def close(self) -> None:
        print("✓ Run complete")
        self._write(
            self.initialization_log,
            f"FunSuite run completed: {datetime.now(UTC).isoformat()}\n",
        )
