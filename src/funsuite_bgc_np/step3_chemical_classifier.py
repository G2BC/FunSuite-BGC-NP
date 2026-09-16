"""Step 3: Chemical Classification — Natural Product Taxonomy & Scaffold Classification.

This module implements Step 3 of the FunSuite-BGC-NP pipeline.
It ingests Step 2 predicted chemical structures (or Step 1 consolidated BGC databases),
analyzes predicted monomers, scaffolds, and chemical classes, and classifies them into
hierarchical chemical taxonomies:
1. ClassyFire taxonomy (Kingdom, Superclass, Class, Subclass)
2. NPClassifier taxonomy (Pathway, Superclass, Class)
3. MIBiG Natural Product chemical classes & scaffold families
"""

from __future__ import annotations

import csv
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .consolidation.models import (
    ChemicalClassification,
    Step3ClassificationReport,
)

logger = logging.getLogger("funsuite.step3")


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


class Step3ChemicalClassifier:
    """Step 3 orchestrator for chemical classification and natural product taxonomy."""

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
        """Classify a single BGC into chemical taxonomy hierarchies.

        Utilizes consensus class, catalytic monomers, and RAIChU-synthesized 2D
        chemical structures (including cyclic scaffolds) for precise taxonomy assignments.
        Optionally integrates BGC-MAC attention-based biosynthetic class predictions.
        """
        c_class = consensus_class.upper().strip()
        monomers = monomers or []
        is_cyclic = bool(cyclic_smiles) or (
            raichu_details is not None
            and raichu_details.get("cyclic_products_count", 0) > 0
        )

        # Default classification variables
        cf_kingdom = "Organic compounds"
        cf_superclass: str | None = None
        cf_class: str | None = None
        cf_subclass: str | None = None

        np_pathway: str | None = None
        np_superclass: str | None = None
        np_class: str | None = None

        mibig_chem_class: str | None = None
        scaffold_family: str | None = None
        confidence: float = 0.85

        # Check MIBiG top hit if available
        if mibig_hit:
            raw_mibig_class = mibig_hit.get("product_class") or mibig_hit.get("class")
            if raw_mibig_class:
                mibig_chem_class = str(raw_mibig_class)

        # 1. Non-Ribosomal Peptides (NRPS)
        if "NRPS" in c_class and "PKS" not in c_class:
            cf_superclass = "Organic acids and derivatives"
            np_pathway = "Non-ribosomal peptide"
            np_superclass = "Oligopeptides"

            if is_cyclic:
                # 2-mer cyclic peptides or diketopiperazines
                if len(monomers) == 2 or (
                    smiles and ("NC(=O)CNC" in smiles or "NC1C" in smiles)
                ):
                    cf_class = "Diketopiperazines"
                    cf_subclass = "Cyclic peptides"
                    np_class = "Cyclic peptide (Diketopiperazine)"
                    scaffold_family = "Cyclic non-ribosomal peptide (Diketopiperazine)"
                    confidence = 0.95
                else:
                    cf_class = "Peptidomimetics"
                    cf_subclass = "Cyclic peptides"
                    np_class = (
                        f"Cyclic peptide ({len(monomers)}-mer)"
                        if len(monomers) >= 2
                        else "Cyclic peptide"
                    )
                    scaffold_family = "Cyclic non-ribosomal peptide"
                    confidence = 0.92
            else:
                cf_class = "Peptidomimetics"
                cf_subclass = "Linear peptides" if smiles else "Non-ribosomal peptides"
                if len(monomers) >= 2:
                    np_class = f"Oligopeptide ({len(monomers)}-mer)"
                    scaffold_family = "Linear non-ribosomal peptide"
                else:
                    np_class = "Amino acid derivative peptide"
                    scaffold_family = "Peptide-like scaffold"

            if not mibig_chem_class:
                mibig_chem_class = "NRP"

        # 2. Hybrid PKS-NRPS
        elif "HYBRID" in c_class or ("PKS" in c_class and "NRPS" in c_class):
            cf_superclass = "Phenylpropanoids and polyketides"
            np_pathway = "Hybrid"
            np_superclass = "Polyketide-Non-ribosomal peptide"
            np_class = "Acyl-peptide / Peptidyl-polyketide"

            if is_cyclic:
                cf_class = "Hybrid polyketide-peptides"
                cf_subclass = "Peptidyl-polyketide macrolactams"
                scaffold_family = "Cyclic polyketide-peptide hybrid"
                confidence = 0.93
            else:
                cf_class = "Hybrid polyketide-peptides"
                cf_subclass = "Peptidyl-polyketides"
                scaffold_family = "Polyketide-peptide hybrid"

            if not mibig_chem_class:
                mibig_chem_class = "Polyketide+NRP"

        # 3. Polyketides (PKS / T1PKS / HR-PKS / NR-PKS)
        elif "PKS" in c_class or "POLYKETIDE" in c_class:
            cf_superclass = "Phenylpropanoids and polyketides"
            if "HR-PKS" in c_class:
                cf_class = "Aliphatic polyketides"
                cf_subclass = "Reduced polyketides"
                np_pathway = "Polyketide"
                np_superclass = "Linear polyketides"
                np_class = "Highly reduced polyketide"
                scaffold_family = "Aliphatic fatty-acyl polyketide"
            elif "NR-PKS" in c_class:
                cf_class = "Aromatic polyketides"
                cf_subclass = "Anthracenes / Polyphenols"
                np_pathway = "Polyketide"
                np_superclass = "Aromatic polyketides"
                np_class = "Non-reduced aromatic polyketide"
                scaffold_family = "Polycyclic aromatic polyketide"
            else:
                if is_cyclic:
                    cf_class = "Macrolides and lactone polyketides"
                    cf_subclass = "Macrolactones"
                    np_pathway = "Polyketide"
                    np_superclass = "Macrolides"
                    np_class = "Polyketide macrolactone"
                    scaffold_family = "Polyketide macrolide"
                    confidence = 0.92
                else:
                    cf_class = "Aliphatic polyketides"
                    cf_subclass = "Linear polyketides"
                    np_pathway = "Polyketide"
                    np_superclass = "Linear polyketides"
                    np_class = "Type I modular polyketide"
                    scaffold_family = "Polyketide macrolide" if not smiles else "Linear polyketide chain"

            if not mibig_chem_class:
                mibig_chem_class = "Polyketide"

        # 4. Terpenes
        elif "TERPENE" in c_class:
            cf_superclass = "Lipids and lipid-like molecules"
            cf_class = "Prenol lipids"
            cf_subclass = "Terpenoids"

            np_pathway = "Terpenoid"
            np_superclass = "Fungal terpenoids"
            np_class = "Sesquiterpene / Diterpene"
            scaffold_family = "Isoprenoid carbocycle"

            if not mibig_chem_class:
                mibig_chem_class = "Terpene"

        # 5. Indoles / Alkaloids
        elif "INDOLE" in c_class or "ALKALOID" in c_class:
            cf_superclass = "Organoheterocyclic compounds"
            cf_class = "Indoles and derivatives"
            cf_subclass = "Prenylated indole alkaloids"

            np_pathway = "Alkaloid"
            np_superclass = "Tryptophan-derived alkaloids"
            np_class = "Prenylated indole alkaloid"
            scaffold_family = "Indole-diketopiperazine"

            if not mibig_chem_class:
                mibig_chem_class = "Alkaloid"

        # 6. Fallback / Other
        else:
            cf_superclass = "Organic secondary metabolites"
            cf_class = "Specialized fungal metabolites"
            cf_subclass = c_class.title()

            np_pathway = "Other"
            np_superclass = "Fungal specialized metabolite"
            np_class = c_class.title()
            scaffold_family = "Unspecified natural product"
            confidence = 0.60

            if not mibig_chem_class:
                mibig_chem_class = c_class.title()

        meta = {
            "source": "Step3ChemicalClassifier",
            "consensus_class": consensus_class,
            "monomer_count": len(monomers),
            "monomers": monomers,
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
            classyfire_kingdom=cf_kingdom,
            classyfire_superclass=cf_superclass,
            classyfire_class=cf_class,
            classyfire_subclass=cf_subclass,
            npclassifier_pathway=np_pathway,
            npclassifier_superclass=np_superclass,
            npclassifier_class=np_class,
            mibig_chemical_class=mibig_chem_class,
            scaffold_family=scaffold_family,
            confidence=confidence,
            bgc_mac_prediction=bgc_mac_prediction,
            bgc_mac_probabilities=bgc_mac_probabilities,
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
        """Export chemical classifications into a standardized TSV table."""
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
            "scaffold_family",
            "confidence",
            "bgc_mac_prediction",
            "bgc_mac_probabilities",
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
                    c.scaffold_family or "N/A",
                    f"{c.confidence:.4f}" if c.confidence is not None else "N/A",
                    c.bgc_mac_prediction or "N/A",
                    json.dumps(c.bgc_mac_probabilities) if c.bgc_mac_probabilities else "N/A",
                ])
        return tsv_path

