"""Gene Prediction's host-genome models: the lookup, the placement, the lift and the gate, from the host assembly NCBI names to the report block (T564,
board decision 65, U12 and U14, ``docs/gene_prediction.md`` §5a).

:func:`run_host_models` is what a strategy calls (T565 curates the consensus with its result, :mod:`.curation`; ``funsuite host-models`` and the
``funsuite gene-prediction --host-models ...`` options run it and record it):

1. **Find the host** (:mod:`~funsuite_bgc_np.gene_prediction.host_lookup`): ``--host-assembly``, the sample sheet, ``DBLINK Assembly:``, the Starbase
   comment, then the organism name. Every step is recorded in ``host_models.lookup``. An assembly with a current paired RefSeq assembly that is
   annotated is replaced by the RefSeq one (RefSeq before GenBank, T561 N2). **An assembly is a host only if it is of the same species AND the same strain as the input**
   (T587, board decision 84: :mod:`~funsuite_bgc_np.gene_prediction.host_identity`); any other assembly, and one whose species or strain is not shown, is ``not_same_strain`` in the lookup,
   counts as no host assembly found and leaves the genes to the predictors.
2. **Place the input on it**, the cheapest reliable route first. ``coordinates``: the Starbase element rows name a sequence of the assembly and an
   interval; only a window around it is fetched (``efetch`` GenBank, with features) and the input is aligned to it. ``contig``: a sequence is named
   without usable coordinates; it is fetched whole (FASTA), the input is aligned to it and a window around the placed span is fetched with its
   features. ``assembly``: the genome package of the assembly (genome FASTA, GFF3, proteins) from the Datasets API, the input aligned to the genome.
   minimap2 2.31 (``-x asm5 -c --eqx --cs -N 50 --secondary=yes``) does every alignment and a placement is accepted at the full-length identity of
   ``TOOL_DEFAULTS["gene_prediction"]["host_models"]["min_identity"]`` (0.99); the host genome is used for the placement only: no tool predicts on it.
3. **Lift the host models** through the alignment base by base and **judge them with the intact-model gate** on the host and on the input
   (:mod:`~funsuite_bgc_np.gene_prediction.host_models`); a host annotation error, a lift artefact and an intact model are told apart.
4. **Write** ``host_model_defects.tsv`` and ``host_models/`` (the lifted models as a GFF3 that ``gt gff3validator`` checks, and as a table), and build the
   report's ``host_models`` block, ``host_curation`` run record and strategy member.

``--host-models FILE`` (a GFF3 in the input's coordinates, with an optional ``<FILE>.provenance.json``) skips 1-3: the file is judged by the gate and its
source tier is ``user_supplied`` unless the sidecar says RefSeq or GenBank. The file is never found in the sample folder (T542 D3).

**The network** is :mod:`~funsuite_bgc_np.gene_prediction.ncbi_fetch` (the decided exception to "no download at run time": cached, recorded, loud).
A fetch that fails, or that ``--offline`` finds missing from the cache, makes the status ``unavailable`` with the reason and the run record
``failed`` (a supporting tool: the step is ``degraded``); a host that cannot be had is never an empty result.
"""

from __future__ import annotations

import json
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO

from ..consolidation.genome_io import read_gff3_gene_models
from ..consolidation.models import (
    GenePredictionMember,
    GenePredictorRun,
    HostAnnotation,
    HostAnnotationSource,
    HostFetch,
    HostIdentityCheck,
    HostLookupAttempt,
    HostLookupOutcome,
    HostModelsRecord,
    HostModelsStatus,
    HostPlacement,
    HostValidation,
    StepStatusReason,
)
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit
from .candidates import GeneCandidate, candidates_from_models, normalise_gff3
from .gate import GateParameters
from .host_lookup import (
    AnnotatedAssembly,
    ElementRow,
    HostHints,
    HostSequence,
    NoAnnotation,
    choose_annotation,
    host_sequences,
    lookup_sources,
    normalise_name,
    rank_taxon_reports,
    read_hints,
    resolve_sequence,
    strain_names,
)
from .host_models import (
    HOST_FILE_METHOD,
    HOST_LIFT_METHOD,
    HOST_TOOL,
    LiftedModel,
    ParsedHost,
    counts,
    judge_file_candidates,
    judge_transcripts,
    read_fasta_proteins,
    region_lines,
    transcripts_from_genbank,
    transcripts_from_gff3,
    write_defects,
    write_gff3,
    write_lifted,
)
from .host_identity import SAME, check_host_identity
from .input_guard import GuardResult
from .lift import Placement, alignment_map, choose_placements, parse_paf
from .minimap2 import (
    genometools_method,
    genometools_version,
    minimap2_method,
    minimap2_version,
    place,
    validate_gff3,
)
from .ncbi_fetch import NcbiFetcher, NcbiNotFound, NcbiUnavailable, extract_member, package_members
from .related_species import LineageLookup, NameFinder

