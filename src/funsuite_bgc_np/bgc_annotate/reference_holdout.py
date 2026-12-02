"""T441 part (a): the hold-out mode of the characterized-reference databases (``funsuite bgc-annotate --holdout {none,species,genus}``,
``--exclude-reference-taxon <taxid>``; board decision 56, Q8: leave-own-species-out and leave-own-genus-out beside the production numbers).

A genome that is the source organism of many of its own references (Af293 and the *A. fumigatus* proteins of Swiss-Prot Fungi and MIBiG) measures retrieval, not transfer. A hold-out run
leaves out, from the four databases ``reference_homology`` reads (MIBiG, MITE, Swiss-Prot Fungi, FunBGCs), every hit that the genome could have contributed, **when the kept DIAMOND tables are
read into rows** (so the mode is in the annotator's reading key and a change of it runs no search, ``ReferenceHomology.reread``). Nothing is rebuilt, nothing is downloaded and no second
rule is written:

* **the taxon rule** is T437's taxon relation (:mod:`funsuite_bgc_np.taxon_relation`) of the hit's reference to the genome, with T607's exclusion tables
  (:mod:`funsuite_bgc_np.bgc_annotate.curated_holdout`): ``species`` leaves out R0 to R2 (the genome's own record, the same strain, the same species), ``genus`` R0 to R3. A hit whose relation is
  ``not_assessed`` (a reference whose taxon does not resolve) is KEPT, because nothing says it is the genome's own, and counted apart; a genome that records no taxon makes the mode
  impossible and is refused (:class:`HoldoutError`), never run as if nothing were excluded.
* **``--exclude-reference-taxon <taxid>``** (repeatable, any taxon, with or without a mode) leaves out the hits whose reference's lineage contains the taxid (T535 item 1, moved here).
* **the neighbour rule** (a mode other than ``none``): a hit at an identity of at least ``refhits_db.BENCHMARK_NEIGHBOUR_MIN_PIDENT`` (95 %) is left out whatever its organism. It is the neighbour rule
  of the ``<db>_benchmark`` databases (spec §5 rule 5, ``resources/refhits/leakage.tsv``), which drop the gold set's proteins and the references at 95 % or more of them, applied here to
  the genome's own proteins: the query is the held-out protein, and a reference that copies it is its neighbour. ``pident`` is DIAMOND's, over the alignment, as in the benchmark's neighbour search.

**The depth of the search, and what makes a hold-out exact** (``--reference-search-depth``, ``bgc_annotate.reference_search_depth``). Production keeps the 25 best targets per query and database
(:data:`~funsuite_bgc_np.refhits_db.DEFAULT_SEARCH_DEPTH`). A search of a database *without* the genome's own species gives the 25 best targets of what is left, so a hold-out that only removes
hits from a table of 25 sees fewer references than that search would: a reference that ranks 26th with the species in is the 25th once the species is out and is not in the table. A hold-out
therefore asks for a deeper search (a number of at least 25 or ``all``: DIAMOND's ``--max-target-seqs 0``), applies the removals to the deep table and keeps the 25 best hits that stay of each
query and database as its rows (:meth:`HoldoutFilter.apply`): the rows are what a search of the databases without the held-out references returns, and the rows of a deeper table never
outnumber production's. A deeper search is asked for only with a hold-out (a request refuses it otherwise: nothing would change but the size of the kept tables) and is part of the annotator's cache key,
so it is searched in a tree of its own. A table is **full** when it holds as many targets as the depth; a query whose table was full and is left with fewer than 25 hits may have lost a reference
that would now rank: it is counted (``queries_possibly_depleted``) and named (``possibly_depleted``), and the hold-out is exact (``exact``) when none is. At ``all`` no table can be full, so the
hold-out is exact by construction; at the default depth it is the re-read that production's tables allow, with the depleted queries counted. The ranks of the rows are the ranks among the hits that stay.

**KnownClusterBlast's hits (T731 item 4, board decision 83, the user's decision of 2026-11-07: "also removes KnownClusterBlast's MIBiG hits of the excluded relation or taxon before the analogue is
chosen").** ``context_ingest``'s ``mibig_hit`` rows carry the taxon relation of the MIBiG entry they name since T535 (:mod:`~funsuite_bgc_np.bgc_annotate.kcb_entry_taxon`). Under a mode or an excluded taxon the rows of an
excluded relation or taxon are left out **by the same rule** (:meth:`HoldoutFilter.kcb_verdict` is :meth:`HoldoutFilter.taxon_verdict` on the relation and taxid of the entry) before reconciliation chooses
``mibig_analogue`` and before ``curated_match`` reads them, and are counted with the same tally (:meth:`HoldoutFilter.kcb_record`, ``annotator_summaries.context_ingest.mibig_hit_holdout``). A KnownClusterBlast hit
has no per-hit identity, so the neighbour rule does not apply to it, and the hits of the hold-out are the rows ``context_ingest`` made (the BGC's top hit and the rank-1 hit of each tool prediction): a BGC that loses
its row does not gain the hit ranked second, which is not a row (a limit, recorded).

**What it does not hold out** (``not_held_out``): the other annotators' databases (TCDB and MEROPS, which the design does not filter, eggNOG-mapper, PHI-base) and BGC Mining's own KnownClusterBlast hits
(consolidation's ``mibig_top_hit`` and its tool predictions' ``mibig_hits``, made before BGC Annotate runs). **Chemical Structure's analog hit (``structure_routing.analog_hits``) reads ``mibig_top_hit`` and so is not
held out**: BGC Annotate cannot change what BGC Mining recorded. ``curated_match`` follows the mode through :meth:`HoldoutRequest.excluded_relations`, the entry rows derived from the held-out ``ref_hit`` rows and the
held-out KnownClusterBlast rows.

The module is pure but for the taxonomy it is given (:class:`~funsuite_bgc_np.taxonomy.Taxonomy`): it downloads nothing and runs no tool.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .. import refhits_db as refdb
from .. import taxon_relation as taxrel
from ..taxonomy import Taxonomy, as_taxid
from . import curated_holdout as ho

HOLDOUT_METHOD = "funsuite-heuristic:reference-holdout"
HOLDOUT_RULE_VERSION = "2"  # 2 (T731 item 4): the rule also leaves out KnownClusterBlast's mibig_hit rows; the rows of the reference databases are left out as in version 1
#: The key of ``AnnotatorContext.options`` the runner puts a hold-out under (only when one is asked for), for every annotator; ``reference_homology`` and ``curated_match`` read it.
REFERENCE_HOLDOUT_OPTION = "reference_holdout"
NONE, SPECIES, GENUS = "none", "species", "genus"
#: The modes of ``--holdout`` / ``bgc_annotate.holdout``, the default first.
HOLDOUT_MODES: tuple[str, ...] = (NONE, SPECIES, GENUS)
#: The mode of T607's :mod:`~funsuite_bgc_np.bgc_annotate.curated_holdout` that each word is (one rule, one table of excluded relations).
CURATED_MODE: Mapping[str, str] = {NONE: ho.NO_HOLDOUT, SPECIES: "exclude_species", GENUS: "exclude_genus"}
#: The identity (a fraction) from which a hit is a neighbour of the genome's own protein: the benchmark databases' ``BENCHMARK_NEIGHBOUR_MIN_PIDENT`` (percent), not a second number.
NEIGHBOUR_MIN_IDENTITY = refdb.BENCHMARK_NEIGHBOUR_MIN_PIDENT / 100.0
#: The depth of production's search (DIAMOND's ``--max-target-seqs``): the targets kept per query and database, and the most rows a hold-out keeps for one. ``0`` is DIAMOND's "all targets".
DEFAULT_SEARCH_DEPTH = refdb.DEFAULT_SEARCH_DEPTH
ALL_TARGETS = refdb.ALL_TARGETS
#: How many of the possibly depleted (database, query) pairs a record names (the count is always whole).
DEPLETED_LISTED = 50

REASON_RELATION = "taxon_relation"
REASON_TAXON = "excluded_taxon"
REASON_NEIGHBOUR = "neighbour"
REASONS: tuple[str, ...] = (REASON_RELATION, REASON_TAXON, REASON_NEIGHBOUR)

#: The databases a hold-out reads, said in the record: ``reference_homology``'s four (``refhits_db.SOURCES``).
HELD_OUT_DATABASES: tuple[str, ...] = tuple(source.key for source in refdb.SOURCES)
#: The "database" of the KnownClusterBlast rows in a tally (``removed_by_database``): ``context_ingest``'s ``mibig_hit`` rows, held out by the same rule (T731 item 4).
KCB_DATABASE = "knownclusterblast"
NOT_HELD_OUT: tuple[str, ...] = (
    "TCDB and MEROPS (the design does not filter them), eggNOG-mapper and PHI-base (other databases of other annotators)",
    "BGC Mining's own KnownClusterBlast hits of MIBiG (consolidation's mibig_top_hit and the tool predictions' mibig_hits): they are made before BGC Annotate runs and cannot be held out from it, so "
    "Chemical Structure's analog hit (structure_routing.analog_hits), which reads mibig_top_hit, is NOT held out; context_ingest's mibig_hit rows are held out, apart (annotator_summaries.context_ingest.mibig_hit_holdout)",
)
KCB_LIMIT = (
    "context_ingest writes the BGC's top hit and the rank-1 hit of each tool prediction as rows; a BGC whose row is left out does not gain the hit ranked second, which is not a row, so a held-out "
    "KnownClusterBlast result is a lower bound of what a search without the excluded organisms would give (bgcs_left_without_a_row counts the BGCs that lost every row). A KnownClusterBlast hit has no "
    "per-hit identity: the neighbour rule does not apply to it. Chemical Structure's analog hit is read from BGC Mining's mibig_top_hit and is not held out."
)
DEPLETION_NOTE = (
    "the kept DIAMOND tables hold %s per query and database and the rows are the %d best hits that stay once the hold-out is applied; a query whose table was full and is left with fewer than %d hits "
    "may have lost a reference that would now rank, which a re-read cannot add (queries_possibly_depleted counts them, possibly_depleted names them); a deeper search "
    "(--reference-search-depth, up to all) makes the hold-out exact"
)


class HoldoutError(ValueError):
    """A hold-out that cannot be run as asked (an unknown mode or taxid, a genome with no taxon): refused, never run as ``none``."""


def max_targets() -> int:
    """DIAMOND's ``--max-target-seqs`` of production's ``reference_homology`` search: the most hits a query keeps per database, in a production table and in the rows of a hold-out."""
    options = refdb.SEARCH_OPTIONS
    return int(options[options.index("--max-target-seqs") + 1])


def depth_words(depth: int) -> str:
    """A search depth as a sentence says it: ``25 targets`` or ``every target``."""
    return "every target that passes the e-value and coverage floors" if depth == ALL_TARGETS else f"at most {depth} targets"


@dataclass(frozen=True)
class HoldoutRequest:
    """What a run was asked: the mode and the taxa to leave out (sorted, without repeats). The default is production: nothing is left out."""

    mode: str = NONE
    exclude_taxa: tuple[int, ...] = ()
    #: The targets DIAMOND keeps per query and database (``--reference-search-depth``): production's 25, a larger number or ``0`` (``all``). Only a hold-out may search deeper.
    search_depth: int = DEFAULT_SEARCH_DEPTH

    def __post_init__(self) -> None:
        if self.mode not in HOLDOUT_MODES:
            raise HoldoutError(f"hold-out mode {self.mode!r}: one of {', '.join(HOLDOUT_MODES)}")
        taxa: list[int] = []
        for value in self.exclude_taxa:
            try:
                taxid = as_taxid(value)
            except ValueError as exc:
                raise HoldoutError(f"--exclude-reference-taxon {value!r}: {exc}") from exc
            if taxid < 1:
                raise HoldoutError(f"--exclude-reference-taxon {value!r}: a taxid is a positive number")
            taxa.append(taxid)
        object.__setattr__(self, "exclude_taxa", tuple(sorted(set(taxa))))
        try:
            depth = refdb.check_search_depth(self.search_depth)
        except ValueError as exc:
            raise HoldoutError(f"--reference-search-depth {self.search_depth!r}: {exc}") from exc
        object.__setattr__(self, "search_depth", depth)
        if depth != DEFAULT_SEARCH_DEPTH and not self.active:
            raise HoldoutError(
                f"--reference-search-depth {'all' if depth == ALL_TARGETS else depth} belongs to a hold-out: the rows of a search are its {DEFAULT_SEARCH_DEPTH} best hits, so a deeper search "
                "changes nothing unless references are left out of them (--holdout or --exclude-reference-taxon)"
            )

    @property
    def active(self) -> bool:
        return self.mode != NONE or bool(self.exclude_taxa)

    @property
    def deeper(self) -> bool:
        """Whether the search is deeper than production's."""
        return self.search_depth != DEFAULT_SEARCH_DEPTH

    @property
    def needs_genome_taxon(self) -> bool:
        return self.mode != NONE

    @property
    def neighbours_removed(self) -> bool:
        return self.mode != NONE

    @property
    def curated_mode(self) -> str:
        """The mode as T607's table names it (``none``, ``exclude_species``, ``exclude_genus``)."""
        return CURATED_MODE[self.mode]

    @property
    def excluded_relations(self) -> frozenset[str]:
        """The taxon relations the mode leaves out (T437's R0 to R3): what ``curated_match`` takes as its own exclusion."""
        return ho.excluded_relations(self.curated_mode)

    def words(self, taxa: Sequence[Mapping[str, Any]] = ()) -> str:
        """The request in a sentence for a log (``taxa``: the resolved taxa of :meth:`HoldoutFilter.record`, named when given)."""
        parts: list[str] = []
        if self.mode != NONE:
            relations = "-".join(sorted(self.excluded_relations)[:1] + sorted(self.excluded_relations)[-1:])
            parts.append(f"the references of the genome's own {self.mode} (taxon relations {relations})")
        if self.exclude_taxa:
            named = {int(item["taxid"]): item for item in taxa}
            parts.append("the references of taxon " + ", ".join(f"{taxid} ({named[taxid]['name']})" if taxid in named else str(taxid) for taxid in self.exclude_taxa))
        if self.neighbours_removed:
            parts.append(f"every hit at {NEIGHBOUR_MIN_IDENTITY:.0%} identity or more")
        return " and ".join(parts) if parts else "nothing"

    def asked(self) -> dict[str, Any]:
        """What the report's ``metadata.reference_holdout`` and a job's parameters record: the words of the options, and for a hold-out the depth of the search it reads (``0`` is every target).
        Production, which has no hold-out and so no depth to choose, records the mode and the taxa alone, as it always did."""
        return {"mode": self.mode, "exclude_reference_taxon": list(self.exclude_taxa), **({"search_depth": self.search_depth} if self.active else {})}

    def reading_record(self) -> dict[str, Any] | None:
        """The hold-out as the annotator's reading key holds it (:func:`~funsuite_bgc_np.bgc_annotate.refhits.reading_parameters`); ``None`` for production, which leaves the key as it was."""
        if not self.active:
            return None
        # the depth is not here: it decides what DIAMOND searches (the annotator's cache key), never how the kept tables are read
        return {
            "mode": self.mode,
            "exclude_reference_taxon": list(self.exclude_taxa),
            "excluded_taxon_relations": sorted(self.excluded_relations),
            "neighbour_min_identity": NEIGHBOUR_MIN_IDENTITY if self.neighbours_removed else None,
            "rule_version": HOLDOUT_RULE_VERSION,
            "method": HOLDOUT_METHOD,
        }


