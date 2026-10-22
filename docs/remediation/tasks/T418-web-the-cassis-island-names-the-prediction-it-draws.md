# T418 · Web: the CASSIS island of the genomic track names the prediction it draws

**Status:** todo

**Feature:** Step 1: one run per tool (follow-up of T318)

Web (BGC page) · effort S · depends on: T318 (the "CASSIS boundaries" card, which lists every prediction of the BGC)

Found by T318 (its proposal's "Not covered", 2026-10-22). Track 1 of the BGC page draws one dashed rose box and the caption `CASSIS Co-regulated Island [87.6 kb]` from `ConsolidatedBGC.cassis_boundaries` (`web/src/components/visualizer/GenomicTrackCanvas.tsx`), which is the span of the BGC's first `cassis.pl` prediction (an anchor's `CASSIS` tool prediction since T369). Now that the card under the track lists every CASSIS prediction of the BGC, the box is one of several, and nothing on the track says which one it is: it has no accessible name, no `<title>`, and its caption says "Co-regulated Island" for what is one prediction of one anchor by one implementation.

To do: give the island's box a `<title>` and an accessible name that name the anchor gene, the implementation in words and the `method` label of the prediction it draws, worded by `web/src/utils/cassisBoundaries.ts` (the one reader of `cassis_boundary_evidence`: add a function there that finds the entry whose span is `cassis_boundaries` and whose implementation is `cassis.pl`, and hands the words; `GenomicTrackCanvas.tsx` must not read the list). It changes no pixel (the caption and the box stay), so the track's layout contracts (T169, T178, T197) and the SVG export (T202) are untouched; check the export carries the `<title>` harmlessly. Say nothing about the box being "the" prediction: the card lists the others. Extend `cassisBoundaries.test.mjs` (real records: chr 5 BGC_004, chr 6 BGC_007, GCF_000585535.1 BGC_007) and `frontendGuidelines.test.mjs`, and render the BGC page base against branch (every box equal).

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/utils/cassisBoundaries.ts`, `web/src/tests/cassisBoundaries.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
```

Done when: the island's box has a name that says which prediction it is, in the record's words, and the page is otherwise unchanged.
