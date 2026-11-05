#!/bin/sh
# `funsuite setup` runs this after creating workflow/envs/funvfpred.yaml (env activated); after a manual
# `conda env create -f workflow/envs/funvfpred.yaml`, run it once yourself.
# tape-proteins 0.5 (Rao et al., "Evaluating Protein Transfer Learning with TAPE", NeurIPS 2019; https://github.com/songlab-cal/tape,
# BSD-3-Clause) is on PyPI only: pip installs its pure-Python wheel (68,928 bytes), checked against its pinned sha256, WITHOUT dependency
# resolution (--no-deps: torch, numpy, scipy, tqdm, tensorboardX, lmdb, boto3, requests, biopython and filelock come from the env file, at
# the versions it pins). `pip check` then fails on any requirement of any installed package left unsatisfied. Environment-creation time
# only, never at run time. TAPE would download the UniRep weights from s3.amazonaws.com on first use: `funsuite setup --tools funvfpred`
# installs them instead (pinned by size and sha256) and the driver points TAPE at the local files.
set -eu
requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT
cat > "$requirements" <<'REQ'
tape_proteins @ https://files.pythonhosted.org/packages/4f/38/f024b4cf2dd843f8d64debb5b2be36b95f1d1d4fc6bd87097adff77aba53/tape_proteins-0.5-py3-none-any.whl \
    --hash=sha256:955e0f49f26418567009be4e762463087b77f6f83725d6255b5ce29093c64502
REQ
python -m pip install --no-deps --require-hashes -r "$requirements"
python -m pip check
