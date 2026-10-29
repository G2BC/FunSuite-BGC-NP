# T548 · Setup: geneML and Tiberius helper environments, pinned model assets and licences

**Status:** done (branch `t548-step0-setup-geneml-tiberius`, 2026-10-29; geneML 1.3.2 and Tiberius v2.0.9 environments, pinned assets, pre-flight, registries and licences built; verified: the unit tier (8,159 tests passed, ruff 0, `snakemake -n` and snakefmt clean), `tests/test_setup_gene_prediction.py` (45 unit, 5 integration against scratch environments built from the specs on osx-arm64, with the network denied by `sandbox-exec`), `funsuite setup --check-only --tools geneml,tiberius` against those environments; NOT verified: `funsuite setup` itself, the linux-64 builds (solved only), any run on more than a 60 kb fragment)

**Feature:** Step 0 · Gene Prediction · lane Predictors, position 1

Setup · effort L · depends on: T543 (decided), T546 · CLAUDE.md "Setup & preflight"

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

AGENTS.md: every download and configuration happens at `funsuite setup`, pinned, and a missing asset is a loud pre-flight
failure. geneML and Tiberius, the first two of the five predictors, need their own interpreters:

- geneML 1.3.2 runs on TensorFlow 2.21 (Python ≥3.9);
- Tiberius v2.0.9 needs Python ≥3.12 and TensorFlow `>=2.17,<2.21`.

## Evidence

From Claude Science's installation record (2026-10-25/26, macOS 26.6.2 arm64).

- **geneML:**
  - `pip install geneml==1.3.1` brought TensorFlow 2.21.0 on Python 3.13; 1.3.2 (2026-10-27) only fixes float parsing of
    `--min-gene-score`;
  - the bundled model `models/geneML_default.keras` had sha256 `a9d45118c7b06bbe9aea4798f59b4624dd1db142528d577a72054e9433a12fa1`
    at 1.3.1 (*unverified for 1.3.2*);
  - licence GPL-3.0.
- **Tiberius v2.0.9** (tag commit `2562badaba40f1fbaf76cb3046d09e6cab24aef5`):
  - the documented `pip install .[from_source]` fails on macOS, because `tensorflow[and-cuda]` and `hidten[tensorflow]` pull
    Linux-only `nvidia-*-cu12` wheels;
  - the working install was `tensorflow==2.20.0` (the newest macOS arm64 build inside the declared range), then
    `bricks2marble hidten pydantic biopython requests pandas rich` without extras, pyyaml, and `pip install --no-deps .`;
  - model `fungi`: `https://bioinf.uni-greifswald.de/bioinf/tiberius/models/fungi.tar.gz`, sha256
    `4a309a630574f395d82d747dcf64716704dab056db534e427ae0cec1b7410e20`; `weights.h5` sha256
    `b8be8c45236226aa46efd537fed9a0ef5b0b53066552b5d7ed11e48fc1d58e88`;
  - code MIT; the weight file's licence is **not stated** in `model_cfg`.

## Task

1. **Environments:**
   - `workflow/envs/geneml.yaml` and `workflow/envs/tiberius.yaml`, pinned (conda-forge plus pip), with per-platform TensorFlow
     pins for osx-arm64 and linux-64;
   - Tiberius is installed from its tag's source archive, hash-checked by `tiberius.post-deploy.sh` (the eggNOG pattern);
   - `CondaEnvSpec("geneml", …, "funsuite-geneml", carries_funsuite=False, variable=FUNSUITE_GENEML_ENV)` and the same for
     `tiberius`.
2. **Assets.** `bootstrap_tiberius` downloads `fungi.tar.gz` into `third_party/tiberius/` (`tool_asset_root`,
   `FUNSUITE_TIBERIUS_DIR`), checks its size and sha256, unpacks it, and checks `weights.h5`'s sha256.
   - Read `resolve_weight_download` in Tiberius' `main.py` at the tag, and make every run point at the local weights, so
     Tiberius never downloads at run time.
   - Prove it with a test that runs with the network disabled.
   - Measure and pin the archive's size in bytes at implementation time.
3. **Health.** `check_tool_health` per tool:
   - versions (`geneml --version` or the package metadata; Tiberius' version string);
   - model sha256 at setup and `--check-only`, and size at run time;
   - geneML's bundled model sha256 under 1.3.2 is recorded (*verify* it against 1.3.1's).
