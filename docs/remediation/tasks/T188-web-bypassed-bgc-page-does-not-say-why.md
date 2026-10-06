# T188 · Web: the BGC page's Step 2 tab says a cluster was "bypassed" but not why; the explanation lived only in the deleted Cockpit (found in T182)

Phase 4 · effort S · depends on: T182 (it deleted the file the sentence was in) · spec: `docs/step_02_structure_prediction.md` §2.1 and §2.2

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-03, after T182)

Step 2 tags a BGC whose class has no collinear assembly line (the table of `docs/step_02_structure_prediction.md` §2.2 lists `Terpene`, `Indole`, `HR-PKS`, `NR-PKS` and `Saccharide`; the demo report also has a BGC of class `Other`) as `tractability_tier: "Bypassed"` with `status: "Bypassed - Non-tractable assembly line"` (`step2_structure_predictor.STATUS_BYPASSED`) and `metadata.reason: "Class does not follow collinear assembly-line logic"` (`TractabilityGate` route in `step2_structure_predictor.py`). On the BGC page (`pages/VisualizerPage.tsx`, Step 2 tab) such a BGC shows `ChemicalStructureViewer`'s amber status badge with that status and, in the viewer, "No chemical scaffold was generated for this bypassed cluster." It never says why. In the demo report (`NC_007199.1`: 9 BGCs) three are Bypassed (two Terpene, one Other), so the case is common.

The deleted `components/inspector/ChemicalDiscoveryCockpit.tsx` (T182; no page ever rendered it) held the one sentence that did say why, a callout above its first row, shown when `sp?.tractability_tier === 'Bypassed'`:

> **Tractability Gate: Bypassed Non-Collinear Pathway.** This BGC belongs to the `{consensus_class}` class. Unlike modular bacterial NRPS/PKS assembly lines, fungal iterative synthases (such as HR-PKS, NR-PKS, and terpene cyclases) repeatedly reuse their catalytic pockets, preventing deterministic collinear structure prediction from sequence domain order alone.

(`amber-50/50` / `amber-950/20` fill, `amber-200` / `amber-800/80` border, `text-amber-800 dark:text-amber-200` text, an `AlertTriangle` icon; the last version of the file is in git history, `git log --diff-filter=D --name-only -- web/src/components/inspector/ChemicalDiscoveryCockpit.tsx` names the commit that removed it.) The sentence was never visible in the product, so this is a gap in the page, not a regression.

## Task card

**T188 · Say why a Bypassed BGC has no predicted structure on the BGC page's Step 2 tab** — S · spec `docs/step_02_structure_prediction.md` —

Files: `web/src/pages/VisualizerPage.tsx` (or `web/src/components/structure/ChemicalStructureViewer.tsx`, whichever already owns the bypassed branch: one place, not both), `web/src/tests/frontendGuidelines.test.mjs`, `docs/step_02_structure_prediction.md` (only if its wording is the source), `README.md` if the user-facing text changes.

Do:
1. Word the note from §2.1 of the Step 2 document (which classes are bypassed and why) and from the `metadata.reason` Step 2 recorded, not from the deleted sentence: the Cockpit's claim about "fungal iterative synthases ... reuse their catalytic pockets" covers HR-PKS and NR-PKS only, while §2.1 gives terpenes, indoles and alkaloids their own reason (cyclases, prenyltransferases and decorating enzymes acting on central precursors) and says nothing about `Other`. Do not state a reason the pipeline did not record: for a class whose reason the document does not give, say only what `metadata.reason` says (check that `TierAStructurePrediction` in `web/src/types/bgc.ts` and `consolidation/models.py` carry `metadata`, and that an older report without it still renders).
2. Render it only while `tractability_tier === 'Bypassed'`, as a `role="note"` with a dual-theme palette (`text-amber-800 dark:text-amber-200` on `bg-amber-50 dark:bg-amber-950/30` and a border that holds 3:1 in both themes: compute the pairs with the repo's contrast table, `frontendGuidelines.test.mjs` T142 scan will fail a pair under 4.5:1), text no smaller than `text-xs` (13.33 px), the icon `aria-hidden`.
3. Extend `frontendGuidelines.test.mjs`: the note exists in the page, is conditional on the Bypassed tier, and is a `role="note"`.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
# rendered: serve a scratch copy of the demo report and open a Bypassed BGC (a Terpene one) and a Tier A one on the Step 2 tab,
# light and dark, at 1280 and 390 px (no sideways page scroll): the note shows on the first and not on the second
```

Done when: a Bypassed BGC's Step 2 tab says why there is no structure, a Tier A BGC's does not, and the tests and build pass.

Commit: `feat(web): the BGC page says why a bypassed cluster has no predicted structure`
