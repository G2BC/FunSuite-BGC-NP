"""T599: the synteny pair schema of the curated matches and the collinearity of a match (``consolidation/curated_synteny.py``).

Three layers: hand-computed oracles of the pure functions (a permutation whose tau, inversions and blocks are worked out by hand), an independent oracle (scipy's
Kendall tau-b and a brute-force count of the pairs of genes) over random data, and real *A. fumigatus* Af293 data (the 12 gliotoxin pairs of NC_007199.1's
BGC_007a as KnownClusterBlast recorded them, and the 27 real top hits of ``tests/fixtures/mibig_label/``). Every test is a few milliseconds.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest
from pydantic import ValidationError

from funsuite_bgc_np.consolidation import curated_synteny as cs
from funsuite_bgc_np.consolidation.merger import judge_mibig_hits
from funsuite_bgc_np.consolidation.mibig_label import annotate_hit, hit_collinearity
from funsuite_bgc_np.consolidation.models import (
    CURATED_POSITION_BASES,
    CURATED_SYNTENY_PAIR_SCHEMA,
    CuratedCollinearity,
    CuratedSyntenyPair,
    GeneFeature,
)
from funsuite_bgc_np.consolidation.parsers.base import RawBGC
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

FIXTURES = Path(__file__).parent / "fixtures" / "mibig_label"


def _genes(n: int, strand: int | None = 1) -> list[tuple[str, int | None]]:
    return [(f"g{i}", strand) for i in range(1, n + 1)]


def _pair(gene: int, start: int | None, *, strand: int | None = 1, order: int | None = None) -> dict:
    pair: dict = {"source_locus": f"g{gene}", "target_locus": f"r{gene}", "identity": 90}
    if start is not None:
        pair.update(target_start=start, target_end=start + 99, target_strand=strand)
    if order is not None:
        pair["target_order"] = order
    return pair


def _line(starts: list[int], **kwargs) -> list[dict]:
    """One pair per gene g1.. whose reference gene starts at ``starts[i]``."""
    return [_pair(i + 1, start, **kwargs) for i, start in enumerate(starts)]


class TestTheSchema:
    def test_the_constants_are_one_set_in_the_model_and_the_module(self):
        assert cs.PAIR_SCHEMA == CURATED_SYNTENY_PAIR_SCHEMA == "funsuite-curated-synteny-pair/1"
        assert cs.POSITION_BASES == CURATED_POSITION_BASES == ("genbank", "proteins_csv_order", "kcb_data", "mibig_protein_order")
        assert set(cs.POSITION_BASIS_MEANS) == set(CURATED_POSITION_BASES)
        assert set(CuratedCollinearity.model_fields) == set(cs.COLLINEARITY_KEYS)

    def test_a_knownclusterblast_pair_reads_as_a_pair_of_the_schema_with_its_own_fields_unchanged(self):
        stored = {"source_locus": "AFUA_6G09630", "target_locus": "AAW03310.1", "identity": 100, "target_start": 25058, "target_end": 26470, "target_strand": -1}
        before = dict(stored)
        view = cs.kcb_pair_view(stored)
        assert stored == before  # the stored pair is never rewritten
        assert view == {**stored, "position_basis": "kcb_data"}
        parsed = CuratedSyntenyPair(**view)
        assert (parsed.position_basis, parsed.target_start, parsed.target_strand) == ("kcb_data", 25058, -1)
        # a pair of a report written before T164 has no position and reads the same way
        old = cs.kcb_pair_view({"source_locus": "a", "target_locus": "b", "identity": 50})
        assert old["target_start"] is None and CuratedSyntenyPair(**old).position_basis == "kcb_data"

    def test_a_pair_without_a_position_is_whole_or_refused(self):
        assert CuratedSyntenyPair(source_locus="a", target_locus="b", position_basis="proteins_csv_order", target_order=3).target_start is None
        with pytest.raises(ValidationError, match="both given or both null"):
            CuratedSyntenyPair(source_locus="a", target_locus="b", target_start=5)
        with pytest.raises(ValidationError, match="before target_start"):
            CuratedSyntenyPair(source_locus="a", target_locus="b", target_start=9, target_end=5)
        with pytest.raises(ValidationError, match="no position"):
            CuratedSyntenyPair(source_locus="a", target_locus="b", position_basis="proteins_csv_order", target_start=1, target_end=9)
        with pytest.raises(ValidationError):
            CuratedSyntenyPair(source_locus="a", target_locus="b", position_basis="somewhere")
        with pytest.raises(ValidationError):
            CuratedSyntenyPair(source_locus="a", target_locus="b", target_strand=0, target_start=1, target_end=2)  # a strand that is not recorded is null
        with pytest.raises(ValidationError):
            CuratedSyntenyPair(source_locus="a", target_locus="b", invented_field=1)


class TestCollinearityByHand:
    def test_a_cluster_in_the_same_order_has_tau_one_no_inversion_one_block(self):
        result = cs.collinearity(_line([100, 300, 500, 700]), _genes(4))
        assert (result["kendall_tau"], result["kendall_tau_abs"], result["inversions"]) == (1.0, 1.0, 0)
        assert (result["collinear_blocks"], result["block_sizes"], result["largest_block_pairs"], result["reference_direction"]) == (1, [4], 4, "same")
        assert result["reference_order_basis"] == "target_start" and result["reason"] is None and result["method"] == "funsuite-heuristic:curated-collinearity"
        CuratedCollinearity(**result)

    def test_a_cluster_stored_the_other_way_round_is_tau_minus_one_and_still_no_inversion(self):
        """The reference stored on the other strand (the gliotoxin entry of MIBiG 5): one cluster, reversed. |tau| is 1, the direction is `reverse`, nothing is inverted."""
        result = cs.collinearity(_line([700, 500, 300, 100]), _genes(4))
        assert (result["kendall_tau"], result["kendall_tau_abs"], result["inversions"], result["reference_direction"]) == (-1.0, 1.0, 0, "reverse")
        assert (result["collinear_blocks"], result["block_sizes"]) == (1, [4])

    def test_one_gene_that_jumped_is_one_inversion_and_cuts_the_blocks(self):
        # reference ranks 1 2 4 3 5: 9 concordant pairs, 1 discordant: tau = 0.8
        result = cs.collinearity(_line([100, 200, 400, 300, 500]), _genes(5))
        assert (result["kendall_tau"], result["inversions"]) == (0.8, 1)
        assert (result["collinear_blocks"], result["block_sizes"], result["largest_block_pairs"]) == (2, [3, 2], 3)

    def test_scattered_best_hits_have_a_low_tau_and_many_blocks(self):
        result = cs.collinearity(_line([500, 100, 400, 200, 300]), _genes(5))
        # ranks 5 1 4 2 3: 4 concordant, 6 discordant: tau = -0.2; the direction flips at each step but the second
        assert result["kendall_tau"] == -0.2 and result["kendall_tau_abs"] == 0.2 and result["inversions"] == 4
        assert result["block_sizes"] == [2, 2, 1] and result["collinear_blocks"] == 3

    def test_a_flipped_gene_breaks_a_block_on_relative_orientation(self):
        """The relative orientation is the BGC gene's strand times the reference gene's: a gene whose reference copy lies on the other strand starts a new block."""
        pairs = _line([100, 300, 500, 700])
        pairs[2]["target_strand"] = -1
        result = cs.collinearity(pairs, _genes(4))
        assert result["kendall_tau"] == 1.0 and result["inversions"] == 0 and result["block_sizes"] == [2, 1, 1]  # the flipped gene is a block of its own; the next gene is opposite to it
        # a gene whose own strand differs from its neighbours' while the reference's does the same keeps the product, so the block holds
        mixed = _line([100, 300, 500, 700])
        genes = [("g1", 1), ("g2", -1), ("g3", 1), ("g4", -1)]
        for pair, strand in zip(mixed, (1, -1, 1, -1), strict=True):
            pair["target_strand"] = strand
        assert cs.collinearity(mixed, genes)["block_sizes"] == [4]

    def test_a_strand_that_is_not_recorded_neither_joins_nor_breaks_a_block(self):
        pairs = _line([100, 300, 500, 700])
        pairs[1]["target_strand"] = None
        pairs[2]["target_strand"] = -1  # g3 is the first with an orientation that differs from g1's
        genes = [("g1", 1), ("g2", 1), ("g3", 1), ("g4", 0)]  # a strand of 0 is not recorded
        result = cs.collinearity(pairs, genes)
        assert result["block_sizes"] == [2, 2]  # g1 g2 (the unknown one joins), then g3 (opposite to g1) starts a block that g4 (unknown) joins

    def test_a_tie_in_the_reference_breaks_a_block_and_tau_is_tau_b(self):
        result = cs.collinearity(_line([100, 100, 300, 400]), _genes(4))
        # g1 and g2 tie on the reference side: 5 comparable pairs of 6, all concordant: tau-b = 5 / sqrt(6 * 5)
        assert result["kendall_tau"] == pytest.approx(5 / (30**0.5), abs=1e-4)
        assert result["block_sizes"] == [1, 3]

    def test_the_order_in_the_entry_stands_in_for_a_position_only_when_there_is_none(self):
        order_only = [_pair(i + 1, None, order=o) for i, o in enumerate([3, 4, 5, 6])]
        result = cs.collinearity(order_only, _genes(4))
        assert result["reference_order_basis"] == "target_order" and result["kendall_tau"] == 1.0
        both = [_pair(1, 100, order=2), {**_pair(2, 300, order=1)}, _pair(3, 500, order=3)]
        # a pair that has both is ordered by its start (the physical place), never by the order
        assert cs.collinearity(both, _genes(3))["reference_order_basis"] == "target_start"
        assert cs.collinearity(both, _genes(3))["kendall_tau"] == 1.0

    def test_a_mixture_of_starts_and_orders_gives_no_order_metric(self):
        pairs = [_pair(1, 100), _pair(2, None, order=2), _pair(3, 500)]
        result = cs.collinearity(pairs, _genes(3))
        assert result["kendall_tau"] is None and "two kinds" in result["reason"] and result["query_extra_genes"] == 0

    def test_fewer_than_three_positioned_pairs_gives_no_order_metric_and_says_why(self):
        two = cs.collinearity(_line([100, 300]), _genes(5))
        assert two["pairs"] == 2 and two["pairs_positioned"] == 2 and two["min_pairs"] == 3
        assert all(two[key] is None for key in ("kendall_tau", "kendall_tau_abs", "inversions", "collinear_blocks", "block_sizes", "largest_block_pairs", "reference_direction"))
        assert "at least 3" in two["reason"]
        three_with_one_unplaced = cs.collinearity([*_line([100, 300]), _pair(3, None)], _genes(3))
        assert three_with_one_unplaced["pairs_positioned"] == 2 and three_with_one_unplaced["kendall_tau"] is None and "2 of the 3 pairs" in three_with_one_unplaced["reason"]
        assert cs.collinearity(_line([100, 300, 500]), _genes(3))["kendall_tau"] == 1.0  # three is enough
        none = cs.collinearity([], _genes(3))
        assert none["pairs"] == 0 and none["query_extra_genes"] is None and none["kendall_tau"] is None

    def test_the_minimum_is_the_one_constant_and_is_refused_below_two(self, monkeypatch):
        assert cs.min_pairs() == TOOL_DEFAULTS["bgc_annotate"]["curated_collinearity_min_pairs"] == 3
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "curated_collinearity_min_pairs", 4)
        assert cs.collinearity(_line([100, 300, 500]), _genes(3))["kendall_tau"] is None
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "curated_collinearity_min_pairs", 1)
        with pytest.raises(ValueError, match="at least 2"):
            cs.min_pairs()

    def test_the_genes_inside_the_matched_span_with_no_pair_are_the_extra_genes(self):
        pairs = [_pair(2, 100), _pair(4, 300), _pair(7, 500)]
        result = cs.collinearity(pairs, _genes(9))
        assert (result["query_span_genes"], result["query_extra_genes"]) == (6, 3)  # g2..g7 hold g3, g5, g6 with no pair
        assert cs.collinearity([_pair(5, None)], _genes(9))["query_extra_genes"] == 0  # needs no reference place

    def test_a_pair_of_a_gene_that_is_not_in_the_bgc_is_counted_and_in_no_other_metric(self):
        pairs = [*_line([100, 300, 500]), {"source_locus": "elsewhere", "target_locus": "x", "target_start": 900, "target_end": 999, "target_strand": 1}]
        result = cs.collinearity(pairs, _genes(3))
        assert (result["pairs"], result["pairs_positioned"], result["kendall_tau"]) == (4, 3, 1.0)

    def test_a_gene_paired_twice_is_in_the_order_once(self):
        pairs = [*_line([100, 300, 500]), {**_pair(1, 900), "target_locus": "other"}]
        assert cs.collinearity(pairs, _genes(3))["pairs_positioned"] == 3  # the first pair of a gene is its place; the caller passes a one-to-one matching

    def test_the_reference_key_needs_a_possible_position(self):
        assert cs.reference_key({"target_start": 5, "target_end": 9}) == (5.0, "target_start")
        assert cs.reference_key({"target_start": 9, "target_end": 5, "target_order": 2}) == (2.0, "target_order")
        assert cs.reference_key({"target_start": 0, "target_end": 5}) == (None, None)
        assert cs.reference_key({"target_start": 5}) == (None, None)
        assert cs.reference_key({"target_start": True, "target_end": 9}) == (None, None)
        assert cs.reference_key({}) == (None, None)


def _brute(queries: list[int], references: list[int]) -> tuple[int, int]:
    concordant = discordant = 0
    for i in range(len(queries)):
        for j in range(i + 1, len(queries)):
            product = (queries[j] - queries[i]) * (references[j] - references[i])
            concordant += product > 0
            discordant += product < 0
    return concordant, discordant


class TestAgainstAnIndependentOracle:
    @pytest.mark.parametrize("seed", range(40))
    def test_tau_and_inversions_equal_scipys_kendall_and_a_brute_force_count(self, seed):
        from scipy.stats import kendalltau

        rng = random.Random(seed)
        n = rng.randint(3, 14)
        genes = sorted(rng.sample(range(1, 40), n))
        starts = [rng.choice(range(1, 12)) * 100 for _ in range(n)] if seed % 3 == 0 else [s * 100 for s in rng.sample(range(1, 60), n)]  # a third of the cases have ties
        pairs = [{"source_locus": f"g{g}", "target_locus": f"r{g}", "target_start": s, "target_end": s + 50, "target_strand": 1} for g, s in zip(genes, starts, strict=True)]
        result = cs.collinearity(pairs, _genes(40))
        reference = kendalltau(genes, starts).statistic
        if reference != reference:  # nan: every reference tied
            assert result["kendall_tau"] is None
            return
        assert result["kendall_tau"] == pytest.approx(reference, abs=1e-4)
        assert result["kendall_tau_abs"] == pytest.approx(abs(reference), abs=1e-4)
        concordant, discordant = _brute(genes, starts)
        assert result["inversions"] == min(concordant, discordant)
        assert sum(result["block_sizes"]) == n and result["collinear_blocks"] == len(result["block_sizes"]) and result["largest_block_pairs"] == max(result["block_sizes"])
        CuratedCollinearity(**result)

    def test_a_block_is_never_longer_than_the_longest_monotone_run_and_a_perfect_order_is_one_block(self):
        rng = random.Random(7)
        for _ in range(60):
            n = rng.randint(3, 12)
            starts = rng.sample(range(1, 80), n)
            result = cs.collinearity(_line([s * 100 for s in starts]), _genes(n))
            ranks = starts
            longest = best = 1
            direction = 0
            for a, b in zip(ranks, ranks[1:], strict=False):
                step = 1 if b > a else -1
                best = best + 1 if direction in (0, step) else 2
                direction = step
                longest = max(longest, best)
            assert result["largest_block_pairs"] <= longest
            assert (result["collinear_blocks"] == 1) == (result["inversions"] == 0 and abs(result["kendall_tau"]) == 1.0)


# The 12 pairs KnownClusterBlast recorded for the gliotoxin BGC of NC_007199.1 (BGC_007a, BGC0003307.1, MIBiG 5.0rc1) and the BGC's 31 genes with their strands
# (results/NC_007199.1/consolidated/fungi_bgc_consolidated.json, 2026-10-29): the reference cluster is stored on the other strand, so every pair is opposite.
GLIOTOXIN_PAIRS = [
    ("AFUA_6G09630", "AAW03310.1", 100, 25058, 26470, -1), ("AFUA_6G09640", "AAW03309.1", 96, 22911, 24338, 1),
    ("AFUA_6G09650", "AAW03308.1", 98, 21248, 22568, -1), ("AFUA_6G09660", "AAW03307.1", 100, 14389, 20893, 1),
    ("AFUA_6G09670", "AAW03306.1", 100, 12134, 13984, -1), ("AFUA_6G09680", "AAW03305.1", 100, 10499, 11966, 1),
    ("AFUA_6G09690", "AAW03304.1", 93, 9295, 10123, 1), ("AFUA_6G09700", "AAW03303.1", 100, 8172, 9043, -1),
    ("AFUA_6G09710", "AAW03302.1", 100, 5955, 7583, -1), ("AFUA_6G09720", "AAW03301.1", 99, 4601, 5565, 1),
    ("AFUA_6G09730", "AAW03300.1", 100, 2576, 4147, 1), ("AFUA_6G09740", "AAW03299.1", 100, 1211, 2273, -1),
]
GLIOTOXIN_GENES = [
    ("AFUA_6G09420", -1), ("AFUA_6G09430", 1), ("AFUA_6G09440", -1), ("AFUA_6G09450", -1), ("AFUA_6G09470", -1), ("AFUA_6G09500", -1), ("AFUA_6G09505", -1),
    ("AFUA_6G09520", 1), ("AFUA_6G09530", 1), ("AFUA_6G09540", 1), ("AFUA_6G09550", 1), ("AFUA_6G09560", 1), ("AFUA_6G09570", -1), ("AFUA_6G09580", 1),
    ("AFUA_6G09590", 1), ("AFUA_6G09600", -1), ("AFUA_6G09610", -1), ("AFUA_6G09620", 1), ("AFUA_6G09630", 1), ("AFUA_6G09640", -1), ("AFUA_6G09650", 1),
    ("AFUA_6G09660", -1), ("AFUA_6G09670", 1), ("AFUA_6G09680", -1), ("AFUA_6G09690", -1), ("AFUA_6G09700", 1), ("AFUA_6G09710", 1), ("AFUA_6G09720", -1),
    ("AFUA_6G09730", -1), ("AFUA_6G09740", 1), ("AFUA_6G09745", 1),
]


def _gliotoxin_hit() -> dict:
    return {
        "accession": "BGC0003307.1", "cluster_type": "NRPS:", "ref_genes_total": 12, "core_gene_hits": 1, "score": 29, "blast_score": 12736.0,
        "synteny_genes": [
            {"source_locus": q, "target_locus": t, "identity": i, "target_start": s, "target_end": e, "target_strand": st} for q, t, i, s, e, st in GLIOTOXIN_PAIRS
        ],
    }


class TestTheGliotoxinClusterOfNc007199:
    def test_the_twelve_pairs_are_one_collinear_block_with_tau_minus_one(self):
        """Acceptance 1 of T599, MIBiG side: the cluster is stored on the other strand (tau -1, |tau| 1.0), every pair opposite in orientation: one block, no inversion, no gap."""
        result = hit_collinearity(_gliotoxin_hit(), GLIOTOXIN_GENES)
        assert (result["pairs"], result["pairs_positioned"], result["kendall_tau"], result["kendall_tau_abs"]) == (12, 12, -1.0, 1.0)
        assert (result["inversions"], result["collinear_blocks"], result["block_sizes"], result["reference_direction"]) == (0, 1, [12], "reverse")
        assert (result["query_extra_genes"], result["query_span_genes"]) == (0, 12)
        CuratedCollinearity(**result)

    def test_annotate_hit_writes_it_beside_the_metrics_only_when_it_is_given_the_genes(self):
        hit = _gliotoxin_hit()
        tags = {tag for tag, _ in GLIOTOXIN_GENES}
        plain = annotate_hit(hit, bgc_genes=tags, core_genes={"AFUA_6G09660"}, core_extent_genes=tags)
        assert "collinearity" not in plain and "collinearity" not in plain["derived_by"]  # not recorded, never inferred
        judged = annotate_hit(hit, bgc_genes=tags, core_genes={"AFUA_6G09660"}, core_extent_genes=tags, query_genes=GLIOTOXIN_GENES)
        assert judged["collinearity"]["kendall_tau_abs"] == 1.0 and judged["derived_by"]["collinearity"] == "funsuite-heuristic:curated-collinearity"
        assert {k: v for k, v in judged.items() if k not in ("collinearity", "derived_by")} == {k: v for k, v in plain.items() if k != "derived_by"}  # nothing else moves
        assert judged["synteny_genes"] == hit["synteny_genes"]  # T164's stored pairs are untouched

    def test_a_pair_of_a_gene_outside_the_bgc_is_not_in_the_order(self):
        hit = _gliotoxin_hit()
        hit["synteny_genes"].append({"source_locus": "AFUA_OTHER", "target_locus": "AAW99999.1", "identity": 80, "target_start": 40000, "target_end": 41000, "target_strand": 1})
        result = hit_collinearity(hit, GLIOTOXIN_GENES)
        assert result["pairs"] == 12 and result["kendall_tau"] == -1.0

    def test_a_report_written_before_t164_has_no_reference_place_and_no_order_metric(self):
        hit = _gliotoxin_hit()
        hit["synteny_genes"] = [{k: v for k, v in pair.items() if not k.startswith("target_s") and k != "target_end"} for pair in hit["synteny_genes"]]
        result = hit_collinearity(hit, GLIOTOXIN_GENES)
        assert result["pairs"] == 12 and result["pairs_positioned"] == 0 and result["kendall_tau"] is None and "at least 3" in result["reason"]
        assert result["query_extra_genes"] == 0  # the query side needs no reference place

    def test_two_query_genes_on_one_reference_gene_count_once(self):
        hit = _gliotoxin_hit()
        hit["synteny_genes"].append({**hit["synteny_genes"][0], "source_locus": "AFUA_6G09620"})  # a paralogue of the first gene hits the same reference gene
        result = hit_collinearity(hit, GLIOTOXIN_GENES)
        assert (result["pairs"], result["pairs_positioned"]) == (12, 12)  # the maximum one-to-one matching keeps one of the two: the order is read over a permutation
        assert result["inversions"] <= 1 and result["kendall_tau"] < 0

    def test_the_consolidations_judgement_records_it_on_the_top_hit_and_the_prediction_evidence(self):
        genes = [GeneFeature(locus_tag=tag, start=1000 * i + 1, end=1000 * i + 900, strand=strand) for i, (tag, strand) in enumerate(GLIOTOXIN_GENES)]
        raw = RawBGC(
            tool_name="antiSMASH_8", original_id="region007", scaffold="NC_007199.1", start=genes[0].start, end=genes[-1].end, raw_class="NRPS",
            core_genes=["AFUA_6G09660"], mibig_top_hit=_gliotoxin_hit(),
        )
        evidence = raw.to_evidence()
        top = judge_mibig_hits([raw], [evidence], genes, {tag for tag, _ in GLIOTOXIN_GENES})
        assert top is not None and top["collinearity"]["kendall_tau"] == -1.0 and top["collinearity"]["collinear_blocks"] == 1
        assert evidence.metadata["mibig_hits"][0]["collinearity"] == top["collinearity"]


@pytest.fixture(scope="module")
def hits():
    return json.loads((FIXTURES / "af293_top_hits.json").read_text(encoding="utf-8"))


class TestTheRealTopHitsOfAf293:
    """The 27 real KnownClusterBlast top hits of Af293 (T479's fixture; no strands: the orientation is not recorded)."""

    def test_every_hit_gets_a_consistent_record_that_validates(self, hits):
        order_metrics = 0
        for entry in hits:
            genes = [(tag, None) for tag in entry["genes"]]
            result = hit_collinearity(entry["hit"], genes)
            CuratedCollinearity(**result)
            positioned = result["pairs_positioned"]
            if result["kendall_tau"] is not None:
                order_metrics += 1
                assert positioned >= 3 and sum(result["block_sizes"]) == positioned
                assert 0 <= result["kendall_tau_abs"] <= 1 and result["inversions"] <= positioned * (positioned - 1) // 2
            else:
                assert positioned < 3 or result["reason"]
            if result["query_span_genes"] is not None:
                assert result["query_extra_genes"] == result["query_span_genes"] - len({p["source_locus"] for p in entry["hit"]["synteny_genes"] if p["source_locus"] in set(entry["genes"])})
        assert order_metrics >= 10  # the real hits with at least three positioned pairs are read, none is skipped for no reason
