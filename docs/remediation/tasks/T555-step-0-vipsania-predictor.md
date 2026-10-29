# T555 · Vipsania 1.1.0 as a default member: environment, model files, runner

**Status:** todo (T543 decided 2026-10-29: Vipsania runs in the default)

**Feature:** Step 0 · Gene Prediction · lane Predictors

Setup + Python · effort M · depends on: T543 (decided), T548 (pattern), T551

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

Vipsania (MIT) had gene F1 0.390 and missed 13.4% in benchmark v1. It was the sole finder of 11 genes, and the user put all
five predictors in the default (2026-10-29). It is the slowest predictor on CPU (2,777 CPU-s/Mb; peak RSS 13.9 GB), so
`combined` runs it on its own, after the others.

## Evidence

- Python `>=3.12,<3.13`.
- The pyproject requires `tensorflow<2.20`, and `bricks2marble[tf]`'s extras lead to the Linux-only
  `tensorflow[and-cuda]`. The working macOS install was TensorFlow 2.19.1, bricks2marble 0.1.3, hidten 1.0.0,
  `vipsania --no-deps`, protobuf 5.29.6 and googleapis-common-protos 1.70.0 (`pip check` clean).
- The run is `vipsania annotate fh1kg88z <in.fa> -o out.gff3 --model_dir <dir> -B 4 --protein out.faa --coding out.cds.fa`.
  `-B` is mandatory on CPU, because automatic batch sizing needs CUDA.
- Vipsania reads lowercase as repeat masking, so the guard's uppercase input matters.
- Model `fh1kg88z` from `https://bioinf.uni-greifswald.de/bioinf/vipsania/models/fh1kg88z/`:
  - `latest_checkpoint.weights.h5`, sha256 `c317ee1b55a5ac632e10449a48d5b82cb4f7e6329e5734761d6c686ae78ba51c`, 100,848,920 bytes;
  - `config.json`, sha256 `aea10aa2eeebdb81c55e3b0e96e93bc2e65124c7f53ce6886c2706631e8b48e6`;
  - no upstream checksum is published;
  - the weights' licence is *unverified*.
- `--finetune` was never tested (CPU-impractical), so it is not offered.

## Task

1. `workflow/envs/vipsania.yaml`, a `CondaEnvSpec("vipsania", …, "funsuite-vipsania")`, and `bootstrap_vipsania`, which
   downloads both model files into `third_party/vipsania/fh1kg88z/`, pinned by size and sha256.
2. Runner, `funsuite vipsania`, adapter, the single-predictor strategy `vipsania`, and membership of
   `combined`.
3. Tests: contig independence (one record vs the same record next to another in a two-record test-only file); determinism;
   the regression against T554's golden outputs.
4. Licence entries. Record the weights' licence, or "not declared" with a drafted question to the authors.

## Files

`workflow/envs/vipsania.yaml` · `src/funsuite_bgc_np/setup_envs.py` · `src/funsuite_bgc_np/setup_tools.py` · `src/funsuite_bgc_np/gene_prediction/vipsania.py` ·
`src/funsuite_bgc_np/cli.py` · `workflow/scripts/adapters/vipsania.py` · `workflow/scripts/factory.py` · `NOTICE` · `docs/third_party_licenses.md` ·
`tests/test_vipsania_runner.py`

## Verify

```bash
funsuite setup --tools vipsania
python -m pytest tests/test_vipsania_runner.py -q
python -m pytest tests/test_gene_prediction_regression.py -m integration -k vipsania -q
```

## Acceptance

- Setup pins both model files.
- `combined` lists Vipsania as a member (test).
- The regression is identical or reported.

Commit: `feat(gene-prediction): Vipsania as a default member of combined (T555)`

## Outcome

*Written by the session that runs this card.*
