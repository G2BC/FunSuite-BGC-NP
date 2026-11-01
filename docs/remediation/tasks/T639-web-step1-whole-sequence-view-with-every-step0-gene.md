# T639 · Web, Step 1 (BGC Mining): the whole Step 0 sequence with every gene, its BGC, its detectors and its CoreFinder label

**Status:** done (t639-web-every-step0-gene; the whole-sequence track and gene table of BGC Mining's page built and tested: `npm --prefix web test` and `npm --prefix web run build` green; live check on a copy of SSB000756.1; a genome tree and SSB000034.1 were not at hand: DERIVED and real-scenario cases instead)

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

## Decided

- The user, 2026-11-01: "ensure that all predicted genes for each starship (only when Step 0 run) will be annotated (corefinder + step 2 bgc annotate) and all genes will be showed on the web interface step 1 and 2".
- The user, 2026-11-01 (relayed by the orchestrator): "a clear flag that NO BGC was found in a Starship sequence": when no BGC Mining detector called a BGC (only the whole-sequence BGC of T589, or none), the section says as one line "No BGC detected: 0 of N genes in a detected BGC"; the whole-sequence band keeps its wording.
- Board decision 73 / the data-first rule: no method sentence, no legend beyond what a reader needs (the legend lists only the shapes the sequence has), a failed tool keeps one short line (CoreFinder skipped or failed on the sequence).

## Outcome

Built on branch `t639-web-every-step0-gene` (commit message `feat(web)(T639)`).

- **Reader** `web/src/utils/sequenceGenes.ts` `sequenceGenesView(report)`: every gene Gene Prediction kept (the genes of the consolidated BGCs and `genes_outside_bgcs`, joined by `annotationRecord.stepZeroGenes`, one row per locus tag in coordinate order), with the BGC id(s) that list it (`[]`: none), the BGC Mining detectors (`detector_support.detectors`; the gene's `origins` without the annotators for a report that records no support), CoreFinder's label and the scope of its run, and the Starship marks (starfish captains with the state of their YR component, the other components, the Pfam captain-family genes), plus the BGCs as bands (the whole-sequence BGC read through `utils/wholeSequence.ts`), the counts and `noBgcDetected`. States: `not_applicable` (a genome: nothing drawn), `not_recorded` (a Gene Prediction report that predates `genes_outside_bgcs`: `OUTSIDE_GENES_NOT_RECORDED`), `genes`.
- **Track** `utils/sequenceTrack.ts` (pure geometry, the helpers of the BGC page's track: `layoutRuler`, `placeBarText`, `placeCaptainLabels`, `geneArrowShape`) and `components/dashboard/SequenceTrack.tsx`: one SVG from base 1 to the sequence length, a unit a CSS px, inside a focusable scroll region; the zoom (x1 to x32, never wider than 40,000 px; Zoom in, Zoom out, Fit, the centre kept) makes the drawing wider and the browser scrolls it, so a 700 kb Starship with 400 genes stays usable without a second pan implementation. Genes are filled (in a detected BGC), outlined (outside every BGC) or grey (whole-sequence BGC); a gene narrower than 12 px is a plain box; the BGC bands, the dashed whole-sequence band, the marks (diamond: captain, triangle: component, open diamond: Pfam captain-family gene) and their labels are placed by the track helpers and left out when they have no room (the table and the hover text carry them). Not a control: no shape is interactive, the table lists the same genes.
- **Section** `components/dashboard/SequenceGenesSection.tsx` on `pages/DashboardPage.tsx` (after the banner, and in the zero-BGC state): heading "The sequence: 35 genes (1 in BGCs, 34 outside every BGC)", the sequence id and length, the "No BGC detected" line when it applies, CoreFinder's own line only when it skipped or failed, the track and a table of 50 genes a page (locus tag and span, the BGC as a button to its page or "none", the detectors, CoreFinder label and scope, the Starship marks with their state), a search box and a pager.
- **Tests**: `sequenceGenes.test.mjs` (pure: the real SSB000756.1 record cut down in `sequenceGenes.records.json`, a DERIVED whole-sequence BGC, a DERIVED report with no BGC, a report that predates `genes_outside_bgcs`, a genome, the detector fallback, the `window` scope word, a SYNTHETIC 400-gene sequence of 697,938 bp for the track at x1, x8 and x32, and 21 mutants of the readers and the join and 6 of the track), `sequenceGenesRender.test.mjs` (the section rendered through Vite's SSR over the same records, and over the real NC_007199.1 consolidation of `miningScenarios.mjs`), a block of `frontendGuidelines.test.mjs` (the section, the track, the geometry and the reader, 27 mutated sources) and the registry entries of the T431 block. The SSB000034.1 tree no longer exists on this machine: its case (30 genes under the whole-sequence band) is the DERIVED whole-sequence record above, and no genome tree was at hand beyond the real NC_007199.1 consolidation of the existing scenarios (the section draws nothing for it).
- **Live check** on a copy of the reference tree SSB000756.1 served by this branch's code on port 8639 (headless Chrome, light and dark, 1280 and 390 px, no sideways page scroll, every SVG text 12.33 px, the zoom x8 keeps the centre and draws 35 arrows). The reference tree's report records no Starship components, so the three real components of `starshipComponents.records.json` (the same sequence) were added to the scratch copy's `bgc_mining.json` to show the marks; the tree itself was not touched.
- Docs: `docs/bgc_mining.md` (the web paragraph of the whole-sequence BGC), CLAUDE.md (the T614 paragraph).
- **Not done**: the existing minimap is not used (the scroll region is the pan); a track shape is not a control (selecting a gene on the track is not offered); the acceptance's "tyr/myb components" are shown from the record when it holds them (the reference tree's own report holds none: card T628's list is missing there, so the components appear only in the derived and synthetic records and the live copy).

