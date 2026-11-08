# T769 · The BGC page's Step 2 (BGC Annotate) and Step 3 (Chemical Structure) tabs draw data, not rules and not another tab's text

**Status:** done (t769-bgc-tabs-annotate-and-structure-less-text, this commit, off origin/main 86acd5d4; `npm --prefix web test` 3,371 tests, 3,353 passed, 0 failed, 18 skipped as on the base; `npm --prefix web run build` clean; the headless-Chrome pass of the review's shared rules on SSB001884.1 and Af293 at 1280 and 390 px, light and dark, with the screenshots read; no Python changed (the docs tests `test_features_and_rules.py` and `test_docs_layout.py` pass). Not done: the rule ids are plain text nowhere on the pages yet (T772 turns an id into a link); the per-database account of a curated match is no longer drawn anywhere until the synteny card places it under the selected reference)

**Feature:** Web (the BGC page)

Web · effort M · depends on: the user's review of 2026-11-08 (verbatim below), T764-T768 (the same review's other cards) · T771 (synteny: the reference's own record) and T772 (the rules page in the app) build on it

## The user's words (2026-11-08, on sample SSB001884.1)

> Step 2 BGC tab: too much repetitive text. Clean it. Business rules are detailed in documentation. Dont't repeat text related to other tabs.
>
> Step 3 BGC tab: too much text. Clean it. Business rules are detailed in documentation. Dont't repeat text related to other tabs.
>
> Make a review of the web interface to clean it, showing adequately what really means. Business rules can be linked to documentation numbers, but never with long text describing it on the web interface.

## What was done

Inventory first, on the real trees: SSB001884.1 (a Starship; a curated S1 match to BGC0002173 and FBGC00466, three curated compounds) and Af293's `BGC_044_NC_007199.1` (37 genes, the gliotoxin region), `BGC_015_NC_007196.1` (Assembled, two cores, an analog hit and a hint) and `BGC_039_NC_007199.1` (a RiPP). Each tab was rendered in headless Chrome and every visible text block read; each was marked a **value**, a **label**, the **short line of a failed tool** (kept, decision 73), an **explanation of a rule** (removed: `docs/features_and_rules.md` holds it) or a **repetition** of another tab or of the same tab (removed).

| Tab / state | Prose lines before | after | Words before | after |
|---|---|---|---|---|
| Step 2, SSB001884.1 (19 genes, S1 match) | 37 | 15 | 460 | 102 |
| Step 2, Af293 BGC_044 (37 genes) | 16 | 11 | 138 | 67 |
| Step 2 drawer, SSB001884.1 gene g00160 | 67 | 29 | 1,001 | 239 |
| Step 2 drawer, Af293 gene AFUA_6G09440 | 34 | 18 | 417 | 125 |
| Step 3, SSB001884.1 (curated structure of record) | 29 | 2 | 404 | 17 |
| Step 3, Af293 BGC_015 (Assembled, hint, analog) | 21 | 10 | 326 | 124 |
| Step 3, Af293 BGC_044 (Class only, mixed locus) | 18 | 10 | 255 | 79 |

("Prose line" = a visible text block of five words or more, `sr-only` text and `aria-hidden` excluded; SMILES lines and values are not prose.) Page height, SSB001884.1: Step 2 3,730 -> 3,050 px, Step 3 3,390 -> 2,508 px; no sideways scroll at 390 px in light or dark.

**Step 2, BGC Annotate.** Removed: the "Genes of unknown role" sentence (the role chips give it), the "Ran on this cluster" annotator list, the zero levels (E2 0, E4 0), the *Curated analogue* block with its two "Also qualifies" lines and the sentence that it is similarity, the curated-match note, flags and the two databases' accounts (organism, genes matched, backbone, missing genes, order: 6 lines each), the second GenBank card and the sentences that no GenBank is listed (the two files are one strip, drawn only for a file a listing holds), the source line "No name found" under "hypothetical protein". Drawer: the recorded summary sentence, the meaning of a role and the definition of a level, "Written before the EC consensus", "The record gives no reason", "No reaction class recorded (only an E1 reference gives one)", "Reconciliation set no flag", the whole *Annotators* section (searched / did not search / not run / "Decided by"), the sentence under the evidence rows, the "not recorded" lines of a report written before vocabulary 1.9.0, the state of each tool of the localization annotator, the secretion class's meaning and hint note, the Fast model's reach and the GPI proxy's record and calibration disclosure. Kept: every value, the failed-annotator line, the one-line curated match (label, entries with their release, compounds).

**Step 3, Chemical Structure.** Removed: the join's reason and the "benchmark / not sent to an external service" sentence, the *Curated chemistry* heading, the headline, the whole curated-match block (the Annotate tab's), the per-compound "Drawn by PIKAChU ... FunSuite draws nothing itself", "the structure of the compound in its active MIBiG entry", "No evidence method is recorded", ", no reference recorded" and "Named by" when it only repeats the source; in the predicted pane the mixed-locus and "predates the routing" sentences, "The Chemical Structure step recorded N problems", the partial-structure meaning, consequence and flag provenance (now the tooltip), the BGC-MAP tile and its second caveat, the BGC-MAP description and the verdict word chosen in the browser by a threshold ("Putative / Moderate / High Cross-Modal Alignment", which contradicted the caveat that the correctness is not measured), "No structure is predicted for the Assembled cores ...", the "No structure is recorded for it" line of the analog hit, the hint's explanation, "Hint, not a prediction" label, "No scorer or service was run on it", "Recorded reason", the "Click any module" line, the RiPP card's two hypothesis sentences and FunBGCeX's "what the call is" paragraph, and the core table's columns no core has a value for (KS subtype, integrity, A-T modules, reason). The structure of record is said once (one heading with the entries of the match); the reason that decided the route is said once (the row of the table that holds it is marked "(decided the route)", else "Decided by").

