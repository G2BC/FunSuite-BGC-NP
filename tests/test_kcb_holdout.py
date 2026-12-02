"""T731 item 4 (board decision 83, the user's decision of 2026-11-07): the hold-out also leaves out KnownClusterBlast's ``mibig_hit`` rows of an excluded taxon relation or taxon.

``--holdout species|genus`` and ``--exclude-reference-taxon`` (benchmark-only; production ``none`` is untouched) remove, from the rows ``context_ingest`` made, the ones whose MIBiG entry has an
excluded relation to the genome (or lies in an excluded taxon), before reconciliation chooses ``mibig_analogue`` and before ``curated_match`` reads them. The rule is the one of
:mod:`~funsuite_bgc_np.bgc_annotate.reference_holdout` (``taxon_verdict``), not a second one; the tally and the record are T441 (a)'s. Chemical Structure's analog hit reads BGC Mining's
``mibig_top_hit`` and is not held out: the record says so.

The unit tier runs no tool and reads no installation: the SYNTHETIC taxonomy of ``taxon_testkit`` (the genome is strain X1 of Fictomyces alpha), a synthetic curated MIBiG table
(``curated_match_testkit``) and stand-ins for the two annotators that write BGC rows. Expectations are counted by hand from the tree.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import curated_match_testkit as kit
import taxon_testkit
from funsuite_bgc_np import step_reports
from funsuite_bgc_np import taxon_relation as taxrel
from funsuite_bgc_np import taxonomy as tx
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, Annotator, AnnotatorContext, AnnotatorDescription
from funsuite_bgc_np.bgc_annotate import curated_match_annotator as cma
from funsuite_bgc_np.bgc_annotate import kcb_entry_taxon as kcb
from funsuite_bgc_np.bgc_annotate import reference_holdout as rh
from funsuite_bgc_np.bgc_annotate.curated_match import TaxonomyRelations
from funsuite_bgc_np.bgc_annotate.runner import load_scope, run_bgc_annotate
from test_annotation_runner import BGC_1, BGC_2, _write_tree

# the tree of ``taxon_testkit``: a genome that is strain X1 (20) of Fictomyces alpha (19), genus Fictomyces (17)
STRAIN_X1, STRAIN_X2, SPECIES_BETA, SPECIES_EPSILON, SPECIES_GAMMA = 20, 26, 21, 54, 43


@pytest.fixture
def taxonomy(tmp_path: Path):
    directory = taxon_testkit.write_taxonomy(tmp_path / "tax")
    with tx.Taxonomy(directory / tx.INDEX_FILE) as opened:
        yield opened


def context(taxonomy, taxid: int | None = STRAIN_X1) -> taxrel.RelationContext:
    return taxrel.RelationContext.build(taxonomy, {"tax_id": taxid} if taxid is not None else {})


def _catalog():
    return kit.catalog(
        mibig=[
            kit.mibig_entry("BGC0000001", [kit.PKS, kit.OMT], taxid=STRAIN_X1),  # the genome's strain: R1 (a hit has no identity, so never R0 by the taxa)
            kit.mibig_entry("BGC0000002", [kit.PKS, kit.OMT], taxid=STRAIN_X2),  # a sister strain: R2
            kit.mibig_entry("BGC0000003", [kit.PKS, kit.OMT], taxid=SPECIES_GAMMA),  # another order: R5
            kit.mibig_entry("BGC0000004", [kit.PKS, kit.OMT], taxid=None),  # records no taxon: not assessed
            kit.mibig_entry("BGC0000005", [kit.PKS, kit.OMT], taxid=SPECIES_BETA),  # a sister species of the genus: R3
            kit.mibig_entry("BGC0000006", [kit.PKS, kit.OMT], taxid=SPECIES_GAMMA, locus="AY838877.1"),  # another order, but curated on a record of the genome: R0
        ]
    )


def _row(accession: str, bgc_id: str = BGC_1, **extra: Any) -> SimpleNamespace:
    """A ``mibig_hit`` row as ``context_ingest`` writes it (the attributes the hold-out and the stamp read)."""
    q = {"accession": accession, "label_eligible": True, "similarity_one_to_one": 90, "ref_genes_total": 5, "ref_genes_matched": 4, **extra}
    return SimpleNamespace(
        feature_type="mibig_hit", feature_id=f"MIBiG:{accession.partition('.')[0]}", feature_label="x", db_version="5.0rc1 (pre-release)", evidence_id=f"e-{accession}", bgc_id=bgc_id, qualifiers=q
    )


ACCESSIONS = ["BGC0000001.5", "BGC0000002.3", "BGC0000003.1", "BGC0000004.2", "BGC0000005.1", "BGC0000006.1"]


def _held_out(taxonomy, request: rh.HoldoutRequest, rows=None, genome_records=("NC_TEST.1",)):
    ctx = context(taxonomy)
    flt = rh.HoldoutFilter(request, ctx, taxonomy)
    tally = rh.HoldoutTally()
    rows = [_row(a) for a in ACCESSIONS] if rows is None else rows
    kept = kcb.hold_out_rows(rows, flt, _catalog(), TaxonomyRelations(ctx), "2000-01-01", genome_records, tally)
    return [r.qualifiers["accession"] for r in kept], tally, flt


class TestTheRuleIsTheSameOne:
    def test_a_species_hold_out_leaves_out_the_genomes_strain_species_and_own_record_and_keeps_the_rest(self, taxonomy):
        kept, tally, _ = _held_out(taxonomy, rh.HoldoutRequest("species"), genome_records=("AY838877.1",))
        # R1 (BGC...01), R2 (...02) and the entry on the genome's own record (R0, ...06) are out; the genus sister (R3), the other order (R5) and the entry with no taxon stay
        assert kept == ["BGC0000003.1", "BGC0000004.2", "BGC0000005.1"]
        assert tally.hits_read == 6 and tally.hits_removed == 3 and tally.removed == {"taxon_relation": 3, "excluded_taxon": 0, "neighbour": 0}
        assert tally.removed_by_database == {"knownclusterblast": 3} and tally.kept_taxon_not_assessed == 1  # the entry with no taxid: kept, counted, never guessed

    def test_a_genus_hold_out_also_leaves_out_the_genus(self, taxonomy):
        kept, tally, _ = _held_out(taxonomy, rh.HoldoutRequest("genus"), genome_records=("AY838877.1",))
        assert kept == ["BGC0000003.1", "BGC0000004.2"] and tally.hits_removed == 4

    def test_an_own_record_hit_is_left_out_even_when_its_taxon_alone_would_keep_it(self, taxonomy):
        """The entry BGC0000006 is of another order (R5 by the taxa): only a shared record id makes it the genome's own (T731 item 3), and then the species mode leaves it out."""
        assert "BGC0000006.1" in _held_out(taxonomy, rh.HoldoutRequest("species"), genome_records=("NC_000001.1",))[0]
        assert "BGC0000006.1" not in _held_out(taxonomy, rh.HoldoutRequest("species"), genome_records=("AY838877.1",))[0]

    def test_a_taxon_asked_leaves_out_its_lineage_and_a_mode_is_not_needed(self, taxonomy):
        kept, tally, flt = _held_out(taxonomy, rh.HoldoutRequest("none", (SPECIES_GAMMA,)))
        assert kept == ["BGC0000001.5", "BGC0000002.3", "BGC0000004.2", "BGC0000005.1"]  # both entries of Otherus gamma are out (the second by its taxid alone, on no record of the genome)
        assert tally.removed == {"taxon_relation": 0, "excluded_taxon": 2, "neighbour": 0}
        assert tally.kept_taxon_not_assessed == 1  # the entry with no taxid cannot be placed in the asked taxon: kept and counted
        assert [t["taxid"] for t in flt.record(tally)["excluded_taxa"]] == [SPECIES_GAMMA]

    def test_no_neighbour_rule_applies_to_a_row_that_has_no_identity(self, taxonomy):
        """A KnownClusterBlast hit carries no per-hit identity: a mode that removes DIAMOND hits at 95 % identity removes no row for it (the record says why)."""
        kept, _, flt = _held_out(taxonomy, rh.HoldoutRequest("species"), rows=[_row("BGC0000003.1", similarity_one_to_one=99, identity=99.9, pident=99.9)])
        assert kept == ["BGC0000003.1"]
        record = flt.kcb_record(rh.HoldoutTally())
        assert record["neighbour_min_identity"] is None and "no per-hit identity" in record["neighbour_rule"]

    def test_the_verdict_is_the_taxon_verdict_of_the_diamond_rule_for_every_relation_and_taxon(self, taxonomy):
        """One rule: ``kcb_verdict`` is ``taxon_verdict`` on (relation code, taxid), the verdict the DIAMOND path takes before its neighbour rule. Every request against every relation and a taxon in and out of the lineage."""
        ctx = context(taxonomy)
        for request in (rh.HoldoutRequest("species"), rh.HoldoutRequest("genus"), rh.HoldoutRequest("none", (SPECIES_GAMMA,)), rh.HoldoutRequest("species", (SPECIES_BETA,))):
            flt = rh.HoldoutFilter(request, ctx, taxonomy)
            for code in (*taxrel.RELATIONS, taxrel.NOT_ASSESSED):
                for taxid in (None, STRAIN_X1, SPECIES_BETA, SPECIES_GAMMA):
                    assert flt.kcb_verdict({"taxon_relation": code, "entry_taxid": taxid}) == flt.taxon_verdict(code, taxid)
                    meta = {"taxon_id": taxid} if taxid else {}
                    found, taxon = ctx.relation(meta, 0.5, 0.9, 0.9)  # a mid identity: no neighbour, no R0
                    assert flt.verdict(meta, {"pident": 50.0, "qcovhsp": 90.0, "scovhsp": 90.0}) == flt.taxon_verdict(found.code, taxon.taxid)
        flt = rh.HoldoutFilter(rh.HoldoutRequest("species"), ctx, taxonomy)
        assert flt.kcb_verdict({}) == (None, True)  # a row that records no relation is not assessed: it stays, counted

    def test_a_row_that_is_not_a_hit_or_has_no_accession_is_untouched(self, taxonomy):
        other = SimpleNamespace(feature_type="mibig_entry_similarity", qualifiers={"accession": "BGC0000001"}, bgc_id=BGC_1)
        bare = _row("BGC0000001.5")
        bare.qualifiers["accession"] = ""
        ctx = context(taxonomy)
        flt = rh.HoldoutFilter(rh.HoldoutRequest("species"), ctx, taxonomy)
        tally = rh.HoldoutTally()
        kept = kcb.hold_out_rows([other, bare], flt, _catalog(), TaxonomyRelations(ctx), None, None, tally)
        assert kept == [other, bare] and tally.hits_read == 0

    def test_the_record_is_the_reference_records_with_the_knownclusterblast_database_and_names_the_analog_hit(self, taxonomy):
        _, tally, flt = _held_out(taxonomy, rh.HoldoutRequest("species"))
        record = flt.kcb_record(tally, 1)
        assert record["applied"] is True and record["databases"] == ["knownclusterblast"] and record["bgcs_left_without_a_row"] == 1
        assert record["tally"]["hits_read"] == 6 and record["tally"]["hits_removed_by_database"] == {"knownclusterblast": 2}
        assert record["excluded_taxon_relations"] == ["R0", "R1", "R2"] and record["genome_taxon"]["taxid"] == STRAIN_X1
        assert record["method"] == "funsuite-heuristic:reference-holdout" and record["rule_version"] == "2"
        # what is not held out names Chemical Structure's analog hit and BGC Mining's own hits
        text = " ".join(record["not_held_out"])
        assert "analog hit" in text and "mibig_top_hit" in text and "NOT held out" in text
        assert "lower bound" in " ".join(record["limits"])
        assert set(record) >= set(flt.record(tally)) - {"databases", "when", "limits", "neighbour_min_identity", "search_depth", "search_depth_means", "rows_limit"}
        # a KnownClusterBlast row is no DIAMOND hit: no depth, no table that could be full
        assert not {"search_depth", "rows_limit"} & set(record) and "exact" not in record["tally"] and "possibly_depleted" not in record["tally"]


