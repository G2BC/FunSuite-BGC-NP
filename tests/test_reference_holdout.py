"""T441 part (a): the hold-out mode of the reference databases (``--holdout {none,species,genus}``, ``--exclude-reference-taxon``).

The unit tier runs no DIAMOND and no real database: the annotator reads DIAMOND 2.2.8's real tables of nine A. fumigatus Af293 BGC proteins
(``tests/fixtures/annotation/reference_homology/``, the fixture ``test_annotation_refhits.py`` uses) through the same stand-in search, against a SYNTHETIC
NCBI taxonomy (``taxon_testkit``) in which Af293 is a strain of ``Aspergillus fumigatus`` and *A. ustus* and *A. nidulans* are species of the same genus.
The expectations are counted here, from the fixture's tables and metadata, by a rule that shares no code with the module.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

import taxon_testkit
from funsuite_bgc_np import refhits_db as refdb
from funsuite_bgc_np import step_reports
from funsuite_bgc_np import taxon_relation as taxrel
from funsuite_bgc_np import taxonomy as tx
from funsuite_bgc_np.bgc_annotate import load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import reference_holdout as rh
from funsuite_bgc_np.bgc_annotate.curated_holdout import HOLDOUT_EXCLUDED_RELATIONS
from funsuite_bgc_np.bgc_annotate.refhits import ANNOTATOR, ReferenceHomology, reading_parameters
from test_annotation_refhits import FIXTURE, FixtureSearch, _fixture_rows, _table, _tree, fixture_search  # noqa: F401  (fixture_search is a pytest fixture)

REPO_ROOT = Path(__file__).resolve().parents[1]
AF293, SPECIES_FUMIGATUS, USTUS, NIDULANS, AETHIOPICUM = 330879, 746128, 40382, 227321, 36650
#: Af293 and its species, two more species of its genus (17) and a species of another order (Penicillium aethiopicum, under Otherus 42): as the NCBI taxonomy has them, in the testkit's tree.
TAXA = (
    (SPECIES_FUMIGATUS, 17, "species", "Aspergillus fumigatus"),
    (AF293, SPECIES_FUMIGATUS, "strain", "Aspergillus fumigatus Af293"),
    (USTUS, 17, "species", "Aspergillus ustus"),
    (NIDULANS, 17, "species", "Aspergillus nidulans FGSC A4"),
    (AETHIOPICUM, 42, "species", "Penicillium aethiopicum"),
)
GENOME = {"tax_id": f"taxon:{AF293}", "organism": "Aspergillus fumigatus Af293", "strain": "Af293"}


def _hits() -> list[dict[str, Any]]:
    """Every hit of the fixture's four DIAMOND tables with the metadata of its reference."""
    found = []
    for source in refdb.SOURCES:
        refs = {}
        for line in (FIXTURE / "refs" / f"{source.key}.refs.tsv").read_text(encoding="utf-8").splitlines():
            ref_id, meta = line.split("\t", 1)
            refs[ref_id] = json.loads(meta)
        for hit in refdb.parse_hits((FIXTURE / f"diamond_{source.key}.tsv").read_text(encoding="utf-8")):
            found.append({"db": source.key, "hit": hit, "meta": refs[hit["sseqid"]]})
    return found


#: The organism names of MITE and FunBGCs (no taxid of their own) that the tree of :data:`TAXA` knows, counted here by hand: the whole name, or the binomial of a name with a strain label.
NAMES = {
    "Aspergillus fumigatus Af293": AF293,
    "Aspergillus ustus 3.3904": USTUS,
    "Aspergillus nidulans FGSC A4": NIDULANS,
    "Penicillium aethiopicum": AETHIOPICUM,
    "Penicillium aethiopicum IBT 5753": AETHIOPICUM,
}


def _taxid(meta: dict[str, Any]) -> int | None:
    """The taxid the tree of :data:`TAXA` gives a reference: its record's taxid, else (MITE, FunBGCs) the one its name resolves to; ``None``: it does not resolve."""
    if meta.get("taxon_id"):
        return int(meta["taxon_id"])
    return NAMES.get(str(meta.get("organism")))


def _expected_removed(mode: str, taxa: frozenset[int] = frozenset()) -> set[tuple[str, str, str]]:
    """The (database, query, subject) hits a hold-out removes, counted by hand: the genome's own species (Af293, A. fumigatus), its genus (A. ustus, A. nidulans), the taxa asked, and the
    neighbours (95 % identity or more) of a mode that is not ``none``."""
    own = {AF293, SPECIES_FUMIGATUS}
    genus = own | {USTUS, NIDULANS}
    removed = set()
    for item in _hits():
        hit, taxid = item["hit"], _taxid(item["meta"])
        out = (mode == "species" and taxid in own) or (mode == "genus" and taxid in genus) or (taxid in taxa)
        out = out or (mode != "none" and hit["pident"] >= 95.0)
        if out:
            removed.add((item["db"], hit["qseqid"], hit["sseqid"]))
    return removed


def _run(sample: Path, request: rh.HoldoutRequest | None = None):
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [ReferenceHomology()], cpus=2, reference_holdout=request)


def _shown(sample: Path) -> set[tuple[str, str, str]]:
    """The (database, query, subject) hits that are rows of the tree."""
    rows = set()
    for row in _table(sample):
        database, _, subject = row["feature_id"].partition(":")
        rows.add((database, row["seq_key"], subject))
    return rows


