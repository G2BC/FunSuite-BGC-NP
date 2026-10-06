"""Real upstream NP-Classifier through the batch driver (T191): the pinned clone, the three Keras models.

Integration tier: it needs what ``funsuite setup --tools npclassifier`` installs (the pinned clone, the
three Zenodo models, the ``funsuite-npclassifier`` environment, reached through
``FUNSUITE_NPCLASSIFIER_ENV``) and skips naming what is missing. One driver process loads the models once
(a few seconds on a CPU) and answers the 71 SMILES of ``tests/fixtures/npclassifier`` in about 4 s.

The oracle is what the public GNPS2 service answered for the same SMILES on 2026-10-06: the local models,
run through upstream's own function with RDKit 2021.03.5, must give the same four fields for every one.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from funsuite_bgc_np.npclassifier import NPClassifierDriver, check_npclassifier_health

pytestmark = pytest.mark.integration

FIXTURE = Path(__file__).parent / "fixtures" / "npclassifier" / "gnps2_service_answers_2026-10-06.json"
FIELDS = ("pathway_results", "superclass_results", "class_results", "isglycoside")


def _ready() -> None:
    health = check_npclassifier_health()
    if not health["ready"]:
        pytest.skip("NP-Classifier is not ready on this host: " + "; ".join(health["errors"]))


def test_the_local_models_give_the_answers_the_service_gave() -> None:
    _ready()
    recorded = json.loads(FIXTURE.read_text(encoding="utf-8"))["answers"]
    driver = NPClassifierDriver()

    results, failures = driver.classify_many([entry["smiles"] for entry in recorded])

    assert failures == [] and driver.runs == 1  # one process, the models loaded once
    different = [
        entry["smiles"]
        for entry in recorded
        if {field: entry[field] for field in FIELDS}
        != {
            "pathway_results": list(results[entry["smiles"]].pathway_results),
            "superclass_results": list(results[entry["smiles"]].superclass_results),
            "class_results": list(results[entry["smiles"]].class_results),
            "isglycoside": results[entry["smiles"]].isglycoside,
        }
    ]
    assert different == []
    assert len(recorded) == 71


def test_an_unparseable_smiles_is_upstreams_own_error_and_a_fragment_is_withheld() -> None:
    _ready()
    driver = NPClassifierDriver()
    results, failures = driver.classify_many(["CC(=O)Oc1ccccc1C(=O)O", "not-a-smiles", "OC(=O)C[*]"])
    assert list(results) == ["CC(=O)Oc1ccccc1C(=O)O"]
    by_smiles = {f["smiles"]: f for f in failures}
    assert by_smiles["OC(=O)C[*]"]["withheld"] is True
    assert "ArgumentError" in by_smiles["not-a-smiles"]["message"] and "AddHs" in by_smiles["not-a-smiles"]["message"]
    assert "withheld" not in by_smiles["not-a-smiles"]
    assert driver.runs == 1
