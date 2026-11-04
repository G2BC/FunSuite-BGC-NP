# T450 · Locked environments, in one batch with every env-file change already owed

**Status:** todo (written in the board review of 2026-11-04, decision 77; the audit's T450, never imported; schedule it after the curated batch: it makes every host run `funsuite setup` again)

**Feature:** Reproducibility (environments)

Environments · effort L · depends on: none · coordinate with: T662 (its Linux twin specs), T300 (three env comments) · audit rows C15, C20

## Why

No environment of `workflow/envs/` is locked: there is no Snakemake `<env>.<platform>.pin.txt`, and specs use lower bounds (e.g.
`workflow/envs/mibig_blast.yaml`: `diamond>=2.1.21`). Any change to an env file renames Snakemake's environment (`Env._get_hash`, `CLAUDE.md`, "Setup &
preflight"), so every host must run `funsuite setup` again; that is why the owed changes wait for one batch:

1. **T487:** `mibig_blast.yaml` `diamond>=2.1.21` -> `diamond==2.2.8`, and its header comment (lines 4-9) saying the exact pin and why: the DIAMOND
   databases of `refhits`, `merops`, `tcdb` and `tf_known_regulators` are searched only by the DIAMOND that built them (`diamond_build_problem`
   already refuses a mismatch). eggNOG's DIAMOND 2.1.24 stays a recorded exception (`docs/bgc_annotate.md` §18 item 2).
2. **T488's deferred C11:** the comment of `deeploc2.yaml` on the `setuptools` / `pkg_resources` boundary (80.9.0 and 81.0.0 ship `pkg_resources`,
   82.0.0 does not: the boundary is >= 82, not >= 81). No pin changes.
3. The three stale env comments of T300 (`chamois.yaml`, `classyfire.yaml`, `npclassifier.yaml` still name `funsuite classify`).
4. T662's Linux twin specs for `cassis` / `icsbgc`, if T662 has not merged by then.

## Task

1. Generate `.pin.txt` files for linux-64 and osx-arm64 (and osx-64 for the Rosetta environments) from environments that pass `funsuite setup
   --check-only`, and make `funsuite setup` and the Snakemake rules use them (Snakemake reads `<env>.<platform>.pin.txt` beside the yaml).
2. Make the owed edits above in the same commit.
3. A `runtime` resource for the heavy rules from measured times (the batch's per-Starship times are in `scripts/starbase_batch/` records).
4. Document in `README.md` and `docs/linux_host.md` that the release needs one `funsuite setup` on every host, and say it in `CHANGELOG.md`.

## Verify

`snakemake -n --configfile .tests/integration/config/config.yaml` · `python -m pytest -m "not integration" -q -k "env or setup"` · on one Mac and on the
Linux host (the user runs it): `funsuite setup --check-only`.

## Outcome

*Written by the session that runs this card.*
