"""ADMET-AI wrapper: RDKit physicochemical descriptors and TDC ADMET endpoints per SMILES (T40).

ADMET-AI (Swanson et al. 2024, *Bioinformatics* 40(7): btae416, DOI
10.1093/bioinformatics/btae416; source https://github.com/swansonk14/admet_ai; PyPI ``admet_ai``)
is a set of Chemprop ensembles trained on the Therapeutics Data Commons ADMET datasets. Release
2.0.1 ships its Chemprop v2 weights (``admet_ai/resources/models/admet_{classification,regression}``)
and the DrugBank reference set (``admet_ai/resources/data/drugbank_approved.csv``) inside the
wheel, so nothing is downloaded at setup or run time. This module only *calls* the upstream
``admet_predict`` command in a subprocess and parses the CSV it writes: no descriptor, filter
catalogue or model is reimplemented here, and every value it returns was produced by ADMET-AI.

Verified against admet_ai 2.0.1 on 2026-09-23 (wheel inspected: ``admet_ai/admet_predict.py``,
``admet_ai/admet_model.py``, ``admet_ai/physchem.py``, ``admet_ai/utils.py``;
``admet_predict --help`` run in ``workflow/envs/admet_ai.yaml``; one live prediction):

* ``admet_predict`` is a ``tapify`` CLI over ``admet_ai.admet_predict.admet_predict``:
  ``--data_path <csv>`` (required), ``--save_path <csv>`` (default: overwrite the input),
  ``--smiles_column <name>`` (default ``smiles``), ``--models_dir``, ``--drugbank_path``,
  ``--atc_code``, ``--num_workers`` and the boolean ``--include_physchem`` (default true).
  Rows without a SMILES are dropped (``load_and_preprocess_data``) and the SMILES becomes the
  index, so ``save_path`` starts with the SMILES column (``index_label``).
* Physicochemical columns (``physchem.py``, RDKit): ``molecular_weight`` (``Descriptors.MolWt``),
  ``logP`` (``Crippen.MolLogP``), ``hydrogen_bond_acceptors`` / ``hydrogen_bond_donors``
  (``CalcNumHBA`` / ``CalcNumHBD``), ``Lipinski`` (number of the four rule-of-five conditions
  satisfied, 0-4: MolWt <= 500, MolLogP <= 5, HBA <= 10, HBD <= 5), ``QED``,
  ``stereo_centers`` (``CalcNumAtomStereoCenters``), ``tpsa`` (``CalcTPSA``), ``PAINS_alert`` /
  ``BRENK_alert`` / ``NIH_alert`` (RDKit ``FilterCatalog`` match counts). There is **no**
  rotatable-bonds column.
* Then one column per TDC ADMET endpoint (the ensembles' output columns, e.g. ``AMES``,
  ``BBB_Martins``, ``hERG``, ``Caco2_Wang``, ``Clearance_Hepatocyte_AZ``) and, last, one
  ``<column>_drugbank_approved_percentile`` per prediction column (percentile against the
  DrugBank approved set).
* A SMILES RDKit cannot parse is filtered out before prediction
  (``ADMETModel._filter_valid_molecules``); the merge with the input frame keeps its row with
  every prediction column empty. Such a row is reported as a failure here, never filled.

Environment (T86): ``admet_predict`` and its stack live only in ``workflow/envs/admet_ai.yaml``
(conda env ``funsuite-admet-ai``). ``funsuite setup`` stores its prefix as
``FUNSUITE_ADMET_AI_ENV``; when it is set, ``admet_predict`` is taken from that environment's
``bin/`` only and the version and package checks probe its interpreter, so the root environment
(``funsuite bioactivity-properties``, the web runner, the Snakemake ``onstart`` gate) runs ADMET-AI. Unset,
the running environment must carry it (inside ``funsuite-admet-ai`` or the Bioactivity & Properties rule env).
"""

from __future__ import annotations

import csv
import logging
import math
import shutil
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .consolidation.models import upstream_method
from .defaults import thread_environment
from .npclassifier import unique_smiles
from .reporting import TimeLimit, run_process
from .structure_completeness import split_wildcard
from .tool_envs import (
    distribution_version,
    env_bin_dir,
    env_python,
    module_location,
    module_status,
    tool_subprocess_env,
    unset_variable_note,
)

logger = logging.getLogger("funsuite.admet_ai")

