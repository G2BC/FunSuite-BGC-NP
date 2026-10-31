"""The typed records of the curated BGC reference tables (T596; formats in ``docs/data_dictionary.md`` section 15).

Five tables, written by ``funsuite setup --tools curated_bgc`` (:mod:`funsuite_bgc_np.curated_bgc.build`) and read through
:mod:`funsuite_bgc_np.curated_bgc` (``load_mibig_entries``, ``load_funbgcs_clusters``, ``load_crosswalk``, ``load_compounds``,
``load_compound_conflicts``):

* ``mibig_entries.jsonl``: one :class:`MibigEntry` per line, every entry of MIBiG 5.0rc1 (active, retired and pending, every
  taxon), sorted by accession.
* ``funbgcs_clusters.jsonl``: one :class:`FunbgcsCluster` per line, every FBGC entry of FunBGCs, sorted by id.
* ``crosswalk.tsv``: one :class:`CrosswalkRow` per FunBGCs entry and MIBiG entry that share at least one protein.
* ``compounds.tsv``: one :class:`CuratedCompound` per distinct compound name MIBiG and FunBGCs record, with the structure and where it
  comes from (T597); ``compound_conflicts.tsv``: one :class:`CompoundConflict` per disagreement between two sources' structures.

Every record has ``from_dict`` (the JSON line as :func:`json.loads` gives it) and ``to_dict`` (what the builder writes), and
``from_dict(to_dict(record)) == record``. In a JSON line an absent key, a ``null`` and an empty list mean the same thing
("the source records nothing"): ``to_dict`` leaves such a key out, and a missing key reads as ``None`` / an empty tuple. A
key a record does not name is kept in ``extra`` (a MIBiG field this version of the package has not met), never dropped.

Coordinates are 1-based inclusive (the repository's rule); a locus with no coordinates (MIBiG's ``0..0``, "the whole record")
has ``start`` and ``end`` of ``None``.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

#: The version of the three file formats (in the manifest). A change of any field, name or meaning below bumps it, and the
#: pre-flight asks for ``funsuite setup --tools curated_bgc`` again.
SCHEMA_VERSION = "2"

#: MIBiG's three entry statuses. ``active`` entries may be donors of a curated label; ``retired`` and ``pending`` entries never
#: are (board decision 68, D-C3): they are a compound and structure dictionary and corroboration, with the reason shown.
STATUS_ACTIVE = "active"
STATUS_RETIRED = "retired"
STATUS_PENDING = "pending"

#: How a FunBGCs gene's position was obtained (:class:`FunbgcsGene.position_basis`): from the entry's GenBank record
#: (coordinates and strand), or only from the order of the entry's rows in ``proteins.csv`` (FBGC00801 onward have no GenBank
#: record: ``start``, ``end`` and ``strand`` are ``None``).
POSITION_GENBANK = "genbank"
POSITION_PROTEINS_CSV_ORDER = "proteins_csv_order"

#: The relations of a crosswalk row, strongest first (:data:`CROSSWALK_COLUMNS`).
RELATION_SAME_LOCUS = "same_locus"
RELATION_OVERLAPPING_LOCUS = "overlapping_locus"
RELATION_PARTIAL_OVERLAP = "partial_overlap"
RELATIONS: tuple[str, ...] = (RELATION_SAME_LOCUS, RELATION_OVERLAPPING_LOCUS, RELATION_PARTIAL_OVERLAP)
#: How a crosswalk row was made (``basis``): a DIAMOND search of the two protein sets.
BASIS_PROTEIN_SEARCH = "protein_search"


def _tuple(values: Iterable[Any] | None) -> tuple[Any, ...]:
    return tuple(values) if values else ()


def _clean(record: dict[str, Any]) -> dict[str, Any]:
    """``record`` without its ``None`` values and empty lists, dicts and strings (the "records nothing" of the module docstring)."""
    return {key: value for key, value in record.items() if value is not None and value != [] and value != {}}


def _extra(data: Mapping[str, Any], known: Iterable[str]) -> dict[str, Any]:
    names = set(known)
    return {key: value for key, value in data.items() if key not in names}


def dump_json_line(record: Mapping[str, Any]) -> str:
    """One JSON line of a table: sorted keys, compact separators, non-ASCII kept, so the same records are the same bytes."""
    return json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


# --------------------------------------------------------------------------------------------------------------------
# MIBiG


@dataclass(frozen=True)
class Evidence:
    """One piece of evidence as MIBiG records it: its method (the schema's own words, e.g. ``Knock-out studies``,
    ``Heterologous expression``, ``Enzymatic assays``), free-text details and the references (``doi:...``, ``pubmed:...``)."""

    method: str | None = None
    details: str | None = None
    references: tuple[str, ...] = ()
    extra: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Evidence:
        return cls(
            data.get("method"),
            data.get("details") or None,
            _tuple(data.get("references")),
            _extra(data, ("method", "details", "references")),
        )

    def to_dict(self) -> dict[str, Any]:
        return _clean({**self.extra, "method": self.method, "details": self.details, "references": list(self.references)})


def _evidence(items: Iterable[Mapping[str, Any]] | None) -> tuple[Evidence, ...]:
    return tuple(Evidence.from_dict(item) for item in items or ())


@dataclass(frozen=True)
class Locus:
    """One locus of an entry: the nucleotide record (``accession``, with its version where MIBiG gave one), the span in it
    (1-based inclusive; ``None`` and ``None``: MIBiG gave no coordinates, the whole record) and the evidence that this region
    makes the compound. MIBiG's evidence methods are curated per locus; for fungi most loci record none (a curation gap, never
    a veto: board decision 68, D-C7)."""

    accession: str
    start: int | None = None
    end: int | None = None
    evidence: tuple[Evidence, ...] = ()
    draft_genome: bool | None = None
    extra: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Locus:
        return cls(
            data["accession"],
            data.get("start"),
            data.get("end"),
            _evidence(data.get("evidence")),
            data.get("draft_genome"),
            _extra(data, ("accession", "start", "end", "evidence", "draft_genome")),
        )

    def to_dict(self) -> dict[str, Any]:
        record: dict[str, Any] = {**self.extra, "accession": self.accession, "evidence": [e.to_dict() for e in self.evidence]}
        record.update({"start": self.start, "end": self.end, "draft_genome": self.draft_genome})
        return _clean(record)

    @property
    def whole_record(self) -> bool:
        return self.start is None and self.end is None


@dataclass(frozen=True)
class Bioactivity:
    """A bioactivity MIBiG curated for a compound (``name`` from MIBiG's list, ``observed`` false for a tested-and-absent
    activity, the assays and the references)."""

    name: str
    observed: bool | None = None
    references: tuple[str, ...] = ()
    assays: tuple[Mapping[str, Any], ...] = ()
    extra: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Bioactivity:
        return cls(
            data["name"],
            data.get("observed"),
            _tuple(data.get("references")),
            _tuple(data.get("assays")),
            _extra(data, ("name", "observed", "references", "assays")),
        )

    def to_dict(self) -> dict[str, Any]:
        return _clean(
            {**self.extra, "name": self.name, "observed": self.observed, "references": list(self.references), "assays": [dict(a) for a in self.assays]}
        )


@dataclass(frozen=True)
class Compound:
    """One compound of an entry with every field MIBiG's schema has: the name, the SMILES (``structure``; ``None`` where MIBiG
    records none, ``partial_structure`` true where it records a fragment), formula and mass, the database ids
    (``npatlas:NPA017485``, ``pubchem:6223``), curated ``classes``, ``moieties``, ``bioactivities`` and the evidence of the
    structure. A cluster may list several compounds and MIBiG records no product role: none is a headline (D-C5)."""

    name: str
    structure: str | None = None
    partial_structure: bool | None = None
    formula: str | None = None
    mass: float | None = None
    cyclic: bool | None = None
    database_ids: tuple[str, ...] = ()
    synonyms: tuple[str, ...] = ()
    classes: tuple[str, ...] = ()
    moieties: tuple[Any, ...] = ()
    bioactivities: tuple[Bioactivity, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    extra: Mapping[str, Any] = field(default_factory=dict)

    _KNOWN = (
        "name",
        "structure",
        "partial_structure",
        "formula",
        "mass",
        "cyclic",
        "database_ids",
        "synonyms",
        "classes",
        "moieties",
        "bioactivities",
        "evidence",
    )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Compound:
        return cls(
            data["name"],
            data.get("structure") or None,
            data.get("partial_structure"),
            data.get("formula") or None,
            data.get("mass"),
            data.get("cyclic"),
            _tuple(data.get("database_ids")),
            _tuple(data.get("synonyms")),
            _tuple(data.get("classes")),
            _tuple(data.get("moieties")),
            tuple(Bioactivity.from_dict(b) for b in data.get("bioactivities") or ()),
            _evidence(data.get("evidence")),
            _extra(data, cls._KNOWN),
        )

    def to_dict(self) -> dict[str, Any]:
        return _clean(
            {
                **self.extra,
                "name": self.name,
                "structure": self.structure,
                "partial_structure": self.partial_structure,
                "formula": self.formula,
                "mass": self.mass,
                "cyclic": self.cyclic,
                "database_ids": list(self.database_ids),
                "synonyms": list(self.synonyms),
                "classes": list(self.classes),
                "moieties": list(self.moieties),
                "bioactivities": [b.to_dict() for b in self.bioactivities],
                "evidence": [e.to_dict() for e in self.evidence],
            }
        )

    def database_id(self, database: str) -> str | None:
        """The first id of ``database`` (the part before the colon: ``pubchem``, ``npatlas``, ``chembl`` ...), or ``None``."""
        prefix = f"{database}:"
        return next((item[len(prefix) :] for item in self.database_ids if item.startswith(prefix)), None)


@dataclass(frozen=True)
class GeneFunction:
    """A function MIBiG assigns to a gene (``name`` is the schema's category, e.g. ``Biosynthetic``, ``Regulation``,
    ``Transport``; ``details`` the free text) with its evidence."""

    name: str
    details: str | None = None
    evidence: tuple[Evidence, ...] = ()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> GeneFunction:
        return cls(data["name"], data.get("details") or None, _evidence(data.get("evidence")))

    def to_dict(self) -> dict[str, Any]:
        return _clean({"name": self.name, "details": self.details, "evidence": [e.to_dict() for e in self.evidence]})


@dataclass(frozen=True)
class GeneAnnotation:
    """MIBiG's curation of one gene (``genes.annotations``): its id (a protein accession or the entry's own gene id), name,
    product and functions with evidence. Only 969 of the 3,173 entries curate genes."""

    id: str
    name: str | None = None
    product: str | None = None
    functions: tuple[GeneFunction, ...] = ()
    extra: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> GeneAnnotation:
        return cls(
            data["id"],
            data.get("name") or None,
            data.get("product") or None,
            tuple(GeneFunction.from_dict(f) for f in data.get("functions") or ()),
            _extra(data, ("id", "name", "product", "functions")),
        )

    def to_dict(self) -> dict[str, Any]:
        return _clean({**self.extra, "id": self.id, "name": self.name, "product": self.product, "functions": [f.to_dict() for f in self.functions]})


@dataclass(frozen=True)
class Substrate:
    """A substrate MIBiG records for an adenylation (or acyltransferase) domain of a module, with the evidence methods of the
    domain's record (:func:`a_domain_substrates`)."""

    module: str | None
    gene: str | None
    name: str
    structure: str | None
    proteinogenic: bool | None
    evidence_methods: tuple[str, ...]
    references: tuple[str, ...]


