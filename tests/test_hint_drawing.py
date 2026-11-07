"""T245: antiSMASH's core structure (``hint_smiles``) drawn by PIKAChU in Chemical Structure, embedded by the server, never used.

Decided on 2026-10-19 (task file): the hints are drawn, as antiSMASH's own HTML draws its predicted core structure, in the
hint block only. The drawing is upstream's: :mod:`funsuite_bgc_np.structure_drawing` wraps PIKAChU's
``pikachu.general.svg_from_smiles`` (pikachu-chem is in the root env and in ``funsuite-raichu``, so these tests run real
PIKAChU in the unit tier). Chemical Structure draws each distinct SMILES once, writes ``chemical_structure/hints/<bgc>_hint_<n>.svg`` beside
the report, records it on the hint relative to the results tree (T138) and says why when it cannot; the server embeds the
file as ``svg_content`` for the web page. The fixtures are the trimmed real excerpts of ``tests/fixtures/routing/``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any

import pytest

from funsuite_bgc_np import chemical_structure
from funsuite_bgc_np.consolidation.models import ConsolidatedSampleReport, HintSmiles
from funsuite_bgc_np.server.pipeline_runner import merge_step_reports, read_consolidated_dataset
from funsuite_bgc_np.chemical_structure import HINT_SVG_DIR_NAME, ChemicalStructurePredictor
from funsuite_bgc_np.chemical_classification import ChemicalClassifier
from funsuite_bgc_np.bioactivity_properties import _records_from_report
from funsuite_bgc_np.structure_drawing import (
    DRAWING_CALL,
    StructureDrawingError,
    StructureDrawingUnavailable,
    draw_smiles_svg,
    drawing_method,
)

FIXTURES = Path(__file__).parent / "fixtures" / "routing"
SRC = Path(__file__).resolve().parent.parent / "src" / "funsuite_bgc_np"
DEMO, GCF, RICK = "NC_007199.1", "GCF_000585535.1", "Rickiella_edulis"
#: The real ``region_predictions`` of the demo: region 4 (whole, two candidate clusters), 5 and 6 (one wildcard atom each).
DEMO_REGION_4_SMILES = "NC(Cc1ccccc1)C(=O)NC(CO)C(=O)NC(CC1=CNc2c1cccc2)C(=O)O"
DEMO_REGION_5_SMILES = "NC(C)C(=O)NC([*])C(=O)NC(CC1=CNc2c1cccc2)C(=O)NC(C)C(=O)O"
DEMO_REGION_6_SMILES = "C([*])C(-O)"
PIKACHU_METHOD = f"upstream:pikachu-chem@{importlib_metadata.version('pikachu-chem')}"
#: An atom label of PIKAChU's SVG writer: ``<tspan ...>N</tspan>``.
WILDCARD_LABEL = ">*</tspan>"


def sample_dir(tmp_path: Path, sample: str) -> Path:
    """A results tree of ``sample`` (the consolidated excerpt and its antiSMASH files), as Chemical Structure reads it."""
    root = tmp_path / sample
    (root / "consolidated").mkdir(parents=True)
    excerpt = json.loads((FIXTURES / sample / "consolidated_excerpt.json").read_text(encoding="utf-8"))
    report = ConsolidatedSampleReport.model_validate(
        {**excerpt, "created_at": "2026-10-19T00:00:00+00:00", "tools_detected": [], "total_consolidated_bgcs": len(excerpt["bgcs"]), "tier_summary": {}}
    )
    (root / "consolidated" / "fungi_bgc_consolidated.json").write_text(report.model_dump_json(), encoding="utf-8")
    shutil.copytree(FIXTURES / sample / "antismash", root / "antismash")
    return root


def run_chemical_structure(root: Path, output: Path | None = None, predictor: ChemicalStructurePredictor | None = None) -> Any:
    out = output if output is not None else root / "chemical_structure" / "chemical_structure.json"
    return (predictor or ChemicalStructurePredictor()).process_sample(
        root / "consolidated" / "fungi_bgc_consolidated.json", output_path=out, skip_raichu=True, skip_bgc_map=True
    )


def hints_by_bgc(report: Any) -> dict[str, list[HintSmiles]]:
    return {"_".join(p.bgc_id.split("_")[:2]): p.hint_smiles for p in report.predictions}


class TestPikachuDrawsTheSmiles:
    """``draw_smiles_svg`` is PIKAChU's ``svg_from_smiles`` and nothing of FunSuite's, with guards around it only."""

    def test_a_wildcard_fragment_is_drawn_with_the_star_pikachu_writes_for_its_unassigned_module(self, tmp_path: Path) -> None:
        target = tmp_path / "fragment.svg"
        svg = draw_smiles_svg(DEMO_REGION_5_SMILES, target)
        assert target.read_text(encoding="utf-8") == svg and svg.startswith("<svg")
        assert svg.count(WILDCARD_LABEL) == 1  # the one wildcard atom of the structure, labelled as PIKAChU labels it
        assert "<line" in svg and "<a " not in svg and "<script" not in svg

    def test_a_whole_structure_has_no_star(self, tmp_path: Path) -> None:
        svg = draw_smiles_svg(DEMO_REGION_4_SMILES, tmp_path / "whole.svg")
        assert WILDCARD_LABEL not in svg and ">N</tspan>" in svg and ">O</tspan>" in svg

    def test_it_is_the_call_pikachu_documents(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        import pikachu.general

        calls: list[tuple[Any, ...]] = []
        original = pikachu.general.svg_from_smiles

        def recording(*args: Any, **kwargs: Any) -> Any:
            calls.append(args)
            return original(*args, **kwargs)

        monkeypatch.setattr(pikachu.general, "svg_from_smiles", recording)
        target = tmp_path / "x.svg"
        draw_smiles_svg(DEMO_REGION_6_SMILES, target)
        assert calls == [(DEMO_REGION_6_SMILES, str(target))]
        assert DRAWING_CALL == "pikachu.general.svg_from_smiles"

    def test_the_same_smiles_gives_the_same_bytes_in_another_process_and_another_hash_seed(self, tmp_path: Path) -> None:
        here = tmp_path / "here.svg"
        draw_smiles_svg(DEMO_REGION_5_SMILES, here)
        there = tmp_path / "there.svg"
        code = "import sys; from funsuite_bgc_np.structure_drawing import draw_smiles_svg; draw_smiles_svg(sys.argv[1], sys.argv[2])"
        env = {**os.environ, "PYTHONHASHSEED": "12345", "PYTHONPATH": os.pathsep.join([str(SRC.parent), os.environ.get("PYTHONPATH", "")])}
        subprocess.run([sys.executable, "-c", code, DEMO_REGION_5_SMILES, str(there)], check=True, env=env, timeout=120)
        assert here.read_bytes() == there.read_bytes()

    @pytest.mark.parametrize(
        ("smiles", "why"),
        [
            ("", "the SMILES is empty"),
            ("   ", "the SMILES is empty"),
            ("not-a-smiles", "could not parse"),  # KeyError inside PIKAChU
            ("1", "parsed no atom"),  # PIKAChU's lenient parser returns a structure with no atom (its drawer would raise IndexError)
            ("C", "nothing drawn"),  # one carbon: PIKAChU writes an <svg> with nothing in it
        ],
    )
    def test_what_pikachu_cannot_draw_is_an_error_with_the_reason_and_leaves_no_file(self, tmp_path: Path, smiles: str, why: str) -> None:
        target = tmp_path / "bad.svg"
        with pytest.raises(StructureDrawingError, match=why):
            draw_smiles_svg(smiles, target)
        assert not target.exists()

    def test_a_missing_pikachu_is_its_own_error(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(sys.modules, "pikachu.general", None)
        with pytest.raises(StructureDrawingUnavailable, match="pikachu-chem"):
            draw_smiles_svg(DEMO_REGION_6_SMILES, tmp_path / "x.svg")

    def test_the_drawing_names_who_drew_it(self) -> None:
        assert drawing_method() == PIKACHU_METHOD


class TestChemicalStructureDrawsEveryHintOnceBesideTheReport:
    def test_every_hint_of_the_demo_is_drawn_and_recorded_relative_to_the_results_tree(self, tmp_path: Path) -> None:
        root = sample_dir(tmp_path, DEMO)
        report = run_chemical_structure(root)
        hints = hints_by_bgc(report)
        assert hints["BGC_001"] == []
        # BGC_007: two candidate clusters of one region with one structure share one drawing
        assert [h.svg for h in hints["BGC_007"]] == ["chemical_structure/hints/BGC_007_NC_007199.1_hint_1.svg"] * 2
        assert [h.svg for h in hints["BGC_008"]] == ["chemical_structure/hints/BGC_008_NC_007199.1_hint_1.svg"]
        assert [h.svg for h in hints["BGC_009"]] == ["chemical_structure/hints/BGC_009_NC_007199.1_hint_1.svg"]
        for hint in (h for group in hints.values() for h in group):
            assert hint.svg_method == PIKACHU_METHOD
            drawing = root / hint.svg  # type: ignore[operator]
            assert drawing.read_text(encoding="utf-8") == draw_smiles_svg(hint.smiles, tmp_path / "again.svg")
        assert sorted(p.name for p in (root / "chemical_structure" / HINT_SVG_DIR_NAME).iterdir()) == [
            "BGC_007_NC_007199.1_hint_1.svg", "BGC_008_NC_007199.1_hint_1.svg", "BGC_009_NC_007199.1_hint_1.svg"
        ]
        assert report.metadata["hint_svgs_drawn"] == 4 and report.metadata["hint_svgs_failed"] == 0
        # the report on disk and the consolidated copy beside it say the same
        stored = json.loads((root / "chemical_structure" / "chemical_structure.json").read_text(encoding="utf-8"))
        assert [h["svg"] for p in stored["predictions"] for h in p["hint_smiles"]] == [
            h.svg for p in report.predictions for h in p.hint_smiles
        ]
        consolidated = json.loads((root / "chemical_structure" / "fungi_bgc_consolidated_with_structures.json").read_text(encoding="utf-8"))
        assert [h["svg"] for b in consolidated["bgcs"] for h in b["structure_prediction"]["hint_smiles"]] == [
            h.svg for p in report.predictions for h in p.hint_smiles
        ]

    def test_each_distinct_smiles_is_drawn_once_for_the_run(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        drawn: list[str] = []
        original = chemical_structure.draw_smiles_svg

        def counting(smiles: str, target: Path) -> str:
            drawn.append(smiles)
            return original(smiles, target)

        monkeypatch.setattr(chemical_structure, "draw_smiles_svg", counting)
        root = sample_dir(tmp_path, GCF)
        report = run_chemical_structure(root)
        assert drawn == ["NC([*])C(=O)O"]  # BGC_028 and BGC_052 have the same hint: one PIKAChU call
        files = [root / h.svg for p in report.predictions for h in p.hint_smiles]  # type: ignore[operator]
        # One copy of each file (T620): the second BGC with the same hint points at the first one's file, no second file is written
        assert [f.name for f in files] == ["BGC_028_NW_006912928.1_hint_1.svg", "BGC_028_NW_006912928.1_hint_1.svg"]
        assert sorted(p.name for p in (root / "chemical_structure" / HINT_SVG_DIR_NAME).iterdir()) == ["BGC_028_NW_006912928.1_hint_1.svg"]

    def test_a_report_written_elsewhere_records_its_drawings_relative_to_the_parent_of_its_directory(self, tmp_path: Path) -> None:
        root = sample_dir(tmp_path, RICK)
        report = run_chemical_structure(root, output=tmp_path / "elsewhere" / "step2" / "report.json")
        (hint,) = [h for p in report.predictions for h in p.hint_smiles]
        assert hint.svg == "step2/hints/BGC_027_RICKED_scaf_74_hint_1.svg"
        assert (tmp_path / "elsewhere" / hint.svg).is_file() and not (root / "chemical_structure").exists()
        assert (tmp_path / "elsewhere" / hint.svg).read_text(encoding="utf-8").count(WILDCARD_LABEL) == 4

    def test_a_run_that_writes_no_report_draws_nothing(self, tmp_path: Path) -> None:
        root = sample_dir(tmp_path, DEMO)
        report = ChemicalStructurePredictor().process_sample(
            root / "consolidated" / "fungi_bgc_consolidated.json", skip_raichu=True, skip_bgc_map=True
        )
        assert all(h.svg is None and h.svg_method is None for p in report.predictions for h in p.hint_smiles)
        assert not (root / "chemical_structure" / HINT_SVG_DIR_NAME).exists()
        assert report.metadata["hint_svgs_drawn"] == 0 and report.metadata["hint_svgs_failed"] == 0
        assert not any("drawn" in w["message"] for w in report.metadata["chemical_structure_warnings"])

    def test_a_smiles_pikachu_cannot_draw_is_null_with_a_routing_evidence_warning(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        original = chemical_structure.draw_smiles_svg

        def refusing(smiles: str, target: Path) -> str:
            if smiles == DEMO_REGION_4_SMILES:
                raise StructureDrawingError("PIKAChU parsed no atom from it")
            return original(smiles, target)

        monkeypatch.setattr(chemical_structure, "draw_smiles_svg", refusing)
        root = sample_dir(tmp_path, DEMO)
        report = run_chemical_structure(root)
        hints = hints_by_bgc(report)
        assert [(h.svg, h.svg_method) for h in hints["BGC_007"]] == [(None, None), (None, None)]
        assert [h.svg for h in hints["BGC_008"] + hints["BGC_009"]] == [
            "chemical_structure/hints/BGC_008_NC_007199.1_hint_1.svg", "chemical_structure/hints/BGC_009_NC_007199.1_hint_1.svg"
        ]
        record = next(p for p in report.predictions if p.bgc_id.startswith("BGC_007"))
        (warning,) = [w for w in record.metadata["chemical_structure_warnings"] if "not drawn" in w["message"]]
        assert warning["stage"] == "routing-evidence" and warning["bgc_id"] == record.bgc_id
        assert DEMO_REGION_4_SMILES in warning["message"] and "region004" in warning["message"]
        assert "PIKAChU parsed no atom from it" in warning["message"] and "shows it as text" in warning["message"]
        assert [w for w in report.metadata["chemical_structure_warnings"] if "not drawn" in w["message"]] == [warning]
        assert report.metadata["hint_svgs_drawn"] == 2 and report.metadata["hint_svgs_failed"] == 2
        assert not (root / "chemical_structure" / HINT_SVG_DIR_NAME / "BGC_007_NC_007199.1_hint_1.svg").exists()

    def test_a_missing_pikachu_is_said_once_for_the_sample_and_copied_to_each_record_with_a_hint(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[str] = []

        def unavailable(smiles: str, target: Path) -> str:
            calls.append(smiles)
            raise StructureDrawingUnavailable("the drawing needs PIKAChU (`pikachu-chem`)")

        monkeypatch.setattr(chemical_structure, "draw_smiles_svg", unavailable)
        report = run_chemical_structure(sample_dir(tmp_path, DEMO))
        assert len(calls) == 1  # never tried again
        assert all(h.svg is None for p in report.predictions for h in p.hint_smiles)
        sample_entries = [w for w in report.metadata["chemical_structure_warnings"] if "could be drawn" in w["message"]]
        assert len(sample_entries) == 1 and sample_entries[0]["bgc_id"] is None and sample_entries[0]["stage"] == "routing-evidence"
        copies = {
            p.bgc_id: [w for w in p.metadata.get("chemical_structure_warnings", []) if "could be drawn" in w["message"]] for p in report.predictions
        }
        assert {bgc: len(entries) for bgc, entries in copies.items()} == {
            "BGC_001_NC_007199.1": 0, "BGC_007_NC_007199.1": 1, "BGC_008_NC_007199.1": 1, "BGC_009_NC_007199.1": 1
        }
        assert report.metadata["hint_svgs_failed"] == 4

    def test_drawing_changes_nothing_else_in_the_outputs(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        drawn_root = sample_dir(tmp_path / "drawn", DEMO)
        drawn = run_chemical_structure(drawn_root)
        monkeypatch.setattr(ChemicalStructurePredictor, "_draw_hints", lambda self, predictions, path: (0, 0))
        plain_root = sample_dir(tmp_path / "plain", DEMO)
        plain = run_chemical_structure(plain_root)

        def without_drawings(report: Any, root: Path) -> dict[str, Any]:
            data = json.loads(report.model_dump_json().replace(str(root), "<sample>"))
            for prediction in data["predictions"]:
                for hint in prediction["hint_smiles"]:
                    hint.pop("svg"), hint.pop("svg_method")
            data.pop("created_at")
            for key in ("hint_svgs_drawn", "hint_svgs_failed"):
                data["metadata"].pop(key)
            return data

        assert without_drawings(drawn, drawn_root) == without_drawings(plain, plain_root)
        for name in ("structure_routes.tsv", "stachelhaus_nn_predictions.tsv"):
            assert (drawn_root / "chemical_structure" / name).read_bytes() == (plain_root / "chemical_structure" / name).read_bytes()

    def test_a_drawing_is_no_input_of_steps_3_and_4(self, tmp_path: Path) -> None:
        root = sample_dir(tmp_path, DEMO)
        run_chemical_structure(root)
        source = root / "chemical_structure" / "chemical_structure.json"
        report = json.loads(source.read_text(encoding="utf-8"))
        for records in (ChemicalClassifier._record_inputs(report, source), _records_from_report(report, source)):
            text = json.dumps(records, default=str)
            assert "hints/" not in text and DEMO_REGION_4_SMILES not in text and "pikachu-chem" not in text


class TestOlderReportsLoad:
    def test_a_hint_written_before_t245_has_no_drawing(self) -> None:
        hint = HintSmiles.model_validate(
            {"smiles": "C", "region": "region001", "candidate_cluster": 1, "method": "upstream:antiSMASH@8.0.4"}
        )
        assert hint.svg is None and hint.svg_method is None

    def test_the_drawing_method_is_a_provenance_label(self) -> None:
        with pytest.raises(ValueError):
            HintSmiles.model_validate(
                {"smiles": "C", "region": "region001", "candidate_cluster": 1, "method": "upstream:antiSMASH@8.0.4", "svg_method": "PIKAChU"}
            )


class TestTheServerEmbedsTheDrawingForTheHintBlock:
    @staticmethod
    def _merged(root: Path) -> dict[str, dict[str, Any]]:
        data = read_consolidated_dataset(root / "consolidated" / "fungi_bgc_consolidated.json")
        enrichment = merge_step_reports(data, root)
        assert enrichment.failures == []
        return {b["consolidated_id"]: b["structure_prediction"] for b in enrichment.data["bgcs"]}

    def test_every_drawing_is_embedded_whatever_the_route(self, tmp_path: Path) -> None:
        root = sample_dir(tmp_path, DEMO)
        run_chemical_structure(root)
        merged = self._merged(root)
        for record in merged.values():
            for hint in record["hint_smiles"]:
                assert hint["svg_content"] == (root / hint["svg"]).read_text(encoding="utf-8")
        # a Class only cluster (no RAIChU diagram is ever embedded for it) still shows its hint's drawing
        assert merged["BGC_009_NC_007199.1"]["structure_route"] != "A_ASSEMBLE"
        assert WILDCARD_LABEL in merged["BGC_009_NC_007199.1"]["hint_smiles"][0]["svg_content"]
        assert "raichu_product_svg_content" not in merged["BGC_009_NC_007199.1"]

    @pytest.mark.parametrize(
        "recorded",
        [
            "../outside.svg",  # a relative path that leaves the tree
            "chemical_structure/../../outside.svg",
            "<tree>/chemical_structure/hints/BGC_009_NC_007199.1_hint_1.svg",  # an absolute path, even to the tree's own drawing
            "chemical_structure/hints/notes.txt",
            "",
        ],
    )
    def test_only_a_relative_svg_inside_the_results_tree_is_read(self, tmp_path: Path, recorded: str) -> None:
        root = sample_dir(tmp_path, DEMO)
        run_chemical_structure(root)
        (tmp_path / "outside.svg").write_text("<svg>not of this tree</svg>", encoding="utf-8")
        (root / "chemical_structure" / "hints" / "notes.txt").write_text("<svg>not a drawing</svg>", encoding="utf-8")
        report_path = root / "chemical_structure" / "chemical_structure.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["predictions"][3]["hint_smiles"][0]["svg"] = recorded.replace("<tree>", str(root))
        report_path.write_text(json.dumps(report), encoding="utf-8")
        assert "svg_content" not in self._merged(root)["BGC_009_NC_007199.1"]["hint_smiles"][0]

    def test_a_missing_drawing_is_skipped_and_an_unreadable_one_is_a_warning(self, tmp_path: Path) -> None:
        root = sample_dir(tmp_path, DEMO)
        run_chemical_structure(root)
        (root / "chemical_structure" / "hints" / "BGC_009_NC_007199.1_hint_1.svg").unlink()
        (root / "chemical_structure" / "hints" / "BGC_008_NC_007199.1_hint_1.svg").write_bytes(b"\xff\xfe not utf-8")
        data = read_consolidated_dataset(root / "consolidated" / "fungi_bgc_consolidated.json")
        enrichment = merge_step_reports(data, root)
        merged = {b["consolidated_id"]: b["structure_prediction"] for b in enrichment.data["bgcs"]}
        assert "svg_content" not in merged["BGC_009_NC_007199.1"]["hint_smiles"][0]
        assert "svg_content" not in merged["BGC_008_NC_007199.1"]["hint_smiles"][0]
        assert len(enrichment.warnings) == 1 and "BGC_008_NC_007199.1_hint_1.svg" in enrichment.warnings[0]
        assert "kept as text" in enrichment.warnings[0]

    def test_a_report_without_drawings_gets_none(self, tmp_path: Path) -> None:
        root = sample_dir(tmp_path, DEMO)
        run_chemical_structure(root)
        report_path = root / "chemical_structure" / "chemical_structure.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        for prediction in report["predictions"]:
            for hint in prediction["hint_smiles"]:
                del hint["svg"], hint["svg_method"]
        report_path.write_text(json.dumps(report), encoding="utf-8")
        assert all("svg_content" not in h for r in self._merged(root).values() for h in r["hint_smiles"])
