"""BGC Annotate (Step 2): a BGC's similarity to the entries of FunBGCs, from the ``ref_hit`` rows that ``reference_homology`` already writes, one to one,
for each BGC or part of a split BGC, beside T480's similarity to the fungal MIBiG entries (T598; curated retrieval pack of 2026-10-30, board decision 68;
spec ``docs/bgc_annotate.md`` §17 item 16).

**Why.** FunBGCs reached a BGC only through FunBGCeX's "Similar BGC", which ``context_ingest`` ingests and does not judge. FunBGCeX 1.0.1 computes that call as
the mean identity of the reference genes it hit, times the share of the reference's genes hit, over hits of at least 45 % identity and 50 % of the reference's
length, one call per FunBGCeX cluster: a score that mixes identity and completeness, one best homologue per gene, and a cluster that holds two parts of a split BGC
(T443 part c) gives both the same call (T473's ``funbgcs_similar_bgc_from``). ``reference_homology`` already searches every BGC protein against the proteins of
FunBGCs (``diamond blastp``, at most 25 targets per query, both coverages of 50 % or more), so grouping those hits by entry gives a similarity with **no new search**,
by the method of T480 (:mod:`~funsuite_bgc_np.bgc_annotate.mibig_entry_similarity`, whose pure functions this module calls: the matching, the metrics and T479's label rule
are written once).

**Pairs.** For one BGC and one FBGC entry, a pair is (a gene of the BGC, a gene of the entry) from a ``ref_hit`` row of the ``funbgcs`` database with identity of at
least ``funbgcs_entry_min_identity`` and query coverage of at least ``funbgcs_entry_min_query_coverage``. The row's reference is the ``PROT######`` id of ``proteins.csv``;
the entry and its genes come from the curated FunBGCs table of ``funsuite setup --tools curated_bgc`` (T596: :func:`~funsuite_bgc_np.curated_bgc.load_funbgcs_clusters`),
so a gene's position in its entry is read from there and never from the row. A hit to an ``FPROT`` entry (a single protein of ``proteins.csv``, no cluster) makes no pair
(counted); a ``PROT`` id the table does not know is an error, never a dropped pair (the tables and the search databases are not the ones one setup built:
``funsuite setup --tools curated_bgc``). The search keeps at most 25 targets per query: a pair outside a protein's 25 best FunBGCs hits is not seen, which the summary records
(``search_limits`` and ``proteins_at_the_target_cap``); nothing is searched again.

**Similarity** (``funsuite-heuristic:funbgcs-entry-coverage``). ``similarity_one_to_one`` is the share of the entry's genes that a maximum one-to-one matching of the pairs covers
(:func:`~funsuite_bgc_np.consolidation.mibig_label.one_to_one_matching`), whole percent, over **the entry's gene count in the curated table** (``len(FunbgcsCluster.genes)``: every
gene of the entry, the two whose ``proteins.csv`` sequence holds an internal stop included, which no search can match: ``ref_genes_not_searchable``). A row lists the genes of
the entry the matching did not pair (``ref_genes_unmatched``, with their positions): where one FunBGCs entry holds two pathways (FBGC00287: fumagillin and pseurotin), the
row of a BGC that carries one of them lists the other's genes as unmatched, and the label (T600) decides what that says.

**Floor and eligibility.** An entry is a row only when the matching pairs at least ``funbgcs_entry_min_matched_genes`` genes of the BGC (2); the others are counted
(:func:`entry_rows_with_left_out`, the summary's ``floor``; a row of one gene could never be eligible, T479). Eligibility is T479's rule with T479's ``mibig_label_*`` numbers, its
query-coverage floor read over the genes of the BGC's core extent (``funbgcs_entry_query_coverage_basis``, ``core`` like the MIBiG side, T503). FunBGCs records no class, so the
RiPP adaptation is not applied (``entry_class`` ``null``).

**Pairs and collinearity (T599).** Each row's ``pairs`` list is the matched pairs in the synteny pair schema both curated databases share
(``funsuite-curated-synteny-pair/1``, :class:`~funsuite_bgc_np.consolidation.models.CuratedSyntenyPair`; T598 recorded a draft of it): the BGC's gene (``source_locus``, ``query_index``,
``query_start`` / ``query_end`` / ``query_strand``), the entry's gene (``target_locus``: its NCBI protein id, else the ``PROT`` id; ``target_id`` the ``PROT`` id; ``target_name`` the curated protein
name; ``target_gene`` the symbol; ``target_order`` its place in the entry), its place in the entry's own GenBank record (``target_start`` / ``target_end`` / ``target_strand``,
``position_basis`` ``genbank``; ``null`` and ``proteins_csv_order`` for the 72 entries FBGC00801 onward that have no record: only the order is known) and DIAMOND's identity and coverages as
percents and bit score, in the order of the BGC. ``collinearity`` (``funsuite-heuristic:curated-collinearity``, :func:`~funsuite_bgc_np.consolidation.curated_synteny.collinearity`) says how
well those pairs keep the BGC's gene order: the Kendall tau, the inversions, the collinear blocks and the BGC's genes inside the matched span with no pair.

**FunBGCeX's call** is recorded beside each row as ``funbgcex_similar_bgc`` (the BGC's own call as the consolidated report records it: accession, metabolite, score, method, and the
FunBGCeX cluster it was shared from for a part of a split BGC) and ``funbgcex_call_is_this_entry``; the summary compares the two for every BGC. Step 1's output is unchanged and nothing here
recomputes FunBGCeX's score.

**The analogue** takes these rows as candidates (:func:`~funsuite_bgc_np.bgc_annotate.mibig_entry_similarity.choose_analogue`, source ``funbgcs_entry``); the analogue field keeps its name.
Similarity, never an identification or a novelty claim.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import __version__ as FUNSUITE_VERSION
from .. import refhits_db as refdb
from ..annotation_contract import vocabulary
from ..consolidation.curated_synteny import COLLINEARITY_METHOD, PAIR_SCHEMA, collinearity
from ..consolidation.mibig_label import BORDERLINE, ELIGIBILITY_METHOD, known_cluster_status
from ..consolidation.models import CuratedSyntenyPair, heuristic_method
from ..curated_bgc import FunbgcsCluster, FunbgcsGene, load_funbgcs_clusters, load_manifest
from ..defaults import TOOL_DEFAULTS
from .annotator import BgcInput, ProteinInput
from .mibig_entry_similarity import (
    COVERAGE_BASES,
    FUNBGCS_FEATURE_TYPE,
    EntryRule,
    entry_relation,
    judge_entry,
    search_limits,
)
from .. import taxon_relation as taxrel

ANNOTATOR = "reference_homology"
FEATURE_TYPE = FUNBGCS_FEATURE_TYPE
REF_HIT = "ref_hit"
#: The reference database of the ``ref_hit`` rows this reads (:data:`refdb.FUNBGCS`'s ``key``).
REFERENCE_DB = refdb.FUNBGCS.key
ENTRY_METHOD = heuristic_method("funbgcs-entry-coverage")
#: The source name of the analogue's candidate (``MibigAnalogueHit.source``).
ANALOGUE_SOURCE = "funbgcs_entry"
#: ``score_kind`` of a row: the one-to-one similarity as a whole percent.
SCORE_KIND = "funbgcs_entry_one_to_one_percent"
LEVEL_HINT = "E4"
#: The shape of a row's ``pairs``: the synteny pair of both curated databases (T598 recorded it as ``funsuite-curated-synteny-pair/0-t598-draft``, T599 made it final).
PAIRS_SCHEMA = PAIR_SCHEMA
#: The FunBGCs ids that are clusters (an ``FPROT`` entry is one protein of ``proteins.csv``: no cluster, no pair).
FBGC_PREFIX = "FBGC"
ENTRY_CLASS_NOTE = (
    "FunBGCs records no biosynthetic class for an entry, so T479's RiPP adaptation (a RiPP entry whose precursor no gene paired) cannot be applied; the entry's metabolite is "
    "FunBGCs' own name, never a class"
)
NON_INDEPENDENT_REASON = (
    "the taxon relation of the entry's organism to the genome (T437, decision 56), read from the organism name of the matched genes' ref_hit rows through the reviewed synonym "
    "table: a row is non_independent when the entry is of the same strain or species as the genome (R0, R1, R2), null when the relation is not assessed (FunBGCs gives no "
    "NCBI taxon id for its proteins: T596's GenBank taxon id is recorded as entry_taxid_genbank, and T600 decides what it may add)"
)


class FunbgcsTablesInconsistent(RuntimeError):
    """The ``ref_hit`` rows name a FunBGCs protein the curated FunBGCs table does not know: the tables and the reference databases are not the ones one setup built."""


# ---------------------------------------------------------------------------------------------------------------------
# The rule
# ---------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FunbgcsRule(EntryRule):
    """The numbers of this card (``TOOL_DEFAULTS["bgc_annotate"]``, ``funbgcs_entry_*``) and T479's label rule they are judged by (the fields and the judgement are
    :class:`~funsuite_bgc_np.bgc_annotate.mibig_entry_similarity.EntryRule`'s)."""

    @classmethod
    def from_defaults(cls) -> FunbgcsRule:
        section = TOOL_DEFAULTS["bgc_annotate"]
        base = EntryRule.from_defaults()
        basis = str(section["funbgcs_entry_query_coverage_basis"])
        if basis not in COVERAGE_BASES:
            raise ValueError(
                f"TOOL_DEFAULTS['bgc_annotate']['funbgcs_entry_query_coverage_basis'] is {basis!r}: one of {', '.join(COVERAGE_BASES)}"
            )
        minimum = section["funbgcs_entry_min_matched_genes"]
        if isinstance(minimum, bool) or not isinstance(minimum, int) or minimum < 1:
            raise ValueError(f"TOOL_DEFAULTS['bgc_annotate']['funbgcs_entry_min_matched_genes'] is {minimum!r}: a whole number of at least 1")
        return cls(
            min_identity=float(section["funbgcs_entry_min_identity"]),
            min_query_coverage=float(section["funbgcs_entry_min_query_coverage"]),
            coverage_basis=basis,
            label=base.label,
            min_matched_genes=minimum,
        )

    def as_record(self) -> dict[str, Any]:
        """The rule as the annotator's summary records it."""
        return {
            "method": ENTRY_METHOD,
            "eligibility_method": ELIGIBILITY_METHOD,
            "funbgcs_entry_min_identity": self.min_identity,
            "funbgcs_entry_min_query_coverage": self.min_query_coverage,
            "funbgcs_entry_min_matched_genes": self.min_matched_genes,
            "funbgcs_entry_query_coverage_basis": self.coverage_basis,
            "query_coverage_basis_means": COVERAGE_BASES[self.coverage_basis],
            "label_rule": self.label.as_record(),
        }