@dataclass(frozen=True)
class Biosynthesis:
    """The biosynthesis section of an entry: the classes, the modules (with the domains MIBiG curated, the substrates of A
    domains and their evidence), the paths and the operons. Kept as the schema writes them (tuples of mappings), because the
    sub-structures are many and each is read by one card (:func:`a_domain_substrates` is the one reader built so far)."""

    classes: tuple[Mapping[str, Any], ...] = ()
    modules: tuple[Mapping[str, Any], ...] = ()
    paths: tuple[Mapping[str, Any], ...] = ()
    operons: tuple[Mapping[str, Any], ...] = ()
    extra: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Biosynthesis:
        return cls(
            _tuple(data.get("classes")),
            _tuple(data.get("modules")),
            _tuple(data.get("paths")),
            _tuple(data.get("operons")),
            _extra(data, ("classes", "modules", "paths", "operons")),
        )

    def to_dict(self) -> dict[str, Any]:
        return _clean(
            {
                **self.extra,
                "classes": [dict(c) for c in self.classes],
                "modules": [dict(m) for m in self.modules],
                "paths": [dict(p) for p in self.paths],
                "operons": [dict(o) for o in self.operons],
            }
        )


def a_domain_substrates(biosynthesis: Biosynthesis) -> tuple[Substrate, ...]:
    """The curated substrates of the adenylation domains of ``biosynthesis`` (``modules[].a_domain.substrates``), in module
    order. The evidence methods are those of the domain's own ``evidence`` (MIBiG's words, e.g. ``Structure-based inference``);
    a domain with none records none."""
    found: list[Substrate] = []
    for module in biosynthesis.modules:
        domain = module.get("a_domain") or {}
        methods = tuple(dict.fromkeys(str(e.get("method")) for e in domain.get("evidence") or () if e.get("method")))
        references = tuple(dict.fromkeys(str(r) for e in domain.get("evidence") or () for r in e.get("references") or ()))
        for substrate in domain.get("substrates") or ():
            found.append(
                Substrate(
                    module.get("name"),
                    domain.get("gene"),
                    str(substrate.get("name", "")),
                    substrate.get("structure") or None,
                    substrate.get("proteinogenic"),
                    methods,
                    references,
                )
            )
    return tuple(found)


