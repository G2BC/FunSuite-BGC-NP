"""Gene Prediction's report: the input block from the guard's result and the summary the dataset carries (T547, ``docs/gene_prediction.md`` §7).

The models are :class:`~funsuite_bgc_np.consolidation.models.GenePredictionReport` and its parts (the data contract: ``models.py`` ->
``web/src/types/bgc.ts`` -> ``docs/data_dictionary.md`` §14); the step's status level is
:func:`~funsuite_bgc_np.step_status.gene_prediction_status`. This module holds the conversions a producer and the server's merge share
(the input block of a guard result, the closing of a report with its flag and status, the summary the dataset carries) and the name of
the key the summary has in the dataset. Nothing here predicts anything.
"""

from __future__ import annotations

import os
from collections import Counter

from .. import provenance
from ..consolidation.models import (
    GENE_PREDICTION_GENE_FLAGS,
    GENE_PREDICTION_NO_GENE_FLAG,
    GenePredictionHostSummary,
    GenePredictionInput,
    GenePredictionReport,
    GenePredictionSummary,
    GenePredictorSummary,
    GeneModelSupport,
    GeneRejectionSummary,
    HostModelsRecord,
    WeakFlagSource,
)
from ..pipeline_steps import GENE_PREDICTION
from ..step_status import gene_prediction_status
from ..weak_gene_model import WEAK_GENE_MODEL_KEY, flags_of_gene, host_supports, weak_gene_model
from .genes_per_tool import evidence_loci, evidence_models, genes_by_stage, report_tool_genes
from .input_guard import GuardResult

#: The key of ``metadata`` that holds :class:`GenePredictionSummary` in the dataset the web loads (the server's merge writes it).
GENE_PREDICTION_SUMMARY_KEY = "gene_prediction"


def input_block(guard: GuardResult) -> GenePredictionInput:
    """The report's ``input`` block from an accepted guard result. A refused input has no block: ``ValueError`` (a refused input is
    never reported as an input of the step)."""
    if not guard.accepted or guard.sequence_file is None or guard.file_format is None:
        raise ValueError("only an input the guard accepted is recorded as the input of a Gene Prediction report")
    organism = guard.organism or {}
    return GenePredictionInput(
        path=os.path.abspath(guard.sequence_file),  # absolute as the guard saw it, links not followed (data dictionary §0b: provenance)
        file_format=guard.file_format,
        record_id=guard.record_id or "",
        length_bp=guard.length or 0,
        file_sha256=guard.file_sha256 or "",
        sequence_sha256=guard.sequence_sha256 or "",
        non_acgt_bp=guard.non_acgt_bp,
        organism=organism.get("organism"),
        strain=organism.get("strain"),
        taxonomy=list(organism.get("taxonomy") or []),
        tax_id=organism.get("tax_id"),
        method=guard.method,
    )


def _host_summary(record: HostModelsRecord) -> GenePredictionHostSummary:
    """The host-model record cut down to what a view says (:class:`GenePredictionHostSummary`); every value is the record's own."""
    annotation = record.annotation
    placement = record.placement
    return GenePredictionHostSummary(
        source=record.source,
        status=record.status,
        reason=record.reason,
        requested=record.requested,
        identified_by=record.identified_by,
        offline=record.offline,
        annotation_source=record.annotation_source,
        assembly_accession=record.assembly_accession,
        assembly_name=annotation.assembly_name if annotation else None,
        annotation_name=annotation.name if annotation else None,
        annotation_provider=annotation.provider if annotation else None,
        annotation_pipeline=annotation.pipeline if annotation else None,
        annotation_release=record.annotation_release,
        organism=annotation.organism if annotation else None,
        strain=annotation.strain if annotation else None,
        placement_route=placement.route if placement else None,
        placement_identity=placement.identity if placement else None,
        placement_accession=placement.accession if placement else None,
        placement_start=placement.start if placement else None,
        placement_end=placement.end if placement else None,
        placement_strand=placement.strand if placement else None,
        models_in_span=record.models_in_span,
        models_lifted=record.models_lifted,
        models_intact=record.models_intact,
        defects_by_reason=dict(record.defects_by_reason),
        requests_made=sum(1 for fetch in record.fetches if not fetch.cached),
        answered_from_cache=sum(1 for fetch in record.fetches if fetch.cached),
    )


def _rejections_by_rule(report: GenePredictionReport) -> list[GeneRejectionSummary]:
    """The gate's rejections by rule, in the order the rules first appear in the report, each with the sentence of its first model."""
    counts: Counter[str] = Counter()
    first_reason: dict[str, str | None] = {}
    for model in report.rejected:
        counts[model.rule] += 1
        first_reason.setdefault(model.rule, model.reason)
    return [GeneRejectionSummary(rule=rule, count=count, reason=first_reason[rule]) for rule, count in counts.items()]


def _locus_tag_scheme(report: GenePredictionReport) -> str | None:
    locus_tags = report.metadata.get("locus_tags")
    scheme = locus_tags.get("scheme") if isinstance(locus_tags, dict) else None
    return scheme if isinstance(scheme, str) and scheme.strip() else None


def _components_error(report: GenePredictionReport) -> str | None:
    """Why the report records no Starship components when the step tried (``metadata.starship_components``, T628), else ``None``."""
    record = report.metadata.get("starship_components")
    reason = record.get("reason") if isinstance(record, dict) else None
    return reason if isinstance(reason, str) and reason.strip() else None


