# T215 · Web: at 390 px the GCF details drawer hides the selected, keyboard-focused node and its ring entirely (found in T199)

**Status:** done (t215-web-gcf-drawer-takes-focus-from-the-keyboard, option A as decided 2026-10-07: Enter or Space on a node moves the focus into the drawer, Escape returns it to the node with its ring, a click is unchanged; verified with real key events on the family of nine and the five-family variant, 390 and 1280 px, light and dark, DPR 1 and 2, base against branch: focused thing under the drawer 108 of 108 node-states at 390 px on the base, 0 of 180 on the branch; the drawer's ring 5.12:1 or more, rAF frames, dev-bundle console, 5 rendered mutants, a layout A/B of 153,681 elements that moved 0; `npm --prefix web test` 701 pass + 17 skipped, build, ruff and the Python unit tier green; not verified: Safari/Firefox, a screen reader's announcement of the focused region, the tablet and sideways-phone sizes between the widths measured; left open as T225: the focus can still come back to a covered node while the drawer stays open)

Phase 4 · effort S · depends on: T181, T199 · spec: — · DECISION for the user first (option B reverses a T181 choice)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Decided (the user, 2026-10-07)

**Option A: a drawer opened from the keyboard takes the focus.** Enter or Space on a node (`handleNodeKeyDown`) passes `true` to `openDetails` (`moveFocusToPanel`), so nothing that holds the focus is under the drawer; a mouse click keeps the focus on the node (no ring, nothing to hide); Escape hands the focus back to the node with `closeDetails(true)`. B (move the drawer) and C (leave it and record a reading of SC 2.4.11) are not taken.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, while T199 was verified)

T181 left the GCF network's details drawer as the cue of a selected node at 390 px: "selection and drawer are one state (`selectedNode` opens it), it is named by the node, and the node is `aria-expanded` / `aria-controls`". On a phone the drawer is `absolute top-4 right-4 left-4` (282 x 473 px at 54, 16 px under the canvas's top edge, on the verification samples) over a canvas that the figure fills, so it lies over the node it opened for. T199 measured what that means for the keyboard focus indicator, on the verification-only family of nine and the five-family variant (390 px, light, mobile emulation; each node selected with a click event and then focused by the keyboard, so `aria-expanded="true"` and the ring is drawn; `document.elementsFromPoint` at every 5 degrees of the ring, the point counted as hidden when the topmost hit-testable element is not inside the SVG): **all 9 nodes have 100 % of their ring under the drawer** (each node scrolled into view first: an off-screen point has no `elementsFromPoint` answer), in both samples, on the base and on the branch alike (the drawer is HTML over the SVG, no change of T199 touches it). The focused node and its ring are therefore entirely hidden by author-created content, which WCAG 2.2 SC 2.4.11 (Focus Not Obscured, Minimum, AA) asks never to happen; whether content the person opened by their own action counts is a reading of the criterion, not a settled fact, so this card asks the user.

The code that makes the focus stay on the node: `openDetails(node, opener, moveFocusToPanel)` in `components/network/GcfNetworkGraph.tsx` ("a panel opened from the list takes the focus; one opened from a node leaves it on the node"); `closeDetails(true)` hands the focus back to the node.

## Task card

**T215 · Decide and fix where the focus is while the GCF drawer covers its node at 390 px** — S · decision

