#!/bin/sh
# THE LINUX TWIN of helixer.post-deploy.sh (T658; `funsuite setup` runs it for workflow/envs/helixer_linux.yaml on Linux, CondaEnvSpec.linux_file). Two differences, both about
# building HelixerPost on linux-64 (found building it in a linux/amd64 container; the shared script is unchanged and is what macOS runs):
#   * the Cargo.lock is helixer_post_linux.Cargo.lock: the same 43 crates at the same versions as helixer_post.Cargo.lock with `version = 3` in place of `version = 4` (a registry-only
#     lock differs between the two in that line alone), because the rust of helixer_linux.yaml is 1.77.2, the newest that can share an environment with HDF5 1.12.1 on linux-64,
#     and cargo 1.77 does not read a version 4 lock (cargo 1.78 does). Its sha256 is the one pinned below, and cargo checks every crate against the lock's checksums as before;
#   * HDF5_DIR is a private root of symbolic links to the environment's headers and libraries in which H5pubconf.h says `H5_HAVE_DIRECT` is not defined. conda-forge's linux HDF5 is built with
#     the Direct VFD (H5_HAVE_DIRECT 1; the macOS one is not), and hdf5-sys 0.8.1, the crate HelixerPost builds on, then exports `H5Pset_fapl_direct` but not `H5Pget_fapl_direct`, which
#     its hdf5 0.8.1 crate imports: `error[E0432]: unresolved import hdf5_sys::h5p::H5Pget_fapl_direct`. HelixerPost never asks for the Direct VFD; the library it links (and finds through
#     the rpath of the environment's lib/) is the real one, untouched.
# Everything below is the text of helixer.post-deploy.sh. Keep the two in step.
# `funsuite setup` runs this after creating workflow/envs/helixer.yaml (env activated, working directory workflow/envs/); after a manual
# `conda env create -f workflow/envs/helixer.yaml`, run it once yourself from that directory.
# Helixer v0.3.7 is on no package index, its GeenuFF v0.3.2 and dustdas v0.2 dependencies are on none either, and HelixerPost v0.3.0 is a Rust program.
# Nothing here is installed without a checksum:
#   1. pip installs with --require-hashes, --no-deps and --no-build-isolation (setuptools 71.0.4 and wheel come from the env file):
#        tensorflow-addons 0.23.0 (the cp310 wheels for macOS arm64 and Linux x86-64, PyPI's sha256),
#        keras-layer-normalization 0.16.0 and SQLAlchemy 1.3.22 (the sdists; SQLAlchemy is built without its C extension, DISABLE_SQLALCHEMY_CEXT),
#        and three GitHub archives: dustdas v0.2 (d950831), GeenuFF v0.3.2 (702cbf3), Helixer v0.3.7 (d17bb49),
#      WITHOUT dependency resolution: every other requirement comes from the env file at the version it pins (conda-forge's TensorFlow 2.15.0, not
#      PyPI's: tensorflow-addons' custom ops are never loaded by an inference run; `from tensorflow_addons.optimizers import AdamW` is all Helixer imports).
#      HTSeq, which Helixer declares, is imported by helixer/evaluation/rnaseq.py only (RNA-seq evaluation); `pip check` may name it and nothing else.
#   2. HelixerPost v0.3.0 (commit 77e7710, GPL-3.0): the archive is checked against its sha256 and `cargo build --release --locked` compiles it against the
#      env's HDF5 1.12.1 (hdf5-sys 0.8.1 accepts 1.8.5-1.8.21, 1.10.0-1.10.8 and 1.12.0-1.12.1 only) with rustc and cargo of the env file. The archive has no
#      Cargo.lock: helixer_post_linux.Cargo.lock, beside this file, is the one `cargo generate-lockfile` wrote on 2026-10-30 (43 crates) and cargo checks every crate
#      it downloads from crates.io against its checksums. The binary is installed as $CONDA_PREFIX/bin/helixer_post_bin with an rpath to the env's lib/, and the
#      rustc, cargo and lock used are recorded in $CONDA_PREFIX/share/funsuite/helixer_post_build.txt.
# Environment-creation time only, never at run time.
set -eu
prefix="${CONDA_PREFIX:?run this script in the activated funsuite-helixer environment}"
lock_sha256=49eb54f7f8cf12c1f4361f8c133302cc34b316360cc4d2713b01bfacec3564a8
post_url=https://github.com/usadellab/HelixerPost/archive/77e77102d0ab8affa7046ffc3947e5a065d59fe0.tar.gz
post_sha256=710aa75bd789cf8cba7c122db1f12a099fffd03ba18623ebd7e2469c519e24a6
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

python - "$lock_sha256" helixer_post_linux.Cargo.lock <<'PY'
import hashlib, sys
expected, path = sys.argv[1:3]
actual = hashlib.sha256(open(path, "rb").read()).hexdigest()
if actual != expected:
    sys.exit(f"{path} has sha256 {actual}, not the pinned {expected}")
