"""Step 0 · Gene Prediction: the intact-model gate and the locus tags (T551, ``docs/gene_prediction.md`` §5, T544 D1-D10).

One synthetic test for each rule of the gate, on genes built from the genetic code (``gene_prediction_gate_testkit.py``, independent of the code
under test): an internal stop, a start that is not ATG, no stop, a frame that is not a multiple of three, a phase that does not follow from the
lengths, a 19-nt and a 20-nt intron, GC-AG and AT-AC introns and a CT-AC one, partial models at both ends of the sequence and away from them, a
same-strand overlap, an IUPAC codon, a lesion-flagged homologue (D6) and a lesion locus with no model (D7), then the representative transcript and
the determinism of the whole. The locus tags (D9) are tested at the end.
"""

from __future__ import annotations

import copy
import dataclasses
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction import gate as gate_module
from funsuite_bgc_np.gene_prediction.gate import (
    CASE_BEYOND_CDS,
    CASE_ENDS_AT_STOP,
    CASE_FRAMESHIFT_IN_CDS,
    FLAG_AMBIGUOUS,
    FLAG_BOUNDARY_PARTIAL,
    FLAG_LESION,
    GATE_RULES,
    LESION_CASES,
    GateParameters,
    LesionAlignment,
    LesionSite,
    apply_gate,
    check_candidate,
    lesion_cases,
    terminal_stop_extent,
)
from funsuite_bgc_np.gene_prediction.locus_tags import LocusTagScheme, assign_locus_tags, locus_tag_prefix

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_gate_testkit import Genome, coding, intron, orf, translate  # noqa: E402


def gate(genome: Genome, *placed, **changes):
    """The gate on the genes ``placed`` on ``genome`` with the default parameters (``changes`` replace some of them)."""
    params = dataclasses.replace(GateParameters.from_defaults(), **changes)
    return apply_gate([item.candidate for item in placed], genome.sequence, params)


def only_rule(result) -> str:
    assert not result.kept and len(result.rejected) == 1, [item.rule for item in result.rejected]
    return result.rejected[0].rule


class TestTheParameters:
    def test_they_are_the_decided_values_of_t544(self):
        params = GateParameters.from_defaults()
        assert (params.transl_table, params.min_intron_nt) == (1, 20)  # D3: the 0.5 % quantile of the truth introns
        assert params.start_codons == {"ATG"}  # D5
        assert params.splice_classes == {"GT-AG", "GC-AG", "AT-AC"}  # D4
        assert params.keep_boundary_partial and params.allow_ambiguity_codes and params.transcripts_per_gene == 1  # D2, D8, D1
        assert params.stop_codons() == {"TAA", "TAG", "TGA"}

    def test_every_value_lives_in_the_defaults_and_the_policy_version_moved(self):
        gate_defaults = TOOL_DEFAULTS["gene_prediction"]["gate"]
        assert set(gate_defaults) == {
            "transl_table", "start_codons", "min_intron_nt", "splice_classes", "keep_boundary_partial", "allow_ambiguity_codes", "transcripts_per_gene"
        }
        # 1.1.0: T562's evidence sets; 1.2.0: this gate and the locus tags; each later card that adds a rule moves it again (T563: 1.3.0)
        major, minor, _patch = (int(part) for part in TOOL_DEFAULTS["gene_prediction"]["policy_version"].split("."))
        assert (major, minor) >= (1, 2)

    def test_isoforms_are_not_built(self):
        genome = Genome()
        placed = genome.gene(100, orf(40))
        with pytest.raises(ValueError, match="one transcript per gene"):
            apply_gate([placed.candidate], genome.sequence, dataclasses.replace(GateParameters.from_defaults(), transcripts_per_gene=2))

    def test_the_rules_are_listed_once_each(self):
        assert len(GATE_RULES) == len(set(GATE_RULES)) == 11


class TestAnIntactModel:
    def test_a_plus_strand_gene_with_no_intron_is_kept_with_its_protein(self):
        genome = Genome()
        placed = genome.gene(100, orf(60))
        result = gate(genome, placed)
        (model,) = result.kept
        assert not result.rejected and (model.start, model.end, model.strand) == (100, 100 + len(placed.cds) - 1, 1)
        assert model.protein == placed.protein and "*" not in model.protein and model.protein.startswith("M")
        assert (model.codon_start, model.partial_5, model.partial_3, model.flags) == (1, False, False, ())

    def test_a_minus_strand_gene_with_two_exons_is_kept_and_its_protein_is_read_on_the_other_strand(self):
        genome = Genome()
        placed = genome.gene(200, orf(80), exons=[100, len(orf(80)) - 100], introns=[intron(60)], strand=-1)
        (model,) = gate(genome, placed).kept
        assert model.strand == -1 and model.protein == placed.protein and len(model.segments) == 2

    def test_the_protein_is_what_the_translation_of_every_later_step_derives(self):
        """The same protein, key included, as ``derive_cds_translation`` gives for the location the writers use."""
        from Bio.Seq import Seq
        from Bio.SeqFeature import SeqFeature

        from funsuite_bgc_np.consolidation.genome_io import derive_cds_translation, segments_location

        genome = Genome()
        placed = genome.gene(150, orf(70), exons=[90, len(orf(70)) - 90], introns=[intron(45, "GC", "AG")], strand=-1)
        (model,) = gate(genome, placed).kept
        feature = SeqFeature(segments_location(model.segments, model.strand), type="CDS", qualifiers={"codon_start": [str(model.codon_start)]})
        derived, reason = derive_cds_translation(feature, Seq(genome.sequence))
        assert reason is None and derived == model.protein == placed.protein

    def test_no_kept_protein_holds_an_internal_stop_whatever_is_proposed(self):
        genome = Genome(9000)
        placed = [genome.gene(100 + 600 * index, orf(40, seed=index + 1), gene_id=f"G{index}") for index in range(8)]
        placed.append(genome.gene(5200, orf(30) + coding(5) + "TAA", gene_id="bad"))  # a stop in the middle
        result = gate(genome, *placed)
        assert len(result.kept) == 8 and all("*" not in model.protein for model in result.kept)