def production_record() -> dict[str, Any]:
    """The hold-out of a run that asked for none (a web job's, decision 21: no threshold and no hold-out)."""
    return HoldoutRequest().asked()


@dataclass
class HoldoutTally:
    """What a hold-out removed, counted over hits (not rows): by reason and database, the hits kept for want of a taxon, and the queries it may have depleted."""

    hits_read: int = 0
    removed: dict[str, int] = field(default_factory=lambda: {reason: 0 for reason in REASONS})
    removed_by_database: dict[str, int] = field(default_factory=dict)
    kept_taxon_not_assessed: int = 0
    queries_with_removed_hit: set[str] = field(default_factory=set)
    queries_possibly_depleted: set[str] = field(default_factory=set)
    #: One entry per (database, query) whose table was full and is left with fewer than the rows' limit: ``database``, ``query``, ``hits_in_table``, ``hits_removed``, ``hits_left``.
    depleted: list[dict[str, Any]] = field(default_factory=list)
    #: The hits that stay but are beyond the best ``max_targets()`` of their query and database (a deeper table only): kept in the tables, never made rows.
    hits_beyond_rows_limit: int = 0
    chunks_without_tables: int = 0

    @property
    def hits_removed(self) -> int:
        return sum(self.removed.values())

    def note(self, database: str, query: str, reason: str | None, unassessed: bool) -> None:
        """Count one hit read: ``reason`` is why it was left out (``None``: it stays), ``unassessed`` that it stays for want of a taxon."""
        self.hits_read += 1
        self.kept_taxon_not_assessed += 1 if unassessed else 0
        if reason is not None:
            self.removed[reason] = self.removed.get(reason, 0) + 1
            self.removed_by_database[database] = self.removed_by_database.get(database, 0) + 1
            self.queries_with_removed_hit.add(query)

    def record(self) -> dict[str, Any]:
        ordered = sorted(self.depleted, key=lambda item: (item["hits_left"], item["database"], item["query"]))
        return {
            "hits_read": self.hits_read,
            "hits_removed": self.hits_removed,
            "hits_removed_by_reason": {reason: self.removed.get(reason, 0) for reason in REASONS},
            "hits_removed_by_database": {key: self.removed_by_database[key] for key in sorted(self.removed_by_database)},
            "hits_kept_taxon_not_assessed": self.kept_taxon_not_assessed,
            "hits_beyond_rows_limit": self.hits_beyond_rows_limit,
            "queries_with_a_removed_hit": len(self.queries_with_removed_hit),
            "queries_possibly_depleted": len(self.queries_possibly_depleted),
            "possibly_depleted": ordered[:DEPLETED_LISTED],
            "possibly_depleted_listed": min(len(ordered), DEPLETED_LISTED),
            "possibly_depleted_pairs": len(ordered),
            "exact": not self.queries_possibly_depleted,
            "chunks_without_tables": self.chunks_without_tables,
        }


