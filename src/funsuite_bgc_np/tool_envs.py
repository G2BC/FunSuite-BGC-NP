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
import sys
from collections.abc import Mapping
from pathlib import Path

from .reporting import TimeLimit, ToolTimeoutError, run_process

#: The first lines of every probe: ``python -c`` puts the working directory first on ``sys.path``, so a file of the caller's working directory
#: named like a module of the standard library (``inspect.py``, ``json.py``) was imported in its place and the probe failed, which every
#: caller reads as "not installed" (found by the six-Starship pilot of 2026-11-01). ``sys`` is built in and cannot be shadowed.
_WITHOUT_WORKING_DIRECTORY = "import sys\nsys.path[:] = [entry for entry in sys.path if entry not in ('', '.')]\n"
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
#: Probe run in another interpreter: the file a module is loaded from, or nothing.
_ORIGIN_PROBE = (
    "import importlib.util, sys\n"
    "spec = importlib.util.find_spec(sys.argv[1])\n"
    "print(spec.origin if spec is not None and spec.origin else '')\n"
)
#: Probe run in another interpreter: :func:`_unmet_requirements_here` for one distribution.
_UNMET_PROBE = (
    "import importlib.metadata, json, sys\n"
    "from packaging.requirements import Requirement\n"
    "unmet = []\n"
    "for spec in importlib.metadata.requires(sys.argv[1]) or []:\n"
    "    req = Requirement(spec)\n"
    "    if req.marker is not None and not req.marker.evaluate({'extra': ''}):\n"
    "        continue\n"
    "    try:\n"
    "        installed = importlib.metadata.version(req.name)\n"
    "    except importlib.metadata.PackageNotFoundError:\n"
    "        unmet.append(f'{spec} (not installed)')\n"
    "        continue\n"
    "    if not req.specifier.contains(installed, prereleases=True):\n"
    "        unmet.append(f'{spec} (installed {installed})')\n"
    "print(json.dumps(unmet))\n"
)


def conda_state_file(prefix: Path | None = None) -> Path:
    """Where conda keeps the variables ``conda env config vars set`` stored in ``prefix``
    (default: the environment running FunSuite)."""
    return (Path(sys.prefix) if prefix is None else prefix) / "conda-meta" / "state"


