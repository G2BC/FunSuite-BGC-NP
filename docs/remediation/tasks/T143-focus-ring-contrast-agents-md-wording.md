# T143 · The focus ring `AGENTS.md` prescribes (`ring-cyan-500`) measures 2.43:1 on white, and WCAG 2.2 wants 3:1: a rule conflict inside `AGENTS.md` that needs the user's decision (found in T101 and the end-to-end runs)

Phase 4 · effort S-M (mechanical sweep of 94 class strings in 26 web files: over the ~10-file guideline by design) · depends on: T142 (same web files; run after it) · **decided: option B (user, 2026-10-01, decision 27 on the board)** · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card, and **`AGENTS.md` is the user's file: a session does not edit it without the decision recorded below.**

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green. (This card is a mechanical sweep: the file count is the sweep's, not a design's.)
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, origin/main `878cf84`)

`AGENTS.md` contradicts itself:

- Line 42: "user interface components/graphical boundaries must achieve at least 3:1"; WCAG 2.2 SC 1.4.11 (Non-text Contrast, level AA) applies that 3:1 to the visual focus indicator.
- Lines 55 and 73 give `focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden` as the example ("e.g.") of "a clear, non-obscured focus indicator", and the test rule requires the ring to exist (`web/src/tests/frontendGuidelines.test.mjs` asserts the literal `focus-visible:ring-2 focus-visible:ring-cyan-500` six times).

The measured value of that example: cyan-500 (`#06b6d4`) is **2.43:1 on white, 2.32:1 on `slate-50` (the page background), 2.22:1 on `slate-100`**, so it fails in light mode; on the dark surfaces it is 7.90:1 (`dark-900`) and 8.21:1 (`dark-950`), so dark mode passes. T101 measured the same and left it as "project-wide convention of AGENTS.md". The convention is everywhere: 94 `focus-visible:ring-cyan-500` in 26 files of `web/src`, the global rule `:focus-visible { outline: 2px solid #06b6d4; outline-offset: 2px }` (`web/src/index.css:25-28`), 4 `ring-purple-500`, and one each of `ring-cyan-700` and `ring-cyan-400` already. `ring-offset-*` is not used anywhere. Because both lines say "e.g.", amending them is a wording change rather than a new rule, but the user's file overrides any skill and any card, so the choice is the user's.

## Decision (user, 2026-10-01): option B

"Follow recommendation on T143" (recorded as decision 27 on the board): option B below, its recommendation. Options A and C are not taken. The decision authorises editing only the focus-ring example of `AGENTS.md` (lines 55 and 73, plus the 3:1 sentence on line 55) and nothing else in that file. What the work found and did that this card did not foresee:

- The recount at the base (`78028e9`) was 115 `focus-visible:ring-cyan-500` in 32 files (104 in 31 `.tsx` files, 11 in the test file), not 94 in 26: T124, T125, T140-T142 added rings. 4 `ring-purple-500` (3 on the GCF network, 1 in the explorer grid) and 7 `focus:border-cyan-500` (inputs and selects, whose only declared cue is that border) were found too.
- `focus-visible:outline-hidden` is a Tailwind 4 name that the 3.4 build does not emit (T155, next card), so the global `:focus-visible` outline draws beside every ring; the example keeps the class exactly as decided, and the outline now takes the same themed colour (`--focus-ring`) so the two never disagree.
- The token: `focus: { DEFAULT: cyan-700, dark: cyan-400 }` in `tailwind.config.js`; the class strings spell the example pair literally (so `AGENTS.md`, the code and the tests are the same string) and the test pins the pair to the token.

The options as they were put to the user:

- **A. Keep the example and accept 2.43:1 in light mode.** No change; `AGENTS.md` gains a sentence that the ring is a supplement to a second cue. Cost: none. It fails SC 1.4.11 because no control changes a second cue by 3:1 on focus today. Not recommended.
- **B. Recommended. A darker ring in light mode: `focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-hidden`.** Cyan-700 measures 5.36:1 on white, 5.12:1 on `slate-50`, 4.89:1 on `slate-100`; cyan-400 measures 10.62:1 on `dark-900` and 11.03:1 on `dark-950`. `AGENTS.md` lines 55 and 73 change only their example (and line 55 adds "the ring must reach 3:1 against the surface in both themes"). Cost: 94 mechanical replacements in 26 files, the 6 test assertions, the global rule in `index.css`, and a visible change (a darker teal ring in light mode; the brand cyan stays in dark mode). Where a ring touches a filled `bg-cyan-700` button (T142 makes them so) add `ring-offset-2` with the surface colour so the ring does not merge with the fill. Put the colour in one Tailwind token (for example `focus` in `tailwind.config.js`) so a later change is one line.
- **C. A two-tone ring that passes on any surface and keeps the brand cyan.** A 2 px inner outline in `slate-900` (light) / white (dark) plus the 2 px cyan-500 ring, packaged as one `focus-ring` utility in `index.css` (`@layer components`) that replaces the 94 strings; `AGENTS.md` lines 55 and 73 then name the class. Cost: a new utility to keep right, the same sweep and tests, and a heavier ring on every control.

## Task card

**T143 · Move the focus ring to 3:1 (option B; adjust as noted for C) and amend the `AGENTS.md` example** — S-M · spec — · needs the decision above

Files: about 26 files under `web/src` (`grep -rln 'focus-visible:ring-cyan-500' web/src`), `web/src/index.css`, `web/tailwind.config.js` (the token), `web/src/tests/frontendGuidelines.test.mjs`, `AGENTS.md` (lines 55 and 73, only with the decision recorded).

Do:
1. Record the decision on the board (Decisions section, next free number) and in this card, and change `AGENTS.md` lines 55 and 73 as chosen. B: the example becomes `focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-hidden`, with the 3:1 sentence on line 55. C: the example names the `focus-ring` class.
2. Replace every `focus-visible:ring-cyan-500` (B: by the pair above, through the token; C: by the class) and the global `:focus-visible` colour (`index.css:25-28`) with a themed colour (a CSS variable set per theme). Leave `ring-purple-500` (4, the starfish views) only if it passes 3:1 on its surface (compute it); otherwise move it too.
3. `frontendGuidelines.test.mjs`: the six assertions of the old literal follow the new example, and a new scan fails on any `focus-visible:ring-<hue>-<shade>` whose ratio on white or on `slate-50` is under 3:1, or that has no `dark:` counterpart.
4. Live check: tab through the launcher, the explorer table, the inspector tabs and the visualizer in light and dark (headless Chrome, memory `headless-chrome-app-check.md`), and compute the ring's contrast against the rendered surface; report the numbers.

Verify:

```bash
grep -rn 'focus-visible:ring-cyan-500' web/src --include='*.tsx' | wc -l        # 94 before, 0 after (B)
npm --prefix web ci
npm --prefix web test
npm --prefix web run build
```

Done when: no focus indicator in `web/src` is below 3:1 against its surface in either theme, `AGENTS.md` and the tests describe the same ring, and the frontend tests and build pass. If the live check was not done, say so.

Commit: `fix(web): focus ring at 3:1 in light mode (cyan-700 / dark cyan-400) and the AGENTS.md example that prescribed cyan-500`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
