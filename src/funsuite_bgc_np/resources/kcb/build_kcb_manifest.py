"""Write ``mibig_5.0rc1_kcb.tsv``, the content manifest of the KnownClusterBlast data built from MIBiG 5.0rc1 (card T536).
A maintainer script: it needs the network, the ``funsuite-kcb`` helper environment (``FUNSUITE_KCB_ENV``) and the
``funsuite-antismash`` one (``FUNSUITE_ANTISMASH_ENV``, for the DIAMOND of ``proteins.dmnd``), and nothing else runs it.
``funsuite setup --tools kcb_mibig5`` builds the same data from the same pinned files and refuses to install a build that
differs from this file in any column, so a source that moved (an NCBI record re-annotated) stops setup loudly instead of
changing the references.

The file has one line per active entry of the pinned ``mibig_json_5.0rc1.tar.bz2``: the entry, its 5.0rc1 version, the route of
its GenBank file (``mibig_gbk_4.0``: MIBiG 4.0's own file, for an entry whose loci are 4.0's; ``ncbi_nuccore``: the record NCBI
serves for its locus), its loci (``accession:from-to``, MIBiG's ``0..0`` meaning "no coordinates"), the NCBI record each locus was
fetched as (``-`` for the first route), the number of its proteins and the sha256 of what antiSMASH's builder wrote for it (its
``clusters.txt`` line and its FASTA records, header and sequence).

Run from the repository root::

    FUNSUITE_KCB_ENV=<prefix> FUNSUITE_ANTISMASH_ENV=<prefix> \\
        python src/funsuite_bgc_np/resources/kcb/build_kcb_manifest.py --cache <scratch>/kcb_cache

``--cache`` keeps the pinned downloads (verified by size and sha256) and the NCBI records (a second run asks NCBI nothing).
``--check`` compares what the sources give today with the committed file and writes nothing (exit 1 on a difference).
When MIBiG 5.0 final publishes a GenBank archive, re-pin ``kcb_mibig5.MIBIG_*`` to it, drop the NCBI step for every entry the
archive covers (card T536) and run this script again.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from funsuite_bgc_np import kcb_mibig5 as kcb
from funsuite_bgc_np import ncbi_nuccore
from funsuite_bgc_np import refhits_db as refdb

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / kcb.CONTENT_FILE


def _pinned(pinned: refdb.PinnedFile, cache: Path) -> Path:
    """The pinned file in ``cache``: kept when it is the pinned size and sha256, downloaded (and verified) otherwise."""
    target = cache / pinned.name
    if target.is_file() and target.stat().st_size == pinned.size and refdb._sha256(target) == pinned.sha256:
        return target
    print(f"downloading {pinned.url}", file=sys.stderr)
    return refdb.fetch_pinned(pinned, cache)


def _cached_fetch(client: ncbi_nuccore.NuccoreClient, cache: Path):
    directory = cache / "nuccore"
    directory.mkdir(parents=True, exist_ok=True)

    def fetch(accession: str, start: int | None, stop: int | None) -> str:
        path = directory / f"{accession}_{start or 0}_{stop or 0}.gb"
        if path.is_file():
            return path.read_text(encoding="utf-8")
        text = client.fetch(accession, start, stop)
        path.write_text(text, encoding="utf-8")
        return text

    return fetch


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache", type=Path, required=True, help="a directory for the pinned downloads and the NCBI records (made if missing)")
    parser.add_argument("--check", action="store_true", help="compare with the committed file and write nothing")
    parser.add_argument("--output", type=Path, default=OUTPUT, help=f"the file to write or check (default {OUTPUT})")
    parser.add_argument("--keep", type=Path, default=None, help="build into this directory and keep it (default: a scratch directory removed at the end)")
    args = parser.parse_args(argv)
    args.cache.mkdir(parents=True, exist_ok=True)
    downloads = {pinned.name: _pinned(pinned, args.cache) for pinned in kcb.SOURCE_FILES}
    client = ncbi_nuccore.client_from_environment()
    inputs = kcb.BuildInputs(fetch=_cached_fetch(client, args.cache), content=args.output, check_content=args.check)
    work = args.keep or Path(tempfile.mkdtemp(prefix="kcb-manifest-"))
    work.mkdir(parents=True, exist_ok=True)
    try:
        try:
            _final, manifest, rows = kcb.build_database(downloads, work, inputs)
        except kcb.KcbContentMismatch as exc:
            print(str(exc), file=sys.stderr)
            return 1
    finally:
        if args.keep is None:
            import shutil

            shutil.rmtree(work, ignore_errors=True)
    print(
        f"{manifest['entries']} active entries {manifest['entries_by_route']} -> {manifest['clusters']} clusters, {manifest['proteins']} proteins; "
        f"{client.requests} NCBI request(s) made; NCBI route left out {manifest['ncbi_route_left_out']}"
    )
    if args.check:
        print(f"{args.output.name} is what the sources give today")
        return 0
    args.output.write_text(kcb.content_manifest_text(rows), encoding="utf-8")
    print(f"wrote {args.output} ({len(rows)} entries)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
