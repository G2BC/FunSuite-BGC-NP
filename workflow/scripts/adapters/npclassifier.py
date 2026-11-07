"""Adapter for upstream NP-Classifier (Kim et al. 2021), Chemical Classification (T38, T191).

Shells out to ``funsuite npclassifier``, which runs upstream's classifier locally: one driver
process of the ``funsuite-npclassifier`` helper environment (``workflow/envs/npclassifier.yaml``,
reached through ``FUNSUITE_NPCLASSIFIER_ENV``) loads the three Keras models of the pinned
``mwang87/NP-Classifier`` clone once and answers every unique SMILES by calling upstream's own
``_process_full_classification`` (no service, no network). A SMILES upstream raises on (an
unparseable one) is listed under ``failures`` in the output JSON with upstream's own message, never
invented. Nothing is downloaded at run time: the clone and the models are installed by
``funsuite setup --tools npclassifier``. See ``src/funsuite_bgc_np/npclassifier.py`` for the pins
and the driver contract.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter

#: ``npclassifier:`` config keys of the REST call that was removed in T191: refused, never read as an
#: alias or ignored (the adapters never import the package, so this list is kept equal to
#: ``funsuite_bgc_np.npclassifier.RETIRED_REST_SETTINGS`` by ``tests/test_workflow_patterns.py``).
RETIRED_NPCLASSIFIER_KEYS: tuple[str, ...] = (
    "endpoint",
    "timeout_s",
    "max_retries",
    "requests_per_second",
    "cache_dir",
)

RETIRED_NPCLASSIFIER_MESSAGE = (
    "the npclassifier config key(s) {keys} were removed in T191: NP-Classifier no longer runs through "
    "the GNPS2 REST service, so there is no endpoint, request timeout, retry count, request rate or "
    "answer cache to set. Upstream's classifier runs locally in the funsuite-npclassifier environment "
    "that 'funsuite setup --tools npclassifier' installs; the run is bounded by timeouts.npclassifier "
    "(`funsuite npclassifier --timeout-min`) and, inside Chemical Classification, by timeouts.chemical_classification. Drop the key(s)."
)


def refuse_retired_npclassifier_keys(config: dict[str, Any] | None) -> None:
    """Raise ``ValueError`` naming every removed ``npclassifier:`` key that ``config`` still sets (T191)."""
    retired = [key for key in RETIRED_NPCLASSIFIER_KEYS if key in (config or {})]
    if retired:
        raise ValueError(RETIRED_NPCLASSIFIER_MESSAGE.format(keys=", ".join(retired)))


class NPClassifierAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite npclassifier`` command.

    ``input_path`` is a Chemical Structure predictions JSON, a BGC Mining consolidated JSON, a Chemical Classification report
    or a text file with one SMILES per line. ``config`` keys: ``output_name`` (default
    ``npclassifier_results.json``). The run is bounded by ``timeouts.npclassifier``
    (``--timeout-min``) and uses the job's threads (``--cpus``). The REST keys of earlier versions
    (``endpoint``, ``timeout_s``, ``max_retries``, ``requests_per_second``, ``cache_dir``) were
    removed in T191 and are refused. The adapter never imports the package: validation happens in
    the CLI.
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
        refuse_retired_npclassifier_keys(cfg)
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
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)

        self._execute_command(cmd, log_file=log_file)
        return output_path