# ---------------------------------------------------------------------------------------------------------------------
# in the runner: the tables, the analogue and curated_match


class _FakeGenome:
    resolved = True
    name = "Fictomyces alpha X1"
    taxid = STRAIN_X1
    rank = "strain"
    source = "test"
    reason = None


class _FakeRelationContext:
    sample = _FakeGenome()
    provenance = {"snapshot_date": "2000-01-01"}

    def record(self) -> dict[str, Any]:
        return {"genome_taxon": {"taxid": STRAIN_X1}}


class _FakeTaxonomy:
    def close(self) -> None:
        pass


#: what ``kit.FixedRelations`` says of each entry's taxid: 1000 R2 (same species), 1003 R5
ENTRY_CATALOG = kit.catalog(
    mibig=[
        kit.mibig_entry("BGC9000001", [kit.PKS, kit.OMT, kit.OMT], taxid=1000),  # the genome's species: R2, held out by `species`
        kit.mibig_entry("BGC9000002", [kit.PKS, kit.OMT, kit.OMT], taxid=1003),  # another order: R5, stays
    ]
)


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(cma, "load_catalog", lambda *a, **k: ENTRY_CATALOG)
    monkeypatch.setattr(cma.Taxonomy, "open_installed", classmethod(lambda cls: _FakeTaxonomy()))
    monkeypatch.setattr(cma.taxrel.RelationContext, "build", classmethod(lambda cls, taxonomy, sample, *a, **k: _FakeRelationContext()))
    monkeypatch.setattr(cma, "TaxonomyRelations", lambda context: kit.FixedRelations())


