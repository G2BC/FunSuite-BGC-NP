# T667 · `docs/gene_prediction.md` repeats four sections, the second copies older

**Status:** done (t495-t652-t667-small-follow-ups, this commit's branch; `tests/test_docs_layout.py` 31 passed, `tests/test_server_gene_prediction.py` and `tests/test_evidence_sets.py` (which read the guide) green)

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

The second block (old lines 1391 to 1622: *As built (T564)*, sections 6, 7 and 8) was removed whole: the diff of each pair showed it only older. Its *As built (T564)* lacked one sentence of T565 and carried the
pre-T565 numbered list of the curation rules (the current list, with the *Built* notes, is under *As built (T570)*); its section 6 lacked `host_model_conflicts.tsv`, the `curation` / `host_source` GFF3 attributes
and the `host_model_defect` records; its section 7 was identical; its section 8 said *Not built yet* for T554. Nothing in it was unique. No inbound link names an anchor of the guide (`grep -rn 'gene_prediction.md#'`
finds none), so nothing broke; the guide is 1,455 lines. A new test (`test_a_step_guide_spells_no_heading_twice`, for every step guide, with a mutant) fails on the old file (it names the four repeated headings).
