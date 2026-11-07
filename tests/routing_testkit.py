"""Builders for the tests that run a BGC through Chemical Structure with a route they choose (T233).

Since T233 the structure route decides which engines run, so a test of an engine (RAIChU, the A-domain predictors, MASPR, the
RiPP hunter) needs the route that lets it run. Two ways to get one, both here:

* :func:`nrps_line` / :func:`core` build the **evidence** (the cores a real run reads from antiSMASH's region GenBank and
  FunBGCeX's table) and :func:`with_evidence` hands it to ``ChemicalStructurePredictor``; the real router then decides. The
  route is then a consequence of the evidence, as in a run.
* :func:`force_route` fabricates the router's **result** for a BGC (a locus route and one core per locus tag), for the tests
  whose subject is what an engine does *given* a route (the route itself is tested in ``test_structure_routing.py``).

Nothing here runs a tool, opens the network or needs ``funsuite setup``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from funsuite_bgc_np import routing_mapping as mapping
from funsuite_bgc_np import chemical_structure
from funsuite_bgc_np import structure_routing as routing
from funsuite_bgc_np.consolidation.models import (
    ConsolidatedBGC,
    CoreDomain,
    CoreEvidence,
    CoreIntegrity,
    CoreModuleCounts,
    CoreSourceLabel,
    FunbgcexRippCall,
    HintSmiles,
    RouteContribution,
    RouteReason,
)

A_ASSEMBLE, A_PARTIAL, B_HOMOLOGY, B_CLASS, REVIEW, SKIP = mapping.ROUTES
AS, FB, FG = mapping.TOOL_ANTISMASH, mapping.TOOL_FUNBGCEX, mapping.TOOL_FBGM

#: A canonical class per route, for a core that stands for "a core of that route".
_CLASS_OF_ROUTE = {
    A_ASSEMBLE: "NRPS_MODULAR",
    A_PARTIAL: "NRPS_LIKE",
    B_HOMOLOGY: "PKS_HR",
    B_CLASS: "TERPENE_SYNTHASE",
    REVIEW: "NRPS_BACTERIAL_TYPE",
}


def label(spec: str) -> CoreSourceLabel:
    """``"AS:NRPS"`` / ``"FB:HR-PKS"`` / ``"FG:PKS"``: a routing tool's nomination of a core."""
    tool, name = spec.split(":", 1)
    return CoreSourceLabel(tool={"AS": AS, "FB": FB, "FG": FG}[tool], label=name, original_id="x")


def core(
    tag: str,
    *labels: str,
    order: str = "",
    antismash: int | None = None,
    funbgcex: int | None = None,
    region: str | None = "scaf.region001.gbk",
    edge: bool | None = False,
    start: int = 1000,
) -> CoreEvidence:
    """A core with ``labels`` (``"AS:NRPS"``), a FunBGCeX domain order (``"A-T-C-A-T-CT"``) and module counts."""
    tokens = [t for t in order.split("-") if t]
    return CoreEvidence(
        locus_tag=tag,
        start=start,
        end=start + 4000,
        strand=1,
        source_labels=[label(spec) for spec in labels],
        domain_architecture=[CoreDomain(source=FB, name=token) for token in tokens],
        module_counts=CoreModuleCounts(
            antismash=antismash, funbgcex=funbgcex, agree=None if antismash is None or funbgcex is None else antismash == funbgcex
        ),
        integrity=CoreIntegrity(),
        contig_edge=edge if region else None,
        region_file=region,
    )


def nrps_line(*tags: str, modules: int = 2) -> list[CoreEvidence]:
    """The cores of a collinear NRPS that passes G1 (``modules`` A-T modules by both sources) and G4: ``A_ASSEMBLE`` once
    every A domain has a call."""
    return [
        core(tag, "AS:NRPS", "FB:NRPS", order="A-T-C-A-T-CT", antismash=modules, funbgcex=modules, start=1000 + 5000 * i)
        for i, tag in enumerate(tags)
    ]


def nrps_like(tag: str) -> CoreEvidence:
    """An NRPS-like core (``A-T-R``, one module): ``A_PARTIAL``."""
    return core(tag, "AS:NRPS-like", "FB:NRPS-like", order="A-T-R", antismash=1, funbgcex=1)


