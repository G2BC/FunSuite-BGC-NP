# FunSuite-BGC-NP on a shared Linux host whose home and /tmp are small: SOURCE this file (bash), never run it.
#
#   source scripts/linux_host/funsuite-host.sh [<work root>]      # or: export FUNSUITE_WORK_ROOT=<work root>; source ...
#
# It puts EVERYTHING that would otherwise default under $HOME or /tmp under the work root, so a full home
# disk is never touched: the Miniforge installed by install_miniforge.sh (conda and mamba on PATH, `conda
# activate` working), every cache (conda packages, pip, torch, Hugging Face, Keras, numba, matplotlib, cpanm,
# Nextflow, XDG), TMPDIR, and HOME itself (HOME=<work root>/home: the one setting that also catches the tools
# that have no variable of their own, see docs/linux_host.md for the measurement). The real home is kept in
# FUNSUITE_REAL_HOME. It also raises the soft open-files limit to the hard limit, and sources <work root>/private.env (your NCBI API key and
# e-mail) when that file is yours and mode 600, never printing a value. It prints what it set,
# changes no file of your real home, runs nothing else and may be sourced again (twice gives the same shell).
# Set FUNSUITE_HOST_QUIET=1 to silence the summary.
#
# Not for macOS: this is the layout of the shared Linux workstation (docs/linux_host.md).

# ---------------------------------------------------------------------------------------------------------
# The variables set below, with the location each one names under the work root. The unit test
# tests/test_linux_host_profile.py reads this table, so a variable cannot be added to the script without it.
# FUNSUITE_HOST_VARIABLES: <NAME>=<path relative to the work root>
# ---------------------------------------------------------------------------------------------------------
FUNSUITE_HOST_VARIABLES="
HOME=home
TMPDIR=tmp
XDG_CACHE_HOME=cache
XDG_CONFIG_HOME=config
XDG_DATA_HOME=data
XDG_STATE_HOME=state
CONDA_PKGS_DIRS=conda-pkgs
PIP_CACHE_DIR=cache/pip
TORCH_HOME=cache/torch
HF_HOME=cache/huggingface
KERAS_HOME=cache/keras
NUMBA_CACHE_DIR=cache/numba
MPLCONFIGDIR=config/matplotlib
TRITON_CACHE_DIR=cache/triton
PERL_CPANM_HOME=cache/cpanm
PARALLEL_HOME=config/parallel
NXF_HOME=cache/nextflow
NXF_TEMP=tmp
FUNSUITE_NCBI_CACHE_DIR=cache/funsuite/ncbi
"

