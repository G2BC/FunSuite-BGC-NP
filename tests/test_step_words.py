"""A step is named by its function in the package's, the workflow's and the tests' own words (T300, decision 30).

``docs/pipeline_five_steps.md`` §2 and §3.1: since the renumbering "Step 2" is BGC Annotate, so a log line, a help text,
an error message or a comment that still says "Step 2" for the structure step (or "Step 3" for the classification, "Step 4"
for the bioactivity profile) misleads. A step's number is a stage-order fact and lives in one place,
``src/funsuite_bgc_np/pipeline_steps.py``; every other sentence names the step by its title (``step_title()`` where the code
builds the sentence). The same goes for the commands retired by T251: ``funsuite mine``, ``structure``, ``classify``,
``bioactivity``, ``step1``-``step4``, ``predict*`` and ``annotate`` are argparse ``invalid choice``s, so nothing may tell a
reader to run them.

The scan reads ``src/``, ``workflow/`` and ``tests/`` for ``Step N`` / ``Steps N`` / ``STEP N`` (capital S, N from 1 to 5),
and the retired commands in those and in ``config/``, ``README.md``, ``CLAUDE.md`` and ``AGENTS.md``. Left out on purpose:

* ``Step N/5`` (the stage-order heading the reporter prints, built by ``pipeline_steps.step_position``);
* ``Step 0``: opt-in Gene Prediction keeps its number in the user's own words (board decision 65) and was never renumbered;
* a lower-case "step N" (the step of an upstream program or of a task card, never one of the five);
* ``workflow/envs/*.yaml`` and ``*.post-deploy.sh`` (a comment-only edit renames the environment Snakemake builds and
  forces every host to rerun ``funsuite setup``: they change with the next real spec change of each env, T450);
* ``tests/fixtures/`` (real tool outputs and recorded files, never edited);
* the entries of :data:`ALLOWED`, each with the reason it stays.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

#: The trees whose sentences are scanned for a step number, with the folders and files that are not.
NUMBER_ROOTS = ("src/funsuite_bgc_np", "workflow", "tests")
#: The trees (and files) scanned for a retired command.
COMMAND_ROOTS = (*NUMBER_ROOTS, "config", "README.md", "CLAUDE.md", "AGENTS.md")
TEXT_SUFFIXES = {".py", ".smk", ".yaml", ".yml", ".md", ".txt"}
TEXT_NAMES = {"Snakefile"}
SKIPPED_PREFIXES = (
    "workflow/envs/",  # T450: a comment-only edit renames the env Snakemake builds
    "tests/fixtures/",  # recorded tool outputs
    "tests/test_step_words.py",  # this file spells the patterns
)

#: ``Step 3`` / ``Steps 2-4`` / ``STEP 2`` (capital S): an old step number. ``Step 3/5`` is the stage-order heading.
STEP_NUMBER = re.compile(r"\b(?:Steps?|STEPS?) [1-5]\b(?!/)")

#: A command of T251's removed names, written as a user would type it (``funsuite mine``; ``funsuite mine-consolidate``
#: and ``funsuite bioactivity-properties`` are live commands, so a following ``-`` or word character ends the match).
RETIRED_COMMAND = re.compile(
    r"\bfunsuite[ -](?:mine|structure|classify|classify-chemical|bioactivity|predict|predict-structure|predict-bioactivity"
    r"|annotate|step[1-4])(?![\w-])"
)

#: ``{path: [(text that must be on the line, reason)]}``: the legitimate uses of a step number. A line is allowed when
#: the path has an entry and the line contains its text (``None``: every line of the file).
ALLOWED: dict[str, list[tuple[str | None, str]]] = {
    "src/funsuite_bgc_np/pipeline_steps.py": [
        (None, "the one place a step's number lives: the registry's own comments and the badge/position docstrings")
    ],
    "tests/test_pipeline_steps.py": [(None, "asserts the registry's numbers, badges and headings")],
    "src/funsuite_bgc_np/consolidation/core_extent.py": [
        ('"Steps 3-5 consume the core', "a verbatim quote of the user's answer to Q1 of board decision 56")
    ],
    "src/funsuite_bgc_np/icsbgc.py": [
        ("``ReproducipleScripts.md`` Step 3", "the third step of the upstream Fungal_ICSBGCs reproduction guide, not one of ours")
    ],
}


def _is_text(path: Path) -> bool:
    return path.suffix in TEXT_SUFFIXES or path.name in TEXT_NAMES


def _files(roots: tuple[str, ...]) -> list[Path]:
    found: list[Path] = []
    for root in roots:
        base = REPO_ROOT / root
        paths = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file())
        for path in paths:
            rel = path.relative_to(REPO_ROOT).as_posix()
            if "__pycache__" in path.parts or rel.startswith(SKIPPED_PREFIXES) or not _is_text(path):
                continue
            found.append(path)
    return found


def _allowed(rel: str, line: str) -> bool:
    return any(text is None or text in line for text, _reason in ALLOWED.get(rel, []))


def number_findings(files: list[Path]) -> list[str]:
    """``path:line: text`` for every line that names a step by an old number and is not allowed."""
    found: list[str] = []
    for path in files:
        rel = path.relative_to(REPO_ROOT).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
            if STEP_NUMBER.search(line) and not _allowed(rel, line):
                found.append(f"{rel}:{number}: {line.strip()[:140]}")
    return found


def command_findings(files: list[Path]) -> list[str]:
    """``path:line: text`` for every line that tells a reader to run a command T251 removed."""
    found: list[str] = []
    for path in files:
        rel = path.relative_to(REPO_ROOT).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
            if RETIRED_COMMAND.search(line):
                found.append(f"{rel}:{number}: {line.strip()[:140]}")
    return found


def test_no_sentence_names_a_step_by_its_old_number() -> None:
    """Done when (T300): no log line, help text, error message, docstring, comment or test message says "Step 2", "Step 3"
    or "Step 4" for a step: the step's title says it (``pipeline_steps.step_title``)."""
    assert number_findings(_files(NUMBER_ROOTS)) == []


