"""Thread-safe job manager for tracking FunSuite-BGC-NP pipeline executions."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from ..pipeline_steps import (
    BGC_ANNOTATE,
    BGC_MINING,
    BIOACTIVITY_PROPERTIES,
    CHEMICAL_CLASSIFICATION,
    CHEMICAL_STRUCTURE,
    GENE_PREDICTION,
    STEPS,
    pipeline_step,
    step_badge,
)
from ..consolidation.models import StepStatus
from ..reporting import FUNSUITE_COMMAND_GRACE_S, ProcessStop
from ..step_status import failed_status

#: The layout of the job record (T253, decision 39): ``5`` since the five-step renumbering, sent with every job and with
#: the catalogue. The web reads a job without it as one written before the renumbering (a server that predates it) and
#: says so with one message instead of drawing stages it would misname (``web/src/utils/steps.ts``).
PIPELINE_LAYOUT = 5


def stage_of(step_id: str) -> str:
    """The id of a pipeline step's stage in the job record and the web: the step's kebab-case id
    (``"chemical-structure"``, ``docs/pipeline_five_steps.md`` §3.7). Its badge and title are the catalogue's."""
    return pipeline_step(step_id).kebab


_GENE_PREDICTION = stage_of(GENE_PREDICTION)
_MINING = stage_of(BGC_MINING)
_ANNOTATE = stage_of(BGC_ANNOTATE)
_STRUCTURE = stage_of(CHEMICAL_STRUCTURE)
_CLASSIFICATION = stage_of(CHEMICAL_CLASSIFICATION)
_BIOACTIVITY = stage_of(BIOACTIVITY_PROPERTIES)


