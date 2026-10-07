# T225 · Web: while the GCF details drawer stays open the keyboard focus can come back to a node it covers, and at 390 px that node and its ring are hidden again (found in T215)

**Status:** todo (DECISION for the user: the options change what Shift+Tab and the arrow keys do while the drawer is open)

Phase 4 · effort S · depends on: T215 (a drawer that a key opened takes the focus), T199 (the node's ring layer) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T215)

T215 (option A of the user's decision) made Enter or Space on a GCF node move the keyboard focus into the details drawer, so the node that opened it is no longer the focus while the 282 x 473 px drawer lies over it at 390 px. It did not, and was not asked to, decide what happens when the drawer **stays open** and the keyboard focus goes back to the figure. Measured on the T215 branch (headless Chrome, real key events, the verification-only family of nine and five-family variants, 390 px, `getBoundingClientRect` + `document.elementsFromPoint` at 15-degree sectors of the node's focus ring; scratch `residual.mjs`):

- **R1, Enter on a node, then Shift+Tab** (the natural "go back" key; the drawer holds the focus, the previous tab stop is the node, the roving tab stop is the selected node): the focus is on the selected node, its ring is drawn (`:focus-visible`) and **24 of 24 sectors lie under the drawer, for 9 of 9 nodes of the family of nine (light) and of the five families (dark)**. On the base the focus never left the node, so Shift+Tab went to the zoom button: this route is new with T215, and it is one key from the state T215 removed. At 1280 px: 0 of 9 covered (the drawer is a 320 px column the figure does not reach in these samples).
- **R2, a click opens the drawer (the focus stays on the node, no ring), then an arrow key**: the focus moves to a neighbouring node and the first key turns the ring on: **24 of 24 sectors under the drawer, 9 of 9, on the base and on the branch alike** (the click path is unchanged by T215). At 1280 px: 0 of 9.

In both, nothing the person can see shows where the focus is (WCAG 2.2 SC 2.4.11 Focus Not Obscured, AA): the drawer is still open for the previous node, the ring is under it, the node's `aria-expanded` is the only trace. The drawer's own region is not focused, so its ring is not drawn either.

## Task card

**T225 · Decide what the open drawer does when the keyboard focus returns to a node it covers** — S · decision

Options (the user chooses; the author recommends A):

- **A. The drawer closes when a node takes a keyboard focus that it covers** (the result of Escape: `selectedNode` goes, the ring shows, the focus stays). The test is geometry, a pure helper (`rectsOverlap(drawerRect, nodeRect)`, `utils/graphNavigation.ts` or a new util, tested in `node:test`) read in the node's `onFocus` when `matches(':focus-visible')` and the drawer is open. Nothing changes at 1280 px where no node is covered, so the arrow keys between nodes keep every drawer open there; at 390 px an arrow after a click, or Shift+Tab out of the drawer, closes it (the selection is lost: the person asked to be on the figure again). One rule covers R1 and R2.
- **B. Only R1**: Shift+Tab from the drawer's first stop (the region, or the Close button) closes the drawer and puts the focus on the node that opened it, as Escape does. R2 stays (it is the click-then-keys mix, on the base too).
- **C. Leave as is** and record the reading of SC 2.4.11 that accepts a focus left under an overlay the person opened (the drawer stays open on purpose; Escape and the Close button are the documented ways back).

Files: `web/src/components/network/GcfNetworkGraph.tsx`, `web/src/utils/graphNavigation.ts` (or a new pure util) and its test, `web/src/tests/frontendGuidelines.test.mjs`.

Do (A):
1. Reproduce R1 and R2 on the T215 branch: `residual.mjs`-style probe at 390 px (select a node with a real Enter, press a real Shift+Tab; click a node, press an arrow), count the ring sectors whose topmost hit-testable element is outside the SVG.
2. Add the pure `rectsOverlap` (a node's box is its drawn circle, `r + ringRadius`, in CSS px from `getBoundingClientRect`), call it from `onFocus` when the node matches `:focus-visible` and `drawerRef.current` exists, and close the drawer with `closeDetails(false)` when they overlap. Keep the keyboard-only rule of T199 (`ringNodeId` is set for a keyboard focus only) and do not touch the click path or the list path.
3. Check that at 1280 px nothing changes (arrows with the drawer open keep it open when the node is not covered), that the ring shows after the close, that T215's Enter into the drawer and Escape back still pass, and that the drawer is not closed by a mouse hover or click.
4. Extend the T215 scan of `frontendGuidelines.test.mjs` with the rule and a mutant (the guard removed), and the helper's `node:test` with overlap cases.
5. Measure after: R1 and R2 at 390 and 1280 px over every node of the two samples; the GCF page's bounding rectangles unchanged at rest (A/B against the base).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8225 --no-browser   # RESULTS = a copy of the demo results plus the one-family variant; open #/gcf-network at 390 px, Tab to a node, Enter, Shift+Tab
```

Done when: at 390 px no keyboard focus is on a node the open drawer covers with its ring drawn under it (or the user records option C), the frontend tests and build pass, and the render check was done.

Commit: `fix(web): a GCF node that takes the keyboard focus under the open details drawer closes it, so the ring is never hidden`
