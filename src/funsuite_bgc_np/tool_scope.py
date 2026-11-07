"""Which tool sees which record, and what Chemical Classification and Bioactivity & Properties carry of the Chemical Structure route (T230; decisions D1, D4, D11, D12, D14).

The tools of Chemical Classification and Bioactivity & Properties are of two kinds (``docs/chemical_structure_routing.md`` section 3.2):

* **Compound-level** tools score or classify a structure: NP-Classifier and ClassyFire, the PIKAChU
  molecular weight, ADMET-AI and Deep-PK. They run **only on a non-empty, non-partial SMILES**
  (:func:`reaches_compound_tools`; T113, decision 19: a wildcard atom makes a fragment, not a compound).
* **BGC-level** tools read the region GenBank file or the report and need no structure: BGC-MAC, CHAMOIS, the MIBiG
  chemical class and the FunSuite rule-based class (Chemical Classification; Bioactivity & Properties has none today, its bioactivity scores and targets
  are ``null``). They run for **every** route, ``SKIP`` included (decision D14): the route decides whether Chemical Structure
  assembles a structure, never whether a BGC is classified.

The route is **carried, not judged**: Chemical Classification and Bioactivity & Properties copy ``structure_route``, ``structure_source`` and the reason that
decided the route from the Chemical Structure record they read (:func:`carried_route`; T240: the first of ``route_reasons`` that explains
the route, :func:`~funsuite_bgc_np.structure_routing.deciding_reason`, the same notion as the sentence of a bypassed record)
and never infer a route from a missing one (a report written before T228 gives ``None``). It also adds nothing to what is
scored: a record that holds a SMILES is scored by the rule above whatever its route says, and one that holds none has
no compound-level value. Since T233 only an ``A_ASSEMBLE`` locus holds a SMILES, so on every other route the compound-level
values are empty and the record says why in ``metadata.withheld[<consumer>]`` (:func:`route_withheld_reason`), the T113
pattern: the route that has no structure, not a failure of the tool.

The **structure scope** (T454, board decision 56 Q9.2) is carried with the route (:attr:`RouteCarry.scope`): the Chemical Structure record's ``structure_scope``, ``core_scaffold`` for a SMILES RAIChU assembled without
modelling any tailoring. It adds nothing to what is scored and changes no value; it says what the classes and properties of a record are OF (the predicted core scaffold, not the final metabolite), and
``structure_completeness`` keeps saying only whether the SMILES has a wildcard atom.

The **gene scope** (T470, board decision 84, option B) is carried the same way (:attr:`RouteCarry.gene_scope`): the Chemical Structure record's ``metadata.gene_scope`` (T443 part b), or ``structure_gene_scope`` of a
Chemical Classification record, copied unchanged; ``None`` for a Chemical Structure report written before part b, never inferred. It says which genes the SMILES was made from (the core extent or the envelope). It is only
carried: Chemical Classification and Bioactivity & Properties have no gene-scope option and no core slice, so BGC-MAC and CHAMOIS read the envelope's region GenBank whatever it says.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, get_args

from pydantic import ValidationError

from .consolidation.models import RouteReason, StructureCompleteness, StructureGeneScope, StructureRoute, StructureScope
from .structure_completeness import (
    CONSUMER_ADMET_AI,
    CONSUMER_CLASSYFIRE,
    CONSUMER_DEEPPK,
    CONSUMER_MOLECULAR_WEIGHT,
    CONSUMER_NPCLASSIFIER,
    is_partial,
)
from .structure_routing import CoreRoute, deciding_reason

#: The six routes, as ``StructureRoute`` spells them (the one list: ``routing_mapping.ROUTES`` equals it, a test checks).
ROUTES: tuple[str, ...] = get_args(StructureRoute)

#: The two values of ``structure_scope`` (T454), as ``StructureScope`` spells them: what a predicted structure is (``core_scaffold``: no tailoring is modelled).
SCOPES: tuple[str, ...] = get_args(StructureScope)

#: The only route that holds a SMILES (decisions D4, D11, D12; T233). Equal to ``structure_routing.A_ASSEMBLE`` (a test checks).
ROUTE_WITH_STRUCTURE = "A_ASSEMBLE"

#: ``structure_source`` values (``TierAStructurePrediction.structure_source``, T233).
SOURCES: tuple[str, ...] = ("assembled", "none")

#: The key of a route count for a BGC whose Chemical Structure record carries no route (a report written before T228).
NOT_RECORDED = "not_recorded"

#: How a ``metadata.withheld`` reason of a route begins (``route B_CLASS: no structure is predicted for this route``);
#: a partial structure's reason begins ``incomplete structure`` (``structure_completeness.incomplete_reason``).
ROUTE_REASON_PREFIX = "route "

#: Compound-level consumers by step: the keys of ``metadata.withheld`` a record may carry for a missing structure.
CHEMICAL_CLASSIFICATION_COMPOUND_TOOLS: tuple[str, ...] = (CONSUMER_NPCLASSIFIER, CONSUMER_CLASSYFIRE)
BIOACTIVITY_PROPERTIES_COMPOUND_TOOLS: tuple[str, ...] = (CONSUMER_MOLECULAR_WEIGHT, CONSUMER_ADMET_AI, CONSUMER_DEEPPK)

#: BGC-level tools by step: the ``ChemicalClassification`` fields they fill. They run for every route (decision D14).
CHEMICAL_CLASSIFICATION_BGC_TOOLS: tuple[str, ...] = (
    "bgc_mac_prediction",
    "bgc_mac_probabilities",
    "bgc_mac_top_probability",
    "bgc_mac_role",
    "bgc_mac_correctness_note",
    "chamois",
    "mibig_chemical_class",
    "funsuite_rule_based_class",
)
BIOACTIVITY_PROPERTIES_BGC_TOOLS: tuple[str, ...] = ()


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
    ``route <name>: no structure is predicted for this route``. ``None`` when the route is unknown (an older Chemical Structure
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
    """What a Chemical Classification or Bioactivity & Properties record carries of the Chemical Structure route (all ``None`` for a report that records none)."""

    route: StructureRoute | None = None
    source: Literal["assembled", "none"] | None = None
    #: The reason that decided the route (T240), one entry of the Chemical Structure record's ``route_reasons`` unchanged (its code, gate,
    #: core and message): the first that explains the route, else the first listed.
    reason: RouteReason | None = None
    #: The Chemical Structure record's ``structure_scope`` (T454), copied: the classes and properties a Chemical Classification or Bioactivity & Properties record holds are of a ``core_scaffold`` (no tailoring is modelled), not of the final metabolite.
    #: ``None`` for a record that holds no SMILES and for a Chemical Structure report written before T454: the scope is never inferred.
    scope: StructureScope | None = None
    #: The Chemical Structure record's ``metadata.gene_scope`` (T470), copied: the genes the SMILES was made from. ``None`` for a Chemical Structure report written before T443 part b: never inferred.
    gene_scope: StructureGeneScope | None = None

    def count_key(self) -> str:
        """The key of this record in a ``route_counts`` tally: its route, or :data:`NOT_RECORDED`."""
        return self.route or NOT_RECORDED


def _as_reason(raw: Any) -> RouteReason | None:
    """A :class:`RouteReason` from what a report holds, or ``None`` when it is not one (never raised)."""
    if isinstance(raw, RouteReason):
        return raw
    if isinstance(raw, Mapping):
        try:
            return RouteReason.model_validate(raw)
        except ValidationError:
            return None
    return None


def _as_reasons(raw: Any) -> list[RouteReason]:
    """The entries of a stored ``route_reasons`` list that are reasons, in order (``[]`` for anything but a list)."""
    return [reason for reason in map(_as_reason, raw) if reason is not None] if isinstance(raw, list) else []


def _as_gene_scope(raw: Any) -> StructureGeneScope | None:
    """A :class:`StructureGeneScope` from what a report holds, or ``None`` when it is not one (never raised)."""
    if isinstance(raw, StructureGeneScope):
        return raw
    if isinstance(raw, Mapping):
        try:
            return StructureGeneScope.model_validate(raw)
        except ValidationError:
            return None
    return None


def deciding_reason_of(record: Mapping[str, Any], route: str | None) -> RouteReason | None:
    """The reason that decided ``route`` in a stored Chemical Structure record (T240, option 2 of the card), or ``None``.

    Runs on the record as ``chemical_structure.json`` holds it: its ``route_reasons`` and, when it lists them, its ``cores``
    (their route and reasons tell a gate-6 conflict that made an assembly line ``REVIEW`` from the flag recorded beside a
    route the class decided). It is :func:`~funsuite_bgc_np.structure_routing.deciding_reason`, the notion
    ``bypass_reason`` words a bypassed record from. ``None`` for a record that lists no reason (a report written before
    T228) and, because a route is never inferred, the first listed reason when the record gives no route.
    """
    reasons = _as_reasons(record.get("route_reasons"))
    if route is None:
        return reasons[0] if reasons else None
    stored_cores = record.get("cores")
    cores = [
        CoreRoute(core.get("structure_route"), _as_reasons(core.get("route_reasons")))
        for core in (stored_cores if isinstance(stored_cores, list) else [])
        if isinstance(core, Mapping)
    ]
    return deciding_reason(route, reasons, cores)


def carried_route(record: Mapping[str, Any] | None) -> RouteCarry:
    """The route a Chemical Structure record (or a Chemical Classification record, or a ``structure_prediction`` of a BGC Mining report) carries.

    ``structure_route`` and ``structure_source`` are taken as written when they are one of the documented values and
    are ``None`` otherwise (a missing key, an older report, a value of another spelling): a route is never inferred.
    The reason is the record's ``structure_route_reason`` (a Chemical Classification record: already the one that decided, copied as it is)
    or else, for a Chemical Structure record, the one that decided its route (:func:`deciding_reason_of`: the first entry of
    ``route_reasons`` that explains the route, not the first entry as T230 carried), validated as a :class:`RouteReason`;
    ``None`` when there is none. ``structure_scope`` (T454) is taken as written when it is one of the two documented values and is
    ``None`` otherwise, like the route: a record written before it, or one that holds no SMILES, carries no scope. The gene scope (T470) is the record's ``structure_gene_scope`` (a Chemical Classification record, already carried)
    or else the Chemical Structure record's ``metadata.gene_scope``, validated as a :class:`StructureGeneScope`; ``None`` when there is none (a Chemical Structure report written before T443 part b).
    """
    if not isinstance(record, Mapping):
        return RouteCarry()
    route = record.get("structure_route")
    source = record.get("structure_source")
    route = route if route in ROUTES else None
    reason_raw = record.get("structure_route_reason")
    reason = _as_reason(reason_raw) if reason_raw is not None else deciding_reason_of(record, route)
    scope = record.get("structure_scope")
    metadata = record.get("metadata")
    if "structure_gene_scope" in record:  # a Chemical Classification record: already carried (None: not recorded)
        gene_scope = _as_gene_scope(record["structure_gene_scope"])
    else:  # a Chemical Structure record: what the step wrote of the genes it read
        gene_scope = _as_gene_scope(metadata.get("gene_scope") if isinstance(metadata, Mapping) else None)
    return RouteCarry(
        route=route,
        source=source if source in SOURCES else None,
        reason=reason,
        scope=scope if scope in SCOPES else None,
        gene_scope=gene_scope,
    )
