"""The status level of a step, from what the step recorded (T452, audit C19, Claude Science Q9.4).

Every step ends with ONE word for itself: ``complete``, ``degraded`` or ``failed`` (:class:`~funsuite_bgc_np.consolidation.models.StepStatus`,
written to the step's own report as ``step_status``, printed by :meth:`~funsuite_bgc_np.reporting.PipelineReporter.complete_step`, shown by
the web). This module builds it. The rule that turns tools into a level is
:func:`~funsuite_bgc_np.consolidation.models.level_for_tools`, the contract next to the model it validates; here live the derivations, one per
step, and the sentence that says it.

Nothing is inferred. A tool entry is counted from what the step already wrote: ``metadata.<tool>_error`` / ``<tool>_http_status`` (a tool's
own failure message), ``metadata.withheld`` (a structure kept from a tool on purpose), the structure warnings, the tool runs of BGC Annotate
and the consolidation's records of the MIBiG search, BiG-SCAPE and CoreFinder. An item that lacks a result and has no recorded reason is
counted as missing with the reason ``None`` ("The record gives no reason."), never given one. The per-record states mirror the web's own
(``web/src/utils/toolStates.ts``, decision 52): ``tests/test_step_status.py`` and ``web/src/tests/stepStatus.test.mjs`` pin both to the same
golden counts over the real records of the T429 and T430 scenario trees, so the level the step writes and the states the web draws cannot drift.

An item is **eligible** for a tool when the tool was asked about it. A structure withheld on purpose (partial, or a route that holds no
structure: ``metadata.withheld``), a record with no predicted SMILES and a tool the run was told to skip (``skipped (--skip-<tool> ...)``, an
opt-in tool left off) never degrade a step: they are not eligible, or not asked.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .consolidation.models import (
    CLASSYFIRE_STEREO_FREE_TEXT,
    GENE_PREDICTION_NO_GENE_FLAG,
    STEP_STATUS_METHOD,
    BgcAnnotateReport,
    BioactivityPropertiesReport,
    ChemicalClassificationReport,
    ChemicalStructureReport,
    ConsolidatedSampleReport,
    GenePredictionReport,
    RestServiceSummary,
    StepStatus,
    StepStatusLevel,
    StepStatusReason,
    StepStatusUnit,
    StepToolState,
    StepToolStatus,
    level_for_tools,
)
from .pipeline_steps import (
    BGC_ANNOTATE,
    CHEMICAL_STRUCTURE,
    step_position,
    step_title,
)

__all__ = [
    "REQUIRED_TOOLS",
    "STEP_STATUS_ICONS",
    "Tally",
    "annotate_status",
    "bioactivity_status",
    "build_status",
    "classification_status",
    "describe",
    "failed_status",
    "gene_prediction_status",
    "mining_status",
    "rest_response",
    "rest_summary",
    "status_line",
    "structure_status",
]

#: The first words of a ``<tool>_error`` the run wrote because it was told not to run the tool (``chemical_classification.skipped_reason``,
#: ``BGC_MAC_SKIPPED_REASON``, ``ADMET_AI_SKIPPED_REASON``, the structure step's ``skipped (--skip-...)``): the producer's own word
#: (the web's ``SKIPPED_PREFIX``; ``tests/test_step_status.py`` pins both to the producers' texts).
SKIPPED_PREFIX = "skipped ("

#: ``metadata.<service>_error`` of a record with no predicted SMILES (``chemical_classification.NO_SMILES_REASON``).
NO_SMILES_REASON = "no predicted SMILES"

#: What a mining tool the job asked for and the report holds nothing of says (the web's ``MINING_NOT_FOUND_TEXT``).
MINING_NOT_FOUND_REASON = "The job asked for it, but the report holds no output of it."

#: The tools a step cannot do its job without: when one of them returns nothing for every item it was asked about, the step is ``failed``.
#: Chemical Structure: the structure routing (it decides every engine). BGC Annotate: reconciliation (it decides every gene's role and level).
#: No other tool is required: ClassyFire answering none of four SMILES is ``degraded``, the NP-Classifier and rule classes are in the report.
REQUIRED_TOOLS: dict[str, tuple[str, ...]] = {
    CHEMICAL_STRUCTURE: ("structure_routing",),
    BGC_ANNOTATE: ("annotation_reconcile",),
}

#: Gene Prediction declares no required tool here: the strategy marks the tools it cannot do without (``GenePredictorRun.required``: the one predictor of
#: a single-predictor strategy, the consensus of a combining one), so a combination that survives the loss of a predictor is ``degraded``,
#: not ``failed`` (``gene_prediction_status``).

#: The terminal marks of a level (the reporter's ``✓`` for done, ``⚠`` for a warning, ``✗`` for an error).
STEP_STATUS_ICONS: dict[str, str] = {"complete": "✓", "degraded": "⚠", "failed": "✗"}

#: How many characters of one recorded reason the one-line summary quotes (the full text stays in ``tools[].reasons``).
SUMMARY_REASON_CHARS = 200

_UNIT_WORDS: dict[str, tuple[str, str]] = {"bgc": ("BGC", "BGCs"), "tool_run": ("run", "runs")}


# ---------------------------------------------------------------------------------------------------------------------
# Counting one tool over its items
# ---------------------------------------------------------------------------------------------------------------------


@dataclass
class Tally:
    """The items one tool was asked about, counted: ``answered``, ``missing`` (with the reason of each) and ``not_asked`` (the run was told
    not to run the tool: its reason is kept). Items that are not eligible (withheld, no SMILES) are simply not added."""

    tool: str
    label: str
    required: bool = False
    supporting: bool = False
    note: str | None = None
    caveat: str | None = None
    rest: RestServiceSummary | None = None
    answered: int = 0
    missing: list[tuple[str | None, int | None]] = field(default_factory=list)
    not_asked: list[str | None] = field(default_factory=list)

    def add_answered(self) -> None:
        self.answered += 1

    def add_missing(self, reason: str | None, http_status: int | None = None) -> None:
        self.missing.append((reason, http_status))

    def add_not_asked(self, reason: str | None) -> None:
        self.not_asked.append(reason)

    def entry(self) -> StepToolStatus:
        eligible = self.answered + len(self.missing)
        if eligible == 0:
            state: StepToolState = "not_requested" if self.not_asked else "no_items"
            reasons = _reasons((reason, None) for reason in self.not_asked if reason is not None) if state == "not_requested" else []
        else:
            state = "answered" if not self.missing else "failed" if self.answered == 0 else "degraded"
            reasons = _reasons(self.missing)
        return StepToolStatus(
            tool=self.tool,
            label=self.label,
            state=state,
            required=self.required,
            supporting=self.supporting,
            eligible=eligible,
            answered=self.answered,
            missing=len(self.missing),
            reasons=reasons,
            note=self.note,
            caveat=self.caveat,
            rest=self.rest,
        )


def _reasons(items: Iterable[tuple[str | None, int | None]]) -> list[StepStatusReason]:
    """The distinct ``(reason, http status)`` pairs of ``items`` with their counts, the most common first (ties keep their first-seen order)."""
    counts: Counter[tuple[str | None, int | None]] = Counter(items)
    order = {key: index for index, key in enumerate(dict.fromkeys(counts))}
    return [
        StepStatusReason(reason=reason, http_status=status, count=count)
        for (reason, status), count in sorted(counts.items(), key=lambda pair: (-pair[1], order[pair[0]]))
    ]


def _text(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _has_text(*values: Any) -> bool:
    return any(_text(value) is not None for value in values)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and abs(value) != float("inf")


def _service_error(metadata: Mapping[str, Any], service: str) -> tuple[str | None, int | None]:
    """``(message, http status)`` of ``metadata.<service>_error`` / ``<service>_http_status``: the web's ``serviceReason``."""
    message = _text(metadata.get(f"{service}_error"))
    status = metadata.get(f"{service}_http_status")
    return message, status if isinstance(status, int) and not isinstance(status, bool) else None


