# T550 · Tiberius runner and `funsuite tiberius` (gzip input; fail on the seq_len clamp)

**Status:** todo

**Feature:** Step 0 · Gene Prediction · lane Predictors, position 3

Python · effort M · depends on: T548 · spec `docs/gene_prediction.md` §4

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

Tiberius had the best gene-structure F1 in benchmark v1, 0.421 [0.383–0.457], but its output depends on its input's
composition.

- **The clamp.** When every contig is shorter than the model's `seq_len`, v2.0.9 clamps `seq_len` to the longest contig
  (log: "clamping seq_len … issue #115"). In the benchmark, its single-ship and batch outputs for SSB002260.1 differed by 1
  of 38 transcripts.
- **Who it affects.** 3,958 of the 4,673 Starships are shorter than 100,080 bp, the `fungi` default.
- **The way round it.** `clamp_seq_len_to_genome` in `tiberius/main.py` returns before clamping when the genome path ends in
  `.gz` or `.bgz` (read at tag v2.0.9 on 2026-10-29).
- **Status.** This is read from the code. This card proves it with a run.

## Task

1. **Runner** (`gene_prediction/tiberius.py`):
   - write the guard's sequence as `<sample>.fa.gz`;
   - run `tiberius.py --genome <sample>.fa.gz --model_cfg fungi --out out.gff3 out.gtf --protseq out.faa --codingseq out.cds.fa`,
     or the local-weights form found in T548. *Verify the flags* at the tag;
   - use `FUNSUITE_TIBERIUS_ENV`, bounded by `timeouts.gene_prediction`.
2. **Guards on the run:**
   - fail when the log contains "clamping seq_len";
   - record the chunk length and batch size the log reports;
   - fail when the chunk length is not the model's `default_seq_len`.
3. **Normalisation:** read the GFF3 with FunSuite's reader, and write candidates with `method: upstream:tiberius@v2.0.9`
   and the weights sha256.
4. **Three paths:** `funsuite tiberius`, a Snakemake adapter, and the strategy `tiberius`.
5. **Tests:** determinism (rerun; 1 vs N threads), and a test with the network disabled.
6. **Regression** (integration tier, T554 fixtures): equal to T554's golden outputs. Also check that a fixture shorter than
   100,080 bp runs with the default chunk length (no "clamping seq_len" line).

## Files

`src/funsuite_bgc_np/gene_prediction/tiberius.py` · `src/funsuite_bgc_np/gene_prediction/strategies.py` · `src/funsuite_bgc_np/cli.py` ·
`workflow/scripts/adapters/tiberius.py` · `workflow/scripts/factory.py` · `tests/test_tiberius_runner.py` · `tests/test_gene_prediction_regression.py` ·
`docs/gene_prediction.md` §4

## Verify

```bash
python -m pytest tests/test_tiberius_runner.py -q
python -m pytest tests/test_gene_prediction_regression.py -m integration -k tiberius -q
```

## Acceptance

- No run's log contains the clamp message. The test asserts that a plain `.fa` input of a 50 kb sequence *does* clamp, which
  shows the guard is needed.
- The regression is identical, or the differences are reported.

Commit: `feat(gene-prediction): Tiberius runner on gzip input with a clamp guard (T550)`

## Outcome

*Written by the session that runs this card.*
