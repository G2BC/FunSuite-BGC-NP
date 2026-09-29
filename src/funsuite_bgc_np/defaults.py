"""Default thresholds of the Step 1 tools: the one table every entry point reads (T62).

A value flows config -> CLI flag -> adapter/rule -> package. ``config/config.yaml`` states
the same values under the same section and key names (pinned by
``tests/test_workflow_patterns.py``), the ``funsuite`` flags take their defaults from here,
and the Snakemake adapters and rules pass a flag only when its config key is set, so they
keep no copy of their own. The web runner passes none of these values, so it runs with the
package defaults, which equal this table (the same test pins the library signatures).

This module imports nothing from the package, so any module can import it.
"""

from __future__ import annotations

from typing import Any

TOOL_DEFAULTS: dict[str, dict[str, Any]] = {
    # `funsuite antismash --annotation-profile` (comprehensive, standard or minimal).
    "antismash": {"annotation_profile": "comprehensive"},
    # f-BGM (`f-bgm.py` at 1d5430b): upstream sets no default for either score option, so
    # FunSuite picks the top-ratio rule; a threshold, when given, takes precedence over it.
    # `n_submodel` 16 is upstream's default.
    "fbgm": {
        "pred_score_top_ratio": 0.01,
        "pred_score_threshold": None,
        "n_submodel": 16,
    },
    # FunBGCeX 1.0.1: upstream's own defaults (`funbgcex/main.py`).
    "funbgcex": {
        "mode": "all",
        "gap": 2500,
        "bgc_gap": 15000,
        "min_length": 200,
        "num_checked": 20,
        "min_identity": 50,
        "additional_genes": 0,
    },
    # PF05141 anchor scan (pyhmmer E-value).
    "icsbgc": {"evalue": 1.0e-4},
    # DIAMOND E-value of the MIBiG search: antiSMASH KnownClusterBlast's fixed value
    # (`mibig_blast.KCB_EVALUE`), used by `funsuite mibig-blast` and by the search inside
    # consolidation alike.
    "mibig_blast": {"evalue": 1.0e-5},
    # BiG-SCAPE 2 `--gcf-cutoffs` and `--classify`, for `funsuite bigscape` and for the
    # pre-consolidation run inside `funsuite consolidate` alike.
    "bigscape": {"cutoff": 0.30, "classify": "category"},
    # Consensus sweep merge thresholds of `funsuite consolidate`.
    "consolidation": {"min_overlap_bp": 1, "min_overlap_fraction": 0.0},
}
