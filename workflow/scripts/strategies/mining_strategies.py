"""Step 1 BGC Mining strategies."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any

from .base import MiningStrategy

logger = logging.getLogger(__name__)


class ConsensusMiningStrategy(MiningStrategy):
    """Consensus mining strategy coordinating multi-tool mining with FunSuite consensus consolidation."""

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
        cmd = ["funsuite", "consolidate", str(genome_path)]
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

        logger.info(f"[ConsensusMiningStrategy] Executing: {' '.join(cmd)}")
        if log_file:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(log_file, "a", encoding="utf-8") as f:
                subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, check=True)
        else:
            subprocess.run(cmd, check=True)

        consolidated_json = output_dir / "consolidated" / "fungi_bgc_consolidated.json"
        return consolidated_json
