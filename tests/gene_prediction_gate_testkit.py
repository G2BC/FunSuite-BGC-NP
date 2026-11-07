"""Synthetic genes for the Gene Prediction gate, the writers and the identity round trip (T551).

Everything here is built from a seeded random sequence and the genetic code, **without the code under test**: a :class:`Genome` places genes
(a CDS of known codons cut into exons with introns of known text, on either strand) and gives back the
:class:`~funsuite_bgc_np.gene_prediction.candidates.GeneCandidate` a predictor would have proposed, with the GFF3 phases computed here from the
exon lengths. A test can then break one rule at a time (an internal stop, an intron of 19 nt, a CT-AC splice site ...) and name what the gate must
say. Nothing here is real data and no tool wrote it; the real fragment's recorded structures are in ``fixtures/gene_prediction/real/``.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass

from Bio.Seq import Seq

from funsuite_bgc_np.gene_prediction.candidates import CandidateSegment, GeneCandidate

SEQID = "SSB000001.1"
STOPS = ("TAA", "TAG", "TGA")


def revcomp(text: str) -> str:
    return str(Seq(text).reverse_complement())


def translate(cds: str) -> str:
    """The protein of a CDS as the standard code gives it, with a terminal stop removed (derived here, not by the code under test)."""
    usable = cds[: len(cds) - len(cds) % 3]
    return str(Seq(usable).translate(table=1)).removesuffix("*")


def coding(codons: int, seed: int = 3) -> str:
    """``codons`` sense codons (no stop, no ATG) from a seeded generator."""
    rng = random.Random(seed)
    out: list[str] = []
    while len(out) < codons:
        codon = "".join(rng.choice("ACGT") for _ in range(3))
        if codon not in STOPS and codon != "ATG":
            out.append(codon)
    return "".join(out)


def intron(size: int, donor: str = "GT", acceptor: str = "AG", seed: int = 5) -> str:
    """An intron of ``size`` nt (``size`` >= 4) with the given donor and acceptor dinucleotides and a body that holds no splice dinucleotide pair of interest."""
    rng = random.Random(seed)
    body = "".join(rng.choice("ACT") for _ in range(size - 4))  # no G, so nothing accidental
    return donor + body + acceptor


@dataclass(frozen=True)
class Placed:
    """A gene put on the genome: its candidate, its protein (derived from the CDS text) and the CDS text itself."""

    candidate: GeneCandidate
    protein: str
    cds: str

    @property
    def segments(self) -> list[tuple[int, int]]:
        return [(part.start, part.end) for part in self.candidate.segments]


class Genome:
    """A random sequence with genes placed on it (1-based coordinates)."""

    def __init__(self, length: int = 4000, seed: int = 11) -> None:
        rng = random.Random(seed)
        self._bases = [rng.choice("ACGT") for _ in range(length)]
        self.length = length

    @property
    def sequence(self) -> str:
        return "".join(self._bases)

    def put(self, start: int, text: str) -> None:
        """Write ``text`` at the 1-based position ``start``."""
        assert start >= 1 and start - 1 + len(text) <= self.length, "the text does not fit the genome"
        self._bases[start - 1 : start - 1 + len(text)] = list(text)

    def gene(
        self,
        start: int,
        cds: str,
        *,
        exons: Sequence[int] | None = None,
        introns: Sequence[str] = (),
        strand: int = 1,
        first_phase: int = 0,
        phases: Sequence[int | None] | None = None,
        tool: str = "geneml",
        gene_id: str = "G1",
        candidate_id: str | None = None,
        score: float | None = None,
        version: str = "1.3.2",
    ) -> Placed:
        """Place a gene whose CDS (in transcript order) is ``cds``, cut into exons of the given lengths with ``introns`` between them, on ``strand``.

        The gene occupies the genomic block that starts at ``start``; on the minus strand the block holds the reverse complement, so the first exon of
        the transcript is at its high end. ``first_phase`` is the GFF3 phase of the first exon (bases to skip to reach a codon); ``phases`` (in
        transcript order) overrides the phases computed from the exon lengths. The candidate's segments are ascending, as predictors' are.
        """
        sizes = list(exons) if exons is not None else [len(cds)]
        assert sum(sizes) == len(cds) and len(introns) == len(sizes) - 1
        pieces: list[str] = []
        offset = 0
        for index, size in enumerate(sizes):
            pieces.append(cds[offset : offset + size])
            offset += size
            if index < len(introns):
                pieces.append(introns[index])
        block = "".join(pieces)
        # exon spans inside the block, 0-based inclusive, transcript order
        spans: list[tuple[int, int]] = []
        cursor = 0
        for index, size in enumerate(sizes):
            spans.append((cursor, cursor + size - 1))
            cursor += size + (len(introns[index]) if index < len(introns) else 0)
        length = len(block)
        if strand == 1:
            self.put(start, block)
            genomic = [(start + a, start + b) for a, b in spans]
        else:
            self.put(start, revcomp(block))
            genomic = [(start + length - 1 - b, start + length - 1 - a) for a, b in spans]
        implied: list[int] = []
        consumed = 0
        for index, size in enumerate(sizes):
            implied.append(first_phase if index == 0 else (3 - consumed % 3) % 3)
            consumed += size - (first_phase if index == 0 else 0)
        declared = list(phases) if phases is not None else implied
        by_ascending = list(zip(genomic, declared, strict=True))
        if strand == -1:
            by_ascending = by_ascending[::-1]
        segments = tuple(CandidateSegment(a, b, p) for (a, b), p in by_ascending)
        candidate = GeneCandidate(
            tool=tool,
            method=f"upstream:{tool}@{version}",
            candidate_id=candidate_id or f"{gene_id}_t1",
            gene_id=gene_id,
            seqid=SEQID,
            start=segments[0].start,
            end=segments[-1].end,
            strand=strand,
            segments=segments,
            score=score,
        )
        return Placed(candidate=candidate, protein=translate(cds[first_phase:]), cds=cds)


def orf(codons: int, *, stop: str = "TAA", start: str = "ATG", seed: int = 3) -> str:
    """A complete CDS: ``start``, ``codons`` sense codons and ``stop`` (an empty string for none)."""
    return start + coding(codons, seed) + stop
