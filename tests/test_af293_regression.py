"""The Af293 scientific regression test (T449 part (b), plan section 1 row 3; audit report section 11, "Regression set").

Integration tier: it reads a real results tree of *A. fumigatus* Af293 (GCF_000002655.1) that this checkout does not
carry, named by ``FUNSUITE_AF293_RESULTS``, and measures it against the ground truth of T459
(``tests/fixtures/af293/``, 21 characterised clusters). It skips, naming the variable, when that is unset. A set variable
that names something that is not such a tree fails.

    FUNSUITE_AF293_RESULTS=<tree>/GCF_000002655.1 python -m pytest tests/test_af293_regression.py -m integration -q

What it needs from the tree: ``consolidated/fungi_bgc_consolidated.{json,tsv,gff3}`` (BGC Mining, written by the code under
test), ``antismash/*.region*.gbk`` and, for the gliotoxin route, ``chemical_structure/structure_routes.tsv``. Read-only.

**How the values were pinned.** The tree of the author's host (``results/GCF_000002655.1``, a web job of 2026-10-22)
predates two merged cards: T447 (annotators are not detectors: its TSV and GFF3 still count CoreFinder) and T442 (the fuzzy
``Orig. start`` fix of Chemical Structure). The consolidation was therefore re-run on a copy with the code of ``origin/main``
(``funsuite consolidate <copy> --assembly data/genomes/GCF_000002655.1/GCF_000002655.1.gbff --run-corefinder``: BiG-SCAPE and
CoreFinder are reused, the MIBiG search takes seconds; the copy's directory must be named ``GCF_000002655.1`` because
CoreFinder's summary is keyed by the sample name), and Chemical Structure on the copy (``funsuite chemical-structure --skip-bgc-map
--cpus 4``: 7 s, 0.85 GB). The 53 BGCs have the same ids, spans and genes as the old tree's, and ``structure_routes.tsv`` is
byte-identical to the old one (the T442 fix does not move any route of this genome); only the TSV and GFF3 differ. On the old
tree ``test_the_tsv_and_gff3_count_detectors_only`` fails (159 mismatches: the stale exports) and everything else passes, which is
the correct answer: that tree needs the consolidation re-run. BGC-MAP and PARAS were not run (the tests read neither).

**Floors and xfails.** What is right today is a floor or ceiling (a regression fails). What is wrong today, and a later card
fixes, is ``xfail(strict=True)`` with the card named: when the card lands the test turns XPASS, which strict mode reports as a
failure, and the card flips it into a plain assertion. The Jaccard values are over locus tags of the consensus BGCs' gene
records (today's union of every prediction, the "envelope"); the *core* extent T443 part (b) records (``bgcs[].core``) is
measured apart in ``TestCoreExtent`` (``match_clusters`` takes any set of genes per BGC). The core's values are in-sample, like
every Af293 value (Af293 is in MIBiG, FunBGCs and f-BGM's training data): a regression fixture, not the calibration, which is on
the held-out genomes (decision 56, T441).
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

import pytest

from af293_ground_truth import CONTIG_OF_CHROMOSOME, load_ground_truth, read_locus_tag_rows
from af293_metrics import (
    ANTISMASH_REGIONS,
    CLUSTERS_IN_FUZZY_REGIONS,
    CORE_JACCARD_FLOORS,
    CORE_MEDIAN_JACCARD_FLOOR,
    CORE_UNDER_EXTENSION_CEILING,
    FUZZY_REGIONS,
    JACCARD_FLOORS,
    MEDIAN_JACCARD_FLOOR,
    SUPERCLUSTER,
    ClusterMatch,
    PredictedBgc,
    bgc_span_problems,
    boundary_jaccards,
    clusters_in_fuzzy_regions,
    core_routes,
    detector_count_problems,
    export_count_problems,
    gene_coordinate_problems,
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
from funsuite_bgc_np.chemical_structure import antismash_region_span

RESULTS_VARIABLE = "FUNSUITE_AF293_RESULTS"
README = "tests/fixtures/af293/README.md"

# One skip for the whole module (grouped by -ra), naming the variable; a set variable that is wrong fails in `run`.
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.environ.get(RESULTS_VARIABLE),
        reason=(
            f"{RESULTS_VARIABLE} is not set: point it at a results tree of Aspergillus fumigatus Af293 (GCF_000002655.1) "
            f"written by BGC Mining; how to make one and which values are pinned: {README}"
        ),
    ),
]

TRUTH = load_ground_truth()
NAMES = [cluster.name for cluster in TRUTH]
SCORED = [cluster for cluster in TRUTH if cluster.scores_boundary]

REEXPORT_HINT = (
    "this tree's exports were written before T447; re-run the consolidation on a copy of the tree "
    f"(see {README}): funsuite consolidate <copy>/GCF_000002655.1 --assembly <GCF_000002655.1.gbff> --run-corefinder"
)


@dataclass(frozen=True)
class Af293Run:
    tree: Path
    report: dict
    bgcs: list[PredictedBgc]
    matches: dict[str, ClusterMatch]

    def report_bgc(self, bgc_id: str) -> dict:
        """The BGC ``bgc_id`` of the report as parsed JSON."""
        return next(bgc for bgc in self.report["bgcs"] if bgc["consolidated_id"] == bgc_id)


@pytest.fixture(scope="module")
def run() -> Af293Run:
    value = os.environ[RESULTS_VARIABLE]  # the module is skipped when it is unset
    tree = Path(value)
    report_path = tree / "consolidated" / "fungi_bgc_consolidated.json"
    if not report_path.is_file():
        pytest.fail(f"{RESULTS_VARIABLE}={value} has no consolidated/fungi_bgc_consolidated.json: it is not a results tree")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    bgcs = predicted_bgcs(report)
    return Af293Run(tree, report, bgcs, {m.cluster: m for m in match_clusters(TRUTH, bgcs)})


def _extents() -> dict[str, tuple[int, int]]:
    return {row["locus_tag"]: (int(row["cds_start"]), int(row["cds_end"])) for row in read_locus_tag_rows()}


class TestTheTree:
    def test_it_is_the_af293_consolidation(self, run: Af293Run):
        assert "fumigatus" in run.report["organism"] and run.report["strain"] == "Af293"
        assert {bgc.contig for bgc in run.bgcs} <= set(CONTIG_OF_CHROMOSOME.values())
        assert len(run.bgcs) == run.report["total_consolidated_bgcs"] >= 40
        assert sum(len(bgc.locus_tags) for bgc in run.bgcs) > 1000  # gene records are there


class TestDetection:
    def test_a_backbone_gene_of_every_cluster_is_inside_a_consensus_bgc(self, run: Af293Run):
        missed = {c.name: c.backbone_tags for c in TRUTH if not run.matches[c.name].detected}
        assert not missed, f"no consensus BGC holds the backbone gene(s) of: {missed}"
        assert sum(match.detected for match in run.matches.values()) == len(TRUTH) == 21

    def test_the_best_bgc_holds_every_gene_of_every_cluster(self, run: Af293Run):
        # the consensus is a union of every prediction: it adds genes (the Jaccard below) and misses none
        lossy = {c.name: run.matches[c.name].missing_genes for c in TRUTH if run.matches[c.name].missing_genes}
        assert not lossy, f"genes of the cluster missing from its best BGC: {lossy}"


class TestBoundaries:
    def test_boundary_jaccard_does_not_fall_below_its_floor(self, run: Af293Run):
        regressed = {
            cluster.name: f"{run.matches[cluster.name].jaccard:.4f} in {run.matches[cluster.name].best_bgc} "
            f"({run.matches[cluster.name].extra_genes} extra genes) < {JACCARD_FLOORS[cluster.name]}"
            for cluster in SCORED
            if run.matches[cluster.name].jaccard < JACCARD_FLOORS[cluster.name]
        }
        assert not regressed, regressed

    def test_median_jaccard_does_not_fall_below_its_floor(self, run: Af293Run):
        assert len(boundary_jaccards(run.matches.values())) == 19  # the two backbone-only clusters are not in it
        assert median_jaccard(run.matches.values()) >= MEDIAN_JACCARD_FLOOR

    def test_no_characterised_cluster_is_split_across_bgcs(self, run: Af293Run):
        assert split_clusters(run.matches.values()) == []

    def test_no_bgc_merges_two_characterised_clusters(self, run: Af293Run):
        # T443 part (c) (audit C02): until the split rule one consensus BGC (BGC_050) held the backbones of the fumagillin, pseurotin and
        # fumitremorgin clusters; it is now three BGCs (board decision 57: fumagillin and pseurotin are two), and no BGC holds two.
        merged = merged_bgcs(run.matches.values())
        assert merged == {}, f"merged (found by genes, not by id): {merged}"


@pytest.fixture(scope="module")
def cores(run: Af293Run) -> dict[str, ClusterMatch]:
    """Each characterised cluster matched against the core extents of the tree's BGCs (``TestCoreExtent``)."""
    try:
        predicted = predicted_cores(run.report)
    except KeyError as error:
        pytest.fail(f"{error}: this tree was consolidated before T443 part (b); {REEXPORT_HINT}")
    return {match.cluster: match for match in match_clusters(TRUTH, predicted)}


