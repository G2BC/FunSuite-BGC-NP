"""Gene Prediction (opt-in; T546, board decision 65, ``docs/gene_prediction.md``).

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
and the end of every strategy (:mod:`.step`: ``finish_step`` builds and closes the report); since T552 the hand-off to BGC Mining (:mod:`.hand_off`: Gene Prediction's GenBank is read by name when a
run asks for it, and a missing, failed, edited or stale output is refused naming ``funsuite gene-prediction``); since T564 the host-genome models, fetched from NCBI at run
time (the decided exception to "no download at run time": :mod:`.ncbi_fetch`, cached, recorded, loud on failure), looked up (:mod:`.host_lookup`), placed with
minimap2 (:mod:`.minimap2`), lifted base by base (:mod:`.lift`) and judged by the gate (:mod:`.host_models`, :mod:`.host_step`); and, since T559, the combining strategies ``combined``
(the default: the five predictors, the protein evidence, TSEBRA, the relaxed rescue) and ``combined_evm`` (EVidenceModeler in TSEBRA's place): :mod:`.strategies`, :mod:`.combine_tsebra`,
:mod:`.combine_evm`, :mod:`.rescue`. Since T565 the consensus is curated with the intact host models (:mod:`.curation`: retrieval, correction, conflicts, host annotation errors). Since T566 the loci that are still empty are filled with the intact miniprot projections of related species' proteins (:mod:`.related_species`: closeness order, NCBI proteomes when the partition lacks the genus). The cards the specification still names are T567 (Pfam on the DNA) and T570 (uncurated family domains).
"""

from __future__ import annotations

from .input_guard import GuardRefusal, GuardResult, check_single_sequence_input
from .report import GENE_PREDICTION_SUMMARY_KEY, finalize_report, gene_prediction_summary, input_block

#: The default strategy (the user's answer U9 of 2026-10-29: the combination of the predictors). Built by T559; named by
#: ``funsuite gene-prediction --strategy`` and by the config key ``gene_prediction.strategy`` (T552).
DEFAULT_STRATEGY = "combined"

#: The cards that build what Gene Prediction still lacks, named by ``funsuite gene-prediction`` when a registered strategy has no runner. Every strategy has one since T559 (the runners of
#: geneML, T549, Tiberius, T550, Vipsania, T555, Helixer, T556 and ANNEVO, T557, the combining strategies, T559, and the gate and the outputs, T551).
STRATEGY_CARDS = "none (every registered strategy has a runner)"

#: The setup tools Gene Prediction's MetaEuk search needs (T563): the helper environment and the evidence database (``gene_evidence`` requires the OrthoDB partition
#: and the light set, T562). The standalone ``funsuite metaeuk`` verifies them, and so does the strategy ``combined``.
METAEUK_TOOLS: tuple[str, ...] = ("metaeuk", "gene_evidence")

#: The setup tools Gene Prediction's miniprot alignment needs (T558): the helper environment, the OrthoDB partition it extracts the pre-selected proteins from and the light set it
#: aligns in full (``gene_evidence``). The standalone ``funsuite miniprot`` verifies them, and so does the strategy ``combined`` (which lists ``gene_evidence`` once).
MINIPROT_TOOLS: tuple[str, ...] = ("miniprot", "orthodb_pezizomycotina", "gene_evidence")

#: The setup tool the related-species projection reads (T566): the pinned NCBI Taxonomy (``funsuite setup --tools taxdump``) places the input's taxon when the OrthoDB organism table does not hold
#: its species. The combining strategies verify it (a run cannot know before it reads the input whether it will be needed).
PROJECTION_TOOLS: tuple[str, ...] = ("taxdump",)

#: The setup tool the Pfam domain scan reads (T567): the pinned Pfam-A 38.2 (``funsuite setup --tools pfam``; it links InterProScan's copy when that is the same file). The combining strategies
#: verify it (the scan runs in every combined run; it finds domains and never makes a gene).
PFAM_TOOLS: tuple[str, ...] = ("pfam",)

#: The setup tools (``setup_tools.SETUP_STEPS``) each strategy's predictors need, by strategy name (T548). A strategy whose predictor is not
#: installed fails its pre-flight naming ``funsuite setup --tools <tool>``. ``combined`` lists the five predictors (geneML, Tiberius, Vipsania, Helixer, ANNEVO, which a user can opt out of),
#: MetaEuk and miniprot with the evidence they read, and TSEBRA (T559); ``combined_evm`` EVidenceModeler in TSEBRA's place. T566's projection adds ``taxdump`` and T567's domain scan ``pfam``. A card that adds another member adds its tool here.
STRATEGY_TOOLS: dict[str, tuple[str, ...]] = {
    "geneml": ("geneml",),
    "tiberius": ("tiberius",),
    "vipsania": ("vipsania",),
    "helixer": ("helixer",),
    "annevo": ("annevo",),
    "combined": ("geneml", "tiberius", "vipsania", "helixer", "annevo", *METAEUK_TOOLS, *(tool for tool in MINIPROT_TOOLS if tool not in METAEUK_TOOLS), *PROJECTION_TOOLS, *PFAM_TOOLS, "tsebra"),
    "combined_evm": ("geneml", "tiberius", "vipsania", "helixer", "annevo", *METAEUK_TOOLS, *(tool for tool in MINIPROT_TOOLS if tool not in METAEUK_TOOLS), *PROJECTION_TOOLS, *PFAM_TOOLS, "evm"),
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
    "PROJECTION_TOOLS",
    "PFAM_TOOLS",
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
