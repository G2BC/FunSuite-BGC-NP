"""The probes of a helper environment (``tool_envs._run_probe``) do not read the caller's working directory.

``python -c`` puts the working directory first on ``sys.path``: an ``inspect.py`` beside the shell that started ``funsuite view`` made every
version probe fail, and every pre-flight then said the tool was "not installed" (the six-Starship pilot of 2026-11-01).
"""

from __future__ import annotations

import importlib.metadata
import sys
from pathlib import Path

from funsuite_bgc_np import tool_envs
from funsuite_bgc_np.reporting import TimeLimit, run_process

SCRIPT = "import importlib.metadata, json, sys\nprint(importlib.metadata.version('pytest'))\n"


def _stray_modules(directory: Path) -> None:
    for name in ("inspect", "json"):
        (directory / f"{name}.py").write_text(f"raise ImportError('a stray {name}.py of the working directory')\n", encoding="utf-8")


def test_a_stray_module_of_the_working_directory_breaks_an_unprotected_probe(tmp_path, monkeypatch):
    """The control: the case is real (the plain ``python -c`` imports the stray file)."""
    _stray_modules(tmp_path)
    monkeypatch.chdir(tmp_path)
    plain = run_process([sys.executable, "-c", SCRIPT], limit=TimeLimit.probe("control"), capture_output=True, text=True)
    assert plain.returncode != 0 and "stray" in plain.stderr


def test_a_probe_ignores_the_working_directory(tmp_path, monkeypatch):
    _stray_modules(tmp_path)
    monkeypatch.chdir(tmp_path)
    answer = tool_envs._run_probe(Path(sys.executable), SCRIPT)
    assert answer is not None and answer[0] == 0 and answer[1].strip() == importlib.metadata.version("pytest")
