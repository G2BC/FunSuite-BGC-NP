#!/usr/bin/env python3
"""Make the lesion copies of one fixture gene (T554): the Starship with one real gene broken in the three ways a reference assembly breaks it.

The lesioned gene is one kept model of a golden output (``--gff3``, ``--locus-tag``: by default the full-length multi-exon model of SSB000004.1
that the default strategy keeps, see ``tests/fixtures/gene_prediction/golden/``). Every lesion is a single-base change of the Starship's own sequence, made on the
coding strand of that gene, so the gene stays recognisable and only its reading frame or its stop codon is destroyed:

* ``del1``: the base at the middle of the CDS (the second base of the middle codon) is deleted, a frameshift of -1;
* ``ins1``: the base at the middle of the CDS is written twice, a frameshift of +1;
* ``stop``: the first codon CAA, CAG or CGA (coding strand) at or after one third of the CDS has its C changed to T (TAA, TAG, TGA): a C to T transition
  of the repeat-induced point mutation type, that makes an in-frame stop codon.

The output is deterministic (no random number): ``<out-dir>/<lesion>/<record id>.fasta`` (one record, the Starship's id, the sequence upper-case in 60-column lines)
and ``<out-dir>/lesions.json`` (the gene, its CDS, and for each lesion the genomic position, the change and the sha256 of its sequence).
``tests/test_gene_prediction_lesions.py`` runs the real predictions on them (integration tier) and checks that this script's output equals the sha256
values recorded in ``tests/fixtures/gene_prediction/README.md`` (unit tier).

    python scripts/make_lesion_fixtures.py --out-dir /tmp/lesions
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "gene_prediction"
DEFAULT_GENBANK = FIXTURES / "starships" / "SSB000004.1.gbk"
DEFAULT_GFF3 = FIXTURES / "golden" / "SSB000004.1" / "combined" / "SSB000004.1.gff3"
DEFAULT_LOCUS_TAG = "SSB000004.1_g00050"
COMPLEMENT = str.maketrans("ACGTacgt", "TGCAtgca")
RIP_CODONS = {"CAA": "TAA", "CAG": "TAG", "CGA": "TGA"}
LESIONS = ("del1", "ins1", "stop")


def read_sequence(genbank: Path) -> tuple[str, str]:
    """The record id and the upper-case sequence of a one-record GenBank file (the ORIGIN lines only; no dependency)."""
    record_id, bases, in_origin = "", [], False
    for line in genbank.read_text(encoding="utf-8").splitlines():
        if line.startswith("VERSION"):
            record_id = line.split()[1]
        elif line.startswith("ORIGIN"):
            in_origin = True
        elif line.startswith("//"):
            break
        elif in_origin:
            bases.append("".join(ch for ch in line if ch.isalpha()))
    if not record_id or not bases:
        raise SystemExit(f"{genbank}: not a one-record GenBank file with a sequence")
    return record_id, "".join(bases).upper()


def read_cds(gff3: Path, locus_tag: str) -> tuple[list[tuple[int, int]], str]:
    """The CDS parts (1-based inclusive, in genomic order) and the strand of ``locus_tag`` in Gene Prediction's GFF3."""
    parts, strand = [], ""
    for line in gff3.read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if len(fields) == 9 and fields[2] == "CDS" and f"locus_tag={locus_tag}" in fields[8].split(";"):
            parts.append((int(fields[3]), int(fields[4])))
            strand = fields[6]
    if not parts:
        raise SystemExit(f"{gff3}: no CDS of {locus_tag}")
    return sorted(parts), strand


def transcript_positions(parts: list[tuple[int, int]], strand: str) -> list[int]:
    """The 1-based genomic position of each CDS base in transcript order (5' to 3')."""
    positions = [p for start, end in parts for p in range(start, end + 1)]
    return positions if strand == "+" else positions[::-1]


