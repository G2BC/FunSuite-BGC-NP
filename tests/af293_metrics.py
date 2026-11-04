"""Measurements of the Af293 regression test (T449 part (b)): pure functions over a consolidated report and the ground truth.

``test_af293_regression.py`` reads a real Af293 results tree and measures it with these functions; ``test_af293_metrics.py``
tests them on synthetic data. Nothing here reads the host: a function takes a parsed report (``consolidated/
fungi_bgc_consolidated.json`` as a dict), the ground-truth clusters of ``af293_ground_truth.py`` and, for the exports, paths
the caller names. It lives in ``tests/`` and not in ``src/`` because no command of the package uses it; a benchmark card
(T441, T282) that needs the same metrics moves it, with its tests, to the package.

Definitions (plan ``development_plan_2026-10-27.md`` section 7, Q8; audit report section 11, "Metrics by stage"):

* **detected**: a backbone gene of the cluster is inside a consensus BGC (one of the BGC's gene records has its locus tag).
* **Jaccard / recall / extra / missing**: over the sets of locus tags of the cluster (the ground truth's RefSeq gene set) and
  of the BGC (every gene record of the consensus span), for the *best* BGC: the one sharing a gene with the cluster that has
  the highest Jaccard (the first in the report on a tie). A cluster no BGC shares a gene with has Jaccard 0.
* **merge**: a BGC that holds a backbone gene of two or more characterised clusters. **split**: a cluster whose backbone genes
  are in two or more BGCs.
* A cluster whose ``scoring_use`` is ``recall_only`` (backbone only) is detected and counted for recall, and never enters a
  boundary aggregate.

Coordinates are 1-based inclusive.
"""

from __future__ import annotations

import csv
import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from af293_ground_truth import GroundTruthCluster
from funsuite_bgc_np.antismash_region_comment import read_region_bounds
from funsuite_bgc_np.consolidation.evidence_tier import evidence_tier_version, tier_for_types
from funsuite_bgc_np.consolidation.models import annotator_tool_names, detector_tool_names


@dataclass(frozen=True)
class PredictedBgc:
    """A consensus BGC as the report gives it: id, scaffold, span and the locus tags of its gene records."""

    id: str
    contig: str
    start: int
    end: int
    locus_tags: frozenset[str]


def predicted_bgcs(report: Mapping[str, Any]) -> list[PredictedBgc]:
    """The consensus BGCs of a ``ConsolidatedSampleReport`` dict, in the report's order."""
    return [
        PredictedBgc(
            id=bgc["consolidated_id"],
            contig=bgc["scaffold"],
            start=int(bgc["max_start"]),
            end=int(bgc["max_end"]),
            locus_tags=frozenset(gene["locus_tag"] for gene in bgc.get("genes") or ()),
        )
        for bgc in report["bgcs"]
    ]


def predicted_cores(report: Mapping[str, Any]) -> list[PredictedBgc]:
    """The core extent of each consensus BGC (T443 part b) as the set of genes of its runs, in the report's order; a BGC whose core
    is empty has no gene, and one that records no core (a report written before part b) raises ``KeyError``: such a tree needs the
    consolidation re-run. ``start`` / ``end`` are the core's hull (0 for an empty core)."""
    cores = []
    for bgc in report["bgcs"]:
        core = bgc["core"]
        if core is None:
            raise KeyError(f"{bgc['consolidated_id']} records no core extent")
        cores.append(
            PredictedBgc(
                id=bgc["consolidated_id"],
                contig=bgc["scaffold"],
                start=int(core.get("start") or 0),
                end=int(core.get("end") or 0),
                locus_tags=frozenset(tag for run in core.get("runs") or () for tag in run["genes"]),
            )
        )
    return cores


def jaccard(left: Iterable[str], right: Iterable[str]) -> float:
    a, b = set(left), set(right)
    union = a | b
    return len(a & b) / len(union) if union else 0.0


