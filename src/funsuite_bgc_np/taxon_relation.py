"""The taxon relation between the genome being annotated and the organism a reference protein comes from (T437; development plan
2026-10-27 §7 Q4; board decisions 56 and 57; audit issue C03).

A reference hit to a protein of the *same strain* or *same species* is not independent evidence: on Af293 51 of the 72 E1 genes cite
an *Aspergillus fumigatus* reference and 43 of them would not be E1 without it (audit C03). Decision 56: such hits **count by
default, flagged ``non_independent``, and the report shows both numbers**. This module decides the relation; reconciliation
(:mod:`funsuite_bgc_np.bgc_annotate.reconcile`) reads the flag, and the EC consensus (P17) and the product names (P18) read the
relation for their depth and identity tables (decision 56's table, ``TOOL_DEFAULTS["bgc_annotate"]["ec_depth_by_relation"]``).

**The tiers** (the code is what the tables are keyed by):

=====  ====================  =======================================================================================================
code   name                  rule
=====  ====================  =======================================================================================================
R0     ``own_record``        the same strain-level taxid, and the hit's identity and both coverages reach the own-record floors
R1     ``same_strain``       the same taxid, below the species (a paralogue of the genome's own proteins is possible)
R2     ``same_species``      the same species (also: two records at the species level that are the same taxid: the strain is unknown)
R3     ``same_genus``        the same genus
R4     ``same_family_order`` the same family or the same order
R5     ``other``             anything else
=====  ====================  =======================================================================================================

**Where the taxa come from, never guessed.** Lineages are the pinned NCBI taxdump's (:mod:`funsuite_bgc_np.taxonomy`, T458).
The reference's taxid is the one its source records (Swiss-Prot's ``OX NCBI_TaxID``, MIBiG's ``taxonomy.ncbiTaxId``:
``ref_taxid_source`` ``reference_record``); MITE and FunBGCs record an organism name only, which is resolved against the taxdump's
``names.dmp`` (the scientific name or a synonym, ``name_scientific`` / ``name_synonym``; a name with a strain label is cut back
to the species or genus it starts with, ``name_binomial`` / ``name_genus``, so it can never be called the same strain), and the
reviewed ``resources/refhits/taxon_synonyms.tsv`` (a reason for every row: names the taxdump does not resolve and pairs of species
taxids that are one species after a revision, ``synonym_table``). A name that resolves to nothing, or to several taxa, is
``unresolved`` and the relation is ``not_assessed``, never a guess. The genome's own taxon is the consolidated report's ``tax_id``
(the sample sheet, the GenBank ``/db_xref="taxon:..."`` or ``--tax-id``) else its ``organism`` (with the ``strain`` when the name
alone is the species); a genome that records neither has the relation ``not_assessed`` for every hit, said in the report.

The module is pure (it reads the taxonomy it is given and the table it loads; it downloads nothing and runs no tool). Every
number is in ``TOOL_DEFAULTS["bgc_annotate"]``.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from importlib import resources
from typing import Any

from .defaults import TOOL_DEFAULTS
from .taxonomy import Lineage, Taxonomy, as_taxid

#: The method every relation carries (a FunSuite rule over the pinned taxonomy, never an upstream tool's output).
RELATION_METHOD = "funsuite-heuristic:taxon-relation"
#: The version of the rules below (the tiers, the resolution order, the name cutting): in the reading key of ``reference_homology``.
RULE_VERSION = "1"

R0, R1, R2, R3, R4, R5 = "R0", "R1", "R2", "R3", "R4", "R5"
RELATIONS: tuple[str, ...] = (R0, R1, R2, R3, R4, R5)
NOT_ASSESSED = "not_assessed"
RELATION_NAMES: Mapping[str, str] = {
    R0: "own_record",
    R1: "same_strain",
    R2: "same_species",
    R3: "same_genus",
    R4: "same_family_order",
    R5: "other",
    NOT_ASSESSED: NOT_ASSESSED,
}
#: How a relation is worded ("the reference's organism is of the same species as the genome").
RELATION_WORDS: Mapping[str, str] = {
    R0: "the genome's own record (same strain, identity and coverages at the own-record floors)",
    R1: "the same strain",
    R2: "the same species",
    R3: "the same genus",
    R4: "the same family or order",
    R5: "another family and order",
    NOT_ASSESSED: "not assessed",
}

#: How a taxon was resolved (``ref_taxid_source`` of a reference, ``source`` of a genome).
SOURCE_RECORD = "reference_record"
SOURCE_SAMPLE_TAXID = "sample_tax_id"
SOURCE_NAME_SCIENTIFIC = "name_scientific"
SOURCE_NAME_SYNONYM = "name_synonym"
SOURCE_NAME_BINOMIAL = "name_binomial"
SOURCE_NAME_GENUS = "name_genus"
SOURCE_SYNONYM_TABLE = "synonym_table"
SOURCE_UNRESOLVED = "unresolved"

SYNONYM_FILE = "taxon_synonyms.tsv"
SYNONYM_COLUMNS: tuple[str, ...] = ("kind", "value", "taxid", "reason", "source")
KIND_NAME = "name"
KIND_SPECIES = "species_taxid"
#: ``curation_status`` of the table, as its first line states it: ``reviewed`` (every row was read against its source and kept). A row added later makes the
#: table ``proposed`` again until it is read.
SYNONYM_CURATION = "reviewed"

_STRAIN_LABEL = re.compile(r"\s*\((?:strain|substr|isolate|serotype|pv|var|f\. sp)\b", re.IGNORECASE)
_UNSPECIFIED_EPITHET = re.compile(r"(?:sp|spp|cf|aff)\.?", re.IGNORECASE)
_SAMPLE_TAXON_PREFIX = re.compile(r"^taxon:\s*", re.IGNORECASE)


class TaxonRelationError(ValueError):
    """The rules or the synonym table are not what this module reads."""


# --------------------------------------------------------------------------------------------------------------------
# The rules (TOOL_DEFAULTS) and the reviewed synonym table


@dataclass(frozen=True)
class RelationRules:
    """``TOOL_DEFAULTS["bgc_annotate"]`` ``taxon_own_record_*`` and ``reference_non_independent_relations``, checked."""

    own_record_min_identity: float
    own_record_min_coverage: float
    non_independent: frozenset[str]

    @classmethod
    def from_defaults(cls) -> RelationRules:
        section = TOOL_DEFAULTS["bgc_annotate"]
        listed = tuple(str(code) for code in section["reference_non_independent_relations"])
        unknown = sorted(set(listed) - set(RELATIONS))
        if unknown:
            raise TaxonRelationError(f"reference_non_independent_relations names {unknown}, which are no relation of {list(RELATIONS)}")
        return cls(float(section["taxon_own_record_min_identity"]), float(section["taxon_own_record_min_coverage"]), frozenset(listed))

    def record(self) -> dict[str, Any]:
        return {
            "own_record_min_identity": self.own_record_min_identity,
            "own_record_min_coverage": self.own_record_min_coverage,
            "non_independent_relations": sorted(self.non_independent),
            "rule_version": RULE_VERSION,
            "method": RELATION_METHOD,
        }


@dataclass(frozen=True)
class SynonymTable:
    """The reviewed ``taxon_synonyms.tsv``: ``names`` (a normalised organism name the taxdump does not resolve, or resolves to
    several taxa, to the taxid it stands for) and ``species`` (pairs of species taxids that are one species for the relation)."""

    names: Mapping[str, tuple[int, str]]
    species: frozenset[frozenset[int]]
    sha256: str
    rows: int

    def same_species(self, a: int, b: int) -> bool:
        return a == b or frozenset((a, b)) in self.species


def parse_synonyms(text: str) -> SynonymTable:
    """The table from its text. A header other than :data:`SYNONYM_COLUMNS`, a row with a blank field, an unknown kind, a taxid that is
    not a number or a name given two taxids is a :class:`TaxonRelationError` (a reviewed table is never half read)."""
    from .taxonomy import normalise_name

    rows = list(csv.reader(io.StringIO(text), delimiter="\t"))
    rows = [row for row in rows if row and not row[0].startswith("#")]
    if not rows or tuple(rows[0]) != SYNONYM_COLUMNS:
        raise TaxonRelationError(f"{SYNONYM_FILE} must start with the header {'/'.join(SYNONYM_COLUMNS)}")
    names: dict[str, tuple[int, str]] = {}
    species: set[frozenset[int]] = set()
    for number, row in enumerate(rows[1:], start=2):
        if len(row) != len(SYNONYM_COLUMNS) or not all(field.strip() for field in row):
            raise TaxonRelationError(f"{SYNONYM_FILE}: row {number} needs all of {', '.join(SYNONYM_COLUMNS)} (a reason for every row)")
        kind, value, taxid_text, reason, _source = (field.strip() for field in row)
        try:
            taxid = as_taxid(taxid_text)
        except ValueError as exc:
            raise TaxonRelationError(f"{SYNONYM_FILE}: row {number}: {exc}") from exc
        if kind == KIND_NAME:
            key = normalise_name(value)
            if key in names and names[key][0] != taxid:
                raise TaxonRelationError(f"{SYNONYM_FILE}: the name {value!r} is given two taxids")
            names[key] = (taxid, reason)
        elif kind == KIND_SPECIES:
            try:
                other = as_taxid(value)
            except ValueError as exc:
                raise TaxonRelationError(f"{SYNONYM_FILE}: row {number}: {exc}") from exc
            species.add(frozenset((other, taxid)))
        else:
            raise TaxonRelationError(f"{SYNONYM_FILE}: row {number}: the kind {kind!r} is neither {KIND_NAME} nor {KIND_SPECIES}")
    return SynonymTable(names, frozenset(species), hashlib.sha256(text.encode("utf-8")).hexdigest(), len(rows) - 1)


def load_synonyms() -> SynonymTable:
    """The table the package ships (``resources/refhits/taxon_synonyms.tsv``)."""
    text = (resources.files("funsuite_bgc_np") / "resources" / "refhits" / SYNONYM_FILE).read_text(encoding="utf-8")
    return parse_synonyms(text)


# --------------------------------------------------------------------------------------------------------------------
# A resolved taxon


@dataclass(frozen=True)
class Taxon:
    """A taxon as the relation reads it. ``taxid`` ``None``: it did not resolve (``reason`` says why, ``source`` is ``unresolved``)."""

    taxid: int | None
    name: str | None
    rank: str | None
    species: tuple[int, str] | None
    genus: tuple[int, str] | None
    family: tuple[int, str] | None
    order: tuple[int, str] | None
    source: str
    #: What was asked: the taxid as the record wrote it, or the text of the name the taxdump resolved (never the strain label cut off).
    asked: str | None = None
    reason: str | None = None

    @property
    def resolved(self) -> bool:
        return self.taxid is not None

    def record(self) -> dict[str, Any]:
        return {
            "taxid": self.taxid,
            "name": self.name,
            "rank": self.rank,
            "species": list(self.species) if self.species else None,
            "genus": list(self.genus) if self.genus else None,
            "family": list(self.family) if self.family else None,
            "order": list(self.order) if self.order else None,
            "source": self.source,
            "asked": self.asked,
            "reason": self.reason,
        }


def _node(node: Any) -> tuple[int, str] | None:
    return (node.taxid, node.name) if node is not None else None


def _from_lineage(lineage: Lineage, source: str, asked: str) -> Taxon:
    taxon = lineage.taxon
    assert taxon is not None
    return Taxon(
        taxon.taxid, taxon.name, taxon.rank, _node(lineage.species), _node(lineage.genus), _node(lineage.family), _node(lineage.order), source, asked
    )


def _unresolved(asked: str | None, reason: str) -> Taxon:
    return Taxon(None, None, None, None, None, None, None, SOURCE_UNRESOLVED, asked, reason)


class TaxonResolver:
    """Resolves taxids and organism names against one taxonomy and one synonym table; every answer is remembered (a sample has a few
    hundred distinct organisms among thousands of hits)."""

    def __init__(self, taxonomy: Taxonomy, synonyms: SynonymTable | None = None) -> None:
        self.taxonomy = taxonomy
        self.synonyms = synonyms if synonyms is not None else load_synonyms()
        self._by_taxid: dict[int, Taxon] = {}
        self._by_name: dict[str, Taxon] = {}

    def from_taxid(self, value: Any, source: str = SOURCE_RECORD) -> Taxon:
        try:
            taxid = as_taxid(value)
        except ValueError:
            return _unresolved(str(value), f"{value!r} is not a taxid")
        if taxid not in self._by_taxid:
            lineage = self.taxonomy.lineage(taxid)
            if lineage.found:
                self._by_taxid[taxid] = _from_lineage(lineage, source, str(value))
            else:
                self._by_taxid[taxid] = _unresolved(str(value), f"taxid {taxid} is {lineage.status} in the pinned NCBI taxonomy")
        found = self._by_taxid[taxid]
        return found if found.source in (source, SOURCE_UNRESOLVED) else replace(found, source=source)

    def _lookup(self, text: str) -> tuple[int, str] | str:
        """A taxid and the class of the match, or why there is none. A scientific name beats a synonym of another taxon (a homonym)."""
        from .taxonomy import normalise_name

        stated = self.synonyms.names.get(normalise_name(text))
        if stated is not None:
            return stated[0], SOURCE_SYNONYM_TABLE
        found = self.taxonomy.find(text)
        scientific = {match.taxid for match in found.scientific}
        if len(scientific) == 1:
            return next(iter(scientific)), SOURCE_NAME_SCIENTIFIC
        if len(found.taxids) == 1:
            return found.taxids[0], SOURCE_NAME_SYNONYM
        return "names several taxa" if found.taxids else "is no name in the pinned NCBI taxonomy"

    def from_name(self, name: str) -> Taxon:
        """The taxon of an organism name: the whole name, then the name without a strain label, then its binomial (a strain label or
        a third word cut off), then its genus (``Fusarium sp``). A cut name resolves to the species or genus, never to a strain."""
        key = " ".join(name.split())
        if key in self._by_name:
            return self._by_name[key]
        stages: list[tuple[bool, str]] = [(False, key)]  # (cut, text): a cut name resolves to a species or genus, never a strain
        base = _STRAIN_LABEL.split(key)[0].strip()
        words = base.split()
        if base != key:
            stages.append((True, base))
        if len(words) > 2:
            stages.append((True, " ".join(words[:2])))
        if words and (len(words) == 1 or _UNSPECIFIED_EPITHET.fullmatch(words[1])):
            stages.append((True, words[0]))
        why = "the name is empty"
        result: Taxon | None = None
        for cut, text in stages:
            if not text:
                continue
            found = self._lookup(text)
            if isinstance(found, str):
                why = f"{text!r} {found}"
                continue
            taxid, matched = found
            lineage = self.taxonomy.lineage(taxid)
            if not lineage.found:
                why = f"{text!r} names taxid {taxid}, which is {lineage.status}"
                continue
            if matched == SOURCE_SYNONYM_TABLE:
                source = matched
            elif cut:
                source = SOURCE_NAME_GENUS if len(text.split()) == 1 else SOURCE_NAME_BINOMIAL
            else:
                source = matched
            result = _from_lineage(lineage, source, text)
            break
        if result is None:
            result = _unresolved(key or None, why)
        self._by_name[key] = result
        return result

    def reference(self, meta: Mapping[str, Any]) -> Taxon:
        """The taxon of a reference from the metadata its source records: its taxid when it has one, else its organism name."""
        taxid = meta.get("taxon_id")
        if taxid not in (None, ""):
            return self.from_taxid(taxid, SOURCE_RECORD)
        organism = meta.get("organism")
        if organism and str(organism).strip():
            return self.from_name(str(organism))
        return _unresolved(None, "the reference records neither a taxid nor an organism")

    def sample(self, tax_id: Any = None, organism: Any = None, strain: Any = None) -> Taxon:
        """The taxon of the genome from what its report records (T437): the ``tax_id`` (``taxon:330879`` or ``330879``), else the
        organism with its strain (``Aspergillus fumigatus`` + ``Af293`` resolves the strain when NCBI names it), else the organism
        alone. Nothing recorded is an unresolved taxon that says so."""
        if tax_id not in (None, ""):
            text = _SAMPLE_TAXON_PREFIX.sub("", str(tax_id)).strip()
            return self.from_taxid(text, SOURCE_SAMPLE_TAXID)
        if organism and str(organism).strip():
            name = " ".join(str(organism).split())
            label = " ".join(str(strain).split()) if strain else ""
            if label and label.casefold() not in name.casefold():
                combined = self.from_name(f"{name} {label}")
                if combined.resolved and combined.asked and combined.asked.casefold() == f"{name} {label}".casefold():
                    return combined
            return self.from_name(name)
        return _unresolved(None, "the input records neither an NCBI taxid nor an organism for the genome (sample sheet, GenBank /db_xref taxon, --tax-id)")


# --------------------------------------------------------------------------------------------------------------------
# The relation


@dataclass(frozen=True)
class Relation:
    """The relation of one reference hit to the genome (``taxon_relation*`` of the row's qualifiers)."""

    code: str
    basis: str
    non_independent: bool

    @property
    def name(self) -> str:
        return RELATION_NAMES[self.code]


def _same(a: tuple[int, str] | None, b: tuple[int, str] | None) -> bool:
    return a is not None and b is not None and a[0] == b[0]


def relate(
    sample: Taxon | None,
    reference: Taxon,
    rules: RelationRules,
    synonyms: SynonymTable | None = None,
    identity: float | None = None,
    q_coverage: float | None = None,
    t_coverage: float | None = None,
) -> Relation:
    """The relation of a reference's organism to the genome's (R0 to R5, or ``not_assessed``), with its basis (a short code: what
    the two taxa share). The own-record tier needs the hit's identity and both coverages; every other tier is a property of the two
    lineages."""
    if sample is None or not sample.resolved:
        return Relation(NOT_ASSESSED, "genome_taxon_not_recorded", False)
    if not reference.resolved:
        return Relation(NOT_ASSESSED, "reference_taxon_unresolved", False)
    assert sample.taxid is not None and reference.taxid is not None
    synonyms = synonyms if synonyms is not None else SynonymTable({}, frozenset(), "", 0)
    below_species = sample.species is not None and sample.taxid != sample.species[0]
    if sample.taxid == reference.taxid and below_species:
        own = (
            identity is not None
            and q_coverage is not None
            and t_coverage is not None
            and identity >= rules.own_record_min_identity
            and min(q_coverage, t_coverage) >= rules.own_record_min_coverage
        )
        code, basis = (R0, "same_taxid_own_record") if own else (R1, "same_taxid")
    elif sample.taxid == reference.taxid and sample.species is not None:
        code, basis = R2, "same_taxid_species_level"  # both recorded at the species rank: the strain is not known
    elif sample.species is not None and reference.species is not None and synonyms.same_species(sample.species[0], reference.species[0]):
        code, basis = R2, "same_species"
    elif _same(sample.genus, reference.genus):
        code, basis = R3, "same_genus"
    elif _same(sample.family, reference.family):
        code, basis = R4, "same_family"
    elif _same(sample.order, reference.order):
        code, basis = R4, "same_order"
    else:
        code, basis = R5, "other_order"
    return Relation(code, basis, code in rules.non_independent)


#: The ``basis`` of a relation that is not the taxonomy's: the MIBiG entry's locus is on one of the genome's own records (T731 item 3, board decision 83, the user's decision of 2026-11-07: a shared record id counts
#: as the audit's "same assembly"). It makes the relation ``R0`` whatever the entry's taxid says; the KnownClusterBlast stamp (:mod:`funsuite_bgc_np.bgc_annotate.kcb_entry_taxon`) is the only writer.
BASIS_SAME_LOCUS_RECORD = "same_locus_record"
#: The ``basis`` values that mean the genome and the reference carry the SAME NCBI taxid (``self_match``, T535 item 2: the audit's "same NCBI taxid") or the same record (T731 item 3).
SELF_MATCH_BASES: frozenset[str] = frozenset({"same_taxid_own_record", "same_taxid", "same_taxid_species_level", BASIS_SAME_LOCUS_RECORD})
#: The relations whose organisms are of the SAME SPECIES (``conspecific_match``): the three tiers at or below the species. It is a fact of the tiers, not a setting; whether such a
#: hit counts as independent evidence is ``reference_non_independent_relations``, which may be edited and is read separately.
CONSPECIFIC_RELATIONS: frozenset[str] = frozenset({R0, R1, R2})


def match_flags(code: str, basis: str | None) -> tuple[bool | None, bool | None]:
    """``(self_match, conspecific_match)`` of a relation (T535 item 2, the audit's flags for a MIBiG hit): ``self_match`` is true when the reference's organism has the genome's own NCBI taxid
    (``basis`` ``same_taxid*``) or lies on one of the genome's own records (``same_locus_record``, T731), ``conspecific_match`` when it is of the genome's species (R0, R1, R2:
    ``self_match`` implies it). ``(None, None)`` for a relation that was not assessed: nothing is said, never ``False``. The audit's other half of ``self_match``, "the same assembly /
    BioSample", is computed only as a shared record id: another contig of the same assembly, or another assembly of the same BioSample, needs an NCBI assembly lookup at setup and is not built."""
    if code == NOT_ASSESSED or code not in RELATIONS:
        return None, None
    return basis in SELF_MATCH_BASES, code in CONSPECIFIC_RELATIONS


# --------------------------------------------------------------------------------------------------------------------
# What a run reads: the genome's taxon, the taxonomy and the rules, as one object


@dataclass
class RelationContext:
    """Everything ``reference_homology`` needs to give a ``ref_hit`` its relation: the resolver, the genome's taxon, the rules and the
    provenance a report records. ``record()`` is what ``metadata.annotator_summaries.reference_homology.taxon_relation`` and the reading
    key hold."""

    resolver: TaxonResolver
    sample: Taxon
    rules: RelationRules
    provenance: Mapping[str, str]
    asked: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def build(cls, taxonomy: Taxonomy, sample: Mapping[str, Any] | None, rules: RelationRules | None = None, synonyms: SynonymTable | None = None) -> RelationContext:
        resolver = TaxonResolver(taxonomy, synonyms)
        sample = sample or {}
        taxon = resolver.sample(sample.get("tax_id"), sample.get("organism"), sample.get("strain"))
        keys = ("database", "snapshot_date", "source_name", "source_sha256")
        provenance = {key: str(value) for key, value in taxonomy.provenance().items() if key in keys}
        asked = {key: sample.get(key) for key in ("tax_id", "organism", "strain")}
        return cls(resolver, taxon, rules or RelationRules.from_defaults(), provenance, asked)

    def reference_taxon(self, meta: Mapping[str, Any]) -> Taxon:
        return self.resolver.reference(meta)

    def relation(self, meta: Mapping[str, Any], identity: float | None, q_coverage: float | None, t_coverage: float | None) -> tuple[Relation, Taxon]:
        taxon = self.reference_taxon(meta)
        return relate(self.sample, taxon, self.rules, self.resolver.synonyms, identity, q_coverage, t_coverage), taxon

    def qualifiers(self, meta: Mapping[str, Any], identity: float | None, q_coverage: float | None, t_coverage: float | None) -> dict[str, Any]:
        """The qualifiers a ``ref_hit`` row gains (T437): the relation and its basis, the flag reconciliation reads, the reference's
        taxon and how it was resolved, the method and the taxonomy release. Absent in a row written before the card."""
        relation, taxon = self.relation(meta, identity, q_coverage, t_coverage)
        return {
            "taxon_relation": relation.code,
            "taxon_relation_name": relation.name,
            "taxon_relation_basis": relation.basis,
            "non_independent": relation.non_independent,
            "ref_taxid": taxon.taxid,
            "ref_taxid_source": taxon.source,
            "ref_taxon_name": taxon.name,
            "ref_species": taxon.species[1] if taxon.species else None,
            "taxon_relation_method": RELATION_METHOD,
            "taxonomy_snapshot": self.provenance.get("snapshot_date"),
        }

    def record(self) -> dict[str, Any]:
        """The genome's taxon, what was asked, the taxonomy and the table and the rules: what the rows depend on besides DIAMOND's tables."""
        return {
            "genome_taxon": self.sample.record(),
            "genome_taxon_asked": dict(self.asked),
            "taxonomy": dict(self.provenance),
            "synonym_table": {"file": SYNONYM_FILE, "sha256": self.resolver.synonyms.sha256, "rows": self.resolver.synonyms.rows, "curation_status": SYNONYM_CURATION},
            "rules": self.rules.record(),
        }


def non_independent_rows(rows: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """The ``ref_hit`` qualifier dicts among ``rows`` that are flagged ``non_independent`` (a convenience for the summaries)."""
    return [row for row in rows if row.get("non_independent") is True]
