"""The lesion calls of miniprot's alignments and what the intact-model gate does with them (T558; T544 D6 and D7; ``docs/gene_prediction.md`` sections 4.9 and 5).

A single lesion-flagged alignment is not a lesion call: on intact RefSeq genes 8.7% to 25.3% of single alignments carry a false frameshift or stop, and the real intact window of these
tests has one (P79051). **A call needs flagged sites of at least two different organisms within 10 nt of one another on one strand** (the candidate) **and, since T580, that the alignments
that flag it are at least ``lesion_min_fraction`` (0.5) of the alignments of that strand whose span holds it.** The rules are tested on their own, with sites and spans made by
hand, and on the real alignments of ``tests/fixtures/gene_prediction/real/miniprot_af293_locus3k/`` (the intact window, one deleted base, one new stop codon, each on both strands),
whose sites are positioned by the CIGAR walk of :func:`~funsuite_bgc_np.gene_prediction.miniprot.alignment_sites`. The gate receives the alignments the calls confirm and, since T581, flags
``possible_truncation_at_lesion`` a kept model that ends at the stop codon a called lesion created and one that holds a called frameshift inside its CDS (beside D6's lesion outside the CDS).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from funsuite_bgc_np.gene_prediction import miniprot as mp
from funsuite_bgc_np.gene_prediction.candidates import CandidateSegment, GeneCandidate
from funsuite_bgc_np.gene_prediction import gate as gate_module
from funsuite_bgc_np.gene_prediction.gate import (
    CASE_BEYOND_CDS,
    CASE_ENDS_AT_STOP,
    CASE_FRAMESHIFT_IN_CDS,
    FLAG_LESION,
    LesionAlignment,
    LesionSite,
    apply_gate,
    lesion_cases,
)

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
        # eleven copies of them on the other strand add nothing to the ones that could have flagged it
        other_strand = [replace(a, strand=-1, alignment_id=f"{a.alignment_id}:minus") for a in sequence_free]
        assert mp.call_support(calls, [*sequence_free, *other_strand]) == {"LC001": (6, 11)}
        # a flagging alignment is always one of the ones that could have flagged it, so the fraction never passes 1
        assert mp.call_support(calls, [replace(a, strand=-1) for a in sequence_free]) == {"LC001": (6, 6)}


@dataclass(frozen=True)
class Span:
    """The four things :func:`~funsuite_bgc_np.gene_prediction.miniprot.call_support` reads of an alignment."""

    alignment_id: str
    strand: int
    start: int
    end: int


def spans(count: int, *, strand: int = 1, start: int = 1, end: int = 2000, prefix: str = "C") -> list[Span]:
    return [Span(f"{prefix}{index}", strand, start, end) for index in range(count)]


def support_of(flagging: int, covering: int, *, window: int = 10):
    """A candidate of two organisms flagged by ``flagging`` alignments, among ``covering`` alignments that span it: ``(candidates, support)``."""
    sites = [site(f"F{index}:1", str(10 * (index + 1)), 500 + index % 3) for index in range(flagging)]
    flagged = [Span(f"F{index}:1", 1, 1, 2000) for index in range(flagging)]
    candidates, _ = call(sites, window=window)
    return candidates, mp.call_support(candidates, [*flagged, *spans(covering - flagging)])


class TestTheSupportFraction:
    """T580, the user's decision of 2026-10-30 (option B): the alignments that flag a candidate are at least ``lesion_min_fraction`` of the alignments of its strand that span it."""

    def test_the_setting_is_one_half_and_zero_gives_the_rule_of_the_card_t558_alone(self):
        assert mp.settings()["lesion_min_fraction"] == 0.5
        candidates, support = support_of(2, 400)
        assert mp.confirm_calls(candidates, support, min_fraction=0.5) == ([], candidates)
        assert mp.confirm_calls(candidates, support, min_fraction=0.0) == (candidates, [])

    @pytest.mark.parametrize(
        ("flagging", "covering", "confirmed"),
        [(2, 4, True), (3, 5, True), (2, 5, False), (45, 45, True), (56, 56, True), (5, 6, True), (17, 398, False), (2, 506, False)],
    )
    def test_half_of_the_covering_alignments_is_enough_and_less_is_not(self, flagging, covering, confirmed):
        candidates, support = support_of(flagging, covering)
        assert support == {"LC001": (flagging, covering)}
        kept, low = mp.confirm_calls(candidates, support, min_fraction=0.5)
        assert (len(kept), len(low)) == ((1, 0) if confirmed else (0, 1))

    def test_the_comparison_is_the_quotient_so_a_fraction_equal_to_the_setting_is_kept(self):
        candidates, support = support_of(3, 10)
        assert mp.support_fraction(3, 10) == 0.3 and len(mp.confirm_calls(candidates, support, min_fraction=0.3)[0]) == 1
        assert mp.confirm_calls(candidates, support, min_fraction=0.31)[0] == [] and mp.support_fraction(1, 0) == 0.0

    def test_a_candidate_under_the_fraction_keeps_its_number_and_a_confirmed_one_does_not_move(self):
        sites = [site("A:1", "10", 100), site("B:1", "20", 103), site("C:1", "10", 900), site("D:1", "20", 905)]
        candidates, _ = call(sites)
        alignments = [Span("A:1", 1, 50, 300), Span("B:1", 1, 50, 300), *spans(8, start=50, end=300, prefix="X"), Span("C:1", 1, 800, 1000), Span("D:1", 1, 800, 1000)]
        support = mp.call_support(candidates, alignments)
        assert support == {"LC001": (2, 10), "LC002": (2, 2)}
        kept, low = mp.confirm_calls(candidates, support, min_fraction=0.5)
        assert [c.call_id for c in kept] == ["LC002"] and [c.call_id for c in low] == ["LC001"]

    def test_a_flagging_alignment_that_ends_inside_a_long_call_still_counts(self):
        # the chain 500-516 is flagged by three alignments; the first ends at 505, so its span does not hold the call, and it is a flagging alignment all the same
        sites = [site("A:1", "10", 500), site("B:1", "20", 508), site("C:1", "30", 516)]
        candidates, _ = call(sites)
        alignments = [Span("A:1", 1, 1, 505), Span("B:1", 1, 1, 2000), Span("C:1", 1, 1, 2000)]
        assert mp.call_support(candidates, alignments) == {"LC001": (3, 3)}

    def test_only_the_alignments_of_the_strand_of_the_call_could_have_flagged_it(self):
        minus, _ = call([site("F0:1", "10", 500, strand=-1), site("F1:1", "20", 503, strand=-1)])
        flagged = [Span("F0:1", -1, 1, 2000), Span("F1:1", -1, 1, 2000)]
        assert mp.call_support(minus, [*flagged, *spans(40, strand=1)]) == {"LC001": (2, 2)}  # forty alignments of the plus strand do not count
        assert mp.call_support(minus, [*flagged, *spans(40, strand=-1)]) == {"LC001": (2, 42)}

    def test_the_default_fraction_is_what_the_run_passes(self):
        # the Starship of T558: LC001 (45 of 45), LC004 (2 of 4), LC017 (56 of 56), LC018 (5 of 5), LC019 (5 of 6) are kept; the 14 others (0.4% to 15.6%) are not
        for flagging, covering in [(45, 45), (2, 4), (56, 56), (5, 5), (5, 6)]:
            assert mp.support_fraction(flagging, covering) >= mp.settings()["lesion_min_fraction"]
        for flagging, covering in [(7, 45), (4, 45), (3, 393), (17, 398), (2, 439), (2, 506)]:
            assert mp.support_fraction(flagging, covering) < mp.settings()["lesion_min_fraction"]


