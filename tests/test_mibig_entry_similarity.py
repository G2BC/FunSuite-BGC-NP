"""BGC Annotate: a BGC's similarity to the fungal entries of MIBiG 5.0rc1 from the ``ref_hit`` rows ``reference_homology`` already
writes, and the BGC's MIBiG analogue across KnownClusterBlast and that set (T480; ``docs/bgc_annotate.md`` §17 item 13 and §23 item 14).

Three layers. The pure functions of :mod:`funsuite_bgc_np.bgc_annotate.mibig_entry_similarity` run on synthetic ``ref_hit`` rows: a
4-gene entry matched by 3 BGC genes, one of which hits two reference genes (any-hit 4 of 4, one-to-one 3 of 4); the eligibility
rule T479 wrote, applied to the entry's pairs; the query-coverage denominator (``mibig_entry_query_coverage_basis``); the analogue
across the two sources. The runner path runs ``reference_homology`` over the real DIAMOND tables of ``tests/fixtures/annotation/
reference_homology/`` (nine Af293 chromosome 6 proteins against MIBiG 5.0rc1's fungal set) and checks the rows are made on every run,
the cache included. The Af293 regression (BGC_044 and BGC0003307) is an integration test on a real results tree
(``FUNSUITE_AF293_RESULTS``).
"""

from __future__ import annotations

import csv
import dataclasses
import json
import os
from pathlib import Path
from typing import Any

import pytest

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import mibig_entry_similarity as mes
from funsuite_bgc_np.bgc_annotate.annotator import BgcInput
from funsuite_bgc_np.bgc_annotate.refhits import ReferenceHomology
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, BgcAnnotationSummary, MibigAnalogue, bgc_annotation_export_facts
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

# the real-data tree and the fixture search of the reference_homology tests
from test_annotation_refhits import BGCS, FixtureSearch, _tree

RELEASE = "5.0rc1 (pre-release)"
ENTRY = "BGC9000001"


@pytest.fixture
def fixture_search(monkeypatch: pytest.MonkeyPatch):
    """``reference_homology`` answers a search with the real DIAMOND tables of the fixture (no DIAMOND runs); ``calls`` counts the searches."""
    FixtureSearch.calls = []
    monkeypatch.setattr(ReferenceHomology, "search_class", FixtureSearch)
    return FixtureSearch


@pytest.fixture
def one_gene_rows_kept(monkeypatch: pytest.MonkeyPatch):
    """The floor on matched genes at 1 (T523): the fixture proteins are single genes of their entries, which is what the tests of the
    runner below read their DIAMOND numbers from; the default floor of 2 is tested in ``TestTheFloorOnMatchedGenes``."""
    monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "mibig_entry_min_matched_genes", 1)


def _ref_row(tag: str, reference: str, *, entry: str = ENTRY, identity: float = 0.6, q_coverage: float = 0.9, score: float = 300.0, db: str = "mibig") -> tuple[str, dict[str, Any]]:
    """A ``ref_hit`` row (the fields of ``annotator.ROW_FIELDS``) of the gene ``tag``, keyed by that gene's sequence key."""
    return f"key-{tag}", {
        "feature_type": "ref_hit",
        "db_name": db,
        "db_version": RELEASE if db == "mibig" else "1",
        "method": "upstream:diamond@2.2.8",
        "feature_id": f"{db}:{entry}:{reference}",
        "identity": identity,
        "q_coverage": q_coverage,
        "t_coverage": 0.9,
        "score": score,
        "qualifiers": {
            "mibig_accession": entry,
            "reference_id": f"{entry}:{reference}",
            "name": f"Gene {reference}",
            "organism": "Aspergillus testus",
            "taxon_id": "1234",
            "source_details": {"compounds": ["Testoxin"], "mibig_entry_version": "1"},
        },
    }


def _rows(pairs: list[tuple[str, str]], relation: str | None = None, **kwargs: Any) -> dict[str, list[dict[str, Any]]]:
    """The ``ref_hit`` rows of ``pairs``; ``relation`` (T437) is the ``taxon_relation`` ``reference_homology`` writes on each (with
    ``non_independent`` for R0-R2 and the entry's ``ref_taxid``); ``None``: rows written before the card."""
    out: dict[str, list[dict[str, Any]]] = {}
    for tag, reference in pairs:
        key, row = _ref_row(tag, reference, **kwargs)
        if relation is not None:
            row["qualifiers"].update(taxon_relation=relation, non_independent=relation in ("R0", "R1", "R2"), ref_taxid=330879)
        out.setdefault(key, []).append(row)
    return out