def _withheld(metadata: Mapping[str, Any], consumer: str) -> str | None:
    """``metadata.withheld[<consumer>]`` (the web's ``withheldReason``)."""
    withheld = metadata.get("withheld")
    return _text(withheld.get(consumer)) if isinstance(withheld, Mapping) else None


def _absent_service(tally: Tally, metadata: Mapping[str, Any], service: str, *, withheld_key: str | None, no_smiles: bool = False) -> None:
    """Count a record that holds no answer of ``service``: withheld on purpose or no SMILES (not eligible), skipped (not asked), a
    recorded failure, or no recorded reason (the web's ``missing`` and ``no_answer``)."""
    if withheld_key is not None and _withheld(metadata, withheld_key):
        return
    message, status = _service_error(metadata, service)
    if message is not None:
        if message.startswith(SKIPPED_PREFIX):
            tally.add_not_asked(message)
        elif message != NO_SMILES_REASON:
            tally.add_missing(message, status)
        return
    if no_smiles:
        return
    tally.add_missing(None)


# ---------------------------------------------------------------------------------------------------------------------
# REST provenance
# ---------------------------------------------------------------------------------------------------------------------


def rest_response(
    service: str,
    *,
    source: str | None,
    http_status: int | None,
    headers: Mapping[str, str] | None,
    body: bytes | None,
    service_version: str | None,
    retrieved_at: str | None,
    note: str | None = None,
) -> dict[str, Any]:
    """The :class:`~funsuite_bgc_np.consolidation.models.RestResponse` record of one answer of a REST service (T452), as a plain dict for
    the record that carries it: ``reproducible`` is ``False``; ``response_sha256`` is the SHA-256 of ``body``, the response exactly as it was
    received (``None`` when the body is not held: an answer from a cache entry written before T452); ``server_header`` the ``Server`` header
    verbatim, when the service sent one; ``service_version`` what the service states in its own answer (``None`` where it states none)."""
    server = None
    for name, value in (headers or {}).items():
        if name.lower() == "server" and _text(value):
            server = _text(value)
    return {
        "reproducible": False,
        "service": service,
        "source": source,
        "http_status": http_status,
        "response_sha256": hashlib.sha256(body).hexdigest() if body is not None else None,
        "response_bytes": len(body) if body is not None else None,
        "server_header": server,
        "service_version": _text(service_version),
        "retrieved_at": retrieved_at,
        "note": note,
    }


