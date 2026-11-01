# T644 · `genome_summary.tsv` and `starship_summary.tsv` count the whole-sequence BGC as a BGC

**Status:** done (t636-final-output-every-gene, see the commit of T644; unit tests, ruff and a live merge-reports + export on a copy of SSB000756.1; the whole-sequence case is covered by a synthetic test: no real whole-sequence tree exists on this machine any more)

**Feature:** Final output (`final_output.py` `genome_row` lines 316-332; the starship summary writer)

The whole-sequence BGC (T589) is by design "no detection": no tool prediction, class `Other`, tier `Low`, `whole_sequence` true. Yet `genome_row` counts it in `bgcs` (`len(data["bgcs"])`), `tier_low`, `classes` and `genes_in_bgcs`, and `starship_summary.tsv` counts it in `bgc_count` and `bgc_classes`. Only `bgc_summary.tsv` (column `whole_sequence`) and the web (`utils/wholeSequence.ts`) tell it apart. Any summary across Starships built from these files counts every Starship without a detection as one `Other` BGC.

## Evidence

- SSB000034.1 (53,120 bp): `genome_summary.tsv` has `bgcs = 1`, `tier_low = 1`, `classes = Other=1`, `genes_in_bgcs = 30`, while `bgc_summary.tsv` has `whole_sequence = true`, `tools` empty and `core_status = empty`.

## Decision

**D1 · How the summaries say it.**

- **A (recommended):** keep the existing columns with their present meaning, documented as including the whole-sequence BGC, and add `bgcs_detected` (BGCs with at least one detector), `whole_sequence_bgc` (`yes`/`no`), `classes_detected` and `genes_in_detected_bgcs`. Older consumers keep working, and new ones read the detected counts.
- **B:** change `bgcs`, `tier_*`, `classes` and `genes_in_bgcs` to detected BGCs only, and add `whole_sequence_bgc`. This is cleaner, but silently changes the meaning of existing columns.

## Task (after the decision)

1. Implement D1 in `genome_row` and the starship summary writer, plus `README.txt` and `docs/data_dictionary.md`.
2. Tests (unit tier): a whole-sequence-BGC report gives `bgcs_detected = 0` and `whole_sequence_bgc = yes`; a report with one detector BGC gives `bgcs_detected = 1` and `whole_sequence_bgc = no`.

## Files

`src/funsuite_bgc_np/final_output.py`, `tests/test_final_output*.py`, `docs/data_dictionary.md`.

## Acceptance

`funsuite export` on copies gives: SSB000034.1 `bgcs_detected = 0`, `whole_sequence_bgc = yes`; SSB000756.1 `bgcs_detected = 1` before T641, and 0 with the whole-sequence BGC after T641.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Decided

- D1 = **A (new columns)**, the user's decision of 2026-11-01 (via the orchestrator): `bgcs`, `tier_*`, `classes`, `genes_in_bgcs` (genome summary) and `bgc_count`, `bgc_classes` (starship summary) keep their meaning and are documented as including the whole-sequence BGC; `bgcs_detected`, `whole_sequence_bgc`, `classes_detected` and `genes_in_detected_bgcs` are added.
- The user's words, 2026-11-01: "What I need is a flag that no BGC was found in this starship sequence". Added `no_bgc_detected` (`yes` / `no`), FIRST among the new columns of BOTH summaries, and `no_bgc_detected` (boolean) in `final_report` of `<sample>.json`. It is `yes` exactly when `bgcs_detected` is 0 (no BGC with at least one BGC Mining detector: the whole-sequence BGC and evidence-only predictions, CoreFinder at sequence or window scope, do not count), and for a Step 0 input it agrees with the consolidation's recorded `metadata.whole_starship_bgc.applied` (a unit test checks both on a synthetic whole-sequence report and on a detected one).

## Outcome

- `src/funsuite_bgc_np/final_detection.py` (new): `is_detected`, `no_bgc_detected`, `detection_cells`, `DETECTION_COLUMNS` (`no_bgc_detected`, `bgcs_detected`, `whole_sequence_bgc`, `classes_detected`, `genes_in_detected_bgcs`), `STARSHIP_DETECTION_COLUMNS` (the same without `genes_in_detected_bgcs`: the starship summary has no gene count) and the README sentence. `final_output.export_final_output` appends them after the gene coverage columns of `genome_summary.tsv` and `starship_summary.tsv` and writes `final_report.no_bgc_detected`; the schema (`resources/schema/final_report.schema.json`) has the boolean (not required: a final JSON written before T644 is still valid); `README.txt`, `docs/data_dictionary.md` §16 and `CLAUDE.md` say what each column counts. `genome_row` and the starship summary writer in `starship.py` are untouched (the new cells are merged in `final_output`).
- Tests (`tests/test_final_output_detection.py`, tiny synthetic Step 0 tree): a whole-sequence report gives `bgcs` 1 (older meaning), `bgcs_detected` 0, `whole_sequence_bgc` yes, `no_bgc_detected` yes, `final_report.no_bgc_detected` true and agrees with `metadata.whole_starship_bgc.applied`; a BGC with f-BGM and a whole-sequence CoreFinder prediction gives `bgcs_detected` 1, `whole_sequence_bgc` no, `no_bgc_detected` no, `classes_detected` `Terpene=1`, `genes_in_detected_bgcs` 1 and agrees with `applied` false; a BGC whose only predictions are CoreFinder and BiG-SCAPE is not detected; a genome with no BGC is `yes`; the starship summary carries the flag first among its new columns.
- Live check (no tool re-run): a copy of `results/SSB000756.1` (built before T641), `funsuite merge-reports` then `funsuite export`: `no_bgc_detected` `no`, `bgcs_detected` 1, `whole_sequence_bgc` no, `classes_detected` `Terpene=1`, `genes_in_detected_bgcs` 1 in both summaries, `final_report.no_bgc_detected` false, `metadata.whole_starship_bgc.applied` false. **That is expected: the reference tree has f-BGM's one-gene call on g00090 as BGC_001; once T641 makes that call evidence, the same Starship gets the whole-sequence BGC and reads `no_bgc_detected = yes`, `bgcs_detected = 0`.** The SSB000034.1 case (`bgcs_detected` 0, `whole_sequence_bgc` yes) is the synthetic whole-sequence test: that tree no longer exists.
- Not done: T641's change itself (another agent).
- Gates: `ruff check src workflow tests` 0 findings; `python -m pytest -m "not integration" -q` on the final branch state (T643, T636, T638, T644): 10956 passed, 219 deselected, 800 subtests passed. No `web/` file and no `models.py` field changed (final-output JSON keys are documented in the schema and the data dictionary), so the web gates were not run.
