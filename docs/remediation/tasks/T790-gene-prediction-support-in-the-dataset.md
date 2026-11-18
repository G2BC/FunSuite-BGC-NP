# T790 · Gene Prediction in the dataset: per-gene support, the evidence tools' model counts, and the weak flag of a report written before it

**Status:** todo

**Feature:** Gene Prediction · back-end for the Starship dashboard

Python and the data contract · effort S to M · depends on: nothing · spec: `docs/redesign/proposal.md` §6.15 (the support figure, "Where each change reads its data") and decision 13 of §10; `docs/gene_prediction.md` §4.11 and §7

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

The Starship dashboard draws two things the dataset does not hold today:

- **Models proposed and genes kept** shows, beside each predictor, the evidence models of MetaEuk and miniprot. Their counts are in the
  run records of the Gene Prediction report (`predictors[].parameters`: `predictions` for MetaEuk, `candidates` for miniprot), not in the
  summary the dataset carries (`metadata.gene_prediction`, `GenePredictionSummary`).
- **How the kept gene models are supported** needs, for every kept gene: the tools that proposed its model, the two support counts,
  the curation, whether a host-genome model backs it, its flags. These are per-gene records of the report only.

A report written before the flag `weak_gene_model` existed (policy 1.20.0 and older: all 368 Starships of the kept batch) records the
counts and not the flag, and the web derives nothing. The package already derives the flag from the same counts with one function
(`weak_gene_model.flags_of_gene`).

The server merges the dataset in memory every time it serves it (`load_merged_dataset` -> `merge_step_reports` ->
`gene_prediction_summary`, which writes nothing). So what this card adds to the summary reaches every kept results tree at once, with
no step run again. This settles decision 13 of the proposal on the server side, as the user allowed on 2026-11-18.

## What to do

1. `GenePredictorSummary` gains `evidence_models` (`int | None`): for a tool of role `protein_evidence`, the number of models its run
   record holds (`parameters["predictions"]` for MetaEuk, `parameters["candidates"]` for miniprot); `None` for every other tool and where the
   run record holds none. Name the two keys in one table beside the counts of `gene_prediction/genes_per_tool.py`; do not read them in two
   places.
2. `GenePredictionSummary` gains `gene_support` (a list, `None` in a summary built from a report with no gene records) with one entry for
   each kept gene, in the report's order: `locus_tag`, `sources` (the tool ids of the models that became the gene), `predictors_agreeing`,
   `protein_alignments_intact`, `curation`, `host_supported` (the reading of `weak_gene_model.py`, called, never copied), `projected`,
   `flags` (the result of `flags_of_gene`, so a report written before the flag gets it derived) and `weak` (`True`, `False`, or `None` for a
   gene the rule cannot assess). A `null` count stays `null`: not assessed is not zero.
3. `GenePredictionSummary` gains `weak_flag_source`: `recorded` when the report's metadata carries the flag's key, `derived` otherwise.
4. The contract in its three places: `consolidation/models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` §14, with the field
   comparison of `web/src/tests/dataIngestion.test.mjs` extended.
5. One reader in the web, `utils/genePrediction.ts` (`geneSupportView(summary)`): the view the dashboard will draw (the three figures weak,
   not weak, not assessed; the genes ordered weakest first; the grid of predictors agreeing against intact alignments). No page changes in
   this card; T801 draws it.
6. Docs: `docs/gene_prediction.md` §7, `docs/data_dictionary.md` §14, rule GP-18 of `docs/features_and_rules.md` (one sentence: the dataset
   carries the per-gene support and the flag, derived for an older report), `CLAUDE.md`.

## Files

`src/funsuite_bgc_np/gene_prediction/report.py`, `gene_prediction/genes_per_tool.py`, `weak_gene_model.py` (read, not changed),
`consolidation/models.py`, `web/src/types/bgc.ts`, `web/src/utils/genePrediction.ts`, `docs/data_dictionary.md`, `docs/gene_prediction.md`,
`docs/features_and_rules.md`, `tests/test_gene_prediction_report.py`, `web/src/tests/dataIngestion.test.mjs`, `web/src/tests/genePrediction.test.mjs`
and the summary fixtures it keeps equal to the code.

## Tests

Unit tests on a synthetic report of a few genes: a gene of each verdict (weak; not weak by a second predictor, by an intact alignment,
by a host model; not assessed), a report with the flag recorded and one without, a tool with and without an evidence count. A test that the
`flags` of the summary equal `flags_of_gene` for every gene. The web reader over the cut-down real records of two Starships.

## Done when

`GET /api/results?sample=<folder id>/SSB002279.1` returns `metadata.gene_prediction.gene_support` with 46 genes: 8 weak, 36 not weak, 2 not
assessed, and `evidence_models` 68 for MetaEuk and 79 for miniprot; `SSB000683.1` gives 58 genes: 12, 42 and 4. These are the numbers of the
approved mock-ups (`docs/redesign/mockups/data/support_starship_example.json`, `support_starship_typical.json`). A dataset with no Gene
Prediction report is unchanged, byte for byte.

## Verify

```bash
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test
npm --prefix web run build
python scripts/local_ci.py --ref <branch>
```
