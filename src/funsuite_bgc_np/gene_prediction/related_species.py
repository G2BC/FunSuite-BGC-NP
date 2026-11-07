"""Gene Prediction's related-species ortholog projection (T566, board decision 65, T561 N8 and N9, ``docs/gene_prediction.md`` §5a).

When no host genome is available, or where the host annotation lacks a gene, the proteins of closely related species say what a locus holds: miniprot aligns them to the input
and an intact alignment is a gene model. This module decides **which relatives come first**, **where the proteins come from**, **which projected models become genes** and says so
in the report. It runs after the consensus, the host-model curation and the rescue (``strategies.run_combined_strategy``, slot 7) and before the final gate.

**The closeness order** (:func:`rank_of`). The input's taxon (``--organism`` / GenBank ``db_xref="taxon:..."`` / the Starbase comment's ``Taxonomy-TaxID``) is placed in the OrthoDB
organism table (T562's lineage columns: species and genus taxids, family name) or, when the table does not hold the species, in the pinned NCBI Taxonomy (``funsuite setup --tools
taxdump``). Each organism of the partition is then ``same_species``, ``same_genus``, ``same_family`` or ``other``: by the lineage columns, **never by a guess from names**. An input that
records no taxon has the order ``unknown``: every organism is equal and the identity decides.

**An input with a name and no taxon id** (T595, the user's decision of 2026-10-30; SSB000002.1: ``Taxonomy-TaxID :: not written``, organism *Penicillium flavigenum*): its organism name is
looked up **exactly** (:func:`taxonomy_scientific_name`: ``names.dmp``'s ``scientific name`` class, case and white space folded, nothing else) in the pinned NCBI Taxonomy. One taxon is
that taxon; **no match, or several taxa (a homonym), keep the order ``unknown``** and the record says why. No fuzzy or partial match, no synonym, no strain, no genus-only
fallback. ``RelatedSpeciesRecord.taxon_source`` says how the taxon was found: ``record_taxid`` (the input records an id), ``name_lookup`` (this lookup) or ``none``.

**Where the proteins come from** (N8, option A). The OrthoDB v13.0 Pezizomycotina proteins that MetaEuk selected for this sequence and that miniprot already aligned (T563, T558:
``MetaEuk`` pre-selects every OrthoDB protein with a call, so the closest relatives of a locus are among them). **Only when the partition holds no organism of the input's genus** does
the step fetch, at run time, the protein sets of at most ``TOOL_DEFAULTS["gene_prediction"]["projection"]["ncbi_max_assemblies"]`` (3) of the nearest annotated NCBI assemblies (same genus,
then family; RefSeq first, then a reference or representative genome, then the newest annotation release, then the accession), through T564's cache and fetch layer (the decided exception to
"no download at run time": cached, recorded, loud; ``--offline`` makes no request and an entry the cache lacks is recorded, never a failure of the step). Their proteins are added to a
MetaEuk database of their own for this run, MetaEuk selects the proteins with a call, and miniprot (T558's options) aligns those. Nothing else is searched: DIAMOND and BLAST are not
added (N8).

**What becomes a gene** (N9, option A). A projected candidate is a complete intact miniprot alignment (an intact alignment that starts at a methionine, reaches the protein's C-terminus and
ends at a stop codon: :func:`~funsuite_bgc_np.gene_prediction.miniprot.complete_model_segments`), one candidate for each distinct CDS structure, named by its best alignment (the closest
organism, then the higher identity). *A candidate that overlaps a kept model* (a shared coding base on the same strand) is **protein evidence only**: it never replaces a gene.
The others lie in loci no model of the run holds: each goes through the intact-model gate on its own (a model the gate rejects is listed in ``rejected_models.tsv`` with the rule), and the
survivors are adopted greedily by ``closeness rank`` (same species first), then the higher alignment identity, then the longer CDS, then the lower start, then the candidate id; one that
overlaps an adopted model is not adopted (``lost_to_adopted``). An adopted model is ``homology_projected``: it names the protein and the organism it was projected from, and its
``/inference`` is ``similar to AA sequence:<RefSeq|INSD|OrthoDB>:<protein>``. This applies in every run, including runs with host models, where it adds the genes the host annotation lacks.
The light set (Swiss-Prot Fungi, MIBiG) is not a proteome of a species and projects nothing.

``method`` is ``funsuite-heuristic:related-species-projection`` (the alignment is ``upstream:miniprot@<version>``). Everything is recorded in ``GenePredictionReport.related_species``
(the closeness ranks used, the NCBI fallbacks with their accessions and annotation releases, the counts adopted and rejected) and in ``candidates/projection.tsv`` (the fate of every
projected candidate).
"""

from __future__ import annotations

import csv
import re
import shutil
import time
import zipfile
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..consolidation.models import (
    GENE_PREDICTION_PROJECTION_METHOD,
    GenePredictionMember,
    GenePredictorRun,
    ProjectedFrom,
    RejectedModel,
    RelatedSpeciesFallback,
    RelatedSpeciesRecord,
    StepStatusReason,
)
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit
from ..taxonomy import SCIENTIFIC_NAME
from . import evidence as ev
from .candidates import CandidateSegment, GeneCandidate
from .evidence_sets import organism_lineage_rows
from .gate import GateModel, GateParameters, apply_gate
from .input_guard import GuardResult
from .metaeuk import (
    MODULES,
    RAW_CALLS_MAP,
    RAW_GROUPS,
    RAW_PREDICTIONS_GFF,
    RAW_PREDICTIONS_MAP,
    UNKEPT_CALLS_OUTPUTS,
    MetaeukError,
    _run_module,
    create_database,
    metaeuk_env_bin,
    predictexons_options,
    same_strand_overlaps_allowed,
    search_commands,
)
from .metaeuk import env_problem as metaeuk_env_problem
from .miniprot import (
    CLASS_INTACT,
    MiniprotAlignment,
    MiniprotError,
    _run_to_file,
    align_command,
    classify,
    complete_model_segments,
    index_command,
    miniprot_env_bin,
    miniprot_method,
    parse_alignments,
)
from .miniprot import env_problem as miniprot_env_problem
from .miniprot import settings as miniprot_settings
from .ncbi_fetch import NcbiFetcher, NcbiNotFound, NcbiUnavailable, package_members
from .rescue import Contender, Footprint, contender_of, make_footprint, overlaps
from .runner import PredictorError, predictor_environment, raw_directory, write_guarded_sequence

