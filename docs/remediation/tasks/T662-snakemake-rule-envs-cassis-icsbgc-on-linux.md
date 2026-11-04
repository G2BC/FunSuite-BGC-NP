# T662 · Snakemake's rule environments of cassis and icsbgc build on Linux

**Status:** done (t662-snakemake-cassis-icsbgc-envs-linux; the branch's single commit; built in a linux/amd64 container: the original cassis spec fails under Snakemake with `sys/types.h`, both Linux twins build through `prebuild_snakemake_env`, and one real `snakemake --use-conda` `cassis_mining` job ran with the `onstart` pre-flight; macOS resolves the original files with the same Snakemake environment hash as before; not run: an `icsbgc_mining` job (needs the antiSMASH databases), the real EBC host)

**Feature:** installation (Snakemake rule environments, `workflow/envs/cassis.yaml`, `icsbgc.yaml` and their post-deploy scripts)

## Why

T658 made the named environments `funsuite-cassis` and `funsuite-icsbgc` build on Linux: `setup_envs.run_post_deploy` gives a post-deploy script that runs `cpanm` the two things conda-forge's perl 5.32.1 needs to compile XS modules there (`PREFIX`, which `Config.pm` reads when `$CC` is empty and dash, the `/bin/sh` of Ubuntu, exports no `$_`, and a directory on `CPATH` with a one-line `xlocale.h`).

**Snakemake's own copies** of the two environments (`<repo>/.snakemake/conda/<hash>`: `funsuite setup` phase 3, `prebuild_snakemake_env`, and `snakemake --use-conda`) are not covered: Snakemake runs the post-deploy script itself (`sh <script>` in the activated environment, `snakemake/deployment/conda.py`, `execute_deployment_script`) with an environment FunSuite does not control, so on Linux the `bgc_mining` rules `cassis_mining` and `icsbgc_mining` fail at environment creation with `fatal error: sys/types.h: No such file or directory`. The batch on the EBC workstation does not use them (`funsuite setup --skip-snakemake-envs`; the web job API never runs Snakemake).

## Task

Make a Linux host build Snakemake's copies of `cassis.yaml` and `icsbgc.yaml` (and run a Snakemake `bgc_mining` job on a tiny sample there), without moving the macOS bytes. Options: set `PREFIX` and `CPATH` in the process that runs `snakemake --conda-create-envs-only` (it does not know the prefix Snakemake chooses: `CC` or `$_` cannot be set from outside either); or put `PREFIX=${CONDA_PREFIX}` (and the header) in the two scripts, which renames both environments' hashes on every host (a Mac must run `funsuite setup` again; decide with the user). `funsuite setup --check-only` already verifies the named environments only.

## Board review (2026-11-04)

A Linux twin spec and post-deploy script picked by the rule at parse time (the `helixer_linux.yaml` way) would leave the macOS bytes and every Mac's env hashes alone; prefer it to editing the two scripts. If T450 changes env files anyway, do this in the same batch so hosts rebuild once.

## Decided

The board review's recommendation, followed: a Linux twin spec and post-deploy script chosen by the rule when Snakemake is parsed, so the macOS bytes and every Mac's Snakemake environment hashes stay as they are (the user's instruction for this card, 2026-11-04). `smips.yaml` is covered by nothing: no rule uses it.

## Outcome

**What changed.**
- `workflow/envs/cassis_linux.yaml`, `icsbgc_linux.yaml`: the original spec byte for byte under a note. `cassis_linux.post-deploy.sh`, `icsbgc_linux.post-deploy.sh`: the original script with six lines after `set -eu` (`PREFIX="${CONDA_PREFIX:?...}"`, `export PREFIX`, a `mktemp -d` directory with a one-line `xlocale.h` removed by a `trap`, `CPATH` with it first), which is what `setup_envs.perl_xs_build_environment` gives the named environments (T658); the error message of the module check names the twin.
- `setup_envs.RULE_ENV_LINUX_TWINS` and `rule_env_file(env_file, system=sys.platform)`: the Linux twin of a rule environment, the argument itself everywhere else. `workflow/rules/common.smk` imports it and `bgc_mining.smk` writes `conda: rule_env_file("../envs/cassis.yaml")` (and icsbgc's); `prebuild_snakemake_env` builds `rule_env_file(env_file)`; `funsuite setup` prints the file it builds. The named environments (`TOOL_ENVS`, `run_post_deploy`) are untouched.
- Tests: `tests/test_rule_env_linux_twins.py` (the function by platform, the two rules, the pre-build, the twin spec equal to the original under its note, the twin script equal to the original plus the six lines, and the script RUN with stand-in `cpanm` and `perl`: `PREFIX`, the header, `CPATH` kept after the shim, the shim removed, the stop without `$CONDA_PREFIX`); `CONDA_RE` of `test_setup.py` and `test_workflow_patterns.py` accept the function call; `EXPECTED_ENV_EXTRAS` lists the twins; `test_setup.py` and `test_setup_envs_linux.py` follow the host's file / the two new scripts.
- Docs: `docs/linux_host.md` (section 3 item 2, the `--skip-snakemake-envs` bullet, the container measurements, "Not verified"), `CLAUDE.md`, `README.md`, `CHANGELOG.md` (Unreleased, Setup).

**Verified (details and timings in `docs/linux_host.md` section 7).** Container `linux/amd64`, Docker Desktop (Rosetta), `t657-base` image, Miniforge from the volume `t657work` (work in `/work/t662`, kept): `snakemake-minimal` 9.27.0 comes from bioconda, not conda-forge.
- The ORIGINAL `cassis.yaml` through `snakemake --use-conda --conda-create-envs-only`: fails in its post-deploy script, `Installing List::Util failed`, `perl.h:822:10: fatal error: sys/types.h: No such file or directory` (the card's error, reproduced; note a Snakemake env must be built under `<workdir>/.snakemake/conda`, the default prefix, for the `-e ../..` of the spec to resolve).
- `prebuild_snakemake_env("cassis.yaml")` and `("icsbgc.yaml")` (what phase 3 runs): both twins built, 1 min 45 s; `snakemake --list-conda-envs` shows the rules resolve to `cassis_linux.yaml` / `icsbgc_linux.yaml` and to the same environment hashes the pre-build made; `List::AllUtils`, `Roman`, `Sys::CpuAffinity`, `Text::Autoformat`, `Bio::SeqIO`, `XML::LibXML` load in both, pyhmmer 0.12.3 and `funsuite` import.
- One `cassis_mining` job through Snakemake with its real `onstart` pre-flight (`FUNSUITE_CASSIS_ENV` named the twin): the 60 kb fragment of Af293 chromosome 6 around `gliP` (21 genes), anchor `AFUA_6G09660`, MEME 4.11.2, 4 CPUs, 46 s, `cassis.pl` ran in the twin's perl; with 15 promoter regions it reported no cluster for the anchor (a tiny contig: the point was the perl stack).
- macOS: `snakemake -n --use-conda` on the integration config plans the same jobs; `snakemake --list-conda-envs --conda-prefix <fixed>` gives the same icsbgc environment hash (`a10c7d92...`) on the base's rule files and on the branch's; the cassis and icsbgc `conda:` strings are the original paths there.
- Linux unit tests in the container (`test_rule_env_linux_twins`, `test_setup_envs_linux`, `test_setup`, `test_helixer_runner`, `test_workflow_patterns`, `test_workflow_config`): 572 passed, 2 failed, both because that environment carried no rdkit (`test_setup_verifies_deeppk_offline...`, a ClassyFire pre-flight in `test_workflow_patterns`).

**Not verified.** An `icsbgc_mining` job (its environment builds and loads, but the job needs the antiSMASH databases or `skip_cassis`, which does not exercise the perl stack); the real EBC host; any other rule environment on Linux (only these two run `cpanm`).

**For the card that follows (T450, locked environments).** Snakemake finds a pin file by the spec's name (`<spec stem>.<platform>.pin.txt`), so on Linux the pins of these two environments are `cassis_linux.linux-64.pin.txt` and `icsbgc_linux.linux-64.pin.txt`, and the twin's dependencies must be kept equal to the original's (`tests/test_rule_env_linux_twins.py` fails the day they differ); a hash change of an environment file renames the Snakemake environment, so change the twins together with the originals.
