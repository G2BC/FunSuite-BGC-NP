"""T602: the join of Chemical Structure and BGC Annotate (board decision 68 D-C1 and D-C2; the user's decision of 2026-10-31, "join after both").

Tiny SYNTHETIC records (the curated match records of ``tests/test_curated_match_facts.py``'s six-gene entry, a one-gene prediction, two-line JSON reports in ``tmp_path``): no tool, no
installation, no network, each test far under a second. What is pinned: the basis of each BGC and the reason, the curated structures and their origin, the curated substrate calls and
the architecture check that decides them, the benchmark table, that Chemical Structure's report serialises exactly as before, the stale-join refusal, and the order of the steps in
the command, the Snakemake DAG and the web runner (the new edge of T349 is deliberate).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import curated_match_testkit as kit
from funsuite_bgc_np import curated_join as cj
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.bgc_annotate import curated_match as cm
from funsuite_bgc_np.consolidation.models import (
    ChemicalStructureReport,
    CuratedMatchRecord,
    StructureOfRecord,
    StructureOfRecordEntry,
    StructureOfRecordReport,
    TierAStructurePrediction,
)
from test_curated_match_facts import RULE, _record

REPO_ROOT = Path(__file__).resolve().parent.parent
LOOKUP = cm.lookup_of(searched=True, reason="judged", inputs={"mibig": True})


def _prediction(smiles: str | None = "CCN", *, bgc_id: str = "BGC_001", domains: list[tuple[str, str, int, int]] | None = None, **extra: Any) -> TierAStructurePrediction:
    """A prediction with A domains ``(domain_id, locus_tag, start, strand)``."""
    return TierAStructurePrediction.model_validate(
        {
            "bgc_id": bgc_id,
            "consensus_class": "NRPS",
            "status": "Eligible - Processed",
            "predicted_structure_smiles": smiles,
            "structure_route": "A_ASSEMBLE" if smiles else "B_CLASS",
            "a_domains": [
                {"domain_id": d, "locus_tag": tag, "domain_type": "A", "start": start, "end": start + 900, "strand": strand, "tool": "antiSMASH_NRPSPredictor"}
                for d, tag, start, strand in (domains or [])
            ],
            **extra,
        }
    )


def _summary(*records: CuratedMatchRecord, lookup: Any = LOOKUP, with_rows: bool = True) -> Any:
    """What the join reads of BGC Annotate's summary: the lookup, the curated match, and the BGC-level rows that hold the whole records."""
    match = cm.summary_of(list(records), RULE, lookup=lookup) if records else None
    rows = {
        f"ev{i}": SimpleNamespace(feature_type="curated_match", feature_id=f"curated_match:{r.record_id}", qualifiers={"record": r.model_dump(mode="json")})
        for i, r in enumerate(records)
    }
    return SimpleNamespace(bgc_id="BGC_001", curated_match_lookup=lookup, curated_match=match, context_rows=rows if with_rows else {})


def _s1() -> CuratedMatchRecord:
    return _record(kit.all_pairs(6), with_funbgcs=True)


def _as(record: CuratedMatchRecord, label: str, claim: str) -> CuratedMatchRecord:
    names = {"S1": "same_cluster", "S2": "orthologous_cluster", "S3": "related_partial", "S4": "weak"}
    return record.model_copy(update={"label": label, "label_name": names[label], "claim": claim})


