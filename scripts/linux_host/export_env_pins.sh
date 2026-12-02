#!/usr/bin/env bash
# Export the explicit package list ("pin") of the conda environments of FunSuite-BGC-NP (docs/linux_host.md section 4.11).
#
# Snakemake looks for <spec stem>.<platform>.pin.txt beside each workflow/envs/<spec>.yaml and builds the environment from it with `conda create --file`;
# `funsuite setup` does the same for the named environments. This script writes those files from the environments a host already has and has
# checked (`funsuite setup --check-only`), so the host that tested them is the host the pins describe.
#
# It READS only: for each spec it runs `conda list -n <environment> --explicit --md5` and writes the answer into the output directory. It never
# activates, creates, updates or removes an environment, never installs anything and writes nothing outside --out.
#
# An explicit list carries conda packages only: the PyPI packages and the funsuite package of an environment are installed, pinned and hash-checked, by
# <spec stem>.post-deploy.sh (scripts/pip_pins.py writes and checks them), which Snakemake and `funsuite setup` run after creating the environment from the pin.
#
# What is exported, per spec of workflow/envs/ (status in manifest.tsv):
#   exported    the named environment exists: <stem>.<platform>.pin.txt is its `conda list --explicit --md5`, as conda wrote it. A spec that has no named
#               environment (a rule environment only Snakemake builds: starfish.yaml) is read from Snakemake's own copy of it, the directory
#               <hash>_ of --snakemake-conda that sits beside a <hash>_.yaml identical to the spec.
#   skipped     with the reason: a spec with a `pip:` section (an explicit list cannot carry it, so the environment Snakemake builds from the pin would
#               miss the PyPI packages: the pip step belongs in the post-deploy script), a spec another spec supersedes on this system (the macOS or
#               Linux twin the host does not use), or no environment built from it on this host.
#
# Usage:  scripts/linux_host/export_env_pins.sh [--out DIR] [--specs DIR] [--snakemake-conda DIR] [--system linux|darwin] [--only STEM[,STEM...]] [--list]
#   --out DIR      where the pins and manifest.tsv go (default: ./env-pins; made if need be, never emptied)
#   --specs DIR    the directory of the specs (default: workflow/envs of the checkout this script is in)
#   --snakemake-conda DIR   Snakemake's environment directory (default: .snakemake/conda of the checkout this script is in)
#   --system S     which twins are superseded: linux or darwin (default: from `uname -s`)
#   --only STEMS   export only these specs (their file name without .yaml), comma separated
#   --list         print the decision for every spec (no conda needed) and stop
# Environment:  CONDA_EXE names the conda to ask (default: conda on PATH).
#
# Afterwards, copy the pins into workflow/envs/ of the repository (the Linux ones are made on the Linux host and brought back to the Mac):
#   cp env-pins/*.pin.txt <repository>/workflow/envs/ && git add -f <repository>/workflow/envs/*.pin.txt
# and run `funsuite setup` once on every host (`tests/test_env_pins.py` checks the files you add).
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
out="env-pins"
specs="$here/../../workflow/envs"
snakemake_conda="$here/../../.snakemake/conda"
system=""
only=""
list_only=0

usage() { sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'; }

while [ $# -gt 0 ]; do
    case "$1" in
        --out) out="${2:?--out needs a directory}"; shift 2 ;;
        --specs) specs="${2:?--specs needs a directory}"; shift 2 ;;
        --snakemake-conda) snakemake_conda="${2:?--snakemake-conda needs a directory}"; shift 2 ;;
        --system) system="${2:?--system needs linux or darwin}"; shift 2 ;;
        --only) only="${2:?--only needs spec names}"; shift 2 ;;
        --list) list_only=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "export_env_pins.sh: unknown option $1" >&2; usage >&2; exit 2 ;;
    esac
done

if [ -z "$system" ]; then
    case "$(uname -s)" in
        Linux) system="linux" ;;
        Darwin) system="darwin" ;;
        *) echo "export_env_pins.sh: unsupported system $(uname -s); pass --system linux|darwin" >&2; exit 2 ;;
    esac
fi
case "$system" in linux|darwin) ;; *) echo "export_env_pins.sh: --system must be linux or darwin" >&2; exit 2 ;; esac
[ -d "$specs" ] || { echo "export_env_pins.sh: no spec directory $specs" >&2; exit 2; }

