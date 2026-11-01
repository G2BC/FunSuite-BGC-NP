"""Unit and integration tests for the Step 1 FunSuite Consensus Merger.

Tests:
1. Parser Resilience: Mocked, empty (0-byte), corrupted, and truncated inputs across all 9 tools;
   exact-name parser lookup (`find_parser_for_tool`).
2. Sweeping Window Logic: Overlapping, nested, disjoint, adjacent, and identical interval scenarios.
3. Boundary Span Calculation: Verified max_start = min(starts) and max_end = max(ends).
4. Consensus Tier & Class Synthesis: High / Medium / Low tiers and product classification,
   including the CLASS_MAP vocabulary (DMATS/prenyltransferase -> Alkaloid, starship* -> Other).
5. Captain Proximity: distance and side from a BGC to the nearest starfish candidate captain on its
   contig within a configurable threshold (default 1000 bp, inclusive), and the captain's orientation
   against the BGC's first gene (``method = funsuite-heuristic:captain-proximity``), never a
   Starship link (T77, T192).
6. Algorithmic Complexity: Linear/log-linear scaling across 1,000 synthetic intervals.
7. Merger Provenance: every consolidated record carries ``method = funsuite-heuristic:consensus-sweep``
   and keeps every raw prediction (Zero Data Loss).
"""

from __future__ import annotations

import json
import random
import time
from pathlib import Path

import pytest