#: The strategy member and run record of the host-model step (role ``host_curation``, spec §7).
LABEL = "Host-genome models (NCBI)"
DEFECTS_FILE = "host_model_defects.tsv"
WORK_DIR = "host_models"
PROVENANCE_SUFFIX = ".provenance.json"
#: How many rows of the Starbase comment one route tries (they are almost always one interval repeated).
MAX_ROWS = 3

Progress = Callable[[str], None]


@dataclass(frozen=True)
class HostOptions:
    """What the person asked of the host-model step: the explicit host (``host_assembly``, the sample sheet's column), a model file, ``offline`` and
    the cache directory (``None``: the default)."""

    host_assembly: str | None = None
    sample_sheet_assembly: str | None = None
    host_models_file: Path | None = None
    offline: bool = False
    cache_dir: Path | None = None


@dataclass
class HostSide:
    """A host the input was placed on: the route, the host sequence (``sequence``, in the coordinates of ``parsed``'s transcripts and of the
    alignment), the accession it is named by, the placement and its alternates, and ``offset`` (a base of ``sequence`` is base ``i + offset`` of the contig)."""

    route: str
    accession: str
    sequence: str
    parsed: ParsedHost
    placement: Placement
    alternates: int
    offset: int
    argv: list[str]


@dataclass
class HostModelsResult:
    """What :func:`run_host_models` made: the report block, the run record and the member, the intact candidates (in the input's coordinates, for the
    curation of T565, :mod:`.curation`) and every lifted model, and the files written by role."""

    record: HostModelsRecord
    run: GenePredictorRun
    member: GenePredictionMember
    candidates: tuple[GeneCandidate, ...] = ()
    lifted: tuple[LiftedModel, ...] = ()
    files: dict[str, Path] = field(default_factory=dict)
    left_out: dict[str, int] = field(default_factory=dict)

    @property
    def used(self) -> bool:
        return self.record.status == "used"


def host_parameters() -> dict[str, Any]:
    return dict(TOOL_DEFAULTS["gene_prediction"]["host_models"])


def host_member(*, run: bool) -> GenePredictionMember:
    return GenePredictionMember(tool=HOST_TOOL, label=LABEL, role="host_curation", installed=True, run=run)


# ---------------------------------------------------------------------------------------------
# Placement
# ---------------------------------------------------------------------------------------------


class _Context:
    """The state one run shares: the guard, the directories, the fetcher, the limit and the progress sink."""

    def __init__(self, guard: GuardResult, output_dir: Path, fetcher: NcbiFetcher, cpus: int, limit: TimeLimit, progress: Progress | None) -> None:
        self.guard = guard
        self.output_dir = output_dir
        self.work = output_dir / WORK_DIR
        self.fetcher = fetcher
        self.cpus = cpus
        self.limit = limit
        self.params = host_parameters()
        self.progress = progress or (lambda message: None)
        self.argv: list[str] = []
        self.query = self.work / "input" / f"{safe_name(guard.record_id or 'input')}.fa"
        self.alignments = 0

    def write_query(self) -> None:
        self.query.parent.mkdir(parents=True, exist_ok=True)
        assert self.guard.sequence is not None
        self.query.write_text(f">{self.guard.record_id}\n{self.guard.sequence}\n", encoding="utf-8")

    def align(self, target: Path, label: str) -> tuple[list[Placement], Path]:
        """Run minimap2 of the input on ``target`` and return the placements (best first) and the PAF file."""
        self.alignments += 1
        paf = self.work / "raw" / f"minimap2.{self.alignments}.{safe_name(label)}.paf"
        self.argv = place(self.query, target, paf, cpus=self.cpus, limit=self.limit)
        assert self.guard.length is not None
        return choose_placements(parse_paf(paf.read_text(encoding="utf-8")), self.guard.length), paf

    def accept(self, placements: Sequence[Placement], what: str) -> tuple[Placement, int] | None:
        """The best placement when it reaches ``min_identity`` (and how many others do too), else ``None`` after saying why."""
        minimum = float(self.params["min_identity"])
        if not placements:
            self.progress(f"  {what}: minimap2 found no alignment of the input")
            return None
        best = placements[0]
        if best.identity < minimum:
            self.progress(f"  {what}: best placement {best.target} {best.start:,}-{best.end:,} at identity {best.identity:.4f}, below {minimum}")
            return None
        return best, sum(1 for other in placements[1:] if other.identity >= minimum)


