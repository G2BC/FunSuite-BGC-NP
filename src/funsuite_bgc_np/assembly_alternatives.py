"""Step 2: the alternative assemblies of an ``A_ASSEMBLE`` locus whose predictors disagree (T234, decision D17).

``docs/step_02_structure_routing.md`` gate G5 says what to do when two predictors give different substrates for one A domain:
"keep the top-k and enumerate assemblies up to the ``assembly_cap``; above it, the top-1 assembly and the flag
``combinatorial_cap_exceeded``". This module decides **which combinations** to assemble. It is pure: it reads the records
(:class:`~funsuite_bgc_np.consolidation.models.ADomainFeature` with its ``predictor_calls`` and ``alternative_substrates``),
opens no file, runs no tool and imports no RAIChU. The orchestrator
(:meth:`~funsuite_bgc_np.step2_structure_predictor.Step2StructurePredictor._alternative_assemblies`) runs the existing
:class:`~funsuite_bgc_np.step2_structure_predictor.RaichuRunner` once per combination; nothing of RAIChU is reimplemented.

The rules, in order:

1. **Which domains.** An A domain *disagrees* when its ``predictor_calls`` hold two substrates that differ (two spellings of
   one amino acid, ``Ala`` and ``alanine``, do not: both are told to RAIChU as ``alanine``). One predictor alone is no
   disagreement however many alternatives it recorded, and a domain no predictor called is gate G5's ``REVIEW``, not a domain
   of this search.
2. **Which options.** The substrates a disagreeing domain may take, in a fixed order: each predictor's call in the order of
   preference the engine applied (``predictor_calls``, rank 1 first), then the headline tool's recorded top-k
   (``alternative_substrates``, as recorded). Substrates RAIChU is told the same thing for are one option
   (:func:`raichu_key`: its own substrate name, or its sentinel when it has none), so an unmappable substrate costs one
   assembly however many spellings there are. The substrate the **headline structure used** is option ``0``.
3. **How many.** The combinations are the product of the option counts, the headline's own included. Up to the cap
   (``TOOL_DEFAULTS["structure_routing"]["assembly_cap"]``) every one is assembled, so a BGC costs at most ``cap`` RAIChU
   assemblies; above it none is, and the headline stands alone with ``combinatorial_cap_exceeded``.
4. **In which order.** By the number of domains changed from the headline (fewest first), then by the option index of each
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


def domain_options(
    predictor_calls: Sequence[PredictorCall],
    recorded_alternatives: Sequence[object],
    headline: tuple[str, str] | None,
    to_raichu: RaichuName,
    sentinel: str,
) -> list[SubstrateOption]:
    """The options of one A domain, headline's first; ``[]`` when its predictors do not disagree or offer one option only.

    ``predictor_calls`` are the domain's calls (any order: they are sorted by ``rank``, then by tool name), ``recorded_alternatives``
    its ``alternative_substrates`` (``{"substrate": ..., "confidence": ...}`` entries as recorded). ``headline`` is the
    ``(substrate, raichu_substrate)`` the headline structure used for this domain (RAIChU's own record of the module), or
    ``None`` when that is not known: the rank 1 call is then the headline's.
    """
    calls = sorted((c for c in predictor_calls if called(c.substrate)), key=lambda c: (c.rank, c.tool))
    if len({_identity(c.substrate.strip(), to_raichu) for c in calls}) < 2:
        return []

    spelled: list[tuple[str, PredictorCall | None]] = [(c.substrate.strip(), c) for c in calls]
    for entry in recorded_alternatives:
        text = called(entry.get("substrate")) if isinstance(entry, dict) else None
        if text:
            spelled.append((text, None))

    keys: list[str] = []
    names: dict[str, list[str]] = {}
    predictors: dict[str, list[PredictorCall]] = {}
    for text, call in spelled:
        key = raichu_key(text, to_raichu, sentinel)
        if key not in names:
            keys.append(key)
            names[key] = []
            predictors[key] = []
        if all(text.casefold() != seen.casefold() for seen in names[key]):
            names[key].append(text)
        if call is not None:
            predictors[key].append(call)

    if headline is not None:
        head_text, head_key = headline
        if head_key not in names:
            keys.insert(0, head_key)
            names[head_key] = [head_text or head_key]
            predictors[head_key] = []
        else:
            keys.remove(head_key)
            keys.insert(0, head_key)
    if len(keys) < 2:
        return []
    return [
        SubstrateOption(
            substrate=names[key][0], raichu_substrate=key, also_spelled=names[key][1:], predictors=predictors[key]
        )
        for key in keys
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