PY

requirements="$work/requirements.txt"
cat > "$requirements" <<'REQ'
tensorflow-addons==0.23.0 \
    --hash=sha256:08b047bd01c0755a4b99d848701853875c42ea6c8c380bcd276195da325abca1 \
    --hash=sha256:0d224e237c11a0185fe1ea5d72e52c9d183a3adc075b4684d904f9b80b4c2579
keras-layer-normalization==0.16.0 \
    --hash=sha256:80d0a9ab54c35179486b99f6940c96b96ca7b8e87b204501bb6bca7dd8216001
SQLAlchemy==1.3.22 \
    --hash=sha256:758fc8c4d6c0336e617f9f6919f9daea3ab6bb9b07005eda9a1a682e24a6cacc
dustdas @ https://github.com/gglyptodon/dustdas/archive/refs/tags/v0.2.tar.gz \
    --hash=sha256:b08f88faad8169469be60ca474edf9f29765502c4bb24ab18a814ab5ba43cfae
geenuff @ https://github.com/weberlab-hhu/GeenuFF/archive/refs/tags/v0.3.2.tar.gz \
    --hash=sha256:fdead94c06e8ffa5ec577b4421abc66082889530290433a8479f9861706b8c68
helixer @ https://github.com/weberlab-hhu/Helixer/archive/d17bb496b8842542590644b2437798711c0125d5.tar.gz \
    --hash=sha256:258009e6ccf9cf9728b2816ec749ce2b3a671bed2dd5cdd1ee07dd82d36e22a5
REQ
DISABLE_SQLALCHEMY_CEXT=1 python -m pip install --no-deps --no-build-isolation --require-hashes -r "$requirements"

# pip check: the only requirement left unmet may be HTSeq (see above)
python -m pip check > "$work/pip_check.txt" 2>&1 || true
unexpected=$(grep -v -e '^No broken requirements found' -e '^helixer 0.3.7 requires htseq, which is not installed\.$' "$work/pip_check.txt" || true)
if [ -n "$unexpected" ]; then
    echo "pip check found requirements that are not met:" >&2
    echo "$unexpected" >&2
    exit 1
fi

# HelixerPost
python - "$post_url" "$post_sha256" "$work/helixerpost.tar.gz" <<'PY'
import hashlib, sys, urllib.request
url, expected, path = sys.argv[1:4]
data = urllib.request.urlopen(url, timeout=120).read()
actual = hashlib.sha256(data).hexdigest()
if actual != expected:
    sys.exit(f"{url} has sha256 {actual}, not the pinned {expected}")
open(path, "wb").write(data)
PY
mkdir "$work/post"
tar -xzf "$work/helixerpost.tar.gz" -C "$work/post" --strip-components=1
cp helixer_post_linux.Cargo.lock "$work/post/Cargo.lock"
hdf5_root="$work/hdf5"
mkdir -p "$hdf5_root/include"
ln -s "$prefix/lib" "$hdf5_root/lib"
for header in "$prefix"/include/*.h; do
    ln -s "$header" "$hdf5_root/include/$(basename "$header")"
done
rm "$hdf5_root/include/H5pubconf.h"
sed 's|^#define H5_HAVE_DIRECT 1$|/* #undef H5_HAVE_DIRECT */|' "$prefix/include/H5pubconf.h" > "$hdf5_root/include/H5pubconf.h"
if grep -q '^#define H5_HAVE_DIRECT' "$hdf5_root/include/H5pubconf.h"; then
    echo "H5pubconf.h still defines H5_HAVE_DIRECT" >&2
    exit 1
fi
(
    cd "$work/post"
    CARGO_HOME="$work/cargo_home" HDF5_DIR="$hdf5_root" RUSTFLAGS="-C link-arg=-Wl,-rpath,$prefix/lib" \
        cargo build --release --locked
)
install -m 755 "$work/post/target/release/helixer_post_bin" "$prefix/bin/helixer_post_bin"
mkdir -p "$prefix/share/funsuite"
{
    echo "HelixerPost v0.3.0, commit 77e77102d0ab8affa7046ffc3947e5a065d59fe0, archive sha256 $post_sha256"
    echo "Cargo.lock sha256 $lock_sha256"
    rustc --version
    cargo --version
    echo "HDF5 $(python -c 'import h5py; print(h5py.version.hdf5_version)')"
} > "$prefix/share/funsuite/helixer_post_build.txt"
# the binary prints its usage and exits 1 when given no arguments (Helixer.py relies on it)
status=0
"$prefix/bin/helixer_post_bin" > "$work/usage.txt" 2>&1 || status=$?
if [ "$status" -ne 1 ] || ! grep -q '^HelixerPost ' "$work/usage.txt"; then
    echo "helixer_post_bin did not print its usage and exit 1 (status $status)" >&2
    exit 1
fi