class TestTheRulesOfTheStartAndTheStop:
    def test_an_internal_stop_codon_rejects_the_model(self):
        genome = Genome()
        cds = "ATG" + coding(20) + "TGA" + coding(20) + "TAA"
        result = gate(genome, genome.gene(100, cds))
        assert only_rule(result) == "internal_stop"
        assert result.rejected[0].value.startswith("residue 22 (TGA)") and "pseudogene" in result.rejected[0].reason

    def test_a_complete_model_that_does_not_start_with_atg_is_rejected(self):
        genome = Genome()
        result = gate(genome, genome.gene(100, orf(40, start="CTG")))
        assert only_rule(result) == "no_start_codon" and "CTG" in result.rejected[0].value

    def test_a_complete_model_without_a_stop_codon_is_rejected(self):
        genome = Genome()
        result = gate(genome, genome.gene(100, orf(40, stop="")))
        assert only_rule(result) == "no_stop_codon"

    def test_a_length_that_is_not_a_multiple_of_three_is_rejected_when_the_sequence_goes_on(self):
        genome = Genome()
        result = gate(genome, genome.gene(100, orf(40, stop="") + "TA"))
        assert only_rule(result) == "frame_not_multiple_of_3" and "2 extra" in result.rejected[0].value

    def test_a_declared_phase_that_the_lengths_do_not_imply_is_a_frameshift(self):
        genome = Genome()
        cds = orf(60)
        good = genome.gene(100, cds, exons=[100, len(cds) - 100], introns=[intron(40)])
        assert gate(genome, good).kept  # the implied phase of the second exon is 2
        bad = genome.gene(100, cds, exons=[100, len(cds) - 100], introns=[intron(40)], phases=[0, 1])
        result = gate(genome, bad)
        assert only_rule(result) == "phase_mismatch" and result.rejected[0].value == "part 2: phase 1, implied 2"

    def test_a_phase_that_the_tool_did_not_write_is_not_judged(self):
        genome = Genome()
        cds = orf(60)
        placed = genome.gene(100, cds, exons=[100, len(cds) - 100], introns=[intron(40)], phases=[None, None])
        assert gate(genome, placed).kept

    def test_a_cds_shorter_than_a_codon_cannot_be_translated(self):
        genome = Genome()
        verdict = check_candidate(genome.gene(100, "AT").candidate, genome.sequence, GateParameters.from_defaults())
        assert [item.rule for item in verdict.violations] == ["translation_failed"] and "fewer than one codon" in verdict.violations[0].reason

    def test_every_rule_that_fails_is_named_and_the_first_is_the_rejections(self):
        genome = Genome()
        cds = "CTG" + coding(10) + "TAA" + coding(10)  # no ATG, an internal stop and no stop at the end
        result = gate(genome, genome.gene(100, cds))
        rejection = result.rejected[0]
        assert rejection.rule == "no_start_codon" and "Also broken: internal_stop, no_stop_codon" in rejection.reason


