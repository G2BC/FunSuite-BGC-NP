"""Gene Prediction (opt-in) in a web job: the request a job carries, what the launcher is told, the command the server runs (T553).

A web job runs Gene Prediction only when the launcher's box is ticked (``gene_prediction: true`` in the JSON of ``POST /api/pipeline/start``; the CHAMOIS
pattern of decision 15, T542 D2). The server then runs **the same command as the CLI**, ``funsuite gene-prediction``, as a subprocess of its own
interpreter before BGC Mining, under the job's stop switch (:class:`~funsuite_bgc_np.reporting.ProcessStop`: a cancel terminates it and the
tools it started, T305), and BGC Mining reads Gene Prediction's annotated GenBank by name (``discover_bgcs(from_gene_prediction=True)``, T552), so the
strategy, the input guard, the intact-model gate, the locus tags and the hand-off are the CLI's own code, not a second implementation.

**What the launcher sends** (this module checks it, :func:`parse_gene_prediction_request`):

* ``gene_prediction`` - a JSON boolean, ``false`` unless sent. The two fields below belong to it and are refused (400) without it, never ignored;
* ``gene_prediction_strategy`` - a strategy that can run (``gene_prediction.strategies.runnable_strategies()``). A request that names none runs the decided
  default ``combined`` (T559: the five predictors, the protein evidence, TSEBRA and the rescue); ``combined_evm`` has EVidenceModeler in TSEBRA's place; the
  single-predictor strategies stay listed as "for tests and comparison". The web never runs one predictor in the place of the strategy it was asked for (T552's
  rule: never a silent fallback). The launcher lists the strategies (:func:`gene_prediction_options`, ``GET /api/pipeline/gene-prediction``);
* ``gene_prediction_host_models`` - how the host genome's gene models are had (T564, U14): ``ncbi`` (the default: looked up and fetched from NCBI at run time,
  cached and recorded), ``offline`` (``--offline``: no request is made, the server's NCBI cache is read), ``file`` (a GFF3 the person uploaded for this
  genome, :data:`HOST_MODELS_UPLOAD_NAME`, in place of the NCBI lookup) or ``none`` (no host models).

The web sets no threshold (decision 21): the size limit is ``TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"]`` and the launcher shows it as the server
reports it. The request is stored on the job record (``Job.gene_prediction``) and in ``metadata.parameters.gene_prediction`` of the dataset.

**What a request never carries**: a path. The host-model file is stored by the server (``<upload dir>/.launcher_inputs/<staged sample>/host_models.gff3``) and
named to the command by the server alone (``LAUNCHER_PATH_FIELDS`` still refuses every field that names a path).
"""

from __future__ import annotations

import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..defaults import TOOL_DEFAULTS, resolve_cpus
from ..gene_prediction import DEFAULT_STRATEGY, STRATEGY_TOOLS, strategy_tools
from ..gene_prediction.runner import safe_file_name
from ..gene_prediction.strategies import PREDICTOR_LABELS, is_combining, runnable_strategies
from ..pipeline_steps import GENE_PREDICTION, step_title

#: The ids of Gene Prediction's two cards in ``job_manager.ALL_PIPELINE_TOOLS``: the step's runner (guard, predictors, gate, locus tags and outputs) and the host-genome models.
GENE_PREDICTION_CARD = "gene_prediction"
HOST_MODELS_CARD = "host_models"

HOST_MODE_NCBI = "ncbi"
HOST_MODE_OFFLINE = "offline"
HOST_MODE_FILE = "file"
HOST_MODE_NONE = "none"
#: The ways the host genome's gene models are had, with the sentence the launcher prints for each (the order is the launcher's).
HOST_MODES: tuple[tuple[str, str, str], ...] = (
    (
        HOST_MODE_NCBI,
        "Fetch them from NCBI at run time (default)",
        "Looks up the host genome of the sequence at NCBI (its GenBank DBLINK line, the Starbase comment, then the organism name), places the sequence on "
        "it and lifts the annotation (RefSeq before GenBank). Needs outbound HTTPS from this server.",
    ),
    (
        HOST_MODE_OFFLINE,
        "Offline: make no request, read this server's NCBI cache",
        "Makes no request to NCBI. A host already fetched into this server's cache is replayed byte for byte; one the cache lacks is reported as "
        "unavailable and the step is degraded.",
    ),
    (
        HOST_MODE_FILE,
        "Use a host-model file I upload (GFF3)",
        "Skips the NCBI lookup. The GFF3 must be in the coordinates of the sequence (the seqid is the record id); it is judged by the same intact-model "
        "gate and its source is recorded as user-supplied.",
    ),
    (
        HOST_MODE_NONE,
        "None: predictions only",
        "No host-genome models are looked up, so nothing is curated or checked against the host annotation.",
    ),
)
HOST_MODE_IDS: tuple[str, ...] = tuple(mode for mode, _, _ in HOST_MODES)

