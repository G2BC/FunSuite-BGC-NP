"""Central factory for Tool Adapters and Pipeline Strategies in FunSuite-BGC-NP.

Implements the Factory design pattern (GoF) to centralize instantiation of
external tool adapters and interchangeable strategy algorithms. Adding a new tool
or algorithmic method only requires registering it here, without altering declarative
Snakemake rules or pipeline orchestration scripts.
"""

from __future__ import annotations

import logging
from typing import Type

try:
    from .adapters import (
        AdmetAiAdapter,
        AnnevoAdapter,
        AntiSmashAdapter,
        BgcMacMapAdapter,
        BigScapeAdapter,
        CassisAdapter,
        ChamoisAdapter,
        ClassyFireAdapter,
        CazyAdapter,
        CuppAdapter,
        CoreFinderAdapter,
        DeepLoc2Adapter,
        DeepPKAdapter,
        EggnogAdapter,
        FbgmAdapter,
        FunBgcExAdapter,
        GenemlAdapter,
        HelixerAdapter,
        KofamscanAdapter,
        ContpAdapter,
        EffectorpAdapter,
        FunvfpredAdapter,
        BaktfoldAdapter,
        HitecAdapter,
        IcsBgcAdapter,
        InterProScanAdapter,
        LocalizerAdapter,
        MasprAdapter,
        MeropsAdapter,
        MetaeukAdapter,
        MibigBlastAdapter,
        MiniprotAdapter,
        NPClassifierAdapter,
        ParasAdapter,
        PhibaseAdapter,
        RefHitsAdapter,
        SmipsAdapter,
        StarfishAdapter,
        TcdbAdapter,
        TiberiusAdapter,
        ToolAdapter,
        VipsaniaAdapter,
    )
    from .strategies import (
        AnnevoGenePredictionStrategy,
        CombinedEvmGenePredictionStrategy,
        CombinedGenePredictionStrategy,
        BgcAnnotateStrategy,
        BgcMacClassificationStrategy,
        BioactivityPredictionStrategy,
        ChemicalClassificationStrategy,
        ConsensusMiningStrategy,
        EnsembleAnnotationStrategy,
        EnsembleBioactivityStrategy,
        EnsembleStructureStrategy,
        GenePredictionStrategy,
        GenemlGenePredictionStrategy,
        HelixerGenePredictionStrategy,
        MasprStructureStrategy,
        MiningStrategy,
        RaichuStructureStrategy,
        StructurePredictionStrategy,
        TiberiusGenePredictionStrategy,
        VipsaniaGenePredictionStrategy,
    )
except (ImportError, ValueError):
    from adapters import (
        AdmetAiAdapter,
        AnnevoAdapter,
        AntiSmashAdapter,
        BgcMacMapAdapter,
        BigScapeAdapter,
        CassisAdapter,
        ChamoisAdapter,
        ClassyFireAdapter,
        CazyAdapter,
        CuppAdapter,
        CoreFinderAdapter,
        DeepLoc2Adapter,
        DeepPKAdapter,
        EggnogAdapter,
        FbgmAdapter,
        FunBgcExAdapter,
        GenemlAdapter,
        HelixerAdapter,
        KofamscanAdapter,
        ContpAdapter,
        EffectorpAdapter,
        FunvfpredAdapter,
        BaktfoldAdapter,
        HitecAdapter,
        IcsBgcAdapter,
        InterProScanAdapter,
        LocalizerAdapter,
        MasprAdapter,
        MeropsAdapter,
        MetaeukAdapter,
        MibigBlastAdapter,
        MiniprotAdapter,
        NPClassifierAdapter,
        ParasAdapter,
        PhibaseAdapter,
        RefHitsAdapter,
        SmipsAdapter,
        StarfishAdapter,
        TcdbAdapter,
        TiberiusAdapter,
        ToolAdapter,
        VipsaniaAdapter,
    )
    from strategies import (
        AnnevoGenePredictionStrategy,
        CombinedEvmGenePredictionStrategy,
        CombinedGenePredictionStrategy,
        BgcAnnotateStrategy,
        BgcMacClassificationStrategy,
        BioactivityPredictionStrategy,
        ChemicalClassificationStrategy,
        ConsensusMiningStrategy,
        EnsembleAnnotationStrategy,
        EnsembleBioactivityStrategy,
        EnsembleStructureStrategy,
        GenePredictionStrategy,
        GenemlGenePredictionStrategy,
        HelixerGenePredictionStrategy,
        MasprStructureStrategy,
        MiningStrategy,
        RaichuStructureStrategy,
        StructurePredictionStrategy,
        TiberiusGenePredictionStrategy,
        VipsaniaGenePredictionStrategy,
    )

