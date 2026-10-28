"""Chemical Structure: which of an A domain's calls the structure uses (T453, board decision 56, audit C25 / C29, CHEM-01 / CHEM-02).

An A domain collects calls from antiSMASH's NRPSPredictor, the Stachelhaus-NN match, MASPR and PARAS (default on, decision 56).
Until T453 the structure took the first call, in a fixed order with PARAS last, that RAIChU has a name for: on Af293 FmqA
(AFUA_6G12080) was drawn with Stachelhaus-NN's ``Ala`` (antiSMASH's ``4clBza`` has no RAIChU name) while PARAS said
``anthranilic acid`` at 0.915, the published substrate. This module is the one place the choice is made. It is pure: it reads
:class:`~funsuite_bgc_np.consolidation.models.PredictorCall` records, runs no tool and imports no RAIChU (the orchestrator passes
``RaichuRunner.map_substrate``, the one test of "RAIChU can draw it").

The rule, in order (``TOOL_DEFAULTS["substrate_selection"]``, versioned; the floor is provisional until T441's curve replaces it):

1. **The order of preference** is PARAS, antiSMASH, Stachelhaus-NN, MASPR. A call of another tool (a predictions file the user gave
   with ``--maspr-output``) keeps its place before all of them. PARAS comes first only while its **vote fraction** (the share of
   its 1000 trees that vote for the substrate: a monotone score, not a calibrated probability) is at or above the floor (0.60);
   a PARAS call under the floor, and every PARASECT call (an interaction probability: no floor was decided for it), go after the
   other predictors and are used only where none of them can be drawn.
2. **Called**: the first call of that order, whether or not RAIChU can draw it. **Drawn**: the first call of the order that RAIChU
   has a name for; when it is not the called one the selection says so (``drawn_differs_from_called``, and, where the called call is
   the undrawable one, ``non_drawable_call_outranks_drawable``).
3. **Scores never meet across types.** antiSMASH's constant 1.0 (``none``), the Stachelhaus-NN similarity (``match_rank``), PARAS's
   vote fraction and PARASECT's interaction probability are different quantities: the only comparison this module makes is a
   ``vote_fraction`` against its floor, after checking the call's ``score_type``.
4. **``implausible_for_taxon`` is a review marker, never a veto** (:class:`FungalSubstrateReference`): it is written on the call and
   in the warnings and never changes which call is used.

Nothing here predicts a substrate: every number is a predictor's own, and the choice among them says so
(``funsuite-heuristic:substrate-selection``).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .consolidation.models import (
    CALLED_RULE_NO_CALL,
    CALLED_RULE_PARAS_ABOVE_FLOOR,
    CALLED_RULE_PREDICTOR_ORDER,
    DRAWN_RULE_CALLED,
    DRAWN_RULE_FIRST_DRAWABLE,
    DRAWN_RULE_NONE_DRAWABLE,
    SCORE_TYPE_INTERACTION_PROBABILITY,
    SCORE_TYPE_MATCH_RANK,
    SCORE_TYPE_NONE,
    SCORE_TYPE_VOTE_FRACTION,
    SELECTION_WARNING_DRAWN_DIFFERS,
    SELECTION_WARNING_IMPLAUSIBLE,
    SELECTION_WARNING_UNDRAWABLE_OUTRANKS,
    SUBSTRATE_SELECTION_METHOD,
    PredictorCall,
    SubstrateChoice,
    SubstrateSelectionBasis,
)
from .defaults import TOOL_DEFAULTS

#: What a substrate field holds when nobody called anything (the spellings the producers write; compared case-insensitively).
NOT_A_CALL = frozenset({"", "x", "unknown", "unassigned", "none"})

#: The tool names the selection knows, by family. A tool of none of them is a predictions file the user gave.
FAMILY_PARAS = "PARAS"
FAMILY_PARASECT = "PARASECT"
FAMILY_ANTISMASH = "antiSMASH"
FAMILY_STACHELHAUS_NN = "Stachelhaus-NN"
FAMILY_MASPR = "MASPR"

#: ``RaichuName``: a predicted substrate to RAIChU's name for it, ``None`` when RAIChU has none (``RaichuRunner.map_substrate``).
RaichuName = Callable[[str], "str | None"]
#: ``Judge``: a substrate to its ``implausible_for_taxon`` marker (:meth:`FungalSubstrateReference.judge`).
Judge = Callable[[str], "bool | None"]


def called(substrate: object) -> str | None:
    """``substrate`` stripped, or ``None`` when it is no call (empty, ``X``, ``Unknown``, ``Unassigned``, ``None``)."""
    if not isinstance(substrate, str):
        return None
    text = substrate.strip()
    return None if text.casefold() in NOT_A_CALL else text


def tool_family(tool: str) -> str | None:
    """The family of a call's ``tool`` (``antiSMASH_NRPSPredictor`` is ``antiSMASH``), ``None`` for a tool the selection does not know."""
    text = (tool or "").strip()
    folded = text.casefold()
    if folded.startswith("antismash"):
        return FAMILY_ANTISMASH
    for family in (FAMILY_PARASECT, FAMILY_PARAS, FAMILY_STACHELHAUS_NN, FAMILY_MASPR):  # PARASECT before PARAS: it starts with it
        if folded == family.casefold():
            return family
    return None