def _manifest(sample: Path) -> dict[str, Any]:
    return json.loads((sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text(encoding="utf-8"))


@pytest.fixture
def genome(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fixture_search):  # noqa: F811
    taxon_testkit.install_for_unit_tests(monkeypatch, tmp_path / "taxonomy", TAXA)
    return _tree(tmp_path / "t", GENOME)


class TestTheRequest:
    def test_production_is_the_default_and_names_nothing(self):
        request = rh.HoldoutRequest()
        assert (request.mode, request.exclude_taxa, request.active) == ("none", (), False)
        assert request.reading_record() is None and request.asked() == {"mode": "none", "exclude_reference_taxon": []} == rh.production_record()

    def test_the_modes_are_the_cards_and_each_is_t607s_table_not_a_second_rule(self):
        assert rh.HOLDOUT_MODES == ("none", "species", "genus")
        assert {mode: rh.HoldoutRequest(mode).excluded_relations for mode in rh.HOLDOUT_MODES} == {
            "none": HOLDOUT_EXCLUDED_RELATIONS["none"],
            "species": HOLDOUT_EXCLUDED_RELATIONS["exclude_species"],
            "genus": HOLDOUT_EXCLUDED_RELATIONS["exclude_genus"],
        }
        assert HOLDOUT_EXCLUDED_RELATIONS["exclude_species"] == {"R0", "R1", "R2"} and HOLDOUT_EXCLUDED_RELATIONS["exclude_genus"] == {"R0", "R1", "R2", "R3"}
        assert rh.NEIGHBOUR_MIN_IDENTITY == refdb.BENCHMARK_NEIGHBOUR_MIN_PIDENT / 100 == 0.95  # the benchmark databases' number, not a second one

    def test_a_bad_mode_or_taxid_is_refused_never_run_as_none(self):
        for bad in ({"mode": "strain"}, {"mode": "species", "exclude_taxa": (0,)}, {"mode": "none", "exclude_taxa": ("x",)}, {"mode": "none", "exclude_taxa": (True,)}):
            with pytest.raises(rh.HoldoutError):
                rh.HoldoutRequest(**bad)
        assert rh.HoldoutRequest("none", (5, "3", 5)).exclude_taxa == (3, 5) and rh.HoldoutRequest("none", (3,)).active

    def test_the_reading_record_exists_only_for_a_hold_out_and_holds_it_all(self):
        record = rh.HoldoutRequest("genus", (5062,)).reading_record()
        assert record["mode"] == "genus" and record["exclude_reference_taxon"] == [5062] and record["excluded_taxon_relations"] == ["R0", "R1", "R2", "R3"]
        assert record["neighbour_min_identity"] == 0.95 and record["method"] == "funsuite-heuristic:reference-holdout"
        assert rh.HoldoutRequest("none", (5062,)).reading_record()["neighbour_min_identity"] is None  # a taxon alone is no neighbour rule
        assert "holdout" not in reading_parameters(None, rh.HoldoutRequest()) and reading_parameters(None, rh.HoldoutRequest("species"))["holdout"]["mode"] == "species"


class TestTheFilter:
    """The verdict on hand-made hits, over a synthetic taxonomy."""

    @pytest.fixture
    def taxonomy(self, tmp_path: Path):
        directory = taxon_testkit.write_taxonomy(tmp_path / "tax", TAXA)
        with tx.Taxonomy(directory / tx.INDEX_FILE) as taxonomy:
            yield taxonomy

    def _filter(self, taxonomy, request: rh.HoldoutRequest, sample: dict[str, Any] | None = None) -> rh.HoldoutFilter:
        return rh.HoldoutFilter(request, taxrel.RelationContext.build(taxonomy, sample if sample is not None else {"tax_id": AF293}), taxonomy)

    @staticmethod
    def _hit(query: str, subject: str, pident: float, coverage: float = 90.0) -> dict[str, Any]:
        return {"qseqid": query, "sseqid": subject, "pident": pident, "qcovhsp": coverage, "scovhsp": coverage, "bitscore": 100.0}

    def test_species_removes_r0_to_r2_genus_also_r3_and_the_other_family_stays(self, taxonomy):
        refs = {"own": {"taxon_id": AF293}, "species": {"taxon_id": SPECIES_FUMIGATUS}, "sister": {"taxon_id": USTUS}, "far": {"taxon_id": AETHIOPICUM}}
        hits = {"db": [self._hit("q", name, 60.0) for name in refs]}
        kept_species = self._filter(taxonomy, rh.HoldoutRequest("species")).apply(hits, {"db": refs})
        kept_genus = self._filter(taxonomy, rh.HoldoutRequest("genus")).apply(hits, {"db": refs})
        kept_none = self._filter(taxonomy, rh.HoldoutRequest("none", (AETHIOPICUM,))).apply(hits, {"db": refs})
        assert [h["sseqid"] for h in kept_species["db"]] == ["sister", "far"]
        assert [h["sseqid"] for h in kept_genus["db"]] == ["far"]
        assert [h["sseqid"] for h in kept_none["db"]] == ["own", "species", "sister"]

    def test_the_neighbour_rule_is_the_benchmark_databases_95_percent_and_only_in_a_mode(self, taxonomy):
        refs = {"near": {"taxon_id": AETHIOPICUM}, "below": {"taxon_id": AETHIOPICUM}}
        hits = {"db": [self._hit("q", "near", 95.0), self._hit("q", "below", 94.9)]}
        tally = rh.HoldoutTally()
        kept = self._filter(taxonomy, rh.HoldoutRequest("species")).apply(hits, {"db": refs}, tally=tally)
        assert [h["sseqid"] for h in kept["db"]] == ["below"] and tally.removed["neighbour"] == 1 and tally.hits_read == 2
        assert len(self._filter(taxonomy, rh.HoldoutRequest("none", (AETHIOPICUM,))).apply(hits, {"db": refs})["db"]) == 0  # the taxon, not the rule
        assert len(self._filter(taxonomy, rh.HoldoutRequest("none", (USTUS,))).apply(hits, {"db": refs})["db"]) == 2

    def test_a_reference_with_no_taxon_is_kept_and_counted_never_guessed(self, taxonomy):
        refs = {"nameless": {"organism": "Unknown fungus xyz"}, "none": {}}
        hits = {"db": [self._hit("q", name, 60.0) for name in refs]}
        tally = rh.HoldoutTally()
        kept = self._filter(taxonomy, rh.HoldoutRequest("genus")).apply(hits, {"db": refs}, tally=tally)
        assert len(kept["db"]) == 2 and tally.kept_taxon_not_assessed == 2 and tally.hits_removed == 0

    def test_a_table_at_diamonds_limit_that_lost_a_hit_may_be_depleted(self, taxonomy):
        refs = {f"r{i}": {"taxon_id": AETHIOPICUM} for i in range(rh.max_targets())} | {"own": {"taxon_id": AF293}}
        full = [self._hit("full", name, 50.0) for name in list(refs)[: rh.max_targets() - 1]] + [self._hit("full", "own", 99.0)]
        short = [self._hit("short", "own", 99.0), self._hit("short", "r0", 50.0)]
        tally = rh.HoldoutTally()
        self._filter(taxonomy, rh.HoldoutRequest("species")).apply({"db": full + short}, {"db": refs}, tally=tally)
        assert rh.max_targets() == 25 and tally.queries_with_removed_hit == {"full", "short"} and tally.queries_possibly_depleted == {"full"}

    @staticmethod
    def _table(query: str, own: int, others: int) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
        """A DIAMOND table of one query, best first: ``own`` hits to Af293's references at the top, then ``others`` hits to references of another order, bit scores falling by one."""
        refs: dict[str, dict[str, Any]] = {}
        hits = []
        for number in range(own + others):
            name = f"own{number}" if number < own else f"far{number}"
            refs[name] = {"taxon_id": AF293 if number < own else AETHIOPICUM}
            hits.append({"qseqid": query, "sseqid": name, "pident": 60.0, "qcovhsp": 90.0, "scovhsp": 90.0, "bitscore": 500.0 - number, "evalue": 1e-20})
        return hits, refs

    def test_a_deeper_table_gives_back_the_references_a_hold_out_removed_and_keeps_the_rows_limit(self, taxonomy):
        """Af293's own references fill the top of the table. Production's table of 25 holds 4 of them and 21 others: the hold-out keeps 21 rows, which a search of the databases
        without Af293 would not give (it gives 25). A deeper table holds the 4 next references: the hold-out keeps the 25 best that stay, and a table of every target more than that, cut to 25."""
        hits, refs = self._table("q", own=4, others=50)
        shallow = rh.HoldoutTally()
        kept = self._filter(taxonomy, rh.HoldoutRequest("species")).apply({"db": hits[:25]}, {"db": refs}, tally=shallow)
        assert len(kept["db"]) == 21 and shallow.queries_possibly_depleted == {"q"} and shallow.record()["exact"] is False
        assert shallow.depleted == [{"database": "db", "query": "q", "hits_in_table": 25, "hits_removed": 4, "hits_left": 21}]
        for depth, rows in ((29, 25), (50, 25), (rh.ALL_TARGETS, 25)):
            tally = rh.HoldoutTally()
            kept = self._filter(taxonomy, rh.HoldoutRequest("species", (), depth)).apply({"db": hits[: depth or len(hits)]}, {"db": refs}, tally=tally)
            assert [h["sseqid"] for h in kept["db"]] == [h["sseqid"] for h in hits[4 : 4 + rows]], depth  # the 25 best that stay: exactly what the databases without Af293 would rank first
            assert tally.queries_possibly_depleted == set() and tally.record()["exact"] is True, depth
        full = rh.HoldoutTally()
        self._filter(taxonomy, rh.HoldoutRequest("species", (), 50)).apply({"db": hits[:50]}, {"db": refs}, tally=full)
        assert full.hits_read == 50 and full.hits_removed == 4 and full.hits_beyond_rows_limit == 21 and full.record()["hits_beyond_rows_limit"] == 21

    def test_a_deeper_table_that_is_full_and_still_leaves_too_few_hits_names_what_is_left(self, taxonomy):
        """Depth 29 holds 29 hits: 4 removed leaves 25, enough; 5 own references leave 24, so a reference may be missing, and the record names the query, the table and what is left."""
        hits, refs = self._table("exact", own=4, others=30)
        more, more_refs = self._table("short", own=5, others=30)
        tally = rh.HoldoutTally()
        self._filter(taxonomy, rh.HoldoutRequest("species", (), 29)).apply({"db": hits[:29] + more[:29]}, {"db": {**refs, **more_refs}}, tally=tally)
        record = tally.record()
        assert tally.queries_possibly_depleted == {"short"} and record["exact"] is False and record["queries_possibly_depleted"] == 1
        assert record["possibly_depleted"] == [{"database": "db", "query": "short", "hits_in_table": 29, "hits_removed": 5, "hits_left": 24}]
        assert record["possibly_depleted_pairs"] == 1 and record["possibly_depleted_listed"] == 1
        no_removal = rh.HoldoutTally()  # a full table that lost nothing is not depleted, whatever its depth
        self._filter(taxonomy, rh.HoldoutRequest("species", (), 29)).apply({"db": self._table("none", own=0, others=40)[0][:29]}, {"db": self._table("none", own=0, others=40)[1]}, tally=no_removal)
        assert no_removal.queries_possibly_depleted == set() and no_removal.hits_beyond_rows_limit == 4

    def test_at_all_targets_no_table_is_full_so_the_hold_out_is_exact_by_construction(self, taxonomy):
        hits, refs = self._table("q", own=40, others=10)  # more own references than the rows' limit: the 10 others are all that stay
        tally = rh.HoldoutTally()
        kept = self._filter(taxonomy, rh.HoldoutRequest("species", (), rh.ALL_TARGETS)).apply({"db": hits}, {"db": refs}, tally=tally)
        assert len(kept["db"]) == 10 and tally.queries_possibly_depleted == set() and tally.record()["exact"] is True
        bounded = rh.HoldoutTally()  # the same table cut at 25 targets cannot say: it is full and left with none
        self._filter(taxonomy, rh.HoldoutRequest("species")).apply({"db": hits[:25]}, {"db": refs}, tally=bounded)
        assert bounded.queries_possibly_depleted == {"q"} and bounded.record()["possibly_depleted"][0]["hits_left"] == 0

    def test_the_rows_are_cut_by_score_then_evalue_then_reference_id_whatever_the_order_of_the_table(self, taxonomy):
        refs = {f"r{i:02d}": {"taxon_id": AETHIOPICUM} for i in range(30)}
        hits = [{"qseqid": "q", "sseqid": name, "pident": 60.0, "qcovhsp": 90.0, "scovhsp": 90.0, "bitscore": 100.0, "evalue": 1e-9} for name in refs]
        hits[29]["bitscore"] = 200.0  # best, last in the table
        hits[28]["evalue"] = 1e-30  # same score as the rest, a better E-value
        kept = self._filter(taxonomy, rh.HoldoutRequest("species", (), rh.ALL_TARGETS)).apply({"db": hits}, {"db": refs})
        names = [h["sseqid"] for h in kept["db"]]
        # the best two (a better score, then a better E-value), then the others by reference id: r00 to r22; the table's own order is kept
        assert names == [f"r{i:02d}" for i in range(23)] + ["r28", "r29"]

    def test_a_mode_that_needs_the_genomes_taxon_is_refused_without_it_and_a_taxid_the_taxonomy_lacks_too(self, taxonomy):
        with pytest.raises(rh.HoldoutError, match="needs the genome's NCBI taxon.*did not resolve"):
            self._filter(taxonomy, rh.HoldoutRequest("species"), sample={})
        self._filter(taxonomy, rh.HoldoutRequest("none", (AETHIOPICUM,)), sample={})  # a taxon alone needs no genome
        with pytest.raises(rh.HoldoutError, match="taxid 999999 is unknown in the pinned NCBI taxonomy"):
            self._filter(taxonomy, rh.HoldoutRequest("none", (999999,)))
        assert self._filter(taxonomy, rh.HoldoutRequest("none", (100,))).record()["excluded_taxa"][0]["taxid"] == 19  # a merged taxid is read as the taxon it became


class TestTheAnnotator:
    def test_species_leaves_out_the_genomes_own_references_and_their_neighbours_and_the_report_records_the_mode(self, genome):
        production = _run(genome)
        assert _shown(genome) == {(i["db"], i["hit"]["qseqid"], i["hit"]["sseqid"]) for i in _hits()} and len(_table(genome)) == _fixture_rows()
        assert production.metadata["reference_holdout"] == {"mode": "none", "exclude_reference_taxon": []}
        assert "holdout" not in production.metadata["annotator_summaries"][ANNOTATOR]
        report = _run(genome, rh.HoldoutRequest("species"))
        removed = _expected_removed("species")
        assert removed and len(removed) < _fixture_rows()
        assert _shown(genome) == {(i["db"], i["hit"]["qseqid"], i["hit"]["sseqid"]) for i in _hits()} - removed
        assert AF293 not in {r["qualifiers"]["ref_taxid"] for r in _table(genome)}  # no Af293 reference is a row any more
        assert report.metadata["reference_holdout"] == {"mode": "species", "exclude_reference_taxon": [], "search_depth": 25}
        record = report.metadata["annotator_summaries"][ANNOTATOR]["holdout"]
        assert record["mode"] == "species" and record["excluded_taxon_relations"] == ["R0", "R1", "R2"] and record["neighbour_min_identity"] == 0.95
        assert record["genome_taxon"]["taxid"] == AF293 and record["databases"] == ["mibig", "mite", "swissprot_fungi", "funbgcs"]
        assert record["tally"]["hits_read"] == _fixture_rows() and record["tally"]["hits_removed"] == len(removed)
        assert sum(record["tally"]["hits_removed_by_reason"].values()) == len(removed) and record["tally"]["hits_removed_by_reason"]["taxon_relation"] == len(removed)
        assert record["tally"]["queries_possibly_depleted"] >= 1  # the fixture's tables hold 25 targets for a query that lost its own references
        assert any("TCDB" in line for line in record["not_held_out"]) and "kept DIAMOND tables" in record["when"] and record["limits"]
        # a rule needs no taxon of a reference that has none: the hits of unresolved references stay and are counted
        assert record["tally"]["hits_kept_taxon_not_assessed"] > 0
        # ranks are the ranks among the hits that stay
        for row in _table(genome):
            assert row["qualifiers"]["rank"] >= 1
        summary_rows = report.metadata["annotator_summaries"][ANNOTATOR]["rows"]["gene_rows"]
        assert summary_rows == len(_table(genome)) < _fixture_rows()

    def test_genus_also_leaves_out_the_genus_and_a_taxon_alone_leaves_out_its_lineage(self, genome):
        _run(genome, rh.HoldoutRequest("genus"))
        assert _shown(genome) == {(i["db"], i["hit"]["qseqid"], i["hit"]["sseqid"]) for i in _hits()} - _expected_removed("genus")
        assert _expected_removed("genus") > _expected_removed("species")
        report = _run(genome, rh.HoldoutRequest("none", (AETHIOPICUM, USTUS)))
        assert _shown(genome) == {(i["db"], i["hit"]["qseqid"], i["hit"]["sseqid"]) for i in _hits()} - _expected_removed("none", frozenset({AETHIOPICUM, USTUS}))
        record = report.metadata["annotator_summaries"][ANNOTATOR]["holdout"]
        assert [(t["taxid"], t["name"]) for t in record["excluded_taxa"]] == [(AETHIOPICUM, "Penicillium aethiopicum"), (USTUS, "Aspergillus ustus")]  # sorted
        assert record["tally"]["hits_removed_by_reason"] == {"taxon_relation": 0, "excluded_taxon": len(_expected_removed("none", frozenset({AETHIOPICUM, USTUS}))), "neighbour": 0}
        assert report.metadata["reference_holdout"] == {"mode": "none", "exclude_reference_taxon": [AETHIOPICUM, USTUS], "search_depth": 25}

    def test_a_change_of_the_mode_re_reads_the_kept_tables_and_runs_no_search_and_back_gives_the_same_bytes(self, genome):
        _run(genome)
        table = (genome / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()
        first = _manifest(genome)
        assert set(first["reading_parameters"]) == {"thresholds", "evidence_rules", "rows_version", "vocabulary_version", "taxon_relation"}  # production's key is what it was
        report = _run(genome, rh.HoldoutRequest("species"))
        again = _manifest(genome)
        assert FixtureSearch.calls == [9], "DIAMOND ran again"
        assert again["cache_key"] == first["cache_key"] and again["reading_key"] != first["reading_key"] and again["reading_parameters"]["holdout"]["mode"] == "species"
        cache = report.metadata["cache"][ANNOTATOR]
        assert (cache["chunks_reread"], cache["chunks_run"], cache["proteins_reread"]) == (1, 0, 9)
        assert (genome / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() != table
        _run(genome, rh.HoldoutRequest("species"))  # the same mode is served from the cache, and counted again from the kept tables
        assert FixtureSearch.calls == [9]
        _run(genome, rh.HoldoutRequest("genus"))
        _run(genome)
        assert FixtureSearch.calls == [9] and (genome / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == table
        assert _manifest(genome)["reading_key"] == first["reading_key"]

    def test_a_reference_of_another_order_at_95_percent_is_a_neighbour_and_goes_with_a_mode_only(self, genome, monkeypatch):
        """The neighbour rule on the annotator's path: the fixture's only hits at 95 % or more are Af293's own, so one hit to a Penicillium reference (another order, never a taxon relation
        of the genome) is made a 96.1 % hit in the kept table. A mode leaves it out as a neighbour, a taxon alone and production keep it."""
        subject = "BGC0001142:ADY16697.1"

        class NeighbourSearch(FixtureSearch):
            def search(self, query, workdir, threads, limit):
                hits, commands = super().search(query, workdir, threads, limit)
                table = workdir / "diamond_mibig.tsv"
                lines = []
                for line in table.read_text(encoding="utf-8").splitlines(keepends=True):
                    cells = line.split("\t")
                    if cells[1] == subject:
                        cells[2] = "96.1"
                    lines.append("\t".join(cells))
                table.write_text("".join(lines), encoding="utf-8")
                hits["mibig"] = refdb.parse_hits(table.read_text(encoding="utf-8"))
                return hits, commands

        monkeypatch.setattr(ReferenceHomology, "search_class", NeighbourSearch)
        query = next(i["hit"]["qseqid"] for i in _hits() if i["hit"]["sseqid"] == subject)
        _run(genome)
        assert ("mibig", query, subject) in _shown(genome)
        _run(genome, rh.HoldoutRequest("none", (USTUS,)))
        assert ("mibig", query, subject) in _shown(genome)
        report = _run(genome, rh.HoldoutRequest("species"))
        assert ("mibig", query, subject) not in _shown(genome) and NeighbourSearch.calls == [9]
        reasons = report.metadata["annotator_summaries"][ANNOTATOR]["holdout"]["tally"]["hits_removed_by_reason"]
        assert reasons == {"taxon_relation": len(_expected_removed("species")), "excluded_taxon": 0, "neighbour": 1}
        assert _shown(genome) == {(i["db"], i["hit"]["qseqid"], i["hit"]["sseqid"]) for i in _hits()} - _expected_removed("species") - {("mibig", query, subject)}

    def test_a_cached_hold_out_is_counted_from_the_kept_tables_as_a_fresh_one_is(self, genome):
        fresh = _run(genome, rh.HoldoutRequest("species")).metadata["annotator_summaries"][ANNOTATOR]["holdout"]["tally"]
        cached = _run(genome, rh.HoldoutRequest("species")).metadata["annotator_summaries"][ANNOTATOR]["holdout"]["tally"]
        assert fresh == cached and FixtureSearch.calls == [9] and fresh["chunks_without_tables"] == 0

    def test_a_genome_with_no_taxon_cannot_be_held_out_and_the_annotator_says_why(self, tmp_path, monkeypatch, fixture_search):  # noqa: F811
        taxon_testkit.install_for_unit_tests(monkeypatch, tmp_path / "taxonomy", TAXA)
        sample = _tree(tmp_path / "t")
        report = _run(sample, rh.HoldoutRequest("species"))
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.status == "failed" and "needs the genome's NCBI taxon" in (run.reason or "") and FixtureSearch.calls == []
        assert not (sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).exists()
        report = _run(sample, rh.HoldoutRequest("none", (AETHIOPICUM,)))  # a taxon alone needs no genome
        assert [r.status for r in report.tool_runs if r.annotator == ANNOTATOR] == ["done"]

    def test_a_taxid_the_taxonomy_does_not_know_is_a_failed_annotator_not_a_silent_no_op(self, genome):
        report = _run(genome, rh.HoldoutRequest("none", (999999,)))
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.status == "failed" and "999999" in (run.reason or "")

    def test_curated_match_follows_the_mode_through_t607s_rule(self):
        source = (REPO_ROOT / "src" / "funsuite_bgc_np" / "bgc_annotate" / "curated_match_annotator.py").read_text(encoding="utf-8")
        assert "excluded_relations=holdout.excluded_relations" in source and "REFERENCE_HOLDOUT_OPTION" in source
        assert rh.HoldoutRequest("species").excluded_relations == HOLDOUT_EXCLUDED_RELATIONS["exclude_species"]


class TestTheSearchDepth:
    """The depth of the search a hold-out reads (``--reference-search-depth``). The stand-in search answers with the fixture's tables, which hold at most 25 targets, so it shows that the annotator
    asked for the depth and what the record says; the ranking of a deeper table is the filter's (``TestTheFilter``)."""

    #: production's options and keys as they were before the depth existed
    PRODUCTION_OPTIONS = ["--ultra-sensitive", "--evalue", "1e-5", "--max-target-seqs", "25", "--max-hsps", "1", "--query-cover", "50", "--subject-cover", "50"]
    PRODUCTION_PARAMETERS = ["benchmark", "builder_version", "databases", "diamond_options", "refhits_mibig_release", "refhits_mibig_release_note", "refhits_mibig_release_status", "taxon_scope"]
    PRODUCTION_READING = ["evidence_rules", "rows_version", "taxon_relation", "thresholds", "vocabulary_version"]
    HOLDOUT_READING = ["exclude_reference_taxon", "excluded_taxon_relations", "method", "mode", "neighbour_min_identity", "rule_version"]

    def test_the_default_depth_leaves_production_s_options_keys_and_record_as_they_were(self, genome, tmp_path):
        report = _run(genome)
        manifest = _manifest(genome)
        assert manifest["parameters"]["diamond_options"] == self.PRODUCTION_OPTIONS == list(refdb.SEARCH_OPTIONS)
        assert sorted(manifest["parameters"]) == self.PRODUCTION_PARAMETERS and sorted(manifest["reading_parameters"]) == self.PRODUCTION_READING
        assert report.metadata["reference_holdout"] == {"mode": "none", "exclude_reference_taxon": []} == rh.production_record()
        assert report.metadata["annotator_summaries"][ANNOTATOR]["diamond"]["options"] == self.PRODUCTION_OPTIONS and FixtureSearch.depths == [25]
        # asking for 25 is production, not a variant of it: the same cache key, reading key and bytes, and still no hold-out
        table = (genome / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()
        other = _tree(tmp_path / "second", GENOME)
        again = _run(other, rh.HoldoutRequest(search_depth=25))
        assert _manifest(other)["cache_key"] == manifest["cache_key"] and _manifest(other)["reading_key"] == manifest["reading_key"]
        assert (other / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes() == table and again.metadata["reference_holdout"] == report.metadata["reference_holdout"]
        assert rh.HoldoutRequest(search_depth="25") == rh.HoldoutRequest() and rh.HoldoutRequest().reading_record() is None and not rh.HoldoutRequest().deeper
        # a hold-out's reading record is what it was, whatever the depth: the depth decides what DIAMOND searches, not how the kept tables are read
        assert sorted(rh.HoldoutRequest("species").reading_record()) == self.HOLDOUT_READING
        assert rh.HoldoutRequest("species", (), 100).reading_record() == rh.HoldoutRequest("species").reading_record()

    def test_a_deeper_search_is_its_own_cache_key_and_a_copy_of_the_tree_keeps_production_s_tables(self, genome, tmp_path):
        import shutil

        _run(genome)
        production = _manifest(genome)
        production_bytes = (genome / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_bytes()
        copy = tmp_path / "copy" / genome.name
        shutil.copytree(genome, copy)
        report = _run(copy, rh.HoldoutRequest("species", (), 100))
        deeper = _manifest(copy)
        assert FixtureSearch.depths == [25, 100] and FixtureSearch.calls == [9, 9]  # searched again: the cache holds one key at a time
        assert deeper["cache_key"] != production["cache_key"] and deeper["parameters"]["diamond_options"][deeper["parameters"]["diamond_options"].index("--max-target-seqs") + 1] == "100"
        assert deeper["reading_key"] != production["reading_key"]  # the hold-out is read, as it always was
        assert report.metadata["annotator_summaries"][ANNOTATOR]["diamond"]["proteins_searched_now"] == 9
        assert (genome / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_bytes() == production_bytes  # production's tree was not touched
        _run(copy, rh.HoldoutRequest("genus", (), 100))  # the same depth and another mode: re-read, not searched
        assert FixtureSearch.depths == [25, 100]
        _run(copy)  # back to production's depth in the same tree: the deeper tables are replaced
        assert FixtureSearch.depths == [25, 100, 25]

    def test_the_report_names_the_depth_and_says_whether_the_hold_out_is_exact(self, genome, tmp_path):
        shallow = _run(genome, rh.HoldoutRequest("species"))
        assert shallow.metadata["reference_holdout"]["search_depth"] == 25
        record = shallow.metadata["annotator_summaries"][ANNOTATOR]["holdout"]
        tally = record["tally"]
        assert record["search_depth"] == 25 and record["rows_limit"] == 25 and "at most 25 targets" in record["search_depth_means"]
        assert tally["exact"] is False and tally["queries_possibly_depleted"] >= 1 and tally["possibly_depleted_pairs"] == len(tally["possibly_depleted"]) <= rh.DEPLETED_LISTED
        for item in tally["possibly_depleted"]:  # each names the table, the query and what is left, and why that is too few
            assert set(item) == {"database", "query", "hits_in_table", "hits_removed", "hits_left"} and item["hits_in_table"] >= 25 and item["hits_left"] == item["hits_in_table"] - item["hits_removed"] < 25
        assert any("--reference-search-depth" in line and "25 best hits that stay" in line for line in record["limits"])
        deep = _run(_tree(tmp_path / "deep", GENOME), rh.HoldoutRequest("species", (), rh.ALL_TARGETS))
        assert deep.metadata["reference_holdout"] == {"mode": "species", "exclude_reference_taxon": [], "search_depth": 0}
        deeper = deep.metadata["annotator_summaries"][ANNOTATOR]
        assert deeper["holdout"]["search_depth"] == 0 and "every target" in deeper["holdout"]["search_depth_means"] and deeper["diamond"]["options"][3:5] == ["--max-target-seqs", "0"]
        assert deeper["holdout"]["tally"]["exact"] is True and deeper["holdout"]["tally"]["queries_possibly_depleted"] == 0 and deeper["holdout"]["tally"]["possibly_depleted"] == []
        assert FixtureSearch.depths[-1] == 0

    def test_a_deeper_search_belongs_to_a_hold_out_and_a_bad_depth_is_refused(self):
        for bad in (24, True, "x", 1.5, -3):
            with pytest.raises(rh.HoldoutError, match="--reference-search-depth"):
                rh.HoldoutRequest("species", (), bad)
        for deeper in (100, "all", 0, "100"):
            with pytest.raises(rh.HoldoutError, match="belongs to a hold-out"):
                rh.HoldoutRequest("none", (), deeper)
        assert rh.HoldoutRequest("none", (5062,), "all").search_depth == 0 and rh.HoldoutRequest("genus", (), "250").search_depth == 250
        assert rh.HoldoutRequest("species", (), 250).asked() == {"mode": "species", "exclude_reference_taxon": [], "search_depth": 250} and rh.HoldoutRequest().asked() == rh.production_record()

    def test_the_standalone_command_searches_at_the_depth_of_its_hold_out_and_records_it(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.annotation_contract import sequence_key
        from funsuite_bgc_np.bgc_annotate.refhits import read_query_fasta, run_refhits
        from funsuite_bgc_np.reporting import TimeLimit
        from test_annotation_refhits import _proteins

        taxon_testkit.install_for_unit_tests(monkeypatch, tmp_path / "taxonomy", TAXA)
        FixtureSearch.depths = []
        monkeypatch.setattr(refdb, "ReferenceSearch", FixtureSearch)
        query = tmp_path / "q.faa"
        query.write_text("".join(f">{sequence_key(seq)} {tag}\n{seq}\n" for tag, seq in _proteins().items()), encoding="utf-8")
        proteins, _ = read_query_fasta(query)
        with tx.Taxonomy.open_installed() as taxonomy:
            relations = taxrel.RelationContext.build(taxonomy, {"tax_id": AF293})
            deep = rh.HoldoutFilter(rh.HoldoutRequest("species", (), 120), relations, taxonomy)
            record = run_refhits(proteins, tmp_path / "deep", 2, TimeLimit.fixed("test", 600, "test"), holdout=deep)
            plain = run_refhits(proteins, tmp_path / "plain", 2, TimeLimit.fixed("test", 600, "test"))
        assert FixtureSearch.depths == [120, 25]
        assert record["options"][record["options"].index("--max-target-seqs") + 1] == "120" and record["holdout"]["search_depth"] == 120
        assert plain["options"] == list(refdb.SEARCH_OPTIONS) and "holdout" not in plain


class TestTheStandaloneCommand:
    def test_funsuite_refhits_leaves_out_the_hits_and_the_record_says_what(self, tmp_path, monkeypatch):
        from funsuite_bgc_np.annotation_contract import sequence_key
        from funsuite_bgc_np.bgc_annotate.refhits import read_query_fasta, run_refhits
        from funsuite_bgc_np.reporting import TimeLimit
        from test_annotation_refhits import _proteins

        taxon_testkit.install_for_unit_tests(monkeypatch, tmp_path / "taxonomy", TAXA)
        query = tmp_path / "q.faa"
        query.write_text("".join(f">{sequence_key(seq)} {tag}\n{seq}\n" for tag, seq in _proteins().items()), encoding="utf-8")
        proteins, _ = read_query_fasta(query)
        with tx.Taxonomy.open_installed() as taxonomy:
            flt = rh.HoldoutFilter(rh.HoldoutRequest("species"), taxrel.RelationContext.build(taxonomy, {"tax_id": AF293}), taxonomy)
            record = run_refhits(proteins, tmp_path / "out", 2, TimeLimit.fixed("test", 600, "test"), search=FixtureSearch(), holdout=flt)
        removed = _expected_removed("species")
        assert record["hits"] == _fixture_rows() - len(removed) and record["holdout"]["tally"]["hits_read"] == _fixture_rows()
        assert record["holdout"]["tally"]["hits_removed"] == len(removed) and record["holdout"]["mode"] == "species"
        lines = (tmp_path / "out" / "refhits.tsv").read_text(encoding="utf-8").splitlines()
        assert len(lines) - 1 == _fixture_rows() - len(removed)
        raw = sum(len((tmp_path / "out" / "raw" / f"diamond_{s.key}.tsv").read_text(encoding="utf-8").splitlines()) for s in refdb.SOURCES)
        assert raw == _fixture_rows(), "the kept DIAMOND tables are whole"


class TestEveryPath:
    def _main(self, monkeypatch, tmp_path, *argv: str, taxon: dict[str, str] | None = None) -> dict[str, Any]:
        from types import SimpleNamespace

        from funsuite_bgc_np import cli

        sample = _tree(tmp_path, taxon)
        seen: dict[str, Any] = {}

        def fake_run(scope, out, annotators, **kwargs):
            seen["annotators"], seen["kwargs"] = [a.name for a in annotators], kwargs
            return SimpleNamespace(status="annotated", tool_runs=[], metadata={}, step_status=None)

        monkeypatch.setattr(cli, "run_bgc_annotate", fake_run)
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: None)
        cli.main(["bgc-annotate", str(sample), "--log-dir", str(tmp_path / "logs"), *argv])
        return seen

    def test_the_cli_flags_reach_the_runner_and_production_asks_for_nothing(self, monkeypatch, tmp_path):
        from funsuite_bgc_np.cli import build_parser

        args = build_parser().parse_args(["bgc-annotate", "x", "--holdout", "genus", "--exclude-reference-taxon", "5062", "--exclude-reference-taxon", "5052"])
        assert (args.holdout, args.exclude_reference_taxon) == ("genus", [5062, 5052])
        plain = build_parser().parse_args(["bgc-annotate", "x"])
        assert (plain.holdout, plain.exclude_reference_taxon) == ("none", [])
        assert self._main(monkeypatch, tmp_path / "a")["kwargs"]["reference_holdout"] == rh.HoldoutRequest()
        asked = self._main(monkeypatch, tmp_path / "b", "--holdout", "species", "--exclude-reference-taxon", "5062", taxon=GENOME)
        assert asked["kwargs"]["reference_holdout"] == rh.HoldoutRequest("species", (5062,))

    def test_the_search_depth_reaches_the_runner_inside_the_hold_out_and_production_asks_for_nothing(self, monkeypatch, tmp_path):
        from funsuite_bgc_np.cli import build_parser

        plain = build_parser().parse_args(["bgc-annotate", "x"])
        assert plain.reference_search_depth == 25
        for text, value in (("100", 100), ("all", 0), ("0", 0), ("25", 25)):
            assert build_parser().parse_args(["bgc-annotate", "x", "--reference-search-depth", text]).reference_search_depth == value
        asked = self._main(monkeypatch, tmp_path / "a", "--holdout", "genus", "--reference-search-depth", "all", taxon=GENOME)
        assert asked["kwargs"]["reference_holdout"] == rh.HoldoutRequest("genus", (), 0) and asked["kwargs"]["reference_holdout"].search_depth == 0
        taxon_only = self._main(monkeypatch, tmp_path / "b", "--exclude-reference-taxon", "5062", "--reference-search-depth", "300")
        assert taxon_only["kwargs"]["reference_holdout"] == rh.HoldoutRequest("none", (5062,), 300)
        assert self._main(monkeypatch, tmp_path / "c", "--reference-search-depth", "25")["kwargs"]["reference_holdout"] == rh.HoldoutRequest()
        for argv in (("--reference-search-depth", "100"), ("--reference-search-depth", "all"), ("--holdout", "species", "--reference-search-depth", "24"), ("--holdout", "species", "--reference-search-depth", "many")):
            with pytest.raises(SystemExit) as error:
                self._main(monkeypatch, tmp_path / "d", *argv, taxon=GENOME)
            assert error.value.code == 2, argv

    @pytest.mark.parametrize(
        "argv, taxon",
        [
            (("--holdout", "species", "--annotators", "context_ingest"), GENOME),  # reference_homology is not in the run
            (("--exclude-reference-taxon", "5062", "--annotators", "context_ingest"), None),
            (("--holdout", "genus"), None),  # the report records no taxon
            (("--holdout", "family"), None),
            (("--exclude-reference-taxon", "abc"), None),
            (("--exclude-reference-taxon", "0"), None),
        ],
    )
    def test_a_hold_out_that_cannot_run_is_a_usage_error(self, monkeypatch, tmp_path, argv, taxon):
        with pytest.raises(SystemExit) as error:
            self._main(monkeypatch, tmp_path, *argv, taxon=taxon)
        assert error.value.code == 2

    def test_the_standalone_command_takes_the_same_options_and_tax_id_only_with_fasta(self):
        from funsuite_bgc_np.cli import build_parser

        args = build_parser().parse_args(["refhits", "--fasta", "q.faa", "-o", "out", "--holdout", "species", "--tax-id", "taxon:330879", "--exclude-reference-taxon", "4890"])
        assert (args.holdout, args.tax_id, args.exclude_reference_taxon) == ("species", "taxon:330879", [4890])

    def test_the_help_says_what_it_leaves_out_and_that_a_web_job_runs_production(self):
        from funsuite_bgc_np.cli import build_parser

        parser = build_parser()
        subparsers = next(a for a in parser._actions if a.__class__.__name__ == "_SubParsersAction")
        for command in ("bgc-annotate", "refhits"):
            text = " ".join(subparsers.choices[command].format_help().split())
            assert "--holdout {none,species,genus}" in text and "--exclude-reference-taxon TAXID" in text and "--reference-search-depth N|all" in text, command
            assert "best 25 hits that stay" in text and "exact" in text and "refused otherwise" in text, command
            assert "95 % identity" in text and "TCDB, MEROPS" in text and "a web job runs production" in text and "searches nothing" in text, command

    def test_snakemake_reads_the_keys_checks_them_at_parse_time_and_passes_them(self, tmp_path, monkeypatch):
        from test_annotation_runner import _parse_common, _WorkflowError

        namespace = _parse_common({})
        assert (namespace["_holdout"](), namespace["_exclude_reference_taxon"]()) == ("none", [])
        namespace["_check_bgc_annotate"]()
        configured = _parse_common({"bgc_annotate": {"holdout": "species", "exclude_reference_taxon": [5062, 5052]}})
        assert (configured["_holdout"](), configured["_exclude_reference_taxon"]()) == ("species", [5062, 5052])
        configured["_check_bgc_annotate"]()
        from_command_line = _parse_common({"bgc_annotate": {"exclude_reference_taxon": ["5062", " 5052 "]}})  # `snakemake --config` hands strings over
        assert from_command_line["_exclude_reference_taxon"]() == [5062, 5052]
        from_command_line["_check_bgc_annotate"]()
        assert list(configured["BGC_ANNOTATE_HOLDOUT_MODES"]) == list(rh.HOLDOUT_MODES)
        assert configured["BGC_ANNOTATE_DEFAULT_SEARCH_DEPTH"] == rh.DEFAULT_SEARCH_DEPTH == refdb.DEFAULT_SEARCH_DEPTH
        assert namespace["_reference_search_depth"]() == 25 and "reference_search_depth" in namespace["BGC_ANNOTATE_CONFIG_KEYS"]
        for given, depth in ((250, 250), ("all", 0), ("ALL", 0), ("300", 300), (0, 0), (25, 25)):
            deeper = _parse_common({"bgc_annotate": {"holdout": "genus", "reference_search_depth": given}})
            assert deeper["_reference_search_depth"]() == depth
            deeper["_check_bgc_annotate"]()
        _parse_common({"bgc_annotate": {"reference_search_depth": 25}})["_check_bgc_annotate"]()  # production's own number, no hold-out
        for bad in (24, True, "x", 1.5, -1, [100]):
            with pytest.raises(_WorkflowError, match="reference_search_depth' must be a whole number of at least 25 or 'all'"):
                _parse_common({"bgc_annotate": {"holdout": "species", "reference_search_depth": bad}})["_check_bgc_annotate"]()
        for deeper_only in (100, "all"):
            with pytest.raises(_WorkflowError, match="belongs to a hold-out"):
                _parse_common({"bgc_annotate": {"reference_search_depth": deeper_only}})["_check_bgc_annotate"]()
        _parse_common({"bgc_annotate": {"exclude_reference_taxon": [5062], "reference_search_depth": 100}})["_check_bgc_annotate"]()  # a taxon alone is a hold-out
        for bad, match in (
            ({"holdout": "family"}, "Unknown hold-out mode 'family'"),
            ({"holdout": True}, "Unknown hold-out mode True"),
            ({"exclude_reference_taxon": 5062}, "must be a list of NCBI taxids"),
            ({"exclude_reference_taxon": ["abc"]}, "must be a list of NCBI taxids"),
            ({"exclude_reference_taxon": [0]}, "must be a list of NCBI taxids"),
            ({"exclude_reference_taxon": [True]}, "must be a list of NCBI taxids"),
        ):
            with pytest.raises(_WorkflowError, match=match):
                _parse_common({"bgc_annotate": bad})["_check_bgc_annotate"]()
        with pytest.raises(_WorkflowError, match="does not list"):
            _parse_common({"tools": {"bgc_annotate": ["context_ingest"]}, "bgc_annotate": {"holdout": "genus"}})["_check_bgc_annotate"]()
        sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
        try:
            from strategies.annotation_strategies import EnsembleAnnotationStrategy
        finally:
            sys.path.pop(0)
        seen: list[list[str]] = []
        monkeypatch.setattr("strategies.annotation_strategies.run_step_command", lambda cmd, **kwargs: seen.append(list(cmd)))
        out = tmp_path / "s" / "bgc_annotate.json"
        EnsembleAnnotationStrategy().annotate(tmp_path / "c.json", out, ["reference_homology"], config={"timeout_min": 5, "holdout": "none", "exclude_reference_taxon": []})
        EnsembleAnnotationStrategy().annotate(tmp_path / "c.json", out, ["reference_homology"], config={"timeout_min": 5, "holdout": "genus", "exclude_reference_taxon": [5062, 5052]})
        assert "--holdout" not in seen[0] and "--exclude-reference-taxon" not in seen[0]
        assert seen[1][-6:] == ["--holdout", "genus", "--exclude-reference-taxon", "5062", "--exclude-reference-taxon", "5052"] and seen[1][:-6] == seen[0]
        assert "--reference-search-depth" not in seen[0] + seen[1]  # production's 25, named or not, adds no flag
        EnsembleAnnotationStrategy().annotate(tmp_path / "c.json", out, ["reference_homology"], config={"timeout_min": 5, "holdout": "species", "reference_search_depth": 25})
        EnsembleAnnotationStrategy().annotate(tmp_path / "c.json", out, ["reference_homology"], config={"timeout_min": 5, "holdout": "species", "reference_search_depth": 0})
        EnsembleAnnotationStrategy().annotate(tmp_path / "c.json", out, ["reference_homology"], config={"timeout_min": 5, "holdout": "species", "reference_search_depth": 300})
        assert "--reference-search-depth" not in seen[2] and seen[3][-2:] == ["--reference-search-depth", "all"] and seen[4][-2:] == ["--reference-search-depth", "300"]
        rule = (REPO_ROOT / "workflow" / "rules" / "bgc_annotate.smk").read_text(encoding="utf-8")
        assert "holdout=lambda wildcards: _holdout()," in rule and "exclude_reference_taxon=lambda wildcards: _exclude_reference_taxon()," in rule
        assert "reference_search_depth=lambda wildcards: _reference_search_depth()," in rule
        script = (REPO_ROOT / "workflow" / "scripts" / "run_bgc_annotate.py").read_text(encoding="utf-8")
        assert 'holdout=str(_param(params, "holdout", "none"))' in script and '"--exclude-reference-taxon"' in script
        assert 'reference_search_depth=int(_param(params, "reference_search_depth", 25))' in script and '"--reference-search-depth"' in script

    def test_the_shipped_config_names_production(self):
        import yaml as _yaml

        config = _yaml.safe_load((REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
        assert config["bgc_annotate"]["holdout"] == "none" and config["bgc_annotate"]["exclude_reference_taxon"] == []
        assert config["bgc_annotate"]["reference_search_depth"] == refdb.DEFAULT_SEARCH_DEPTH == 25  # production's search depth

    def test_a_web_job_runs_production_and_records_it(self, tmp_path):
        from funsuite_bgc_np.server import pipeline_runner

        kwargs = dict(
            mining_tools=["antismash"], cpus=2, skip_corefinder=True, skip_bigscape=True, skip_mibig_blast=True,
            starfish_sketch_merge_bp=100, icsbgc_skip_cassis=False, deeppk=False, chamois=False,
        )
        assert pipeline_runner.job_parameters(**kwargs)["bgc_annotate"]["reference_holdout"] == {"mode": "none", "exclude_reference_taxon": []}  # production has no search depth to record: it is 25
        command = pipeline_runner.bgc_annotate_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path / "logs", 3, ["reference_homology"])
        assert "--holdout" not in command and "--exclude-reference-taxon" not in command and "--reference-search-depth" not in command  # a web job takes no threshold, no hold-out and no deeper search
        app = (REPO_ROOT / "src" / "funsuite_bgc_np" / "server" / "app.py").read_text(encoding="utf-8")
        assert "holdout" not in app and "search_depth" not in app
        launcher = (REPO_ROOT / "web" / "src" / "pages" / "HomePage.tsx").read_text(encoding="utf-8").lower()
        assert "holdout" not in launcher and "hold-out" not in launcher and "exclude_reference_taxon" not in launcher  # no launcher control
