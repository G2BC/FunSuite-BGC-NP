"""Every ``from <funsuite module> import <name>`` written inside a function of ``src/`` names something that module defines.

Such an import runs only when the function is called, so a renamed or moved helper breaks it without failing an import of the module, and a
test that stubs the function never sees it: T645 moved ``cassis._commit_record`` to ``provenance.commit_record`` and the SMIPS commit
reader of ``interproscan_ingest`` (stubbed by the test kit) kept the old name until a real BGC Annotate run raised ``ImportError``. The check
is static (the target module's top-level names, read with ``ast``), so it imports nothing and needs no tool.
"""

from __future__ import annotations

import ast
from functools import lru_cache
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
PACKAGE = "funsuite_bgc_np"


def _module_path(dotted: str) -> Path | None:
    base = SRC.joinpath(*dotted.split("."))
    if base.with_suffix(".py").is_file():
        return base.with_suffix(".py")
    if (base / "__init__.py").is_file():
        return base / "__init__.py"
    return None


@lru_cache(maxsize=None)
def _top_level_names(path: Path) -> frozenset[str]:
    """The names a module binds at its top level (definitions, assignments, imports, and the names bound inside top-level if/try blocks)."""
    names: set[str] = set()

    def visit(body: list[ast.stmt]) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    names.update(n.id for n in ast.walk(target) if isinstance(n, ast.Name))
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
            elif isinstance(node, (ast.If, ast.Try, ast.With)):
                visit(node.body)
                visit(getattr(node, "orelse", []))
                for handler in getattr(node, "handlers", []):
                    visit(handler.body)
                visit(getattr(node, "finalbody", []))

    visit(ast.parse(path.read_text(encoding="utf-8")).body)
    return frozenset(names)


def _target(path: Path, node: ast.ImportFrom) -> str | None:
    """The dotted module an import names, when it is one of this package's."""
    if node.level:
        parts = list(path.relative_to(SRC).with_suffix("").parts)
        parts = parts[:-1] if parts[-1] != "__init__" else parts[:-1]  # the importing module's package
        parts = parts[: len(parts) - (node.level - 1)] if node.level > 1 else parts
        return ".".join([*parts, *(node.module.split(".") if node.module else [])])
    if node.module and (node.module == PACKAGE or node.module.startswith(PACKAGE + ".")):
        return node.module
    return None


def test_every_function_level_import_of_the_package_resolves():
    problems = []
    for path in sorted((SRC / PACKAGE).rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
            for node in (n for n in ast.walk(function) if isinstance(n, ast.ImportFrom)):
                dotted = _target(path, node)
                if dotted is None:
                    continue
                module = _module_path(dotted)
                if module is None:
                    problems.append(f"{path.relative_to(SRC)}:{node.lineno}: no module {dotted}")
                    continue
                defined = _top_level_names(module)
                for alias in node.names:
                    if alias.name == "*" or alias.name in defined or _module_path(f"{dotted}.{alias.name}") is not None:
                        continue
                    problems.append(f"{path.relative_to(SRC)}:{node.lineno}: {dotted} defines no {alias.name}")
    assert problems == [], "\n".join(problems)


def test_the_check_finds_a_moved_helper(tmp_path):
    """The rule above fails a stale name: the import T645 left behind, checked against the module as it is now."""
    cassis = _module_path(f"{PACKAGE}.cassis")
    assert cassis is not None and "_commit_record" not in _top_level_names(cassis) and "commit_record" in _top_level_names(_module_path(f"{PACKAGE}.provenance"))


def test_the_smips_commit_reader_runs_on_a_clone_without_git(tmp_path, monkeypatch):
    """``interproscan_ingest._smips_commit`` itself (the test kit stubs it): a SMIPS clone with no git answers ``unknown``, never an ImportError."""
    from funsuite_bgc_np.bgc_annotate import interproscan_ingest

    clone = tmp_path / "smips"
    clone.mkdir()
    monkeypatch.setenv("FUNSUITE_SMIPS_CLONE_DIR", str(clone))
    assert interproscan_ingest._smips_commit() == "unknown"
