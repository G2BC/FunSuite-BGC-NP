# T163 · Web: `scale-102`, `scale-130`, `aspect-4/3` (Tailwind 4 integer forms) and the classes of two plugins that were never installed (`animate-in` …, `scrollbar-*`) draw nothing in the Tailwind 3.4 build (found in T155)

Phase 4 · effort S · depends on: T155 (the engine-backed class test and its `KNOWN_V4_USES` list) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, after T155)

T155 replaced the Tailwind 4 names that have an exact Tailwind 3.4 spelling (`outline-hidden` → `outline-none`, `shadow-xs` / `shadow-2xs` → `shadow-sm`, `backdrop-blur-xs` → `backdrop-blur-sm`, `drop-shadow-xs` → `drop-shadow-sm`, `bg-white/98` → `bg-white/[0.98]`, `dark:bg-cyan-500/8` → `dark:bg-cyan-500/[0.08]`) and added a test that asks the installed Tailwind engine whether each class draws a rule. The same scan found six uses it did **not** sweep, because spelling them the 3.4 way would change what the page shows or does, which a name swap must not do. They are pinned in `KNOWN_V4_USES` of `web/src/tests/frontendGuidelines.test.mjs` (the T155 block) with this card's id, and each is dead today (the built stylesheet has no rule for it):

- `aspect-4/3` (Tailwind 4 takes any ratio, 3.4 only `aspect-[4/3]`, `aspect-square`, `aspect-video`): `components/discovery/MoleculeGallery.tsx:123` and `components/structure/ChemicalStructureViewer.tsx:157`. The boxes therefore have no aspect ratio at all. Measured on the built app (base of T155, `#/discovery`, 1280 px, the demo `NC_007199.1`): the five gallery tiles are 348 × 213, 266, 336, 393 and 216 px (ratios 1.63, 1.31, 1.04, 0.89, 1.61, not 1.33), the structure viewer on a BGC page 448 × 221 (2.03). `aspect-[4/3]` would make every tile 4:3, moving the boxes below them.
- `scale-102` (the selected state of `components/discovery/TractabilityFunnel.tsx:156` and `components/structure/AssemblyRibbon.tsx:75`): 3.4's scale steps are 50, 75, 90, 95, 100, 105, 110, 125, 150. `scale-[1.02]` is the faithful spelling and would make a selected card 2 % larger (the bounding rect of the selected element changes; a layout comparison must expect that).
- `hover:scale-130 focus:scale-130` (`components/discovery/ChemicalSpaceScatter.tsx:215`, an SVG `<circle role="button">`): `scale-125` or `scale-[1.3]` on an SVG shape scales around the SVG origin, not the circle's centre, so the point would fly across the chart unless the class string also carries `[transform-box:fill-box] origin-center`. The circle has no focus ring of its own (its only cue is the global outline: T155 removed its `focus:outline-hidden`, which would have left it with none); decide whether the scale or a ring is the cue.

Two more families draw nothing for a different reason: they belong to plugins the project never installed (`tailwindcss-animate`, `tailwind-scrollbar`; `web/package.json` has neither, `tailwind.config.js` has no plugin), so they are dead in Tailwind 3 and 4 alike and the T155 scan does not nominate them (it nominates Tailwind 4 spellings):

- `animate-in fade-in slide-in-from-top-2 zoom-in-95 duration-*`: `components/inspector/GeneFeatureTable.tsx:414`, `components/visualizer/GenomicTrackCanvas.tsx:956` (the gene popover), `pages/ProgressPage.tsx:330` (the completion dialog), `pages/HomePage.tsx:613`. The panels simply appear, with no fade or zoom.
- `scrollbar-none` (`components/layout/Navbar.tsx:196`, the strip of step tabs), `scrollbar-thin scrollbar-thumb-slate-800` (`pages/ProgressPage.tsx:817`, the terminal), `scrollbar-thin` (`pages/HomePage.tsx:564`): the browser's own scrollbars show.

## Task card

**T163 · Spell each of these so that the build draws it, or drop it with a reason** — S · spec —

Files: the nine `.tsx` files above, `web/src/index.css` (a keyframe or two, scrollbar rules), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. For each of the six pinned uses decide by looking at the render, light and dark, before and after: `aspect-[4/3]` (and say what the tiles then do with a tall or wide image: `object-contain`), or no ratio at all if the content-driven height is what the page needs; `scale-[1.02]` for the selected state, or a ring/border instead; the scatter point's hover scale with its transform origin, or none. Delete the row from `KNOWN_V4_USES` for each one fixed. A layout comparison (the bounding rect of every element, base against branch, as T124/T143/T155 did) must show exactly the boxes you meant to change and nothing else.
2. The plugin classes: do **not** add a dependency for them (CLAUDE.md: propose it first). Either write the effect in `index.css` (a short `@keyframes` and a class for the fade/zoom of a panel; `scrollbar-width: none` / `thin` on those three scrollers, `prefers-reduced-motion` honoured for the animation) or drop the class where the effect is not wanted. A scrollbar rule must not hide a scroller that has no other cue (T154/T161 own the navbar strip's reachability).
3. Extend the T155 test: add the plugin names (`animate-in`, `fade-in`, `slide-in-from-*`, `zoom-in-*`, `scrollbar-*`) to its candidate list, so the engine check covers them, and leave `KNOWN_V4_USES` empty.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
grep -rn "scale-102\|scale-130\|aspect-4/3\|animate-in\|scrollbar-thin\|scrollbar-none" web/src --include='*.tsx'   # nothing
# rendering: #/discovery, #/step2, a BGC page's structure tab, the Progress dialog, the gene popover: before/after, light and dark
```

Done when: no class in `web/src` is one that the installed Tailwind engine draws nothing for, `KNOWN_V4_USES` is empty, and the layout comparison shows only the boxes the card meant to move.

Commit: `fix(web): spell scale, aspect-ratio and animation classes the Tailwind 3 build emits`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