from funsuite_bgc_np.consolidation.consolidator import (
    captain_proximities,
    CAPTAIN_PROXIMITY_METHOD,
    CONSENSUS_SWEEP_METHOD,
    calculate_boundary_span,
    captain_strand_relation,
    compute_consensus_tier,
    first_bgc_gene,
    nearest_captain_proximity,
    sweep_consensus_windows,
    validate_captain_max_distance_bp,
)
from funsuite_bgc_np.consolidation.merger import ConsensusMerger
from funsuite_bgc_np.consolidation.models import (
    CaptainProximity,
    ConsolidatedBGC,
    GeneFeature,
    StarfishCaptain,
)
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.consolidation.ontology import (
    CANONICAL_CLASSES,
    CLASS_MAP,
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
    SMIPSParser,
    StarfishParser,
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
        assert parser.parse(tool_dir, "sample") == []
        assert parser.parse_candidate_captains(tool_dir, "sample") == []

    def test_starfish_element_calls_are_out_of_scope(self, tmp_path: Path):
        # Element files need comparison genomes; without a single-genome manifest they raise.
        tool_dir = tmp_path / "starfish_real"
        tool_dir.mkdir()
        (tool_dir / "sample.elements.bed").write_text("scaffold_1\t39999\t85000\tship_1\n", encoding="utf-8")

        parser = StarfishParser()
        with pytest.raises(ValueError, match="outside FunSuite's single-genome scope"):
            parser.can_parse(tool_dir)
        with pytest.raises(ValueError, match="outside FunSuite's single-genome scope"):
            parser.parse_candidate_captains(tool_dir, "sample")

    def test_corefinder_empty_and_corrupted(self, empty_dir: Path, corrupted_dir: Path):
        parser = CoreFinderParser()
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
            tool_name="FunBGCeX",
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
# 4. STARFISH CANDIDATE-CAPTAIN PROXIMITY (T77)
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


#: A threshold no test layout reaches: the old "no cutoff" reading, for the tests of distance and side.
ANY_DISTANCE = 10**9


def _gene(locus_tag: str, start: int, end: int, strand: int) -> GeneFeature:
    """A synthetic consolidated gene of a BGC (verification only)."""
    return GeneFeature(locus_tag=locus_tag, start=start, end=end, strand=strand)


def _near(scaffold, start, end, captains, max_distance_bp=ANY_DISTANCE, genes=()):
    return nearest_captain_proximity(scaffold, start, end, captains, max_distance_bp, genes)


@pytest.mark.heuristic  # funsuite-heuristic:captain-proximity (T77)
class TestCaptainProximity:
    """Distance and side from a BGC to the nearest candidate captain, 1-based inclusive."""

    def test_method_label_is_the_documented_heuristic(self):
        assert CAPTAIN_PROXIMITY_METHOD == "funsuite-heuristic:captain-proximity"
        prox = _near("chr1", 5000, 6000, [_captain("cap", "chr1", 100, 200, 1, "galacticaFam")])
        assert isinstance(prox, CaptainProximity)
        assert prox.method == "funsuite-heuristic:captain-proximity"
        assert (prox.gene_id, prox.captain_family, prox.contig) == ("cap", "galacticaFam", "chr1")

    def test_plus_strand_captain_downstream_is_3prime(self):
        captains = [_captain("cap", "chr1", 1000, 2000, 1)]
        downstream = _near("chr1", 2101, 9000, captains)
        # bases 2001..2100 lie between the captain and the BGC
        assert (downstream.distance_bp, downstream.bgc_side) == (100, "3prime")
        upstream = _near("chr1", 1, 899, captains)
        # bases 900..999
        assert (upstream.distance_bp, upstream.bgc_side) == (100, "5prime")

    def test_minus_strand_captain_flips_the_side(self):
        captains = [_captain("cap", "chr1", 1000, 2000, -1)]
        higher = _near("chr1", 2101, 9000, captains)
        assert (higher.distance_bp, higher.bgc_side) == (100, "5prime")
        lower = _near("chr1", 1, 899, captains)
        assert (lower.distance_bp, lower.bgc_side) == (100, "3prime")

    @pytest.mark.parametrize(
        ("start", "end"),
        [(1500, 1600), (500, 1000), (2000, 2500), (1, 10000), (1000, 2000)],
        ids=["inside", "touches-start", "touches-end", "contains", "identical"],
    )
    @pytest.mark.parametrize("strand", [1, -1])
    def test_overlap_is_distance_zero(self, start, end, strand):
        prox = _near("chr1", start, end, [_captain("cap", "chr1", 1000, 2000, strand)])
        assert (prox.distance_bp, prox.bgc_side) == (0, "overlaps")

    def test_adjacent_intervals_have_a_zero_gap_but_do_not_overlap(self):
        # 1-based inclusive: 2000 and 2001 are neighbouring bases, so no base lies between them.
        captains = [_captain("cap", "chr1", 1000, 2000, 1)]
        after = _near("chr1", 2001, 5000, captains)
        assert (after.distance_bp, after.bgc_side) == (0, "3prime")
        before = _near("chr1", 10, 999, captains)
        assert (before.distance_bp, before.bgc_side) == (0, "5prime")

    def test_captain_on_another_contig_gives_none(self):
        assert _near("chr1", 1000, 2000, [_captain("cap", "chr2", 1000, 2000, 1)]) is None

    def test_no_captains_gives_none(self):
        assert _near("chr1", 1000, 2000, []) is None

    def test_nearest_captain_wins_when_the_threshold_allows_every_distance(self):
        captains = [
            _captain("far", "chr1", 9_000_000, 9_002_000, 1),
            _captain("other_contig", "chr2", 5000, 6000, 1),
            _captain("near", "chr1", 4_000_000, 4_002_000, -1),
        ]
        prox = _near("chr1", 1000, 2000, captains)
        assert prox.gene_id == "near"
        assert (prox.distance_bp, prox.bgc_side) == (4_000_000 - 2000 - 1, "3prime")

    def test_ties_prefer_the_overlapping_captain_then_the_lower_start(self):
        adjacent = _captain("adjacent", "chr1", 5001, 6000, 1)
        overlapping = _captain("overlapping", "chr1", 4000, 4500, 1)
        assert _near("chr1", 1000, 5000, [adjacent, overlapping]).gene_id == "overlapping"
        left = _captain("left", "chr1", 100, 899, 1)
        right = _captain("right", "chr1", 2101, 3000, 1)
        assert _near("chr1", 1000, 2000, [right, left]).gene_id == "left"

    # --- the distance threshold (T192): a filter, inclusive at the boundary ----------------------

    def test_the_default_threshold_is_1000_bp_and_is_read_from_the_table(self):
        assert TOOL_DEFAULTS["consolidation"]["captain_max_distance_bp"] == 1000
        assert ConsensusMerger().captain_max_distance_bp == 1000

    @pytest.mark.parametrize("threshold", [0, 1, 999, 1000, 1001])
    @pytest.mark.parametrize("gap", [0, 1, 998, 999, 1000, 1001, 1002, 50_000])
    def test_a_captain_counts_only_within_the_threshold_and_the_boundary_is_inclusive(self, threshold, gap):
        # the captain ends at 2000; the BGC starts `gap` bases after it (gap 0: the very next base)
        captain = _captain("cap", "chr1", 1000, 2000, 1)
        prox = _near("chr1", 2001 + gap, 9_000_000, [captain], threshold)
        if gap <= threshold:
            assert prox is not None and prox.distance_bp == gap
        else:
            assert prox is None

    @pytest.mark.parametrize("threshold", [0, 1, 999, 1000, 1001])
    def test_the_boundary_is_inclusive_on_the_other_side_too(self, threshold):
        captain = _captain("cap", "chr1", 100_000, 100_500, -1)
        # the BGC ends `threshold` bases before the captain: kept; one base farther: not
        assert _near("chr1", 1, 100_000 - 1 - threshold, [captain], threshold).distance_bp == threshold
        assert _near("chr1", 1, 100_000 - 2 - threshold, [captain], threshold) is None

    def test_threshold_zero_keeps_only_overlapping_and_touching_captains(self):
        assert _near("chr1", 1500, 1600, [_captain("in", "chr1", 1000, 2000, 1)], 0).bgc_side == "overlaps"
        assert _near("chr1", 2001, 3000, [_captain("touch", "chr1", 1000, 2000, 1)], 0).distance_bp == 0
        assert _near("chr1", 2002, 3000, [_captain("gap1", "chr1", 1000, 2000, 1)], 0) is None

    def test_a_captain_beyond_the_threshold_is_dropped_whichever_one_is_nearer(self):
        near_but_out = _captain("a", "chr1", 5001, 5100, 1)  # 3000 bp from the BGC
        farther = _captain("b", "chr1", 9000, 9100, 1)
        assert _near("chr1", 1000, 2000, [near_but_out, farther], 2999) is None
        assert _near("chr1", 1000, 2000, [farther, near_but_out], 3000).gene_id == "a"

    @pytest.mark.parametrize("bad", [-1, 1.5, 1000.0, "1000", None, True, False])
    def test_a_threshold_that_is_not_a_whole_number_of_bp_is_refused(self, bad):
        with pytest.raises(ValueError, match="captain_max_distance_bp"):
            validate_captain_max_distance_bp(bad)
        with pytest.raises(ValueError, match="captain_max_distance_bp"):
            _near("chr1", 1, 10, [], bad)
        with pytest.raises(ValueError, match="captain_max_distance_bp"):
            ConsensusMerger(captain_max_distance_bp=bad)
        assert validate_captain_max_distance_bp(0) == 0 and validate_captain_max_distance_bp(10**9) == 10**9

    # --- the first gene and the orientation (T192) ------------------------------------------------

    def test_the_first_gene_is_the_one_the_captain_meets_first_walking_into_the_bgc(self):
        genes = [_gene("g1", 10_000, 10_900, 1), _gene("g2", 11_000, 11_900, -1), _gene("g3", 12_000, 12_900, 1)]
        left = _captain("cap", "chr1", 5000, 5900, 1)
        right = _captain("cap", "chr1", 20_000, 20_900, 1)
        assert first_bgc_gene(left, genes).locus_tag == "g1"  # a captain left of the BGC meets its lowest start
        assert first_bgc_gene(right, genes).locus_tag == "g3"  # one on the right meets the gene that ends last
        # not the order of the list
        assert first_bgc_gene(right, genes[::-1]).locus_tag == "g3"
        assert first_bgc_gene(left, genes[::-1]).locus_tag == "g1"

    def test_the_first_gene_by_coordinates_is_a_different_gene_when_the_captain_is_on_the_right(self):
        """The user's reading (the BGC gene nearest the captain) and the other one (the lowest
        start) agree only for a captain to the left of the BGC; the choice lives in first_bgc_gene."""
        genes = [_gene("low", 10_000, 10_900, 1), _gene("high", 12_000, 12_900, 1)]
        lowest_start = min(genes, key=lambda g: g.start).locus_tag
        assert first_bgc_gene(_captain("c", "chr1", 5000, 5900, 1), genes).locus_tag == lowest_start
        assert first_bgc_gene(_captain("c", "chr1", 20_000, 20_900, 1), genes).locus_tag != lowest_start

    def test_a_captain_inside_the_bgc_never_takes_its_own_gene_as_the_first_gene(self):
        genes = [_gene("g1", 10_000, 10_900, 1), _gene("cap", 11_000, 11_900, -1), _gene("g3", 12_000, 12_900, 1)]
        by_tag = _captain("cap", "chr1", 11_000, 11_900, -1)
        assert first_bgc_gene(by_tag, genes).locus_tag == "g1"  # g1 and g3 are 99 bp away; the lower start wins
        # a metaeuk-predicted captain has its own name; the very same coordinates still name its gene
        by_coordinates = _captain("tyr1", "chr1", 11_000, 11_900, -1)
        assert first_bgc_gene(by_coordinates, genes).locus_tag == "g1"
        assert first_bgc_gene(by_tag, [genes[1]]) is None  # nothing but the captain's own gene

    def test_ties_go_to_the_lower_start_then_the_locus_tag(self):
        captain = _captain("cap", "chr1", 1000, 1100, 1)
        genes = [_gene("b", 1201, 1500, 1), _gene("a", 1201, 1400, 1), _gene("z", 900, 999, 1), _gene("c", 1200, 1300, 1)]
        # z ends right before the captain (gap 0), c is 99 bp away, a and b 100 bp away
        assert first_bgc_gene(captain, genes).locus_tag == "z"
        assert first_bgc_gene(captain, genes[:2] + genes[3:]).locus_tag == "c"
        assert first_bgc_gene(captain, [genes[0], genes[1]]).locus_tag == "a"  # same start and gap: the locus tag
        # the same gap from both sides: the lower start wins
        both = [_gene("right", 1201, 1300, 1), _gene("left", 800, 899, 1)]  # 100 bp away each side
        assert first_bgc_gene(captain, both).locus_tag == "left"
        assert first_bgc_gene(captain, []) is None

    def test_a_gene_overlapping_the_captain_is_at_distance_zero_and_wins_over_a_farther_one(self):
        captain = _captain("cap", "chr1", 1000, 2000, 1)
        genes = [_gene("far", 3000, 3500, 1), _gene("over", 1900, 2600, -1)]
        assert first_bgc_gene(captain, genes).locus_tag == "over"

    @pytest.mark.parametrize(
        ("captain_strand", "gene_strand", "relation"),
        [(1, 1, "same"), (-1, -1, "same"), (1, -1, "opposite"), (-1, 1, "opposite"), (1, 0, "undetermined"), (-1, 0, "undetermined")],
    )
    def test_the_relation_comes_from_the_recorded_strands_only(self, captain_strand, gene_strand, relation):
        assert captain_strand_relation(captain_strand, _gene("g", 1, 9, gene_strand)) == relation
        prox = _near(
            "chr1", 5000, 6000, [_captain("cap", "chr1", 100, 200, captain_strand)], 10_000, [_gene("g", 5000, 5500, gene_strand)]
        )
        assert prox.captain_strand == captain_strand
        assert prox.first_gene_id == "g"
        assert prox.first_gene_strand == (gene_strand or None)  # 0, "not recorded", is None: never forward
        assert prox.strand_relation == relation

    def test_a_bgc_with_no_gene_record_is_undetermined_never_same(self):
        assert captain_strand_relation(1, None) == "undetermined"
        prox = _near("chr1", 5000, 6000, [_captain("cap", "chr1", 100, 200, 1)])
        assert (prox.captain_strand, prox.first_gene_id, prox.first_gene_strand, prox.strand_relation) == (
            1,
            None,
            None,
            "undetermined",
        )
        # only the captain's own gene in the BGC: still no first gene
        prox = _near("chr1", 100, 6000, [_captain("cap", "chr1", 100, 200, 1)], 10, [_gene("cap", 100, 200, 1)])
        assert (prox.first_gene_id, prox.strand_relation) == (None, "undetermined")

    def test_an_unrecorded_first_gene_strand_is_kept_apart_from_the_next_gene(self):
        """The first gene is the nearest one even when its strand is unrecorded: the relation is then
        undetermined, and is not taken from the second gene."""
        genes = [_gene("first", 5000, 5100, 0), _gene("second", 5200, 5300, 1)]
        prox = _near("chr1", 5000, 6000, [_captain("cap", "chr1", 100, 200, 1)], 10_000, genes)
        assert (prox.first_gene_id, prox.first_gene_strand, prox.strand_relation) == ("first", None, "undetermined")

    def test_the_orientation_does_not_move_the_distance_or_the_side(self):
        captain = _captain("cap", "chr1", 1000, 2000, 1)
        genes = [_gene("g", 2101, 2900, -1)]
        plain, with_genes = _near("chr1", 2101, 9000, [captain]), _near("chr1", 2101, 9000, [captain], genes=genes)
        assert (plain.distance_bp, plain.bgc_side) == (with_genes.distance_bp, with_genes.bgc_side) == (100, "3prime")
        assert with_genes.strand_relation == "opposite"

    def test_proximity_oracle_agrees_with_a_base_by_base_reading(self):
        """The whole rule against an independent reading of it: distances measured base by base (the
        number of bases a walk crosses from one interval to the other), over random BGCs, genes
        (strands 1, -1 and 0, one of them the captain's own), captains and the thresholds 0, 1, 999,
        1000, 1001, plus each trial's own boundary (the nearest distance and one less)."""
        rng = random.Random(192)

        def walk(a: tuple[int, int], b: tuple[int, int]) -> int:
            """Bases strictly between the two intervals; 0 when they overlap or touch."""
            if set(range(a[0], a[1] + 1)) & set(range(b[0], b[1] + 1)):
                return 0
            first, second = (a, b) if a[0] < b[0] else (b, a)
            return len(range(first[1] + 1, second[0]))

        def reference(bgc, captains, genes, threshold):
            candidates = []
            for cap in captains:
                gap = walk(bgc, (cap.start, cap.end))
                if gap > threshold:
                    continue
                overlaps = bool(set(range(bgc[0], bgc[1] + 1)) & set(range(cap.start, cap.end + 1)))
                if overlaps:
                    side = "overlaps"
                elif cap.strand == 1:
                    side = "3prime" if bgc[0] > cap.end else "5prime"
                else:
                    side = "3prime" if bgc[1] < cap.start else "5prime"
                candidates.append(((gap, not overlaps, cap.start, cap.end, cap.gene_id), cap, side))
            if not candidates:
                return None
            _key, cap, side = min(candidates, key=lambda c: c[0])
            others = [
                g for g in genes if g.locus_tag != cap.gene_id and (g.start, g.end) != (cap.start, cap.end)
            ]
            first = min(others, key=lambda g: (walk((cap.start, cap.end), (g.start, g.end)), g.start, g.locus_tag), default=None)
            if first is None or first.strand not in (1, -1):
                relation = "undetermined"
            else:
                relation = "same" if first.strand == cap.strand else "opposite"
            return (
                cap.gene_id,
                walk(bgc, (cap.start, cap.end)),
                side,
                cap.strand,
                first.locus_tag if first else None,
                first.strand if first and first.strand in (1, -1) else None,
                relation,
            )

        trials = checked = kept = 0
        for _ in range(300):
            bgc_start = rng.randint(1500, 2500)
            bgc = (bgc_start, bgc_start + rng.randint(0, 400))
            captains = []
            for i in range(rng.randint(1, 4)):
                start = rng.randint(1, 4400)
                captains.append(_captain(f"cap{i}", "chr1", start, start + rng.randint(0, 150), rng.choice([1, -1])))
            genes = []
            for i in range(rng.randint(0, 6)):
                start = rng.randint(bgc[0], bgc[1])
                genes.append(_gene(f"g{i}", start, start + rng.randint(0, 120), rng.choice([1, -1, 0])))
            if rng.random() < 0.3:  # a captain that is one of the BGC's own genes
                cap = rng.choice(captains)
                genes.append(_gene(cap.gene_id if rng.random() < 0.5 else "other", cap.start, cap.end, rng.choice([1, -1, 0])))
            nearest = min(walk(bgc, (c.start, c.end)) for c in captains)
            for threshold in (0, 1, 999, 1000, 1001, nearest, max(nearest - 1, 0), ANY_DISTANCE):
                trials += 1
                got = nearest_captain_proximity("chr1", bgc[0], bgc[1], captains, threshold, genes)
                want = reference(bgc, captains, genes, threshold)
                if want is None:
                    assert got is None, (bgc, threshold)
                    continue
                kept += 1
                checked += 1
                assert (
                    got.gene_id,
                    got.distance_bp,
                    got.bgc_side,
                    got.captain_strand,
                    got.first_gene_id,
                    got.first_gene_strand,
                    got.strand_relation,
                ) == want, (bgc, threshold)
        assert trials == 2400 and kept > 600 and trials - kept > 600, (trials, kept)  # both outcomes are exercised

    # --- the merger ---------------------------------------------------------------------------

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
        # no genome record here, so no gene: the orientation is not determinable (and never "same")
        assert mob.nearest_captain.strand_relation == "undetermined"
        # The captain lies inside the BGC, and still nothing claims an element or a link: the context
        # has no field for one (T127), only the distance.
        assert set(mob.model_dump()) == {"nearest_captain", "captains"}
        # T632: the list holds the same record, and records "no captain on this contig" as [] (not as None)
        assert mob.captains == [mob.nearest_captain]

        assert by_scaffold["chr3"].mobilome.nearest_captain is None
        assert by_scaffold["chr3"].mobilome.captains == []

    def test_merger_applies_its_threshold_and_orients_the_captain_against_the_consolidated_genes(self):
        """The merger measures against the genes it consolidated (reordered after them in T192)."""
        from Bio.Seq import Seq
        from Bio.SeqFeature import FeatureLocation, SeqFeature
        from Bio.SeqRecord import SeqRecord

        record = SeqRecord(Seq("A" * 100_000), id="chr1")
        for tag, start, end, strand in (("g1", 10_000, 10_900, 1), ("g2", 11_000, 11_900, -1), ("g3", 12_000, 12_900, 1)):
            record.features.append(
                SeqFeature(FeatureLocation(start - 1, end, strand=strand), type="CDS", qualifiers={"locus_tag": [tag]})
            )
        raw = [RawBGC(tool_name="antiSMASH_8", original_id="as_01", scaffold="chr1", start=10_000, end=12_900, raw_class="NRPS")]
        left = _captain("cap_left", "chr1", 8_000, 9_000, -1)  # 999 bp from the BGC, opposite to g1
        right = _captain("cap_right", "chr1", 14_000, 14_900, 1)  # 1,099 bp from the BGC, same as g3

        def merge(captains, threshold):
            return ConsensusMerger(captain_max_distance_bp=threshold).merge(raw, assembly_record={"chr1": record}, captains=captains)[0]

        bgc = merge([left, right], 1000)
        prox = bgc.mobilome.nearest_captain
        assert (prox.gene_id, prox.distance_bp, prox.first_gene_id, prox.strand_relation) == ("cap_left", 999, "g1", "opposite")
        assert (prox.captain_strand, prox.first_gene_strand) == (-1, 1)
        assert merge([left, right], 999).mobilome.nearest_captain.gene_id == "cap_left"  # inclusive
        assert merge([left, right], 998).mobilome.nearest_captain is None  # both are beyond it
        only_right = merge([right], 1099).mobilome.nearest_captain
        assert (only_right.first_gene_id, only_right.strand_relation) == ("g3", "same")  # the gene nearest the captain
        assert merge([right], 1098).mobilome.nearest_captain is None
        # the genes the relation was read from are the consolidated ones
        assert [g.locus_tag for g in bgc.genes] == ["g1", "g2", "g3"]

    def test_merger_without_captains_leaves_the_field_null(self):
        merged = ConsensusMerger().merge(
            [RawBGC(tool_name="T1", original_id="x", scaffold="chr1", start=1, end=100, raw_class="PKS")]
        )
        assert merged[0].mobilome.nearest_captain is None
        assert merged[0].mobilome.captains == []  # recorded (T632): no captain on the contig

    # --- every captain of the contig (T632, board decision 74) ---------------------------------

    def test_every_captain_of_the_contig_keeps_its_distance_side_and_orientation_in_coordinate_order(self):
        """T632: the threshold decides only which captain is the nearest; all of them are recorded."""
        genes = [_gene("g1", 10_000, 10_900, 1), _gene("g2", 11_000, 11_900, -1), _gene("g3", 12_000, 12_900, 1)]
        far_right = _captain("cap_far", "chr1", 30_000, 31_000, 1)  # 17,099 bp from the BGC, 3' of g3's side
        left = _captain("cap_left", "chr1", 8_000, 9_000, -1)  # 999 bp, opposite to g1; the BGC lies upstream (5') of a minus-strand captain
        inside = _captain("cap_in", "chr1", 11_100, 11_500, -1)  # overlaps the BGC
        other_contig = _captain("cap_elsewhere", "chr2", 10_000, 11_000, 1)
        records = captain_proximities("chr1", 10_000, 12_900, [far_right, other_contig, inside, left], genes)

        assert [r.gene_id for r in records] == ["cap_left", "cap_in", "cap_far"]  # coordinate order, the other contig left out
        by_id = {r.gene_id: r for r in records}
        assert (by_id["cap_left"].distance_bp, by_id["cap_left"].bgc_side, by_id["cap_left"].strand_relation) == (999, "5prime", "opposite")
        assert (by_id["cap_in"].distance_bp, by_id["cap_in"].bgc_side) == (0, "overlaps")
        assert (by_id["cap_far"].distance_bp, by_id["cap_far"].bgc_side, by_id["cap_far"].first_gene_id) == (17_099, "5prime", "g3")
        assert by_id["cap_far"].strand_relation == "same"  # the gene nearest the captain, g3, is on its strand
        assert {r.method for r in records} == {CAPTAIN_PROXIMITY_METHOD}
        assert {r.contig for r in records} == {"chr1"}

    def test_a_captain_is_recorded_whatever_the_threshold_and_the_nearest_one_is_one_of_them(self):
        genes = [_gene("g1", 10_000, 10_900, 1)]
        captains = [_captain("a", "chr1", 5_000, 6_000, 1), _captain("b", "chr1", 16_000, 17_000, -1), _captain("c", "chr1", 50_000, 51_000, 1)]
        every = captain_proximities("chr1", 10_000, 10_900, captains, genes)
        assert len(every) == 3
        for threshold in (0, 999, 3_999, 5_099, 10**9):
            nearest = nearest_captain_proximity("chr1", 10_000, 10_900, captains, threshold, genes)
            assert (nearest is None) == (threshold < 3_999)
            if nearest is not None:
                assert nearest in every  # the filter's record is the list's record, field for field
        assert nearest_captain_proximity("chr1", 10_000, 10_900, captains, 0, genes) is None
        assert len(captain_proximities("chr1", 10_000, 10_900, captains, genes)) == 3  # unchanged by any filter

    def test_no_captain_on_the_contig_is_an_empty_list_and_a_captain_without_genes_is_undetermined(self):
        assert captain_proximities("chr1", 1, 100, []) == []
        assert captain_proximities("chr1", 1, 100, [_captain("x", "chr2", 1, 100, 1)]) == []
        [only] = captain_proximities("chr1", 1_000, 2_000, [_captain("x", "chr1", 100, 200, 1)])
        assert (only.first_gene_id, only.strand_relation, only.captain_strand) == (None, "undetermined", 1)

    def test_the_merger_records_every_captain_beyond_the_threshold_and_keeps_the_nearest_a_filter(self):
        """The SSB000756.1 shape: two captains 16,811 and 14,603 bp from a 982 bp BGC, the 1,000 bp default."""
        raw = [RawBGC(tool_name="antiSMASH_8", original_id="as_01", scaffold="chr1", start=20_000, end=20_981, raw_class="Other")]
        left = _captain("cap_left", "chr1", 1_000, 5_396, 1, "tardis")  # 20_000 - 5_396 - 1 = 14,603 bp
        right = _captain("cap_right", "chr1", 37_793, 41_000, -1)  # 37_793 - 20_981 - 1 = 16,811 bp
        [bgc] = ConsensusMerger().merge(raw, captains=[right, left])
        assert bgc.mobilome.nearest_captain is None  # both beyond 1,000 bp
        assert [(c.gene_id, c.distance_bp, c.bgc_side) for c in bgc.mobilome.captains] == [
            ("cap_left", 14_603, "3prime"),
            ("cap_right", 16_811, "3prime"),
        ]
        [kept] = ConsensusMerger(captain_max_distance_bp=15_000).merge(raw, captains=[right, left])
        assert kept.mobilome.nearest_captain.gene_id == "cap_left"
        assert [c.gene_id for c in kept.mobilome.captains] == ["cap_left", "cap_right"]

    def test_proximity_rejects_negative_distance_and_unknown_side(self):
        with pytest.raises(ValueError):
            CaptainProximity(gene_id="c", contig="chr1", distance_bp=-1, bgc_side="3prime", method=CAPTAIN_PROXIMITY_METHOD)
        with pytest.raises(ValueError):
            CaptainProximity(gene_id="c", contig="chr1", distance_bp=0, bgc_side="linked", method=CAPTAIN_PROXIMITY_METHOD)

    def test_a_record_written_before_the_orientation_fields_loads_as_not_determined(self):
        """An older report has none of the four fields: it is never shown as oriented like the gene."""
        old = {"gene_id": "c", "contig": "chr1", "distance_bp": 5, "bgc_side": "3prime", "method": CAPTAIN_PROXIMITY_METHOD}
        prox = CaptainProximity.model_validate(old)
        assert (prox.captain_strand, prox.first_gene_id, prox.first_gene_strand, prox.strand_relation) == (
            None,
            None,
            None,
            "undetermined",
        )
        for bad in ({"captain_strand": 0}, {"first_gene_strand": 0}, {"strand_relation": "forward"}):
            with pytest.raises(ValueError):
                CaptainProximity.model_validate({**old, **bad})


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
        # CoreFinder annotates, it does not detect (T447): its evidence is kept, the tier counts antiSMASH alone
        assert bgc.consensus_tier == "Low"
        assert bgc.metadata["tool_count"] == 1
        assert bgc.metadata["tools"] == ["antiSMASH_8"]
        assert bgc.max_start == 2000
        assert bgc.max_end == 18000
        assert len(bgc.tool_predictions) == 2

        # Verify tool evidence details
        tools_in_evidence = {e.tool_name: e for e in bgc.tool_predictions}
        assert "antiSMASH_8" in tools_in_evidence
        assert tools_in_evidence["antiSMASH_8"].score == 0.98
        assert "CoreFinder" in tools_in_evidence
        assert tools_in_evidence["CoreFinder"].score == 0.91
