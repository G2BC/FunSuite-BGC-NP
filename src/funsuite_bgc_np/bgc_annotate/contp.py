"""BGC Annotate (Step 2): the TC family and substrate ConTP 1.0.0 names for each protein, and the transporter vote it may cast (T540;
spec ``docs/bgc_annotate.md`` §3, §4.1, §5 and §30, "The transporter annotator"; the user's answers of 2026-10-29).

The annotator ``contp`` scores every protein of the consolidated BGCs (spec §1; decision 41: the BGC proteins of every BGC Mining
tool) with ConTP (Feng, He, ..., Gao, *Communications Biology*, 2026), whose released checkpoints, class prototypes and code
``funsuite setup --tools contp`` installs (:mod:`funsuite_bgc_np.contp`) and which :mod:`funsuite_bgc_np.contp_driver` runs in
``funsuite-contp``: ESM-2 650M's mean embedding of the protein, ConTP's MLP, and the nearest class prototype of two tasks, the 1,064 TC
prototypes and the 70 substrate types.

**ConTP has no "not a transporter" output.** It was trained on transporters only and names a nearest prototype for every protein, an
enzyme or a transcription factor included, so a protein's nearest prototype says nothing by itself. What does separate the transporters
of a genome from the rest is the **distance** to that prototype (the Euclidean distance between L2-normalised vectors, 0 to 2): on
Af293's BGC proteins its AUROC for the genes TCDB and a transmembrane segment make transporters, against the enzymes and transcription
factors, is 0.955 (the substrate head's probability, 0.65, does not separate them). The call is therefore a **rule of FunSuite's**
(``funsuite-heuristic:contp-distance-cutoff``): a protein is *called* when its nearest TC prototype lies within
``TOOL_DEFAULTS["bgc_annotate"]["contp_max_distance"]`` (0.55, provisional: the 99th percentile of the distance of ConTP's own held-out
transporters to their prototypes; T282 / T538 calibrate it on held-out genomes). The row's ``method`` is upstream's for the distance, the
prototype and the substrates (``upstream:contp@1.0.0``); the call is the qualifier ``call_method``.

**The rows.** One ``transporter_contp`` row per protein, evidence class ``ml_prediction``, level hint ``E4`` (spec §5: an ML prediction is
at most E4, P3), never informing a level (the policies' ``never_informs_level``): it is a **vote**, read only by reconciliation's P7
rule for the role ``transport`` (card T540). A protein within the cut-off has a row with ``status`` ``called``: the TC prototype
(``feature_id`` ``2.A.1.2``), its family, class, name and description, the ``distance`` (also the ``score``), the second prototype, the
substrates (the ones at or above upstream's 0.034 under ``softmax(-distance)``, else the top one) and the cut-off. A protein ConTP does not
assess (longer than ``max_residues``, or with a residue letter ESM-2 does not know) has a row with ``status`` ``not_assessed`` and its reason:
**never "no vote"**, a protein the model did not look at is not one it called a non-transporter. A scored protein beyond the cut-off has
no row (searched, no call); every protein's distance is kept in the chunk's raw answer, so a new cut-off re-reads the kept answers
(:meth:`Contp.reread`) and runs no model.

The chunks run through the runner's per-key cache (250 proteins a chunk: one driver process each, ESM-2 loaded once in it); the driver's
whole answer is kept in ``raw/contp/<chunk>/contp_answer.json``, which the summary reads. The device is the GPU when there is one
(CUDA, then Apple's MPS), else the CPU, recorded in the summary and the run record, in no cache key: the vote is the same on both
(card T540, Outcome).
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

from .. import contp as cp
from ..annotation_contract import vocabulary
from ..consolidation.models import AnnotationDatabase, heuristic_method
from ..defaults import TOOL_DEFAULTS
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    AnnotatorSwitch,
    ProteinInput,
    RowsBySubject,
    register_annotator,
)

#: The annotator's id (spec §8), the tool its rows carry and the feature type it writes.
ANNOTATOR = "contp"
TOOL = cp.CONTP_TOOL
FEATURE_TYPE = "transporter_contp"
#: The version of the row rules below: in the reading key (so a change re-reads the kept answers, T333), not the cache key.
ROWS_VERSION = "1"
CALLED_LEVEL_HINT = "E4"
NOT_ASSESSED_LEVEL_HINT = "E5"
STATUS_CALLED = "called"
STATUS_NOT_ASSESSED = "not_assessed"
NOT_ASSESSED_ID = "not_assessed"
SCORE_KIND = "distance"
CALL_METHOD = heuristic_method("contp-distance-cutoff")
LEVEL_RULE = (
    "E4: ConTP's nearest TC prototype is a prediction from the sequence alone, an ML prediction (spec §5, P3); it never informs a level and "
    "votes only in P7's rule for the role transport"
)
CUTOFF_RULE = (
    "ConTP has no non-transporter output: a protein is called when the distance to its nearest TC prototype (Euclidean, between L2-normalised "
    "vectors) is at most the cut-off, a FunSuite rule; the cut-off is provisional (TOOL_DEFAULTS['bgc_annotate']['contp_max_distance'])"
)
SUBSTRATE_RULE = "upstream's multi-label rule: the substrates whose probability under softmax(-distance) is at least the minimum, the top one otherwise"
#: The model's name in a row (qualifier ``model``).
MODEL_LABEL = f"{cp.CONTP_TOOL} {cp.CONTP_VERSION} (ESM-2 650M layer {cp.ESM2_LAYER} mean embedding)"
#: The file a chunk keeps: the driver's whole answer for the chunk's proteins.
ANSWER_FILE = "contp_answer.json"
CHECKPOINT_DATABASE = "ConTP checkpoints and class prototypes (substrate and TC tasks)"
#: The bins of the distance histogram of the summary (the data T282 / T538 calibrate the cut-off with).
DISTANCE_BIN = 0.1


def _evidence_class() -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[FEATURE_TYPE].emitters if e.annotator == ANNOTATOR)


def options() -> dict[str, Any]:
    """The constants of every run (``TOOL_DEFAULTS["contp"]``, a constant of the code)."""
    return dict(TOOL_DEFAULTS["contp"])


def max_distance() -> float:
    """The distance within which a protein is called (``TOOL_DEFAULTS["bgc_annotate"]["contp_max_distance"]``)."""
    return float(TOOL_DEFAULTS["bgc_annotate"]["contp_max_distance"])


def substrate_min_probability() -> float:
    """Upstream's multi-label threshold of the substrate head (``TOOL_DEFAULTS["bgc_annotate"]["contp_substrate_min_probability"]``)."""
    return float(TOOL_DEFAULTS["bgc_annotate"]["contp_substrate_min_probability"])