class TestCoreExtent:
    """T443 part (b): the core extent of each BGC (``bgcs[].core``, rule ``1:k2g2b1``), measured against the same ground truth.

    The plan's pass criteria (section 7, Q1) for the core: median Jaccard 0.60 or more, under-extension 10 % or less, backbone
    recall loses nothing. They are measured here **in-sample**; the calibration is the held-out genomes' (T441). A tree whose
    consolidation predates part (b) has no core: re-run the consolidation (``REEXPORT_HINT``).
    """

    def test_every_gene_records_whether_it_is_in_the_core_and_why(self, run: Af293Run):
        bad = [
            (bgc["consolidated_id"], gene["locus_tag"])
            for bgc in run.report["bgcs"]
            for gene in bgc["genes"]
            if gene["detector_support"]["in_core"] is None or bool(gene["detector_support"]["core_basis"]) != gene["detector_support"]["in_core"]
        ]
        assert not bad, bad[:5]
        by_core = {bgc["consolidated_id"]: {t for run_ in bgc["core"]["runs"] for t in run_["genes"]} for bgc in run.report["bgcs"]}
        by_gene = {
            bgc["consolidated_id"]: {g["locus_tag"] for g in bgc["genes"] if g["detector_support"]["in_core"]} for bgc in run.report["bgcs"]
        }
        assert by_core == by_gene  # the runs and the per-gene flags say the same genes

    def test_the_core_is_inside_the_envelope_and_shrinks_it(self, run: Af293Run):
        for bgc in run.report["bgcs"]:
            assert bgc["envelope"]["start"] == bgc["max_start"] and bgc["envelope"]["end"] == bgc["max_end"]
            assert bgc["envelope"]["gene_count"] == len(bgc["genes"])
            core = bgc["core"]
            assert core["status"] == "defined" and bgc["max_start"] <= core["start"] <= core["end"] <= bgc["max_end"], bgc["consolidated_id"]
        assert sum(b["core"]["gene_count"] for b in run.report["bgcs"]) < sum(len(b["genes"]) for b in run.report["bgcs"]) / 2

    def test_backbone_recall_loses_nothing(self, cores: dict[str, ClusterMatch]):
        missed = {name: match.detecting_bgcs for name, match in cores.items() if not match.detected}
        assert not missed, f"no core holds a backbone gene of: {missed}"

    def test_under_extension_is_within_the_plans_ceiling(self, cores: dict[str, ClusterMatch]):
        genes = sum(len(cluster.locus_tags) for cluster in TRUTH)
        missing = sum(match.missing_genes for match in cores.values())
        assert missing / genes <= CORE_UNDER_EXTENSION_CEILING, f"{missing} of {genes} genes of the clusters are not in their best core"

    def test_median_jaccard_meets_the_plans_criterion(self, cores: dict[str, ClusterMatch]):
        assert median_jaccard(cores.values()) >= CORE_MEDIAN_JACCARD_FLOOR  # 0.600 in-sample; the envelope's is 0.259

    def test_boundary_jaccard_of_the_core_does_not_fall_below_its_floor(self, run: Af293Run, cores: dict[str, ClusterMatch]):
        regressed = {
            cluster.name: f"{cores[cluster.name].jaccard:.4f} in {cores[cluster.name].best_bgc} < {CORE_JACCARD_FLOORS[cluster.name]}"
            for cluster in SCORED
            if cores[cluster.name].jaccard < CORE_JACCARD_FLOORS[cluster.name]
        }
        assert not regressed, regressed
        assert all(cores[name].jaccard >= run.matches[name].jaccard for name in cores)  # the core never does worse than the envelope here

    def test_starship_captains_are_flagged_and_never_excluded(self, run: Af293Run):
        report_captains = {c["gene_id"] for c in run.report["starfish_captains"]}
        flagged = {tag for bgc in run.report["bgcs"] for tag in bgc["core"]["starship_captain_genes"]}
        assert flagged and flagged <= report_captains
        in_bgcs = {g["locus_tag"] for bgc in run.report["bgcs"] for g in bgc["genes"]}
        assert flagged == report_captains & in_bgcs  # every captain gene that is a gene of a BGC is flagged, in the core or not


