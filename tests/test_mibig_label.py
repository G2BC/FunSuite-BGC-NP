"""KnownClusterBlast coverage metrics, one-to-one similarity and the label eligibility of a hit (T479; board decisions 56, 58).

Three layers: the pure functions of ``consolidation.mibig_label`` on synthetic pairs (the unit cases of the card), the same
functions on real *A. fumigatus* Af293 data (``tests/fixtures/mibig_label/``, README there: the card's "14 of 27" and "0 of 123"),
and the consolidation's choice of a BGC's analogue (``merger.judge_mibig_hits``), which Chemical Structure's ``analog_hit`` reads.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from funsuite_bgc_np.consolidation.merger import core_extent_genes_of, judge_mibig_hits
from funsuite_bgc_np.consolidation.mibig_label import (
    BORDERLINE,
    KNOWN_CLUSTER_CURATED,
    KNOWN_CLUSTER_NONE,
    KNOWN_CLUSTER_WEAK,
    LabelRule,
    annotate_hit,
    choose_analogue,
    hit_known_cluster,
    hit_pairs,
    is_ripp_reference,
    kcb_metrics,
    known_cluster_status,
    known_cluster_wording,
    label_allows,
    label_decision,
    label_refusal,
    mibig_label_rule_metadata,
    one_to_one_size,
    pairs_no_gene_of_bgc,
)
from funsuite_bgc_np.consolidation.models import CoreExtent, CoreRun, GeneFeature
from funsuite_bgc_np.consolidation.parsers.antismash import _kcb_top_hit
from funsuite_bgc_np.consolidation.parsers.base import RawBGC
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "mibig_label"
#: The rule of T479 as it was before T503: the query-coverage floor over all the genes of the BGC (the envelope).
RULE = LabelRule(min_ref_genes=3, require_core_match=True, min_query_coverage=0.20, min_similarity_one_to_one=0.50, query_coverage_basis="envelope")
#: The rule as built (T503, board decision 61): the same floor over the genes of the BGC's core extent.
CORE_RULE = LabelRule(min_ref_genes=3, require_core_match=True, min_query_coverage=0.20, min_similarity_one_to_one=0.50, query_coverage_basis="core")


def _hit(
    pairs: list[tuple[str, str]],
    total: int | None,
    *,
    cluster_type: str = "PKS",
    accession: str = "BGC0000001.1",
    score: int = 10,
    core_gene_hits: int = 1,
    blast_score: float = 100.0,
) -> dict[str, Any]:
    """A hit as the producers write it (``synteny_genes`` pairs, KnownClusterBlast's own fields), without any T479 key."""
    return {
        "accession": accession,
        "description": "compound",
        "cluster_type": cluster_type,
        "similarity": int(100 * len({r for _, r in pairs}) / total) if total else None,
        "ref_genes_total": total,
        "hits": len({q for q, _ in pairs}),
        "core_gene_hits": core_gene_hits,
        "score": score,
        "blast_score": blast_score,
        "synteny_genes": [{"source_locus": q, "target_locus": r, "identity": 80} for q, r in pairs],
        "data_version": "4.0",
        "method": "upstream:antiSMASH@8.0.4",
    }


def _genes(n: int, prefix: str = "G") -> list[str]:
    return [f"{prefix}{i:03d}" for i in range(n)]


# ---------------------------------------------------------------------------- the constants


class TestTheRule:
    def test_the_numbers_are_the_cards_and_live_in_tool_defaults(self):
        section = TOOL_DEFAULTS["bgc_annotate"]
        assert (
            section["mibig_label_min_ref_genes"],
            section["mibig_label_require_core_match"],
            section["mibig_label_min_query_coverage"],
            section["mibig_label_query_coverage_basis"],
            section["mibig_label_min_similarity_one_to_one"],
        ) == (3, True, 0.20, "core", 0.50)
        assert "bgc_annotate" in FIXED_SECTIONS  # constants of the code: no flag and no config key
        assert LabelRule.from_defaults() == CORE_RULE
        # the MIBiG 4.0 and the MIBiG 5.0rc1 sides read one denominator (T503, board decision 61)
        assert section["mibig_entry_query_coverage_basis"] == section["mibig_label_query_coverage_basis"]

    def test_an_unknown_basis_is_refused(self):
        with pytest.raises(ValueError, match="one of envelope, core"):
            LabelRule(3, True, 0.20, 0.50, "everything")

    def test_a_changed_number_is_read_at_the_call_and_recorded(self, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "mibig_label_min_ref_genes", 5)
        assert LabelRule.from_defaults().min_ref_genes == 5
        record = mibig_label_rule_metadata()
        assert record["mibig_label_min_ref_genes"] == 5 and record["rule_version"] == "2"
        assert record["mibig_label_query_coverage_basis"] == "core"  # the basis the floor is judged on is part of the record
        assert record["method"] == "funsuite-heuristic:mibig-label-eligibility"
        assert record["metrics_method"] == "funsuite-heuristic:kcb-coverage"
        assert record["one_to_one_method"] == "funsuite-heuristic:mibig-one-to-one"


# ---------------------------------------------------------------------------- one-to-one similarity


class TestOneToOne:
    def test_one_query_hitting_two_reference_genes_is_any_hit_two_and_one_to_one_one(self):
        """The card's unit case: any-hit 2/n, one-to-one 1/n."""
        hit = _hit([("q1", "r1"), ("q1", "r2")], total=4)
        metrics = kcb_metrics(hit, bgc_genes=["q1", "q2", "q3"], core_genes=["q1"])
        assert (metrics["ref_genes_hit"], metrics["ref_genes_matched"]) == (2, 1)
        assert hit["similarity"] == 50  # KnownClusterBlast's own number, unchanged
        assert metrics["similarity_one_to_one"] == 25 and metrics["overcount"] == 25

    def test_two_queries_hitting_one_reference_gene_use_it_once(self):
        assert one_to_one_size([("q1", "r1"), ("q2", "r1")]) == 1

    def test_a_maximum_matching_is_found_where_a_greedy_pairing_would_stop_short(self):
        # q1 can take r1 or r2, q2 only r1: the maximum matching pairs q1-r2 and q2-r1
        assert one_to_one_size([("q1", "r1"), ("q1", "r2"), ("q2", "r1")]) == 2
        assert one_to_one_size([]) == 0
        assert one_to_one_size([("q1", "r1"), ("q1", "r1")]) == 1  # a repeated pair is one edge

    def test_a_matching_never_exceeds_either_side(self):
        pairs = [(f"q{i}", f"r{j}") for i in range(3) for j in range(5)]
        assert one_to_one_size(pairs) == 3

    def test_a_pair_whose_query_is_not_a_gene_of_the_bgc_does_not_count(self):
        hit = _hit([("q1", "r1"), ("x9", "r2")], total=2)
        metrics = kcb_metrics(hit, bgc_genes=["q1", "q2"], core_genes=["q1"])
        assert (metrics["ref_genes_hit"], metrics["ref_genes_matched"], metrics["pairs_outside_bgc"]) == (1, 1, 1)
        assert metrics["query_genes_hit"] == 1 and metrics["query_genes_in_bgc"] == 2 and metrics["query_gene_coverage"] == 0.5

    def test_the_pairs_are_read_from_the_hits_own_record(self):
        assert hit_pairs(_hit([("q1", "r1")], total=1)) == [("q1", "r1")]
        assert hit_pairs({"synteny_genes": [{"source_locus": "q1"}, "x", {"source_locus": "q2", "target_locus": "r2"}]}) == [("q2", "r2")]
        assert hit_pairs({}) == []


# ---------------------------------------------------------------------------- eligibility


class TestEligibility:
    def _decide(self, pairs, total, genes, core, cluster_type="PKS", rule=RULE):
        metrics = kcb_metrics(_hit(pairs, total), bgc_genes=genes, core_genes=core)
        return label_decision(metrics, cluster_type, rule)

    def test_a_one_gene_reference_at_100_percent_is_not_eligible(self):
        """The card's unit case: a 1-gene hit reads 100 % from one gene."""
        out = self._decide([("g000", "r1")], 1, _genes(5), ["g000"])
        assert out["label_eligible"] is False and out["label_reason"] == "weak_small_reference"
        assert "reference_below_min_genes" in out["label_failed"]

    def test_a_two_gene_reference_is_not_eligible_even_when_both_genes_are_hit(self):
        """The gliotoxin region's sesterfisherol hit (BGC0002162, 2 genes, 100 %)."""
        genes = _genes(10)
        out = self._decide([(genes[0], "r1"), (genes[1], "r2")], 2, genes, [genes[0]])
        assert out["label_eligible"] is False and out["label_failed"] == ["reference_below_min_genes"]

    def test_a_hit_that_meets_every_check_is_eligible(self):
        genes = _genes(10)
        pairs = [(genes[i], f"r{i}") for i in range(4)]
        out = self._decide(pairs, 6, genes, [genes[0]])
        assert out == {"label_eligible": True, "label_reason": "eligible", "label_failed": [], "label_flags": []}

    def test_exactly_at_the_one_to_one_floor_is_borderline_and_passes(self):
        genes = _genes(10)
        out = self._decide([(genes[0], "r0"), (genes[1], "r1"), (genes[2], "r2")], 6, genes, [genes[0]])
        assert out["label_eligible"] == BORDERLINE and out["label_reason"] == "eligible_at_the_one_to_one_floor"
        assert label_allows({"label_eligible": out["label_eligible"]}) is True

    def test_under_the_floor_is_not_eligible_and_the_reason_is_the_floor_alone(self):
        genes = _genes(10)
        out = self._decide([(genes[0], "r0"), (genes[1], "r1")], 6, genes, [genes[0]])
        assert out["label_eligible"] is False and out["label_reason"] == "below_one_to_one_floor"
        assert out["label_failed"] == ["one_to_one_similarity_below_floor"]

    def test_the_one_to_one_floor_counts_a_shared_query_once(self):
        """Any-hit would read 3/4 = 75 %; one query hitting three reference genes is one-to-one 1/4."""
        genes = _genes(10)
        out = self._decide([(genes[0], "r0"), (genes[0], "r1"), (genes[0], "r2")], 4, genes, [genes[0]])
        assert out["label_eligible"] is False and "one_to_one_similarity_below_floor" in out["label_failed"]

    def test_no_core_gene_among_the_hit_genes_fails_a_non_ripp_reference(self):
        genes = _genes(10)
        pairs = [(genes[i], f"r{i}") for i in range(1, 5)]
        out = self._decide(pairs, 5, genes, [genes[0]])
        assert out["label_eligible"] is False and out["label_failed"] == ["core_gene_not_hit"]
        assert out["label_reason"] == "weak_small_reference"

    def test_a_ripp_reference_with_no_core_gene_hit_is_exempt_and_flagged(self):
        genes = _genes(6)
        out = self._decide([(genes[1], "r1"), (genes[2], "r2")], 4, genes, [genes[0]], cluster_type="ribosomal:RiPP")
        assert out["label_eligible"] == BORDERLINE and out["label_flags"] == ["ripp_core_rule_exempt"]
        assert is_ripp_reference("RiPP:Fungal RiPP") and is_ripp_reference("ribosomal:RiPP") and not is_ripp_reference("PKS")
        # T510: the classes of a MIBiG 5.0rc1 entry are a list; a hybrid entry is a RiPP when any class is
        assert is_ripp_reference(["ribosomal"]) and is_ripp_reference(("PKS", "ribosomal")) and not is_ripp_reference(["PKS", "NRPS"])
        assert not is_ripp_reference([]) and not is_ripp_reference(None)

    def test_a_ripp_reference_whose_core_gene_is_hit_carries_no_flag(self):
        genes = _genes(6)
        out = self._decide([(genes[0], "r1"), (genes[2], "r2"), (genes[3], "r3")], 4, genes, [genes[0]], cluster_type="ribosomal:RiPP")
        assert out["label_eligible"] is True and out["label_flags"] == []

    def test_too_few_of_the_bgcs_genes_hit_fails_the_query_coverage(self):
        genes = _genes(40)
        pairs = [(genes[i], f"r{i}") for i in range(5)]
        out = self._decide(pairs, 5, genes, [genes[0]])  # 5 of 40 = 0.125
        assert out["label_eligible"] is False and out["label_failed"] == ["query_coverage_below_min"]
        # exactly at the floor passes
        out = self._decide([(genes[i], f"r{i}") for i in range(8)], 8, genes, [genes[0]])  # 8 of 40 = 0.20
        assert out["label_eligible"] is True

    def test_the_numbers_are_the_rules_not_the_codes(self):
        genes = _genes(10)
        pairs = [(genes[i], f"r{i}") for i in range(2)]
        lenient = LabelRule(min_ref_genes=2, require_core_match=False, min_query_coverage=0.0, min_similarity_one_to_one=0.5)
        assert self._decide(pairs, 2, genes, [], rule=lenient)["label_eligible"] is True
        assert self._decide(pairs, 2, genes, [], rule=RULE)["label_eligible"] is False

    def test_what_the_record_cannot_answer_is_not_assessable_never_inferred(self):
        genes = _genes(5)
        no_size = self._decide([(genes[0], "r0")], None, genes, [genes[0]])
        assert no_size["label_eligible"] is None and no_size["label_reason"] == "not_assessable"
        assert "ref_genes_total" in no_size["label_detail"]
        metrics = kcb_metrics(_hit([("a", "r")], 4), bgc_genes=[], core_genes=[])  # a BGC with no gene record
        assert metrics["query_gene_coverage"] is None
        assert label_decision(metrics, "PKS", RULE)["label_eligible"] is None
        assert label_allows(None) is None and label_allows({}) is None and label_allows({"label_eligible": None}) is None

    def test_annotate_hit_leaves_the_producers_fields_alone(self):
        genes = _genes(10)
        hit = _hit([(genes[0], "r0"), (genes[1], "r1"), (genes[2], "r2")], 4)
        before = copy.deepcopy(hit)
        out = annotate_hit(hit, bgc_genes=genes, core_genes=[genes[0]], core_extent_genes=genes[:5])
        assert hit == before  # the input is not changed
        assert {k: out[k] for k in before} == before  # antiSMASH's similarity, score and method stand
        assert out["label_eligible"] is True and out["known_cluster"] == KNOWN_CLUSTER_CURATED
        assert out["derived_by"] == {
            "coverage": "funsuite-heuristic:kcb-coverage",
            "one_to_one": "funsuite-heuristic:mibig-one-to-one",
            "eligibility": "funsuite-heuristic:mibig-label-eligibility",
        }

    def test_without_the_core_set_the_upstream_core_hit_count_stands_in(self):
        genes = _genes(5)
        hit = _hit([(genes[0], "r0"), (genes[1], "r1"), (genes[2], "r2")], 3, core_gene_hits=2)
        assert kcb_metrics(hit, bgc_genes=genes, core_genes=None)["core_gene_hit"] is True
        assert kcb_metrics({**hit, "core_gene_hits": 0}, bgc_genes=genes, core_genes=None)["core_gene_hit"] is False

    def test_known_cluster_status_and_its_wording_make_no_novelty_claim(self):
        assert known_cluster_status(True) == known_cluster_status(BORDERLINE) == KNOWN_CLUSTER_CURATED
        assert known_cluster_status(False) == KNOWN_CLUSTER_WEAK and known_cluster_status(None) is None
        for status in (KNOWN_CLUSTER_NONE, KNOWN_CLUSTER_WEAK):
            text = known_cluster_wording(status, data_version="4.0")
            assert "Absence of a match is not evidence of novelty" in text and "MIBiG 4.0" in text
            assert "novel" not in text.lower().replace("not evidence of novelty", "")
        assert known_cluster_wording(KNOWN_CLUSTER_NONE).startswith("No qualifying match in MIBiG (release not recorded) or FunBGCs.")


class TestTheQueryCoverageDenominator:
    """T503 (board decision 61): the floor of decision 56 is judged on the BGC's core extent, both counts are recorded."""

    genes = _genes(40)  # the envelope
    core = genes[:8]  # the core extent

    def _decide(self, pairs, total, *, core_extent=core, rule=CORE_RULE, core_genes=None):
        hit = _hit(pairs, total)
        metrics = kcb_metrics(
            hit, bgc_genes=self.genes, core_genes=core_genes if core_genes is not None else [pairs[0][0]],
            core_extent_genes=core_extent, coverage_basis=rule.query_coverage_basis,
        )
        return metrics, label_decision(metrics, "PKS", rule)

    def test_5_of_8_core_genes_pass_where_5_of_40_envelope_genes_fail(self):
        """Fumiquinazoline A in miniature: a strong analogue (5 of 5 reference genes) hit on 5 of the 8 genes of the core and on 5 of the
        40 genes of the envelope (0.625 against 0.125; the floor is 0.20)."""
        pairs = [(self.genes[i], f"r{i}") for i in range(5)]
        metrics, core = self._decide(pairs, 5)
        assert core["label_eligible"] is True and metrics["query_coverage_basis"] == "core"
        assert (metrics["query_genes_in_bgc"], metrics["query_genes_in_core"]) == (40, 8)  # both counts are recorded
        assert (metrics["query_genes_hit"], metrics["query_genes_hit_in_core"]) == (5, 5)
        assert (metrics["query_gene_coverage"], metrics["query_gene_coverage_core"]) == (0.125, 0.625)
        metrics, envelope = self._decide(pairs, 5, rule=RULE)
        assert envelope["label_eligible"] is False and envelope["label_failed"] == ["query_coverage_below_min"]
        assert metrics["query_coverage_basis"] == "envelope"
        # the core counts are written on either basis: a reader sees what the other basis would have said
        assert (metrics["query_genes_in_core"], metrics["query_gene_coverage_core"]) == (8, 0.625)

    def test_a_pair_on_a_flanking_gene_outside_the_core_does_not_count_on_the_core(self):
        pairs = [(self.genes[0], "r0"), (self.genes[1], "r1"), (self.genes[2], "r2"), (self.genes[20], "r3")]
        metrics, out = self._decide(pairs, 4)
        assert (metrics["query_genes_hit"], metrics["query_genes_hit_in_core"]) == (4, 3)
        assert out["label_eligible"] is True  # 3 of 8 = 0.375
        # the same pairs, hit on flanking genes alone, are no core coverage: 0 of 8 fails the floor (and the core gene check)
        flank = [(self.genes[i], f"r{i}") for i in range(20, 24)]
        metrics, out = self._decide(flank, 4, core_genes=[self.genes[0]])
        assert metrics["query_genes_hit_in_core"] == 0 and out["label_eligible"] is False
        assert out["label_failed"] == ["core_gene_not_hit", "query_coverage_below_min"]

    def test_the_number_is_the_same_0_20_exactly_at_it_passes_and_under_it_fails(self):
        three = [(self.genes[0], "r0"), (self.genes[1], "r1"), (self.genes[2], "r2")]
        out = self._decide(three, 3, core_extent=self.genes[:5], core_genes=[self.genes[0]])[1]
        assert out["label_eligible"] is True  # 3 of 5 = 0.6
        # 1 of 5 core genes (the other two pairs are on flanking genes) is exactly 0.20: it passes the coverage check
        one = [(self.genes[0], "r0"), (self.genes[10], "r1"), (self.genes[11], "r2")]
        metrics, out = self._decide(one, 3, core_extent=self.genes[:5])
        assert metrics["query_gene_coverage_core"] == 0.2 and out["label_eligible"] is True
        # 1 of 6 core genes is 0.167: under it
        metrics, out = self._decide(one, 3, core_extent=self.genes[:6])
        assert metrics["query_gene_coverage_core"] == 0.1667 and out["label_failed"] == ["query_coverage_below_min"]

    def test_a_bgc_that_records_no_core_or_an_empty_one_cannot_be_judged_on_it_and_is_never_judged_on_the_envelope(self):
        pairs = [(self.genes[i], f"r{i}") for i in range(5)]
        for extent in (None, ()):
            metrics, out = self._decide(pairs, 5, core_extent=extent)
            assert metrics["query_genes_in_core"] is None and metrics["query_gene_coverage_core"] is None
            assert out["label_eligible"] is None and out["label_reason"] == "not_assessable" and out["label_failed"] == []
            assert "query_genes_in_core" in out["label_detail"] and "core extent" in out["label_detail"]
            assert known_cluster_status(out["label_eligible"]) is None  # nothing is inferred
        # the hit's own record still says what it paired
        assert metrics["query_genes_hit"] == 5 and metrics["query_genes_hit_in_core"] == 0

    def test_annotate_hit_reads_the_basis_of_the_rule_and_records_it(self):
        pairs = [(self.genes[i], f"r{i}") for i in range(5)]
        hit = _hit(pairs, 5)
        core = annotate_hit(hit, bgc_genes=self.genes, core_genes=[self.genes[0]], core_extent_genes=self.core, rule=CORE_RULE)
        assert core["label_eligible"] is True and core["query_coverage_basis"] == "core" and core["known_cluster"] == KNOWN_CLUSTER_CURATED
        envelope = annotate_hit(hit, bgc_genes=self.genes, core_genes=[self.genes[0]], core_extent_genes=self.core, rule=RULE)
        assert envelope["label_eligible"] is False and envelope["query_coverage_basis"] == "envelope"
        # a rule on the core basis with no core given is not assessable: the call can never judge on the envelope by accident
        missing = annotate_hit(hit, bgc_genes=self.genes, core_genes=[self.genes[0]], rule=CORE_RULE)
        assert missing["label_eligible"] is None and missing["label_reason"] == "not_assessable"
        # a report's default is the rule as built
        assert annotate_hit(hit, bgc_genes=self.genes, core_genes=[self.genes[0]], core_extent_genes=self.core)["query_coverage_basis"] == "core"

    def test_the_hit_keys_the_producer_writes_include_both_counts(self):
        from funsuite_bgc_np.consolidation import mibig_label

        for key in ("query_genes_in_bgc", "query_genes_in_core", "query_genes_hit_in_core", "query_gene_coverage_core", "query_coverage_basis"):
            assert key in mibig_label.METRIC_KEYS

    def test_the_core_extent_of_a_bgc_is_the_genes_of_all_its_runs(self):
        assert core_extent_genes_of(None) is None  # a report written before T443 part b
        extent = CoreExtent(
            rule_version="1:k2g2b1", status="defined", start=1, end=100, gene_count=3,
            runs=[CoreRun(start=1, end=30, genes=["a", "b"]), CoreRun(start=50, end=100, genes=["c"])],
        )
        assert core_extent_genes_of(extent) == frozenset({"a", "b", "c"})
        empty = CoreExtent(rule_version="1:k2g2b1", status="empty", reason="no gene qualifies")
        assert core_extent_genes_of(empty) == frozenset()  # an empty core is empty, never the envelope


class TestWhyAHitMayNotNameItsBgc:
    def test_the_refusal_is_in_the_rules_words_for_a_hit_that_may_not(self):
        hit = {"label_eligible": False, "label_reason": "weak_small_reference", "label_failed": ["reference_below_min_genes", "query_coverage_below_min"]}
        words = label_refusal(hit)
        assert words.startswith("weak_small_reference: ")
        assert "the reference cluster has too few genes (reference_below_min_genes)" in words
        assert "(query_coverage_below_min)" in words

    def test_a_hit_that_may_or_records_nothing_has_no_refusal(self):
        for hit in (None, {}, {"label_eligible": True}, {"label_eligible": BORDERLINE}, {"label_eligible": None}, {"accession": "x"}):
            assert label_refusal(hit) is None, hit

    def test_a_refused_hit_without_a_recorded_reason_still_says_weak_small_reference(self):
        assert label_refusal({"label_eligible": False}) == "weak_small_reference"

    def test_the_exports_name_a_status_only_when_the_hit_records_one(self):
        assert hit_known_cluster({"known_cluster": "curated_match"}) == "curated_match"
        assert hit_known_cluster({"known_cluster": "weak_similarity"}) == "weak_similarity"
        for hit in (None, {}, {"known_cluster": None}, {"known_cluster": "no_reference_match"}, {"known_cluster": "novel"}):
            assert hit_known_cluster(hit) is None, hit


# ---------------------------------------------------------------------------- the choice of the analogue


class TestChoice:
    def _judged(self, accession, score, eligible, *, blast=100.0):
        return {"accession": accession, "score": score, "blast_score": blast, "label_eligible": eligible}

    def test_an_eligible_hit_beats_a_higher_scoring_ineligible_one(self):
        """The gliotoxin case: the 2-gene sesterfisherol hit has the top KnownClusterBlast score and must not name the BGC."""
        chosen = choose_analogue([self._judged("small", 8, False), self._judged("real", 5, True)])
        assert chosen["accession"] == "real"

    def test_among_eligible_hits_the_highest_kcb_score_wins_then_the_blast_score_then_the_first(self):
        assert choose_analogue([self._judged("a", 5, True), self._judged("b", 9, BORDERLINE)])["accession"] == "b"
        assert choose_analogue([self._judged("a", 5, True, blast=1), self._judged("b", 5, True, blast=2)])["accession"] == "b"
        assert choose_analogue([self._judged("a", 5, True), self._judged("b", 5, True)])["accession"] == "a"

    def test_with_no_eligible_hit_the_best_by_score_stands_as_evidence_only(self):
        chosen = choose_analogue([self._judged("a", 3, False), self._judged("b", 7, False)])
        assert chosen["accession"] == "b" and label_allows(chosen) is False

    def test_a_hit_with_no_recorded_eligibility_is_chosen_after_the_eligible_ones_and_before_the_ineligible(self):
        assert choose_analogue([self._judged("a", 9, None), self._judged("b", 1, True)])["accession"] == "b"
        assert choose_analogue([self._judged("a", 1, None), self._judged("b", 9, False)])["accession"] == "a"
        assert choose_analogue([]) is None


def _prediction(tool: str, original_id: str, hit: dict[str, Any] | None, core: list[str], extra_hits: list[dict[str, Any]] | None = None) -> RawBGC:
    metadata: dict[str, Any] = {}
    if extra_hits is not None:
        metadata["mibig_hits"] = [hit, *extra_hits]
    return RawBGC(
        tool_name=tool, original_id=original_id, scaffold="s1", start=1, end=1000, raw_class="PKS", core_genes=core, mibig_top_hit=hit,
        metadata=metadata,
    )


def _gene(tag: str) -> GeneFeature:
    return GeneFeature(locus_tag=tag, start=1, end=30, strand=1)


class TestTheMergerJudgesEachPredictionsFirstHit:
    genes = _genes(30)

    core = genes[:12]  # the core extent of the BGC: its first twelve genes

    def _run(self, predictions, core=core):
        evidences = [p.to_evidence() for p in predictions]
        top = judge_mibig_hits(predictions, evidences, [_gene(t) for t in self.genes], core)
        return top, evidences

    def test_the_analogue_is_the_eligible_hit_not_the_one_with_the_highest_similarity(self):
        small = _hit([(self.genes[0], "r0"), (self.genes[1], "r1")], 2, accession="BGC0002162.3", score=20)  # 100 %, 2 genes
        real = _hit([(self.genes[i], f"x{i}") for i in range(8)], 10, accession="BGC0000355.5", score=12)  # 80 %
        top, evidences = self._run(
            [_prediction("antiSMASH_8", "region004", small, [self.genes[0]]), _prediction("FunBGCeX", "BGC46", real, [self.genes[0]])]
        )
        assert top["accession"] == "BGC0000355.5" and top["label_eligible"] is True and top["known_cluster"] == "curated_match"
        # every prediction's evidence keeps its judged rank-1 hit (an antiSMASH prediction had none before T479)
        assert [e.metadata["mibig_hits"][0]["accession"] for e in evidences] == ["BGC0002162.3", "BGC0000355.5"]
        assert evidences[0].metadata["mibig_hits"][0]["label_eligible"] is False

    def test_no_eligible_hit_leaves_the_best_hit_as_evidence_with_its_verdict(self):
        small = _hit([(self.genes[0], "r0")], 1, accession="BGC0001248.3", score=5)
        top, _ = self._run([_prediction("antiSMASH_8", "region004", small, [self.genes[0]])])
        assert top["accession"] == "BGC0001248.3" and top["label_eligible"] is False
        assert top["label_reason"] == "weak_small_reference" and top["known_cluster"] == "weak_similarity"

    def test_the_ranked_hits_after_the_first_are_judged_too(self):
        first = _hit([(self.genes[i], f"a{i}") for i in range(7)], 7, accession="A", score=9)
        second = _hit([(self.genes[0], "b0")], 1, accession="B", score=3)
        _, evidences = self._run([_prediction("f-BGM", "BGC_1", first, [self.genes[0]], extra_hits=[second])])
        ranked = evidences[0].metadata["mibig_hits"]
        assert [h["accession"] for h in ranked] == ["A", "B"] and [h["label_eligible"] for h in ranked] == [True, False]

    def test_the_predictions_are_not_changed_because_the_parts_of_a_split_bgc_share_them(self):
        hit = _hit([(self.genes[0], "r0"), (self.genes[1], "r1"), (self.genes[2], "r2")], 3, accession="A")
        prediction = _prediction("antiSMASH_8", "region004", hit, [self.genes[0]])
        before = copy.deepcopy(prediction.model_dump())
        self._run([prediction])
        assert prediction.model_dump() == before

    def test_a_hit_that_pairs_no_gene_of_this_part_of_a_split_bgc_is_no_hit_of_it(self):
        """The gliotoxin region: antiSMASH's prediction spans the NRPS part and the terpene part; its rank-1 hit pairs only the
        terpene part's genes, so the NRPS part has no hit (it stays in the prediction's evidence)."""
        hit = _hit([("OTHER1", "r0"), ("OTHER2", "r1")], 2, accession="BGC0002162.3")
        prediction = _prediction("antiSMASH_8", "region004", hit, ["OTHER1"])
        top, evidences = self._run([prediction])
        assert top is None
        kept = evidences[0].metadata["mibig_hits"][0]
        assert pairs_no_gene_of_bgc(kept) and kept["query_genes_hit"] == 0 and kept["pairs_outside_bgc"] == 2

    def test_the_query_coverage_floor_is_read_over_the_core_extent_of_the_bgc(self):
        """T503: 5 of the BGC's 30 genes are paired (0.17, under the floor of 0.20 on the envelope) and 5 of the 12 genes of its core
        extent (0.42); the hit's evidence records both counts."""
        hit = _hit([(self.genes[i], f"r{i}") for i in range(5)], 5, accession="BGC0000355.5")
        top, evidences = self._run([_prediction("antiSMASH_8", "region004", hit, [self.genes[0]])])
        assert top["label_eligible"] is True and top["known_cluster"] == "curated_match"
        assert (top["query_genes_in_bgc"], top["query_genes_in_core"], top["query_genes_hit_in_core"]) == (30, 12, 5)
        assert top["query_coverage_basis"] == "core" and evidences[0].metadata["mibig_hits"][0]["query_genes_in_core"] == 12

    def test_a_bgc_whose_core_extent_is_not_recorded_or_is_empty_is_not_judged_on_its_envelope(self):
        hit = _hit([(self.genes[i], f"r{i}") for i in range(5)], 5)
        for core in (None, frozenset()):
            top, _ = self._run([_prediction("antiSMASH_8", "region004", hit, [self.genes[0]])], core=core)
            assert top["label_eligible"] is None and top["known_cluster"] is None and top["label_reason"] == "not_assessable"
            assert "core extent" in top["label_detail"]

    def test_a_bgc_with_no_gene_record_keeps_its_hit_which_cannot_be_assessed(self):
        hit = _hit([("x1", "r0"), ("x2", "r1"), ("x3", "r2")], 3, accession="A")
        prediction = _prediction("antiSMASH_8", "region004", hit, ["x1"])
        evidences = [prediction.to_evidence()]
        top = judge_mibig_hits([prediction], evidences, [])
        assert top["accession"] == "A" and top["label_eligible"] is None and top["known_cluster"] is None
        assert top["label_reason"] == "not_assessable" and label_allows(top) is None

    def test_a_prediction_with_no_hit_adds_nothing(self):
        top, evidences = self._run([_prediction("icsbgc", "a1", None, [])])
        assert top is None and "mibig_hits" not in evidences[0].metadata


# ---------------------------------------------------------------------------- the real Af293 data


@pytest.fixture(scope="module")
def af293_top_hits() -> list[dict[str, Any]]:
    return json.loads((FIXTURES / "af293_top_hits.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def af293_rankings() -> list[dict[str, Any]]:
    return json.loads((FIXTURES / "af293_kcb_rankings.json").read_text(encoding="utf-8"))


def _verdicts(tops: list[dict[str, Any]], rule: LabelRule) -> dict[str, Any]:
    return {
        top["bgc_id"]: annotate_hit(
            top["hit"], bgc_genes=top["genes"], core_genes=top["core_genes"], core_extent_genes=top["core_extent_genes"], rule=rule
        )
        for top in tops
    }


class TestAf293:
    def test_the_fixture_is_the_27_top_hits_of_the_unsplit_consolidation(self, af293_top_hits):
        assert len(af293_top_hits) == 27
        assert all("label_eligible" not in top["hit"] and top["hit"]["ref_genes_total"] for top in af293_top_hits)
        # each BGC records its core extent (T443 part b); it is a subset of the BGC's genes
        assert all(top["core_extent_genes"] and set(top["core_extent_genes"]) <= set(top["genes"]) for top in af293_top_hits)

    def test_14_of_27_top_hits_pass_the_r_edulis_rule(self, af293_top_hits):
        """The card's measurement: at least 3 reference genes, at least 50 % one-to-one and a matched core gene (no query
        coverage floor): 14 of the 27 are eligible, one more (asperipin 2a, 2 of 4 genes, a RiPP) sits on the floor."""
        verdicts = _verdicts(af293_top_hits, LabelRule(3, True, 0.0, 0.50, "envelope"))
        eligible = [k for k, v in verdicts.items() if v["label_eligible"] is True]
        borderline = [k for k, v in verdicts.items() if v["label_eligible"] == BORDERLINE]
        assert len(eligible) == 14 and borderline == ["BGC_053_NC_007201.1"]
        assert verdicts["BGC_053_NC_007201.1"]["label_flags"] == ["ripp_core_rule_exempt"]
        # of the 13 that fail, five are references of one or two genes at 100 % (YWA1, clavaric acid twice, choline, sesterfisherol)
        small = [k for k, v in verdicts.items() if v["label_eligible"] is False and v["ref_genes_total"] <= 2]
        assert sorted(small) == [
            "BGC_010_NC_007195.1", "BGC_025_NC_007197.1", "BGC_033_NC_007198.1", "BGC_034_NC_007198.1", "BGC_044_NC_007199.1",
        ]
        assert all(verdicts[k]["similarity"] == 100 for k in small)
        assert sum(1 for v in verdicts.values() if v["label_eligible"] is False) == 12

    def test_on_the_envelope_decision_56s_query_coverage_floor_loses_four_clear_hits(self, af293_top_hits):
        """T479 as built (the floor over all the genes of the BGC): 10 eligible and the borderline one; nidulanin A,
        fumiquinazoline A, hancockinone A and sartorypyrone A (3 to 6 reference genes matched, a core gene hit) cover 8 to
        19 % of the 27 to 38 genes of their BGC and fail on the coverage alone. Option A of card T503, not chosen."""
        card = _verdicts(af293_top_hits, LabelRule(3, True, 0.0, 0.50, "envelope"))
        verdicts = _verdicts(af293_top_hits, RULE)
        assert sum(1 for v in verdicts.values() if v["label_eligible"] is True) == 10
        lost = sorted(k for k in verdicts if card[k]["label_eligible"] is True and verdicts[k]["label_eligible"] is False)
        assert lost == ["BGC_002_NC_007194.1", "BGC_045_NC_007199.1", "BGC_047_NC_007200.1", "BGC_052_NC_007201.1"]
        assert all(verdicts[k]["label_failed"] == ["query_coverage_below_min"] for k in lost)

    def test_on_the_core_extent_the_four_clear_hits_pass_and_all_14_are_eligible(self, af293_top_hits):
        """T503, board decision 61 (option B): the same floor of 0.20 over the genes of the core extent keeps all the 14 the
        R. edulis rule passes (and the borderline asperipin 2a) and loses none; the four the envelope dropped cover 3 of 8,
        5 of 5, 5 of 19 and 6 of 17 genes of their core."""
        card = _verdicts(af293_top_hits, LabelRule(3, True, 0.0, 0.50, "core"))
        verdicts = _verdicts(af293_top_hits, CORE_RULE)
        assert sum(1 for v in verdicts.values() if v["label_eligible"] is True) == 14
        assert [k for k, v in verdicts.items() if v["label_eligible"] == BORDERLINE] == ["BGC_053_NC_007201.1"]
        assert {k: v["label_eligible"] for k, v in verdicts.items()} == {k: v["label_eligible"] for k, v in card.items()}
        recovered = {
            "BGC_002_NC_007194.1": (3, 8, 3, 4), "BGC_045_NC_007199.1": (5, 5, 5, 5),
            "BGC_047_NC_007200.1": (5, 19, 5, 6), "BGC_052_NC_007201.1": (6, 17, 6, 6),
        }
        for bgc_id, (hit_in_core, in_core, matched, total) in recovered.items():
            v = verdicts[bgc_id]
            assert (v["query_genes_hit_in_core"], v["query_genes_in_core"], v["ref_genes_matched"], v["ref_genes_total"]) == (hit_in_core, in_core, matched, total)
            assert v["label_eligible"] is True and v["query_genes_in_bgc"] > in_core  # the envelope is the bigger denominator
        # the 12 that fail do so for the reasons they failed for before: none of them on the query coverage alone
        failed = [v for v in verdicts.values() if v["label_eligible"] is False]
        assert len(failed) == 12 and not any(v["label_failed"] == ["query_coverage_below_min"] for v in failed)
        assert all(v["query_coverage_basis"] == "core" for v in verdicts.values())

    def test_the_gliotoxin_bgcs_sesterfisherol_hit_is_not_eligible(self, af293_top_hits):
        verdict = _verdicts(af293_top_hits, CORE_RULE)["BGC_044_NC_007199.1"]
        assert verdict["accession"] == "BGC0002162.3" and verdict["similarity"] == 100  # KnownClusterBlast's "100 %"
        assert verdict["ref_genes_total"] == 2 and verdict["label_eligible"] is False
        assert "reference_below_min_genes" in verdict["label_failed"]
        assert verdict["known_cluster"] == KNOWN_CLUSTER_WEAK

    def test_no_ranked_entry_of_the_genome_counts_a_gene_twice(self, af293_rankings):
        """Comparison row C14: KnownClusterBlast's any-hit similarity overcounted 115 of 1,782 pairs in R. edulis; on Af293
        its own identity and coverage filters leave 0 of the 123 ranked entries with a gene counted twice."""
        assert len(af293_rankings) == 123
        for entry in af293_rankings:
            hit = _kcb_top_hit(entry["reference"], entry["scoring"], entry["data_version"])
            metrics = kcb_metrics(hit, bgc_genes=None, core_genes=None)
            assert metrics["ref_genes_total"] == len(entry["reference"]["tags"])
            assert metrics["overcount"] == 0 and metrics["ref_genes_hit"] == metrics["ref_genes_matched"], hit["accession"]
            # the pairs rebuild antiSMASH's own similarity exactly
            assert int(100 * metrics["ref_genes_hit"] / metrics["ref_genes_total"]) == hit["similarity"]
