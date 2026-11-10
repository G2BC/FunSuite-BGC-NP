"""Unit and integration test suite for Chemical Structure.

Validates the biological routing logic of the Tractability Gate, the Strategy
Pattern plugin architecture (BaseTierATool), and A/AT-domain specificity
extraction and mapping (antiSMASH harvest + Stachelhaus-NN matcher).
"""

from __future__ import annotations

import importlib.util
import json
import logging
import os
import random
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from routing_testkit import (
    A_ASSEMBLE,
    B_CLASS,
    B_HOMOLOGY,
    core,
    nrps_line,
    nrps_like,
    simulate_routes,
    with_evidence,
)
from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.models import (
    METHOD_NOT_COMPUTED,
    ADomainFeature,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    GeneFeature,
    MobilomeContext,
    PredictorCall,
    ChemicalStructureReport,
    TierAStructurePrediction,
    ToolEvidence,
)
from funsuite_bgc_np import maspr_driver
from funsuite_bgc_np.maspr import (
    MASPR_TOOL,
    PROTOCOL_VERSION,
    MasprDriver,
    MasprQuery,
    query_payload,
    read_answers,
)
from funsuite_bgc_np.chemical_structure import (
    DEFAULT_DOMAIN_SOURCE,
    RAICHU_NRPS_UNKNOWN,
    RAICHU_PINNED_VERSION,
    RAICHU_PKS_WILDCARD,
    STACHELHAUS_NN_DIR_VAR,
    STACHELHAUS_NN_METHOD,
    STACHELHAUS_NN_TOOL,
    STACHELHAUS_REFERENCE_COMMIT,
    STACHELHAUS_REFERENCE_RECORDS,
    STACHELHAUS_REFERENCE_SHA256,
    STACHELHAUS_REFERENCE_URL,
    STACHELHAUS_TIE_RULE,
    SUBSTRATE_SOURCE_DOMAIN_CALL,
    SUBSTRATE_SOURCE_NONE,
    SUBSTRATE_SOURCE_REGION_GBK,
    SUBSTRATE_SOURCE_UNMAPPED,
    AntiSmashHarvester,
    BaseTierATool,
    MasprRunner,
    RaichuRunner,
    StachelhausNearestNeighbour,
    StachelhausNnRunner,
    ChemicalStructurePredictor,
    TractabilityGate,
    antismash_region_lookup,
    antismash_region_span,
    file_sha256,
    load_stachelhaus_reference,
    locate_antismash_region,
    order_domain_dicts,
    order_domain_features,
    predict_sample_with_maspr,
    stachelhaus_reference_problem,
    stachelhaus_reference_tsv,
)

# RAIChU is installed only in the funsuite-raichu env (workflow/envs/raichu.yaml, T05), never in
# the root env of the unit tier: a test that runs it is an integration test (tests/conftest.py).
needs_raichu = pytest.mark.skipif(
    importlib.util.find_spec("raichu") is None,
    reason="RAIChU is installed only in the funsuite-raichu env (workflow/envs/raichu.yaml)",
)

ANTISMASH_FIXTURE_DIR = Path(__file__).parent / "fixtures" / "antismash"

# ==============================================================================
# FIXTURES: MOCK BGC CONSTRUCTORS
# ==============================================================================


@pytest.fixture
def real_routing() -> None:
    """Opt out of ``routes_by_class`` below: the test runs the real router on the evidence it hands over."""


@pytest.fixture(autouse=True)
def routes_by_class(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """T233: the structure route decides which engines run, and the synthetic BGCs of this file have no antiSMASH or FunBGCeX
    file to read evidence from. Their route is simulated from their class (``routing_testkit.route_by_class``: an NRPS is
    ``A_ASSEMBLE``, a terpene ``B_CLASS``, a hybrid PKS-NRPS ``B_HOMOLOGY``, a RiPP ``A_PARTIAL``); what the router makes of
    real evidence is tested in ``test_structure_routing.py`` and ``test_chemical_structure_iterative_pks.py``. A test that wants the real
    router asks for the ``real_routing`` fixture."""
    if "real_routing" not in request.fixturenames:
        simulate_routes(monkeypatch)


@pytest.fixture
def mock_mobilome() -> MobilomeContext:
    """Fixture providing a standard unlinked mobilome context."""
    return MobilomeContext()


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


class TestTheRouteDrivesTheEngines:
    """T233: the structure route replaces the Tractability Gate: it decides which engines run, and ``tractability_tier`` and
    ``status`` are derived from the locus route."""

    @pytest.mark.integration
    @needs_raichu
    def test_nrps_assembles(self, mock_nrps_bgc: ConsolidatedBGC, tmp_path: Path) -> None:
        """A collinear NRPS (route A_ASSEMBLE) goes through the A-domain predictors and RAIChU."""
        calls = tmp_path / "calls.tsv"
        calls.write_text("domain_id\tsubstrate\tconfidence\nNRPS_GENE_1_A1\tLeu\t0.99\nNRPS_GENE_2_A1\tIle\t0.96\n", encoding="utf-8")
        predictor = ChemicalStructurePredictor()
        pred = predictor.predict_bgc(mock_nrps_bgc, maspr_file=calls)

        assert pred.bgc_id == "BGC_001_scaffold_1"
        assert pred.structure_route == A_ASSEMBLE
        assert pred.tractability_tier == "Tier A"
        assert pred.status == TractabilityGate.STATUS_ELIGIBLE == "Eligible - Processed"
        assert len(pred.a_domains) == 2
        assert mock_nrps_bgc.structure_prediction is not None
        assert mock_nrps_bgc.structure_prediction.tractability_tier == "Tier A"

    def test_terpene_bypasses_the_engines(self, mock_terpene_bgc: ConsolidatedBGC) -> None:
        """A terpene synthase (route B_CLASS) runs no engine."""
        predictor = ChemicalStructurePredictor()
        pred = predictor.predict_bgc(mock_terpene_bgc)

        assert pred.bgc_id == "BGC_002_scaffold_1"
        assert pred.structure_route == B_CLASS
        assert pred.tractability_tier == "Bypassed"
        assert pred.status == TractabilityGate.STATUS_BYPASSED == "Bypassed - Non-tractable assembly line"
        assert len(pred.a_domains) == 0
        assert len(pred.predicted_monomer_sequence) == 0
        assert pred.structure_source == "none"
        assert mock_terpene_bgc.structure_prediction is not None
        assert mock_terpene_bgc.structure_prediction.status == "Bypassed - Non-tractable assembly line"

    def test_hybrid_pks_nrps_has_no_assembled_structure(self, mock_hybrid_bgc: ConsolidatedBGC) -> None:
        """A fused PKS-NRPS (route B_HOMOLOGY, decision D5) is bypassed: T204 had left it Tier A until the user decided."""
        pred = ChemicalStructurePredictor().predict_bgc(mock_hybrid_bgc)
        assert (pred.structure_route, pred.tractability_tier) == (B_HOMOLOGY, "Bypassed")
        assert pred.a_domains == [] and pred.predicted_monomer_sequence == [] and pred.predicted_structure_smiles is None

    @pytest.mark.parametrize(
        "route,tier",
        [
            ("A_ASSEMBLE", "Tier A"),
            ("A_PARTIAL", "Tier A"),
            ("B_HOMOLOGY", "Bypassed"),
            ("B_CLASS", "Bypassed"),
            ("REVIEW", "Bypassed"),
            ("SKIP", "Bypassed"),
            (None, "Bypassed"),
        ],
    )
    def test_the_alias_is_derived_from_the_locus_route(self, route: str | None, tier: str) -> None:
        """``tractability_tier`` is Tier A for an assembled or partial locus and Bypassed for the rest, derived in one place."""
        from funsuite_bgc_np.structure_routing import tractability_tier_for

        assert tractability_tier_for(route) == tier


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

    @pytest.mark.integration
    @needs_raichu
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

        predictor = ChemicalStructurePredictor(tools=[runner])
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

    @pytest.mark.integration
    @needs_raichu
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

        predictor = ChemicalStructurePredictor()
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

    @pytest.mark.integration
    @needs_raichu
    def test_plugin_registration(self, mock_nrps_bgc: ConsolidatedBGC) -> None:
        """Verify dynamic tool registration and collaborative pipeline execution."""
        predictor = ChemicalStructurePredictor()
        # Only the specificity runners are plug-ins; RAIChU calls no substrate.
        assert len(predictor.registered_tools) == 1

        mock_tool = self.MockRaichuTailoringRunner()
        predictor.register_tool(mock_tool)
        assert len(predictor.registered_tools) == 2

        pred = predictor.predict_bgc(mock_nrps_bgc)
        assert STACHELHAUS_NN_TOOL in pred.metadata["tools_executed"]
        assert "RAIChU" in pred.metadata["tools_executed"]
        assert all(d.metadata.get("raichu_tailored") is True for d in pred.a_domains)


class TestFullSampleProcessing:
    """End-to-end integration test processing a multi-BGC consolidated sample report."""

    @pytest.mark.integration
    @needs_raichu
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

        out_file = tmp_path / "chemical_structure.json"
        maspr_file = tmp_path / "maspr.tsv"
        maspr_file.write_text(
            "domain_id\tsubstrate\tconfidence\n"
            "NRPS_GENE_1_A1\tLeu\t0.99\n"
            "NRPS_GENE_2_A1\tIle\t0.96\n"
            "HYB_GENE_1_A1\tGly\t0.91\n",
            encoding="utf-8",
        )

        predictor = ChemicalStructurePredictor()
        report: ChemicalStructureReport = predictor.process_sample(
            input_path=in_file,
            output_path=out_file,
            maspr_file=maspr_file,
        )

        # 2. Verify summary counts and routing
        assert report.sample_id == "GCA_TEST_001.1"
        assert report.total_bgcs == 3
        assert report.tier_a_eligible_count == 1  # the NRPS (A_ASSEMBLE)
        assert report.tier_a_bypassed_count == 2  # the terpene (B_CLASS) and, since T233, the hybrid (B_HOMOLOGY)
        assert len(report.predictions) == 3

        # NRPS assertions
        nrps_pred = next(
            p for p in report.predictions if p.bgc_id == "BGC_001_scaffold_1"
        )
        assert nrps_pred.tractability_tier == "Tier A" and nrps_pred.structure_route == A_ASSEMBLE
        assert nrps_pred.predicted_monomer_sequence == ["Leu", "Ile"]

        # Terpene assertions
        terp_pred = next(
            p for p in report.predictions if p.bgc_id == "BGC_002_scaffold_1"
        )
        assert terp_pred.tractability_tier == "Bypassed"
        assert terp_pred.status == "Bypassed - Non-tractable assembly line"
        assert terp_pred.predicted_monomer_sequence == []

        # Hybrid assertions: a fused PKS-NRPS has no assembled structure (B_HOMOLOGY): no domain, no monomer, no SMILES
        hyb_pred = next(
            p for p in report.predictions if p.bgc_id == "BGC_003_scaffold_1"
        )
        assert (hyb_pred.tractability_tier, hyb_pred.structure_route) == ("Bypassed", B_HOMOLOGY)
        assert hyb_pred.a_domains == [] and hyb_pred.predicted_monomer_sequence == []

        # 3. Verify output JSON and TSV files were serialized
        assert out_file.is_file()
        with open(out_file, "r", encoding="utf-8") as f:
            saved_data = json.load(f)
        assert saved_data["tier_a_eligible_count"] == 1
        assert saved_data["tier_a_bypassed_count"] == 2
        assert "specificity_tsv" in saved_data["metadata"]
        assert saved_data["specificity_tsv_path"].endswith("stachelhaus_nn_predictions.tsv")

        tsv_file = tmp_path / "stachelhaus_nn_predictions.tsv"
        assert tsv_file.is_file()
        tsv_lines = tsv_file.read_text(encoding="utf-8").strip().splitlines()
        assert tsv_lines[0].startswith("bgc_id\tlocus_tag\tdomain_id")
        assert tsv_lines[0].endswith("\ttool\tmethod\tstachelhaus_ties")
        # Header + the 2 domains of the NRPS; the bypassed hybrid contributes none
        assert len(tsv_lines) == 3
        assert "Leu" in tsv_lines[1]
        assert "Ile" in tsv_lines[2]
        assert "MASPR" not in tsv_file.read_text(encoding="utf-8")

    def test_process_sample_writes_the_structure_routes_beside_the_report_and_only_there(
        self,
        tmp_path: Path,
        mock_nrps_bgc: ConsolidatedBGC,
        mock_terpene_bgc: ConsolidatedBGC,
        mock_hybrid_bgc: ConsolidatedBGC,
    ) -> None:
        """T235: `structure_routes.tsv` is written with the other Chemical Structure outputs, beside `chemical_structure.json` (whatever
        `--output-tsv` says about the other table), has one `locus` row per BGC and the route of the JSON, names itself in the
        report's metadata, and is the same bytes when the run is repeated."""
        sample_report = ConsolidatedSampleReport(
            sample_id="GCA_T235.1", created_at="2026-10-09T00:00:00Z", bgcs=[mock_nrps_bgc, mock_terpene_bgc, mock_hybrid_bgc]
        )
        in_file = tmp_path / "fungi_bgc_consolidated.json"
        in_file.write_text(sample_report.model_dump_json(), encoding="utf-8")
        out_file = tmp_path / "chemical_structure" / "chemical_structure.json"
        elsewhere = tmp_path / "elsewhere" / "table.tsv"

        def run() -> ChemicalStructureReport:
            with patch.object(StachelhausNnRunner, "predict", lambda self, bgc, domains, **kw: domains):
                return ChemicalStructurePredictor().process_sample(
                    input_path=in_file, output_path=out_file, output_tsv_path=elsewhere, skip_raichu=True, skip_bgc_map=True
                )

        report = run()
        routes_tsv = out_file.parent / "structure_routes.tsv"
        assert routes_tsv.is_file() and not (elsewhere.parent / "structure_routes.tsv").exists()
        assert elsewhere.is_file()  # the other table went where it was told
        assert report.metadata["routes_tsv"] == str(routes_tsv)
        table = [line.split("\t") for line in routes_tsv.read_text(encoding="utf-8").splitlines()]
        assert table[0][:5] == ["bgc_id", "scope", "locus_tag", "canonical_class", "structure_route"]
        loci = {row[0]: row for row in table[1:] if row[1] == "locus"}
        assert set(loci) == {p.bgc_id for p in report.predictions}
        saved = json.loads(out_file.read_text(encoding="utf-8"))
        assert {p["bgc_id"]: p["structure_route"] for p in saved["predictions"]} == {b: row[4] for b, row in loci.items()}
        assert {row[4] for row in loci.values()} == {A_ASSEMBLE, B_CLASS, B_HOMOLOGY}
        first = routes_tsv.read_bytes()
        run()
        assert routes_tsv.read_bytes() == first  # a rerun of the same report is the same file

        # no report path, no table: the library call that writes nothing still writes nothing
        with patch.object(StachelhausNnRunner, "predict", lambda self, bgc, domains, **kw: domains):
            bare = ChemicalStructurePredictor().process_sample(input_path=in_file, skip_raichu=True, skip_bgc_map=True)
        assert bare.metadata["routes_tsv"] is None

    def test_bgc_map_scores_the_whole_sample_in_one_driver_run(
        self,
        tmp_path: Path,
        mock_nrps_bgc: ConsolidatedBGC,
        mock_terpene_bgc: ConsolidatedBGC,
    ) -> None:
        """T85: BGC-MAP runs once per sample in funsuite-bgc-mac-map, not once per BGC, and each
        score reaches the Chemical Structure report and the augmented consolidated database."""
        # T233: a hybrid PKS-NRPS is bypassed now, so the second assembled BGC is a second NRPS
        second_nrps = mock_nrps_bgc.model_copy(update={"consolidated_id": "BGC_003_scaffold_1"})
        sample_report = ConsolidatedSampleReport(
            sample_id="GCA_T85.1",
            created_at="2026-09-28T00:00:00Z",
            bgcs=[mock_nrps_bgc, mock_terpene_bgc, second_nrps],
        )
        in_file = tmp_path / "fungi_bgc_consolidated.json"
        in_file.write_text(sample_report.model_dump_json(), encoding="utf-8")
        out_file = tmp_path / "chemical_structure" / "chemical_structure.json"
        region = tmp_path / "region001.gbk"
        region.write_text("LOCUS x\n", encoding="utf-8")
        smiles = {"BGC_001_scaffold_1": "CC(C)CC(N)C(=O)O", "BGC_003_scaffold_1": "NCC(=O)O"}
        calls: list[dict[str, Any]] = []

        def fake_structure(self: Any, bgc: ConsolidatedBGC, domains: Any, **kwargs: Any) -> dict:
            return {"smiles": smiles[bgc.consolidated_id], "details": {}}

        def fake_batch(map_jobs: Any = None, **kwargs: Any) -> dict[str, Any]:
            calls.append(dict(map_jobs))
            scores = {"CC(C)CC(N)C(=O)O": 0.61, "NCC(=O)O": 0.12}
            return {
                "mac": {},
                "map": {
                    key: {"result": [{"match_score": scores[s[0]], "warnings": [], "method": "upstream:bgc-map@zenodo-20688675"}]}
                    for key, (_gbk, s) in map_jobs.items()
                },
            }

        ready = {"ready": True, "errors": [], "packages": {}, "assets": {}}
        with (
            patch.object(StachelhausNnRunner, "predict", lambda self, bgc, domains, **kw: domains),
            patch.object(RaichuRunner, "predict_structure", fake_structure),
            patch.object(ChemicalStructurePredictor, "_find_bgc_genbank", staticmethod(lambda bgc, **kw: region)),
            patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=ready),
            patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", side_effect=fake_batch),
        ):
            report = ChemicalStructurePredictor().process_sample(input_path=in_file, output_path=out_file)

        assert len(calls) == 1  # one driver run for the sample
        assert sorted(s for _gbk, (s,) in calls[0].values()) == sorted(smiles.values())
        scored = {p.bgc_id: p for p in report.predictions}
        assert scored["BGC_001_scaffold_1"].bgc_map_match_score == 0.61
        assert scored["BGC_003_scaffold_1"].bgc_map_match_score == 0.12
        assert scored["BGC_002_scaffold_1"].bgc_map_match_score is None  # bypassed terpene
        assert scored["BGC_001_scaffold_1"].metadata["bgc_map_method"] == "upstream:bgc-map@zenodo-20688675"
        assert report.metadata["bgc_map_scored"] == 2 and report.metadata["bgc_map_warnings"] == []
        saved = json.loads(out_file.read_text(encoding="utf-8"))
        assert {p["bgc_id"]: p["bgc_map_match_score"] for p in saved["predictions"]} == {
            "BGC_001_scaffold_1": 0.61, "BGC_002_scaffold_1": None, "BGC_003_scaffold_1": 0.12
        }
        augmented = json.loads(
            (out_file.parent / "fungi_bgc_consolidated_with_structures.json").read_text(encoding="utf-8")
        )
        nrps = next(b for b in augmented["bgcs"] if b["consolidated_id"] == "BGC_001_scaffold_1")
        assert nrps["structure_prediction"]["bgc_map_match_score"] == 0.61
        assert nrps["structure_prediction"]["metadata"]["bgc_map_match_score"] == 0.61


