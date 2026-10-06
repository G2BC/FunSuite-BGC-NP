# T189 · Web: the genomic track's window-level key handler swallows Space on every focused button of the BGC page and answers to the browser's own zoom shortcuts (found in T185)

Phase 4 · effort S · depends on: T185 (`handleZoom`, the window key handler of `GenomicTrackCanvas`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-03, T185 done)

`GenomicTrackCanvas` registers one `keydown` listener on `window` (the `useEffect` after `handleResetZoom`). It reads `+` / `=` as zoom in, `-` / `_` as zoom out, `0` and Space as "reset zoom" (the last two with `e.preventDefault()`), and ArrowLeft / ArrowRight as previous / next BGC. It skips only events whose target is an `<input>` or a `<textarea>`; it never looks at `ctrlKey`, `metaKey` or `altKey`, and it does not ask where the focus is, so it is active on the whole BGC page (`#/bgcs/:id`). T185 left it as it was (it changed what `handleZoom` does, not who calls it).

Measured in headless Chrome 154 on the demo `NC_007199.1` (BGC_003, 1280 x 700, light, CSS transitions off, real `Input.dispatchKeyEvent`), the same on the T185 branch and on its base (`15474e2`):

- **Space does not activate a focused button.** With the second inspector tab ("Step 3: Chemotaxonomy") focused, Enter selects it (`aria-selected` moves from "Step 2: Structure & Assembly" to it) and Space does not (it stays on the first tab); the track's view is reset instead, because the Space keydown reaches the window handler, which calls `preventDefault()` and `handleResetZoom()`. On the "Zoom in genomic track" button, Space after one zoom resets the view to the default (710,795..790,023 bp) instead of zooming in (the button's own click is cancelled). Space is the activation key of every native button (WCAG 2.2 SC 2.1.1 Keyboard): the page has seven inspector tabs, the zoom buttons, Export and the BGC navigation, and none of them answers to Space.
- **The browser's own zoom shortcuts zoom the track too.** With nothing focused, Ctrl+`=` and Cmd+`=` (the key events a browser's page-zoom shortcut sends the page first) zoom the track in by 0.75 (59,421 bp to 44,566 bp), exactly as `+` does. Read from the code, not measured: `-`, `_` and `0` do the same with a modifier, and `0` also calls `preventDefault()`, which a page should not do to Ctrl/Cmd+0.
- **Single-character shortcuts with no scope** (WCAG 2.2 SC 2.1.4, Level A): `+`, `=`, `-`, `_`, `0` and Space act on the whole page, whatever has the focus, and there is no way to turn them off or remap them. The criterion is met when the shortcut is only active while the component that owns it has the focus (or can be turned off or remapped). Not measured: which other control of the page uses the arrow keys (a `<select>`, a radio group) and so also changes BGC through the ArrowLeft / ArrowRight branch.

## Task card

**T189 · Scope the track's key handler to the track, leave other controls their keys, ignore modified keys** — S · spec —

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx` (the window `keydown` effect), a new pure `trackKeyAction` in `web/src/utils/trackLayout.ts` (or a sibling `utils/trackKeys.ts`), `web/src/tests/trackLayout.test.mjs` (or its own test), `web/src/tests/frontendGuidelines.test.mjs`, and the docs that name the shortcuts (`README.md`, `docs/step_01_bgc_mining.md`, the reset button's `title="Reset Zoom (Space)"`, `web/src/components/common` / `pages/HelpPage.tsx` if the help text lists them: grep `Space`).

Do (reproduce on the base first, with real key events):
1. A pure `trackKeyAction({ key, ctrlKey, metaKey, altKey, target kind, inside the track card }) -> 'zoom-in' | 'zoom-out' | 'reset' | 'prev' | 'next' | null`, and the effect asks it. Rules: any event with Ctrl, Meta or Alt returns null (and never `preventDefault()`); a target that is a control with its own use of the key (a `<button>`, `<a href>`, `<summary>`, `[role=tab|button|menuitem|option|slider|radio|checkbox]`, a `<select>`, any editable) keeps it, so Space and Enter are never taken from a button; the single-character shortcuts (`+ = - _ 0`, Space where it is kept) act only while the focus is inside the track's card (`containerRef`) or on the page body, and the decision on what Space does there is yours to make and to write down (the reset button's `title` and the docs say "Space"). Keep ArrowLeft / ArrowRight (previous / next BGC) from firing while the focus is on a control that uses them. Do not change what a gene arrow does with its own keys (T125 / T184 / T185: they stop their keydown from reaching the window).
2. A unit test of `trackKeyAction` (a brute-force oracle over keys x modifiers x target kinds), a scan in `frontendGuidelines.test.mjs` with mutants (the handler calls it and nothing else decides; no `window.addEventListener('keydown'` that reads a bare key without it), and the rendered probe re-run on the base and the branch: Space on each of the page's buttons (inspector tabs, zoom buttons, Export, Prev / Next BGC) activates it and the track is not reset; Ctrl and Cmd + `=` / `-` / `0` leave the view alone; `+ = - _ 0` still work with the focus in the track card or on the body.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8189 --no-browser   # RESULTS = a copy of the demo results
```

Done when: Space (and Enter) activate every focused button of the BGC page, the browser's zoom shortcuts leave the track alone, the track's own shortcuts are scoped as written, the pure rule is covered by an oracle, the frontend tests and build pass, and the render check was done (say so if it was not).

Commit: `fix(web): the track's key handler leaves Space to focused buttons and ignores modified keys`