#: The production setting; ``real_window(name)`` alone applies the two-organism rule of the card T558 (a fraction of 0), the first thing these tests pin.
FRACTION = mp.settings()["lesion_min_fraction"]


def real_window(name: str, min_fraction: float = 0.0):
    """``(sequence, alignments, sites, calls, unconfirmed sites, classes)`` of a real window: the calls are the candidates that at least ``min_fraction`` of the covering
    alignments flag and the unconfirmed sites are those of the groups with too few organisms and of the candidates under the fraction."""
    sequence = "".join(line.strip() for line in (WINDOWS / f"{name}.fa").read_text().splitlines() if not line.startswith(">")).upper()
    alignments = mp.parse_alignments((WINDOWS / f"{name}.gff").read_text())
    sites = [
        mp.SiteRecord(a.alignment_id, a.target_id, "light_set", ORIGINS[a.target_id].organism_key, a.strand, s.start, s.end, s.signal)
        for a in alignments
        if a.lesion_flagged
        for s in mp.alignment_sites(a, sequence)
    ]
    candidates, unconfirmed = call(sites)
    calls, low = mp.confirm_calls(candidates, mp.call_support(candidates, alignments), min_fraction=min_fraction)
    unconfirmed = [*unconfirmed, *(s for candidate in low for s in candidate.sites)]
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

    def test_the_support_fraction_keeps_the_stop_and_the_main_frameshift_and_leaves_the_second_one_unconfirmed(self):
        # T580: with eleven references the shares are 55% (the new stop codon), 73% (the deleted base) and 27% (the second call, 3 organisms at 1306-1307)
        _, alignments, _, candidates, _, _ = real_window("lesion_frameshift")
        support = mp.call_support(candidates, alignments)
        assert support == {"LC001": (8, 11), "LC002": (3, 11)}
        kept, low = mp.confirm_calls(candidates, support, min_fraction=FRACTION)
        assert [c.call_id for c in kept] == ["LC001"] and [c.call_id for c in low] == ["LC002"]  # the confirmed call keeps its number
        assert round(mp.support_fraction(*support["LC002"]), 4) == 0.2727
        _, _, _, calls, unconfirmed, classes = real_window("lesion_frameshift", FRACTION)
        assert [c.call_id for c in calls] == ["LC001"]
        # the three alignments that flag only the second call are lesion_unconfirmed now; the eight that flag the first are called
        assert list(classes.values()).count(mp.CLASS_LESION_CALLED) == 8 and list(classes.values()).count(mp.CLASS_LESION_UNCONFIRMED) == 3
        assert {(s.alignment_id, s.start) for s in low[0].sites} <= {(s.alignment_id, s.start) for s in unconfirmed}  # its sites are unconfirmed sites
        _, alignments, _, stop_candidates, _, _ = real_window("lesion_stop")
        assert mp.confirm_calls(stop_candidates, mp.call_support(stop_candidates, alignments), min_fraction=FRACTION)[1] == []  # 6 of 11: kept

    def test_the_gate_gets_only_the_alignments_of_the_confirmed_calls(self):
        _, alignments, _, calls, _, _ = real_window("lesion_frameshift", FRACTION)
        given = mp.lesion_alignments(alignments, calls)
        assert len(given) == 8 and all(item.lesions == tuple(item.lesions) and 1276 <= item.lesions[0].start <= 1295 for item in given)
        _, alignments, _, all_calls, _, _ = real_window("lesion_frameshift")
        assert len(mp.lesion_alignments(alignments, all_calls)) == 11

    def test_the_table_says_which_group_each_site_is_in_and_the_fraction_of_a_candidate_that_was_not_confirmed(self):
        _, alignments, sites, _, _, _ = real_window("lesion_frameshift")
        candidates, few = call(sites)
        support = mp.call_support(candidates, alignments)
        kept, low = mp.confirm_calls(candidates, support, min_fraction=FRACTION)
        by_id = {a.alignment_id: a for a in alignments}
        rows = mp.lesion_rows(by_id, kept, low, few, ORIGINS, support)
        assert len(rows) == len(sites) == 13 and set(rows[0]) == set(mp.LESION_COLUMNS)
        by_status = {status: [r for r in rows if r["status"] == status] for status in (mp.STATUS_CALLED, mp.STATUS_LOW_FRACTION, mp.STATUS_FEW_ORGANISMS)}
        assert [len(v) for v in by_status.values()] == [8, 3, 2]
        assert {(r["call"], r["candidate"], r["call_flagging"], r["call_covering"], r["call_fraction"]) for r in by_status[mp.STATUS_CALLED]} == {("LC001", "LC001", "8", "11", "0.7273")}
        # a candidate under the fraction is no call, and its row says which candidate it is, its span and its fraction
        assert {(r["call"], r["candidate"], r["call_start"], r["call_end"], r["call_organisms"], r["call_flagging"], r["call_covering"], r["call_fraction"]) for r in by_status[mp.STATUS_LOW_FRACTION]} == {
            ("", "LC002", "1306", "1307", "3", "3", "11", "0.2727")
        }
        # a site of a group with one organism has no call, no candidate and no numbers
        assert {(r["call"], r["candidate"], r["call_start"], r["call_flagging"], r["call_fraction"]) for r in by_status[mp.STATUS_FEW_ORGANISMS]} == {("", "", "", "", "")}
        assert [int(r["start"]) for r in rows] == sorted(int(r["start"]) for r in rows)

    @pytest.mark.parametrize("min_fraction", [0.0, FRACTION])
    @pytest.mark.parametrize("name", ["lesion_frameshift", "lesion_stop"])
    def test_the_minus_strand_copy_gives_the_mirrored_calls(self, name, min_fraction):
        plus = real_window(name, min_fraction)
        minus = real_window(f"{name}_minus", min_fraction)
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
        # P79051's unconfirmed frameshift at 873 is left out; the site carries the id of the call that confirmed it (T628)
        assert all(item.lesions == (LesionSite(1906, 1908, "internal_stop", calls[0].call_id),) for item in given)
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
        sequence, alignments, _, calls, _, _ = real_window(name, FRACTION)  # the calls the run hands the gate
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
    def test_a_model_that_ends_at_the_new_stop_codon_is_kept_and_flagged(self, name):
        """What a predictor would call on the stop copy is the gene cut at the new stop. D6 as T544 worded it (the lesion lies *outside* the model's CDS) did not see it: the lesion is the
        model's own last codon. T581 (option B) flags it, with no model dropped and no locus listed."""
        sequence, alignments, _, calls, _, _ = real_window(name, FRACTION)
        strand = -1 if name.endswith("minus") else 1
        lesions = mp.lesion_alignments(alignments, calls)
        built = model(TRUNCATED_MODEL, strand, len(sequence), "g")
        result = apply_gate([built], sequence, lesions=lesions)
        assert len(result.kept) == 1 and result.rejected == () and result.deferred_lesion_loci == ()
        kept = result.kept[0]
        assert kept.flags == (FLAG_LESION,) and result.as_record()["possible_truncation_at_lesion"] == 1
        assert lesion_cases(kept, gate_module._lesion_consensus(lesions)) == (CASE_ENDS_AT_STOP,)  # the references continue 480 nt past the model: the consensus does not span it
        assert gate_module.terminal_stop_extent(kept) == ((1906, 1908) if strand == 1 else (len(sequence) - 1908 + 1, len(sequence) - 1906 + 1))

    @pytest.mark.parametrize("name", ["lesion_frameshift", "lesion_frameshift_minus"])
    def test_a_model_that_follows_the_shifted_frame_is_kept_and_flagged(self, name):
        """The frameshift copy of the window has no stop in the shifted frame of the real gene, so no predictor's model of it exists. The ORF below is DERIVED from the window's own
        sequence (an ATG at 934 and the first stop in its frame, 1306-1308, which holds the called deleted base at 1276-1295), not a predictor's output: it shows what the rule does to a
        model a predictor would make by following a shifted frame to a stop."""
        sequence, alignments, _, calls, _, _ = real_window(name, FRACTION)
        strand = -1 if name.endswith("minus") else 1
        plus = real_window("lesion_frameshift")[0]
        assert plus[933:936] == "ATG" and plus[1305:1308] == "TGA" and all(plus[i : i + 3] not in ("TAA", "TAG", "TGA") for i in range(933, 1305, 3))
        lesions = mp.lesion_alignments(alignments, calls)
        result = apply_gate([model([(934, 1308)], strand, len(sequence), "g")], sequence, lesions=lesions)
        assert len(result.kept) == 1 and result.deferred_lesion_loci == ()
        assert result.kept[0].flags == (FLAG_LESION,)
        assert lesion_cases(result.kept[0], gate_module._lesion_consensus(lesions)) == (CASE_FRAMESHIFT_IN_CDS,)  # the one confirmed call; the second (27%) is not a call
        # the rule of the card T558 alone also calls the second site, 1306-1307 (the stop codon itself): the same case
        every_call = mp.lesion_alignments(*(real_window(name)[i] for i in (1, 3)))
        assert lesion_cases(result.kept[0], gate_module._lesion_consensus(every_call)) == (CASE_FRAMESHIFT_IN_CDS,)

    def test_the_cases_are_told_apart_by_the_real_calls_and_the_full_geneml_model_is_still_rejected(self):
        # the full model of the gene is rejected on every lesion copy (internal stop), the truncated one is kept: the flag does not change which models are kept
        for name, strand in [("lesion_stop", 1), ("lesion_stop_minus", -1)]:
            sequence, alignments, _, calls, _, _ = real_window(name, FRACTION)
            lesions = mp.lesion_alignments(alignments, calls)
            full = apply_gate([model(GENEML_MODEL, strand, len(sequence), "g")], sequence, lesions=lesions)
            assert full.kept == () and [item.rule for item in full.rejected] == ["internal_stop"] and len(full.deferred_lesion_loci) == 1
        assert CASE_BEYOND_CDS != CASE_ENDS_AT_STOP != CASE_FRAMESHIFT_IN_CDS


