"""Adapter for the NPClassifier REST service (Kim et al. 2021), Step 3 (T38).

Shells out to ``funsuite npclassifier``, which sends one ``GET /classify?smiles=`` per unique
SMILES to the configured endpoint (the public GNPS2 deployment ``https://npclassifier.gnps2.org``
by default, or a self-hosted mwang87/NP-Classifier started from its ``docker-compose.yml``),
with an on-disk cache and bounded retries. Nothing is installed locally and nothing is
computed here: a SMILES the service cannot classify is listed under ``failures`` in the
output JSON, never invented. See ``src/funsuite_bgc_np/npclassifier.py`` for the verified
request/answer contract.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter

#: ``config/config.yaml`` ``npclassifier:`` key -> CLI option suffix of ``funsuite npclassifier``
#: (``--endpoint``) and of ``funsuite classify`` (``--npclassifier-endpoint``).
NPCLASSIFIER_OPTION_KEYS: tuple[tuple[str, str], ...] = (
    ("endpoint", "endpoint"),
    ("timeout_s", "timeout"),
    ("max_retries", "retries"),
    ("requests_per_second", "rate"),
    ("cache_dir", "cache-dir"),
)


def npclassifier_cli_options(config: dict[str, Any] | None, prefix: str = "--") -> list[str]:
    """CLI flags for the ``npclassifier:`` config keys that are set (unknown keys ignored)."""
    cfg = config or {}
    args: list[str] = []
    for key, option in NPCLASSIFIER_OPTION_KEYS:
        value = cfg.get(key)
        if value is None or value == "":
            continue
        args.extend([f"{prefix}{option}", str(value)])
    return args


class NPClassifierAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite npclassifier`` command.

    ``input_path`` is a Step 2 predictions JSON, a Step 1 consolidated JSON, a Step 3 report
    or a text file with one SMILES per line. ``config`` keys: ``endpoint``, ``timeout_s``,
    ``max_retries``, ``requests_per_second``, ``cache_dir`` (as in ``config/config.yaml``)
    and ``output_name`` (default ``npclassifier_results.json``).
    """

    name: str = "npclassifier"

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
        output_path = output_dir / str(cfg.get("output_name", "npclassifier_results.json"))

        cmd: list[str] = [
            "funsuite",
            "npclassifier",
            "--input",
            str(input_path),
            "--output",
            str(output_path),
        ]
        cmd.extend(npclassifier_cli_options(cfg))
        if log_file:
            cmd.extend(["--log-dir", str(Path(log_file).parent)])

        self._execute_command(cmd, log_file=log_file)
        return output_path
