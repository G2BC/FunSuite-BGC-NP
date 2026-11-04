# T288 · LATER: self-resistance targets with FunARTS

**Status:** superseded (decision 79, 2026-11-04: T689 decided not to wrap FunARTS. Its known-resistance criterion is bacterial Resfams, which antiSMASH 8 already runs, its image is 6.57 GB amd64-only with an antiSMASH 6.1.1 pin, and its bundle has no versioned URL; the useful criterion, the duplicated core gene, is built natively by T691 and T692, and P6 no longer names FunARTS)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), later · effort M · depends on: T265 · spec: `docs/bgc_annotate.md` (written by T262) §8–9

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

FunARTS (Nucleic Acids Res 2023) finds duplicated or BGC-proximal essential genes. It ships as a Docker image, while decision 18 dropped container routes for other tools; the user decides the runtime before this card opens.

## Task card

**T288 · Wrap FunARTS per genome and map its hits onto locus tags** — M · spec `docs/bgc_annotate.md` (written by T262) §8–9 —

Files: FunARTS runtime (container or env, user's decision), `src/funsuite_bgc_np/bgc_annotate/funarts.py`, setup (image digest or env; reference data), adapter + factory, `tests/test_annotation_funarts.py`.

**Split.** (a) env, `funsuite setup` assets with pinned sha256, licence record and a standalone `funsuite <tool>` command (the T232 pattern); (b) the Step 2 annotator, adapter, factory entry and web runner (the T243 pattern).

Do:
0. One run per genome; hits mapped to locus tags by coordinates; FunARTS's own BGC ids kept beside the consolidated ids, never changing them.
1. `resistance_candidate` with criteria met (duplication, proximity, phylogeny); level E3; resistance targets also go to the Step 5 reader.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
```

Done when: FunARTS runs from setup-installed assets, its hits are mapped to locus tags, and the runtime decision is recorded.

Commit: `feat(annotation): add self-resistance targets from FunARTS`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