def rest_summary(service: str, responses: Iterable[Mapping[str, Any] | None]) -> RestServiceSummary | None:
    """What a step says about the REST ``service`` it used: the answers it received (each a ``RestResponse`` record), how many carry a
    response hash, the distinct service versions, ``Server`` headers and hosts. ``None`` when no answer was received (nothing to label)."""
    answers = [response for response in responses if isinstance(response, Mapping)]
    if not answers:
        return None

    def distinct(key: str) -> list[str]:
        return sorted({text for answer in answers if (text := _text(answer.get(key))) is not None})

    return RestServiceSummary(
        service=service,
        answers=len(answers),
        answers_with_hash=sum(1 for answer in answers if _text(answer.get("response_sha256")) is not None),
        service_versions=distinct("service_version"),
        server_headers=distinct("server_header"),
        sources=distinct("source"),
    )


# ---------------------------------------------------------------------------------------------------------------------
# The sentence
# ---------------------------------------------------------------------------------------------------------------------


def _quote(reasons: Sequence[StepStatusReason]) -> str:
    """The first recorded reason (cut at :data:`SUMMARY_REASON_CHARS`), with how many other reasons the tool has."""
    if not reasons:
        return ""
    first = reasons[0].reason or "the record gives no reason"
    if len(first) > SUMMARY_REASON_CHARS:
        first = first[: SUMMARY_REASON_CHARS - 1].rstrip() + "…"
    others = len(reasons) - 1
    return f" ({first}{f'; +{others} other reason(s)' if others else ''})"


def describe(level: StepStatusLevel, tools: Sequence[StepToolStatus], unit: StepStatusUnit = "bgc") -> str:
    """The one sentence a status says (``StepStatus.summary``), composed from the tools and nothing else.

    A tool with items that lack a result says how many and why (the first recorded reason, the rest counted); a tool the run did not ask
    for is named at the end. ``complete`` names the tools that answered every eligible item.
    """
    one, many = _UNIT_WORDS[unit]
    parts: list[str] = []
    for tool in tools:
        if tool.state in ("degraded", "failed") and tool.eligible is not None:
            parts.append(f"{tool.label} answered {tool.answered} of {tool.eligible} {one if tool.eligible == 1 else many}{_quote(tool.reasons)}")
        elif tool.state == "failed":
            parts.append(f"{tool.label} failed{_quote(tool.reasons)}")
    answered = [tool.label for tool in tools if tool.state == "answered" and not tool.supporting]
    not_asked = [tool.label for tool in tools if tool.state == "not_requested"]
    sentence = "; ".join(parts)
    if level == "complete":
        sentence = (
            f"Every asked tool answered every eligible item ({', '.join(answered)})."
            if answered
            else "Nothing was eligible for the tools this run asked for."
        )
    else:
        if not parts:
            sentence = "No tool answered."
        elif answered:
            sentence += f". Answered every eligible item: {', '.join(answered)}"
        sentence += "."
    for tool in tools:
        if tool.caveat:
            sentence += f" {tool.caveat}"
    if not_asked:
        sentence += f" Not requested: {', '.join(not_asked)}."
    return sentence


def build_status(tools: Sequence[StepToolStatus], unit: StepStatusUnit = "bgc") -> StepStatus:
    """The :class:`StepStatus` of a step with these ``tools``: the level is :func:`level_for_tools`, the summary :func:`describe`."""
    listed = list(tools)
    level = level_for_tools(listed)
    return StepStatus(level=level, method=STEP_STATUS_METHOD, unit=unit, summary=describe(level, listed, unit), tools=listed)


def failed_status(reason: str) -> StepStatus:
    """The status of a step that stopped before it wrote a report (the web job's stage record, the CLI's end-of-step line): ``failed``,
    with the reason the step gave, and no tool counts (none were made)."""
    return StepStatus(level="failed", method=STEP_STATUS_METHOD, unit="bgc", summary=reason.strip() or "The step stopped before it wrote its report.")


def status_line(step_id: str, status: StepStatus | None) -> str:
    """``⚠ Step 4/5 degraded — Chemical Classification: ClassyFire answered 0 of 4 BGCs (...)``: the line a step ends with.

    A step with no status (a command that writes no report, a report written before T452) ends with the plain ``✓ Step 4/5 complete`` of
    before: it says nothing about its level."""
    if status is None:
        return f"✓ {step_position(step_id)} complete — {step_title(step_id)}"
    return f"{STEP_STATUS_ICONS[status.level]} {step_position(step_id)} {status.level} — {step_title(step_id)}: {status.summary}"


# ---------------------------------------------------------------------------------------------------------------------
# Chemical Classification (BGC-MAC, NP-Classifier, ClassyFire, CHAMOIS)
# ---------------------------------------------------------------------------------------------------------------------


