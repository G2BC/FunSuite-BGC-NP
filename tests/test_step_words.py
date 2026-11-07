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
* ``Step 0``: scanned by its own test below (T752, board decision 84), not by this pattern; see the paragraph at the end;
* a lower-case "step N" (the step of an upstream program or of a task card, never one of the five);
* ``workflow/envs/*.yaml`` and ``*.post-deploy.sh`` (a comment-only edit renames the environment Snakemake builds and
  forces every host to rerun ``funsuite setup``: they change with the next real spec change of each env, T450);
* ``tests/fixtures/`` (real tool outputs and recorded files, never edited);
* the entries of :data:`ALLOWED`, each with the reason it stays.

**"Step 0" (T752, board decision 84).** Opt-in Gene Prediction is named by its function in prose like the five (T300), so a sentence
that says "Step 0" for it (a comment, a docstring, a log line, an error message, a report sentence, the README, CLAUDE.md, the docs,
the web's source) fails :func:`test_no_prose_names_gene_prediction_by_its_number`. Kept on purpose, each in :data:`ZERO_ALLOWED`,
:data:`ZERO_VERBATIM` or the quoted-label rule: the number where the steps show theirs (``pipeline_steps.py``, the ``Step 0/5``
heading, the web's badge ``"Step 0"``, a guide's title and a table that numbers every step); identifiers (``step0``, ``from_step_0``,
``BIGSCAPE_STEP_0_REASON``: they are not prose and a rename would move pytest ids and contracts); the user's verbatim words; the
resource files whose bytes are hashed into a version (``reconciliation_version``, the Pfam lists, the calibration panel); history
(``docs/remediation/``, ``docs/pipeline_five_steps.md``, ``CHANGELOG.md``); ``workflow/envs/*`` (T450) and recorded tool outputs.

**The prose (T755).** The number scan above read only ``src/``, ``workflow/`` and ``tests/``: ``docs/``, the README, CLAUDE.md,
AGENTS.md, ``config/`` and ``scripts/`` were never in :data:`NUMBER_ROOTS` (T300 left the docs' prose to the docs card, T254, which
renamed the guides and wrote no scan), so a line such as "Step 1's parser" survived there. :func:`test_no_doc_names_a_step_by_its_old_number`
reads :data:`DOC_NUMBER_ROOTS` for the same pattern. Kept on purpose: the step's own label, the number where the steps show theirs
(``# Step 3 \u2014 Chemical Structure`` as a guide's title or a heading, ``Step 3: Chemical Structure`` as the web's tab, ``Step 3 \u00b7
Chemical Structure`` in a table: :data:`STEP_LABEL`, built from the registry, so the title must be that step's own); the lines of
:data:`DOC_KEPT_LINES` and the fragments of :data:`DOC_KEPT_FRAGMENTS` (history, the rule quoted, a verbatim quote of a rule-env comment that
cannot be edited, T450); and three trees outside the scan, each with its reason in :data:`DOC_SKIPPED_PREFIXES`.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from funsuite_bgc_np.pipeline_steps import ANALYSIS_STEPS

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

#: The trees scanned for "Step 0" in prose (T752): the three above and everything else a person reads.
ZERO_ROOTS = (*NUMBER_ROOTS, "config", "README.md", "CLAUDE.md", "AGENTS.md", "NOTICE", "docs", "scripts", ".github", ".tests", "web/src")
ZERO_SUFFIXES = TEXT_SUFFIXES | {".ts", ".tsx", ".mjs", ".json", ".sh", ".def", ".css"}
ZERO_SKIPPED_PREFIXES = (
    "workflow/envs/",  # T450: a comment-only edit renames the env Snakemake builds
    "tests/test_step_words.py",  # this file spells the patterns
    "docs/remediation/",  # the task board: history
    "docs/pipeline_five_steps.md",  # the renaming record
    "CHANGELOG.md",  # history
)

#: The prose trees scanned for an old step number (T755): what a reader opens besides the code.
DOC_NUMBER_ROOTS = ("docs", "README.md", "CLAUDE.md", "AGENTS.md", "NOTICE", "config", "scripts", ".github", ".tests")
DOC_NUMBER_SUFFIXES = TEXT_SUFFIXES | {".sh", ".json", ".tsv", ".def"}
DOC_SKIPPED_PREFIXES = (
    "docs/remediation/",  # the task board: history
    "docs/pipeline_five_steps.md",  # the renaming record: history
    "docs/bgc_annotate.md",  # its "Names (decision 30)" paragraph declares its own numbering ("In this file Step 2 is BGC Annotate"); approved as written (decision 39, T300 left-on-purpose item d)
    "tests/fixtures/",  # recorded tool outputs
)

#: ``Step 3`` / ``Steps 2-4`` / ``STEP 2`` (capital S): an old step number. ``Step 3/5`` is the stage-order heading.
STEP_NUMBER = re.compile(r"\b(?:Steps?|STEPS?) [1-5]\b(?!/)")

#: A step's own label, number and TITLE together (T755): ``Step 3 \u2014 Chemical Structure`` (a guide's title, a heading), ``Step 3: Chemical
#: Structure`` (the web's tab) and ``Step 3 \u00b7 Chemical Structure`` (a table), the one place besides the registry where a step shows its number.
#: Built from the registry, so ``Step 3 \u2014 BGC Mining`` is not a label.
STEP_LABEL = re.compile("|".join(rf"\bStep {step.number}(?: \u2014 |: | \u00b7 ){re.escape(step.title)}" for step in ANALYSIS_STEPS))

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


#: "Step 0" (or "step 0", "Steps 0", "STEP 0") not followed by ``/5`` (the stage-order heading).
STEP_ZERO = re.compile(r"\b(?:[Ss]teps?|STEPS?) 0\b(?!/)")

#: A quoted label that IS the number display: the web's badge ``"Step 0"``, written in double or single quotes or backticks (not ``'Step 0's``).
QUOTED_LABEL = re.compile(r"""(?<=")Step 0(?=")|(?<=')Step 0(?='(?!s\b))|(?<=`)Step 0(?=`)""")

#: Fragments that are the user's own words (quoted verbatim, any capitalisation) or another program's / card's numbering, which "Step 0" may stay in.
ZERO_VERBATIM: tuple[tuple[str, str], ...] = (
    (r"when execute step 0, always skip big-scape", "the user's instruction of 2026-10-31 (T616), quoted verbatim"),
    (r"if execute step 0, all predicted proteins must be annotated in step 2, including corefinder", "the user's request of 2026-10-31 (T614), quoted verbatim"),
    (r"for starships that run step 0, even if no BGC can be predicted for the starship", "the user's rule of 2026-10-30 (T589), quoted verbatim"),
    (r"step 1 run starfish for this task and step 0 should do the same", "the user's decision of 2026-10-29 (T568), quoted verbatim"),
    (r"use the latest version always, step 0 and 1", "the user's decision on the starfish toolkit (T569), quoted verbatim"),
    (r"always, step 0 and 1", "the same quotation, wrapped across two lines"),
)

#: ``{path: [(text that must be on the line, reason)]}``: the legitimate uses of "Step 0" in prose (``None``: every line of the file).
ZERO_ALLOWED: dict[str, list[tuple[str | None, str]]] = {
    "src/funsuite_bgc_np/pipeline_steps.py": [(None, "the registry: the one place a step's number lives")],
    "tests/test_pipeline_steps.py": [(None, "asserts the registry's numbers, badges and headings")],
    "README.md": [
        ("run through steps 0\u20133 (settings, annotation, sequence, promoters)", "the steps of the upstream cassis.pl program, not of ours"),
        ("| **Step 0 \u2014 Gene Prediction** (opt-in; being built", "the table that numbers every step: the other rows read Step 1 to Step 5"),
        ("gene_prediction.md           # Step 0 \u2014 Gene Prediction (opt-in; specification)", "the guide's title, as the file tree shows it"),
    ],
    "docs/gene_prediction.md": [("# Step 0 \u2014 Gene Prediction: specification", "a guide's title is the only place it states its number (T254)")],
    "scripts/starbase_batch/README.md": [("| Step 0 \u00b7 Gene Prediction | Predicts the genes", "the table that numbers every step: the other rows read Step 1 to Step 5")],
    "web/src/tests/genePredictionPage.test.mjs": [("'Step 0: Gene Prediction',", "the heading the page renders: the web's step label is its badge and its title")],
    "web/src/tests/frontendGuidelines.test.mjs": [("'Not run with Step 0: BGC Mining always skips BiG-SCAPE'", "a planted mutant: the guard must catch a step number typed in the launcher's note")],
    "src/funsuite_bgc_np/consolidation/models.py": [("For Starships that run Step 0, even if no BGC", "the user's rule of 2026-10-30 (T589), quoted")],
    "src/funsuite_bgc_np/cassis.py": [("(steps 0-3,", "the steps of the upstream cassis.pl program, not of ours")],
    "tests/test_cassis.py": [("steps 0-3", "the steps of the upstream cassis.pl program, not of ours")],
    "tests/test_annotation_antismash_harvest.py": [("(card step 0-2)", "the steps of one task card, not one of the five")],
    "src/funsuite_bgc_np/resources/annotation_policies.yaml": [(None, "its sha256 is part of reconciliation_version: a prose edit moves every annotation's version (change it with the next real policies version)")],
    "src/funsuite_bgc_np/resources/annotation_class_map.yaml": [(None, "its sha256 is part of reconciliation_version (change it with the next real class-map version)")],
    "src/funsuite_bgc_np/resources/naming/starship_component_names.yaml": [(None, "its sha256 is part of reconciliation_version (and it quotes the user)")],
    "src/funsuite_bgc_np/resources/resistance/calibration_panel.yaml": [(None, "its sha256 (panel_sha256) is recorded in the calibration records")],
    "src/funsuite_bgc_np/resources/gene_prediction/build_pfam_lists.py": [
        ("Step 0's Pfam domain scan class `mobile_element_like`", "the HEADER it writes is the committed list's first line, whose sha256 the Gene Prediction report records"),
        ("a new Step 0 policy version", "the same HEADER"),
    ],
}


#: ``{path: [(text that must be on the line, reason)]}``: whole lines of the docs that keep an old step number (T755): history that records the
#: renumbering itself.
DOC_KEPT_LINES: dict[str, list[tuple[str, str]]] = {
    "docs/chemical_structure_routing.md": [
        ("| E1 | Line 7: structure prediction", "an erratum of the reference card, which numbered the steps as they were on 2026-10-08: history"),
        ("| E4 | Lines 47, 61, 64, 82, 122", "an erratum of the reference card, which numbered the steps as they were on 2026-10-08: history"),
        ("| E16 | Lines 146 and 147", "an erratum of the reference card, which numbered the steps as they were on 2026-10-08: history"),
    ],
}

#: ``{path: [(fragment, reason)]}``: a fragment cut from the line before the scan reads it (T755), for the sentence that must say the old
#: number: the rule quoted, history, a verbatim quote of a comment that cannot be edited.
DOC_KEPT_FRAGMENTS: dict[str, list[tuple[str, str]]] = {
    "CLAUDE.md": [
        ('("Step 2" is BGC Annotate, never the structure step)', "the rule's own example, quoted"),
        ("fails a capital `Step 1` to `Step 5`", "describes this scan"),
    ],
    "README.md": [
        ("`Step 4: Bioactivity & ADMET`", "a tab label as the web showed it when T180 measured it (history)"),
        ("`Step 3: Chemotaxonomy`", "a tab label as the web showed it when T180 measured it (history)"),
    ],
    "docs/bioactivity_properties.md": [
        ('("Step 4 (`funsuite bioactivity`) runs here', "a verbatim quote of the header comment of workflow/envs/admet_ai.yaml, which changes only with that env's next real spec change (T450)"),
    ],
    "docs/chemical_structure_routing.md": [
        ("structure prediction was Step 2", "history: the repository's four steps on 2026-10-08"),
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


def _doc_files() -> list[Path]:
    found: list[Path] = []
    for root in DOC_NUMBER_ROOTS:
        base = REPO_ROOT / root
        if not base.exists():
            continue
        paths = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file())
        for path in paths:
            rel = path.relative_to(REPO_ROOT).as_posix()
            if "__pycache__" in path.parts or "node_modules" in path.parts or rel.startswith(DOC_SKIPPED_PREFIXES):
                continue
            if path.suffix in DOC_NUMBER_SUFFIXES or path.name == "NOTICE":
                found.append(path)
    return found


def _doc_prose(rel: str, line: str) -> str:
    """The line with the step labels and the kept fragments cut out: what is left is prose."""
    line = STEP_LABEL.sub("", line)
    for fragment, _reason in DOC_KEPT_FRAGMENTS.get(rel, []):
        line = line.replace(fragment, "")
    return line


def doc_number_findings(files: list[Path]) -> list[str]:
    """``path:line: text`` for every line of a doc that names a step by its number and is not a label or kept (:data:`DOC_KEPT_LINES`)."""
    found: list[str] = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        if "tep" not in text and "TEP" not in text:
            continue
        rel = path.relative_to(REPO_ROOT).as_posix()
        kept = DOC_KEPT_LINES.get(rel, [])
        for number, line in enumerate(text.splitlines(), start=1):
            if STEP_NUMBER.search(_doc_prose(rel, line)) and not any(needle in line for needle, _reason in kept):
                found.append(f"{rel}:{number}: {line.strip()[:140]}")
    return found


def _zero_files() -> list[Path]:
    found: list[Path] = []
    for root in ZERO_ROOTS:
        base = REPO_ROOT / root
        paths = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file())
        for path in paths:
            rel = path.relative_to(REPO_ROOT).as_posix()
            if "__pycache__" in path.parts or "node_modules" in path.parts or rel.startswith(ZERO_SKIPPED_PREFIXES):
                continue
            if rel.startswith("tests/fixtures/") and path.suffix not in {".md", ".py"}:
                continue  # recorded tool outputs and synthetic inputs are never edited
            if path.suffix in ZERO_SUFFIXES or path.name in TEXT_NAMES:
                found.append(path)
    return found


def _without_kept_fragments(line: str) -> str:
    """The line with the quoted number labels and the verbatim fragments cut out: what is left is prose."""
    line = QUOTED_LABEL.sub("", line)
    for pattern, _reason in ZERO_VERBATIM:
        line = re.sub(pattern, "", line, flags=re.IGNORECASE)
    return line


def step_zero_findings(files: list[Path]) -> list[str]:
    """``path:line: text`` for every line that names Gene Prediction by its number and is not kept (:data:`ZERO_ALLOWED`)."""
    found: list[str] = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        if "tep 0" not in text and "TEP 0" not in text:
            continue
        rel = path.relative_to(REPO_ROOT).as_posix()
        for number, line in enumerate(text.splitlines(), start=1):
            if STEP_ZERO.search(_without_kept_fragments(line)) and not _zero_allowed(rel, line):
                found.append(f"{rel}:{number}: {line.strip()[:140]}")
    return found


def _zero_allowed(rel: str, line: str) -> bool:
    return any(text is None or text in line for text, _reason in ZERO_ALLOWED.get(rel, []))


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


def test_no_doc_names_a_step_by_its_old_number() -> None:
    """Done when (T755): no doc, README, CLAUDE.md, AGENTS.md, config or script says "Step 1" to "Step 5" for a step but as the step's
    own label (``Step 3 \u2014 Chemical Structure``); the step's title names it ("BGC Mining's parser", not "Step 1's parser")."""
    assert doc_number_findings(_doc_files()) == []


def test_no_sentence_tells_a_reader_to_run_a_retired_command() -> None:
    """Done when (T300): ``funsuite mine``, ``structure``, ``classify``, ``bioactivity``, ``step1``-``step4``, ``predict*``
    and ``annotate`` appear nowhere a user reads (T251 turned them into argparse ``invalid choice``s)."""
    assert command_findings(_files(COMMAND_ROOTS)) == []


def test_no_prose_names_gene_prediction_by_its_number() -> None:
    """Done when (T752, board decision 84): no comment, docstring, log line, error message, report sentence, README, CLAUDE.md, doc or
    web source says "Step 0" for Gene Prediction: the step's function names it ("a Gene Prediction input", "Gene Prediction's output")."""
    assert step_zero_findings(_zero_files()) == []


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


@pytest.mark.parametrize(
    "line",
    [
        "# a Step 0 input is one sequence",
        'log.info("Saved Step 0 report to %s", path)',
        "BGC Mining reads Step 0's GenBank",
        "so the Step 0 guard accepts it",
        "opt-in step 0 runs first",
        "the reports of Steps 0, 4 and 5",
        "STEP 0 RUNNER",
        "'Step 0's report is missing'",
    ],
)
def test_the_step_zero_scan_sees_gene_prediction_named_by_its_number(line: str) -> None:
    assert STEP_ZERO.search(_without_kept_fragments(line)), line


@pytest.mark.parametrize(
    "line",
    [
        "Step 0/5 \u2014 Gene Prediction",
        '"badge": "Step 0",',
        "['gene-prediction', 'Step 0', true]",
        'assert step_badge(GENE_PREDICTION) == "Step 0"',
        "the badge `Step 0` of the tab",
        'the user\'s instruction: "when execute step 0, always skip big-scape"',
        'the user\'s rule: "For Starships that run step 0, even if no BGC can be predicted for the starship, the downstream analysis"',
        "the BGC Mining ones (Step 1 is not this scan's)",
        "opt-in Gene Prediction runs first",
        "from_step_0 and BIGSCAPE_STEP_0_REASON are identifiers",
        "class Step0: a test helper",
    ],
)
def test_the_step_zero_scan_leaves_the_number_display_the_quotes_and_identifiers(line: str) -> None:
    assert not STEP_ZERO.search(_without_kept_fragments(line)), line


def test_a_planted_step_zero_in_a_scanned_file_is_found_and_the_kept_ones_are_not(tmp_path: Path, monkeypatch) -> None:
    """The mutant: the scan reports a planted "Step 0" in a module, a doc and the web's source, and lets the registry and the table row through."""
    monkeypatch.setitem(globals(), "REPO_ROOT", tmp_path)
    module = tmp_path / "src" / "funsuite_bgc_np" / "toy.py"
    module.parent.mkdir(parents=True)
    module.write_text('"""Toy."""\nlog.info("Saved Step 0 report to %s", path)\nlog.info("Step 0/5 complete")\n', encoding="utf-8")
    registry = tmp_path / "src" / "funsuite_bgc_np" / "pipeline_steps.py"
    registry.write_text("#: opt-in Step 0, then the five analysis steps\n", encoding="utf-8")
    doc = tmp_path / "docs" / "toy.md"
    doc.parent.mkdir()
    doc.write_text("A Step 0 input is one sequence.\n", encoding="utf-8")
    readme = tmp_path / "README.md"
    readme.write_text("| **Step 0 \u2014 Gene Prediction** (opt-in; being built: T546) | Predict\n| **Step 1 \u2014 BGC Mining** |\n", encoding="utf-8")
    web = tmp_path / "web" / "src" / "utils" / "toy.ts"
    web.parent.mkdir(parents=True)
    web.write_text("// opt-in Step 0's tab is drawn only for a dataset that records it\nconst badge = 'Step 0';\n", encoding="utf-8")
    files = [module, registry, doc, readme, web]
    assert step_zero_findings(files) == [
        'src/funsuite_bgc_np/toy.py:2: log.info("Saved Step 0 report to %s", path)',
        "docs/toy.md:1: A Step 0 input is one sequence.",
        "web/src/utils/toy.ts:1: // opt-in Step 0's tab is drawn only for a dataset that records it",
    ]


def test_every_zero_allowed_entry_and_verbatim_fragment_still_matches_a_line() -> None:
    """An allow-list entry whose text is gone is a stale entry: drop it (the list shrinks, never rots)."""
    for rel, entries in ZERO_ALLOWED.items():
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for needle, reason in entries:
            assert (needle is None and STEP_ZERO.search(text)) or (needle is not None and needle in text), (rel, reason)
    texts = [path.read_text(encoding="utf-8", errors="replace").lower() for path in _zero_files() if "step" in path.read_text(encoding="utf-8", errors="replace").lower()]
    for pattern, reason in ZERO_VERBATIM:
        assert any(re.search(pattern, text, re.IGNORECASE) for text in texts), (pattern, reason)


@pytest.mark.parametrize(
    "line",
    [
        "# Step 3 \u2014 Chemical Structure",
        "## Step 1 \u2014 BGC Mining Tools",
        "  1. **Step 1: BGC Mining** (`#/bgc-mining`, also `#/dashboard`): Population metrics",
        "| Step 5 \u00b7 Bioactivity & Properties | Predicts properties |",
        "# Step 4 \u2014 Chemical Classification (NPClassifier, ClassyFire)",
        "the BGC page's \"Step 2: BGC Annotate\" tab, and Step 3/5 \u2014 Chemical Structure in the terminal",
    ],
)
def test_the_doc_scan_leaves_a_steps_own_label(line: str) -> None:
    assert not STEP_NUMBER.search(STEP_LABEL.sub("", line)), line


@pytest.mark.parametrize(
    "line",
    [
        "Step 1's parser reads the layout",
        "the reports of Steps 4 and 5",
        "# Step 3 \u2014 BGC Mining",  # a label carries its own step's title
        "Step 2: Chemical Structure",
        "It runs in Step 2 only.",
        "Chemical Structure (Step 3) starts after BGC Mining",
        "so Step 4 (and Step 5) wait for BGC Annotate",
    ],
)
def test_the_doc_scan_sees_a_number_that_is_not_a_label(line: str) -> None:
    assert STEP_NUMBER.search(STEP_LABEL.sub("", line)), line


def test_a_planted_old_number_in_a_doc_is_found_and_labels_kept_text_and_history_are_not(tmp_path: Path, monkeypatch) -> None:
    """The mutant: a planted "Step 1's output" in a doc, a README and a script is found; a guide's title, a tab label, a kept fragment, a kept
    history row and the three skipped trees are not."""
    monkeypatch.setitem(globals(), "REPO_ROOT", tmp_path)
    doc = tmp_path / "docs" / "toy.md"
    doc.parent.mkdir(parents=True)
    doc.write_text(
        "# Step 3 \u2014 Chemical Structure\n"
        "BGC Mining feeds the next step and Step 1's output is read.\n"
        "The tab `Step 4: Chemical Classification` lists them.\n"
        "A wrong label: Step 4 \u2014 BGC Mining.\n"
        "Steps 4 and 5 wait for the join.\n",
        encoding="utf-8",
    )
    readme = tmp_path / "README.md"
    readme.write_text("| **Step 1 \u2014 BGC Mining** | Detect |\nthe Step 5 table\n", encoding="utf-8")
    script = tmp_path / "scripts" / "toy.sh"
    script.parent.mkdir()
    script.write_text("echo 'Deep-PK needs Step 5'\n", encoding="utf-8")
    claude = tmp_path / "CLAUDE.md"
    claude.write_text('names a step by its function ("Step 2" is BGC Annotate, never the structure step), then Step 4 says it.\nStep 3 alone.\n', encoding="utf-8")
    routing = tmp_path / "docs" / "chemical_structure_routing.md"
    routing.write_text(
        '| E1 | Line 7: structure prediction "is Step 3 in current orchestration" | history |\n'
        "four steps (structure prediction was Step 2), and Step 3 is wrong here.\n",
        encoding="utf-8",
    )
    skipped = [tmp_path / "docs" / "remediation" / "T1.md", tmp_path / "docs" / "pipeline_five_steps.md", tmp_path / "docs" / "bgc_annotate.md"]
    skipped[0].parent.mkdir()
    for path in skipped:
        path.write_text("Step 2 reads Step 1's output.\n", encoding="utf-8")
    files = _doc_files()
    assert sorted(path.relative_to(tmp_path).as_posix() for path in files) == [
        "CLAUDE.md",
        "README.md",
        "docs/chemical_structure_routing.md",
        "docs/toy.md",
        "scripts/toy.sh",
    ]
    assert sorted(doc_number_findings(files)) == [
        "CLAUDE.md:1: names a step by its function (\"Step 2\" is BGC Annotate, never the structure step), then Step 4 says it.",
        "CLAUDE.md:2: Step 3 alone.",
        "README.md:2: the Step 5 table",
        "docs/chemical_structure_routing.md:2: four steps (structure prediction was Step 2), and Step 3 is wrong here.",
        "docs/toy.md:2: BGC Mining feeds the next step and Step 1's output is read.",
        "docs/toy.md:4: A wrong label: Step 4 \u2014 BGC Mining.",
        "docs/toy.md:5: Steps 4 and 5 wait for the join.",
        "scripts/toy.sh:1: echo 'Deep-PK needs Step 5'",
    ]


def test_every_doc_kept_entry_still_matches_a_line() -> None:
    """A kept line or fragment whose text is gone from its file is a stale entry: drop it (the list shrinks, never rots)."""
    for entries in (DOC_KEPT_LINES, DOC_KEPT_FRAGMENTS):
        for rel, items in entries.items():
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            for needle, reason in items:
                assert needle in text, (rel, reason)
                assert STEP_NUMBER.search(next(line for line in text.splitlines() if needle in line)), (rel, needle, "the entry no longer hides a step number")
