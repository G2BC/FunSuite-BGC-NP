"""BGC Annotate: the effector classifier EffectorP 3.0, default but host-gated, capped at E4 (T682; spec ``docs/bgc_annotate.md``
§3, §5, §8 and §32.12; board decision 79, T677 D2, D3 = B and D4).

The annotator ``effector_predict`` runs EffectorP 3.0 (Sperschneider & Dodds, *Mol. Plant-Microbe Interact.* 35:146-156, 2022,
doi:10.1094/MPMI-08-21-0201-R; :mod:`funsuite_bgc_np.effectorp`) as its own process on the proteins of the consolidated BGCs (and, with
Gene Prediction, of every gene Gene Prediction kept) and writes one ``effector_prediction`` row for each: an apoplastic effector, a cytoplasmic effector,
both (in the order EffectorP states), or a non-effector. It is a classifier trained on **plant**-pathogen effectors, so it is *evidence*
of a candidate, never a finding, and never a role:

* **Host-gated (T677 D2).** It runs only under ``host_context`` ``plant`` or ``both``. Under ``animal`` or ``unknown`` it does not run, the
  tool run is ``not_requested`` with :func:`~funsuite_bgc_np.host_context.host_gate_reason`'s words (``host context is animal; EffectorP's
  positive class does not occur in this input``; under ``unknown``: ``host context undeclared (...)``), and no row is written. The sentence
  is recorded in every such run on purpose: the absence is stated, not silent. **The pre-flight verifies the tool only under a host context that runs it**
  (T683: :meth:`EffectorPredict.required_tools_for`, asked by the CLI, the web job and the Snakemake gate with their own host context), so a run that declares
  none, such as the curated-Starship batch, needs neither EffectorP nor its Java environment installed; the pre-flight log names what it left out and why.
* **Capped at E4 (T677 D3 = B).** ``level_hint`` is ``E4`` and the vocabulary's ``ml_prediction`` class cannot be higher (P3);
  ``effector_prediction`` is in the policies' ``never_informs_level``. A later calibrated level comes from T688's measured constants and is
  applied by reconciliation (P19), never by this module: a row starts at its cap and the constants are not ours.
* **A row for every protein in scope.** EffectorP is not a secretome predictor and its authors say signal-peptide prediction is essential
  before it, because its cytoplasmic ensemble recognises its signal in intracellular proteins too. The secretion class of the gene
  (T481, T681) decides how strong the evidence is, in reconciliation; it never decides whether the row exists (``input_not_filtered_to_secretome``).
* **Correlated with the size / cysteine / charge heuristic.** EffectorP's features are size, composition and charge, so a row carries
  ``correlated_with: [sscp_features]`` and reconciliation counts it once with any such observation (``effector_review.md`` §11.5 items 4 and 5).

**The row.** ``method`` ``upstream:effectorp@3.0``, evidence class ``ml_prediction``, ``feature_id`` the classes called (``cytoplasmic_effector``,
``apoplastic_effector``, ``cytoplasmic_apoplastic_effector``, ``apoplastic_cytoplasmic_effector``) or ``non_effector``, ``feature_label`` EffectorP's
own label, ``score`` the probability of the first class called (the non-effector probability of a non-effector), ``polarity`` ``positive`` for
a call and ``none`` for a non-effector (the qualifier P19 reads). The cytoplasmic, apoplastic and non-effector probabilities are separate
qualifiers and are never summed; EffectorP prints a class's probability only when it reaches its call threshold of 0.5, so the others are
``None`` ("not printed by EffectorP"), never 0 and never FunSuite's arithmetic. ``stated_false_positive_rate`` is the authors' estimate for the
class called (3 % apoplastic, 8 % cytoplasmic, on fungal and oomycete secretomes), with ``training_overlap_unmeasured: true`` until T688 measures
the overlap of its training positives with the reference sets FunSuite evaluates against.

The chunks run through the runner's per-key cache (1,000 proteins a chunk, one CPU each: EffectorP is single-threaded and starts WEKA once
for each of its 60 models, a fixed cost of seconds a chunk). Each chunk keeps EffectorP's own table, its console and its input in
``raw/effector_predict/<chunk>/``; a new reading (the rows version, the stated rates, the host context of a plant run turned ``both``) re-reads
those tables and runs no model (:meth:`EffectorPredict.reread`).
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

from .. import effectorp as ef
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
ANNOTATOR = "effector_predict"
TOOL = ef.EFFECTORP_TOOL
EFFECTOR_PREDICTION = "effector_prediction"
#: The version of the row rules below: in the reading key, so a change re-reads every cached chunk.
ROWS_VERSION = "1"
LEVEL_HINT = "E4"
LEVEL_RULE = (
    "E4: an effector classifier's call is an ML prediction (spec §5, P3), capped at E4 at its first release (T677 D3 = B); reconciliation may raise it "
    "only to the level T688's measured constants give; it never informs a level and never sets a role"
)
#: The host track EffectorP's positive class belongs to (T677 D2): it occurs in plant-pathogen input only.
HOST_TRACK = "plant"
#: What the host gate names as the thing that does not occur (``host_gate_reason``'s ``what``).
GATE_WHAT = "EffectorP's positive class"
#: The qualifier P19 reads to tie this row to the observations it is not independent of (the size / cysteine / charge heuristic of the secretome gate).
CORRELATED_WITH: tuple[str, ...] = ("sscp_features",)
#: How the authors' rates are worded in a row.
FALSE_POSITIVE_RATE_SOURCE = (
    "Sperschneider & Dodds 2022 (doi:10.1094/MPMI-08-21-0201-R): estimated by the authors on fungal and oomycete secretomes, not measured on this input; "
    "a protein that is not secreted is outside what the rate describes"
)
#: The file a chunk keeps and :meth:`EffectorPredict.reread` reads again.
TABLE_FILE = "effectorp.tsv"
MODEL_LABEL = f"{ef.EFFECTORP_TOOL} {ef.EFFECTORP_VERSION} (WEKA {ef.WEKA_VERSION} ensemble)"
DATABASE_NAME = "EffectorP 3.0 ensemble models"


def _evidence_class() -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[EFFECTOR_PREDICTION].emitters if e.annotator == ANNOTATOR)


def options() -> dict[str, Any]:
    """The constants of every run (``TOOL_DEFAULTS["effectorp"]``, a constant of the code), a copy."""
    return dict(TOOL_DEFAULTS["effectorp"])


def fungal_mode() -> bool:
    return bool(TOOL_DEFAULTS["effectorp"]["fungal_mode"])


def gate_reason(host_context: str) -> str | None:
    """Why EffectorP does not run under ``host_context`` (``None``: it does): :func:`~funsuite_bgc_np.host_context.host_gate_reason` for the plant track."""
    return host_gate_reason(host_context, (HOST_TRACK,), GATE_WHAT)


def mode_label() -> str:
    return "fungal" if fungal_mode() else "default"


def feature_id(called: Sequence[str]) -> str:
    """``cytoplasmic_effector``, ``apoplastic_effector``, ``cytoplasmic_apoplastic_effector``, ``apoplastic_cytoplasmic_effector`` or ``non_effector``."""
    return "_".join([*called, "effector"]) if called else "non_effector"


def protein_row(call: ef.EffectorpCall, host_context: str) -> dict[str, Any]:
    """The ``effector_prediction`` row of one protein from EffectorP's line for it."""
    called = call.called
    by_class = {"cytoplasmic": call.cytoplasmic, "apoplastic": call.apoplastic}
    score = by_class[called[0]] if called else call.non_effector
    rates = {name: ef.STATED_FALSE_POSITIVE_RATES[name] for name in called}
    qualifiers = {
        "prediction": call.prediction,
        "called_classes": list(called),
        "primary_class": called[0] if called else None,
        "cytoplasmic_probability": call.cytoplasmic,
        "apoplastic_probability": call.apoplastic,
        "non_effector_probability": call.non_effector,
        "probabilities_printed_from": ef.CALL_THRESHOLD,
        "stated_false_positive_rate": rates[called[0]] if called else None,
        "stated_false_positive_rates": rates,
        "false_positive_rate_source": FALSE_POSITIVE_RATE_SOURCE,
        "polarity": "positive" if called else "none",
        "track": HOST_TRACK,
        "host_context": host_context,
        "correlated_with": list(CORRELATED_WITH),
        "training_overlap_unmeasured": True,
        "input_not_filtered_to_secretome": True,
        "model": MODEL_LABEL,
        "mode": mode_label(),
        "level_rule": LEVEL_RULE,
    }
    return {
        "tool": TOOL,
        "tool_version": ef.EFFECTORP_VERSION,
        "method": ef.effectorp_method(),
        "db_name": DATABASE_NAME,
        "db_version": f"{ef.EFFECTORP_VERSION} (commit {ef.EFFECTORP_COMMIT[:10]})",
        "feature_type": EFFECTOR_PREDICTION,
        "feature_id": feature_id(called),
        "feature_label": call.prediction,
        "q_start": None,
        "q_end": None,
        "score": score,
        "score_kind": "probability",
        "evalue": None,
        "identity": None,
        "q_coverage": None,
        "t_coverage": None,
        "evidence_class": _evidence_class(),
        "level_hint": LEVEL_HINT,
        "qualifiers": qualifiers,
    }


