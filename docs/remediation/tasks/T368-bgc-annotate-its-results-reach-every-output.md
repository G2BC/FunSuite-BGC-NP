# T368 · BGC Annotate: its results reach every output (the JSON, the exports, the web pages and dashboards, the ZIP)

**Status:** in-progress (t368-bgc-annotate-results-reach-every-output)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort L (the implementing agent may split it into new cards, with ids the orchestrator reserves) ·
depends on: T350 and T352 (decided B, decision 42: what the web dataset holds), T351 (the step page, if it has not run) ·
spec: decisions 30, 31 and 42 (C223), `docs/bgc_annotate.md` §2.1, §2.2, §2.5, `docs/data_dictionary.md` §8.K,
`docs/pipeline_five_steps.md` §5

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `.claude/rules/backend.md`, `.claude/rules/frontend.md`,
the spec sections named above and the files listed under **Files**.

## Why this card exists (the user, 2026-10-21, decision 42)

The decision sheet of 2026-10-21 asked the user to confirm, as built (T263, T280, PR #223): "Summaries reach the merged dataset,
not the consolidated JSON. BGC Annotate never rewrites consolidated/fungi_bgc_consolidated.json; its blocks join the dataset the
web reads." The user chose **"Change it"**, with the note:

> "BGC annotate results should be incorporated in all upstream outputs (eg: web interface, json, dashboards and zip download)"

Decision 31 put "a summary block per gene and per BGC ... in the consolidated report"; T263 and T280 built it as a merge into the
dataset the web reads, so that BGC Annotate, which runs beside Chemical Structure (decision 30), never rewrites a file Chemical
Structure reads. On the same sheet the user kept Chemical Classification and Bioactivity & Properties on their inputs (T349,
option A): this card makes no step read BGC Annotate; it makes its results appear wherever the pipeline's results are written or
shown.

## What each output carries today (`origin/main` `5769ba7`)

| Output | BGC Annotate's results in it today |
| --- | --- |
| `consolidated/fungi_bgc_consolidated.json` | Only after a **web job**: at its end, once both branches ended, `enrich_consolidated_json` (`server/pipeline_runner.py`) writes the merged dataset back into the file (`merge_step_reports` → `attach_bgc_annotation`: each `BgcAnnotationSummary` becomes a BGC's `annotation`, each `GeneAnnotation` its gene's). `funsuite bgc-annotate` and the Snakemake rule `bgc_annotate` never write it, and `GET /api/results` merges in memory and writes nothing (T151). The JSON of a CLI or Snakemake tree holds no summary. |
| `consolidated/fungi_bgc_consolidated.tsv`, `.gff3`, `.gbk`, `clusters/<bgc>.gbk` | None: the consolidation writes them in BGC Mining and nothing rewrites them. Their annotated copies are written by BGC Annotate on every run into `bgc_annotate/exports/` (`write_annotation_exports`, `bgc_annotate/export.py`): `fungi_bgc_annotated.tsv` (the BGC table plus `BGC_ANNOTATION_EXPORT_FIELDS`), `fungi_bgc_annotated.gff3` (each gene's summary on its `CDS` line), `fungi_bgc_annotated_genes.tsv` (`ANNOTATION_FEATURE_COLUMNS`) and `clusters/<consolidated_id>.gbk` (`genome_io.export_annotated_bgc_genbanks`). The BGC-level evidence rows (`context_rows`) are in no export (`evidence/<annotator>.bgc.tsv`). |
| The Chemical Structure, Chemical Classification and Bioactivity & Properties reports | None, by decision (decision 30; T349, option A). |
| Web: the BGC page | The "Step 2: BGC Annotate" tab (`components/annotation/BgcAnnotationPanel.tsx`), the gene table's BGC Annotate columns (`components/inspector/GeneFeatureTable.tsx`) and the track's "Colour by" (`utils/geneColour.ts`), all T281. The gene panel's chip, the MIBiG Synteny tab (`components/inspector/SyntenyTab.tsx`) and the track's BGC Mining colouring show the BGC Mining role (T353; card T371 for C353). |
| Web: the other pages | None: no other page imports the one reader, `utils/annotationRecord.ts` (searched): the BGC Mining step page and dashboard (`pages/DashboardPage.tsx`), the BGC Explorer (`pages/ExplorerPage.tsx`), the GCF network (`pages/NetworkPage.tsx`) and the chemical step pages (`pages/DiscoveryPage.tsx`). BGC Annotate has no step page and no tab in the navigation strip (card T351). |
| The results ZIP (`GET /api/results/download`) | `zip_results_tree` (`server/app.py`) archives every file of `results/<sample>/`, so `bgc_annotate/` (the report, `evidence/`, `tables/`, `exports/`, `raw/`) is in it already; its `consolidated/fungi_bgc_consolidated.json` holds the summaries only when a web job wrote it (first row). A tree from before the five steps is refused (409), as decision 42 keeps (ZIP, option A). |

Sizes measured by T280 on Af293 chromosome 6 (9 BGCs, 177 genes; card T350): the dataset 327,019 bytes without BGC Annotate's
report and 1,782,018 with it, of which `context_rows` 1,241,607. T350 (decided B) takes `context_rows` out of the dataset and
serves them per BGC.

## Task card

Files (verify them, then split if needed): `src/funsuite_bgc_np/server/pipeline_runner.py` (`merge_step_reports`,
`attach_bgc_annotation`, `load_merged_dataset`, `enrich_consolidated_json`), `src/funsuite_bgc_np/bgc_annotate/export.py`
(`write_annotation_exports`), `src/funsuite_bgc_np/consolidation/etl.py` (`write_consolidated_tsv`, `write_consolidated_gff3`),
`src/funsuite_bgc_np/consolidation/genome_io.py`, `src/funsuite_bgc_np/cli.py` (`funsuite bgc-annotate`),
`workflow/rules/bgc_annotate.smk`, `workflow/Snakefile`, `src/funsuite_bgc_np/server/app.py` (`zip_results_tree`),
`web/src/pages/DashboardPage.tsx`, `web/src/pages/ExplorerPage.tsx`, `web/src/pages/NetworkPage.tsx`,
`web/src/pages/DiscoveryPage.tsx`, `web/src/utils/annotationRecord.ts`, `web/src/tests/frontendGuidelines.test.mjs`, docs
(`docs/bgc_annotate.md` §2, `docs/data_dictionary.md` §8.K, `docs/pipeline_five_steps.md` §5, `README.md`).

Do:
1. **Write down the plan per output before building**, and check it against these constraints:
   - the Snakemake rules `chemical_structure` and `bgc_annotate` take `consolidated/fungi_bgc_consolidated.json` as an input,
     so a rule that rewrites it would make Snakemake rerun them, and Chemical Structure reads it while BGC Annotate runs
     (decision 30): on the CLI and Snakemake paths the JSON needs a write after both branches end, as the web job's, into the
     same file only if that triggers no rule again, else into a merged file beside it; the three paths (CLI, Snakemake, web)
     give the same file for the same inputs;
   - the consolidation's TSV, GFF3 and GenBank are BGC Mining's outputs and BGC Annotate's inputs; the annotated copies in
     `bgc_annotate/exports/` are already those exports with the summaries. Say whether the note's "all upstream outputs" is
     met by them (named in the README, offered by the web, in the ZIP) or needs the summary columns in the consolidated
     files themselves; if neither reading is clearly the user's, stop and report (`blocked`), do not guess;
   - the evidence rows stay in `evidence/` (decision 31) and the web gets `context_rows` and a gene's rows per BGC through
     T350's and T352's endpoints.
2. **Proposed order** (one commit each, or a card each if the work outgrows this one):
   a. the JSON on the CLI and Snakemake paths, after T350 and T352 settle what the dataset holds;
   b. the exports, as step 1 settled;
   c. the web: the dashboard and BGC Mining step page and the BGC Explorer (a per-BGC BGC Annotate summary through
      `utils/annotationRecord.ts`, the one reader), the GCF network and the chemical step pages where they list BGCs, and T351's
      step page if it has not run; the not-computed states worded as T281 words them; every AGENTS.md rule (dual theme,
      3:1 / 4.5:1, the 12.33 px floor, 390 / 320 px with no sideways scroll, keyboard and focus) and
      `frontendGuidelines.test.mjs` extended;
   d. the ZIP: a real download of a CLI tree and of a web job's tree shows the archive holds what a and b write (no code change
      expected: it archives the tree);
   e. docs: where the summaries are (`docs/bgc_annotate.md` §2.1, §2.2, §2.5), `docs/data_dictionary.md` §8.K,
      `docs/pipeline_five_steps.md` §5, `README.md`.
3. A field added to the consolidated report goes in `consolidation/models.py` → `web/src/types/bgc.ts` →
   `docs/data_dictionary.md` → `web/src/tests/dataIngestion.test.mjs` together.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite bgc-annotate <copy of an annotated results/NC_007199.1 tree> --cpus 10
```

plus a CLI tree, a Snakemake tree and a web job's tree of the same sample compared output by output, and a headless-Chrome render
of every page changed at 1280 / 390 / 320 px, light and dark.

Commit: `feat(annotation): BGC Annotate's results reach every output` (one per part if split)

## Decided

**Board decision 51 (the user, 2026-10-22, recorded on the board branch, not in this stack).** The TSV, GFF3 and GenBank question this
card asked ("is the note's 'all upstream outputs' met by the annotated copies, or does it need the summary columns in the consolidated
files themselves?") is answered:

- For the consolidated TSV, GFF3 and GenBank, the annotated copies BGC Annotate already writes in `bgc_annotate/exports/` (T280) ARE the
  outputs the user's note asks for.
- `consolidated/` stays as BGC Mining wrote it, because it is an input of Chemical Structure and BGC Annotate.
- Part b is therefore: make those copies visible, in three places: named in the README and the docs; offered as downloads by the web
  pages, through an existing or a minimal endpoint that keeps every server rule of `CLAUDE.md` "Gotchas" (allow-list, `resolve()` inside
  the sample's tree, no CORS, the Host/Origin guard); and present in the ZIP.
- No summary column is added to the files in `consolidated/`.

Part a (the JSON on the CLI and Snakemake paths) keeps the card's own rule: rewrite the same file only if that triggers no Snakemake rule
again (tested with a real Snakemake dry run after the write); otherwise write a merged file beside it. The three paths (CLI, Snakemake,
web) give the same file for the same inputs; if that forces the web job's own `enrich_consolidated_json` to change, the Outcome says
exactly how and why.

## Outcome

(empty until the card is run)
