#!/bin/sh
# `funsuite setup` runs this after creating workflow/envs/interproscan_native.yaml (env activated); after a
# manual `conda env create -f workflow/envs/interproscan_native.yaml`, run it once yourself:
#   conda run -n funsuite-interproscan-native sh workflow/envs/interproscan_native.post-deploy.sh
# It installs the member tools of InterProScan 6.0.3.0 that no conda package carries at the version of upstream's own
# Dockerfiles (pipeline/modules/<member>/Dockerfile and pipeline/docker/groovy.Dockerfile at tag 6.0.3.0), each file
# checked against its pinned size and sha256 (src/funsuite_bgc_np/interproscan_native.py is the table these pins are
# kept equal to, tests/test_interproscan_native.py):
#   cath-resolve-hits v0.16.10   (CATH: the release asset the cath image downloads; bioconda has only 0.16.5)
#   rpsbproc                     (CDD: NCBI's RpsbProc-x64-linux.tar.gz, the file of 2019-09-27 the cdd image downloads, behind a launcher)
#   fingerPRINTScan 3.597        (PRINTS: the file of the EBI FTP the fingerprintscan image downloads)
#   sfld_postprocess             (SFLD: the file of the EBI FTP the sfld image downloads)
#   ncoils 2.2.1                 (COILS: ebi-pf-team/ncoils tag 2.2.1, built with `make` exactly as the ncoils image builds it)
#   idrpred 1.0.3                (MobiDB-lite: matthiasblum/idrpred tag 1.0.3, installed as the idrpred image does)
#   Apache Groovy 4.0.27         (ADD_XREFS, REPRESENTATIVE_LOCATIONS: the distribution inside the groovy:4.0.27-jdk17 image
#                                 the groovy image copies; conda-forge has no 4.0.27) with a FunSuite launcher, bin/groovy
# The three files named "unversioned" upstream (rpsbproc, fingerPRINTScan, sfld_postprocess) and the cath-resolve-hits
# release asset were compared byte for byte with the files inside the interpro/* images pinned by
# interproscan.INTERPROSCAN_IMAGE_DIGESTS on 2026-11-02: the sha256 below are the images' own. Environment-creation time
# only, never at run time.
#
# bin/groovy is a FunSuite launcher, not Apache's script. Two of upstream's module scripts (bin/add-xrefs.groovy and
# bin/select-repr-locations.groovy, called by name by the ADD_XREFS and REPRESENTATIVE_LOCATIONS processes) start groovy with
# the classpath /opt/interproscan6/lib, the place the groovy image copies the pipeline's lib/ to. Upstream's files are not
# edited (the clone is shared with the container route): the launcher maps that container path to the lib/ of the clone the run
# uses, which the run names in FUNSUITE_INTERPROSCAN_LIB, and starts Apache's own groovy with this environment's JDK 17.
set -eu

prefix="${CONDA_PREFIX:?CONDA_PREFIX is not set: run this script inside the activated environment}"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# fetch URL DESTINATION SIZE SHA256: download through a .part file and refuse any other size or sha256. A network error (a refused
# connection, a TLS handshake cut short, a server error, a body cut short: the EBI FTP's HTTPS server gives all of these now and then) is
# tried again, five attempts in all, 15, 30, 45 and 60 s apart; a client error (4xx) or a file of another size or sha256 stops at once.
fetch() {
    python - "$1" "$2" "$3" "$4" <<'PY'
import hashlib, http.client, os, sys, time, urllib.error, urllib.request

url, dest, size, sha256 = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
part = dest + ".part"
attempts = 5
for attempt in range(1, attempts + 1):
    digest = hashlib.sha256()
    total = 0
    request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response, open(part, "wb") as out:
            for chunk in iter(lambda: response.read(1 << 20), b""):
                digest.update(chunk)
                total += len(chunk)
                out.write(chunk)
        break
    except (OSError, http.client.HTTPException) as exc:  # URLError and HTTPError are OSErrors
        if os.path.exists(part):
            os.unlink(part)
        if isinstance(exc, urllib.error.HTTPError) and exc.code < 500 or attempt == attempts:
            sys.exit(f"{url}: {exc} (attempt {attempt} of {attempts}): nothing was installed.")
        wait = 15 * attempt
        print(f"{url}: {exc}; trying again in {wait} s (attempt {attempt + 1} of {attempts})", file=sys.stderr, flush=True)
        time.sleep(wait)
if total != size or digest.hexdigest() != sha256:
    os.unlink(part)
    sys.exit(
        f"{url}: {total} bytes with sha256 {digest.hexdigest()}, expected {size} bytes with sha256 {sha256}: "
        "the file changed upstream, so nothing was installed. Review the pins in "
        "src/funsuite_bgc_np/interproscan_native.py and workflow/envs/interproscan_native.post-deploy.sh."
    )
os.replace(part, dest)
PY
}

