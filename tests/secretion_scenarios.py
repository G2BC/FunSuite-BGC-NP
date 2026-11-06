"""The scenarios of T681's regression: sixteen genes whose rows cover every secretion class and reason that existed before TargetP 2.0 (T481, T501).

``tests/fixtures/annotation/secretion/golden_without_targetp.json`` holds what reconciliation said of each scenario **before** the card (the code of the base,
policies 1.34.0, run on these same rows by ``scenario_facts``), and ``tests/test_targetp.py`` runs the scenarios again with TargetP not run and compares: the
acceptance of T681 is that, without TargetP, every existing secretion class, reason and GPI reading is byte for byte what it was. The rows are the synthetic
ones of ``test_annotation_secretion`` (built through the contract's own model), never a tool's output.

Run ``python tests/secretion_scenarios.py <out.json>`` with the code of the base on ``PYTHONPATH`` to rewrite the golden (a maintainer's step: it records the base's
answers, so it is run on the commit the card branched from, never on the card's own code).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_annotation_reconcile import ALL_DONE, done, run  # noqa: E402
from test_annotation_secretion import (  # noqa: E402
    SECRETION_RUNS,
    deeploc,
    er,
    helix,
    lipid,
    resources,
    sp,
    topology_check,
)

WITHOUT_DEEPTMHMM2 = [r for r in SECRETION_RUNS if r.tool != "DeepTMHMM2"]
WITHOUT_DEEPLOC = [r for r in SECRETION_RUNS if r.tool != "DeepLoc"]
WITH_PHOBIUS = [*SECRETION_RUNS, done("localization", "Phobius")]


def scenarios() -> dict[str, dict[str, Any]]:
    """name -> ``{"rows": [...], "runs": [...], "ppv": float | None}`` (``ppv`` the calibration's PPV of the proxy, ``None``: never measured)."""
    return {
        "classical": {"rows": [sp(), deeploc("G1", "Extracellular"), deeploc("G1", "Soluble", call="membrane_type")], "runs": SECRETION_RUNS},
        "helix_after_signal_peptide": {"rows": [sp(end=20), helix(start=60, end=80), deeploc("G1", "Cell membrane")], "runs": SECRETION_RUNS},
        "helix_inside_signal_peptide": {"rows": [sp(end=24), helix(start=5, end=26), deeploc("G1", "Extracellular")], "runs": SECRETION_RUNS},
        "er_retention": {"rows": [sp(), er(), deeploc("G1", "Endoplasmic reticulum")], "runs": SECRETION_RUNS},
        "er_broad_only": {"rows": [sp(), er(motif="QDEL", classical=False), deeploc("G1", "Extracellular")], "runs": SECRETION_RUNS},
        "gpi_proxy": {"rows": [sp(), lipid(), deeploc("G1", "Cell membrane")], "runs": SECRETION_RUNS},
        "every_reason": {"rows": [sp(), helix(), er(), lipid(), deeploc("G1", "Cell membrane")], "runs": SECRETION_RUNS},
        "topology_not_assessed": {"rows": [sp(), topology_check(), deeploc("G1", "Extracellular")], "runs": SECRETION_RUNS},
        "no_tm_source": {"rows": [sp(), deeploc("G1", "Extracellular")], "runs": WITHOUT_DEEPTMHMM2},
        "phobius_answers": {"rows": [sp(), topology_check(), deeploc("G1", "Extracellular")], "runs": WITH_PHOBIUS},
        "gpi_never_measured": {"rows": [sp(), lipid(), deeploc("G1", "Cell membrane")], "runs": SECRETION_RUNS, "ppv": None},
        "gpi_ppv_below_minimum": {"rows": [sp(), deeploc("G1", "Extracellular")], "runs": SECRETION_RUNS, "ppv": 0.79},
        "deeploc_not_run": {"rows": [sp()], "runs": WITHOUT_DEEPLOC},
        "deeploc_extracellular_only": {"rows": [deeploc("G1", "Extracellular"), deeploc("G1", "Soluble", call="membrane_type")], "runs": SECRETION_RUNS},
        "not_secreted": {"rows": [deeploc("G1", "Cytoplasm")], "runs": SECRETION_RUNS},
        "signalp_not_run": {"rows": [deeploc("G1", "Extracellular")], "runs": ALL_DONE},
    }


#: The classes and reasons that existed before the card, and the summary keys the golden compares (the card adds ``targetp_only`` and a ``targetp`` block).
OLD_CLASSES = ("classical", "sp_retained", "topology_not_assessed", "gpi_not_assessed", "deeploc_extracellular_only", "not_secreted")


def scenario_facts(scenario: dict[str, Any]) -> dict[str, Any]:
    """What reconciliation says of one scenario's gene and of the run's secretion summary, in the fields that existed before the card."""
    result = run(scenario["rows"], tool_runs=scenario["runs"], res=resources(scenario.get("ppv", 0.90)))
    gene = result.genes[0]
    secretion = result.summary["secretion"]
    return {
        "secretion_class": gene.secretion_class,
        "secretion_reasons": list(gene.secretion_reasons),
        "gpi_proxy": gene.gpi_proxy,
        "role": gene.role,
        "level": gene.level,
        "flags": sorted(gene.flag_names),
        "tm_count": gene.tm_count,
        "evidence_ids": sorted(gene.evidence_ids),
        "summary_sentence": gene.summary,
        "genes_by_class": {name: secretion["genes_by_class"][name] for name in OLD_CLASSES},
        "genes_by_reason": dict(sorted(secretion["genes_by_reason"].items())),
        "genes_without_class": secretion["genes_without_class"],
        "gpi_proxy_summary": secretion["gpi_proxy"],
    }


def facts() -> dict[str, Any]:
    return {name: scenario_facts(scenario) for name, scenario in scenarios().items()}


if __name__ == "__main__":
    target = Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(facts(), indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")
    print(f"wrote {len(scenarios())} scenarios to {target}")