def score_type_for(tool: str) -> str:
    """What a call of ``tool`` carries as ``confidence``: the five producers' own types, ``none`` for anything else (a number
    whose meaning FunSuite does not know is never compared)."""
    family = tool_family(tool)
    if family == FAMILY_STACHELHAUS_NN:
        return SCORE_TYPE_MATCH_RANK
    if family == FAMILY_PARAS:
        return SCORE_TYPE_VOTE_FRACTION
    if family == FAMILY_PARASECT:
        return SCORE_TYPE_INTERACTION_PROBABILITY
    return SCORE_TYPE_NONE  # antiSMASH's constant, MASPR's ranking, an external file's number


@dataclass(frozen=True)
class SelectionParameters:
    """``TOOL_DEFAULTS["substrate_selection"]`` as the selection reads it (:meth:`from_defaults`)."""

    version: str
    order: tuple[str, ...]
    paras_vote_fraction_floor: float
    paras_alternative_min_vote_fraction: float
    paras_alternatives_kept: int

    @classmethod
    def from_defaults(cls) -> SelectionParameters:
        """The values in force: read from the table when asked, never at import."""
        values = TOOL_DEFAULTS["substrate_selection"]
        return cls(
            version=str(values["version"]),
            order=tuple(values["order"]),
            paras_vote_fraction_floor=float(values["paras_vote_fraction_floor"]),
            paras_alternative_min_vote_fraction=float(values["paras_alternative_min_vote_fraction"]),
            paras_alternatives_kept=int(values["paras_alternatives_kept"]),
        )

    def record(self) -> dict[str, Any]:
        """What a report records of the rule in force (``metadata.substrate_selection``)."""
        return {
            "version": self.version,
            "order": list(self.order),
            "paras_vote_fraction_floor": self.paras_vote_fraction_floor,
            "paras_alternative_min_vote_fraction": self.paras_alternative_min_vote_fraction,
            "paras_alternatives_kept": self.paras_alternatives_kept,
            "floor_status": "provisional: replaced by T441's precision-against-vote-fraction curve",
            "method": SUBSTRATE_SELECTION_METHOD,
        }


def paras_vote_fraction(call: PredictorCall) -> float | None:
    """A PARAS call's vote fraction; ``None`` for any other call (a number of another type is never read as one)."""
    if tool_family(call.tool) == FAMILY_PARAS and call.score_type == SCORE_TYPE_VOTE_FRACTION and call.confidence is not None:
        return float(call.confidence)
    return None


