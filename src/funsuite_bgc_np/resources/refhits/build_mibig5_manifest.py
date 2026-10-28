"""Write ``mibig_5.0rc1_fungi.tsv``, the content manifest of the fungal MIBiG 5.0rc1 reference set (card T491, board decision 58,
U4; ``docs/bgc_annotate.md`` §9 and §17). A maintainer script: it needs the network and the installed NCBI Taxonomy, and nothing
else runs it. ``funsuite setup --tools refhits`` rebuilds the same set from the same pinned files and refuses to install a
database whose entries differ from this file in any column, so a source that moved (an NCBI record re-annotated, the taxonomy
changed) stops setup loudly instead of changing the references.

The file has one line per active fungal entry of the pinned ``mibig_json_5.0rc1.tar.bz2`` (Fungi, NCBI taxid 4751, in the lineage
of the entry's taxon in the pinned NCBI Taxonomy): the entry, its 5.0rc1 version, its loci (``accession:from-to``, MIBiG's ``0..0``
meaning "no coordinates"), the NCBI record each locus was translated from (``-`` for an entry whose proteins come from MIBiG 4.0's
FASTA), the source of its proteins (``mibig_4.0_fasta`` when its loci equal 4.0's, ``ncbi_nuccore`` otherwise), the number of its
proteins and the sha256 of its protein sequences, sorted and joined by a newline.

What the script reads, once each (the pinned files are verified by size and sha256 and kept in ``--cache``; the NCBI records are
kept there too, so a second run asks NCBI nothing):

* ``https://dl.secondarymetabolites.org/mibig/mibig_json_5.0rc1.tar.bz2`` and the two MIBiG 4.0 files of Zenodo record 14835872;
* the nuccore record of each locus MIBiG 4.0 did not have, from NCBI's E-utilities at most three requests a second with the
  ``tool`` parameter (``funsuite_bgc_np.ncbi_nuccore``; ``FUNSUITE_NCBI_EMAIL`` / ``FUNSUITE_NCBI_API_KEY`` are sent when set,
  nothing about the person who runs it otherwise).

Run from the repository root with the taxonomy installed (``funsuite setup --tools taxdump``, or ``FUNSUITE_TAXDUMP_DIR``)::

    python src/funsuite_bgc_np/resources/refhits/build_mibig5_manifest.py --cache <scratch>/mibig5_cache

``--check`` compares what the sources give today with the committed file and writes nothing (exit 1 on a difference).
When MIBiG 5.0 final publishes a protein FASTA, re-pin ``refhits_db.MIBIG_*`` to it and drop the NCBI step for every entry the
FASTA covers (card T491, task 8), then run this script again.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from funsuite_bgc_np import ncbi_nuccore
from funsuite_bgc_np import refhits_db as refdb
from funsuite_bgc_np.taxonomy import Taxonomy

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / refdb.MIBIG_CONTENT_FILE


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
    args = parser.parse_args(argv)
    args.cache.mkdir(parents=True, exist_ok=True)
    json5, json4, fasta4 = (_pinned(p, args.cache) for p in (refdb.MIBIG_JSON_5, refdb.MIBIG_JSON_4, refdb.MIBIG_FASTA_4))
    client = ncbi_nuccore.client_from_environment()
    with Taxonomy.open_installed() as taxonomy:
        found = taxonomy.provenance().get("source_sha256")
        if found != refdb.pinned_taxonomy_sha256():
            print(f"the installed taxonomy ({found}) is not the pinned archive; run 'funsuite setup --tools taxdump'", file=sys.stderr)
            return 2
        selection = refdb.read_mibig(json5, json4, fasta4, taxonomy, _cached_fetch(client, args.cache))
    details = selection.stats.details
    print(
        f"{details['entries_selected']} active fungal entries of {details['entries_by_status']} "
        f"({details['entries_from_mibig_4_fasta']} from the MIBiG 4.0 FASTA: {details['proteins_from_mibig_4_fasta']} proteins; "
        f"{details['entries_from_ncbi_nuccore']} from NCBI nuccore: {details['proteins_from_ncbi_nuccore']} proteins, "
        f"{client.requests} request(s) made); fungal entries by status {details['fungal_entries_by_status']}; "
        f"left out {selection.stats.left_out}"
    )
    text = refdb.content_manifest_text(selection.entries)
    if args.check:
        differences = refdb.content_differences(selection.entries, refdb.read_content_manifest(args.output))
        if differences:
            print(f"{args.output.name} differs from today's sources in {len(differences)} entr(ies):", file=sys.stderr)
            for line in differences[:40]:
                print(f"  {line}", file=sys.stderr)
            return 1
        print(f"{args.output.name} is what the sources give today")
        return 0
    args.output.write_text(text, encoding="utf-8")
    print(f"wrote {args.output} ({len(selection.entries)} entries)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