#: The strategy member and run record of the projection (role ``projection``, spec §7), and the tool id a projected model is proposed by (its ``sources`` and its GFF3 ``inference``).
PROJECTION_TOOL = "projection"
PROJECTION_LABEL = "Related-species projection"
PROJECTED_TOOL = "homology_projected"
METHOD = GENE_PREDICTION_PROJECTION_METHOD
#: The table of every projected candidate and what became of it (``candidates/projection.tsv``).
PROJECTION_TABLE = "projection.tsv"
PROJECTION_COLUMNS = (
    "candidate_id", "start", "end", "strand", "cds_nt", "protein", "organism", "taxon_id", "source", "rank", "identity", "query_coverage",
    "references", "decision", "overlaps", "reason",
)  # fmt: skip
#: The ranks, closest first; ``unknown`` is the order of an input that records no taxon (every organism is equal).
RANKS: tuple[str, ...] = ("same_species", "same_genus", "same_family", "other")
UNKNOWN = "unknown"
RANK_INDEX = {rank: index for index, rank in enumerate(RANKS)}
#: The working directory of the NCBI fallback, under ``raw/`` and ``evidence/``.
WORK_NAME = "related_species"
#: An OrthoDB protein id: ``<organism taxid>_<n>:<hex>`` (the light set's ids are not of this form).
_ORTHODB_ID = re.compile(r"^(\d+_\d+):[0-9a-f]+$")
#: How the input's taxon was found (``RelatedSpeciesRecord.taxon_source``, T595): the id the input records, the exact scientific-name lookup, or not at all.
TAXON_SOURCE_RECORD = "record_taxid"
TAXON_SOURCE_NAME = "name_lookup"
TAXON_SOURCE_NONE = "none"
SOURCE_ORTHODB = "orthodb"
SOURCE_NCBI = "ncbi"
#: ``createdb`` of the fetched proteins has no thread option and takes seconds for three proteomes; the fixed limit it is given.
CREATEDB_SECONDS = 900.0


def projection_settings() -> dict[str, Any]:
    return TOOL_DEFAULTS["gene_prediction"]["projection"]


# ---------------------------------------------------------------------------------------------
# The organisms and the closeness order
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Organism:
    """One organism of the OrthoDB partition with its NCBI lineage (a row of T562's lineage table)."""

    org_id: str
    taxid: str
    name: str
    assembly: str
    species_taxid: str
    genus_taxid: str
    genus: str
    family: str


def read_organisms() -> dict[str, Organism]:
    """The partition's organisms by OrthoDB organism id (the lineage table is pinned by its sha256)."""
    found: dict[str, Organism] = {}
    for row in organism_lineage_rows():
        found[row["org_id"]] = Organism(
            org_id=row["org_id"],
            taxid=row["ncbi_taxid_current"] or row["ncbi_taxid"],
            name=row["sci_name"],
            assembly=row.get("assembly", ""),
            species_taxid=row["species_taxid"],
            genus_taxid=row["genus_taxid"],
            genus=row["genus"],
            family=row["family"],
        )
    return found


@dataclass(frozen=True)
class InputTaxon:
    """The input's taxon and lineage: ``taxon_id`` ``None`` when the input records none (``ranked`` is then false: the order is ``unknown``). ``source`` is where the lineage came from
    (``organism_table``: the OrthoDB table holds the species; ``ncbi_taxonomy``: the pinned taxonomy) and ``reason`` why it could not be placed."""

    taxon_id: int | None = None
    taxon_source: str | None = None
    asked_name: str | None = None
    lineage_source: str | None = None
    species: str | None = None
    species_taxid: str | None = None
    genus: str | None = None
    genus_taxid: str | None = None
    family: str | None = None
    reason: str | None = None

    @property
    def ranked(self) -> bool:
        return self.taxon_id is not None and any((self.species_taxid, self.genus_taxid, self.family))


#: ``lineage_of(taxid) -> (species, species taxid, genus, genus taxid, family)`` from the NCBI Taxonomy, ``None`` when the taxid does not resolve.
LineageLookup = Callable[[int], "tuple[str | None, str | None, str | None, str | None, str | None] | None"]


def taxonomy_lineage(taxid: int) -> tuple[str | None, str | None, str | None, str | None, str | None] | None:
    """The lineage of ``taxid`` from the pinned NCBI Taxonomy (``funsuite setup --tools taxdump``); ``TaxonomyNotInstalled`` is raised when it is not installed."""
    from ..taxonomy import Taxonomy

    with Taxonomy.open_installed() as taxonomy:
        lineage = taxonomy.lineage(taxid)
        if not lineage.found:
            return None
        species, genus, family = lineage.species, lineage.genus, lineage.family
        return (
            species.name if species else None,
            str(species.taxid) if species else None,
            genus.name if genus else None,
            str(genus.taxid) if genus else None,
            family.name if family else None,
        )


#: ``find(name) -> taxids`` the exact scientific name names (a test passes a stand-in).
NameFinder = Callable[[str], "Sequence[int]"]


def taxonomy_scientific_name(name: str) -> tuple[int, ...]:
    """The taxids whose **scientific name** is ``name`` in the pinned NCBI Taxonomy (``names.dmp``'s ``scientific name`` class; the match is exact on case-folded, single-spaced text).
    ``TaxonomyNotInstalled`` is raised when the taxonomy is not installed (the combined strategy's pre-flight requires it)."""
    from ..taxonomy import Taxonomy

    with Taxonomy.open_installed() as taxonomy:
        return taxonomy.find(name, classes=(SCIENTIFIC_NAME,)).taxids