class TestSplit:
    """T443 part (c), board decisions 56 and 57: a consensus BGC that holds several independent core anchors is split (rule ``1:d2:...``).

    On Af293 seven consensus BGCs hold two or more anchors in different antiSMASH protoclusters: ``BGC_002``, ``013``, ``016``, ``020``,
    ``044`` (gliotoxin and a terpene synthase), ``047`` and ``050`` (fumitremorgin, fumagillin and pseurotin) become 15 BGCs, so the tree has
    61. No characterised cluster is split (``TestBoundaries``) and none is merged. In-sample, like every Af293 value.
    """

    def test_every_bgc_records_the_rule_and_a_split_one_names_what_it_was_cut_from(self, run: Af293Run):
        version = run.report["metadata"]["split_rule"]["rule_version"]
        assert all(bgc["split_rule_version"] == version and bgc["anchors"] is not None for bgc in run.report["bgcs"])
        split = {bgc["consolidated_id"]: bgc["split_from"] for bgc in run.report["bgcs"] if bgc["split_from"]}
        assert split and all(re.fullmatch(r"BGC_\d{3}[a-z]+_NC_\d+\.1", bgc_id) for bgc_id in split)  # BGC_050a_NC_007201.1
        wholes = {bgc["consolidated_id"] for bgc in run.report["bgcs"] if not bgc["split_from"]}
        assert not wholes & set(split.values())  # the id a split BGC was cut from is no BGC of the report
        assert len(run.report["bgcs"]) == run.report["total_consolidated_bgcs"] == 61 and len(split) == 15

    def test_the_genes_are_partitioned_by_the_split(self, run: Af293Run):
        tags = [gene["locus_tag"] for bgc in run.report["bgcs"] for gene in bgc["genes"]]
        assert len(tags) == len(set(tags)) == 1066  # the same 1,066 genes as the 53 BGCs held, each in exactly one BGC

    def test_the_supercluster_is_three_bgcs_one_for_each_cluster_and_fumagillin_keeps_both_its_anchors(self, run: Af293Run):
        bgc_of = {name: run.matches[name].best_bgc for name in SUPERCLUSTER}
        assert len(set(bgc_of.values())) == 3, bgc_of
        assert {run.report_bgc(b)["split_from"] for b in bgc_of.values()} == {"BGC_050_NC_007201.1"}
        fumagillin = run.report_bgc(bgc_of["fumagillin"])
        assert {a["locus_tag"] for a in fumagillin["anchors"]} == {"AFUA_8G00370", "AFUA_8G00520"}  # the PKS and the terpene cyclase
        assert [a["accession"] for a in fumagillin["anchors"][0]["donors"]] == ["BGC0001067.5"]  # held by one curated entry (antiSMASH's KnownClusterBlast)
        assert {a["locus_tag"] for a in run.report_bgc(bgc_of["pseurotin"])["anchors"]} == {"AFUA_8G00540"}
        assert {a["locus_tag"] for a in run.report_bgc(bgc_of["fumitremorgin"])["anchors"]} == {"AFUA_8G00170"}

    def test_each_part_of_the_supercluster_says_its_own_class_and_its_own_curated_hit(self, run: Af293Run):
        # T473: a part's class is the synthesis of its own anchors' classes and its MIBiG hit is chosen among the whole KnownClusterBlast ranking
        # of the region by the pairs on its own genes, so the three parts no longer share the region's "Hybrid PKS-NRPS" and rank-1 hit. In-sample.
        parts = {name: run.report_bgc(run.matches[name].best_bgc) for name in SUPERCLUSTER}
        assert {name: part["consensus_class"] for name, part in parts.items()} == {
            "fumitremorgin": "NRPS", "fumagillin": "PKS", "pseurotin": "Hybrid PKS-NRPS"
        }
        assert parts["fumagillin"]["metadata"]["class_basis"]["tie"] is True  # a PKS beside a terpene synthase: the first anchor names the class
        assert not parts["fumitremorgin"]["metadata"]["class_basis"]["tie"] and not parts["pseurotin"]["metadata"]["class_basis"]["tie"]
        hits = {name: part["mibig_top_hit"] for name, part in parts.items()}
        assert hits["fumagillin"]["accession"] == "BGC0001067.5" and hits["fumagillin"]["label_eligible"] is True
        assert hits["pseurotin"]["accession"] == "BGC0001037.5" and hits["pseurotin"]["label_eligible"] is True
        assert hits["fumitremorgin"]["accession"] not in ("BGC0001067.5", "BGC0001037.5")  # the entries of the other two parts name none of its genes
        for part in parts.values():  # every pair listed is on a gene of the part
            tags = {gene["locus_tag"] for gene in part["genes"]}
            assert {pair["source_locus"] for pair in part["mibig_top_hit"]["synteny_genes"]} <= tags

    def test_gliotoxin_and_the_terpene_synthase_beside_it_are_two_bgcs(self, run: Af293Run):
        gliotoxin = run.matches["gliotoxin"].best_bgc
        assert gliotoxin == "BGC_044a_NC_007199.1"
        genes = {gene["locus_tag"] for gene in run.report_bgc(gliotoxin)["genes"]}
        assert "AFUA_6G09660" in genes and "AFUA_6G09770" not in genes  # gliP is in it, the terpene synthase is in BGC_044b
        assert "AFUA_6G09770" in {gene["locus_tag"] for gene in run.report_bgc("BGC_044b_NC_007199.1")["genes"]}

    def test_no_decision_splits_a_characterised_clusters_backbone(self, run: Af293Run):
        for decision in run.report["metadata"]["split_rule"]["decisions"]:
            for cluster in TRUTH:
                holding = [part for part in decision["parts"] if set(cluster.backbone_tags) & {g["locus_tag"] for g in run.report_bgc(part)["genes"]}]
                assert len(holding) <= 1, (cluster.name, holding)

    def test_the_split_raises_the_envelope_and_core_jaccard_of_the_clusters_it_separates(self, run: Af293Run, cores: dict[str, ClusterMatch]):
        # in-sample, before (part b) -> after (part c): fumagillin 0.259 -> 0.714 (core 0.341 -> 1.000), pseurotin 0.103 -> 0.353 (0.136 -> 0.545),
        # fumitremorgin 0.155 -> 0.450 (0.205 -> 0.500), gliotoxin 0.351 -> 0.419 (0.650 -> 0.722), neosartoricin 0.194 -> 0.500, fumivaline 0.125 -> 0.211
        assert run.matches["fumagillin"].jaccard >= 0.714 and cores["fumagillin"].jaccard == 1.0
        assert median_jaccard(run.matches.values()) >= 0.333 and median_jaccard(cores.values()) >= 0.722


