"""Rebuild ``web/src/tests/structureScope.records.json`` (T454): a real Chemical Structure, Chemical Classification and Bioactivity & Properties record, carrying the scope.

usage (the root environment, ``PYTHONPATH=src``)::

    python tests/fixtures/structure_scope/build_web_records.py web/src/tests/chemicalStructure.scenarios.json web/src/tests/structureScope.records.json

The input is the ``mapok`` situation of ``chemicalStructure.scenarios.json``: the demo Af293 chromosome 6 BGC_008 as the real ``funsuite chemical-structure``, ``chemical-classification`` and
``bioactivity-properties`` wrote it before T454 (NP-Classifier ``Cyclic peptides``, mass 399.45, QED 0.475, RAIChU's drawing). Nothing is re-run; the record is read and the fields T454 adds are made by
the code that makes them, never typed: ``structure_routing.structure_scope_for`` for the Chemical Structure record (and ``SCOPE_METHOD``), ``tool_scope.carried_route`` for what Chemical
Classification and Bioactivity & Properties copy, ``StructureCompleteness`` for ``wildcard_status``. Three cases are written: ``scoped`` (the three records as a run since T454 writes them),
``older`` (the same records as the report on disk is: no scope, a flag without ``wildcard_status``) and ``fragment`` (a derived record whose SMILES has a wildcard atom).
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

from funsuite_bgc_np.consolidation.models import StructureCompleteness
from funsuite_bgc_np.structure_completeness import TOOLKIT_PIKACHU, assess_structure
from funsuite_bgc_np.structure_routing import SCOPE_METHOD, structure_scope_for
from funsuite_bgc_np.tool_scope import carried_route

FRAGMENT_SMILES = "OC(=O)C[*]"


def scoped(bgc: dict) -> dict:
    """The record a run since T454 writes: the scope from the rule, carried by ``carried_route``, the flag with both words."""
    out = copy.deepcopy(bgc)
    structure = out["structure_prediction"]
    smiles = structure.get("predicted_structure_smiles")
    scope = structure_scope_for(smiles)
    structure["structure_scope"], structure["structure_scope_method"] = scope, SCOPE_METHOD if scope else None
    carried = carried_route(structure).scope
    for key in ("chemical_classification", "bioactivity_properties"):
        out[key]["structure_scope"] = carried
    for key in ("structure_prediction", "chemical_classification", "bioactivity_properties"):
        flag = out[key].get("structure_completeness")
        if flag:
            out[key]["structure_completeness"] = StructureCompleteness.model_validate(flag).model_dump(mode="json")
    return out


def fragment(bgc: dict) -> dict:
    """A derived case: the same record with a wildcard SMILES, flagged the way Chemical Structure flags it (PIKAChU)."""
    out = scoped(bgc)
    flag = assess_structure(FRAGMENT_SMILES, toolkit=TOOLKIT_PIKACHU)
    assert flag is not None
    out["structure_prediction"]["predicted_structure_smiles"] = FRAGMENT_SMILES
    for key in ("structure_prediction", "chemical_classification", "bioactivity_properties"):
        out[key]["structure_completeness"] = flag.model_dump(mode="json")
    return out


def main(scenarios: Path, out: Path) -> None:
    bgc = json.loads(scenarios.read_text(encoding="utf-8"))["mapok"]["bgcs"][0]
    for key in ("structure_prediction", "chemical_classification", "bioactivity_properties"):
        assert "structure_scope" not in bgc[key], "the input must be a record written before T454"
    records = {
        "source": "BGC_008 of Af293 chromosome 6 (chemicalStructure.scenarios.json, mapok), read, not re-run; the T454 fields are made by structure_scope_for, carried_route and StructureCompleteness",
        "older": bgc,
        "scoped": scoped(bgc),
        "fragment": fragment(bgc),
    }
    out.write_text(json.dumps(records, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
