# T662 · Snakemake's rule environments of cassis and icsbgc build on Linux

**Status:** todo

**Feature:** installation (Snakemake rule environments, `workflow/envs/cassis.yaml`, `icsbgc.yaml` and their post-deploy scripts)

## Why

T658 made the named environments `funsuite-cassis` and `funsuite-icsbgc` build on Linux: `setup_envs.run_post_deploy` gives a post-deploy script that runs `cpanm` the two things conda-forge's perl 5.32.1 needs to compile XS modules there (`PREFIX`, which `Config.pm` reads when `$CC` is empty and dash, the `/bin/sh` of Ubuntu, exports no `$_`, and a directory on `CPATH` with a one-line `xlocale.h`).

**Snakemake's own copies** of the two environments (`<repo>/.snakemake/conda/<hash>`: `funsuite setup` phase 3, `prebuild_snakemake_env`, and `snakemake --use-conda`) are not covered: Snakemake runs the post-deploy script itself (`sh <script>` in the activated environment, `snakemake/deployment/conda.py`, `execute_deployment_script`) with an environment FunSuite does not control, so on Linux the `bgc_mining` rules `cassis_mining` and `icsbgc_mining` fail at environment creation with `fatal error: sys/types.h: No such file or directory`. The batch on the EBC workstation does not use them (`funsuite setup --skip-snakemake-envs`; the web job API never runs Snakemake).

## Task

Make a Linux host build Snakemake's copies of `cassis.yaml` and `icsbgc.yaml` (and run a Snakemake `bgc_mining` job on a tiny sample there), without moving the macOS bytes. Options: set `PREFIX` and `CPATH` in the process that runs `snakemake --conda-create-envs-only` (it does not know the prefix Snakemake chooses: `CC` or `$_` cannot be set from outside either); or put `PREFIX=${CONDA_PREFIX}` (and the header) in the two scripts, which renames both environments' hashes on every host (a Mac must run `funsuite setup` again; decide with the user). `funsuite setup --check-only` already verifies the named environments only.

## Board review (2026-11-04)

A Linux twin spec and post-deploy script picked by the rule at parse time (the `helixer_linux.yaml` way) would leave the macOS bytes and every Mac's env hashes alone; prefer it to editing the two scripts. If T450 changes env files anyway, do this in the same batch so hosts rebuild once.
