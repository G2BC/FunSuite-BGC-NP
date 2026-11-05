"""BGC Annotate (Step 2): the animal / human-track virulence classifier FunVFPred, default but host-gated, E5 until locally calibrated (T683; spec
``docs/bgc_annotate.md`` §3, §5, §8 and §32.15; board decision 79, T677 D2, D3 = B and D4).

The annotator ``funvfpred`` runs FunVFPred (Kaur & Acharya, *iScience* 29(9):117217, 2026, doi:10.1016/j.isci.2026.117217;
:mod:`funsuite_bgc_np.funvfpred`) on the proteins of the consolidated BGCs (and, with Step 0, of every gene Step 0 kept) and writes one
``virulence_prediction`` row for each: a random forest's call of *virulence factor* or *not*, from the amino-acid composition, a dipeptide deviation and the UniRep
embedding of the protein. It is the only predictor FunSuite wraps with human-pathogen training material, and it is still one step removed from the organisms it is
asked about, so its row is *evidence* of a candidate, never a finding, and never a role:

* **Host-gated (T677 D2).** It runs only under ``host_context`` ``animal`` (humans included) or ``both``. Under ``plant`` or ``unknown`` it does not run, the tool
  run is ``not_requested`` with :func:`~funsuite_bgc_np.host_context.host_gate_reason`'s words (``host context is plant; FunVFPred's positive class (a
  virulence factor of an animal or human pathogen) does not occur in this input``; under ``unknown``: ``host context undeclared (...)``) and no row is written.
  The sentence is recorded in every such run on purpose: the absence is stated, not silent. **The pre-flight verifies the tool only under a host context that runs
  it** (:meth:`Funvfpred.required_tools_for`, asked by the CLI, the web job and the Snakemake gate with their own host context), so a run that declares none, such as
  the curated-Starship batch, needs neither FunVFPred nor its environment installed.
* **E5 until locally calibrated (T677 D3 = B).** ``level_hint`` is ``E5``: recorded, visible, informing no level and no role (the type is in the policies'
  ``never_informs_level`` and capped at E5 by P3). Reconciliation (P19) raises it with no further decision to the level of the measured constant of
  ``policies.P19.classifier_calibration`` for ``virulence_prediction`` and the animal track once T688 measures one (measurement 3: FunVFPred on *A. fumigatus*
  against the 67 tested negatives of PHI-base, precision at fixed recall, MCC and PR-AUC) **and** records the measurements ``release_gate.classifier_requires`` names;
  that rise is the policies' data, never this module's. While it holds, every row says ``locally_calibrated: false`` and :func:`level_cap_problem` refuses a row
  above E5.
* **A weak prior, stated in every row.** FunVFPred was trained on *Candida* (Saccharomycotina) and independently evaluated on one Pezizomycotina species, *A.
  fumigatus*, on 73 + 73 balanced proteins (accuracy 0.625 to 0.6875, MCC 0.38 to 0.48 across its feature sets, Table 5 of the paper). Its forest was trained at a
  1:1 class ratio on 616 virulence factors against 57,841 proteins (about 1 in 94 before balancing): its ``predict_proba`` is **not** a probability at natural
  prevalence, and the forest has no decision threshold of its own but the larger of the two classes. The rows say so (``trained_at_class_ratio``).
* **A row for every protein in scope.** FunVFPred is not a secretome predictor. The secretion class of the gene (T481, T681) decides how strong the evidence is, in
  reconciliation; it never decides whether the row exists (``input_not_filtered_to_secretome``). A protein the UniRep tokenizer cannot read (a character outside
  its vocabulary, or no residue) gets a ``not_assessed`` row with the reason, never a score on an altered sequence.
* **Correlated with two other sources.** The authors drew their positives from DFVF, Victors and PHI-base, the database the ``phibase`` annotator reads, and their
  amino-acid composition features contain the cysteine and charged-residue fractions the size / cysteine / charge heuristic of the secretome gate reads. A row
  therefore carries ``correlated_with: [phibase, sscp_features]`` and reconciliation (P19, T686) counts a FunVFPred call and a PHI-base hit on the same protein, or
  a size / cysteine / charge observation, as one support, never two.

**The row.** ``method`` ``upstream:funvfpred@1909ded`` (the commit; the repository has no version), evidence class ``ml_prediction``, ``feature_id``
``virulent`` / ``non_virulent`` / ``not_assessed``, ``feature_label`` upstream's own label (``Virulent`` / ``Non-Virulent``), ``score`` the forest's probability of
the **virulent** class whatever the call, ``polarity`` ``positive`` for a virulent call and ``none`` otherwise (the qualifier P19 reads), ``track`` ``animal``,
and the card's qualifiers: ``training_clade``, ``evaluated_on``, ``locally_calibrated`` and the probabilities of both classes.

The chunks run through the runner's per-key cache (50 proteins a chunk, one CPU each: the UniRep recurrence is sequential and does not use more than one thread
well, so chunks run side by side; about 7 ms a residue per CPU). Each chunk keeps the driver's whole answer in ``raw/funvfpred/<chunk>/funvfpred_answer.json``; a new
reading (the rows version, the host context of an animal run turned ``both``) re-reads those answers and runs no model (:meth:`Funvfpred.reread`).
"""

