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
   in the warnings and never changes which call is used. It is read from two references that name a substrate per domain: the
   Stachelhaus table (``funsuite setup --tools stachelhaus_nn``) and, since T469, the A-domain substrates of MIBiG 5.0rc1's active
   entries, in a small table committed with the package (``resources/chemical_structure/fungal_a_domain_substrates.tsv``, made by its
   maintainer script from the installed ``curated_bgc`` tables), so Chemical Structure reads no setup asset for it beyond the
   Stachelhaus table it already needs.

Nothing here predicts a substrate: every number is a predictor's own, and the choice among them says so
(``funsuite-heuristic:substrate-selection``).
"""

from __future__ import annotations

import csv
import functools
import hashlib
import io
import json
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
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
            "floor_status": "provisional: to be replaced by a measured precision-against-vote-fraction curve",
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
    """One key for the spellings of a substrate: its full name through :data:`ABBREVIATIONS`, else RAIChU's name for it, else (T733)
    the long name antiSMASH gives a short code or NORINE abbreviation it writes (:func:`antismash_aliases`; the long name's own RAIChU
    name where RAIChU has one), else the substrate a reviewed spelling of MIBiG stands for (:func:`mibig_spellings`), else its own
    spelling, case-folded (``Ala``, ``alanine`` and ``L-alanine``'s RAIChU name are one key; ``Aad`` and ``2-aminoadipic acid`` are one
    key; ``4clBza`` and ``4-chlorobenzoic acid`` are one key; MIBiG's ``anthanillic acid`` and ``anthranilic acid`` are one key).

    The antiSMASH step and the spelling step come after the two older ones on purpose: a spelling the older steps already resolved
    keeps the key it always had (the Stachelhaus rows, PARAS's words and RAIChU's names), and only a spelling that would have been
    its own key, a code or a variant nobody unified, now meets the name the other references write."""
    text = substrate.strip()
    folded = text.casefold()
    alias = ABBREVIATIONS.get(folded)
    if alias:
        return alias.casefold()
    named = to_raichu(text)
    if named:
        return named.casefold()
    long_name = antismash_aliases().get(folded)
    if long_name:
        return (to_raichu(long_name) or long_name).casefold()
    spelled = mibig_spellings().get(folded)
    if spelled:
        return (to_raichu(spelled) or spelled).casefold()
    return folded


# ---------------------------------------------------------------------------------------------
# antiSMASH's short codes and NORINE abbreviations for the long names the references write (T733)
# ---------------------------------------------------------------------------------------------

#: The committed table of antiSMASH's own substrate names (``SubstrateName(long, short, norine)`` of
#: ``antismash/modules/nrps_pks/name_mappings.py``, read with ``ast`` and never imported: the root environment cannot import antiSMASH) and its
#: record, beside the MIBiG substrate table. Written by ``resources/chemical_structure/build_antismash_substrate_names.py``.
ANTISMASH_NAMES_TABLE = "antismash_substrate_names.tsv"
ANTISMASH_NAMES_RECORD = "antismash_substrate_names.record.json"
ANTISMASH_NAMES_FORMAT = "funsuite-antismash-substrate-names/1"
ANTISMASH_NAMES_COLUMNS = ("long", "short", "norine")
#: antiSMASH writes ``X`` where a substrate has no NORINE abbreviation.
ANTISMASH_NO_NORINE = "X"


def antismash_alias_table(rows: Iterable[Mapping[str, str]]) -> tuple[dict[str, str], dict[str, Any]]:
    """``(aliases, details)`` of antiSMASH's substrate names: each case-folded short code, and each NORINE abbreviation that is unambiguous, mapped to
    its long name (pure; the rows are ``long`` / ``short`` / ``norine``).

    * A short code that names two different long names is refused (``ValueError``), and so is one that is also another substrate's long name.
    * A NORINE abbreviation shared by several substrates (``Asp``, ``Cys`` ... name two each in antiSMASH 8.0.4) is **ambiguous and left out**, never guessed;
      one that is also a short code or a long name is **shadowed** by it and left out; both are listed in ``details``.
    * ``X`` (antiSMASH's "no NORINE abbreviation") is no abbreviation."""
    table = [(row["long"].strip(), row["short"].strip(), row["norine"].strip()) for row in rows]
    for long_name, short, _norine in table:
        if not long_name or not short:
            raise ValueError(f"antiSMASH substrate names: a row has no long name or no short code ({long_name!r}, {short!r})")
    long_keys = {long_name.casefold() for long_name, _short, _norine in table}
    aliases: dict[str, str] = {}
    for long_name, short, _norine in table:
        key = short.casefold()
        if aliases.get(key, long_name) != long_name:
            raise ValueError(f"antiSMASH short code {short!r} names two substrates: {aliases[key]!r} and {long_name!r}")
        if key in long_keys and key != long_name.casefold():
            raise ValueError(f"antiSMASH short code {short!r} of {long_name!r} is also the long name of another substrate")
        aliases[key] = long_name
    short_codes = len(aliases)
    by_norine: dict[str, set[str]] = {}
    for long_name, _short, norine in table:
        if norine and norine != ANTISMASH_NO_NORINE:
            by_norine.setdefault(norine.casefold(), set()).add(long_name)
    ambiguous: dict[str, list[str]] = {}
    shadowed: list[str] = []
    for code, longs in sorted(by_norine.items()):
        if len(longs) > 1:
            ambiguous[code] = sorted(longs)
            continue
        (long_name,) = longs
        if code in aliases or code in long_keys:
            if aliases.get(code) != long_name:
                shadowed.append(code)
            continue
        aliases[code] = long_name
    return aliases, {
        "short_codes": short_codes,
        "norine_aliases": len(aliases) - short_codes,
        "norine_ambiguous": ambiguous,
        "norine_shadowed": shadowed,
    }


def read_antismash_substrate_names(directory: Path | None = None) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """``(rows, record)`` of the committed antiSMASH substrate-name table, checked: the record is of this format and pins the sha256 of the table's bytes,
    and the table has the columns of :data:`ANTISMASH_NAMES_COLUMNS`. A table that is not the one the record pins is a ``ValueError``, never read."""
    directory = directory or fungal_substrate_directory()
    raw = (directory / ANTISMASH_NAMES_TABLE).read_bytes()
    record = json.loads((directory / ANTISMASH_NAMES_RECORD).read_text(encoding="utf-8"))
    if record.get("format") != ANTISMASH_NAMES_FORMAT:
        raise ValueError(f"{ANTISMASH_NAMES_RECORD}: format {record.get('format')!r}, not {ANTISMASH_NAMES_FORMAT}")
    if record.get("table_sha256") != sha256_of(raw):
        raise ValueError(f"{ANTISMASH_NAMES_TABLE} is not the table {ANTISMASH_NAMES_RECORD} pins (sha256 differs)")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""), delimiter="\t")
    if tuple(reader.fieldnames or ()) != ANTISMASH_NAMES_COLUMNS:
        raise ValueError(f"{ANTISMASH_NAMES_TABLE}: the columns are {reader.fieldnames}, not {list(ANTISMASH_NAMES_COLUMNS)}")
    rows = list(reader)
    for number, row in enumerate(rows, start=2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"{ANTISMASH_NAMES_TABLE} line {number}: not {len(ANTISMASH_NAMES_COLUMNS)} tab-separated fields")
    return rows, record


