"""BGC Annotate (Step 2): the curated facts behind a curated match (T601, board decision 68 D-C5, curated pack 2026-10-30; spec ``docs/bgc_annotate.md`` §31.9).

A reliable match to a curated entry retrieves and stores what the entry curates: every compound (no "major" one: MIBiG records no product role and a cluster may list several), the
biosynthesis modules with their A-domain substrates and evidence, the function of each paired gene, the evidence of the locus and the references. Everything is READ from the installed
curated tables (``funsuite setup --tools curated_bgc``, T596 and T597) through the match's own one-to-one pairs (T599); nothing is searched, computed or invented, and a field the source does
not record is ``null`` or absent.

What is stored depends on the label (T600): **S1 and S2** store the full facts, **S3** stores the compounds' names and classes and MIBiG's biosynthesis classes only, **S4** stores nothing
(its compounds are not claimed). ``method`` ``funsuite-heuristic:curated-facts`` says it is a retrieval by accession, not an upstream tool's answer.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from ..consolidation.models import (
    CuratedBiosynthesis,
    CuratedBioactivity,
    CuratedEvidenceItem,
    CuratedGeneFunction,
    CuratedLocusEvidence,
    CuratedMappedGene,
    CuratedMatchCompound,
    CuratedMatchFacts,
    CuratedModule,
    CuratedModuleDomain,
    CuratedSourceFacts,
    heuristic_method,
)
from ..curated_bgc import STATUS_ACTIVE, CuratedCompound, MibigEntry, name_key
from ..curated_bgc.records import Evidence, FunbgcsCluster

FACTS_METHOD = heuristic_method("curated-facts")
#: The page of a MIBiG entry (the repository's own address pattern; FunBGCs has no page per entry, so none is recorded for it).
MIBIG_ENTRY_URL = "https://mibig.secondarymetabolites.org/repository/{accession}"
#: The module keys that hold one domain, in the order MIBiG writes them, and the keys that hold a list of them.
_DOMAIN_KEYS = ("ks_domain", "at_domain", "a_domain", "c_domain")
_DOMAIN_LISTS = (("modification_domains", "modification_domain"), ("carriers", "carrier"))
NOT_STORED = "not_stored"


def _text(value: Any) -> str:
    """MIBiG writes some names as text and some as a one-key mapping (``{"activity": "cytotoxic"}``)."""
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        return str(next(iter(value.values()), "")) if len(value) == 1 else json.dumps(dict(value), sort_keys=True, ensure_ascii=False)
    return str(value)


def _bare(protein_id: str) -> str:
    return protein_id.partition(":")[2] or protein_id


def _unique(values: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(values))


def evidence_items(items: Iterable[Evidence]) -> list[CuratedEvidenceItem]:
    return [CuratedEvidenceItem(method=e.method, details=e.details, references=list(e.references)) for e in items]


def _evidence_dicts(items: Iterable[Mapping[str, Any]] | None) -> list[CuratedEvidenceItem]:
    return [
        CuratedEvidenceItem(method=item.get("method"), details=item.get("details") or None, references=[str(r) for r in item.get("references") or ()])
        for item in items or ()
    ]


# ---------------------------------------------------------------------------------------------------------------------
# Compounds
# ---------------------------------------------------------------------------------------------------------------------


def compound_of(compound: CuratedCompound, entries: Sequence[MibigEntry]) -> CuratedMatchCompound:
    """The compound of T597's table with what the MIBiG entries that list it curate (classes, bioactivities, the methods that establish the structure)."""
    wanted = {name_key(compound.name), *(name_key(s) for s in compound.synonyms)}
    classes: list[str] = []
    bioactivities: dict[tuple[str, bool | None], CuratedBioactivity] = {}
    evidence: dict[tuple[str | None, str | None, tuple[str, ...]], CuratedEvidenceItem] = {}
    for entry in entries:
        for mine in entry.compounds:
            if name_key(mine.name) not in wanted and not ({name_key(s) for s in mine.synonyms} & wanted):
                continue
            classes += [_text(c) for c in mine.classes]
            for activity in mine.bioactivities:
                name = _text(activity.name)
                known = bioactivities.get((name, activity.observed))
                refs = _unique([*(known.references if known else []), *activity.references])
                bioactivities[(name, activity.observed)] = CuratedBioactivity(name=name, observed=activity.observed, references=refs)
            for item in evidence_items(mine.evidence):
                evidence.setdefault((item.method, item.details, tuple(item.references)), item)
    return CuratedMatchCompound(
        key=compound.compound_key,
        name=compound.name,
        inchikey=compound.inchikey,
        structure_source=compound.structure_source,
        sources=sorted({t for t in compound.sources}),
        synonyms=list(compound.synonyms),
        smiles=compound.smiles,
        formula=compound.formula,
        mass=compound.monoisotopic_mass,
        structure_conflict=compound.structure_conflict or None,
        stereo_discrepancy=compound.stereo_discrepancy or None,
        reason=compound.reason,
        database_ids=list(compound.database_ids),
        classes=_unique(classes),
        bioactivities=list(bioactivities.values()),
        evidence=list(evidence.values()),
    )