class TestTheBasisOfEachBgc:
    def test_an_s1_match_with_a_structure_is_curated_and_the_prediction_is_superseded(self) -> None:
        of_record, structures, record = cj.decide_structure_of_record(_prediction(), _summary(_s1()))
        assert of_record.basis == "curated" and (of_record.label, of_record.claim) == ("S1", "curated_compound_set")
        assert of_record.compound_names == ["testoxin", "testoxin B"], "every compound is named, structured or not"
        assert of_record.compound_keys == ["testoxin"] and of_record.structure_origins == ["curated:mibig:BGC9000001"]
        (structure,) = structures
        assert (structure.name, structure.smiles, structure.structure_source, structure.label) == ("testoxin", "CCO", "mibig", "S1")
        assert structure.structure_origin == "curated:mibig:BGC9000001" and "S1" in of_record.reason and "benchmark" in of_record.reason
        assert record is not None and record.record_id == "BGC9000001+FBGC90001"

    def test_the_origin_follows_the_source_that_gave_the_structure(self) -> None:
        record = _s1()
        first = record.compounds[0].model_copy(update={"structure_source": "pubchem_name", "sources": ["funbgcs:FBGC90001"]})
        assert cj._origin(first) == "curated:pubchem_name:FBGC90001"
        retired = record.compounds[0].model_copy(update={"structure_source": "mibig_retired", "sources": ["mibig:BGC1", "mibig_retired:BGC0000361"]})
        assert cj._origin(retired) == "curated:mibig_retired:BGC0000361"

    def test_an_s1_match_whose_compounds_have_no_structure_is_not_curated(self) -> None:
        record = _s1()
        bare = record.model_copy(update={"compounds": [c.model_copy(update={"smiles": None, "structure_source": "none"}) for c in record.compounds]})
        of_record, structures, chosen = cj.decide_structure_of_record(_prediction(), _summary(bare))
        assert (of_record.basis, structures, chosen) == ("predicted", [], None)
        assert "none of its compounds (testoxin, testoxin B) has a structure" in of_record.reason and of_record.compound_names == ["testoxin", "testoxin B"]
        assert of_record.compound_keys == [], "a structure is never made up"
        none_of, _, _ = cj.decide_structure_of_record(_prediction(None), _summary(bare))
        assert none_of.basis == "none" and "predicted no structure either" in none_of.reason

    def test_an_s2_match_is_a_curated_analogue_and_the_reversion_of_d_c2_is_not(self) -> None:
        s2 = _as(_s1(), "S2", "curated_analogue")
        of_record, structures, _ = cj.decide_structure_of_record(_prediction(), _summary(s2))
        assert of_record.basis == "curated_analogue" and "analogue" in of_record.reason and "not claimed identical" in of_record.reason
        assert [s.label for s in structures] == ["S2"] and structures[0].claim == "curated_analogue"
        reverted = _as(_s1(), "S2", "analog_of")
        back, no_structures, _ = cj.decide_structure_of_record(_prediction(), _summary(reverted))
        assert back.basis == "predicted" and no_structures == [] and "with the claim analog_of: no curated structure replaces the prediction" in back.reason

    def test_an_s3_match_stores_no_structure(self) -> None:
        s3 = _as(_s1(), "S3", "analog_of")
        of_record, structures, _ = cj.decide_structure_of_record(_prediction(), _summary(s3))
        assert (of_record.basis, structures) == ("predicted", []) and "names and classes only" in of_record.reason and of_record.label == "S3"

    def test_a_bgc_that_was_not_looked_up_says_so_and_no_curated_statement_is_made(self) -> None:
        none_summary = SimpleNamespace(curated_match_lookup=cm.lookup_of(searched=False, reason="reference_homology did not run", inputs={}), curated_match=None, context_rows={})
        of_record, _, _ = cj.decide_structure_of_record(_prediction(), none_summary)
        assert of_record.basis == "predicted" and "was not looked up for this BGC: reference_homology did not run" in of_record.reason
        assert "no curated-match lookup" in cj.decide_structure_of_record(_prediction(), SimpleNamespace(curated_match_lookup=None, curated_match=None, context_rows={}))[0].reason
        assert "no summary" in cj.decide_structure_of_record(_prediction(), None)[0].reason
        assert "no reference that pairs" in cj.decide_structure_of_record(_prediction(), _summary())[0].reason

    def test_a_summary_without_its_rows_has_only_the_thin_copy_and_so_no_structure(self) -> None:
        of_record, structures, _ = cj.decide_structure_of_record(_prediction(), _summary(_s1(), with_rows=False))
        assert of_record.basis == "predicted" and structures == [], "the thin copy has no SMILES: nothing is invented"

    def test_two_records_of_the_label_merge_their_compounds_once(self) -> None:
        first = _s1()
        second = first.model_copy(update={"record_id": "BGC9000002"})
        structures, names = cj.curated_structures_of([first, second], "S1")
        assert [s.key for s in structures] == ["testoxin"] and names == ["testoxin", "testoxin B"]

    def test_the_entry_validator_keeps_the_basis_and_the_flags_consistent(self) -> None:
        with pytest.raises(ValueError, match="names the compounds that have a structure"):
            StructureOfRecord(basis="curated", reason="r", method=cj.METHOD)
        with pytest.raises(ValueError, match="only a curated"):
            StructureOfRecord(basis="predicted", reason="r", compound_keys=["x"], method=cj.METHOD)
        with pytest.raises(ValueError, match="funsuite-heuristic"):
            StructureOfRecord(basis="none", reason="r", method="upstream:x@1")
        plain = StructureOfRecord(basis="none", reason="r", method=cj.METHOD)
        with pytest.raises(ValueError, match="superseded_by_curated"):
            StructureOfRecordEntry(bgc_id="B", structure_of_record=plain, superseded_by_curated=True)


