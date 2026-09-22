"""Step 3: Chemical Classification.

Consumes the Step 2 predictions (``structures/step2_predictions.json``) or the Step 1
consolidated report and writes one ``ChemicalClassification`` record per BGC:

* ``bgc_mac_prediction`` / ``bgc_mac_probabilities``: BGC-MAC ensemble output when its
  assets are installed (``funsuite setup``); ``None`` otherwise.
* ``mibig_chemical_class``: copied verbatim from the Step 1 MIBiG top hit; ``None`` when the
  BGC has no hit.
* ``funsuite_rule_based_class``: a FunSuite string rule that rewrites the Step 1 consensus
  class into the MIBiG-style vocabulary (``NRP``, ``Polyketide``, ``Polyketide+NRP``,
  ``Terpene``, ``Alkaloid``). It is labelled ``method: funsuite-heuristic:class-rule`` and is
  not a chemical classification of a structure.
* ``classyfire_*``, ``npclassifier_*``, ``scaffold_family`` and ``confidence``: always ``None``
  and declared ``not_computed`` in ``metadata.provenance``. No external classification
  service is called by this module; those fields stay empty until real REST adapters exist.
"""

from __future__ import annotations

import csv
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .consolidation.models import (
    METHOD_NOT_COMPUTED,
    ChemicalClassification,
    Step3ClassificationReport,
    heuristic_method,
)

logger = logging.getLogger("funsuite.step3")

#: Provenance label of ``funsuite_rule_based_class`` (see ``rule_based_class``).
CLASS_RULE_METHOD = heuristic_method("class-rule")


def setup_logger(log_file: Path | None = None) -> logging.Logger:
    """Configure structured logger for Step 3."""
    log = logging.getLogger("funsuite.step3")
    log.setLevel(logging.INFO)
    if not log.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter("[%(asctime)s] [%(levelname)s] [Step 3] %(message)s")
        handler.setFormatter(formatter)
        log.addHandler(handler)
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        formatter = logging.Formatter("[%(asctime)s] [%(levelname)s] [Step 3] %(message)s")
        file_handler.setFormatter(formatter)
        log.addHandler(file_handler)
    return log


def rule_based_class(consensus_class: str | None) -> str | None:
    """Rewrite a Step 1 consensus class into the MIBiG-style biosynthetic class vocabulary.

    This is a string rule over the antiSMASH-style consensus label only (``NRPS``,
    ``T1PKS``, ``HR-PKS``, ``Hybrid PKS-NRPS``, ``Terpene``, ``Indole`` ...). It never looks at
    monomers or SMILES, and it returns ``None`` for any class outside the five labels below
    instead of echoing the input back as a "class".
    """
    c_class = (consensus_class or "").upper().strip()
    if not c_class:
        return None
    if "NRPS" in c_class and "PKS" not in c_class:
        return "NRP"
    if "HYBRID" in c_class or ("PKS" in c_class and "NRPS" in c_class):
        return "Polyketide+NRP"
    if "PKS" in c_class or "POLYKETIDE" in c_class:
        return "Polyketide"
    if "TERPENE" in c_class:
        return "Terpene"
    if "INDOLE" in c_class or "ALKALOID" in c_class:
        return "Alkaloid"
    return None


