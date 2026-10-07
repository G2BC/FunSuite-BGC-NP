# T199 · Web: the keyboard focus ring of a GCF network node is partly covered by what is drawn after it (found in T186)

Phase 4 · effort S · depends on: T186 (the scan `scanCoverableRings` that lists this ring, and `SvgFocusRing`'s `visible` layer) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-07, after T186)

T186 moved the keyboard focus ring of a Track gene out of the gene's own `<g>` into a layer after every arrow, because an SVG paints in document order and each gene drawn later painted over it, and added a scan (`scanCoverableRings` in `web/src/tests/frontendGuidelines.test.mjs`) that fails any `<SvgFocusRing>` without `visible` inside a component mapped over a list. The GCF network's node ring (`components/network/GcfNetworkGraph.tsx`, `<SvgFocusRing cx={node.x} cy={node.y} r={ringRadius} />`, inside the node's `<g>` that `visibleNodes.map` renders) is the one the scan lists as allowed, with a pinned count of 1, because it has the same shape of defect and T186 was about the Track.

Measured in T186, headless Chrome 154, light theme, DPR 2, on a copy of the demo `NC_007199.1` whose nine BGCs were all given `gcf_id: "GCF_00001"` (one family of nine: the nodes sit on a circle of 36 units radius, 9.7 CSS px apart at 390 px and 28 px at 1280 px; the file was a scratch variant, never the demo's own report): each node focused by the keyboard (a real key, then `focus()`), a screenshot of the focused state against the same state with the ring groups hidden, rays every 15 degrees from the node's centre, and the ring's width in CSS px and best contrast against what is under it along each ray.

| width | node focused by the keyboard | nodes with a ray where the ring is gone (width 0, 1.0:1 to 1.3:1), of 9 | of which on the ray toward a later neighbour |
|---|---|---|---|
| 1280 px | not selected | 9 (every node: BGC_001 to 009) | 4 (BGC_001, 004, 005, 006) |
| 390 px | not selected | 1 (BGC_001; the others keep 1 to 2 px of a 4 px ring where a neighbour is near) | 0 |
| 390 px | selected | 3 (BGC_001, 002, 008; BGC_009 reads 1.69:1) | 0 |

In the crops what covers the ring is, on most of those rays, not a neighbour's body but the id label printed above the focused node (`BGC_00N_NC_007199.1`), the family label (`GCF_00001`), both drawn in the labels layer in front of every node, and the active-family glow circle that every member of the focused node's family draws (`r + 4`, 2 px stroke). The Track's ring is a different case (a neighbour's arrow); this one is a text in front. Whether labels drawn over a focus ring are acceptable (they are text the person needs) or the ring must show through is the open question.

## Task card

**T199 · Keep the GCF node's keyboard ring visible all round** — S · spec —

Files: `web/src/components/network/GcfNetworkGraph.tsx`, `web/src/components/common/SvgFocusRing.tsx` (its `visible` prop exists), `web/src/tests/frontendGuidelines.test.mjs` (`COVERABLE_RINGS_ALLOWED` loses its entry).

Do:
1. Reproduce on the base: the table above, with your own scratch family (a copy of a sample whose `sample_id` equals its directory name and whose BGCs share a `gcf_id`), keyboard focus only (a click focuses a node too and draws no ring).
2. Decide what draws over the ring, from the crops (labels, glows, neighbours), and fix it the way T173 / T186 did where it is a shape: keep the focused node in state set only when `element.matches(':focus-visible')` (the `focusedNode` state exists and is set on every focus: a mouse focus must not show a ring), cleared by the blur and when the filter or the layout removes the node, and render one `<SvgFocusRing visible .../>` after the node layer, at the node's own radius (`ringRadius`, with the selected node's offset of T181), inside whatever clip the nodes have. For a label that covers the ring, say in the card's report whether the label moved or the ring is drawn over it, and why.
3. Measure after: the same rays, light and dark, 1280 and 390 px, DPR 1 and 2, selected and unselected: no ray where the ring is gone, and a bounding-rect comparison of the unaffected routes, base against branch, 0 moved.
4. Remove the entry from `COVERABLE_RINGS_ALLOWED` (the test then fails any ring left in a mapped node) and add mutants for the new layer as T186's `ringLayerFindings` has for the Track.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8199 --no-browser   # RESULTS = a copy of the demo results plus the one-family variant
```

Done when: no ray of a focused GCF node's ring reads 1.0:1 at 1280 and 390 px in either theme, the allow-list entry is gone, the frontend tests and build pass, and the render check was done (say so if it was not).

Commit: `fix(web): the focus ring of a GCF node is drawn after what would cover it`

## Outcome (2026-10-07, branch `t199-web-gcf-node-focus-ring-not-covered`)

The card's "Why" no longer held on its base: T187 had placed the id labels outside the focused node's halo and ring, so the id label covers nothing. Re-measured first, on the family of nine and two more verification-only samples (44 configurations, 504 node-states per build, DPR 1 and 2, both themes, 1280 and 390 px, orbit and grid, selected or not): what paints over the ring is the nodes drawn LATER (the 2 px opaque stroke of a family-mate's active-family glow and its body: 650 of the 679 painted-over sectors of the DPR 2 runs; labels, 29), and the base still had a ray with no ring (visible width 0, 1.0:1) at 80 of 126 node-states at 390 px with a node selected. The fix is the one T186 used for the Track: one `<SvgFocusRing visible>` layer, the last child of the `<svg>`, from a state a keyboard focus sets (`ringNodeId`), at the T181 offsets, with `COVERABLE_RINGS_ALLOWED` emptied and a scan with mutants for the layer (`gcfRingFindings`). Where the ring crosses a family label (28 of 288 node-states, only with a node selected) the ring is on top. The board row has the numbers; the follow-ups are T215 (the drawer hides the focused node at 390 px) and T216 (the ring's contrast over a tone-alike shape).
