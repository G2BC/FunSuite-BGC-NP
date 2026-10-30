"""Step 0's strategies (``docs/gene_prediction.md`` §4): which of them can run, and the single-predictor strategies.

A strategy is selected by name (``funsuite gene-prediction --strategy``, later ``gene_prediction.strategy``). The **single-predictor**
strategies run one predictor and stop at its candidates: they exist for tests and comparison (T549 ``geneml``, T550 ``tiberius``, T555 ``vipsania``, T556 ``helixer``, T557 ``annevo``); the
default ``combined`` (T559) runs the predictors one after the other and combines them. :data:`PREDICTOR_RUNNERS` maps a predictor's id to its
runner (:mod:`.runner` describes the shape every runner has); a card that wraps another predictor adds its runner here.

A strategy ends with the candidates of its predictors; the step that follows is the same for every strategy (:func:`~funsuite_bgc_np.gene_prediction.step.finish_step`,
T551): the intact-model gate, the locus tags, the GenBank, the GFF3, the proteins and ``gene_prediction.json``. The standalone ``funsuite geneml`` and
``funsuite tiberius`` stop at the candidates.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from ..reporting import TimeLimit
from .annevo import run_annevo
from .geneml import run_geneml
from .helixer import run_helixer
from .input_guard import GuardResult
from .runner import PredictorResult
from .tiberius import run_tiberius
from .vipsania import run_vipsania

#: A predictor's runner: ``run_<tool>(guard, output_dir, *, cpus, limit, required) -> PredictorResult``.
PredictorRunner = Callable[..., PredictorResult]

#: The runners of the predictors wrapped so far, by the predictor's id (which is also the name of its single-predictor strategy).
PREDICTOR_RUNNERS: dict[str, PredictorRunner] = {
    "geneml": run_geneml,
    "tiberius": run_tiberius,
    "vipsania": run_vipsania,
    "helixer": run_helixer,
    "annevo": run_annevo,
}


#: The name a person reads for each predictor (the run record's ``label``).
PREDICTOR_LABELS: dict[str, str] = {
    "geneml": "geneML",
    "tiberius": "Tiberius",
    "vipsania": "Vipsania",
    "helixer": "Helixer",
    "annevo": "ANNEVO",
}


def runnable_strategies() -> tuple[str, ...]:
    """The strategies that can run now: the single-predictor strategies of the wrapped predictors, in the order they were built."""
    return tuple(PREDICTOR_RUNNERS)


def run_single_predictor_strategy(
    name: str, guard: GuardResult, output_dir: Path, *, cpus: int, limit: TimeLimit
) -> PredictorResult:
    """Run the single-predictor strategy ``name`` (a predictor's id) on an accepted input and return its result.

    The predictor is the one required tool of the strategy: when it fails the step fails (``step_status.gene_prediction_status``), so the
    run record says ``required``. An unknown name is a ``ValueError`` naming the strategies that can run.
    """
    try:
        runner = PREDICTOR_RUNNERS[name]
    except KeyError:
        raise ValueError(
            f"The gene-prediction strategy {name!r} has no runner yet. Strategies that can run: {', '.join(runnable_strategies())}"
        ) from None
    return runner(guard, output_dir, cpus=cpus, limit=limit, required=True)
