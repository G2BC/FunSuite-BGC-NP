# T208 · Web: Track 3's tool names keep 94 of the 244 units of a 320 px canvas and leave the cluster 138 px (found in T197)

**Status:** todo

**Feature:** Genomic track

Phase 4 · effort M · depends on: T197 (a unit is a CSS px at every width) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T197)

The names of Track 3's rows own the left of the canvas (T169): the marks are cut at `toolDataStart` = name x (14) + the longest name x 8 units a character + an 8-unit gap, and the default view's left buffer (`leftBufferBp`) leaves that room on the left of every track, so no bar is cut by a name. At 1280 px that is 94 of 980 units (the longest name of the demo's rows is `antiSMASH`, 9 characters). T197 makes the canvas as wide as its card, so at 390 px the gutter is 94 of 314 units and at 320 px 94 of 244: the data area is 150 units, and because the default view leaves the gutter's room on the left of Tracks 1 and 2 as well, the 37 genes of the demo's BGC_007 are drawn across 138 px at 320 px (200 px at 390, 805 at 1280; the median arrow is 4.2 px wide, 7.8 at 1280; measured on the T197 branch from the arrows' boxes), where the card could give them 244.

## Task card

**T208 · Put the tool name above its row's bars when the canvas is narrow** — M · spec —

Files: `web/src/utils/trackLayout.ts` (`toolDataStart`, `leftBufferBp`, `trackRows`: a row would be a line higher), `web/src/components/visualizer/GenomicTrackCanvas.tsx` (`ToolEvidenceTrack`: the name's x and y, the anchor-only words' `minX`), `web/src/tests/trackLayout.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Below a canvas width to choose with the render (the width where the gutter passes a quarter of the canvas: 376 units for a 94-unit gutter), draw each name on its own line above its row's marks and let the data area start at the canvas's left edge: `toolDataStart` returns 0 there, the default view's left buffer is the buffer it always had, the labels of the anchor-only markers are no longer kept off the name, and `trackRows` adds a line per row.
2. Measure at 1280, 1024, 768, 390 and 320 px: nothing at 1280 and 1024 moves; at 390 and 320 the genes of Track 1 get the canvas, no text overlaps a mark or another text, and the export from a phone-sized window still reads (card T202).
3. Extend the guideline test and the oracles for the stacked layout, with mutants.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8208 --no-browser   # open #/bgcs/BGC_007_NC_007199.1 at 390 and 320 px
```

Done when: the genes of a BGC use the width of a phone's canvas, no text overlaps, the desktop render is unchanged, the frontend tests and build pass, and the render check was done.

Commit: `feat(web): Track 3 puts a tool's name above its row on a narrow canvas`