def _row(feature_id: str, label: str | None, score: float | None, hint: str, qualifiers: dict[str, Any]) -> dict[str, Any]:
    return {
        "tool": TOOL,
        "tool_version": cp.CONTP_VERSION,
        "method": cp.contp_method(),
        "db_name": CHECKPOINT_DATABASE,
        "db_version": cp.CONTP_TAG,
        "feature_type": FEATURE_TYPE,
        "feature_id": feature_id,
        "feature_label": label,
        "q_start": None,
        "q_end": None,
        "score": score,
        "score_kind": SCORE_KIND if score is not None else None,
        "evalue": None,
        "identity": None,
        "q_coverage": None,
        "t_coverage": None,
        "evidence_class": _evidence_class(),
        "level_hint": hint,
        "qualifiers": qualifiers,
    }



def protein_rows(entry: Mapping[str, Any], cutoff: float, min_probability: float) -> list[dict[str, Any]]:
    """The ``transporter_contp`` row of one protein from the driver's entry for it (``[]``: scored, beyond the cut-off).

    A protein the driver did not assess has a row ``not_assessed``; a scored one has a row ``called`` only when its nearest TC prototype is
    within ``cutoff``. The substrates are the ones at or above ``min_probability``, else the top one (upstream's rule).
    """
    if entry.get("status") != "scored":
        return [
            _row(
                NOT_ASSESSED_ID,
                None,
                None,
                NOT_ASSESSED_LEVEL_HINT,
                {
                    "status": STATUS_NOT_ASSESSED,
                    "reason": str(entry.get("reason") or "no reason recorded"),
                    "reason_code": entry.get("reason_code"),
                    "length": int(entry.get("length") or 0),
                    "max_residues": int(TOOL_DEFAULTS["contp"]["max_residues"]),
                    "model": MODEL_LABEL,
                    "level_rule": LEVEL_RULE,
                },
            )
        ]
    tc = entry.get("tc") or []
    if not tc:
        return []
    nearest = tc[0]
    distance = float(nearest["distance"])
    if distance > cutoff:
        return []
    second = tc[1] if len(tc) > 1 else None
    probabilities = list(entry.get("substrates") or [])
    chosen = [item for item in probabilities if float(item["probability"]) >= min_probability] or probabilities[:1]
    tcid = str(nearest["tcid"])
    qualifiers = {
        "status": STATUS_CALLED,
        "tc_class": tcid.split(".")[0],
        "tc_family": nearest.get("family_id"),
        "tc_family_name": nearest.get("family"),
        "tc_superfamily": nearest.get("superfamily"),
        "tc_description": nearest.get("description"),
        "distance": round(distance, 6),
        "second_tcid": second["tcid"] if second else None,
        "second_distance": round(float(second["distance"]), 6) if second else None,
        "substrates": [{"substrate": item["substrate"], "probability": round(float(item["probability"]), 6)} for item in chosen],
        "substrate_rule": SUBSTRATE_RULE,
        "substrate_min_probability": min_probability,
        "cutoff": cutoff,
        "cutoff_rule": CUTOFF_RULE,
        "call_method": CALL_METHOD,
        "model": MODEL_LABEL,
        "length": int(entry.get("length") or 0),
        "level_rule": LEVEL_RULE,
    }
    label = f"{nearest.get('family') or ''} {nearest.get('description') or ''}".strip() or None
    return [_row(tcid, label, round(distance, 6), CALLED_LEVEL_HINT, qualifiers)]


