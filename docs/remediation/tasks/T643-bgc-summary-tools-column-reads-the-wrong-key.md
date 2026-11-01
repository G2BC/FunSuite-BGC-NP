# T643 · `bgc_summary.tsv`: the `tools` column is always empty (it reads `tool`, the record says `tool_name`)

**Status:** done (t636-final-output-every-gene, see the commit of T643; unit tests, ruff and a live `funsuite export` on a copy of SSB000756.1; nothing left unverified except the 2026-11-01 SSB000352.1 tree, which no longer exists, covered by a synthetic unit test)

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

## Decided

- `evidence_tools` is added (the card left it to the PR): a second column beside `tools`, the annotators that gave the BGC evidence and never detected it (CoreFinder, BiG-SCAPE, the MIBiG search). It is cheap, it keeps the whole-sequence CoreFinder answer visible in the summary without calling it a detection, and T644's detected-only columns can sit next to it.

## Outcome

- `final_output.bgc_summary_rows` builds `tools` from `detector_tool_names` of the predictions' `tool_name` (the function that writes `metadata.tools` and `tool_count`, so the cell and the metadata cannot differ) and `evidence_tools` from `annotator_tool_names`, adding CoreFinder when the BGC carries `metadata.corefinder_evidence` (T611: evidence only, no prediction entry). `BGC_SUMMARY_COLUMNS` has `evidence_tools` right after `tools`. `README.txt` and `docs/data_dictionary.md` §16 say what each lists.
- Tests (`tests/test_final_output.py`): the fixture's prediction key is fixed to `tool_name`; `test_tools_are_the_detectors_and_evidence_tools_the_annotators` covers f-BGM + antiSMASH + a whole-sequence CoreFinder prediction (+ BiG-SCAPE) -> `tools` `antiSMASH;f-BGM` equal to `metadata.tools`, `evidence_tools` `BiG-SCAPE;CoreFinder`; a BGC with CoreFinder as evidence only; a BGC with no predictions.
- Live check (no tool re-run): a copy of `results/SSB000756.1` (reference tree), `funsuite merge-reports` then `funsuite export` with this branch's code: `BGC_001_SSB000756.1` `tools` = `f-BGM`, `evidence_tools` = `CoreFinder`.
- Not done: T644 (detected-only summary columns) is a separate decision card.
