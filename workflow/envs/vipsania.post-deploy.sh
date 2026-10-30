#!/bin/sh
# `funsuite setup` runs this after creating workflow/envs/vipsania.yaml (env activated); after a manual
# `conda env create -f workflow/envs/vipsania.yaml`, run it once yourself.
# Vipsania 1.1.0 and two of its dependencies are on PyPI only. pip installs their wheels, each checked against its pinned sha256
# (PyPI's sha256 of the pure-Python wheels, verified on 2026-10-29):
#   vipsania 1.1.0 (Krieg and Stanke; MIT; github.com/gaius-augustus/vipsania, tag v1.1.0, commit 62a49aa; 79,107 bytes),
#   bricks2marble 0.1.3 (Gabriel; MIT; the annotation container Vipsania writes through; 63,984 bytes) and
#   hidten 1.0.0 (MIT; the HMM layer; 66,354 bytes).
# They are installed WITHOUT dependency resolution (--no-deps: tensorflow, keras, numpy, pydantic and wandb come from the env file, at the
# versions it pins; `bricks2marble[tf]` and `hidten[tensorflow]` would pull tensorflow[and-cuda], whose nvidia-*-cu12 wheels exist for
# Linux only). `pip check` then fails on any requirement of any installed package left unsatisfied. Environment-creation time only,
# never at run time.
set -eu
requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT
cat > "$requirements" <<'REQ'
bricks2marble @ https://files.pythonhosted.org/packages/58/69/6455a687a234a1128637fa637211c6130e41f8d011972dac1c0ae56bf372/bricks2marble-0.1.3-py3-none-any.whl \
    --hash=sha256:4603d738b153e595fffe79b7189d32d8441ea88d0d0da3472d550d75178e9a8d
hidten @ https://files.pythonhosted.org/packages/f4/80/81f132f00418c487be0994ad55dea842c8fa6d66aafc2c898c55e3c49a84/hidten-1.0.0-py3-none-any.whl \
    --hash=sha256:f979b3bfb311f08cf05cee3c2c7c7e9d7e106fc647d8aeb107d39f0fa15c3a78
vipsania @ https://files.pythonhosted.org/packages/67/ab/ca236cb767afc76175f00075958757c74603f4639f547061a91854bd0ec3/vipsania-1.1.0-py3-none-any.whl \
    --hash=sha256:53ad4af5309f79f488e1ee4ccffa3ff2248aa5ef2952a2c53ae02208d554b2f6
REQ
python -m pip install --no-deps --no-build-isolation --require-hashes -r "$requirements"
python -m pip check
