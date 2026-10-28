# T501 · A protein DeepTMHMM2 gave no full-length topology has its transmembrane count "not assessed", with a flag

**Status:** todo

**Note from T481 (2026-10-29):** T481 built the feature type `tm_topology_check` and the `localization` rows of task 1 and task 2 (vocabulary 1.9.0:
`funsuite:DEEPTMHMM2_NO_FULL_LENGTH_TOPOLOGY`, E5, `funsuite-heuristic:deeptmhmm2-full-length-check`, one row for each protein the run record's
`results.deeptmhmm2.not_full_length` names, at most 200, in the protein's digest), because its classical-secretion class needed the fact per
protein; `reconcile._secretion` already reads those rows (a protein with one is `topology_not_assessed`, never "no helix after the signal
peptide"). What is left here: the flag `tm_topology_not_assessed` (vocabulary 1.10.0, not 1.9.0), `reconcile._tm_count` skipping DeepTMHMM2 for
those proteins and P7 not firing on them, reading the proteins beyond the first 200 from the kept predictions, the contract
(`models.py`, `bgc.ts`, `annotationRecord.ts`, the dictionary, the two web tests) and the stop-gap wording of `localization.topology_notes`.

**Feature:** BGC Annotate · `localization` (T275) and reconciliation (T279) · split off from T482 (annotation pack 2026-10-28, lane Localisation)

Python + web contract · effort M · depends on: T482 · spec `docs/bgc_annotate.md` §4.1, §4.5, §6.2 P7, §12.9, §14.9

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and
`web/src/tests/dataIngestion.test.mjs` together; a card lists about ten files, and if the work grows beyond that, split it; set this
file's `**Status:**` line.

## Why this card exists

T482 (comparison row C21) made the InterProScan run keep DeepTMHMM2's own `predictions.json` and check, protein by protein, that each
has a full-length topology (`results.deeptmhmm2` of the run's record, `interproscan.check_deeptmhmm2_topologies`; the scope's verdict is
`interproscan_ingest._assembled_topology`, summarised and warned by `localization`). The card's third task also asked that such a
protein get `tm_count = None` ("not assessed") **with a flag**. That half is not in T482 because it cannot be written inside its files:

- `tm_count` is reconciliation's count of the gene's `tm_topology` rows of the first TM source whose *tool run* is done
  (`reconcile._tm_count`, `annotation_policies.yaml` `tm_count_sources`); DeepTMHMM2 gives a protein it calls no membrane protein no row
  at all, and an annotator's tool run is per annotator, not per protein, so a protein DeepTMHMM2 never predicted reads as 0 and P7 (a TCDB
  family on a protein with no transmembrane segment) treats it as a non-membrane protein.
- A per-protein fact reaches reconciliation only as an evidence row. The feature type of such a row does not exist, and the one that
  exists for the same annotator (`tm_topology`) is `ml_prediction` by the vocabulary, which a FunSuite check is not.
- A flag exists only in `annotation_vocab.yaml` (`flags`, each `set_by` a policy) and in the models, `web/src/types/bgc.ts` and
  `annotationRecord.ts`, which mirror it.

## Task

1. **Vocabulary 1.9.0** (`annotation_vocab.yaml`): the feature type `tm_topology_check` (scope gene; emitter `localization`, evidence class
   `rule_based_inference`; one row per protein of the scope that has no full-length DeepTMHMM2 topology; `feature_id`
   `funsuite:DEEPTMHMM2_NO_FULL_LENGTH_TOPOLOGY`, level hint E5, `method` `funsuite-heuristic:deeptmhmm2-full-length-check`, the problem
   in the qualifiers) and the flag `tm_topology_not_assessed` (`set_by: P7`). Raise `version`. A bump re-reads, never re-searches,
   `interproscan_ingest`, `eggnog_mapper`, `dbcan` and `kofamscan` (their reading keys hold the vocabulary version, T333, T399, T478), but check
   it on a cached tree.
2. **`localization`**: write that row for every protein the scope's `results.deeptmhmm2.not_full_length` names (it lists at most 200; read
   the proteins from the kept `deeptmhmm2_predictions.json` of each chunk instead, through the same checker, when more fail). The row is a
   function of the run, so it belongs to the protein's digest (`run_rows_digest`) like the other run-derived rows (T345).
3. **Reconciliation** (`reconcile._tm_count`, P7 text in the policies and the spec): a protein with such a row skips the DeepTMHMM2 source
   (the next source, Phobius, when its tool run is done), so `tm_count` is `None` when no other source answers, the gene gets the flag with
   the row as evidence, and the P7 mismatch (`tm_count == 0`) cannot fire for it. Bump the policies' version.
4. **Contract**: `models.py`, `web/src/types/bgc.ts`, `web/src/utils/annotationRecord.ts` (the flag's words and `set_by`),
   `docs/data_dictionary.md` §8, `web/src/tests/dataIngestion.test.mjs` and `annotationRecord.test.mjs`; a report written before loads unchanged.
5. **Remove the stop-gap**: `localization.topology_notes` says "reconciliation still counts them as none (card T501)"; reword it, keep the note.

## Files

`src/funsuite_bgc_np/annotation_vocab.yaml` · `src/funsuite_bgc_np/bgc_annotate/localization.py` · `src/funsuite_bgc_np/bgc_annotate/reconcile.py` ·
`src/funsuite_bgc_np/resources/annotation_policies.yaml` · `src/funsuite_bgc_np/consolidation/models.py` · `web/src/types/bgc.ts` ·
`web/src/utils/annotationRecord.ts` · `web/src/tests/dataIngestion.test.mjs` · `web/src/tests/annotationRecord.test.mjs` ·
`tests/test_annotation_localization.py` · `tests/test_annotation_reconcile.py` · `docs/bgc_annotate.md` §4.1, §4.5, §6.2 P7, §14 · `docs/data_dictionary.md` §8

## Verify

```bash
python -m pytest tests/test_annotation_localization.py tests/test_annotation_reconcile.py tests/test_annotation_contract.py -q -m "not integration"
npm --prefix web test
```

## Acceptance

- A protein DeepTMHMM2 gave no full-length topology has `tm_count` `null` and the flag `tm_topology_not_assessed` in the annotated report, and
  no P7 conflict; a protein it did predict is unchanged. On Af293's cached tree (no failing protein) every table is byte-identical to the base's.
- A report written before the card loads unchanged.

Commit: `fix(bgc-annotate): a protein with no full-length DeepTMHMM2 topology has tm_count not assessed, with a flag (T501)`