def classification_status(report: ChemicalClassificationReport) -> StepStatus:
    """Chemical Classification: NP-Classifier and ClassyFire are asked about each BGC with a whole predicted SMILES, BGC-MAC and CHAMOIS (opt-in)
    about each BGC with an antiSMASH region (they read it: a BGC antiSMASH did not predict is not eligible, T631 for CHAMOIS, T634 for BGC-MAC). The
    MIBiG-hit class and the rule class read the report and cannot fail, so they are not tools of the status."""
    npc = Tally("npclassifier", "NP-Classifier")
    cf = Tally("classyfire", "ClassyFire")
    mac = Tally("bgc_mac", "BGC-MAC")
    chamois = Tally("chamois", "CHAMOIS")
    npc_c = Tally("npclassifier_curated", "NP-Classifier (curated compounds)", note="Counts curated compounds, not BGCs (T603).")
    cf_c = Tally("classyfire_curated", "ClassyFire (curated compounds)", note="Counts curated compounds, not BGCs (T603).")
    cf_responses: list[Mapping[str, Any] | None] = []
    cf_stereo_free = 0
    chamois_not_requested = 0
    for cc in report.classifications:
        meta = cc.metadata
        if _has_text(cc.npclassifier_pathway, cc.npclassifier_superclass, cc.npclassifier_class):
            npc.add_answered()
        else:
            _absent_service(npc, meta, "npclassifier", withheld_key="npclassifier")
        if _has_text(cc.classyfire_kingdom, cc.classyfire_superclass, cc.classyfire_class, cc.classyfire_subclass):
            cf.add_answered()
            block = meta.get("classyfire")
            cf_responses.append(block.get("response") if isinstance(block, Mapping) else None)
            # An answer of the entity without stereochemistry counts as answered (T462, decision 57) and is said so.
            if isinstance(block, Mapping) and block.get("matched_on") == "stereo_free_inchikey":
                cf_stereo_free += 1
        else:
            _absent_service(cf, meta, "classyfire", withheld_key="classyfire")
        if _has_text(cc.bgc_mac_prediction):
            mac.add_answered()
        else:
            mac_message, _mac_status = _service_error(meta, "bgc_mac")
            if meta.get("bgc_mac_requested") is True and mac_message is not None and mac_message.startswith(SKIPPED_PREFIX):
                # BGC-MAC is not run for a BGC antiSMASH did not predict (T634, board decision 74): the BGC is not eligible, so it is neither answered
                # nor missing. A run that asked for BGC-MAC writes a `skipped (` error for this rule alone (the opt-in and `--skip-bgc-mac` texts are
                # written only when `bgc_mac_requested` is false).
                pass
            else:
                _absent_service(mac, meta, "bgc_mac", withheld_key=None)
        for compound in cc.curated_compounds or []:
            # a curated compound (T603) is asked of both services on its own: its own tallies, counted in compounds
            for tally, service, labels in (
                (npc_c, "npclassifier", (compound.npclassifier_pathway, compound.npclassifier_superclass, compound.npclassifier_class)),
                (cf_c, "classyfire", (compound.classyfire_kingdom, compound.classyfire_superclass, compound.classyfire_class, compound.classyfire_subclass)),
            ):
                if _has_text(*labels):
                    tally.add_answered()
                else:
                    _absent_service(tally, compound.metadata, service, withheld_key=service)
        if cc.chamois is not None:
            chamois.add_answered()
        else:
            message, _status = _service_error(meta, "chamois")
            if message is not None and message.startswith(SKIPPED_PREFIX):
                # CHAMOIS is not run for a BGC antiSMASH did not predict (T631, board decision 73): the BGC is not eligible, so it is
                # neither answered nor missing. Opt-in CHAMOIS has no `--skip` flag, so this prefix is that rule's text alone.
                pass
            elif message is not None:
                chamois.add_missing(message)
            elif meta.get("chamois_requested") is False:
                chamois_not_requested += 1
            elif meta.get("chamois_requested") is True:
                chamois.add_missing(None)
    if chamois_not_requested and not (chamois.answered or chamois.missing):
        chamois.add_not_asked(_text(report.metadata.get("chamois_reason")))
    cf.rest = rest_summary("ClassyFire", cf_responses)
    if cf_stereo_free:
        one, many = _UNIT_WORDS["bgc"]
        cf.caveat = f"{CLASSYFIRE_STEREO_FREE_TEXT}: {cf_stereo_free} of {cf.answered} {one if cf.answered == 1 else many} with a ClassyFire answer."
    unrecorded = sum(1 for response in cf_responses if response is None)
    if cf.rest is not None and unrecorded:
        cf.note = f"{unrecorded} of {len(cf_responses)} answer(s) come from a cache entry written before the response hash was recorded."
    curated = [tally.entry() for tally in (npc_c, cf_c) if tally.answered or tally.missing or tally.not_asked]
    return build_status([tally.entry() for tally in (npc, cf, mac, chamois)] + curated)


# ---------------------------------------------------------------------------------------------------------------------
# Bioactivity & Properties (PIKAChU, ADMET-AI, Deep-PK)
# ---------------------------------------------------------------------------------------------------------------------


