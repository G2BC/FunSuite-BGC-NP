"""``mibig_entries.jsonl``: every entry of the pinned MIBiG 5.0rc1 JSON archive as a :class:`~.records.MibigEntry` (T596).

The archive (``mibig_json_5.0rc1.tar.bz2``) is the one ``refhits`` pins (:data:`funsuite_bgc_np.refhits_db.MIBIG_JSON_5`): the
same bytes, checked by the same sha256. ``refhits`` keeps from it only the protein names, categories and compound *names* of the
active fungal entries; this table keeps what MIBiG curated about every entry: compounds with every field of the schema (SMILES,
formula, mass, database ids, curated classes, bioactivities, structure evidence), loci with their evidence methods and
references, the biosynthesis section (classes, modules with the A-domain substrates and their evidence, paths, operons), the
curated gene annotations, the retirement reasons and the ``see_also`` links. The changelog (contributor identifiers) is not kept.

Nothing is invented: a field the source does not record is left out; a field the package has no name for is kept in ``extra``.
The only values FunSuite adds are the entry's taxon resolved against the pinned NCBI Taxonomy (``taxon``: the current taxid and
whether Fungi is in the lineage) and the ``proteins`` the installed ``refhits`` database ``mibig`` holds for the entry.
"""

from __future__ import annotations

import json
import tarfile
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

from ..taxonomy import Taxonomy
from .records import (
    Biosynthesis,
    Compound,
    GeneAnnotation,
    Locus,
    MibigEntry,
    MibigTaxon,
    _extra,
)

#: NCBI taxid of Fungi (the scope of the fungal reference set; ``refhits_db.FUNGI_TAXID`` has the same value).
FUNGI_TAXID = 4751

#: The top-level keys of a MIBiG entry that this module names; the others reach ``MibigEntry.extra`` (``changelog`` is dropped:
#: it holds contributor identifiers and the dates of curation sessions, nothing a consumer reads).
_ENTRY_KEYS = (
    "accession",
    "version",
    "status",
    "completeness",
    "quality",
    "retirement_reasons",
    "see_also",
    "comment",
    "legacy_references",
    "loci",
    "biosynthesis",
    "compounds",
    "genes",
    "taxonomy",
    "changelog",
)
_DROPPED_KEYS = ("changelog",)
_COMPOUND_RENAMES = {"databaseIds": "database_ids"}


def iter_mibig_json(tar_path: Path) -> Iterator[dict[str, Any]]:
    """The entries of the MIBiG JSON archive, one dict each, in archive order; nothing is extracted to disk (the archive is
    data, never unpacked)."""
    with tarfile.open(tar_path, mode="r:*") as archive:
        for member in archive:
            if member.isfile() and member.name.endswith(".json"):
                handle = archive.extractfile(member)
                if handle is not None:
                    yield json.loads(handle.read())


def locus_span(start: int, end: int) -> tuple[int | None, int | None]:
    """``(start, end)`` of a MIBiG locus as the tables hold it: 1-based inclusive, ``(None, None)`` for the whole record
    (MIBiG writes ``0..0`` where it gave no coordinates; a start of 0 beside an end, which two entries of 5.0rc1 have, is the
    first base). The rule of :func:`funsuite_bgc_np.refhits_db._locus_span`; a span that is no span of bases is an error."""
    if start == 0 and end == 0:
        return None, None
    if end < 1 or start < 0 or end < max(start, 1):
        raise ValueError(f"MIBiG locus coordinates {start}..{end} are not a span of bases")
    return max(start, 1), end


def _locus(raw: Mapping[str, Any]) -> Locus:
    location = raw.get("location") or {}
    start, end = locus_span(int(location.get("from", 0)), int(location.get("to", 0)))
    data = {
        "accession": raw["accession"],
        "start": start,
        "end": end,
        "evidence": raw.get("evidence"),
        "draft_genome": raw.get("draft_genome"),
        **_extra(raw, ("accession", "location", "evidence", "draft_genome")),
    }
    return Locus.from_dict(data)


def _compound(raw: Mapping[str, Any]) -> Compound:
    return Compound.from_dict({_COMPOUND_RENAMES.get(key, key): value for key, value in raw.items()})


def _gene_function(raw: Mapping[str, Any]) -> dict[str, Any]:
    """One entry of MIBiG's ``genes.annotations[].functions``: ``{"function": {"name", "details"}, "evidence": [...]}``, where
    ``function`` is, in older entries, only the category's name."""
    function = raw.get("function")
    name, details = (function.get("name", ""), function.get("details", "")) if isinstance(function, dict) else (str(function), "")
    return {"name": name, "details": details, "evidence": raw.get("evidence"), **_extra(raw, ("function", "evidence"))}


def _gene_annotation(raw: Mapping[str, Any]) -> GeneAnnotation:
    return GeneAnnotation.from_dict({**raw, "functions": [_gene_function(item) for item in raw.get("functions") or ()]})


def resolve_taxon(raw: Mapping[str, Any] | None, taxonomy: Taxonomy) -> MibigTaxon:
    """The entry's organism and its place in the pinned NCBI Taxonomy: the name and taxid as MIBiG wrote them, the current taxid
    (a merged one resolved; ``None`` when the pinned dump does not resolve it) and whether Fungi is in the lineage."""
    raw = raw or {}
    taxid = raw.get("ncbiTaxId")
    if taxid is None:
        return MibigTaxon(raw.get("name"), None, None, False)
    lineage = taxonomy.lineage(taxid)
    fungal = any(node.taxid == FUNGI_TAXID for node in lineage.nodes)
    return MibigTaxon(raw.get("name"), int(taxid), lineage.taxid if lineage.found else None, fungal)


