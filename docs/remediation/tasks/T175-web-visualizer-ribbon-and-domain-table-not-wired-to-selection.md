# T175 · Web: the BGC page's assembly ribbon says "Click any module to inspect catalytic specificity" and its modules are `role="button"` with `tabIndex={0}`, but `VisualizerPage` passes neither `onSelectDomain` nor `selectedDomainId`, so a click or Enter does nothing and the selected-module style is unreachable (found in T162)

Phase 4 · effort S · depends on: — · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, after T162)

While rendering the selected-state cues T162 changed, the selected ribbon module could not be reached in the running app: `web/src/pages/VisualizerPage.tsx` renders `<AssemblyRibbon monomers={...} domains={...} />` and `<CatalyticDomainTable domains={...} />` with no selection props, and a click on `[role=button][aria-label^="Module 2"]` changes nothing (checked in headless Chrome on the demo `BGC_008_NC_007199.1`: no class changes, no panel). The only component that wires them is `web/src/components/inspector/ChemicalDiscoveryCockpit.tsx` (`selectedDomainId` state, `onSelectDomain` on both), which no page imports. So the ribbon's header text promises an action that does nothing, each module is a focusable button with no effect, and the module's selected style (T162 gave it the `border-cyan-700 dark:border-cyan-500` pair) and the table's selected row are dead code in the running app. T162 verified the style on a scratch build of `VisualizerPage` that passes the two props, never in the product.

## Task card

**T175 · Wire the ribbon and the domain table to one selected domain on the BGC page, or remove the false affordance** — S · spec —

Files: `web/src/pages/VisualizerPage.tsx`, `web/src/components/structure/AssemblyRibbon.tsx`, `web/src/components/structure/CatalyticDomainTable.tsx`, `web/src/components/inspector/ChemicalDiscoveryCockpit.tsx` (dead: decide whether to delete it), `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Read how `ChemicalDiscoveryCockpit` wires `selectedDomainId` / `onSelectDomain` and what the table does with them (a highlighted row). Give the same state to `VisualizerPage` (one `useState` of the domain id, reset when the BGC changes), pass it to both components, so clicking a module selects its row and the reverse.
2. A module with no domain record (`domains[idx]` undefined: the ribbon has more monomers than `a_domains`) must not be a button that does nothing: render it as a plain element, or give it no `role="button"` / `tabIndex` and say why in a comment.
3. A test asserts that `VisualizerPage` passes both props to both components (or that the hint text is gone), so the affordance cannot go dead again.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
# rendering: BGC_008_NC_007199.1 (4 modules): click module 2, the module and its table row take the selected style, light and dark, 1280 and 390 px
```

Done when: a click or Enter on a module selects it in the ribbon and the table in the running app, a module with no domain record is not a button, and the tests and build pass.

Commit: `fix(web): ribbon modules and domain table share one selected domain on the BGC page`
