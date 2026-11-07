"""BGC Annotate (Step 2): a BGC's similarity to the fungal entries of MIBiG 5.0rc1, from the ``ref_hit`` rows that
``reference_homology`` already writes, and the BGC's MIBiG analogue across both MIBiG sources (T480; board decision 58 U4;
spec ``docs/bgc_annotate.md`` §17 item 13 and §23 item 14, comparison rows C15 and C17).

KnownClusterBlast was on antiSMASH's bundled MIBiG 4.0 (decision 56) until T536 built its data from 5.0rc1 too (``kcb_mibig5``); 4.0 has no gliotoxin: the entry of Af293's gliotoxin
cluster, BGC0000361, is retired there, and BGC0003307 is active in MIBiG 5.0rc1. ``reference_homology`` searches every BGC protein
against that release's fungal entries (T491), so grouping its hits by entry gives a BGC-level similarity with **no new search**.
This is the *R. edulis* method (§19): DIAMOND hits, then a one-to-one bipartite matching, then the label rule.

**Pairs.** For one BGC and one MIBiG 5 entry, a pair is (a gene of the BGC, a reference protein of the entry) from a ``ref_hit`` row
of the ``mibig`` database with identity of at least ``mibig_entry_min_identity`` (0.30) and query coverage of at least
``mibig_entry_min_query_coverage`` (0.25). The search keeps only hits with both coverages of 0.50 or more and at most 25 targets per
query and database (``refhits_db.SEARCH_OPTIONS``), so the coverage floor adds nothing the search has not done, and a pair to an
entry outside a protein's 25 best MIBiG hits is not seen: both are recorded (:func:`search_limits`), nothing is searched again.

**Similarity** (``funsuite-heuristic:mibig-entry-coverage``). ``similarity_one_to_one`` is the share of the entry's reference genes
that a maximum one-to-one matching of the pairs covers (:func:`~funsuite_bgc_np.consolidation.mibig_label.one_to_one_matching`),
whole percent as KnownClusterBlast truncates it, over the entry's gene count: the entry's proteins in the pinned content manifest
(``resources/refhits/mibig_5.0rc1_fungi.tsv``, the set ``funsuite setup`` builds and refuses to differ from).

**The floor on matched genes** (T523, board decision 61, the user's answer of 2026-10-29 on T480, option B). An entry is kept as a row
only when the maximum one-to-one matching pairs at least ``mibig_entry_min_matched_genes`` (2) genes of the BGC with genes of the
entry; the others are left out and counted (:func:`entry_rows_with_left_out`, the summary's ``floor``). A row of one matched gene can
never be eligible (T479: a reference of at least 3 genes with at least half of them matched is at least 2 genes), so the floor changes
no label and no chosen analogue (nor its alternatives); it removes the rows that were one hit to an entry of any size (1,588 of the
1,980 Af293 gave). The user's decision was to drop the rows and **count** them, not to change what a BGC's analogue says: the entries
left out are still hits the search judged, so the analogue counts them per BGC (``MibigAnalogue.judged_below_floor``, read from the
summary's ``floor`` by :func:`below_floor_by_bgc`) and a BGC whose only entries were below the floor keeps ``known_cluster``
``weak_similarity`` (``null`` would read as "not assessed" although the search ran).

**Eligibility.** T479's rule with T479's numbers (``consolidation.mibig_label.label_decision``): a reference of at least
``mibig_label_min_ref_genes`` genes, a core gene of the BGC among the paired genes, the paired genes at least
``mibig_label_min_query_coverage`` of the BGC's genes, and a one-to-one similarity of at least ``mibig_label_min_similarity_one_to_one``,
``borderline`` exactly at it. **The query-coverage denominator** is the BGC's genes (the envelope, as T479 reads it for
KnownClusterBlast hits), through the one constant ``mibig_entry_query_coverage_basis``; ``core`` makes it the genes of the BGC's core
extent (T443 part b) and leaves the one-to-one similarity as it is. Which one is the principal investigator's (card T503). The
RiPP adaptation of T479 reads the entry's biosynthetic classes (T510): MIBiG's ``biosynthesis.classes[].class`` of the curated MIBiG
table that ``funsuite setup --tools curated_bgc`` installs (``EntryGenes.classes``; the refhits reference table and its content manifest record none), so a
``ribosomal`` entry whose precursor no gene of the BGC paired is judged without the core-gene check and carries ``ripp_core_rule_exempt``, as a
KnownClusterBlast hit of a RiPP does. Each row records the classes it was judged under (``entry_class``, a list as MIBiG writes it; ``null``: the table
records none for the entry, and nothing is inferred). Six of the 452 fungal entries are ``ribosomal``.

**Rows.** One ``mibig_entry_similarity`` BGC row per (BGC, entry) with at least ``mibig_entry_min_matched_genes`` matched genes, hinted E4 like ``mibig_hit``: similarity,
never an identification or a novelty claim. The pairs are DIAMOND's (``upstream:diamond@<version>``); the grouping, the matching
and the label are FunSuite rules.

**The analogue** (``funsuite-heuristic:mibig-analogue``, :func:`choose_analogue`): among the eligible ``mibig_hit`` rows
(KnownClusterBlast on the installed MIBiG release, 5.0rc1 since T536, 4.0 before and for antiSMASH's own data, all taxa: the rank-1 hit of each tool prediction and the BGC's top hit), the eligible
``mibig_entry_similarity`` rows (MIBiG 5.0rc1, fungi) and, since T598, the eligible ``funbgcs_entry_similarity`` rows (FunBGCs, made by
:mod:`~funsuite_bgc_np.bgc_annotate.funbgcs_entry_similarity` with the same pure functions of this module), the highest one-to-one similarity, then the larger reference, then
KnownClusterBlast (a final release), then the MIBiG 5.0rc1 entries (a pre-release), then FunBGCs, then the accession. It records its source and release; the field keeps its
name, ``mibig_analogue``, and a FunBGCs analogue says ``funbgcs_entry`` as its source.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .. import __version__ as FUNSUITE_VERSION
from .. import refhits_db as refdb
from .. import taxon_relation as taxrel
from ..annotation_contract import vocabulary
from ..consolidation.curated_synteny import COLLINEARITY_METHOD, PAIR_SCHEMA, POSITION_KCB_DATA, POSITION_MIBIG_PROTEIN_ORDER, collinearity
from ..consolidation.mibig_label import (
    BORDERLINE,
    ELIGIBILITY_METHOD,
    KNOWN_CLUSTER_CURATED,
    KNOWN_CLUSTER_WEAK,
    LabelRule,
    kcb_metrics,
    known_cluster_status,
    label_allows,
    label_decision,
    one_to_one_matching,
)
from ..consolidation.models import (
    MIBIG_ANALOGUE_SOURCES,
    AnnotationEvidence,
    CuratedSyntenyPair,
    MibigAnalogue,
    MibigAnalogueHit,
    heuristic_method,
)
from ..curated_bgc import read_mibig_entry_index
from ..defaults import TOOL_DEFAULTS
from .annotator import BgcInput, ProteinInput

ANNOTATOR = "reference_homology"
FEATURE_TYPE = "mibig_entry_similarity"
KCB_FEATURE_TYPE = "mibig_hit"
#: The BGC row of the FunBGCs side (T598, :mod:`~funsuite_bgc_np.bgc_annotate.funbgcs_entry_similarity`), a candidate of the analogue like the two above.
FUNBGCS_FEATURE_TYPE = "funbgcs_entry_similarity"
REF_HIT = "ref_hit"
#: The reference database of the ``ref_hit`` rows this reads (:data:`refdb.MIBIG`'s ``key``).
REFERENCE_DB = refdb.MIBIG.key
ENTRY_METHOD = heuristic_method("mibig-entry-coverage")
ANALOGUE_METHOD = heuristic_method("mibig-analogue")
#: ``score_kind`` of a row: the one-to-one similarity as a whole percent.
SCORE_KIND = "mibig_entry_one_to_one_percent"
#: The coverage bases (``mibig_entry_query_coverage_basis``) and what they mean.
COVERAGE_BASES = {
    "envelope": "the genes of the BGC (the consolidated BGC's whole gene list, the union of the BGC Mining tools' spans)",
    "core": "the genes of the BGC's core extent (T443 part b); a BGC whose report records no core, or an empty one, cannot be judged",
}
LEVEL_HINT = "E4"
NON_INDEPENDENT_REASON = (
    "the taxon relation of the entry's organism to the genome (T437, decision 56): a row is non_independent when the entry is of the same strain or "
    "species as the genome (R0, R1, R2: BGC0003307 is Af293's own gliotoxin cluster), null when the relation is not assessed (the genome records no "
    "taxon, or the entry's taxon does not resolve)"
)
ENTRY_CLASS_RULE = (
    "the entry's biosynthetic classes (biosynthesis.classes[].class) are those of the curated MIBiG table (funsuite setup --tools curated_bgc, T596), as MIBiG writes "
    "them; T479's RiPP adaptation (a ribosomal entry whose precursor no gene of the BGC paired is judged without the core-gene check and flagged "
    "ripp_core_rule_exempt) applies to an entry with a ribosomal class (card T510); an entry the table records no class for is judged without it"
)
#: How a source is named in a sentence.
SOURCE_WORDS = {
    "knownclusterblast": "KnownClusterBlast (the MIBiG release of antiSMASH's KnownClusterBlast data, all taxa)",
    "reference_homology": "reference_homology (MIBiG 5.0rc1, fungal entries)",
    "funbgcs_entry": "reference_homology (FunBGCs, the entries of the curated FunBGCs table)",
}
#: Ties between sources are broken in this order: KnownClusterBlast's release is final, the 5.0rc1 one is a pre-release, FunBGCs is a pinned snapshot.
SOURCE_ORDER = {name: index for index, name in enumerate(MIBIG_ANALOGUE_SOURCES)}
ANALOGUE_RULE = (
    "Among the eligible mibig_hit rows (KnownClusterBlast, MIBiG 4.0 or 5.0rc1 as recorded on each hit, all taxa), mibig_entry_similarity rows (reference_homology, "
    "MIBiG 5.0rc1, fungal entries) and funbgcs_entry_similarity rows (reference_homology, FunBGCs, T598) of the BGC: the highest one-to-one similarity, then the larger reference, then KnownClusterBlast "
    "(a final release) before the MIBiG 5.0rc1 entries (a pre-release) before the FunBGCs entries, then the accession. A hit is eligible under T479's rule "
    "(consolidation.mibig_label). Entries judged and left out below the floor on matched genes (mibig_entry_min_matched_genes, funbgcs_entry_min_matched_genes) are counted in judged_below_floor "
    "and count as hits judged for known_cluster; none of them could be eligible. Similarity, never an identification or a novelty claim."
)


# ---------------------------------------------------------------------------------------------------------------------
# The rule
# ---------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class EntryRule:
    """The numbers of this card (``TOOL_DEFAULTS["bgc_annotate"]``, ``mibig_entry_*``) and T479's label rule they are judged by."""

    min_identity: float
    min_query_coverage: float
    coverage_basis: str
    label: LabelRule
    #: ``mibig_entry_min_matched_genes``: the genes of the BGC the one-to-one matching must pair for an entry to be a row.
    min_matched_genes: int

    @classmethod
    def from_defaults(cls) -> EntryRule:
        section = TOOL_DEFAULTS["bgc_annotate"]
        basis = str(section["mibig_entry_query_coverage_basis"])
        if basis not in COVERAGE_BASES:
            raise ValueError(
                f"TOOL_DEFAULTS['bgc_annotate']['mibig_entry_query_coverage_basis'] is {basis!r}: one of {', '.join(COVERAGE_BASES)}"
            )
        minimum = section["mibig_entry_min_matched_genes"]
        if isinstance(minimum, bool) or not isinstance(minimum, int) or minimum < 1:
            raise ValueError(f"TOOL_DEFAULTS['bgc_annotate']['mibig_entry_min_matched_genes'] is {minimum!r}: a whole number of at least 1")
        return cls(
            min_identity=float(section["mibig_entry_min_identity"]),
            min_query_coverage=float(section["mibig_entry_min_query_coverage"]),
            coverage_basis=basis,
            label=LabelRule.from_defaults(),
            min_matched_genes=minimum,
        )

    def as_record(self) -> dict[str, Any]:
        """The rule as the annotator's summary records it."""
        return {
            "method": ENTRY_METHOD,
            "eligibility_method": ELIGIBILITY_METHOD,
            "mibig_entry_min_identity": self.min_identity,
            "mibig_entry_min_query_coverage": self.min_query_coverage,
            "mibig_entry_min_matched_genes": self.min_matched_genes,
            "mibig_entry_query_coverage_basis": self.coverage_basis,
            "query_coverage_basis_means": COVERAGE_BASES[self.coverage_basis],
            "label_rule": self.label.as_record(),
        }