class TestDetectorToolCounts:
    """T447: CoreFinder, BiG-SCAPE and the MIBiG search annotate a BGC, they do not detect one."""

    def test_the_tree_carries_annotator_evidence(self, run: Af293Run):
        # Without CoreFinder's evidence in tool_predictions the tests below cannot tell a right count from a lucky one.
        with_corefinder = [
            bgc["consolidated_id"]
            for bgc in run.report["bgcs"]
            if any(p["tool_name"] == "CoreFinder" for p in bgc["tool_predictions"])
        ]
        assert with_corefinder, "no BGC has CoreFinder evidence: consolidate with --run-corefinder (tests/fixtures/af293/README.md)"

    def test_every_bgc_counts_and_lists_detectors_only_and_its_tier_follows_its_basis(self, run: Af293Run):
        problems = [f"{bgc['consolidated_id']}: {p}" for bgc in run.report["bgcs"] for p in detector_count_problems(bgc)]
        assert not problems, problems[:5]

    def test_the_tsv_and_gff3_count_detectors_only(self, run: Af293Run):
        consolidated = run.tree / "consolidated"
        problems = export_count_problems(
            run.report["bgcs"],
            read_tsv_rows(consolidated / "fungi_bgc_consolidated.tsv"),
            read_gff3_clusters(consolidated / "fungi_bgc_consolidated.gff3"),
        )
        assert not problems, f"{len(problems)} mismatch(es), e.g. {problems[:3]}; {REEXPORT_HINT}"