def merge_into(existing: CuratedMatchCompound, other: CuratedMatchCompound) -> CuratedMatchCompound:
    """Two sources name the same compound (one InChIKey): the union of what each curates, the structure of the first (T597 chose one structure per compound key)."""
    return existing.model_copy(
        update={
            "sources": sorted({*existing.sources, *other.sources}),
            "synonyms": _unique([*existing.synonyms, *other.synonyms]),
            "database_ids": _unique([*existing.database_ids, *other.database_ids]),
            "classes": _unique([*existing.classes, *other.classes]),
            "bioactivities": existing.bioactivities + [b for b in other.bioactivities if b not in existing.bioactivities],
            "evidence": existing.evidence + [e for e in other.evidence if e not in existing.evidence],
        }
    )


def shape_compounds(compounds: Sequence[CuratedMatchCompound], label: str) -> list[CuratedMatchCompound]:
    """What a label stores of the merged compounds: S1 and S2 every curated field, S3 names and classes only, S4 none (acceptance 3 of T601)."""
    if label in ("S1", "S2"):
        return list(compounds)
    if label == "S3":
        return [CuratedMatchCompound(key=c.key, name=c.name, structure_source=NOT_STORED, sources=list(c.sources), classes=list(c.classes)) for c in compounds]
    return []


def thin_compounds(compounds: Sequence[CuratedMatchCompound]) -> list[CuratedMatchCompound]:
    """The compounds of a BGC summary's copy of the best record: the identity of each compound and no more (the full record is the BGC-level row)."""
    return [
        CuratedMatchCompound(key=c.key, name=c.name, inchikey=c.inchikey, structure_source=c.structure_source, sources=list(c.sources), classes=list(c.classes)) for c in compounds
    ]


# ---------------------------------------------------------------------------------------------------------------------
# Biosynthesis, gene functions, sources
# ---------------------------------------------------------------------------------------------------------------------


class PairMap:
    """The match's one-to-one pairs of one entry: the entry's gene (bare protein id for MIBiG, ``PROT`` id for FunBGCs) to the BGC's gene."""

    def __init__(self, pairs: Iterable[Any], *, source: str) -> None:
        self.source = source
        self._map: dict[str, tuple[str, float | None]] = {}
        for pair in pairs:
            key = _bare(pair.reference) if source == "mibig" else pair.reference
            self._map.setdefault(key, (pair.query, pair.identity))

    def gene(self, gene_id: str) -> CuratedMappedGene:
        found = self._map.get(_bare(gene_id) if self.source == "mibig" else gene_id)
        if found is None:
            return CuratedMappedGene(gene=gene_id, query_locus=None, mapped=False)
        return CuratedMappedGene(gene=gene_id, query_locus=found[0], mapped=True, identity=round(found[1], 4) if found[1] is not None else None)

    def items(self) -> list[tuple[str, str, float | None]]:
        return [(gene, query, identity) for gene, (query, identity) in self._map.items()]


