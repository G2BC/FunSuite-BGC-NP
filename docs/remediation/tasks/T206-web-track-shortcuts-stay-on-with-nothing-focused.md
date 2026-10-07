# T206 · Web: the genomic track's single-character shortcuts stay on while nothing has the focus, so WCAG 2.2 SC 2.1.4 ("active only on focus") is not met for that case (found in T189; a proposal that needs the user's yes)

**Status:** done (t206-web-track-shortcuts-need-the-track-focus, the commit that carries this line; option A as decided on 2026-10-07; verified: web tests 696 pass (687 + 9 new, with FUNSUITE_CONSOLIDATED_JSON on a read-only copy of a demo report) and the build, unit tier 2926 passed, ruff 0, and a rendered base-vs-branch probe of 224 real key / mouse cases in headless Chrome 154 (the table is in Outcome), three rendered mutants, a 6-config layout A/B; NOT verified: Safari and Firefox (a button click that does not focus, the nearest-focusable-ancestor rule there), a touch device, a screen reader)

Phase 4 · effort S · depends on: T189 (`utils/trackKeys.ts`, the window key listener of `GenomicTrackCanvas`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Decided (the user, 2026-10-07)

**Option A: the card takes the focus on a click.** The card gets `tabIndex={-1}` and `focus:outline-none` (the `<main>` precedent, T155) and the body case is dropped from the rule (`isPage` leaves `KeyTarget`: the rule is "inside the card"). B (a switch) and C (leave it) are not taken. The card's stated cost stands: after a page load a person must click or Tab into the track before the keys answer.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, T189 done)

T189 scoped the track's keys (`+ = - _ 0` and Left / Right): they act only while the keyboard focus is inside the track's card or on the page itself (`KeyTarget.isPage`: the event's target is the body, the root element or the document), never on a control outside the card, never with Ctrl / Meta / Alt, and Space and Enter are no track keys. The card T189 wrote "inside the track's card (`containerRef`) or on the page body" on purpose: the track's own mouse use (a click or a drag on the canvas, which is no focusable element) leaves the focus on the body, and the shortcuts then had to keep working for that person.

WCAG 2.2 SC 2.1.4 (Character Key Shortcuts, Level A) is met when a shortcut made of a single character is turned off, remapped, or **active only while the component it belongs to has the focus**. With nothing focused (the body case) none of the three holds for `+ = - _ 0`: the shortcuts are on, with no switch and no remapping, while the track does not have the focus. It matters for speech-input users (a dictated "zero" or "minus" resets or zooms the track while they are reading elsewhere on the page), which is what the criterion is for. The arrow keys are not character keys and are not the point of this card.

Measured on the T189 build (headless Chrome 154, `NC_007199.1` BGC_003, real key events): with the focus on the body, `+` / `=` / `-` / `_` / `0` zoom in / zoom in / zoom out / zoom out / reset the track, as designed.

## Task card

**T206 · Make the track's character shortcuts active only while the track has the focus** — S · spec —

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/utils/trackKeys.ts`, `web/src/tests/trackKeys.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`, `README.md`, `docs/step_01_bgc_mining.md`, `CLAUDE.md`, `.claude/rules/frontend.md` (the T189 notes).

Options (a decision for the user; the recommendation is A):
- **A. The card takes the focus on a click.** Give the card `tabIndex={-1}` and `focus:outline-none` (the `<main>` precedent, T155: it is no control, nothing to operate; a click on a descendant that is not focusable focuses the nearest focusable ancestor by itself), and drop the body case from the rule (`isPage` leaves `KeyTarget`; the rule is "inside the card"). The mouse flow (click or drag on the track, then a key) keeps working because the click focuses the card; with nothing focused nothing happens, which is what SC 2.1.4 asks. Cost: after a page load a person must click or Tab into the track before the keys answer; the card's focus must not draw the global `:focus-visible` outline (Chrome turns it on at the first key after a mouse focus), and `keyboardFocusedGene()` (T185) still reads only a gene arrow.
- **B. A switch.** A "Keyboard shortcuts" toggle in the track's header (on by default, remembered in `localStorage` under a `fungibgc_*` key, per-viewer convenience only) that turns the character shortcuts off. More UI, a stored setting, and a switch that must itself meet the target size and contrast rules.
- **C. Leave it** and keep the known limit written in the docs (the T189 notes say so).

Do (for A):
1. Reproduce on the T189 build: nothing focused, `+` / `0` change the view. Then click the track (a CDP mouse press and release on the canvas) and check which element holds the focus (`document.activeElement`), on the base and the branch.
2. The change above, the oracle table of `trackKeys.test.mjs` and the scan of `frontendGuidelines.test.mjs` updated (the body rows now answer null; mutants for "the card does not take the focus" and "the body counts again").
3. The rendered probe: `+ = - _ 0` with the focus in the card (a gene arrow, a card button, the card after a click) still work; with the body focused they do nothing; Left / Right likewise; a drag of the track followed by `+` zooms; bounding-rect A/B of the BGC page at 1280 and 390 px reads 0 moved; the card draws no outline after a click and a key.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8206 --no-browser   # RESULTS = a copy of the demo results; open #/bgcs/BGC_003_NC_007199.1
```

Done when: the user has chosen A, B or C; for A the character shortcuts do nothing while nothing has the focus, work after a click on the track and with the focus anywhere in the card, the docs no longer carry the known limit, the frontend tests and build pass, and the render check was done.

Commit: `fix(web): the track's character shortcuts act only while the track has the focus (WCAG 2.2 SC 2.1.4)`

## Outcome

What changed: `utils/trackKeys.ts` lost `isPage` and the `page` argument of `keyTargetOf`: `trackKeyAction` answers `+ = - _ 0` and Left / Right only when the key's target is inside the track's card (the card itself included). `GenomicTrackCanvas` gives the card `tabIndex={-1}` and `focus:outline-none` (the `<main tabIndex={-1}>` precedent of T179 / T155: no tab stop, no ring, nothing to operate) and its chip now says "Active only while the focus is in this track: click it or Tab in." The Help page's Navigation bullet says the same. `trackKeys.test.mjs` (body rows now answer null, five more mutants of `trackKeyAction`, five mutants of `keyTargetOf`), `frontendGuidelines.test.mjs` (the card's three attributes, no ring, the chip, the banned old sentence; `isProgrammaticFocusTarget` now admits exactly `<main>` and the card, a test lists the two elements that drop the outline with no ring; mutants for each). README, `docs/step_01_bgc_mining.md`, `CLAUDE.md` and `.claude/rules/frontend.md` carry the new rule and no longer carry the "known limit".

A finding that is bigger than the card's premise (measured first, on the T189 base): T189 assumed a click or a drag on the canvas "leaves the focus on the body". It does not. The canvas is no focusable element, so Chrome focuses the nearest focusable ancestor, `<main id="main-content" tabIndex={-1}>` (T179's skip-link target), which is outside the card and is not the body. On the T189 build the keys were therefore dead after any click on the track: `+` did nothing (view unchanged), ArrowRight stayed on the same BGC; they worked only with literally nothing focused (page load, a click on the header, Escape) or with the focus on a card control. Option A fixes both ends.

