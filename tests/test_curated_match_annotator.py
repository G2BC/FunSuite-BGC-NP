"""BGC Annotate: the ``curated_match`` annotator in the runner, and reconciliation's use of its rows (T600; ``docs/bgc_annotate.md`` §31, decision 52).

Stand-ins only (no installation, no tool): a ``reference_homology`` that writes the ``funbgcs_entry_similarity`` rows of a tiny synthetic curated world
(``tests/curated_match_testkit.py``), a ``context_ingest`` that writes none, the real ``curated_match`` over a synthetic catalog and a fake taxonomy. They check what the
runner hands an annotator that reads BGC rows (``reads_bgc_rows``: the rows and the summary of the annotators that FINISHED in the step run), what a BGC's summary says when
the lookup happened (``searched``, the label, ``known_cluster`` following it), when it did not (``not_searched`` with the recorded reason, never ``no_reference_match``) and what an
older report holds (nothing).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest

import curated_match_testkit as kit
from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, Annotator, AnnotatorContext, AnnotatorDescription, register_annotator
from funsuite_bgc_np.bgc_annotate import curated_match as cm
from funsuite_bgc_np.bgc_annotate import curated_match_annotator as cma
from funsuite_bgc_np.consolidation.models import BgcAnnotationSummary, bgc_annotation_export_facts
from funsuite_bgc_np.setup_tools import required_tools_for_step

# the runner's helpers (a synthetic results tree, the BGC ids, a run and the report read back)
from test_annotation_runner import BGC_1, BGC_2, _report, _run, _write_tree


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    return _write_tree(tmp_path)


@pytest.fixture
def registry():
    """The annotator registry, emptied for the test and restored after it (as ``test_annotation_runner.py``'s): the stand-ins and the real ``curated_match`` are the annotators."""
    saved = dict(ANNOTATORS)
    ANNOTATORS.clear()
    yield ANNOTATORS
    ANNOTATORS.clear()
    ANNOTATORS.update(saved)

CATALOG = kit.catalog(
    mibig=[kit.mibig_entry("BGC9000001", [kit.PKS, kit.OMT, kit.OMT])],
    funbgcs=[kit.funbgcs_cluster("FBGC90001", [kit.PKS, kit.OMT, kit.OMT])],
    crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001", shared=3, funbgcs_genes=3, mibig_genes=3)],
    compounds=[kit.compound("testoxin", inchikey="AAAAAAAAAAAAAA-BBBBBBBBBB-N", sources=["mibig:BGC9000001", "funbgcs:FBGC90001"])],
)
TAGS_1 = ("TST_0001", "TST_0002", "TST_0003")


class _Genome:
    resolved = True
    name = "Aspergillus testus"
    taxid = 1000
    reason = None


class _FakeRelationContext:
    sample = _Genome()
    provenance = {"snapshot_date": "2000-01-01"}

    def record(self) -> dict[str, Any]:
        return {"genome_taxon": {"taxid": 1000}}


class _FakeTaxonomy:
    def close(self) -> None:
        pass


@pytest.fixture
def fake_world(monkeypatch: pytest.MonkeyPatch):
    """The real ``curated_match`` annotator over a synthetic catalog and a fake taxonomy."""
    monkeypatch.setattr(cma, "load_catalog", lambda *a, **k: CATALOG)
    monkeypatch.setattr(cma.Taxonomy, "open_installed", classmethod(lambda cls: _FakeTaxonomy()))
    monkeypatch.setattr(cma.taxrel.RelationContext, "build", classmethod(lambda cls, taxonomy, sample, *a, **k: _FakeRelationContext()))
    monkeypatch.setattr(cma, "TaxonomyRelations", lambda context: kit.FixedRelations())


def _funbgcs_row_fields(tags: tuple[str, ...]) -> dict[str, Any]:
    row = kit.funbgcs_row("FBGC90001", [(tag, index, 0.99) for index, tag in enumerate(tags, start=1)], 3)
    return {
        "tool": "funsuite",
        "tool_version": "0.1.0",
        "method": "funsuite-heuristic:funbgcs-entry-coverage",
        "db_name": "funbgcs",
        "db_version": kit.RELEASE_FUNBGCS,
        "feature_type": "funbgcs_entry_similarity",
        "feature_id": "funbgcs:FBGC90001",
        "feature_label": row["feature_label"],
        "score": 100.0,
        "score_kind": "funbgcs_entry_one_to_one_percent",
        "evidence_class": "sequence_similarity",
        "level_hint": "E4",
        "qualifiers": row["qualifiers"],
    }


class StandInReferenceHomology(Annotator):
    """``reference_homology``'s id: one ``funbgcs_entry_similarity`` BGC row for the first BGC (derived like the real one's, so it is never cached) and the summary the real
    one writes (``derived`` for each entry source)."""

    name = "reference_homology"
    tool = "standin"
    derives_bgc_rows = True
    fail = False
    derived = True

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        if self.fail:
            raise RuntimeError("the stand-in reference_homology fails")
        return AnnotatorDescription(tool_version="1.0", version_source="live")

    def annotate(self, proteins, workdir, context):
        return {p.seq_key: [] for p in proteins}

    def derive_bgc_rows(self, rows, bgcs, context):
        return {bgc.bgc_id: ([_funbgcs_row_fields(TAGS_1)] if bgc.bgc_id == BGC_1 else []) for bgc in bgcs}

    def finish(self, description, rows, context):
        flag = {"derived": self.derived}
        from dataclasses import replace

        return replace(description, summary={"mibig_entry_similarity": dict(flag), "funbgcs_entry_similarity": dict(flag)})


class StandInContextIngest(Annotator):
    """``context_ingest``'s id: it writes no BGC row (``bgc_rows``): it only ran."""

    name = "context_ingest"
    tool = "standin"
    bgc_rows = True

    def describe(self, context):
        return AnnotatorDescription(tool_version="1.0", version_source="live")

    def annotate(self, proteins, workdir, context):
        return {p.seq_key: [] for p in proteins}

    def annotate_bgcs(self, bgcs, workdir, context):
        return {}


def _provide(registry: dict, **provider: Any) -> list[Annotator]:
    reference = type("Reference", (StandInReferenceHomology,), dict(provider))
    registry[reference.name] = reference
    registry[StandInContextIngest.name] = StandInContextIngest
    registry[cma.CuratedMatchAnnotator.name] = cma.CuratedMatchAnnotator
    return [StandInContextIngest(), reference(), cma.CuratedMatchAnnotator()]


class TestTheAnnotatorIsBuilt:
    def test_it_is_a_default_annotator_that_reads_bgc_rows_runs_no_tool_and_needs_the_tables(self) -> None:
        from funsuite_bgc_np.bgc_annotate import default_annotator_names

        cls = ANNOTATORS["curated_match"]
        assert default_annotator_names()[-1] == "curated_match" and "curated_match" in ANNOTATORS  # the vocabulary's order, not the registry's (tests clear and refill it)
        assert cls.reads_bgc_rows == ("reference_homology", "context_ingest") and cls.derives_bgc_rows is True and cls.tool == "funsuite"
        assert required_tools_for_step("bgc_annotate", annotators=["curated_match"]) == ["taxdump", "curated_bgc"]
        vocab = vocabulary()
        assert tuple(int(part) for part in vocab.version.split(".")) >= (1, 23, 0) and "curated_match" in vocab.annotators  # a later card moves it on
        assert vocab.feature_types["curated_match"].scopes == ("bgc",)

    def test_an_annotator_cannot_read_the_bgc_rows_of_one_that_runs_after_it_or_of_reconciliation(self, registry) -> None:
        late = type("Late", (StandInContextIngest,), {"name": "reference_homology", "reads_bgc_rows": ("contp",)})
        with pytest.raises(ValueError, match="reads the BGC rows of contp, which runs after it"):
            register_annotator(late)
        odd = type("Odd", (StandInContextIngest,), {"name": "contp", "reads_bgc_rows": ("annotation_reconcile",)})
        with pytest.raises(ValueError, match="no annotator that writes evidence"):
            register_annotator(odd)


class TestTheLookupInTheRunner:
    def test_a_searched_bgc_has_the_label_the_record_and_a_known_cluster_that_follows_it(self, sample: Path, registry, fake_world) -> None:
        report = _run(sample, _provide(registry))
        summaries = {bgc.bgc_id: bgc for bgc in report.bgcs}
        first = summaries[BGC_1]
        assert first.curated_match_lookup.state == "searched" and first.curated_match_lookup.inputs == {"mibig": True, "funbgcs": True, "knownclusterblast": True}
        assert first.curated_match.label == "S1" and first.curated_match.known_cluster == "curated_match"
        assert first.curated_match.best.record_id == "FBGC90001" and first.curated_match.best.source_labels == {"mibig": None, "funbgcs": "S1"}
        assert first.curated_match.best.compounds[0].name == "testoxin" and first.curated_match.rule_version == "4"
        # a BGC that no entry matched was searched too: no record, and no claim of novelty
        second = summaries[BGC_2]
        assert second.curated_match_lookup.state == "searched" and second.curated_match.label is None and second.curated_match.known_cluster == "no_reference_match"
        # the tool run is the annotator's own, with the databases it read
        runs = {run.annotator: run for run in report.tool_runs}
        assert runs["curated_match"].status == "done" and runs["curated_match"].tool == "funsuite"
        assert {database.name for database in runs["curated_match"].databases} == {"curated_bgc/mibig_entries.jsonl", "curated_bgc/funbgcs_clusters.jsonl", "curated_bgc/crosswalk.tsv", "curated_bgc/compounds.tsv"}
        # the report's summary of the annotator and its evidence table
        summary = report.metadata["annotator_summaries"]["curated_match"]
        assert summary["records_by_label"] == {"S1": 1, "S2": 0, "S3": 0, "S4": 0} and summary["rule"]["rule_version"] == "4"
        assert summary["inputs"] == {"reference_homology": True, "context_ingest": True, "mibig": True, "funbgcs": True}
        assert summary["records_by_label_basis"] == {"thresholds": 1, "own_strain_near_identical": 0} and summary["own_strain_records_by_bgc"] == {}  # T737
        assert summary["rule"]["s1"]["own_strain"]["taxon_relations"] == ["R0", "R1"]
        table = sample / "bgc_annotate" / "evidence" / "curated_match.bgc.tsv"
        with table.open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        assert [(r["bgc_id"], r["feature_type"], r["feature_id"], r["method"], r["level_hint"]) for r in rows] == [(BGC_1, "curated_match", "curated_match:FBGC90001", "funsuite-heuristic:curated-match", "E4")]
        assert not (sample / "bgc_annotate" / "evidence" / "curated_match.tsv").exists() or (sample / "bgc_annotate" / "evidence" / "curated_match.tsv").read_text().count("\n") == 1  # no gene row

    def test_the_summary_survives_the_report_and_the_exports_carry_the_label(self, sample: Path, registry, fake_world) -> None:
        _run(sample, _provide(registry))
        report = _report(sample)  # read back from disk: the contract validates
        first = next(bgc for bgc in report.bgcs if bgc.bgc_id == BGC_1)
        assert isinstance(first, BgcAnnotationSummary) and first.curated_match.best.label == "S1"
        facts = bgc_annotation_export_facts(first)
        assert facts["annotation_curated_match"] == "FBGC90001" and facts["annotation_curated_match_label"] == "S1" and facts["annotation_curated_match_known_cluster"] == "curated_match"
        second = next(bgc for bgc in report.bgcs if bgc.bgc_id == BGC_2)
        facts = bgc_annotation_export_facts(second)
        assert "annotation_curated_match" not in facts and facts["annotation_curated_match_known_cluster"] == "no_reference_match"

    def test_the_rows_are_derived_on_every_run_and_never_cached(self, sample: Path, registry, fake_world) -> None:
        _run(sample, _provide(registry))
        table = sample / "bgc_annotate" / "evidence" / "curated_match.bgc.tsv"
        first = table.read_text(encoding="utf-8")
        report = _run(sample, _provide(registry))  # the second run is served from the caches of the protein chunks, and the rows are made again
        assert table.read_text(encoding="utf-8") == first
        assert {run.annotator: run.status for run in report.tool_runs}["curated_match"] == "done"

    def test_the_hand_over_gives_only_what_finished_in_this_step_run(self, sample: Path, registry, fake_world) -> None:
        handed: list[tuple[set[str], set[str]]] = []
        original = cma.CuratedMatchAnnotator.derive_bgc_rows

        def spy(self, rows, bgcs, context):
            handed.append((set(context.bgc_rows), set(context.summaries)))
            return original(self, rows, bgcs, context)

        cma.CuratedMatchAnnotator.derive_bgc_rows = spy  # type: ignore[method-assign]
        try:
            _run(sample, _provide(registry))
            assert handed[-1] == ({"reference_homology", "context_ingest"}, {"reference_homology", "context_ingest"})
            # alone (the earlier run's tables are not read), or after a provider that failed, it is handed nothing of it
            registry["curated_match"] = cma.CuratedMatchAnnotator
            _run(sample, [cma.CuratedMatchAnnotator()])
            assert handed[-1] == (set(), set())
            failing = _provide(registry, fail=True)
            _run(sample, failing)
            assert handed[-1] == ({"context_ingest"}, {"context_ingest"})
        finally:
            cma.CuratedMatchAnnotator.derive_bgc_rows = original  # type: ignore[method-assign]


class TestTheOwnStrainRuleInTheRunner:
    """T737: a FunBGCs entry of the genome's own strain (taxid 1004, R1) of ten genes, three of them matched at 0.99, is S1 by the own-strain rule: the record, the summary, the BGC's
    ``known_cluster`` and the exports all follow the label. The same entry of the genome's species (taxid 1000, R2) is S3."""

    @staticmethod
    def _world(monkeypatch: pytest.MonkeyPatch, taxid: int) -> None:
        catalog = kit.catalog(
            funbgcs=[kit.funbgcs_cluster("FBGC90001", kit.TEN, taxid=taxid)],
            compounds=[kit.compound("testoxin", inchikey="AAAAAAAAAAAAAA-BBBBBBBBBB-N", sources=["funbgcs:FBGC90001"])],
        )
        monkeypatch.setattr(cma, "load_catalog", lambda *a, **k: catalog)
        monkeypatch.setattr(cma.Taxonomy, "open_installed", classmethod(lambda cls: _FakeTaxonomy()))
        monkeypatch.setattr(cma.taxrel.RelationContext, "build", classmethod(lambda cls, taxonomy, sample, *a, **k: _FakeRelationContext()))
        monkeypatch.setattr(cma, "TaxonomyRelations", lambda context: kit.FixedRelations())

    @staticmethod
    def _providers(registry: dict) -> list[Annotator]:
        class ThreeOfTen(StandInReferenceHomology):
            def derive_bgc_rows(self, rows, bgcs, context):
                row = kit.funbgcs_row("FBGC90001", [(tag, index, 0.99) for index, tag in enumerate(TAGS_1, start=1)], 10)
                fields = {**_funbgcs_row_fields(TAGS_1), "feature_label": row["feature_label"], "qualifiers": row["qualifiers"]}
                return {bgc.bgc_id: ([fields] if bgc.bgc_id == BGC_1 else []) for bgc in bgcs}

        registry[ThreeOfTen.name] = ThreeOfTen
        registry[StandInContextIngest.name] = StandInContextIngest
        registry[cma.CuratedMatchAnnotator.name] = cma.CuratedMatchAnnotator
        return [StandInContextIngest(), ThreeOfTen(), cma.CuratedMatchAnnotator()]

    def test_a_same_strain_entry_matched_in_part_is_s1_and_the_record_says_which_rule_labelled_it(self, sample: Path, registry, monkeypatch) -> None:
        self._world(monkeypatch, taxid=1004)
        report = _run(sample, self._providers(registry))
        first = next(bgc for bgc in report.bgcs if bgc.bgc_id == BGC_1)
        best = first.curated_match.best
        assert best.label == "S1" and best.label_basis == "own_strain_near_identical" and first.curated_match.known_cluster == "curated_match"
        source = best.source_records[0]
        assert source.reference_coverage == 0.3 and source.label_waived[0] == "reference_coverage" and "S1" not in source.label_failed
        assert best.rule_version == "4" and [c.name for c in best.compounds] == ["testoxin"]
        summary = report.metadata["annotator_summaries"]["curated_match"]
        assert summary["records_by_label_basis"] == {"thresholds": 0, "own_strain_near_identical": 1}
        assert summary["own_strain_records_by_bgc"] == {BGC_1: ["FBGC90001"]}
        # the BGC-level row (what the next run reads and the web fetches) carries the basis
        table = (sample / "bgc_annotate" / "evidence" / "curated_match.bgc.tsv").read_text(encoding="utf-8")
        assert "own_strain_near_identical" in table

    def test_the_same_entry_of_another_strain_stays_on_the_thresholds(self, sample: Path, registry, monkeypatch) -> None:
        self._world(monkeypatch, taxid=1000)
        report = _run(sample, self._providers(registry))
        best = next(bgc for bgc in report.bgcs if bgc.bgc_id == BGC_1).curated_match.best
        assert best.label == "S3" and best.label_basis == "thresholds"
        assert report.metadata["annotator_summaries"]["curated_match"]["records_by_label_basis"] == {"thresholds": 1, "own_strain_near_identical": 0}


class TestNotSearchedIsNeverNoMatch:
    def test_without_reference_homology_nothing_was_searched_and_no_curated_match_is_said(self, sample: Path, registry, fake_world) -> None:
        registry["curated_match"] = cma.CuratedMatchAnnotator
        report = _run(sample, [cma.CuratedMatchAnnotator()])
        for bgc in report.bgcs:
            assert bgc.curated_match_lookup.state == "not_searched" and bgc.curated_match is None
            assert "made no MIBiG or FunBGCs entry rows" in bgc.curated_match_lookup.reason and bgc.curated_match_lookup.inputs == {"mibig": False, "funbgcs": False, "knownclusterblast": False}
        assert bgc_annotation_export_facts(report.bgcs[0]).get("annotation_curated_match_known_cluster") is None

    def test_a_failed_provider_leaves_the_lookup_unsearched_with_the_decision_still_run(self, sample: Path, registry, fake_world) -> None:
        report = _run(sample, _provide(registry, fail=True))
        assert {run.annotator: run.status for run in report.tool_runs}["reference_homology"] == "failed"
        for bgc in report.bgcs:
            assert bgc.curated_match_lookup.state == "not_searched" and bgc.curated_match is None and bgc.curated_match_lookup.inputs["knownclusterblast"] is True

    def test_the_funbgcs_rows_not_derived_are_a_source_that_did_not_run(self, sample: Path, registry, fake_world) -> None:
        report = _run(sample, _provide(registry, derived=False))
        first = next(bgc for bgc in report.bgcs if bgc.bgc_id == BGC_1)
        assert first.curated_match_lookup.inputs == {"mibig": True, "funbgcs": False, "knownclusterblast": True}
        assert "MIBiG 5.0rc1" in first.curated_match_lookup.reason and "FunBGCs" not in first.curated_match_lookup.reason

    def test_a_annotator_that_was_not_asked_for_is_a_recorded_state_and_says_nothing_of_the_bgc(self, sample: Path, registry, fake_world) -> None:
        registry["curated_match"] = cma.CuratedMatchAnnotator
        reference = type("Reference", (StandInReferenceHomology,), {})
        registry[reference.name] = reference
        report = _run(sample, [reference()])  # curated_match is built and not in the run: a not_requested tool run
        runs = {run.annotator: run for run in report.tool_runs}
        assert runs["curated_match"].status == "not_requested"
        for bgc in report.bgcs:
            assert bgc.curated_match_lookup.state == "not_searched" and bgc.curated_match is None and "did not run" in bgc.curated_match_lookup.reason

    def test_a_report_written_before_the_card_has_no_tool_run_and_so_says_nothing(self) -> None:
        from funsuite_bgc_np.bgc_annotate.curated_match import reconcile_curated_match

        assert reconcile_curated_match([], run=None, inputs={}, entries_judged=0, below_floor=0, hits_judged=False) == (None, None)

    def test_an_older_summary_without_the_two_fields_loads_unchanged_and_exports_nothing_of_them(self) -> None:
        summary = _report_summary_dict()
        del summary["curated_match_lookup"], summary["curated_match"]
        loaded = BgcAnnotationSummary.model_validate(summary)
        assert loaded.curated_match is None and loaded.curated_match_lookup is None
        facts = bgc_annotation_export_facts(loaded)
        assert not any(name.startswith("annotation_curated_match") for name in facts)
        assert "curated_match" not in loaded.model_dump(mode="json", exclude_none=True)

    def test_a_summary_with_a_match_and_no_searched_lookup_is_refused(self) -> None:
        summary = _report_summary_dict()
        summary["curated_match_lookup"] = {**summary["curated_match_lookup"], "state": "not_searched"}
        with pytest.raises(ValueError, match="searched"):
            BgcAnnotationSummary.model_validate(summary)


def _report_summary_dict() -> dict[str, Any]:
    records = cm.decide_bgc(
        kit.bgc(),
        [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6)],
        catalog=kit.catalog(mibig=[kit.mibig_entry("BGC9000001", kit.SIX)]),
        rule=cm.MatchRule.from_defaults(),
        relations=kit.FixedRelations(),
    )
    lookup = cm.lookup_of(searched=True, reason="r", inputs={"mibig": True})
    summary = cm.summary_of(records, cm.MatchRule.from_defaults(), lookup=lookup)
    from funsuite_bgc_np.annotation_contract import vocabulary as vocab

    roles = {role: 0 for role in vocab().roles}
    levels = {level: 0 for level in vocab().levels}
    return {
        "bgc_id": "BGC_001",
        "locus_tags": [],
        "role_counts": roles,
        "level_counts": levels,
        "tailoring_profile": {},
        "tf_families": [],
        "tc_families": [],
        "integrity_fraction": None,
        "unknown_fraction": None,
        "tools_run": [],
        "curated_match_lookup": lookup.model_dump(),
        "curated_match": summary.model_dump(),
        "method": "funsuite-heuristic:annotation-reconcile",
    }