@dataclass(frozen=True)
class MibigTaxon:
    """The producer organism of an entry as MIBiG gives it, resolved against the pinned NCBI Taxonomy
    (:mod:`funsuite_bgc_np.taxonomy`): the name and taxid as written, the current taxid (a merged taxid resolved; ``None``:
    deleted or unknown to the pinned dump), and whether Fungi (taxid 4751) is in the lineage."""

    name: str | None
    taxid: int | None
    taxid_current: int | None
    fungal: bool

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> MibigTaxon:
        return cls(data.get("name"), data.get("taxid"), data.get("taxid_current"), bool(data.get("fungal")))

    def to_dict(self) -> dict[str, Any]:
        record: dict[str, Any] = {"name": self.name, "taxid": self.taxid, "taxid_current": self.taxid_current}
        record = _clean(record)
        record["fungal"] = self.fungal
        return record


@dataclass(frozen=True)
class MibigEntry:
    """One MIBiG 5.0rc1 entry (a pre-release: every consumer says ``5.0rc1 (pre-release)``).

    ``donor`` is true for an active entry only: a retired or pending entry is never the basis of a curated label (board
    decision 68, D-C3), it is a compound and structure dictionary and corroboration, and ``retirement_reasons`` is shown with it.
    ``quality`` is kept as MIBiG writes it and is uninformative for fungi (``questionable`` for every fungal entry of 4.0 and
    5.0rc1): it never gates anything. ``proteins`` are the reference ids (``<accession>:<protein id>``) that the installed
    ``refhits`` database ``mibig`` holds for the entry (the active fungal entries only: a retired entry has none, and
    ``protein_source`` says where an entry's proteins came from)."""

    accession: str
    version: str
    status: str
    taxon: MibigTaxon
    completeness: str | None = None
    quality: str | None = None
    retirement_reasons: tuple[str, ...] = ()
    see_also: tuple[str, ...] = ()
    comment: str | None = None
    legacy_references: tuple[str, ...] = ()
    loci: tuple[Locus, ...] = ()
    biosynthesis: Biosynthesis = field(default_factory=Biosynthesis)
    compounds: tuple[Compound, ...] = ()
    gene_annotations: tuple[GeneAnnotation, ...] = ()
    genes_to_add: tuple[Mapping[str, Any], ...] = ()
    genes_to_delete: tuple[Mapping[str, Any], ...] = ()
    proteins: tuple[str, ...] = ()
    protein_source: str | None = None
    #: Where each protein lies in the entry's cluster (T625; a pinned column built at setup from the KnownClusterBlast 5.0 build, ``mibig_positions``): ``{"id": <reference id>,
    #: "start", "end", "strand", "order"}`` (1-based inclusive in the reference cluster's frame, ``strand`` 1 / -1, ``order`` the place by start), empty where the entry has none.
    protein_positions: tuple[Mapping[str, Any], ...] = ()
    position_basis: str | None = None
    extra: Mapping[str, Any] = field(default_factory=dict)

    _KNOWN = (
        "accession",
        "version",
        "status",
        "donor",
        "taxon",
        "completeness",
        "quality",
        "retirement_reasons",
        "see_also",
        "comment",
        "legacy_references",
        "loci",
        "biosynthesis",
        "compounds",
        "gene_annotations",
        "genes_to_add",
        "genes_to_delete",
        "proteins",
        "protein_source",
        "protein_positions",
        "position_basis",
    )

    @property
    def donor(self) -> bool:
        return self.status == STATUS_ACTIVE

    @property
    def fungal(self) -> bool:
        return self.taxon.fungal

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> MibigEntry:
        return cls(
            data["accession"],
            str(data["version"]),
            data["status"],
            MibigTaxon.from_dict(data.get("taxon") or {}),
            data.get("completeness"),
            data.get("quality"),
            _tuple(data.get("retirement_reasons")),
            _tuple(data.get("see_also")),
            data.get("comment") or None,
            _tuple(data.get("legacy_references")),
            tuple(Locus.from_dict(item) for item in data.get("loci") or ()),
            Biosynthesis.from_dict(data.get("biosynthesis") or {}),
            tuple(Compound.from_dict(item) for item in data.get("compounds") or ()),
            tuple(GeneAnnotation.from_dict(item) for item in data.get("gene_annotations") or ()),
            _tuple(data.get("genes_to_add")),
            _tuple(data.get("genes_to_delete")),
            _tuple(data.get("proteins")),
            data.get("protein_source"),
            _tuple(data.get("protein_positions")),
            data.get("position_basis"),
            _extra(data, cls._KNOWN),
        )

    def to_dict(self) -> dict[str, Any]:
        record = _clean(
            {
                **self.extra,
                "accession": self.accession,
                "version": self.version,
                "status": self.status,
                "completeness": self.completeness,
                "quality": self.quality,
                "retirement_reasons": list(self.retirement_reasons),
                "see_also": list(self.see_also),
                "comment": self.comment,
                "legacy_references": list(self.legacy_references),
                "loci": [locus.to_dict() for locus in self.loci],
                "biosynthesis": self.biosynthesis.to_dict(),
                "compounds": [c.to_dict() for c in self.compounds],
                "gene_annotations": [g.to_dict() for g in self.gene_annotations],
                "genes_to_add": [dict(g) for g in self.genes_to_add],
                "genes_to_delete": [dict(g) for g in self.genes_to_delete],
                "proteins": list(self.proteins),
                "protein_source": self.protein_source,
                "protein_positions": [dict(p) for p in self.protein_positions],
                "position_basis": self.position_basis,
            }
        )
        record["taxon"] = self.taxon.to_dict()
        record["donor"] = self.donor
        return record


