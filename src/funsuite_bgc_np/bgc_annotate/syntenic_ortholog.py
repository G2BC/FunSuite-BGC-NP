"""BGC Annotate (card T605, board decision 68): the syntenic orthologue relation of a reliable curated cluster match.

A pair of an S1 or S2 match (:mod:`.curated_match`) is a gene of the BGC and a gene of the curated reference entry that the one-to-one matching paired, in a locus
that is complete and keeps the order of the reference (T599, T600). Inside such a match a pair rests on identity AND on its place in the locus: positional orthology, which is
stronger evidence than the best hit of the protein alone. This module is the one place that reads it:

* :func:`syntenic_genes` makes the pairs of one BGC from its BGC-level rows (the ``curated_match`` record and the entry rows of ``reference_homology``), each with what the
  curated sources record of the reference gene (T601 ``gene_functions``: MIBiG's function categories and evidence, the FunBGCs curated protein name).
* :func:`stamp_rows` writes the ``syntenic_ortholog`` qualifier on the ``ref_hit`` rows that are pairs, where the rows are read (the runner, in place, before the tables are written;
  never in a cache: the cache holds what DIAMOND found, and a pair is a fact of the match).
* policy P18's rung ``N1b_syntenic_curated_name`` (:mod:`.product_names`) and P1's ``syntenic_ortholog`` vote (:mod:`.reconcile`) read the pairs.

Nothing here runs a tool. A pair is a similarity with a place, never a claim that the BGC makes the reference's compound beyond what the match label says.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..consolidation.models import heuristic_method
from .curated_match import entry_candidates, records_of_rows

#: ``method`` of the relation (the qualifier, the vote and the naming rung).
SYNTENIC_METHOD = heuristic_method("syntenic-ortholog")
#: The qualifier a ``ref_hit`` row that is a pair carries.
QUALIFIER = "syntenic_ortholog"
#: The labels whose pairs are syntenic orthologues (S3 and S4 matches are named, never paired for genes).
LABELS = ("S1", "S2")
#: ``rule_version`` of the relation: moves with any rule of this module.
RULE_VERSION = "1"


@dataclass(frozen=True)
class SyntenicGene:
    """One pair of a reliable curated match: the BGC's gene (``locus_tag``) and the reference gene it is paired with, with what the sources record of that gene.

    ``reference`` is the reference gene as the entry rows write it (``BGC0003307:AAW03299.1`` for MIBiG, ``PROT000618`` for FunBGCs), ``identity`` the pair's identity (0 to 1),
    ``abs_tau`` the match's |Kendall tau| (``None``: fewer positioned pairs than the rule needs). ``symbol`` is the curated gene symbol, ``product`` the curated protein name,
    ``functions`` MIBiG's function categories of the gene and ``evidence`` its evidence (``method``, ``details``, ``references``): all ``None`` / empty where the source records
    none for this gene."""

    locus_tag: str
    bgc_id: str
    record_id: str
    label: str
    label_name: str
    source: str
    accession: str
    reference: str
    identity: float | None
    abs_tau: float | None = None
    symbol: str | None = None
    product: str | None = None
    functions: tuple[str, ...] = ()
    evidence: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)
    #: The label of the SOURCE record this pair comes from (T782: a characterized gene is taken from an S1 pair of the FunBGCs entry itself, not from an S1 record whose FunBGCs source is weaker); ``None``: not recorded.
    source_label: str | None = None

    def qualifier(self, row_qualifiers: Mapping[str, Any], loci: Sequence[str]) -> dict[str, Any]:
        """The ``syntenic_ortholog`` qualifier of a ``ref_hit`` row that is this pair."""
        return {
            "method": SYNTENIC_METHOD,
            "rule_version": RULE_VERSION,
            "record_id": self.record_id,
            "label": self.label,
            "label_name": self.label_name,
            "bgc_id": self.bgc_id,
            "source": self.source,
            "accession": self.accession,
            "reference": self.reference,
            "identity": None if self.identity is None else round(self.identity, 4),
            "abs_tau": self.abs_tau,
            "locus_tags": sorted(set(loci)),
            "taxon_relation": row_qualifiers.get("taxon_relation"),
            "non_independent": row_qualifiers.get("non_independent"),
        }


def _bare(reference: str) -> str:
    return reference.partition(":")[2] or reference


def row_is_pair(qualifiers: Mapping[str, Any], feature_type: str, pair: SyntenicGene) -> bool:
    """Whether a row (its qualifiers and feature type) is the ``ref_hit`` of ``pair``: the reference database, the entry and the reference protein all agree."""
    if feature_type != "ref_hit":
        return False
    database = str(qualifiers.get("database") or "")
    if pair.source == "funbgcs":
        return database == "FunBGCs" and str(qualifiers.get("reference_id") or qualifiers.get("accession") or "") == pair.reference
    return (
        database == "MIBiG"
        and str(qualifiers.get("mibig_accession") or "") == pair.accession
        and (str(qualifiers.get("reference_id") or "") == pair.reference or _bare(str(qualifiers.get("reference_id") or "")) == _bare(pair.reference))
    )


def syntenic_genes(rows: Iterable[Any], bgc_id: str, *, min_identity: float) -> list[SyntenicGene]:
    """The pairs of the reliable curated matches of one BGC, from its BGC-level ``rows`` (every annotator's: the ``curated_match`` records and the entry rows of ``reference_homology``).

    A record counts when its label is S1 or S2 and it holds the curated facts (``facts.level`` ``full``); a source record counts when it decides (an ``active`` entry: D-C3) and
    its OWN label is S1 or S2 (the other source of a record may be weaker). A pair counts at an identity of at least ``min_identity``. The list is in the order of the records, best
    first, then of the source (MIBiG first), then of the BGC's pairs."""
    rows = list(rows)
    records, _ids, _listing = records_of_rows(rows)
    candidates = {(c.source, c.accession): c for c in entry_candidates(rows)}
    found: list[SyntenicGene] = []
    for record in records:
        if record.label not in LABELS or record.facts is None or record.facts.level != "full":
            continue
        by_gene: dict[tuple[str, str, str], Any] = {}
        for function in record.facts.gene_functions:
            if function.gene.mapped:
                by_gene[(function.source, function.accession, function.gene.gene)] = function
        for source_record in sorted(record.source_records, key=lambda s: (s.source != "mibig", s.accession)):
            if not source_record.decides or source_record.label not in LABELS:
                continue
            candidate = candidates.get((source_record.source, source_record.accession))
            if candidate is None:
                continue
            collinearity = source_record.collinearity or {}
            tau = collinearity.get("kendall_tau_abs") if isinstance(collinearity, Mapping) else None
            # T750: a part of a supercluster FunBGCs entry is the entry's genes that pair with ONE MIBiG entry; the row holds all the entry's pairs, the source record the BGC's genes of this part
            in_record = set(source_record.query_genes_paired)
            for pair in candidate.pairs:
                if pair.identity is None or pair.identity < min_identity or pair.query not in in_record:
                    continue
                key = (source_record.source, source_record.accession, pair.reference if source_record.source == "funbgcs" else _bare(pair.reference))
                function = by_gene.get(key)
                found.append(
                    SyntenicGene(
                        locus_tag=pair.query,
                        bgc_id=bgc_id,
                        record_id=record.record_id,
                        label=record.label,
                        label_name=record.label_name,
                        source=source_record.source,
                        accession=source_record.accession,
                        reference=pair.reference,
                        identity=pair.identity,
                        abs_tau=float(tau) if isinstance(tau, (int, float)) and not isinstance(tau, bool) else None,
                        symbol=function.name if function is not None else None,
                        product=function.product if function is not None else None,
                        functions=tuple(function.functions) if function is not None else (),
                        evidence=tuple(item.model_dump(mode="json") for item in function.evidence) if function is not None else (),
                        source_label=source_record.label,
                    )
                )
    return found


def stamp_rows(rows: Iterable[Any], pairs_by_key: Mapping[str, Sequence[SyntenicGene]]) -> int:
    """Write the ``syntenic_ortholog`` qualifier, in place, on the ``ref_hit`` rows of ``rows`` (``AnnotationEvidence`` objects) that are a pair of their protein
    (``pairs_by_key``: the pairs of the loci of each sequence key). A row that is the pair of several records takes the first (the best record). Returns how many rows were stamped.

    The evidence id does not hash the qualifiers, so no id changes; a row that is no pair is untouched."""
    stamped = 0
    for row in rows:
        if row.feature_type != "ref_hit":
            continue
        pairs = [pair for pair in pairs_by_key.get(str(row.seq_key), ()) if row_is_pair(row.qualifiers, row.feature_type, pair)]
        if not pairs:
            continue
        first = pairs[0]
        loci = [p.locus_tag for p in pairs if p.record_id == first.record_id and p.reference == first.reference]
        row.qualifiers[QUALIFIER] = first.qualifier(row.qualifiers, loci)
        stamped += 1
    return stamped


__all__ = ["LABELS", "QUALIFIER", "RULE_VERSION", "SYNTENIC_METHOD", "SyntenicGene", "row_is_pair", "stamp_rows", "syntenic_genes"]