def parse_taxon_id(text: str | int | None) -> int | None:
    """The NCBI taxon id in ``text`` (``41063``, ``taxon:41063``); ``None`` for nothing or a value that is not a positive integer."""
    if text is None:
        return None
    match = re.search(r"(\d+)\s*$", str(text).strip())
    if not match or int(match.group(1)) < 1:
        return None
    return int(match.group(1))


def resolve_input_taxon(
    tax_id: str | int | None,
    organisms: Mapping[str, Organism],
    *,
    taxon_source: str | None = None,
    lineage_of: LineageLookup | None = None,
    organism_name: str | None = None,
    name_finder: NameFinder | None = None,
) -> InputTaxon:
    """Place the input's taxon: the OrthoDB table first (a row whose taxon or species taxon is the input's gives the lineage), else the NCBI Taxonomy through ``lineage_of``.

    No taxon id (``None``, or text that holds none) looks ``organism_name`` up **exactly** as a scientific name in the pinned NCBI Taxonomy (T595: one taxon is the taxon, no match or
    several taxa are the order ``unknown`` with the reason, and nothing is ever matched loosely); with no name either, the order is ``unknown``. A taxon the taxonomy cannot resolve is
    ``unknown`` too, with the reason. ``taxon_source`` says how it was found (:data:`TAXON_SOURCE_RECORD`, :data:`TAXON_SOURCE_NAME`, :data:`TAXON_SOURCE_NONE`)."""
    taxon_id = parse_taxon_id(tax_id)
    asked = " ".join(organism_name.split()) if organism_name and organism_name.strip() else None
    if taxon_id is None and asked is not None:
        found = tuple(dict.fromkeys((name_finder or taxonomy_scientific_name)(asked)))
        if len(found) == 1:
            taxon_id, taxon_source = found[0], TAXON_SOURCE_NAME
        else:
            why = (
                f"the name {asked!r} is the scientific name of no taxon in the pinned NCBI Taxonomy"
                if not found
                else f"the name {asked!r} is the scientific name of {len(found)} taxa in the pinned NCBI Taxonomy ({', '.join(str(item) for item in found[:5])}): it is ambiguous"
            )
            return InputTaxon(
                taxon_source=TAXON_SOURCE_NONE, asked_name=asked,
                reason=f"the input records no NCBI taxon id and {why}: the closeness order is unknown, every organism is equal",
            )  # fmt: skip
    elif taxon_id is not None:
        taxon_source = taxon_source or TAXON_SOURCE_RECORD
    if taxon_id is None:
        return InputTaxon(
            taxon_source=TAXON_SOURCE_NONE,
            reason="the input records no NCBI taxon id and no organism name: the closeness order is unknown, every organism is equal",
        )
    wanted = str(taxon_id)
    for organism in organisms.values():
        if wanted in (organism.taxid, organism.species_taxid):
            return InputTaxon(
                taxon_id, taxon_source, asked if taxon_source == TAXON_SOURCE_NAME else None, "organism_table",
                organism.name if organism.species_taxid == wanted else None, organism.species_taxid, organism.genus, organism.genus_taxid, organism.family,
            )  # fmt: skip
    found = (lineage_of or taxonomy_lineage)(taxon_id)
    if found is None:
        return InputTaxon(taxon_id, taxon_source, asked if taxon_source == TAXON_SOURCE_NAME else None, None, reason=f"taxon {taxon_id} does not resolve in the pinned NCBI Taxonomy: the closeness order is unknown")
    species, species_taxid, genus, genus_taxid, family = found
    return InputTaxon(taxon_id, taxon_source, asked if taxon_source == TAXON_SOURCE_NAME else None, "ncbi_taxonomy", species, species_taxid, genus, genus_taxid, family)


def rank_of(organism: Organism, taxon: InputTaxon) -> str:
    """How close ``organism`` is to the input (the module docstring): by the lineage columns, ``unknown`` for an input with no placed taxon."""
    if not taxon.ranked:
        return UNKNOWN
    if taxon.taxon_id is not None and str(taxon.taxon_id) in (organism.taxid, organism.species_taxid):
        return "same_species"
    if taxon.species_taxid and organism.species_taxid == taxon.species_taxid:
        return "same_species"
    if taxon.genus_taxid and organism.genus_taxid == taxon.genus_taxid:
        return "same_genus"
    if taxon.family and organism.family and organism.family.casefold() == taxon.family.casefold():
        return "same_family"
    return "other"


def rank_index(rank: str) -> int:
    """The place of a rank in the order (closest first); every organism of an ``unknown`` order is equal."""
    return RANK_INDEX.get(rank, 0)


def partition_ranks(organisms: Mapping[str, Organism], taxon: InputTaxon) -> dict[str, int]:
    """How many organisms of the partition are at each rank."""
    counts = Counter(rank_of(organism, taxon) for organism in organisms.values())
    names = RANKS if taxon.ranked else (UNKNOWN,)
    return {name: counts.get(name, 0) for name in names}


def genus_in_partition(organisms: Mapping[str, Organism], taxon: InputTaxon) -> bool | None:
    """Whether the partition holds an organism of the input's genus; ``None`` when the genus is not known."""
    if not taxon.ranked or not taxon.genus_taxid:
        return None
    return any(organism.genus_taxid == taxon.genus_taxid for organism in organisms.values())


# ---------------------------------------------------------------------------------------------
# The proteins and the candidates
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ProteinSource:
    """Where a projecting protein comes from: its set, its organism, the assembly its proteome was built from and the organism's rank."""

    protein: str
    source: str
    organism: str | None
    taxon_id: str | None
    assembly: str | None
    rank: str


