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


try:
    from pikachu.general import read_smiles
    import pikachu.chem.atom_properties as ap
    PIKACHU_AVAILABLE = True
except Exception:
    PIKACHU_AVAILABLE = False


def calculate_chemoinformatics_properties(smiles: str | None) -> dict[str, Any]:
    """Calculate exact physicochemical and ADMET properties from a SMILES structure using PIKACHU."""
    if not smiles or not PIKACHU_AVAILABLE:
        return {}

    try:
        mol = read_smiles(smiles)
        # 1. Exact Molecular Weight
        elem_amu = ap.ATOM_PROPERTIES.element_to_amu
        mw = sum(elem_amu.get(a.type, 12.0) for a in mol.atoms.values())

        # 2. Heavy atom counts
        heavy_atoms = sum(1 for a in mol.atoms.values() if a.type != "H")
        n_c = sum(1 for a in mol.atoms.values() if a.type == "C")
        n_o = sum(1 for a in mol.atoms.values() if a.type == "O")
        n_n = sum(1 for a in mol.atoms.values() if a.type == "N")
        n_s = sum(1 for a in mol.atoms.values() if a.type == "S")
        n_hal = sum(1 for a in mol.atoms.values() if a.type in ("F", "Cl", "Br", "I"))
        n_arom = sum(1 for a in mol.atoms.values() if getattr(a, "aromatic", False))

        # 3. Hydrogen Bond Donors (HBD) & Acceptors (HBA)
        hbd = sum(
            1 for a in mol.atoms.values()
            if a.type in ("O", "N") and any(n.type == "H" for n in a.neighbours)
        )
        hba = sum(1 for a in mol.atoms.values() if a.type in ("O", "N"))

        # 4. Rotatable Bonds (single non-ring bonds between non-H heavy atoms with degree > 1)
        rotatable_bonds = 0
        for b in mol.bonds.values():
            if b.type == "single" and b.atom_1.type != "H" and b.atom_2.type != "H":
                in_ring = False
                if hasattr(mol, "cycles") and hasattr(mol.cycles, "all_cycles"):
                    in_ring = any(
                        b.atom_1 in c and b.atom_2 in c for c in mol.cycles.all_cycles
                    )
                if not in_ring:
                    deg1 = sum(1 for n in b.atom_1.neighbours if n.type != "H")
                    deg2 = sum(1 for n in b.atom_2.neighbours if n.type != "H")
                    if deg1 > 1 and deg2 > 1:
                        rotatable_bonds += 1

        # 5. Topological Polar Surface Area (TPSA) - Ertl atom-based contributions
        tpsa = 0.0
        for a in mol.atoms.values():
            if a.type == "O":
                h_count = sum(1 for n in a.neighbours if n.type == "H")
                has_double = any(b.type == "double" for b in a.bonds)
                if has_double:
                    tpsa += 17.07
                elif h_count > 0:
                    tpsa += 20.23
                else:
                    tpsa += 9.23
            elif a.type == "N":
                h_count = sum(1 for n in a.neighbours if n.type == "H")
                if h_count >= 2:
                    tpsa += 26.02
                elif h_count == 1:
                    tpsa += 29.10
                else:
                    tpsa += 12.89
            elif a.type == "S":
                h_count = sum(1 for n in a.neighbours if n.type == "H")
                if h_count > 0:
                    tpsa += 38.80
                else:
                    tpsa += 25.30

        # 6. LogP estimation
        logp = -0.4 + 0.22 * n_c + 0.08 * n_arom - 0.45 * n_o - 0.35 * n_n + 0.50 * n_hal + 0.25 * n_s

        # 7. Lipinski Rule of 5 violations
        lipinski_violations = 0
        if mw > 500.0:
            lipinski_violations += 1
        if logp > 5.0:
            lipinski_violations += 1
        if hbd > 5:
            lipinski_violations += 1
        if hba > 10:
            lipinski_violations += 1

        # 8. QED heuristic score (0.0 to 1.0)
        qed_penalty = (
            max(0.0, (mw - 500.0) / 300.0) * 0.15
            + max(0.0, (logp - 5.0) / 3.0) * 0.15
            + max(0.0, (tpsa - 140.0) / 100.0) * 0.15
            + max(0.0, (rotatable_bonds - 10) / 10.0) * 0.10
            + lipinski_violations * 0.10
        )
        qed = max(0.12, min(0.92, round(0.85 - qed_penalty, 2)))

        return {
            "molecular_weight": round(mw, 2),
            "logp": round(logp, 2),
            "tpsa": round(tpsa, 1),
            "hbd": hbd,
            "hba": hba,
            "rotatable_bonds": rotatable_bonds,
            "qed": qed,
            "lipinski_violations": lipinski_violations,
            "heavy_atoms": heavy_atoms,
        }
    except Exception as exc:
        logger.debug("Failed computing exact chemoinformatics properties for SMILES %s: %s", smiles, exc)
        return {}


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

        # 1. Physicochemical property calculation (exact SMILES via PIKACHU if available)
        exact_props = calculate_chemoinformatics_properties(smiles) if smiles else {}

        if exact_props:
            mw = exact_props["molecular_weight"]
            logp = exact_props["logp"]
            tpsa = exact_props["tpsa"]
            hbd = exact_props["hbd"]
            hba = exact_props["hba"]
            rotatable_bonds = exact_props["rotatable_bonds"]
            qed = exact_props["qed"]
            lipinski_violations = exact_props["lipinski_violations"]
            source_engine = "PIKACHU_SMILES"
        elif monomers:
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
            source_engine = "MonomerFallback"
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

            lipinski_violations = 0
            if mw > 500.0:
                lipinski_violations += 1
            if logp > 5.0:
                lipinski_violations += 1
            if hbd > 5:
                lipinski_violations += 1
            if hba > 10:
                lipinski_violations += 1

            qed = max(0.10, min(0.95, round(0.85 - 0.15 * lipinski_violations, 2)))
            source_engine = "ClassFallback"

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
        elif "NRPS" in c_class or "PEPTIDE" in c_class or "DIKETOPIPERAZINE" in c_class:
            antibacterial = 0.85
            antifungal = 0.70
            immunosuppressive = 0.65
            targets.extend(["Bacterial cell wall synthesis", "Cell membrane integrity", "Calcineurin / Cyclophilin"])
        elif "PKS" in c_class or "POLYKETIDE" in c_class or "MACROLIDE" in c_class:
            cytotoxic = 0.80
            antifungal = 0.75
            antibacterial = 0.60
            targets.extend(["Polyketide fatty acid synthase", "Fungal membrane", "Mitochondrial respiration"])
        elif "TERPENE" in c_class or "TERPENOID" in c_class:
            cytotoxic = 0.75
            antiviral = 0.65
            antifungal = 0.55
            targets.extend(["Membrane fluidic perturbation", "Viral envelope glycoprotein"])
        elif "INDOLE" in c_class or "ALKALOID" in c_class:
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
                "chemoinformatics_engine": source_engine,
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
                    or item.get("npclassifier_pathway")
                    or item.get("mibig_chemical_class")
                    or item.get("classyfire_class")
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

        raichu_profiled = sum(1 for p in predictions if p.predicted_structure_smiles)
        report = Step4BioactivityReport(
            sample_id=sample_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            total_evaluated_bgcs=len(predictions),
            predictions=predictions,
            bioactivity_tsv_path=str(out_tsv),
            metadata={
                "source_file": str(source_json),
                "raichu_structures_profiled": raichu_profiled,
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
        """Export bioactivity and property predictions into a standardized TSV table."""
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
                    p.lipinski_violations,
                    f"{p.antibacterial_score:.2f}" if p.antibacterial_score is not None else "N/A",
                    f"{p.antifungal_score:.2f}" if p.antifungal_score is not None else "N/A",
                    f"{p.cytotoxic_anticancer_score:.2f}" if p.cytotoxic_anticancer_score is not None else "N/A",
                    f"{p.antiviral_score:.2f}" if p.antiviral_score is not None else "N/A",
                    f"{p.immunosuppressive_score:.2f}" if p.immunosuppressive_score is not None else "N/A",
                    "; ".join(p.predicted_targets) if p.predicted_targets else "N/A",
                ])
        return tsv_path