# --------------------------------------------------------------------------------------------------------------------------------------------------------
# T554: the lesion copies of one Starship gene, run for real (integration tier), and the guard's refusal of a whole genome
# --------------------------------------------------------------------------------------------------------------------------------------------------------

import os  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gene_prediction_golden_kit as kit  # noqa: E402

LESION_COPIES = ("del1", "ins1", "stop")


def _kept_models_are_intact(genbank: Path) -> list[tuple[str, list[tuple[int, int]]]]:
    """Every CDS of Gene Prediction's GenBank, derived again from the sequence (not from the report): a whole number of codons, no internal stop, the stored translation equal.

    Returns ``(locus_tag, [(start, end) ...])`` for each, 1-based inclusive, in genomic order."""
    from Bio import SeqIO

    record = SeqIO.read(genbank, "genbank")
    found = []
    for feature in record.features:
        if feature.type != "CDS":
            continue
        tag = feature.qualifiers["locus_tag"][0]
        partial = any(part.start.__class__.__name__ != "ExactPosition" or part.end.__class__.__name__ != "ExactPosition" for part in feature.location.parts)
        coding = feature.extract(record.seq)
        codon_start = int(feature.qualifiers.get("codon_start", ["1"])[0])
        coding = coding[codon_start - 1 :]
        if not partial:
            assert len(coding) % 3 == 0, f"{tag}: {len(coding)} nt in the CDS, a frameshift"
        protein = str(coding[: len(coding) - len(coding) % 3].translate(table=1))
        assert "*" not in protein.rstrip("*"), f"{tag}: an internal stop codon in a kept model"
        assert protein.rstrip("*") == feature.qualifiers["translation"][0], f"{tag}: the stored translation is not the CDS's"
        found.append((tag, sorted((int(part.start) + 1, int(part.end)) for part in feature.location.parts)))
    return found


