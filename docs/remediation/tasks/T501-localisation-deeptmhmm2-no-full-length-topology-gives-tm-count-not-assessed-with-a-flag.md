# T501 · A protein DeepTMHMM2 gave no full-length topology has its transmembrane count "not assessed", with a flag

**Status:** done (t501-tm-count-not-assessed-flag, this commit; unit tier 7,577 passed, ruff 0, snakefmt, web 1,872 passed / 0 failed and build, 5 + 5 + 3 mutants caught; Af293 cached-tree A/B base `12812f3c` against this branch: all 1,066 gene summaries and 78 of 80 files byte for byte (the other two: report versions and reading keys, the run record's empty `not_full_length_rest`), no protein of that tree carries the check row (its chunks predate T482: 0 of 1,065 checked, so the number of Af293 proteins with no full-length DeepTMHMM2 topology is unknown); rendered in headless Chrome on a derived dataset, light and dark, 1280 and 390 px; not verified: a real protein with no full-length topology, Phobius answering)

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

## Outcome

**What the note of T481 said, checked against the code.** True as written: `tm_topology_check` and its rows exist (vocabulary 1.9.0), `reconcile._secretion` read
them, `reconcile._tm_count` did not. Two claims needed more than the note said. (1) The "at most 200" of the proteins the record names is applied twice:
`check_deeptmhmm2_topologies` capped each chunk's list and `_assembled_topology` capped the merged one, and the assembled run keeps no predictions file
(the chunks' raw directories do), so reading "the rest from the kept predictions" meant asking the checker for every protein while the run of the scope
is assembled. (2) A protein with a partial DeepTMHMM2 prediction has segments (the pipeline keeps the segments of a membrane protein): they are evidence of
a membrane segment, never the count.

**Built.**
- *Vocabulary 1.13.0:* the flag `tm_topology_not_assessed` (`set_by` P7). The feature type was already there.
- *Policies 1.22.0 (the card wrote 1.23.0; renumbered at merge after T504's 1.21.0, T487 took none):* `tm_count_sources[DeepTMHMM2].not_assessed_feature_type: tm_topology_check` (the one place
  that says which rows make a source skip a protein; the `secretion.topology_check` entry it replaces is gone), `P7.not_assessed_flag`, the flag in `flags`,
  P7's rule text; the load checks name all three.
- *`reconcile.py`:* `_tm_source(res, runs, rows)` is the protein's own TM source (the first source whose tool run is done and that did not name the
  protein), `_tm_count` and `_secretion` use it, so `GeneAnnotation.tm_count` is the next source's (Phobius) or `null` (not assessed), the gene gets
  `tm_topology_not_assessed` with the check row (and the partial segments) as evidence, a summary note says whose count it is when Phobius answered, and P7's
  `tm_count == 0` mismatch cannot fire. **One decision of mine, beyond the card's wording:** the T485 cap (a TC family of a membrane class counts at
  most E4 and the gene is flagged `tm_unchecked` where no TM source ran) now also holds for a protein no TM source assessed, with its own reason, unless a
  segment of its partial prediction exists (a membrane segment: the family is consistent). Without it a TCDB family on a protein whose topology is unknown
  would give a transport role again, the hole T485 closed for a run with no TM source; `reconcile_p7_require_tm_source` false switches it off with the rest.
  The classical-secretion class still counts a helix of the partial prediction after the signal peptide as a reason against.
- *`interproscan_ingest._assembled_topology` / `interproscan.check_deeptmhmm2_topologies(listed=None)`:* the run of the scope records every failing protein:
  `not_full_length` (the first 200, with genes) and `not_full_length_rest` (the others: `md5`, `length`, `problem`); a record made before has no rest and the
  note says that at most 200 are named. `localization.topology_failures` reads both; `topology_notes` is reworded (no more "tm_count still counts it as none").
- *`p450` candidate table:* `tm_helices` says `not assessed (no full-length DeepTMHMM2 topology)` for such a protein, never `0`.
- *Contract:* `models.py` (`AnnotationFlagName`, `tm_count`'s comment), `bgc.ts`, `annotationRecord.ts` (`tmCount`: `value` | `not_run` | `not_assessed`, the flag's
  reason after "Not assessed:"; the gene table captions the flagged gene, the drawer words the count), the data dictionary (§1 record, §8), `dataIngestion.test.mjs`.
  A report written before loads unchanged.
- *Docs:* `docs/bgc_annotate.md` §4.1, §4.5, §6.2 P7, §12, §14, §23 item 17; `docs/data_dictionary.md`; `CLAUDE.md`.

**Verified.** The Python tests (new: `TestTransmembraneCountNotAssessed` with 5 source mutants, three secretion cases, the 207-protein record, the end-to-end
localization-to-reconciliation case, the p450 table, `check_deeptmhmm2_topologies(listed=...)`), the web tests (new: the oracle on `tmCount`, 5 mutants of
`annotationRecord.ts`, 3 component mutants, a render of the drawer and the table), ruff, the build. *Af293 A/B* (`$SCRATCH/T501`): the cached chunks of
`interproscan_ingest` were run before T482, so the run's record says `not_recorded` (0 of 1,065 proteins checked): **the number of Af293 proteins DeepTMHMM2 gave
no full-length topology is not known from this tree** (a re-run of InterProScan would tell; none was made), no row is made, and base and branch agree on every gene
summary, every evidence table, every derived table and every export (78 of 80 files byte for byte; the two others are the report and the run's record, which
differ in versions, four reading keys and the empty `not_full_length_rest`). *Rendered* in headless Chrome (light and dark, 1280 and 390 px, no console error, no
sideways scroll) on a DERIVED dataset: the real tree with one gene's `tm_count` set to `null` and its flag added, because no real Af293 gene has one.

**Not verified.** A real protein that DeepTMHMM2 gave no full-length topology (none is known on Af293); Phobius answering (Phobius is not installed here).

