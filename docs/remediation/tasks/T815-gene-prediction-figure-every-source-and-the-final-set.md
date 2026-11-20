# T815 · Web: the Starship dashboard's Gene Prediction figure shows every source of evidence and the final gene set

**Status:** done (t815-gene-prediction-figure-all-evidence; the Python unit suite and 4,802 web tests pass, 18 skipped as before, 0 fail, the build green; seen in the served app on copies of `SSB002279.1` and `SSB000683.1` at 1280, 390 and 320 px in both themes: no sideways page scroll, no inner scroll at 1280 px, every text 12.33 px or more)

**Feature:** Gene Prediction (GP-17) · the Starship dashboard (WB-16, WB-17)

Python + TypeScript · effort S · depends on: T766, T790, T801 · spec: `docs/gene_prediction.md` §7; rule GP-17 of `docs/features_and_rules.md`; data dictionary §14.R, §14.S

## The request

The user, 2026-11-20, after an explanation of how MetaEuk and miniprot are used as evidence: "the plot in the starship dashboard is not
complete. It should present all sources of evidences and the final consensus gene set."

## What was missing

The figure "Models proposed and genes kept" (T801) drew the five predictors, TSEBRA, the projection, the host-genome models and, behind a
rule, MetaEuk and miniprot. It did not draw starfish's family loci or the Pfam scan's domain loci (both evidence the strategy reads), the
genes the relaxed rescue and the family-domain choice put in place (13 and 2 of the 46 genes of SSB002279.1), or the final gene set.
The counts of starfish and the Pfam scan were only in the run's `note` sentence, which the web never parses, and no field said which
stage decided each kept gene.

## What changed

- **Producer** (`gene_prediction/genes_per_tool.py`, `report.py`): `GENE_STAGES`, `gene_stage` and `genes_by_stage` (the kept genes by
  the stage that decided each: consensus, host model, rescue, projection, family-domain choice; the predicates of the per-tool counts, so
  every gene is in one stage and the stages add up to the gene count) and `evidence_loci` (starfish's `starfish.loci`, the Pfam scan's
  `pfam_scan.loci`). The summary the server's merge makes carries `GenePredictionSummary.genes_by_stage` and
  `GenePredictorSummary.evidence_loci`, so every kept tree has them with no step run again.
- **Contract**: `models.py` (`GeneStage`), `web/src/types/bgc.ts`, `docs/data_dictionary.md`, a block of `dataIngestion.test.mjs`.
- **Web** (`utils/genePrediction.ts` `toolBars`, `components/dashboard/starship/ToolBars.tsx`): the figure is four parts on one scale,
  each named under its first group and set apart by a dashed rule: the predictors; the evidence (MetaEuk, miniprot, starfish, Pfam,
  hatched); the combination in the order the strategy runs it (TSEBRA, host models, rescue, projection, family-domain choice, each with the
  kept genes it decided); the final gene set, an ink bar whose title names the stages that gave genes. The panel is "Gene models,
  evidence and the final gene set" and takes the full width (it held 9 groups and holds up to 15). A summary written before this card
  draws what it records (no rescue, family-domain, starfish or Pfam bar; the consensus keeps its `genes_kept`).
- **Docs**: rule GP-17, `docs/gene_prediction.md` §7.

## Measured

Over the 368 kept Starships of the EBC batch the stages add up to the gene count and the consensus, host-model and projection stages
equal those tools' `genes_kept` in every report. SSB002279.1: 29 consensus, 13 rescue, 2 projection, 2 family-domain choice (46);
starfish 3, Pfam 31. SSB000683.1: 31, 10 host models, 12, 1, 4 (58); starfish 7, Pfam 24.

## Tests

`TestTheStagesAndTheEvidenceLoci` of `tests/test_gene_prediction_report.py`; the T815 checks and nine mutants of
`web/src/tests/genePrediction.test.mjs`; `starshipDashboard.test.mjs` and `starshipDashboardRender.test.mjs`. The fixtures got the two
fields from the producer itself: `genePrediction.support.json` by `make_gene_support_fixture.py`, `genePrediction.summary.json` by the
testkit, and the two dashboard records by `tests/fixtures/web/starship_dashboard/add_gene_prediction_fields.py`, which refuses to write
when any field the record already holds would change.

## Not done

The approved mock-ups in `docs/redesign/mockups/` still show the earlier figure; they are a record of the approval and are not redrawn.
