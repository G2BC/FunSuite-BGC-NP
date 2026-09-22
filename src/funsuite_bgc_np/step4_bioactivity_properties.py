"""Step 4: Bioactivity and Properties.

What this step computes today
-----------------------------
* ``molecular_weight`` for every BGC that carries a predicted SMILES (RAIChU, Step 2).
  The SMILES is parsed with PIKAChU (``pikachu.general.read_smiles``, explicit
  hydrogens) and the average molecular mass is the sum of PIKAChU's
  ``element_to_amu`` table over the parsed atoms. PIKAChU 1.x has no dedicated
  mass function, so this summation is the only PIKAChU-derived descriptor and it is
  labelled ``upstream:pikachu-chem@<version>``. It is an average mass, not a
  monoisotopic ("exact") mass.

What this step does NOT compute (``null``, provenance ``not_computed``)
--------------------------------------------------------------------
* ``logp``, ``tpsa``, ``hbd``, ``hba``, ``rotatable_bonds``, ``qed`` and
  ``lipinski_violations``: no library implementing these descriptors (RDKit,
  ADMET-AI) is wired. The hand-written approximations that used to fill them,
  together with the ``MonomerFallback`` and ``ClassFallback`` guesses, were removed
  (T11) because they were not produced by any upstream tool.
* The five bioactivity propensity scores and ``predicted_targets``: no bioactivity
  predictor is wired. The former per-class constants were removed (T11).

ADMET-AI (Swanson et al. 2024, Bioinformatics, doi:10.1093/bioinformatics/btae416)
is the planned upstream source for the physicochemical and ADMET columns (T40).

A missing ``pikachu-chem`` package is a loud failure (``PikachuUnavailableError``),
never a silent empty result; ``funsuite setup`` installs it and the Step 4 pre-flight
verifies it before any work starts.
"""

from __future__ import annotations

import csv
import json
import logging
from datetime import datetime, timezone
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any

from .consolidation.models import (
    METHOD_NOT_COMPUTED,
    BioactivityProperties,
    Step4BioactivityReport,
    upstream_method,
)

logger = logging.getLogger("funsuite.step4")

PIKACHU_TOOL = "pikachu-chem"

try:
    from pikachu.chem.atom_properties import ATOM_PROPERTIES as _PIKACHU_ATOM_PROPERTIES
    from pikachu.general import read_smiles as _pikachu_read_smiles

    _PIKACHU_IMPORT_ERROR: ImportError | None = None
except ImportError as exc:  # pragma: no cover - exercised through monkeypatching in tests
    _PIKACHU_ATOM_PROPERTIES = None
    _pikachu_read_smiles = None
    _PIKACHU_IMPORT_ERROR = exc

# Physicochemical fields of ``BioactivityProperties`` that Step 4 never fills (T11).
NOT_COMPUTED_PHYSCHEM_FIELDS: tuple[str, ...] = (
    "logp",
    "tpsa",
    "hbd",
    "hba",
    "rotatable_bonds",
    "qed",
    "lipinski_violations",
)

# Bioactivity propensity fields of ``BioactivityProperties`` that Step 4 never fills (T11).
BIOACTIVITY_SCORE_FIELDS: tuple[str, ...] = (
    "antibacterial_score",
    "antifungal_score",
    "cytotoxic_anticancer_score",
    "antiviral_score",
    "immunosuppressive_score",
)


class PikachuUnavailableError(RuntimeError):
    """Raised when a SMILES must be parsed but ``pikachu-chem`` is not importable."""


def pikachu_version() -> str:
    """Installed ``pikachu-chem`` distribution version, or ``unknown`` when not installed."""
    try:
        return importlib_metadata.version(PIKACHU_TOOL)
    except importlib_metadata.PackageNotFoundError:
        return "unknown"


def pikachu_method_label() -> str:
    """Provenance label for values derived from PIKAChU: ``upstream:pikachu-chem@<version>``."""
    return upstream_method(PIKACHU_TOOL, pikachu_version())