# ---------------------------------------------------------------------------------------------------------------------
# The curated table
# ---------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class CuratedFunbgcs:
    """The entries of the curated FunBGCs table, and the entry each gene (``PROT`` id) belongs to."""

    clusters: Mapping[str, FunbgcsCluster]
    owner: Mapping[str, str]
    genes: Mapping[str, FunbgcsGene]

    @classmethod
    def of(cls, clusters: Mapping[str, FunbgcsCluster]) -> CuratedFunbgcs:
        owner: dict[str, str] = {}
        genes: dict[str, FunbgcsGene] = {}
        for fbgc_id, cluster in clusters.items():
            for gene in cluster.genes:
                if gene.prot_id in owner:
                    raise FunbgcsTablesInconsistent(f"the curated FunBGCs table holds {gene.prot_id} in {owner[gene.prot_id]} and in {fbgc_id}")
                owner[gene.prot_id] = fbgc_id
                genes[gene.prot_id] = gene
        return cls(clusters, owner, genes)

    def gene_count(self, entry: str) -> int | None:
        """The genes of an entry (the denominator of its one-to-one similarity); ``None`` for an entry the table does not hold."""
        cluster = self.clusters.get(entry)
        return len(cluster.genes) if cluster is not None else None


def load_curated_funbgcs(root: Path | None = None) -> CuratedFunbgcs:
    """The curated FunBGCs table of ``funsuite setup --tools curated_bgc`` (T596). A missing table is :class:`~funsuite_bgc_np.curated_bgc.CuratedBgcNotInstalled`, which
    names the setup command (the pre-flight asks for it first: ``reference_homology`` requires ``curated_bgc``); nothing is built or downloaded here."""
    return CuratedFunbgcs.of(load_funbgcs_clusters(root))