@pytest.fixture
def registry():
    saved = dict(ANNOTATORS)
    ANNOTATORS.clear()
    yield ANNOTATORS
    ANNOTATORS.clear()
    ANNOTATORS.update(saved)


def _kcb_fields(accession: str, similarity: int) -> dict[str, Any]:
    return {
        "tool": "antismash",
        "tool_version": "8.0.4",
        "method": "upstream:antismash-knownclusterblast@8.0.4",
        "db_name": "MIBiG",
        "db_version": "5.0rc1 (pre-release)",
        "feature_type": "mibig_hit",
        "feature_id": f"MIBiG:{accession.partition('.')[0]}",
        "feature_label": "testoxin",
        "score": float(similarity),
        "score_kind": "kcb_similarity_percent",
        "evidence_class": "imported_tool_output",
        "level_hint": "E4",
        "qualifiers": {"accession": accession, "label_eligible": True, "similarity_one_to_one": similarity, "ref_genes_total": 5, "ref_genes_matched": 4, "source": "antismash"},
    }


class StandInContextIngest(Annotator):
    """``context_ingest``'s id: two ``mibig_hit`` rows for the first BGC (the better one to the genome's own species) and one for the second."""

    name = "context_ingest"
    tool = "standin"
    bgc_rows = True

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        return AnnotatorDescription(tool_version="1.0", version_source="live")

    def annotate(self, proteins, workdir, context):
        return {p.seq_key: [] for p in proteins}

    def annotate_bgcs(self, bgcs, workdir, context):
        rows = {BGC_1: [_kcb_fields("BGC9000001.5", 95), _kcb_fields("BGC9000002.1", 60)], BGC_2: [_kcb_fields("BGC9000001.5", 70)]}
        return {bgc.bgc_id: list(rows.get(bgc.bgc_id, [])) for bgc in bgcs}


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    return _write_tree(tmp_path)


