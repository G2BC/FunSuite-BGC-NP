# T467 · Web: the Genes tab shows which BGC Mining detectors put a gene in the cluster

**Status:** done (t213-t220-t221-t211-t466-t467-t436-t222-web-follow-ups, this commit; option B of the user's decision 84: a line in the evidence drawer, no column; the card's items 1 and 3 in part: the reader is `geneDetectorSupport`; `in_core` is not shown; `npm --prefix web test` and `run build` green, rendered in headless Chrome at 1280 and 390 px, light and dark, on the Af293 tree with `detector_support` DERIVED into its consolidated JSON (the tree predates T443): the line for genes with support, none for a gene without)

**Feature:** BGC Mining (web)

Frontend · effort S-M · depends on T443 part (a) (`GeneFeature.detector_support`, data dictionary §3.A) · decision 52 (nothing drawn empty), decision 56 (the type codes as they are, with a glossary entry)

## Why this card exists

T443 part (a) records, for every gene of a consensus BGC, which detectors predicted it and of which type (`rule_hmm`, `curated_homology`, `learned`, `promoter`, `anchor`), raw (`support_types`, CASSIS counted) and as a tier would count (`tier_types`, CASSIS folded into `rule_hmm`). No view reads it. Part (a) built no web view because the column belongs with part (b)'s `in_core` (a gene's core membership and its support are one question for the reader), because T452 edits the web in parallel, and because a column in the gene table needs the decision-52 states and a rendered check at four widths and two themes.

## Task

1. One reader, `web/src/utils/geneSupport.ts` (pure, tested with `node --test`): `geneSupportView(gene)` gives `not_recorded` (`detector_support` absent or `null`: a report written before T443), `none` (a `GeneSupport` with empty lists: a gene of the envelope that no detector predicted, said as that) or `types` (the types, in the canonical order, and the detectors behind them). Nothing else in `web/src` reads `detector_support` (a scan in `frontendGuidelines.test.mjs`, the T281 / T231 pattern, with mutants). Add `gene_support?: GeneSupportMetadata | null` to `ReportMetadata` in `types/bgc.ts` (and the pinned line of `dataIngestion.test.mjs` that matches it) when the first view needs it.
2. A "Detector support" column in `GeneFeatureTable`: the type codes as they are (`rule_hmm` ...) as chips with the tool names in the accessible name, never colour alone; a gene with `none` says "No detector prediction", a report without the vector says "Not recorded" (never a bare dash); the column is not drawn when no gene of the BGC has a vector, and a line above the table says why. The type words get one Help glossary entry (decision 56: codes as they are, with a glossary entry), written from the helper.
3. With T443 part (b): the `in_core` / `core_basis` of a gene next to its support, from the same reader.
4. Tests: the helper's oracle table over real consolidations (the Af293 run of T443 a is one) with mutants; the source scan; the render test of `resultStates.test.mjs` style over a dataset with and without the vector; a headless-Chrome pass of the Genes tab at 1280 and 390 px, light and dark, with real keyboard focus on the new chips and the table's horizontal scroll at 320 px.

## Acceptance criteria

- No empty component: a dataset without the vector draws no column and says why once.
- Light and dark parity, the focus ring pair, 12.33 px floor and the 24 px targets of `AGENTS.md`; `npm --prefix web test` and `npm --prefix web run build` pass.
- The numbers a reader sees equal `detector_support` of the report (checked on the Af293 run: 28 genes with none, 329 / 363 / 346 with one / two / three or more types).

## Board review (2026-11-04)

`GeneFeatureTable` was deleted by T629; the one gene table is Step 2's `GeneRoleTable` (five data-first columns), and `utils/sequenceGenes.ts` (T639) already reads `detector_support` as tool names for the Step 0 page. Before building, ask the user whether a detector-support column belongs in the one-gene-table design of decision 73, or whether T639's names suffice.

## Decided (the user, 2026-11-07, board decision 84)

"B": a line in the gene's evidence drawer (`AnnotationEvidenceDrawer`) naming the BGC Mining detectors that put the gene in the cluster, read from `GeneFeature.detector_support` through one reader (the one that already reads it: `utils/sequenceGenes.ts`), the type codes as recorded with their glossary entry (decision 56); nothing drawn for a gene with no recorded support (decision 73); no new table column.

## Outcome

`geneDetectorSupport(gene)` (`web/src/utils/sequenceGenes.ts`) gives the types of a gene's `detector_support` as recorded (`rule_hmm`, `curated_homology`, `learned`, `promoter`, `anchor`; a code this build does not know after them, with no glossary entry), each with the display names of its tools, and the detectors the rule does not classify by name; `null` for a gene with no recorded support or none predicted. `AnnotationEvidenceDrawer.tsx` draws the line only for a non-null view (a required `detectorSupport` prop, `GeneRoleTable` hands it `geneDetectorSupport(openGene)`): a `BGC Mining detectors` term and a labelled list, each code in font-mono with the Help glossary entry as its `title` and, for a screen reader, in an `sr-only` span. The glossary entry is `detectorTypeGlossary(code)` of `utils/evidenceTier.ts`, which the Help page now uses too, so the two cannot differ. Tests: `sequenceGenes.test.mjs` (the 26 real genes of NC_007199.1 and the Starship's g00090, 11 mutants), `detectorSupportRender.test.mjs` (the drawer rendered from the real records), `frontendGuidelines.test.mjs` (the drawer, the table, the one-reader scan, 14 mutants). Not done (not asked): the gene's `in_core` / `core_basis` beside its support, and a Help-page rewrite. Docs: `docs/bgc_mining.md` §4.2.1 "Where it lives", CLAUDE.md.