def tables_provenance(root: Path | None = None) -> dict[str, Any]:
    """What the run records of the curated tables it read: the builder and schema versions, the FunBGCs table's sha256, the data repository's commit and the ``refhits`` pin the tables
    were built from, from the installation's manifest (``None`` for each when the manifest cannot be read: a test's synthetic table has none)."""
    try:
        manifest = load_manifest(root)
    except Exception:  # a missing or unreadable manifest is the pre-flight's finding; the run records what it could not read
        return {"manifest": None}
    outputs = (manifest.get("outputs") or {}).get("funbgcs_clusters.jsonl") or {}
    sources = (manifest.get("sources") or {}).get("funbgcs") or {}
    return {
        "manifest": "manifest.json",
        "builder_version": manifest.get("builder_version"),
        "schema_version": manifest.get("schema_version"),
        "funbgcs_clusters_sha256": outputs.get("sha256"),
        "funbgcs_data_repository_commit": (sources.get("data_repo") or {}).get("commit"),
        "refhits_funbgcs": ((manifest.get("refhits") or {}).get("funbgcs")),
    }


# ---------------------------------------------------------------------------------------------------------------------
# Pairs and rows
# ---------------------------------------------------------------------------------------------------------------------


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def entry_pairs(
    bgc: BgcInput,
    tag_to_key: Mapping[str, str],
    rows_by_key: Mapping[str, Sequence[Mapping[str, Any]]],
    curated: CuratedFunbgcs,
    rule: FunbgcsRule,
) -> tuple[dict[str, dict[tuple[str, str], dict[str, Any]]], int]:
    """``({entry: {(locus tag, PROT id): pair}}, hits to an FPROT entry)`` of one BGC.

    A pair is a ``ref_hit`` row of the ``funbgcs`` database on a gene of the BGC at identity of at least ``min_identity`` and query coverage of at least
    ``min_query_coverage``; a gene that several rows name for one reference keeps the best bit score. A row naming an ``FPROT`` entry makes no pair (counted: the second
    value); a ``PROT`` id the curated table does not hold, or holds in another entry than the row says, is a :class:`FunbgcsTablesInconsistent`.
    """
    pairs: dict[str, dict[tuple[str, str], dict[str, Any]]] = defaultdict(dict)
    fprot = 0
    for tag in bgc.locus_tags:
        key = tag_to_key.get(tag)
        for row in rows_by_key.get(key, ()) if key is not None else ():
            if row.get("feature_type") != REF_HIT or row.get("db_name") != REFERENCE_DB:
                continue
            q = row.get("qualifiers") or {}
            details = q.get("source_details") or {}
            named_entry = str(details.get("funbgcs_entry") or "")
            reference = str(q.get("reference_id") or str(row.get("feature_id") or "").partition(":")[2] or "")
            identity, coverage = _number(row.get("identity")), _number(row.get("q_coverage"))
            if not reference or identity is None or coverage is None:
                continue
            if identity < rule.min_identity or coverage < rule.min_query_coverage:
                continue
            if not named_entry.startswith(FBGC_PREFIX):
                fprot += 1
                continue
            owner = curated.owner.get(reference)
            if owner is None or owner != named_entry:
                raise FunbgcsTablesInconsistent(
                    f"the ref_hit rows put {reference} in the FunBGCs entry {named_entry}, and the curated FunBGCs table "
                    + (f"holds it in {owner}" if owner else "does not hold it")
                    + ": the reference databases and the curated tables are not the ones one setup built. Run 'funsuite setup --tools curated_bgc' "
                    "(after 'funsuite setup --tools refhits', if the databases were rebuilt)."
                )
            pair = {
                "locus_tag": tag,
                "reference": reference,
                "reference_name": q.get("name"),
                "identity": identity,
                "q_coverage": coverage,
                "t_coverage": _number(row.get("t_coverage")),
                "bitscore": _number(row.get("score")),
                "_method": row.get("method"),
                "_db_version": row.get("db_version"),
                "_taxon": {"relation": q.get("taxon_relation"), "non_independent": q.get("non_independent"), "taxid": q.get("ref_taxid")},
            }
            kept = pairs[named_entry].get((tag, reference))
            if kept is None or (pair["bitscore"] or 0.0) > (kept["bitscore"] or 0.0):
                pairs[named_entry][(tag, reference)] = pair
    return pairs, fprot