class TestEvidenceTier:
    """T443 part (d): a BGC's tier is read from the detector types of its core genes (in-sample, like every Af293 value)."""

    def test_the_61_bgcs_are_the_old_medium_and_low_bgc_for_bgc(self, run: Af293Run):
        # before part (d): 0 High, 48 Medium, 13 Low (tool count). The 13 are antiSMASH-only or FunBGCeX-only; no BGC is held by an icsbgc anchor or a CASSIS window alone
        tiers = {}
        for bgc in run.report["bgcs"]:
            tiers[bgc["consensus_tier"]] = tiers.get(bgc["consensus_tier"], 0) + 1
        assert tiers == {"multi_evidence": 48, "single_evidence": 13}, tiers
        assert run.report["tier_summary"] == {"multi_evidence": 48, "single_evidence": 13, "anchor_only": 0}
        for bgc in run.report["bgcs"]:
            assert (len(bgc["metadata"]["tools"]) >= 2) == (bgc["consensus_tier"] == "multi_evidence"), bgc["consolidated_id"]

    def test_every_tier_is_read_from_the_core_and_records_the_rule(self, run: Af293Run):
        rule = run.report["metadata"]["tier_rule"]
        for bgc in run.report["bgcs"]:
            assert bgc["tier_rule_version"] == rule["rule_version"] == "1:m2:aanchor+promoter", bgc["consolidated_id"]
            assert bgc["tier_basis"]["scope"] == "core" and bgc["tier_basis"]["genes"] == bgc["core"]["gene_count"], bgc["consolidated_id"]

    def test_the_union_over_the_core_the_envelope_and_a_gene_with_two_types_give_the_same_tiers(self, run: Af293Run):
        # the choice the card left open (union of the types of the core genes, the literal reading) is not decided by this genome
        for bgc in run.report["bgcs"]:
            genes = [g["detector_support"] for g in bgc["genes"]]
            core = [g for g in genes if g["in_core"]]
            union = lambda gs: {t for g in gs for t in g["tier_types"]}
            agree = lambda many: "multi_evidence" if many else "single_evidence"
            assert bgc["consensus_tier"] == agree(len(union(core)) >= 2) == agree(len(union(genes)) >= 2) == agree(any(len(g["tier_types"]) >= 2 for g in core)), bgc["consolidated_id"]


