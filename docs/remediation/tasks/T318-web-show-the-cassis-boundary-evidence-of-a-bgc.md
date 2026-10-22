# T318 · Web: show a BGC's CASSIS boundary evidence (antiSMASH's own CASSIS and cassis.pl)

**Status:** done (t318-cassis-boundaries-card, <this commit>, on `t318-cassis-evidence-display-proposal` ce698b88; web 1191 pass + 18 skipped of 1209 (base 1143: 1125 + 18), 62 of them the new helper's (59 mutants) and 4 the new guideline block's, `tsc` + build, ruff 0, pytest 5381 passed; headless Chrome 155 base against branch, 112 BGC-page states: 64 states of BGCs with no list, 18,704 element boxes, none moved, text of main equal; 48 states of BGCs with the collapsed card, 23,256 boxes, none moved but by the card's own height + 24 px; real Tab / Shift+Tab / Enter / Space / ArrowDown at 1280, 390 and 320 px; not verified: Firefox, Safari, a screen reader, a touch device)

**Feature:** Step 1: one run per tool (follow-up of T259)

Web (BGC page) · effort M · depends on: T259 (and T260 for the policy it writes) · spec: decision 35 (`docs/remediation/README.md`), `docs/data_dictionary.md` §2.A (written by T259), `docs/bgc_mining.md` §2.1 "Reading antiSMASH 8 output"

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the decision and sections named above and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 42)