ALL_PIPELINE_TOOLS = [
    # Gene Prediction (Step 0, T553, board decision 65): opt-in, so both cards are `bypassed` ("not requested") unless the launcher's box was ticked (no
    # card may claim it ran, T11). The first is the step's runner (`funsuite gene-prediction`: the input guard, the strategy's predictors, the
    # intact-model gate, the locus tags and the files), filled from its report; the second the host-genome models (looked up and fetched from NCBI
    # at run time, or read from the server's cache or an uploaded file; it is `bypassed` too when the box asked for none).
    {"id": "gene_prediction", "name": "Gene prediction (input guard, predictors, intact-model gate, locus tags; FunSuite)", "stage": _GENE_PREDICTION, "optIn": True},
    {"id": "host_models", "name": "Host-genome models (NCBI at run time; optional)", "stage": _GENE_PREDICTION, "optIn": True},
    # BGC Mining. InterProScan and SMIPS are no BGC Mining tools since decision 41 (T316): BGC Annotate runs them on the
    # proteins of the consolidated BGCs, and its "Annotation runner" card says what its report records.
    {"id": "antismash", "name": "antiSMASH 8.0", "stage": _MINING},
    {"id": "fbgm", "name": "f-BGM (Deep Learning)", "stage": _MINING},
    {"id": "funbgcex", "name": "funbgcex (Domain-Less)", "stage": _MINING},
    # cassis (upstream cassis.pl once per anchor gene, T32/T33) runs only with its anchor gene IDs (T70).
    {"id": "cassis", "name": "CASSIS (cluster borders around anchor genes)", "stage": _MINING},
    # starfish (T30, single-genome scope): the upstream Gene Finder chain finds and classifies
    # candidate captains; element boundaries need other genomes and are never computed. Optional
    # in the launcher (T78); the pre-flight fails without its toolkit env (FUNSUITE_STARFISH_ENV).
    {"id": "starfish", "name": "starfish (candidate captains, one genome)", "stage": _MINING},
    # icsbgc (T36): every PF05141 anchor delimited by cassis.pl, or the anchor scan alone when the
    # launcher's toggle asks for it (T71); its card counts the loci per boundary_method.
    {"id": "icsbgc", "name": "icsBGC (PF05141 anchors; cassis.pl borders or anchor scan only)", "stage": _MINING},
    {"id": "consensus", "name": "FunSuite Consensus Merger (FunSuite heuristic)", "stage": _MINING},
    # The MIBiG DIAMOND search of `consolidate_sample` (T168; its name is `consolidation.etl.STAGE_MIBIG`,
    # so the job log and the card say the same) runs before BiG-SCAPE: each consolidation card is
    # `running` only while its own stage runs (T153), so a BGC Mining card reads `running` as long as the
    # job is busy. CoreFinder stays right after BiG-SCAPE (a test pins it).
    {"id": "mibig_blast", "name": "MIBiG DIAMOND search (KnownClusterBlast scoring)", "stage": _MINING},
    {"id": "bigscape", "name": "BiG-SCAPE 2.0 (GCF Networks)", "stage": _MINING},
    {"id": "corefinder", "name": "CoreFinder (ESM-2/RoBERTa)", "stage": _MINING},
    # BGC Annotate (T266): `funsuite bgc-annotate`, run beside Chemical Structure. One card for the runner (the scope, one run
    # of each annotator per distinct protein, the cache and the evidence tables), filled from its report; no annotator is
    # built yet (cards T267-T279), so the card says that no annotator ran.
    {"id": "bgc_annotate", "name": "Annotation runner (FunSuite: scope, per-protein cache, evidence tables)", "stage": _ANNOTATE},
    # Chemical Structure. The matcher's card carries its tool id `stachelhaus_nn` (T68); `maspr` names only the
    # upstream MASPR wrapper, which has no card: web jobs run the ensemble engine without it.
    # The card of the structure routing (T228, T233, T235). Its id stays `tractability`, the key the runner and its tests use;
    # the retired Tractability Gate gave it that name, and the card says the routes in plain words (decision D3).
    {"id": "tractability", "name": "Structure routing (FunSuite rule)", "stage": _STRUCTURE},
    {"id": "stachelhaus_nn", "name": "Stachelhaus-NN (A-domain code matcher, FunSuite heuristic)", "stage": _STRUCTURE},
    {"id": "ripp", "name": "Fungal RiPP Hunter (FunSuite heuristic)", "stage": _STRUCTURE},
    {"id": "raichu", "name": "RAIChU Enzymatic Synthesis", "stage": _STRUCTURE},
    {"id": "bgcmap", "name": "BGC-MAP Cross-Modal Match", "stage": _STRUCTURE},
    # PARAS (T243; on by default since T453, decision 56): upstream's standard PARAS model as an A-domain predictor, run locally in
    # funsuite-paras; its card is `bypassed` ("not requested") when the launcher's box was unticked (no card may claim it ran, T11).
    {"id": "paras", "name": "PARAS (A-domain substrates, local)", "stage": _STRUCTURE},
    # Chemical Classification. BGC-MAC has no card: decision 55 (T455) retired it from the web, so a web job never runs it.
    # NPClassifier (T38, T191): upstream NP-Classifier run locally in funsuite-npclassifier on every
    # unique Chemical Structure SMILES (no service, no network); a failed or skipped run leaves the
    # npclassifier_* fields null (see metadata.npclassifier_warnings).
    {"id": "npclassifier", "name": "NPClassifier (upstream, local)", "stage": _CLASSIFICATION},
    # ClassyFire (T39): REST entity lookup by RDKit InChIKey (Fiehn HTTPS mirror, then the Wishart
    # origin, then a query submission) once per unique Chemical Structure SMILES; a missing or failed answer
    # leaves the classyfire_* fields null (see metadata.classyfire_warnings).
    {"id": "classyfire", "name": "ClassyFire (ChemOnt REST service)", "stage": _CLASSIFICATION},
    # CHAMOIS (T51, opt-in since T101): ChemOnt classes predicted from the genes of each region
    # GenBank by the upstream `chamois predict --cds`, run locally; its card is `bypassed`
    # ("not requested") unless the launcher's box was ticked (no card may claim it ran, T11).
    {"id": "chamois", "name": "CHAMOIS (ChemOnt classes from the BGC genes, local; optional)", "stage": _CLASSIFICATION, "optIn": True},
    # Bioactivity & Properties: PIKAChU (molecular weight from the predicted SMILES) and ADMET-AI (T40: the upstream
    # admet_predict command, RDKit physicochemical block + TDC ADMET endpoints per unique SMILES).
    # Deep-PK (T91, opt-in since T95) sends the SMILES to an external server, so its card is
    # `bypassed` ("not requested") unless the launcher's box was ticked; no card may claim it ran
    # when it did not (T11).
    {"id": "pikachu", "name": "PIKAChU (molecular weight from SMILES)", "stage": _BIOACTIVITY},
    {"id": "admet_ai", "name": "ADMET-AI (physicochemical & ADMET endpoints from SMILES)", "stage": _BIOACTIVITY},
    {"id": "deeppk", "name": "Deep-PK (pharmacokinetics & toxicity, external server; optional)", "stage": _BIOACTIVITY, "optIn": True},
]


