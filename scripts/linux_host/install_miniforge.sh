#!/usr/bin/env bash
# Install a pinned Miniforge3 into <work root>/miniforge3 on a Linux x86_64 host with no root.
#
#   scripts/linux_host/install_miniforge.sh <work root> [--min-free-gb N]
#
# What it does, and what it never does (docs/linux_host.md):
#   * downloads ONE file, Miniforge3-26.9.4-1-Linux-x86_64.sh, into <work root>/downloads/ (never into
#     /tmp or HOME), and installs it only when its size and sha256 equal the pins below;
#   * installs conda and mamba under <work root>/miniforge3 (the installer runs in batch mode, as the
#     current user, with HOME pointed at <work root>/home for its duration);
#   * never edits ~/.bashrc, ~/.bash_profile, ~/.profile or any other file of your real home: it
#     checks them before and after and stops loudly if one changed;
#   * refuses a work root whose filesystem has less than 500 GB free (a full `funsuite setup` needs
#     about 220 GB at its peak, see docs/linux_host.md; `--min-free-gb` changes the floor, deliberately).
# Idempotent: with the pinned release already installed it only says so.
set -euo pipefail

MINIFORGE_VERSION="26.9.4-1"
MINIFORGE_FILE="Miniforge3-${MINIFORGE_VERSION}-Linux-x86_64.sh"
MINIFORGE_URL="https://github.com/conda-forge/miniforge/releases/download/${MINIFORGE_VERSION}/${MINIFORGE_FILE}"
MINIFORGE_SIZE=128128881
MINIFORGE_SHA256="571b410272cc434f28bc6c5c49ca8ffd4a4d1bcba9f57f1b6baccdb46446cfcc"
DEFAULT_MIN_FREE_GB=500

die() { echo "install_miniforge.sh: $*" >&2; exit 1; }

usage() {
    sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'
    exit "${1:-2}"
}

work_root=""
min_free_gb="$DEFAULT_MIN_FREE_GB"
while [ $# -gt 0 ]; do
    case "$1" in
        -h | --help) usage 0 ;;
        --min-free-gb)
            [ $# -ge 2 ] || die "--min-free-gb needs a number"
            min_free_gb="$2"
            shift 2
            ;;
        -*) die "unknown option $1 (see --help)" ;;
        *)
            [ -z "$work_root" ] || die "one work root only (got '$work_root' and '$1')"
            work_root="$1"
            shift
            ;;
    esac
done
[ -n "$work_root" ] || usage
case "$min_free_gb" in '' | *[!0-9]*) die "--min-free-gb must be a whole number" ;; esac

[ "$(uname -s)" = "Linux" ] && [ "$(uname -m)" = "x86_64" ] \
    || die "this installer is for Linux x86_64 (this host is $(uname -s) $(uname -m)); on macOS use your own Miniforge."
[ "$(id -u)" -ne 0 ] || die "run it as an ordinary user: nothing here needs root, and a root-owned work root defeats the purpose."
for tool in curl sha256sum df awk; do
    command -v "$tool" > /dev/null || die "'$tool' is required and was not found on PATH"
done

case "$work_root" in /*) ;; *) work_root="$(pwd)/$work_root" ;; esac
work_root="${work_root%/}"

# The filesystem the work root lives on: walk up to the first directory that exists.
probe="$work_root"
while [ ! -d "$probe" ]; do probe="$(dirname "$probe")"; done
[ -w "$probe" ] || die "$probe is not writable by $(id -un)"
free_kb="$(df -Pk "$probe" | awk 'NR == 2 { print $4 }')"
free_gb=$((free_kb / 1024 / 1024))
echo "work root:   $work_root (filesystem of $probe)"
echo "free space:  ${free_gb} GB; floor ${min_free_gb} GB"
if [ "$free_gb" -lt "$min_free_gb" ]; then
    die "only ${free_gb} GB free under $probe; a full 'funsuite setup' needs about 220 GB at its peak (third_party 134 GB, torch's cache 10 GB, 35 environments 37 GB, conda's and pip's package caches 37 GB: 180 GB after cleaning them) and the batch outputs come on top. Pick a work root on a bigger disk, or lower the floor on purpose with --min-free-gb."
fi

prefix="$work_root/miniforge3"
mkdir -p "$work_root/downloads" "$work_root/home" "$work_root/tmp"

if [ -x "$prefix/bin/conda" ]; then
    installed="$("$prefix/bin/conda" --version 2> /dev/null || true)"
    echo "already installed: $prefix ($installed); nothing to do."
    echo "next: source $(cd "$(dirname "$0")" && pwd)/funsuite-host.sh $work_root"
    exit 0
fi
[ ! -e "$prefix" ] || die "$prefix exists but is not a Miniforge installation (no bin/conda): remove it, or pick another work root."

# Files of the real home that a careless installer edits: remember them, check them afterwards.
home_files=(.bashrc .bash_profile .profile .bash_login .zshrc .condarc)
before="$(cd "$HOME" 2> /dev/null && for f in "${home_files[@]}"; do if [ -e "$f" ]; then sha256sum "$f"; else echo "absent  $f"; fi; done)"

installer="$work_root/downloads/$MINIFORGE_FILE"
size_of() { wc -c < "$1" | tr -d ' '; }
if [ -f "$installer" ] && [ "$(size_of "$installer")" = "$MINIFORGE_SIZE" ] && [ "$(sha256sum "$installer" | cut -d' ' -f1)" = "$MINIFORGE_SHA256" ]; then
    echo "using the verified download $installer"
else
    echo "downloading $MINIFORGE_URL"
    rm -f "$installer.part"
    curl -fsSL --retry 3 --retry-delay 5 -o "$installer.part" "$MINIFORGE_URL"
    got_size="$(size_of "$installer.part")"
    got="$(sha256sum "$installer.part" | cut -d' ' -f1)"
    if [ "$got_size" != "$MINIFORGE_SIZE" ] || [ "$got" != "$MINIFORGE_SHA256" ]; then
        rm -f "$installer.part"
        die "the download is $got_size bytes with sha256 $got; pinned $MINIFORGE_SIZE bytes and $MINIFORGE_SHA256: not installing (the file was deleted)"
    fi
    mv "$installer.part" "$installer"
fi

echo "installing into $prefix (batch mode, no shell initialisation)"
HOME="$work_root/home" TMPDIR="$work_root/tmp" bash "$installer" -b -p "$prefix" > "$work_root/downloads/miniforge-install.log" 2>&1 \
    || { tail -20 "$work_root/downloads/miniforge-install.log" >&2; die "the installer failed (full log: $work_root/downloads/miniforge-install.log)"; }

after="$(cd "$HOME" 2> /dev/null && for f in "${home_files[@]}"; do if [ -e "$f" ]; then sha256sum "$f"; else echo "absent  $f"; fi; done)"
[ "$before" = "$after" ] || die "a file of your home changed during the installation: compare $(printf '%s ' "${home_files[@]}") with your backups."

"$prefix/bin/conda" --version
"$prefix/bin/mamba" --version | head -1
echo "Your home was not touched ($(printf '%s ' "${home_files[@]}") are as they were)."
echo "next: source $(cd "$(dirname "$0")" && pwd)/funsuite-host.sh $work_root"