Options (the user chooses; the card's author recommends A):

- **A.** When the drawer is opened by the keyboard (Enter or Space on a node, `handleNodeKeyDown`), move the focus into the drawer (`moveFocusToPanel` true, the drawer already takes Escape and hands the focus back to the node with `closeDetails(true)`): nothing is focused under it. A mouse click keeps the focus on the node (no ring, nothing to hide). The drawer's own focus ring (`focus-visible:ring-2 ... ring-cyan-700`) is the indicator then.
- **B.** Keep the focus on the node and move the drawer so it never covers the focused node (a drawer under the canvas sits out of sight, T181; a drawer that moves to the other half of the canvas covers other nodes).
- **C.** Leave as is and record the reading of SC 2.4.11 that accepts it.

Files: `web/src/components/network/GcfNetworkGraph.tsx`, `web/src/tests/frontendGuidelines.test.mjs`.

Do (A):
1. Reproduce on the base: `drawer.mjs`-style measurement (select a node by a click event, focus it by the keyboard, count ring points whose topmost hit-testable element is outside the SVG) at 390 px, light and dark, on a family of nine (copy a demo `NC_007199.1` report, give its BGCs a shared `gcf_id`; verification-only, never bundled).
2. Pass `true` to `openDetails` from the keyboard branch of `handleNodeKeyDown` (`Enter` / ` `) only; keep `false` for the click.
3. Check Escape returns the focus to the node with its ring (T199's layer), and that Tab order inside the drawer is unchanged.
4. Extend the `T125` / `T199` scans of `frontendGuidelines.test.mjs` with the rule and a mutant (the keyboard branch passing `false`).
5. Measure after: the same count at 390 and 1280 px; no change for the click path; the GCF page's bounding rectangles unchanged (A/B against the base).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8215 --no-browser   # RESULTS = a copy of the demo results plus the one-family variant; open #/gcf-network at 390 px
```

Done when: with the drawer open over a node that was opened from the keyboard, nothing that holds the keyboard focus is hidden by it at 390 px (or the user records option C), the frontend tests and build pass, and the render check was done.

Commit: `fix(web): a GCF details drawer opened from the keyboard takes the focus, so it never hides the node that has it`

## Outcome

Branch `t215-web-gcf-drawer-takes-focus-from-the-keyboard` (one commit, based on `t202-web-export-at-one-reference-scale` d78aa23). Option A, as decided.

**The change** (`web/src/components/network/GcfNetworkGraph.tsx`): the Enter / Space branch of `handleNodeKeyDown` calls `openDetails(node, e.currentTarget, true)`; the click handler still passes `false`, the list buttons `true`. The existing effect on `panelFocusRequests` (declared above the early returns) focuses `drawerRef`, so the focus moves in the render that shows the drawer. Escape inside the drawer was already `closeDetails(true)`; Escape on a node is `closeDetails(false)`. Nothing else in the file changed.

**Focus target and semantics, and why.** The focus goes to the drawer's own region (`tabIndex={-1}`, `role="region"`, `aria-label="Details of <id>"`, its own `focus-visible` ring), not to the Close button and not to a heading: a screen reader announces the name of what was entered before any control; a key that opened the panel is never aimed at the control that closes it; it is the element the list path already focused, so there is one pattern. The drawer stays a non-modal region and is not made a `dialog`: it also opens by a click without taking the focus (a dialog that appears with no focus move is the wrong pattern), a dialog promises a focus scope this overlay must not have (it sits beside the page and the figure has to stay reachable), and the node already says `aria-expanded` / `aria-controls` (a disclosure). Tab inside it is unchanged (Close, the distances list when there is one, Inspect, then the page); Shift+Tab leaves it backwards for the node (the roving tab stop is the selected node). No Tab handler, no `inert`.

**Card text against the measured behaviour.** The card's measurement stood: at 390 px the focused node's ring was under the drawer for 9 of 9 nodes of both samples (base: 108 of 108 node-states over Enter and Space, light and dark, DPR 1 and 2; the ring is 24 of 24 sectors covered every time). At 1280 px the drawer (a 320 px column at the right of the canvas) covers none of the nodes of these samples (0 of 72 on the base), so the change is only felt at phone widths there. One point the card did not cover: "a mouse click keeps the focus on the node (no ring, nothing to hide)" is true until a key is pressed (Chrome turns `:focus-visible` on at the first key after a mouse focus), and then the arrows or Shift+Tab can put a ring under the open drawer: that is T225.

**Measured** (scratch scripts in `<scratchpad>/t215/cdp/`, verification-only samples, never bundled; two servers, one from a `git archive`-like copy of the base `src` + `web/dist`, one from the branch, no `.git` so the footers match):
- `probe.mjs`, every node of both samples, a real Enter and a real Space (`Input.dispatchKeyEvent`, `text` for the activation), then a real Escape, 390 and 1280 px, light and dark, DPR 1 and 2 at 390 px (180 node-states per build): focus after the key is the drawer 180 of 180 (base: the node 180 of 180); the focused thing is under something not its own in 0 of 180 (base 108 of 108 at 390 px, 0 of 72 at 1280 px); 0 px under the sticky header (the focus scroll only brings the drawer's top below it, T170, up to 67 px at 1280); after Escape the focus is on the same node, `:focus-visible` true, its ring layer drawn, the drawer shut and nothing covering it, 180 of 180 on both builds.
- `behave.mjs`, 30 steps with real mouse and key events (mouse click, Escape on a mouse-focused node, Enter / Space / Escape, Enter on a mouse-focused selected node, Tab through the drawer, Shift+Tab, the arrows / Home / End with the drawer shut, click then arrow, the list's Enter), base against branch at 390 and 1280 px: 22 steps are identical on both builds at both widths (the click path, Escape on a mouse-focused node, the arrows / Home / End with the drawer shut, click then arrow, the list path, the Tab order through the drawer: Close, Inspect, then the list summary); the 8 that differ are the 5 Enter / Space steps (the focus is the drawer, no node ring) and the Shift+Tab, Tab and Escape steps that follow one of them (Shift+Tab from the drawer reaches the node, where the base's Shift+Tab left the node for the zoom button).
- `ringpix.mjs`, the drawer's ring from pixels (the focused frame against the same frame with the drawer's ring and shadow off, four sides, 24 configurations: both samples, nodes 0 and 4, 390 DPR 1 and 2, 1280, light and dark; plus 320 and 768 px): 5.12:1 or more against the surface in light (cyan-700), 10.6:1 or more in dark (cyan-400); against the shadowed neighbouring pixel 3.57:1 or more.
- `frames.mjs` (a `requestAnimationFrame` log from the key): at 390 and 1280 px no painted frame has the drawer open and the focus still on the node (the base has 26 of 26); after Escape the first frame is the node with its ring and no drawer. `console.mjs` on a React development bundle: 0 console errors or warnings through Enter, Tab, Escape, Space, an arrow, a click and the list.
- Rendered mutants (`mkmut.py`, one anchor each, `vite build`, own ports): key branch back to `false` (the base's focus on the covered node), click path `true` (the click moves the focus), Close button as the target, Escape that drops the focus (the focus is the body), a Tab trap (Tab never leaves the drawer): each is read as such by `probe.mjs` / `behave.mjs`. The test scan catches the same five and a `dialog` role, `aria-modal`, an `inert` / `autoFocus` and a drawer without its ring classes.
- `layout2.mjs` + `cmp_layout.py`: the bounding rectangle of every element, base against branch, 260 states and 153,681 elements (every route and BGC tab of the demo at 1280 / 390 px light and 390 px dark / 768 px, the GCF page at rest, hovered, focused, selected, after a real Enter and after the Escape, in the grid layout, on the demo and the three variants): 0 moved, 0 missing.

**Residual, T225 (a decision).** R1: Enter, then a real Shift+Tab: the focus is on the selected node with its ring drawn and 24 of 24 sectors are under the drawer, 9 of 9 nodes of both samples at 390 px (a route the base did not have, because there the focus never left the node). R2: a click opens the drawer, then an arrow: the same, 9 of 9, on the base too. Both are 0 of 9 at 1280 px.

**Orientation while the focus is in the drawer and the node is still under it at 390 px.** The focus is the drawer: its box carries a 2 px cyan ring (above), its first line prints the BGC id (monospace), a screen reader announces `Details of <id>, region` on entry, and the node says `aria-expanded="true"`; no ring is drawn anywhere else, so there is no hidden focus indicator. The way back is Escape (documented in the help line under the title: "Escape closes them") or the Close button.

**Not verified.** Firefox and Safari (only Chrome 154 headless); a screen reader announcing the region on entry (inferred from `role="region"` + `aria-label`, not heard); the sizes between the widths measured (320, 390, 768, 1280 for the ring; 390 and 1280 for the matrix); the frame-level behaviour on a device with a real touch screen (a tap is a click event: the click path is unchanged).
