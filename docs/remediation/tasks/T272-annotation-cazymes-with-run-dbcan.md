# T272 · Annotation: CAZymes with run_dbcan

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort M · depends on: T265, T264 · spec: `docs/bgc_annotate.md` (written by T262) §3–5, §8–9

**Order.** After T265 and T264 (fixtures); independent of the other annotator cards.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Glycosyltransferases, auxiliary-activity oxidoreductases and esterases in BGCs need family and subfamily resolution. Decision 34 removes the CAZy notes read from input files; this card computes them.

## Task card

**T272 · Wrap run_dbcan for family and subfamily CAZyme calls** — M · spec `docs/bgc_annotate.md` (written by T262) §3–5, §8–9 —

Files: `workflow/envs/dbcan.yaml`, `src/funsuite_bgc_np/bgc_annotate/cazy.py`, `setup_tools.py` (env, database via run_dbcan's own database command, release recorded), `tool_assets.py`, adapter + `factory.py`, `cli.py`, `tests/test_annotation_cazy.py`, `docs/third_party_licenses.md`, `CLAUDE.md`/`README.md` rows.

**Split.** (a) env, `funsuite setup` assets with pinned sha256, licence record and a standalone `funsuite <tool>` command (the T232 pattern); (b) the Step 2 annotator, adapter, factory entry and web runner (the T243 pattern).

Do:
0. Latest run_dbcan from `bcb-unl/run_dbcan` (verify the subcommand and flags with `--help` on the pinned version); protein mode; no SignalP/topology options (T275 owns topology); no CGC (genome context, out of scope).
1. `cazy_family` when at least two of its methods agree (config); `cazy_subfamily` from dbCAN-sub with substrate; flag `sm_overlap` for AA1, AA3, AA7. Level E3. CUPP only if an offline licensed standalone exists; otherwise record the decision.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite cazy "$COPY/NC_007199.1" --log-dir "$(mktemp -d)"
```

Done when: run_dbcan runs offline from setup-installed data, family calls follow the agreement rule, and the licence is recorded.

Commit: `feat(annotation): wrap run_dbcan for CAZyme families and subfamilies`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