def gene_support(report: GenePredictionReport) -> list[GeneModelSupport]:
    """What backs each kept gene of the report, in the report's order (T790, ``GenePredictionSummary.gene_support``). Every value is the gene record's own; the three readings are the
    package's one module (``weak_gene_model.py``: ``weak_gene_model``, ``host_supports`` and ``flags_of_gene``, which derives the flag ``weak_gene_model`` from the recorded counts for a
    report written before the flag existed and adds nothing to one that records it), called here and never copied. A count the report does not record stays ``None``."""
    entries: list[GeneModelSupport] = []
    for gene in report.genes:
        support = gene.support
        entries.append(
            GeneModelSupport(
                locus_tag=gene.locus_tag,
                start=gene.start,
                end=gene.end,
                sources=[source.tool for source in gene.sources],
                predictors_agreeing=support.predictors_agreeing if support is not None else None,
                protein_alignments_intact=support.protein_alignments_intact if support is not None else None,
                curation=gene.curation,
                host_supported=host_supports(gene.curation, gene.host_source),
                projected=gene.projected_from is not None,
                flags=flags_of_gene({"flags": gene.flags, "support": support, "curation": gene.curation, "host_source": gene.host_source}),
                weak=weak_gene_model(support, gene.curation, gene.host_source),
            )
        )
    return entries


def weak_flag_source(report: GenePredictionReport) -> WeakFlagSource:
    """``recorded`` when the report's metadata carries the key ``weak_gene_model`` (Gene Prediction stamped the flag itself, policy 1.21.0), else ``derived`` (T790: a report written
    before it, whose flag :func:`gene_support` derives from the same counts)."""
    return "recorded" if WEAK_GENE_MODEL_KEY in report.metadata else "derived"


def gene_prediction_summary(report: GenePredictionReport, *, read_by_bgc_mining: bool | None = None) -> GenePredictionSummary:
    """What the dataset carries of a Gene Prediction report: the strategy, policy version, limit, input, gene count, the tools with their versions
    and the report's flags, the level it records, the gate's rejections by rule, the host-genome models and the curation counts (T553), the models of the
    protein-evidence tools (T790, ``evidence_models``) and what backs each kept gene (T790, ``gene_support`` and ``weak_flag_source``: the flag ``weak_gene_model`` is
    derived from the recorded counts for a report written before it, so ``gene_flags`` counts it for such a report too).
    Derived from the report and nothing else, except ``read_by_bgc_mining``, which the caller passes: the merge's comparison of the report
    with the BGC Mining report of the dataset (``None``: not compared)."""
    support = gene_support(report)
    flag_counts = Counter(flag for entry in support for flag in entry.flags)  # T790: the flag ``weak_gene_model`` is derived for a report written before it, as the final output's is
    counts = report_tool_genes(report)  # T766: the run records' own counts, or derived from the kept genes for a report written before them
    return GenePredictionSummary(
        strategy=report.strategy,
        policy_version=report.policy_version,
        max_sequence_bp_used=report.max_sequence_bp_used,
        input_record_id=report.input.record_id,
        input_length_bp=report.input.length_bp,
        gene_count=len(report.genes),
        predictors=[
            GenePredictorSummary(
                tool=run.tool,
                label=run.label,
                role=run.role,
                state=run.state,
                version=run.version,
                genes_called=run.genes_called,
                genes_kept=counts[run.tool].kept,
                genes_supported=counts[run.tool].supported,
                evidence_models=evidence_models(run),
                evidence_loci=evidence_loci(run, report),  # T815: starfish's family loci, the Pfam scan's domain loci
                method=run.method,
                note=run.note,
            )
            for run in report.predictors
        ],
        flags=list(report.flags),
        status_level=report.step_status.level if report.step_status is not None else None,
        input_format=report.input.file_format,
        input_organism=report.input.organism,
        input_strain=report.input.strain,
        non_acgt_bp=report.input.non_acgt_bp,
        locus_tag_scheme=_locus_tag_scheme(report),
        gene_flags={flag: flag_counts[flag] for flag in GENE_PREDICTION_GENE_FLAGS if flag_counts[flag]},
        rejected_count=len(report.rejected),
        rejected_by_rule=_rejections_by_rule(report),
        deferred_lesion_loci=len(report.deferred_lesion_loci),
        unsupported_candidates=len(report.unsupported_candidates),
        host_models=_host_summary(report.host_models) if report.host_models is not None else None,
        curation_by_kind=dict(Counter(record.kind for record in report.curation)),
        read_by_bgc_mining=read_by_bgc_mining,
        starship_components=report.starship_components,
        starship_components_error=_components_error(report),
        gene_support=support or None,  # T790: ``None`` for a report with no kept gene (``gene_count`` says 0)
        weak_flag_source=weak_flag_source(report),
        genes_by_stage=genes_by_stage(report.genes),  # T815: every kept gene in the one stage that decided it
    )


def finalize_report(report: GenePredictionReport) -> GenePredictionReport:
    """The report closed by the step: its status level (:func:`~funsuite_bgc_np.step_status.gene_prediction_status`) and, for zero kept
    genes that are a result (a step that did not fail), the flag ``no_gene_predicted``. The one place that flag is decided, so a producer
    builds the report from what it ran and calls this last. The tools, genes and records are untouched."""
    status = gene_prediction_status(report)
    flags = [flag for flag in report.flags if flag != GENE_PREDICTION_NO_GENE_FLAG]
    if not report.genes and status.level != "failed":
        flags.append(GENE_PREDICTION_NO_GENE_FLAG)
    closed = report.model_dump(mode="json")
    closed["flags"] = flags
    closed["step_status"] = status.model_dump(mode="json")
    provenance.stamp_step(closed["metadata"], GENE_PREDICTION)  # T651: the code that wrote this report; T745: and what its pre-flight verified
    return GenePredictionReport.model_validate(closed)
