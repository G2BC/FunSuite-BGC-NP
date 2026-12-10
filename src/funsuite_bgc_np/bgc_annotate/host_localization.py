"""BGC Annotate: LOCALIZER, where a secreted protein would go inside the PLANT cell (T831; spec ``docs/bgc_annotate.md`` §3, §5,
§8 and §32.16).

The annotator ``host_localization`` runs LOCALIZER (Sperschneider et al., *Scientific Reports* 7:44598, 2017,
doi:10.1038/srep44598; :mod:`funsuite_bgc_np.localizer`) as its own process and writes, for each protein it was asked about, one
``host_localization_prediction`` row per compartment called: a chloroplast transit peptide, a mitochondrial transit peptide or a
nuclear localization signal, **in the host plant cell**. It is evidence of a candidate, never a finding, and never a role.

* **This is not the fungal cell.** ``localization`` (T275) answers where the protein goes in the fungus that made it (SignalP,
  DeepTMHMM2, Phobius, DeepLoc, TargetP). This annotator answers a different question: where a protein the fungus secretes would
  go once it is inside a plant cell. The two are never one, which is why this is its own feature type and why every word it
  writes says "in the plant cell". A chloroplast call here is not a claim that the fungal protein sits in a chloroplast: fungi
  have none.
* **Host-gated.** It runs only under ``host_context`` ``plant`` or ``both``. Under ``animal`` or ``unknown`` it does not run, the
  tool run is ``not_requested`` with :func:`~funsuite_bgc_np.host_context.host_gate_reason`'s words, and no row is written. The
  pre-flight verifies the tool only under a host context that runs it (:meth:`HostLocalization.required_tools_for`), so a run
  that declares no host, such as the curated-Starship batch, needs neither LOCALIZER nor its Java, perl and EMBOSS environment.
* **Secreted proteins only, cut at the recorded site.** LOCALIZER's effector mode needs the secretion signal removed, because an
  effector's transit peptide lies downstream of it; upstream's own ``-S n`` cuts a fixed 20 residues. FunSuite instead asks only
  about a protein for which ``localization`` recorded a signal peptide **of SignalP 6 or of TargetP 2.0**, cuts the mature
  sequence at that cleavage site and passes ``-M`` (:func:`scope_of`, :func:`signal_peptide_sources`). A protein with no such
  row is **not asked** and gets a ``not_assessed`` row saying so: effector mode on a protein that is not secreted would cut 20
  real residues and score nonsense. The reconciled secretion class is a reconciliation output no annotator can read, so
  the annotator reads the rows that class is made from, by the same definition (the ``secretion`` section of the policies), and
  the row says which tool recorded the site. **A signal peptide only Phobius or DeepTMHMM2 recorded does not count**: the
  secretion class does not read it, so such a protein is "not secreted" in the same gene panel, and a transit peptide called on
  it would contradict that (measured on one curated Starship: three of the five proteins LOCALIZER called a compartment for
  rested on a signal peptide of Phobius alone, each with the class ``not_secreted``).
* **Capped at E4.** ``level_hint`` is ``E4`` and the vocabulary's ``ml_prediction`` class cannot be higher (P3);
  ``host_localization_prediction`` is in the policies' ``never_informs_level``. It sets no role, no level, no protein class and
  no EC, and it is **not** a classifier of the virulence axis: nothing of P19 reads it, because no measurement calibrates it.
* **A protein with an ambiguous residue is refused.** Upstream's ``functions.filterX`` replaces every ``B``, ``Z`` and ``X`` at
  random and seeds nothing, so such a protein would get a different answer at every run (measured: three runs of one protein gave
  two different windows and no call). :func:`~funsuite_bgc_np.localizer.assessable` refuses it and the row is ``not_assessed``.

**The row.** ``method`` ``upstream:localizer@1.0.5`` for a call, ``funsuite-heuristic:localizer-scope`` for a row that records
why a protein was not asked (never upstream's label for FunSuite's own statement). ``feature_id`` is the compartment
(``chloroplast``, ``mitochondrion``, ``nucleus``), or ``none`` when LOCALIZER called nothing, or ``not_assessed``. ``score`` is
the probability LOCALIZER printed for a transit peptide; the nucleus has **no probability** (upstream prints motifs for it), so
it is ``None``, never 0. ``q_start`` and ``q_end`` are the transit peptide's window **in the full protein**: LOCALIZER reports
1-based positions in the sequence submitted, which is the mature one, so the signal peptide's length is added back
(:func:`window_in_protein`) and the mature positions are kept in the qualifiers beside them.

The chunks run through the runner's per-key cache. Each chunk keeps LOCALIZER's own table, its console and its input in
``raw/host_localization/<chunk>/``; a new reading (the rows version, the level) re-reads those tables and runs nothing
(:meth:`HostLocalization.reread`). Which proteins are asked about is each protein's *digest*, not the cache key
(:func:`digests_of`), so a protein that becomes secreted, or whose cleavage site moves, is asked again and no other is.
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

from .. import __version__ as FUNSUITE_VERSION
from .. import localizer as lz
from ..annotation_contract import vocabulary
from ..consolidation.models import AnnotationDatabase, heuristic_method
from ..defaults import TOOL_DEFAULTS
from ..host_context import host_context_of, host_gate_reason
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    ToolRunDescription,
    register_annotator,
)
from .gpi_proxy import secretion_policy
from .host_localization_block import HOST_LOCALIZATION_PREDICTION, NO_CALL, NOT_ASSESSED

#: The annotator's id (spec §8), the tool its rows carry and the feature type it writes.
ANNOTATOR = "host_localization"
TOOL = lz.LOCALIZER_TOOL
#: The annotator whose ``signal_peptide`` rows decide the scope and the cut (SignalP 6 through the InterProScan run, or TargetP 2.0:
#: :func:`signal_peptide_sources`; a row of Phobius or of DeepTMHMM2 is of the same feature type and does not count).
SIGNAL_PEPTIDE_ANNOTATOR = "localization"
SIGNAL_PEPTIDE = "signal_peptide"
#: The version of the row rules below: in the reading key, so a change re-reads every cached chunk.
#: 2: only a signal peptide of SignalP 6 or of TargetP 2.0 opens the scope and gives the cut (1: any tool's signal-peptide row did).
ROWS_VERSION = "2"
LEVEL_HINT = "E4"
LEVEL_RULE = (
    "E4: a localization classifier's call is an ML prediction (spec §5, P3), capped at E4; it informs no level and sets no role, and no policy reads it "
    "(it is not a classifier of the virulence axis: no measurement calibrates it)"
)
#: The host track LOCALIZER's positive classes belong to: they are about the inside of a plant cell.
HOST_TRACK = "plant"
#: What the host gate names as the thing that does not occur (``host_gate_reason``'s ``what``).
GATE_WHAT = "LOCALIZER's positive class (a transit peptide or an NLS that acts inside a plant cell)"
#: The feature ids that are not a compartment come from the block module, which owns them (see its docstring).
#: The provenance label of a row FunSuite writes itself, which records why a protein was not asked about.
SCOPE_METHOD = heuristic_method("localizer-scope")
#: The file a chunk keeps and :meth:`HostLocalization.reread` reads again.
TABLE_FILE = lz.TABLE_FILE
MODEL_LABEL = f"{lz.LOCALIZER_TOOL} {lz.LOCALIZER_VERSION} (WEKA {lz.WEKA_VERSION} support vector machines)"
DATABASE_NAME = "LOCALIZER transit-peptide models"

#: How each compartment is worded, and what the reader must not read into it.
COMPARTMENT_LABELS: dict[str, str] = {
    lz.CHLOROPLAST: "chloroplast transit peptide (in the plant cell)",
    lz.MITOCHONDRION: "mitochondrial transit peptide (in the plant cell)",
    lz.NUCLEUS: "nuclear localization signal (in the plant cell)",
}
NO_CALL_LABEL = "no transit peptide and no NLS (in the plant cell)"
NOT_ASSESSED_LABEL = "not assessed by LOCALIZER"
#: The sentence every row carries, so no reader takes a call here for the fungal cell's localization.
PLANT_CELL_NOTE = (
    "LOCALIZER predicts where this protein would go once it is inside a PLANT cell, not where it goes in the fungus that secretes it "
    "(that is the localization annotator's question): fungi have no chloroplast"
)


def _evidence_class() -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[HOST_LOCALIZATION_PREDICTION].emitters if e.annotator == ANNOTATOR)


def options() -> dict[str, Any]:
    """The constants of every run (``TOOL_DEFAULTS["localizer"]``, a constant of the code), a copy."""
    return dict(TOOL_DEFAULTS["localizer"])


def gate_reason(host_context: str) -> str | None:
    """Why LOCALIZER does not run under ``host_context`` (``None``: it does): :func:`~funsuite_bgc_np.host_context.host_gate_reason` for the plant track."""
    return host_gate_reason(host_context, (HOST_TRACK,), GATE_WHAT)


# --------------------------------------------------------------------------------------------------------------------
# The scope: a protein with a signal peptide of SignalP 6 or of TargetP 2.0, cut at its cleavage site


def signal_peptide_sources() -> dict[str, frozenset[str]]:
    """The signal-peptide rows that open the scope, tool to feature ids, the tool the secretion class reads first in front.

    They are the rows reconciliation makes the classical-secretion class from, read from the same ``secretion`` section of the
    policies (:func:`~funsuite_bgc_np.bgc_annotate.gpi_proxy.secretion_policy`): SignalP 6's Sec/SPI row, and TargetP 2.0's
    ``SP`` row as the second opinion. So a protein LOCALIZER is asked about is never one that class calls ``not_secreted``.
    """
    policy = secretion_policy()["secretion"]
    first, second = policy["signal_peptide"], policy["targetp"]
    return {first["tool"]: frozenset(first["feature_ids"]), second["tool"]: frozenset(second["signal_peptide"]["feature_ids"])}


def _counts(row: Mapping[str, Any], sources: Mapping[str, frozenset[str]]) -> bool:
    return row.get("feature_type") == SIGNAL_PEPTIDE and row.get("feature_id") in sources.get(str(row.get("tool")), ())


class SignalPeptide:
    """Where a protein's signal peptide ends, and which tool recorded it.

    ``end`` is the last residue of the signal peptide, 1-based in the full protein, so the mature sequence is
    ``translation[end:]``. It is the greatest ``q_end`` of the protein's signal-peptide rows that count
    (:func:`signal_peptide_sources`): where SignalP and TargetP put the cleavage site at different residues, nothing of
    either's signal peptide is left on the mature sequence.
    """

    __slots__ = ("end", "tool", "method", "feature_id")

    def __init__(self, end: int, tool: str | None, method: str | None, feature_id: str | None) -> None:
        self.end = end
        self.tool = tool
        self.method = method
        self.feature_id = feature_id

    def words(self) -> str:
        return f"{self.tool or 'a signal-peptide row'} cleaves after residue {self.end}"

    def record(self) -> dict[str, Any]:
        return {"end": self.end, "tool": self.tool, "method": self.method, "feature_id": self.feature_id}


def _end(row: Mapping[str, Any]) -> int | None:
    end = row.get("q_end")
    return end if isinstance(end, int) and not isinstance(end, bool) and end >= 1 else None


def signal_peptide_of(rows: Sequence[Mapping[str, Any]]) -> SignalPeptide | None:
    """The signal peptide of one protein from the rows ``localization`` wrote for it, or ``None`` when no row that counts gives a site.

    Only a row of :func:`signal_peptide_sources` counts. The row with the greatest ``q_end`` wins (see :class:`SignalPeptide`),
    and SignalP's where two end at the same residue; a row with no usable ``q_end`` is ignored, so a protein whose only such row
    records no position is recorded ``not_assessed``, never cut at a guess.
    """
    sources = signal_peptide_sources()
    first = next(iter(sources))
    sited = [row for row in rows if _counts(row, sources) and _end(row) is not None]
    if not sited:
        return None
    best = max(sited, key=lambda row: (_end(row), row.get("tool") == first))
    return SignalPeptide(_end(best), best.get("tool"), best.get("method"), best.get("feature_id"))


def _names(tools: Sequence[Any]) -> str:
    return " and ".join(sorted({str(tool) for tool in tools if tool}))


def not_asked_reason(rows: Sequence[Mapping[str, Any]]) -> str:
    """Why LOCALIZER is not asked about a protein whose rows give no signal peptide to cut at (:func:`signal_peptide_of` is ``None``).

    Three cases, each said as it is: a row that counts records no cleavage site; the only signal peptide is one of a tool that
    does not count (Phobius, DeepTMHMM2), which the sentence names; or no signal peptide is recorded at all.
    """
    sources = signal_peptide_sources()
    wanted = " or ".join(sources)
    unsited = [row.get("tool") for row in rows if _counts(row, sources)]
    if unsited:
        return f"{_names(unsited)} recorded a signal peptide with no cleavage site for this protein, so there is no site to cut its mature sequence at"
    others = [row.get("tool") for row in rows if row.get("feature_type") == SIGNAL_PEPTIDE]
    if others:
        return (
            f"a signal peptide is recorded for this protein only by {_names(others)}, which the secretion class does not read: LOCALIZER is asked "
            f"only about a signal peptide {wanted} recorded"
        )
    return "no signal peptide is recorded for this protein, so it is not secreted as far as this run knows"


def scope_of(
    proteins: Mapping[str, ProteinInput], rows: Mapping[str, Mapping[str, Sequence[Mapping[str, Any]]]]
) -> dict[str, tuple[SignalPeptide | None, str | None]]:
    """For every protein of the scope, its signal peptide and why LOCALIZER may not be asked about it (``None``: it may).

    ``rows`` is :attr:`AnnotatorContext.rows`. When ``localization`` did not finish in this step run the annotator cannot know
    which protein is secreted, so every protein is refused with that reason: undefined is not negative.
    """
    recorded = rows.get(SIGNAL_PEPTIDE_ANNOTATOR)
    chosen: dict[str, tuple[SignalPeptide | None, str | None]] = {}
    for key, protein in proteins.items():
        if recorded is None:
            chosen[key] = (None, f"the {SIGNAL_PEPTIDE_ANNOTATOR} annotator did not run in this step run, so no signal peptide is recorded")
            continue
        signal = signal_peptide_of(recorded.get(key, ()))
        if signal is None:
            chosen[key] = (None, not_asked_reason(recorded.get(key, ())))
            continue
        mature = protein.translation[signal.end :]
        reason = lz.assessable(mature)
        if reason is not None:
            chosen[key] = (signal, f"its mature sequence cannot be given to LOCALIZER: {reason}")
            continue
        chosen[key] = (signal, None)
    return chosen


def digests_of(chosen: Mapping[str, tuple[SignalPeptide | None, str | None]]) -> dict[str, str]:
    """A protein's digest: ``skip`` or ``mature:<the residue the signal peptide ends at>``.

    A cached protein is served only while its digest is the current one, so a protein that becomes secreted is asked about, one
    whose cleavage site moves is asked again (its mature sequence is another sequence), and one that is still cut at the same
    place is served from the cache. The scope is therefore NOT in the cache key.
    """
    return {key: ("skip" if reason or signal is None else f"mature:{signal.end}") for key, (signal, reason) in chosen.items()}


def mature_proteins(
    proteins: Mapping[str, ProteinInput], chosen: Mapping[str, tuple[SignalPeptide | None, str | None]]
) -> list[tuple[str, str]]:
    """The (sequence key, mature sequence) pairs LOCALIZER is given, in the order of ``proteins``."""
    pairs: list[tuple[str, str]] = []
    for key, protein in proteins.items():
        signal, reason = chosen.get(key, (None, "not in scope"))
        if reason is None and signal is not None:
            pairs.append((key, protein.translation[signal.end :]))
    return pairs


# --------------------------------------------------------------------------------------------------------------------
# The rows


def window_in_protein(start: int | None, end: int | None, signal_peptide_end: int) -> tuple[int | None, int | None]:
    """The window LOCALIZER reported, mapped from the mature sequence to the full protein (its positions plus the signal peptide's length).

    Verified against upstream on its own ToxA: ``-e -S 20`` on the full protein reports ``62-130`` and ``-M`` on the same protein
    stripped by 20 reports ``42-110``, at the same probability.
    """
    if start is None or end is None:
        return None, None
    return start + signal_peptide_end, end + signal_peptide_end


def _row(
    *,
    feature_id: str,
    feature_label: str,
    method: str,
    tool: str = TOOL,
    tool_version: str = lz.LOCALIZER_VERSION,
    q_start: int | None,
    q_end: int | None,
    score: float | None,
    qualifiers: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "tool": tool,
        "tool_version": tool_version,
        "method": method,
        "db_name": DATABASE_NAME,
        "db_version": f"{lz.LOCALIZER_VERSION} (commit {lz.LOCALIZER_COMMIT[:10]})",
        "feature_type": HOST_LOCALIZATION_PREDICTION,
        "feature_id": feature_id,
        "feature_label": feature_label,
        "q_start": q_start,
        "q_end": q_end,
        "score": score,
        "score_kind": "probability" if score is not None else None,
        "evalue": None,
        "identity": None,
        "q_coverage": None,
        "t_coverage": None,
        "evidence_class": _evidence_class(),
        "level_hint": LEVEL_HINT,
        "qualifiers": dict(qualifiers),
    }


def _common_qualifiers(host_context: str, signal: SignalPeptide | None) -> dict[str, Any]:
    return {
        "polarity": "none",
        "track": HOST_TRACK,
        "host_context": host_context,
        "compartment_of": "plant cell",
        "plant_cell_note": PLANT_CELL_NOTE,
        "signal_peptide": signal.record() if signal is not None else None,
        "model": MODEL_LABEL,
        "mode": "effector (-e -M: the mature sequence is given)",
        "level_rule": LEVEL_RULE,
    }


def call_row(call: lz.LocalizerCall, host_context: str, signal: SignalPeptide) -> dict[str, Any]:
    """The row of one compartment LOCALIZER called for a protein."""
    q_start, q_end = window_in_protein(call.start, call.end, signal.end)
    qualifiers = _common_qualifiers(host_context, signal)
    qualifiers.update(
        {
            "polarity": "positive",
            "compartment": call.compartment,
            "probability": call.probability,
            "probability_printed": call.probability is not None,
            "nls_motifs": list(call.motifs),
            "mature_start": call.start,
            "mature_end": call.end,
            "coordinates": "q_start and q_end are 1-based in the full protein; mature_start and mature_end are LOCALIZER's own, in the mature sequence",
            "window_probability_floor": lz.WINDOW_THRESHOLD,
        }
    )
    if call.compartment == lz.NUCLEUS:
        qualifiers["probability_note"] = "LOCALIZER prints no probability for the nucleus: it finds the NLS with a motif search and NLStradamus"
    return _row(
        feature_id=call.compartment,
        feature_label=COMPARTMENT_LABELS[call.compartment],
        method=lz.localizer_method(),
        tool_version=lz.LOCALIZER_VERSION,
        q_start=q_start,
        q_end=q_end,
        score=call.probability,
        qualifiers=qualifiers,
    )


def no_call_row(host_context: str, signal: SignalPeptide) -> dict[str, Any]:
    """The row of a protein LOCALIZER was asked about and called nothing for (the negative, stated)."""
    qualifiers = _common_qualifiers(host_context, signal)
    qualifiers.update({"compartment": None, "assessed": True, "window_probability_floor": lz.WINDOW_THRESHOLD})
    return _row(
        feature_id=NO_CALL,
        feature_label=NO_CALL_LABEL,
        method=lz.localizer_method(),
        tool_version=lz.LOCALIZER_VERSION,
        q_start=None,
        q_end=None,
        score=None,
        qualifiers=qualifiers,
    )


def not_assessed_row(host_context: str, signal: SignalPeptide | None, reason: str) -> dict[str, Any]:
    """The row of a protein LOCALIZER was not asked about, with the reason. FunSuite's own statement, so FunSuite's own ``method``."""
    qualifiers = _common_qualifiers(host_context, signal)
    qualifiers.update({"compartment": None, "assessed": False, "not_assessed_reason": reason})
    return _row(
        feature_id=NOT_ASSESSED,
        feature_label=NOT_ASSESSED_LABEL,
        method=SCOPE_METHOD,
        tool="funsuite",  # FunSuite's own statement that LOCALIZER was not asked: never LOCALIZER's name on a row it did not produce
        tool_version=FUNSUITE_VERSION,
        q_start=None,
        q_end=None,
        score=None,
        qualifiers=qualifiers,
    )


def rows_from_results(
    results: Sequence[lz.LocalizerResult],
    chosen: Mapping[str, tuple[SignalPeptide | None, str | None]],
    host_context: str,
) -> dict[str, list[dict[str, Any]]]:
    """The rows of every protein of ``chosen``: one per compartment called, else the negative, else ``not_assessed``."""
    by_key = {result.identifier: result for result in results}
    rows: dict[str, list[dict[str, Any]]] = {}
    for key, (signal, reason) in chosen.items():
        if reason is not None or signal is None:
            rows[key] = [not_assessed_row(host_context, signal, reason or "not in scope")]
            continue
        result = by_key.get(key)
        if result is None:
            rows[key] = [not_assessed_row(host_context, signal, "LOCALIZER wrote no line for this protein")]
            continue
        made = [call_row(call, host_context, signal) for call in result.calls]
        rows[key] = made or [no_call_row(host_context, signal)]
    return rows


def database_record() -> AnnotationDatabase:
    """The models a run records (spec §3.4): the pinned commit and the sha256 of the files table every file of which is pinned in it."""
    return AnnotationDatabase(
        name=DATABASE_NAME,
        version=f"{lz.LOCALIZER_VERSION} (commit {lz.LOCALIZER_COMMIT[:10]})",
        sha256=lz.files_table_sha256(),
        version_source="pinned",
    )


def run_parameters(gate: str | None) -> dict[str, Any]:
    """What decides the tool run, which makes the cache key: the pinned commit and files, WEKA, the mode and whether the host gate stopped it.

    Neither the host context nor the scope is here: a plant and a ``both`` run share the same models and the same tables, and which
    protein is asked about is each protein's digest (:func:`digests_of`). A gated run is a different key, so a table is never served to it.
    """
    return {
        "localizer_commit": lz.LOCALIZER_COMMIT,
        "files_table_sha256": lz.files_table_sha256(),
        "weka": lz.WEKA_VERSION,
        "options": options(),
        "window_probability_floor": lz.WINDOW_THRESHOLD,
        "host_gate": gate,
    }


def reading_parameters(host_context: str) -> dict[str, Any]:
    """What decides only how the table is read into rows (the reading key): the rows version, the level and the host context."""
    return {
        "rows_version": ROWS_VERSION,
        "level_hint": LEVEL_HINT,
        "host_context": host_context,
    }


@register_annotator
class HostLocalization(Annotator):
    """``host_localization`` (T831, spec §8 and §32.16): LOCALIZER on the secreted proteins of the scope, plant track only, E4 at most."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = (lz.TOOL,)  # the pinned files of funsuite setup --tools localizer and its helper environment (python, OpenJDK, perl, EMBOSS)
    reads_rows = (SIGNAL_PEPTIDE_ANNOTATOR,)  # the signal_peptide rows that decide the scope and the cut
    chunk_size = 200  # LOCALIZER is serial and starts pepstats, two JVMs and perl for every protein (about a second each)
    cpus_per_chunk = 1  # single-threaded: chunks run side by side

    @classmethod
    def required_tools_for(cls, input_from_step: str | None, host_context: str | None = None) -> tuple[str, ...]:
        """LOCALIZER's files and its environment are verified only under a host context that runs it (``plant`` or ``both``); under ``animal`` or
        ``unknown`` the annotator runs nothing (:func:`gate_reason`), so a host that never installed them runs a sample that declares none."""
        return () if host_context is not None and gate_reason(host_context) is not None else cls.required_tools

    @classmethod
    def host_gate_note(cls, host_context: str) -> str | None:
        return gate_reason(host_context)

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seconds = 0.0
        self._ran = 0
        self._chosen: dict[str, tuple[SignalPeptide | None, str | None]] = {}

    def _scope(self, context: AnnotatorContext) -> dict[str, tuple[SignalPeptide | None, str | None]]:
        with self._lock:
            if self._chosen:
                return self._chosen
        chosen = scope_of(context.proteins, context.rows)
        with self._lock:
            self._chosen = chosen
        return chosen

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        host = host_context_of(context.options)
        gate = gate_reason(host)
        with self._lock:
            self._seconds, self._ran, self._chosen = 0.0, 0, {}
        if gate is not None:
            context.log(f"{ANNOTATOR}: not run, {gate}")
            return AnnotatorDescription(
                tool_version=lz.LOCALIZER_VERSION,
                version_source="pinned",
                parameters=run_parameters(gate),
                reading_parameters=reading_parameters(host),
                tool_runs=(ToolRunDescription(tool=TOOL, not_run_reason=gate),),
                summary=base_summary(host, gate),
            )
        problems = lz.missing_localizer_assets()
        if problems:
            raise lz.LocalizerError(problems[0])
        chosen = self._scope(context)
        asked = sum(1 for signal, reason in chosen.values() if reason is None and signal is not None)
        context.log(
            f"{ANNOTATOR}: LOCALIZER {lz.LOCALIZER_VERSION} (commit {lz.LOCALIZER_COMMIT[:10]}, WEKA {lz.WEKA_VERSION}), effector mode on the mature "
            f"sequence, host context {host}; {asked} of {len(chosen)} protein(s) have a signal peptide {' or '.join(signal_peptide_sources())} recorded and "
            f"are asked about, E4 at most"
        )
        return AnnotatorDescription(
            tool_version=lz.LOCALIZER_VERSION,
            version_source="pinned",
            databases=(database_record(),),
            parameters=run_parameters(None),
            reading_parameters=reading_parameters(host),
            command=(str(lz.SCRIPT), "-e", "-M", "-i", "<chunk.faa>", "-o", "<out>"),
            protein_digests=digests_of(chosen),
            summary=base_summary(host, None),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        host = host_context_of(context.options)
        if gate_reason(host) is not None or not proteins:
            return {protein.seq_key: [] for protein in proteins}
        chosen = {protein.seq_key: self._scope(context).get(protein.seq_key, (None, "not in scope")) for protein in proteins}
        pairs = mature_proteins({protein.seq_key: protein for protein in proteins}, chosen)
        results: list[lz.LocalizerResult] = []
        if pairs:
            started = time.monotonic()
            run = lz.run_localizer(pairs, workdir, context.limit)
            with self._lock:
                self._seconds += time.monotonic() - started
                self._ran += len(pairs)
            results = run.results
        rows = rows_from_results(results, chosen, host)
        return {protein.seq_key: rows[protein.seq_key] for protein in proteins}

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        host = host_context_of(context.options)
        if gate_reason(host) is not None:
            return {protein.seq_key: [] for protein in proteins}
        chosen = {protein.seq_key: self._scope(context).get(protein.seq_key, (None, "not in scope")) for protein in proteins}
        asked = [key for key, (signal, reason) in chosen.items() if reason is None and signal is not None]
        results: list[lz.LocalizerResult] = []
        if asked:
            try:
                results = lz.parse_table((raw_dir / TABLE_FILE).read_text(encoding="utf-8"))
            except OSError as exc:
                raise lz.LocalizerError(f"the kept LOCALIZER table of {raw_dir} is unreadable: {exc}") from exc
            found = {result.identifier for result in results}
            missing = [key for key in asked if key not in found]
            if missing:
                raise lz.LocalizerError(f"the kept LOCALIZER table of {raw_dir} has no line for {len(missing)} protein(s), e.g. {missing[0]}")
        rows = rows_from_results(results, chosen, host)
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
            summary.update(summarize(rows, context.proteins, self._scope(context)))
            summary["tool"] = {
                "version": lz.LOCALIZER_VERSION,
                "commit": lz.LOCALIZER_COMMIT,
                "weka": lz.WEKA_VERSION,
                "proteins_run_now": ran,
                "proteins_from_cache": max(summary["proteins"]["asked"] - ran, 0),
                "wall_time_s": round(seconds, 3),
            }
            by_compartment = summary["by_compartment"]
            context.log(
                f"{ANNOTATOR}: {summary['proteins']['asked']} of {summary['proteins']['in_scope']} protein(s) asked about; "
                f"{by_compartment or 'no compartment'} called in the plant cell; {ran} protein(s) run now"
            )
        return replace(description, summary=summary)


def base_summary(host_context: str, gate: str | None) -> dict[str, Any]:
    """What a run states whether or not LOCALIZER ran: the host context, why it did not run, and the caveats."""
    return {
        "host_context": host_context,
        "ran": gate is None,
        "host_gate_reason": gate,
        "host_track": HOST_TRACK,
        "level_hint": LEVEL_HINT,
        "level_rule": LEVEL_RULE,
        "compartment_of": "plant cell",
        "plant_cell_note": PLANT_CELL_NOTE,
        "scope_rule": (
            "only a protein for which the localization annotator recorded a signal peptide of SignalP 6 or of TargetP 2.0 (the rows the "
            "secretion class is made from), cut at that cleavage site and given to LOCALIZER's effector mode as a mature sequence (-M); a "
            "protein with no such row (a signal peptide only Phobius or DeepTMHMM2 recorded does not count), or with an ambiguous residue "
            "in its mature sequence, is recorded not_assessed with the reason"
        ),
        "window_probability_floor": lz.WINDOW_THRESHOLD,
        "nucleus_has_no_probability": True,
        "rows_version": ROWS_VERSION,
    }


def summarize(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    proteins: Mapping[str, ProteinInput],
    chosen: Mapping[str, tuple[SignalPeptide | None, str | None]],
) -> dict[str, Any]:
    """``metadata.annotator_summaries.host_localization``: the proteins asked about, the compartments called and why the rest were not."""
    by_compartment: dict[str, int] = {}
    genes_by_compartment: dict[str, int] = {}
    asked = called = no_call = not_assessed = gene_rows = 0
    reasons: dict[str, int] = {}
    for key, protein_rows_ in rows.items():
        if key not in proteins:
            continue
        tags = len(proteins[key].locus_tags)
        compartments = {str(row["feature_id"]) for row in protein_rows_}
        if NOT_ASSESSED in compartments:
            not_assessed += 1
        elif NO_CALL in compartments:
            no_call += 1
        for row in protein_rows_:
            gene_rows += tags
            feature = str(row["feature_id"])
            if feature in COMPARTMENT_LABELS:
                by_compartment[feature] = by_compartment.get(feature, 0) + 1
                genes_by_compartment[feature] = genes_by_compartment.get(feature, 0) + tags
            elif feature == NOT_ASSESSED:
                reason = str(row["qualifiers"].get("not_assessed_reason") or "not recorded")
                reasons[reason] = reasons.get(reason, 0) + 1
        if compartments & set(COMPARTMENT_LABELS):
            called += 1
    for signal, reason in chosen.values():
        if reason is None and signal is not None:
            asked += 1
    return {
        "proteins": {
            "in_scope": len(proteins),
            "asked": asked,
            "called_a_compartment": called,
            "no_call": no_call,
            "not_assessed": not_assessed,
        },
        "genes": len({tag for protein in proteins.values() for tag in protein.locus_tags}),
        "by_compartment": dict(sorted(by_compartment.items())),
        "genes_by_compartment": dict(sorted(genes_by_compartment.items())),
        "not_assessed_reasons": dict(sorted(reasons.items())),
        "rows": {"gene_rows": gene_rows},
    }


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite localizer`)

#: The table `funsuite localizer` writes: one line per protein, the query first.
STANDALONE_TABLE = "localizer.tsv"
STANDALONE_RECORD = "localizer.json"
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "compartments",
    "chloroplast_probability",
    "chloroplast_window",
    "mitochondrion_probability",
    "mitochondrion_window",
    "nls_motifs",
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


def run_localizer_command(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    limit: Any,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
) -> dict[str, Any]:
    """``funsuite localizer``: run LOCALIZER on ``proteins`` and write :data:`STANDALONE_TABLE`, :data:`STANDALONE_RECORD` and
    LOCALIZER's own files (``raw/``) in ``out_dir``.

    The sequences are taken as given and are passed with ``-M``: the command does not cut a signal peptide, because it has no
    annotation to cut at, and the record says so. The host gate is the annotator's, not the command's (a person who runs the tool
    asked for it, and the record says so). ``identities`` maps a query (a sequence key) to its locus tags and BGC ids. Returns the record.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    run = lz.run_localizer(list(proteins), raw, limit)
    lines = ["\t".join(STANDALONE_COLUMNS)]
    counts: dict[str, int] = {}
    called = 0
    for result in run.results:
        tags, bgcs = (identities or {}).get(result.identifier, ((), ()))
        chloroplast = result.call(lz.CHLOROPLAST)
        mitochondrion = result.call(lz.MITOCHONDRION)
        nucleus = result.call(lz.NUCLEUS)
        for compartment in result.compartments:
            counts[compartment] = counts.get(compartment, 0) + 1
        if result.calls:
            called += 1
        values = {
            "query": result.identifier,
            "locus_tags": list(tags),
            "bgc_ids": list(bgcs),
            "compartments": list(result.compartments),
            "chloroplast_probability": None if chloroplast is None else chloroplast.probability,
            "chloroplast_window": None if chloroplast is None else f"{chloroplast.start}-{chloroplast.end}",
            "mitochondrion_probability": None if mitochondrion is None else mitochondrion.probability,
            "mitochondrion_window": None if mitochondrion is None else f"{mitochondrion.start}-{mitochondrion.end}",
            "nls_motifs": [] if nucleus is None else list(nucleus.motifs),
            "level_hint": LEVEL_HINT,
        }
        lines.append("\t".join(_cell(values[column]) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    record = {
        "tool": TOOL,
        "tool_version": lz.LOCALIZER_VERSION,
        "method": lz.localizer_method(),
        "commit": lz.LOCALIZER_COMMIT,
        "weka": lz.WEKA_VERSION,
        "options": options(),
        "paper": f"doi:{lz.LOCALIZER_PAPER_DOI}",
        "queries": len(proteins),
        "queries_with_a_compartment": called,
        "by_compartment": dict(sorted(counts.items())),
        "compartment_of": "plant cell",
        "plant_cell_note": PLANT_CELL_NOTE,
        "nucleus_has_no_probability": True,
        "coordinates": "1-based in the sequences given, which LOCALIZER was told are already mature (-M)",
        "signal_peptide": "not cut by this command: it takes the sequences as given. The host_localization annotator cuts at the cleavage site "
        "the localization annotator recorded and maps the positions back to the full protein.",
        "host_gate": "not applied by the standalone command: LOCALIZER's positive classes are about the inside of a plant cell (host_context plant "
        "or both); a call on any other input is uncalibrated",
        "level_hint": LEVEL_HINT,
        "command": list(run.command),
        "wall_time_s": run.seconds,
        "table": STANDALONE_TABLE,
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
