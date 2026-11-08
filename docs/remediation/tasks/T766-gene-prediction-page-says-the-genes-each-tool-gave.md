# T766 · The Gene Prediction page says how many genes each tool gave

**Status:** done (t766-gene-prediction-genes-per-tool, this commit; unit tier 13,506 passed and 3 failed (two Ctrl-C tests of `test_starbase_batch.py`, which pass alone, and `test_step_words`, fixed and passing), ruff 0, `npm test` 3,334 passed and 0 failed, `npm run build` ok; the page rendered for SSB000429.1 in headless Chrome at 1280 and 390 px, light and dark; the two Snakemake dry runs not run: no workflow file or config key changed)

**Feature:** Gene Prediction (Step 0)

Gene Prediction · effort S · depends on: T553 (the page and its summary), T559 (the combination), T565 (host curation), T566 (projection) · the user, 2026-11-08, on the page's table of the strategy's tools

## Decided (the user, 2026-11-08)

"Why MetaEuk, miniprot and TSEBRA have 'not applicable' for the column 'Consensus'? I think it should show how many genes resulted from each tool." (Input record SSB000429.1. The column is "Models proposed"; "Consensus" is TSEBRA's role in the column beside it.)

And: "show how many are supported by miniprot" (an intact miniprot alignment has the gene's exact CDS structure), and "same for Host-genome models (NCBI)": how many kept genes came from a host model and how many a lifted host model supports.

## The problem

`web/src/utils/genePrediction.ts` `predictorRows` showed `genes_called` only for the role `predictor` and wrote "not applicable" for every other role, although the run records hold more. On SSB000429.1 TSEBRA's run has `genes_called` 58 and the projection's 16; of the 80 kept genes the `sources` name geneML 34, Helixer 37, Vipsania 25, Tiberius 23, ANNEVO 23 and the projection 16; 55 have an intact miniprot alignment; `curation` records how a gene was kept (none on 39, `supported_rescue` 17, `homology_projected` 16, `single_source` 7, `family_domain_choice` 1). No tool's run record held how many KEPT genes resulted from it, and the summary the web reads may not carry the genes.

## What changed

- One rule per role, written once in `gene_prediction/genes_per_tool.py` (`funsuite-heuristic:genes-per-tool`, rule version 1) and counted by the producer: `GenePredictorRun` and `GenePredictorSummary` gain `genes_kept` and `genes_supported` (`None` = not recorded, or nothing to count; never `0` for either).
- `step.finish_step` stamps the run records and `metadata.genes_per_tool`; the summary of a report written before T766 derives the counts from the report's kept genes by the same function.
- The Gene Prediction page's table has the columns "Models proposed" (every role that records `genes_called`: TSEBRA's selected models, the projection's, the host-model run's lifted models) and "Genes kept" ("N supported" for miniprot, "N from the host, M supported" for the host-genome models), and says in two or three words why a tool has none.
- Docs: `docs/gene_prediction.md`, `docs/data_dictionary.md` §14, `docs/features_and_rules.md` (GP-17), `CLAUDE.md`, `CHANGELOG.md` (`docs/web_app.md` does not describe the table).

## Outcome

**The table before and after, on the real report of SSB000429.1** (80 kept genes; the page served from a copy of the EBC tree, the older report, so the summary derived the counts):

| Tool | Models proposed before | Models proposed now | Genes kept now |
| --- | --- | --- | --- |
| geneML / Tiberius / Vipsania / Helixer / ANNEVO | 42 / 38 / 43 / 62 / 39 | the same | 34 / 23 / 25 / 37 / 23 |
| MetaEuk | not applicable | evidence only | evidence for miniprot |
| miniprot | not applicable | evidence only | 55 supported |
| TSEBRA | not applicable | 58 | 39 |
| Related-species projection | not applicable | 16 | 16 |
| Host-genome models (NCBI) | not applicable | no output (the run failed) | host run failed |
| starfish, Pfam scan | not applicable | evidence only | family-locus evidence |

Of the 80 kept genes 39 are the consensus's, 17 `supported_rescue`, 7 `single_source`, 16 projected and 1 `family_domain_choice`: the five ways partition the 80, while the predictors' counts overlap (a model proposed by several predictors counts for each).

**Decisions made inside the card** (said in `docs/gene_prediction.md` §7 and `docs/features_and_rules.md` GP-17):

- The consensus's count is the kept genes whose `curation` is none, `host_confirmed` or `host_model_conflict`: those are the models TSEBRA selected that nothing replaced. The two host kinds leave the selected prediction in place (`curation.py`), the rescue's, a host model's, a projection's and a family-domain choice's genes are not the consensus's.
- starfish and the Pfam scan have no count: a gene's model always comes from a predictor, a host model or a projection, and the family-domain choice is a FunSuite rule over both tools' domain evidence (its genes are `curation` `family_domain_choice`, counted in the page's curation list). The page says "family-locus evidence".
- A gene a family-domain choice put in place records no alignment count (`_family_extra`), so miniprot's "supported" is a lower bound by those genes (1 on SSB000429.1, the starfish YR gene `g00010`). Not changed here; follow-up if wanted.
- The summary of a report written before the rule derives the counts from the report's kept genes by the same function, so an existing `gene_prediction.json` shows them with no new run; the run record on disk keeps `null`.
- The Gene Prediction page lists no gene (the summary carries none), so there is no per-gene count to add there.

Tests: `tests/test_gene_prediction_genes_per_tool.py` (rule per role, a gene with several sources, an older report, the real fixture `tests/fixtures/gene_prediction/real/ssb000429_1_tool_genes.json`, `finish_step`, 16 mutants), `web/src/tests/genePrediction.test.mjs` (the view, 15 new mutants), `genePredictionPage.test.mjs` (a render of the real SSB000429.1 summary), `frontendGuidelines.test.mjs`.
