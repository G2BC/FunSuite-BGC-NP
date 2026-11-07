# T754 · Pin the twelve Snakemake rule environments: move their pip step into post-deploy scripts first

**Status:** todo (found by T450, 2026-11-07; no board row) The user, 2026-11-07 (board decision 84): later, after November, with the next change that rebuilds environments anyway.

**Feature:** Reproducibility (environments) · follow-up of T450

Environments · effort L · depends on: T450 (the pins, the exporter, `tests/test_env_pins.py`)

## Why this card exists

T450 added `<spec stem>.<platform>.pin.txt` beside the specs of `workflow/envs/`: Snakemake builds an environment from a pin that sits beside its spec, and `funsuite setup` does the
same for the named environments. It also found that **an explicit package list (`conda list --explicit --md5`) carries conda packages only, and Snakemake builds the environment from
the pin alone** (`snakemake/deployment/conda.py`, `create_env(pin_file, filetype="pin.txt")`; the yaml is read again only if the pin fails to install). A spec whose `pip:` section installs
`-e ../..` (the funsuite package) or PyPI packages would lose both, so T450 pins no spec with a `pip:` section (`tests/test_env_pins.py` fails one).

All twelve specs the Snakemake rules use have a `pip:` section: `admet_ai`, `antismash`, `bgc_mac_map`, `bigscape`, `cassis` (and its Linux twin), `corefinder`, `fbgm`, `funbgcex`, `icsbgc`
(and its Linux twin), `mibig_blast`, `raichu`, `starfish`. Five more specs have one (`classyfire`, `contp`, `deeploc2`, `maspr`, `smips`) and so do the two Linux twins of `cassis` and `icsbgc`, so 19 of the 48 specs are
unpinned. So T450's locked environments help the helper environments `funsuite setup` creates (23 on the Mac), and **not yet a single environment Snakemake builds**.

## Task

1. For each of the twelve rule specs, move the `pip:` section into a `<spec stem>.post-deploy.sh` (Snakemake and `setup_envs.run_post_deploy` both run it after creating the environment; the
   `-e ../..` path is relative to the script's directory `workflow/envs/` in both, as the specs say today), pinning each PyPI package with `==` and, where PyPI offers it, `--require-hashes`
   (the style of `eggnog.post-deploy.sh`, `paras.post-deploy.sh`). Several of the twelve already have a script (`raichu`, `funbgcex`, `cassis`, `icsbgc`, `smips`): extend it.
2. Pin them: `scripts/linux_host/export_env_pins.sh` on the Mac and on the Linux host, after the named environments are rebuilt from the new specs and pass `funsuite setup --check-only`.
3. Check, per spec, that an environment built from the pin plus the post-deploy script equals the one built from the old spec (conda list and `pip freeze`), and that the `-e ../..` install resolves
   to the repository both ways (named environment, and Snakemake's copy under `.snakemake/conda/`).
4. Delete `test_every_snakemake_rule_environment_has_a_pip_section_so_none_is_pinned_yet` from `tests/test_env_pins.py`.

## Notes

Every change to these specs renames the Snakemake environment of the rule (and, if a pin is added, rebuilds it) on every host, so this belongs in a batch with the next release's one `funsuite setup`. The
heavy ones are antiSMASH (its `nrpys` wheel, the Rosetta build) and the torch environments (`bgc_mac_map`, `admet_ai`).
