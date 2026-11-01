# T644 · `genome_summary.tsv` and `starship_summary.tsv` count the whole-sequence BGC as a BGC

**Status:** todo (reporting; decision D1 below; proposed by Claude Science 2026-11-01 against `main` `2bfe90fe` (2026-11-01 04:26 CET))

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

## Outcome

(Written by the implementer: what was built, the tests, the live check on a copy, what was not done.)
