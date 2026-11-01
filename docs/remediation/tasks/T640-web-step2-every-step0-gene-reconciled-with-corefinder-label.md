# T640 · Web, Step 2 (BGC Annotate): every Step 0 gene in one reconciled view, with the CoreFinder label on BGC genes too

**Status:** done (t639-web-every-step0-gene, after T639; the count line, the all-genes table and CoreFinder's label under every gene built and tested: `npm --prefix web test` and `npm --prefix web run build` green; live check on a copy of SSB000756.1; the exact T637 `windows` shape and a genome tree stayed unverified)

**Feature:** web · BGC Annotate step page (`pages/BgcAnnotatePage.tsx`, `components/annotation/OutsideGenesSection.tsx`, `components/annotation/GeneRoleTable.tsx`)

The user's requirement: "ensure that all predicted genes for each starship (only when Step 0 run) will be annotated (corefinder + step 2 bgc annotate) and all genes will be showed on the web interface step 1 and 2" (the user, 2026-11-01). The Step 2 page already lists the genes of each BGC and, below them, "Genes outside every BGC (N)" (T614). Three gaps remain:

1. The CoreFinder label is shown only for the outside genes. `GeneRoleTable` sets `corefinderLabel: true` for `OUTSIDE_GENES_SUBJECT` and `false` for the BGC subject (lines 48-62 and 210-211), so a BGC gene's CoreFinder label is not visible on this page.
2. Nothing on the page reconciles the counts with Step 0: the genes Step 0 kept, the genes in BGCs, the genes outside, and the genes annotated.
3. There is no single coordinate-ordered list of all genes. A reader sees the BGC genes and the outside genes in separate tables.

## Task

1. For a Step 0 dataset, show the CoreFinder label (and scope) under every gene, in BGC tables and in the outside table alike. Genome datasets keep today's behaviour.
2. A count line at the top of the page, read from the record (T638's `gene_coverage` when present): "Gene Prediction kept N genes; BGC Annotate annotated N (X in BGCs, Y outside every BGC); CoreFinder labelled N". A shortfall is shown as a warning that names the missing locus tags, worded from the record.
3. An "All genes" view: one `GeneRoleTable` over every Step 0 gene in coordinate order, with a BGC column ("none" for an outside gene). It uses the same evidence drawer and server endpoint, offered next to the existing per-BGC and outside sections (a tab or a toggle, chosen under the frontend rules).
4. AGENTS.md frontend rules and `frontendGuidelines.test.mjs` apply, with no mock data in the running front-end.
5. Tests: the SSB000756.1 cut-down shows 35 rows in "All genes", 1 with BGC_001 and 34 with "none", a CoreFinder label on all 35, and a count line of 35/35/35. A genome cut-down is unchanged.

## Files

`web/src/pages/BgcAnnotatePage.tsx`, `web/src/components/annotation/GeneRoleTable.tsx`, `web/src/components/annotation/OutsideGenesSection.tsx`, `web/src/utils/annotationRecord.ts`, `web/src/utils/useBgcGeneEvidenceRows.ts`, `web/src/tests/*.test.mjs`.

## Acceptance

With a copy of `results/SSB000756.1`, the Step 2 page shows the count line (35 / 35, 1 in BGCs, 34 outside), the "All genes" view with 35 rows, and the CoreFinder label on the BGC gene g00090 as well as on the outside genes. `results/SSB000034.1` and a genome dataset render consistently.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build`.

## Decided

- The user, 2026-11-01: "ensure that all predicted genes for each starship (only when Step 0 run) will be annotated (corefinder + step 2 bgc annotate) and all genes will be showed on the web interface step 1 and 2".
- The user, 2026-11-01 (relayed by the orchestrator, T638): a gene coverage shortfall makes the final output `degraded`, not failed: the count line's shortfall is one short amber line (the degraded colours), never a failure line.
- The user, 2026-11-01 (relayed, T637): CoreFinder over more than 127 CDS runs in windows; the web words it "ran in N windows" when the record lists them and prints the scope word as recorded.

## Outcome

Built on branch `t639-web-every-step0-gene` (commit message `feat(web)(T640)`), after T639.

- **Count line** `components/annotation/AllGenesSection.tsx` `GeneCountLine` in the BGC Annotate page's header, read by `utils/sequenceGenes.ts` `geneCountView`: "Gene Prediction kept 35 genes; BGC Annotate annotated 35 (1 in BGCs, 34 outside every BGC); CoreFinder labelled 35." (the whole-sequence BGC worded as a unit of analysis). A shortfall is one amber line each, naming the locus tags the dataset can name (a gene with no summary, a gene with no CoreFinder label unless CoreFinder skipped the sequence, whose own line says why; at most ten tags, then "and N more"; a kept count that differs from the genes listed). Beside them, the final output's own sentence when its `final_report.gene_coverage` is `degraded` or `failed` (`utils/geneCoverage.ts`, `utils/useGeneCoverage.ts`: the final JSON, asked once the final output's listing names it and only for a Gene Prediction dataset; nothing when it records none or is complete).
- **All genes** `StepZeroGenesSection` below the clusters' table: one `GeneRoleTable` (`ALL_GENES_SUBJECT`) over every Step 0 gene in coordinate order (`annotationRecord.stepZeroGenes`), with a BGC column (a button that opens the BGC on its BGC Annotate tab, or "none"), the same columns, evidence drawer and server endpoint; a gene's rows are asked under its own BGC or `outside-bgcs` (`GenePlacement.evidenceScope`, one stable scope object for each key). A switch ("All genes (35)" / "Outside every BGC (34)", `aria-pressed`) shows the genes outside every BGC alone; with no gene in a BGC, with no gene outside, a genome or a report that predates the record, the section is the one that was (`OutsideGenesSection`).
- **CoreFinder under every gene**: `GeneRoleTable` takes `corefinder` (`corefinderLabels(metadata, fromGenePrediction)`; `null` for a genome, so a genome's table is what it was) and prints "CoreFinder: other (sequence scope)" under the coordinates of every gene of a Gene Prediction dataset, in the BGC page's tab too (annotated or not). The per-subject switch `corefinderLabel` is gone. The scope word is the record's (a run's own `scope`, else the record's); `CoreFinder ran in N windows over the sequence (every CDS)` when a run lists `windows` (T637; the exact shape is to be confirmed when T637 lands: the reader takes the length of a `windows` array and prints any other scope word as recorded). The sentence about the sequence's product class no longer says what the class does to a BGC (T642 changed that: the BGC's own record says whether it named the class): "its product class of the sequence: Terpene".
- **Tests**: the all-genes table of the real SSB000756.1 cut-down shows 35 rows, 1 with BGC_001 and 34 "none", a CoreFinder line on all 35, the count line 35 / 35 / 35 (`sequenceGenesRender.test.mjs`); DERIVED shortfalls (a gene with no summary, no label, 36 kept, CoreFinder skipped, 15 genes short), windows, a report that predates the record, a genome and the real NC_007199.1 consolidation draw what they drew; `geneCoverage.test.mjs`; the pins of `frontendGuidelines.test.mjs` (the T261 table headers, T352 hook, T614, T629 panel and the registries were updated for the BGC column, `corefinder` and the new files; a new block with mutants); `outsideGenesRender.test.mjs` updated for the all-genes default.
- **Live check** on the same scratch copy (port 8639): the count line, 35 rows of "All genes", 34 "none", 35 CoreFinder lines, the evidence drawer of a BGC gene (g00090) and of an outside gene (g00010) both fetch their rows from the real endpoint (`bgc=BGC_001_SSB000756.1` and `bgc=outside-bgcs`), the switch lists 34 genes outside, no sideways page scroll at 390 px; the BGC page's BGC Annotate tab shows "CoreFinder: other (sequence scope)" under g00090.
- **T637 and T642 records read (branch `t640b-web-corefinder-windows`)**: a run that lists `windows` says "CoreFinder ran in N windows over the sequence" (never "read the whole sequence"), a gene a window labelled shows "(window scope)" (`annotations.corefinder_window`, through `geneCorefinderScope`), `utils/boundaryProvenance.ts` words a CoreFinder prediction with `metadata.scope` `window` as the window's answer (not the BGC's own span) and says `metadata.class_kept_as_evidence` as one recorded line (`classKeptAsEvidence`: the consensus matrix and the track bar's description), and the launcher's CoreFinder note no longer says a long sequence is skipped.
- Docs: `docs/bgc_annotate.md` (the web bullet of the genes outside every BGC), CLAUDE.md.
- **Not done**: SSB000034.1 (no tree on this machine; the whole-sequence BGC is a DERIVED record); a shortfall of the exports is shown only as the final output's own sentence (the names of the missing locus tags are in its JSON, not drawn again).

