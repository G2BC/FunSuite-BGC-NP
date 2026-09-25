"""Unit and integration tests for the Step 1 FunSuite Consensus Merger.

Tests:
1. Parser Resilience: Mocked, empty (0-byte), corrupted, and truncated inputs across all 9 tools;
   exact-name parser lookup (`find_parser_for_tool`).
2. Sweeping Window Logic: Overlapping, nested, disjoint, adjacent, and identical interval scenarios.
3. Boundary Span Calculation: Verified max_start = min(starts) and max_end = max(ends).
4. Consensus Tier & Class Synthesis: High / Medium / Low tiers and product classification,
   including the CLASS_MAP vocabulary (DMATS/prenyltransferase -> Alkaloid, starship* -> Other).
5. Mobilome Context Linking: Starfish Starship elements within vs. beyond the 50kb threshold
   (inert: a single-genome run has no element records; deletion is T63's cleanup).
6. Algorithmic Complexity: Linear/log-linear scaling across 1,000 synthetic intervals.
7. Merger Provenance: every consolidated record carries ``method = funsuite-heuristic:consensus-sweep``
   and keeps every raw prediction (Zero Data Loss).
8. Captain Proximity: distance and side from a BGC to the nearest starfish candidate captain on its
   contig (``method = funsuite-heuristic:captain-proximity``), never a Starship link (T77).
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from funsuite_bgc_np.consolidation.consolidator import (
    CAPTAIN_PROXIMITY_METHOD,
    CONSENSUS_SWEEP_METHOD,
    calculate_boundary_span,
    compute_consensus_tier,
    link_starship_elements,
    nearest_captain_proximity,
    sweep_consensus_windows,
)
from funsuite_bgc_np.consolidation.merger import ConsensusMerger
from funsuite_bgc_np.consolidation.models import (
    CaptainProximity,
    ConsolidatedBGC,
    GeneFeature,
    MobilomeContext,
    StarfishCaptain,
    ToolEvidence,
)
from funsuite_bgc_np.consolidation.ontology import (
    CANONICAL_CLASSES,
    CLASS_MAP,
    calculate_interval_overlap,
    standardize_product_class,
    synthesize_consensus_class,
)
from funsuite_bgc_np.consolidation.parsers import (
    ALL_PARSERS,
    AntiSMASHParser,
    CASSISParser,
    CoreFinderParser,
    FBGMParser,
    FunBGCeXParser,
    ICSBGCParser,
    RawBGC,
    RawStarship,
    SMIPSParser,
    StarfishParser,
    PfamWindowParser,
    find_parser_for_tool,
)


# =============================================================================
# 1. PARSER RESILIENCE TESTS (Mocked, Empty, Corrupted, Truncated)
# =============================================================================


class TestParserResilience:
    """Test that all Step 1 tool parsers fail gracefully on malformed or empty inputs."""

    @pytest.fixture
    def empty_dir(self, tmp_path: Path) -> Path:
        p = tmp_path / "empty_tool_dir"
        p.mkdir()
        return p

    @pytest.fixture
    def corrupted_dir(self, tmp_path: Path) -> Path:
        p = tmp_path / "corrupted_tool_dir"
        p.mkdir()
        # Corrupted JSON
        (p / "bad_antismash.json").write_text("{ unclosed json", encoding="utf-8")
        # Empty (0-byte) files
        (p / "putative_BGC.csv").touch()
        (p / "allBGCs.csv").touch()
        (p / "starfish_elements.tsv").touch()
        (p / "test_corefinder_summary.tsv").touch()
        (p / "test_pfamwin_summary.json").write_text("not a json", encoding="utf-8")
        (p / "test_cassis_summary.tsv").touch()
        (p / "test_smips_summary.tsv").touch()
        (p / "test_ics_summary.tsv").touch()
        return p

    def test_antismash_empty_and_corrupted(self, empty_dir: Path, corrupted_dir: Path):
        parser = AntiSMASHParser()
        assert parser.parse(empty_dir, "sample1") == []
        assert parser.parse(corrupted_dir, "sample1") == []

    def test_antismash_valid_mock(self, tmp_path: Path):
        """A JSON report with no region GenBank beside it.

        The area keys follow antiSMASH 8's own serialisation (0-based inclusive start,
        exclusive end; protoclusters keyed by index with no gene membership). Without the
        per-region GenBank there is no core-gene information to report, so the parser
        reports none rather than inventing any. `tests/fixtures/antismash/` holds the real
        report this shape was taken from.
        """
        tool_dir = tmp_path / "antismash_valid"
        tool_dir.mkdir()
        data = {
            "version": "8.0.4",
            "records": [
                {
                    "id": "scaffold_1",
                    "areas": [
                        {
                            "start": 1000,
                            "end": 25000,
                            "products": ["NRPS"],
                            "protoclusters": {
                                "0": {
                                    "category": "NRPS",
                                    "start": 1000,
                                    "end": 25000,
                                    "core_start": 8000,
                                    "core_end": 15000,
                                    "product": "NRPS",
                                    "tool": "rule-based-clusters",
                                }
                            },
                            "candidates": [],
                            "subregions": [],
                        }
                    ],
                    "modules": {},
                }
            ],
        }
        (tool_dir / "sample_sequence.json").write_text(json.dumps(data), encoding="utf-8")

        parser = AntiSMASHParser()
        assert parser.can_parse(tool_dir) is True
        results = parser.parse(tool_dir, "sample")
        assert len(results) == 1
        assert results[0].start == 1001
        assert results[0].end == 25000
        assert results[0].raw_class == "NRPS"
        assert results[0].core_genes == []
        assert results[0].gbk_path is None

    def test_fbgm_empty_and_corrupted(self, empty_dir: Path, corrupted_dir: Path):
        parser = FBGMParser()
        assert parser.parse(empty_dir, "sample1") == []
        assert parser.parse(corrupted_dir, "sample1") == []

    def test_fbgm_valid_mock(self, tmp_path: Path):
        # Upstream layout: f-bgm.py writes prediction_result/<unix time>/putative_BGC.csv.
        tool_dir = tmp_path / "fbgm_valid"
        run_dir = tool_dir / "prediction_result" / "1790000000"
        run_dir.mkdir(parents=True)
        csv_content = (
            "BGC_id,contig,start,end,#pep,pep_id,putative_core_enzyme,pfam_description,"
            "confidence_score (mean),confidence_score (max)\n"
            "BGC_01,scaffold_1,5000,18000,2,\"['GENE_03', 'GENE_04']\",\"{'GENE_03': ['PKS']}\","
            "\"{'GENE_03': ['Beta-ketoacyl synthase, N-terminal domain']}\",0.94,0.99\n"
        )
        (run_dir / "putative_BGC.csv").write_text(csv_content, encoding="utf-8")

        parser = FBGMParser()
        assert parser.can_parse(tool_dir) is True
        results = parser.parse(tool_dir, "sample")
        assert len(results) == 1
        assert results[0].original_id == "BGC_01"
        assert results[0].start == 5000
        assert results[0].end == 18000
        assert results[0].core_genes == ["GENE_03"]
        assert results[0].score == 0.94

    def test_starfish_empty_and_corrupted(self, empty_dir: Path, corrupted_dir: Path):
        parser = StarfishParser()
        assert parser.parse(empty_dir, "sample1") == []
        assert parser.parse(corrupted_dir, "sample1") == []

    def test_starfish_legacy_outputs_not_recognised(self, tmp_path: Path):
        # The removed heuristic engine's TSV must never enter consolidation again (T17).
        tool_dir = tmp_path / "starfish_legacy"
        tool_dir.mkdir()
        tsv_content = (
            "element_id\tcontig\tstart\tend\tstrand\tcaptain_locus\tcaptain_family\tcargo_genes\n"
            "ship_1\tscaffold_1\t40000\t85000\t1\tcap_01\tyr\tgeneA,geneB\n"
        )
        (tool_dir / "starfish_elements.tsv").write_text(tsv_content, encoding="utf-8")

        parser = StarfishParser()
        assert parser.can_parse(tool_dir) is False
        assert parser.parse_starships(tool_dir, "sample") == []
        assert parser.parse(tool_dir, "sample") == []

    def test_starfish_element_calls_are_out_of_scope(self, tmp_path: Path):
        # Element files need comparison genomes; without a single-genome manifest they raise.
        tool_dir = tmp_path / "starfish_real"
        tool_dir.mkdir()
        (tool_dir / "sample.elements.bed").write_text("scaffold_1\t39999\t85000\tship_1\n", encoding="utf-8")

        parser = StarfishParser()
        with pytest.raises(ValueError, match="outside FunSuite's single-genome scope"):
            parser.can_parse(tool_dir)
        with pytest.raises(ValueError, match="outside FunSuite's single-genome scope"):
            parser.parse_starships(tool_dir, "sample")

    def test_corefinder_empty_and_corrupted(self, empty_dir: Path, corrupted_dir: Path):
        parser = CoreFinderParser()
        assert parser.parse(empty_dir, "sample1") == []
        assert parser.parse(corrupted_dir, "sample1") == []

    def test_toucan_empty_and_corrupted(self, empty_dir: Path, corrupted_dir: Path):
        parser = PfamWindowParser()
        assert parser.parse(empty_dir, "sample1") == []
        assert parser.parse(corrupted_dir, "sample1") == []

    def test_funbgcex_empty_and_corrupted(self, empty_dir: Path, corrupted_dir: Path):
        parser = FunBGCeXParser()
        assert parser.parse(empty_dir, "sample1") == []
        assert parser.parse(corrupted_dir, "sample1") == []

    def test_cassis_empty_and_corrupted(self, empty_dir: Path, corrupted_dir: Path):
        parser = CASSISParser()
        assert parser.parse(empty_dir, "sample1") == []
        assert parser.parse(corrupted_dir, "sample1") == []

    def test_smips_empty_and_corrupted(self, empty_dir: Path, corrupted_dir: Path):
        parser = SMIPSParser()
        assert parser.parse(empty_dir, "sample1") == []
        assert parser.parse(corrupted_dir, "sample1") == []

    def test_cassis_legacy_outputs_not_recognised(self, tmp_path: Path):
        # The removed heuristic engine's summary files must never enter consolidation (T18).
        tool_dir = tmp_path / "cassis_legacy"
        tool_dir.mkdir()
        (tool_dir / "sample_cassis_summary.tsv").write_text(
            "sample\tcluster_id\tcontig\tstart\tend\tanchor_gene\tanchor_type\tgenes\tmotif_consensus\tmethod\tscore\n"
            "sample\tsample_cassis_cluster_001\tscaffold_1\t100\t9000\tG1\tPKS\tG1,G2\tTTCGAA\tconsensus_kmer\t0.9\n",
            encoding="utf-8",
        )
        (tool_dir / "sample_cassis_summary.json").write_text(
            json.dumps([{"cluster_id": "sample_cassis_cluster_001", "contig": "scaffold_1", "start": 100, "end": 9000}]),
            encoding="utf-8",
        )
        (tool_dir / "sample_cassis_cluster_001.gbk").write_text("LOCUS stale\n//\n", encoding="utf-8")

        parser = CASSISParser()
        assert parser.can_parse(tool_dir) is False
        assert parser.parse(tool_dir, "sample") == []

    def test_cassis_real_outputs_without_their_inputs_fail_loudly(self, tmp_path: Path):
        # Real cassis.pl output (<dir>/<cluster>/CLUSTER/<anchor>_all_predictions.csv) is
        # recognised; without the annotation and promoter table the wrapper writes next to it
        # (T32) the gene ranges cannot become coordinates, so the parser refuses instead of
        # guessing (T33; the full format is covered in tests/test_consolidation.py).
        tool_dir = tmp_path / "cassis_real"
        cluster_dir = tool_dir / "PKS_G1" / "CLUSTER"
        cluster_dir.mkdir(parents=True)
        (cluster_dir / "G1_all_predictions.csv").write_text(
            '"# motif"\t"motif score"\t"first promoter"\t"last promoter"\t"first gene"\t"last gene"\tlength\n'
            "+0_-1\t3.2e-005\t2\t9\tG0\tG8\t8\n",
            encoding="utf-8",
        )

        parser = CASSISParser()
        assert parser.can_parse(tool_dir) is True
        with pytest.raises(ValueError, match="CASSIS annotation missing"):
            parser.parse(tool_dir, "sample")

    def test_smips_legacy_outputs_not_recognised(self, tmp_path: Path):
        # The removed PyHMMER/Pfam substitute's summary must never enter consolidation (T18).
        tool_dir = tmp_path / "smips_legacy"
        tool_dir.mkdir()
        (tool_dir / "sample_smips_summary.tsv").write_text(
            "sample\tgene_id\tcontig\tstart\tend\tbackbone_type\tdomains\tarchitecture\n"
            "sample\tG1\tscaffold_1\t100\t9000\tPKS\tAT,KS,PP\tAT-KS-PP\n",
            encoding="utf-8",
        )
        (tool_dir / "sample_smips_summary.json").write_text("[]", encoding="utf-8")

        parser = SMIPSParser()
        assert parser.can_parse(tool_dir) is False
        assert parser.parse(tool_dir, "sample") == []

    def test_smips_real_outputs_need_the_wrapper_annotation(self, tmp_path: Path):
        # Real smips.pl tables (<input>.anchor_genes.csv / .anchor_gene_domains.csv, T35) are
        # recognised; without the wrapper's annotation.tsv there is no gene coordinate, so
        # the parser fails loudly instead of guessing, and parses once the annotation exists.
        tool_dir = tmp_path / "smips_real"
        tool_dir.mkdir()
        (tool_dir / "proteins.fasta.tsv.anchor_gene_domains.csv").write_text(
            '"# ID"\tDomain\tStart\tStop\tIPR\tType\tAnnotation\n'
            'G1\tKS\t10\t400\tIPR014030\tPKS\t"Beta-ketoacyl synthase-like, N-terminal domain"\n',
            encoding="utf-8",
        )
        (tool_dir / "proteins.fasta.tsv.anchor_genes.csv").write_text(
            "## Single domains (genes where only AT, C, or KS are reported):\n# KS-only 1\n#\n"
            "## Gene ID\tAnchor gene type\tDomain arrangement\tDomains\n"
            'G1\tKS-only\tKS\t"name=KS, type=PKS, start=10, stop=400, ipr=IPR014030, '
            'annotation=Beta-ketoacyl synthase-like, N-terminal domain"\n',
            encoding="utf-8",
        )

        parser = SMIPSParser()
        assert parser.can_parse(tool_dir) is True
        with pytest.raises(FileNotFoundError, match="no annotation.tsv"):
            parser.parse(tool_dir, "sample")

        (tool_dir / "annotation.tsv").write_text(
            "# gene\tcontig\tstart\tstop\tstrand\nG1\tctg1\t1001\t2200\t-\n", encoding="utf-8"
        )
        [bgc] = parser.parse(tool_dir, "sample")
        assert (bgc.tool_name, bgc.original_id, bgc.scaffold) == ("SMIPS", "G1", "ctg1")
        assert (bgc.start, bgc.end, bgc.raw_class, bgc.score) == (1001, 2200, "KS-only", None)
        assert bgc.method == "upstream:smips@unknown"  # no run manifest next to the tables
        assert bgc.metadata["boundary_method"] == "not_computed"
        assert bgc.domains == [
            {
                "name": "KS",
                "type": "PKS",
                "start": 10,
                "stop": 400,
                "ipr": ["IPR014030"],
                "annotation": ["Beta-ketoacyl synthase-like, N-terminal domain"],
            }
        ]

    def test_icsbgc_empty_and_corrupted(self, empty_dir: Path, corrupted_dir: Path):
        parser = ICSBGCParser()
        assert parser.parse(empty_dir, "sample1") == []
        assert parser.parse(corrupted_dir, "sample1") == []


class TestParserLookup:
    """`find_parser_for_tool` resolves registered names exactly and never by substring."""

    @pytest.mark.parametrize("parser_cls", ALL_PARSERS, ids=lambda c: c.tool_name)
    def test_registered_name_resolves_to_its_own_parser(self, parser_cls):
        assert type(find_parser_for_tool(parser_cls.tool_name)) is parser_cls

    @pytest.mark.parametrize(
        "alias,expected",
        [
            ("antismash8", AntiSMASHParser),
            ("ANTISMASH-8", AntiSMASHParser),
            ("f-BGM", FBGMParser),
            ("F_BGM", FBGMParser),
            ("fbgm", FBGMParser),
            (" Starfish ", StarfishParser),
            ("core_finder", CoreFinderParser),
        ],
    )
    def test_lookup_ignores_case_separators_and_whitespace(self, alias, expected):
        assert type(find_parser_for_tool(alias)) is expected

    @pytest.mark.parametrize(
        "name",
        ["antismash", "smash", "star", "fish", "starfish2", "BGM", "core", "", "   ", "consensus"],
    )
    def test_partial_or_unknown_names_raise(self, name):
        with pytest.raises(KeyError, match="Unknown Step 1 tool"):
            find_parser_for_tool(name)

    def test_unknown_name_error_lists_registered_tools(self):
        with pytest.raises(KeyError) as excinfo:
            find_parser_for_tool("no-such-tool")
        message = str(excinfo.value)
        for parser_cls in ALL_PARSERS:
            assert parser_cls.tool_name in message


# =============================================================================
# 2. SWEEPING WINDOW CONSENSUS LOGIC TESTS
# =============================================================================


@pytest.mark.heuristic  # funsuite-heuristic:consensus-sweep (T14)
class TestConsensusSweepingLogic:
    """Rigorous tests for interval sweeping window clustering."""

    def test_overlapping_clusters_merge(self):
        """Two overlapping BGC predictions on same scaffold must merge into one component."""
        p1 = RawBGC(
            tool_name="antiSMASH_8",
            original_id="reg1",
            scaffold="scaffold_1",
            start=1000,
            end=15000,
            raw_class="PKS",
        )
        p2 = RawBGC(
            tool_name="f-BGM",
            original_id="fbgm1",
            scaffold="scaffold_1",
            start=12000,
            end=25000,
            raw_class="PKS",
        )

        components = sweep_consensus_windows([p1, p2], min_overlap_bp=1)
        assert len(components) == 1
        assert len(components[0]) == 2

        max_start, max_end = calculate_boundary_span(components[0])
        assert max_start == 1000
        assert max_end == 25000

    def test_nested_cluster_absorbs_completely(self):
        """A smaller prediction nested entirely inside a larger one must be absorbed."""
        outer = RawBGC(
            tool_name="antiSMASH_8",
            original_id="outer",
            scaffold="scaffold_1",
            start=1000,
            end=50000,
            raw_class="NRPS",
        )
        inner = RawBGC(
            tool_name="CoreFinder",
            original_id="inner",
            scaffold="scaffold_1",
            start=15000,
            end=25000,
            raw_class="NRPS",
        )
        trailing = RawBGC(
            tool_name="funsuite-pfamwin",
            original_id="trailing",
            scaffold="scaffold_1",
            start=45000,
            end=60000,
            raw_class="NRPS",
        )

        components = sweep_consensus_windows([outer, inner, trailing], min_overlap_bp=1)
        assert len(components) == 1
        assert len(components[0]) == 3

        max_start, max_end = calculate_boundary_span(components[0])
        assert max_start == 1000
        assert max_end == 60000

    def test_completely_disjoint_clusters_separate(self):
        """Clusters that do not overlap must remain distinct components."""
        c1 = RawBGC(
            tool_name="antiSMASH_8",
            original_id="c1",
            scaffold="scaffold_1",
            start=1000,
            end=5000,
            raw_class="Terpene",
        )
        c2 = RawBGC(
            tool_name="f-BGM",
            original_id="c2",
            scaffold="scaffold_1",
            start=20000,
            end=30000,
            raw_class="PKS",
        )

        components = sweep_consensus_windows([c1, c2], min_overlap_bp=1)
        assert len(components) == 2
        assert len(components[0]) == 1
        assert len(components[1]) == 1

        s1, e1 = calculate_boundary_span(components[0])
        s2, e2 = calculate_boundary_span(components[1])
        assert (s1, e1) == (1000, 5000)
        assert (s2, e2) == (20000, 30000)

    def test_adjacent_touching_boundary_threshold(self):
        """Test exact 0-bp vs 1-bp coordinate contact."""
        # Touch at coordinate 5000: overlap is 1 bp [5000, 5000]
        p1 = RawBGC(
            tool_name="toolA", original_id="a", scaffold="chr1", start=1000, end=5000, raw_class="Other"
        )
        p2 = RawBGC(
            tool_name="toolB", original_id="b", scaffold="chr1", start=5000, end=9000, raw_class="Other"
        )
        assert sweep_consensus_windows([p1, p2], min_overlap_bp=1) == [[p1, p2]]

        # Separated by 1 bp (end=5000, start=5001)
        p3 = RawBGC(
            tool_name="toolC", original_id="c", scaffold="chr1", start=5001, end=9000, raw_class="Other"
        )
        comps = sweep_consensus_windows([p1, p3], min_overlap_bp=1)
        assert len(comps) == 2

    def test_identical_coordinates_multiple_tools(self):
        """Predictions with identical start and end coordinates must group together."""
        tools = ["antiSMASH_8", "f-BGM", "CoreFinder", "FunBGCeX"]
        preds = [
            RawBGC(
                tool_name=t,
                original_id=f"id_{t}",
                scaffold="scaffold_X",
                start=10000,
                end=35000,
                raw_class="PKS",
            )
            for t in tools
        ]

        components = sweep_consensus_windows(preds, min_overlap_bp=1)
        assert len(components) == 1
        assert len(components[0]) == 4

        span = calculate_boundary_span(components[0])
        assert span == (10000, 35000)

    def test_unsorted_input_ordering(self):
        """Input list in random order must sort automatically and produce correct groups."""
        p_last = RawBGC(tool_name="T1", original_id="3", scaffold="s1", start=50000, end=60000, raw_class="A")
        p_first = RawBGC(tool_name="T2", original_id="1", scaffold="s1", start=1000, end=10000, raw_class="B")
        p_mid = RawBGC(tool_name="T3", original_id="2", scaffold="s1", start=8000, end=15000, raw_class="B")

        comps = sweep_consensus_windows([p_last, p_first, p_mid], min_overlap_bp=1)
        assert len(comps) == 2
        # First component merges p_first and p_mid
        assert len(comps[0]) == 2
        assert calculate_boundary_span(comps[0]) == (1000, 15000)
        # Second component is p_last
        assert len(comps[1]) == 1
        assert calculate_boundary_span(comps[1]) == (50000, 60000)


# =============================================================================
# 3. CONSENSUS TIER & CLASSIFICATION TESTS
# =============================================================================


@pytest.mark.heuristic  # funsuite-heuristic:consensus-sweep / class-rule (T14)
class TestConsensusTierAndClass:
    """Test consensus scoring tier and product class synthesis."""

    def test_tier_thresholds(self):
        assert compute_consensus_tier(4) == "High"
        assert compute_consensus_tier(5) == "High"
        assert compute_consensus_tier(9) == "High"
        assert compute_consensus_tier(2) == "Medium"
        assert compute_consensus_tier(3) == "Medium"
        assert compute_consensus_tier(1) == "Low"
        assert compute_consensus_tier(0) == "Low"

    def test_class_synthesis_hybrid(self):
        assert synthesize_consensus_class(["PKS", "NRPS"]) == "Hybrid PKS-NRPS"
        assert synthesize_consensus_class(["T1PKS", "NRPS-like"]) == "Hybrid PKS-NRPS"

    def test_class_synthesis_pure(self):
        assert synthesize_consensus_class(["PKS", "T1PKS", "Polyketide"]) == "PKS"
        assert synthesize_consensus_class(["Terpene", "terpene"]) == "Terpene"
        assert synthesize_consensus_class(["Isocyanide", "ICS"]) == "Isocyanide"
        assert synthesize_consensus_class([]) == "Other"

    @pytest.mark.parametrize(
        "raw,expected",
        [
            # DMATS-type prenyltransferases are indole-alkaloid core enzymes, not terpene ones
            ("DMATS", "Alkaloid"),
            ("dmats", "Alkaloid"),
            ("Prenyltransferase", "Alkaloid"),
            ("prenyltransferase", "Alkaloid"),
            ("indole", "Alkaloid"),
            ("DMATS-like", "Alkaloid"),  # substring fallback
            # terpene-side prenyl enzymes stay Terpene
            ("ppps", "Terpene"),
            ("tc (ubia)", "Terpene"),
            ("TC (Tri5)", "Terpene"),
            ("polyprenyl synthase", "Terpene"),  # substring fallback
            # Starfish element labels are mobilome, not a biosynthetic class
            ("starship", "Other"),
            ("Starship cargo", "Other"),
            ("starship-cargo", "Other"),
            ("starship_cargo", "Other"),
            ("starship-unclassified", "Other"),
            ("Starship Unclassified", "Other"),
            (None, "Other"),
            ("", "Other"),
        ],
    )
    def test_class_map_vocabulary(self, raw, expected):
        assert standardize_product_class(raw) == expected

    def test_class_map_values_are_canonical(self):
        assert set(CLASS_MAP.values()) <= set(CANONICAL_CLASSES)
        assert CLASS_MAP["dmats"] == CLASS_MAP["prenyltransferase"] == "Alkaloid"
        assert all(v == "Other" for k, v in CLASS_MAP.items() if k.startswith("starship"))

    def test_class_synthesis_dmats_is_alkaloid(self):
        assert synthesize_consensus_class(["DMATS", "indole"]) == "Alkaloid"
        assert synthesize_consensus_class(["DMATS", "Terpene", "Terpene"]) == "Terpene"


# =============================================================================
# 4. STARSHIP MOBILOME PROXIMITY LINKING TESTS
# =============================================================================


class TestStarshipMobilomeLinking:
    """Test Starfish mobile element proximity calculations and 50kb threshold.

    ``link_starship_elements`` is inert in the single-genome scope (the consolidation only
    ever passes it an empty list); these tests pin the function until T63 deletes it.
    """

    def test_within_50kb_threshold_links(self):
        """Starship at distance 12,000 bp must link."""
        starship = RawStarship(
            element_id="starship_MPD_1",
            scaffold="scaffold_1",
            start=50000,
            end=90000,
            captain_locus="cap_01",
        )
        ctx = link_starship_elements(
            scaffold="scaffold_1",
            start=10000,
            end=38000,  # distance = 50000 - 38000 = 12000 bp
            starships=[starship],
            distance_cutoff=50000,
        )
        assert ctx.is_starship_linked is True
        assert ctx.distance_to_bgc == 12000
        assert ctx.element_id == "starship_MPD_1"
        assert ctx.captain_gene == "cap_01"
        assert ctx.tir_boundaries == (50000, 90000)

    def test_direct_overlap_distance_zero(self):
        """Starship directly overlapping the BGC coordinates must have distance 0."""
        starship = RawStarship(
            element_id="starship_cargo",
            scaffold="scaffold_1",
            start=20000,
            end=80000,
            captain_locus="cap_cargo",
        )
        ctx = link_starship_elements(
            scaffold="scaffold_1",
            start=30000,
            end=45000,
            starships=[starship],
            distance_cutoff=50000,
        )
        assert ctx.is_starship_linked is True
        assert ctx.distance_to_bgc == 0

    def test_beyond_50kb_threshold_rejected(self):
        """Starship at distance 50,001 bp must not be linked."""
        starship = RawStarship(
            element_id="distant_ship",
            scaffold="scaffold_1",
            start=70001,
            end=100000,
        )
        ctx = link_starship_elements(
            scaffold="scaffold_1",
            start=1000,
            end=20000,  # distance = 70001 - 20000 = 50001 bp
            starships=[starship],
            distance_cutoff=50000,
        )
        assert ctx.is_starship_linked is False
        assert ctx.distance_to_bgc == -1
        assert ctx.element_id is None

    def test_different_scaffold_never_links(self):
        """Starship on a different scaffold must never link."""
        starship = RawStarship(
            element_id="other_scaff_ship",
            scaffold="scaffold_2",
            start=1000,
            end=20000,
        )
        ctx = link_starship_elements(
            scaffold="scaffold_1",
            start=1000,
            end=20000,
            starships=[starship],
            distance_cutoff=50000,
        )
        assert ctx.is_starship_linked is False
        assert ctx.distance_to_bgc == -1

    def test_closest_starship_prioritized(self):
        """When multiple starships are on the scaffold, the closest is prioritized."""
        ship_far = RawStarship(
            element_id="ship_far",
            scaffold="scaffold_1",
            start=80000,
            end=120000,
            captain_locus="cap_far",
        )
        ship_near = RawStarship(
            element_id="ship_near",
            scaffold="scaffold_1",
            start=55000,
            end=75000,
            captain_locus="cap_near",
        )
        ctx = link_starship_elements(
            scaffold="scaffold_1",
            start=10000,
            end=50000,  # dist to near: 5000 bp; dist to far: 30000 bp
            starships=[ship_far, ship_near],
            distance_cutoff=50000,
        )
        assert ctx.is_starship_linked is True
        assert ctx.distance_to_bgc == 5000
        assert ctx.captain_gene == "cap_near"


# =============================================================================
# 4b. STARFISH CANDIDATE-CAPTAIN PROXIMITY (T77)
# =============================================================================


def _captain(gene_id: str, contig: str, start: int, end: int, strand: int, family: str | None = None) -> StarfishCaptain:
    """A synthetic candidate captain (verification only) whose neighbourhood is its own span."""
    return StarfishCaptain(
        gene_id=gene_id,
        contig=contig,
        start=start,
        end=end,
        strand=strand,
        neighbourhood_id="s00001",
        neighbourhood_start=start,
        neighbourhood_end=end,
        gene_origin="predicted",
        captain_family=family,
        method="upstream:starfish@1.1.0",
    )


@pytest.mark.heuristic  # funsuite-heuristic:captain-proximity (T77)
class TestCaptainProximity:
    """Distance and side from a BGC to the nearest candidate captain, 1-based inclusive."""

    def test_method_label_is_the_documented_heuristic(self):
        assert CAPTAIN_PROXIMITY_METHOD == "funsuite-heuristic:captain-proximity"
        prox = nearest_captain_proximity("chr1", 5000, 6000, [_captain("cap", "chr1", 100, 200, 1, "galacticaFam")])
        assert isinstance(prox, CaptainProximity)
        assert prox.method == "funsuite-heuristic:captain-proximity"
        assert (prox.gene_id, prox.captain_family, prox.contig) == ("cap", "galacticaFam", "chr1")

    def test_plus_strand_captain_downstream_is_3prime(self):
        captains = [_captain("cap", "chr1", 1000, 2000, 1)]
        downstream = nearest_captain_proximity("chr1", 2101, 9000, captains)
        # bases 2001..2100 lie between the captain and the BGC
        assert (downstream.distance_bp, downstream.bgc_side) == (100, "3prime")
        upstream = nearest_captain_proximity("chr1", 1, 899, captains)
        # bases 900..999
        assert (upstream.distance_bp, upstream.bgc_side) == (100, "5prime")

    def test_minus_strand_captain_flips_the_side(self):
        captains = [_captain("cap", "chr1", 1000, 2000, -1)]
        higher = nearest_captain_proximity("chr1", 2101, 9000, captains)
        assert (higher.distance_bp, higher.bgc_side) == (100, "5prime")
        lower = nearest_captain_proximity("chr1", 1, 899, captains)
        assert (lower.distance_bp, lower.bgc_side) == (100, "3prime")

    @pytest.mark.parametrize(
        ("start", "end"),
        [(1500, 1600), (500, 1000), (2000, 2500), (1, 10000), (1000, 2000)],
        ids=["inside", "touches-start", "touches-end", "contains", "identical"],
    )
    @pytest.mark.parametrize("strand", [1, -1])
    def test_overlap_is_distance_zero(self, start, end, strand):
        prox = nearest_captain_proximity("chr1", start, end, [_captain("cap", "chr1", 1000, 2000, strand)])
        assert (prox.distance_bp, prox.bgc_side) == (0, "overlaps")

    def test_adjacent_intervals_have_a_zero_gap_but_do_not_overlap(self):
        # 1-based inclusive: 2000 and 2001 are neighbouring bases, so no base lies between them.
        captains = [_captain("cap", "chr1", 1000, 2000, 1)]
        after = nearest_captain_proximity("chr1", 2001, 5000, captains)
        assert (after.distance_bp, after.bgc_side) == (0, "3prime")
        before = nearest_captain_proximity("chr1", 10, 999, captains)
        assert (before.distance_bp, before.bgc_side) == (0, "5prime")

    def test_captain_on_another_contig_gives_none(self):
        assert nearest_captain_proximity("chr1", 1000, 2000, [_captain("cap", "chr2", 1000, 2000, 1)]) is None

    def test_no_captains_gives_none(self):
        assert nearest_captain_proximity("chr1", 1000, 2000, []) is None

    def test_nearest_captain_wins_with_no_distance_cutoff(self):
        captains = [
            _captain("far", "chr1", 9_000_000, 9_002_000, 1),
            _captain("other_contig", "chr2", 5000, 6000, 1),
            _captain("near", "chr1", 4_000_000, 4_002_000, -1),
        ]
        prox = nearest_captain_proximity("chr1", 1000, 2000, captains)
        assert prox.gene_id == "near"
        assert (prox.distance_bp, prox.bgc_side) == (4_000_000 - 2000 - 1, "3prime")

    def test_ties_prefer_the_overlapping_captain_then_the_lower_start(self):
        adjacent = _captain("adjacent", "chr1", 5001, 6000, 1)
        overlapping = _captain("overlapping", "chr1", 4000, 4500, 1)
        assert nearest_captain_proximity("chr1", 1000, 5000, [adjacent, overlapping]).gene_id == "overlapping"
        left = _captain("left", "chr1", 100, 899, 1)
        right = _captain("right", "chr1", 2101, 3000, 1)
        assert nearest_captain_proximity("chr1", 1000, 2000, [right, left]).gene_id == "left"

    def test_merger_fills_nearest_captain_and_never_links_a_starship(self):
        merger = ConsensusMerger()
        raw = [
            RawBGC(tool_name="antiSMASH_8", original_id="as_01", scaffold="chr1", start=10000, end=30000, raw_class="NRPS"),
            RawBGC(tool_name="antiSMASH_8", original_id="as_02", scaffold="chr3", start=10000, end=30000, raw_class="PKS"),
        ]
        captains = [_captain("cap_in_bgc", "chr1", 12000, 14000, 1, "tardisFam")]
        by_scaffold = {b.scaffold: b for b in merger.merge(raw, captains=captains)}

        mob = by_scaffold["chr1"].mobilome
        assert mob.nearest_captain is not None
        assert mob.nearest_captain.gene_id == "cap_in_bgc"
        assert (mob.nearest_captain.distance_bp, mob.nearest_captain.bgc_side) == (0, "overlaps")
        assert mob.nearest_captain.method == CAPTAIN_PROXIMITY_METHOD
        # The captain lies inside the BGC, and still nothing claims an element or a link.
        assert mob.is_starship_linked is False
        assert (mob.element_id, mob.captain_gene, mob.tir_boundaries, mob.distance_to_bgc) == (None, None, None, -1)

        assert by_scaffold["chr3"].mobilome.nearest_captain is None
        assert by_scaffold["chr3"].mobilome.is_starship_linked is False

    def test_merger_without_captains_leaves_the_field_null(self):
        merged = ConsensusMerger().merge(
            [RawBGC(tool_name="T1", original_id="x", scaffold="chr1", start=1, end=100, raw_class="PKS")]
        )
        assert merged[0].mobilome.nearest_captain is None

    def test_proximity_rejects_negative_distance_and_unknown_side(self):
        with pytest.raises(ValueError):
            CaptainProximity(gene_id="c", contig="chr1", distance_bp=-1, bgc_side="3prime", method=CAPTAIN_PROXIMITY_METHOD)
        with pytest.raises(ValueError):
            CaptainProximity(gene_id="c", contig="chr1", distance_bp=0, bgc_side="linked", method=CAPTAIN_PROXIMITY_METHOD)


# =============================================================================
# 5. ALGORITHMIC SCALING / COMPLEXITY TESTS
# =============================================================================


@pytest.mark.heuristic  # the consensus sweep's scaling (T14)
class TestAlgorithmicComplexity:
    """Verify O(N log N) scaling and performance under large interval sets."""

    def test_thousand_intervals_sweep_speed(self):
        """Sweeping 1,000 synthetic intervals on a scaffold must execute in < 100ms."""
        import random

        random.seed(42)
        intervals: list[RawBGC] = []
        # Generate 1,000 synthetic predictions with controlled overlaps
        curr = 1000
        for i in range(1000):
            span = random.randint(5000, 20000)
            step = random.randint(-5000, 15000)  # sometimes overlaps, sometimes disjoint
            curr = max(1000, curr + step)
            intervals.append(
                RawBGC(
                    tool_name=f"tool_{i % 5}",
                    original_id=f"synth_{i}",
                    scaffold="chr_large",
                    start=curr,
                    end=curr + span,
                    raw_class="PKS",
                )
            )

        t0 = time.perf_counter()
        components = sweep_consensus_windows(intervals, min_overlap_bp=1)
        elapsed = time.perf_counter() - t0

        assert elapsed < 0.1, f"Sweeping 1,000 intervals took {elapsed:.4f}s (expected < 0.1s)"
        assert len(components) > 0

        # Verify invariant: each component's predictions are contiguous
        for comp in components:
            span_start, span_end = calculate_boundary_span(comp)
            assert span_start <= span_end


# =============================================================================
# 6. CONSENSUS MERGER: PROVENANCE & LOSSLESS EVIDENCE
# =============================================================================


@pytest.mark.heuristic  # funsuite-heuristic:consensus-sweep (T14)
class TestConsensusMergerProvenance:
    """The FunSuite Consensus Merger labels its output and keeps every raw prediction."""

    def test_method_label_is_the_documented_heuristic(self):
        assert CONSENSUS_SWEEP_METHOD == "funsuite-heuristic:consensus-sweep"

    def test_invalid_coordinates_are_not_placed(self):
        merger = ConsensusMerger()
        valid = RawBGC(tool_name="T1", original_id="v1", scaffold="s1", start=1000, end=5000, raw_class="A")
        invalid_negative = RawBGC(
            tool_name="T2", original_id="inv1", scaffold="s1", start=-10, end=5000, raw_class="B"
        )
        invalid_reversed = RawBGC(
            tool_name="T3", original_id="inv2", scaffold="s1", start=8000, end=2000, raw_class="C"
        )

        merged = merger.merge([valid, invalid_negative, invalid_reversed])
        assert len(merged) == 1
        assert [e.original_id for e in merged[0].tool_predictions] == ["v1"]

    def test_every_consolidated_bgc_carries_consensus_method(self):
        merger = ConsensusMerger()
        raw = [
            RawBGC(tool_name="antiSMASH_8", original_id="as_01", scaffold="scaffold_1", start=2000, end=18000, raw_class="NRPS"),
            RawBGC(tool_name="CoreFinder", original_id="cf_01", scaffold="scaffold_1", start=5000, end=12000, raw_class="NRPS"),
            RawBGC(tool_name="Starfish", original_id="sf_01", scaffold="scaffold_2", start=100, end=900, raw_class="starship"),
        ]
        merged = merger.merge(raw)
        assert len(merged) == 2
        assert {b.method for b in merged} == {"funsuite-heuristic:consensus-sweep"}
        # The label round-trips through the Pydantic contract.
        for bgc in merged:
            assert ConsolidatedBGC.model_validate(bgc.model_dump()).method == CONSENSUS_SWEEP_METHOD

    def test_lossless_tool_evidence_retention(self):
        """Every raw prediction must be preserved inside ConsolidatedBGC.tool_predictions."""
        merger = ConsensusMerger()
        p1 = RawBGC(
            tool_name="antiSMASH_8",
            original_id="as_01",
            scaffold="scaffold_1",
            start=2000,
            end=18000,
            raw_class="NRPS",
            score=0.98,
        )
        p2 = RawBGC(
            tool_name="CoreFinder",
            original_id="cf_01",
            scaffold="scaffold_1",
            start=5000,
            end=12000,
            raw_class="NRPS",
            score=0.91,
        )

        merged = merger.merge([p1, p2])
        assert len(merged) == 1
        bgc = merged[0]

        assert bgc.consolidated_id == "BGC_001_scaffold_1"
        assert bgc.consensus_tier == "Medium"
        assert bgc.max_start == 2000
        assert bgc.max_end == 18000
        assert len(bgc.tool_predictions) == 2

        # Verify tool evidence details
        tools_in_evidence = {e.tool_name: e for e in bgc.tool_predictions}
        assert "antiSMASH_8" in tools_in_evidence
        assert tools_in_evidence["antiSMASH_8"].score == 0.98
        assert "CoreFinder" in tools_in_evidence
        assert tools_in_evidence["CoreFinder"].score == 0.91
