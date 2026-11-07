"""Which assemblies may be the host of the input: the same species AND the same strain (T587, board decision 84 of 2026-11-07; ``docs/gene_prediction.md`` §5a).

Gene Prediction lifts the gene models of a host assembly onto the input and curates the consensus with them. The user's rule (the answer to T587's open question): **Gene Prediction uses a host
assembly's gene models only when the assembly is of the same species AND the same strain as the input; any other assembly counts as "no host assembly found", and the genes come from
the predictors alone.** The evidence check against the consensus models stays as T565 built it (T587's option A).

:func:`check_host_identity` applies it to one assembly report (the NCBI Datasets report the lookup already holds) and returns the record (:class:`~funsuite_bgc_np.consolidation.models.HostIdentityCheck`)
that ``HostLookupAttempt.identity`` keeps, with both sides' strings and the verdict:

* **The species is the NCBI taxon**, compared at the species rank of the pinned NCBI Taxonomy (``funsuite setup --tools taxdump``, :func:`~.related_species.taxonomy_lineage`): the input's ``tax_id``
  (the Starbase comment's ``Taxonomy-TaxID`` or the source feature's ``db_xref="taxon:..."``), else, when the input records none, its organism name looked up **exactly** as a scientific name when
  that names one taxon (T595's rule, :func:`~.related_species.taxonomy_scientific_name`); the assembly's is its report's ``organism.tax_id``. A name is never compared with a name when a taxon id
  exists. A taxon that does not resolve, or that has no species in its lineage (a genus, say), is ``species_not_assessed``: the species is not shown to be the same, so the assembly is not a host.
* **The strain** is the input's ``/strain`` (the Starbase comment's ``Taxonomy-Strain`` first) against every strain, isolate and culture-collection name the report and its BioSample state
  (:func:`~.host_lookup.strain_strings`), through ONE normalising function (:func:`~.host_lookup.normalise_name`: case, blanks and punctuation removed, so ``CBS 506.65`` is ``CBS:506.65``).
  A culture-collection synonym is **not** matched unless a record states it: ``A1163`` and ``CEA10`` are one strain only if the assembly's BioSample lists both. A strain recorded on one side
  only, or on neither, shows nothing and is ``strain_not_recorded`` with the side(s) named.

Only ``same_species_and_strain`` makes an assembly a host. The check reads nothing from the network (the report is in hand) and writes nothing. A taxonomy that is not installed raises
``TaxonomyNotInstalled`` naming ``funsuite setup --tools taxdump`` (the pre-flight of every path that asks for host models verifies it first).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..consolidation.models import HostIdentityCheck
from .host_lookup import HostHints, normalise_name, strain_strings
from .related_species import LineageLookup, NameFinder, parse_taxon_id, taxonomy_lineage, taxonomy_scientific_name

SAME = "same_species_and_strain"


def _species_of(taxid: int | None, lineage_of: LineageLookup) -> tuple[int | None, str | None]:
    """``(species taxid, why not)`` of a taxon in the pinned taxonomy: the taxon itself when it is a species, its species ancestor otherwise."""
    if taxid is None:
        return None, "no taxon"
    found = lineage_of(taxid)
    if found is None:
        return None, f"taxon {taxid} does not resolve in the pinned NCBI Taxonomy"
    species_taxid = found[1]
    if not species_taxid:
        return None, f"taxon {taxid} has no species in its lineage"
    return int(species_taxid), None


def _input_taxon(hints: HostHints, name_finder: NameFinder) -> tuple[int | None, str | None, str | None]:
    """``(taxon id, source, why none)``: the input's recorded taxon id, else its organism name when that names exactly one taxon."""
    taxid = parse_taxon_id(hints.tax_id)
    if taxid is not None:
        return taxid, "record", None
    asked = " ".join(hints.organism.split()) if hints.organism and hints.organism.strip() else None
    if asked is None:
        return None, None, "the input records no taxon id and no organism name"
    found = tuple(dict.fromkeys(name_finder(asked)))
    if len(found) == 1:
        return found[0], "name_lookup", None
    if not found:
        return None, None, f"the input records no taxon id and its organism name {asked!r} is the scientific name of no taxon in the pinned NCBI Taxonomy"
    return None, None, f"the input records no taxon id and its organism name {asked!r} is the scientific name of {len(found)} taxa ({', '.join(str(t) for t in found[:5])}): it is ambiguous"


