#!/usr/bin/env bash
# Look at a Linux host BEFORE installing FunSuite-BGC-NP on it: platform, free space, limits, the commands the installation uses and every
# server `funsuite setup` (and a run) talks to. It installs nothing and writes nothing but a scratch directory under the work root.
#
#   scripts/linux_host/check_host.sh <work root>
#
# Exit status 1 when something that the installation needs is missing; the lines say what. The network lines read ONE small part of each
# file or page (a one-byte range request), so a 40 GB download is not started. Reachability is all it measures: a server that answers here
# can still be down tomorrow, and one that is listed as a failure may be fine once the proxy is told about it (https_proxy).
set -u

work_root="${1:-${FUNSUITE_WORK_ROOT:-}}"
[ -n "$work_root" ] || { echo "usage: check_host.sh <work root>" >&2; exit 2; }
failures=0
fail() { echo "  FAIL  $*"; failures=$((failures + 1)); }
ok() { echo "  ok    $*"; }

echo "== platform"
os="$(uname -s)" arch="$(uname -m)"
[ "$os" = Linux ] && [ "$arch" = x86_64 ] && ok "$os $arch" || fail "$os $arch: FunSuite's tool environments are built for linux-64"
glibc="$(ldd --version 2> /dev/null | head -1 | grep -oE '[0-9]+\.[0-9]+$' || true)"
if [ -n "$glibc" ] && [ "${glibc%%.*}" -ge 2 ] && [ "${glibc#*.}" -ge 17 ]; then ok "glibc $glibc (conda-forge needs 2.17 or later)"; else fail "glibc '$glibc'"; fi
[ "$(id -u)" -ne 0 ] && ok "ordinary user $(id -un) (root is not needed and not wanted)" || fail "running as root"
echo "  info  $(nproc) threads, $(awk '/MemTotal/ { printf "%d GB", $2 / 1048576 }' /proc/meminfo 2> /dev/null) of memory; soft open-files limit $(ulimit -Sn) (hard $(ulimit -Hn))"
[ "$(ulimit -Hn)" = unlimited ] || [ "$(ulimit -Hn)" -ge 8192 ] && ok "hard open-files limit allows funsuite-host.sh to raise the soft one" || fail "hard open-files limit $(ulimit -Hn) is under 8192"

echo "== commands the installation uses"
for tool in bash git curl rsync perl python3 tar gzip sha256sum md5sum; do
    command -v "$tool" > /dev/null && ok "$tool" || fail "$tool is not on PATH"
done
for tool in tmux screen gcc make; do
    command -v "$tool" > /dev/null && ok "$tool (optional)" || echo "  info  $tool not found (conda provides its own compiler and make where a build needs them)"
done
# Phobius 1.01 (licensed, optional; card T306) starts '#!/usr/bin/perl -w' and loads these core modules; a minimal Ubuntu has no FindBin (perl-base)
if [ -x /usr/bin/perl ] && /usr/bin/perl -e 'use IPC::Open2; use Fcntl; use POSIX; use FindBin' 2> /dev/null; then
    ok "/usr/bin/perl loads IPC::Open2, Fcntl, POSIX and FindBin (Phobius 1.01 needs them)"
else
    echo "  info  /usr/bin/perl is missing or cannot load IPC::Open2, Fcntl, POSIX and FindBin: Phobius 1.01 (licensed, optional) cannot run here until it can (the package 'perl', not only 'perl-base')"
fi

echo "== disk"
if [ -d "$work_root" ] || mkdir -p "$work_root" 2> /dev/null; then
    free_gb=$(($(df -Pk "$work_root" | awk 'NR == 2 { print $4 }') / 1024 / 1024))
    [ "$free_gb" -ge 500 ] && ok "$work_root: ${free_gb} GB free (a full setup needs about 220 GB at its peak; the installer wants 500)" || fail "$work_root: only ${free_gb} GB free"
    [ -w "$work_root" ] && ok "$work_root is writable" || fail "$work_root is not writable"
else
    fail "$work_root cannot be created"
fi
for dir in "$HOME" /tmp; do
    echo "  info  $dir: $(df -Pk "$dir" | awk 'NR == 2 { printf "%.1f GB free, %s used", $4 / 1048576, $5 }') (never written to once funsuite-host.sh is sourced)"
done