@dataclass(frozen=True)
class ClusterMatch:
    """How one characterised cluster was found in a report."""

    cluster: str
    scores_boundary: bool
    detecting_bgcs: tuple[str, ...]  # BGCs holding a backbone gene of the cluster
    overlapping_bgcs: tuple[str, ...]  # BGCs sharing at least one gene with the cluster
    best_bgc: str | None
    jaccard: float
    recall: float  # the share of the cluster's genes the best BGC holds
    extra_genes: int  # genes of the best BGC that are not the cluster's
    missing_genes: int  # genes of the cluster the best BGC does not hold

    @property
    def detected(self) -> bool:
        return bool(self.detecting_bgcs)


def match_clusters(truth: Sequence[GroundTruthCluster], bgcs: Sequence[PredictedBgc]) -> list[ClusterMatch]:
    """One :class:`ClusterMatch` per ground-truth cluster, in the ground truth's order."""
    matches = []
    for cluster in truth:
        genes = frozenset(cluster.locus_tags)
        backbone = frozenset(cluster.backbone_tags)
        detecting = tuple(bgc.id for bgc in bgcs if backbone & bgc.locus_tags)
        overlapping = [bgc for bgc in bgcs if genes & bgc.locus_tags]
        best = max(overlapping, key=lambda bgc: jaccard(genes, bgc.locus_tags), default=None)  # first wins a tie
        shared = len(genes & best.locus_tags) if best else 0
        matches.append(
            ClusterMatch(
                cluster=cluster.name,
                scores_boundary=cluster.scores_boundary,
                detecting_bgcs=detecting,
                overlapping_bgcs=tuple(bgc.id for bgc in overlapping),
                best_bgc=best.id if best else None,
                jaccard=jaccard(genes, best.locus_tags) if best else 0.0,
                recall=shared / len(genes) if genes else 0.0,
                extra_genes=len(best.locus_tags) - shared if best else 0,
                missing_genes=len(genes) - shared,
            )
        )
    return matches


def merged_bgcs(matches: Iterable[ClusterMatch]) -> dict[str, tuple[str, ...]]:
    """``{BGC id: the clusters whose backbone it holds}`` for every BGC that holds those of two or more clusters."""
    by_bgc: dict[str, list[str]] = {}
    for match in matches:
        for bgc_id in match.detecting_bgcs:
            by_bgc.setdefault(bgc_id, []).append(match.cluster)
    return {bgc_id: tuple(names) for bgc_id, names in by_bgc.items() if len(names) >= 2}


def split_clusters(matches: Iterable[ClusterMatch]) -> list[str]:
    """The clusters whose backbone genes are in two or more BGCs."""
    return [match.cluster for match in matches if len(match.detecting_bgcs) >= 2]


def boundary_jaccards(matches: Iterable[ClusterMatch]) -> list[float]:
    """The Jaccard of every cluster that scores its boundary (the ``recall_only`` ones are left out)."""
    return [match.jaccard for match in matches if match.scores_boundary]


def median_jaccard(matches: Iterable[ClusterMatch]) -> float:
    values = boundary_jaccards(matches)
    if not values:
        raise ValueError("no cluster scores its boundary")
    return statistics.median(values)


def floor3(value: float) -> float:
    """``value`` rounded down to three decimals: what a floor pinned from a measurement is written as."""
    return int(value * 1000 + 1e-9) / 1000


# --- detector tool counts (T447) -------------------------------------------------------------------------------------