def _merge(*tables: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    """The rows of several tables by sequence key (a gene's rows from each)."""
    out: dict[str, list[dict[str, Any]]] = {}
    for table in tables:
        for key, rows in table.items():
            out.setdefault(key, []).extend(rows)
    return out


_WHOLE_BGC = "whole"


def _bgc(
    genes: int = 10, *, core: tuple[str, ...] = ("g1",), extent: tuple[str, ...] | None | str = _WHOLE_BGC, bgc_id: str = "BGC_001"
) -> BgcInput:
    """A BGC of ``genes`` genes. Its core extent (T443 part b) is, unless a test says otherwise, all of them: the default basis is
    ``core`` (T503, board decision 61), so a test of another rule's number reads the same ratios as on the envelope; ``extent=None`` is
    a report that records no core."""
    tags = tuple(f"g{i}" for i in range(1, genes + 1))
    return BgcInput(bgc_id, "chr1", 1, 1000, tags, core_locus_tags=core, core_extent_locus_tags=tags if extent == _WHOLE_BGC else extent)


def _tag_to_key(genes: int = 10) -> dict[str, str]:
    return {f"g{i}": f"key-g{i}" for i in range(1, genes + 1)}


def _one(rows: list[dict[str, Any]]) -> dict[str, Any]:
    assert len(rows) == 1
    return rows[0]["qualifiers"]


RULE = mes.EntryRule.from_defaults()
ENVELOPE_RULE = dataclasses.replace(RULE, coverage_basis="envelope")


class TestTheRule:
    def test_the_numbers_are_the_cards_and_t479s(self):
        assert (RULE.min_identity, RULE.min_query_coverage, RULE.coverage_basis) == (0.30, 0.25, "core")
        # T503, board decision 61: the MIBiG 4.0 and the MIBiG 5.0rc1 sides read one denominator, the BGC's core extent
        assert RULE.coverage_basis == RULE.label.query_coverage_basis == TOOL_DEFAULTS["bgc_annotate"]["mibig_label_query_coverage_basis"]
        record = RULE.as_record()
        assert record["label_rule"]["mibig_label_min_ref_genes"] == 3 and record["label_rule"]["mibig_label_min_similarity_one_to_one"] == 0.50
        assert record["method"] == "funsuite-heuristic:mibig-entry-coverage"
        assert RULE.min_matched_genes == 2 and record["mibig_entry_min_matched_genes"] == 2  # T523, decision 61

    def test_the_search_already_enforces_a_higher_coverage_and_the_card_says_so(self):
        limits = mes.search_limits()
        assert limits["query_cover_percent"] == 50.0 and limits["subject_cover_percent"] == 50.0 and limits["max_target_seqs"] == 25
        assert limits["query_cover_percent"] / 100 > RULE.min_query_coverage

    def test_an_unknown_coverage_basis_is_refused(self, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "mibig_entry_query_coverage_basis", "everything")
        with pytest.raises(ValueError, match="one of envelope, core"):
            mes.EntryRule.from_defaults()

    def test_the_gene_counts_are_the_content_manifests(self):
        counts = mes.reference_gene_counts()
        assert len(counts) == 452 and counts["BGC0003307"] == 12 and counts["BGC0002162"] == 2


class TestTheSimilarity:
    def test_a_four_gene_entry_matched_by_three_genes_one_of_which_hits_two_reference_genes(self):
        """g1 hits r1 and r2, g2 hits r3, g3 hits r4: any-hit covers 4 of 4 reference genes, but g1 can pair only one of r1 and r2, so
        the one-to-one matching covers 3 of 4 (75 %), the overcount is 25 points, and the matched pairs are recorded."""
        rows = _rows([("g1", "r1"), ("g1", "r2"), ("g2", "r3"), ("g3", "r4")])
        q = _one(mes.entry_rows(_bgc(), _tag_to_key(), rows, {ENTRY: 4}, RULE))
        assert (q["ref_genes_total"], q["ref_genes_hit"], q["ref_genes_matched"]) == (4, 4, 3)
        assert (q["similarity_one_to_one"], q["overcount"]) == (75, 25)
        assert (q["query_genes_hit"], q["query_genes_in_bgc"], q["query_gene_coverage"]) == (3, 10, 0.3)
        matched = [(p["source_locus"], p["target_id"]) for p in q["pairs"]]  # the rows record the matched pairs
        assert len(matched) == 3 and {tag for tag, _ in matched} == {"g1", "g2", "g3"}
        assert len({reference for _, reference in matched}) == 3  # no reference gene is used twice
        assert q["pairs_considered"] == 4
        assert q["label_eligible"] is True and q["label_reason"] == "eligible" and q["known_cluster"] == "curated_match"

    def test_the_entry_is_flagged_non_independent_when_it_is_of_the_genomes_strain_or_species_t437(self):
        """T437 (decision 56): the entry's organism relates to the genome as its proteins' ``ref_hit`` rows say; the row counts either way and says
        so (BGC0003307 is Af293's own gliotoxin cluster). The most specific relation of the matched pairs is the entry's."""
        pairs = [("g1", "r1"), ("g2", "r2"), ("g3", "r3")]
        own = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows(pairs, "R0"), {ENTRY: 4}, RULE))
        assert (own["taxon_relation"], own["taxon_relation_name"], own["non_independent"], own["entry_taxid"]) == ("R0", "own_record", True, 330879)
        species = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows(pairs, "R2"), {ENTRY: 4}, RULE))
        assert (species["taxon_relation"], species["non_independent"]) == ("R2", True)
        far = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows(pairs, "R5"), {ENTRY: 4}, RULE))
        assert (far["taxon_relation"], far["non_independent"]) == ("R5", False)
        assert far["label_eligible"] is True and species["label_eligible"] is True  # it counts: the relation changes no label
        unassessed = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows(pairs, "not_assessed"), {ENTRY: 4}, RULE))
        assert (unassessed["taxon_relation"], unassessed["non_independent"]) == (None, None)
        before = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows(pairs), {ENTRY: 4}, RULE))  # rows written before T437
        assert (before["taxon_relation"], before["non_independent"], before["entry_taxid"]) == (None, None, None)
        # the pairs differ only in identity: the own-record tier (R0) needs it, so the most specific relation wins
        mixed = _merge(_rows(pairs[:1], "R0"), _rows(pairs[1:], "R1"))
        assert _one(mes.entry_rows(_bgc(), _tag_to_key(), mixed, {ENTRY: 4}, RULE))["taxon_relation"] == "R0"

    def test_the_analogue_carries_the_relation_of_the_entry_t437(self):
        rows = _rows([("g1", "r1"), ("g2", "r2"), ("g3", "r3")], "R0")
        (row,) = mes.entry_rows(_bgc(), _tag_to_key(), rows, {ENTRY: 4}, RULE)
        evidence = AnnotationEvidence.create(**row, bgc_id="BGC_001", bgc_ids=["BGC_001"], annotator="reference_homology")
        analogue = mes.choose_analogue([evidence], {"knownclusterblast": False, "reference_homology": True}).analogue
        assert analogue is not None and (analogue.taxon_relation, analogue.non_independent) == ("R0", True)

    def test_the_row_is_a_funsuite_rule_over_diamond_pairs_hinted_e4(self):
        rows = _rows([("g1", "r1"), ("g2", "r2"), ("g3", "r3")])
        row = mes.entry_rows(_bgc(), _tag_to_key(), rows, {ENTRY: 4}, RULE)[0]
        assert row["tool"] == "funsuite" and row["method"] == "funsuite-heuristic:mibig-entry-coverage"
        assert (row["feature_type"], row["feature_id"], row["level_hint"], row["evidence_class"]) == (
            "mibig_entry_similarity", f"mibig:{ENTRY}", "E4", "sequence_similarity"
        )
        assert (row["db_name"], row["db_version"]) == ("mibig", RELEASE)
        assert (row["score"], row["score_kind"]) == (75.0, mes.SCORE_KIND)
        assert row["feature_label"] == "Testoxin (Aspergillus testus)"
        q = row["qualifiers"]
        assert q["mibig_release"] == RELEASE and q["mibig_release_status"] == "pre-release"
        assert q["pairs_method"] == "upstream:diamond@2.2.8" and q["derived_by"]["pairs"] == "upstream:diamond@2.2.8"
        assert q["non_independent"] is None and q["entry_class"] is None  # not assessed (T437) / not recorded (T510): the summary says why
        assert q["query_coverage_basis"] == "core" and q["core_genes_paired"] == ["g1"]
        # a row of the contract, as the runner makes it
        evidence = AnnotationEvidence.create(**{k: v for k, v in row.items()}, bgc_id="BGC_001", bgc_ids=["BGC_001"], annotator="reference_homology")
        assert evidence.scope == "bgc" and evidence.annotator == "reference_homology"

    def test_a_pair_below_the_identity_or_the_query_coverage_floor_is_not_a_pair(self):
        rows = _merge(_rows([("g1", "r1")]), _rows([("g2", "r2")], identity=0.29), _rows([("g3", "r3")], q_coverage=0.24), _rows([("g4", "r4")], identity=0.30, q_coverage=0.25))
        q = _one(mes.entry_rows(_bgc(), _tag_to_key(), rows, {ENTRY: 4}, RULE))
        assert sorted(p["source_locus"] for p in q["pairs"]) == ["g1", "g4"]  # the floors are inclusive

    def test_only_the_mibig_database_and_only_the_genes_of_the_bgc_count(self):
        rows = _merge(_rows([("g1", "r1"), ("g4", "r4")]), _rows([("g2", "r2")], db="swissprot_fungi"), _rows([("g99", "r3")]))
        q = _one(mes.entry_rows(_bgc(), _tag_to_key(), rows, {ENTRY: 4}, RULE))
        assert [p["source_locus"] for p in q["pairs"]] == ["g1", "g4"]

    def test_a_bgc_without_a_pair_has_no_row_and_entries_are_ordered_by_similarity(self):
        assert mes.entry_rows(_bgc(), _tag_to_key(), {}, {ENTRY: 4}, RULE) == []
        rows = _merge(_rows([("g1", "r1"), ("g2", "r2")], entry="BGC9000002"), _rows([("g1", "r1"), ("g2", "r2"), ("g3", "r3")]))
        out = mes.entry_rows(_bgc(), _tag_to_key(), rows, {ENTRY: 4, "BGC9000002": 4}, RULE)
        assert [r["feature_id"] for r in out] == [f"mibig:{ENTRY}", "mibig:BGC9000002"]  # 75 % before 50 %
        assert [r["qualifiers"]["rank"] for r in out] == [1, 2]


class TestTheEligibility:
    def _judge(self, pairs, total, **bgc_kwargs):
        return _one(mes.entry_rows(_bgc(**bgc_kwargs), _tag_to_key(), _rows(pairs), {ENTRY: total}, RULE))

    def test_a_reference_of_one_or_two_genes_at_100_percent_is_not_eligible(self):
        q = self._judge([("g1", "r1"), ("g2", "r2")], 2)
        assert q["similarity_one_to_one"] == 100
        assert (q["label_eligible"], q["label_reason"], q["label_failed"]) == (False, "weak_small_reference", ["reference_below_min_genes"])
        assert q["known_cluster"] == "weak_similarity"

    def test_a_core_gene_of_the_bgc_must_be_paired(self):
        q = self._judge([("g2", "r1"), ("g3", "r2"), ("g4", "r3")], 4, core=("g1",))
        assert q["core_gene_hit"] is False and q["label_failed"] == ["core_gene_not_hit"] and q["label_eligible"] is False

    def test_exactly_the_one_to_one_floor_is_borderline_and_below_it_is_not_eligible(self):
        borderline = self._judge([("g1", "r1"), ("g2", "r2")], 4)
        assert (borderline["similarity_one_to_one"], borderline["label_eligible"], borderline["known_cluster"]) == (50, "borderline", "curated_match")
        below = self._judge([("g1", "r1"), ("g2", "r2")], 8, genes=4)  # 2 of 4 genes of the BGC are paired: the coverage floor is met, the similarity is 25 %
        assert (below["similarity_one_to_one"], below["label_eligible"], below["label_reason"]) == (25, False, "below_one_to_one_floor")

    def test_the_query_coverage_floor_reads_the_envelope_when_the_basis_says_so(self):
        """3 of 40 genes of the BGC are paired (7.5 %) against a floor of 20 %: weak, as T479 judged a KnownClusterBlast hit before T503."""
        rows = _rows([("g1", "r1"), ("g2", "r2"), ("g3", "r3")])
        q = _one(mes.entry_rows(_bgc(40, extent=("g1", "g2", "g3", "g4")), _tag_to_key(40), rows, {ENTRY: 4}, ENVELOPE_RULE))
        assert (q["query_coverage_basis"], q["query_genes_in_bgc"], q["label_failed"]) == ("envelope", 40, ["query_coverage_below_min"])
        # on the default basis, the core extent of 4 genes, the same pairs cover 3 of 4
        q = _one(mes.entry_rows(_bgc(40, extent=("g1", "g2", "g3", "g4")), _tag_to_key(40), rows, {ENTRY: 4}, RULE))
        assert (q["query_coverage_basis"], q["query_genes_in_bgc"], q["label_eligible"]) == ("core", 4, True)

    def test_the_core_basis_reads_the_genes_of_the_core_extent_and_leaves_the_one_to_one_similarity(self):
        rule = RULE
        extent = tuple(f"g{i}" for i in range(1, 9))  # the core extent holds 8 of the 40 genes
        rows = _rows([("g1", "r1"), ("g2", "r2"), ("g3", "r3")])
        q = _one(mes.entry_rows(_bgc(40, extent=extent), _tag_to_key(40), rows, {ENTRY: 4}, rule))
        assert q["query_coverage_basis"] == "core"
        assert (q["query_genes_hit"], q["query_genes_in_bgc"], q["query_gene_coverage"]) == (3, 8, 0.375)
        assert q["similarity_one_to_one"] == 75 and q["label_eligible"] is True
        # a paired gene outside the core extent is not counted in the coverage, but still pairs and matches
        rows = _rows([("g1", "r1"), ("g2", "r2"), ("g30", "r3")])
        q = _one(mes.entry_rows(_bgc(40, extent=extent), _tag_to_key(40), rows, {ENTRY: 4}, rule))
        assert (q["query_genes_hit"], q["ref_genes_matched"]) == (2, 3)

    def test_the_core_basis_says_so_when_the_report_records_no_core_or_an_empty_one(self):
        rule = RULE
        rows = _rows([("g1", "r1"), ("g2", "r2"), ("g3", "r3")])
        for extent, words in ((None, "records no core extent"), ((), "empty")):
            q = _one(mes.entry_rows(_bgc(extent=extent), _tag_to_key(), rows, {ENTRY: 4}, rule))
            assert q["label_eligible"] is None and q["label_reason"] == "not_assessable" and words in q["label_detail"]
            assert q["known_cluster"] is None  # nothing is inferred

    def test_an_entry_the_manifest_does_not_know_is_not_assessable(self):
        pairs = _rows([("g1", "r1"), ("g2", "r2")])
        q = _one(mes.entry_rows(_bgc(), _tag_to_key(), pairs, {}, RULE))
        assert q["ref_genes_total"] is None and q["similarity_one_to_one"] is None and q["label_eligible"] is None
        row = mes.entry_rows(_bgc(), _tag_to_key(), pairs, {}, RULE)[0]
        assert row["score"] is None and row["score_kind"] is None


