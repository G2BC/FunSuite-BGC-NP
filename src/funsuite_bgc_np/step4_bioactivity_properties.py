"""Step 4: Bioactivity and Properties — Functional Bioactivity Scoring & Physicochemical Profiling.

This module implements Step 4 of the FunSuite-BGC-NP pipeline.
It ingests predicted natural product structures and classifications from Step 2 and Step 3,
calculates key physicochemical/ADMET properties (MW, LogP, TPSA, QED, Lipinski violations),
and predicts bioactivity propensity scores across therapeutic classes (antibacterial,
antifungal, cytotoxic/anticancer, antiviral, immunosuppressive).
"""

from __future__ import annotations

import csv
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .consolidation.models import (
    BioactivityProperties,
    Step4BioactivityReport,
)

logger = logging.getLogger("funsuite.step4")

# Standard amino acid molecular weights (minus water 18.015 for condensation)
AMINO_ACID_MW = {
    "Ala": 71.08, "Arg": 156.20, "Asn": 114.11, "Asp": 115.09, "Cys": 103.14,
    "Gln": 128.14, "Glu": 129.12, "Gly": 57.05, "His": 137.15, "Ile": 113.17,
    "Leu": 113.17, "Lys": 128.18, "Met": 131.21, "Phe": 147.18, "Pro": 97.12,
    "Ser": 87.08, "Thr": 101.11, "Trp": 186.22, "Tyr": 163.18, "Val": 99.14,
    "Orn": 114.15, "nDodec": 183.31, "3-ohLeu": 129.17, "4clBza": 154.57,
}