class TestTheCuratedSubstrates:
    def _record_and_prediction(self, domains: list[tuple[str, str, int, int]]) -> tuple[TierAStructurePrediction, CuratedMatchRecord]:
        return _prediction(domains=domains), _s1()

    def test_a_matching_architecture_gives_the_curated_substrates_first(self) -> None:
        prediction, record = self._record_and_prediction([("d1", "G1", 100, 1)])
        calls, architecture = cj.curated_substrate_calls(prediction, record)
        assert architecture is not None and architecture.matched and architecture.curated_a_domains == architecture.predicted_a_domains == 1
        (call,) = calls
        assert (call.domain_id, call.locus_tag, call.module, call.substrate) == ("d1", "G1", "1", "tryptophan")
        assert [s["name"] for s in call.substrates] == ["tryptophan", "alanine"] and call.substrates[0]["smiles"], "MIBiG's substrate SMILES come with the call"
        assert (call.tool, call.score_type, call.rank, call.entry) == ("curated:mibig", "curated", 1, "BGC9000001")
        assert call.evidence_methods == ["Structure-based inference", "ATP-PPi exchange assay"] and call.method == cj.SUBSTRATE_METHOD

    def test_a_different_architecture_gives_no_call_and_says_why(self) -> None:
        prediction, record = self._record_and_prediction([("d1", "G1", 100, 1), ("d2", "G2", 3000, 1)])
        calls, architecture = cj.curated_substrate_calls(prediction, record)
        assert calls == [] and architecture is not None and not architecture.matched
        assert "1 A domain(s) on 1 gene(s) (G1)" in architecture.reason and "2 on 2 (G1, G2)" in architecture.reason

    def test_an_unrecorded_strand_gives_no_call(self) -> None:
        prediction, record = self._record_and_prediction([("d1", "G1", 100, 0)])
        calls, architecture = cj.curated_substrate_calls(prediction, record)
        assert calls == [] and architecture is not None and "strand" in architecture.reason

    def test_the_domains_of_a_minus_strand_gene_are_in_protein_order(self) -> None:
        prediction = _prediction(domains=[("d.1", "G1", 5000, -1), ("d.2", "G1", 4000, -1), ("d.3", "G1", 3000, -1)])
        assert [d.domain_id for d in cj._predicted_a_domains(prediction) or []] == ["d.1", "d.2", "d.3"]
        plus = _prediction(domains=[("p.1", "G1", 3000, 1), ("p.2", "G1", 4000, 1)])
        assert [d.domain_id for d in cj._predicted_a_domains(plus) or []] == ["p.1", "p.2"]

    def test_nothing_to_compare_is_no_architecture_at_all(self) -> None:
        record = _s1()
        assert cj.curated_substrate_calls(_prediction(domains=[]), record) == ([], None)
        assert cj.curated_substrate_calls(None, record) == ([], None)
        assert cj.curated_substrate_calls(_prediction(domains=[("d", "G1", 1, 1)]), _as(record, "S3", "analog_of").model_copy(update={"facts": None})) == ([], None)


class TestTheBenchmark:
    def _report(self, predicted: str, curated: str, **extra: Any) -> tuple[StructureOfRecordReport, ChemicalStructureReport]:
        record = _s1()
        record = record.model_copy(update={"compounds": [record.compounds[0].model_copy(update={"smiles": curated, "formula": None})]})
        prediction = _prediction(predicted, **extra)
        of_record, structures, chosen = cj.decide_structure_of_record(prediction, _summary(record))
        assert chosen is not None
        entry = StructureOfRecordEntry(bgc_id="BGC_001", structure_of_record=of_record, curated_structures=structures, superseded_by_curated=True)
        report = StructureOfRecordReport(
            sample_id="S1", created_at="t", structure_report_sha256="a", annotate_report_sha256="b", entries=[entry], rule_version="5", method=cj.METHOD
        )
        return report, ChemicalStructureReport(sample_id="S1", created_at="t", predictions=[prediction])

    def test_formula_skeleton_and_tanimoto_of_a_pair(self) -> None:
        report, structure = self._report("c1ccccc1O", "c1ccccc1N")  # phenol against aniline: one atom differs
        (row,) = cj.benchmark_rows(report, structure)
        cells = dict(zip(cj.BENCHMARK_COLUMNS, row, strict=True))
        assert (cells["predicted_formula"], cells["curated_formula"], cells["formula_agreement"], cells["skeleton_agreement"]) == ("C6H6O", "C6H7N", "false", "true")
        assert 0.0 < float(cells["tanimoto_morgan"]) < 1.0 and cells["note"] == "" and cells["curated_structure_origin"] == "curated:mibig:BGC9000001"
        same, structure_same = self._report("CCO", "CCO")
        (row_same,) = cj.benchmark_rows(same, structure_same)
        cells_same = dict(zip(cj.BENCHMARK_COLUMNS, row_same, strict=True))
        assert (cells_same["tanimoto_morgan"], cells_same["formula_agreement"], cells_same["skeleton_agreement"]) == ("1.000", "true", ""), "no ring: no skeleton to compare"

    def test_a_fragment_is_listed_and_not_measured(self) -> None:
        completeness = {"status": "partial", "wildcard_atoms": 1, "reason": "incomplete structure: a wildcard atom", "toolkit": "rdkit@test", "method": "funsuite-heuristic:wildcard-atom"}
        report, structure = self._report("[*]CC", "CCO", structure_completeness=completeness)
        (row,) = cj.benchmark_rows(report, structure)
        cells = dict(zip(cj.BENCHMARK_COLUMNS, row, strict=True))
        assert cells["predicted_completeness"] == "partial" and cells["tanimoto_morgan"] == "" and "fragment" in cells["note"]

    def test_a_bgc_without_a_prediction_or_without_a_curated_structure_has_no_row(self) -> None:
        report, structure = self._report("CCO", "CCO")
        structure.predictions[0].predicted_structure_smiles = None
        assert cj.benchmark_rows(report, structure) == []

    def test_the_table_has_the_header_and_one_line_per_row(self, tmp_path: Path) -> None:
        report, structure = self._report("CCO", "CCN")
        path = tmp_path / "t.tsv"
        assert cj.write_benchmark(cj.benchmark_rows(report, structure), path) == 1
        lines = path.read_text(encoding="utf-8").splitlines()
        assert lines[0].split("\t") == list(cj.BENCHMARK_COLUMNS) and len(lines) == 2 and len(lines[1].split("\t")) == len(cj.BENCHMARK_COLUMNS)


