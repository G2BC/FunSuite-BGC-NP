# T257 · One MEME Suite for every CASSIS run: MEME 4.11.2

**Status:** todo

**Feature:** Step 1: one run per tool

Step 1: one run per tool, phase 1 · effort M · depends on: T254 · spec: `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35

**Order.** Before T258 (antiSMASH `--cassis` needs it) and T260.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **35 (D6)** antiSMASH runs all 13 analysis toggles of 8.0.4 with `--hmmdetection-strictness relaxed` (old profiles stay selectable); CASSIS runs once per anchor gene (antiSMASH `--cassis` for antiSMASH core genes, `cassis.pl` only for other anchors; standalone CASSIS opt-in); SMIPS runs once; one MEME Suite (4.11.2).
- **Answer of 2026-10-19 (decision 39).** Differences between MEME 4.11.2 and 4.12.0 in `cassis.pl` and ICSBGC borders are accepted in advance; list them in the Outcome and stop only if a region or a BGC is lost.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

antiSMASH 8.0.4's CASSIS pre-requisite check requires MEME **exactly 4.11.2** (`antismash/detection/cassis/__init__.py`: `expected_memesuite_version = (4, 11, 2)`; its own test expects "Incompatible MEME version, expected 4.11.2 but found 5.5.2") and FIMO ≥ 4.11.2; the antiSMASH env has no MEME today. The repository's `funsuite-meme` env (for `cassis.pl`, used by standalone CASSIS and by ICSBGC) pins MEME **4.12.0** with an `icu=58` workaround. `cassis.pl` parses both FIMO header formats: `# motif_id` (4.12) and `#pattern name` (4.11) (`third_party/cassis/cassis.pl` L1528–1537). bioconda builds `meme 4.11.2` for Python 3.11 / Perl 5.32 (build `_9`, libxml2 2.13) on linux-64 and osx-64 (none for osx-arm64; osx-64 runs under Rosetta 2, as the antiSMASH env already does).

## Task card

**T257 · Re-pin the funsuite-meme env to MEME 4.11.2 and make it the only MEME** — M · spec `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35 —

Files: `workflow/envs/meme.yaml` (`meme=4.11.2`, drop the `icu=58` pin if the solve no longer needs it), `src/funsuite_bgc_np/setup_envs.py` / `setup_tools.py` (health: `meme -version` == 4.11.2, `fimo --version` ≥ 4.11.2), `src/funsuite_bgc_np/cassis.py` (the version check), `tests/test_cassis.py`, `tests/test_setup.py`, `CLAUDE.md` (`FUNSUITE_MEME_DIR` row), `docs/third_party_licenses.md`, `docs/bgc_mining.md`.

Do:
0. Solve and build the env in a scratch prefix on osx-64 (Rosetta) and linux-64; record the build string.
1. Real data, base against branch: standalone `funsuite cassis` on the demo anchors and `funsuite icsbgc` on a genome with PF05141 anchors, MEME 4.12.0 against 4.11.2: compare `<anchor>_all_predictions.csv` and the chosen borders. Identical → proceed; different → list every difference and ASK before merging.
2. `FUNSUITE_MEME_DIR` stays the one variable; T258 passes the same `bin/` to antiSMASH.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite setup --check-only --tools cassis    # reports MEME 4.11.2
```

Done when: one MEME (4.11.2) is installed and verified, `cassis.pl` and ICSBGC give the same borders as with 4.12.0 or the user accepted the listed differences.

Commit: `build(meme): pin the one MEME Suite to 4.11.2 so antiSMASH and cassis.pl share it`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
