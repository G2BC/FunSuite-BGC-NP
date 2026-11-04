#!/bin/sh
# `funsuite setup` runs this after creating workflow/envs/interproscan_deeptmhmm2.yaml (env activated); after a
# manual `conda env create -f workflow/envs/interproscan_deeptmhmm2.yaml`, run it once yourself:
#   conda run -n funsuite-interproscan-deeptmhmm2 sh workflow/envs/interproscan_deeptmhmm2.post-deploy.sh
# It installs what the image interpro/deeptmhmm2:0.1.0-ffccb76 of InterProScan 6.0.3.0 holds that no conda package carries
# (pipeline/modules/deeptmhmm2/Dockerfile at tag 6.0.3.0), each file checked against its pinned size and sha256
# (src/funsuite_bgc_np/interproscan_native.py is the table these pins are kept equal to, tests/test_interproscan_native.py):
#   fair-esm 2.0.0       the wheel from PyPI (conda-forge's fair-esm needs torch-scatter)
#   DeepTMHMM2 package   deeptmhmm2_predictor 0.1.0 at commit ffccb760dbfd25af978cf3ee0b4955b9f590d9b6 of the authors' repository
#                        fteufel/DeepTMHMM2 (the image clones the fork matthiasblum/DeepTMHMM2, branch add-threads-option, and checks out the
#                        same commit, which the authors' pull request #3 merged: the files are the same bytes, compared on 2026-11-04), fetched
#                        file by file from raw.githubusercontent.com at that commit, so a pin never depends on how GitHub compresses an archive
#   checkpoints          the ten files of checkpoints/ at that commit (the image moves them to /opt/deeptmhmm2), compared with the image's by sha256
#   ESM-2 650M           esm2_t33_650M_UR50D.pt and its contact-regression file, the two files fair-esm loads through torch's hub cache
#                        (the image's TORCH_HOME=/opt/torch holds what its test run fetched), compared with the image's by sha256
# Environment-creation time only, never at run time. DeepTMHMM2 is free for academic use (README of fteufel/DeepTMHMM2: "The downloadable version is free
# for academic use. Please inquire for commercial licensing."; InterProScan 6 logs the same notice): docs/third_party_licenses.md section 3.8.
#
# bin/dtm2 is a FunSuite launcher, not the console script pip writes. The module script of InterProScan 6 starts
# `dtm2 --model-dir /opt/deeptmhmm2 ...`, the place the image keeps the checkpoints: upstream's files are not edited (the clone is shared with the container
# route), so the launcher maps that container path to the checkpoints installed here, points TORCH_HOME at the ESM-2 weights installed here and starts
# the package with this environment's interpreter in isolated mode.
set -eu

prefix="${CONDA_PREFIX:?CONDA_PREFIX is not set: run this script inside the activated environment}"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# fetch URL DESTINATION SIZE SHA256: download through a .part file and refuse any other size or sha256; a destination that already
# has the pinned size and sha256 is kept (a rerun does not fetch ESM-2 again).
fetch() {
    python - "$1" "$2" "$3" "$4" <<'PY'
import hashlib, os, sys, urllib.request

url, dest, size, sha256 = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]


def digest_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


if os.path.isfile(dest) and os.path.getsize(dest) == size and digest_of(dest) == sha256:
    sys.exit(0)
part = dest + ".part"
# a 2.6 GB download is retried when the connection fails (a refused size or sha256 is never retried: the file changed upstream)
for attempt in (1, 2, 3):
    digest = hashlib.sha256()
    total = 0
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=120) as response, open(part, "wb") as out:
            for chunk in iter(lambda: response.read(1 << 20), b""):
                digest.update(chunk)
                total += len(chunk)
                out.write(chunk)
        break
    except OSError as exc:  # URLError, a reset or a timeout
        if os.path.exists(part):
            os.unlink(part)
        if attempt == 3:
            sys.exit(f"{url}: {exc} (3 attempts)")
        print(f"{url}: {exc}; trying again ({attempt}/3)", file=sys.stderr)
if total != size or digest.hexdigest() != sha256:
    os.unlink(part)
    sys.exit(
        f"{url}: {total} bytes with sha256 {digest.hexdigest()}, expected {size} bytes with sha256 {sha256}: "
        "the file changed upstream, so nothing was installed. Review the pins in "
        "src/funsuite_bgc_np/interproscan_native.py and workflow/envs/interproscan_deeptmhmm2.post-deploy.sh."
    )
os.replace(part, dest)
PY
}

# fair-esm 2.0.0 (the image's pip install of DeepTMHMM2 pulls it: fair_esm-2.0.0-py3-none-any.whl); no dependencies (the package declares none besides extras)
fetch "https://files.pythonhosted.org/packages/79/26/1cc82571f507b9dae3b36d4242764edc6e4ae9f3f81f44a6382c15fad565/fair_esm-2.0.0-py3-none-any.whl" \
    "$work/fair_esm-2.0.0-py3-none-any.whl" 93125 7dcb58828a401155d1457d071a03800bd1a50331ddf24ac79ad1dd0f2ea682a2