#: The name the uploaded host-model file is stored under, below ``<upload dir>/.launcher_inputs/<staged sample>/``.
HOST_MODELS_UPLOAD_NAME = "host_models.gff3"
#: The extensions of a host-model upload (a GFF3; the extension is the allow-list, as for the genome upload) and its largest size (a host annotation
#: of a window around one sequence; a whole host genome's GFF3 is not what the option is for).
HOST_MODELS_UPLOAD_EXTENSIONS: tuple[str, ...] = (".gff3", ".gff")
MAX_HOST_MODELS_BYTES = 256 * 1024**2

#: The words of the network note: the one place FunSuite reaches the network while it runs (U14, the user's decision of 2026-10-29), stated wherever the
#: option is offered (the launcher, the Progress card, the results). The web mirrors it in ``utils/genePrediction.ts`` (a test compares the two).
NETWORK_NOTE = (
    "Gene Prediction asks NCBI for the host genome's gene models while it runs (the NCBI Datasets and E-utilities services, over HTTPS, from this server). "
    "This is the one place FunSuite downloads at run time. Each answer is cached on the server, recorded in the report with its URL, size and "
    "checksum, and a failure is reported, never hidden: the step is then degraded. Choose offline to make no request."
)

#: What the launcher says about the memory and time of each strategy, read from the measurements in ``docs/gene_prediction.md`` (§4 and §4.4): never typed in the page.
STRATEGY_HELP: dict[str, str] = {
    "combined": (
        "The decided default: the five predictors one after the other, MetaEuk and miniprot protein evidence, TSEBRA choosing among their intact models by the "
        "evidence, a rescue in the loci it leaves empty (a model from one predictor that no other overlaps is kept and flagged single-source) and the "
        "intact-model gate. It needs a machine with 16 GB of RAM or more; the five predictors took about 2 minutes for a 20 kb Starship and MetaEuk about 7 "
        "minutes (7.7 GB) on a 10-core Mac; MetaEuk for the largest Starship, 795 kb, is estimated at about 50 minutes, not measured."
    ),
    "combined_evm": "As the default, with EvidenceModeler 2.1.0 (weights by the predictors' benchmark precision) in TSEBRA's place as the consensus.",
    "geneml": "geneML alone, for tests and comparison: seconds to a minute for a Starship (7 genes of a 20 kb one in 20 s here).",
    "tiberius": "Tiberius alone, for tests and comparison: 10 to 40 seconds for 6 to 60 kb here.",
    "vipsania": "Vipsania alone, for tests and comparison: about a minute for a 20 kb Starship, the slowest and hungriest predictor.",
    "helixer": "Helixer alone, for tests and comparison: the quickest predictor, the lowest in precision in benchmark v1.",
    "annevo": "ANNEVO alone, for tests and comparison (non-commercial licence; not available to a user who opted out at setup).",
}


class GenePredictionRefused(ValueError):
    """A launch that asks for Gene Prediction in a way the server cannot run; the message is what the launcher shows (400)."""


def strategy_options() -> list[dict[str, Any]]:
    """Every strategy Gene Prediction knows, the decided default first, each with whether it can run now and, when it cannot, why (T552's wording: it names the
    cards that build it)."""
    runnable = runnable_strategies()
    names = [DEFAULT_STRATEGY, *(name for name in sorted(STRATEGY_TOOLS) if name != DEFAULT_STRATEGY)]
    options: list[dict[str, Any]] = []
    for name in names:
        can_run = name in runnable
        options.append(
            {
                "id": name,
                "label": PREDICTOR_LABELS.get(name, name),
                "kind": "default" if name == DEFAULT_STRATEGY else ("variant" if is_combining(name) else "single_predictor"),
                "runnable": can_run,
                "help": STRATEGY_HELP.get(name, ""),
                "tools": strategy_tools(name),
                "reason": None if can_run else _not_runnable_reason(name),
            }
        )
    return options