from __future__ import annotations

import json
import shutil
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from .. import funvfpred as fv
from ..annotation_contract import vocabulary
from ..consolidation.models import AnnotationDatabase
from ..defaults import TOOL_DEFAULTS
from ..host_context import DEFAULT_HOST_CONTEXT, host_context_of, host_gate_reason
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    ToolRunDescription,
    register_annotator,
)

#: The annotator's id (spec §8), the tool its rows carry and the feature type it writes.
ANNOTATOR = "funvfpred"
TOOL = fv.FUNVFPRED_TOOL
VIRULENCE_PREDICTION = "virulence_prediction"
#: The version of the row rules below: in the reading key, so a change re-reads every cached chunk.
ROWS_VERSION = "1"
#: The level a row starts at (T677 D3 = B): the cap ``policies.caps`` states for ``virulence_prediction`` (P3, ``max: E5``; a test keeps the two equal), which is also
#: what :func:`level_cap_problem` holds a row to while it is not locally calibrated.
STARTING_CAP = "E5"
LEVEL_HINT = STARTING_CAP
LEVEL_ORDER = ("E1", "E2", "E3", "E4", "E5")
LEVEL_RULE = (
    "E5: a virulence classifier trained on Candida (Saccharomycotina) and evaluated on one Pezizomycotina species is evidence of a candidate only (spec §5, P3, T677 D3 = B); "
    "reconciliation may raise it only to the level T688's measured constants give, once they exist; it never informs a level and never sets a role"
)
#: The host track FunVFPred's positive class belongs to (T677 D2): a virulence factor of an animal (human) pathogen.
HOST_TRACK = "animal"
#: What the host gate names as the thing that does not occur (``host_gate_reason``'s ``what``).
GATE_WHAT = "FunVFPred's positive class (a virulence factor of an animal or human pathogen)"
#: The qualifier P19 reads to tie this row to the sources it is not independent of: PHI-base (the annotator ``phibase``; the authors' positives come from PHI-base,
#: Victors and DFVF) and the size / cysteine / charge heuristic (the amino-acid composition holds the cysteine and charged-residue fractions).
CORRELATED_WITH: tuple[str, ...] = ("phibase", "sscp_features")
CORRELATION_REASON = (
    "the positives of the training set come from DFVF, Victors and PHI-base (the database of the phibase annotator), and the amino-acid-composition features contain the "
    "cysteine and charged-residue fractions of the size / cysteine / charge heuristic"
)
PROBABILITY_BASIS = (
    "RandomForestClassifier.predict_proba of the 100-tree forest FunVFPred releases (the mean of the trees' class fractions); the forest was trained on a balanced 1:1 set, "
    "so it is not a probability at natural prevalence"
)
TRAINED_AT_CLASS_RATIO = "1:1 (the 57,841 putatively non-virulent proteins were randomly undersampled to balance the 616 virulence factors)"
#: The file a chunk keeps and :meth:`Funvfpred.reread` reads again: the driver's whole answer for the chunk's proteins.
ANSWER_FILE = "funvfpred_answer.json"
DATABASE_NAME = "FunVFPred random forest and UniRep babbler-1900 weights"
FEATURE_IDS = {"virulent": "virulent", "non_virulent": "non_virulent", "not_assessed": "not_assessed"}


def _evidence_class() -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[VIRULENCE_PREDICTION].emitters if e.annotator == ANNOTATOR)


def options() -> dict[str, Any]:
    """The constants of every run (``TOOL_DEFAULTS["funvfpred"]``, a constant of the code), a copy."""
    return dict(TOOL_DEFAULTS["funvfpred"])