#: What a stage runs without a card of its own, so the stage's description is everything the runner runs: the tools of
#: ``ALL_PIPELINE_TOOLS`` plus these.
_ALSO_RUNS: dict[str, tuple[str, ...]] = {CHEMICAL_CLASSIFICATION: ("MIBiG-hit class", "FunSuite rule class")}

#: The stages of a web job, one per step, in their order (T253, ``docs/pipeline_five_steps.md`` §3.7): the one catalogue the progress page reads (T122:
#: the page keeps no list of its own). Opt-in Step 0 (Gene Prediction, T546, T553) is the first, ``optIn``: a job that did not tick the launcher's box
#: lists it in no ``requested_stages`` and its cards are ``bypassed``. ``id`` is the step's kebab-case id, ``order`` its number, ``badge`` and ``title``
#: come from ``pipeline_steps`` (the one place they live), ``after`` names the stages it waits for (§5: BGC Annotate and Chemical Structure both wait
#: for BGC Mining only, so they run at the same time; **BGC Mining waits for Step 0 here**, although ``pipeline_steps.STEPS`` gives it no ``after``,
#: because the edge exists only in a job that asks for Step 0 and the page drops the edge of a stage the job did not request), and ``alsoRuns`` what
#: it runs without a card. A stage with no card and nothing in ``alsoRuns`` would be one the web job does not run, and the page would say so; every
#: stage has a card since BGC Annotate's runner joined the job (T266).
OPT_IN_STAGES: frozenset[str] = frozenset({_GENE_PREDICTION})
_WEB_AFTER: dict[str, tuple[str, ...]] = {BGC_MINING: (GENE_PREDICTION,)}
PIPELINE_STAGES: list[dict[str, Any]] = [
    {
        "id": step.kebab,
        "order": step.number,
        "badge": step_badge(step.id),
        "title": step.title,
        "after": [stage_of(prior) for prior in _WEB_AFTER.get(step.id, step.after)],
        "alsoRuns": list(_ALSO_RUNS.get(step.id, ())),
        "optIn": step.kebab in OPT_IN_STAGES,
    }
    for step in STEPS
]

#: The stage ids, in their order.
STAGE_IDS: tuple[str, ...] = tuple(stage["id"] for stage in PIPELINE_STAGES)

#: The statuses of a card (``ToolTelemetry.status`` of ``web/src/services/api.ts`` lists the same): ``stopped`` when a cancel
#: terminated the subprocess that ran it (T305).
TOOL_STATUSES = ("pending", "running", "completed", "bypassed", "failed", "stopped")

#: What a card says when its job failed while it was running (:meth:`JobManager.fail_job`).
INTERRUPTED_SNIPPET = "Stopped: the job failed while this tool was running; the reason is in the log below"

#: Why a cancel stops the job's subprocesses (T305, decision 42): the reason its :class:`ProcessStop` records, which a
#: command it ends raises in its ``CommandStopped`` and writes in its tool log ("Stopped: the job was cancelled").
CANCELLED_REASON = "the job was cancelled"

#: What a card says when a cancel stopped the subprocess that runs it; its status is ``stopped``.
CANCELLED_SNIPPET = "Stopped: the job was cancelled"

#: The stages a web job runs as ``funsuite`` subprocesses under the job's stop switch (``Job.stop``, T266, T305): Gene
#: Prediction (T553), BGC Annotate and Chemical Structure. A cancel terminates them at once; the other stages run in this server's process
#: (BGC Mining's tools, Chemical Classification, Bioactivity & Properties) and end first.
SUBPROCESS_STAGES = frozenset({_GENE_PREDICTION, stage_of(BGC_ANNOTATE), stage_of(CHEMICAL_STRUCTURE)})