@pytest.mark.integration
@pytest.mark.parametrize("lesion", LESION_COPIES)
def test_a_lesioned_starship_gene_is_never_kept_whole_and_no_kept_model_has_a_stop_or_a_frameshift(lesion: str, tmp_path: Path) -> None:
    """The real default strategy on the Starship with one gene broken by one base (``scripts/make_lesion_fixtures.py``): the gate and the protein evidence must
    leave no kept model with an internal stop or a frameshift, and the golden's own model of the gene, which the change breaks, must not come back as it was."""
    reference = kit.GoldenRun("SSB000004.1", "combined", "combined")
    reason = kit.missing_for(reference)
    if reason:
        pytest.skip(reason)
    script_path = REPO_ROOT / "scripts" / "make_lesion_fixtures.py"
    import importlib.util

    spec = importlib.util.spec_from_file_location("make_lesion_fixtures", script_path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    summary = script.write_lesions(tmp_path / "copies")
    done = kit.run_gene_prediction(reference, tmp_path / "out", assembly=tmp_path / "copies" / lesion / "SSB000004.1.fasta")
    assert done.returncode == 0, f"funsuite gene-prediction exited {done.returncode}:\n{done.stdout[-1500:]}\n{done.stderr[-1500:]}"
    kept = _kept_models_are_intact(tmp_path / "out" / "SSB000004.1.gbk")
    assert kept, "no gene was kept at all: the other genes of the Starship are intact"
    original = [tuple(part) for part in summary["cds"]]
    assert all([tuple(p) for p in parts] != original for _, parts in kept), f"{lesion}: the broken gene was kept with its original structure"


WHOLE_GENOME_VARIABLE = "FUNSUITE_AF293_GENOME"


@pytest.mark.integration
@pytest.mark.parametrize("suffix", [".gbff", ".fna"])
def test_the_guard_refuses_the_whole_af293_genome(suffix: str) -> None:
    """GCF_000002655.1 (the RefSeq assembly of Af293: 8 sequences, 29.4 Mb) is refused by the guard, on its record count, as the annotated GenBank (``.gbff``) and as the
    FASTA (``.fna``), and the command exits 1 saying why. ``FUNSUITE_AF293_GENOME`` names the assembly's directory (``data/genomes/GCF_000002655.1/`` of a checkout that holds it)
    or one of its files; the files are read only."""
    named = os.environ.get(WHOLE_GENOME_VARIABLE)
    if not named or not Path(named).exists():
        pytest.skip(f"{WHOLE_GENOME_VARIABLE} is not set to the directory of GCF_000002655.1 (or its .gbff or .fna file)")
    root = Path(named)
    candidates = sorted(root.glob(f"*{suffix}")) if root.is_dir() else [root] if root.suffix == suffix else []
    if not candidates:
        pytest.skip(f"{WHOLE_GENOME_VARIABLE} names no {suffix} file of the assembly")
    from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input

    guard = check_single_sequence_input(candidates[0], 1_192_580)
    assert not guard.accepted
    assert "record_count" in {refusal.code for refusal in guard.refusals}
    done = subprocess.run([sys.executable, "-m", "funsuite_bgc_np.cli", "gene-prediction", "--assembly", str(candidates[0]), "--check-input"], capture_output=True, text=True, check=False)
    assert done.returncode == 1 and "Limit: exactly 1 record" in done.stderr, done.stderr[-800:]