# --------------------------------------------------------------------------------------------------------------------
# FunBGCs


@dataclass(frozen=True)
class FunbgcsGene:
    """One gene of a FunBGCs entry, in the order of the entry's rows in ``proteins.csv`` (which is the GenBank record's CDS
    order for every entry that has one).

    ``prot_id`` is the ``PROT######`` id of ``proteins.csv`` (the reference id in the ``refhits`` database ``funbgcs``),
    ``name`` the curated protein name, ``gene`` the symbol the GenBank record gives (``/gene``; ``None`` where it has none or
    the entry has no record), ``ncbi_protein_id`` the NCBI ``protein_id`` (96 % of the genes of the GenBank records have one).
    ``start`` / ``end`` / ``strand`` are 1-based inclusive in the entry's own GenBank record (the cluster, not a genome; a
    gene with exons spans the first to the last, ``exons`` lists them), ``None`` where ``position_basis`` is
    ``proteins_csv_order``. ``sequence_key`` is the sequence key (:func:`~funsuite_bgc_np.annotation_contract.sequence_key`) of
    the ``proteins.csv`` sequence, the one the ``refhits`` search uses (``None`` for the two proteins whose sequence holds an
    internal stop, FBGC00234's PROT002223 and FBGC00491's PROT003826: ``refhits`` leaves them out, so they match nothing);
    ``genbank_sequence_key`` that of the GenBank translation, and ``translation_agrees`` says whether the two are the same protein
    (six genes of three entries are not: the match to the GenBank record is by position, and the divergence is in the manifest)."""

    order: int
    prot_id: str
    name: str | None
    position_basis: str
    gene: str | None = None
    label: str | None = None
    locus_tag: str | None = None
    genbank_product: str | None = None
    ncbi_protein_id: str | None = None
    start: int | None = None
    end: int | None = None
    strand: int | None = None
    exons: tuple[tuple[int, int], ...] = ()
    pseudogene: bool | None = None
    length: int | None = None
    sequence_key: str | None = None
    genbank_sequence_key: str | None = None
    translation_agrees: bool | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> FunbgcsGene:
        return cls(
            data["order"],
            data["prot_id"],
            data.get("name"),
            data["position_basis"],
            data.get("gene"),
            data.get("label"),
            data.get("locus_tag"),
            data.get("genbank_product"),
            data.get("ncbi_protein_id"),
            data.get("start"),
            data.get("end"),
            data.get("strand"),
            tuple((int(a), int(b)) for a, b in data.get("exons") or ()),
            data.get("pseudogene"),
            data.get("length"),
            data.get("sequence_key"),
            data.get("genbank_sequence_key"),
            data.get("translation_agrees"),
        )

    def to_dict(self) -> dict[str, Any]:
        record: dict[str, Any] = {
            "order": self.order,
            "prot_id": self.prot_id,
            "name": self.name,
            "position_basis": self.position_basis,
            "gene": self.gene,
            "label": self.label,
            "locus_tag": self.locus_tag,
            "genbank_product": self.genbank_product,
            "ncbi_protein_id": self.ncbi_protein_id,
            "start": self.start,
            "end": self.end,
            "strand": self.strand,
            "exons": [list(exon) for exon in self.exons],
            "pseudogene": self.pseudogene,
            "length": self.length,
            "sequence_key": self.sequence_key,
            "genbank_sequence_key": self.genbank_sequence_key,
            "translation_agrees": self.translation_agrees,
        }
        return _clean(record)


