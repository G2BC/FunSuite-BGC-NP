"""Python 3.10 is the declared minimum (``requires-python = ">=3.10"``), so nothing in ``src/``,
``workflow/``, ``scripts/`` or ``tests/benchmark/`` (the maintainer tools a host runs) may use a call
that exists only from 3.11.

Two of them were in the code: ``Traversable.joinpath(a, b, ...)`` takes several arguments only from
3.11 (3.10's protocol takes one: chain ``.joinpath(a).joinpath(b)``), and ``from datetime import UTC``
is 3.11 (``timezone.utc`` is the same object). This is an AST scan, not a regex, so a call split over
lines or with a starred argument is read the same way. It runs on any interpreter; the 3.10 CI job
(``.github/workflows/ci.yml``, ``python310``) is what runs the package on 3.10 itself.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCANNED = ("src", "workflow", "scripts", "tests/benchmark")  # the package, the workflow, and the maintainer tools a host runs


def python_sources() -> list[Path]:
    return sorted(path for top in SCANNED for path in (ROOT / top).rglob("*.py"))


def python_311_only_uses(source: str) -> list[tuple[int, str]]:
    """``(line, what)`` of every use in ``source`` that Python 3.10 does not have."""
    found: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "joinpath":
            if len(node.args) + len(node.keywords) > 1 or any(isinstance(a, ast.Starred) for a in node.args):
                found.append((node.lineno, "joinpath() with several arguments: chain .joinpath(a).joinpath(b)"))
        elif isinstance(node, ast.ImportFrom) and node.module == "datetime":
            if any(alias.name == "UTC" for alias in node.names):
                found.append((node.lineno, "datetime.UTC is 3.11: use datetime.timezone.utc"))
        elif isinstance(node, ast.Attribute) and node.attr == "UTC" and isinstance(node.value, ast.Name):
            if node.value.id in {"datetime", "dt"}:
                found.append((node.lineno, "datetime.UTC is 3.11: use datetime.timezone.utc"))
        elif isinstance(node, ast.Import) and any(alias.name == "tomllib" for alias in node.names):
            found.append((node.lineno, "tomllib is 3.11"))
        elif isinstance(node, ast.ImportFrom) and node.module == "tomllib":
            found.append((node.lineno, "tomllib is 3.11"))
    return found


def test_the_declared_minimum_is_python_3_10() -> None:
    """The scan below is only the right one while the minimum is 3.10: raising it is a decision that
    removes this file's rules and the ``python310`` CI job together."""
    # No tomllib: this file must itself import on 3.10.
    declared = re.search(r'^requires-python = "([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    assert declared and declared.group(1) == ">=3.10"
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "python310:" in ci and "python=3.10" in ci


def test_there_are_sources_to_scan() -> None:
    assert len(python_sources()) > 50


def test_no_python_311_only_call_in_the_package_the_workflow_and_the_maintainer_tools() -> None:
    findings = [
        f"{path.relative_to(ROOT)}:{line}: {what}"
        for path in python_sources()
        for line, what in python_311_only_uses(path.read_text(encoding="utf-8"))
    ]
    assert not findings, "Python 3.10 (requires-python >=3.10) does not have:\n" + "\n".join(findings)


@pytest.mark.parametrize(
    "source",
    [
        'files("p").joinpath("a", "b")',
        'files("p").joinpath(\n    "a",\n    "b",\n)',
        'files("p").joinpath("resources", *parts)',
        'files("p").joinpath(*parts)',
        "from datetime import UTC, datetime",
        "import datetime\nx = datetime.UTC",
        "import tomllib",
        "from tomllib import loads",
    ],
)
def test_the_scan_sees_each_forbidden_form(source: str) -> None:
    assert python_311_only_uses(source), source


@pytest.mark.parametrize(
    "source",
    [
        'files("p").joinpath("a").joinpath("b")',
        'files("p").joinpath("a")',
        'Path("a").joinpath()',
        "from datetime import datetime, timezone\nx = datetime.now(timezone.utc)",
    ],
)
def test_the_scan_leaves_the_allowed_forms(source: str) -> None:
    assert not python_311_only_uses(source), source
