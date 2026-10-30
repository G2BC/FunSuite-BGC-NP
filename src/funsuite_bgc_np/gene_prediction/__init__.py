"""Step 0, Gene Prediction (opt-in; T546, board decision 65, ``docs/gene_prediction.md``).

Predicts the protein-coding genes of one small genomic sequence per input file before BGC Mining, when a run asks for it.
Built so far: the input guard (:mod:`.input_guard`, one sequence per file, a configurable size limit), the command's
skeleton (``funsuite gene-prediction``), the report (:mod:`.report`, T547: the input block, the closing of a report with its status
level and the summary the dataset carries; the models are ``consolidation.models.GenePredictionReport``), since T548 the installation and pre-flight of the first two predictors
(:mod:`.geneml`, :mod:`.tiberius`, with the pinned-download helpers of :mod:`.assets`) and, since T549, the shape of a predictor runner
(:mod:`.runner`, :mod:`.candidates`), geneML's runner (:func:`.geneml.run_geneml`, ``funsuite geneml``) and the single-predictor strategies
(:mod:`.strategies`); since T550 also Tiberius' runner (:func:`.tiberius.run_tiberius`, ``funsuite tiberius``) and, since T555, Vipsania's (:func:`.vipsania.run_vipsania`,
``funsuite vipsania``; the log both Tiberius and Vipsania write is read by :mod:`.bricks2marble_log`) and, since T556, Helixer's (:func:`.helixer.run_helixer`,
``funsuite helixer``) and, since T557, ANNEVO's (:func:`.annevo.run_annevo`, ``funsuite annevo``; installed by default with a licence notice, ``funsuite setup --skip annevo``
opts out). The intact-model gate, the other predictors and the outputs come with the cards the specification names (T551, T558, T559, T562-T570).
"""

from __future__ import annotations

from .input_guard import GuardRefusal, GuardResult, check_single_sequence_input
from .report import GENE_PREDICTION_SUMMARY_KEY, finalize_report, gene_prediction_summary, input_block

#: The default strategy (the user's answer U9 of 2026-10-29: the combination of the predictors). Built by T559; named by
#: ``funsuite gene-prediction --strategy`` and, with T552, by the config key ``gene_prediction.strategy``.
DEFAULT_STRATEGY = "combined"

#: The cards that build what Step 0 still lacks, named by ``funsuite gene-prediction`` when a strategy has no runner yet: the other
#: single-predictor strategy, the gate and the outputs, and the default strategy. (The runners of geneML, T549, and Tiberius, T550, are built.)
STRATEGY_CARDS = "T551 (the intact-model gate and the outputs) and T559 (default strategy 'combined')"

#: The setup tools (``setup_tools.SETUP_STEPS``) each strategy's predictors need, by strategy name (T548). A strategy whose predictor is not
#: installed fails its pre-flight naming ``funsuite setup --tools <tool>``. ``combined`` lists the predictors that are wrapped so far
#: (geneML, Tiberius, Vipsania, Helixer, ANNEVO); each card that wraps another member (T562 and T563 MetaEuk and the
#: OrthoDB partition, T558 miniprot) adds its tool here, with the strategy cards T549, T550 and T559.
STRATEGY_TOOLS: dict[str, tuple[str, ...]] = {
    "geneml": ("geneml",),
    "tiberius": ("tiberius",),
    "vipsania": ("vipsania",),
    "helixer": ("helixer",),
    "annevo": ("annevo",),
    "combined": ("geneml", "tiberius", "vipsania", "helixer", "annevo"),
}


def strategy_tools(strategy: str | None) -> list[str]:
    """The setup tools a run of ``strategy`` verifies before it starts; ``[]`` for ``None`` (no strategy named: nothing to verify).

    An unknown strategy is a ``ValueError`` naming the known ones, so a misspelt ``--strategy`` fails upfront.
    """
    if strategy is None:
        return []
    try:
        tools = list(STRATEGY_TOOLS[strategy])
    except KeyError:
        raise ValueError(
            f"Unknown gene-prediction strategy {strategy!r}. Known strategies: {', '.join(sorted(STRATEGY_TOOLS))}"
        ) from None
    if strategy != "annevo":
        # A user who opted out of ANNEVO at setup (T557, `funsuite setup --skip annevo`): a strategy with other members runs without it and its report says `opted_out`
        # (T547, T559). The single-predictor strategy `annevo` keeps it, so that its pre-flight refuses to run and says why.
        from .annevo import annevo_opted_out

        if "annevo" in tools and annevo_opted_out():
            tools.remove("annevo")
    return tools


__all__ = [
    "DEFAULT_STRATEGY",
    "GENE_PREDICTION_SUMMARY_KEY",
    "STRATEGY_CARDS",
    "STRATEGY_TOOLS",
    "strategy_tools",
    "GuardRefusal",
    "GuardResult",
    "check_single_sequence_input",
    "finalize_report",
    "gene_prediction_summary",
    "input_block",
]
