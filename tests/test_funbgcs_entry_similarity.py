"""BGC Annotate: a BGC's similarity to the entries of FunBGCs from the ``ref_hit`` rows ``reference_homology`` already writes, one to one, for each BGC or
part of a split BGC, and FunBGCs' place in the BGC's analogue (T598, curated pack 2026-10-30, board decision 68; ``docs/bgc_annotate.md`` §17 item 14).

Four layers. The pure functions of :mod:`funsuite_bgc_np.bgc_annotate.funbgcs_entry_similarity` run on synthetic ``ref_hit`` rows and synthetic FunBGCs entries (a 4-gene
entry matched by 3 BGC genes, one of which hits two reference genes; an entry of two pathways cut between two parts of a split BGC; an FPROT entry; a table that does not know a
protein). The analogue chooses among three sources. The runner path runs ``reference_homology`` over the real DIAMOND tables of ``tests/fixtures/annotation/reference_homology/``
and a synthetic curated table (``tests/curated_funbgcs_testkit.py``), and the **real data of Af293 chromosome 6** (``tests/fixtures/funbgcs_entry/``: DIAMOND's own FunBGCs rows for the
BGC proteins of the NC_007199.1 run of 2026-10-29 and the entries of the curated FunBGCs table they hit, positions and all) gives the card's acceptance numbers.
"""

from __future__ import annotations

import csv
import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import funbgcs_entry_similarity as fes
from funsuite_bgc_np.bgc_annotate import load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import mibig_entry_similarity as mes
from funsuite_bgc_np.bgc_annotate.annotator import BgcInput
from funsuite_bgc_np.bgc_annotate.refhits import ReferenceHomology
from funsuite_bgc_np.consolidation.models import (
    MIBIG_ANALOGUE_SOURCES,
    AnnotationEvidence,
    BgcAnnotationSummary,
    CuratedCollinearity,
    CuratedSyntenyPair,
    MibigAnalogue,
    bgc_annotation_export_facts,
)
from funsuite_bgc_np.curated_bgc import (
    POSITION_GENBANK,
    POSITION_PROTEINS_CSV_ORDER,
    CuratedBgcNotInstalled,
    FunbgcsCluster,
    FunbgcsGene,
)
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

# the real-data tree and the fixture search of the reference_homology tests
from test_annotation_refhits import FixtureSearch, _tree

RELEASE = "2026-10-02+654b43f"
FIXTURES = Path(__file__).parent / "fixtures" / "funbgcs_entry"


@pytest.fixture
def fixture_search(monkeypatch: pytest.MonkeyPatch):
    """``reference_homology`` answers a search with the real DIAMOND tables of the fixture (no DIAMOND runs); ``calls`` counts the searches."""
    FixtureSearch.calls = []
    monkeypatch.setattr(ReferenceHomology, "search_class", FixtureSearch)
    return FixtureSearch


# ---------------------------------------------------------------------------------------------------------------------
# Synthetic entries, rows and BGCs


def _gene(entry: str, order: int, *, positions: bool = True, searchable: bool = True, name: str | None = None) -> FunbgcsGene:
    """The ``order``-th gene of ``entry``: ``PROT<entry digits><order>``; 1,000 bp apart on the strand the order alternates, or with no position (``proteins_csv_order``)."""
    prot = f"PROT{entry[4:]}{order:02d}"
    start = 1 + (order - 1) * 1000
    return FunbgcsGene(
        order=order,
        prot_id=prot,
        name=name or f"protein {entry} {order}",
        position_basis=POSITION_GENBANK if positions else POSITION_PROTEINS_CSV_ORDER,
        gene=f"g{order}" if positions else None,
        ncbi_protein_id=f"XP_{order:06d}.1" if positions else None,
        start=start if positions else None,
        end=start + 899 if positions else None,
        strand=(1 if order % 2 else -1) if positions else None,
        sequence_key=f"key-{prot}" if searchable else None,
    )


def _cluster(entry: str, genes: int, *, positions: bool = True, unsearchable: tuple[int, ...] = (), metabolite: str | None = "testoxin") -> FunbgcsCluster:
    return FunbgcsCluster(
        fbgc_id=entry,
        organism="Aspergillus testus",
        metabolite=metabolite,
        position_basis=POSITION_GENBANK if positions else POSITION_PROTEINS_CSV_ORDER,
        genes=tuple(_gene(entry, i, positions=positions, searchable=i not in unsearchable) for i in range(1, genes + 1)),
        taxid=1234 if positions else None,
        taxid_current=1234 if positions else None,
        pmid="11111111",
        doi="10.1/test",
        gene_count=genes,
    )


def _curated(*clusters: FunbgcsCluster) -> fes.CuratedFunbgcs:
    return fes.CuratedFunbgcs.of({cluster.fbgc_id: cluster for cluster in clusters})


def _prot(entry: str, order: int) -> str:
    return f"PROT{entry[4:]}{order:02d}"


def _row(tag: str, entry: str, order: int, *, identity: float = 0.6, q_coverage: float = 0.9, score: float = 300.0, named_entry: str | None = None, reference: str | None = None) -> tuple[str, dict[str, Any]]:
    """A ``ref_hit`` row of the ``funbgcs`` database on the gene ``tag`` (the fields of ``annotator.ROW_FIELDS``), keyed by that gene's sequence key."""
    prot = reference or _prot(entry, order)
    return f"key-{tag}", {
        "feature_type": "ref_hit",
        "db_name": "funbgcs",
        "db_version": RELEASE,
        "method": "upstream:diamond@2.2.8",
        "feature_id": f"funbgcs:{prot}",
        "identity": identity,
        "q_coverage": q_coverage,
        "t_coverage": 0.9,
        "score": score,
        "qualifiers": {
            "reference_id": prot,
            "name": f"hit {prot}",
            "organism": "Aspergillus testus",
            "source_details": {"funbgcs_entry": named_entry or entry, "metabolite": "testoxin"},
        },
    }


def _rows(pairs: list[tuple[str, str, int]], **kwargs: Any) -> dict[str, list[dict[str, Any]]]:
    """The ``ref_hit`` rows of ``(gene, entry, order)`` pairs by sequence key."""
    out: dict[str, list[dict[str, Any]]] = {}
    for tag, entry, order in pairs:
        key, row = _row(tag, entry, order, **kwargs)
        out.setdefault(key, []).append(row)
    return out


def _merge(*tables: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for table in tables:
        for key, rows in table.items():
            out.setdefault(key, []).extend(rows)
    return out


_WHOLE = "whole"


def _bgc(
    genes: int = 10,
    *,
    core: tuple[str, ...] = ("g1",),
    extent: tuple[str, ...] | None | str = _WHOLE,
    bgc_id: str = "BGC_001",
    funbgcex: dict[str, Any] | None = None,
    first: int = 1,
) -> BgcInput:
    """A BGC of ``genes`` genes ``g<first>`` ...: 500 bp apart on the scaffold, its core extent all of them unless a test says otherwise (``extent=None``: the report records none)."""
    tags = tuple(f"g{i}" for i in range(first, first + genes))
    coordinates = {tag: (1 + 500 * index, 400 + 500 * index, 1 if index % 2 == 0 else -1) for index, tag in enumerate(tags)}
    return BgcInput(
        bgc_id,
        "chr1",
        1,
        10_000,
        tags,
        core_locus_tags=core,
        core_extent_locus_tags=tags if extent == _WHOLE else extent,
        gene_coordinates=coordinates,
        funbgcex_similar_bgc=funbgcex,
    )


def _tag_to_key(first: int = 1, genes: int = 10) -> dict[str, str]:
    return {f"g{i}": f"key-g{i}" for i in range(first, first + genes)}


def _derive(bgcs: list[BgcInput], rows: dict[str, list[dict[str, Any]]], curated: fes.CuratedFunbgcs, rule: fes.FunbgcsRule | None = None):
    proteins = {f"key-{tag}": _Protein((tag,)) for bgc in bgcs for tag in bgc.locus_tags}
    return fes.derive_rows(bgcs, proteins, rows, curated, rule or RULE)


class _Protein:
    """The one field of a ``ProteinInput`` that ``derive_rows`` reads: the locus tags of the gene."""

    def __init__(self, locus_tags: tuple[str, ...]) -> None:
        self.locus_tags = locus_tags


def _only(rows: list[dict[str, Any]]) -> dict[str, Any]:
    assert len(rows) == 1
    return rows[0]["qualifiers"]


RULE = fes.FunbgcsRule.from_defaults()
ENVELOPE_RULE = dataclasses.replace(RULE, coverage_basis="envelope")


class TestTheRule:
    def test_the_numbers_are_the_cards_and_the_label_rule_is_t479s(self):
        assert (RULE.min_identity, RULE.min_query_coverage, RULE.coverage_basis, RULE.min_matched_genes) == (0.30, 0.25, "core", 2)
        record = RULE.as_record()
        assert record["method"] == "funsuite-heuristic:funbgcs-entry-coverage"
        assert record["label_rule"]["mibig_label_min_ref_genes"] == 3 and record["label_rule"]["mibig_label_min_similarity_one_to_one"] == 0.50
        assert record["funbgcs_entry_min_matched_genes"] == 2 and record["funbgcs_entry_query_coverage_basis"] == "core"
        # the FunBGCs side reads the label rule of the MIBiG side: one rule, two sources
        assert RULE.label == mes.EntryRule.from_defaults().label

    def test_the_two_sides_have_numbers_of_their_own(self, monkeypatch):
        """A change of the FunBGCs identity moves the FunBGCs rule alone (T441 and T600 calibrate each source apart)."""
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "funbgcs_entry_min_identity", 0.55)
        assert fes.FunbgcsRule.from_defaults().min_identity == 0.55 and mes.EntryRule.from_defaults().min_identity == 0.30

    def test_a_bad_number_is_refused(self, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "funbgcs_entry_query_coverage_basis", "everything")
        with pytest.raises(ValueError, match="funbgcs_entry_query_coverage_basis"):
            fes.FunbgcsRule.from_defaults()
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "funbgcs_entry_query_coverage_basis", "core")
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "funbgcs_entry_min_matched_genes", 0)
        with pytest.raises(ValueError, match="funbgcs_entry_min_matched_genes"):
            fes.FunbgcsRule.from_defaults()

    def test_the_search_limits_are_the_searchs_and_are_recorded(self):
        _, summary = _derive([_bgc()], {}, _curated(_cluster("FBGC00001", 4)))
        assert summary["search_limits"]["max_target_seqs"] == 25 and summary["search_limits"]["query_cover_percent"] == 50.0


