# T200 · Web: in dark mode the focus ring of a track gene reads 2.15 to 2.54:1 where it lies over a cyan, amber or green gene (found in T186)

**Status:** done (t200-web-svg-focus-ring-third-stroke-for-every-fill, one commit on t207-web-narrow-gene-locus-tag-left-out; the ring-on / ring-off pair on 43,856 rays of the three figures, DPR 1 and 2, 1280 and 390 px (the scatter at five widths), light and dark, base against branch: 384 rays under 3:1 (worst 1.50) to 11 (worst 1.66), card T222 for the 11; the keyline is 2 px, not the card's 1 px, because 1 px left 9 rays under 3:1 at DPR 1; web tests 692 pass + 17 skip (709 pass with a demo report), build, unit tier 2926 passed, ruff 0; base-vs-branch bounding rectangles of 11 comparisons: 0 moved at rest, only the id label of a pointed or selected GCF node moved (2 to 4 px); not verified in Firefox or Safari, on a touch device, or with the real Inter and JetBrains Mono faces)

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

## Outcome (T200, 2026-10-07)

**Decision** (the user, "follow recommendations"): the candidate of this card, a third stroke in the canvas colour on each side of the neutral stroke, in `SvgFocusRing` for the three figures (it settles T212 and T216 too). **One deviation, measured:** the line is 2 px, not 1 px. The stroke is called the keyline in the code (`FOCUS_RING_KEYLINE_PX`, `FOCUS_RING_STROKES`), because "halo" already names the selected node's ring.

**Why 2 px.** At device pixel ratio 1 a 1 px line lands on two half-covered pixels in the worst phase (a blend that reads 2.6:1 against a cyan fill); a 2 px one always has a pixel it covers whole (the rule of the 2 px selected outline, T181). Measured on the same rays with the same script (ring-on against ring-off capture of the SAME focused state, the best contrast along each ray inside the ring's band; Track: the 9 genes with abutting neighbours in 6 configurations, 760 rays; GCF network: 8 configurations, 1,728 rays; scatter: 7 configurations, 197 points, 2 px only):

| keyline | Track rays < 3:1 (worst) | GCF rays < 3:1 (worst) | at DPR 2 |
|---|---|---|---|
| none (the base) | 13 (2.23) | 28 (1.55) | 4 Track and 8 GCF rays under 3:1 |
| 1 px, ring pushed out by it | 5 (2.52) | 4 (2.69) | none |
| 1.5 px | 1 (2.47) | 0 (3.33) | none |
| 2 px (chosen) | 0 (3.05) | 0 (3.33) | none |

Changing it back to 1 px is the one constant `FOCUS_RING_KEYLINE_PX` (and the numbers `selectedStroke.test.mjs` and `frontendGuidelines.test.mjs` pin).

**Final measurement** (base = t207, branch = this commit; both served from copies without `.git`; 24 rays per node and point, 8 per gene side; a pair is kept when the frame beyond 24 px of the shape is identical but for 40 pixels of a glow raster):

| figure | configurations | rays | base < 3:1 (worst) | branch < 3:1 (worst) |
|---|---|---|---|---|
| Track, the 9 genes with abutting neighbours | 16: light and dark, 1280 and 390 px, DPR 1 and 2, with and without the gene selected | 1,024 | 13 (2.23) | 0 (3.05) |
| Track, every gene of the nine BGCs | 4: light 1280 DPR 2, dark 390 DPR 1, dark 1280 DPR 1, light 390 DPR 2, both modes (1,320 gene-states, 4,936 sides) | 9,712 | 39 (1.95) | 7 (1.66) |
| GCF network | 70: family of nine, five families, 36 BGCs, orbit and grid, both themes, 1280 and 390 px, DPR 1 and 2, with and without a node selected (792 node-states) | 19,008 | 217 (1.55) | 4 (2.11) |
| Scatter | 40: the demo, a 40-point and an extremes variant, five widths, both themes, DPR 1 and 2 (588 point-states) | 14,112 | 115 (1.50) | 0 (3.56) |

T186's own per-side measure (the min over a side's rays of the outer band and of the inner band, the better of the two) reads 10 of 544 sides on the base and 4 on the branch for the first row and 33 of 4,936 and 9 for the second; the 4 of the first row are the 4.2 px gene `gliI` at 390 px, whose two rays read 4.8 and 10.6:1 along the whole ring but in different bands, so that measure is not used as the criterion. The 11 rays under 3:1 are card T222 (a selected gene's ring over the Track's title text or a 4 to 5 px gene; a node's ring along its family's cyan label or dashed edge). The measuring script had three faults at first, found and fixed on both builds before any number above was taken (a ray stepped exactly 1 px over a half-pixel grid skipped pixels, a fractional clip made one image pixel 0.99 CSS px, the inner band stopped at the gene's centre on genes thinner than the ring), so no number of the earlier runs is used.

**Geometry.** `ringOffsetPx` now puts the ring's OUTERMOST stroke, the keyline, `FOCUS_RING_GAP_PX` beyond a selected shape's outline (7.75 px for a gene instead of 5.75, 6.75 for a node), `ringReachPx` ends at the keyline (12.25 px, 15 at the head's tip), `FOCUS_RING_HALF_WIDTH_PX` (4.5) is the reach of a ring on a shape's own edge, `revealRoomFor` grows the reveal reach and margin of every focused gene to it (12.5 canvas px at 390 px), the GCF labels' anchors and the scatter's `POINT_RING_REACH` read it, and `END_MARGIN_PX` went from 2 to 0 so that nothing of the scatter moves at rest. Base-vs-branch bounding rectangles (17 routes, the inspector's tabs and the network's states; the demo at 1280 light and dark, 1024, 768, 390 light and dark and 320 px, and four variants): 0 elements moved at rest on any page, `#/discovery` included; the only elements that moved are the id label (`<g>` and `<text>`) of a pointed or selected GCF node, 2 to 4 px, because it keeps clear of the wider ring (8 to 10 elements per comparison).

**Export.** The ring is state-only. A click on the export button moves the focus off the gene and the blur clears the ring, so the export has none (an export taken with no gene focused is byte for byte the base's). Exported with a gene still focused (a programmatic click leaves the focus; Safari does not focus a clicked button) the ring is in the file as three paths with their light-theme values (white 9 px, slate-900 5 px, cyan-700 2.5 px, in the file's units: the export drops `vector-effect`), and the file from a dark page is byte for byte the one from a light page (checked on BGC_007, gene `gliJ`, on the final build).

**Tests.** `frontendGuidelines.test.mjs`: the stroke table (order, widths from the constants, a `dark:` pair each, the component spelling neither a tone nor a width), the three tones from the palette on every canvas of both themes, the dark keyline equal to the dark canvas the Track and the network paint, the any-fill rule over `ROLE_COLORS`, `CLASS_COLORS`, `TOOL_COLORS`, the scatter's pathway colours, the grey ramp and an RGB grid (4.2:1 at least), the card's table reproduced (the neutral stroke alone under 3:1 on the tailoring, transport and regulator fills in the dark theme: 2.43 / 2.15 / 2.54), mutants (no keyline, not the canvas colour, a typed width, no dark pair, no `non-scaling-stroke`, a slice of the table, a missing circle form), and the reach of every focused gene in `revealRoomFor`; `selectedStroke.test.mjs`: the offsets, reaches and the reveal of an unselected gene at 0.36 and 0.25; `scatterLayout.test.mjs`: the margins stay 22.5 px. Removing the keyline row from the real `selectedStroke.ts` fails 6 tests.

**Commands.**

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8200 --no-browser   # RESULTS = a copy of the demo results; Tab to a gene of a BGC page, a node of #/gcf-network, a point of #/discovery, in light and dark
```