# The twins a system does not use (src/funsuite_bgc_np/setup_envs.py `for_host`, `RULE_ENV_LINUX_TWINS`; tests/test_env_pins.py keeps the two equal).
# "<spec file>:<why>". On Linux the rules build cassis and icsbgc from their twins (cassis_linux.yaml, icsbgc_linux.yaml: the same environment, built by a
# script of its own), so the twins are pinned there too, from the named environments (funsuite-cassis, funsuite-icsbgc): the same packages as the originals'.
superseded() {
    case "$system:$1" in
        linux:helixer.yaml) echo "superseded on Linux by helixer_linux.yaml" ;;
        linux:hitec_macos.yaml) echo "the macOS spec; Linux uses hitec.yaml" ;;
        linux:starfish_toolkit_macos.yaml) echo "the macOS spec; Linux uses starfish_toolkit.yaml" ;;
        darwin:helixer_linux.yaml) echo "the Linux spec; macOS uses helixer.yaml" ;;
        darwin:hitec.yaml) echo "superseded on macOS by hitec_macos.yaml" ;;
        darwin:starfish_toolkit.yaml) echo "superseded on macOS by starfish_toolkit_macos.yaml" ;;
        darwin:cassis_linux.yaml|darwin:icsbgc_linux.yaml) echo "the Linux twin of $(basename "$1" _linux.yaml).yaml; macOS builds the rule environment from the original" ;;
        *) return 1 ;;
    esac
}

