"""Default thresholds of the Step 1 tools (T62) and time limits of every tool (T88): the tables
every entry point reads.

A value flows config -> CLI flag -> adapter/rule -> package. ``config/config.yaml`` states
the same values under the same section and key names (pinned by
``tests/test_workflow_patterns.py``), the ``funsuite`` flags take their defaults from here,
and the Snakemake adapters and rules pass a flag only when its config key is set, so they
keep no copy of their own. The web runner passes none of these values, so it runs with the
package's own signature defaults, which read this table too (T97; the same test proves it by
importing the package against a table of sentinels).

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

# Wall-clock limit of one run of a tool or step on one sample, in minutes (T88). It flows the
# same way: `timeouts:` in config/config.yaml states these values, the rule scripts pass a set
# key as `--timeout-min` and stop the job past it, and each `funsuite` command takes its
# `--timeout-min` default from here. The limit covers every external program the command runs
# (`consolidation` covers the BiG-SCAPE, DIAMOND and CoreFinder runs made inside
# `funsuite consolidate`; `step2`/`step3`/`step4` the BGC-MAP, BGC-MAC + CHAMOIS and ADMET-AI runs
# made by `funsuite structure`/`classify`/`bioactivity`). Past it the program's whole process group
# is killed and the run fails naming the tool, the limit and this key. The values are hang
# guards, far above the slowest runs measured (antiSMASH, cassis.pl ~40 min per anchor
# upstream, BGC-MAC ~1 h and Step 2 ~1 h on a 30-BGC genome).
TOOL_TIMEOUTS_MIN: dict[str, int] = {
    "antismash": 2880,
    "fbgm": 1440,
    "funbgcex": 1440,
    # cassis.pl runs once per anchor: the limit covers every anchor of the sample.
    "icsbgc": 2880,
    "cassis": 2880,
    "smips": 1440,
    "starfish": 1440,
    "corefinder": 1440,
    "mibig_blast": 1440,
    "bigscape": 1440,
    "consolidation": 2880,
    "step2": 1440,
    "step3": 1440,
    "step4": 1440,
    # The standalone `funsuite bgc-mac` / `bgc-map`, `funsuite admet-ai` and `funsuite chamois`
    # commands (CHAMOIS takes about a second for 31 regions: its limit is a hang guard).
    "bgc_mac_map": 1440,
    "admet_ai": 1440,
    "chamois": 1440,
}

# Short probes (a `--version`, a health check, `conda env list`) and installation commands
# (a clone, an archive extraction, an image pull, a conda environment build) are not tool runs:
# they get these fixed limits, in seconds.
PROBE_TIMEOUT_S = 120
INSTALL_TIMEOUT_S = 6 * 3600