- The sheet's answer A, "Show them" (not "Not now"). The sheet asked the user to say where and how in its note, and the note
  was left empty, so choices 1 to 3 of this card are not decided: the Task card applies as written, step 1 included (propose the
  display with screenshots and stop for the user's answer), then steps 2 and 3.
- Choice 3 says not to suggest that one prediction is right "unless T260 recorded such a policy": card T369 (C231, decision 42)
  records one, the consolidation keeps the prediction with the most genes. A display drafted after T369 says which prediction
  the consolidation kept, in the record's words.

## Decided (the user, 2026-10-22)

The user answered step 1's four questions, all as recommended:

1. **Where:** Option 1, a collapsible card between the track card and the tab strip, shown only when the BGC has a list. The island,
   Track 3 and the Tool Consensus Matrix stay as they are.
2. **Which:** the kept predictions are visible; the rest sit behind a disclosure per anchor with their count.
3. **Collapsed or open:** the card starts collapsed, with its one-line counts.
4. **Span strips:** yes. HTML strips on the BGC's span as a common axis; antiSMASH's own CASSIS solid, `cassis.pl` a dashed outline,
   told apart by words too, never by colour alone.

## Why this card exists (found while running T259, 2026-10-20, base `t258-…` 3d31f7a)

T259 reads every CASSIS prediction of a BGC's borders into `ConsolidatedBGC.cassis_boundary_evidence` (`CassisBoundaryEvidence`, typed in `web/src/types/bgc.ts`): antiSMASH's own CASSIS (`--cassis`, the default `full` profile since T258, `method: upstream:antismash-cassis@8.0.4`) and each `cassis.pl` cluster (`upstream:cassis@<commit>`). No page reads the list. The genomic track still draws its "CASSIS Co-regulated Island" from `cassis_boundaries` (`web/src/components/visualizer/GenomicTrackCanvas.tsx`), which holds only the first `cassis.pl` prediction, so with the default profile the predictions antiSMASH's CASSIS made (11 on Af293 chromosome 6, up to 3 per BGC, plus 1 from `cassis.pl` on the gliotoxin BGC) are in the dataset and invisible. Showing them needs choices T259 did not make:

1. Where: Track 3 beside the tool bars, the island box (one per prediction, or the one T260's policy prefers), the Evidence/Mobilome tab as a table, or more than one.
2. Which: every prediction, or only the ones antiSMASH kept in its region (`in_antismash_region`), with the dropped ones (`false`, e.g. the best prediction for `AFUA_6G03480` that lies inside its alternative) behind a disclosure.
3. How the two implementations are told apart in words (the `method`), never by colour alone, and how two disagreeing predictions of one anchor read (`AFUA_6G09660`: antiSMASH `AFUA_6G09560`-`AFUA_6G09710`, `cassis.pl` `AFUA_6G09630`-`AFUA_6G09785`), worded from the record (T125's rule), without suggesting one is right unless T260 recorded such a policy.

## Task card

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx` and/or a new component under `web/src/components/`, a pure helper under `web/src/utils/` (the one reader of `cassis_boundary_evidence`) with its `web/src/tests/*.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`, `docs/data_dictionary.md` (only if a field is added), `README.md` (web section).

Do:
1. Propose the display (the three choices above) with screenshots of a draft at 1280 and 390 px, light and dark, on the T259 measurement sample (`funsuite consolidate` over T258's `full` tree of `NC_007199.1`, with and without the `cassis.pl` run of `tests/fixtures/cassis`), and stop for the user's answer.
2. Build it: a pure helper reads the list (and nothing else does), the words come from the record, every AGENTS.md rule holds (dual theme, 3:1 / 4.5:1, 12.33 px floor in SVG text through the T187/T197 contract, keyboard and focus rules of the track, 390 / 320 px fit), and a report without the list (`[]`) shows what it shows today.
3. Extend `frontendGuidelines.test.mjs` and render the BGC page in headless Chrome (base against branch, the page at rest unchanged where the list is empty).

Verify:

```bash
npm --prefix web test && npm --prefix web run build
python -m pytest -m "not integration" -q
```

Done when: a BGC page shows every CASSIS prediction the report lists for the BGC, with its anchor, borders and method, as the user chose.

## Step 1: the proposal (2026-10-22, nothing is built)

Written against `origin/main` `03395c26`. Read from real reports with `jq` (T369's `full` trees: Af293 chromosome 5 `NC_007198.1` with
the xanthocillin ICS anchor, chromosome 6 `NC_007199.1` with `cassis.pl` run on six anchors, `GCF_000585535.1`; and T395's default
chromosome 6) and from the built app in headless Chrome 155 at 1280, 390 and 320 px, light theme (dark was not rendered: nothing is
built yet to look at).

### What the reports record (the sizes that decide the design)

| Report | BGCs with a list | Predictions | antiSMASH kept / dropped | `cassis.pl` | Most for one BGC | Most for one anchor |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| chr 5 (`full` + 2 `cassis.pl` clusters) | 9 of 9 | 61 | 9 / **50** | 2 | **42** (BGC_009) | **42** (`AFUA_5G15060`) |
| chr 6, default profile (no `cassis.pl`) | 6 of 9 | 11 | 10 / 1 | 0 | 3 | 2 |
| chr 6, plus `cassis.pl` on 6 anchors | 7 of 9 | 19 | 10 / 1 | 8 | 5 (BGC_007, 3 anchors) | 4 (`AFUA_6G03480`) |
| `GCF_000585535.1` (`cassis.pl` only) | 13 of 45 | 23 | none | 23 | 4 | 4 (`A1O5_01018`) |

- antiSMASH's `filter_subregions` keeps the **widest** prediction of an anchor, not the best one. On chr 5 BGC_009 it kept
  `3,845,841-3,944,487` (26 genes, "alternative prediction (21)") and dropped 41 others, among them the one it calls "best
  prediction (most abundant)" (`3,886,790-3,900,558`, 4 genes). A list that put the kept one first and called it "the" prediction
  would mislead; the `note` is shown as written.
- Only some records say what FunSuite did with them. The prediction FunSuite **kept** for an anchor (T369, decision 42,
  `funsuite-heuristic:most-genes`) is not marked on the record: it is on the tool predictions. For `cassis.pl`: the CASSIS tool
  prediction's `metadata.boundary_selection` (`kept`, `kept_rank`, `kept_genes`, and `candidates[]` with every cluster's
  `result_dir`, `genes` and `abundance`), joined to the record by `source_id` = `original_id` and `metadata.result_dir`: exact. For an
  ICS anchor delimited by antiSMASH's CASSIS: the icsBGC tool prediction (`boundary_selection`, `boundary_rank`,
  `boundary_start_gene`, `boundary_end_gene`, `core_genes`), joined by anchor, method and border genes: exact except where two
  co-anchors of one locus share borders, where the helper says nothing. A record that does not join says nothing about "kept". No contract change is needed; if the join is judged too fragile, the alternative is one new field
  on `CassisBoundaryEvidence` (`models.py` -> `bgc.ts` -> dictionary -> `dataIngestion.test.mjs`), which this proposal does not need.
- The two implementations record different numbers and the page must not set them side by side as one score. antiSMASH: `abundance`,
  `motif_score` (a string such as `"1.2e+01"`), `motif_left` / `motif_right`, `genes`, `note`, `subregion_number`. `cassis.pl`:
  `motif_scores` per border motif (an E-value each, with its own `motif_score_type`), `upstream_border_motif`, `promoter_count`, and
  the gene count and abundance only in the CASSIS tool prediction's `boundary_selection.candidates`.
- Two predictions of one anchor that disagree are real: chr 6 `AFUA_6G09660` is `AFUA_6G09560 .. AFUA_6G09710` for antiSMASH
  (`2,327,495-2,367,679`, 16 genes) and `AFUA_6G09630 .. AFUA_6G09785` for `cassis.pl` (`2,346,513-2,406,212`, 17 genes); chr 5
  `AFUA_5G02660` (xanthocillin) is `AFUA_5G02610 .. AFUA_5G02670` (8 genes) for antiSMASH and `AFUA_5G02610 .. AFUA_5G02690` (9 genes) for
  `cassis.pl`.

### What the BGC page shows today

- **The island** (Track 1, `GenomicTrackCanvas.tsx`): one dashed rose box and the caption "CASSIS Co-regulated Island [87.6 kb]",
  drawn from `cassis_boundaries`, which is the **first** `cassis.pl` prediction of the BGC. With antiSMASH's CASSIS alone (`cassis.pl`
  runs only for anchors the user types and for ICS anchors antiSMASH did not seed, decision 35) there is no island at all: 0 of the 9
  BGCs of the default chr 6 report have one, 6 of them have predictions. On chr 6 BGC_007 the island is `AFUA_6G09610`'s; `AFUA_6G09660`'s is not drawn.
- **Track 3**: a row per tool, a bar per tool prediction. The CASSIS row is `cassis.pl`'s kept cluster per anchor; antiSMASH's own CASSIS
  has no row; the ICSBGC row of an ICS locus carries antiSMASH's CASSIS span (chr 5 BGC_004: ICSBGC `685,654-700,845` and CASSIS
  `685,654-705,415`, both for `AFUA_5G02660`, not told apart on the figure except by the bar's tooltip). Two bars of one row that overlap
  are drawn over each other (chr 6 BGC_007's two CASSIS bars share 15 kb as one darker band).
- **Tool Consensus Matrix tab**: the same tool predictions as table rows, with the method in the "Boundaries" cell.
- **BGC Annotate tab** (only when BGC Annotate ran; read from `antismash_harvest.py`, a real `bgc_annotate.json` and
  `BgcEvidenceRows.tsx`, not rendered): antiSMASH's CASSIS predictions, and only those, as generic BGC-level evidence rows
  (`cassis_motif`, "Evidence about the cluster as a whole", behind an annotator/feature-type button). Not boundary-specific; T352 is
  working in that tab, so nothing here touches it.
- **Mobilome tab and the gene panel**: nothing about CASSIS.
- **The tab strip is 2,079 px wide at 1280 px** (1,883 at 390 and 320 px): it scrolls at every width and the last tabs are never in the
  first screenful. A new tab would sit among the last ones.

### What every option shows (the content is the same; the options differ in where)

- One entry per prediction, grouped by anchor gene (locus tag; a button that opens the gene in the gene panel through
  `selectGeneAndShow` when the gene is in the BGC, as the Mobilome tab's first-gene link does), antiSMASH's next to `cassis.pl`'s:
  the implementation **in words** ("antiSMASH's own CASSIS", "cassis.pl, standalone") from `method` mechanically, the `method` label
  as written, the span (1-based inclusive, with its length), the two border genes, the gene count where the producer recorded it
  ("not recorded" otherwise), and a status sentence. Never colour alone: the strip is solid for antiSMASH and dashed-outline for
  `cassis.pl`, and the words say it too.
- Status sentences, each the record's or a fixed sentence the helper pins against `docs/data_dictionary.md` §2.A:
  - antiSMASH, `in_antismash_region: true`: "Kept by antiSMASH as subregion 5 of region004."
  - antiSMASH, `false`: "Not kept by antiSMASH: it lies inside a larger prediction for the same anchor."
  - `cassis.pl` kept / not kept, antiSMASH pick for an ICS anchor: "Kept by FunSuite as this anchor's CASSIS prediction (FunSuite
    heuristic: most genes, rank 2 in cassis.pl's order)" / "Not kept: another cluster of this anchor has more genes (FunSuite heuristic:
    most genes). Boundary evidence only." / "Kept by FunSuite as this anchor's icsBGC locus (...)".
  - Two implementations on one anchor with different border genes: "The two implementations name different border genes. Both are
    listed as recorded; this list does not rank them." (Same border genes: said as a fact, not as agreement.)
- A header line: "Boundary evidence from Step 1. This list adds no tool to the consensus tier" (the kept predictions are also tool predictions,
  in the matrix), and the BGC span the strips use as their axis.
- **Which**: every prediction is reachable, but the default view is the ones **somebody kept** (antiSMASH in its region, FunSuite by its rule).
  The rest, antiSMASH's dropped ones and `cassis.pl`'s other clusters, sit behind a disclosure per anchor with their count ("41 other
  predictions for AFUA_5G15060, inside the one antiSMASH kept"), as a scrollable table (`role="region"`). A flat list would put 42
  entries on chr 5 BGC_009, so the card's choice 2 is "kept ones visible, the others behind a disclosure".
- Details per entry (a disclosure): the `note` as written, antiSMASH's abundance, motifs and `motif_score` or `cassis.pl`'s border motifs
  and E-values, each under its own caption from the record (`motif_score_type`) or the dictionary, no shared "score" column, no sort by score.
- Every prediction also gets a **span strip**: the BGC's span as a common axis (widened to the predictions if one lies outside it, never
  clipped), a bar for the prediction, `role="img"` with an `aria-label` that says the same numbers. It is what shows a disagreement at a
  glance, and it is HTML (percent widths), so none of the track's SVG text, export and layout contracts apply to it.
- Report without the list (`[]`, older reports, other profiles): nothing is added; the page is what it is today.

### Option 1 (recommended): a card under the track, above the tab strip

A collapsible card between the track card and the tab strip, shown only when the BGC has a list. The header is one line with the
counts from the record and is always visible, so the evidence is on the page without a click and next to the figure it describes
(sketched expanded; strips are to scale on the axis of the BGC's span):

```
 [ track card, unchanged ]
 +-------------------------------------------------------------------------------------+
 | v CASSIS boundaries: 5 predictions for 3 anchor genes (antiSMASH 3, cassis.pl 2)    |
 +-------------------------------------------------------------------------------------+
 | Boundary evidence from Step 1. This list adds no tool to the consensus tier.        |
 | Axis: BGC_007_NC_007199.1, 2,273,973-2,410,042 (136.1 kb)                           |
 |                                                                                     |
 | Anchor AFUA_6G09610   2 entries, same border genes (drawn in full in the app)       |
 |                                                                                     |
 | Anchor AFUA_6G09660                                                                 |
 |  [antiSMASH's own CASSIS]  upstream:antismash-cassis@8.0.4                          |
 |  |....................###############...............|   (solid bar)                 |
 |  2,327,495-2,367,679 (40.2 kb)  AFUA_6G09560 .. AFUA_6G09710  16 genes              |
 |  Kept by antiSMASH as subregion 5 of region004.                      [Details v]    |
 |  [cassis.pl, standalone]   upstream:cassis@aacb854                                  |
 |  |...........................======================.|   (dashed outline bar)        |
 |  2,346,513-2,406,212 (59.7 kb)  AFUA_6G09630 .. AFUA_6G09785  17 genes              |
 |  Kept by FunSuite as this anchor's CASSIS prediction (FunSuite heuristic: most      |
 |  genes).                                                             [Details v]    |
 |  The two implementations name different border genes. Both are listed as recorded;  |
 |  this list does not rank them.                                                      |
 |                                                                                     |
 | Anchor AFUA_6G09770   1 entry (antiSMASH)                                           |
 +-------------------------------------------------------------------------------------+
 [ tab strip, unchanged ]
```

- **At 390 / 320 px**: the card is one column and each entry a stacked block (badge and method, strip full width, span, borders, genes,
  status, Details); groups follow the start of their first prediction; the dropped-predictions table scrolls sideways inside its own labelled region. Collapsed by default, so the page
  grows by one header row; expanded, BGC_007's five entries are about five stacked blocks. 1 px of the strip is about 450 bp for a
  136 kb BGC; a one-gene prediction is still at least a 4 px bar.
- **Cost: M**, no contract change, no change to the track, its export or the Tool Consensus Matrix. Files: a pure
  `web/src/utils/cassisBoundaries.ts` (the one reader of `cassis_boundary_evidence` and of the `boundary_selection` of the CASSIS and
  icsBGC predictions; a scan fails any other reader) with `cassisBoundaries.test.mjs` run over a small real-record fixture cut from the
  three reports above and over mutants, a component `web/src/components/inspector/CassisBoundariesCard.tsx`, one element in
  `web/src/pages/VisualizerPage.tsx`, `frontendGuidelines.test.mjs` (semantics, ring, dual-theme colours of the strip at 3:1, no opacity,
  `flex-wrap` and `[overflow-wrap:anywhere]` for recorded strings, T205's rule), `README.md` (web section). Headless-Chrome render
  matrix: chr 5 BGC_009 (42), chr 6 BGC_007 (5, two anchors in disagreement), chr 5 BGC_004, GCF BGC_007 (4 for one anchor) at 1280,
  390 and 320 px, light and dark, base against branch (a BGC with no list must be pixel-identical).

### Option 2: the same content in a new tab

"CASSIS Boundaries" in the inspector strip with the count as its badge, only when the BGC has a list. The page at rest is unchanged
everywhere (no new row between card and tabs), and the content has the full tab width.

```
 [Step 2..5 tabs][Gene & Domain Features 37][Mobilome][Tool Consensus Matrix 8][CASSIS Boundaries 5][MIBiG Synteny]
  ^ the strip is 2,079 px wide at 1280 px and shows 1,210 of them: this tab is off-screen without scrolling it
```

- **At 390 / 320 px**: the content reads as in Option 1; the tab is reached by scrolling a 1,883 px strip (its last tabs already are).
- **Cost: M**, the same files minus the card's place (a tab entry and `TabId` in `VisualizerPage.tsx`). It needs a pointer to be found:
  a one-line note under the BGC id in the track card ("5 CASSIS predictions: see the CASSIS Boundaries tab") with a button that sets the tab, or
  the tab placed first (before the Step tabs), which moves every other tab. Hence the recommendation of Option 1.

### Option 3: brackets on the track, plus the words of Option 1 or 2

The island's one box becomes one bracket per **kept** prediction (the dropped 41 of BGC_009 are not drawn), stacked in lanes under
Track 1, dashed for `cassis.pl` and solid for antiSMASH; the anchor and the length are the label where there is room.

```
 TRACK 1: CONSOLIDATED CONSENSUS ARCHITECTURE
   [##][#][#]  [#]  [##][#][#][##]  [#][#]   [#]  [##]    (genes; not to scale)
   [- - - - - - - - - - - - - - - - -]  cassis.pl   AFUA_6G09610   87.6 kb
   [-------------------------------]    antiSMASH   AFUA_6G09610   87.6 kb
          [---------------]              antiSMASH   AFUA_6G09660   40.2 kb
                [- - - - - - - - - - - - - -]  cassis.pl  AFUA_6G09660  59.7 kb
```

- **At 390 / 320 px**: the canvas is 314 units at 390 px (about 240 at 320 px); the labels do not fit and are left out (the track never shrinks text), so the
  brackets carry no words and a hover title is not available on a touch screen: the words must come from Option 1 or 2 anyway.
- **Cost: L to XL**, on top of Option 1 or 2: `GenomicTrackCanvas.tsx` and `utils/trackLayout.ts` (lane packing, `trackRows`, label placement
  through the T169/T178/T197 helpers, with oracles and mutants in `trackLayout.test.mjs`), the T202 reference-frame instance of the
  export, legend entries, the keyboard and tab-stop rules of the track, and the render matrix of T169 to T202 over the three reports. It
  also changes the pixel layout of every BGC that has a list. Worth doing only after the list exists and the user finds the figure
  missing; it is a separate card then.

### Recommendation

**Option 1, with the span strips, collapsed by default and showing the kept ones; the island and Track 3 stay as they are.** It is the
only option that puts the evidence next to the figure without pressure on a tab strip that already overflows, costs one component and one
helper, changes nothing for a BGC without a list, and carries every word from the records. Option 3's figure can follow as its own card.

Answers wanted from the user (each has a default, Option 1 as written):

1. Where: Option 1 (card under the track), 2 (tab) or 3 (figure plus words)?
2. Which: kept ones visible and the rest behind a disclosure per anchor (default; the only readable choice for chr 5 BGC_009's 42), or all flat?
3. The card starts collapsed with its one-line counts (default; the page is already long at 390 px) or open?
4. The span strips (default: yes) or text only?

Not covered, noted: the island's caption says "Co-regulated Island" for what is the first `cassis.pl` prediction of the BGC; once the list is
there that is a one-of-several box, and giving the box an accessible name (`<title>`) that names its anchor and method is a small add-on
that changes no pixel; BGC Annotate's `cassis_motif` rows duplicate antiSMASH's predictions in another tab (T352's area, left alone).
No follow-up card was needed (T416 stays unused): nothing here needs a new field.

## Outcome

Step 1 done on 2026-10-22: the proposal above (three options, sketches, a recommendation and four questions). The user chose on 2026-10-22, all as recommended (section "Decided (the user, 2026-10-22)"). Steps 2 and 3 done the same day on `t318-cassis-boundaries-card`.

**Built (exactly the proposal's Option 1).** `web/src/components/inspector/CassisBoundariesCard.tsx`, one element in `web/src/pages/VisualizerPage.tsx` (between the track card and the tab strip, `key` = the BGC, so it starts collapsed for every BGC; `selectGeneAndShow` is the anchor button's handler), and `web/src/utils/cassisBoundaries.ts`, the ONE reader of `cassis_boundary_evidence` and of the `boundary_selection` metadata of the `CASSIS` and `icsbgc` tool predictions (a scan of `frontendGuidelines.test.mjs` fails any other reader of those fields). No contract change (`models.py`, `bgc.ts` and `dataIngestion.test.mjs` untouched); a BGC with no list (`[]`, absent, not a list) renders nothing.

- The collapsed header is one button in an `h3`: `CASSIS boundaries: 5 predictions for 3 anchor genes (antiSMASH 3, cassis.pl 2)`. Open: the fixed sentence that the list is boundary evidence from BGC Mining and adds no tool to the tier or border, the axis (the BGC's span, widened and never clipped when a prediction lies outside it, and said so), a legend, then one section per anchor gene (a button that opens the gene in the gene panel).
- Each kept prediction is one block: the implementation in words from `method` (`antiSMASH's own CASSIS`, `cassis.pl, standalone`, any other label as recorded) as a solid or dashed chip, the `method` label, a span strip on the common axis (HTML, `role="img"` named by the same numbers; antiSMASH a solid bar, cassis.pl a dashed outline), span with length, border genes, gene count (antiSMASH's `genes`; cassis.pl's from the matching candidate of its `CASSIS` tool prediction's `boundary_selection`, else `not recorded`), what happened to it in sentences, and its details behind a button under the captions of its own implementation (antiSMASH `abundance`, border motifs, `motif_score` as the sum of the two border motifs' E-values, `location`; cassis.pl border motifs with the record's own `motif_score_type`, abundance from its tool prediction; never a shared score column or a sort by score).
- **Shown vs set aside.** An entry is shown unless a record says it was set aside: antiSMASH `in_antismash_region === false`, or a `cassis.pl` cluster that is not the one the anchor's `CASSIS` tool prediction names in `boundary_selection.kept`. Set-aside entries are behind `41 other predictions for AFUA_5G15060` per anchor with who set them aside (`antiSMASH dropped 41`; `1 cassis.pl cluster not kept by FunSuite`), as a table in a labelled scroll region (`max-h-96`, T154) whose rows open their details below the table (T236's pattern).
- **FunSuite's pick (T369) is told only where the record says it:** `Kept by FunSuite as this anchor's CASSIS prediction (FunSuite heuristic: most genes; rank 2 in cassis.pl's order).` from the `CASSIS` tool prediction of the entry's `source_id` (the entry's `result_dir` equals `kept`; the rank only when `kept_rank` agrees), and `Kept by FunSuite as the icsBGC locus of this anchor (...; rank 2 in antiSMASH's order).` for the antiSMASH entry an `icsbgc` locus took (anchor = the locus's first non-co-anchor core gene, same `boundary_method`, same border genes, and only when exactly one entry fits). An entry that does not join says `Whether FunSuite kept it is not recorded.` (or `... antiSMASH kept it ...`) and is shown. The old T369-base reports therefore degrade truthfully (23 of 23 GCF predictions shown, each saying so).
- **Two implementations on one anchor:** `The two implementations do not name the same border genes. Both are listed as recorded; this list does not rank them.` (any difference of the border pairs of the shown entries, partial overlaps included) or, where equal, `Both implementations name the same border genes: X and Y.` as a fact. Nothing suggests one is right.

**Verified.** `npm --prefix web test`: 1209 tests, 1191 pass, 18 skipped (the base's 1143 / 1125 / 18), `npx tsc` and `npm run build` clean, `ruff check src workflow tests` clean, `python -m pytest -m "not integration" -q` 5381 passed (no Python file changed). `cassisBoundaries.test.mjs` (62 tests) runs the helper over `cassisBoundaries.records.json`, REAL records cut from T369's `full` consolidations (chr 5 BGC_009: 42 predictions, 1 kept, 41 dropped; chr 5 BGC_004: both implementations on the xanthocillin anchor with the icsBGC join; chr 6 BGC_007: same borders, different borders, one implementation; chr 6 BGC_003: a dropped best prediction; GCF_000585535.1 BGC_007: four cassis.pl clusters; chr 6 BGC_002: no list), every oracle read off the raw records, over hand-written records (malformed list, unrecorded status, joins that do not fit, widened axis, numeric strings, a third implementation) and over 59 mutants of the module; it also reads the model, both parsers, the TypeScript interface and `docs/data_dictionary.md` 2.A so the keys and the fixed sentences cannot drift. The helper also ran over every BGC of the seven T369 trees (chr 5, chr 6 with and without cassis.pl, GCF_000585535.1, each base and branch) with no exception and every entry accounted for once. `frontendGuidelines.test.mjs` has a block (4 tests, 61 mutated sources): the one-reader scan, the page wiring and placement, nothing rendered for a BGC without the list, the semantics (an `h3` holding the disclosure button, a real table with caption and scoped headers in a labelled scroll region, strips as named images with decorative bars, solid vs dashed by class), no helper sentence spelled in the card and no record field read, the dual-theme pairs, 12.33 px floor, 24 px targets, text that breaks anywhere (T205's scan run over the card), and the contrast of the strips (3:1) and chips (4.5:1 text, 3:1 border) computed from the palette in both themes.

Live, headless Chrome 155, a `funsuite view` of base and branch builds side by side (the Python code identical), the real consolidations of chr 5, chr 6 (cassis.pl on six anchors) and GCF_000585535.1: (1) BGCs with no list (chr 6 BGC_002 and BGC_004, GCF BGC_001 and BGC_013) at 1280, 768, 390 and 320 px, light and dark, `mobile: true` and `false`: 64 states, 18,704 element boxes, none moved, text of `<main>` equal. (2) BGCs with the collapsed card (chr 5 BGC_009 and BGC_004, chr 6 BGC_007, GCF BGC_007) at 1280, 390 and 320 px, both themes, both emulations: 48 states, 23,256 boxes, 6,876 unchanged, 192 containers grown and 16,188 boxes shifted by exactly the card's height + 24 px (the page's gap), 0 moved otherwise. (3) Open and with every disclosure open: `scrollWidth` equals `clientWidth` at 1280, 390 and 320 px in both themes (the 41-row table scrolls inside its region). (4) Real keys (`Input.dispatchKeyEvent`): Tab reaches the header button after the track's stops and before the tab strip, Enter and Space toggle it, Tab goes anchor button, Details, the set-aside button, the labelled region (a ring, ArrowDown scrolls it), each row's Details (opens its panel below the table), Shift+Tab goes back, every stop has the 2 px cyan ring (cyan-700 / cyan-400), is at least 24 px high, inside the viewport and not under the sticky header.

**Not verified:** Firefox and Safari, a screen reader's announcement of the disclosures and the strips, a touch device, the ring's pixel contrast along rays (the classes are the project's ring pair, checked by its scans, and the focused states were looked at in light and dark), and a run on a report the user's own session wrote.

**Left (follow-up card T418, todo):** the island of Track 1 still says "CASSIS Co-regulated Island" for one prediction of the BGC and has no accessible name; the proposal's "Not covered" add-on. Option 3 (brackets on the track) was not chosen and is not started. BGC Annotate's `cassis_motif` rows still duplicate antiSMASH's predictions in another tab (T352's area, untouched).