def search_limits() -> dict[str, Any]:
    """What the DIAMOND search of ``reference_homology`` already enforces, read from its options: the query and subject coverage
    floors (percent) and the number of targets kept per query and database."""
    options = list(refdb.SEARCH_OPTIONS)

    def value(flag: str) -> float:
        return float(options[options.index(flag) + 1])

    return {
        "query_cover_percent": value("--query-cover"),
        "subject_cover_percent": value("--subject-cover"),
        "max_target_seqs": int(value("--max-target-seqs")),
        "max_hsps": int(value("--max-hsps")),
        "evalue": value("--evalue"),
    }


def reference_gene_counts() -> dict[str, int]:
    """The reference genes of each fungal MIBiG 5.0rc1 entry: its proteins in the content manifest ``funsuite setup`` pins (the
    database it builds is refused when it differs from it)."""
    return {row["entry"]: int(row["protein_count"]) for row in refdb.read_content_manifest(refdb.mibig_content_path())}


@dataclass(frozen=True)
class EntryGenes:
    """The genes of one MIBiG 5.0rc1 entry as the curated MIBiG table lists them (T615): ``order`` the 1-based place of each reference id (``<accession>:<protein id>``) in the
    entry's ``proteins`` (the order of the pinned ``refhits`` MIBiG database, which is MIBiG's own FASTA order or the NCBI record's CDS order), ``curated`` the entry's curated
    gene annotations by protein id, ``(symbol, product)``. Where the table has the entry's positions (T625) ``order`` is the place by start and a pair has a place
    (``position_basis`` ``kcb_data``); otherwise it is the order of the database and the pair has an order and no place."""

    order: Mapping[str, int]
    curated: Mapping[str, tuple[str | None, str | None]]
    #: Each reference id's place in the entry's cluster, ``(start, end, strand)`` (T625: the pinned positions column; empty for an entry or a table without it, whose pairs keep the order).
    positions: Mapping[str, tuple[int, int, int]] = field(default_factory=dict)
    #: The entry's biosynthetic classes as MIBiG writes them (``biosynthesis.classes[].class``: ``PKS``, ``NRPS``, ``terpene``, ``ribosomal`` ...; T510); ``()``: the table records none.
    classes: tuple[str, ...] = ()


