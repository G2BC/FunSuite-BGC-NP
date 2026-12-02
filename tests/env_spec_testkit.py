"""What the tests read of an environment spec's PyPI packages: they are in ``<spec stem>.post-deploy.sh`` (pinned, hash-checked), not in a ``pip:`` section."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENVS = ROOT / "workflow" / "envs"


def _load_pip_pins():
    spec = importlib.util.spec_from_file_location("pip_pins", ROOT / "scripts" / "pip_pins.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["pip_pins"] = module  # dataclasses read their module's namespace
    spec.loader.exec_module(module)
    return module


pip_pins = _load_pip_pins()


def script_of(spec_file: str | Path) -> Path:
    """The post-deploy script beside a spec (``workflow/envs/x.yaml`` -> ``workflow/envs/x.post-deploy.sh``)."""
    path = Path(spec_file)
    path = path if path.is_absolute() else ROOT / path
    return path.with_name(path.stem + ".post-deploy.sh")


def pinned_pypi_packages(spec_file: str | Path) -> dict[str, str]:
    """``{canonical name: version}`` of the PyPI packages the post-deploy script of ``spec_file`` installs with hashes."""
    return {entry.key: entry.version for entry in pip_pins.script_requirements(script_of(spec_file).read_text(encoding="utf-8"))}