def _domain(kind: str, raw: Mapping[str, Any], pairs: PairMap) -> CuratedModuleDomain:
    substrates = [
        {key: value for key, value in {"name": s.get("name"), "smiles": s.get("structure") or None, "proteinogenic": s.get("proteinogenic")}.items() if value is not None}
        for s in raw.get("substrates") or ()
    ]
    inactive = raw.get("inactive")
    active = raw.get("active")
    if active is None and isinstance(inactive, bool):
        active = not inactive
    gene = raw.get("gene")
    return CuratedModuleDomain(
        kind=kind,
        type=raw.get("type"),
        subtype=raw.get("subtype") or None,
        gene=pairs.gene(str(gene)) if gene else None,
        active=active,
        substrates=substrates,
        evidence=_evidence_dicts(raw.get("evidence")),
        references=[str(r) for r in raw.get("references") or ()],
    )


def biosynthesis_of(entry: MibigEntry, pairs: PairMap, *, full: bool) -> CuratedBiosynthesis:
    """The biosynthesis section of a MIBiG entry (classes always; modules and paths for a full record), each gene mapped to the BGC through the match's pairs (``unpaired`` where none reaches it)."""
    section = entry.biosynthesis
    if not full:
        return CuratedBiosynthesis(entry=entry.accession, classes=[dict(c) for c in section.classes])
    modules: list[CuratedModule] = []
    for raw in section.modules:
        domains: list[CuratedModuleDomain] = []
        for key in _DOMAIN_KEYS:
            if isinstance(raw.get(key), Mapping):
                domains.append(_domain(key, raw[key], pairs))
        for key, kind in _DOMAIN_LISTS:
            domains += [_domain(kind, item, pairs) for item in raw.get(key) or () if isinstance(item, Mapping)]
        modules.append(
            CuratedModule(
                name=str(raw["name"]) if raw.get("name") is not None else None,
                type=raw.get("type"),
                active=raw.get("active"),
                genes=[pairs.gene(str(g)) for g in raw.get("genes") or ()],
                domains=domains,
            )
        )
    return CuratedBiosynthesis(entry=entry.accession, classes=[dict(c) for c in section.classes], modules=modules, paths=[dict(p) for p in section.paths])


def mibig_gene_functions(entry: MibigEntry, pairs: PairMap) -> list[CuratedGeneFunction]:
    """MIBiG's curation of each reference gene a pair reaches (``genes.annotations``: name, product, function categories with their evidence), in the order of the BGC's pairs."""
    by_id = {a.id: a for a in entry.gene_annotations}
    found: list[CuratedGeneFunction] = []
    for gene_id, _query, _identity in pairs.items():
        annotation = by_id.get(gene_id)
        if annotation is None:
            continue
        found.append(
            CuratedGeneFunction(
                source="mibig",
                accession=entry.accession,
                gene=pairs.gene(gene_id),
                name=annotation.name,
                product=annotation.product,
                functions=[f.name for f in annotation.functions],
                evidence=[item for f in annotation.functions for item in evidence_items(f.evidence)],
            )
        )
    return found


def funbgcs_gene_functions(cluster: FunbgcsCluster, pairs: PairMap) -> list[CuratedGeneFunction]:
    """FunBGCs' curated protein name of each reference gene a pair reaches (every gene of an entry has one); the GenBank product is kept beside it where it differs."""
    by_id = {g.prot_id: g for g in cluster.genes}
    found: list[CuratedGeneFunction] = []
    for gene_id, _query, _identity in pairs.items():
        gene = by_id.get(gene_id)
        if gene is None or not (gene.name or gene.genbank_product):
            continue
        found.append(
            CuratedGeneFunction(
                source="funbgcs",
                accession=cluster.fbgc_id,
                gene=pairs.gene(gene_id),
                name=gene.gene or gene.label,
                product=gene.name or gene.genbank_product,
            )
        )
    return found


