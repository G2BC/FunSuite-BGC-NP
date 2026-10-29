#!/bin/sh
# `funsuite setup` runs this after creating workflow/envs/tiberius.yaml (env activated); after a manual
# `conda env create -f workflow/envs/tiberius.yaml`, run it once yourself.
# Tiberius v2.0.9 is on neither PyPI nor a conda channel, and two of its dependencies are on PyPI only. pip installs, each checked
# against its pinned sha256 (PyPI's sha256 of the wheels; the source archive of the tag, https://github.com/Gaius-Augustus/Tiberius, tag v2.0.9,
# commit 2562bad, MIT, 86,013,179 bytes, whose hash was the same on two downloads on 2026-10-29):
#   bricks2marble 0.1.3 (Gabriel, MIT; the annotation container Tiberius writes through) and hidten 1.0.0 (MIT; the HMM layer),
#   both pure-Python wheels, and the tag's source archive (`tiberius`, built by hatchling from this environment).
# They are installed WITHOUT dependency resolution (--no-deps: tensorflow, numpy, biopython, requests, pandas, rich, pyyaml, pydantic and
# packaging come from the env file, at the versions it pins; tiberius.py's `from_source` extra would pull tensorflow[and-cuda], whose
# nvidia-*-cu12 wheels exist for Linux only) and without build isolation (hatchling comes from the env file, so nothing else is fetched).
# `pip check` then fails on any requirement of any installed package left unsatisfied. Environment-creation time only, never at run time.
set -eu
requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT
cat > "$requirements" <<'REQ'
bricks2marble @ https://files.pythonhosted.org/packages/58/69/6455a687a234a1128637fa637211c6130e41f8d011972dac1c0ae56bf372/bricks2marble-0.1.3-py3-none-any.whl \
    --hash=sha256:4603d738b153e595fffe79b7189d32d8441ea88d0d0da3472d550d75178e9a8d
hidten @ https://files.pythonhosted.org/packages/f4/80/81f132f00418c487be0994ad55dea842c8fa6d66aafc2c898c55e3c49a84/hidten-1.0.0-py3-none-any.whl \
    --hash=sha256:f979b3bfb311f08cf05cee3c2c7c7e9d7e106fc647d8aeb107d39f0fa15c3a78
tiberius @ https://github.com/Gaius-Augustus/Tiberius/archive/refs/tags/v2.0.9.tar.gz \
    --hash=sha256:7a53c0f991479e272b426488f1f3125fe902994d7f4975bc60df5901c73dfce1
REQ
python -m pip install --no-deps --no-build-isolation --require-hashes -r "$requirements"
python -m pip check