class Step3ChemicalClassifier:
    """Step 3 orchestrator: BGC-MAC class prediction plus MIBiG-hit and rule-based class labels."""

    def __init__(self, logger_instance: logging.Logger | None = None) -> None:
        self.logger = logger_instance or logger

    def classify_bgc(
        self,
        bgc_id: str,
        consensus_class: str,
        monomers: list[str] | None = None,
        mibig_hit: dict[str, Any] | None = None,
        smiles: str | None = None,
        cyclic_smiles: list[str] | None = None,
        raichu_details: dict[str, Any] | None = None,
        bgc_mac_prediction: str | None = None,
        bgc_mac_probabilities: dict[str, float] | None = None,
    ) -> ChemicalClassification:
        """Build the Step 3 record for one BGC.

        Only three labels are ever filled in: the BGC-MAC prediction passed in by the
        caller, the chemical class of the Step 1 MIBiG top hit, and
        ``funsuite_rule_based_class`` from ``rule_based_class``. Every taxonomy field that
        would need an external classification service is left ``None`` and declared
        ``not_computed`` in ``metadata["provenance"]``.
        """
        monomers = monomers or []
        is_cyclic = bool(cyclic_smiles) or (
            raichu_details is not None
            and raichu_details.get("cyclic_products_count", 0) > 0
        )

        # Chemical class of the MIBiG top hit, when Step 1 found one. Never filled from a rule.
        mibig_chem_class: str | None = None
        if mibig_hit:
            raw_mibig_class = mibig_hit.get("product_class") or mibig_hit.get("class")
            if raw_mibig_class:
                mibig_chem_class = str(raw_mibig_class)

        rule_class = rule_based_class(consensus_class)
        rule_method = CLASS_RULE_METHOD if rule_class else METHOD_NOT_COMPUTED

        meta: dict[str, Any] = {
            "source": "Step3ChemicalClassifier",
            "consensus_class": consensus_class,
            "monomer_count": len(monomers),
            "monomers": monomers,
            "provenance": {
                "classyfire": METHOD_NOT_COMPUTED,
                "npclassifier": METHOD_NOT_COMPUTED,
                "scaffold_family": METHOD_NOT_COMPUTED,
                "funsuite_rule_based_class": rule_method,
            },
        }
        if smiles:
            meta["predicted_structure_smiles"] = smiles
            meta["is_cyclic"] = is_cyclic
        if cyclic_smiles:
            meta["cyclic_smiles_count"] = len(cyclic_smiles)
        if raichu_details:
            meta["raichu_details"] = raichu_details

        return ChemicalClassification(
            bgc_id=bgc_id,
            predicted_structure_smiles=smiles,
            # Taxonomy services are not wired: these stay None (not_computed) by design.
            classyfire_kingdom=None,
            classyfire_superclass=None,
            classyfire_class=None,
            classyfire_subclass=None,
            npclassifier_pathway=None,
            npclassifier_superclass=None,
            npclassifier_class=None,
            mibig_chemical_class=mibig_chem_class,
            funsuite_rule_based_class=rule_class,
            scaffold_family=None,
            confidence=None,
            bgc_mac_prediction=bgc_mac_prediction,
            bgc_mac_probabilities=bgc_mac_probabilities,
            method=rule_method,
            metadata=meta,
        )

    @staticmethod
    def _find_bgc_genbank(
        sample_dir: Path,
        bgc_id: str,
    ) -> Path | None:
        """Find regional or sliced GenBank file for a BGC in sample directory."""
        # 1. Check clusters/
        clusters_dir = sample_dir / "clusters"
        if clusters_dir.is_dir():
            target = clusters_dir / f"{bgc_id}.gbk"
            if target.is_file():
                return target
            matches = list(clusters_dir.glob(f"*{bgc_id}*.gbk"))
            if matches:
                return matches[0]

        # 2. Check antismash/
        as_dir = sample_dir / "antismash"
        if as_dir.is_dir():
            matches = list(as_dir.glob(f"*{bgc_id}*.gbk"))
            if matches:
                return matches[0]
            parts = bgc_id.split("_")
            if len(parts) > 1:
                sub = parts[-1]
                matches = list(as_dir.glob(f"*{sub}*.gbk"))
                if matches:
                    return matches[0]

        return None

    def process_sample(
        self,
        input_path: Path,
        output_path: Path | None = None,
        output_tsv: Path | None = None,
        log_file: Path | None = None,
        skip_bgc_mac: bool = False,
    ) -> Step3ClassificationReport:
        """Process a sample results directory or JSON file through Step 3 Chemical Classification."""
        log = setup_logger(log_file)
        in_p = Path(input_path).expanduser().resolve()

        # Resolve sample directory and input files
        if in_p.is_dir():
            sample_dir = in_p
            step2_json = sample_dir / "structures" / "step2_predictions.json"
            step1_with_structs = sample_dir / "structures" / "fungi_bgc_consolidated_with_structures.json"
            step1_json = sample_dir / "consolidated" / "fungi_bgc_consolidated.json"

            if step2_json.is_file():
                source_json = step2_json
            elif step1_with_structs.is_file():
                source_json = step1_with_structs
            elif step1_json.is_file():
                source_json = step1_json
            else:
                raise FileNotFoundError(
                    f"Neither step2_predictions.json nor fungi_bgc_consolidated.json found in {sample_dir}"
                )
        else:
            source_json = in_p
            sample_dir = in_p.parent.parent if in_p.parent.name in ("structures", "consolidated") else in_p.parent

        sample_id = sample_dir.name
        out_dir = sample_dir / "classification"
        out_dir.mkdir(parents=True, exist_ok=True)

        out_json = output_path or out_dir / "step3_classification.json"
        out_tsv = output_tsv or out_dir / "chemical_classification.tsv"

        log.info("Executing Step 3 Chemical Classification for sample: %s", sample_id)
        log.info("Reading input data from: %s", source_json)

        # Initialize BGC-MAC runner if enabled
        mac_runner = None
        if not skip_bgc_mac:
            try:
                from .bgc_mac_map import BgcMacMapRunner, check_bgc_annotation_assets

                health = check_bgc_annotation_assets()
                if health["ready"]:
                    mac_runner = BgcMacMapRunner(lazy_load=True)
            except Exception as exc:
                log.debug("BGC-MAC initialization skipped: %s", exc)

        with open(source_json, encoding="utf-8") as f:
            raw_data = json.load(f)

        classifications: list[ChemicalClassification] = []

        # Case 1: Ingesting Step 2 Structure Report
        if "predictions" in raw_data and isinstance(raw_data["predictions"], list):
            for pred in raw_data["predictions"]:
                bgc_id = pred.get("bgc_id", "unknown")
                c_class = pred.get("consensus_class", "Unknown")
                monomers = pred.get("predicted_monomer_sequence", [])
                smiles = pred.get("predicted_structure_smiles")
                cyclic_smiles = pred.get("predicted_structure_cyclic_smiles", [])
                raichu_details = pred.get("raichu_details", {})

                mac_pred = None
                mac_probs = None
                if mac_runner:
                    gbk_file = self._find_bgc_genbank(sample_dir, bgc_id)
                    if gbk_file and gbk_file.is_file():
                        try:
                            res = mac_runner.predict_class(gbk_file)
                            mac_pred = res.get("top_class")
                            mac_probs = res.get("probabilities")
                            log.info(
                                "BGC-MAC classified %s as %s (%s)",
                                bgc_id,
                                mac_pred,
                                res.get("confidence"),
                            )
                        except Exception as exc:
                            log.debug("BGC-MAC classification failed for %s: %s", bgc_id, exc)

                classification = self.classify_bgc(
                    bgc_id=bgc_id,
                    consensus_class=c_class,
                    monomers=monomers,
                    smiles=smiles,
                    cyclic_smiles=cyclic_smiles,
                    raichu_details=raichu_details,
                    bgc_mac_prediction=mac_pred,
                    bgc_mac_probabilities=mac_probs,
                )
                classifications.append(classification)

        # Case 2: Ingesting Step 1 Consolidated Sample Report (optionally augmented with structures)
        elif "bgcs" in raw_data and isinstance(raw_data["bgcs"], list):
            for bgc in raw_data["bgcs"]:
                bgc_id = bgc.get("consolidated_id") or bgc.get("bgc_id", "unknown")
                c_class = bgc.get("consensus_class", "Unknown")
                mibig_hit = bgc.get("mibig_top_hit")
                struct_pred = bgc.get("structure_prediction") or {}
                monomers = struct_pred.get("predicted_monomer_sequence", [])
                smiles = struct_pred.get("predicted_structure_smiles")
                cyclic_smiles = struct_pred.get("predicted_structure_cyclic_smiles", [])
                raichu_details = struct_pred.get("raichu_details", {})

                mac_pred = None
                mac_probs = None
                if mac_runner:
                    gbk_file = self._find_bgc_genbank(sample_dir, bgc_id)
                    if gbk_file and gbk_file.is_file():
                        try:
                            res = mac_runner.predict_class(gbk_file)
                            mac_pred = res.get("top_class")
                            mac_probs = res.get("probabilities")
                            log.info(
                                "BGC-MAC classified %s as %s (%s)",
                                bgc_id,
                                mac_pred,
                                res.get("confidence"),
                            )
                        except Exception as exc:
                            log.debug("BGC-MAC classification failed for %s: %s", bgc_id, exc)

                classification = self.classify_bgc(
                    bgc_id=bgc_id,
                    consensus_class=c_class,
                    monomers=monomers,
                    mibig_hit=mibig_hit,
                    smiles=smiles,
                    cyclic_smiles=cyclic_smiles,
                    raichu_details=raichu_details,
                    bgc_mac_prediction=mac_pred,
                    bgc_mac_probabilities=mac_probs,
                )
                classifications.append(classification)
        else:
            raise ValueError(f"Unrecognized JSON structure in {source_json}")

        smiles_count = sum(1 for c in classifications if c.predicted_structure_smiles)

        report = Step3ClassificationReport(
            sample_id=sample_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            total_classified_bgcs=len(classifications),
            classifications=classifications,
            classification_tsv_path=str(out_tsv),
            metadata={
                "source_file": str(source_json),
                "raichu_structures_classified": smiles_count,
            },
        )

        # Write JSON report
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(report.model_dump(), f, indent=2)
        log.info("Saved Step 3 classification JSON to: %s", out_json)

        # Write TSV report
        self.export_tsv(classifications, out_tsv)
        log.info("Saved Step 3 classification TSV to: %s", out_tsv)

        return report

    @staticmethod
    def export_tsv(classifications: list[ChemicalClassification], tsv_path: Path) -> Path:
        """Export chemical classifications into a standardized TSV table.

        The ``classyfire_*`` and ``npclassifier_*`` columns are kept for a stable layout but
        are ``N/A`` until the real services are wired; ``method`` carries the provenance.
        """
        tsv_path.parent.mkdir(parents=True, exist_ok=True)
        headers = [
            "bgc_id",
            "predicted_structure_smiles",
            "classyfire_kingdom",
            "classyfire_superclass",
            "classyfire_class",
            "classyfire_subclass",
            "npclassifier_pathway",
            "npclassifier_superclass",
            "npclassifier_class",
            "mibig_chemical_class",
            "funsuite_rule_based_class",
            "scaffold_family",
            "confidence",
            "bgc_mac_prediction",
            "bgc_mac_probabilities",
            "method",
        ]
        with open(tsv_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter="\t")
            writer.writerow(headers)
            for c in classifications:
                writer.writerow([
                    c.bgc_id,
                    c.predicted_structure_smiles or "N/A",
                    c.classyfire_kingdom or "N/A",
                    c.classyfire_superclass or "N/A",
                    c.classyfire_class or "N/A",
                    c.classyfire_subclass or "N/A",
                    c.npclassifier_pathway or "N/A",
                    c.npclassifier_superclass or "N/A",
                    c.npclassifier_class or "N/A",
                    c.mibig_chemical_class or "N/A",
                    c.funsuite_rule_based_class or "N/A",
                    c.scaffold_family or "N/A",
                    f"{c.confidence:.4f}" if c.confidence is not None else "N/A",
                    c.bgc_mac_prediction or "N/A",
                    json.dumps(c.bgc_mac_probabilities) if c.bgc_mac_probabilities else "N/A",
                    c.method or "N/A",
                ])
        return tsv_path