def detector_count_problems(bgc: Mapping[str, Any]) -> list[str]:
    """What is wrong with one BGC's tool count, tool list and tier in the JSON report (empty when right).

    CoreFinder, BiG-SCAPE and the MIBiG search annotate a BGC and never detect one: ``metadata.tool_count`` and
    ``metadata.tools`` hold the distinct detecting tools of ``tool_predictions``. The tier (T443 part d) is not a tool count: it is the rule
    applied to the detector types its own ``tier_basis`` records, with the rule version the report states.
    """
    names = [prediction["tool_name"] for prediction in bgc.get("tool_predictions") or ()]
    detectors = detector_tool_names(names)
    metadata = bgc.get("metadata") or {}
    problems = []
    if metadata.get("tools") != detectors:
        problems.append(f"metadata.tools {metadata.get('tools')} is not the detecting tools {detectors}")
    if metadata.get("tool_count") != len(detectors):
        problems.append(f"metadata.tool_count {metadata.get('tool_count')} is not {len(detectors)}")
    if annotator_tool_names(metadata.get("tools") or ()):
        problems.append(f"metadata.tools lists an annotator: {annotator_tool_names(metadata['tools'])}")
    basis = bgc.get("tier_basis")
    if basis is None:
        problems.append("no tier_basis: the tree was consolidated before T443 part d (re-run funsuite consolidate)")
    else:
        expected = tier_for_types(basis.get("support_types") or [], basis.get("types") or [])
        if bgc.get("consensus_tier") != expected:
            problems.append(f"consensus_tier {bgc.get('consensus_tier')} is not the tier of the types {basis.get('support_types')} ({expected})")
        if bgc.get("tier_rule_version") != evidence_tier_version():
            problems.append(f"tier_rule_version {bgc.get('tier_rule_version')} is not {evidence_tier_version()}")
    return problems


def read_tsv_rows(path: Path) -> dict[str, dict[str, str]]:
    """``consolidated/fungi_bgc_consolidated.tsv`` by ``consolidated_id``."""
    with path.open(newline="", encoding="utf-8") as handle:
        return {row["consolidated_id"]: row for row in csv.DictReader(handle, delimiter="\t")}


def read_gff3_clusters(path: Path) -> dict[str, dict[str, str]]:
    """The attributes of the ``biosynthetic_gene_cluster`` rows of ``fungi_bgc_consolidated.gff3`` by their ``ID``."""
    clusters: dict[str, dict[str, str]] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            fields = line.rstrip("\n").split("\t")
            if len(fields) == 9 and fields[2] == "biosynthetic_gene_cluster":
                attributes = dict(item.split("=", 1) for item in fields[8].split(";") if "=" in item)
                clusters[attributes["ID"]] = attributes
    return clusters


def export_count_problems(
    bgcs: Sequence[Mapping[str, Any]],
    tsv: Mapping[str, Mapping[str, str]],
    gff3: Mapping[str, Mapping[str, str]],
) -> list[str]:
    """Where the TSV and the GFF3 disagree with the JSON about a BGC's detecting tools (empty when they agree)."""
    problems = []
    for bgc in bgcs:
        bgc_id = bgc["consolidated_id"]
        metadata = bgc["metadata"]
        row, attributes = tsv.get(bgc_id), gff3.get(bgc_id)
        if row is None:
            problems.append(f"{bgc_id}: no TSV row")
        else:
            if row["tool_count"] != str(metadata["tool_count"]):
                problems.append(f"{bgc_id}: TSV tool_count {row['tool_count']} is the JSON's {metadata['tool_count']}")
            if row["tools"] != ",".join(metadata["tools"]):
                problems.append(f"{bgc_id}: TSV tools {row['tools']!r} are not the JSON's {metadata['tools']}")
        if attributes is None:
            problems.append(f"{bgc_id}: no GFF3 biosynthetic_gene_cluster row")
        elif attributes.get("tools") != ",".join(metadata["tools"]):
            problems.append(f"{bgc_id}: GFF3 tools {attributes.get('tools')!r} are not the JSON's {metadata['tools']}")
    return problems


# --- coordinates (T442 and the 1-based inclusive contract) -------------------------------------------------------------


@dataclass(frozen=True)
class RegionFile:
    """An antiSMASH region GenBank: its record, its 1-based inclusive span in it and which ends are fuzzy."""

    name: str
    record_id: str
    start: int
    end: int
    start_fuzzy: bool
    end_fuzzy: bool

    @property
    def fuzzy(self) -> bool:
        return self.start_fuzzy or self.end_fuzzy