def entry_genes_from_index(index: Mapping[str, Mapping[str, Any]]) -> dict[str, EntryGenes]:
    """:class:`EntryGenes` of every entry of a curated MIBiG table that holds proteins (the ``mibig_entries.jsonl`` objects by accession)."""
    out: dict[str, EntryGenes] = {}
    for accession, record in index.items():
        proteins = [str(p) for p in record.get("proteins") or []]
        if not proteins:
            continue
        curated = {
            str(a["id"]): (a.get("name") or None, a.get("product") or None) for a in record.get("gene_annotations") or [] if isinstance(a, Mapping) and a.get("id")
        }
        placed = {
            str(p["id"]): (int(p["start"]), int(p["end"]), int(p["strand"]))
            for p in record.get("protein_positions") or []
            if isinstance(p, Mapping) and p.get("id") and record.get("position_basis") == POSITION_KCB_DATA
        }
        classes = entry_classes(record)
        if placed and set(placed) >= set(proteins):
            ranks = {str(p["id"]): int(p["order"]) for p in record["protein_positions"]}
            out[str(accession)] = EntryGenes(ranks, curated, placed, classes)
        else:
            out[str(accession)] = EntryGenes({protein: place for place, protein in enumerate(proteins, start=1)}, curated, classes=classes)
    return out