cat > "$work/requirements.txt" <<REQ
fair-esm @ file://$work/fair_esm-2.0.0-py3-none-any.whl \\
    --hash=sha256:7dcb58828a401155d1457d071a03800bd1a50331ddf24ac79ad1dd0f2ea682a2
REQ
python -m pip install --no-deps --require-hashes -r "$work/requirements.txt"

# DeepTMHMM2 at commit ffccb760dbfd25af978cf3ee0b4955b9f590d9b6: the source tree pip builds from, file by file
deeptmhmm2_url=https://raw.githubusercontent.com/fteufel/DeepTMHMM2/ffccb760dbfd25af978cf3ee0b4955b9f590d9b6
# src_file PATH SIZE SHA256
src_file() {
    mkdir -p "$work/DeepTMHMM2/$(dirname "$1")"
    fetch "$deeptmhmm2_url/$1" "$work/DeepTMHMM2/$1" "$2" "$3"
}
src_file README.md 6312 8de34c69c4962632ae23c46c8c0c9806d6713d5fb2cc6a633fdb7cea3fac64a8
src_file deeptmhmm2_predictor/__init__.py 126 f33b1c256ca6ce66485df1ab8dc0b5b218c527457eb307024d9ecdfb061e3cb7
src_file deeptmhmm2_predictor/api.py 15276 657c14e39f8e7d7278addc384e27430304627556aea4d10aa02a074da66d531e
src_file deeptmhmm2_predictor/constants.py 6322 eea14247e84f78f79abc34edeb01bd36687f3da032f2f457065a793fded7d732
src_file deeptmhmm2_predictor/main.py 11852 63d076d081b2ef1bd178dec13f5d079fe363e2588a7bcbf909b636de8c9d8d2e
src_file deeptmhmm2_predictor/model/__init__.py 0 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
src_file deeptmhmm2_predictor/model/container.py 2802 f7d909f2b3406572e10ae7b7bdc345c43477cb4d925970f943c802b5b492847e
src_file deeptmhmm2_predictor/model/crf.py 44646 406428b3637f44f1f0378e18e67954da57470bee94c0bf93aec76283faf66efa
src_file deeptmhmm2_predictor/model/crf_config_with_tp_split_io.py 19807 8eb63a4a335fcc41c604b9786bec0e8536813f0a8265e4aee2f999d1b3425991
src_file deeptmhmm2_predictor/model/lightning_deeptmhmm.py 1632 1a83dcc9e318661acb0195ff8c6c7d4b5b407fb1988fb9e81a892950f2f8601d
src_file deeptmhmm2_predictor/model/lightning_memtype.py 773 883204d493683dfc8aaf3efbef3635ee109457c07c1f0078c63443c10304ff09
src_file deeptmhmm2_predictor/model/torch_deeptmhmm.py 6611 e5b95abcd35897abf46e1452ac72c33f8150b7160ccf9c304ec0f6ff7e9212c5
src_file deeptmhmm2_predictor/model/torch_memtype.py 2584 fb33717963ed4f2db2a4f010a49575ca0e0c005a1bc6ff6426fc7827e28919d6
src_file deeptmhmm2_predictor/utils/__init__.py 0 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
src_file deeptmhmm2_predictor/utils/esm_embed.py 1809 05c2f9464d01370553e4ebf524d615f28b61831e72db663c68394c8525e602eb
src_file deeptmhmm2_predictor/utils/formats.py 1269 9f13c2fc3d40f03213da0abf967c8749eada3299b111f47f223750c71da6e9be
src_file deeptmhmm2_predictor/utils/plotting.py 7224 b6fde91155fac73f5ce796aa741e0c6b29bdf97e5e45f7f7e4249f6014dcf223
src_file deeptmhmm2_predictor/utils/postprocessing.py 7318 a89d1910aa6a61e47305cf8f7533138c7d513a3e4b904872be2e941f871ecfba
src_file deeptmhmm2_predictor/weights.py 2794 b4eb3a40d2ecc48ff8fb2b4b57712c08f213e4b9f89c29b9abf7bfcbf6c37ca2
src_file pyproject.toml 896 9cfa1a6b8f57bc22de6c7c4726fce2156d58f6cc766512be364ec097459fda2b
# the checkpoints (the image: mv DeepTMHMM2/checkpoints/* /opt/deeptmhmm2)
src_file checkpoints/memtype_0.ckpt 1378729 271d08374d0cc77328eba3df279a2a7cdbaac7ac03248cd9b105fdec261510aa
src_file checkpoints/memtype_1.ckpt 1378729 2e758a6e7964dd5293bb9053831486c57671370f05864ae1686c81aebe5a97eb
src_file checkpoints/memtype_2.ckpt 1378729 f8513b413bb3f7f34f741f4ba7a71100798573e20f90fae2659fdea1af55af51
src_file checkpoints/memtype_3.ckpt 1378729 01738ba5a15a48c66946448cbf6728374638b3cc3ce58222cf05296c0ec61231
src_file checkpoints/memtype_4.ckpt 1378729 705cf7ffcb1eba6ee37e9750398241dcd5452ceeee521b5ef9772493de2ed218
src_file checkpoints/topology_0.ckpt 24840821 26a328dd56a2860c1de0df10bd59d2937b77ec44ed6ba87ea32c43babf0c7d4d
src_file checkpoints/topology_1.ckpt 24840821 76ad835b43204b7261d760706810292d927cb4dc17fc2f5555eda75ed16352fb
src_file checkpoints/topology_2.ckpt 24840821 51045cb02b522ff1ff1c16778b6f7a1064136f1f7de3626c0fab015ee6560cd6
src_file checkpoints/topology_3.ckpt 24840821 f55679c10d8e88261d044fff5b3c7133eb9503405662e40708a03ae2ed0d51a5
src_file checkpoints/topology_4.ckpt 24840821 ba86bade6a5da73c66bbf031d6f6ac1d01ed5cdc542ef4c2be1f8919311ec3eb
mkdir -p "$prefix/opt/deeptmhmm2"
for ckpt in "$work"/DeepTMHMM2/checkpoints/*.ckpt; do
    install -m 644 "$ckpt" "$prefix/opt/deeptmhmm2/$(basename "$ckpt")"
done
# the package (the image: pip install --no-cache-dir . ); the requirements it pins are those of the environment file, which pip check verifies
python -m pip install --no-deps --no-build-isolation --no-index "$work/DeepTMHMM2"
python -m pip check

# ESM-2 650M, where fair-esm reads it: TORCH_HOME/hub/checkpoints (the launcher sets TORCH_HOME to $prefix/opt/torch, the image's TORCH_HOME=/opt/torch)
hub="$prefix/opt/torch/hub/checkpoints"
mkdir -p "$hub"
fetch "https://dl.fbaipublicfiles.com/fair-esm/models/esm2_t33_650M_UR50D.pt" \
    "$hub/esm2_t33_650M_UR50D.pt" 2604537549 ea9d0522b335a8778dea6535a65301f10208dece28cd5865482b0b1fc446168c
fetch "https://dl.fbaipublicfiles.com/fair-esm/regression/esm2_t33_650M_UR50D-contact-regression.pt" \
    "$hub/esm2_t33_650M_UR50D-contact-regression.pt" 3687 8ffe6edbd4173dc8d45c2cd5cb27d43aad77ec26b4c768200c58ae1f96693575

cat > "$prefix/bin/dtm2" <<'LAUNCHER'
#!/bin/bash
# FunSuite-BGC-NP launcher of DeepTMHMM2 for InterProScan 6.0.3.0 without containers (card T657); written by
# workflow/envs/interproscan_deeptmhmm2.post-deploy.sh. The module script of InterProScan 6 starts `dtm2 --model-dir /opt/deeptmhmm2 --device cpu
# --threads N --simplify-io <fasta> outdir`, where its image keeps the checkpoints: this maps that path to the checkpoints installed in this environment,
# points TORCH_HOME at the ESM-2 650M weights installed here (nothing is downloaded: fair-esm finds the files in TORCH_HOME/hub/checkpoints) and runs
# the package (deeptmhmm2_predictor.main:main, the entry point of the `dtm2` console script) with this environment's interpreter in isolated mode.
# --threads N also bounds the BLAS and OpenMP thread pools of the process unless the caller set them, so a task given N threads on a shared host uses N.
set -eu
here=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
container_model_dir=/opt/deeptmhmm2
args=()
threads=""
previous=""
for arg in "$@"; do
    [ "$previous" = "--threads" ] && threads="$arg"
    previous="$arg"
    [ "$arg" = "$container_model_dir" ] && arg="$here/opt/deeptmhmm2"
    args+=("$arg")
done
if [ -n "$threads" ]; then
    export OMP_NUM_THREADS="${OMP_NUM_THREADS:-$threads}" MKL_NUM_THREADS="${MKL_NUM_THREADS:-$threads}" OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-$threads}"
fi
export TORCH_HOME="$here/opt/torch"
exec "$here/bin/python" -I -c 'import sys; from deeptmhmm2_predictor.main import main; sys.argv[0] = "dtm2"; sys.exit(main())' "${args[@]}"
LAUNCHER
chmod 755 "$prefix/bin/dtm2"
