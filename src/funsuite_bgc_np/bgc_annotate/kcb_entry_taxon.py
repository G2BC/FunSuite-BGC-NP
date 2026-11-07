"""BGC Annotate (card T535 item 2, board decisions 56 and 57, audit C03): the taxon relation of the MIBiG entry a KnownClusterBlast hit names.

A ``mibig_hit`` row (``context_ingest``) is KnownClusterBlast's hit to a curated MIBiG entry. Until this card its ``MibigAnalogueHit`` had no ``taxon_relation`` / ``non_independent`` (T437
filled them for the two other sources only), so a BGC whose analogue is the genome's own cluster (the gliotoxin cluster BGC0003307 of *A. fumigatus* Af293, named by KnownClusterBlast)
could not be told from one named by a cluster of another organism. This module gives such a row what the other two sources' rows have, from the entry's NCBI taxid in the curated MIBiG table
(``taxonomy.ncbiTaxId``, ``funsuite setup --tools curated_bgc``) and the genome's taxon, through the one relation of :mod:`funsuite_bgc_np.taxon_relation`:

* ``entry_taxid`` / ``entry_organism`` (the curated table's), ``entry_taxid_source`` ``curated_mibig_entry``;
* ``taxon_relation`` (``R0`` to ``R5`` or ``not_assessed``; a KnownClusterBlast hit has no per-hit identity, so the taxa alone never give R0 and a same-strain entry is ``R1``; R0 comes from a shared record id, below), its name and basis,
  ``non_independent`` (R0, R1, R2: the hit counts, flagged), ``taxon_relation_method`` and ``taxonomy_snapshot``;
* ``self_match`` (the entry carries the genome's own NCBI taxid, or, since T731, its locus lies on one of the genome's own records) and ``conspecific_match`` (the entry is of the genome's
  species): the audit's two flags, ``null`` when the relation was not assessed.

**The same record (T731 item 3, board decision 83, the user's decision of 2026-11-07: "same assembly / BioSample" counts as a self-match, and "Keep R0").** The curated table records each entry's locus accession
(``loci[].accession``); the genome's own record ids are those of the records that hold its BGCs. When the two are the same record (the version suffix taken off) the hit is to the genome's own
cluster whatever the entry's taxid says (an entry curated under a species name only): ``self_match`` is true with ``self_match_basis`` ``same_locus_record``, ``same_locus_record`` lists the
accessions, and the relation is ``R0`` (T437 defines R0 as the genome's own record; the user confirmed R0 on 2026-11-07, board decision 83) with the basis ``same_locus_record``; the relation the taxa
gave stays in ``taxon_relation_by_taxa``. A match needs no taxonomy: a genome with no taxon is ``R0`` too. Another contig of the same assembly, or another assembly of the same BioSample, needs
an NCBI assembly lookup at setup and is not built (card T731).

**The hold-out (T731 item 4, board decision 83).** Under ``--holdout species|genus`` or ``--exclude-reference-taxon`` the rows whose entry has an excluded relation or taxon are left out
(:func:`hold_out_rows`, by the rule of :mod:`~funsuite_bgc_np.bgc_annotate.reference_holdout`, never a second one) before reconciliation chooses ``mibig_analogue`` and before ``curated_match`` reads them. The relation
it reads is the one this module computes (:func:`entry_taxon_qualifiers`), the same a stamped row carries, so the rows ``curated_match`` reads (not yet stamped) and the rows the runner removes (stamped) are judged alike.

The qualifiers are written by the runner, in place, once every annotator is done (:func:`funsuite_bgc_np.bgc_annotate.runner._stamp_kcb_entry_taxa`, the pattern of T493's KO evidence and T605's
syntenic orthologues), never in ``context_ingest``'s cache: that annotator reads the consolidated report alone and needs no taxonomy, and the relation depends on installed assets and on the
genome's taxon, so it is made where ``curated_match`` already holds them. A run without ``curated_match`` leaves the rows as they were ("not recorded", read as ``not_assessed``). The evidence id does not hash qualifiers.
Nothing here searches a protein, reads a taxon by name or downloads anything.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from typing import Any

from .. import taxon_relation as taxrel
from .curated_match import KCB_ROWS, NOT_ASSESSED, ReferenceCatalog, TaxonomyRelations
from .reference_holdout import KCB_DATABASE, HoldoutFilter, HoldoutTally

#: The annotator whose ``mibig_hit`` rows are stamped (the ones the consolidated report's KnownClusterBlast hits become).
SOURCE_ANNOTATOR = "context_ingest"
#: ``method`` of the relation of a KnownClusterBlast hit's entry (the relation itself is :data:`funsuite_bgc_np.taxon_relation.RELATION_METHOD`).
ENTRY_TAXON_METHOD = taxrel.RELATION_METHOD
#: ``entry_taxid_source`` of a stamped row: the taxid comes from the curated MIBiG table (the entry's ``taxonomy.ncbiTaxId``, followed to its current taxid when NCBI merged it).
ENTRY_TAXID_SOURCE = "curated_mibig_entry"
#: Why an entry has no relation: the curated table does not hold it (a KnownClusterBlast database of another MIBiG release than the curated table's).
BASIS_NOT_IN_TABLE = "entry_not_in_curated_table"
#: ``rule_version`` of this stamp: moves with any rule of this module (2: T731, a shared record id is ``R0``).
RULE_VERSION = "2"
#: ``self_match_basis`` of a hit to an entry with the genome's own NCBI taxid, and of one whose locus lies on the genome's own record.
SELF_MATCH_SAME_TAXID = "same_taxid"
SELF_MATCH_SAME_LOCUS_RECORD = taxrel.BASIS_SAME_LOCUS_RECORD


def bare_accession(accession: str) -> str:
    """``BGC0000355`` from KnownClusterBlast's ``BGC0000355.5`` (the entry's version suffix taken off)."""
    return accession.partition(".")[0]


@dataclass
class StampTally:
    """What the stamp did, for the step's summary (``metadata.annotator_summaries.context_ingest.mibig_hit_taxon_relation``)."""

    rows: int = 0
    by_relation: dict[str, int] = field(default_factory=dict)
    non_independent: int = 0
    self_match: int = 0
    self_match_same_locus_record: int = 0
    conspecific_match: int = 0
    entries_not_in_table: list[str] = field(default_factory=list)

    def record(self) -> dict[str, Any]:
        return {
            "stamped": True,
            "rows": self.rows,
            "rows_by_relation": dict(sorted(self.by_relation.items())),
            "rows_non_independent": self.non_independent,
            "rows_self_match": self.self_match,
            "rows_self_match_same_locus_record": self.self_match_same_locus_record,
            "rows_conspecific_match": self.conspecific_match,
            "entries_not_in_curated_table": sorted(set(self.entries_not_in_table)),
            "method": ENTRY_TAXON_METHOD,
            "rule_version": RULE_VERSION,
        }


