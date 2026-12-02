#!/bin/sh
# `funsuite` builds no environment from workflow/envs/classyfire.yaml (no rule and no setup step uses it); after a manual
# `conda env create -f workflow/envs/classyfire.yaml`, run this script once yourself:
#   conda run -n funsuite-classyfire sh workflow/envs/classyfire.post-deploy.sh
# It installs the funsuite package (editable) from the repository root, two directories above this script's, with pip's dependency
# resolution: the spec is not pinned (no environment of it exists on any host to read a pin from), so the PyPI packages the package
# needs beyond the conda ones resolve to the newest releases the day it is built. Environment-creation time only, never at run time.
set -eu
repo=$(cd -P "$(dirname "$0")/../.." && pwd -P)
python -m pip install -e "$repo"
