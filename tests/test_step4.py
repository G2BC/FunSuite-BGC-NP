"""Unit and integration test suite for Step 4 Bioactivity and Properties."""

from __future__ import annotations

import json
from pathlib import Path

from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.models import (
    BioactivityProperties,
    Step4BioactivityReport,
)
from funsuite_bgc_np.step4_bioactivity_properties import (
    Step4BioactivityPropertiesPredictor,
)


class TestStep4BioactivityProperties:
    """Test suite for Step 4 bioactivity scoring and property calculation."""

    def test_nrps_peptide_properties(self) -> None:
        predictor = Step4BioactivityPropertiesPredictor()
        result = predictor.predict_for_bgc(
            bgc_id="BGC_001",
            consensus_class="NRPS",
            monomers=["Phe", "Leu", "Val"],
        )
        assert isinstance(result, BioactivityProperties)
        assert result.bgc_id == "BGC_001"
        assert result.molecular_weight is not None and result.molecular_weight > 300.0
        assert result.antibacterial_score == 0.85
        assert result.antifungal_score == 0.70
        assert "Bacterial cell wall synthesis" in result.predicted_targets

    def test_hybrid_properties(self) -> None:
        predictor = Step4BioactivityPropertiesPredictor()
        result = predictor.predict_for_bgc(
            bgc_id="BGC_002",
            consensus_class="Hybrid PKS-NRPS",
            monomers=["Malonyl-CoA", "Phe"],
        )
        assert result.antibacterial_score == 0.80
        assert result.cytotoxic_anticancer_score == 0.85
        assert "Proteasome" in result.predicted_targets

    def test_terpene_properties(self) -> None:
        predictor = Step4BioactivityPropertiesPredictor()
        result = predictor.predict_for_bgc(
            bgc_id="BGC_003",
            consensus_class="Terpene",
        )
        assert result.antiviral_score == 0.65
        assert result.cytotoxic_anticancer_score == 0.75

    def test_process_sample_end_to_end(self, tmp_path: Path) -> None:
        predictor = Step4BioactivityPropertiesPredictor()
        sample_dir = tmp_path / "sample_02"
        structures_dir = sample_dir / "structures"
        structures_dir.mkdir(parents=True)

        step2_payload = {
            "sample_id": "sample_02",
            "predictions": [
                {
                    "bgc_id": "BGC_010",
                    "consensus_class": "NRPS",
                    "predicted_monomer_sequence": ["Gly", "Ala"],
                }
            ],
        }
        with open(structures_dir / "step2_predictions.json", "w") as f:
            json.dump(step2_payload, f)

        report = predictor.process_sample(sample_dir)
        assert isinstance(report, Step4BioactivityReport)
        assert report.total_evaluated_bgcs == 1
        assert (sample_dir / "bioactivity" / "step4_bioactivity.json").is_file()
        assert (sample_dir / "bioactivity" / "bioactivity_predictions.tsv").is_file()


class TestStep4CliIntegration:
    """Test CLI parser and command dispatch for Step 4."""

    def test_cli_parser_bioactivity(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["bioactivity", "results/sample"])
        assert args.command == "bioactivity"
        assert args.sample_dir_or_input == "results/sample"

    def test_cli_parser_aliases(self) -> None:
        parser = build_parser()
        args1 = parser.parse_args(["predict", "results/sample"])
        assert args1.command == "predict"

        args2 = parser.parse_args(["step4", "results/sample"])
        assert args2.command == "step4"

        args3 = parser.parse_args(["predict-bioactivity", "results/sample"])
        assert args3.command == "predict-bioactivity"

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
                    "predicted_monomer_sequence": ["Phe"],
                }
            ],
        }
        with open(structures_dir / "step2_predictions.json", "w") as f:
            json.dump(step2_payload, f)

        rc = main(["bioactivity", str(sample_dir), "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        assert (sample_dir / "bioactivity" / "step4_bioactivity.json").is_file()
        assert (sample_dir / "bioactivity" / "bioactivity_predictions.tsv").is_file()
