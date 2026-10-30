# T588 · Step 0 golden for the Starship of at least 100 kb (SSB000001.1)

**Status:** todo

**Feature:** Step 0 · Gene Prediction · lane Validation

Tests · effort S · depends on: T554

T554's goldens cover the three smaller Starships (19,953, 32,787 and 39,936 bp). The card asked for one of at least 100 kb, to exercise geneML's dynamic score threshold
(>= 100 kb, `docs/gene_prediction.md` section 4.2) and the larger run times; the user's SSB000001.1 (*Aspergillus niger* NRRL3, 115,598 bp, file sha256
`bb65e849872f1e7454f31b413308fab45762efef1aaf94d780f411129ccac530`) was not run or committed in T554 because the default strategy's MetaEuk search scales with the query
(5 to 13 minutes at 20 to 40 kb under load, 7.7 GiB) and the card said to keep real runs to the small Starships.

## Task

1. Copy `SSB000001.1.gbk` to `tests/fixtures/gene_prediction/starships/` (same licence and attribution as the other three, `tests/fixtures/gene_prediction/README.md`).
2. Add `SSB000001.1` to `SAMPLES` of `tests/gene_prediction_golden_kit.py` (and its length to `LENGTHS` of `tests/test_gene_prediction_fixtures.py`), run
   `python tests/gene_prediction_golden_kit.py --record --sample SSB000001.1`, and commit the files it writes with `git add -f`.
3. Record the peak memory and the time of the combined run in the README (the step needs 16 GB or more).

## Acceptance

- `python -m pytest tests/test_gene_prediction_regression.py -m integration -q -k SSB000001` passes or skips naming what is missing.

## Outcome

*Written by the session that runs this card.*