class TestTheCuratedTable:
    def test_a_protein_in_two_entries_is_a_broken_table(self):
        a, b = _cluster("FBGC00001", 2), _cluster("FBGC00002", 2)
        clash = dataclasses.replace(b, genes=(dataclasses.replace(b.genes[0], prot_id=a.genes[0].prot_id), b.genes[1]))
        with pytest.raises(fes.FunbgcsTablesInconsistent, match="PROT0000101"):
            _curated(a, clash)

    def test_the_gene_count_of_an_entry_is_the_denominator(self):
        curated = _curated(_cluster("FBGC00001", 4))
        assert curated.gene_count("FBGC00001") == 4 and curated.gene_count("FBGC00009") is None


class TestThePairs:
    def curated(self) -> fes.CuratedFunbgcs:
        return _curated(_cluster("FBGC00001", 4))

    def test_a_pair_needs_the_identity_and_the_query_coverage_of_the_rule(self):
        rows = _merge(
            _rows([("g1", "FBGC00001", 1)], identity=0.30),
            _rows([("g2", "FBGC00001", 2)], identity=0.29),  # under the identity floor
            _rows([("g3", "FBGC00001", 3)], q_coverage=0.24),  # under the query coverage
        )
        pairs, fprot = fes.entry_pairs(_bgc(), _tag_to_key(), rows, self.curated(), RULE)
        assert sorted(pairs["FBGC00001"]) == [("g1", "PROT0000101")] and fprot == 0

    def test_a_gene_that_names_a_reference_twice_keeps_the_best_bit_score(self):
        rows = _merge(_rows([("g1", "FBGC00001", 1)], score=100.0, identity=0.5), _rows([("g1", "FBGC00001", 1)], score=250.0, identity=0.9))
        (pair,) = fes.entry_pairs(_bgc(), _tag_to_key(), rows, self.curated(), RULE)[0]["FBGC00001"].values()
        assert (pair["bitscore"], pair["identity"]) == (250.0, 0.9)

    def test_only_the_genes_of_the_bgc_are_read(self):
        rows = _rows([("g1", "FBGC00001", 1), ("g20", "FBGC00001", 2)])
        pairs, _ = fes.entry_pairs(_bgc(genes=5), _tag_to_key(), rows, self.curated(), RULE)
        assert sorted(pairs["FBGC00001"]) == [("g1", "PROT0000101")]

    def test_a_hit_to_an_fprot_entry_makes_no_pair_and_is_counted(self):
        rows = _merge(_rows([("g1", "FBGC00001", 1)]), _rows([("g2", "FPROT00007", 1)], reference="PROT009999", named_entry="FPROT00007"))
        pairs, fprot = fes.entry_pairs(_bgc(), _tag_to_key(), rows, self.curated(), RULE)
        assert list(pairs) == ["FBGC00001"] and fprot == 1

    def test_a_protein_the_table_does_not_hold_is_an_error_that_names_the_setup_command(self):
        rows = _rows([("g1", "FBGC00001", 1)], reference="PROT777777", named_entry="FBGC00001")
        with pytest.raises(fes.FunbgcsTablesInconsistent, match=r"funsuite setup --tools curated_bgc") as excinfo:
            fes.entry_pairs(_bgc(), _tag_to_key(), rows, self.curated(), RULE)
        assert "PROT777777" in str(excinfo.value) and "does not hold it" in str(excinfo.value)

    def test_a_protein_the_table_holds_in_another_entry_is_an_error_too(self):
        curated = _curated(_cluster("FBGC00001", 4), _cluster("FBGC00002", 2))
        rows = _rows([("g1", "FBGC00001", 1)], reference=_prot("FBGC00002", 1), named_entry="FBGC00001")
        with pytest.raises(fes.FunbgcsTablesInconsistent, match="holds it in FBGC00002"):
            fes.entry_pairs(_bgc(), _tag_to_key(), rows, curated, RULE)


class TestTheSimilarity:
    def test_one_to_one_over_the_genes_of_the_entry(self):
        """4 reference genes; g1 and g2 pair with the first, g3 with the second and third: the any-hit count is 3 of 4, the one-to-one 3 of 4 (g1/g2 share one reference gene)."""
        curated = _curated(_cluster("FBGC00001", 4))
        rows = _rows([("g1", "FBGC00001", 1), ("g2", "FBGC00001", 1), ("g3", "FBGC00001", 2), ("g3", "FBGC00001", 3)])
        q = _only(fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE))
        assert (q["ref_genes_total"], q["ref_genes_hit"], q["ref_genes_matched"], q["similarity_one_to_one"]) == (4, 3, 2, 50)
        assert q["overcount"] == 25 and q["pairs_considered"] == 4 and len(q["pairs"]) == 2

    def test_a_gene_of_the_bgc_hitting_two_reference_genes_counts_once(self):
        curated = _curated(_cluster("FBGC00001", 4))
        rows = _rows([("g1", "FBGC00001", 1), ("g1", "FBGC00001", 2), ("g2", "FBGC00001", 3)])
        q = _only(fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE))
        assert (q["ref_genes_hit"], q["ref_genes_matched"], q["similarity_one_to_one"]) == (3, 2, 50)

    def test_the_rows_name_the_entry_its_release_and_its_method(self):
        curated = _curated(_cluster("FBGC00001", 4))
        rows = _rows([("g1", "FBGC00001", 1), ("g2", "FBGC00001", 2), ("g3", "FBGC00001", 3)])
        (row,) = fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE)
        assert (row["feature_type"], row["feature_id"], row["db_name"], row["db_version"], row["level_hint"]) == ("funbgcs_entry_similarity", "funbgcs:FBGC00001", "funbgcs", RELEASE, "E4")
        assert row["method"] == "funsuite-heuristic:funbgcs-entry-coverage" and row["score"] == 75.0 and row["score_kind"] == "funbgcs_entry_one_to_one_percent"
        assert row["evidence_class"] == "sequence_similarity" and row["feature_label"] == "testoxin (Aspergillus testus)"
        q = row["qualifiers"]
        assert (q["funbgcs_accession"], q["funbgcs_release"], q["funbgcs_release_status"], q["entry_taxid_genbank"], q["entry_pmid"], q["entry_doi"]) == ("FBGC00001", RELEASE, "final", 1234, "11111111", "10.1/test")
        assert q["derived_by"]["pairs"] == "upstream:diamond@2.2.8" and q["derived_by"]["coverage"] == "funsuite-heuristic:funbgcs-entry-coverage"
        assert q["entry_class"] is None and q["rank"] == 1

    def test_the_rows_validate_against_the_contract(self):
        curated = _curated(_cluster("FBGC00001", 4))
        rows = _rows([("g1", "FBGC00001", 1), ("g2", "FBGC00001", 2)])
        (row,) = fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE)
        evidence = AnnotationEvidence.create(annotator="reference_homology", bgc_id="BGC_001", bgc_ids=["BGC_001"], **row)
        assert evidence.feature_type == "funbgcs_entry_similarity" and evidence.evidence_class == "sequence_similarity"

    def test_the_vocabulary_names_the_feature_type_and_its_one_emitter(self):
        entry = vocabulary().feature_types["funbgcs_entry_similarity"]
        assert entry.scopes == ("bgc",) or set(entry.scopes) == {"bgc"}
        assert [(e.annotator, e.evidence_class) for e in entry.emitters] == [("reference_homology", "sequence_similarity")]

    def test_the_best_row_is_first_by_similarity_then_the_larger_entry_then_the_accession(self):
        curated = _curated(_cluster("FBGC00001", 4), _cluster("FBGC00002", 8), _cluster("FBGC00003", 8), _cluster("FBGC00004", 4))
        rows = _merge(
            _rows([("g1", "FBGC00001", 1), ("g2", "FBGC00001", 2)]),  # 2 of 4: 50
            _rows([("g1", "FBGC00002", 1), ("g2", "FBGC00002", 2), ("g3", "FBGC00002", 3), ("g4", "FBGC00002", 4)]),  # 4 of 8: 50, the larger entry
            _rows([("g1", "FBGC00003", 1), ("g2", "FBGC00003", 2), ("g3", "FBGC00003", 3), ("g4", "FBGC00003", 4)]),  # the same: the accession decides
            _rows([("g1", "FBGC00004", 1), ("g2", "FBGC00004", 2), ("g3", "FBGC00004", 3), ("g4", "FBGC00004", 4)]),  # 4 of 4: 100
        )
        found = fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE)
        assert [(r["qualifiers"]["funbgcs_accession"], r["qualifiers"]["rank"]) for r in found] == [("FBGC00004", 1), ("FBGC00002", 2), ("FBGC00003", 3), ("FBGC00001", 4)]


