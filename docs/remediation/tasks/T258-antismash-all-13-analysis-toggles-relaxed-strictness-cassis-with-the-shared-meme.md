# T258 · antiSMASH: all 13 analysis toggles, relaxed strictness, CASSIS with the shared MEME

**Status:** todo

**Feature:** Step 1: one run per tool

Step 1: one run per tool, phase 2 · effort L · depends on: T257 · spec: `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35

**Order.** After T257; T259 and T260 follow. Region borders change here, so Steps 3–5 baselines are re-taken in this card.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **35 (D6)** antiSMASH runs all 13 analysis toggles of 8.0.4 with `--hmmdetection-strictness relaxed` (old profiles stay selectable); CASSIS runs once per anchor gene (antiSMASH `--cassis` for antiSMASH core genes, `cassis.pl` only for other anchors; standalone CASSIS opt-in); SMIPS runs once; one MEME Suite (4.11.2).
- **Answer of 2026-10-19 (decision 39).** Step 4 below is answered in advance: differences that come from the 13 toggles, CASSIS widening a region or the shared MEME 4.11.2 are accepted; list them in the Outcome and stop only if a region or a BGC is lost.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

`mining.py` builds the antiSMASH command from profile `comprehensive` (default): `--clusterhmmer` *or* `--fullhmmer`, `--asf`, `--cb-knownclusters`, `--cb-subclusters`, `--cb-general`, `--pfam2go`, `--smcog-trees`, `--tigrfam`, `--cc-mibig` (L482–585). antiSMASH 8.0.4 has 13 analysis toggles (source: `cc-mibig`, `cb-general`, `cb-knownclusters`, `cb-subclusters`, `asf`, `cassis`, `pfam2go`, `smcog-trees`, `tfbs`, `clusterhmmer`, `fullhmmer`, `rre`, `tigrfam`); the missing ones are `--cassis`, `--rre`, `--tfbs` (and having both HMMer modes). Strictness is not passed (antiSMASH's default is `relaxed`). `funsuite setup --check-only` and the pre-flight never run `antismash --check-prereqs` (CLAUDE.md, it can rebuild derived files). antiSMASH accepts `--executable-paths` (`antismash/config/args.py` L608).

## Task card

**T258 · Run antiSMASH with all 13 toggles and explicit relaxed strictness; take MEME from the shared env** — L · spec `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35 —

Files: `src/funsuite_bgc_np/mining.py` (new profile `full`, the default: all 13 toggles, `--hmmdetection-strictness relaxed`, `--executable-paths meme=<FUNSUITE_MEME_DIR>/meme,fimo=<…>/fimo`), `src/funsuite_bgc_np/defaults.py` (`TOOL_DEFAULTS["antismash"]["annotation_profile"] = "full"`), `src/funsuite_bgc_np/cli.py`, `config/config.yaml`, `workflow/scripts/adapters/antismash.py`, `setup_tools.py` (`antismash --check-prereqs` with the full option set once at setup, as `mining.setup_antismash` already does), `tests/test_mining.py`, `docs/bgc_mining.md`, `docs/data_dictionary.md` (`metadata.parameters`).

Do:
0. Check T257 merged.
1. Verify every flag against the locked `antismash --help-showall`; check that `--clusterhmmer` and `--fullhmmer` are accepted together (if not, keep `--fullhmmer` and record why).
2. `--profile comprehensive|standard|minimal` stay selectable; `full` is the default for the CLI, Snakemake and the web (decision 21: the web runs the documented default and records it).
3. Regression on the four host samples, base (`comprehensive`) against branch (`full`): regions and borders per record, protoclusters, CASSIS subregions, per-CDS results of the modules both runs have, runtime and peak memory, disk. Then Steps 3–5 on both: count of BGCs, structure routes, classes, bioactivity rows; list every change with its cause (CASSIS-widened borders, relaxed vs previous strictness if any).
4. ASK the user to accept the differences before merging; record the answer here.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite antismash "$COPY/NC_007199.1" --log-dir "$(mktemp -d)"   # the run log shows the 13 toggles and --hmmdetection-strictness relaxed
```

Done when: antiSMASH runs with all 13 toggles, relaxed strictness and the shared MEME on all three execution paths, the regression report is in the Outcome and the user accepted its differences.

Commit: `feat(antismash): run all 13 analysis toggles with relaxed strictness and the shared MEME`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