def not_stamped(reason: str) -> dict[str, Any]:
    """The summary record of a run that wrote no relation on the KnownClusterBlast rows, with the reason (never "no donor")."""
    return {"stamped": False, "reason": reason, "method": ENTRY_TAXON_METHOD, "rule_version": RULE_VERSION}


def bare_record(accession: str) -> str:
    """``AY838877`` from the record id ``AY838877.1`` (the version suffix taken off)."""
    return accession.strip().partition(".")[0]


def locus_record_matches(entry_loci: Iterable[str], genome_records: Collection[str]) -> list[dict[str, str]]:
    """The loci of an entry that lie on one of the genome's own records: ``[{"entry_locus": "AY838877.1", "genome_record": "AY838877.1"}]``, the record ids as each side writes them,
    compared with the version suffix taken off. ``[]``: none does."""
    by_bare: dict[str, str] = {}
    for record in genome_records:
        if record and bare_record(str(record)):
            by_bare.setdefault(bare_record(str(record)), str(record))
    found = []
    for locus in entry_loci:
        record = by_bare.get(bare_record(str(locus))) if locus else None
        if record is not None:
            found.append({"entry_locus": str(locus), "genome_record": record})
    return found


def entry_taxon_qualifiers(
    accession: str, catalog: ReferenceCatalog, taxa: TaxonomyRelations, snapshot: str | None, genome_records: Collection[str] | None = None
) -> dict[str, Any]:
    """The qualifiers a ``mibig_hit`` row gains for the entry it names: its taxid and organism from the curated table, the relation and its basis, ``non_independent`` and the two flags.

    An entry the curated table does not hold is ``not_assessed`` with the basis :data:`BASIS_NOT_IN_TABLE` (never a guess from the description); an entry that records no taxid is
    ``not_assessed`` with the basis ``entry_records_no_taxid``; a genome with no taxon is ``not_assessed`` with ``genome_taxon_not_recorded``. ``genome_records`` (T731) are the genome's own
    record ids: an entry with a locus on one of them is the genome's own cluster, ``R0`` with the basis ``same_locus_record`` and ``self_match`` true, whatever the taxa say (the taxa's relation
    stays in ``taxon_relation_by_taxa``); ``same_locus_record`` is the list of matched loci, ``[]`` when none matched and ``None`` when it was not checked (no records given, or the entry
    is not in the table)."""
    entry = catalog.mibig.get(bare_accession(accession))
    if entry is None:
        taxid, organism = None, None
        code, relation_name, basis, non_independent = NOT_ASSESSED, NOT_ASSESSED, BASIS_NOT_IN_TABLE, None
    else:
        taxid, organism = entry.taxon.taxid_current or entry.taxon.taxid, entry.taxon.name
        found = taxa.relation(taxid, organism)
        code, relation_name, basis, non_independent = found.relation, found.relation_name, found.basis, found.non_independent
    by_taxa: dict[str, Any] | None = None
    shared: list[dict[str, str]] | None = None
    if entry is not None and genome_records is not None:
        shared = locus_record_matches([locus.accession for locus in entry.loci], genome_records)
        if shared:
            by_taxa = {"relation": code, "basis": basis}
            code, relation_name, basis = taxrel.R0, taxrel.RELATION_NAMES[taxrel.R0], taxrel.BASIS_SAME_LOCUS_RECORD
            rules = getattr(getattr(taxa, "context", None), "rules", None)
            non_independent = taxrel.R0 in rules.non_independent if rules is not None else True
    self_match, conspecific_match = taxrel.match_flags(code, basis)
    return {
        "entry_taxid": taxid,
        "entry_organism": organism,
        "entry_taxid_source": ENTRY_TAXID_SOURCE if taxid is not None else None,
        "taxon_relation": code,
        "taxon_relation_name": relation_name,
        "taxon_relation_basis": basis,
        "non_independent": non_independent,
        "self_match": self_match,
        "self_match_basis": (SELF_MATCH_SAME_LOCUS_RECORD if basis == taxrel.BASIS_SAME_LOCUS_RECORD else SELF_MATCH_SAME_TAXID) if self_match else None,
        "same_locus_record": shared,
        "taxon_relation_by_taxa": by_taxa,
        "conspecific_match": conspecific_match,
        "taxon_relation_method": ENTRY_TAXON_METHOD,
        "taxonomy_snapshot": snapshot,
    }


