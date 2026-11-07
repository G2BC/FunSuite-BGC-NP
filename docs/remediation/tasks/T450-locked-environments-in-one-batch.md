# T450 · Locked environments, in one batch with every env-file change already owed

**Status:** done in part (t751-t450-enzyme-repin-and-locked-envs, this commit; board decision 84, "go now"): 23 helper environments of this Mac are pinned (21 osx-arm64, 2 osx-64), `funsuite setup` creates a named environment from its pin and keeps one that already is the pin, the exporter script for the Linux host is written and tested, T487's `diamond==2.2.8` and the four stale comments are made, the docs say it; **not done: pinning any environment Snakemake builds for a rule** (all twelve have a `pip:` section, which an explicit list cannot carry: T754), the Linux pins (made on the Linux host with the script) and the `runtime` resource (no measured times in the repository). Verified: two environments built from their pins (`mmseqs2`; `meme` under Rosetta) and one built by Snakemake from `mmseqs2`'s pin have exactly the pinned packages; `tests/test_env_pins.py` 67 tests with 7 mutants of `setup_envs.py` caught; both `snakemake -n` dry runs exit 0; not run: `funsuite setup`, any Linux command, the post-deploy scripts on a pin-built environment)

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

**What Snakemake does with a pin (read from `snakemake/deployment/conda.py`, 9.27.0, and run).** `Env.pin_file` looks beside the yaml for `<yaml stem>.<conda platform>.pin.txt` (the platform is
`conda info --json`'s, so `osx-64` under `CONDA_SUBDIR=osx-64`, which is how setup builds the Rosetta rule environments); the pin's bytes enter `Env._get_hash` (before the yaml's);
`create()` runs `conda create --quiet --no-default-packages --file <pin> --prefix <env> --yes` and then the post-deploy script, and **only if the pin fails to install** reads the yaml. A real run
(`snakemake --use-conda --conda-create-envs-only` on a one-rule Snakefile whose `conda:` is `mmseqs2.yaml`) printed `Using pinnings from .../mmseqs2.osx-arm64.pin.txt` and built an environment whose
`conda list --explicit --md5` equals the pin line for line (24 packages; `mmseqs version` 18.8cc5c).

**The finding that shapes the card: an explicit list has no PyPI packages.** Snakemake builds the environment from the pin alone, so a spec with a `pip:` section (`-e ../..`, `fair-esm`, `admet-ai`
...) would be built without them. 19 of the 48 specs have one, **including all twelve that Snakemake's rules use** (`admet_ai`, `antismash`, `bgc_mac_map`, `bigscape`, `cassis`, `corefinder`, `fbgm`,
`funbgcex`, `icsbgc`, `mibig_blast`, `raichu`, `starfish`). So the card's task 1 is met for `funsuite setup`'s named helper environments and **for no environment Snakemake builds yet**; the way
on (the pip step in post-deploy scripts, then pins) is card T754. `tests/test_env_pins.py` fails a pin beside a spec with a `pip:` section and
`test_every_snakemake_rule_environment_has_a_pip_section_so_none_is_pinned_yet` says why none is pinned.

**Pins for this Mac** (`scripts/linux_host/export_env_pins.sh` run on it, `conda list -n <env> --explicit --md5`, nothing else; the tool of each environment is `ready` in `funsuite setup --check-only`
run from the main checkout's code with the stored variables, 56 of 59 tools ready; the three not ready, `interproscan`, `smips` and `targetp`, need Docker, which was not running, and none of them
is a pinned environment): `annevo`, `chamois`, `dbcan`, `effectorp`, `eggnog`, `evm`, `funvfpred`, `geneml`, `helixer`, `hitec_macos`, `kcb`, `kofamscan`, `metaeuk`, `minimap2`, `miniprot`, `mmseqs2`,
`npclassifier`, `paras`, `tiberius`, `tsebra`, `vipsania` (osx-arm64) and `meme`, `starfish_toolkit_macos` (osx-64); 2,100 lines in all. **No pin, and why:** 19 specs with a `pip:` section
(`admet_ai`, `antismash`, `bgc_mac_map`, `bigscape`, `cassis`, `cassis_linux`, `classyfire`, `contp`, `corefinder`, `deeploc2`, `fbgm`, `funbgcex`, `icsbgc`, `icsbgc_linux`, `maspr`,
`mibig_blast`, `raichu`, `smips`, `starfish`); `hitec`, `starfish_toolkit`, `helixer_linux` (the Linux specs: the Mac builds `hitec_macos`, `starfish_toolkit_macos`, `helixer`); `interproscan_native`,
`interproscan_signalp`, `interproscan_deeptmhmm2` (native Linux x86-64 only, no environment here); `environment.yml` (the root development environment, not a `workflow/envs/` spec). One package
of `dbcan`'s pin comes from Anaconda's `defaults` channel (`repo.anaconda.com/pkgs/main`, `libtiff`), as its spec lists `defaults`.

**Setup.** `setup_envs.py`: `native_subdir`, `target_subdir`, `pin_file`, `pin_packages`, `installed_packages`; `spec_fingerprint(spec, with_pin=True)` counts the pin byte for byte (a spec with no pin has the
fingerprint it always had); `ensure_tool_env` creates from the pin with `conda create --yes --name N --file PIN` (CONDA_SUBDIR as before) and, if that fails, removes the partial environment and stops setup naming the pin
(the user's answer below); `_is_the_pinned_environment` keeps an existing environment whose recorded fingerprint is the pin-less one and whose conda-meta packages equal the pin. Run on this
Mac's 23 pinned named environments (`$SCR/T450/adopt.py`, read only): all 23 `recorded == the fingerprint without the pin`, `packages_equal` true, so **0 of 23 are rebuilt** by the first
`funsuite setup`; the only named environment that is rebuilt is `funsuite-mibig-blast` (T487's spec change; `$SCR/T450/reasons.py`). Seven mutants of `setup_envs.py` (adoption always, adoption without the
recorded fingerprint, a fingerprint that ignores the pin, creation that ignores the pin, a yaml fallback after a failed pin, the Rosetta platform lost, a pin name without the spec stem) are each caught by `tests/test_env_pins.py`.

**The exporter** (`scripts/linux_host/export_env_pins.sh`, bash 3.2 and 5): one row per spec in `manifest.tsv` (`exported`, or `skipped` with the reason: a `pip:` section, a twin another spec supersedes
on this system, no environment of that name, packages of more than one platform), the pin named by the spec stem and the platform of its packages (noarch-only: the host's), `--list` (no conda),
`--only`, `--system`. It runs `conda --version` and `conda list -n <name> --explicit --md5` and nothing else (a test records every call of a stand-in `conda`). Its twin table equals
`setup_envs.for_host` over `TOOL_ENV_SPECS` for both systems (a test), so a new twin that setup knows and the script does not fails the unit tier. On this Mac: 23 exported, 25 skipped; `--system linux
--list`: 26 candidates.

**For the Linux host** (`docs/linux_host.md` section 4.11): after `funsuite setup --check-only` is green, `scripts/linux_host/export_env_pins.sh --out $W/env-pins`; read `manifest.tsv`; bring the directory
back (`rsync -a "$EBC:$W/env-pins/" env-pins-linux/`); `cp env-pins-linux/*.linux-64.pin.txt workflow/envs/ && git add -f workflow/envs/*.linux-64.pin.txt`; `pytest tests/test_env_pins.py`; commit; run
`funsuite setup` on the host once more (the environments that are the pins are kept). Expected: 26 pins.

**Owed edits, done:** `mibig_blast.yaml` `diamond==2.2.8` with its header (T487; README, `docs/bgc_annotate.md` and `docs/third_party_licenses.md` no longer say it is owed), the `deeploc2.yaml`
comment (the `pkg_resources` boundary is setuptools 82, not 81: stated as T488's card gives it, not re-measured), and the stale `funsuite classify` / `Step 3` wording of `chamois.yaml`, `classyfire.yaml` and
`npclassifier.yaml` (T300). None of the three is a Snakemake rule environment and their parsed specs are unchanged, so only `mibig_blast.yaml` renames anything. T300's other stale env comments
(`admet_ai.yaml:5`, `antismash.yaml:4`, `bgc_mac_map.yaml:12`, `fbgm.yaml:5`, `maspr.yaml:13`, `raichu.yaml:2-3`) are left: each belongs to a rule environment, and editing a comment there renames the
environment on every host. T662 had merged, so item 4 was skipped.

**Task 3, a `runtime` resource: not done.** No rule of `workflow/rules/` sets one, and the repository holds no measured per-rule times: the Starship batch runs through the web job API, not Snakemake, and its
timings are in the batch folders on the hosts, which this session was not given. A card should take them from the v0.2.0 batch records.

**Verified.** Two scratch environments built from their pins with `conda create -p ... --file` (`mmseqs2` osx-arm64; `meme` under `CONDA_SUBDIR=osx-64`): `conda list --explicit --md5` equals the pin, and
`mmseqs version` and (Rosetta) `meme -version` answer; one environment built by Snakemake itself from `mmseqs2.yaml`'s pin: equal. `snakemake -n --configfile .tests/integration/config/config.yaml` and the same
with `.tests/integration/config/gene_prediction.yaml` added: exit 0. `ruff check src workflow tests`: 0. Unit tier (with T751): 13,088 passed, 231 deselected, 3 failed = `test_a_variable_the_package_reads_is_cleared_or_declared_not_a_location` (setup now reads `CONDA_SUBDIR`; declared in `NOT_LOCATIONS`, fixed in the last commit) and the 2 Ctrl-C tests of `tests/test_starbase_batch.py`, which fail only as a background job and pass in the foreground. `snakefmt` and the web gates were not run (no rule file, no `web/` file changed). **Not run:** `funsuite setup`, the post-deploy
scripts on an environment built from a pin (they are the unchanged scripts, but that exact sequence was not run), `snakemake --use-conda` for any real rule, anything on the Linux host.

## Decided after the build (the user, 2026-11-07, board decision 84)

- **A pin that cannot be installed stops setup** ("Fail setup loudly"): `ensure_tool_env` removes the partial environment and raises naming the environment, the pin and
  how to write a new one; it never solves the yaml instead (that would give the host an environment that is not the locked one). Snakemake's own behaviour for its rule
  environments (a warning and the yaml) is Snakemake's, and none of them is pinned yet.
- **T754 later, after November** ("Later, after November"): the 19 specs with a `pip:` section stay unpinned until the next change that rebuilds environments anyway.