def _not_runnable_reason(name: str) -> str:
    return (
        f"The strategy {name!r} has no runner (strategies that can run: {', '.join(runnable_strategies())}). "
        "A web job never runs one predictor in the place of the strategy it was asked for."
    )


def gene_prediction_options() -> dict[str, Any]:
    """What ``GET /api/pipeline/gene-prediction`` tells the launcher: the size limit this server applies, the strategies and whether each can run, the
    default, the ways to have the host models and the network note. Read-only and the same for everyone; nothing here is a tool pre-flight (that is
    ``GET /api/tools/availability``)."""
    return {
        "step": GENE_PREDICTION,
        "title": step_title(GENE_PREDICTION),
        "max_sequence_bp": TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"],
        "default_strategy": DEFAULT_STRATEGY,
        "strategies": strategy_options(),
        "host_models": {
            "default": HOST_MODE_NCBI,
            "modes": [{"id": mode, "label": label, "help": help_text} for mode, label, help_text in HOST_MODES],
            "upload_extensions": list(HOST_MODELS_UPLOAD_EXTENSIONS),
            "max_upload_bytes": MAX_HOST_MODELS_BYTES,
        },
        "network_note": NETWORK_NOTE,
    }


@dataclass(frozen=True)
class GenePredictionRequest:
    """Gene Prediction as one web job asks for it (``Job.gene_prediction``, ``metadata.parameters.gene_prediction``): the strategy, how the host genome's models are
    had and, for ``file``, the stored upload (a path the server made, never one a request named)."""

    strategy: str
    host_models: str = HOST_MODE_NCBI
    host_models_file: Path | None = None
    max_sequence_bp: int = TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"]

    @property
    def offline(self) -> bool:
        return self.host_models == HOST_MODE_OFFLINE

    @property
    def uses_host_models(self) -> bool:
        return self.host_models != HOST_MODE_NONE

    def as_record(self) -> dict[str, Any]:
        """The request as the job record and the dataset keep it. The uploaded file is named by its file name alone (no server path)."""
        return {
            "requested": True,
            "strategy": self.strategy,
            "host_models": self.host_models,
            "offline": self.offline,
            "host_models_file": self.host_models_file.name if self.host_models_file is not None else None,
            "max_sequence_bp": self.max_sequence_bp,
            "policy_version": TOOL_DEFAULTS["gene_prediction"]["policy_version"],
        }


def not_requested_record() -> dict[str, Any]:
    """``metadata.parameters.gene_prediction`` of a job whose box was not ticked: the step did not run, and says so."""
    return {"requested": False}


def check_strategy(name: Any) -> str:
    """``name`` when it is a strategy that can run, else a :class:`GenePredictionRefused` that says why: an unknown name, or a known strategy with no runner. No
    name is the decided default ``combined``."""
    if name is None or name == "":
        name = DEFAULT_STRATEGY
        if name not in runnable_strategies():
            raise GenePredictionRefused(
                f"Gene Prediction was asked for with no strategy, and its decided default {DEFAULT_STRATEGY!r} cannot run: {_not_runnable_reason(DEFAULT_STRATEGY)} "
                f"Send gene_prediction_strategy with one of: {', '.join(runnable_strategies())}."
            )
    if not isinstance(name, str):
        raise GenePredictionRefused(f"gene_prediction_strategy must be a strategy name, not {name!r}")
    if name not in STRATEGY_TOOLS:
        raise GenePredictionRefused(f"Unknown gene-prediction strategy {name!r}. Known strategies: {', '.join(sorted(STRATEGY_TOOLS))}")
    if name not in runnable_strategies():
        raise GenePredictionRefused(_not_runnable_reason(name))
    return name


def sample_name_problem(sample_name: str) -> str | None:
    """Why Gene Prediction cannot name its files after ``sample_name``, or ``None``: the outputs are ``<sample>.gbk``, ``.gff3`` and ``.faa``, so the name holds
    letters, digits, '.', '-' and '_' only (``funsuite gene-prediction --sample-id``); a name the step would change is never silently changed."""
    if safe_file_name(sample_name) != sample_name:
        return (
            f"Gene Prediction names its output files after the sample, so the sample name {sample_name!r} holds only letters, digits, '.', '-' and '_' "
            f"(it would become {safe_file_name(sample_name)!r}). Rename the sample before starting."
        )
    return None