class TestTheFloorOnMatchedGenes:
    def test_an_entry_of_one_matched_gene_is_counted_and_no_row(self):
        curated = _curated(_cluster("FBGC00001", 4), _cluster("FBGC00002", 4))
        rows = _merge(_rows([("g1", "FBGC00001", 1)]), _rows([("g1", "FBGC00002", 1), ("g2", "FBGC00002", 2)]))
        found, left_out, _ = fes.entry_rows_with_left_out(_bgc(), _tag_to_key(), rows, curated, RULE)
        assert [r["qualifiers"]["funbgcs_accession"] for r in found] == ["FBGC00002"]
        assert left_out == [{"entry": "FBGC00001", "matched_genes": 1, "ref_genes_total": 4}]

    def test_the_summary_counts_what_the_floor_left_out_by_bgc(self):
        curated = _curated(_cluster("FBGC00001", 4), _cluster("FBGC00002", 4))
        bgcs = [_bgc(bgc_id="BGC_001"), _bgc(bgc_id="BGC_002")]
        rows = _merge(_rows([("g1", "FBGC00001", 1)]), _rows([("g1", "FBGC00002", 1), ("g2", "FBGC00002", 2)]))
        out, summary = _derive(bgcs, rows, curated)
        assert [len(out[b.bgc_id]) for b in bgcs] == [1, 1]  # both BGCs read the same genes
        floor = summary["floor"]
        assert floor["funbgcs_entry_min_matched_genes"] == 2 and summary["rule"]["funbgcs_entry_min_matched_genes"] == 2
        assert (floor["rows_left_out"], floor["rows_before_floor"], summary["rows"]) == (2, 4, 2)
        assert floor["rows_left_out_by_bgc"] == {"BGC_001": 1, "BGC_002": 1} and floor["bgcs_with_rows_left_out"] == 2
        assert (summary["entries_with_a_pair"], summary["entries_with_a_row"], floor["entries_left_out"]) == (2, 1, 1)
        assert fes.summary_floor_by_bgc(summary) == {"BGC_001": 1, "BGC_002": 1}

    def test_the_floor_is_the_rules_and_a_floor_of_one_keeps_every_row(self):
        curated = _curated(_cluster("FBGC00001", 4))
        rows = _rows([("g1", "FBGC00001", 1)])
        assert fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE) == []
        assert len(fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, dataclasses.replace(RULE, min_matched_genes=1))) == 1

    def test_the_count_is_read_from_the_summarys_floor(self):
        summary = {"derived": True, "floor": {"rows_left_out_by_bgc": {"BGC_A": 16, "BGC_B": 0, "BGC_C": 2}}}
        assert fes.summary_floor_by_bgc(summary) == {"BGC_A": 16, "BGC_C": 2}
        for nothing in (None, {}, {"derived": False, "reason": "benchmark"}, {"floor": None}, {"floor": {}}, {"floor": {"rows_left_out_by_bgc": []}}):
            assert fes.summary_floor_by_bgc(nothing) == {}
        assert fes.summary_derived(summary) is True and fes.summary_derived({"derived": False}) is False and fes.summary_derived(None) is False


class TestTheEligibility:
    """T479's rule with T479's numbers, over the entry's gene count of the curated table."""

    def test_a_reference_of_fewer_than_three_genes_may_not_name_the_bgc(self):
        curated = _curated(_cluster("FBGC00001", 2))
        rows = _rows([("g1", "FBGC00001", 1), ("g2", "FBGC00001", 2)])
        q = _only(fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE))
        assert q["similarity_one_to_one"] == 100 and q["label_eligible"] is False
        assert q["label_failed"] == ["reference_below_min_genes"] and q["label_reason"] == "weak_small_reference" and q["known_cluster"] == "weak_similarity"

    def test_three_of_four_genes_with_a_core_gene_may_name_the_bgc(self):
        curated = _curated(_cluster("FBGC00001", 4))
        rows = _rows([("g1", "FBGC00001", 1), ("g2", "FBGC00001", 2), ("g3", "FBGC00001", 3)])
        q = _only(fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE))
        assert (q["label_eligible"], q["label_reason"], q["known_cluster"], q["core_gene_hit"]) == (True, "eligible", "curated_match", True)
        assert q["core_genes_paired"] == ["g1"]

    def test_exactly_half_is_borderline(self):
        curated = _curated(_cluster("FBGC00001", 4))
        rows = _rows([("g1", "FBGC00001", 1), ("g2", "FBGC00001", 2)])
        q = _only(fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE))
        assert (q["similarity_one_to_one"], q["label_eligible"], q["label_reason"]) == (50, "borderline", "eligible_at_the_one_to_one_floor")

    def test_no_core_gene_among_the_paired_genes_is_refused(self):
        curated = _curated(_cluster("FBGC00001", 4))
        rows = _rows([("g5", "FBGC00001", 1), ("g6", "FBGC00001", 2), ("g7", "FBGC00001", 3)])
        q = _only(fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE))
        assert q["label_eligible"] is False and "core_gene_not_hit" in q["label_failed"]

    def test_the_query_coverage_is_read_over_the_core_extent_not_the_envelope(self):
        """3 genes paired in a BGC of 20 genes: 15 % of the envelope (under the 0.20 floor), all of a core extent of 4 genes (T503)."""
        curated = _curated(_cluster("FBGC00001", 4))
        rows = _rows([("g1", "FBGC00001", 1), ("g2", "FBGC00001", 2), ("g3", "FBGC00001", 3)])
        bgc = _bgc(genes=20, extent=("g1", "g2", "g3", "g4"))
        core = _only(fes.entry_rows(bgc, _tag_to_key(genes=20), rows, curated, RULE))
        envelope = _only(fes.entry_rows(bgc, _tag_to_key(genes=20), rows, curated, ENVELOPE_RULE))
        assert (core["query_coverage_basis"], core["query_genes_in_bgc"], core["label_eligible"]) == ("core", 4, True)
        assert (envelope["query_coverage_basis"], envelope["query_genes_in_bgc"], envelope["label_eligible"]) == ("envelope", 20, False)
        assert "query_coverage_below_min" in envelope["label_failed"]

    def test_a_bgc_with_no_recorded_core_extent_cannot_be_judged_and_is_never_the_envelope(self):
        curated = _curated(_cluster("FBGC00001", 4))
        rows = _rows([("g1", "FBGC00001", 1), ("g2", "FBGC00001", 2), ("g3", "FBGC00001", 3)])
        q = _only(fes.entry_rows(_bgc(extent=None), _tag_to_key(), rows, curated, RULE))
        assert q["label_eligible"] is None and q["label_reason"] == "not_assessable" and "no core extent" in q["label_detail"] and q["known_cluster"] is None
        empty = _only(fes.entry_rows(_bgc(extent=()), _tag_to_key(), rows, curated, RULE))
        assert empty["label_eligible"] is None and "empty" in empty["label_detail"]

    def test_the_entry_class_is_not_known_so_no_ripp_exemption_applies(self):
        curated = _curated(_cluster("FBGC00001", 4))
        rows = _rows([("g5", "FBGC00001", 1), ("g6", "FBGC00001", 2), ("g7", "FBGC00001", 3)])
        q = _only(fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE))
        assert q["entry_class"] is None and q["label_flags"] == []
        _, summary = _derive([_bgc()], rows, curated)
        assert "no biosynthetic class" in summary["entry_class"]


class TestTheGenesTheEntryHasThatNoPairReaches:
    def test_the_unmatched_genes_are_listed_with_their_positions(self):
        curated = _curated(_cluster("FBGC00001", 4, unsearchable=(4,)))
        rows = _rows([("g1", "FBGC00001", 1), ("g2", "FBGC00001", 2)])
        q = _only(fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE))
        assert [(g["reference"], g["reference_order"], g["reference_start"], g["reference_end"], g["reference_strand"], g["searchable"]) for g in q["ref_genes_unmatched"]] == [
            ("PROT0000103", 3, 2001, 2900, 1, True),
            ("PROT0000104", 4, 3001, 3900, -1, False),
        ]
        assert q["ref_genes_not_searchable"] == 1 and q["ref_genes_total"] == 4  # a gene no search can match is still a gene of the entry

    def test_an_entry_of_two_pathways_cut_between_two_parts_lists_the_other_pathways_genes(self):
        """FBGC00287's shape (fumagillin and pseurotin in one entry): each part of the split BGC pairs its own pathway's genes, and each row lists the other's as unmatched."""
        curated = _curated(_cluster("FBGC00287", 8))
        part_a, part_b = _bgc(genes=4, bgc_id="BGC_044a", first=1), _bgc(genes=4, bgc_id="BGC_044b", first=5, core=("g5",))
        rows = _rows([(f"g{i}", "FBGC00287", i) for i in range(1, 9)])
        proteins = {f"key-g{i}": _Protein((f"g{i}",)) for i in range(1, 9)}
        out, summary = fes.derive_rows([part_a, part_b], proteins, rows, curated, RULE)
        qa, qb = _only(out["BGC_044a"]), _only(out["BGC_044b"])
        assert (qa["ref_genes_matched"], qb["ref_genes_matched"], qa["ref_genes_total"], qb["ref_genes_total"]) == (4, 4, 8, 8)
        assert [g["reference_order"] for g in qa["ref_genes_unmatched"]] == [5, 6, 7, 8] and [g["reference_order"] for g in qb["ref_genes_unmatched"]] == [1, 2, 3, 4]
        assert {p["source_locus"] for p in qa["pairs"]} == {"g1", "g2", "g3", "g4"} and qa["similarity_one_to_one"] == 50 and qa["label_eligible"] == "borderline"
        assert summary["rows"] == 2