Rendered probe (headless Chrome 154, 1280 x 700, `NC_007199.1` BGC_003, real `Input.dispatchKeyEvent` / `dispatchMouseEvent`, one fresh load per case, 224 cases per build, 0 errors; scratch scripts `probe206.mjs`, `summ206.py`). Cell = track acted (view changed, or another BGC opened), base / branch:

| focus place | focus after the setup (base -> branch) | `+` `=` `-` `_` `0` | Left / Right |
|---|---|---|---|
| nothing focused (page load) | body -> body | acts / nothing | acts / nothing |
| click on the header, the footer, a blank page area | body -> body | acts / nothing | acts / nothing |
| click on the canvas, the card's title, its legend, the minimap | `main` -> the card | nothing / acts | nothing / acts |
| drag of the canvas (it still pans) | `main` -> the card | nothing / acts | nothing / acts |
| Tab into the card (1 Tab from Next BGC lands on Zoom in) | zoom button (same) | acts / acts | acts / acts |
| card controls: Zoom in, Reset, Export; a gene arrow | same | acts / acts (a gene keeps its own arrows) | same |
| outside the card: inspector tab, Prev BGC, header tab, table row, assembly module, text field, scroll region | same | nothing / nothing | nothing / nothing |

The 12 places that were not meant to change read identical (row for row) on both builds; Space and Enter on the 16 buttons of the page (32 cases) are identical in 8 fields, none prevented; Ctrl / Meta / Alt + `= - 0 +` (24 cases, nothing focused and the card focused by a click) change no view on either build. A click on a canvas that is only partly in the window, and the key after it, do not scroll the page (scrollY unchanged at 1280 x 700 and 390 x 700, both builds). After a click on the canvas the card stays `document.activeElement` through three BGC changes forward and back (BGC_003 -> 004 -> 005 -> 006 -> 005 -> 004 -> 003: the card is not remounted), a click on a zoom button focuses the button (keys act), `+` after a real click on the minimap zooms (the click itself left the default view as it was, on both builds), a 200 px drag pans (as on the base) and the T185 zoom-with-a-focused-gene steps (Tab, Home, `+`, `+`, `0`) are identical on both builds.