def entry_classes(record: Mapping[str, Any]) -> tuple[str, ...]:
    """The biosynthetic classes of one curated MIBiG entry (``biosynthesis.classes[].class``), as written, each once, in the entry's order; ``()``: none recorded."""
    found = [str(c["class"]) for c in (record.get("biosynthesis") or {}).get("classes") or [] if isinstance(c, Mapping) and c.get("class")]
    return tuple(dict.fromkeys(found))


def load_entry_genes(root: Any = None) -> dict[str, EntryGenes]:
    """The entry genes of the curated MIBiG table ``funsuite setup --tools curated_bgc`` installs (a missing table is ``CuratedBgcNotInstalled``, which names the setup command;
    nothing is built or downloaded here). ``reference_homology`` already requires that table for the FunBGCs rows."""
    return entry_genes_from_index(read_mibig_entry_index(root))


# ---------------------------------------------------------------------------------------------------------------------
# Pairs and rows
# ---------------------------------------------------------------------------------------------------------------------


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def entry_pairs(
    bgc_tags: Sequence[str],
    tag_to_key: Mapping[str, str],
    rows_by_key: Mapping[str, Sequence[Mapping[str, Any]]],
    rule: EntryRule,
) -> dict[str, dict[tuple[str, str], dict[str, Any]]]:
    """The pairs of one BGC by MIBiG entry: ``{entry: {(locus tag, reference id): pair}}``.

    A pair is a ``ref_hit`` row of the ``mibig`` database on a gene of the BGC at identity of at least ``min_identity`` and query
    coverage of at least ``min_query_coverage``. A gene that several rows name for one reference keeps the best bit score (the
    search keeps one hit per target already). The pair carries what the row says of it: identity, both coverages, the bit score, the
    reference's name and the row's method (DIAMOND's) and database release.
    """
    pairs: dict[str, dict[tuple[str, str], dict[str, Any]]] = defaultdict(dict)
    for tag in bgc_tags:
        key = tag_to_key.get(tag)
        for row in rows_by_key.get(key, ()) if key is not None else ():
            if row.get("feature_type") != REF_HIT or row.get("db_name") != REFERENCE_DB:
                continue
            q = row.get("qualifiers") or {}
            entry = q.get("mibig_accession")
            reference = q.get("reference_id") or str(row.get("feature_id") or "").partition(":")[2]
            identity, coverage = _number(row.get("identity")), _number(row.get("q_coverage"))
            if not entry or not reference or identity is None or coverage is None:
                continue
            if identity < rule.min_identity or coverage < rule.min_query_coverage:
                continue
            pair = {
                "locus_tag": tag,
                "reference": str(reference),
                "reference_name": q.get("name"),
                "identity": identity,
                "q_coverage": coverage,
                "t_coverage": _number(row.get("t_coverage")),
                "bitscore": _number(row.get("score")),
                "_method": row.get("method"),
                "_db_version": row.get("db_version"),
                "_taxon": {"relation": q.get("taxon_relation"), "non_independent": q.get("non_independent"), "taxid": q.get("ref_taxid")},
                "_entry": {
                    "compounds": (q.get("source_details") or {}).get("compounds") or [],
                    "organism": q.get("organism"),
                    "taxon_id": q.get("taxon_id"),
                    "entry_version": (q.get("source_details") or {}).get("mibig_entry_version"),
                },
            }
            kept = pairs[str(entry)].get((tag, str(reference)))
            if kept is None or (pair["bitscore"] or 0.0) > (kept["bitscore"] or 0.0):
                pairs[str(entry)][(tag, str(reference))] = pair
    return pairs


def percent(value: Any) -> float | None:
    """A fraction of the ``ref_hit`` row (identity, coverage: 0 to 1) as the percent the pair schema records (0 to 100, two decimals)."""
    number = _number(value)
    return None if number is None else round(100 * number, 2)