def assembly_version_changed(requested: str, used: str) -> bool:
    """The assembly the person named is another version of the one used (NCBI replaced it): coordinates of the old version do not apply to the new."""
    base_requested, _, version_requested = requested.partition(".")
    base_used, _, version_used = used.partition(".")
    return base_requested.split("_")[-1] == base_used.split("_")[-1] and bool(version_requested) and version_requested != version_used


def safe_name(text: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in text)[:80] or "x"


def _write_fasta(path: Path, name: str, sequence: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f">{name}\n{sequence}\n", encoding="utf-8")
    return path


def _route_coordinates(ctx: _Context, annotated: AnnotatedAssembly, sequence: HostSequence, begin: int, end: int) -> HostSide | None:
    margin = int(ctx.params["region_margin_bp"])
    first, last = max(1, begin - margin), min(sequence.length or end + margin, end + margin)
    ctx.progress(f"  route coordinates: {sequence.accession}:{first:,}-{last:,} (the element rows name {begin:,}-{end:,}); fetching the window with its features")
    genbank = ctx.fetcher.efetch(sequence.accession, "gbwithparts", first, last)
    parsed, host = transcripts_from_genbank(genbank.path.read_text(encoding="utf-8"))
    if len(host) != last - first + 1:
        raise NcbiUnavailable(f"NCBI's window {sequence.accession}:{first}-{last} holds {len(host)} bases, not {last - first + 1}")
    target = _write_fasta(ctx.work / "raw" / f"target.{safe_name(sequence.accession)}.{first}-{last}.fa", f"{sequence.accession}:{first}-{last}", host)
    placements, _ = ctx.align(target, f"coordinates.{sequence.accession}")
    accepted = ctx.accept(placements, f"{sequence.accession}:{first:,}-{last:,}")
    if accepted is None:
        return None
    best, alternates = accepted
    return HostSide("coordinates", sequence.accession, host, parsed, best, alternates, first - 1, ctx.argv)


def _read_contig(path: Path, name: str) -> str:
    for record in SeqIO.parse(str(path), "fasta"):
        if record.id == name:
            return str(record.seq).upper()
    raise NcbiUnavailable(f"{path} holds no sequence named {name}")


def _route_contig(ctx: _Context, annotated: AnnotatedAssembly, sequence: HostSequence) -> HostSide | None:
    if sequence.length and sequence.length > int(ctx.params["contig_max_bp"]):
        ctx.progress(f"  route contig: {sequence.accession} is {sequence.length:,} bp, over contig_max_bp; not fetched whole")
        return None
    ctx.progress(f"  route contig: fetching {sequence.accession} ({sequence.length:,} bp) as FASTA")
    fasta = ctx.fetcher.efetch(sequence.accession, "fasta")
    record = SeqIO.read(str(fasta.path), "fasta")
    contig = str(record.seq).upper()
    if sequence.length and len(contig) != sequence.length:
        raise NcbiUnavailable(f"NCBI's {sequence.accession} holds {len(contig):,} bases, the assembly's sequence report says {sequence.length:,}")
    placements, _ = ctx.align(fasta.path, f"contig.{sequence.accession}")
    accepted = ctx.accept(placements, sequence.accession)
    if accepted is None:
        return None
    best, alternates = accepted
    margin = int(ctx.params["region_margin_bp"])
    first, last = max(1, best.start - margin), min(len(contig), best.end + margin)
    genbank = ctx.fetcher.efetch(sequence.accession, "gbwithparts", first, last)
    parsed, window = transcripts_from_genbank(genbank.path.read_text(encoding="utf-8"), offset=first - 1)
    if window != contig[first - 1 : last]:
        raise NcbiUnavailable(f"NCBI's window {sequence.accession}:{first}-{last} is not the same sequence as the contig it was cut from")
    return HostSide("contig", sequence.accession, contig, parsed, best, alternates, 0, ctx.argv)


