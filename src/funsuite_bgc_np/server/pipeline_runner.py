"""Background execution runner of a web job: the five steps of FunSuite-BGC-NP.

BGC Mining runs first, in this process. BGC Annotate and Chemical Structure then start together (decision 30,
``docs/pipeline_five_steps.md`` §5), each as a subprocess of its own (``funsuite bgc-annotate`` with this server's
interpreter, T266; ``funsuite chemical-structure`` with the ``funsuite-raichu`` one, T87), and Chemical Classification and
Bioactivity & Properties follow Chemical Structure in this process. The job ends once both branches have ended; a failure
in either stops the other's processes, and the reports are merged into the dataset once, after both.
"""

from __future__ import annotations

import contextlib
import copy
import dataclasses
import json
import logging
import os
import subprocess
import sys
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Force headless non-GUI matplotlib backend (Agg) for thread safety across workers
os.environ["MPLBACKEND"] = "Agg"
# Best effort by design: Agg only keeps a worker thread off the GUI backends, and nothing in the
# server needs matplotlib. `matplotlib.use(..., force=True)` raises ImportError when the backend
# cannot be loaded (matplotlib not installed included) and ValueError for a name it does not
# know (probed with matplotlib 3.11); nothing else.
with contextlib.suppress(ImportError, ValueError):
    import matplotlib

    matplotlib.use("Agg", force=True)

from ..base import extract_sample_name
from .. import provenance, toolchain
from ..results_layout import FOLDERS, locate, write_path
from ..run_record import WEB_SOURCE, recorded_tool_methods
from ..bgc_annotate.annotator import (
    ANNOTATORS,
    annotators_for_bgc_mining,
    default_annotator_names,
    tools_left_out_for_host,
    tools_left_out_for_input,
    unrequested_licensed_tools,
    with_opt_in,
)
from ..captain_words import STEP_0_INPUT
from ..bgc_annotate.hitec import EcPredictorHitec
from ..bgc_annotate.contp import Contp
from ..bgc_annotate import structure_search as structure_search_module
from ..bgc_annotate.curated_match import gene_roles_version as curated_gene_roles_version
from ..bgc_annotate.phibase import tracks_for as phibase_tracks_for
from ..bgc_annotate.effector_predict import gate_reason as effectorp_gate_reason
from ..bgc_annotate.family_names import FAMILY_NAMES_SUMMARY_KEY
from ..bgc_annotate.go_summary import GO_TERMS_SUMMARY_KEY
from ..bgc_annotate.funvfpred import gate_reason as funvfpred_gate_reason
from ..bgc_annotate.p450 import housekeeping_release as p450_housekeeping_release
from ..bgc_annotate.p450 import housekeeping_sha256 as p450_housekeeping_sha256
from ..bgc_annotate.reconcile import RECONCILE_ANNOTATOR, reconciliation_line
from ..bgc_annotate.reference_holdout import production_record as reference_holdout_production
from ..bgc_mac_map import esm_working_set_limit
from ..bigscape import BIGSCAPE_HASH_SEED, BIGSCAPE_NUMPY_SEED, GCF_MIN_GENOMES, MIBIG_VERSION
from ..cassis import (
    CASSIS_DEFAULT_FIMO_PVALUE,
    CASSIS_DEFAULT_FREQUENCY,
    CASSIS_DEFAULT_GAP_LENGTH,
    CASSIS_DEFAULT_MEME_EVALUE,
    SMIPS_APPLICATIONS,
    resolve_anchors,
)
from ..classyfire import ClassyFireConfig
from ..consolidation.core_extent import DEFAULT_GENE_SCOPE, core_rule_version
from ..consolidation.evidence_tier import evidence_tier_version
from ..consolidation.etl import BIGSCAPE_STEP_0_REASON
from ..consolidation.split import split_rule_version
from ..consolidation.models import (
    BGC_ANNOTATION_NOT_IN_DATASET,
    AnnotationRunState,
    AnnotationSummariesNotPlaced,
    BgcAnnotateReport,
    BgcAnnotateStates,
    ChemicalStructureReport,
    GenePredictionReport,
    StepProvenance,
    StepToolchain,
    StepStatus,
)
from ..deeppk import DeepPKConfig
from ..dbcan import DATABASE_RELEASE as DBCAN_DATABASE_RELEASE
from ..dbcan import DBCAN_COMMIT, DBCAN_VERSION
from ..baktfold import BAKTFOLD_VERSION, DATABASE_VERSION as BAKTFOLD_DATABASE_VERSION
from ..baktfold_labels import INTERPRO_RELEASE as LABELS_INTERPRO_RELEASE
from ..baktfold_labels import PFAM_RELEASE as LABELS_PFAM_RELEASE
from ..baktfold_labels import RULE_VERSION as LABELS_RULE_VERSION
from ..cupp import ARCHIVE as CUPP_ARCHIVE
from ..cupp import CUPP_VERSION, LIBRARY_VERSION as CUPP_LIBRARY_VERSION, ZENODO_RECORD as CUPP_ZENODO_RECORD
from ..hitec import HITEC_CHECKPOINT, HITEC_COMMIT, HITEC_VERSION
from ..contp import CONTP_COMMIT, CONTP_FILES, CONTP_VERSION, CHECKPOINT_FILES as CONTP_CHECKPOINT_FILES
from ..eggnog import DATA_RELEASE as EGGNOG_DATA_RELEASE
from ..mmseqs2 import MMSEQS2_VERSION
from ..eggnog import EGGNOG_DB_VERSION, EMAPPER_COMMIT, EMAPPER_VERSION, SEARCH_DB as EGGNOG_SEARCH_DB
from ..eggnog_fungi import METHOD as EGGNOG_FUNGI_METHOD, SCOPE_NOTE as EGGNOG_FUNGI_NOTE
from ..kofamscan import DATABASE_RELEASE as KOFAM_DATABASE_RELEASE
from ..kofamscan import KOFAMSCAN_COMMIT, KOFAMSCAN_VERSION
from ..effectorp import EFFECTORP_COMMIT, EFFECTORP_VERSION, STATED_FALSE_POSITIVE_RATES as EFFECTORP_RATES, WEKA_VERSION as EFFECTORP_WEKA_VERSION
from ..funvfpred import FUNVFPRED_COMMIT, FUNVFPRED_VERSION, MODEL_LICENCES, selected_model_kind
from ..merops_db import LIBRARY as MEROPS_LIBRARY
from ..merops_db import RELEASE as MEROPS_RELEASE
from ..phibase_db import RELEASE as PHIBASE_RELEASE
from ..phibase_db import RELEASE_TAG as PHIBASE_RELEASE_TAG
from ..tcdb_db import FASTA as TCDB_FASTA
from ..tcdb_db import SNAPSHOT_DATE as TCDB_SNAPSHOT_DATE
from ..defaults import TOOL_DEFAULTS, resolve_cpus, thread_environment
from ..host_context import DEFAULT_HOST_CONTEXT, check_host_context
from ..interproscan import (
    DEEPTMHMM2_LEFT_OUT_REASON,
    INTERPRO_DATA_VERSION,
    INTERPROSCAN_TOOL,
    INTERPROSCAN_VERSION,
    RUN_FORMATS,
    run_applications,
)
from ..licensed_tools import not_chosen_note
from ..icsbgc import (
    ANTISMASH_CASSIS_METHOD_PREFIX,
    BOUNDARY_NOT_COMPUTED,
    ICSBGC_CASSIS_PARAMETERS,
    load_icsbgc_manifest,
    prepare_icsbgc,
    verify_icsbgc_dependencies,
)
from ..mibig_blast import (
    KCB_MIN_PERC_IDENTITY,
    KCB_MIN_QUERY_HITS,
    KCB_MIN_SEQ_COVERAGE,
    MIN_QUERY_PROTEIN_LENGTH,
    mibig_summary_paths,
)
from ..mining import (
    ANTISMASH_ANALYSIS_TOGGLES,
    ANTISMASH_HMMDETECTION_STRICTNESS,
    antismash_profile_flags,
    discover_bgcs,
)
from ..npclassifier import NPCLASSIFIER_MODEL_RECORD, NPCLASSIFIER_MODELS, NPCLASSIFIER_PINNED_SHA
from ..paras import (
    PARAS_DEFAULT_MODEL,
    PARAS_DEFAULT_TOP_N,
    PARAS_MODEL_RECORD,
    PARAS_VERSION,
    SCORE_KINDS,
    model_method,
    model_tool,
)
from ..corefinder import MAX_CDS_PER_INPUT
from ..paras_driver import MODELS as PARAS_MODELS
from ..gene_prediction import STRATEGY_TOOLS, check_single_sequence_input
from ..gene_prediction.hand_off import INPUT_FROM_STEP, file_sha256 as hand_off_file_sha256
from ..gene_prediction.report import GENE_PREDICTION_SUMMARY_KEY, gene_prediction_summary
from ..step_status import status_line
from ..pipeline_steps import (
    BGC_ANNOTATE,
    BGC_MINING,
    BIOACTIVITY_PROPERTIES,
    CHEMICAL_CLASSIFICATION,
    CHEMICAL_STRUCTURE,
    GENE_PREDICTION,
    STEP_IDS,
    step_heading,
    step_position,
    step_title,
)
from ..reporting import (
    FUNSUITE_COMMAND_GRACE_S,
    CommandStopped,
    PipelineReporter,
    ProcessStop,
    TimeLimit,
    ToolTimeoutError,
    resolve_log_root,
)
from ..setup_envs import RAICHU_ENV_VAR
from ..setup_tools import (
    check_tool_health,
    ensure_tool_ready,
    ensure_tools_ready_with,
    raichu_env_hint,
    required_tools_for_consolidation,
    required_tools_for_step,
    chemical_structure_python,
)
from ..starfish import STARFISH_DEFAULT_SKETCH_MERGE_BP, verify_starfish_dependencies
from ..step_reports import (
    BGC_MINING_REPORT,
    BGC_ANNOTATE_REPORT,
    BIOACTIVITY_PROPERTIES_DIR,
    BIOACTIVITY_PROPERTIES_REPORT,
    CHEMICAL_CLASSIFICATION_DIR,
    CHEMICAL_CLASSIFICATION_REPORT,
    CHEMICAL_STRUCTURE_DIR,
    CHEMICAL_STRUCTURE_REPORT,
    CURATED_VS_PREDICTED_TABLE,
    GENE_PREDICTION_DIR,
    GENE_PREDICTION_REPORT,
    MERGED_DATASET_REPORT,
    STRUCTURE_OF_RECORD_REPORT,
    ReportInputError,
    pre_five_step_problem,
)
from ..chemical_structure import RIPP_ENGINE, STACHELHAUS_NN_TOOL
from ..curated_join import StaleJoinError, join_payloads, read_join, run_curated_join
from ..chemical_classification import CHAMOIS_NO_ANTISMASH_REGION_SAMPLE_REASON, ChemicalClassifier
from ..bioactivity_properties import BioactivityPropertiesPredictor
from ..structure_routing import ROUTES_TSV_NAME, route_count_words
from ..tool_envs import env_bin_dir, tool_subprocess_env
from .gene_prediction_job import (
    GENE_PREDICTION_CARD,
    HOST_MODELS_CARD,
    GenePredictionRequest,
    gene_prediction_command,
    gene_prediction_python,
    not_requested_record,
)
from .job_manager import CANCELLED_REASON, CANCELLED_SNIPPET, JobManager, global_job_manager, stage_of

logger = logging.getLogger(__name__)

# Chemical Structure, Chemical Classification and Bioactivity & Properties outputs inside <results>/<sample>/, named as `funsuite chemical-structure`, `funsuite chemical-classification`,
# `funsuite bioactivity-properties` and the Snakemake rules write them (the names of `step_reports`, T252). The web runner
# writes these and `merge_step_reports` looks up only these (T84), so a sample produced by any of the three
# paths opens in the web with its Chemical Structure, Chemical Classification and Bioactivity & Properties data.
CHEMICAL_STRUCTURE_JSON = CHEMICAL_STRUCTURE_REPORT
#: The BGC Annotate report (T263): `merge_step_reports` puts its per-gene and per-BGC summaries into the dataset as
#: `GeneFeature.annotation` and `ConsolidatedBGC.annotation`. BGC Annotate never writes the consolidated report itself,
#: which Chemical Structure reads while BGC Annotate runs (`docs/pipeline_five_steps.md` §5); the merged dataset a job (or
#: `funsuite merge-reports`, or the Snakemake rule `merged_dataset`) writes at the end is `MERGED_DATASET_JSON` (T368).
BGC_ANNOTATE_JSON = BGC_ANNOTATE_REPORT
#: The Gene Prediction (opt-in) report (T547): `merge_step_reports` puts its summary into `metadata.gene_prediction` and its status
#: level into `metadata.step_status.gene_prediction` when the sample has one. No web job writes it before T553.
GENE_PREDICTION_JSON = GENE_PREDICTION_REPORT
#: The merged dataset on disk (T368, board decision 51): `consolidated/` is never rewritten.
MERGED_DATASET_JSON = MERGED_DATASET_REPORT
CHEMICAL_STRUCTURE_STACHELHAUS_TSV = CHEMICAL_STRUCTURE_DIR / "stachelhaus_nn_predictions.tsv"
#: ``funsuite chemical-structure`` writes it beside the report it is given (T235), so the web job passes no path for it.
CHEMICAL_STRUCTURE_ROUTES_TSV = CHEMICAL_STRUCTURE_DIR / ROUTES_TSV_NAME
#: The join of Chemical Structure and BGC Annotate and its benchmark (T602), written by the job once both have ended and before Chemical Classification starts.
STRUCTURE_OF_RECORD_JSON = STRUCTURE_OF_RECORD_REPORT
CURATED_VS_PREDICTED_TSV = CURATED_VS_PREDICTED_TABLE
CHEMICAL_STRUCTURE_SVG_DIR = CHEMICAL_STRUCTURE_DIR / "raichu"
#: The web tool cards of Chemical Structure (job_manager), all filled from the Chemical Structure report (T87).
CHEMICAL_STRUCTURE_TOOL_CARDS = ("tractability", "stachelhaus_nn", "ripp", "raichu", "bgcmap")
#: The PARAS card of Chemical Structure (T243; on by default since T453): `bypassed` from the start when the launcher's box was unticked, else
#: filled from the report's `metadata.paras` like the others.
CHEMICAL_STRUCTURE_PARAS_CARD = "paras"
#: The BGC Mining cards of the mining tools `discover_bgcs` runs one after another. The consolidation's
#: own cards (`mibig_blast`, `bigscape`, `consensus`, `corefinder`) turn running and completed from the
#: reporter calls `consolidate_sample` makes around each stage (`consolidation.etl.ConsolidationStages`,
#: T153, T168); what the runner does with them after `discover_bgcs` is their final summary line and
#: output.
MINING_CARDS = ("antismash", "fbgm", "funbgcex", "cassis", "starfish", "icsbgc")
#: What the MIBiG search's card says when the job skips the search (`skip_mibig_blast`), and (with the
#: reason appended) when the consolidation had no candidate BGC to search, so the stage never started.
MIBIG_SEARCH_SKIPPED = "MIBiG search skipped"
#: What the BiG-SCAPE card says when the job skips it (`skip_bigscape`), and with Gene Prediction, where BGC Mining always skips it (T616): the consolidation's own reason.
BIGSCAPE_SKIPPED = "BiG-SCAPE clustering skipped"
BIGSCAPE_SKIPPED_WITH_STEP_0 = BIGSCAPE_STEP_0_REASON
#: What the card of an opt-in tool (decision 15) says when the launcher's box was not ticked.
CHAMOIS_NOT_REQUESTED = "Not requested: CHAMOIS did not run (opt-in, nothing to send anywhere)"
#: What the CHAMOIS card says when the job asked for it and no BGC of the sample has an antiSMASH region (T631): the report's own reason.
CHAMOIS_NO_ANTISMASH_REGION = f"Skipped: {CHAMOIS_NO_ANTISMASH_REGION_SAMPLE_REASON}"
PARAS_NOT_REQUESTED = "Not requested: PARAS did not run (turned off with the launcher's box; predictor_calls hold the other predictors only)"
#: The PARAS model a web job asks (the launcher's box is ticked by default): the standard model only. The all-substrates model
#: (about 7.3 GB of memory) and PARASECT are `funsuite chemical-structure --paras-model` / `chemical_structure.paras.model` choices (T243).
CHEMICAL_STRUCTURE_PARAS_MODEL = PARAS_DEFAULT_MODEL
DEEPPK_NOT_REQUESTED = "Not requested: no SMILES was sent to the Deep-PK server"
#: What the cards of opt-in Gene Prediction (T553) say when the launcher's box was not ticked, and the host-model card when the box asked for none.
GENE_PREDICTION_NOT_REQUESTED = "Not requested: Gene Prediction did not run (opt-in); BGC Mining read the genome's own gene models"
HOST_MODELS_NOT_REQUESTED = "Not requested: no host-genome models were looked up, and nothing was sent to NCBI"
HOST_MODELS_NOT_RUN_WITHOUT_STEP = "Not requested: Gene Prediction did not run (opt-in), so no host-genome models were looked up and nothing was sent to NCBI"
CHEMICAL_CLASSIFICATION_JSON = CHEMICAL_CLASSIFICATION_REPORT
CHEMICAL_CLASSIFICATION_TSV = CHEMICAL_CLASSIFICATION_DIR / "chemical_classification.tsv"
BIOACTIVITY_PROPERTIES_JSON = BIOACTIVITY_PROPERTIES_REPORT
BIOACTIVITY_PROPERTIES_TSV = BIOACTIVITY_PROPERTIES_DIR / "bioactivity_predictions.tsv"
#: What a web job asks of ``funsuite chemical-structure`` besides its paths (:func:`chemical_structure_command`): the
#: ensemble engine, and no ``--skip-<name>`` (RAIChU, BGC-MAP and the RiPP hunter all run). The record
#: of the thresholds a job ran with (:func:`job_parameters`) reads the same two names.
CHEMICAL_STRUCTURE_ENGINE = "ensemble"
CHEMICAL_STRUCTURE_SKIPPED: tuple[str, ...] = ()
#: The genes of each BGC a web job's Chemical Structure reads (T443 part b, decision 56): the core extent, the default; a job
#: takes no option for it (decision 21) and records it as ``metadata.parameters.chemical_structure.gene_scope``.
CHEMICAL_STRUCTURE_GENE_SCOPE = DEFAULT_GENE_SCOPE
#: The web card of BGC Annotate (T266, ``job_manager.ALL_PIPELINE_TOOLS``): the runner, filled from its report.
BGC_ANNOTATE_CARD = "bgc_annotate"


def plain_name(raw: Any) -> str | None:
    """``raw`` when it is a plain file or directory name, else ``None``.

    A plain name is one non-empty path component with no ``/``, ``\\``, NUL or other control
    character, no surrounding whitespace and no leading ``.`` (which also rules out ``.``, ``..``
    and hidden names such as the launcher's ``.launcher_inputs``). Every sample name a web request
    names or an upload derives follows it (T61), so ``<results root>/<sample>`` and
    ``<upload root>/<sample>`` never leave their root.
    """
    if not isinstance(raw, str) or not raw or raw != raw.strip() or raw.startswith("."):
        return None
    if any(ch in "/\\" or ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        return None
    return raw


def _invalid_sample_name_message(sample_name: Any) -> str:
    return (
        f"Invalid sample name {sample_name!r}: it names the results directory <results>/<sample>, "
        "so it must be a plain name (no '/', '\\', control characters or leading '.')"
    )


#: The job's progress (percent) once each step it runs has finished.
#: progress only rises, so BGC Annotate, which runs beside Chemical Structure, moves it only when it ends first.
STEP_DONE_PROGRESS = {
    GENE_PREDICTION: 9,
    BGC_MINING: 35,
    BGC_ANNOTATE: 50,
    CHEMICAL_STRUCTURE: 65,
    CHEMICAL_CLASSIFICATION: 85,
    BIOACTIVITY_PROPERTIES: 98,
}


class JobPipelineReporter(PipelineReporter):
    """Custom PipelineReporter bridging live terminal outputs directly into JobManager."""

    def __init__(self, job_id: str, job_manager: JobManager, log_root: str | Path | None = None) -> None:
        """``log_root`` is where the job's ``run-<timestamp>-<pid>/`` log directory is made: the
        runner passes the sample's ``logs/`` (T129); ``None`` resolves as the CLI does without a
        directory to be beside (``FUNSUITE_LOG_DIR``, else ``logs/`` of the working directory)."""
        super().__init__(log_root)
        self.job_id = job_id
        self.job_manager = job_manager

    def _map_tool_id(self, name: str) -> str | None:
        # A tool's label is what precedes its "(sample)" or "(command)" suffix: a sample called
        # "antismash_test" must not credit every BGC Mining tool to the antiSMASH card (T122).
        n = name.split(" (", 1)[0].lower()
        # BGC Annotate's runner (T266), first: its label is the step's title. Gene Prediction's (T553) the same.
        if n == step_title(BGC_ANNOTATE).lower():
            return BGC_ANNOTATE_CARD
        if n == step_title(GENE_PREDICTION).lower():
            return GENE_PREDICTION_CARD
        if "antismash" in n:
            return "antismash"
        if "fbgm" in n or "f-bgm" in n:
            return "fbgm"
        if "corefinder" in n:
            return "corefinder"
        if "funbgcex" in n:
            return "funbgcex"
        if "cassis" in n:
            return "cassis"
        if "starfish" in n:
            return "starfish"
        if "ics" in n or "isc" in n or "isocyanide" in n:
            return "icsbgc"
        # The consolidation's own stages (consolidation.etl.STAGE_*, T153, T168) reach the card of the
        # tool they run, the MIBiG search ("MIBiG DIAMOND search") included.
        if "mibig" in n:
            return "mibig_blast"
        if "consensus" in n or "consolidation" in n:
            return "consensus"
        if "bigscape" in n or "big-scape" in n:
            return "bigscape"
        # The matcher has its own card (T68). Upstream MASPR has none (web jobs run the ensemble
        # engine without it), so a MASPR name is credited to no card.
        if "stachelhaus" in n:
            return "stachelhaus_nn"
        if "raichu" in n or "structure" in n:
            return "raichu"
        # Chemical Classification has no card of its own and a web job runs no BGC-MAC (decision 55, T455): its tools'
        # cards (NP-Classifier, ClassyFire, CHAMOIS) are filled from the report by `_report_*_status`.
        if "admet" in n:
            return "admet_ai"
        if "bioactivity" in n or "pikachu" in n:
            return "pikachu"
        return None

    def initialization(self, message: str, complete: bool = False) -> None:
        super().initialization(message, complete=complete)
        self.job_manager.append_log(self.job_id, f"Initialization: {message}")

    def progress(self, message: str, log_file: Path | None = None) -> None:
        super().progress(message, log_file=log_file)
        self.job_manager.append_log(self.job_id, message)

    def start_tool(self, step: str | None, tool: int, tool_count: int, name: str) -> Path:
        log_file = super().start_tool(step, tool, tool_count, name)
        t_id = self._map_tool_id(name)
        if t_id:
            self.job_manager.update_tool_status(
                self.job_id,
                t_id,
                "running",
                snippet=f"Running {name}...",
            )
        where = "" if step is None else f"{step_position(step)}, "
        self.job_manager.append_log(self.job_id, f"Started Tool: {name} ({where}Tool {tool}/{tool_count})")
        return log_file

    def complete_tool(
        self, step: str | None, tool: int, tool_count: int, name: str, details: str = ""
    ) -> None:
        super().complete_tool(step, tool, tool_count, name, details=details)
        t_id = self._map_tool_id(name)
        if t_id:
            # `details` is the tool's output path: it is the card's artifact, shown on its own
            # line, so the summary line does not repeat it (T122).
            self.job_manager.update_tool_status(
                self.job_id,
                t_id,
                "completed",
                snippet=f"{name} completed",
                artifact=details,
            )
        self.job_manager.append_log(
            self.job_id,
            f"Completed Tool: {name}" + ("" if step is None else f" ({step_position(step)})") + (f" -> {details}" if details else ""),
        )

    def complete_step(self, step: str, status: StepStatus | None = None) -> None:
        # A status a part of the step noted (BGC Mining's consolidation, T452) is the one the step ends with.
        status = status if status is not None else self._noted_statuses.get(step)
        super().complete_step(step, status)
        # The stage of the step ends here (T253); the next one starts when the runner starts it (`set_stage_running`).
        self.job_manager.set_stage_done(self.job_id, stage_of(step), STEP_DONE_PROGRESS[step], status)
        # The log says the level (T452): "finished" only for a step that is complete or records no level.
        if status is None or status.level == "complete":
            self.job_manager.append_log(self.job_id, f"✓ Successfully finished {step_position(step)}")
        else:
            self.job_manager.append_log(self.job_id, status_line(step, status))

    def stream_command(
        self,
        command: Sequence[str],
        *,
        log_file: Path,
        limit: TimeLimit,
        env: Mapping[str, str] | None = None,
        prefix: str = "",
        stop: ProcessStop | None = None,
    ) -> None:
        """Run ``command`` as :meth:`PipelineReporter.run_command` does (merged output kept in
        ``log_file``, bounded by ``limit``) and append each output line to the job log as it
        arrives, ``prefix`` first.

        A non-zero exit raises ``CalledProcessError`` whose ``output`` holds the last lines; a
        run past ``limit`` raises ``ToolTimeoutError`` once its process group is killed. ``stop`` is the
        job's switch for the two branches that run at the same time (T266): thrown by the other branch's failure or by a
        cancel of the job (T305), it terminates the command's process group and the call raises ``CommandStopped``.
        ``command`` is a ``funsuite`` command, which stops the tools it runs when it is terminated: it gets
        ``FUNSUITE_COMMAND_GRACE_S`` to do so before it is killed.
        """
        self.run_command(
            command,
            log_file=log_file,
            limit=limit,
            env=env,
            on_line=lambda line: self.job_manager.append_log(self.job_id, f"{prefix}{line}"),
            stop=stop,
            grace_s=FUNSUITE_COMMAND_GRACE_S,
        )


class EnrichmentError(RuntimeError):
    """The consolidated dataset cannot be merged: it cannot be read, is not a BGC report, or
    results of a later step exist that could not be merged into it (the message names each file)."""


class PreFiveStepTreeDataset(EnrichmentError):
    """The sample's results tree was written before the five-step renumbering (decisions 30 and 39, T252): nothing of it
    is merged or served. The message is :func:`~funsuite_bgc_np.step_reports.pre_five_step_problem`'s, the one every
    reader gives."""


@dataclass
class Enrichment:
    """The outcome of :func:`load_merged_dataset` (what ``GET /api/results`` serves) and of
    :func:`write_merged_dataset` (the one write of the same dataset: a web job, ``funsuite merge-reports``, the Snakemake rule
    ``merged_dataset``).

    ``data`` is the dataset with every Chemical Structure, Chemical Classification and Bioactivity & Properties report that could be merged. ``failures`` lists
    the reports that exist but could not be merged (unreadable, not JSON, not the expected shape):
    the dataset then lacks that step's results, so a job is ``failed`` and ``GET /api/results``
    answers 500, each with these reasons. ``warnings`` lists optional parts that exist and could
    not be read (a RAIChU diagram), or that a report names outside the sample's results tree and the
    server does not read (T248): the structure is still in the dataset, and a job finishes with
    them as job warnings. A file that does not exist is neither: a step that has not run has no
    report. ``save_error`` is the reason the merged dataset could not be written back to its file
    (``None`` when it was, when a failure stopped the write, and always for a merge that writes
    nothing): a job is ``failed``, because its results did not reach the dataset on disk.
    """

    data: dict[str, Any]
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    save_error: str | None = None


def _read_step_records(report: Path, key: str) -> list[dict[str, Any]]:
    """The records of a Chemical Structure, Chemical Classification and Bioactivity & Properties report: ``report[key]``, or the whole file when it is a list.

    ``OSError`` for a file that cannot be read; ``ValueError`` (``json.JSONDecodeError`` and
    ``UnicodeDecodeError`` included) for text that is not JSON or not the shape the writers give:
    a list of objects.
    """
    payload = json.loads(report.read_text(encoding="utf-8"))
    records = payload.get(key, []) if isinstance(payload, dict) else payload
    if not isinstance(records, list):
        raise ValueError(f"'{key}' is a {type(records).__name__}, not a list")
    for position, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"entry {position} of '{key}' is a {type(record).__name__}, not an object")
    return records