def write_join_tree(
    sample_dir: Path, curated: dict[str, str], *, smiles: str | None | dict[str, str | None] = "CCN", structures: dict[str, list[Any]] | None = None
) -> Path:
    """A results tree with Chemical Structure's report (one BGC per key of ``curated``), a placeholder BGC Annotate report and a fresh join whose entries have the given bases
    (``curated``, ``curated_analogue``, ``predicted``): what Chemical Classification and Bioactivity & Properties read (they hash the two reports and never open BGC Annotate's)."""
    structure_path = sample_dir / step_reports.CHEMICAL_STRUCTURE_REPORT
    annotate_path = sample_dir / step_reports.BGC_ANNOTATE_REPORT
    structure_path.parent.mkdir(parents=True, exist_ok=True)
    annotate_path.parent.mkdir(parents=True, exist_ok=True)
    predictions = [_prediction(smiles.get(bgc_id) if isinstance(smiles, dict) else smiles, bgc_id=bgc_id).model_dump(mode="json") for bgc_id in curated]
    structure_path.write_text(json.dumps({"sample_id": sample_dir.name, "created_at": "t", "predictions": predictions}), encoding="utf-8")
    annotate_path.write_text("{}", encoding="utf-8")
    entries = []
    for bgc_id, basis in curated.items():
        is_curated = basis in ("curated", "curated_analogue")
        of_record = StructureOfRecord(
            basis=basis,  # type: ignore[arg-type]
            reason="test",
            compound_keys=["testoxin"] if is_curated else [],
            structure_origins=["curated:mibig:BGC9000001"] if is_curated else [],
            record_id="R1" if is_curated else None,
            method=cj.METHOD,
        )
        of_structures = []
        if is_curated:
            of_structures = cj.curated_structures_of([_as(_s1(), "S1" if basis == "curated" else "S2", "curated_compound_set" if basis == "curated" else "curated_analogue")], "S1" if basis == "curated" else "S2")[0]
        if structures is not None and bgc_id in structures:
            of_structures = structures[bgc_id]
        entries.append(StructureOfRecordEntry(bgc_id=bgc_id, structure_of_record=of_record, curated_structures=of_structures, superseded_by_curated=is_curated))
    report = StructureOfRecordReport(
        sample_id=sample_dir.name,
        created_at="t",
        structure_report_sha256=cj.file_sha256(structure_path),
        annotate_report_sha256=cj.file_sha256(annotate_path),
        entries=entries,
        rule_version="5",
        method=cj.METHOD,
    )
    (sample_dir / step_reports.STRUCTURE_OF_RECORD_REPORT).write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return sample_dir