class TestChemicalStructureCliIntegration:
    """Test CLI parsing and execution of funsuite chemical-structure."""

    def test_cli_structure_parser_positional(self):
        parser = build_parser()
        args = parser.parse_args(["chemical-structure", "results/GCA_014839625.1"])
        assert args.command == "chemical-structure"
        assert args.sample_dir_or_json == "results/GCA_014839625.1"
        assert args.tools == "maspr,raichu"

    def test_cli_structure_parser_flags(self):
        parser = build_parser()
        args = parser.parse_args(
            [
                "chemical-structure",
                "-i",
                "results/sample/consolidated/fungi_bgc_consolidated.json",
                "-o",
                "results/sample/chemical_structure/custom.json",
                "--maspr-output",
                "path/to/maspr.tsv",
                "--tools",
                "maspr",
            ]
        )
        assert args.command == "chemical-structure"
        assert (
            args.input_path == "results/sample/consolidated/fungi_bgc_consolidated.json"
        )
        assert args.output_path == "results/sample/chemical_structure/custom.json"
        assert args.maspr_output == "path/to/maspr.tsv"

    def test_the_old_command_names_are_gone(self, capsys):
        """Decision 30 (T251): `structure` and its aliases `predict-structure` and `step2` are removed, with no alias
        and no message of their own: argparse refuses each as an invalid choice and nothing runs. So are `mine`
        (alias `step1`) and the deprecated `annotate`."""
        parser = build_parser()
        for old in ("structure", "predict-structure", "step2", "mine", "step1", "annotate"):
            with pytest.raises(SystemExit) as stop:
                parser.parse_args([old, "results/sample"])
            assert stop.value.code == 2
            assert f"invalid choice: '{old}'" in capsys.readouterr().err

    @pytest.mark.integration
    @needs_raichu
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
                "chemical-structure",
                str(sample_dir),
                "--log-dir",
                str(tmp_path / "logs"),
            ],
        )
        # Pre-flight is host-dependent (BGC-MAP weights); it has its own tests.
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *a, **k: None)
        exit_code = main()
        assert exit_code == 0

        pred_file = sample_dir / "chemical_structure" / "chemical_structure.json"
        assert pred_file.is_file()
        with open(pred_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        assert data["total_bgcs"] == 2
        assert data["tier_a_eligible_count"] == 1
        assert data["tier_a_bypassed_count"] == 1

        tsv_file = sample_dir / "chemical_structure" / "stachelhaus_nn_predictions.tsv"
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


@pytest.mark.heuristic  # funsuite-heuristic:stachelhaus-nn (T13)
class TestStachelhausNearestNeighbour:
    """Tests for the FunSuite Stachelhaus-code nearest-neighbour matcher and its reference table."""

    def test_matcher_reads_the_table_setup_installed(self, tmp_path: Path, monkeypatch, stachelhaus_table):
        """The table lives where `funsuite setup` put it (FUNSUITE_STACHELHAUS_NN_DIR here), not in the package."""
        records = load_stachelhaus_reference()  # the synthetic table of tests/conftest.py
        assert (records[0]["stachelhaus_code"], records[0]["substrate"]) == ("DGWTGAILSK", "Phe")
        assert all(len(r) == 21 for r in records)
        matcher = StachelhausNearestNeighbour.get_instance()
        assert matcher.reference_path == stachelhaus_reference_tsv()
        assert matcher.reference_count == len(records) == 3

        # Another installation directory is read again, not served from the first one.
        (tmp_path / "adomain_context_training_data.tsv").write_text(
            stachelhaus_table(rows=[("DAWTIAAVCK", "Leu")]), encoding="utf-8"
        )
        monkeypatch.setenv(STACHELHAUS_NN_DIR_VAR, str(tmp_path))
        assert StachelhausNearestNeighbour.get_instance().reference_count == 1
        assert StachelhausNearestNeighbour.get_instance().predict_a_domain("DGWTGAILSK")[0] == "Leu"

        monkeypatch.setenv(STACHELHAUS_NN_DIR_VAR, str(tmp_path / "not-installed"))
        with pytest.raises(ValueError, match="not found.*funsuite setup --tools stachelhaus_nn"):
            StachelhausNearestNeighbour.get_instance()
        assert StachelhausNnRunner().is_available() is False

    @pytest.mark.integration
    def test_installed_table_is_the_complete_published_one(self, host_stachelhaus_table: Path):
        """The table `funsuite setup` downloaded is MASPR's complete one: 2293 records, pinned sha256 (T72)."""
        table = host_stachelhaus_table
        assert table == stachelhaus_reference_tsv()
        assert file_sha256(table) == STACHELHAUS_REFERENCE_SHA256
        assert stachelhaus_reference_problem() is None
        records = load_stachelhaus_reference(table)
        assert len(records) == STACHELHAUS_REFERENCE_RECORDS == 2293
        assert all(len(r) == 21 for r in records)
        matcher = StachelhausNearestNeighbour(table)
        assert matcher.reference_count == 2293
        assert matcher.predict_a_domain("DGWTGAILSK")[:3] == ("Phe", 1.0, "DGWTGAILSK")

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
        # DGWTGAILSK -> Phe is a row of the synthetic table (tests/conftest.py)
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
        assert sub == alts[0]["substrate"] == "Phe"
        assert alts[0] == {"substrate": "Phe", "confidence": 0.9}
        assert [a["substrate"] for a in alts] == ["Phe", "Leu", "Val"]  # every substrate, ranked
        assert len(alts) <= 5


@pytest.mark.heuristic  # funsuite-heuristic:stachelhaus-nn (T110)
class TestStachelhausTies:
    """Ties between substrates are reported, never broken silently (T110); the call itself is unchanged."""

    @staticmethod
    def _matcher(tmp_path: Path, stachelhaus_table, rows) -> StachelhausNearestNeighbour:
        table = tmp_path / "adomain_context_training_data.tsv"
        table.write_text(stachelhaus_table(rows=rows), encoding="utf-8")
        return StachelhausNearestNeighbour(table)

    def test_an_exact_code_of_several_substrates_lists_each_and_calls_the_first_row(self, tmp_path, stachelhaus_table):
        rows = [("DGWTGAILSK", "Phe"), ("DAWTIAAVCK", "Leu"), ("DGWTGAILSK", "Tyr"), ("DGWTGAILSK", "Phe")]
        match = self._matcher(tmp_path, stachelhaus_table, rows).match_a_domain("DGWTGAILSK")
        assert (match.substrate, match.similarity, match.code) == ("Phe", 1.0, "DGWTGAILSK")
        assert match.ties == ["Phe", "Tyr"]  # each substrate once, in table order
        assert match.alternatives == [{"substrate": "Phe", "confidence": 1.0}]  # the pre-T110 list

        # The call follows the table's row order: the same rows the other way round call Tyr.
        match = self._matcher(tmp_path, stachelhaus_table, rows[::-1]).match_a_domain("DGWTGAILSK")
        assert (match.substrate, match.ties) == ("Phe", ["Phe", "Tyr"])
        match = self._matcher(tmp_path, stachelhaus_table, [rows[2], rows[0], rows[1]]).match_a_domain("DGWTGAILSK")
        assert (match.substrate, match.ties) == ("Tyr", ["Tyr", "Phe"])

    def test_neighbours_tied_at_the_best_similarity_are_listed_and_the_first_in_the_table_is_called(
        self, tmp_path, stachelhaus_table
    ):
        rows = [("DGWTGAILSK", "Phe"), ("DGWTGAILSA", "Tyr"), ("DAWTIAAVCK", "Leu")]
        query = "DGWTGAILSQ"  # one mismatch against both the Phe and the Tyr code
        match = self._matcher(tmp_path, stachelhaus_table, rows).match_a_domain(query)
        assert (match.substrate, match.similarity) == ("Phe", 0.9)
        assert match.ties == ["Phe", "Tyr"]
        assert [(a["substrate"], a["confidence"]) for a in match.alternatives[:2]] == [("Phe", 0.9), ("Tyr", 0.9)]
        assert match.alternatives[2]["substrate"] == "Leu"

        match = self._matcher(tmp_path, stachelhaus_table, [rows[1], rows[0], rows[2]]).match_a_domain(query)
        assert (match.substrate, match.ties) == ("Tyr", ["Tyr", "Phe"])

    def test_a_tie_is_decided_by_the_substrates_first_row_not_by_its_best_row(self, tmp_path, stachelhaus_table):
        """The rule the matcher always had and T110 kept: Tyr's first row (a far one) precedes Phe's."""
        rows = [("AAAAAAAAAA", "Tyr"), ("DGWTGAILSK", "Phe"), ("DGWTGAILSA", "Tyr")]
        match = self._matcher(tmp_path, stachelhaus_table, rows).match_a_domain("DGWTGAILSQ")
        assert (match.substrate, match.similarity, match.ties) == ("Tyr", 0.9, ["Tyr", "Phe"])

    def test_a_tie_wider_than_the_alternative_list_is_listed_whole(self, tmp_path, stachelhaus_table):
        # Seven substrates, each one mismatch away from the query at a different position.
        rows = [("A" * i + "B" + "A" * (9 - i), f"Sub{i}") for i in range(7)]
        match = self._matcher(tmp_path, stachelhaus_table, rows).match_a_domain("A" * 10)
        assert match.similarity == 0.9
        assert match.ties == [f"Sub{i}" for i in range(7)]
        assert [a["substrate"] for a in match.alternatives] == match.ties[:5]  # alternatives stay top five
        assert match.substrate == "Sub0"

    def test_a_unique_best_substrate_has_no_ties(self, tmp_path, stachelhaus_table):
        matcher = StachelhausNearestNeighbour.get_instance()  # the synthetic Phe / Leu / Val table
        exact = matcher.match_a_domain("DGWTGAILSK")
        near = matcher.match_a_domain("DGWTGAILSA")
        assert (exact.substrate, exact.ties, near.substrate, near.ties) == ("Phe", [], "Phe", [])
        # No call, no tie.
        for code in (None, "N/A", "DGW"):
            assert matcher.match_a_domain(code).ties == []
            assert matcher.match_a_domain(code).substrate is None
        # Two rows of one substrate are not a tie.
        rows = [("DGWTGAILSK", "Phe"), ("DGWTGAILSA", "Phe")]
        assert self._matcher(tmp_path, stachelhaus_table, rows).match_a_domain("DGWTGAILSQ").ties == []

    def test_predict_a_domain_keeps_its_four_values(self, tmp_path, stachelhaus_table):
        rows = [("DGWTGAILSK", "Phe"), ("DGWTGAILSK", "Tyr")]
        matcher = self._matcher(tmp_path, stachelhaus_table, rows)
        assert matcher.predict_a_domain("DGWTGAILSK") == ("Phe", 1.0, "DGWTGAILSK", [{"substrate": "Phe", "confidence": 1.0}])

    @staticmethod
    def _domain(domain_id: str, code: str | None, **overrides: Any) -> ADomainFeature:
        base: dict[str, Any] = {
            "domain_id": domain_id, "locus_tag": domain_id.split("_")[0], "domain_type": "A", "start": 100,
            "end": 1500, "strand": 1, "tool": STACHELHAUS_NN_TOOL, "signature_code": code,
            "predicted_substrate": "Unassigned",
        }
        return ADomainFeature(**(base | overrides))

    def test_the_runner_records_ties_only_on_the_calls_the_matcher_made(
        self, tmp_path, monkeypatch, stachelhaus_table, mock_nrps_bgc
    ):
        rows = [("DGWTGAILSK", "Phe"), ("DGWTGAILSK", "Tyr"), ("DAWTIAAVCK", "Leu")]
        (tmp_path / "adomain_context_training_data.tsv").write_text(stachelhaus_table(rows=rows), encoding="utf-8")
        monkeypatch.setenv(STACHELHAUS_NN_DIR_VAR, str(tmp_path))
        domains = [
            self._domain("TIED_A1", "DGWTGAILSK"),
            self._domain("UNIQUE_A1", "DAWTIAAVCK"),
            # antiSMASH's own call wins; a stale key on the incoming record is not carried into it
            self._domain(
                "SMASH_A1", "DGWTGAILSK", tool="antiSMASH_NRPSPredictor",
                metadata={"consensus": "Val", "stachelhaus_ties": ["stale"]},
            ),
            self._domain("NOCODE_A1", None),  # the matcher was asked and has nothing to call
            self._domain("NOLEN_A1", "DGW"),  # no reference code of this length
        ]
        tied, unique, smash, nocode, nolen = StachelhausNnRunner().predict(mock_nrps_bgc, domains)

        assert (tied.predicted_substrate, tied.method, tied.metadata["stachelhaus_ties"]) == (
            "Phe", STACHELHAUS_NN_METHOD, ["Phe", "Tyr"],
        )
        assert (unique.predicted_substrate, unique.metadata["stachelhaus_ties"]) == ("Leu", [])
        assert smash.predicted_substrate == "Val" and "stachelhaus_ties" not in smash.metadata
        for uncalled in (nocode, nolen):
            assert uncalled.method == METHOD_NOT_COMPUTED
            assert "stachelhaus_ties" not in uncalled.metadata

        # No other engine's domains carry the key either.
        for engine in ("antismash", "maspr"):
            out = StachelhausNnRunner().predict(mock_nrps_bgc, [domains[0]], engine=engine)
            assert "stachelhaus_ties" not in out[0].metadata

    def _process(self, tmp_path: Path, monkeypatch, stachelhaus_table, mock_nrps_bgc, engine: str, rows):
        """Run ``process_sample`` on the mock NRPS BGC whose two A domains antiSMASH left unassigned."""
        table_dir = tmp_path / "table"
        table_dir.mkdir(parents=True)
        table = table_dir / "adomain_context_training_data.tsv"
        table.write_text(stachelhaus_table(rows=rows), encoding="utf-8")
        monkeypatch.setenv(STACHELHAUS_NN_DIR_VAR, str(table_dir))
        # The synthetic table stands in for the download: pin its checksum, as setup does for the real one.
        monkeypatch.setattr("funsuite_bgc_np.chemical_structure.STACHELHAUS_REFERENCE_SHA256", file_sha256(table))
        assert stachelhaus_reference_problem() is None  # the pre-flight accepts exactly this file

        harvested = {
            f"NRPS_GENE_{n}": [{
                "domain_id": f"NRPS_GENE_{n}_A1", "locus_tag": f"NRPS_GENE_{n}", "domain_type": "A", "start": 1200,
                "end": 2500, "strand": 1, "predicted_substrate": "Unassigned", "stachelhaus_code": code,
                "tool": "antiSMASH_NRPSPredictor",
            }]
            for n, code in ((1, "DGWTGAILSK"), (2, "DAWTIAAVCK"))
        }
        sample = ConsolidatedSampleReport(sample_id="S_TIES", created_at="2026-09-30T00:00:00Z", bgcs=[mock_nrps_bgc])
        in_file = tmp_path / "fungi_bgc_consolidated.json"
        in_file.write_text(sample.model_dump_json(), encoding="utf-8")
        out_file = tmp_path / "chemical_structure" / "chemical_structure.json"
        with patch.object(AntiSmashHarvester, "harvest_domains", return_value=harvested):
            report = ChemicalStructurePredictor().process_sample(
                input_path=in_file, output_path=out_file, engine=engine, skip_raichu=True, skip_bgc_map=True
            )
        return report, out_file, table

    def test_the_report_names_the_reference_table_and_counts_the_ties(
        self, tmp_path, monkeypatch, stachelhaus_table, mock_nrps_bgc
    ):
        rows = [("DGWTGAILSK", "Phe"), ("DGWTGAILSK", "Tyr"), ("DAWTIAAVCK", "Leu")]
        report, out_file, table = self._process(tmp_path, monkeypatch, stachelhaus_table, mock_nrps_bgc, "ensemble", rows)

        saved = json.loads(out_file.read_text(encoding="utf-8"))["metadata"]["stachelhaus_nn"]
        assert saved == report.metadata["stachelhaus_nn"]
        assert saved["method"] == STACHELHAUS_NN_METHOD
        assert (saved["calls"], saved["calls_with_ties"]) == (2, 1)
        assert saved["tie_rule"] == STACHELHAUS_TIE_RULE
        assert saved["reference_table"] == {
            "file": "adomain_context_training_data.tsv",
            "path": str(table.resolve()),
            "sha256": file_sha256(table),  # the file the pre-flight verified
            "sha256_pinned": file_sha256(table),
            "records": 3,
            "repository": "https://github.com/abhinadduri/MASPR",
            "commit": STACHELHAUS_REFERENCE_COMMIT,
            "url": STACHELHAUS_REFERENCE_URL,
        }
        assert report.metadata["tools"] == [f"{STACHELHAUS_NN_TOOL} ({StachelhausNnRunner().version})"]

        (pred,) = report.predictions
        assert [d.metadata["stachelhaus_ties"] for d in pred.a_domains] == [["Phe", "Tyr"], []]
        assert pred.predicted_monomer_sequence == ["Phe", "Leu"]  # the calls are the first rows', as before

        tsv = (tmp_path / "chemical_structure" / "stachelhaus_nn_predictions.tsv").read_text(encoding="utf-8").splitlines()
        assert tsv[0].endswith("\ttool\tmethod\tstachelhaus_ties")
        assert [line.split("\t")[-1] for line in tsv[1:]] == ["Phe;Tyr", "N/A"]

    def test_the_report_says_when_the_matcher_made_no_call_or_was_not_in_the_engine(
        self, tmp_path, monkeypatch, stachelhaus_table, mock_nrps_bgc
    ):
        # A table that knows neither code's length: the matcher is asked and calls nothing.
        report, *_ = self._process(tmp_path, monkeypatch, stachelhaus_table, mock_nrps_bgc, "ensemble", [("DGW", "Phe")])
        block = report.metadata["stachelhaus_nn"]
        assert (block["calls"], block["calls_with_ties"], block["reference_table"]) == (0, 0, None)
        assert block["method"] == STACHELHAUS_NN_METHOD

        # `antismash` (like `maspr`) never consults the matcher: no block, not a block of zeros.
        report, *_ = self._process(tmp_path / "antismash", monkeypatch, stachelhaus_table, mock_nrps_bgc, "antismash", [("DGW", "Phe")])
        assert report.metadata["stachelhaus_nn"] is None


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

    def test_engine_maspr_leaves_a_domains_to_the_maspr_runner(self, mock_nrps_bgc):
        """With --engine maspr neither antiSMASH's call nor the matcher fills an A domain (T37)."""
        dom = self._domain(
            predicted_substrate="Leu", confidence=0.85, signature_code="DGWTGAILSK",
            tool="antiSMASH_NRPSPredictor", metadata={"consensus": "Leu"},
        )
        at_dom = self._domain(
            domain_id="LOCUS_2_AT1", locus_tag="LOCUS_2", domain_type="AT",
            predicted_substrate="Malonyl-CoA", confidence=0.7, tool="antiSMASH_PKSPredictor",
            metadata={"consensus": "Malonyl-CoA"},
        )
        a_out, at_out = StachelhausNnRunner().predict(mock_nrps_bgc, [dom, at_dom], engine="maspr")
        assert a_out.predicted_substrate is None and a_out.confidence is None
        assert a_out.method == METHOD_NOT_COMPUTED
        assert a_out.signature_code == "DGWTGAILSK"  # the code is kept for the record
        assert at_out.predicted_substrate == "Malonyl-CoA"  # AT domains keep antiSMASH's value
        assert at_out.tool == "antiSMASH_PKSPredictor"

    def test_external_file_method_label_is_carried_and_validated(self, tmp_path, mock_nrps_bgc):
        """A `funsuite maspr` JSON row keeps `upstream:maspr@<commit>`; garbage is rejected."""
        dom = self._domain()
        good = tmp_path / "maspr.json"
        good.write_text(json.dumps({"predictions": [
            {"domain_id": "LOCUS_1_A1", "substrate": "Orn", "confidence": None,
             "tool": MASPR_TOOL, "method": "upstream:maspr@abc123"}
        ]}), encoding="utf-8")
        (out,) = StachelhausNnRunner().predict(mock_nrps_bgc, [dom], precomputed_file=good)
        assert (out.predicted_substrate, out.confidence) == ("Orn", None)
        assert out.tool == MASPR_TOOL and out.method == "upstream:maspr@abc123"

        bad = tmp_path / "bad.tsv"
        bad.write_text("domain_id\tsubstrate\tmethod\nLOCUS_1_A1\tOrn\tgarbage\n", encoding="utf-8")
        with pytest.raises(ValueError, match="invalid method label"):
            StachelhausNnRunner().predict(mock_nrps_bgc, [dom], precomputed_file=bad)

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

    def test_a_bgc_mining_at_domain_is_not_credited_to_antismash(self, mock_mobilome):
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_PKS", scaffold="s", consensus_class="T1PKS", consensus_tier="High",
            max_start=1, max_end=3000, tool_predictions=[], mobilome=mock_mobilome,
            genes=[GeneFeature(locus_tag="PKS_1", start=1, end=3000, strand=1, is_core=True,
                               domains=[{"domain": "PF00698", "source": "FunBGCeX"}])],
        )
        (dom,) = StachelhausNnRunner().extract_features(bgc)
        assert dom.domain_type == "AT"
        assert dom.tool == STACHELHAUS_NN_TOOL

    def test_a_pfam_accession_of_the_input_file_is_no_domain_source(self, mock_mobilome):
        """Decision 34 (T261): the consolidated gene carries no annotation of the input file, so a Pfam accession its
        GenBank notes gave (``PF00501``, ``PF00698``) isolates no A or AT domain. A ``pfam`` handed to the model is
        dropped (``extra="ignore"``)."""
        for accession in ("PF00501", "PF00698"):
            gene = GeneFeature(locus_tag="G_1", start=1, end=3000, strand=1, is_core=True, pfam=[accession], domains=[])
            assert "pfam" not in gene.model_dump()
            bgc = ConsolidatedBGC(
                consolidated_id="BGC_X", scaffold="s", consensus_class="NRPS", consensus_tier="High",
                max_start=1, max_end=3000, tool_predictions=[], mobilome=mock_mobilome, genes=[gene],
            )
            assert StachelhausNnRunner().extract_features(bgc) == []

    def test_engine_mode_flag_parsing(self):
        parser = build_parser()
        args = parser.parse_args([
            "chemical-structure",
            "results/sample",
            "--engine",
            "maspr",
            "--antismash-dir",
            "results/sample/antismash",
        ])
        assert args.engine == "maspr"
        assert args.antismash_dir == "results/sample/antismash"


