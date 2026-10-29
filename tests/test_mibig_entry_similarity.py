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


def _rows(pairs: list[tuple[str, str]], **kwargs: Any) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for tag, reference in pairs:
        key, row = _ref_row(tag, reference, **kwargs)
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
        matched = [(p["locus_tag"], p["reference"]) for p in q["pairs"]]  # the rows record the matched pairs
        assert len(matched) == 3 and {tag for tag, _ in matched} == {"g1", "g2", "g3"}
        assert len({reference for _, reference in matched}) == 3  # no reference gene is used twice
        assert q["pairs_considered"] == 4
        assert q["label_eligible"] is True and q["label_reason"] == "eligible" and q["known_cluster"] == "curated_match"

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
        assert sorted(p["locus_tag"] for p in q["pairs"]) == ["g1", "g4"]  # the floors are inclusive

    def test_only_the_mibig_database_and_only_the_genes_of_the_bgc_count(self):
        rows = _merge(_rows([("g1", "r1")]), _rows([("g2", "r2")], db="swissprot_fungi"), _rows([("g99", "r3")]))
        q = _one(mes.entry_rows(_bgc(), _tag_to_key(), rows, {ENTRY: 4}, RULE))
        assert [p["locus_tag"] for p in q["pairs"]] == ["g1"]

    def test_a_bgc_without_a_pair_has_no_row_and_entries_are_ordered_by_similarity(self):
        assert mes.entry_rows(_bgc(), _tag_to_key(), {}, {ENTRY: 4}, RULE) == []
        rows = _merge(_rows([("g1", "r1")], entry="BGC9000002"), _rows([("g1", "r1"), ("g2", "r2"), ("g3", "r3")]))
        out = mes.entry_rows(_bgc(), _tag_to_key(), rows, {ENTRY: 4, "BGC9000002": 2}, RULE)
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
        below = self._judge([("g1", "r1")], 4, genes=4)  # 1 of 4 genes of the BGC is paired: the coverage floor is met, the similarity is 25 %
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
        q = _one(mes.entry_rows(_bgc(), _tag_to_key(), _rows([("g1", "r1")]), {}, RULE))
        assert q["ref_genes_total"] is None and q["similarity_one_to_one"] is None and q["label_eligible"] is None
        row = mes.entry_rows(_bgc(), _tag_to_key(), _rows([("g1", "r1")]), {}, RULE)[0]
        assert row["score"] is None and row["score_kind"] is None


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
        assert result.judged == {"knownclusterblast": 1, "reference_homology": 2} and result.eligible == result.judged
        assert result.method == "funsuite-heuristic:mibig-analogue"

    def test_a_tie_goes_to_knownclusterblast_a_final_release_before_the_pre_release(self):
        rows = [_hit_row("mibig_entry_similarity", "BGC0000009", percent=80, total=10), _hit_row("mibig_hit", "BGC0000001.3", percent=80, total=10)]
        analogue = mes.choose_analogue(rows, RAN).analogue
        assert (analogue.source, analogue.release, analogue.release_status) == ("knownclusterblast", "4.0", "final")

    def test_a_hit_that_may_not_name_the_bgc_is_judged_and_never_chosen(self):
        rows = [_hit_row("mibig_hit", "BGC0000001.3", eligible=False, percent=100, total=2), _hit_row("mibig_entry_similarity", "BGC0000002", eligible="borderline", percent=50, total=4)]
        result = mes.choose_analogue(rows, RAN)
        assert result.analogue.accession == "BGC0000002" and result.analogue.label_eligible == "borderline"
        assert result.judged == {"knownclusterblast": 1, "reference_homology": 1} and result.eligible == {"knownclusterblast": 0, "reference_homology": 1}
        assert result.alternatives == []

    def test_none_eligible_is_weak_similarity_and_says_which_sources_ran(self):
        result = mes.choose_analogue([_hit_row("mibig_hit", "BGC0000001.3", eligible=False)], RAN)
        assert (result.status, result.analogue, result.known_cluster) == ("none_eligible", None, "weak_similarity")
        nothing = mes.choose_analogue([], {"knownclusterblast": True, "reference_homology": False})
        assert (nothing.status, nothing.known_cluster, nothing.sources) == ("none_eligible", None, {"knownclusterblast": True, "reference_homology": False})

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


