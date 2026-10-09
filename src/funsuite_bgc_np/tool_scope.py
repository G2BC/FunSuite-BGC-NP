"""Which tool sees which record, and what Steps 3 and 4 carry of the Step 2 route (T230; decisions D1, D4, D11, D12, D14).

The tools of Steps 3 and 4 are of two kinds (``docs/step_02_structure_routing.md`` section 3.2):

* **Compound-level** tools score or classify a structure: NP-Classifier and ClassyFire (Step 3), the PIKAChU
  molecular weight, ADMET-AI and Deep-PK (Step 4). They run **only on a non-empty, non-partial SMILES**
  (:func:`reaches_compound_tools`; T113, decision 19: a wildcard atom makes a fragment, not a compound).
* **BGC-level** tools read the region GenBank file or the report and need no structure: BGC-MAC, CHAMOIS, the MIBiG
  chemical class and the FunSuite rule-based class (Step 3; Step 4 has none today, its bioactivity scores and targets
  are ``null``). They run for **every** route, ``SKIP`` included (decision D14): the route decides whether Step 2
  assembles a structure, never whether a BGC is classified.

The route is **carried, not judged**: Step 3 and Step 4 copy ``structure_route``, ``structure_source`` and the first of
``route_reasons`` from the Step 2 record they read (:func:`carried_route`) and never infer a route from a missing one
(a report written before T228 gives ``None``). It also adds nothing to what is scored: a record that holds a SMILES is
scored by the rule above whatever its route says, and one that holds none has no compound-level value. Since T233 only
an ``A_ASSEMBLE`` locus holds a SMILES, so on every other route the compound-level values are empty and the record says
why in ``metadata.withheld[<consumer>]`` (:func:`route_withheld_reason`), the T113 pattern: the route that has no
structure, not a failure of the tool.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, get_args

from pydantic import ValidationError

from .consolidation.models import RouteReason, StructureCompleteness, StructureRoute
from .structure_completeness import (
    CONSUMER_ADMET_AI,
    CONSUMER_CLASSYFIRE,
    CONSUMER_DEEPPK,
    CONSUMER_MOLECULAR_WEIGHT,
    CONSUMER_NPCLASSIFIER,
    is_partial,
)

#: The six routes, as ``StructureRoute`` spells them (the one list: ``routing_mapping.ROUTES`` equals it, a test checks).
ROUTES: tuple[str, ...] = get_args(StructureRoute)

#: The only route that holds a SMILES (decisions D4, D11, D12; T233). Equal to ``structure_routing.A_ASSEMBLE`` (a test checks).
ROUTE_WITH_STRUCTURE = "A_ASSEMBLE"

#: ``structure_source`` values (``TierAStructurePrediction.structure_source``, T233).
SOURCES: tuple[str, ...] = ("assembled", "none")

#: The key of a route count for a BGC whose Step 2 record carries no route (a report written before T228).
NOT_RECORDED = "not_recorded"

#: How a ``metadata.withheld`` reason of a route begins (``route B_CLASS: no structure is predicted for this route``);
#: a partial structure's reason begins ``incomplete structure`` (``structure_completeness.incomplete_reason``).
ROUTE_REASON_PREFIX = "route "

#: Compound-level consumers by step: the keys of ``metadata.withheld`` a record may carry for a missing structure.
STEP3_COMPOUND_TOOLS: tuple[str, ...] = (CONSUMER_NPCLASSIFIER, CONSUMER_CLASSYFIRE)
STEP4_COMPOUND_TOOLS: tuple[str, ...] = (CONSUMER_MOLECULAR_WEIGHT, CONSUMER_ADMET_AI, CONSUMER_DEEPPK)

#: BGC-level tools by step: the ``ChemicalClassification`` fields they fill. They run for every route (decision D14).
STEP3_BGC_TOOLS: tuple[str, ...] = (
    "bgc_mac_prediction",
    "bgc_mac_probabilities",
    "chamois",
    "mibig_chemical_class",
    "funsuite_rule_based_class",
)
STEP4_BGC_TOOLS: tuple[str, ...] = ()


def reaches_compound_tools(smiles: str | None, completeness: StructureCompleteness | Mapping[str, Any] | None) -> bool:
    """True when a record's SMILES may be given to a compound-level tool: non-empty and not ``partial``.

    The one statement of the scoping rule (T113, decision 19): a missing or blank SMILES has nothing to score, and a
    SMILES with a wildcard atom (``completeness.status == "partial"``) is a fragment, not a compound. ``completeness``
    is the flag a consumer acts on (:func:`~funsuite_bgc_np.structure_completeness.completeness_from_record`). The
    route is not an input: it never adds or removes a scored structure.
    """
    return bool(smiles and smiles.strip()) and not is_partial(completeness)


def route_withheld_reason(route: str | None, smiles: str | None) -> str | None:
    """Why a compound-level value is empty because of the route, or ``None``.

    The reason is given for a record whose route is known and is not ``A_ASSEMBLE`` and that holds no SMILES:
    ``route <name>: no structure is predicted for this route``. ``None`` when the route is unknown (an older Step 2
    report: no reason is invented), when the record holds a SMILES (the structure rule decides, not the route), and for
    an ``A_ASSEMBLE`` locus without one (RAIChU gave none: the route does not explain that, so the per-tool reasons do).
    """
    if route not in ROUTES or route == ROUTE_WITH_STRUCTURE or (smiles and smiles.strip()):
        return None
    return f"{ROUTE_REASON_PREFIX}{route}: no structure is predicted for this route"


def count_route_withheld(withheld_maps: Iterable[Mapping[str, Any] | None], consumers: Iterable[str]) -> dict[str, int]:
    """``{consumer: number of records}`` whose ``metadata.withheld[consumer]`` is a route reason (the report's ``route_withheld``).

    A partial structure's reason is not counted: those records are counted by the report's older ``*_withheld`` counters,
    whose meaning (a wildcard atom) the CLI and the web runner print.
    """
    counts = dict.fromkeys(consumers, 0)
    for withheld in withheld_maps:
        for consumer in counts:
            reason = withheld.get(consumer) if isinstance(withheld, Mapping) else None
            if isinstance(reason, str) and reason.startswith(ROUTE_REASON_PREFIX):
                counts[consumer] += 1
    return counts


@dataclass(frozen=True)
class RouteCarry:
    """What a Step 3 or Step 4 record carries of the Step 2 route (all ``None`` for a report that records none)."""

    route: StructureRoute | None = None
    source: Literal["assembled", "none"] | None = None
    #: The first entry of the Step 2 record's ``route_reasons``, unchanged (its code, gate, core and message).
    reason: RouteReason | None = None

    def count_key(self) -> str:
        """The key of this record in a ``route_counts`` tally: its route, or :data:`NOT_RECORDED`."""
        return self.route or NOT_RECORDED


def carried_route(record: Mapping[str, Any] | None) -> RouteCarry:
    """The route a Step 2 record (or a Step 3 record, or a ``structure_prediction`` of a Step 1 report) carries.

    ``structure_route`` and ``structure_source`` are taken as written when they are one of the documented values and
    are ``None`` otherwise (a missing key, an older report, a value of another spelling): a route is never inferred.
    The reason is the record's ``structure_route_reason`` (a Step 3 record) or else the first entry of its
    ``route_reasons`` (a Step 2 record), validated as a :class:`RouteReason`; ``None`` when there is none.
    """
    if not isinstance(record, Mapping):
        return RouteCarry()
    route = record.get("structure_route")
    source = record.get("structure_source")
    reason_raw = record.get("structure_route_reason")
    if reason_raw is None:
        reasons = record.get("route_reasons")
        reason_raw = reasons[0] if isinstance(reasons, list) and reasons else None
    reason: RouteReason | None = None
    if isinstance(reason_raw, RouteReason):
        reason = reason_raw
    elif isinstance(reason_raw, Mapping):
        try:
            reason = RouteReason.model_validate(reason_raw)
        except ValidationError:
            reason = None
    return RouteCarry(
        route=route if route in ROUTES else None,
        source=source if source in SOURCES else None,
        reason=reason,
    )
