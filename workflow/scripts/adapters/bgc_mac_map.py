"""Adapter for BGC-MAC (class prediction) and BGC-MAP (product matching), Lu et al. 2025.

Shells out to ``funsuite bgc-mac`` / ``funsuite bgc-map`` (T43), which run the upstream
EvoCatalysis/BGC_annotation code through the batch driver or, with ``upstream_cli``, the
unmodified ``experiment/predict_new.py`` as a subprocess, both with the interpreter of
``FUNSUITE_BGC_MAC_MAP_ENV`` (conda env ``funsuite-bgc-mac-map``, T85). Nothing is downloaded at run time: the
checkpoints and ESM-2 weights must have been installed by ``funsuite setup``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter

#: Flag ``funsuite chemical-classification`` takes when ``chemical_classification.bgc_mac.enabled`` is true (opt-in since
#: decision 55, T455): without it Chemical Classification runs no BGC-MAC. The standalone ``funsuite bgc-mac`` of the adapter below is
#: unchanged.
BGC_MAC_ENABLE_FLAG = "--bgc-mac"


def bgc_mac_enabled(config: dict[str, Any] | None) -> bool:
    """Whether ``chemical_classification.bgc_mac.enabled`` asks for BGC-MAC: only a true value does (opt-in, decision 55).

    A missing key, ``false``, ``null`` and every other spelling mean off; ``"true"``, ``"yes"``, ``"on"`` and ``"1"``
    (what ``snakemake --config`` produces) mean on, as for CHAMOIS (``chamois_enabled``).
    """
    value = (config or {}).get("enabled")
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return value is True


def bgc_mac_cli_options(config: dict[str, Any] | None) -> list[str]:
    """CLI flags of ``funsuite chemical-classification`` for the ``chemical_classification.bgc_mac:`` config section.

    Opt-in (decision 55, T455): ``enabled: true`` becomes ``--bgc-mac``; anything else returns no flag, so no BGC-MAC run
    happens, every ``bgc_mac_*`` field stays ``null`` and the report says ``bgc_mac: not_requested``. Another key is
    ignored here; the workflow refuses it when it is parsed (T367).
    """
    return [BGC_MAC_ENABLE_FLAG] if bgc_mac_enabled(config) else []


class BgcMacMapAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite bgc-mac`` and ``funsuite bgc-map`` commands.

    ``config`` keys:

    * ``mode``: ``"mac"`` (default; BGC-MAC class probabilities for a GenBank file or a
      directory of ``.gbk`` files) or ``"map"`` (BGC-MAP match probabilities of candidate SMILES
      against one GenBank file).
    * ``smiles`` (str) or ``smiles_file`` (path): candidates for ``mode="map"`` (required).
    * ``cache_dir``: directory for the ESM-2 embedding cache (batch driver mode only).
    * ``upstream_cli``: ``True`` runs upstream's ``predict_new.py`` and parses its CSV.
    * ``output_name``: file name of the JSON written into ``output_dir``.
    """

    name: str = "bgc_mac_map"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        mode = str(cfg.get("mode", "mac")).lower().strip()
        if mode not in ("mac", "map"):
            raise ValueError(f"BgcMacMapAdapter: mode must be 'mac' or 'map', got {mode!r}")

        output_dir.mkdir(parents=True, exist_ok=True)
        default_name = "bgc_mac_predictions.json" if mode == "mac" else "bgc_map_scores.json"
        output_path = output_dir / str(cfg.get("output_name", default_name))

        cmd: list[str] = ["funsuite", f"bgc-{mode}", str(input_path), "--output", str(output_path)]
        if mode == "map":
            if cfg.get("smiles"):
                cmd.extend(["--smiles", str(cfg["smiles"])])
            elif cfg.get("smiles_file"):
                cmd.extend(["--smiles-file", str(cfg["smiles_file"])])
            else:
                raise ValueError("BgcMacMapAdapter: mode 'map' needs 'smiles' or 'smiles_file'")
        if cfg.get("cache_dir"):
            cmd.extend(["--cache-dir", str(cfg["cache_dir"])])
        if cfg.get("upstream_cli"):
            cmd.append("--upstream-cli")
        cmd += self.cpus_options(threads)
        cmd += self.log_dir_options(log_file)

        cmd += self.timeout_options()
        self._execute_command(cmd, log_file=log_file)
        return output_path