#: Stages that run as ONE process or call (Gene Prediction: ``funsuite gene-prediction``, T553; Chemical Structure: ``funsuite chemical-structure``; Chemical Classification and
#: Bioactivity & Properties: one ``process_sample`` call each; BGC Annotate: ``funsuite bgc-annotate``, T266). Their cards start and
#: end together, so a card's own duration would be the stage's, repeated on every card: they get none, and
#: ``Job.stage_durations`` carries the stage's. BGC Mining runs its mining tools one after another and each one is timed.
STAGE_TIMED_STAGES = frozenset(
    {_GENE_PREDICTION, stage_of(BGC_ANNOTATE), stage_of(CHEMICAL_STRUCTURE), stage_of(CHEMICAL_CLASSIFICATION), stage_of(BIOACTIVITY_PROPERTIES)}
)


def pipeline_catalogue() -> dict[str, Any]:
    """The cards and stages every web job has, for ``GET /api/pipeline/tools``: what the progress
    page shows before a job exists, from the list the job itself is built from, with the layout of
    the job record (``pipeline_layout``)."""
    return {
        "pipeline_layout": PIPELINE_LAYOUT,
        "tools": [dict(tool) for tool in ALL_PIPELINE_TOOLS],
        "stages": [{**stage, "after": list(stage["after"]), "alsoRuns": list(stage["alsoRuns"])} for stage in PIPELINE_STAGES],
    }


def format_elapsed(seconds: float) -> str:
    """``"7s"`` or ``"3m 07s"`` for a span of ``seconds`` (at least one second)."""
    elapsed = max(1, int(seconds))
    m, s = divmod(elapsed, 60)
    return f"{m}m {s:02d}s" if m > 0 else f"{s}s"


@dataclass
class ToolState:
    id: str
    name: str
    #: The stage the card belongs to: a stage id of ``PIPELINE_STAGES`` (the step's kebab-case id). Its badge and title
    #: are the catalogue's, so a card stores neither (§3.7).
    stage: str
    #: One of :data:`TOOL_STATUSES`.
    status: str = "pending"
    duration: str = ""
    output_artifact: str = ""
    log_snippet: str = ""
    start_time: float | None = None
    opt_in: bool = False


