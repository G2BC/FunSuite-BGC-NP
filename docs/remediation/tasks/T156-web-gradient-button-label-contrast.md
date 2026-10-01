# T156 · Web: the dark label of four gradient call-to-action buttons is 3.2-3.75:1 at the gradient's far end (found by the T142 contrast scan)

Phase 4 · effort S (four class strings and their `hover:` stops, one test list entry each) · depends on: T142 (the scan that finds them, and the `KNOWN_DEVIATIONS` list that holds them) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card. It does **not** touch the focus ring (T143) or the Tailwind 4 class names (T155).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, T142 done)

T142 brought every accent text class, every white-on-fill pair and the skip link to WCAG 2.2 AA (4.5:1 for text) and added a scan to `web/src/tests/frontendGuidelines.test.mjs` that computes each colour pair of a class string from Tailwind's hex table. The scan also found four buttons whose label is `text-slate-950` on a **gradient**, which T142's scope (accent text colours, `bg-cyan-600` + white, badges, legend, skip link) did not include. A label wider than half the button reaches the far end of the gradient, where slate-950 (`#020617`) measures:

| Button | Gradient | slate-950 at the cyan end | at the far end | Where |
|---|---|---|---|---|
| "Go to Home (Upload & Execute)" | `from-cyan-500 to-indigo-600` (`hover:from-cyan-400 hover:to-indigo-500`) | 8.31:1 | indigo-600 **3.21:1** (80 % along: 3.70:1; hover end indigo-500 4.52:1) | `pages/DashboardPage.tsx:62`, `DiscoveryPage.tsx:85`, `ExplorerPage.tsx:57` (the no-dataset empty states) |
| "Start Pipeline" | `from-cyan-500 via-emerald-500 to-purple-600` (`hover:from-cyan-400 hover:to-purple-500`) | 8.31:1 (emerald-500 7.95:1) | purple-600 **3.75:1** (hover end purple-500 5.10:1) | `pages/HomePage.tsx:1119`, the launcher's main button |

The scan lists them in `KNOWN_DEVIATIONS` (T156) so that they cannot grow: the entries are removed by this card.

## Task card

**T156 · Give the gradient call-to-action buttons a 4.5:1 label** — S · spec —

Files: `web/src/pages/DashboardPage.tsx`, `DiscoveryPage.tsx`, `ExplorerPage.tsx`, `HomePage.tsx` (the four class strings), `web/src/tests/frontendGuidelines.test.mjs` (drop the four `KNOWN_DEVIATIONS` entries).

Do (the choice is a design one, so the first option is the proposal and the second the alternative; either is a class change only, no layout):
1. **Lighten the far stop** so the dark label keeps the brand gradient: `to-indigo-600` becomes `to-indigo-400` (slate-950 6.76:1) and `to-purple-600` becomes `to-purple-400` (7.63:1); the hover stops stay one step darker than the resting ones but not below 500 (`hover:to-indigo-500` is 4.52:1, `hover:to-purple-500` 5.10:1; both pass).
2. Or **darken every stop and switch the label to white**: `from-cyan-700 via-emerald-700 to-purple-700` with `text-white` (5.36 / 5.48 / 6.98:1), hover `-800`. The spinner and the `Play` glyph of the launcher button use `slate-950` (`border-slate-950`, `fill-slate-950`): switch them with the label.
3. Remove the four `KNOWN_DEVIATIONS` entries; the scan then judges the new classes, and `npm --prefix web test` fails if any is left.
4. Live check in headless Chrome (memory `headless-chrome-app-check.md`), light and dark: measure the label against the gradient at its left and right edge from the rendered pixels, not from the stops; screenshot the launcher and an empty-state page before and after, and say that the hue stays recognisable.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
# the four buttons, before the change (the scan prints each pair):
grep -n "from-cyan-500" web/src/pages/DashboardPage.tsx web/src/pages/HomePage.tsx
```

Done when: no `KNOWN_DEVIATIONS` entry is left, the four labels measure at least 4.5:1 along their whole length in both themes, and the frontend tests and build pass. If the live render was not done, say so.

Commit: `fix(web): 4.5:1 labels on the four gradient call-to-action buttons`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