def gate_reason(host_context: str) -> str | None:
    """Why FunVFPred does not run under ``host_context`` (``None``: it does): :func:`~funsuite_bgc_np.host_context.host_gate_reason` for the animal track."""
    return host_gate_reason(host_context, (HOST_TRACK,), GATE_WHAT)


def level_cap_problem(row: Mapping[str, Any]) -> str | None:
    """Why ``row`` breaks the starting cap of its feature type (``None``: it does not): while ``locally_calibrated`` is false a ``virulence_prediction`` row is never above
    E5 (T683 acceptance; T677 D3 = B). The contract test asserts it for every row and on a row that breaks it."""
    qualifiers = row.get("qualifiers") or {}
    level = row.get("level_hint")
    if level not in LEVEL_ORDER:
        return f"level_hint {level!r} is not a level"
    if not qualifiers.get("locally_calibrated") and LEVEL_ORDER.index(level) < LEVEL_ORDER.index(STARTING_CAP):
        return f"level_hint {level} is above {STARTING_CAP} while locally_calibrated is false"
    return None


def protein_row(call: fv.FunvfpredCall, host_context: str) -> dict[str, Any]:
    """The ``virulence_prediction`` row of one protein from the driver's answer for it."""
    if call.skipped is not None:
        key, label, polarity, score = "not_assessed", f"Not assessed: {call.skipped}", "none", None
    elif call.virulent:
        key, label, polarity, score = "virulent", str(call.label), "positive", call.probability_virulent
    else:
        key, label, polarity, score = "non_virulent", str(call.label), "none", call.probability_virulent
    qualifiers = {
        "prediction": call.label,
        "called_virulent": call.virulent,
        "probability_virulent": call.probability_virulent,
        "probability_non_virulent": call.probability_non_virulent,
        "score_class": "virulent",
        "probability_basis": PROBABILITY_BASIS,
        "trained_at_class_ratio": TRAINED_AT_CLASS_RATIO,
        "polarity": polarity,
        "track": HOST_TRACK,
        "host_context": host_context,
        "correlated_with": list(CORRELATED_WITH),
        "correlation_reason": CORRELATION_REASON,
        "training_clade": fv.TRAINING_CLADE,
        "training_sources": list(fv.TRAINING_SOURCES),
        "evaluated_on": fv.EVALUATED_ON,
        "paper_evaluation": dict(fv.PAPER_EVALUATION),
        "locally_calibrated": False,
        "training_overlap_unmeasured": True,
        "input_not_filtered_to_secretome": True,
        "length": call.length,
        "unirep_truncated": call.unirep_truncated,
        "not_assessed_reason": call.skipped,
        "model": fv.MODEL_NAME,
        "model_version": f"FunVFPred commit {fv.FUNVFPRED_COMMIT[:10]}",
        "level_rule": LEVEL_RULE,
    }
    row = {
        "tool": TOOL,
        "tool_version": fv.FUNVFPRED_VERSION,
        "method": fv.funvfpred_method(),
        "db_name": DATABASE_NAME,
        "db_version": f"code {fv.FUNVFPRED_COMMIT[:10]}; forest FunVFPred-GUI {fv.FUNVFPRED_GUI_COMMIT[:10]}",
        "feature_type": VIRULENCE_PREDICTION,
        "feature_id": FEATURE_IDS[key],
        "feature_label": label,
        "q_start": None,
        "q_end": None,
        "score": score,
        "score_kind": "probability" if score is not None else None,
        "evalue": None,
        "identity": None,
        "q_coverage": None,
        "t_coverage": None,
        "evidence_class": _evidence_class(),
        "level_hint": LEVEL_HINT,
        "qualifiers": qualifiers,
    }
    problem = level_cap_problem(row)
    if problem is not None:
        raise fv.FunvfpredError(f"{call.identifier}: {problem}")
    return row


def rows_from_calls(calls: Sequence[fv.FunvfpredCall], host_context: str) -> dict[str, list[dict[str, Any]]]:
    """One row per protein, by the identifier the driver answered (the sequence key)."""
    return {call.identifier: [protein_row(call, host_context)] for call in calls}


def call_entry(call: fv.FunvfpredCall) -> dict[str, Any]:
    """The driver's entry of ``call``, as the chunk keeps it (the inverse of :func:`~funsuite_bgc_np.funvfpred.parse_call`)."""
    return {
        "id": call.identifier,
        "length": call.length,
        "unirep_truncated": call.unirep_truncated,
        "label": call.label,
        "probability_virulent": call.probability_virulent,
        "probability_non_virulent": call.probability_non_virulent,
        "skipped": call.skipped,
    }


