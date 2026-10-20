# T269 · Annotation: ingest CoreFinder, BiG-SCAPE, MIBiG hits, FunBGCeX and starfish captains

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 2 · effort S · depends on: T265 · spec: `docs/bgc_annotate.md` (written by T262) §3, §4, §7

**Order.** After T265.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **36 (D7)** decision 7 holds for annotation: one genome per sample; starfish only `find` + `classify`; element boundaries, cargo, naves and haplotypes are out of scope and never approximated; no delimiting via Starbase/FungAGE; the report models only `nearest_captain`.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Step 1 already produces per-gene and per-BGC context that Step 2 reconciliation needs: CoreFinder gene roles and product class (post-consolidation, `corefinder_annotation` rule; the 127-CDS cap enforced by `corefinder.MAX_CDS_PER_INPUT`), BiG-SCAPE families (`bigscape_clustering`), the MIBiG KnownClusterBlast top hit (`mibig_blast`), FunBGCeX's similar BGC (T134) and starfish candidate captains with `nearest_captain` (decisions 7 and 36). BGC-MAC stays in Chemical Classification (Step 4); Step 2 does not read Steps 3–5.

## Task card

**T269 · Turn existing Step 1 context into Step 2 evidence, captain-only for starfish** — S · spec `docs/bgc_annotate.md` (written by T262) §3, §4, §7 —

Files: `src/funsuite_bgc_np/bgc_annotate/context_ingest.py` (new; reads the consolidated report, never the raw tool outputs again), `src/funsuite_bgc_np/annotation_vocab.yaml`, `tests/test_annotation_context.py`, `docs/bgc_annotate.md` (§ context).

Do:
0. Rows: `corefinder_gene_role` (gene; ML, E4; `biosynthetic` is an independent core vote), `corefinder_product_class` (BGC), `gcf_membership` and `mibig_family_link` (BGC), `mibig_similarity` and `funbgcs_similar_bgc` (BGC, names only), `starship_captain` (gene: the candidate captain gene and its family; decision 36: nothing about elements, cargo or position inside an element).
1. Every row keeps the Step 1 `method` of its source.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_annotation_context.py -q
```

Done when: Step 1 context reaches Step 2 as evidence without re-running a tool, starfish rows are captain-only, and a sample without one of these sources (for example starfish not enabled) ingests what exists and records what was absent.

Commit: `feat(annotation): ingest CoreFinder, BiG-SCAPE, MIBiG, FunBGCeX and captain context as Step 2 evidence`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
