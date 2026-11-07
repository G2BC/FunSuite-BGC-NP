"""Adapter for the Deep-PK REST service (Myung et al. 2024), Bioactivity & Properties (T91).

Shells out to ``funsuite deeppk``, which submits the unique SMILES as one job to the Deep-PK
web service (``https://biosig.lab.uq.edu.au/deeppk/api/predict`` by default), polls it to a
deadline and records, per molecule and endpoint, the service's own prediction, probability and
interpretation with provenance ``upstream:deep-pk@<retrieval date>``. Nothing is installed
locally and nothing is computed here: a molecule the service refuses or cannot process is listed
under ``failures`` in the output JSON, never filled in; an unreachable service fails the command.
The SMILES leave the machine. Bioactivity & Properties itself (``funsuite bioactivity-properties``) calls the same client
in-process; this adapter is the standalone tool for any SMILES list. See
``src/funsuite_bgc_np/deeppk.py`` for the verified request/answer contract.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter

#: Flag ``funsuite bioactivity-properties`` takes when ``deeppk.enabled`` is true (opt-in, T95): without it
#: Bioactivity & Properties sends nothing to the Deep-PK server.
DEEPPK_ENABLE_FLAG = "--deeppk"

#: ``config/config.yaml`` ``deeppk:`` key -> CLI option suffix of ``funsuite deeppk``
#: (``--endpoint``) and of ``funsuite bioactivity-properties`` (``--deeppk-endpoint``).
DEEPPK_OPTION_KEYS: tuple[tuple[str, str], ...] = (
    ("endpoint", "endpoint"),
    ("pred_type", "pred-type"),
    ("timeout_s", "timeout"),
    ("max_retries", "retries"),
    ("poll_interval_s", "poll-interval"),
    ("job_timeout_s", "job-timeout"),
    ("cache_dir", "cache-dir"),
)


def deeppk_enabled(config: dict[str, Any] | None) -> bool:
    """Whether ``deeppk.enabled`` asks for Deep-PK: only a true value does (opt-in, T95).

    ``true`` and the strings ``"1"``, ``"true"``, ``"yes"`` and ``"on"`` (case and surrounding space
    ignored: ``snakemake --config 'deeppk={enabled: true}'`` gives the string) enable it. A missing
    key, ``false``, ``null`` and every other value mean off: the SMILES go to an external server,
    so nothing is sent unless the config says ``enabled: true``. The ``onstart`` gate reads the
    switch with ``setup_tools.bioactivity_properties_options_from_config``, which a test keeps equal to this.
    """
    value = (config or {}).get("enabled")
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return value is True


def deeppk_cli_options(config: dict[str, Any] | None, prefix: str = "--") -> list[str]:
    """CLI flags for the ``deeppk:`` config keys that are set (a key not listed here is ignored here; the workflow
    refuses it when it is parsed, T367)."""
    cfg = config or {}
    args: list[str] = []
    for key, option in DEEPPK_OPTION_KEYS:
        value = cfg.get(key)
        if value is None or value == "":
            continue
        args.extend([f"{prefix}{option}", str(value)])
    return args


def deeppk_bioactivity_options(config: dict[str, Any] | None) -> list[str]:
    """``funsuite bioactivity-properties`` flags for the ``deeppk:`` section.

    Opt-in (T95): ``enabled: true`` becomes ``--deeppk`` followed by the ``--deeppk-*`` options for
    the keys that are set; anything else returns no flag at all, so nothing is sent to the
    Deep-PK server and every ``deeppk`` block stays ``null`` ("not requested").
    """
    cfg = config or {}
    if not deeppk_enabled(cfg):
        return []
    return [DEEPPK_ENABLE_FLAG, *deeppk_cli_options(cfg, prefix="--deeppk-")]


class DeepPKAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite deeppk`` command.

    ``input_path`` is a Chemical Structure predictions JSON, a BGC Mining consolidated JSON, a Chemical Classification report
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
        cmd += self.log_dir_options(log_file)

        self._execute_command(cmd, log_file=log_file)
        return output_path