class TestPartialModels:
    """D2: a model is partial only where its ORF runs off the end of the sequence."""

    def test_a_5_prime_partial_model_at_the_start_of_the_sequence_is_kept_flagged_and_in_the_frame_of_its_phase(self):
        genome = Genome()
        cds = "GC" + orf(40)  # the first two bases are the tail of a codon cut by the sequence's end: phase 1 skips them... (2 bases)
        placed = genome.gene(1, cds, first_phase=2)
        (model,) = gate(genome, placed).kept
        assert (model.partial_5, model.partial_3, model.codon_start) == (True, False, 3)
        assert model.flags == (FLAG_BOUNDARY_PARTIAL,) and model.protein == placed.protein and model.protein.startswith("M")

    def test_a_5_prime_partial_model_with_phase_zero_and_no_atg_at_the_start_is_kept(self):
        genome = Genome()
        placed = genome.gene(1, "GCT" + coding(30) + "TAA")  # starts at base 1 with an alanine: the start codon is before the sequence
        (model,) = gate(genome, placed).kept
        assert model.partial_5 and model.codon_start == 1 and model.protein.startswith("A")

    def test_a_3_prime_partial_model_at_the_end_of_the_sequence_is_kept(self):
        genome = Genome(1000)
        cds = orf(40, stop="")  # no stop: the ORF runs off the end of the sequence
        placed = genome.gene(1000 - len(cds) + 1, cds)
        (model,) = gate(genome, placed).kept
        assert (model.partial_5, model.partial_3) == (False, True) and model.flags == (FLAG_BOUNDARY_PARTIAL,)

    def test_a_trailing_partial_codon_at_the_end_of_the_sequence_is_dropped_from_the_protein(self):
        genome = Genome(1000)
        cds = orf(40, stop="") + "TA"
        placed = genome.gene(1000 - len(cds) + 1, cds)
        (model,) = gate(genome, placed).kept
        assert model.partial_3 and model.protein == translate(cds)

    def test_a_model_cut_at_both_ends_is_partial_at_both(self):
        cds = "GCT" + coding(30) + "GGA"  # no start and no stop: the ORF runs off both ends of a sequence this short
        genome = Genome(len(cds))
        (model,) = gate(genome, genome.gene(1, cds)).kept
        assert (model.partial_5, model.partial_3) == (True, True) and model.flags == (FLAG_BOUNDARY_PARTIAL,)

    def test_the_minus_strand_5_prime_end_is_the_high_coordinate(self):
        genome = Genome(1000)
        cds = "GC" + orf(40)
        block = len(cds)
        placed = genome.gene(1000 - block + 1, cds, strand=-1, first_phase=2)  # the 5' end of a minus-strand gene is at the high end of the sequence
        (model,) = gate(genome, placed).kept
        assert (model.partial_5, model.partial_3, model.codon_start) == (True, False, 3) and model.protein == placed.protein

    @pytest.mark.parametrize(("start", "kept"), [(1, True), (2, True), (3, True), (4, False)])
    def test_the_5_prime_end_is_cut_by_the_sequence_only_when_no_codon_fits_before_it(self, start, kept):
        """A start codon would need three bases before the CDS: with 0, 1 or 2 bases of sequence there, the model is cut; with 3, it is not."""
        genome = Genome()
        result = gate(genome, genome.gene(start, "GCT" + coding(30) + "TAA"))
        assert bool(result.kept) is kept and (result.kept[0].partial_5 if kept else only_rule(result) == "no_start_codon")

    @pytest.mark.parametrize(("room", "kept"), [(0, True), (1, True), (2, True), (3, False)])
    def test_the_3_prime_end_is_cut_by_the_sequence_only_when_no_stop_codon_fits_after_it(self, room, kept):
        genome = Genome(1000)
        cds = orf(40, stop="")
        result = gate(genome, genome.gene(1000 - room - len(cds) + 1, cds))
        assert bool(result.kept) is kept and (result.kept[0].partial_3 if kept else only_rule(result) == "no_stop_codon")

    @pytest.mark.parametrize(("room", "kept"), [(0, True), (1, False), (2, False)])
    def test_a_trailing_partial_codon_is_cut_by_the_sequence_only_when_the_rest_of_its_codon_does_not_fit(self, room, kept):
        """Two bases of a codon are in the CDS and its third base would be the first one after it: any base of room there refuses the cut."""
        genome = Genome(1000)
        cds = orf(40, stop="") + "TA"
        result = gate(genome, genome.gene(1000 - room - len(cds) + 1, cds))
        assert bool(result.kept) is kept and (result.kept[0].partial_3 if kept else only_rule(result) == "frame_not_multiple_of_3")

    def test_a_missing_start_away_from_the_sequence_end_is_a_rejection_not_a_partial_model(self):
        genome = Genome()
        result = gate(genome, genome.gene(100, "GCT" + coding(30) + "TAA"))
        assert only_rule(result) == "no_start_codon"

    def test_a_cds_that_begins_inside_a_codon_away_from_the_sequence_end_is_rejected(self):
        genome = Genome()
        result = gate(genome, genome.gene(100, "GC" + orf(40), first_phase=2))
        assert only_rule(result) == "no_start_codon" and "inside a codon" in result.rejected[0].reason

    def test_a_missing_stop_away_from_the_sequence_end_is_a_rejection(self):
        genome = Genome(1000)
        cds = orf(40, stop="")
        result = gate(genome, genome.gene(1000 - len(cds) - 10, cds))  # ten bases of sequence remain: room for the stop codon
        assert only_rule(result) == "no_stop_codon"

    def test_a_partial_model_is_rejected_when_partial_models_are_not_kept(self):
        genome = Genome(1000)
        cds = orf(40, stop="")
        result = gate(genome, genome.gene(1000 - len(cds) + 1, cds), keep_boundary_partial=False)
        assert only_rule(result) == "boundary_partial" and "3' end" in result.rejected[0].value


