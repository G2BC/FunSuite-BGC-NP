# T162 · Web: the selected-state cue of six components is a `cyan-500` border or ring (2.43:1 on white), under the 3:1 that WCAG 2.2 SC 1.4.11 asks of a component's state (found in T143)

Phase 4 · effort S · depends on: T143 (the colour pair and the scan) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, after T143)

T143 swept the keyboard focus ring and focus border to 3:1 and added a scan for them. It left alone the colours that mark a component's *selected* state, which are not focus indicators but are "visual information required to identify states" in the words of SC 1.4.11, and so need 3:1 against their surroundings as well. Six of them are a `cyan-500` border or ring (2.43:1 on white, 2.32:1 on the slate-50 page, 2.22:1 on slate-100; on the dark surfaces 6.9:1 or better, so only light mode fails):

- `web/src/pages/VisualizerPage.tsx:261` the active inspector tab, `border-t-cyan-500` (the tab is also white against the strip and its text is cyan-700, so the state is not carried by this border alone: judge that before changing it);
- `web/src/components/discovery/TractabilityFunnel.tsx:156` the selected stage, `ring-2 ring-cyan-500`;
- `web/src/components/structure/AssemblyRibbon.tsx:75` the selected module, `border-cyan-500 ... ring-2 ring-cyan-400/40`;
- `web/src/pages/ProgressPage.tsx:663` the viewed step card, `border-cyan-500`;
- `web/src/components/network/GcfNetworkGraph.tsx:1276` the selected node's panel, `border-cyan-500`;
- `web/src/pages/HomePage.tsx:546` a selected launcher option, `border-cyan-500`.

(`inspector/GeneFeatureTable.tsx:216` draws a `ring-1 ring-cyan-500/40` row tint besides a background tint: a decoration, listed so nobody counts it.)

## Task card

**T162 · Give each selected-state cue 3:1 in light mode, or show that another cue carries the state** — S · spec —

Files: the six files above, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. For each cue decide by looking at the render whether the border is the only thing that tells the state (then `border-cyan-700 dark:border-cyan-500` or the focus pair: cyan-700 is 5.36:1 on white) or one of several (a filled tab, bold text, a check icon: then leave it and write the reason in a comment). Do not change a hover or a focus class: T143 owns those.
2. Extend the T143 scan (`scanFocusColours` in `frontendGuidelines.test.mjs`, which already has the palette table and the ratio code) to resting `border-*` / `ring-*` colour classes on an element that also carries `aria-selected`, `aria-pressed`, `aria-current` or a selected-state ternary: fail under 3:1 on white / slate-50 / slate-100 in light mode and on dark-950 / dark-900 / dark-800 in dark mode, with the file:line and the ratio. List the intentional exceptions by hand with the reason.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
# rendering: the six states in headless Chrome, light and dark, measured from a screenshot as in T143
```

Done when: no selected-state cue is under 3:1 against its surroundings unless another cue carries the state and a comment says so, the scan fails on a new one, and the tests and build pass.

Commit: `fix(web): selected-state borders and rings at 3:1 in light mode`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
