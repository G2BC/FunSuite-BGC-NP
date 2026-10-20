# T271 · Annotation: orthology, KEGG, COG, GO and EC with the latest eggNOG-mapper and eggNOG database

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort L · depends on: T265, T264 · spec: `docs/bgc_annotate.md` (written by T262) §3–5, §8–9

**Order.** After T265 and T264 (fixtures); independent of the other annotator cards.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **33 (D4)** the latest eggNOG-mapper and eggNOG database (today v3 pre-release with eggNOG 7), pinned with checksums when the card runs.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Decision 33: the latest eggNOG-mapper and database. On 2026-10-19 that is eggNOG-mapper v3 (pre-release; the public portal shows `v3.0.0-beta6`, eggNOG 7 built 2026-01-14). Upstream's README says v3 "has not been officially released" and points production users to `eggnog-mapper==2.1.15` (eggNOG 5); v3 works only with eggNOG 7; users have reported HTTP 404 from the v7 database downloader (issue #604). v3 transfers only manually curated terms and uses a per-query taxonomic ceiling (`--tax_scope auto`).

## Task card

**T271 · Wrap the latest eggNOG-mapper v3 with eggNOG 7, pinned and verified at setup** — L · spec `docs/bgc_annotate.md` (written by T262) §3–5, §8–9 —

Files: `workflow/envs/eggnog.yaml` (new, pinned tag), `src/funsuite_bgc_np/bgc_annotate/eggnog.py` (new), `setup_envs.py`/`setup_tools.py` (env, `SetupStep("eggnog")` downloading the eggNOG 7 data with v3's own downloader into `third_party/eggnog`, sha256 recorded), `tool_assets.py` (`FUNSUITE_EGGNOG_DIR`), `workflow/scripts/adapters/eggnog.py` + `factory.py`, `src/funsuite_bgc_np/cli.py`, `tests/test_annotation_eggnog.py`, `docs/third_party_licenses.md` (AGPL-3.0), `CLAUDE.md`/`README.md` rows.

**Split.** (a) env, `funsuite setup` assets with pinned sha256, licence record and a standalone `funsuite <tool>` command (the T232 pattern); (b) the Step 2 annotator, adapter, factory entry and web runner (the T243 pattern).

Do:
0. Resolve the newest v3 tag on the day the card runs; pin it and the database build; record both in the Outcome. Every flag from the pinned `USAGE.md`/`--help`; no v2 flag assumed.
1. Measure: database size, setup time, the downloader's behaviour (the reported 404), runtime and memory on the four host samples' locus proteins.
2. Rows: orthologous groups per level (narrowest flagged primary), `kegg_ko`, `cog_category`, `go_term`, `ec_number` (source eggNOG); ignore its CAZy and Pfam columns (T272, T268 own them). Level E3.
3. If the pinned beta fails on the host samples, stop and ASK: keep v3 with a fix, or use 2.1.15 (decision 33 is the user's).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite eggnog "$COPY/NC_007199.1" --log-dir "$(mktemp -d)"
```

Done when: eggNOG-mapper v3 with eggNOG 7 runs offline from setup-installed data with pinned versions, rows follow the spec, and the measurements are in the Outcome.

Commit: `feat(annotation): wrap the latest eggNOG-mapper v3 with eggNOG 7`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
