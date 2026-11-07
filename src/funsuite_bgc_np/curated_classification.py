"""Chemical Classification of the curated compounds of a BGC (T603, board decision 68 D-C1 and D-C5).

Chemical Classification runs on the structure of record (``curated_join.py``, T602). For a BGC whose structure of record is curated (``curated`` or ``curated_analogue``) it classifies **each
curated compound** (:class:`~funsuite_bgc_np.consolidation.models.CuratedCompoundClassification`): NP-Classifier, run locally, ClassyFire (with T462's rule for a stereo-free entity) and the
backbone rule class, beside MIBiG's own ``classes`` of the compound (``curated_classes``), which the tools never overwrite. Under D-C5 = A no compound is a headline: the BGC's class is the **set** of
its compounds' classes (:func:`class_set_of`, ``class_disagreement`` when two compounds differ in a vocabulary).

A curated compound is a known, published compound, so its structure may be sent to ClassyFire; the predicted scaffold of a curated BGC may not (D-C1), and its classes are kept in the
:class:`~funsuite_bgc_np.consolidation.models.PredictedBenchmark` block alone, never in the BGC's own ``npclassifier_*`` / ``classyfire_*`` fields. A curated compound whose structure has a wildcard
atom (T113) is listed and never scored.

This module holds the pure functions; ``chemical_classification.py`` runs the tools and calls them.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .classyfire import ClassyFireResult
from .consolidation.models import (
    PREDICTED_BENCHMARK_NOTE,
    CuratedClassSet,
    CuratedCompoundClassification,
    CuratedStructure,
    PredictedBenchmark,
    StructureCompleteness,
    heuristic_method,
)
from .npclassifier import NPClassifierResult
from .structure_completeness import CONSUMER_CLASSYFIRE, CONSUMER_NPCLASSIFIER, WITHHELD_KEY

COMPOUND_METHOD = heuristic_method("curated-compound-classification")
CLASS_SET_METHOD = heuristic_method("curated-class-set")
BENCHMARK_METHOD = heuristic_method("predicted-benchmark-classification")

#: The vocabularies the class set compares, each with the field of a compound record it reads.
CLASS_VOCABULARIES: tuple[tuple[str, str], ...] = (
    ("npclassifier_pathway", "npclassifier_pathway"),
    ("npclassifier_class", "npclassifier_class"),
    ("classyfire_class", "classyfire_class"),
    ("curated_class", "curated_classes"),
)


def _labels(value: Any) -> frozenset[str]:
    """The labels of a compound's value in one vocabulary: a ``"; "``-joined string (NP-Classifier) or a list (MIBiG's classes); empty when there is none."""
    if value is None:
        return frozenset()
    parts = value if isinstance(value, (list, tuple)) else str(value).split("; ")
    return frozenset(p.strip() for p in parts if p and p.strip())


def compound_record(
    structure: CuratedStructure,
    *,
    completeness: StructureCompleteness | None,
    np_result: NPClassifierResult | None,
    cf_result: ClassyFireResult | None,
    rule_class: str | None,
    withheld: Mapping[str, str] | None = None,
    np_error: str | None = None,
    cf_error: str | None = None,
    cf_http_status: int | None = None,
) -> CuratedCompoundClassification:
    """The classification record of one curated compound. Each ``*_error`` is why a service gave no answer for it (recorded only when it did not answer), ``withheld`` the reason the compound was
    not given to a service (a fragment)."""
    meta: dict[str, Any] = {
        "provenance": {
            "npclassifier": np_result.method if np_result is not None else "not_computed",
            "classyfire": cf_result.method if cf_result is not None else "not_computed",
            "funsuite_rule_based_class": COMPOUND_METHOD if rule_class else "not_computed",
        }
    }
    if withheld:
        meta[WITHHELD_KEY] = dict(withheld)
    if np_result is not None:
        meta["npclassifier"] = np_result.to_dict()
    elif np_error:
        meta["npclassifier_error"] = np_error
    if cf_result is not None:
        meta["classyfire"] = cf_result.to_dict()
    elif cf_error:
        meta["classyfire_error"] = cf_error
        if cf_http_status is not None:
            meta["classyfire_http_status"] = cf_http_status
    return CuratedCompoundClassification(
        key=structure.key,
        name=structure.name,
        smiles=structure.smiles,
        structure_origin=structure.structure_origin,
        structure_source=structure.structure_source,
        record_id=structure.record_id,
        label=structure.label,
        claim=structure.claim,
        curated_classes=list(structure.curated_classes),
        structure_completeness=completeness,
        npclassifier_pathway=NPClassifierResult.join(np_result.pathway_results) if np_result else None,
        npclassifier_superclass=NPClassifierResult.join(np_result.superclass_results) if np_result else None,
        npclassifier_class=NPClassifierResult.join(np_result.class_results) if np_result else None,
        classyfire_kingdom=cf_result.label("kingdom") if cf_result else None,
        classyfire_superclass=cf_result.label("superclass") if cf_result else None,
        classyfire_class=cf_result.label("class") if cf_result else None,
        classyfire_subclass=cf_result.label("subclass") if cf_result else None,
        funsuite_rule_based_class=rule_class,
        method=COMPOUND_METHOD,
        metadata=meta,
    )


def class_set_of(basis: str, compounds: Sequence[CuratedCompoundClassification]) -> CuratedClassSet:
    """The BGC's class as the set of its compounds' classes (D-C5 A): per vocabulary the sorted union of the labels of the compounds that answer in it, and ``class_disagreement`` when two of
    them answer with different label sets. No compound is preferred and nothing is voted: a vocabulary that one compound answers has a set and no disagreement."""
    classes: dict[str, list[str]] = {}
    answered: dict[str, int] = {}
    disagreement: list[str] = []
    for vocabulary, field in CLASS_VOCABULARIES:
        sets = [s for s in (_labels(getattr(c, field)) for c in compounds) if s]
        if not sets:
            continue
        classes[vocabulary] = sorted(frozenset().union(*sets))
        answered[vocabulary] = len(sets)
        if len(set(sets)) > 1:
            disagreement.append(vocabulary)
    return CuratedClassSet(
        basis=basis,  # type: ignore[arg-type]
        compounds=len(compounds),
        classes=classes,
        compounds_answered=answered,
        class_disagreement=bool(disagreement),
        disagreement_in=disagreement,
        method=CLASS_SET_METHOD,
    )


def predicted_benchmark(
    smiles: str, completeness: StructureCompleteness | None, np_result: NPClassifierResult | None, withheld: Mapping[str, str], structure_scope: str | None = None
) -> PredictedBenchmark:
    """The benchmark block of a superseded prediction: NP-Classifier's local answer for the predicted SMILES (``None`` where it gave none), the reason ClassyFire was not asked."""
    kept = {service: reason for service, reason in withheld.items() if service in (CONSUMER_CLASSYFIRE, CONSUMER_NPCLASSIFIER)}
    return PredictedBenchmark(
        smiles=smiles,
        structure_completeness=completeness,
        structure_scope=structure_scope,  # type: ignore[arg-type]  # T454: the Chemical Structure record's, carried
        npclassifier_pathway=NPClassifierResult.join(np_result.pathway_results) if np_result else None,
        npclassifier_superclass=NPClassifierResult.join(np_result.superclass_results) if np_result else None,
        npclassifier_class=NPClassifierResult.join(np_result.class_results) if np_result else None,
        npclassifier=np_result.to_dict() if np_result is not None else None,
        withheld=kept,
        note=PREDICTED_BENCHMARK_NOTE,
        method=BENCHMARK_METHOD,
    )


__all__: Sequence[str] = ("CLASS_VOCABULARIES", "class_set_of", "compound_record", "predicted_benchmark")
