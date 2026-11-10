# T772b · Rule ids become links, the pages not yet reworked are cleaned, and five cells and columns of the review are fixed

**Status:** in progress (t772b-web-review-rule-links; started 2026-11-08 by an agent a usage limit stopped, finished 2026-11-10)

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
