"""Step 0's report: the input block from the guard's result and the summary the dataset carries (T547, ``docs/gene_prediction.md`` §7).

The models are :class:`~funsuite_bgc_np.consolidation.models.GenePredictionReport` and its parts (the data contract: ``models.py`` ->
``web/src/types/bgc.ts`` -> ``docs/data_dictionary.md`` §14); the step's status level is
:func:`~funsuite_bgc_np.step_status.gene_prediction_status`. This module holds the conversions a producer and the server's merge share
(the input block of a guard result, the closing of a report with its flag and status, the summary the dataset carries) and the name of
the key the summary has in the dataset. Nothing here predicts anything.
"""

from __future__ import annotations

import os

from ..consolidation.models import (
    GENE_PREDICTION_NO_GENE_FLAG,
    GenePredictionInput,
    GenePredictionReport,
    GenePredictionSummary,
    GenePredictorSummary,
)
from ..step_status import gene_prediction_status
from .input_guard import GuardResult

#: The key of ``metadata`` that holds :class:`GenePredictionSummary` in the dataset the web loads (the server's merge writes it).
GENE_PREDICTION_SUMMARY_KEY = "gene_prediction"


def input_block(guard: GuardResult) -> GenePredictionInput:
    """The report's ``input`` block from an accepted guard result. A refused input has no block: ``ValueError`` (a refused input is
    never reported as an input of the step)."""
    if not guard.accepted or guard.sequence_file is None or guard.file_format is None:
        raise ValueError("only an input the guard accepted is recorded as the input of a Step 0 report")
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


def gene_prediction_summary(report: GenePredictionReport) -> GenePredictionSummary:
    """What the dataset carries of a Step 0 report: the strategy, policy version, limit, input, gene count, the tools with their versions
    and the report's flags, and the level it records. Derived from the report and nothing else."""
    return GenePredictionSummary(
        strategy=report.strategy,
        policy_version=report.policy_version,
        max_sequence_bp_used=report.max_sequence_bp_used,
        input_record_id=report.input.record_id,
        input_length_bp=report.input.length_bp,
        gene_count=len(report.genes),
        predictors=[
            GenePredictorSummary(tool=run.tool, label=run.label, role=run.role, state=run.state, version=run.version)
            for run in report.predictors
        ],
        flags=list(report.flags),
        status_level=report.step_status.level if report.step_status is not None else None,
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
    return GenePredictionReport.model_validate(closed)
