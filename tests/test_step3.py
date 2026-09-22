"""Unit and integration test suite for Step 3 Chemical Classification."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.models import (
    METHOD_NOT_COMPUTED,
    ChemicalClassification,
    Step3ClassificationReport,
)
from funsuite_bgc_np.step3_chemical_classifier import (
    CLASS_RULE_METHOD,
    Step3ChemicalClassifier,
    rule_based_class,
)

CLASSYFIRE_FIELDS = (
    "classyfire_kingdom",
    "classyfire_superclass",
    "classyfire_class",
    "classyfire_subclass",
)
NPCLASSIFIER_FIELDS = (
    "npclassifier_pathway",
    "npclassifier_superclass",
    "npclassifier_class",
)


def _assert_no_taxonomy(result: ChemicalClassification) -> None:
    """Step 3 must never emit a ClassyFire/NPClassifier label without a service call."""
    for field in CLASSYFIRE_FIELDS + NPCLASSIFIER_FIELDS:
        assert getattr(result, field) is None, field
    assert result.scaffold_family is None
    assert result.confidence is None
    provenance = result.metadata["provenance"]
    assert provenance["classyfire"] == METHOD_NOT_COMPUTED
    assert provenance["npclassifier"] == METHOD_NOT_COMPUTED
    assert provenance["scaffold_family"] == METHOD_NOT_COMPUTED


class TestRuleBasedClass:
    """The only class label FunSuite derives itself is a string rule over the consensus class."""

    @pytest.mark.parametrize(
        ("consensus_class", "expected"),
        [
            ("NRPS", "NRP"),
            ("nrps-like", "NRP"),
            ("Hybrid PKS-NRPS", "Polyketide+NRP"),
            ("T1PKS-NRPS", "Polyketide+NRP"),
            ("T1PKS", "Polyketide"),
            ("HR-PKS", "Polyketide"),
            ("NR-PKS", "Polyketide"),
            ("Terpene", "Terpene"),
            ("Indole", "Alkaloid"),
            ("Alkaloid", "Alkaloid"),
        ],
    )
    def test_known_classes(self, consensus_class: str, expected: str) -> None:
        assert rule_based_class(consensus_class) == expected

    @pytest.mark.parametrize("consensus_class", ["", "Unknown", "RiPP", "Saccharide", "Other", None])
    def test_unmapped_classes_are_none_not_echoed(self, consensus_class: str | None) -> None:
        assert rule_based_class(consensus_class) is None

    def test_method_label_vocabulary(self) -> None:
        assert CLASS_RULE_METHOD == "funsuite-heuristic:class-rule"


class TestStep3ChemicalClassifier:
    """Test suite for the Step 3 record builder."""

    def test_nrps_record_has_rule_class_and_no_taxonomy(self) -> None:
        classifier = Step3ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_001",
            consensus_class="NRPS",
            monomers=["D-Phe", "Pro", "Val"],
        )
        assert isinstance(result, ChemicalClassification)
        assert result.bgc_id == "BGC_001"
        assert result.funsuite_rule_based_class == "NRP"
        assert result.method == CLASS_RULE_METHOD
        assert result.metadata["provenance"]["funsuite_rule_based_class"] == CLASS_RULE_METHOD
        assert result.metadata["monomer_count"] == 3
        _assert_no_taxonomy(result)

    def test_hybrid_terpene_indole_rule_classes(self) -> None:
        classifier = Step3ChemicalClassifier()
        cases = {
            "Hybrid PKS-NRPS": "Polyketide+NRP",
            "HR-PKS": "Polyketide",
            "Terpene": "Terpene",
            "Indole": "Alkaloid",
        }
        for consensus_class, expected in cases.items():
            result = classifier.classify_bgc(bgc_id="BGC_X", consensus_class=consensus_class)
            assert result.funsuite_rule_based_class == expected, consensus_class
            assert result.method == CLASS_RULE_METHOD
            _assert_no_taxonomy(result)

    def test_unknown_class_is_not_computed(self) -> None:
        classifier = Step3ChemicalClassifier()
        result = classifier.classify_bgc(bgc_id="BGC_U", consensus_class="Unknown")
        assert result.funsuite_rule_based_class is None
        assert result.method == METHOD_NOT_COMPUTED
        assert result.metadata["provenance"]["funsuite_rule_based_class"] == METHOD_NOT_COMPUTED
        _assert_no_taxonomy(result)

    def test_mibig_class_only_from_hit_never_from_rule(self) -> None:
        classifier = Step3ChemicalClassifier()
        without_hit = classifier.classify_bgc(bgc_id="BGC_A", consensus_class="NRPS")
        assert without_hit.mibig_chemical_class is None
        with_hit = classifier.classify_bgc(
            bgc_id="BGC_B",
            consensus_class="NRPS",
            mibig_hit={"accession": "BGC0000001", "product_class": "Polyketide"},
        )
        assert with_hit.mibig_chemical_class == "Polyketide"
        assert with_hit.funsuite_rule_based_class == "NRP"

    def test_cyclic_smiles_never_yields_taxonomy(self) -> None:
        classifier = Step3ChemicalClassifier()
        smiles = "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C"
        result = classifier.classify_bgc(
            bgc_id="BGC_C",
            consensus_class="NRPS",
            monomers=["Val", "Phe"],
            smiles=smiles,
            cyclic_smiles=[smiles],
            raichu_details={"source_mode": "synthetic", "cyclic_products_count": 1},
        )
        assert result.predicted_structure_smiles == smiles
        assert result.metadata["is_cyclic"] is True
        assert result.metadata["cyclic_smiles_count"] == 1
        _assert_no_taxonomy(result)

    def test_bgc_mac_prediction_is_passed_through(self) -> None:
        classifier = Step3ChemicalClassifier()
        result = classifier.classify_bgc(
            bgc_id="BGC_M",
            consensus_class="Terpene",
            bgc_mac_prediction="Terpene",
            bgc_mac_probabilities={"Terpene": 0.9, "NRP": 0.1},
        )
        assert result.bgc_mac_prediction == "Terpene"
        assert result.bgc_mac_probabilities == {"Terpene": 0.9, "NRP": 0.1}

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

        report = classifier.process_sample(sample_dir, skip_bgc_mac=True)
        assert isinstance(report, Step3ClassificationReport)
        assert report.total_classified_bgcs == 2
        assert (sample_dir / "classification" / "step3_classification.json").is_file()
        assert (sample_dir / "classification" / "chemical_classification.tsv").is_file()
        for record in report.classifications:
            _assert_no_taxonomy(record)
        assert [c.funsuite_rule_based_class for c in report.classifications] == ["NRP", "Terpene"]

    def test_process_consolidated_report_copies_mibig_hit_class(self, tmp_path: Path) -> None:
        classifier = Step3ChemicalClassifier()
        sample_dir = tmp_path / "sample_02"
        cons_dir = sample_dir / "consolidated"
        cons_dir.mkdir(parents=True)
        payload = {
            "sample_id": "sample_02",
            "bgcs": [
                {
                    "consolidated_id": "BGC_001_scaffold_1",
                    "consensus_class": "T1PKS",
                    "mibig_top_hit": {"accession": "BGC0000002", "product_class": "Polyketide"},
                },
                {
                    "consolidated_id": "BGC_002_scaffold_1",
                    "consensus_class": "Other",
                },
            ],
        }
        with open(cons_dir / "fungi_bgc_consolidated.json", "w") as f:
            json.dump(payload, f)

        report = classifier.process_sample(sample_dir, skip_bgc_mac=True)
        by_id = {c.bgc_id: c for c in report.classifications}
        assert by_id["BGC_001_scaffold_1"].mibig_chemical_class == "Polyketide"
        assert by_id["BGC_001_scaffold_1"].funsuite_rule_based_class == "Polyketide"
        assert by_id["BGC_002_scaffold_1"].mibig_chemical_class is None
        assert by_id["BGC_002_scaffold_1"].funsuite_rule_based_class is None
        assert by_id["BGC_002_scaffold_1"].method == METHOD_NOT_COMPUTED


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

        smiles = "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C"
        step2_payload = {
            "sample_id": "test_sample",
            "predictions": [
                {
                    "bgc_id": "BGC_TEST",
                    "consensus_class": "NRPS",
                    "predicted_monomer_sequence": ["Val", "Phe"],
                    "predicted_structure_smiles": smiles,
                    "predicted_structure_cyclic_smiles": [smiles],
                    "raichu_details": {"source_mode": "synthetic", "cyclic_products_count": 1},
                }
            ],
        }
        with open(structures_dir / "step2_predictions.json", "w") as f:
            json.dump(step2_payload, f)

        # Pre-flight is host-dependent (BGC-MAC checkpoints); it has its own tests.
        with patch("funsuite_bgc_np.cli.ensure_tool_ready"):
            rc = main(["classify", str(sample_dir), "--skip-bgc-mac", "--log-dir", str(tmp_path / "logs")])
        assert rc == 0
        json_out = sample_dir / "classification" / "step3_classification.json"
        assert json_out.is_file()
        with open(json_out, "r", encoding="utf-8") as f:
            report_data = json.load(f)
        assert report_data["total_classified_bgcs"] == 1
        assert report_data["metadata"]["raichu_structures_classified"] == 1
        c0 = report_data["classifications"][0]
        assert c0["predicted_structure_smiles"] == smiles
        assert c0["funsuite_rule_based_class"] == "NRP"
        assert c0["method"] == "funsuite-heuristic:class-rule"
        for field in CLASSYFIRE_FIELDS + NPCLASSIFIER_FIELDS:
            assert c0[field] is None, field
        assert c0["scaffold_family"] is None
        assert c0["confidence"] is None
        assert c0["metadata"]["provenance"]["classyfire"] == "not_computed"
        assert c0["metadata"]["provenance"]["npclassifier"] == "not_computed"

        tsv_out = sample_dir / "classification" / "chemical_classification.tsv"
        assert tsv_out.is_file()
        with open(tsv_out, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        assert len(rows) == 1
        row = rows[0]
        assert row["predicted_structure_smiles"] == smiles
        assert row["funsuite_rule_based_class"] == "NRP"
        assert row["method"] == "funsuite-heuristic:class-rule"
        for field in CLASSYFIRE_FIELDS + NPCLASSIFIER_FIELDS + ("scaffold_family", "confidence"):
            assert row[field] == "N/A", field
