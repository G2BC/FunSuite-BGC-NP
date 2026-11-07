"""Write the synthetic inputs of Gene Prediction's input guard (T546), deterministically.

Run ``python make_synthetic_fixtures.py [DIRECTORY]`` (default: this directory) to write the committed files;
``tests/test_gene_prediction_input_guard.py`` imports :func:`synthetic_sequence` and :func:`genbank_record` to build the
81,849 bp and 1,192,581 bp cases in a temporary folder, and checks that the committed files equal what this script writes.

Everything here is invented: random A, C, G, T from a seeded generator, an organism of "synthetic construct" (NCBI taxon
32630). Nothing was produced by a tool, and none of it is a Starship or any real sequence.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

HERE = Path(__file__).resolve().parent
DATE = "29-OCT-2026"


def synthetic_sequence(length: int, seed: int) -> str:
    """``length`` random bases from the generator seeded with ``seed`` (A, C, G, T alike)."""
    return "".join(random.Random(seed).choices("ACGT", k=length))


def genbank_record(
    record_id: str,
    sequence: str,
    *,
    gene_models: bool = False,
    description: str = "synthetic single sequence (T546 fixture)",
) -> SeqRecord:
    """A one-record GenBank file as Starbase writes a Starship (a ``source`` feature only), or with a gene model added."""
    record = SeqRecord(Seq(sequence), id=record_id, name=record_id.split(".")[0], description=description)
    record.annotations.update(
        {
            "molecule_type": "DNA",
            "topology": "linear",
            "data_file_division": "SYN",
            "date": DATE,
            "organism": "synthetic construct",
            "taxonomy": ["other sequences", "artificial sequences"],
        }
    )
    record.features.append(
        SeqFeature(
            FeatureLocation(0, len(sequence), strand=1),
            type="source",
            qualifiers={
                "organism": ["synthetic construct"],
                "mol_type": ["genomic DNA"],
                "strain": ["SYN-1"],
                "db_xref": ["taxon:32630"],
            },
        )
    )
    if gene_models:
        location = FeatureLocation(99, 399, strand=1)
        for kind in ("gene", "mRNA", "CDS"):
            record.features.append(SeqFeature(location, type=kind, qualifiers={"locus_tag": ["SYN_0001"]}))
    return record


def write_genbank(path: Path, record: SeqRecord) -> None:
    with path.open("w", encoding="utf-8") as handle:
        SeqIO.write(record, handle, "genbank")


def write_fasta(path: Path, records: list[tuple[str, str, str]]) -> None:
    """``records``: ``(id, description, sequence)``; the sequence is written as given, 60 columns."""
    lines: list[str] = []
    for record_id, description, sequence in records:
        lines.append(f">{record_id} {description}")
        lines.extend(sequence[i : i + 60] for i in range(0, len(sequence), 60))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_all(directory: Path) -> list[Path]:
    """Write the committed files into ``directory`` and return their paths."""
    directory.mkdir(parents=True, exist_ok=True)
    single = synthetic_sequence(6_000, seed=546)
    written: list[Path] = []

    def keep(path: Path) -> None:
        written.append(path)

    keep(directory / "synthetic_single.gbk")
    write_genbank(written[-1], genbank_record("SYN000001.1", single))
    keep(directory / "synthetic_single.fasta")
    write_fasta(written[-1], [("SYN000001.1", "synthetic single sequence (T546 fixture)", single)])
    keep(directory / "synthetic_two_records.fasta")
    write_fasta(
        written[-1],
        [
            ("SYN000002.1", "first of two records", synthetic_sequence(2_000, seed=1)),
            ("SYN000003.1", "second of two records", synthetic_sequence(2_000, seed=2)),
        ],
    )
    keep(directory / "synthetic_annotated.gbk")
    write_genbank(
        written[-1],
        genbank_record("SYN000004.1", synthetic_sequence(1_500, seed=4), gene_models=True, description="one gene model (T546 fixture)"),
    )
    keep(directory / "synthetic_protein.fasta")
    write_fasta(
        written[-1],
        [("SYN_P000001.1", "a protein, not DNA", "MKLVELFIPQRSTWYHDNEAGKLLVFQPIEMKRSTVWYNHDECAGLLIPFQK")],
    )
    keep(directory / "synthetic_iupac.fasta")
    # lowercase (soft-masked) bases and ambiguity codes: accepted, and uppercased before any predictor
    write_fasta(
        written[-1],
        [("SYN000005.1", "IUPAC codes and lowercase", "acgtnnRYSWKMBDHVacgtACGT" + single[:300].lower() + "NNNNNNNNNN" + single[300:900])],
    )
    return written


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
    for file in write_all(target):
        print(file)