def _route_assembly(ctx: _Context, annotated: AnnotatedAssembly) -> HostSide | None:
    accession = annotated.accession
    ctx.progress(f"  route assembly: the genome package of {accession} (genome FASTA, GFF3, proteins) from NCBI Datasets")
    package = ctx.fetcher.genome_package(accession)
    members = package_members(package.path)
    if "genome" not in members or "gff3" not in members:
        raise NcbiUnavailable(f"the genome package of {accession} holds no {' / '.join(r for r in ('genome', 'gff3') if r not in members)} file (it holds {sorted(members)})")
    genome = extract_member(package.path, members["genome"], ctx.fetcher.cache_dir / "datasets" / "package" / f"{accession}.genomic.fna")
    placements, _ = ctx.align(genome, f"assembly.{accession}")
    accepted = ctx.accept(placements, accession)
    if accepted is None:
        return None
    best, alternates = accepted
    margin = int(ctx.params["region_margin_bp"])
    with zipfile.ZipFile(package.path) as bundle:
        with bundle.open(members["gff3"]) as raw:
            region = list(region_lines((line.decode("utf-8") for line in raw), best.target, best.start - margin, best.end + margin))
        parsed = transcripts_from_gff3(region)
        wanted = {t.protein_id for t in parsed.transcripts if t.protein_id}
        proteins: dict[str, str] = {}
        if wanted and "proteins" in members:
            with bundle.open(members["proteins"]) as raw:
                proteins = read_fasta_proteins((line.decode("utf-8") for line in raw), {w for w in wanted if w})
        parsed = transcripts_from_gff3(region, proteins)
    return HostSide("assembly", best.target, _read_contig(genome, best.target), parsed, best, alternates, 0, ctx.argv)


def _place(ctx: _Context, annotated: AnnotatedAssembly, hints: HostHints, notes: list[str], missing: list[str]) -> HostSide | None:
    """Try the routes in order for one annotated assembly: coordinates, contig, assembly. A route that cannot place the input at the accepted identity
    leaves a note; in ``--offline`` mode a route whose data are not in the cache is skipped with a note and the later ones are tried."""
    sequences = host_sequences(ctx.fetcher.sequence_reports(annotated.accession), annotated.source)
    resolved: list[tuple[HostSequence, ElementRow]] = []
    for row in hints.elements:
        if row.contig:
            sequence = resolve_sequence(row.contig, sequences)
            if sequence is not None and (sequence, row) not in resolved:
                resolved.append((sequence, row))
    superseded = assembly_version_changed(annotated.requested, annotated.accession)
    attempts: list[tuple[str, Callable[[], HostSide | None]]] = []
    seen_windows: set[tuple[str, int, int]] = set()
    for sequence, row in resolved[:MAX_ROWS]:
        if row.has_interval and not superseded and (sequence.accession, row.begin or 0, row.end or 0) not in seen_windows:
            seen_windows.add((sequence.accession, row.begin or 0, row.end or 0))
            attempts.append((f"coordinates {sequence.accession}:{row.begin}-{row.end}", lambda s=sequence, r=row: _route_coordinates(ctx, annotated, s, r.begin or 1, r.end or 1)))
    named = []
    for sequence, _ in resolved:
        if sequence.accession not in named:
            named.append(sequence.accession)
            attempts.append((f"contig {sequence.accession}", lambda s=sequence: _route_contig(ctx, annotated, s)))
    attempts.append(("assembly", lambda: _route_assembly(ctx, annotated)))
    for label, attempt in attempts:
        try:
            side = attempt()
        except NcbiNotFound as exc:
            notes.append(f"{label}: {exc}")
            continue
        except NcbiUnavailable as exc:
            if not ctx.fetcher.offline:
                raise
            notes.append(f"{label}: {exc}")
            missing.append(label)
            continue
        if side is not None:
            return side
        notes.append(f"{label}: the input did not place at identity >= {ctx.params['min_identity']}")
    return None


# ---------------------------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------------------------


def _fetches(fetcher: NcbiFetcher) -> list[HostFetch]:
    return list(fetcher.fetches)


def _record_from_side(
    ctx: _Context, annotated: AnnotatedAssembly, side: HostSide, models: Sequence[LiftedModel], lookup: list[HostLookupAttempt], identified_by: Any, requested: str | None
) -> HostModelsRecord:
    placement = side.placement
    summary = counts(models)
    return HostModelsRecord(
        source="ncbi",
        status="used",
        annotation_source=annotated.source,
        assembly_accession=annotated.accession,
        annotation_release=annotated.annotation().release_date,
        accessions=[side.accession],
        placement=HostPlacement(
            route=side.route,
            identity=round(placement.identity, 6),
            accession=side.accession,
            start=placement.start + side.offset,
            end=placement.end + side.offset,
            strand=placement.strand,
            alternate_placements=side.alternates,
            method=minimap2_method(),
            aligner=minimap2_version(TimeLimit.probe("minimap2 --version")),
            parameters=list(ctx.argv[1 : ctx.argv.index("-t")]) if "-t" in ctx.argv else [],
            mismatches=placement.mismatches,
            inserted_bp=placement.inserted,
            deleted_bp=placement.deleted,
        ),
        fetches=_fetches(ctx.fetcher),
        requested=requested,
        identified_by=identified_by,
        lookup=lookup,
        annotation=annotated.annotation(),
        offline=ctx.fetcher.offline,
        **summary,
    )


