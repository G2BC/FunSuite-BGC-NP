"""Step 1 BGC Mining strategies."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .base import MiningStrategy, run_step_command

logger = logging.getLogger(__name__)


class ConsensusMiningStrategy(MiningStrategy):
    """Consensus mining strategy coordinating multi-tool mining with FunSuite consensus consolidation.

    Runs ``funsuite consolidate`` on the sample's results directory ``output_dir``: ``threads``
    becomes ``--cpus`` (the cores of the BiG-SCAPE and DIAMOND runs made inside it) and
    ``config["timeout_min"]`` (``timeouts.consolidation``) its ``--timeout-min``, which also
    stops the command past it (T88). ``genome_path`` is the ``--assembly``.
    """

    name: str = "consensus"

    def mine(
        self,
        genome_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 4,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        skip_bigscape = cfg.get("skip_bigscape", False)
        skip_mibig_blast = cfg.get("skip_mibig_blast", False)
        skip_corefinder = cfg.get("skip_corefinder", False)

        # Thresholds are passed only when set: `funsuite consolidate` otherwise applies its
        # own defaults (funsuite_bgc_np.defaults.TOOL_DEFAULTS, T62).
        cmd = [
            "funsuite",
            "consolidate",
            str(output_dir),
            "--assembly",
            str(genome_path),
            "--cpus",
            str(threads),
        ]
        for key, flag in (
            ("min_overlap_bp", "--min-overlap-bp"),
            ("min_overlap_fraction", "--min-overlap-fraction"),
        ):
            if cfg.get(key) is not None:
                cmd += [flag, str(cfg[key])]
        if skip_bigscape:
            cmd.append("--skip-bigscape")
        if skip_mibig_blast:
            cmd.append("--skip-mibig-blast")
        if skip_corefinder:
            cmd.append("--skip-corefinder")

        run_step_command(
            cmd, name="ConsensusMiningStrategy", timeout_key="consolidation", config=cfg, log_file=log_file
        )

        consolidated_json = output_dir / "consolidated" / "fungi_bgc_consolidated.json"
        return consolidated_json
