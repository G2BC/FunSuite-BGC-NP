# T467 · Web: the Genes tab shows which BGC Mining detectors put a gene in the cluster

**Status:** todo (split off from T443 part a, 2026-10-28; T443 part b is done and left the web to this card: `GeneSupport.in_core` / `core_basis`, `ConsolidatedBGC.core` / `envelope` and `metadata.core_extent` are typed in `bgc.ts` and documented, no view reads them; the page can also show the core extent beside the envelope's `max_start`-`max_end` where it shows an extent, and each core run, from the same readers)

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
