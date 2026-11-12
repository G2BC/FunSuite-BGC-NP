"""The gene flag ``weak_gene_model`` (T783): a kept gene model that one predictor proposed and that neither an intact protein alignment nor a host-genome model supports.

Gene Prediction already writes, for every kept gene, how many predictors proposed this very CDS structure (``support.predictors_agreeing``), how many of the run's intact
miniprot alignments support it (``support.protein_alignments_intact``) and what a host-genome model did with it (``curation``, ``host_source``). The flag is those facts read
together, by ONE function, and nothing else (no new measurement, no tool run, no threshold)::

    weak_gene_model  <=>  protein_alignments_intact == 0  and  predictors_agreeing == 1  and  no host-genome model supports the gene

* **Both counts must be recorded.** A count the step could not make is ``null``, never ``0`` (a run in which miniprot did not answer, a single-predictor strategy, a gene a
  family-domain choice put in place in a report written before policy 1.20.0): such a gene is *not assessed*, ``None``, and carries no flag. Undefined is not weak.
* **Exactly one predictor.** A gene with ``predictors_agreeing == 0`` was proposed by no predictor (a host-genome model or a related-species projection, whose source is
  ``curation`` / ``host_source`` / ``projected_from``): it is not a single-predictor model and carries no flag, whatever its alignments. Two or more predictors, or one intact
  protein alignment, are support: no flag.
* **A host-genome model that supports the gene removes the flag.** The values of ``PredictedGene.curation`` that say a lifted host model backs the gene
  (:data:`HOST_SUPPORTED_CURATIONS`): ``host_confirmed`` (an intact host model has exactly this CDS structure; the prediction stays), ``host_recovered`` (the gene IS the
  host model, adopted where the consensus had none) and ``host_corrected`` (the gene IS the host model, put in place of a differently structured prediction); and
  ``family_domain_choice`` **with a** ``host_source`` (the family-domain choice chose the host's model, so the gene is the host model). Every other value leaves the host
  out: ``host_model_conflict`` (the host model has another structure and the evidence favoured the prediction, so the host model contradicts the gene, which keeps the flag
  when its counts say so, with its ``host_source`` beside it), ``host_model_defect`` (a host model that failed the gate; it is a curation *record*, never the curation of a kept
  gene), and ``single_source``, ``supported_rescue``, ``homology_projected`` and ``family_domain_choice`` with no ``host_source`` (no host model is involved).
* **It is not ``single_source``.** ``single_source`` (T559) is the relaxed rescue's flag: exactly one predictor has a model *there* and no other predictor's model overlaps it. It
  can go with intact protein support and is set for the rescue's adoptions only. ``weak_gene_model`` is the support reading above and is set on every kept gene it holds for,
  whichever stage kept the gene. T287's study calls the genes without an intact alignment and with at most one predictor *weak models*; this flag is that definition with
  the genes no predictor proposed, the genes a host model supports and the genes whose counts are not recorded left out.

The flag is stamped by Gene Prediction on ``PredictedGene.flags`` (``gene_prediction/step.py``), counted in the dataset's ``gene_flags`` and carried by the consolidation to
``GeneFeature.gene_prediction_flags`` (every gene of a Gene Prediction input, in a BGC or not), whence BGC Annotate (``metadata.scope``), the merged report, the final output
(``genes.tsv``, the summaries) and the web read it. A Gene Prediction report written before this flag has the support counts and no flag: :func:`flags_of_gene` derives it by the
same function, so a report on disk gives the same answer as a run today.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from .consolidation.models import heuristic_method
from .results_layout import ResultsLayout
from .step_reports import GENE_PREDICTION_REPORT

#: The flag, the provenance of the reading (the counts are Gene Prediction's; the reading is FunSuite's) and the version of the rule above.
WEAK_GENE_MODEL_FLAG = "weak_gene_model"
WEAK_GENE_MODEL_METHOD = heuristic_method("weak-gene-model")
WEAK_GENE_MODEL_RULE_VERSION = 1
#: The key of ``GenePredictionReport.metadata`` that marks a report whose genes were flagged by the producer.
WEAK_GENE_MODEL_KEY = "weak_gene_model"
#: The ``weak_gene_model`` count column of ``genome_summary.tsv`` and ``starship_summary.tsv`` (empty where no gene records its flags) and the ``genes.tsv`` column.
WEAK_GENE_MODEL_COUNT_COLUMN = "genes_weak_gene_model"
WEAK_GENE_MODEL_GENE_COLUMN = "weak_gene_model"
#: The ``curation`` values that say a lifted host-genome model supports the gene (the module docstring); ``family_domain_choice`` counts only with a ``host_source``.
HOST_SUPPORTED_CURATIONS: tuple[str, ...] = ("host_confirmed", "host_recovered", "host_corrected")
FAMILY_CHOICE_CURATION = "family_domain_choice"


def rule_record() -> dict[str, object]:
    """The record the report keeps in ``metadata.weak_gene_model``: the provenance of the reading and the rule's version."""
    return {"method": WEAK_GENE_MODEL_METHOD, "rule_version": WEAK_GENE_MODEL_RULE_VERSION}


