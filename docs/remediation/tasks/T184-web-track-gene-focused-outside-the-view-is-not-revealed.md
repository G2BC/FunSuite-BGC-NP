# T184 · Web: a gene that takes the keyboard focus outside the genomic track's view is drawn nowhere, and the labels under two close captain markers overlap (found in T178)

Phase 4 · effort S · depends on: T178 (the clip path of Tracks 1 and 2 and `utils/trackLayout.ts`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce each item on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-02, T178 done)

1. **A focused gene outside the view cannot be seen.** The gene arrows of the BGC page's genomic track are keyboard-operable (T125): Tab reaches the first (or the selected) one, Left / Right / Home / End move the focus along the cluster in coordinate order, whatever the zoom. When the view is zoomed in or panned, that order leads to genes that lie outside the 980-px canvas. T178 cuts Tracks 1 and 2 at the canvas's edge, so such an arrow is not drawn at all; before T178 it was drawn outside the canvas, and measured on the base build (`f2dc98a`, headless Chrome 154, `NC_007199.1` full demo sample, BGC_003 zoomed in 3 times, Tab to the first gene, End) the focused `mcsA` arrow lay at x = 1455..1500 of the canvas, 1,603 px from the page's left edge in a 1,280 px window: off the screen on the base too. A gene just beyond the edge was visible in the card's padding (up to ~90 px at 1280 px); it is not now. Either way a keyboard user moves the focus to something they cannot see (WCAG 2.2 SC 2.4.7 Focus Visible, SC 2.4.11 Focus Not Obscured), and the hover popover that a focus opens (`handleGeneFocus`) is placed from the rectangle of an arrow that is not drawn.
2. **The labels under two close captain markers overlap.** Track 2's label (`gene_id (family)`, 8 px a character) is centred under its marker; T178 keeps it inside the canvas but not clear of the next marker's label. The demo samples have no captain within any view, so this was measured on a scratch variant of the full sample with synthetic captains (not a starfish result): three labels 100-250 px wide under markers a few hundred bp apart read through each other at the default view of BGC_001.

## Task card

**T184 · Bring a keyboard-focused gene into the view; keep the captain labels clear of each other** — S · spec —

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx` (`handleGeneFocus`, `handleGeneNavigate`, `CaptainTrack`), `web/src/utils/trackLayout.ts` (pure helpers, tested without a browser), `web/src/tests/trackLayout.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`.

Do (reproduce each on the base build first):
1. When a gene takes the focus from the keyboard (`element.matches(':focus-visible')`; a mouse click does not move the view) and any part of it is outside `[viewport.start, viewport.end]`, pan the view, keeping the zoom, so the whole gene is inside with a margin (a gene wider than the view is centred): a pure `revealGene(view, gene, margin)` returning the new view or `null` when nothing needs to move, with a brute-force oracle test. The popover is then placed from the arrow's rectangle after the move. Do not change the mapping `bpToX`, the default view, or what a mouse does.
2. Place the captain labels of Track 2 with the same rule as the anchor-only labels (`placeAnchorLabels`, T158): a label never covers another label or marker; one with no room is left out (the marker's tooltip carries the words).
3. Re-measure with real Tab / Arrow / End key events (`Input.dispatchKeyEvent`) over every BGC of the three demo samples at zoom 3 and 6: the focused arrow's rectangle lies inside the canvas after each key; and the label probe of T178 (a scratch variant with captains in view) reads 0 overlaps.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8184 --no-browser   # RESULTS = a copy of the demo results
```

Done when: the keyboard focus is never left on an arrow that is not drawn, the pure helper is covered by unit tests with an oracle, the captain labels read 0 overlaps on the variant, and the frontend tests and build pass. If the live render was not done, say so.

Commit: `fix(web): a keyboard-focused gene outside the track's view is brought into it; captain labels stay clear of each other`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
