# T556 · Helixer v0.3.7 + HelixerPost v0.3.0 as a default member

**Status:** todo (T543 decided 2026-10-29: Helixer runs in the default)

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

*Written by the session that runs this card.*