def rows_from_entries(entries: Sequence[Mapping[str, Any]], cutoff: float, min_probability: float) -> dict[str, list[dict[str, Any]]]:
    """The rows of every protein of a driver answer, by query id."""
    return {str(entry["id"]): protein_rows(entry, cutoff, min_probability) for entry in entries}


def reading_parameters() -> dict[str, Any]:
    """What this annotator's rows depend on besides ConTP's own answer (the runner's reading key, T333): this module's rows version, the
    vocabulary that gives each row its evidence class, the cut-off and upstream's substrate threshold. A change of any makes the runner read
    every cached chunk's kept answer again (:meth:`Contp.reread`) instead of running the model; none decides how ConTP runs, which is the cache
    key's (``describe``'s ``parameters``)."""
    return {
        "rows_version": ROWS_VERSION,
        "vocabulary_version": vocabulary().version,
        "max_distance": max_distance(),
        "substrate_min_probability": substrate_min_probability(),
        "call_method": CALL_METHOD,
    }


def database_records() -> tuple[AnnotationDatabase, ...]:
    """The files the rows rest on, each with its pinned sha256 (the files state no version of their own: ``pinned``)."""
    def record(name: str, path: str, version: str) -> AnnotationDatabase:
        return AnnotationDatabase(name=name, version=version, sha256=cp.CONTP_FILES[path][1], version_source="pinned")

    return (
        record("ConTP TC checkpoint", cp.CHECKPOINT_FILES["tc"], cp.CONTP_TAG),
        record("ConTP TC class prototypes", cp.PROTOTYPE_FILES["tc"], cp.CONTP_TAG),
        record("ConTP substrate checkpoint", cp.CHECKPOINT_FILES["substrate"], cp.CONTP_TAG),
        record("ConTP substrate class prototypes", cp.PROTOTYPE_FILES["substrate"], cp.CONTP_TAG),
        AnnotationDatabase(
            name=f"ESM-2 650M ({cp.ESM2_MODEL})",
            version="esm2_t33_650M_UR50D",
            sha256=cp.ESM2_FILES[f"{cp.ESM2_MODEL}.pt"][1],
            version_source="pinned",
        ),
    )


