"""The calibration of the virulence submodule and its records (T688, board decision 79, the T282 pattern; spec ``docs/bgc_annotate.md`` §32.14).

Every number the E-track (T679-T683, T686) started with was borrowed: T679's PHI-base floors are T270's characterized-reference floors, a classifier row
starts at its cap (EffectorP 3.0 E4, FunVFPred E5, decision 79 T677 D3 = B). T688 replaces the borrowed numbers with measured ones. The measurements
are run by the maintainer script ``tests/benchmark/virulence_calibration.py`` (never by a pipeline), each writes a record under
``resources/virulence/``, and everything the pipeline reads is a constant that **traces to one of those records**:

* **Measurement 1, the PHI-base transfer floors** (:data:`M1`): ``TOOL_DEFAULTS["bgc_annotate"]["phibase"]["floors"]``, by host track (plant, animal),
  phenotype class (strong, weak, tested negative) and relation of the reference's pathogen to the query's (same genus, another genus of Pezizomycotina,
  outside Pezizomycotina). Rule: :func:`choose` (:func:`bar_for`).
* **Measurement 1b, the same strata against realistic negatives** (:data:`M1B`, T716): measurement 1's negatives are PHI-base's own tested negatives, which makes its gold set 64 %
  (plant) and 80 % (animal) positive by construction, far from the share of virulence-associated genes among the proteins a run annotates. 1b keeps measurement 1's positives and
  replaces the negatives by proteins that are not PHI-base's (reviewed Swiss-Prot Fungi proteins of Pezizomycotina, PHI-base's proteins and their >= 95 % neighbours removed),
  weighted to a stated positive rate (:func:`realistic_rate`). It is an evaluation set: it chooses nothing beyond what :func:`decide_realistic` (the rule of measurement 1) chooses on
  it, and it decides the floors of the tracks the policies list (:func:`adopted_floors_table`). Rule: :func:`evaluate_realistic_stratum`.
* **Measurement 2, EffectorP 3.0 on held-out proteins** (:data:`M2`): ``policies.P19.classifier_calibration.effector_prediction.plant``. Rule:
  :func:`choose_classifier`.
* **Measurement 3, FunVFPred on *A. fumigatus*** (:data:`M3`, run 2026-11-07): ``policies.P19.classifier_calibration.virulence_prediction.animal``. Rule: :func:`choose_classifier`
  with cap E5, on the proteins that are not identical or near to a protein FunVFPred was trained on.
* Measurements 4 and 5 (the secretome recall penalty, the false-positive load) are built as harness functions here and as commands of the script; their records do not exist
  until they are run (:func:`recorded_measurements`). Measurement 4 also takes PHI-base's own fungal effector proteins, carried through the same gate as a protein set (never the per-genome
  penalty), as a stratum of its own beside the genomes' (:func:`effector_kind`, :func:`secretome_effector_population`).

**The release gate** (T686's data in ``policies.P19.release_gate``, enforced by :func:`gate_problems` and ``tests/test_virulence_calibration.py``): a
measurement id may be listed in ``release_gate.measurements`` only when its record exists, is valid, carries the measurement's date and source and is the
record the entry names (its sha256 included); a constant of ``classifier_calibration`` may exist only when the measurements ``classifier_requires`` names
are recorded; and every constant the pipeline reads from a record equals the record's choice. A constant at its starting value because the measurement
CONFIRMED it is a constant with a record (EffectorP's level E4 is the cap and is recorded as measured), not a constant without one.

Nothing here runs at annotation time. This module is the statistics, the rules and the layout of the records, so that the script and the tests share them.

**The judgement calls are data (T716).** The targets (E2, E3), the prior term, the realistic positive rate and the tracks 1b decides are not constants of this module but
``policies.P19.release_gate.judgement_calls`` (:func:`judgement_calls`), each with its reason and who set it, read when first used (the names :data:`E2_TARGET`, :data:`E3_TARGET`,
:data:`CLASSIFIER_E3_TARGET`, :data:`REALISTIC_RATE` and :data:`PRIOR_TERM_TRACKS` are attributes read from there, so ``cal.E3_TARGET`` still works and the pipeline, which never uses them, pays
nothing). A later measurement or the PI moves one by editing that data and re-running the measurement; ``tests/test_virulence_calibration.py`` fails until the records say the same.

**What the rule searches.** The grid has three floors (identity, coverage, bit score), but a rule that picks the best of 455 points per stratum picks the point where
noise happens to pass the bar (the first run did: a bit score floor of 300 that "rescued" a stratum on 55 queries). The rule therefore searches **identity
alone** at the annotator's own search floors for the other two (coverage 0.50, no bit score floor): thirteen points, nested (a higher floor calls a subset),
so the loosest floor that still passes is the one that calls the most queries correctly. Coverage and bit score are *measured*, not searched: for the chosen
identity the record keeps what tightening either does to the lower bound (:func:`tightening`) and whether any gain reaches :data:`MIN_GAIN` (it is a finding
for the PI when it does, never a constant).

**Statistics.** Intervals are Wilson 95 % intervals on queries; a cluster bootstrap over the queries joined into clusters (>= 40 % identity and 60 %
coverage, from the search's own hits) confirms the floors a rule picks, because a family of orthologues tested in ten species is one observation of
phenotype conservation, not ten. Accuracy is never reported for an imbalanced task: MCC, PR-AUC (average precision) and the precision at a fixed
recall are (the review's §10.2).
"""

from __future__ import annotations

import functools
import hashlib
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from importlib import resources
from typing import Any

import numpy as np
import yaml

from .. import minimum_n
from ..consolidation.models import heuristic_method

#: ``method`` of every record: a FunSuite measurement over the tools' own output and PHI-base's own proteins.
METHOD = heuristic_method("virulence-calibration")
RECORD_FORMAT = "1"
#: The five measurements of the card, the order of ``policies.P19.release_gate.names``, and the file each one's record is.
M1, M2, M3, M4, M5 = "1", "2", "3", "4", "5"
#: Measurement 1b (T716): measurement 1's strata against realistic negatives. Not one of the card's five and not required by any host context (the floors it can change are
#: measurement 1's, the gate's name for them is "1"); it is recorded like the others and listed in ``release_gate.measurements`` and ``names``.
M1B = "1b"
MEASUREMENTS: tuple[str, ...] = (M1, M1B, M2, M3, M4, M5)
RECORD_FILES: Mapping[str, str] = {
    M1: "phibase_transfer_calibration.json",
    M1B: "phibase_realistic_calibration.json",
    M2: "effectorp_calibration.json",
    M3: "funvfpred_calibration.json",
    M4: "secretome_penalty.json",
    M5: "false_positive_load.json",
}
#: The package directory of the records (``resources/virulence/``).
RECORD_DIR = ("virulence",)
Z95 = 1.959963984540054

#: The host tracks, the phenotype classes of a PHI-base reference (``strong``: loss of pathogenicity or an effector phenotype; ``weak``: reduced or increased
#: virulence; ``negative``: the tested negative ``unaffected pathogenicity``) and the relation of the reference's pathogen to the query organism.
TRACKS: tuple[str, ...] = ("plant", "animal")
CLASSES: tuple[str, ...] = ("strong", "weak", "negative")
RELATIONS: tuple[str, ...] = ("same_genus", "other_genus", "outside_pezizomycotina", "near_identical")
#: The fourth relation is not about taxa: a hit at or above this identity to ANOTHER record is a copy of the query (the same gene in another strain, the same protein
#: tested in another study). The hold-out of spec §5 rule 5 removes such hits from the first three strata, so that no protein is scored against a copy of itself; they
#: are measured apart, as the replication of a phenotype between independent records, which is the evidence for a genome that is itself in PHI-base.
NEAR_IDENTICAL_MIN = 0.95
LEVELS: tuple[str, ...] = ("E1", "E2", "E3", "E4", "E5")

#: The grid of the three floors of measurement 1 (identity, the smaller of the two coverages, bit score). The annotator's own search keeps hits with both
#: coverages >= 0.50 (``--query-cover 50 --subject-cover 50``), so a coverage floor below 0.50 changes nothing and is not on the grid.
IDENTITY_GRID: tuple[float, ...] = (*(round(0.30 + 0.05 * i, 2) for i in range(13)), 0.95)  # 0.30 ... 0.90, and the near-identical point 0.95
COVERAGE_GRID: tuple[float, ...] = (0.50, 0.60, 0.70, 0.80, 0.90)
BITSCORE_GRID: tuple[float, ...] = (0.0, 50.0, 75.0, 100.0, 150.0, 200.0, 300.0)

#: The criterion of measurement 1, stated and not derived (the record keeps the whole grid and the choice at other targets, so a reader who wants another trade-off reads it from
#: there): the lower end of the 95 % interval of the precision of the call must reach the target of the level AND the prevalence of the track's gold set (a hit that does not
#: beat the prior adds nothing; the tracks it binds on are ``judgement_calls()["prior_term"]["tracks"]``), on at least MIN_QUERIES queries. THE TARGETS ARE DATA: E2 0.85 and E3 0.75
#: are ``policies.P19.release_gate.judgement_calls.targets`` (read by :func:`target_e2` / :func:`target_e3`, and as the attributes ``E2_TARGET`` / ``E3_TARGET`` of this module) with
#: the measurement behind them: at 0.80 / 0.90 a strong phenotype in the genome's genus has no E3 floor on the plant track (Wilson lower bound 0.79 on 194 queries, precision 0.85)
#: while the same precision on 730 queries in another genus passes, so the stratum with fewer queries was excluded by its sample size and not by a lower precision.
MIN_QUERIES = minimum_n.minimum_for("virulence_floor")  # T723: the one minimum-n rule (30); the shipped records keep `min_queries: 30`, which tests/test_virulence_calibration.py keeps equal
#: A coverage or bit score floor is reported as binding if it would raise the Wilson lower bound of the precision at the chosen identity by at least this much
#: while keeping MIN_QUERIES queries called (a smaller change is within what a different sample would do).
MIN_GAIN = 0.03
#: The cluster bootstrap that confirms a choice.
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 688
CLUSTER_IDENTITY = 40.0
CLUSTER_COVERAGE = 60.0
#: A candidate that passes the Wilson bound is confirmed by the bootstrap, and the rule walks down the list until one is; no more than this many are tried.
MAX_CANDIDATES_TRIED = 60
#: The targets the record also reports the choice for (Wilson only).
ALTERNATIVE_TARGETS: tuple[float, ...] = (0.70, 0.75, 0.80, 0.85, 0.90)

#: Measurement 2: the scores' threshold grid is the data's own (every distinct score); the rule below applies the same bar as E3 of measurement 1 (``CLASSIFIER_E3_TARGET`` is E3's).
#: The prevalences the record projects a classifier's precision to (the review's §10.2: about 1 % of a proteome are effectors; a secretome about 10 %).
PROJECTED_PREVALENCES: tuple[float, ...] = (0.01, 0.05, 0.10)
#: The fixed recalls of measurement 2 and 3.
FIXED_RECALLS: tuple[float, ...] = (0.25, 0.50, 0.80)


class CalibrationError(ValueError):
    """A calibration record breaks its layout (a maintainer script wrote it wrongly, or it was edited by hand)."""