The rule each removed sentence stood for is in `docs/features_and_rules.md`; three facts the document lacked were added (BA-25: the Fast model's reach, DeepLoc's apart class, the optimism of the GPI proxy's PPV; CS-15: what FunBGCeX's RiPP call is and that the hunter's family and boundary are unbenchmarked regular-expression hypotheses with a linear core-peptide product). `docs/web_app.md` and `CLAUDE.md` describe the cleaned tabs.

## Pins

- `frontendGuidelines.test.mjs`: the T175, T203, T231, T236, T281, T368, T372, T430, T432, T455, T505, T509, T600, T602, T606, T621 scans were rewritten to the new shapes (each with its mutants), and a new block, "The BGC page's Step 2 and Step 3 tabs draw no explanation of a rule and no text that is another tab's", fails each removed sentence (about 40) in a component of the two tabs and each repetition (the curated match on the Structure tab, the structure of record twice, the GenBank files in two cards, the BGC-MAP score twice), with 15 mutants.
- `annotateStates`, `resultStates`, `curatedChemistry`, `curatedChemistryRender`, `structureOfRecord` and `finalOutputFiles` tests follow (the render tests assert the removed sentences absent over the real records).

## Hand-off and what is left

- **T771 (synteny):** the per-database account of a curated match (organism and taxon relation, matched genes and identity, backbone, missing genes with roles, gene order, why not a better label) is no longer drawn on the Annotate or the Structure tab; the old JSX (`SourceAccount` in `BgcAnnotationCard.tsx`) is in the parent commit and `CuratedSourceView` in `annotationRecord.ts` still holds every value. The synteny tab is where it belongs ("When MIBiG is selected, show the MIBiG record info").
- **T772 (rules page):** where a sentence was removed for a rule, nothing names the rule on the page yet; the ids to link are BA-5, BA-11, BA-21, BA-25, BA-31 to BA-37, CS-4, CS-5, CS-8, CS-9, CS-12, CS-15, CJ-1, CJ-2.
- The readers keep constants no component draws now (`SUPERSEDED_WORDS` was deleted; `MIXED_LOCUS_NOTE`, `routeExplanation`, `ANALOG_NO_STRUCTURE`, `HINT_MEANING`, `HINT_DRAWN`, `HINT_NOT_DRAWN`, `FUNCTION_WITHHELD_NOTE`, `GENE_EVIDENCE_SCOPE`, `GENE_PRODUCT_ROWS_TOGETHER`, `LOCALIZATION_FAST_MODEL_NOTE`, `SECRETION_HINT_NOTE`, `GPI_PROXY_*`, `curatedHeadline` and its labels): their tests compare them with the docs and still pass; deleting them is a mechanical clean-up for T772.
- The per-gene "CoreFinder: other (sequence scope)" line under every gene of a Gene Prediction dataset is a value (a label per gene) and stays; the scope suffix is the same in every row (a table-level fact) and could move to the table's heading.
