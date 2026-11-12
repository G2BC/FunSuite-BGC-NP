"""The end of Gene Prediction: the gate, the locus tags, the files and the report, from the candidates a strategy produced (T551, ``docs/gene_prediction.md`` §5-§7).

:func:`finish_step` is what every strategy ends with: the single-predictor strategies of T549 and T550 call it with their one predictor's
result, and the combination (T559) will call it with the candidates it chose. It judges the candidates (:mod:`.gate`), gives the kept models
their locus tags (:mod:`.locus_tags`), writes the GenBank, the GFF3, the proteins and the rejections (:mod:`.outputs`), builds the report
(``consolidation.models.GenePredictionReport``) and closes it last (:func:`~funsuite_bgc_np.gene_prediction.report.finalize_report`: the status
level and the ``no_gene_predicted`` flag), then writes ``gene_prediction.json``. A step in which no predictor answered writes the report and no
gene file: nothing was predicted, and the files of an earlier run are removed first, so no later step can read them as this run's.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..consolidation.models import (
    CurationKind,
    CurationRecord,
    GenePredictionMember,
    GenePredictionReport,
    FamilyDomainRecord,
    GenePredictionSegment,
    GenePredictorRun,
    HostAnnotationSource,
    PredictedGene,
    PredictedGeneFamily,
    PredictedGeneSource,
    PredictedGeneSupport,
    ProjectedFrom,
    RejectedModel,
    RelatedSpeciesRecord,
    UnsupportedCandidate,
    StarfishCaptain,
    StarshipComponent,
)
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit
from ..weak_gene_model import WEAK_GENE_MODEL_FLAG, WEAK_GENE_MODEL_KEY, weak_gene_model
from ..weak_gene_model import rule_record as weak_gene_model_record
from .candidates import GeneCandidate
from .gate import GateModel, GateParameters, GateResult, LesionAlignment, apply_gate, implied_phases
from .genes_per_tool import GENES_PER_TOOL_KEY, stamp_runs
from .genes_per_tool import rule_record as genes_per_tool_record
from .input_guard import GuardResult
from .locus_tags import LocusTagScheme, assign_locus_tags, locus_tag_prefix
from .outputs import (
    file_sha256,
    output_files,
    remove_previous_outputs,
    write_genbank,
    write_gff3,
    write_host_conflicts,
    write_proteins,
    write_rejected,
    write_unsupported,
)
from .outputs import FAMILY_LOCI_FILE
from .starship_components import COMPONENTS_FILE, write_components_tsv
from .report import finalize_report, input_block

if TYPE_CHECKING:
    from .host_step import HostModelsResult
    from .pfam_scan import PfamScanResult
    from .starfish_families import StarfishFamiliesResult


CandidateKey = tuple[str, str]


@dataclass(frozen=True)
class GeneExtra:
    """What a combining strategy (T559) knows of a model it chose: the predictors that proposed this very CDS structure (``sources``), the counts that back it (``support``) and
    the flags that are not the gate's (``single_source``). Keyed by the model's ``(tool, candidate id)``."""

    sources: tuple[PredictedGeneSource, ...]
    support: PredictedGeneSupport
    flags: tuple[str, ...] = ()
    curation: CurationKind | None = None
    host_source: HostAnnotationSource | None = None
    projected_from: ProjectedFrom | None = None
    family: PredictedGeneFamily | None = None


@dataclass(frozen=True)
class CurationSeed:
    """An event of the combination or of the host-model curation for a model, before its locus tag exists: the kind (``single_source``, ``supported_rescue``, or one of the host kinds of T565),
    the reason in words and the intact protein alignments that support the kept model.

    ``key`` is the kept model it concerns (``None``: no kept model, e.g. a host model with an error that no gene overlaps). A seed with ``start`` / ``end`` / ``strand`` (the host model's own span) is
    always recorded, with the tag of ``key`` when that model was kept; a seed without them (the rescue's) is recorded only for a kept model, at its span. ``details`` are the further fields of the
    :class:`~funsuite_bgc_np.consolidation.models.CurationRecord` (the host model's identifiers, both structures, the alignment counts)."""

    key: CandidateKey | None
    kind: CurationKind
    reason: str
    intact_alignments: int | None = None
    start: int | None = None
    end: int | None = None
    strand: int | None = None
    host_source: HostAnnotationSource | None = None
    details: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class UnsupportedEntry:
    """A model that passed the gate and was not kept, with the model it lost to (``winner``, its key) and the reason in words."""

    tool: str
    candidate_id: str
    start: int
    end: int
    strand: int
    reason: str
    winner: CandidateKey | None = None


@dataclass(frozen=True)
class CombinationRecord:
    """What a combining strategy (``combined``, ``combined_evm``) hands :func:`finish_step` beside the candidates it chose (T559): the per-model extras, the curation events, the
    models that lost, the rejections the gate made before the consensus (per predictor, so that every rejection is reported), the facts of the combination (``metadata``) and
    the files it wrote (``extra_files``, by role, recorded in ``metadata.outputs`` with their sha256). ``related_species`` (T566) is the report's record of the related-species projection."""

    extras: Mapping[CandidateKey, GeneExtra] = field(default_factory=dict)
    curation: Sequence[CurationSeed] = ()
    unsupported: Sequence[UnsupportedEntry] = ()
    rejected_before: Sequence[RejectedModel] = ()
    metadata: Mapping[str, Any] = field(default_factory=dict)
    extra_files: Mapping[str, Path] = field(default_factory=dict)
    related_species: RelatedSpeciesRecord | None = None
    family_choice: Any | None = None  # the :class:`~funsuite_bgc_np.gene_prediction.family_loci.FamilyChoiceResult` of T570 (``None``: neither starfish nor the Pfam scan answered)


@dataclass(frozen=True)
class StepOutcome:
    """What :func:`finish_step` made: the closed report, the files it wrote by role, the gate's answer and the kept models with their tags."""

    report: GenePredictionReport
    files: Mapping[str, Path]
    gate: GateResult
    tagged: tuple[tuple[str, GateModel], ...] = field(default_factory=tuple)

    @property
    def failed(self) -> bool:
        return self.report.step_status is not None and self.report.step_status.level == "failed"


def predicted_gene(tag: str, model: GateModel, extra: GeneExtra | None = None) -> PredictedGene:
    """The report's :class:`PredictedGene` for a kept model: its tag, span, segments (each with the GFF3 phase it has in the GenBank and the GFF3),
    ``codon_start``, partial ends, sequence key, the tool that proposed it and the flags. ``support.predictors_agreeing`` is 1 (this model's own
    proposal) for a single-predictor strategy; a combining strategy (T559) gives ``extra``: the predictors that proposed this very CDS structure, the protein
    alignments that support it or flag a lesion over it, and its own flags (``single_source``). The flag ``weak_gene_model`` (T783) is read from the support and the host curation the gene records, here and
    nowhere else (:func:`~funsuite_bgc_np.weak_gene_model.weak_gene_model`): no intact protein alignment and exactly one predictor, both counts recorded, and no host-genome model behind the gene."""
    candidate = model.candidate
    transcript_order = list(model.segments) if model.strand == 1 else list(reversed(model.segments))
    lengths = [end - start + 1 for start, end in transcript_order]
    phases = dict(zip(transcript_order, implied_phases(lengths, model.codon_start - 1), strict=True))
    support = extra.support if extra else PredictedGeneSupport(predictors_agreeing=1)
    flags = [*model.flags, *(extra.flags if extra else ())]
    if weak_gene_model(support, extra.curation if extra else None, extra.host_source if extra else None):
        flags.append(WEAK_GENE_MODEL_FLAG)
    return PredictedGene(
        locus_tag=tag,
        start=model.start,
        end=model.end,
        strand=model.strand,
        segments=[GenePredictionSegment(start=start, end=end, phase=phases[(start, end)]) for start, end in model.segments],
        codon_start=model.codon_start,
        partial_5=model.partial_5,
        partial_3=model.partial_3,
        protein_key=model.protein_key,
        sources=list(extra.sources) if extra else [PredictedGeneSource(tool=candidate.tool, method=candidate.method, candidate_id=candidate.candidate_id)],
        support=support,
        flags=list(dict.fromkeys(flags)),  # type: ignore[arg-type]
        curation=extra.curation if extra else None,
        host_source=extra.host_source if extra else None,
        projected_from=extra.projected_from if extra else None,
        family=extra.family if extra else None,
    )


def finish_step(
    guard: GuardResult,
    output_dir: Path,
    *,
    sample_id: str,
    strategy: str,
    members: Sequence[GenePredictionMember],
    runs: Sequence[GenePredictorRun],
    candidates: Sequence[GeneCandidate],
    labels: Mapping[str, str],
    lesions: Sequence[LesionAlignment] = (),
    metadata: Mapping[str, Any] | None = None,
    host: HostModelsResult | None = None,
    combination: CombinationRecord | None = None,
    starfish: StarfishFamiliesResult | None = None,
    pfam: PfamScanResult | None = None,
    lesions_assessed: bool = False,
    component_scorer: Any = None,
) -> StepOutcome:
    """Gate ``candidates``, tag and write the kept genes, build and close the report and write ``gene_prediction.json`` (the module docstring).

    ``guard`` is the accepted input; ``labels`` maps a predictor's id to the name a reader knows (the ``/inference`` text); ``metadata`` is merged
    into the report's free-form ``metadata`` (the caller's facts, e.g. the CPUs). The rule parameters are ``TOOL_DEFAULTS["gene_prediction"]`` and
    the policy version recorded is its ``policy_version``. A step in which no predictor answered writes the report and no gene file.

    ``host`` (T564) is the result of the host-model step (:func:`~funsuite_bgc_np.gene_prediction.host_step.run_host_models`), run before this:
    its member, its ``host_curation`` run record and its ``host_models`` block join the report, and its files (written already) are recorded in
    ``metadata.outputs``. Without it, the host-model files an earlier run left are removed with the other outputs. The curation of the consensus
    with the host models (T565, :mod:`.curation`) happened in the strategy, before this step: the models it chose are ``candidates`` and its records are in ``combination``
    (``CurationSeed``: the host kinds are recorded here with the tags of the genes they concern, and ``host_model_conflicts.tsv`` is written).

    ``combination`` (T559) is what the strategies ``combined`` and ``combined_evm`` add: ``candidates`` are then the models the consensus and the rescue chose, and the record
    carries what backs each one, the models that lost (``unsupported_candidates.tsv``, the report's ``unsupported_candidates``), the curation events (the rescue's adoptions) and
    the rejections the gate made on each predictor's models before the consensus, so that ``rejected_models.tsv`` still lists every candidate that failed the gate.

    ``starfish`` (T569) is the result of starfish's family finder (:func:`~funsuite_bgc_np.gene_prediction.starfish_families.run_starfish_families`, phase 1,
    run before the genes exist): its member and run record join the report, and once the genes are final and written this step runs phase 2
    (:func:`~funsuite_bgc_np.gene_prediction.starfish_families.call_starfish_captains`) on them, with BGC Mining's own search and parser, and records the
    ``starfish`` block and ``starfish_captains``. No starfish model is ever written as a gene. A phase 2 that fails turns the starfish run into a failed one (the
    step is degraded: starfish is never required); with no gene file (no predictor answered) there are no captain calls. Without it, the starfish files an
    earlier run left are removed with the other outputs.

    ``pfam`` (T567) is the result of the Pfam domain scan (:func:`~funsuite_bgc_np.gene_prediction.pfam_scan.run_pfam_scan`), run before the genes exist: its member and run
    record join the report and, once the genes are final and written, its hits are merged into domain loci, linked to the kept models (a locus no kept model overlaps on its
    strand is empty; an empty locus of a starfish family is registered ``uncurated``), written to ``evidence/domain_loci.tsv`` / ``.gff3`` and recorded in ``report.pfam_scan``. **No gene is
    ever made from a domain.** With no gene file (no predictor answered) the loci are not made; only the hits stay.
    """
    if not guard.accepted or guard.sequence is None or guard.record_id is None:
        raise ValueError("only an input the guard accepted is gated")
    output_dir.mkdir(parents=True, exist_ok=True)
    remove_previous_outputs(
        output_dir, sample_id, keep_host_files=host is not None, keep_starfish_files=starfish is not None, keep_pfam_files=pfam is not None, keep_family_files=True
    )
    params = GateParameters.from_defaults()
    scheme = LocusTagScheme.from_defaults()
    gate = apply_gate(candidates, guard.sequence, params, lesions=lesions)
    if combination is not None and combination.rejected_before:
        everything = sorted([*combination.rejected_before, *gate.rejected], key=lambda r: (r.start, r.end, r.strand, r.tool, r.candidate_id or ""))
        gate = replace(gate, rejected=tuple(everything))
    tagged = tuple(assign_locus_tags(gate.kept, guard.record_id, scheme))
    tag_of = {(model.candidate.tool, model.candidate.candidate_id): tag for tag, model in tagged}
    files = output_files(output_dir, sample_id)
    written: dict[str, Path] = {}
    extras = combination.extras if combination is not None else {}
    unsupported = [
        UnsupportedCandidate(
            tool=item.tool,
            start=item.start,
            end=item.end,
            strand=item.strand,  # type: ignore[arg-type]
            reason=item.reason,
            overlaps_locus_tag=tag_of.get(item.winner) if item.winner is not None else None,
            candidate_id=item.candidate_id,
        )
        for item in (combination.unsupported if combination is not None else ())
    ]
    by_key = {(model.candidate.tool, model.candidate.candidate_id): (tag, model) for tag, model in tagged}
    curation: list[CurationRecord] = []
    for seed in combination.curation if combination is not None else ():
        found = by_key.get(seed.key) if seed.key is not None else None
        if seed.start is None and found is None:
            continue  # a rescue event of a model that did not survive the final gate
        tag, model = found if found is not None else (None, None)
        curation.append(
            CurationRecord(
                kind=seed.kind,
                start=seed.start if seed.start is not None else model.start,  # type: ignore[union-attr]
                end=seed.end if seed.end is not None else model.end,  # type: ignore[union-attr]
                strand=seed.strand if seed.strand is not None else model.strand,  # type: ignore[union-attr,arg-type]
                locus_tag=tag,
                host_source=seed.host_source,
                reason=seed.reason,
                intact_alignments=seed.intact_alignments,
                **dict(seed.details),
            )
        )
    gene_notes: dict[str, dict[str, str]] = {}
    for tag, model in tagged:
        extra = extras.get((model.candidate.tool, model.candidate.candidate_id))
        if extra is not None and (extra.curation or extra.host_source):
            gene_notes[tag] = {name: value for name, value in (("curation", extra.curation), ("host_source", extra.host_source)) if value}
        if extra is not None and extra.projected_from is not None:
            origin = extra.projected_from
            gene_notes.setdefault(tag, {}).update(
                {name: value for name, value in (("projected_protein", origin.protein), ("projected_organism", origin.organism), ("projected_rank", origin.rank)) if value}
            )
    for tag, model in tagged:
        extra = extras.get((model.candidate.tool, model.candidate.candidate_id))
        if extra is not None and extra.family is not None:
            family = extra.family
            gene_notes.setdefault(tag, {}).update(
                {
                    "family": ",".join(family.families),
                    **({"family_domain_coverage": f"{family.domain_coverage:g}"} if family.domain_coverage is not None else {}),
                    "choice": family.choice,
                }
            )
    # no gene file when no predictor answered, or when a tool the strategy cannot do without failed (the consensus of a combining strategy): a stale or empty GenBank is never BGC Mining's input
    if any(run.state == "answered" and run.role == "predictor" for run in runs) and not any(run.required and run.state == "failed" for run in runs):
        written["genbank"] = write_genbank(guard, tagged, files["genbank"], labels=labels, transl_table=params.transl_table)
        written["gff3"] = write_gff3(guard, tagged, files["gff3"], labels=labels, notes=gene_notes)
        written["proteins"] = write_proteins(tagged, files["proteins"])
        written["rejected"] = write_rejected(gate.rejected, files["rejected"])
        if combination is not None:
            written["unsupported"] = write_unsupported(unsupported, files["unsupported"])
            conflicts = [record for record in curation if record.kind == "host_model_conflict"]
            if conflicts:
                written["host_conflicts"] = write_host_conflicts(conflicts, files["host_conflicts"])
    if host is not None:
        written.update({role: path for role, path in host.files.items() if path.is_file()})
    if combination is not None:
        written.update({role: path for role, path in combination.extra_files.items() if path.is_file()})
    starfish_run = starfish.run if starfish is not None else None
    starfish_record = None
    calls = None
    starfish_captains: list[StarfishCaptain] = []
    if starfish is not None:
        if starfish.answered and "genbank" in written:
            from .starfish_families import KeptModel, call_starfish_captains

            calls = call_starfish_captains(
                starfish,
                guard,
                written["genbank"],
                [KeptModel.of(tag, model) for tag, model in tagged],
                output_dir,
                sample_id=sample_id,
                limit=starfish.limit or TimeLimit.start("starfish", None, tool="starfish (gene families)"),
            )
            starfish_run, starfish_record, starfish_captains = calls.run, calls.record, calls.captains
            written.update({role: path for role, path in calls.files.items() if path.is_file()})
        elif starfish.answered:
            written.update({role: path for role, path in starfish.files.items() if path.is_file()})
    pfam_run = pfam.run if pfam is not None else None
    pfam_record = None
    pfam_loci = None
    if pfam is not None:
        if pfam.answered and "genbank" in written:
            from .pfam_scan import finish as finish_pfam
            from .starfish_families import KeptModel as PfamKeptModel

            pfam_loci = finish_pfam(pfam, output_dir, [PfamKeptModel.of(tag, model) for tag, model in tagged])
            pfam_record = pfam_loci.record
            written.update({role: path for role, path in pfam_loci.files.items() if path.is_file()})
        elif pfam.answered:
            written.update({role: path for role, path in pfam.files.items() if path.is_file()})
    family_record = None
    family_result = combination.family_choice if combination is not None else None
    if "genbank" in written and ((starfish is not None and starfish.answered) or (pfam is not None and pfam.answered) or family_result is not None):
        family_record = _family_record(
            family_result, tagged, starfish, starfish_record, starfish_captains, pfam, pfam_loci, calls if starfish is not None and starfish.answered else None, output_dir
        )
        if family_record is not None:
            if family_record.uncurated:
                # the uncurated domains join the final feature files (module docstring of family_loci): the genes were written first because starfish's captain calls read them
                written["genbank"] = write_genbank(guard, tagged, files["genbank"], labels=labels, transl_table=params.transl_table, domains=family_record.uncurated)
                written["gff3"] = write_gff3(guard, tagged, files["gff3"], labels=labels, notes=gene_notes, domains=family_record.uncurated)
            from .family_loci import write_family_loci_tsv

            written["family_loci"] = write_family_loci_tsv(output_dir / FAMILY_LOCI_FILE, family_record)
    components = None
    components_record: dict[str, Any] = {}
    if "genbank" in written and ((starfish is not None and starfish.answered) or (pfam is not None and pfam.answered)):
        try:
            components = _starship_components(guard, tagged, starfish, starfish_captains, calls, pfam, lesions, lesions_assessed, component_scorer)
            written["starship_components"] = write_components_tsv(output_dir / COMPONENTS_FILE, components)
        except (OSError, ValueError, FileNotFoundError, RuntimeError) as exc:
            # the family HMMs could not be read, so no gene's domain coverage (and no state) can be told: nothing is recorded, never a state that was not measured
            components = None
            components_record = {"state": "failed", "reason": f"the Starship components could not be built: {exc}"}
    prefix = locus_tag_prefix(guard.record_id, scheme)
    genes = [predicted_gene(tag, model, extras.get((model.candidate.tool, model.candidate.candidate_id))) for tag, model in tagged]
    runs_closed = stamp_runs(  # T766: how many of the kept genes resulted from each tool, by the one rule of genes_per_tool
        [*runs, *([host.run] if host else []), *([starfish_run] if starfish_run is not None else []), *([pfam_run] if pfam_run is not None else [])],
        genes,
        host.record.status if host else None,
    )
    report = GenePredictionReport(
        sample_id=sample_id,
        created_at=datetime.now(timezone.utc).isoformat(),
        input=input_block(guard),
        max_sequence_bp_used=guard.max_sequence_bp,
        strategy=strategy,
        strategy_members=[*members, *([host.member] if host else []), *([starfish.member] if starfish else []), *([pfam.member] if pfam is not None else [])],
        policy_version=TOOL_DEFAULTS["gene_prediction"]["policy_version"],
        predictors=runs_closed,
        host_models=host.record if host else None,
        starfish=starfish_record,
        starfish_captains=starfish_captains,
        pfam_scan=pfam_record,
        family_domain=family_record,
        starship_components=components,
        genes=genes,
        rejected=list(gate.rejected),
        deferred_lesion_loci=list(gate.deferred_lesion_loci),
        unsupported_candidates=unsupported,
        curation=curation,
        related_species=combination.related_species if combination is not None else None,
        metadata={
            **dict(metadata or {}),
            **({"combination": dict(combination.metadata)} if combination is not None else {}),
            **({"starship_components": components_record} if components_record else {}),
            GENES_PER_TOOL_KEY: genes_per_tool_record(),
            WEAK_GENE_MODEL_KEY: weak_gene_model_record(),
            "gate": gate.as_record(),
            "locus_tags": {
                "scheme": scheme.describe(prefix),
                "prefix": prefix,
                "separator": scheme.separator,
                "digits": scheme.digits,
                "step": scheme.step,
                "keep_dots": scheme.keep_dots,
                "ordered_by": "start position",
            },
            "outputs": {role: {"file": str(path.relative_to(output_dir)), "sha256": file_sha256(path)} for role, path in written.items() if path.is_file()},
        },
    )
    report = finalize_report(report)  # last: the status level and the no_gene_predicted flag
    files["report"].write_text(json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    written["report"] = files["report"]
    return StepOutcome(report=report, files=written, gate=gate, tagged=tagged)


def _starship_components(
    guard: GuardResult,
    tagged: Sequence[tuple[str, GateModel]],
    starfish: StarfishFamiliesResult | None,
    captains: Sequence[StarfishCaptain],
    calls: Any,
    pfam: PfamScanResult | None,
    lesions: Sequence[LesionAlignment],
    lesions_assessed: bool,
    scorer: Any = None,
) -> list[StarshipComponent]:
    """The Starship components of the sequence (T628): one record per family locus of starfish's six families against the final genes, joined from phase 1 and 2 of starfish, the Pfam scan and miniprot's
    lesion calls (:func:`~funsuite_bgc_np.gene_prediction.starship_components.build_components`)."""
    from .starship_components import ComponentModel, build_components

    star_ok = starfish is not None and starfish.answered
    pfam_ok = pfam is not None and pfam.answered
    return build_components(
        contig=guard.record_id or "",
        kept=[ComponentModel.of(tag, model) for tag, model in tagged],
        starfish_loci=starfish.loci if star_ok else (),
        starfish_answered=star_ok,
        starfish_method=starfish.run.method if star_ok and starfish is not None else None,
        captains=captains,
        captains_called=calls is not None and calls.ok,
        pfam_hits=pfam.hits if pfam_ok and pfam is not None else (),
        pfam_method=pfam.scan_method if pfam_ok and pfam is not None else None,
        lesions=lesions,
        lesions_assessed=lesions_assessed,
        scorer=scorer,
    )


def _family_record(
    result: Any,
    tagged: Sequence[tuple[str, GateModel]],
    starfish: StarfishFamiliesResult | None,
    starfish_record: Any,
    captains: Sequence[StarfishCaptain],
    pfam: PfamScanResult | None,
    pfam_loci: Any,
    calls: Any,
    output_dir: Path,
) -> FamilyDomainRecord | None:
    """The report's family-domain record (T570): the family loci against the final models, the choices with their locus tags and the uncurated domains registered now that the genes are final."""
    from .family_loci import KeptSpan, loci_records, parameters_record, register_uncurated

    kept = [KeptSpan(tag, model.start, model.end, model.strand) for tag, model in tagged]
    tag_of = {(model.candidate.tool, model.candidate.candidate_id): tag for tag, model in tagged}
    pfam_answered = pfam is not None and pfam.answered and pfam_loci is not None
    features = register_uncurated(
        pfam.hits if pfam_answered else (),
        [link.locus for link in pfam_loci.links] if pfam_answered else (),
        calls.links if calls is not None and calls.ok else (),
        captains,
        kept,
        scan_method=pfam.scan_method if pfam_answered else None,
        starfish_method=starfish_record.method if starfish_record is not None else None,
        starfish_ran=starfish_record is not None,
    )
    if result is None and not features:
        return None
    sites = [
        site.choice.model_copy(update={"locus_tag": tag_of.get((site.chosen.tool, site.chosen.candidate_id)) if site.chosen is not None else None}) for site in (result.sites if result else ())
    ]
    return FamilyDomainRecord(
        state="failed" if result is not None and result.state == "failed" else "applied",
        reason=result.reason if result is not None else None,
        parameters=parameters_record(),
        hmm=dict(result.hmm) if result is not None else {},
        loci=loci_records(result.loci, kept) if result is not None else [],
        choices=sites,
        uncurated=features,
        repair=dict(result.repair) if result is not None else {},
        replaced=sum(1 for site in sites if site.outcome == "replaced"),
        adopted=sum(1 for site in sites if site.outcome == "adopted"),
        host_conflicts=sum(1 for site in sites if site.host_conflict),
    )