class TestIntronsAndSpliceSites:
    def _two_exons(self, genome, size, donor="GT", acceptor="AG", strand=1, start=100):
        cds = orf(60)
        return genome.gene(start, cds, exons=[100, len(cds) - 100], introns=[intron(size, donor, acceptor)], strand=strand)

    def test_an_intron_of_19_nt_is_rejected_and_one_of_20_nt_is_kept(self):
        genome = Genome()
        result = gate(genome, self._two_exons(genome, 19))
        assert only_rule(result) == "intron_too_short" and result.rejected[0].value.startswith("19 nt at 200-218")
        genome = Genome()
        assert gate(genome, self._two_exons(genome, 20)).kept

    def test_the_shortest_intron_of_a_model_is_the_value(self):
        genome = Genome()
        cds = orf(90)
        placed = genome.gene(100, cds, exons=[90, 90, len(cds) - 180], introns=[intron(30), intron(12)])
        assert gate(genome, placed).rejected[0].value.startswith("12 nt")

    @pytest.mark.parametrize(("donor", "acceptor"), [("GT", "AG"), ("GC", "AG"), ("AT", "AC")])
    def test_the_three_accepted_splice_classes_are_kept(self, donor, acceptor):
        genome = Genome()
        assert gate(genome, self._two_exons(genome, 60, donor, acceptor)).kept

    @pytest.mark.parametrize(("donor", "acceptor"), [("CT", "AC"), ("GT", "AA"), ("AG", "GT")])
    def test_any_other_splice_class_is_rejected_with_the_class_it_has(self, donor, acceptor):
        genome = Genome()
        result = gate(genome, self._two_exons(genome, 60, donor, acceptor))
        assert only_rule(result) == "splice_site_class" and result.rejected[0].value.startswith(f"{donor}-{acceptor} at ")

    def test_the_splice_class_of_a_minus_strand_gene_is_read_in_the_transcripts_orientation(self):
        genome = Genome()
        assert gate(genome, self._two_exons(genome, 60, "GC", "AG", strand=-1)).kept  # as written in the transcript; on the + strand it reads CT-GC
        genome = Genome()
        result = gate(genome, self._two_exons(genome, 60, "CT", "AC", strand=-1))
        assert only_rule(result) == "splice_site_class" and result.rejected[0].value.startswith("CT-AC")

    def test_two_parts_with_nothing_between_them_are_one_stretch_and_not_an_intron(self):
        genome = Genome()
        cds = orf(60)
        placed = genome.gene(100, cds, exons=[90, len(cds) - 90], introns=[""], phases=[0, 0])
        assert gate(genome, placed).kept


class TestOverlapsAndRepresentatives:
    def test_two_genes_that_share_coding_bases_on_a_strand_keep_the_longer_cds(self):
        genome = Genome()
        cds = "ATG" + coding(10) + "ATG" + coding(30) + "TAA"  # an internal Met in frame
        long_gene = genome.gene(100, cds, tool="geneml", gene_id="A")
        inner = genome.gene(100 + 3 + 30 + 0, cds[33:], tool="tiberius", gene_id="B")  # the same frame, from the second ATG to the same stop
        assert inner.protein.startswith("M") and long_gene.protein.endswith(inner.protein)
        result = gate(genome, long_gene, inner)
        assert [m.candidate.tool for m in result.kept] == ["geneml"]
        (loser,) = result.rejected
        assert loser.rule == "same_strand_overlap" and loser.tool == "tiberius" and "geneml" in loser.reason and loser.value == f"{len(inner.cds)} nt"

    def test_equal_cds_from_two_tools_keep_one_deterministically(self):
        genome = Genome()
        cds = orf(50)
        first = genome.gene(100, cds, tool="tiberius", gene_id="T")
        second = genome.gene(100, cds, tool="geneml", gene_id="G")
        for order in ((first, second), (second, first)):
            result = gate(genome, *order)
            assert [m.candidate.tool for m in result.kept] == ["geneml"] and [r.tool for r in result.rejected] == ["tiberius"]

    def test_a_gene_inside_an_intron_of_another_does_not_overlap_it(self):
        genome = Genome(3000)
        cds = orf(100)
        outer = genome.gene(100, cds, exons=[100, len(cds) - 100], introns=[intron(400)], gene_id="OUT")
        inner = genome.gene(260, orf(40, seed=8), gene_id="IN")  # inside the 400-nt intron (201-600)
        assert outer.candidate.segments[0].end < inner.candidate.start and inner.candidate.end < outer.candidate.segments[1].start
        result = gate(genome, outer, inner)
        assert len(result.kept) == 2 and not result.rejected

    def test_an_antisense_gene_inside_an_intron_is_kept(self):
        genome = Genome(3000)
        cds = orf(100)
        outer = genome.gene(100, cds, exons=[100, len(cds) - 100], introns=[intron(400)], gene_id="OUT")
        inner = genome.gene(260, orf(40, seed=8), gene_id="IN", strand=-1)
        assert len(gate(genome, outer, inner).kept) == 2

    def test_the_first_ranked_transcript_of_a_gene_is_its_representative(self):
        genome = Genome(3000)
        cds = "ATG" + coding(20) + "ATG" + coding(40) + "TAA"
        primary = genome.gene(100, cds, gene_id="G", candidate_id="G_mRNA1")
        alt = genome.gene(100 + 63, cds[63:], gene_id="G", candidate_id="G_mRNA2")  # intact too: it starts at the internal ATG, in frame
        result = apply_gate([primary.candidate, alt.candidate], genome.sequence)
        assert [m.candidate.candidate_id for m in result.kept] == ["G_mRNA1"]
        (loser,) = result.rejected
        assert (loser.rule, loser.candidate_id, loser.value) == ("non_representative_transcript", "G_mRNA2", "rank 2 of 2")
        assert result.representative_not_first_rank == 0 and result.genes == 1 and result.candidates == 2

    def test_when_the_first_rank_is_not_intact_the_next_intact_transcript_stands_in_and_the_count_says_so(self):
        genome = Genome(3000)
        broken = genome.gene(100, "ATG" + coding(20) + "TGA" + coding(20) + "TAA", gene_id="G", candidate_id="G_mRNA1")
        good = genome.gene(1000, orf(40), gene_id="G", candidate_id="G_mRNA2")
        result = apply_gate([broken.candidate, good.candidate], genome.sequence)
        assert [m.candidate.candidate_id for m in result.kept] == ["G_mRNA2"] and result.kept[0].rank == 1
        assert result.representative_not_first_rank == 1 and [r.rule for r in result.rejected] == ["internal_stop"]

    def test_a_gene_none_of_whose_transcripts_is_intact_is_lost_with_every_reason(self):
        genome = Genome(3000)
        one = genome.gene(100, orf(40, start="CTG"), gene_id="G", candidate_id="G_mRNA1")
        two = genome.gene(1000, orf(40, stop=""), gene_id="G", candidate_id="G_mRNA2")
        result = apply_gate([one.candidate, two.candidate], genome.sequence)
        assert not result.kept and sorted(r.rule for r in result.rejected) == ["no_start_codon", "no_stop_codon"]

    def test_the_transcripts_of_two_genes_with_the_same_id_from_two_tools_are_two_genes(self):
        genome = Genome(3000)
        first = genome.gene(100, orf(40), tool="geneml", gene_id="g1")
        second = genome.gene(1000, orf(40, seed=9), tool="tiberius", gene_id="g1")
        assert len(gate(genome, first, second).kept) == 2