def conda_stored_variables(prefix: Path | None = None) -> dict[str, str]:
    """The variables ``conda env config vars set`` stored in the conda environment ``prefix``
    (default: the one running FunSuite), read from :func:`conda_state_file`; ``{}`` when it has
    none or is not a conda environment. Diagnostic only: no tool is ever located through it."""
    state = conda_state_file(prefix)
    try:
        document = json.loads(state.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    stored = document.get("env_vars") if isinstance(document, dict) else None
    if not isinstance(stored, dict):
        return {}
    return {str(key): str(value) for key, value in stored.items() if isinstance(value, str)}


def reactivation_step(prefix: Path | None = None) -> str:
    """The command that makes a shell see the variables ``funsuite setup`` just stored.

    conda sets an environment's stored variables when it is activated, and ``conda activate`` of
    the environment that is already active changes nothing (verified with conda 26.7: the variable
    stays unset), so the environment must be deactivated first (or a new terminal opened).
    """
    name = (Path(sys.prefix) if prefix is None else prefix).name
    return f"conda deactivate && conda activate {name}"


def reactivation_clause() -> str:
    """The exact re-activation step and why a second plain ``conda activate`` is not it, as a
    clause that starts with the verb ("run 'conda deactivate && ...' (...) and start it again")."""
    return (
        f"run '{reactivation_step()}' (conda sets stored variables on activation only, and "
        "'conda activate' of an environment that is already active changes nothing) and start "
        "the command again"
    )


def unset_variable_note(variable: str) -> str:
    """Why ``variable`` is missing from this process and the exact remedy, preceded by one space so
    it appends to a sentence; ``""`` when the variable is set.

    Two causes, told apart by the state file of the running conda environment
    (:func:`conda_stored_variables`): ``funsuite setup`` stored it but this shell was activated
    before that (the shell must be re-activated, setup must not be run again), or nothing stored
    it (setup has not run in this environment).
    """
    if os.environ.get(variable):
        return ""
    prefix = Path(sys.prefix)
    if variable in conda_stored_variables(prefix):
        return (
            f" {variable} is stored in this conda environment ({prefix}) but this process does "
            "not have it: the shell was activated before 'funsuite setup' stored it. Do not run "
            f"setup again: {reactivation_clause()}."
        )
    return (
        f" {variable} is not set here and is not stored in this environment ({prefix}) either: "
        f"run 'funsuite setup' from it (it creates the tool environment and stores {variable}), "
        f"then {reactivation_clause()}."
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


def _run_probe(python: Path, script: str, *args: str) -> tuple[int, str] | None:
    """``python -c script args``: the exit code and stdout, or ``None`` when it could not run or
    outlived its fixed limit (``PROBE_TIMEOUT_S``).

    The probe goes through :func:`~funsuite_bgc_np.reporting.run_process` (T117): its own process
    group, killed whole when the limit expires, and a closed standard input, as for a tool run.
    Every caller treats ``None`` as "the probe gave no answer" (a missing package, an unmet
    requirement), which is what a plain ``subprocess.run`` timing out gave before.
    """
    try:
        res = run_process(
            [str(python), "-c", _WITHOUT_WORKING_DIRECTORY + script, *args],
            limit=TimeLimit.probe(f"the probe run with {python}"),
            capture_output=True,
            text=True,
        )
    except (OSError, ToolTimeoutError):
        return None
    return res.returncode, res.stdout


def module_status(python: Path, modules: Mapping[str, str]) -> dict[str, bool]:
    """``{pip name: importable}`` for ``{module: pip name}`` in the interpreter ``python``.

    Nothing is imported: ``importlib.util.find_spec`` runs here for the current interpreter and in
    a subprocess of ``python`` otherwise. A probe that cannot run reports every module missing.
    """
    if is_current_interpreter(python):
        return {pip: importlib.util.find_spec(mod) is not None for mod, pip in modules.items()}
    answer = _run_probe(python, _MODULES_PROBE, *modules)
    try:
        found = json.loads(answer[1].strip() or "{}") if answer is not None and answer[0] == 0 else {}
    except ValueError:
        found = {}
    return {pip: bool(found.get(mod, False)) for mod, pip in modules.items()}


def distribution_version(python: Path, distribution: str) -> str | None:
    """Installed version of ``distribution`` in the interpreter ``python``, or ``None``."""
    if is_current_interpreter(python):
        try:
            return importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            return None
    answer = _run_probe(python, _VERSION_PROBE, distribution)
    if answer is None or answer[0] != 0:
        return None
    return answer[1].strip() or None


def module_location(python: Path, module: str) -> Path | None:
    """Directory ``module`` is loaded from in the interpreter ``python`` (a package's own
    directory), or ``None`` when it is not importable there. Nothing is imported."""
    if is_current_interpreter(python):
        spec = importlib.util.find_spec(module)
        origin = spec.origin if spec is not None else None
    else:
        answer = _run_probe(python, _ORIGIN_PROBE, module)
        if answer is None:
            return None
        origin = answer[1].strip() if answer[0] == 0 else None
    return Path(origin).parent if origin else None


def _unmet_requirements_here(distribution: str) -> list[str]:
    """What :data:`_UNMET_PROBE` prints, computed in this interpreter."""
    try:
        from packaging.requirements import Requirement
    except ImportError:
        return ["packaging (needed to check the requirements)"]
    unmet: list[str] = []
    for spec in importlib.metadata.requires(distribution) or []:
        requirement = Requirement(spec)
        if requirement.marker is not None and not requirement.marker.evaluate({"extra": ""}):
            continue
        try:
            installed = importlib.metadata.version(requirement.name)
        except importlib.metadata.PackageNotFoundError:
            unmet.append(f"{spec} (not installed)")
            continue
        if not requirement.specifier.contains(installed, prereleases=True):
            unmet.append(f"{spec} (installed {installed})")
    return unmet


def unmet_requirements(python: Path, distribution: str) -> list[str]:
    """Requirements ``distribution`` declares that the interpreter ``python`` does not satisfy.

    The run-time counterpart of ``pip check`` for one installed distribution: each entry is the
    requirement with the version found (or ``not installed``). Markers are evaluated in
    ``python``. A probe that cannot run is reported as one entry, never as "all satisfied".
    """
    if is_current_interpreter(python):
        return _unmet_requirements_here(distribution)
    answer = _run_probe(python, _UNMET_PROBE, distribution)
    try:
        found = json.loads(answer[1].strip()) if answer is not None and answer[0] == 0 else None
    except ValueError:
        found = None
    if not isinstance(found, list):
        return [f"the requirements of {distribution} could not be checked with {python}"]
    return [str(entry) for entry in found]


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