class TestThePairsCarryPositionsForTheSyntenyCard:
    def test_each_pair_has_the_query_gene_its_place_and_coordinates_and_the_entrys_gene_and_positions(self):
        curated = _curated(_cluster("FBGC00001", 4))
        bgc = _bgc(genes=5, first=1)
        rows = _rows([("g2", "FBGC00001", 1), ("g4", "FBGC00001", 3)], identity=0.8, score=321.0)
        q = _only(fes.entry_rows(bgc, _tag_to_key(genes=5), rows, curated, dataclasses.replace(RULE, min_matched_genes=1)))
        assert q["pairs_schema"] == fes.PAIRS_SCHEMA
        first, second = q["pairs"]
        assert first == {
            "source_locus": "g2", "target_locus": "XP_000001.1", "target_name": "protein FBGC00001 1", "identity": 80.0, "target_start": 1, "target_end": 900,
            "target_strand": 1, "position_basis": "genbank", "target_order": 1, "target_gene": "g1", "target_id": "PROT0000101", "target_ncbi_protein_id": "XP_000001.1",
            "query_index": 2, "query_start": 501, "query_end": 900, "query_strand": -1, "q_coverage": 90.0, "t_coverage": 90.0, "bitscore": 321.0,
        }
        assert (second["source_locus"], second["query_index"], second["target_order"], second["target_start"], second["target_strand"]) == ("g4", 4, 3, 2001, 1)

    def test_an_entry_with_no_genbank_record_has_an_order_and_no_position(self):
        curated = _curated(_cluster("FBGC00805", 4, positions=False))
        rows = _rows([("g1", "FBGC00805", 1), ("g2", "FBGC00805", 2)])
        q = _only(fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE))
        assert q["entry_position_basis"] == POSITION_PROTEINS_CSV_ORDER and q["entry_taxid_genbank"] is None
        assert {(p["target_order"], p["target_start"], p["target_end"], p["target_strand"], p["position_basis"]) for p in q["pairs"]} == {
            (1, None, None, None, POSITION_PROTEINS_CSV_ORDER),
            (2, None, None, None, POSITION_PROTEINS_CSV_ORDER),
        }

    def test_an_order_only_entry_is_ordered_by_its_gene_order_and_says_so(self):
        """FBGC00801 onward have no GenBank record: the pairs carry the order and no position, and the collinearity reads the order."""
        curated = _curated(_cluster("FBGC00805", 4, positions=False))
        rows = _rows([("g1", "FBGC00805", 1), ("g2", "FBGC00805", 2), ("g3", "FBGC00805", 4)])
        q = _only(fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE))
        assert {p["position_basis"] for p in q["pairs"]} == {POSITION_PROTEINS_CSV_ORDER} and [p["target_order"] for p in q["pairs"]] == [1, 2, 4]
        assert q["collinearity"]["reference_order_basis"] == "target_order" and q["collinearity"]["kendall_tau"] == 1.0 and q["collinearity"]["pairs_positioned"] == 3

    def test_the_pair_names_the_gene_by_its_ncbi_id_else_its_prot_id_and_keeps_the_curated_name(self):
        curated = _curated(_cluster("FBGC00001", 4))
        rows = _rows([("g1", "FBGC00001", 1), ("g2", "FBGC00001", 2)])
        q = _only(fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE))
        first = q["pairs"][0]
        assert first["target_locus"] == first["target_ncbi_protein_id"] == "XP_000001.1" and first["target_id"] == "PROT0000101" and first["target_name"] == "protein FBGC00001 1"
        gene = next(iter(curated.clusters["FBGC00001"].genes))
        without_ncbi = dataclasses.replace(gene, ncbi_protein_id=None)
        record = fes.pair_record(_bgc(), "FBGC00001", "g1", {"reference": gene.prot_id, "reference_name": "x", "identity": 0.5, "q_coverage": 0.6, "t_coverage": 0.7, "bitscore": 1.0}, without_ncbi)
        assert record["target_locus"] == gene.prot_id and record["target_ncbi_protein_id"] is None and record["identity"] == 50.0 and record["q_coverage"] == 60.0

    def test_a_scope_with_no_coordinates_gives_no_query_positions_never_a_guess(self):
        curated = _curated(_cluster("FBGC00001", 4))
        bgc = dataclasses.replace(_bgc(), gene_coordinates={})
        rows = _rows([("g1", "FBGC00001", 1), ("g2", "FBGC00001", 2)])
        q = _only(fes.entry_rows(bgc, _tag_to_key(), rows, curated, RULE))
        assert {(p["query_start"], p["query_end"], p["query_strand"]) for p in q["pairs"]} == {(None, None, None)}
        assert [p["query_index"] for p in q["pairs"]] == [1, 2]


class TestFunbgcexsCallIsRecordedBesideTheRow:
    CALL = {"accession": "FBGC00058", "metabolite": "gliotoxin", "score": 98.8, "method": "upstream:funbgcex@1.0.1", "shared_with_other_parts_from": None}

    def test_the_call_is_on_every_row_and_says_whether_it_is_the_rows_entry(self):
        curated = _curated(_cluster("FBGC00058", 4), _cluster("FBGC00426", 4))
        rows = _merge(
            _rows([("g1", "FBGC00058", 1), ("g2", "FBGC00058", 2)]),
            _rows([("g1", "FBGC00426", 1), ("g2", "FBGC00426", 2), ("g3", "FBGC00426", 3)]),
        )
        found = fes.entry_rows(_bgc(funbgcex=self.CALL), _tag_to_key(), rows, curated, RULE)
        by_entry = {r["qualifiers"]["funbgcs_accession"]: r["qualifiers"] for r in found}
        assert by_entry["FBGC00058"]["funbgcex_call_is_this_entry"] is True and by_entry["FBGC00426"]["funbgcex_call_is_this_entry"] is False
        assert all(q["funbgcex_similar_bgc"] == self.CALL for q in by_entry.values())

    def test_a_bgc_with_no_call_records_none_never_false(self):
        curated = _curated(_cluster("FBGC00058", 4))
        rows = _rows([("g1", "FBGC00058", 1), ("g2", "FBGC00058", 2)])
        q = _only(fes.entry_rows(_bgc(), _tag_to_key(), rows, curated, RULE))
        assert q["funbgcex_similar_bgc"] is None and q["funbgcex_call_is_this_entry"] is None

    def test_the_summary_compares_the_two_for_every_bgc_and_says_why_an_entry_has_no_row(self):
        curated = _curated(_cluster("FBGC00058", 4), _cluster("FBGC00426", 4), _cluster("FBGC00814", 4))
        call_b = {**self.CALL, "shared_with_other_parts_from": "antismash:region_7"}
        bgcs = [
            _bgc(genes=4, bgc_id="BGC_A", first=1, funbgcex=self.CALL),  # FunBGCeX's entry is the best row
            _bgc(genes=4, bgc_id="BGC_B", first=5, funbgcex=call_b),  # the best row is another entry
            _bgc(genes=4, bgc_id="BGC_C", first=9, funbgcex={**self.CALL, "accession": "FBGC00814", "score": 5.1}),  # one matched gene: below the floor
            _bgc(genes=4, bgc_id="BGC_D", first=13),  # no call, no row
        ]
        rows = _merge(
            _rows([("g1", "FBGC00058", 1), ("g2", "FBGC00058", 2), ("g3", "FBGC00058", 3)]),
            _rows([("g5", "FBGC00426", 1), ("g6", "FBGC00426", 2), ("g7", "FBGC00426", 3)]),
            _rows([("g9", "FBGC00814", 1)]),
        )
        _, summary = _derive(bgcs, rows, curated)
        comparison = summary["funbgcex_comparison"]
        assert (comparison["bgcs_with_a_funbgcex_call"], comparison["bgcs_where_the_best_row_is_the_funbgcex_entry"], comparison["bgcs_where_the_best_row_is_another_entry"]) == (3, 1, 1)
        by_bgc = {item["bgc_id"]: item for item in comparison["bgcs"]}
        assert by_bgc["BGC_A"]["same_entry"] is True and by_bgc["BGC_A"]["funbgcex_entry_row"]["accession"] == "FBGC00058"
        assert by_bgc["BGC_B"]["same_entry"] is False and by_bgc["BGC_B"]["best_row"]["accession"] == "FBGC00426"
        assert by_bgc["BGC_B"]["funbgcex"]["shared_with_other_parts_from"] == "antismash:region_7"
        assert "no ref_hit pair of this BGC reaches the entry" in by_bgc["BGC_B"]["funbgcex_entry_row_missing"]
        assert by_bgc["BGC_C"]["best_row"] is None and "pairs 1 gene(s)" in by_bgc["BGC_C"]["funbgcex_entry_row_missing"]
        assert by_bgc["BGC_D"]["funbgcex"] is None and by_bgc["BGC_D"]["same_entry"] is None
        assert "not recomputed" in comparison["note"]


class TestTheSummary:
    def test_what_the_run_records(self):
        curated = _curated(_cluster("FBGC00001", 4))
        rows = _merge(
            _rows([("g1", "FBGC00001", 1), ("g2", "FBGC00001", 2), ("g3", "FBGC00001", 3)]),
            _rows([("g4", "FBGC00001", 1)], reference="PROT888888", named_entry="FPROT00001"),
        )
        _, summary = fes.derive_rows([_bgc()], {f"key-g{i}": _Protein((f"g{i}",)) for i in range(1, 11)}, rows, curated, RULE, provenance={"manifest": "manifest.json", "builder_version": "2"})
        assert summary["release"] == RELEASE or summary["release"] == "2026-10-02+654b43f"
        assert (summary["release_status"], summary["curated_entries"], summary["rows"], summary["bgcs_with_a_row"], summary["hits_to_fprot_entries"]) == ("final", 1, 1, 1, 1)
        assert summary["rows_by_eligibility"] == {"true": 1, "borderline": 0, "false": 0, "not_assessable": 0}
        assert summary["curated_tables"]["builder_version"] == "2" and summary["rule"]["method"] == "funsuite-heuristic:funbgcs-entry-coverage"
        assert "never an identification or a novelty claim" in summary["note"] and summary["taxon_scope"]

    def test_proteins_at_the_search_cap_are_counted(self):
        """A protein with as many FunBGCs hits as the search keeps per query may have lost a pair to an entry outside them: the summary says how many."""
        curated = _curated(_cluster("FBGC00001", 30))
        rows = _rows([("g1", "FBGC00001", i) for i in range(1, 26)] + [("g2", "FBGC00001", i) for i in range(1, 25)])
        _, summary = _derive([_bgc()], rows, curated)
        assert summary["proteins_at_the_target_cap"] == 1 and summary["search_limits"]["max_target_seqs"] == 25