4. **Licences:**
   - `NOTICE` and `docs/third_party_licenses.md`: geneML GPL-3.0 (run as a separate process); Tiberius MIT;
   - the Tiberius weight-file licence is "not declared". Draft a question to the Tiberius authors for the maintainer to send,
     as in T132.
5. **Registries:** `ToolRegistry` entries and `required_tools_for_step("gene_prediction", strategy=…)`.

## Files

`workflow/envs/geneml.yaml` · `workflow/envs/tiberius.yaml` · `workflow/envs/tiberius.post-deploy.sh` · `src/funsuite_bgc_np/setup_envs.py` ·
`src/funsuite_bgc_np/setup_tools.py` · `src/funsuite_bgc_np/tool_assets.py` (if a new default root is needed) · `src/funsuite_bgc_np/base.py` ·
`NOTICE` · `docs/third_party_licenses.md` · `tests/test_setup_gene_prediction.py`

## Verify

```bash
funsuite setup --tools geneml,tiberius
funsuite setup --check-only
python -m pytest tests/test_setup_gene_prediction.py -q
```

## Acceptance

- Setup installs both on the Mac (osx-arm64). `--check-only` verifies every sha256.
- A deleted `weights.h5` gives a pre-flight failure that names `funsuite setup --tools tiberius`.
- The no-network test passes.

Commit: `build(gene-prediction): geneML and Tiberius environments, pinned assets and licences (T548)`

## Outcome

Built on 2026-10-29 from `t546-step0-skeleton-and-input-guard` (`98673f90`).

**What each task item did**

1. **Environments.** `workflow/envs/geneml.yaml` + `geneml.post-deploy.sh` and `tiberius.yaml` + `tiberius.post-deploy.sh`; `CondaEnvSpec("geneml", …, "funsuite-geneml", carries_funsuite=False, variable=FUNSUITE_GENEML_ENV)` and the same for `tiberius`
   (no Rosetta: both solve and run natively on osx-arm64; linux-64 solves; there is no TensorFlow build for Intel macOS, so neither is created for osx-64).
   - geneML 1.3.2: python 3.13.18, conda-forge TensorFlow 2.21.0 (`cpu_py313*`), keras 3.15.1, numpy 2.5.4, numba 0.68.0, biopython 1.88, enlighten 1.14.1, psutil 7.2.2, bioconda helperlibs 0.2.2; the wheel (2,684,228 bytes, sha256 `be7f44e3…`) is installed by the post-deploy script with `--no-deps --require-hashes`.
   - Tiberius v2.0.9: python 3.12.16, conda-forge TensorFlow **2.19.1** (`cpu_py312*`), keras 3.15.1, numpy 2.5.4 and the rest of the solver's choice; the tag's source archive (86,013,179 bytes, sha256 `7a53c0f9…`), bricks2marble 0.1.3 and hidten 1.0.0 are installed hash-checked, `--no-deps --no-build-isolation` (the eggNOG pattern; hatchling is in the env).
   - **Per-platform TensorFlow pins: not needed, and why.** The card expected pip pins per platform because the documented install pulls Linux-only `nvidia-*-cu12` wheels. conda-forge builds TensorFlow for osx-arm64 and linux-64 with the same version, so one spec serves both. conda-forge has no 2.20, which the maintainers' Mac ran: on a 60 kb fragment of NC_007194.1 (`fungi`, 14 genes, macOS arm64) PyPI's 2.20.0 and conda-forge's 2.19.1 wrote **byte-identical** GFF3, GTF, protein and coding files (one input; T550's fixtures will compare on more).