logger = logging.getLogger(__name__)


class ToolAdapterFactory:
    """Factory for instantiating external bioinformatics tool adapters."""

    _adapters: dict[str, Type[ToolAdapter]] = {
        # ADMET-AI (T40): `funsuite admet-ai`, the upstream `admet_predict` command over the unique
        # SMILES of any BGC Mining, Chemical Structure or Chemical Classification report (workflow/envs/admet_ai.yaml). Bioactivity & Properties itself
        # (`funsuite bioactivity-properties`) runs the same command in-process; this adapter is the
        # standalone tool for any SMILES list.
        "admet_ai": AdmetAiAdapter,
        "antismash": AntiSmashAdapter,
        # BGC-MAC / BGC-MAP (T43): `funsuite bgc-mac` / `funsuite bgc-map`, the upstream code
        # through its batch driver in funsuite-bgc-mac-map (T85) or the unmodified
        # experiment/predict_new.py with config {"upstream_cli": True}.
        "bgc_mac_map": BgcMacMapAdapter,
        "bigscape": BigScapeAdapter,
        "cassis": CassisAdapter,
        # CHAMOIS (T51): `funsuite chamois`, the upstream `chamois predict --cds` command over
        # region GenBank files (FUNSUITE_CHAMOIS_ENV, workflow/envs/chamois.yaml). Chemical Classification itself
        # (`funsuite chemical-classification`) runs the same command in-process; this adapter is the standalone
        # tool for any region GenBank files.
        "chamois": ChamoisAdapter,
        # InterProScan 6 over a genome's proteome (T256): `funsuite interproscan`, standalone. Since decision 41
        # (T316) no rule uses it: the bgc_annotate rule runs InterProScan on the BGC proteins (interproscan_ingest).
        "interproscan": InterProScanAdapter,
        # SMIPS (T35): `funsuite smips`, the upstream smips.pl on InterProScan's TSV of a genome, standalone.
        # Since decision 41 (T316) no rule uses it: SMIPS runs in the bgc_annotate rule on the BGC proteins.
        "smips": SmipsAdapter,
        # ClassyFire REST service (T39): `funsuite classyfire`, RDKit InChIKey -> entity lookup on
        # the Fiehn HTTPS mirror then the Wishart origin, query submission + poll on a miss. Chemical Classification
        # itself (`funsuite chemical-classification`) calls the service in-process; this adapter is the standalone
        # tool for any SMILES list.
        "classyfire": ClassyFireAdapter,
        "corefinder": CoreFinderAdapter,
        # Deep-PK REST service (T91): `funsuite deeppk`, one job over the unique SMILES, polled
        # to a deadline. Bioactivity & Properties itself (`funsuite bioactivity-properties`) calls the service in-process;
        # this adapter is the standalone tool for any SMILES list.
        "deeppk": DeepPKAdapter,
        "fbgm": FbgmAdapter,
        "funbgcex": FunBgcExAdapter,
        # geneML (T549, Gene Prediction): `funsuite geneml`, upstream's `geneml` command as its own process in the funsuite-geneml helper
        # env on the one sequence the Gene Prediction guard accepts (no network: the model is a file of the wheel). Standalone: no rule runs it until
        # T552; `funsuite gene-prediction --strategy geneml` (the "geneml" gene-prediction strategy below) runs the same predictor.
        "geneml": GenemlAdapter,
        "icsbgc": IcsBgcAdapter,
        # MASPR (T37, T190): `funsuite maspr`, upstream's predictor (maspr_server.py's route
        # function) called by a batch driver in the funsuite-maspr helper env, one query per gene,
        # written as the predictions JSON that `funsuite chemical-structure --maspr-output` reads (no
        # server, no port). `funsuite chemical-structure --engine maspr` (the "maspr" structure strategy
        # below) runs the same driver.
        "maspr": MasprAdapter,
        "mibig_blast": MibigBlastAdapter,
        # Upstream NP-Classifier (T38, T191): `funsuite npclassifier`, one local driver process in
        # the funsuite-npclassifier env (no service). Chemical Classification itself (`funsuite chemical-classification`) runs the
        # same driver; this adapter is the standalone tool for any SMILES list.
        "npclassifier": NPClassifierAdapter,
        # PARAS / PARASECT (T232): `funsuite paras`, upstream's A-domain predictors (parasect.api's run_paras /
        # run_parasect) called by a batch driver in the funsuite-paras helper env on the models
        # `funsuite setup --tools paras` installs (no network, no re-training). Standalone for now: Chemical Structure
        # does not call it yet (T243).
        "paras": ParasAdapter,
        # DeepLoc 2.1 (T293, decision 40): `funsuite deeploc2`, the user's own licensed copy run by a batch
        # driver in the funsuite-deeploc2 helper env (Fast model, ESM-1b; no network). Licensed and optional:
        # standalone for now, no rule runs it (T275 wires it into BGC Annotate).
        "deeploc2": DeepLoc2Adapter,
        # Characterized references (T270): `funsuite refhits`, DIAMOND (funsuite-mibig-blast) against the MIBiG, MITE,
        # Swiss-Prot Fungi and FunBGCs databases `funsuite setup --tools refhits` builds, on a sample's BGC proteins or a
        # protein FASTA. Standalone: the bgc_annotate rule runs the same search as its reference_homology annotator.
        "refhits": RefHitsAdapter,
        # eggNOG-mapper (T271, decision 33): `funsuite eggnog`, eggNOG-mapper 3.0.0-beta6 (funsuite-eggnog) with the eggNOG 7
        # data `funsuite setup --tools eggnog` installs, on a sample's BGC proteins or a protein FASTA. Standalone: the
        # bgc_annotate rule runs the same search as its eggnog_mapper annotator.
        "eggnog": EggnogAdapter,
        # KofamScan (T492): `funsuite kofamscan`, KofamScan 1.3.0 (funsuite-kofamscan) with the KOfam profiles `funsuite setup
        # --tools kofamscan` installs, on a sample's BGC proteins or a protein FASTA. Standalone: the bgc_annotate rule runs the
        # same search as its kofamscan annotator.
        "kofamscan": KofamscanAdapter,
        # run_dbcan (T272): `funsuite cazy`, run_dbcan 5.2.9 (funsuite-dbcan) with the dbCAN databases `funsuite setup --tools
        # dbcan` installs, on a sample's BGC proteins or a protein FASTA. Standalone: the bgc_annotate rule runs the same
        # search as its dbcan annotator.
        "cazy": CazyAdapter,
        # CUPP (T339): `funsuite cupp`, CUPP 4.0.0 with its 2023.1 library (the CUPP 2023 release `funsuite setup --tools cupp`
        # installs), on a sample's BGC proteins or a protein FASTA. Standalone: the bgc_annotate rule runs the same search as
        # its opt-in cupp annotator when bgc_annotate.cupp.enabled is true.
        "cupp": CuppAdapter,
        # HIT-EC (T471): `funsuite hitec`, HIT-EC 2.0.0 (funsuite-hitec) with the checkpoint and code `funsuite setup --tools hitec`
        # installs, on a sample's BGC proteins or a protein FASTA. Standalone: the bgc_annotate rule runs the same scoring as its
        # ec_predictor_hitec annotator (on by default; bgc_annotate.hitec.enabled: false turns it off).
        "hitec": HitecAdapter,
        # ConTP (T540): `funsuite contp`, ConTP 1.0.0 (funsuite-contp, a non-commercial licence) with the files `funsuite setup --tools contp`
        # installs, on a sample's BGC proteins or a protein FASTA. Standalone: the bgc_annotate rule runs the same scoring as its contp
        # annotator (on by default; bgc_annotate.contp.enabled: false turns it off).
        "contp": ContpAdapter,
        # MEROPS (T273): `funsuite merops`, DIAMOND (funsuite-mibig-blast) against the MEROPS peptidase and inhibitor units
        # `funsuite setup --tools merops` builds, on a sample's BGC proteins or a protein FASTA. Standalone: the bgc_annotate
        # rule runs the same search as its merops annotator.
        "merops": MeropsAdapter,
        # TCDB (T274): `funsuite tcdb`, DIAMOND (funsuite-mibig-blast) against the TCDB proteins `funsuite setup --tools tcdb`
        # builds, on a sample's BGC proteins or a protein FASTA. Standalone: the bgc_annotate rule runs the same search as
        # its tcdb annotator.
        "tcdb": TcdbAdapter,
        # PHI-base (T679): `funsuite phibase`, DIAMOND (funsuite-mibig-blast) against the plant-host and animal-host partitions of PHI-base 4.19 `funsuite
        # setup --tools phibase` builds, on a sample's BGC proteins or a protein FASTA: a virulence phenotype, never a function. Standalone: the bgc_annotate
        # rule runs the same search as its phibase annotator.
        "phibase": PhibaseAdapter,
        # EffectorP 3.0 (T682): `funsuite effectorp`, python EffectorP.py with WEKA 3.8.4 (funsuite-effectorp, files `funsuite setup --tools effectorp` installs), on a sample's
        # BGC proteins or a protein FASTA: an effector classifier trained on plant-pathogen effectors, E4 at most. Standalone, with no host gate: the bgc_annotate rule runs the
        # same program as its effector_predict annotator, gated to host_context plant or both.
        "effectorp": EffectorpAdapter,
        # LOCALIZER (T831): `funsuite localizer`, python Scripts/LOCALIZER.py with WEKA 3.6.12 (funsuite-localizer, files `funsuite setup --tools localizer` installs), on a sample's BGC
        # proteins or a protein FASTA: where a protein would go INSIDE A PLANT CELL (a chloroplast or mitochondrial transit peptide, a nuclear localization signal), never the fungal cell's
        # localization. Standalone, with no host gate and no signal-peptide cut: the bgc_annotate rule runs the same program as its host_localization annotator, gated to host_context
        # plant or both, on the proteins `localization` found a signal peptide for.
        "localizer": LocalizerAdapter,
        # FunVFPred (T683): `funsuite funvfpred`, upstream's feature functions and random forest in the driver of funsuite-funvfpred (files `funsuite setup --tools funvfpred` installs),
        # on a sample's BGC proteins or a protein FASTA: an animal / human-track virulence classifier, E5 until locally calibrated. Standalone, with no host gate: the bgc_annotate rule
        # runs the same program as its funvfpred annotator, gated to host_context animal or both.
        "funvfpred": FunvfpredAdapter,
        # Baktfold (T287 split (a)): `funsuite baktfold`, `baktfold proteins-predict --cpu` (ProstT5 3Di strings) and `baktfold proteins-compare` (Foldseek against the Swiss-Prot AlphaFold models, AFDBClusters,
        # the PDB and CATH) in funsuite-baktfold, on the database and weights `funsuite setup --tools baktfold` installs, on a sample's BGC proteins or a protein FASTA. Standalone: it transfers no
        # label and no pipeline step runs it yet.
        "baktfold": BaktfoldAdapter,
        # No "raichu" adapter: Chemical Structure is a pipeline stage, not an external CLI tool, so
        # it is a Strategy (``_structure_strategies`` below) that shells out to
        # ``funsuite chemical-structure``. A second, never-instantiated adapter duplicating it
        # was deleted in T44.
        "starfish": StarfishAdapter,
        # Tiberius (T550, Gene Prediction): `funsuite tiberius`, `python -m tiberius.main` as its own process in the funsuite-tiberius helper env with the
        # local weights (never --model_cfg), on the one sequence the Gene Prediction guard accepts, given gzip-compressed so Tiberius cannot clamp its chunk length. Standalone: no rule
        # runs it until T552; `funsuite gene-prediction --strategy tiberius` (the "tiberius" gene-prediction strategy below) runs the same predictor.
        "tiberius": TiberiusAdapter,
        # Vipsania (T555, Gene Prediction): `funsuite vipsania`, `python -m vipsania annotate` as its own process in the funsuite-vipsania helper env with the
        # local model (--model_dir, so Vipsania never downloads), on the one sequence the Gene Prediction guard accepts. Standalone: the rule `gene_prediction` (T552) runs the strategy, not this adapter;
        # `funsuite gene-prediction --strategy vipsania` (the "vipsania" gene-prediction strategy below) runs the same predictor.
        "vipsania": VipsaniaAdapter,
        # Helixer + HelixerPost (T556, Gene Prediction): `funsuite helixer`, `Helixer.py` and `helixer_post_bin` as their own processes in the funsuite-helixer helper env with the
        # local model (--model-filepath, never --lineage, which downloads), on the one sequence the Gene Prediction guard accepts. Standalone: the rule `gene_prediction` (T552) runs the strategy, not this adapter;
        # `funsuite gene-prediction --strategy helixer` (the "helixer" gene-prediction strategy below) runs the same predictor.
        "helixer": HelixerAdapter,
        # ANNEVO (T557, Gene Prediction): `funsuite annevo`, ANNEVO's `annotation.py` as its own process in the funsuite-annevo helper env with the files fetched at setup from the
        # pinned commit, on the one sequence the Gene Prediction guard accepts. Installed by default after a licence notice (non-commercial); `funsuite setup --skip annevo` opts out and this command
        # then refuses to run. Standalone: the rule `gene_prediction` (T552) runs the strategy, not this adapter; `funsuite gene-prediction --strategy annevo` (the "annevo" gene-prediction strategy below) runs the same predictor.
        "annevo": AnnevoAdapter,
        # MetaEuk (T563, Gene Prediction): `funsuite metaeuk`, upstream's `metaeuk` as its own process in the funsuite-metaeuk helper env against the evidence database `funsuite setup
        # --tools gene_evidence` built, on the one sequence the Gene Prediction guard accepts, at MetaEuk's own defaults. It is protein evidence (the OrthoDB proteins miniprot aligns, an EVM protein-alignment
        # track), never a predictor: no candidate and no gene. Standalone: no rule runs it until T552.
        "metaeuk": MetaeukAdapter,
        # miniprot (T558, Gene Prediction): `funsuite miniprot`, upstream's `miniprot` as its own process in the funsuite-miniprot helper env, aligning the light set and the OrthoDB proteins
        # MetaEuk selected to the one sequence the Gene Prediction guard accepts. It is protein evidence (intact alignments as an EVM track, the lesion calls the intact-model gate reads, candidate models),
        # never a gene by itself. Standalone: no rule runs it until a strategy does (T559).
        "miniprot": MiniprotAdapter,
    }

    @classmethod
    def register(cls, name: str, adapter_cls: Type[ToolAdapter]) -> None:
        """Register a new external tool adapter class."""
        cls._adapters[name.lower().strip()] = adapter_cls
        logger.info(f"Registered tool adapter '{name}' -> {adapter_cls.__name__}")

    @classmethod
    def get_adapter(cls, name: str, timeout_min: float | None = None) -> ToolAdapter:
        """Instantiate and return the requested tool adapter by canonical name.

        ``timeout_min`` is the rule's ``timeouts.<name>`` config value (``None``: not set), which
        the adapter applies to its command and forwards as ``--timeout-min`` (T88).
        """
        key = name.lower().strip()
        adapter_cls = cls._adapters.get(key)
        if not adapter_cls:
            available = ", ".join(sorted(cls._adapters.keys()))
            raise ValueError(
                f"Unknown tool adapter '{name}'. Available registered tools: [{available}]"
            )
        return adapter_cls(timeout_min=timeout_min)

    @classmethod
    def list_tools(cls) -> list[str]:
        """Return sorted list of all registered tool adapter names."""
        return sorted(cls._adapters.keys())

    @classmethod
    def list_adapters(cls) -> list[str]:
        """Alias for list_tools returning sorted list of registered tool adapter names."""
        return cls.list_tools()


