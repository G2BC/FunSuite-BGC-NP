# T368 · BGC Annotate: its results reach every output (the JSON, the exports, the web pages and dashboards, the ZIP)

**Status:** done (t368-bgc-annotate-results-reach-every-output, the docs commit, the last of five commits, nothing split; `pytest -m "not integration"` 5628 passed (base 5576), ruff 0, snakefmt clean, `snakemake -n` on the integration config plans `merged_dataset`, `npm test` 1449 passed (18 skipped for want of a local results tree, as on the base), build ok; a real Snakemake dry run shows a rewrite of consolidated/ plans four rules again and a rewrite of merged/ none; the CLI's file and the Snakemake rule's file (run for real) are byte-identical; a real ZIP download holds the merged dataset and the exports; 152 views rendered in headless Chrome, both themes, 1280/390/320 px, plus the GCF drawer and the exports section with real keys; not verified: a real full web job (its merge is tested with faked steps), a BGC Annotate re-run, the rule under `--use-conda`, a screen reader)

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

## Plan (written before building)

| Output | Plan | Built |
| --- | --- | --- |
| JSON, CLI | `funsuite merge-reports <sample>`: the merge `GET /api/results` makes, written once after the steps to a file beside `consolidated/` | part a |
| JSON, Snakemake | rule `merged_dataset`, last rule of a sample, waits for the report of each step the run makes, runs the command | part a |
| JSON, web job | the job's final write goes to the same file through the same function; `consolidated/` is no longer rewritten | part a |
| TSV, GFF3, GenBank | board decision 51: `bgc_annotate/exports/` are the annotated copies; make them visible (docs, web downloads, ZIP) | parts b, d, e |
| Web pages and dashboards | the dashboard (BGC Mining page), the BGC Explorer, the GCF drawer, the Chemical Classification and Bioactivity & Properties tables, through `annotationRecord.ts` | part c |
| ZIP | archives the tree: check it holds the merged dataset and the exports | part d |

## Outcome

**Done, nothing split.** Five commits on `t368-bgc-annotate-results-reach-every-output` (stacked on `t351-web-bgc-annotate-step-page`): part a (the JSON), part b (the exports as downloads), part c (the pages), part d (the ZIP) and part e (docs). No card was split off.