def read_region_files(antismash_dir: Path) -> list[RegionFile]:
    """Every ``*.regionNNN.gbk`` of an antiSMASH output directory, read with the package's one ``Orig.`` parser (T442).

    Raises what the parser raises (``AntismashRegionCommentError``) for a comment that cannot be read, and
    ``ValueError`` for a region file with no ``Orig.`` comment, which antiSMASH always writes.
    """
    from Bio import SeqIO

    regions = []
    for path in sorted(antismash_dir.glob("*.region*.gbk")):
        record = next(SeqIO.parse(str(path), "genbank"))
        bounds = read_region_bounds(record, path)
        if bounds is None:
            raise ValueError(f"{path.name} has no Orig. start / Orig. end comment")
        start, end = bounds.span
        regions.append(RegionFile(path.name, record.id, start, end, bounds.start_fuzzy, bounds.end_fuzzy))
    return regions


def clusters_in_fuzzy_regions(
    truth: Iterable[GroundTruthCluster],
    extents: Mapping[str, tuple[int, int]],
    regions: Sequence[RegionFile],
) -> list[str]:
    """The clusters whose first backbone gene lies in an antiSMASH region that has a fuzzy (``<`` / ``>``) bound.

    ``extents`` is ``{locus tag: (CDS start, CDS end)}``; the region is the one of the cluster's contig that contains the
    gene.
    """
    found = []
    for cluster in truth:
        start, end = extents[cluster.backbone_tags[0]]
        holding = [r for r in regions if r.record_id == cluster.contig and r.start <= start and end <= r.end]
        if any(region.fuzzy for region in holding):
            found.append(cluster.name)
    return found


def gene_coordinate_problems(
    truth: Iterable[GroundTruthCluster],
    report: Mapping[str, Any],
    extents: Mapping[str, tuple[int, int, int]],
) -> tuple[int, list[str]]:
    """``(genes compared, problems)``: a ground-truth gene in a BGC whose record is not the RefSeq CDS extent and strand.

    ``extents`` is ``{locus tag: (CDS start, CDS end, strand)}`` with strand ``1`` / ``-1``; the report's gene records
    are 1-based inclusive. A ground-truth gene in no BGC is not compared (detection measures that).
    """
    wanted = {tag for cluster in truth for tag in cluster.locus_tags}
    compared, problems = 0, []
    for bgc in report["bgcs"]:
        for gene in bgc.get("genes") or ():
            tag = gene["locus_tag"]
            if tag not in wanted:
                continue
            compared += 1
            expected = extents[tag]
            got = (gene["start"], gene["end"], gene["strand"])
            if got != expected:
                problems.append(f"{bgc['consolidated_id']} {tag}: {got} is not RefSeq's {expected} (start, end, strand)")
    return compared, problems


def bgc_span_problems(report: Mapping[str, Any]) -> list[str]:
    """BGCs whose span is not ``1 <= start <= end`` or that hold a gene record sharing no base with the span.

    A gene that straddles the span's edge is a gene of the BGC (the consolidation takes every CDS that overlaps the
    consensus span, a documented choice), so it is not a problem; overlap length is ``min(ends) - max(starts) + 1``.
    """
    problems = []
    for bgc in report["bgcs"]:
        start, end = bgc["max_start"], bgc["max_end"]
        if not 1 <= start <= end:
            problems.append(f"{bgc['consolidated_id']}: span {start}-{end} is not 1 <= start <= end")
        for gene in bgc.get("genes") or ():
            if min(gene["end"], end) - max(gene["start"], start) + 1 < 1:
                problems.append(f"{bgc['consolidated_id']} {gene['locus_tag']}: {gene['start']}-{gene['end']} is outside {start}-{end}")
    return problems


# --- Chemical Structure routes (CHEM-03) -------------------------------------------------------------------------------


def read_structure_routes(path: Path) -> list[dict[str, str]]:
    """The rows of ``chemical_structure/structure_routes.tsv``: one ``locus`` row per BGC, one ``core`` row per core."""
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def locus_route(rows: Sequence[Mapping[str, str]], bgc_id: str) -> Mapping[str, str] | None:
    return next((row for row in rows if row["bgc_id"] == bgc_id and row["scope"] == "locus"), None)


def core_routes(rows: Sequence[Mapping[str, str]], bgc_id: str) -> dict[str, str]:
    """``{core locus tag: structure route}`` of a BGC."""
    return {row["locus_tag"]: row["structure_route"] for row in rows if row["bgc_id"] == bgc_id and row["scope"] == "core"}