def _tier(call: PredictorCall, params: SelectionParameters) -> int:
    """The place of ``call`` in the order of preference (lower is first): -1 a user's file, then the order's own indices, the
    PARAS family at index 0 only above the floor, and after the last family a PARAS call under it and PARASECT's."""
    family = tool_family(call.tool)
    last = len(params.order)
    if family is None:
        return -1
    if family == FAMILY_PARAS:
        vote = paras_vote_fraction(call)
        index = params.order.index(FAMILY_PARAS) if FAMILY_PARAS in params.order else last
        return index if vote is not None and vote >= params.paras_vote_fraction_floor else last
    if family == FAMILY_PARASECT:
        return last
    return params.order.index(family) if family in params.order else last


def order_calls(calls: Iterable[PredictorCall], params: SelectionParameters) -> list[PredictorCall]:
    """The calls that name a substrate, in the order of preference (ties: the specificity runner's own rank, then the tool name)."""
    real = [call for call in calls if called(call.substrate) is not None]
    return sorted(real, key=lambda call: (_tier(call, params), call.rank, call.tool))


def choice_of(call: PredictorCall, position: int, to_raichu: RaichuName) -> SubstrateChoice:
    """``call`` as a :class:`SubstrateChoice` at ``position`` (1-based) of the order."""
    text = call.substrate.strip()
    return SubstrateChoice(
        substrate=text,
        tool=call.tool,
        method=call.method,
        confidence=call.confidence,
        score_type=call.score_type,
        rank=position,
        raichu_substrate=to_raichu(text),
        implausible_for_taxon=call.implausible_for_taxon,
    )


@dataclass(frozen=True)
class DomainSelection:
    """The outcome of :func:`select_substrate` for one A domain."""

    called: SubstrateChoice | None
    drawn: SubstrateChoice | None
    basis: SubstrateSelectionBasis
    ordered: tuple[PredictorCall, ...] = field(default_factory=tuple)


def _vote(value: float | None) -> str:
    return "no number" if value is None else f"{value:.3f}"


