"""Gene Prediction strategies (T549, T559): the default ``combined`` (T559: the five predictors, MetaEuk and miniprot, TSEBRA, the rescue), ``combined_evm``
(EVidenceModeler in TSEBRA's place) and the single-predictor strategies ``geneml`` (T549), ``tiberius`` (T550), ``vipsania`` (T555), ``helixer`` (T556) and ``annevo`` (T557).

Each runs ``funsuite gene-prediction --strategy <name>`` (the guard, the tools of the strategy, the intact-model gate and the files), the workflow's single way into
the package: the strategy imports none of it.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .base import GenePredictionStrategy, run_step_command

logger = logging.getLogger(__name__)


class SinglePredictorGenePredictionStrategy(GenePredictionStrategy):
    """Gene Prediction with one predictor, via ``funsuite gene-prediction --strategy <name>``: the input guard, the predictor on the one sequence, the
    intact-model gate and the files BGC Mining reads (``<sample_id>.gbk``, ``.gff3``, ``.faa``, ``rejected_models.tsv`` and
    ``gene_prediction.json`` in ``output_dir``; ``docs/gene_prediction.md`` §4.2, §5, §6). ``config["sample_id"]`` (the Snakemake sheet's sample
    id) names the outputs; absent, the command names them after the input. ``predict`` returns the predictor's candidates table, as it always
    did; the rule script (``run_gene_prediction.py``) checks the files it declares. For tests and comparison; the default is ``combined``."""

    name: str = "single_predictor"

    def predict(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
        threads: int | None = None,
    ) -> Path:
        cfg = config or {}
        output_dir.mkdir(parents=True, exist_ok=True)
        input_path = Path(input_path)
        cmd = ["funsuite", "gene-prediction"]
        cmd += ["--assembly", str(input_path)] if input_path.is_file() else [str(input_path)]
        cmd += ["--output-dir", str(output_dir), "--strategy", self.name]
        if cfg.get("sample_id"):
            cmd += ["--sample-id", str(cfg["sample_id"])]  # the outputs are named after the sheet's sample_id (T552), not the input file
        if cfg.get("max_sequence_bp") is not None:
            cmd += ["--max-sequence-bp", str(cfg["max_sequence_bp"])]
        if cfg.get("starfish"):
            cmd.append("--starfish")  # accepted and a no-op since T628 (Gene Prediction always runs starfish's six gene families and the captain calls on its genes); BGC Mining then skips starfish
        run_step_command(
            cmd,
            name=type(self).__name__,
            timeout_key="gene_prediction",
            config=config,
            log_file=log_file,
            threads=threads,
        )
        return output_dir / "candidates" / f"{self.name}.tsv"


class GenemlGenePredictionStrategy(SinglePredictorGenePredictionStrategy):
    """geneML alone (``funsuite gene-prediction --strategy geneml``)."""

    name: str = "geneml"


class TiberiusGenePredictionStrategy(SinglePredictorGenePredictionStrategy):
    """Tiberius alone (``funsuite gene-prediction --strategy tiberius``): the sequence is given gzip-compressed and the run fails if Tiberius clamped
    its chunk length anyway."""

    name: str = "tiberius"


class VipsaniaGenePredictionStrategy(SinglePredictorGenePredictionStrategy):
    """Vipsania alone (``funsuite gene-prediction --strategy vipsania``): the slowest and hungriest predictor of Gene Prediction (13.9 GB at its peak in benchmark v1)."""

    name: str = "vipsania"


class HelixerGenePredictionStrategy(SinglePredictorGenePredictionStrategy):
    """Helixer + HelixerPost alone (``funsuite gene-prediction --strategy helixer``): the quickest predictor of Gene Prediction and the lowest in precision in benchmark v1."""

    name: str = "helixer"


class AnnevoGenePredictionStrategy(SinglePredictorGenePredictionStrategy):
    """ANNEVO alone (``funsuite gene-prediction --strategy annevo``): fails when ANNEVO is not installed or the user opted out of it at setup (``funsuite setup --skip annevo``)."""

    name: str = "annevo"


class CombinedGenePredictionStrategy(SinglePredictorGenePredictionStrategy):
    """The decided default of Gene Prediction (``funsuite gene-prediction --strategy combined``, T559): the five ab initio predictors one after the other, MetaEuk and miniprot over the protein
    evidence, TSEBRA with the hints of miniprot's intact alignments, the relaxed rescue in the loci TSEBRA left empty, the intact-model gate and the locus tags. One tool at a time; Gene Prediction
    needs 16 GB of RAM or more. ``predict`` returns the table of what the combination judged (``candidates/combination.tsv``)."""

    name: str = "combined"

    def predict(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
        threads: int | None = None,
    ) -> Path:
        super().predict(input_path, output_dir, config, log_file, threads)
        return output_dir / "candidates" / "combination.tsv"


class CombinedEvmGenePredictionStrategy(CombinedGenePredictionStrategy):
    """``combined`` with EVidenceModeler 2.1.0 as the consensus (``funsuite gene-prediction --strategy combined_evm``, T559): the weights of the benchmark-v1 precisions (T561 N6)."""

    name: str = "combined_evm"