class TestAmbiguityCodes:
    def test_a_codon_with_an_ambiguity_code_is_kept_flagged_and_translated_as_the_standard_table_says(self):
        genome = Genome()
        cds = "ATG" + coding(10) + "ANG" + coding(10) + "TAA"
        placed = genome.gene(100, cds)
        (model,) = gate(genome, placed).kept
        assert model.flags == (FLAG_AMBIGUOUS,) and model.protein[11] == "X" and model.protein == placed.protein

    def test_an_ambiguity_code_that_every_resolution_translates_alike_is_still_flagged(self):
        genome = Genome()
        cds = "ATG" + coding(10) + "GCN" + coding(10) + "TAA"  # GCN is alanine whatever N is
        (model,) = gate(genome, genome.gene(100, cds)).kept
        assert FLAG_AMBIGUOUS in model.flags and model.protein[11] == "A"

    def test_an_ambiguity_code_outside_a_codon_the_protein_reads_is_not_flagged(self):
        genome = Genome()
        (model,) = gate(genome, genome.gene(100, orf(40))).kept
        assert FLAG_AMBIGUOUS not in model.flags

    def test_they_can_be_refused(self):
        genome = Genome()
        cds = "ATG" + coding(10) + "ANG" + coding(10) + "TAA"
        result = gate(genome, genome.gene(100, cds), allow_ambiguity_codes=False)
        assert only_rule(result) == "translation_failed" and "ambiguity" in result.rejected[0].reason


class TestLesions:
    """D6 and D7: protein alignments that signal a lesion (T558's miniprot)."""

    def _model(self):
        genome = Genome(3000)
        placed = genome.gene(1000, orf(100))
        return genome, placed

    @staticmethod
    def _alignment(start, end, *sites, strand=1, tool="miniprot"):
        return LesionAlignment(tool=tool, start=start, end=end, strand=strand, lesions=tuple(LesionSite(a, b, signal) for a, b, signal in sites))

    def test_a_consensus_that_spans_the_model_with_a_lesion_beyond_its_end_flags_the_model(self):
        genome, placed = self._model()
        end = placed.candidate.end
        lesion = self._alignment(900, end + 400, (end + 120, end + 122, "frameshift"))
        result = apply_gate([placed.candidate], genome.sequence, lesions=[lesion])
        (model,) = result.kept
        assert FLAG_LESION in model.flags and not result.deferred_lesion_loci

    def test_a_lesion_inside_the_model_flags_nothing(self):
        genome, placed = self._model()
        lesion = self._alignment(900, placed.candidate.end + 400, (1100, 1102, "internal_stop"))
        (model,) = apply_gate([placed.candidate], genome.sequence, lesions=[lesion]).kept
        assert FLAG_LESION not in model.flags

    def test_a_consensus_that_does_not_span_the_model_flags_nothing(self):
        genome, placed = self._model()
        lesion = self._alignment(1200, placed.candidate.end + 400, (placed.candidate.end + 200, placed.candidate.end + 202, "frameshift"))
        (model,) = apply_gate([placed.candidate], genome.sequence, lesions=[lesion]).kept
        assert FLAG_LESION not in model.flags

    def test_two_overlapping_lesion_alignments_make_one_consensus_that_spans_the_model(self):
        genome, placed = self._model()
        end = placed.candidate.end
        first = self._alignment(900, end - 50, (end + 5, end + 7, "frameshift"))
        second = self._alignment(end - 100, end + 300, (end + 250, end + 252, "internal_stop"))
        (model,) = apply_gate([placed.candidate], genome.sequence, lesions=[first, second]).kept
        assert FLAG_LESION in model.flags

    def test_the_other_strand_does_not_count(self):
        genome, placed = self._model()
        end = placed.candidate.end
        lesion = self._alignment(900, end + 400, (end + 120, end + 122, "frameshift"), strand=-1)
        result = apply_gate([placed.candidate], genome.sequence, lesions=[lesion])
        assert FLAG_LESION not in result.kept[0].flags and [locus.strand for locus in result.deferred_lesion_loci] == [-1]

    def test_a_lesion_consensus_with_no_model_on_it_is_a_deferred_locus_and_never_a_feature(self):
        genome, placed = self._model()
        lesions = [
            self._alignment(2000, 2600, (2300, 2302, "frameshift")),
            self._alignment(2400, 2800, (2500, 2502, "internal_stop"), tool="miniprot2"),
        ]
        result = apply_gate([placed.candidate], genome.sequence, lesions=lesions)
        (locus,) = result.deferred_lesion_loci
        assert (locus.start, locus.end, locus.strand, locus.alignments) == (2000, 2800, 1, 2)
        assert locus.signals == ["frameshift", "internal_stop"] and locus.tool == "miniprot+miniprot2" and "uncalled" in (locus.reason or "")
        assert len(result.kept) == 1  # the model elsewhere is untouched

    def test_no_lesion_evidence_means_no_flag_and_no_locus(self):
        genome, placed = self._model()
        result = apply_gate([placed.candidate], genome.sequence)
        assert result.deferred_lesion_loci == () and FLAG_LESION not in result.kept[0].flags


