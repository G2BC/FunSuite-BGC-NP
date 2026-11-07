"""Adapter for the ClassyFire REST service (Djoumbou Feunang et al. 2016), Chemical Classification (T39).

Shells out to ``funsuite classyfire``, which computes the standard InChIKey of each unique
SMILES with RDKit, looks the entity up on the Fiehn lab HTTPS mirror
(``https://cfb.fiehnlab.ucdavis.edu/entities/{InChIKey}.json``) and then on the Wishart origin
(``http://classyfire.wishartlab.com``), and, when neither holds it, submits a ``STRUCTURE``
query to the origin and polls it (bounded). Every label comes back with its ``chemont_id`` and
``classification_version``; nothing is computed here and no ChemOnt node lives in this
repository. A SMILES ClassyFire cannot classify is listed under ``failures`` in the output JSON,
never invented. The query-submission path follows the published API but is **unverified
against a live acceptance**: on 2026-09-23 the origin answered HTTP 500 to every submission.
See ``src/funsuite_bgc_np/classyfire.py`` for the verified request/answer contract.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter

#: ``config/config.yaml`` ``classyfire:`` key -> CLI option suffix of ``funsuite classyfire``
#: (``--endpoint``) and of ``funsuite chemical-classification`` (``--classyfire-endpoint``).
CLASSYFIRE_OPTION_KEYS: tuple[tuple[str, str], ...] = (
    ("mirror", "mirror"),
    ("endpoint", "endpoint"),
    ("timeout_s", "timeout"),
    ("max_retries", "retries"),
    ("requests_per_second", "rate"),
    ("poll_interval_s", "poll-interval"),
    ("poll_timeout_s", "poll-timeout"),
    ("cache_dir", "cache-dir"),
)
#: Boolean key whose ``false`` value becomes a bare flag.
CLASSYFIRE_LOOKUP_ONLY_FLAG = "lookup-only"


def _is_false(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("0", "false", "no", "off")
    return value is False


def classyfire_cli_options(config: dict[str, Any] | None, prefix: str = "--") -> list[str]:
    """CLI flags for the ``classyfire:`` config keys that are set (a key not listed here is ignored here; the workflow
    refuses it when it is parsed, T367).

    ``mirror: ""`` / ``endpoint: ""`` are forwarded verbatim (they disable that host);
    ``submit_queries: false`` becomes ``{prefix}lookup-only``.
    """
    cfg = config or {}
    args: list[str] = []
    for key, option in CLASSYFIRE_OPTION_KEYS:
        if key not in cfg or cfg[key] is None:
            continue
        args.extend([f"{prefix}{option}", str(cfg[key])])
    if _is_false(cfg.get("submit_queries")):
        args.append(f"{prefix}{CLASSYFIRE_LOOKUP_ONLY_FLAG}")
    return args


class ClassyFireAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite classyfire`` command.

    ``input_path`` is a Chemical Structure predictions JSON, a BGC Mining consolidated JSON, a Chemical Classification report
    or a text file with one SMILES per line. ``config`` keys: ``mirror``, ``endpoint``,
    ``submit_queries``, ``timeout_s``, ``max_retries``, ``requests_per_second``,
    ``poll_interval_s``, ``poll_timeout_s``, ``cache_dir`` (as in ``config/config.yaml``) and
    ``output_name`` (default ``classyfire_results.json``).
    """

    name: str = "classyfire"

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
        output_path = output_dir / str(cfg.get("output_name", "classyfire_results.json"))

        cmd: list[str] = [
            "funsuite",
            "classyfire",
            "--input",
            str(input_path),
            "--output",
            str(output_path),
        ]
        cmd.extend(classyfire_cli_options(cfg))
        cmd += self.log_dir_options(log_file)

        self._execute_command(cmd, log_file=log_file)
        return output_path