# --------------------------------------------------------------------------- the judgement calls (T716): data, not constants

POLICIES_FILE = "annotation_policies.yaml"
#: The keys of ``policies.P19.release_gate.judgement_calls`` and what each is read for (the layout :func:`judgement_calls` checks).
JUDGEMENT_CALLS: tuple[str, ...] = ("targets", "prior_term", "realistic_evaluation", "unknown_host")


@functools.cache
def judgement_calls() -> dict[str, Any]:
    """``policies.P19.release_gate.judgement_calls`` of the shipped policies, checked: the four calls T716 recorded as data (the E2 and E3 targets; the prior term and the tracks it binds
    on; measurement 1b's positive rate and the tracks it decides; the weakest-assumption rule for an undeclared host), each with its ``reason`` and who ``set_by``. Read from the YAML
    directly (this module is imported by every PHI-base run, which needs none of it, so nothing is parsed until a measurement, the script or a test asks)."""
    node = resources.files("funsuite_bgc_np").joinpath("resources").joinpath(POLICIES_FILE)
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    gate = yaml.load(node.read_bytes(), Loader=loader)["policies"]["P19"]["release_gate"]
    calls = gate.get("judgement_calls")
    if not isinstance(calls, dict) or set(calls) != {*JUDGEMENT_CALLS, "decided"}:
        raise CalibrationError(f"policies.P19.release_gate.judgement_calls must hold {', '.join(JUDGEMENT_CALLS)} and `decided`")
    for key in JUDGEMENT_CALLS:
        if not isinstance(calls[key], dict) or not calls[key].get("reason"):
            raise CalibrationError(f"judgement_calls.{key} must state its reason")
    if not calls["decided"].get("by") or not calls["decided"].get("pi_may_overturn"):
        raise CalibrationError("judgement_calls.decided states who decided and that the maintainers may overturn it")
    for level in ("e2", "e3"):
        if not 0.0 < float(calls["targets"][level]) < 1.0:
            raise CalibrationError(f"judgement_calls.targets.{level} is a probability")
    if not 0.0 < float(calls["realistic_evaluation"]["positive_rate"]) < 1.0:
        raise CalibrationError("judgement_calls.realistic_evaluation.positive_rate is a probability")
    if not set(calls["prior_term"]["tracks"]) <= set(TRACKS) or not set(calls["realistic_evaluation"]["decides"]) <= set(TRACKS):
        raise CalibrationError("judgement_calls name host tracks of the calibration (plant, animal)")
    return calls


def target_e2() -> float:
    return float(judgement_calls()["targets"]["e2"])


def target_e3() -> float:
    return float(judgement_calls()["targets"]["e3"])


def realistic_rate() -> float:
    """The positive rate measurement 1b is decided at (``judgement_calls.realistic_evaluation.positive_rate``)."""
    return float(judgement_calls()["realistic_evaluation"]["positive_rate"])


def realistic_decides() -> tuple[str, ...]:
    """The host tracks whose floors measurement 1b chooses where it can evaluate the stratum (measurement 1 chooses the others')."""
    return tuple(judgement_calls()["realistic_evaluation"]["decides"])


def prior_term_tracks() -> tuple[str, ...]:
    """The host tracks on which the gold set's prevalence is a floor on the bar of measurement 1 (a track not listed has the target alone)."""
    return tuple(judgement_calls()["prior_term"]["tracks"])


def __getattr__(name: str) -> Any:
    """``cal.E2_TARGET`` and the other judgement calls as attributes, read from the policies when first asked (PEP 562; code inside this module calls the functions)."""
    values = {
        "E2_TARGET": target_e2,
        "E3_TARGET": target_e3,
        "CLASSIFIER_E3_TARGET": target_e3,
        "REALISTIC_RATE": realistic_rate,
        "PRIOR_TERM_TRACKS": prior_term_tracks,
    }
    if name in values:
        return values[name]()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# --------------------------------------------------------------------------- statistics


