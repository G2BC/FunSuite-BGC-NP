"""Unit and integration test suite for Step 3 Chemical Classification."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.models import (
    ChemicalClassification,
    Step3ClassificationReport,
)
from funsuite_bgc_np.step3_chemical_classifier import Step3ChemicalClassifier


class TestStep3ChemicalClassifier:
    """Test suite for Step 3 taxonomy and classification logic."""

    def test_nrps_classification(self) -> None:
        classifier = Step3ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_001",
            consensus_class="NRPS",
            monomers=["D-Phe", "Pro", "Val"],
        )
        assert isinstance(result, ChemicalClassification)
        assert result.bgc_id == "BGC_001"
        assert result.classyfire_superclass == "Organic acids and derivatives"
        assert result.classyfire_class == "Peptidomimetics"
        assert result.npclassifier_pathway == "Non-ribosomal peptide"
        assert result.npclassifier_superclass == "Oligopeptides"
        assert "3-mer" in (result.npclassifier_class or "")
        assert result.mibig_chemical_class == "NRP"

    def test_hybrid_pks_nrps_classification(self) -> None:
        classifier = Step3ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_002",
            consensus_class="Hybrid PKS-NRPS",
            monomers=["Methylmalonyl-CoA", "3-ohLeu"],
        )
        assert result.npclassifier_pathway == "Hybrid"
        assert result.npclassifier_superclass == "Polyketide-Non-ribosomal peptide"
        assert result.mibig_chemical_class == "Polyketide+NRP"
        assert result.scaffold_family == "Polyketide-peptide hybrid"

    def test_hr_pks_classification(self) -> None:
        classifier = Step3ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_003",
            consensus_class="HR-PKS",
        )
        assert result.npclassifier_pathway == "Polyketide"
        assert result.npclassifier_class == "Highly reduced polyketide"

    def test_terpene_classification(self) -> None:
        classifier = Step3ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_004",
            consensus_class="Terpene",
        )
        assert result.classyfire_superclass == "Lipids and lipid-like molecules"
        assert result.npclassifier_pathway == "Terpenoid"
        assert result.mibig_chemical_class == "Terpene"

    def test_indole_classification(self) -> None:
        classifier = Step3ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_005",
            consensus_class="Indole",
        )
        assert result.classyfire_superclass == "Organoheterocyclic compounds"
        assert result.npclassifier_pathway == "Alkaloid"
        assert result.mibig_chemical_class == "Alkaloid"

    def test_process_sample_end_to_end(self, tmp_path: Path) -> None:
        classifier = Step3ChemicalClassifier()
        sample_dir = tmp_path / "sample_01"
        structures_dir = sample_dir / "structures"
        structures_dir.mkdir(parents=True)

        step2_payload = {
            "sample_id": "sample_01",
            "predictions": [
                {
                    "bgc_id": "BGC_001",
                    "consensus_class": "NRPS",
                    "predicted_monomer_sequence": ["Phe", "Leu"],
                },
                {
                    "bgc_id": "BGC_002",
                    "consensus_class": "Terpene",
                    "predicted_monomer_sequence": [],
                },
            ],
        }
        with open(structures_dir / "step2_predictions.json", "w") as f:
            json.dump(step2_payload, f)

        report = classifier.process_sample(sample_dir)
        assert isinstance(report, Step3ClassificationReport)
        assert report.total_classified_bgcs == 2
        assert (sample_dir / "classification" / "step3_classification.json").is_file()
        assert (sample_dir / "classification" / "chemical_classification.tsv").is_file()


class TestStep3CliIntegration:
    """Test CLI parser and command dispatch for Step 3."""

    def test_cli_parser_classify(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["classify", "results/sample"])
        assert args.command == "classify"
        assert args.sample_dir_or_json == "results/sample"

    def test_cli_parser_aliases(self) -> None:
        parser = build_parser()
        args1 = parser.parse_args(["classify-chemical", "results/sample"])
        assert args1.command == "classify-chemical"

        args2 = parser.parse_args(["step3", "results/sample"])
        assert args2.command == "step3"

    def test_cli_execution_end_to_end(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "test_sample"
        structures_dir = sample_dir / "structures"
        structures_dir.mkdir(parents=True)

        step2_payload = {
            "sample_id": "test_sample",
            "predictions": [
                {
                    "bgc_id": "BGC_TEST",
                    "consensus_class": "NRPS",
                    "predicted_monomer_sequence": ["Val", "Phe"],
                    "predicted_structure_smiles": "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C",
                    "predicted_structure_cyclic_smiles": ["CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C"],
                    "raichu_details": {"source_mode": "synthetic", "cyclic_products_count": 1},
                }
            ],
        }
        with open(structures_dir / "step2_predictions.json", "w") as f:
            json.dump(step2_payload, f)

        # Pre-flight is host-dependent (BGC-MAC checkpoints); it has its own tests.
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"):
            rc = main(["classify", str(sample_dir), "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        json_out = sample_dir / "classification" / "step3_classification.json"
        assert json_out.is_file()
        with open(json_out, "r", encoding="utf-8") as f:
            report_data = json.load(f)
        assert report_data["total_classified_bgcs"] == 1
        assert report_data["metadata"]["raichu_structures_classified"] == 1
        c0 = report_data["classifications"][0]
        assert c0["predicted_structure_smiles"] == "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C"
        assert c0["classyfire_class"] == "Diketopiperazines"
        assert c0["classyfire_subclass"] == "Cyclic peptides"

        tsv_out = sample_dir / "classification" / "chemical_classification.tsv"
        assert tsv_out.is_file()
        tsv_content = tsv_out.read_text(encoding="utf-8")
        assert "predicted_structure_smiles" in tsv_content
        assert "CC([C@H]" in tsv_content