@functools.lru_cache(maxsize=1)
def _committed_aliases() -> tuple[Mapping[str, str], Mapping[str, Any]]:
    rows, record = read_antismash_substrate_names()
    aliases, details = antismash_alias_table(rows)
    counts = record.get("counts") or {}
    if {key: counts.get(key) for key in details} != details:
        raise ValueError(f"{ANTISMASH_NAMES_RECORD}: its counts are not what {ANTISMASH_NAMES_TABLE} gives ({details})")
    summary = {
        "table": ANTISMASH_NAMES_TABLE,
        "table_sha256": record.get("table_sha256"),
        "antismash_version": (record.get("source") or {}).get("version"),
        "short_codes": details["short_codes"],
        "norine_aliases": details["norine_aliases"],
    }
    return aliases, summary


def antismash_aliases() -> Mapping[str, str]:
    """Each case-folded short code (and unambiguous NORINE abbreviation) antiSMASH writes, mapped to its long name: the committed table, read once and checked
    against its record. A damaged table is a ``ValueError`` (the orchestrator then says which reference could not be read; it never guesses)."""
    return _committed_aliases()[0]


def antismash_alias_summary() -> dict[str, Any]:
    """What a report records of the alias table (``metadata.substrate_selection.taxon_reference.name_aliases``): the file, its sha256, antiSMASH's version and the counts."""
    return dict(_committed_aliases()[1])


