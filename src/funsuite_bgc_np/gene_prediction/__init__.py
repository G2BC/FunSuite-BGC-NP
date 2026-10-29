"""Step 0, Gene Prediction (opt-in; T546, board decision 65, ``docs/gene_prediction.md``).

Predicts the protein-coding genes of one small genomic sequence per input file before BGC Mining, when a run asks for it.
Built so far: the input guard (:mod:`.input_guard`, one sequence per file, a configurable size limit), the command's
skeleton (``funsuite gene-prediction``) and the report (:mod:`.report`, T547: the input block, the closing of a report with its status
level and the summary the dataset carries; the models are ``consolidation.models.GenePredictionReport``). The predictors, the intact-model gate and the outputs come with the cards the
specification names (T548-T551, T555-T559, T562-T570).
"""

from __future__ import annotations

from .input_guard import GuardRefusal, GuardResult, check_single_sequence_input
from .report import GENE_PREDICTION_SUMMARY_KEY, finalize_report, gene_prediction_summary, input_block

#: The default strategy (the user's answer U9 of 2026-10-29: the combination of the predictors). Built by T559; named by
#: ``funsuite gene-prediction --strategy`` and, with T552, by the config key ``gene_prediction.strategy``.
DEFAULT_STRATEGY = "combined"

#: The cards that build the first strategies, named by ``funsuite gene-prediction`` while none is installed.
STRATEGY_CARDS = "T549 (geneML runner), T550 (Tiberius runner) and T559 (default strategy 'combined')"

__all__ = [
    "DEFAULT_STRATEGY",
    "GENE_PREDICTION_SUMMARY_KEY",
    "STRATEGY_CARDS",
    "GuardRefusal",
    "GuardResult",
    "check_single_sequence_input",
    "finalize_report",
    "gene_prediction_summary",
    "input_block",
]