def _count(support: Any, name: str) -> int | None:
    value = support.get(name) if isinstance(support, Mapping) else getattr(support, name, None)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def host_supports(curation: str | None, host_source: str | None = None) -> bool:
    """Whether a gene with this ``curation`` and ``host_source`` is backed by a lifted host-genome model (:data:`HOST_SUPPORTED_CURATIONS`; ``host_model_conflict`` is not)."""
    return curation in HOST_SUPPORTED_CURATIONS or (curation == FAMILY_CHOICE_CURATION and host_source is not None)


def weak_gene_model(support: Any, curation: str | None = None, host_source: str | None = None) -> bool | None:
    """Whether a gene model with this ``support`` (a ``PredictedGeneSupport`` or its JSON dict), ``curation`` and ``host_source`` is a weak gene model (the module docstring is the rule).

    ``True``: no intact protein alignment, exactly one predictor and no host-genome model behind the gene. ``False``: assessed, and supported (an intact alignment, two or more
    predictors or a host model) or not proposed by a predictor. ``None``: not assessed, because the gene records no support or one of the two counts is ``null``."""
    intact = _count(support, "protein_alignments_intact")
    agreeing = _count(support, "predictors_agreeing")
    if intact is None or agreeing is None:
        return None
    return intact == 0 and agreeing == 1 and not host_supports(curation, host_source)


def flags_of_gene(gene: Mapping[str, Any]) -> list[str]:
    """The flags of a kept gene as ``gene_prediction.json`` records it (``genes[]``): the stored ones, plus :data:`WEAK_GENE_MODEL_FLAG` when the support and the host curation say so and the
    report (written before the flag) does not list it. A report from today's step lists it itself, so both agree."""
    flags = [str(flag) for flag in gene.get("flags") or []]
    if WEAK_GENE_MODEL_FLAG not in flags and weak_gene_model(gene.get("support"), gene.get("curation"), gene.get("host_source")) is True:
        flags.append(WEAK_GENE_MODEL_FLAG)
    return flags


def flags_by_locus_tag(sample_dir: Path) -> dict[str, list[str]] | None:
    """The flags of every kept gene of a sample's Gene Prediction report, by locus tag (:func:`flags_of_gene`); ``None`` when the sample has no Gene Prediction report or it cannot
    be read (not recorded, never an empty map)."""
    path = ResultsLayout(sample_dir).locate(GENE_PREDICTION_REPORT)
    if not path.is_file():
        return None
    try:
        genes = json.loads(path.read_text(encoding="utf-8")).get("genes")
    except (OSError, ValueError):
        return None
    if not isinstance(genes, list):
        return None
    return {gene["locus_tag"]: flags_of_gene(gene) for gene in genes if isinstance(gene, Mapping) and gene.get("locus_tag")}


def flagged_gene_tags(genes: Iterable[Mapping[str, Any]]) -> tuple[set[str], set[str]]:
    """``(recorded, flagged)`` locus tags among gene records of a consolidated or merged report (``GeneFeature`` dicts): the genes that record their Gene Prediction flags
    (``gene_prediction_flags`` is a list; ``null`` or absent is not recorded) and, of those, the genes carrying :data:`WEAK_GENE_MODEL_FLAG`. A gene two BGCs list counts once."""
    recorded: set[str] = set()
    flagged: set[str] = set()
    for gene in genes:
        flags = gene.get("gene_prediction_flags")
        tag = gene.get("locus_tag")
        if not isinstance(flags, list) or not tag:
            continue
        recorded.add(tag)
        if WEAK_GENE_MODEL_FLAG in flags:
            flagged.add(tag)
    return recorded, flagged