**Part a: the rule's answer is "a merged file beside it", measured.** A real Snakemake dry run (9.27, default rerun triggers) on a five-step NC_007199.1 tree: after rewriting `consolidated/fungi_bgc_consolidated.json` in place it plans `bgc_annotate`, `chemical_structure`, `chemical_classification`, `bioactivity_properties` and the merge ("updated input files"); after rewriting `merged/fungi_bgc_merged.json` (or running the rule again) it plans nothing (`smk-demo.sh`, scratchpad `T368/`). So the same file cannot be written back.
- `merged/fungi_bgc_merged.json` is BGC Mining's report with every step's results merged in, exactly what `GET /api/results` serves (a BGC's `context_rows` left out, T350). One function writes it, `write_merged_dataset` (`server/pipeline_runner.py`, replacing `enrich_consolidated_json`): `funsuite merge-reports <sample dir or consolidated json> [-o file]` (no tool runs; exit 2 for a missing, unreadable or pre-five-step input, before a log is made; exit 1 when a report exists and cannot be merged, an earlier merged file staying), the Snakemake rule `merged_dataset` (`workflow/rules/merged_dataset.smk`, `run_merged_dataset.py`, a target of every sample, no config key, no threads) and the web job.
- **What the web job's `enrich_consolidated_json` became, and why.** It is gone: the job's final write goes to `merged/fungi_bgc_merged.json` and `consolidated/` is not rewritten (before, the job rewrote it in place at its end). The three paths could only give "the same file" if the job writes the file the other two write, and writing back into `consolidated/` is exactly what the measurement above rules out (and what decision 51 keeps: `consolidated/` stays as BGC Mining wrote it). The job's `results_path` is the merged file, its log says `Merged dataset at ...`, a failed write is `the merged dataset could not be saved to ...`, the Progress banner says "merged dataset". **Not changed:** the web job still writes its own `metadata.parameters` (decision 21) into the consolidated report right after BGC Mining and before the steps start (`record_job_parameters`), which the CLI and Snakemake do not write; so a web job's merged file differs from the other two exactly by that record, from a different input, never from the function.
- **Same file for the same inputs, verified:** the CLI's file and the Snakemake rule's file on clones of one NC_007199.1 tree are byte-identical (`cmp`); a web job's tree merged again by `funsuite merge-reports -o` gives the job's bytes (`test_a_jobs_merged_dataset_is_the_file_the_command_writes_for_the_same_tree`, with the job's steps faked as in the other runner tests); a second run writes the same bytes.

**Part b: the exports, made visible in three places.** (1) named in the README, `docs/bgc_annotate.md` §2.1, the data dictionary (§8.K, §8.N), `docs/pipeline_five_steps.md` §5 and CLAUDE.md; (2) offered by `GET /api/results/annotation-exports` (`server/annotation_exports.py`, `AnnotationExports` in `models.py`, `bgc.ts`, dictionary §8.N, `dataIngestion.test.mjs`): the listing of `bgc_annotate/exports/`, and with `file=` one export as an attachment, an allow-listed name (the three flat files, `clusters/<id>.gbk`, `exports.zip` built from the listing), a regular file whose real path is inside the exports directory (a link out is not listed, not archived, a 403 by name), the results family's checks first (plain sample name 400, exact directory 404, five-step layout 409), no CORS header, the Host guard, nothing written. The BGC Annotate page has a section with each file, the GenBank files behind a button and the ZIP; a cluster's tab has its own GenBank link. (3) the ZIP carries them (part d). No summary column was added to `consolidated/`.

**Part c: the pages.** `annotationRecord.ts` gained `annotationCell` (a cluster in one cell) and `annotationSample` (the sample added up), built on `bgcAnnotation` / `annotationOverview`. The dashboard has a BGC Annotate card and a column in its top hits; the BGC Explorer, the Chemical Classification table and the Bioactivity & Properties table have the column; the GCF details drawer has a row. A cluster with no summary or from a run with no annotator says "Not computed" and why in a few words and draws no role or count; the integrity share is printed only when every cluster's parts add up. `frontendGuidelines.test.mjs` pins all of it with mutants (annotationExports 25, cells and totals 23, pages and the section about 45 each); `annotationRecord.test.mjs` and `annotationExports.test.mjs` hold the oracles.

**Part d: the ZIP.** No code change: `zip_results_tree` archives the tree. A real download from `funsuite view` of the NC_007199.1 tree (181 entries) holds `merged/fungi_bgc_merged.json` (equal to the CLI file), the twelve exports and `consolidated/fungi_bgc_consolidated.json` byte for byte as BGC Mining wrote it (annotation null); a test pins it.

**Verified:** see the Status line. **Not verified:** a real full web job (hours of InterProScan and the other tools: the job's merge was exercised with its steps faked); BGC Annotate was not re-run (its code is untouched; the trees come from earlier cached runs); the Snakemake rule was run for real without `--use-conda` (the worktree's code through a `funsuite` shim, `--no-hooks` so the full tools lists did not need their tools) and with its `conda: "funsuite-bgc-np"` named env unexercised; the pages were rendered in headless Chrome 155 on NC_007199.1 (every default annotator and the three later steps), its no-annotator run and NC_007198.1, 1280 / 390 / 320 px, light and dark (152 views, 0 sideways page scroll, 0 text under 12.3 px, 0 targets under 24 px, 0 contrast failures in the new elements, 0 console errors), the GCF drawer on a sample with families, the exports section with real keys (Enter on the GenBank button, a refusal and its "Ask the server again" button, which gives the focus to the section), each link fetched; no automated contrast tool beyond that sweep, and no screen reader.