def _references_of(value: Any) -> Iterable[str]:
    """Every ``references`` list inside a MIBiG structure (modules, domains, paths, compounds), however deep."""
    if isinstance(value, Mapping):
        for key, item in value.items():
            if key == "references" and isinstance(item, (list, tuple)):
                yield from (str(r) for r in item)
            else:
                yield from _references_of(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _references_of(item)


def mibig_source_facts(entry: MibigEntry) -> CuratedSourceFacts:
    entry_json = entry.to_dict()
    refs = sorted(
        set(entry.legacy_references)
        | set(_references_of({k: entry_json.get(k) for k in ("loci", "compounds", "gene_annotations", "biosynthesis")}))
    )
    return CuratedSourceFacts(
        source="mibig",
        accession=entry.accession,
        version=entry.version,
        status=entry.status,
        retirement_reasons=list(entry.retirement_reasons),
        organism=entry.taxon.name,
        taxid=entry.taxon.taxid_current or entry.taxon.taxid,
        quality=entry.quality,
        completeness=entry.completeness,
        locus_evidence=[
            CuratedLocusEvidence(accession=locus.accession, start=locus.start, end=locus.end, evidence=evidence_items(locus.evidence)) for locus in entry.loci
        ],
        references=refs,
        url=MIBIG_ENTRY_URL.format(accession=entry.accession),
    )


def funbgcs_source_facts(cluster: FunbgcsCluster) -> CuratedSourceFacts:
    refs = [f"pubmed:{cluster.pmid}"] if cluster.pmid else []
    if cluster.doi:
        refs.append(f"doi:{cluster.doi}")
    return CuratedSourceFacts(
        source="funbgcs",
        accession=cluster.fbgc_id,
        status=STATUS_ACTIVE,
        organism=cluster.taxon_organism or cluster.organism,
        taxid=cluster.taxid_current or cluster.taxid,
        references=refs,
        pmid=cluster.pmid,
        doi=cluster.doi,
    )


def build_facts(items: Sequence[Any], catalog: Any, label: str) -> CuratedMatchFacts | None:
    """The :class:`CuratedMatchFacts` of one consolidated record: ``items`` are its ``Judged`` source records (each with the candidate its pairs come from), ``label`` the record's label.

    ``None`` for S4. The biosynthesis comes from the MIBiG entry (FunBGCs records none), the gene functions from each source's own curation, the source facts from every entry of the record,
    a retired or pending MIBiG entry included (it is listed with its status and retirement reasons: it never decides, D-C3)."""
    if label not in ("S1", "S2", "S3"):
        return None
    full = label in ("S1", "S2")
    biosynthesis: CuratedBiosynthesis | None = None
    functions: list[CuratedGeneFunction] = []
    sources: list[CuratedSourceFacts] = []
    for judged in sorted(items, key=lambda j: (j.record.source != "mibig", j.record.accession)):
        record, candidate = judged.record, judged.candidate
        pairs = PairMap(candidate.pairs, source=record.source)
        if record.source == "mibig":
            entry = catalog.mibig.get(record.accession)
            if entry is None:
                continue
            biosynthesis = biosynthesis_of(entry, pairs, full=full)
            if full:
                functions += mibig_gene_functions(entry, pairs)
            sources.append(mibig_source_facts(entry))
        else:
            cluster = catalog.funbgcs.get(record.accession)
            if cluster is None:
                continue
            if full:
                functions += funbgcs_gene_functions(cluster, pairs)
            sources.append(funbgcs_source_facts(cluster))
    return CuratedMatchFacts(level="full" if full else "names_classes", biosynthesis=biosynthesis, gene_functions=functions, source_facts=sources, method=FACTS_METHOD)


def entries_of_compound(compound: CuratedCompound, catalog: Any) -> list[MibigEntry]:
    """The MIBiG entries (active or retired) a compound row of T597's table names in its ``sources``."""
    entries: list[MibigEntry] = []
    for tag in compound.sources:
        prefix, _, accession = tag.partition(":")
        if prefix in ("mibig", "mibig_retired") and accession in catalog.mibig:
            entries.append(catalog.mibig[accession])
    return entries


__all__ = [
    "FACTS_METHOD",
    "PairMap",
    "build_facts",
    "compound_of",
    "entries_of_compound",
    "merge_into",
    "shape_compounds",
    "thin_compounds",
]
