# T200 · Web: in dark mode the focus ring of a track gene reads 2.15 to 2.54:1 where it lies over a cyan, amber or green gene (found in T186)

**Status:** todo (decided 2026-10-07: the card's candidate, one ring-tone decision for T200, T212 and T216)

Phase 4 · effort S · depends on: T186 (the ring is now drawn over the neighbour it abuts, where it used to be covered) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Decided (the user, 2026-10-07)

**The card's candidate, as ONE ring-tone decision for the three figures.** The user followed the recommendation: a third stroke in `SvgFocusRing`, a 1 px line in the canvas colour (`#06090e` in dark mode, white in light mode) on each side of the neutral stroke, so the neutral tone always has the canvas colour beside it and the ring keeps 3:1 or more against whatever lies under it (step 2 of the card). It is decided once for the three rings that share the component: the track gene's (this card), the scatter point's (T212) and the GCF node's (T216). T212 and T216 apply this decision and pick no tone of their own. The card's other requirements stand: it works in both themes, exports as its light value (`withLightTheme`), `FOCUS_RING_*` stay the single source of the widths, `ringReachPx` / `revealRoomFor` grow with the new stroke, and the measurement of step 3 covers the scatter's and the GCF node's rings too.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T186)

`SvgFocusRing` is two strokes: a 5 px neutral one (slate-900 on the light canvas, white on the dark one) under a 2.5 px one in the focus colour (cyan-700 / cyan-400). They are chosen to hold 3:1 against the canvas (17.9:1 and 19.9:1) and against a gene's own edge on it. Where the ring lies over another gene's fill, which is what an abutting neighbour is, its contrast is that of the tones against the fill, and in dark mode those are low. The Track's role fills (`ROLE_COLORS` in `web/src/utils/colorScales.ts`) against the ring's best tone:

| fill | role | light: slate-900 | dark: white | dark: cyan-400 |
|---|---|---|---|---|
| `#6366f1` | core biosynthetic | 4.00 | 4.47 | 2.47 |
| `#06b6d4` | tailoring | 7.35 | **2.43** | 1.34 |
| `#f59e0b` | transport | 8.31 | **2.15** | 1.19 |
| `#10b981` | regulator | 7.04 | **2.54** | 1.40 |
| `#ec4899` | resistance | 5.06 | 3.53 | 1.95 |
| `#64748b` | other | 3.75 | 4.76 | 2.63 |

Light mode holds on every fill (3.75 or more). In dark mode the best tone is under 3:1 on three of the six, so the part of the ring that lies over a tailoring, transport or regulator gene reads 2.15 to 2.54:1.

Measured in T186 (headless Chrome 154, demo `NC_007199.1`, the focused state against the same state with the ring groups hidden, rays through each side of the arrow, the best tone of the ring against what is under it anywhere on the side): of the 576 (gene, side) measurements of the abutting genes of BGC_001, 006 and 007 (light and dark, 1280 and 390 px, DPR 1 and 2, with and without the gene selected; the same 576 twice, once under load and once idle) 17 read under 3:1 on the branch, 14 in dark mode (worst 2.23:1) and 3 in light mode (worst 2.54:1); of the 2548 measurements of every gene of the nine BGCs (light 1280 px DPR 2, dark 390 px DPR 1) 28, 25 in dark mode (worst 2.01:1) and 3 in light mode (worst 2.44:1). The base had the same value on 16 of those 28 (the neighbour is drawn earlier, so it never covered the ring there) and the ring painted over (1.0:1) on 8 more, which T186 fixed to the value above. So this is not the layer's doing: it is the ring's tones against a mid-luminance fill, and it shows wherever a neighbour abuts. The 3 light-mode sides are not explained by the fills (slate-900 reads 3.75 or more on all of them): look at what lies under them (a neighbour's border and the anti-aliased edge are the candidates) before deciding.

## Task card

**T200 · Keep the track gene's focus ring at 3:1 over a neighbour's fill in dark mode** — S · spec —

Files: `web/src/components/common/SvgFocusRing.tsx`, `web/src/utils/selectedStroke.ts` (the widths and the gap are there; a new stroke's width belongs there too, and `ringOffsetPx` / `ringReachPx` must stay true), `web/src/tests/frontendGuidelines.test.mjs`, `web/src/tests/selectedStroke.test.mjs`.

Do:
1. Reproduce: the table above computed from `ROLE_COLORS`, and a rendered check of the side that lies over a neighbour (a gene with an abutting neighbour of each of the three fills, dark mode, focused by the keyboard).
2. Decide the fix, with the user's design preferences in mind rather than by guessing. One candidate: a third stroke, a 1 px line in the canvas colour (`#06090e` in dark mode, white in light mode) on each side of the neutral stroke, so the neutral tone always has the canvas colour beside it and the ring keeps an edge of 3:1 or more against whatever lies under it. One stroke cannot do it: no single neutral holds 3:1 against the dark canvas and against cyan, amber and green fills at once. Whatever is chosen works in both themes, exports as its light value (`withLightTheme`), keeps `FOCUS_RING_*` the single source of the widths, and grows `ringReachPx` / `revealRoomFor` with the new stroke.
3. Measure after: the same rays, both themes, 1280 and 390 px, DPR 1 and 2: every side of the ring, over the canvas and over each of the six fills, reads 3:1 against what is under it; the scatter's and the GCF node's rings (the same component) are measured too.
4. Extend the guideline test with the table (the contrast of each tone against each `ROLE_COLORS` fill, computed from the palette, not typed) and a mutant that drops the new stroke.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8200 --no-browser   # RESULTS = a copy of the demo results
```

Done when: no side of a focused gene's ring, over the canvas or over any role fill, reads under 3:1 in either theme, the frontend tests and build pass, and the render check was done (say so if it was not).

Commit: `fix(web): the focus ring of a track gene holds 3:1 over a neighbouring gene's fill in dark mode`
