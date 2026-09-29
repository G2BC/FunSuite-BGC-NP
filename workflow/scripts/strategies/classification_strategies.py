"""Step 3 Chemical Classification strategies."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .base import run_step_command, ChemicalClassificationStrategy

try:
    from ..adapters.chamois import chamois_cli_options
    from ..adapters.classyfire import classyfire_cli_options
    from ..adapters.npclassifier import npclassifier_cli_options
except (ImportError, ValueError):
    from adapters.chamois import chamois_cli_options
    from adapters.classyfire import classyfire_cli_options
    from adapters.npclassifier import npclassifier_cli_options

logger = logging.getLogger(__name__)


class BgcMacClassificationStrategy(ChemicalClassificationStrategy):
    """Step 3 via ``funsuite classify``: BGC-MAC ensemble, CHAMOIS ChemOnt classes per region,
    MIBiG-hit class, FunSuite class rule and the NPClassifier and ClassyFire REST answers per
    unique Step 2 SMILES.

    ``config["npclassifier"]`` / ``config["classyfire"]`` (the ``npclassifier:`` /
    ``classyfire:`` sections of ``config/config.yaml``) are forwarded as ``--npclassifier-*`` /
    ``--classyfire-*`` flags; ``enabled: false`` passes ``--skip-npclassifier`` /
    ``--skip-classyfire`` so no request is made to that service (offline hosts).
    CHAMOIS is opt-in (T101): only ``config["chamois"]`` (the ``step3.chamois:`` section) with
    ``enabled: true`` passes ``--chamois``; otherwise no flag is passed and no CHAMOIS run happens.
    """

    name: str = "bgc_mac"

    def classify(
        self,
        structures_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
        threads: int | None = None,
    ) -> tuple[Path, Path]:
        cfg = config or {}
        np_cfg = cfg.get("npclassifier") or {}
        cf_cfg = cfg.get("classyfire") or {}
        output_json.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "funsuite",
            "classify",
            str(structures_json),
            "--output",
            str(output_json),
            "--output-tsv",
            str(output_tsv),
        ]
        if np_cfg.get("enabled", True) is False:
            cmd.append("--skip-npclassifier")
        else:
            cmd.extend(npclassifier_cli_options(np_cfg, prefix="--npclassifier-"))
        if cf_cfg.get("enabled", True) is False:
            cmd.append("--skip-classyfire")
        else:
            cmd.extend(classyfire_cli_options(cf_cfg, prefix="--classyfire-"))
        cmd.extend(chamois_cli_options(cfg.get("chamois") or {}))

        run_step_command(cmd, name="BgcMacClassificationStrategy", timeout_key="step3", config=config, log_file=log_file, threads=threads)

        return output_json, output_tsv