def rows_from_calls(calls: Sequence[ef.EffectorpCall], host_context: str) -> dict[str, list[dict[str, Any]]]:
    """One row per protein, by the identifier EffectorP printed (the sequence key)."""
    return {call.identifier: [protein_row(call, host_context)] for call in calls}


def database_record() -> AnnotationDatabase:
    """The models a run records (spec §3.4): the pinned commit and the sha256 of the files table every file of which is pinned in it."""
    return AnnotationDatabase(name=DATABASE_NAME, version=f"{ef.EFFECTORP_VERSION} (commit {ef.EFFECTORP_COMMIT[:10]})", sha256=ef.files_table_sha256(), version_source="pinned")


def run_parameters(gate: str | None) -> dict[str, Any]:
    """What decides the tool run, which makes the cache key: the pinned commit and files, the mode, and whether the host gate stopped it. The host
    context itself is not here (a plant and a both run share the same models and the same tables); a gated run is a different key, so a table is never served to it."""
    return {
        "effectorp_commit": ef.EFFECTORP_COMMIT,
        "files_table_sha256": ef.files_table_sha256(),
        "weka": ef.WEKA_VERSION,
        "fungal_mode": fungal_mode(),
        "call_threshold": ef.CALL_THRESHOLD,
        "host_gate": gate,
    }