# --------------------------------------------------------------------------- T535 item 2: the MIBiG entry a KnownClusterBlast hit names gets its taxon relation


def _kcb_row_fields(accession: str) -> dict[str, Any]:
    """The BGC row ``context_ingest`` writes for a KnownClusterBlast hit (``mibig_hit``), as the consolidated report's hit becomes it."""
    return {
        "tool": "antismash",
        "tool_version": "8.0.4",
        "method": "upstream:antismash@8.0.4",
        "db_name": "MIBiG",
        "db_version": kit.RELEASE_MIBIG,
        "feature_type": "mibig_hit",
        "feature_id": f"MIBiG:{accession.partition('.')[0]}",
        "feature_label": "testoxin",
        "score": 100.0,
        "score_kind": "kcb_similarity_percent",
        "evidence_class": "imported_tool_output",
        "level_hint": "E4",
        "qualifiers": {"accession": accession, "label_eligible": True, "similarity_one_to_one": 100, "ref_genes_total": 3, "ref_genes_matched": 3, "top_hit": True},
    }


class StandInKcbIngest(StandInContextIngest):
    """``context_ingest`` with one KnownClusterBlast row on the first BGC (to the entry of the synthetic catalog) and one to an entry the catalog does not hold."""

    def annotate_bgcs(self, bgcs, workdir, context):
        return {bgc.bgc_id: ([_kcb_row_fields("BGC9000001.1"), _kcb_row_fields("BGC9000099.2")] if bgc.bgc_id == BGC_1 else []) for bgc in bgcs}


