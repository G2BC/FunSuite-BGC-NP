# T155 · Web: `outline-hidden`, `shadow-xs` and `backdrop-blur-xs` are Tailwind 4 classes that emit nothing in the Tailwind 3.4 build; every keyboard focus draws the global outline beside the ring (found in T125)

Phase 4 · effort S · depends on: T143 (the focus-ring decision and its sweep) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, after T125)

`AGENTS.md` (lines 55 and 73) gives `focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden` as the example focus indicator, and the app follows it: **117 uses of `outline-hidden` in 31 `.tsx` files** under `web/src`. `outline-hidden` is a Tailwind **4** utility. The project is on Tailwind **3.4.19** (`web/package.json`, `web/node_modules/tailwindcss/package.json`), where the class does not exist: the built stylesheet (`npm --prefix web run build`) contains no rule for it (`grep -c "outline-hidden" web/dist/assets/*.css` is 0). The same holds for two more v4 renames the sources use (`shadow-sm` of v3 is `shadow-xs` of v4, and likewise for the blur): **`shadow-xs` 55 uses, `backdrop-blur-xs` 12, `drop-shadow-xs` 1, in 39 `.tsx` files in all, none emitted** (`grep -o "shadow-xs\|backdrop-blur-xs" web/dist/assets/*.css` finds nothing), so those elements have no shadow and no backdrop blur where the code says they do; `shadow-sm` and `backdrop-blur-sm` are emitted.

Measured in headless Chrome 154 on the built app (`#/gcf-network`, the "Zoom in network view" button, reached with real `Tab` key events, `:focus-visible` true): `outline: solid 2px rgb(6, 182, 212)` **and** `box-shadow: rgb(255,255,255) 0 0 0 0, rgb(6,182,212) 0 0 0 2px`. The outline is the global rule `:focus-visible { outline: 2px solid #06b6d4; outline-offset: 2px; }` of `web/src/index.css`, which the class was meant to switch off; the ring is the Tailwind ring. So every keyboard focus draws two cyan indicators (a 2 px outline 2 px outside a 2 px ring), not the single ring the class strings and the `AGENTS.md` example describe. Nothing is broken for the user (the focus is visible, twice), but the code says something the build does not do, and the T143 decision about the ring colour is about an indicator that is not the only one on screen.

**State after T143 (2026-10-01, decision 27, branch `t143-focus-ring-contrast`).** The ring colour is decided and swept: the example is `focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-hidden` (it still names `outline-hidden`: the user's decision kept it, so the class is this card's to fix) and the global `:focus-visible` outline now reads the same themed colour (`--focus-ring`: cyan-700 on light, cyan-400 on dark, from the `focus` token of `tailwind.config.js`), so while the dead class stays the outline and the ring never disagree. Two things to weigh in step 1: the 41 `focus:outline-hidden` and 7 `focus:border-cyan-700 dark:focus:border-cyan-400` (inputs and selects of the explorer filters, the gene table search and the GCF network toolbar) draw no ring: their only cue is the border change plus the global outline, so a working `outline-none` there leaves the border alone (cyan-700 on slate-100 is 4.89:1, but it is a 1 px border colour change on an input that was slate-300); and a ring that touches a filled control carries `focus-visible:ring-offset-2` (a gap, drawn at 2 to 4 px like the outline), so the outline and that ring coincide.

## Task card

**T155 · Make `outline-hidden` do what it says, or stop writing it** — S · spec —

Files: the 31 `.tsx` files that use `outline-hidden` (`grep -rl "outline-hidden" web/src --include='*.tsx'`; they overlap with the 94 class strings in 26 files of T143's sweep) and the 39 that use the `-xs` names, `AGENTS.md` (lines 55 and 73, the user's decision from T143), `web/src/index.css`, `web/src/tests/frontendGuidelines.test.mjs`. Do it **in the same pass as T143**: both rewrite the same class strings, and T143 is done (`t143-focus-ring-contrast`; recount there: 115 ring strings in 32 files).

Do:
1. Decide with T143 which indicator is wanted: **A (recommended)**: one ring. In Tailwind 3 the name is `outline-none` (`outline: 2px solid transparent; outline-offset: 2px`, which stays visible in forced-colours mode); `focus-visible:outline-none` has a higher specificity than the global `:focus-visible` rule, so it replaces `focus-visible:outline-hidden` one for one. **B**: keep the double indicator and drop the dead class (118 strings), saying in `AGENTS.md` that the global outline is the second tone. Either way the example in `AGENTS.md` must be a class the build emits.
2. Apply it with one scripted replacement, then measure (as above) that the focused outline is the chosen one on a button, a link, a `<summary>`, a row with `tabIndex` and an SVG node (`.svg-own-focus-ring` already sets `outline: none`, T125).
3. Replace `shadow-xs` with `shadow-sm` and `backdrop-blur-xs` with `backdrop-blur-sm` (the v3 names of the same sizes), look at the surfaces that gain a shadow and a blur (a screenshot in both themes of the cards, the drawer and the popovers), and keep the ones that look wrong out of the sweep with a reason. Extend `frontendGuidelines.test.mjs`: no class string uses a Tailwind 4-only utility (`outline-hidden`, `*-xs` shadows, blurs and radii), by a list of names verified against the built stylesheet.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
grep -o "outline-hidden\|shadow-xs\|backdrop-blur-xs" web/dist/assets/*.css   # nothing: no use of them is left in web/src either
# rendering: Tab to a button in headless Chrome: getComputedStyle(el).outline and boxShadow match the decision
```

Done when: the focused outline and ring of a button, a link, a summary and a row are the ones `AGENTS.md` describes, and a test fails on a utility the Tailwind 3 build does not emit.

Commit: `fix(web): focus classes that the Tailwind 3 build emits; one focus indicator`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