# cath-resolve-hits v0.16.10 (the CATH image: curl -L -o /opt/cath-tools/cath-resolve-hits <the release asset>; chmod +x)
fetch "https://github.com/UCLOrengoGroup/cath-tools/releases/download/v0.16.10/cath-resolve-hits.ubuntu-20.04" \
    "$work/cath-resolve-hits" 6417184 538a43d60df049a4959cb8a2ca8d704a21b6dbd10c439384aedbdb18bd02b5b7
install -m 755 "$work/cath-resolve-hits" "$prefix/bin/cath-resolve-hits"

# rpsbproc (the CDD image unpacks RpsbProc-x64-linux.tar.gz and puts RpsbProc-x64-linux/ on PATH; rpsbproc.ini sits beside the binary)
fetch "https://ftp.ncbi.nih.gov/pub/mmdb/cdd/rpsbproc/RpsbProc-x64-linux.tar.gz" \
    "$work/RpsbProc-x64-linux.tar.gz" 5368365 eebcffcb629704241f0d8787f7eaf52998d4edc3fc646a2c4544d60892a265b8
tar -xzf "$work/RpsbProc-x64-linux.tar.gz" -C "$work"
mkdir -p "$prefix/opt/rpsbproc"
install -m 755 "$work/RpsbProc-x64-linux/rpsbproc" "$prefix/opt/rpsbproc/rpsbproc"
install -m 644 "$work/RpsbProc-x64-linux/rpsbproc.ini" "$prefix/opt/rpsbproc/rpsbproc.ini"
# The executable links libdw.so.1 and libgomp.so.1 (the cdd image installs libdw1 and libgomp1) and has no RPATH: the launcher lets it find the
# copies of this environment's lib/ (elfutils, libgomp) on any host, and only for this program.
cat > "$prefix/bin/rpsbproc" <<'LAUNCHER'
#!/bin/sh
# FunSuite-BGC-NP launcher of NCBI's rpsbproc for InterProScan 6.0.3.0 without containers (card T656); written by
# workflow/envs/interproscan_native.post-deploy.sh. The executable is NCBI's own, unmodified, in ../opt/rpsbproc/.
here=$(cd "$(dirname "$0")/.." && pwd -P)
LD_LIBRARY_PATH="$here/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" exec "$here/opt/rpsbproc/rpsbproc" "$@"
LAUNCHER
chmod 755 "$prefix/bin/rpsbproc"

# hmmpfam: bioconda's hmmer2 installs HMMER 2.3.2's programs with a "2" suffix (hmmpfam2) so that they do not shadow HMMER 3's; the SMART module
# starts `hmmpfam`, as the smart image's /opt/hmmer2/bin/hmmpfam is named. The same executable (built with threads: --cpu is accepted).
ln -sf hmmpfam2 "$prefix/bin/hmmpfam"

# fingerPRINTScan 3.597 (the fingerprintscan image: curl -L -O <the EBI FTP file>; chmod +x)
fetch "https://ftp.ebi.ac.uk/pub/databases/interpro/databases/prints/fingerPRINTScan" \
    "$work/fingerPRINTScan" 1031783 88518e206d94a6c282058703e98cddd7a9b8219a98ec111e4382bedb10a470cf
install -m 755 "$work/fingerPRINTScan" "$prefix/bin/fingerPRINTScan"

# sfld_postprocess (the sfld image: curl -L -O <the EBI FTP file>; chmod +x)
fetch "https://ftp.ebi.ac.uk/pub/databases/interpro/databases/sfld/sfld_postprocess" \
    "$work/sfld_postprocess" 271024 a8f002fb826eab6a8053379ed2d687819dd237c133ddbabd59825670a295dc59
