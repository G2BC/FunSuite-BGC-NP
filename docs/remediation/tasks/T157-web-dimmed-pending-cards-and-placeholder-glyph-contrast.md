# T157 · Web: the dimmed "pending" step cards of the Progress page (`opacity-60`) and two slate-300 placeholder glyphs are below WCAG AA (found by the T142 render sweep)

Phase 4 · effort S (one class on one card, two icon classes, one test) · depends on: T142 (the render sweep that found them) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card. It does **not** touch the focus ring (T143), the Tailwind 4 class names (T155) or the gradient buttons (T156).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, T142 done)

T142 measured the rendered contrast of every route, inspector tab and Progress-page job state in headless Chrome (text from composited colours, icons from their stroke) before and after its change: on the 13 routes and the 7 inspector tabs of three real samples, 96 distinct failing items (light and dark, 1280 and 390 px) went to 2, and on four job states of the Progress page (running at 5 % and 45 %, finished, failed; built with the real `JobManager`) 12 went to 7. What is left is not accent-hue text (T142's scope):

| What | Where | Measured | Cause |
|---|---|---|---|
| Text of a **pending** tool card: the tool names ("Tractability Gate, Stachelhaus-NN, ..."), the "Step 2/3/4" chip, the clock icon | `pages/ProgressPage.tsx:666` (`bg-slate-50 dark:bg-dark-950/60 border-slate-200 dark:border-slate-900 opacity-60`) | light 2.82:1 (text), 3.24:1 (chip), 2.26:1 (clock, icon 3:1 needed); dark 3.40:1 (text) | the card is drawn at 60 % opacity, which blends every colour of its text (slate-600 / slate-400, correct at full opacity: 7.6 / 7.8:1) toward the page |
| Two empty-state glyphs (`Compass`, `Atom`, `w-12 h-12 animate-pulse`) | `components/classification/ChemotaxonomyTree.tsx:20`, `components/structure/ChemicalStructureViewer.tsx:36` (`text-slate-300 dark:text-slate-600`) | light 1.48:1 | decorative placeholders beside an explanatory sentence; slate is a neutral hue, so T142's accent scan does not look at them |

`AssemblyRibbon.tsx:52,120` (two `text-slate-300` arrows between monomers) have the same class; check them in the live check on a Tier A BGC.

## Task card

**T157 · Keep the pending cards and the placeholder glyphs at AA** — S · spec —

Files: `web/src/pages/ProgressPage.tsx` (the pending branch of the tool card, line 666), `web/src/components/classification/ChemotaxonomyTree.tsx`, `web/src/components/structure/ChemicalStructureViewer.tsx`, `web/src/components/structure/AssemblyRibbon.tsx`, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Pending card: drop `opacity-60` and mark "not started" with what is already there (a dashed border, `border-slate-300 dark:border-slate-700`, the clock icon, the word "pending") so the text keeps its own colours (slate-600 / slate-400 or slate-700 / slate-300): the card then differs from a running or finished one by its border and background, not by faded text. If a dimmer look is wanted, dim only the border and the background.
2. Placeholder glyphs: `text-slate-300 dark:text-slate-600` becomes `text-slate-500 dark:text-slate-400` (4.76 / 7.8:1; the icon rule needs 3:1) on the three components, keeping `animate-pulse`.
3. Test: extend the T142 scan in `frontendGuidelines.test.mjs` so that (a) a lucide icon with a neutral hue is judged at 3:1 like the accent hues (drop the "a neutral hue is only judged against a fill of its own" shortcut for icons), (b) `opacity-*` on an element that holds text, on the Progress page's tool card, is refused (a regex on that one class string is enough; the sweep is the real check).
4. Live check as in T142 (headless Chrome, `memory/headless-chrome-app-check.md`, Progress page job states built with the real `JobManager`): the failing list of the Progress page must be empty in light and dark, 1280 and 390 px, and the layout must not move (bounding-rect A/B against the base build).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
grep -n "opacity-60" web/src/pages/ProgressPage.tsx
grep -rn "text-slate-300" web/src --include='*.tsx' | grep -v tests
```

Done when: the Progress page's pending cards and the three placeholder glyphs measure at least 4.5:1 (icons 3:1) in both themes, the scan covers neutral icons, and the frontend tests and build pass. If the live render was not done, say so.

Commit: `fix(web): pending step cards and placeholder glyphs at AA contrast`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
