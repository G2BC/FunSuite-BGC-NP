# T181 · Web: two limits of the selected-state cues of the SVG figures that T174 measured and left: the selected gene's outline and the GCF halo scale with the figure's viewBox (0.9 px and 0.5 px wide at 390 px, no cue in a DPR-1 window), and the keyboard focus ring of a focused selected gene covers its outline (found in T174)

Phase 4 · effort S · depends on: T174 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-02, after T174)

T174 gave the Track canvas's selected gene (`stroke-slate-900 dark:stroke-white`) and the GCF network's selected-node halo (`stroke-cyan-700 dark:stroke-cyan-500`) 3:1 in both themes, measured from headless-Chrome screenshots of the demo `NC_007199.1` at 1280 px (gene outline against the canvas: light 17.85:1 as before, dark 1.12 to 19.94:1; halo ring: light 2.32 to 5.12:1, dark 8.21:1 as before). Two things it measured stay as they were, in the base build and the branch alike:

1. **A stroke written in drawing units shrinks with the figure.** The figures have `viewBox` 980 (track) and 1100 (GCF) and a `width="100%"`, so at 390 px the track is drawn at 0.36 and the GCF network at 0.27. The selected gene's 2.5-unit outline is 0.9 CSS px wide and the halo's 2-unit ring 0.54 px. At device pixel ratio 2 (a phone) the outline still reads (17.85:1 light, 19.94:1 dark, best pixel of its outer half); at DPR 1 (a narrow desktop window, and the default of the headless harness) its outer half is under half a pixel and the best pixel there is the gene's own fill: selected against resting reads 1.00 to 1.09:1 for every role colour, both themes, 390 px (`scale: 1` capture of `#/bgcs/BGC_009_NC_007199.1`). The glow, the bold locus tag and the inspector below are the cues left. The halo ring and the family circle behave the same. At 390 px the GCF details drawer (`absolute top-4 left-4 right-4`, 282 x 474 px at 54,115 of a 390 x 844 viewport) also lies over the selected node in the demo's layout, so the halo is not visible there at all and the drawer (`aria-expanded`, a named region) is the cue.
2. **The focus ring covers the selected gene's outline.** `SvgFocusRing d={pathData}` draws a 5 px neutral stroke under a 2.5 px `focus` stroke on the gene's own edge, which is exactly where the 2.5 px selected outline is. A keyboard-focused selected gene (Enter on it) therefore looks like a keyboard-focused unselected one, but for the 50 % cyan glow that stays on the arrow (measured with Enter, then ArrowRight to move the focus on: the outline is back as soon as the focus has left the gene). The GCF node does not have this: its ring is drawn at `r + 9` against the halo's `r + 6`.

## Task card

**T181 · Keep the selected cue visible at a small figure scale and beside the focus ring** — S · spec —

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/components/network/GcfNetworkGraph.tsx`, `web/src/components/common/SvgFocusRing.tsx` (only if the ring needs a new prop), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Decide per cue by the render whether it needs a width in CSS px. `vectorEffect="non-scaling-stroke"` (the focus ring already uses it) on the selected gene's outline and on the halo ring keeps them at their drawing width in pixels at any scale; check that 2.5 px does not eat an 8 px high arrow at 390 px (a smaller width at small scales may be needed), that the exported SVG still carries the outline (the exporter stamps `stroke` and `stroke-width` of the live figure; `vector-effect` is an attribute the clone keeps) and that no rect moves (colours and strokes only).
2. A focused selected gene: draw the ring outside the outline (the way the GCF node does, `r + 9` against `r + 6`): an outset arrow path in CSS px needs the figure's scale (`canvasBoxRef` width over `canvasWidth`, already measured for the popover), or give the selected outline a form the ring leaves visible. Keep T125's roving tabindex, `svg-own-focus-ring` and T158 / T169's placement.
3. At 390 px decide what carries the selected state of the GCF network under the details drawer (a bottom sheet, or the drawer below the figure), or write down that the drawer is the cue.
4. Extend `frontendGuidelines.test.mjs` so a selected-state SVG stroke without a pixel width, or a ring on a selected gene that equals the gene's own edge, fails.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
# rendering: #/bgcs/BGC_009_NC_007199.1 select a gene by click and by Enter (+ ArrowRight), #/gcf-network select a node; light and dark; 1280 px, and 390 px at device pixel ratio 1 and 2: the selected stroke against the resting one >= 3:1 at every width; bounding rects base vs branch 0 moved
```

Done when: the selected gene is told from its neighbours at 3:1 at 390 px in a DPR-1 window, a keyboard-focused selected gene shows both its ring and its outline, the GCF halo does not depend on a drawer-free layout, and the tests and build pass.

Commit: `fix(web): selected gene outline and node halo keep their width on a small figure and beside the focus ring`