# ---------------------------------------------------------------------------------------------------------------------
# The analogue: three sources


def _hit(kind: str, accession: str, *, eligible: Any = True, percent: int | None = 80, total: int | None = 10, release: str | None = None, bgc: str = "BGC_001") -> AnnotationEvidence:
    """A BGC-level row that offers a curated reference: a ``mibig_hit``, a ``mibig_entry_similarity`` or a ``funbgcs_entry_similarity``."""
    if kind == "mibig_hit":
        fields = dict(annotator="context_ingest", tool="funsuite", tool_version="0", method="funsuite-heuristic:test", feature_type="mibig_hit", feature_id=f"MIBiG:{accession}", feature_label=f"{accession} product", db_name="MIBiG", db_version=release or "4.0", evidence_class="imported_tool_output", level_hint="E4")
        qualifiers = {"accession": accession}
    elif kind == "mibig_entry_similarity":
        fields = dict(annotator="reference_homology", tool="funsuite", tool_version="0", method="funsuite-heuristic:mibig-entry-coverage", feature_type="mibig_entry_similarity", feature_id=f"mibig:{accession}", feature_label=f"{accession} product", db_name="mibig", db_version=release or "5.0rc1 (pre-release)", evidence_class="sequence_similarity", level_hint="E4")
        qualifiers = {"mibig_accession": accession}
    else:
        fields = dict(annotator="reference_homology", tool="funsuite", tool_version="0", method="funsuite-heuristic:funbgcs-entry-coverage", feature_type="funbgcs_entry_similarity", feature_id=f"funbgcs:{accession}", feature_label=f"{accession} product", db_name="funbgcs", db_version=release or RELEASE, evidence_class="sequence_similarity", level_hint="E4")
        qualifiers = {"funbgcs_accession": accession}
    qualifiers |= {"label_eligible": eligible, "similarity_one_to_one": percent, "ref_genes_total": total, "ref_genes_matched": None if percent is None or total is None else percent * total // 100}
    return AnnotationEvidence.create(bgc_id=bgc, bgc_ids=[bgc], qualifiers=qualifiers, **fields)


ALL_RAN = {"knownclusterblast": True, "reference_homology": True, "funbgcs_entry": True}


class TestTheAnalogueAcrossThreeSources:
    def test_the_sources_are_the_three_in_the_order_of_a_tie(self):
        assert MIBIG_ANALOGUE_SOURCES == ("knownclusterblast", "reference_homology", "funbgcs_entry")

    def test_a_funbgcs_entry_can_be_the_analogue_with_its_source_and_its_own_release(self):
        rows = [_hit("mibig_hit", "BGC0000001.3", percent=60, total=10), _hit("funbgcs_entry_similarity", "FBGC00189", percent=100, total=7)]
        result = mes.choose_analogue(rows, ALL_RAN)
        assert (result.status, result.known_cluster) == ("chosen", "curated_match")
        analogue = result.analogue
        assert (analogue.accession, analogue.source, analogue.release, analogue.release_status) == ("FBGC00189", "funbgcs_entry", RELEASE, "final")
        assert [(a.accession, a.source) for a in result.alternatives] == [("BGC0000001.3", "knownclusterblast")]
        assert result.judged == {"knownclusterblast": 1, "reference_homology": 0, "funbgcs_entry": 1} and result.eligible == result.judged
        assert result.sources == ALL_RAN

    def test_a_tie_goes_to_knownclusterblast_then_the_mibig_entries_then_funbgcs_whatever_the_order_of_the_rows(self):
        rows = [
            _hit("funbgcs_entry_similarity", "FBGC00001", percent=100, total=12),
            _hit("mibig_entry_similarity", "BGC0000002", percent=100, total=12),
            _hit("mibig_hit", "BGC0000003.1", percent=100, total=12),
        ]
        for ordering in (rows, rows[::-1], [rows[1], rows[2], rows[0]]):
            result = mes.choose_analogue(ordering, ALL_RAN)
            assert [result.analogue.source, *[a.source for a in result.alternatives]] == ["knownclusterblast", "reference_homology", "funbgcs_entry"]

    def test_the_larger_reference_wins_a_tie_of_similarity_before_the_source_does(self):
        rows = [_hit("mibig_hit", "BGC0000003.1", percent=100, total=7), _hit("funbgcs_entry_similarity", "FBGC00287", percent=100, total=21)]
        assert mes.choose_analogue(rows, ALL_RAN).analogue.accession == "FBGC00287"

    def test_a_funbgcs_row_that_may_not_name_the_bgc_is_judged_and_never_chosen(self):
        rows = [_hit("funbgcs_entry_similarity", "FBGC00426", eligible=False, percent=100, total=2)]
        result = mes.choose_analogue(rows, ALL_RAN)
        assert (result.status, result.analogue, result.known_cluster) == ("none_eligible", None, "weak_similarity")
        assert result.judged["funbgcs_entry"] == 1 and result.eligible["funbgcs_entry"] == 0

    def test_funbgcs_entries_below_the_floor_count_as_hits_judged(self):
        below = {"knownclusterblast": 0, "reference_homology": 0, "funbgcs_entry": 4}
        result = mes.choose_analogue([], ALL_RAN, below)
        assert (result.status, result.known_cluster, result.judged_below_floor) == ("none_eligible", "weak_similarity", below)
        assert mes.choose_analogue([], ALL_RAN, {**below, "funbgcs_entry": 0}).known_cluster is None

    def test_a_run_where_funbgcs_did_not_run_says_so_and_the_other_sources_stand(self):
        result = mes.choose_analogue([_hit("mibig_hit", "BGC0000001.3")], {"knownclusterblast": True, "reference_homology": True, "funbgcs_entry": False})
        assert result.sources["funbgcs_entry"] is False and result.status == "chosen"
        none = mes.choose_analogue([], {"knownclusterblast": False, "reference_homology": False, "funbgcs_entry": True})
        assert none.status == "none_eligible" and none.known_cluster is None  # a source ran, and judged nothing
        assert mes.choose_analogue([], dict.fromkeys(ALL_RAN, False)).status == "not_assessed"

    def test_the_rule_says_funbgcs_is_a_source(self):
        result = mes.choose_analogue([], ALL_RAN)
        assert "funbgcs_entry_similarity" in result.rule and "funbgcs_entry_min_matched_genes" in result.rule

    def test_the_exports_name_the_source_and_its_release(self):
        analogue = mes.choose_analogue([_hit("funbgcs_entry_similarity", "FBGC00189", percent=100, total=7)], ALL_RAN)
        base = {
            "bgc_id": "BGC_001", "locus_tags": ["g1"], "role_counts": {role: 0 for role in vocabulary().roles} | {"unknown": 1},
            "level_counts": {level: 0 for level in vocabulary().levels} | {"E5": 1}, "unknown_fraction": 1.0, "method": "funsuite-heuristic:annotation-reconcile",
        }
        facts = bgc_annotation_export_facts(BgcAnnotationSummary(**base, mibig_analogue=analogue))
        assert facts["annotation_mibig_analogue"] == "FBGC00189" and facts["annotation_mibig_analogue_source"] == "funbgcs_entry"
        assert facts["annotation_mibig_analogue_release"] == RELEASE and facts["annotation_mibig_analogue_similarity"] == "100"


class TestAReportWrittenBeforeFunbgcsLoadsUnchanged:
    def legacy(self) -> dict[str, Any]:
        record = mes.choose_analogue([_hit("mibig_hit", "BGC0000001.3")], ALL_RAN).model_dump()
        for name in ("sources", "judged", "eligible"):
            record[name].pop("funbgcs_entry")
        record["judged_below_floor"] = {"knownclusterblast": 0, "reference_homology": 3}
        return record

    def test_a_two_source_analogue_loads_and_keeps_its_two_sources(self):
        loaded = MibigAnalogue.model_validate(self.legacy())
        assert set(loaded.sources) == {"knownclusterblast", "reference_homology"} and loaded.status == "chosen" and loaded.known_cluster == "curated_match"
        assert loaded.model_dump()["judged"] == {"knownclusterblast": 1, "reference_homology": 0}  # written back as it was read: nothing is made up for FunBGCs

    def test_a_two_source_analogue_with_nothing_eligible_still_reads_its_below_floor_count(self):
        record = mes.choose_analogue([], {"knownclusterblast": False, "reference_homology": True}, {"reference_homology": 3}).model_dump()
        for name in ("sources", "judged", "eligible", "judged_below_floor"):
            record[name].pop("funbgcs_entry")
        loaded = MibigAnalogue.model_validate(record)
        assert loaded.known_cluster == "weak_similarity" and loaded.judged_below_floor == {"knownclusterblast": 0, "reference_homology": 3}

    def test_a_record_with_a_mixture_of_shapes_or_an_unknown_source_is_refused(self):
        record = self.legacy()
        for change in (
            {"sources": {"knownclusterblast": True, "reference_homology": True, "funbgcs_entry": True}},  # three sources beside two-source counts
            {"judged": {"knownclusterblast": 1}},
            {"eligible": {"knownclusterblast": 1, "reference_homology": 0, "somewhere_else": 0}},
            {"judged_below_floor": {"knownclusterblast": 0, "reference_homology": 0, "funbgcs_entry": 0}},
        ):
            with pytest.raises(ValueError):
                MibigAnalogue.model_validate({**record, **change})

    def test_a_summary_written_before_funbgcs_exports_its_analogue_as_it_always_did(self):
        base = {
            "bgc_id": "BGC_001", "locus_tags": ["g1"], "role_counts": {role: 0 for role in vocabulary().roles} | {"unknown": 1},
            "level_counts": {level: 0 for level in vocabulary().levels} | {"E5": 1}, "unknown_fraction": 1.0, "method": "funsuite-heuristic:annotation-reconcile",
        }
        facts = bgc_annotation_export_facts(BgcAnnotationSummary(**base, mibig_analogue=MibigAnalogue.model_validate(self.legacy())))
        assert facts["annotation_mibig_analogue"] == "BGC0000001.3" and facts["annotation_mibig_analogue_source"] == "knownclusterblast"


# ---------------------------------------------------------------------------------------------------------------------
# The runner: rows made from the real DIAMOND tables of the reference_homology fixture


def _bgc_table(sample: Path, feature_type: str | None = "funbgcs_entry_similarity") -> list[dict[str, Any]]:
    path = sample / step_reports.bgc_annotate_evidence_table("reference_homology").with_suffix(".bgc.tsv")
    with open(path, encoding="utf-8", newline="") as handle:
        rows = [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]
    return [row for row in rows if feature_type is None or row["feature_type"] == feature_type]


def _run(sample: Path, **kwargs: Any):
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [ReferenceHomology()], cpus=2, **kwargs)