# Polyketide extender unit weights (minus condensation loss)
PKS_EXTENDER_MW = {
    "Malonyl-CoA": 42.02,         # -CH2-CO- unit (ketide unit)
    "Methylmalonyl-CoA": 56.06,   # -CH(CH3)-CO- unit
    "Methoxymalonyl-CoA": 72.06,  # -CH(OCH3)-CO- unit
    "Ethylmalonyl-CoA": 70.09,    # -CH(C2H5)-CO- unit
}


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
    """Step 4 orchestrator for functional bioactivity scoring and physicochemical profiling."""

    def __init__(self, logger_instance: logging.Logger | None = None) -> None:
        self.logger = logger_instance or logger

    def predict_for_bgc(
        self,
        bgc_id: str,
        consensus_class: str,
        monomers: list[str] | None = None,
        smiles: str | None = None,
    ) -> BioactivityProperties:
        """Calculate physicochemical properties and bioactivity propensities for a single BGC."""
        monomers = monomers or []
        c_class = consensus_class.upper().strip()

        # 1. Physicochemical property estimation
        if monomers:
            mw = 18.015  # Terminal water/H-OH
            hbd = 2
            hba = 2
            rotatable_bonds = len(monomers) * 2
            for m in monomers:
                if m in AMINO_ACID_MW:
                    mw += AMINO_ACID_MW[m]
                    hbd += 1
                    hba += 2
                elif m in PKS_EXTENDER_MW:
                    mw += PKS_EXTENDER_MW[m]
                    hba += 1
                    hbd += 0
                else:
                    mw += 100.0
                    hbd += 1
                    hba += 1
            logp = round(-0.5 + 0.35 * len(monomers), 2)
            tpsa = round(20.0 + 29.0 * len(monomers), 1)
        else:
            # Fallbacks by class
            if "TERPENE" in c_class:
                mw = 350.0
                logp = 4.2
                tpsa = 35.0
                hbd = 1
                hba = 2
                rotatable_bonds = 4
            elif "INDOLE" in c_class:
                mw = 420.0
                logp = 3.1
                tpsa = 65.0
                hbd = 2
                hba = 4
                rotatable_bonds = 3
            elif "PKS" in c_class:
                mw = 380.0
                logp = 2.8
                tpsa = 85.0
                hbd = 2
                hba = 5
                rotatable_bonds = 6
            else:
                mw = 320.0
                logp = 1.5
                tpsa = 70.0
                hbd = 2
                hba = 4
                rotatable_bonds = 4

        # Drug-likeness: Lipinski violations
        lipinski_violations = 0
        if mw > 500.0:
            lipinski_violations += 1
        if logp > 5.0:
            lipinski_violations += 1
        if hbd > 5:
            lipinski_violations += 1
        if hba > 10:
            lipinski_violations += 1

        # QED heuristic score (0.0 to 1.0)
        qed = max(0.10, min(0.95, round(0.85 - 0.15 * lipinski_violations, 2)))

        # 2. Bioactivity Propensity Scoring by Natural Product Class
        antibacterial = 0.30
        antifungal = 0.30
        cytotoxic = 0.30
        antiviral = 0.20
        immunosuppressive = 0.15
        targets: list[str] = []

        if "HYBRID" in c_class or ("PKS" in c_class and "NRPS" in c_class):
            antibacterial = 0.80
            cytotoxic = 0.85
            antifungal = 0.75
            targets.extend(["Bacterial ribosome", "Eukaryotic translation elongation", "Proteasome"])
        elif "NRPS" in c_class:
            antibacterial = 0.85
            antifungal = 0.70
            immunosuppressive = 0.65
            targets.extend(["Bacterial cell wall synthesis", "Cell membrane integrity", "Calcineurin / Cyclophilin"])
        elif "PKS" in c_class:
            cytotoxic = 0.80
            antifungal = 0.75
            antibacterial = 0.60
            targets.extend(["Polyketide fatty acid synthase", "Fungal membrane", "Mitochondrial respiration"])
        elif "TERPENE" in c_class:
            cytotoxic = 0.75
            antiviral = 0.65
            antifungal = 0.55
            targets.extend(["Membrane fluidic perturbation", "Viral envelope glycoprotein"])
        elif "INDOLE" in c_class:
            cytotoxic = 0.88
            antifungal = 0.60
            targets.extend(["Microtubule tubulin polymerization", "Topoisomerase II"])

        return BioactivityProperties(
            bgc_id=bgc_id,
            predicted_structure_smiles=smiles,
            molecular_weight=round(mw, 2),
            logp=logp,
            tpsa=tpsa,
            hbd=hbd,
            hba=hba,
            rotatable_bonds=rotatable_bonds,
            qed=qed,
            lipinski_violations=lipinski_violations,
            antibacterial_score=antibacterial,
            antifungal_score=antifungal,
            cytotoxic_anticancer_score=cytotoxic,
            antiviral_score=antiviral,
            immunosuppressive_score=immunosuppressive,
            predicted_targets=targets,
            metadata={
                "source": "Step4BioactivityPropertiesPredictor",
                "consensus_class": consensus_class,
                "monomer_count": len(monomers),
            },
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
            step2_json = sample_dir / "structures" / "step2_predictions.json"
            step1_json = sample_dir / "consolidated" / "fungi_bgc_consolidated.json"
            if step2_json.is_file():
                source_json = step2_json
            elif step1_json.is_file():
                source_json = step1_json
            else:
                raise FileNotFoundError(
                    f"Neither step2_predictions.json nor fungi_bgc_consolidated.json found in {sample_dir}"
                )
        else:
            source_json = in_p
            sample_dir = in_p.parent.parent if in_p.parent.name in ("structures", "classification", "consolidated") else in_p.parent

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

        # Case 1: Ingesting Step 2 Structure Report
        if "predictions" in raw_data and isinstance(raw_data["predictions"], list):
            for pred in raw_data["predictions"]:
                bgc_id = pred.get("bgc_id", "unknown")
                c_class = pred.get("consensus_class", "Unknown")
                monomers = pred.get("predicted_monomer_sequence", [])
                prediction = self.predict_for_bgc(
                    bgc_id=bgc_id,
                    consensus_class=c_class,
                    monomers=monomers,
                )
                predictions.append(prediction)

        # Case 2: Ingesting Step 1 Consolidated Sample Report
        elif "bgcs" in raw_data and isinstance(raw_data["bgcs"], list):
            for bgc in raw_data["bgcs"]:
                bgc_id = bgc.get("bgc_id", "unknown")
                c_class = bgc.get("consensus_class", "Unknown")
                prediction = self.predict_for_bgc(
                    bgc_id=bgc_id,
                    consensus_class=c_class,
                )
                predictions.append(prediction)
        else:
            raise ValueError(f"Unrecognized JSON structure in {source_json}")

        report = Step4BioactivityReport(
            sample_id=sample_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            total_evaluated_bgcs=len(predictions),
            predictions=predictions,
            bioactivity_tsv_path=str(out_tsv),
            metadata={"source_file": str(source_json)},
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
        """Export bioactivity and property predictions into a standardized TSV table."""
        tsv_path.parent.mkdir(parents=True, exist_ok=True)
        headers = [
            "bgc_id",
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
                    f"{p.molecular_weight:.2f}" if p.molecular_weight is not None else "N/A",
                    f"{p.logp:.2f}" if p.logp is not None else "N/A",
                    f"{p.tpsa:.1f}" if p.tpsa is not None else "N/A",
                    p.hbd if p.hbd is not None else "N/A",
                    p.hba if p.hba is not None else "N/A",
                    p.rotatable_bonds if p.rotatable_bonds is not None else "N/A",
                    f"{p.qed:.2f}" if p.qed is not None else "N/A",
                    p.lipinski_violations,
                    f"{p.antibacterial_score:.2f}" if p.antibacterial_score is not None else "N/A",
                    f"{p.antifungal_score:.2f}" if p.antifungal_score is not None else "N/A",
                    f"{p.cytotoxic_anticancer_score:.2f}" if p.cytotoxic_anticancer_score is not None else "N/A",
                    f"{p.antiviral_score:.2f}" if p.antiviral_score is not None else "N/A",
                    f"{p.immunosuppressive_score:.2f}" if p.immunosuppressive_score is not None else "N/A",
                    "; ".join(p.predicted_targets) if p.predicted_targets else "N/A",
                ])
        return tsv_path