def pair_record(bgc: BgcInput, tag: str, pair: Mapping[str, Any], genes: EntryGenes | None) -> dict[str, Any]:
    """One matched pair of a row, in the one pair schema (:class:`~funsuite_bgc_np.consolidation.models.CuratedSyntenyPair`, ``funsuite-curated-synteny-pair/1``): the BGC's gene
    with its place in the BGC and its coordinates, the entry's gene with its place in the entry: where the curated MIBiG table has the entry's positions (T625) its
    ``target_start`` / ``target_end`` / ``target_strand`` and ``position_basis`` ``kcb_data``, ``target_order`` the place by start; else only its **order** in the entry
    (``position_basis`` ``mibig_protein_order``, the three place fields ``null``). DIAMOND's numbers for the pair, identity and both coverages as percents.

    ``target_locus`` is the reference's protein id (``BAD97694.1``), ``target_id`` the whole reference id (``BGC0000003:BAD97694.1``, the id ``ref_hit`` rows and the label rule
    use), ``target_gene`` the curated symbol, else the name the reference gives, ``target_name`` the curated product. An entry the curated table does not list (``genes`` ``None``)
    has no order, so its pair has no place and no basis."""
    coordinates = bgc.gene_coordinates.get(tag)
    reference = str(pair["reference"])
    order = genes.order.get(reference) if genes is not None else None
    place = genes.positions.get(reference) if genes is not None else None
    symbol, product = (genes.curated.get(reference.partition(":")[2], (None, None)) if genes is not None else (None, None))
    record = CuratedSyntenyPair(
        source_locus=tag,
        target_locus=reference.partition(":")[2] or reference,
        target_name=product,
        identity=percent(pair["identity"]),
        position_basis=(POSITION_KCB_DATA if place else POSITION_MIBIG_PROTEIN_ORDER) if order is not None else None,
        target_order=order,
        target_start=place[0] if place else None,
        target_end=place[1] if place else None,
        target_strand=place[2] if place else None,
        target_gene=symbol or pair["reference_name"] or None,
        target_id=reference,
        query_index=bgc.locus_tags.index(tag) + 1 if tag in bgc.locus_tags else None,
        query_start=coordinates[0] if coordinates else None,
        query_end=coordinates[1] if coordinates else None,
        query_strand=coordinates[2] if coordinates else None,
        q_coverage=percent(pair["q_coverage"]),
        t_coverage=percent(pair["t_coverage"]),
        bitscore=pair["bitscore"],
    )
    return record.model_dump()