has_pip_section() { grep -Eq '^[[:space:]]*-[[:space:]]+pip:[[:space:]]*$' "$1"; }
spec_env_name() { sed -n 's/^name:[[:space:]]*\([^[:space:]#]*\).*/\1/p' "$1" | head -n 1; }
# Snakemake's environment built from this spec: the <hash>_ directory whose copy of the spec is this spec (<hash>_.yaml, which Snakemake keeps when it solved the
# spec) or whose copy of the pin is one of this spec's pins (<hash>_.pin.txt, which it keeps instead when it built from a pin), and whose copy of the post-deploy
# script is this spec's script.
snakemake_prefix() {
    local spec="$1" stem dir pin found
    stem="${spec%.yaml}"
    [ -d "$snakemake_conda" ] || return 1
    for dir in "$snakemake_conda"/*_; do
        [ -d "$dir/conda-meta" ] || continue
        if [ -f "$dir.yaml" ]; then
            cmp -s "$dir.yaml" "$spec" || continue
        elif [ -f "$dir.pin.txt" ]; then
            found=0
            for pin in "$stem".*.pin.txt; do
                [ -f "$pin" ] && cmp -s "$dir.pin.txt" "$pin" && found=1
            done
            [ "$found" -eq 1 ] || continue
        else
            continue
        fi
        if [ -f "$stem.post-deploy.sh" ]; then cmp -s "$dir.post-deploy.sh" "$stem.post-deploy.sh" || continue
        elif [ -f "$dir.post-deploy.sh" ]; then continue; fi
        echo "$dir"; return 0
    done
    return 1
}
sha256_of() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }
wanted() {
    [ -z "$only" ] && return 0
    case ",$only," in *",$1,"*) return 0 ;; *) return 1 ;; esac
}

# A manifest row: spec, environment, status, platform, packages, sha256, pin file, reason.
row() { printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" "$5" "$6" "$7" "$8"; }

if [ "$list_only" -eq 1 ]; then
    for spec in "$specs"/*.yaml; do
        file="$(basename "$spec")"; stem="${file%.yaml}"
        wanted "$stem" || continue
        if why="$(superseded "$file")"; then row "$file" "$(spec_env_name "$spec")" "superseded" "" "" "" "" "$why"
        elif has_pip_section "$spec"; then row "$file" "$(spec_env_name "$spec")" "pip" "" "" "" "" "a pip: section"
        else row "$file" "$(spec_env_name "$spec")" "candidate" "" "" "" "" ""
        fi
    done
    exit 0
fi

conda_cmd="${CONDA_EXE:-conda}"
command -v "$conda_cmd" >/dev/null 2>&1 || [ -x "$conda_cmd" ] || { echo "export_env_pins.sh: conda not found (CONDA_EXE='$conda_cmd'); run it from a conda installation" >&2; exit 2; }

mkdir -p "$out"
manifest="$out/manifest.tsv"
conda_version="$("$conda_cmd" --version 2>&1 | head -n 1 || true)"
{
    printf '# FunSuite-BGC-NP environment pins, exported %s on %s (%s) with %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$(uname -n)" "$system" "$conda_version"
    printf '# Read only: conda list -n <environment> --explicit --md5. Copy the *.pin.txt files into workflow/envs/ of the repository.\n'
    printf 'spec\tenvironment\tstatus\tplatform\tpackages\tsha256\tpin_file\treason\n'
} > "$manifest"

exported=0; skipped=0
tmp="$(mktemp "${TMPDIR:-/tmp}/env-pin.XXXXXX")"
trap 'rm -f "$tmp"' EXIT

for spec in "$specs"/*.yaml; do
    file="$(basename "$spec")"; stem="${file%.yaml}"
    wanted "$stem" || continue
    env_name="$(spec_env_name "$spec")"
    if why="$(superseded "$file")"; then
        row "$file" "$env_name" "skipped" "" "" "" "" "$why" >> "$manifest"; skipped=$((skipped + 1)); continue
    fi
    if has_pip_section "$spec"; then
        row "$file" "$env_name" "skipped" "" "" "" "" "a pip: section: an explicit conda list cannot carry PyPI packages or -e ../.." >> "$manifest"; skipped=$((skipped + 1)); continue
    fi
    if [ -z "$env_name" ]; then
        row "$file" "" "skipped" "" "" "" "" "the spec has no name:" >> "$manifest"; skipped=$((skipped + 1)); continue
    fi
    source_env="$env_name"
    if ! "$conda_cmd" list -n "$env_name" --explicit --md5 > "$tmp" 2>/dev/null; then
        # No named environment: a rule environment only Snakemake builds is read from Snakemake's copy of it.
        if prefix="$(snakemake_prefix "$spec")" && "$conda_cmd" list -p "$prefix" --explicit --md5 > "$tmp" 2>/dev/null; then
            source_env="$(basename "$prefix")"
        else
            row "$file" "$env_name" "skipped" "" "" "" "" "no environment named $env_name on this host and none Snakemake built from this spec (conda list failed)" >> "$manifest"; skipped=$((skipped + 1)); continue
        fi
    fi
    if ! grep -q '^@EXPLICIT' "$tmp"; then
        row "$file" "$env_name" "skipped" "" "" "" "" "conda list --explicit gave no @EXPLICIT list" >> "$manifest"; skipped=$((skipped + 1)); continue
    fi
    # The platform of the pin: the subdirectory of its packages (noarch ones aside); an environment of noarch packages only takes this host's.
    platforms="$(grep -E '^https?://' "$tmp" | sed -E 's#^https?://[^/]+/([^/]+/)*([^/]+)/[^/]+$#\2#' | grep -v '^noarch$' | sort -u || true)"
    case "$platforms" in
        "")
            case "$system:$(uname -m)" in
                linux:aarch64) platform="linux-aarch64" ;;
                linux:*) platform="linux-64" ;;
                darwin:arm64) platform="osx-arm64" ;;
                *) platform="osx-64" ;;
            esac ;;
        *$'\n'*)
            row "$file" "$env_name" "skipped" "" "" "" "" "the packages are built for more than one platform ($(echo "$platforms" | tr '\n' ' '))" >> "$manifest"; skipped=$((skipped + 1)); continue ;;
        *) platform="$platforms" ;;
    esac
    packages="$(grep -c -E '^https?://' "$tmp" || true)"
    pin="$stem.$platform.pin.txt"
    cp "$tmp" "$out/$pin"
    row "$file" "$source_env" "exported" "$platform" "$packages" "$(sha256_of "$out/$pin")" "$pin" "" >> "$manifest"
    exported=$((exported + 1))
done

echo "export_env_pins.sh: $exported pin(s) written, $skipped spec(s) skipped; see $manifest"
if [ "$exported" -gt 0 ]; then
    echo "Copy them into workflow/envs/ of the repository: cp '$out'/*.pin.txt <repository>/workflow/envs/"
fi