def orthodb_sources(organisms: Mapping[str, Organism], taxon: InputTaxon) -> Callable[[str], ProteinSource | None]:
    """``describe(target_id)`` for the OrthoDB proteins of the partition: ``None`` for an id that is not an OrthoDB protein (the light set) or whose organism is not in the table."""

    def describe(target_id: str) -> ProteinSource | None:
        match = _ORTHODB_ID.match(target_id)
        organism = organisms.get(match.group(1)) if match else None
        if organism is None:
            return None
        return ProteinSource(target_id, SOURCE_ORTHODB, organism.name, organism.taxid, organism.assembly or None, rank_of(organism, taxon))

    return describe


@dataclass(frozen=True)
class ProjectedModel:
    """A projected candidate: the miniprot alignment that gave a complete CDS, the protein and organism behind it, and the numbers the choice reads."""

    candidate: GeneCandidate
    origin: ProteinSource
    identity: float
    query_coverage: float
    references: int
    alignment_id: str

    @property
    def rank(self) -> str:
        return self.origin.rank

    @property
    def cds_length(self) -> int:
        return self.candidate.cds_length

    def preference(self) -> tuple[Any, ...]:
        """The adoption order (the module docstring): the closest rank, the higher identity, the longer CDS, the lower start, then the id so the answer never depends on arrival order."""
        return (rank_index(self.rank), -self.identity, -self.cds_length, self.candidate.start, self.candidate.candidate_id)

    def provenance(self) -> ProjectedFrom:
        return ProjectedFrom(
            protein=self.origin.protein,
            organism=self.origin.organism,
            taxon_id=self.origin.taxon_id or None,
            source=self.origin.source,  # type: ignore[arg-type]
            assembly_accession=self.origin.assembly,
            rank=self.rank,  # type: ignore[arg-type]
            identity=round(self.identity, 4),
            query_coverage=round(self.query_coverage, 4),
            references=self.references,
            alignment_id=self.alignment_id,
        )


def build_candidates(
    alignments: Sequence[MiniprotAlignment], classes: Mapping[str, str], describe: Callable[[str], ProteinSource | None], *, method: str
) -> tuple[list[ProjectedModel], int]:
    """One candidate for each distinct CDS structure among the complete ``intact`` alignments of proteins ``describe`` knows; returns ``(candidates, alignments left out)`` (an alignment
    of a protein ``describe`` does not know, or that is not complete).

    The alignment that names a structure is the one of the closest organism, then the higher identity, the higher score and the id; the others that give the same structure are counted in
    ``references``. The candidate's id is ``proj:<alignment id>``. Candidates are ordered by position."""
    by_structure: dict[tuple[str, int, tuple[tuple[int, int], ...]], list[tuple[MiniprotAlignment, tuple[CandidateSegment, ...], ProteinSource]]] = {}
    left_out = 0
    for alignment in alignments:
        if classes.get(alignment.alignment_id) != CLASS_INTACT:
            continue
        origin = describe(alignment.target_id)
        segments = complete_model_segments(alignment)
        if origin is None or segments is None:
            left_out += 1
            continue
        key = (alignment.contig, alignment.strand, tuple((part.start, part.end) for part in segments))
        by_structure.setdefault(key, []).append((alignment, segments, origin))
    candidates: list[ProjectedModel] = []
    for key, members in by_structure.items():
        best, segments, origin = min(members, key=lambda item: (rank_index(item[2].rank), -item[0].identity, -item[0].score, item[0].alignment_id))
        identifier = f"proj:{best.alignment_id}"
        candidates.append(
            ProjectedModel(
                candidate=GeneCandidate(
                    tool=PROJECTED_TOOL,
                    method=method,
                    candidate_id=identifier,
                    gene_id=identifier,
                    seqid=key[0],
                    start=segments[0].start,
                    end=segments[-1].end,
                    strand=key[1],
                    segments=segments,
                    score=float(best.score),
                    attributes={
                        "protein": origin.protein,
                        "organism": origin.organism or "",
                        "taxon_id": origin.taxon_id or "",
                        "source": origin.source,
                        "rank": origin.rank,
                        "identity": f"{best.identity:.4f}",
                        "query_coverage": f"{best.query_coverage:.4f}",
                        "references": str(len(members)),
                    },
                ),
                origin=origin,
                identity=best.identity,
                query_coverage=best.query_coverage,
                references=len(members),
                alignment_id=best.alignment_id,
            )
        )
    candidates.sort(key=lambda item: (item.candidate.start, item.candidate.end, item.candidate.strand, item.candidate.candidate_id))
    return candidates, left_out


def footprint_of(model: ProjectedModel) -> Footprint:
    """The coding footprint of a projected candidate (a complete CDS: phase 0 at its first base in transcript order)."""
    return make_footprint([(part.start, part.end) for part in model.candidate.segments], model.candidate.strand, 0)


# ---------------------------------------------------------------------------------------------
# The choice
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Decision:
    """What became of one projected candidate: ``adopted``, ``evidence_only`` (it overlaps a kept model: ``overlaps`` names it), ``rejected_by_gate`` (``reason`` is the gate's rule and
    sentence) or ``lost_to_adopted`` (it overlaps an adopted model, named in ``overlaps``)."""

    model: ProjectedModel
    decision: str
    overlaps: str = ""
    reason: str = ""
    gated: GateModel | None = None


@dataclass(frozen=True)
class Choice:
    """The outcome of :func:`choose`: every candidate's decision (in candidate order), the adopted gate-kept models in adoption order and the gate's rejections."""

    decisions: tuple[Decision, ...]
    adopted: tuple[Decision, ...]
    rejected: tuple[RejectedModel, ...]
    empty_loci: int