def bioactivity_status(report: BioactivityPropertiesReport) -> StepStatus:
    """Bioactivity & Properties: PIKAChU (molecular weight) and ADMET-AI are asked about each BGC with a whole predicted SMILES, Deep-PK (opt-in)
    likewise. The bioactivity scores and predicted targets have no tool (``not_computed``) and are not part of the status."""
    mw = Tally("pikachu", "PIKAChU")
    admet = Tally("admet_ai", "ADMET-AI")
    deeppk = Tally("deeppk", "Deep-PK")
    deeppk_responses: list[Mapping[str, Any] | None] = []
    deeppk_not_requested = 0
    for bp in report.predictions:
        meta = bp.metadata
        no_smiles = not _has_text(bp.predicted_structure_smiles)
        if _is_number(bp.molecular_weight):
            mw.add_answered()
        else:
            _absent_service(mw, meta, "molecular_weight", withheld_key="molecular_weight", no_smiles=no_smiles)
        if any(_is_number(value) for value in (bp.logp, bp.tpsa, bp.hbd, bp.hba, bp.qed, bp.lipinski_violations)):
            admet.add_answered()
        else:
            _absent_service(admet, meta, "admet_ai", withheld_key="admet_ai", no_smiles=no_smiles)
        if bp.deeppk is not None:
            deeppk.add_answered()
            deeppk_responses.append(bp.deeppk.response.model_dump() if bp.deeppk.response is not None else None)
        elif _withheld(meta, "deeppk"):
            continue
        else:
            message, status = _service_error(meta, "deeppk")
            if message is not None:
                deeppk.add_missing(message, status)
            elif meta.get("deeppk_requested") is False:
                deeppk_not_requested += 1
            elif not no_smiles:
                deeppk.add_missing(None)
    if deeppk_not_requested and not (deeppk.answered or deeppk.missing):
        deeppk.add_not_asked(_text((report.metadata.get("deeppk") or {}).get("reason")))
    # the curated compounds of a curated BGC (T604) are asked of the same tools on their own: their tallies count compounds, not BGCs
    note = "Counts curated compounds, not BGCs (T604)."
    mw_c = Tally("pikachu_curated", "PIKAChU (curated compounds)", note=note)
    admet_c = Tally("admet_ai_curated", "ADMET-AI (curated compounds)", note=note)
    deeppk_c = Tally("deeppk_curated", "Deep-PK (curated compounds)", note=note)
    for bp in report.predictions:
        for compound in bp.curated_compounds or []:
            meta = compound.metadata
            if _is_number(compound.molecular_weight):
                mw_c.add_answered()
            else:
                _absent_service(mw_c, meta, "molecular_weight", withheld_key="molecular_weight")
            if any(_is_number(value) for value in (compound.logp, compound.tpsa, compound.hbd, compound.hba, compound.qed, compound.lipinski_violations)):
                admet_c.add_answered()
            else:
                _absent_service(admet_c, meta, "admet_ai", withheld_key="admet_ai")
            if compound.deeppk is not None:
                deeppk_c.add_answered()
                deeppk_responses.append(compound.deeppk.response.model_dump() if compound.deeppk.response is not None else None)
            elif _withheld(meta, "deeppk"):
                continue
            else:
                message, status = _service_error(meta, "deeppk")
                if message is not None:
                    deeppk_c.add_missing(message, status)
                elif meta.get("deeppk_requested") is False:
                    deeppk_c.add_not_asked(_text((report.metadata.get("deeppk") or {}).get("reason")))
                else:
                    deeppk_c.add_missing(None)
    deeppk.rest = rest_summary("Deep-PK", deeppk_responses)
    unrecorded = sum(1 for response in deeppk_responses if response is None)
    if deeppk.rest is not None and unrecorded:
        deeppk.note = f"{unrecorded} of {len(deeppk_responses)} answer(s) come from a cache entry written before the response hash was recorded."
    curated = [tally.entry() for tally in (mw_c, admet_c, deeppk_c) if tally.answered or tally.missing or tally.not_asked]
    return build_status([tally.entry() for tally in (mw, admet, deeppk)] + curated)


# ---------------------------------------------------------------------------------------------------------------------
# Chemical Structure (structure routing, RAIChU, BGC-MAP, RiPP hunter, PARAS)
# ---------------------------------------------------------------------------------------------------------------------

_ROUTE_WITH_STRUCTURE = "A_ASSEMBLE"


def _structure_problems(prediction: Any, *stages: str) -> list[str]:
    """The messages of the record's Chemical Structure warnings of these stages (``metadata.chemical_structure_warnings``), then each of
    ``raichu_details``' ``region_parse_error`` and ``error`` that no warning already says: the web's ``chemicalStructureProblems``."""
    messages: list[str] = []
    recorded = prediction.metadata.get("chemical_structure_warnings")
    if isinstance(recorded, list):
        for entry in recorded:
            if isinstance(entry, Mapping) and entry.get("stage") in stages and (message := _text(entry.get("message"))):
                messages.append(message)
    details = prediction.raichu_details or {}
    for stage, key in (("raichu-region", "region_parse_error"), ("raichu-structure", "error")):
        message = _text(details.get(key))
        if message and stage in stages and not any(message in known for known in messages):
            messages.append(message)
    return messages