@dataclass(frozen=True)
class FunbgcsCluster:
    """One FBGC entry of FunBGCs (Tang and Matsuda 2024), joined from the ``proteins.csv`` of the ``refhits`` pin (the
    proteins, curated names, organism and metabolite), the entry's GenBank record of ``ydmatsd/funbgcex-data`` (positions, gene
    symbols, the NCBI taxon id; 800 entries) and ``fungal_BGCs.xlsx`` (the representative metabolite, the primary reference;
    FBGC00001-FBGC00802).

    ``taxid`` is the ``taxon:`` ``db_xref`` of the GenBank record as written (``None`` where the record has none, and for every
    entry without a record: FunBGCs gives no taxon id there and none is guessed from the organism's name), ``taxid_current`` its
    resolution against the pinned NCBI Taxonomy. ``pmid`` and ``doi`` are the primary reference. ``position_basis`` is
    ``genbank`` or ``proteins_csv_order`` and equals every gene's."""

    fbgc_id: str
    organism: str | None
    metabolite: str | None
    position_basis: str
    genes: tuple[FunbgcsGene, ...] = ()
    taxid: int | None = None
    taxid_current: int | None = None
    taxon_organism: str | None = None
    representative_metabolite: str | None = None
    curated_table_organism: str | None = None
    pmid: str | None = None
    doi: str | None = None
    record_length: int | None = None
    gene_count: int | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> FunbgcsCluster:
        return cls(
            data["fbgc_id"],
            data.get("organism"),
            data.get("metabolite"),
            data["position_basis"],
            tuple(FunbgcsGene.from_dict(g) for g in data.get("genes") or ()),
            data.get("taxid"),
            data.get("taxid_current"),
            data.get("taxon_organism"),
            data.get("representative_metabolite"),
            data.get("curated_table_organism"),
            data.get("pmid"),
            data.get("doi"),
            data.get("record_length"),
            data.get("gene_count"),
        )

    def to_dict(self) -> dict[str, Any]:
        record = _clean(
            {
                "fbgc_id": self.fbgc_id,
                "organism": self.organism,
                "metabolite": self.metabolite,
                "position_basis": self.position_basis,
                "genes": [g.to_dict() for g in self.genes],
                "taxid": self.taxid,
                "taxid_current": self.taxid_current,
                "taxon_organism": self.taxon_organism,
                "representative_metabolite": self.representative_metabolite,
                "curated_table_organism": self.curated_table_organism,
                "pmid": self.pmid,
                "doi": self.doi,
                "record_length": self.record_length,
                "gene_count": self.gene_count,
            }
        )
        return record