class TestCoordinates:
    """T442 (fuzzy ``Orig. start`` / ``Orig. end``) and the 1-based inclusive contract."""

    def test_every_antismash_region_comment_is_read_and_16_have_a_fuzzy_bound(self, run: Af293Run):
        regions = read_region_files(run.tree / "antismash")  # raises on a comment it cannot read
        assert len(regions) == ANTISMASH_REGIONS
        assert sum(region.fuzzy for region in regions) == FUZZY_REGIONS
        # Chemical Structure's reader gives the same 1-based inclusive span for every region, fuzzy or not (before
        # T442 it gave None for the 16 fuzzy ones and the file was read relative to itself)
        for region in regions:
            assert antismash_region_span(run.tree / "antismash" / region.name) == (region.start, region.end), region.name

    def test_the_gliotoxin_region_is_fuzzy_and_holds_the_cluster(self, run: Af293Run):
        regions = {region.name: region for region in read_region_files(run.tree / "antismash")}
        region = regions["NC_007199.1.region004.gbk"]
        assert (region.start, region.start_fuzzy, region.end_fuzzy) == (2273973, True, False)  # Orig. start :: <2273972
        gliotoxin = next(cluster for cluster in TRUTH if cluster.name == "gliotoxin")
        assert region.start <= gliotoxin.start and gliotoxin.end <= region.end

    def test_8_of_the_21_clusters_lie_in_a_fuzzy_region_gliotoxin_included(self, run: Af293Run):
        found = clusters_in_fuzzy_regions(TRUTH, _extents(), read_region_files(run.tree / "antismash"))
        assert len(found) == CLUSTERS_IN_FUZZY_REGIONS and "gliotoxin" in found, found

    def test_gene_records_are_the_refseq_cds_extents_one_based_inclusive(self, run: Af293Run):
        extents = {
            row["locus_tag"]: (int(row["cds_start"]), int(row["cds_end"]), 1 if row["strand"] == "+" else -1)
            for row in read_locus_tag_rows()
        }
        compared, problems = gene_coordinate_problems(TRUTH, run.report, extents)
        assert compared == 158, "every gene of the 21 clusters is in a consensus BGC"
        assert not problems, problems[:5]

    def test_bgc_spans_are_one_based_and_every_gene_record_overlaps_its_span(self, run: Af293Run):
        assert bgc_span_problems(run.report) == []


