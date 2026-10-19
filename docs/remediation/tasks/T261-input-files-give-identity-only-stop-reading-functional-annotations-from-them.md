# T261 · Input files give identity only: stop reading functional annotations from them

**Status:** todo

**Feature:** Step 1: one run per tool

Step 1: one run per tool, phase 1 · effort M · depends on: T254 · spec: `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35

**Order.** Independent of T255–T260; before T281 (the Step 2 web tab takes over the gene table columns).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **34 (D5)** no functional annotation is read from input files any more; every annotation is computed by the pipeline. Input files give identity and gene models only.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

`consolidation/genome_io.py::extract_comprehensive_gene_annotations` (called by `merger.py` L300–321) reads InterPro, Pfam, KEGG, eggNOG, COG, GO, EC, BUSCO, secreted, membrane, MEROPS (`protease`), CAZy and db_xrefs from the input GenBank notes into `GeneFeature`, and `etl.py` writes some of them back to the exports (`EggNog=` in the GFF3). Four of the nine genomes under `data/genomes/` are funannotate-style and carry such notes genome-wide (GCA_001641265.1, GCA_014839625.1, Palbidus_MPD161, Redulis_NMJ514: 17,742–32,020 InterPro qualifiers each); GCF_000219625.1 carries a few (6,373 InterPro, 7 GO); four carry none. The same gene gets annotations or not depending on who annotated the input. Decision 34: identity and gene models only; every annotation is computed by the pipeline.

## Task card

**T261 · Read only identity fields from input files** — M · spec `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35 —

Files: `src/funsuite_bgc_np/consolidation/genome_io.py` (the function keeps locus tag, gene name, product, coordinates, strand, translation; rename it `extract_gene_identity`), `src/funsuite_bgc_np/consolidation/merger.py`, `src/funsuite_bgc_np/consolidation/models.py` (the input-derived annotation fields are removed from `GeneFeature`), `src/funsuite_bgc_np/consolidation/etl.py` (no input-derived columns or GFF3 attributes), `web/src/types/bgc.ts`, `web/src/components/inspector/GeneFeatureTable.tsx`, `web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/context/BgcDataContext.tsx`, `docs/data_dictionary.md` §3, `tests/test_consolidation.py`.

**Split.** If the web part (three components) pushes the card past ten files, split it into a follow-up card merged in the same train.

Do:
0. Remove the input-derived fields from `GeneFeature` (`pfam`, `interpro`, `kegg`, `eggnog`, `cog`, `go_terms`, `ec_numbers`, `busco`, `secreted`, `membrane`, `protease`, `cazyme`, `db_xrefs`) in the four contract places; old reports need not load (the user, 2026-10-19).
1. `product` and `gene` stay: they are identity labels, not computed function (state this in the data dictionary).
2. Web: the gene table and track stop showing those columns (they come back from Step 2 in T281); no placeholder values.
3. Base-against-branch on Rickiella_edulis and Palbidus_MPD161 (annotated inputs) and NC_007199.1 (bare): the annotation fields are empty on the branch; every other field, BGC count, border and tier identical.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_consolidation.py -q
```

Done when: no functional annotation from an input file reaches a report, export or page; identity fields and every other value are identical to the base.

Commit: `refactor(consolidation): take only identity and gene models from input files`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
