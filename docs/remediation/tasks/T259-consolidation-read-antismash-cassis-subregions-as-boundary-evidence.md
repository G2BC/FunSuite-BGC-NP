# T259 · Consolidation: read antiSMASH CASSIS subregions as boundary evidence

**Status:** todo

**Feature:** Step 1: one run per tool

Step 1: one run per tool, phase 2 · effort M · depends on: T258 · spec: `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35

**Order.** After T258; before T260.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **35 (D6)** antiSMASH runs all 13 analysis toggles of 8.0.4 with `--hmmdetection-strictness relaxed` (old profiles stay selectable); CASSIS runs once per anchor gene (antiSMASH `--cassis` for antiSMASH core genes, `cassis.pl` only for other anchors; standalone CASSIS opt-in); SMIPS runs once; one MEME Suite (4.11.2).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

With `--cassis`, antiSMASH adds CASSIS subregions to its regions (`antismash/detection/cassis/__init__.py`: `CassisResults.subregions`), which can widen region borders. The consolidation parser `consolidation/parsers/antismash.py` reads regions and protoclusters today; it has never seen a CASSIS subregion. The standalone CASSIS parser writes `cassis_boundaries` and a `CASSIS` evidence record (T33).

## Task card

**T259 · Parse antiSMASH CASSIS subregions into the consolidated BGC's boundary evidence** — M · spec `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35 —

Files: `src/funsuite_bgc_np/consolidation/parsers/antismash.py`, `src/funsuite_bgc_np/consolidation/models.py` (boundary evidence with `method: upstream:antismash-cassis@8.0.4`, the anchor locus tag), `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`, `tests/test_consolidation.py`, a trimmed real fixture under `tests/fixtures/` (≤ 200 KB, its README naming the command).

Do:
0. Check T258 merged; produce a real full-profile antiSMASH output with at least one CASSIS subregion (record the genome and anchor).
1. Read how the JSON and the region GenBank carry the subregion (feature type, qualifiers, the anchor) before writing a parser line.
2. Each subregion becomes boundary evidence on the consolidated BGC it overlaps, with the anchor's locus tag; the same shape as the standalone CASSIS record so later steps read one kind of evidence with two `method`s.
3. Reports written before this card need not load (the user, 2026-10-19).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_consolidation.py -q -k cassis
```

Done when: every antiSMASH CASSIS subregion appears as boundary evidence with its anchor and method, the contract is changed in its four places. Reports written before this card need not load (the user, 2026-10-19).

Commit: `feat(consolidation): read antiSMASH CASSIS subregions as boundary evidence`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