def _mark_core_and_extent(sample: Path) -> None:
    """Every gene of each BGC is a core gene and its core extent, so the label rule reads the same ratios as on the envelope."""
    path = sample / step_reports.BGC_MINING_REPORT
    report = json.loads(path.read_text(encoding="utf-8"))
    for bgc in report["bgcs"]:
        genes = bgc["genes"]
        for gene in genes:
            gene["is_core"] = True
        if genes:
            bgc["core"] = {
                "method": "funsuite-heuristic:core-extent", "rule_version": "1:k2g2b1", "status": "defined",
                "start": min(g["start"] for g in genes), "end": max(g["end"] for g in genes), "gene_count": len(genes),
                "runs": [{"start": min(g["start"] for g in genes), "end": max(g["end"] for g in genes), "genes": [g["locus_tag"] for g in genes]}],
            }
    path.write_text(json.dumps(report), encoding="utf-8")


class TestTheRunner:
    def test_the_scope_carries_the_coordinates_and_funbgcexs_call(self, tmp_path):
        sample = _tree(tmp_path)
        path = sample / step_reports.BGC_MINING_REPORT
        report = json.loads(path.read_text(encoding="utf-8"))
        report["bgcs"][0]["funbgcs_similar_bgc"] = {"accession": "FBGC00001", "description": "pyripyropene A", "similarity": 99.9, "method": "upstream:funbgcex@1.0.1"}
        report["bgcs"][0]["metadata"] = {**report["bgcs"][0].get("metadata", {}), "funbgcs_similar_bgc_from": "funbgcex:BGC8"}
        path.write_text(json.dumps(report), encoding="utf-8")
        scope = load_scope(path)
        first, second = scope.bgcs[0], scope.bgcs[1]
        assert first.funbgcex_similar_bgc == {"accession": "FBGC00001", "metabolite": "pyripyropene A", "score": 99.9, "method": "upstream:funbgcex@1.0.1", "shared_with_other_parts_from": "funbgcex:BGC8"}
        assert second.funbgcex_similar_bgc is None  # a BGC FunBGCeX called nothing for: none, never a made-up call
        gene = report["bgcs"][0]["genes"][0]
        assert first.gene_coordinates[gene["locus_tag"]] == (gene["start"], gene["end"], gene["strand"])

    def test_rows_are_made_from_the_ref_hit_rows_of_the_run_with_no_new_search(self, tmp_path, fixture_search):
        sample = _tree(tmp_path)
        _mark_core_and_extent(sample)
        report = _run(sample)
        searched = list(fixture_search.calls)
        rows = _bgc_table(sample)
        assert rows and {row["feature_type"] for row in rows} == {"funbgcs_entry_similarity"}
        assert all(row["db_name"] == "funbgcs" and row["db_version"] == RELEASE and row["locus_tag"] == "" for row in rows)
        summary = report.metadata["annotator_summaries"]["reference_homology"]["funbgcs_entry_similarity"]
        assert summary["derived"] is True and summary["rows"] == len(rows) and summary["release"] == RELEASE
        assert summary["rule"]["funbgcs_entry_query_coverage_basis"] == "core" and summary["search_limits"]["max_target_seqs"] == 25
        assert summary["curated_tables"] == {"manifest": None}  # the test's synthetic table has no manifest: recorded as such, not invented
        for row in rows:  # every pair is a pair of the row's own BGC, with the entry's gene and place
            assert all(p["target_order"] and p["target_id"] and p["position_basis"] for p in row["qualifiers"]["pairs"])
            assert row["qualifiers"]["pairs_schema"] == fes.PAIRS_SCHEMA and row["qualifiers"]["collinearity"]["pairs"] == len(row["qualifiers"]["pairs"])
        # a second run reads every protein from the cache and makes the same BGC rows again (never cached, never stale)
        again = _run(sample)
        assert fixture_search.calls == searched and again.metadata["annotator_summaries"]["reference_homology"]["funbgcs_entry_similarity"]["rows"] == len(rows)
        assert _bgc_table(sample) == rows

    def test_a_new_rule_or_a_new_table_changes_the_rows_without_a_new_search(self, tmp_path, fixture_search, monkeypatch, synthetic_curated_bgc_dir):
        sample = _tree(tmp_path)
        _mark_core_and_extent(sample)
        _run(sample)
        before = _bgc_table(sample)
        searched = list(fixture_search.calls)
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "funbgcs_entry_min_identity", 0.20)  # lower than the default: pairs the default left out are pairs now
        _run(sample)
        after = _bgc_table(sample)
        assert fixture_search.calls == searched and len(after) > len(before) > 0
        assert any(p["identity"] < 30 for row in after for p in row["qualifiers"]["pairs"]) and all(p["identity"] >= 20 for row in after for p in row["qualifiers"]["pairs"])
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "funbgcs_entry_min_identity", 0.30)
        # a curated table that holds more genes of each entry changes the denominator of every row, again with no search
        from curated_funbgcs_testkit import clusters_from_refs, write_table

        bigger = {}
        for entry, cluster in clusters_from_refs().items():
            extra = tuple(_gene(entry, 40 + i) for i in range(1, 4))
            bigger[entry] = dataclasses.replace(cluster, genes=(*cluster.genes, *extra), gene_count=len(cluster.genes) + 3)
        monkeypatch.setenv("FUNSUITE_CURATED_BGC_DIR", str(write_table(tmp_path / "bigger", bigger)))
        _run(sample)
        grown = _bgc_table(sample)
        assert fixture_search.calls == searched and {r["feature_id"] for r in grown} == {r["feature_id"] for r in before}
        assert all(g["qualifiers"]["ref_genes_total"] == b["qualifiers"]["ref_genes_total"] + 3 for b, g in zip(before, grown, strict=True))

    def test_reconciliation_attaches_the_funbgcs_source_to_the_analogue(self, tmp_path, fixture_search):
        sample = _tree(tmp_path)
        _mark_core_and_extent(sample)
        report = _run(sample)
        analogue = {b.bgc_id: b.mibig_analogue for b in report.bgcs}["BGC_A"]
        assert analogue.sources == {"knownclusterblast": False, "reference_homology": True, "funbgcs_entry": True}
        assert analogue.judged["funbgcs_entry"] + (analogue.judged_below_floor or {})["funbgcs_entry"] > 0

    def test_the_run_log_says_what_it_made_and_how_it_compares_with_funbgcex(self, tmp_path, fixture_search):
        sample = _tree(tmp_path)
        lines: list[str] = []
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [ReferenceHomology()], cpus=2, log=lines.append)
        said = [line for line in lines if "funbgcs_entry_similarity row(s)" in line]
        assert len(said) == 1 and "left out below 2 matched genes" in said[0] and "BGC(s) with a FunBGCeX call" in said[0]

    def test_benchmark_mode_derives_no_funbgcs_rows(self, tmp_path, fixture_search, monkeypatch):
        monkeypatch.setattr(ReferenceHomology, "benchmark", True)
        sample = _tree(tmp_path)
        report = _run(sample)
        assert _bgc_table(sample, None) == []
        assert report.metadata["annotator_summaries"]["reference_homology"]["funbgcs_entry_similarity"]["derived"] is False
        assert all(b.mibig_analogue.sources["funbgcs_entry"] is False for b in report.bgcs)

    def test_the_funbgcs_hits_the_search_gave_are_untouched_by_the_derived_rows(self, tmp_path, fixture_search):
        """The ``ref_hit`` rows of the gene table are DIAMOND's, as before (the BGC rows are a function of them, never the other way round)."""
        sample = _tree(tmp_path)
        _run(sample)
        with open(sample / step_reports.bgc_annotate_evidence_table("reference_homology"), encoding="utf-8", newline="") as handle:
            genes = list(csv.DictReader(handle, delimiter="\t"))
        assert {r["feature_type"] for r in genes} == {"ref_hit"} and any(r["db_name"] == "funbgcs" for r in genes)