2. **Assets.** `gene_prediction/tiberius.py` (`bootstrap_tiberius`, `funsuite setup --tools tiberius`, `funsuite bootstrap-tiberius`): `fungi.tar.gz` (29,803,826 bytes, sha256 `4a309a63…`, as the card recorded), then `fungi/weights.h5` (32,204,736 bytes, `b8be8c45…`, as recorded), `model_config.json`, `model_layers.json`, plus the tag's `model_cfg/fungi.yaml` and `LICENSE` fetched from the pinned commit, all in `third_party/tiberius` (`FUNSUITE_TIBERIUS_DIR`).
   - **`resolve_weight_download`, read at the tag:** with `--model_cfg`, `run_tiberius` calls it, and it downloads `weights_url` when `<site-packages>/../model_weights/<name>` is missing. With `--model <dir>` `config` stays empty and the call is skipped. Every run therefore uses `tiberius_model_arguments()`: `--model <root>/fungi --seq_len 100080 --no_softmasking` (the configuration's `default_seq_len` and `softmasking`, read from the pinned `fungi.yaml`), never `--model_cfg`. T550 should run `python -m tiberius.main --genome <sample>.fa.gz …` with them (`tiberius.py` at the repository root is the Singularity launcher, not installed).
   - **The no-network proof.** Unit: the sockets, DNS and `urlopen` are closed for the installer, the argument builder and both pre-flights. Integration (`TestTheRealTools`): the real Tiberius runs on the T546 synthetic sequence (gzip, so no "clamping seq_len") with the network denied by `sandbox-exec`, and nothing appears in the package's neighbour `model_weights`. Done by hand on a 60 kb fragment too (exit 0, 37 s).
3. **Health.** `check_tool_health("geneml")` / `("tiberius")`: interpreter, `geneml` command, every package at its pinned version (Tiberius' version string `2.0.9` among them), unmet requirements, and the model files by **size**. `funsuite setup` and `--check-only` also compare the **sha256** (`setup_tools.DEEP_SHA256_CHECKS`, used by `verify_tool`). A deleted `weights.h5` fails naming `funsuite setup --tools tiberius`.
   - geneML's bundled model is `geneml/models/geneML_default.keras`, a file of the wheel: 3,146,286 bytes, sha256 `a9d45118…`. **Verified identical in the 1.3.1 and 1.3.2 wheels** (both downloaded and hashed). It is checked inside the installed package, so geneML needs no asset directory and no `bootstrap-geneml`.
4. **Licences.** `NOTICE` and `docs/third_party_licenses.md` (§3.3, §3.4): geneML GPL-3.0-only (the wheel's LICENSE; run only as a separate process), Tiberius MIT, bricks2marble and hidten MIT, TensorFlow and Keras Apache-2.0, numba BSD-2-Clause, enlighten MPL-2.0, helperlibs GPL-3.0 (the environments' conda-meta). **The Tiberius weights' licence is not stated** (no licence file in the archive; `fungi.yaml`, `model_cfg/README.md` and the README name none): setup prints the notice, `NOTICE` section 4 lists it, flagged for decision 13's review, and the question to the authors is drafted as `docs/third_party_licenses.md` §7.5 (not sent).
5. **Registries.** `STEP_TOOL_ORDER["gene_prediction"] = ["geneml", "tiberius"]` (`base.py`; no `BaseTool` is registered: those are Step 1 mining tools, and the chemical-structure step lists its tools the same way); `gene_prediction.STRATEGY_TOOLS` and `required_tools_for_step("gene_prediction", strategy=…)` (`geneml`, `tiberius`, `combined` = both so far; `None` = nothing, so `funsuite gene-prediction --check-input` still needs no tool; an unknown strategy is a `ValueError`). Two `SetupStep`s (installed by every `funsuite setup`: opt-in governs running, never installing), `KNOWN_TOOLS`, and the `bootstrap-tiberius` command.

**Files** beyond the card's list: `gene_prediction/geneml.py`, `gene_prediction/tiberius.py` and `gene_prediction/assets.py` (the setup/pre-flight side; T549 and T550 add their runners to the first two), `gene_prediction/__init__.py`, `cli.py` (`bootstrap-tiberius` only), `README.md`, `CLAUDE.md`, `docs/gene_prediction.md` §4.1, `tests/test_setup.py`, `tests/test_workflow_patterns.py`, `tests/test_log_directory.py`.

**Measured (macOS 27.2, arm64, 2026-10-29, under the user's own load)**

| | Download | Env on disk | A 60 kb fragment, 2 to 3 threads |
| --- | --- | --- | --- |
| `funsuite-geneml` | 612 MB | 3.4 GB | 50 s wall, 22 genes with 36 transcripts (`-c 2`) |
| `funsuite-tiberius` | 468 MB (+ 86 MB archive, 30 MB weights) | 2.3 GB | 37 s wall, 14 genes |

**Not verified:** `funsuite setup` itself was not run (the card's rule: only into scratch; each step was run through its own function and `funsuite setup --check-only --tools geneml,tiberius` passed against the scratch environments); the linux-64 environments were solved, not built; the Snakemake rule envs are not involved (no rule yet: T552); nothing compares the output of the two TensorFlow builds of geneML (the geneML build is conda-forge's 2.21.0, the maintainers' was PyPI's 2.21.0 — same release).

**For the user:** `funsuite setup --tools geneml,tiberius` (about 1.1 GB downloaded and 5.7 GB installed; then `conda deactivate && conda activate funsuite-bgc-np` for the stored variables), then `funsuite setup --check-only --tools geneml,tiberius`.

