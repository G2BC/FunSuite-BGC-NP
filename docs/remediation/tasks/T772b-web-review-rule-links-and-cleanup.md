# T772b · Rule ids become links, the pages not yet reworked are cleaned, and five cells and columns of the review are fixed

**Status:** done (t772b-web-review-rule-links, see the last commit; `npm --prefix web test` 3,563 tests, 3,545 passed, 0 failed, 18 skipped as on the base; `npm --prefix web run build` clean; the docs tests `test_features_and_rules.py`, `test_step_words.py`, `test_docs_layout.py` pass; headless Chrome on SSB001884.1 and the whole-genome Redulis tree at 1280 and 390 px, light and dark, no page scrolls sideways; `scripts/local_ci.py` result in the pull request; not run: the Progress page with a live job, the launcher with a ready server (rendered with a bare worktree: its pre-flight notes were the scratch server's))

**Feature:** the whole web app (part 3 of the user's web review of 2026-11-08 on sample SSB001884.1)

Web · effort L · parts 1 and 2 of the review are merged (T768, T770, T772a, T769, T771); this is the sweep they left.

## The user's words (verbatim)

> Make a review of the web interface to clean it, showing adequately what really means. Business rules can be linked to documentation numbers, but never with long text describing it on the web interface.

Answer to the follow-up question: business rules are linked by a rules page in the app (T772a, `#/rules`); a page refers to a rule by its id with `RuleLink`, never with long text.

## Brief (all items decided; none needs the user)

1. **Rule ids become links.** Every rule id written as plain text in the web (the synteny tab's `rule BM-11`, `BA-30`, `BA-31`; the ids of the sentences T769 removed, where a page refers to them) is rendered through `<RuleLink id="XX-N" />` with a string-literal id (`rulesDocument.test.mjs` fails a non-literal id or one `docs/features_and_rules.md` does not define). No rule reference is added where none was.
2. **Review every page not yet reworked** (Dashboard, BGC Explorer, GCF network, BGC Annotate page, Progress, launcher/home, the genomic track and the BGC Mining tab, the Starship Machinery tab, the evidence drawer, the Gene Prediction page): keep data, labels and the one failed-tool line; long rule text becomes a `RuleLink` or goes (the docs hold it); repetitions of another tab's text go. A fact the docs lack moves to `docs/features_and_rules.md` / `docs/web_app.md`. No redesign, no new feature.
3. **Chemical Structure tab, "Closest characterised cluster"** (and its FunBGCeX sub-card): ONE line naming the closest reference (database, accession, name as recorded) with a button to the same BGC's Synteny tab. **Gene Prediction gene table**: the CoreFinder label per row, the scope said once in the column heading.
4. **The chemical-space scatter and the funnel** count and plot the curated compounds where the cluster's own prediction is superseded, through the existing readers.
5. **Delete dead reader constants** whose sentences no component draws any more, and the tests that only kept them alive; the T769 "draw no explanation of a rule" block of `frontendGuidelines.test.mjs` keeps working (the sentences stay as its test data).
6. **BGC Explorer "Curated reference match" cell = 4 lines:** chip "Curated match"; similarity bar and percentage; "MIBiG BGC0002173"; "FunBGCs FBGC00466". Label, release, same-strain note and source go to a tooltip and `sr-only` text. A "Top KnownClusterBlast hit" line only if its accession differs from the curated one. The dashboard's top-hits table and the GCF drawer follow where they use the same cell.
7. **BGC Explorer: the columns Nearest captain, Structure route, Structure and BGC-MAP are removed** (with their sort keys and column notes); a `frontendGuidelines.test.mjs` check fails if they come back.
8. **The "BGC Annotate" column is removed from both Discovery step-page tables** (`#/chemical-classification`, `#/bioactivity-properties`); the Explorer and the Dashboard keep theirs.
9. **BGC Annotate page `#/bgc-annotate`, "Genes per evidence level"**: the counts "without same-strain or same-species donors" go from that page only.

## Outcome

Started by an agent a usage limit stopped (the WIP commit `fed4db6c`: 55 web files, gates not run); finished in a second session.

1. **Rule ids.** No component or reader writes a rule id as plain text any more; every reference is `<RuleLink id="XX-N" />` with a literal id (evidence drawer terms BA-11, BA-5, BA-21, BA-9, BA-25; the BGC Annotate card BA-31; CS-4, CS-8, CS-12, CS-15, CJ-1, CJ-2, CC-10, GP-12; the Synteny record BM-11, BA-30, BA-31). `rulesDocument.test.mjs` now also fails a plain-text `rule XX-N` in a string or JSX text (with its own mutants).
2. **Pages cleaned.** The launcher lost the per-box explanation paragraphs and status echoes; the GCF network its legend paragraphs and edge notes; the Tool predictions table its unused Tool score column and "Not reported" fillers; the Starship Machinery tab the repeated reasons; Gene Prediction's page the "BGC Mining read this output" banner (kept only when it did not) and the captain-call list that repeated the components table; the dashboard card and the BGC Annotate cell the unknown-role sentences.
3. **Closest characterised cluster** is one line `<database> <accession> <name>` plus a link to the BGC's Synteny tab; the CoreFinder label is a column whose heading says the scope once (Gene Prediction page and the BGC page of a Gene Prediction dataset).
4. **Scatter and funnel** count curated compounds (`utils/chemicalSpace.ts`, `chemicalSpace.test.mjs`); the funnel's structure stage and its filter use the gallery's own entry, so a curated structure of record is a structure.
5. **Dead reader constants** deleted: `MIXED_LOCUS_NOTE`, `routeExplanation`, `ANALOG_NO_STRUCTURE`, `HINT_MEANING`, `HINT_DRAWN`, `HINT_NOT_DRAWN`, `CORES_*`, `assembledNoStructureNote`, `FUNCTION_WITHHELD_NOTE`, `GENE_EVIDENCE_SCOPE`, `GENE_PRODUCT_ROWS_TOGETHER`, `LOCALIZATION_FAST_MODEL_NOTE`, `SECRETION_*_NOTE`, `GPI_PROXY_*`, `partialRuleWords`, `SUMMARY_LISTS_NO_GENE`, `curatedHeadline` with `LABEL_HEADLINES` and `NO_MATCH_WORDS`, `OWN_SPAN_WORDS`; the tests that only kept them alive went too, and the T769 block keeps the sentences as its data.
6. **Explorer cell** is four lines (chip, bar and percentage, `MIBiG BGC0002173`, `FunBGCs FBGC00466`); the label, release, source and same-strain note are the tooltip and `sr-only` text.
7. **Explorer columns** Nearest captain, Structure route, Structure and BGC-MAP are removed (a test fails them coming back).
8. **BGC Annotate column** removed from the two Discovery step pages.
9. **BGC Annotate page** draws one set of level counts. The counts without same-strain or same-species donors were still drawn on the Dashboard's BGC Annotate card and in a gene's evidence drawer when this card was first closed; the follow-up below removed them there too.

Docs: `docs/features_and_rules.md` WB-7, `docs/web_app.md`, `CLAUDE.md` (the T193, T231, T430, T431, T436/T755, T454, T606, T634 sentences that said the Explorer had those columns, and a T772b item).

Follow-ups noticed, not done: the scatter colours a point by `PATHWAY_COLORS`, whose keys are not NP-Classifier's plural pathway names (`Terpenoids`, `Polyketides`), so every point of a real NP-Classifier run is the grey "Other" (pre-existing for predicted structures too).

## Follow-up (2026-11-10, the user's answers: "yes" to both)

A. **Rule links for the rules the first sweep left as text.** `<RuleLink id="..." />` now stands beside the data each rule governs, and only where that data is drawn: CS-5 beside the route badge of the Chemical Structure card (a record that carries a route; not in the Fullscreen dialog); CS-9 on the closest-characterised-cluster line and in the hint block's heading; BA-32 beside the own-strain label basis, BA-33 beside a source that is a supercluster, BA-34 beside the entries of the one record, BA-35 beside the BGC's known-cluster status chip (it follows the label), all on the BGC Annotate card's curated match; BA-32 and BA-33 also as Label basis and Supercluster rows of the Synteny record; BA-36 after the curated compounds (curated pane only); BA-37 on a product name of rung N1b (the gene panel and the evidence drawer, through `GeneProductDetails`). The readers gained `CuratedRecordView.labelBasis`, `CuratedSourceView.labelBasis` and `CuratedSourceView.superclusterKind` (`annotationRecord.ts`) and `PRODUCT_RUNG_SYNTENIC`; no sentence describes a rule. `ruleLinksRender.test.mjs` (15 tests) renders every place over the real SSB001884.1 and Af293 records and derived cases; a follow-up block of `frontendGuidelines.test.mjs` pins each link's condition with 16 mutants.

B. **The counts "without same-strain or same-species donors" are gone from the web.** Deleted: `components/annotation/DonorIndependence.tsx`, the Dashboard card's line, the evidence drawer's lowered-level sentence, `donorIndependence`, `donorIndependenceLine`, `DonorIndependenceView`, `DONOR_INDEPENDENCE_*`, `levelsWithoutDonors`, `levelIndependent` with `LEVEL_INDEPENDENT_*`, `donorIndependence.test.mjs` with its records, and the test in `annotationRecord.test.mjs` that kept them; `annotateStates.test.mjs` now asserts the gene table and the drawer say nothing of it. A scan of `frontendGuidelines.test.mjs` fails the phrase, any of those names, `level_independent`, `level_counts_independent` or `donor_independence` in any non-test file of `web/src` but `types/bgc.ts` (the data contract keeps the fields; no Python change: the report and the exports carry them, BA-8), with 10 mutants. Docs: WB-5, WB-7, `docs/web_app.md`, `docs/bgc_annotate.md` (the T437 web bullet) and `CLAUDE.md`.