def parse_gene_prediction_request(data: Mapping[str, Any], host_models_dir: Path, sample_name: str) -> GenePredictionRequest | None:
    """The Gene Prediction request of the JSON body of ``POST /api/pipeline/start``: ``None`` when the box was not ticked, a :class:`GenePredictionRequest`
    when it was, a :class:`GenePredictionRefused` when it cannot be run (the message is the launcher's).

    ``host_models_dir`` is where the server keeps the host-model upload of the staged genome. ``gene_prediction`` must be a JSON boolean (anything else is
    refused, never coerced); the strategy and host-model fields are refused when the box is not ticked.
    """
    asked = data.get("gene_prediction", False)
    if not isinstance(asked, bool):
        raise GenePredictionRefused(f"gene_prediction must be true or false, not {asked!r}")
    stray = sorted(key for key in ("gene_prediction_strategy", "gene_prediction_host_models") if key in data)
    if not asked:
        if stray:
            raise GenePredictionRefused(f"{', '.join(stray)} belong to gene_prediction: true (Gene Prediction is opt-in and the box was not ticked)")
        return None
    problem = sample_name_problem(sample_name)
    if problem:
        raise GenePredictionRefused(problem)
    strategy = check_strategy(data.get("gene_prediction_strategy"))
    mode = data.get("gene_prediction_host_models", HOST_MODE_NCBI)
    if mode not in HOST_MODE_IDS:
        raise GenePredictionRefused(f"gene_prediction_host_models must be one of {', '.join(HOST_MODE_IDS)}, not {mode!r}")
    stored: Path | None = None
    if mode == HOST_MODE_FILE:
        stored = host_models_dir / HOST_MODELS_UPLOAD_NAME
        if not stored.is_file():
            raise GenePredictionRefused(
                "gene_prediction_host_models is 'file' but no host-model file is stored for this genome: upload the GFF3 first "
                "(POST /api/upload-host-models), or choose another way to have the host models"
            )
    return GenePredictionRequest(strategy=strategy, host_models=mode, host_models_file=stored)


def gene_prediction_python() -> Path:
    """The interpreter that runs ``funsuite gene-prediction`` for the web runner: this server's own, as the CLI and the Snakemake rule run it. Each
    predictor reaches its tool through its own ``FUNSUITE_<TOOL>_ENV``."""
    return Path(sys.executable)


def gene_prediction_command(
    python: Path,
    input_dir: Path,
    output_dir: Path,
    sample_name: str,
    request: GenePredictionRequest,
    log_dir: Path,
    cpus: int | None = None,
) -> list[str]:
    """The ``funsuite gene-prediction`` call of a web job, run with ``python``: the staged genome folder, the step's directory (``<results>/<sample>/gene_prediction``),
    the sample id, the strategy, the host-model option and the job's whole CPU allocation. No ``--max-sequence-bp`` (the web sets no threshold, decision 21: the
    command's own default applies) and no ``--timeout-min`` (``TOOL_TIMEOUTS_MIN["gene_prediction"]``, the limit the runner also puts on it)."""
    host: Sequence[str]
    if request.host_models == HOST_MODE_NCBI:
        host = ["--use-host-models"]
    elif request.host_models == HOST_MODE_OFFLINE:
        host = ["--use-host-models", "--offline"]
    elif request.host_models == HOST_MODE_FILE:
        assert request.host_models_file is not None  # parse_gene_prediction_request checked it
        host = ["--host-models", str(request.host_models_file)]
    else:
        host = []
    return [
        str(python),
        "-m",
        "funsuite_bgc_np.cli",
        "gene-prediction",
        str(input_dir),
        "--output-dir",
        str(output_dir),
        "--sample-id",
        sample_name,
        "--strategy",
        request.strategy,
        "--starfish",  # accepted and a no-op since T628 (Gene Prediction always runs starfish); named so the job's command says what runs
        *host,
        "--cpus",
        str(resolve_cpus(cpus)),
        "--log-dir",
        str(log_dir),
    ]
