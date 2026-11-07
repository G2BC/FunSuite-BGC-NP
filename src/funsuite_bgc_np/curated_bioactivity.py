"""Bioactivity & Properties of the curated compounds of a BGC (T604, board decision 68 D-C1 and D-C6 A).

Bioactivity & Properties profiles the structure of record (``curated_join.py``, T602). For a BGC whose structure of record is curated it makes one record per curated compound
(:class:`~funsuite_bgc_np.consolidation.models.CuratedCompoundProfile`): the predicted properties (PIKAChU mass, ADMET-AI, Deep-PK) computed on the curated structure, labelled predictions
by their tool provenance, **beside** MIBiG's curated bioactivities of the compound, labelled ``observed (curated)`` (:func:`observations`). An observation is never turned into a score and a
score never replaces an observation.

**Contradictions** (:func:`compare`): a predicted endpoint contradicts a curated observation only under an explicit mapping rule between a MIBiG bioactivity name and a Deep-PK endpoint
(``TOOL_DEFAULTS["curated_bioactivity"]["contradiction_rules"]``, ``funsuite-heuristic:curated-activity-contradiction``). The table is empty: MIBiG's names are activities against organisms or
cells and Deep-PK's endpoints are pharmacokinetic and organ-toxicity properties of a drug candidate in a human, so no pair measures the same property and none is invented. A compound with no
comparable pair has ``contradicts_curated`` ``null`` (not ``false``) and ``activity_comparison.reason`` says why.

The superseded prediction of a curated BGC is kept apart (:func:`predicted_benchmark`): its mass and ADMET-AI profile, computed locally, are benchmark-only and never the BGC's properties; it is
never sent to Deep-PK, an external service. This module holds the pure functions; ``bioactivity_properties.py`` runs the tools and calls them.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .consolidation.models import (
    PREDICTED_PROFILE_BENCHMARK_NOTE,
    CuratedActivityComparison,
    CuratedBioactivity,
    CuratedBioactivityObservation,
    DeepPKProfile,
    PredictedActivityContradiction,
    PredictedProfileBenchmark,
    StructureCompleteness,
    heuristic_method,
)
from .defaults import TOOL_DEFAULTS

CONTRADICTION_METHOD = heuristic_method("curated-activity-contradiction")

#: Why a compound has no comparison when the rule table is empty (recorded in ``activity_comparison.reason``).
NO_RULES_REASON = (
    "no rule maps a MIBiG bioactivity name to a Deep-PK endpoint (they do not measure the same property), so no predicted activity was compared with a curated observation; "
    "this is not agreement"
)
NO_OBSERVATIONS_REASON = "MIBiG records no bioactivity for this compound"
NO_PREDICTION_REASON = "no Deep-PK answer for this compound, so there is nothing to compare"
NO_PAIR_REASON = "no rule pairs a curated observation of this compound with an endpoint Deep-PK predicted"


def observations(bioactivities: Sequence[CuratedBioactivity]) -> list[CuratedBioactivityObservation]:
    """MIBiG's curated bioactivities of a compound as labelled observations, in MIBiG's order, de-duplicated by name and observed flag (references merged)."""
    merged: dict[tuple[str, bool | None], CuratedBioactivityObservation] = {}
    for bioactivity in bioactivities:
        key = (bioactivity.name.strip().casefold(), bioactivity.observed)
        existing = merged.get(key)
        if existing is None:
            merged[key] = CuratedBioactivityObservation(name=bioactivity.name.strip(), observed=bioactivity.observed, references=list(dict.fromkeys(bioactivity.references)))
        else:
            existing.references = list(dict.fromkeys([*existing.references, *bioactivity.references]))
    return list(merged.values())


def _rules() -> list[Mapping[str, Any]]:
    return [r for r in TOOL_DEFAULTS["curated_bioactivity"]["contradiction_rules"] if isinstance(r, Mapping)]


def _rule_text(rule: Mapping[str, Any]) -> str:
    return f"{rule['curated_name']} -> {rule['source']}:{rule['endpoint']} (expected when observed: {', '.join(str(v) for v in rule['expected_when_observed'])})"


def compare(
    observed: Sequence[CuratedBioactivityObservation], deeppk: DeepPKProfile | None
) -> tuple[bool | None, list[PredictedActivityContradiction], CuratedActivityComparison]:
    """``(contradicts_curated, contradictions, comparison)`` of a compound's predictions against its curated observations under the mapping rules.

    A rule applies to an observation of the same name (case-insensitive) with a recorded ``observed`` flag, and to a Deep-PK endpoint of the rule's name that the answer holds. An observed activity
    (``observed`` true) is contradicted when the endpoint's prediction is outside ``expected_when_observed``; a tested-and-absent one (false) when it is inside. ``contradicts_curated`` is
    ``None`` when no pair could be compared (the reason is in the comparison), ``True`` when any pair contradicts and ``False`` otherwise.
    """
    rules = _rules()
    contradictions: list[PredictedActivityContradiction] = []
    compared = 0
    endpoints = {e.name.strip().casefold(): e for e in deeppk.endpoints} if deeppk is not None else {}
    for rule in rules:
        endpoint = endpoints.get(str(rule["endpoint"]).strip().casefold())
        if endpoint is None:
            continue
        expected = {str(v).strip().casefold() for v in rule["expected_when_observed"]}
        for observation in observed:
            if observation.observed is None or observation.name.strip().casefold() != str(rule["curated_name"]).strip().casefold():
                continue
            compared += 1
            agrees = str(endpoint.prediction).strip().casefold() in expected
            if agrees != observation.observed:
                contradictions.append(
                    PredictedActivityContradiction(
                        curated_name=observation.name,
                        curated_observed=observation.observed,
                        source="deeppk",
                        endpoint=endpoint.name,
                        predicted=str(endpoint.prediction),
                        rule=_rule_text(rule),
                    )
                )
    reason: str | None = None
    if compared == 0:
        if not rules:
            reason = NO_RULES_REASON
        elif not observed:
            reason = NO_OBSERVATIONS_REASON
        elif deeppk is None:
            reason = NO_PREDICTION_REASON
        else:
            reason = NO_PAIR_REASON
    comparison = CuratedActivityComparison(rules=len(rules), compared=compared, reason=reason, method=CONTRADICTION_METHOD)
    return (None if compared == 0 else bool(contradictions)), contradictions, comparison


def predicted_benchmark(
    smiles: str,
    completeness: StructureCompleteness | None,
    *,
    values: Mapping[str, float | int | None],
    admet: dict[str, Any] | None,
    withheld: Mapping[str, str],
    method: str | None,
    structure_scope: str | None = None,
) -> PredictedProfileBenchmark:
    """The benchmark block of a superseded prediction: the local values (``molecular_weight`` and the ADMET-AI fields; ``None`` where a tool gave none), the reasons the external service was not asked."""
    return PredictedProfileBenchmark(
        smiles=smiles,
        structure_completeness=completeness,
        structure_scope=structure_scope,  # type: ignore[arg-type]  # T454: the Chemical Structure record's, carried
        molecular_weight=values.get("molecular_weight"),  # type: ignore[arg-type]
        logp=values.get("logp"),  # type: ignore[arg-type]
        tpsa=values.get("tpsa"),  # type: ignore[arg-type]
        hbd=values.get("hbd"),  # type: ignore[arg-type]
        hba=values.get("hba"),  # type: ignore[arg-type]
        qed=values.get("qed"),  # type: ignore[arg-type]
        lipinski_violations=values.get("lipinski_violations"),  # type: ignore[arg-type]
        admet_ai=admet,
        withheld=dict(withheld),
        note=PREDICTED_PROFILE_BENCHMARK_NOTE,
        method=method,
    )


__all__: Sequence[str] = ("compare", "observations", "predicted_benchmark")
