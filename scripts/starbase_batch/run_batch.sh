#!/bin/zsh
# FunSuite-BGC-NP over the curated Starbase Starships, one Starship at a time with every CPU, DeepTMHMM2 left out (README.md beside this file).
# A failed Starship is recorded in failed.tsv and the batch goes on; run this script again to resume (completed and failed Starships are skipped,
# --retry-failed runs the failed ones again). Options are batch_driver.py's: run_batch.sh --help
#
# Set the Starbase GenBank export folder once per shell, then run (never put a "#" comment on a command line: interactive zsh passes it on):
#   export STARBASE_EXPORT=/path/to/starbase-0.4.0-pre-genbank
#   scripts/starbase_batch/run_batch.sh --only SSB000003.1
#   nohup scripts/starbase_batch/run_batch.sh > ~/funsuite-batch/batch.out 2>&1 &
# Results go to ~/funsuite-batch/starbase-curated unless --batch-dir names another folder.
# To stop after the running Starship: touch <batch dir>/STOP. At once: kill $(cat <batch dir>/batch.pid). To resume: run again.
set -u
HERE=${0:A:h}
CHECKOUT=${HERE:h:h}

# A fresh activation: the variables 'funsuite setup' stored reach a process only through one (an env already active is left as it was)
eval "$("$HOME/miniforge3/bin/conda" shell.zsh hook)"
while [[ -n ${CONDA_PREFIX:-} ]]; do conda deactivate; done
conda activate funsuite-bgc-np || { echo "cannot activate the funsuite-bgc-np environment"; exit 1; }

echo "FunSuite checkout: $(git -C "$CHECKOUT" log -1 --format='%h %s')$(git -C "$CHECKOUT" status --porcelain --untracked-files=no | grep -q . && echo ' (uncommitted changes)')" >&2
export_args=()
[[ -n ${STARBASE_EXPORT:-} ]] && export_args=(--export "$STARBASE_EXPORT")
exec python -I "$HERE/batch_driver.py" "${export_args[@]}" "$@"
