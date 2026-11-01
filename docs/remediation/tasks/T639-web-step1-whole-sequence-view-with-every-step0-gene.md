# T639 · Web, Step 1 (BGC Mining): the whole Step 0 sequence with every gene, its BGC, its detectors and its CoreFinder label

**Status:** todo (part of the user's requirement of 2026-11-01; proposed by Claude Science against `main` `2bfe90fe` (2026-11-01 04:26 CET))

**Feature:** web · BGC Mining step page (`pages/DashboardPage.tsx`, the route of `BGC_MINING` in `utils/steps.ts`) · BGC page track (`components/visualizer/GenomicTrackCanvas.tsx`)

The user's requirement: "ensure that all predicted genes for each starship (only when Step 0 run) will be annotated (corefinder + step 2 bgc annotate) and all genes will be showed on the web interface step 1 and 2" (the user, 2026-11-01). With Step 0 the unit of analysis is the whole sequence (`docs/bgc_annotate.md` §1, T614), but Step 1's pages show only the genes of BGCs.

## Evidence

- The Step 1 page (`DashboardPage`) shows the KPI banner, class distribution, tool overlap, mobilome radar, top hits and step states. It has no gene view.
- The BGC page track draws `bgc.genes` between `bgc.max_start` and `bgc.max_end` (`GenomicTrackCanvas.tsx` lines 790-791 and 847-856).
- On SSB000756.1 (62,273 bp, 35 Step 0 genes), Step 1 therefore shows 1 gene: g00090, the 983 bp BGC_001. The 34 genes in `genes_outside_bgcs` appear only on the Step 2 page (`OutsideGenesSection`, T614).
- The two Starship captains (g00010 and g00210, prometheusFam) lie outside that BGC.

## Task

1. For a dataset whose BGC Mining input came from Step 0 (`metadata.input_from_step` = `gene_prediction`), the Step 1 page gets a section "The sequence: N genes (X in BGCs, Y outside every BGC)". It has two parts:
   - a **whole-sequence track** (1 to the sequence length) drawing every Step 0 gene, i.e. the BGC genes plus `genes_outside_bgcs`. BGC spans are drawn as bands, with the whole-sequence BGC worded as in `utils/wholeSequence.ts` ("Whole sequence, no detector called it"), never as a detection. Starship components and candidate captains are marked from the record (`starship_components`, the captains of T632).
   - a **gene table** with the same rows: locus tag, start, end, strand, BGC id(s) or "none", the BGC Mining detectors that put the gene in a BGC (T467's reader, if landed; else the gene's `origins`), the CoreFinder label and scope (sequence, or window after T637), and the Starship component, if any. The table sorts by coordinate and links each BGC id to the BGC page.
2. All values come from the record through one reader (a new `utils/sequenceGenes.ts` or `utils/annotationRecord.ts`), with nothing inferred. A dataset without Step 0 draws nothing new. A Step 0 dataset whose report predates `genes_outside_bgcs` says so, using the existing wording (`OUTSIDE_GENES_NOT_RECORDED`).
3. Long sequences: the largest curated Starship is 697,938 bp, with roughly 240–395 genes. The track zooms and pans, using the existing minimap, and the table pages or virtualises its rows.
4. AGENTS.md frontend rules apply: accessibility, widths of 320, 390, 768 and 1280 px, keyboard reachability, no mock data in the running front-end, and `frontendGuidelines.test.mjs` updated.
5. Tests: real cut-downs of SSB000756.1 (35 genes, 1 BGC, 2 captains) and SSB000034.1 (30 genes, whole-sequence BGC) in `web/src/tests/`, plus a synthetic 400-gene sequence for the long-track behaviour.

## Files

`web/src/pages/DashboardPage.tsx`, a new `web/src/components/dashboard/SequenceGenesSection.tsx` (or similar), `web/src/utils/sequenceGenes.ts` or `web/src/utils/annotationRecord.ts`, `web/src/components/visualizer/GenomicTrackCanvas.tsx` (a sequence-scope variant, or a shared drawing helper), `web/src/tests/*.test.mjs`, `docs/` (the web section that lists the step pages).

## Acceptance

With copies of `results/SSB000756.1` and `results/SSB000034.1` loaded in the web front-end:

- **SSB000756.1:** the Step 1 page shows 35 genes on the track and in the table (1 in BGC_001, 34 outside), the two captains and the tyr/myb components, and a CoreFinder label on all 35.
- **SSB000034.1:** the page shows 30 genes under the whole-sequence band.
- **Genome dataset (NC_007199.1):** renders as before.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build`.

## Outcome

(Written by the implementer: what was built, the tests, the live check on a copy, what was not done.)