def _entry_label(cluster: FunbgcsCluster | None, entry: str) -> str:
    metabolite = (cluster.metabolite or cluster.representative_metabolite) if cluster is not None else None
    organism = cluster.organism if cluster is not None else None
    name = metabolite or entry
    return f"{name} ({organism})" if organism else name


def _percent(value: Any) -> float | None:
    """A fraction of the ``ref_hit`` row (identity, coverage: 0 to 1) as the percent the pair schema records (0 to 100, two decimals)."""
    number = _number(value)
    return None if number is None else round(100 * number, 2)


def pair_record(bgc: BgcInput, entry: str, tag: str, pair: Mapping[str, Any], gene: FunbgcsGene | None) -> dict[str, Any]:
    """One matched pair of a row, in :data:`PAIRS_SCHEMA` (:class:`~funsuite_bgc_np.consolidation.models.CuratedSyntenyPair`): the BGC's gene with its place in the BGC and its
    coordinates, the entry's gene with its place in the entry (the entry's own GenBank record's coordinates, ``position_basis`` ``genbank``; ``None`` and ``proteins_csv_order``
    where the entry has no record: only its order) and DIAMOND's numbers for the pair, identity and both coverages as percents.

    ``target_locus`` is the gene's NCBI protein id where it has one, else its ``PROT######`` id (``target_id`` always the ``PROT`` id, the one the ``refhits`` database and
    ``ref_genes_unmatched`` use)."""
    coordinates = bgc.gene_coordinates.get(tag)
    reference = str(pair["reference"])
    record = CuratedSyntenyPair(
        source_locus=tag,
        target_locus=(gene.ncbi_protein_id if gene and gene.ncbi_protein_id else reference),
        target_name=(gene.name if gene else None) or pair["reference_name"],
        identity=_percent(pair["identity"]),
        target_start=gene.start if gene else None,
        target_end=gene.end if gene else None,
        target_strand=gene.strand if gene else None,
        position_basis=(gene.position_basis if gene else None),
        target_order=gene.order if gene else None,
        target_gene=(gene.gene or gene.label) if gene else None,
        target_id=reference,
        target_ncbi_protein_id=gene.ncbi_protein_id if gene else None,
        query_index=bgc.locus_tags.index(tag) + 1 if tag in bgc.locus_tags else None,
        query_start=coordinates[0] if coordinates else None,
        query_end=coordinates[1] if coordinates else None,
        query_strand=coordinates[2] if coordinates else None,
        q_coverage=_percent(pair["q_coverage"]),
        t_coverage=_percent(pair["t_coverage"]),
        bitscore=pair["bitscore"],
    )
    return record.model_dump()


