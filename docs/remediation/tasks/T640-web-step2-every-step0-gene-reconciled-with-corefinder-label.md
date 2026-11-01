# T640 · Web, Step 2 (BGC Annotate): every Step 0 gene in one reconciled view, with the CoreFinder label on BGC genes too

**Status:** todo (part of the user's requirement of 2026-11-01; proposed by Claude Science against `main` `2bfe90fe` (2026-11-01 04:26 CET))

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

## Outcome

(Written by the implementer: what was built, the tests, the live check on a copy, what was not done.)
