# T565 · Host-model curation: retrieve missed genes, correct predictions, record host annotation errors

**Status:** done (t565-step0-host-model-curation, one commit; 46 unit tests incl. the recorded SSB000003.1 RefSeq fixture; the real `funsuite gene-prediction --strategy combined --use-host-models --offline` on SSB000002.1, SSB000003.1 and SSB000004.1 against the same command without host models; full unit tier, ruff, snakefmt, `snakemake -n`, web tests and build green; not verified: the integration tier of T554 (not on main yet), a live NCBI fetch, the web page's new fields on a rendered dataset; decision card T587 opened)

**Feature:** Step 0 · Gene Prediction · lane Host models

Python · effort L · depends on: T561 (N2, decided), T558, T559, T564

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

This card is the user's rule of 2026-10-29: host-genome models are used to retrieve missed genes and to correct wrong
predictions, knowing that host annotations are sometimes wrong. Every decision is recorded, so the host errors found can
go back to Starbase.

## Task

1. **`gene_prediction/curation.py`**, pure. It takes the consensus (TSEBRA or EVM, T561 N7), the intact host models (T564) and the intact
   miniprot alignments with their intron chains (T558). It returns the curated models and one record per action.
2. **Rules:** T561 N2 as decided, every value in `TOOL_DEFAULTS["gene_prediction"]["curation"]`.
   - The protein-evidence comparison counts intact alignments whose intron chain equals the model's exactly. Each
     alignment counts once, for the model it matches.
   - A host model that overlaps several predicted models replaces all of them only when the rule favours it against each
     one.
3. **Order in `combined`:** EVM → curation → rescue (T559) → gate → locus tags (T551). Tests cover each branch:
   - `host_recovered`;
   - `host_corrected`;
   - `host_model_conflict` (prediction kept);
   - `host_model_defect`;
   - two overlapping host sources (RefSeq wins);
   - no host file (curation is skipped and recorded as `not_requested`).
4. **Outputs:**
   - GFF3 attributes `curation` and `host_source` on the kept models;
   - `host_model_conflicts.tsv` and `host_model_defects.tsv` with the locus, both structures and the evidence counts;
   - a curation summary in the report (T547).

   Add the new fields to `docs/data_dictionary.md` and `bgc.ts` (T547's chain).
5. **Fixture test** (T554, with its recorded NCBI responses): the output must contain every intact host model, unless a
   `host_model_conflict` record explains its absence.

## Files

`src/funsuite_bgc_np/gene_prediction/curation.py` · `src/funsuite_bgc_np/gene_prediction/strategies.py` · `src/funsuite_bgc_np/defaults.py` ·
`src/funsuite_bgc_np/consolidation/models.py` · `web/src/types/bgc.ts` · `docs/data_dictionary.md` · `docs/gene_prediction.md` §5 ·
`tests/test_gene_prediction_curation.py` · `tests/test_gene_prediction_regression.py`

## Verify

```bash
python -m pytest tests/test_gene_prediction_curation.py -q
python -m pytest tests/test_gene_prediction_regression.py -m integration -k host -q
```

## Acceptance

- Every branch is tested.
- On the fixtures, every intact host model is kept or explained.
- The two TSVs exist when they are non-empty.

Commit: `feat(gene-prediction): host-model curation of the combined strategy (T565)`

## Outcome

Built as specified, with the following choices where the card is silent (all reversible, all in `docs/gene_prediction.md` §5a):

- **Order and protection.** `curate` runs after the consensus; what it decides (a host model it adopted, a prediction it kept) is *protected* (`rescue.combine(protected=, replaced=)`): the rescue, T584's displacement included, adopts nothing that overlaps it, and a replaced prediction is listed as `lost_curation` in `combination.tsv` and in `unsupported_candidates.tsv` with the host model it lost to.
- **Exact intron chains.** An intact alignment matches a model when it shares the reading frame over `chain_match_min_overlap` (0.5) of the shorter CDS and its introns are exactly the model's; an alignment with the chain of both models counts for neither; the prediction is favoured when `prediction_favoured_min_excess` (1) more alignments match it (strictly more). Numbers in `TOOL_DEFAULTS["gene_prediction"]["curation"]`; policy 1.13.0.
- **`host_confirmed`** (not in the card): an intact host model with the very structure of a prediction. The prediction stays, tagged with the host source, and is protected. It makes "every intact host model is in the output or explained" true by construction.
- **Host models that take part:** `select_host_models` applies the gate once more per source in the order RefSeq > GenBank > user file (a lower source overlapping a kept higher one is `source_outranked`); within a source, one representative transcript per gene in the annotation's own order and the longer CDS between overlapping genes (the gate's rules, nothing new).
- **A host model that would replace a prediction another host model's conflict keeps** is itself a conflict (a prediction is kept or replaced, never both).
- **`host_model_defect`** records only the host models that fail the gate on the host sequence itself (a lift artefact is not a host error), each with the gate's rule and value, the host names and the kept model at the locus; `host_model_defects.tsv` (T564) is unchanged and, as T564 wrote it, exists with its header even when empty; `host_model_conflicts.tsv` is written only when there is a conflict.
- **Provenance.** `PredictedGene.curation` / `host_source` and the GFF3 attributes `curation` / `host_source` on every line of a curated model (the rescue's `single_source` / `supported_rescue` too); the `/inference` of a host model is `similar to DNA sequence:INSD:<host accession>`, not `ab initio prediction`. Contract: `models.py` (`CurationKind` + `host_confirmed`, `CurationRecord` fields, `PredictedGene`), `bgc.ts`, data dictionary §14.E and §14.Q, `dataIngestion.test.mjs`; the goldens are regenerated; old reports load unchanged.

Real results (2026-10-30, T564's recorded NCBI cache as `FUNSUITE_NCBI_CACHE_DIR`, `--offline`): SSB000003.1 (RefSeq): 24 genes without curation, 26 with (6 retrieved, 3 corrected, 7 confirmed, 1 conflict, 2 host annotation errors recorded); SSB000004.1: 9 and 9 (1 conflict); SSB000002.1: 10 and 10 (1 retrieved, 2 confirmed, 3 conflicts). Details in §5a.

Found and not decided: a pool model the consensus did not select is not defended by the protein evidence against a host model (T587, decision card); SSB000002.1 26,341-27,361 shows a host model with a 6-nt exon replacing a five-predictor model.
