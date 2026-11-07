"""Adapter for ADMET-AI (Swanson et al. 2024), Bioactivity & Properties (T40).

Shells out to ``funsuite admet-ai``, which writes the unique SMILES to a one-column CSV, runs
the upstream ``admet_predict --data_path in.csv --save_path preds.csv --smiles_column smiles``
command (admet_ai 2.0.1, whose Chemprop ensembles and DrugBank reference set ship inside the
wheel: nothing is downloaded) and parses the CSV it writes. Every value is ADMET-AI's own:
the RDKit physicochemical block (``molecular_weight``, ``logP``, ``hydrogen_bond_acceptors``,
``hydrogen_bond_donors``, ``Lipinski``, ``QED``, ``stereo_centers``, ``tpsa``, ``PAINS_alert``,
``BRENK_alert``, ``NIH_alert``), the TDC ADMET endpoints and the DrugBank percentiles. A SMILES
RDKit rejects is listed under ``failures`` in the output JSON, never filled. Bioactivity & Properties itself
(``funsuite bioactivity-properties``) runs the same command in-process; this adapter is the standalone
tool for any SMILES list. Both must run in ``workflow/envs/admet_ai.yaml``
(``admet_predict`` on PATH). See ``src/funsuite_bgc_np/admet_ai.py`` for the verified
command-line and CSV contract.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter

#: Flag ``funsuite bioactivity-properties`` takes when ``bioactivity_properties.admet_ai.enabled`` is ``false``.
ADMET_AI_SKIP_FLAG = "--skip-admet-ai"


def _is_false(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("0", "false", "no", "off")
    return value is False


def admet_ai_cli_options(config: dict[str, Any] | None) -> list[str]:
    """CLI flags of ``funsuite bioactivity-properties`` for the ``bioactivity_properties.admet_ai:`` config section.

    ``enabled: false`` becomes ``--skip-admet-ai`` (ADMET-AI is not called; the logP / TPSA /
    HBD / HBA / QED / Lipinski fields stay ``null``, ``not_computed``). Another key is ignored here; the workflow
    refuses it when it is parsed (T367).
    """
    cfg = config or {}
    if _is_false(cfg.get("enabled")):
        return [ADMET_AI_SKIP_FLAG]
    return []


class AdmetAiAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite admet-ai`` command.

    ``input_path`` is a Chemical Structure predictions JSON, a BGC Mining consolidated JSON, a Chemical Classification report
    or a text file with one SMILES per line. ``config`` keys: ``output_name`` (default
    ``admet_ai_results.json``) and ``workdir_name`` (default ``admet_ai``: the directory under
    ``output_dir`` that keeps the raw ``admet_ai_input.csv`` / ``admet_ai_predictions.csv``).
    """

    name: str = "admet_ai"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / str(cfg.get("output_name", "admet_ai_results.json"))
        workdir = output_dir / str(cfg.get("workdir_name", "admet_ai"))

        cmd: list[str] = [
            "funsuite",
            "admet-ai",
            "--input",
            str(input_path),
            "--output",
            str(output_path),
            "--workdir",
            str(workdir),
        ]
        cmd += self.cpus_options(threads)
        cmd += self.log_dir_options(log_file)

        cmd += self.timeout_options()
        self._execute_command(cmd, log_file=log_file)
        return output_path