echo "== network (HTTP status; 2xx and 3xx are good)"
scratch="$work_root/tmp/check_host.$$"
mkdir -p "$scratch" 2> /dev/null || scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT
# label | url | what needs it
urls='
conda-forge|https://conda.anaconda.org/conda-forge/linux-64/repodata.json.zst|every environment (setup)
bioconda|https://conda.anaconda.org/bioconda/linux-64/repodata.json.zst|antiSMASH, the helper environments (setup)
pytorch channel|https://conda.anaconda.org/pytorch/linux-64/repodata.json.zst|funsuite-fbgm, funsuite-corefinder (setup)
defaults channel|https://repo.anaconda.com/pkgs/main/linux-64/repodata.json.zst|12 environment specs list `defaults` (setup)
PyPI wheels|https://files.pythonhosted.org/packages/09/fc/847f45be10d5d7e7e190cc970ec9343ade27a63f302bb8b9af1850a4bd7f/geneml-1.3.2-py3-none-any.whl|post-deploy scripts (setup)
CPAN|http://www.cpan.org/authors/id/N/NE/NEILB/Text-Autoformat-1.75.tar.gz|funsuite-cassis, -icsbgc, -smips (setup)
GitHub release asset|https://github.com/conda-forge/miniforge/releases/download/26.9.4-1/Miniforge3-26.9.4-1-Linux-x86_64.sh.sha256|release downloads (setup)
GitHub source archive|https://github.com/usadellab/HelixerPost/archive/77e77102d0ab8affa7046ffc3947e5a065d59fe0.tar.gz|HelixerPost (setup)
crates.io index|https://index.crates.io/config.json|HelixerPost build: cargo (setup)
crates.io crates|https://static.crates.io/crates/itoa/itoa-1.0.9.crate|HelixerPost build: cargo (setup)
Zenodo|https://zenodo.org/api/records/18682178|PARAS models, CUPP, Helixer model (setup)
ESM weights|https://dl.fbaipublicfiles.com/fair-esm/models/esm2_t33_650M_UR50D.pt|ESM-2 for BGC-MAC/MAP, MASPR, ConTP and DeepTMHMM2, 2.6 GB each copy (setup; or copy ~/.cache/torch from the Mac)
GitHub raw files|https://raw.githubusercontent.com/fteufel/DeepTMHMM2/ffccb760dbfd25af978cf3ee0b4955b9f590d9b6/pyproject.toml|DeepTMHMM2: its package and checkpoints (setup)
MIBiG|https://dl.secondarymetabolites.org/mibig/mibig_json_5.0rc1.tar.bz2|MIBiG 5.0rc1 (setup)
eggNOG data|https://data.cgmlab.org/eggnog-mapper/emapper-3.0/data/|eggNOG 7, 46 GB (setup)
KOfam|https://www.genome.jp/ftp/db/kofam/archives/2026-09-01/|KofamScan profiles (setup)
dbCAN|https://dbcan.s3.us-west-2.amazonaws.com/db_v5-2-9_5-5-2026/CAZy.dmnd|run_dbcan databases (setup)
OrthoDB|https://data.orthodb.org/v13/download/odb_data_dump/|Gene Prediction protein evidence, 39 GB (setup)
Gene weights|https://bioinf.uni-greifswald.de/bioinf/tiberius/models/fungi.tar.gz|Tiberius and Vipsania weights (setup)
EBI FTP|https://ftp.ebi.ac.uk/pub/databases/merops/current_release/|MEROPS, Pfam, InterPro data (setup)
UniProt|https://ftp.uniprot.org/pub/databases/uniprot/LICENSE|Swiss-Prot Fungi (setup)
UniProt REST|https://rest.uniprot.org/uniprotkb/P26215.fasta|PHI-base sequences its FASTA lacks, incl. UniParc (setup)
NCBI FTP|https://ftp.ncbi.nlm.nih.gov/pub/taxonomy/taxdump_archive/|NCBI Taxonomy, COG (setup)
ExPASy|https://ftp.expasy.org/databases/enzyme/enzyme.dat|ENZYME (setup)
Gene Ontology|https://release.geneontology.org/2026-08-05/ontology/go-basic.obo|GO (setup)
TCDB|https://www.tcdb.org/|TCDB (setup)
PubChem|https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/aspirin/cids/TXT|curated compound structures (setup)
NCBI E-utilities|https://eutils.ncbi.nlm.nih.gov/entrez/eutils/einfo.fcgi|Gene Prediction host models, MIBiG nuccore, PHI-base NCBI Protein sequences (setup and run)
NCBI Datasets|https://api.ncbi.nlm.nih.gov/datasets/v2/version|Gene Prediction host models (run)
ClassyFire|https://cfb.fiehnlab.ucdavis.edu/|Chemical Classification (run; the step degrades without it)
Deep-PK|https://biosig.lab.uq.edu.au/deeppk/|Bioactivity & Properties (run; the step degrades without it)
'
n=0
while IFS='|' read -r label url need; do
    [ -n "$label" ] || continue
    n=$((n + 1))
    (
        out="$(curl -sS -L -r 0-0 -o /dev/null --max-time 40 --connect-timeout 15 -w '%{http_code} %{time_total}' "$url" 2>&1)"
        echo "$label|$url|$need|$out" > "$scratch/$n.txt"
    ) &
    # at most 8 requests at a time
    while [ "$(jobs -rp | wc -l)" -ge 8 ]; do sleep 0.2; done
done <<< "$urls"
wait
for result in $(ls "$scratch" | sort -n); do
    IFS='|' read -r label url need out < "$scratch/$result"
    code="${out%% *}"
    case "$code" in
        2* | 3*) ok "$(printf '%-22s' "$label") $code  ${out#* }s  $need" ;;
        *) fail "$(printf '%-22s' "$label") ${out:0:80}  $need  <- $url" ;;
    esac
done
if command -v git > /dev/null; then
    if timeout 40 git ls-remote https://github.com/egluckthaler/starfish.git HEAD > /dev/null 2>&1; then
        ok "git over https         github.com (starfish post-deploy, upstream clones)"
    else
        fail "git over https         github.com is not reachable by git (starfish post-deploy, upstream clones)"
    fi
fi

echo
if [ "$failures" -eq 0 ]; then
    echo "check_host.sh: nothing the installation needs is missing."
else
    echo "check_host.sh: $failures problem(s) above. A failed server is only a problem for the tools that use it (the last column)."
    exit 1
fi
