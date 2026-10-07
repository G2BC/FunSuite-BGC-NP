# T215 · Web: at 390 px the GCF details drawer hides the selected, keyboard-focused node and its ring entirely (found in T199)

**Status:** todo (decided 2026-10-07: option A, a drawer opened from the keyboard takes the focus)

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
