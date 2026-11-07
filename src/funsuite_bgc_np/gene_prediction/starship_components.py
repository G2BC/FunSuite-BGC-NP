"""The Starship components of a Gene Prediction sequence: one record per locus of starfish's six gene families, with the state of the gene that lies on it (T628, board decision 72, D1-D3;
``docs/gene_prediction.md`` §4.10).

A **component** is a family locus (T570's :func:`~.family_loci.build_family_loci`: starfish's loci and the Pfam 38.2 hits of the family, merged per strand) together with what Gene Prediction
already knows about it, *joined and never re-derived*: the profiles that hit it (starfish's own and Pfam's, with their scores and E-values), the kept gene that overlaps it on its strand
(:func:`~.starfish_families.link_loci_to_models`, the one rule of "empty"), the share of the family HMM that gene's protein covers (T570's :class:`~.family_loci.HmmScorer`, ``hmmsearch --max`` at
a fixed Z), phase 2's captain call for a YR locus (:func:`~.starfish_families.call_starfish_captains`) and the called lesions of the protein evidence (miniprot, T558/T580).

**The state** is one ordered rule, ``funsuite-heuristic:starship-component-state`` (rule version 1; the user's decision of 2026-10-31, D3):

1. ``remnant``: family domain hits and no kept gene on the strand (T570's uncurated domain);
2. ``disrupted``: a *called* lesion (a frameshift or an in-frame stop that at least two organisms and ``lesion_min_fraction`` of the covering alignments flag) lies in the gene's CDS, in one of its
   introns, or at its terminal stop codon (:func:`~.gate.lesion_placements`: the sites and where they are, with the call ids);
3. ``truncated``: the gene's protein covers less of the family HMM than ``TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"]`` (the one floor Gene Prediction and BGC Annotate share; provisional until T441);
4. ``intact``.

A run whose miniprot did not answer has no lesion calls: a gene is then never ``disrupted`` and the reasons say so (``lesions_assessed`` false). The *name* of a component's gene never carries
the state (D5): it is in this record, in the GenBank note and in ``evidence/starship_components.tsv``.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..consolidation.models import (
    STARFISH_FAMILY_KEYS,
    StarfishCaptain,
    StarshipCaptainCall,
    StarshipComponent,
    StarshipComponentLesion,
    StarshipComponentProfile,
    upstream_method,
)
from ..defaults import TOOL_DEFAULTS
from ..starship_format import COMPONENT_COLUMNS, cell, row_of
from .family_loci import Coverage, DomainScorer, FamilyLocus, HmmScorer, build_family_loci, load_family_profiles, pfam_family_map
from .gate import GateModel, LesionAlignment, lesion_placements
from .outputs import STARSHIP_COMPONENTS_FILE
from .pfam_scan import DomainHit, accession_family
from .starfish_families import FAMILY_BY_KEY, FamilyLocusRaw, KeptModel, link_loci_to_models

#: The evidence table of the components, relative to the step's output directory (:data:`~.outputs.STARSHIP_COMPONENTS_FILE`).
COMPONENTS_FILE = STARSHIP_COMPONENTS_FILE
#: How many lesion placements a state reason lists before it counts the rest.
MAX_LESIONS_LISTED = 6


def coverage_floor() -> float:
    """The domain-coverage floor of the ``truncated`` test: the one number Gene Prediction and BGC Annotate share (``TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"]``)."""
    return float(TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"])


@dataclass(frozen=True)
class ComponentModel:
    """A kept Gene Prediction gene as the components see it: tag, span, strand, coding segments (ascending), whether its 3' end is cut by the sequence's end, and its protein."""

    tag: str
    start: int
    end: int
    strand: int
    segments: tuple[tuple[int, int], ...]
    partial_3: bool
    protein: str

    @classmethod
    def of(cls, tag: str, model: GateModel) -> ComponentModel:
        return cls(tag=tag, start=model.start, end=model.end, strand=model.strand, segments=tuple(model.segments), partial_3=model.partial_3, protein=model.protein)

    def kept(self) -> KeptModel:
        return KeptModel(tag=self.tag, start=self.start, end=self.end, strand=self.strand, protein=self.protein)


def default_scorer(families: Iterable[str], *, with_starfish: bool) -> DomainScorer:
    """T570's HMM scorer over the profiles of ``families`` (starfish's profile files when ``with_starfish``, and the Pfam 38.2 entries of each family): the same measure the family-domain choice uses."""
    from .family_loci import _accessions_by_family

    profiles, _record = load_family_profiles(sorted(set(families)), _accessions_by_family(), with_starfish=with_starfish)
    settings = TOOL_DEFAULTS["gene_prediction"]["family_choice"]
    return HmmScorer(profiles, evalue=float(settings["hmm_evalue"]), z=int(settings["z"]))


def _percent(value: float) -> str:
    return f"{value * 100:.0f}%"


def _locus_profiles(
    family: str, locus: FamilyLocus, raw: Mapping[str, FamilyLocusRaw], hits: Sequence[DomainHit], family_of: Mapping[str, str], starfish_method: str | None, pfam_method: str | None
) -> list[StarshipComponentProfile]:
    """The profiles that hit the locus for ``family``: starfish's profile of each starfish locus in it, then one entry per Pfam accession (its best domain, ``hits`` domains)."""
    out: list[StarshipComponentProfile] = []
    for gene in locus.starfish_genes:
        found = raw.get(gene)
        if found is None or found.family != family or found.profile is None:
            continue
        out.append(
            StarshipComponentProfile(
                source="starfish", name=found.profile, bitscore=found.bitscore, evalue=found.evalue, method=starfish_method or upstream_method("starfish", "unknown")
            )
        )
    by_accession: dict[str, list[DomainHit]] = {}
    for hit in hits:
        if hit.strand == locus.strand and hit.start <= locus.end and hit.end >= locus.start and family_of.get(accession_family(hit.accession)) == family:
            by_accession.setdefault(hit.accession, []).append(hit)
    for accession, group in sorted(by_accession.items()):
        best = max(group, key=lambda hit: (hit.bitscore, -hit.start))
        out.append(
            StarshipComponentProfile(
                source="pfam", name=best.name, accession=accession, bitscore=best.bitscore, evalue=min(hit.i_evalue for hit in group), hits=len(group), method=pfam_method or "upstream:pyhmmer@unknown"
            )
        )
    return out


def _captain(
    family: str, locus: FamilyLocus, link_tags: Sequence[str], raw: Mapping[str, FamilyLocusRaw], captains: Sequence[StarfishCaptain], starfish_answered: bool, phase_two: bool
) -> tuple[StarshipCaptainCall, StarfishCaptain | None]:
    """Phase 2's call for a YR component (module docstring): the captain whose gene is the kept gene on the locus (``<genome>:<tag>`` in starfish's names), else starfish's own protein there."""
    if family != "tyr":
        return "not_applicable", None
    if not starfish_answered or not phase_two:
        return "starfish_not_run", None
    by_gene = {captain.gene_id: captain for captain in captains}
    # a captain on a Gene Prediction gene is named by the gene's locus tag (``gene_origin`` existing), one at an empty locus by starfish's own gene name (``predicted``)
    wanted = list(link_tags[:1])
    wanted += [gene for gene in locus.starfish_genes if gene in raw and raw[gene].family == "tyr"]
    for gene in wanted:
        if gene in by_gene:
            return "called", by_gene[gene]
    return "not_called", None


def _disruption_words(placements: Sequence[Any], tag: str) -> list[str]:
    """The words of each called lesion that disrupts ``tag``: the call, the signal, the site and where it lies."""
    words = []
    for item in placements[:MAX_LESIONS_LISTED]:
        signal = "a frameshift" if item.signal == "frameshift" else "an in-frame stop"
        site = f"{item.start}-{item.end}" if item.end != item.start else f"{item.start}"
        place = {
            "cds": f"inside the coding sequence of {tag}",
            "intron": f"inside the intron {item.intron[0]}-{item.intron[1]} of {tag}" if item.intron else f"inside an intron of {tag}",
            "terminal_stop": f"at the terminal stop codon of {tag}",
        }[item.where]
        counted = f" (flagged by {item.alignments} protein alignment{'s' if item.alignments != 1 else ''})"
        words.append(f"called lesion {item.call or 'without a call id'}: {signal} at {site}, {place}{counted}")
    if len(placements) > MAX_LESIONS_LISTED:
        words.append(f"and {len(placements) - MAX_LESIONS_LISTED} more called lesion site(s) on the gene")
    return words


def build_components(
    *,
    contig: str,
    kept: Sequence[ComponentModel],
    starfish_loci: Sequence[FamilyLocusRaw] = (),
    starfish_answered: bool = False,
    starfish_method: str | None = None,
    captains: Sequence[StarfishCaptain] = (),
    captains_called: bool = False,
    pfam_hits: Sequence[DomainHit] = (),
    pfam_method: str | None = None,
    lesions: Sequence[LesionAlignment] = (),
    lesions_assessed: bool = False,
    scorer: DomainScorer | None = None,
    floor: float | None = None,
    family_of: Mapping[str, str] | None = None,
) -> list[StarshipComponent]:
    """The components of the sequence (module docstring): one :class:`~funsuite_bgc_np.consolidation.models.StarshipComponent` for each family of each family locus, numbered ``SC001`` ... by
    position. ``starfish_loci`` / ``pfam_hits`` are those of the answered tools (empty for one that did not answer); ``captains`` are phase 2's calls (``captains_called``: phase 2 ran);
    ``lesions`` are miniprot's called lesion alignments (``lesions_assessed``: miniprot answered). ``scorer`` measures the domain coverage of the genes' proteins (the real one when ``None``:
    :func:`default_scorer`). Pure but for the scorer."""
    floor_value = coverage_floor() if floor is None else floor
    families_of = dict(family_of) if family_of is not None else pfam_family_map()
    loci = build_family_loci(starfish_loci, pfam_hits, family_of_accession=families_of)
    raw = {locus.starfish_gene: locus for locus in starfish_loci}
    rows: list[tuple[FamilyLocus, str]] = [(locus, family) for locus in loci for family in locus.families]
    # the kept gene of each locus: the rule of "empty" (the largest overlap on the locus' strand)
    links = {
        locus.locus_id: link_loci_to_models(
            [FamilyLocusRaw("tyr", "", contig, locus.start, locus.end, locus.strand, None, None, None, None, "")], [model.kept() for model in kept]
        )[0]
        for locus in loci
    }
    by_tag = {model.tag: model for model in kept}
    # the domain coverage of every gene that carries a locus, by family (one search per family)
    wanted: dict[str, dict[str, str]] = {}
    for locus, family in rows:
        link = links[locus.locus_id]
        if link.model is not None:
            wanted.setdefault(family, {})[link.model] = by_tag[link.model].protein
    coverage: dict[tuple[str, str], Coverage | None] = {}
    if wanted:
        measure = scorer or default_scorer(wanted, with_starfish=starfish_answered)
        for family, proteins in wanted.items():
            for tag, found in measure.coverage(proteins, [family]).items():
                coverage[(family, tag)] = found
    out: list[StarshipComponent] = []
    for number, (locus, family) in enumerate(sorted(rows, key=lambda item: (item[0].start, item[0].end, -item[0].strand, STARFISH_FAMILY_KEYS.index(item[1]))), 1):
        link = links[locus.locus_id]
        tag = link.model
        model = by_tag[tag] if tag is not None else None
        profiles = _locus_profiles(family, locus, raw, pfam_hits, families_of, starfish_method, pfam_method)
        found = coverage.get((family, tag)) if tag is not None else None
        call, captain = _captain(family, locus, link.models, raw, captains, starfish_answered, captains_called)
        placements = lesion_placements(model, lesions) if model is not None and lesions_assessed else []
        reasons: list[str] = []
        if model is None:
            state = "remnant"
            reasons.append(
                f"{len(profiles)} profile hit(s) of the {FAMILY_BY_KEY[family].label} family lie at {locus.start}-{locus.end} and no kept gene model overlaps the locus on its strand: a domain "
                "with no gene, registered where it lies and never made a gene"
            )
        else:
            if placements:
                state = "disrupted"
                reasons.extend(_disruption_words(placements, model.tag))
            elif found is None or found.value < floor_value:
                state = "truncated"
                reasons.append(
                    f"the protein of {model.tag} covers "
                    + ("no included domain of the family's profiles" if found is None else f"{_percent(found.value)} of the family profile {found.profile}")
                    + f", below the floor {_percent(floor_value)}"
                )
            else:
                state = "intact"
                reasons.append(
                    f"the protein of {model.tag} covers {_percent(found.value)} of the family profile {found.profile}"
                    + (" and no called lesion lies in its coding sequence, its introns or its terminal stop codon" if lesions_assessed else "")
                )
            if state == "disrupted" and (found is None or found.value < floor_value):
                reasons.append(
                    f"it also covers {'no included domain' if found is None else _percent(found.value) + ' of the family profile'}, below the floor {_percent(floor_value)} (a disrupted gene is not also called truncated)"
                )
            if not lesions_assessed:
                reasons.append("no protein-evidence lesion calls exist for this run (the lesion calls need miniprot's alignments), so a disrupted gene cannot be told")
        out.append(
            StarshipComponent(
                component_id=f"SC{number:03d}",
                family=family,  # type: ignore[arg-type]
                contig=contig,
                locus_id=locus.locus_id,
                start=locus.start,
                end=locus.end,
                strand=locus.strand,  # type: ignore[arg-type]
                locus_tag=tag,
                gene_start=model.start if model else None,
                gene_end=model.end if model else None,
                other_models=list(link.models[1:]),
                profiles=profiles,
                domain_coverage=found.value if found is not None else None,
                coverage_profile=found.profile if found is not None else None,
                coverage_floor=floor_value,
                captain_call=call,
                captain_family=captain.captain_family if captain else None,
                captain_bitscore=captain.family_bitscore if captain else None,
                captain_evalue=captain.family_evalue if captain else None,
                state=state,  # type: ignore[arg-type]
                state_reasons=reasons,
                lesions=[
                    StarshipComponentLesion(
                        call=item.call,
                        signal=item.signal,  # type: ignore[arg-type]
                        start=item.start,
                        end=item.end,
                        where=item.where,  # type: ignore[arg-type]
                        intron_start=item.intron[0] if item.intron else None,
                        intron_end=item.intron[1] if item.intron else None,
                        alignments=item.alignments,
                    )
                    for item in placements
                ],
                lesions_assessed=lesions_assessed,
            )
        )
    return out


def write_components_tsv(path: Path, components: Sequence[StarshipComponent]) -> Path:
    """Write ``evidence/starship_components.tsv`` (:data:`COMPONENT_COLUMNS`): one row per component, the profiles, lesions and reasons in one cell each (the stated formats of
    :mod:`funsuite_bgc_np.starship_format`, data dictionary §14.AJ)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(COMPONENT_COLUMNS)
        for item in components:
            row = row_of(item.model_dump(mode="json"))
            writer.writerow([cell(row.get(column)) for column in COMPONENT_COLUMNS])
    return path


def components_by_gene(components: Iterable[StarshipComponent]) -> dict[str, list[StarshipComponent]]:
    """The components that have a gene, by the gene's locus tag (a gene on two family loci has two), in component order."""
    out: dict[str, list[StarshipComponent]] = {}
    for item in components:
        if item.locus_tag is not None:
            out.setdefault(item.locus_tag, []).append(item)
    return out


__all__ = [
    "COMPONENTS_FILE",
    "COMPONENT_COLUMNS",
    "ComponentModel",
    "build_components",
    "components_by_gene",
    "coverage_floor",
    "default_scorer",
    "write_components_tsv",
]