# --------------------------------------------------------------------------------------------------------------------
# The crosswalk

#: The columns of ``crosswalk.tsv``, in order.
CROSSWALK_COLUMNS: tuple[str, ...] = (
    "funbgcs_entry",
    "mibig_entry",
    "mibig_status",
    "rank",
    "relation",
    "shared_genes",
    "funbgcs_genes",
    "mibig_genes",
    "fraction_of_funbgcs",
    "fraction_of_mibig",
    "mean_identity",
    "basis",
)


@dataclass(frozen=True)
class CrosswalkRow:
    """One FunBGCs entry and one MIBiG entry that share at least one protein (a DIAMOND hit at 95 % identity or more with both
    coverages of 90 % or more, matched one to one: no protein is counted twice in a pair).

    ``rank`` is the MIBiG entry's place among the FunBGCs entry's partners (1: the most shared genes, then the larger fraction,
    then the accession), ``shared_genes`` the size of the one-to-one matching, ``funbgcs_genes`` and ``mibig_genes`` the proteins
    each entry holds in the ``refhits`` databases, ``fraction_of_*`` the shared share of each, ``mean_identity`` the mean
    percent identity of the matched pairs. ``relation`` is ``same_locus`` (at least 0.80 of both entries), ``overlapping_locus``
    (at least 0.50 of either) or ``partial_overlap``. A fusion or supercluster appears as several rows of one FunBGCs entry
    (FBGC00287: BGC0001067 and BGC0001037). ``mibig_status`` is ``active`` (the proteins are ``refhits``' ``mibig`` database) or, since
    T609, ``retired`` (the proteins translated from NCBI into the ``mibig_retired`` database: a dictionary and corroboration partner
    only, ``donor: false``, ranked beside the active ones); a retired entry with no protein has no row, which is not the same as no
    counterpart."""

    funbgcs_entry: str
    mibig_entry: str
    mibig_status: str
    rank: int
    relation: str
    shared_genes: int
    funbgcs_genes: int
    mibig_genes: int
    fraction_of_funbgcs: float
    fraction_of_mibig: float
    mean_identity: float
    basis: str = BASIS_PROTEIN_SEARCH

    @classmethod
    def from_row(cls, row: Mapping[str, str]) -> CrosswalkRow:
        return cls(
            row["funbgcs_entry"],
            row["mibig_entry"],
            row["mibig_status"],
            int(row["rank"]),
            row["relation"],
            int(row["shared_genes"]),
            int(row["funbgcs_genes"]),
            int(row["mibig_genes"]),
            float(row["fraction_of_funbgcs"]),
            float(row["fraction_of_mibig"]),
            float(row["mean_identity"]),
            row["basis"],
        )

    def to_row(self) -> dict[str, str]:
        return {
            "funbgcs_entry": self.funbgcs_entry,
            "mibig_entry": self.mibig_entry,
            "mibig_status": self.mibig_status,
            "rank": str(self.rank),
            "relation": self.relation,
            "shared_genes": str(self.shared_genes),
            "funbgcs_genes": str(self.funbgcs_genes),
            "mibig_genes": str(self.mibig_genes),
            "fraction_of_funbgcs": f"{self.fraction_of_funbgcs:.4f}",
            "fraction_of_mibig": f"{self.fraction_of_mibig:.4f}",
            "mean_identity": f"{self.mean_identity:.2f}",
            "basis": self.basis,
        }


# --------------------------------------------------------------------------------------------------------------------
# The compound structure table (T597)

#: Where a compound's structure comes from (``CuratedCompound.structure_source``), in the order they are preferred (board decision 68,
#: D-C3 and D-C4): MIBiG's own SMILES of an ACTIVE entry; a SMILES of a RETIRED entry (a dictionary and corroboration, never the only
#: basis of a label); the structure behind a PubChem CID that MIBiG records for the compound; the structure of the one skeleton a
#: PubChem search by NAME finds; ``none``, with a ``reason``.
SOURCE_MIBIG = "mibig"
SOURCE_MIBIG_RETIRED = "mibig_retired"
SOURCE_PUBCHEM_CID = "pubchem_cid"
SOURCE_PUBCHEM_NAME = "pubchem_name"
SOURCE_NONE = "none"
STRUCTURE_SOURCES: tuple[str, ...] = (SOURCE_MIBIG, SOURCE_MIBIG_RETIRED, SOURCE_PUBCHEM_CID, SOURCE_PUBCHEM_NAME, SOURCE_NONE)