# ---------------------------------------------------------------------------------------------
# MIBiG's spelling variants of a substrate antiSMASH names in other words
# ---------------------------------------------------------------------------------------------

#: The reviewed table of the spellings MIBiG writes for a substrate antiSMASH names otherwise (a misspelling, a stereo-descriptor or a hyphen, a D-form, an
#: ``L-`` prefix), beside the MIBiG substrate table. Curated by hand, so it has no builder and no record file: its two header lines state its version and its
#: review status, and the checks of :func:`parse_mibig_spellings` are what a wrong row meets.
MIBIG_SPELLINGS_TABLE = "mibig_substrate_spellings.tsv"
MIBIG_SPELLINGS_COLUMNS = ("mibig_spelling", "substrate", "kind", "reason")
#: What a variant is: a misspelling; a stereo-descriptor or a hyphen written or left out; the D-form of an amino acid; a name or code with the prefix ``L-``.
MIBIG_SPELLING_KINDS = ("typo", "descriptor", "d_form", "l_form")
#: ``reviewed``: every row was read and kept. ``proposed``: a row waits to be read. The rows are applied in both, and a report records which it was.
MIBIG_SPELLINGS_STATUSES = ("proposed", "reviewed")
_SPELLINGS_HEADER_LINE = re.compile(r"^#\s*(?P<key>version|curation_status)\s*:\s*(?P<value>\S.*?)\s*$")


def parse_mibig_spellings(text: str, antismash_rows: Iterable[Mapping[str, str]]) -> tuple[dict[str, str], dict[str, Any]]:
    """``(spellings, summary)`` of the table in ``text``: each case-folded spelling mapped to the long name antiSMASH gives the substrate, and the
    table's version, review status and counts (pure; ``antismash_rows`` are the rows of :data:`ANTISMASH_NAMES_TABLE`).

    A table that breaks one of its rules is a ``ValueError`` and is never half read:

    * the header lines state ``version`` and ``curation_status`` (one of :data:`MIBIG_SPELLINGS_STATUSES`), and the columns are :data:`MIBIG_SPELLINGS_COLUMNS`;
    * every row has its four fields, and its kind is one of :data:`MIBIG_SPELLING_KINDS`;
    * a spelling is listed once, whatever its case;
    * the substrate a spelling stands for is a long name of antiSMASH's table, so a mistyped target is refused and no spelling can lead to another;
    * a spelling that an older step of :func:`substrate_key` already reads (an entry of :data:`ABBREVIATIONS`, a long name, a short code or an unambiguous
      NORINE abbreviation of antiSMASH) is refused: its row would never be reached, or would rename a substrate antiSMASH tells apart."""
    antismash_rows = list(antismash_rows)
    long_names = {row["long"].strip().casefold(): row["long"].strip() for row in antismash_rows}
    aliases, _details = antismash_alias_table(antismash_rows)
    meta: dict[str, str] = {}
    lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("#"):
            found = _SPELLINGS_HEADER_LINE.match(line)
            if found:
                meta[found["key"]] = found["value"]
            continue
        if line.strip():
            lines.append(line)
    for key in ("version", "curation_status"):
        if key not in meta:
            raise ValueError(f"{MIBIG_SPELLINGS_TABLE}: no '# {key}:' line in its header")
    if meta["curation_status"] not in MIBIG_SPELLINGS_STATUSES:
        raise ValueError(f"{MIBIG_SPELLINGS_TABLE}: curation_status is one of {', '.join(MIBIG_SPELLINGS_STATUSES)}, not {meta['curation_status']!r}")
    if not lines or tuple(lines[0].split("\t")) != MIBIG_SPELLINGS_COLUMNS:
        raise ValueError(f"{MIBIG_SPELLINGS_TABLE}: the columns are not {list(MIBIG_SPELLINGS_COLUMNS)}")
    spellings: dict[str, str] = {}
    by_kind = dict.fromkeys(MIBIG_SPELLING_KINDS, 0)
    for number, line in enumerate(lines[1:], start=2):
        fields = [field.strip() for field in line.split("\t")]
        if len(fields) != len(MIBIG_SPELLINGS_COLUMNS) or not all(fields):
            raise ValueError(f"{MIBIG_SPELLINGS_TABLE} row {number}: a row needs all of {', '.join(MIBIG_SPELLINGS_COLUMNS)} (a reason for every row)")
        spelling, substrate, kind, _reason = fields
        key = spelling.casefold()
        if kind not in by_kind:
            raise ValueError(f"{MIBIG_SPELLINGS_TABLE} row {number}: the kind {kind!r} is none of {', '.join(MIBIG_SPELLING_KINDS)}")
        if key in spellings:
            raise ValueError(f"{MIBIG_SPELLINGS_TABLE} row {number}: the spelling {spelling!r} is listed twice")
        long_name = long_names.get(substrate.casefold())
        if long_name is None:
            raise ValueError(f"{MIBIG_SPELLINGS_TABLE} row {number}: {substrate!r} is no long name of {ANTISMASH_NAMES_TABLE}")
        if key in ABBREVIATIONS or key in long_names or key in aliases:
            raise ValueError(f"{MIBIG_SPELLINGS_TABLE} row {number}: the spelling {spelling!r} is already a name, a code or an abbreviation of a substrate")
        spellings[key] = long_name
        by_kind[kind] += 1
    summary = {
        "table": MIBIG_SPELLINGS_TABLE,
        "table_sha256": sha256_of(text.encode("utf-8")),
        "version": meta["version"],
        "curation_status": meta["curation_status"],
        "spellings": len(spellings),
        "by_kind": by_kind,
    }
    return spellings, summary