# --- values pinned from the re-consolidated Af293 tree (T449 part (b)) --------------------------------------------------
# How they were measured is in the docstring of ``test_af293_regression.py``.

#: The consensus BGC's Jaccard with each boundary-scored cluster, over locus tags, rounded down to three decimals
#: (``floor3``): the values of the re-consolidated tree (module docstring). The audit's own table
#: (``audit_2026-10-23/af293_mining_benchmark.csv``, "Consolidated_jaccard") gives the same numbers, rounded to nearest, for
#: the same 53 BGCs. A later card that narrows the boundaries raises them; one that widens them fails here.
JACCARD_FLOORS = {
    "gliotoxin": 0.419,
    "fumagillin": 0.714,
    "pseurotin": 0.352,
    "fumitremorgin": 0.45,
    "helvolic_acid": 0.6,
    "trypacidin": 0.466,
    "DHN_melanin": 0.222,
    "fumiquinazoline": 0.185,
    "hexadehydroastechrome": 0.258,
    "fumisoquin_fumipyrrole": 0.318,
    "fusarinine_TAFC": 0.176,
    "endocrocin": 0.166,
    "neosartoricin_fumicycline": 0.5,
    "fumigaclavine": 0.423,
    "pyripyropene": 0.333,
    "sphingofungin": 0.266,
    "xanthocillin": 0.35,
    "fumivaline_crm": 0.21,
    "sartorypyrone": 0.29,
}
#: Median Jaccard of the 19 (the audit reports 0.259 = 0.2586 rounded for the BGC union, which equals antiSMASH's, audit C02; 0.333 once
#: the split rule cuts the supercluster and six other BGCs, T443 part c: the floors of the six clusters it improved, and this one, are the
#: values of the re-consolidated tree).
MEDIAN_JACCARD_FLOOR = 0.333

#: The three clusters one consensus BGC held until the split rule of T443 part c (audit C02).
SUPERCLUSTER = frozenset({"fumagillin", "pseurotin", "fumitremorgin"})

#: The core extent's Jaccard with each boundary-scored cluster (T443 part b, rule ``1:k2g2b1``), over locus tags, rounded down to
#: three decimals: the values of the re-consolidated tree. **In-sample**: Af293 is in MIBiG, FunBGCs and f-BGM's training data, so
#: these are a regression fixture and not a calibration (decision 56: calibration is on the held-out genomes, T441); revising a
#: number of ``TOOL_DEFAULTS["core_extent"]`` moves them and is a deliberate edit of this table.
CORE_JACCARD_FLOORS = {
    "gliotoxin": 0.722,
    "fumagillin": 1.0,
    "pseurotin": 0.545,
    "fumitremorgin": 0.5,
    "helvolic_acid": 0.9,
    "trypacidin": 0.866,
    "DHN_melanin": 0.428,
    "fumiquinazoline": 1.0,
    "hexadehydroastechrome": 1.0,
    "fumisoquin_fumipyrrole": 0.777,
    "fusarinine_TAFC": 0.2,
    "endocrocin": 0.333,
    "neosartoricin_fumicycline": 0.75,
    "fumigaclavine": 0.916,
    "pyripyropene": 0.6,
    "sphingofungin": 0.8,
    "xanthocillin": 0.7,
    "fumivaline_crm": 0.666,
    "sartorypyrone": 0.3,
}
#: The plan's pass criterion for the core (section 7, Q1): median Jaccard 0.60 or more; measured 0.600 on Af293 (in-sample).
CORE_MEDIAN_JACCARD_FLOOR = 0.6
#: The plan's under-extension ceiling: at most 10 % of a cluster's genes may be missing from its best core (measured 4 of 158).
CORE_UNDER_EXTENSION_CEILING = 0.10

#: antiSMASH regions of the run (profile ``full``, 8.0.4), and how many have a fuzzy bound (T442: 16 of 43).
ANTISMASH_REGIONS = 43
FUZZY_REGIONS = 16
#: Characterised clusters whose backbone gene lies in a fuzzy region (T442: 8 of the 21, gliotoxin included).
CLUSTERS_IN_FUZZY_REGIONS = 8
