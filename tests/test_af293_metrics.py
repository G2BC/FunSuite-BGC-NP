"""The metrics of the Af293 regression (``tests/af293_metrics.py``, T449 part (b)) on synthetic data.

Unit tier: no results tree is read. ``test_af293_regression.py`` applies the same functions to a real tree.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from funsuite_bgc_np.consolidation.evidence_tier import evidence_tier_version

from af293_ground_truth import GroundTruthCluster, load_ground_truth
from af293_metrics import (
    ANTISMASH_REGIONS,
    CLUSTERS_IN_FUZZY_REGIONS,
    CORE_JACCARD_FLOORS,
    CORE_MEDIAN_JACCARD_FLOOR,
    CORE_UNDER_EXTENSION_CEILING,
    FUZZY_REGIONS,
    JACCARD_FLOORS,
    SUPERCLUSTER,
    PredictedBgc,
    RegionFile,
    bgc_span_problems,
    boundary_jaccards,
    clusters_in_fuzzy_regions,
    core_routes,
    detector_count_problems,
    export_count_problems,
    floor3,
    gene_coordinate_problems,
    jaccard,
    locus_route,
    match_clusters,
    median_jaccard,
    merged_bgcs,
    predicted_bgcs,
    predicted_cores,
    read_gff3_clusters,
    read_region_files,
    read_structure_routes,
    read_tsv_rows,
    split_clusters,
)
from funsuite_bgc_np.antismash_region_comment import AntismashRegionCommentError


def truth(name, tags, backbone, *, boundary=True, contig="NC_000001.1"):
    return GroundTruthCluster(
        name=name,
        product=name,
        product_class="NRPS",
        contig=contig,
        start=1,
        end=100,
        locus_tags=tuple(tags),
        backbone_tags=tuple(backbone),
        boundary_defined=boundary,
        evidence_class="literature_gene_set" if boundary else "not_stated",
        scoring_use="boundary_and_recall" if boundary else "recall_only",
        dois=("https://doi.org/10.1/x",),
    )


def bgc(bgc_id, tags, contig="NC_000001.1", start=1, end=1000):
    return PredictedBgc(bgc_id, contig, start, end, frozenset(tags))


A = truth("A", ["a1", "a2", "a3", "a4"], ["a2"])
B = truth("B", ["b1", "b2"], ["b1"])
C = truth("C", ["c1"], ["c1"], boundary=False)


class TestJaccard:
    def test_values(self):
        assert jaccard({"a", "b"}, {"a", "b"}) == 1.0
        assert jaccard({"a", "b"}, {"b", "c"}) == pytest.approx(1 / 3)
        assert jaccard({"a"}, {"b"}) == 0.0
        assert jaccard(set(), set()) == 0.0

    def test_floor3_rounds_down_never_up(self):
        assert floor3(0.25862068965517243) == 0.258
        assert floor3(0.6) == 0.6
        assert floor3(0.4666666666666667) == 0.466
        assert floor3(0.0) == 0.0


class TestMatchClusters:
    def test_a_perfect_bgc(self):
        [match] = match_clusters([A], [bgc("X", ["a1", "a2", "a3", "a4"])])
        assert (match.detected, match.best_bgc, match.jaccard, match.recall) == (True, "X", 1.0, 1.0)
        assert (match.extra_genes, match.missing_genes) == (0, 0)

    def test_a_wide_bgc_has_extra_genes_and_a_low_jaccard(self):
        [match] = match_clusters([A], [bgc("X", ["a1", "a2", "a3", "a4", "z1", "z2", "z3", "z4"])])
        assert match.jaccard == 0.5 and match.recall == 1.0 and match.extra_genes == 4

    def test_a_narrow_bgc_misses_genes(self):
        [match] = match_clusters([A], [bgc("X", ["a1", "a2"])])
        assert (match.jaccard, match.recall, match.missing_genes, match.extra_genes) == (0.5, 0.5, 2, 0)

    def test_a_bgc_without_the_backbone_gene_is_overlapping_but_not_detected(self):
        [match] = match_clusters([A], [bgc("X", ["a1", "a3"])])
        assert not match.detected and match.overlapping_bgcs == ("X",) and match.best_bgc == "X"

    def test_no_bgc_shares_a_gene(self):
        [match] = match_clusters([A], [bgc("X", ["q1"])])
        assert (match.detected, match.best_bgc, match.jaccard, match.recall, match.missing_genes) == (False, None, 0.0, 0.0, 4)
        assert match_clusters([A], [])[0].best_bgc is None

    def test_the_best_bgc_has_the_highest_jaccard_and_the_first_wins_a_tie(self):
        wide = bgc("wide", ["a1", "a2", "a3", "a4", "z1", "z2"])
        narrow = bgc("narrow", ["a1", "a2", "a3", "a4"])
        assert match_clusters([A], [wide, narrow])[0].best_bgc == "narrow"
        first, second = bgc("first", ["a1", "a2"]), bgc("second", ["a3", "a4"])
        tied = match_clusters([A], [first, second])[0]
        assert tied.best_bgc == "first" and tied.overlapping_bgcs == ("first", "second")
        assert tied.detecting_bgcs == ("first",)  # only the BGC with the backbone gene a2 detects

    def test_results_follow_the_ground_truth_order(self):
        assert [m.cluster for m in match_clusters([B, A, C], [])] == ["B", "A", "C"]


class TestMergeAndSplit:
    def test_a_bgc_holding_the_backbones_of_two_clusters_is_a_merge_found_by_its_genes(self):
        merged_bgc = bgc("whatever_id_it_has", ["a1", "a2", "a3", "a4", "b1", "b2", "c1"])
        matches = match_clusters([A, B, C], [merged_bgc])
        assert merged_bgcs(matches) == {"whatever_id_it_has": ("A", "B", "C")}
        renamed = bgc("BGC_050", merged_bgc.locus_tags)
        assert merged_bgcs(match_clusters([A, B, C], [renamed])) == {"BGC_050": ("A", "B", "C")}

    def test_separate_bgcs_are_no_merge(self):
        matches = match_clusters([A, B], [bgc("X", ["a1", "a2", "a3", "a4"]), bgc("Y", ["b1", "b2"])])
        assert merged_bgcs(matches) == {}

    def test_a_shared_gene_that_is_not_a_backbone_is_no_merge(self):
        matches = match_clusters([A, B], [bgc("X", ["a1", "a2", "b2"]), bgc("Y", ["b1", "b2"])])
        assert merged_bgcs(matches) == {}

    def test_a_cluster_whose_backbone_genes_are_in_two_bgcs_is_split(self):
        two_backbones = truth("D", ["d1", "d2", "d3"], ["d1", "d3"])
        matches = match_clusters([two_backbones, A], [bgc("X", ["d1", "d2"]), bgc("Y", ["d3"]), bgc("Z", ["a2"])])
        assert split_clusters(matches) == ["D"]
        one_bgc = match_clusters([two_backbones], [bgc("X", ["d1", "d2", "d3"])])
        assert split_clusters(one_bgc) == []


class TestAggregates:
    def test_a_recall_only_cluster_never_enters_a_boundary_aggregate(self):
        matches = match_clusters([A, B, C], [bgc("X", ["a1", "a2", "a3", "a4"]), bgc("Y", ["b1", "b2", "z1", "z2"]), bgc("W", ["c1", "z9"])])
        assert [m.detected for m in matches] == [True, True, True]
        assert boundary_jaccards(matches) == [1.0, 0.5]
        assert median_jaccard(matches) == 0.75

    def test_median_needs_a_scoring_cluster(self):
        with pytest.raises(ValueError):
            median_jaccard(match_clusters([C], [bgc("X", ["c1"])]))


class TestPredictedBgcs:
    def test_reads_ids_spans_and_locus_tags(self):
        report = {
            "bgcs": [
                {"consolidated_id": "BGC_001", "scaffold": "S1", "max_start": 5, "max_end": 90, "genes": [{"locus_tag": "g1"}, {"locus_tag": "g2"}]},
                {"consolidated_id": "BGC_002", "scaffold": "S1", "max_start": 100, "max_end": 200, "genes": None},
            ]
        }
        assert predicted_bgcs(report) == [
            PredictedBgc("BGC_001", "S1", 5, 90, frozenset({"g1", "g2"})),
            PredictedBgc("BGC_002", "S1", 100, 200, frozenset()),
        ]


class TestPredictedCores:
    def test_the_core_is_the_genes_of_its_runs_and_an_empty_core_has_none(self):
        report = {
            "bgcs": [
                {"consolidated_id": "BGC_001", "scaffold": "S1",
                 "core": {"start": 10, "end": 90, "runs": [{"genes": ["g1", "g2"]}, {"genes": ["g5"]}]}},
                {"consolidated_id": "BGC_002", "scaffold": "S1", "core": {"start": None, "end": None, "runs": []}},
            ]
        }
        assert predicted_cores(report) == [
            PredictedBgc("BGC_001", "S1", 10, 90, frozenset({"g1", "g2", "g5"})),
            PredictedBgc("BGC_002", "S1", 0, 0, frozenset()),
        ]

    def test_a_report_without_a_core_raises_so_a_tree_that_needs_the_consolidation_re_run_fails_loudly(self):
        with pytest.raises(KeyError):
            predicted_cores({"bgcs": [{"consolidated_id": "BGC_001", "scaffold": "S1"}]})
        with pytest.raises(KeyError, match="records no core"):
            predicted_cores({"bgcs": [{"consolidated_id": "BGC_001", "scaffold": "S1", "core": None}]})


def tool_bgc(names, tools, count, tier, types=("rule_hmm", "curated_homology")):
    return {
        "consolidated_id": "BGC_001",
        "consensus_tier": tier,
        "tier_rule_version": evidence_tier_version(),
        "tier_basis": {"support_types": list(types), "types": list(types)},
        "tool_predictions": [{"tool_name": name} for name in names],
        "metadata": {"tools": tools, "tool_count": count},
    }


class TestDetectorCounts:
    def test_right_when_only_detectors_are_counted(self):
        bgc_record = tool_bgc(["antiSMASH_8", "FunBGCeX", "CoreFinder"], ["FunBGCeX", "antiSMASH_8"], 2, "multi_evidence")
        assert detector_count_problems(bgc_record) == []

    def test_an_annotator_counted_as_a_detector_is_reported(self):
        counted = tool_bgc(["antiSMASH_8", "CoreFinder"], ["CoreFinder", "antiSMASH_8"], 2, "multi_evidence")
        problems = detector_count_problems(counted)
        assert any("metadata.tools" in p for p in problems) and any("tool_count" in p for p in problems)
        assert any("annotator" in p and "CoreFinder" in p for p in problems)

    @pytest.mark.parametrize("annotator", ["CoreFinder", "BiG-SCAPE", "MIBiG", "mibig_blast"])
    def test_every_annotator_is_left_out(self, annotator):
        assert detector_count_problems(tool_bgc(["antiSMASH_8", annotator], ["antiSMASH_8"], 1, "single_evidence", types=("rule_hmm",))) == []

    def test_a_wrong_tier_is_reported(self):
        # two types are multi_evidence, whatever the number of tools; a tool-count word is no tier
        assert detector_count_problems(tool_bgc(["a", "b"], ["a", "b"], 2, "single_evidence"))
        assert detector_count_problems(tool_bgc(["a", "b"], ["a", "b"], 2, "Medium"))
        assert detector_count_problems(tool_bgc(["a", "b"], ["a", "b"], 2, "multi_evidence")) == []
        stale = tool_bgc(["a", "b"], ["a", "b"], 2, "multi_evidence")
        del stale["tier_basis"], stale["tier_rule_version"]
        assert any("tier_basis" in p for p in detector_count_problems(stale))

    def test_exports_must_equal_the_json(self):
        bgcs = [tool_bgc(["antiSMASH_8", "FunBGCeX"], ["FunBGCeX", "antiSMASH_8"], 2, "multi_evidence")]
        good_tsv = {"BGC_001": {"tool_count": "2", "tools": "FunBGCeX,antiSMASH_8"}}
        good_gff = {"BGC_001": {"ID": "BGC_001", "tools": "FunBGCeX,antiSMASH_8"}}
        assert export_count_problems(bgcs, good_tsv, good_gff) == []
        stale_tsv = {"BGC_001": {"tool_count": "3", "tools": "CoreFinder,FunBGCeX,antiSMASH_8"}}
        stale_gff = {"BGC_001": {"ID": "BGC_001", "tools": "CoreFinder,FunBGCeX,antiSMASH_8"}}
        assert len(export_count_problems(bgcs, stale_tsv, stale_gff)) == 3
        assert export_count_problems(bgcs, {}, {}) == ["BGC_001: no TSV row", "BGC_001: no GFF3 biosynthetic_gene_cluster row"]

    def test_readers_of_the_exports(self, tmp_path: Path):
        tsv = tmp_path / "x.tsv"
        tsv.write_text("consolidated_id\ttool_count\ttools\nBGC_001\t2\tFunBGCeX,antiSMASH_8\n", encoding="utf-8")
        assert read_tsv_rows(tsv) == {"BGC_001": {"consolidated_id": "BGC_001", "tool_count": "2", "tools": "FunBGCeX,antiSMASH_8"}}
        gff = tmp_path / "x.gff3"
        gff.write_text(
            "##gff-version 3\n"
            "S1\tFungiBGC-Consolidate\tbiosynthetic_gene_cluster\t1\t9\t.\t+\t.\tID=BGC_001;tools=FunBGCeX,antiSMASH_8;annotators=CoreFinder\n"
            "S1\tFungiBGC-Consolidate\tCDS\t1\t9\t.\t+\t.\tID=BGC_001_g1;Parent=BGC_001;locus_tag=g1\n",
            encoding="utf-8",
        )
        assert read_gff3_clusters(gff) == {"BGC_001": {"ID": "BGC_001", "tools": "FunBGCeX,antiSMASH_8", "annotators": "CoreFinder"}}


def region_gbk(path: Path, orig: str, record="NC_007199.1") -> Path:
    comment = (
        "COMMENT     ##antiSMASH-Data-START##\n            Version             :: 8.0.4\n"
        f"{orig}            ##antiSMASH-Data-END##\n"
    )
    path.write_text(
        f"LOCUS       {record:<16} {40:>11} bp    DNA     linear   CON 11-DEC-2025\n"
        f"DEFINITION  Synthetic region.\nACCESSION   {record.split('.')[0]}\nVERSION     {record}\n{comment}"
        "FEATURES             Location/Qualifiers\n     region          1..40\n"
        "ORIGIN\n        1 atgcatgcat gcatgcatgc atgcatgcat gcatgcatgc\n//\n",
        encoding="utf-8",
    )
    return path


class TestCoordinates:
    def test_region_files_are_read_with_their_fuzzy_bounds(self, tmp_path: Path):
        region_gbk(tmp_path / "NC_007199.1.region004.gbk", "            Orig. start         :: <2273972\n            Orig. end           :: 2410042\n")
        region_gbk(tmp_path / "NC_007199.1.region005.gbk", "            Orig. start         :: 100\n            Orig. end           :: >200\n")
        region_gbk(tmp_path / "NC_007199.1.region006.gbk", "            Orig. start         :: 300\n            Orig. end           :: 400\n")
        regions = read_region_files(tmp_path)
        assert regions == [
            RegionFile("NC_007199.1.region004.gbk", "NC_007199.1", 2273973, 2410042, True, False),
            RegionFile("NC_007199.1.region005.gbk", "NC_007199.1", 101, 200, False, True),
            RegionFile("NC_007199.1.region006.gbk", "NC_007199.1", 301, 400, False, False),
        ]
        assert [r.fuzzy for r in regions] == [True, True, False]

    def test_an_unreadable_or_missing_comment_is_an_error_never_origin_zero(self, tmp_path: Path):
        region_gbk(tmp_path / "NC_007199.1.region001.gbk", "            Orig. start         :: not-a-number\n            Orig. end           :: 10\n")
        with pytest.raises(AntismashRegionCommentError):
            read_region_files(tmp_path)
        (tmp_path / "NC_007199.1.region001.gbk").unlink()
        region_gbk(tmp_path / "NC_007199.1.region002.gbk", "")
        with pytest.raises(ValueError, match="no Orig. start"):
            read_region_files(tmp_path)

    def test_clusters_in_fuzzy_regions_use_the_region_that_holds_the_backbone_gene(self):
        gliotoxin = truth("gliotoxin", ["g1", "g2"], ["g2"], contig="NC_007199.1")
        other = truth("other", ["o1"], ["o1"], contig="NC_007199.1")
        elsewhere = truth("elsewhere", ["e1"], ["e1"], contig="NC_007200.1")
        regions = [
            RegionFile("r4", "NC_007199.1", 100, 900, True, False),
            RegionFile("r5", "NC_007199.1", 1000, 2000, False, False),
            RegionFile("r1", "NC_007200.1", 1, 5000, False, False),
        ]
        extents = {"g2": (500, 600), "o1": (1100, 1200), "e1": (200, 300)}
        assert clusters_in_fuzzy_regions([gliotoxin, other, elsewhere], extents, regions) == ["gliotoxin"]
        # a gene that straddles the region's end is in no region
        assert clusters_in_fuzzy_regions([gliotoxin], {"g2": (850, 950)}, regions) == []

    def test_gene_coordinates_must_be_the_refseq_cds_extent_and_strand(self):
        report = {"bgcs": [{"consolidated_id": "X", "genes": [
            {"locus_tag": "a1", "start": 10, "end": 20, "strand": 1},
            {"locus_tag": "a2", "start": 31, "end": 40, "strand": -1},
            {"locus_tag": "zz", "start": 1, "end": 2, "strand": 1},  # not a ground-truth gene
        ]}]}
        extents = {"a1": (10, 20, 1), "a2": (30, 40, -1), "a3": (50, 60, 1)}
        compared, problems = gene_coordinate_problems([A], report, extents)
        assert compared == 2 and len(problems) == 1 and "a2" in problems[0]
        assert gene_coordinate_problems([A], report, {**extents, "a2": (31, 40, 1)})[1][0].startswith("X a2")

    def test_bgc_span_allows_a_gene_on_the_edge_and_rejects_one_outside(self):
        def report(gene_start, gene_end, span=(100, 200)):
            return {"bgcs": [{"consolidated_id": "X", "max_start": span[0], "max_end": span[1],
                              "genes": [{"locus_tag": "g", "start": gene_start, "end": gene_end}]}]}
        assert bgc_span_problems(report(150, 160)) == []
        assert bgc_span_problems(report(50, 100)) == []  # shares the single base 100
        assert bgc_span_problems(report(190, 260)) == []  # straddles the end
        assert len(bgc_span_problems(report(10, 99))) == 1
        assert len(bgc_span_problems(report(201, 300))) == 1
        assert len(bgc_span_problems(report(150, 160, span=(0, 200)))) == 1  # start < 1 (0-based leak)
        assert len(bgc_span_problems(report(150, 160, span=(300, 200)))) >= 1


class TestRoutes:
    def test_locus_and_core_rows(self, tmp_path: Path):
        path = tmp_path / "structure_routes.tsv"
        path.write_text(
            "bgc_id\tscope\tlocus_tag\tcanonical_class\tstructure_route\troute_reasons\tmixed_locus\tmodule_counts\tcontig_edge\n"
            "BGC_044\tlocus\tN/A\tN/A\tB_CLASS\tclass_route\ttrue\tN/A\tN/A\n"
            "BGC_044\tcore\tAFUA_6G09610\tNRPS_MODULAR\tA_ASSEMBLE\tclass_route\tN/A\tantismash:1\tfalse\n"
            "BGC_044\tcore\tAFUA_6G09770\tTERPENE_SYNTHASE\tB_CLASS\tclass_route\tN/A\tantismash:0\tfalse\n"
            "BGC_045\tlocus\tN/A\tN/A\tA_ASSEMBLE\tclass_route\tfalse\tN/A\tN/A\n",
            encoding="utf-8",
        )
        rows = read_structure_routes(path)
        assert locus_route(rows, "BGC_044")["structure_route"] == "B_CLASS"
        assert locus_route(rows, "BGC_044")["mixed_locus"] == "true"
        assert core_routes(rows, "BGC_044") == {"AFUA_6G09610": "A_ASSEMBLE", "AFUA_6G09770": "B_CLASS"}
        assert locus_route(rows, "BGC_999") is None and core_routes(rows, "BGC_999") == {}


class TestThePinnedValues:
    """The values ``test_af293_regression.py`` pins are consistent with the ground truth (this runs in CI)."""

    def test_a_floor_for_every_boundary_scored_cluster_and_none_for_the_others(self):
        truth_ = load_ground_truth()
        scored = {cluster.name for cluster in truth_ if cluster.scores_boundary}
        assert set(JACCARD_FLOORS) == scored and len(scored) == 19
        assert all(0 < floor <= 1 for floor in JACCARD_FLOORS.values())
        assert all(floor == floor3(floor) for floor in JACCARD_FLOORS.values())  # three decimals, as floor3 writes them

    def test_a_core_floor_for_every_boundary_scored_cluster_and_the_plans_pass_criteria(self):
        scored = {cluster.name for cluster in load_ground_truth() if cluster.scores_boundary}
        assert set(CORE_JACCARD_FLOORS) == scored and all(0 < floor <= 1 for floor in CORE_JACCARD_FLOORS.values())
        assert all(floor == floor3(floor) for floor in CORE_JACCARD_FLOORS.values())
        assert (CORE_MEDIAN_JACCARD_FLOOR, CORE_UNDER_EXTENSION_CEILING) == (0.6, 0.10)  # plan section 7, Q1
        assert all(CORE_JACCARD_FLOORS[name] >= JACCARD_FLOORS[name] for name in scored)  # the core never widens what the envelope holds

    def test_the_supercluster_is_three_ground_truth_clusters_on_one_contig_with_nested_backbones(self):
        by_name = {cluster.name: cluster for cluster in load_ground_truth()}
        assert SUPERCLUSTER == {"fumagillin", "pseurotin", "fumitremorgin"}
        assert {by_name[name].contig for name in SUPERCLUSTER} == {"NC_007201.1"}

    def test_the_region_counts_are_those_the_plan_states(self):
        # T442 / plan section 1 row 1: 16 of 43 Af293 regions are fuzzy and 8 of the 21 clusters lie in one
        assert (ANTISMASH_REGIONS, FUZZY_REGIONS, CLUSTERS_IN_FUZZY_REGIONS) == (43, 16, 8)
