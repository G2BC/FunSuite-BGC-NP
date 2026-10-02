# T178 · Web: the genomic track's ruler labels overlap, repeat and leave the canvas, and Tracks 1 and 2 draw gene arrows, captain markers and their texts outside it when the view is zoomed or panned (found in T169)

Phase 4 · effort S-M (one ruler rule, one clip, two tests) · depends on: T169 (its pure `web/src/utils/trackLayout.ts` is the model; its Track 3 clip path is the model for the clip) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card. It does **not** touch Track 3's names, bars or class text, nor the CASSIS island (T169), nor the anchor-only labels (T158).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce each item on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-02, T169 done)

T169 measured every text and mark of the whole main canvas of `GenomicTrackCanvas.tsx` in headless Chrome 154 (SVG `getBBox` with the stroke added to marks and an ink box for text: capitals 0.73 em above the baseline, descenders 0.2 em below; scratch copies of the demo samples `NC_007199.1` full, the default-tool `NC_007199.1` and `NC_007198.1`; every BGC at the default view, zoomed in 1, 2, 3, 4 and 6 times and panned) and fixed the three overlaps its card named. The same sweep found four more places where the track draws text through other text or outside the 980-px canvas. They are the same on the base build (`f822067`) and are not Track 3, so they were left:

| What | Where | Measured (full `NC_007199.1`, light, 1280 px, 9 BGCs x 9 view states = 81 states; dark identical) |
|---|---|---|
| Ruler tick labels overlap each other | `RulerTrack`: a label is centred on its tick and is 8 characters x 8 px = 64 px (`100.0 kb`); `calculateTicks(start, end, 8)` picks 1, 2 or 5 x a power of ten, which can give a step narrower than the label | 147 overlaps in 9 of 81 states, up to 11.5 px: BGC_001 default (`100.0 kb` and `102.0 kb` 53 px apart, 11 px overlap, 18 labels on the ruler), BGC_002 zoomed (`173.2 kb`, `173.4 kb`), and 1.2-4.5 px overlaps at BGC_003 default (`715.0 kb`, `720.0 kb`) and in zoomed views |
| Ruler tick labels repeat | `formatBp` prints a Mb value with two decimals, a tick step of 5-10 kb is finer than that | zoomed in 4 times on BGC_007 the ruler reads `2.32 Mb  2.33 Mb  2.33 Mb  2.33 Mb  2.34 Mb  2.35 Mb  2.35 Mb  2.35 Mb  2.36 Mb  2.37 Mb`: three labels of the same text for different positions |
| The first and last tick label leave the canvas | the label is centred on a tick that may lie 0 to 32 px from the edge; `if (tx < 0 \|\| tx > canvasWidth) return null` tests the tick, not the label | 58 labels in 47 of 81 states (`100.0 kb` at x = -26 to 38) |
| Gene arrows, captain markers, the CASSIS island's box and the locus tags on the arrows are drawn outside the canvas when the view is zoomed or panned | the `<svg>` is `overflow-visible` and Tracks 1 and 2 clip nothing; a locus tag sits on the middle of its arrow, so a tag of an arrow cut by the edge leaves the canvas with it (the `cx < -50 \|\| cx > canvasWidth + 50` test lets it) | 19 tags in 18 of 81 states, at x = -62 to -14 and past 980; the arrows themselves are drawn into the card's padding and over the box border |

Track 3's bars were the same until T169 cut them at the canvas's edge (and at the data area's left edge) with a clip path declared in the canvas's own `<defs>`, where `exportUtils.copyDefs` copies it from.

## Task card

**T178 · The ruler's labels do not overlap, repeat or leave the canvas, and Tracks 1 and 2 stay inside it** — S-M · spec —

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx` (`RulerTrack`, the locus-tag labels, the Track 1 and 2 groups), `web/src/utils/coordinateMath.ts` (`calculateTicks`, `formatBp`; only the canvas uses `calculateTicks`, `formatBp` is also used by `MiniMap`, the explorer grid, `TopHitsTable` and `ToolConsensusMatrix`: keep their text), `web/src/utils/trackLayout.ts` (add the pure rule here), `web/src/tests/trackLayout.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`.

Do (reproduce each on the base build first, with the T169 probe: `getBBox` of every `<text>` and mark of the main SVG, every BGC of the three demo samples, the default view, zoomed in 1 to 6 times and panned):
1. Tick labels: choose the tick step from the label width as well, so neighbouring labels keep a gap (a pure function in `trackLayout.ts`: view span in bp, canvas width, label width in out, the step and the labels), and print a label with enough decimals that no two ticks of one ruler have the same text (a tick at 2,325,000 is `2.325 Mb`, not `2.33 Mb`); a label whose box would leave `[0, 980]` is moved inwards, or left out with its tick kept, never cut.
2. Clip Tracks 1 and 2 (the arrows, the captain markers, the island's box and the texts on them) to the canvas the way T169 clips Track 3 (a clip path in the canvas's own `<defs>`, so the export copies it once); a locus tag is drawn only where its whole box is inside what is drawn of its arrow and the canvas.
3. Do not change the coordinate mapping (`bpToX`) or any position inside the default view.
4. Re-measure with the same probe: no tick label intersects another tick label or leaves `[0, 980]`, no two tick labels of one ruler read the same, no mark of Tracks 1 and 2 is drawn outside `[0, 980]`; bounding-rect A/B against the base (only the ruler's texts and the clipped marks move); the SVG export of a zoomed view shows the same.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8178 --no-browser   # RESULTS = a copy of the demo results
```

Done when: the four items measure clean in the sweep above, the ruler rule is covered by unit tests (positions in, labels out, a brute-force oracle as `trackLayout.test.mjs` has), and the frontend tests and build pass. If the live render was not done, say so.

Commit: `fix(web): ruler labels never overlap, repeat or leave the canvas; Tracks 1 and 2 stay inside it`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