def _failure(
    ctx_fetcher: NcbiFetcher | None, status: HostModelsStatus, reason: str, lookup: list[HostLookupAttempt], requested: str | None, offline: bool
) -> HostModelsRecord:
    return HostModelsRecord(
        source="ncbi" if status != "not_requested" else "none",
        status=status,
        reason=reason,
        fetches=_fetches(ctx_fetcher) if ctx_fetcher else [],
        requested=requested,
        lookup=lookup,
        offline=offline,
    )


def no_sequenced_host_note(record: HostModelsRecord) -> str:
    """The note of a run whose host is not sequenced (:meth:`HostModelsRecord.no_sequenced_host`): the assemblies tried and the identity asked."""
    accessions = [attempt.value for attempt in record.lookup if attempt.value and attempt.outcome == "placement_failed"]
    count = f"the {len(accessions)} assembl{'y' if len(accessions) == 1 else 'ies'}"
    return (
        f"no sequenced host holds this sequence: {count} of its organism found by name ({', '.join(accessions)}) did not place it at "
        f"identity >= {TOOL_DEFAULTS['gene_prediction']['host_models']['min_identity']}, so the genes were predicted without host-genome models"
    )


def no_host_models_note(record: HostModelsRecord) -> str:
    """The note of a run whose automatic lookup found no host or a host without annotation: the record's own reason."""
    return f"no host-genome models were used ({record.status}: {record.reason or 'the record gives no reason'}), so the genes were predicted without them"


def _run_record(record: HostModelsRecord, argv: Sequence[str], explicit: bool, models: Sequence[LiftedModel], wall: float | None = None) -> GenePredictorRun:
    """The ``host_curation`` run record of a host-model result. ``failed`` when the fetch failed or the input did not place on a host named by the
    option, the sample sheet, the record's DBLINK or the Starbase comment (a supporting tool: the step is ``degraded``) or when an explicitly named
    host could not be used; ``answered`` with a note naming the assemblies when the lookup found the organism's assemblies by name alone and none
    holds the sequence (no sequenced host, T653), and with the record's reason when an automatic lookup found no host or a host without annotation
    (T653: the run asked for host models, so never ``not_requested``)."""
    if record.status == "used":
        proposed = record.models_lifted if record.models_lifted is not None else (record.models_in_span or 0)
        how = f"{record.placement.route} route: {proposed} model(s) lifted" if record.placement else f"model file: {proposed} model(s) read"
        return GenePredictorRun(
            tool=HOST_TOOL,
            label=LABEL,
            role="host_curation",
            state="answered",
            note=f"{record.assembly_accession or 'user-supplied models'} ({record.annotation_source}), {how}, {record.models_intact or 0} intact",
            method=HOST_LIFT_METHOD if record.source == "ncbi" else HOST_FILE_METHOD,
            argv=list(argv),
            parameters={"host_models": host_parameters()},
            genes_called=proposed,
            wall_time_s=wall,
        )
    if not explicit and (record.no_sequenced_host() or record.status in ("no_host", "no_annotation")):
        # T653 (the user's decision of 2026-11-01): the run asked for host models and its own lookup ended with none (the organism's assemblies found by
        # name hold no copy of the sequence, no assembly was identified, or the host found carries no annotation): an answer with a note, never
        # "not requested"; the genes are the predictors' and the protein evidence's
        return GenePredictorRun(
            tool=HOST_TOOL,
            label=LABEL,
            role="host_curation",
            state="answered",
            note=no_sequenced_host_note(record) if record.no_sequenced_host() else no_host_models_note(record),
            method=HOST_LIFT_METHOD,
            argv=list(argv),
            parameters={"host_models": host_parameters()},
            genes_called=0,
            wall_time_s=wall,
        )
    reason = record.reason or record.status
    failed = record.status in ("unavailable", "placement_failed") or (explicit and record.status in ("no_host", "no_annotation"))
    return GenePredictorRun(
        tool=HOST_TOOL,
        label=LABEL,
        role="host_curation",
        state="failed" if failed else "not_requested",
        reasons=[StepStatusReason(reason=f"host_models: {record.status} ({reason})", count=1)],
        method=HOST_LIFT_METHOD,
        parameters={"host_models": host_parameters()},
    )


def not_requested_result() -> HostModelsResult:
    """The result of a run that did not ask for host models (``funsuite gene-prediction`` without the host options)."""
    record = HostModelsRecord(source="none", status="not_requested", reason="the run did not ask for host-genome models")
    run = GenePredictorRun(
        tool=HOST_TOOL,
        label=LABEL,
        role="host_curation",
        state="not_requested",
        reasons=[StepStatusReason(reason="host_models: not_requested (the run did not ask for host-genome models)", count=1)],
    )
    return HostModelsResult(record=record, run=run, member=host_member(run=False))


