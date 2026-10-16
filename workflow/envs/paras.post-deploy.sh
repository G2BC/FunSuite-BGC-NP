#!/bin/sh
# `funsuite setup` runs this after creating workflow/envs/paras.yaml (env activated); after a
# manual `conda env create -f workflow/envs/paras.yaml`, run it once yourself.
# PARAS / PARASECT (paras 2.0.2, https://pypi.org/project/paras/) is pinned and hash-checked
# (PyPI sha256 of the wheel and of the sdist), as are the two requirements conda does not carry:
# pikachu-chem 1.1.6 (pure Python, on PyPI only) and imblearn 0.0 (the PyPI name paras
# declares; an empty shim whose only content is the name, the package itself is
# conda's imbalanced-learn). The three are installed WITHOUT dependency resolution
# (--no-deps: every other requirement of paras comes from the env file, at the versions it
# pins) and `pip check` then fails on any requirement of any installed package left
# unsatisfied. Environment-creation time only, never at run time.
set -eu
requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT
cat > "$requirements" <<'REQ'
paras==2.0.2 \
    --hash=sha256:9e6f8ca13da3403e12674a3e6d2e710136cbf03d99a93ea91ab837bc8730cec9 \
    --hash=sha256:99b44aae6b5f6b7d1b985c1c6f2cee6c1fee7d1ae3a8458c55956ef7e938229e
pikachu-chem==1.1.6 \
    --hash=sha256:e45f60b4c6e25770fa27897b62be4b752eeb984b1346265a96237c70062a7082 \
    --hash=sha256:e579465d2ed0c0bd40fc4c9a073d428aa56b0e49ed71ebf4bf629d3b06e0a40e
imblearn==0.0 \
    --hash=sha256:d42c2d709d22c00d2b9a91e638d57240a8b79b4014122d92181fcd2549a2f79a \
    --hash=sha256:d8fbb662919c1b16f438ad91a8256220e53bcf6815c9ad5502c518b798de34f2
REQ
python -m pip install --no-deps --require-hashes -r "$requirements"
python -m pip check
