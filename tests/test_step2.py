"""Unit and integration test suite for Step 2 Structure Prediction.

Validates the biological routing logic of the Tractability Gate, the Strategy
Pattern plugin architecture (BaseTierATool), and A/AT-domain specificity
extraction and mapping (antiSMASH harvest + Stachelhaus-NN matcher).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.models import (
    METHOD_NOT_COMPUTED,
    ADomainFeature,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    GeneFeature,
    MobilomeContext,
    Step2StructureReport,
    ToolEvidence,
)
from funsuite_bgc_np.step2_structure_predictor import (
    STACHELHAUS_NN_METHOD,
    STACHELHAUS_NN_TOOL,
    STACHELHAUS_REFERENCE_TSV,
    AntiSmashHarvester,
    BaseTierATool,
    RaichuRunner,
    StachelhausNearestNeighbour,
    StachelhausNnRunner,
    Step2StructurePredictor,
    TractabilityGate,
    load_stachelhaus_reference,
)

# ==============================================================================
# FIXTURES: MOCK BGC CONSTRUCTORS
# ==============================================================================


@pytest.fixture
def mock_mobilome() -> MobilomeContext:
    """Fixture providing a standard unlinked mobilome context."""
    return MobilomeContext(is_starship_linked=False)


@pytest.fixture
def mock_nrps_bgc(mock_mobilome: MobilomeContext) -> ConsolidatedBGC:
    """Fixture providing a mock collinear NRPS BGC with two adenylation domains."""
    genes = [
        GeneFeature(
            locus_tag="NRPS_GENE_1",
            gene_name="nrpsA",
            product="Non-ribosomal peptide synthetase subunit A",
            start=1000,
            end=5000,
            strand=1,
            function="core",
            is_core=True,
            pfam=["PF00501"],
            domains=[
                {
                    "domain": "AMP-binding",
                    "start": 1200,
                    "end": 2500,
                    "source": "antiSMASH",
                },
                {
                    "domain": "PCP",
                    "start": 2600,
                    "end": 2850,
                    "source": "antiSMASH",
                },
                {
                    "domain": "Condensation_LCL",
                    "start": 2900,
                    "end": 4500,
                    "source": "antiSMASH",
                },
            ],
            annotations={"translation": "MKLLV...VALINE_ACTIVATING_SEQ..."},
        ),
        GeneFeature(
            locus_tag="NRPS_GENE_2",
            gene_name="nrpsB",
            product="Non-ribosomal peptide synthetase subunit B",
            start=5500,
            end=9000,
            strand=1,
            function="core",
            is_core=True,
            pfam=["PF00501"],
            domains=[
                {
                    "domain": "AMP-binding",
                    "start": 5700,
                    "end": 7000,
                    "source": "antiSMASH",
                },
                {
                    "domain": "Thioesterase",
                    "start": 7500,
                    "end": 8800,
                    "source": "antiSMASH",
                },
            ],
            annotations={"translation": "MVVLL...LEUCINE_ACTIVATING_SEQ..."},
        ),
        GeneFeature(
            locus_tag="TAILORING_GENE",
            gene_name="ox1",
            product="Cytochrome P450 monooxygenase",
            start=9500,
            end=11000,
            strand=-1,
            function="tailoring",
            is_core=False,
            is_tailoring=True,
            pfam=["PF00067"],
            domains=[],
        ),
    ]

    return ConsolidatedBGC(
        consolidated_id="BGC_001_scaffold_1",
        scaffold="scaffold_1",
        consensus_class="NRPS",
        consensus_tier="High",
        max_start=1000,
        max_end=11000,
        genes=genes,
        tool_predictions=[
            ToolEvidence(
                tool_name="antiSMASH",
                original_id="region001",
                raw_class="NRPS",
                start=1000,
                end=11000,
            )
        ],
        mobilome=mock_mobilome,
    )


@pytest.fixture
def mock_terpene_bgc(mock_mobilome: MobilomeContext) -> ConsolidatedBGC:
    """Fixture providing a mock Terpene BGC (non-collinear / non-tractable)."""
    genes = [
        GeneFeature(
            locus_tag="TERP_GENE_1",
            gene_name="cyc1",
            product="Trichodiene synthase",
            start=20000,
            end=23000,
            strand=1,
            function="core",
            is_core=True,
            pfam=["PF00494"],
            domains=[{"domain": "Terpene_synth_C", "start": 20500, "end": 22800}],
        )
    ]
    return ConsolidatedBGC(
        consolidated_id="BGC_002_scaffold_1",
        scaffold="scaffold_1",
        consensus_class="Terpene",
        consensus_tier="High",
        max_start=20000,
        max_end=23000,
        genes=genes,
        tool_predictions=[
            ToolEvidence(
                tool_name="antiSMASH",
                original_id="region002",
                raw_class="Terpene",
                start=20000,
                end=23000,
            )
        ],
        mobilome=mock_mobilome,
    )


@pytest.fixture
def mock_hybrid_bgc(mock_mobilome: MobilomeContext) -> ConsolidatedBGC:
    """Fixture providing a mock Hybrid PKS-NRPS BGC."""
    genes = [
        GeneFeature(
            locus_tag="HYB_GENE_1",
            gene_name="pks_nrps_1",
            product="Hybrid PKS-NRPS synthetase",
            start=30000,
            end=38000,
            strand=1,
            function="core",
            is_core=True,
            pfam=["PF00501", "PF00109"],
            domains=[
                {"domain": "PKS_KS", "start": 30200, "end": 31500},
                {"domain": "PKS_AT", "start": 31800, "end": 32900},
                {"domain": "AMP-binding", "start": 34000, "end": 35500},
                {"domain": "PCP", "start": 35800, "end": 36100},
            ],
        )
    ]
    return ConsolidatedBGC(
        consolidated_id="BGC_003_scaffold_1",
        scaffold="scaffold_1",
        consensus_class="Hybrid PKS-NRPS",
        consensus_tier="High",
        max_start=30000,
        max_end=38000,
        genes=genes,
        tool_predictions=[],
        mobilome=mock_mobilome,
    )


# ==============================================================================
# TEST SUITE
# ==============================================================================


class TestTractabilityGate:
    """Tests evaluating the biological routing logic of the Tractability Gate."""

    def test_nrps_routes_to_tier_a(self, mock_nrps_bgc: ConsolidatedBGC) -> None:
        """Test 1: Feed mock NRPS cluster; assert it routes to Tier A."""
        eligible, status = TractabilityGate.route_bgc(mock_nrps_bgc)
        assert eligible is True
        assert status == "Eligible - Processed"

        predictor = Step2StructurePredictor()
        pred = predictor.predict_bgc(mock_nrps_bgc)

        assert pred.bgc_id == "BGC_001_scaffold_1"
        assert pred.tractability_tier == "Tier A"
        assert pred.status == "Eligible - Processed"
        assert len(pred.a_domains) == 2
        assert mock_nrps_bgc.structure_prediction is not None
        assert mock_nrps_bgc.structure_prediction.tractability_tier == "Tier A"

    def test_terpene_bypasses_tier_a(self, mock_terpene_bgc: ConsolidatedBGC) -> None:
        """Test 2: Feed mock Terpene cluster; assert it bypasses Tier A."""
        eligible, status = TractabilityGate.route_bgc(mock_terpene_bgc)
        assert eligible is False
        assert status == "Bypassed - Non-tractable assembly line"

        predictor = Step2StructurePredictor()
        pred = predictor.predict_bgc(mock_terpene_bgc)

        assert pred.bgc_id == "BGC_002_scaffold_1"
        assert pred.tractability_tier == "Bypassed"
        assert pred.status == "Bypassed - Non-tractable assembly line"
        assert len(pred.a_domains) == 0
        assert len(pred.predicted_monomer_sequence) == 0
        assert mock_terpene_bgc.structure_prediction is not None
        assert (
            mock_terpene_bgc.structure_prediction.status
            == "Bypassed - Non-tractable assembly line"
        )

    def test_hybrid_pks_nrps_routes_to_tier_a(
        self, mock_hybrid_bgc: ConsolidatedBGC
    ) -> None:
        """Verify that Hybrid PKS-NRPS clusters are recognized as eligible Tier A assembly lines."""
        eligible, status = TractabilityGate.route_bgc(mock_hybrid_bgc)
        assert eligible is True
        assert status == "Eligible - Processed"

        predictor = Step2StructurePredictor()
        pred = predictor.predict_bgc(mock_hybrid_bgc)
        assert pred.tractability_tier == "Tier A"
        assert len(pred.a_domains) == 2
        assert pred.a_domains[0].domain_type == "AT"
        assert pred.a_domains[0].locus_tag == "HYB_GENE_1"
        assert pred.a_domains[1].domain_type == "A"
        assert pred.a_domains[1].locus_tag == "HYB_GENE_1"

    @pytest.mark.parametrize(
        "bgc_class,expected_eligible",
        [
            ("NRPS", True),
            ("T1PKS", True),
            ("Type I PKS", True),
            ("TYPE 1 PKS", True),
            ("Hybrid PKS-NRPS", True),
            ("PKS-NRPS", True),
            ("NRPS-PKS", True),
            ("PKS/NRPS", True),
            ("Terpene", False),
            ("Indole", False),
            ("HR-PKS", False),
            ("NR-PKS", False),
            ("RiPP", True),
            ("Saccharide", False),
            ("Other", False),
            (None, False),
            ("", False),
        ],
    )
    def test_class_eligibility_matrix(
        self, bgc_class: str | None, expected_eligible: bool
    ) -> None:
        """Verify strict classification across all secondary metabolite product classes."""
        assert TractabilityGate.is_tier_a_eligible(bgc_class) == expected_eligible


class TestSpecificityRunner:
    """Tests evaluating A/AT-domain isolation and substrate attribution (Stachelhaus-NN runner)."""

    def test_a_domain_isolation(self, mock_nrps_bgc: ConsolidatedBGC) -> None:
        """Assert that A-domains are isolated and extracted with exact coordinates and locus tags."""
        runner = StachelhausNnRunner()
        domains = runner.extract_features(mock_nrps_bgc)

        assert len(domains) == 2
        assert domains[0].domain_id == "NRPS_GENE_1_A1"
        assert domains[0].locus_tag == "NRPS_GENE_1"
        assert domains[0].start == 1200
        assert domains[0].end == 2500

        assert domains[1].domain_id == "NRPS_GENE_2_A1"
        assert domains[1].locus_tag == "NRPS_GENE_2"
        assert domains[1].start == 5700
        assert domains[1].end == 7000

    def test_maspr_output_parsing_and_substrate_attachment(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        """Test 3: Feed an external predictions file; assert parsed substrates attach to Pydantic models."""
        maspr_file = tmp_path / "maspr_results.tsv"
        maspr_content = (
            "domain_id\tpredicted_substrate\tconfidence\talternative_substrates\n"
            "NRPS_GENE_1_A1\tVal\t0.95\tLeu:0.03,Ile:0.02\n"
            "NRPS_GENE_2_A1\tD-Ala\t0.88\tAla:0.08,Gly:0.04\n"
        )
        maspr_file.write_text(maspr_content, encoding="utf-8")

        runner = StachelhausNnRunner()
        parsed = runner.parse_output(maspr_file)
        assert len(parsed) == 2
        assert parsed["NRPS_GENE_1_A1"]["substrate"] == "Val"
        assert parsed["NRPS_GENE_1_A1"]["confidence"] == 0.95
        assert parsed["NRPS_GENE_2_A1"]["substrate"] == "D-Ala"

        predictor = Step2StructurePredictor(tools=[runner])
        pred = predictor.predict_bgc(mock_nrps_bgc, maspr_file=maspr_file)

        # Assert substrates attached to A-domains
        assert len(pred.a_domains) == 2
        assert pred.a_domains[0].predicted_substrate == "Val"
        assert pred.a_domains[0].confidence == 0.95
        assert len(pred.a_domains[0].alternative_substrates) == 2

        assert pred.a_domains[1].predicted_substrate == "D-Ala"
        assert pred.a_domains[1].confidence == 0.88

        # Assert assembly of predicted monomer sequence
        assert pred.predicted_monomer_sequence == ["Val", "D-Ala"]

    def test_maspr_json_output_parsing(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        """Verify parsing of a JSON-formatted external predictions file."""
        maspr_json = tmp_path / "maspr_results.json"
        data = {
            "predictions": [
                {"domain_id": "NRPS_GENE_1_A1", "substrate": "Phe", "confidence": 0.91},
                {"domain_id": "NRPS_GENE_2_A1", "substrate": "Pro", "confidence": 0.89},
            ]
        }
        maspr_json.write_text(json.dumps(data), encoding="utf-8")

        predictor = Step2StructurePredictor()
        pred = predictor.predict_bgc(mock_nrps_bgc, maspr_file=maspr_json)

        assert pred.predicted_monomer_sequence == ["Phe", "Pro"]
        assert pred.a_domains[0].predicted_substrate == "Phe"
        assert pred.a_domains[1].predicted_substrate == "Pro"


class TestStrategyPatternExtensibility:
    """Verify that new tools can be plugged in without modifying core routing logic."""

    class MockRaichuTailoringRunner(BaseTierATool):
        """Mock extension tool simulating RAIChU tailoring assembly."""

        @property
        def name(self) -> str:
            return "RAIChU"

        @property
        def version(self) -> str:
            return "v1.2.0"

        def extract_features(self, bgc: ConsolidatedBGC) -> list[ADomainFeature]:
            return []

        def predict(
            self,
            bgc: ConsolidatedBGC,
            domains: list[ADomainFeature],
            precomputed_file: Path | str | None = None,
            **kwargs: Any,
        ) -> list[ADomainFeature]:
            # Decorate existing domains with simulated tailoring metadata
            return [
                d.model_copy(
                    update={"metadata": {**d.metadata, "raichu_tailored": True}}
                )
                for d in domains
            ]

        def parse_output(self, output_path: Path | str) -> dict[str, dict[str, Any]]:
            return {}

    def test_plugin_registration(self, mock_nrps_bgc: ConsolidatedBGC) -> None:
        """Verify dynamic tool registration and collaborative pipeline execution."""
        predictor = Step2StructurePredictor()
        assert len(predictor.registered_tools) == 2  # Stachelhaus-NN and RAIChU by default

        mock_tool = self.MockRaichuTailoringRunner()
        predictor.register_tool(mock_tool)
        assert len(predictor.registered_tools) == 3

        pred = predictor.predict_bgc(mock_nrps_bgc)
        assert STACHELHAUS_NN_TOOL in pred.metadata["tools_executed"]
        assert "RAIChU" in pred.metadata["tools_executed"]
        assert all(d.metadata.get("raichu_tailored") is True for d in pred.a_domains)


class TestFullSampleProcessing:
    """End-to-end integration test processing a multi-BGC consolidated sample report."""

    def test_process_sample_end_to_end(
        self,
        tmp_path: Path,
        mock_nrps_bgc: ConsolidatedBGC,
        mock_terpene_bgc: ConsolidatedBGC,
        mock_hybrid_bgc: ConsolidatedBGC,
    ) -> None:
        """Verify full ingest-route-predict-export cycle on a complete sample."""
        # 1. Build consolidated report containing eligible and ineligible BGCs
        sample_report = ConsolidatedSampleReport(
            sample_id="GCA_TEST_001.1",
            assembly_id="ASM_TEST",
            created_at="2026-09-16T10:00:00Z",
            tools_detected=["antiSMASH", "f-BGM"],
            total_consolidated_bgcs=3,
            tier_summary={"High": 3},
            class_summary={"NRPS": 1, "Terpene": 1, "Hybrid PKS-NRPS": 1},
            bgcs=[mock_nrps_bgc, mock_terpene_bgc, mock_hybrid_bgc],
        )

        in_file = tmp_path / "fungi_bgc_consolidated.json"
        in_file.write_text(sample_report.model_dump_json(indent=2), encoding="utf-8")

        out_file = tmp_path / "step2_predictions.json"
        maspr_file = tmp_path / "maspr.tsv"
        maspr_file.write_text(
            "domain_id\tsubstrate\tconfidence\n"
            "NRPS_GENE_1_A1\tLeu\t0.99\n"
            "NRPS_GENE_2_A1\tIle\t0.96\n"
            "HYB_GENE_1_A1\tGly\t0.91\n",
            encoding="utf-8",
        )

        predictor = Step2StructurePredictor()
        report: Step2StructureReport = predictor.process_sample(
            input_path=in_file,
            output_path=out_file,
            maspr_file=maspr_file,
        )

        # 2. Verify summary counts and routing
        assert report.sample_id == "GCA_TEST_001.1"
        assert report.total_bgcs == 3
        assert report.tier_a_eligible_count == 2  # NRPS and Hybrid
        assert report.tier_a_bypassed_count == 1  # Terpene
        assert len(report.predictions) == 3

        # NRPS assertions
        nrps_pred = next(
            p for p in report.predictions if p.bgc_id == "BGC_001_scaffold_1"
        )
        assert nrps_pred.tractability_tier == "Tier A"
        assert nrps_pred.predicted_monomer_sequence == ["Leu", "Ile"]

        # Terpene assertions
        terp_pred = next(
            p for p in report.predictions if p.bgc_id == "BGC_002_scaffold_1"
        )
        assert terp_pred.tractability_tier == "Bypassed"
        assert terp_pred.status == "Bypassed - Non-tractable assembly line"
        assert terp_pred.predicted_monomer_sequence == []

        # Hybrid assertions
        hyb_pred = next(
            p for p in report.predictions if p.bgc_id == "BGC_003_scaffold_1"
        )
        assert hyb_pred.tractability_tier == "Tier A"
        # The AT domain has no antiSMASH call and no external row: nothing is invented
        # (previously a hard-coded Malonyl-CoA at 0.90), so only Gly enters the chain.
        assert hyb_pred.predicted_monomer_sequence == ["Gly"]
        at_dom = next(d for d in hyb_pred.a_domains if d.domain_type == "AT")
        assert at_dom.predicted_substrate is None
        assert at_dom.confidence is None
        assert at_dom.method == METHOD_NOT_COMPUTED
        a_dom = next(d for d in hyb_pred.a_domains if d.domain_type == "A")
        assert a_dom.tool == "external_predictions"

        # 3. Verify output JSON and TSV files were serialized
        assert out_file.is_file()
        with open(out_file, "r", encoding="utf-8") as f:
            saved_data = json.load(f)
        assert saved_data["tier_a_eligible_count"] == 2
        assert saved_data["tier_a_bypassed_count"] == 1
        assert "specificity_tsv" in saved_data["metadata"]
        assert saved_data["specificity_tsv_path"].endswith("stachelhaus_nn_predictions.tsv")

        tsv_file = tmp_path / "stachelhaus_nn_predictions.tsv"
        assert tsv_file.is_file()
        tsv_lines = tsv_file.read_text(encoding="utf-8").strip().splitlines()
        assert tsv_lines[0].startswith("bgc_id\tlocus_tag\tdomain_id")
        assert tsv_lines[0].endswith("\ttool\tmethod")
        # Header + 2 domains from NRPS + 2 domains from Hybrid (1 AT + 1 A) = 5 lines
        assert len(tsv_lines) == 5
        assert "Leu" in tsv_lines[1]
        assert "Ile" in tsv_lines[2]
        at_row = tsv_lines[3].split("\t")
        assert at_row[7] == "N/A" and at_row[8] == "N/A" and at_row[12] == METHOD_NOT_COMPUTED
        assert "Malonyl-CoA" not in tsv_lines[3]
        assert "Gly" in tsv_lines[4]
        assert "MASPR" not in tsv_file.read_text(encoding="utf-8")


class TestStep2CliIntegration:
    """Test CLI parsing and execution for funsuite structure subcommands and aliases."""

    def test_cli_structure_parser_positional(self):
        parser = build_parser()
        args = parser.parse_args(["structure", "results/GCA_014839625.1"])
        assert args.command == "structure"
        assert args.sample_dir_or_json == "results/GCA_014839625.1"
        assert args.tools == "maspr,raichu"

    def test_cli_structure_parser_flags(self):
        parser = build_parser()
        args = parser.parse_args(
            [
                "structure",
                "-i",
                "results/sample/consolidated/fungi_bgc_consolidated.json",
                "-o",
                "results/sample/structures/custom.json",
                "--maspr-output",
                "path/to/maspr.tsv",
                "--tools",
                "maspr",
            ]
        )
        assert args.command == "structure"
        assert (
            args.input_path == "results/sample/consolidated/fungi_bgc_consolidated.json"
        )
        assert args.output_path == "results/sample/structures/custom.json"
        assert args.maspr_output == "path/to/maspr.tsv"

    def test_cli_predict_structure_alias(self):
        parser = build_parser()
        args = parser.parse_args(["predict-structure", "results/sample"])
        assert args.command == "predict-structure"
        assert args.sample_dir_or_json == "results/sample"

    def test_cli_step2_alias(self):
        parser = build_parser()
        args = parser.parse_args(["step2", "results/sample"])
        assert args.command == "step2"
        assert args.sample_dir_or_json == "results/sample"

    def test_cli_structure_execution_end_to_end(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mock_nrps_bgc: ConsolidatedBGC,
        mock_terpene_bgc: ConsolidatedBGC,
    ):
        # Create minimal consolidated JSON
        sample_dir = tmp_path / "sample_test"
        cons_dir = sample_dir / "consolidated"
        cons_dir.mkdir(parents=True)
        json_file = cons_dir / "fungi_bgc_consolidated.json"

        sample_report = ConsolidatedSampleReport(
            sample_id="SAMPLE_TEST",
            created_at="2026-09-16T00:00:00Z",
            tools_detected=["antismash"],
            total_consolidated_bgcs=2,
            tier_summary={"High": 2},
            class_summary={"NRPS": 1, "Terpene": 1},
            bgcs=[mock_nrps_bgc, mock_terpene_bgc],
        )
        json_file.write_text(sample_report.model_dump_json(indent=2), encoding="utf-8")

        monkeypatch.setattr(
            "sys.argv",
            [
                "funsuite",
                "structure",
                str(sample_dir),
                "--log-dir",
                str(tmp_path / "logs"),
            ],
        )
        # Pre-flight is host-dependent (BGC-MAP weights); it has its own tests.
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *a, **k: None)
        exit_code = main()
        assert exit_code == 0

        pred_file = sample_dir / "structures" / "step2_predictions.json"
        assert pred_file.is_file()
        with open(pred_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        assert data["total_bgcs"] == 2
        assert data["tier_a_eligible_count"] == 1
        assert data["tier_a_bypassed_count"] == 1

        tsv_file = sample_dir / "structures" / "stachelhaus_nn_predictions.tsv"
        assert tsv_file.is_file()
        tsv_lines = tsv_file.read_text(encoding="utf-8").strip().splitlines()
        assert tsv_lines[0].startswith("bgc_id\tlocus_tag\tdomain_id")
        assert len(tsv_lines) == 3  # header + 2 A-domains from mock_nrps_bgc


class TestAntiSmashHarvesterAndPksIntegration:
    """Tests for harvesting antiSMASH NRPS A-domains and PKS AT-domains."""

    def test_mock_antismash_harvesting(self, tmp_path: Path):
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()

        # Create mock antiSMASH JSON with an A-domain and an AT-domain
        as_json = as_dir / "sample_genomic.json"
        data = {
            "records": [
                {
                    "id": "ctg1",
                    "modules": {
                        "antismash.modules.nrps_pks": {
                            "consensus": {
                                "nrpspksdomains_LOCUS_1_AMP-binding.1": "Leu",
                                "nrpspksdomains_LOCUS_2_PKS_AT.1": "mal",
                            },
                            "domain_predictions": {
                                "nrpspksdomains_LOCUS_1_AMP-binding.1": {
                                    "nrpys": {
                                        "aa10": "DAGFAGVIMK",
                                        "aa34": "SGHTSDVSIGETFLLFGGEINSFGPAECSIWTHC",
                                        "stachelhaus_matches": [
                                            {
                                                "substrates": [
                                                    {"short": "Leu", "long": "leucine"}
                                                ],
                                                "signature": "DAATAGLIMK",
                                                "aa10_score": 0.85,
                                            }
                                        ],
                                    }
                                },
                                "nrpspksdomains_LOCUS_2_PKS_AT.1": {
                                    "minowa_at": {
                                        "predictions": [["Malonyl-CoA", 100.0]]
                                    },
                                    "signature": {
                                        "predictions": {
                                            "mal": ["sig1", "QYSPVVTQQAGHSLGRPFAFHAHV", 100.0]
                                        }
                                    },
                                },
                            },
                        }
                    },
                }
            ]
        }
        as_json.write_text(json.dumps(data), encoding="utf-8")

        harvested = AntiSmashHarvester.harvest_domains(as_dir)
        assert len(harvested) == 2
        assert "LOCUS_1" in harvested
        assert "LOCUS_2" in harvested

        a_dom = harvested["LOCUS_1"][0]
        assert a_dom["domain_type"] == "A"
        assert a_dom["predicted_substrate"] == "Leu"
        assert a_dom["stachelhaus_code"] == "DAGFAGVIMK"
        assert a_dom["confidence"] == 1.0
        assert a_dom["tool"] == "antiSMASH_NRPSPredictor"

        at_dom = harvested["LOCUS_2"][0]
        assert at_dom["domain_type"] == "AT"
        assert at_dom["predicted_substrate"] == "Malonyl-CoA"
        assert at_dom["stachelhaus_code"] == "QYSPVVTQQAGHSLGRPFAFHAHV"
        assert at_dom["confidence"] == 1.0
        assert at_dom["tool"] == "antiSMASH_PKSPredictor"


class TestStachelhausNearestNeighbour:
    """Tests for the FunSuite Stachelhaus-code nearest-neighbour matcher and its reference table."""

    def test_bundled_reference_table_has_891_validated_records(self):
        records = load_stachelhaus_reference(STACHELHAUS_REFERENCE_TSV)
        assert len(records) == 891
        assert all(len(r) == 21 for r in records)
        assert StachelhausNearestNeighbour.get_instance().reference_count == 891

    def test_loader_rejects_truncated_or_malformed_rows(self, tmp_path: Path):
        header = "\t".join(f"c{i}" for i in range(19)) + "\tsubstrate\tstachelhaus_code\n"
        good = "\t".join(["x"] * 19) + "\tPhe\tDGWTGAILSK\n"
        truncated = tmp_path / "truncated.tsv"
        truncated.write_text(header + good + "PLSAVPILSESERQQ\n\n", encoding="utf-8")
        with pytest.raises(ValueError, match="line 3 has 1 fields; expected 21"):
            load_stachelhaus_reference(truncated)

        wrong_header = tmp_path / "wrong_header.tsv"
        wrong_header.write_text("substrate\tstachelhaus_code\nPhe\tDGWTGAILSK\n", encoding="utf-8")
        with pytest.raises(ValueError, match="2 header columns; expected 21"):
            load_stachelhaus_reference(wrong_header)

        with pytest.raises(ValueError, match="not found"):
            load_stachelhaus_reference(tmp_path / "missing.tsv")

        assert StachelhausNnRunner().is_available() is True

    def test_exact_code_match_and_no_code(self):
        matcher = StachelhausNearestNeighbour.get_instance()
        # DGWTGAILSK -> Phe is a row of the bundled table
        sub, sim, code, alts = matcher.predict_a_domain("DGWTGAILSK")
        assert (sub, sim, code) == ("Phe", 1.0, "DGWTGAILSK")
        assert alts == [{"substrate": "Phe", "confidence": 1.0}]

        for missing in (None, "", "N/A"):
            assert matcher.predict_a_domain(missing) == (None, None, "N/A", [])
        # No reference code of this length: nothing is guessed
        assert matcher.predict_a_domain("DGW") == (None, None, "DGW", [])

    def test_hamming_neighbour_is_a_similarity_not_a_consensus_override(self):
        matcher = StachelhausNearestNeighbour.get_instance()
        sub, sim, _, alts = matcher.predict_a_domain("DGWTGAILSA")  # one mismatch vs the Phe code
        assert sim == 0.9
        assert sub == alts[0]["substrate"]
        assert {"substrate": "Phe", "confidence": 0.9} in alts
        assert len(alts) <= 5


class TestSpecificityAttribution:
    """Each substrate value names exactly one producer; nothing is invented or co-credited."""

    @staticmethod
    def _domain(**overrides: Any) -> ADomainFeature:
        base: dict[str, Any] = {
            "domain_id": "LOCUS_1_A1",
            "locus_tag": "LOCUS_1",
            "domain_type": "A",
            "start": 100,
            "end": 1500,
            "strand": 1,
            "tool": STACHELHAUS_NN_TOOL,
        }
        base.update(overrides)
        return ADomainFeature(**base)

    def test_ensemble_keeps_antismash_call_with_its_own_confidence(self, mock_nrps_bgc):
        dom = self._domain(
            predicted_substrate="Leu",
            confidence=0.85,
            signature_code="DGWTGAILSK",
            tool="antiSMASH_NRPSPredictor",
            metadata={"consensus": "Leu"},
        )
        (out,) = StachelhausNnRunner().predict(mock_nrps_bgc, [dom], engine="ensemble")
        assert out.predicted_substrate == "Leu"
        assert out.confidence == 0.85  # not forced to 1.0
        assert out.tool == "antiSMASH_NRPSPredictor"  # no "antiSMASH+..." co-credit
        assert out.method is None

    def test_unassigned_a_domain_falls_back_to_stachelhaus_nn(self, mock_nrps_bgc):
        dom = self._domain(predicted_substrate="Unassigned", signature_code="DGWTGAILSK")
        (out,) = StachelhausNnRunner().predict(mock_nrps_bgc, [dom], engine="ensemble")
        assert (out.predicted_substrate, out.confidence) == ("Phe", 1.0)
        assert out.tool == STACHELHAUS_NN_TOOL
        assert out.method == STACHELHAUS_NN_METHOD == "funsuite-heuristic:stachelhaus-nn"

    def test_engine_maspr_uses_only_the_matcher(self, mock_nrps_bgc):
        dom = self._domain(
            predicted_substrate="Leu", confidence=0.85, signature_code="DGWTGAILSK",
            tool="antiSMASH_NRPSPredictor", metadata={"consensus": "Leu"},
        )
        (out,) = StachelhausNnRunner().predict(mock_nrps_bgc, [dom], engine="maspr")
        assert out.predicted_substrate == "Phe"
        assert out.tool == STACHELHAUS_NN_TOOL

    def test_domains_without_any_call_are_null_and_not_computed(self, mock_nrps_bgc):
        a_dom = self._domain()  # no code, no antiSMASH call
        at_dom = self._domain(domain_id="LOCUS_2_AT1", locus_tag="LOCUS_2", domain_type="AT")
        a_out, at_out = StachelhausNnRunner().predict(mock_nrps_bgc, [a_dom, at_dom])
        for out in (a_out, at_out):
            assert out.predicted_substrate is None
            assert out.confidence is None
            assert out.alternative_substrates == []
            assert out.method == METHOD_NOT_COMPUTED
        assert a_out.tool == STACHELHAUS_NN_TOOL
        assert at_out.tool == STACHELHAUS_NN_TOOL  # extractor name; no antiSMASH credit

    def test_engine_antismash_never_invokes_the_matcher(self, mock_nrps_bgc):
        dom = self._domain(predicted_substrate="Unassigned", signature_code="DGWTGAILSK")
        (out,) = StachelhausNnRunner().predict(mock_nrps_bgc, [dom], engine="antismash")
        assert out.predicted_substrate is None
        assert out.method == METHOD_NOT_COMPUTED

    def test_pfam_at_domain_is_not_credited_to_antismash(self, mock_mobilome):
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_PKS", scaffold="s", consensus_class="T1PKS", consensus_tier="High",
            max_start=1, max_end=3000, tool_predictions=[], mobilome=mock_mobilome,
            genes=[GeneFeature(locus_tag="PKS_1", start=1, end=3000, strand=1, is_core=True,
                               pfam=["PF00698"], domains=[])],
        )
        (dom,) = StachelhausNnRunner().extract_features(bgc)
        assert dom.domain_type == "AT"
        assert dom.tool == STACHELHAUS_NN_TOOL

    def test_engine_mode_flag_parsing(self):
        parser = build_parser()
        args = parser.parse_args([
            "structure",
            "results/sample",
            "--engine",
            "maspr",
            "--antismash-dir",
            "results/sample/antismash",
        ])
        assert args.engine == "maspr"
        assert args.antismash_dir == "results/sample/antismash"


class TestRaichuRunner:
    """Tests for RAIChU enzymatic synthesis and chemical structure prediction."""

    def test_substrate_mapping_amino_acids(self):
        runner = RaichuRunner()
        assert runner.map_substrate("ala") == "alanine"
        assert runner.map_substrate("Leu") == "leucine"
        assert runner.map_substrate("valine") == "valine"
        assert runner.map_substrate("3-ohleu") == "3-hydroxyleucine"
        assert runner.map_substrate("orn") == "ornithine"
        assert runner.map_substrate("pipecolic acid") == "pipecolic acid"
        assert runner.map_substrate("unknown_foo") == "alanine"

    def test_substrate_mapping_pks_extenders(self):
        runner = RaichuRunner()
        # Starters
        assert runner.map_substrate("acetyl", is_pks=True, is_starter=True) == "ACETYL_COA"
        assert runner.map_substrate("propionyl", is_pks=True, is_starter=True) == "PROPIONYL_COA"
        assert runner.map_substrate("isobutyryl", is_pks=True, is_starter=True) == "ISOBUTYRYL_COA"
        # Extenders
        assert runner.map_substrate("malonyl-coa", is_pks=True, is_starter=False) == "MALONYL_COA"
        assert runner.map_substrate("methylmalonyl-coa", is_pks=True, is_starter=False) == "METHYLMALONYL_COA"
        assert runner.map_substrate("ethylmalonyl-coa", is_pks=True, is_starter=False) == "ETHYLMALONYL_COA"

    def test_build_synthetic_cluster_nrps(self, mock_nrps_bgc: ConsolidatedBGC):
        runner = RaichuRunner()
        domains = [
            ADomainFeature(
                locus_tag="GENE_1",
                domain_id="d1",
                domain_type="A",
                start=100,
                end=500,
                strand=1,
                tool="test-fixture",
                predicted_substrate="Val",
            ),
            ADomainFeature(
                locus_tag="GENE_2",
                domain_id="d2",
                domain_type="A",
                start=600,
                end=1000,
                strand=1,
                tool="test-fixture",
                predicted_substrate="Leu",
            ),
        ]
        cluster = runner.build_synthetic_cluster(mock_nrps_bgc, domains)
        assert cluster is not None
        assert len(cluster.modules) == 2
        # First module has A and PCP
        mod1_types = [d.type for d in cluster.modules[0].domains]
        assert "A" in mod1_types
        assert "PCP" in mod1_types
        assert cluster.modules[0].substrate == "valine"

        # Second module has C, A, PCP, TE
        mod2_types = [d.type for d in cluster.modules[1].domains]
        assert "C" in mod2_types
        assert "A" in mod2_types
        assert "PCP" in mod2_types
        assert "TE" in mod2_types
        assert cluster.modules[1].substrate == "leucine"

    def test_build_synthetic_cluster_pks(self, mock_nrps_bgc: ConsolidatedBGC):
        runner = RaichuRunner()
        domains = [
            ADomainFeature(
                locus_tag="PKS_1",
                domain_id="at1",
                domain_type="AT",
                start=100,
                end=500,
                strand=1,
                tool="test-fixture",
                predicted_substrate="acetyl",
            ),
            ADomainFeature(
                locus_tag="PKS_1",
                domain_id="at2",
                domain_type="AT",
                start=600,
                end=1000,
                strand=1,
                tool="test-fixture",
                predicted_substrate="malonyl",
            ),
        ]
        cluster = runner.build_synthetic_cluster(mock_nrps_bgc, domains)
        assert cluster is not None
        assert len(cluster.modules) == 2
        assert cluster.modules[0].substrate == "ACETYL_COA"
        assert cluster.modules[1].substrate == "MALONYL_COA"
        assert any(d.type == "TE" for d in cluster.modules[1].domains)

    def test_nrps_structure_and_svg_prediction(self, mock_nrps_bgc: ConsolidatedBGC, tmp_path: Path):
        runner = RaichuRunner()
        domains = [
            ADomainFeature(
                locus_tag="GENE_1",
                domain_id="d1",
                domain_type="A",
                start=100,
                end=500,
                strand=1,
                tool="test-fixture",
                predicted_substrate="alanine",
            ),
            ADomainFeature(
                locus_tag="GENE_2",
                domain_id="d2",
                domain_type="A",
                start=600,
                end=1000,
                strand=1,
                tool="test-fixture",
                predicted_substrate="alanine",
            ),
        ]
        svg_dir = tmp_path / "raichu_svgs"
        res = runner.predict_structure(mock_nrps_bgc, domains, output_svg_dir=svg_dir)

        # Assert SMILES output
        assert res["smiles"] is not None
        assert isinstance(res["smiles"], str)
        assert len(res["smiles"]) > 0

        # Assert SVG output
        assert res["pathway_svg"] is not None
        assert Path(res["pathway_svg"]).is_file()
        pathway_content = Path(res["pathway_svg"]).read_text(encoding="utf-8")
        assert "<svg" in pathway_content

        assert res["product_svg"] is not None
        assert Path(res["product_svg"]).is_file()
        product_content = Path(res["product_svg"]).read_text(encoding="utf-8")
        assert "<svg" in product_content

    def test_step2_ensemble_orchestrator_with_raichu(self, mock_nrps_bgc: ConsolidatedBGC, tmp_path: Path):
        predictor = Step2StructurePredictor()
        svg_dir = tmp_path / "svgs"
        pred = predictor.predict_bgc(mock_nrps_bgc, output_svg_dir=svg_dir)

        assert pred.tractability_tier == "Tier A"
        assert pred.predicted_structure_smiles is not None
        assert pred.raichu_pathway_svg is not None
        assert Path(pred.raichu_pathway_svg).is_file()

    def test_skip_raichu_flag(self, mock_nrps_bgc: ConsolidatedBGC, tmp_path: Path):
        predictor = Step2StructurePredictor()
        svg_dir = tmp_path / "svgs_skipped"
        pred = predictor.predict_bgc(mock_nrps_bgc, output_svg_dir=svg_dir, skip_raichu=True)

        assert pred.tractability_tier == "Tier A"
        assert pred.predicted_structure_smiles is None
        assert pred.raichu_pathway_svg is None
        assert not svg_dir.exists()

    def test_cli_flags_raichu(self):
        parser = build_parser()
        args = parser.parse_args([
            "structure",
            "results/sample",
            "--engine",
            "raichu",
            "--skip-raichu",
            "--svg-dir",
            "custom/svg/dir",
        ])
        assert args.engine == "raichu"
        assert args.skip_raichu is True
        assert args.svg_dir == "custom/svg/dir"