def _validate(ctx: _Context, gff3: Path) -> HostValidation:
    limit = TimeLimit.probe(f"gt gff3validator of {gff3.name}")
    ok, message = validate_gff3(gff3, limit=limit)
    version = genometools_version(limit)
    return HostValidation(tool="gt gff3validator", version=version, ok=ok, message=message or None, method=genometools_method())


def _finish(
    ctx: _Context,
    record: HostModelsRecord,
    models: Sequence[LiftedModel],
    host_accession: str,
    host_offset: int,
    explicit: bool,
    left_out: dict[str, int],
    wall: float | None = None,
) -> HostModelsResult:
    """Write the files of a used result, validate the GFF3, close the record and build the run and the member."""
    defects = write_defects(ctx.output_dir / DEFECTS_FILE, models, host_accession, host_offset)
    lifted = write_lifted(ctx.work / "lifted.tsv", models, host_accession, host_offset)
    gff3 = write_gff3(ctx.work / "host_models.gff3", ctx.guard.record_id or "input", ctx.guard.length or 0, models)
    validation = _validate(ctx, gff3)
    record = record.model_copy(update={"validation": validation})
    files = {"host_defects": defects, "host_lifted": lifted, "host_gff3": gff3}
    if not validation.ok:
        # the file is not valid GFF3, so the lifted models cannot be used: no count of intact models, the reason in words
        record = record.model_copy(
            update={
                "status": "unavailable",
                "reason": f"the lifted models' GFF3 failed gt gff3validator: {validation.message}",
                "models_lifted": None,
                "models_intact": None,
                "defects_by_reason": {},
            }
        )
    candidates = tuple(m.candidate for m in models if m.intact and m.candidate is not None) if record.status == "used" else ()
    run = _run_record(record, ctx.argv, explicit, models, wall)
    return HostModelsResult(record, run, host_member(run=run.state != "not_requested"), candidates, tuple(models), files, left_out)


def _file_result(ctx: _Context, path: Path) -> HostModelsResult:
    """``--host-models FILE``: the models are already in the input's coordinates; the gate judges them and the sidecar (if any) says where they
    come from."""
    assert ctx.guard.sequence is not None and ctx.guard.record_id is not None and ctx.guard.length is not None
    lookup = [HostLookupAttempt(source="file", value=str(path), outcome="used", reason=None)]
    if not path.is_file():
        record = HostModelsRecord(source="file", status="unavailable", reason=f"--host-models names {path}, which is not a file", lookup=lookup)
        return HostModelsResult(record, _run_record(record, [], True, []), host_member(run=True))
    sidecar = path.with_name(path.name + PROVENANCE_SUFFIX)
    provenance: dict[str, Any] = {}
    if sidecar.is_file():
        try:
            provenance = json.loads(sidecar.read_text(encoding="utf-8"))
        except ValueError as exc:
            record = HostModelsRecord(source="file", status="unavailable", reason=f"{sidecar} is not JSON: {exc}", lookup=lookup)
            return HostModelsResult(record, _run_record(record, [], True, []), host_member(run=True))
    source_word = str(provenance.get("annotation_source") or "user_supplied")
    source: HostAnnotationSource = source_word if source_word in ("refseq", "genbank", "user_supplied") else "user_supplied"  # type: ignore[assignment]
    work = ctx.work
    work.mkdir(parents=True, exist_ok=True)
    normalised = normalise_gff3(path, work / "host_models_file.gff3", tool="the host-models file")
    models_read = read_gff3_gene_models(normalised.path)
    candidates = candidates_from_models(
        models_read, tool=HOST_TOOL, method=HOST_FILE_METHOD, seqid=ctx.guard.record_id, length=ctx.guard.length, source=path
    )
    candidates = [GeneCandidate(**{**c.__dict__, "attributes": {"host_source": source}}) for c in candidates]
    models = judge_file_candidates(candidates, ctx.guard.sequence, GateParameters.from_defaults())
    summary = counts(models, moved=False)
    annotation = None
    if provenance.get("assembly_accession"):
        annotation = HostAnnotation(
            source=source,
            assembly_accession=str(provenance["assembly_accession"]),
            name=provenance.get("annotation_name"),
            provider=provenance.get("provider"),
            pipeline=provenance.get("pipeline"),
            release_date=provenance.get("release_date"),
        )
    record = HostModelsRecord(
        source="file",
        status="used",
        annotation_source=source,
        assembly_accession=provenance.get("assembly_accession"),
        annotation_release=provenance.get("release_date"),
        lookup=lookup,
        annotation=annotation,
        offline=ctx.fetcher.offline,
        identified_by="file",
        requested=str(path),
        **summary,
    )
    return _finish(ctx, record, models, ctx.guard.record_id, 0, True, {})


