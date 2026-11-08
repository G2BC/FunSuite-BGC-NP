# T771 · The Synteny tab shows the selected source's record beside the figure, and no sentence that explains a rule

**Status:** done (t771-synteny-tab-per-source-record, this commit, off origin/main 86acd5d4; `npm test` 3,382 tests, 3,364 passed, 0 failed, 18 skipped as on the base; `npm run build` clean; headless Chrome on SSB001884.1 and Redulis BGC_036_Redu_c0152 at 1280 and 390 px, light and dark, switching MIBiG -> FunBGCs -> MIBiG entries -> MIBiG with the record following each time and no page scroll sideways; no Python changed, the docs tests `test_features_and_rules.py` and `test_docs_layout.py` pass; not run: the Python unit tier, the Snakemake dry runs (nothing of either changed))

**Feature:** BGC page, MIBiG & FunBGCs Synteny tab (`#/bgcs/<id>?tab=synteny`)

Web · effort M · the user's review of 2026-11-08 on sample SSB001884.1 (a Starship whose BGC matches MIBiG BGC0002173, fumihopasides, S1)

## The user's words (verbatim)

> Mibig and Funbgcs synteny tab
> too much text. Clean it. Business rules are detailed in documentation.
>
> Remove the fixed card with FunBGCeX Similar BGC (FunBGCs database) in bottom. When Mibig is selected, show mibig record info. When FunBGCs is selected, show FunBGCs record info.
>
> Make a review of the web interface to clean it, showing adequately what really means. Business rules can be linked to documentation numbers, but never with long text describing it on the web interface.

The answer to the follow-up question: business rules are linked by a rules page in the app (card T772, last); until it lands a page names a rule by its id as plain text (`rule BM-11`) and never describes it.

## What changed