def structure_status(report: ChemicalStructureReport) -> StepStatus:
    """Chemical Structure: the structure routing is asked about every BGC, RAIChU about each BGC whose locus route is Assembled, BGC-MAP about each
    structure RAIChU drew whole, the RiPP hunter about each BGC the route sent to it and PARAS (on by default since T453; a run with `--no-paras` is `not_requested`) about each BGC with an A domain.
    The A-domain predictors are not a tool of the status: a locus with no A domain has nothing to call."""
    routing = Tally("structure_routing", "Structure routing", required=True)
    raichu = Tally("raichu", "RAIChU")
    bgc_map = Tally("bgc_map", "BGC-MAP")
    ripp = Tally("ripp_hunter", "RiPP precursor hunter")
    paras = Tally("paras", "PARAS")
    for sp in report.predictions:
        meta = sp.metadata
        route = sp.structure_route
        smiles = _has_text(sp.predicted_structure_smiles)
        # structure routing
        if route is not None:
            routing.add_answered()
        else:
            routing.add_missing("; ".join(_structure_problems(sp, "routing")) or None)
        # RAIChU: asked for the Assembled route only; a record that holds a structure answered whatever its route
        if smiles:
            raichu.add_answered()
        elif route == _ROUTE_WITH_STRUCTURE:
            message, status = _service_error(meta, "raichu")
            if message is not None and message.startswith(SKIPPED_PREFIX):
                raichu.add_not_asked(message)
            elif message is not None:
                raichu.add_missing(message, status)
            else:
                raichu.add_missing("; ".join(_structure_problems(sp, "raichu-structure", "raichu-region")) or None)
        # BGC-MAP: asked for a whole structure of the Assembled route
        if _is_number(sp.bgc_map_match_score):
            bgc_map.add_answered()
        elif route == _ROUTE_WITH_STRUCTURE and not _withheld(meta, "bgc_map"):
            message, status = _service_error(meta, "bgc_map")
            if message is not None and message.startswith(SKIPPED_PREFIX):
                bgc_map.add_not_asked(message)
            elif smiles:
                bgc_map.add_missing(message, status)
        # RiPP hunter: the route planned it (`ripp_hunter_method` is written exactly then); only a recorded failure is a missing result:
        # a hunter that ran and found no core peptide gave a (negative) answer.
        if route is not None and _text(meta.get("ripp_hunter_method")) is not None:
            message, status = _service_error(meta, "ripp_hunter")
            details = sp.raichu_details or {}
            failure = message if message is not None and not message.startswith(SKIPPED_PREFIX) else None
            if failure is None and message is None:
                failure = "; ".join(_structure_problems(sp, "ripp-hunter")) or None
                if failure is None and _text(details.get("error")) and details.get("source_mode") == "none":
                    failure = _text(details.get("error"))
            if message is not None and message.startswith(SKIPPED_PREFIX):
                ripp.add_not_asked(message)
            elif failure is not None:
                ripp.add_missing(failure, status)
            else:
                ripp.add_answered()
        # PARAS: only on a run that asked for it
        if meta.get("paras_requested") is True and any(domain.domain_type == "A" for domain in sp.a_domains):
            if any("paras" in (call.tool or "").lower() for domain in sp.a_domains for call in (domain.predictor_calls or [])):
                paras.add_answered()
            else:
                paras.add_missing("; ".join(_structure_problems(sp, "paras")) or None)
    # PARAS is on by default (T453, decision 56): a run that asked for it records `metadata.paras` and `paras_requested` on each record; none
    # of it means a run with `--no-paras` (or `paras.enabled: false`) or a report written before T453, so the tool is `not_requested` and never
    # degrades the step. A domain PARAS declined (a call under the floor, `null`) is not a failure: the other predictors answered.
    if report.predictions and not isinstance(report.metadata.get("paras"), Mapping) and not (paras.answered or paras.missing):
        paras.add_not_asked(None)
    return build_status([tally.entry() for tally in (routing, raichu, bgc_map, ripp, paras)])


# ---------------------------------------------------------------------------------------------------------------------
# BGC Annotate (the annotators and reconciliation)
# ---------------------------------------------------------------------------------------------------------------------