class TestAMissingOrWrongTableIsNeverSilent:
    def test_the_preflight_lists_the_tables_and_fails_naming_the_setup_command(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.setup_tools import ensure_tool_ready, required_tools_for_step

        assert "curated_bgc" in required_tools_for_step("bgc_annotate", annotators=["reference_homology"])
        monkeypatch.setenv("FUNSUITE_CURATED_BGC_DIR", str(tmp_path / "none"))
        with pytest.raises(RuntimeError, match=r"failed pre-flight verification[\s\S]*funsuite setup --tools curated_bgc"):
            ensure_tool_ready("curated_bgc", auto_download=False)

    def test_the_synthetic_table_of_the_unit_tier_is_no_installation(self):
        """It has no manifest, so the pre-flight does not mistake it for one (the tests that run the annotator read it through the loader, never through the health check)."""
        from funsuite_bgc_np.setup_tools import check_tool_health

        assert check_tool_health("curated_bgc")["ready"] is False

    def test_an_annotator_run_with_no_table_fails_naming_the_command_and_writes_no_rows(self, tmp_path, fixture_search, monkeypatch):
        monkeypatch.setenv("FUNSUITE_CURATED_BGC_DIR", str(tmp_path / "none"))
        sample = _tree(tmp_path / "tree")
        report = _run(sample)
        (run,) = [r for r in report.tool_runs if r.annotator == "reference_homology"]
        assert run.status == "failed" and "funsuite setup --tools curated_bgc" in run.reason and "could not be derived" in run.reason
        assert not (sample / step_reports.bgc_annotate_evidence_table("reference_homology")).exists()  # a failed annotator writes no table

    def test_a_table_that_does_not_belong_to_the_databases_fails_the_annotator_naming_the_setup_command(self, tmp_path, fixture_search, monkeypatch):
        from curated_funbgcs_testkit import clusters_from_refs, write_table

        # the first gene of every entry is gone from the table: every pair the fixture's hits make to one of them names a protein the table does not hold
        clusters = {entry: dataclasses.replace(cluster, genes=cluster.genes[1:]) for entry, cluster in clusters_from_refs().items()}
        monkeypatch.setenv("FUNSUITE_CURATED_BGC_DIR", str(write_table(tmp_path / "broken", clusters)))
        report = _run(_tree(tmp_path / "tree"))
        (run,) = [r for r in report.tool_runs if r.annotator == "reference_homology"]
        assert run.status == "failed" and "does not hold it" in run.reason and "funsuite setup --tools curated_bgc" in run.reason

    def test_the_loader_raises_the_readers_own_error_for_a_missing_file(self, tmp_path):
        with pytest.raises(CuratedBgcNotInstalled, match="funsuite setup --tools curated_bgc"):
            fes.load_curated_funbgcs(tmp_path)


def _observe(tmp_path: Path) -> dict[str, tuple[Any, Any, Any, Any]]:
    """What the fixture run says of each BGC's analogue on the FunBGCs side: ``known_cluster``, rows judged, entries judged below the floor, whether the source ran."""
    sample = _tree(tmp_path)
    _mark_core_and_extent(sample)
    report = _run(sample)
    return {
        b.bgc_id: (b.mibig_analogue.known_cluster, b.mibig_analogue.judged["funbgcs_entry"], (b.mibig_analogue.judged_below_floor or {}).get("funbgcs_entry"), b.mibig_analogue.sources["funbgcs_entry"])
        for b in report.bgcs
    }


class TestTheFunbgcsCountsReachTheAnalogue:
    """The MIBiG side is silenced (identity 2.0 passes no pair), so ``known_cluster`` is the FunBGCs side's alone. Each mutant drops the FunBGCs side somewhere on its way from
    ``derive_bgc_rows`` to the BGC's analogue; each changes what the run says of a BGC, so the observation is not the right one (as ``test_mibig_entry_similarity.py``'s
    ``TestTheBelowFloorCountMutants`` does for the MIBiG side)."""

    @pytest.fixture(autouse=True)
    def _funbgcs_only(self, monkeypatch):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "mibig_entry_min_identity", 2.0)

    def test_the_unmutated_run_judges_funbgcs_hits_and_counts_the_ones_below_the_floor(self, tmp_path, fixture_search):
        seen = _observe(tmp_path)
        assert all(v[3] is True for v in seen.values())
        assert {b: v[:3] for b, v in seen.items() if v[0] is not None} and all(v[0] == "weak_similarity" for v in seen.values() if v[0] is not None)
        assert sum((v[1] or 0) + (v[2] or 0) for v in seen.values()) > 0

    def test_a_runner_that_hands_reconciliation_no_funbgcs_counts(self, tmp_path, fixture_search, monkeypatch):
        from funsuite_bgc_np.bgc_annotate import runner

        right = _observe(tmp_path / "right")
        monkeypatch.setattr(runner, "funbgcs_floor_by_bgc", lambda summary: {})
        seen = _observe(tmp_path / "mutant")
        assert seen != right and all(v[2] == 0 for v in seen.values())

    def test_a_runner_that_says_the_source_did_not_run(self, tmp_path, fixture_search, monkeypatch):
        from funsuite_bgc_np.bgc_annotate import runner

        right = _observe(tmp_path / "right")
        monkeypatch.setattr(runner, "funbgcs_rows_derived", lambda summary: False)
        seen = _observe(tmp_path / "mutant")
        assert seen != right and all(v[3] is False for v in seen.values()) and all(v[3] is True for v in right.values())

    def test_a_reconciliation_that_ignores_the_counts(self, tmp_path, fixture_search, monkeypatch):
        from funsuite_bgc_np.bgc_annotate import reconcile

        right = _observe(tmp_path / "right")
        original = reconcile.choose_mibig_analogue
        monkeypatch.setattr(reconcile, "choose_mibig_analogue", lambda rows, ran, below=None: original(rows, ran, None))
        seen = _observe(tmp_path / "mutant")
        assert seen != right and all(v[2] is None for v in seen.values())

    def test_an_analogue_that_does_not_read_the_funbgcs_rows(self, tmp_path, fixture_search, monkeypatch):
        right = _observe(tmp_path / "right")
        real = mes._candidate
        monkeypatch.setattr(mes, "_candidate", lambda row: None if row.feature_type == "funbgcs_entry_similarity" else real(row))
        seen = _observe(tmp_path / "mutant")
        assert seen != right and all(v[1] == 0 for v in seen.values())

    def test_a_floor_that_leaves_out_without_counting(self, tmp_path, fixture_search, monkeypatch):
        right = _observe(tmp_path / "right")
        real = fes.entry_rows_with_left_out
        monkeypatch.setattr(fes, "entry_rows_with_left_out", lambda *args, **kwargs: (real(*args, **kwargs)[0], [], 0))
        seen = _observe(tmp_path / "mutant")
        assert seen != right and all(v[2] == 0 for v in seen.values())

    def test_a_summary_that_forgets_the_counts_by_bgc(self, tmp_path, fixture_search, monkeypatch):
        right = _observe(tmp_path / "right")
        real = fes.derive_rows

        def forgetful(*args, **kwargs):
            out, summary = real(*args, **kwargs)
            summary["floor"]["rows_left_out_by_bgc"] = {}
            return out, summary

        monkeypatch.setattr(fes, "derive_rows", forgetful)  # refhits calls it through this module
        seen = _observe(tmp_path / "mutant")
        assert seen != right and all(v[2] == 0 for v in seen.values())


# ---------------------------------------------------------------------------------------------------------------------
# The real data of Af293 chromosome 6 (the card's acceptance on NC_007199.1)


