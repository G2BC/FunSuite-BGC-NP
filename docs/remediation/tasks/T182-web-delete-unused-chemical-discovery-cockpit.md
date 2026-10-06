# T182 · Web: delete the unused `ChemicalDiscoveryCockpit` and drop the five scans that still read it (found in T175)

Phase 4 · effort S · depends on: T175 (it wires the selection in `VisualizerPage`, the Cockpit's last reason to exist) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-02, after T175)

`web/src/components/inspector/ChemicalDiscoveryCockpit.tsx` (137 lines: the Step 2 structure viewer, ribbon and domain table, the Step 3 tree and the Step 4 cards in one column) is imported by no page and no component (`grep -rn ChemicalDiscoveryCockpit web/src` finds only itself and `web/src/tests/frontendGuidelines.test.mjs`). `pages/VisualizerPage.tsx` renders the same cards tab by tab. It costs a second copy to keep in step, and the tests keep it alive: the T68 scan (`assert.doesNotMatch(read('components/inspector/ChemicalDiscoveryCockpit.tsx'), /MASPR & Harvester/)`), the T95 Deep-PK, T101 CHAMOIS and T113 BGC-MAP scans (each loops over `['pages/VisualizerPage.tsx', 'components/inspector/ChemicalDiscoveryCockpit.tsx']`) and, since T175, the wiring scan (`wiringFindings(cockpit, 'ChemicalDiscoveryCockpit', ...)`). T175 kept the file for that reason (the card said to delete it only when nothing tests it) and made its selection wiring match the page's, so it does not drift in the meantime.

## Task card

**T182 · Delete the unused Cockpit and the scan entries that name it** — S · spec —

Files: `web/src/components/inspector/ChemicalDiscoveryCockpit.tsx` (delete), `web/src/tests/frontendGuidelines.test.mjs`, `docs/remediation/README.md`, `CLAUDE.md`, `README.md` (the T175 notes that say the Cockpit is kept).

Do:
1. Confirm nothing imports it (`grep -rn ChemicalDiscoveryCockpit web/src` outside the file and the test) and that no route or lazy import names it by string.
2. `git rm` the file. In `frontendGuidelines.test.mjs` remove it from the three loops (T95, T101, T113: keep the `pages/VisualizerPage.tsx` entry, which is the live view), delete the T68 `doesNotMatch(read(...Cockpit...))` line (the page's own text is covered by the other T68 assertions in that `it`), and drop the `cockpit` constant and its `wiringFindings(cockpit, ...)` assertion from the T175 test.
3. Update the sentences that say the Cockpit is kept (`CLAUDE.md`, `.claude/rules/frontend.md` T175 notes) and the T175 board row's note.

Verify:

```bash
grep -rn ChemicalDiscoveryCockpit web/src            # no match
npm --prefix web test && npm --prefix web run build   # the same counts minus the removed assertions; the build type-checks
```

Done when: the file is gone, no test or doc names it as a live view, and the tests and build pass.

Commit: `refactor(web): delete the unused ChemicalDiscoveryCockpit and the scan entries that read it`