class TestTheFloorOnMatchedGenes:
    """T523 (board decision 61, the user's answer on T480, option B): an entry is a row only when the one-to-one matching pairs at least
    ``mibig_entry_min_matched_genes`` (2) genes of the BGC with genes of the entry."""

    def test_the_floor_is_two_by_default_and_a_whole_number_of_at_least_one(self, monkeypatch):
        assert TOOL_DEFAULTS["bgc_annotate"]["mibig_entry_min_matched_genes"] == 2
        for bad in (0, -1, 1.5, "2", True, None):
            monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "mibig_entry_min_matched_genes", bad)
            with pytest.raises(ValueError, match="whole number of at least 1"):
                mes.EntryRule.from_defaults()

    def test_one_matched_gene_is_no_row_and_two_are(self):
        one = _rows([("g1", "r1")])
        two = _rows([("g1", "r1"), ("g2", "r2")])
        assert mes.entry_rows(_bgc(), _tag_to_key(), one, {ENTRY: 4}, RULE) == []
        assert len(mes.entry_rows(_bgc(), _tag_to_key(), two, {ENTRY: 4}, RULE)) == 1
        rows, left_out = mes.entry_rows_with_left_out(_bgc(), _tag_to_key(), one, {ENTRY: 4}, RULE)
        assert rows == [] and left_out == [{"entry": ENTRY, "matched_genes": 1, "ref_genes_total": 4}]
        assert mes.entry_rows_with_left_out(_bgc(), _tag_to_key(), two, {ENTRY: 4}, RULE)[1] == []

    def test_the_floor_reads_the_one_to_one_matching_not_the_number_of_hits(self):
        """One gene that hits two reference genes is two hits and one matched gene: the matching can pair it only once."""
        rows = _rows([("g1", "r1"), ("g1", "r2"), ("g1", "r3")])
        rows_made, left_out = mes.entry_rows_with_left_out(_bgc(), _tag_to_key(), rows, {ENTRY: 4}, RULE)
        assert rows_made == [] and left_out[0]["matched_genes"] == 1
        # the same gene's second reference gene is a hit of a second BGC gene: now two genes are matched
        both = _rows([("g1", "r1"), ("g1", "r2"), ("g2", "r2")])
        assert _one(mes.entry_rows(_bgc(), _tag_to_key(), both, {ENTRY: 4}, RULE))["ref_genes_matched"] == 2

    def test_the_floor_is_the_rules_and_a_floor_of_one_keeps_every_entry(self):
        rows = _merge(_rows([("g1", "r1")], entry="BGC9000002"), _rows([("g1", "r1"), ("g2", "r2")]))
        sizes = {ENTRY: 4, "BGC9000002": 4}
        assert [r["feature_id"] for r in mes.entry_rows(_bgc(), _tag_to_key(), rows, sizes, RULE)] == [f"mibig:{ENTRY}"]
        every = dataclasses.replace(RULE, min_matched_genes=1)
        assert [r["feature_id"] for r in mes.entry_rows(_bgc(), _tag_to_key(), rows, sizes, every)] == [f"mibig:{ENTRY}", "mibig:BGC9000002"]
        three = dataclasses.replace(RULE, min_matched_genes=3)
        assert mes.entry_rows(_bgc(), _tag_to_key(), rows, sizes, three) == []

    def test_the_rank_is_the_place_among_the_rows_kept(self):
        """A one-gene entry of a small reference reads 100 % and would be rank 1 without the floor."""
        rows = _merge(_rows([("g1", "r1")], entry="BGC9000002"), _rows([("g1", "r1"), ("g2", "r2"), ("g3", "r3")]))
        sizes = {ENTRY: 4, "BGC9000002": 1}
        every = dataclasses.replace(RULE, min_matched_genes=1)
        assert [r["qualifiers"]["rank"] for r in mes.entry_rows(_bgc(), _tag_to_key(), rows, sizes, every)] == [1, 2]
        kept = mes.entry_rows(_bgc(), _tag_to_key(), rows, sizes, RULE)
        assert [(r["feature_id"], r["qualifiers"]["rank"]) for r in kept] == [(f"mibig:{ENTRY}", 1)]

    def test_a_row_of_one_matched_gene_can_never_be_eligible_so_the_floor_changes_no_label(self):
        """T479's rule (a reference of at least 3 genes with at least half matched) needs 2 matched genes: for every size of reference and
        of BGC, an entry with one matched gene is neither ``true`` nor ``borderline``. With the floor at 1 the row is still made, and judged."""
        every = dataclasses.replace(RULE, min_matched_genes=1)
        for total in range(1, 61):
            for genes in (1, 2, 4, 10):
                q = _one(mes.entry_rows(_bgc(genes), _tag_to_key(genes), _rows([("g1", "r1")]), {ENTRY: total}, every))
                assert q["ref_genes_matched"] == 1
                assert q["label_eligible"] is False, (total, genes, q["label_reason"])

    def test_every_row_the_floor_keeps_may_be_eligible_and_none_it_drops_could_have_been(self):
        every = dataclasses.replace(RULE, min_matched_genes=1)
        for total in (3, 4, 5, 6, 10, 20):
            for matched in range(1, total + 1):
                pairs = [(f"g{i}", f"r{i}") for i in range(1, matched + 1)]
                kwargs = (_bgc(20), _tag_to_key(20), _rows(pairs), {ENTRY: total})
                q = _one(mes.entry_rows(*kwargs, every))
                kept = mes.entry_rows(*kwargs, RULE)
                assert bool(kept) == (matched >= 2)
                if q["label_eligible"] in (True, "borderline"):
                    assert kept, (total, matched)  # the floor never removes a row that may name the BGC

    def test_the_analogue_is_the_same_with_and_without_the_floor(self):
        """A BGC with one-gene entries (a 1-gene reference at 100 %, a 20-gene one at 5 %) and one real entry: the same analogue, the same
        alternatives; only the rows judged differ."""
        pairs = {
            ENTRY: [("g1", "r1"), ("g2", "r2"), ("g3", "r3")],
            "BGC9000002": [("g1", "r1")],
            "BGC9000003": [("g2", "r1")],
        }
        rows = _merge(*[_rows(p, entry=entry) for entry, p in pairs.items()])
        sizes = {ENTRY: 4, "BGC9000002": 1, "BGC9000003": 20}
        every = dataclasses.replace(RULE, min_matched_genes=1)

        def analogue(rule):
            made = mes.entry_rows(_bgc(), _tag_to_key(), rows, sizes, rule)
            evidence = [AnnotationEvidence.create(**row, bgc_id="BGC_001", bgc_ids=["BGC_001"], annotator="reference_homology") for row in made]
            return mes.choose_analogue(evidence, RAN), len(made)

        with_floor, kept = analogue(RULE)
        without, all_rows = analogue(every)
        assert (kept, all_rows) == (1, 3)
        assert with_floor.analogue == without.analogue and with_floor.alternatives == without.alternatives
        assert with_floor.status == without.status == "chosen" and with_floor.analogue.accession == ENTRY
        assert (with_floor.judged["reference_homology"], without.judged["reference_homology"]) == (1, 3)

    def test_the_summary_counts_what_the_floor_left_out_and_in_which_bgc(self):
        bgcs = [_bgc(bgc_id="BGC_001"), _bgc(bgc_id="BGC_002")]
        proteins = {key: _Protein((tag,)) for tag, key in _tag_to_key().items()}
        rows = _merge(_rows([("g1", "r1")], entry="BGC9000002"), _rows([("g1", "r1"), ("g2", "r2")]), _rows([("g3", "r3")], entry="BGC9000003"))
        out, summary = mes.derive_rows(bgcs, proteins, rows, {ENTRY: 4, "BGC9000002": 4, "BGC9000003": 4}, RULE)
        assert [len(out[b.bgc_id]) for b in bgcs] == [1, 1]  # both BGCs read the same genes
        floor = summary["floor"]
        assert floor["mibig_entry_min_matched_genes"] == 2 and summary["rule"]["mibig_entry_min_matched_genes"] == 2
        assert (floor["rows_left_out"], floor["rows_before_floor"], summary["rows"]) == (4, 6, 2)
        assert floor["rows_left_out_by_bgc"] == {"BGC_001": 2, "BGC_002": 2} and floor["bgcs_with_rows_left_out"] == 2
        assert (summary["entries_with_a_pair"], summary["entries_with_a_row"], floor["entries_left_out"]) == (3, 1, 2)
        assert "mibig_entry_min_matched_genes" in floor["note"]


