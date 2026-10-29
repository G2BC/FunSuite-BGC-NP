# T554 · Regression fixtures built on the FunSuite side: three EXP-01 Starships, recorded NCBI host responses, golden outputs

**Status:** todo

**Feature:** Step 0 · Gene Prediction · lane Validation

Tests · effort M · depends on: T549–T551, T555–T559, T564 (recorded NCBI responses) · `tests/fixtures/README.md` conventions

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

The runners' tests, the gate tests and the curation tests need real Starships. FunSuite must detect any change in Step 0's
output: a version bump, a platform pin, a thread count. The user removed the Claude Science fixture bundle on 2026-10-29
("not now. remove"), so this card builds its fixtures from public inputs. No accuracy benchmark is part of this pack.

## Task

1. **Inputs** (the user supplies them, from a Starbase EXP-01 export run): three single-record GenBank files of Starships
   on INSDC hosts with RefSeq annotation:
   - the smallest;
   - one near the median length (50,051 bp in Starbase 0.4.0-pre);
   - one of at least 100 kb (geneML's dynamic threshold).

   If the user has not supplied them, stop and ask. Never pick or download Starships yourself.
2. **Recorded host responses:** run T564 once with the network on, and store its NCBI responses (region GenBank or
   assembly report) under `tests/fixtures/ncbi/` with their URLs and dates, so the tests run offline.
3. **Golden outputs:**
   - run `combined` and each single-predictor strategy once;
   - commit the GFF3/GBK outputs and a `GOLDEN.tsv` with the sha256 of each model set and the tool versions;
   - later runs must equal them, and a version bump is reported as a diff, not failed silently.
4. **Synthetic set for the gate and the guard:**
   - a 2-record FASTA and a 1,192,581-bp record;
   - an annotated GenBank;
   - a GFF3 placed beside a FASTA;
   - lesion copies (1-nt deletion, 1-nt insertion, RIP-type stop) of one fixture gene, made by a committed script.
5. **Commit** under `tests/fixtures/gene_prediction/`, with a README giving the source, licence and sha256. Use `git add -f`,
   because `.gitignore` drops `*.gff*` and `*.fa`.
6. **Integration tests** (skip with a reason when the envs are missing):
   - golden equality;
   - the lesion copies yield no kept model with an internal stop or frameshift;
   - Af293 GCF_000002655.1 (a whole genome) is refused by the guard.

## Files

`tests/fixtures/gene_prediction/` (README + files) · `tests/fixtures/ncbi/` · `tests/fixtures/README.md` · `tests/test_gene_prediction_regression.py` ·
`tests/test_gene_prediction_lesions.py` · `tests/conftest.py` (tier marks, if needed) · `scripts/make_lesion_fixtures.py`

## Verify

```bash
python -m pytest tests/test_gene_prediction_regression.py tests/test_gene_prediction_lesions.py -m integration -q
git status --ignored tests/fixtures/gene_prediction
```

## Acceptance

- Every fixture file is tracked, with its sha256 in the README.
- The integration tests pass, or skip naming what is missing.
- The tests need no network.

Commit: `test(gene-prediction): regression fixtures, recorded NCBI responses and golden outputs (T554)`

## Outcome

*Written by the session that runs this card.*