1. **Inventory and cleaning.** Every sentence the tab drew on SSB001884.1 and on a whole-genome BGC with both sources (Redulis BGC_036_Redu_c0152) was marked as data, a label, a failed tool's one line, or a rule explanation / repetition; the last went (table below). The values stayed: the reference, its compounds, the pairs, identity and coverage, the collinearity numbers, the label.
2. **The fixed card is gone.** `FunbgcsEntryCard` ("FunBGCeX Similar BGC (FunBGCs database)": heading, "FunBGCs entry, not a MIBiG hit", four rows and a three-sentence paragraph about what FunBGCeX does) is deleted. Its entry id, compound and similarity score are rows of the FunBGCs record (the score's tooltip is the method that wrote it); where BGC Annotate holds no row for FunBGCeX's entry (so no figure) the tab shows a small FunBGCs record with the compound and the score.
3. **One record block, the selected source's.** The switch (MIBiG with its KnownClusterBlast tag, MIBiG entries, FunBGCs) decides `SyntenyRecordBlock`, beside the figure from 1024 px (below it on a narrow screen): accession with a link to its page, the label the rule gave it (the recorded sentence is the chip's tooltip), compounds (a hit that may not name the BGC keeps no compound and no similarity, T503), organism and taxon relation, release and status, genes matched one to one, the curated match's account of that database (mean identity, backbone matched, missing reference genes with their roles, and a gene order where the match records no collinearity: the orchestrator's addition, these values left the Step 2 card in T769 and are drawn nowhere else), the BGC's genes paired, similarity, where the reference genes are, collinearity, FunBGCeX's score, the curated label, and whether BGC Annotate names it the analogue. Each row's rule is its id as plain text (`BM-11`, `BA-30`, `BA-31`); the long words of a position basis are the tooltip of the "Gene places" row. The other source's record is not drawn until selected; a source with no record has no button.
4. `utils/syntenyRecord.ts` (pure) joins the existing readers' views and reads no record field; `utils/annotationRecord.ts` `CuratedSourceView` gained `organism` and `relationWords` (the same record's two values, not a new read of a new field). `syntenyCaption` became `syntenyPlaces` (a few words); `MibigEntryParts.tsx` and the two entry headers are deleted; the legend lost its `Query gene:` prefix (the export's legend keeps it); the figure's lane is 300 units wide (it was 340) so the figure and the record fit one row at 1280 px.
5. Docs: `docs/features_and_rules.md` WB-6 (what the tab draws and why, including the facts the dropped caption and the FunBGCeX paragraph held), `docs/web_app.md`, `CLAUDE.md`, the How to Use page.

## Outcome

Sentence inventory (before -> after, counted on the text of the tab from "Compare with" down; a "paragraph" is a text line of 8 words or more, a sentence ends in `.`):

| View | Prose paragraphs | Sentences | Words |
| --- | --- | --- | --- |
| SSB001884.1, MIBiG hit | 6 -> 3 | 11 -> 0 | 370 -> 165 |
| SSB001884.1, FunBGCs | 5 -> 2 | 6 -> 0 | 300 -> 133 |
| SSB001884.1, MIBiG entries | 6 -> 2 | 6 -> 0 | 315 -> 145 |
| Redulis BGC_036, MIBiG hit (weak) | 7 -> 4 | 13 -> 0 | 428 -> 141 |
| Redulis BGC_036, FunBGCs (5 entries) | 11 -> 8 | 6 -> 0 | 351 -> 176 |

(The paragraphs that remain are data lines: the compound names, the collinearity row, the chooser's options.)

Disposition of what the MIBiG-hit view of SSB001884.1 drew:

| Old text | Kind | Now |
| --- | --- | --- |
| "Compare with" and the three buttons with "(KnownClusterBlast hit)", "(matched by BGC Annotate)", "(entries matched by BGC Annotate)" | label | the same switch; only "(KnownClusterBlast)" stays, to tell the two MIBiG sources apart |
| Heading "MIBiG Synteny: fumihopaside A/compound 3/..." | data (compound) | "MIBiG record", the compound is a row |
| Chip "Curated match", pill "100% KnownClusterBlast similarity" | label, data | chip and a row |
| The compound again as a paragraph under the heading | repetition | gone |
| "A MIBiG 5.0rc1 (pre-release) reference matches this BGC's genes (one-to-one, with a core gene and enough ...)" | rule explanation | gone (the chip's tooltip; rule BM-11) |
| "4 of the reference's 4 genes matched one-to-one; 4 of the 6 genes of the BGC's core extent paired (over all 19 genes ...); a core gene was among the paired genes." | data in a sentence | rows: Genes matched, BGC genes paired, Core gene |
| "Checks not met: ..." (weak hit) | data | a row with rule BM-11 |
| "BGC Annotate names ... 2 other references also qualify. This is similarity of gene content, not an identification of the cluster." | repetition and rule explanation | one row, "BGC Annotate: analogue for this cluster" (N-1 in the documentation) |
| "Collinearity: |tau| 1.00 ... (FunSuite heuristic: curated collinearity)" | data | a row; the method is the tooltip, `rule BA-30` |
| "MIBiG Entry" link, Export | label | link on the accession; Export in the record's header |
| Figure, ruler, gene names, identities | data | unchanged |
| Legend "Query gene: Scaffold biosynthesis (BGC Annotate)" x3 | label | the role words, no repeated prefix |
| Caption "4 KnownClusterBlast gene pairs, listed in scoring order ... The percentage is DIAMOND identity." (6 sentences) | rule explanation, repetition | gone; one row "Gene places" (the frame, or "gene order only"), what the basis means is its tooltip, the rest is WB-5 |
| Card "FunBGCeX Similar BGC (FunBGCs database)" (heading, chip, 4 rows, 3 sentences) | repetition (the entry is on the FunBGCs source), rule explanation | gone; id, compound and score are rows of the FunBGCs record |
| FunBGCs view: header line `FBGC00466 · organism · release · positions ... · FunBGCeX's own call`, "N entries matched, best first", the unmatched-genes paragraph (2 sentences) | data, label, explanation | record rows; the count is in the chooser's label; the unmatched genes keep their list behind a disclosure and lose the paragraph |
| "Query Gene Not in This BGC" with a 2-sentence paragraph, "No Gene Pairs Recorded" with a paragraph | failed / absent data, explanation | a one-line heading with the list; one short line ("FBGC00058: no gene pairs recorded.", "...pairs recorded in a shape this page does not read (...)") |

Verification: see the commit message and the final report (npm test, build, headless Chrome on SSB001884.1 and Redulis BGC_036 at 1280 and 390 px, light and dark, switching MIBiG -> FunBGCs -> MIBiG entries -> MIBiG).