def choose(
    models: Sequence[ProjectedModel], kept: Sequence[Contender], sequence: str, gate_params: GateParameters, *, gate: Callable[..., Any] = apply_gate
) -> Choice:
    """Decide the fate of every projected candidate (the module docstring).

    ``kept`` are the models the run holds after the consensus, the curation and the rescue. A candidate that overlaps one is protein evidence only (no gate). The others are gated
    one at a time (the gate resolves overlaps *within one tool*, and the preference here is the closeness order, not the longer CDS), then adopted in :meth:`ProjectedModel.preference`
    order unless they overlap an adopted model."""
    footprints = {item.candidate.candidate_id: footprint_of(item) for item in models}
    decisions: dict[str, Decision] = {}
    free: list[ProjectedModel] = []
    for item in models:
        blocker = next((model for model in kept if overlaps(footprints[item.candidate.candidate_id], model.footprint)), None)
        if blocker is not None:
            decisions[item.candidate.candidate_id] = Decision(
                item, "evidence_only", f"{blocker.tool} {blocker.candidate_id}", "it shares coding bases with a kept model: protein evidence only, never a gene"
            )
        else:
            free.append(item)
    rejected: list[RejectedModel] = []
    gated: dict[str, GateModel] = {}
    for item in free:
        result = gate([item.candidate], sequence, gate_params)
        if result.kept:
            gated[item.candidate.candidate_id] = result.kept[0]
        else:
            rejected.extend(result.rejected)
            first = result.rejected[0]
            decisions[item.candidate.candidate_id] = Decision(item, "rejected_by_gate", "", f"{first.rule}: {first.reason}")
    adopted: list[Decision] = []
    taken: list[tuple[Footprint, str]] = []
    for item in sorted((m for m in free if m.candidate.candidate_id in gated), key=ProjectedModel.preference):
        identifier = item.candidate.candidate_id
        own = footprints[identifier]
        winner = next((name for fp, name in taken if overlaps(own, fp)), None)
        if winner is not None:
            decisions[identifier] = Decision(item, "lost_to_adopted", winner, "it shares coding bases with a better projected model that was adopted")
            continue
        decision = Decision(item, "adopted", "", "", gated[identifier])
        decisions[identifier] = decision
        adopted.append(decision)
        taken.append((own, identifier))
    ordered = tuple(decisions[item.candidate.candidate_id] for item in models)
    return Choice(ordered, tuple(adopted), tuple(rejected), empty_loci=len(free))


# ---------------------------------------------------------------------------------------------
# The NCBI fallback (N8 A)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class AssemblyChoice:
    """An annotated NCBI assembly chosen for the fallback and why: its report, the level it was found at (``genus`` / ``family``) and its rank against the input."""

    report: Mapping[str, Any]
    level: str
    rank: str

    @property
    def accession(self) -> str:
        return str(self.report["accession"])


def _assembly_key(report: Mapping[str, Any], rank: str) -> tuple[Any, ...]:
    accession = str(report.get("accession"))
    info = report.get("assembly_info") or {}
    refseq = accession.startswith("GCF_") or str(report.get("source_database") or "").endswith("REFSEQ")
    reference = str(info.get("refseq_category") or "").lower() in ("reference genome", "representative genome")
    release = str((report.get("annotation_info") or {}).get("release_date") or "")
    return (rank_index(rank), not refseq, not reference, tuple(-ord(char) for char in release), accession)


def choose_assemblies(
    fetcher: NcbiFetcher, taxon: InputTaxon, *, limit: int | None = None, levels: Sequence[str] | None = None, notes: list[str] | None = None
) -> list[AssemblyChoice]:
    """The nearest annotated NCBI assemblies for the fallback: at most ``limit`` (3), the genus first and then the family, each level ordered as the module docstring says. A GenBank
    assembly whose paired RefSeq assembly is also listed is dropped (the RefSeq one stands for both). :class:`NcbiUnavailable` propagates (the caller records it)."""
    settings = projection_settings()
    limit = int(settings["ncbi_max_assemblies"]) if limit is None else limit
    levels = list(settings["ncbi_levels"]) if levels is None else list(levels)
    chosen: list[AssemblyChoice] = []
    seen: set[str] = set()
    for level in levels:
        if len(chosen) >= limit:
            break
        name = taxon.genus if level == "genus" else taxon.family
        if not name:
            continue
        try:
            reports = fetcher.taxon_reports(name)
        except NcbiNotFound as exc:
            if notes is not None:
                notes.append(f"{level} {name}: {exc}")
            continue
        listed = {str(report.get("accession")) for report in reports}
        usable = [
            report
            for report in reports
            if report.get("annotation_info")
            and not (str(report.get("paired_accession") or "").startswith("GCF_") and str(report.get("paired_accession")) in listed and str(report.get("accession")).startswith("GCA_"))
            and str(report.get("accession")) not in seen
        ]

        def rank_of_report(report: Mapping[str, Any], level: str = level) -> str:
            tax = str((report.get("organism") or {}).get("tax_id") or "")
            if tax and tax in (str(taxon.taxon_id), taxon.species_taxid):
                return "same_species"
            return "same_genus" if level == "genus" else "same_family"

        ordered = sorted(usable, key=lambda report: _assembly_key(report, rank_of_report(report)))
        for report in ordered:
            if len(chosen) >= limit:
                break
            seen.add(str(report["accession"]))
            chosen.append(AssemblyChoice(report, level, rank_of_report(report)))
    return chosen


@dataclass(frozen=True)
class FetchedProteome:
    """The proteins of one fetched assembly: how many were written to the combined FASTA and how many were left out as a repeat of an earlier accession."""

    choice: AssemblyChoice
    proteins: int
    duplicates: int


