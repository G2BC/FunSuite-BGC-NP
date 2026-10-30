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
opts out); since T562, the protein
evidence sets built by ``funsuite setup`` (:mod:`.evidence_sets`: the OrthoDB v13.0 Pezizomycotina partition, the light set, the MetaEuk target
database; :mod:`.metaeuk`: the helper environment's pre-flight); since T563 MetaEuk's search of that evidence (:func:`.metaeuk.run_metaeuk_search`,
``funsuite metaeuk``; :mod:`.evidence`: the pre-selection of OrthoDB proteins for miniprot and the EVM protein-alignment track; evidence only,
never a gene); and, since T551, the intact-model gate
(:mod:`.gate`), the locus tags (:mod:`.locus_tags`), the files BGC Mining reads (:mod:`.outputs`: the annotated GenBank, the GFF3, the proteins, the rejections)
and the end of every strategy (:mod:`.step`: ``finish_step`` builds and closes the report); since T552 the hand-off to BGC Mining (:mod:`.hand_off`: Step 0's GenBank is read by name when a
run asks for it, and a missing, failed, edited or stale output is refused naming ``funsuite gene-prediction``); since T564 the host-genome models, fetched from NCBI at run
time (the decided exception to "no download at run time": :mod:`.ncbi_fetch`, cached, recorded, loud on failure), looked up (:mod:`.host_lookup`), placed with
minimap2 (:mod:`.minimap2`), lifted base by base (:mod:`.lift`) and judged by the gate (:mod:`.host_models`, :mod:`.host_step`). The combination strategies come with the cards the
specification names (T558, T559, T565-T570).
"""

from __future__ import annotations

from .input_guard import GuardRefusal, GuardResult, check_single_sequence_input
from .report import GENE_PREDICTION_SUMMARY_KEY, finalize_report, gene_prediction_summary, input_block

#: The default strategy (the user's answer U9 of 2026-10-29: the combination of the predictors). Built by T559; named by
#: ``funsuite gene-prediction --strategy`` and, since T552, by the config key ``gene_prediction.strategy`` (which the workflow refuses, naming
#: the card, while Step 0 is enabled and this strategy has no runner).
DEFAULT_STRATEGY = "combined"

#: The cards that build what Step 0 still lacks, named by ``funsuite gene-prediction`` when a strategy has no runner yet: the default strategy
#: ``combined`` (T559). (The runners of geneML, T549, Tiberius, T550, Vipsania, T555, Helixer, T556 and ANNEVO, T557, and the gate and the
#: outputs, T551, are built.)
STRATEGY_CARDS = "T559 (default strategy 'combined')"

#: The setup tools Step 0's MetaEuk search needs (T563): the helper environment and the evidence database (``gene_evidence`` requires the OrthoDB partition
#: and the light set, T562). The standalone ``funsuite metaeuk`` verifies them, and so does the strategy ``combined``.
METAEUK_TOOLS: tuple[str, ...] = ("metaeuk", "gene_evidence")

#: The setup tools Step 0's miniprot alignment needs (T558): the helper environment, the OrthoDB partition it extracts the pre-selected proteins from and the light set it
#: aligns in full (``gene_evidence``). The standalone ``funsuite miniprot`` verifies them, and so does the strategy ``combined`` (which lists ``gene_evidence`` once).
MINIPROT_TOOLS: tuple[str, ...] = ("miniprot", "orthodb_pezizomycotina", "gene_evidence")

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
    "combined": ("geneml", "tiberius", "vipsania", "helixer", "annevo", *METAEUK_TOOLS, *(tool for tool in MINIPROT_TOOLS if tool not in METAEUK_TOOLS)),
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
    "METAEUK_TOOLS",
    "MINIPROT_TOOLS",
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