def _bgc_table(sample: Path) -> list[dict[str, Any]]:
    path = sample / step_reports.bgc_annotate_evidence_table("reference_homology").with_suffix(".bgc.tsv")
    with open(path, encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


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

    def test_rows_are_made_from_the_ref_hit_rows_of_the_run_with_no_new_search(self, tmp_path, fixture_search):
        sample = _tree(tmp_path)
        _mark_core(sample, "AFUA_6G03520", "AFUA_6G08560")
        _mark_extent(sample)  # the default basis is the core extent (T503): the tree's report must record one
        report = _run(sample)
        searched = list(fixture_search.calls)
        rows = _bgc_table(sample)
        assert rows and {row["feature_type"] for row in rows} == {"mibig_entry_similarity"}
        assert {row["bgc_id"] for row in rows} <= set(BGCS) and all(row["locus_tag"] == "" for row in rows)
        # BGC0002212 (7 reference genes) is hit by two genes of BGC_A, AFUA_6G03520 at 30.0 % identity and AFUA_6G08560 at 29.7 %
        # (DIAMOND's own numbers): the second is under the 0.30 floor and is no pair, the first is a pair and a core gene
        q = next(r for r in rows if r["bgc_id"] == "BGC_A" and r["qualifiers"]["mibig_accession"] == "BGC0002212")["qualifiers"]
        assert (q["ref_genes_total"], q["ref_genes_hit"], q["ref_genes_matched"], q["core_gene_hit"]) == (7, 1, 1, True)
        assert q["label_eligible"] is False and "one_to_one_similarity_below_floor" in q["label_failed"]
        assert [(p["locus_tag"], p["identity"]) for p in q["pairs"]] == [("AFUA_6G03520", 0.3)] and q["pairs_considered"] == 1
        # the annotator's summary says what it made and how
        summary = report.metadata["annotator_summaries"]["reference_homology"]["mibig_entry_similarity"]
        assert summary["derived"] is True and summary["release"] == RELEASE and summary["rows"] == len(rows)
        assert summary["search_limits"]["query_cover_percent"] == 50.0 and summary["rule"]["mibig_entry_query_coverage_basis"] == "core"
        assert "T510" in summary["entry_class"] and "T437" in summary["non_independent"]
        # a second run reads every protein from the cache and makes the same BGC rows again (never cached, never stale)
        again = _run(sample)
        assert fixture_search.calls == searched and again.metadata["annotator_summaries"]["reference_homology"]["mibig_entry_similarity"]["rows"] == len(rows)
        assert _bgc_table(sample) == rows

    def test_a_new_rule_changes_the_rows_without_a_new_search(self, tmp_path, fixture_search, monkeypatch):
        sample = _tree(tmp_path)
        _mark_core(sample, "AFUA_6G03520", "AFUA_6G08560")
        _run(sample)
        before = len(_bgc_table(sample))
        searched = list(fixture_search.calls)
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "mibig_entry_min_identity", 0.50)
        _run(sample)
        after = _bgc_table(sample)
        assert fixture_search.calls == searched and 0 < len(after) < before
        assert all(p["identity"] >= 0.50 for row in after for p in row["qualifiers"]["pairs"])

    def test_reconciliation_attaches_the_analogue_and_the_sources_that_ran(self, tmp_path, fixture_search):
        sample = _tree(tmp_path)
        _mark_core(sample, "AFUA_6G03520", "AFUA_6G08560")
        report = _run(sample)
        by_id = {summary.bgc_id: summary for summary in report.bgcs}
        analogue = by_id["BGC_A"].mibig_analogue
        assert analogue is not None and analogue.sources == {"knownclusterblast": False, "reference_homology": True}
        assert analogue.judged["knownclusterblast"] == 0 and analogue.judged["reference_homology"] > 0
        assert analogue.status == "none_eligible" and analogue.known_cluster == "weak_similarity"  # no hit of this tree may name its BGC
        assert set(analogue.model_dump()) >= {"status", "sources", "judged", "eligible", "known_cluster", "method", "rule"}

    def test_benchmark_mode_derives_no_bgc_rows(self, tmp_path, fixture_search, monkeypatch):
        monkeypatch.setattr(ReferenceHomology, "benchmark", True)
        sample = _tree(tmp_path)
        report = _run(sample)
        assert _bgc_table(sample) == []
        assert report.metadata["annotator_summaries"]["reference_homology"]["mibig_entry_similarity"]["derived"] is False
        assert all(b.mibig_analogue.status == "none_eligible" for b in report.bgcs)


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
