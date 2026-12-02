#!/bin/sh
# `funsuite setup` runs this after creating workflow/envs/deeploc2.yaml (env activated); after a manual
# `conda env create -f workflow/envs/deeploc2.yaml`, run it once yourself:
#   conda run -n funsuite-deeploc2 sh workflow/envs/deeploc2.post-deploy.sh
# PyPI packages (what the spec's `pip:` section installed before it moved here: an explicit conda package list, which
# Snakemake builds the environment from, carries none). 1 requirements, each `name==version` with the sha256 of every
# file PyPI lists for that version for macOS arm64 and Linux x86-64 (the wheels of this environment's python, and the
# sdist), exactly the set pip had installed in the environment its conda pin was made from. pip installs them WITHOUT
# dependency resolution (--no-deps: the list is complete) and refuses any file whose hash is not listed.
# `scripts/pip_pins.py check --prefix <environment> --script workflow/envs/deeploc2.post-deploy.sh` compares an
# environment with this list; `scripts/pip_pins.py block --prefix <environment>` writes a new one.
# Environment-creation time only, never at run time.
set -eu
python -m pip install --no-deps --require-hashes -r /dev/stdin <<'REQ'
fair-esm==2.0.0 \
    --hash=sha256:7dcb58828a401155d1457d071a03800bd1a50331ddf24ac79ad1dd0f2ea682a2 \
    --hash=sha256:4ed34d4598ec75ed6550a4e581d023bf8d4a8375317ecba6269bb68135f80c85
REQ
python -m pip check