def run_host_models(
    guard: GuardResult,
    output_dir: Path,
    *,
    options: HostOptions | None = None,
    cpus: int,
    limit: TimeLimit | None = None,
    fetcher: NcbiFetcher | None = None,
    hints: HostHints | None = None,
    progress: Progress | None = None,
    lineage_of: LineageLookup | None = None,
    name_finder: NameFinder | None = None,
) -> HostModelsResult:
    """Find the host, place the input on it, lift and judge its models (the module docstring) and write ``host_model_defects.tsv`` and ``host_models/``.

    ``guard`` is the accepted input; ``options`` carries ``--host-assembly``, ``--host-models``, ``--offline`` and the cache directory. ``lineage_of`` and ``name_finder`` are the pinned NCBI
    Taxonomy's lookups that decide whether an assembly is of the input's species (T587; a test passes stand-ins). The result
    always has a record: a host that cannot be used is a status with its reason (``no_host``, ``no_annotation``, ``unavailable``,
    ``placement_failed``), never an exception; only a program that cannot run (:class:`~.minimap2.Minimap2Error`) raises."""
    import time

    if not guard.accepted or guard.sequence is None:
        raise ValueError("only an input the guard accepted is given host-genome models")
    options = options or HostOptions()
    started = time.monotonic()
    fetcher = fetcher or NcbiFetcher(cache_dir=options.cache_dir, offline=options.offline)
    ctx = _Context(guard, output_dir, fetcher, cpus, limit or TimeLimit.start("gene_prediction"), progress)
    (output_dir / DEFECTS_FILE).unlink(missing_ok=True)
    ctx.write_query()
    if options.host_models_file is not None:
        return _file_result(ctx, options.host_models_file)

    hints = hints or read_hints(guard.sequence_file, guard.file_format, guard.organism)
    sources = lookup_sources(hints, option=options.host_assembly, sample_sheet=options.sample_sheet_assembly)
    lookup: list[HostLookupAttempt] = []
    outcomes: list[tuple[HostLookupOutcome, str]] = []
    explicit_given = any(s.explicit and s.value for s in sources)
    tried: set[str] = set()
    requested: str | None = None
    used: tuple[AnnotatedAssembly, HostSide, Any, str | None] | None = None

    def attempt(source: Any, value: str | None, outcome: HostLookupOutcome, reason: str | None = None, identity: HostIdentityCheck | None = None) -> None:
        lookup.append(HostLookupAttempt(source=source, value=value, outcome=outcome, reason=reason, identity=identity))
        if outcome != "used" and value:
            outcomes.append((outcome, f"{source} {value}: {reason}"))

    def same_organism(source: Any, accession: str, report: Any) -> HostIdentityCheck | None:
        """The identity check of an assembly report (T587): the check when the assembly is of the input's species and strain, else ``None`` after recording why it is not a host."""
        check = check_host_identity(hints, report, lineage_of=lineage_of, name_finder=name_finder)
        if check.verdict == SAME:
            return check
        attempt(source, accession, "not_same_strain", f"not used: {check.reason}", check)
        ctx.progress(f"  {accession}: not a host ({check.verdict}): {check.reason}")
        return None

    def try_assembly(source: Any, accession: str, extra: str | None = None) -> bool:
        nonlocal used, requested
        notes: list[str] = []
        missing: list[str] = []
        ctx.progress(f"Host from {source}: {accession}")
        try:
            annotated = choose_annotation(fetcher, accession)
        except NcbiNotFound as exc:
            attempt(source, accession, "not_found", str(exc))
            return False
        except NoAnnotation as exc:
            attempt(source, accession, "no_annotation", str(exc))
            return False
        except NcbiUnavailable as exc:
            attempt(source, accession, "unavailable", str(exc))
            return False
        identity = same_organism(source, accession, annotated.report)
        if identity is None:
            return False
        a = annotated.annotation()
        ctx.progress(
            f"  annotation: {annotated.accession} ({annotated.source}); {a.name or 'no name'}; provider {a.provider or 'not recorded'}; "
            f"pipeline {a.pipeline or 'not recorded'}; released {a.release_date or 'not recorded'}"
        )
        try:
            side = _place(ctx, annotated, hints, notes, missing)
        except NcbiUnavailable as exc:
            attempt(source, accession, "unavailable", str(exc))
            return False
        except NcbiNotFound as exc:
            attempt(source, accession, "unavailable", str(exc))
            return False
        if side is None:
            if missing and len(missing) == len(notes):
                attempt(source, accession, "unavailable", "offline: " + "; ".join(notes))
            else:
                attempt(source, accession, "placement_failed", "; ".join(notes) or "no route placed the input")
            return False
        placed = f"placed by the {side.route} route at identity {side.placement.identity:.4f}"
        attempt(source, accession, "used", f"{extra}; {placed}" if extra else placed, identity)
        requested = accession
        used = (annotated, side, source, accession)
        return True

    for item in sources:
        if used is not None:
            break
        if item.source == "organism_name":
            continue
        if not item.value:
            attempt(item.source, None, "not_given", "nothing named")
            continue
        if item.problem:
            attempt(item.source, item.value, "not_an_accession", item.problem)
            if item.explicit:
                break  # a host the person named is final, also when it is not an accession
            continue
        if item.value in tried:
            attempt(item.source, item.value, "not_given", "the same assembly was already tried")
            continue
        tried.add(item.value)
        if not try_assembly(item.source, item.value) and (item.explicit or lookup[-1].outcome == "unavailable"):
            break  # a host the person named is final, and an outage would hit the next source too: no other is looked for
    if used is None and not explicit_given and not any(a.outcome == "unavailable" for a in lookup):
        name = next((s for s in sources if s.source == "organism_name"), None)
        if name is None or not name.value:
            attempt("organism_name", None, "not_given", "the record states no organism")
        else:
            try:
                reports = fetcher.taxon_reports(name.value)
            except NcbiNotFound as exc:
                attempt("organism_name", name.value, "not_found", str(exc))
                reports = []
            except NcbiUnavailable as exc:
                attempt("organism_name", name.value, "unavailable", str(exc))
                reports = []
            ranked = rank_taxon_reports(reports, strain=hints.strain, limit=int(ctx.params["name_candidates_max"]))
            if not ranked and not any(a.source == "organism_name" for a in lookup):
                attempt("organism_name", name.value, "not_found", f"NCBI lists no current annotated assembly for {name.value!r}")
            for report in ranked:
                accession = str(report["accession"])
                if accession in tried:
                    continue
                tried.add(accession)
                if same_organism("organism_name", accession, report) is None:  # the listing holds the report: an assembly of another species or strain costs no request
                    continue
                strain = (report.get("organism") or {}).get("infraspecific_names") or {}
                label = f"{name.value} {strain.get('strain') or strain.get('isolate') or ''}".strip()
                wanted = normalise_name(hints.strain)
                match = "the record's strain" if wanted and wanted in strain_names(report) else "another strain or isolate"
                if try_assembly("organism_name", accession, f"{label} ({match})"):
                    break

    wall = time.monotonic() - started
    if used is not None:
        annotated, side, source, _ = used
        assert guard.record_id is not None and guard.length is not None
        host_models = judge_transcripts(
            side.parsed.transcripts,
            host_sequence=side.sequence,
            host_seqid=side.accession,
            amap=alignment_map(side.placement),
            input_sequence=guard.sequence,
            input_seqid=guard.record_id,
            host_source=annotated.source,
            host_offset=side.offset,
        )
        record = _record_from_side(ctx, annotated, side, host_models, lookup, source, requested)
        ctx.progress(
            f"  {side.route} route: {side.accession} {side.placement.start + side.offset:,}-{side.placement.end + side.offset:,} "
            f"({'+' if side.placement.strand == 1 else '-'}) at identity {side.placement.identity:.4f}; {record.models_lifted} model(s) lifted, "
            f"{record.models_intact} intact, defects {record.defects_by_reason or 'none'}"
        )
        return _finish(ctx, record, host_models, side.accession, side.offset, explicit_given, side.parsed.left_out, wall)

    # no host could be used: the most telling reason is the status (an outage before a placement failure before a missing annotation)
    requested = requested or next((a.value for a in lookup if a.value), None)
    for status, outcome in (("unavailable", "unavailable"), ("placement_failed", "placement_failed"), ("no_annotation", "no_annotation")):
        picked = [text for kind, text in outcomes if kind == outcome]
        if picked:
            record = _failure(fetcher, status, "; ".join(picked), lookup, requested, fetcher.offline)  # type: ignore[arg-type]
            break
    else:
        detail = "; ".join(f"{a.source}: {a.reason or a.outcome}" for a in lookup)
        record = _failure(fetcher, "no_host", f"no host assembly could be identified ({detail})", lookup, requested, fetcher.offline)
    ctx.progress(f"host_models: {record.status} ({record.reason})")
    run = _run_record(record, ctx.argv, explicit_given, [])
    result = HostModelsResult(record, run, host_member(run=run.state != "not_requested"))
    write_defects(output_dir / DEFECTS_FILE, [], "")
    result.files["host_defects"] = output_dir / DEFECTS_FILE
    return result