def entry_from_mibig(
    raw: Mapping[str, Any],
    taxonomy: Taxonomy,
    proteins: Sequence[str] = (),
    protein_source: str | None = None,
    positions: Sequence[Mapping[str, Any]] = (),
    position_basis: str | None = None,
) -> MibigEntry:
    """One :class:`MibigEntry` from the entry's JSON. ``proteins`` are the ids ``refhits`` holds for it (sorted here) and
    ``protein_source`` where they came from (``mibig_4.0_fasta`` or ``ncbi_nuccore``)."""
    genes = raw.get("genes") or {}
    extra = {key: value for key, value in raw.items() if key not in _ENTRY_KEYS}
    other_genes = {key: value for key, value in genes.items() if key not in ("annotations", "to_add", "to_delete")}
    if other_genes:
        extra["genes_other"] = other_genes  # a key of the `genes` section this package has not met: kept, never dropped
    return MibigEntry(
        accession=raw["accession"],
        version=str(raw["version"]),
        status=raw["status"],
        taxon=resolve_taxon(raw.get("taxonomy"), taxonomy),
        completeness=raw.get("completeness"),
        quality=raw.get("quality"),
        retirement_reasons=tuple(raw.get("retirement_reasons") or ()),
        see_also=tuple(raw.get("see_also") or ()),
        comment=raw.get("comment") or None,
        legacy_references=tuple(raw.get("legacy_references") or ()),
        loci=tuple(_locus(locus) for locus in raw.get("loci") or ()),
        biosynthesis=Biosynthesis.from_dict(raw.get("biosynthesis") or {}),
        compounds=tuple(_compound(compound) for compound in raw.get("compounds") or ()),
        gene_annotations=tuple(_gene_annotation(item) for item in genes.get("annotations") or ()),
        genes_to_add=tuple(genes.get("to_add") or ()),
        genes_to_delete=tuple(genes.get("to_delete") or ()),
        proteins=tuple(sorted(proteins)),
        protein_source=protein_source if proteins else None,
        protein_positions=tuple(dict(p) for p in positions),
        position_basis=position_basis if positions else None,
        extra=extra,
    )


def build_entries(
    tar_path: Path,
    taxonomy: Taxonomy,
    proteins_by_entry: Mapping[str, Sequence[str]],
    source_by_entry: Mapping[str, str],
    positions_by_entry: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    position_basis: str | None = None,
) -> list[MibigEntry]:
    """Every entry of the archive, sorted by accession. ``proteins_by_entry`` and ``source_by_entry`` come from the installed
    ``refhits`` database ``mibig`` (:func:`funsuite_bgc_np.curated_bgc.build.mibig_proteins`)."""
    entries = [
        entry_from_mibig(
            raw,
            taxonomy,
            proteins_by_entry.get(raw["accession"], ()),
            source_by_entry.get(raw["accession"]),
            (positions_by_entry or {}).get(raw["accession"], ()),
            position_basis,
        )
        for raw in iter_mibig_json(tar_path)
    ]
    entries.sort(key=lambda entry: entry.accession)
    accessions = [entry.accession for entry in entries]
    if len(set(accessions)) != len(accessions):
        raise ValueError("the MIBiG archive holds an accession twice")
    return entries


def fungal_summary(entries: Sequence[MibigEntry]) -> dict[str, Any]:
    """The counts the manifest records (and the acceptance numbers of the card): the entries by status, and, for the fungal
    entries, the compounds, SMILES, modules and genes the tables hold. ``with_proteins`` are the fungal entries ``refhits``
    holds proteins for, the 'fungal set' of the characterized-reference search."""

    def counts(selected: Sequence[MibigEntry]) -> dict[str, int]:
        compounds = [c for e in selected for c in e.compounds]
        return {
            "entries": len(selected),
            "compounds": len(compounds),
            "compounds_with_structure": sum(1 for c in compounds if c.structure),
            "compounds_with_formula": sum(1 for c in compounds if c.formula),
            "compounds_with_database_ids": sum(1 for c in compounds if c.database_ids),
            "compounds_with_bioactivities": sum(1 for c in compounds if c.bioactivities),
            "compounds_with_classes": sum(1 for c in compounds if c.classes),
            "entries_with_several_compounds": sum(1 for e in selected if len(e.compounds) > 1),
            "entries_with_modules": sum(1 for e in selected if e.biosynthesis.modules),
            "entries_with_paths": sum(1 for e in selected if e.biosynthesis.paths),
            "entries_with_gene_annotations": sum(1 for e in selected if e.gene_annotations),
            "entries_with_locus_evidence": sum(1 for e in selected if any(locus.evidence for locus in e.loci)),
        }

    by_status: dict[str, int] = {}
    for entry in entries:
        by_status[entry.status] = by_status.get(entry.status, 0) + 1
    fungal = [e for e in entries if e.fungal]
    fungal_by_status: dict[str, int] = {}
    for entry in fungal:
        fungal_by_status[entry.status] = fungal_by_status.get(entry.status, 0) + 1
    return {
        "entries": len(entries),
        "by_status": dict(sorted(by_status.items())),
        "fungal_by_status": dict(sorted(fungal_by_status.items())),
        "fungal_active": counts([e for e in fungal if e.status == "active"]),
        "fungal_active_with_proteins": counts([e for e in fungal if e.status == "active" and e.proteins]),
        "fungal_retired": counts([e for e in fungal if e.status == "retired"]),
        "taxon_unresolved": sum(1 for e in entries if e.taxon.taxid is not None and e.taxon.taxid_current is None),
        "quality": {value: sum(1 for e in fungal if e.quality == value) for value in sorted({str(e.quality) for e in fungal})},
    }
