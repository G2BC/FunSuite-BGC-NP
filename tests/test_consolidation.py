"""Tests for Step 1 Consensus Merging and Consolidation Engine."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.consolidation import (
    AntiSMASHParser,
    CASSISParser,
    ConsensusMerger,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    CoreFinderParser,
    FBGMParser,
    FunBGCeXParser,
    GeneFeature,
    ICSBGCParser,
    MobilomeContext,
    RawBGC,
    RawStarship,
    SMIPSParser,
    StarfishParser,
    TOUCANParser,
    ToolEvidence,
    calculate_interval_overlap,
    consolidate_sample,
    standardize_product_class,
    standardize_scaffold_name,
    synthesize_consensus_class,
)


class TestModels:
    """Test strict Pydantic schemas and serialization."""

    def test_tool_evidence(self):
        ev = ToolEvidence(
            tool_name="antismash",
            original_id="region01",
            raw_class="NRPS",
            start=1000,
            end=25000,
            score=0.95,
            metadata={"candidate": 1},
        )
        assert ev.tool_name == "antismash"
        assert ev.start == 1000
        assert ev.end == 25000
        data = ev.model_dump()
        assert data["original_id"] == "region01"

    def test_gene_feature(self):
        gene = GeneFeature(
            locus_tag="GENE_001",
            start=1000,
            end=3000,
            strand=1,
            function="biosynthetic",
            is_core=True,
            domains=[{"id": "PF00501", "name": "Pfam:PF00501"}],
            origins=[
                ToolEvidence(
                    tool_name="corefinder",
                    original_id="GENE_001",
                    raw_class="PKS",
                    start=1000,
                    end=3000,
                )
            ],
        )
        assert gene.locus_tag == "GENE_001"
        assert gene.is_core is True
        assert len(gene.origins) == 1

    def test_mobilome_context(self):
        mob = MobilomeContext(
            is_starship_linked=True,
            element_id="ship_01",
            captain_gene="captain_01",
            distance_to_bgc=1200,
            tir_boundaries=(5000, 45000),
        )
        assert mob.is_starship_linked is True
        assert mob.distance_to_bgc == 1200

    def test_consolidated_bgc_and_report_serialization(self):
        bgc = ConsolidatedBGC(
            consolidated_id="BGC_001_scaffold_1",
            scaffold="scaffold_1",
            consensus_class="Hybrid PKS-NRPS",
            consensus_tier="High",
            max_start=1000,
            max_end=50000,
            cassis_boundaries=(1200, 48000),
            genes=[],
            tool_predictions=[
                ToolEvidence(
                    tool_name="antismash",
                    original_id="r1",
                    raw_class="NRPS",
                    start=1000,
                    end=45000,
                ),
                ToolEvidence(
                    tool_name="fbgm",
                    original_id="f1",
                    raw_class="PKS",
                    start=1500,
                    end=50000,
                ),
            ],
            mobilome=MobilomeContext(is_starship_linked=False),
        )
        report = ConsolidatedSampleReport(
            sample_id="SAMPLE_A",
            assembly_id="scaffold_1",
            created_at="2026-09-11T12:00:00Z",
            tools_detected=["antismash", "fbgm"],
            total_consolidated_bgcs=1,
            tier_summary={"High": 1, "Medium": 0, "Low": 0},
            class_summary={"Hybrid PKS-NRPS": 1},
            bgcs=[bgc],
        )
        json_str = report.model_dump_json()
        restored = ConsolidatedSampleReport.model_validate_json(json_str)
        assert restored.sample_id == "SAMPLE_A"
        assert len(restored.bgcs) == 1
        assert restored.bgcs[0].consensus_tier == "High"


class TestOntologyAndUtils:
    """Test product class ontology and coordinate utilities."""

    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("t1pks", "PKS"),
            ("PKS-like", "PKS"),
            ("t3pks", "PKS"),
            ("nrps", "NRPS"),
            ("NRPS-like", "NRPS"),
            ("hybrid pks-nrps", "Hybrid PKS-NRPS"),
            ("pks-nrps", "Hybrid PKS-NRPS"),
            ("terpene", "Terpene"),
            ("ripp", "RiPP"),
            ("lanthipeptide", "RiPP"),
            ("isocyanide", "Isocyanide"),
            ("indole", "Alkaloid"),
            ("saccharide", "Saccharide"),
            ("unknown_class_xyz", "Other"),
        ],
    )
    def test_standardize_product_class(self, raw, expected):
        assert standardize_product_class(raw) == expected

    def test_synthesize_consensus_class(self):
        # Hybrid overrides separate PKS and NRPS
        cls = synthesize_consensus_class(["PKS", "NRPS"])
        assert cls == "Hybrid PKS-NRPS"

        # Direct Hybrid
        cls = synthesize_consensus_class(["Hybrid PKS-NRPS", "PKS"])
        assert cls == "Hybrid PKS-NRPS"

        # Majority rule
        cls = synthesize_consensus_class(["Terpene", "Terpene", "RiPP"])
        assert cls == "Terpene"

        # Empty fallback
        cls = synthesize_consensus_class([])
        assert cls == "Other"

    def test_standardize_scaffold_name(self):
        known = {"NC_007194.1", "NC_007195.1"}
        assert standardize_scaffold_name("NC_007194", known) == "NC_007194.1"
        assert standardize_scaffold_name("NC_007194.1", known) == "NC_007194.1"
        assert standardize_scaffold_name("unknown_scaffold", known) == "unknown_scaffold"

    def test_calculate_interval_overlap(self):
        # Disjoint
        assert calculate_interval_overlap(100, 200, 300, 400) == 0

        # Partial overlap (150..200 = 51 bp)
        assert calculate_interval_overlap(100, 200, 150, 250) == 51

        # Identical
        assert calculate_interval_overlap(100, 200, 100, 200) == 101


class TestParsers:
    """Test parser behavior with synthetic mocks."""

    def test_antismash_parser(self, tmp_path):
        as_dir = tmp_path / "antismash"
        as_dir.mkdir()
        json_data = {
            "records": [
                {
                    "id": "NC_007194.1",
                    "areas": [
                        {
                            "start": 100,
                            "end": 20000,
                            "products": ["NRPS"],
                            "protoclusters": [{"core_genes": ["gene_01"]}],
                        }
                    ],
                    "features": [
                        {
                            "type": "CDS",
                            "location": "[100:500](+)",
                            "qualifiers": {
                                "locus_tag": ["gene_01"],
                                "gene_functions": ["biosynthetic (rule-based-clusters) NRPS"],
                            },
                        }
                    ],
                }
            ]
        }
        (as_dir / "sample.json").write_text(json.dumps(json_data), encoding="utf-8")
        parser = AntiSMASHParser()
        assert parser.can_parse(as_dir) is True
        results = parser.parse(as_dir, "sample")
        assert len(results) == 1
        assert results[0].tool_name == "antiSMASH_8"
        assert results[0].start == 100
        assert results[0].end == 20000
        assert "gene_01" in results[0].core_genes

    def test_corefinder_parser(self, tmp_path):
        cf_dir = tmp_path / "corefinder"
        cf_dir.mkdir()
        tsv_content = (
            "Gene\tStart\tEnd\tStrand\tRole\tProduct\tScore\tPfam\n"
            "gene_01\t1000\t3000\t+\tCore\tPKS\t0.98\tPF00109\n"
            "gene_02\t3500\t4500\t-\tTailoring\tMethyltransferase\t0.85\tPF08241\n"
        )
        (cf_dir / "sample_corefinder_summary.tsv").write_text(tsv_content, encoding="utf-8")
        parser = CoreFinderParser()
        assert parser.can_parse(cf_dir) is True
        results = parser.parse(cf_dir, "sample")
        assert len(results) == 1
        assert results[0].tool_name == "CoreFinder"
        assert "gene_01" in results[0].core_genes
        assert "gene_02" in results[0].all_genes

    def test_fbgm_parser(self, tmp_path):
        fbgm_dir = tmp_path / "fbgm"
        fbgm_dir.mkdir()
        csv_content = (
            "BGC_id,contig,start,end,confidence_score,classes,core_genes\n"
            "BGC_1,contig_1,5000,25000,0.92,terpene,gene_t1\n"
        )
        (fbgm_dir / "putative_BGC.csv").write_text(csv_content, encoding="utf-8")
        parser = FBGMParser()
        assert parser.can_parse(fbgm_dir) is True
        results = parser.parse(fbgm_dir, "sample")
        assert len(results) == 1
        assert results[0].tool_name == "f-BGM"
        assert results[0].raw_class == "terpene"
        assert results[0].score == 0.92

    def test_starfish_parser(self, tmp_path):
        sf_dir = tmp_path / "starfish"
        sf_dir.mkdir()
        tsv_content = (
            "Element_ID\tScaffold\tStart\tEnd\tLength\tCaptain_Gene\tCaptain_Family\tBGC_Cargo\n"
            "ship_01\tscaffold_1\t10000\t45000\t35000\tcapt_01\tCaptain_A\tNRPS\n"
        )
        (sf_dir / "starfish_elements.tsv").write_text(tsv_content, encoding="utf-8")
        parser = StarfishParser()
        assert parser.can_parse(sf_dir) is True
        bgcs = parser.parse(sf_dir, "sample")
        assert len(bgcs) == 1
        assert bgcs[0].tool_name == "starfish"
        starships = parser.parse_starships(sf_dir, "sample")
        assert len(starships) == 1
        assert starships[0].element_id == "ship_01"
        assert starships[0].captain_locus == "capt_01"


class TestConsensusMerger:
    """Test comBGC-style interval window consensus and agreement scoring."""

    def test_merge_agreement_tiers(self):
        merger = ConsensusMerger(min_overlap_bp=1)
        raw_bgcs = [
            # 4 tools overlapping on scaffold_1 -> High tier
            RawBGC(tool_name="antismash", original_id="as1", scaffold="scaffold_1", start=1000, end=30000, raw_class="NRPS"),
            RawBGC(tool_name="f-BGM", original_id="f1", scaffold="scaffold_1", start=5000, end=32000, raw_class="NRPS"),
            RawBGC(tool_name="TOUCAN", original_id="t1", scaffold="scaffold_1", start=8000, end=28000, raw_class="NRPS"),
            RawBGC(tool_name="CoreFinder", original_id="c1", scaffold="scaffold_1", start=10000, end=25000, raw_class="NRPS"),
            # 2 tools overlapping -> Medium tier
            RawBGC(tool_name="antismash", original_id="as2", scaffold="scaffold_1", start=60000, end=80000, raw_class="Terpene"),
            RawBGC(tool_name="FunBGCeX", original_id="fb1", scaffold="scaffold_1", start=65000, end=85000, raw_class="Terpene"),
            # 1 tool -> Low tier
            RawBGC(tool_name="ICSBGC", original_id="i1", scaffold="scaffold_1", start=110000, end=130000, raw_class="Isocyanide"),
        ]
        merged = merger.merge(raw_bgcs)
        assert len(merged) == 3

        tiers = {m.max_start: m.consensus_tier for m in merged}
        assert tiers[1000] == "High"
        assert tiers[60000] == "Medium"
        assert tiers[110000] == "Low"

    def test_mobilome_linking(self):
        merger = ConsensusMerger(starship_distance_cutoff=50000)
        raw_bgcs = [
            RawBGC(tool_name="antismash", original_id="as1", scaffold="scaffold_1", start=10000, end=30000, raw_class="PKS"),
        ]
        starships = [
            RawStarship(element_id="ship_1", scaffold="scaffold_1", start=35000, end=65000, captain_locus="capt_1"),
        ]
        merged = merger.merge(raw_bgcs, starships=starships)
        assert len(merged) == 1
        assert merged[0].mobilome.is_starship_linked is True
        assert merged[0].mobilome.element_id == "ship_1"
        assert merged[0].mobilome.captain_gene == "capt_1"
        assert merged[0].mobilome.distance_to_bgc == 5000  # 35000 - 30000


class TestIntegrationRealData:
    """Integration test against real multi-tool results from NC_007194.1."""

    def test_consolidate_sample_real_dataset(self, tmp_path):
        sample_dir = Path("results/NC_007194.1")
        if not sample_dir.is_dir():
            pytest.skip("results/NC_007194.1 does not exist in test environment")

        out_dir = tmp_path / "consolidated"
        report = consolidate_sample(
            sample_dir=sample_dir,
            output_dir=out_dir,
            assembly_path="data/genomes/NC_007194.1/NC_007194.1_sequence.gbk",
        )

        assert report.sample_id == "NC_007194.1"
        assert report.total_consolidated_bgcs > 0
        assert len(report.tools_detected) >= 5

        # Check serialized files
        json_file = out_dir / "fungi_bgc_consolidated.json"
        tsv_file = out_dir / "fungi_bgc_consolidated.tsv"
        gff_file = out_dir / "fungi_bgc_consolidated.gff3"

        assert json_file.is_file()
        assert tsv_file.is_file()
        assert gff_file.is_file()

        # Validate JSON content against Pydantic
        with open(json_file, encoding="utf-8") as fh:
            raw_data = json.load(fh)
        validated = ConsolidatedSampleReport.model_validate(raw_data)
        assert validated.sample_id == report.sample_id
        assert len(validated.bgcs) == len(report.bgcs)

        # Check tier distribution
        assert "High" in validated.tier_summary
        assert "Medium" in validated.tier_summary
        assert "Low" in validated.tier_summary

        # Check TSV content
        tsv_lines = tsv_file.read_text(encoding="utf-8").strip().splitlines()
        assert len(tsv_lines) == len(validated.bgcs) + 1  # header + rows

        # Check GFF3 content
        gff_lines = gff_file.read_text(encoding="utf-8").strip().splitlines()
        assert gff_lines[0] == "##gff-version 3"
        assert any("gene_cluster" in line for line in gff_lines)


class TestCliIntegration:
    """Test CLI parsing for consolidate subcommands and flags."""

    def test_cli_mine_consolidate_args(self):
        parser = build_parser()
        args = parser.parse_args(["mine-consolidate", "results/NC_007194.1", "--output-dir", "custom/out"])
        assert args.command == "mine-consolidate"
        assert args.sample_dir == "results/NC_007194.1"
        assert args.output_dir == "custom/out"
        assert args.min_overlap_bp == 1

    def test_cli_consolidate_alias(self):
        parser = build_parser()
        args = parser.parse_args(["consolidate", "results/NC_007194.1"])
        assert args.command == "consolidate"
        assert args.sample_dir == "results/NC_007194.1"

    def test_cli_mine_no_consolidate_flag(self):
        parser = build_parser()
        args = parser.parse_args(["mine", "data/genomes/NC_007194.1", "--no-consolidate"])
        assert args.command == "mine"
        assert args.no_consolidate is True
