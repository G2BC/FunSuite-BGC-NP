"""How many of the kept genes each tool of the strategy gave or supports (T766, ``docs/gene_prediction.md`` §7, ``funsuite-heuristic:genes-per-tool``).

``GenePredictorRun.genes_called`` is what a tool proposed before the gate. This module counts the other end: of the genes Gene Prediction KEPT, how many
resulted from each tool, by ONE rule per role, written here and nowhere else. The page prints the numbers (``GenePredictorSummary.genes_kept`` /
``genes_supported``); nothing is counted in the browser. A count is read from the kept genes alone (``sources``, ``support``, ``curation``,
``host_source``, ``projected_from``), so it can be made again from a report on disk, and a gene may count for several tools (a model proposed by
four predictors is kept once and counts for each of them), so the numbers of a column do not add up to the gene count.

======================  =======================================================  ======================================================
role                    ``genes_kept``: kept genes that resulted from the tool    ``genes_supported``: kept genes its evidence supports
======================  =======================================================  ======================================================
``predictor``           the genes whose ``sources`` name the tool                 (none)
``consensus``           the genes that came out of its consensus: ``curation``    (none)
                        is none, ``host_confirmed`` or ``host_model_conflict``
                        (the consensus selected the model and nothing else
                        replaced it; the host kinds leave the selected model in
                        place). A gene the rescue adopted (``single_source``,
                        ``supported_rescue``), a host model, a projection or a
                        family-domain choice is not the consensus's
``projection``          the genes of the related-species projection:              (none)
                        ``curation`` ``homology_projected`` or ``projected_from``
``host_curation``       the genes that came from a host model: ``curation``       the genes whose CDS structure a lifted host model has
                        ``host_recovered`` (adopted where the consensus had       (``host_confirmed``: the prediction stays, the host
                        none) or ``host_corrected`` (put in place of a            annotation agrees)
                        prediction), or a family-domain choice that chose
                        a host model (``host_source`` set)
``protein_evidence``    (none)                                                   miniprot only: the genes with ``support
                                                                                  .protein_alignments_intact`` > 0 (an intact miniprot
                                                                                  alignment supports the gene, ``rescue.supports``)
other tools             (none: MetaEuk selects the OrthoDB proteins miniprot aligns, starfish and the Pfam scan locate family loci; none
                        of them gives a model, and the family-domain choice is a FunSuite rule over both tools' domain evidence)
======================  =======================================================  ======================================================

A tool that did not answer (``failed``, ``not_requested``) has no count, and neither has a host-model run whose host was not used (it proposed no
model, so it has no gene to count): ``None`` is "not recorded / nothing to count", never ``0``.

The two tools of role ``protein_evidence`` also record how many MODELS their run holds (``GenePredictorSummary.evidence_models``, T790): MetaEuk's
``predictions`` and miniprot's ``candidates``, the keys of their run records' ``parameters`` (:data:`EVIDENCE_MODEL_KEYS`, the one table, read by
:func:`evidence_models`). Those models are never genes (the table above), so the number is beside the counts of kept genes and is not one of them; a tool
that is not a protein-evidence tool, and a run record that holds no such count, has ``None``. ``genes_supported`` of miniprot is ``None`` when the
report keeps no alignment count for any gene (a report written before the combination, or a run in which miniprot did not answer). Since policy 1.20.0 (T767)
every gene of a run in which miniprot answered records the count, whichever stage kept it (``strategies._support_of``), a model the family-domain choice put in place
included; a gene of an older report that records none is not counted. The same function is used by the producer (``step.finish_step`` stamps the run records, and the
report's ``metadata.genes_per_tool`` says so) and by the summary of a report written before T766 (``report_tool_genes`` derives the counts from the
kept genes by the same rule).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ..consolidation.models import GenePredictionReport, GenePredictorRun, PredictedGene, heuristic_method

#: The provenance of the counts (they are FunSuite's, not a tool's) and the version of the rule above.
GENES_PER_TOOL_METHOD = heuristic_method("genes-per-tool")
GENES_PER_TOOL_RULE_VERSION = 1
#: The key of ``GenePredictionReport.metadata`` that marks a report whose run records carry the counts.
GENES_PER_TOOL_KEY = "genes_per_tool"

#: The tool id of the protein aligner whose intact alignments support the kept genes.
MINIPROT_TOOL = "miniprot"
#: The key of ``GenePredictorRun.parameters`` that holds the number of models each protein-evidence tool's run produced (T790; never a count of genes): MetaEuk's
#: ``predictions`` (its unified exon sets) and miniprot's ``candidates`` (the candidate gene models it made from its complete intact alignments). The one table.
EVIDENCE_MODEL_KEYS: Mapping[str, str] = {"metaeuk": "predictions", MINIPROT_TOOL: "candidates"}
#: The ``curation`` kinds of a kept gene the consensus selected: none, and the two host kinds that leave the selected prediction in place.
CONSENSUS_CURATIONS: tuple[str | None, ...] = (None, "host_confirmed", "host_model_conflict")
#: The ``curation`` kinds of a kept gene that IS a host model: adopted where the consensus had none, or put in place of a differently structured prediction.
HOST_MODEL_CURATIONS: tuple[str, ...] = ("host_recovered", "host_corrected")
#: The ``curation`` kind of a kept prediction whose CDS structure a host model has (the host annotation agrees).
HOST_AGREES_CURATION = "host_confirmed"
FAMILY_CHOICE_CURATION = "family_domain_choice"
PROJECTION_CURATION = "homology_projected"
#: The host-model status that means a host's models were lifted and judged.
HOST_USED = "used"
#: The ``curation`` kinds of a kept gene the relaxed rescue adopted (T559, T584).
RESCUE_CURATIONS: tuple[str, ...] = ("single_source", "supported_rescue")

#: The stages of the strategy that decide a kept gene, in the order the strategy runs them (T815, ``GenePredictionSummary.genes_by_stage``): ``consensus`` (the consensus selected the
#: model and nothing replaced it; with a single-predictor strategy, the predictor's own model), ``host_model`` (the gene is a lifted host model), ``rescue`` (the relaxed rescue adopted it),
#: ``projection`` (a related species' protein projected it) and ``family_domain_choice`` (the family-domain choice put a model with no host source in place). Every kept gene is in
#: exactly one stage, by the predicates the per-tool counts use, so the stage counts add up to the gene count.
GENE_STAGES: tuple[str, ...] = ("consensus", "host_model", "rescue", "projection", "family_domain_choice")

#: The tools whose run finds evidence LOCI and never a model (T815, ``GenePredictorSummary.evidence_loci``): starfish's family loci of the six Starship families
#: (``GenePredictionReport.starfish.loci``) and the Pfam scan's domain loci (``GenePredictionReport.pfam_scan.loci``).
EVIDENCE_LOCI_ROLES: tuple[str, ...] = ("family_finder", "domain_scan")


@dataclass(frozen=True)
class ToolGenes:
    """The two counts of one tool: ``kept`` (kept genes that resulted from it) and ``supported`` (kept genes its evidence supports); ``None``: nothing to count."""

    kept: int | None = None
    supported: int | None = None


NOTHING = ToolGenes()


def rule_record() -> dict[str, object]:
    """The record the report keeps in ``metadata.genes_per_tool``: the provenance of the counts and the rule's version."""
    return {"method": GENES_PER_TOOL_METHOD, "rule_version": GENES_PER_TOOL_RULE_VERSION}


