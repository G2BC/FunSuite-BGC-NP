# T548 · Setup: geneML and Tiberius helper environments, pinned model assets and licences

**Status:** todo (waits for T543)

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

*Written by the session that runs this card.*