@pytest.fixture(scope="module")
def routes(run: Af293Run):
    path = run.tree / "chemical_structure" / "structure_routes.tsv"
    if not path.is_file():
        pytest.skip(f"{path} is missing: run Chemical Structure on the tree (funsuite chemical-structure) for the route tests")
    return read_structure_routes(path)


class TestGliotoxinRoute:
    """CHEM-03: the gliotoxin locus is class-only although its cores are assemblable.

    ``structure_routes.tsv`` is read as the tree has it: Chemical Structure re-run on the re-consolidated copy with the T442
    fix writes the same table as the 2026-10-22 tree (the module docstring).
    """

    def test_gliotoxin_cores_are_assemblable_at_core_scope(self, run: Af293Run, routes):
        bgc_id = run.matches["gliotoxin"].best_bgc
        cores = core_routes(routes, bgc_id)
        assert cores, f"structure_routes.tsv has no core rows for {bgc_id}: it belongs to another consolidation"
        assert cores["AFUA_6G09660"] == "A_ASSEMBLE"  # gliP
        assert cores["AFUA_6G09610"] == "A_ASSEMBLE"

    def test_the_gliotoxin_locus_keeps_the_route_its_cores_allow(self, run: Af293Run, routes):
        """T443 part (c) fixes CHEM-03: antiSMASH's region004 has two protoclusters (an NRPS, core 2339537-2359124, and a terpene synthase,
        core 2392564-2395042), so the terpene synthase ``AFUA_6G09770`` is its own anchor and the consensus BGC is cut between it and gliP:
        ``BGC_044a`` holds gliotoxin and routes ``A_ASSEMBLE`` (``BGC_044b`` is the terpene synthase, ``B_CLASS``). Part (b)'s core extent
        could not do it (the terpene synthase has three detector types and FunBGCeX's ``BGC46`` holds both it and gliP)."""
        bgc_id = run.matches["gliotoxin"].best_bgc
        row = locus_route(routes, bgc_id)
        assert row is not None, f"structure_routes.tsv has no locus row for {bgc_id}: it belongs to another consolidation"
        assert (row["structure_route"], row["mixed_locus"]) == ("A_ASSEMBLE", "false")
