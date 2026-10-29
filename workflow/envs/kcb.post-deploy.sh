#!/bin/sh
# `funsuite setup` runs this after creating workflow/envs/kcb.yaml (env activated); after a manual
# `conda env create -f workflow/envs/kcb.yaml`, run it once yourself.
# python-mibig is on PyPI only as 0.1.0 (2019, before the MIBiG 4 JSON format) and on no conda channel: pip installs the source
# archive of the commit the builder run is pinned to (https://github.com/mibig-secmet/python-mibig, commit df047fe of
# 2026-09-18, the newest commit on 2026-10-29), checked against its pinned sha256, WITHOUT dependency resolution (--no-deps:
# helperlibs and biopython come from the env file) and without build isolation (setuptools and wheel come from the env file
# too, so nothing else is fetched). `pip check` then fails on any requirement left unsatisfied. Environment-creation time
# only, never at run time.
set -eu
requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT
cat > "$requirements" <<'REQ'
python-mibig @ https://github.com/mibig-secmet/python-mibig/archive/df047fe41cae83965ff59b0464c195899062ddc7.tar.gz \
    --hash=sha256:eea6556461b444869e41f83beede1cc353481108bca90eee2a9414a330f2bae9
REQ
python -m pip install --no-deps --no-build-isolation --require-hashes -r "$requirements"
python -m pip check