class TestTheLesionAtTheModel:
    """T581 (the user's decision of 2026-10-30, option B): the lesion flag also covers a model that ends at the stop codon a called lesion created and a model that holds a called
    frameshift inside its CDS. No model is dropped, no feature is added and no locus is listed for a model that lies on the lesion."""

    @staticmethod
    def _alignment(start, end, *sites, strand=1, tool="miniprot"):
        return LesionAlignment(tool=tool, start=start, end=end, strand=strand, lesions=tuple(LesionSite(a, b, signal) for a, b, signal in sites))

    @staticmethod
    def _kept(genome, placed, lesions):
        result = apply_gate([placed.candidate], genome.sequence, lesions=lesions)
        assert len(result.kept) == 1 and not result.deferred_lesion_loci and not result.rejected
        return result.kept[0]

    def test_the_cases_are_listed_once_each_in_the_order_they_are_reported(self):
        assert LESION_CASES == (CASE_BEYOND_CDS, CASE_ENDS_AT_STOP, CASE_FRAMESHIFT_IN_CDS) and len(set(LESION_CASES)) == 3

    @pytest.mark.parametrize("strand", [1, -1])
    def test_a_model_whose_terminal_stop_codon_is_the_site_of_a_called_stop_is_flagged(self, strand):
        genome = Genome(3000)
        placed = genome.gene(1000, orf(100), strand=strand)
        start, end = placed.candidate.start, placed.candidate.end
        codon = (end - 2, end) if strand == 1 else (start, start + 2)
        assert terminal_stop_extent(apply_gate([placed.candidate], genome.sequence).kept[0]) == codon
        lesion = self._alignment(start - 100, end + 400, (*codon, "internal_stop"), strand=strand)  # the references continue past the stop
        model = self._kept(genome, placed, [lesion])
        assert FLAG_LESION in model.flags
        assert lesion_cases(model, [item for item in gate_module._lesion_consensus([lesion])]) == (CASE_ENDS_AT_STOP,)

    def test_the_consensus_need_not_span_the_model_for_the_stop_case(self):
        genome = Genome(3000)
        placed = genome.gene(1000, orf(100))
        end = placed.candidate.end
        lesion = self._alignment(1200, end + 400, (end - 2, end, "internal_stop"))  # starts inside the model, as the references of the real stop copy do
        assert FLAG_LESION in self._kept(genome, placed, [lesion]).flags

    @pytest.mark.parametrize("shift", [-3, -1, 1])  # +3 is beyond the CDS: D6's own case, flagged since T551
    def test_a_stop_that_is_not_exactly_the_terminal_codon_flags_nothing(self, shift):
        genome = Genome(3000)
        placed = genome.gene(1000, orf(100))
        end = placed.candidate.end
        lesion = self._alignment(900, end + 400, (end - 2 + shift, end + shift, "internal_stop"))
        assert FLAG_LESION not in self._kept(genome, placed, [lesion]).flags

    def test_a_frameshift_on_the_terminal_stop_codon_is_a_frameshift_inside_the_cds_not_a_stop_case(self):
        genome = Genome(3000)
        placed = genome.gene(1000, orf(100))
        end = placed.candidate.end
        model = self._kept(genome, placed, [self._alignment(900, end + 400, (end - 2, end, "frameshift"))])
        assert lesion_cases(model, gate_module._lesion_consensus([self._alignment(900, end + 400, (end - 2, end, "frameshift"))])) == (CASE_FRAMESHIFT_IN_CDS,)

    @pytest.mark.parametrize("strand", [1, -1])
    def test_a_called_frameshift_inside_the_cds_flags_the_model_and_one_in_the_intron_does_not(self, strand):
        genome = Genome(4000)
        cds = orf(150)
        placed = genome.gene(1000, cds, exons=[200, len(cds) - 200], introns=[intron(60)], strand=strand)
        (first, second) = sorted(placed.segments)
        inside = (first[1] - 30, first[1] - 29)  # two bases of the exon next to the intron
        in_intron = (first[1] + 20, first[1] + 21)
        overlapping_boundary = (first[1], first[1] + 1)  # the last base of the exon and the first of the intron
        for site, flagged in [(inside, True), (in_intron, False), (overlapping_boundary, True)]:
            lesion = self._alignment(first[0] - 100, second[1] + 100, (*site, "frameshift"), strand=strand)
            model = self._kept(genome, placed, [lesion])
            assert (FLAG_LESION in model.flags) is flagged, site

    def test_a_frameshift_in_the_second_exon_of_a_model_is_inside_its_cds(self):
        genome = Genome(4000)
        cds = orf(150)
        placed = genome.gene(1000, cds, exons=[200, len(cds) - 200], introns=[intron(60)])
        (_, second) = sorted(placed.segments)
        lesion = self._alignment(second[0] + 10, second[1] + 300, (second[0] + 40, second[0] + 40, "frameshift"))  # a partial reference that starts inside the model
        assert FLAG_LESION in self._kept(genome, placed, [lesion]).flags

    def test_a_lesion_of_the_other_strand_flags_neither_case(self):
        genome = Genome(3000)
        placed = genome.gene(1000, orf(100))
        end = placed.candidate.end
        lesions = [
            self._alignment(900, end + 400, (end - 2, end, "internal_stop"), strand=-1),
            self._alignment(900, end + 400, (1100, 1101, "frameshift"), strand=-1),
        ]
        result = apply_gate([placed.candidate], genome.sequence, lesions=lesions)
        assert FLAG_LESION not in result.kept[0].flags and [locus.strand for locus in result.deferred_lesion_loci] == [-1]  # the two overlapping alignments are one consensus, with no model on its strand

    def test_a_model_with_no_stop_codon_has_no_terminal_stop_and_never_takes_the_stop_case(self):
        genome = Genome(1000)
        cds = orf(40, stop="")  # the ORF runs off the end of the sequence
        placed = genome.gene(1000 - len(cds) + 1, cds)
        (model,) = gate(genome, placed).kept
        assert model.partial_3 and terminal_stop_extent(model) is None
        lesion = self._alignment(placed.candidate.start - 50, 1000, (998, 1000, "internal_stop"))
        assert lesion_cases(model, gate_module._lesion_consensus([lesion])) == ()

    @pytest.mark.parametrize("strand", [1, -1])
    def test_a_stop_codon_an_intron_splits_has_the_extent_of_the_codon_and_its_intron(self, strand):
        genome = Genome(4000)
        cds = "ATG" + coding(60) + "TAA"  # the intron lies inside the stop codon: T | AA
        placed = genome.gene(1000, cds, exons=[len(cds) - 2, 2], introns=[intron(30)], strand=strand)
        low, high = sorted(placed.segments)  # on the plus strand the 2-nt exon is the high one, on the minus strand the low one
        two_nt, big = (high, low) if strand == 1 else (low, high)
        assert two_nt[1] - two_nt[0] + 1 == 2
        expected = (big[1], two_nt[1]) if strand == 1 else (two_nt[0], big[0])
        (model,) = apply_gate([placed.candidate], genome.sequence).kept
        assert terminal_stop_extent(model) == expected and expected[1] - expected[0] + 1 == 2 + 30 + 1  # the codon's three bases and the intron between them
        lesion = self._alignment(900, 3000, (*expected, "internal_stop"), strand=strand)
        assert FLAG_LESION in self._kept(genome, placed, [lesion]).flags

    def test_a_model_the_lesion_lies_beyond_keeps_its_old_case_and_the_cases_add_up(self):
        genome = Genome(3000)
        placed = genome.gene(1000, orf(100))
        end = placed.candidate.end
        lesions = [self._alignment(900, end + 400, (end + 120, end + 122, "frameshift"), (end - 2, end, "internal_stop"), (1100, 1101, "frameshift"))]
        (model,) = apply_gate([placed.candidate], genome.sequence, lesions=lesions).kept
        assert lesion_cases(model, gate_module._lesion_consensus(lesions)) == LESION_CASES and model.flags.count(FLAG_LESION) == 1

    def test_a_lesion_locus_with_a_kept_model_on_it_is_listed_once_on_the_model_and_not_as_a_locus(self):
        genome = Genome(3000)
        placed = genome.gene(1000, orf(100))
        end = placed.candidate.end
        result = apply_gate([placed.candidate], genome.sequence, lesions=[self._alignment(900, end + 400, (end - 2, end, "internal_stop"))])
        assert len(result.kept) == 1 and result.deferred_lesion_loci == () and result.as_record()["possible_truncation_at_lesion"] == 1 and result.as_record()["deferred_lesion_loci"] == 0


