# T667 · `docs/gene_prediction.md` repeats four sections, the second copies older

**Status:** todo (found in the board review of 2026-11-04, decision 77)

**Feature:** Docs (Step 0 · Gene Prediction)

Docs · effort XS · depends on: none

## Why

`docs/gene_prediction.md` (about 1,690 lines on `main` b2695045) holds "As built (T564): the host-genome models from NCBI at run time" and sections
6 (Outputs), 7 (Report, status and provenance) and 8 (Evaluation) twice: at lines 1007 / 1236 / 1310 / 1370 and again at 1391 / 1481 / 1555 / 1615.
The second copies are older: they lack T565's `host_model_defects.tsv`, `host_model_conflicts.tsv` and `curation=` in the GFF3. A reader, or an
agent that greps the guide, can take the stale copy.

## Task

Diff each pair, keep the newer text (merge any sentence only the second copy has), delete the second copies, and check that every link into the
guide still resolves (`python -m pytest tests/test_docs_layout.py -q`).

## Outcome

*Written by the session that runs this card.*
