# T174 · Web: the selected-state cue of two SVG figures is an attribute colour the T162 scan cannot read: the Track canvas's selected gene is outlined in slate-900 (about 1.1:1 on the dark canvas) and the GCF network's selected node has a cyan-500 halo (2.32:1 on the light canvas) (found in T162)

Phase 4 · effort S · depends on: T162 (the scan and the colour pair) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, after T162)

T162 put every selected-state border, ring and native-input accent that is written as a Tailwind class at 3:1 and added a scan for them. The scan reads class strings; two selected-state cues are SVG presentation attributes (a hex colour on an element), so it cannot see them, and each was measured in the render (headless Chrome 154, the demo `NC_007199.1`, selected vs unselected at 1280 px):

- `web/src/components/visualizer/GenomicTrackCanvas.tsx` (the gene arrow, `stroke={isSelected ? '#0f172a' : ...}` with `strokeWidth` 2.5 against 1, `filter` `drop-shadow(0 0 6px rgba(6,182,212,0.5))`): in light mode the near-black outline is 17.6:1 on the canvas and carries the state; in dark mode the same `#0f172a` outline is about 1.1:1 on the `dark-950` canvas, so only the faint 50 % cyan glow tells the selected gene from its neighbours (rendered: the arrow keeps its role colour, the outline is invisible).
- `web/src/components/network/GcfNetworkGraph.tsx` (the selected node's halo, `fill="#06b6d4" fillOpacity={0.25} stroke="#06b6d4" strokeWidth={2}`, drawn around a node that is also larger, 12 against 8, and has its id printed above it and a details drawer open): the halo stroke is cyan-500, 2.32:1 on the slate-50 canvas in light mode. T162 left it because the enlarged node, the label and the drawer carry the state too; the legend swatch "Selected BGC Node" (`border-2 border-cyan-400 bg-cyan-500/20`) copies the halo.

## Task card

**T174 · Give both cues 3:1 on their canvas in both themes without breaking the SVG export** — S · spec —

Files: the two components above, `web/src/utils/` (the SVG/PNG export helpers, to be located by grep for `XMLSerializer` / `createObjectURL`), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Decide per cue by the render whether the colour is the only thing that tells the state; for the track gene it is (dark mode), for the GCF halo it is not (leave it with a comment, or take the pair if it is cheap).
2. A theme-aware stroke needs a class (`stroke-slate-900 dark:stroke-white`, `stroke-cyan-700 dark:stroke-cyan-400`), which a standalone exported SVG does not carry: read how the export inlines the `dark:` classes first (card T165 found that an export taken from a dark page keeps `dark:fill-*` labels in a light colour on the white sheet) and make the selected outline survive it, or pick one stroke that holds 3:1 on both canvases (white-on-dark and slate-900-on-light cannot be one colour: use the class and the export's own inlining).
3. Extend the T162 scan (`scanSelectedCues` in `frontendGuidelines.test.mjs`) or add a sibling that reads the `stroke="#hex"` of an element whose `isSelected` condition chooses it, and fails under 3:1 on the light canvas (white, slate-50) and the dark one (dark-950, dark-900) with file:line and ratio.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
# rendering: the selected gene and the selected node, light and dark, 1280 and 390 px, measured from a screenshot as in T162
```

Done when: the selected gene is distinguishable from an unselected one at 3:1 in dark mode, the halo either holds 3:1 or a comment names the cues that carry the state, an exported SVG of each figure shows the selection, and the tests and build pass.

Commit: `fix(web): selected gene outline and selected node halo at 3:1 in both themes`
