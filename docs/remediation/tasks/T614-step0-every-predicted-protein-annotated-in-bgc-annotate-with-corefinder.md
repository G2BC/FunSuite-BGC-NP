# T614 · With Step 0, BGC Annotate annotates every predicted protein, CoreFinder included

**Status:** in progress (branch `t614-step0-every-protein-annotated`; done: backend scope, CoreFinder over each whole sequence on every path, exports, server merge and rows endpoint, web section and launcher, docs, tests; remaining: the live check on copies and the headless-Chrome render)

**Feature:** Step 0 · Gene Prediction → Step 1 · BGC Mining (CoreFinder) → Step 2 · BGC Annotate · CLI, Snakemake, web job

Python + Snakemake + web · depends on: T611 (CoreFinder's answer on a whole-sequence BGC is evidence only), T552 (Step 0 → BGC Mining hand-off), T589 (whole-Starship BGC); touches T269 (`context_ingest`), T612 (final outputs)

## The request (the user, 2026-10-31)

"High priority feature: if execute step 0, all predicted proteins must be annotated in step 2, including corefinder."

## What happens today

- **BGC Annotate's scope is the BGC genes only.** `bgc_annotate/runner.py` `load_scope` takes the genes of every `ConsolidatedBGC.genes` (no flank). On a Step 0 input a gene outside every BGC gets no annotation (no InterProScan, eggNOG-mapper, references, TCDB, localization, ... and no role). Only when no tool calls a BGC does the whole-sequence BGC (T589) make every Step 0 gene a BGC gene.
- **CoreFinder is opt-in** (`funsuite consolidate --run-corefinder`, `corefinder` in `--tools`, the web box) and runs once per consolidated cluster GenBank (`consolidated/clusters/*.gbk`), so it too sees BGC genes only. Its input cap is 127 CDS (`max_position_embeddings` 128; an input over the cap is refused, nothing is truncated or split: `docs/bgc_mining.md` §2.3).

## Decided (the user, 2026-10-31)

1. **Scope.** When the sample's input came from Step 0 (`metadata.input_from_step` `gene_prediction`), BGC Annotate's scope is **every protein Step 0 kept** (every CDS of `gene_prediction/<sample>.gbk`), BGC genes and the rest. A run on any other input keeps today's scope.
2. **CoreFinder always runs with Step 0** (answer "Always with Step 0"): a Step 0 run makes CoreFinder part of the run on every path (CLI `funsuite bgc-mining` / `consolidate --from-gene-prediction`, Snakemake `gene_prediction.enabled: true`, the web job), so its pre-flight is required. It labels every Step 0 protein (`biosynthetic`, `biosynthetic-additional`, `other`, `regulatory`, `transport`), the labels reaching BGC Annotate as evidence (`context_ingest`'s `corefinder_gene_role`). By T611, CoreFinder's product class of such an input is evidence only: it adds no tool prediction and changes no BGC's class.
3. **Over 127 genes: skip CoreFinder and say why** (answer "Skip CoreFinder, say why"). A Step 0 sequence with more than 127 CDS gets no CoreFinder run; the report records the reason (the gene count against the cap), the step status says so, and every other annotator still annotates every protein. Nothing is split into windows.
4. **Order:** T611 first, then this card (answer "T611 then T614").

## Task

1. **The scope.** `load_scope` (or a sibling the runner calls) adds, for a Step 0 input, every CDS of Step 0's GenBank that no BGC lists, with its translation, as genes with no BGC (`bgc_ids` empty). Decide and document how such a gene is keyed and reported: its `GeneAnnotation` (role, level, product, flags) in `bgc_annotate.json`, the gene evidence tables, the exports (the gene TSV and the GFF3 carry it; a per-BGC GenBank does not), `metadata.annotator_summaries` counts (BGC genes and other genes apart), the cache keys (a protein's cache entry is by sequence, so BGC genes already annotated are served from cache). BGC-level rows and summaries stay per BGC. Reconciliation runs on every gene; a policy that reads the BGC context (P10's detector votes, the transport gate, ...) sees "no BGC" and says so.
2. **CoreFinder on every Step 0 protein.** One CoreFinder input per Step 0 sequence (the whole record, every CDS with `/locus_tag` and `/translation`), at most 127 CDS, else skipped with the reason (decision 3). Run where the consolidation runs it today (`consolidated/corefinder/`), recorded in `metadata.corefinder` with the inputs; per-gene labels reach the consolidated genes' `origins` and BGC Annotate as today. Wire "always with Step 0" in the CLI, Snakemake (`common.smk` gate: `corefinder` needs `antismash` today for the region files: a Step 0 input does not need antiSMASH's regions for this, check and say), the web job (the CoreFinder box is ticked and fixed when Step 0 is asked; `metadata.parameters`).
3. **The web.** A gene with no BGC must be visible with its annotation: decide the place (the Genes tab of the sequence, the BGC Annotate step page, or a "genes outside BGCs" table), through the one-reader helpers (`utils/annotationRecord.ts`); AGENTS.md's frontend rules and `frontendGuidelines.test.mjs`.
4. **Data contract:** any new field in `models.py` → `bgc.ts` → `docs/data_dictionary.md` → `dataIngestion.test.mjs`; older reports load unchanged.
5. **Docs:** `docs/bgc_annotate.md` (scope §1), `docs/gene_prediction.md` (hand-off), `docs/bgc_mining.md` §2.3 (CoreFinder with Step 0), README, CLAUDE.md; card Outcome.

## Acceptance

1. On a COPY of `results/SSB000029.1` (27 Step 0 CDS) and `results/SSB000082.1` (17): every Step 0 protein has a `GeneAnnotation` and evidence rows; the genes outside BGCs are counted apart; CoreFinder labels all 27 / 17 proteins and changes no BGC class or prediction.
2. A Step 0 sequence with more than 127 CDS (a synthetic test) skips CoreFinder with the recorded reason and still annotates every protein with the other annotators.
3. A genome input (no Step 0) is annotated exactly as before (BGC genes only; CoreFinder opt-in): byte-identical report on a cached tree.
4. Older reports load unchanged in the web and CLI.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `snakemake -n` with `gene_prediction.enabled: true`; the two Starship copies re-annotated from cache (no new InterProScan run for proteins already cached).