def check_host_identity(
    hints: HostHints,
    report: Mapping[str, Any],
    *,
    lineage_of: LineageLookup | None = None,
    name_finder: NameFinder | None = None,
) -> HostIdentityCheck:
    """The identity check of one assembly report against the input (the module docstring). ``lineage_of`` and ``name_finder`` default to the pinned NCBI Taxonomy; a test passes stand-ins."""
    lineage = lineage_of or taxonomy_lineage
    finder = name_finder or taxonomy_scientific_name
    organism = report.get("organism") or {}
    assembly_taxid = parse_taxon_id(organism.get("tax_id"))
    assembly_name = organism.get("organism_name") or None
    assembly_strains = [name for name in strain_strings(report) if normalise_name(name)]
    input_strain = " ".join(hints.strain.split()) if hints.strain and normalise_name(hints.strain) else None
    input_taxid, taxon_source, input_why = _input_taxon(hints, finder)
    input_species, input_species_why = (None, input_why) if input_taxid is None else _species_of(input_taxid, lineage)
    assembly_species, assembly_species_why = _species_of(assembly_taxid, lineage)
    facts: dict[str, Any] = {
        "input_organism": hints.organism or None,
        "input_taxon_id": input_taxid,
        "input_taxon_source": taxon_source,
        "input_species_taxid": input_species,
        "input_strain": input_strain,
        "assembly_organism": assembly_name,
        "assembly_taxon_id": assembly_taxid,
        "assembly_species_taxid": assembly_species,
        "assembly_strains": assembly_strains,
    }
    what = f"{assembly_name or 'the assembly'} (taxon {assembly_taxid})" if assembly_taxid else (assembly_name or "the assembly")
    if input_species is None or assembly_species is None:
        sides = []
        if input_species is None:
            sides.append(f"the input's species is not known ({input_species_why})")
        if assembly_species is None:
            sides.append(f"the assembly's species is not known ({assembly_species_why})")
        return HostIdentityCheck(verdict="species_not_assessed", reason=f"not shown to be the same species as {what}: " + "; ".join(sides), **facts)
    if input_species != assembly_species:
        return HostIdentityCheck(
            verdict="different_species",
            reason=f"{what} is of species taxon {assembly_species}, the input of species taxon {input_species}",
            **facts,
        )
    missing = [side for side, absent in (("input", input_strain is None), ("assembly", not assembly_strains)) if absent]
    if missing:
        who = "neither the input nor the assembly records a strain" if len(missing) == 2 else f"the {missing[0]} records no strain"
        return HostIdentityCheck(
            verdict="strain_not_recorded",
            reason=f"{what} is of the input's species (taxon {input_species}) but {who}, so the same strain is not shown",
            strain_missing_on=missing,
            **facts,
        )
    wanted = normalise_name(input_strain)
    matched = next((name for name in assembly_strains if normalise_name(name) == wanted), None)
    if matched is None:
        return HostIdentityCheck(
            verdict="different_strain",
            reason=f"{what} is of the input's species (taxon {input_species}) but its strain {', '.join(repr(n) for n in assembly_strains)} is not the input's {input_strain!r}",
            **facts,
        )
    return HostIdentityCheck(
        verdict=SAME,
        reason=f"{what} is of the input's species (taxon {input_species}) and its strain {matched!r} is the input's {input_strain!r}",
        matched_strain=matched,
        **facts,
    )


__all__ = ["SAME", "check_host_identity"]