def select_substrate(
    calls: Sequence[PredictorCall],
    to_raichu: RaichuName,
    params: SelectionParameters | None = None,
    why_not: Callable[[str], str] | None = None,
) -> DomainSelection:
    """Choose, among the ``calls`` of one A domain, the substrate it is **called** and the one that is **drawn** (see the module).

    ``to_raichu`` is ``RaichuRunner.map_substrate_at`` for the domain's module: a call is drawable when it returns a name.
    ``why_not`` (optional) says in words why a substrate has no name at this module (an acid at a module that is not the first), for
    the reason sentence. The calls carry their
    ``score_type`` and ``implausible_for_taxon`` already (the producers write them); the selection reads the first only to know a
    vote fraction and the second to warn, and never lets either change the order beyond the floor.
    """
    params = params or SelectionParameters.from_defaults()
    ordered = order_calls(calls, params)
    paras = next((call for call in calls if tool_family(call.tool) in (FAMILY_PARAS, FAMILY_PARASECT)), None)
    paras_vote = paras_vote_fraction(paras) if paras is not None else None
    floor = params.paras_vote_fraction_floor
    order_words = ", ".join(params.order)

    def basis(called_rule: str, drawn_rule: str, reason: str, warnings: list[str]) -> SubstrateSelectionBasis:
        return SubstrateSelectionBasis(
            called_rule=called_rule,
            drawn_rule=drawn_rule,
            order=[call.tool for call in ordered],
            floor=floor,
            version=params.version,
            paras_vote_fraction=paras_vote,
            reason=reason,
            warnings=warnings,
            method=SUBSTRATE_SELECTION_METHOD,
        )

    if not ordered:
        return DomainSelection(
            None,
            None,
            basis(CALLED_RULE_NO_CALL, DRAWN_RULE_NONE_DRAWABLE, "no predictor called a substrate for this domain", []),
            (),
        )

    head = ordered[0]
    called_choice = choice_of(head, 1, to_raichu)
    drawn_position, drawn_call = next(
        ((position, call) for position, call in enumerate(ordered, start=1) if to_raichu(call.substrate.strip()) is not None),
        (0, None),
    )
    drawn_choice = choice_of(drawn_call, drawn_position, to_raichu) if drawn_call is not None else None

    above = paras_vote is not None and paras_vote >= floor and head is paras
    called_rule = CALLED_RULE_PARAS_ABOVE_FLOOR if above else CALLED_RULE_PREDICTOR_ORDER
    if above:
        reason = (
            f"PARAS's vote fraction {_vote(paras_vote)} is at or above the provisional floor {floor:.2f} (rule version "
            f"{params.version}), so its call {called_choice.substrate} is first in the order {order_words}"
        )
    elif paras is not None and paras_vote is not None:
        reason = (
            f"PARAS's vote fraction {_vote(paras_vote)} is under the provisional floor {floor:.2f} (rule version {params.version}), "
            f"so its call {paras.substrate.strip()} goes after the other predictors; the first call of the order {order_words} is "
            f"{called_choice.substrate} ({called_choice.tool})"
        )
    elif paras is not None:
        reason = (
            f"{paras.tool}'s call {paras.substrate.strip()} carries a {paras.score_type or 'score of no recorded type'}, which "
            f"the PARAS vote-fraction floor does not apply to, so it goes after the other predictors; the first call of the order "
            f"{order_words} is {called_choice.substrate} ({called_choice.tool})"
        )
    else:
        reason = (
            f"no PARAS call is recorded for this domain; the first call of the order {order_words} is "
            f"{called_choice.substrate} ({called_choice.tool})"
        )

    warnings: list[str] = []
    if drawn_choice is None:
        drawn_rule = DRAWN_RULE_NONE_DRAWABLE
        reason += "; RAIChU cannot draw any call of this domain at its module, so the module is drawn as RAIChU's wildcard"
    elif drawn_position == 1:
        drawn_rule = DRAWN_RULE_CALLED
    else:
        drawn_rule = DRAWN_RULE_FIRST_DRAWABLE
        warnings += [SELECTION_WARNING_DRAWN_DIFFERS, SELECTION_WARNING_UNDRAWABLE_OUTRANKS]
        cannot = why_not(called_choice.substrate) if why_not is not None else None
        reason += (
            f"; RAIChU cannot draw {called_choice.substrate} at this module ({cannot or 'RAIChU has no name for it'}), so the module is "
            f"drawn with {drawn_choice.substrate} ({drawn_choice.tool}), the first call of the order that RAIChU can draw"
        )
    if (called_choice.implausible_for_taxon is True) or (drawn_choice is not None and drawn_choice.implausible_for_taxon is True):
        warnings.append(SELECTION_WARNING_IMPLAUSIBLE)
    return DomainSelection(called_choice, drawn_choice, basis(called_rule, drawn_rule, reason, warnings), tuple(ordered))


def paras_alternatives(
    ranked: Sequence[Mapping[str, Any]], score_type: str, params: SelectionParameters | None = None
) -> list[dict[str, Any]]:
    """The substrates PARAS ranked below its call that its call keeps as ``alternatives`` (decision 56, Q7): of ``ranked`` (its
    entries after the call, ``{"substrate", "confidence", "rank"}``) those with a vote fraction of at least
    ``paras_alternative_min_vote_fraction``, at most ``paras_alternatives_kept`` of them, in PARAS's order. Only a ``vote_fraction``
    is cut: PARASECT's independent probabilities were given no such rule and are all kept."""
    params = params or SelectionParameters.from_defaults()
    if score_type != SCORE_TYPE_VOTE_FRACTION:
        return [dict(entry) for entry in ranked]
    kept = [
        dict(entry)
        for entry in ranked
        if entry.get("confidence") is not None and float(entry["confidence"]) >= params.paras_alternative_min_vote_fraction
    ]
    return kept[: params.paras_alternatives_kept]


# ---------------------------------------------------------------------------------------------
# implausible_for_taxon: the fungal entries of the pinned references
# ---------------------------------------------------------------------------------------------

