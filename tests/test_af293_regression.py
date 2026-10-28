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

    def test_merges_do_not_get_worse(self, run: Af293Run):
        # Ceiling: today one BGC holds three clusters' backbones (audit C02); no other BGC may hold two.
        merged = merged_bgcs(run.matches.values())
        assert len(merged) <= 1, merged
        assert all(set(names) <= SUPERCLUSTER for names in merged.values()), merged

    @pytest.mark.xfail(
        strict=True,
        reason="T443 (audit C02): one consensus BGC (BGC_050) holds the backbones of the fumagillin, pseurotin and "
        "fumitremorgin clusters; the split rule must give each its own BGC",
    )
    def test_no_bgc_merges_two_characterised_clusters(self, run: Af293Run):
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

    def test_the_core_of_the_supercluster_has_a_run_for_fumitremorgin_apart_from_fumagillin_and_pseurotin(self, run: Af293Run):
        """Part (c) splits ``BGC_050``; the core's runs already show where: the antiSMASH-only stretch of 8 genes between the
        fumitremorgin genes and the fumagillin and pseurotin genes is wider than the run gap, so it starts a new run."""
        runs_of = {}
        for name in SUPERCLUSTER:
            bgc_id = run.matches[name].best_bgc
            bgc = next(b for b in run.report["bgcs"] if b["consolidated_id"] == bgc_id)
            backbone = set(next(c.backbone_tags for c in TRUTH if c.name == name))
            runs_of[name] = {index for index, core_run in enumerate(bgc["core"]["runs"]) if backbone & set(core_run["genes"])}
        assert all(len(indexes) == 1 for indexes in runs_of.values()), runs_of  # each backbone is in one run
        assert runs_of["fumitremorgin"] != runs_of["fumagillin"] and runs_of["fumagillin"] == runs_of["pseurotin"], runs_of

    def test_starship_captains_are_flagged_and_never_excluded(self, run: Af293Run):
        report_captains = {c["gene_id"] for c in run.report["starfish_captains"]}
        flagged = {tag for bgc in run.report["bgcs"] for tag in bgc["core"]["starship_captain_genes"]}
        assert flagged and flagged <= report_captains
        in_bgcs = {g["locus_tag"] for bgc in run.report["bgcs"] for g in bgc["genes"]}
        assert flagged == report_captains & in_bgcs  # every captain gene that is a gene of a BGC is flagged, in the core or not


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

    def test_every_bgc_counts_and_lists_detectors_only_and_its_tier_follows(self, run: Af293Run):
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

    @pytest.mark.xfail(
        strict=True,
        reason="T443 part (c) (audit CHEM-03, a consequence of C02): the terpene synthase AFUA_6G09770 is in the gliotoxin BGC "
        "and the locus is B_CLASS with mixed_locus=true. Part (b)'s core extent does not remove it: antiSMASH, FunBGCeX "
        "(cluster BGC46, 'NRPS, chimeric TS', which holds gliP and the terpene synthase) and f-BGM all put it inside the gliotoxin "
        "cluster, so it has three detector types and lies in the tightest FunBGCeX prediction around gliP, and structure_routes.tsv "
        "is the same under --gene-scope core and envelope. Splitting at antiSMASH's protoclusters (region004: an NRPS core "
        "2339537-2359124 and a terpene core 2392564-2395042) is what separates it",
    )
    def test_the_gliotoxin_locus_keeps_the_route_its_cores_allow(self, run: Af293Run, routes):
        bgc_id = run.matches["gliotoxin"].best_bgc
        row = locus_route(routes, bgc_id)
        assert row is not None, f"structure_routes.tsv has no locus row for {bgc_id}: it belongs to another consolidation"
        assert (row["structure_route"], row["mixed_locus"]) == ("A_ASSEMBLE", "false")