class TestRaichuRunner:
    """Tests for the RAIChU assembly-line driver and the provenance of its substrates."""

    def test_substrate_mapping_amino_acids(self):
        runner = RaichuRunner()
        assert runner.map_substrate("ala") == "alanine"
        assert runner.map_substrate("Leu") == "leucine"
        assert runner.map_substrate("valine") == "valine"
        assert runner.map_substrate("3-ohleu") == "3-hydroxyleucine"
        assert runner.map_substrate("orn") == "ornithine"
        assert runner.map_substrate("pipecolic acid") == "pipecolic acid"

    def test_unmappable_substrate_is_not_defaulted_to_alanine(self):
        """An unknown, absent or unassigned substrate maps to nothing, never to alanine."""
        runner = RaichuRunner()
        assert runner.map_substrate("unknown_foo") is None
        assert runner.map_substrate(None) is None
        assert runner.map_substrate("") is None
        assert runner.map_substrate("X") is None
        assert runner.map_substrate("Unassigned") is None
        # Substring matching would silently drop the modification of a non-proteinogenic
        # residue, so only exact spellings are accepted.
        assert runner.map_substrate("4-hydroxy-valine") is None

    def test_substrate_mapping_pks_units(self):
        runner = RaichuRunner()
        # Starters
        assert runner.map_substrate("acetyl", is_pks=True, is_starter=True) == "ACETYL_COA"
        assert runner.map_substrate("propionyl", is_pks=True, is_starter=True) == "PROPIONYL_COA"
        assert runner.map_substrate("isobutyryl", is_pks=True, is_starter=True) == "ISOBUTYRYL_COA"
        # Extenders, including antiSMASH's own consensus codes
        assert runner.map_substrate("malonyl-coa", is_pks=True) == "MALONYL_COA"
        assert runner.map_substrate("mal", is_pks=True) == "MALONYL_COA"
        assert runner.map_substrate("mmal", is_pks=True) == "METHYLMALONYL_COA"
        assert runner.map_substrate("mxmal", is_pks=True) == "METHOXYMALONYL_COA"
        assert runner.map_substrate("emal", is_pks=True) == "ETHYLMALONYL_COA"

    def test_no_pks_unit_is_defaulted(self):
        runner = RaichuRunner()
        assert runner.map_substrate(None, is_pks=True, is_starter=True) is None
        assert runner.map_substrate(None, is_pks=True) is None
        assert runner.map_substrate("something else", is_pks=True) is None

    @pytest.mark.integration
    @needs_raichu
    def test_every_mapped_name_is_a_real_raichu_substrate(self):
        """The mapping tables only ever name substrates RAIChU actually knows."""
        import csv as _csv
        import os as _os

        import raichu
        from raichu.substrate import PksElongationSubstrate, PksStarterSubstrate

        metadata = Path(_os.path.dirname(raichu.__file__)) / "data" / "metadata.txt"
        with open(metadata, "r", encoding="utf-8") as handle:
            known = {row["substrate"] for row in _csv.DictReader(handle, delimiter="\t")}

        assert set(RaichuRunner.SUBSTRATE_MAP.values()) <= known
        assert set(RaichuRunner.PKS_STARTER_MAP.values()) <= {
            v.name for v in PksStarterSubstrate
        }
        assert set(RaichuRunner.PKS_EXTENDER_MAP.values()) <= {
            v.name for v in PksElongationSubstrate
        }

    @pytest.mark.integration
    @needs_raichu
    def test_version_reports_the_installed_release(self):
        from importlib import metadata

        assert RaichuRunner().version == metadata.version("raichu")
        assert RAICHU_PINNED_VERSION == "1.0.2"

    def test_resolve_substrate_records_provenance(self):
        dom = ADomainFeature(
            locus_tag="GENE_1",
            domain_id="d1",
            domain_type="A",
            start=100,
            end=500,
            strand=1,
            tool="antiSMASH_NRPSPredictor",
            method=None,
            predicted_substrate="Val",
        )
        substrate, provenance = RaichuRunner.resolve_substrate(dom, is_pks=False)
        assert substrate == "valine"
        assert provenance["substrate_source"] == SUBSTRATE_SOURCE_DOMAIN_CALL
        assert provenance["substrate_tool"] == "antiSMASH_NRPSPredictor"
        assert provenance["predicted_substrate"] == "Val"

    def test_resolve_substrate_keeps_the_raichu_sentinels(self):
        dom = ADomainFeature(
            locus_tag="GENE_1",
            domain_id="d1",
            domain_type="A",
            start=100,
            end=500,
            strand=1,
            tool=STACHELHAUS_NN_TOOL,
            method=METHOD_NOT_COMPUTED,
        )
        substrate, provenance = RaichuRunner.resolve_substrate(dom, is_pks=False)
        assert substrate == RAICHU_NRPS_UNKNOWN
        assert provenance["substrate_source"] == SUBSTRATE_SOURCE_NONE
        assert provenance["substrate_method"] == METHOD_NOT_COMPUTED

        pks_sub, pks_prov = RaichuRunner.resolve_substrate(None, is_pks=True)
        assert pks_sub == RAICHU_PKS_WILDCARD
        assert pks_prov["substrate_source"] == SUBSTRATE_SOURCE_NONE

    @pytest.mark.integration
    @needs_raichu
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
        build = runner.build_synthetic_cluster(mock_nrps_bgc, domains)
        assert build is not None
        cluster = build.representation
        assert len(cluster.modules) == 2
        mod1_types = [d.type for d in cluster.modules[0].domains]
        assert mod1_types == ["A", "PCP"]
        assert cluster.modules[0].substrate == "valine"

        mod2_types = [d.type for d in cluster.modules[1].domains]
        assert mod2_types == ["C", "A", "PCP"]
        assert cluster.modules[1].substrate == "leucine"

        # No thioesterase is invented for the last module.
        assert not any(
            d.type in ("TE", "TD") for m in cluster.modules for d in m.domains
        )
        assert [s["substrate_source"] for s in build.module_sources] == [
            SUBSTRATE_SOURCE_DOMAIN_CALL,
            SUBSTRATE_SOURCE_DOMAIN_CALL,
        ]

    @pytest.mark.integration
    @needs_raichu
    def test_build_synthetic_cluster_keeps_sentinels_for_uncalled_modules(
        self, mock_nrps_bgc: ConsolidatedBGC
    ):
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
            ),
            ADomainFeature(
                locus_tag="PKS_1",
                domain_id="at2",
                domain_type="AT",
                start=600,
                end=1000,
                strand=1,
                tool="test-fixture",
                predicted_substrate="mal",
            ),
        ]
        build = runner.build_synthetic_cluster(mock_nrps_bgc, domains)
        assert build is not None
        cluster = build.representation
        # The uncalled starter keeps RAIChU's wildcard; no ACETYL_COA is invented.
        assert cluster.modules[0].substrate == RAICHU_PKS_WILDCARD
        assert cluster.modules[1].substrate == "MALONYL_COA"
        assert build.module_sources[0]["substrate_source"] == SUBSTRATE_SOURCE_NONE
        assert build.module_sources[1]["substrate_source"] == SUBSTRATE_SOURCE_DOMAIN_CALL

    @pytest.mark.integration
    @needs_raichu
    def test_synthetic_cluster_places_harvested_reduction_domains(
        self, mock_nrps_bgc: ConsolidatedBGC
    ):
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
                predicted_substrate="mmal",
            ),
        ]
        reductions = [
            {"domain_type": "KR", "start": 1100, "locus_tag": "PKS_1", "domain_id": "kr1"},
            {"domain_type": "DH", "start": 1200, "locus_tag": "PKS_1", "domain_id": "dh1"},
        ]
        build = runner.build_synthetic_cluster(
            mock_nrps_bgc, domains, module_domains=reductions
        )
        assert build is not None
        second = [d.type for d in build.representation.modules[1].domains]
        assert second == ["KS", "AT", "DH", "KR", "ACP"]
        assert build.module_sources[0]["reduction_domains"] is None
        assert build.module_sources[1]["reduction_domains"] == ["DH", "KR"]

    def test_harvest_module_domains_reads_real_antismash_asdomains(self):
        """KR/DH/ER come from antiSMASH's own aSDomain features, nothing is inferred."""
        region = ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk"
        assert region.is_file()
        harvested = RaichuRunner.harvest_module_domains(region)
        # The fixture annotates one PKS_ER and no Thioesterase/TD.
        assert [d["antismash_domain"] for d in harvested] == ["PKS_ER"]
        er = harvested[0]
        assert er["domain_type"] == "ER"
        assert er["locus_tag"] == "AFUA_6G09590"
        assert er["strand"] == 1
        # 1-based inclusive scaffold coordinates (T150): the region file says 26941..27474 and starts
        # `Orig. start :: 9537` bases into its record
        assert (er["start"], er["end"]) == (26941 + 9537, 27474 + 9537)

    def test_harvest_module_domains_without_a_file(self):
        assert RaichuRunner.harvest_module_domains(None) == []
        assert RaichuRunner.harvest_module_domains("does/not/exist.gbk") == []

    @pytest.mark.integration
    @needs_raichu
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

        # Every module states where its substrate came from
        details = res["details"]
        assert details["source_mode"] == "synthetic"
        assert details["modules_count"] == 2
        assert details["substrates_called"] == 2
        assert all("substrate_source" in m for m in details["modules"])
        assert details["raichu_version"] == runner.version
        # FunSuite declares no tailoring and no macrocyclisation to RAIChU
        assert details["tailoring_reactions_declared"] == 0
        assert details["macrocyclisations_declared"] == 0
        assert details["termination_domain_present"] is False

        # Assert SVG output
        assert res["pathway_svg"] is not None
        assert Path(res["pathway_svg"]).is_file()
        pathway_content = Path(res["pathway_svg"]).read_text(encoding="utf-8")
        assert "<svg" in pathway_content

        assert res["product_svg"] is not None
        assert Path(res["product_svg"]).is_file()
        product_content = Path(res["product_svg"]).read_text(encoding="utf-8")
        assert "<svg" in product_content

    @pytest.mark.integration
    @needs_raichu
    def test_uncalled_substrates_yield_a_wildcard_smiles(
        self, mock_nrps_bgc: ConsolidatedBGC
    ):
        """A module nothing called is drawn with RAIChU's wildcard atom, not with alanine."""
        runner = RaichuRunner()
        domains = [
            ADomainFeature(
                locus_tag="GENE_1",
                domain_id="d1",
                domain_type="A",
                start=100,
                end=500,
                strand=1,
                tool=STACHELHAUS_NN_TOOL,
                method=METHOD_NOT_COMPUTED,
            ),
        ]
        res = runner.predict_structure(mock_nrps_bgc, domains)
        assert res["smiles"] is not None
        assert "*" in res["smiles"]
        assert res["details"]["substrates_called"] == 0
        assert res["details"]["modules"][0]["raichu_substrate"] == RAICHU_NRPS_UNKNOWN

    def test_missing_raichu_raises_instead_of_returning_empty(
        self, mock_nrps_bgc: ConsolidatedBGC, monkeypatch: pytest.MonkeyPatch
    ):
        import builtins

        from funsuite_bgc_np.ripp import RaichuUnavailableError
        from funsuite_bgc_np.chemical_structure import _require_raichu

        real_import = builtins.__import__

        def fail_on_raichu(name: str, *args: Any, **kwargs: Any) -> Any:
            if name.startswith(("raichu", "pikachu")):
                raise ImportError(f"No module named {name!r}")
            return real_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", fail_on_raichu)
        with pytest.raises(RaichuUnavailableError, match="funsuite setup"):
            _require_raichu()

    @pytest.mark.integration
    @needs_raichu
    def test_chemical_structure_ensemble_orchestrator_with_raichu(self, mock_nrps_bgc: ConsolidatedBGC, tmp_path: Path):
        predictor = ChemicalStructurePredictor()
        svg_dir = tmp_path / "svgs"
        pred = predictor.predict_bgc(mock_nrps_bgc, output_svg_dir=svg_dir)

        assert pred.tractability_tier == "Tier A"
        assert pred.predicted_structure_smiles is not None
        assert pred.raichu_pathway_svg is not None
        assert Path(pred.raichu_pathway_svg).is_file()
        # The SMILES names its producer and that producer's version.
        assert pred.method == f"upstream:raichu@{RaichuRunner().version}"
        assert "RAIChU" in pred.metadata["tools_executed"]

    def test_skip_raichu_flag(self, mock_nrps_bgc: ConsolidatedBGC, tmp_path: Path):
        predictor = ChemicalStructurePredictor()
        svg_dir = tmp_path / "svgs_skipped"
        pred = predictor.predict_bgc(mock_nrps_bgc, output_svg_dir=svg_dir, skip_raichu=True)

        assert pred.tractability_tier == "Tier A"
        assert pred.predicted_structure_smiles is None
        assert pred.raichu_pathway_svg is None
        assert pred.method is None
        assert "RAIChU" not in pred.metadata["tools_executed"]
        assert not svg_dir.exists()

    def test_cli_flags_raichu(self):
        parser = build_parser()
        args = parser.parse_args([
            "chemical-structure",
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


def _a_domain(locus: str, suffix: int, start: int, strand: int, substrate: str | None, tool: str = "antiSMASH_NRPSPredictor") -> ADomainFeature:
    return ADomainFeature(
        locus_tag=locus,
        domain_id=f"nrpspksdomains_{locus}_AMP-binding.{suffix}",
        domain_type="A",
        start=start,
        end=start + 400,
        strand=strand,
        tool=tool,
        predicted_substrate=substrate,
    )


def _region_bgc(consolidated_id: str, scaffold: str, start: int, end: int, region_id: str | None) -> ConsolidatedBGC:
    evidence = (
        [ToolEvidence(tool_name="antiSMASH_8", original_id=region_id, raw_class="NRPS", start=start, end=end)]
        if region_id
        else []
    )
    return ConsolidatedBGC(
        consolidated_id=consolidated_id,
        scaffold=scaffold,
        consensus_class="NRPS",
        consensus_tier="High",
        max_start=start,
        max_end=end,
        tools_present=["antismash"],
        genes=[],
        tool_predictions=evidence,
        mobilome=MobilomeContext(),
    )


class TestCollinearOrder:
    """Domains within a gene follow protein order, not genomic start (T44 review, finding 2)."""

    def test_minus_strand_gene_is_read_from_its_highest_coordinate(self):
        # On the minus strand the N-terminal module (.1) has the highest coordinate.
        a2 = _a_domain("GENE_M", 2, start=1000, strand=-1, substrate="Ser")
        a1 = _a_domain("GENE_M", 1, start=2000, strand=-1, substrate="Phe")
        assert [d.domain_id for d in order_domain_features([a2, a1])] == [a1.domain_id, a2.domain_id]

    def test_plus_strand_gene_keeps_ascending_order_and_genes_keep_genomic_order(self):
        p1 = _a_domain("GENE_P", 1, start=100, strand=1, substrate="Val")
        p2 = _a_domain("GENE_P", 2, start=600, strand=1, substrate="Leu")
        m1 = _a_domain("GENE_M", 1, start=9000, strand=-1, substrate="Phe")
        m2 = _a_domain("GENE_M", 2, start=8000, strand=-1, substrate="Ser")
        ordered = [d.domain_id for d in order_domain_features([m2, p2, m1, p1])]
        assert ordered == [p1.domain_id, p2.domain_id, m1.domain_id, m2.domain_id]

    def test_harvester_orders_a_minus_strand_gene_in_protein_order(self, tmp_path: Path):
        """A real-shaped antiSMASH output: two A domains on a complement CDS."""
        pytest.importorskip("Bio")
        from Bio import SeqIO
        from Bio.Seq import Seq
        from Bio.SeqFeature import FeatureLocation, SeqFeature
        from Bio.SeqRecord import SeqRecord

        rec = SeqRecord(Seq("A" * 5000), id="ctgM", name="ctgM", description="")
        rec.annotations["molecule_type"] = "DNA"
        for n, (s, e) in ((1, (3000, 3900)), (2, (1000, 1900))):
            rec.features.append(
                SeqFeature(
                    FeatureLocation(s, e, strand=-1),
                    type="aSDomain",
                    qualifiers={
                        "domain_id": [f"nrpspksdomains_LOCUS_M_AMP-binding.{n}"],
                        "aSDomain": ["AMP-binding"],
                        "locus_tag": ["LOCUS_M"],
                        "translation": ["M" * 10],
                    },
                )
            )
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        SeqIO.write(rec, as_dir / "ctgM.genomic.gbk", "genbank")
        (as_dir / "ctgM.genomic.json").write_text(
            json.dumps(
                {
                    "records": [
                        {
                            "id": "ctgM",
                            "modules": {
                                "antismash.modules.nrps_pks": {
                                    "consensus": {
                                        "nrpspksdomains_LOCUS_M_AMP-binding.1": "Phe",
                                        "nrpspksdomains_LOCUS_M_AMP-binding.2": "Ser",
                                    },
                                    "domain_predictions": {
                                        "nrpspksdomains_LOCUS_M_AMP-binding.2": {"nrpys": {"aa10": "N/A"}},
                                        "nrpspksdomains_LOCUS_M_AMP-binding.1": {"nrpys": {"aa10": "N/A"}},
                                    },
                                }
                            },
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        harvested = AntiSmashHarvester.harvest_domains(as_dir)["LOCUS_M"]
        assert [d["predicted_substrate"] for d in harvested] == ["Phe", "Ser"]
        # 1-based inclusive starts read from the GenBank (Biopython is 0-based)
        assert [d["start"] for d in harvested] == [3001, 1001]


class TestRegionSelection:
    """The region file handed to RAIChU/RiPP/BGC-MAP must contain the BGC (T44 review, finding 1)."""

    FIXTURE = ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk"

    @staticmethod
    def _stage(tmp_path: Path) -> Path:
        """Two regions of the same scaffold: the real fixture (9538-110042) and a copy moved to 500001-600000."""
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        text = TestRegionSelection.FIXTURE.read_text(encoding="utf-8")
        (as_dir / "NC_007199.1.region001.gbk").write_text(text, encoding="utf-8")
        moved = text.replace("Orig. start :: 9537", "Orig. start :: 500000").replace(
            "Orig. end   :: 110042", "Orig. end   :: 600000"
        )
        assert moved != text
        (as_dir / "NC_007199.1.region002.gbk").write_text(moved, encoding="utf-8")
        return as_dir

    def test_antismash_evidence_names_the_region(self, tmp_path: Path):
        as_dir = self._stage(tmp_path)
        second = _region_bgc("BGC_002", "NC_007199.1", 510000, 520000, "region002")
        assert locate_antismash_region(second, as_dir).name == "NC_007199.1.region002.gbk"
        first = _region_bgc("BGC_001", "NC_007199.1", 20000, 30000, "region001")
        assert locate_antismash_region(first, as_dir).name == "NC_007199.1.region001.gbk"

    def test_without_evidence_the_overlapping_region_is_chosen_never_the_first(self, tmp_path: Path):
        as_dir = self._stage(tmp_path)
        second = _region_bgc("BGC_002", "NC_007199.1", 510000, 520000, None)
        assert locate_antismash_region(second, as_dir).name == "NC_007199.1.region002.gbk"
        assert RaichuRunner.find_antismash_region_file(second, as_dir).name == "NC_007199.1.region002.gbk"
        assert ChemicalStructurePredictor._find_bgc_genbank(second, antismash_dir=as_dir).name == "NC_007199.1.region002.gbk"
        elsewhere = _region_bgc("BGC_009", "NC_007199.1", 900000, 910000, None)
        assert locate_antismash_region(elsewhere, as_dir) is None
        assert ChemicalStructurePredictor._find_bgc_genbank(elsewhere, antismash_dir=as_dir) is None

    def test_a_bgc_merging_two_regions_is_drawn_from_the_one_it_overlaps_most(self, tmp_path: Path):
        as_dir = self._stage(tmp_path)
        bgc = _region_bgc("BGC_MERGED", "NC_007199.1", 100000, 520000, "region001")
        bgc.tool_predictions.append(
            ToolEvidence(tool_name="antiSMASH_8", original_id="region002", raw_class="NRPS", start=500000, end=600000)
        )
        # region001 contributes 100000-110042 (~10 kb), region002 500000-520000 (~20 kb)
        assert locate_antismash_region(bgc, as_dir).name == "NC_007199.1.region002.gbk"

    def test_evidence_that_contradicts_the_coordinates_is_not_trusted(self, tmp_path: Path):
        as_dir = self._stage(tmp_path)
        # Evidence says region001 but the BGC sits inside region002's span.
        bgc = _region_bgc("BGC_X", "NC_007199.1", 510000, 520000, "region001")
        assert locate_antismash_region(bgc, as_dir).name == "NC_007199.1.region002.gbk"

    def test_a_lone_unannotated_region_file_is_accepted_but_several_are_not(self, tmp_path: Path):
        pytest.importorskip("Bio")
        from Bio import SeqIO
        from Bio.Seq import Seq
        from Bio.SeqRecord import SeqRecord

        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        rec = SeqRecord(Seq("ACGT" * 100), id="ctgX", name="ctgX", description="")
        rec.annotations["molecule_type"] = "DNA"
        SeqIO.write(rec, as_dir / "ctgX.region001.gbk", "genbank")
        bgc = _region_bgc("BGC_L", "ctgX", 10, 200, None)
        assert locate_antismash_region(bgc, as_dir).name == "ctgX.region001.gbk"
        SeqIO.write(rec, as_dir / "ctgX.region002.gbk", "genbank")
        assert locate_antismash_region(bgc, as_dir) is None

    def test_region_span_is_1_based_inclusive(self):
        """antiSMASH writes the region's Biopython location: ``Orig. start :: 9537`` is base 9538
        (``antismash/common/secmet/features/region/helpers.py:_build_annotations``)."""
        assert antismash_region_span(self.FIXTURE) == (9538, 110042)

    def test_the_record_id_must_equal_the_scaffold(self, tmp_path: Path):
        """``scaffold_1`` never takes ``scaffold_10``'s region, even where their coordinates overlap
        (T102; a substring match on the file name did)."""
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        text = self.FIXTURE.read_text(encoding="utf-8")
        (as_dir / "scaffold_10.region001.gbk").write_text(text, encoding="utf-8")
        bgc = _region_bgc("BGC_S1", "scaffold_1", 20000, 30000, "region001")
        region, reason = antismash_region_lookup(bgc, as_dir)
        assert region is None
        assert reason == (
            f"no antiSMASH region file of scaffold scaffold_1 in {as_dir.resolve()} "
            "(its antiSMASH evidence names region001)"
        )
        moved = text.replace("Orig. start :: 9537", "Orig. start :: 500000").replace(
            "Orig. end   :: 110042", "Orig. end   :: 600000"
        )
        (as_dir / "scaffold_1.region001.gbk").write_text(moved, encoding="utf-8")
        region, reason = antismash_region_lookup(bgc, as_dir)
        assert region is None and "scaffold_1.region001.gbk 500001-600000" in reason
        assert "scaffold_10" not in reason
        assert locate_antismash_region(_region_bgc("BGC_S10", "scaffold_10", 20000, 30000, None), as_dir).name == (
            "scaffold_10.region001.gbk"
        )

    def test_a_scaffold_named_without_its_version_finds_the_versioned_region(self, tmp_path: Path):
        as_dir = self._stage(tmp_path)
        bgc = _region_bgc("BGC_F", "NC_007199", 510000, 520000, None)  # FunBGCeX drops the version
        assert locate_antismash_region(bgc, as_dir).name == "NC_007199.1.region002.gbk"


class TestRegionPairing:
    """Chemical Structure calls fill RAIChU's sentinels by gene and protein position (T44 review, findings 2-3)."""

    @pytest.mark.integration
    @needs_raichu
    def test_sentinel_modules_are_filled_by_gene_and_protein_order(self):
        runner = RaichuRunner()
        bgc = _region_bgc("BGC_GLI", "NC_007199.1", 9537, 110042, "region001")
        # Given in the order the old genomic sort produced for a minus-strand gene
        # (.2 before .1): pairing must still put .1 on the first gliP module.
        domains = [
            _a_domain("AFUA_6G09660", 2, start=41800, strand=-1, substrate="Ser"),
            _a_domain("AFUA_6G09660", 1, start=42300, strand=-1, substrate="Phe"),
            _a_domain("AFUA_6G09610", 1, start=31950, strand=-1, substrate="Trp"),
        ]
        build = runner.build_cluster_from_region(bgc, domains, ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk")
        assert build is not None
        mods = build.module_sources
        # RAIChU's ER-only PKS module and the UNKNOWN-only module carry no assembly-line
        # domain and are filtered out; the three NRPS modules remain, in protein order:
        # gliP .1, gliP .2, then the AFUA_6G09610 module.
        assert [m["module_type"] for m in mods] == ["NRPS", "NRPS", "NRPS"]
        assert (mods[0]["gene"], mods[0]["raichu_substrate"], mods[0]["domain_id"]) == (
            "AFUA_6G09660", "phenylalanine", "nrpspksdomains_AFUA_6G09660_AMP-binding.1")
        assert (mods[1]["gene"], mods[1]["raichu_substrate"], mods[1]["domain_id"]) == (
            "AFUA_6G09660", "serine", "nrpspksdomains_AFUA_6G09660_AMP-binding.2")
        assert (mods[2]["gene"], mods[2]["raichu_substrate"]) == ("AFUA_6G09610", "tryptophan")
        assert all(m["substrate_source"] == SUBSTRATE_SOURCE_DOMAIN_CALL for m in mods)
        assert [m.substrate for m in build.representation.modules] == ["phenylalanine", "serine", "tryptophan"]

    @pytest.mark.integration
    @needs_raichu
    def test_a_gene_chemical_structure_did_not_harvest_keeps_its_sentinel(self):
        runner = RaichuRunner()
        bgc = _region_bgc("BGC_GLI", "NC_007199.1", 9537, 110042, "region001")
        domains = [_a_domain("SOME_OTHER_GENE", 1, start=100, strand=1, substrate="Val")]
        build = runner.build_cluster_from_region(bgc, domains, ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk")
        assert build is not None
        nrps = [m for m in build.module_sources if m["module_type"] == "NRPS"]
        assert nrps and all(m["substrate_source"] == SUBSTRATE_SOURCE_NONE for m in nrps)
        assert all(m["raichu_substrate"] == RAICHU_NRPS_UNKNOWN for m in nrps)

    @pytest.mark.integration
    @needs_raichu
    def test_a_pks_unknown_sentinel_is_not_reported_as_an_antismash_call(self, monkeypatch: pytest.MonkeyPatch):
        """RAIChU writes **Unknown** for a CAL-loaded PKS starter; it must not become 'antismash-region-gbk'."""
        from funsuite_bgc_np import chemical_structure

        real = chemical_structure._require_raichu()
        crafted = real.ClusterRepresentation(
            modules=[
                real.ModuleRepresentation("PKS", "PKS_CIS", RAICHU_NRPS_UNKNOWN, [
                    real.DomainRepresentation("g1", "CAL"), real.DomainRepresentation("g1", "ACP")]),
                real.ModuleRepresentation("PKS", "PKS_CIS", "MALONYL_COA", [
                    real.DomainRepresentation("g1", "KS"), real.DomainRepresentation("g1", "AT"),
                    real.DomainRepresentation("g1", "ACP"), real.DomainRepresentation("g1", "TE")]),
            ]
        )
        from types import SimpleNamespace

        entry_points = dict(vars(real))
        entry_points["load_antismash_gbk"] = lambda path: crafted
        monkeypatch.setattr(chemical_structure, "_require_raichu", lambda: SimpleNamespace(**entry_points))
        bgc = _region_bgc("BGC_CAL", "ctg", 1, 100, None)
        build = RaichuRunner().build_cluster_from_region(bgc, [], Path("irrelevant.gbk"))
        assert build is not None
        first, second = build.module_sources
        assert first["substrate_source"] == SUBSTRATE_SOURCE_NONE
        assert first["raichu_substrate"] == RAICHU_NRPS_UNKNOWN
        assert second["substrate_source"] == SUBSTRATE_SOURCE_REGION_GBK
        assert second["termination_domains"] == ["TE"]


class TestReviewFollowUps:
    """Smaller findings of the T44 review."""

    def test_unmapped_call_keeps_its_producer(self):
        dom = ADomainFeature(
            locus_tag="PKS_1", domain_id="at1", domain_type="AT", start=1, end=2, strand=1,
            tool="antiSMASH_PKSPredictor", predicted_substrate="pk",
        )
        substrate, prov = RaichuRunner.resolve_substrate(dom, is_pks=True)
        assert substrate == RAICHU_PKS_WILDCARD
        assert prov["substrate_source"] == SUBSTRATE_SOURCE_UNMAPPED
        assert prov["substrate_tool"] == "antiSMASH_PKSPredictor"
        assert prov["predicted_substrate"] == "pk"

    @pytest.mark.integration
    @needs_raichu
    def test_synthetic_cluster_appends_an_annotated_release_domain(self, mock_nrps_bgc: ConsolidatedBGC):
        domains = [
            _a_domain("GENE_1", 1, start=100, strand=1, substrate="Val"),
            _a_domain("GENE_2", 1, start=1000, strand=1, substrate="Leu"),
        ]
        module_domains = [{"domain_type": "TE", "start": 1500, "strand": 1, "locus_tag": "GENE_2", "domain_id": "te1"}]
        build = RaichuRunner().build_synthetic_cluster(mock_nrps_bgc, domains, module_domains=module_domains)
        assert build is not None
        assert [d.type for d in build.representation.modules[1].domains] == ["C", "A", "PCP", "TE"]
        assert build.module_sources[1]["termination_domains"] == ["TE"]
        assert build.module_sources[0]["termination_domains"] is None

    @pytest.mark.integration
    @needs_raichu
    def test_region_parse_failure_is_recorded_not_hidden(
        self, mock_nrps_bgc: ConsolidatedBGC, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        from funsuite_bgc_np import chemical_structure

        real = chemical_structure._require_raichu()
        from types import SimpleNamespace

        def boom(path: str) -> Any:
            raise ValueError("cannot parse region")

        entry_points = dict(vars(real))
        entry_points["load_antismash_gbk"] = boom
        monkeypatch.setattr(chemical_structure, "_require_raichu", lambda: SimpleNamespace(**entry_points))
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        text = (ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk").read_text(encoding="utf-8")
        (as_dir / f"{mock_nrps_bgc.scaffold}.region001.gbk").write_text(text, encoding="utf-8")
        domains = [_a_domain("GENE_1", 1, start=100, strand=1, substrate="Val")]
        res = RaichuRunner().predict_structure(mock_nrps_bgc, domains, antismash_dir=as_dir)
        details = res["details"]
        assert details["source_mode"] == "synthetic"
        assert details["region_file"] == f"{mock_nrps_bgc.scaffold}.region001.gbk"
        assert details["region_parse_error"] == "ValueError: cannot parse region"
        assert details["termination_domain_present"] is False

    @pytest.mark.integration
    @needs_raichu
    def test_report_tools_list_names_raichu_only_when_it_ran(self, tmp_path: Path):
        sample = tmp_path / "sample"
        (sample / "consolidated").mkdir(parents=True)
        # An empty sample report is enough: only the metadata is inspected.
        empty = ConsolidatedSampleReport(sample_id="s", created_at="2026-09-22T00:00:00Z", bgcs=[])
        (sample / "consolidated" / "fungi_bgc_consolidated.json").write_text(
            empty.model_dump_json(), encoding="utf-8"
        )
        predictor = ChemicalStructurePredictor()
        with_raichu = predictor.process_sample(sample / "consolidated" / "fungi_bgc_consolidated.json", output_path=tmp_path / "a.json", engine="ensemble")
        without = predictor.process_sample(sample / "consolidated" / "fungi_bgc_consolidated.json", output_path=tmp_path / "b.json", engine="maspr")
        assert any(t.startswith("RAIChU") for t in with_raichu.metadata["tools"])
        assert not any(t.startswith("RAIChU") for t in without.metadata["tools"])



# ==============================================================================
# MASPR RUNNER (upstream predictor, the driver process mocked; T37, T190)
# ==============================================================================

MASPR_SMILES = {"Val": "CC(C)C(C(=O)O)N", "Leu": "CC(C)CC(C(=O)O)N", "Orn": "C(CC(C(=O)O)N)CN", "Phe": "C1=CC=C(C=C1)CC(C(=O)O)N"}


class FakeMasprClient:
    """Answers like ``MasprDriver.ask``: one process per call, one answer per sequence asked (T194).

    The process is the REAL driver loop (:func:`funsuite_bgc_np.maspr_driver.run_batch`) over a
    stand-in for upstream's route function, and the request and the answer go through the real
    launcher's :func:`query_payload` / :func:`read_answers` (and a JSON round trip), so the rule that
    decides whether a follow-up is asked is the driver's, not a copy of it. An answer is one ranked
    list per A-domain, or upstream's own refusal message (what its route raised as
    ``HTTPException.detail``), exactly the two shapes the driver returns. ``skip_follow_ups`` makes
    the process a driver that never asks a follow-up (the two tests of the runner and the driver
    disagreeing).
    """

    def __init__(self, answers: dict[str, list[list[str]] | str], skip_follow_ups: bool = False) -> None:
        self.answers = answers
        self.skip_follow_ups = skip_follow_ups
        #: one list per driver process: the sequences upstream's route was called with, in order
        self.batches: list[list[str]] = []
        #: the ``queries`` of each request, as the launcher wrote them
        self.requests: list[list[dict[str, Any]]] = []
        self.k = 0

    @property
    def runs(self) -> int:
        """How many driver processes were started (each loads the model once)."""
        return len(self.batches)

    @property
    def calls(self) -> list[tuple[str, int]]:
        """Every sequence upstream was called with, in order, with the ``k`` it was sent with."""
        return [(sequence, self.k) for batch in self.batches for sequence in batch]

    def _upstream(self, calls: list[str]) -> SimpleNamespace:
        answers = self.answers

        class HTTPException(Exception):
            def __init__(self, detail: str) -> None:
                super().__init__(detail)
                self.detail = detail

        def route(request: Any) -> Any:
            calls.append(request.sequence)
            answer = answers.get(request.sequence, "No A-domains found in the input sequence.")
            if isinstance(answer, str):
                raise HTTPException(answer)
            return SimpleNamespace(predictions=[row[: request.k] for row in answer])

        return SimpleNamespace(
            predict=route,
            PredictionRequest=lambda sequence, k: SimpleNamespace(sequence=sequence, k=k),
            HTTPException=HTTPException,
            maspr_model=SimpleNamespace(device=SimpleNamespace(type="cpu")),
        )

    def ask(self, queries, k: int = 5) -> dict[str, list[list[str]] | str]:
        queries = list(queries)
        self.k = k
        payload = query_payload(queries, k)
        if self.skip_follow_ups:
            payload = [{key: value for key, value in row.items() if key not in ("expect", "then")} for row in payload]
        self.requests.append(payload)
        calls: list[str] = []
        request = json.loads(json.dumps({"version": PROTOCOL_VERSION, "queries": payload}))
        answer = maspr_driver.run_batch(request, upstream=self._upstream(calls))
        self.batches.append(calls)
        return read_answers(
            [MasprQuery(q.sequence) for q in queries] if self.skip_follow_ups else queries,
            json.loads(json.dumps(answer)),
        )

    def predict_many(self, sequences, k: int = 5) -> list[list[list[str]] | str]:
        sequences = list(sequences)
        answers = self.ask([MasprQuery(sequence) for sequence in sequences], k)
        return [answers[sequence] for sequence in sequences]


#: The parent CDS translations a real run's antiSMASH harvest carries for the two NRPS genes of ``mock_nrps_bgc``.
NRPS_GENE_PROTEINS = {"NRPS_GENE_1": "MKLLV...VALINE_ACTIVATING_SEQ...", "NRPS_GENE_2": "MVVLL...LEUCINE_ACTIVATING_SEQ..."}


def protein_harvest(proteins: dict[str, str], *bgcs: ConsolidatedBGC) -> dict[str, list[dict[str, Any]]]:
    """The BGC Mining antiSMASH harvest a real run reads, the one place MASPR and PARAS find a gene's protein (T356: the
    consolidated gene carries no translation). Each gene of ``proteins`` gets one entry per catalytic domain the extractor
    isolates from the ``bgcs``' own domain lists (same id, span and strand, so a run that extracts from the harvest finds the
    same domains), or a single ``<locus>_A1`` entry when no BGC holds one; every entry carries the gene's parent CDS
    translation as ``protein``, as ``AntiSmashHarvester.harvest_domains`` writes it."""
    harvest: dict[str, list[dict[str, Any]]] = {}
    domains = {dom.domain_id: dom for bgc in bgcs for dom in StachelhausNnRunner().extract_features(bgc)}
    for dom in domains.values():
        if dom.locus_tag in proteins:
            harvest.setdefault(dom.locus_tag, []).append({
                "domain_id": dom.domain_id, "locus_tag": dom.locus_tag, "domain_type": dom.domain_type, "start": dom.start,
                "end": dom.end, "strand": dom.strand, "sequence": dom.sequence, "protein": proteins[dom.locus_tag],
            })  # fmt: skip
    for locus, protein in proteins.items():
        harvest.setdefault(locus, [{"domain_id": f"{locus}_A1", "locus_tag": locus, "domain_type": "A", "protein": protein}])
    return harvest


def with_protein_harvest(monkeypatch: pytest.MonkeyPatch, harvest: dict[str, list[dict[str, Any]]]) -> None:
    """Make every ``AntiSmashHarvester.harvest_domains`` call of the run (``process_sample``, ``funsuite maspr``) read ``harvest``."""
    monkeypatch.setattr(AntiSmashHarvester, "harvest_domains", staticmethod(lambda *_args, **_kwargs: harvest))


def _maspr_runner(answers: dict, tmp_path: Path, k: int = 3) -> tuple[MasprRunner, FakeMasprClient]:
    client = FakeMasprClient(answers)
    return MasprRunner(k=k, root=tmp_path, driver=client, smiles_table=MASPR_SMILES), client


def _maspr_a_domain(domain_id: str, locus_tag: str, sequence: str | None = None, **overrides: Any) -> ADomainFeature:
    base: dict[str, Any] = {
        "domain_id": domain_id, "locus_tag": locus_tag, "domain_type": "A", "start": 1, "end": 300,
        "strand": 1, "sequence": sequence, "tool": STACHELHAUS_NN_TOOL, "method": METHOD_NOT_COMPUTED,
    }
    base.update(overrides)
    return ADomainFeature(**base)


class TestMasprRunner:
    """Every substrate labelled MASPR comes from the (mocked) upstream driver; nothing is invented."""

    def test_gene_level_query_is_aligned_by_position(self, mock_nrps_bgc: ConsolidatedBGC, tmp_path: Path):
        gene1, gene2 = NRPS_GENE_PROTEINS.values()
        runner, client = _maspr_runner(
            {gene1: [["Val", "Leu", "Orn", "Phe"]], gene2: [["Leu", "Val", "Orn", "Phe"]]}, tmp_path
        )
        harvest = protein_harvest(NRPS_GENE_PROTEINS, mock_nrps_bgc)
        domains = StachelhausNnRunner().extract_features(mock_nrps_bgc, antismash_data=harvest)
        out = runner.predict(mock_nrps_bgc, domains, antismash_data=harvest)

        assert [(d.predicted_substrate, d.tool, d.confidence) for d in out] == [
            ("Val", MASPR_TOOL, None), ("Leu", MASPR_TOOL, None)
        ]
        assert client.calls == [(gene1, 3), (gene2, 3)]  # one query per gene, k forwarded
        assert client.batches == [[gene1, gene2]]  # both in the one driver process (one model load)
        assert out[0].method == runner.method_label == f"upstream:maspr@{runner.version}"
        # T227: MASPR's call is the one predictor that called the domain, and it is the headline
        assert out[0].predictor_calls == [
            PredictorCall(tool=MASPR_TOOL, method=runner.method_label, substrate="Val", confidence=None, rank=1, score_type="none")
        ]
        assert out[0].alternative_substrates == [
            {"substrate": "Leu", "confidence": None, "rank": 2},
            {"substrate": "Orn", "confidence": None, "rank": 3},
        ]
        assert out[0].metadata["maspr_ranking"] == ["Val", "Leu", "Orn"]
        assert out[0].metadata["maspr_smiles"] == MASPR_SMILES["Val"]
        assert out[0].metadata["maspr_query"] == "gene" and out[0].metadata["maspr_k"] == 3
        assert runner.warnings == []

    def test_count_mismatch_retries_each_domain_on_a_protein_window(self, mock_mobilome, tmp_path: Path):
        """antiSMASH's feature is too short for aden_predict, so the retry extends it by `flank`."""
        sub1, sub2 = "A" * 400, "C" * 400
        translation = "M" + sub1 + "K" * 300 + sub2 + "W" * 300
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_M", scaffold="s", consensus_class="NRPS", consensus_tier="High",
            max_start=1, max_end=3000, tool_predictions=[], mobilome=mock_mobilome,
            genes=[GeneFeature(locus_tag="G1", start=1, end=3000, strand=1, is_core=True)],
        )
        win1 = translation[1 : 1 + 400 + 250]
        win2 = translation[701 : 701 + 400 + 250]
        runner, client = _maspr_runner(
            {translation: [["Val"]], win1: [["Leu", "Val"]], win2: [["Orn", "Val"]]}, tmp_path, k=2
        )
        d1, d2 = _maspr_a_domain("G1_A1", "G1", sub1), _maspr_a_domain("G1_A2", "G1", sub2)
        out = runner.predict(bgc, [d1, d2], antismash_data=protein_harvest({"G1": translation}))
        # MASPR found 1 A-domain in the gene but Chemical Structure isolated 2 -> each domain is retried on
        # its own window of the SAME protein (the bare 400 aa feature is what upstream rejects).
        assert [d.predicted_substrate for d in out] == ["Leu", "Orn"]
        assert {d.metadata["maspr_query"] for d in out} == {"window"}
        assert {d.metadata["maspr_flank"] for d in out} == {250}
        assert client.calls == [(translation, 2), (win1, 2), (win2, 2)]
        # ONE driver process for the whole BGC (T194): the protein and, because its answer did not
        # match, the windows that the driver asked as its follow-up queries
        assert client.batches == [[translation, win1, win2]]
        assert client.requests == [[{
            "key": "0", "sequence": translation, "k": 2, "expect": 2,
            "then": [{"key": "0.0", "sequence": win1, "k": 2}, {"key": "0.1", "sequence": win2, "k": 2}],
        }]]
        assert len(win1) == 650 and win1.startswith(sub1)  # feature + 250 residues of context

    @staticmethod
    def _two_gene_bgc(mock_mobilome: MobilomeContext) -> tuple[ConsolidatedBGC, dict[str, Any]]:
        """G1 holds one A domain, G2 holds two; the proteins carry each domain at a known place."""
        sub1, sub2, sub3 = "A" * 400, "C" * 400, "D" * 400
        prot1 = "M" + sub1 + "K" * 300
        prot2 = "M" + sub2 + "K" * 300 + sub3 + "W" * 300
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_TWO", scaffold="s", consensus_class="NRPS", consensus_tier="High",
            max_start=1, max_end=6000, tool_predictions=[], mobilome=mock_mobilome,
            genes=[
                GeneFeature(locus_tag="G1", start=1, end=3000, strand=1, is_core=True),
                GeneFeature(locus_tag="G2", start=3001, end=6000, strand=1, is_core=True),
            ],
        )
        domains = [
            _maspr_a_domain("G1_A1", "G1", sub1),
            _maspr_a_domain("G2_A1", "G2", sub2),
            _maspr_a_domain("G2_A2", "G2", sub3),
        ]
        win = {
            "G1": prot1[1 : 1 + 400 + 250],
            "G2a": prot2[1 : 1 + 400 + 250],
            "G2b": prot2[701 : 701 + 400 + 250],
        }
        harvest = protein_harvest({"G1": prot1, "G2": prot2})
        return bgc, {"prot1": prot1, "prot2": prot2, "domains": domains, "win": win, "harvest": harvest}

    def test_a_sample_takes_one_driver_process_and_asks_only_the_windows_a_mismatch_needs(
        self, mock_mobilome, tmp_path: Path
    ):
        """T194: G1's protein answers with the one A domain Chemical Structure isolated, so its window is never asked;
        G2's answers with one where two were isolated, so both its windows are, in the same process."""
        bgc, d = self._two_gene_bgc(mock_mobilome)
        win = d["win"]
        runner, client = _maspr_runner(
            {
                d["prot1"]: [["Val"]], win["G1"]: [["Orn"]],              # the window would answer otherwise
                d["prot2"]: [["Leu"]], win["G2a"]: [["Phe"]], win["G2b"]: [["Orn"]],
            },
            tmp_path, k=1,
        )
        runner.prepare([(bgc, d["domains"])], d["harvest"])
        assert client.runs == 1
        assert client.batches == [[d["prot1"], d["prot2"], win["G2a"], win["G2b"]]]  # win["G1"] never asked
        assert [(row["sequence"] == d["prot1"], len(row.get("then", []))) for row in client.requests[0][:1]] == [(True, 1)]
        out = runner.predict(bgc, d["domains"], antismash_data=d["harvest"])
        assert [(x.predicted_substrate, x.metadata["maspr_query"]) for x in out] == [
            ("Val", "gene"), ("Phe", "window"), ("Orn", "window")
        ]
        assert client.runs == 1  # predict found everything it asked for already answered
        runner.prepare([(bgc, d["domains"])], d["harvest"])
        assert client.runs == 1  # nothing missing: no process

    @pytest.mark.parametrize(
        ("answer", "windows_asked"),
        [
            ("No A-domains found in the input sequence.", True),   # a refusal never matches
            ([], True),                                           # no A-domain ranked
            ([["Val"]], True),                                    # one where two were isolated
            ([["Val"], ["Leu"]], False),                          # exactly the two Chemical Structure isolated
            ([["Val"], ["Leu"], ["Orn"]], True),                  # three where two were isolated
        ],
    )
    def test_the_driver_and_the_runner_agree_on_when_a_window_is_needed(
        self, mock_mobilome, tmp_path: Path, answer, windows_asked: bool
    ):
        """The driver decides before the answer reaches the runner, and the runner decides again from
        the answer (`_whole_protein_rankings`): they must say the same, or a follow-up costs a second process."""
        bgc, d = self._two_gene_bgc(mock_mobilome)
        win = d["win"]
        gene2 = [x for x in d["domains"] if x.locus_tag == "G2"]
        runner, client = _maspr_runner(
            {d["prot2"]: answer, win["G2a"]: [["Phe"]], win["G2b"]: [["Orn"]]}, tmp_path, k=1
        )
        out = runner.predict(bgc, gene2, antismash_data=d["harvest"])
        asked = {seq for seq, _k in client.calls}
        assert (win["G2a"] in asked, win["G2b"] in asked) == (windows_asked, windows_asked)
        assert client.runs == 1  # the safety net (`_ensure`) never had to start a process of its own
        if windows_asked:
            assert [x.predicted_substrate for x in out] == ["Phe", "Orn"]
        else:
            assert [x.predicted_substrate for x in out] == ["Val", "Leu"]

    def test_a_follow_up_the_driver_skipped_but_the_runner_needs_is_asked_alone_and_says_so(
        self, mock_mobilome, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ):
        """If the two tests ever disagree the answer is still right: the window goes in a process of its own."""
        bgc, d = self._two_gene_bgc(mock_mobilome)
        win = d["win"]
        gene2 = [x for x in d["domains"] if x.locus_tag == "G2"]
        client = FakeMasprClient(
            {d["prot2"]: [["Val"]], win["G2a"]: [["Phe"]], win["G2b"]: [["Orn"]]}, skip_follow_ups=True
        )
        runner = MasprRunner(k=1, root=tmp_path, driver=client, smiles_table=MASPR_SMILES)
        with caplog.at_level(logging.WARNING, logger="funsuite.chemical_structure"):
            out = runner.predict(bgc, gene2, antismash_data=d["harvest"])
        assert [x.predicted_substrate for x in out] == ["Phe", "Orn"]
        assert client.batches == [[d["prot2"]], [win["G2a"], win["G2b"]]]  # the second process is the cost
        assert any("not in the prepared batch" in r.getMessage() for r in caplog.records)

    def test_the_plan_is_one_query_per_distinct_gene_with_its_windows_as_follow_ups(
        self, mock_mobilome, tmp_path: Path
    ):
        bgc, d = self._two_gene_bgc(mock_mobilome)
        win = d["win"]
        runner, client = _maspr_runner({d["prot1"]: [["Val"]]}, tmp_path, k=1)
        overlapping = bgc.model_copy(update={"consolidated_id": "BGC_TWO_COPY"})  # overlapping BGCs share their genes
        plan = runner._plan([(bgc, d["domains"]), (overlapping, d["domains"])], d["harvest"])
        assert plan == [
            MasprQuery(d["prot1"], 1, (win["G1"],)),
            MasprQuery(d["prot2"], 2, (win["G2a"], win["G2b"])),
        ]
        # what is answered is left out: G1 matched (its window is never needed), G2's window is asked outright
        runner.prepare([(bgc, [x for x in d["domains"] if x.locus_tag == "G1"])], d["harvest"])
        assert runner._plan([(bgc, d["domains"])], d["harvest"]) == [MasprQuery(d["prot2"], 2, (win["G2a"], win["G2b"]))]
        # no protein in the harvest: the domain's own slice is asked outright, there is nothing to compare it with
        fresh, _ = _maspr_runner({}, tmp_path, k=1)
        assert fresh._plan([(bgc, d["domains"][:1])], None) == [MasprQuery("A" * 400)]

    def test_a_window_that_is_the_whole_protein_is_answered_once_in_the_one_process(self, mock_mobilome, tmp_path: Path):
        """A domain at the start of a short protein has a window that covers all of it: upstream is called
        once with that sequence (as the parent), and the follow-up is answered from the same answer."""
        sub = "A" * 100
        protein = sub + "K" * 100  # window = feature + 250 residues, clipped at the end = the protein
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_W", scaffold="s", consensus_class="NRPS", consensus_tier="High",
            max_start=1, max_end=2000, tool_predictions=[], mobilome=mock_mobilome,
            genes=[GeneFeature(locus_tag="G1", start=1, end=2000, strand=1, is_core=True)],
        )
        runner, client = _maspr_runner({protein: [["Val"], ["Leu"]]}, tmp_path, k=1)
        (out,) = runner.predict(bgc, [_maspr_a_domain("G1_A1", "G1", sub)], antismash_data=protein_harvest({"G1": protein}))
        assert client.batches == [[protein]]  # one process, one call of upstream's route
        assert client.requests[0][0]["then"] == [{"key": "0.0", "sequence": protein, "k": 1}]
        # the retry sees the same two A-domains as the whole protein did: nothing is attributed (as before T194)
        assert out.predicted_substrate is None
        assert "found 2 A-domain(s) in the window sequence" in out.metadata["maspr_note"]

    def test_a_query_with_follow_ups_must_say_how_many_a_domains_it_expects(self):
        with pytest.raises(ValueError, match="how many A-domains it expects"):
            MasprQuery("AAA", then=("AA",))
        assert query_payload([MasprQuery("AAA"), MasprQuery("BB", 2, ("B",))], 4) == [
            {"key": "0", "sequence": "AAA", "k": 4},
            {"key": "1", "sequence": "BB", "k": 4, "expect": 2, "then": [{"key": "1.0", "sequence": "B", "k": 4}]},
        ]

    def test_window_flank_is_configurable_and_clipped_at_the_protein_end(self, mock_mobilome, tmp_path: Path):
        sub = "A" * 100
        translation = "M" + sub + "K" * 40
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_F", scaffold="s", consensus_class="NRPS", consensus_tier="High",
            max_start=1, max_end=500, tool_predictions=[], mobilome=mock_mobilome,
            genes=[GeneFeature(locus_tag="G1", start=1, end=500, strand=1, is_core=True)],
        )
        harvest = protein_harvest({"G1": translation})
        # flank 25 -> window is feature + 25; the gene query returns 2 while Chemical Structure isolated 1
        runner, client = _maspr_runner({translation: [["Val"], ["Leu"]], translation[1:126]: [["Orn"]]}, tmp_path, k=1)
        runner.flank = 25
        (out,) = runner.predict(bgc, [_maspr_a_domain("G1_A1", "G1", sub)], antismash_data=harvest)
        assert out.predicted_substrate == "Orn" and out.metadata["maspr_flank"] == 25
        assert client.calls[-1][0] == translation[1:126]  # feature + 25 residues, nothing more
        # flank larger than the remaining protein is clipped, never an IndexError
        runner2, client2 = _maspr_runner({translation: [["Val"], ["Leu"]], translation[1:]: [["Gly"]]}, tmp_path, k=1)
        runner2.flank = 10_000
        (out2,) = runner2.predict(bgc, [_maspr_a_domain("G1_A1", "G1", sub)], antismash_data=harvest)
        assert out2.predicted_substrate == "Gly"
        assert client2.calls[-1][0] == translation[1:]

    def test_the_protein_comes_from_the_antismash_harvest(self, mock_mobilome, tmp_path: Path):
        """The consolidated gene carries no translation (decision 34), so the harvested parent CDS is what MASPR is sent."""
        sub = "A" * 400
        protein = "M" + sub + "K" * 300
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_P", scaffold="s", consensus_class="NRPS", consensus_tier="High",
            max_start=1, max_end=3000, tool_predictions=[], mobilome=mock_mobilome,
            genes=[GeneFeature(locus_tag="G1", start=1, end=3000, strand=1, is_core=True)],
        )
        runner, client = _maspr_runner({protein: [["Val", "Leu"]]}, tmp_path, k=2)
        harvest = {"G1": [{"domain_type": "A", "domain_id": "G1_A1", "protein": protein}]}
        (out,) = runner.predict(bgc, [_maspr_a_domain("G1_A1", "G1", sub)], antismash_data=harvest)
        assert out.predicted_substrate == "Val" and out.metadata["maspr_query"] == "gene"
        assert client.calls == [(protein, 2)]
        # the protein is read from the harvest, never copied onto the record it would bloat
        assert "protein" not in out.metadata

    def test_uncallable_domains_stay_null_with_the_reason(self, mock_mobilome, tmp_path: Path):
        translation = "M" + "A" * 400
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_U", scaffold="s", consensus_class="NRPS", consensus_tier="High",
            max_start=1, max_end=3000, tool_predictions=[], mobilome=mock_mobilome,
            genes=[
                GeneFeature(locus_tag="NOSEQ", start=1, end=1000, strand=1, is_core=True),
                GeneFeature(locus_tag="ERR", start=1001, end=2000, strand=1, is_core=True),
                GeneFeature(locus_tag="TWO", start=2001, end=3000, strand=1, is_core=True),
            ],
        )
        runner, _client = _maspr_runner({translation: [["Val"], ["Leu"]]}, tmp_path)
        out = runner.predict(bgc, [
            _maspr_a_domain("NOSEQ_A1", "NOSEQ"),                 # nothing to send
            _maspr_a_domain("ERR_A1", "ERR", "NONE"),             # server: no A-domain found
            _maspr_a_domain("TWO_A1", "TWO", translation),        # 2 found, 1 isolated, no distinct slice
        ], antismash_data=protein_harvest({"ERR": "NONE", "TWO": translation}))
        assert all(d.predicted_substrate is None and d.method == METHOD_NOT_COMPUTED for d in out)
        assert all(d.tool == STACHELHAUS_NN_TOOL for d in out)  # never credited to MASPR
        notes = {d.domain_id: d.metadata["maspr_note"] for d in out}
        assert notes["NOSEQ_A1"] == "no protein sequence for NOSEQ"
        assert notes["ERR_A1"] == "No A-domains found in the input sequence."  # upstream's text, verbatim
        assert "found 2 A-domain(s) in TWO, Chemical Structure isolated 1" in notes["TWO_A1"]
        assert "no sequence to retry with" in notes["TWO_A1"]
        assert [w["domain_id"] for w in runner.warnings] == ["NOSEQ_A1", "ERR_A1", "TWO_A1"]

    def test_at_domains_and_empty_input_are_untouched(self, mock_nrps_bgc, tmp_path: Path):
        runner, client = _maspr_runner({}, tmp_path)
        at = _maspr_a_domain("X_AT1", "X", domain_type="AT", predicted_substrate="Malonyl-CoA", tool="antiSMASH_PKSPredictor")
        assert runner.predict(mock_nrps_bgc, [at]) == [at]
        assert runner.predict(mock_nrps_bgc, []) == []
        assert client.calls == []
        assert runner.extract_features(mock_nrps_bgc) == []
        assert runner.name == MASPR_TOOL

    def test_a_label_outside_the_upstream_table_is_kept_but_flagged(self, mock_nrps_bgc, tmp_path: Path):
        gene1 = NRPS_GENE_PROTEINS["NRPS_GENE_1"]
        runner, _ = _maspr_runner({gene1: [["Dhpg"]]}, tmp_path)
        (out,) = runner.predict(
            mock_nrps_bgc, [_maspr_a_domain("NRPS_GENE_1_A1", "NRPS_GENE_1")], antismash_data=protein_harvest(NRPS_GENE_PROTEINS)
        )
        assert out.predicted_substrate == "Dhpg" and out.metadata["maspr_smiles"] is None
        assert "substrate_smiles.py" in runner.warnings[0]["message"]

    def test_k_must_be_positive_and_close_is_safe_for_an_injected_driver(self, tmp_path: Path):
        with pytest.raises(ValueError, match="k must be >= 1"):
            MasprRunner(k=0, root=tmp_path, driver=FakeMasprClient({}))
        with pytest.raises(ValueError, match="flank must be >= 0"):
            MasprRunner(flank=-1, root=tmp_path, driver=FakeMasprClient({}))
        runner, client = _maspr_runner({"S": [["Val"]]}, tmp_path)
        assert runner._query("S") == [["Val"]]
        runner.close()
        assert runner._answers == {}  # close forgets the sample's answers
        assert runner.driver() is client  # an injected driver is never replaced by a real one

    def test_process_sample_engine_maspr_end_to_end(self, tmp_path: Path, monkeypatch, mock_nrps_bgc, mock_terpene_bgc):
        gene1, gene2 = NRPS_GENE_PROTEINS.values()
        with_protein_harvest(monkeypatch, protein_harvest(NRPS_GENE_PROTEINS, mock_nrps_bgc))
        runner, _ = _maspr_runner({gene1: [["Val", "Leu"]], gene2: [["Phe", "Leu"]]}, tmp_path)
        report_in = ConsolidatedSampleReport(
            sample_id="S_MASPR", created_at="2026-09-23T00:00:00Z", bgcs=[mock_nrps_bgc, mock_terpene_bgc]
        )
        in_file = tmp_path / "fungi_bgc_consolidated.json"
        in_file.write_text(report_in.model_dump_json(), encoding="utf-8")
        out_file = tmp_path / "chemical_structure" / "chemical_structure.json"

        predictor = ChemicalStructurePredictor(maspr=runner)
        report = predictor.process_sample(
            input_path=in_file, output_path=out_file, engine="maspr", skip_raichu=True, skip_bgc_map=True
        )
        nrps = next(p for p in report.predictions if p.bgc_id == "BGC_001_scaffold_1")
        assert nrps.predicted_monomer_sequence == ["Val", "Phe"]
        assert {d.tool for d in nrps.a_domains} == {MASPR_TOOL}
        assert {d.method for d in nrps.a_domains} == {runner.method_label}
        assert {d.confidence for d in nrps.a_domains} == {None}
        assert nrps.predicted_structure_smiles is None  # no RAIChU with --engine maspr
        assert nrps.metadata["tools_executed"] == [STACHELHAUS_NN_TOOL, MASPR_TOOL]
        assert f"{MASPR_TOOL} ({runner.version})" in report.metadata["tools"]
        assert not any(t.startswith("RAIChU") for t in report.metadata["tools"])
        assert report.metadata["maspr"] == {"k": 3, "flank": 250, "commit": runner.version, "warnings": []}
        # BGC-MAP scores a RAIChU SMILES; this engine makes none and does not gate it, so the
        # report must not name it as the method that ran.
        assert report.metadata["bgc_map_method"] == METHOD_NOT_COMPUTED
        assert report.metadata["bgc_map_skipped"] is True
        tsv = (tmp_path / "chemical_structure" / "stachelhaus_nn_predictions.tsv").read_text(encoding="utf-8")
        assert tsv.count(f"upstream:maspr@{runner.version}") == 2
        assert json.loads(out_file.read_text(encoding="utf-8"))["metadata"]["engine"] == "maspr"

    def test_external_predictions_are_not_re_queried_or_overwritten(self, mock_nrps_bgc, tmp_path: Path):
        """--maspr-output is applied first under every engine, including `maspr` itself."""
        gene2 = NRPS_GENE_PROTEINS["NRPS_GENE_2"]
        runner, client = _maspr_runner({gene2: [["Leu", "Val"]]}, tmp_path, k=2)
        supplied = _maspr_a_domain(
            "NRPS_GENE_1_A1", "NRPS_GENE_1", predicted_substrate="Orn", confidence=0.9,
            tool="external_predictions", method=None,
        )
        uncalled = _maspr_a_domain("NRPS_GENE_2_A1", "NRPS_GENE_2")
        out = runner.predict(mock_nrps_bgc, [supplied, uncalled], antismash_data=protein_harvest(NRPS_GENE_PROTEINS))
        assert (out[0].predicted_substrate, out[0].tool, out[0].confidence) == ("Orn", "external_predictions", 0.9)
        assert out[1].predicted_substrate == "Leu" and out[1].tool == MASPR_TOOL
        assert [c[0] for c in client.calls] == [gene2]  # the supplied domain's gene is never queried

    def test_a_retry_that_returns_several_a_domains_is_refused(self, mock_mobilome, tmp_path: Path):
        """A window that upstream splits into several A-domains cannot be attributed; nothing is guessed."""
        sub = "A" * 100
        protein = "M" + sub + "K" * 300
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_MULTI", scaffold="s", consensus_class="NRPS", consensus_tier="High",
            max_start=1, max_end=2000, tool_predictions=[], mobilome=mock_mobilome,
            genes=[GeneFeature(locus_tag="G1", start=1, end=2000, strand=1, is_core=True)],
        )
        window = protein[1 : 1 + 100 + 250]
        runner, _ = _maspr_runner({protein: [["Val"], ["Leu"]], window: [["Val"], ["Leu"]]}, tmp_path, k=1)
        (out,) = runner.predict(bgc, [_maspr_a_domain("G1_A1", "G1", sub)], antismash_data=protein_harvest({"G1": protein}))
        assert out.predicted_substrate is None and out.method == METHOD_NOT_COMPUTED
        assert "found 2 A-domain(s) in the window sequence" in out.metadata["maspr_note"]
        assert "expected exactly 1" in out.metadata["maspr_note"]

    def test_a_retry_refused_by_upstream_keeps_upstreams_reason(self, mock_mobilome, tmp_path: Path):
        """The commonest real uncalled path: the gene answer did not match and the retry is refused."""
        sub = "A" * 100
        protein = "M" + sub + "K" * 300
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_REJ", scaffold="s", consensus_class="NRPS", consensus_tier="High",
            max_start=1, max_end=2000, tool_predictions=[], mobilome=mock_mobilome,
            genes=[GeneFeature(locus_tag="G1", start=1, end=2000, strand=1, is_core=True)],
        )
        # the gene answers 2 while Chemical Structure isolated 1, and the window query is refused
        runner, _ = _maspr_runner({protein: [["Val"], ["Leu"]]}, tmp_path, k=1)
        (out,) = runner.predict(bgc, [_maspr_a_domain("G1_A1", "G1", sub)], antismash_data=protein_harvest({"G1": protein}))
        assert out.predicted_substrate is None and out.method == METHOD_NOT_COMPUTED
        assert "No A-domains found" in out.metadata["maspr_note"]
        assert runner.warnings[0]["domain_id"] == "G1_A1"

    def test_without_any_protein_the_bare_antismash_feature_is_sent(self, mock_mobilome, tmp_path: Path):
        """Third query mode: the harvest has no protein for the gene, so only the feature exists. A ``translation`` key in
        the gene's ``annotations`` is not a protein: no producer writes one (decision 34: the field holds CoreFinder's
        labels only), and since T356 nothing reads one either."""
        sub = "A" * 120
        hand_filled = "M" + sub + "K" * 300
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_BARE", scaffold="s", consensus_class="NRPS", consensus_tier="High",
            max_start=1, max_end=2000, tool_predictions=[], mobilome=mock_mobilome,
            genes=[GeneFeature(locus_tag="G1", start=1, end=2000, strand=1, is_core=True,
                               annotations={"translation": hand_filled})],
        )
        runner, client = _maspr_runner({sub: [["Orn", "Val"]], hand_filled: [["Phe"]]}, tmp_path, k=2)
        (out,) = runner.predict(bgc, [_maspr_a_domain("G1_A1", "G1", sub)])
        assert out.predicted_substrate == "Orn"
        assert out.metadata["maspr_query"] == "domain" and out.metadata["maspr_flank"] is None
        assert client.calls == [(sub, 2)]  # the feature itself, no protein to widen it with
        assert not hasattr(StachelhausNnRunner, "_extract_gene_translation")
        assert not hasattr(MasprRunner, "_gene_protein")

    def test_the_runner_builds_its_driver_from_the_environment_and_the_run_budget(
        self, mock_nrps_bgc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """The production path: no injected driver, so one is made from the env, threads, budget and run log."""
        import funsuite_bgc_np.chemical_structure as chemical_structure_mod
        from funsuite_bgc_np.reporting import TimeLimit

        env = tmp_path / "env"
        (env / "bin").mkdir(parents=True)
        (env / "bin" / "python").write_text("", encoding="utf-8")
        lines: list[str] = []
        budget = TimeLimit.fixed("the MASPR driver", 60, "test")
        runner = MasprRunner(
            k=1, root=tmp_path, env=env, smiles_table=MASPR_SMILES, threads=4, time_limit=budget, on_line=lines.append
        )
        driver = runner.driver()
        assert isinstance(driver, MasprDriver)
        assert runner.driver() is driver  # made once
        assert (driver.root, driver.python, driver.threads) == (tmp_path.resolve(), env / "bin" / "python", 4)
        assert driver.time_limit is budget and driver.on_line == lines.append and driver.log is chemical_structure_mod.logger
        # it answers through the (here patched) process: nothing else is started
        gene1, gene2 = NRPS_GENE_PROTEINS.values()
        answers = {gene1: [["Val"]], gene2: [["Leu"]]}
        harvest = protein_harvest(NRPS_GENE_PROTEINS, mock_nrps_bgc)
        with patch.object(MasprDriver, "ask", side_effect=lambda queries, k: {q.sequence: answers[q.sequence] for q in queries}) as run:
            out = runner.predict(
                mock_nrps_bgc, StachelhausNnRunner().extract_features(mock_nrps_bgc, antismash_data=harvest), antismash_data=harvest
            )
        assert [d.predicted_substrate for d in out] == ["Val", "Leu"]
        run.assert_called_once()  # one driver process for the whole BGC

    def test_a_gene_shared_by_overlapping_bgcs_is_queried_once(self, tmp_path: Path, monkeypatch, mock_nrps_bgc, mock_mobilome):
        """Consolidated BGCs overlap; the driver must not re-query or duplicate a shared gene."""
        overlapping = mock_nrps_bgc.model_copy(update={"consolidated_id": "BGC_001_copy"})
        gene1, gene2 = NRPS_GENE_PROTEINS.values()
        with_protein_harvest(monkeypatch, protein_harvest(NRPS_GENE_PROTEINS, mock_nrps_bgc))
        runner, client = _maspr_runner({gene1: [["Val"]], gene2: [["Leu"]]}, tmp_path, k=1)
        report_in = ConsolidatedSampleReport(
            sample_id="S_DUP", created_at="2026-09-23T00:00:00Z", bgcs=[mock_nrps_bgc, overlapping]
        )
        in_file = tmp_path / "fungi_bgc_consolidated.json"
        in_file.write_text(report_in.model_dump_json(), encoding="utf-8")
        result = predict_sample_with_maspr(in_file, runner=runner)
        ids = [r["domain_id"] for r in result["predictions"]]
        assert ids == sorted(set(ids)) == ["NRPS_GENE_1_A1", "NRPS_GENE_2_A1"]
        assert [c[0] for c in client.calls] == [gene1, gene2]  # two genes, two queries, not four
        assert client.batches == [[gene1, gene2]]  # and one driver process for the sample

    def test_engine_maspr_never_reaches_raichu_through_the_ripp_branch(self, tmp_path: Path, mock_mobilome, monkeypatch):
        """--engine maspr gates only `maspr`, so no code path may call RAIChU (pre-flight contract)."""
        import funsuite_bgc_np.chemical_structure as chemical_structure_mod

        ripp = ConsolidatedBGC(
            consolidated_id="BGC_RIPP", scaffold="s", consensus_class="RiPP", consensus_tier="High",
            max_start=1, max_end=2000, tool_predictions=[], mobilome=mock_mobilome,
            genes=[GeneFeature(locus_tag="RIPP_1", start=1, end=2000, strand=1, is_core=True)],
        )
        gbk = tmp_path / "region.gbk"
        gbk.write_text("LOCUS dummy\n//\n", encoding="utf-8")
        monkeypatch.setattr(chemical_structure_mod.ChemicalStructurePredictor, "_find_bgc_genbank", staticmethod(lambda *a, **k: gbk))
        monkeypatch.setattr(chemical_structure_mod, "_require_raichu", lambda: (_ for _ in ()).throw(AssertionError("RAIChU must not run")))

        runner, _ = _maspr_runner({}, tmp_path)
        pred = ChemicalStructurePredictor(maspr=runner).predict_bgc(ripp, engine="maspr", skip_bgc_map=True)
        assert pred.status == TractabilityGate.STATUS_RIPP
        assert pred.predicted_structure_smiles is None  # nothing invented, nothing crashed
        assert pred.method is None

    def _maspr_sample(self, tmp_path: Path, bgcs: list[ConsolidatedBGC]) -> Path:
        report_in = ConsolidatedSampleReport(sample_id="S_ROUTE", created_at="2026-10-08T00:00:00Z", bgcs=bgcs)
        in_file = tmp_path / "fungi_bgc_consolidated.json"
        in_file.write_text(report_in.model_dump_json(), encoding="utf-8")
        return in_file

    def test_engine_maspr_asks_only_the_cores_the_route_allows(
        self, tmp_path: Path, monkeypatch, real_routing, mock_nrps_bgc, mock_hybrid_bgc
    ):
        """T233: MASPR is asked about the NRPS line that passed G1, G3, G4 and G6 (its calls are what gate G5 reads, so the route
        counts them: decision D17) and about nothing else. T237: a fused PKS-NRPS routes B_HOMOLOGY, but the NRPS module of its
        protein is an A_PARTIAL contribution, so MASPR is asked about that module's A domain (and the record keeps its call,
        flagged low confidence, with no structure); a gene no routing tool named a core is never asked."""
        gene1, gene2 = NRPS_GENE_PROTEINS.values()
        fused = "MKLLV...FUSED_PKS_NRPS_SEQ..."
        with_protein_harvest(
            monkeypatch, protein_harvest({**NRPS_GENE_PROTEINS, "HYB_GENE_1": fused}, mock_nrps_bgc, mock_hybrid_bgc)
        )
        runner, client = _maspr_runner({gene1: [["Val", "Leu"]], gene2: [["Phe", "Leu"]], fused: [["Pro", "Ala"]]}, tmp_path)
        # the evidence a real run would read: the NRPS line of the first BGC, a fused PKS-NRPS protein in the second
        with_evidence(
            monkeypatch,
            {
                "BGC_001_scaffold_1": nrps_line("NRPS_GENE_1", "NRPS_GENE_2"),
                "BGC_003_scaffold_1": [core("HYB_GENE_1", "AS:NRPS", "AS:T1PKS")],
            },
        )
        report = ChemicalStructurePredictor(maspr=runner).process_sample(
            input_path=self._maspr_sample(tmp_path, [mock_nrps_bgc, mock_hybrid_bgc]),
            output_path=tmp_path / "chemical_structure" / "chemical_structure.json",
            engine="maspr", skip_raichu=True, skip_bgc_map=True,
        )
        nrps = next(p for p in report.predictions if p.bgc_id == "BGC_001_scaffold_1")
        hybrid = next(p for p in report.predictions if p.bgc_id == "BGC_003_scaffold_1")
        assert nrps.structure_route == "A_ASSEMBLE" and nrps.predicted_monomer_sequence == ["Val", "Phe"]
        assert {d.tool for d in nrps.a_domains} == {MASPR_TOOL}
        assert hybrid.structure_route == "B_HOMOLOGY" and hybrid.predicted_structure_smiles is None
        assert [d.domain_id for d in hybrid.a_domains] == ["HYB_GENE_1_A1"]  # the A domain of the NRPS module; the PKS_AT is not kept
        (module,) = hybrid.a_domains
        assert (module.predicted_substrate, module.tool) == ("Pro", MASPR_TOOL) and module.metadata["low_confidence"] is True
        assert hybrid.metadata["tools_executed"] == ["Stachelhaus-NN", MASPR_TOOL] and hybrid.metadata["engine"] == "maspr"
        # one process, three genes: the NRPS line and the NRPS module of the fused protein
        assert [c[0] for c in client.calls] == [gene1, gene2, fused] and client.batches == [[gene1, gene2, fused]]

    def test_engine_maspr_asks_the_nrps_like_core_of_a_partial_locus_and_flags_the_call(
        self, tmp_path: Path, monkeypatch, real_routing, mock_nrps_bgc
    ):
        gene1, gene2 = NRPS_GENE_PROTEINS.values()
        with_protein_harvest(monkeypatch, protein_harvest(NRPS_GENE_PROTEINS, mock_nrps_bgc))
        runner, client = _maspr_runner({gene1: [["Val", "Leu"]], gene2: [["Phe", "Leu"]]}, tmp_path)
        with_evidence(monkeypatch, [nrps_like("NRPS_GENE_1")])
        report = ChemicalStructurePredictor(maspr=runner).process_sample(
            input_path=self._maspr_sample(tmp_path, [mock_nrps_bgc]),
            output_path=tmp_path / "chemical_structure" / "chemical_structure.json",
            engine="maspr", skip_raichu=True, skip_bgc_map=True,
        )
        (record,) = report.predictions
        assert record.structure_route == "A_PARTIAL" and record.predicted_structure_smiles is None and record.predicted_monomer_sequence == []
        assert [d.locus_tag for d in record.a_domains] == ["NRPS_GENE_1"] and record.a_domains[0].predicted_substrate == "Val"
        assert record.a_domains[0].metadata["low_confidence"] is True
        assert [c[0] for c in client.calls] == [gene1]  # the second gene is no core: MASPR never saw it

    def test_the_standalone_command_and_engine_maspr_ask_the_same_proteins(
        self, tmp_path: Path, monkeypatch, real_routing, mock_nrps_bgc
    ):
        gene1, gene2 = NRPS_GENE_PROTEINS.values()
        with_protein_harvest(monkeypatch, protein_harvest(NRPS_GENE_PROTEINS, mock_nrps_bgc))
        with_evidence(monkeypatch, [])  # unused by the standalone command, which harvests through with_harvest
        from routing_testkit import with_harvest

        with_harvest(monkeypatch, nrps_line("NRPS_GENE_1", "NRPS_GENE_2"))
        runner, client = _maspr_runner({gene1: [["Val", "Leu"]], gene2: [["Phe", "Leu"]]}, tmp_path / "standalone")
        in_file = self._maspr_sample(tmp_path, [mock_nrps_bgc])
        standalone = predict_sample_with_maspr(in_file, runner=runner)
        assert [r["domain_id"] for r in standalone["predictions"]] == ["NRPS_GENE_1_A1", "NRPS_GENE_2_A1"]
        runner2, client2 = _maspr_runner({gene1: [["Val", "Leu"]], gene2: [["Phe", "Leu"]]}, tmp_path / "structure")
        with_evidence(monkeypatch, nrps_line("NRPS_GENE_1", "NRPS_GENE_2"))
        ChemicalStructurePredictor(maspr=runner2).process_sample(
            input_path=in_file, output_path=tmp_path / "s" / "chemical_structure.json", engine="maspr", skip_raichu=True, skip_bgc_map=True
        )
        assert [c[0] for c in client.calls] == [c[0] for c in client2.calls]

    def test_ensemble_never_starts_maspr(self, tmp_path: Path, mock_nrps_bgc):
        report_in = ConsolidatedSampleReport(sample_id="S", created_at="2026-09-23T00:00:00Z", bgcs=[mock_nrps_bgc])
        in_file = tmp_path / "fungi_bgc_consolidated.json"
        in_file.write_text(report_in.model_dump_json(), encoding="utf-8")
        predictor = ChemicalStructurePredictor()
        with patch.object(MasprRunner, "driver", side_effect=AssertionError("MASPR must not run")):
            report = predictor.process_sample(
                input_path=in_file, output_path=tmp_path / "out.json", engine="ensemble",
                skip_raichu=True, skip_bgc_map=True, skip_ripp=True,
            )
        assert report.metadata["maspr"] is None
        assert MASPR_TOOL not in report.predictions[0].metadata["tools_executed"]

    def test_standalone_driver_writes_the_external_predictions_format(
        self, tmp_path: Path, monkeypatch, mock_nrps_bgc, mock_hybrid_bgc, mock_terpene_bgc
    ):
        gene1, gene2 = NRPS_GENE_PROTEINS.values()
        with_protein_harvest(monkeypatch, protein_harvest(NRPS_GENE_PROTEINS, mock_nrps_bgc))
        runner, client = _maspr_runner({gene1: [["Val", "Leu"]], gene2: [["Leu", "Val"]]}, tmp_path)
        # T233: a fused PKS-NRPS is bypassed (B_HOMOLOGY) and sends MASPR nothing; this stand-in is an NRPS whose only
        # gene has no protein in the harvest, so MASPR cannot call its A domain
        untranslated = mock_hybrid_bgc.model_copy(update={"consensus_class": "NRPS"})
        report_in = ConsolidatedSampleReport(
            sample_id="S_DRV", created_at="2026-09-23T00:00:00Z",
            bgcs=[mock_nrps_bgc, untranslated, mock_terpene_bgc],
        )
        sample = tmp_path / "sample" / "consolidated"
        sample.mkdir(parents=True)
        in_file = sample / "fungi_bgc_consolidated.json"
        in_file.write_text(report_in.model_dump_json(), encoding="utf-8")
        out_json = tmp_path / "sample" / "chemical_structure" / "maspr_predictions.json"

        result = predict_sample_with_maspr(in_file, out_json, runner=runner)
        assert result["tool"] == MASPR_TOOL and result["method"] == runner.method_label
        assert result["upstream"]["commit"] == runner.version and result["k"] == 3
        assert result["flank"] == runner.flank
        assert [r["domain_id"] for r in result["predictions"]] == ["NRPS_GENE_1_A1", "NRPS_GENE_2_A1"]
        assert result["predictions"][0]["substrate"] == "Val" and result["predictions"][0]["confidence"] is None
        assert result["predictions"][0]["smiles"] == MASPR_SMILES["Val"]
        assert result["predictions"][0]["method"] == runner.method_label
        # the hybrid A domain has no protein: uncalled, kept out of `predictions`
        assert [u["domain_id"] for u in result["uncalled"]] == ["HYB_GENE_1_A1"]
        # T774: `funsuite maspr` reads the GenBank BGC Mining wrote beside the report too (here there is none), so the note says why
        assert result["uncalled"][0]["note"] == (
            "no protein sequence for HYB_GENE_1: the antiSMASH harvest holds none and fungi_bgc_consolidated.gbk could not be read "
            "(OSError: fungi_bgc_consolidated.gbk is not there): MASPR was not asked about it"
        )
        assert len(client.calls) == 2  # the terpene BGC is bypassed and never queried
        assert len(client.batches) == 1  # the whole sample went in one driver process
        saved = json.loads(out_json.read_text(encoding="utf-8"))
        assert saved["predictions"] == result["predictions"]

        # ...and the JSON feeds an ensemble run through --maspr-output with its provenance intact
        # (including MASPR's own ranking and SMILES, which the round-trip must not drop)
        pred = ChemicalStructurePredictor().predict_bgc(
            mock_nrps_bgc, maspr_file=out_json, engine="ensemble", skip_raichu=True, skip_bgc_map=True
        )
        assert [(d.predicted_substrate, d.tool, d.method) for d in pred.a_domains] == [
            ("Val", MASPR_TOOL, runner.method_label), ("Leu", MASPR_TOOL, runner.method_label)
        ]
        assert pred.a_domains[0].metadata["maspr_ranking"] == ["Val", "Leu"]
        assert pred.a_domains[0].metadata["smiles"] == MASPR_SMILES["Val"]  # the file's column name
        assert pred.a_domains[0].metadata["maspr_query"] == "gene"
        hyb = ChemicalStructurePredictor().predict_bgc(
            untranslated, maspr_file=out_json, engine="ensemble", skip_raichu=True, skip_bgc_map=True
        )
        a_dom = next(d for d in hyb.a_domains if d.domain_type == "A")
        assert a_dom.tool != MASPR_TOOL  # an uncalled domain is left to the other producers


    def test_standalone_driver_asks_only_the_proteins_the_route_allows(
        self, tmp_path: Path, monkeypatch, real_routing, mock_nrps_bgc, mock_terpene_bgc
    ):
        """T233 (T204's rule retired): `funsuite maspr` asks the router `funsuite chemical-structure` asks. A cluster whose evidence is an
        iterative PKS routes B_HOMOLOGY and has no A domain to ask; a fused PKS-NRPS routes B_HOMOLOGY too, but the NRPS module
        of its protein is an A_PARTIAL contribution, so its A domain is asked (T237), unless the locus is class-only (B_CLASS)."""
        from routing_testkit import with_harvest

        gene1, gene2 = NRPS_GENE_PROTEINS.values()
        with_protein_harvest(monkeypatch, protein_harvest(NRPS_GENE_PROTEINS, mock_nrps_bgc))
        answers = {gene1: [["Val", "Leu"]], gene2: [["Leu", "Val"]]}

        def run(cores: list, name: str):
            with_harvest(monkeypatch, cores)
            runner, client = _maspr_runner(answers, tmp_path / name)
            sample = tmp_path / name / "sample" / "consolidated"
            sample.mkdir(parents=True)
            report_in = ConsolidatedSampleReport(sample_id=name, created_at="2026-10-07T00:00:00Z", bgcs=[mock_nrps_bgc])
            in_file = sample / "fungi_bgc_consolidated.json"
            in_file.write_text(report_in.model_dump_json(), encoding="utf-8")
            result = predict_sample_with_maspr(in_file, sample.parent / "chemical_structure" / "maspr.json", runner=runner)
            return result, client

        iterative = [core("NRPS_GENE_1", "FB:HR-PKS"), core("NRPS_GENE_2", "FB:NR-PKS")]
        result, client = run(iterative, "iterative")
        assert result["predictions"] == [] and result["uncalled"] == [] and client.calls == []
        fused = [core("NRPS_GENE_1", "AS:NRPS", "AS:T1PKS"), core("NRPS_GENE_2", "AS:NRPS", "AS:T1PKS")]
        result, client = run(fused, "fused")
        assert [r["domain_id"] for r in result["predictions"]] == ["NRPS_GENE_1_A1", "NRPS_GENE_2_A1"] and len(client.calls) == 2
        # ... but not in a class-only locus (the design gives B_CLASS no A-domain call), nor beside a core of another kind
        result, client = run([*fused, core("TS_1", "FB:TC (Pyr4)", start=30000)], "class-only")
        assert result["predictions"] == [] and client.calls == []
        result, client = run(nrps_line("NRPS_GENE_1", "NRPS_GENE_2"), "control")
        assert [r["domain_id"] for r in result["predictions"]] == ["NRPS_GENE_1_A1", "NRPS_GENE_2_A1"]
        assert len(client.calls) == 2
        # an NRPS-like core of a partial locus is asked too; a gene that no routing tool named a core never is
        result, client = run([nrps_like("NRPS_GENE_1")], "partial")
        assert [r["domain_id"] for r in result["predictions"]] == ["NRPS_GENE_1_A1"]


class TestMasprCli:
    def test_structure_flags_and_maspr_commands_parse(self):
        parser = build_parser()
        args = parser.parse_args(["chemical-structure", "results/s", "--engine", "maspr", "--maspr-env", "/envs/m", "--maspr-k", "7", "--maspr-flank", "300"])
        assert (args.engine, args.maspr_env, args.maspr_k, args.maspr_flank) == ("maspr", "/envs/m", 7, 300)
        assert args.maspr_startup_timeout_removed is None  # hidden: only here to refuse an old command line
        assert args.timeout_min == 1440 and parser.parse_args(["maspr", "results/s"]).timeout_min == 1440
        assert parser.parse_args(["chemical-structure", "results/s"]).maspr_flank == 250
        args = parser.parse_args(["maspr", "results/s", "-o", "out.json", "--k", "4", "--maspr-env", "/envs/m"])
        assert (args.command, args.output_path, args.k, args.maspr_env) == ("maspr", "out.json", 4, "/envs/m")
        assert parser.parse_args(["bootstrap-maspr"]).command == "bootstrap-maspr"

    def test_funsuite_maspr_preflights_then_forwards_every_flag(self, tmp_path: Path, monkeypatch):
        """The command's own dispatch: the gate runs first, then the flags reach the driver."""
        sample = tmp_path / "s" / "consolidated"
        sample.mkdir(parents=True)
        (sample / "fungi_bgc_consolidated.json").write_text(
            ConsolidatedSampleReport(sample_id="s", created_at="2026-09-23T00:00:00Z", bgcs=[]).model_dump_json(),
            encoding="utf-8",
        )
        order: list[str] = []
        captured: dict[str, Any] = {}

        def fake_gate(tool, **kwargs):
            order.append(f"gate:{tool}")
            assert kwargs.get("auto_download") is False  # nothing is installed at run time

        def fake_driver(**kwargs):
            order.append("driver")
            captured.update(kwargs)
            return {"predictions": [], "uncalled": [], "warnings": [], "method": "upstream:maspr@abc"}

        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", fake_gate)
        monkeypatch.setattr("funsuite_bgc_np.cli.predict_sample_with_maspr", fake_driver)
        out = tmp_path / "out.json"
        rc = main([
            "maspr", str(tmp_path / "s"), "-o", str(out), "--k", "4", "--maspr-flank", "300",
            "--maspr-env", str(tmp_path / "env"), "--timeout-min", "45",
            "--antismash-dir", str(tmp_path / "as"), "--log-dir", str(tmp_path / "logs"),
        ])
        assert rc == 0
        assert order == ["gate:maspr", "driver"]  # pre-flight before any work
        assert (captured["k"], captured["flank"], captured["timeout_min"]) == (4, 300, 45.0)
        assert "startup_timeout" not in captured and "server_log" not in captured  # no server (T190)
        assert callable(captured["on_line"])  # the driver's output goes to the run log
        assert captured["output_path"] == out
        assert Path(captured["antismash_dir"]) == tmp_path / "as"
        # --maspr-env is exported so the health gate and the runner resolve the same environment
        assert os.environ["FUNSUITE_MASPR_ENV"] == str(tmp_path / "env")

    def test_funsuite_maspr_defaults_its_output_into_the_sample(self, tmp_path: Path, monkeypatch):
        sample = tmp_path / "s" / "consolidated"
        sample.mkdir(parents=True)
        (sample / "fungi_bgc_consolidated.json").write_text(
            ConsolidatedSampleReport(sample_id="s", created_at="2026-09-23T00:00:00Z", bgcs=[]).model_dump_json(),
            encoding="utf-8",
        )
        captured: dict[str, Any] = {}
        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *a, **k: None)
        monkeypatch.setattr(
            "funsuite_bgc_np.cli.predict_sample_with_maspr",
            lambda **kw: captured.update(kw) or {"predictions": [], "uncalled": [], "warnings": [], "method": "m"},
        )
        main(["maspr", str(tmp_path / "s"), "--log-dir", str(tmp_path / "logs")])
        assert captured["output_path"] == tmp_path / "s" / "chemical_structure" / "maspr_predictions.json"
        assert captured["k"] == 5 and captured["flank"] == 250  # upstream defaults

    def test_structure_engine_maspr_preflights_only_maspr(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        """The gate names the helper env; nothing is downloaded and no server is started."""
        sample = tmp_path / "s" / "consolidated"
        sample.mkdir(parents=True)
        (sample / "fungi_bgc_consolidated.json").write_text(
            ConsolidatedSampleReport(sample_id="s", created_at="2026-09-23T00:00:00Z", bgcs=[]).model_dump_json(),
            encoding="utf-8",
        )
        monkeypatch.delenv("FUNSUITE_MASPR_ENV", raising=False)
        monkeypatch.setenv("FUNSUITE_MASPR_DIR", str(tmp_path / "no-clone"))
        with (
            patch("funsuite_bgc_np.cli.ensure_tool_ready", side_effect=RuntimeError("Tool 'maspr' failed pre-flight")) as gate,
            pytest.raises(RuntimeError, match="maspr"),
        ):
            main(["chemical-structure", str(tmp_path / "s"), "--engine", "maspr", "--log-dir", str(tmp_path / "logs")])
        assert [c.args[0] for c in gate.call_args_list] == ["maspr"]

    @pytest.mark.parametrize("command", [["maspr"], ["chemical-structure", "--engine", "maspr"]])
    def test_the_retired_startup_timeout_is_refused_naming_what_replaced_it(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], command: list[str]
    ):
        """No server, so no start-up to wait for: refused, never read as an alias or ignored (T190)."""
        with patch("funsuite_bgc_np.cli.ensure_tool_ready") as gate, pytest.raises(SystemExit) as stop:
            main([*command[:1], str(tmp_path / "s"), *command[1:], "--maspr-startup-timeout", "120",
                  "--log-dir", str(tmp_path / "logs")])
        assert stop.value.code == 2
        err = capsys.readouterr().err
        assert "--maspr-startup-timeout" in err and "no longer runs a server" in err
        assert "--timeout-min" in err and "timeouts.maspr" in err and "timeouts.chemical_structure" in err
        gate.assert_not_called()  # nothing ran

    def test_structure_engine_maspr_passes_the_runner_no_server_setting(self, tmp_path: Path, monkeypatch):
        sample = tmp_path / "s" / "consolidated"
        sample.mkdir(parents=True)
        (sample / "fungi_bgc_consolidated.json").write_text(
            ConsolidatedSampleReport(sample_id="s", created_at="2026-10-06T00:00:00Z", bgcs=[]).model_dump_json(),
            encoding="utf-8",
        )
        made: dict[str, Any] = {}

        class RecordingRunner:
            def __init__(self, **kwargs: Any) -> None:
                made.update(kwargs)

        monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *a, **k: None)
        monkeypatch.setattr("funsuite_bgc_np.cli.MasprRunner", RecordingRunner)
        monkeypatch.setattr(
            "funsuite_bgc_np.cli.ChemicalStructurePredictor",
            lambda **kw: SimpleNamespace(
                process_sample=lambda **k: SimpleNamespace(
                    total_bgcs=0, tier_a_eligible_count=0, tier_a_bypassed_count=0, predictions=[], route_counts=None, metadata={},
                    step_status=None,
                )
            ),
        )
        main(["chemical-structure", str(tmp_path / "s"), "--engine", "maspr", "--maspr-k", "4", "--timeout-min", "30",
              "--log-dir", str(tmp_path / "logs")])
        assert set(made) == {"k", "flank", "env", "threads", "on_line"}  # no startup_timeout, no server_log
        assert made["k"] == 4


# ==============================================================================
# PARTIAL STRUCTURES: a wildcard atom is flagged, kept, and withheld from BGC-MAP (T113)
# ==============================================================================

#: BGC_008 of NC_007194.1 (PKS): RAIChU's SMILES for a cluster whose module was not called.
WILDCARD_SMILES = "OC(=O)C[*]"
WHOLE_SMILES = "CC(C)CC(N)C(=O)O"
WILDCARD_MODULES = [
    {"module_index": 0, "module_type": "PKS", "raichu_substrate": "ACETYL_COA", "substrate_source": SUBSTRATE_SOURCE_DOMAIN_CALL},
    {"module_index": 1, "module_type": "PKS", "raichu_substrate": RAICHU_PKS_WILDCARD, "substrate_source": SUBSTRATE_SOURCE_NONE},
]


class TestPartialStructures:
    """Decision 19: the fragment stays visible with a flag FunSuite owns; BGC-MAP is not run on it."""

    def _sample(self, tmp_path: Path, bgcs: list[ConsolidatedBGC]) -> tuple[Path, Path]:
        report = ConsolidatedSampleReport(sample_id="GCA_T113.1", created_at="2026-09-30T00:00:00Z", bgcs=bgcs)
        in_file = tmp_path / "fungi_bgc_consolidated.json"
        in_file.write_text(report.model_dump_json(), encoding="utf-8")
        region = tmp_path / "region001.gbk"
        region.write_text("LOCUS x\n", encoding="utf-8")
        return in_file, region

    def _run(
        self,
        tmp_path: Path,
        bgcs: list[ConsolidatedBGC],
        smiles: dict[str, str],
        *,
        skip_bgc_map: bool = False,
    ) -> tuple[ChemicalStructureReport, list[dict[str, Any]]]:
        in_file, region = self._sample(tmp_path, bgcs)
        driver_jobs: list[dict[str, Any]] = []

        def fake_structure(self: Any, bgc: ConsolidatedBGC, domains: Any, **kwargs: Any) -> dict:
            details = {"modules": WILDCARD_MODULES} if WILDCARD_SMILES in smiles[bgc.consolidated_id] else {}
            return {"smiles": smiles[bgc.consolidated_id], "details": details}

        def fake_batch(map_jobs: Any = None, **kwargs: Any) -> dict[str, Any]:
            driver_jobs.append({k: (str(g), list(s)) for k, (g, s) in map_jobs.items()})
            return {
                "mac": {},
                "map": {
                    key: {"result": [{"match_score": 0.61, "warnings": [], "method": "upstream:bgc-map@zenodo-20688675"}]}
                    for key in map_jobs
                },
            }

        ready = {"ready": True, "errors": [], "packages": {}, "assets": {}}
        with (
            patch.object(StachelhausNnRunner, "predict", lambda self, bgc, domains, **kw: domains),
            patch.object(RaichuRunner, "predict_structure", fake_structure),
            patch.object(ChemicalStructurePredictor, "_find_bgc_genbank", staticmethod(lambda bgc, **kw: region)),
            patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=ready),
            patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", side_effect=fake_batch),
        ):
            report = ChemicalStructurePredictor().process_sample(
                input_path=in_file, output_path=tmp_path / "chemical_structure" / "chemical_structure.json", skip_bgc_map=skip_bgc_map
            )
        return report, driver_jobs

    def test_the_wildcard_smiles_is_flagged_kept_and_not_scored(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        # T233: a hybrid PKS-NRPS is bypassed now, so the second assembled BGC is a second NRPS
        second_nrps = mock_nrps_bgc.model_copy(update={"consolidated_id": "BGC_003_scaffold_1"})
        report, driver_jobs = self._run(
            tmp_path,
            [mock_nrps_bgc, second_nrps],
            {"BGC_001_scaffold_1": WHOLE_SMILES, "BGC_003_scaffold_1": WILDCARD_SMILES},
        )
        whole = next(p for p in report.predictions if p.bgc_id == "BGC_001_scaffold_1")
        partial = next(p for p in report.predictions if p.bgc_id == "BGC_003_scaffold_1")

        # the fragment is kept exactly as RAIChU wrote it, with FunSuite's own flag next to it
        assert partial.predicted_structure_smiles == WILDCARD_SMILES
        flag = partial.structure_completeness
        assert flag is not None and flag.status == "partial" and flag.wildcard_atoms == 1
        assert flag.unassigned_modules == [1]  # the WILDCARD module of raichu_details.modules
        assert flag.method == "funsuite-heuristic:wildcard-atom" and flag.toolkit.startswith("pikachu-chem@")
        assert partial.method != flag.method  # RAIChU's provenance for the SMILES is not overwritten
        assert flag.reason is not None and "incomplete structure" in flag.reason and "module_index 1" in flag.reason

        # BGC-MAP: the driver is asked about the whole structure only, the fragment's score is null
        assert len(driver_jobs) == 1
        assert [s for _gbk, s in driver_jobs[0].values()] == [[WHOLE_SMILES]]
        assert partial.bgc_map_match_score is None and partial.metadata["bgc_map_match_score"] is None
        assert partial.metadata["bgc_map_method"] == METHOD_NOT_COMPUTED
        assert partial.metadata["withheld"] == {"bgc_map": flag.reason}
        assert whole.bgc_map_match_score == 0.61 and "withheld" not in whole.metadata
        assert whole.structure_completeness is not None and whole.structure_completeness.status == "complete"

        # the report counts them, and a withheld structure is not a BGC-MAP failure
        assert report.metadata["raichu_structures_predicted"] == 2
        assert report.metadata["raichu_structures_partial"] == 1
        assert report.metadata["bgc_map_withheld"] == 1 and report.metadata["bgc_map_scored"] == 1
        assert report.metadata["bgc_map_warnings"] == []

    def test_only_partial_structures_run_no_bgc_map_driver_at_all(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        report, driver_jobs = self._run(tmp_path, [mock_nrps_bgc], {"BGC_001_scaffold_1": WILDCARD_SMILES})
        assert driver_jobs == []  # no ESM-2 load, nothing queued
        (prediction,) = report.predictions
        assert prediction.predicted_structure_smiles == WILDCARD_SMILES and prediction.bgc_map_match_score is None
        assert report.metadata["bgc_map_scored"] == 0 and report.metadata["bgc_map_withheld"] == 1
        assert report.metadata["bgc_map_warnings"] == []

    def test_skipping_bgc_map_records_no_withheld_value(self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC) -> None:
        """Nothing was withheld if BGC-MAP was never going to run; the flag is still set."""
        report, driver_jobs = self._run(
            tmp_path, [mock_nrps_bgc], {"BGC_001_scaffold_1": WILDCARD_SMILES}, skip_bgc_map=True
        )
        (prediction,) = report.predictions
        assert driver_jobs == [] and "withheld" not in prediction.metadata and report.metadata["bgc_map_withheld"] == 0
        assert prediction.structure_completeness is not None and prediction.structure_completeness.status == "partial"

    def test_the_flag_reaches_the_written_reports(self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC) -> None:
        self._run(tmp_path, [mock_nrps_bgc], {"BGC_001_scaffold_1": WILDCARD_SMILES})
        chemical_structure = json.loads((tmp_path / "chemical_structure" / "chemical_structure.json").read_text(encoding="utf-8"))
        written = chemical_structure["predictions"][0]
        assert written["predicted_structure_smiles"] == WILDCARD_SMILES
        assert written["structure_completeness"]["status"] == "partial"
        assert written["structure_completeness"]["method"] == "funsuite-heuristic:wildcard-atom"
        assert written["metadata"]["withheld"]["bgc_map"].startswith("incomplete structure")
        augmented = json.loads(
            (tmp_path / "chemical_structure" / "fungi_bgc_consolidated_with_structures.json").read_text(encoding="utf-8")
        )
        assert augmented["bgcs"][0]["structure_prediction"]["structure_completeness"] == written["structure_completeness"]

    def test_assessment_names_the_unassigned_modules_and_ignores_a_whole_smiles(self) -> None:
        flag = ChemicalStructurePredictor.assess_structure_completeness(WILDCARD_SMILES, {"modules": WILDCARD_MODULES})
        assert flag is not None and flag.unassigned_modules == [1]
        assert ChemicalStructurePredictor.assess_structure_completeness(WILDCARD_SMILES, None).unassigned_modules == []  # type: ignore[union-attr]
        whole = ChemicalStructurePredictor.assess_structure_completeness(WHOLE_SMILES, {"modules": WILDCARD_MODULES})
        assert whole is not None and whole.status == "complete" and whole.unassigned_modules == []
        assert ChemicalStructurePredictor.assess_structure_completeness(None, {}) is None
        assert ChemicalStructurePredictor.assess_structure_completeness("not-a-smiles", {}) is None

    def test_a_driver_answer_that_withholds_a_fragment_is_not_a_bgc_map_failure(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        """The driver's own RDKit check is the net for a SMILES PIKAChU could not parse: its
        ``withheld`` answer is recorded as withheld, never as a warning, and no score is written."""
        prediction = TierAStructurePrediction(
            bgc_id="BGC_001_scaffold_1", consensus_class="NRPS", status="Eligible - Processed",
            predicted_structure_smiles="[*]C(=O)O",
        )
        region = tmp_path / "region001.gbk"
        region.write_text("LOCUS x\n", encoding="utf-8")
        predictor = ChemicalStructurePredictor()
        predictor._pending_map = [(prediction, "BGC_001_scaffold_1", "[*]C(=O)O", region)]
        answer = {"map": {"0": {"result": [{"match_score": None, "withheld": "incomplete structure: r", "warnings": ["w"]}]}}}
        ready = {"ready": True, "errors": [], "packages": {}, "assets": {}}
        with (
            patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=ready),
            patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", return_value=answer),
        ):
            assert predictor.score_pending_bgc_map() == 0
        assert prediction.bgc_map_match_score is None
        assert prediction.metadata["withheld"] == {"bgc_map": "incomplete structure: r"}
        assert predictor.bgc_map_warnings == []

    @pytest.mark.integration
    @needs_raichu
    def test_real_raichu_draws_the_wildcard_and_chemical_structure_flags_it(self, mock_nrps_bgc: ConsolidatedBGC) -> None:
        """RAIChU's own output for an uncalled PKS module holds `[*]`; nothing in it is changed."""
        runner = RaichuRunner()
        domains = [
            ADomainFeature(
                locus_tag="PKS_1", domain_id="at1", domain_type="AT", start=100, end=500, strand=1, tool="test-fixture"
            ),
            ADomainFeature(
                locus_tag="PKS_1", domain_id="at2", domain_type="AT", start=600, end=1000, strand=1,
                tool="test-fixture", predicted_substrate="mal",
            ),
        ]
        result = runner.predict_structure(mock_nrps_bgc, domains)
        assert result["smiles"] and "[*]" in result["smiles"]
        unassigned = [m["module_index"] for m in result["details"]["modules"] if m["raichu_substrate"] in (RAICHU_PKS_WILDCARD, RAICHU_NRPS_UNKNOWN)]
        assert unassigned
        flag = ChemicalStructurePredictor.assess_structure_completeness(result["smiles"], result["details"])
        assert flag is not None and flag.status == "partial" and flag.unassigned_modules == unassigned


# ==============================================================================
# T115: no failure is visible only at DEBUG level
# ==============================================================================


class TestToolMissRecordsOfTheRecord:
    """T430 (decision 52): a record says why a tool meant to run for it gave nothing, in its own ``metadata``."""

    READY = {"ready": True, "errors": [], "packages": {}, "assets": {}}

    def _run(
        self,
        tmp_path: Path,
        bgcs: list[ConsolidatedBGC],
        smiles: dict[str, str],
        *,
        batch: Any = None,
        health: dict[str, Any] | None = None,
        region: bool = True,
        **flags: Any,
    ) -> ChemicalStructureReport:
        report = ConsolidatedSampleReport(sample_id="GCA_T430.1", created_at="2026-10-23T00:00:00Z", bgcs=bgcs)
        in_file = tmp_path / "fungi_bgc_consolidated.json"
        in_file.write_text(report.model_dump_json(), encoding="utf-8")
        gbk = tmp_path / "region001.gbk"
        gbk.write_text("LOCUS x\n", encoding="utf-8")

        def fake_structure(self: Any, bgc: ConsolidatedBGC, domains: Any, **kwargs: Any) -> dict:
            return {"smiles": smiles[bgc.consolidated_id], "details": {}}

        def fake_batch(map_jobs: Any = None, **kwargs: Any) -> dict[str, Any]:
            return {
                "mac": {},
                "map": {
                    key: {"result": [{"match_score": 0.61, "warnings": [], "method": "upstream:bgc-map@zenodo-20688675"}]}
                    for key in map_jobs
                },
            }

        with (
            patch.object(StachelhausNnRunner, "predict", lambda self, bgc, domains, **kw: domains),
            patch.object(RaichuRunner, "predict_structure", fake_structure),
            patch.object(ChemicalStructurePredictor, "_find_bgc_genbank", staticmethod(lambda bgc, **kw: gbk if region else None)),
            patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=health or self.READY),
            patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", side_effect=batch or fake_batch),
        ):
            return ChemicalStructurePredictor().process_sample(
                input_path=in_file, output_path=tmp_path / "chemical_structure" / "chemical_structure.json", **flags
            )

    @staticmethod
    def _by_id(report: ChemicalStructureReport) -> dict[str, TierAStructurePrediction]:
        return {p.bgc_id: p for p in report.predictions}

    def test_a_skipped_bgc_map_is_named_on_the_record_it_would_have_scored(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC, mock_terpene_bgc: ConsolidatedBGC
    ) -> None:
        report = self._run(tmp_path, [mock_nrps_bgc, mock_terpene_bgc], {"BGC_001_scaffold_1": WHOLE_SMILES}, skip_bgc_map=True)
        records = self._by_id(report)
        assert records["BGC_001_scaffold_1"].metadata["bgc_map_error"] == "skipped (--skip-bgc-map)"
        # a record BGC-MAP was never going to reach (a route with no structure) is not blamed on the flag
        assert "bgc_map_error" not in records["BGC_002_scaffold_1"].metadata

    def test_a_scored_record_has_no_reason_and_neither_has_a_partial_structure(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        second_nrps = mock_nrps_bgc.model_copy(update={"consolidated_id": "BGC_003_scaffold_1"})
        report = self._run(
            tmp_path, [mock_nrps_bgc, second_nrps], {"BGC_001_scaffold_1": WHOLE_SMILES, "BGC_003_scaffold_1": WILDCARD_SMILES}
        )
        records = self._by_id(report)
        assert records["BGC_001_scaffold_1"].bgc_map_match_score == 0.61 and "bgc_map_error" not in records["BGC_001_scaffold_1"].metadata
        # a fragment is withheld on purpose: metadata.withheld.bgc_map says so, and it is not a failure
        assert "bgc_map_error" not in records["BGC_003_scaffold_1"].metadata
        assert "bgc_map" in records["BGC_003_scaffold_1"].metadata["withheld"]

    def test_a_miss_carries_the_reports_warning_for_this_bgc_and_the_run_wide_ones(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        second_nrps = mock_nrps_bgc.model_copy(update={"consolidated_id": "BGC_003_scaffold_1"})

        def batch(map_jobs: Any = None, **kwargs: Any) -> dict[str, Any]:
            return {
                "mac": {},
                "map": {
                    "0": {"error": "ValueError: RDKit could not parse SMILES 'bad'"},
                    "1": {"result": [{"match_score": None, "warnings": ["no CDS translation to embed"], "method": "m"}]},
                },
            }

        report = self._run(
            tmp_path, [mock_nrps_bgc, second_nrps], {"BGC_001_scaffold_1": WHOLE_SMILES, "BGC_003_scaffold_1": "NCC(=O)O"}, batch=batch
        )
        records = self._by_id(report)
        assert records["BGC_001_scaffold_1"].metadata["bgc_map_error"] == (
            "upstream BGC-MAP failed on region001.gbk: ValueError: RDKit could not parse SMILES 'bad'"
        )
        assert records["BGC_003_scaffold_1"].metadata["bgc_map_error"] == "no CDS translation to embed"
        # the report keeps the same texts, and the record's is exactly one of them
        by_bgc = {w["bgc_id"]: w["message"] for w in report.metadata["bgc_map_warnings"]}
        assert by_bgc["BGC_001_scaffold_1"] == records["BGC_001_scaffold_1"].metadata["bgc_map_error"]

    def test_a_host_that_is_not_ready_is_said_once_in_the_report_and_on_every_record(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        second_nrps = mock_nrps_bgc.model_copy(update={"consolidated_id": "BGC_003_scaffold_1"})
        not_ready = {"ready": False, "errors": ["MAP_default.ckpt missing"], "packages": {}, "assets": {}}
        report = self._run(
            tmp_path, [mock_nrps_bgc, second_nrps], {"BGC_001_scaffold_1": WHOLE_SMILES, "BGC_003_scaffold_1": "NCC(=O)O"}, health=not_ready
        )
        assert [w["message"] for w in report.metadata["bgc_map_warnings"]] == ["BGC-MAP not run: MAP_default.ckpt missing"]
        for record in report.predictions:
            assert record.metadata["bgc_map_error"] == "BGC-MAP not run: MAP_default.ckpt missing"

    def test_a_missing_region_file_is_the_reason(self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC) -> None:
        report = self._run(tmp_path, [mock_nrps_bgc], {"BGC_001_scaffold_1": WHOLE_SMILES}, region=False)
        assert report.predictions[0].metadata["bgc_map_error"] == "no region GenBank file found for BGC-MAP"

    def test_a_miss_with_no_warning_invents_no_reason(self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC) -> None:
        def batch(map_jobs: Any = None, **kwargs: Any) -> dict[str, Any]:
            return {"mac": {}, "map": {"0": {"result": [{"match_score": None, "warnings": [], "method": "m"}]}}}

        report = self._run(tmp_path, [mock_nrps_bgc], {"BGC_001_scaffold_1": WHOLE_SMILES}, batch=batch)
        assert report.predictions[0].bgc_map_match_score is None and "bgc_map_error" not in report.predictions[0].metadata

    @pytest.mark.parametrize(
        ("flags", "reason"),
        [
            ({"skip_raichu": True}, "skipped (--skip-raichu)"),
            ({"engine": "antismash"}, "skipped (--engine antismash runs no RAIChU)"),
        ],
    )
    def test_raichu_that_did_not_run_for_an_assembled_record_says_why(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC, flags: dict[str, Any], reason: str
    ) -> None:
        report = self._run(tmp_path, [mock_nrps_bgc], {"BGC_001_scaffold_1": WHOLE_SMILES}, skip_bgc_map=True, **flags)
        record = report.predictions[0]
        assert record.structure_route == "A_ASSEMBLE" and record.metadata["raichu_error"] == reason
        assert "RAIChU" not in record.metadata["tools_executed"]

    def test_raichu_that_ran_has_no_raichu_error_and_a_run_without_paras_has_no_paras_key(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC, mock_terpene_bgc: ConsolidatedBGC
    ) -> None:
        report = self._run(tmp_path, [mock_nrps_bgc, mock_terpene_bgc], {"BGC_001_scaffold_1": WHOLE_SMILES}, skip_bgc_map=True)
        for record in report.predictions:
            assert "raichu_error" not in record.metadata and "paras_requested" not in record.metadata

    def test_a_run_that_asked_for_paras_says_so_on_every_record(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC, mock_terpene_bgc: ConsolidatedBGC
    ) -> None:
        class Paras:
            tool = "PARAS"
            version = "2.0.2"
            runs = 0

            def reset(self) -> None: ...
            def prepare(self, proteins: Any) -> None: ...
            def note_no_protein(self, locus_tag: str, why: str) -> None: ...
            def take_warnings(self, bgc_id: str) -> list[dict[str, Any]]:
                return []
            def annotate(self, bgc_id: str, domains: Any, loci: Any, proteins: Any) -> Any:
                return domains
            def report_metadata(self, predictions: Any = ()) -> dict[str, Any]:
                return {"tool": self.tool}

        report = ConsolidatedSampleReport(
            sample_id="GCA_T430.1", created_at="2026-10-23T00:00:00Z", bgcs=[mock_nrps_bgc, mock_terpene_bgc]
        )
        in_file = tmp_path / "fungi_bgc_consolidated.json"
        in_file.write_text(report.model_dump_json(), encoding="utf-8")
        with (
            patch.object(StachelhausNnRunner, "predict", lambda self, bgc, domains, **kw: domains),
            patch.object(RaichuRunner, "predict_structure", lambda self, bgc, domains, **kw: {"smiles": WHOLE_SMILES, "details": {}}),
        ):
            result = ChemicalStructurePredictor(paras=Paras()).process_sample(  # type: ignore[arg-type]
                input_path=in_file, output_path=tmp_path / "chemical_structure" / "chemical_structure.json", skip_bgc_map=True
            )
        assert [p.metadata.get("paras_requested") for p in result.predictions] == [True, True]


class TestRecordedFailures:
    """A failure is loud, or recorded with its reason where the reader of the report sees it."""

    # -- antiSMASH input the harvest cannot read ---------------------------------------------

    @staticmethod
    def _antismash_json(directory: Path, name: str = "sample_genomic.json") -> Path:
        path = directory / name
        path.write_text(
            json.dumps(
                {
                    "records": [
                        {
                            "id": "ctg1",
                            "modules": {
                                "antismash.modules.nrps_pks": {
                                    "consensus": {"nrpspksdomains_LOCUS_1_AMP-binding.1": "Leu"},
                                    "domain_predictions": {
                                        "nrpspksdomains_LOCUS_1_AMP-binding.1": {
                                            "nrpys": {"aa10": "DAGFAGVIMK", "aa34": "S", "stachelhaus_matches": []}
                                        }
                                    },
                                }
                            },
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        return path

    def test_unreadable_region_genbanks_are_listed_with_their_reason_and_the_harvest_goes_on(self, tmp_path: Path) -> None:
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        self._antismash_json(as_dir, "sample.json")
        region = (ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk").read_text(encoding="utf-8")
        (as_dir / "a.region001.gbk").write_text("", encoding="utf-8")  # empty: Biopython yields no record
        (as_dir / "b.region001.gbk").write_text(region[: len(region) * 3 // 10], encoding="utf-8")  # cut: ValueError
        (as_dir / "c.region001.gbk").write_bytes(b"\xff\xfe\x00LOCUS\x80")  # UnicodeDecodeError, a ValueError
        (as_dir / "d.region001.gbk").write_text(region, encoding="utf-8")  # fine

        harvested = AntiSmashHarvester.harvest_domains(as_dir)

        assert {p["file"]: p["stage"] for p in harvested.problems} == {
            "a.region001.gbk": "antismash-gbk",
            "b.region001.gbk": "antismash-gbk",
            "c.region001.gbk": "antismash-gbk",
        }
        by_file = {p["file"]: p["message"] for p in harvested.problems}
        assert "no GenBank record" in by_file["a.region001.gbk"]
        assert "ValueError" in by_file["b.region001.gbk"] and "UnicodeDecodeError" in by_file["c.region001.gbk"]
        assert all("could not be read" in p["message"] and p["bgc_id"] is None for p in harvested.problems)
        # the JSON and the readable region were still harvested; the dict is a plain dict
        assert "LOCUS_1" in harvested and isinstance(harvested, dict)

    def test_a_malformed_antismash_json_is_listed_and_a_layout_antismash_never_writes_propagates(
        self, tmp_path: Path
    ) -> None:
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        good = self._antismash_json(as_dir, "a_genomic.json")
        (as_dir / "b_genomic.json").write_text(good.read_text(encoding="utf-8")[:40], encoding="utf-8")  # cut
        (as_dir / "c_genomic.json").write_text("[1, 2]", encoding="utf-8")  # JSON, but not a result
        (as_dir / "d_genomic.json").write_bytes(b"\xff\xfe{")  # not UTF-8

        harvested = AntiSmashHarvester.harvest_domains(as_dir)

        assert {p["file"]: p["stage"] for p in harvested.problems} == {
            "b_genomic.json": "antismash-json",
            "c_genomic.json": "antismash-json",
            "d_genomic.json": "antismash-json",
        }
        by_file = {p["file"]: p["message"] for p in harvested.problems}
        assert "JSONDecodeError" in by_file["b_genomic.json"] and "no top-level 'records' list" in by_file["c_genomic.json"]
        assert "UnicodeDecodeError" in by_file["d_genomic.json"]
        assert "LOCUS_1" in harvested  # the readable JSON still gave its domains

        # an unexpected type is not classed as "no data": it propagates
        (as_dir / "a_genomic.json").write_text(json.dumps({"records": [5]}), encoding="utf-8")
        with pytest.raises(AttributeError):
            AntiSmashHarvester.harvest_domains(as_dir)

    def test_a_named_antismash_directory_that_does_not_exist_is_listed_none_is_not(self, tmp_path: Path) -> None:
        missing = AntiSmashHarvester.harvest_domains(tmp_path / "nope")
        assert [p["stage"] for p in missing.problems] == ["antismash-dir"] and dict(missing) == {}
        assert AntiSmashHarvester.harvest_domains(None).problems == []

    def test_a_clean_antismash_directory_lists_no_problem(self, tmp_path: Path) -> None:
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        self._antismash_json(as_dir)
        (as_dir / "x.region001.gbk").write_text(
            (ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk").read_text(encoding="utf-8"), encoding="utf-8"
        )
        assert AntiSmashHarvester.harvest_domains(as_dir).problems == []

    def test_the_report_and_each_affected_bgc_carry_the_unreadable_antismash_files(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        """A BGC whose antiSMASH input is unreadable is still predicted (never dropped); the report
        lists each problem once, the BGC shows the ones it depends on: the JSON (every BGC) and its own
        region GenBank, not another BGC's."""
        as_dir = tmp_path / "sample" / "antismash"
        as_dir.mkdir(parents=True)
        good = self._antismash_json(as_dir)
        good.write_text(good.read_text(encoding="utf-8")[:60], encoding="utf-8")  # the JSON is cut
        region = (ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk").read_text(encoding="utf-8")
        (as_dir / "scaffold_1.region001.gbk").write_text("", encoding="utf-8")  # this BGC's region: empty
        (as_dir / "scaffold_2.region001.gbk").write_text(region, encoding="utf-8")  # the other BGC's: fine
        other = mock_nrps_bgc.model_copy(
            update={"consolidated_id": "BGC_010_scaffold_2", "scaffold": "scaffold_2", "tool_predictions": []}
        )
        report_in = ConsolidatedSampleReport(
            sample_id="S", created_at="2026-09-30T00:00:00Z", bgcs=[mock_nrps_bgc, other]
        )
        in_file = tmp_path / "sample" / "consolidated" / "fungi_bgc_consolidated.json"
        in_file.parent.mkdir()
        in_file.write_text(report_in.model_dump_json(), encoding="utf-8")
        out = tmp_path / "sample" / "chemical_structure" / "chemical_structure.json"

        with patch.object(StachelhausNnRunner, "predict", lambda self, bgc, domains, **kw: domains):
            report = ChemicalStructurePredictor().process_sample(
                in_file, output_path=out, antismash_dir=as_dir, skip_raichu=True, skip_bgc_map=True
            )

        assert [p.bgc_id for p in report.predictions] == ["BGC_001_scaffold_1", "BGC_010_scaffold_2"]  # none dropped
        meta = report.metadata
        assert {(w["stage"], w["file"]) for w in meta["chemical_structure_warnings"]} == {
            ("antismash-json", "sample_genomic.json"),
            ("antismash-gbk", "scaffold_1.region001.gbk"),
        }
        assert meta["chemical_structure_warnings_by_stage"] == {"antismash-json": 1, "antismash-gbk": 1}
        own = {p.bgc_id: {w["stage"] for w in p.metadata.get("chemical_structure_warnings", [])} for p in report.predictions}
        assert own == {"BGC_001_scaffold_1": {"antismash-json", "antismash-gbk"}, "BGC_010_scaffold_2": {"antismash-json"}}
        entry = next(w for w in report.predictions[0].metadata["chemical_structure_warnings"] if w["stage"] == "antismash-gbk")
        assert entry["bgc_id"] == "BGC_001_scaffold_1" and "no GenBank record" in entry["message"]
        # written to the report the web reads
        written = json.loads(out.read_text(encoding="utf-8"))
        assert written["metadata"]["chemical_structure_warnings_by_stage"] == {"antismash-json": 1, "antismash-gbk": 1}
        assert written["predictions"][1]["metadata"]["chemical_structure_warnings"][0]["stage"] == "antismash-json"

    def test_a_clean_sample_has_no_warning_keys_on_its_bgcs(self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC) -> None:
        in_file = tmp_path / "fungi_bgc_consolidated.json"
        in_file.write_text(
            ConsolidatedSampleReport(sample_id="S", created_at="2026-09-30T00:00:00Z", bgcs=[mock_nrps_bgc]).model_dump_json(),
            encoding="utf-8",
        )
        with patch.object(StachelhausNnRunner, "predict", lambda self, bgc, domains, **kw: domains):
            report = ChemicalStructurePredictor().process_sample(in_file, skip_raichu=True, skip_bgc_map=True)
        assert report.metadata["chemical_structure_warnings"] == [] and report.metadata["chemical_structure_warnings_by_stage"] == {}
        assert report.metadata["raichu_structures_failed"] == 0
        assert "chemical_structure_warnings" not in report.predictions[0].metadata

    def test_the_standalone_maspr_driver_lists_the_unreadable_files_in_its_warnings(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        (as_dir / "x.region001.gbk").write_text("", encoding="utf-8")
        in_file = tmp_path / "fungi_bgc_consolidated.json"
        in_file.write_text(
            ConsolidatedSampleReport(sample_id="S", created_at="2026-09-30T00:00:00Z", bgcs=[]).model_dump_json(),
            encoding="utf-8",
        )
        runner, _ = _maspr_runner({}, tmp_path)
        result = predict_sample_with_maspr(in_file, antismash_dir=as_dir, runner=runner)
        assert [w["stage"] for w in result["warnings"]] == ["antismash-gbk"]

    # -- RAIChU and PIKAChU calls ------------------------------------------------------------

    class _Module:
        def __init__(self, type_, subtype, substrate, domains) -> None:
            self.type, self.subtype, self.substrate, self.domains = type_, subtype, substrate, list(domains)

    class _Domain:
        def __init__(self, gene_name, type_) -> None:
            self.gene_name, self.type = gene_name, type_

    class _Cluster:
        """A RAIChU cluster whose every call can be made to fail."""

        def __init__(self, *, compute=None, cyclic=(), draw_cluster=None, draw_product=None, silent=()) -> None:
            self._compute, self._draw_cluster, self._draw_product, self._silent = compute, draw_cluster, draw_product, silent
            self.linear_product, self.chain_intermediate = "linear", "chain"
            self.cyclic_products, self.cyclisation_type = list(cyclic), "none"

        def compute_structures(self, compute_cyclic_products=False) -> None:
            if self._compute:
                raise self._compute

        def draw_cluster(self, as_string=False, out_file=None) -> None:
            if self._draw_cluster:
                raise self._draw_cluster
            if "pathway" not in self._silent:
                Path(out_file).write_text("<svg/>", encoding="utf-8")

        def draw_product(self, as_string=False, out_file=None) -> None:
            if self._draw_product:
                raise self._draw_product
            if "product" not in self._silent:
                Path(out_file).write_text("<svg/>", encoding="utf-8")

    def _fake_raichu(self, monkeypatch: pytest.MonkeyPatch, cluster: Any = None, *, load_region: Any = None, to_smiles: Any = None) -> None:
        from funsuite_bgc_np import chemical_structure
        from types import SimpleNamespace

        def no_region(path: str) -> Any:
            raise AssertionError("RAIChU must not parse a region here")

        api = SimpleNamespace(
            build_cluster=lambda representation, strict=False: cluster or self._Cluster(),
            load_antismash_gbk=load_region or no_region,
            structure_to_smiles=to_smiles or (lambda molecule: f"SMILES<{molecule}>"),
            ClusterRepresentation=lambda modules: SimpleNamespace(modules=modules),
            DomainRepresentation=self._Domain,
            ModuleRepresentation=self._Module,
            KRDomainSubtype=None,
        )
        monkeypatch.setattr(chemical_structure, "_require_raichu", lambda: api)

    @staticmethod
    def _domains() -> list[ADomainFeature]:
        return [_a_domain("GENE_1", 1, start=100, strand=1, substrate="Val")]

    def test_a_failing_svg_draw_sets_svg_error_keeps_the_smiles_and_warns(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        self._fake_raichu(monkeypatch, self._Cluster(draw_cluster=ValueError("no coordinates"), silent=("product",)))
        res = RaichuRunner().predict_structure(mock_nrps_bgc, self._domains(), output_svg_dir=tmp_path / "svg")
        assert res["smiles"] == "SMILES<linear>" and res["pathway_svg"] is None and res["product_svg"] is None
        details = res["details"]
        assert "pathway SVG: ValueError: no coordinates" in details["svg_error"]
        assert "product SVG: RAIChU wrote no BGC_001_scaffold_1_raichu_product.svg" in details["svg_error"]
        assert "error" not in details  # the structure itself is fine
        (warning,) = res["warnings"]
        assert warning["stage"] == "raichu-svg" and warning["bgc_id"] == mock_nrps_bgc.consolidated_id
        assert "the SMILES is kept" in warning["message"]

    def test_drawn_svgs_record_no_problem(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        self._fake_raichu(monkeypatch)
        res = RaichuRunner().predict_structure(mock_nrps_bgc, self._domains(), output_svg_dir=tmp_path / "svg")
        assert res["warnings"] == [] and "svg_error" not in res["details"] and "error" not in res["details"]
        assert Path(res["pathway_svg"]).is_file() and Path(res["product_svg"]).is_file()

    def test_a_cyclic_product_that_cannot_be_written_is_named_and_the_others_kept(
        self, monkeypatch: pytest.MonkeyPatch, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        def to_smiles(molecule: str) -> str:
            if molecule == "ring-2":
                raise Exception("Cycle should contain the current atom.")  # PIKAChU's own bare Exception
            return f"SMILES<{molecule}>"

        self._fake_raichu(monkeypatch, self._Cluster(cyclic=["ring-1", "ring-2"]), to_smiles=to_smiles)
        res = RaichuRunner().predict_structure(mock_nrps_bgc, self._domains())
        assert res["cyclic_smiles"] == ["SMILES<ring-1>"] and res["smiles"] == "SMILES<ring-1>"
        assert res["details"]["cyclic_products_failed"] == ["Exception: Cycle should contain the current atom."]
        assert res["details"]["cyclic_products_count"] == 1 and "error" not in res["details"]
        (warning,) = res["warnings"]
        assert warning["stage"] == "raichu-cyclic" and "Cycle should contain" in warning["message"]

    def test_a_failing_structure_computation_is_in_the_bgcs_error_field_and_the_report(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        self._fake_raichu(monkeypatch, self._Cluster(compute=RuntimeError("Could not release chain through reduction.")))
        in_file = tmp_path / "sample" / "consolidated" / "fungi_bgc_consolidated.json"
        in_file.parent.mkdir(parents=True)
        in_file.write_text(
            ConsolidatedSampleReport(sample_id="S", created_at="2026-09-30T00:00:00Z", bgcs=[mock_nrps_bgc]).model_dump_json(),
            encoding="utf-8",
        )
        out = tmp_path / "sample" / "chemical_structure" / "chemical_structure.json"
        with patch.object(StachelhausNnRunner, "predict", lambda self, bgc, domains, **kw: domains):
            report = ChemicalStructurePredictor().process_sample(in_file, output_path=out, skip_bgc_map=True)
        (prediction,) = report.predictions
        assert prediction.predicted_structure_smiles is None and prediction.method is None
        assert prediction.raichu_details["error"] == "RuntimeError: Could not release chain through reduction."
        (warning,) = prediction.metadata["chemical_structure_warnings"]
        assert warning["stage"] == "raichu-structure" and "the BGC has no SMILES" in warning["message"]
        assert report.metadata["raichu_structures_failed"] == 1 and report.metadata["raichu_structures_predicted"] == 0
        assert report.metadata["chemical_structure_warnings"] == [warning]
        written = json.loads(out.read_text(encoding="utf-8"))
        assert written["predictions"][0]["raichu_details"]["error"].startswith("RuntimeError")
        assert written["metadata"]["raichu_structures_failed"] == 1

    def test_nothing_to_assemble_is_not_counted_as_a_raichu_failure(
        self, monkeypatch: pytest.MonkeyPatch, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        self._fake_raichu(monkeypatch)
        res = RaichuRunner().predict_structure(mock_nrps_bgc, [])
        assert res["details"]["source_mode"] == "none" and "no collinear module" in res["details"]["error"]
        assert res["warnings"] == []

    def test_a_region_raichu_cannot_parse_is_a_warning_and_the_synthetic_fallback_still_builds(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        def load_region(path: str) -> Any:
            raise Exception("Cluster is empty. This can happen with Type III PKS clusters. Please check the input file.")

        self._fake_raichu(monkeypatch, load_region=load_region)
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        region = as_dir / f"{mock_nrps_bgc.scaffold}.region001.gbk"
        region.write_text((ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk").read_text(encoding="utf-8"), encoding="utf-8")
        res = RaichuRunner().predict_structure(mock_nrps_bgc, self._domains(), antismash_dir=as_dir)
        details = res["details"]
        assert details["source_mode"] == "synthetic" and res["smiles"] == "SMILES<linear>"
        assert details["region_parse_error"].startswith("Exception: Cluster is empty")
        (warning,) = res["warnings"]
        assert warning["stage"] == "raichu-region" and warning["file"] == region.name
        assert "assembled from the harvested catalytic domains instead" in warning["message"]

    def test_an_unreadable_region_loses_its_module_domains_with_a_warning(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        def load_region(path: str) -> Any:
            raise ValueError("Premature end of line during features table")

        self._fake_raichu(monkeypatch, load_region=load_region)
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        (as_dir / f"{mock_nrps_bgc.scaffold}.region001.gbk").write_text("", encoding="utf-8")
        res = RaichuRunner().predict_structure(mock_nrps_bgc, self._domains(), antismash_dir=as_dir)
        assert [w["stage"] for w in res["warnings"]] == ["raichu-region", "region-domains"]
        assert "no GenBank record" in res["warnings"][1]["message"] and "lack them" in res["warnings"][1]["message"]
        assert res["smiles"] == "SMILES<linear>"  # the synthetic build still ran

    def test_harvest_module_domains_raises_for_a_file_that_exists_and_cannot_be_read(self, tmp_path: Path) -> None:
        empty = tmp_path / "empty.gbk"
        empty.write_text("", encoding="utf-8")
        with pytest.raises(ValueError, match="no GenBank record"):
            RaichuRunner.harvest_module_domains(empty)
        region = (ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk").read_text(encoding="utf-8")
        cut = tmp_path / "cut.gbk"
        cut.write_text(region[: len(region) * 3 // 10], encoding="utf-8")
        with pytest.raises(ValueError):
            RaichuRunner.harvest_module_domains(cut)
        assert RaichuRunner.harvest_module_domains(None) == [] and RaichuRunner.harvest_module_domains(tmp_path / "x") == []

    @staticmethod
    def _region_with_a_mixed_strand_asdomain(path: Path, as_name: str) -> str:
        """The real region GenBank with its first ``aSDomain`` called ``as_name`` rewritten as a location whose
        parts lie on both strands (``join(complement(..),..)``, to which Biopython gives no strand). Returns its
        ``domain_id``."""
        from Bio import SeqIO
        from Bio.SeqFeature import CompoundLocation, FeatureLocation

        record = next(SeqIO.parse(ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk", "genbank"))
        feature = next(f for f in record.features if f.type == "aSDomain" and f.qualifiers["aSDomain"] == [as_name])
        start, end = int(feature.location.start), int(feature.location.end)
        feature.location = CompoundLocation(
            [FeatureLocation(start, start + 90, strand=-1), FeatureLocation(start + 120, end, strand=1)]
        )
        assert feature.location.strand is None
        SeqIO.write(record, path, "genbank")
        return feature.qualifiers["domain_id"][0]

    def test_a_module_domain_with_no_single_strand_is_refused_as_harvest_domains_refuses_one(self, tmp_path: Path) -> None:
        """T183: `harvest_module_domains` gave such a KR/DH/ER/TE/TD domain `int(strand or 1)`, a forward strand."""
        region = tmp_path / "mixed.region001.gbk"
        domain_id = self._region_with_a_mixed_strand_asdomain(region, "PKS_ER")
        with pytest.raises(ValueError, match=f"aSDomain {domain_id} has no single strand"):
            RaichuRunner.harvest_module_domains(region)
        # the same record without the rewrite is read as before
        assert [d["strand"] for d in RaichuRunner.harvest_module_domains(ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk")] == [1]

    def test_a_module_domain_with_no_single_strand_loses_the_module_domains_with_a_warning(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        def load_region(path: str) -> Any:
            raise ValueError("RAIChU cannot read this region")

        self._fake_raichu(monkeypatch, load_region=load_region)
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        region = as_dir / f"{mock_nrps_bgc.scaffold}.region001.gbk"
        domain_id = self._region_with_a_mixed_strand_asdomain(region, "PKS_ER")
        res = RaichuRunner().predict_structure(mock_nrps_bgc, self._domains(), antismash_dir=as_dir)
        assert [w["stage"] for w in res["warnings"]] == ["raichu-region", "region-domains"]
        message = res["warnings"][1]["message"]
        assert f"aSDomain {domain_id} has no single strand" in message and "lack them" in message
        assert res["warnings"][1]["file"] == region.name
        assert res["smiles"] == "SMILES<linear>"  # the synthetic build still ran, without that domain

    @pytest.mark.integration
    @needs_raichu
    def test_real_raichu_keeps_its_smiles_when_only_a_diagram_fails(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        """Real RAIChU builds and serialises the structure; its product drawer is made to fail."""
        from funsuite_bgc_np import chemical_structure
        from types import SimpleNamespace

        real = chemical_structure._require_raichu()

        def build(representation: Any, strict: bool = False) -> Any:
            cluster = real.build_cluster(representation, strict=strict)

            def broken(**kwargs: Any) -> None:
                raise ValueError("drawer failed")

            cluster.draw_product = broken
            return cluster

        monkeypatch.setattr(chemical_structure, "_require_raichu", lambda: SimpleNamespace(**{**vars(real), "build_cluster": build}))
        res = RaichuRunner().predict_structure(mock_nrps_bgc, self._domains(), output_svg_dir=tmp_path / "svg")
        assert res["smiles"] and Path(res["pathway_svg"]).is_file() and res["product_svg"] is None
        assert res["details"]["svg_error"] == "product SVG: ValueError: drawer failed"
        assert [w["stage"] for w in res["warnings"]] == ["raichu-svg"]

    @pytest.mark.integration
    @needs_raichu
    def test_real_raichu_cannot_parse_an_empty_or_cut_region_and_the_reason_reaches_the_warnings(
        self, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        """RAIChU 1.0.2 raises a bare Exception for an empty file and ValueError for a cut one; the
        synthetic fallback still gives the BGC its structure."""
        region = (ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk").read_text(encoding="utf-8")
        for kind, text, expected in (
            ("empty", "", "Exception: Cluster is empty"),
            ("cut", region[: len(region) * 3 // 10], "ValueError"),
        ):
            as_dir = tmp_path / kind
            as_dir.mkdir()
            (as_dir / f"{mock_nrps_bgc.scaffold}.region001.gbk").write_text(text, encoding="utf-8")
            res = RaichuRunner().predict_structure(mock_nrps_bgc, self._domains(), antismash_dir=as_dir)
            assert res["details"]["source_mode"] == "synthetic" and res["smiles"], kind
            assert res["details"]["region_parse_error"].startswith(expected), kind
            assert [w["stage"] for w in res["warnings"]] == ["raichu-region", "region-domains"], kind

    def test_a_missing_raichu_still_stops_the_run_instead_of_being_recorded(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        from funsuite_bgc_np import chemical_structure
        from funsuite_bgc_np.ripp import RaichuUnavailableError

        def gone() -> Any:
            raise RaichuUnavailableError("RAIChU/PIKAChU are not importable (funsuite setup)")

        monkeypatch.setattr(chemical_structure, "_require_raichu", gone)
        with pytest.raises(RaichuUnavailableError):
            ChemicalStructurePredictor().predict_bgc(mock_nrps_bgc, skip_bgc_map=True)

    def test_raichu_vanishing_while_a_region_is_parsed_is_not_a_region_parse_error(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mock_nrps_bgc: ConsolidatedBGC
    ) -> None:
        from funsuite_bgc_np.ripp import RaichuUnavailableError

        def load_region(path: str) -> Any:
            raise RaichuUnavailableError("gone")

        self._fake_raichu(monkeypatch, load_region=load_region)
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        (as_dir / f"{mock_nrps_bgc.scaffold}.region001.gbk").write_text(
            (ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk").read_text(encoding="utf-8"), encoding="utf-8"
        )
        with pytest.raises(RaichuUnavailableError):
            RaichuRunner().predict_structure(mock_nrps_bgc, self._domains(), antismash_dir=as_dir)


class TestChemicalStructureLogsEachLineOnce:
    """T119 (35): `funsuite chemical-structure` printed every INFO line twice from its first RAIChU
    structure on. PIKAChU, which RAIChU uses, calls the module-level `logging.info()`
    (`pikachu/chem/kekulisation.py`), which runs `logging.basicConfig()` the first time the root
    logger has no handler; `funsuite.chemical_structure` propagated to that root handler and every later record
    came out again as `INFO:funsuite.chemical_structure:...`."""

    PROBE = """
import logging
from funsuite_bgc_np import chemical_structure as step2
from pikachu.general import read_smiles

structure = read_smiles("c1ccccc1")
structure.kekulise()  # the PIKAChU code path RAIChU runs for every structure it builds
if not logging.getLogger().handlers:
    logging.basicConfig()  # what kekulisation.py's logging.info() does, should PIKAChU stop doing it
step2.logger.info("probe record")
"""

    def test_the_logger_does_not_propagate(self) -> None:
        from funsuite_bgc_np.chemical_structure import logger

        assert logger.name == "funsuite.chemical_structure" and logger.propagate is False
        # (pytest attaches handlers of its own to a logger that does not propagate)
        assert [type(h) for h in logger.handlers if type(h) in (logging.StreamHandler, logging.FileHandler)] == [
            logging.StreamHandler
        ]

    def test_a_record_is_written_once_after_pikachu_installed_a_root_handler(self) -> None:
        src = Path(__file__).resolve().parents[1] / "src"
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(src), os.environ.get("PYTHONPATH", "")]))}
        done = subprocess.run(
            [sys.executable, "-c", self.PROBE], env=env, capture_output=True, text=True, timeout=300, check=False
        )
        assert done.returncode == 0, done.stderr
        lines = [line for line in done.stderr.splitlines() if "probe record" in line]
        assert len(lines) == 1, done.stderr
        assert lines[0].endswith("[INFO] [Chemical Structure] probe record")


# ==============================================================================
# T150: the harvested A/AT/module domains carry scaffold coordinates, whatever the file order
# ==============================================================================


class TestHarvestedDomainCoordinatesAreScaffoldCoordinates:
    """antiSMASH writes each aSDomain in the record GenBank (scaffold coordinates) and in the GenBank of
    its region (relative to that file, starting ``Orig. start`` bases in). The harvest gives the scaffold
    number from either file, in any order the file system lists them."""

    REGION = ANTISMASH_FIXTURE_DIR / "NC_007199.1.region001.gbk"  # real; `Orig. start :: 9537`
    ORIGIN = 9537
    A_DOMAINS = {  # the real region's three A domains: domain id -> (start, end) in the region file
        "nrpspksdomains_AFUA_6G09610_AMP-binding.1": (31950, 33117),
        "nrpspksdomains_AFUA_6G09660_AMP-binding.2": (45186, 46366),
        "nrpspksdomains_AFUA_6G09660_AMP-binding.1": (48317, 49551),
    }

    @classmethod
    def _record_genbank(cls, path: Path) -> None:
        """The record-level GenBank antiSMASH writes beside the region file: the same CDS and aSDomain
        features at their coordinates in the record (the region's plus ``Orig. start``)."""
        from Bio import SeqIO
        from Bio.Seq import Seq
        from Bio.SeqFeature import SeqFeature
        from Bio.SeqRecord import SeqRecord

        region = next(SeqIO.parse(cls.REGION, "genbank"))
        record = SeqRecord(Seq("N" * 120000), id="NC_007199.1", name="NC_007199", description="record")
        record.annotations["molecule_type"] = "DNA"
        # a record-level file has the antiSMASH-Data block without Orig. start / Orig. end
        record.annotations["structured_comment"] = {"antiSMASH-Data": {"Version": "8.0.4"}}
        for feature in region.features:
            if feature.type in ("CDS", "aSDomain"):
                record.features.append(
                    SeqFeature(feature.location + cls.ORIGIN, type=feature.type, qualifiers=feature.qualifiers)
                )
        SeqIO.write(record, path, "genbank")

    @classmethod
    def _antismash_json(cls, path: Path) -> None:
        domain_predictions = {
            did: {"nrpys": {"aa10": "DAGFAGVIMK", "aa34": "S", "stachelhaus_matches": []}} for did in cls.A_DOMAINS
        }
        path.write_text(
            json.dumps(
                {
                    "records": [
                        {
                            "id": "NC_007199.1",
                            "modules": {
                                "antismash.modules.nrps_pks": {
                                    "consensus": {did: "Phe" for did in cls.A_DOMAINS},
                                    "domain_predictions": domain_predictions,
                                }
                            },
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )

    @classmethod
    def _directory(cls, tmp_path: Path, *, record: bool = True, region: bool = True, region_text: str | None = None) -> Path:
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        cls._antismash_json(as_dir / "NC_007199.1.json")
        if record:
            cls._record_genbank(as_dir / "NC_007199.1.gbk")
        if region:
            text = region_text if region_text is not None else cls.REGION.read_text(encoding="utf-8")
            (as_dir / "NC_007199.1.region001.gbk").write_text(text, encoding="utf-8")
        return as_dir

    @staticmethod
    def _reverse_listings(monkeypatch: pytest.MonkeyPatch) -> None:
        """Every ``Path.glob`` lists its matches in the opposite order."""
        listing = Path.glob
        monkeypatch.setattr(Path, "glob", lambda self, pattern, **kw: iter(list(listing(self, pattern, **kw))[::-1]))

    @staticmethod
    def _coordinates(harvest: dict[str, list[dict[str, Any]]]) -> dict[str, tuple[int, int]]:
        return {d["domain_id"]: (d["start"], d["end"]) for domains in harvest.values() for d in domains}

    def _scaffold(self) -> dict[str, tuple[int, int]]:
        return {did: (s + self.ORIGIN, e + self.ORIGIN) for did, (s, e) in self.A_DOMAINS.items()}

    def test_the_record_and_the_region_genbank_give_the_scaffold_coordinates_in_any_listing_order(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        as_dir = self._directory(tmp_path)
        listed = AntiSmashHarvester.harvest_domains(as_dir)
        assert listed.problems == []
        assert self._coordinates(listed) == self._scaffold()
        self._reverse_listings(monkeypatch)
        reversed_listing = AntiSmashHarvester.harvest_domains(as_dir)
        assert reversed_listing.problems == []
        assert self._coordinates(reversed_listing) == self._scaffold()
        # nothing else of the harvest depends on the listing order either
        assert dict(reversed_listing) == dict(listed)

    def test_a_directory_with_only_region_genbanks_is_converted_to_scaffold_coordinates(self, tmp_path: Path) -> None:
        harvest = AntiSmashHarvester.harvest_domains(self._directory(tmp_path, record=False))
        assert harvest.problems == []
        assert self._coordinates(harvest) == self._scaffold()

    def test_a_directory_with_only_a_record_genbank_is_read_as_written(self, tmp_path: Path) -> None:
        harvest = AntiSmashHarvester.harvest_domains(self._directory(tmp_path, region=False))
        assert harvest.problems == []
        assert self._coordinates(harvest) == self._scaffold()

    def test_the_domains_of_a_minus_strand_gene_keep_protein_order_with_scaffold_coordinates(self, tmp_path: Path) -> None:
        harvest = AntiSmashHarvester.harvest_domains(self._directory(tmp_path))
        gene = harvest["AFUA_6G09660"]
        assert [d["domain_id"] for d in gene] == [
            "nrpspksdomains_AFUA_6G09660_AMP-binding.1",
            "nrpspksdomains_AFUA_6G09660_AMP-binding.2",
        ]
        assert [d["start"] for d in gene] == [48317 + self.ORIGIN, 45186 + self.ORIGIN]
        assert {d["strand"] for d in gene} == {-1}

    def test_a_region_genbank_without_orig_start_is_read_as_written_and_listed(self, tmp_path: Path) -> None:
        text = self.REGION.read_text(encoding="utf-8")
        bare = "\n".join(
            line for line in text.splitlines() if not line.lstrip().startswith(("Orig. start", "Orig. end"))
        )
        assert "Orig. start" not in bare
        harvest = AntiSmashHarvester.harvest_domains(self._directory(tmp_path, record=False, region_text=bare))
        assert self._coordinates(harvest) == dict(self.A_DOMAINS)  # the file's own numbers, not the scaffold's
        assert [(p["stage"], p["file"]) for p in harvest.problems] == [("antismash-gbk", "NC_007199.1.region001.gbk")]
        assert "relative to the file, not to the scaffold" in harvest.problems[0]["message"]

    def test_the_record_genbank_outranks_a_region_genbank_that_cannot_be_shifted(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        text = self.REGION.read_text(encoding="utf-8")
        bare = "\n".join(
            line for line in text.splitlines() if not line.lstrip().startswith(("Orig. start", "Orig. end"))
        )
        as_dir = self._directory(tmp_path, region_text=bare)
        for reverse in (False, True):
            if reverse:
                self._reverse_listings(monkeypatch)
            harvest = AntiSmashHarvester.harvest_domains(as_dir)
            assert self._coordinates(harvest) == self._scaffold()
            assert [p["file"] for p in harvest.problems] == ["NC_007199.1.region001.gbk"]

    def test_the_synthetic_assembly_sees_the_harvested_and_the_module_domains_in_one_coordinate_system(
        self, tmp_path: Path
    ) -> None:
        """``build_synthetic_cluster`` orders the A/AT domains of the harvest together with the KR/DH/ER/TE
        domains of the region file: both are on the scaffold, so the one is inside the span of the region
        and equals what the record-level GenBank says."""
        as_dir = self._directory(tmp_path)
        span = antismash_region_span(self.REGION)
        assert span == (9538, 110042)
        harvested = AntiSmashHarvester.harvest_domains(as_dir)
        module_domains = RaichuRunner.harvest_module_domains(as_dir / "NC_007199.1.region001.gbk")
        assert [d["domain_id"] for d in module_domains] == ["nrpspksdomains_AFUA_6G09590_PKS_ER.1"]
        everything = [d for domains in harvested.values() for d in domains] + module_domains
        assert all(span[0] <= d["start"] <= d["end"] <= span[1] for d in everything)
        from Bio import SeqIO

        record = next(SeqIO.parse(as_dir / "NC_007199.1.gbk", "genbank"))
        in_record = {
            f.qualifiers["domain_id"][0]: (int(f.location.start) + 1, int(f.location.end))
            for f in record.features
            if f.type == "aSDomain"
        }
        assert all(in_record[d["domain_id"]] == (d["start"], d["end"]) for d in everything)

    def test_the_domain_features_and_the_specificity_tsv_carry_the_scaffold_coordinates(self, tmp_path: Path) -> None:
        harvest = AntiSmashHarvester.harvest_domains(self._directory(tmp_path))
        bgc = _region_bgc("BGC_007", "NC_007199.1", 2273973, 2410042, "region001")
        bgc.genes = [
            GeneFeature(
                locus_tag=locus, start=start + self.ORIGIN, end=end + self.ORIGIN, strand=-1
            )
            for locus, (start, end) in {"AFUA_6G09610": (30400, 33200), "AFUA_6G09660": (43000, 49600)}.items()
        ]
        domains = StachelhausNnRunner().extract_features(bgc, antismash_data=harvest)
        assert {d.domain_id: (d.start, d.end) for d in domains} == self._scaffold()
        prediction = TierAStructurePrediction(
            bgc_id=bgc.consolidated_id, consensus_class="NRPS", tractability_tier="Tier A", status="eligible",
            a_domains=domains, predicted_monomer_sequence=[],
        )
        tsv = ChemicalStructurePredictor.export_specificity_tsv([prediction], tmp_path / "out" / "specificity.tsv")
        rows = [line.split("\t") for line in tsv.read_text(encoding="utf-8").splitlines()]
        header, body = rows[0], rows[1:]
        by_id = {row[header.index("domain_id")]: (int(row[header.index("start")]), int(row[header.index("end")])) for row in body}
        assert by_id == self._scaffold()


# ==============================================================================
# T167: a domain's sequence is its producer's own translation or nothing, never a slice of the gene
# ==============================================================================


class TestDomainSequenceIsItsOwnTranslation:
    """``_extract_subsequence`` cut ``translation[(start - gene.start) // 3 : (end - gene.start + 1) // 3]``
    out of the gene protein: from the gene's LEFT end whatever the strand (the N-terminus of a minus-strand
    gene is at its right end) and counting nucleotides of the genomic span as if they were all coding (an
    intron before the domain shifts every residue after it). A domain with no translation of its own now
    has ``sequence = None`` and a ``metadata["sequence_note"]``."""

    PROTEIN = "".join(random.Random(167).choices("ACDEFGHIKLMNPQRSTVWY", k=600))  # 600 aa: 1800 coding nt

    @classmethod
    def _bgc(cls, gene: GeneFeature) -> ConsolidatedBGC:
        return ConsolidatedBGC(
            consolidated_id="BGC_T167", scaffold="s", consensus_class="NRPS", consensus_tier="High",
            max_start=gene.start, max_end=gene.end, tool_predictions=[], mobilome=MobilomeContext(), genes=[gene],
        )

    @classmethod
    def _minus_strand_gene(cls, **overrides: Any) -> GeneFeature:
        """1800 nt of CDS, no intron, on the minus strand: residue 1 is at 11799."""
        fields: dict[str, Any] = {
            "locus_tag": "MINUS", "start": 10000, "end": 11799, "strand": -1, "is_core": True,
            "annotations": {"translation": cls.PROTEIN},
        }
        return GeneFeature(**{**fields, **overrides})

    @classmethod
    def _intron_gene(cls, **overrides: Any) -> GeneFeature:
        """Plus strand, genomic span 1000..3199 (2200 nt) = 1800 coding nt + a 400 nt intron: the genomic
        offset of a domain after the intron is 400 nt more than its coding offset."""
        fields: dict[str, Any] = {
            "locus_tag": "INTRON", "start": 1000, "end": 3199, "strand": 1, "is_core": True,
            "annotations": {"translation": cls.PROTEIN},
        }
        return GeneFeature(**{**fields, **overrides})

    @staticmethod
    def _harvest(locus: str, start: int, end: int, strand: int, sequence: str | None = None) -> dict[str, Any]:
        """One harvested antiSMASH A domain: inside its gene, with the Stachelhaus code, and (by default)
        without the ``/translation`` the real ones carry."""
        return {
            locus: [{
                "domain_type": "A", "domain_id": f"{locus}_A1", "start": start, "end": end, "strand": strand,
                "sequence": sequence, "stachelhaus_code": "DAWTIAAICK", "predicted_substrate": "Phe",
                "tool": "antiSMASH_NRPSPredictor", "consensus": "Phe",
            }]
        }

    @staticmethod
    def _old_slice(protein: str, gene_start: int, start: int, end: int) -> str:
        """What ``_extract_subsequence`` returned for a domain inside the gene."""
        return protein[(start - gene_start) // 3 : (end - gene_start + 1) // 3]

    def test_a_minus_strand_domain_without_a_translation_gets_no_sequence_not_the_mirror_image(self) -> None:
        gene = self._minus_strand_gene()
        start, end = 10300, 10900  # residues 300..500 of the protein: 11799 - 10900 = 899 nt in
        old = self._old_slice(self.PROTEIN, gene.start, start, end)
        assert old == self.PROTEIN[100:300]  # what the removed code gave: 200 residues of the wrong end
        (dom,) = StachelhausNnRunner().extract_features(
            self._bgc(gene), antismash_data=self._harvest("MINUS", start, end, -1)
        )
        assert dom.sequence is None
        assert dom.metadata["sequence_note"].startswith("no sequence: antiSMASH wrote no translation")
        assert "strand" in dom.metadata["sequence_note"] and "introns" in dom.metadata["sequence_note"]
        assert (dom.start, dom.end, dom.strand) == (start, end, -1)  # the coordinates stay the producer's

    def test_a_domain_after_an_intron_without_a_translation_gets_no_sequence_not_a_shifted_slice(self) -> None:
        gene = self._intron_gene()
        start, end = 2200, 2500  # after the intron: its coding offset is 400 nt less than its genomic one
        old = self._old_slice(self.PROTEIN, gene.start, start, end)
        assert old == self.PROTEIN[400:500]  # the removed code: the residues 133 positions too far on
        (dom,) = StachelhausNnRunner().extract_features(
            self._bgc(gene), antismash_data=self._harvest("INTRON", start, end, 1)
        )
        assert dom.sequence is None
        assert "sequence_note" in dom.metadata

    def test_a_bgc_mining_domain_without_a_sequence_gets_none_on_either_strand_and_names_its_producer(self) -> None:
        """The BGC Mining domain entries of antiSMASH, FunBGCeX and f-BGM carry no start, end or sequence, so
        the domain spans the gene; the removed code then returned (almost) the whole protein as the
        domain's sequence."""
        for gene in (self._minus_strand_gene(), self._intron_gene()):
            for source in ("FunBGCeX", "f-BGM", "antiSMASH"):
                gene.domains = [{"locus_tag": gene.locus_tag, "domain": "AMP-binding", "source": source}]
                (dom,) = StachelhausNnRunner().extract_features(self._bgc(gene))
                assert dom.sequence is None
                assert dom.metadata["sequence_note"].startswith(f"no sequence: {source} wrote no translation")
                assert dom.metadata["source"] == source
                assert (dom.start, dom.end, dom.strand) == (gene.start, gene.end, gene.strand)

    def test_a_bgc_mining_domain_that_names_no_source_gets_the_default_source_by_function(self) -> None:
        """T301 (decision 42): the default ``metadata.source`` of an A or AT domain whose BGC Mining domain entry names
        none is ``BgcMining_Domain`` (it carried a step number before), and the ``sequence_note`` names it as the
        producer. An entry that names a ``source`` keeps it."""
        assert DEFAULT_DOMAIN_SOURCE == "BgcMining_Domain"
        gene = self._minus_strand_gene()
        gene.domains = [
            {"locus_tag": gene.locus_tag, "domain": "AMP-binding"},
            {"locus_tag": gene.locus_tag, "domain": "PKS_AT"},
            {"locus_tag": gene.locus_tag, "domain": "AMP-binding", "source": "FunBGCeX"},
        ]
        a_default, at_default, a_named = StachelhausNnRunner().extract_features(self._bgc(gene))
        assert (a_default.domain_type, at_default.domain_type, a_named.domain_type) == ("A", "AT", "A")
        for dom in (a_default, at_default):
            assert dom.metadata["source"] == "BgcMining_Domain"
            assert dom.metadata["sequence_note"].startswith("no sequence: BgcMining_Domain wrote no translation")
        assert a_named.metadata["source"] == "FunBGCeX"
        assert a_named.metadata["sequence_note"].startswith("no sequence: FunBGCeX wrote no translation")
        written = " ".join(json.dumps(dom.model_dump(mode="json")) for dom in (a_default, at_default, a_named))
        assert "Step1" not in written

    def test_a_bgc_mining_domain_with_coordinates_but_no_sequence_is_not_sliced(self) -> None:
        for gene, (start, end) in ((self._minus_strand_gene(), (10300, 10900)), (self._intron_gene(), (2200, 2500))):
            gene.domains = [{"domain": "AMP-binding", "start": start, "end": end, "source": "Step1"}]
            (dom,) = StachelhausNnRunner().extract_features(self._bgc(gene))
            assert dom.sequence is None and "sequence_note" in dom.metadata
            assert (dom.start, dom.end) == (start, end)

    def test_a_pfam_named_bgc_mining_domain_has_no_sequence_and_does_not_present_the_whole_gene(self) -> None:
        """A BGC Mining entry named by its Pfam accession (f-BGM, FunBGCeX) spans the gene and has no sequence. A Pfam
        accession of the input file is no source at all (decision 34, T261: the gene carries none)."""
        for accession, domain_type in (("PF00501", "A"), ("PF00698", "AT")):
            gene = self._minus_strand_gene()
            gene.domains = [{"locus_tag": gene.locus_tag, "domain": accession, "source": "f-BGM"}]
            (dom,) = StachelhausNnRunner().extract_features(self._bgc(gene))
            assert dom.domain_type == domain_type
            assert dom.sequence is None  # the gene carries a translation, and it is not the domain's
            assert dom.metadata["sequence_note"].startswith("no sequence: f-BGM wrote no translation")
            assert (dom.start, dom.end) == (gene.start, gene.end)

    def test_the_translation_a_producer_wrote_is_kept_as_written_and_carries_no_note(self) -> None:
        own = self.PROTEIN[299:500]
        gene = self._minus_strand_gene()
        (harvested,) = StachelhausNnRunner().extract_features(
            self._bgc(gene), antismash_data=self._harvest("MINUS", 10300, 10900, -1, sequence=own)
        )
        assert harvested.sequence == own
        assert "sequence_note" not in harvested.metadata
        gene.domains = [{"domain": "AMP-binding", "start": 10300, "end": 10900, "sequence": own, "source": "Step1"}]
        (bgc_mining,) = StachelhausNnRunner().extract_features(self._bgc(gene))
        assert bgc_mining.sequence == own and "sequence_note" not in bgc_mining.metadata

    def test_an_empty_translation_is_no_translation(self) -> None:
        for empty in ("", "   ", None):
            (dom,) = StachelhausNnRunner().extract_features(
                self._bgc(self._minus_strand_gene()), antismash_data=self._harvest("MINUS", 10300, 10900, -1, empty)
            )
            assert dom.sequence is None and "sequence_note" in dom.metadata

    def test_the_slice_is_gone_and_no_whole_gene_protein_stands_in_for_a_domain(self) -> None:
        assert not hasattr(StachelhausNnRunner, "_extract_subsequence")
        for gene in (self._minus_strand_gene(), self._intron_gene()):
            for start, end in ((gene.start, gene.end), (gene.start + 300, gene.start + 900)):
                (dom,) = StachelhausNnRunner().extract_features(
                    self._bgc(gene), antismash_data=self._harvest(gene.locus_tag, start, end, gene.strand)
                )
                assert dom.sequence is None  # not the slice, and not the whole protein either

    def test_the_real_antismash_domains_keep_their_own_translation_unchanged(self, tmp_path: Path) -> None:
        """Every ``aSDomain`` of the real region fixture carries a ``/translation``: the sequence is that
        qualifier, the record gains no key, and nothing else of the record moved."""
        from Bio import SeqIO

        fixture = TestHarvestedDomainCoordinatesAreScaffoldCoordinates  # the real region + a record-level copy
        as_dir = fixture._directory(tmp_path)
        region = fixture.REGION
        own = {
            f.qualifiers["domain_id"][0]: f.qualifiers["translation"][0]
            for f in next(SeqIO.parse(region, "genbank")).features
            if f.type == "aSDomain" and f.qualifiers["domain_id"][0] in fixture.A_DOMAINS
        }
        assert len(own) == 3
        harvest = AntiSmashHarvester.harvest_domains(as_dir)
        assert harvest.problems == []
        genes = [
            GeneFeature(locus_tag=locus, start=30000, end=60000, strand=-1, is_core=True)
            for locus in ("AFUA_6G09610", "AFUA_6G09660")
        ]
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_007", scaffold="NC_007199.1", consensus_class="NRPS", consensus_tier="High",
            max_start=30000, max_end=60000, tool_predictions=[], mobilome=MobilomeContext(), genes=genes,
        )
        domains = StachelhausNnRunner().extract_features(bgc, antismash_data=harvest)
        assert {d.domain_id: d.sequence for d in domains} == own
        assert all(set(d.metadata) == {"source", "stachelhaus_code", "consensus"} for d in domains)

    def test_a_report_without_the_key_loads_and_the_key_round_trips(self) -> None:
        old = {
            "domain_id": "G_A1", "locus_tag": "G", "domain_type": "A", "start": 1, "end": 300, "strand": 1,
            "sequence": None, "tool": STACHELHAUS_NN_TOOL, "metadata": {"source": "FunBGCeX"},
        }
        assert "sequence_note" not in ADomainFeature(**old).metadata
        gene = self._minus_strand_gene()
        gene.domains = [{"locus_tag": gene.locus_tag, "domain": "AMP-binding", "source": "FunBGCeX"}]
        (dom,) = StachelhausNnRunner().extract_features(self._bgc(gene))
        again = ADomainFeature.model_validate_json(dom.model_dump_json())
        assert again == dom and again.metadata["sequence_note"] == dom.metadata["sequence_note"]

    def test_the_note_survives_the_substrate_call(self) -> None:
        gene = self._minus_strand_gene()
        runner = StachelhausNnRunner()
        domains = runner.extract_features(self._bgc(gene), antismash_data=self._harvest("MINUS", 10300, 10900, -1))
        (out,) = runner.predict(self._bgc(gene), domains)
        assert out.sequence is None and "sequence_note" in out.metadata
        assert out.predicted_substrate == "Phe"  # the call reads the Stachelhaus code, never the sequence

    def test_maspr_is_not_asked_about_a_wrong_window_of_the_protein(self, tmp_path: Path) -> None:
        """MASPR found two A domains where Chemical Structure isolated one, so it retries the domain on its own
        window of the protein, which needs the domain's sequence. The removed slice was a real substring
        of the protein (the wrong one), so the retry asked about the wrong residues; now there is nothing
        to retry with and the run says so."""
        gene = self._minus_strand_gene()
        bgc = self._bgc(gene)
        runner, client = _maspr_runner({self.PROTEIN: [["Val"], ["Leu"]]}, tmp_path)
        specificity = StachelhausNnRunner()
        harvest = self._harvest("MINUS", 10300, 10900, -1)
        harvest["MINUS"][0]["protein"] = self.PROTEIN  # the parent CDS translation, where MASPR reads the protein (T356)
        domains = specificity.extract_features(bgc, antismash_data=harvest)
        domains = specificity.predict(bgc, domains, engine="maspr")  # the substrate is MASPR's to call
        (out,) = runner.predict(bgc, domains, antismash_data=harvest)
        assert client.calls == [(self.PROTEIN, 3)]  # the gene, once; no window of the wrong residues
        assert out.predicted_substrate is None and out.method == METHOD_NOT_COMPUTED
        assert "has no sequence to retry with" in out.metadata["maspr_note"]
        assert "sequence_note" in out.metadata

    def test_the_documents_describe_the_rule(self) -> None:
        docs = Path(__file__).resolve().parents[1] / "docs"
        for name in ("data_dictionary.md", "chemical_structure.md"):
            text = (docs / name).read_text(encoding="utf-8")
            assert "sequence_note" in text, name


# ==============================================================================
# T183: a domain's strand is read from a record or it is "not recorded" (0); it is never forward by default
# ==============================================================================


class TestUnknownStrandIsNeverForward:
    """Four places gave a strand nobody read the value 1: the harvest of a JSON domain with no ``aSDomain`` in the
    GenBank (``info.get("strand", 1)``), the harvest of module domains (``strand or 1``), ``order_domain_dicts``
    (``d.get("strand", 1)``) and the model default (``strand: int = 1``); the specificity TSV wrote ``+`` for 0."""

    HARVESTER = TestHarvestedDomainCoordinatesAreScaffoldCoordinates

    def _json_only_harvest(self, tmp_path: Path) -> dict[str, list[dict[str, Any]]]:
        """The antiSMASH JSON calls three A domains and no GenBank holds their ``aSDomain`` features."""
        return AntiSmashHarvester.harvest_domains(self.HARVESTER._directory(tmp_path, record=False, region=False))

    def test_a_json_domain_the_genbank_does_not_hold_has_no_position_and_no_strand(self, tmp_path: Path) -> None:
        harvest = self._json_only_harvest(tmp_path)
        domains = [d for per_locus in harvest.values() for d in per_locus]
        assert len(domains) == 3 and harvest.problems == []
        # `start` and `end` were already 0 ("not recorded"); the strand was 1.
        assert {(d["start"], d["end"], d["strand"]) for d in domains} == {(0, 0, 0)}

    @staticmethod
    def _bgc_of(strand: int) -> ConsolidatedBGC:
        bgc = _region_bgc("BGC_007", "NC_007199.1", 2273973, 2410042, "region001")
        bgc.genes = [
            GeneFeature(locus_tag=locus, start=start, end=end, strand=strand)
            for locus, (start, end) in {"AFUA_6G09610": (30400, 33200), "AFUA_6G09660": (43000, 49600)}.items()
        ]
        return bgc

    @pytest.mark.parametrize("gene_strand", [-1, 1, 0])
    def test_such_a_domain_takes_its_genes_strand_and_a_gene_with_none_gives_none(
        self, tmp_path: Path, gene_strand: int
    ) -> None:
        """A domain lies inside its gene: with no strand of its own it has the consolidated gene's, which is 0 when
        the gene's is not recorded (T176). On the base a minus-strand gene's domains were written with strand 1."""
        domains = StachelhausNnRunner().extract_features(
            self._bgc_of(gene_strand), antismash_data=self._json_only_harvest(tmp_path)
        )
        assert len(domains) == 3 and {d.strand for d in domains} == {gene_strand}

    def test_a_domain_with_a_recorded_strand_keeps_it_whatever_its_gene_says(self, tmp_path: Path) -> None:
        harvest = AntiSmashHarvester.harvest_domains(self.HARVESTER._directory(tmp_path))
        domains = StachelhausNnRunner().extract_features(self._bgc_of(0), antismash_data=harvest)
        assert {d.strand for d in domains} == {-1}  # the aSDomain features of the fixture are on the minus strand

    def test_an_asdomain_with_no_single_strand_is_refused_by_the_harvest_and_recorded(self, tmp_path: Path) -> None:
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        self.HARVESTER._antismash_json(as_dir / "NC_007199.1.json")
        region = as_dir / "NC_007199.1.region001.gbk"
        domain_id = TestRecordedFailures._region_with_a_mixed_strand_asdomain(region, "AMP-binding")
        harvest = AntiSmashHarvester.harvest_domains(as_dir)
        (problem,) = harvest.problems
        assert (problem["stage"], problem["file"]) == ("antismash-gbk", region.name)
        assert f"aSDomain {domain_id} has no single strand" in problem["message"]
        assert {d["strand"] for per_locus in harvest.values() for d in per_locus} <= {-1, 0}  # never forward

    def test_the_domains_of_a_gene_with_no_recorded_strand_stay_in_genomic_order(self) -> None:
        """`collinear_order` read strand 0 as 1 (`int(strand or 1)`): the order is the same, now written down.
        Nothing is said of the gene's direction, and one domain on the minus strand still reverses its gene."""
        domains = [_a_domain("GENE_U", 1, 1000, 0, "Phe"), _a_domain("GENE_U", 2, 600, 0, "Ser")]
        assert [d.start for d in order_domain_features(domains)] == [600, 1000]
        mixed = [_a_domain("GENE_X", 1, 1000, 0, "Phe"), _a_domain("GENE_X", 2, 600, -1, "Ser")]
        assert [d.start for d in order_domain_features(mixed)] == [1000, 600]
        # a record with no `strand` key is "not recorded" as well
        assert [d["start"] for d in order_domain_dicts([{"locus_tag": "G", "start": 900}, {"locus_tag": "G", "start": 100}])] == [100, 900]
        assert [d["start"] for d in order_domain_dicts([{"locus_tag": "G", "start": 900, "strand": -1}, {"locus_tag": "G", "start": 100}])] == [900, 100]

    def test_the_model_default_is_not_recorded_and_an_old_report_without_the_field_loads(self) -> None:
        old = {"domain_id": "d1", "locus_tag": "L", "tool": "antiSMASH_NRPSPredictor"}
        assert ADomainFeature.model_validate(old).strand == 0
        assert ADomainFeature.model_validate({**old, "strand": -1}).strand == -1
        assert ADomainFeature.model_validate({**old, "strand": 1}).model_dump()["strand"] == 1

    def test_the_specificity_tsv_writes_a_dot_for_a_strand_that_is_not_recorded(self, tmp_path: Path) -> None:
        domains = [_a_domain("G_PLUS", 1, 100, 1, "Phe"), _a_domain("G_MINUS", 1, 900, -1, "Ser"), _a_domain("G_NONE", 1, 500, 0, "Leu")]
        prediction = TierAStructurePrediction(
            bgc_id="BGC_001", consensus_class="NRPS", tractability_tier="Tier A", status="eligible",
            a_domains=domains, predicted_monomer_sequence=[],
        )
        tsv = ChemicalStructurePredictor.export_specificity_tsv([prediction], tmp_path / "specificity.tsv")
        rows = [line.split("\t") for line in tsv.read_text(encoding="utf-8").splitlines()]
        header, body = rows[0], rows[1:]
        assert {row[header.index("locus_tag")]: row[header.index("strand")] for row in body} == {
            "G_PLUS": "+", "G_MINUS": "-", "G_NONE": "."
        }