class TestTheResult:
    def test_the_same_candidates_in_any_order_of_genes_give_the_same_result(self):
        genome = Genome(6000)
        placed = [
            genome.gene(100, orf(60, seed=1), gene_id="A", tool="geneml"),
            genome.gene(1000, orf(60, seed=2), gene_id="B", tool="geneml", strand=-1),
            genome.gene(2000, orf(60, start="CTG", seed=3), gene_id="C", tool="geneml"),
            genome.gene(3000, orf(60, seed=4), gene_id="D", tool="tiberius"),
        ]
        forward = apply_gate([p.candidate for p in placed], genome.sequence)
        backward = apply_gate([p.candidate for p in reversed(placed)], genome.sequence)
        assert forward.kept == backward.kept and forward.rejected == backward.rejected
        assert [m.start for m in forward.kept] == sorted(m.start for m in forward.kept)

    def test_the_counts_the_report_records(self):
        genome = Genome(6000)
        placed = [
            genome.gene(100, orf(60, seed=1), gene_id="A"),
            genome.gene(1000, orf(60, start="CTG", seed=3), gene_id="C"),
            genome.gene(2000, "ATG" + coding(20) + "TGA" + coding(5) + "TAA", gene_id="D"),
        ]
        record = apply_gate([p.candidate for p in placed], genome.sequence).as_record()
        assert (record["candidates"], record["genes_proposed"], record["kept"], record["rejected"]) == (3, 3, 1, 2)
        assert record["rejected_by_rule"] == {"no_start_codon": 1, "internal_stop": 1}
        assert record["method"] == "funsuite-heuristic:gene-prediction-intact-gate" and record["parameters"]["min_intron_nt"] == 20

    def test_a_result_does_not_change_the_candidates(self):
        genome = Genome()
        placed = genome.gene(100, orf(60))
        before = copy.deepcopy(placed.candidate)
        apply_gate([placed.candidate], genome.sequence)
        assert placed.candidate == before

    def test_every_rule_a_rejection_names_is_a_rule_of_the_gate(self):
        genome = Genome(9000)
        placed = [
            genome.gene(100, "ATG" + coding(5) + "TGA" + coding(5) + "TAA", gene_id="a"),
            genome.gene(700, orf(30, start="CTG"), gene_id="b"),
            genome.gene(1300, orf(30, stop=""), gene_id="c"),
            genome.gene(1900, orf(30, stop="") + "T", gene_id="d"),
            genome.gene(2500, orf(60), exons=[100, len(orf(60)) - 100], introns=[intron(12)], gene_id="e"),
            genome.gene(3500, orf(60), exons=[100, len(orf(60)) - 100], introns=[intron(40, "CT", "AC")], gene_id="f"),
            genome.gene(4500, orf(60), exons=[100, len(orf(60)) - 100], introns=[intron(40)], phases=[0, 0], gene_id="g"),
            genome.gene(5500, "AT", gene_id="h"),
        ]
        result = apply_gate([p.candidate for p in placed], genome.sequence)
        assert not result.kept
        assert {item.rule for item in result.rejected} == {
            "internal_stop", "no_start_codon", "no_stop_codon", "frame_not_multiple_of_3", "intron_too_short", "splice_site_class", "phase_mismatch", "translation_failed"
        }
        assert set(gate_module.GATE_RULES) >= {item.rule for item in result.rejected}


