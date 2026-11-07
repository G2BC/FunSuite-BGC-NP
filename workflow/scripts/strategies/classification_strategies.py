"""Chemical Classification strategies."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .base import run_step_command, ChemicalClassificationStrategy

try:
    from ..adapters.bgc_mac_map import bgc_mac_cli_options
    from ..adapters.chamois import chamois_cli_options
    from ..adapters.classyfire import classyfire_cli_options
    from ..adapters.npclassifier import refuse_retired_npclassifier_keys
except (ImportError, ValueError):
    from adapters.bgc_mac_map import bgc_mac_cli_options
    from adapters.chamois import chamois_cli_options
    from adapters.classyfire import classyfire_cli_options
    from adapters.npclassifier import refuse_retired_npclassifier_keys

logger = logging.getLogger(__name__)


class BgcMacClassificationStrategy(ChemicalClassificationStrategy):
    """Chemical Classification via ``funsuite chemical-classification``: MIBiG-hit class, FunSuite class rule, upstream NP-Classifier
    (run locally, T191), the ClassyFire REST answers per unique Chemical Structure SMILES and, only when asked for (opt-in), the
    BGC-MAC secondary opinion and the CHAMOIS ChemOnt classes per region.

    The strategy keeps its registered name ``bgc_mac`` (``chemical_classification.method``): the name predates decision 55
    and renaming it would break every config that sets it. It no longer implies a BGC-MAC run.

    ``config["classyfire"]`` (the ``classyfire:`` section of ``config/config.yaml``) is forwarded
    as ``--classyfire-*`` flags; ``enabled: false`` of that section or of ``config["npclassifier"]``
    passes ``--skip-classyfire`` / ``--skip-npclassifier`` (NP-Classifier has no other setting:
    the removed REST keys are refused).
    CHAMOIS is opt-in (T101): only ``config["chamois"]`` (the ``chemical_classification.chamois:`` section) with
    ``enabled: true`` passes ``--chamois``; otherwise no flag is passed and no CHAMOIS run happens.
    BGC-MAC is opt-in since decision 55 (T455), the same way: only ``config["bgc_mac"]`` (the
    ``chemical_classification.bgc_mac:`` section) with ``enabled: true`` passes ``--bgc-mac``; its record says it is a
    secondary opinion and states its measured correctness (``funsuite chemical-classification --help``).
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
        refuse_retired_npclassifier_keys(np_cfg)
        cf_cfg = cfg.get("classyfire") or {}
        output_json.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "funsuite",
            "chemical-classification",
            str(structures_json),
            "--output",
            str(output_json),
            "--output-tsv",
            str(output_tsv),
        ]
        if np_cfg.get("enabled", True) is False:
            cmd.append("--skip-npclassifier")
        if cf_cfg.get("enabled", True) is False:
            cmd.append("--skip-classyfire")
        else:
            cmd.extend(classyfire_cli_options(cf_cfg, prefix="--classyfire-"))
        cmd.extend(bgc_mac_cli_options(cfg.get("bgc_mac") or {}))
        cmd.extend(chamois_cli_options(cfg.get("chamois") or {}))

        run_step_command(cmd, name="BgcMacClassificationStrategy", timeout_key="chemical_classification", config=config, log_file=log_file, threads=threads)

        return output_json, output_tsv