def molecular_weight_from_smiles(smiles: str) -> tuple[float | None, str | None]:
    """Average molecular mass of ``smiles`` from PIKAChU, as ``(mass, error)``.

    ``mass`` is rounded to two decimals; ``error`` is a human-readable reason when the
    SMILES could not be parsed or contains an element PIKAChU has no mass for, in
    which case ``mass`` is ``None``. A missing ``pikachu-chem`` package raises
    :class:`PikachuUnavailableError` instead of returning an empty result.
    """
    if _PIKACHU_IMPORT_ERROR is not None or _pikachu_read_smiles is None or _PIKACHU_ATOM_PROPERTIES is None:
        raise PikachuUnavailableError(
            "Step 4 needs the 'pikachu-chem' package to parse predicted SMILES "
            f"(import failed: {_PIKACHU_IMPORT_ERROR}). Run 'funsuite setup' during installation."
        )
    try:
        structure = _pikachu_read_smiles(smiles)
    except Exception as exc:  # noqa: BLE001 - PIKAChU raises assorted types (KeyError, its own errors)
        return None, f"PIKAChU could not parse the SMILES: {exc}"
    if structure is None or not structure.atoms:
        # PIKAChU is lenient: e.g. "1" parses to a structure without atoms, whose mass would be 0.0.
        return None, "PIKAChU returned no atoms for the SMILES"

    element_to_amu = _PIKACHU_ATOM_PROPERTIES.element_to_amu
    total = 0.0
    for atom in structure.atoms.values():
        mass = element_to_amu.get(atom.type)
        if mass is None:
            return None, f"element {atom.type!r} has no mass in PIKAChU's element_to_amu table"
        total += mass
    return round(total, 2), None


def setup_logger(log_file: Path | None = None) -> logging.Logger:
    """Configure structured logger for Step 4."""
    log = logging.getLogger("funsuite.step4")
    log.setLevel(logging.INFO)
    if not log.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter("[%(asctime)s] [%(levelname)s] [Step 4] %(message)s")
        handler.setFormatter(formatter)
        log.addHandler(handler)
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        formatter = logging.Formatter("[%(asctime)s] [%(levelname)s] [Step 4] %(message)s")
        file_handler.setFormatter(formatter)
        log.addHandler(file_handler)
    return log


