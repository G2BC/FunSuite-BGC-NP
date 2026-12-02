#!/bin/sh
# Snakemake runs this after creating workflow/envs/corefinder.yaml (env activated), and `funsuite setup` runs it after creating the named environment
# funsuite-corefinder; after a manual `conda env create -f workflow/envs/corefinder.yaml`, run it once yourself:
#   conda run -n funsuite-corefinder sh workflow/envs/corefinder.post-deploy.sh
# PyPI packages (what the spec's `pip:` section installed before it moved here: an explicit conda package list, which
# Snakemake builds the environment from, carries none). 14 requirements, each `name==version` with the sha256 of every
# file PyPI lists for that version for macOS arm64 and Linux x86-64 (the wheels of this environment's python, and the
# sdist), exactly the set pip had installed in the environment its conda pin was made from. pip installs them WITHOUT
# dependency resolution (--no-deps: the list is complete) and refuses any file whose hash is not listed.
# `scripts/pip_pins.py check --prefix <environment> --script workflow/envs/corefinder.post-deploy.sh` compares an
# environment with this list; `scripts/pip_pins.py block --prefix <environment>` writes a new one.
# Then the funsuite package itself, editable, from the repository root: two directories above this script's, which is
# workflow/envs/ when `funsuite setup` runs it and <workdir>/.snakemake/conda/ when Snakemake runs its copy. pip builds
# that install with hatchling from PyPI (pip's build isolation: a build tool that stays out of the environment).
# Environment-creation time only, never at run time.
set -eu
repo=$(cd -P "$(dirname "$0")/../.." && pwd -P)
python -m pip install --no-deps --require-hashes -r /dev/stdin <<'REQ'
annotated-types==0.8.0 \
    --hash=sha256:f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0 \
    --hash=sha256:13b2beaad985e05e2d6407ee4c4f35590b11f8d693a258a561055cac8f64cab7
cloudpickle==3.1.2 \
    --hash=sha256:9acb47f6afd73f60dc1df93bb801b472f05ff42fa6c84167d25cb206be1fbf4a \
    --hash=sha256:7fda9eb655c9c230dab534f1983763de5835249750e85fbcef43aaa30a9a2414
joblib==1.6.0 \
    --hash=sha256:3dbbf9f6e4b592a2357b854608e980fe6390d131d7a82f011a377ef2ebef7aba \
    --hash=sha256:2ccc96785b12046c08fd6d55839c12857831b54a3c1673ffadd2f04bfc4eda03
narwhals==2.26.0 \
    --hash=sha256:29326d74f107c347fd1009bd58e38d9f7c7c5b51e6de97bc93dbc325d9038b54 \
    --hash=sha256:6b9cadca82f375c7e4cf584fdc86ca25da54827307a9c58f94547ee6104b82dd
natsort==8.4.0 \
    --hash=sha256:4732914fb471f56b5cce04d7bae6f164a592c7712e1c85f9ef585e197299521c \
    --hash=sha256:45312c4a0e5507593da193dedd04abb1469253b601ecaf63445ad80f0a1ea581
psutil==7.2.2 \
    --hash=sha256:1a7b04c10f32cc88ab39cbf606e117fd74721c831c98a27dc04578deb0c16979 \
    --hash=sha256:076a2d2f923fd4821644f5ba89f059523da90dc9014e85f8e45a5774ca5bc6f9 \
    --hash=sha256:0746f5f8d406af344fd547f1c8daa5f5c33dbc293bb8d6a16d80b4bb88f59372
pydantic==2.13.5 \
    --hash=sha256:346a034f080da3755d8e9cb5e00e8b07de1d39e4f6e2c87d8ab7cafa0b269a73 \
    --hash=sha256:51a9c5f7b2f8e636f04c6cada605d9b6a3bf1348fdf945a3d8869b19bba0ee08
pydantic-core==2.46.5 \
    --hash=sha256:a39ac25a9a2fa4072efdb429833c4a4c8009a51ff9eea3eeae131713cd27991e \
    --hash=sha256:0fc5be0abd4a407e200d844b404e33639a554e7bd0d448e7b9ae181be4789ac2 \
    --hash=sha256:10416c15b8839ecc4ef4d0885da76da6fd0f67333a0eb8aff6d93c4b8f2910fc
pygustus==0.8.3 \
    --hash=sha256:b70303cba0099087be468d41ae2612be98c906b0dcc630a1b35764dd38ced707 \
    --hash=sha256:a81ed4c56f8c2fa76580170069e82576caacf81ecd76b06cda6a0ef1983823cc
pyhmmer==0.12.3 \
    --hash=sha256:fbb25f62b33cbf30aab6dafb4c9f5ffffa110960646846aafea64f3cb7675c26 \
    --hash=sha256:60ac192f3ce69d410e3b0a222715c37a7d5ba0f00091d49b7ce63424071d333c \
    --hash=sha256:0a4b2f5d8c6c106fce8eb77603387aff94ad8ff8ff1c8094f30fb18cb7694d6e
scikit-learn==1.9.1 \
    --hash=sha256:8c14ce41d561f7749f990b41d6703fe02c4669fbc485e598e069e0a1967b488e \
    --hash=sha256:e5d7b18a5b9dca241a74695f3275fa4c895a9dadc72b3d8df5fa9d1083c9b83e \
    --hash=sha256:629cada3e33e2b9bf376cdc7614a47a4140b8aedc1d836579e359736fbd82977
scipy==1.17.1 \
    --hash=sha256:fcb310ddb270a06114bb64bbe53c94926b943f5b7f0842194d585c65eb4edd76 \
    --hash=sha256:cc90d2e9c7e5c7f1a482c9875007c095c3194b1cfedca3c2f3291cdc2bc7c086 \
    --hash=sha256:02ae3b274fde71c5e92ac4d54bc06c42d80e399fec704383dcd99b301df37458 \
    --hash=sha256:95d8e012d8cb8816c226aef832200b1d45109ed4464303e997c5b13122b297c0
threadpoolctl==3.7.0 \
    --hash=sha256:cd8b60b5641b45c67bbf73c64c843235fc2d8a480c87389f52f5dbee893b86be \
    --hash=sha256:61348cfb77d53b9242e0017029244b559b810c142ced65b4e21eeca1843959a7
typing-inspection==0.4.4 \
    --hash=sha256:65b8397ba37ccbce054456aaccddfc91e6e3083c92824df348d96ca832f3f147 \
    --hash=sha256:547274fa6b0a561ccf549cc9524b999a578e737d015d8709d021f9d0d13bea47
REQ
python -m pip install --no-deps -e "$repo[corefinder]"
python -m pip check