def coding_base(sequence: str, position: int, strand: str) -> str:
    base = sequence[position - 1]
    return base if strand == "+" else base.translate(COMPLEMENT)


def make_lesions(sequence: str, parts: list[tuple[int, int]], strand: str) -> dict[str, dict]:
    """``{lesion: {sequence, position, change}}``; positions are 1-based genomic coordinates of the Starship."""
    positions = transcript_positions(parts, strand)
    length = len(positions)
    if length % 3:
        raise SystemExit(f"the CDS is {length} nt, not a whole number of codons")
    middle = 3 * (length // 6) + 1  # the second base of the codon in the middle of the CDS
    g = positions[middle]
    out = {
        "del1": {"sequence": sequence[: g - 1] + sequence[g:], "position": g, "change": f"delete {sequence[g - 1]} at {g}"},
        "ins1": {"sequence": sequence[:g] + sequence[g - 1] + sequence[g:], "position": g, "change": f"insert {sequence[g - 1]} after {g}"},
    }
    for codon_index in range(length // 9, length // 3):  # from one third of the CDS
        triplet = "".join(coding_base(sequence, positions[3 * codon_index + k], strand) for k in range(3))
        if triplet in RIP_CODONS:
            first = positions[3 * codon_index]
            genomic = "T" if strand == "+" else "A"  # coding C -> T is genomic C -> T on the plus strand and G -> A on the minus strand
            if sequence[first - 1] != ("C" if strand == "+" else "G"):
                raise AssertionError("the coding-strand codon and the genomic base disagree")
            out["stop"] = {
                "sequence": sequence[: first - 1] + genomic + sequence[first:],
                "position": first,
                "change": f"{sequence[first - 1]}>{genomic} at {first}: codon {codon_index + 1} {triplet}>{RIP_CODONS[triplet]} (coding strand)",
            }
            break
    if "stop" not in out:
        raise SystemExit("the CDS has no CAA, CAG or CGA codon after its first third")
    return out


def fasta_text(record_id: str, sequence: str) -> str:
    return f">{record_id}\n" + "\n".join(sequence[i : i + 60] for i in range(0, len(sequence), 60)) + "\n"


def write_lesions(out_dir: Path, genbank: Path = DEFAULT_GENBANK, gff3: Path = DEFAULT_GFF3, locus_tag: str = DEFAULT_LOCUS_TAG) -> dict:
    record_id, sequence = read_sequence(genbank)
    parts, strand = read_cds(gff3, locus_tag)
    lesions = make_lesions(sequence, parts, strand)
    summary: dict = {
        "record_id": record_id,
        "locus_tag": locus_tag,
        "strand": strand,
        "cds": [list(p) for p in parts],
        "input_sequence_sha256": hashlib.sha256(sequence.encode()).hexdigest(),
        "lesions": {},
    }
    for name in LESIONS:
        text = fasta_text(record_id, lesions[name]["sequence"])
        target = out_dir / name / f"{record_id}.fasta"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        summary["lesions"][name] = {
            "file": f"{name}/{record_id}.fasta",
            "position": lesions[name]["position"],
            "change": lesions[name]["change"],
            "length": len(lesions[name]["sequence"]),
            "file_sha256": hashlib.sha256(text.encode()).hexdigest(),
        }
    (out_dir / "lesions.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--genbank", type=Path, default=DEFAULT_GENBANK, help="the Starship (default: the committed SSB000004.1)")
    parser.add_argument("--gff3", type=Path, default=DEFAULT_GFF3, help="a Gene Prediction GFF3 of that Starship (default: the golden of the default strategy)")
    parser.add_argument("--locus-tag", default=DEFAULT_LOCUS_TAG, help="the gene to break (default: %(default)s)")
    args = parser.parse_args(argv)
    summary = write_lesions(args.out_dir, args.genbank, args.gff3, args.locus_tag)
    for name, info in summary["lesions"].items():
        print(f"{name}\t{info['change']}\t{info['file_sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
