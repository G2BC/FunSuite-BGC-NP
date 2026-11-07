"""BGC Annotate (Step 2): the calibration hook of the EC consensus, policy P17 (T474, task 6; the measurements are T441's and T282's).

The numbers of P17 (``ec_consensus_min_families``, ``ec_consensus_min_depth``, ``ec_ml_min_probability``, ``ec_ref_min_coverage``,
the depth table ``ec_depth_by_relation``) are provisional. This module is the code path that measures them and the structure of
the report; it measures nothing by itself, because the ground truth it needs does not exist yet: Swiss-Prot Fungi ECs with an
experimental ``CATALYTIC ACTIVITY`` line (T445's rule; T490 records each EC's evidence codes), read under **leave-own-species-out**
(T441 builds the held-out sets; the minimum number of items a cell needs is :mod:`funsuite_bgc_np.minimum_n`, 30 for the stage
``ec_consensus`` since T723, board decision 83, provisional). So a run that wants the numbers hands over the genes' decisions (or the inputs to
decide them again) and the truth, and gets, per method (the consensus and each family) and per identity bin and EC depth, the precision and
the recall, or ``not_assessed`` (the text "not assessed at this depth", never a rate) with the number of items when a cell holds fewer than ``min_n``:

* :func:`calibrate`: the decisions of :func:`.ec_consensus.decide` against the truth;
* :func:`sweep`: the same for a grid of one setting (the HIT-EC sweep of the card: 0.4, 0.5, 0.7, 0.9 of ``ec_ml_min_probability``),
  deciding every gene again for each value.

A prediction at depth *d* is right when the truth holds an EC with the same first *d* fields; an EC of fewer than *d* fields is not
a prediction at depth *d* (and a truth EC of fewer is not a target at *d*). The family's own prediction is every EC one of its
sources proposed (the vote's ``sources``, whatever the vote's status), the consensus's the accepted ECs.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .. import ec_nomenclature as ecn
from .. import minimum_n
from . import ec_consensus as ec_con

#: The stage of the minimum-n rule this module reads (``TOOL_DEFAULTS["calibration_min_n"]``).
STAGE = "ec_consensus"

#: The identity bins of the card (the identity of the closest left reference of the held-out species), lower edges.
IDENTITY_EDGES: tuple[float, ...] = (0.30, 0.50, 0.70)
IDENTITY_BINS: tuple[str, ...] = ("<0.30", "0.30-0.50", "0.50-0.70", ">=0.70")
UNBINNED = "no reference identity"
#: The EC depths measured.
DEPTHS: tuple[int, ...] = (3, 4)
CONSENSUS = "consensus"


@dataclass(frozen=True)
class Truth:
    """One gene's reference ECs: the ECs (canonical, ``x.x.x.x``) a Swiss-Prot Fungi entry of another species lists with an
    experimental ``CATALYTIC ACTIVITY`` line, and the identity of that entry to the gene, which picks the bin."""

    gene: str
    ecs: frozenset[str]
    identity: float | None = None


def identity_bin(identity: float | None) -> str:
    if identity is None:
        return UNBINNED
    return IDENTITY_BINS[sum(1 for edge in IDENTITY_EDGES if identity >= edge)]


def _truncated(ecs: Iterable[str], depth: int) -> set[str]:
    out: set[str] = set()
    for ec in ecs:
        canonical = ecn.canonical(ec.removeprefix("EC:"))
        if canonical is not None and ecn.depth(canonical) >= depth:
            cut = ecn.parent(canonical, depth)
            if cut is not None:
                out.add(cut)
    return out


def predictions(decision: ec_con.EcDecision) -> dict[str, set[str]]:
    """What each method predicts for a gene: ``consensus`` the accepted ECs, each family every EC one of its sources proposed."""
    out: dict[str, set[str]] = {CONSENSUS: set(decision.ec)}
    for vote in decision.votes:
        for source in vote.sources:
            out.setdefault(source.family, set()).add(source.ec)
    return out


def calibrate(decisions: Mapping[str, ec_con.EcDecision], truth: Sequence[Truth], *, min_n: int | None = None, families: Sequence[str] = ()) -> dict[str, Any]:
    """The report: ``cells[method][identity bin][depth]`` for the consensus and every family (``families`` adds the ones with no
    prediction at all). A cell is ``{"status": "assessed", "n", "predicted", "targets", "true_positives", "precision", "recall"}``
    (a ratio is ``None`` when its denominator is 0) or ``{"status": "not_assessed", "n", "min_n", "text": "not assessed at this depth",
    "reason"}`` when fewer than ``min_n`` genes of the bin have a truth EC at that depth (no rate is computed for it). ``n`` counts genes
    of the truth with an EC of at least that depth. ``min_n`` is :func:`~funsuite_bgc_np.minimum_n.minimum_for` of this stage (30) unless
    a caller passes its own."""
    min_n = minimum_n.minimum_for(STAGE) if min_n is None else minimum_n.check(min_n)
    predicted_by_gene = {gene: predictions(decision) for gene, decision in decisions.items()}
    methods = [CONSENSUS, *sorted({family for found in predicted_by_gene.values() for family in found if family != CONSENSUS} | set(families))]
    cells: dict[str, dict[str, dict[str, dict[str, Any]]]] = {m: {b: {} for b in (*IDENTITY_BINS, UNBINNED)} for m in methods}
    for method in methods:
        for bin_name in (*IDENTITY_BINS, UNBINNED):
            members = [item for item in truth if identity_bin(item.identity) == bin_name]
            for depth in DEPTHS:
                targets = {item.gene: _truncated(item.ecs, depth) for item in members}
                scored = [gene for gene, found in targets.items() if found]
                cells[method][bin_name][str(depth)] = minimum_n.cell(
                    len(scored),
                    min_n,
                    lambda scored=scored, targets=targets, method=method, depth=depth: _scores(scored, targets, predicted_by_gene, method, depth),
                    what=f"gene(s) with a reference EC of {depth} fields in the bin",
                )
    return {
        "method": "funsuite-heuristic:ec-consensus-calibration",
        "min_n": min_n,
        "identity_bins": [*IDENTITY_BINS, UNBINNED],
        "depths": list(DEPTHS),
        "genes": len(truth),
        "methods": methods,
        "cells": cells,
    }


def _scores(scored: Sequence[str], targets: Mapping[str, set[str]], predicted_by_gene: Mapping[str, Mapping[str, set[str]]], method: str, depth: int) -> dict[str, Any]:
    """The numbers of an assessed cell: the predictions of ``method`` for the scored genes against their truth ECs at ``depth``."""
    predicted = true_positive = target_total = 0
    for gene in scored:
        guess = _truncated(predicted_by_gene.get(gene, {}).get(method, ()), depth)
        predicted += len(guess)
        true_positive += len(guess & targets[gene])
        target_total += len(targets[gene])
    return {
        "predicted": predicted,
        "targets": target_total,
        "true_positives": true_positive,
        "precision": true_positive / predicted if predicted else None,
        "recall": true_positive / target_total if target_total else None,
    }


@dataclass
class GeneCase:
    """The inputs :func:`.ec_consensus.decide` takes for one gene, kept so that every gene can be decided again for another setting."""

    rows: Sequence[Any]
    classes: Sequence[ec_con.ClassView] = ()
    integrity_by_pfam: Mapping[str, str] = field(default_factory=dict)
    ko_assessments: Mapping[str, Any] | None = None
    ko_table: Any = None


def decide_cases(cases: Mapping[str, GeneCase], rule: ec_con.EcRule, values: Mapping[str, Any]) -> dict[str, ec_con.EcDecision]:
    """Every gene decided with ``values`` (``TOOL_DEFAULTS["bgc_annotate"]`` or a copy with one setting changed)."""
    return {
        gene: ec_con.decide(
            case.rows,
            rule,
            values,
            classes=case.classes,
            integrity_by_pfam=case.integrity_by_pfam,
            ko_assessments=case.ko_assessments,
            ko_table=case.ko_table,
        )
        for gene, case in cases.items()
    }


def sweep(
    cases: Mapping[str, GeneCase],
    rule: ec_con.EcRule,
    values: Mapping[str, Any],
    setting: str,
    grid: Sequence[Any],
    truth: Sequence[Truth],
    *,
    min_n: int | None = None,
) -> dict[str, dict[str, Any]]:
    """:func:`calibrate` for each value of ``grid`` of one setting, by the value (``str``): the HIT-EC sweep of the card is
    ``sweep(cases, rule, values, "ec_ml_min_probability", (0.4, 0.5, 0.7, 0.9), truth)``. The setting must be one the
    rule reads."""
    if setting not in values:
        raise KeyError(f"{setting!r} is no setting of TOOL_DEFAULTS['bgc_annotate']")
    return {str(value): calibrate(decide_cases(cases, rule, {**values, setting: value}), truth, min_n=min_n) for value in grid}