def stamp_rows(rows: Iterable[Any], catalog: ReferenceCatalog, taxa: TaxonomyRelations, snapshot: str | None, genome_records: Collection[str] | None = None) -> StampTally:
    """Write :func:`entry_taxon_qualifiers` in place on the ``mibig_hit`` rows of ``rows`` (``AnnotationEvidence`` objects), and count what was written. Any other row is untouched.

    A row that records no accession has nothing to relate and is left as it was (it is not counted)."""
    tally = StampTally()
    for row in rows:
        if row.feature_type != KCB_ROWS:
            continue
        accession = str(row.qualifiers.get("accession") or "")
        if not accession:
            continue
        qualifiers = entry_taxon_qualifiers(accession, catalog, taxa, snapshot, genome_records)
        row.qualifiers.update(qualifiers)
        tally.rows += 1
        tally.by_relation[qualifiers["taxon_relation"]] = tally.by_relation.get(qualifiers["taxon_relation"], 0) + 1
        tally.non_independent += 1 if qualifiers["non_independent"] is True else 0
        tally.self_match += 1 if qualifiers["self_match"] is True else 0
        tally.self_match_same_locus_record += 1 if qualifiers["self_match_basis"] == SELF_MATCH_SAME_LOCUS_RECORD else 0
        tally.conspecific_match += 1 if qualifiers["conspecific_match"] is True else 0
        if qualifiers["taxon_relation_basis"] == BASIS_NOT_IN_TABLE:
            tally.entries_not_in_table.append(bare_accession(accession))
    return tally


def hold_out_rows(
    rows: Iterable[Any],
    holdout: HoldoutFilter,
    catalog: ReferenceCatalog,
    taxa: TaxonomyRelations,
    snapshot: str | None,
    genome_records: Collection[str] | None = None,
    tally: HoldoutTally | None = None,
) -> list[Any]:
    """``rows`` without the ``mibig_hit`` rows a hold-out leaves out (T731 item 4), in their order; every other row, and a ``mibig_hit`` row that records no accession, stays untouched.

    The verdict is :meth:`~funsuite_bgc_np.bgc_annotate.reference_holdout.HoldoutFilter.kcb_verdict` on :func:`entry_taxon_qualifiers` (the relation of the row's entry to the genome, ``R0`` for an entry on one of
    ``genome_records``). ``tally`` counts each row read (in the tally a query is the row's BGC); nothing is written on a row."""
    kept: list[Any] = []
    for row in rows:
        accession = str(row.qualifiers.get("accession") or "") if row.feature_type == KCB_ROWS else ""
        if not accession:
            kept.append(row)
            continue
        reason, unassessed = holdout.kcb_verdict(entry_taxon_qualifiers(accession, catalog, taxa, snapshot, genome_records))
        if tally is not None:
            tally.note(KCB_DATABASE, str(getattr(row, "bgc_id", None) or ""), reason, unassessed)
        if reason is None:
            kept.append(row)
    return kept


__all__ = [
    "BASIS_NOT_IN_TABLE",
    "ENTRY_TAXID_SOURCE",
    "ENTRY_TAXON_METHOD",
    "RULE_VERSION",
    "SELF_MATCH_SAME_LOCUS_RECORD",
    "SELF_MATCH_SAME_TAXID",
    "SOURCE_ANNOTATOR",
    "StampTally",
    "bare_accession",
    "bare_record",
    "entry_taxon_qualifiers",
    "hold_out_rows",
    "locus_record_matches",
    "not_stamped",
    "stamp_rows",
]
