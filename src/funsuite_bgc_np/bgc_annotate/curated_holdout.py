"""T607: hold-out modes and metrics of the curated-match evaluation (pure functions; no tool, no search, no database).

Af293 is the source organism of most of its own references, so a label measured on Af293 with every reference in place measures retrieval, not transfer. A hold-out mode removes, at
query time and by NCBI taxid (T437's taxon relation of the entry's organism to the genome), the entries the genome itself could have contributed: ``exclude_strain`` the relations R0 and
R1, ``exclude_species`` R0 to R2, ``exclude_genus`` R0 to R3. An entry whose taxon relation is ``not_assessed`` is KEPT (nothing says it is the genome's own) and counted apart by the caller.
The production default is no hold-out (:data:`NO_HOLDOUT`): :func:`~funsuite_bgc_np.bgc_annotate.curated_match.decide_bgc` takes no exclusion unless asked.

The metrics are the card's (Wilson 95 % intervals): S1 precision on the InChIKey skeleton (its first block), S2 precision (a truth compound, or a congener: the caller says it from the
recorded missing-gene explanation and the compound classes), recall per characterised cluster, and the S3/S4 rate on clusters that have a truth compound. Nothing here flips a policy:
:func:`s2_claim_check` only REPORTS whether board decision 68 D-C2's condition holds; the change of ``TOOL_DEFAULTS["curated_match"]["s2_claim"]`` (with its ``rule_version``) is a
recorded decision of the PI.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from funsuite_bgc_np import taxon_relation as taxrel
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

HOLDOUT_METHOD = "funsuite-heuristic:curated-holdout"
HOLDOUT_VERSION = "1"
NO_HOLDOUT = "none"
HOLDOUT_EXCLUDED_RELATIONS: Mapping[str, frozenset[str]] = {
    NO_HOLDOUT: frozenset(),
    "exclude_strain": frozenset({taxrel.R0, taxrel.R1}),
    "exclude_species": frozenset({taxrel.R0, taxrel.R1, taxrel.R2}),
    "exclude_genus": frozenset({taxrel.R0, taxrel.R1, taxrel.R2, taxrel.R3}),
}
HOLDOUT_MODES: tuple[str, ...] = tuple(HOLDOUT_EXCLUDED_RELATIONS)
#: Board decision 68 D-C2: S2 reverts from ``curated_analogue`` to ``analog_of`` when its precision under ``exclude_species`` is below this.
S2_REVERT_MIN_PRECISION = 0.80
WILSON_Z = 1.959964


def excluded_relations(mode: str) -> frozenset[str]:
    """The taxon relations a mode removes; an unknown mode is an error, never "no hold-out"."""
    if mode not in HOLDOUT_EXCLUDED_RELATIONS:
        raise ValueError(f"hold-out mode {mode!r}: one of {', '.join(HOLDOUT_MODES)}")
    return HOLDOUT_EXCLUDED_RELATIONS[mode]


def holdout_record(mode: str, *, run_id: str, kept_not_assessed: int = 0) -> dict[str, object]:
    """What a run records of its hold-out: the mode, the relations removed, how many entries were kept for want of a taxon, the version and the method."""
    return {
        "mode": mode,
        "excluded_taxon_relations": sorted(excluded_relations(mode)),
        "entries_kept_taxon_not_assessed": kept_not_assessed,
        "run_id": run_id,
        "method": HOLDOUT_METHOD,
        "holdout_version": HOLDOUT_VERSION,
    }


@dataclass(frozen=True)
class Interval:
    """``k`` of ``n`` with its Wilson 95 % interval; ``None`` bounds and rate when ``n`` is 0 (no cluster to judge: never 0 or 1)."""

    k: int
    n: int
    rate: float | None
    low: float | None
    high: float | None

    def text(self) -> str:
        if self.n == 0 or self.rate is None:
            return "n/a (0 clusters)"
        return f"{self.k}/{self.n} = {self.rate:.2f} [{self.low:.2f}, {self.high:.2f}]"


def wilson(k: int, n: int, z: float = WILSON_Z) -> Interval:
    """The Wilson score interval of ``k`` successes in ``n`` trials."""
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"wilson({k}, {n}): 0 <= k <= n required")
    if n == 0:
        return Interval(0, 0, None, None, None)
    p = k / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return Interval(k, n, p, max(0.0, centre - half), min(1.0, centre + half))


def skeleton(inchikey: str | None) -> str | None:
    """The first block of an InChIKey (the connectivity skeleton, stereochemistry and isotopes left out); ``None`` for no key or one that is not an InChIKey."""
    if not inchikey:
        return None
    block = inchikey.split("-")[0]
    return block if len(block) == 14 and block.isalpha() and block.isupper() else None


@dataclass(frozen=True)
class ClusterOutcome:
    """One characterised cluster under one mode: the label of its best record, the skeletons of the compounds that record attaches (S1/S2 only: S3 stores none), the skeletons of the
    cluster's truth compounds (empty: the cluster has no truth compound) and, for an S2, whether the record is a congener of a truth compound."""

    cluster: str
    label: str | None
    attached: frozenset[str]
    truth: frozenset[str]
    congener: bool = False

    @property
    def has_truth(self) -> bool:
        return bool(self.truth)

    @property
    def hit(self) -> bool:
        """An attached compound equals a truth compound by skeleton."""
        return bool(self.attached & self.truth)


