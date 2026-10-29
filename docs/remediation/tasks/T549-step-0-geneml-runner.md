# T549 · geneML runner and `funsuite geneml` (one sequence per process)

**Status:** todo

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

*Written by the session that runs this card.*