#: How two structures of one compound compare (``CompoundConflict.agreement``): the same first block of the InChIKey and another second
#: block (the same connectivity, a different stereochemistry or isotope layer), or another first block (a different structure).
AGREEMENT_SAME_SKELETON = "same_skeleton"
AGREEMENT_DIFFERENT = "different_structure"
AGREEMENTS: tuple[str, ...] = (AGREEMENT_SAME_SKELETON, AGREEMENT_DIFFERENT)

#: The columns of ``compounds.tsv``, in order. The cells that hold a list are JSON arrays (``["a","b"]``; ``[]`` for none), the others
#: text; a boolean is ``true`` or ``false``; a value the source does not give is empty.
COMPOUND_COLUMNS: tuple[str, ...] = (
    "compound_key",
    "name",
    "synonyms",
    "structure_source",
    "smiles",
    "inchi",
    "inchikey",
    "formula",
    "monoisotopic_mass",
    "pubchem_cid",
    "sources",
    "database_ids",
    "reason",
    "structure_conflict",
    "stereo_discrepancy",
    "notes",
)

#: The columns of ``compound_conflicts.tsv``, in order.
CONFLICT_COLUMNS: tuple[str, ...] = (
    "compound_key",
    "name",
    "agreement",
    "structure_conflict",
    "chosen_source",
    "chosen_accessions",
    "chosen_smiles",
    "chosen_inchikey",
    "chosen_formula",
    "other_source",
    "other_accessions",
    "other_smiles",
    "other_inchikey",
    "other_formula",
    "formula_agree",
    "skeleton_agree",
    "morgan2_tanimoto",
)


def _json_list(values: Iterable[Any]) -> str:
    return json.dumps(list(values), ensure_ascii=False, separators=(",", ":"))


def _bool_text(value: bool) -> str:
    return "true" if value else "false"


def _cell(value: Any) -> str:
    return "" if value is None else str(value)


def _check_cell(value: str, column: str) -> str:
    if "\t" in value or "\n" in value or "\r" in value:
        raise ValueError(f"a {column} value holds a tab or a line break: {value!r}")
    return value


@dataclass(frozen=True)
class CuratedCompound:
    """One distinct curated compound of the structure table: every compound name MIBiG (active and retired fungal entries) and
    FunBGCs record, one row per ``compound_key`` (the name, whitespace-normalised and case-folded: :func:`~funsuite_bgc_np.curated_bgc.compounds.name_key`).

    ``structure_source`` says where ``smiles`` comes from (:data:`STRUCTURE_SOURCES`; ``none``: no structure, ``reason`` says why:
    a name rule, PubChem found no compound or more than one skeleton, ...). ``smiles`` is RDKit's canonical isomeric SMILES of the
    source's structure and ``inchi``, ``inchikey``, ``formula`` and ``monoisotopic_mass`` are RDKit's, never typed or taken from a
    database. ``pubchem_cid`` is the PubChem record behind a ``pubchem_*`` structure, else the CID MIBiG records for the compound.
    ``sources`` are the entries that name the compound (``mibig:BGC0003307``, ``mibig_retired:BGC0000361``, ``funbgcs:FBGC00058``),
    ``database_ids`` MIBiG's identifiers for it (``npatlas:...``, ``pubchem:...``) and ``synonyms`` the other names it goes by.
    ``structure_conflict`` is true when another source's structure has a different skeleton (a row of ``compound_conflicts.tsv``
    says which), ``stereo_discrepancy`` when one has the same skeleton and another stereochemistry; neither is resolved silently:
    the structure kept is the one the order of :data:`STRUCTURE_SOURCES` gives, shown with the disagreement. ``notes`` are the other
    things a reader should know (a CID whose structure RDKit cannot read, ...).

    A structure is a curated claim, not a measurement: MIBiG records errors too (phomopsin A is stored there as C18H24O5, the
    compound PubChem holds under that name is C36H45ClN6O12)."""

    compound_key: str
    name: str
    synonyms: tuple[str, ...] = ()
    structure_source: str = SOURCE_NONE
    smiles: str | None = None
    inchi: str | None = None
    inchikey: str | None = None
    formula: str | None = None
    monoisotopic_mass: float | None = None
    pubchem_cid: int | None = None
    sources: tuple[str, ...] = ()
    database_ids: tuple[str, ...] = ()
    reason: str | None = None
    structure_conflict: bool = False
    stereo_discrepancy: bool = False
    notes: tuple[str, ...] = ()

    @property
    def has_structure(self) -> bool:
        return self.structure_source != SOURCE_NONE

    @property
    def skeleton(self) -> str | None:
        """The first block of the InChIKey (the connectivity)."""
        return self.inchikey.split("-")[0] if self.inchikey else None

    @classmethod
    def from_row(cls, row: Mapping[str, str]) -> CuratedCompound:
        mass = row.get("monoisotopic_mass") or ""
        cid = row.get("pubchem_cid") or ""
        return cls(
            compound_key=row["compound_key"],
            name=row["name"],
            synonyms=tuple(json.loads(row["synonyms"] or "[]")),
            structure_source=row["structure_source"],
            smiles=row["smiles"] or None,
            inchi=row["inchi"] or None,
            inchikey=row["inchikey"] or None,
            formula=row["formula"] or None,
            monoisotopic_mass=float(mass) if mass else None,
            pubchem_cid=int(cid) if cid else None,
            sources=tuple(json.loads(row["sources"] or "[]")),
            database_ids=tuple(json.loads(row["database_ids"] or "[]")),
            reason=row["reason"] or None,
            structure_conflict=row["structure_conflict"] == "true",
            stereo_discrepancy=row["stereo_discrepancy"] == "true",
            notes=tuple(json.loads(row["notes"] or "[]")),
        )

    def to_row(self) -> dict[str, str]:
        row = {
            "compound_key": self.compound_key,
            "name": self.name,
            "synonyms": _json_list(self.synonyms),
            "structure_source": self.structure_source,
            "smiles": _cell(self.smiles),
            "inchi": _cell(self.inchi),
            "inchikey": _cell(self.inchikey),
            "formula": _cell(self.formula),
            "monoisotopic_mass": "" if self.monoisotopic_mass is None else f"{self.monoisotopic_mass:.6f}",
            "pubchem_cid": _cell(self.pubchem_cid),
            "sources": _json_list(self.sources),
            "database_ids": _json_list(self.database_ids),
            "reason": _cell(self.reason),
            "structure_conflict": _bool_text(self.structure_conflict),
            "stereo_discrepancy": _bool_text(self.stereo_discrepancy),
            "notes": _json_list(self.notes),
        }
        return {column: _check_cell(value, column) for column, value in row.items()}


