#!/bin/sh
# `funsuite setup` runs this after creating workflow/envs/geneml.yaml (env activated); after a manual
# `conda env create -f workflow/envs/geneml.yaml`, run it once yourself.
# geneML 1.3.2 is on PyPI only (https://pypi.org/project/geneml/1.3.2/, tag v1.3.2 of https://github.com/hexagonbio/geneML, commit
# 3026e27, GPL-3.0-only): pip installs its wheel (2,684,228 bytes), checked against its pinned sha256, WITHOUT dependency resolution
# (--no-deps: biopython, enlighten, helperlibs, numba, numpy, psutil and tensorflow come from the env file, at the versions it pins).
# `pip check` then fails on any requirement of any installed package left unsatisfied. Environment-creation time only, never at run
# time. The wheel's model, geneml/models/geneML_default.keras, is verified by size and sha256 by `funsuite setup` and the pre-flight.
set -eu
requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT
cat > "$requirements" <<'REQ'
geneml @ https://files.pythonhosted.org/packages/09/fc/847f45be10d5d7e7e190cc970ec9343ade27a63f302bb8b9af1850a4bd7f/geneml-1.3.2-py3-none-any.whl \
    --hash=sha256:be7f44e37603202985844dde493e76a2ae6ca94223cb2c57e614c117f7978b21
REQ
python -m pip install --no-deps --require-hashes -r "$requirements"
python -m pip check
