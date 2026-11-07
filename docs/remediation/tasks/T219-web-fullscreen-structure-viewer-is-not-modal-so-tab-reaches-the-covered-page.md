# T219 · Web: the structure viewer's Fullscreen state is a non-modal overlay, so Tab walks into the page it covers and the track's keys act on a track nobody can see (found in T206)

**Status:** done (t219-web-fullscreen-structure-viewer-modal, this commit; the Fullscreen state is a native modal `<dialog>` through T415's `useModalDialog`; verified by `npm --prefix web test` 2868 tests / 0 failures (base 2866) + `npm --prefix web run build` + a headless-Chrome render with real key and mouse events on a real BGC record with a RAIChU drawing, light and dark, 1280 and 390 px; unverified: Safari and Firefox on macOS (a script click on an unfocused button stands in for "does not focus a clicked button"), a screen reader's announcement (the accessibility tree says role dialog, modal, name "Predicted 2D Chemical Structure"))

**Feature:** Structure viewer and Step 2 tab

Phase 4 · effort S · depends on: — (T206 only moved the keys into the track's card; this card is about the overlay) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions).

## Why this card exists (measured on 2026-10-07, T206 build, headless Chrome 154, `NC_007199.1` BGC_003 at 1280 x 900)

`ChemicalStructureViewer` draws its Fullscreen state as `fixed inset-4 z-50` over the BGC page (`isFullscreen`, `web/src/components/structure/ChemicalStructureViewer.tsx`). It is not a dialog: no `role="dialog"` / `aria-modal`, no focus trap, nothing behind it is `inert`, Escape does nothing, and the focus does not move into it when it opens or back to its button when it closes. A real click on the Fullscreen button leaves the focus on the button (now "Exit Fullscreen"), inside the overlay, and the track's keys do nothing there (T189, T206). But:

- Shift+Tab from that button reaches a gene arrow of the covered track after 9 presses, and Tab after 23 reaches the covered "Zoom in genomic track" button. The focused control is drawn under the overlay: WCAG 2.2 SC 2.4.11 (Focus Not Obscured, AA) fails, and SC 2.4.3 (the focus order leaves the visible dialog-like layer).
- With the focus in the covered card, `+ - 0` and the arrows act on the track behind the overlay (the arrows even open another BGC under it): measured, T206's `overlay206.mjs` (scratch). Before T206 the same happened with nothing focused (a browser that does not focus a clicked button, Safari and Firefox on macOS).

## Task card

**T219 · Make the Fullscreen structure viewer a modal layer** — S · spec —

Files: `web/src/components/structure/ChemicalStructureViewer.tsx`, `web/src/tests/frontendGuidelines.test.mjs`, `README.md` (the T180 note on the structure viewer's fullscreen panel, if it needs a word), `.claude/rules/frontend.md`.

Do:
1. Reproduce on the base: open Fullscreen with a real click, then Shift+Tab / Tab and read `document.activeElement` against the overlay's rectangle.
2. While `isFullscreen`: the overlay is `role="dialog"` with `aria-modal="true"` and an accessible name (the viewer's own title), the focus moves into it when it opens and returns to the Fullscreen button when it closes, Tab / Shift+Tab stay inside it (a small trap, or the page behind it `inert`: React 18 has no typed `inert` prop, so set the attribute from a ref and prove it with a test), and Escape closes it. A backdrop is not needed (the overlay already covers `inset-4`); keep the dual-theme classes, the 24 px targets and the focus rings of `AGENTS.md`.
3. `frontendGuidelines.test.mjs`: pin the role, `aria-modal`, the name, the Escape handler and the focus return, with mutants for each; the structure viewer is already out of the strip scan (T180), keep it so.
4. The rendered probe: with the overlay open, 40 Tab and 40 Shift+Tab presses never put the focus outside it; Escape closes it and the focus is on the Fullscreen button; the track's keys do nothing while it is open; with it closed, nothing else of the BGC page changed (bounding-rect A/B at 1280 and 390 px reads 0 moved).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8219 --no-browser   # RESULTS = a copy of the demo results; open #/bgcs/BGC_003_NC_007199.1, Step 2 tab, Fullscreen
```

Done when: with the Fullscreen view open the focus cannot leave it, Escape closes it and returns the focus, the page behind it is neither reachable nor acted on by the track's keys, the frontend tests and build pass, and the render check was done.

Commit: `fix(web): the structure viewer's fullscreen state is a modal dialog (focus kept inside, Escape closes, focus returns)`

## Board review (2026-11-04)

Still `fixed inset-4 z-50` with no dialog semantics (`ChemicalStructureViewer.tsx`). T415 built a native `<dialog>` with `showModal()` (`utils/useModalDialog.ts`, `utils/modalFocus.ts`): reuse it instead of the card's hand-written focus trap.

## Outcome

Built on the board review's route (no hand-written trap): `ChemicalStructureViewer` keeps its page card unchanged and, while `isFullscreen`, draws a native `<dialog>` as a child of the card, opened by `useModalDialog(isFullscreen, closeFullscreen)` (T415's hook: `showModal()`, the focus on the heading, Tab wrapping, Escape and Exit through one close, the focus handed back). The card's title row and body became `header(inDialog)` and `body`, drawn once on the page and once in the dialog (the title row outside the dialog's one scroller, a labelled `overflow-y-auto` region around the body, in a padded column so the rings are not cut). The Fullscreen button takes the focus itself before opening (Safari and Firefox on macOS do not focus a clicked button) and announces `aria-haspopup="dialog"`; a change of cluster closes the dialog (a state left true with the dialog gone would leave the button dead). The structure drawing is still the one `<img>` of `structureImageSrc` (T246). `frontendGuidelines.test.mjs`: new T219 block (markup, hook wiring, Exit and Fullscreen buttons, scroller layout, the track-keys rule; 54 mutants), the viewer left the `fixed` list of the sticky-bar scan and the HOLDERS list (its scroller is a named region now), the T203 header pattern and the T180 note follow. README, `CLAUDE.md` and `.claude/rules/frontend.md` carry a short note.

Measured (headless Chrome 157, a scratch results tree: the real `full` consolidation of NC_007199.1 of `miningStates.scenarios.json` with the real RAIChU record and drawing of BGC_008 of `chemicalStructure.scenarios.json`, served by `funsuite view`):

- **Base (the bug)**: after a real click on Fullscreen, Shift+Tab reached a covered control (the "MIBiG & FunBGCs Synteny" tab) after 2 presses and Tab reached one ("All 5 recorded reasons") after 4 (the card measured 9 and 23 on T206's sample); Escape did nothing; with the focus in the covered track card `+` zoomed the track behind the overlay.
- **Branch**: 40 Tab and 40 Shift+Tab presses from the heading, per configuration (light and dark at 1280 and 390 px): 0 of 80 stops outside the dialog, 0 not `:focus-visible`, 0 obscured, 0 off screen, 0 with a ring clipped by its container (the six stops: Download SVG, Exit Fullscreen, the labelled region, Primary Product, Cyclic Candidate #1, Copy; the ring is cyan-700 5.36:1 on white and cyan-400 11.03:1 on dark-950); `dialog.matches(':modal')`, role dialog, accessible name "Predicted 2D Chemical Structure"; the focus lands on the heading; a script `focus()` on the covered "Zoom in genomic track" button is refused; `+ = - 0` and the arrows with the focus in the dialog, or on `<body>`, change neither the track (its ruler and viewBox) nor the address nor the scroll position, while the same keys change the track when its card has the focus (the control of the probe); Escape, the Exit button (real mouse click) and Escape after a script click on an unfocused button all leave the dialog closed with the focus on the Fullscreen button; a hash change to another cluster while it is open closes it and the button works again on coming back; at 390 px nothing scrolls sideways, and in a 320 px high window Exit stays in view while the region scrolls.
- **Closed state, base against branch** (footer identical, animations frozen, noise floor 0 base against base): 0 of 845 / 843 / 830 / 828 element boxes moved at light 1280, dark 1280, light 390 and dark 390 px; the page's text has the same length.

Not verified: Safari and Firefox (the explicit `focus()` is the guard for their click behaviour; a script click on a blurred button stands in for it), a screen reader's announcement.
