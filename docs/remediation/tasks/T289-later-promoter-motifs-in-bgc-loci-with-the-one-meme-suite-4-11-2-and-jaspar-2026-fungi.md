# T289 · LATER: promoter motifs in BGC loci with the one MEME Suite (4.11.2) and JASPAR 2026 fungi

**Status:** todo (later: opens only on the user's go)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), later · effort M · depends on: T257, T276 · spec: `docs/bgc_annotate.md` (written by T262) §8–9

**Order.** Later card; not on the default path. Opt-in (decision 15) unless the user decides otherwise.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **35 (D6)** antiSMASH runs all 13 analysis toggles of 8.0.4 with `--hmmdetection-strictness relaxed` (old profiles stay selectable); CASSIS runs once per anchor gene (antiSMASH `--cassis` for antiSMASH core genes, `cassis.pl` only for other anchors; standalone CASSIS opt-in); SMIPS runs once; one MEME Suite (4.11.2).
- **36 (D7)** decision 7 holds for annotation: one genome per sample; starfish only `find` + `classify`; element boundaries, cargo, naves and haplotypes are out of scope and never approximated; no delimiting via Starbase/FungAGE; the report models only `nearest_captain`.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Decision 35 keeps one MEME Suite, 4.11.2. It has MEME, DREME, Tomtom and FIMO but not STREME (MEME ≥ 5.3); the pack's plan used STREME. JASPAR 2026 (11th release) CORE fungi has 193 profiles (CC BY 4.0). antiSMASH `--tfbs` scans bacterial PWMs only; it is never fungal TF evidence.

## Task card

**T289 · Find shared promoter motifs in TF-containing loci with MEME 4.11.2 and match them to JASPAR fungi** — M · spec `docs/bgc_annotate.md` (written by T262) §8–9 —

Files: `src/funsuite_bgc_np/bgc_annotate/promoter_motifs.py`, setup (JASPAR 2026 CORE fungi in MEME format, sha256; curated SM-regulator motifs with citations, e.g. AflR `TCG(N5)CGA`), `tests/test_annotation_motifs.py`, `docs/bgc_annotate.md` (§ motifs).

Do:
0. Use MEME/DREME 4.11.2 from `FUNSUITE_MEME_DIR`; if the user wants STREME, that is a second MEME install and needs a decision amending 35 (ASK).
1. Loci with a TF (T276); upstream regions ≤ 1,000 bp or to the neighbour gene; background = genome intergenic regions (cached). Level E4; cross-copy support is unavailable under decision 36.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
```

Done when: motif rows come from the one MEME install with JASPAR fungi matches, and a planted motif is recovered in a synthetic locus.

Commit: `feat(annotation): add promoter motifs in BGC loci with MEME 4.11.2 and JASPAR fungi`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.

## Board review (2026-11-04)

Parked (the user's go). The STREME question (an amendment of decision 35) is still open.
