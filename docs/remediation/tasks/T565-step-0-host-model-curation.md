# T565 · Host-model curation: retrieve missed genes, correct predictions, record host annotation errors

**Status:** todo (T561 N2 decided 2026-10-29)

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

*Written by the session that runs this card.*
