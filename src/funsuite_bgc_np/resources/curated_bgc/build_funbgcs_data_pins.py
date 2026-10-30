"""Write ``funbgcex_data_8f01b431.tsv``, the per-file pins of the FunBGCs data repository (card T596, board decision 68, D-C8).

A maintainer script: it needs the network and nothing else runs it. ``funsuite setup --tools curated_bgc`` downloads the commit's
source archive (``https://codeload.github.com/ydmatsd/funbgcex-data/tar.gz/<commit>``, MIT) and keeps from it ``LICENSE``,
``fungal_BGCs/fungal_BGCs.xlsx`` and the 800 GenBank files ``fungal_BGCs/FBGC/FBGC<nnnnn>.gb``, each checked against its size and
sha256 in this file. The ARCHIVE is not pinned: GitHub does not promise the bytes of a generated archive for ever, but the files
of a commit never change, so each file is the pin. The fourth column is the git blob id (SHA-1) of the file, which this script
compares with the one GitHub's tree API gives for the commit, so a pin that is not that commit's file is refused here.

Run from the repository root (``--archive`` reuses a downloaded archive)::

    python src/funsuite_bgc_np/resources/curated_bgc/build_funbgcs_data_pins.py [--archive <tar.gz>] [--check]

``--check`` compares what the commit gives today with the committed file and writes nothing (exit 1 on a difference).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tarfile
import urllib.request
from pathlib import Path

COMMIT = "8f01b4319cb9096a7abbc18bab5a03fe62dc0846"
ARCHIVE_URL = f"https://codeload.github.com/ydmatsd/funbgcex-data/tar.gz/{COMMIT}"
TREE_URL = f"https://api.github.com/repos/ydmatsd/funbgcex-data/git/trees/{COMMIT}?recursive=1"
WANTED = re.compile(r"^(LICENSE|fungal_BGCs/fungal_BGCs\.xlsx|fungal_BGCs/FBGC/FBGC\d{5}\.gb)$")
HERE = Path(__file__).resolve().parent
OUTPUT = HERE / f"funbgcex_data_{COMMIT[:8]}.tsv"
HEADER = "path\tsize\tsha256\tgit_blob_sha1\n"


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
    with urllib.request.urlopen(request, timeout=300) as response:
        return response.read()


def read_archive(path: Path) -> dict[str, bytes]:
    """The wanted files of the archive by their path in the repository (the archive's top directory removed)."""
    found: dict[str, bytes] = {}
    with tarfile.open(path, mode="r:*") as archive:
        for member in archive:
            if not member.isfile():
                continue
            name = member.name.split("/", 1)[1] if "/" in member.name else member.name
            if WANTED.match(name):
                handle = archive.extractfile(member)
                assert handle is not None
                found[name] = handle.read()
    return found


def git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def table(files: dict[str, bytes]) -> str:
    return HEADER + "".join(
        f"{name}\t{len(data)}\t{hashlib.sha256(data).hexdigest()}\t{git_blob_sha1(data)}\n" for name, data in sorted(files.items())
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, help="a downloaded source archive of the commit (else it is downloaded)")
    parser.add_argument("--check", action="store_true", help="compare with the committed file and write nothing")
    parser.add_argument("--no-github-check", action="store_true", help="do not compare the blob ids with GitHub's tree API")
    args = parser.parse_args()
    archive = args.archive
    if archive is None:
        archive = Path(f"funbgcex-data-{COMMIT[:8]}.tar.gz")
        archive.write_bytes(_get(ARCHIVE_URL))
    files = read_archive(archive)
    if sum(1 for name in files if name.startswith("fungal_BGCs/FBGC/")) != 800 or "LICENSE" not in files or "fungal_BGCs/fungal_BGCs.xlsx" not in files:
        print("the archive does not hold the 800 GenBank files, the spreadsheet and the LICENSE", file=sys.stderr)
        return 2
    if not args.no_github_check:
        tree = {item["path"]: item["sha"] for item in json.loads(_get(TREE_URL))["tree"] if item["type"] == "blob"}
        wrong = [name for name, data in files.items() if tree.get(name) != git_blob_sha1(data)]
        if wrong:
            print(f"{len(wrong)} file(s) are not what GitHub's tree of {COMMIT} holds: {wrong[:5]}", file=sys.stderr)
            return 2
    text = table(files)
    if args.check:
        same = OUTPUT.read_text(encoding="utf-8") == text
        print("the committed file is what the commit gives" if same else "the committed file differs from what the commit gives")
        return 0 if same else 1
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUTPUT} ({len(files)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