class TestTheFiles:
    def test_a_fresh_join_is_read_and_a_changed_report_makes_it_stale(self, tmp_path: Path) -> None:
        sample = write_join_tree(tmp_path / "S1", {"BGC_A": "curated", "BGC_B": "predicted"})
        assert set(cj.superseded_by_curated(sample)) == {"BGC_A"}
        assert set(cj.structure_of_record_by_bgc(sample)) == {"BGC_A", "BGC_B"}
        (sample / step_reports.BGC_ANNOTATE_REPORT).write_text('{"again": true}', encoding="utf-8")
        with pytest.raises(cj.StaleJoinError, match="curated-join .* again"):
            cj.read_join(sample)
        assert cj.read_join(sample, check=False) is not None, "the merge reads without the check only where it says so"

    def test_a_tree_with_no_join_has_none(self, tmp_path: Path) -> None:
        assert cj.read_join(tmp_path) is None and cj.superseded_by_curated(tmp_path) == {} and cj.ensure_join(tmp_path) is None

    def test_a_join_that_cannot_be_read_is_an_error_naming_the_file(self, tmp_path: Path) -> None:
        sample = write_join_tree(tmp_path / "S1", {"BGC_A": "curated"})
        (sample / step_reports.STRUCTURE_OF_RECORD_REPORT).write_text("{not json", encoding="utf-8")
        with pytest.raises(step_reports.ReportInputError, match="structure_of_record.json"):
            cj.read_join(sample)

    def test_ensure_join_makes_the_join_when_it_is_missing_or_stale(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        sample = write_join_tree(tmp_path / "S1", {"BGC_A": "curated"})
        made: list[Path] = []

        def fake_run(sample_dir: Path, **_k: Any) -> StructureOfRecordReport:
            made.append(sample_dir)
            return StructureOfRecordReport(sample_id="S1", created_at="t", structure_report_sha256="a", annotate_report_sha256="b", counts={"curated": 1}, rule_version="5", method=cj.METHOD)

        monkeypatch.setattr(cj, "run_curated_join", fake_run)
        assert cj.ensure_join(sample) is not None and made == [], "a fresh join is read, never made again"
        (sample / step_reports.BGC_ANNOTATE_REPORT).write_text('{"again": true}', encoding="utf-8")
        assert cj.ensure_join(sample) is not None and made == [sample]
        (sample / step_reports.STRUCTURE_OF_RECORD_REPORT).unlink()
        cj.ensure_join(sample)
        assert made == [sample, sample]

    def test_ensure_join_without_either_report_makes_none(self, tmp_path: Path) -> None:
        sample = write_join_tree(tmp_path / "S1", {"BGC_A": "curated"})
        (sample / step_reports.BGC_ANNOTATE_REPORT).unlink()
        assert cj.ensure_join(sample) is None, "no BGC Annotate report: no curated match was decided, the predictions stand"

    def test_a_report_the_join_cannot_read_is_a_warning_and_no_join(self, tmp_path: Path) -> None:
        sample = write_join_tree(tmp_path / "S1", {"BGC_A": "curated"})
        (sample / step_reports.STRUCTURE_OF_RECORD_REPORT).unlink()
        (sample / step_reports.BGC_ANNOTATE_REPORT).write_text("{}", encoding="utf-8")  # a report that breaks BgcAnnotateReport's contract
        warned: list[str] = []
        log = SimpleNamespace(warning=lambda message, *args: warned.append(message % args), info=lambda *a: None)
        assert cj.ensure_join(sample, log=log) is None
        assert warned and "No join of Chemical Structure and BGC Annotate" in warned[0] and "predicted structures are the structures of record" in warned[0]

    def test_run_curated_join_names_the_missing_report_and_the_command_that_writes_it(self, tmp_path: Path) -> None:
        with pytest.raises(step_reports.ReportInputError, match=r"funsuite chemical-structure"):
            cj.run_curated_join(tmp_path)
        (tmp_path / "chemical_structure").mkdir()
        (tmp_path / "chemical_structure" / "chemical_structure.json").write_text("{}", encoding="utf-8")
        with pytest.raises(step_reports.ReportInputError, match=r"funsuite bgc-annotate"):
            cj.run_curated_join(tmp_path)

    def test_the_join_writes_its_two_files_and_leaves_chemical_structures_report_alone(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        sample = write_join_tree(tmp_path / "S1", {"BGC_A": "predicted"})
        (sample / step_reports.STRUCTURE_OF_RECORD_REPORT).unlink()
        structure_path = sample / step_reports.CHEMICAL_STRUCTURE_REPORT
        before = structure_path.read_bytes()
        record = _s1()
        summary = _summary(record)
        summary.bgc_id = "BGC_A"
        monkeypatch.setattr(cj.BgcAnnotateReport, "model_validate_json", classmethod(lambda cls, _text: SimpleNamespace(bgcs=[summary])))
        monkeypatch.setattr(cj, "draw_curated_structures", lambda _report, _path: (0, 0))  # the drawing has its own tests (TestTheCuratedDrawings)
        report = cj.run_curated_join(sample)
        assert report.counts == {"curated": 1, "curated_analogue": 0, "predicted": 0, "none": 0}
        assert structure_path.read_bytes() == before, "Chemical Structure's report is byte for byte what it was"
        assert report.structure_report_sha256 == cj.file_sha256(structure_path)
        written = StructureOfRecordReport.model_validate_json((sample / step_reports.STRUCTURE_OF_RECORD_REPORT).read_text(encoding="utf-8"))
        assert written.entries[0].structure_of_record.basis == "curated" and written.benchmark["rows"] == 1
        table = (sample / step_reports.CURATED_VS_PREDICTED_TABLE).read_text(encoding="utf-8").splitlines()
        assert len(table) == 2 and table[1].split("\t")[1] == "BGC_A"
        assert cj.read_join(sample) is not None, "a join just written is fresh"

    def test_the_payloads_are_what_the_merge_puts_into_the_dataset(self, tmp_path: Path) -> None:
        sample = write_join_tree(tmp_path / "S1", {"BGC_A": "curated", "BGC_B": "none"})
        payloads = cj.join_payloads(cj.read_join(sample))  # type: ignore[arg-type]
        assert payloads["BGC_A"]["structure_of_record"]["basis"] == "curated" and payloads["BGC_A"]["superseded_by_curated"] is True
        assert payloads["BGC_A"]["curated_structures"][0]["structure_origin"] == "curated:mibig:BGC9000001"
        assert payloads["BGC_B"]["curated_structures"] == [] and payloads["BGC_B"]["superseded_by_curated"] is False


class TestChemicalStructuresReportIsUnchanged:
    JOIN_FIELDS = ("structure_of_record", "curated_structures", "superseded_by_curated", "curated_substrate_calls", "curated_architecture", "curated_reassembly")

    def test_a_prediction_serialises_without_the_join_fields(self) -> None:
        data = _prediction().model_dump(mode="json")
        assert not set(self.JOIN_FIELDS) & set(data), "Chemical Structure's report is byte for byte what it was"
        assert "structure_of_record" not in ChemicalStructureReport(sample_id="S", created_at="t", predictions=[_prediction()]).model_dump_json()

    def test_the_dataset_record_keeps_them_and_an_older_record_loads(self) -> None:
        sample = {"bgc_id": "B", "consensus_class": "NRPS", "status": "x"}
        assert TierAStructurePrediction.model_validate(sample).structure_of_record is None
        of_record = StructureOfRecord(basis="none", reason="r", method=cj.METHOD)
        data = TierAStructurePrediction.model_validate({**sample, "structure_of_record": of_record.model_dump(mode="json"), "superseded_by_curated": False}).model_dump(mode="json")
        assert data["structure_of_record"]["basis"] == "none" and data["superseded_by_curated"] is False and "curated_structures" not in data


class TestTheOrderOfTheSteps:
    """The new edge of card T349 is deliberate: Chemical Classification and Bioactivity & Properties wait for BGC Annotate, through the join (the user's decision of 2026-10-31)."""

    def test_the_command_exists_and_names_both_steps(self) -> None:
        from funsuite_bgc_np.cli import build_parser

        args = build_parser().parse_args(["curated-join", "results/S1"])
        assert args.command == "curated-join" and args.sample_dir_or_json == "results/S1"

    def test_the_command_refuses_a_tree_missing_either_report_and_names_the_command(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        from funsuite_bgc_np.cli import main

        (tmp_path / "chemical_structure").mkdir()
        (tmp_path / "chemical_structure" / "chemical_structure.json").write_text("{}", encoding="utf-8")
        with pytest.raises(SystemExit) as stop:
            main(["curated-join", str(tmp_path), "--log-dir", str(tmp_path / "logs")])
        assert stop.value.code == 2
        assert "funsuite bgc-annotate" in capsys.readouterr().err

    def test_the_snakemake_join_rule_has_an_edge_from_both_and_step_4_waits_for_it(self) -> None:
        rules = REPO_ROOT / "workflow" / "rules"
        join = (rules / "curated_join.smk").read_text(encoding="utf-8")
        assert 'structures=L("results/{sample}/chemical_structure/chemical_structure.json")' in join and 'annotation=L("results/{sample}/bgc_annotate/bgc_annotate.json")' in join
        assert f'join_json=L("results/{{sample}}/{step_reports.STRUCTURE_OF_RECORD_REPORT.as_posix()}")' in join
        classification = (rules / "chemical_classification.smk").read_text(encoding="utf-8")
        assert f'join=L("results/{{sample}}/{step_reports.STRUCTURE_OF_RECORD_REPORT.as_posix()}")' in classification
        assert "bgc_annotate" not in (rules / "chemical_structure.smk").read_text(encoding="utf-8"), "Chemical Structure has no edge to BGC Annotate (decision 30)"
        snakefile = (REPO_ROOT / "workflow" / "Snakefile").read_text(encoding="utf-8")
        assert 'include: "rules/curated_join.smk"' in snakefile and "structure_of_record.json" in snakefile

    def test_the_catalogue_says_step_4_waits_for_steps_2_and_3(self) -> None:
        from funsuite_bgc_np.server.job_manager import PIPELINE_STAGES

        stage = next(s for s in PIPELINE_STAGES if s["id"] == "chemical-classification")
        assert stage["after"] == ["chemical-structure", "bgc-annotate"]

    def test_the_web_runner_waits_for_bgc_annotate_then_joins_then_classifies(self) -> None:
        text = (REPO_ROOT / "src" / "funsuite_bgc_np" / "server" / "pipeline_runner.py").read_text(encoding="utf-8")
        body = text.split("def _run_chemical_steps(", 1)[1].split("def _begin_bgc_mining", 1)[0]
        order = [body.index(marker) for marker in ("annotate_thread.join()", "run_curated_join(sample_out_dir)", "# CHEMICAL CLASSIFICATION", "# BIOACTIVITY & PROPERTIES PREDICTION")]
        assert order == sorted(order), "Chemical Structure, then the wait for BGC Annotate, the join, Chemical Classification, Bioactivity & Properties"
        assert re.search(r"annotate=annotate,\s+annotate_thread=annotate_thread", text), "the worker hands the BGC Annotate branch to the Chemical Structure branch"


class TestTheCuratedDrawings:
    """T618: each distinct curated SMILES is drawn once by PIKAChU beside the join; a wildcard or unparsable one says why it is not."""

    @staticmethod
    def _structure(key: str, smiles: str, **extra: Any) -> Any:
        from funsuite_bgc_np.consolidation.models import CuratedStructure

        return CuratedStructure(
            key=key, name=key, smiles=smiles, structure_source="mibig", structure_origin="curated:mibig:BGC9000001", record_id="R1", label="S1", claim="curated_compound_set", **extra
        )

    def _report(self, *structures: Any) -> Any:
        of_record = StructureOfRecord(basis="curated", reason="t", compound_keys=[s.key for s in structures], method=cj.METHOD)
        entries = [StructureOfRecordEntry(bgc_id=f"BGC_{i}", structure_of_record=of_record, curated_structures=[s], superseded_by_curated=True) for i, s in enumerate(structures)]
        return StructureOfRecordReport(sample_id="S", created_at="t", structure_report_sha256="a", annotate_report_sha256="b", entries=entries, rule_version="5", method=cj.METHOD)

    @pytest.fixture(autouse=True)
    def _stand_in_for_pikachu(self, request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
        """Unit tests stand in for PIKAChU's call (its first import rebuilds matplotlib's font cache under the test's empty HOME: 8 s); the integration test draws for real."""
        if request.node.get_closest_marker("integration") is not None:
            return
        calls: list[str] = []

        def fake(smiles: str, out_file: Path | str) -> str:
            if smiles == "not-a-smiles":
                raise cj.StructureDrawingError("PIKAChU could not parse it (KeyError: 'n')")
            calls.append(smiles)
            Path(out_file).write_text("<svg xmlns='http://www.w3.org/2000/svg'><line/></svg>", encoding="utf-8")
            return "<svg/>"

        monkeypatch.setattr(cj, "draw_smiles_svg", fake)
        monkeypatch.setattr(cj, "count_wildcard_atoms", lambda smiles: 1 if "*" in smiles else 0)
        self.calls = calls

    @pytest.mark.integration
    def test_pikachu_really_draws_a_curated_smiles(self, tmp_path: Path) -> None:
        report = self._report(self._structure("a", "CCO"))
        out = tmp_path / "chemical_structure" / "structure_of_record.json"
        out.parent.mkdir()
        assert cj.draw_curated_structures(report, out) == (1, 0)
        assert "<svg" in (tmp_path / report.entries[0].curated_structures[0].svg).read_text(encoding="utf-8")  # type: ignore[arg-type]

    def test_pikachu_missing_is_said_for_every_structure_and_nothing_is_installed(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        def missing(_smiles: str, _out: Path | str) -> str:
            raise cj.StructureDrawingUnavailable("no module named pikachu")

        monkeypatch.setattr(cj, "draw_smiles_svg", missing)
        report = self._report(self._structure("a", "CCO"), self._structure("b", "CCN"))
        out = tmp_path / "chemical_structure" / "structure_of_record.json"
        out.parent.mkdir()
        assert cj.draw_curated_structures(report, out) == (0, 2)
        assert all(e.curated_structures[0].svg is None and "cannot be imported" in e.curated_structures[0].svg_error for e in report.entries)  # type: ignore[operator]

    def test_a_smiles_is_drawn_once_and_shared_and_the_path_is_relative_to_the_tree(self, tmp_path: Path) -> None:
        report = self._report(self._structure("a", "CCO"), self._structure("b", "CCO"), self._structure("c", "CCN"))
        out = tmp_path / "chemical_structure" / "structure_of_record.json"
        out.parent.mkdir()
        assert cj.draw_curated_structures(report, out) == (3, 0)
        assert self.calls == ["CCO", "CCN"], "each distinct SMILES is drawn once"
        first, second, third = (e.curated_structures[0] for e in report.entries)
        assert first.svg == second.svg and first.svg != third.svg
        assert first.svg.startswith("chemical_structure/curated_structures/") and first.svg.endswith(".svg")  # type: ignore[union-attr]
        assert "<svg" in (tmp_path / first.svg).read_text(encoding="utf-8")  # type: ignore[arg-type]
        assert first.svg_method and first.svg_method.startswith("upstream:pikachu-chem@") and first.svg_error is None
        assert len(list((out.parent / cj.CURATED_DRAWINGS_DIR_NAME).iterdir())) == 2, "one file per distinct SMILES"

    def test_a_wildcard_or_an_unparsable_smiles_says_why_and_leaves_no_file(self, tmp_path: Path) -> None:
        report = self._report(self._structure("w", "C[*]"), self._structure("u", "not-a-smiles"))
        out = tmp_path / "chemical_structure" / "structure_of_record.json"
        out.parent.mkdir()
        assert cj.draw_curated_structures(report, out) == (0, 2)
        wildcard, bad = (e.curated_structures[0] for e in report.entries)
        assert wildcard.svg is None and wildcard.svg_method is None and wildcard.svg_error == cj.WILDCARD_NOT_DRAWN
        assert bad.svg is None and bad.svg_error and "PIKAChU could not draw it" in bad.svg_error
        assert not list((out.parent / cj.CURATED_DRAWINGS_DIR_NAME).glob("*.svg"))

    def test_the_layout_2_folder_is_followed(self, tmp_path: Path) -> None:
        report = self._report(self._structure("a", "CCO"))
        out = tmp_path / "03_chemical_structure" / "structure_of_record.json"
        out.parent.mkdir()
        cj.draw_curated_structures(report, out)
        assert report.entries[0].curated_structures[0].svg.startswith("03_chemical_structure/curated_structures/")  # type: ignore[union-attr]

    def test_the_evidence_methods_travel_with_the_compound(self) -> None:
        from funsuite_bgc_np.consolidation.models import CuratedEvidenceItem, CuratedMatchCompound

        record = _s1()
        compound = CuratedMatchCompound(
            key="k", name="k", structure_source="mibig", smiles="CCO", sources=["mibig:BGC9000001"], evidence=[CuratedEvidenceItem(method="NMR", details="1H", references=["doi:10.1/x"])]
        )
        record = record.model_copy(update={"compounds": [compound]})
        structures, _names = cj.curated_structures_of([record], "S1")
        assert structures[0].evidence[0].method == "NMR" and structures[0].evidence[0].references == ["doi:10.1/x"]


class TestTheServerEmbedsTheCuratedDrawings:
    """T618: the merge reads a curated drawing only inside the tree (T248) and embeds its text as ``svg_content``."""

    def test_an_inside_file_is_embedded_and_an_outside_or_absolute_path_is_not(self, tmp_path: Path) -> None:
        from funsuite_bgc_np.server.pipeline_runner import _embed_curated_svgs

        tree = tmp_path / "tree"
        (tree / "chemical_structure" / "curated_structures").mkdir(parents=True)
        (tree / "chemical_structure" / "curated_structures" / "a.svg").write_text("<svg><line/></svg>", encoding="utf-8")
        (tmp_path / "outside.svg").write_text("<svg>secret</svg>", encoding="utf-8")
        record = {
            "curated_structures": [
                {"key": "a", "svg": "chemical_structure/curated_structures/a.svg"},
                {"key": "b", "svg": "chemical_structure/curated_structures/a.svg"},
                {"key": "c", "svg": "../outside.svg"},
                {"key": "d", "svg": str(tmp_path / "outside.svg")},
                {"key": "e", "svg": None},
                {"key": "f", "svg": "chemical_structure/curated_structures/missing.svg"},
            ]
        }
        warnings: list[str] = []
        _embed_curated_svgs(record, tree, warnings)
        got = {s["key"]: s.get("svg_content") for s in record["curated_structures"]}
        assert got == {"a": "<svg><line/></svg>", "b": "<svg><line/></svg>", "c": None, "d": None, "e": None, "f": None} and warnings == []