The card draws nothing for its focus: `outline: 2px solid transparent` after the click and after the first key (Chrome turns `:focus-visible` on at that key), diff of the card region + 14 px margin is 0 px between "after the click" and "after the key"; between "before" and "after" it is 49 faint pixels (max 9 / 255 channel levels, all more than 20 px inside the card border; 26 px / 5 levels in dark mode), identical for a programmatic `focus()` and a real click and 0 after `blur()`: Chrome repaints a few anti-aliased edges inside the card when its (transparent) outline exists, no indicator. The rendered mutant without `focus:outline-none` draws the global cyan outline after the first key: 5,047 px. Gene ring behaviour (T186, 19 steps at 1280 light): identical on both builds. Where Tab goes after a click on the canvas changed: base `main` -> Tab "Back to BGC Explorer", Shift+Tab the "GCF Network" header tab; branch the card -> Tab "Zoom in genomic track", Shift+Tab "Next BGC" (the click is now the starting point inside the track's card).

Rendered mutants (three, each caught): no `tabIndex={-1}` (click then `+`: nothing, as on the base), no `focus:outline-none` (5,047 px of outline after the first key, behaviour unchanged), the body counts again (`nothingFocused` acts again). The frontend scans catch the first two by source and the third by `trackKeys.test.mjs`.

Layout A/B (every element's rect, 74 states x 6 configs: 1280 light and dark, 1024, 768, 390, 320): non-BGC pages 0 elements moved; BGC pages: only the chip line changes. At 1280 / 1024 only its width (dy 0); at 390 and 320 the sentence takes 2 and 3 lines (everything below moves down 20 px, nothing above moves); at 768 28 / 31 px. No sideways overflow (scrollWidth = clientWidth at 1280, 390 and 320, BGC page and the expanded Help section).

The Fullscreen structure viewer (T189 asked): with the overlay open, the keys do nothing while the focus is on its own button (a real click), and with nothing focused (a browser whose click does not focus a button) they now do nothing too (on the base they zoomed, reset and even opened another BGC under it). They still act when the focus is inside the covered card, which Tab / Shift+Tab reach (9 Shift+Tabs to a gene arrow, 23 Tabs to Zoom in) because the overlay is not modal: that is a separate, older defect with its own cost (SC 2.4.11), now card T219.

Not done / not verified: Safari and Firefox (a click on a button does not focus it there; WebKit's rule focuses the nearest mouse-focusable ancestor, which is now the card, but that was not run), a touch tap, a screen reader's announcement of a focused unnamed `div` (it is a generic container, like `<main>`; a `role="group"` with a name was left out because nothing in the card asks for it). A card-level `onKeyDown` would now do what the `window` listener does, with no `keyTargetOf` ancestor test: left as T189 built it so the one-listener scan and its mutants keep guarding it.

