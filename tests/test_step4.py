"""Unit and integration tests for Step 4 Bioactivity and Properties.

Since T11 the only value Step 4 fills is the PIKAChU molecular weight of a predicted
SMILES. Everything else (logP, TPSA, HBD, HBA, rotatable bonds, QED, Lipinski, the
five bioactivity scores, predicted targets) must be ``None`` / empty and declared
``not_computed``; these tests pin that contract.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from funsuite_bgc_np import step4_bioactivity_properties as step4
from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.models import (
    METHOD_NOT_COMPUTED,
    BioactivityProperties,
    Step4BioactivityReport,
)
from funsuite_bgc_np.prediction import predict_bioactivity
from funsuite_bgc_np.step4_bioactivity_properties import (
    BIOACTIVITY_SCORE_FIELDS,
    NOT_COMPUTED_PHYSCHEM_FIELDS,
    PikachuUnavailableError,
    Step4BioactivityPropertiesPredictor,
    pikachu_method_label,
)

GLY_ALA_SMILES = "NCC(=O)NC(C)C(=O)O"  # C5H10N2O3, average mass 146.14
PHE_SMILES = "NC(Cc1ccccc1)C(=O)O"  # C9H11NO2, average mass 165.19
TSV_HEADERS = [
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


def _assert_only_molecular_weight_may_be_filled(result: BioactivityProperties) -> None:
    """Every field except ``molecular_weight`` is null and declared not_computed."""
    for field in NOT_COMPUTED_PHYSCHEM_FIELDS + BIOACTIVITY_SCORE_FIELDS:
        assert getattr(result, field) is None, f"{field} must be None (T11)"
    assert result.predicted_targets == []
    provenance = result.metadata["provenance"]
    for field in NOT_COMPUTED_PHYSCHEM_FIELDS:
        assert provenance[field] == METHOD_NOT_COMPUTED
    assert provenance["bioactivity_scores"] == METHOD_NOT_COMPUTED
    assert provenance["predicted_targets"] == METHOD_NOT_COMPUTED
    assert provenance["molecular_weight"] == result.method


def _write_step2(sample_dir: Path, predictions: list[dict]) -> Path:
    structures_dir = sample_dir / "structures"
    structures_dir.mkdir(parents=True, exist_ok=True)
    path = structures_dir / "step2_predictions.json"
    path.write_text(json.dumps({"sample_id": sample_dir.name, "predictions": predictions}), encoding="utf-8")
    return path


class TestStep4Record:
    """``predict_for_bgc`` never fabricates a value."""

    def test_smiles_gives_pikachu_molecular_weight_only(self) -> None:
        result = Step4BioactivityPropertiesPredictor().predict_for_bgc(
            bgc_id="BGC_RAICHU_001",
            consensus_class="NRPS",
            monomers=["Gly", "Ala"],
            smiles=GLY_ALA_SMILES,
        )
        assert isinstance(result, BioactivityProperties)
        assert result.predicted_structure_smiles == GLY_ALA_SMILES
        assert result.molecular_weight is not None
        assert 146.0 < result.molecular_weight < 146.3
        assert result.method == pikachu_method_label()
        assert result.method.startswith("upstream:pikachu-chem@")
        assert result.metadata["chemoinformatics_engine"].startswith("pikachu-chem@")
        assert result.metadata["monomer_count"] == 2
        _assert_only_molecular_weight_may_be_filled(result)

    @pytest.mark.parametrize(
        ("consensus_class", "monomers"),
        [
            ("NRPS", ["Phe", "Leu", "Val"]),
            ("Hybrid PKS-NRPS", ["Malonyl-CoA", "Phe"]),
            ("Terpene", None),
            ("Indole alkaloid", []),
        ],
    )
    def test_no_smiles_means_nothing_is_fabricated(self, consensus_class: str, monomers: list[str] | None) -> None:
        # The former MonomerFallback / ClassFallback and per-class bioactivity constants are gone.
        result = Step4BioactivityPropertiesPredictor().predict_for_bgc(
            bgc_id="BGC_001",
            consensus_class=consensus_class,
            monomers=monomers,
        )
        assert result.molecular_weight is None
        assert result.method == METHOD_NOT_COMPUTED
        assert result.metadata["chemoinformatics_engine"] is None
        assert result.metadata["consensus_class"] == consensus_class
        assert result.metadata["monomer_count"] == len(monomers or [])
        _assert_only_molecular_weight_may_be_filled(result)

    def test_unparseable_smiles_is_not_computed_with_a_reason(self) -> None:
        result = Step4BioactivityPropertiesPredictor().predict_for_bgc(
            bgc_id="BGC_BAD",
            consensus_class="NRPS",
            smiles="not-a-smiles",
        )
        assert result.molecular_weight is None
        assert result.method == METHOD_NOT_COMPUTED
        assert "could not parse" in result.metadata["molecular_weight_error"]
        _assert_only_molecular_weight_may_be_filled(result)

    def test_atomless_smiles_is_not_reported_as_zero_mass(self) -> None:
        # PIKAChU parses "1" leniently into a structure with no atoms; a 0.0 mass would be fabricated.
        result = Step4BioactivityPropertiesPredictor().predict_for_bgc(
            bgc_id="BGC_EMPTY",
            consensus_class="NRPS",
            smiles="1",
        )
        assert result.molecular_weight is None
        assert result.method == METHOD_NOT_COMPUTED
        assert "no atoms" in result.metadata["molecular_weight_error"]

    def test_missing_pikachu_is_a_loud_failure(self) -> None:
        predictor = Step4BioactivityPropertiesPredictor()
        with patch.object(step4, "_PIKACHU_IMPORT_ERROR", ImportError("No module named 'pikachu'")):
            with pytest.raises(PikachuUnavailableError, match="funsuite setup"):
                predictor.predict_for_bgc(bgc_id="BGC_X", consensus_class="NRPS", smiles=GLY_ALA_SMILES)
            # Without a SMILES PIKAChU is not needed, and still nothing is fabricated.
            result = predictor.predict_for_bgc(bgc_id="BGC_Y", consensus_class="NRPS")
        assert result.molecular_weight is None
        assert result.method == METHOD_NOT_COMPUTED


class TestStep4ProcessSample:
    def test_process_sample_end_to_end(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_02"
        _write_step2(
            sample_dir,
            [
                {
                    "bgc_id": "BGC_010",
                    "consensus_class": "NRPS",
                    "predicted_monomer_sequence": ["Gly", "Ala"],
                    "predicted_structure_smiles": GLY_ALA_SMILES,
                },
                {
                    "bgc_id": "BGC_011",
                    "consensus_class": "Terpene",
                    "predicted_monomer_sequence": [],
                    "predicted_structure_smiles": None,
                },
            ],
        )

        report = Step4BioactivityPropertiesPredictor().process_sample(sample_dir)
        assert isinstance(report, Step4BioactivityReport)
        assert report.total_evaluated_bgcs == 2
        assert report.metadata["raichu_structures_profiled"] == 1
        assert report.metadata["molecular_weights_computed"] == 1
        assert report.metadata["chemoinformatics_engine"].startswith("pikachu-chem@")
        assert "qed" in report.metadata["not_computed"]
        assert "antibacterial_score" in report.metadata["not_computed"]

        with_mw, without_mw = report.predictions
        assert with_mw.molecular_weight is not None and with_mw.method.startswith("upstream:pikachu-chem@")
        assert without_mw.molecular_weight is None and without_mw.method == METHOD_NOT_COMPUTED
        for record in report.predictions:
            _assert_only_molecular_weight_may_be_filled(record)

        # JSON output round-trips through the model (lipinski_violations is nullable since T11).
        out_json = sample_dir / "bioactivity" / "step4_bioactivity.json"
        assert out_json.is_file()
        reloaded = Step4BioactivityReport.model_validate(json.loads(out_json.read_text(encoding="utf-8")))
        assert reloaded.predictions[0].lipinski_violations is None
        assert reloaded.predictions[0].metadata["provenance"]["qed"] == METHOD_NOT_COMPUTED

        # TSV keeps the 16-column contract; every value Step 4 does not compute is N/A.
        tsv_path = sample_dir / "bioactivity" / "bioactivity_predictions.tsv"
        assert tsv_path.is_file()
        rows = [line.split("\t") for line in tsv_path.read_text(encoding="utf-8").splitlines()]
        assert rows[0] == TSV_HEADERS
        row = dict(zip(rows[0], rows[1]))
        assert row["predicted_structure_smiles"] == GLY_ALA_SMILES
        assert row["molecular_weight"] == "146.15"
        for column in TSV_HEADERS[3:]:
            assert row[column] == "N/A", column
        assert rows[2][2] == "N/A"  # no SMILES → no molecular weight

    def test_process_sample_from_step3_classification(self, tmp_path: Path) -> None:
        """Step 4 can ingest the Step 3 classification report directly."""
        sample_dir = tmp_path / "sample_step3"
        classif_dir = sample_dir / "classification"
        classif_dir.mkdir(parents=True)
        step3_payload = {
            "sample_id": "sample_step3",
            "classifications": [
                {
                    "bgc_id": "BGC_CYCLIC_001",
                    "funsuite_rule_based_class": "NRP",
                    "method": "funsuite-heuristic:class-rule",
                    "predicted_structure_smiles": "O=C1NCC(=O)N1",
                    "metadata": {"consensus_class": "NRPS", "monomers": ["Gly", "Gly"]},
                }
            ],
        }
        (classif_dir / "step3_classification.json").write_text(json.dumps(step3_payload), encoding="utf-8")

        report = Step4BioactivityPropertiesPredictor().process_sample(sample_dir)
        assert report.total_evaluated_bgcs == 1
        record = report.predictions[0]
        assert record.predicted_structure_smiles == "O=C1NCC(=O)N1"
        assert record.molecular_weight is not None
        assert record.method.startswith("upstream:pikachu-chem@")
        assert record.metadata["consensus_class"] == "NRPS"
        assert record.metadata["monomer_count"] == 2
        _assert_only_molecular_weight_may_be_filled(record)

    def test_process_sample_from_step1_consolidated(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_step1"
        consolidated_dir = sample_dir / "consolidated"
        consolidated_dir.mkdir(parents=True)
        payload = {
            "sample_id": "sample_step1",
            "bgcs": [
                {
                    "consolidated_id": "BGC_001",
                    "consensus_class": "NRPS",
                    "structure_prediction": {
                        "predicted_monomer_sequence": ["Phe"],
                        "predicted_structure_smiles": PHE_SMILES,
                    },
                },
                {"consolidated_id": "BGC_002", "consensus_class": "PKS"},
            ],
        }
        (consolidated_dir / "fungi_bgc_consolidated.json").write_text(json.dumps(payload), encoding="utf-8")

        report = Step4BioactivityPropertiesPredictor().process_sample(sample_dir)
        assert [p.bgc_id for p in report.predictions] == ["BGC_001", "BGC_002"]
        assert 165.0 < report.predictions[0].molecular_weight < 165.4
        assert report.predictions[1].molecular_weight is None
        assert report.metadata["molecular_weights_computed"] == 1


class TestPredictionEntryPoint:
    def test_json_input_delegates_to_step4(self, tmp_path: Path) -> None:
        sample_dir = tmp_path / "sample_json"
        step2_json = _write_step2(
            sample_dir,
            [{"bgc_id": "BGC_1", "consensus_class": "NRPS", "predicted_structure_smiles": GLY_ALA_SMILES}],
        )
        target = tmp_path / "out" / "predictions.tsv"
        assert predict_bioactivity(step2_json, output_path=target) == target
        assert target.is_file()
        assert "146.15" in target.read_text(encoding="utf-8")

    def test_non_json_input_raises(self, tmp_path: Path) -> None:
        feature_file = tmp_path / "features.tsv"
        feature_file.write_text("cluster_id\tvalue\nx\t1\n", encoding="utf-8")
        with pytest.raises(ValueError, match="JSON report"):
            predict_bioactivity(feature_file, output_path=tmp_path / "out.tsv")
        assert not (tmp_path / "out.tsv").exists()

    def test_missing_input_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            predict_bioactivity(tmp_path / "missing.json", output_path=tmp_path / "out.tsv")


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
        _write_step2(
            sample_dir,
            [
                {
                    "bgc_id": "BGC_TEST",
                    "consensus_class": "NRPS",
                    "predicted_monomer_sequence": ["Phe"],
                    "predicted_structure_smiles": PHE_SMILES,
                }
            ],
        )

        # Pre-flight is host-dependent (pikachu-chem); it has its own tests.
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"):
            rc = main(["bioactivity", str(sample_dir), "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        assert (sample_dir / "bioactivity" / "step4_bioactivity.json").is_file()
        tsv_path = sample_dir / "bioactivity" / "bioactivity_predictions.tsv"
        assert tsv_path.is_file()
        rows = [line.split("\t") for line in tsv_path.read_text(encoding="utf-8").splitlines()]
        row = dict(zip(rows[0], rows[1]))
        assert row["predicted_structure_smiles"] == PHE_SMILES
        assert row["molecular_weight"] == "165.19"
        assert row["qed"] == "N/A"
        assert row["antibacterial_score"] == "N/A"
        assert row["predicted_targets"] == "N/A"

    def test_cli_rejects_feature_files(self, tmp_path: Path) -> None:
        """The former placeholder 'feature file' branch is gone: the CLI refuses non-JSON inputs."""
        feature_file = tmp_path / "features.tsv"
        feature_file.write_text("cluster_id\tvalue\n", encoding="utf-8")
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"), pytest.raises(SystemExit) as excinfo:
            main(["bioactivity", str(feature_file), "--log-dir", str(tmp_path / "logs")])
        assert excinfo.value.code == 2
        assert not (tmp_path / "results").exists()
