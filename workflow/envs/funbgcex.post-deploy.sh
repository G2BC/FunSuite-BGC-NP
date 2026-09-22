#!/bin/sh
# Snakemake runs this after creating workflow/envs/funbgcex.yaml (env activated); after a
# manual `conda env create -f workflow/envs/funbgcex.yaml`, run it once yourself.
# funbgcex 1.0.1 pins biopython>=1.85, which cannot resolve with the funsuite pin
# (>=1.78,<1.82, shared with antiSMASH), so it is installed without dependency resolution,
# pinned and hash-checked (PyPI sha256 of the wheel and of the sdist). The packages it
# needs (pandas>=2.2.3, natsort, tensorflow) come from the env file. Environment-creation
# time only, never at run time.
set -eu
requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT
cat > "$requirements" <<'REQ'
funbgcex==1.0.1 \
    --hash=sha256:bf9bea1908d1def20cc8390bc9d8d0ee09d7aa362d546e5ecd04e75dbcc5eefa \
    --hash=sha256:34b3131df6f4009e69637df7827b2354473ebd65710c45b4d9e6d4067f62b71a
REQ
python -m pip install --no-deps --require-hashes -r "$requirements"