def _is_consensus_gene(gene: PredictedGene) -> bool:
    return gene.curation in CONSENSUS_CURATIONS


def _is_projected_gene(gene: PredictedGene) -> bool:
    return gene.curation == PROJECTION_CURATION or gene.projected_from is not None


def _is_host_model_gene(gene: PredictedGene) -> bool:
    return gene.curation in HOST_MODEL_CURATIONS or (gene.curation == FAMILY_CHOICE_CURATION and gene.host_source is not None)


def _miniprot_supported(genes: Sequence[PredictedGene]) -> int | None:
    recorded = [gene.support.protein_alignments_intact for gene in genes if gene.support is not None and gene.support.protein_alignments_intact is not None]
    if genes and not recorded:
        return None
    return sum(1 for intact in recorded if intact > 0)


def evidence_models(run: GenePredictorRun) -> int | None:
    """How many models a protein-evidence tool's run holds (:data:`EVIDENCE_MODEL_KEYS`), read from the run record; ``None`` for any other tool, for a tool that did not
    answer and where the record holds no such count (an older report, a count that is not a whole number): never ``0`` for "not recorded"."""
    key = EVIDENCE_MODEL_KEYS.get(run.tool)
    if run.role != "protein_evidence" or run.state != "answered" or key is None:
        return None
    value = run.parameters.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def evidence_loci(run: GenePredictorRun, report: GenePredictionReport) -> int | None:
    """How many evidence loci a family finder or a domain scan found (:data:`EVIDENCE_LOCI_ROLES`), read from the report's own record of the run: starfish's family loci, the Pfam
    scan's domain loci. ``None`` for any other tool, for a tool that did not answer and where the report holds no record of the run, never ``0`` for "not recorded"."""
    if run.state != "answered" or run.role not in EVIDENCE_LOCI_ROLES:
        return None
    if run.role == "family_finder":
        return len(report.starfish.loci) if report.starfish is not None else None
    return report.pfam_scan.loci if report.pfam_scan is not None else None