class StrategyFactory:
    """Factory for instantiating pipeline stage strategies.

    Every registered name maps to distinct code. There are no aliases: a name
    that is not registered raises ``ValueError`` listing the valid choices.
    """

    # BGC Mining (T96, decision 16): the `bgc_consolidation` rule runs run_consolidation.py, which asks
    # get_mining_strategy for the strategy named by `consolidation.strategy` in config/config.yaml
    # and calls its `mine`. workflow/rules/common.smk repeats these names (MINING_STRATEGIES) to
    # refuse an unknown one when the workflow is parsed; a test keeps the two equal.
    _mining_strategies: dict[str, Type[MiningStrategy]] = {
        "consensus": ConsensusMiningStrategy,
    }

    # BGC Annotate (T265): the `bgc_annotate` rule runs run_bgc_annotate.py, which asks get_annotate_strategy for the
    # strategy named by `bgc_annotate.strategy`; common.smk repeats these names (BGC_ANNOTATE_STRATEGIES) to refuse an
    # unknown one when the workflow is parsed, and a test keeps the two equal.
    _annotate_strategies: dict[str, Type[BgcAnnotateStrategy]] = {
        "ensemble": EnsembleAnnotationStrategy,
    }

    # Gene Prediction (T549, board decision 65): `funsuite gene-prediction --strategy <name>`. The default `combined` (T559) runs the five predictors, the
    # protein evidence, TSEBRA and the rescue; `combined_evm` has EVidenceModeler in TSEBRA's place; the single-predictor strategies exist for tests and comparison (geneml,
    # tiberius, vipsania, helixer, annevo). `gene_prediction.strategy` in the config selects one (T552).
    _gene_prediction_strategies: dict[str, Type[GenePredictionStrategy]] = {
        "combined": CombinedGenePredictionStrategy,
        "combined_evm": CombinedEvmGenePredictionStrategy,
        "geneml": GenemlGenePredictionStrategy,
        "tiberius": TiberiusGenePredictionStrategy,
        "vipsania": VipsaniaGenePredictionStrategy,
        "helixer": HelixerGenePredictionStrategy,
        "annevo": AnnevoGenePredictionStrategy,
    }

    _structure_strategies: dict[str, Type[StructurePredictionStrategy]] = {
        "ensemble": EnsembleStructureStrategy,
        "raichu": RaichuStructureStrategy,
        "maspr": MasprStructureStrategy,
    }

    _classification_strategies: dict[str, Type[ChemicalClassificationStrategy]] = {
        "bgc_mac": BgcMacClassificationStrategy,
    }

    _bioactivity_strategies: dict[str, Type[BioactivityPredictionStrategy]] = {
        "ensemble": EnsembleBioactivityStrategy,
    }

    @staticmethod
    def _lookup(
        registry: dict[str, type], name: str, stage: str, config_key: str | None = None
    ) -> type:
        key = name.lower().strip()
        strat_cls = registry.get(key)
        if strat_cls is None:
            available = ", ".join(sorted(registry))
            where = f" (config key '{config_key}')" if config_key else ""
            raise ValueError(
                f"Unknown {stage} strategy '{name}'{where}. Valid choices: [{available}]"
            )
        return strat_cls

    @classmethod
    def list_mining_strategies(cls) -> list[str]:
        """Return sorted valid values for ``consolidation.strategy``."""
        return sorted(cls._mining_strategies)

    @classmethod
    def list_annotate_strategies(cls) -> list[str]:
        """Return sorted valid values for ``bgc_annotate.strategy``."""
        return sorted(cls._annotate_strategies)

    @classmethod
    def list_gene_prediction_strategies(cls) -> list[str]:
        """Return sorted valid values for ``gene_prediction.strategy``."""
        return sorted(cls._gene_prediction_strategies)

    @classmethod
    def list_classification_strategies(cls) -> list[str]:
        """Return sorted valid values for ``chemical_classification.method``."""
        return sorted(cls._classification_strategies)

    @classmethod
    def list_bioactivity_strategies(cls) -> list[str]:
        """Return sorted valid values for ``bioactivity_properties.model``."""
        return sorted(cls._bioactivity_strategies)

    @classmethod
    def get_mining_strategy(cls, name: str = "consensus") -> MiningStrategy:
        return cls._lookup(cls._mining_strategies, name, "mining", "consolidation.strategy")()

    @classmethod
    def get_annotate_strategy(cls, name: str = "ensemble") -> BgcAnnotateStrategy:
        return cls._lookup(cls._annotate_strategies, name, "BGC Annotate", "bgc_annotate.strategy")()

    @classmethod
    def get_gene_prediction_strategy(cls, name: str = "geneml") -> GenePredictionStrategy:
        return cls._lookup(cls._gene_prediction_strategies, name, "gene prediction", "gene_prediction.strategy")()

    @classmethod
    def get_structure_strategy(cls, engine: str = "ensemble") -> StructurePredictionStrategy:
        return cls._lookup(cls._structure_strategies, engine, "structure engine", "chemical_structure.engine")()

    @classmethod
    def get_classification_strategy(cls, method: str = "bgc_mac") -> ChemicalClassificationStrategy:
        return cls._lookup(
            cls._classification_strategies, method, "chemical classification", "chemical_classification.method"
        )()

    @classmethod
    def get_bioactivity_strategy(cls, model: str = "ensemble") -> BioactivityPredictionStrategy:
        return cls._lookup(
            cls._bioactivity_strategies, model, "bioactivity prediction", "bioactivity_properties.model"
        )()