def database_record() -> AnnotationDatabase:
    """The models a run records (spec §3.4): the pinned commits and the sha256 of the files table every file of which is pinned in it."""
    return AnnotationDatabase(
        name=DATABASE_NAME,
        version=f"{fv.FUNVFPRED_VERSION} (code commit {fv.FUNVFPRED_COMMIT[:10]}, forest from FunVFPred-GUI {fv.FUNVFPRED_GUI_COMMIT[:10]})",
        sha256=fv.files_table_sha256(),
        version_source="pinned",
    )


def run_parameters(gate: str | None) -> dict[str, Any]:
    """What decides the tool run, which makes the cache key: the pinned commits and files (the forest's and the UniRep weights' sha256), the options, and whether the host
    gate stopped it. The host context itself is not here (an animal and a both run share the same models and the same answers); a gated run is a different key."""
    pinned = fv.pinned_files()
    return {
        **options(),
        "funvfpred_commit": fv.FUNVFPRED_COMMIT,
        "forest_sha256": pinned[fv.MODEL_FILE][1],
        "unirep_weights_sha256": pinned[fv.UNIREP_WEIGHTS][1],
        "files_table_sha256": fv.files_table_sha256(),
        "host_gate": gate,
    }


def reading_parameters(host_context: str) -> dict[str, Any]:
    """What decides only how the answers are read into rows (the reading key): the rows version, the level, the correlation, the host context and the paper's figures."""
    return {
        "rows_version": ROWS_VERSION,
        "level_hint": LEVEL_HINT,
        "correlated_with": list(CORRELATED_WITH),
        "paper_evaluation": dict(fv.PAPER_EVALUATION),
        "host_context": host_context,
    }