#: The dedicated ADMET-AI environment and the variable naming its prefix (or ``bin/``).
ADMET_AI_ENV_FILE = "workflow/envs/admet_ai.yaml"
ADMET_AI_ENV_NAME = "funsuite-admet-ai"
ADMET_AI_ENV_VAR = "FUNSUITE_ADMET_AI_ENV"

#: Tool name used in ``method`` labels (``upstream:admet-ai@<version>``).
ADMET_AI_TOOL = "admet-ai"
#: Distribution / import name of the upstream package.
ADMET_AI_DIST = "admet_ai"
#: Release pinned in ``workflow/envs/admet_ai.yaml``.
ADMET_AI_PINNED_VERSION = "2.0.1"
#: Upstream console script (``admet_ai.admet_predict:admet_predict_command_line``).
ADMET_PREDICT_BINARY = "admet_predict"
SMILES_COLUMN = "smiles"
INPUT_CSV_NAME = "admet_ai_input.csv"
OUTPUT_CSV_NAME = "admet_ai_predictions.csv"
DRUGBANK_PERCENTILE_SUFFIX = "_drugbank_approved_percentile"
#: Number of rule-of-five conditions ADMET-AI counts in its ``Lipinski`` column.
LIPINSKI_RULE_COUNT = 4

#: Physicochemical columns of ``preds.csv`` (``admet_ai/physchem.py``), in upstream order.
PHYSCHEM_COLUMNS: tuple[str, ...] = (
    "molecular_weight",
    "logP",
    "hydrogen_bond_acceptors",
    "hydrogen_bond_donors",
    "Lipinski",
    "QED",
    "stereo_centers",
    "tpsa",
    "PAINS_alert",
    "BRENK_alert",
    "NIH_alert",
)


class AdmetAiError(RuntimeError):
    """``admet_predict`` failed or wrote a CSV that does not follow the verified contract."""


class AdmetAiUnavailableError(AdmetAiError):
    """``admet_predict`` is not found (the package lives only in workflow/envs/admet_ai.yaml)."""


#: ``{module: pip name}`` that ``admet_predict`` imports (checked in :func:`admet_ai_python`).
ADMET_AI_RUNTIME_MODULES: dict[str, str] = {
    "admet_ai": "admet-ai",
    "chemprop": "chemprop",
    "rdkit": "rdkit",
    "torch": "torch",
    "lightning": "lightning",
}


def admet_ai_python() -> Path:
    """Interpreter of the ADMET-AI environment: ``funsuite-admet-ai``'s when
    ``FUNSUITE_ADMET_AI_ENV`` is set (strict), else this one. The path may not exist."""
    return env_python(ADMET_AI_ENV_VAR) or Path(sys.executable)


def admet_predict_path(binary: str = ADMET_PREDICT_BINARY) -> str | None:
    """``binary`` in the ``bin/`` of ``FUNSUITE_ADMET_AI_ENV`` only when it is set, else on
    ``PATH``; ``None`` when it is not found."""
    bin_dir = env_bin_dir(ADMET_AI_ENV_VAR)
    return shutil.which(binary, path=str(bin_dir)) if bin_dir is not None else shutil.which(binary)


def admet_ai_env_hint() -> str:
    """Where ADMET-AI was looked up and where it lives, for the pre-flight messages."""
    bin_dir = env_bin_dir(ADMET_AI_ENV_VAR)
    where = (
        f"{ADMET_AI_ENV_VAR} names {bin_dir}"
        if bin_dir is not None
        else f"{ADMET_AI_ENV_VAR} is not set, so this environment's PATH ({sys.prefix}) was used"
    )
    return (
        f"{where}. ADMET-AI is installed only by {ADMET_AI_ENV_FILE} (conda env "
        f"'{ADMET_AI_ENV_NAME}'), which 'funsuite setup --tools admet_ai' creates and stores in "
        f"{ADMET_AI_ENV_VAR}.{unset_variable_note(ADMET_AI_ENV_VAR)}"
    )


def admet_ai_package_status() -> dict[str, bool]:
    """``{pip name: importable}`` of :data:`ADMET_AI_RUNTIME_MODULES` in :func:`admet_ai_python`."""
    python = admet_ai_python()
    if not python.is_file():
        return {pip: False for pip in ADMET_AI_RUNTIME_MODULES.values()}
    return module_status(python, ADMET_AI_RUNTIME_MODULES)


def admet_ai_version() -> str:
    """``admet_ai`` version in :func:`admet_ai_python`, or ``unknown`` when not installed."""
    python = admet_ai_python()
    found = distribution_version(python, ADMET_AI_DIST) if python.is_file() else None
    return found or "unknown"


