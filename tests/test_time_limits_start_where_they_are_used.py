"""No time limit is made when a module is imported.

A :class:`~funsuite_bgc_np.reporting.TimeLimit` holds a deadline counted from the moment it is made. One made at module
level, in a class body or as a default argument starts when the module is imported. In a test module that is the
collection of the test session, so the limit ends a fixed time into the session whatever the test does: a test that
starts a process later than that fails with ``ToolTimeoutError``, and only when the session is slow enough to reach it
late. In the package it would be the start of the process, which for the web server is hours before a job.

The scan reads the source of every Python file of the package, the workflow, the scripts and the tests.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCANNED = ("src", "workflow", "scripts", "tests")
MAKERS = frozenset({"fixed", "start", "probe"})


def _makes_a_limit(node: ast.AST) -> bool:
    """True for a call ``TimeLimit.fixed(...)``, ``TimeLimit.start(...)`` or ``TimeLimit.probe(...)``, however the class is reached."""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in MAKERS):
        return False
    owner = node.func.value
    return (isinstance(owner, ast.Name) and owner.id == "TimeLimit") or (isinstance(owner, ast.Attribute) and owner.attr == "TimeLimit")


def limits_made_at_import(source: str) -> list[int]:
    """The line of every time limit that the import of ``source`` makes: at module level, in a class body, in a
    decorator or in a default argument. What a function's body makes is made when the function is called."""
    found: list[int] = []

    def walk(node: ast.AST) -> None:
        if _makes_a_limit(node):
            found.append(node.lineno)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            at_import = [*node.args.defaults, *(default for default in node.args.kw_defaults if default is not None)]
            at_import += getattr(node, "decorator_list", [])
            for child in at_import:
                walk(child)
            return
        for child in ast.iter_child_nodes(node):
            walk(child)

    walk(ast.parse(source))
    return sorted(found)


@pytest.mark.parametrize(
    ("source", "lines"),
    [
        ("LIMIT = TimeLimit.fixed('test', 600, 'test')\n", [1]),
        ("import funsuite_bgc_np.reporting as r\nLIMIT = r.TimeLimit.start('bgc_annotate')\n", [2]),
        ("class Kit:\n    limit = TimeLimit.probe('test')\n", [2]),
        ("def run(limit=TimeLimit.fixed('test', 600, 'test')):\n    return limit\n", [1]),
        ("def run(*, limit=TimeLimit.fixed('test', 600, 'test')):\n    return limit\n", [1]),
        ("run = lambda limit=TimeLimit.probe('test'): limit\n", [1]),
        ("@mark(TimeLimit.fixed('test', 600, 'test'))\ndef run():\n    pass\n", [1]),
    ],
)
def test_the_scan_finds_a_limit_made_at_import(source, lines):
    assert limits_made_at_import(source) == lines


@pytest.mark.parametrize(
    "source",
    [
        "def fresh_limit():\n    return TimeLimit.fixed('test', 600, 'test')\n",
        "class Kit:\n    def limit(self):\n        return TimeLimit.probe('test')\n",
        "async def run():\n    return TimeLimit.start('bgc_annotate')\n",
        "make = lambda: TimeLimit.fixed('test', 600, 'test')\n",
        "LIMIT_SECONDS = 600\nother = Budget.fixed('test')\n",
    ],
)
def test_the_scan_leaves_a_limit_made_when_a_function_is_called(source):
    assert limits_made_at_import(source) == []


def test_no_module_makes_a_time_limit_at_import():
    files = sorted(path for folder in SCANNED for path in (REPO / folder).rglob("*.py") if "node_modules" not in path.parts)
    assert len(files) > 100, "the scan found the package and the tests"
    found = {str(path.relative_to(REPO)): lines for path in files if (lines := limits_made_at_import(path.read_text(encoding="utf-8")))}
    assert not found, (
        "a TimeLimit made at import starts counting when the module is imported, not when it is used; make it inside the "
        f"function that uses it (the tests use a small fresh_limit() function): {found}"
    )
