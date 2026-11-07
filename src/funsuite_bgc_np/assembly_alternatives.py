"""Chemical Structure: the alternative assemblies of an ``A_ASSEMBLE`` locus whose predictors disagree (T234, T238; decisions D17, D19).

``docs/chemical_structure_routing.md`` gate G5 says what to do when two predictors give different substrates for one A domain:
"keep the top-k and enumerate assemblies up to the ``assembly_cap``; above it, the top-1 assembly and the flag
``combinatorial_cap_exceeded``". This module decides **which combinations** to assemble. It is pure: it reads the records
(:class:`~funsuite_bgc_np.consolidation.models.ADomainFeature` with its ``predictor_calls`` and ``alternative_substrates``),
opens no file, runs no tool and imports no RAIChU. The orchestrator
(:meth:`~funsuite_bgc_np.chemical_structure.ChemicalStructurePredictor._alternative_assemblies`) runs the existing
:class:`~funsuite_bgc_np.chemical_structure.RaichuRunner` once per combination; nothing of RAIChU is reimplemented.

The rules, in order:

1. **Which domains.** An A domain *disagrees* when its ``predictor_calls`` hold two substrates that differ (two spellings of
   one amino acid, ``Ala`` and ``alanine``, do not: both are told to RAIChU as ``alanine``). One predictor alone is no
   disagreement however many alternatives it recorded, and a domain no predictor called is gate G5's ``REVIEW``, not a domain
   of this search.
2. **Which options.** The substrates a disagreeing domain may take, in a fixed order. First the **predictors' own calls**:
   the substrate the **headline structure used** is option ``0``, then each predictor's call in the order of preference the
   engine applied (``predictor_calls``, rank 1 first). Substrates RAIChU is told the same thing for are one option
   (:func:`raichu_key`: its own substrate name, or its sentinel when it has none), so an unmappable substrate costs one
   assembly however many spellings there are. The headline's substrate is the top call, except that where the top call is
   one RAIChU cannot draw the headline took the first call it can (:func:`first_drawable_call`, decision D19); the top call
   then stays an option, a ranked alternative like any other.
3. **The recorded top-k (T238, decision D19).** After the calls, the headline tool's recorded top-k
   (``alternative_substrates``) is added **one substrate at a time**, and only while the number of combinations (the product
   of the option counts of the disagreeing domains) still fits within the cap: the candidates are taken in the order they were
   recorded, one rank at a time across the disagreeing domains in genomic and protein order (every domain's first recorded
   substrate, then every domain's second...), and a candidate whose addition would push the product past the cap is
   **skipped** (listed in ``DisagreeingDomain.top_k_skipped``); the next candidate is tried only if it fits. A recorded
   substrate RAIChU is told the same thing for as an option already is folded into that option and costs nothing. The
   headline tool's top-k comes first; after it, the top-k another predictor recorded on its own call
   (``PredictorCall.alternatives``: PARAS's top 5 after its call, T243), in ``predictor_calls`` order, is a candidate on the
   same terms, so a predictor ranked after the others (PARAS) adds its alternatives only after theirs and only while they fit.
4. **How many.** The combinations are the product of the option counts, the headline's own included. Up to the cap
   (``TOOL_DEFAULTS["structure_routing"]["assembly_cap"]``) every one is assembled, so a BGC costs at most ``cap`` RAIChU
   assemblies; above it none is, and the headline stands alone with ``combinatorial_cap_exceeded``. Since the top-k is added
   only while it fits, that happens only when the predictors' own calls alone make more combinations than the cap.
5. **In which order.** By the number of domains changed from the headline (fewest first), then by the option index of each
   disagreeing domain in genomic and protein order. Nothing depends on a set's iteration order: the same records always give
   the same ranks.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .consolidation.models import (
    ASSEMBLY_ALTERNATIVES_METHOD,
    AlternativesSearch,
    DisagreeingDomain,
    PredictorCall,
    SubstrateOption,
)
from .structure_completeness import (
    CONSUMER_ADMET_AI,
    CONSUMER_BGC_MAP,
    CONSUMER_CLASSYFIRE,
    CONSUMER_DEEPPK,
    CONSUMER_MOLECULAR_WEIGHT,
    CONSUMER_NPCLASSIFIER,
)

#: What a substrate field holds when nobody called anything (the spellings the producers write; compared case-insensitively).
NOT_A_CALL = frozenset({"", "x", "unknown", "unassigned", "none"})

#: The consumers an alternative is never offered to (the keys of ``StructureAlternative.withheld``, the vocabulary of
#: ``metadata.withheld``) and the reason each one states.
ALTERNATIVE_WITHHELD_CONSUMERS = (
    CONSUMER_BGC_MAP,
    CONSUMER_NPCLASSIFIER,
    CONSUMER_CLASSYFIRE,
    CONSUMER_MOLECULAR_WEIGHT,
    CONSUMER_ADMET_AI,
    CONSUMER_DEEPPK,
)
ALTERNATIVE_WITHHELD_REASON = (
    "an alternative assembly of an A domain whose predictors disagree is not the structure FunSuite predicted (decision D17): "
    "it is recorded for the reader, and no scorer or service is run on it"
)

#: ``to_raichu`` of the functions below: a predicted substrate to RAIChU's name for it, ``None`` when RAIChU has none
#: (``RaichuRunner.map_substrate`` for an amino acid).
RaichuName = Callable[[str], "str | None"]


def called(substrate: object) -> str | None:
    """``substrate`` stripped, or ``None`` when it is no call (empty, ``X``, ``Unknown``, ``Unassigned``, ``None``)."""
    if not isinstance(substrate, str):
        return None
    text = substrate.strip()
    return None if text.casefold() in NOT_A_CALL else text


def raichu_key(substrate: str, to_raichu: RaichuName, sentinel: str) -> str:
    """What RAIChU is told for ``substrate``: its own name for it, or ``sentinel`` when it has none."""
    return to_raichu(substrate) or sentinel


def _identity(substrate: str, to_raichu: RaichuName) -> str:
    """Two calls are the same answer when RAIChU names them alike; a substrate it cannot name is told apart by its spelling."""
    return to_raichu(substrate) or f"?{substrate.casefold()}"


def first_drawable_call(predictor_calls: Sequence[PredictorCall], to_raichu: RaichuName) -> PredictorCall | None:
    """The first call, in ``predictor_calls`` order (rank, then tool name), whose substrate RAIChU can draw (decision D19).

    "RAIChU can draw it" is ``to_raichu(substrate) is not None`` (``RaichuRunner.map_substrate``, the one place Chemical Structure maps a
    predicted substrate to RAIChU's name for it): never a list of this module's own. ``None`` when no call can be drawn.
    """
    for call in sorted(predictor_calls, key=lambda c: (c.rank, c.tool)):
        text = called(call.substrate)
        if text is not None and to_raichu(text) is not None:
            return call
    return None


@dataclass(frozen=True)
class DomainCalls:
    """What the planner reads of one A domain of the headline assembly (:func:`choose_options`).

    ``predictor_calls`` are the domain's calls (any order: they are sorted by ``rank``, then by tool name),
    ``recorded_alternatives`` its ``alternative_substrates`` (``{"substrate": ..., "confidence": ...}`` entries as recorded, in
    the order they were recorded). ``headline`` is the ``(substrate, raichu_substrate)`` the headline structure used for this
    domain (RAIChU's own record of the module), or ``None`` when that is not known: the rank 1 call is then the headline's.
    The alternatives a predictor recorded on its own call (``PredictorCall.alternatives``, T243) are read from
    ``predictor_calls`` (:meth:`top_k`).
    """

    domain_id: str
    locus_tag: str
    predictor_calls: Sequence[PredictorCall]
    recorded_alternatives: Sequence[object]
    headline: tuple[str, str] | None = None
    #: What RAIChU can draw **at this module** (T453): ``None`` uses the mapper :func:`choose_options` is given. An acid RAIChU draws
    #: only as the first module of a line (``anthranilic acid``) has no name at a later one, so there it is the wildcard.
    to_raichu: RaichuName | None = None

    def top_k(self) -> list[object]:
        """The recorded top-k, in the order its candidates are tried: the headline tool's (``recorded_alternatives``), then
        the alternatives each call recorded on itself, in ``predictor_calls`` order (T243: PARAS's, ranked after the other
        predictors). A domain whose calls record none gives ``recorded_alternatives`` unchanged."""
        own = [
            {"substrate": alternative.substrate, "confidence": alternative.confidence}
            for call in sorted(self.predictor_calls, key=lambda c: (c.rank, c.tool))
            for alternative in call.alternatives
        ]
        return [*self.recorded_alternatives, *own]


@dataclass
class _Group:
    """The spellings and the predictors behind one RAIChU key (one option)."""

    key: str
    names: list[str]
    predictors: list[PredictorCall]

    def spell(self, text: str) -> None:
        if all(text.casefold() != seen.casefold() for seen in self.names):
            self.names.append(text)


def _call_groups(
    predictor_calls: Sequence[PredictorCall], headline: tuple[str, str] | None, to_raichu: RaichuName, sentinel: str
) -> list[_Group]:
    """The options of one domain made of the predictors' own calls, headline's first; ``[]`` when they do not disagree."""
    calls = sorted((c for c in predictor_calls if called(c.substrate)), key=lambda c: (c.rank, c.tool))
    if len({_identity(c.substrate.strip(), to_raichu) for c in calls}) < 2:
        return []
    groups: dict[str, _Group] = {}
    for call in calls:
        text = call.substrate.strip()
        key = raichu_key(text, to_raichu, sentinel)
        group = groups.setdefault(key, _Group(key, [], []))
        group.spell(text)
        group.predictors.append(call)
    if headline is not None:
        head_text, head_key = headline
        head = groups.pop(head_key, None) or _Group(head_key, [head_text or head_key], [])
        groups = {head_key: head, **groups}
    return list(groups.values()) if len(groups) >= 2 else []


def _top_k_candidates(
    recorded: Sequence[object], groups: Sequence[_Group], to_raichu: RaichuName, sentinel: str
) -> list[_Group]:
    """The recorded top-k substrates that are not an option yet, one candidate per RAIChU key, in the order recorded.

    A recorded substrate RAIChU is told the same thing for as an existing option is folded into it (``also_spelled``); it is
    no new combination and no candidate.
    """
    existing = {group.key: group for group in groups}
    pending: dict[str, _Group] = {}
    for entry in recorded:
        text = called(entry.get("substrate")) if isinstance(entry, dict) else None
        if text is None:
            continue
        key = raichu_key(text, to_raichu, sentinel)
        target = existing.get(key) or pending.setdefault(key, _Group(key, [], []))
        target.spell(text)
    return list(pending.values())


def choose_options(
    domains: Sequence[DomainCalls], cap: int, to_raichu: RaichuName, sentinel: str
) -> list[DisagreeingDomain]:
    """The disagreeing domains among ``domains`` (in the order given: genomic and protein) with their final options.

    Each disagreeing domain gets the options of its predictors' own calls (:func:`_call_groups`). The recorded top-k is then
    added one candidate at a time while the product of the option counts stays within ``cap``, one recorded rank at a time
    across the domains (rank 1 of every domain in the order given, then rank 2...); a candidate that would push the product
    past ``cap`` is skipped and named in ``top_k_skipped``, and the next one is tried. When the predictors' own calls alone
    already exceed ``cap`` every candidate is skipped.
    """
    entries: list[tuple[DomainCalls, list[_Group], list[_Group], list[_Group], list[str]]] = []
    for domain in domains:
        here = domain.to_raichu or to_raichu
        groups = _call_groups(domain.predictor_calls, domain.headline, here, sentinel)
        if groups:
            candidates = _top_k_candidates(domain.top_k(), groups, here, sentinel)
            entries.append((domain, groups, candidates, [], []))
    counts = [len(groups) for _d, groups, _c, _a, _s in entries]
    for rank in range(max((len(candidates) for _d, _g, candidates, _a, _s in entries), default=0)):
        for index, (_domain, _groups, candidates, accepted, skipped) in enumerate(entries):
            if rank >= len(candidates):
                continue
            trial = [count + 1 if i == index else count for i, count in enumerate(counts)]
            if math.prod(trial) <= cap:
                accepted.append(candidates[rank])
                counts[index] += 1
            else:
                skipped.extend(candidates[rank].names)
    return [
        DisagreeingDomain(
            domain_id=domain.domain_id,
            locus_tag=domain.locus_tag,
            options=[
                SubstrateOption(
                    substrate=group.names[0], raichu_substrate=group.key, also_spelled=group.names[1:], predictors=group.predictors
                )
                for group in [*groups, *accepted]
            ],
            top_k_skipped=skipped,
        )
        for domain, groups, _candidates, accepted, skipped in entries
    ]


@dataclass(frozen=True)
class SearchPlan:
    """Which combinations to assemble (:func:`plan_search`).

    ``combinations`` counts every combination of the options, the headline's included; ``exceeded`` is ``combinations > cap``;
    ``selected`` holds, for the combinations to assemble in rank order (rank 2 first), the option index of each domain of
    ``domains``. It is empty above the cap and when the predictors agree.
    """

    domains: tuple[DisagreeingDomain, ...]
    cap: int
    combinations: int
    exceeded: bool
    selected: tuple[tuple[int, ...], ...]


def plan_search(domains: Sequence[DisagreeingDomain], cap: int) -> SearchPlan:
    """Count the combinations of ``domains`` (in genomic and protein order) and choose the ones to assemble under ``cap``."""
    combinations = math.prod(len(domain.options) for domain in domains)  # 1 for no domain
    exceeded = combinations > cap
    selected: tuple[tuple[int, ...], ...] = ()
    if not exceeded and combinations > 1:
        every = itertools.product(*(range(len(domain.options)) for domain in domains))
        alternatives = [picks for picks in every if any(picks)]
        selected = tuple(sorted(alternatives, key=lambda picks: (sum(1 for pick in picks if pick), picks)))
    return SearchPlan(tuple(domains), cap, combinations, exceeded, selected)


def search_record(plan: SearchPlan, attempted: int, duplicates_dropped: int) -> AlternativesSearch:
    """The :class:`AlternativesSearch` of ``plan`` after ``attempted`` alternatives were assembled."""
    return AlternativesSearch(
        cap=plan.cap,
        domains=list(plan.domains),
        combinations=plan.combinations,
        combinatorial_cap_exceeded=plan.exceeded,
        attempted=attempted,
        not_tried=plan.combinations - 1 - attempted,
        duplicates_dropped=duplicates_dropped,
        method=ASSEMBLY_ALTERNATIVES_METHOD,
    )