def evidence(
    cores: Sequence[CoreEvidence], hints: Sequence[HintSmiles] = (), ripp_calls: Sequence[FunbgcexRippCall] = ()
) -> chemical_structure._Evidence:
    """The ``_Evidence`` ``ChemicalStructurePredictor._routing_evidence`` returns: cores, hints, FunBGCeX's RiPP calls (T372), no problems."""
    return chemical_structure._Evidence(list(cores), list(hints), [], [], list(ripp_calls))


def with_evidence(
    monkeypatch: Any,
    cores: Sequence[CoreEvidence] | Mapping[str, Sequence[CoreEvidence]],
    hints: Sequence[HintSmiles] = (),
    ripp_calls: Sequence[FunbgcexRippCall] = (),
) -> None:
    """Make ``ChemicalStructurePredictor`` read ``cores`` as the routing evidence (of every BGC, or of the BGC id's key)."""

    def harvested(self: Any, bgc: ConsolidatedBGC, *args: Any, **kwargs: Any) -> chemical_structure._Evidence:
        chosen = cores.get(bgc.consolidated_id, ()) if isinstance(cores, Mapping) else cores
        return evidence(chosen, hints, ripp_calls)

    monkeypatch.setattr(chemical_structure.ChemicalStructurePredictor, "_routing_evidence", harvested)


def routed_core(tag: str, route: str, canonical_class: str | None = None, *, scaffold: bool = True) -> CoreEvidence:
    """A core the router already routed to ``route`` (what ``RoutingResult.cores`` holds)."""
    name = canonical_class or _CLASS_OF_ROUTE.get(route, "OTHER")
    return core(tag, "AS:NRPS").model_copy(
        update={
            "canonical_class": name,
            "structure_route": route,
            "contributions": [RouteContribution(canonical_class=name, structure_route=route, scaffold_forming=scaffold)],
            "route_reasons": [RouteReason(code="class_route", core=tag, message=f"AS:NRPS -> {name}: {route}")],
            "route_method": routing.ROUTE_METHOD,
        }
    )


def result_of(route: str, tags: Sequence[str] = (), canonical_class: str | None = None, maspr_loci: Sequence[str] | None = None) -> routing.RoutingResult:
    """A fabricated ``RoutingResult``: the locus route ``route`` and one routed core per locus tag."""
    cores = [routed_core(tag, route, canonical_class) for tag in tags]
    reasons = [r for c in cores for r in c.route_reasons]
    if not cores:
        reasons = [RouteReason(code=routing.NO_CORE_ENZYME, message="no core enzyme was named by any routing tool")]
    return routing.RoutingResult(
        structure_route=route,
        route_reasons=reasons,
        mixed_locus=False,
        cores=cores,
        maspr_loci=list(tags if maspr_loci is None else maspr_loci) if route in (A_ASSEMBLE, A_PARTIAL) else [],
    )


def force_route(
    monkeypatch: Any,
    routes: Mapping[str, str | routing.RoutingResult | Callable[[ConsolidatedBGC], routing.RoutingResult]] | str,
    *,
    tags_of: Callable[[ConsolidatedBGC], Sequence[str]] | None = None,
) -> None:
    """Make ``ChemicalStructurePredictor._route`` answer ``routes`` (a route per consolidated id, or one route for every BGC).

    A route given as a string becomes one routed core per gene of the BGC that holds a domain (``tags_of`` overrides which
    genes). A BGC the mapping does not name is ``SKIP``. For the tests whose subject is an engine given a route.
    """

    def default_tags(bgc: ConsolidatedBGC) -> list[str]:
        return [g.locus_tag for g in bgc.genes if g.domains or g.is_core]

    def routed(self: Any, bgc: ConsolidatedBGC, *args: Any, **kwargs: Any) -> routing.RoutingResult:
        chosen = routes if isinstance(routes, str) else routes.get(bgc.consolidated_id, SKIP)
        if isinstance(chosen, routing.RoutingResult):
            return chosen
        if callable(chosen):
            return chosen(bgc)
        return result_of(chosen, (tags_of or default_tags)(bgc) if chosen != SKIP else ())

    monkeypatch.setattr(chemical_structure.ChemicalStructurePredictor, "_route", routed)


