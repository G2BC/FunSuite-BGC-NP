#!/bin/sh
# Snakemake runs this after creating workflow/envs/raichu.yaml (env activated); after a
# manual `conda env create -f workflow/envs/raichu.yaml`, run it once yourself.
# raichu 1.0.2 pins biopython==1.76, which cannot resolve with the funsuite pin
# (>=1.78,<1.82, shared with antiSMASH), so it is installed without dependency resolution,
# pinned and hash-checked (PyPI sha256 of the wheel and of the sdist). Its other
# requirements come from the env file. Environment-creation time only, never at run time.
set -eu
requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT
cat > "$requirements" <<'REQ'
raichu==1.0.2 \
    --hash=sha256:bc349c130094eeddcbf45669115d3259aecdb542fb582010a9b22f93a278d873 \
    --hash=sha256:0e0c115a930c42793bdadf5ce11d4a2c83c567827820c855c6dd803ee4a3ba15
REQ
python -m pip install --no-deps --require-hashes -r "$requirements"
