"""Write ``mibig_5.0rc1_retired_fungi.tsv``, the content manifest of the proteins of the retired fungal MIBiG 5.0rc1 entries (card T609,
board decision 68, D-C3; ``funsuite_bgc_np.curated_bgc.retired``). A maintainer script: it needs the network (NCBI's E-utilities, at most
three requests a second, ``FUNSUITE_NCBI_EMAIL`` / ``FUNSUITE_NCBI_API_KEY`` sent when set and nothing about the person who runs it
otherwise) and the installed NCBI Taxonomy; nothing else runs it. ``funsuite setup --tools curated_bgc`` translates the same loci from the
same pinned MIBiG archive and refuses to install tables whose entries differ from this file in any column, so a record NCBI re-annotated
stops setup loudly instead of changing the table.

The file has one line per retired entry whose taxon has Fungi (NCBI taxid 4751) in its lineage in the pinned NCBI Taxonomy: the entry, its
5.0rc1 version, its loci (``accession:from-to``, MIBiG's ``0..0`` meaning "no coordinates"), the NCBI record each locus was translated from,
the source of the proteins (``ncbi_nuccore``, or ``none``), their number and the sha256 of their sequences (sorted, joined by a newline),
and a ``note`` (what was left out and why, or why the entry has no protein). Run from the repository root::

    python src/funsuite_bgc_np/resources/curated_bgc/build_retired_pins.py --cache <scratch>/t609_cache

``--cache`` keeps the pinned MIBiG archive and every NCBI record, so a second run asks NCBI nothing. ``--check`` compares what the sources give
today with the committed file and writes nothing (exit 1 on a difference).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from funsuite_bgc_np import ncbi_nuccore
from funsuite_bgc_np import refhits_db as refdb
from funsuite_bgc_np.curated_bgc import build, retired
from funsuite_bgc_np.taxonomy import Taxonomy

OUTPUT = Path(__file__).resolve().parent / retired.PINS_FILE


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache", type=Path, required=True, help="a directory for the pinned MIBiG archive and the NCBI records (made if missing)")
    parser.add_argument("--check", action="store_true", help="compare with the committed file and write nothing")
    parser.add_argument("--output", type=Path, default=OUTPUT, help=f"the file to write or check (default {OUTPUT})")
    args = parser.parse_args(argv)
    args.cache.mkdir(parents=True, exist_ok=True)
    archive = build.cached_pinned_file(build.MIBIG_JSON, args.cache / "mibig", refdb.download)
    client = ncbi_nuccore.client_from_environment()
    with Taxonomy.open_installed() as taxonomy:
        found = taxonomy.provenance().get("source_sha256")
        if found != refdb.pinned_taxonomy_sha256():
            print(f"the installed taxonomy ({found}) is not the pinned archive; run 'funsuite setup --tools taxdump'", file=sys.stderr)
            return 2
        raws = retired.select_retired_fungal(archive, taxonomy)
    entries = retired.translate_all(raws, retired.cached_fetch(args.cache / "ncbi_nuccore", lambda: client))
    print(
        f"{len(entries)} retired fungal entries: {sum(1 for e in entries if e.proteins)} with proteins ({sum(len(e.proteins) for e in entries)} in all), "
        f"{sum(1 for e in entries if not e.proteins)} without, {sum(1 for e in entries if len(e.loci) > 1)} with several loci; {client.requests} request(s) made"
    )
    if args.check:
        differences = retired.pin_differences(entries, retired.read_pins(args.output))
        if differences:
            print(f"{args.output.name} differs from today's sources in {len(differences)} entr(ies):", file=sys.stderr)
            for line in differences[:40]:
                print(f"  {line}", file=sys.stderr)
            return 1
        print(f"{args.output.name} is what the sources give today")
        return 0
    args.output.write_text(retired.pins_text(entries), encoding="utf-8")
    print(f"wrote {args.output} ({len(entries)} entries)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