def annotate_status(report: BgcAnnotateReport) -> StepStatus:
    """BGC Annotate: one entry per annotator tool run (``done`` answered, ``failed`` failed with the recorded reason, ``not_requested``: an
    opt-in annotator left off or a licensed tool the user did not choose at setup) and reconciliation, the step's required tool. An annotator's run is one
    item: no per-item counts, the note says how many proteins it found a row for."""
    from .bgc_annotate.reconcile import RECONCILE_ANNOTATOR  # lazy: reconciliation loads its policy files

    per_annotator = Counter(run.annotator for run in report.tool_runs)
    tools: list[StepToolStatus] = []
    for run in report.tool_runs:
        reconcile = run.annotator == RECONCILE_ANNOTATOR
        name = run.annotator if per_annotator[run.annotator] == 1 else f"{run.annotator}/{run.tool}"
        label = "Reconciliation" if reconcile else name
        state: StepToolState = "answered" if run.status == "done" else "failed" if run.status == "failed" else "not_requested"
        note = (
            f"{run.keys_with_rows or 0} of {run.keys_searched or 0} protein(s) with a row"
            if run.status == "done" and not reconcile and run.keys_searched is not None
            else None
        )
        tools.append(
            StepToolStatus(
                tool=name,
                label=label,
                state=state,
                required=reconcile,
                supporting=reconcile,
                reasons=[StepStatusReason(reason=_text(run.reason), count=1)] if state != "answered" else [],
                note=note,
            )
        )
    exports = report.metadata.get("exports")
    export_status = exports.get("status") if isinstance(exports, Mapping) else None
    if export_status == "written":
        tools.append(StepToolStatus(tool="exports", label="Exports (TSV, GFF3, GenBank)", state="answered", supporting=True))
    elif export_status == "failed":
        tools.append(
            StepToolStatus(
                tool="exports",
                label="Exports (TSV, GFF3, GenBank)",
                state="failed",
                supporting=True,
                reasons=[StepStatusReason(reason=_text(exports.get("reason")), count=1)],
            )
        )
    return build_status(tools, unit="tool_run")


# ---------------------------------------------------------------------------------------------------------------------
# BGC Mining (the nine tools of the step)
# ---------------------------------------------------------------------------------------------------------------------

#: The mining tools that call BGCs or locate candidate captains, in the launcher's order, with their labels (the web's ``MINING_TOOL_LABELS``).
MINING_PRODUCER_LABELS: dict[str, str] = {
    "antismash": "antiSMASH",
    "funbgcex": "FunBGCeX",
    "fbgm": "f-BGM",
    "cassis": "CASSIS",
    "icsbgc": "ICSBGC",
    "starfish": "starfish",
}


def _mining_key(name: str) -> str:
    """The id of a mining tool from the name a parser or a request gives it: lower case, letters and digits only, and the id of the producer it
    starts with (``antiSMASH_8`` is ``antismash``, ``f-BGM`` is ``fbgm``)."""
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    return next((producer for producer in (*MINING_PRODUCER_LABELS, "corefinder") if key.startswith(producer)), key)


def mining_status(report: ConsolidatedSampleReport, asked_tools: Iterable[str] | None = None) -> StepStatus:
    """BGC Mining: each mining tool whose output the consolidation parsed is ``answered`` (a tool that ran and called nothing is an answer);
    a tool the caller says was asked for (``asked_tools``: ``funsuite bgc-mining --tools``, the web job's tools) and whose output the report does
    not hold is ``failed`` with the web's own sentence; CoreFinder, the MIBiG search and BiG-SCAPE are read from the consolidation's records
    (``metadata.corefinder`` / ``mibig_blast`` / ``bigscape``): ``completed`` answered, ``failed`` failed, ``skipped`` not requested with its
    reason. A tool the report does not mention and nobody says was asked for is not listed: the report cannot tell it from one that was never
    asked (``asked_tools`` is ``None`` for ``funsuite consolidate``, which does not know)."""
    asked = {_mining_key(name) for name in asked_tools} if asked_tools is not None else None
    runs = report.metadata.get("tool_runs") if isinstance(report.metadata.get("tool_runs"), Mapping) else {}
    seen = {_mining_key(name): name for name in [*report.tools_detected, *runs]}
    tools: list[StepToolStatus] = []
    for key, label in MINING_PRODUCER_LABELS.items():
        if key == "starfish":
            captains = len(report.starfish_captains)
            if key in seen or captains:
                note = f"{captains} candidate captain(s)"
                if isinstance(runs.get(seen.get(key, "")), Mapping) and runs[seen[key]].get("ran_in_step"):
                    note += " (skipped here: starfish ran in Gene Prediction on this input)"  # T569
                tools.append(StepToolStatus(tool=key, label=label, state="answered", note=note))
                continue
        elif key in seen:
            predictions = (runs.get(seen[key]) or {}).get("predictions") if isinstance(runs.get(seen[key]), Mapping) else None
            note = f"{predictions} prediction(s)" if isinstance(predictions, int) else None
            tools.append(StepToolStatus(tool=key, label=label, state="answered", note=note))
            continue
        if asked is not None and key in asked:
            tools.append(
                StepToolStatus(tool=key, label=label, state="failed", reasons=[StepStatusReason(reason=MINING_NOT_FOUND_REASON, count=1)])
            )
    # the three annotators of the consolidation, from its own records
    for key, label in (("corefinder", "CoreFinder"), ("mibig_blast", "MIBiG search"), ("bigscape", "BiG-SCAPE")):
        record = report.metadata.get(key)
        status = record.get("status") if isinstance(record, Mapping) else None
        if key == "corefinder" and status == "skipped" and record.get("scope") == "sequence":
            # With Gene Prediction CoreFinder is always asked (T614): a sequence it was not run on (one with no CDS that carries a translation; a longer one than
            # its 127-CDS cap is read in windows, T637) is a tool asked for that gave no result, said with the recorded reason, so the step is ``degraded`` (never a failure: every other annotator still annotates every protein)
            tools.append(
                StepToolStatus(tool=key, label=label, state="failed", reasons=[StepStatusReason(reason=_text(record.get("reason")), count=1)])
            )
        elif status == "completed":
            note = _text(record.get("summary"))
            skipped = [run for run in record.get("sequences") or [] if isinstance(run, Mapping) and run.get("status") == "skipped"]
            if skipped:  # another sequence of the same run was skipped (T614)
                note = "; ".join([n for n in [note, *(_text(run.get("reason")) for run in skipped)] if n])
            tools.append(StepToolStatus(tool=key, label=label, state="answered", note=note))
        elif status == "failed":
            tools.append(
                StepToolStatus(tool=key, label=label, state="failed", reasons=[StepStatusReason(reason=_text(record.get("error")), count=1)])
            )
        elif status == "skipped":
            tools.append(
                StepToolStatus(tool=key, label=label, state="not_requested", reasons=[StepStatusReason(reason=_text(record.get("reason")), count=1)])
            )
        elif key == "corefinder" and "corefinder" in seen:
            tools.append(StepToolStatus(tool=key, label=label, state="answered", note="ran by its own rule; its gene roles are in the report"))
    return build_status(tools, unit="tool_run")