class _Protein:
    """The one field of a ``ProteinInput`` that ``derive_rows`` reads: the locus tags of the gene."""

    def __init__(self, locus_tags: tuple[str, ...]) -> None:
        self.locus_tags = locus_tags


def _hit_row(kind: str, accession: str, *, source: str = "kcb", eligible: Any = True, percent: int | None = 80, total: int | None = 10, release: str | None = None, bgc: str = "BGC_001") -> AnnotationEvidence:
    """A BGC-level row that offers a MIBiG reference: a ``mibig_hit`` (KnownClusterBlast) or a ``mibig_entry_similarity``."""
    if kind == "mibig_hit":
        fields = dict(
            annotator="context_ingest", tool="funsuite", tool_version="0", method="funsuite-heuristic:test",
            feature_type="mibig_hit", feature_id=f"MIBiG:{accession}", feature_label=f"{accession} product",
            db_name="MIBiG", db_version=release or "4.0", evidence_class="imported_tool_output", level_hint="E4",
        )
    else:
        fields = dict(
            annotator="reference_homology", tool="funsuite", tool_version="0", method="funsuite-heuristic:mibig-entry-coverage",
            feature_type="mibig_entry_similarity", feature_id=f"mibig:{accession}", feature_label=f"{accession} product",
            db_name="mibig", db_version=release or RELEASE, evidence_class="sequence_similarity", level_hint="E4",
        )
    qualifiers = {
        "accession": accession, "mibig_accession": accession, "label_eligible": eligible,
        "similarity_one_to_one": percent, "ref_genes_total": total, "ref_genes_matched": None if percent is None or total is None else percent * total // 100,
    }
    return AnnotationEvidence.create(bgc_id=bgc, bgc_ids=[bgc], qualifiers=qualifiers, **fields)


RAN = {"knownclusterblast": True, "reference_homology": True}


class TestTheAnalogue:
    def test_the_highest_one_to_one_similarity_then_the_larger_reference_wins_across_both_sources(self):
        rows = [
            _hit_row("mibig_hit", "BGC0000001.3", percent=80, total=10),
            _hit_row("mibig_entry_similarity", "BGC0000002", percent=90, total=5),
            _hit_row("mibig_entry_similarity", "BGC0000003", percent=90, total=9),
        ]
        result = mes.choose_analogue(rows, RAN)
        assert result.status == "chosen" and result.known_cluster == "curated_match"
        assert (result.analogue.accession, result.analogue.source, result.analogue.release, result.analogue.release_status) == (
            "BGC0000003", "reference_homology", RELEASE, "pre-release"
        )
        assert [a.accession for a in result.alternatives] == ["BGC0000002", "BGC0000001.3"]
        assert result.judged == {"knownclusterblast": 1, "reference_homology": 2, "funbgcs_entry": 0} and result.eligible == result.judged
        assert result.method == "funsuite-heuristic:mibig-analogue"

    def test_a_tie_goes_to_knownclusterblast_a_final_release_before_the_pre_release(self):
        rows = [_hit_row("mibig_entry_similarity", "BGC0000009", percent=80, total=10), _hit_row("mibig_hit", "BGC0000001.3", percent=80, total=10)]
        analogue = mes.choose_analogue(rows, RAN).analogue
        assert (analogue.source, analogue.release, analogue.release_status) == ("knownclusterblast", "4.0", "final")

    def test_a_hit_that_may_not_name_the_bgc_is_judged_and_never_chosen(self):
        rows = [_hit_row("mibig_hit", "BGC0000001.3", eligible=False, percent=100, total=2), _hit_row("mibig_entry_similarity", "BGC0000002", eligible="borderline", percent=50, total=4)]
        result = mes.choose_analogue(rows, RAN)
        assert result.analogue.accession == "BGC0000002" and result.analogue.label_eligible == "borderline"
        assert result.judged == {"knownclusterblast": 1, "reference_homology": 1, "funbgcs_entry": 0}
        assert result.eligible == {"knownclusterblast": 0, "reference_homology": 1, "funbgcs_entry": 0}
        assert result.alternatives == []

    def test_none_eligible_is_weak_similarity_and_says_which_sources_ran(self):
        result = mes.choose_analogue([_hit_row("mibig_hit", "BGC0000001.3", eligible=False)], RAN)
        assert (result.status, result.analogue, result.known_cluster) == ("none_eligible", None, "weak_similarity")
        nothing = mes.choose_analogue([], {"knownclusterblast": True, "reference_homology": False})
        assert (nothing.status, nothing.known_cluster, nothing.sources) == ("none_eligible", None, {"knownclusterblast": True, "reference_homology": False, "funbgcs_entry": False})

    def test_a_run_of_neither_source_assesses_nothing(self):
        result = mes.choose_analogue([], {"knownclusterblast": False, "reference_homology": False})
        assert (result.status, result.known_cluster) == ("not_assessed", None)

    def test_a_hit_with_no_recorded_eligibility_is_not_an_analogue(self):
        """A report written before T479 records none: nothing is inferred, so it is judged and not chosen."""
        row = _hit_row("mibig_hit", "BGC0000001.3", eligible=None)
        assert mes.choose_analogue([row], RAN).status == "none_eligible"

    def test_the_model_refuses_a_record_that_contradicts_itself(self):
        good = mes.choose_analogue([_hit_row("mibig_hit", "BGC0000001.3")], RAN)
        record = good.model_dump()
        for change in ({"status": "none_eligible"}, {"known_cluster": None}, {"eligible": {"knownclusterblast": 0, "reference_homology": 0}}, {"sources": {"knownclusterblast": True}}):
            with pytest.raises(ValueError):
                MibigAnalogue.model_validate({**record, **change})

    def test_a_summary_exports_its_analogue_and_one_without_leaves_the_cells_empty(self):
        analogue = mes.choose_analogue([_hit_row("mibig_entry_similarity", "BGC0000002", percent=75, total=4)], RAN)
        base = {
            "bgc_id": "BGC_001", "locus_tags": ["g1"], "role_counts": {role: 0 for role in vocabulary().roles} | {"unknown": 1},
            "level_counts": {level: 0 for level in vocabulary().levels} | {"E5": 1}, "unknown_fraction": 1.0,
            "method": "funsuite-heuristic:annotation-reconcile",
        }
        facts = bgc_annotation_export_facts(BgcAnnotationSummary(**base, mibig_analogue=analogue))
        assert facts["annotation_mibig_analogue"] == "BGC0000002" and facts["annotation_mibig_analogue_source"] == "reference_homology"
        assert facts["annotation_mibig_analogue_release"] == RELEASE and facts["annotation_mibig_analogue_similarity"] == "75"
        assert facts["annotation_mibig_known_cluster"] == "curated_match"
        # a summary written before the card: no analogue, empty cells, and it loads
        before = bgc_annotation_export_facts(BgcAnnotationSummary(**base))
        assert not any(name.startswith("annotation_mibig") for name in before)
        none = bgc_annotation_export_facts(BgcAnnotationSummary(**base, mibig_analogue=mes.choose_analogue([], RAN)))
        assert not any(name.startswith("annotation_mibig") for name in none)


# ---------------------------------------------------------------------------------------------------------------------
# The runner: rows made from the real DIAMOND tables of the reference_homology fixture


def _bgc_table(sample: Path, feature_type: str | None = "mibig_entry_similarity") -> list[dict[str, Any]]:
    """The BGC rows ``reference_homology`` wrote: the ``mibig_entry_similarity`` ones (this file's subject), or every row (``None``; T598 adds ``funbgcs_entry_similarity``)."""
    path = sample / step_reports.bgc_annotate_evidence_table("reference_homology").with_suffix(".bgc.tsv")
    with open(path, encoding="utf-8", newline="") as handle:
        rows = [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]
    return [row for row in rows if feature_type is None or row["feature_type"] == feature_type]


def _mark_core(sample: Path, *tags: str) -> None:
    path = sample / step_reports.BGC_MINING_REPORT
    report = json.loads(path.read_text(encoding="utf-8"))
    for bgc in report["bgcs"]:
        for gene in bgc["genes"]:
            gene["is_core"] = gene["locus_tag"] in tags
    path.write_text(json.dumps(report), encoding="utf-8")