@functools.lru_cache(maxsize=1)
def _committed_spellings() -> tuple[Mapping[str, str], Mapping[str, Any]]:
    text = (fungal_substrate_directory() / MIBIG_SPELLINGS_TABLE).read_text(encoding="utf-8")
    rows, _record = read_antismash_substrate_names()
    return parse_mibig_spellings(text, rows)


def mibig_spellings() -> Mapping[str, str]:
    """Each case-folded spelling of the reviewed table, mapped to the long name antiSMASH gives the substrate: the committed table, read once and checked.
    A damaged table is a ``ValueError`` (the orchestrator then says which reference could not be read; it never guesses)."""
    return _committed_spellings()[0]


def mibig_spelling_summary() -> dict[str, Any]:
    """What a report records of the table (``metadata.substrate_selection.taxon_reference.spelling_variants``): the file, its sha256, its version, its
    review status and how many spellings it unifies, by kind."""
    summary = dict(_committed_spellings()[1])
    summary["by_kind"] = dict(summary["by_kind"])
    return summary


#: The committed table of the A-domain substrates MIBiG 5.0rc1 records (T469), with its record, beside this package's other resources.
FUNGAL_SUBSTRATE_TABLE = "fungal_a_domain_substrates.tsv"
FUNGAL_SUBSTRATE_RECORD = "fungal_a_domain_substrates.record.json"
FUNGAL_SUBSTRATE_FORMAT = "funsuite-fungal-a-domain-substrates/1"
#: The columns of the table, in order. ``taxon_group`` is ``fungal`` (the entry's taxon has Fungi in its lineage in the pinned NCBI
#: Taxonomy: ``MibigEntry.fungal``) or ``other``; ``entries`` the distinct MIBiG entries that name the substrate, ``domains`` the
#: A-domain records that do (one domain may name several substrates); ``accessions`` the entries of a ``fungal`` row (``-`` for ``other``).
FUNGAL_SUBSTRATE_COLUMNS = ("substrate", "taxon_group", "entries", "domains", "accessions")
GROUP_FUNGAL = "fungal"
GROUP_OTHER = "other"
FUNGAL_SUBSTRATE_GROUPS = (GROUP_FUNGAL, GROUP_OTHER)


def fungal_substrate_directory() -> Path:
    """The directory of the committed MIBiG substrate table and its record (package data, never downloaded)."""
    return Path(str(resources.files("funsuite_bgc_np") / "resources" / "chemical_structure"))


def sha256_of(raw: bytes) -> str:
    """The sha256 of the table's bytes (the one the record pins)."""
    return hashlib.sha256(raw).hexdigest()


