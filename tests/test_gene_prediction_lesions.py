"""The lesion calls of miniprot's alignments and what the intact-model gate does with them (T558; T544 D6 and D7; ``docs/gene_prediction.md`` sections 4.9 and 5).

A single lesion-flagged alignment is not a lesion call: on intact RefSeq genes 8.7% to 25.3% of single alignments carry a false frameshift or stop, and the real intact window of these
tests has one (P79051). **A call needs flagged sites of at least two different organisms within 10 nt of one another on one strand.** The rule is tested on its own, with sites made by
hand, and on the real alignments of ``tests/fixtures/gene_prediction/real/miniprot_af293_locus3k/`` (the intact window, one deleted base, one new stop codon, each on both strands),
whose sites are positioned by the CIGAR walk of :func:`~funsuite_bgc_np.gene_prediction.miniprot.alignment_sites`. The gate receives the alignments the calls confirm.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from funsuite_bgc_np.gene_prediction import miniprot as mp
from funsuite_bgc_np.gene_prediction.candidates import CandidateSegment, GeneCandidate
from funsuite_bgc_np.gene_prediction.gate import FLAG_LESION, LesionAlignment, LesionSite, apply_gate

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL = REPO_ROOT / "tests" / "fixtures" / "gene_prediction" / "real"
WINDOWS = REAL / "miniprot_af293_locus3k"
ORIGINS = mp.read_light_set_origins(REAL / "metaeuk_af293_frag60k" / "light_set.subset.tsv")


def site(alignment: str, organism: str, start: int, end: int | None = None, *, signal: str = mp.SIGNAL_FRAMESHIFT, strand: int = 1) -> mp.SiteRecord:
    return mp.SiteRecord(alignment, alignment.split(":")[0], "light_set", organism, strand, start, start if end is None else end, signal)


def call(sites: list[mp.SiteRecord], **kwargs):
    return mp.call_lesions(sites, min_organisms=kwargs.get("min_organisms", 2), window=kwargs.get("window", 10))


class TestTheRule:
    def test_two_organisms_within_ten_nt_make_a_call(self):
        calls, unconfirmed = call([site("A:1", "10", 500), site("B:1", "20", 510)])
        assert unconfirmed == [] and len(calls) == 1
        only = calls[0]
        assert (only.call_id, only.start, only.end, only.strand, only.organisms, len(only.sites), only.signals) == ("LC001", 500, 510, 1, 2, 2, ("frameshift",))

    def test_the_window_is_ten_nt_inclusive_between_the_end_of_one_site_and_the_start_of_the_next(self):
        assert len(call([site("A:1", "10", 500, 502), site("B:1", "20", 512)])[0]) == 1  # 512 - 502 = 10
        calls, unconfirmed = call([site("A:1", "10", 500, 502), site("B:1", "20", 513)])  # 11
        assert calls == [] and len(unconfirmed) == 2

    def test_one_organism_is_not_two_references(self):
        # three proteins of one organism (the three S. pombe proteins of the real window, say) flag the same base
        calls, unconfirmed = call([site("A:1", "284812", 500), site("B:1", "284812", 500), site("C:1", "284812", 503)])
        assert calls == [] and len(unconfirmed) == 3

    def test_a_site_of_another_strand_never_joins(self):
        calls, unconfirmed = call([site("A:1", "10", 500, strand=1), site("B:1", "20", 500, strand=-1)])
        assert calls == [] and {s.strand for s in unconfirmed} == {1, -1}

    def test_sites_chain_so_a_span_can_be_longer_than_the_window(self):
        sites = [site("A:1", "10", 500), site("B:1", "20", 508), site("C:1", "30", 516), site("D:1", "40", 540)]
        calls, unconfirmed = call(sites)
        assert [(c.start, c.end, c.organisms) for c in calls] == [(500, 516, 3)] and [s.alignment_id for s in unconfirmed] == ["D:1"]

    def test_a_frameshift_and_a_stop_of_two_organisms_are_one_lesion(self):
        calls, _ = call([site("A:1", "10", 500, signal=mp.SIGNAL_FRAMESHIFT), site("B:1", "20", 504, 506, signal=mp.SIGNAL_STOP)])
        assert len(calls) == 1 and calls[0].signals == ("frameshift", "internal_stop") and (calls[0].start, calls[0].end) == (500, 506)

    def test_the_number_of_organisms_needed_is_a_setting(self):
        sites = [site("A:1", "10", 500), site("B:1", "20", 504)]
        assert len(call(sites, min_organisms=2)[0]) == 1 and call(sites, min_organisms=3)[0] == []
        assert mp.settings()["lesion_min_organisms"] == 2 and mp.settings()["lesion_window_nt"] == 10

    def test_calls_are_numbered_by_position_whatever_the_order_of_the_input(self):
        sites = [site("A:1", "10", 900), site("B:1", "20", 905), site("C:1", "10", 100), site("D:1", "20", 103), site("E:1", "10", 400, strand=-1), site("F:1", "20", 402, strand=-1)]
        forward, _ = call(sites)
        backward, _ = call(sites[::-1])
        assert [(c.call_id, c.start, c.strand) for c in forward] == [("LC001", 100, 1), ("LC002", 400, -1), ("LC003", 900, 1)]
        assert [(c.call_id, c.start, c.strand) for c in backward] == [(c.call_id, c.start, c.strand) for c in forward]

    def test_the_organism_is_the_taxon_id_and_an_orthodb_protein_names_it_in_its_id(self):
        assert mp.orthodb_taxon("330879_0:000157") == "330879" and mp.ProteinOrigin("X", "orthodb", "330879", "330879_0").organism_key == "330879"
        assert mp.ProteinOrigin("X", "light_set", "", "Some fungus").organism_key == "name:Some fungus"  # a light-set protein with no taxon id is told by its organism's name
        assert ORIGINS["P79051"].organism_key == ORIGINS["O60177"].organism_key == "284812"  # two S. pombe proteins are one organism

    def test_support_counts_the_alignments_that_flag_and_the_ones_that_could_have(self):
        sequence_free = mp.parse_alignments((WINDOWS / "lesion_stop.gff").read_text())
        sites = [
            mp.SiteRecord(a.alignment_id, a.target_id, "light_set", ORIGINS[a.target_id].organism_key, 1, 1906, 1908, mp.SIGNAL_STOP)
            for a in sequence_free
            if a.stops
        ]
        calls, _ = call(sites)
        assert mp.call_support(calls, sequence_free) == {"LC001": (6, 11)}  # six of the eleven alignments that span the codon flag it
        assert mp.call_support(calls, [replace(a, strand=-1) for a in sequence_free]) == {"LC001": (6, 0)}


def real_window(name: str):
    """``(sequence, alignments, sites, calls, unconfirmed, classes)`` of a real window."""
    sequence = "".join(line.strip() for line in (WINDOWS / f"{name}.fa").read_text().splitlines() if not line.startswith(">")).upper()
    alignments = mp.parse_alignments((WINDOWS / f"{name}.gff").read_text())
    sites = [
        mp.SiteRecord(a.alignment_id, a.target_id, "light_set", ORIGINS[a.target_id].organism_key, a.strand, s.start, s.end, s.signal)
        for a in alignments
        if a.lesion_flagged
        for s in mp.alignment_sites(a, sequence)
    ]
    calls, unconfirmed = call(sites)
    called = {s.alignment_id for c in calls for s in c.sites}
    classes = {a.alignment_id: mp.classify(a, a.alignment_id in called, min_coverage=0.5) for a in alignments}
    return sequence, alignments, sites, calls, unconfirmed, classes


class TestTheRealWindows:
    def test_the_intact_window_has_one_false_frameshift_and_no_call(self):
        _, alignments, sites, calls, unconfirmed, classes = real_window("lesion_intact")
        assert len(sites) == 1 and calls == [] and [(s.alignment_id, s.start, s.signal) for s in unconfirmed] == [("P79051:1", 873, "frameshift")]
        assert classes["P79051:1"] == mp.CLASS_LESION_UNCONFIRMED
        assert sorted(classes.values()).count(mp.CLASS_INTACT) == 10
        assert mp.lesion_alignments(alignments, calls) == []  # the gate is given nothing

    def test_the_deleted_base_is_called_by_several_organisms_a_few_nt_either_side_of_it(self):
        _, _, _, calls, unconfirmed, classes = real_window("lesion_frameshift")
        assert [(c.call_id, c.start, c.end, c.organisms, len(c.sites), c.signals) for c in calls] == [
            ("LC001", 1276, 1295, 6, 8, ("frameshift",)),
            ("LC002", 1306, 1307, 3, 3, ("frameshift",)),
        ]
        assert all(abs(c.start - 1300) <= 24 and abs(c.end - 1300) <= 24 for c in calls)  # miniprot places a gap where the alignment scores best, not where the base was deleted
        assert sorted((s.alignment_id, s.start) for s in unconfirmed) == [("O13762:1", 1334), ("P79051:1", 873)]  # single references: not calls
        # all eleven alignments have a site in a call; the two single-reference sites belong to alignments that are called by their other site
        assert list(classes.values()).count(mp.CLASS_LESION_CALLED) == 11 and mp.CLASS_LESION_UNCONFIRMED not in classes.values()

    def test_the_new_stop_codon_is_called_by_four_organisms_and_the_pombe_proteins_count_once(self):
        _, alignments, _, calls, unconfirmed, classes = real_window("lesion_stop")
        assert [(c.start, c.end, c.organisms, len(c.sites), c.signals) for c in calls] == [(1906, 1908, 4, 6, ("internal_stop",))]
        assert sorted(s.alignment_id for s in calls[0].sites) == ["O13762:1", "O60177:1", "P79051:1", "Q5ACX1:1", "Q6BIP2:1", "Q6CJM4:1"]
        assert sorted((s.alignment_id, s.start) for s in unconfirmed) == [("P36607:1", 1627), ("P79051:1", 873), ("Q5BHD6:1", 1920)]
        assert classes["P79051:1"] == mp.CLASS_LESION_CALLED  # one alignment: an unconfirmed frameshift and a called stop; the call decides the class
        assert mp.call_support(calls, alignments) == {"LC001": (6, 11)}

    @pytest.mark.parametrize("name", ["lesion_frameshift", "lesion_stop"])
    def test_the_minus_strand_copy_gives_the_mirrored_calls(self, name):
        plus = real_window(name)
        minus = real_window(f"{name}_minus")
        assert all(c.strand == -1 for c in minus[3]) and len(plus[3]) == len(minus[3])
        # the frameshift window is 2,999 bp (one base deleted), the stop window 3,000: the mirror of a position is (length - position + 1)
        length = len(minus[0])
        assert sorted((length - c.end + 1, length - c.start + 1, c.organisms, len(c.sites), c.signals) for c in plus[3]) == sorted(
            (c.start, c.end, c.organisms, len(c.sites), c.signals) for c in minus[3]
        )

    def test_the_gate_receives_only_the_sites_a_call_confirms(self):
        _, alignments, _, calls, _, _ = real_window("lesion_stop")
        given = mp.lesion_alignments(alignments, calls)
        assert len(given) == 6 and all(isinstance(item, LesionAlignment) and item.tool == "miniprot" for item in given)
        assert all(item.lesions == (LesionSite(1906, 1908, "internal_stop"),) for item in given)  # P79051's unconfirmed frameshift at 873 is left out
        spans = {(item.start, item.end) for item in given}
        assert (213, 2379) in spans and all(item.strand == 1 for item in given)


def model(segments: list[tuple[int, int]], strand: int, length: int, tag: str) -> GeneCandidate:
    """A geneML-style candidate on a window: ``segments`` are plus-window coordinates; the minus windows are the reverse complement of the plus ones, so the model is mirrored."""
    if strand == -1:
        segments = sorted((length - end + 1, length - start + 1) for start, end in segments)
    parts = tuple(CandidateSegment(start, end, 0) for start, end in segments)
    return GeneCandidate("geneml", "upstream:geneml@1.3.2", tag, tag, "x", parts[0].start, parts[-1].end, strand, parts)


#: geneML's real primary transcript of this gene (``geneml_af293_chr1_frag60k.cds_structures.txt``, GML000001_mRNA1): ATG at 63, stop codon at 2416-2418.
GENEML_MODEL = [(63, 821), (943, 2418)]
#: The model a predictor makes of the stop copy: it ends at the new stop codon (1906-1908), which is in frame with geneML's.
TRUNCATED_MODEL = [(63, 821), (943, 1908)]


class TestTheGate:
    """The real alignments of each window and a real gene model on it. On the intact window the model is kept; on a lesion copy it is not, and the lesion is listed."""

    @pytest.mark.parametrize("name", ["lesion_intact", "lesion_intact_minus"])
    def test_the_intact_model_is_kept_unflagged_when_the_only_flag_is_a_single_reference(self, name):
        sequence, alignments, _, calls, _, _ = real_window(name)
        strand = -1 if name.endswith("minus") else 1
        result = apply_gate([model(GENEML_MODEL, strand, len(sequence), "g")], sequence, lesions=mp.lesion_alignments(alignments, calls))
        expected = (63, 2418) if strand == 1 else (len(sequence) - 2418 + 1, len(sequence) - 63 + 1)
        assert [(kept.start, kept.end, kept.flags) for kept in result.kept] == [(*expected, ())]
        assert result.deferred_lesion_loci == () and result.rejected == ()

    @pytest.mark.parametrize("name", ["lesion_frameshift", "lesion_stop", "lesion_frameshift_minus", "lesion_stop_minus"])
    def test_no_kept_model_holds_a_lesion_and_every_called_lesion_is_in_a_deferred_locus(self, name):
        sequence, alignments, _, calls, _, _ = real_window(name)
        strand = -1 if name.endswith("minus") else 1
        result = apply_gate([model(GENEML_MODEL, strand, len(sequence), "g")], sequence, lesions=mp.lesion_alignments(alignments, calls))
        assert result.kept == () and [item.rule for item in result.rejected] == ["internal_stop"]
        assert len(result.deferred_lesion_loci) == 1
        locus = result.deferred_lesion_loci[0]
        assert locus.strand == strand and locus.tool == "miniprot" and locus.reason.startswith("uncalled")
        for lesion in calls:
            assert locus.start <= lesion.start and lesion.end <= locus.end and lesion.strand == locus.strand
        assert set(locus.signals) == {signal for lesion in calls for signal in lesion.signals}
        assert locus.alignments == len(mp.lesion_alignments(alignments, calls))

    @pytest.mark.parametrize("name", ["lesion_stop", "lesion_stop_minus"])
    def test_a_model_that_ends_at_the_new_stop_codon_is_kept_and_not_flagged_by_d6_as_written(self, name):
        """What a predictor would call on the stop copy is the gene cut at the new stop. D6 (T544: the lesion lies *outside* the model's CDS) does not see it: the lesion
        is the model's own last codon, so the model is kept, unflagged, and no deferred locus is listed. The gap is the decision card T581; this test records today's behaviour."""
        sequence, alignments, _, calls, _, _ = real_window(name)
        strand = -1 if name.endswith("minus") else 1
        result = apply_gate([model(TRUNCATED_MODEL, strand, len(sequence), "g")], sequence, lesions=mp.lesion_alignments(alignments, calls))
        assert len(result.kept) == 1 and result.kept[0].flags == () and FLAG_LESION not in result.kept[0].flags and result.deferred_lesion_loci == ()