def with_harvest(monkeypatch: Any, cores: Sequence[CoreEvidence] | Mapping[str, Sequence[CoreEvidence]]) -> None:
    """Make ``routing_evidence.harvest_core_evidence`` return ``cores`` (for ``predict_sample_with_maspr``, which routes with
    the harvest directly). A mapping is keyed by consolidated id."""
    from funsuite_bgc_np import routing_evidence

    def harvested(bgc: ConsolidatedBGC, sources: Any) -> routing_evidence.CoreHarvest:
        chosen = cores.get(bgc.consolidated_id, ()) if isinstance(cores, Mapping) else cores
        return routing_evidence.CoreHarvest(cores=list(chosen))

    monkeypatch.setattr(routing_evidence, "harvest_core_evidence", harvested)


def route_by_class(bgc: ConsolidatedBGC) -> routing.RoutingResult:
    """The route a real run would give a synthetic BGC, read from its consolidated class (it has no files to harvest).

    ``NRPS``: ``A_ASSEMBLE`` on the genes that hold an ``AMP-binding`` domain; ``Terpene``: ``B_CLASS``; ``Hybrid PKS-NRPS``
    and the PKS classes: ``B_HOMOLOGY`` (decision D5: a fused PKS-NRPS and an iterative PKS have no assembled structure);
    ``RiPP``: ``A_PARTIAL`` on its fungal-RiPP core; anything else ``SKIP``. A stand-in for the evidence harvest, used by the
    tests whose subject is an engine and not the router.
    """
    cls = (bgc.consensus_class or "").strip().upper()
    genes = [g for g in bgc.genes if g.domains or g.is_core]
    if cls == "NRPS":
        tags = [g.locus_tag for g in genes if any("AMP-binding" in str(d.get("domain", "")) for d in g.domains)]
        return result_of(A_ASSEMBLE, tags)
    if cls == "TERPENE":
        return result_of(B_CLASS, [g.locus_tag for g in genes])
    if cls in ("HYBRID PKS-NRPS", "PKS", "T1PKS"):
        return result_of(B_HOMOLOGY, [g.locus_tag for g in genes], "PKS_NRPS_FUSED" if "NRPS" in cls else None)
    if cls == "RIPP":
        return result_of(A_PARTIAL, [g.locus_tag for g in genes] or ["RIPP_CORE"], "RIPP_FUNGAL")
    return result_of(SKIP)


def simulate_routes(monkeypatch: Any) -> None:
    """Route every synthetic BGC by its class (:func:`route_by_class`), in ``predict_bgc``, the MASPR pre-pass and
    ``funsuite maspr``."""

    def routed(self: Any, bgc: ConsolidatedBGC, *args: Any, **kwargs: Any) -> routing.RoutingResult:
        return route_by_class(bgc)

    monkeypatch.setattr(chemical_structure.ChemicalStructurePredictor, "_route", routed)
    monkeypatch.setattr(chemical_structure, "_maspr_loci_for", lambda bgc, sources: set(route_by_class(bgc).maspr_loci))


def called_domains(*tags: str, per_gene: int = 2) -> list[Any]:
    """Every A domain of the genes ``tags`` called by antiSMASH (a stand-in for the substrate calls of antiSMASH's JSON, which the
    trimmed fixtures do not hold), so gate G5 passes for those genes."""
    from funsuite_bgc_np.consolidation.models import ADomainFeature, PredictorCall

    return [
        ADomainFeature(
            domain_id=f"{tag}_A{index}",
            locus_tag=tag,
            domain_type="A",
            tool="antiSMASH_NRPSPredictor",
            predicted_substrate="Leu",
            predictor_calls=[PredictorCall(tool="antiSMASH_NRPSPredictor", substrate="Leu", rank=1)],
        )
        for tag in tags
        for index in range(per_gene)
    ]


def with_calls(monkeypatch: Any, *tags: str) -> None:
    """Make the specificity step return :func:`called_domains` for ``tags``."""
    monkeypatch.setattr(chemical_structure.ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: called_domains(*tags))