def run_parameters() -> dict[str, Any]:
    """What the tool's answer depends on, which makes the cache key: the options, the pinned files and the protocol; not the cut-off (the
    reading key's) and not the device."""
    return {
        **options(),
        "device": "recorded, not keyed",
        "files_sha256": {name: digest for name, (_size, digest) in sorted(cp.CONTP_FILES.items())},
        "esm2_sha256": cp.ESM2_FILES[f"{cp.ESM2_MODEL}.pt"][1],
        "code_commit": cp.CONTP_COMMIT,
        "protocol": cp.PROTOCOL_VERSION,
    }


def score_proteins(
    driver: cp.ContpDriver, proteins: Sequence[tuple[str, str]], workdir: Path | None = None
) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    """Score ``proteins`` (``(query id, sequence)``): ``(rows by query, the driver's entries)``. The entries (every protein's distances and
    substrates) are written to ``workdir`` when it is given."""
    cfg = TOOL_DEFAULTS["contp"]
    entries = driver.predict(
        proteins,
        device=str(cfg["device"]),
        max_residues=int(cfg["max_residues"]),
        batch_tokens=int(cfg["batch_tokens"]),
        top_substrates=int(cfg["top_substrates"]),
        top_tc=int(cfg["top_tc"]),
    )
    if workdir is not None:
        (workdir / ANSWER_FILE).write_text(
            json.dumps({"version": 1, "report": driver.report, "proteins": entries}, sort_keys=True) + "\n", encoding="utf-8"
        )
    return rows_from_entries(entries, max_distance(), substrate_min_probability()), entries


