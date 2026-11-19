# T803 · Web: the Starship's `Genes` view, one table from the two gene tables

**Status:** done (t803-the-starship-genes-view; 4,123 web tests (4,105 pass, 18 skipped for want of local results as before) and the build green, `local_ci --jobs web` passed; the page run in headless Chrome 157 at 1920, 1440, 1280, 1100, 768, 390 and 320 px in both themes on the Starships `SSB002279.1` (46 genes, one cluster), `SSB000683.1` (58, none) and `SSB000637.1` (365, four pages) and on the genome `GCA_012959155.1`; not run: Firefox, Safari, a screen reader)

**Feature:** Web app · the Starship part of stage 4

TypeScript · effort M · depends on: T797 · spec: `docs/redesign/proposal.md` §6.4, §6.5 and stage 4 of §9; mock-up `a7`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

A Starship's genes are listed twice today, on the BGC Mining page (with the whole-sequence track) and on the BGC Annotate page (with
the roles), with different columns. The approved design has one view `Genes` for the element.

## What to do

1. One table of every gene Gene Prediction kept: the gene with its coordinates and strand, the product, the role and level, the protein
   class and integrity, the localization and secretion, CoreFinder's label, the cluster it belongs to, the weak-model flag.
2. The column sets and the filter are in the address (T799 when it has landed; until then the defaults).
3. A gene's evidence opens as today, from the rows the server gives for the gene.
4. The table pages on the client and is a real table in a labelled scroll region; its header sticks with the room the page's scroll padding
   needs.

## Files

`web/src/components/dashboard/SequenceGenesSection.tsx`, `components/annotation/AllGenesSection.tsx`, `GeneRoleTable.tsx`, `utils/sequenceGenes.ts`,
`utils/annotationRecord.ts` (read), a new `pages/StarshipGenesPage.tsx`.

## Tests

`sequenceGenes*.test.mjs`, `outsideGenes.test.mjs`, `annotateStates.test.mjs`, and the gene-table blocks of `frontendGuidelines.test.mjs`,
rewritten for the one table.

## Done when

The view matches mock-up `a7` at 1280 and 1920 px and lists the 46 genes of `SSB002279.1` and the 58 of `SSB000683.1`, each once.

## Verify

```bash
npm --prefix web test
npm --prefix web run build
python scripts/local_ci.py --ref <branch>
```

Then build and run the app (`funsuite view --host 127.0.0.1 --port <a free port, never 8080> --no-browser`) and check the changed pages in a
real browser at 1280, 1440 and 1920 px and at 390 and 320 px, light and dark, on the genome `GCA_012959155.1` and on the Starships
`SSB002279.1` (one cluster) and `SSB000683.1` (no cluster) of the opened batch folder: no sideways page scroll, nothing wider than its box,
every text at 12.33 px or more, a visible focus ring on every control. If a page was not run in a browser, say so in the Outcome.

## Outcome

