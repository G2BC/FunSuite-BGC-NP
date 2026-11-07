"""The structure routes in the outputs a person reads (T235): ``structure_routes.tsv`` and the plain words.

Phase 2b of the structure-routing design (``docs/chemical_structure_routing.md`` 7.6): every `funsuite chemical-structure` run writes
``chemical_structure/structure_routes.tsv`` beside ``chemical_structure.json`` (one ``locus`` row per BGC, one ``core`` row per core
protein), and the CLI summary and the web job's card say the routes in the interface's plain words (decision D3). The rows
are built by the pure :func:`funsuite_bgc_np.structure_routing.routes_table` and written by
:meth:`ChemicalStructurePredictor.export_routes_tsv` from the same predictions as the JSON, with nothing in them that varies
from run to run.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from routing_testkit import A_ASSEMBLE, A_PARTIAL, B_CLASS, B_HOMOLOGY, REVIEW, SKIP, core, routed_core
from funsuite_bgc_np import routing_mapping as mapping
from funsuite_bgc_np import structure_routing as routing
from funsuite_bgc_np.cli import main
from funsuite_bgc_np.consolidation.models import (
    ConsolidatedSampleReport,
    CoreModuleCounts,
    RouteReason,
    ChemicalStructureReport,
    TierAStructurePrediction,
)
from funsuite_bgc_np.chemical_structure import ChemicalStructurePredictor

HEADER = ["bgc_id", "scope", "locus_tag", "canonical_class", "structure_route", "route_reasons", "mixed_locus", "module_counts", "contig_edge"]


def record(bgc_id: str, route: str | None, *cores: Any, mixed: bool | None = False, reasons: list[str] | None = None, smiles: str | None = None):
    """A Chemical Structure record of ``route`` whose reasons are the ``reasons`` codes and whose cores are ``cores``."""
    return TierAStructurePrediction(
        bgc_id=bgc_id,
        consensus_class="NRPS",
        status="x",
        structure_route=route,
        mixed_locus=mixed if route else None,
        route_reasons=[RouteReason(code=code, message=code) for code in (reasons or [])],
        cores=list(cores) if cores else [],
        predicted_structure_smiles=smiles,
    )


def read_tsv(path: Path) -> list[list[str]]:
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle, delimiter="\t"))


class TestRoutesTable:
    def test_one_locus_row_per_bgc_then_one_core_row_per_core(self) -> None:
        nrps = routed_core("G1", A_ASSEMBLE, "NRPS_MODULAR").model_copy(
            update={"module_counts": CoreModuleCounts(antismash=2, funbgcex=2, agree=True), "contig_edge": False}
        )
        terpene = routed_core("G2", B_CLASS, "TERPENE_SYNTHASE").model_copy(
            update={"module_counts": CoreModuleCounts(antismash=0), "contig_edge": True}
        )
        rows = routing.routes_table(
            [
                record("BGC_1", B_CLASS, nrps, terpene, mixed=True, reasons=["class_route", "class_route"]),
                record("BGC_2", SKIP, reasons=["no_core_enzyme", "class_vote_noted"]),
            ]
        )
        assert rows == [
            ["BGC_1", "locus", "N/A", "N/A", "B_CLASS", "class_route;class_route", "true", "N/A", "N/A"],
            ["BGC_1", "core", "G1", "NRPS_MODULAR", "A_ASSEMBLE", "class_route", "N/A", "antismash:2;funbgcex:2", "false"],
            ["BGC_1", "core", "G2", "TERPENE_SYNTHASE", "B_CLASS", "class_route", "N/A", "antismash:0;funbgcex:N/A", "true"],
            ["BGC_2", "locus", "N/A", "N/A", "SKIP", "no_core_enzyme;class_vote_noted", "false", "N/A", "N/A"],
        ]
        assert all(len(row) == len(routing.ROUTES_TSV_COLUMNS) for row in rows)
        assert list(routing.ROUTES_TSV_COLUMNS) == HEADER

    def test_a_value_nobody_recorded_is_na_and_nothing_is_inferred(self) -> None:
        """An older report has no route and no cores; a BGC with no antiSMASH region has no contig edge or module count."""
        bare = core("G9", "FB:PKS", region=None).model_copy(update={"canonical_class": None})  # no region, no counts, no class
        rows = routing.routes_table([record("OLD", None), record("NOREGION", REVIEW, bare, reasons=[])])
        assert rows[0] == ["OLD", "locus", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A"]
        assert rows[1][:2] == ["NOREGION", "locus"] and rows[1][4:6] == ["REVIEW", "N/A"]
        assert rows[2] == ["NOREGION", "core", "G9", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A"]
        # `cores` None (written before T227) has its locus row only
        legacy = TierAStructurePrediction(bgc_id="LEGACY", consensus_class="NRPS", status="x")
        assert legacy.cores is None
        assert routing.routes_table([legacy]) == [["LEGACY", "locus", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A"]]

    def test_the_codes_are_the_json_reason_codes_in_order_with_their_detail(self) -> None:
        reasons = ["iterative_nrps_signature:funbgcs:FBGC00374", "module_count_sources_disagree", "class_route"]
        (locus,) = routing.routes_table([record("B", B_HOMOLOGY, reasons=reasons)])
        assert locus[5] == ";".join(reasons)

    def test_the_rows_do_not_depend_on_anything_that_varies(self) -> None:
        predictions = [record("B", A_PARTIAL, routed_core("G", A_PARTIAL), reasons=["class_route"])]
        assert routing.routes_table(predictions) == routing.routes_table(list(predictions))


class TestTheFile:
    def test_export_writes_the_header_and_the_rows_and_is_byte_reproducible(self, tmp_path: Path) -> None:
        predictions = [
            record("BGC_1", A_ASSEMBLE, routed_core("G1", A_ASSEMBLE, "NRPS_MODULAR"), reasons=["class_route"]),
            record("BGC_2", SKIP, reasons=["no_core_enzyme"]),
        ]
        first = ChemicalStructurePredictor.export_routes_tsv(predictions, tmp_path / "a" / routing.ROUTES_TSV_NAME)
        second = ChemicalStructurePredictor.export_routes_tsv(predictions, tmp_path / "b" / routing.ROUTES_TSV_NAME)
        assert first.read_bytes() == second.read_bytes()  # no time, no path, no random value
        assert str(tmp_path) not in first.read_text(encoding="utf-8")
        table = read_tsv(first)
        assert table[0] == HEADER and len(table) == 1 + 3  # header, BGC_1's locus + core row, BGC_2's locus row
        assert {row[1] for row in table[1:]} == {"locus", "core"}
        assert routing.ROUTES_TSV_NAME == "structure_routes.tsv"

    def test_the_file_has_no_row_for_a_run_with_no_bgc(self, tmp_path: Path) -> None:
        path = ChemicalStructurePredictor.export_routes_tsv([], tmp_path / "structure_routes.tsv")
        assert read_tsv(path) == [HEADER]


class TestThePlainWords:
    COUNTS = {A_ASSEMBLE: 1, A_PARTIAL: 20, B_HOMOLOGY: 18, B_CLASS: 27, REVIEW: 10, SKIP: 40}

    def test_every_route_has_its_word_and_its_reason_and_the_words_are_the_designs(self) -> None:
        assert set(routing.ROUTE_WORDS) == set(routing.NO_STRUCTURE_WHY) == set(mapping.ROUTES)
        assert [routing.ROUTE_WORDS[r] for r in mapping.ROUTES] == [
            "Assembled", "Partial", "Homology analog", "Class only", "Needs review", "Skipped",
        ]  # design 3.1
        for text in (*routing.ROUTE_WORDS.values(), *routing.NO_STRUCTURE_WHY.values()):
            assert "tier" not in text.lower() and "bypass" not in text.lower()  # D3: no Tier ...
            assert not any(code in text for code in mapping.ROUTES)  # ... and no route code (the table's file name is a file)

    def test_the_counts_are_said_in_order_with_zeros(self) -> None:
        assert routing.route_count_words(self.COUNTS, 116) == (
            "1 Assembled, 20 Partial, 18 Homology analog, 27 Class only, 10 Needs review, 40 Skipped"
        )
        assert routing.route_count_words({A_ASSEMBLE: 2, SKIP: 1}, 3, zeros=False) == "2 Assembled, 1 Skipped"
        assert routing.route_count_words({A_ASSEMBLE: 1}, 1).startswith("1 Assembled, 0 Partial, ")

    def test_a_bgc_no_route_could_be_computed_for_is_told_apart_and_an_old_report_says_so(self) -> None:
        assert routing.route_count_words({A_ASSEMBLE: 1}, 3, zeros=False) == "1 Assembled, 2 with no route (see metadata.chemical_structure_warnings)"
        assert "no route recorded" in routing.route_count_words(None, 5)

    def test_what_has_a_structure_and_why_the_others_have_none(self) -> None:
        predictions = [
            record("A", A_ASSEMBLE, smiles="NCC(=O)O"),
            record("B", A_PARTIAL),
            record("C", A_PARTIAL),
            record("D", B_CLASS),
            record("E", A_ASSEMBLE),  # an assembly that gave nothing: RAIChU skipped or failed
            record("F", None),  # an older report: no route
        ]
        assert routing.no_structure_words(predictions) == (
            "1 of 6 BGC(s) carry a structure; 5 carry none: "
            "1 Assembled (assembly gave none: RAIChU was skipped or failed), "
            "2 Partial (building blocks only, no SMILES), "
            "1 Class only (class recorded, no structure), 1 with no route recorded"
        )
        assert routing.no_structure_words([record("A", A_ASSEMBLE, smiles="C")]) == "1 of 1 BGC(s) carry a structure"
        assert routing.no_structure_words([]) == "0 of 0 BGC(s) carry a structure"


class TestTheCliSummary:
    """`funsuite chemical-structure` ends with the routes in plain words, how many records carry a structure and why the others do not."""

    @pytest.fixture
    def run_cli(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):
        sample = tmp_path / "s" / "consolidated"
        sample.mkdir(parents=True)
        (sample / "fungi_bgc_consolidated.json").write_text(
            ConsolidatedSampleReport(sample_id="s", created_at="2026-10-09T00:00:00Z", bgcs=[]).model_dump_json(), encoding="utf-8"
        )
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *a, **k: None)

        def run(predictions: list[TierAStructurePrediction]) -> str:
            counts = {r: sum(1 for p in predictions if p.structure_route == r) for r in mapping.ROUTES}
            report = ChemicalStructureReport(
                sample_id="s", created_at="x", total_bgcs=len(predictions), predictions=predictions, route_counts=counts,
                # the alias counts stay in the report (until 0.2.0) and must not reach the text
                tier_a_eligible_count=counts[A_ASSEMBLE] + counts[A_PARTIAL],
                tier_a_bypassed_count=len(predictions) - counts[A_ASSEMBLE] - counts[A_PARTIAL],
            )
            monkeypatch.setattr(
                "funsuite_bgc_np.cli.ChemicalStructurePredictor",
                lambda **kw: SimpleNamespace(process_sample=lambda **k: report),
            )
            main(["chemical-structure", str(tmp_path / "s"), "--skip-raichu", "--log-dir", str(tmp_path / "logs")])
            captured = capsys.readouterr()
            return captured.out + captured.err

        return run

    def test_the_summary_states_the_route_counts_and_the_structures_in_plain_words(self, run_cli) -> None:
        text = run_cli(
            [
                record("A", A_ASSEMBLE, smiles="NCC(=O)O"),
                record("B", A_PARTIAL),
                record("C", B_CLASS),
                record("D", B_CLASS),
                record("E", REVIEW),
            ]
        )
        assert "5 BGC(s) evaluated." in text
        assert "Structure routes: 1 Assembled, 1 Partial, 0 Homology analog, 2 Class only, 1 Needs review, 0 Skipped." in text
        assert (
            "Structures: 1 of 5 BGC(s) carry a structure; 4 carry none: 1 Partial (building blocks only, no SMILES), "
            "2 Class only (class recorded, no structure), 1 Needs review (reasons in structure_routes.tsv)."
        ) in text
        assert "structure_routes.tsv" in text
        # the old wording and the route codes are gone from the human text
        assert "Tier A" not in text and "routed to" not in text and "bypassed" not in text
        for code in mapping.ROUTES:
            assert code not in text

    def test_the_summary_of_a_run_with_no_bgc(self, run_cli) -> None:
        text = run_cli([])
        assert "0 BGC(s) evaluated." in text
        assert "Structure routes: 0 Assembled, 0 Partial, 0 Homology analog, 0 Class only, 0 Needs review, 0 Skipped." in text
        assert "Structures: 0 of 0 BGC(s) carry a structure." in text


def test_the_json_and_the_table_say_the_same_routes(tmp_path: Path) -> None:
    """The TSV is built from the predictions the JSON is written from: a locus row's route is the record's, a core row's the core's."""
    predictions = [
        record("BGC_1", B_CLASS, routed_core("G1", A_ASSEMBLE, "NRPS_MODULAR"), routed_core("G2", B_CLASS), mixed=True, reasons=["class_route"]),
    ]
    report = ChemicalStructureReport(sample_id="s", created_at="x", total_bgcs=1, predictions=predictions)
    saved = json.loads(report.model_dump_json())
    table = read_tsv(ChemicalStructurePredictor.export_routes_tsv(report.predictions, tmp_path / "structure_routes.tsv"))
    by_bgc = {(row[0], row[1], row[2]): row for row in table[1:]}
    for prediction in saved["predictions"]:
        assert by_bgc[(prediction["bgc_id"], "locus", "N/A")][4] == prediction["structure_route"]
        assert by_bgc[(prediction["bgc_id"], "locus", "N/A")][5] == ";".join(r["code"] for r in prediction["route_reasons"])
        for c in prediction["cores"]:
            row = by_bgc[(prediction["bgc_id"], "core", c["locus_tag"])]
            assert (row[3], row[4]) == (c["canonical_class"], c["structure_route"])
    assert len(table) - 1 == sum(1 + len(p["cores"]) for p in saved["predictions"])
