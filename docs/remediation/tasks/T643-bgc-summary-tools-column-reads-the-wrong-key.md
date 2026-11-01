# T643 · `bgc_summary.tsv`: the `tools` column is always empty (it reads `tool`, the record says `tool_name`)

**Status:** todo (bug; proposed by Claude Science 2026-11-01 against `main` `2bfe90fe` (2026-11-01 04:26 CET))

**Feature:** Final output (`final_output.py` `bgc_summary_rows`)

`bgc_summary_rows` builds `tools` from `p.get("tool")` over `bgc["tool_predictions"]` (`final_output.py:256`). The predictions are `ToolEvidence` records whose field is `tool_name`, so the cell is empty for every BGC of every sample.

## Evidence

- SSB000756.1 (run at `main` `2bfe90fe` (2026-11-01 04:26 CET)): `BGC_001_SSB000756.1` has `tool_predictions[0].tool_name` = `f-BGM` and `metadata.tools` = `['f-BGM']`; its GenBank region carries `/tools="f-BGM"`; its `bgc_summary.tsv` row has `tools` empty.

## Task

1. `tools` lists the BGC's detectors, i.e. the same set as `metadata.tools` and `metadata.tool_count`. Evidence-only predictions (CoreFinder at sequence or window scope, T611/T642) are left out, and the README says so.
2. Optionally add `evidence_tools` for the evidence-only predictions (decide in the PR; document it).
3. Test (unit tier): a BGC with f-BGM and antiSMASH predictions plus a whole-sequence CoreFinder prediction gives `tools` = `antiSMASH;f-BGM`.

## Files

`src/funsuite_bgc_np/final_output.py`, `tests/test_final_output*.py`, `docs/data_dictionary.md` (the `bgc_summary.tsv` columns).

## Acceptance

`funsuite export` on a copy of `results/SSB000756.1` writes `tools` = `f-BGM` for BGC_001 (or no row, if T641 removes the BGC first; then test on a copy of `results/SSB000352.1`).

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Outcome

(Written by the implementer: what was built, the tests, the live check on a copy, what was not done.)