def test_no_sentence_tells_a_reader_to_run_a_retired_command() -> None:
    """Done when (T300): ``funsuite mine``, ``structure``, ``classify``, ``bioactivity``, ``step1``-``step4``, ``predict*``
    and ``annotate`` appear nowhere a user reads (T251 turned them into argparse ``invalid choice``s)."""
    assert command_findings(_files(COMMAND_ROOTS)) == []


# ---------------------------------------------------------------------------------------------------- the scan itself


@pytest.mark.parametrize(
    "line",
    [
        'log.info("Executing Step 3 Chemical Classification for sample: %s", sample_id)',
        'reporter.progress(f"Step 2 Complete: {n} BGC(s) evaluated.")',
        'help="Step 2 predictions JSON, Step 1 consolidated JSON, Step 3 report"',
        "# STEP 2 STRUCTURE PREDICTOR ORCHESTRATOR",
        "the reports of Steps 1-3 (or a sample results directory)",
        "so the Step 4 rule env is admet_ai.yaml",
        "BGC Annotate (Step 2): the vocabulary",
    ],
)
def test_the_scan_sees_an_old_step_number(line: str) -> None:
    assert STEP_NUMBER.search(line), line


@pytest.mark.parametrize(
    "line",
    [
        "Step 3/5 — Chemical Structure",
        "✓ Step 4/5 complete — Chemical Classification",
        "Step 0 runs starfish for its six families",
        "upstream step 2 (cassis.pl)",
        "Process prefiltering step 1 of 23",
        "Chemical Structure complete: 9 BGC(s) evaluated.",
    ],
)
def test_the_scan_leaves_the_stage_order_form_step_0_and_other_programs_steps(line: str) -> None:
    assert not STEP_NUMBER.search(line), line


@pytest.mark.parametrize(
    "line",
    [
        "run funsuite classify --chamois",
        "`funsuite bioactivity --deeppk`",
        "Feed them into Step 2 with: funsuite structure out.json",
        "or `funsuite step3` for the classification",
        "funsuite predict-structure sample/",
    ],
)
def test_the_scan_sees_a_retired_command(line: str) -> None:
    assert RETIRED_COMMAND.search(line), line


@pytest.mark.parametrize(
    "line",
    [
        "funsuite bioactivity-properties --deeppk",
        "funsuite chemical-structure sample/",
        "funsuite mine-consolidate results/NC_007194.1",
        "funsuite bgc-annotate sample/",
        "funsuite classify_something is not a command either",
    ],
)
def test_the_scan_leaves_the_live_commands(line: str) -> None:
    assert not RETIRED_COMMAND.search(line), line


def test_a_planted_old_number_in_a_scanned_file_is_found_and_an_allowed_one_is_not(tmp_path: Path, monkeypatch) -> None:
    """The mutant: the scan reports a planted ``Step 2`` in a module, and the allow-list lets the registry's own comment through."""
    monkeypatch.setitem(globals(), "REPO_ROOT", tmp_path)
    module = tmp_path / "src" / "funsuite_bgc_np" / "toy.py"
    module.parent.mkdir(parents=True)
    module.write_text('"""Toy."""\nlog.info("Saved Step 2 report to %s", path)\nlog.info("Saved Step 3/5 report")\n', encoding="utf-8")
    registry = tmp_path / "src" / "funsuite_bgc_np" / "pipeline_steps.py"
    registry.write_text("#: Chemical Structure (Step 3) starts after BGC Mining\n", encoding="utf-8")
    found = number_findings([module, registry])
    assert found == ["src/funsuite_bgc_np/toy.py:2: log.info(\"Saved Step 2 report to %s\", path)"]


def test_every_allowed_entry_still_matches_a_line() -> None:
    """An entry whose text is gone from its file is a stale entry: drop it (the allow-list shrinks, never rots)."""
    for rel, entries in ALLOWED.items():
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for needle, reason in entries:
            assert needle is None and STEP_NUMBER.search(text) or (needle is not None and needle in text), (rel, reason)