def wilson_interval(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """The Wilson score interval of ``k`` successes in ``n`` trials ((0, 1) for no trial)."""
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return (max(0.0, centre - half), min(1.0, centre + half))


def wilson_lower(k: int, n: int, z: float = Z95) -> float:
    return wilson_interval(k, n, z)[0]


def mcc(tp: int, fp: int, fn: int, tn: int) -> float | None:
    """Matthews correlation coefficient (``None``: a margin of the table is empty, so it is undefined)."""
    denominator = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    return None if denominator == 0 else (tp * tn - fp * fn) / denominator


def confusion(scores: Sequence[float], labels: Sequence[bool], threshold: float) -> dict[str, int]:
    """The table of the call ``score >= threshold`` against the labels."""
    s, y = np.asarray(scores, dtype=float), np.asarray(labels, dtype=bool)
    called = s >= threshold - 1e-12
    return {
        "tp": int(np.sum(called & y)),
        "fp": int(np.sum(called & ~y)),
        "fn": int(np.sum(~called & y)),
        "tn": int(np.sum(~called & ~y)),
    }


def operating_point(counts: Mapping[str, int]) -> dict[str, Any]:
    """Precision, recall, specificity, MCC and the Wilson interval of the precision, from a confusion table."""
    tp, fp, fn, tn = counts["tp"], counts["fp"], counts["fn"], counts["tn"]
    called, positives, negatives = tp + fp, tp + fn, fp + tn
    low, high = wilson_interval(tp, called)
    return {
        **{key: int(counts[key]) for key in ("tp", "fp", "fn", "tn")},
        "called": called,
        "precision": None if called == 0 else round(tp / called, 4),
        "precision_wilson95": None if called == 0 else [round(low, 4), round(high, 4)],
        "recall": None if positives == 0 else round(tp / positives, 4),
        "specificity": None if negatives == 0 else round(tn / negatives, 4),
        "false_positive_rate": None if negatives == 0 else round(fp / negatives, 4),
        "mcc": None if (value := mcc(tp, fp, fn, tn)) is None else round(value, 4),
    }


def pr_points(scores: Sequence[float], labels: Sequence[bool]) -> list[dict[str, Any]]:
    """The precision-recall curve over every distinct score, from the highest threshold down: ``threshold``, ``tp``, ``fp``, ``precision``, ``recall``."""
    s, y = np.asarray(scores, dtype=float), np.asarray(labels, dtype=bool)
    positives = int(y.sum())
    if positives == 0:
        return []
    order = np.argsort(-s, kind="stable")
    s, y = s[order], y[order]
    tps, fps = np.cumsum(y), np.cumsum(~y)
    last = np.r_[s[1:] != s[:-1], True]  # the last of each run of equal scores: one point per threshold
    return [
        {
            "threshold": float(s[i]),
            "tp": int(tps[i]),
            "fp": int(fps[i]),
            "precision": float(tps[i] / (tps[i] + fps[i])),
            "recall": float(tps[i] / positives),
        }
        for i in np.flatnonzero(last)
    ]


def average_precision(scores: Sequence[float], labels: Sequence[bool]) -> float | None:
    """PR-AUC as the area of the step-wise precision-recall curve, sum of (R_n - R_{n-1}) * P_n over the thresholds (scikit-learn's ``average_precision_score``;
    a linear interpolation between the points of a PR curve is too optimistic and is not used)."""
    points = pr_points(scores, labels)
    if not points:
        return None
    total, previous = 0.0, 0.0
    for point in points:
        total += (point["recall"] - previous) * point["precision"]
        previous = point["recall"]
    return total


def roc_auc(scores: Sequence[float], labels: Sequence[bool]) -> float | None:
    """The area under the ROC curve, as the Mann-Whitney statistic (the chance that a positive scores above a negative, a tie counting half; scikit-learn's ``roc_auc_score``). ``None``: one of the
    classes is empty. It does not move with the share of positives, which is why measurement 3 reports it beside the PR-AUC, whose baseline is that share (a gold set 77 % positive)."""
    s, y = np.asarray(scores, dtype=float), np.asarray(labels, dtype=bool)
    positives, negatives = s[y], s[~y]
    if positives.size == 0 or negatives.size == 0:
        return None
    greater = (positives[:, None] > negatives[None, :]).sum() + 0.5 * (positives[:, None] == negatives[None, :]).sum()
    return float(greater / (positives.size * negatives.size))


def precision_at_recall(scores: Sequence[float], labels: Sequence[bool], recall: float) -> dict[str, Any] | None:
    """The best precision among the thresholds whose recall is at least ``recall`` (``None``: none reaches it): the usual "precision at fixed recall"."""
    reaching = [p for p in pr_points(scores, labels) if p["recall"] >= recall - 1e-12]
    if not reaching:
        return None
    best = max(reaching, key=lambda p: (p["precision"], p["threshold"]))
    return {"recall_asked": recall, **{key: (round(value, 4) if isinstance(value, float) else value) for key, value in best.items()}}


def ppv_at_prevalence(recall: float | None, specificity: float | None, prevalence: float) -> float | None:
    """Bayes: the precision a classifier of this recall and specificity has where the positive class is ``prevalence`` of the inputs."""
    if recall is None or specificity is None:
        return None
    hit, false_alarm = recall * prevalence, (1 - specificity) * (1 - prevalence)
    return None if hit + false_alarm == 0 else round(hit / (hit + false_alarm), 4)


# --------------------------------------------------------------------------- the PHI-base gold set (measurements 1 to 3)

#: The label of a query protein on one host track: a virulence phenotype of its own (``positive``) or only tested negatives (``negative``).
POSITIVE_LABEL = "positive"
NEGATIVE_LABEL = "negative"
PEZIZOMYCOTINA = "Pezizomycotina"
EFFECTOR_PHENOTYPE = "effector (plant avirulence determinant)"
MAMMAL_CLASS = "Mammalia"


def claim_class(phenotype: Any) -> str | None:
    """The class of a PHI-base phenotype for the calibration: ``strong`` (loss of pathogenicity, effector), ``weak`` (reduced or increased virulence), ``negative``
    (unaffected pathogenicity), ``None`` for a phenotype that is no virulence phenotype (lethal, chemistry target ...). It is :mod:`.phibase`'s own
    classification, not a second one."""
    from . import phibase as pb

    found = pb.classify_phenotype(phenotype)
    if found is None:
        return None
    if found.polarity == pb.NEGATIVE:
        return "negative"
    return "strong" if found.strong else "weak"


def gold_label(interactions: Iterable[Mapping[str, Any]], track: str, *, pathogen_group: str = PEZIZOMYCOTINA) -> dict[str, Any]:
    """The gold label of a query protein on ``track`` from its own PHI-base interactions of that host kingdom and of ``pathogen_group``: ``positive`` when any
    interaction shows a virulence phenotype (also when others are tested negatives: ``mixed``), ``negative`` when every virulence-relevant interaction is a
    tested negative, ``None`` when none is (a lethal phenotype alone). ``strong`` is True when a positive one is a strong phenotype, ``mammal`` when a
    mammalian host is among them."""
    classes: list[str] = []
    mammal = False
    for interaction in interactions:
        if interaction.get("host_kingdom") != track or interaction.get("pathogen_group") != pathogen_group:
            continue
        klass = claim_class(interaction.get("phenotype"))
        if klass is None:
            continue
        classes.append(klass)
        mammal = mammal or interaction.get("host_class") == MAMMAL_CLASS
    positive = [c for c in classes if c != "negative"]
    label = POSITIVE_LABEL if positive else (NEGATIVE_LABEL if classes else None)
    return {"label": label, "strong": "strong" in positive, "mixed": bool(positive) and "negative" in classes, "mammal": mammal, "interactions": len(classes)}


def relation_of_hit(identity: float, same_genus: bool | None, pathogen_group: Any) -> str:
    """The relation that chooses a claim's floors: ``near_identical`` at or above :data:`NEAR_IDENTICAL_MIN` (a copy of the query in another record), else
    ``same_genus`` (the genus verdict is true), ``other_genus`` (another genus of Pezizomycotina; a genus not assessed is read as another genus, as the
    annotator always has) or ``outside_pezizomycotina``."""
    if identity >= NEAR_IDENTICAL_MIN - 1e-9:
        return "near_identical"
    if pathogen_group != PEZIZOMYCOTINA:
        return "outside_pezizomycotina"
    return "same_genus" if same_genus is True else "other_genus"


def relation_of(pathogen_group: str | None, pathogen_genus: Any, query_genera: Iterable[Any]) -> str:
    """The relation of a reference's pathogen to the query's below the near-identical identity (:func:`relation_of_hit` at an identity of 0): ``same_genus`` when the
    genus taxid is one of the query's, ``other_genus`` for another genus of Pezizomycotina or an unknown one, ``outside_pezizomycotina`` otherwise."""
    return relation_of_hit(0.0, pathogen_genus is not None and pathogen_genus in set(query_genera), pathogen_group)


def effector_score(cytoplasmic: float | None, apoplastic: float | None, non_effector: float | None) -> float | None:
    """EffectorP 3.0's continuous effector score from what it prints. It prints a class's probability only from its call threshold (0.5); the score of
    its call is ``max(P(cytoplasmic), P(apoplastic))`` over the classes it printed, and where it printed none it printed ``min(1 - P(cyto), 1 - P(apo))`` as
    the non-effector probability (``functions.get_effector_predictions``), which is ``1 - max(P(cyto), P(apo))``: so the score below the threshold is
    ``1 - P(non-effector)``, to the three decimals EffectorP rounds to. Nothing is computed that EffectorP did not print. Checked against EffectorP's own table printed at
    threshold 0.0 (250 proteins, 176 of them under the call threshold): the largest difference is 0.001, the rounding."""
    printed = [p for p in (cytoplasmic, apoplastic) if p is not None]
    if printed:
        return max(printed)
    return None if non_effector is None else round(1.0 - non_effector, 3)


# --------------------------------------------------------------------------- measurement 1: the PHI-base transfer floors


@dataclass(frozen=True, order=True)
class Floors:
    """One point of the grid: the three floors of a ``phi_hit`` level."""

    identity: float
    coverage: float
    bitscore: float

    def as_dict(self) -> dict[str, float]:
        return {"identity": self.identity, "coverage": self.coverage, "bitscore": self.bitscore}

    def at_least(self, other: Floors) -> bool:
        """True when every floor is at least ``other``'s (this point is as strict as ``other`` on all three)."""
        return self.identity >= other.identity - 1e-9 and self.coverage >= other.coverage - 1e-9 and self.bitscore >= other.bitscore - 1e-9


def grid_floors() -> list[Floors]:
    """Every point of the grid in the order the record lists its counts: identity-major, then coverage, then bit score."""
    return [Floors(i, c, b) for i in IDENTITY_GRID for c in COVERAGE_GRID for b in BITSCORE_GRID]


def floors_from_dict(value: Mapping[str, Any]) -> Floors:
    return Floors(float(value["identity"]), float(value["coverage"]), float(value["bitscore"]))


def bar_for(target: float, prevalence: float) -> float:
    """The lower bound a call's precision must reach: the level's target, and never less than the prevalence of the gold set (a hit that does not beat the prior adds nothing)."""
    return max(target, prevalence)


@dataclass(frozen=True)
class Cell:
    """One point of a stratum's grid: the floors, the queries called and, of them, the ones whose gold label is the stratum's target label."""

    floors: Floors
    n: int
    k: int

    @property
    def lower(self) -> float:
        return wilson_lower(self.k, self.n)


def cells_of(counts_n: Sequence[int], counts_k: Sequence[int]) -> list[Cell]:
    floors = grid_floors()
    if len(counts_n) != len(floors) or len(counts_k) != len(floors):
        raise CalibrationError(f"a stratum's counts must list the {len(floors)} points of the grid")
    return [Cell(f, int(n), int(k)) for f, n, k in zip(floors, counts_n, counts_k, strict=True)]


def identity_axis(cells: Sequence[Cell], near: bool = False) -> list[Cell]:
    """The points the rule searches: the identity grid at the loosest coverage and no bit score floor (the annotator's own search floors). The strata of the
    hold-out search identities below :data:`NEAR_IDENTICAL_MIN`; the near-identical stratum has the one point at it."""
    return [
        c
        for c in cells
        if abs(c.floors.coverage - COVERAGE_GRID[0]) < 1e-9
        and c.floors.bitscore == BITSCORE_GRID[0]
        and ((c.floors.identity >= NEAR_IDENTICAL_MIN - 1e-9) if near else (c.floors.identity < NEAR_IDENTICAL_MIN - 1e-9))
    ]


def tightening(cells: Sequence[Cell], chosen: Floors) -> dict[str, Any]:
    """What a coverage or a bit score floor would add at the chosen identity, reported and never adopted: for each value of the grid above the search's own, the
    queries called, the correctly called ones and the Wilson lower bound, and the largest gain over the chosen point among the values that keep
    :data:`MIN_QUERIES` queries. ``binding`` is True when a floor would raise the lower bound by :data:`MIN_GAIN` or more: the rule searched identity only
    (a search of all three floors picks the point where noise passes the bar), and a binding floor is a finding for the PI, not a constant."""
    by_floors = {c.floors: c for c in cells}
    base = by_floors[chosen]
    coverage_rows = []
    for coverage in COVERAGE_GRID[1:]:
        cell = by_floors.get(Floors(chosen.identity, coverage, chosen.bitscore))
        if cell is not None:
            coverage_rows.append({"coverage": coverage, "n": cell.n, "k": cell.k, "wilson_lower": round(cell.lower, 4)})
    bitscore_rows = []
    for bitscore in BITSCORE_GRID[1:]:
        cell = by_floors.get(Floors(chosen.identity, chosen.coverage, bitscore))
        if cell is not None:
            bitscore_rows.append({"bitscore": bitscore, "n": cell.n, "k": cell.k, "wilson_lower": round(cell.lower, 4)})
    gains = [r["wilson_lower"] - base.lower for r in (*coverage_rows, *bitscore_rows) if r["n"] >= MIN_QUERIES]
    largest = None if not gains else round(max(gains), 4)
    return {
        "at": chosen.as_dict(),
        "wilson_lower": round(base.lower, 4),
        "coverage": coverage_rows,
        "bitscore": bitscore_rows,
        "largest_gain": largest,
        "binding": largest is not None and largest >= MIN_GAIN - 1e-12,
    }


def candidates(
    cells: Sequence[Cell], prevalence: float, target: float, min_queries: int = MIN_QUERIES, not_below: Floors | None = None
) -> list[Cell]:
    """The points that pass the Wilson bar, best first: most queries correctly called, then the higher lower bound, then the fewest binding floors (the lowest bit
    score, then coverage, then identity). ``not_below``: only points at least as strict as it on every floor (E2's floors may not be looser than E3's)."""
    bar = bar_for(target, prevalence)
    eligible = [c for c in cells if c.n >= min_queries and c.lower >= bar - 1e-12 and (not_below is None or c.floors.at_least(not_below))]
    return sorted(eligible, key=lambda c: (-c.k, -round(c.lower, 12), c.floors.bitscore, c.floors.coverage, c.floors.identity))


def choose(
    cells: Sequence[Cell],
    prevalence: float,
    target: float,
    *,
    confirmed: Mapping[Floors, float] | None = None,
    min_queries: int = MIN_QUERIES,
    not_below: Floors | None = None,
) -> Cell | None:
    """The rule over one stratum: the best candidate (:func:`candidates`) whose cluster-bootstrap lower bound (``confirmed``) also reaches the bar; ``None``
    when no point does. ``confirmed=None`` is the Wilson-only reading (the alternatives of the record). A candidate absent from ``confirmed`` is not
    confirmed."""
    bar = bar_for(target, prevalence)
    for cell in candidates(cells, prevalence, target, min_queries, not_below)[:MAX_CANDIDATES_TRIED]:
        if confirmed is None:
            return cell
        lower = confirmed.get(cell.floors)
        if lower is not None and lower >= bar - 1e-12:
            return cell
    return None


def bootstrap_lower(
    called_by_cluster: np.ndarray,
    target_by_cluster: np.ndarray,
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
    quantile: float = 0.025,
) -> float | None:
    """The lower end of the cluster-bootstrap interval of a precision: ``called_by_cluster[c]`` queries of cluster ``c`` were called and ``target_by_cluster[c]``
    of them have the target label; clusters are drawn with replacement. ``None`` when nothing was called."""
    called = np.asarray(called_by_cluster, dtype=float)
    hit = np.asarray(target_by_cluster, dtype=float)
    clusters = len(called)
    if clusters == 0 or called.sum() == 0:
        return None
    rng = np.random.default_rng(seed)
    weights = rng.multinomial(clusters, np.full(clusters, 1.0 / clusters), size=resamples).astype(float)
    n, k = weights @ called, weights @ hit
    with np.errstate(invalid="ignore", divide="ignore"):
        precision = np.where(n > 0, k / np.where(n > 0, n, 1), np.nan)
    precision = precision[~np.isnan(precision)]
    return None if precision.size == 0 else float(np.quantile(precision, quantile))


def cluster_labels(n_items: int, links: Iterable[tuple[int, int]]) -> np.ndarray:
    """The connected components of ``n_items`` items joined by ``links`` (index pairs): a cluster id for each item (union-find)."""
    parent = list(range(n_items))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in links:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    roots = [find(i) for i in range(n_items)]
    _, labels = np.unique(roots, return_inverse=True)
    return labels.astype(int)


@dataclass(frozen=True)
class Stratum:
    """The hits of one (track, phenotype class, relation) stratum as arrays, and the gold labels of the track's queries.

    ``query[i]`` is the index (into ``target``/``cluster``) of the query the i-th hit belongs to, ``identity`` a fraction, ``coverage`` the smaller of the two
    coverages (a fraction), ``bitscore`` DIAMOND's. ``target[q]`` is True when query ``q`` has the stratum's target label (a positive virulence phenotype for a
    ``strong`` or ``weak`` stratum, a tested negative for a ``negative`` one); ``cluster[q]`` its cluster."""

    track: str
    klass: str
    relation: str
    query: np.ndarray
    identity: np.ndarray
    coverage: np.ndarray
    bitscore: np.ndarray
    target: np.ndarray
    cluster: np.ndarray

    @property
    def prevalence(self) -> float:
        return float(self.target.mean()) if self.target.size else 0.0

    def called(self, floors: Floors) -> np.ndarray:
        """The mask of queries with at least one hit of the stratum that reaches every floor."""
        mask = (self.identity >= floors.identity - 1e-9) & (self.coverage >= floors.coverage - 1e-9) & (self.bitscore >= floors.bitscore - 1e-9)
        called = np.zeros(self.target.size, dtype=bool)
        called[self.query[mask]] = True
        return called

    def grid(self) -> tuple[list[int], list[int]]:
        """The counts of the whole grid: the queries called and, of them, the target-labelled ones, at each point of :func:`grid_floors`."""
        n_list, k_list = [], []
        for floors in grid_floors():
            called = self.called(floors)
            n_list.append(int(called.sum()))
            k_list.append(int((called & self.target).sum()))
        return n_list, k_list

    def confirm(self, floors: Floors, resamples: int = BOOTSTRAP_RESAMPLES, seed: int = BOOTSTRAP_SEED) -> float | None:
        """The cluster-bootstrap lower bound of the precision at ``floors``."""
        called = self.called(floors)
        clusters = int(self.cluster.max()) + 1 if self.cluster.size else 0
        n_by = np.bincount(self.cluster[called], minlength=clusters)
        k_by = np.bincount(self.cluster[called & self.target], minlength=clusters)
        return bootstrap_lower(n_by, k_by, resamples=resamples, seed=seed)


def stratum_key(track: str, klass: str, relation: str) -> str:
    return f"{track}/{klass}/{relation}"


@dataclass(frozen=True)
class Choice:
    """The outcome of the rule for one stratum and one level."""

    floors: Floors | None
    n: int
    k: int
    wilson_lower: float | None
    bootstrap_lower: float | None
    bar: float
    reason: str

    def record(self) -> dict[str, Any]:
        return {
            "floors": None if self.floors is None else self.floors.as_dict(),
            "queries_called": self.n,
            "target_labelled": self.k,
            "precision": None if self.n == 0 else round(self.k / self.n, 4),
            "wilson_lower": None if self.wilson_lower is None else round(self.wilson_lower, 4),
            "bootstrap_lower": None if self.bootstrap_lower is None else round(self.bootstrap_lower, 4),
            "bar": round(self.bar, 4),
            "reason": self.reason,
        }


def decide(
    cells: Sequence[Cell],
    prevalence: float,
    target: float,
    confirmed: Mapping[Floors, float],
    *,
    min_queries: int = MIN_QUERIES,
    not_below: Floors | None = None,
) -> Choice:
    """:func:`choose` with the words of the outcome (``reason``: ``measured`` or what stopped it)."""
    bar = bar_for(target, prevalence)
    chosen = choose(cells, prevalence, target, confirmed=confirmed, min_queries=min_queries, not_below=not_below)
    if chosen is not None:
        return Choice(chosen.floors, chosen.n, chosen.k, chosen.lower, confirmed.get(chosen.floors), bar, "measured")
    if not any(c.n >= min_queries for c in cells):
        return Choice(None, 0, 0, None, None, bar, f"insufficient_data: no point of the grid calls {min_queries} queries or more")
    passing = candidates(cells, prevalence, target, min_queries, not_below)
    if not passing:
        best = max((c for c in cells if c.n >= min_queries and (not_below is None or c.floors.at_least(not_below))), key=lambda c: c.lower, default=None)
        top = "" if best is None else f" (the best lower bound is {best.lower:.3f} at {best.floors.as_dict()} on {best.n} queries)"
        return Choice(None, 0, 0, None, None, bar, f"below_bar: no point reaches a lower bound of {bar:.3f}{top}")
    return Choice(None, 0, 0, None, None, bar, "not_confirmed: the cluster bootstrap does not confirm any point that passes the Wilson bound")


def choices_for_stratum(
    cells: Sequence[Cell],
    prevalence: float,
    confirmed: Mapping[Floors, float],
    *,
    e2_allowed: bool,
    near: bool = False,
    e2_target: float | None = None,
    e3_target: float | None = None,
) -> dict[str, Choice]:
    """E3 first, then E2 among the points at least as strict as E3's on every floor (E2's floors may never be looser than E3's, or a hit would be E2 without
    being E3). A tested-negative stratum has no E2 (T679: a tested negative is evidence against and is E3 at most). ``prevalence`` is the one the bar uses (0 on a track the prior
    term does not bind on)."""
    e2_target = target_e2() if e2_target is None else e2_target
    e3_target = target_e3() if e3_target is None else e3_target
    cells = identity_axis(cells, near)
    e3 = decide(cells, prevalence, e3_target, confirmed)
    out = {"e3": e3}
    if not e2_allowed:
        out["e2"] = Choice(None, 0, 0, None, None, bar_for(e2_target, prevalence), "not_applicable: a tested negative is evidence against and is never above E3")
    elif e3.floors is None:
        out["e2"] = Choice(None, 0, 0, None, None, bar_for(e2_target, prevalence), "no_e3: there is no E3 floor to tighten")
    else:
        out["e2"] = decide(cells, prevalence, e2_target, confirmed, not_below=e3.floors)
    return out


def evaluate_stratum(
    stratum: Stratum,
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    e2_target: float | None = None,
    e3_target: float | None = None,
    prior_tracks: Sequence[str] | None = None,
) -> tuple[dict[str, Any], dict[str, Choice]]:
    """The rule over one stratum: its record entry (the whole grid, the candidates the rule tried with their bootstrap bounds, the choice at other targets, what
    tightening a coverage or a bit score floor would add) and its choices (``e3``, ``e2``). The one function the script and the tests share. The targets and the tracks the
    prior term binds on are the judgement calls (data) unless given."""
    e2_target = target_e2() if e2_target is None else e2_target
    e3_target = target_e3() if e3_target is None else e3_target
    prior_tracks = prior_term_tracks() if prior_tracks is None else tuple(prior_tracks)
    near = stratum.relation == "near_identical"
    n_list, k_list = stratum.grid()
    all_cells = cells_of(n_list, k_list)
    axis = identity_axis(all_cells, near)
    # the gold set's prevalence is a floor on the bar only on the tracks the prior term binds on (judgement_calls.prior_term); the entry keeps the true prevalence
    prevalence = stratum.prevalence if stratum.track in prior_tracks else 0.0
    confirmed: dict[Floors, float] = {}
    log: dict[str, list[dict[str, Any]]] = {"e3": [], "e2": []}
    e3_choice: Choice | None = None
    for level, target in (("e3", e3_target), ("e2", e2_target)):
        not_below = e3_choice.floors if (level == "e2" and e3_choice is not None) else None
        skip = level == "e2" and (stratum.klass == "negative" or not_below is None)
        bar = bar_for(target, prevalence)
        if not skip:
            for cell in candidates(axis, prevalence, target, MIN_QUERIES, not_below)[:MAX_CANDIDATES_TRIED]:
                lower = stratum.confirm(cell.floors, resamples)
                log[level].append(
                    {
                        "floors": cell.floors.as_dict(),
                        "n": cell.n,
                        "k": cell.k,
                        "wilson_lower": round(cell.lower, 4),
                        "bootstrap_lower": None if lower is None else round(lower, 4),
                    }
                )
                if lower is not None:
                    confirmed[cell.floors] = round(lower, 4)
                if lower is not None and lower >= bar - 1e-12:
                    break
        if level == "e3":
            e3_choice = decide(axis, prevalence, target, confirmed)
    decisions = choices_for_stratum(all_cells, prevalence, confirmed, e2_allowed=stratum.klass != "negative", near=near, e2_target=e2_target, e3_target=e3_target)
    alternatives: dict[str, Any] = {}
    without_prior: dict[str, Any] = {}
    for target in ALTERNATIVE_TARGETS:  # Wilson only, on the identity axis
        cell = choose(axis, prevalence, target)
        alternatives[f"{target:g}"] = None if cell is None else {**cell.floors.as_dict(), "n": cell.n, "k": cell.k}
        free = choose(axis, 0.0, target)
        without_prior[f"{target:g}"] = None if free is None else {**free.floors.as_dict(), "n": free.n, "k": free.k}
    entry = {
        "track": stratum.track,
        "class": stratum.klass,
        "relation": stratum.relation,
        "target_label": "negative" if stratum.klass == "negative" else "positive",
        "gold_queries": int(stratum.target.size),
        "queries_with_a_hit": int(len(set(stratum.query.tolist()))),
        "prevalence": round(stratum.prevalence, 6),
        "prior_term_binds": stratum.track in prior_tracks,
        "grid": {"n": n_list, "k": k_list},
        "candidates": log,
        "alternatives_wilson_only": alternatives,
        "alternatives_wilson_only_without_the_prevalence_term": without_prior,
        "tightening_at_e3": None if decisions["e3"].floors is None else tightening(all_cells, decisions["e3"].floors),
    }
    return entry, decisions


# --------------------------------------------------------------------------- measurement 1b: the same strata against realistic negatives (T716)

#: Measurement 1b evaluates the two classes that make a positive claim (a tested negative is a label PHI-base alone carries: a protein outside PHI-base is untested, not a tested
#: negative) against the three relations that are not copies (a protein at >= 95 % identity to a PHI-base protein is that gene, and the leakage control removes it from the negatives).
REALISTIC_CLASSES: tuple[str, ...] = ("strong", "weak")
REALISTIC_RELATIONS: tuple[str, ...] = ("same_genus", "other_genus", "outside_pezizomycotina")
NOT_EVALUATED = "not_evaluated"
#: The positive rates the record also reports the choice at (Wilson-style bound only), beside the rate the call is decided at (:func:`realistic_rate`) and the gold set's own prevalence ("gold").
REALISTIC_RATES: tuple[float, ...] = (0.01, 0.05, 0.10, 0.20)
GOLD_RATE = "gold"
REALISTIC_BOOTSTRAP_SEED = 716
#: The identity floors 1b searches: measurement 1's identity axis below the near-identical point.
REALISTIC_IDENTITIES: tuple[float, ...] = tuple(i for i in IDENTITY_GRID if i < NEAR_IDENTICAL_MIN - 1e-9)


def precision_at_rate(tpr: float, fpr: float, rate: float) -> float | None:
    """Bayes: the precision of a call that reaches a share ``tpr`` of the positives and ``fpr`` of the negatives where the positives are ``rate`` of the proteins (``None``: it calls nothing)."""
    hit, false_alarm = rate * tpr, (1 - rate) * fpr
    return None if hit + false_alarm == 0 else hit / (hit + false_alarm)


def precision_lower(tp: int, n_pos: int, fp: int, n_neg: int, rate: float) -> float:
    """A lower bound of the precision at ``rate``: the Wilson lower bound of the share of positives called and the Wilson upper bound of the share of negatives called, put in
    :func:`precision_at_rate`. Each bound is a 97.5 % one-sided bound, so the combination holds at 95 % or more (Bonferroni); it is conservative, never an estimate."""
    tpr_low = wilson_lower(tp, n_pos)
    fpr_high = wilson_interval(fp, n_neg)[1]
    value = precision_at_rate(tpr_low, fpr_high, rate)
    return 0.0 if value is None else value


@dataclass(frozen=True)
class RealisticCell:
    """One identity floor of a stratum against the positives and the realistic negatives, read at one positive rate. It answers the interface :func:`candidates` and :func:`choose`
    use (``floors``, ``n``, ``k``, ``lower``): ``k`` is the positives called, ``n`` the queries called in the set as drawn at the rate (each negative stands for :attr:`weight`
    negatives), ``lower`` :func:`precision_lower`."""

    floors: Floors
    tp: int
    fp: int
    n_pos: int
    n_neg: int
    rate: float

    @property
    def weight(self) -> float:
        """How many negatives of the drawn set one negative of the evaluation stands for, so that the positives are ``rate`` of it (n_pos (1 - rate) / (n_neg rate))."""
        return self.n_pos * (1 - self.rate) / (self.n_neg * self.rate) if self.n_neg and self.rate else 0.0

    @property
    def k(self) -> int:
        return self.tp

    @property
    def n(self) -> float:
        return self.tp + self.weight * self.fp

    @property
    def precision(self) -> float | None:
        return precision_at_rate(self.tp / self.n_pos if self.n_pos else 0.0, self.fp / self.n_neg if self.n_neg else 0.0, self.rate)

    @property
    def lower(self) -> float:
        return precision_lower(self.tp, self.n_pos, self.fp, self.n_neg, self.rate)


def axis_cells(identity: Sequence[float], tp: Sequence[int], fp: Sequence[int], n_pos: int, n_neg: int, rate: float) -> list[RealisticCell]:
    """The cells of a stratum's identity axis (coverage 0.50 and no bit score floor, the search's own) at one rate: the one constructor the evaluation and the record's re-choice share."""
    if not (len(identity) == len(tp) == len(fp)):
        raise CalibrationError("a realistic stratum's axis lists an identity, the positives called and the negatives called for each point")
    return [RealisticCell(Floors(float(i), COVERAGE_GRID[0], BITSCORE_GRID[0]), int(t), int(f), int(n_pos), int(n_neg), float(rate)) for i, t, f in zip(identity, tp, fp, strict=True)]


def bootstrap_lower_realistic(
    pos_called: np.ndarray,
    pos_size: np.ndarray,
    neg_called: np.ndarray,
    neg_size: np.ndarray,
    rate: float,
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = REALISTIC_BOOTSTRAP_SEED,
    quantile: float = 0.025,
) -> float | None:
    """The lower end of the cluster-bootstrap interval of the precision at ``rate``: the positives' clusters and the negatives' clusters are each drawn with replacement (``*_called[c]``
    of the ``*_size[c]`` queries of cluster ``c`` are called), the share of positives and of negatives called is taken in each draw and put in :func:`precision_at_rate`. ``None``
    when a draw never calls anything."""
    pc, ps, nc, ns = (np.asarray(a, dtype=float) for a in (pos_called, pos_size, neg_called, neg_size))
    if ps.size == 0 or ns.size == 0 or ps.sum() == 0 or ns.sum() == 0:
        return None
    rng = np.random.default_rng(seed)
    wp = rng.multinomial(ps.size, np.full(ps.size, 1.0 / ps.size), size=resamples).astype(float)
    wn = rng.multinomial(ns.size, np.full(ns.size, 1.0 / ns.size), size=resamples).astype(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        tpr = (wp @ pc) / np.where(wp @ ps > 0, wp @ ps, np.nan)
        fpr = (wn @ nc) / np.where(wn @ ns > 0, wn @ ns, np.nan)
        hit, false_alarm = rate * tpr, (1 - rate) * fpr
        precision = hit / (hit + false_alarm)
    precision = precision[~np.isnan(precision)]
    return None if precision.size == 0 else float(np.quantile(precision, quantile))


@dataclass(frozen=True)
class RealisticStratum:
    """One (track, class, relation) stratum for measurement 1b: ``positives`` is measurement 1's stratum of the track (its ``target`` is the positive-labelled queries, so the positives
    called at a floor are ``called & target``) and ``negatives`` the hits of the realistic negatives to the same stratum (every negative's ``target`` is True: ``called`` is the negatives
    called). ``cluster`` joins queries that are one observation (>= 40 % identity and 60 % coverage), for the bootstrap."""

    track: str
    klass: str
    relation: str
    positives: Stratum
    negatives: Stratum

    @property
    def n_pos(self) -> int:
        return int(self.positives.target.sum())

    @property
    def n_neg(self) -> int:
        return int(self.negatives.target.size)

    def counts(self, floors: Floors) -> tuple[int, int]:
        """(positives called, negatives called) at ``floors``."""
        return int((self.positives.called(floors) & self.positives.target).sum()), int(self.negatives.called(floors).sum())

    def confirm(self, floors: Floors, rate: float, resamples: int = BOOTSTRAP_RESAMPLES, seed: int = REALISTIC_BOOTSTRAP_SEED) -> float | None:
        pos_mask = self.positives.target
        _, pos_inverse = np.unique(self.positives.cluster[pos_mask], return_inverse=True)
        pos_size = np.bincount(pos_inverse)
        pos_called = np.bincount(pos_inverse, weights=self.positives.called(floors)[pos_mask].astype(float), minlength=pos_size.size)
        _, neg_inverse = np.unique(self.negatives.cluster, return_inverse=True)
        neg_size = np.bincount(neg_inverse)
        neg_called = np.bincount(neg_inverse, weights=self.negatives.called(floors).astype(float), minlength=neg_size.size)
        return bootstrap_lower_realistic(pos_called, pos_size, neg_called, neg_size, rate, resamples=resamples, seed=seed)


@dataclass(frozen=True)
class RealisticChoice:
    """The outcome of the rule for one realistic stratum and one level."""

    floors: Floors | None
    tp: int
    fp: int
    n: float
    precision: float | None
    wilson_lower: float | None
    bootstrap_lower: float | None
    bar: float
    reason: str

    def record(self) -> dict[str, Any]:
        return {
            "floors": None if self.floors is None else self.floors.as_dict(),
            "positives_called": self.tp,
            "negatives_called": self.fp,
            "queries_called_at_the_rate": round(self.n, 2),
            "precision_at_the_rate": None if self.precision is None else round(self.precision, 4),
            "lower_bound": None if self.wilson_lower is None else round(self.wilson_lower, 4),
            "bootstrap_lower": None if self.bootstrap_lower is None else round(self.bootstrap_lower, 4),
            "bar": round(self.bar, 4),
            "reason": self.reason,
        }


def decide_realistic(
    cells: Sequence[RealisticCell],
    rate: float,
    target: float,
    confirmed: Mapping[Floors, float],
    *,
    min_queries: int = MIN_QUERIES,
    not_below: Floors | None = None,
) -> RealisticChoice:
    """:func:`decide` for the cells of measurement 1b: the same rule (the loosest floor whose lower bound reaches ``max(target, rate)`` on at least ``min_queries`` queries, confirmed
    by the cluster bootstrap, E2 not looser than E3), the lower bound being :func:`precision_lower` and the queries called those of the set drawn at the rate."""
    bar = bar_for(target, rate)
    chosen = choose(cells, rate, target, confirmed=confirmed, min_queries=min_queries, not_below=not_below)  # type: ignore[arg-type]
    if chosen is not None:
        return RealisticChoice(chosen.floors, chosen.tp, chosen.fp, chosen.n, chosen.precision, chosen.lower, confirmed.get(chosen.floors), bar, "measured")
    if not any(c.n >= min_queries for c in cells):
        return RealisticChoice(None, 0, 0, 0.0, None, None, None, bar, f"insufficient_data: no floor calls {min_queries} queries or more in the set drawn at the rate")
    if not candidates(cells, rate, target, min_queries, not_below):  # type: ignore[arg-type]
        best = max((c for c in cells if c.n >= min_queries and (not_below is None or c.floors.at_least(not_below))), key=lambda c: c.lower, default=None)
        top = "" if best is None else f" (the best lower bound is {best.lower:.3f} at identity {best.floors.identity:g}, {best.tp} positives and {best.fp} negatives called)"
        return RealisticChoice(None, 0, 0, 0.0, None, None, None, bar, f"below_bar: no floor reaches a lower bound of {bar:.3f}{top}")
    return RealisticChoice(None, 0, 0, 0.0, None, None, None, bar, "not_confirmed: the cluster bootstrap does not confirm any floor that passes the bound")


def rate_label(rate: float | str) -> str:
    return rate if isinstance(rate, str) else f"{rate:g}"


def evaluate_realistic_stratum(
    stratum: RealisticStratum,
    *,
    rate: float | None = None,
    resamples: int = BOOTSTRAP_RESAMPLES,
    e2_target: float | None = None,
    e3_target: float | None = None,
    gold_prevalence: float | None = None,
    tested_negatives: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, RealisticChoice]]:
    """The rule of measurement 1 over one stratum against the realistic negatives at ``rate``: its record entry (the identity axis with the positives and negatives called, the candidates
    the rule tried with their bootstrap bounds, the choice at other rates and targets, and the same hits read against PHI-base's own tested negatives at the same rate) and its
    choices (``e3``, ``e2``). ``gold_prevalence`` is measurement 1's prevalence for the track (the rate "gold" of the alternatives); ``tested_negatives`` is ``{"negatives": N, "called": [..]}``
    with the tested negatives called at each point of :data:`REALISTIC_IDENTITIES`. Nothing is fitted: the floors are the loosest the rule's bar lets through."""
    rate = realistic_rate() if rate is None else rate
    e2_target = target_e2() if e2_target is None else e2_target
    e3_target = target_e3() if e3_target is None else e3_target
    n_pos, n_neg = stratum.n_pos, stratum.n_neg
    counts = [stratum.counts(Floors(i, COVERAGE_GRID[0], BITSCORE_GRID[0])) for i in REALISTIC_IDENTITIES]
    tp_list, fp_list = [c[0] for c in counts], [c[1] for c in counts]
    axis = axis_cells(REALISTIC_IDENTITIES, tp_list, fp_list, n_pos, n_neg, rate)
    confirmed: dict[Floors, float] = {}
    log: dict[str, list[dict[str, Any]]] = {"e3": [], "e2": []}
    e3_choice: RealisticChoice | None = None
    for level, target in (("e3", e3_target), ("e2", e2_target)):
        not_below = e3_choice.floors if (level == "e2" and e3_choice is not None) else None
        bar = bar_for(target, rate)
        if not (level == "e2" and not_below is None):
            for cell in candidates(axis, rate, target, MIN_QUERIES, not_below)[:MAX_CANDIDATES_TRIED]:  # type: ignore[arg-type]
                lower = stratum.confirm(cell.floors, rate, resamples)
                log[level].append(
                    {
                        "floors": cell.floors.as_dict(),
                        "positives_called": cell.tp,
                        "negatives_called": cell.fp,
                        "queries_called_at_the_rate": round(cell.n, 2),
                        "lower_bound": round(cell.lower, 4),
                        "bootstrap_lower": None if lower is None else round(lower, 4),
                    }
                )
                if lower is not None:
                    confirmed[cell.floors] = round(lower, 4)
                if lower is not None and lower >= bar - 1e-12:
                    break
        if level == "e3":
            e3_choice = decide_realistic(axis, rate, target, confirmed)
    assert e3_choice is not None
    if e3_choice.floors is None:
        e2_choice = RealisticChoice(None, 0, 0, 0.0, None, None, None, bar_for(e2_target, rate), "no_e3: there is no E3 floor to tighten")
    else:
        e2_choice = decide_realistic(axis, rate, e2_target, confirmed, not_below=e3_choice.floors)
    decisions = {"e3": e3_choice, "e2": e2_choice}
    rates: dict[str, float] = {rate_label(r): r for r in REALISTIC_RATES}
    if gold_prevalence is not None:
        rates[GOLD_RATE] = float(gold_prevalence)
    alternatives: dict[str, Any] = {}
    for label, r in rates.items():
        at_rate = axis_cells(REALISTIC_IDENTITIES, tp_list, fp_list, n_pos, n_neg, r)
        for target in ALTERNATIVE_TARGETS:  # the bound only: no bootstrap
            cell = choose(at_rate, r, target)  # type: ignore[arg-type]
            alternatives[f"{label}/{target:g}"] = None if cell is None else {"identity": cell.floors.identity, "positives_called": cell.tp, "negatives_called": cell.fp}
    entry: dict[str, Any] = {
        "track": stratum.track,
        "class": stratum.klass,
        "relation": stratum.relation,
        "evaluated": True,
        "positives": n_pos,
        "negatives": n_neg,
        "rate": rate,
        "weight": round(axis[0].weight, 4) if axis else None,
        "axis": {"identity": list(REALISTIC_IDENTITIES), "positives_called": tp_list, "negatives_called": fp_list},
        "candidates": log,
        "alternatives_lower_bound_only": alternatives,
        "rates_of_the_alternatives": {k: round(v, 6) for k, v in rates.items()},
    }
    if tested_negatives is not None:
        called = [int(c) for c in tested_negatives["called"]]
        total = int(tested_negatives["negatives"])

        def read(fp_counts: Sequence[int], n_negatives: int, at: float) -> list[float | None]:
            values = [precision_at_rate(t / n_pos if n_pos else 0.0, c / n_negatives if n_negatives else 0.0, at) for t, c in zip(tp_list, fp_counts, strict=True)]
            return [None if v is None else round(v, 4) for v in values]

        entry["tested_negatives"] = {"negatives": total, "called": called, "precision_at_the_rate": read(called, total, rate)}
        if gold_prevalence is not None:  # the check that the negatives are not what moves the result: at the gold set's own prevalence both give measurement 1's precision
            entry["gold_rate_check"] = {
                "rate": round(float(gold_prevalence), 6),
                "realistic_negatives": read(fp_list, n_neg, float(gold_prevalence)),
                "tested_negatives": read(called, total, float(gold_prevalence)),
            }
    return entry, decisions


def not_evaluated_choice(reason: str) -> dict[str, Any]:
    return {"floors": None, "reason": f"{NOT_EVALUATED}: {reason}"}


def evaluated(choice: Mapping[str, Any]) -> bool:
    """True when a record's choice for a level is the rule's answer on the data (a floor, or the reason none passed), False for a stratum 1b cannot evaluate."""
    return not str(choice.get("reason", "")).startswith(NOT_EVALUATED)


def rechoose_realistic(record: Mapping[str, Any]) -> dict[str, Any]:
    """The floors the rule chooses on measurement 1b's own axis counts, using the bootstrap bounds the record kept for the candidates it tried: the check that the record's ``chosen`` is the
    rule's choice and nothing hand-edited. Only the strata the record evaluated."""
    criterion = record["criterion"]
    rate, e2_target, e3_target, min_queries = float(criterion["rate"]), float(criterion["e2_target"]), float(criterion["e3_target"]), int(criterion["min_queries"])
    table: dict[str, Any] = {}
    for entry in record["strata"]:
        if not entry.get("evaluated"):
            continue
        axis = axis_cells(entry["axis"]["identity"], entry["axis"]["positives_called"], entry["axis"]["negatives_called"], entry["positives"], entry["negatives"], rate)
        tried = {
            level: {floors_from_dict(c["floors"]): float(c["bootstrap_lower"]) for c in entry["candidates"][level] if c["bootstrap_lower"] is not None} for level in ("e2", "e3")
        }
        e3 = decide_realistic(axis, rate, e3_target, tried["e3"], min_queries=min_queries)
        e2 = None if e3.floors is None else decide_realistic(axis, rate, e2_target, tried["e2"], min_queries=min_queries, not_below=e3.floors).floors
        table.setdefault(entry["track"], {}).setdefault(entry["class"], {})[entry["relation"]] = {
            "e2": None if e2 is None else e2.as_dict(),
            "e3": None if e3.floors is None else e3.floors.as_dict(),
        }
    return table


def realistic_floors_table(record: Mapping[str, Any]) -> dict[str, Any]:
    """The floors measurement 1b's record chose, track -> class -> relation -> ``{"e2", "e3"}``, for the strata it evaluated."""
    table: dict[str, Any] = {}
    for track, by_class in record["chosen"].items():
        for klass, by_relation in by_class.items():
            for relation, levels in by_relation.items():
                if evaluated(levels["e3"]):
                    table.setdefault(track, {}).setdefault(klass, {})[relation] = {level: (None if levels[level]["floors"] is None else dict(levels[level]["floors"])) for level in ("e2", "e3")}
    return table


def adopted_floors_table(record1: Mapping[str, Any], record1b: Mapping[str, Any] | None, decides: Iterable[str] | None = None) -> dict[str, Any]:
    """The floors ``TOOL_DEFAULTS["bgc_annotate"]["phibase"]["floors"]`` must equal: measurement 1's table, and for the host tracks measurement 1b decides
    (``judgement_calls.realistic_evaluation.decides``) 1b's floors for the strata it evaluated. Measurement 1b evaluates the strong and weak classes against the three relations
    that are not copies; every other stratum keeps measurement 1's answer."""
    table = floors_table_from_record(record1)
    if record1b is None:
        return table
    decided = set(realistic_decides() if decides is None else decides)
    for track, by_class in realistic_floors_table(record1b).items():
        if track not in decided:
            continue
        for klass, by_relation in by_class.items():
            for relation, levels in by_relation.items():
                table[track][klass][relation] = levels
    return table


def floors_clearing_both(record1: Mapping[str, Any], record1b: Mapping[str, Any]) -> dict[str, Any]:
    """The floors that clear BOTH evaluation sets, for the report and the decision it supports: for each stratum 1b evaluated, a level has a floor only when measurement 1 and 1b both chose
    one (the stricter identity of the two); a stratum 1b cannot evaluate keeps measurement 1's. The table is not what the pipeline reads unless the PI decides it should be."""
    table = floors_table_from_record(record1)
    for track, by_class in realistic_floors_table(record1b).items():
        for klass, by_relation in by_class.items():
            for relation, levels in by_relation.items():
                for level in ("e2", "e3"):
                    first, second = table[track][klass][relation][level], levels[level]
                    table[track][klass][relation][level] = None if first is None or second is None else {key: max(first[key], second[key]) for key in first}
    return table


def reach_share(strata: Mapping[tuple[str, str], Stratum], floors: Mapping[str, Any], level: str, n_items: int) -> int:
    """How many of ``n_items`` proteins reach ``level`` ("e2" or "e3") of ``floors`` (``class -> relation -> {"e2", "e3"}`` of one track) in some stratum: ``strata`` is the hits of
    the proteins by (class, relation), each stratum's ``target`` all True. A level with no floor is reached by no protein."""
    reached = np.zeros(n_items, dtype=bool)
    for (klass, relation), stratum in strata.items():
        if klass == "negative":
            continue  # a tested negative is evidence against, never a positive row
        floor = floors[klass][relation][level]
        if floor is not None:
            reached |= stratum.called(floors_from_dict(floor))
    return int(reached.sum())


# --------------------------------------------------------------------------- measurement 2: a classifier's level


@dataclass(frozen=True)
class ClassifierChoice:
    """The level a classifier's measurement supports and the score it holds from."""

    level: str
    min_score: float | None
    reason: str
    called: int
    tp: int
    wilson_lower: float | None
    bar: float

    def record(self) -> dict[str, Any]:
        return {
            "level": self.level,
            "min_score": self.min_score,
            "reason": self.reason,
            "called": self.called,
            "true_positives": self.tp,
            "precision": None if self.called == 0 else round(self.tp / self.called, 4),
            "wilson_lower": None if self.wilson_lower is None else round(self.wilson_lower, 4),
            "bar": round(self.bar, 4),
        }


def choose_classifier(
    scores: Sequence[float],
    labels: Sequence[bool],
    cap: str,
    *,
    target: float | None = None,
    min_queries: int = MIN_QUERIES,
    raised: str = "E3",
) -> ClassifierChoice:
    """The rule that maps a classifier's measurement to a level (decision 79, T677 D3 = B).

    The classifier starts at its ``cap``. It rises to ``raised`` (E3, the level of a family from a sequence model, below which nothing may make a gene
    ``supported``: a classifier never does, P19) from ``min_score`` on when, on the held-out evaluation set, there is a score threshold at which at least
    ``min_queries`` proteins are called and the lower end of the Wilson 95 % interval of the precision reaches the bar of :func:`bar_for` (``target``,
    and not less than the prevalence of the evaluation set). Of the thresholds that pass, the one that calls the most true positives (then the highest
    score) is chosen. When none passes, the cap stands, and that is a measurement too: the record says the level is the cap *because* it was measured.
    """
    target = target_e3() if target is None else target
    y = np.asarray(labels, dtype=bool)
    prevalence = float(y.mean()) if y.size else 0.0
    bar = bar_for(target, prevalence)
    passing = []
    for point in pr_points(scores, labels):
        called = point["tp"] + point["fp"]
        if called >= min_queries and wilson_lower(point["tp"], called) >= bar - 1e-12:
            passing.append(point)
    if not passing:
        best = max((p for p in pr_points(scores, labels) if p["tp"] + p["fp"] >= min_queries), key=lambda p: wilson_lower(p["tp"], p["tp"] + p["fp"]), default=None)
        words = (
            "no threshold calls enough proteins"
            if best is None
            else f"the best lower bound of the precision is {wilson_lower(best['tp'], best['tp'] + best['fp']):.3f} at score {best['threshold']:.3f} on {best['tp'] + best['fp']} proteins"
        )
        return ClassifierChoice(cap, None, f"cap_stands: no threshold reaches a lower bound of {bar:.3f} ({words})", 0, 0, None, bar)
    best = max(passing, key=lambda p: (p["tp"], p["threshold"]))
    called = best["tp"] + best["fp"]
    return ClassifierChoice(raised, round(best["threshold"], 6), "raised", called, best["tp"], wilson_lower(best["tp"], called), bar)


# --------------------------------------------------------------------------- measurements 3 to 5: the harness


def gold_counts(labels: Sequence[bool | None]) -> dict[str, int]:
    """Positives, negatives and the proteins with no label (``None``) of a gold set."""
    return {"positives": sum(1 for v in labels if v is True), "negatives": sum(1 for v in labels if v is False), "unlabelled": sum(1 for v in labels if v is None)}


def evaluate_scores(scores: Mapping[str, float], gold: Mapping[str, bool], *, threshold: float | None = None) -> dict[str, Any]:
    """The evaluation of a score table against a gold set (accession -> True for a positive, False for a tested negative), over the accessions both
    have: counts, PR-AUC, MCC at the tool's own ``threshold`` (None: none given, so only the curve), precision at the fixed recalls, and the precision
    projected to the prevalences of :data:`PROJECTED_PREVALENCES`. A protein with a gold label and no score is counted as ``unscored`` and left out."""
    shared = sorted(set(scores) & set(gold))
    s = [float(scores[a]) for a in shared]
    y = [bool(gold[a]) for a in shared]
    out: dict[str, Any] = {
        "proteins": len(shared),
        "positives": sum(y),
        "negatives": len(y) - sum(y),
        "unscored": len(set(gold) - set(scores)),
        "prevalence": None if not y else round(sum(y) / len(y), 4),
        "pr_auc_average_precision": None if not y or not any(y) else round(float(average_precision(s, y) or 0.0), 4),
        "pr_auc_baseline": None if not y else round(sum(y) / len(y), 4),
        "precision_at_recall": {f"{r:g}": precision_at_recall(s, y, r) for r in FIXED_RECALLS},
    }
    if threshold is not None and y:
        point = operating_point(confusion(s, y, threshold))
        out["at_tool_threshold"] = {"threshold": threshold, **point}
        out["projected_precision"] = {f"{p:g}": ppv_at_prevalence(point["recall"], point["specificity"], p) for p in PROJECTED_PREVALENCES}
    return out


def secretome_penalty(rows: Iterable[Mapping[str, Any]], *, passing_classes: Sequence[str]) -> dict[str, Any]:
    """Measurement 4: of the PHI-base reference proteins a genome holds (rows: ``gene``, ``secretion_class``, ``reference_phenotype``), how many fail FunSuite's
    secretome gate (a secretion class that is not one the gate raises for, ``passing_classes``), counting a gene whose class is null (SignalP did not run) as
    not assessed and never as failing. The literature value is 8-16 % (Jones et al. 2021); this records FunSuite's own."""
    total = failing = unassessed = 0
    by_class: dict[str, int] = {}
    for row in rows:
        total += 1
        klass = row.get("secretion_class")
        if not klass:
            unassessed += 1
            continue
        by_class[klass] = by_class.get(klass, 0) + 1
        if klass not in passing_classes:
            failing += 1
    assessed = total - unassessed
    low, high = wilson_interval(failing, assessed)
    return {
        "reference_proteins": total,
        "assessed": assessed,
        "not_assessed": unassessed,
        "fail_the_gate": failing,
        "fraction_failing": None if assessed == 0 else round(failing / assessed, 4),
        "fraction_failing_wilson95": [round(low, 4), round(high, 4)],
        "by_secretion_class": dict(sorted(by_class.items())),
        "passing_classes": list(passing_classes),
        "literature_value": "0.08-0.16 (Jones et al. 2021, doi:10.1038/s41598-021-99363-0)",
    }


#: The claim code PHI-base's ``effector (plant avirulence determinant)`` interactions carry in a ``phi_hit`` row (``phibase.claim_code``, qualifier ``phenotype_class``): a protein with a
#: positive claim of this code is **effector-labelled**, the stratum of measurement 4 that the literature value (8 to 16 %, Jones et al. 2021) is about.
EFFECTOR_CLAIM = "effector"
#: The strata of measurement 4: every PHI-base reference protein of the genome, the effector-labelled ones, and the others (a kinase or a transporter whose deletion reduced virulence is a
#: reference protein and no effector: it is not expected to be secreted, and counting it as failing the gate is not what the literature value measures).
STRATUM_ALL, STRATUM_EFFECTOR, STRATUM_OTHER = "all", "effector_labelled", "other"
STRATA: tuple[str, ...] = (STRATUM_ALL, STRATUM_EFFECTOR, STRATUM_OTHER)


def secretome_by_stratum(rows: Iterable[Mapping[str, Any]], *, passing_classes: Sequence[str]) -> dict[str, Any]:
    """Measurement 4 by stratum (:data:`STRATA`): for each, the counts of :func:`secretome_penalty` and the rate as a cell of the minimum-n rule (30 assessed proteins, one number for every
    stage: :mod:`~funsuite_bgc_np.minimum_n`), so that a stratum with fewer prints ``not assessed at this depth`` and never a rate or an interval. ``rows`` are those of
    :func:`secretome_penalty` with ``effector`` (true for an effector-labelled protein). The pooled result of several genomes is this function on every genome's rows together."""
    rows = list(rows)
    out: dict[str, Any] = {}
    for stratum in STRATA:
        chosen = rows if stratum == STRATUM_ALL else [row for row in rows if bool(row.get("effector")) == (stratum == STRATUM_EFFECTOR)]
        penalty = secretome_penalty(chosen, passing_classes=passing_classes)
        counts = {key: penalty[key] for key in ("reference_proteins", "assessed", "not_assessed", "fail_the_gate", "by_secretion_class")}
        rate = minimum_n.cell(
            penalty["assessed"],
            MIN_QUERIES,
            lambda penalty=penalty: {"fraction_failing": penalty["fraction_failing"], "wilson95": penalty["fraction_failing_wilson95"]},
            what="PHI-base reference protein(s) with a secretion class",
        )
        out[stratum] = {**counts, "rate": rate}
    return out


# --------------------------------------------------------------------------- measurement 4's effector population

#: The pathogen groups of the installed PHI-base (``phibase_db.PATHOGEN_GROUP_TAXA``) that are fungi.
FUNGAL_GROUPS: tuple[str, ...] = (PEZIZOMYCOTINA, "other Fungi")
#: What a PHI-base protein with a positive effector claim is, by the pathogens of its effector claims: ``pezizomycotina`` (every claim by a fungus, one at least by a Pezizomycotina),
#: ``other_fungi`` (every claim by a fungus, none by a Pezizomycotina) and ``mixed`` (the claims name pathogens of a fungal group and of another, or of two others: PHI-base then
#: holds a protein under the name of an effector of another kingdom, and which kingdom the sequence is from cannot be read from the claims). A protein whose claims all name one
#: other group is that group, as PHI-base writes it in lower case with underscores (``bacteria``, ``oomycota``, ``other_eukaryota``, ``other``, ``not_assessed``).
KIND_PEZIZOMYCOTINA, KIND_OTHER_FUNGI, KIND_MIXED = "pezizomycotina", "other_fungi", "mixed"
FUNGAL_KINDS: tuple[str, ...] = (KIND_PEZIZOMYCOTINA, KIND_OTHER_FUNGI)
#: The scopes of the effector population: every fungal protein, and the Pezizomycotina among them (the clade of measurements 1 and 2, whose gold sets are of it). **The primary scope is
#: every fungal protein** (:data:`SCOPE_FUNGI`, with :data:`PRIMARY_VIEW`): a genome run takes any fungus and is restricted to no clade, so the headline is the whole fungal set, and the
#: Pezizomycotina scope is the reading beside it, and the one to compare with measurements 1 and 2.
SCOPE_FUNGI, SCOPE_PEZIZOMYCOTINA = "fungi", "pezizomycotina"
POPULATION_SCOPES: tuple[str, ...] = (SCOPE_FUNGI, SCOPE_PEZIZOMYCOTINA)
#: The two ways a scope is counted: every distinct sequence is one item, or every cluster of homologous sequences is (the clusters the rest of the calibration treats as one observation:
#: :data:`CLUSTER_IDENTITY` and :data:`CLUSTER_COVERAGE`). The clusters are the primary, because the members of one cluster (alleles, orthologues of one effector tested in several
#: pathogens, a family of one species) are not independent items: counting each as one narrows the interval of a rate that fewer independent items support.
VIEW_SEQUENCES, VIEW_CLUSTERS = "distinct_sequences", "clusters"
POPULATION_VIEWS: tuple[str, ...] = (VIEW_SEQUENCES, VIEW_CLUSTERS)
PRIMARY_VIEW = VIEW_CLUSTERS
#: The identity (%) and the smaller of the two coverages that join two sequences into one cluster of the near-identical view (the alleles and copies; the same point as
#: ``NEAR_IDENTICAL_MIN`` and the overlap class of measurement 2), which the record keeps as a count beside the clusters of the primary view.
NEAR_CLUSTER_IDENTITY = 95.0
NEAR_CLUSTER_COVERAGE = 0.90


def effector_kind(interactions: Iterable[Mapping[str, Any]]) -> tuple[str, list[str]] | None:
    """The kind of a PHI-base protein (:data:`KIND_PEZIZOMYCOTINA` and the others above) and the pathogen groups of its effector claims, ``None`` for a protein with no positive claim of
    PHI-base's ``effector (plant avirulence determinant)`` phenotype. The claim is :mod:`.phibase`'s own classification (:data:`EFFECTOR_CLAIM`), not a second one."""
    from . import phibase as pb

    claims = [item for item in interactions if pb.claim_code(item.get("phenotype")) == EFFECTOR_CLAIM]
    if not claims:
        return None
    groups = sorted({str(item.get("pathogen_group") or "not_assessed") for item in claims})
    if set(groups) <= set(FUNGAL_GROUPS):
        return (KIND_PEZIZOMYCOTINA if PEZIZOMYCOTINA in groups else KIND_OTHER_FUNGI), groups
    if len(groups) == 1:
        return groups[0].casefold().replace(" ", "_"), groups
    return KIND_MIXED, groups


def _population_rate(assessed: int, failing: float, what: str) -> dict[str, Any]:
    """The minimum-n cell of a share of ``failing`` of ``assessed`` items (``failing`` may be fractional: a cluster whose members differ counts the share of its members that fail)."""
    return minimum_n.cell(
        assessed,
        MIN_QUERIES,
        lambda: {"fraction_failing": round(failing / assessed, 4), "wilson95": [round(value, 4) for value in wilson_interval(failing, assessed)]},
        what=what,
    )


def secretome_effector_population(rows: Iterable[Mapping[str, Any]], *, passing_classes: Sequence[str]) -> dict[str, Any]:
    """Measurement 4 on PHI-base's own fungal effector proteins (a protein set carried through the pipeline's secretion gate, never a genome): for each scope of :data:`POPULATION_SCOPES`, the share
    that fails the gate counted in each way of :data:`POPULATION_VIEWS`, each a cell of the minimum-n rule (30 assessed items, one number for every stage).

    ``rows`` are one per distinct sequence: ``gene``, ``secretion_class`` (``None``: not assessed, never failing), ``pezizomycotina`` (true for a protein with a Pezizomycotina claim) and
    ``cluster`` (any hashable: the cluster of the primary view). A cluster is one item; it fails by the share of its assessed members that fail, so that a cluster all of whose members
    fail counts one and a cluster of two members that differ counts one half (``mixed_clusters`` says how many differ; the Wilson interval is then of a share-weighted count and exact when none differs); a cluster with no assessed member is not assessed."""
    rows = list(rows)
    scopes: dict[str, Any] = {}
    for scope in POPULATION_SCOPES:
        chosen = rows if scope == SCOPE_FUNGI else [row for row in rows if row.get("pezizomycotina")]
        penalty = secretome_penalty(chosen, passing_classes=passing_classes)
        by_cluster: dict[Any, list[bool]] = {}
        for row in chosen:
            verdicts = by_cluster.setdefault(row.get("cluster", row.get("gene")), [])
            if row.get("secretion_class"):
                verdicts.append(row["secretion_class"] not in passing_classes)
        assessed_clusters = [verdicts for verdicts in by_cluster.values() if verdicts]
        failing_clusters = sum(sum(verdicts) / len(verdicts) for verdicts in assessed_clusters)
        scopes[scope] = {
            "proteins": penalty["reference_proteins"],
            VIEW_SEQUENCES: {
                **{key: penalty[key] for key in ("assessed", "not_assessed", "fail_the_gate", "by_secretion_class")},
                "rate": _population_rate(penalty["assessed"], penalty["fail_the_gate"], "distinct fungal effector sequence(s) with a secretion class"),
            },
            VIEW_CLUSTERS: {
                "clusters": len(by_cluster),
                "assessed": len(assessed_clusters),
                "not_assessed": len(by_cluster) - len(assessed_clusters),
                "fail_the_gate": round(failing_clusters, 4),
                "mixed_clusters": sum(1 for verdicts in assessed_clusters if 0 < sum(verdicts) < len(verdicts)),
                "rate": _population_rate(len(assessed_clusters), failing_clusters, "cluster(s) of fungal effector sequences with a secretion class"),
            },
        }
    return {
        "primary": {"scope": SCOPE_FUNGI, "view": PRIMARY_VIEW},
        "scopes": scopes,
        "passing_classes": list(passing_classes),
        "literature_value": "0.08-0.16 (Jones et al. 2021, doi:10.1038/s41598-021-99363-0), of confirmed effectors, by signal-peptide prediction alone",
    }


def pool_candidates(results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The pooled load of several genomes, each the result of :func:`candidates_per_megabase`: the genes, the candidates and the megabases added, so that the rate of the pool is the
    length-weighted one (a count over the genomes' total megabases), never an average of rates."""
    if not results:
        raise CalibrationError("no genome to pool")
    megabases = sum(float(result["genome_megabases"]) for result in results)
    by_association: dict[str, int] = {}
    by_level: dict[str, int] = {}
    for result in results:
        for key, count in result["by_association"].items():
            by_association[key] = by_association.get(key, 0) + int(count)
        for key, count in result["by_association_and_level"].items():
            by_level[key] = by_level.get(key, 0) + int(count)
    genes = sum(int(result["genes"]) for result in results)
    flagged = by_association.get("supported", 0) + by_association.get("candidate", 0)
    return {
        "genomes": len(results),
        "genes": genes,
        "genome_megabases": round(megabases, 4),
        "by_association": dict(sorted(by_association.items())),
        "by_association_and_level": dict(sorted(by_level.items())),
        "candidates": flagged,
        "candidates_per_megabase": round(flagged / megabases, 3),
        "supported_per_megabase": round(by_association.get("supported", 0) / megabases, 3),
        "genes_per_megabase": round(genes / megabases, 2),
    }


def candidates_per_megabase(genes: Iterable[Mapping[str, Any]], genome_length_bp: int) -> dict[str, Any]:
    """Measurement 5: the genes whose virulence block holds an association (rows: ``virulence_association``, ``virulence_level``, ``tested_negative`` ...) per megabase
    of the genome, by association and level. ``supported`` and ``candidate`` are the load; a ``tested_negative`` and a ``none`` are counted apart."""
    if genome_length_bp <= 0:
        raise CalibrationError("the genome length must be positive")
    megabases = genome_length_bp / 1_000_000
    by_association: dict[str, int] = {}
    by_level: dict[str, int] = {}
    total = 0
    for gene in genes:
        total += 1
        association = gene.get("virulence_association") or "not_assessed"
        by_association[association] = by_association.get(association, 0) + 1
        if association in ("supported", "candidate"):
            level = gene.get("virulence_level") or "unrecorded"
            by_level[f"{association}/{level}"] = by_level.get(f"{association}/{level}", 0) + 1
    flagged = by_association.get("supported", 0) + by_association.get("candidate", 0)
    return {
        "genes": total,
        "genome_megabases": round(megabases, 4),
        "by_association": dict(sorted(by_association.items())),
        "by_association_and_level": dict(sorted(by_level.items())),
        "candidates": flagged,
        "candidates_per_megabase": round(flagged / megabases, 3),
        "supported_per_megabase": round(by_association.get("supported", 0) / megabases, 3),
        "genes_per_megabase": round(total / megabases, 2),
    }


# --------------------------------------------------------------------------- the records


def record_bytes(measurement: str) -> bytes | None:
    """The package's record of ``measurement`` as written, or ``None`` when it has not been run."""
    node = resources.files("funsuite_bgc_np").joinpath("resources")
    for part in (*RECORD_DIR, RECORD_FILES[measurement]):
        node = node.joinpath(part)
    return node.read_bytes() if node.is_file() else None


def parse_record(raw: bytes | str, measurement: str) -> dict[str, Any]:
    """A record as written. Raises :class:`CalibrationError` when its layout is wrong."""
    data = raw if isinstance(raw, bytes) else raw.encode("utf-8")
    try:
        record = json.loads(data.decode("utf-8"))
    except ValueError as exc:
        raise CalibrationError(f"the record of measurement {measurement} is not JSON: {exc}") from exc
    if not isinstance(record, dict) or record.get("format") != RECORD_FORMAT:
        raise CalibrationError(f"the record of measurement {measurement} is not format {RECORD_FORMAT}")
    if record.get("method") != METHOD or str(record.get("measurement")) != measurement:
        raise CalibrationError(f"the record of measurement {measurement} says method {record.get('method')!r}, measurement {record.get('measurement')!r}")
    for key in ("measured_on", "script", "criterion", "source"):
        if not record.get(key):
            raise CalibrationError(f"the record of measurement {measurement} has no {key}")
    return record


def load_record(measurement: str) -> dict[str, Any] | None:
    data = record_bytes(measurement)
    return None if data is None else parse_record(data, measurement)


def record_sha256(measurement: str) -> str | None:
    data = record_bytes(measurement)
    return None if data is None else hashlib.sha256(data).hexdigest()


def recorded_measurements() -> dict[str, dict[str, Any]]:
    """The measurements that have a valid record in the package, with the entry ``policies.P19.release_gate.measurements`` would carry for each (date, source, sha256)."""
    found = {}
    for measurement in MEASUREMENTS:
        data = record_bytes(measurement)
        if data is None:
            continue
        record = parse_record(data, measurement)
        found[measurement] = {
            "date": record["measured_on"],
            "source": f"resources/virulence/{RECORD_FILES[measurement]}",
            "record_sha256": hashlib.sha256(data).hexdigest(),
        }
    return found


def floors_table_from_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """The nested floors ``TOOL_DEFAULTS["bgc_annotate"]["phibase"]["floors"]`` must equal, from measurement 1's record: track -> class -> relation ->
    ``{"e2": {...}|None, "e3": {...}|None}``."""
    table: dict[str, Any] = {}
    for track in TRACKS:
        for klass in CLASSES:
            for relation in RELATIONS:
                entry = (record["chosen"].get(track) or {}).get(klass, {}).get(relation)
                if entry is None:
                    raise CalibrationError(f"measurement 1 chose nothing for {stratum_key(track, klass, relation)}")
                table.setdefault(track, {}).setdefault(klass, {})[relation] = {
                    level: (None if entry[level]["floors"] is None else dict(entry[level]["floors"])) for level in ("e2", "e3")
                }
    return table


def rechoose_phibase(record: Mapping[str, Any]) -> dict[str, Any]:
    """The floors the rule chooses on measurement 1's own grid, using the bootstrap bounds the record kept for the candidates it tried: the check that the
    record's ``chosen`` is the rule's choice and nothing hand-edited."""
    e2_target = float(record["criterion"]["e2_target"])
    e3_target = float(record["criterion"]["e3_target"])
    min_queries = int(record["criterion"]["min_queries"])
    prior_tracks = record["criterion"].get("prior_term_tracks", list(TRACKS))  # a record written before T716 binds the prior on both tracks
    table: dict[str, Any] = {}
    for stratum in record["strata"]:
        track, klass, relation = stratum["track"], stratum["class"], stratum["relation"]
        cells = identity_axis(cells_of(stratum["grid"]["n"], stratum["grid"]["k"]), relation == "near_identical")
        prevalence = float(stratum["prevalence"]) if track in prior_tracks else 0.0
        tried = {
            level: {floors_from_dict(c["floors"]): float(c["bootstrap_lower"]) for c in stratum["candidates"][level] if c["bootstrap_lower"] is not None}
            for level in ("e2", "e3")
        }
        e3 = decide(cells, prevalence, e3_target, tried["e3"], min_queries=min_queries)
        if klass == "negative":
            e2 = None
        elif e3.floors is None:
            e2 = None
        else:
            e2 = decide(cells, prevalence, e2_target, tried["e2"], min_queries=min_queries, not_below=e3.floors).floors
        table.setdefault(track, {}).setdefault(klass, {})[relation] = {
            "e2": None if e2 is None else e2.as_dict(),
            "e3": None if e3.floors is None else e3.floors.as_dict(),
        }
    return table


def gate_problems(
    measurements: Mapping[str, Mapping[str, Any]],
    classifier_calibration: Mapping[str, Mapping[str, Any]],
    classifier_requires: Mapping[str, Sequence[str]],
    supported_requires: Mapping[str, Sequence[str]],
    *,
    records: Mapping[str, Mapping[str, Any]] | None = None,
) -> list[str]:
    """What breaks T688's release gate (empty: nothing). ``records`` are the entries of :func:`recorded_measurements` (the package's, by default).

    * a measurement listed as recorded has a valid record in the package whose date, source and sha256 are the ones the entry names;
    * a classifier constant exists only when every measurement ``classifier_requires`` names for it is recorded (a constant at its cap that a measurement
      confirmed counts: it needs its record all the same);
    * a host track whose ``supported_requires`` are all recorded can have a gene set ``supported``; one whose are not cannot, and the test of the gate
      therefore asks the rule (``virulence_axis``) for it: nothing here lets a requirement be missing.
    """
    found = recorded_measurements() if records is None else dict(records)
    problems: list[str] = []
    for measurement, entry in measurements.items():
        record = found.get(str(measurement))
        if record is None:
            problems.append(f"measurement {measurement} is listed as recorded and has no valid record in resources/virulence/")
            continue
        for key in ("date", "source", "record_sha256"):
            if entry.get(key) != record[key]:
                problems.append(f"measurement {measurement}: the policies say {key} {entry.get(key)!r}, the record's is {record[key]!r}")
    for feature_type, by_track in classifier_calibration.items():
        for track, constant in by_track.items():
            if constant is None:
                continue
            missing = [m for m in classifier_requires.get(feature_type, ()) if str(m) not in measurements]
            if missing:
                problems.append(f"classifier_calibration.{feature_type}.{track} is set while measurement(s) {', '.join(missing)} are not recorded")
    for host, needs in supported_requires.items():
        unknown = [m for m in needs if m not in MEASUREMENTS]
        if unknown:
            problems.append(f"supported_requires.{host} names measurement(s) {', '.join(unknown)} that the calibration does not define")
    return problems
