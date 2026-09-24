#!/bin/sh
# Snakemake runs this after creating workflow/envs/funbgcex.yaml (env activated); after a
# manual `conda env create -f workflow/envs/funbgcex.yaml`, run it once yourself.
# funbgcex 1.0.1 is pinned and hash-checked (PyPI sha256 of the wheel and of the sdist) and
# installed WITH dependency resolution: in --require-hashes mode pip refuses to download
# any unhashed dependency, so it installs funbgcex alone when the env file already satisfies
# every requirement upstream declares, and fails otherwise. `pip check` then fails on any
# installed requirement left unsatisfied. Environment-creation time only, never at run time.
set -eu
requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT
cat > "$requirements" <<'REQ'
funbgcex==1.0.1 \
    --hash=sha256:bf9bea1908d1def20cc8390bc9d8d0ee09d7aa362d546e5ecd04e75dbcc5eefa \
    --hash=sha256:34b3131df6f4009e69637df7827b2354473ebd65710c45b4d9e6d4067f62b71a
REQ
python -m pip install --require-hashes -r "$requirements"
python -m pip check
