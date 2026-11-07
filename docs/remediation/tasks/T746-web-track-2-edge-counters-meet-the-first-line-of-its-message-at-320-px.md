# T746 · Web: at 320 px Track 2's edge counters (`◀ 1`, `2 ▶`) meet the first line of its message

**Status:** done (branch t729-t731-web-small-batch, the `fix(web)(T746)` commit; measured in headless Chrome 157 on T208's scratch dataset, 9 BGCs, at 320, 360, 390 and 1280 px, light and dark, base against fix: text overlaps 6 to 0, no count lost, 1280 px unchanged; oracles, 16 module mutants and the guideline scan pass; not run on a real phone or a real Step 0 tree)

**Feature:** Genomic track (Track 2)

Web, phase 4 · effort S · depends on: T197 (placement helpers, a unit is a CSS px), T208 (found it) · found by T208's agent on the base and the branch, 2026-11-07

## Why this card exists

T208's outcome notes, as "not T208's and unchanged", that at a 320 px window Track 2's edge counters (`◀ 1`, `2 ▶`, the captains out of view at either end) meet the first line of Track 2's message. Measured here
on T208's scratch BGC dataset (`T209_track`, 9 BGCs, three starfish captains, headless Chrome 157, a 320 px window = a 238-unit canvas, one unit = one CSS px): on BGC_007 the first message line,
"Nearest candidate captain:", spans x 34 to 204 and the two counters stand at x 12 to 36 and 202 to 226 on the same row (y 228 to 246): they overlap it by 1.7 px, 16 px tall, on both sides; on BGC_008 the left
counter `◀ 3` does the same. At 1280 and 390 px no text overlaps another (0 pairs over the 9 BGCs).

`utils/trackLayout.ts` `placeEdgeCounters` (T197) keeps a count off the markers and the labels of Track 2 (a marker within the clearance sends it to the labels' row, a label there leaves it out) but knows
nothing of the message: the message is a centred `<text>` per line (`x = canvasWidth / 2`, `y = trackY + 4 + k * TRACK_LINE`), whose line 0 is on the markers' row (`trackY + 4`) and line 1 on the labels' row
(`trackY + 21`) by the figure's own numbers, so a count is drawn over it whenever the line is wide enough to reach the canvas's edge margin (12 units).

## Task card

Pass the extents of the message's first two lines to `placeEdgeCounters` as obstacles of their own rows, in `utils/trackLayout.ts` with oracles and mutants of the module, and wire the one call in
`GenomicTrackCanvas.tsx`: a count then moves to the labels' row when the first line is in its way, and is left out only when both rows are (as it is for a marker and a label). No text is shrunk and no
line is re-wrapped. The width of a line is the figure's own estimate (`wrapLines`' monospace advance, 8 units, an upper bound: the message is drawn in the page's proportional face, which measures 0.8 to 0.95 of it,
digits the most), so a count may move where the real text would only have come within the clearance, never the other way. Where nothing is in the way nothing moves: at 1280 and 390 px every
text that has no clash keeps its box, and the export (the 980-unit reference canvas) is unchanged.

Done when (as measured, see the Outcome): 0 text pairs overlap at 320, 360, 390 and 1280 px, light and dark, on every BGC of the scratch dataset; the counts that moved are on the labels' row at the same x, none left out where a row is free; the
oracles, the guideline scan and the mutants pass; `npm --prefix web test` and `npm --prefix web run build`.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
```

Commit: `fix(web)(T746): keep Track 2's edge counters off the lines of its message`

## Outcome

*2026-11-07, branch t729-t731-web-small-batch.*

`utils/trackLayout.ts`: `messageRowSpans(lines, canvasWidth, charWidth)` gives the centred extents of the message's first two lines (the line on the markers' row and the line on the labels' row; `EdgeCounterMessages`), and
`placeEdgeCounters` takes them as a fifth argument. They are a **soft** obstacle: the first pass takes the first row with no marker, label or message line in its way, the second, only where both rows have a line in the way,
honours markers and labels alone, so a count stays where it always was rather than be given up for an estimate (a message line is an upper bound: wrapLines' monospace advance, 8 units, against the page's proportional face, which
measured 0.82 to 0.95 of it). `GenomicTrackCanvas.tsx` passes `messageRowSpans([...messageLines, ...detailLines], canvasWidth, metrics.charWidth)`. Nothing is shrunk, re-wrapped or moved but the counts.

**Why soft (measured):** a first version made the message a hard obstacle, which left counts out where the base had none overlapping (at 360 px, BGC_007's two and BGC_008's one: both rows' lines are nearly as wide as the canvas
there); a count is information the page does not repeat, and the helper's existing rule is that only an exact marker or label may leave one out. Counts of the base are all still drawn (72 states, the same number of counts in each).

**Reproduced on the base first** (T208's `T209_track`, 320 px window, a 238-unit canvas, BGC_007 and BGC_008): the first message line spans x 34 to 204 and the counts stand at 12 to 36 and 202 to 226 on the same row, a 1.7 px by 16 px overlap on both
sides (6 overlapping text pairs over the 72 states of 9 BGCs x 4 widths x 2 themes, all at 320 px). **Fixed:** 0 pairs in the 72 states; at 320 px the counts of BGC_007 and BGC_008 are on the labels' row (y 245 to 263) at the same x, beside the
second message line, which does not reach them; at 1280 px (a 1166-unit canvas) not one text moved. **Moves that were not defects:** at 360 and 390 px, 7 of 9 BGCs have their count on the second row too (the first line is estimated to reach it, and
measured 3 px short of it on the base): the same x, one row down, nothing lost. That is the price of an upper bound; an exact answer needs the drawn width, which only the browser has (a measuring layout effect that would have to wait for the
page's font), not built.

Tests: `trackLayout.test.mjs` (5 oracle tests including the real BGC_007 and BGC_008 lines at 320 px, 800 random layouts, a message wrapped to spare the counts leaves them where they were, and 16 mutants of the module), the T197 block of
`frontendGuidelines.test.mjs` (the component passes the lines it draws, 3 mutants). CLAUDE.md names it.
