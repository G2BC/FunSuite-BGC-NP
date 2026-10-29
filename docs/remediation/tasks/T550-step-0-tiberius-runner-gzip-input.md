# T550 · Tiberius runner and `funsuite tiberius` (gzip input; fail on the seq_len clamp)

**Status:** done (branch `t550-step0-tiberius-runner`, stacked on `t549-step0-geneml-runner`, this commit; verified: unit tests of the runner against a stand-in, 6 integration tests of the real Tiberius v2.0.9 (60 kb fragment, a plain 50 kb file that is clamped and its gzip copy that is not, a poly-A input, an 800 bp input, rerun and 1 vs 4 CPUs byte-identical, no network) and the regression golden, ruff 0 findings, the full unit tier, snakefmt, `snakemake -n`; not verified: T554's fixtures (they do not exist yet), a sequence of 100,080 bp or more, a GPU host (the batch size is then computed, not 16), Linux)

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

Stacked on T549 (`t549-step0-geneml-runner`, 95d6a4ea): the runner follows the shape it set (`runner.py`, `candidates.py`, `strategies.py`).

- **Runner** (`tiberius.py`, `run_tiberius`): `python -I -m tiberius.main --genome input/<id>.fa.gz` + `tiberius_model_arguments()` (`--model <root>/fungi --seq_len 100080 --no_softmasking`, never
  `--model_cfg`) + `--out raw/tiberius/tiberius.gff3 tiberius.gtf --protseq ... --codingseq ...`; flags read from `--help` and `main.py` at v2.0.9. Weights sha256 and the installed version are checked at run time.
  Provenance `upstream:tiberius@2.0.9`, the tag's commit, model `fungi`, the weights' sha256, the batch size and chunk length from Tiberius' log.
- **Proof of the clamp, with a run** (2026-10-29, a 50 kb slice of Af293 chromosome 1): the plain `.fa` makes Tiberius say `clamping seq_len to 49986 ... (issue #115)` and log `maximal chunk length: 49986`; the gzip copy of the
  same sequence logs 100,080 and no clamp. On this slice the two outputs were byte-identical (13 genes), so the clamp did not change these genes; the benchmark's difference (1 of 38 transcripts for one Starship) is not reproduced here.
  The guard (`chunk_length_problems`) fails the run on the console message, the log's `clamped` line, or a chunk length that is not `default_seq_len` read from the pinned `model_cfg/fungi.yaml`. The group chunk length that
  `annotate_genome` chooses for a short sequence (5,004 for 3,000 bp) is recorded and is not the clamp.
- **Beyond the card:** (a) a sequence under Tiberius' 1,000 bp minimum is skipped with exit 0 and no GFF3 (`annotated sequences: 0`): the run fails instead of reporting "no gene"; (b) as for geneML, the `CDS` lines of a
  transcript get one `ID` in the normalised copy; (c) the gzip header carries no timestamp or name, so the bytes repeat; (d) `TMPDIR` is `raw/tiberius/tmp`, removed after the run; (e) `--cpus` sets `OMP_NUM_THREADS` and TensorFlow's
  `TF_NUM_INTRAOP_THREADS` / `TF_NUM_INTEROP_THREADS` (Tiberius has no thread option): 1 thread 12.7 s, 4 threads 8.6 s on 50 kb; (f) the run records a `note` (geneML's too, a change of T549's code) that
  the CLI prints; (g) `timeouts.tiberius` (1440 min) joins `timeouts.gene_prediction` and `timeouts.geneml`.
- **Three paths:** `funsuite tiberius`, `workflow/scripts/adapters/tiberius.py` (`ToolAdapterFactory`), strategy `tiberius` (`StrategyFactory.get_gene_prediction_strategy`); `funsuite gene-prediction --strategy tiberius` runs it and stops at the candidates
  (the gate is T551's).
- **Determinism (decision 17), real Tiberius on the 60 kb fragment:** a rerun, 1 CPU and 4 CPUs give byte-identical GFF3, GTF, protein and coding files and the same normalised copy and table (and 1 thread, 4 threads and no
  variable gave identical files on the 50 kb slice).
- **Real-data check:** the CDS of each of the 14 candidates (14 genes in 14 transcripts, 10 s) translates to Tiberius' own protein; the poly-A input gives a header-only GFF3 and an answer with no candidate; the 6 kb synthetic fixture
  runs with the network denied by the operating system.
- **Regression:** `tests/test_gene_prediction_regression.py` now holds a golden for Tiberius (T554's fixtures do not exist); it detects a change, it does not measure accuracy.
- The Step 0 policy version is unchanged.
