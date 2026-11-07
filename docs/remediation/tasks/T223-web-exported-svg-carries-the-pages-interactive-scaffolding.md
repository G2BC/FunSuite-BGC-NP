# T223 · Web: the exported SVG of a figure carries the page's interactive scaffolding (transparent hit circles, `tabindex`, `role="button"`, `aria-expanded` / `aria-controls`) (found in T202)

**Status:** done (t418-t210-t223-t224-t739-web-small-fixes, commit 3 of that branch; measured in headless Chrome 157 at 1280 and 390 px, light and dark, base against branch (one SVG hash per figure from every window and theme, T202 holds), SVG export of the GCF network (2 nodes), the scatter (9 points) and the Track of BGC_007: base files held 2/9/3 `tabindex` and `role="button"`, 2 `aria-expanded` and 2 transparent hit circles on the network, and the classes `cursor-pointer svg-own-focus-ring`; the branch's hold none (the nodes, points and genes are `role="img"` with their `aria-label`, every `<title>` is kept, the network lost its 2 hit circles: 32 to 30 elements) and the rasterised files are identical to the base (0 of 1,599,264 / 806,112 / 922,752 pixels differ, max channel difference 0); unverified: a PNG of the same figures)

**Feature:** Figure export

Phase 4 · effort S · depends on: T202 (the reference instance the export reads: `web/src/components/common/ReferenceFrame.tsx`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in this file (`**Status:**` under the title; never in `docs/remediation/README.md`).

## Why this card exists (state on 2026-10-07, after T202)

The exporter (`web/src/utils/exportUtils.ts`) clones the figure's `<svg>` as it is and stamps computed styles on it, so the file carries what the page needs to be operated and nothing a figure in a paper needs. Measured in T202 (the GCF network of the demo variant `NC_007199.1m`, nine nodes, exported at the reference frame): the file holds nine transparent circles (`fill="rgba(0, 0, 0, 0)"`, `r="12.5"`: the 24 CSS px hit target of each node, T125), and each node's `<g>` keeps `role="button"`, `tabindex`, `aria-expanded`, `aria-controls` and `class="cursor-pointer svg-own-focus-ring"`, which mean nothing outside the page (a `tabindex="0"` on one node makes an SVG opened in a browser tab stop on it). The scatter's points keep `role="button"` and `tabindex="0"`, the Track's genes the same. The `<title>` of an edge and the `aria-label` of a node are the file's text alternatives and are worth keeping. Nothing is wrong with the figure itself: this is clutter, and a viewer that honours `tabindex` makes the file's own nodes focusable.

## Task card

**T223 · Strip the page's interactive scaffolding from the export, keep the text alternatives** — S · spec —

Files: `web/src/utils/exportUtils.ts` (`lightThemeClone` or a step beside `markTextsOnShapes`), `web/src/utils/exportSheet.ts` (a pure rule, if one can be written without a DOM), `web/src/tests/exportSheet.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Decide what a file keeps: the `<title>` and `aria-label` text alternatives stay; `tabindex`, `role="button"`, `aria-expanded`, `aria-controls`, the interaction `class` names and every shape that is fully transparent (fill and stroke) and only a hit target go.
2. Do it on the clone in the exporter, once, for every figure (not per figure), after the computed styles are stamped (a transparent circle is recognised by its stamped `fill` / `stroke`, not by a class name).
3. Measure on the three figures that the file renders pixel for pixel as before (a rasterised before / after), that the element count drops by the hit circles and that no text alternative is lost.
4. Pin it in `frontendGuidelines.test.mjs` / `exportSheet.test.mjs` with mutants.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8223 --no-browser   # RESULTS = a copy of the demo results; Export > SVG on #/gcf-network
```

Done when: an exported network has no `tabindex`, no `role="button"` and no transparent circle, still has its `<title>` and `aria-label` texts, renders as before, and the frontend tests and build pass.

Commit: `fix(web): the exported SVG no longer carries the page's hit circles, tab stops and button roles`

## Outcome

`stripInteractiveScaffolding` (pure over a minimal element, `utils/exportSheet.ts`), called once in `lightThemeClone` after the styles are stamped and the on-shape marks are made. A hit target is a leaf shape that paints nothing (fill none, `transparent` or alpha 0; no stroke that paints; opacity 0 also counts) with no `id`, `aria-label` or child, outside `defs` / `clipPath` / `mask` / `pattern` / `marker` / `symbol`. Tests: `exportSheet.test.mjs` (fake-element battery, a pin of the single call site, 34 mutants).