class TestTheLocusTags:
    """T544 D9: ``<record id>_g<NNNNN>``, steps of ten, by start position."""

    def _kept(self, count: int):
        genome = Genome(400 * count + 400)
        placed = [genome.gene(100 + 400 * index, orf(30, seed=index + 1), gene_id=f"G{index}") for index in range(count)]
        return apply_gate([p.candidate for p in placed], genome.sequence).kept

    def test_the_tags_are_the_record_id_and_a_five_digit_ordinal_in_steps_of_ten_by_start(self):
        kept = self._kept(3)
        tags = assign_locus_tags(kept, "SSB000001.1")
        assert [tag for tag, _ in tags] == ["SSB000001.1_g00010", "SSB000001.1_g00020", "SSB000001.1_g00030"]
        assert [model.start for _, model in tags] == sorted(model.start for _, model in tags)

    def test_the_order_is_the_start_position_whatever_the_order_given(self):
        kept = self._kept(4)
        tags = assign_locus_tags(list(reversed(kept)), "X")
        assert [model.start for _, model in tags] == sorted(model.start for model in kept)

    def test_the_tag_is_a_pure_function_of_the_final_set(self):
        kept = self._kept(3)
        assert assign_locus_tags(kept, "SSB000001.1") == assign_locus_tags(kept, "SSB000001.1")

    def test_more_genes_than_the_digits_hold_widen_the_ordinal_and_stay_unique(self):
        scheme = LocusTagScheme(separator="_g", digits=2, step=10, keep_dots=True)
        kept = self._kept(12)
        tags = [tag for tag, _ in assign_locus_tags(kept, "R", scheme)]
        assert tags[0] == "R_g10" and tags[-1] == "R_g120" and len(set(tags)) == 12

    def test_the_dot_stays_in_the_tag_by_default_and_the_fallback_replaces_it(self):
        assert locus_tag_prefix("SSB000001.1") == "SSB000001.1"
        fallback = LocusTagScheme(separator="_g", digits=5, step=10, keep_dots=False)
        assert locus_tag_prefix("SSB000001.1", fallback) == "SSB000001_1"
        assert TOOL_DEFAULTS["gene_prediction"]["locus_tag"]["keep_dots"] is True

    def test_a_character_a_tag_cannot_hold_becomes_an_underscore(self):
        assert locus_tag_prefix("gi|123|ref|NC_007194.1| x") == "gi_123_ref_NC_007194.1__x"
        assert locus_tag_prefix("") == "sequence"

    def test_the_pairs_the_fasta_gff3_reader_would_cut_lose_their_separator(self):
        """``create_records_from_fasta_gff`` cuts a locus tag at ``-T`` and at ``.t`` (it reads a transcript suffix off a gene id)."""
        from funsuite_bgc_np.consolidation.genome_io import create_records_from_fasta_gff  # noqa: F401  (the reader the rule is about)

        assert locus_tag_prefix("Contig-T1") == "Contig_T1" and locus_tag_prefix("scaf.t2") == "scaf_t2"
        tag = f"{locus_tag_prefix('Contig-T1')}_g00010"
        assert "-T" not in tag and ".t" not in tag