# ---------------------------------------------------------------------------------------------------------------------
# Gene Prediction (the tools of the strategy, T547)
# ---------------------------------------------------------------------------------------------------------------------

#: What a member the user opted out of at setup says (ANNEVO, T543 D3): it is ``not_requested`` and never a failure.
GENE_PREDICTION_OPTED_OUT_REASON = "opted out at setup; it is not part of this run"

#: What the step says when not one tool was asked to predict genes (every member opted out or not asked, or none listed): it made nothing.
GENE_PREDICTION_NO_PREDICTOR_REASON = "no gene predictor was asked to run: every predictor of the strategy is opted out or not requested"


def gene_prediction_status(report: GenePredictionReport) -> StepStatus:
    """Gene Prediction: one entry per tool of the strategy that the report records a run for (the unit is one run: no per-item counts), and one
    ``not_requested`` entry, with the opted-out reason, for each member the user opted out of at setup.

    ``answered`` and ``failed`` are the run's own states; a tool the strategy did not ask for in this run is ``not_requested`` and never
    degrades the step. The predictors make the models; every other role (protein evidence, consensus, host curation ...) works on their output
    or beside it and is ``supporting``, so it never counts as the step having made something. ``required`` is the strategy's (a failed required
    tool is ``failed``), and a step in which no predictor answered is ``failed`` ("no predictor answered", spec §7): when the report holds no
    tool that was asked at all, the entry ``predictors`` says so as a required failed tool, so the level follows from the tools like every
    other step's. **Zero kept genes is a result:** the level is the tools' and the sentence says so (the flag ``no_gene_predicted``).
    """
    tools: list[StepToolStatus] = []
    for run in report.predictors:
        proposed = f"{run.genes_called} gene model(s) proposed" if run.state == "answered" and run.genes_called is not None else None
        tools.append(
            StepToolStatus(
                tool=run.tool,
                label=run.label,
                state=run.state,
                required=run.required,
                supporting=run.role != "predictor",
                reasons=list(run.reasons),
                note=_text(run.note) or proposed,
            )
        )
    asked = {run.tool for run in report.predictors}
    for member in report.strategy_members:
        if member.opted_out and member.tool not in asked:
            tools.append(
                StepToolStatus(
                    tool=member.tool,
                    label=member.label,
                    state="not_requested",
                    supporting=member.role != "predictor",
                    reasons=[StepStatusReason(reason=GENE_PREDICTION_OPTED_OUT_REASON, count=1)],
                )
            )
    if not any(tool.state in ("answered", "failed") and not tool.supporting for tool in tools):
        # no predictor was asked: nothing was made (a predictor that failed is counted by the rule itself)
        tools.append(
            StepToolStatus(
                tool="predictors",
                label="Gene predictors",
                state="failed",
                required=True,
                reasons=[StepStatusReason(reason=GENE_PREDICTION_NO_PREDICTOR_REASON, count=1)],
            )
        )
    level = level_for_tools(tools)
    summary = describe(level, tools, "tool_run")
    if level != "failed":
        summary += (
            f" No gene was predicted ({GENE_PREDICTION_NO_GENE_FLAG})."
            if not report.genes
            else f" {len(report.genes)} intact gene model(s) kept."
        )
        # T653: an automatic host lookup that ended with no host models (no sequenced host, no host, a host without annotation) is an answer: its note says why
        host = report.host_models
        note = next((run.note for run in report.predictors if run.role == "host_curation" and run.state == "answered" and run.note), None)
        if host is not None and host.status != "used" and note:
            summary += f" Host-genome models: {note}."
    return StepStatus(level=level, method=STEP_STATUS_METHOD, unit="tool_run", summary=summary, tools=tools)
