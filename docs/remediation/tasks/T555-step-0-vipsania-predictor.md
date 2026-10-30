# T555 · Vipsania 1.1.0 as a default member: environment, model files, runner

**Status:** done (branch `t555-step0-vipsania`, off `origin/main` 993ead5d, this commit; verified: unit tests of the pins, installer, pre-flight, runner, commands and workflow side against a stand-in; 5 integration tests of the real Vipsania 1.1.0 on osx-arm64 (60 kb fragment of Af293 chromosome 1, 18 genes in 94 s, 3.6 GB; rerun and 1 vs 4 CPUs byte-identical; the genes of a record unchanged next to another record; a gene-free input and an 800 bp input; no network under `sandbox-exec`) and the regression golden; ruff, the full unit tier, snakefmt, `snakemake -n`; not verified: Linux, a sequence of more than 200 kb (several chunks and the boundary reprediction), a GPU, the weights' licence (not stated, question drafted and not sent))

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

Stacked on nothing (the base is `origin/main` with T549 and T550); T551 (the gate) is built in parallel and this card needs none of its code: the runner returns `GeneCandidate`s like geneML's and Tiberius'.

- **Environment** (`workflow/envs/vipsania.yaml`, `vipsania.post-deploy.sh`, `CondaEnvSpec("vipsania", ..., "funsuite-vipsania")`, `FUNSUITE_VIPSANIA_ENV`): conda-forge python 3.12.16, TensorFlow 2.19.1 `cpu_py312*` (Vipsania declares `tensorflow < 2.20`, python `>=3.12,<3.13`), keras 3.15.1, numpy 2.5.4, pydantic 2.14.1, wandb 0.30.0; the wheels of vipsania 1.1.0 (79,107 bytes, sha256 `53ad4af5...`), bricks2marble 0.1.3 and hidten 1.0.0 installed hash-checked with `--no-deps` (their `[tf]` extras pull Linux-only `tensorflow[and-cuda]`); `pip check` clean. Native on osx-arm64 (built and run), solved only for linux-64; no Rosetta; no Intel macOS. The card's `protobuf 5.29.6` and `googleapis-common-protos 1.70.0` pins were PyPI-TensorFlow's; conda-forge's TensorFlow brings protobuf 6.33.5 and needs neither. `wandb` is installed because Vipsania declares it (an annotation run never imports it).
- **Model** (`gene_prediction/vipsania.py`, `bootstrap_vipsania`, `funsuite bootstrap-vipsania`, `SetupStep("vipsania", helpers=("vipsania",))`): `third_party/vipsania/fh1kg88z/latest_checkpoint.weights.h5` (100,848,920 bytes, sha256 `c317ee1b...a51c`) and `config.json` (8,199 bytes, sha256 `aea10aa2...8b48e6`), both pinned by size and sha256 (the card's figures, re-read at the server on 2026-10-29; the authors publish no checksum), verified by size in a run's pre-flight and by sha256 in `funsuite setup` and `--check-only`. Without `--model_dir` Vipsania downloads the model into `~/.cache/vipsania`; every run passes it. The weights' licence is not stated: the notice is printed at setup, `NOTICE` and `docs/third_party_licenses.md` (sections 3.3, 3.4 and 7.6, the question drafted and not sent) record it, flagged for decision 13.
- **Runner** (`run_vipsania`; shape of T549/T550): `python -I -m vipsania annotate fh1kg88z input/<id>.fa -o raw/vipsania/vipsania.gff3 --model_dir <root> -T 200000 -B 1 --protein ... --coding ...`; the log (the format Tiberius' is, now read by the shared `gene_prediction/bricks2marble_log.py`, which `tiberius.py` delegates to with its tests unchanged) is checked for the context, the sequence count and the gene counts; one candidate per transcript (no score, no variant); `upstream:vipsania@1.1.0` with the tag's commit, the model and its sha256, the chunk lengths, the batch size and the peak memory. Three paths: `funsuite vipsania`, `workflow/scripts/adapters/vipsania.py` (`ToolAdapterFactory`), the strategy `vipsania`; `combined` lists Vipsania as its third member (`STRATEGY_TOOLS`, `STEP_TOOL_ORDER`).
- **Finding, a deviation from the card: `-B 1`, not `-B 4`.** Vipsania fills a short batch with copies of its last chunk (`_evaluate`), and any sequence of 20 kb to 200 kb is one chunk predicted at the whole context (200,000), so `-B 4` computes it four times. Measured on the 60 kb fragment, 4 CPUs: `-B 4` 474 s and 10.1 GB; `-B 1` 94 s and 3.6 GB (3.4 GiB at the process); GFF3, protein and coding files byte-identical. The number is `TOOL_DEFAULTS["gene_prediction"]["vipsania"]["batch_size"]` (with `context` 200,000) and the policy version moves to 1.1.0. Identity was shown on one input; benchmark v1 ran `-B 4`.
- **Contig independence** (the card's test): the fragment alone against the same record next to a second record (the reverse complement of its first 30 kb) in a two-record file made by the test: the gene and CDS lines of the fragment are identical. Both records are over a tenth of the context, so each is its own padded chunk; the guard accepts one record anyway.
- **Determinism (decision 17):** a rerun and 1 and 4 CPUs give byte-identical GFF3, protein and coding files and the same normalised copy and table.
- **Beyond the card:** (a) a sequence under 1,000 bp is skipped by Vipsania with exit 0 and no GFF3: the run fails; (b) `TMPDIR` is `raw/vipsania/tmp`, `WANDB_MODE=disabled`, `--cpus` sets OMP and TensorFlow's pools; (c) `timeouts.vipsania` (1440 min); (d) the regression golden and the real log are fixtures (`vipsania_af293_chr1_frag60k.cds_structures.txt`, `vipsania_real_60kb_log.txt`); (e) `tests/test_setup_gene_prediction.py` and the tables of `test_cpus`, `test_log_directory`, `test_workflow_patterns`, `test_setup` follow the new registries.
- **The regression against T554's golden outputs** cannot run: T554's fixtures do not exist; the golden is recorded on the 60 kb fragment, as for the other predictors.