def _mark_extent(sample: Path) -> None:
    """Record a core extent for every BGC of the tree's report: all its genes (the ratios are then the envelope's)."""
    path = sample / step_reports.BGC_MINING_REPORT
    report = json.loads(path.read_text(encoding="utf-8"))
    for bgc in report["bgcs"]:
        genes = bgc["genes"]
        if not genes:
            continue
        bgc["core"] = {
            "method": "funsuite-heuristic:core-extent", "rule_version": "1:k2g2b1", "status": "defined",
            "start": min(g["start"] for g in genes), "end": max(g["end"] for g in genes), "gene_count": len(genes),
            "runs": [{"start": min(g["start"] for g in genes), "end": max(g["end"] for g in genes), "genes": [g["locus_tag"] for g in genes]}],
        }
    path.write_text(json.dumps(report), encoding="utf-8")


def _run(sample: Path):
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [ReferenceHomology()], cpus=2)


class TestTheRunner:
    def test_the_scope_carries_the_core_genes_and_the_core_extent_when_the_report_records_them(self, tmp_path):
        sample = _tree(tmp_path)
        _mark_core(sample, "AFUA_6G03520")
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        by_id = {b.bgc_id: b for b in scope.bgcs}
        assert by_id["BGC_A"].core_locus_tags == ("AFUA_6G03520",) and by_id["BGC_B"].core_locus_tags == ()
        assert by_id["BGC_A"].core_extent_locus_tags is None  # the report records no core extent: never inferred from the genes

    def test_rows_are_made_from_the_ref_hit_rows_of_the_run_with_no_new_search(self, tmp_path, fixture_search, one_gene_rows_kept):
        sample = _tree(tmp_path)
        _mark_core(sample, "AFUA_6G03520", "AFUA_6G08560")
        _mark_extent(sample)  # the default basis is the core extent (T503): the tree's report must record one
        report = _run(sample)
        searched = list(fixture_search.calls)
        everything = _bgc_table(sample, None)
        rows = _bgc_table(sample)
        assert {row["feature_type"] for row in everything} == {"mibig_entry_similarity", "funbgcs_entry_similarity"}  # T598 adds the FunBGCs side to the same table
        assert rows and {row["bgc_id"] for row in everything} <= set(BGCS) and all(row["locus_tag"] == "" for row in everything)
        # BGC0002212 (7 reference genes) is hit by two genes of BGC_A, AFUA_6G03520 at 30.0 % identity and AFUA_6G08560 at 29.7 %
        # (DIAMOND's own numbers): the second is under the 0.30 floor and is no pair, the first is a pair and a core gene
        q = next(r for r in rows if r["bgc_id"] == "BGC_A" and r["qualifiers"]["mibig_accession"] == "BGC0002212")["qualifiers"]
        assert (q["ref_genes_total"], q["ref_genes_hit"], q["ref_genes_matched"], q["core_gene_hit"]) == (7, 1, 1, True)
        assert q["label_eligible"] is False and "one_to_one_similarity_below_floor" in q["label_failed"]
        assert [(p["source_locus"], p["identity"]) for p in q["pairs"]] == [("AFUA_6G03520", 30.0)] and q["pairs_considered"] == 1  # percent, the one pair schema (T615)
        assert q["pairs_schema"] == "funsuite-curated-synteny-pair/1" and q["entry_position_basis"] == "mibig_protein_order"
        only = q["pairs"][0]
        assert only["position_basis"] == "mibig_protein_order" and only["target_order"] >= 1 and only["target_start"] is None and only["target_id"].startswith("BGC0002212:")
        assert q["collinearity"]["pairs"] == 1 and q["collinearity"]["kendall_tau"] is None and "at least" in q["collinearity"]["reason"]
        # the annotator's summary says what it made and how
        summary = report.metadata["annotator_summaries"]["reference_homology"]["mibig_entry_similarity"]
        assert summary["derived"] is True and summary["release"] == RELEASE and summary["rows"] == len(rows)
        assert summary["search_limits"]["query_cover_percent"] == 50.0 and summary["rule"]["mibig_entry_query_coverage_basis"] == "core"
        assert "ribosomal class" in summary["entry_class"]["rule"] and "taxon relation of the entry's organism" in summary["non_independent"]["rule"] and "T510" not in summary["entry_class"]["rule"] and "T437" not in summary["non_independent"]["rule"]
        assert summary["entry_class"]["rows"] == {"with_class": 0, "without_class": len(rows), "ripp_core_rule_exempt": 0}  # the test tree's curated table records no class (T510)
        assert summary["non_independent"]["rows_by_independence"] == {"non_independent": 0, "independent": 0, "not_assessed": len(rows)}  # the test tree's genome records no taxon
        # a second run reads every protein from the cache and makes the same BGC rows again (never cached, never stale)
        again = _run(sample)
        assert fixture_search.calls == searched and again.metadata["annotator_summaries"]["reference_homology"]["mibig_entry_similarity"]["rows"] == len(rows)
        assert _bgc_table(sample, None) == everything

    def test_a_new_rule_changes_the_rows_without_a_new_search(self, tmp_path, fixture_search, one_gene_rows_kept, monkeypatch):
        sample = _tree(tmp_path)
        _mark_core(sample, "AFUA_6G03520", "AFUA_6G08560")
        _run(sample)
        mibig = lambda: _bgc_table(sample)  # noqa: E731
        before = len(mibig())
        searched = list(fixture_search.calls)
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "mibig_entry_min_identity", 0.50)
        _run(sample)
        after = mibig()
        assert fixture_search.calls == searched and 0 < len(after) < before
        assert all(p["identity"] >= 0.50 for row in after for p in row["qualifiers"]["pairs"])

    def test_reconciliation_attaches_the_analogue_and_the_sources_that_ran(self, tmp_path, fixture_search, one_gene_rows_kept):
        sample = _tree(tmp_path)
        _mark_core(sample, "AFUA_6G03520", "AFUA_6G08560")
        report = _run(sample)
        by_id = {summary.bgc_id: summary for summary in report.bgcs}
        analogue = by_id["BGC_A"].mibig_analogue
        assert analogue is not None and analogue.sources == {"knownclusterblast": False, "reference_homology": True, "funbgcs_entry": True}
        assert analogue.judged["knownclusterblast"] == 0 and analogue.judged["reference_homology"] > 0
        assert analogue.status == "none_eligible" and analogue.known_cluster == "weak_similarity"  # no hit of this tree may name its BGC
        assert set(analogue.model_dump()) >= {"status", "sources", "judged", "eligible", "known_cluster", "method", "rule"}

    def test_the_default_floor_leaves_out_the_single_gene_rows_of_the_fixture_with_no_new_search(self, tmp_path, fixture_search, monkeypatch):
        """T523: the nine fixture proteins hit 61 (BGC, entry) pairs, each by one gene. With the floor of 1 they are 61 rows; with the
        default floor of 2 there is none, the summary counts the 61 and the run reads the cache (no search), and no analogue moves."""
        sample = _tree(tmp_path)
        _mark_core(sample, "AFUA_6G03520", "AFUA_6G08560")
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "mibig_entry_min_matched_genes", 1)
        every = _run(sample)
        searched, kept = list(fixture_search.calls), len(_bgc_table(sample))
        assert kept == 61 and every.metadata["annotator_summaries"]["reference_homology"]["mibig_entry_similarity"]["floor"]["rows_left_out"] == 0
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "mibig_entry_min_matched_genes", 2)
        report = _run(sample)
        assert fixture_search.calls == searched and _bgc_table(sample) == []
        summary = report.metadata["annotator_summaries"]["reference_homology"]["mibig_entry_similarity"]
        assert (summary["rows"], summary["floor"]["rows_left_out"], summary["floor"]["rows_before_floor"]) == (0, kept, kept)
        assert summary["floor"]["rows_left_out_by_bgc"] == {"BGC_A": 16, "BGC_B": 45}
        assert summary["rule"]["mibig_entry_min_matched_genes"] == 2
        for before, after in zip(every.bgcs, report.bgcs, strict=True):
            assert (before.mibig_analogue.status, before.mibig_analogue.analogue, before.mibig_analogue.alternatives) == (
                after.mibig_analogue.status, after.mibig_analogue.analogue, after.mibig_analogue.alternatives
            )

    def test_the_run_log_says_how_many_rows_the_floor_left_out(self, tmp_path, fixture_search):
        sample = _tree(tmp_path)
        lines: list[str] = []
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [ReferenceHomology()], cpus=2, log=lines.append)
        said = [line for line in lines if "mibig_entry_similarity row(s)" in line]
        assert len(said) == 1 and "0 mibig_entry_similarity row(s) for 0 BGC(s); 61 more left out" in said[0]
        assert "fewer than 2 genes of the BGC are matched one to one" in said[0]

    def test_benchmark_mode_derives_no_bgc_rows(self, tmp_path, fixture_search, monkeypatch):
        monkeypatch.setattr(ReferenceHomology, "benchmark", True)
        sample = _tree(tmp_path)
        report = _run(sample)
        assert _bgc_table(sample) == []
        assert report.metadata["annotator_summaries"]["reference_homology"]["mibig_entry_similarity"]["derived"] is False
        assert all(b.mibig_analogue.status == "none_eligible" for b in report.bgcs)


# ---------------------------------------------------------------------------------------------------------------------
# The entries below the floor are dropped as rows and still counted (T523 revision, board decision 61)

BELOW = {"knownclusterblast": 0, "reference_homology": 3, "funbgcs_entry": 0}
ZERO = {"knownclusterblast": 0, "reference_homology": 0, "funbgcs_entry": 0}


