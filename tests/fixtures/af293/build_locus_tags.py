"""Write ``af293_locus_tags.tsv``: the RefSeq coordinates of every locus tag of ``af293_ground_truth.csv`` (T459).

Reads the NCBI RefSeq GFF3 of *A. fumigatus* Af293 (assembly GCF_000002655.1, ASM265v1), the file
``GCF_000002655.1_ASM265v1_genomic.gff`` of the NCBI datasets package (sha256 in README.md), and writes, per locus tag
of the ground truth, its contig, strand, gene and CDS extents (1-based inclusive, as the GFF3 gives them), the gene's
symbol where RefSeq names one, and the cluster it belongs to.

    python build_locus_tags.py GCF_000002655.1_ASM265v1_genomic.gff            # rewrites the table
    python build_locus_tags.py GCF_000002655.1_ASM265v1_genomic.gff --check    # exits 1 when the table differs

Standard library only. Nothing is downloaded: the GFF3 is the one ``funsuite setup`` and the user's data directory hold.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GROUND_TRUTH = HERE / "af293_ground_truth.csv"
TABLE = HERE / "af293_locus_tags.tsv"
COLUMNS = ("locus_tag", "cluster", "contig", "strand", "gene_start", "gene_end", "cds_start", "cds_end", "gene_symbol")


def read_refseq(gff3: Path, wanted: set[str]) -> dict[str, dict[str, object]]:
    """Gene and CDS extents of the wanted locus tags (``gene`` and ``CDS`` features, ``locus_tag`` attribute)."""
    found: dict[str, dict[str, object]] = {}
    with gff3.open(encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("#"):
                continue
            fields = line.rstrip("\n").split("\t")
            if len(fields) < 9 or fields[2] not in ("gene", "CDS"):
                continue
            attributes = dict(item.split("=", 1) for item in fields[8].split(";") if "=" in item)
            locus_tag = attributes.get("locus_tag")
            if locus_tag not in wanted:
                continue
            record = found.setdefault(locus_tag, {"contig": fields[0], "strand": fields[6], "cds": []})
            start, end = int(fields[3]), int(fields[4])
            if fields[2] == "gene":
                record["gene"] = (start, end)
                record["symbol"] = attributes.get("gene", "")
            else:
                record["cds"].append((start, end))
    return found


def build(gff3: Path) -> str:
    with GROUND_TRUTH.open(newline="", encoding="utf-8") as handle:
        clusters = {row["cluster"]: row["locus_tags"].split(";") for row in csv.DictReader(handle)}
    wanted = {tag for tags in clusters.values() for tag in tags}
    found = read_refseq(gff3, wanted)
    missing = sorted(wanted - found.keys())
    if missing:
        raise SystemExit(f"locus tags missing from {gff3.name}: {', '.join(missing)}")
    lines = ["\t".join(COLUMNS)]
    for cluster, tags in clusters.items():
        for tag in tags:
            record = found[tag]
            cds = record["cds"]
            gene_start, gene_end = record["gene"]
            values = (
                tag, cluster, record["contig"], record["strand"], gene_start, gene_end,
                min(start for start, _ in cds), max(end for _, end in cds), record["symbol"],
            )
            lines.append("\t".join(str(value) for value in values))
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("gff3", type=Path, help="NCBI RefSeq GFF3 of GCF_000002655.1 (ASM265v1)")
    parser.add_argument("--check", action="store_true", help="compare with the committed table instead of writing it")
    args = parser.parse_args(argv)
    text = build(args.gff3)
    if args.check:
        same = TABLE.read_text(encoding="utf-8") == text
        print("af293_locus_tags.tsv is up to date" if same else "af293_locus_tags.tsv differs from the GFF3")
        return 0 if same else 1
    TABLE.write_text(text, encoding="utf-8")
    print(f"wrote {TABLE.name}: {text.count(chr(10)) - 1} locus tags")
    return 0


if __name__ == "__main__":
    sys.exit(main())