def parse_fungal_substrate_table(raw: bytes) -> list[dict[str, str]]:
    """The rows of the table in ``raw`` (a ``ValueError`` for another header, a group that is neither ``fungal`` nor ``other`` or a
    count that is not a whole number)."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""), delimiter="\t")
    if tuple(reader.fieldnames or ()) != FUNGAL_SUBSTRATE_COLUMNS:
        raise ValueError(f"{FUNGAL_SUBSTRATE_TABLE}: the columns are {reader.fieldnames}, not {list(FUNGAL_SUBSTRATE_COLUMNS)}")
    rows = list(reader)
    for number, row in enumerate(rows, start=2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"{FUNGAL_SUBSTRATE_TABLE} line {number}: not {len(FUNGAL_SUBSTRATE_COLUMNS)} tab-separated fields")
        if row["taxon_group"] not in FUNGAL_SUBSTRATE_GROUPS:
            raise ValueError(f"{FUNGAL_SUBSTRATE_TABLE} line {number}: taxon_group {row['taxon_group']!r} is neither fungal nor other")
        for column in ("entries", "domains"):
            if not row[column].isdigit():
                raise ValueError(f"{FUNGAL_SUBSTRATE_TABLE} line {number}: {column} {row[column]!r} is not a whole number")
        if not row["substrate"].strip():
            raise ValueError(f"{FUNGAL_SUBSTRATE_TABLE} line {number}: no substrate")
    return rows


def read_fungal_substrate_table(directory: Path | None = None) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """``(rows, record)`` of the committed MIBiG substrate table, checked: the record is of this format and pins the sha256 of the
    table's bytes. A table that is not the one the record pins (an edited or damaged package file) is a ``ValueError``, never read."""
    directory = directory or fungal_substrate_directory()
    raw = (directory / FUNGAL_SUBSTRATE_TABLE).read_bytes()
    record = json.loads((directory / FUNGAL_SUBSTRATE_RECORD).read_text(encoding="utf-8"))
    if record.get("format") != FUNGAL_SUBSTRATE_FORMAT:
        raise ValueError(f"{FUNGAL_SUBSTRATE_RECORD}: format {record.get('format')!r}, not {FUNGAL_SUBSTRATE_FORMAT}")
    if record.get("table_sha256") != sha256_of(raw):
        raise ValueError(f"{FUNGAL_SUBSTRATE_TABLE} is not the table {FUNGAL_SUBSTRATE_RECORD} pins (sha256 differs)")
    return parse_fungal_substrate_table(raw), record