class HoldoutFilter:
    """The verdict on each DIAMOND hit under one request, over the genome's taxon (T437's :class:`~funsuite_bgc_np.taxon_relation.RelationContext`) and the pinned taxonomy.

    Construction refuses what would make the mode a silent no-op: a taxid the pinned taxonomy does not know, and (for ``species`` and ``genus``) a genome whose taxon did not resolve."""

    def __init__(self, request: HoldoutRequest, relations: taxrel.RelationContext, taxonomy: Taxonomy) -> None:
        self.request = request
        self.relations = relations
        self.taxonomy = taxonomy
        genome = relations.sample
        if request.needs_genome_taxon and not genome.resolved:
            raise HoldoutError(
                f"--holdout {request.mode} needs the genome's NCBI taxon to tell which references are its own, and it did not resolve: {genome.reason}. "
                "Record it in the sample sheet, the GenBank /db_xref taxon or --tax-id."
            )
        self._excluded: list[dict[str, Any]] = []
        for asked in request.exclude_taxa:
            lineage = taxonomy.lineage(asked)
            if not lineage.found or lineage.taxid is None:
                raise HoldoutError(f"--exclude-reference-taxon {asked}: taxid {asked} is {lineage.status} in the pinned NCBI taxonomy")
            node = lineage.taxon
            self._excluded.append({"asked": asked, "taxid": lineage.taxid, "name": node.name if node else None, "rank": node.rank if node else None})
        self._excluded_ids = frozenset(item["taxid"] for item in self._excluded)

    def _in_excluded_taxon(self, taxid: int) -> bool:
        lineage = self.taxonomy.lineage(taxid)
        return any(node.taxid in self._excluded_ids for node in lineage.nodes)

    def taxon_verdict(self, code: str, taxid: int | None) -> tuple[str | None, bool]:
        """``(reason the reference is left out, or None, whether it stays for want of a taxon)`` from the taxon relation ``code`` of a reference's organism to the genome and that organism's ``taxid``:
        the ONE rule of the taxon, for a DIAMOND hit (:meth:`verdict`) and for a KnownClusterBlast row (:meth:`kcb_verdict`). The order is the taxon relation, then the excluded taxa."""
        if self.request.mode != NONE and code in self.request.excluded_relations:
            return REASON_RELATION, False
        if self._excluded_ids and taxid is not None and self._in_excluded_taxon(taxid):
            return REASON_TAXON, False
        unassessed = (self.request.mode != NONE and code == taxrel.NOT_ASSESSED) or (bool(self._excluded_ids) and taxid is None)
        return None, unassessed

    def verdict(self, meta: Mapping[str, Any], hit: Mapping[str, Any]) -> tuple[str | None, bool]:
        """``(reason the hit is left out, or None, whether it stays for want of a taxon)``. The order is the taxon relation, the excluded taxa, then the neighbour rule; a hit is counted once."""
        identity = round(float(hit["pident"]) / 100.0, 6)
        q_coverage = round(float(hit["qcovhsp"]) / 100.0, 6)
        t_coverage = round(float(hit["scovhsp"]) / 100.0, 6)
        relation, taxon = self.relations.relation(meta, identity, q_coverage, t_coverage)
        reason, unassessed = self.taxon_verdict(relation.code, taxon.taxid)
        if reason is not None:
            return reason, False
        if self.request.neighbours_removed and float(hit["pident"]) >= refdb.BENCHMARK_NEIGHBOUR_MIN_PIDENT:
            return REASON_NEIGHBOUR, False
        return None, unassessed

    def kcb_verdict(self, qualifiers: Mapping[str, Any]) -> tuple[str | None, bool]:
        """The verdict on a KnownClusterBlast ``mibig_hit`` row (T731 item 4) from the relation and the entry taxid its entry carries (:func:`~funsuite_bgc_np.bgc_annotate.kcb_entry_taxon.entry_taxon_qualifiers`):
        :meth:`taxon_verdict` on them. A row that records no relation is ``not_assessed`` and stays, counted. The neighbour rule has no identity to read and does not apply."""
        value = qualifiers.get("entry_taxid")
        taxid = value if isinstance(value, int) and not isinstance(value, bool) else None
        return self.taxon_verdict(str(qualifiers.get("taxon_relation") or taxrel.NOT_ASSESSED), taxid)

    def apply(
        self,
        hits_by_db: Mapping[str, Sequence[Mapping[str, Any]]],
        references_by_db: Mapping[str, Mapping[str, Mapping[str, Any]]],
        wanted: Iterable[str] | None = None,
        tally: HoldoutTally | None = None,
    ) -> dict[str, list[Mapping[str, Any]]]:
        """The hits that stay, database by database in the order they came. ``wanted`` limits the queries (a cached chunk may hold proteins out of the scope); ``tally`` counts what was
        removed. A hit whose reference is not in ``references_by_db`` stays, so that the caller's own check of it still raises."""
        queries = None if wanted is None else frozenset(wanted)
        kept: dict[str, list[Mapping[str, Any]]] = {}
        depth = self.request.search_depth
        limit = max_targets()
        for key, hits in hits_by_db.items():
            references = references_by_db.get(key) or {}
            per_query: dict[str, list[int]] = {}  # query -> [rows in the table, removed]
            stay: list[Mapping[str, Any]] = []
            for hit in hits:
                query = str(hit["qseqid"])
                if queries is not None and query not in queries:
                    continue
                counts = per_query.setdefault(query, [0, 0])
                counts[0] += 1
                meta = references.get(str(hit["sseqid"]))
                reason, unassessed = (None, False) if meta is None else self.verdict(meta, hit)
                if tally is not None:
                    tally.note(key, query, reason, unassessed)
                if reason is None:
                    stay.append(hit)
                    continue
                counts[1] += 1
            # a table is full when it holds as many targets as the search kept (never at ALL_TARGETS); a full table that lost hits and is left with fewer than the rows' limit may lack a reference that would now rank
            for query, (rows, removed) in per_query.items():
                if tally is not None and removed and depth != ALL_TARGETS and rows >= depth and rows - removed < limit:
                    tally.queries_possibly_depleted.add(query)
                    tally.depleted.append({"database": key, "query": query, "hits_in_table": rows, "hits_removed": removed, "hits_left": rows - removed})
            kept[key] = self._best(stay, limit, tally)
        return kept

    @staticmethod
    def _best(hits: list[Mapping[str, Any]], limit: int, tally: HoldoutTally | None) -> list[Mapping[str, Any]]:
        """The hits that stay with at most the ``limit`` best of each query (bit score, then E-value, then reference id: the order of the rows' ranks), in the order they came. A table of
        production's depth never holds more than the limit, so it is returned whole; a deeper one loses the hits below the limit, which are counted."""
        by_query: dict[str, list[int]] = {}
        for index, hit in enumerate(hits):
            by_query.setdefault(str(hit["qseqid"]), []).append(index)
        dropped: set[int] = set()
        for indices in by_query.values():
            if len(indices) > limit:
                ranked = sorted(indices, key=lambda i: (-float(hits[i]["bitscore"]), float(hits[i].get("evalue", 0.0)), str(hits[i]["sseqid"])))
                dropped.update(ranked[limit:])
        if not dropped:
            return hits
        if tally is not None:
            tally.hits_beyond_rows_limit += len(dropped)
        return [hit for index, hit in enumerate(hits) if index not in dropped]

    def record(self, tally: HoldoutTally | None = None) -> dict[str, Any]:
        """The hold-out as the annotator's summary records it: what was asked, how it was read, what it removed and what it did not touch."""
        genome = self.relations.sample
        return {
            **self.request.asked(),
            "excluded_taxon_relations": sorted(self.request.excluded_relations),
            "excluded_taxa": [dict(item) for item in self._excluded],
            "neighbour_min_identity": NEIGHBOUR_MIN_IDENTITY if self.request.neighbours_removed else None,
            "genome_taxon": {"taxid": genome.taxid, "name": genome.name, "rank": genome.rank, "source": genome.source},
            "databases": list(HELD_OUT_DATABASES),
            "search_depth": self.request.search_depth,
            "search_depth_means": depth_words(self.request.search_depth),
            "rows_limit": max_targets(),
            "when": "when the kept DIAMOND tables are read into rows (the reading key): no search is run for a change of the mode (a change of the depth is a search)",
            "not_held_out": list(NOT_HELD_OUT),
            "limits": [DEPLETION_NOTE % (depth_words(self.request.search_depth), max_targets(), max_targets())],
            **({"tally": tally.record()} if tally is not None else {}),
            "rule_version": HOLDOUT_RULE_VERSION,
            "method": HOLDOUT_METHOD,
        }

    def kcb_record(self, tally: HoldoutTally | None = None, bgcs_left_without_a_row: int | None = None) -> dict[str, Any]:
        """The hold-out of the KnownClusterBlast rows as ``annotator_summaries.context_ingest.mibig_hit_holdout`` records it (T731 item 4): the record of :meth:`record` (the same request, relations, taxa,
        genome taxon, ``tally`` and ``not_held_out``) with the database ``knownclusterblast``, no neighbour rule (a hit has no identity) and the limits of a row list. In the tally a *query* is a BGC."""
        record = self.record(tally)
        # a KnownClusterBlast row is no DIAMOND hit: it has no search depth, no table that could be full and no rows' limit
        for key in ("search_depth", "search_depth_means", "rows_limit"):
            record.pop(key, None)
        for key in ("hits_beyond_rows_limit", "possibly_depleted", "possibly_depleted_listed", "possibly_depleted_pairs", "exact"):
            record.get("tally", {}).pop(key, None)
        return {
            **record,
            "applied": True,
            **({"bgcs_left_without_a_row": bgcs_left_without_a_row} if bgcs_left_without_a_row is not None else {}),
            "databases": [KCB_DATABASE],
            "neighbour_min_identity": None,
            "neighbour_rule": "not applicable: a KnownClusterBlast hit has no per-hit identity",
            "when": "after every annotator is done and the taxon relation of each hit's MIBiG entry is written (kcb_entry_taxon), before reconciliation chooses the BGC's analogue and the tables are written; "
            "curated_match leaves out the same rows when it reads them",
            "limits": [KCB_LIMIT],
        }


def kcb_not_applied(reason: str) -> dict[str, Any]:
    """The record of a run that asked for a hold-out and could not hold out the KnownClusterBlast rows (``curated_match``, which holds the curated MIBiG table and the genome's taxon, did not finish): the rows are
    kept, as they were made, and the record says so with the reason (never an empty tally that reads as "nothing to remove")."""
    return {"applied": False, "reason": reason, "databases": [KCB_DATABASE], "not_held_out": list(NOT_HELD_OUT), "rule_version": HOLDOUT_RULE_VERSION, "method": HOLDOUT_METHOD}
