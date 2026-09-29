"""Adapter for CHAMOIS (Larralde & Zeller 2025), Step 3 (T51).

Shells out to ``funsuite chamois``, which writes the region GenBank records into one file under
unique names, runs the upstream ``chamois predict --cds`` command (chamois-tool 0.2.2, whose
model and Pfam HMMs ship inside the package: nothing is downloaded) and converts the AnnData
file it writes. Every probability is CHAMOIS' own: the output JSON lists, per record, the ChemOnt
classes above upstream's 0.5 call with the record's information content; a record whose CDS
lack a ``/translation`` is listed under ``failures``, never submitted. Step 3 itself
(``funsuite classify``) runs the same command in-process; this adapter is the standalone tool
for any region GenBank files. ``chamois`` is reached through ``FUNSUITE_CHAMOIS_ENV`` (conda env
``funsuite-chamois``, ``workflow/envs/chamois.yaml``). See ``src/funsuite_bgc_np/chamois.py``
for the verified command line and output contract.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter

#: Flag ``funsuite classify`` takes when ``step3.chamois.enabled`` is ``false``.
CHAMOIS_SKIP_FLAG = "--skip-chamois"


def _is_false(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("0", "false", "no", "off")
    return value is False


def chamois_cli_options(config: dict[str, Any] | None) -> list[str]:
    """CLI flags of ``funsuite classify`` for the ``step3.chamois:`` config section.

    ``enabled: false`` becomes ``--skip-chamois`` (CHAMOIS is not run; every ``chamois`` block
    stays ``null``, ``not_computed``). Unknown keys are ignored.
    """
    cfg = config or {}
    if _is_false(cfg.get("enabled")):
        return [CHAMOIS_SKIP_FLAG]
    return []


class ChamoisAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite chamois`` command.

    ``input_path`` is a region GenBank file or a directory of them (every ``*.region*.gbk``,
    as antiSMASH names its regions). ``config`` keys: ``output_name`` (default
    ``chamois_results.json``), ``workdir_name`` (default ``chamois``: the directory under
    ``output_dir`` that keeps the staged input, the HDF5 output and its JSON export) and
    ``jobs`` (forwarded as ``--jobs``; default: the rule's ``threads``, else every available CPU).
    """

    name: str = "chamois"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        input_path = Path(input_path)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / str(cfg.get("output_name", "chamois_results.json"))
        workdir = output_dir / str(cfg.get("workdir_name", "chamois"))
        # A directory without region files is passed as is: `funsuite chamois` refuses it.
        regions = sorted(input_path.glob("*.region*.gbk")) if input_path.is_dir() else []
        regions = regions or [input_path]

        cmd: list[str] = [
            "funsuite",
            "chamois",
            *[str(path) for path in regions],
            "--output",
            str(output_path),
            "--workdir",
            str(workdir),
            # `jobs` (a config override) is `--jobs`, the CHAMOIS spelling of `--cpus`; else the
            # rule's threads.
            *(["--jobs", str(int(cfg["jobs"]))] if cfg.get("jobs") else self.cpus_options(threads)),
        ]
        if log_file:
            cmd.extend(["--log-dir", str(Path(log_file).parent)])

        cmd += self.timeout_options()
        self._execute_command(cmd, log_file=log_file)
        return output_path