class TestTheKnownClusterBlastRowsGetTheirEntrysTaxon:
    def _providers(self, registry) -> list[Annotator]:
        providers = _provide(registry)
        registry["context_ingest"] = StandInKcbIngest
        return [StandInKcbIngest(), *providers[1:]]

    def test_the_rows_the_table_and_the_analogue_carry_the_relation_and_the_summary_counts_it(self, sample: Path, registry, fake_world) -> None:
        report = _run(sample, self._providers(registry))
        table = sample / "bgc_annotate" / "evidence" / "context_ingest.bgc.tsv"
        with table.open(encoding="utf-8") as handle:
            rows = {r["feature_id"]: r for r in csv.DictReader(handle, delimiter="\t")}
        known = json.loads(rows["MIBiG:BGC9000001"]["qualifiers"])
        # the synthetic catalog's entry is of taxid 1000, which the fake taxonomy calls R2 (the genome's species): non-independent, conspecific, not the genome's own taxid
        assert (known["taxon_relation"], known["non_independent"], known["self_match"], known["conspecific_match"], known["entry_taxid"]) == ("R2", True, False, True, 1000)
        assert known["taxon_relation_method"] == "funsuite-heuristic:taxon-relation" and known["taxonomy_snapshot"] == "2000-01-01" and known["entry_taxid_source"] == "curated_mibig_entry"
        unknown = json.loads(rows["MIBiG:BGC9000099"]["qualifiers"])
        assert (unknown["taxon_relation"], unknown["taxon_relation_basis"], unknown["non_independent"], unknown["self_match"]) == ("not_assessed", "entry_not_in_curated_table", None, None)
        summary = report.metadata["annotator_summaries"]["context_ingest"]["mibig_hit_taxon_relation"]
        assert summary["stamped"] is True and summary["rows"] == 2 and summary["rows_by_relation"] == {"R2": 1, "not_assessed": 1}
        assert summary["rows_non_independent"] == 1 and summary["rows_conspecific_match"] == 1 and summary["entries_not_in_curated_table"] == ["BGC9000099"]
        # reconciliation chose the analogue from the same rows: KnownClusterBlast's hit carries the relation (the entry of the catalog is eligible; the other row is not)
        first = next(bgc for bgc in report.bgcs if bgc.bgc_id == BGC_1)
        hits = [first.mibig_analogue.analogue, *first.mibig_analogue.alternatives]
        (kcb_hit,) = [hit for hit in hits if hit.source == "knownclusterblast" and hit.accession == "BGC9000001.1"]
        assert (kcb_hit.taxon_relation, kcb_hit.non_independent) == ("R2", True)

    def test_an_entry_curated_on_a_record_of_the_genome_is_its_own_cluster_t731(self, sample: Path, registry, fake_world, monkeypatch: pytest.MonkeyPatch) -> None:
        """The runner hands the stamp the scaffolds of the scope's BGCs (``NC_TEST.1`` here): an entry whose locus is that record, version aside, is R0 and a self-match."""
        own = kit.catalog(
            mibig=[kit.mibig_entry("BGC9000001", [kit.PKS, kit.OMT, kit.OMT], locus="NC_TEST.2")],
            funbgcs=[kit.funbgcs_cluster("FBGC90001", [kit.PKS, kit.OMT, kit.OMT])],
            crosswalk=[kit.crosswalk_row("FBGC90001", "BGC9000001", shared=3, funbgcs_genes=3, mibig_genes=3)],
            compounds=[kit.compound("testoxin", inchikey="AAAAAAAAAAAAAA-BBBBBBBBBB-N", sources=["mibig:BGC9000001", "funbgcs:FBGC90001"])],
        )
        monkeypatch.setattr(cma, "load_catalog", lambda *a, **k: own)
        report = _run(sample, self._providers(registry))
        with (sample / "bgc_annotate" / "evidence" / "context_ingest.bgc.tsv").open(encoding="utf-8") as handle:
            rows = {r["feature_id"]: r for r in csv.DictReader(handle, delimiter="\t")}
        known = json.loads(rows["MIBiG:BGC9000001"]["qualifiers"])
        assert (known["taxon_relation"], known["taxon_relation_basis"], known["non_independent"], known["self_match"], known["self_match_basis"]) == ("R0", "same_locus_record", True, True, "same_locus_record")
        assert known["same_locus_record"] == [{"entry_locus": "NC_TEST.2", "genome_record": "NC_TEST.1"}] and known["taxon_relation_by_taxa"]["relation"] == "R2"
        summary = report.metadata["annotator_summaries"]["context_ingest"]["mibig_hit_taxon_relation"]
        assert summary["rows_self_match"] == 1 and summary["rows_self_match_same_locus_record"] == 1 and summary["rule_version"] == "2"
        first = next(bgc for bgc in report.bgcs if bgc.bgc_id == BGC_1)
        (kcb_hit,) = [h for h in [first.mibig_analogue.analogue, *first.mibig_analogue.alternatives] if h.source == "knownclusterblast" and h.accession == "BGC9000001.1"]
        assert (kcb_hit.taxon_relation, kcb_hit.non_independent) == ("R0", True)

    def test_without_curated_match_the_rows_are_left_as_they_were_and_the_summary_says_why(self, sample: Path, registry, fake_world) -> None:
        registry["context_ingest"] = StandInKcbIngest
        report = _run(sample, [StandInKcbIngest()])
        with (sample / "bgc_annotate" / "evidence" / "context_ingest.bgc.tsv").open(encoding="utf-8") as handle:
            qualifiers = [r["qualifiers"] for r in csv.DictReader(handle, delimiter="\t")]
        assert qualifiers and not any("taxon_relation" in q for q in qualifiers)
        summary = report.metadata["annotator_summaries"]["context_ingest"]["mibig_hit_taxon_relation"]
        assert summary["stamped"] is False and "curated_match did not finish" in summary["reason"]

    def test_a_cached_run_is_stamped_again_and_the_cache_holds_what_the_annotator_wrote(self, sample: Path, registry, fake_world) -> None:
        _run(sample, self._providers(registry))
        report = _run(sample, self._providers(registry))  # the second run is served from the caches of the annotators that cache
        with (sample / "bgc_annotate" / "evidence" / "context_ingest.bgc.tsv").open(encoding="utf-8") as handle:
            assert sum("taxon_relation" in r["qualifiers"] for r in csv.DictReader(handle, delimiter="\t")) == 2
        assert report.metadata["annotator_summaries"]["context_ingest"]["mibig_hit_taxon_relation"]["rows"] == 2
        chunks = sorted((sample / "bgc_annotate" / "cache" / "context_ingest").rglob("*.json"))
        assert chunks and not any("taxon_relation" in path.read_text(encoding="utf-8") for path in chunks)  # never in a cache