#: The Stachelhaus table names (MIBiG / NORINE abbreviations, lower case) that stand for a name PARAS or RAIChU writes in full.
#: Each pair is one substrate in RAIChU's own metadata (``abbreviation`` / ``norine`` against ``substrate``); a table name with no
#: counterpart among the substrates a predictor writes in words is compared by its spelling alone.
ABBREVIATIONS: Mapping[str, str] = {
    "aad": "2-aminoadipic acid",
    "dab": "2,4-diaminobutyric acid",
    "dhpg": "3,5-dihydroxyphenylglycine",
    "hpg": "4-hydroxyphenylglycine",
    "5horn": "N5-hydroxyornithine",
    "5hforn": "N5-formyl-N5-hydroxyornithine",
    "beta-ala": "beta-alanine",
}


def substrate_key(substrate: str, to_raichu: RaichuName) -> str:
    """One key for the spellings of a substrate: its full name through :data:`ABBREVIATIONS`, else RAIChU's name for it, else its
    own spelling, case-folded (``Ala``, ``alanine`` and ``L-alanine``'s RAIChU name are one key; ``Aad`` and
    ``2-aminoadipic acid`` are one key)."""
    text = substrate.strip()
    folded = text.casefold()
    alias = ABBREVIATIONS.get(folded)
    return (alias or to_raichu(text) or folded).casefold()


@dataclass(frozen=True)
class FungalSubstrateReference:
    """Which substrates the pinned references hold for fungi (``implausible_for_taxon``, decision 56, Q7).

    Built from the rows of a reference that names a substrate per entry and the taxon of the entry
    (:meth:`from_stachelhaus_rows`: MASPR's ``adomain_context_training_data.tsv``, whose ``kingdom`` column says ``Fungi`` for 211
    of its 2,293 domains). ``judge`` is ``False`` when a fungal entry names the substrate, ``True`` when only entries of other taxa
    do (the substrate is not met in fungi in this reference: a review marker, never a veto), and ``None`` when the reference names
    it nowhere, where nothing can be said. MIBiG 4.0 and FunBGCs, the other two references the decision names, hold no
    per-domain substrate in the form ``funsuite setup`` builds them (``refhits``: a protein's name, function and compounds), so
    they say nothing here (card T469).
    """

    fungal: Mapping[str, int]
    other: Mapping[str, int]
    source: str
    to_raichu: RaichuName

    @classmethod
    def from_stachelhaus_rows(
        cls, rows: Iterable[Mapping[str, str]], to_raichu: RaichuName, source: str
    ) -> FungalSubstrateReference:
        fungal: dict[str, int] = {}
        other: dict[str, int] = {}
        for row in rows:
            substrate = (row.get("substrate") or "").strip()
            if not substrate:
                continue
            counts = fungal if (row.get("kingdom") or "").strip() == "Fungi" else other
            key = substrate_key(substrate, to_raichu)
            counts[key] = counts.get(key, 0) + 1
        return cls(fungal, other, source, to_raichu)

    def judge(self, substrate: str) -> bool | None:
        """``implausible_for_taxon`` of ``substrate``: ``True`` / ``False`` / ``None`` (see the class)."""
        key = substrate_key(substrate, self.to_raichu)
        if self.fungal.get(key):
            return False
        return True if self.other.get(key) else None

    def counts(self, substrate: str) -> tuple[int, int]:
        """``(fungal entries, other entries)`` that name ``substrate``."""
        key = substrate_key(substrate, self.to_raichu)
        return self.fungal.get(key, 0), self.other.get(key, 0)

    def record(self) -> dict[str, Any]:
        """What a report records of the reference (``metadata.substrate_selection.taxon_reference``)."""
        return {
            "source": self.source,
            "fungal_entries": sum(self.fungal.values()),
            "other_entries": sum(self.other.values()),
            "fungal_substrates": len(self.fungal),
            "other_taxa_only_substrates": len(set(self.other) - set(self.fungal)),
            "rule": (
                "False: a fungal entry names the substrate; True: only entries of other taxa do; null: the reference names it "
                "nowhere. A review marker, never a veto: it changes no call and no drawing."
            ),
            "method": SUBSTRATE_SELECTION_METHOD,
        }