@dataclass
class Job:
    id: str
    sample_name: str
    input_path: str
    output_dir: str
    status: str = "pending"  # "pending" | "running" | "completed" | "failed" | "cancelled"
    #: The layout of this record (``PIPELINE_LAYOUT``): the web refuses a job without it as one written before the
    #: five-step renumbering (decision 39).
    pipeline_layout: int = PIPELINE_LAYOUT
    #: The stages running now (stage ids, in the order they started): two at once while BGC Annotate and Chemical
    #: Structure run side by side (§5). A job that failed or was cancelled keeps the stages that were running when it
    #: stopped, so the page can say where it stopped; a completed job has none.
    running_stages: list[str] = field(default_factory=list)
    progress_percent: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    start_time: float | None = None
    end_time: float | None = None
    duration_str: str = ""
    error_message: str | None = None
    results_path: str | None = None
    tools: dict[str, ToolState] = field(default_factory=dict)
    logs: list[str] = field(default_factory=list)
    #: Problems a job survived (T116): it finished, but something its results should hold is
    #: missing or was not saved (a RAIChU diagram that exists and cannot be read, the run logs
    #: that could not be written to the results directory). A job whose step results did not
    #: reach the dataset is not "completed with warnings": it is ``failed`` with the reason.
    warnings: list[str] = field(default_factory=list)
    cancel_requested: bool = False
    #: Step 0 (Gene Prediction, opt-in, T553) as this job was asked for it: the strategy, how the host genome's models are had and the size limit
    #: (:meth:`~funsuite_bgc_np.server.gene_prediction_job.GenePredictionRequest.as_record`), or ``None`` when the launcher's box was not ticked. The web
    #: reads ``requested_stages`` of this record: a stage the job did not request is "not requested", never "waiting".
    gene_prediction: dict[str, Any] | None = None
    #: When each stage began (epoch seconds) and how long each stage that ended took (T122), by stage id: the stage's
    #: own time, for the stages whose cards share one process (``STAGE_TIMED_STAGES``). A stage that finished has a
    #: time and is not running; a stage the job stopped in has a time and stays in ``running_stages``.
    stage_started: dict[str, float] = field(default_factory=dict)
    stage_durations: dict[str, str] = field(default_factory=dict)
    #: The status level each stage ended with (T452), by stage id: the ``step_status`` its report records
    #: (:class:`~funsuite_bgc_np.consolidation.models.StepStatus`, as JSON), or ``failed`` with the reason when the step stopped before it
    #: wrote a report. A stage that has not ended has none; the web reads a stage without one as "not recorded".
    stage_status: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: The job's one stop switch (T266, T305): the BGC Annotate and Chemical Structure subprocesses run under it; a
    #: failure in either branch throws it, and so does a cancel (:data:`CANCELLED_REASON`). Each is a ``funsuite``
    #: command, so each gets :data:`~funsuite_bgc_np.reporting.FUNSUITE_COMMAND_GRACE_S` to stop the tools it runs.
    stop: ProcessStop = field(default_factory=lambda: ProcessStop(FUNSUITE_COMMAND_GRACE_S), repr=False, compare=False)

    def requested_stages(self) -> list[str]:
        """The opt-in stages this job was asked to run (a stage of :data:`OPT_IN_STAGES` is here only when its box was ticked): today Gene Prediction."""
        return [_GENE_PREDICTION] if self.gene_prediction is not None else []

    def close_stage(self, stage: str, now: float) -> None:
        """End the timing of ``stage`` at ``now`` (once: a stage already closed keeps its time)."""
        started = self.stage_started.get(stage)
        if started is not None and stage not in self.stage_durations:
            self.stage_durations[stage] = format_elapsed(now - started)

    def close_running_stages(self, now: float) -> None:
        """End the timing of every stage running at ``now`` (the job completed, failed or was cancelled)."""
        for stage in self.running_stages:
            self.close_stage(stage, now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "sample_name": self.sample_name,
            "input_path": self.input_path,
            "output_dir": self.output_dir,
            "status": self.status,
            "pipeline_layout": self.pipeline_layout,
            "running_stages": list(self.running_stages),
            "progress_percent": self.progress_percent,
            "created_at": self.created_at,
            "duration": self.duration_str,
            "error_message": self.error_message,
            "results_path": self.results_path,
            "warnings": list(self.warnings),
            "stage_durations": {stage: self.stage_durations[stage] for stage in STAGE_IDS if stage in self.stage_durations},
            "stage_status": {stage: self.stage_status[stage] for stage in STAGE_IDS if stage in self.stage_status},
            "gene_prediction": dict(self.gene_prediction) if self.gene_prediction is not None else None,
            "requested_stages": self.requested_stages(),
            "tools": [
                {
                    "id": t.id,
                    "name": t.name,
                    "stage": t.stage,
                    "status": t.status,
                    "duration": t.duration,
                    "outputArtifact": t.output_artifact,
                    "logSnippet": t.log_snippet,
                    "optIn": t.opt_in,
                }
                for t in self.tools.values()
            ],
            "total_logs": len(self.logs),
        }