def reading_parameters(host_context: str) -> dict[str, Any]:
    """What decides only how the table is read into rows (the reading key): the rows version, the level, the authors' rates, the correlation and the host context."""
    return {
        "rows_version": ROWS_VERSION,
        "level_hint": LEVEL_HINT,
        "stated_false_positive_rates": dict(ef.STATED_FALSE_POSITIVE_RATES),
        "correlated_with": list(CORRELATED_WITH),
        "host_context": host_context,
    }


@register_annotator
class EffectorPredict(Annotator):
    """``effector_predict`` (T682, spec §8 and §32.12): EffectorP 3.0 on every protein in scope, plant track only, E4 at most."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = (ef.TOOL,)  # the pinned files of funsuite setup --tools effectorp and its helper environment (python and OpenJDK)
    chunk_size = 1000
    cpus_per_chunk = 1  # EffectorP is single-threaded: chunks run side by side

    @classmethod
    def required_tools_for(cls, input_from_step: str | None, host_context: str | None = None) -> tuple[str, ...]:
        """EffectorP's files and Java environment are verified only under a host context that runs it (``plant`` or ``both``); under ``animal`` or ``unknown`` the
        annotator runs nothing (:func:`gate_reason`), so a host that never installed them runs a sample that declares none (T683). ``None``: the caller names no host."""
        return () if host_context is not None and gate_reason(host_context) is not None else cls.required_tools

    @classmethod
    def host_gate_note(cls, host_context: str) -> str | None:
        return gate_reason(host_context)

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seconds = 0.0
        self._ran = 0

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        host = host_context_of(context.options)
        gate = gate_reason(host)
        with self._lock:
            self._seconds, self._ran = 0.0, 0
        if gate is not None:
            context.log(f"{ANNOTATOR}: not run, {gate}")
            return AnnotatorDescription(
                tool_version=ef.EFFECTORP_VERSION,
                version_source="pinned",
                parameters=run_parameters(gate),
                reading_parameters=reading_parameters(host),
                tool_runs=(ToolRunDescription(tool=TOOL, not_run_reason=gate),),
                summary=base_summary(host, gate),
            )
        problems = ef.missing_effectorp_assets()
        if problems:
            raise ef.EffectorpError(problems[0])
        context.log(
            f"{ANNOTATOR}: EffectorP {ef.EFFECTORP_VERSION} (commit {ef.EFFECTORP_COMMIT[:10]}, WEKA {ef.WEKA_VERSION}), {mode_label()} mode, host context {host}; "
            f"one row for each of the {len(context.proteins)} protein(s), E4 at most"
        )
        return AnnotatorDescription(
            tool_version=ef.EFFECTORP_VERSION,
            version_source="pinned",
            databases=(database_record(),),
            parameters=run_parameters(None),
            reading_parameters=reading_parameters(host),
            command=(str(ef.SCRIPT), "-i", "<chunk.faa>", "-o", f"<{TABLE_FILE}>", *(("-f",) if fungal_mode() else ())),
            summary=base_summary(host, None),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        host = host_context_of(context.options)
        if gate_reason(host) is not None or not proteins:
            return {protein.seq_key: [] for protein in proteins}
        started = time.monotonic()
        run = ef.run_effectorp([(p.seq_key, p.translation) for p in proteins], workdir, context.limit, fungal_mode=fungal_mode())
        with self._lock:
            self._seconds += time.monotonic() - started
            self._ran += len(proteins)
        rows = rows_from_calls(run.calls, host)
        return {protein.seq_key: rows[protein.seq_key] for protein in proteins}

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        host = host_context_of(context.options)
        if gate_reason(host) is not None:
            return {protein.seq_key: [] for protein in proteins}
        try:
            calls = ef.parse_table((raw_dir / TABLE_FILE).read_text(encoding="utf-8"))
        except OSError as exc:
            raise ef.EffectorpError(f"the kept EffectorP table of {raw_dir} is unreadable: {exc}") from exc
        rows = rows_from_calls(calls, host)
        missing = [p.seq_key for p in proteins if p.seq_key not in rows]
        if missing:
            raise ef.EffectorpError(f"the kept EffectorP table of {raw_dir} has no line for {len(missing)} protein(s), e.g. {missing[0]}")
        return {protein.seq_key: rows[protein.seq_key] for protein in proteins}

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        host = host_context_of(context.options)
        gate = gate_reason(host)
        with self._lock:
            seconds, ran = self._seconds, self._ran
        summary = base_summary(host, gate)
        if gate is None:
            summary.update(summarize(rows, context.proteins))
            summary["tool"] = {
                "version": ef.EFFECTORP_VERSION,
                "commit": ef.EFFECTORP_COMMIT,
                "weka": ef.WEKA_VERSION,
                "mode": mode_label(),
                "proteins_run_now": ran,
                "proteins_from_cache": len(context.proteins) - ran,
                "wall_time_s": round(seconds, 3),
            }
            context.log(
                f"{ANNOTATOR}: {summary['proteins']['called_effector']} of {summary['proteins']['in_scope']} protein(s) called an effector "
                f"({summary['by_prediction'] or 'none'}), {summary['proteins']['non_effector']} non-effector; {ran} protein(s) run now"
            )
        return replace(description, summary=summary)


def base_summary(host_context: str, gate: str | None) -> dict[str, Any]:
    """What a run states whether or not EffectorP ran: the host context, why it did not run, the stated rates and the caveats."""
    return {
        "host_context": host_context,
        "ran": gate is None,
        "host_gate_reason": gate,
        "host_track": HOST_TRACK,
        "level_hint": LEVEL_HINT,
        "level_rule": LEVEL_RULE,
        "stated_false_positive_rates": dict(ef.STATED_FALSE_POSITIVE_RATES),
        "false_positive_rate_source": FALSE_POSITIVE_RATE_SOURCE,
        "training_overlap_unmeasured": True,
        "correlated_with": list(CORRELATED_WITH),
        "input_not_filtered_to_secretome": True,
        "call_threshold": ef.CALL_THRESHOLD,
        "rows_version": ROWS_VERSION,
    }


def summarize(rows: Mapping[str, Sequence[Mapping[str, Any]]], proteins: Mapping[str, ProteinInput]) -> dict[str, Any]:
    """``metadata.annotator_summaries.effector_predict``: the proteins and genes by EffectorP's label (a protein is counted once, a gene once per row)."""
    by_prediction: dict[str, int] = {}
    genes_by_prediction: dict[str, int] = {}
    called = non = gene_rows = 0
    for key, protein_rows_ in rows.items():
        if key not in proteins:
            continue
        tags = len(proteins[key].locus_tags)
        for row in protein_rows_:
            label = str(row["feature_label"])
            by_prediction[label] = by_prediction.get(label, 0) + 1
            genes_by_prediction[label] = genes_by_prediction.get(label, 0) + tags
            gene_rows += tags
            if row["qualifiers"]["called_classes"]:
                called += 1
            else:
                non += 1
    return {
        "proteins": {"in_scope": len(proteins), "called_effector": called, "non_effector": non},
        "genes": len({tag for protein in proteins.values() for tag in protein.locus_tags}),
        "by_prediction": dict(sorted(by_prediction.items())),
        "genes_by_prediction": dict(sorted(genes_by_prediction.items())),
        "rows": {"gene_rows": gene_rows},
    }


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite effectorp`)

#: The table `funsuite effectorp` writes: one line per protein, the query first.
STANDALONE_TABLE = "effectorp.tsv"
STANDALONE_RECORD = "effectorp.json"
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "prediction",
    "called_classes",
    "cytoplasmic_probability",
    "apoplastic_probability",
    "non_effector_probability",
    "stated_false_positive_rate",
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


def run_effectorp_command(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    limit: Any,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
) -> dict[str, Any]:
    """``funsuite effectorp``: run EffectorP on ``proteins`` and write :data:`STANDALONE_TABLE`, :data:`STANDALONE_RECORD` and EffectorP's own files (``raw/``)
    in ``out_dir``. The values are the annotator's rows; the host gate is the annotator's, not the command's (a person who runs the tool asked for it, and the
    record says so). ``identities`` maps a query (a sequence key) to its locus tags and BGC ids, for a sample's BGC proteins. Returns the record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    run = ef.run_effectorp(list(proteins), raw, limit, fungal_mode=fungal_mode())
    lines = ["\t".join(STANDALONE_COLUMNS)]
    counts: dict[str, int] = {}
    for call in run.calls:
        row = protein_row(call, DEFAULT_HOST_CONTEXT)
        q = row["qualifiers"]
        tags, bgcs = (identities or {}).get(call.identifier, ((), ()))
        values = {
            "query": call.identifier,
            "locus_tags": list(tags),
            "bgc_ids": list(bgcs),
            "prediction": call.prediction,
            "called_classes": q["called_classes"],
            "cytoplasmic_probability": call.cytoplasmic,
            "apoplastic_probability": call.apoplastic,
            "non_effector_probability": call.non_effector,
            "stated_false_positive_rate": q["stated_false_positive_rate"],
            "level_hint": LEVEL_HINT,
        }
        counts[call.prediction] = counts.get(call.prediction, 0) + 1
        lines.append("\t".join(_cell(values[column]) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    record = {
        "tool": TOOL,
        "tool_version": ef.EFFECTORP_VERSION,
        "method": ef.effectorp_method(),
        "commit": ef.EFFECTORP_COMMIT,
        "weka": ef.WEKA_VERSION,
        "mode": mode_label(),
        "options": options(),
        "paper": f"doi:{ef.EFFECTORP_PAPER_DOI}",
        "queries": len(proteins),
        "by_prediction": dict(sorted(counts.items())),
        "queries_called_effector": sum(n for label, n in counts.items() if ef.PREDICTIONS[label]),
        "stated_false_positive_rates": dict(ef.STATED_FALSE_POSITIVE_RATES),
        "false_positive_rate_source": FALSE_POSITIVE_RATE_SOURCE,
        "training_overlap_unmeasured": True,
        "host_gate": "not applied by the standalone command: EffectorP's positive class occurs in plant-pathogen input only (host_context plant or both); "
        "an effector call on any other input is uncalibrated",
        "input_not_filtered_to_secretome": True,
        "level_hint": LEVEL_HINT,
        "command": list(run.command),
        "wall_time_s": run.seconds,
        "table": STANDALONE_TABLE,
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
