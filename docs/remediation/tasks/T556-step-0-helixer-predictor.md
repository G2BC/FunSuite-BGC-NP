# T556 · Helixer v0.3.7 + HelixerPost v0.3.0 as a default member

**Status:** done (branch `t556-step0-helixer`, stacked on `t555-step0-vipsania` 4aa20296, this commit; verified: unit tests of the pins, the specs, the installer, the pre-flight, the runner, the commands and the workflow side against a stand-in; 5 integration tests of the real Helixer v0.3.7 + HelixerPost v0.3.0 on osx-arm64 (60 kb fragment of Af293 chromosome 1: 27 genes in 27 s, 1.6 GB; rerun and 1 vs 4 CPUs byte-identical; another `--species` leaves the genes unchanged; gene-free and 800 bp inputs; no network under `sandbox-exec`) and the regression golden; `helixer.post-deploy.sh` run for real (HelixerPost built in 20 s against HDF5 1.12.1); ruff, the full unit tier, snakefmt, `snakemake -n`; not verified: Linux (the environment is solved only, and the build with gcc), a sequence over 1 Mb (the numerification's process pool), a GPU)

**Feature:** Step 0 · Gene Prediction · lane Predictors

Setup + Python · effort L · depends on: T543 (decided), T548 (pattern), T551

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

Helixer had the weakest structures in benchmark v1 (gene F1 0.232; precision 0.191), but it was the sole finder of 19 genes.
The user put all five predictors in the default (2026-10-29). Its low precision is reflected in its EVM weight (T561 N6).

## Evidence

- Helixer commit `d17bb496b8842542590644b2437798711c0125d5` and HelixerPost v0.3.0 commit
  `77e77102d0ab8affa7046ffc3947e5a065d59fe0`; both GPL-3.0.
- Model `fungi_v0.3_a_0100.h5`, Zenodo record 10836346, CC-BY-4.0, sha256
  `8771f071769931519da8b504216fb16d1a97cc031034419bcf884a2f5d0a52cf` (Zenodo md5 `c62d9615e722c2f927a0de3f4fcf5b70`).
- The macOS route (`docs/helixer_on_macOS.md`): `requirements.3.10.txt` with `HTSeq==2.0.8`, `tensorflow-macos 2.15.1`, and
  `tensorflow-metal` (not used: T543 D4).
- HelixerPost builds with `cargo build --release` against **HDF5 1.12.1**. hdf5-sys 0.8.1 rejects 1.14.x and 2.x; it accepts
  1.8.5–1.8.21, 1.10.0–1.10.8 and 1.12.0–1.12.1.
- The benchmark ran `Helixer.py --lineage fungi --model-filepath fungi_v0.3_a_0100.h5 --subsequence-length 21384 --fasta-path <in> --species <name> --gff-output-path out.gff3`.

## Task

1. Environments: `workflow/envs/helixer.yaml` and a HelixerPost build in `helixer.post-deploy.sh` (pinned rustc recorded).
   `bootstrap_helixer` downloads the model, pinned by size and sha256.
2. Runner, `funsuite helixer`, adapter, the single-predictor strategy `helixer`, and membership of
   `combined`. `--species` is written from the input's
   organism field, else `unknown`; *verify* that this value does not change the predictions.
3. Tests: contig independence, determinism, and the identity regression on T554's fixtures.
4. Licence entries: GPL-3.0 code, CC-BY-4.0 model (attribution in `NOTICE`).

## Files

`workflow/envs/helixer.yaml` · `workflow/envs/helixer.post-deploy.sh` · `src/funsuite_bgc_np/setup_envs.py` · `src/funsuite_bgc_np/setup_tools.py` ·
`src/funsuite_bgc_np/gene_prediction/helixer.py` · `src/funsuite_bgc_np/cli.py` · `workflow/scripts/adapters/helixer.py` · `NOTICE` ·
`docs/third_party_licenses.md` · `tests/test_helixer_runner.py`

## Verify

```bash
funsuite setup --tools helixer
python -m pytest tests/test_helixer_runner.py -q
```

## Acceptance

- Setup builds HelixerPost against HDF5 1.12.1 on osx-arm64 and linux-64.
- The `--species` invariance is tested.
- `combined` lists Helixer as a member (test).

Commit: `feat(gene-prediction): Helixer as a default member of combined (T556)`

## Outcome

Stacked on T555 (`t555-step0-vipsania`): the runner follows the shape T549 set; nothing of T551's gate is needed.

- **Environment** (`workflow/envs/helixer.yaml`, `helixer.post-deploy.sh`, `helixer_post.Cargo.lock`, `CondaEnvSpec("helixer", ..., "funsuite-helixer")`, `FUNSUITE_HELIXER_ENV`): conda-forge python 3.10.14,
  TensorFlow 2.15.0 `cpu_py310*` (not the card's `tensorflow-macos 2.15.1`/`tensorflow-metal`: conda-forge builds 2.15.0 natively for osx-arm64 and linux-64, CPU only), keras 2.15.0, **HDF5 1.12.1 with h5py 3.6.0**,
  numpy 1.26.4, rust 1.99.1, coreutils 9.12, git 2.45.1; `helixer.post-deploy.sh` installs tensorflow-addons 0.23.0, keras-layer-normalization 0.16.0, SQLAlchemy 1.3.22, dustdas v0.2, GeenuFF v0.3.2 and Helixer v0.3.7
  hash-checked (`--no-deps --require-hashes`) and builds **HelixerPost v0.3.0** from its checked archive with `cargo build --release --locked` (rpath to the environment's `lib/`; the archive has no `Cargo.lock`, so the
  one `cargo generate-lockfile` wrote is pinned beside the script; the rustc, cargo, HDF5 and lock used are recorded in `share/funsuite/helixer_post_build.txt`). Acceptance: HelixerPost builds against HDF5 1.12.1 on
  osx-arm64 (built and run, 20 s) and linux-64 (solved only: the environment resolves; the build uses the host or conda C linker and was not run there).
- **Finding: `md5sum`.** `Helixer.py` runs `md5sum <model>` and `git` by name; macOS has no `md5sum`, and the first real run died with `FileNotFoundError: 'md5sum'` after the data conversion. The environment carries
  coreutils and git and the runner puts its `bin/` first on `PATH`; the pre-flight checks all four programs and that `helixer_post_bin` prints its usage and exits 1.
- **Finding: HTSeq.** Helixer declares `HTSeq`, imported only by its RNA-seq evaluation, with no cp310 wheel for macOS arm64: it is not installed (`UNUSED_REQUIREMENTS`; `pip check` may name it and nothing else).
- **Finding: `Helixer.py` exits 0 when HelixerPost fails** ("An error occurred during post processing. Exiting."). The run is accepted only with the success line in the console and the GFF3 present.
- **Model** (`gene_prediction/helixer.py`, `bootstrap_helixer`, `funsuite bootstrap-helixer`, `SetupStep("helixer", helpers=("helixer",))`): `third_party/helixer/fungi/fungi_v0.3_a_0100.h5`, 25,089,032 bytes, sha256
  `8771f071...2cf` (md5 `c62d9615...` as Zenodo states; CC-BY-4.0, attribution in `NOTICE`), re-checked at Zenodo on 2026-10-30. Every run passes `--model-filepath` and `--subsequence-length 21384` and never `--lineage`
  (with which Helixer fetches a model list from GitHub and downloads models).
- **Runner** (`run_helixer`; `funsuite helixer`; the adapter; the strategy `helixer`; `combined` lists Helixer as its fourth member): passes Helixer's own defaults, stated (`TOOL_DEFAULTS["gene_prediction"]["helixer"]`;
  policy version 1.2.0), compares the configuration Helixer prints with them, `--no-multiprocess`, `TMPDIR` and `--temporary-dir` in `raw/helixer/tmp`; `upstream:helixer@0.3.7` with the commit, the model and its
  sha256, HelixerPost's version and commit; one candidate per transcript, no score or protein.
- **`--species` invariance** (the card's *verify*): `--species` names the temporary files, the `##species` line and prefixes the gene ids; with `Aspergillus_fumigatus` against `unknown` the gene, mRNA and CDS
  coordinates, strands and phases of the fragment are identical (27 genes). The run passes the input's organism (sanitised) or `unknown`.
- **Determinism (decision 17), real Helixer on the 60 kb fragment:** a rerun, 1 CPU and 4 CPUs give a byte-identical GFF3, normalised copy and candidates table. **Contig independence** (the card's test): the fragment alone against the same record next to a second one (the reverse
  complement of its first 30 kb) in a two-record file made by the test: the gene, mRNA and CDS lines of the fragment are identical.
- **Real-data check:** 27 transcripts in 27 genes (benchmark v1: the lowest in precision; geneML 22 genes, Vipsania 18, Tiberius 14 on the same fragment) in 27 s and 1.6 GB.
- **Regression:** `tests/test_gene_prediction_regression.py` holds a golden for Helixer (T554's fixtures do not exist).