def _is_file(path: Path) -> bool:
    """``Path.is_file`` that answers ``False`` for a name no file can have: one too long for the file system (Python
    3.12's ``is_file`` raises that ``OSError``) or with a NUL byte. A report names these paths, so a name it makes up
    must not stop the merge."""
    try:
        return path.is_file()
    except (OSError, ValueError):
        return False


def _embed_curated_svgs(prediction: dict[str, Any], tree: Path, warnings: list[str]) -> None:
    """Embed PIKAChU's drawing of each curated structure as ``curated_structures[].svg_content`` (T618), as :func:`_embed_hint_svgs` does for the hints.

    ``svg`` is the file the join wrote beside its report, relative to the sample's results tree ``tree``; only a relative path that :func:`_svg_inside_tree` allows is read (T248). A file that is
    not there is skipped (the structure keeps its text); one that is there and cannot be read is a warning. Two structures that share a SMILES share a file, read once."""
    structures = prediction.get("curated_structures")
    if not isinstance(structures, list):
        return
    read: dict[str, str | None] = {}
    for structure in structures:
        if not isinstance(structure, dict) or structure.get("svg_content"):
            continue
        relative = structure.get("svg")
        if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
            continue
        if relative not in read:
            drawing = locate(tree, relative)
            read[relative] = None
            if _svg_inside_tree(drawing, tree) and _is_file(drawing):
                try:
                    read[relative] = drawing.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError) as err:
                    warnings.append(f"curated structure drawing {drawing} exists but cannot be read ({err}); its structure is kept as text")
        if read[relative]:
            structure["svg_content"] = read[relative]


def _svg_inside_tree(path: Path, tree: Path) -> bool:
    """Whether a drawing a report names may be read: ``path`` ends in ``.svg`` and so does the file it resolves to,
    links followed, which lies inside the sample's results tree ``tree`` (T245, T248).

    The one rule for every drawing the server reads by a path a report records (RAIChU's diagrams in
    :func:`_embed_svgs`, PIKAChU's hint drawings in :func:`_embed_hint_svgs`): a report names a drawing of its own
    tree, never another file of the disk. The server is unauthenticated and serves trees it did not write (a copied,
    downloaded or edited one), so without it ``GET /api/results`` sent any UTF-8 file the user can read. A path that
    cannot be resolved (a link loop, a NUL byte) is not inside.
    """
    if path.suffix != ".svg":
        return False
    try:
        real = path.resolve()
        return real.suffix == ".svg" and real.is_relative_to(tree.resolve())
    except (OSError, RuntimeError, ValueError):  # RuntimeError: a link loop (Path.resolve up to 3.12); ValueError: NUL
        return False


def _read_svg(svg: Path, what: str, warnings: list[str]) -> str | None:
    """The text of an optional RAIChU diagram; ``None`` with a warning when it exists and cannot
    be read (the structure stays in the dataset without that diagram)."""
    try:
        return svg.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:  # UnicodeDecodeError: the file is not UTF-8 text
        warnings.append(f"RAIChU {what} diagram {svg} exists but cannot be read ({err}); its structure is kept without it")
        return None


def _read_tree_svg(svg: Path, tree: Path, what: str, bgc_id: str, warnings: list[str]) -> str | None:
    """The text of the RAIChU ``what`` diagram at ``svg``, read only when :func:`_svg_inside_tree` allows it (T248).

    ``None`` when there is no such file (no warning: a moved tree's recorded paths name nothing, T138), when the path
    is refused (a warning naming it when it names a file: the report points outside its own tree or at a file that is
    no drawing, and the server does not read it), or when it cannot be read (:func:`_read_svg`'s warning).
    """
    if not _svg_inside_tree(svg, tree):
        refused = (
            f"RAIChU {what} diagram of {bgc_id} recorded as {svg} is not read: the server reads a report's drawing "
            f"only from a .svg file inside the sample's results tree {tree}; the tree's own diagram is shown when there "
            "is one"
        )
        if _is_file(svg) and refused not in warnings:  # once: the recorded path can be the fallback's own file name
            warnings.append(refused)
        return None
    if not _is_file(svg):
        return None
    return _read_svg(svg, what, warnings)


def _embed_svgs(
    prediction: dict[str, Any], bgc_id: str, svg_dir: Path | None, tree: Path, warnings: list[str]
) -> None:
    """Embed the product and pathway SVGs of a Chemical Structure prediction as ``raichu_*_svg_content``.

    A prediction that records no structure gets none (T204, T233): one whose structure route is not ``A_ASSEMBLE`` (a
    ``Partial`` record holds building blocks, never a SMILES), and, for a report written before the route existed, a
    ``Bypassed`` one (the alias ``tractability_tier``).
    A diagram of that BGC id in the folder is a leftover of an earlier run that did draw one (a cluster the route
    now keeps from RAIChU, e.g. an iterative PKS or an NRPS-like enzyme, keeps its old ``<id>_raichu_*.svg`` when
    Chemical Structure reruns in the same results directory), which the page would otherwise show beside "no structure". A
    report written before T233 has no route and is judged by its tier alone.

    Where the text comes from (T248), in this order: the diagram the record already carries inline
    (``raichu_product_svg_content`` / ``raichu_svg``, ``raichu_pathway_svg_content``: a dataset a web job wrote, the
    report's own data and no file read; the page shows it as an image, which runs nothing, T246); the file the record
    names (``raichu_product_svg`` / ``raichu_pathway_svg``, an absolute pointer, §0b of the data dictionary; a relative
    one is read against ``tree``, never the server's working directory), only when :func:`_svg_inside_tree` allows it;
    then ``<bgc_id>_raichu_*.svg`` in ``svg_dir`` (``chemical_structure/raichu/``), under the same rule. A copied or moved tree
    (T138) therefore shows its own diagrams, never the original's, and a report edited to name another file of the
    disk is a warning, never its content.
    """
    route = prediction.get("structure_route")
    if prediction.get("tractability_tier") == "Bypassed" or (route is not None and route != "A_ASSEMBLE"):
        return
    svg_folder = Path(svg_dir) if svg_dir and Path(svg_dir).is_dir() else None

    def recorded(field: str, what: str) -> str | None:
        path = prediction.get(field)
        return _read_tree_svg(locate(tree, path), tree, what, bgc_id, warnings) if isinstance(path, str) and path else None

    svg_content = prediction.get("raichu_product_svg_content") or prediction.get("raichu_svg")
    if not svg_content:
        svg_content = recorded("raichu_product_svg", "product")
    if not svg_content and svg_folder:
        for name in (
            f"{bgc_id}_raichu_product.svg",
            f"{bgc_id}_ripp_product.svg",
            f"{bgc_id}_raichu.svg",
            f"{bgc_id}.svg",
        ):
            svg_content = _read_tree_svg(svg_folder / name, tree, "product", bgc_id, warnings)
            if svg_content is not None:  # read: a missing, refused or unreadable diagram tries the next candidate
                break
    if svg_content:
        prediction["raichu_product_svg_content"] = svg_content
        prediction["raichu_svg"] = svg_content

    pathway_content = prediction.get("raichu_pathway_svg_content")
    if not pathway_content:
        pathway_content = recorded("raichu_pathway_svg", "pathway")
    if not pathway_content and svg_folder:
        pathway_content = _read_tree_svg(svg_folder / f"{bgc_id}_raichu_pathway.svg", tree, "pathway", bgc_id, warnings)
    if pathway_content:
        prediction["raichu_pathway_svg_content"] = pathway_content


def _embed_hint_svgs(prediction: dict[str, Any], tree: Path, warnings: list[str]) -> None:
    """Embed PIKAChU's drawing of each antiSMASH core structure hint as ``hint_smiles[].svg_content`` (T245).

    ``hint_smiles[].svg`` is the drawing Chemical Structure wrote beside its report, relative to the sample's results tree ``tree``
    (the parent of the report's directory, T138); the page shows it in the hint block only, never on the structure
    canvas, and whatever the route (a hint is recorded on every record that has one). Only a relative path that
    :func:`_svg_inside_tree` allows is read (the rule RAIChU's diagrams follow too, T248): the report names a file of
    its own tree, never one elsewhere on the disk. A drawing that is not there is skipped (the hint keeps its text);
    one that is there and cannot be read is a warning. A hint whose ``svg_content`` is already embedded (a dataset a
    web job wrote) keeps it. Nothing is drawn or computed here.
    """
    hints = prediction.get("hint_smiles")
    if not isinstance(hints, list):
        return
    for hint in hints:
        if not isinstance(hint, dict) or hint.get("svg_content"):
            continue
        relative = hint.get("svg")
        if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
            continue
        drawing = locate(tree, relative)
        if not _svg_inside_tree(drawing, tree) or not _is_file(drawing):
            continue
        try:
            hint["svg_content"] = drawing.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as err:  # UnicodeDecodeError: the file is not UTF-8 text
            warnings.append(
                f"antiSMASH core structure drawing {drawing} exists but cannot be read ({err}); its hint is kept as text"
            )


def _write_json_atomic(path: Path, data: Any) -> None:
    """Replace ``path`` with ``data`` as indented JSON in one step: a concurrent reader sees the old
    file or the new one, never a cut one. A path that is a link is written through (the target is
    what gets replaced). ``OSError`` when it cannot be written; the partial file is then removed."""
    target = Path(path).resolve()
    tmp = target.with_name(f"{target.name}.tmp")
    try:
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, target)
    except OSError:
        with contextlib.suppress(OSError):  # best-effort tidy-up of the partial file; the caller reports the failure
            tmp.unlink()
        raise


def sample_dir_of(consolidated_json_path: Path) -> Path:
    """The sample directory (``results/<sample>``) a consolidated dataset belongs to: the parent of
    ``consolidated/``, or the directory itself for the legacy flat ``fungi_bgc_consolidated.json``."""
    sample_dir = Path(consolidated_json_path).parent
    return sample_dir.parent if sample_dir.name in ("consolidated", FOLDERS["bgc_mining"]) else sample_dir


