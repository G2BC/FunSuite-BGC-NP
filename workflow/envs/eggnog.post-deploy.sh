#!/bin/sh
# `funsuite setup` runs this after creating workflow/envs/eggnog.yaml (env activated); after a
# manual `conda env create -f workflow/envs/eggnog.yaml`, run it once yourself.
# eggNOG-mapper v3.0.0-beta6 is on neither PyPI nor bioconda: pip installs the source archive of
# the tag (https://github.com/eggnogdb/eggnog-mapper, tag v3.0.0-beta6, commit b3757a6), checked
# against its pinned sha256, WITHOUT dependency resolution (--no-deps: biopython, psutil and
# xlsxwriter come from the env file) and without build isolation (setuptools and wheel come from the
# env file too, so nothing else is fetched; no Cython, so the pure-Python codec is used). `pip check`
# then fails on any requirement left unsatisfied. Environment-creation time only, never at run time.
set -eu
requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT
cat > "$requirements" <<'REQ'
eggnog-mapper @ https://github.com/eggnogdb/eggnog-mapper/archive/refs/tags/v3.0.0-beta6.tar.gz \
    --hash=sha256:dd01913f7790b2342b7a94b3695254d537986c7226fdb6a42a13e1b3589f5b38
REQ
python -m pip install --no-deps --no-build-isolation --require-hashes -r "$requirements"
python -m pip check
# Upstream's download_eggnog_data.py sets its default data directory, `data/` beside the installed
# eggnogmapper package, BEFORE it reads --data_dir, and stops when that directory does not exist
# (`not a valid directory ".../site-packages/data"`, measured on 3.0.0-beta6 installed with pip; in
# the source checkout upstream documents, `data/` exists). The empty directory makes the installed
# script behave as in that checkout; nothing is written to it (FunSuite always passes --data_dir).
python -c 'import os, eggnogmapper; os.makedirs(os.path.join(os.path.dirname(os.path.dirname(eggnogmapper.__file__)), "data"), exist_ok=True)'
