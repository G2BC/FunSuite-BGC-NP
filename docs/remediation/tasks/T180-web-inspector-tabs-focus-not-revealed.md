# T180 · Web: the BGC inspector's tab strip leaves a keyboard-focused tab up to 240 px beyond the screen edge (T161's `revealFocused` reached the navbar and the About pills only), found by T173's sweep

Phase 4 · effort S · depends on: T161 (its technique and its `revealFocused`), T173 (its sweep found it) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-02, T173 done)

`pages/VisualizerPage.tsx` draws the BGC inspector's tabs as `<div role="tablist" ... className="flex items-center gap-2 border-b ... pb-1 overflow-x-auto">` holding seven `<button role="tab">`. The strip scrolls sideways whenever its tabs are wider than the page (every width up to 1280 px: 3 tabs at 320 and 390 px, the last tab at 1280 px). Chrome does not scroll a focused element once 32 px of it are inside a scroller (`kMinIntersectForReveal`), so Tab (every tab is a stop) lands on a tab that is mostly outside the strip: its label is cut and so is the right side of its ring. T161 fixed this for the navbar strip and the About pills with `onFocus={revealFocused}` (`utils/focusScroll.ts`) and `scroll-m-1.5`; the inspector's strip was not given them.

Measured by T173 on the base build (headless Chrome 154, real Tab key events, the demo `NC_007199.1`, the seven inspector tabs of `BGC_003_NC_007199.1`; the box of the focused tab against the viewport):

| width | tabs left partly outside | beyond the right edge of the strip |
|---|---|---|
| 320 px | `Step 4: Bioactivity & ADMET`, `starfish Mobilome Deep-Dive`, `MIBiG Synteny` | 212, 239 and 136 px |
| 390 px | `Step 3: Chemotaxonomy`, `Gene & Domain Features`, `Tool Consensus Matrix` | 151, 207 and 192 px |
| 1280 px | `starfish Mobilome Deep-Dive` | 187 px |

That is 21 stops at 320 and at 390 px and 7 at 1280 px (each tab state of the page repeats them). T161's pixel sweep does not count them: the sides of the ring that are on screen read 5.1:1, and the far sides are scored `off`.

## Task card

**T180 · Reveal the focused inspector tab** — S · spec —

Files: `web/src/pages/VisualizerPage.tsx` (the tab buttons), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Reproduce on the base build: Tab through the inspector tabs at 320, 390 and 1280 px and print, per stop, the focused box against the viewport and the strip.
2. Give each tab `onFocus={revealFocused}` and `scroll-m-1.5` (the T161 recipe: the scroll margin is the room for the 4 px of ring and offset inside the strip's edge). Keep the inset ring (`focus-visible:ring-inset`) and the inside outline already there.
3. A source test: every `role="tab"` button of a `role="tablist"` that scrolls (`overflow-x-auto`) carries both, and scan the rest of `web/src` for another horizontally scrolling strip of focusable controls that does not.
4. Render check at 1280, 390 and 320 px, light and dark: no focused tab extends beyond the strip's edge; the page's bounding rects are unchanged (focus scrolling moves the strip's `scrollLeft` only).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8180 --no-browser   # RESULTS = a copy of the demo results
```

Done when: after Tab to each of the seven tabs at 1280, 390 and 320 px every tab is wholly inside the strip (or at its edge with room for the ring), the tests and the build pass. Say what was not checked.

Commit: `fix(web): a keyboard-focused inspector tab is scrolled wholly into its strip`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