@dataclass(frozen=True)
class CompoundConflict:
    """Two sources that give a structure for the same compound and do not agree on all of it: the structure kept for the compound
    (``chosen_*``) and another source's (``other_*``), with the formulae, whether the skeleton (the first block of the InChIKey) is the
    same and the Morgan fingerprint (radius 2, 2,048 bits) Tanimoto similarity. ``agreement`` is ``same_skeleton`` (another
    stereochemistry) or ``different_structure``; only the latter sets ``structure_conflict`` on the compound.

    The sources are ``mibig`` (an active entry), ``mibig_retired``, ``pubchem_cid`` (the structure behind a CID MIBiG records) and
    ``pubchem_name`` (the one skeleton a PubChem search by name finds); ``*_accessions`` are the MIBiG entries or the CID. The table
    is also a list of discrepancies for MIBiG's curators."""

    compound_key: str
    name: str
    agreement: str
    structure_conflict: bool
    chosen_source: str
    chosen_accessions: tuple[str, ...]
    chosen_smiles: str
    chosen_inchikey: str
    chosen_formula: str
    other_source: str
    other_accessions: tuple[str, ...]
    other_smiles: str
    other_inchikey: str
    other_formula: str
    formula_agree: bool
    skeleton_agree: bool
    morgan2_tanimoto: float

    @classmethod
    def from_row(cls, row: Mapping[str, str]) -> CompoundConflict:
        return cls(
            compound_key=row["compound_key"],
            name=row["name"],
            agreement=row["agreement"],
            structure_conflict=row["structure_conflict"] == "true",
            chosen_source=row["chosen_source"],
            chosen_accessions=tuple(json.loads(row["chosen_accessions"] or "[]")),
            chosen_smiles=row["chosen_smiles"],
            chosen_inchikey=row["chosen_inchikey"],
            chosen_formula=row["chosen_formula"],
            other_source=row["other_source"],
            other_accessions=tuple(json.loads(row["other_accessions"] or "[]")),
            other_smiles=row["other_smiles"],
            other_inchikey=row["other_inchikey"],
            other_formula=row["other_formula"],
            formula_agree=row["formula_agree"] == "true",
            skeleton_agree=row["skeleton_agree"] == "true",
            morgan2_tanimoto=float(row["morgan2_tanimoto"]),
        )

    def to_row(self) -> dict[str, str]:
        row = {
            "compound_key": self.compound_key,
            "name": self.name,
            "agreement": self.agreement,
            "structure_conflict": _bool_text(self.structure_conflict),
            "chosen_source": self.chosen_source,
            "chosen_accessions": _json_list(self.chosen_accessions),
            "chosen_smiles": self.chosen_smiles,
            "chosen_inchikey": self.chosen_inchikey,
            "chosen_formula": self.chosen_formula,
            "other_source": self.other_source,
            "other_accessions": _json_list(self.other_accessions),
            "other_smiles": self.other_smiles,
            "other_inchikey": self.other_inchikey,
            "other_formula": self.other_formula,
            "formula_agree": _bool_text(self.formula_agree),
            "skeleton_agree": _bool_text(self.skeleton_agree),
            "morgan2_tanimoto": f"{self.morgan2_tanimoto:.4f}",
        }
        return {column: _check_cell(value, column) for column, value in row.items()}


def table_text(columns: tuple[str, ...], rows: Iterable[Mapping[str, str]]) -> str:
    """The text of a ``.tsv`` table of this package: the header and one line per row, in the order given."""
    lines = ["\t".join(columns)]
    lines.extend("\t".join(row[column] for column in columns) for row in rows)
    return "\n".join(lines) + "\n"
