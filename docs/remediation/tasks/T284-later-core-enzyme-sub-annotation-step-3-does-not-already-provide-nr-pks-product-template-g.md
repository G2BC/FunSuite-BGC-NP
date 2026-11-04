# T284 · LATER: core-enzyme sub-annotation Step 3 does not already provide (NR-PKS product-template groups, terpene synthase class)

**Status:** closed (board review of 2026-11-04, decision 77: the terpene half is the antiSMASH harvest's (T267); NR-PKS product-template groups would have no reader)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), later · effort M · depends on: T267, T270 · spec: `docs/bgc_annotate.md` (written by T262) §8–9

**Order.** Later card; not on the default path. Opt-in (decision 15) unless the user decides otherwise.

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

Step 3 already records PKS/NRPS domain architecture, modules, KS subtype, iterative-PKS evidence and A-domain calls from antiSMASH, Stachelhaus-NN, MASPR and PARAS (T204, T227, T232, T243). Only what it lacks belongs here.

## Task card

**T284 · Add NR-PKS PT groups and terpene class where Step 3 has none** — M · spec `docs/bgc_annotate.md` (written by T262) §8–9 —

Files: `src/funsuite_bgc_np/bgc_annotate/core_subtype.py`, `src/funsuite_bgc_np/resources/pt_reference/` (Li, Xu & Tang 2010 PT reference set from its supplementary data, accessions recorded; skip and document if unobtainable), `tests/test_annotation_core_subtype.py`.

Do:
0. First list what Step 3's report already holds per core enzyme; do not duplicate it.
1. PT group by identity to the labelled reference set (config threshold) else `unassigned`; terpene class from the nearest E1 reference (T270) plus antiSMASH's terpene module (T267); below 0.40 identity `unassigned`.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
```

Done when: only sub-annotations absent from Step 3 are added, with references recorded.

Commit: `feat(annotation): add NR-PKS product-template groups and terpene classes`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
