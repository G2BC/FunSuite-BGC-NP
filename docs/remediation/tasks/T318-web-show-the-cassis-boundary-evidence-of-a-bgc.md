# T318 · Web: show a BGC's CASSIS boundary evidence (antiSMASH's own CASSIS and cassis.pl)

**Status:** todo (decided 2026-10-21, decision 42: show the CASSIS boundary evidence; where and how are still proposed by step 1)

**Feature:** Step 1: one run per tool (follow-up of T259)

Web (BGC page) · effort M · depends on: T259 (and T260 for the policy it writes) · spec: decision 35 (`docs/remediation/README.md`), `docs/data_dictionary.md` §2.A (written by T259), `docs/bgc_mining.md` §2.1 "Reading antiSMASH 8 output"

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the decision and sections named above and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 42)

- The sheet's answer A, "Show them" (not "Not now"). The sheet asked the user to say where and how in its note, and the note
  was left empty, so choices 1 to 3 of this card are not decided: the Task card applies as written, step 1 included (propose the
  display with screenshots and stop for the user's answer), then steps 2 and 3.
- Choice 3 says not to suggest that one prediction is right "unless T260 recorded such a policy": card T369 (C231, decision 42)
  records one, the consolidation keeps the prediction with the most genes. A display drafted after T369 says which prediction
  the consolidation kept, in the record's words.

## Why this card exists (found while running T259, 2026-10-20, base `t258-…` 3d31f7a)

T259 reads every CASSIS prediction of a BGC's borders into `ConsolidatedBGC.cassis_boundary_evidence` (`CassisBoundaryEvidence`, typed in `web/src/types/bgc.ts`): antiSMASH's own CASSIS (`--cassis`, the default `full` profile since T258, `method: upstream:antismash-cassis@8.0.4`) and each `cassis.pl` cluster (`upstream:cassis@<commit>`). No page reads the list. The genomic track still draws its "CASSIS Co-regulated Island" from `cassis_boundaries` (`web/src/components/visualizer/GenomicTrackCanvas.tsx`), which holds only the first `cassis.pl` prediction, so with the default profile the predictions antiSMASH's CASSIS made (11 on Af293 chromosome 6, up to 3 per BGC, plus 1 from `cassis.pl` on the gliotoxin BGC) are in the dataset and invisible. Showing them needs choices T259 did not make:

1. Where: Track 3 beside the tool bars, the island box (one per prediction, or the one T260's policy prefers), the Evidence/Mobilome tab as a table, or more than one.
2. Which: every prediction, or only the ones antiSMASH kept in its region (`in_antismash_region`), with the dropped ones (`false`, e.g. the best prediction for `AFUA_6G03480` that lies inside its alternative) behind a disclosure.
3. How the two implementations are told apart in words (the `method`), never by colour alone, and how two disagreeing predictions of one anchor read (`AFUA_6G09660`: antiSMASH `AFUA_6G09560`-`AFUA_6G09710`, `cassis.pl` `AFUA_6G09630`-`AFUA_6G09785`), worded from the record (T125's rule), without suggesting one is right unless T260 recorded such a policy.

## Task card

Files: `web/src/components/visualizer/GenomicTrackCanvas.tsx` and/or a new component under `web/src/components/`, a pure helper under `web/src/utils/` (the one reader of `cassis_boundary_evidence`) with its `web/src/tests/*.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`, `docs/data_dictionary.md` (only if a field is added), `README.md` (web section).

Do:
1. Propose the display (the three choices above) with screenshots of a draft at 1280 and 390 px, light and dark, on the T259 measurement sample (`funsuite consolidate` over T258's `full` tree of `NC_007199.1`, with and without the `cassis.pl` run of `tests/fixtures/cassis`), and stop for the user's answer.
2. Build it: a pure helper reads the list (and nothing else does), the words come from the record, every AGENTS.md rule holds (dual theme, 3:1 / 4.5:1, 12.33 px floor in SVG text through the T187/T197 contract, keyboard and focus rules of the track, 390 / 320 px fit), and a report without the list (`[]`) shows what it shows today.
3. Extend `frontendGuidelines.test.mjs` and render the BGC page in headless Chrome (base against branch, the page at rest unchanged where the list is empty).

Verify:

```bash
npm --prefix web test && npm --prefix web run build
python -m pytest -m "not integration" -q
```

Done when: a BGC page shows every CASSIS prediction the report lists for the BGC, with its anchor, borders and method, as the user chose.

## Outcome

(empty until the card is run)
