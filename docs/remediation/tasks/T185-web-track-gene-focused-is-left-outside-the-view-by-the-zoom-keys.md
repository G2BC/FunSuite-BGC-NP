# T185 · Web: a gene that holds the keyboard focus is left outside the genomic track's view by the `+` zoom shortcut (found in T184)

Phase 4 · effort S · depends on: T184 (`revealGene` and the focus handler of `GenomicTrackCanvas`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-02, T184 done)

T184 brings a gene into the genomic track's view when it **takes** the keyboard focus (Tab, Left / Right / Home / End). The track's other keyboard commands move the view while a gene already holds the focus: the window handler of `GenomicTrackCanvas` reads `+` / `=` as "zoom in" and zooms about the **midpoint of the view** (`handleZoom`), so the focused gene can leave the canvas, where the clip path of Tracks 1 and 2 (T178) draws nothing: the focus is on an arrow that is not drawn (WCAG 2.2 SC 2.4.7 Focus Visible, SC 2.4.11 Focus Not Obscured), and the popover, if one is open, still names it.

Measured in headless Chrome 154 on the base build (T184's tree before its change; unchanged by T184), scratch copy of the demo `results-full/NC_007199.1` (CASSIS dir left out), 1280 px, light: at the default view of each of the 9 BGCs the focus is put on the first, the middle and the last gene (Tab into the track, Home, ArrowRight), then `+` is pressed once or three times (real `Input.dispatchKeyEvent`, 200 ms apart, CSS transitions off): the focused arrow is not wholly inside the canvas afterwards (cut by an edge or beyond it) in **14 of 27** BGC / gene states after one press and **16 of 27** after three (30 of 54). A drag of the track drops the focus (the mouse press on the canvas moves it to the page body), so it is not this case; `-` only widens the view, so a gene in view stays in view (not measured). Scratch probe: `zoomfocus.mjs` of the T184 session (`<scratchpad>/t184/cdp/`, may be wiped): per BGC x {first, middle, last} x {`+` once, `+` three times, drag +350, drag -350}.

## Task card

**T185 · Keep the focused gene in the view when the zoom keys change it** — S · spec —

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx` (`handleZoom`, the window key handler, `handleGeneFocus`), `web/src/utils/trackLayout.ts` (`revealGene` is reusable as it is), `web/src/tests/trackLayout.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`.

Do (reproduce on the base first, with a real key event):
1. When a gene arrow holds the keyboard focus (`document.activeElement` is one of the track's gene `<g>`s and it matches `:focus-visible`) and `+` / `-` / `=` / `_` zooms, keep that gene in the view: either zoom about the gene's centre instead of the view's midpoint, or apply `revealGene(newView, gene, margin, reach)` to the zoomed view in the same state update (one render, no flash of an undrawn focus). The zoom factor, the span limits (`max(1500, ...)`, `4 x clusterSpan`) and what `+` does with no gene focused do not change; `0` / Space (reset) shows the whole cluster and needs nothing.
2. A unit test of whichever pure function carries the rule (a brute-force oracle over views, zoom factors and genes: the focused gene is wholly in the new view with its margin unless wider than it, the span is the one `handleZoom` asks for), a scan in `frontendGuidelines.test.mjs` with mutants, and the rendered probe re-run: 0 of 54 left outside the canvas, popover consistent (T184's rule: placed after the move from the gene's new x, not from the arrow's rectangle during its 150 ms transition).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8185 --no-browser   # RESULTS = a copy of the demo results
```

Done when: a gene that holds the keyboard focus is never left outside the canvas by `+` or `-`, the pure rule is covered by an oracle test, the frontend tests and build pass, and the rendered probe reads 0 of 54. If the live render was not done, say so.

Commit: `fix(web): the zoom keys keep a keyboard-focused gene in the track's view`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