def read_consolidated_dataset(consolidated_json_path: Path) -> dict[str, Any]:
    """The consolidated dataset as BGC Mining wrote it: a JSON object whose ``bgcs`` is a list.

    Raises ``EnrichmentError`` naming the file and the reason when it cannot be read, is not JSON
    or is not a BGC report (nothing can be merged into it or served from it then).
    """
    consolidated_p = Path(consolidated_json_path)
    try:
        data = json.loads(consolidated_p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:  # ValueError: JSONDecodeError and UnicodeDecodeError
        raise EnrichmentError(f"the consolidated dataset {consolidated_p} cannot be read: {err}") from err
    if not isinstance(data, dict) or not isinstance(data.get("bgcs", []), list):
        raise EnrichmentError(
            f"the consolidated dataset {consolidated_p} is not a BGC report: expected a JSON object with a 'bgcs' list"
        )
    return data


def starfish_skipped_words(consolidated_json: Path) -> str | None:
    """The words of the starfish card when BGC Mining skipped starfish because Gene Prediction ran it on this input (T569), read from the consolidated report's own record
    (``metadata.starfish_from_step`` and ``metadata.tool_runs.starfish``); ``None`` when starfish ran in BGC Mining (or the report cannot be read: the caller
    reads it again and fails the job with the reason)."""
    try:
        metadata = json.loads(consolidated_json.read_text(encoding="utf-8")).get("metadata", {})
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(metadata, dict) or metadata.get("starfish_from_step") != "gene_prediction":
        return None
    runs = metadata.get("tool_runs")
    notes = (runs.get("starfish") or {}).get("notes") if isinstance(runs, dict) and isinstance(runs.get("starfish"), dict) else None
    return "Skipped: starfish ran in Gene Prediction on this input. " + (str(notes[0]) if notes else "BGC Mining read Gene Prediction's starfish run.")


def merge_step_reports(
    data: dict[str, Any],
    sample_dir: Path,
    chemical_structure_json_path: Path | None = None,
    chemical_classification_json_path: Path | None = None,
    bioactivity_properties_json_path: Path | None = None,
    svg_dir: Path | None = None,
    bgc_annotate_json_path: Path | None = None,
    gene_prediction_json_path: Path | None = None,
) -> Enrichment:
    """Merge the BGC Annotate, Chemical Structure, Chemical Classification and Bioactivity & Properties reports of a
    sample, the Gene Prediction summary, the RAIChU SVGs and PIKAChU's drawings of antiSMASH's core structure hints (T245,
    ``hint_smiles[].svg_content``), into ``data``.

    The BGC Annotate report (``BGC_ANNOTATE_JSON``, T263) is merged too, by :func:`attach_bgc_annotation`: its gene
    and BGC summaries become ``annotation`` of each gene and BGC they name. It is validated whole against
    ``BgcAnnotateReport`` first, so a report that breaks the contract is a failure and none of it is merged. The summaries carry
    nothing of how the run ended, so the merge also puts :class:`~funsuite_bgc_np.consolidation.models.BgcAnnotateStates` (the
    report's tool runs with their recorded reasons, and the summaries it could not place) in ``data["metadata"]["bgc_annotate"]``
    (T432, board decision 52); a sample with no BGC Annotate report has none.

    The opt-in Gene Prediction report (``GENE_PREDICTION_JSON``, T547) is merged the same way, validated whole against
    ``GenePredictionReport``: its summary (strategy, policy version, tools and their versions, gene count, flags) becomes
    ``data["metadata"]["gene_prediction"]`` and its status level ``metadata.step_status.gene_prediction``. A sample with no Gene Prediction report
    merges exactly as before (no key is added).

    ``data`` is the dataset of :func:`read_consolidated_dataset`; it is merged in place and
    returned as ``Enrichment.data``. **No file is written** (T151): the dataset on disk stays what
    BGC Mining wrote, so opening a sample never changes the input that Snakemake's Chemical Structure, Chemical Classification and Bioactivity & Properties depend
    on. A report path not given is looked up under ``sample_dir`` by the output-contract name only
    (``CHEMICAL_STRUCTURE_JSON``, ``CHEMICAL_CLASSIFICATION_JSON``, ``BIOACTIVITY_PROPERTIES_JSON``); the
    names web runs wrote before T84 (``step3_chemical_classifications.json``,
    ``step4_bioactivity_properties.json``) are not read. A payload already embedded in ``data``
    is kept when no report is found, so a finished older web run still shows its Chemical Classification and Bioactivity & Properties data.

    Nothing is skipped silently (T116). A report that does not exist is skipped (that step has
    not run). A report that exists and cannot be merged is an entry of ``Enrichment.failures``
    and nothing of that step is merged. A RAIChU diagram or a hint drawing that exists and cannot
    be read is an entry of ``Enrichment.warnings``, and so is a RAIChU diagram path that names a file
    the server does not read (not a ``.svg`` inside the sample's results tree, T248).

    A tree written before the five-step renumbering (a step report under its old name and not under its new one) is
    merged in no part: :class:`PreFiveStepTreeDataset` (T252). No old name is read.
    """
    sample_dir = Path(sample_dir)
    problem = pre_five_step_problem(sample_dir)
    if problem:
        raise PreFiveStepTreeDataset(problem)
    bgc_map: dict[str, dict[str, Any]] = {}
    for b in data.get("bgcs", []):
        if isinstance(b, dict):
            # Support both consolidated_id (standard) and bgc_id keys
            cid = b.get("consolidated_id") or b.get("bgc_id")
            if cid:
                bgc_map[str(cid)] = b

    # Auto-discover the Chemical Structure, Chemical Classification and Bioactivity & Properties files from the sample folder if not explicitly provided
    if not chemical_structure_json_path:
        cand2 = locate(sample_dir, CHEMICAL_STRUCTURE_JSON)
        if cand2.is_file():
            chemical_structure_json_path = cand2

    if not chemical_classification_json_path:
        cand3 = locate(sample_dir, CHEMICAL_CLASSIFICATION_JSON)
        if cand3.is_file():
            chemical_classification_json_path = cand3

    if not bioactivity_properties_json_path:
        cand4 = locate(sample_dir, BIOACTIVITY_PROPERTIES_JSON)
        if cand4.is_file():
            bioactivity_properties_json_path = cand4

    if not bgc_annotate_json_path:
        cand_annotate = locate(sample_dir, BGC_ANNOTATE_JSON)
        if cand_annotate.is_file():
            bgc_annotate_json_path = cand_annotate

    if not gene_prediction_json_path:
        cand_gene_prediction = locate(sample_dir, GENE_PREDICTION_JSON)
        if cand_gene_prediction.is_file():
            gene_prediction_json_path = cand_gene_prediction

    if not svg_dir:
        cand_svg = locate(sample_dir, CHEMICAL_STRUCTURE_SVG_DIR)
        if cand_svg.is_dir():
            svg_dir = cand_svg

    failures: list[str] = []
    warnings: list[str] = []
    # The status level each step recorded in its own report (T452), by step id; a step whose report holds none has no entry ("not recorded").
    statuses: dict[str, dict[str, Any]] = {}
    # The code that wrote each step's report (T651), by step id; a report written before it has no entry ("not recorded").
    provenances: dict[str, dict[str, Any]] = {}
    # The environments and databases each step's tools ran with (T745), by step id; a report written before it has no entry ("not recorded").
    toolchains: dict[str, dict[str, Any]] = {}

    if gene_prediction_json_path and Path(gene_prediction_json_path).is_file():
        label = step_title(GENE_PREDICTION)
        try:
            gene_prediction_report = GenePredictionReport.model_validate_json(Path(gene_prediction_json_path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:  # ValueError: pydantic's ValidationError and UnicodeDecodeError
            failures.append(f"{label} report {gene_prediction_json_path} exists but cannot be merged into the dataset: {err}")
        else:
            metadata = data.get("metadata")
            if not isinstance(metadata, dict):
                metadata = data["metadata"] = {}
            metadata[GENE_PREDICTION_SUMMARY_KEY] = gene_prediction_summary(
                gene_prediction_report,
                read_by_bgc_mining=_bgc_mining_read_step_0(metadata, Path(gene_prediction_json_path)),
            ).model_dump(mode="json")
            if gene_prediction_report.step_status is not None:
                statuses[GENE_PREDICTION] = gene_prediction_report.step_status.model_dump(mode="json")
            _record_step_provenance(provenances, GENE_PREDICTION, gene_prediction_report.metadata, label, warnings, toolchains)

    mining_status = _validated_step_status(data.get("step_status"), step_title(BGC_MINING), warnings)
    if mining_status is not None:
        statuses[BGC_MINING] = mining_status
    _record_step_provenance(provenances, BGC_MINING, data.get("metadata"), step_title(BGC_MINING), warnings, toolchains)

    if bgc_annotate_json_path and Path(bgc_annotate_json_path).is_file():
        label = step_title(BGC_ANNOTATE)
        try:
            annotate_report = BgcAnnotateReport.model_validate_json(Path(bgc_annotate_json_path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:  # ValueError: pydantic's ValidationError and UnicodeDecodeError
            failures.append(f"{label} report {bgc_annotate_json_path} exists but cannot be merged into the dataset: {err}")
        else:
            missing_bgcs, missing_genes = _place_annotation(bgc_map, annotate_report, data.get("genes_outside_bgcs"))
            warnings.extend(_not_placed_warnings(missing_bgcs, missing_genes, Path(bgc_annotate_json_path)))
            # T432 (decision 52): how the run ended, per annotator and tool, with the reasons the report records. The summaries above carry
            # none of it, so a failed, a skipped and an opt-in annotator were indistinguishable in the web.
            metadata = data.get("metadata")
            if not isinstance(metadata, dict):
                metadata = data["metadata"] = {}
            metadata[BGC_ANNOTATE_STATES_KEY] = bgc_annotate_states(annotate_report, missing_bgcs, missing_genes).model_dump(mode="json")
            # T505: the report's own record of the classical-secretion class, so the page can quote the GPI proxy's calibration and minimum
            secretion = secretion_record(annotate_report)
            # T686: and the record of the virulence axis (policy P19): the host context, what became of each annotator of the axis with the reasons of the ones that did not run, the release gate
            # and the counts by association, so the page can word an absence from the dataset alone
            virulence = virulence_record(annotate_report)
            # T694: and the record of the resistance track (policy P6): whether the two-allele test could be made (assessed, or not assessable for the input: undefined is not negative), the annotator's state
            # with its recorded reasons, the counts and the contract as applied; no gene is in it
            resistance = resistance_record(annotate_report)
            # T791: and the names of the families the summaries cite (a regulator's, a TCDB, PANTHER, MEROPS or CAZy family), so a dashboard names a family from the dataset alone
            family_names = family_names_record(annotate_report)
            # T792: and the GO terms of the genes counted by GO slim and tested for over-representation, which the dataset holds no row of (a dashboard draws the panel from it)
            go_terms = go_terms_record(annotate_report)
            records = {
                name: record
                for name, record in (
                    ("secretion", secretion),
                    ("virulence", virulence),
                    ("resistance", resistance),
                    (FAMILY_NAMES_SUMMARY_KEY, family_names),
                    (GO_TERMS_SUMMARY_KEY, go_terms),
                )
                if record is not None
            }
            if records:
                metadata[RECONCILIATION_RECORD_KEY] = records
            if annotate_report.step_status is not None:
                statuses[BGC_ANNOTATE] = annotate_report.step_status.model_dump(mode="json")
            _record_step_provenance(provenances, BGC_ANNOTATE, annotate_report.metadata, label, warnings, toolchains)

    # (label, report path, list key in the report, field of the BGC it fills)
    reports = (
        (step_title(CHEMICAL_STRUCTURE), chemical_structure_json_path, "predictions", "structure_prediction"),
        (step_title(CHEMICAL_CLASSIFICATION), chemical_classification_json_path, "classifications", "chemical_classification"),
        (step_title(BIOACTIVITY_PROPERTIES), bioactivity_properties_json_path, "predictions", "bioactivity_properties"),
    )
    for label, report, key, bgc_field in reports:
        if not report or not Path(report).is_file():
            continue
        try:
            records = _read_step_records(Path(report), key)
        except (OSError, ValueError) as err:  # ValueError: JSONDecodeError, UnicodeDecodeError, wrong shape
            failures.append(f"{label} report {report} exists but cannot be merged into the dataset: {err}")
            continue
        # The status level this step recorded (T452), read from the same file.
        header_status, header_metadata = _read_report_header(Path(report))
        recorded = _validated_step_status(header_status, label, warnings)
        if recorded is not None:
            statuses[_STEP_OF_BGC_FIELD[bgc_field]] = recorded
        _record_step_provenance(provenances, _STEP_OF_BGC_FIELD[bgc_field], header_metadata, label, warnings, toolchains)
        # The sample's results tree, as the report sees it: the parent of its directory (T138). A drawing the Chemical Structure
        # report names is read only inside it (T245, T248).
        tree = Path(report).parent.parent
        for record in records:
            bid = str(record.get("bgc_id") or record.get("consolidated_id") or "")
            if bid not in bgc_map:
                continue
            if bgc_field == "structure_prediction":
                _embed_svgs(record, bid, svg_dir, tree, warnings)
                _embed_hint_svgs(record, tree, warnings)
            bgc_map[bid][bgc_field] = record

    # The join of Chemical Structure and BGC Annotate (T602): the structure of record, the curated structures and the curated substrate calls become fields of each BGC's structure
    # record in the DATASET (Chemical Structure's own report holds none of them). A join made from other reports than the ones in the tree now is stale and is not merged (a warning:
    # `funsuite curated-join` writes it again); one that cannot be read is a failure of the merge.
    if chemical_structure_json_path and Path(chemical_structure_json_path).is_file():
        join_tree = Path(chemical_structure_json_path).parent.parent
        if locate(join_tree, STRUCTURE_OF_RECORD_JSON).is_file():
            try:
                joined = read_join(join_tree)
            except StaleJoinError as err:
                warnings.append(str(err))
            except ReportInputError as err:
                failures.append(f"The join of {step_title(CHEMICAL_STRUCTURE)} and {step_title(BGC_ANNOTATE)} exists but cannot be merged into the dataset: {err}")
            else:
                if joined is not None:
                    _record_step_provenance(provenances, CURATED_JOIN_PROVENANCE_KEY, joined.metadata, "The join of Chemical Structure and BGC Annotate", warnings)
                    for bid, payload in join_payloads(joined).items():
                        record = bgc_map.get(bid, {}).get("structure_prediction")
                        if isinstance(record, dict):
                            record.update({key: value for key, value in payload.items() if value is not None})
                            _embed_curated_svgs(record, join_tree, warnings)

    if statuses:
        metadata = data.get("metadata")
        if not isinstance(metadata, dict):
            metadata = data["metadata"] = {}
        metadata[STEP_STATUS_KEY] = statuses
    if provenances:
        metadata = data.get("metadata")
        if not isinstance(metadata, dict):
            metadata = data["metadata"] = {}
        metadata[provenance.STEP_PROVENANCE_KEY] = provenances
    if toolchains:
        metadata = data.get("metadata")
        if not isinstance(metadata, dict):
            metadata = data["metadata"] = {}
        metadata[toolchain.STEP_TOOLCHAIN_KEY] = toolchains
    return Enrichment(data=data, failures=failures, warnings=warnings)


#: The key of ``metadata`` that holds the status level of each step that recorded one, by step id, in the dataset the web loads (T452).
STEP_STATUS_KEY = "step_status"

#: The step that writes the records of each BGC field (``merge_step_reports``).
_STEP_OF_BGC_FIELD = {
    "structure_prediction": CHEMICAL_STRUCTURE,
    "chemical_classification": CHEMICAL_CLASSIFICATION,
    "bioactivity_properties": BIOACTIVITY_PROPERTIES,
}


def _bgc_mining_read_step_0(metadata: Mapping[str, Any], report: Path) -> bool:
    """Did the dataset's BGC Mining read this Gene Prediction output (T553)? ``True`` when its report records ``input_from_step`` ``gene_prediction`` and
    the sha256 of this very report (``HandOff.metadata``); ``False`` when it records another input (the sample's own file) or another report
    (Gene Prediction was run again after BGC Mining read it), so a view never calls a Gene Prediction record the input of a BGC Mining run that did not read it."""
    if metadata.get("input_from_step") != INPUT_FROM_STEP:
        return False
    try:
        return metadata.get("gene_prediction_report_sha256") == hand_off_file_sha256(report)
    except OSError:
        return False


def _read_report_header(report: Path) -> tuple[Any, Any]:
    """``(step_status, metadata)`` of a step report on disk (``None`` for a part a report written before T452 / T651 lacks, and for both when the file cannot be
    read: the merge of its records has already reported that)."""
    try:
        payload = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None
    if not isinstance(payload, dict):
        return None, None
    return payload.get("step_status"), payload.get("metadata")


#: The key of :data:`~funsuite_bgc_np.provenance.STEP_PROVENANCE_KEY` for the join of Chemical Structure and BGC Annotate (T602), which is no step but writes a report of its own.
CURATED_JOIN_PROVENANCE_KEY = "curated_join"


def _record_step_provenance(
    provenances: dict[str, dict[str, Any]], step: str, metadata: Any, label: str, warnings: list[str], toolchains: dict[str, dict[str, Any]] | None = None
) -> None:
    """Put the code that wrote ``step``'s report (T651: ``funsuite_commit``, ``funsuite_dirty``, ``funsuite_dirty_files`` of its ``metadata``) in ``provenances``,
    checked against :class:`StepProvenance`, and, when ``toolchains`` is given, the environments and databases its tools ran with (T745: ``metadata.toolchain``), checked against
    :class:`StepToolchain`. A report written before either records none and gets no entry ("not recorded", never inferred); one that breaks the contract is a warning and is not merged."""
    raw = provenance.step_provenance_of(metadata)
    if raw is not None:
        try:
            provenances[step] = StepProvenance.model_validate(raw).model_dump(mode="json")
        except ValueError as err:
            warnings.append(f"{label}: the FunSuite code it records does not follow the contract and is not merged: {err}")
    recorded = toolchain.step_toolchain_of(metadata)
    if toolchains is not None and recorded is not None:
        try:
            toolchains[step] = StepToolchain.model_validate(recorded).model_dump(mode="json")
        except ValueError as err:
            warnings.append(f"{label}: the environments and databases it records do not follow the contract and are not merged: {err}")


def _validated_step_status(raw: Any, label: str, warnings: list[str]) -> dict[str, Any] | None:
    """``raw`` (a ``step_status`` as a report holds it) checked against the contract, as the JSON the dataset carries. A status that breaks
    the contract is a warning and is not merged: the web then says "not recorded", never a level made up from the rest of the report."""
    if raw is None:
        return None
    try:
        return StepStatus.model_validate(raw).model_dump(mode="json")
    except ValueError as err:
        warnings.append(f"{label}: its recorded status level does not follow the contract and is not merged: {err}")
        return None


#: The key of ``metadata`` that holds :class:`BgcAnnotateStates` in the dataset the web loads (T432).
BGC_ANNOTATE_STATES_KEY = "bgc_annotate"

#: The key of ``metadata`` that holds, in the dataset the web loads, the part of the report's ``metadata.reconciliation`` the page quotes (T505):
#: ``secretion``, reconciliation's record of the classical-secretion class and of the GPI proxy's calibration and use; ``virulence`` (T686), ``resistance`` (T694) and ``family_names`` (T791, the names of
#: the families the summaries cite) and ``go_terms`` (T792, the GO terms of the genes counted by GO slim and tested for over-representation).
RECONCILIATION_RECORD_KEY = "reconciliation"


def secretion_record(report: BgcAnnotateReport) -> dict[str, Any] | None:
    """The report's own ``metadata.reconciliation.secretion`` (T481, ``docs/bgc_annotate.md`` §14.10), copied as written: the class counts,
    the GPI proxy's calibration (PPV, reference set, DeepLoc model), its minimum and the run's sentence for each case of its use. A few hundred
    bytes, bounded by the classes and reasons of the vocabulary. ``None`` for a report written before the card, and when reconciliation did not run."""
    reconciliation = report.metadata.get("reconciliation")
    secretion = reconciliation.get("secretion") if isinstance(reconciliation, dict) else None
    return secretion if isinstance(secretion, dict) else None


def virulence_record(report: BgcAnnotateReport) -> dict[str, Any] | None:
    """The report's own ``metadata.reconciliation.virulence`` (T686, policy P19, ``docs/bgc_annotate.md`` §32.11), copied as written: the run's host context, the state of each annotator of
    the axis with the reasons of the ones that did not run, T688's release gate (open or not, what it needs, what is recorded), the genes by association and by evidence kind, and the
    count of classifier rows raised. No gene is in it (a few hundred bytes), so the dataset stays small. ``None`` for a report written before the card and when reconciliation did not run."""
    reconciliation = report.metadata.get("reconciliation")
    virulence = reconciliation.get("virulence") if isinstance(reconciliation, dict) else None
    return virulence if isinstance(virulence, dict) else None


def resistance_record(report: BgcAnnotateReport) -> dict[str, Any] | None:
    """The report's own ``metadata.reconciliation.resistance`` (T694, policy P6, ``docs/bgc_annotate.md`` §33.10), copied as written: whether the two-allele test was made (``assessed``) or is undefined for
    the input (``not_assessable`` with the annotator's code and reason: undefined is not negative), the state of ``self_resistance`` with its recorded reasons, the counts of genes and BGCs, the panel's readings and
    the contract as applied (the types that set no role). No gene is in it, so the dataset stays small. ``None`` for a report written before the card and when reconciliation did not run."""
    reconciliation = report.metadata.get("reconciliation")
    resistance = reconciliation.get("resistance") if isinstance(reconciliation, dict) else None
    return resistance if isinstance(resistance, dict) else None


def family_names_record(report: BgcAnnotateReport) -> dict[str, Any] | None:
    """The report's own ``metadata.reconciliation.family_names`` (T791, ``docs/bgc_annotate.md`` §6.3), copied as written: one entry for every family id a gene or BGC summary cites, with the
    name the evidence rows of the run or the package's list of regulator families record for it (``null`` where none does), the parent of a subfamily and the six CAZy classes. A few
    thousand bytes (an entry holds an id and a name), no gene in it. ``None`` for a report written before the card and when reconciliation did not run."""
    reconciliation = report.metadata.get("reconciliation")
    names = reconciliation.get(FAMILY_NAMES_SUMMARY_KEY) if isinstance(reconciliation, dict) else None
    return names if isinstance(names, dict) else None


def go_terms_record(report: BgcAnnotateReport) -> dict[str, Any] | None:
    """The report's own ``metadata.reconciliation.go_terms`` (T792, ``docs/bgc_annotate.md`` §6.4), copied as written: the GO terms of the genes counted by GO slim and tested for over-representation
    by group (the clusters of a class of a genome, a cluster of a Gene Prediction input), or, when no GO source finished or the ontology cannot be read, the status ``not_assessed`` with its reason.
    No gene is in it (counts and GO terms only; about 35 kB for a genome with 81 BGCs). ``None`` for a report written before the card and when reconciliation did not run."""
    reconciliation = report.metadata.get("reconciliation")
    terms = reconciliation.get(GO_TERMS_SUMMARY_KEY) if isinstance(reconciliation, dict) else None
    return terms if isinstance(terms, dict) else None


def _place_annotation(
    bgc_map: Mapping[str, dict[str, Any]], report: BgcAnnotateReport, outside: Any = None
) -> tuple[list[str], list[str]]:
    """Put each summary of ``report`` in its BGC and gene; return the BGCs and the ``<locus tag> in <bgc id>`` genes the dataset
    does not hold (their summaries are not placed). A summary of a gene no BGC lists (``bgc_ids`` empty, T614: with Gene Prediction every protein Gene Prediction
    kept is annotated) is put in the gene of ``outside`` (the dataset's ``genes_outside_bgcs``) with its locus tag, and is counted as
    ``<locus tag> outside every BGC`` when the dataset does not hold it."""
    missing_bgcs = [summary.bgc_id for summary in report.bgcs if summary.bgc_id not in bgc_map]
    for summary in report.bgcs:
        if summary.bgc_id in bgc_map:
            bgc_map[summary.bgc_id]["annotation"] = summary.model_dump(mode="json", exclude=BGC_ANNOTATION_NOT_IN_DATASET)
    missing_genes: list[str] = []
    outside_genes = [entry for entry in (outside if isinstance(outside, list) else []) if isinstance(entry, dict)]
    for gene in report.genes:
        if not gene.bgc_ids:
            outside_targets = [entry for entry in outside_genes if entry.get("locus_tag") == gene.locus_tag]
            if not outside_targets:
                missing_genes.append(f"{gene.locus_tag} outside every BGC")
            for entry in outside_targets:
                entry["annotation"] = gene.model_dump(mode="json")
            continue
        for bgc_id in gene.bgc_ids:
            bgc = bgc_map.get(bgc_id)
            if bgc is None:
                continue  # counted with the BGC
            genes = bgc.get("genes")
            targets = [
                entry
                for entry in (genes if isinstance(genes, list) else [])
                if isinstance(entry, dict) and entry.get("locus_tag") == gene.locus_tag
            ]
            if not targets:
                missing_genes.append(f"{gene.locus_tag} in {bgc_id}")
            for entry in targets:
                entry["annotation"] = gene.model_dump(mode="json")
    return missing_bgcs, missing_genes


def _not_placed_warnings(missing_bgcs: Sequence[str], missing_genes: Sequence[str], source: Path) -> list[str]:
    """The one warning of summaries that found no place in the dataset (``[]`` when every summary did)."""
    if not missing_bgcs and not missing_genes:
        return []
    first = (missing_bgcs or missing_genes)[0]
    return [
        f"{step_title(BGC_ANNOTATE)} report {source} names {len(missing_bgcs)} BGC(s) and {len(missing_genes)} gene(s) "
        f"the dataset does not hold (first: {first}); their summaries were not merged: re-run "
        f"{step_title(BGC_ANNOTATE)} on this BGC Mining result"
    ]


def attach_bgc_annotation(
    bgc_map: Mapping[str, dict[str, Any]], report: BgcAnnotateReport, source: Path, outside: Any = None
) -> list[str]:
    """Put BGC Annotate's summaries into the dataset (T263, ``docs/bgc_annotate.md`` §2.2): each
    ``BgcAnnotationSummary`` becomes the ``annotation`` of the BGC it names (``bgc_map``: the dataset's BGCs by
    ``consolidated_id``) and each ``GeneAnnotation`` the ``annotation`` of its gene in every BGC it names (the gene
    of that BGC with its ``locus_tag``). Nothing is computed or recomputed: the blocks are the report's, as JSON,
    except that a BGC's block leaves out ``BGC_ANNOTATION_NOT_IN_DATASET`` (its ``context_rows``, T350, decision 42):
    the web asks the server for one BGC's rows when it shows them (``GET /api/results/annotation-context``).

    A summary that names a BGC or a gene the dataset does not hold (the report was written for another BGC Mining
    run of the sample) is not placed; the one warning returned names how many and the first, and says to re-run
    BGC Annotate. ``[]`` when every summary found its place.
    """
    missing_bgcs, missing_genes = _place_annotation(bgc_map, report, outside)
    return _not_placed_warnings(missing_bgcs, missing_genes, source)


def bgc_annotate_states(
    report: BgcAnnotateReport, missing_bgcs: Sequence[str] = (), missing_genes: Sequence[str] = ()
) -> BgcAnnotateStates:
    """How the run of ``report`` ended, for the dataset the web loads (T432, decision 52): its tool runs (annotator, tool, status,
    the reason the report records for a ``failed`` or ``not_requested`` one, the tool's version and the proteins searched and with
    a row), its ``status`` and reconciliation version, and the summaries the merge could not place (``missing_bgcs`` and
    ``missing_genes`` of :func:`_place_annotation`). Copied from the report, never worded or judged here."""
    first = (list(missing_bgcs) or list(missing_genes) or [""])[0]
    return BgcAnnotateStates(
        status=report.status,
        reconciliation_version=report.reconciliation_version,
        tool_runs=[
            AnnotationRunState(
                annotator=run.annotator,
                tool=run.tool,
                status=run.status,
                reason=run.reason,
                tool_version=run.tool_version,
                keys_searched=run.keys_searched,
                keys_with_rows=run.keys_with_rows,
            )
            for run in report.tool_runs
        ],
        not_placed=AnnotationSummariesNotPlaced(bgcs=len(missing_bgcs), genes=len(missing_genes), first=first)
        if missing_bgcs or missing_genes
        else None,
    )


def load_merged_dataset(
    consolidated_json_path: Path,
    chemical_structure_json_path: Path | None = None,
    chemical_classification_json_path: Path | None = None,
    bioactivity_properties_json_path: Path | None = None,
    svg_dir: Path | None = None,
    bgc_annotate_json_path: Path | None = None,
) -> Enrichment:
    """The dataset ``GET /api/results`` serves: ``consolidated_json_path`` read and merged with the
    Chemical Structure, Chemical Classification and Bioactivity & Properties reports of its sample in memory (:func:`merge_step_reports`). **Writes nothing** (T151).

    ``Enrichment.data`` is empty when ``consolidated_json_path`` is no file. Raises
    ``EnrichmentError`` when the dataset itself cannot be read as a JSON object with a ``bgcs``
    list (nothing can be merged into it or served then).
    """
    consolidated_p = Path(consolidated_json_path)
    if not consolidated_p.is_file():
        return Enrichment(data={})
    return merge_step_reports(
        read_consolidated_dataset(consolidated_p),
        sample_dir_of(consolidated_p),
        chemical_structure_json_path=chemical_structure_json_path,
        chemical_classification_json_path=chemical_classification_json_path,
        bioactivity_properties_json_path=bioactivity_properties_json_path,
        svg_dir=svg_dir,
        bgc_annotate_json_path=bgc_annotate_json_path,
    )


#: The field of a BGC each step's merged record fills (:func:`merge_step_reports`), by step id.
MERGED_BGC_FIELDS: dict[str, str] = {
    BGC_ANNOTATE: "annotation",
    CHEMICAL_STRUCTURE: "structure_prediction",
    CHEMICAL_CLASSIFICATION: "chemical_classification",
    BIOACTIVITY_PROPERTIES: "bioactivity_properties",
}


def merged_step_counts(data: Mapping[str, Any]) -> dict[str, int]:
    """How many BGCs of a merged dataset hold a record of each step (``MERGED_BGC_FIELDS``): the figure the command and
    the job log say, counted from the dataset itself, never from what was meant to be merged."""
    bgcs = [bgc for bgc in data.get("bgcs") or [] if isinstance(bgc, dict)]
    return {step: sum(1 for bgc in bgcs if bgc.get(field_name)) for step, field_name in MERGED_BGC_FIELDS.items()}


def merged_counts_words(data: Mapping[str, Any]) -> str:
    """``BGC Annotate 9 of 9, Chemical Structure 9 of 9, ...``: the BGCs of a merged dataset that hold each step's record."""
    total = sum(1 for bgc in data.get("bgcs") or [] if isinstance(bgc, dict))
    return ", ".join(f"{step_title(step)} {count} of {total}" for step, count in merged_step_counts(data).items())


def write_merged_dataset(
    consolidated_json_path: Path,
    chemical_structure_json_path: Path | None = None,
    chemical_classification_json_path: Path | None = None,
    bioactivity_properties_json_path: Path | None = None,
    svg_dir: Path | None = None,
    bgc_annotate_json_path: Path | None = None,
    output_path: Path | None = None,
) -> Enrichment:
    """The one write of the merged dataset (T368, board decision 51): :func:`load_merged_dataset`, then the result written
    to ``output_path`` (default ``<sample>/merged/fungi_bgc_merged.json``, ``MERGED_DATASET_JSON``). A web job calls it once,
    after both of its branches ended (BGC Annotate, and Chemical Structure to Bioactivity & Properties), ``funsuite
    merge-reports`` calls it for a CLI tree and the Snakemake rule ``merged_dataset`` after every report it declares: the
    three give the same file for the same reports. ``GET /api/results`` never does (it merges in memory, T151).

    **``consolidated_json_path`` is never written.** Until T368 a web job wrote the merged dataset back into it; that file is
    an input of Chemical Structure and BGC Annotate, so on a CLI or Snakemake tree a rewrite would have made the next
    ``snakemake`` run do both again (a real dry run after the rewrite plans ``bgc_annotate``, ``chemical_structure``,
    ``chemical_classification`` and ``bioactivity_properties``), and board decision 51 keeps ``consolidated/`` as BGC Mining
    wrote it. The file is written as :func:`load_merged_dataset` returns the dataset, a BGC's ``context_rows`` left out
    (``BGC_ANNOTATION_NOT_IN_DATASET``): they are ``bgc_annotate.json``'s and ``evidence/<annotator>.bgc.tsv``.

    While any failure stands nothing is written, so a half-merged dataset is never on disk (an earlier merged file stays as
    it was). The write replaces the file atomically, so a concurrent reader sees the old dataset or the new one, never a cut
    one; a write that fails is ``Enrichment.save_error``. Raises ``EnrichmentError`` as :func:`load_merged_dataset` does.
    """
    consolidated_p = Path(consolidated_json_path)
    enrichment = load_merged_dataset(
        consolidated_p,
        chemical_structure_json_path=chemical_structure_json_path,
        chemical_classification_json_path=chemical_classification_json_path,
        bioactivity_properties_json_path=bioactivity_properties_json_path,
        svg_dir=svg_dir,
        bgc_annotate_json_path=bgc_annotate_json_path,
    )
    if enrichment.failures or not consolidated_p.is_file():
        return enrichment
    target = Path(output_path) if output_path else sample_dir_of(consolidated_p) / MERGED_DATASET_JSON
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        _write_json_atomic(target, enrichment.data)
    except OSError as err:
        enrichment.save_error = f"the merged dataset could not be saved to {target}: {err}"
    return enrichment


#: How many characters of a recorded service message a tool card quotes (the whole text stays in the report's ``*_warnings``).
CARD_MESSAGE_CHARS = 240


def _first_recorded_message(warnings: Any) -> str | None:
    """The message of the first warning that is a failure (not a structure withheld on purpose), as the step recorded it, cut for a card.

    T429's finding, folded into T452: the ClassyFire card said ``failed`` with a count and the hosts and not the message the step recorded
    (HTTP 500 ...), so the Progress page could not say why; the message was only in the log."""
    for warning in warnings or []:
        if not isinstance(warning, dict) or warning.get("withheld"):
            continue
        message = " ".join(str(warning.get("message") or "").split())
        if message:
            return message if len(message) <= CARD_MESSAGE_CHARS else message[: CARD_MESSAGE_CHARS - 1].rstrip() + "…"
    return None


def _with_recorded_message(snippet: str, warnings: Any) -> str:
    message = _first_recorded_message(warnings)
    return f"{snippet}. Recorded: {message}" if message else snippet


def _report_npclassifier_status(
    job_manager: JobManager, job_id: str, meta: dict[str, Any], chemical_classification_json: Path | None = None
) -> None:
    """Tool card of the local NP-Classifier run from the Chemical Classification report metadata (T38, T191).

    ``bypassed`` when no SMILES was available or the run was skipped, ``failed`` when every
    SMILES failed, otherwise ``completed`` with the number of failures shown. The artifact of a
    card that ran NP-Classifier is the Chemical Classification report (``chemical_classification_json``), whose ``npclassifier_*``
    fields hold the answers and the warnings (T122).
    """
    artifact = str(chemical_classification_json) if chemical_classification_json else ""
    unique = int(meta.get("npclassifier_unique_smiles", 0) or 0)
    classified = int(meta.get("npclassifier_classified", 0) or 0)
    failed = len(meta.get("npclassifier_warnings", []) or [])
    withheld = int(meta.get("npclassifier_withheld", 0) or 0)
    held = f", {withheld} partial structure(s) withheld (wildcard atom, not classified)" if withheld else ""
    if meta.get("npclassifier_skipped"):
        job_manager.update_tool_status(job_id, "npclassifier", "bypassed", "NPClassifier skipped")
    elif unique == 0:
        job_manager.update_tool_status(
            job_id,
            "npclassifier",
            "bypassed",
            "No predicted SMILES to classify"
            if not withheld
            else f"No whole predicted SMILES to classify: {withheld} partial structure(s) withheld (wildcard atom, not classified)",
        )
    elif classified == 0 and failed:
        job_manager.update_tool_status(
            job_id,
            "npclassifier",
            "failed",
            _with_recorded_message(
                f"All {failed} SMILES failed in the local NP-Classifier run (see the report's npclassifier_warnings){held}",
                meta.get("npclassifier_warnings"),
            ),
            artifact,
        )
    else:
        job_manager.update_tool_status(
            job_id,
            "npclassifier",
            "completed",
            _with_recorded_message(f"{classified} BGC(s) classified, {failed} SMILES failed{held}", meta.get("npclassifier_warnings"))
            if failed
            else f"{classified} BGC(s) classified, {failed} SMILES failed{held}",
            artifact,
        )


def _report_classyfire_status(
    job_manager: JobManager, job_id: str, meta: dict[str, Any], chemical_classification_json: Path | None = None
) -> None:
    """Tool card of the ClassyFire REST lookups from the Chemical Classification report metadata (T39).

    ``bypassed`` when no SMILES was available or the call was skipped, ``failed`` when every
    SMILES failed or was unclassified, otherwise ``completed`` with the misses shown. The artifact
    of a card that called the service is the Chemical Classification report (``chemical_classification_json``), as for NPClassifier.
    """
    artifact = str(chemical_classification_json) if chemical_classification_json else ""
    unique = int(meta.get("classyfire_unique_smiles", 0) or 0)
    classified = int(meta.get("classyfire_classified", 0) or 0)
    failed = len(meta.get("classyfire_warnings", []) or [])
    withheld = int(meta.get("classyfire_withheld", 0) or 0)
    held = f", {withheld} partial structure(s) withheld (wildcard atom, nothing sent)" if withheld else ""
    hosts = ", ".join(h for h in (meta.get("classyfire_mirror"), meta.get("classyfire_endpoint")) if h)
    if meta.get("classyfire_skipped"):
        job_manager.update_tool_status(job_id, "classyfire", "bypassed", "ClassyFire skipped")
    elif unique == 0:
        job_manager.update_tool_status(
            job_id,
            "classyfire",
            "bypassed",
            "No predicted SMILES to classify"
            if not withheld
            else f"No whole predicted SMILES to classify: {withheld} partial structure(s) withheld (wildcard atom, nothing sent)",
        )
    elif classified == 0 and failed:
        job_manager.update_tool_status(
            job_id,
            "classyfire",
            "failed",
            _with_recorded_message(f"All {failed} SMILES unclassified or failed at {hosts}{held}", meta.get("classyfire_warnings")),
            artifact,
        )
    else:
        # T462: how many of the classes are of the compound without stereochemistry (the service answered the stereo-free entity)
        stereo_free = int(meta.get("classyfire_stereo_free", 0) or 0)
        flat = f" ({stereo_free} of them the class of the compound without stereochemistry)" if stereo_free else ""
        snippet = (
            f"{classified} BGC(s) classified{flat}, {failed} SMILES unclassified/failed, "
            f"{meta.get('classyfire_queries_submitted', 0)} quer(y/ies) submitted, "
            f"{meta.get('classyfire_cache_hits', 0)} cache hit(s){held}"
        )
        job_manager.update_tool_status(
            job_id,
            "classyfire",
            "completed",
            _with_recorded_message(snippet, meta.get("classyfire_warnings")) if failed else snippet,
            artifact,
        )


def _report_admet_ai_status(
    job_manager: JobManager, job_id: str, meta: dict[str, Any], bioactivity_properties_json: Path | None = None
) -> None:
    """Tool card of ADMET-AI (T40) from the Bioactivity & Properties report metadata: run, no SMILES, or skipped.

    The artifact is the CSV the upstream ``admet_predict`` wrote when the report names one, else
    the Bioactivity & Properties report (``bioactivity_properties_json``) that holds the profiles (T122).
    """
    info = meta.get("admet_ai") or {}
    submitted = int(info.get("smiles_submitted") or 0)
    withheld = int(meta.get("admet_ai_withheld") or 0)
    held = f"; {withheld} partial structure(s) withheld (wildcard atom, not profiled)" if withheld else ""
    if not info.get("enabled", True):
        job_manager.update_tool_status(job_id, "admet_ai", "bypassed", "ADMET-AI skipped")
        return
    if submitted == 0:
        job_manager.update_tool_status(
            job_id,
            "admet_ai",
            "bypassed",
            "No predicted SMILES to profile"
            if not withheld
            else f"No whole predicted SMILES to profile: {withheld} partial structure(s) withheld (wildcard atom)",
        )
        return
    predicted = int(info.get("smiles_predicted") or 0)
    job_manager.update_tool_status(
        job_id,
        "admet_ai",
        "completed",
        f"{predicted}/{submitted} SMILES profiled by ADMET-AI {info.get('version', '?')} "
        f"(logP, TPSA, HBD/HBA, QED, Lipinski + TDC ADMET endpoints); bioactivity scores not computed{held}",
        artifact=str(info.get("output_csv") or bioactivity_properties_json or ""),
    )


def _report_deeppk_status(
    job_manager: JobManager, job_id: str, meta: dict[str, Any], bioactivity_properties_json: Path
) -> None:
    """Tool card of Deep-PK (T95) from the Bioactivity & Properties report metadata.

    ``bypassed`` when the job did not ask for it (nothing was sent) or there was no predicted
    SMILES, ``failed`` when the service could not be used (``metadata.deeppk.error``: unreachable, a persistent
    HTTP error, a job past its deadline, an answer of an unknown shape; T433, decision 53), with the recorded
    reason, otherwise ``completed`` with "N of M SMILES predicted, K cached, job <id> in S s" and the failures
    named. A failed Deep-PK does not fail the job: the step has written its report with the PIKAChU and ADMET-AI
    values, and each record says why it has no Deep-PK answer (``metadata.deeppk_error``). The artifact is the
    Bioactivity & Properties report, the file whose ``deeppk`` blocks hold the answers.
    """
    info = meta.get("deeppk") or {}
    if not info.get("enabled"):
        job_manager.update_tool_status(job_id, "deeppk", "bypassed", DEEPPK_NOT_REQUESTED)
        return
    submitted = int(info.get("smiles_submitted") or 0)
    withheld = int(meta.get("deeppk_withheld") or 0)
    if submitted == 0:
        job_manager.update_tool_status(
            job_id,
            "deeppk",
            "bypassed",
            "No predicted SMILES to send to Deep-PK: nothing was sent"
            if not withheld
            else f"No whole predicted SMILES to send to Deep-PK: {withheld} partial structure(s) withheld "
            "(wildcard atom), nothing was sent",
        )
        return
    predicted = int(info.get("smiles_predicted") or 0)
    failures = info.get("failures") or []
    jobs = [j for j in (info.get("jobs") or []) if isinstance(j, dict)]
    seconds = sum(float(j.get("seconds") or 0) for j in jobs)
    job_ids = ", ".join(str(j["job_id"]) for j in jobs if j.get("job_id"))
    cached = int(info.get("cache_hits") or 0)
    error = str(info.get("error") or "").strip()
    if error:
        # The reason as the producer recorded it (T125). What the service did answer (the cache, an earlier job) stays.
        job_manager.update_tool_status(
            job_id,
            "deeppk",
            "failed",
            error
            if not predicted
            else f"{predicted} of {submitted} SMILES predicted by Deep-PK ({cached} cached) before it failed: {error}",
            artifact=str(bioactivity_properties_json),
        )
        return
    snippet = f"{predicted} of {submitted} SMILES predicted by Deep-PK, {cached} cached, " + (
        f"job {job_ids} in {seconds:.0f} s" if job_ids else "no request sent: every answer came from the cache"
    )
    if failures:
        snippet += f"; {len(failures)} refused by the service (metadata.deeppk.failures)"
    if withheld:
        snippet += f"; {withheld} partial structure(s) withheld (wildcard atom, not sent)"
    job_manager.update_tool_status(job_id, "deeppk", "completed", snippet, artifact=str(bioactivity_properties_json))


def _report_chamois_status(
    job_manager: JobManager, job_id: str, meta: dict[str, Any], chemical_classification_json: Path
) -> None:
    """Tool card of CHAMOIS (T101) from the Chemical Classification report metadata.

    ``bypassed`` when the job did not ask for it (no run happened), when it asked and no BGC of the
    sample has an antiSMASH region (T631: CHAMOIS was not started) or there was no BGC,
    ``failed`` when it was requested but predicted nothing (the whole run failed, or no BGC had a
    usable region GenBank file), otherwise ``completed`` with "N BGC(s) predicted from K region
    file(s)", the misses counted and the BGCs antiSMASH did not predict (skipped, no miss) named.
    The artifact is the Chemical Classification report, the file whose ``chamois`` blocks hold the answers.
    """
    if meta.get("chamois_skipped"):
        no_region = meta.get("chamois_reason") == CHAMOIS_NO_ANTISMASH_REGION_SAMPLE_REASON
        job_manager.update_tool_status(job_id, "chamois", "bypassed", CHAMOIS_NO_ANTISMASH_REGION if no_region else CHAMOIS_NOT_REQUESTED)
        return
    warnings = [w for w in (meta.get("chamois_warnings") or []) if isinstance(w, dict)]
    classified = int(meta.get("chamois_classified") or 0)
    run = meta.get("chamois") or {}
    if classified == 0:
        if not warnings:
            job_manager.update_tool_status(job_id, "chamois", "bypassed", "No BGC to classify with CHAMOIS")
            return
        # A run-wide message (host not ready, run failed) comes first; else the first miss.
        first = next((w for w in warnings if not w.get("bgc_id")), warnings[0])
        job_manager.update_tool_status(
            job_id,
            "chamois",
            "failed",
            f"Requested, but CHAMOIS predicted no BGC ({len(warnings)} miss(es)): {first.get('message')}",
        )
        return
    regions = int(run.get("records_predicted") or 0)
    snippet = f"{classified} BGC(s) predicted from {regions} region file(s) by CHAMOIS {run.get('version', '')}".rstrip()
    if warnings:
        snippet += f"; {len(warnings)} miss(es), blocks left null (metadata.chamois_warnings)"
    no_region = int(meta.get("chamois_no_antismash_region") or 0)
    if no_region:
        snippet += f"; {no_region} BGC(s) skipped: antiSMASH predicted no BGC there"
    job_manager.update_tool_status(job_id, "chamois", "completed", snippet, artifact=str(chemical_classification_json))


def chemical_structure_command(
    python: Path,
    consolidated_json: Path,
    sample_out_dir: Path,
    log_dir: Path,
    cpus: int | None = None,
    paras: bool = True,
) -> list[str]:
    """The ``funsuite chemical-structure`` call of a web job (T87), run with ``python`` (``chemical_structure_python``).

    The same run the runner made in-process before: the ensemble engine with RAIChU, BGC-MAP and
    the RiPP hunter (:data:`CHEMICAL_STRUCTURE_ENGINE`, :data:`CHEMICAL_STRUCTURE_SKIPPED`), the sample's antiSMASH
    directory, and the output-contract paths the Snakemake rule declares. Its own run logs go
    under ``log_dir``. ``--cpus`` is the job's allocation (``None``: every available CPU, T100). ``paras`` (the
    launcher's PARAS box, ticked by default since T453) passes ``--paras --paras-model paras`` (the standard model, never another),
    or ``--no-paras`` when the box is unticked: ``funsuite chemical-structure`` asks PARAS unless told not to.
    """
    return [
        str(python),
        "-m",
        "funsuite_bgc_np.cli",
        "chemical-structure",
        str(consolidated_json),
        "--output",
        str(write_path(sample_out_dir, CHEMICAL_STRUCTURE_JSON)),
        "--output-tsv",
        str(write_path(sample_out_dir, CHEMICAL_STRUCTURE_STACHELHAUS_TSV)),
        "--engine",
        CHEMICAL_STRUCTURE_ENGINE,
        "--gene-scope",
        CHEMICAL_STRUCTURE_GENE_SCOPE,
        *(f"--skip-{name}" for name in CHEMICAL_STRUCTURE_SKIPPED),
        "--antismash-dir",
        str(write_path(sample_out_dir, "antismash")),
        "--svg-dir",
        str(write_path(sample_out_dir, CHEMICAL_STRUCTURE_SVG_DIR)),
        "--cpus",
        str(resolve_cpus(cpus)),
        "--log-dir",
        str(log_dir),
        *(["--paras", "--paras-model", CHEMICAL_STRUCTURE_PARAS_MODEL] if paras else ["--no-paras"]),
    ]


def _chemical_structure_env(cpus: int | None = None) -> dict[str, str]:
    """Environment of the Chemical Structure subprocess: with ``FUNSUITE_RAICHU_ENV`` its ``bin/`` first on
    ``PATH`` and no ``PYTHONPATH`` (``tool_subprocess_env``), else this one; unbuffered, so each
    line reaches the job log when it is printed. The OpenMP/BLAS pools follow the job's ``cpus``
    (``None``: every available CPU, T100)."""
    bin_dir = env_bin_dir(RAICHU_ENV_VAR)
    env = tool_subprocess_env(bin_dir) if bin_dir is not None else dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    return thread_environment(cpus, base=env)


def bgc_annotate_python() -> Path:
    """Interpreter that runs BGC Annotate (``funsuite bgc-annotate``) for the web runner (T266): this server's own. The
    step runs in the root environment, as the CLI and the Snakemake rule ``bgc_annotate`` (``conda: "funsuite-bgc-np"``)
    run it; each annotator reaches its tool through its own ``FUNSUITE_<TOOL>_ENV``."""
    return Path(sys.executable)


def bgc_annotate_command(
    python: Path,
    consolidated_json: Path,
    sample_out_dir: Path,
    log_dir: Path,
    cpus: int | None = None,
    annotators: Sequence[str] = (),
    eggnog_sensitive: bool = False,
    deeptmhmm2: bool = True,
    host_context: str = DEFAULT_HOST_CONTEXT,
    structure_search_scope: str = structure_search_module.DEFAULT_SCOPE,
) -> list[str]:
    """The ``funsuite bgc-annotate`` call of a web job (T266), run with ``python`` (:func:`bgc_annotate_python`). ``structure_search_scope`` (T287 split (b)) adds
    ``--structure-search-scope`` unless it is ``all``, the command's default, when ``structure_search`` is among the ``annotators``. ``host_context`` (the job's host,
    T677 D2) adds ``--host-context`` unless it is ``unknown``, the command's default. ``eggnog_sensitive``
    (the launcher's opt-in box, T594) adds ``--eggnog-sensitive``: eggNOG-mapper's DIAMOND search at the sensitive sensitivity, still
    on the Fungi-only database. ``deeptmhmm2`` false (the launcher's DeepTMHMM2 box unticked, T655) adds ``--no-deeptmhmm2``: DeepTMHMM2 is left
    out of the InterProScan run.

    It names its ``annotators`` (``--annotators=``, empty for none): the ones :func:`job_parameters` records, the built
    annotators the specification runs by default whose BGC Mining input the job has (decision 21: the web job chooses
    none; T267: ``antismash_harvest`` only when antiSMASH is among the job's BGC Mining tools; ``interproscan_ingest``
    (T268, T316: InterProScan and SMIPS on the BGC proteins), ``context_ingest`` (T269), ``reference_homology`` (T270),
    ``eggnog_mapper`` (T271), ``kofamscan`` (T492), ``dbcan`` (T272), ``merops`` (T273), ``tcdb`` (T274), ``localization`` (T275), ``transcription_factors`` (T276), ``catalytic_integrity`` (T277) and ``p450`` (T278) always, ``annotators_for_bgc_mining``). It runs on the BGC Mining report this job wrote, writing the output-contract path the
    Snakemake rule declares (``bgc_annotate/bgc_annotate.json``). Its own run logs go under ``log_dir``. ``--cpus`` is the
    job's whole allocation (``None``: every available CPU, T100), as Chemical Structure's beside it (decision 39,
    ``docs/pipeline_five_steps.md`` §7 Q4). No ``--timeout-min``: the command bounds its annotators by
    ``TOOL_TIMEOUTS_MIN["bgc_annotate"]``, the limit this runner also puts on it.
    """
    return [
        str(python),
        "-m",
        "funsuite_bgc_np.cli",
        "bgc-annotate",
        str(consolidated_json),
        "--output",
        str(write_path(sample_out_dir, BGC_ANNOTATE_JSON)),
        "--cpus",
        str(resolve_cpus(cpus)),
        "--log-dir",
        str(log_dir),
        f"--annotators={','.join(annotators)}",
        *(["--eggnog-sensitive"] if eggnog_sensitive else []),
        *(["--no-deeptmhmm2"] if not deeptmhmm2 else []),
        *(["--host-context", check_host_context(host_context)] if host_context != DEFAULT_HOST_CONTEXT else []),
        *(
            ["--structure-search-scope", structure_search_scope]
            if structure_search_scope != structure_search_module.DEFAULT_SCOPE and structure_search_module.ANNOTATOR in annotators
            else []
        ),
    ]


def _bgc_annotate_env(cpus: int | None = None) -> dict[str, str]:
    """Environment of the BGC Annotate subprocess: this one (the root environment, ``PYTHONPATH`` included), unbuffered
    so each line reaches the job log when it is printed, with the OpenMP/BLAS pools following the job's ``cpus``."""
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    return thread_environment(cpus, base=env)


# ---------------------------------------------------------------------------------------------
# The thresholds a job ran with (T126, decision 21)
# ---------------------------------------------------------------------------------------------

#: Key of the thresholds record in ``metadata`` of the consolidated report (data dictionary §1.C).
JOB_PARAMETERS_KEY = "parameters"
#: Who wrote the record. The web launcher accepts no threshold (decision 21), so every value in it
#: is the documented default that was in force when the job started.
JOB_PARAMETERS_SOURCE = WEB_SOURCE
JOB_PARAMETERS_BASIS = (
    "The web app sets no threshold: every value is the documented default in force when the job "
    "started, read from funsuite_bgc_np.defaults.TOOL_DEFAULTS and from the constants and settings "
    "each step reads. Another value needs `funsuite bgc-mining` / the Snakemake workflow."
)


def _settings(config: Any) -> dict[str, Any]:
    """The fields of a service-settings dataclass (``ClassyFireConfig`` ...) as they are in force,
    without ``cache_dir``: a place on this host, not a setting of the service call."""
    return {f.name: getattr(config, f.name) for f in dataclasses.fields(config) if f.name != "cache_dir"}


def job_parameters(
    *,
    mining_tools: Sequence[str],
    cpus: int | None,
    skip_corefinder: bool,
    skip_bigscape: bool,
    skip_mibig_blast: bool,
    starfish_sketch_merge_bp: int,
    icsbgc_skip_cassis: bool,
    deeppk: bool,
    chamois: bool,
    paras: bool = True,
    cupp: bool = False,
    hitec: bool = True,
    contp: bool = True,
    eggnog_sensitive: bool = False,
    gene_prediction: GenePredictionRequest | None = None,
    deeptmhmm2: bool = True,
    host_context: str = DEFAULT_HOST_CONTEXT,
    structure_search: bool = False,
    structure_search_scope: str = structure_search_module.DEFAULT_SCOPE,
) -> dict[str, Any]:
    """The thresholds and switches a web job runs with, the record stored as
    ``metadata["parameters"]`` of its report (T126).

    Nothing here is a number of its own: a tool's section is a copy of ``TOOL_DEFAULTS[<tool>]``
    (every key it has, so a threshold added there appears here), the other values are the constants
    and settings classes the steps read (``CASSIS_DEFAULT_*``, ``ICSBGC_CASSIS_PARAMETERS``,
    ``KCB_*``, ``BIGSCAPE_*_SEED``, ``ClassyFireConfig()`` ...) and the
    arguments this runner passes (``starfish_sketch_merge_bp``, the skip switches, ``cpus``). A
    stage the job skips or did not ask for says so and carries no number: none is in force. An
    unusable ``FUNSUITE_BGC_MAC_MAP_ESM_MB`` raises here, naming the variable, before BGC Mining.
    """

    def defaults(section: str) -> dict[str, Any]:
        return copy.deepcopy(TOOL_DEFAULTS[section])

    bgc_mining: dict[str, Any] = {"mining_tools": list(mining_tools)}
    for tool in ("antismash", "fbgm", "funbgcex"):
        if tool in mining_tools:
            bgc_mining[tool] = defaults(tool)
    if "antismash" in mining_tools:
        # What the profile runs (T258): its analysis toggles and the HMM detection strictness, as
        # mining.antismash_profile_flags writes them into the command.
        flags = antismash_profile_flags(bgc_mining["antismash"]["annotation_profile"])
        bgc_mining["antismash"]["analysis_toggles"] = [flag for flag in flags if flag in ANTISMASH_ANALYSIS_TOGGLES]
        bgc_mining["antismash"]["hmmdetection_strictness"] = ANTISMASH_HMMDETECTION_STRICTNESS
    if "icsbgc" in mining_tools:
        bgc_mining["icsbgc"] = {**defaults("icsbgc"), "skip_cassis": bool(icsbgc_skip_cassis)}
        if not icsbgc_skip_cassis:
            bgc_mining["icsbgc"]["cassis_parameters"] = dict(ICSBGC_CASSIS_PARAMETERS)
    if "cassis" in mining_tools:
        bgc_mining["cassis"] = {
            "gap_length": CASSIS_DEFAULT_GAP_LENGTH,
            "frequency": CASSIS_DEFAULT_FREQUENCY,
            "meme_evalue": CASSIS_DEFAULT_MEME_EVALUE,
            "fimo_pvalue": CASSIS_DEFAULT_FIMO_PVALUE,
        }
    if "starfish" in mining_tools:
        bgc_mining["starfish"] = {"sketch_merge_bp": starfish_sketch_merge_bp}
    bgc_mining["consolidation"] = dict(defaults("consolidation"))
    # The core extent of each BGC (T443 part b, decisions 56 and 57): the rule's version and its provisional constants, copied
    # from the table (no option anywhere sets them, so the job runs these).
    bgc_mining["core_extent"] = {"rule_version": core_rule_version(), **defaults("core_extent")}
    # The split of a BGC that holds several independent core anchors (T443 part c, decisions 56 and 57): same rule.
    bgc_mining["split_rule"] = {"rule_version": split_rule_version(), **defaults("split_rule")}
    # The evidence tier of each BGC (T443 part d, decisions 56 and 77): the rule's version and its provisional constants; it replaces the tool-count
    # limits (`consensus_tier_min_tools`) a job recorded until then.
    bgc_mining["evidence_tier"] = {"rule_version": evidence_tier_version(), **defaults("evidence_tier")}
    bgc_mining["mibig_blast"] = {"run": not skip_mibig_blast}
    if not skip_mibig_blast:
        bgc_mining["mibig_blast"].update(
            defaults("mibig_blast"),
            min_perc_identity_exclusive=KCB_MIN_PERC_IDENTITY,
            min_seq_coverage_exclusive=KCB_MIN_SEQ_COVERAGE,
            min_query_hits_multi_gene_reference=KCB_MIN_QUERY_HITS,
            min_query_protein_length=MIN_QUERY_PROTEIN_LENGTH,
        )
    if gene_prediction is not None:
        # BiG-SCAPE is never run with Gene Prediction (T616, decided 2026-10-31: "when execute step 0, always skip big-scape"), whatever its own choice said: the record names the rule,
        # and the consolidation's metadata.bigscape says the same
        bgc_mining["bigscape"] = {"run": False, "skipped_with_step_0": True, "reason": BIGSCAPE_STEP_0_REASON}
    else:
        bgc_mining["bigscape"] = {"run": not skip_bigscape}
        if not skip_bigscape:
            bgc_mining["bigscape"].update(
                defaults("bigscape"),
                hash_seed=BIGSCAPE_HASH_SEED,
                numpy_seed=BIGSCAPE_NUMPY_SEED,
                # T451, decision 56: a web job is one genome; it compares with the pinned MIBiG set and reports no gcf_id
                mibig_version=MIBIG_VERSION,
                gcf_min_genomes=GCF_MIN_GENOMES,
            )
    bgc_mining["corefinder"] = {"run": not skip_corefinder}
    if gene_prediction is not None:
        # CoreFinder always runs with Gene Prediction (T614, decided 2026-10-31), over each whole sequence: its inputs are the sequences, not the BGCs, and a sequence with
        # more than the cap of CDS is read in non-overlapping windows of at most that many (T637, decided 2026-11-01)
        bgc_mining["corefinder"] = {"run": True, "always_with_step_0": True, "scope": "sequence", "max_cds_per_input": MAX_CDS_PER_INPUT}

    # ``cupp`` (the job's opt-in CUPP option, T339; decision 38's opt-in pattern) adds the cupp annotator to the defaults.
    # ``hitec`` (the job's HIT-EC switch, T471, decision 58; ON unless false) keeps the default-on ec_predictor_hitec annotator
    # in the defaults; false leaves it out.
    # ``contp`` (the job's ConTP switch, T540, the user's answers of 2026-10-29; ON unless false) keeps the default-on contp annotator.
    defaults_list = [
        name
        for name in default_annotator_names()
        if not (name == EcPredictorHitec.name and not hitec) and not (name == Contp.name and not contp)
    ]
    if hitec and contp:
        defaults_list = None
    # ``structure_search`` (the launcher's opt-in box, T287 split (b)) adds the structure_search annotator; ``structure_search_scope`` is its scope (``all`` or ``dark``).
    annotators = annotators_for_bgc_mining(
        mining_tools, with_opt_in(defaults_list, [*(["cupp"] if cupp else []), *([structure_search_module.ANNOTATOR] if structure_search else [])])
    )
    bgc_annotate: dict[str, Any] = {
        # The annotators `funsuite bgc-annotate` runs: the built ones the specification runs by default whose BGC Mining
        # input this job has (T267: antismash_harvest when antiSMASH is among its tools; interproscan_ingest, T268 and
        # T316, context_ingest, T269, reference_homology, T270, eggnog_mapper, T271, kofamscan, T492, dbcan, T272, merops, T273, tcdb, T274, localization, T275, with DeepLoc 2.1 when the user's
        # licensed copy is installed, transcription_factors, T276, catalytic_integrity, T277, and p450, T278, always). An
        # annotator card adds its own thresholds.
        "annotators": annotators,
        # The annotators' thresholds (constants of the code until T282 calibrates them, spec §5 rule 4), copied from the
        # table: T276's known-ortholog identity and coverage, T277's integrity coverage of the model's extent, T270's
        # ref_hit level-hint identities and coverage, T274's identity and coverages of each TC level, T278's P450 reference
        # identity and coverage and its project-group identities and coverage.
        "thresholds": defaults("bgc_annotate"),
        # It runs at the same time as Chemical Structure, and each of the two gets the job's whole allocation, not a
        # share of it (decision 39, docs/pipeline_five_steps.md §7 Q4).
        "runs_beside": CHEMICAL_STRUCTURE,
        "cpus": resolve_cpus(cpus),
        # The host the job was told about (T677 D2, decision 79): plant | animal | both | unknown. An annotator whose positive class needs a declared host reads it.
        "host_context": check_host_context(host_context),
        # T441 (a): the hold-out of the reference databases. A web job takes no threshold and no hold-out (decision 21): it runs production, `funsuite bgc-annotate` is given no
        # --holdout and no --exclude-reference-taxon, and the launcher has no control for either.
        "reference_holdout": reference_holdout_production(),
    }
    if "interproscan_ingest" in annotators:
        # The InterProScan run of the BGC proteins (decision 41, T316): every member the install holds, the deep-learning
        # ones included (decision 21: the web job leaves none out), GO terms and pathways, offline; then SMIPS on the rows
        # of its five members. The run's own record (bgc_annotate/interproscan/) names the members that ran.
        bgc_annotate[INTERPROSCAN_TOOL] = {
            "scope": "the proteins of the consolidated BGCs",
            "release": INTERPROSCAN_VERSION,
            "interpro": INTERPRO_DATA_VERSION,
            # T655: DeepTMHMM2 is in the list unless the job's `deeptmhmm2` switch is false (the launcher's box unticked); then the record says
            # it was left out and why (`deeptmhmm2` is a key of a job that left it out only: the record of every other job is what it was)
            "applications": run_applications(None, deeptmhmm2=deeptmhmm2),
            **({} if deeptmhmm2 else {"deeptmhmm2": {"requested": False, "reason": DEEPTMHMM2_LEFT_OUT_REASON}}),
            "skip_deep_learning": False,
            "goterms": True,
            "pathways": True,
            "formats": list(RUN_FORMATS),
            "precalc_lookup": False,
        }
        bgc_annotate["smips"] = {"applications": list(SMIPS_APPLICATIONS)}
    if "eggnog_mapper" in annotators:
        # eggNOG-mapper (T271, decision 33): the pinned release, its data release and the options of every run (a constant of
        # the code, copied from the table: upstream's defaults written out, DIAMOND's block size 2 and one index chunk, T593).
        bgc_annotate["eggnog_mapper"] = {
            "version": EMAPPER_VERSION,
            "commit": EMAPPER_COMMIT,
            "eggnog": EGGNOG_DB_VERSION,
            "data_release": EGGNOG_DATA_RELEASE,
            # T594: the search of every job is of the Fungi-only DIAMOND database at DIAMOND's default sensitivity; the launcher's opt-in
            # `eggnog_sensitive` box lays `TOOL_DEFAULTS["eggnog_mapper_sensitive"]` over the options (T593's search, same database)
            "sensitive": bool(eggnog_sensitive),
            "options": {**defaults("eggnog_mapper"), **(defaults("eggnog_mapper_sensitive") if eggnog_sensitive else {})},
            "database": {
                "scope": TOOL_DEFAULTS["eggnog_mapper"]["database_scope"],
                "taxid": TOOL_DEFAULTS["eggnog_mapper"]["database_taxid"],
                "file": EGGNOG_SEARCH_DB,
                "method": EGGNOG_FUNGI_METHOD,
                "note": EGGNOG_FUNGI_NOTE,
            },
        }
    if "kofamscan" in annotators:
        # KofamScan (T492, decision 58): the pinned release, its KOfam release and the options of every run (a constant of the
        # code, copied from the table: KofamScan's defaults written out).
        bgc_annotate["kofamscan"] = {
            "version": KOFAMSCAN_VERSION,
            "commit": KOFAMSCAN_COMMIT,
            "database_release": KOFAM_DATABASE_RELEASE,
            "options": defaults("kofamscan"),
        }
    if "dbcan" in annotators:
        # run_dbcan (T272): the pinned release, its database release and the options of every run (a constant of the code,
        # copied from the table: upstream's defaults written out, and FunSuite's agreement threshold for a CAZy family).
        bgc_annotate["dbcan"] = {
            "version": DBCAN_VERSION,
            "commit": DBCAN_COMMIT,
            "database_release": DBCAN_DATABASE_RELEASE,
            "options": defaults("dbcan"),
        }
    # CUPP (opt-in, T339): asked or not and, asked, the pinned release, its library and the options of every run (a constant
    # of the code, copied from the table: upstream's defaults written out).
    bgc_annotate["cupp"] = {
        "requested": "cupp" in annotators,
        **(
            {
                "version": CUPP_VERSION,
                "library_version": CUPP_LIBRARY_VERSION,
                "zenodo_record": CUPP_ZENODO_RECORD,
                "archive_sha256": CUPP_ARCHIVE[2],
                "options": defaults("cupp"),
            }
            if "cupp" in annotators
            else {}
        ),
    }
    # The structure search (opt-in, T287 split (b)): asked or not and, asked, its scope, the pinned Baktfold release and database, the label tables it reads and the numbers of its rule (a
    # constant of the code, copied from the table; the calibration record they were chosen on is resources/structure_search/label_calibration.json).
    bgc_annotate[structure_search_module.ANNOTATOR] = {
        "requested": structure_search_module.ANNOTATOR in annotators,
        **(
            {
                "scope": structure_search_scope,
                "version": BAKTFOLD_VERSION,
                "device": "cpu",
                "database_release": BAKTFOLD_DATABASE_VERSION,
                "label_tables": {"interpro": LABELS_INTERPRO_RELEASE, "pfam": LABELS_PFAM_RELEASE, "rule_version": LABELS_RULE_VERSION},
                "settings": defaults("structure_search"),
            }
            if structure_search_module.ANNOTATOR in annotators
            else {}
        ),
    }
    # HIT-EC (default-on, T471): asked or not and, asked, the pinned release, its checkpoint and the options of every run (a
    # constant of the code, copied from the table); the threshold is the `hitec_min_probability` entry of `thresholds` above.
    bgc_annotate["ec_predictor_hitec"] = {
        "requested": EcPredictorHitec.name in annotators,
        **(
            {
                "version": HITEC_VERSION,
                "commit": HITEC_COMMIT,
                "checkpoint_sha256": HITEC_CHECKPOINT[1],
                "options": defaults("hitec"),
            }
            if EcPredictorHitec.name in annotators
            else {}
        ),
    }
    # ConTP (default-on, T540): asked or not and, asked, the pinned release, its checkpoints and the options of every run (a constant of the
    # code, copied from the table); the cut-off is the `contp_max_distance` entry of `thresholds` above (a FunSuite rule, provisional).
    bgc_annotate["contp"] = {
        "requested": Contp.name in annotators,
        **(
            {
                "version": CONTP_VERSION,
                "commit": CONTP_COMMIT,
                "checkpoint_sha256": {task: CONTP_FILES[path][1] for task, path in CONTP_CHECKPOINT_FILES.items()},
                "options": defaults("contp"),
            }
            if Contp.name in annotators
            else {}
        ),
    }
    if "curated_match" in annotators:
        # The curated-match decision (T600, board decision 68): the rule's version (its numbers are a constant of the code, provisional until T607, and the report's own summary records them) and the
        # gene-role table's version; the curated tables it reads are the ones `funsuite setup --tools curated_bgc` installed (the run's own record names their sha256).
        bgc_annotate["curated_match"] = {
            "rule_version": defaults("curated_match")["rule_version"],
            "gene_roles_version": curated_gene_roles_version(),
            "constants": "TOOL_DEFAULTS['curated_match'] (src/funsuite_bgc_np/defaults.py); the numbers of the run are in metadata.annotator_summaries.curated_match.rule of the BGC Annotate report",
        }
    if "merops" in annotators:
        # MEROPS (T273): the release and the pinned library searched, and the DIAMOND options of every search (a constant of
        # the code, copied from the table: the card's --sensitive --evalue 1e-5 --max-target-seqs 5 --max-hsps 1).
        bgc_annotate["merops"] = {
            "release": MEROPS_RELEASE,
            "library": MEROPS_LIBRARY.name,
            "library_sha256": MEROPS_LIBRARY.sha256,
            "options": defaults("merops"),
        }
    if "tcdb" in annotators:
        # TCDB (T274): the date of the pinned snapshot (TCDB has no release), the pinned FASTA and the DIAMOND options of
        # every search (a constant of the code, copied from the table); the identity and coverage each TC level needs are
        # the `tcdb_*` entries of `thresholds` above.
        bgc_annotate["tcdb"] = {
            "snapshot_date": TCDB_SNAPSHOT_DATE,
            "fasta": TCDB_FASTA.url,
            "fasta_sha256": TCDB_FASTA.sha256,
            "options": defaults("tcdb"),
        }
    if "phibase" in annotators:
        # PHI-base (T679): the release searched, the host-track partitions the job's host context allows and the DIAMOND options of every search (a constant of the code,
        # copied from the table); the floors of the level hint are the `phibase` entry of `thresholds` above.
        bgc_annotate["phibase"] = {
            "release": PHIBASE_RELEASE,
            "release_tag": PHIBASE_RELEASE_TAG,
            "partitions": list(phibase_tracks_for(check_host_context(host_context))),
            "options": defaults("phibase"),
        }
    if "effector_predict" in annotators:
        # EffectorP (T682): the release and commit, WEKA's version, whether the job's host context lets it run (a gated job records the reason), the authors' stated
        # false-positive rates and the constants of every run (copied from the table).
        effectorp_gate = effectorp_gate_reason(check_host_context(host_context))
        bgc_annotate["effector_predict"] = {
            "version": EFFECTORP_VERSION,
            "commit": EFFECTORP_COMMIT,
            "weka": EFFECTORP_WEKA_VERSION,
            "runs": effectorp_gate is None,
            "host_gate_reason": effectorp_gate,
            "stated_false_positive_rates": dict(EFFECTORP_RATES),
            "options": defaults("effectorp"),
        }
    if "funvfpred" in annotators:
        # FunVFPred (T683): the code commit, whether the job's host context lets it run (a gated job records the reason), the level a row starts at (E5, not locally calibrated),
        # the forest that answers and the constants of every run (copied from the table).
        funvfpred_gate = funvfpred_gate_reason(check_host_context(host_context))
        bgc_annotate["funvfpred"] = {
            "version": FUNVFPRED_VERSION,
            "commit": FUNVFPRED_COMMIT,
            "runs": funvfpred_gate is None,
            "host_gate_reason": funvfpred_gate,
            "level_hint": "E5",
            "locally_calibrated": False,
            # the forest every run of this release answers with (T715): the retrained one, whose licence is the MIT of the files it is built from
            "model": {"kind": selected_model_kind(), "licence": MODEL_LICENCES[selected_model_kind()]},
            "options": defaults("funvfpred"),
        }
    if "p450" in annotators:
        # The P450 annotator (T278): the pinned MMseqs2 of its project groups and the housekeeping classes it reads (the
        # file's sha256 and the UniProt release of its references); its identities and coverages are the `p450_*`
        # entries of `thresholds` above.
        bgc_annotate["p450"] = {
            "mmseqs2": MMSEQS2_VERSION,
            "housekeeping": {"file": "resources/p450/housekeeping.yaml", "sha256": p450_housekeeping_sha256(), **p450_housekeeping_release()},
        }

    esm_mb = esm_working_set_limit() // 1_000_000
    return {
        "source": JOB_PARAMETERS_SOURCE,
        "basis": JOB_PARAMETERS_BASIS,
        "cpus": resolve_cpus(cpus),
        # Opt-in Gene Prediction (T553): asked or not and, asked, the request (strategy, how the host models are had, the size limit) and the Gene Prediction policy
        # version, all read from the table, never retyped. The rules of the gate and the locus tags are the report's own (`metadata.gate`).
        GENE_PREDICTION: gene_prediction.as_record() if gene_prediction is not None else not_requested_record(),
        BGC_MINING: bgc_mining,
        BGC_ANNOTATE: bgc_annotate,
        CHEMICAL_STRUCTURE: {
            "engine": CHEMICAL_STRUCTURE_ENGINE,
            # The genes of each BGC the step read (T443 part b): the core extent; BGC Annotate annotates the envelope.
            "gene_scope": CHEMICAL_STRUCTURE_GENE_SCOPE,
            "skipped": list(CHEMICAL_STRUCTURE_SKIPPED),
            "bgc_map": {"esm_working_set_mb": esm_mb},
            # The structure routing's two constants (T228, T235; no option anywhere, so the job runs these): copied from the
            # table, with every key it has, never retyped. The mapping's own digests are the Chemical Structure report's `routing`.
            "routing": defaults("structure_routing"),
            # PARAS (on by default, T243, T453): asked or not and, asked, which model, record and code answer (the constants of paras.py).
            "paras": {"requested": bool(paras), **(_paras_parameters() if paras else {})},
            # Which of an A domain's calls the structure uses (T453, decision 56): the order, the provisional PARAS floor and the
            # rule's version, copied from the table, never retyped; a constant of the code, so no option sets it.
            "substrate_selection": defaults("substrate_selection"),
        },
        CHEMICAL_CLASSIFICATION: {
            # BGC-MAC is opt-in and retired from the web (decision 55, T455): a web job never asks for it.
            "bgc_mac": {"requested": False},
            # Local run (T191): no setting to tune, so the record names what answers: the pinned
            # upstream code and the model files of the Zenodo record.
            "npclassifier": {
                "upstream_commit": NPCLASSIFIER_PINNED_SHA,
                "model_record": NPCLASSIFIER_MODEL_RECORD,
                "models": sorted(NPCLASSIFIER_MODELS),
            },
            "classyfire": _settings(ClassyFireConfig()),
            "chamois": {"requested": bool(chamois)},
        },
        BIOACTIVITY_PROPERTIES: {
            "deeppk": {"requested": bool(deeppk), **(_settings(DeepPKConfig()) if deeppk else {})},
        },
    }


def _paras_parameters() -> dict[str, Any]:
    """What a web job's PARAS call is made with (T243): the standard model, its method label and record, the top-k kept and
    what its number is; never retyped (:mod:`funsuite_bgc_np.paras`)."""
    return {
        "model": CHEMICAL_STRUCTURE_PARAS_MODEL,
        "tool": model_tool(CHEMICAL_STRUCTURE_PARAS_MODEL),
        "method": model_method(CHEMICAL_STRUCTURE_PARAS_MODEL),
        "upstream_version": PARAS_VERSION,
        "model_record": PARAS_MODEL_RECORD,
        "top_n": PARAS_DEFAULT_TOP_N,
        "score_kind": SCORE_KINDS[PARAS_MODELS[CHEMICAL_STRUCTURE_PARAS_MODEL][2]][0],
    }


def describe_job_parameters(parameters: Mapping[str, Any]) -> list[str]:
    """``parameters`` as log lines, one per tool or stage (``bgc_mining fbgm: pred_score_top_ratio=0.01 ...``), the steps
    keyed by their id (T252)."""
    lines = [f"cpus: {parameters.get('cpus')}"]
    for step in STEP_IDS:
        for name, values in (parameters.get(step) or {}).items():
            if isinstance(values, Mapping):
                lines.append(f"{step} {name}: " + ", ".join(f"{key}={json.dumps(value)}" for key, value in values.items()))
            else:
                lines.append(f"{step} {name}: {json.dumps(values)}")
    return lines


def _bigscape_card_text(meta: Mapping[str, Any]) -> str:
    """The BiG-SCAPE card's one line, from ``metadata.bigscape`` alone (T451).

    One genome (``gcf_reported`` false) has no gene cluster families: the line says how many BGCs share a BiG-SCAPE family with
    a MIBiG entry (their ``reference_family``) and that no ``gcf_id`` is reported. A cohort run, and a record written before
    T451 (no ``gcf_reported``), keep the GCF wording.
    """
    run = f"({meta.get('method', 'BiG-SCAPE')}, classify {meta.get('classify')})"
    placed = f"{meta.get('records_in_gcfs', 0)}/{meta.get('records_staged', 0)} candidate BGC(s)"
    if meta.get("gcf_reported") is False:
        refs = meta.get("bgcs_with_reference_family")
        with_refs = (
            f"{refs} BGC(s) share a family with a MIBiG {meta.get('mibig_version')} entry"
            if meta.get("mibig_version") and refs is not None
            else "no MIBiG references were compared"
        )
        return f"{placed} in a BiG-SCAPE family at cutoff {meta.get('cutoff')}; {with_refs}; one genome: no gcf_id {run}"
    return f"{placed} in {meta.get('gcf_count', 0)} GCF(s) at cutoff {meta.get('cutoff')} {run}"


def _recorded_tool_methods(data: Mapping[str, Any]) -> dict[str, list[str]]:
    """The ``method`` labels the dataset already carries, by tool (:func:`~funsuite_bgc_np.run_record.recorded_tool_methods`, which a CLI or Snakemake
    consolidation calls too, T448): copied, never composed; a tool whose evidence has no label (antiSMASH's) is absent."""
    return recorded_tool_methods(data.get("bgcs") or [], data.get("metadata"))


def record_job_parameters(consolidated_json: Path, data: dict[str, Any], parameters: Mapping[str, Any]) -> None:
    """Write ``parameters`` into ``data["metadata"]["parameters"]`` and ``data`` back to
    ``consolidated_json`` (atomically), with the ``tool_methods`` the dataset already records.

    ``data`` is the dataset BGC Mining just wrote, already read and checked by the caller; nothing else
    of it changes. Raises ``OSError`` when it cannot be written: a report that silently lacks the
    record is worse than a failed job.
    """
    metadata = data.setdefault("metadata", {})
    metadata[JOB_PARAMETERS_KEY] = {**parameters, "tool_methods": _recorded_tool_methods(data)}
    _write_json_atomic(consolidated_json, data)


def _report_paras_status(job_manager: JobManager, job_id: str, report: ChemicalStructureReport, report_json: Path) -> None:
    """The PARAS card (T243), from the report's ``metadata.paras``: present only when the job asked for PARAS, so a report
    without it leaves the card as the job set it (``bypassed``, not requested). Every figure is the report's own."""
    meta = report.metadata.get("paras")
    if not isinstance(meta, dict):
        return
    not_joined = int(meta.get("domains_not_joined") or 0)
    snippet = (
        f"{meta.get('tool')} ({meta.get('model')}, {meta.get('score_kind')}): {int(meta.get('calls_recorded') or 0)} A-domain "
        f"record(s) carry its call; {int(meta.get('proteins_asked') or 0)} protein(s) asked in "
        f"{int(meta.get('driver_runs') or 0)} driver run(s), {int(meta.get('domains_found') or 0)} A domain(s) found"
    )
    if not_joined:
        snippet += f"; {not_joined} could not be joined (metadata.chemical_structure_warnings, stage paras)"
    job_manager.update_tool_status(job_id, CHEMICAL_STRUCTURE_PARAS_CARD, "completed", snippet, str(report_json))


def _report_chemical_structure_status(
    job_manager: JobManager,
    job_id: str,
    report: ChemicalStructureReport,
    report_json: Path,
    specificity_tsv: Path,
    svg_dir: Path,
    routes_tsv: Path | None = None,
) -> None:
    """The five Chemical Structure tool cards, from the report ``funsuite chemical-structure`` wrote (T87): every
    figure is counted in ``report``, none is assumed.

    The first card (id ``tractability``, named for the structure routing since T235) says the routes in plain words, the
    ones the interface uses (decision D3: ``Assembled``, ``Partial``, ``Homology analog``, ``Class only``, ``Needs review``,
    ``Skipped``), and how many records carry a structure; its artifact is ``routes_tsv`` when the run wrote it, else the report.
    """
    preds = report.predictions
    with_structure = sum(1 for p in preds if p.predicted_structure_smiles)
    job_manager.update_tool_status(
        job_id,
        "tractability",
        "completed",
        f"{report.total_bgcs} BGC(s) routed: {route_count_words(report.route_counts, report.total_bgcs, zeros=False)}; "
        f"{with_structure} of {len(preds)} carry a structure",
        str(routes_tsv) if routes_tsv is not None and routes_tsv.is_file() else str(report_json),
    )

    a_domains = [d for p in preds for d in p.a_domains if d.domain_type == "A"]
    matched = [d for d in a_domains if d.tool == STACHELHAUS_NN_TOOL]
    called = sum(1 for d in matched if d.predicted_substrate)
    if matched:
        job_manager.update_tool_status(
            job_id,
            "stachelhaus_nn",
            "completed",
            f"{called} of the {len(matched)} A domain(s) antiSMASH left unassigned called from the "
            f"reference table ({len(a_domains)} A domain(s) kept in the report)",
            str(specificity_tsv) if specificity_tsv.is_file() else str(report_json),
        )
    else:
        job_manager.update_tool_status(
            job_id,
            "stachelhaus_nn",
            "bypassed",
            f"No A domain left for the matcher ({len(a_domains)} A domain(s) kept in the report, "
            "all called by antiSMASH)"
            if a_domains
            else "No A domain kept in the report",
        )

    # The recorded failures (T115): how many of each stage, from the report's own count.
    by_stage = {str(k): int(v) for k, v in (report.metadata.get("chemical_structure_warnings_by_stage") or {}).items()}
    ripp_problems = {k: v for k, v in by_stage.items() if k.startswith("ripp-")}
    other_problems = {k: v for k, v in by_stage.items() if k not in ripp_problems}

    def _problems(counts: dict[str, int]) -> str:
        if not counts:
            return ""
        listed = ", ".join(f"{stage} {n}" for stage, n in sorted(counts.items()))
        return f"; {sum(counts.values())} warning(s) in metadata.chemical_structure_warnings ({listed})"

    hunted = sum(1 for p in preds if p.metadata.get("engine") == RIPP_ENGINE)
    proposed = sum(1 for p in preds if p.raichu_details.get("source_mode") == "fungal_ripp_hunter")
    if hunted:
        job_manager.update_tool_status(
            job_id,
            "ripp",
            "completed",
            f"{proposed} of {hunted} RiPP BGC(s) searched gave a core peptide hypothesis" + _problems(ripp_problems),
            str(report_json),
        )
    else:
        # T355: a RiPP BGC the route sent to the hunter without a region GenBank has a `ripp-hunter` warning; counted here too.
        job_manager.update_tool_status(
            job_id,
            "ripp",
            "bypassed",
            "No RiPP BGC with a region GenBank file reached the hunter" + _problems(ripp_problems),
        )

    _report_paras_status(job_manager, job_id, report, report_json)

    drawn = sum(1 for p in preds if p.predicted_structure_smiles)
    svgs = sum(1 for p in preds if p.raichu_product_svg)
    meta = report.metadata
    partial = int(meta.get("raichu_structures_partial") or 0)
    failed = int(meta.get("raichu_structures_failed") or 0)
    # RAIChU runs for the BGCs the route sends to assembly only (T233); a report with no routes (written before them) counts the
    # BGCs its alias `tractability_tier` kept.
    assembled = report.route_counts.get("A_ASSEMBLE", 0) if report.route_counts else report.tier_a_eligible_count
    job_manager.update_tool_status(
        job_id,
        "raichu",
        # RAIChU failed on every BGC it was given: nothing was drawn, and the reasons are recorded
        "failed" if failed and not drawn else "completed",
        f"{drawn} SMILES and {svgs} product SVG(s) for {assembled} "
        + ("Assembled BGC(s)" if report.route_counts else "BGC(s) (no route recorded)")
        + (f"; RAIChU failed on {failed} BGC(s)" if failed else "")
        + (
            f"; {partial} partial (a wildcard atom for an unassigned module: flagged, not scored)"
            if partial
            else ""
        )
        + _problems(other_problems),
        # The diagrams when any were drawn, else the report that holds the (partial) structures.
        str(svg_dir) if svgs and svg_dir.is_dir() else str(report_json),
    )

    scored = int(meta.get("bgc_map_scored") or 0)
    warnings = len(meta.get("bgc_map_warnings") or [])
    withheld = int(meta.get("bgc_map_withheld") or 0)
    whole = drawn - withheld
    held = f", {withheld} partial structure(s) withheld (wildcard atom)" if withheld else ""
    if meta.get("bgc_map_skipped") or not drawn:
        job_manager.update_tool_status(
            job_id,
            "bgcmap",
            "bypassed",
            "BGC-MAP skipped" if meta.get("bgc_map_skipped") else "No RAIChU SMILES to score",
        )
    elif whole <= 0:
        job_manager.update_tool_status(
            job_id,
            "bgcmap",
            "bypassed",
            f"No whole structure to score: {withheld} partial structure(s) withheld (wildcard atom)",
        )
    elif scored == 0 and warnings:
        job_manager.update_tool_status(
            job_id,
            "bgcmap",
            "failed",
            f"No structure scored: {warnings} warning(s) in metadata.bgc_map_warnings{held}",
        )
    else:
        job_manager.update_tool_status(
            job_id,
            "bgcmap",
            "completed",
            f"{scored} of {whole} structure(s) scored"
            + (f", {warnings} warning(s) in metadata.bgc_map_warnings" if warnings else "")
            + held,
            str(report_json),
        )


def bgc_annotate_card(report: BgcAnnotateReport) -> str:
    """The line of BGC Annotate's card (T266), from its report and nothing else: which annotators ran and on how many
    proteins they found a row (per tool for an annotator that runs several, T275, with the tools that did not run in
    this sample and the whole reason the report records for each, T432), or that none ran (and why, when none is built), the scope the report records and what
    reconciliation decided (T279: genes per level and role, flags, conflicts; or why it did not)."""
    evidence_runs = [run for run in report.tool_runs if run.annotator != RECONCILE_ANNOTATOR]
    reconciliation = next((run for run in report.tool_runs if run.annotator == RECONCILE_ANNOTATOR), None)
    done = [run for run in evidence_runs if run.status == "done"]
    failed: dict[str, str] = {}
    for run in evidence_runs:
        if run.status == "failed":
            failed.setdefault(run.annotator, run.reason or "failed")
    per_annotator: dict[str, list[Any]] = {}
    for run in evidence_runs:
        per_annotator.setdefault(run.annotator, []).append(run)
    if done:
        annotators_done = list(dict.fromkeys(run.annotator for run in done))
        parts = []
        for name in annotators_done:
            runs = per_annotator[name]
            if len(runs) == 1:
                run = runs[0]
                parts.append(f"{name}: {run.keys_with_rows or 0} of {run.keys_searched or 0} protein(s) with a row")
                continue
            tools = [
                f"{run.tool} {run.keys_with_rows or 0} of {run.keys_searched or 0}"
                if run.status == "done"
                else f"{run.tool} not run ({run.reason or 'the report gives no reason'})"
                for run in runs
            ]
            parts.append(f"{name}: " + ", ".join(tools) + " protein(s) with a row")
        line = f"{len(annotators_done)} annotator(s) ran ({'; '.join(parts)})"
    elif not ANNOTATORS:
        line = f"No annotator ran: none is built; the report says so (status {report.status})"
    else:
        line = f"No annotator ran (status {report.status})"
    if failed:
        line += f"; {len(failed)} failed (" + "; ".join(f"{name}: {reason}" for name, reason in failed.items()) + ")"
    scope = report.metadata.get("scope")
    if isinstance(scope, dict):
        line += (
            f". Scope: {scope.get('bgcs', 0)} BGC(s), {scope.get('genes', 0)} gene(s), "
            f"{scope.get('distinct_sequence_keys', 0)} distinct protein(s)"
        )
    if reconciliation is not None and reconciliation.status == "done":
        line += ". " + reconciliation_line(report).rstrip(".")
    elif reconciliation is not None:
        line += f"; reconciliation failed, no gene or BGC summary ({reconciliation.reason})"
    else:
        line += "; no gene or BGC summary (reconciliation did not run)"
    return line


#: The exit status of ``funsuite bgc-annotate`` when it wrote its report and an annotator failed (or its exports did): the report is
#: degraded, and a web job's steps after it still run on it (T763), the job saying so. The command keeps it (T452's exit codes), and the
#: Snakemake rule still fails on it, so a later ``snakemake`` runs BGC Annotate again (``docs/pipeline_five_steps.md`` §5.1); the web job
#: reads it with the report, never alone: an uncaught exception exits 1 too.
BGC_ANNOTATE_DEGRADED_EXIT = 1


class _AnnotateBranch:
    """BGC Annotate in a web job (T266, decision 30): ``funsuite bgc-annotate`` as a subprocess of this server's interpreter,
    in a thread of its own, at the same time as Chemical Structure and the steps after it.

    :meth:`run` never raises. When it ends, ``error`` is why the step failed (``None`` when it did not), ``stopped`` says
    the job's switch stopped it (the other branch failed, or the job was cancelled: T305), and ``report`` is the report it
    wrote. A failure here throws the job's :class:`~funsuite_bgc_np.reporting.ProcessStop`, which terminates the Chemical
    Structure subprocess at once; the steps that run in this server's process (Chemical Classification, Bioactivity &
    Properties) cannot be stopped midway and end first. The worker fails the job once both branches have ended
    (``docs/pipeline_five_steps.md`` §5).
    """

    def __init__(
        self,
        job_manager: JobManager,
        job_id: str,
        reporter: JobPipelineReporter,
        *,
        consolidated_json: Path,
        sample_out_dir: Path,
        cpus: int | None,
        stop: ProcessStop,
        annotators: Sequence[str] = (),
        eggnog_sensitive: bool = False,
        deeptmhmm2: bool = True,
        host_context: str = DEFAULT_HOST_CONTEXT,
        structure_search_scope: str = structure_search_module.DEFAULT_SCOPE,
    ) -> None:
        self.annotators = tuple(annotators)
        self.structure_search_scope = structure_search_scope
        self.eggnog_sensitive = eggnog_sensitive
        self.deeptmhmm2 = deeptmhmm2
        self.host_context = host_context
        self.job_manager = job_manager
        self.job_id = job_id
        self.reporter = reporter
        self.consolidated_json = consolidated_json
        self.sample_out_dir = sample_out_dir
        self.cpus = cpus
        self.stop = stop
        self.output = write_path(sample_out_dir, BGC_ANNOTATE_JSON)
        self.error: str | None = None
        self.stopped = False
        self.report: BgcAnnotateReport | None = None

    def run(self) -> None:
        title = step_title(BGC_ANNOTATE)
        try:
            self._run()
        except CommandStopped as exc:
            # The other branch failed: this one leaves its card running, and the job's failure turns it `failed`. A cancel
            # (T305): its card says so, and the job stays cancelled.
            self.stopped = True
            if exc.reason == CANCELLED_REASON:
                self.job_manager.update_tool_status(self.job_id, BGC_ANNOTATE_CARD, "stopped", CANCELLED_SNIPPET)
            self.job_manager.append_log(self.job_id, f"{title} was stopped: {exc.reason}.")
        except Exception as exc:  # anything the step raised fails the job, once the other branch has ended
            self.error = f"{title} failed: {exc}"
            logger.warning("Pipeline job %s: %s", self.job_id, self.error)
            self.job_manager.update_tool_status(
                self.job_id, BGC_ANNOTATE_CARD, "failed", f"funsuite bgc-annotate failed; see the {title} log"
            )
            self.job_manager.append_log(self.job_id, f"ERROR: {self.error}")
            if self.stop.stop(f"{title} failed"):
                self.job_manager.append_log(
                    self.job_id,
                    f"The job fails: {step_title(CHEMICAL_STRUCTURE)}'s process is stopped now; a step that runs in this "
                    "server's process ends first.",
                )

    def _run(self) -> None:
        title = step_title(BGC_ANNOTATE)
        python = bgc_annotate_python()
        stale = _file_signature(self.output)
        label = f"{title} (funsuite bgc-annotate)"
        log = self.reporter.start_tool(BGC_ANNOTATE, 1, 1, label)
        self.job_manager.append_log(self.job_id, f"{title} runs with {python} (log: {log})")
        try:
            self.reporter.stream_command(
                bgc_annotate_command(
                    python,
                    self.consolidated_json,
                    self.sample_out_dir,
                    log.parent,
                    self.cpus,
                    self.annotators,
                    self.eggnog_sensitive,
                    self.deeptmhmm2,
                    self.host_context,
                    self.structure_search_scope,
                ),
                log_file=log,
                limit=TimeLimit.start(BGC_ANNOTATE, tool=f"{label} with {python}"),
                env=_bgc_annotate_env(self.cpus),
                prefix=f"[{title}] ",
                stop=self.stop,
            )
        except ToolTimeoutError as exc:
            raise RuntimeError(f"{exc} (log: {log})") from exc
        except subprocess.CalledProcessError as exc:
            exited = f"{label} with {python} exited with {exc.returncode} (log: {log}):\n{(exc.output or '').strip()}"
            if exc.returncode != BGC_ANNOTATE_DEGRADED_EXIT:
                raise RuntimeError(exited) from exc
            degraded_exit: subprocess.CalledProcessError | None = exc
        else:
            degraded_exit = exited = None
        if _file_signature(self.output) in (None, stale):
            raise RuntimeError(exited or f"{label} with {python} did not write {self.output} for this job.")
        try:
            report = BgcAnnotateReport.model_validate_json(self.output.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:  # ValueError: pydantic's ValidationError and UnicodeDecodeError
            if exited:
                raise RuntimeError(f"{exited}\n(and its report cannot be read: {self.output}: {exc})") from degraded_exit
            raise RuntimeError(f"{label} wrote a report that cannot be read as a BGC Annotate report: {self.output}: {exc}") from exc
        if degraded_exit is not None:
            # T763: exit 1 with a report of this job whose level is degraded is a degraded step, not a failed job: the join and the steps
            # after it run on the report (they read only its curated match, through the join), and the job says so. Any other level stops it.
            level = report.step_status.level if report.step_status is not None else None
            if level != "degraded":
                raise RuntimeError(f"{exited}\n(its report records the level {level or 'not recorded'}, so the steps after it do not run)")
            failed = sorted({run.annotator for run in report.tool_runs if run.status == "failed"})
            self.job_manager.add_warning(
                self.job_id,
                f"{title} finished degraded (exit {BGC_ANNOTATE_DEGRADED_EXIT}): "
                + (f"{len(failed)} annotator(s) failed ({', '.join(failed)})" if failed else "its exports failed")
                + "; the steps after it run on its report, without what those annotators would have added (the reasons are on its card and "
                "in its log; their chunks that succeeded are cached, so `funsuite bgc-annotate` again searches only the others).",
            )
        self.report = report
        self.job_manager.append_log(
            self.job_id, f"Completed Tool: {label} ({step_position(BGC_ANNOTATE)}) -> {self.output.name} (status {report.status})"
        )
        self.job_manager.update_tool_status(self.job_id, BGC_ANNOTATE_CARD, "completed", bgc_annotate_card(report), str(self.output))
        self.reporter.complete_step(BGC_ANNOTATE, report.step_status)


class _OtherBranchFailed(RuntimeError):
    """Raised in the Chemical Structure branch at the end of a step when BGC Annotate failed meanwhile (T266)."""


def _preflight(
    job_manager: JobManager,
    job_id: str,
    reporter: PipelineReporter,
    step: str,
    tools: list[str],
    python: Path | None = None,
    hint: str | None = None,
    deeptmhmm2: bool = True,
) -> None:
    """Verify every tool a step will call before it starts; a failure fails the job. ``deeptmhmm2`` false (T655) verifies InterProScan for the
    run that leaves DeepTMHMM2 out: its data, image and engine-memory floor are not demanded.

    ``python``: the interpreter the step runs with when it runs in another environment (Chemical Structure
    in ``funsuite-raichu``, T87); its tools are then checked with that interpreter, and a
    failure ends with ``hint``. No downloads happen here: a tool that is not ready raises
    ``RuntimeError`` with the ``funsuite setup`` instruction, which the worker records via
    ``fail_job``.
    """
    job_manager.append_log(
        job_id,
        f"Pre-flight verification ({step_position(step)}): {', '.join(tools) if tools else 'no external tools'}"
        + (f" (with {python})" if python is not None else ""),
    )
    if python is not None:
        ensure_tools_ready_with(python, tools, hint=hint)
        return
    for tool in tools:
        ensure_tool_ready(tool, reporter=reporter, auto_download=False, **({"deeptmhmm2": False} if not deeptmhmm2 and tool == INTERPROSCAN_TOOL else {}))


def launcher_tool_availability() -> dict[str, Any]:
    """What the launcher can offer for the tools whose inputs or modes it collects (T70, T71).

    The same checks as a job's pre-flight: CASSIS is ``check_tool_health("cassis")``; BGC Annotate's InterProScan
    run of the BGC proteins (decision 41, T316) is ``check_tool_health("interproscan")`` and ``check_tool_health(
    "smips")``: the install with every member, the images in the container engine ``funsuite setup`` used (which must
    answer), Nextflow and ``smips.pl`` (``bgc_annotate``: a job stops at its pre-flight without them); icsBGC for both
    of its modes, every anchor delimited by ``cassis.pl`` (``check_tool_health("icsbgc")``, which
    needs the CASSIS stack) and the anchor scan alone (``verify_icsbgc_dependencies(skip_cassis=
    True)``: the PF05141 assets and packages). Deep-PK (T95) is ``check_tool_health("deeppk")``:
    the offline settings, cache directory and rdkit check, which never contacts the service (the
    launcher's box only says whether a job that asks for it would pass its pre-flight). CHAMOIS
    (T101) is ``check_tool_health("chamois")``: the ``chamois`` binary, its packages and its bundled
    model, all local (the box says whether a job that asks for it would pass its pre-flight). PARAS (T243) is
    ``check_tool_health("paras")``: its helper environment, programs, packages and the five pinned model files (no model
    is loaded). CUPP (T394, BGC Annotate's opt-in ``cupp`` annotator) is ``check_tool_health("cupp")``: the installation
    (every pinned file at its pinned size) and this platform's binary, which must answer ``cupp --version`` with the pinned
    number (the one thing it runs). Nothing is installed; the launcher never takes a tool location from the client.
    """
    cassis = check_tool_health("cassis")
    interproscan = check_tool_health(INTERPROSCAN_TOOL)
    # the same run with DeepTMHMM2 left out (T655): what a job whose DeepTMHMM2 box is unticked would meet (no image, data or 8 GB engine floor of it)
    interproscan_without_deeptmhmm2 = check_tool_health(INTERPROSCAN_TOOL, deeptmhmm2=False)
    smips = check_tool_health("smips")
    icsbgc = check_tool_health("icsbgc")
    scan_problems = verify_icsbgc_dependencies(skip_cassis=True)
    deeppk = check_tool_health("deeppk")
    chamois = check_tool_health("chamois")
    paras = check_tool_health("paras")
    cupp = check_tool_health("cupp")
    # BGC Annotate's opt-in structure search (T287 split (b)): Baktfold (the 52 database files and ProstT5 at their pinned sizes, its helper environment) and the label tables built from its database
    baktfold = check_tool_health("baktfold")
    baktfold_labels = check_tool_health("baktfold_labels")
    hitec = check_tool_health("hitec")
    contp = check_tool_health("contp")
    # every setup tool a Gene Prediction strategy needs (T559: `combined` lists the predictors, MetaEuk, miniprot and TSEBRA, `combined_evm` EVidenceModeler) and minimap2
    gene_prediction_tool_names = list(dict.fromkeys([*(tool for tools in STRATEGY_TOOLS.values() for tool in tools), "minimap2"]))
    gene_prediction_tools = {tool: check_tool_health(tool) for tool in gene_prediction_tool_names}
    return {
        "cassis": {"ready": bool(cassis["ready"]), "errors": list(cassis["errors"])},
        # BGC Annotate's InterProScan and SMIPS (decision 41): every job runs them on the BGC proteins.
        "bgc_annotate": {
            "ready": bool(interproscan["ready"]) and bool(smips["ready"]),
            "errors": list(dict.fromkeys([*interproscan["errors"], *smips["errors"]])),
        },
        "bgc_annotate_without_deeptmhmm2": {
            "ready": bool(interproscan_without_deeptmhmm2["ready"]) and bool(smips["ready"]),
            "errors": list(dict.fromkeys([*interproscan_without_deeptmhmm2["errors"], *smips["errors"]])),
        },
        "icsbgc": {
            "delimit_ready": bool(icsbgc["ready"]),
            "delimit_errors": list(icsbgc["errors"]),
            "anchor_scan_ready": not scan_problems,
            "anchor_scan_errors": scan_problems,
        },
        "deeppk": {"ready": bool(deeppk["ready"]), "errors": list(deeppk["errors"])},
        "chamois": {"ready": bool(chamois["ready"]), "errors": list(chamois["errors"])},
        "paras": {"ready": bool(paras["ready"]), "errors": list(paras["errors"])},
        "cupp": {"ready": bool(cupp["ready"]), "errors": list(cupp["errors"])},
        "structure_search": {
            "ready": bool(baktfold["ready"]) and bool(baktfold_labels["ready"]),
            "errors": list(dict.fromkeys([*baktfold["errors"], *baktfold_labels["errors"]])),
        },
        "hitec": {"ready": bool(hitec["ready"]), "errors": list(hitec["errors"])},
        "contp": {"ready": bool(contp["ready"]), "errors": list(contp["errors"])},
        # Opt-in Gene Prediction (T553): the pre-flight of the predictors that can run now (each strategy that can run is one of them) and of minimap2, which the
        # host-genome models need (a mode other than "none" asks for it). Nothing is installed or fetched: the launcher says what a job that asks would meet.
        "gene_prediction": {
            tool: {"ready": bool(health["ready"]), "errors": list(health["errors"])} for tool, health in gene_prediction_tools.items()
        },
    }


#: How long ``GET /api/tools/availability`` reuses one run of the checks (T140). They are the job
#: pre-flight's own, include a Docker/Nextflow probe, and took 1.9-3.7 s on a fully installed server,
#: and the launcher now asks for them every time the Home page opens. 30 s is long enough to answer
#: repeated visits and concurrent tabs from one run and short enough that a tool fixed meanwhile shows up
#: on the next visit; nothing is cached past a ``funsuite setup`` because the server is restarted after
#: one anyway (its stored variables only reach a fresh process).
AVAILABILITY_MAX_AGE_SECONDS = 30.0

_availability_lock = threading.Lock()
_availability_cache: tuple[float, dict[str, Any]] | None = None


def cached_launcher_tool_availability() -> dict[str, Any]:
    """``launcher_tool_availability()``, run again only when its last answer is older than 30 s.

    The answer is exactly what ``launcher_tool_availability`` returns. The lock makes concurrent
    requests share one run instead of starting one each; a run that raises is not cached.
    """
    global _availability_cache
    with _availability_lock:
        cached = _availability_cache
        if cached is not None and time.monotonic() - cached[0] < AVAILABILITY_MAX_AGE_SECONDS:
            return cached[1]
        report = launcher_tool_availability()
        _availability_cache = (time.monotonic(), report)
        return report


def _loci(count: int) -> str:
    return f"{count} ICS locus" if count == 1 else f"{count} ICS loci"


def icsbgc_card_status(icsbgc_dir: Path) -> tuple[str, str, str]:
    """``(status, snippet, artifact)`` of the icsBGC card, from what ``run_icsbgc`` wrote (T71).

    The loci of ``<sample>_ics_summary.json`` are counted per ``boundary_method``: delimited by
    ``cassis.pl`` (``upstream:cassis@<commit>``), by antiSMASH's own CASSIS for an anchor that is an
    antiSMASH core gene (``upstream:antismash-cassis@<version>``, T260: ``cassis.pl`` was not run on it)
    or the anchor gene alone (``not_computed``), and the run manifest says whether the job asked for
    the anchor scan only. Nothing is assumed: a missing or unreadable summary fails the card.
    """
    manifest = load_icsbgc_manifest(icsbgc_dir) or {}
    named = manifest.get("summary_json")
    candidates = (
        [icsbgc_dir / Path(named).name]
        if isinstance(named, str) and named
        else sorted(icsbgc_dir.glob("*_ics_summary.json"))
    )
    summary = next((path for path in candidates if path.is_file()), None)
    if summary is None:
        return "failed", f"icsBGC wrote no <sample>_ics_summary.json in {icsbgc_dir}", ""
    try:
        rows = json.loads(summary.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rows = None
    if not isinstance(rows, list):
        return "failed", f"Unreadable icsBGC summary {summary.name}", str(summary)
    methods = [str(row.get("boundary_method") or "") for row in rows if isinstance(row, dict)]
    by_antismash = sum(method.startswith(ANTISMASH_CASSIS_METHOD_PREFIX) for method in methods)
    delimited = sum(method.startswith("upstream:") for method in methods) - by_antismash
    not_computed = sum(method == BOUNDARY_NOT_COMPUTED for method in methods)
    unrecorded = len(methods) - delimited - by_antismash - not_computed
    parts = []
    if delimited:
        parts.append(f"{delimited} delimited by cassis.pl")
    if by_antismash:
        parts.append(f"{by_antismash} delimited by antiSMASH's CASSIS (cassis.pl not run on an antiSMASH core gene)")
    if not_computed:
        parts.append(f"{not_computed} anchor gene only, boundaries not computed (boundary_method={BOUNDARY_NOT_COMPUTED})")
    if unrecorded:
        parts.append(f"{unrecorded} with no recorded boundary_method")
    prefix = "Anchor scan only (cassis.pl not run): " if (manifest.get("options") or {}).get("skip_cassis") else ""
    snippet = f"{prefix}{_loci(len(methods))}: {', '.join(parts)}" if methods else f"{prefix}no PF05141 anchor gene, 0 ICS loci"
    return "completed", snippet, str(summary)


def _check_cassis_anchor_source(anchors: list[str] | None) -> None:
    """Pre-flight of CASSIS's anchor genes: cassis.pl runs once per anchor and has no
    genome-wide mode, so a job without anchors fails here, before any tool runs. SMIPS lists no
    anchor in BGC Mining any more (decision 41, T316): the IDs are the user's."""
    if not anchors:
        raise RuntimeError(
            "CASSIS needs anchor genes: give their IDs (locus tags of the genome annotation). "
            "cassis.pl has no genome-wide mode."
        )
    if anchors:
        try:
            resolve_anchors(anchors)
        except ValueError as exc:
            raise RuntimeError(str(exc)) from exc


def _mark_cards_that_will_not_run(
    job_manager: JobManager,
    job_id: str,
    *,
    mining_tools: list[str],
    skip_mibig_blast: bool,
    skip_bigscape: bool,
    skip_corefinder: bool,
    chamois: bool,
    deeppk: bool,
    paras: bool = True,
    gene_prediction: GenePredictionRequest | None = None,
) -> None:
    """Turn the card of every tool this job will not run to ``bypassed``, before BGC Mining starts (T122).

    The job's options already say which mining tools were not selected, whether the MIBiG search,
    BiG-SCAPE and CoreFinder are skipped and whether the opt-in tools (CHAMOIS, Deep-PK) were asked
    for. Left ``pending`` until their stage ended, those cards read as tools waiting their turn for
    hours.
    """
    if gene_prediction is None:
        job_manager.update_tool_status(job_id, GENE_PREDICTION_CARD, "bypassed", GENE_PREDICTION_NOT_REQUESTED)
        job_manager.update_tool_status(job_id, HOST_MODELS_CARD, "bypassed", HOST_MODELS_NOT_RUN_WITHOUT_STEP)
    elif not gene_prediction.uses_host_models:
        job_manager.update_tool_status(job_id, HOST_MODELS_CARD, "bypassed", HOST_MODELS_NOT_REQUESTED)
    for tool in MINING_CARDS:
        if tool not in mining_tools:
            job_manager.update_tool_status(job_id, tool, "bypassed", f"{tool} not selected")
    if skip_mibig_blast:
        job_manager.update_tool_status(job_id, "mibig_blast", "bypassed", MIBIG_SEARCH_SKIPPED)
    if skip_bigscape:
        job_manager.update_tool_status(
            job_id, "bigscape", "bypassed", BIGSCAPE_SKIPPED_WITH_STEP_0 if gene_prediction is not None else BIGSCAPE_SKIPPED
        )
    if skip_corefinder:
        job_manager.update_tool_status(job_id, "corefinder", "bypassed", "CoreFinder skipped (optional tool)")
    if not chamois:
        job_manager.update_tool_status(job_id, "chamois", "bypassed", CHAMOIS_NOT_REQUESTED)
    if not deeppk:
        job_manager.update_tool_status(job_id, "deeppk", "bypassed", DEEPPK_NOT_REQUESTED)
    if not paras:
        job_manager.update_tool_status(job_id, CHEMICAL_STRUCTURE_PARAS_CARD, "bypassed", PARAS_NOT_REQUESTED)


def _close_mibig_search_card(
    job_manager: JobManager,
    job_id: str,
    *,
    skip_mibig_blast: bool,
    sample_dir: Path,
    candidates: Any,
) -> None:
    """Word the MIBiG search's card once the consolidation ended (T168).

    Its stage turned the card ``running`` and ``completed`` itself when it ran: the card then only
    names the summary table the search wrote. A search that was skipped is ``bypassed``. A
    consolidation with no candidate BGC (``metadata.total_raw_predictions`` of the dataset is the
    number it found) plans no search, and a card its stage never started says why instead of waiting
    for ever as ``pending``.
    """
    if skip_mibig_blast:
        job_manager.update_tool_status(job_id, "mibig_blast", "bypassed", MIBIG_SEARCH_SKIPPED)
        return
    job = job_manager.get_job(job_id)
    card = job.tools.get("mibig_blast") if job else None
    if card is None:
        return
    if card.status == "completed":
        summary, _json = mibig_summary_paths(write_path(sample_dir, "consolidated"), extract_sample_name(sample_dir))
        if summary.is_file():
            job_manager.update_tool_status(job_id, "mibig_blast", "completed", artifact=str(summary))
    elif card.status == "pending":
        reason = (
            "no candidate BGC to search" if candidates == 0 else f"its stage did not start; see the {step_title(BGC_MINING)} log"
        )
        job_manager.update_tool_status(job_id, "mibig_blast", "bypassed", f"{MIBIG_SEARCH_SKIPPED}: {reason}")


def _file_signature(path: Path) -> tuple[int, int, int] | None:
    """``(inode, size, mtime_ns)`` of ``path``, or ``None`` when it does not exist."""
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    return (st.st_ino, st.st_size, st.st_mtime_ns)


def _branch_ends_after(job_manager: JobManager, job_id: str, stop: ProcessStop, step: str) -> bool:
    """At the end of ``step`` of the Chemical Structure branch (T266): raise :class:`_OtherBranchFailed` when BGC Annotate
    failed meanwhile (its failure is the job's), ``True`` when the job was cancelled (said in the log: a step that runs in
    this server's process finishes first; the cancel threw the switch too, T305, and that is no failure), else ``False``."""
    reason = stop.reason
    if reason is not None and reason != CANCELLED_REASON:
        raise _OtherBranchFailed(f"{step_heading(step)} ended after {reason}")
    job = job_manager.get_job(job_id)
    if job and job.cancel_requested:
        job_manager.append_log(job_id, f"Pipeline aborted after {step_heading(step)}.")
        return True
    return False


def _gene_prediction_env(cpus: int | None = None) -> dict[str, str]:
    """Environment of the Gene Prediction subprocess: this one (the root environment, ``PYTHONPATH`` included), unbuffered so each line reaches the job log
    when it is printed, with the OpenMP/BLAS pools following the job's ``cpus``. Each predictor reaches its tool through its own ``FUNSUITE_<TOOL>_ENV``."""
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    return thread_environment(cpus, base=env)


def gene_prediction_card_words(report: GenePredictionReport) -> tuple[str, str]:
    """``(status, snippet)`` of the Gene Prediction runner's card from the report the step wrote: the words of the report, never a guess. ``failed`` for a step
    whose recorded level is ``failed``, else ``completed`` with the gene count, the strategy and the gate's rejections."""
    rejected = len(report.rejected)
    kept = len(report.genes)
    if report.step_status is not None and report.step_status.level == "failed":
        return "failed", f"Gene Prediction failed: {report.step_status.summary}"
    text = f"{kept} intact gene model(s) kept by the {report.strategy} strategy; {rejected} candidate(s) rejected by the intact-model gate"
    if not report.genes:
        text += " (no gene predicted)"
    if report.step_status is not None and report.step_status.level == "degraded":
        text += f". Degraded: {report.step_status.summary}"
    return "completed", text


def host_models_card_words(report: GenePredictionReport) -> tuple[str, str]:
    """``(status, snippet)`` of the host-genome models card from the report's ``host_models`` record: ``completed`` when the models were used,
    ``bypassed`` when the run asked for none, else ``failed`` with the reason the record states (an unreachable network, an annotation-less
    assembly, a sequence that did not place) - the step is degraded then, and the card says why."""
    record = report.host_models
    if record is None or record.status == "not_requested":
        return "bypassed", HOST_MODELS_NOT_REQUESTED
    if record.status == "used":
        where = f"{record.assembly_accession} ({record.annotation_source})" if record.assembly_accession else "the host genome"
        return "completed", f"{where}: {record.models_lifted} model(s) lifted, {record.models_intact} intact" + (" (offline: read from the server's NCBI cache)" if record.offline else "")
    reason = record.reason or "the record gives no reason"
    return "failed", f"No host-genome models ({record.status}): {reason}"


def _run_gene_prediction(
    job_manager: JobManager,
    job_id: str,
    reporter: JobPipelineReporter,
    *,
    input_dir: Path,
    sample_out_dir: Path,
    sample_name: str,
    request: GenePredictionRequest,
    cpus: int | None,
    stop: ProcessStop,
) -> GenePredictionReport | None:
    """Gene Prediction of a web job (T553): ``funsuite gene-prediction`` as a subprocess of this server's interpreter under the job's stop switch, on the
    staged genome, writing ``<results>/<sample>/gene_prediction/``. The input guard runs first, in this process, because it is the command's own
    first act and a refusal is the person's to read: the job fails with the guard's messages (the file, the value measured, the limit and the
    option) before anything is started. A command that exits non-zero, a time limit and a report that cannot be read fail the job; a
    cancel (the job's switch, T305) stops the command and everything it started, turns the cards ``stopped`` and returns ``None`` (the job stays
    cancelled). Returns the report the step wrote, validated whole."""
    title = step_title(GENE_PREDICTION)
    guard = check_single_sequence_input(input_dir, request.max_sequence_bp)
    if not guard.accepted:
        messages = guard.messages()
        for message in messages:
            job_manager.append_log(job_id, f"[{title}] REFUSED: {message}")
        job_manager.update_tool_status(job_id, GENE_PREDICTION_CARD, "failed", f"The input is refused: {messages[0]}")
        raise RuntimeError(
            f"{title} refused the input ({len(messages)} reason(s)): " + " | ".join(messages) + f" (max_sequence_bp={guard.max_sequence_bp:,}). "
            "The web sets no threshold (decision 21): its limit is the default; `funsuite gene-prediction --max-sequence-bp` on the command line sets another."
        )
    python = gene_prediction_python()
    output_dir = write_path(sample_out_dir, GENE_PREDICTION_DIR)
    report_path = write_path(sample_out_dir, GENE_PREDICTION_JSON)
    stale = _file_signature(report_path)
    label = f"{title} (funsuite gene-prediction)"
    log = reporter.start_tool(GENE_PREDICTION, 1, 1, label)
    job_manager.append_log(
        job_id,
        f"{title} runs with {python} on {guard.sequence_file.name} ({guard.record_id}, {guard.length:,} bp; limit {guard.max_sequence_bp:,} bp): "
        f"strategy {request.strategy}, host-genome models {request.host_models} (log: {log})",
    )
    try:
        reporter.stream_command(
            gene_prediction_command(python, input_dir, output_dir, sample_name, request, log.parent, cpus),
            log_file=log,
            limit=TimeLimit.start(GENE_PREDICTION, tool=f"{label} with {python}"),
            env=_gene_prediction_env(cpus),
            prefix=f"[{title}] ",
            stop=stop,
        )
    except CommandStopped as exc:
        if exc.reason != CANCELLED_REASON:
            raise
        for card in (GENE_PREDICTION_CARD, *((HOST_MODELS_CARD,) if request.uses_host_models else ())):
            job_manager.update_tool_status(job_id, card, "stopped", CANCELLED_SNIPPET)
        job_manager.append_log(job_id, f"{title} was stopped: {exc.reason}.")
        return None
    except ToolTimeoutError as exc:
        job_manager.update_tool_status(job_id, GENE_PREDICTION_CARD, "failed", f"funsuite gene-prediction ran past its time limit; see the {title} log")
        raise RuntimeError(f"{exc} (log: {log})") from exc
    except subprocess.CalledProcessError as exc:
        reason = (exc.output or "").strip()
        job_manager.update_tool_status(job_id, GENE_PREDICTION_CARD, "failed", f"funsuite gene-prediction exited with {exc.returncode}; see the {title} log")
        raise RuntimeError(f"{label} with {python} exited with {exc.returncode} (log: {log}):\n{reason}") from exc
    if _file_signature(report_path) in (None, stale):
        raise RuntimeError(f"{label} with {python} did not write {report_path} for this job.")
    try:
        report = GenePredictionReport.model_validate_json(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:  # ValueError: pydantic's ValidationError and UnicodeDecodeError
        raise RuntimeError(f"{label} wrote a report that cannot be read as a Gene Prediction report: {report_path}: {exc}") from exc
    status, snippet = gene_prediction_card_words(report)
    job_manager.update_tool_status(job_id, GENE_PREDICTION_CARD, status, snippet, str(report_path))
    if status == "failed":
        # The command exits 1 for a failed step, so this is a report that says failed beside an exit 0: never read as a result.
        raise RuntimeError(snippet)
    if request.uses_host_models:
        host_status, host_snippet = host_models_card_words(report)
        job_manager.update_tool_status(job_id, HOST_MODELS_CARD, host_status, host_snippet, str(output_dir / "host_models") if host_status == "completed" else "")
    job_manager.append_log(
        job_id, f"Completed Tool: {label} ({step_position(GENE_PREDICTION)}) -> {report_path.name} ({len(report.genes)} gene(s) kept, strategy {report.strategy})"
    )
    reporter.complete_step(GENE_PREDICTION, report.step_status)
    return report


def _run_chemical_steps(
    job_manager: JobManager,
    job_id: str,
    reporter: JobPipelineReporter,
    *,
    consolidated_json: Path,
    sample_out_dir: Path,
    cpus: int | None,
    paras: bool,
    chamois: bool,
    deeppk: bool,
    stop: ProcessStop,
    annotate: _AnnotateBranch | None = None,
    annotate_thread: threading.Thread | None = None,
) -> bool:
    """Chemical Structure, then, once BGC Annotate has ended too, the join of the two, then Chemical Classification, then Bioactivity & Properties: the branch
    of a web job that runs beside BGC Annotate once BGC Mining has ended (decision 30, T266).

    **Chemical Classification and Bioactivity & Properties wait for BGC Annotate (T602, the user's decision of 2026-10-31, "join after both").** Chemical Structure keeps predicting beside BGC Annotate, unchanged; when its
    subprocess has ended this branch waits for ``annotate_thread`` (the BGC Annotate branch), then runs the join (``curated_join.run_curated_join``: the structure of record of each BGC and the
    benchmark, in this server's process, no tool) and only then starts Chemical Classification, so the predicted scaffold of a curated BGC is never sent to an external service. Without
    ``annotate_thread`` (a caller that has no BGC Annotate branch) nothing is waited for and the join is made from the reports on disk when both exist.

    ``True`` when the three steps ran; ``False`` when the job was cancelled: a cancel stops the Chemical Structure
    subprocess at once (T305; its cards say so) and is read at the end of the two steps that run in this server's
    process. Raises what a step raised, ``CommandStopped`` when BGC Annotate's failure stopped the Chemical Structure
    subprocess, and :class:`_OtherBranchFailed` at the end of a step when BGC Annotate failed while it ran.
    """
    # -------------------------------------------------------------
    # CHEMICAL STRUCTURE PREDICTION & RIPP (its stage was started with BGC Annotate's, by the worker)
    # -------------------------------------------------------------
    # Chemical Structure imports RAIChU, which exists only in funsuite-raichu: it runs as `funsuite
    # chemical-structure` with that environment's interpreter (FUNSUITE_RAICHU_ENV), and its
    # tools are verified with the same interpreter, not in the root environment (T87).
    python2 = chemical_structure_python()
    _preflight(
        job_manager,
        job_id,
        reporter,
        CHEMICAL_STRUCTURE,
        required_tools_for_step(CHEMICAL_STRUCTURE, paras=paras),
        python=python2,
        hint=raichu_env_hint(),
    )
    job = job_manager.get_job(job_id)
    if job and job.cancel_requested:
        # Cancelled while the pre-flight ran (T305): the subprocess is not started, and its cards say they did not run.
        job_manager.append_log(job_id, f"Pipeline aborted before {step_heading(CHEMICAL_STRUCTURE)}.")
        return False

    chemical_structure_out = write_path(sample_out_dir, CHEMICAL_STRUCTURE_JSON)
    chemical_structure_tsv = write_path(sample_out_dir, CHEMICAL_STRUCTURE_STACHELHAUS_TSV)
    chemical_structure_routes = write_path(sample_out_dir, CHEMICAL_STRUCTURE_ROUTES_TSV)
    chemical_structure_svg = write_path(sample_out_dir, CHEMICAL_STRUCTURE_SVG_DIR)
    chemical_structure_svg.mkdir(parents=True, exist_ok=True)
    stale_chemical_structure = _file_signature(chemical_structure_out)

    chemical_structure_cards = (*CHEMICAL_STRUCTURE_TOOL_CARDS, CHEMICAL_STRUCTURE_PARAS_CARD) if paras else CHEMICAL_STRUCTURE_TOOL_CARDS
    for t_id in chemical_structure_cards:
        job_manager.update_tool_status(job_id, t_id, "running")

    chemical_structure_label = f"{step_title(CHEMICAL_STRUCTURE)} (funsuite chemical-structure)"
    chemical_structure_log = reporter.start_tool(CHEMICAL_STRUCTURE, 1, 1, chemical_structure_label)
    job_manager.append_log(job_id, f"{step_title(CHEMICAL_STRUCTURE)} runs with {python2} (log: {chemical_structure_log})")
    chemical_structure_error: str | None = None
    try:
        reporter.stream_command(
            chemical_structure_command(python2, consolidated_json, sample_out_dir, chemical_structure_log.parent, cpus, paras=paras),
            log_file=chemical_structure_log,
            # The web runner passes no --timeout-min: `funsuite chemical-structure` bounds its BGC-MAP
            # run by the same table value this limit is (TOOL_TIMEOUTS_MIN["chemical_structure"], T88).
            limit=TimeLimit.start("chemical_structure", tool=f"{step_title(CHEMICAL_STRUCTURE)} (funsuite chemical-structure with {python2})"),
            env=_chemical_structure_env(cpus),
            prefix=f"[{step_title(CHEMICAL_STRUCTURE)}] ",
            # BGC Annotate runs beside it: its failure terminates this process group (CommandStopped, T266), and so does a
            # cancel of the job (T305).
            stop=stop,
        )
    except CommandStopped as exc:
        if exc.reason != CANCELLED_REASON:
            raise
        for t_id in chemical_structure_cards:
            job_manager.update_tool_status(job_id, t_id, "stopped", CANCELLED_SNIPPET)
        job_manager.append_log(job_id, f"{step_title(CHEMICAL_STRUCTURE)} was stopped: {exc.reason}.")
        return False
    except ToolTimeoutError as exc:
        chemical_structure_error = f"{exc} (log: {chemical_structure_log})"
    except subprocess.CalledProcessError as exc:
        chemical_structure_error = (
            f"{step_title(CHEMICAL_STRUCTURE)} (funsuite chemical-structure with {python2}) exited with {exc.returncode} "
            f"(log: {chemical_structure_log}):\n{(exc.output or '').strip()}"
        )
    else:
        if _file_signature(chemical_structure_out) in (None, stale_chemical_structure):
            chemical_structure_error = (
                f"{step_title(CHEMICAL_STRUCTURE)} (funsuite chemical-structure with {python2}) did not write {chemical_structure_out} for this job."
            )
    if chemical_structure_error:
        for t_id in chemical_structure_cards:
            job_manager.update_tool_status(job_id, t_id, "failed", f"funsuite chemical-structure failed; see the {step_title(CHEMICAL_STRUCTURE)} log")
        raise RuntimeError(chemical_structure_error)
    report2 = ChemicalStructureReport.model_validate_json(chemical_structure_out.read_text(encoding="utf-8"))

    job_manager.append_log(
        job_id,
        f"Completed Tool: {chemical_structure_label} ({step_position(CHEMICAL_STRUCTURE)}) -> {chemical_structure_out.name}, "
        f"{chemical_structure_tsv.name}, {chemical_structure_routes.name}",
    )
    _report_chemical_structure_status(job_manager, job_id, report2, chemical_structure_out, chemical_structure_tsv, chemical_structure_svg, chemical_structure_routes)

    reporter.complete_step(CHEMICAL_STRUCTURE, report2.step_status)

    if _branch_ends_after(job_manager, job_id, stop, CHEMICAL_STRUCTURE):
        return False

    # -------------------------------------------------------------
    # THE JOIN, AFTER BOTH (T602): Chemical Classification and Bioactivity & Properties run on the structure of record, which needs BGC Annotate's curated match
    # -------------------------------------------------------------
    if annotate_thread is not None:
        if annotate_thread.is_alive():
            job_manager.append_log(
                job_id,
                f"Waiting for {step_title(BGC_ANNOTATE)}: {step_title(CHEMICAL_CLASSIFICATION)} and {step_title(BIOACTIVITY_PROPERTIES)} run on the structure of record, "
                f"which the join of {step_title(CHEMICAL_STRUCTURE)} and {step_title(BGC_ANNOTATE)} sets (the user's decision of 2026-10-31).",
            )
        annotate_thread.join()
        # BGC Annotate's failure is the job's (the worker raises its reason); a cancel ends the branch here
        if _branch_ends_after(job_manager, job_id, stop, BGC_ANNOTATE):
            return False
        if annotate is not None and (annotate.error is not None or annotate.stopped):
            raise _OtherBranchFailed(f"{step_heading(CHEMICAL_CLASSIFICATION)} did not start: {step_title(BGC_ANNOTATE)} did not finish")
    try:
        join_report = run_curated_join(sample_out_dir)
    except ReportInputError as exc:
        # a report that cannot be joined (BGC Annotate wrote none, or one that breaks its contract): the predictions are the structures of record, said in the job's warnings
        job_manager.add_warning(job_id, f"No join of {step_title(CHEMICAL_STRUCTURE)} and {step_title(BGC_ANNOTATE)}: {exc}")
    else:
        job_manager.append_log(
            job_id,
            "Joined Chemical Structure and BGC Annotate (structure of record by BGC: "
            + ", ".join(f"{basis} {count}" for basis, count in join_report.counts.items())
            + f"); benchmark of the prediction against the curated structures: {join_report.benchmark.get('rows', 0)} row(s) in {CURATED_VS_PREDICTED_TSV.as_posix()}; "
            f"curated re-assembly {join_report.reassembly.get('status')} ({join_report.reassembly.get('assembled', 0)} assembled).",
        )

    # -------------------------------------------------------------
    # CHEMICAL CLASSIFICATION
    # -------------------------------------------------------------
    job_manager.set_stage_running(job_id, stage_of(CHEMICAL_CLASSIFICATION), 70)
    job_manager.append_log(job_id, "═══════════════════════════════════════════════════")
    job_manager.append_log(job_id, f"▶ {step_heading(CHEMICAL_CLASSIFICATION).upper()} & TAXONOMY")
    job_manager.append_log(job_id, "═══════════════════════════════════════════════════")

    # CHAMOIS is opt-in (decision 15, T101): the job runs it only when the launcher's box was
    # ticked, and then pre-flights it with the other Chemical Classification tools.
    _preflight(job_manager, job_id, reporter, CHEMICAL_CLASSIFICATION, required_tools_for_step(CHEMICAL_CLASSIFICATION, chamois=chamois))

    chemical_classification_out = write_path(sample_out_dir, CHEMICAL_CLASSIFICATION_JSON)
    chemical_classification_tsv = write_path(sample_out_dir, CHEMICAL_CLASSIFICATION_TSV)

    job_manager.update_tool_status(job_id, "npclassifier", "running")
    job_manager.update_tool_status(job_id, "classyfire", "running")
    if chamois:
        job_manager.update_tool_status(
            job_id,
            "chamois",
            "running",
            "Requested: the upstream chamois predict runs locally on each region GenBank file "
            "(a shared region once); usually a few seconds",
        )
    else:
        job_manager.update_tool_status(job_id, "chamois", "bypassed", CHAMOIS_NOT_REQUESTED)

    # NP-Classifier runs locally (upstream's code and models in funsuite-npclassifier, T191) and
    # ClassyFire on the Fiehn mirror plus the Wishart origin with the package defaults
    # (ClassyFireConfig); the web runner exposes no ClassyFire endpoint/cache options yet.
    # Chemical Classification reads the Chemical Structure report,
    # as `funsuite chemical-classification` and the Snakemake rule do: the consolidated JSON holds no
    # predicted SMILES until the final enrichment below.
    classifier3 = ChemicalClassifier(cpus=cpus)
    report3 = classifier3.process_sample(
        input_path=chemical_structure_out,
        output_path=chemical_classification_out,
        output_tsv=chemical_classification_tsv,
        bgc_mac=False,  # decision 55 (T455): BGC-MAC is opt-in on the CLI and in Snakemake, never run by a web job
        chamois=chamois,
    )

    _report_npclassifier_status(job_manager, job_id, report3.metadata, chemical_classification_out)
    _report_classyfire_status(job_manager, job_id, report3.metadata, chemical_classification_out)
    _report_chamois_status(job_manager, job_id, report3.metadata, chemical_classification_out)

    reporter.complete_step(CHEMICAL_CLASSIFICATION, report3.step_status)

    if _branch_ends_after(job_manager, job_id, stop, CHEMICAL_CLASSIFICATION):
        return False

    # -------------------------------------------------------------
    # BIOACTIVITY & PROPERTIES PREDICTION
    # -------------------------------------------------------------
    job_manager.set_stage_running(job_id, stage_of(BIOACTIVITY_PROPERTIES), 88)
    job_manager.append_log(job_id, "═══════════════════════════════════════════════════")
    job_manager.append_log(
        job_id,
        f"▶ {step_heading(BIOACTIVITY_PROPERTIES).upper()} (ADMET-AI + PIKAChU" + (" + Deep-PK)" if deeppk else ")"),
    )
    job_manager.append_log(job_id, "═══════════════════════════════════════════════════")

    # Deep-PK is opt-in (decision 15, T95): the job calls the web service only when the
    # launcher's box was ticked, and then pre-flights it with the other Bioactivity & Properties tools.
    _preflight(job_manager, job_id, reporter, BIOACTIVITY_PROPERTIES, required_tools_for_step(BIOACTIVITY_PROPERTIES, deeppk=deeppk))

    bioactivity_properties_out = write_path(sample_out_dir, BIOACTIVITY_PROPERTIES_JSON)
    bioactivity_properties_tsv = write_path(sample_out_dir, BIOACTIVITY_PROPERTIES_TSV)

    job_manager.update_tool_status(job_id, "pikachu", "running")
    job_manager.update_tool_status(job_id, "admet_ai", "running")
    if deeppk:
        job_manager.update_tool_status(
            job_id,
            "deeppk",
            "running",
            "Requested: after ADMET-AI it sends the unique predicted SMILES to the Deep-PK server "
            "(University of Queensland); one job, usually 1-2 minutes",
        )
    else:
        job_manager.update_tool_status(job_id, "deeppk", "bypassed", DEEPPK_NOT_REQUESTED)

    # Bioactivity & Properties reads the Chemical Classification report (what `funsuite bioactivity-properties <sample>`
    # picks), which carries the Chemical Structure SMILES; never the consolidated JSON, which has none yet.
    predictor4 = BioactivityPropertiesPredictor(deeppk=deeppk, cpus=cpus)
    # An unreachable Deep-PK service, a job past its deadline or an answer that does not follow the verified shape is
    # recorded by the step (metadata.deeppk.error and each record's metadata.deeppk_error) and does not stop it: the
    # report is written with the PIKAChU and ADMET-AI values, the card below says `failed` with the reason and the job
    # goes on (T433, decision 53).
    report4 = predictor4.process_sample(
        input_path=chemical_classification_out,
        output_path=bioactivity_properties_out,
        output_tsv=bioactivity_properties_tsv,
    )

    mw_count = sum(1 for p in report4.predictions if p.molecular_weight is not None)
    mw_withheld = int(report4.metadata.get("molecular_weights_withheld") or 0)
    job_manager.update_tool_status(
        job_id,
        "pikachu",
        "completed",
        f"{mw_count} molecular weight(s) from predicted SMILES"
        + (
            f"; {mw_withheld} partial structure(s) withheld (wildcard atom: a fragment has no molecular weight)"
            if mw_withheld
            else ""
        ),
        str(bioactivity_properties_out),
    )
    _report_admet_ai_status(job_manager, job_id, report4.metadata, bioactivity_properties_out)
    _report_deeppk_status(job_manager, job_id, report4.metadata, bioactivity_properties_out)

    reporter.complete_step(BIOACTIVITY_PROPERTIES, report4.step_status)
    return True


def _begin_bgc_mining(job_manager: JobManager, job_id: str) -> None:
    """Mark BGC Mining's stage running and print its heading (the first thing a job without Gene Prediction does; after Gene Prediction a job that asked for it)."""
    job_manager.set_stage_running(job_id, stage_of(BGC_MINING), 10)
    job_manager.append_log(job_id, "═══════════════════════════════════════════════════")
    job_manager.append_log(job_id, f"▶ {step_heading(BGC_MINING).upper()} & MOBILOME CONSENSUS")
    job_manager.append_log(job_id, "═══════════════════════════════════════════════════")


def run_pipeline_worker(
    job_id: str,
    sample_name: str,
    input_folder: str | Path,
    output_root: str | Path = "results",
    tools: str = "antismash",
    cpus: int | None = None,
    skip_corefinder: bool = True,
    skip_bigscape: bool = False,
    skip_mibig_blast: bool = False,
    starfish_sketch_merge_bp: int = STARFISH_DEFAULT_SKETCH_MERGE_BP,
    cassis_anchors: list[str] | None = None,
    icsbgc_skip_cassis: bool = False,
    deeppk: bool = False,
    chamois: bool = False,
    paras: bool = True,
    cupp: bool = False,
    hitec: bool = True,
    contp: bool = True,
    eggnog_sensitive: bool = False,
    gene_prediction: GenePredictionRequest | None = None,
    job_manager: JobManager = global_job_manager,
    deeptmhmm2: bool = True,
    host_context: str = DEFAULT_HOST_CONTEXT,
    structure_search: bool = False,
    structure_search_scope: str = structure_search_module.DEFAULT_SCOPE,
) -> None:
    """The runner of a web job, in a background thread: opt-in Gene Prediction when the launcher's box was ticked, BGC Mining, then BGC Annotate (``funsuite bgc-annotate``, in a
    thread of its own) beside Chemical Structure, Chemical Classification and Bioactivity & Properties (decision 30, T266),
    then the one merge of their reports into the dataset once both branches have ended. A failure in either branch fails the
    job and stops the other's subprocess (the job's ``ProcessStop``, ``Job.stop``); a cancel throws the same switch (T305,
    decision 42): the BGC Annotate and Chemical Structure subprocesses that run are terminated at once with the tools they
    started, a step that runs in this server's process ends first, no other starts, and nothing is merged.

    ``cassis_anchors`` are CASSIS's anchor genes, and ``icsbgc_skip_cassis`` runs icsBGC's anchor scan alone, as the ``funsuite bgc-mining`` options of the
    same names. ``cpus`` is the job's CPU allocation for every step (``None``: every CPU this
    server may use, T100): BGC Mining's tools and consolidation searches, the ``--cpus`` of BGC Annotate and of Chemical
    Structure (each gets the whole allocation while the two run at the same time: decision 39), and the torch/BLAS pools of
    Chemical Classification and Bioactivity & Properties. ``deeppk`` (the launcher's Deep-PK box, off by default;
    decision 15, T95) sends the unique predicted SMILES to the Deep-PK server in Bioactivity & Properties, is
    verified before BGC Mining starts, and fails the job when the service cannot be reached; without
    it nothing is sent and the Deep-PK card is ``bypassed``. ``chamois`` (the launcher's CHAMOIS
    box, off by default; decision 15, T101) runs CHAMOIS in Chemical Classification (in-process, through its own
    conda env, ``FUNSUITE_CHAMOIS_ENV``; nothing is sent anywhere) and verifies it before BGC Mining
    starts; without it no CHAMOIS run happens and its card is ``bypassed``. ``paras`` (the launcher's PARAS box, ticked by
    default since T453, board decision 56) asks PARAS's standard model about the A domains of Chemical Structure (``--paras``, in the
    ``funsuite-paras`` env, nothing sent anywhere), verified with the Chemical Structure interpreter before BGC Mining starts; unticked
    (``--no-paras``) its card is ``bypassed``. ``cupp`` (the job's opt-in CUPP option, off by default; T339) adds BGC Annotate's cupp annotator
    (CUPP 4.0.0 with its 2023.1 library, local), verified with the other annotators' tools before BGC Mining starts; without
    it the report records cupp ``not_requested``. ``hitec`` (the job's HIT-EC switch, ON unless false; T471, decision 58) keeps BGC Annotate's
    default-on ec_predictor_hitec annotator (HIT-EC 2.0.0, local) in the job; false leaves it out and the job's parameters say so. ``contp``
    (the job's ConTP switch, ON unless false; T540, the user's answers of 2026-10-29) does the same for the default-on contp annotator
    (ConTP 1.0.0, a non-commercial licence, local). ``structure_search`` (the launcher's opt-in box, off by default; T287 split (b)) adds BGC Annotate's structure_search annotator
    (Baktfold: ProstT5 on the CPU and Foldseek in four structure databases, local; a class and a name at E4, never a role), verified with the other annotators' tools, Baktfold
    and its label tables included, before BGC Mining starts; ``structure_search_scope`` (``all`` or ``dark``) is the proteins it covers. ``eggnog_sensitive`` (the launcher's opt-in box, T594, off by default) makes BGC Annotate's
    eggNOG-mapper search at DIAMOND's sensitive sensitivity with ``--iterate`` instead of its default one (``--eggnog-sensitive``); either way
    the search is of the Fungi-only database, the only one eggNOG-mapper searches, and the job's parameters say which. ``deeptmhmm2`` (the launcher's
    DeepTMHMM2 box, ticked by default; ON unless false, T655, the user's decision of 2026-11-01) false leaves DeepTMHMM2 out of BGC Annotate's InterProScan run
    (``--no-deeptmhmm2``; it is the run's critical path on an engine that emulates its image): InterProScan is then verified without it and the job's
    parameters say so. ``gene_prediction`` (the launcher's Gene Prediction box, off by default: T553, board decision 65, T542 D2)
    runs opt-in Gene Prediction first: ``funsuite gene-prediction`` as a subprocess under the job's stop switch on the staged genome (one small sequence; the
    input guard fails the job with its messages), with the strategy and the host-genome model option the request names; its tools are verified before
    anything runs, with the other steps', and BGC Mining then reads Gene Prediction's annotated GenBank by name (``discover_bgcs(from_gene_prediction=True)``,
    T552), exactly as ``funsuite bgc-mining --from-gene-prediction`` does. Without it Gene Prediction does not run, its cards are ``bypassed`` and nothing else changes.

    The job sets no threshold (decision 21): every tool runs on its documented default. The values
    in force are logged once the pre-flight has passed and written into the dataset BGC Mining
    produces, as ``metadata["parameters"]`` (:func:`job_parameters`, T126).
    """
    if plain_name(sample_name) is None:
        # Before anything is written: <results root>/<sample> must stay under the results root.
        job_manager.fail_job(job_id, _invalid_sample_name_message(sample_name))
        return
    if gene_prediction is not None:
        # CoreFinder always runs with Gene Prediction (T614, decided 2026-10-31): whatever the launcher's CoreFinder box said, it labels every protein of the sequence
        skip_corefinder = False
        # ... and BiG-SCAPE never does (T616, decided 2026-10-31): the consolidation records it as skipped, naming the rule
        skip_bigscape = True
    input_p = Path(input_folder).resolve()
    out_root = Path(output_root).resolve()
    # Same sample directory rule as discover_bgcs, which writes <sample>/consolidated/.
    sample_out_dir = out_root if out_root.name == sample_name else out_root / sample_name

    # Guarantee headless non-GUI backend in worker thread. Best effort by design, as at the top of
    # this module: ImportError (backend cannot be loaded) and ValueError (unknown name) only.
    os.environ["MPLBACKEND"] = "Agg"
    with contextlib.suppress(ImportError, ValueError):
        import matplotlib

        matplotlib.use("Agg", force=True)

    reporter: JobPipelineReporter | None = None
    try:
        # Inside the try (T116): a run directory that cannot be made (two jobs started in the same
        # second share its name) fails the job with the reason. Outside it the thread died with a
        # traceback on stderr only, and the job stayed "pending" for ever.
        # The job's run logs go to <sample>/logs/run-<timestamp>-<pid>/ from the start (T129; before,
        # the server's working directory, copied into the sample's logs/ at the end of a finished
        # job). FUNSUITE_LOG_DIR, when the server's environment sets it, wins as it does for the CLI.
        reporter = JobPipelineReporter(
            job_id=job_id, job_manager=job_manager, log_root=resolve_log_root(beside=sample_out_dir)
        )
        job_manager.start_job(job_id)
        # T645: the code of the job (the commit, and uncommitted changes in the tree) is the job log's first line, as it is the first of the run's initialization.log
        job_manager.append_log(job_id, provenance.current_provenance().log_line())

        # -------------------------------------------------------------
        # BGC MINING & MOBILOME
        # -------------------------------------------------------------
        # Opt-in Gene Prediction (T553) is the first stage of a job that asked for it and holds the pre-flight of every step (so a tool that is missing
        # fails the job before Gene Prediction spends its time); a job that did not is exactly what it was.
        if gene_prediction is not None:
            job_manager.set_stage_running(job_id, stage_of(GENE_PREDICTION), 6)
            job_manager.append_log(job_id, "═══════════════════════════════════════════════════")
            job_manager.append_log(job_id, f"▶ {step_heading(GENE_PREDICTION).upper()} (OPT-IN)")
            job_manager.append_log(job_id, "═══════════════════════════════════════════════════")
        else:
            _begin_bgc_mining(job_manager, job_id)

        mining_candidates = {"antismash", "fbgm", "funbgcex", "cassis", "starfish", "icsbgc"}
        tool_list = [t.strip().lower() for t in tools.split(",") if t.strip()]
        mining_tools_list = [t for t in tool_list if t in mining_candidates] or ["antismash"]
        sanitized_tools = ",".join(mining_tools_list)

        # What an earlier job of this server process verified is not this job's (T745): the pre-flights below record the environments and databases
        # each step's report will carry, and the server runs one job at a time.
        toolchain.reset()
        # Pre-flight: every BGC Mining tool this job will call, before anything is marked running.
        # icsBGC's anchor scan alone needs no CASSIS stack: prepare_icsbgc below verifies the
        # PF05141 assets, as `funsuite bgc-mining --icsbgc-skip-cassis` does. Without the toggle icsbgc's
        # gate requires cassis.pl, perl and MEME, and the job fails here when they are missing.
        icsbgc_scan_only = "icsbgc" in mining_tools_list and bool(icsbgc_skip_cassis)
        # The thresholds this job runs with (T126): the launcher sets none, so they are the documented
        # defaults the steps below read themselves. Built before anything runs (an unusable
        # FUNSUITE_BGC_MAC_MAP_ESM_MB fails here, naming it), logged once the pre-flight has passed
        # and written into the dataset BGC Mining produces.
        parameters = job_parameters(
            mining_tools=mining_tools_list,
            cpus=cpus,
            skip_corefinder=skip_corefinder,
            skip_bigscape=skip_bigscape,
            skip_mibig_blast=skip_mibig_blast,
            starfish_sketch_merge_bp=starfish_sketch_merge_bp,
            icsbgc_skip_cassis=icsbgc_scan_only,
            deeppk=deeppk,
            chamois=chamois,
            paras=paras,
            cupp=cupp,
            hitec=hitec,
            contp=contp,
            eggnog_sensitive=eggnog_sensitive,
            gene_prediction=gene_prediction,
            deeptmhmm2=deeptmhmm2,
            host_context=host_context,
            structure_search=structure_search,
            structure_search_scope=structure_search_scope,
        )
        bgc_mining_required = [
            *(
                t
                for t in mining_tools_list
                if not (t == "icsbgc" and icsbgc_scan_only)
            ),
            "consolidate",
            # The searches the consolidation makes (MIBiG DIAMOND, BiG-SCAPE, CoreFinder), as
            # `funsuite consolidate` and the Snakemake gate verify them (T118).
            *required_tools_for_consolidation(
                skip_mibig_blast=skip_mibig_blast,
                skip_bigscape=skip_bigscape,
                run_corefinder=not skip_corefinder,
                from_gene_prediction=gene_prediction is not None,
            ),
        ]
        if gene_prediction is not None:
            job_manager.append_log(
                job_id,
                f"Gene Prediction was requested: {step_title(GENE_PREDICTION)} will run {gene_prediction.strategy} on the staged sequence"
                + (
                    f", with the host-genome models {gene_prediction.host_models}"
                    + (" (NCBI is asked at run time)" if gene_prediction.host_models == "ncbi" else "")
                    if gene_prediction.uses_host_models
                    else ", with no host-genome models"
                )
                + "; verifying its tools now (no network).",
            )
            _preflight(
                job_manager,
                job_id,
                reporter,
                GENE_PREDICTION,
                required_tools_for_step(GENE_PREDICTION, strategy=gene_prediction.strategy, host_models=gene_prediction.uses_host_models),
            )
            # Gene Prediction always runs starfish's six gene families (T628, board decision 72): its toolkit is verified with the step's tools above and every pinned file of
            # its db/ here, before anything runs (the command checks them again when it starts)
            verify_starfish_dependencies(families=True)
        _preflight(job_manager, job_id, reporter, BGC_MINING, bgc_mining_required)
        # BGC Annotate's annotators (the defaults whose BGC Mining input the job has: decision 21, T267) are verified now
        # too, before BGC Mining runs for hours; the command checks them again when it starts. Since T316 they include
        # InterProScan and SMIPS (decision 41): the container engine must answer here, before anything runs.
        # A licensed tool of those annotators that the user did not choose at `funsuite setup` (T668: DeepLoc 2.1, SignalP 6, Phobius) is
        # said, and the job runs without it; one that was chosen is verified with the others, and a chosen tool that is missing or broken
        # stops the job here.
        for tool in unrequested_licensed_tools(parameters[BGC_ANNOTATE]["annotators"]):
            job_manager.append_log(job_id, f"Pre-flight verification ({step_position(BGC_ANNOTATE)}): {tool}: {not_chosen_note(tool)}")
        # The job's input decides what is verified (T701, decision 80): a job that runs Gene Prediction hands BGC Mining a single Starship sequence, and an annotator that
        # reads nothing of an asset for such an input (the two-allele test: BUSCO) leaves it out, as `funsuite bgc-annotate` does when the report says the same.
        annotate_input = STEP_0_INPUT if gene_prediction is not None else None
        for tool in tools_left_out_for_input(parameters[BGC_ANNOTATE]["annotators"], annotate_input):
            job_manager.append_log(
                job_id,
                f"Pre-flight verification ({step_position(BGC_ANNOTATE)}): {tool}: not verified, the input is a Gene Prediction single sequence and no annotator of this job reads it",
            )
        # The job's host context decides what is verified too (T683, decision 79): a host-gated annotator (EffectorP for plant or both, FunVFPred for animal or both) that does not run under it
        # records itself not requested and its files and environment are not demanded, as `funsuite bgc-annotate --host-context` does.
        for tool, why in tools_left_out_for_host(parameters[BGC_ANNOTATE]["annotators"], host_context, annotate_input):
            job_manager.append_log(job_id, f"Pre-flight verification ({step_position(BGC_ANNOTATE)}): {tool}: not verified, {why}")
        _preflight(
            job_manager,
            job_id,
            reporter,
            BGC_ANNOTATE,
            required_tools_for_step(
                BGC_ANNOTATE, annotators=parameters[BGC_ANNOTATE]["annotators"], input_from_step=annotate_input, host_context=host_context
            ),
            **({} if deeptmhmm2 else {"deeptmhmm2": False}),  # InterProScan is verified for the run that is made (T655)
        )
        if deeppk:
            # Bioactivity & Properties verifies Deep-PK again, but only after hours of the steps before it: check it now, offline.
            job_manager.append_log(
                job_id,
                f"Deep-PK was requested: {step_title(BIOACTIVITY_PROPERTIES)} will send the unique predicted SMILES to the Deep-PK "
                "server (University of Queensland); verifying its settings now (no network).",
            )
            _preflight(job_manager, job_id, reporter, BIOACTIVITY_PROPERTIES, ["deeppk"])
        if chamois:
            # Chemical Classification verifies CHAMOIS again, but only after hours of the steps before it: check it now.
            job_manager.append_log(
                job_id,
                f"CHAMOIS was requested: {step_title(CHEMICAL_CLASSIFICATION)} will run the upstream chamois predict locally on the "
                "region GenBank files (nothing is sent anywhere); verifying its environment now.",
            )
            _preflight(job_manager, job_id, reporter, CHEMICAL_CLASSIFICATION, ["chamois"])
        if paras:
            # Chemical Structure verifies PARAS again (with its interpreter), but only after BGC Mining: check it now, where it will run.
            job_manager.append_log(
                job_id,
                f"PARAS was requested: {step_title(CHEMICAL_STRUCTURE)} will ask upstream PARAS (standard model, local, nothing sent anywhere) about "
                "the A domains the structure route lets a predictor read; verifying its environment and models now.",
            )
            _preflight(job_manager, job_id, reporter, CHEMICAL_STRUCTURE, ["paras"], python=chemical_structure_python(), hint=raichu_env_hint())
        if icsbgc_scan_only:
            job_manager.append_log(
                job_id,
                "Pre-flight: icsBGC anchor scan only (cassis.pl not run): every locus is its PF05141 "
                f"anchor gene, boundary_method={BOUNDARY_NOT_COMPUTED}",
            )
            prepare_icsbgc(reporter=reporter, skip_cassis=True)
        if "cassis" in mining_tools_list:
            _check_cassis_anchor_source(cassis_anchors)
        # Only now has every check above passed: said before them, the log claimed that a job
        # whose pre-flight then failed had passed it.
        reporter.complete_initialization()
        job_manager.append_log(
            job_id, "Thresholds in force (the web app sets none: the documented defaults, as `funsuite bgc-mining` would use):"
        )
        for line in describe_job_parameters(parameters):
            job_manager.append_log(job_id, f"[parameters] {line}")

        # A card turns `running` when its tool really starts (the reporter's start_tool): the mining
        # tools run one after another, so marking them all running here gave each the whole BGC Mining
        # time as its own and showed the later ones running while they waited (T122). The cards of
        # what this job will not run say so from the start instead of waiting as "pending".
        _mark_cards_that_will_not_run(
            job_manager,
            job_id,
            mining_tools=mining_tools_list,
            skip_mibig_blast=skip_mibig_blast,
            skip_bigscape=skip_bigscape,
            skip_corefinder=skip_corefinder,
            chamois=chamois,
            deeppk=deeppk,
            paras=paras,
            gene_prediction=gene_prediction,
        )

        # Opt-in Gene Prediction (T553): the genes BGC Mining reads. Its stage ends here and BGC Mining's starts; a job that fails or is cancelled in it keeps it
        # running in the record (the page shows where the job stopped), and the guard's refusal is the job's error.
        if gene_prediction is not None:
            job = job_manager.get_job(job_id)
            gene_prediction_report = _run_gene_prediction(
                job_manager,
                job_id,
                reporter,
                input_dir=input_p,
                sample_out_dir=sample_out_dir,
                sample_name=sample_name,
                request=gene_prediction,
                cpus=cpus,
                stop=job.stop if job is not None else ProcessStop(),
            )
            job = job_manager.get_job(job_id)
            if gene_prediction_report is None or (job and job.cancel_requested):
                job_manager.append_log(job_id, f"Pipeline aborted after {step_heading(GENE_PREDICTION)}.")
                return
            if not gene_prediction_report.genes:
                job_manager.add_warning(
                    job_id,
                    f"{step_title(GENE_PREDICTION)} kept no gene model (its report is flagged no_gene_predicted): the mining tools have no gene to read in "
                    "its GenBank, so BGC Mining and the steps after it have nothing to find.",
                )
            _begin_bgc_mining(job_manager, job_id)

        # Only the dataset this job's consolidation writes is accepted: snapshot any older
        # one so an unchanged file left by a previous run is refused after BGC Mining.
        consolidated_json = write_path(sample_out_dir, BGC_MINING_REPORT)
        stale_signature = _file_signature(consolidated_json)

        # Execute BGC Mining discovery & consolidation; a consolidation failure raises here.
        discover_bgcs(
            [str(input_p)],
            output_dir=out_root,
            cpus=cpus,
            tools=sanitized_tools,
            reporter=reporter,
            consolidate=True,
            sample_name=sample_name,
            skip_corefinder=skip_corefinder,
            skip_bigscape=skip_bigscape,
            skip_mibig_blast=skip_mibig_blast,
            starfish_sketch_merge_bp=starfish_sketch_merge_bp,
            cassis_anchors=list(cassis_anchors) if cassis_anchors else None,
            icsbgc_skip_cassis=icsbgc_scan_only,
            from_gene_prediction=gene_prediction is not None,
        )

        job = job_manager.get_job(job_id)
        if job and job.cancel_requested:
            job_manager.append_log(job_id, f"Pipeline aborted after {step_heading(BGC_MINING)}.")
            return

        new_signature = _file_signature(consolidated_json)
        if new_signature is None or new_signature == stale_signature:
            raise RuntimeError(
                f"{step_title(BGC_MINING)} consolidation did not write {consolidated_json} for this job; "
                "an older or another sample's dataset is never used in its place."
            )

        # Mark the BGC Mining tools this job ran as completed (the unselected ones are bypassed since the
        # start; a card keeps the duration its tool's own start and end gave it).
        for t in MINING_CARDS:
            if t not in mining_tools_list:
                continue
            if t == "icsbgc":
                # Counted per boundary_method from its summary: an anchor-only locus is never
                # reported as a delimited cluster (T71).
                ics_status, ics_snippet, ics_artifact = icsbgc_card_status(write_path(sample_out_dir, "icsbgc"))
                job_manager.update_tool_status(job_id, t, ics_status, ics_snippet, ics_artifact)
            elif t == "starfish" and (skipped_starfish := starfish_skipped_words(consolidated_json)) is not None:
                # starfish ran in Gene Prediction on this input (T569): BGC Mining skipped it and the consolidation read Gene Prediction's run, which the card says
                job_manager.update_tool_status(job_id, t, "bypassed", skipped_starfish)
            else:
                job_manager.update_tool_status(job_id, t, "completed", f"{t} mining execution finished")

        # The dataset consolidation just wrote feeds the cards below and every later step: one that
        # cannot be read is a failed job here, not empty cards that send the reader to a log.
        try:
            consolidated_data = json.loads(consolidated_json.read_text(encoding="utf-8"))
            consolidated_meta = consolidated_data.get("metadata", {})
        except (OSError, ValueError, AttributeError) as err:  # AttributeError: a JSON value that is no object
            raise RuntimeError(f"{step_title(BGC_MINING)} wrote a consolidated dataset that cannot be read: {consolidated_json}: {err}") from err
        if not isinstance(consolidated_meta, dict):
            raise RuntimeError(f"{step_title(BGC_MINING)} wrote a consolidated dataset whose 'metadata' is not an object: {consolidated_json}")

        # The dataset says which thresholds produced it, from here on: a job that fails in a later step
        # leaves this BGC Mining dataset behind, and it must not look like the product of other settings.
        try:
            record_job_parameters(consolidated_json, consolidated_data, parameters)
        except OSError as err:
            raise RuntimeError(
                f"The thresholds this job ran with could not be recorded in {consolidated_json}: {err}"
            ) from err
        job_manager.append_log(
            job_id, f"Recorded the thresholds in force in metadata.{JOB_PARAMETERS_KEY} of {consolidated_json.name}."
        )

        # The four consolidation cards were timed by their own stage (T153, T168: the reporter's start
        # and end of the MIBiG search, the BiG-SCAPE run, the merge and the CoreFinder run); the updates
        # below word each one's outcome from the dataset's metadata, name its output, and keep that time.
        _close_mibig_search_card(
            job_manager,
            job_id,
            skip_mibig_blast=skip_mibig_blast,
            sample_dir=sample_out_dir,
            candidates=consolidated_meta.get("total_raw_predictions"),
        )
        if skip_bigscape:
            job_manager.update_tool_status(
                job_id, "bigscape", "bypassed", BIGSCAPE_SKIPPED_WITH_STEP_0 if gene_prediction is not None else BIGSCAPE_SKIPPED
            )
        else:
            # Consolidation records the run in metadata.bigscape (a BiG-SCAPE failure fails
            # the consolidation itself); the artifact is that run's cutoff directory.
            bs_meta = consolidated_meta.get("bigscape", {})
            bs_status = bs_meta.get("status")
            if bs_status == "completed":
                bs_dir = Path(bs_meta.get("output_dir", ""))
                cutoff_dir = bs_dir / "output_files" / f"{bs_meta.get('run_label')}_c{bs_meta.get('cutoff')}"
                job_manager.update_tool_status(
                    job_id,
                    "bigscape",
                    "completed",
                    _bigscape_card_text(bs_meta),
                    str(cutoff_dir) if cutoff_dir.is_dir() else "",
                )
            elif bs_status == "skipped":
                job_manager.update_tool_status(
                    job_id, "bigscape", "bypassed", f"BiG-SCAPE skipped: {bs_meta.get('reason', 'no input')}"
                )
            else:
                job_manager.update_tool_status(
                    job_id, "bigscape", "failed", f"BiG-SCAPE produced no result; see the {step_title(BGC_MINING)} log"
                )

        if skip_corefinder:
            job_manager.update_tool_status(job_id, "corefinder", "bypassed", "CoreFinder skipped (optional tool)")
        else:
            # Consolidation records the real outcome in metadata.corefinder (T42); the
            # summary TSV is <sample>_corefinder_summary.tsv, never a "tokens" file. Its
            # output_dir names the run integrated (consolidated/corefinder/, or a reused one; T105).
            cf_meta = consolidated_meta.get("corefinder", {})
            cf_status = cf_meta.get("status")
            cf_dir = Path(cf_meta["output_dir"]) if cf_meta.get("output_dir") else None
            cf_summary = (
                next(iter(sorted(cf_dir.glob("*_corefinder_summary.tsv"))), None)
                if cf_dir is not None and cf_dir.is_dir()
                else None
            )
            if cf_status == "completed" and cf_meta.get("scope") == "sequence":
                # with Gene Prediction CoreFinder read each whole sequence (T614): say what it labelled, in the BGCs and outside every BGC
                runs = [run for run in cf_meta.get("sequences") or [] if isinstance(run, dict) and run.get("status") == "ran"]
                job_manager.update_tool_status(
                    job_id,
                    "corefinder",
                    "completed",
                    f"Labelled {sum(run.get('genes_labelled') or 0 for run in runs)} gene(s) of {len(runs)} sequence(s) "
                    f"({sum(run.get('genes_labelled_in_bgcs') or 0 for run in runs)} in BGCs, "
                    f"{sum(run.get('genes_labelled_outside_bgcs') or 0 for run in runs)} outside every BGC)",
                    str(cf_summary) if cf_summary else "",
                )
            elif cf_status == "completed":
                job_manager.update_tool_status(
                    job_id,
                    "corefinder",
                    "completed",
                    f"Classified genes across {cf_meta.get('bgcs_enriched', 0)} consolidated BGC(s)",
                    str(cf_summary) if cf_summary else "",
                )
            elif cf_status == "skipped":
                job_manager.update_tool_status(
                    job_id, "corefinder", "bypassed", f"CoreFinder skipped: {cf_meta.get('reason', 'no input')}"
                )
            else:
                job_manager.update_tool_status(
                    job_id,
                    "corefinder",
                    "failed",
                    cf_meta.get("error") or f"CoreFinder produced no result; see the {step_title(BGC_MINING)} log",
                )

        job_manager.update_tool_status(
            job_id, "consensus", "completed", "Merged candidate clusters into consensus dataset", str(consolidated_json)
        )
        reporter.complete_step(BGC_MINING)

        # -------------------------------------------------------------
        # BGC ANNOTATE BESIDE CHEMICAL STRUCTURE (decision 30, T266): both start now, after BGC Mining, each with the
        # job's whole CPU allocation (decision 39). BGC Annotate runs in a thread of its own; Chemical Structure and the
        # steps after it run here. One switch for the two, the job's own: a failure in either terminates the other's
        # subprocess, and a cancel terminates both (T305; a cancel before this point has thrown it already, so a
        # subprocess started now is stopped at once).
        # -------------------------------------------------------------
        job_manager.set_stage_running(job_id, stage_of(BGC_ANNOTATE), 40)
        job_manager.set_stage_running(job_id, stage_of(CHEMICAL_STRUCTURE), 40)
        job_manager.append_log(job_id, "═══════════════════════════════════════════════════")
        job_manager.append_log(
            job_id, f"▶ {step_heading(BGC_ANNOTATE).upper()} AND {step_heading(CHEMICAL_STRUCTURE).upper()}, SIDE BY SIDE"
        )
        job_manager.append_log(job_id, "═══════════════════════════════════════════════════")
        job = job_manager.get_job(job_id)
        stop = job.stop if job is not None else ProcessStop()
        annotate = _AnnotateBranch(
            job_manager,
            job_id,
            reporter,
            consolidated_json=consolidated_json,
            sample_out_dir=sample_out_dir,
            cpus=cpus,
            stop=stop,
            annotators=parameters[BGC_ANNOTATE]["annotators"],
            eggnog_sensitive=eggnog_sensitive,
            deeptmhmm2=deeptmhmm2,
            host_context=host_context,
            structure_search_scope=structure_search_scope,
        )
        annotate_thread = threading.Thread(target=annotate.run, name=f"{job_id}-{stage_of(BGC_ANNOTATE)}", daemon=True)
        annotate_thread.start()
        try:
            chemical_steps_ran = _run_chemical_steps(
                job_manager,
                job_id,
                reporter,
                consolidated_json=consolidated_json,
                sample_out_dir=sample_out_dir,
                cpus=cpus,
                paras=paras,
                chamois=chamois,
                deeppk=deeppk,
                stop=stop,
                annotate=annotate,
                annotate_thread=annotate_thread,
            )
        except Exception as err:
            # This branch failed (or was stopped by BGC Annotate's failure): BGC Annotate's process is stopped too, and the
            # job fails once it has ended, with the reason of the branch that failed first (docs/pipeline_five_steps.md §5).
            if annotate_thread.is_alive() and stop.reason is None:
                job_manager.append_log(job_id, f"Stopping {step_title(BGC_ANNOTATE)}: the job fails once it has stopped.")
            stop.stop(f"{step_title(CHEMICAL_STRUCTURE)} or a step after it failed")
            annotate_thread.join()
            if isinstance(err, (CommandStopped, _OtherBranchFailed)) and annotate.error is not None:
                raise RuntimeError(annotate.error) from err
            raise
        # The job ends when both branches have ended.
        if annotate_thread.is_alive():
            job_manager.append_log(
                job_id,
                f"Waiting for {step_title(BGC_ANNOTATE)} to end; the reports are merged after it."
                if chemical_steps_ran
                else f"Waiting for {step_title(BGC_ANNOTATE)} to stop: the job was cancelled.",
            )
        annotate_thread.join()
        if annotate.error is not None:
            raise RuntimeError(annotate.error)
        if not chemical_steps_ran:
            return
        job = job_manager.get_job(job_id)
        if job and job.cancel_requested:
            job_manager.append_log(job_id, "Pipeline aborted after its last steps ended: the reports are not merged.")
            return

        # -------------------------------------------------------------
        # UNIFIED DATASET ENRICHMENT & SVG EMBEDDING
        # -------------------------------------------------------------
        merged_json = write_path(sample_out_dir, MERGED_DATASET_JSON)
        job_manager.append_log(job_id, f"Merging the step reports into the merged dataset ({MERGED_DATASET_JSON.as_posix()})...")
        # The one write of the merged dataset (T151, T368): this job produced the five steps as a unit, so the
        # file keeps all of them, and it is the file `funsuite merge-reports` and the Snakemake rule `merged_dataset`
        # write for a CLI or Snakemake tree (board decision 51). `consolidated/` is not written again: BGC Mining's report
        # stays as BGC Mining wrote it (the job's own `metadata.parameters` aside, written before the steps started).
        # Opening a sample later merges the same reports in memory and writes nothing.
        # An unreadable dataset raises EnrichmentError (the job fails below with the reason).
        enrichment = write_merged_dataset(
            consolidated_json_path=consolidated_json,
            chemical_structure_json_path=write_path(sample_out_dir, CHEMICAL_STRUCTURE_JSON),
            chemical_classification_json_path=write_path(sample_out_dir, CHEMICAL_CLASSIFICATION_JSON),
            bioactivity_properties_json_path=write_path(sample_out_dir, BIOACTIVITY_PROPERTIES_JSON),
            svg_dir=write_path(sample_out_dir, CHEMICAL_STRUCTURE_SVG_DIR),
            bgc_annotate_json_path=annotate.output,
            output_path=merged_json,
        )
        # A diagram that exists and cannot be read leaves its structure in the dataset: a job warning.
        for message in enrichment.warnings:
            job_manager.add_warning(job_id, message)
        # A step report that exists and did not reach the dataset: the web app would show that
        # step empty, so the job is not completed (no merged dataset was written).
        unmerged = [*enrichment.failures, *([enrichment.save_error] if enrichment.save_error else [])]
        if unmerged:
            raise EnrichmentError(
                "The steps of this job ran, but their results did not all reach the dataset "
                f"{merged_json}: " + "; ".join(unmerged)
            )
        if annotate.report is not None:
            job_manager.append_log(
                job_id,
                f"Merged the {step_title(BGC_ANNOTATE)} report ({annotate.output.name}, status {annotate.report.status}, "
                f"{len(annotate.report.genes)} gene and {len(annotate.report.bgcs)} BGC summaries) into the dataset.",
            )
        job_manager.append_log(
            job_id, f"Merged dataset written: {merged_json} (BGCs with a record of each step: {merged_counts_words(enrichment.data)})."
        )
        # The deliverables (T620, T612 part c): built from the dataset just written, as `funsuite export` does. A failure here is a job warning, never a failed job:
        # the dataset the web serves is complete without them.
        try:
            from ..final_output import export_final_output

            final = export_final_output(sample_out_dir)
            job_manager.append_log(job_id, f"Final output written: {sample_out_dir / 'h_final_output'} ({len(final['files'])} file(s) and {sample_out_dir.name}.json).")
            coverage = final.get("gene_coverage")  # T638: every file is written and stays; a Gene Prediction gene not annotated and exported is a job warning that names the level and the genes
            if coverage is not None and coverage["status"] != "complete":
                from ..final_genes import coverage_line

                job_manager.append_log(job_id, coverage_line(coverage))
                job_manager.add_warning(job_id, coverage_line(coverage))
        except Exception as exc:  # the dataset is already written: report, do not fail the job
            job_manager.add_warning(job_id, f"The final output (h_final_output/) could not be written: {exc}")

        reporter.close()

        # Save the job's execution log beside the tool logs, in the sample's logs/ directory (the
        # one the ZIP download reads); the tool logs are already there, in the run directory.
        try:
            logs_dir = write_path(sample_out_dir, "logs")
            logs_dir.mkdir(parents=True, exist_ok=True)
            job = job_manager.get_job(job_id)
            if job and job.logs:
                (logs_dir / "pipeline_execution.log").write_text("\n".join(job.logs), encoding="utf-8")
        except OSError as log_err:  # mkdir/write_text
            # The results are complete, only their run log is not saved: a warning of the job,
            # kept in its state and log, not a line of the server log alone.
            logger.warning("Could not persist run logs to results dir: %s", log_err)
            job_manager.add_warning(job_id, f"The run logs could not be saved to {sample_out_dir / 'logs'}: {log_err}")

        job_manager.complete_job(job_id, results_path=str(merged_json))
        finished = job_manager.get_job(job_id)
        if finished and finished.warnings:
            job_manager.append_log(
                job_id,
                f"Every step of this job ran and its results are in the dataset, with {len(finished.warnings)} "
                "warning(s): see the WARNING lines above.",
            )
        else:
            job_manager.append_log(job_id, "🎉 Every step of this job completed successfully!")

    except Exception as err:
        logger.exception(f"Pipeline job {job_id} encountered an error: {err}")
        job_manager.fail_job(job_id, str(err))
        if reporter is not None:
            reporter.close()


def launch_pipeline_async(
    sample_name: str,
    input_folder: str | Path,
    output_root: str | Path = "results",
    tools: str = "antismash",
    cpus: int | None = None,
    skip_corefinder: bool = True,
    skip_bigscape: bool = False,
    skip_mibig_blast: bool = False,
    starfish_sketch_merge_bp: int = STARFISH_DEFAULT_SKETCH_MERGE_BP,
    cassis_anchors: list[str] | None = None,
    icsbgc_skip_cassis: bool = False,
    deeppk: bool = False,
    chamois: bool = False,
    paras: bool = True,
    cupp: bool = False,
    hitec: bool = True,
    contp: bool = True,
    eggnog_sensitive: bool = False,
    gene_prediction: GenePredictionRequest | None = None,
    job_manager: JobManager = global_job_manager,
    deeptmhmm2: bool = True,
    host_context: str = DEFAULT_HOST_CONTEXT,
    structure_search: bool = False,
    structure_search_scope: str = structure_search_module.DEFAULT_SCOPE,
) -> str:
    """Creates a new Job and spawns background worker thread. ``gene_prediction`` is the Gene Prediction request of the launcher's box (T553): the job
    record keeps it, and the worker runs Gene Prediction first.

    Raises ``ValueError`` for a ``sample_name`` that is not a plain name (``plain_name``), before
    any job exists.
    """
    import uuid

    if plain_name(sample_name) is None:
        raise ValueError(_invalid_sample_name_message(sample_name))
    job_id = f"job-{uuid.uuid4().hex[:10]}"
    job_manager.create_job(
        job_id=job_id,
        sample_name=sample_name,
        input_path=str(input_folder),
        output_dir=str(output_root),
        gene_prediction=gene_prediction.as_record() if gene_prediction is not None else None,
    )

    worker_thread = threading.Thread(
        target=run_pipeline_worker,
        kwargs={
            "job_id": job_id,
            "sample_name": sample_name,
            "input_folder": input_folder,
            "output_root": output_root,
            "tools": tools,
            "cpus": cpus,
            "skip_corefinder": skip_corefinder,
            "skip_bigscape": skip_bigscape,
            "skip_mibig_blast": skip_mibig_blast,
            "starfish_sketch_merge_bp": starfish_sketch_merge_bp,
            "cassis_anchors": cassis_anchors,
            "icsbgc_skip_cassis": icsbgc_skip_cassis,
            "deeppk": deeppk,
            "chamois": chamois,
            "paras": paras,
            "cupp": cupp,
            "hitec": hitec,
            "contp": contp,
            "eggnog_sensitive": eggnog_sensitive,
            "gene_prediction": gene_prediction,
            "job_manager": job_manager,
            "deeptmhmm2": deeptmhmm2,
            "host_context": host_context,
            "structure_search": structure_search,
            "structure_search_scope": structure_search_scope,
        },
        daemon=True,
    )
    worker_thread.start()
    return job_id

