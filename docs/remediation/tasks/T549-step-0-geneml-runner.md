# T549 · geneML runner and `funsuite geneml` (one sequence per process)

**Status:** done (branch `t549-step0-geneml-runner`, this commit; verified: 66 unit tests of the runner against a stand-in, 6 integration tests of the real geneML 1.3.2 on the synthetic fixture, a poly-A input and a 60 kb Af293 fragment, ruff 0 findings, the full unit tier (8,415 passed; the one failure of the first run, two CPU tables of `tests/test_cpus.py`, was fixed and rerun), snakefmt, `snakemake -n`; not verified: a run of 100 kb or more (the `dynamic` and `fallback` log messages are read from the source and parsed in the real format), T554's fixtures (they do not exist yet), Linux)

**Feature:** Step 0 · Gene Prediction · lane Predictors, position 2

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

geneML missed the fewest Starship genes in benchmark v1 (6.9% per ship, 7.3% pooled), and it is one of the five
members of the default strategy `combined` (T543, decided 2026-10-29). Its score threshold depends on its input: inputs of at least 100 kb with at least 100 candidate loci, and a
histogram valley in [0.2, 0.8], get a dynamic threshold, and every other input gets 0.50. One sequence per process is
therefore the only setting in which a Starship's genes depend on that Starship alone.

## Task

1. **Runner** (`gene_prediction/geneml.py`): run `geneml <in.fa> -o out.gff3 -p out.faa -g out.fna -c <cpus>` in
   `FUNSUITE_GENEML_ENV`, as its own process.
   - *Verify the flags* at 1.3.2.
   - The run is bounded by `timeouts.gene_prediction`, takes the guard's uppercased single-record FASTA, and keeps the raw
     files under `raw/geneml/`.
2. **Log facts:** parse and record the threshold mode (`dynamic`, `fallback 0.5 (no bimodal scores)` or `fixed 0.5 (<100 kb)`)
   and its value.
3. **Normalisation:** geneML writes the reserved attribute `TranscriptVariant`, which is invalid GFF3; rename it to
   `transcript_variant` in a normalised copy, keeping the raw file. Read the models with `genome_io.read_gff3_gene_models`,
   and write every transcript as a candidate (the gate chooses, T551).
4. **Provenance:** `method: upstream:geneml@<version>`, plus the model sha256.
5. **Three paths:**
   - the standalone command `funsuite geneml`, like `funsuite paras`;
   - a Snakemake adapter `workflow/scripts/adapters/geneml.py`, registered in `ToolAdapterFactory`;
   - the single-predictor strategy `geneml` in `StrategyFactory` (`get_gene_prediction_strategy`), for tests and
     comparison; the default is `combined` (T561).
6. **Determinism tests:** a rerun is identical, and `-c 1` vs `-c N` is identical (T543 D5).
7. **Regression** (integration tier, on T554's fixtures): CDS structures equal T554's golden outputs.
   A difference stops the card: report the counts per Starship.

## Files

`src/funsuite_bgc_np/gene_prediction/geneml.py` · `src/funsuite_bgc_np/gene_prediction/strategies.py` · `src/funsuite_bgc_np/cli.py` ·
`workflow/scripts/adapters/geneml.py` · `workflow/scripts/factory.py` · `workflow/scripts/strategies/gene_prediction_strategies.py` ·
`tests/test_geneml_runner.py` · `tests/test_gene_prediction_regression.py` · `docs/gene_prediction.md` §4

## Verify

```bash
python -m pytest tests/test_geneml_runner.py -q
python -m pytest tests/test_gene_prediction_regression.py -m integration -k geneml -q
funsuite gene-prediction --assembly tests/fixtures/gene_prediction/<fixture>.gbk --output-dir /tmp/gp --strategy geneml
```

## Acceptance

- The parser tests cover all three threshold modes.
- Both determinism tests pass.
- The regression is identical, or the differences are reported and the user has decided.

Commit: `feat(gene-prediction): geneML runner, command and strategy (T549)`

## Outcome

Built on `origin/main` 863ce40f (T548 merged).

- **Shape every runner follows** (T550 uses it): `gene_prediction/runner.py` (layout `input/`, `raw/<tool>/`, `candidates/`; the guarded sequence written as FASTA or
  gzip with no timestamp; one process under a `TimeLimit` through `reporting.run_process` with its output in `console.txt`; `PredictorResult` holding the report's
  `GenePredictorRun`, which is `failed` with the reason instead of raising for a failure the tool or its output explains), `gene_prediction/candidates.py` (the
  normalised GFF3, read with `genome_io.read_gff3_gene_models`, one `GeneCandidate` per transcript) and `gene_prediction/strategies.py` (`PREDICTOR_RUNNERS`).
- **geneML** (`geneml.py`): `geneml <fa> -o raw/geneml/geneml.gff3 -p ...faa -g ...fna -c <cpus>` and no other option (flags read from `geneml --help`
  and `args.py` at 1.3.2). Its log gives the threshold mode and value (`fixed 0.5 (<100 kb)`, `dynamic`, `fallback 0.5 (no bimodal scores)` with one of three reasons;
  exactly one of five messages must be present or the run fails). The counts of its log must equal its GFF3's. A sequence with no gene is an answer (geneML exits 0
  and writes no file at all). Provenance: `upstream:geneml@1.3.2`, the tag's commit, the model's name and sha256 (read at run time and compared with the pin).
- **Normalisation:** `TranscriptVariant` becomes `transcript_variant`, and, beyond the card, the `CDS` lines of one transcript share one `ID` (`<transcript>_CDS`):
  geneML (and Tiberius) number each part of a CDS (`..._CDS1`, `..._CDS2`), and FunSuite's reader takes different IDs for different proteins (T409), so a spliced
  gene read as written would be one protein per exon. The raw file is kept.
- **Three paths:** `funsuite geneml`, `workflow/scripts/adapters/geneml.py` (`ToolAdapterFactory`), strategy `geneml` (`StrategyFactory.get_gene_prediction_strategy`,
  `GenePredictionStrategy` in `strategies/base.py`) which runs `funsuite gene-prediction --strategy geneml`. The command now runs a strategy that has a runner and
  stops at the candidates (no gate until T551), exit 0; `combined` still fails after the guard naming T550, T551 and T559; an unknown strategy is a usage error (exit 2).
- **Timeouts:** new keys `gene_prediction` (each predictor run of `funsuite gene-prediction`) and `geneml` (the standalone command), 1440 min, in `TOOL_TIMEOUTS_MIN`,
  `common.smk` `TIMEOUT_CONFIG_KEYS`, `config/config.yaml` and `config/README.md` (the repository's tests tie every key to a command and an adapter).
- **Determinism (decision 17), real geneML on the 60 kb fragment:** a rerun, `-c 1` and `-c 4` give byte-identical GFF3, protein and gene files and the same normalised
  copy and candidates table. geneML runs one contig in one process whatever `-c` is (user time 14.4 s, wall 14.7 s), so `--cpus` does not speed it up; setting
  `TF_NUM_INTRAOP_THREADS` / `TF_NUM_INTEROP_THREADS` to 1 or 4 changes nothing either.
- **Real-data check:** the CDS of each of the 36 candidates (22 genes) of the fragment, cut from the guarded sequence by code in the test, translates to geneML's own
  protein (both strands, spliced, all phases). 6 kb synthetic fixture: 2 genes; poly-A: 0 genes. Timings: 15-17 s per run.
- **Regression:** T554's fixtures do not exist, so `tests/test_gene_prediction_regression.py` (integration tier, one golden per predictor, `--record <tool>`) compares the
  CDS structures against a golden recorded from the real run on the fragment (`tests/fixtures/gene_prediction/real/`). It detects a change; it does not measure accuracy.
- The Step 0 policy version is unchanged (no rule of the gate or the combination changed).
