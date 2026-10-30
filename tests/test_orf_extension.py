"""T570: the in-frame extension of a protein alignment's CDS to a start and a stop codon (``gene_prediction/repair.py``, ``funsuite-heuristic:orf-extension``).

Everything is built on synthetic genes (``gene_prediction_gate_testkit``): a CDS of known codons put on either strand, a stop codon placed upstream so that the walk has a known end,
and the truncation an alignment would leave (a few codons missing at the 5' end, the stop missing at the 3' end). The extension must restore exactly the gene's own CDS, and the
repaired model must pass the real intact-model gate.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_gate_testkit import Genome, coding, intron, revcomp  # noqa: E402

from funsuite_bgc_np.gene_prediction.candidates import CandidateSegment, GeneCandidate  # noqa: E402
from funsuite_bgc_np.gene_prediction.gate import GateParameters, apply_gate  # noqa: E402
from funsuite_bgc_np.gene_prediction.repair import EXTENDED, KEPT, NOT_FOUND, ORF_EXTENSION_METHOD, SEQUENCE_END, extend_orf  # noqa: E402

PARAMS = GateParameters.from_defaults()
STARTS, STOPS = PARAMS.start_codons, PARAMS.stop_codons()
FULL = "ATG" + coding(60) + "TAA"


def extend(segments, strand, sequence, cap=3000):
    return extend_orf(tuple(segments), strand, sequence, start_codons=STARTS, stop_codons=STOPS, max_extension_nt=cap)


def place(strand: int, *, cds: str = FULL, at: int = 301, length: int = 1200):
    """A genome with ``cds`` at ``at`` on ``strand`` and an in-frame stop codon just upstream of it (so the 5' walk ends there)."""
    genome = Genome(length)
    placed = genome.gene(at, cds, strand=strand)
    if strand == 1:
        genome.put(at - 3, "TAA")
    else:
        genome.put(at + len(cds), revcomp("TAA"))
    return genome, placed


def truncated(placed, strand: int, *, drop_5: int, drop_3: int):
    """The alignment's CDS: ``drop_5`` codons missing at the 5' end and ``drop_3`` codons (the stop first) missing at the 3' end, as ascending segments."""
    (part,) = placed.candidate.segments
    if strand == 1:
        return [CandidateSegment(part.start + 3 * drop_5, part.end - 3 * drop_3, 0)]
    return [CandidateSegment(part.start + 3 * drop_3, part.end - 3 * drop_5, 0)]


@pytest.mark.parametrize("strand", [1, -1])
class TestBothStrands:
    def test_a_missing_start_and_stop_are_restored_to_the_genes_own_cds(self, strand):
        genome, placed = place(strand)
        found = extend(truncated(placed, strand, drop_5=4, drop_3=1), strand, genome.sequence)
        assert found is not None
        assert [(s.start, s.end) for s in found.segments] == placed.segments
        assert (found.five_prime, found.three_prime, found.upstream_nt, found.downstream_nt) == (EXTENDED, EXTENDED, 12, 3)

    def test_a_complete_cds_is_returned_unchanged(self, strand):
        genome, placed = place(strand)
        found = extend(placed.candidate.segments, strand, genome.sequence)
        assert found is not None and not found.changed
        assert (found.five_prime, found.three_prime) == (KEPT, KEPT)
        assert [(s.start, s.end) for s in found.segments] == placed.segments

    def test_the_repaired_model_passes_the_real_gate_with_the_genes_own_protein(self, strand):
        genome, placed = place(strand)
        found = extend(truncated(placed, strand, drop_5=7, drop_3=1), strand, genome.sequence)
        candidate = GeneCandidate("repaired_projection", ORF_EXTENSION_METHOD, "rep:1", "rep:1", "S", found.segments[0].start, found.segments[-1].end, strand, found.segments)
        gated = apply_gate([candidate], genome.sequence, PARAMS)
        assert len(gated.kept) == 1 and gated.kept[0].protein == placed.protein
        assert not gated.kept[0].partial_5 and not gated.kept[0].partial_3

    def test_the_most_upstream_start_before_the_first_in_frame_stop_is_taken(self, strand):
        cds = "ATG" + coding(4, seed=7) + "ATG" + coding(50, seed=9) + "TAA"  # a second ATG inside, and the truncation starts after it
        genome, placed = place(strand, cds=cds)
        found = extend(truncated(placed, strand, drop_5=9, drop_3=0), strand, genome.sequence)
        assert found is not None and [(s.start, s.end) for s in found.segments] == placed.segments  # the first ATG, not the nearer one

    def test_the_extension_never_crosses_an_in_frame_stop_at_the_5_prime_end(self, strand):
        cds = "ATG" + coding(20, seed=2) + "TAA" + coding(20, seed=4) + "ATG" + coding(30, seed=6) + "TAA"  # not a real ORF: the model is the part after the stop
        genome, placed = place(strand, cds=cds)
        (part,) = placed.candidate.segments
        offset = 3 * (1 + 20 + 1 + 20 + 1)  # the codons up to and after the first stop and the second ATG: start the alignment inside the last ORF
        segments = [CandidateSegment(part.start + offset, part.end, 0)] if strand == 1 else [CandidateSegment(part.start, part.end - offset, 0)]
        found = extend(segments, strand, genome.sequence)
        # the second ATG lies after the stop: the walk upstream from the truncated start meets it first and then the stop, and takes it
        expected = (part.start + 3 * (1 + 20 + 1 + 20), part.end) if strand == 1 else (part.start, part.end - 3 * (1 + 20 + 1 + 20))
        assert found is not None and (found.segments[0].start, found.segments[-1].end) == expected

    def test_no_start_before_the_stop_is_no_repair(self, strand):
        genome, placed = place(strand, cds=coding(30, seed=5) + "TAA")  # no ATG at all, a stop right upstream
        assert extend(truncated(placed, strand, drop_5=2, drop_3=1), strand, genome.sequence) is None

    def test_no_stop_within_the_cap_is_no_repair_and_the_cap_is_a_parameter(self, strand):
        genome, placed = place(strand)
        short = truncated(placed, strand, drop_5=0, drop_3=1)
        assert extend(short, strand, genome.sequence, cap=3000) is not None
        assert extend(short, strand, genome.sequence, cap=0) is None

    def test_an_intron_is_kept_and_only_the_outer_exons_grow(self, strand):
        cds = "ATG" + coding(40, seed=8) + "TAA"
        genome = Genome(1200)
        placed = genome.gene(301, cds, strand=strand, exons=[60, len(cds) - 60], introns=[intron(40)])
        genome.put(298, "TAA") if strand == 1 else genome.put(301 + 60 + 40 + len(cds) - 60, revcomp("TAA"))
        a, b = placed.candidate.segments
        if strand == 1:
            cut = [CandidateSegment(a.start + 6, a.end, a.phase), CandidateSegment(b.start, b.end - 3, b.phase)]
        else:
            cut = [CandidateSegment(a.start + 3, a.end, a.phase), CandidateSegment(b.start, b.end - 6, b.phase)]
        found = extend(cut, strand, genome.sequence)
        assert found is not None and [(s.start, s.end) for s in found.segments] == placed.segments
        assert len(found.segments) == 2


class TestTheSequenceEnds:
    def test_a_3_prime_end_that_reaches_the_sequence_end_stays_partial(self):
        cds = "ATG" + coding(30)  # no stop: the sequence ends inside the ORF
        genome = Genome(400)
        placed = genome.gene(400 - len(cds) + 1, cds)
        found = extend(truncated(placed, 1, drop_5=0, drop_3=3), 1, genome.sequence)
        assert found is not None and found.three_prime == SEQUENCE_END and found.segments[-1].end <= 400
        candidate = GeneCandidate("repaired_projection", ORF_EXTENSION_METHOD, "r", "r", "S", found.segments[0].start, found.segments[-1].end, 1, found.segments)
        gated = apply_gate([candidate], genome.sequence, PARAMS)
        assert len(gated.kept) == 1 and gated.kept[0].partial_3 and not gated.kept[0].partial_5

    def test_a_5_prime_end_that_reaches_the_sequence_start_stays_partial(self):
        cds = coding(30) + "TAA"  # the ORF runs off the start of the sequence: no ATG, no stop
        genome = Genome(400)
        placed = genome.gene(1, cds)
        found = extend(truncated(placed, 1, drop_5=4, drop_3=0), 1, genome.sequence)
        assert found is not None and found.five_prime == SEQUENCE_END and found.segments[0].start == 1
        candidate = GeneCandidate("repaired_projection", ORF_EXTENSION_METHOD, "r", "r", "S", found.segments[0].start, found.segments[-1].end, 1, found.segments)
        gated = apply_gate([candidate], genome.sequence, PARAMS)
        assert len(gated.kept) == 1 and gated.kept[0].partial_5

    def test_the_minus_strand_at_the_sequence_end_is_the_same(self):
        cds = "ATG" + coding(30)
        genome = Genome(400)
        placed = genome.gene(1, cds, strand=-1)  # the gene's 3' end is at the sequence's start
        found = extend(truncated(placed, -1, drop_5=0, drop_3=3), -1, genome.sequence)
        assert found is not None and found.three_prime == SEQUENCE_END and found.segments[0].start >= 1


class TestWhatIsNotExtended:
    def test_a_length_that_is_not_a_multiple_of_three_is_not_extended(self):
        genome, placed = place(1)
        (part,) = placed.candidate.segments
        assert extend([CandidateSegment(part.start + 3, part.end - 4, 0)], 1, genome.sequence) is None

    def test_a_first_part_that_does_not_start_in_phase_zero_is_not_extended(self):
        genome, placed = place(1)
        (part,) = placed.candidate.segments
        assert extend([CandidateSegment(part.start + 3, part.end - 3, 1)], 1, genome.sequence) is None

    def test_an_unknown_strand_or_no_part_is_not_extended(self):
        genome, _ = place(1)
        assert extend([], 1, genome.sequence) is None
        assert extend([CandidateSegment(10, 30, 0)], 0, genome.sequence) is None

    def test_the_method_is_a_funsuite_rule(self):
        assert ORF_EXTENSION_METHOD == "funsuite-heuristic:orf-extension"

    def test_nothing_is_found_when_the_flank_is_a_stop_right_away(self):
        genome, placed = place(1, cds=coding(30, seed=5) + "TAA")
        found = extend(truncated(placed, 1, drop_5=0, drop_3=1), 1, genome.sequence)
        # the gene starts at a non-ATG codon with a stop upstream: not repairable
        assert found is None
        assert NOT_FOUND == "not_found"