def admet_ai_method_label(version: str | None = None) -> str:
    """Provenance label for values produced by ADMET-AI: ``upstream:admet-ai@<version>``."""
    return upstream_method(ADMET_AI_TOOL, version or admet_ai_version())


@dataclass
class AdmetAiPrediction:
    """One ``preds.csv`` row: the physchem block, the ADMET endpoints and the DrugBank percentiles."""

    smiles: str
    method: str
    physchem: dict[str, float] = field(default_factory=dict)
    admet: dict[str, float] = field(default_factory=dict)
    drugbank_percentiles: dict[str, float] = field(default_factory=dict)

    def bioactivity_fields(self) -> dict[str, float | int]:
        """Values for the ``BioactivityProperties`` fields ADMET-AI covers.

        ``lipinski_violations`` is ``4 - Lipinski`` (ADMET-AI counts the rule-of-five
        conditions *satisfied*); ``hba`` / ``hbd`` are the RDKit counts as integers. Every
        other value is the upstream number unchanged.
        """
        pc = self.physchem
        return {
            "logp": pc["logP"],
            "tpsa": pc["tpsa"],
            "hba": int(pc["hydrogen_bond_acceptors"]),
            "hbd": int(pc["hydrogen_bond_donors"]),
            "qed": pc["QED"],
            "lipinski_violations": LIPINSKI_RULE_COUNT - int(pc["Lipinski"]),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "smiles": self.smiles,
            "method": self.method,
            "physchem": dict(self.physchem),
            "admet": dict(self.admet),
            "drugbank_percentiles": dict(self.drugbank_percentiles),
        }


@dataclass
class AdmetAiRun:
    """Outcome of one ``admet_predict`` invocation over a list of unique SMILES."""

    version: str
    method: str
    command: list[str]
    input_csv: Path
    output_csv: Path
    results: dict[str, AdmetAiPrediction] = field(default_factory=dict)
    failures: dict[str, str] = field(default_factory=dict)
    #: SMILES with a wildcard atom (T113): never written to the input CSV, so never profiled;
    #: ``{smiles: reason}``. Not counted in ``smiles_submitted`` and not failures of ADMET-AI.
    withheld: dict[str, str] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        """JSON-ready description of the run for a report's ``metadata``."""
        return {
            "version": self.version,
            "method": self.method,
            "command": " ".join(self.command),
            "input_csv": str(self.input_csv),
            "output_csv": str(self.output_csv),
            "smiles_submitted": len(self.results) + len(self.failures),
            "smiles_predicted": len(self.results),
            "failures": dict(self.failures),
            "withheld": dict(self.withheld),
        }