@register_annotator
class Contp(Annotator):
    """``contp`` (T540, spec §8 and §30): ConTP 1.0.0's TC prototype and substrates, a transporter vote for P7."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = (cp.TOOL,)  # the files, helper environment and ESM-2 weights of funsuite setup --tools contp
    #: T527: the runner words these in the annotator's ``not_requested`` reason.
    switch = AnnotatorSwitch(
        cli="funsuite bgc-annotate --no-contp",
        config="bgc_annotate.contp.enabled: false",
        web="a web job's contp: false (the launcher's \"Vote for transporters with ConTP\" box)",
    )
    chunk_size = 250
    cpus_per_chunk = None
    #: The launcher of the driver (a test replaces it).
    driver_class = cp.ContpDriver

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seconds = 0.0
        self._scored = 0
        self._reports: list[dict[str, Any]] = []

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        problems = cp.missing_contp_assets()
        if problems:
            raise cp.ContpError(problems[0])
        with self._lock:
            self._seconds, self._scored, self._reports = 0.0, 0, []
        context.log(
            f"{ANNOTATOR}: {cp.CONTP_TOOL} {cp.CONTP_VERSION} (commit {cp.CONTP_COMMIT[:10]}) on ESM-2 650M; a protein is called when its nearest "
            f"TC prototype is within {max_distance():g} (a FunSuite rule, provisional); a protein of more than "
            f"{TOOL_DEFAULTS['contp']['max_residues']} residues is not assessed; device: {TOOL_DEFAULTS['contp']['device']}. {cp.LICENCE_NOTICE}"
        )
        return AnnotatorDescription(
            tool_version=cp.CONTP_VERSION,
            version_source="pinned",
            databases=database_records(),
            parameters=run_parameters(),
            # What decides only how ConTP's answer is read into rows: a change re-reads the chunks' kept answers.
            reading_parameters=reading_parameters(),
            command=(cp.CONTP_DRIVER_NAME, "<request.json>", "<response.json>"),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        if not proteins:
            return {}
        driver = self.driver_class(threads=context.cpus, time_limit=context.limit, on_line=context.log)
        started = time.monotonic()
        rows, _entries = score_proteins(driver, [(p.seq_key, p.translation) for p in proteins], workdir)
        with self._lock:
            self._seconds += time.monotonic() - started
            self._scored += len(proteins)
            self._reports.append(dict(driver.report))
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        """The rows of ``proteins`` made again from a cached chunk's own answer (``raw_dir/contp_answer.json``, read and left as it is), by the
        same reading as :meth:`annotate`: the runner calls it when only :func:`reading_parameters` changed (the cut-off, upstream's substrate
        threshold, the vocabulary), so ConTP does not run. An answer that is not there is :class:`cp.ContpError`, and the chunk stays as it was."""
        entries, missing = read_raw([raw_dir], {p.seq_key for p in proteins})
        if missing or len(entries) < len(proteins):
            raise cp.ContpError(f"{raw_dir / ANSWER_FILE} is missing or does not hold every protein of the chunk: the chunk has to run again")
        rows = rows_from_entries(list(entries.values()), max_distance(), substrate_min_probability())
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        entries, missing_raw = read_raw(context.chunk_dirs, set(context.proteins))
        with self._lock:
            seconds, scored, reports = self._seconds, self._scored, list(self._reports)
        summary = summarize(rows, context.proteins, entries)
        report = reports[-1] if reports else {}
        summary["contp"] = {
            "version": description.tool_version,
            "paper": f"doi:{cp.CONTP_PAPER_DOI}",
            "commit": cp.CONTP_COMMIT,
            "options": options(),
            "device": report.get("device"),
            "device_requested": report.get("device_requested"),
            "torch": report.get("torch"),
            "fair_esm": report.get("fair_esm"),
            "proteins_scored_now": scored,
            "proteins_from_cache": len(context.proteins) - scored,
            "driver_runs_now": len(reports),
            "wall_time_s": round(seconds, 3),
            "licence": "ConTP Research and Non-Commercial License: commercial use is not permitted",
        }
        notes: tuple[str, ...] = ()
        if missing_raw:
            notes = (
                f"{ANNOTATOR}: the raw answers of {missing_raw} cached chunk(s) are gone, so the summary's distance histogram and its counts of "
                "proteins beyond the cut-off leave their proteins out (the rows are complete)",
            )
        context.log(
            f"{ANNOTATOR}: {summary['proteins']['called']} protein(s) called within {max_distance():g} of a TC prototype, "
            f"{summary['proteins']['not_assessed']} not assessed, on {summary['genes_with_call']} of {summary['genes']} gene(s)"
        )
        return replace(description, summary=summary, notes=description.notes + notes)


def read_raw(chunk_dirs: Sequence[Path], keys: set[str]) -> tuple[dict[str, dict[str, Any]], int]:
    """The driver's entries of the scope's proteins from the chunks' own answers, and how many chunk directories lack one."""
    found: dict[str, dict[str, Any]] = {}
    missing = 0
    for directory in chunk_dirs:
        path = directory / ANSWER_FILE
        try:
            answer = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            missing += 1
            continue
        for entry in answer.get("proteins", []):
            if str(entry.get("id")) in keys:
                found[str(entry["id"])] = entry
    return found, missing


