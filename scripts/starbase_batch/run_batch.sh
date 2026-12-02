#!/usr/bin/env bash
# FunSuite-BGC-NP over the curated Starbase Starships, or with --whole-export over every record of the export, DeepTMHMM2 left out (README.md beside
# this file). One Starship at a time with every CPU, or --workers N Starships at a time with --cpus threads each. Works in bash 3.2 (macOS /bin/bash)
# and bash 5 (Linux).
# A failed Starship is recorded in failed.tsv and the batch goes on; run this script again to resume (completed and failed Starships are skipped,
# --retry-failed runs the failed ones again). Options are batch_driver.py's: run_batch.sh --help
#
# Set the Starbase GenBank export folder once per shell, then run (never put a "#" comment on a command line: an interactive shell passes it on):
#   export STARBASE_EXPORT=/path/to/starbase-0.4.0-pre-genbank
#   scripts/starbase_batch/run_batch.sh --only SSB000003.1
#   nohup scripts/starbase_batch/run_batch.sh > ~/funsuite-batch/batch.out 2>&1 &
# On the Linux workstation (README.md, "On a Linux workstation"): --workers 12 --cpus 4 --batch-dir /data/funsuite/funsuite-batch/starbase-curated
# The whole export (README.md, "The whole export"): add --whole-export and name another --batch-dir, with 137 GB or more free on its disk.
# Results go to ~/funsuite-batch/starbase-curated (~/funsuite-batch/starbase-whole-export with --whole-export) unless --batch-dir names another folder.
# To stop after the Starships that run: touch <batch dir>/STOP. At once: kill $(cat <batch dir>/batch.pid). To resume: run again.
set -u
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
CHECKOUT=$(cd "$HERE/../.." && pwd)

# conda: the one the shell was activated from ($CONDA_EXE), else the first on PATH (an absolute path: a shell function named conda is not one), else Miniforge in HOME
conda_exe=${CONDA_EXE:-}
if [ -z "$conda_exe" ] || [ ! -x "$conda_exe" ]; then
    conda_exe=$(command -v conda 2>/dev/null || true)
    case "$conda_exe" in /*) ;; *) conda_exe= ;; esac
fi
if [ -z "$conda_exe" ] || [ ! -x "$conda_exe" ]; then
    conda_exe=$HOME/miniforge3/bin/conda
fi
if [ ! -x "$conda_exe" ]; then
    echo "conda was not found: set CONDA_EXE, put conda on PATH or install Miniforge in $HOME/miniforge3" >&2
    exit 1
fi

# A fresh activation: the variables 'funsuite setup' stored reach a process only through one (an env already active is left as it was).
# conda's activation scripts read variables that may be unset, so 'set -u' is off while they run.
set +u
eval "$("$conda_exe" shell.bash hook)"
deactivations=0
while [ -n "${CONDA_PREFIX:-}" ] && [ "$deactivations" -lt 10 ]; do
    conda deactivate
    deactivations=$((deactivations + 1))
done
conda activate funsuite-bgc-np || { echo "cannot activate the funsuite-bgc-np environment" >&2; exit 1; }
set -u

commit=$(git -C "$CHECKOUT" log -1 --format='%h %s' 2>/dev/null || true)
dirty=
if [ -n "$(git -C "$CHECKOUT" status --porcelain --untracked-files=no 2>/dev/null)" ]; then dirty=' (uncommitted changes)'; fi
echo "FunSuite checkout: ${commit:-not a git checkout}$dirty" >&2
export_args=()
if [ -n "${STARBASE_EXPORT:-}" ]; then export_args=(--export "$STARBASE_EXPORT"); fi
exec python -I "$HERE/batch_driver.py" ${export_args[@]+"${export_args[@]}"} "$@"