class Step4BioactivityPropertiesPredictor:
    """Step 4 orchestrator: PIKAChU molecular weight per predicted SMILES, nothing else.

    Every other ``BioactivityProperties`` field stays ``None`` and is declared
    ``not_computed`` in ``metadata["provenance"]`` (see the module docstring).
    """

    def __init__(self, logger_instance: logging.Logger | None = None) -> None:
        self.logger = logger_instance or logger

    def predict_for_bgc(
        self,
        bgc_id: str,
        consensus_class: str,
        monomers: list[str] | None = None,
        smiles: str | None = None,
    ) -> BioactivityProperties:
        """Build the Step 4 record for one BGC.

        Only ``molecular_weight`` is ever filled, and only when ``smiles`` is given and
        PIKAChU parses it. ``consensus_class`` and ``monomers`` are recorded in
        ``metadata`` for traceability; they no longer drive any value.
        """
        monomers = list(monomers or [])

        mw: float | None = None
        mw_error: str | None = None
        if smiles:
            mw, mw_error = molecular_weight_from_smiles(smiles)
            if mw_error:
                self.logger.warning("%s: molecular weight not computed: %s", bgc_id, mw_error)

        mw_method = pikachu_method_label() if mw is not None else METHOD_NOT_COMPUTED
        provenance: dict[str, str] = {"molecular_weight": mw_method}
        provenance.update({field: METHOD_NOT_COMPUTED for field in NOT_COMPUTED_PHYSCHEM_FIELDS})
        provenance["bioactivity_scores"] = METHOD_NOT_COMPUTED
        provenance["predicted_targets"] = METHOD_NOT_COMPUTED

        metadata: dict[str, Any] = {
            "source": "Step4BioactivityPropertiesPredictor",
            "chemoinformatics_engine": f"{PIKACHU_TOOL}@{pikachu_version()}" if mw is not None else None,
            "consensus_class": consensus_class,
            "monomer_count": len(monomers),
            "provenance": provenance,
        }
        if mw_error:
            metadata["molecular_weight_error"] = mw_error

        return BioactivityProperties(
            bgc_id=bgc_id,
            predicted_structure_smiles=smiles,
            molecular_weight=mw,
            method=mw_method,
            metadata=metadata,
        )

    def process_sample(
        self,
        input_path: Path,
        output_path: Path | None = None,
        output_tsv: Path | None = None,
        log_file: Path | None = None,
    ) -> Step4BioactivityReport:
        """Process a sample results directory or JSON file through Step 4 Bioactivity and Properties."""
        log = setup_logger(log_file)
        in_p = Path(input_path).expanduser().resolve()

        # Resolve sample directory and input files
        if in_p.is_dir():
            sample_dir = in_p
            step3_json = sample_dir / "classification" / "step3_classification.json"
            step2_json = sample_dir / "structures" / "step2_predictions.json"
            step1_with_structs = sample_dir / "structures" / "fungi_bgc_consolidated_with_structures.json"
            step1_json = sample_dir / "consolidated" / "fungi_bgc_consolidated.json"

            if step3_json.is_file():
                source_json = step3_json
            elif step2_json.is_file():
                source_json = step2_json
            elif step1_with_structs.is_file():
                source_json = step1_with_structs
            elif step1_json.is_file():
                source_json = step1_json
            else:
                raise FileNotFoundError(
                    f"Neither step3_classification.json, step2_predictions.json nor fungi_bgc_consolidated.json found in {sample_dir}"
                )
        else:
            source_json = in_p
            sample_dir = (
                in_p.parent.parent
                if in_p.parent.name in ("structures", "classification", "consolidated")
                else in_p.parent
            )

        sample_id = sample_dir.name
        out_dir = sample_dir / "bioactivity"
        out_dir.mkdir(parents=True, exist_ok=True)

        out_json = output_path or out_dir / "step4_bioactivity.json"
        out_tsv = output_tsv or out_dir / "bioactivity_predictions.tsv"

        log.info("Executing Step 4 Bioactivity and Properties for sample: %s", sample_id)
        log.info("Reading input data from: %s", source_json)

        with open(source_json, encoding="utf-8") as f:
            raw_data = json.load(f)

        predictions: list[BioactivityProperties] = []

        # Case 0: Ingesting Step 3 Chemical Classification Report
        if "classifications" in raw_data and isinstance(raw_data["classifications"], list):
            for item in raw_data["classifications"]:
                bgc_id = item.get("bgc_id", "unknown")
                meta = item.get("metadata", {}) if isinstance(item.get("metadata"), dict) else {}
                c_class = (
                    item.get("consensus_class")
                    or meta.get("consensus_class")
                    or item.get("funsuite_rule_based_class")
                    or item.get("mibig_chemical_class")
                    or "Unknown"
                )
                smiles = item.get("predicted_structure_smiles")
                monomers = meta.get("monomers", [])
                prediction = self.predict_for_bgc(
                    bgc_id=bgc_id,
                    consensus_class=c_class,
                    monomers=monomers,
                    smiles=smiles,
                )
                predictions.append(prediction)

        # Case 1: Ingesting Step 2 Structure Report
        elif "predictions" in raw_data and isinstance(raw_data["predictions"], list):
            for pred in raw_data["predictions"]:
                bgc_id = pred.get("bgc_id", "unknown")
                c_class = pred.get("consensus_class", "Unknown")
                monomers = pred.get("predicted_monomer_sequence", [])
                smiles = pred.get("predicted_structure_smiles")
                prediction = self.predict_for_bgc(
                    bgc_id=bgc_id,
                    consensus_class=c_class,
                    monomers=monomers,
                    smiles=smiles,
                )
                predictions.append(prediction)

        # Case 2: Ingesting Step 1 Consolidated Sample Report (optionally augmented with structures)
        elif "bgcs" in raw_data and isinstance(raw_data["bgcs"], list):
            for bgc in raw_data["bgcs"]:
                bgc_id = bgc.get("consolidated_id") or bgc.get("bgc_id", "unknown")
                c_class = bgc.get("consensus_class", "Unknown")
                struct_pred = bgc.get("structure_prediction") or {}
                monomers = struct_pred.get("predicted_monomer_sequence", [])
                smiles = struct_pred.get("predicted_structure_smiles") or bgc.get("predicted_structure_smiles")
                prediction = self.predict_for_bgc(
                    bgc_id=bgc_id,
                    consensus_class=c_class,
                    monomers=monomers,
                    smiles=smiles,
                )
                predictions.append(prediction)
        else:
            raise ValueError(f"Unrecognized JSON structure in {source_json}")

        with_smiles = sum(1 for p in predictions if p.predicted_structure_smiles)
        with_mw = sum(1 for p in predictions if p.molecular_weight is not None)
        report = Step4BioactivityReport(
            sample_id=sample_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            total_evaluated_bgcs=len(predictions),
            predictions=predictions,
            bioactivity_tsv_path=str(out_tsv),
            metadata={
                "source_file": str(source_json),
                "chemoinformatics_engine": f"{PIKACHU_TOOL}@{pikachu_version()}",
                "raichu_structures_profiled": with_smiles,
                "molecular_weights_computed": with_mw,
                "not_computed": list(NOT_COMPUTED_PHYSCHEM_FIELDS)
                + list(BIOACTIVITY_SCORE_FIELDS)
                + ["predicted_targets"],
            },
        )

        # Write JSON report
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(report.model_dump(), f, indent=2)
        log.info("Saved Step 4 bioactivity JSON to: %s", out_json)

        # Write TSV report
        self.export_tsv(predictions, out_tsv)
        log.info("Saved Step 4 bioactivity TSV to: %s", out_tsv)

        return report

    @staticmethod
    def export_tsv(predictions: list[BioactivityProperties], tsv_path: Path) -> Path:
        """Export the Step 4 records as the 16-column TSV; every value Step 4 does not compute is ``N/A``."""
        tsv_path.parent.mkdir(parents=True, exist_ok=True)
        headers = [
            "bgc_id",
            "predicted_structure_smiles",
            "molecular_weight",
            "logp",
            "tpsa",
            "hbd",
            "hba",
            "rotatable_bonds",
            "qed",
            "lipinski_violations",
            "antibacterial_score",
            "antifungal_score",
            "cytotoxic_anticancer_score",
            "antiviral_score",
            "immunosuppressive_score",
            "predicted_targets",
        ]
        with open(tsv_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter="\t")
            writer.writerow(headers)
            for p in predictions:
                writer.writerow([
                    p.bgc_id,
                    p.predicted_structure_smiles or "N/A",
                    f"{p.molecular_weight:.2f}" if p.molecular_weight is not None else "N/A",
                    f"{p.logp:.2f}" if p.logp is not None else "N/A",
                    f"{p.tpsa:.1f}" if p.tpsa is not None else "N/A",
                    p.hbd if p.hbd is not None else "N/A",
                    p.hba if p.hba is not None else "N/A",
                    p.rotatable_bonds if p.rotatable_bonds is not None else "N/A",
                    f"{p.qed:.2f}" if p.qed is not None else "N/A",
                    p.lipinski_violations if p.lipinski_violations is not None else "N/A",
                    f"{p.antibacterial_score:.2f}" if p.antibacterial_score is not None else "N/A",
                    f"{p.antifungal_score:.2f}" if p.antifungal_score is not None else "N/A",
                    f"{p.cytotoxic_anticancer_score:.2f}" if p.cytotoxic_anticancer_score is not None else "N/A",
                    f"{p.antiviral_score:.2f}" if p.antiviral_score is not None else "N/A",
                    f"{p.immunosuppressive_score:.2f}" if p.immunosuppressive_score is not None else "N/A",
                    "; ".join(p.predicted_targets) if p.predicted_targets else "N/A",
                ])
        return tsv_path