def gene_stage(gene: PredictedGene) -> str | None:
    """The stage of :data:`GENE_STAGES` that decided a kept gene, by the predicates of the per-tool counts (a projection first, then a host model, so a family-domain choice of a host
    model is the host's, as ``genes_kept`` of the host-model run counts it); ``None`` for a curation no kept gene carries (``host_model_defect``)."""
    if _is_projected_gene(gene):
        return "projection"
    if _is_host_model_gene(gene):
        return "host_model"
    if gene.curation == FAMILY_CHOICE_CURATION:
        return "family_domain_choice"
    if gene.curation in RESCUE_CURATIONS:
        return "rescue"
    if _is_consensus_gene(gene):
        return "consensus"
    return None


def genes_by_stage(genes: Sequence[PredictedGene]) -> dict[str, int]:
    """The kept genes by the stage that decided each (:func:`gene_stage`), every stage of :data:`GENE_STAGES` in order, ``0`` included."""
    stages = [gene_stage(gene) for gene in genes]
    return {stage: stages.count(stage) for stage in GENE_STAGES}


def tool_genes(run: GenePredictorRun, genes: Sequence[PredictedGene], host_status: str | None) -> ToolGenes:
    """The counts of one tool run against the kept ``genes`` (the module docstring is the rule). ``host_status`` is the status of the report's host-model
    record (``None``: the report holds none), which decides whether a host-model run has any gene to count."""
    if run.state != "answered":
        return NOTHING
    if run.role == "predictor":
        return ToolGenes(kept=sum(1 for gene in genes if any(source.tool == run.tool for source in gene.sources)))
    if run.role == "consensus":
        return ToolGenes(kept=sum(1 for gene in genes if _is_consensus_gene(gene)))
    if run.role == "projection":
        return ToolGenes(kept=sum(1 for gene in genes if _is_projected_gene(gene)))
    if run.role == "host_curation":
        if host_status != HOST_USED:
            return NOTHING
        return ToolGenes(
            kept=sum(1 for gene in genes if _is_host_model_gene(gene)),
            supported=sum(1 for gene in genes if gene.curation == HOST_AGREES_CURATION),
        )
    if run.role == "protein_evidence" and run.tool == MINIPROT_TOOL:
        return ToolGenes(supported=_miniprot_supported(genes))
    return NOTHING


def count_runs(runs: Sequence[GenePredictorRun], genes: Sequence[PredictedGene], host_status: str | None) -> dict[str, ToolGenes]:
    """The counts of every tool run, by tool id."""
    return {run.tool: tool_genes(run, genes, host_status) for run in runs}


def stamp_runs(runs: Sequence[GenePredictorRun], genes: Sequence[PredictedGene], host_status: str | None) -> list[GenePredictorRun]:
    """The run records with their counts written (``genes_kept``, ``genes_supported``); the producer calls this once the kept genes exist."""
    counts = count_runs(runs, genes, host_status)
    return [run.model_copy(update={"genes_kept": counts[run.tool].kept, "genes_supported": counts[run.tool].supported}) for run in runs]


def report_tool_genes(report: GenePredictionReport) -> Mapping[str, ToolGenes]:
    """The counts of a report's tools: the run records' own where the report was stamped (``metadata.genes_per_tool``), else derived from the report's kept
    genes by the same rule (a report written before T766 keeps no count in its run records; the records themselves are not changed)."""
    if GENES_PER_TOOL_KEY in report.metadata:
        return {run.tool: ToolGenes(kept=run.genes_kept, supported=run.genes_supported) for run in report.predictors}
    host_status = report.host_models.status if report.host_models is not None else None
    return count_runs(report.predictors, report.genes, host_status)