@register_annotator
class Funvfpred(Annotator):
    """``funvfpred`` (T683, spec §8 and §32.15): FunVFPred on every protein in scope, animal track only, E5 until locally calibrated."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = (fv.TOOL,)  # the pinned files of funsuite setup --tools funvfpred and its helper environment (python, PyTorch, scikit-learn, TAPE)
    chunk_size = 50
    cpus_per_chunk = 1  # the UniRep recurrence is sequential: one thread per chunk, chunks side by side (3 threads gave 1.7 times the speed of 1)
    #: The launcher of the driver (a test replaces it).
    driver_class = fv.FunvfpredDriver

    @classmethod
    def required_tools_for(cls, input_from_step: str | None, host_context: str | None = None) -> tuple[str, ...]:
        """FunVFPred's files and environment are verified only under a host context that runs it (``animal`` or ``both``); under ``plant`` or ``unknown`` the annotator
        runs nothing (:func:`gate_reason`), so a host that never installed them runs a sample that declares none (T683). ``None``: the caller names no host."""
        return () if host_context is not None and gate_reason(host_context) is not None else cls.required_tools

    @classmethod
    def host_gate_note(cls, host_context: str) -> str | None:
        return gate_reason(host_context)

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seconds = 0.0
        self._scored = 0
        self._reports: list[dict[str, Any]] = []

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        host = host_context_of(context.options)
        gate = gate_reason(host)
        with self._lock:
            self._seconds, self._scored, self._reports = 0.0, 0, []
        if gate is not None:
            context.log(f"{ANNOTATOR}: not run, {gate}")
            return AnnotatorDescription(
                tool_version=fv.FUNVFPRED_VERSION,
                version_source="pinned",
                parameters=run_parameters(gate),
                reading_parameters=reading_parameters(host),
                tool_runs=(ToolRunDescription(tool=TOOL, not_run_reason=gate),),
                summary=base_summary(host, gate),
            )
        problems = fv.missing_funvfpred_assets()
        if problems:
            raise fv.FunvfpredError(problems[0])
        context.log(
            f"{ANNOTATOR}: FunVFPred {fv.FUNVFPRED_VERSION} (random forest of 100 trees on AAC + DDE + UniRep), host context {host}; one row for each of the "
            f"{len(context.proteins)} protein(s), E5 until locally calibrated (trained on Candida, evaluated on A. fumigatus)"
        )
        return AnnotatorDescription(
            tool_version=fv.FUNVFPRED_VERSION,
            version_source="pinned",
            databases=(database_record(),),
            parameters=run_parameters(None),
            reading_parameters=reading_parameters(host),
            command=(fv.FUNVFPRED_DRIVER_NAME, "<request.json>", "<response.json>"),
            summary=base_summary(host, None),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        host = host_context_of(context.options)
        if gate_reason(host) is not None or not proteins:
            return {protein.seq_key: [] for protein in proteins}
        driver = self.driver_class(threads=context.cpus, time_limit=context.limit, on_line=context.log)
        started = time.monotonic()
        calls = driver.predict([(p.seq_key, p.translation) for p in proteins])
        (workdir / ANSWER_FILE).write_text(
            json.dumps({"version": 1, "report": driver.report, "proteins": [call_entry(call) for call in calls]}, sort_keys=True) + "\n", encoding="utf-8"
        )
        with self._lock:
            self._seconds += time.monotonic() - started
            self._scored += len(proteins)
            self._reports.append(dict(driver.report))
        rows = rows_from_calls(calls, host)
        return {protein.seq_key: rows[protein.seq_key] for protein in proteins}

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        host = host_context_of(context.options)
        if gate_reason(host) is not None:
            return {protein.seq_key: [] for protein in proteins}
        try:
            answer = json.loads((raw_dir / ANSWER_FILE).read_text(encoding="utf-8"))
            calls = [fv.parse_call(entry) for entry in answer["proteins"]]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise fv.FunvfpredError(f"the kept FunVFPred answer of {raw_dir} is unreadable: {exc}") from exc
        rows = rows_from_calls(calls, host)
        missing = [p.seq_key for p in proteins if p.seq_key not in rows]
        if missing:
            raise fv.FunvfpredError(f"the kept FunVFPred answer of {raw_dir} has no entry for {len(missing)} protein(s), e.g. {missing[0]}")
        return {protein.seq_key: rows[protein.seq_key] for protein in proteins}

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        host = host_context_of(context.options)
        gate = gate_reason(host)
        with self._lock:
            seconds, scored, reports = self._seconds, self._scored, list(self._reports)
        summary = base_summary(host, gate)
        if gate is None:
            summary.update(summarize(rows, context.proteins))
            summary["tool"] = {
                "version": fv.FUNVFPRED_VERSION,
                "commit": fv.FUNVFPRED_COMMIT,
                "torch": reports[-1].get("torch") if reports else None,
                "proteins_run_now": scored,
                "proteins_from_cache": len(context.proteins) - scored,
                "driver_runs_now": len(reports),
                "wall_time_s": round(seconds, 3),
            }
            context.log(
                f"{ANNOTATOR}: {summary['proteins']['called_virulent']} of {summary['proteins']['in_scope']} protein(s) called virulent "
                f"({summary['proteins']['non_virulent']} non-virulent, {summary['proteins']['not_assessed']} not assessed); {scored} protein(s) run now"
            )
        return replace(description, summary=summary)


def base_summary(host_context: str, gate: str | None) -> dict[str, Any]:
    """What a run states whether or not FunVFPred ran: the host context, why it did not run, the level and the caveats."""
    return {
        "host_context": host_context,
        "ran": gate is None,
        "host_gate_reason": gate,
        "host_track": HOST_TRACK,
        "level_hint": LEVEL_HINT,
        "level_rule": LEVEL_RULE,
        "locally_calibrated": False,
        "training_clade": fv.TRAINING_CLADE,
        "evaluated_on": fv.EVALUATED_ON,
        "paper_evaluation": dict(fv.PAPER_EVALUATION),
        "trained_at_class_ratio": TRAINED_AT_CLASS_RATIO,
        "training_overlap_unmeasured": True,
        "correlated_with": list(CORRELATED_WITH),
        "correlation_reason": CORRELATION_REASON,
        "input_not_filtered_to_secretome": True,
        "rows_version": ROWS_VERSION,
    }


def summarize(rows: Mapping[str, Sequence[Mapping[str, Any]]], proteins: Mapping[str, ProteinInput]) -> dict[str, Any]:
    """``metadata.annotator_summaries.funvfpred``: the proteins and genes by FunVFPred's call (a protein is counted once, a gene once per row)."""
    by_prediction: dict[str, int] = {}
    genes_by_prediction: dict[str, int] = {}
    virulent = non = unassessed = gene_rows = 0
    reasons: dict[str, int] = {}
    for key, protein_rows_ in rows.items():
        if key not in proteins:
            continue
        tags = len(proteins[key].locus_tags)
        for row in protein_rows_:
            label = str(row["feature_id"])
            by_prediction[label] = by_prediction.get(label, 0) + 1
            genes_by_prediction[label] = genes_by_prediction.get(label, 0) + tags
            gene_rows += tags
            if label == "not_assessed":
                unassessed += 1
                reason = str(row["qualifiers"].get("not_assessed_reason") or "")
                reasons[reason] = reasons.get(reason, 0) + 1
            elif label == "virulent":
                virulent += 1
            else:
                non += 1
    return {
        "proteins": {"in_scope": len(proteins), "called_virulent": virulent, "non_virulent": non, "not_assessed": unassessed},
        "genes": len({tag for protein in proteins.values() for tag in protein.locus_tags}),
        "by_prediction": dict(sorted(by_prediction.items())),
        "genes_by_prediction": dict(sorted(genes_by_prediction.items())),
        "not_assessed_reasons": dict(sorted(reasons.items())),
        "rows": {"gene_rows": gene_rows},
    }


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite funvfpred`)

#: The table `funsuite funvfpred` writes: one line per protein, the query first.
STANDALONE_TABLE = "funvfpred.tsv"
STANDALONE_RECORD = "funvfpred.json"
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "prediction",
    "probability_virulent",
    "probability_non_virulent",
    "length",
    "unirep_truncated",
    "not_assessed_reason",
    "level_hint",
)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ";".join(str(item) for item in value)
    return str(value).replace("\t", " ").replace("\n", " ")


def run_funvfpred_command(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    threads: int,
    limit: Any,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
    driver: fv.FunvfpredDriver | None = None,
) -> dict[str, Any]:
    """``funsuite funvfpred``: score ``proteins`` and write :data:`STANDALONE_TABLE`, :data:`STANDALONE_RECORD` and the driver's whole answer (``raw/``) in ``out_dir``. The values are
    the annotator's rows; the host gate is the annotator's, not the command's (a person who runs the tool asked for it, and the record says so). ``identities`` maps a query (a
    sequence key) to its locus tags and BGC ids, for a sample's BGC proteins. Returns the record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    raw.mkdir()
    driver = driver or fv.FunvfpredDriver(threads=threads, time_limit=limit)
    started = time.monotonic()
    calls = driver.predict(list(proteins))
    seconds = round(time.monotonic() - started, 3)
    (raw / ANSWER_FILE).write_text(json.dumps({"version": 1, "report": driver.report, "proteins": [call_entry(call) for call in calls]}, sort_keys=True) + "\n", encoding="utf-8")
    lines = ["\t".join(STANDALONE_COLUMNS)]
    counts: dict[str, int] = {}
    for call in calls:
        row = protein_row(call, DEFAULT_HOST_CONTEXT)
        tags, bgcs = (identities or {}).get(call.identifier, ((), ()))
        values = {
            "query": call.identifier,
            "locus_tags": list(tags),
            "bgc_ids": list(bgcs),
            "prediction": call.label if call.skipped is None else "not assessed",
            "probability_virulent": call.probability_virulent,
            "probability_non_virulent": call.probability_non_virulent,
            "length": call.length,
            "unirep_truncated": call.unirep_truncated,
            "not_assessed_reason": call.skipped,
            "level_hint": row["level_hint"],
        }
        counts[row["feature_id"]] = counts.get(row["feature_id"], 0) + 1
        lines.append("\t".join(_cell(values[column]) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    record = {
        "tool": TOOL,
        "tool_version": fv.FUNVFPRED_VERSION,
        "method": fv.funvfpred_method(),
        "commit": fv.FUNVFPRED_COMMIT,
        "gui_commit": fv.FUNVFPRED_GUI_COMMIT,
        "paper": f"doi:{fv.FUNVFPRED_PAPER_DOI}",
        "options": options(),
        "queries": len(proteins),
        "by_prediction": dict(sorted(counts.items())),
        "queries_called_virulent": counts.get("virulent", 0),
        "training_clade": fv.TRAINING_CLADE,
        "evaluated_on": fv.EVALUATED_ON,
        "paper_evaluation": dict(fv.PAPER_EVALUATION),
        "trained_at_class_ratio": TRAINED_AT_CLASS_RATIO,
        "probability_basis": PROBABILITY_BASIS,
        "locally_calibrated": False,
        "training_overlap_unmeasured": True,
        "correlated_with": list(CORRELATED_WITH),
        "host_gate": "not applied by the standalone command: FunVFPred's positive class occurs in animal- and human-pathogen input (host_context animal or both); "
        "a call on any other input is uncalibrated",
        "input_not_filtered_to_secretome": True,
        "level_hint": LEVEL_HINT,
        "driver": dict(driver.report),
        "wall_time_s": seconds,
        "table": STANDALONE_TABLE,
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