def distance_bins(distances: Sequence[float]) -> dict[str, int]:
    """The histogram of nearest-prototype distances in bins of :data:`DISTANCE_BIN` (``"0.0-0.1"``..., ``"1.0+"``)."""
    bins: dict[str, int] = {}
    for value in distances:
        index = min(int(value / DISTANCE_BIN + 1e-9), int(1.0 / DISTANCE_BIN))  # 0.3 / 0.1 is 2.9999999999999996
        low = index * DISTANCE_BIN
        key = f"{low:.1f}+" if index >= int(1.0 / DISTANCE_BIN) else f"{low:.1f}-{low + DISTANCE_BIN:.1f}"
        bins[key] = bins.get(key, 0) + 1
    return dict(sorted(bins.items()))


def summarize(
    rows: Mapping[str, Sequence[Mapping[str, Any]]], proteins: Mapping[str, ProteinInput], entries: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """``metadata.annotator_summaries.contp``: the proteins and genes called, not assessed and beyond the cut-off, the called prototypes'
    classes and families, and the histogram of every scored protein's distance (from the chunks' kept answers)."""

    def tags(key: str) -> tuple[str, ...]:
        return proteins[key].locus_tags if key in proteins else ()

    called: set[str] = set()
    not_assessed: dict[str, str] = {}  # sequence key -> reason code
    genes_called: set[str] = set()
    by_class: dict[str, int] = {}
    by_family: dict[str, int] = {}
    for key, protein_rows_ in rows.items():
        if key not in proteins:
            continue
        for row in protein_rows_:
            qualifiers = row.get("qualifiers") or {}
            if qualifiers.get("status") == STATUS_NOT_ASSESSED:
                not_assessed[key] = str(qualifiers.get("reason_code") or "unknown")
            elif qualifiers.get("status") == STATUS_CALLED:
                called.add(key)
                genes_called.update(tags(key))
                cls = str(qualifiers.get("tc_class"))
                by_class[cls] = by_class.get(cls, 0) + len(tags(key))
                family = str(qualifiers.get("tc_family") or row.get("feature_id"))
                by_family[family] = by_family.get(family, 0) + len(tags(key))
    scored_entries = [entry for key, entry in entries.items() if key in proteins and entry.get("status") == "scored" and entry.get("tc")]
    distances = [float(entry["tc"][0]["distance"]) for entry in scored_entries]
    reasons: dict[str, int] = {}
    for reason in not_assessed.values():
        reasons[reason] = reasons.get(reason, 0) + 1
    return {
        "genes": len({tag for protein in proteins.values() for tag in protein.locus_tags}),
        "genes_with_call": len(genes_called),
        "genes_not_assessed": len({tag for key in not_assessed for tag in tags(key)}),
        "proteins": {
            "in_scope": len(proteins),
            "scored": len(scored_entries) if entries else None,
            "called": len(called),
            "not_assessed": len(not_assessed),
            "beyond_cutoff": (len(scored_entries) - len(called)) if entries else None,
        },
        "not_assessed_reasons": dict(sorted(reasons.items())),
        "not_assessed_locus_tags": {key: list(tags(key)) for key in sorted(not_assessed)},
        "called_by_tc_class": dict(sorted(by_class.items())),
        "called_by_tc_family": dict(sorted(by_family.items(), key=lambda item: (-item[1], item[0]))[:40]),
        "distance_histogram": distance_bins(distances),
        "max_distance": max_distance(),
        "call_method": CALL_METHOD,
        "level_hint": CALLED_LEVEL_HINT,
        "rows": {
            "gene_rows": sum(len(tags(key)) * len(protein_rows_) for key, protein_rows_ in rows.items() if key in proteins),
        },
    }


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite contp`)

#: The table `funsuite contp` writes: one line per protein, the query first.
STANDALONE_TABLE = "contp.tsv"
STANDALONE_RECORD = "contp.json"
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "status",
    "length",
    "tc_prototype",
    "tc_family",
    "tc_class",
    "distance",
    "within_cutoff",
    "second_prototype",
    "second_distance",
    "substrates",
    "reason",
)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ";".join(str(item) for item in value)
    return str(value).replace("\t", " ").replace("\n", " ")


def run_contp(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    threads: int,
    limit: Any,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
    driver: cp.ContpDriver | None = None,
    device: str | None = None,
) -> dict[str, Any]:
    """``funsuite contp``: score ``proteins`` and write :data:`STANDALONE_TABLE`, :data:`STANDALONE_RECORD` and the driver's whole answer
    (``raw/``) in ``out_dir``. A line per protein: its nearest TC prototype and distance, whether it is within the cut-off, the substrates and,
    for a protein not assessed, the reason. ``identities`` maps a query (a sequence key) to its locus tags and BGC ids, for a sample's BGC
    proteins. ``device`` overrides ``TOOL_DEFAULTS["contp"]["device"]`` for this run. Returns the record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    raw.mkdir()
    driver = driver or cp.ContpDriver(threads=threads, time_limit=limit)
    started = time.monotonic()
    cfg = TOOL_DEFAULTS["contp"]
    entries = driver.predict(
        list(proteins),
        device=device or str(cfg["device"]),
        max_residues=int(cfg["max_residues"]),
        batch_tokens=int(cfg["batch_tokens"]),
        top_substrates=int(cfg["top_substrates"]),
        top_tc=int(cfg["top_tc"]),
    )
    (raw / ANSWER_FILE).write_text(json.dumps({"version": 1, "report": driver.report, "proteins": entries}, sort_keys=True) + "\n", encoding="utf-8")
    seconds = round(time.monotonic() - started, 3)
    cutoff, min_probability = max_distance(), substrate_min_probability()
    lines = ["\t".join(STANDALONE_COLUMNS)]
    called = 0
    for entry in entries:
        query = str(entry["id"])
        tags, bgcs = (identities or {}).get(query, ((), ()))
        values: dict[str, Any] = {"query": query, "locus_tags": list(tags), "bgc_ids": list(bgcs), "status": entry["status"], "length": entry["length"], "reason": entry.get("reason")}
        if entry["status"] == "scored" and entry.get("tc"):
            nearest = entry["tc"][0]
            second = entry["tc"][1] if len(entry["tc"]) > 1 else None
            within = float(nearest["distance"]) <= cutoff
            called += within
            chosen = [i for i in entry["substrates"] if float(i["probability"]) >= min_probability] or entry["substrates"][:1]
            values.update(
                tc_prototype=nearest["tcid"],
                tc_family=nearest.get("family_id"),
                tc_class=str(nearest["tcid"]).split(".")[0],
                distance=round(float(nearest["distance"]), 6),
                within_cutoff=within,
                second_prototype=second["tcid"] if second else None,
                second_distance=round(float(second["distance"]), 6) if second else None,
                substrates=[f"{i['substrate']}={float(i['probability']):.4f}" for i in chosen],
            )
        lines.append("\t".join(_cell(values.get(column)) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    record = {
        "tool": TOOL,
        "tool_version": cp.CONTP_VERSION,
        "method": cp.contp_method(),
        "call_method": CALL_METHOD,
        "paper": f"doi:{cp.CONTP_PAPER_DOI}",
        "commit": cp.CONTP_COMMIT,
        "options": options(),
        "max_distance": cutoff,
        "cutoff_rule": CUTOFF_RULE,
        "queries": len(proteins),
        "queries_scored": sum(1 for entry in entries if entry["status"] == "scored"),
        "queries_not_assessed": sum(1 for entry in entries if entry["status"] != "scored"),
        "queries_within_cutoff": called,
        "level_hint": CALLED_LEVEL_HINT,
        "driver": dict(driver.report),
        "wall_time_s": seconds,
        "table": STANDALONE_TABLE,
        "licence": "ConTP Research and Non-Commercial License: commercial use is not permitted",
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