install -m 755 "$work/sfld_postprocess" "$prefix/bin/sfld_postprocess"

# ncoils 2.2.1 (the ncoils image: curl -L -O .../archive/refs/tags/2.2.1.tar.gz; tar; make; chmod +x), built with the Makefile's own
# flags and this environment's C compiler (the Makefile names `gcc`; conda's compiler package provides $CC)
fetch "https://github.com/ebi-pf-team/ncoils/archive/refs/tags/2.2.1.tar.gz" \
    "$work/ncoils-2.2.1.tar.gz" 17248 bdb794fdd0136e97e80899e29372d177671fa76420a333d959cbaf575e2389bb
tar -xzf "$work/ncoils-2.2.1.tar.gz" -C "$work"
make -C "$work/ncoils-2.2.1" CC="${CC:-gcc}"
install -m 755 "$work/ncoils-2.2.1/ncoils" "$prefix/bin/ncoils"

# idrpred 1.0.3 (the idrpred image: uv pip install idrpred-1.0.3/; no dependencies; its bundled DisEMBL, ESpritz, IUPred, SEG and
# TISEAN executables are package data). pip installs the tag's archive checked against its sha256, WITHOUT dependency resolution
# (the package declares none) and without build isolation (setuptools and wheel come from the env file, so nothing else is fetched).
fetch "https://github.com/matthiasblum/idrpred/archive/refs/tags/1.0.3.zip" \
    "$work/idrpred-1.0.3.zip" 7487683 e479cedd0914ef330e072717d9f440d9da61263358ca519e6126408230cd0da9
cat > "$work/requirements.txt" <<REQ
idrpred @ file://$work/idrpred-1.0.3.zip \\
    --hash=sha256:e479cedd0914ef330e072717d9f440d9da61263358ca519e6126408230cd0da9
REQ
python -m pip install --no-deps --no-build-isolation --require-hashes -r "$work/requirements.txt"
python -m pip check

# Apache Groovy 4.0.27 (conda-forge's groovy has 4.0.24, 4.0.28 and 5.x; the groovy image copies /opt/groovy of groovy:4.0.27-jdk17)
fetch "https://archive.apache.org/dist/groovy/4.0.27/distribution/apache-groovy-binary-4.0.27.zip" \
    "$work/apache-groovy-binary-4.0.27.zip" 30200400 bc917c8bb01b2832f124a7bd63a3c72ba5e83ef7f056650dfd9a2f7944960685
rm -rf "$prefix/opt/groovy-4.0.27"
mkdir -p "$prefix/opt"
unzip -q "$work/apache-groovy-binary-4.0.27.zip" -d "$prefix/opt"
test -f "$prefix/opt/groovy-4.0.27/lib/groovy-4.0.27.jar"

cat > "$prefix/bin/groovy" <<'LAUNCHER'
#!/bin/bash
# FunSuite-BGC-NP launcher of Apache Groovy 4.0.27 for InterProScan 6.0.3.0 without containers (card T656); written by
# workflow/envs/interproscan_native.post-deploy.sh. The module scripts of InterProScan 6 start groovy with the classpath
# /opt/interproscan6/lib, where its groovy image keeps the pipeline's lib/: this maps that path to the lib/ of the pipeline
# clone the run uses (FUNSUITE_INTERPROSCAN_LIB, set by funsuite for every run) and starts Apache's groovy with this
# environment's JDK 17. Nothing of upstream is edited.
set -eu
here=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
container_lib=/opt/interproscan6/lib
if [ -z "${FUNSUITE_INTERPROSCAN_LIB:-}" ] || [ ! -d "$FUNSUITE_INTERPROSCAN_LIB" ]; then
    echo "groovy (FunSuite launcher): FUNSUITE_INTERPROSCAN_LIB must name the lib/ directory of the InterProScan pipeline clone; funsuite sets it for every run." >&2
    exit 2
fi
args=()
for arg in "$@"; do
    args+=("${arg//$container_lib/$FUNSUITE_INTERPROSCAN_LIB}")
done
export GROOVY_HOME="$here/opt/groovy-4.0.27"
export JAVA_HOME="$here/lib/jvm"
exec "$GROOVY_HOME/bin/groovy" "${args[@]}"
LAUNCHER
chmod 755 "$prefix/bin/groovy"