def _run(sample: Path, request: rh.HoldoutRequest | None, registry, *, with_curated_match: bool = True):
    registry[StandInContextIngest.name] = StandInContextIngest
    annotators: list[Annotator] = [StandInContextIngest()]
    if with_curated_match:
        registry[cma.CuratedMatchAnnotator.name] = cma.CuratedMatchAnnotator
        annotators.append(cma.CuratedMatchAnnotator())
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, annotators, cpus=2, reference_holdout=request)


def _table(sample: Path) -> list[dict[str, str]]:
    with (sample / "bgc_annotate" / "evidence" / "context_ingest.bgc.tsv").open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def _rows_of(sample: Path) -> set[tuple[str, str]]:
    return {(r["bgc_id"], r["feature_id"]) for r in _table(sample)}


class TestInTheRunner:
    def test_production_keeps_every_row_and_records_no_hold_out(self, sample: Path, registry, world) -> None:
        report = _run(sample, None, registry)
        assert _rows_of(sample) == {(BGC_1, "MIBiG:BGC9000001"), (BGC_1, "MIBiG:BGC9000002"), (BGC_2, "MIBiG:BGC9000001")}
        summary = report.metadata["annotator_summaries"]["context_ingest"]
        assert "mibig_hit_holdout" not in summary and summary["mibig_hit_taxon_relation"]["rows"] == 3
        first = next(b for b in report.bgcs if b.bgc_id == BGC_1)
        assert first.mibig_analogue.status == "chosen" and first.mibig_analogue.analogue.accession.startswith("BGC9000001")  # the better hit, to the genome's own species, is the analogue
        before = (sample / "bgc_annotate" / "evidence" / "context_ingest.bgc.tsv").read_bytes()
        _run(sample, rh.HoldoutRequest(), registry)  # the default request is production
        assert (sample / "bgc_annotate" / "evidence" / "context_ingest.bgc.tsv").read_bytes() == before

    def test_species_hold_out_leaves_the_excluded_entrys_rows_out_of_the_tables_the_analogue_and_curated_match(self, sample: Path, registry, world) -> None:
        report = _run(sample, rh.HoldoutRequest("species"), registry)
        # the entry of the genome's species (R2) is out of both BGCs; the other order's entry stays
        assert _rows_of(sample) == {(BGC_1, "MIBiG:BGC9000002")}
        first = next(b for b in report.bgcs if b.bgc_id == BGC_1)
        assert first.mibig_analogue.status == "chosen" and first.mibig_analogue.analogue.accession.startswith("BGC9000002")  # chosen among the rows that stay
        assert all(row.feature_id != "MIBiG:BGC9000001" for row in first.context_rows.values())
        second = next(b for b in report.bgcs if b.bgc_id == BGC_2)
        assert second.mibig_analogue.analogue is None and second.mibig_analogue.judged["knownclusterblast"] == 0 and not [r for r in second.context_rows.values() if r.feature_type == "mibig_hit"]
        # the record: same tally as T441 (a)'s
        record = report.metadata["annotator_summaries"]["context_ingest"]["mibig_hit_holdout"]
        assert record["applied"] is True and record["mode"] == "species" and record["databases"] == ["knownclusterblast"]
        assert record["tally"]["hits_read"] == 3 and record["tally"]["hits_removed"] == 2
        assert record["tally"]["hits_removed_by_reason"] == {"taxon_relation": 2, "excluded_taxon": 0, "neighbour": 0}
        assert record["tally"]["queries_with_a_removed_hit"] == 2 and record["bgcs_left_without_a_row"] == 1  # BGC_2 lost its only row
        assert any("analog hit" in line for line in record["not_held_out"])
        # the stamp of the rows that stay is unchanged, and the report names the request
        assert report.metadata["annotator_summaries"]["context_ingest"]["mibig_hit_taxon_relation"]["rows"] == 3
        assert report.metadata["reference_holdout"] == {"mode": "species", "exclude_reference_taxon": [], "search_depth": 25}

    def test_curated_match_does_not_read_the_rows_a_hold_out_removed(self, sample: Path, registry, world, monkeypatch) -> None:
        seen: list[set[str]] = []
        original = cma.decide_bgc

        def spy(bgc, rows, **kwargs):
            seen.append({str(r.qualifiers.get("accession")) for r in rows if r.feature_type == "mibig_hit"})
            return original(bgc, rows, **kwargs)

        monkeypatch.setattr(cma, "decide_bgc", spy)
        _run(sample, None, registry)
        assert seen[-2:] == [{"BGC9000001.5", "BGC9000002.1"}, {"BGC9000001.5"}]
        _run(sample, rh.HoldoutRequest("species"), registry)
        assert seen[-2:] == [{"BGC9000002.1"}, set()]
        summary = json.loads((sample / "bgc_annotate" / "bgc_annotate.json").read_text(encoding="utf-8"))["metadata"]["annotator_summaries"]["curated_match"]
        assert "mibig_hit_holdout" in json.dumps(summary["reference_holdout"])

    def test_a_taxon_asked_leaves_out_by_the_entrys_taxon(self, sample: Path, registry, world, monkeypatch) -> None:
        """``--exclude-reference-taxon`` without a mode: the hold-out filter needs the taxonomy's lineage of the taxid, here a stand-in that puts taxid 1003 under the asked taxid 77."""

        class Lineage:
            found = True
            taxid = 77
            taxon = SimpleNamespace(name="Asked taxon", rank="genus")

            def __init__(self, taxid: int) -> None:
                self.nodes = [SimpleNamespace(taxid=77)] if taxid == 1003 else [SimpleNamespace(taxid=taxid)]

        class Taxonomy(_FakeTaxonomy):
            def lineage(self, taxid: int) -> Lineage:
                return Lineage(int(taxid))

        monkeypatch.setattr(cma.Taxonomy, "open_installed", classmethod(lambda cls: Taxonomy()))
        report = _run(sample, rh.HoldoutRequest("none", (77,)), registry)
        assert _rows_of(sample) == {(BGC_1, "MIBiG:BGC9000001"), (BGC_2, "MIBiG:BGC9000001")}  # BGC9000002 (taxid 1003) is in the asked taxon
        record = report.metadata["annotator_summaries"]["context_ingest"]["mibig_hit_holdout"]
        assert record["tally"]["hits_removed_by_reason"] == {"taxon_relation": 0, "excluded_taxon": 1, "neighbour": 0} and record["excluded_taxa"][0]["taxid"] == 77

    def test_without_curated_match_the_hold_out_cannot_be_applied_and_the_record_says_so(self, sample: Path, registry, world) -> None:
        report = _run(sample, rh.HoldoutRequest("species"), registry, with_curated_match=False)
        assert _rows_of(sample) == {(BGC_1, "MIBiG:BGC9000001"), (BGC_1, "MIBiG:BGC9000002"), (BGC_2, "MIBiG:BGC9000001")}  # nothing was removed
        record = report.metadata["annotator_summaries"]["context_ingest"]["mibig_hit_holdout"]
        assert record["applied"] is False and "curated_match did not finish" in record["reason"] and "tally" not in record