class TestTheEntriesBelowTheFloorAreStillJudged:
    """The user's decision (T480 B) was to drop the one-gene rows and COUNT them, not to change what a BGC's analogue says: a BGC whose
    only MIBiG 5 entries were below the floor keeps ``known_cluster`` ``weak_similarity`` (``null`` would read as "not assessed" although
    the search ran)."""

    def test_only_entries_below_the_floor_are_a_weak_similarity(self):
        result = mes.choose_analogue([], RAN, BELOW)
        assert (result.status, result.analogue, result.known_cluster) == ("none_eligible", None, "weak_similarity")
        assert result.judged == ZERO and result.judged_below_floor == BELOW and result.eligible == ZERO
        # no entry judged at all is not a weak similarity
        none = mes.choose_analogue([], RAN, ZERO)
        assert (none.status, none.known_cluster, none.judged_below_floor) == ("none_eligible", None, ZERO)

    def test_a_caller_that_does_not_know_records_nothing_never_zero(self):
        result = mes.choose_analogue([], RAN)
        assert result.judged_below_floor is None and result.known_cluster is None

    def test_they_change_no_choice(self):
        rows = [_hit_row("mibig_hit", "BGC0000001.3", percent=80, total=10), _hit_row("mibig_entry_similarity", "BGC0000002", percent=90, total=5)]
        without, with_floor = mes.choose_analogue(rows, RAN, ZERO), mes.choose_analogue(rows, RAN, BELOW)
        assert (with_floor.status, with_floor.analogue, with_floor.alternatives, with_floor.known_cluster) == (
            without.status, without.analogue, without.alternatives, "curated_match"
        )
        assert with_floor.judged == without.judged and with_floor.eligible == without.eligible

    def test_a_judged_but_ineligible_row_and_below_floor_entries_are_both_hits(self):
        row = _hit_row("mibig_entry_similarity", "BGC0000002", eligible=False, percent=25, total=8)
        result = mes.choose_analogue([row], RAN, BELOW)
        assert (result.judged["reference_homology"], result.judged_below_floor["reference_homology"], result.known_cluster) == (1, 3, "weak_similarity")

    def test_a_source_that_did_not_run_is_not_assessed_whatever_the_count(self):
        result = mes.choose_analogue([], {"knownclusterblast": False, "reference_homology": False}, ZERO)
        assert (result.status, result.known_cluster) == ("not_assessed", None)

    def test_the_model_refuses_what_contradicts_the_count(self):
        record = mes.choose_analogue([], RAN, BELOW).model_dump()
        for change, message in (
            ({"known_cluster": None}, "known_cluster"),  # the count is a hit judged
            ({"judged_below_floor": {"reference_homology": 3}}, "one entry for each source"),
            ({"judged_below_floor": {"knownclusterblast": 0, "reference_homology": -1, "funbgcs_entry": 0}}, "a count"),
            ({"judged_below_floor": {"knownclusterblast": 2, "reference_homology": 0, "funbgcs_entry": 0}}, "only the searches of reference_homology"),
        ):
            with pytest.raises(ValueError, match=message):
                MibigAnalogue.model_validate({**record, **change})
        # no hit of any kind and a weak similarity is as wrong as before
        record = mes.choose_analogue([], RAN, ZERO).model_dump()
        with pytest.raises(ValueError, match="known_cluster"):
            MibigAnalogue.model_validate({**record, "known_cluster": "weak_similarity"})

    def test_a_record_written_before_the_count_loads_and_says_nothing_of_it(self):
        record = mes.choose_analogue([_hit_row("mibig_hit", "BGC0000001.3")], RAN).model_dump()
        record.pop("judged_below_floor")
        loaded = MibigAnalogue.model_validate(record)
        assert loaded.judged_below_floor is None and loaded.known_cluster == "curated_match"
        weak = mes.choose_analogue([_hit_row("mibig_hit", "BGC0000001.3", eligible=False)], RAN).model_dump()
        weak.pop("judged_below_floor")
        assert MibigAnalogue.model_validate(weak).known_cluster == "weak_similarity"

    def test_the_count_is_read_from_the_summarys_floor(self):
        summary = {"derived": True, "floor": {"rows_left_out_by_bgc": {"BGC_A": 16, "BGC_B": 0, "BGC_C": 2}}}
        assert mes.below_floor_by_bgc(summary) == {"BGC_A": 16, "BGC_C": 2}
        for nothing in (None, {}, {"derived": False, "reason": "benchmark"}, {"floor": None}, {"floor": {}}, {"floor": {"rows_left_out_by_bgc": []}}):
            assert mes.below_floor_by_bgc(nothing) == {}

    def test_derive_rows_gives_the_counts_the_analogue_reads(self):
        bgcs = [_bgc(bgc_id="BGC_001"), _bgc(bgc_id="BGC_002")]
        proteins = {key: _Protein((tag,)) for tag, key in _tag_to_key().items()}
        rows = _merge(_rows([("g1", "r1")], entry="BGC9000002"), _rows([("g3", "r3")], entry="BGC9000003"))
        out, summary = mes.derive_rows(bgcs, proteins, rows, {"BGC9000002": 4, "BGC9000003": 4}, RULE)
        assert out == {"BGC_001": [], "BGC_002": []} and mes.below_floor_by_bgc(summary) == {"BGC_001": 2, "BGC_002": 2}


def _observe(tmp_path: Path) -> dict[str, tuple[Any, Any, Any]]:
    """What the fixture run says of each BGC's analogue: ``known_cluster``, rows judged, entries judged below the floor."""
    sample = _tree(tmp_path)
    _mark_core(sample, "AFUA_6G03520", "AFUA_6G08560")
    report = _run(sample)
    return {b.bgc_id: (b.mibig_analogue.known_cluster, b.mibig_analogue.judged["reference_homology"], (b.mibig_analogue.judged_below_floor or {}).get("reference_homology")) for b in report.bgcs}


@pytest.fixture
def mibig_side_only(monkeypatch: pytest.MonkeyPatch):
    """No FunBGCs pair (identity 2.0 passes none): the tests below read ``known_cluster`` and the counts of the MIBiG side alone, which the FunBGCs side
    (T598: ``tests/test_funbgcs_entry_similarity.py``) would add its own hits to."""
    monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "funbgcs_entry_min_identity", 2.0)


class TestTheRunnerKeepsTheWeakSimilarity:
    def test_the_fixture_bgcs_keep_weak_similarity_at_the_default_floor(self, tmp_path, fixture_search, monkeypatch, mibig_side_only):
        """All 61 (BGC, entry) pairs of the fixture are one-gene: no row, 16 and 45 counted, and ``weak_similarity`` as with the rows."""
        assert _observe(tmp_path / "default") == {"BGC_A": ("weak_similarity", 0, 16), "BGC_B": ("weak_similarity", 0, 45)}
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "mibig_entry_min_matched_genes", 1)
        assert _observe(tmp_path / "every_row") == {"BGC_A": ("weak_similarity", 16, 0), "BGC_B": ("weak_similarity", 45, 0)}

    def test_judged_plus_below_floor_is_the_number_of_rows_there_were(self, tmp_path, fixture_search, monkeypatch, mibig_side_only):
        with_floor = _observe(tmp_path / "default")
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "mibig_entry_min_matched_genes", 1)
        every = _observe(tmp_path / "every_row")
        assert {b: v[1] + v[2] for b, v in with_floor.items()} == {b: v[1] + v[2] for b, v in every.items()}

    def test_benchmark_mode_counts_nothing_below_a_floor(self, tmp_path, fixture_search, monkeypatch, mibig_side_only):
        monkeypatch.setattr(ReferenceHomology, "benchmark", True)
        assert _observe(tmp_path) == {"BGC_A": (None, 0, 0), "BGC_B": (None, 0, 0)}


