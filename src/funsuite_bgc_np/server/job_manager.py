"""Thread-safe job manager for tracking FunSuite-BGC-NP pipeline executions."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from ..pipeline_steps import BGC_MINING, BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE


ALL_PIPELINE_TOOLS = [
    # Step 1
    {"id": "antismash", "name": "antiSMASH 8.0", "step": 1, "stageName": "Step 1: BGC Mining"},
    {"id": "fbgm", "name": "f-BGM (Deep Learning)", "step": 1, "stageName": "Step 1: BGC Mining"},
    {"id": "funbgcex", "name": "funbgcex (Domain-Less)", "step": 1, "stageName": "Step 1: BGC Mining"},
    # smips (upstream smips.pl on InterProScan 6 output, T35/T80) and cassis (upstream cassis.pl
    # once per anchor gene, T32/T33) run only with their inputs (T70): InterProScan installed on
    # the server or an uploaded TSV; anchor gene IDs or the anchors SMIPS lists in the same run.
    {"id": "smips", "name": "SMIPS (anchor genes from InterProScan domains)", "step": 1, "stageName": "Step 1: BGC Mining"},
    {"id": "cassis", "name": "CASSIS (cluster borders around anchor genes)", "step": 1, "stageName": "Step 1: BGC Mining"},
    # starfish (T30, single-genome scope): the upstream Gene Finder chain finds and classifies
    # candidate captains; element boundaries need other genomes and are never computed. Optional
    # in the launcher (T78); the pre-flight fails without its toolkit env (FUNSUITE_STARFISH_ENV).
    {"id": "starfish", "name": "starfish (candidate captains, one genome)", "step": 1, "stageName": "Step 1: BGC Mining"},
    # icsbgc (T36): every PF05141 anchor delimited by cassis.pl, or the anchor scan alone when the
    # launcher's toggle asks for it (T71); its card counts the loci per boundary_method.
    {"id": "icsbgc", "name": "icsBGC (PF05141 anchors; cassis.pl borders or anchor scan only)", "step": 1, "stageName": "Step 1: BGC Mining"},
    {"id": "consensus", "name": "FunSuite Consensus Merger (FunSuite heuristic)", "step": 1, "stageName": "Step 1: BGC Mining"},
    # The MIBiG DIAMOND search of `consolidate_sample` (T168; its name is `consolidation.etl.STAGE_MIBIG`,
    # so the job log and the card say the same) runs before BiG-SCAPE: each consolidation card is
    # `running` only while its own stage runs (T153), so a Step 1 card reads `running` as long as the
    # job is busy. CoreFinder stays right after BiG-SCAPE (a test pins it).
    {"id": "mibig_blast", "name": "MIBiG DIAMOND search (KnownClusterBlast scoring)", "step": 1, "stageName": "Step 1: BGC Mining"},
    {"id": "bigscape", "name": "BiG-SCAPE 2.0 (GCF Networks)", "step": 1, "stageName": "Step 1: BGC Mining"},
    {"id": "corefinder", "name": "CoreFinder (ESM-2/RoBERTa)", "step": 1, "stageName": "Step 1: BGC Mining"},
    # Step 2. The matcher's card carries its tool id `stachelhaus_nn` (T68); `maspr` names only the
    # upstream MASPR wrapper, which has no card: web jobs run the ensemble engine without it.
    # The card of the structure routing (T228, T233, T235). Its id stays `tractability`, the key the runner and its tests use;
    # the retired Tractability Gate gave it that name, and the card says the routes in plain words (decision D3).
    {"id": "tractability", "name": "Structure routing (FunSuite rule)", "step": 2, "stageName": "Step 2: Structure Prediction"},
    {"id": "stachelhaus_nn", "name": "Stachelhaus-NN (A-domain code matcher, FunSuite heuristic)", "step": 2, "stageName": "Step 2: Structure Prediction"},
    {"id": "ripp", "name": "Fungal RiPP Hunter (FunSuite heuristic)", "step": 2, "stageName": "Step 2: Structure Prediction"},
    {"id": "raichu", "name": "RAIChU Enzymatic Synthesis", "step": 2, "stageName": "Step 2: Structure Prediction"},
    {"id": "bgcmap", "name": "BGC-MAP Cross-Modal Match", "step": 2, "stageName": "Step 2: Structure Prediction"},
    # PARAS (T243, opt-in): upstream's standard PARAS model as a fourth A-domain predictor, run locally in funsuite-paras;
    # its card is `bypassed` ("not requested") unless the launcher's box was ticked (no card may claim it ran, T11).
    {"id": "paras", "name": "PARAS (A-domain substrates, local; optional)", "step": 2, "stageName": "Step 2: Structure Prediction", "optIn": True},
    # Step 3
    {"id": "bgcmac", "name": "BGC-MAC (Biosynthetic Ensemble)", "step": 3, "stageName": "Step 3: Chemical Classification"},
    # NPClassifier (T38, T191): upstream NP-Classifier run locally in funsuite-npclassifier on every
    # unique Step 2 SMILES (no service, no network); a failed or skipped run leaves the
    # npclassifier_* fields null (see metadata.npclassifier_warnings).
    {"id": "npclassifier", "name": "NPClassifier (upstream, local)", "step": 3, "stageName": "Step 3: Chemical Classification"},
    # ClassyFire (T39): REST entity lookup by RDKit InChIKey (Fiehn HTTPS mirror, then the Wishart
    # origin, then a query submission) once per unique Step 2 SMILES; a missing or failed answer
    # leaves the classyfire_* fields null (see metadata.classyfire_warnings).
    {"id": "classyfire", "name": "ClassyFire (ChemOnt REST service)", "step": 3, "stageName": "Step 3: Chemical Classification"},
    # CHAMOIS (T51, opt-in since T101): ChemOnt classes predicted from the genes of each region
    # GenBank by the upstream `chamois predict --cds`, run locally; its card is `bypassed`
    # ("not requested") unless the launcher's box was ticked (no card may claim it ran, T11).
    {"id": "chamois", "name": "CHAMOIS (ChemOnt classes from the BGC genes, local; optional)", "step": 3, "stageName": "Step 3: Chemical Classification", "optIn": True},
    # Step 4: PIKAChU (molecular weight from the predicted SMILES) and ADMET-AI (T40: the upstream
    # admet_predict command, RDKit physicochemical block + TDC ADMET endpoints per unique SMILES).
    # Deep-PK (T91, opt-in since T95) sends the SMILES to an external server, so its card is
    # `bypassed` ("not requested") unless the launcher's box was ticked; no card may claim it ran
    # when it did not (T11).
    {"id": "pikachu", "name": "PIKAChU (molecular weight from SMILES)", "step": 4, "stageName": "Step 4: Bioactivity & Properties"},
    {"id": "admet_ai", "name": "ADMET-AI (physicochemical & ADMET endpoints from SMILES)", "step": 4, "stageName": "Step 4: Bioactivity & Properties"},
    {"id": "deeppk", "name": "Deep-PK (pharmacokinetics & toxicity, external server; optional)", "step": 4, "stageName": "Step 4: Bioactivity & Properties", "optIn": True},
]


#: The four stages of a web job, as the progress page names them (T122: the page keeps no list of
#: its own). ``alsoRuns`` names what the stage runs without a card of its own, so the stage's
#: description is everything the runner runs: the tools of ``ALL_PIPELINE_TOOLS`` plus these.
PIPELINE_STEPS = [
    {"step": 1, "title": "BGC Mining & Mobilome", "badge": "Step 1", "alsoRuns": []},
    {"step": 2, "title": "Chemical Structure Prediction", "badge": "Step 2", "alsoRuns": []},
    {
        "step": 3,
        "title": "Chemical Classification",
        "badge": "Step 3",
        "alsoRuns": ["MIBiG-hit class", "FunSuite rule class"],
    },
    {"step": 4, "title": "Bioactivity & Properties", "badge": "Step 4", "alsoRuns": []},
]

#: The stage of ``PIPELINE_STEPS`` (the job record's ``step``) that runs each pipeline step (T251). The job
#: record and the progress page keep their four stages, numbered as the page shows them, until T253
#: names them by step id (``docs/pipeline_five_steps.md`` §3.7); the runner reaches them only through this.
JOB_STAGE_OF_STEP = {BGC_MINING: 1, CHEMICAL_STRUCTURE: 2, CHEMICAL_CLASSIFICATION: 3, BIOACTIVITY_PROPERTIES: 4}

#: What a card says when its job failed while it was running (:meth:`JobManager.fail_job`).
INTERRUPTED_SNIPPET = "Stopped: the job failed while this tool was running; the reason is in the log below"

#: Stages that run as ONE process or call (Step 2: ``funsuite chemical-structure``; Steps 3 and 4: one
#: ``process_sample`` call each). Their cards start and end together, so a card's own duration
#: would be the stage's, repeated on every card: they get none, and ``Job.step_durations`` carries
#: the stage's. Step 1 runs its mining tools one after another and each one is timed.
STAGE_TIMED_STEPS = frozenset({2, 3, 4})


def pipeline_catalogue() -> dict[str, Any]:
    """The cards and stages every web job has, for ``GET /api/pipeline/tools``: what the progress
    page shows before a job exists, from the list the job itself is built from."""
    return {
        "tools": [dict(tool) for tool in ALL_PIPELINE_TOOLS],
        "steps": [{**step, "alsoRuns": list(step["alsoRuns"])} for step in PIPELINE_STEPS],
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
    step: int
    stageName: str
    status: str = "pending"  # "pending" | "running" | "completed" | "bypassed" | "failed"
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
    current_step: int = 1
    progress_percent: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    start_time: float | None = None
    end_time: float | None = None
    duration_str: str = ""
    error_message: str | None = None
    results_path: str | None = None
    tools: dict[str, ToolState] = field(default_factory=dict)
    logs: list[str] = field(default_factory=list)
    #: Problems a job survived (T116): it finished, but something its results should hold is
    #: missing or was not saved (a RAIChU diagram that exists and cannot be read, the run logs
    #: that could not be written to the results directory). A job whose Step 2-4 results did not
    #: reach the dataset is not "completed with warnings": it is ``failed`` with the reason.
    warnings: list[str] = field(default_factory=list)
    cancel_requested: bool = False
    #: When each stage began (epoch seconds) and how long each finished stage took (T122): the
    #: stage's own time, for the stages whose cards share one process (``STAGE_TIMED_STEPS``).
    step_started: dict[int, float] = field(default_factory=dict)
    step_durations: dict[int, str] = field(default_factory=dict)

    def close_step(self, now: float) -> None:
        """End the timing of the current stage at ``now`` (once: a stage already closed keeps its time)."""
        started = self.step_started.get(self.current_step)
        if started is not None and self.current_step not in self.step_durations:
            self.step_durations[self.current_step] = format_elapsed(now - started)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "sample_name": self.sample_name,
            "input_path": self.input_path,
            "output_dir": self.output_dir,
            "status": self.status,
            "current_step": self.current_step,
            "progress_percent": self.progress_percent,
            "created_at": self.created_at,
            "duration": self.duration_str,
            "error_message": self.error_message,
            "results_path": self.results_path,
            "warnings": list(self.warnings),
            "step_durations": {str(step): text for step, text in sorted(self.step_durations.items())},
            "tools": [
                {
                    "id": t.id,
                    "name": t.name,
                    "step": t.step,
                    "stageName": t.stageName,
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
    ) -> Job:
        with self._lock:
            tools_map = {
                t["id"]: ToolState(
                    id=t["id"],
                    name=t["name"],
                    step=t["step"],
                    stageName=t["stageName"],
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
                job.current_step = 1
                job.step_started[1] = job.start_time
                job.progress_percent = 5
                self.append_log_unlocked(job, f"Pipeline execution started for sample '{job.sample_name}'.")

    def complete_job(self, job_id: str, results_path: str | None = None) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job.status = "completed"
                job.current_step = 4
                job.progress_percent = 100
                job.end_time = time.time()
                job.close_step(job.end_time)
                if job.start_time:
                    elapsed = int(job.end_time - job.start_time)
                    m, s = divmod(elapsed, 60)
                    job.duration_str = f"{m}m {s:02d}s"
                job.results_path = results_path
                outcome = (
                    f"completed with {len(job.warnings)} warning(s)" if job.warnings else "successfully completed"
                )
                self.append_log_unlocked(job, f"Pipeline {outcome}! Results consolidated at: {results_path}")

    def fail_job(self, job_id: str, error_message: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job.status = "failed"
                job.error_message = error_message
                job.end_time = time.time()
                job.close_step(job.end_time)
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
        with self._lock:
            job = self._jobs.get(job_id)
            if job and job.status in ("pending", "running"):
                job.cancel_requested = True
                job.status = "cancelled"
                job.end_time = time.time()
                job.close_step(job.end_time)
                self.append_log_unlocked(job, "Pipeline cancellation requested by user.")
                return True
            return False

    def set_current_step(self, job_id: str, step: int, progress: int) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                if step != job.current_step:
                    # The stage that was running ends where the next one begins (T122).
                    now = time.time()
                    job.close_step(now)
                    job.step_started[step] = now
                job.current_step = step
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
            status in ("completed", "bypassed", "failed")
            and tool.start_time
            and not tool.duration
            and tool.step not in STAGE_TIMED_STEPS
        ):
            # The first end of a card that was timed on its own (T122): a later update of the
            # same card (its final status, its summary line) never re-times it, and the cards of
            # a stage that runs as one process (STAGE_TIMED_STEPS) have no time of their own.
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
        timestamp = datetime.now(UTC).strftime("%H:%M:%S")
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