def _real_bgcs() -> tuple[list[BgcInput], dict[str, list[dict[str, Any]]], fes.CuratedFunbgcs, dict[str, _Protein]]:
    record = json.loads((FIXTURES / "nc_007199_1_inputs.json").read_text(encoding="utf-8"))
    bgcs = [
        BgcInput(
            b["bgc_id"], b["scaffold"], b["start"], b["end"], tuple(b["locus_tags"]),
            core_locus_tags=tuple(b["core_locus_tags"]),
            core_extent_locus_tags=None if b["core_extent_locus_tags"] is None else tuple(b["core_extent_locus_tags"]),
            gene_coordinates={tag: tuple(c) for tag, c in b["gene_coordinates"].items()},
            funbgcex_similar_bgc=b["funbgcex_similar_bgc"],
        )
        for b in record["bgcs"]
    ]
    clusters = {}
    with (FIXTURES / "funbgcs_clusters.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            cluster = FunbgcsCluster.from_dict(json.loads(line))
            clusters[cluster.fbgc_id] = cluster
    curated = fes.CuratedFunbgcs.of(clusters)
    rows: dict[str, list[dict[str, Any]]] = {}
    for tag, hits in record["hits"].items():
        for rank, hit in enumerate(hits, start=1):
            gene = curated.genes[hit["reference"]]
            rows.setdefault(f"key-{tag}", []).append(
                {
                    "feature_type": "ref_hit", "db_name": "funbgcs", "db_version": record["release"], "method": "upstream:diamond@2.2.8", "feature_id": f"funbgcs:{hit['reference']}",
                    "identity": hit["identity"], "q_coverage": hit["q_coverage"], "t_coverage": hit["t_coverage"], "score": hit["bitscore"],
                    "qualifiers": {"reference_id": hit["reference"], "name": gene.name, "rank": rank, "source_details": {"funbgcs_entry": curated.owner[hit["reference"]]}},
                }
            )
    proteins = {f"key-{tag}": _Protein((tag,)) for b in bgcs for tag in b.locus_tags}
    return bgcs, rows, curated, proteins


@pytest.fixture(scope="module")
def real():
    bgcs, rows, curated, proteins = _real_bgcs()
    out, summary = fes.derive_rows(bgcs, proteins, rows, curated, RULE)
    return {"bgcs": {b.bgc_id.split("_NC_")[0]: b for b in bgcs}, "out": {k.split("_NC_")[0]: v for k, v in out.items()}, "summary": summary}


def _best(real, bgc: str) -> dict[str, Any]:
    return real["out"][bgc][0]["qualifiers"]


def _entry(real, bgc: str, entry: str) -> dict[str, Any]:
    return next(r["qualifiers"] for r in real["out"][bgc] if r["qualifiers"]["funbgcs_accession"] == entry)


class TestAcceptanceOnNc007199:
    """Card T598, acceptance 1: BGC_007b's top FunBGCs row is FBGC00426, not FBGC00058; BGC_005 has no eligible row; the strong calls are reproduced with full detail."""

    def test_bgc_007b_the_terpene_part_of_the_gliotoxin_locus_gets_fbgc00426_not_the_gliotoxin_entry(self, real):
        call = real["bgcs"]["BGC_007b"].funbgcex_similar_bgc
        assert call["accession"] == "FBGC00058"  # FunBGCeX's call, inherited from the cluster that spans both parts
        best = _best(real, "BGC_007b")
        assert best["funbgcs_accession"] == "FBGC00426" and best["metabolite"] == "sesterfisheric acid"
        assert (best["ref_genes_matched"], best["ref_genes_total"], best["similarity_one_to_one"]) == (2, 2, 100)
        assert best["funbgcex_call_is_this_entry"] is False and best["funbgcex_similar_bgc"]["accession"] == "FBGC00058"
        assert all(r["qualifiers"]["funbgcs_accession"] != "FBGC00058" for r in real["out"]["BGC_007b"])  # no pair of the 6 terpene genes reaches the gliotoxin entry
        comparison = {c["bgc_id"].split("_NC_")[0]: c for c in real["summary"]["funbgcex_comparison"]["bgcs"]}["BGC_007b"]
        assert comparison["same_entry"] is False and comparison["funbgcex_entry_row"] is None
        mean_identity = sum(p["identity"] for p in best["pairs"]) / len(best["pairs"])
        assert round(mean_identity / 100, 2) == 0.81  # the card's 0.81 (identity is a percent in the pair schema)

    def test_the_two_gene_entry_is_a_row_and_no_label(self, real):
        best = _best(real, "BGC_007b")
        assert best["label_eligible"] is False and best["label_failed"] == ["reference_below_min_genes"] and best["known_cluster"] == "weak_similarity"

    def test_bgc_005_has_no_eligible_funbgcs_row_and_funbgcexs_entry_has_no_row(self, real):
        assert not any(r["qualifiers"]["label_eligible"] in (True, "borderline") for r in real["out"]["BGC_005"])
        comparison = {c["bgc_id"].split("_NC_")[0]: c for c in real["summary"]["funbgcex_comparison"]["bgcs"]}["BGC_005"]
        assert comparison["funbgcex"]["accession"] == "FBGC00814" and comparison["funbgcex"]["score"] == 5.1
        # the fixture keeps the entries that two or more genes of one BGC hit (build_fixture.py), and FBGC00814 is hit by one: the entry is not in it. The same BGC of the whole run
        # says "the one-to-one matching pairs 1 gene(s) of this BGC with the entry, below the floor" (the unit test of the comparison above holds that sentence)
        assert comparison["funbgcex_entry_row"] is None and comparison["funbgcex_entry_row_missing"]

    @pytest.mark.parametrize(
        ("bgc", "entry", "genes", "mean_identity"),
        [
            ("BGC_003", "FBGC00189", 7, 0.998),  # fumisoquin
            ("BGC_007a", "FBGC00058", 12, 0.988),  # gliotoxin
            ("BGC_008", "FBGC00343", 5, 0.993),  # fumiquinazoline
            ("BGC_009", "FBGC00001", 9, 0.999),  # pyripyropene A
        ],
    )
    def test_the_strong_calls_are_reproduced_with_the_genes_and_the_identity(self, real, bgc, entry, genes, mean_identity):
        q = _entry(real, bgc, entry)
        assert (q["ref_genes_matched"], q["ref_genes_total"], q["similarity_one_to_one"]) == (genes, genes, 100)
        assert q["label_eligible"] is True and q["known_cluster"] == "curated_match" and q["rank"] == 1 and q["funbgcex_call_is_this_entry"] is True
        assert round(sum(p["identity"] for p in q["pairs"]) / len(q["pairs"]) / 100, 3) == mean_identity
        assert q["ref_genes_unmatched"] == []

    @pytest.mark.parametrize(("bgc", "entry"), [("BGC_003", "FBGC00189"), ("BGC_007a", "FBGC00058"), ("BGC_008", "FBGC00343"), ("BGC_009", "FBGC00001")])
    def test_the_pairs_are_collinear_on_the_funbgcs_positions(self, real, bgc, entry):
        """The pairs carry both sides' places: Kendall's tau of the BGC's gene order against the entry's gene order is 1 in absolute value (the card's |tau| = 1.0)."""
        pairs = sorted(_entry(real, bgc, entry)["pairs"], key=lambda p: p["query_index"])
        order = [p["target_order"] for p in pairs]
        concordant = sum((b - a) > 0 for i, a in enumerate(order) for b in order[i + 1 :])
        discordant = sum((b - a) < 0 for i, a in enumerate(order) for b in order[i + 1 :])
        total = concordant + discordant
        assert total > 0 and abs(concordant - discordant) / total == 1.0
        assert all(p["target_start"] is not None and p["query_start"] is not None for p in pairs)  # both sides' positions are recorded

    @pytest.mark.parametrize(
        ("bgc", "entry", "genes"), [("BGC_003", "FBGC00189", 7), ("BGC_007a", "FBGC00058", 12), ("BGC_008", "FBGC00343", 5), ("BGC_009", "FBGC00001", 9)]
    )
    def test_the_collinearity_of_each_strong_match_is_one_block_with_abs_tau_one(self, real, bgc, entry, genes):
        """T599 acceptance 1 (FunBGCs side): BGC_007a's FBGC00058 has 12 pairs and |tau| = 1.0; the other three strong calls are as collinear."""
        q = _entry(real, bgc, entry)
        c = q["collinearity"]
        assert c["method"] == "funsuite-heuristic:curated-collinearity" and (c["pairs"], c["pairs_positioned"]) == (genes, genes)
        assert c["kendall_tau_abs"] == 1.0 and c["inversions"] == 0 and c["collinear_blocks"] == 1 and c["block_sizes"] == [genes] and c["reference_order_basis"] == "target_start"
        assert q["entry_position_basis"] == POSITION_GENBANK and {p["position_basis"] for p in q["pairs"]} == {POSITION_GENBANK}
        assert [p["query_index"] for p in q["pairs"]] == sorted(p["query_index"] for p in q["pairs"])  # the pairs are listed in the BGC's order
        for pair in q["pairs"]:
            CuratedSyntenyPair(**pair)
        CuratedCollinearity(**c)

    def test_a_match_of_two_genes_has_no_order_metric_and_says_so(self, real):
        q = _best(real, "BGC_007b")
        assert q["funbgcs_accession"] == "FBGC00426" and q["collinearity"]["pairs"] == 2 and q["collinearity"]["kendall_tau"] is None and "at least 3" in q["collinearity"]["reason"]

    def test_every_row_of_the_real_run_validates_against_the_schema(self, real):
        for rows in real["out"].values():
            for row in rows:
                q = row["qualifiers"]
                assert q["pairs_schema"] == "funsuite-curated-synteny-pair/1" and q["pairs_method"].startswith("upstream:diamond@")
                assert q["derived_by"]["collinearity"] == "funsuite-heuristic:curated-collinearity"
                for pair in q["pairs"]:
                    CuratedSyntenyPair(**pair)
                CuratedCollinearity(**q["collinearity"])
                assert q["collinearity"]["pairs"] == len(q["pairs"]) == q["ref_genes_matched"]

    def test_every_best_row_is_funbgcexs_entry_but_one(self, real):
        comparison = real["summary"]["funbgcex_comparison"]
        assert comparison["bgcs_with_a_funbgcex_call"] == 6
        assert (comparison["bgcs_where_the_best_row_is_the_funbgcex_entry"], comparison["bgcs_where_the_best_row_is_another_entry"]) == (4, 1)

    def test_the_summary_counts_the_run(self, real):
        summary = real["summary"]
        assert summary["bgcs_with_a_row"] == 5 and summary["curated_entries"] == 76
        assert summary["rows_by_eligibility"]["true"] == 11  # the entries of the card plus the paralogue entries that match at least half of their genes

    def test_the_rows_are_the_tables_and_validate(self, real):
        for bgc, rows in real["out"].items():
            for row in rows:
                AnnotationEvidence.create(annotator="reference_homology", bgc_id=f"{bgc}_NC_007199.1", bgc_ids=[f"{bgc}_NC_007199.1"], **row)

    def test_a_bgc_whose_only_analogue_was_weak_gets_the_fumisoquin_entry_as_its_curated_match(self, real):
        """BGC_003's KnownClusterBlast hit (imizoquin, 20 %) may not name it, and no MIBiG entry does; FBGC00189 does (7 of 7, collinear): the analogue moves."""
        rows = [
            AnnotationEvidence.create(annotator="reference_homology", bgc_id="BGC_003_NC_007199.1", bgc_ids=["BGC_003_NC_007199.1"], **row) for row in real["out"]["BGC_003"]
        ]
        result = mes.choose_analogue(rows, ALL_RAN)
        assert result.status == "chosen" and (result.analogue.accession, result.analogue.source, result.analogue.similarity_one_to_one) == ("FBGC00189", "funbgcs_entry", 100)