class TestTheBelowFloorCountMutants:
    """Each mutant drops the count somewhere on its way from the floor to the BGC's analogue; each changes what the run says of a BGC
    whose only entries were below the floor, so a test that reads ``known_cluster`` fails on it (the observation is not the right one)."""

    RIGHT = {"BGC_A": ("weak_similarity", 0, 16), "BGC_B": ("weak_similarity", 0, 45)}

    @pytest.fixture(autouse=True)
    def _mibig_only(self, mibig_side_only):
        """The mutants drop the MIBiG side's count; the FunBGCs side keeps its own (it has its own mutants in ``tests/test_funbgcs_entry_similarity.py``)."""

    def test_the_unmutated_run_is_right(self, tmp_path, fixture_search):
        assert _observe(tmp_path) == self.RIGHT

    def test_a_runner_that_hands_reconciliation_no_counts(self, tmp_path, fixture_search, monkeypatch):
        from funsuite_bgc_np.bgc_annotate import runner

        monkeypatch.setattr(runner, "below_floor_by_bgc", lambda summary: {})
        seen = _observe(tmp_path)
        assert set(seen) == set(self.RIGHT) and seen != self.RIGHT and all(v[0] is None and v[2] == 0 for v in seen.values())

    def test_a_reconciliation_that_ignores_the_counts(self, tmp_path, fixture_search, monkeypatch):
        from funsuite_bgc_np.bgc_annotate import reconcile

        original = reconcile.choose_mibig_analogue
        monkeypatch.setattr(reconcile, "choose_mibig_analogue", lambda rows, ran, below=None: original(rows, ran, None))
        seen = _observe(tmp_path)
        assert set(seen) == set(self.RIGHT) and seen != self.RIGHT and all(v[0] is None and v[2] is None for v in seen.values())

    def test_an_analogue_that_records_the_counts_but_does_not_judge_by_them(self, tmp_path, fixture_search, monkeypatch):
        from funsuite_bgc_np.bgc_annotate import reconcile

        original = reconcile.choose_mibig_analogue

        def judge_only_rows(rows, ran, below=None):
            return original(rows, ran, {name: 0 for name in (below or {})} if below is not None else None)

        monkeypatch.setattr(reconcile, "choose_mibig_analogue", judge_only_rows)
        seen = _observe(tmp_path)
        assert set(seen) == set(self.RIGHT) and seen != self.RIGHT and all(v[0] is None for v in seen.values())

    def test_a_floor_that_leaves_out_without_counting(self, tmp_path, fixture_search, monkeypatch):
        real = mes.entry_rows_with_left_out
        monkeypatch.setattr(mes, "entry_rows_with_left_out", lambda *args, **kwargs: (real(*args, **kwargs)[0], []))
        seen = _observe(tmp_path)
        assert set(seen) == set(self.RIGHT) and seen != self.RIGHT and all(v[0] is None and v[2] == 0 for v in seen.values())

    def test_a_summary_that_forgets_the_counts_by_bgc(self, tmp_path, fixture_search, monkeypatch):
        real = mes.derive_rows

        def forgetful(*args, **kwargs):
            out, summary = real(*args, **kwargs)
            summary["floor"]["rows_left_out_by_bgc"] = {}
            return out, summary

        monkeypatch.setattr(mes, "derive_rows", forgetful)  # refhits calls it through this module
        seen = _observe(tmp_path)
        assert set(seen) == set(self.RIGHT) and seen != self.RIGHT and all(v[0] is None for v in seen.values())


# ---------------------------------------------------------------------------------------------------------------------
# The Af293 regression (a real results tree)

AF293 = os.environ.get("FUNSUITE_AF293_RESULTS")


@pytest.mark.integration
def test_the_gliotoxin_bgc_reports_its_similarity_to_bgc0003307():
    """T480 acceptance: on an Af293 BGC Annotate tree (``FUNSUITE_AF293_RESULTS``, a BGC Annotate run with ``reference_homology`` on
    MIBiG 5.0rc1), the gliotoxin BGC (BGC_044) has a ``mibig_entry_similarity`` row for BGC0003307 (12 reference genes)."""
    if not AF293:
        pytest.skip("FUNSUITE_AF293_RESULTS names no Af293 BGC Annotate tree")
    table = Path(AF293) / "bgc_annotate" / "evidence" / "reference_homology.bgc.tsv"
    if not table.is_file():
        pytest.skip(f"{table} does not exist: re-run funsuite bgc-annotate with T480")
    with open(table, encoding="utf-8", newline="") as handle:
        rows = [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]
    gliotoxin = [r for r in rows if r["qualifiers"]["mibig_accession"] == "BGC0003307" and r["bgc_id"].startswith("BGC_044")]
    assert gliotoxin, "no BGC_044 row for BGC0003307"
    best = max(gliotoxin, key=lambda r: r["qualifiers"]["similarity_one_to_one"] or 0)["qualifiers"]
    assert best["ref_genes_total"] == 12 and best["mibig_release"] == RELEASE
    assert best["ref_genes_matched"] >= 1


# ---------------------------------------------------------------------------------------------------------------------
# T615: the pairs of an entry row are the one pair schema, with the entry's order and a collinearity
# ---------------------------------------------------------------------------------------------------------------------


def _entry_genes(*references: str, names: dict[str, tuple[str | None, str | None]] | None = None) -> dict[str, mes.EntryGenes]:
    """One entry ``ENTRY`` whose proteins, in the curated table's order, are ``references`` (the bare protein ids)."""
    return {ENTRY: mes.EntryGenes({f"{ENTRY}:{r}": place for place, r in enumerate(references, start=1)}, dict(names or {}))}


class TestThePairsAreTheOneSchemaT615:
    def test_a_pair_has_the_order_of_the_entry_and_no_position_and_the_curated_names(self):
        bgc = dataclasses.replace(_bgc(), gene_coordinates={"g1": (100, 400, 1), "g2": (500, 900, -1)})
        genes = _entry_genes("r1", "r2", "r3", names={"r2": ("symB", "ketoreductase")})
        q = _one(mes.entry_rows(bgc, _tag_to_key(), _rows([("g1", "r1"), ("g2", "r2"), ("g3", "r3")]), {ENTRY: 3}, RULE, genes))
        first, second, third = q["pairs"]
        assert (first["source_locus"], first["target_locus"], first["target_id"], first["target_order"]) == ("g1", "r1", f"{ENTRY}:r1", 1)
        assert first["position_basis"] == "mibig_protein_order" and first["target_start"] is None and first["target_end"] is None and first["target_strand"] is None
        assert first["identity"] == 60.0 and first["q_coverage"] == 90.0 and first["t_coverage"] == 90.0 and first["bitscore"] == 300.0  # percents, not fractions
        assert (first["query_index"], first["query_start"], first["query_end"], first["query_strand"]) == (1, 100, 400, 1)
        assert first["target_gene"] == "Gene r1"  # no curated symbol: the name the reference gives
        assert (second["target_gene"], second["target_name"], second["query_strand"]) == ("symB", "ketoreductase", -1)  # the curated annotation of the protein
        assert [p["target_order"] for p in (first, second, third)] == [1, 2, 3] and third["query_strand"] is None  # no coordinates for g3: not recorded
        assert q["pairs_schema"] == "funsuite-curated-synteny-pair/1" and q["entry_position_basis"] == "mibig_protein_order"
        assert q["derived_by"]["collinearity"] == "funsuite-heuristic:curated-collinearity"

    def test_every_pair_validates_against_the_one_model(self):
        from funsuite_bgc_np.consolidation.models import CuratedSyntenyPair

        q = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows([("g1", "r1"), ("g2", "r2")]), {ENTRY: 3}, RULE, _entry_genes("r1", "r2", "r3")))
        assert [CuratedSyntenyPair.model_validate(p).position_basis for p in q["pairs"]] == ["mibig_protein_order"] * 2

    def test_the_collinearity_is_the_same_function_as_funbgcs_and_reads_the_entry_order(self):
        """Four genes of the BGC pair with the entry's genes 1, 2, 3, 4 in the same order: tau 1, one block; reverse the entry and tau is still |1|, direction reverse."""
        same = _entry_genes("r1", "r2", "r3", "r4")
        pairs = _rows([("g1", "r1"), ("g2", "r2"), ("g3", "r3"), ("g4", "r4")])
        c = _one(mes.entry_rows(_bgc(), _tag_to_key(), pairs, {ENTRY: 4}, RULE, same))["collinearity"]
        assert (c["pairs"], c["pairs_positioned"], c["reference_order_basis"]) == (4, 4, "target_order")
        assert (c["kendall_tau"], c["reference_direction"], c["collinear_blocks"], c["inversions"], c["block_sizes"]) == (1.0, "same", 1, 0, [4])
        reverse = _entry_genes("r4", "r3", "r2", "r1")
        c = _one(mes.entry_rows(_bgc(), _tag_to_key(), pairs, {ENTRY: 4}, RULE, reverse))["collinearity"]
        assert (c["kendall_tau"], c["kendall_tau_abs"], c["reference_direction"], c["collinear_blocks"]) == (-1.0, 1.0, "reverse", 1)

    def test_a_jumped_gene_is_an_inversion_and_splits_the_blocks(self):
        genes = _entry_genes("r1", "r2", "r4", "r3", "r5")  # the entry lists r4 before r3: g3 and g4 swap
        pairs = _rows([("g1", "r1"), ("g2", "r2"), ("g3", "r3"), ("g4", "r4"), ("g5", "r5")])
        c = _one(mes.entry_rows(_bgc(), _tag_to_key(), pairs, {ENTRY: 5}, RULE, genes))["collinearity"]
        assert c["inversions"] == 1 and c["collinear_blocks"] >= 2 and 0 < c["kendall_tau_abs"] < 1

    def test_an_entry_the_curated_table_does_not_list_has_pairs_with_no_place_and_no_basis(self):
        q = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows([("g1", "r1"), ("g2", "r2")]), {ENTRY: 3}, RULE, {}))
        assert all(p["target_order"] is None and p["position_basis"] is None for p in q["pairs"])
        assert q["entry_position_basis"] is None and q["collinearity"]["pairs_positioned"] == 0
        no_table = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows([("g1", "r1"), ("g2", "r2")]), {ENTRY: 3}, RULE))  # a caller that passes none: the same
        assert no_table["pairs"] == q["pairs"]

    def test_an_order_only_basis_with_a_position_is_refused_by_the_model(self):
        from pydantic import ValidationError

        from funsuite_bgc_np.consolidation.models import CuratedSyntenyPair

        with pytest.raises(ValidationError, match="has no position"):
            CuratedSyntenyPair(source_locus="g1", target_locus="r1", position_basis="mibig_protein_order", target_start=1, target_end=9, target_order=1)

    def test_the_entry_genes_come_from_the_curated_table_records(self):
        index = {
            "BGC1": {"accession": "BGC1", "proteins": ["BGC1:A.1", "BGC1:B.1"], "gene_annotations": [{"id": "B.1", "name": "symB", "product": "kinase"}, {"name": "no id"}]},
            "BGC2": {"accession": "BGC2", "proteins": [], "gene_annotations": []},  # an entry with no proteins in the refhits database is no entry here
        }
        genes = mes.entry_genes_from_index(index)
        assert list(genes) == ["BGC1"] and genes["BGC1"].order == {"BGC1:A.1": 1, "BGC1:B.1": 2} and genes["BGC1"].curated == {"B.1": ("symB", "kinase")}


