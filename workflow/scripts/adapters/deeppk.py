"""Adapter for the Deep-PK REST service (Myung et al. 2024), Step 4 (T91).

Shells out to ``funsuite deeppk``, which submits the unique SMILES as one job to the Deep-PK
web service (``https://biosig.lab.uq.edu.au/deeppk/api/predict`` by default), polls it to a
deadline and records, per molecule and endpoint, the service's own prediction, probability and
interpretation with provenance ``upstream:deep-pk@<retrieval date>``. Nothing is installed
locally and nothing is computed here: a molecule the service refuses or cannot process is listed
under ``failures`` in the output JSON, never filled in; an unreachable service fails the command.
The SMILES leave the machine. Step 4 itself (``funsuite bioactivity``) calls the same client
in-process; this adapter is the standalone tool for any SMILES list. See
``src/funsuite_bgc_np/deeppk.py`` for the verified request/answer contract.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter

#: Flag ``funsuite bioactivity`` takes when ``deeppk.enabled`` is ``false``.
DEEPPK_SKIP_FLAG = "--skip-deeppk"

#: ``config/config.yaml`` ``deeppk:`` key -> CLI option suffix of ``funsuite deeppk``
#: (``--endpoint``) and of ``funsuite bioactivity`` (``--deeppk-endpoint``).
DEEPPK_OPTION_KEYS: tuple[tuple[str, str], ...] = (
    ("endpoint", "endpoint"),
    ("pred_type", "pred-type"),
    ("timeout_s", "timeout"),
    ("max_retries", "retries"),
    ("poll_interval_s", "poll-interval"),
    ("job_timeout_s", "job-timeout"),
    ("cache_dir", "cache-dir"),
)


def _is_false(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("0", "false", "no", "off")
    return value is False


def deeppk_cli_options(config: dict[str, Any] | None, prefix: str = "--") -> list[str]:
    """CLI flags for the ``deeppk:`` config keys that are set (unknown keys ignored)."""
    cfg = config or {}
    args: list[str] = []
    for key, option in DEEPPK_OPTION_KEYS:
        value = cfg.get(key)
        if value is None or value == "":
            continue
        args.extend([f"{prefix}{option}", str(value)])
    return args


def deeppk_bioactivity_options(config: dict[str, Any] | None) -> list[str]:
    """``funsuite bioactivity`` flags for the ``deeppk:`` section.

    ``enabled: false`` becomes ``--skip-deeppk`` (no SMILES is sent, every ``deeppk`` block stays
    ``null``); otherwise the set keys become ``--deeppk-*`` options.
    """
    cfg = config or {}
    if _is_false(cfg.get("enabled")):
        return [DEEPPK_SKIP_FLAG]
    return deeppk_cli_options(cfg, prefix="--deeppk-")


class DeepPKAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite deeppk`` command.

    ``input_path`` is a Step 2 predictions JSON, a Step 1 consolidated JSON, a Step 3 report
    or a text file with one SMILES per line. ``config`` keys: ``endpoint``, ``pred_type``,
    ``timeout_s``, ``max_retries``, ``poll_interval_s``, ``job_timeout_s``, ``cache_dir`` (as in
    ``config/config.yaml``) and ``output_name`` (default ``deeppk_results.json``).
    """

    name: str = "deeppk"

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
        output_path = output_dir / str(cfg.get("output_name", "deeppk_results.json"))

        cmd: list[str] = [
            "funsuite",
            "deeppk",
            "--input",
            str(input_path),
            "--output",
            str(output_path),
        ]
        cmd.extend(deeppk_cli_options(cfg))
        if log_file:
            cmd.extend(["--log-dir", str(Path(log_file).parent)])

        self._execute_command(cmd, log_file=log_file)
        return output_path
