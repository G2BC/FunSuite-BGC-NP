# T205 · Web: the BGC page of a RiPP cluster is 15 to 21 px wider than a 320 px screen (found in T188)

Phase 4 · effort S · depends on: — · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-07, while T188 was verified)

`CLAUDE.md` says every page fits 390 and 320 px with no sideways page scroll (T124). On the BGC page of a Tier A RiPP cluster (the demo `NC_007199.1`, `#/bgcs/BGC_002_NC_007199.1`, Step 2 tab) it does not: at 320 px `documentElement.scrollWidth` is 335 against a `clientWidth` of 320 (mobile emulation) and 314 (desktop emulation, classic scrollbar), the same on the T187 build (the base of T188) and on T188's. The one element that sticks out is the header chip of `components/structure/RippPrecursorViewer.tsx` (line 54): the `<span class="text-xs text-slate-600 dark:text-slate-400 font-mono">Cleavage hypothesis: not determined</span>`, 246 to 335 px, in a flex header that does not wrap. At 1280 px the same header is also cramped (screenshot of the demo page): the title wraps to two lines, the "Family not determined" pill to two, and the monospace "Cleavage hypothesis: not determined" text to three, all squeezed into one row.

390 px fits. The other eight BGC pages of the demo (the Step 2 tab, no RiPP viewer) fit at 320 (measured when T188 was verified: see the T188 row).

## Task card

**T205 · Let the RiPP viewer's header wrap, and fit a 320 px screen** — S · spec —

Files: `web/src/components/structure/RippPrecursorViewer.tsx`, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Reproduce on the base: `#/bgcs/BGC_002_NC_007199.1` at 320 px (CDP `Emulation.setDeviceMetricsOverride`, `mobile: true` and `false`), the elements whose right edge is past `clientWidth` and are not inside a scroller.
2. Let the header's row wrap (`flex-wrap`, the title block `min-w-0`, the chips `max-w-full` with `[overflow-wrap:anywhere]`; no `shrink-0` on a wrapping row, T171) and test it in `frontendGuidelines.test.mjs` with a mutant.
3. Measure after: 320, 360, 390, 768 and 1280 px, light and dark, `scrollWidth <= clientWidth`; nothing else on the page moves at 1280 px (bounding-rect A/B against the base).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8200 --no-browser   # RESULTS = a copy of the demo results; open #/bgcs/BGC_002_NC_007199.1
```

Done when: the RiPP cluster's page has no sideways page scroll at 320 px, the header reads in order at 1280 px, the frontend tests and build pass, and the render check was done.

Commit: `fix(web): the RiPP precursor viewer's header wraps, so the BGC page of a RiPP cluster fits 320 px`
