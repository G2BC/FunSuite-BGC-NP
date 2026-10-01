# T172 · Web: the three "running" elements that use `animate-pulse` fade their own text to 50 % opacity every cycle (found by T157's opacity scan and render check)

Phase 4 · effort S · depends on: T157 (the scan that lists them in `OPACITY_ALLOWED`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card. It does **not** touch the focus ring (T143) or the pending stage cards (T157).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, T157 done)

T157 added a source scan (`frontendGuidelines.test.mjs`, `scanOpacity`) that refuses a dimming class on an element that holds text. Tailwind's `animate-pulse` is one: its keyframes (`50% { opacity: .5 }`, 2 s, infinite) take the element, its text and its icons included, to half opacity at the midpoint of every cycle. Three elements pulse while a job runs, and each has an entry in `OPACITY_ALLOWED` (owed to this card):

| Element | Where | Contrast at full opacity | At the pulse midpoint (opacity .5), measured in headless Chrome (animation paused at 1 s) |
|---|---|---|---|
| The header pill "Executing Steps" (the label, the arrow, the `Activity` icon) | `components/layout/Navbar.tsx:142` (`animate-pulse` on the `<button>`) | light 8.14:1 text, 4.79:1 icon; dark 10.28 / 8.25 | light 2.41:1 text, 2.02:1 icon; dark 3.56:1 text, 3.02:1 icon |
| The status pill of the Progress page header ("running") | `pages/ProgressPage.tsx:425` | light 6.49:1; dark 7.41 | light 2.23:1; dark 2.93:1 |
| The running tool card (tool name, status pill, detail line, "Output:") | `pages/ProgressPage.tsx:746` (`animate-pulse` on the card) | light 7.4:1 detail line, 17.4:1 name; dark 7.18, 16.8 | light 2.31:1 detail, 3.37:1 name; dark 2.64:1 detail, 4.85:1 name |

The static rendering passes everywhere (T157's sweep freezes animations); only the animation takes the text under 4.5:1, for part of every 2 s cycle. WCAG 1.4.3 is judged on a static rendering, and a pulse under 3 flashes a second is not a seizure risk, so this is not a failure an audit tool reports, but the same card that removed `opacity-60` from the pending stage cards holds that an element's opacity is never how a state is drawn. The project rule for new or changed animations (`.claude/rules/frontend.md`) also asks for a `motion-reduce:` variant, which the three pulses lack.

A fourth finding of the same render pass, not a pulse: `components/discovery/ChemicalSpaceScatter.tsx:129,138` draw the two axis lines of the scatter as `<line stroke="currentColor" className="text-slate-300 dark:text-slate-700">` (measured on `#/discovery` in headless Chrome: stroke `rgb(203, 213, 225)` on white, 1.48:1 in light mode; `rgb(51, 65, 85)` on dark-900, 1.85:1 in dark mode). They are graphical objects the chart needs (SC 1.4.11, 3:1); neither T142's text and icon scan nor T157's icon scan reads a `<line>`. Recolour them (`text-slate-500 dark:text-slate-400`: 4.76:1 and 7.48:1) and teach a scan to read `stroke="currentColor"` shapes.

## Task card

**T172 · Keep the running-job cue, drop the text fade** — S · spec —

Files: `web/src/components/layout/Navbar.tsx`, `web/src/pages/ProgressPage.tsx`, `web/src/components/discovery/ChemicalSpaceScatter.tsx`, `web/tailwind.config.js` or `web/src/index.css` (a keyframe that animates something that holds no text), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Replace `animate-pulse` on the three elements by a cue that does not fade text: a halo (`box-shadow` or `outline` colour animating on the element, a keyframe `status-pulse` beside `spinSlow` in `index.css`) or a small pulsing dot (`aria-hidden`) that does not move the layout (an absolutely positioned dot, or one that replaces the `Activity` icon). Add `motion-reduce:animate-none` (the state stays readable by its words "running" and "Executing Steps"). Decorative glyphs that pulse (`Compass`, `Atom`, `UploadCloud`, the Home page dot) are not text and stay.
2. Drop the three `OPACITY_ALLOWED` entries (the test fails until you do: it counts the uses) and, if the axis lines fail, extend the T142 scan or add a test that reads `stroke="currentColor"` shapes with a class colour.
3. Live check (headless Chrome, a Progress page built from `JobManager` states, light and dark, 1280 and 390 px): pause the animation at several times of the cycle (`document.getAnimations()` `currentTime` 0, 500, 1000, 1500 ms) and compute the contrast of the three elements' text and icons from the composited colours: at least 4.5:1 text, 3:1 icon at every time; bounding rects of every route unchanged against the base build (0 moved at 0 px tolerance).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
grep -rn "animate-pulse" web/src --include='*.tsx' | grep -v tests
```

Done when: `OPACITY_ALLOWED` is empty or gone, the pulse cue holds 4.5:1 / 3:1 at every moment of its cycle, and the frontend tests and build pass. If the live render was not done, say so.

Commit: `fix(web): the running-job cue pulses a halo, not the text`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
