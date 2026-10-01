# T158 · Web: two anchor-only markers on Track 3 that sit close together draw their "anchor gene only" labels through each other (found by the T142 render sweep)

Phase 4 · effort S (one placement rule in one component, one test) · depends on: T125 (it drew the anchor-only marker and its label) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01)

On the demo sample `NC_007199.1` (`#/bgcs/BGC_007_NC_007199.1`, light and dark, any width) Track 3 has a SMIPS row with two anchor-only markers 12 px apart. Each marker carries the label "anchor gene only" (`components/visualizer/GenomicTrackCanvas.tsx`, `ANCHOR_LABEL`, `labelRight` at line ~255): the first label starts right of its marker and runs through the second marker and the second label, which are drawn in the same colour, so the text reads "anchor gene andlyor gene only" over a stretch of about 90 px. The text itself measures 10.35:1 (light) and 13.43:1 (dark) against the page; the overlap makes it unreadable and also makes a render-based contrast probe read 1.00:1 (text on its twin). It is the same on the base build, so it predates T142 (found there while sweeping all nine BGC pages).

## Task card

**T158 · Do not draw a second anchor label through a neighbour** — S · spec —

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx` (the Track 3 anchor-only mark, `ANCHOR_LABEL_WIDTH`, `labelRight`), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Place the labels so that no label overlaps another mark or label of the same row: a label is drawn only when it ends before the next mark of the row starts (the mark's own `<title>` / `aria-label` already carry the full sentence, and the legend line explains the dashed marker), or the label moves above or below the row. Nothing is invented: no count, no merged label.
2. A test of the placement rule as a pure function (marker positions in, label boxes out) in `web/src/utils/`, loaded through type stripping like the other utils, so that the overlap is checked without a browser.
3. Live check in headless Chrome on `BGC_007_NC_007199.1` (light and dark, 1280 and 390 px): no label overlaps a mark or another label; screenshot before and after.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8158 --no-browser   # RESULTS = a copy of the demo results
```

Done when: no two labels of Track 3 overlap on `BGC_007`, the rule is covered by a unit test, and the frontend tests and build pass. If the live render was not done, say so.

Commit: `fix(web): Track 3 anchor-only labels never overlap a neighbouring mark`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
