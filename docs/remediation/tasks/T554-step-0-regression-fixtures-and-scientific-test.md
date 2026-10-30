# T554 · Regression fixtures built on the FunSuite side: three EXP-01 Starships, recorded NCBI host responses, golden outputs

**Status:** done (t554-step0-regression-fixtures, this commit; verified: full unit tier 9,618 passed, ruff 0; integration: 21 + 7 + 2 tests passed with the real tools (every golden reproduced byte for byte, the four `combined` runs, the three lesion copies, the Af293 refusal, the Step 0 to BGC Mining hand-off); unverified: the licence of the Starbase 0.4.0-pre snapshot and the JGI terms of Penfla1, goldens regenerate after T565, SSB000001.1 (T588), a platform other than macOS arm64)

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

**Licence (checked 2026-10-30).** Starbase's database v0.1.0-pre (Zenodo 10.5281/zenodo.17533381) is CC BY 4.0, the preprint (doi:10.64898/2025.12.04.686951) CC BY, the code
(`FungAGE/starbase`) MIT, and each Starship sequence is a stretch of a public INSDC host assembly (`tests/fixtures/ncbi/` already holds the whole RefSeq scaffold of SSB000003.1).
Chosen: **commit** SSB000002.1, SSB000003.1 and SSB000004.1 unchanged under `tests/fixtures/gene_prediction/starships/`, with the attribution in `NOTICE`, `docs/third_party_licenses.md` and the
fixtures README. Not verified, and said there: a licence statement for the 0.4.0-pre snapshot the export came from, and the JGI data policy of `Penfla1`. To drop the files, set
`FUNSUITE_STEP0_STARSHIPS` to a directory that holds them (integration tests read it; `tests/test_gene_prediction_fixtures.py` then needs the same removal).

**What was built.** Three Starships, the recorded NCBI responses of T564 (already committed; the host-model run reads them as the cache with `--offline`), goldens of `combined` and of each
single predictor on every Starship, `combined --use-host-models --offline` on SSB000003.1 and the Step 0 to BGC Mining hand-off (SSB000003.1: geneML, antiSMASH 8.0.4 `minimal`,
FunBGCeX 1.0.1; the Starships hold no BGC, so the golden pins that the tools read exactly Step 0's 19 genes), under `tests/fixtures/gene_prediction/golden/` with `GOLDEN.tsv`; lesion copies made
by `scripts/make_lesion_fixtures.py`; one command regenerates everything: `python tests/gene_prediction_golden_kit.py --record`. The existing Af293-fragment goldens (T549-T557) stay.
The synthetic guard set of the card (T546) already existed; only the Af293 whole-genome refusal and the lesion run were added. Not built: SSB000001.1 (card T588).

**Counts.** Genes kept by `combined`: SSB000004.1 9, SSB000002.1 10, SSB000003.1 24 (the host-model run: 24, the same, because T565's curation is a no-op until it is built: 20 host models lifted, 17 intact).
Single predictors (genes): SSB000004.1 7 / 6 / 4 / 6 / 5, SSB000002.1 7 / 7 / 6 / 7 / 6, SSB000003.1 19 / 12 / 17 / 13 / 12 for geneML / Tiberius / Vipsania / Helixer / ANNEVO.
Recorded with the scratch environments of T551, T559, T562 and T564 (the same pins as `funsuite setup`), policy 1.12.0, macOS arm64, `--cpus 4`.