def fetch_proteomes(fetcher: NcbiFetcher, choices: Sequence[AssemblyChoice], destination: Path) -> tuple[Path, list[FetchedProteome], dict[str, ProteinSource]]:
    """Fetch the protein set of each assembly (cached, recorded: :meth:`~funsuite_bgc_np.gene_prediction.ncbi_fetch.NcbiFetcher.protein_package`) and write them to one FASTA at
    ``destination`` (ids are the proteins' accessions; the repeat of an accession is left out and counted). Returns the FASTA, the per-assembly counts and the source of every protein."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    sources: dict[str, ProteinSource] = {}
    fetched: list[FetchedProteome] = []
    with open(destination, "w", encoding="ascii", errors="replace", newline="\n") as out:
        for choice in choices:
            package = fetcher.protein_package(choice.accession)
            members = package_members(package.path)
            if "proteins" not in members:
                raise NcbiUnavailable(f"the protein package of {choice.accession} holds no protein.faa (it holds {sorted(members)})")
            organism = choice.report.get("organism") or {}
            count = duplicates = 0
            identifier: str | None = None
            keep = False
            with zipfile.ZipFile(package.path) as bundle, bundle.open(members["proteins"]) as handle:
                for raw in handle:
                    line = raw.decode("ascii", errors="replace").rstrip("\r\n")
                    if line.startswith(">"):
                        identifier = line[1:].split(None, 1)[0] if line[1:].strip() else None
                        keep = identifier is not None and "|" not in identifier and identifier not in sources
                        if identifier is not None and identifier in sources:
                            duplicates += 1
                        if keep and identifier is not None:
                            sources[identifier] = ProteinSource(
                                identifier, SOURCE_NCBI, organism.get("organism_name"), str(organism.get("tax_id") or "") or None, choice.accession, choice.rank
                            )
                            count += 1
                            out.write(f">{identifier}\n")
                    elif keep and line:
                        out.write(line + "\n")
            fetched.append(FetchedProteome(choice, count, duplicates))
    return destination, fetched, sources


@dataclass(frozen=True)
class FetchedSearch:
    """What MetaEuk and miniprot made of the fetched proteins: the alignments, their classes and the numbers the run record keeps."""

    alignments: tuple[MiniprotAlignment, ...] = ()
    classes: Mapping[str, str] = field(default_factory=dict)
    commands: Mapping[str, list[str]] = field(default_factory=dict)
    targets_selected: int = 0
    calls: int = 0
    wall_time_s: float = 0.0


def _read_fasta_records(path: Path, wanted: set[str]) -> list[tuple[str, list[str]]]:
    records: list[tuple[str, list[str]]] = []
    keep = False
    with open(path, encoding="ascii", errors="replace") as handle:
        for line in handle:
            line = line.rstrip("\n")
            if line.startswith(">"):
                identifier = line[1:].strip()
                keep = identifier in wanted
                if keep:
                    records.append((identifier, []))
            elif keep:
                records[-1][1].append(line)
    return records


def search_fetched_proteins(guard: GuardResult, output_dir: Path, proteins: Path, *, cpus: int, limit: TimeLimit) -> FetchedSearch:
    """MetaEuk selects, from the fetched proteins, those with a call on the guarded sequence, and miniprot aligns them (the module docstring): the same two programs, versions and options as the
    search of the evidence sets, run once more with a database of the fetched proteins alone. :class:`~funsuite_bgc_np.gene_prediction.runner.PredictorError` for a failure the tools or their
    output explain."""
    started = time.monotonic()
    problem = metaeuk_env_problem() or miniprot_env_problem()
    if problem:
        raise PredictorError(problem)
    raw = raw_directory(output_dir, WORK_NAME)
    shutil.rmtree(raw, ignore_errors=True)
    work = raw / "work"
    work.mkdir(parents=True, exist_ok=True)
    sequence = write_guarded_sequence(guard, output_dir)
    try:
        database = work / "targetDB"
        try:
            create_database([proteins], database, seconds=CREATEDB_SECONDS)
        except MetaeukError as exc:
            raise PredictorError(str(exc)) from exc
        options = predictexons_options(cpus)
        overlaps_allowed = same_strand_overlaps_allowed()
        commands = search_commands(sequence, work, raw, database, options, allow_overlaps=overlaps_allowed)
        console = raw / "console.txt"
        console.write_text("", encoding="utf-8")
        env = predictor_environment(metaeuk_env_bin(), cpus)  # type: ignore[arg-type]
        for name in MODULES:
            _run_module(name, commands[name], limit=limit, env=env, cwd=raw, console=console, work=work)
        for name in UNKEPT_CALLS_OUTPUTS:
            (raw / name).unlink(missing_ok=True)
        hits = ev.assemble_hits(
            ev.read_headers_map(raw / RAW_CALLS_MAP),
            ev.read_headers_map(raw / RAW_PREDICTIONS_MAP),
            ev.read_groups(raw / RAW_GROUPS),
            ev.read_cds_rows(raw / RAW_PREDICTIONS_GFF),
            allow_overlaps=overlaps_allowed,
        )
        selected = sorted({call.target_id for call in hits.calls})
        result_commands: dict[str, list[str]] = {"metaeuk": commands["predictexons"]}
        if not selected:
            return FetchedSearch(commands=result_commands, calls=len(hits.calls), wall_time_s=round(time.monotonic() - started, 3))
        chosen = work / "selected_proteins.faa"
        found = _read_fasta_records(proteins, set(selected))
        if len(found) != len(selected):
            raise PredictorError(f"MetaEuk named {len(selected)} fetched protein(s) and the FASTA holds {len(found)} of them")
        chosen.write_text("".join(f">{name}\n" + "\n".join(lines) + "\n" for name, lines in found), encoding="ascii")
        index = work / "genome.mpi"
        mini_env = predictor_environment(miniprot_env_bin(), cpus)  # type: ignore[arg-type]
        index_cmd, align_cmd = index_command(sequence, index, cpus), align_command(index, [chosen], cpus)
        _run_to_file(index_cmd, limit=limit, env=mini_env, cwd=raw, stdout=None, console=console)
        _run_to_file(align_cmd, limit=limit, env=mini_env, cwd=raw, stdout=raw / "alignments.gff", console=console)
        result_commands.update(miniprot_index=index_cmd, miniprot_align=align_cmd)
        alignments = parse_alignments((raw / "alignments.gff").read_text(encoding="utf-8"), source="alignments.gff")
        minimum = float(miniprot_settings()["intact_min_query_coverage"])
        classes = {a.alignment_id: classify(a, False, min_coverage=minimum) for a in alignments}
        return FetchedSearch(tuple(alignments), classes, result_commands, len(selected), len(hits.calls), round(time.monotonic() - started, 3))
    except (MiniprotError, MetaeukError, ev.EvidenceError) as exc:
        raise PredictorError(str(exc)) from exc
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------------------------------------
# The stage
# ---------------------------------------------------------------------------------------------


@dataclass
class RelatedSpeciesOptions:
    """What the caller gives the stage: ``offline`` and ``cache_dir`` (T564's cache), the input's taxon id (``tax_id``: the stage reads the record's when ``None``), a ``fetcher`` and a
    ``lineage_of`` (a test passes stand-ins)."""

    offline: bool = False
    cache_dir: Path | None = None
    tax_id: str | int | None = None
    taxon_source: str | None = None
    organism_name: str | None = None
    fetcher: NcbiFetcher | None = None
    lineage_of: LineageLookup | None = None
    name_finder: NameFinder | None = None


@dataclass
class ProjectionOutcome:
    """What the stage made: the report block, the run record and member, the adopted models (with their gate-kept model, in adoption order), the gate's rejections and the files."""

    record: RelatedSpeciesRecord
    run: GenePredictorRun
    member: GenePredictionMember
    adopted: tuple[Decision, ...] = ()
    rejected: tuple[RejectedModel, ...] = ()
    decisions: tuple[Decision, ...] = ()
    files: dict[str, Path] = field(default_factory=dict)

    @property
    def contenders(self) -> list[Contender]:
        return [contender_of(item.gated, 200) for item in self.adopted if item.gated is not None]


def not_requested_outcome(reason: str, *, state: str = "not_requested") -> ProjectionOutcome:
    """The outcome of a run that did not project: ``not_requested`` (the caller did not ask for it) or ``skipped`` (it could not run: the consensus failed), with the reason."""
    record = RelatedSpeciesRecord(state=state, reason=reason)  # type: ignore[arg-type]
    run = GenePredictorRun(
        tool=PROJECTION_TOOL,
        label=PROJECTION_LABEL,
        role="projection",
        state="not_requested",
        reasons=[StepStatusReason(reason=f"projection: {state} ({reason})", count=1)],
        method=METHOD,
    )
    return ProjectionOutcome(record, run, GenePredictionMember(tool=PROJECTION_TOOL, label=PROJECTION_LABEL, role="projection", installed=True, run=False))


def write_projection_table(path: Path, decisions: Iterable[Decision]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(PROJECTION_COLUMNS)
        for item in decisions:
            m, c = item.model, item.model.candidate
            writer.writerow(
                [
                    c.candidate_id, c.start, c.end, "+" if c.strand == 1 else "-", m.cds_length, m.origin.protein, m.origin.organism or "", m.origin.taxon_id or "", m.origin.source,
                    m.rank, f"{m.identity:.4f}", f"{m.query_coverage:.4f}", m.references, item.decision, item.overlaps, item.reason,
                ]
            )  # fmt: skip
    return path


def _fallback_record(fetched: FetchedProteome) -> RelatedSpeciesFallback:
    report = fetched.choice.report
    info = report.get("annotation_info") or {}
    organism = report.get("organism") or {}
    accession = str(report["accession"])
    return RelatedSpeciesFallback(
        accession=accession,
        organism=organism.get("organism_name"),
        taxon_id=str(organism.get("tax_id")) if organism.get("tax_id") else None,
        annotation_source="refseq" if accession.startswith("GCF_") else "genbank",
        annotation_release=info.get("release_date"),
        refseq_category=(report.get("assembly_info") or {}).get("refseq_category"),
        rank=fetched.choice.rank,  # type: ignore[arg-type]
        proteins=fetched.proteins,
        duplicates=fetched.duplicates,
    )


def project_related_species(
    guard: GuardResult,
    output_dir: Path,
    *,
    kept: Sequence[Contender],
    alignments: Sequence[MiniprotAlignment],
    classes: Mapping[str, str],
    options: RelatedSpeciesOptions,
    cpus: int,
    limit: TimeLimit,
    tax_id: str | int | None = None,
    taxon_source: str | None = None,
    organism_name: str | None = None,
    progress: Callable[[str], None] | None = None,
) -> ProjectionOutcome:
    """The stage (the module docstring). ``kept`` are the models the run holds, ``alignments`` and ``classes`` miniprot's (empty when miniprot did not answer: the stage then has only
    the fallback to work with). ``tax_id`` is the input's taxon id from its record (``options.tax_id`` takes precedence). A failure of the fallback that is not an offline cache miss
    makes the run record ``failed`` (the step is degraded) and the partition's projections are still adopted. Raises nothing the tools or NCBI explain."""
    say = progress or (lambda message: None)
    started = time.monotonic()
    assert guard.sequence is not None and guard.record_id is not None
    # what an earlier run left of the fallback (the fetched proteins, MetaEuk's and miniprot's own files) is never read as this run's
    shutil.rmtree(raw_directory(output_dir, WORK_NAME), ignore_errors=True)
    shutil.rmtree(output_dir / "evidence" / WORK_NAME, ignore_errors=True)
    (output_dir / "candidates" / PROJECTION_TABLE).unlink(missing_ok=True)
    settings = projection_settings()
    organisms = read_organisms()
    taxon = resolve_input_taxon(
        options.tax_id if options.tax_id is not None else tax_id,
        organisms,
        taxon_source=options.taxon_source or taxon_source,
        lineage_of=options.lineage_of,
        organism_name=options.organism_name or organism_name,
        name_finder=options.name_finder,
    )
    by_rank = partition_ranks(organisms, taxon)
    in_partition = genus_in_partition(organisms, taxon)
    say(
        f"Input taxon: {taxon.taxon_id if taxon.taxon_id is not None else 'not recorded'}"
        + (f" (found by the exact name {taxon.asked_name!r})" if taxon.taxon_source == TAXON_SOURCE_NAME else "")
        + "; "
        + (
            f"species {taxon.species or 'not named'}, genus {taxon.genus or '?'}, family {taxon.family or '?'}; the partition holds "
            + ", ".join(f"{count} {name.replace('_', ' ')}" for name, count in by_rank.items())
            if taxon.ranked
            else f"closeness order unknown ({taxon.reason})"
        )
    )

    fetcher = options.fetcher
    state, fallback_reason = "not_needed", None
    fallbacks: list[RelatedSpeciesFallback] = []
    failures: list[str] = []
    fetched_candidates: list[ProjectedModel] = []
    fetched_alignments = 0
    commands: dict[str, list[str]] = {}
    if in_partition is None:
        state, fallback_reason = "not_applicable", "the input's genus is not known, so the partition cannot be said to lack it"
    elif not in_partition:
        fetcher = fetcher or NcbiFetcher(cache_dir=options.cache_dir, offline=options.offline)
        say(f"The partition holds no organism of the genus {taxon.genus}: the nearest annotated NCBI assemblies are searched (at most {settings['ncbi_max_assemblies']}).")
        try:
            notes: list[str] = []
            choices = choose_assemblies(fetcher, taxon, notes=notes)
            if not choices:
                state = "no_assemblies"
                fallback_reason = "NCBI lists no annotated assembly of the genus or the family" + (f" ({'; '.join(notes)})" if notes else "")
            else:
                say("  assemblies: " + ", ".join(f"{c.accession} ({c.report.get('organism', {}).get('organism_name')}; {c.rank})" for c in choices))
                fasta, fetched, sources = fetch_proteomes(fetcher, choices, output_dir / "evidence" / WORK_NAME / "ncbi_proteins.faa")
                fallbacks = [_fallback_record(item) for item in fetched]
                state = "used"
                searched = search_fetched_proteins(guard, output_dir, fasta, cpus=cpus, limit=limit)
                commands = dict(searched.commands)
                fetched_alignments = len(searched.alignments)
                built, _ = build_candidates(searched.alignments, searched.classes, sources.get, method=miniprot_method())
                fetched_candidates = built
                say(f"  {sum(item.proteins for item in fetched)} protein(s) fetched; MetaEuk selected {searched.targets_selected}; {fetched_alignments} alignment(s), {len(built)} complete intact model(s)")
        except (NcbiUnavailable, PredictorError) as exc:
            if state != "used":
                state = "unavailable"
            fallback_reason = str(exc)
            if not (isinstance(exc, NcbiUnavailable) and getattr(fetcher, "offline", False)):
                failures.append(f"the NCBI fallback failed: {exc}")
            say(f"  NCBI fallback not available: {exc}")

    describe = orthodb_sources(organisms, taxon)
    partition_candidates, _ = build_candidates(alignments, classes, describe, method=miniprot_method())
    candidates = sorted([*partition_candidates, *fetched_candidates], key=lambda item: (item.candidate.start, item.candidate.end, item.candidate.strand, item.candidate.candidate_id))
    choice = choose(candidates, kept, guard.sequence, GateParameters.from_defaults())
    table = write_projection_table(output_dir / "candidates" / PROJECTION_TABLE, choice.decisions)
    counts = Counter(item.decision for item in choice.decisions)
    by_candidate_rank = Counter(item.model.rank for item in choice.decisions)
    adopted_rank = Counter(item.model.rank for item in choice.adopted)
    names = [name for name in (*RANKS, UNKNOWN) if by_candidate_rank.get(name)]
    record = RelatedSpeciesRecord(
        state="applied",
        reason=None,
        input_taxon_id=taxon.taxon_id,
        taxon_source=taxon.taxon_source,
        taxon_name=taxon.asked_name,
        taxon_note=taxon.reason,
        closeness="ranked" if taxon.ranked else "unknown",
        input_species=taxon.species,
        input_genus=taxon.genus,
        input_family=taxon.family,
        partition_by_rank=by_rank,
        partition_genus_present=in_partition,
        ncbi_fallback=state,  # type: ignore[arg-type]
        fallback_reason=fallback_reason,
        fallbacks=fallbacks,
        fetches=list(fetcher.fetches) if fetcher is not None else [],
        candidates=len(choice.decisions),
        candidates_by_rank={name: by_candidate_rank[name] for name in names},
        evidence_only=counts.get("evidence_only", 0),
        gate_rejected=counts.get("rejected_by_gate", 0),
        empty_loci=choice.empty_loci,
        adopted=len(choice.adopted),
        adopted_by_rank={name: adopted_rank[name] for name in names if adopted_rank.get(name)},
        lost_to_adopted=counts.get("lost_to_adopted", 0),
        offline=bool(getattr(fetcher, "offline", options.offline)),
        parameters={
            "ncbi_max_assemblies": settings["ncbi_max_assemblies"],
            "ncbi_levels": list(settings["ncbi_levels"]),
            "adoption_order": list(settings["adoption_order"]),
            "miniprot_alignments_partition": len(alignments),
            "miniprot_alignments_fetched": fetched_alignments,
            "alignment_class": CLASS_INTACT,
        },
    )
    note = (
        f"closeness {record.closeness}; {len(choice.decisions)} complete intact projected model(s): {record.evidence_only} overlap a kept model (protein evidence only), "
        f"{record.gate_rejected} rejected by the gate, {record.lost_to_adopted} lost to a better projection, {record.adopted} adopted; NCBI fallback {state}"
    )
    run = GenePredictorRun(
        tool=PROJECTION_TOOL,
        label=PROJECTION_LABEL,
        role="projection",
        state="failed" if failures else "answered",
        reasons=[StepStatusReason(reason=text, count=1) for text in failures],
        note=None if failures else note,
        method=METHOD,
        argv=list(commands.get("miniprot_align", [])),
        parameters={"related_species": record.parameters},
        genes_called=len(choice.adopted),
        wall_time_s=round(time.monotonic() - started, 3),
    )
    return ProjectionOutcome(
        record=record,
        run=run,
        member=GenePredictionMember(tool=PROJECTION_TOOL, label=PROJECTION_LABEL, role="projection", installed=True, run=True),
        adopted=choice.adopted,
        rejected=choice.rejected,
        decisions=choice.decisions,
        files={"projection": table},
    )