def write_smiles_csv(smiles_list: Iterable[str], path: Path) -> Path:
    """Write the one-column ``smiles`` CSV that ``admet_predict --smiles_column smiles`` reads."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow([SMILES_COLUMN])
        for smiles in smiles_list:
            writer.writerow([smiles])
    return path


def _to_float(text: str | None) -> float | None:
    """A CSV cell as float; empty, ``nan`` and unparseable cells are ``None``."""
    if text is None:
        return None
    text = text.strip()
    if not text:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    if math.isnan(value):
        return None
    return value


def parse_admet_predictions(
    csv_path: Path, method: str, smiles_column: str = SMILES_COLUMN
) -> tuple[dict[str, AdmetAiPrediction], dict[str, str]]:
    """Parse ``admet_predict``'s output CSV into ``(results, failures)`` keyed by SMILES.

    The physchem block must be complete for a row to count as predicted; a row whose
    physchem cells are empty is the upstream signature of a SMILES RDKit rejected and goes to
    ``failures`` with that reason. A CSV without the SMILES column or without every
    physchem column no longer follows the verified 2.0.1 contract and raises
    :class:`AdmetAiError`.
    """
    csv_path = Path(csv_path)
    results: dict[str, AdmetAiPrediction] = {}
    failures: dict[str, str] = {}
    with open(csv_path, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        columns = list(reader.fieldnames or [])
        if smiles_column not in columns:
            raise AdmetAiError(f"{csv_path}: no '{smiles_column}' column in the ADMET-AI output (columns: {columns})")
        missing = [c for c in PHYSCHEM_COLUMNS if c not in columns]
        if missing:
            raise AdmetAiError(
                f"{csv_path}: ADMET-AI output lacks the physicochemical column(s) {missing}; "
                f"the parser follows admet_ai {ADMET_AI_PINNED_VERSION} (admet_ai/physchem.py)."
            )
        endpoint_columns = [
            c
            for c in columns
            if c != smiles_column and c not in PHYSCHEM_COLUMNS and not c.endswith(DRUGBANK_PERCENTILE_SUFFIX)
        ]
        percentile_columns = [c for c in columns if c.endswith(DRUGBANK_PERCENTILE_SUFFIX)]
        for row in reader:
            smiles = (row.get(smiles_column) or "").strip()
            if not smiles:
                continue
            physchem = {c: _to_float(row.get(c)) for c in PHYSCHEM_COLUMNS}
            if any(v is None for v in physchem.values()):
                failures[smiles] = (
                    "ADMET-AI returned no prediction for this SMILES (RDKit could not parse it; "
                    "admet_predict drops such molecules before prediction)"
                )
                continue
            admet = {c: v for c in endpoint_columns if (v := _to_float(row.get(c))) is not None}
            percentiles = {c: v for c in percentile_columns if (v := _to_float(row.get(c))) is not None}
            results[smiles] = AdmetAiPrediction(
                smiles=smiles,
                method=method,
                physchem={c: float(v) for c, v in physchem.items() if v is not None},
                admet=admet,
                drugbank_percentiles=percentiles,
            )
    return results, failures


def admet_predict_command(
    input_csv: Path,
    output_csv: Path,
    *,
    binary: str = ADMET_PREDICT_BINARY,
    num_workers: int | None = None,
) -> list[str]:
    """The verified ``admet_predict`` invocation (flags of admet_ai 2.0.1, see module docstring)."""
    cmd = [
        binary,
        "--data_path",
        str(input_csv),
        "--save_path",
        str(output_csv),
        "--smiles_column",
        SMILES_COLUMN,
    ]
    if num_workers is not None:
        cmd.extend(["--num_workers", str(int(num_workers))])
    return cmd


def run_admet_predict(
    smiles_list: Iterable[str],
    workdir: Path,
    *,
    binary: str = ADMET_PREDICT_BINARY,
    log_file: Path | None = None,
    num_workers: int | None = None,
    time_limit: TimeLimit | None = None,
    threads: int | None = None,
) -> AdmetAiRun:
    """Run ``admet_predict`` once over the unique SMILES and parse its CSV.

    ``time_limit`` bounds the run (default: a fresh ``TOOL_TIMEOUTS_MIN["admet_ai"]`` budget;
    Bioactivity & Properties passes its own): past it ``admet_predict`` and its workers are killed and
    ``ToolTimeoutError`` is raised (T88).

    ``threads`` is the job's CPU allocation (``None``: every available CPU, T100): the command
    starts with its torch/OpenMP/BLAS pools at that count (``admet_predict`` sets none of its
    own, so torch would otherwise use a smaller library default). ``num_workers`` is a different
    thing (data-loader processes, upstream default 0 on CPU) and is only forwarded when given.

    ``workdir`` receives ``admet_ai_input.csv`` and ``admet_ai_predictions.csv`` (the raw
    upstream output is kept next to the Bioactivity & Properties reports). The command's stdout/stderr is
    appended to ``log_file`` when given. A missing binary raises
    :class:`AdmetAiUnavailableError`; a non-zero exit or a missing/invalid output raises
    :class:`AdmetAiError`. An empty SMILES list is a caller error (``ValueError``): the
    command is never invoked for nothing.

    A SMILES with a wildcard atom (T113: a fragment, not a compound) is never written to the
    input CSV and is returned in ``AdmetAiRun.withheld`` with the reason; when every SMILES is
    one, nothing is run and :class:`AdmetAiError` says so.
    """
    unique, withheld = split_wildcard(unique_smiles(smiles_list))
    if not unique:
        if withheld:
            raise AdmetAiError(
                "run_admet_predict: every SMILES has a wildcard atom, so nothing was submitted to "
                "ADMET-AI: " + "; ".join(f"{smi}: {why}" for smi, why in withheld.items())
            )
        raise ValueError("run_admet_predict: no SMILES to submit")
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    input_csv = write_smiles_csv(unique, workdir / INPUT_CSV_NAME)
    output_csv = workdir / OUTPUT_CSV_NAME
    if output_csv.exists():
        output_csv.unlink()

    resolved = admet_predict_path(binary)
    if resolved is None:
        raise AdmetAiUnavailableError(
            f"'{binary}' was not found: {admet_ai_env_hint()}. Create that environment during "
            "installation, or pass --skip-admet-ai; nothing is installed at run time."
        )
    version = admet_ai_version()
    method = admet_ai_method_label(version)
    cmd = admet_predict_command(input_csv, output_csv, binary=resolved, num_workers=num_workers)
    logger.info("ADMET-AI %s: %s", version, " ".join(cmd))
    # From another environment, the ADMET-AI env's bin/ leads PATH and none of this
    # environment's PYTHONPATH reaches its interpreter; inside it, everything is inherited.
    env_bin = env_bin_dir(ADMET_AI_ENV_VAR)
    run_env = thread_environment(threads, base=tool_subprocess_env(env_bin) if env_bin is not None else None)
    limit = time_limit or TimeLimit.start("admet_ai", tool=f"ADMET-AI admet_predict ({len(unique)} SMILES)")

    if log_file:
        log_file = Path(log_file)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(log_file, "a", encoding="utf-8") as fh:
            fh.write(f"\n--- [admet-ai {version}] {' '.join(cmd)} ---\n")
            fh.flush()
            proc = run_process(
                cmd, stdout=fh, stderr=subprocess.STDOUT, check=False, env=run_env, limit=limit
            )
        tail = f"see {log_file}"
    else:
        proc = run_process(cmd, capture_output=True, text=True, check=False, env=run_env, limit=limit)
        tail = (proc.stdout or "")[-2000:] + (proc.stderr or "")[-2000:]
    if proc.returncode != 0:
        raise AdmetAiError(f"admet_predict exited with code {proc.returncode}: {' '.join(cmd)}\n{tail}")
    if not output_csv.is_file():
        raise AdmetAiError(f"admet_predict exited 0 but wrote no {output_csv}: {' '.join(cmd)}\n{tail}")

    results, failures = parse_admet_predictions(output_csv, method=method)
    for smiles in unique:
        if smiles not in results and smiles not in failures:
            failures[smiles] = "ADMET-AI output has no row for this SMILES"
    if failures:
        logger.warning("ADMET-AI: %d of %d SMILES not predicted", len(failures), len(unique))
    return AdmetAiRun(
        version=version,
        method=method,
        command=cmd,
        input_csv=input_csv,
        output_csv=output_csv,
        results=results,
        failures=failures,
        withheld={smi: f"{why}; nothing was sent to ADMET-AI" for smi, why in withheld.items()},
    )


def missing_admet_ai_assets() -> list[str]:
    """Bundled weights and data of the ``admet_ai`` package of :func:`admet_ai_python` that
    are absent.

    Empty when the package is importable and complete. Nothing is downloaded: the wheel
    carries the two Chemprop ensembles and the DrugBank reference set, so a missing file
    means a broken installation to repair by recreating ``workflow/envs/admet_ai.yaml``.
    """
    python = admet_ai_python()
    package = module_location(python, ADMET_AI_DIST) if python.is_file() else None
    if package is None:
        return [f"package admet_ai is not importable by {python}"]
    root = package / "resources"
    missing: list[str] = []
    for ensemble in ("admet_classification", "admet_regression"):
        model_dir = root / "models" / ensemble
        if not model_dir.is_dir() or not any(p.name.endswith(".pt") for p in model_dir.iterdir()):
            missing.append(f"models/{ensemble}/*.pt")
    for data in ("data/admet.csv", "data/drugbank_approved.csv"):
        if not (root / data).is_file():
            missing.append(data)
    return missing


def run_admet_ai_payload(
    smiles_list: Iterable[str],
    workdir: Path,
    *,
    log_file: Path | None = None,
    num_workers: int | None = None,
    timeout_min: float | None = None,
    threads: int | None = None,
) -> dict[str, Any]:
    """Standalone ``funsuite admet-ai`` payload: one entry per unique SMILES plus failures.
    ``timeout_min`` is ``--timeout-min`` (default ``TOOL_TIMEOUTS_MIN["admet_ai"]``, T88)."""
    run = run_admet_predict(
        smiles_list,
        workdir,
        log_file=log_file,
        num_workers=num_workers,
        threads=threads,
        time_limit=TimeLimit.start("admet_ai", timeout_min, tool="ADMET-AI admet_predict"),
    )
    payload = {"tool": ADMET_AI_TOOL}
    payload.update(run.summary())
    payload["results"] = [p.to_dict() for p in run.results.values()]
    return payload