def score_mode(outcomes: Iterable[ClusterOutcome]) -> dict[str, object]:
    """The card's metrics of one mode. S1 and S2 precision are over the calls on clusters that have a truth compound (calls on a cluster with none are counted as ``unscored``);
    recall is the share of clusters with a truth compound whose best record is an S1 or S2 that attaches one; S3/S4 is the share of those clusters whose best label is S3, S4 or none."""
    items = list(outcomes)
    scored = [o for o in items if o.has_truth]
    s1 = [o for o in scored if o.label == "S1"]
    s2 = [o for o in scored if o.label == "S2"]
    recovered = [o for o in scored if o.label in ("S1", "S2") and o.hit]
    lowered = [o for o in scored if o.label in ("S3", "S4", None)]
    return {
        "clusters": len(items),
        "clusters_with_truth": len(scored),
        "s1_precision": wilson(sum(1 for o in s1 if o.hit), len(s1)),
        "s2_precision": wilson(sum(1 for o in s2 if o.hit or o.congener), len(s2)),
        "s2_precision_strict": wilson(sum(1 for o in s2 if o.hit), len(s2)),
        "recall": wilson(len(recovered), len(scored)),
        "s3_s4_rate": wilson(len(lowered), len(scored)),
        "s1_unscored": sum(1 for o in items if not o.has_truth and o.label == "S1"),
        "s2_unscored": sum(1 for o in items if not o.has_truth and o.label == "S2"),
        "labels": {label: sum(1 for o in items if o.label == label) for label in ("S1", "S2", "S3", "S4")} | {"none": sum(1 for o in items if o.label is None)},
    }


def s2_claim_check(species_mode: Mapping[str, object]) -> dict[str, object]:
    """Board decision 68 D-C2's condition on the ``exclude_species`` score: whether the S2 precision is below :data:`S2_REVERT_MIN_PRECISION` and what the policy says now. This only
    REPORTS: the claim is ``TOOL_DEFAULTS["curated_match"]["s2_claim"]`` and its ``rule_version``, changed by a recorded decision of the PI, never by this function or the script."""
    interval = species_mode["s2_precision"]
    assert isinstance(interval, Interval)
    current = str(TOOL_DEFAULTS["curated_match"]["s2_claim"])
    if interval.rate is None:
        status = "not_measurable"
    elif interval.rate < S2_REVERT_MIN_PRECISION:
        status = "condition_met_decision_required"
    else:
        status = "condition_not_met"
    return {
        "threshold": S2_REVERT_MIN_PRECISION,
        "s2_precision_exclude_species": interval.text(),
        "status": status,
        "current_s2_claim": current,
        "rule_version": TOOL_DEFAULTS["curated_match"]["rule_version"],
        "changes_policy": False,
    }


def table_rows(per_mode: Mapping[str, Mapping[str, object]]) -> Sequence[tuple[str, ...]]:
    """The metric table, one row per mode (for the report)."""
    rows = []
    for mode, score in per_mode.items():
        rows.append((mode, str(score["clusters_with_truth"]), *(score[key].text() for key in ("s1_precision", "s2_precision", "recall", "s3_s4_rate"))))  # type: ignore[union-attr]
    return rows