@dataclass(frozen=True)
class FungalSubstrateReference:
    """Which substrates the references hold for fungi (``implausible_for_taxon``, decision 56, Q7).

    Built from references that name a substrate per entry and the taxon of the entry: the Stachelhaus table
    (:meth:`from_stachelhaus_rows`: MASPR's ``adomain_context_training_data.tsv``, whose ``kingdom`` column says ``Fungi`` for 211 of
    its 2,293 domains) and, since T469, the A-domain substrates of MIBiG 5.0rc1's active entries
    (:meth:`from_mibig_table`: the committed ``fungal_a_domain_substrates.tsv``, whose ``fungal`` rows are the entries whose taxon has
    Fungi in its lineage), joined by :meth:`combined`. ``judge`` is ``False`` when a fungal entry of any of them names the substrate,
    ``True`` when only entries of other taxa do (the substrate is not met in fungi in the references: a review marker, never a
    veto), and ``None`` when they name it nowhere, where nothing can be said. FunBGCs, the third reference the decision names, holds a
    curated protein name and metabolite per gene and no per-domain substrate, so it says nothing here.

    Substrates are compared by spelling through :func:`substrate_key`: a code a table writes, PARAS's word and RAIChU's name of one
    substrate are one key, antiSMASH's short codes and unambiguous NORINE abbreviations meet the long names MIBiG writes through the
    committed table of antiSMASH's own pairs (T733: ``4clBza`` and ``4-chlorobenzoic acid`` are one key), and a spelling of MIBiG that
    the reviewed table of its variants lists meets the substrate it stands for (``anthanillic acid`` and ``anthranilic acid`` are one
    key, and so are ``D-allo-threonine`` and ``allo-threonine``). Two spellings no key unifies (MIBiG's ``2S-amino-decanoic acid`` beside
    antiSMASH's ``2S-aminodecanoic acid``) are two substrates, the second of which is then named nowhere: the marker stays silent
    rather than guess.
    """

    fungal: Mapping[str, int]
    other: Mapping[str, int]
    source: str
    to_raichu: RaichuName
    #: What the source adds to :meth:`record` (the release and checksums of the MIBiG table); nothing for the Stachelhaus table.
    details: Mapping[str, Any] = field(default_factory=dict)
    #: The references this one is made of (:meth:`combined`); empty for a single source.
    parts: tuple[FungalSubstrateReference, ...] = ()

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

    @classmethod
    def from_mibig_table(
        cls, rows: Iterable[Mapping[str, str]], record: Mapping[str, Any], to_raichu: RaichuName
    ) -> FungalSubstrateReference:
        """The reference of the committed MIBiG table: each row counts its ``domains`` (A-domain records, as a Stachelhaus row is
        one domain) under the key of its substrate, in the ``fungal`` or the ``other`` group."""
        fungal: dict[str, int] = {}
        other: dict[str, int] = {}
        for row in rows:
            substrate = (row.get("substrate") or "").strip()
            if not substrate:
                continue
            counts = fungal if row.get("taxon_group") == GROUP_FUNGAL else other
            key = substrate_key(substrate, to_raichu)
            counts[key] = counts.get(key, 0) + int(row.get("domains") or 0)
        source = record.get("source") or {}
        details = {
            "table": FUNGAL_SUBSTRATE_TABLE,
            "table_sha256": record.get("table_sha256"),
            "builder_version": record.get("builder_version"),
            "database": source.get("database"),
            "release": source.get("release"),
            "table_counts": record.get("counts"),
        }
        text = (
            f"{FUNGAL_SUBSTRATE_TABLE} (sha256 {record.get('table_sha256')}): the A-domain substrates of {source.get('database')} "
            f"{source.get('release')}'s active entries, fungal when the entry's taxon has Fungi in its lineage"
        )
        return cls(fungal, other, text, to_raichu, details)

    @classmethod
    def combined(cls, references: Sequence[FungalSubstrateReference]) -> FungalSubstrateReference:
        """One reference of several: the counts add, a substrate is ``False`` when any of them has a fungal entry for it, and
        :meth:`record` lists each one apart (``sources``). A single reference is returned as it is."""
        if len(references) == 1:
            return references[0]
        fungal: dict[str, int] = {}
        other: dict[str, int] = {}
        for reference in references:
            for key, count in reference.fungal.items():
                fungal[key] = fungal.get(key, 0) + count
            for key, count in reference.other.items():
                other[key] = other.get(key, 0) + count
        return cls(fungal, other, "; ".join(reference.source for reference in references), references[0].to_raichu, {}, tuple(references))

    def judge(self, substrate: str) -> bool | None:
        """``implausible_for_taxon`` of ``substrate``: ``True`` / ``False`` / ``None`` (see the class)."""
        key = substrate_key(substrate, self.to_raichu)
        if self.fungal.get(key):
            return False
        return True if self.other.get(key) else None

    def counts(self, substrate: str) -> tuple[int, int]:
        """``(fungal entries, other entries)`` that name ``substrate``, over every source."""
        key = substrate_key(substrate, self.to_raichu)
        return self.fungal.get(key, 0), self.other.get(key, 0)

    def _summary(self) -> dict[str, Any]:
        """The source and the counts of this reference (and what the source adds), without the rule: a part of a combined record."""
        return {
            "source": self.source,
            "fungal_entries": sum(self.fungal.values()),
            "other_entries": sum(self.other.values()),
            "fungal_substrates": len(self.fungal),
            "other_taxa_only_substrates": len(set(self.other) - set(self.fungal)),
            **self.details,
        }

    def record(self) -> dict[str, Any]:
        """What a report records of the reference (``metadata.substrate_selection.taxon_reference``): the counts over every source and,
        for a combined reference, each source's own counts in ``sources``."""
        record = {
            **self._summary(),
            "rule": (
                "False: a fungal entry names the substrate; True: only entries of other taxa do; null: the references name it "
                "nowhere. A review marker, never a veto: it changes no call and no drawing."
            ),
            "matching": (
                "by spelling, through one key per substrate (a table's code, PARAS's word, RAIChU's name, antiSMASH's short code "
                "for its long name and a reviewed spelling variant of MIBiG are one key); a spelling no key unifies is a different "
                "substrate and, if no reference writes it, null"
            ),
            "name_aliases": antismash_alias_summary(),
            "spelling_variants": mibig_spelling_summary(),
            "method": SUBSTRATE_SELECTION_METHOD,
        }
        if self.parts:
            record["sources"] = [part._summary() for part in self.parts]  # noqa: SLF001
        return record
