# T588 · Step 0 goldens checked on Linux (was: a golden for the Starship of at least 100 kb)

**Status:** todo (rewritten in the board review of 2026-11-04, decision 77: a Linux check of the three existing goldens instead of a new 115 kb golden)

**Feature:** Step 0 · Gene Prediction · lane Validation

Tests · effort S · depends on: T554 (done), T658 (done: the Step 0 environments build on linux-64)

## Why

Every Step 0 golden was recorded on macOS arm64: the three Starships of T554 (`tests/fixtures/gene_prediction/starships/`, `golden/`,
SSB000002.1, SSB000003.1, SSB000004.1: 19,953, 32,787 and 39,936 bp) and the per-predictor 60 kb goldens of
`tests/fixtures/gene_prediction/real/` (geneML, Vipsania, Helixer, ANNEVO). The curated batch now runs on Linux x86_64 (v0.2.0, the EBC
workstation), where TensorFlow, PyTorch and Helixer's Rust build (rust 1.77.2 against macOS's 1.99.1) are other builds. Nothing records whether
Step 0 gives the same genes there. The card's first aim, a golden of at least 100 kb for geneML's dynamic threshold, is dropped: the batch pilot
ran 140,069 bp (SSB000235.1) and 697,938 bp (SSB000637.1) Starships live, and the Fast & Cheap Tests rule (`AGENTS.md`) keeps a 115 kb run out
of the test tier.

## Task

1. Give the user the exact commands to run on the Linux host (the user runs every EBC command; no session connects to it), at most 4 CPUs:
   `python tests/gene_prediction_golden_kit.py --check`, then
   `python -m pytest tests/test_gene_prediction_regression.py -m integration -q` (the three Starships and the 60 kb predictor goldens).
2. Read the output the user brings back. For each run say `identical`, or which predictor's genes differ and how (gene count, a CDS boundary,
   a strand), from the test's own diff lines.
3. If a predictor differs: record it in `tests/fixtures/gene_prediction/README.md` and `docs/gene_prediction.md` (section 8, Evaluation) with
   the platform and versions, and ask the user whether to keep one golden per platform (the kit then records per platform) or to accept the
   difference as documented. Do not re-record a macOS golden from a Linux run.

## Acceptance

- The README and `docs/gene_prediction.md` say, per golden, whether it holds on linux-x86_64 (and the date and commit of the check).
- If per-platform goldens are chosen: `tests/test_gene_prediction_regression.py` picks the golden of the running platform and skips, naming it,
  when that platform has none.

## History

Until 2026-11-04 the card asked to commit SSB000001.1 (*Aspergillus niger* NRRL3, 115,598 bp, sha256
`bb65e849872f1e7454f31b413308fab45762efef1aaf94d780f411129ccac530`) and record its golden; T554 had left it out because the default strategy's
MetaEuk search scales with the query (5 to 13 minutes at 20 to 40 kb under load, 7.7 GiB).

## Outcome

*Written by the session that runs this card.*