class TestTheRippAdaptationT510:
    """T479's RiPP adaptation for the entry rows: the entry's classes are MIBiG's ``biosynthesis.classes[].class`` of the curated MIBiG table."""

    PAIRS = [("g2", "r2"), ("g3", "r3"), ("g4", "r4")]  # three of the entry's four genes; the BGC's one core gene, g1, pairs with nothing (the precursor no search paired)

    @staticmethod
    def _genes(*classes: str) -> dict[str, mes.EntryGenes]:
        return {ENTRY: mes.EntryGenes({f"{ENTRY}:r{n}": n for n in range(1, 5)}, {}, classes=tuple(classes))}

    def test_the_classes_come_from_the_curated_table_records_as_written_each_once(self):
        index = {
            ENTRY: {"accession": ENTRY, "proteins": [f"{ENTRY}:r1"], "biosynthesis": {"classes": [{"class": "ribosomal"}, {"class": "PKS", "subclass": "Type I"}, {"class": "ribosomal"}, {"subclass": "x"}]}},
            "BGC9000002": {"accession": "BGC9000002", "proteins": ["BGC9000002:r1"], "biosynthesis": {"classes": []}},
            "BGC9000003": {"accession": "BGC9000003", "proteins": ["BGC9000003:r1"]},  # a record with no biosynthesis section
        }
        genes = mes.entry_genes_from_index(index)
        assert genes[ENTRY].classes == ("ribosomal", "PKS") and genes["BGC9000002"].classes == () and genes["BGC9000003"].classes == ()

    def test_a_ribosomal_entry_whose_precursor_no_gene_paired_is_eligible_and_flagged(self):
        q = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows(self.PAIRS), {ENTRY: 4}, RULE, self._genes("ribosomal")))
        assert q["entry_class"] == ["ribosomal"] and q["core_gene_hit"] is False
        assert q["label_eligible"] is True and q["label_flags"] == ["ripp_core_rule_exempt"] and q["label_failed"] == [] and q["known_cluster"] == "curated_match"
        assert (q["ref_genes_matched"], q["similarity_one_to_one"]) == (3, 75)

    def test_a_hybrid_entry_with_a_ribosomal_class_is_a_ripp_too_and_another_class_is_not(self):
        hybrid = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows(self.PAIRS), {ENTRY: 4}, RULE, self._genes("PKS", "ribosomal")))
        assert hybrid["entry_class"] == ["PKS", "ribosomal"] and hybrid["label_flags"] == ["ripp_core_rule_exempt"] and hybrid["label_eligible"] is True
        plain = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows(self.PAIRS), {ENTRY: 4}, RULE, self._genes("PKS")))
        assert plain["entry_class"] == ["PKS"] and plain["label_eligible"] is False and plain["label_failed"] == ["core_gene_not_hit"] and plain["label_flags"] == []

    def test_an_entry_with_no_recorded_class_is_judged_without_the_adaptation_and_says_so(self):
        for genes in (self._genes(), {}, None):
            q = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows(self.PAIRS), {ENTRY: 4}, RULE, genes))
            assert q["entry_class"] is None and q["label_eligible"] is False and q["label_failed"] == ["core_gene_not_hit"]

    def test_the_adaptation_waives_the_core_gene_check_and_nothing_else(self):
        thin = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows([("g2", "r2"), ("g3", "r3")]), {ENTRY: 6}, RULE, self._genes("ribosomal")))
        assert thin["label_eligible"] is False and "one_to_one_similarity_below_floor" in thin["label_failed"] and "core_gene_not_hit" not in thin["label_failed"]
        small = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows([("g2", "r2"), ("g3", "r3")]), {ENTRY: 2}, RULE, self._genes("ribosomal")))
        assert small["label_eligible"] is False and "reference_below_min_genes" in small["label_failed"] and "core_gene_not_hit" not in small["label_failed"]

    def test_the_summary_counts_the_rows_by_class_and_exemption(self):
        bgc = _bgc()
        proteins = {key: _Protein((tag,)) for tag, key in _tag_to_key().items()}
        out, summary = mes.derive_rows([bgc], proteins, _rows(self.PAIRS), {ENTRY: 4}, RULE, self._genes("ribosomal"))
        assert len(out[bgc.bgc_id]) == 1 and summary["entry_class"]["rows"] == {"with_class": 1, "without_class": 0, "ripp_core_rule_exempt": 1}
        assert "ribosomal" in summary["entry_class"]["rule"] and "T510" not in summary["entry_class"]["rule"]
        _, bare = mes.derive_rows([bgc], proteins, _rows(self.PAIRS), {ENTRY: 4}, RULE, None)
        assert bare["entry_class"]["rows"] == {"with_class": 0, "without_class": 1, "ripp_core_rule_exempt": 0}

    @pytest.mark.integration
    def test_the_installed_table_has_the_six_fungal_ripp_entries_of_the_card(self):
        from funsuite_bgc_np.curated_bgc import CuratedBgcNotInstalled, read_mibig_entry_index

        try:
            index = read_mibig_entry_index()
        except CuratedBgcNotInstalled as exc:
            pytest.skip(f"needs the curated BGC tables of funsuite setup --tools curated_bgc: {exc}")
        genes = mes.entry_genes_from_index(index)
        fungal_active = {a for a, r in index.items() if r.get("status") == "active" and (r.get("taxon") or {}).get("fungal") and r.get("proteins")}
        ripp = sorted(a for a in fungal_active if "ribosomal" in genes[a].classes)
        assert ripp == ["BGC0000627", "BGC0001306", "BGC0001398", "BGC0002746", "BGC0002747", "BGC0003175"]
        assert all(genes[a].classes for a in fungal_active)  # MIBiG records at least one class for every fungal entry


class TestThePositionsT625:
    def test_an_entry_with_positions_gives_pairs_a_place_on_the_kcb_basis_and_the_place_by_start_as_the_order(self):
        index = {
            ENTRY: {
                "accession": ENTRY,
                "proteins": [f"{ENTRY}:r1", f"{ENTRY}:r2", f"{ENTRY}:r3"],  # refhits' order; the cluster runs r3 r2 r1
                "position_basis": "kcb_data",
                "protein_positions": [
                    {"id": f"{ENTRY}:r1", "start": 3001, "end": 4000, "strand": 1, "order": 3},
                    {"id": f"{ENTRY}:r2", "start": 1501, "end": 2500, "strand": -1, "order": 2},
                    {"id": f"{ENTRY}:r3", "start": 11, "end": 1000, "strand": 1, "order": 1},
                ],
            }
        }
        genes = mes.entry_genes_from_index(index)
        assert genes[ENTRY].positions[f"{ENTRY}:r2"] == (1501, 2500, -1)
        bgc = dataclasses.replace(_bgc(), gene_coordinates={"g1": (100, 400, 1), "g2": (500, 900, -1), "g3": (1000, 1400, 1)})
        q = _one(mes.entry_rows(bgc, _tag_to_key(), _rows([("g1", "r1"), ("g2", "r2"), ("g3", "r3")]), {ENTRY: 3}, RULE, genes))
        first, second, third = q["pairs"]
        assert (first["position_basis"], first["target_start"], first["target_end"], first["target_strand"], first["target_order"]) == ("kcb_data", 3001, 4000, 1, 3)
        assert (second["target_start"], second["target_strand"], third["target_start"], third["target_order"]) == (1501, -1, 11, 1)
        assert q["entry_position_basis"] == "kcb_data" and q["collinearity"]["reference_order_basis"] == "target_start" and q["collinearity"]["kendall_tau"] == -1.0
        from funsuite_bgc_np.consolidation.models import CuratedSyntenyPair

        assert [CuratedSyntenyPair.model_validate(p).target_start for p in q["pairs"]] == [3001, 1501, 11]

    def test_a_table_row_without_positions_or_with_some_missing_keeps_the_order_only_pairs(self):
        base = {"accession": ENTRY, "proteins": [f"{ENTRY}:r1", f"{ENTRY}:r2"]}
        assert mes.entry_genes_from_index({ENTRY: base})[ENTRY].positions == {}  # a table of before T625
        partial = {**base, "position_basis": "kcb_data", "protein_positions": [{"id": f"{ENTRY}:r1", "start": 1, "end": 9, "strand": 1, "order": 1}]}
        genes = mes.entry_genes_from_index({ENTRY: partial})[ENTRY]
        assert genes.positions == {} and genes.order == {f"{ENTRY}:r1": 1, f"{ENTRY}:r2": 2}