class JobManager:
    """Thread-safe manager for tracking execution of pipeline jobs."""

    def __init__(self, max_logs: int = 5000) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, Job] = {}
        self._active_job_id: str | None = None
        self._max_logs = max_logs

    def create_job(
        self,
        job_id: str,
        sample_name: str,
        input_path: str,
        output_dir: str,
        gene_prediction: dict[str, Any] | None = None,
    ) -> Job:
        with self._lock:
            tools_map = {
                t["id"]: ToolState(
                    id=t["id"],
                    name=t["name"],
                    stage=t["stage"],
                    status="pending",
                    opt_in=bool(t.get("optIn", False)),
                )
                for t in ALL_PIPELINE_TOOLS
            }
            job = Job(
                id=job_id,
                sample_name=sample_name,
                input_path=input_path,
                output_dir=output_dir,
                tools=tools_map,
                gene_prediction=dict(gene_prediction) if gene_prediction is not None else None,
            )
            self._jobs[job_id] = job
            self._active_job_id = job_id
            return job

    def get_job(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def get_active_job(self) -> Job | None:
        with self._lock:
            if self._active_job_id:
                return self._jobs.get(self._active_job_id)
            # Fallback to most recent job
            if self._jobs:
                return list(self._jobs.values())[-1]
            return None

    def start_job(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job.status = "running"
                job.start_time = time.time()
                job.progress_percent = 5
                self.append_log_unlocked(job, f"Pipeline execution started for sample '{job.sample_name}'.")

    def complete_job(self, job_id: str, results_path: str | None = None) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job.status = "completed"
                job.progress_percent = 100
                job.end_time = time.time()
                # A completed job has no stage running: one the runner did not close ends here.
                job.close_running_stages(job.end_time)
                job.running_stages = []
                if job.start_time:
                    elapsed = int(job.end_time - job.start_time)
                    m, s = divmod(elapsed, 60)
                    job.duration_str = f"{m}m {s:02d}s"
                job.results_path = results_path
                outcome = (
                    f"completed with {len(job.warnings)} warning(s)" if job.warnings else "successfully completed"
                )
                self.append_log_unlocked(job, f"Pipeline {outcome}! Merged dataset at: {results_path}")

    def fail_job(self, job_id: str, error_message: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job.status = "failed"
                job.error_message = error_message
                job.end_time = time.time()
                # The stages that were running keep their place in `running_stages`: the page shows where the job stopped. Each of them
                # is `failed` in `stage_status` (T452) with the job's own error, unless its report already recorded a level.
                job.close_running_stages(job.end_time)
                for stage in job.running_stages:
                    job.stage_status.setdefault(stage, failed_status(error_message).model_dump(mode="json"))
                # A job that failed has no tool still running (T153): the one that was running when
                # it failed (a BiG-SCAPE run that exited non-zero) is `failed`, never left `running`
                # beside a failed job; its reason is the job's own error and log.
                for tool in job.tools.values():
                    if tool.status == "running":
                        self._update_tool_unlocked(tool, "failed", INTERRUPTED_SNIPPET)
                if job.start_time:
                    elapsed = int(job.end_time - job.start_time)
                    m, s = divmod(elapsed, 60)
                    job.duration_str = f"{m}m {s:02d}s"
                self.append_log_unlocked(job, f"ERROR: Pipeline execution failed: {error_message}")

    def add_warning(self, job_id: str, message: str) -> None:
        """Record ``message`` as a warning of the job (kept in its state, shown by the progress
        page) and append it to the job log. The same text twice is recorded once."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job and message not in job.warnings:
                job.warnings.append(message)
                self.append_log_unlocked(job, f"WARNING: {message}")

    def cancel_job(self, job_id: str) -> bool:
        """Cancel a job that is pending or running (``POST /api/pipeline/stop``; T305, decision 42).

        The job is ``cancelled`` at once and no step starts after this. Its stop switch is thrown: the BGC Annotate and
        Chemical Structure subprocesses that run are terminated now, with every tool they started, and their cards that
        were running say :data:`CANCELLED_SNIPPET` (status ``stopped``); a step that runs in this server's process (BGC
        Mining's tools, Chemical Classification, Bioactivity & Properties) ends first. This returns before the
        processes have ended: the worker reads the switch's reason and leaves the job cancelled."""
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job.status not in ("pending", "running"):
                return False
            job.cancel_requested = True
            job.status = "cancelled"
            job.end_time = time.time()
            job.close_running_stages(job.end_time)
            self.append_log_unlocked(job, "Pipeline cancellation requested by user.")
            running = job.stop.running
            in_process = "a step that runs in this server's process ends first, and no step starts after this."
            self.append_log_unlocked(
                job,
                f"Stopping the job's {running} running subprocess(es) now, with the tools they started; {in_process}"
                if running
                else in_process[0].upper() + in_process[1:],
            )
            for tool in job.tools.values():
                if tool.status == "running" and tool.stage in SUBPROCESS_STAGES and tool.stage in job.running_stages:
                    self._update_tool_unlocked(tool, "stopped", CANCELLED_SNIPPET)
            stop = job.stop
        stop.stop(CANCELLED_REASON, wait=False)
        return True

    def set_stage_running(self, job_id: str, stage: str, progress: int | None = None) -> None:
        """Mark ``stage`` running (from now, the first time) beside any stage already running (§5: BGC Annotate and Chemical
        Structure run at the same time), and raise the job's progress to ``progress``. A job that is no longer running
        (completed, failed, cancelled) keeps the stages it ended with: its worker may still be finishing a step."""
        self._check_stage(stage)
        with self._lock:
            job = self._jobs.get(job_id)
            if job and job.status in ("pending", "running"):
                if stage not in job.running_stages:
                    job.running_stages.append(stage)
                job.stage_started.setdefault(stage, time.time())
                self._raise_progress(job, progress)

    def set_stage_done(self, job_id: str, stage: str, progress: int | None = None, status: StepStatus | None = None) -> None:
        """Mark ``stage`` finished: it leaves ``running_stages`` with its time (T122), and the job's progress rises to
        ``progress``. A job that is no longer running keeps the stages it ended with (see :meth:`set_stage_running`).

        ``status`` (T452) is the level the step wrote in its report: it is kept as ``stage_status`` of the job; ``None`` records nothing
        (a step whose report holds none: the web says "not recorded", never "complete")."""
        self._check_stage(stage)
        with self._lock:
            job = self._jobs.get(job_id)
            if job and job.status in ("pending", "running"):
                job.close_stage(stage, time.time())
                job.running_stages = [running for running in job.running_stages if running != stage]
                if status is not None:
                    job.stage_status[stage] = status.model_dump(mode="json")
                self._raise_progress(job, progress)

    def set_stage_failed(self, job_id: str, stage: str, reason: str) -> None:
        """Record that ``stage`` stopped before it wrote its report (T452): its ``stage_status`` is ``failed`` with ``reason``, the text the
        step gave. The stage's time and place in ``running_stages`` are the job's own (a failed job keeps the stages it stopped in)."""
        self._check_stage(stage)
        with self._lock:
            job = self._jobs.get(job_id)
            if job and stage not in job.stage_status:
                job.stage_status[stage] = failed_status(reason).model_dump(mode="json")

    @staticmethod
    def _check_stage(stage: str) -> None:
        if stage not in STAGE_IDS:
            raise ValueError(f"unknown pipeline stage {stage!r}; the stages are {', '.join(STAGE_IDS)}")

    @staticmethod
    def _raise_progress(job: Job, progress: int | None) -> None:
        if progress is not None:
            job.progress_percent = min(100, max(job.progress_percent, progress))

    def update_tool_status(
        self,
        job_id: str,
        tool_id: str,
        status: str,
        snippet: str = "",
        artifact: str = "",
    ) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            tool = job.tools.get(tool_id)
            if not tool:
                return
            self._update_tool_unlocked(tool, status, snippet, artifact)

    @staticmethod
    def _update_tool_unlocked(tool: ToolState, status: str, snippet: str = "", artifact: str = "") -> None:
        now = time.time()
        if status == "running" and tool.start_time is None:
            tool.start_time = now
        elif (
            status in ("completed", "bypassed", "failed", "stopped")
            and tool.start_time
            and not tool.duration
            and tool.stage not in STAGE_TIMED_STAGES
        ):
            # The first end of a card that was timed on its own (T122): a later update of the
            # same card (its final status, its summary line) never re-times it, and the cards of
            # a stage that runs as one process (STAGE_TIMED_STAGES) have no time of their own.
            tool.duration = format_elapsed(now - tool.start_time)

        tool.status = status
        if snippet:
            tool.log_snippet = snippet
        if artifact:
            tool.output_artifact = artifact

    def append_log(self, job_id: str, line: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                self.append_log_unlocked(job, line)

    def append_log_unlocked(self, job: Job, line: str) -> None:
        timestamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
        formatted = f"[{timestamp}] {line.strip()}"
        job.logs.append(formatted)
        if len(job.logs) > self._max_logs:
            job.logs = job.logs[-self._max_logs :]

    def get_logs(self, job_id: str, offset: int = 0) -> list[str]:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return []
            if offset < 0 or offset >= len(job.logs):
                return []
            return job.logs[offset:]


# Singleton instance
global_job_manager = JobManager()

