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
        if log_file:
            cmd.extend(["--log-dir", str(Path(log_file).parent)])

        cmd += self.timeout_options()
        self._execute_command(cmd, log_file=log_file)
        return output_path