**What it does.** The Starship's `Genes` view (`#/s/<sample>/all/genes`, the view menu's second item) is one table of every gene Gene Prediction kept, in place of BGC Mining's paged table and BGC Annotate's "All genes" table. `pages/StarshipGenesPage.tsx` draws the heading of mock-up `a7` (`Genes`, the sequence, organism and strain, length, gene count), the filter and the table; `utils/starshipGenes.ts` is the ONE reader (the join of `stepZeroGenes` and `sequenceGenesView` by locus tag, `geneModelFlag`'s flag, which columns exist, the page, the words of the count, `columnWidths`); `components/genes/` draws it (`StarshipGenesTable`, `StarshipGenesFilters`, `GeneCountShortfall`, `CorefinderSequenceNote`). The columns are the words of the two old tables: gene (locus tag as a link, name, coordinates and strand, a `Weak model` chip on a flagged gene), product, role and level, protein class and integrity, localization and secretion, the virulence and resistance columns where some gene has a claim, `Cluster and detectors` (only when a detector called a cluster, so no row says "Whole sequence, no detector called it"), CoreFinder (its scope once in the heading) and `Starship`; a column nothing fills is not drawn. `SequenceGenesSection` keeps the whole-sequence track and links to the table; `AllGenesSection.tsx`, `OutsideGenesSection.tsx` and `outsideGenesRender.test.mjs` are gone; `GeneRoleTable` is a cluster's table again (no BGC column, no placement, no `ALL_` / `OUTSIDE_GENES_SUBJECT`; `WhereCell` is exported); BGC Annotate's page lists no gene of the sequence. `docs/redesign/mockups/a7` at 1280 and 1920 px is matched on SSB000683.1: 58 rows, one each, the seven columns in the mock-up's order.

**The address.** `genes` (all / outside, the switch drawn only when both kinds exist), `gene`, `q` and `page` are T799's names and nothing new was added to `utils/viewRoute.ts`. The gene's locus tag is a real link to the address with the gene open: a plain click REPLACES the entry (history length unchanged: measured) and opens the evidence above the table, a modified click opens the address in another tab; `?gene=<locus tag>` opens the evidence on arrival (what T801's element map will link to) and, with no page named, on the page that holds the gene (`SSB000637.1_g03500` opens on page 4 of 4); opening or closing a gene keeps the page shown, a change of page or table closes the evidence. Opened by a key the evidence takes the focus, closing it returns the focus to the gene's link; the rows are the server's, asked under the gene's own BGC (the drawer showed 4 and 17 rows on the live Starships). Typing replaces the entry.

**The header sticks** in a window at least 1280 px wide and more than 500 px high (`GENES_TABLE_WIDE_QUERY`, the same query as `index.css`'s `.genes-region`): there the region has no sideways scroll (so `position: sticky` holds against the page, not a scroller), the table has a fixed layout whose `<col>` shares come from `columnWidths` so seven or ten columns always fit, `useHeightVariable` writes the header row's height to `--thead-height` and `html:has(.genes-region)` adds it to the page's scroll padding (measured: 90 px header + 69.8 px row + 8 px = 167.8 px; a Tab sweep of 45 to 49 stops in `<main>` at 1280, 1920, 390 and 320 px found no focused link under the header or the row and a ring on every one). Below it the region scrolls sideways, labelled, and is a tab stop only there (`useMediaMatch`).

**Decisions to read.** (1) The page is a HUNDRED genes (`GENES_PAGE_SIZE`): the mock-up lists the 58 genes of SSB000683.1 at once and the card says it must list them, so the old 50 would have split them; the largest Starship of the batch (390 genes) takes four pages, the pager (two links, above and below the table) lands the window at the top on a plain click (`pageLinkProps`: a hundred rows are read from the first), unlike a switch (WB-13), which stays. (2) There is no column-set switch: the mock-up has one set and `columns` names the cluster table's sets. (3) The weak-model flag is a CHIP under the gene's coordinates and no column (the card asks for the flag; T783's rule that the table has no column of it stands, `frontendGuidelines.test.mjs` T783 block untouched); the drawer's `Gene model` line is as before. It reads `geneModelFlag`, the one reader of `gene_prediction_flags`: the batch was run before T783 and records no flags, so the chip was seen live on a scratch copy with flags injected and is pinned by the render test; T790 will make the dataset derive them. (4) The evidence opens ABOVE the table (BGC Annotate's cluster table keeps it below): a table of a hundred rows would put it a page away. (5) `GeneCountShortfall` keeps the degraded lines (a gene with no summary, no label or missing from the written files) and drops the reconciling sentence, which is now the gene count's tooltip (the mock-up has no such line); CoreFinder says something only where it skipped or failed.

**Tests.** New: `starshipGenes.test.mjs` (the reader over the real SSB000756.1 and SSB000082.1, derived and synthetic cases, a battery of 26 mutants of the module), `starshipGenesRender.test.mjs` (14: the real page and table through Vite's SSR), the T803 block of `frontendGuidelines.test.mjs` (the one reader, the address, the table's semantics, the stylesheet's query equal to the component's and to the header's, the old tables gone; 56 mutants). Rewritten: the T639/T640 block (now the dashboard's section: track and link), the T614 block (CoreFinder's line, the cluster table's CoreFinder column, the launcher), the gene-table pins of T281, T310, T353, T371, T432, T794, T799 and T170 (the sticky list: `--thead-height` allowed in `StarshipGenesTable` alone, the root's fifth scroll padding), `sampleViews.test.mjs`, `sequenceGenesRender.test.mjs` (the track), `choicesRender.test.mjs` (the genes group). No Python changed; the Python tests that read the docs and web sources (759) pass.

**Browser checks.** `funsuite view` on port 8803 from this branch (a scratch copy of the genome's step reports without `z_work`; the batch folder opened as a results folder), headless Chrome 157 on its own port: no sideways page scroll, nothing wider than its box outside a scroller and no text under 12.33 px at 1920, 1440, 1280, 1100, 768, 390 and 320 px in both themes for both Starships; the table 1,184 px wide in a 1,241 px region at 1280 px; real clicks, Enter, Close, the pager (pages 1 to 3, the bottom pager, Previous closing a gene), the switch (326 of 365 outside), typing (`transcription`: 11 genes, address `genes=outside&q=transcription`), and an arrival on a late gene; the genome's `genes` address opens its dashboard with the one-line notice; no console error.

**Not verified.** Firefox and Safari (`position: sticky` against the page with `overflow-x: visible` is standard, not seen there); a screen reader (names, states and the `aria-expanded` link are pinned by the render test, not heard); a run with T790 and T801 (their branches are not here: the `genes?gene=` address is tested, the map is not).

**Docs.** Rule WB-14 of `docs/features_and_rules.md` (new; WB-13's pager sentence names the gene table), `docs/bgc_annotate.md` §1 (where the web lists the genes outside the BGCs), `CLAUDE.md` (the T614 / T639 / T640 paragraph, the BGC page's gene table, the T799 owners of `genes` / `gene`).

**Follow-ups.** T801 links each map flag to `genes?gene=<locus tag>` and can use `shortClusterId`'s counter for its brackets; T808 retires BGC Annotate's whole-sample page, which no longer draws a gene.
