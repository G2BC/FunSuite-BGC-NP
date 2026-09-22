#!/bin/sh
# Snakemake runs this after creating workflow/envs/funbgcex.yaml (env activated).
# funbgcex 1.0.1 pins biopython>=1.85, which pip cannot resolve together with the
# funsuite package pin (<1.82, shared with antiSMASH), so it is installed without
# dependency resolution, exactly as `funsuite setup` does in the main environment.
# The packages it needs (pandas>=2.2.3, natsort, tensorflow) come from the env file.
set -eu
python -m pip install --no-deps "funbgcex>=1.0.1"