__funsuite_host_main() {
    local work_root="${1:-${FUNSUITE_WORK_ROOT:-}}"
    local quiet="${FUNSUITE_HOST_QUIET:-0}"

    [ -n "${BASH_VERSION:-}" ] || { echo "funsuite-host.sh: bash only (this shell is not bash)." >&2; return 1; }
    [ "$(uname -s)" = "Linux" ] || { echo "funsuite-host.sh: this profile is for the Linux workstation; on macOS use your normal shell." >&2; return 1; }
    [ -n "$work_root" ] || { echo "funsuite-host.sh: name the work root: 'source ${BASH_SOURCE[0]} <work root>' or export FUNSUITE_WORK_ROOT." >&2; return 1; }
    case "$work_root" in /*) ;; *) echo "funsuite-host.sh: the work root must be an absolute path (got '$work_root')." >&2; return 1 ;; esac
    work_root="${work_root%/}"
    [ -d "$work_root" ] && [ -w "$work_root" ] || { echo "funsuite-host.sh: $work_root is not a writable directory." >&2; return 1; }

    # The real home, remembered once: sourcing again (HOME already redirected) must not forget it.
    if [ -z "${FUNSUITE_REAL_HOME:-}" ] || { [ "$HOME" != "$work_root/home" ] && [ "$HOME" != "${FUNSUITE_WORK_ROOT:-/nonexistent}/home" ]; }; then
        FUNSUITE_REAL_HOME="$HOME"
    fi
    export FUNSUITE_REAL_HOME FUNSUITE_WORK_ROOT="$work_root"

    # TMPDIR must stay short: ANNEVO's PyTorch shared-memory socket (<dir>/torch-shm-dir-XXXXXX/manager.sock)
    # must fit in 108 bytes, and annevo.py falls back to /tmp, the full disk, for a TMPDIR over 60 characters.
    if [ "${#work_root}" -gt 56 ]; then
        echo "funsuite-host.sh: the work root path is ${#work_root} characters; $work_root/tmp would exceed the 60 ANNEVO's socket allows and ANNEVO would fall back to /tmp. Use a shorter work root (a symbolic link is enough)." >&2
        return 1
    fi

    local line name rel path
    local -a created=()
    while IFS= read -r line; do
        [ -n "$line" ] || continue
        name="${line%%=*}"
        rel="${line#*=}"
        path="$work_root/$rel"
        if [ ! -d "$path" ]; then
            mkdir -p "$path" || { echo "funsuite-host.sh: cannot create $path" >&2; return 1; }
        fi
        export "$name=$path"
        created+=("$name=$path")
    done <<< "$FUNSUITE_HOST_VARIABLES"
    chmod 700 "$work_root/tmp" "$work_root/home" 2> /dev/null || true

    # Secrets: <work root>/private.env (export FUNSUITE_NCBI_API_KEY=..., FUNSUITE_NCBI_EMAIL=...) is sourced ONLY when it is a regular file (not a link) owned
    # by you with no permission for group or others (mode 600); anything else is refused with the command that fixes it. A value is never printed:
    # only whether FUNSUITE_NCBI_API_KEY is loaded (docs/linux_host.md, section 4.4).
    local private="$work_root/private.env" private_loaded=0 listing mode owner
    if [ -e "$private" ] || [ -L "$private" ]; then
        listing="$(ls -ldn "$private" 2> /dev/null)"
        read -r mode _ owner _ <<< "$listing"
        if [ "${mode:0:1}" = "-" ] && [ "${mode:4:6}" = "------" ] && [ "$owner" = "$(id -u)" ]; then
            # shellcheck disable=SC1090
            . "$private"
            private_loaded=1
            [ -z "${FUNSUITE_NCBI_API_KEY:-}" ] || export FUNSUITE_NCBI_API_KEY
            [ -z "${FUNSUITE_NCBI_EMAIL:-}" ] || export FUNSUITE_NCBI_EMAIL
        else
            echo "funsuite-host.sh: $private was NOT loaded: it must be a regular file owned by you that group and others cannot read ('chmod 600 $private')." >&2
        fi
    fi

    # conda and mamba from the Miniforge install_miniforge.sh made, on PATH and activatable.
    local prefix="$work_root/miniforge3"
    if [ -x "$prefix/bin/conda" ]; then
        case ":$PATH:" in *":$prefix/condabin:"*) ;; *) PATH="$prefix/condabin:$prefix/bin:$PATH" ;; esac
        export PATH
        # The hook defines the `conda` shell function (`conda activate`); it would also activate `base`, which
        # a shell sourcing this file again from inside an environment must not lose, so it is switched off.
        if ! declare -F conda > /dev/null; then
            # shellcheck disable=SC1090
            eval "$(CONDA_AUTO_ACTIVATE=false "$prefix/bin/conda" shell.bash hook 2> /dev/null)"
        fi
    else
        echo "funsuite-host.sh: no Miniforge at $prefix: run scripts/linux_host/install_miniforge.sh $work_root first." >&2
    fi

    # conda's hook and this file both put condabin on PATH: keep the first of every entry.
    local entry new_path=""
    local -a path_parts
    IFS=: read -r -a path_parts <<< "$PATH"
    for entry in "${path_parts[@]}"; do
        case ":$new_path:" in *":$entry:"*) ;; *) new_path="${new_path:+$new_path:}$entry" ;; esac
    done
    PATH="$new_path"
    export PATH

    # The shared machine's soft limit (1,024 files) is too low for a 4-wide batch: raise it to the hard limit.
    local hard soft
    hard="$(ulimit -Hn)"
    [ "$hard" = "unlimited" ] && hard=1048576
    ulimit -Sn "$hard" 2> /dev/null || true
    soft="$(ulimit -Sn)"

    if [ "$quiet" != "1" ]; then
        echo "FunSuite host profile (work root $work_root)"
        local item
        for item in "${created[@]}"; do echo "  $item"; done
        echo "  FUNSUITE_REAL_HOME=$FUNSUITE_REAL_HOME (your real home: nothing is written there)"
        if [ "$private_loaded" = 1 ] && [ -n "${FUNSUITE_NCBI_API_KEY:-}" ]; then
            echo "  loaded FUNSUITE_NCBI_API_KEY from private.env"
        elif [ -n "${FUNSUITE_NCBI_API_KEY:-}" ]; then
            echo "  FUNSUITE_NCBI_API_KEY is set in the environment"
        else
            echo "  FUNSUITE_NCBI_API_KEY not set"
        fi
        echo "  open files: soft limit $soft (hard $(ulimit -Hn))"
        if command -v conda > /dev/null 2>&1; then echo "  conda: $(command -v conda) ($(conda --version 2> /dev/null))"; fi
        echo "  next: conda activate funsuite-bgc-np   (after 'funsuite setup', open a fresh shell and source this file again)"
    fi
    return 0
}

# A script run instead of sourced cannot change the shell it is run from: say so, change nothing.
if ! (return 0 2> /dev/null); then
    echo "funsuite-host.sh: source it, do not run it: 'source ${BASH_SOURCE[0]} <work root>'." >&2
    exit 1
fi
if __funsuite_host_main "$@"; then
    unset -f __funsuite_host_main
    return 0
fi
unset -f __funsuite_host_main
return 1