def match_collinearity(bgc: BgcInput, pairs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The collinearity (T599, ``funsuite-heuristic:curated-collinearity``) of one row's pairs against the BGC's genes in the BGC's order."""
    query_genes = [(tag, (bgc.gene_coordinates.get(tag) or (None, None, None))[2]) for tag in bgc.locus_tags]
    return collinearity(pairs, query_genes)


def unmatched_gene_record(gene: FunbgcsGene) -> dict[str, Any]:
    """A gene of the entry the one-to-one matching did not pair: where it is in the entry and whether any search could have matched it (``searchable``)."""
    return {
        "reference": gene.prot_id,
        "reference_order": gene.order,
        "reference_name": gene.name,
        "reference_gene": gene.gene or gene.label,
        "reference_start": gene.start,
        "reference_end": gene.end,
        "reference_strand": gene.strand,
        "searchable": gene.sequence_key is not None,
    }


def entry_rows(
    bgc: BgcInput,
    tag_to_key: Mapping[str, str],
    rows_by_key: Mapping[str, Sequence[Mapping[str, Any]]],
    curated: CuratedFunbgcs,
    rule: FunbgcsRule,
) -> list[dict[str, Any]]:
    """The ``funbgcs_entry_similarity`` rows of one BGC (the fields of ``annotator.ROW_FIELDS``), best first: one-to-one similarity (descending), then the larger entry, then the
    accession; ``rank`` is the place in that order. An entry whose matching pairs fewer than ``min_matched_genes`` genes of the BGC is no row
    (:func:`entry_rows_with_left_out` says which)."""
    return entry_rows_with_left_out(bgc, tag_to_key, rows_by_key, curated, rule)[0]


def entry_rows_with_left_out(
    bgc: BgcInput,
    tag_to_key: Mapping[str, str],
    rows_by_key: Mapping[str, Sequence[Mapping[str, Any]]],
    curated: CuratedFunbgcs,
    rule: FunbgcsRule,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """``(rows, left out, FPROT hits)`` of one BGC: the rows of :func:`entry_rows`, for each entry the floor ``min_matched_genes`` left out
    ``{"entry", "matched_genes", "ref_genes_total"}`` (by accession), and the number of hits to ``FPROT`` entries that made no pair."""
    by_entry, fprot = entry_pairs(bgc, tag_to_key, rows_by_key, curated, rule)
    evidence_class = next(e.evidence_class for e in vocabulary().feature_types[FEATURE_TYPE].emitters if e.annotator == ANNOTATOR)
    judged: list[tuple[Any, ...]] = []
    left_out: list[dict[str, Any]] = []
    for entry, pairs in by_entry.items():
        metrics, decision, matched = judge_entry(entry, pairs, reference_genes=curated.gene_count(entry), bgc=bgc, rule=rule)
        if len(matched) < rule.min_matched_genes:
            left_out.append({"entry": entry, "matched_genes": len(matched), "ref_genes_total": metrics["ref_genes_total"]})
            continue
        judged.append((entry, pairs, metrics, decision, matched))
    left_out.sort(key=lambda item: item["entry"])
    judged.sort(
        key=lambda item: (
            -(item[2]["similarity_one_to_one"] if item[2]["similarity_one_to_one"] is not None else -1),
            -(item[2]["ref_genes_total"] or 0),
            item[0],
        )
    )
    call = bgc.funbgcex_similar_bgc
    rows: list[dict[str, Any]] = []
    for rank, (entry, pairs, metrics, decision, matched) in enumerate(judged, start=1):
        cluster = curated.clusters[entry]
        first = next(iter(pairs.values()))
        matched_set = set(matched)
        matched_proteins = {reference for _, reference in matched}
        relation, non_independent = entry_relation([pair["_taxon"] for key_, pair in pairs.items() if key_ in matched_set])
        detail = decision.pop("label_detail", None)
        eligible = decision["label_eligible"]
        unmatched = [unmatched_gene_record(gene) for gene in cluster.genes if gene.prot_id not in matched_proteins]
        entry_pairs_made = sorted(
            (pair_record(bgc, entry, tag, pair, curated.genes.get(reference)) for (tag, reference), pair in pairs.items() if (tag, reference) in matched_set),
            key=lambda record: (record["query_index"] or 10**9, record["target_order"] or 10**9, record["target_id"] or ""),
        )
        release = first["_db_version"]
        qualifiers: dict[str, Any] = {
            "funbgcs_accession": entry,
            "funbgcs_release": release,
            "funbgcs_release_status": "pre-release" if "pre-release" in str(release) else "final",
            "metabolite": cluster.metabolite,
            "representative_metabolite": cluster.representative_metabolite,
            "entry_organism": cluster.organism,
            "entry_taxid_genbank": cluster.taxid,
            "entry_taxid_genbank_current": cluster.taxid_current,
            "entry_pmid": cluster.pmid,
            "entry_doi": cluster.doi,
            "entry_position_basis": cluster.position_basis,
            "entry_class": None,
            "rank": rank,
            **{key: metrics[key] for key in ("ref_genes_total", "ref_genes_hit", "ref_genes_matched", "similarity_one_to_one", "overcount")},
            **{key: metrics[key] for key in ("query_genes_hit", "query_genes_in_bgc", "query_gene_coverage", "core_gene_hit")},
            "query_coverage_basis": rule.coverage_basis,
            "core_genes_paired": sorted({tag for tag, _ in pairs} & set(bgc.core_locus_tags)),
            **decision,
            "known_cluster": known_cluster_status(eligible),
            "ref_genes_not_searchable": sum(1 for gene in cluster.genes if gene.sequence_key is None),
            "ref_genes_unmatched": unmatched,
            "pairs_considered": len(pairs),
            "pairs_schema": PAIRS_SCHEMA,
            "pairs": entry_pairs_made,
            "collinearity": match_collinearity(bgc, entry_pairs_made),
            "pairs_method": first["_method"],
            "taxon_relation": relation,
            "taxon_relation_name": taxrel.RELATION_NAMES[relation] if relation else None,
            "entry_taxid": first["_taxon"]["taxid"],
            "non_independent": non_independent,
            "funbgcex_similar_bgc": dict(call) if call is not None else None,
            "funbgcex_call_is_this_entry": None if call is None else call.get("accession") == entry,
            "derived_by": {
                "pairs": first["_method"],
                "collinearity": COLLINEARITY_METHOD,
                "coverage": ENTRY_METHOD,
                "one_to_one": "funsuite-heuristic:mibig-one-to-one",
                "eligibility": ELIGIBILITY_METHOD,
                "entry_genes_and_positions": "curated FunBGCs table of funsuite setup --tools curated_bgc (T596)",
            },
        }
        if detail:
            qualifiers["label_detail"] = detail
        percent = metrics["similarity_one_to_one"]
        rows.append(
            {
                "tool": "funsuite",
                "tool_version": FUNSUITE_VERSION,
                "method": ENTRY_METHOD,
                "db_name": REFERENCE_DB,
                "db_version": release,
                "feature_type": FEATURE_TYPE,
                "feature_id": f"{REFERENCE_DB}:{entry}",
                "feature_label": _entry_label(cluster, entry),
                "score": float(percent) if percent is not None else None,
                "score_kind": SCORE_KIND if percent is not None else None,
                "evidence_class": evidence_class,
                "level_hint": LEVEL_HINT,
                "qualifiers": qualifiers,
            }
        )
    return rows, left_out, fprot


def _proteins_at_the_target_cap(rows_by_key: Mapping[str, Sequence[Mapping[str, Any]]], cap: int) -> int:
    """How many of the scope's proteins have as many FunBGCs hits as the search keeps per query (``max_target_seqs``): a pair outside them is not seen."""
    return sum(1 for rows in rows_by_key.values() if sum(1 for row in rows if row.get("feature_type") == REF_HIT and row.get("db_name") == REFERENCE_DB) >= cap)


def derive_rows(
    bgcs: Sequence[BgcInput],
    proteins: Mapping[str, ProteinInput],
    rows_by_key: Mapping[str, Sequence[Mapping[str, Any]]],
    curated: CuratedFunbgcs,
    rule: FunbgcsRule,
    *,
    provenance: Mapping[str, Any] | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """The rows of every BGC by ``bgc_id`` (``[]``: searched, no row) and the summary of what they found, of what the floor on matched genes left out and how each BGC's
    best row compares with FunBGCeX's call."""
    tag_to_key = {tag: key for key, protein in proteins.items() for tag in protein.locus_tags}
    out: dict[str, list[dict[str, Any]]] = {}
    status = {"true": 0, "borderline": 0, "false": 0, "not_assessable": 0}
    entries: set[str] = set()
    entries_left_out: set[str] = set()
    left_out_by_bgc: dict[str, int] = {}
    independence = {"non_independent": 0, "independent": 0, "not_assessed": 0}
    fprot_hits = 0
    comparison: list[dict[str, Any]] = []
    for bgc in bgcs:
        rows, left_out, fprot = entry_rows_with_left_out(bgc, tag_to_key, rows_by_key, curated, rule)
        fprot_hits += fprot
        out[bgc.bgc_id] = rows
        if left_out:
            left_out_by_bgc[bgc.bgc_id] = len(left_out)
            entries_left_out.update(item["entry"] for item in left_out)
        for row in rows:
            q = row["qualifiers"]
            entries.add(q["funbgcs_accession"])
            label = q["label_eligible"]
            status["borderline" if label == BORDERLINE else "true" if label is True else "false" if label is False else "not_assessable"] += 1
            flag = q["non_independent"]
            independence["not_assessed" if flag is None else "non_independent" if flag else "independent"] += 1
        comparison.append(_comparison(bgc, rows, left_out))
    cap = search_limits()["max_target_seqs"]
    summary = {
        "method": ENTRY_METHOD,
        "release": refdb.FUNBGCS.release,
        "release_status": "final",
        "taxon_scope": refdb.TAXON_SCOPE_RECORD[REFERENCE_DB],
        "curated_tables": dict(provenance or {"manifest": None}),
        "curated_entries": len(curated.clusters),
        "rule": rule.as_record(),
        "search_limits": search_limits(),
        "proteins_at_the_target_cap": _proteins_at_the_target_cap(rows_by_key, cap),
        "bgcs": len(bgcs),
        "bgcs_with_a_row": sum(1 for rows in out.values() if rows),
        "rows": sum(len(rows) for rows in out.values()),
        "entries_with_a_row": len(entries),
        "entries_with_a_pair": len(entries | entries_left_out),
        "hits_to_fprot_entries": fprot_hits,
        "floor": {
            "funbgcs_entry_min_matched_genes": rule.min_matched_genes,
            "rows_left_out": sum(left_out_by_bgc.values()),
            "rows_before_floor": sum(len(rows) for rows in out.values()) + sum(left_out_by_bgc.values()),
            "entries_left_out": len(entries_left_out - entries),
            "bgcs_with_rows_left_out": len(left_out_by_bgc),
            "rows_left_out_by_bgc": dict(sorted(left_out_by_bgc.items())),
            "note": (
                "A (BGC, entry) pair is a row only when the one-to-one matching pairs at least funbgcs_entry_min_matched_genes genes of the BGC with genes of the entry "
                "(the floor of T523, applied to FunBGCs by T598). The entries it leaves out are counted here; a row of one matched gene could never be eligible under "
                "T479's rule, so no analogue depends on them."
            ),
        },
        "rows_by_eligibility": status,
        "entry_class": ENTRY_CLASS_NOTE,
        "non_independent": {"rule": NON_INDEPENDENT_REASON, "rows_by_independence": independence},
        "funbgcex_comparison": {
            "note": (
                "FunBGCeX's own 'Similar BGC' of each BGC (Step 1's output, unchanged and not recomputed) beside the BGC's best funbgcs_entry_similarity row. FunBGCeX's score is the mean "
                "identity of the reference genes it hit times the share of the reference's genes hit, one call per FunBGCeX cluster (a part of a split BGC takes the call of the cluster "
                "that holds its anchor, shared_with_other_parts_from); the row is a one-to-one matching over this BGC's own genes."
            ),
            "bgcs_with_a_funbgcex_call": sum(1 for item in comparison if item["funbgcex"] is not None),
            "bgcs_where_the_best_row_is_the_funbgcex_entry": sum(1 for item in comparison if item["same_entry"] is True),
            "bgcs_where_the_best_row_is_another_entry": sum(1 for item in comparison if item["same_entry"] is False),
            "bgcs": comparison,
        },
        "note": (
            "A row is a BGC's similarity to one FunBGCs entry from the ref_hit rows of this run (no new search) and the curated FunBGCs table: similarity, never an identification or a "
            "novelty claim. A pair outside a protein's 25 best FunBGCs hits is not seen. The entry's gene count is every gene of the entry in the curated table; a gene of the entry "
            "no pair reaches is listed in the row (ref_genes_unmatched)."
        ),
    }
    return out, summary


def _brief(row: Mapping[str, Any]) -> dict[str, Any]:
    q = row["qualifiers"]
    return {
        "accession": q["funbgcs_accession"],
        "metabolite": q["metabolite"],
        "ref_genes_matched": q["ref_genes_matched"],
        "ref_genes_total": q["ref_genes_total"],
        "similarity_one_to_one": q["similarity_one_to_one"],
        "label_eligible": q["label_eligible"],
        "rank": q["rank"],
    }


def _comparison(bgc: BgcInput, rows: Sequence[Mapping[str, Any]], left_out: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """One BGC's line of the FunBGCeX comparison: its call, its best row (rank 1) and, when FunBGCeX's entry is another, that entry's own row, or why it has none."""
    call = bgc.funbgcex_similar_bgc
    best = rows[0] if rows else None
    item: dict[str, Any] = {
        "bgc_id": bgc.bgc_id,
        "funbgcex": None
        if call is None
        else {key: call.get(key) for key in ("accession", "metabolite", "score", "shared_with_other_parts_from")},
        "best_row": _brief(best) if best else None,
        "same_entry": None if call is None or best is None else call.get("accession") == best["qualifiers"]["funbgcs_accession"],
        "funbgcex_entry_row": None,
    }
    if call is not None:
        own = next((row for row in rows if row["qualifiers"]["funbgcs_accession"] == call.get("accession")), None)
        if own is not None:
            item["funbgcex_entry_row"] = _brief(own)
        else:
            below = next((entry for entry in left_out if entry["entry"] == call.get("accession")), None)
            item["funbgcex_entry_row_missing"] = (
                f"the one-to-one matching pairs {below['matched_genes']} gene(s) of this BGC with the entry, below the floor"
                if below is not None
                else "no ref_hit pair of this BGC reaches the entry (identity, coverage or the search's 25 targets per protein)"
            )
    return item


def summary_floor_by_bgc(summary: Mapping[str, Any] | None) -> dict[str, int]:
    """The entries each BGC had left out by the floor on matched genes, by ``bgc_id``, from the ``reference_homology`` summary's ``funbgcs_entry_similarity`` record. ``{}`` when the
    record is absent or says nothing was derived (benchmark mode, ``reference_homology`` not run): nothing was judged below a floor."""
    floor = (summary or {}).get("floor")
    if not isinstance(floor, Mapping):
        return {}
    by_bgc = floor.get("rows_left_out_by_bgc")
    if not isinstance(by_bgc, Mapping):
        return {}
    return {str(bgc_id): count for bgc_id, count in by_bgc.items() if isinstance(count, int) and not isinstance(count, bool) and count > 0}


def summary_derived(summary: Mapping[str, Any] | None) -> bool:
    """Whether the ``reference_homology`` summary records that the FunBGCs rows were derived in the run (the source ran)."""
    return bool(isinstance(summary, Mapping) and summary.get("derived") is True)


__all__ = [
    "ANALOGUE_SOURCE",
    "CuratedFunbgcs",
    "FEATURE_TYPE",
    "FunbgcsRule",
    "FunbgcsTablesInconsistent",
    "PAIRS_SCHEMA",
    "derive_rows",
    "entry_pairs",
    "entry_rows",
    "entry_rows_with_left_out",
    "load_curated_funbgcs",
    "match_collinearity",
    "pair_record",
    "summary_derived",
    "summary_floor_by_bgc",
    "tables_provenance",
]
