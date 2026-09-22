#!/bin/sh
# Snakemake runs this after creating workflow/envs/mamba_env.yaml (env activated).
# funbgcex 1.0.1 (biopython>=1.85) and raichu 1.0.2 (biopython==1.76) cannot resolve
# against the funsuite package pin (<1.82, shared with antiSMASH), so both are installed
# without dependency resolution, exactly as `funsuite setup` does after a manual
# `mamba env create`. Their other requirements (pikachu-chem, timeout-decorator via the
# `structure` extra; pandas, natsort, tensorflow) come from the env file.
set -eu
python -m pip install --no-deps "funbgcex>=1.0.1" "raichu>=1.0.2"