def match_collinearity(bgc: BgcInput, pairs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The collinearity (T599, ``funsuite-heuristic:curated-collinearity``) of one row's pairs against the BGC's genes in the BGC's order: the one function both curated sources
    (MIBiG 5.0rc1 entries and FunBGCs entries) use."""
    query_genes = [(tag, (bgc.gene_coordinates.get(tag) or (None, None, None))[2]) for tag in bgc.locus_tags]
    return collinearity(pairs, query_genes)


def judge_entry(
    entry: str,
    pairs: Mapping[tuple[str, str], Mapping[str, Any]],
    *,
    reference_genes: int | None,
    bgc: BgcInput,
    rule: EntryRule,
    entry_class: Sequence[str] = (),
) -> tuple[dict[str, Any], dict[str, Any], list[tuple[str, str]]]:
    """``(metrics, decision, matched pairs)`` of one entry for one BGC: T479's metrics and label over the entry's pairs (the MIBiG side's and, with
    ``EntryRule``'s numbers of the FunBGCs side, :mod:`~funsuite_bgc_np.bgc_annotate.funbgcs_entry_similarity`'s: one function, so the two sources are judged alike).

    The pairs of the entry are the hit's recorded gene pairs; the BGC's genes and core genes are the scope's. With the ``core``
    basis the query-coverage floor reads the genes of the core extent (``query_genes_in_bgc`` is then their number and
    ``query_genes_hit`` the paired genes among them) and the one-to-one similarity is the one of every pair. ``entry_class`` (T510) is the entry's biosynthetic
    classes: a ``ribosomal`` one lets T479's RiPP adaptation waive the core-gene check; ``()`` (the FunBGCs side, which records none, or a table that records none) applies none.
    """
    hit = {
        "synteny_genes": [{"source_locus": tag, "target_locus": reference} for tag, reference in sorted(pairs)],
        "ref_genes_total": reference_genes,
    }
    envelope = set(bgc.locus_tags)
    metrics = kcb_metrics(hit, bgc_genes=envelope, core_genes=set(bgc.core_locus_tags))
    detail = None
    if rule.coverage_basis == "core":
        core = bgc.core_extent_locus_tags
        paired = {tag for tag, _ in pairs}
        if core is None:
            metrics.update(query_genes_hit=len(paired), query_genes_in_bgc=None, query_gene_coverage=None)
            detail = "not recorded: the consolidated report records no core extent for this BGC (basis core)"
        else:
            in_core = set(core)
            metrics.update(
                query_genes_hit=len(paired & in_core),
                query_genes_in_bgc=len(in_core) or None,
                query_gene_coverage=round(len(paired & in_core) / len(in_core), 4) if in_core else None,
            )
            if not in_core:
                detail = "not recorded: the BGC's core extent is empty (basis core); an empty core is never the envelope"
    decision = label_decision(metrics, list(entry_class) or None, rule.label)
    if detail is not None and decision.get("label_eligible") is None:
        decision["label_detail"] = detail
    return metrics, decision, one_to_one_matching(pairs)


def entry_relation(taxa: Sequence[Mapping[str, Any]]) -> tuple[str | None, bool | None]:
    """The relation of one entry's organism to the genome and whether it is non-independent (T437), from the relations of its matched pairs'
    ``ref_hit`` rows (every protein of an entry has the entry's taxon; the own-record tier depends on the pair's identity, so the most specific
    relation of the pairs is the entry's). ``(None, None)``: no pair's relation was assessed."""
    found = [str(t["relation"]) for t in taxa if t.get("relation") in taxrel.RELATIONS]
    if not found:
        return None, None
    return min(found, key=taxrel.RELATIONS.index), any(t.get("non_independent") is True for t in taxa)


def _entry_label(entry: str, info: Mapping[str, Any]) -> str:
    compounds = [str(c) for c in info.get("compounds") or [] if c]
    name = "; ".join(compounds) if compounds else entry
    organism = info.get("organism")
    return f"{name} ({organism})" if organism else name


def entry_rows(
    bgc: BgcInput,
    tag_to_key: Mapping[str, str],
    rows_by_key: Mapping[str, Sequence[Mapping[str, Any]]],
    counts: Mapping[str, int],
    rule: EntryRule,
    entry_genes: Mapping[str, EntryGenes] | None = None,
) -> list[dict[str, Any]]:
    """The ``mibig_entry_similarity`` rows of one BGC (the fields of ``annotator.ROW_FIELDS``), best first: one-to-one similarity
    (descending), then the larger reference, then the accession; ``rank`` is the place in that order. An entry whose one-to-one
    matching pairs fewer than ``min_matched_genes`` genes of the BGC is no row (:func:`entry_rows_with_left_out` says which)."""
    return entry_rows_with_left_out(bgc, tag_to_key, rows_by_key, counts, rule, entry_genes)[0]


def entry_rows_with_left_out(
    bgc: BgcInput,
    tag_to_key: Mapping[str, str],
    rows_by_key: Mapping[str, Sequence[Mapping[str, Any]]],
    counts: Mapping[str, int],
    rule: EntryRule,
    entry_genes: Mapping[str, EntryGenes] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """``(rows, left out)`` of one BGC: the rows of :func:`entry_rows` and, for each entry the floor ``min_matched_genes`` left out
    (T523), ``{"entry", "matched_genes", "ref_genes_total"}``, by accession."""
    by_entry = entry_pairs(bgc.locus_tags, tag_to_key, rows_by_key, rule)
    evidence_class = next(e.evidence_class for e in vocabulary().feature_types[FEATURE_TYPE].emitters if e.annotator == ANNOTATOR)
    judged: list[tuple[Any, ...]] = []
    left_out: list[dict[str, Any]] = []
    for entry, pairs in by_entry.items():
        entry_table = entry_genes.get(entry) if entry_genes is not None else None
        metrics, decision, matched = judge_entry(entry, pairs, reference_genes=counts.get(entry), bgc=bgc, rule=rule, entry_class=entry_table.classes if entry_table is not None else ())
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
    rows: list[dict[str, Any]] = []
    for rank, (entry, pairs, metrics, decision, matched) in enumerate(judged, start=1):
        first = next(iter(pairs.values()))
        info = first["_entry"]
        matched_set = set(matched)
        genes = entry_genes.get(entry) if entry_genes is not None else None
        entry_pairs_made = sorted(
            (pair_record(bgc, tag, pair, genes) for (tag, reference), pair in pairs.items() if (tag, reference) in matched_set),
            key=lambda record: (record["query_index"] or 10**9, record["target_order"] or 10**9, record["target_id"] or ""),
        )
        relation, non_independent = entry_relation([pair["_taxon"] for key_, pair in pairs.items() if key_ in matched_set])
        detail = decision.pop("label_detail", None)
        eligible = decision["label_eligible"]
        qualifiers: dict[str, Any] = {
            "mibig_accession": entry,
            "mibig_release": first["_db_version"],
            "mibig_release_status": "pre-release" if "pre-release" in str(first["_db_version"]) else "final",
            "mibig_entry_version": info["entry_version"],
            "compounds": info["compounds"],
            "entry_organism": info["organism"],
            "entry_taxon_id": info["taxon_id"],
            "entry_class": (list(genes.classes) or None) if genes is not None else None,
            "rank": rank,
            **{key: metrics[key] for key in ("ref_genes_total", "ref_genes_hit", "ref_genes_matched", "similarity_one_to_one", "overcount")},
            **{key: metrics[key] for key in ("query_genes_hit", "query_genes_in_bgc", "query_gene_coverage", "core_gene_hit")},
            "query_coverage_basis": rule.coverage_basis,
            "core_genes_paired": sorted({tag for tag, _ in pairs} & set(bgc.core_locus_tags)),
            **decision,
            "known_cluster": known_cluster_status(eligible),
            "pairs_considered": len(pairs),
            "pairs_schema": PAIR_SCHEMA,
            "pairs": entry_pairs_made,
            "collinearity": match_collinearity(bgc, entry_pairs_made),
            "entry_position_basis": (POSITION_KCB_DATA if genes.positions else POSITION_MIBIG_PROTEIN_ORDER) if genes is not None else None,
            "pairs_method": first["_method"],
            "taxon_relation": relation,
            "taxon_relation_name": taxrel.RELATION_NAMES[relation] if relation else None,
            "entry_taxid": first["_taxon"]["taxid"],
            "non_independent": non_independent,
            "derived_by": {
                "pairs": first["_method"],
                "collinearity": COLLINEARITY_METHOD,
                "coverage": ENTRY_METHOD,
                "one_to_one": "funsuite-heuristic:mibig-one-to-one",
                "eligibility": ELIGIBILITY_METHOD,
                "entry_gene_order": "curated MIBiG table of funsuite setup --tools curated_bgc (T596; positions of the genes, T625: KnownClusterBlast 5.0 build)" if genes is not None and genes.positions else "curated MIBiG table of funsuite setup --tools curated_bgc (T596)",
            },
        }
        if detail:
            qualifiers["label_detail"] = detail
        similarity = metrics["similarity_one_to_one"]
        rows.append(
            {
                "tool": "funsuite",
                "tool_version": FUNSUITE_VERSION,
                "method": ENTRY_METHOD,
                "db_name": REFERENCE_DB,
                "db_version": first["_db_version"],
                "feature_type": FEATURE_TYPE,
                "feature_id": f"{REFERENCE_DB}:{entry}",
                "feature_label": _entry_label(entry, info),
                "score": float(similarity) if similarity is not None else None,
                "score_kind": SCORE_KIND if similarity is not None else None,
                "evidence_class": evidence_class,
                "level_hint": LEVEL_HINT,
                "qualifiers": qualifiers,
            }
        )
    return rows, left_out


def derive_rows(
    bgcs: Sequence[BgcInput],
    proteins: Mapping[str, ProteinInput],
    rows_by_key: Mapping[str, Sequence[Mapping[str, Any]]],
    counts: Mapping[str, int],
    rule: EntryRule,
    entry_genes: Mapping[str, EntryGenes] | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """The rows of every BGC by ``bgc_id`` (``[]``: searched, no row) and the summary of what they found and of what the floor on
    matched genes (``min_matched_genes``, T523) left out."""
    tag_to_key = {tag: key for key, protein in proteins.items() for tag in protein.locus_tags}
    out: dict[str, list[dict[str, Any]]] = {}
    status = {"true": 0, "borderline": 0, "false": 0, "not_assessable": 0}
    entries: set[str] = set()
    entries_left_out: set[str] = set()
    left_out_by_bgc: dict[str, int] = {}
    unknown_size: set[str] = set()
    independence = {"non_independent": 0, "independent": 0, "not_assessed": 0}  # T437: rows by whether the entry is of the genome's strain or species
    classes = {"with_class": 0, "without_class": 0, "ripp_core_rule_exempt": 0}  # T510: rows by whether the curated table records the entry's classes, and the RiPP adaptation
    for bgc in bgcs:
        rows, left_out = entry_rows_with_left_out(bgc, tag_to_key, rows_by_key, counts, rule, entry_genes)
        out[bgc.bgc_id] = rows
        if left_out:
            left_out_by_bgc[bgc.bgc_id] = len(left_out)
            entries_left_out.update(item["entry"] for item in left_out)
        for row in rows:
            q = row["qualifiers"]
            entries.add(q["mibig_accession"])
            label = q["label_eligible"]
            status["borderline" if label == BORDERLINE else "true" if label is True else "false" if label is False else "not_assessable"] += 1
            if q["ref_genes_total"] is None:
                unknown_size.add(q["mibig_accession"])
            flag = q["non_independent"]
            independence["not_assessed" if flag is None else "non_independent" if flag else "independent"] += 1
            classes["without_class" if q["entry_class"] is None else "with_class"] += 1
            classes["ripp_core_rule_exempt"] += "ripp_core_rule_exempt" in q["label_flags"]
    summary = {
        "method": ENTRY_METHOD,
        "release": refdb.MIBIG_RELEASE_LABEL,
        "release_status": "pre-release",
        "taxon_scope": refdb.TAXON_SCOPE_RECORD[REFERENCE_DB],
        "rule": rule.as_record(),
        "search_limits": search_limits(),
        "bgcs": len(bgcs),
        "bgcs_with_a_row": sum(1 for rows in out.values() if rows),
        "rows": sum(len(rows) for rows in out.values()),
        "entries_with_a_row": len(entries),
        "entries_with_a_pair": len(entries | entries_left_out),
        "floor": {
            "mibig_entry_min_matched_genes": rule.min_matched_genes,
            "rows_left_out": sum(left_out_by_bgc.values()),
            "rows_before_floor": sum(len(rows) for rows in out.values()) + sum(left_out_by_bgc.values()),
            "entries_left_out": len(entries_left_out - entries),
            "bgcs_with_rows_left_out": len(left_out_by_bgc),
            "rows_left_out_by_bgc": dict(sorted(left_out_by_bgc.items())),
            "note": (
                "A (BGC, entry) pair is a row only when the one-to-one matching pairs at least mibig_entry_min_matched_genes genes of "
                "the BGC with genes of the entry (board decision 61, T523). The entries it leaves out are counted here; a row of one "
                "matched gene could never be eligible under T479's rule, so no analogue depends on them."
            ),
        },
        "rows_by_eligibility": status,
        "entries_without_a_recorded_size": sorted(unknown_size),
        "entry_class": {"rule": ENTRY_CLASS_RULE, "rows": classes},
        "non_independent": {"rule": NON_INDEPENDENT_REASON, "rows_by_independence": independence},
        "note": (
            "A row is a BGC's similarity to one MIBiG 5.0rc1 fungal entry from the ref_hit rows of this run (no new search): "
            "similarity, never an identification or a novelty claim. A pair outside a protein's 25 best MIBiG hits is not seen."
        ),
    }
    return out, summary


# ---------------------------------------------------------------------------------------------------------------------
# The analogue
# ---------------------------------------------------------------------------------------------------------------------


def release_status(release: str) -> str:
    return "pre-release" if "pre-release" in release else "final"


def whole_number(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _candidate(row: AnnotationEvidence) -> tuple[str, MibigAnalogueHit | None] | None:
    """``(source, hit)`` of a BGC-level row that offers a curated reference (a MIBiG entry or, since T598, a FunBGCs entry): ``hit`` is ``None`` when the row's hit
    may not name the BGC (``label_eligible`` ``false``, or not recorded), and the whole result is ``None`` for any other row."""
    q = row.qualifiers
    if row.feature_type == KCB_FEATURE_TYPE:
        source, accession = "knownclusterblast", str(q.get("accession") or row.feature_id.partition(":")[2] or "")
    elif row.feature_type == FEATURE_TYPE:
        source, accession = "reference_homology", str(q.get("mibig_accession") or row.feature_id.partition(":")[2] or "")
    elif row.feature_type == FUNBGCS_FEATURE_TYPE:
        source, accession = "funbgcs_entry", str(q.get("funbgcs_accession") or row.feature_id.partition(":")[2] or "")
    else:
        return None
    if not accession:
        return None
    label = q.get("label_eligible")
    if label_allows({"label_eligible": label}) is not True:
        return source, None
    release = row.db_version or "not recorded"
    return source, MibigAnalogueHit(
        accession=accession,
        name=row.feature_label,
        source=source,
        release=release,
        release_status=release_status(release),
        similarity_one_to_one=whole_number(q.get("similarity_one_to_one")),
        ref_genes_total=whole_number(q.get("ref_genes_total")),
        ref_genes_matched=whole_number(q.get("ref_genes_matched")),
        label_eligible=label,
        taxon_relation=q.get("taxon_relation") if q.get("taxon_relation") in taxrel.RELATIONS else None,
        non_independent=q.get("non_independent") if isinstance(q.get("non_independent"), bool) else None,
        evidence_id=row.evidence_id,
    )


def analogue_order(source: str, hit: MibigAnalogueHit) -> tuple[Any, ...]:
    """The key of the analogue's order, best first."""
    return (-(hit.similarity_one_to_one if hit.similarity_one_to_one is not None else -1), -(hit.ref_genes_total or 0), SOURCE_ORDER[source], hit.accession)


def below_floor_by_bgc(summary: Mapping[str, Any] | None) -> dict[str, int]:
    """The entries each BGC had left out by the floor on matched genes, by ``bgc_id``, from the ``reference_homology`` summary's
    ``mibig_entry_similarity`` record (:func:`derive_rows`' ``floor``). ``{}`` when the record is absent or says nothing was derived
    (benchmark mode, ``reference_homology`` not run): nothing was judged below a floor."""
    floor = (summary or {}).get("floor")
    if not isinstance(floor, Mapping):
        return {}
    by_bgc = floor.get("rows_left_out_by_bgc")
    if not isinstance(by_bgc, Mapping):
        return {}
    return {str(bgc_id): count for bgc_id, count in by_bgc.items() if isinstance(count, int) and not isinstance(count, bool) and count > 0}


def choose_analogue(
    rows: Iterable[AnnotationEvidence], sources_ran: Mapping[str, bool], judged_below_floor: Mapping[str, int] | None = None
) -> MibigAnalogue:
    """A BGC's analogue (see the module's text) from its BGC-level rows, and whether each source ran in this run (a source ``sources_ran`` does not name did not run).

    ``judged_below_floor`` is, for each source, how many entries of this BGC it judged and left out below the floor on matched genes
    (T523; ``None``: not recorded, as in a caller that does not know). They are hits that none could name the BGC, so they change no
    choice, and they count for ``known_cluster``: with only such hits it is ``weak_similarity``, as when they were rows."""
    judged = dict.fromkeys(MIBIG_ANALOGUE_SOURCES, 0)
    eligible_hits: list[tuple[str, MibigAnalogueHit]] = []
    for row in rows:
        found = _candidate(row)
        if found is None:
            continue
        source, hit = found
        judged[source] += 1
        if hit is not None:
            eligible_hits.append((source, hit))
    eligible = dict.fromkeys(MIBIG_ANALOGUE_SOURCES, 0)
    for source, _ in eligible_hits:
        eligible[source] += 1
    ran = {name: bool(sources_ran.get(name)) for name in MIBIG_ANALOGUE_SOURCES}
    below = None if judged_below_floor is None else {name: int(judged_below_floor.get(name, 0)) for name in MIBIG_ANALOGUE_SOURCES}
    eligible_hits.sort(key=lambda item: analogue_order(*item))
    if eligible_hits:
        status, chosen, others = "chosen", eligible_hits[0][1], [hit for _, hit in eligible_hits[1:]]
        known = KNOWN_CLUSTER_CURATED
    elif any(ran.values()):
        status, chosen, others = "none_eligible", None, []
        known = KNOWN_CLUSTER_WEAK if any(judged.values()) or any((below or {}).values()) else None
    else:
        status, chosen, others, known = "not_assessed", None, [], None
    return MibigAnalogue(
        status=status,
        analogue=chosen,
        alternatives=others,
        sources=ran,
        judged=judged,
        judged_below_floor=below,
        eligible=eligible,
        known_cluster=known,
        method=ANALOGUE_METHOD,
        rule=ANALOGUE_RULE,
    )
