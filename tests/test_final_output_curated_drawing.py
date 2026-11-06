"""T721: a merged dataset whose curated structures carry the drawing the server's merge embeds (``svg_content``, T618) is read back by ``funsuite export``.

Two Starships of the curated batch of 2026-11-06 (SSB002279.1, SSB001884.1) wrote no final output: ``CuratedStructure`` refuses unknown keys and the export validates the merged
dataset before it writes the GenBank and GFF3. A tiny synthetic tree (``final_genes_testkit``: it has BGC Mining's GenBank, so the export reaches that validation); no tool runs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from funsuite_bgc_np.consolidation.models import CuratedStructure
from funsuite_bgc_np.final_output import export_final_output
from funsuite_bgc_np.server.pipeline_runner import _embed_curated_svgs
from final_genes_testkit import report, tree

DRAWING = '<svg width="116" height="80"><line/></svg>'


def _structure(**extra: object) -> dict:
    return {
        "key": "gliotoxin", "name": "gliotoxin", "smiles": "CCO", "structure_source": "mibig", "structure_origin": "curated:mibig:BGC0003307",
        "record_id": "R1", "label": "S1", "claim": "curated_compound_set", "svg": "chemical_structure/curated_structures/a.svg", **extra,
    }


def test_the_embedded_drawing_is_dropped_and_every_other_unknown_key_is_still_refused() -> None:
    structure = CuratedStructure.model_validate(_structure(svg_content=DRAWING))
    assert "svg_content" not in structure.model_dump() and structure.svg == "chemical_structure/curated_structures/a.svg"
    with pytest.raises(ValidationError, match="extra_forbidden"):
        CuratedStructure.model_validate(_structure(svg_contents=DRAWING))


def test_export_writes_the_final_output_of_a_merged_dataset_with_embedded_curated_drawings(tmp_path: Path) -> None:
    data = report()
    prediction = {"bgc_id": "BGC_001", "consensus_class": "Terpene", "status": "Eligible - Processed", "curated_structures": [_structure()]}
    drawings = tmp_path / "S" / "chemical_structure" / "curated_structures"
    drawings.mkdir(parents=True)
    (drawings / "a.svg").write_text(DRAWING, encoding="utf-8")
    warnings: list[str] = []
    _embed_curated_svgs(prediction, tmp_path / "S", warnings)  # what the server's merge writes into the dataset
    assert prediction["curated_structures"][0]["svg_content"] == DRAWING and warnings == []
    data["bgcs"][0]["structure_prediction"] = prediction
    root = tree(tmp_path, data)
    export_final_output(root)
    out = root / "h_final_output"
    assert (out / "S.gbk").is_file() and (out / "S.gff3").is_file()
    final = json.loads((out / "S.json").read_text(encoding="utf-8"))
    assert final["bgcs"][0]["structure_prediction"]["curated_structures"][0]["svg_content"] == DRAWING  # the final JSON is the merged dataset: it keeps the drawing
