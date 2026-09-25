"""Run-time lookup of the dedicated conda environments of the third-party tools.

Every third-party tool is installed in its own conda environment built from its
``workflow/envs/<tool>.yaml``; the root ``environment.yml`` carries none of them. ``funsuite
setup`` creates each environment and stores a ``FUNSUITE_<TOOL>_ENV`` variable (the prefix) in
every funsuite environment (``conda env config vars``). A wrapper running elsewhere reaches its
tool through that variable: the CLI and the web runner in the root environment, the
``bgc_consolidation`` rule and the Snakemake ``onstart`` gate. Without the variable, the running
environment must carry the tool itself, as inside that tool's environment or its Snakemake rule
environment.

A variable names the environment prefix or its ``bin/`` directory, like ``FUNSUITE_STARFISH_ENV``
and ``FUNSUITE_MASPR_ENV``. Lookups through a variable are strict: a binary missing from the
named environment is not looked up on ``PATH``. Nothing is installed here; a missing environment
is a pre-flight failure.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

#: Probe run in another interpreter: ``{module: importable}`` without importing anything.
_MODULES_PROBE = (
    "import importlib.util, json, sys\n"
    "print(json.dumps({m: importlib.util.find_spec(m) is not None for m in sys.argv[1:]}))\n"
)
#: Probe run in another interpreter: the installed version of one distribution, or nothing.
_VERSION_PROBE = (
    "import importlib.metadata, sys\n"
    "try:\n"
    "    print(importlib.metadata.version(sys.argv[1]))\n"
    "except importlib.metadata.PackageNotFoundError:\n"
    "    pass\n"
)


def env_bin_dir(variable: str) -> Path | None:
    """``bin/`` of the environment named by ``variable``, or ``None`` when it is unset."""
    raw = os.environ.get(variable)
    if not raw:
        return None
    base = Path(raw).expanduser().resolve()
    return base / "bin" if (base / "bin").is_dir() else base


def env_prefix(variable: str) -> Path | None:
    """Prefix of the environment named by ``variable``, or ``None`` when it is unset."""
    bin_dir = env_bin_dir(variable)
    if bin_dir is None:
        return None
    return bin_dir.parent if bin_dir.name == "bin" else bin_dir


def env_python(variable: str) -> Path | None:
    """Interpreter of the environment named by ``variable``, or ``None`` when it is unset.

    The path is returned even when it does not exist, so the caller reports it as missing.
    """
    bin_dir = env_bin_dir(variable)
    return None if bin_dir is None else bin_dir / "python"


def is_current_interpreter(python: Path) -> bool:
    """True when ``python`` is the interpreter running FunSuite now."""
    try:
        return python.resolve() == Path(sys.executable).resolve()
    except OSError:
        return False


def module_status(python: Path, modules: Mapping[str, str]) -> dict[str, bool]:
    """``{pip name: importable}`` for ``{module: pip name}`` in the interpreter ``python``.

    Nothing is imported: ``importlib.util.find_spec`` runs here for the current interpreter and in
    a subprocess of ``python`` otherwise. A probe that cannot run reports every module missing.
    """
    if is_current_interpreter(python):
        return {pip: importlib.util.find_spec(mod) is not None for mod, pip in modules.items()}
    try:
        res = subprocess.run(
            [str(python), "-c", _MODULES_PROBE, *modules],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        found = json.loads(res.stdout.strip() or "{}") if res.returncode == 0 else {}
    except (OSError, subprocess.SubprocessError, ValueError):
        found = {}
    return {pip: bool(found.get(mod, False)) for mod, pip in modules.items()}


def distribution_version(python: Path, distribution: str) -> str | None:
    """Installed version of ``distribution`` in the interpreter ``python``, or ``None``."""
    if is_current_interpreter(python):
        try:
            return importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            return None
    try:
        res = subprocess.run(
            [str(python), "-c", _VERSION_PROBE, distribution],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return (res.stdout.strip() or None) if res.returncode == 0 else None


def tool_subprocess_env(bin_dir: Path, base: Mapping[str, str] | None = None) -> dict[str, str]:
    """Environment of a command run from ``bin_dir``: that directory first on ``PATH``.

    ``PYTHONPATH`` and ``PYTHONHOME`` are dropped, so the tool's interpreter never imports the
    packages of the environment FunSuite runs in.
    """
    env = dict(os.environ if base is None else base)
    for key in ("PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    rest = [part for part in env.get("PATH", "").split(os.pathsep) if part and part != str(bin_dir)]
    env["PATH"] = os.pathsep.join([str(bin_dir), *rest])
    return env
