"""T688 (board decision 79; the T282 pattern): the calibration of the virulence submodule, its records and the release gate.

``tests/benchmark/virulence_calibration.py`` (a maintainer script) measures; ``bgc_annotate/virulence_calibration.py`` holds the statistics, the rules and the layout of the records;
``resources/virulence/*.json`` are the records. What is tested here, with SYNTHETIC data only (the searches of the maintainer's run are not repeated):

* the statistics (Wilson, MCC, PR-AUC, precision at fixed recall, the cluster bootstrap) against known values and scikit-learn;
* the rule that chooses the floors of measurement 1 and the level of a classifier (measurement 2), on strata built to show each case (a floor that is the loosest that passes, a stratum
  too small, a prior that is not beaten, a candidate the bootstrap does not confirm, an E2 that may not be looser than E3, a tested negative that has no E2, the near-identical stratum);
* the records as records: their layout, that the rule reproduces their choice from their own grid, that ``TOOL_DEFAULTS`` holds exactly the floors measurement 1 chose and that P19 holds the
  measurements and the classifier constants measurements 2 and 3 chose (the cap, both times: the measurements confirmed it);
* **the release gate (item 7 of the card)**: ``association: supported`` can be set under a host context only when the measurements that context needs have a record in the package, a
  classifier constant exists only while the measurements it needs are recorded, and a policies file that lists a measurement with no record, or a constant with no measurement, fails here;
* **measurement 1b (T716)**: the same strata against realistic negatives at a stated positive rate (the statistics, the rule, the adoption of its floors by the tracks the policies list, the record and
  what it found), and **the four judgement calls as data** (``policies.P19.release_gate.judgement_calls``: the targets, the prior term, the realistic rate, the undeclared host), which the records,
  the constants and the policies must agree on;
* **measurement 3 (FunVFPred on *A. fumigatus*)**: the record's choice is the rule applied to the record's own proteins, the training overlap is declared for every protein, the cap stands even
  without the prior term, and the call the table is evaluated at is the forest's own;
* the harness of measurements 4 and 5 (the secretome penalty and the candidates per megabase) and the helpers of measurement 3 on small tables.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import virulence_calibration as cal
from funsuite_bgc_np.bgc_annotate.funvfpred import STARTING_CAP
from funsuite_bgc_np.bgc_annotate.phibase import PhibaseRules
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_virulence_axis as vtest  # noqa: E402
from test_annotation_reconcile import resources_with  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tests" / "benchmark" / "virulence_calibration.py"
REPORT = REPO / "docs" / "benchmarks" / "virulence_calibration.md"


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("virulence_calibration_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# --------------------------------------------------------------------------- statistics


class TestStatistics:
    def test_wilson_interval_known_values(self):
        low, high = cal.wilson_interval(8, 10)
        assert low == pytest.approx(0.4902, abs=2e-3) and high == pytest.approx(0.9433, abs=2e-3)
        assert cal.wilson_interval(0, 0) == (0.0, 1.0)
        assert cal.wilson_interval(10, 10)[1] == pytest.approx(1.0) and cal.wilson_interval(0, 10)[0] == pytest.approx(0.0, abs=1e-12)
        assert cal.wilson_lower(90, 100) > cal.wilson_lower(9, 10)  # the same rate, more evidence

    def test_mcc_and_its_undefined_case(self):
        assert cal.mcc(40, 10, 10, 40) == pytest.approx(0.6)
        assert cal.mcc(0, 0, 5, 5) is None  # nothing called: undefined, not zero

    def test_the_confusion_table_and_the_operating_point(self):
        scores, labels = [0.9, 0.8, 0.6, 0.4, 0.3, 0.1], [True, True, False, True, False, False]
        assert cal.confusion(scores, labels, 0.5) == {"tp": 2, "fp": 1, "fn": 1, "tn": 2}
        point = cal.operating_point(cal.confusion(scores, labels, 0.5))
        assert (point["precision"], point["recall"], point["specificity"], point["called"]) == (0.6667, 0.6667, 0.6667, 3)
        assert point["mcc"] == pytest.approx(0.3333, abs=1e-3) and point["false_positive_rate"] == pytest.approx(0.3333, abs=1e-3)

    def test_the_pr_curve_has_one_point_per_threshold_and_handles_ties(self):
        points = cal.pr_points([0.9, 0.9, 0.5], [True, False, True])
        assert [(p["threshold"], p["tp"], p["fp"]) for p in points] == [(0.9, 1, 1), (0.5, 2, 1)]
        assert cal.pr_points([0.1, 0.2], [False, False]) == []

    def test_average_precision_is_scikit_learns(self):
        from sklearn.metrics import average_precision_score

        rng = np.random.default_rng(7)
        for _ in range(5):
            labels = rng.random(200) < 0.15
            scores = np.round(rng.random(200) * 0.5 + labels * 0.3, 2)  # ties on purpose
            assert cal.average_precision(scores, labels) == pytest.approx(average_precision_score(labels, scores), abs=1e-9)
        assert cal.average_precision([0.1], [False]) is None

    def test_roc_auc_is_scikit_learns_with_ties_counting_half(self):
        from sklearn.metrics import roc_auc_score

        rng = np.random.default_rng(11)
        for _ in range(5):
            labels = rng.random(150) < 0.7
            scores = np.round(rng.random(150) * 0.5 + labels * 0.1, 2)  # ties on purpose, a positive-majority set like measurement 3's
            assert cal.roc_auc(scores, labels) == pytest.approx(roc_auc_score(labels, scores), abs=1e-12)
        assert cal.roc_auc([0.5, 0.5], [True, False]) == 0.5 and cal.roc_auc([0.9, 0.1], [True, False]) == 1.0
        assert cal.roc_auc([0.1], [False]) is None and cal.roc_auc([], []) is None

    def test_precision_at_fixed_recall(self):
        scores, labels = [0.9, 0.8, 0.7, 0.6, 0.5, 0.4], [True, False, True, False, True, False]
        found = cal.precision_at_recall(scores, labels, 0.6)
        assert (found["tp"], found["fp"], found["threshold"]) == (2, 1, 0.7) and found["precision"] == pytest.approx(0.6667, abs=1e-3)
        assert cal.precision_at_recall(scores, labels, 1.0)["threshold"] == 0.5
        assert cal.precision_at_recall([0.1, 0.2], [True, True], 1.01) is None

    def test_precision_projected_to_another_prevalence(self):
        assert cal.ppv_at_prevalence(0.8, 0.9, 0.1) == pytest.approx(0.4706, abs=1e-4)
        assert cal.ppv_at_prevalence(0.8, 0.9, 0.01) == pytest.approx(0.0748, abs=1e-3)  # the arithmetic of a rare class: a good specificity is not a good precision
        assert cal.ppv_at_prevalence(None, 0.9, 0.1) is None

    def test_clusters_are_the_connected_components_and_the_bootstrap_is_seeded(self):
        labels = cal.cluster_labels(6, [(0, 1), (1, 2), (4, 5)])
        assert labels[0] == labels[1] == labels[2] and labels[4] == labels[5] and len({labels[0], labels[3], labels[4]}) == 3
        called, hit = np.full(50, 2), np.full(50, 2)
        assert cal.bootstrap_lower(called, hit) == 1.0
        mixed_called, mixed_hit = np.full(80, 2), np.array([2, 1] * 40)
        first = cal.bootstrap_lower(mixed_called, mixed_hit)
        assert first == cal.bootstrap_lower(mixed_called, mixed_hit) and 0.55 < first < 0.75  # the truth is 0.75; the lower end is under it
        assert cal.bootstrap_lower(np.zeros(5), np.zeros(5)) is None


# --------------------------------------------------------------------------- the grid and the rule of measurement 1


def make_stratum(*, klass="strong", relation="same_genus", track="plant", positives=60, negatives=40, called=None, hit_identity=None, hit_coverage=0.9, hit_bits=200.0, cluster=None):
    """A stratum on ``positives + negatives`` gold queries: ``called`` queries (indices) each have one hit of the given identity; the first ``positives`` queries have the target label."""
    n = positives + negatives
    target = np.array([i < positives for i in range(n)])
    queries = np.array(called if called is not None else range(n), dtype=int)
    identity = np.array(hit_identity if hit_identity is not None else [0.5] * len(queries), dtype=float)
    return cal.Stratum(
        track, klass, relation, queries, identity, np.full(len(queries), hit_coverage), np.full(len(queries), hit_bits), target,
        np.array(cluster if cluster is not None else range(n), dtype=int),
    )


class TestTheGrid:
    def test_the_grid_is_identity_major_and_has_the_near_identical_point(self):
        floors = cal.grid_floors()
        assert len(floors) == len(cal.IDENTITY_GRID) * len(cal.COVERAGE_GRID) * len(cal.BITSCORE_GRID) == 490
        assert floors[0] == cal.Floors(0.30, 0.50, 0.0) and floors[1] == cal.Floors(0.30, 0.50, 50.0) and floors[-1] == cal.Floors(0.95, 0.90, 300.0)
        assert cal.IDENTITY_GRID[-1] == cal.NEAR_IDENTICAL_MIN == 0.95
        with pytest.raises(cal.CalibrationError, match="490"):
            cal.cells_of([1, 2], [1, 2])

    def test_a_stratum_counts_the_queries_a_hit_reaches_every_floor_for(self):
        stratum = make_stratum(called=[0, 1, 2, 70], hit_identity=[0.35, 0.60, 0.80, 0.80])
        assert stratum.called(cal.Floors(0.30, 0.50, 0.0)).sum() == 4
        assert stratum.called(cal.Floors(0.60, 0.50, 0.0)).sum() == 3  # identity floors are inclusive
        assert stratum.called(cal.Floors(0.60, 0.95, 0.0)).sum() == 0  # the coverage floor counts
        assert stratum.called(cal.Floors(0.30, 0.50, 250.0)).sum() == 0  # and the bit score floor
        n, k = stratum.grid()
        assert len(n) == len(k) == 490 and n[0] == 4 and k[0] == 3  # three of the four called queries are positives
        # nested: a stricter floor never calls a query a looser one did not
        cells = cal.cells_of(n, k)
        assert all(a.n >= b.n for a, b in zip(cal.identity_axis(cells), cal.identity_axis(cells)[1:], strict=False))

    def test_the_identity_axis_is_the_searchs_own_floors_and_the_near_identical_point_is_apart(self):
        cells = cal.cells_of(*make_stratum().grid())
        axis, near = cal.identity_axis(cells), cal.identity_axis(cells, near=True)
        assert [c.floors.identity for c in axis] == list(cal.IDENTITY_GRID[:-1]) and all(c.floors.coverage == 0.5 and c.floors.bitscore == 0.0 for c in axis)
        assert [c.floors for c in near] == [cal.Floors(0.95, 0.50, 0.0)]


class TestTheRuleOfMeasurementOne:
    def cells(self, n_by_identity: dict[float, tuple[int, int]]):
        """Cells of the identity axis from {identity: (queries called, correct)}; every other point of the grid has no query."""
        n = [0] * 490
        k = [0] * 490
        for index, floors in enumerate(cal.grid_floors()):
            if floors.coverage == 0.5 and floors.bitscore == 0.0 and floors.identity in n_by_identity:
                n[index], k[index] = n_by_identity[floors.identity]
        return cal.cells_of(n, k)

    def test_the_loosest_floor_that_passes_is_chosen(self):
        # precision 0.70 at 0.30, 0.80 at 0.40, 0.89 at 0.50 and 0.95 at 0.60: with 60 / 50 / 45 / 40 queries the lower bounds are 0.58 / 0.67 / 0.77 / 0.83
        cells = cal.identity_axis(self.cells({0.30: (60, 42), 0.40: (50, 40), 0.50: (45, 40), 0.60: (40, 38)}))
        assert cal.choose(cells, prevalence=0.5, target=0.75).floors.identity == 0.50
        assert cal.choose(cells, prevalence=0.5, target=0.80).floors.identity == 0.60
        assert cal.choose(cells, prevalence=0.5, target=0.55).floors.identity == 0.30  # a lower target is a looser floor
        assert cal.choose(cells, prevalence=0.5, target=0.95) is None

    def test_a_stratum_too_small_has_no_floor_and_says_so(self):
        cells = cal.identity_axis(self.cells({0.30: (20, 20)}))
        choice = cal.decide(cells, 0.5, 0.75, {})
        assert choice.floors is None and choice.reason.startswith("insufficient_data")

    def test_the_prior_of_the_track_is_a_floor_on_the_bar(self):
        cells = cal.identity_axis(self.cells({0.30: (100, 82)}))  # lower bound 0.73
        assert cal.choose(cells, 0.5, 0.70) is not None
        assert cal.choose(cells, 0.9, 0.70) is None  # a track that is 90 % positive: a hit that does not beat 0.9 adds nothing
        assert cal.bar_for(0.75, 0.9) == 0.9 and cal.bar_for(0.75, 0.3) == 0.75

    def test_a_candidate_the_bootstrap_does_not_confirm_is_skipped_for_the_next(self):
        cells = cal.identity_axis(self.cells({0.30: (100, 95), 0.40: (60, 56)}))
        first = cal.choose(cells, 0.5, 0.75)
        assert first.floors.identity == 0.30  # the loosest passes on Wilson
        confirmed = {cal.Floors(0.30, 0.50, 0.0): 0.60, cal.Floors(0.40, 0.50, 0.0): 0.80}
        assert cal.choose(cells, 0.5, 0.75, confirmed=confirmed).floors.identity == 0.40
        assert cal.choose(cells, 0.5, 0.75, confirmed={cal.Floors(0.30, 0.50, 0.0): 0.60}) is None  # an unconfirmed candidate is not confirmed
        decision = cal.decide(cells, 0.5, 0.75, {cal.Floors(0.30, 0.50, 0.0): 0.60, cal.Floors(0.40, 0.50, 0.0): 0.60})
        assert decision.floors is None and decision.reason.startswith("not_confirmed")

    def test_the_reason_below_the_bar_names_the_best_lower_bound(self):
        cells = cal.identity_axis(self.cells({0.30: (100, 60)}))
        decision = cal.decide(cells, 0.5, 0.75, {})
        assert decision.floors is None and decision.reason.startswith("below_bar") and "best lower bound" in decision.reason

    def test_e2_may_not_be_looser_than_e3_and_a_tested_negative_has_none(self):
        cells = self.cells({0.30: (100, 90), 0.40: (80, 76), 0.50: (60, 58)})
        confirmed = {f: 0.99 for f in (cal.Floors(i, 0.5, 0.0) for i in cal.IDENTITY_GRID)}
        both = cal.choices_for_stratum(cells, 0.5, confirmed, e2_allowed=True)
        assert both["e3"].floors.identity == 0.30 and both["e2"].floors.identity >= both["e3"].floors.identity
        assert both["e2"].floors.identity == 0.40  # 76 / 80: lower bound 0.88 >= 0.85 and the loosest to do so (90 / 100 has 0.83)
        negative = cal.choices_for_stratum(cells, 0.5, confirmed, e2_allowed=False)
        assert negative["e3"].floors is not None and negative["e2"].floors is None and negative["e2"].reason.startswith("not_applicable")
        no_e3 = cal.choices_for_stratum(self.cells({0.30: (100, 40)}), 0.5, confirmed, e2_allowed=True)
        assert no_e3["e2"].floors is None and no_e3["e2"].reason.startswith("no_e3")
        assert cal.identity_axis(cells, near=True) != cal.identity_axis(cells)
        looser = cal.candidates(cal.identity_axis(cells), 0.5, 0.85, not_below=cal.Floors(0.50, 0.50, 0.0))
        assert looser and all(c.floors.identity >= 0.50 for c in looser)

    def test_the_near_identical_stratum_has_its_one_point(self):
        stratum = make_stratum(relation="near_identical", positives=80, negatives=20, called=list(range(60)), hit_identity=[0.97] * 60, cluster=list(range(100)))
        entry, decisions = cal.evaluate_stratum(stratum, resamples=200)
        assert decisions["e3"].floors == cal.Floors(0.95, 0.50, 0.0) and decisions["e3"].n == 60
        assert entry["relation"] == "near_identical" and len(entry["grid"]["n"]) == 490

    def test_evaluating_a_stratum_records_what_the_rule_tried_and_the_rule_reproduces_it(self):
        rng = np.random.default_rng(3)
        n = 300
        target = rng.random(n) < 0.6
        queries = np.arange(n)
        identity = np.where(target, rng.uniform(0.3, 0.95, n), rng.uniform(0.3, 0.6, n))
        stratum = cal.Stratum("plant", "weak", "other_genus", queries, np.minimum(identity, 0.949), np.full(n, 0.9), np.full(n, 150.0), target, np.arange(n))
        entry, decisions = cal.evaluate_stratum(stratum, resamples=300)
        assert entry["prevalence"] == round(float(target.mean()), 6) and set(entry["candidates"]) == {"e2", "e3"}
        tried = {f["floors"]["identity"]: f["bootstrap_lower"] for f in entry["candidates"]["e3"]}
        assert decisions["e3"].floors is not None and tried[decisions["e3"].floors.identity] >= decisions["e3"].bar
        # the choice is the one the record's own grid and bootstrap bounds give
        record = {
            "criterion": {"e2_target": cal.E2_TARGET, "e3_target": cal.E3_TARGET, "min_queries": cal.MIN_QUERIES},
            "strata": [{**entry, "grid": entry["grid"]}],
        }
        again = cal.rechoose_phibase(record)
        assert again["plant"]["weak"]["other_genus"]["e3"] == decisions["e3"].floors.as_dict()
        assert entry["alternatives_wilson_only"]["0.7"] is not None
        assert entry["alternatives_wilson_only_without_the_prevalence_term"]["0.7"]["n"] >= entry["alternatives_wilson_only"]["0.7"]["n"]

    def test_tightening_reports_a_floor_that_would_bind_and_adopts_nothing(self):
        n = [0] * 490
        k = [0] * 490
        for i, f in enumerate(cal.grid_floors()):
            if f.identity == 0.40 and f.bitscore == 0.0:
                n[i], k[i] = (100, 80) if f.coverage == 0.5 else (60, 54) if f.coverage == 0.8 else (0, 0)
        cells = cal.cells_of(n, k)
        report = cal.tightening(cells, cal.Floors(0.40, 0.50, 0.0))
        assert report["binding"] is True and report["largest_gain"] > cal.MIN_GAIN
        assert {r["coverage"] for r in report["coverage"]} == {0.6, 0.7, 0.8, 0.9} and "adopted" not in report
        flat = {i: (100, 80) for i in range(490)}
        flat_cells = cal.cells_of([100] * 490, [80] * 490)
        assert flat and cal.tightening(flat_cells, cal.Floors(0.40, 0.50, 0.0))["binding"] is False


class TestTheGoldSetAndTheRelations:
    def interactions(self, *specs):
        return [{"host_kingdom": track, "pathogen_group": "Pezizomycotina", "phenotype": phenotype, "host_class": host} for track, phenotype, host in specs]

    def test_a_query_is_positive_when_any_interaction_shows_a_virulence_phenotype_and_negative_only_when_all_are_tested_negatives(self):
        positive = cal.gold_label(self.interactions(("plant", "reduced virulence", "Liliopsida"), ("plant", "unaffected pathogenicity", "Liliopsida")), "plant")
        assert (positive["label"], positive["strong"], positive["mixed"]) == ("positive", False, True)
        strong = cal.gold_label(self.interactions(("animal", "loss of pathogenicity", "Mammalia")), "animal")
        assert (strong["label"], strong["strong"], strong["mammal"]) == ("positive", True, True)
        assert cal.gold_label(self.interactions(("plant", "unaffected pathogenicity", "Liliopsida")), "plant")["label"] == "negative"
        assert cal.gold_label(self.interactions(("plant", "lethal", "Liliopsida")), "plant")["label"] is None  # no virulence phenotype: not in the gold set
        assert cal.gold_label(self.interactions(("animal", "reduced virulence", "Mammalia")), "plant")["label"] is None  # another host kingdom is another track
        other = [{"host_kingdom": "plant", "pathogen_group": "Bacteria", "phenotype": "reduced virulence"}]
        assert cal.gold_label(other, "plant")["label"] is None  # the queries are Pezizomycotina

    def test_the_class_of_a_phenotype_is_the_annotators_own(self):
        assert [cal.claim_class(t) for t in ("loss of pathogenicity", "effector (plant avirulence determinant)", "reduced virulence", "increased virulence (hypervirulence)", "unaffected pathogenicity", "lethal", None)] == [
            "strong", "strong", "weak", "weak", "negative", None, None
        ]

    def test_the_relation_of_the_references_pathogen(self):
        assert cal.relation_of("Pezizomycotina", 17, {17, 18}) == "same_genus"
        assert cal.relation_of("Pezizomycotina", 99, {17}) == "other_genus"
        assert cal.relation_of("Pezizomycotina", None, {17}) == "other_genus"  # a genus not assessed is read as another genus, as the annotator always has
        assert cal.relation_of("Bacteria", 17, {17}) == "outside_pezizomycotina"
        assert cal.relation_of_hit(0.95, False, "Bacteria") == "near_identical" and cal.relation_of_hit(0.949, True, "Pezizomycotina") == "same_genus"
        assert cal.RELATIONS == ("same_genus", "other_genus", "outside_pezizomycotina", "near_identical")

    def test_effectorps_score_is_only_what_it_printed(self):
        assert cal.effector_score(0.639, 0.997, None) == 0.997  # the higher of the classes it printed
        assert cal.effector_score(None, 0.553, None) == 0.553
        assert cal.effector_score(None, None, 0.915) == 0.085  # a non-effector: 1 - the printed probability of the non-effector class
        assert cal.effector_score(None, None, None) is None


class TestTheRuleOfMeasurementTwo:
    def test_a_classifier_that_never_reaches_the_bar_keeps_its_cap_and_the_record_says_why(self):
        rng = np.random.default_rng(1)
        labels = rng.random(600) < 0.1
        scores = np.round(rng.random(600) * 0.6 + labels * 0.15, 3)  # a weak classifier
        choice = cal.choose_classifier(scores, labels, cap="E4")
        assert (choice.level, choice.min_score) == ("E4", None) and choice.reason.startswith("cap_stands") and "best lower bound" in choice.reason

    def test_a_classifier_that_reaches_it_rises_from_the_score_that_calls_the_most_true_positives(self):
        labels = np.array([True] * 100 + [False] * 300)
        scores = np.concatenate([np.linspace(0.6, 1.0, 100), np.linspace(0.0, 0.62, 300)])
        choice = cal.choose_classifier(scores, labels, cap="E4")
        assert choice.level == "E3" and choice.min_score is not None and choice.wilson_lower >= choice.bar
        # a lower threshold calls more true positives but drops under the bar: the rule picks the loosest that passes
        strict = cal.choose_classifier(scores, labels, cap="E4", target=0.97)
        assert strict.min_score is None or strict.min_score >= choice.min_score
        assert cal.choose_classifier(scores, labels, cap="E5", raised="E3").level in ("E3", "E5")

    def test_too_few_proteins_called_is_no_evidence(self):
        choice = cal.choose_classifier([0.99] * 10, [True] * 10, cap="E4")  # ten true positives, all of them: not enough proteins to say anything
        assert choice.level == "E4" and "no threshold calls enough proteins" in choice.reason

    def test_evaluate_scores_reports_mcc_pr_auc_and_never_accuracy(self):
        scores = {f"P{i}": 0.9 if i < 8 else 0.2 for i in range(40)}
        gold = {f"P{i}": i < 6 or i in (30, 31) for i in range(40)}
        out = cal.evaluate_scores(scores, gold, threshold=0.5)
        assert (out["proteins"], out["positives"], out["negatives"], out["unscored"]) == (40, 8, 32, 0)
        assert "accuracy" not in json.dumps(out) and out["pr_auc_baseline"] == 0.2
        assert out["at_tool_threshold"]["tp"] == 6 and out["at_tool_threshold"]["fp"] == 2 and out["at_tool_threshold"]["mcc"] is not None
        assert set(out["precision_at_recall"]) == {"0.25", "0.5", "0.8"} and set(out["projected_precision"]) == {"0.01", "0.05", "0.1"}
        assert cal.evaluate_scores({"P1": 0.5}, {"P1": True, "P2": False})["unscored"] == 1


class TestTheHarnessOfMeasurementsFourAndFive:
    def test_the_secretome_penalty_counts_the_reference_proteins_that_fail_the_gate_and_not_the_unassessed(self):
        rows = [{"gene": f"g{i}", "secretion_class": c} for i, c in enumerate(["classical", "classical", "not_secreted", "sp_retained", None, "classical", "topology_not_assessed", "gpi_not_assessed"])]
        out = cal.secretome_penalty(rows, passing_classes=["classical"])
        assert (out["reference_proteins"], out["assessed"], out["not_assessed"], out["fail_the_gate"]) == (8, 7, 1, 4)
        assert out["fraction_failing"] == pytest.approx(0.5714, abs=1e-4) and "Jones et al. 2021" in out["literature_value"]
        assert cal.secretome_penalty([], passing_classes=["classical"])["fraction_failing"] is None

    def test_the_measurement_is_reported_by_stratum_and_a_stratum_under_the_minimum_prints_no_rate(self):
        """The literature value (8 to 16 %) is about confirmed effectors: the effector-labelled proteins are a stratum of their own, and the 30-item rule holds each stratum."""
        effectors = [{"gene": f"e{i}", "secretion_class": "classical", "effector": True} for i in range(3)]  # the six genomes hold 3: far under 30
        others = [{"gene": f"o{i}", "secretion_class": "classical" if i < 24 else "not_secreted", "effector": False} for i in range(40)]
        unassessed = [{"gene": "n1", "secretion_class": None, "effector": False}]
        out = cal.secretome_by_stratum(effectors + others + unassessed, passing_classes=["classical"])
        assert tuple(out) == cal.STRATA == ("all", "effector_labelled", "other")
        assert (out["all"]["reference_proteins"], out["effector_labelled"]["reference_proteins"], out["other"]["reference_proteins"]) == (44, 3, 41)
        assert out["other"]["assessed"] == 40 and out["other"]["not_assessed"] == 1 and out["other"]["fail_the_gate"] == 16
        assert out["other"]["rate"]["status"] == "assessed" and out["other"]["rate"]["fraction_failing"] == 0.4 and len(out["other"]["rate"]["wilson95"]) == 2
        small = out["effector_labelled"]["rate"]
        assert small["status"] == "not_assessed" and small["text"] == "not assessed at this depth" and small["n"] == 3 and small["min_n"] == cal.MIN_QUERIES == 30
        assert "fraction_failing" not in small and "wilson95" not in small  # a stratum with too few proteins gives no number, so none can leak into a table
        assert out["effector_labelled"]["fail_the_gate"] == 0 and out["effector_labelled"]["by_secretion_class"] == {"classical": 3}  # the counts stay

    def test_exactly_the_minimum_is_assessed_and_one_less_is_not(self):
        rows = lambda n: [{"gene": f"g{i}", "secretion_class": "not_secreted", "effector": True} for i in range(n)]  # noqa: E731
        assert cal.secretome_by_stratum(rows(30), passing_classes=["classical"])["effector_labelled"]["rate"]["fraction_failing"] == 1.0
        assert cal.secretome_by_stratum(rows(29), passing_classes=["classical"])["effector_labelled"]["rate"]["status"] == "not_assessed"
        assert cal.secretome_by_stratum([], passing_classes=["classical"])["all"]["rate"]["n"] == 0

    def test_the_candidates_per_megabase(self):
        genes = [{"virulence_association": a, "virulence_level": lv} for a, lv in [("supported", "E3"), ("supported", "E2"), ("candidate", "E4"), ("tested_negative", ""), ("none", ""), (None, None)]]
        out = cal.candidates_per_megabase(genes, 2_000_000)
        assert (out["genes"], out["candidates"], out["candidates_per_megabase"], out["supported_per_megabase"]) == (6, 3, 1.5, 1.0)
        assert out["by_association"]["not_assessed"] == 1 and out["by_association_and_level"] == {"candidate/E4": 1, "supported/E2": 1, "supported/E3": 1}
        with pytest.raises(cal.CalibrationError):
            cal.candidates_per_megabase(genes, 0)

    def test_the_pool_of_genomes_is_the_length_weighted_rate_and_not_the_mean_of_the_rates(self):
        small = cal.candidates_per_megabase([{"virulence_association": "candidate", "virulence_level": "E4"}] * 4 + [{"virulence_association": "none"}] * 6, 1_000_000)  # 4 per Mb
        large = cal.candidates_per_megabase([{"virulence_association": "supported", "virulence_level": "E3"}] * 2 + [{"virulence_association": "none"}] * 98, 4_000_000)  # 0.5 per Mb
        pooled = cal.pool_candidates([small, large])
        assert (pooled["genomes"], pooled["genes"], pooled["candidates"], pooled["genome_megabases"]) == (2, 110, 6, 5.0)
        assert pooled["candidates_per_megabase"] == 1.2 and pooled["supported_per_megabase"] == 0.4 and pooled["candidates_per_megabase"] != (4 + 0.5) / 2
        assert pooled["by_association"] == {"candidate": 4, "none": 104, "supported": 2} and pooled["by_association_and_level"] == {"candidate/E4": 4, "supported/E3": 2}
        with pytest.raises(cal.CalibrationError):
            cal.pool_candidates([])


# --------------------------------------------------------------------------- the maintainer script's own parts


class TestTheScript:
    def test_the_record_writer_is_deterministic_and_readable(self, script):
        record = {"a": 1, "list": [1, 2, 3], "nested": {"x": [{"y": 1}, {"y": 2}], "z": None}, "grid": {"n": [1, 2], "k": [0, 1]}}
        text = script.dump_record(record)
        assert text == script.dump_record(copy.deepcopy(record)) and json.loads(text) == record
        assert '"list": [1, 2, 3]' in text and text.startswith("{\n")  # the top level is one entry a line, a list of numbers is one line

    def test_the_overlap_classes(self, script):
        hit = lambda pid, q, s: {"pident": pid, "qcovhsp": q, "scovhsp": s}  # noqa: E731
        assert script.overlap_class(None) == "none"
        assert script.overlap_class(hit(100.0, 100.0, 100.0)) == "identical_or_near"
        assert script.overlap_class(hit(95.0, 95.0, 90.0)) == "identical_or_near"
        assert script.overlap_class(hit(95.0, 95.0, 85.0)) == "homologous"  # the shorter coverage is under 0.90
        assert script.overlap_class(hit(40.0, 60.0, 80.0)) == "homologous"
        assert script.overlap_class(hit(39.0, 99.0, 99.0)) == "none"

    def test_fasta_round_trip_and_score_tables(self, script, tmp_path):
        fasta = script.write_fasta({"A1": "MKV", "B2": "MST"}, tmp_path / "x.faa")
        assert script.read_fasta(fasta) == {"A1": "MKV", "B2": "MST"}
        table = tmp_path / "scores.tsv"
        table.write_text("accession\tscore\nA1\t0.9\nB2\t0.1\nbad\n", encoding="utf-8")
        assert script.read_scores(table) == {"A1": 0.9, "B2": 0.1}  # the header and a short line are skipped

    def test_the_overlap_table_of_funsuite_funvfpred_is_read_without_a_header(self, script, tmp_path):
        table = tmp_path / "overlap.tsv"
        table.write_text("P1\thomologous\t79.30\t0.9750\tpositive_O42825\t1\tvalidation\nP2\tnone\t\t\t\t\t\nP3\tidentical_or_near\n", encoding="utf-8")
        read = script.read_overlap_table(table)
        assert read["P1"] == {"accession": "P1", "stratum": "homologous", "identity_percent": 79.3, "coverage_of_shorter": 0.975, "training_protein": "positive_O42825", "training_label": 1, "training_split": "validation"}
        assert read["P2"]["stratum"] == "none" and read["P2"]["identity_percent"] is None and read["P2"]["training_protein"] is None and read["P2"]["training_label"] is None
        assert read["P3"]["stratum"] == "identical_or_near" and set(read) == {"P1", "P2", "P3"}  # a line with only the first two cells is read too

    def test_the_table_is_evaluated_at_the_forests_own_call_strictly_above_one_half(self, script):
        """A 100-tree forest says Virulent when P(virulent) > P(non-virulent): a protein at exactly 0.50 is Non-Virulent, and ``confusion`` calls ``score >= threshold``."""
        counts = cal.confusion([0.5, 0.51, 0.49, 0.9], [True, True, False, False], script.FUNVFPRED_CALL_THRESHOLD)
        assert counts == {"tp": 1, "fp": 1, "fn": 1, "tn": 1}  # 0.51 and 0.9 are called; the tie at 0.50 is not
        assert cal.confusion([0.5], [True], 0.5)["tp"] == 1  # at plain 0.5 the tie would be called: the reason for the constant

    def test_the_record_writer_puts_records_in_the_packages_resources(self, script):
        assert script.REPO_RESOURCES == REPO / "src" / "funsuite_bgc_np" / "resources" / "virulence"
        assert set(cal.RECORD_FILES.values()) >= {p.name for p in script.REPO_RESOURCES.glob("*calibration.json")}


    LOCALIZATION = {"SignalP": "done", "DeepLoc": "done", "DeepTMHMM2": "done", "Phobius": "not_requested"}

    def tree(self, root: Path, *, genome: str = "G1", host: str = "both", layout: int = 2, localization: dict | None = None, every_gene: bool = True, genes=None, phi=None) -> Path:
        """A BGC Annotate tree as the harness of measurements 4 and 5 reads it: the gene table, PHI-base's evidence table and the report, five genes, three of them PHI-base reference proteins (two
        of them with a virulence phenotype of a mutant, one an effector). Layout 2 (a fresh run) or layout 1 (an old tree)."""
        base = {"1": ("bgc_annotate/exports", "bgc_annotate/evidence", "bgc_annotate"), "2": ("d_step2_bgc_annotate/exports", "d_step2_bgc_annotate/evidence", "d_step2_bgc_annotate")}[str(layout)]
        tree = root / host / genome
        for folder in base:
            (tree / folder).mkdir(parents=True, exist_ok=True)
        genes = genes or [("g1", "classical", "supported", "E3"), ("g2", "not_secreted", "supported", "E2"), ("g3", "", "candidate", "E4"), ("g4", "classical", "tested_negative", ""), ("g5", "sp_retained", "none", "")]
        header = ["locus_tag", "secretion_class", "virulence_association", "virulence_level"]
        (tree / base[0] / "fungi_bgc_annotated_genes.tsv").write_text("\n".join("\t".join(row) for row in [header, *genes]) + "\n", encoding="utf-8")
        columns = ["locus_tag", "feature_type", "identity", "q_coverage", "t_coverage", "qualifiers"]  # the columns the harness reads, in the order of the evidence table
        rows = phi or [
            ("g1", "phi_hit", "0.99", "1.0", "1.0", {"polarity": "positive", "phenotype": "effector (plant avirulence determinant)", "phenotype_class": "effector"}),
            ("g2", "phi_hit", "0.97", "0.95", "0.96", {"polarity": "positive", "phenotype": "reduced virulence", "phenotype_class": "reduced_virulence"}),
            ("g3", "phi_hit", "0.60", "0.90", "0.90", {"polarity": "positive", "phenotype": "reduced virulence", "phenotype_class": "reduced_virulence"}),  # not a copy: under the identity floor
            ("g4", "phi_hit", "0.99", "1.0", "1.0", {"polarity": "negative", "phenotype": "unaffected pathogenicity", "phenotype_class": "tested_negative"}),  # a tested negative is no virulence reference
            ("g5", "ref_hit", "0.99", "1.0", "1.0", {}),
        ]
        lines = ["\t".join(columns)] + ["\t".join([*map(str, row[:5]), json.dumps(row[5])]) for row in rows]
        (tree / base[1] / "phibase.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
        scope = {"bgcs": 1, "genes": len(genes), "genes_in_bgcs": 2, "genes_outside_bgcs": len(genes) - 2, "every_gene": {"sequences": 3, "length_bp": 2_000_000, "genes": len(genes)}} if every_gene else {"bgcs": 1, "genes": 2}
        runs = [{"annotator": "localization", "tool": tool, "status": status} for tool, status in (localization or self.LOCALIZATION).items()]
        report = {"sample_id": genome, "tool_runs": runs, "metadata": {"host_context": host, "scope": scope, "funsuite_commit": "abc", "funsuite_dirty": False}}
        (tree / base[2] / "bgc_annotate.json").write_text(json.dumps(report), encoding="utf-8")
        return tree

    def test_the_harness_of_measurement_four_reads_a_tree_by_stratum(self, script, tmp_path, capsys):
        import argparse

        args = argparse.Namespace(tree=[self.tree(tmp_path)], min_identity=0.95, min_coverage=0.90, passing_classes=["classical"], write_record=False)
        assert script.cmd_m4(args) == 0
        result = json.loads(capsys.readouterr().out)["host_contexts"]["both"]
        genome = result["genomes"]["G1"]
        # g1 (the effector) and g2 are the genome's copies of PHI-base proteins with a virulence phenotype; g2 does not pass the gate (not secreted); g3 is no copy; g4 is a tested negative
        assert (genome["all"]["reference_proteins"], genome["all"]["assessed"], genome["all"]["fail_the_gate"], genome["all"]["by_secretion_class"]) == (2, 2, 1, {"classical": 1, "not_secreted": 1})
        assert genome["effector_labelled"]["reference_proteins"] == 1 and genome["other"]["reference_proteins"] == 1 and genome["other"]["fail_the_gate"] == 1
        assert genome["all"]["rate"]["status"] == "not_assessed" and result["pooled"] == genome  # two proteins: under the minimum, no rate; one genome is its own pool

    def test_measurement_four_reads_any_number_of_trees_in_either_layout_and_pools_them_by_host_context(self, script, tmp_path, capsys):
        import argparse

        trees = [self.tree(tmp_path, genome="G1", layout=2), self.tree(tmp_path, genome="G2", layout=1), self.tree(tmp_path, genome="G3", host="plant")]
        args = argparse.Namespace(tree=trees, min_identity=0.95, min_coverage=0.90, passing_classes=["classical"], write_record=False)
        assert script.cmd_m4(args) == 0
        result = json.loads(capsys.readouterr().out)["host_contexts"]
        assert set(result) == {"both", "plant"} and set(result["both"]["genomes"]) == {"G1", "G2"} and set(result["plant"]["genomes"]) == {"G3"}
        assert result["both"]["pooled"]["all"]["reference_proteins"] == 4 and result["plant"]["pooled"]["all"]["reference_proteins"] == 2  # never pooled across the host contexts

    def test_the_harness_of_measurement_five_reads_a_tree_and_the_length_comes_from_the_report(self, script, tmp_path, capsys):
        import argparse

        args = argparse.Namespace(tree=[self.tree(tmp_path)], genome_length_bp=None, write_record=False)
        assert script.cmd_m5(args) == 0
        result = json.loads(capsys.readouterr().out)["host_contexts"]["both"]["genomes"]["G1"]
        assert (result["genes"], result["candidates"], result["candidates_per_megabase"], result["supported_per_megabase"], result["genome_length_bp"]) == (5, 3, 1.5, 1.0, 2_000_000)

    def test_a_flag_overrides_the_length_for_one_tree_only_and_a_tree_that_records_none_needs_it(self, script, tmp_path, capsys):
        import argparse

        one = self.tree(tmp_path)
        assert script.cmd_m5(argparse.Namespace(tree=[one], genome_length_bp=4_000_000, write_record=False)) == 0
        assert json.loads(capsys.readouterr().out)["host_contexts"]["both"]["genomes"]["G1"]["candidates_per_megabase"] == 0.75
        with pytest.raises(cal.CalibrationError, match="one --tree"):
            script.cmd_m5(argparse.Namespace(tree=[one, self.tree(tmp_path, genome="G2")], genome_length_bp=4_000_000, write_record=False))
        unrecorded = self.tree(tmp_path, genome="G3")
        report = json.loads((unrecorded / "d_step2_bgc_annotate" / "bgc_annotate.json").read_text())
        del report["metadata"]["scope"]["every_gene"]  # a Gene Prediction tree: every gene annotated, no length recorded
        (unrecorded / "d_step2_bgc_annotate" / "bgc_annotate.json").write_text(json.dumps(report))
        with pytest.raises(cal.CalibrationError, match="records no genome length"):
            script.cmd_m5(argparse.Namespace(tree=[unrecorded], genome_length_bp=None, write_record=False))
        assert script.cmd_m5(argparse.Namespace(tree=[unrecorded], genome_length_bp=2_000_000, write_record=False)) == 0

    def test_a_gene_two_bgcs_list_is_one_gene_in_the_load(self, script, tmp_path, capsys):
        import argparse

        genes = [("g1", "classical", "supported", "E3"), ("g1", "classical", "supported", "E3"), ("g2", "", "none", "")]  # g1 has a row in each of its two BGCs
        tree = self.tree(tmp_path, genes=genes)
        assert script.cmd_m5(argparse.Namespace(tree=[tree], genome_length_bp=None, write_record=False)) == 0
        result = json.loads(capsys.readouterr().out)["host_contexts"]["both"]["genomes"]["G1"]
        assert (result["genes"], result["gene_table_rows"], result["candidates"]) == (2, 3, 1)

    def test_a_tree_annotated_over_the_genes_of_its_bgcs_alone_is_refused_naming_what_to_run(self, script, tmp_path):
        import argparse

        tree = self.tree(tmp_path, every_gene=False)
        for command, args in ((script.cmd_m4, {"min_identity": 0.95, "min_coverage": 0.9, "passing_classes": ["classical"]}), (script.cmd_m5, {"genome_length_bp": 1})):
            with pytest.raises(cal.CalibrationError, match="--every-gene"):
                command(argparse.Namespace(tree=[tree], write_record=False, **args))

    def test_a_missing_file_is_named_with_the_files_to_copy_back(self, script, tmp_path):
        tree = self.tree(tmp_path)
        (tree / "d_step2_bgc_annotate" / "evidence" / "phibase.tsv").unlink()
        with pytest.raises(cal.CalibrationError, match=r"phibase\.tsv.*copy the three files"):
            script.read_tree(tree)

    @pytest.mark.parametrize(
        ("localization", "named"),
        [
            ({"SignalP": "not_requested", "DeepLoc": "done", "DeepTMHMM2": "done"}, "SignalP"),
            ({"SignalP": "done", "DeepLoc": "failed", "DeepTMHMM2": "done"}, "DeepLoc"),
            ({"SignalP": "done", "DeepLoc": "done", "DeepTMHMM2": "not_requested", "Phobius": "not_requested"}, "DeepTMHMM2 or Phobius"),
        ],
    )
    def test_measurement_four_refuses_a_tree_where_no_gene_could_be_classical(self, script, tmp_path, localization, named):
        """On the Linux host's first batch SignalP 6 and DeepLoc 2.1 ran but no transmembrane source did, so every signal peptide was topology_not_assessed and the penalty would have been 100 %."""
        import argparse

        tree = self.tree(tmp_path, localization=localization)
        with pytest.raises(cal.CalibrationError, match=named):
            script.cmd_m4(argparse.Namespace(tree=[tree], min_identity=0.95, min_coverage=0.9, passing_classes=["classical"], write_record=False))
        script.cmd_m5(argparse.Namespace(tree=[tree], genome_length_bp=None, write_record=False))  # the load does not need the secretion class

    def test_a_tree_with_no_classical_gene_is_refused_even_when_the_tools_say_they_ran(self, script, tmp_path):
        import argparse

        genes = [("g1", "topology_not_assessed", "supported", "E3"), ("g2", "not_secreted", "none", ""), ("g3", "", "none", "")]
        tree = self.tree(tmp_path, genes=genes)
        with pytest.raises(cal.CalibrationError, match="not one gene of the tree has the secretion class classical"):
            script.cmd_m4(argparse.Namespace(tree=[tree], min_identity=0.95, min_coverage=0.9, passing_classes=["classical"], write_record=False))

    def test_the_record_names_no_path_and_each_trees_files_by_sha256(self, script, tmp_path, monkeypatch, capsys):
        import argparse

        monkeypatch.setattr(script, "REPO_RESOURCES", tmp_path / "resources")
        trees = [self.tree(tmp_path, genome="G1"), self.tree(tmp_path, genome="G2")]
        assert script.cmd_m4(argparse.Namespace(tree=trees, min_identity=0.95, min_coverage=0.9, passing_classes=["classical"], write_record=True)) == 0
        assert script.cmd_m5(argparse.Namespace(tree=trees, genome_length_bp=None, write_record=True)) == 0
        capsys.readouterr()
        for name, measurement in ((cal.RECORD_FILES[cal.M4], cal.M4), (cal.RECORD_FILES[cal.M5], cal.M5)):
            text = (tmp_path / "resources" / name).read_text(encoding="utf-8")
            record = cal.parse_record(text, measurement)  # a record the package reads: its layout is the one every measurement has
            assert str(tmp_path) not in text and [tree["genome"] for tree in record["source"]["trees"]] == ["G1", "G2"]
            assert all(len(tree["genes_table_sha256"]) == 64 and tree["host_context"] == "both" for tree in record["source"]["trees"])
        m4 = json.loads((tmp_path / "resources" / cal.RECORD_FILES[cal.M4]).read_text(encoding="utf-8"))
        assert m4["criterion"]["minimum_assessed"] == 30 and set(m4["criterion"]["strata"]) == set(cal.STRATA) and "effector" in m4["result"]["literature_value"]


# --------------------------------------------------------------------------- measurement 4's effector population

EFFECTOR = "effector (plant avirulence determinant)"
#: A few short proteins that between them hold every one of the twenty standard residues.
PROTEINS = {
    "A": "MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQ",
    "B": "MNPWDCGHYFLVRTSAEIKQ",
    "C": "MSLLTTQEDGHNPAARWYCFKV",
    "D": "MQIFVKTLTGKTITLEVEPSDTIENVKAKIQ",
    "E": "MRRKLLAVSGSALFCWTYPH",
    "F": "MDDEIKNQSSTVWYAGLPFRH",
}


def phi_ref(*claims: tuple[str, str, str]) -> dict:
    """A PHI-base reference as ``phibase.refs.tsv`` holds it, with one interaction for each claim ``(pathogen group, species, phenotype)``."""
    return {"interactions": [{"phenotype": phenotype, "pathogen_group": group, "pathogen_species": species, "pathogen_taxid": 5507} for group, species, phenotype in claims]}


def synthetic_phibase() -> tuple[dict, dict]:
    """Nine references: four fungal effectors (two with one sequence, one with a residue no codon writes, one with no sequence), a bacterial one, a mixed one, an oomycete's, a mutant that is no effector."""
    refs = {
        "P1": phi_ref(("Pezizomycotina", "Fusarium oxysporum", EFFECTOR)),
        "P2": phi_ref(("Pezizomycotina", "Fusarium oxysporum f. sp. lycopersici", EFFECTOR), ("Pezizomycotina", "Fusarium oxysporum", "reduced virulence")),
        "P3": phi_ref(("other Fungi", "Ustilago maydis", EFFECTOR)),
        "P4": phi_ref(("Pezizomycotina", "Magnaporthe oryzae", "reduced virulence")),
        "P5": phi_ref(("Bacteria", "Pseudomonas syringae", EFFECTOR)),
        "P6": phi_ref(("Bacteria", "Pseudomonas syringae", EFFECTOR), ("Pezizomycotina", "Magnaporthe oryzae", EFFECTOR)),
        "P7": phi_ref(("other Fungi", "Melampsora lini", EFFECTOR)),
        "P8": phi_ref(("Pezizomycotina", "Cladosporium fulvum", EFFECTOR)),
        "P9": phi_ref(("Oomycota", "Phytophthora infestans", EFFECTOR)),
    }
    sequences = {"P1": PROTEINS["A"], "P2": PROTEINS["A"], "P3": PROTEINS["B"], "P4": PROTEINS["C"], "P5": PROTEINS["D"], "P6": PROTEINS["E"], "P7": "MKKXAAB", "P9": PROTEINS["F"]}
    return refs, sequences


def fake_search(n: int, near: list[int], family: list[int]) -> dict:
    """What ``cluster_items`` answers, for ``n`` proteins (DIAMOND is not run in a unit test)."""
    assert len(near) == len(family) == n
    return {"labels": {"near_identical": near, "family": family}, "diamond_version": "diamond version 2.2.8", "options": ["--ultra-sensitive"], "hits": 0}


class TestTheEffectorPopulation:
    def test_the_kind_of_a_protein_is_read_from_the_pathogens_of_its_effector_claims(self):
        kind = lambda *claims: cal.effector_kind(phi_ref(*claims)["interactions"])  # noqa: E731
        assert kind(("Pezizomycotina", "A", EFFECTOR)) == ("pezizomycotina", ["Pezizomycotina"])
        assert kind(("other Fungi", "A", EFFECTOR)) == ("other_fungi", ["other Fungi"])
        assert kind(("other Fungi", "A", EFFECTOR), ("Pezizomycotina", "B", EFFECTOR)) == ("pezizomycotina", ["Pezizomycotina", "other Fungi"])  # a fungus and a Pezizomycotina: Pezizomycotina
        assert kind(("Bacteria", "A", EFFECTOR)) == ("bacteria", ["Bacteria"]) and kind(("other Eukaryota", "A", EFFECTOR))[0] == "other_eukaryota" and kind(("not_assessed", "A", EFFECTOR))[0] == "not_assessed"
        assert kind(("Bacteria", "A", EFFECTOR), ("Pezizomycotina", "B", EFFECTOR)) == ("mixed", ["Bacteria", "Pezizomycotina"])  # which kingdom the sequence is from cannot be read
        assert kind(("Pezizomycotina", "A", "reduced virulence"), ("Pezizomycotina", "A", "unaffected pathogenicity")) is None  # no effector claim, no population
        assert kind(("Bacteria", "A", "reduced virulence"), ("Pezizomycotina", "B", "  Effector (plant avirulence determinant) ")) == ("pezizomycotina", ["Pezizomycotina"])  # only the effector claims are read; case and spacing as the annotator reads them

    def test_the_population_is_the_fungal_effector_proteins_one_item_a_distinct_sequence_and_everything_left_out_is_counted(self, script):
        refs, sequences = synthetic_phibase()
        population = script.effector_population(refs, sequences, lambda taxid: "Ascomycota / Sordariomycetes")
        assert population["claims"]["proteins"] == 8 and population["claims"]["by_kind"] == {"bacteria": 1, "mixed": 1, "oomycota": 1, "other_fungi": 2, "pezizomycotina": 3}  # P4 has no effector claim
        items = {item["accessions"][0]: item for item in population["items"]}
        assert list(items) == ["P1", "P3", "P7", "P8"]  # the accessions that share a sequence (P1, P2) are one item, in the order of the first accession
        assert items["P1"]["accessions"] == ["P1", "P2"] and items["P1"]["pezizomycotina"] is True and items["P1"]["species"] == ["Fusarium oxysporum", "Fusarium oxysporum f. sp. lycopersici"]
        assert items["P3"]["pezizomycotina"] is False and items["P3"]["left_out"] is None and items["P1"]["lineage"] == ["Ascomycota / Sordariomycetes"]
        assert "X" in items["P7"]["left_out"] and items["P8"]["left_out"] == "no sequence in the installed PHI-base"  # never silently dropped: kept as items, with the reason
        assert {entry["accession"]: entry["kind"] for entry in population["excluded"]} == {"P5": "bacteria", "P6": "mixed", "P9": "oomycota"}

    def test_the_carrier_writes_one_coding_sequence_for_a_protein_that_translates_back_to_it(self, script, tmp_path):
        from Bio import SeqIO
        from Bio.Seq import Seq

        every_residue = "".join(sorted(script.STANDARD_RESIDUES))
        assert len(every_residue) == 20 and str(Seq(script.back_translate(every_residue)).translate(table=1)) == every_residue + "*"
        proteins = {f"EFFPOP_{i:05d}": sequence for i, sequence in enumerate(PROTEINS.values(), start=1)}
        path = script.write_carrier(proteins, tmp_path / "genome")
        records = list(SeqIO.parse(path, "genbank"))
        assert [record.id for record in records] == list(proteins) and path.name == script.CARRIER_FILE
        for record in records:
            (cds,) = [feature for feature in record.features if feature.type == "CDS"]
            assert str(record.seq.translate(table=1, to_stop=True)) == cds.qualifiers["translation"][0] == proteins[record.id]
            assert str(record.seq.translate(table=1))[:-1] == proteins[record.id] and len(record.seq) == 3 * len(proteins[record.id]) + 3  # the whole record is the one coding sequence and its stop
            assert set(cds.qualifiers) == {"locus_tag", "codon_start", "transl_table", "translation"}  # no name, product or note: nothing but the protein reaches an annotator
        with pytest.raises(ValueError, match="no codon for residue.*X"):
            script.back_translate("MKX")
        assert script.back_translate("MKW") == "ATGAAATGGTAA" and script.back_translate("") == "TAA"

    def test_the_pipeline_takes_the_carrier_for_a_genome_and_puts_every_protein_in_the_scope(self, script, tmp_path):
        """The carrier consolidated with the every-gene switch (no detector has run, so no BGC) and read by BGC Annotate: every protein is a gene of the scope with the translation the carrier was made from."""
        from test_a_bgc_needs_a_detector import OPTIONS

        from funsuite_bgc_np.bgc_annotate import load_scope, run_bgc_annotate
        from funsuite_bgc_np.bgc_annotate.context_ingest import ContextIngest
        from funsuite_bgc_np.consolidation import consolidate_sample
        from funsuite_bgc_np.step_reports import BGC_ANNOTATE_REPORT, BGC_MINING_REPORT

        proteins = {f"EFFPOP_{i:05d}": sequence for i, sequence in enumerate(PROTEINS.values(), start=1)}
        script.write_carrier(proteins, tmp_path / "genome")
        (tmp_path / "tree").mkdir()
        report = consolidate_sample(sample_dir=tmp_path / "tree", assembly_path=tmp_path / "genome", every_gene=True, **OPTIONS)
        assert report.bgcs == [] and {gene.locus_tag for gene in report.genes_outside_bgcs or []} == set(proteins)
        scope = load_scope(tmp_path / "tree" / BGC_MINING_REPORT)
        assert scope.over_every_gene and set(scope.genes) == set(proteins) and scope.genes_outside_bgcs == len(proteins) and scope.description()["genes_without_usable_translation"] == []
        assert {scope.proteins[gene.seq_key].translation for gene in scope.genes.values()} == set(proteins.values())
        annotated = run_bgc_annotate(scope, tmp_path / "tree" / BGC_ANNOTATE_REPORT, [ContextIngest()], cpus=2)
        assert {gene.locus_tag for gene in annotated.genes} == set(proteins) and annotated.metadata["scope"]["every_gene"]["genes"] == len(proteins)

    def test_the_commands_are_options_funsuite_parses_and_the_limit_is_one_the_every_gene_scope_accepts(self, script):
        import shlex

        from funsuite_bgc_np.bgc_annotate import resolve_annotators
        from funsuite_bgc_np.bgc_annotate.runner import EVERY_GENE_TIMEOUT_MIN
        from funsuite_bgc_np.cli import build_parser

        consolidate, annotate = [build_parser().parse_args(shlex.split(command)[1:]) for command in script.host_commands("/data/x", script.POPULATION_ANNOTATORS)]
        assert consolidate.command == "consolidate" and consolidate.every_gene and consolidate.sample_dir == "/data/x/tree" and consolidate.assembly == "/data/x/genome"
        assert annotate.command == "bgc-annotate" and annotate.timeout_min == script.POPULATION_TIMEOUT_MIN > EVERY_GENE_TIMEOUT_MIN - 1
        assert {a.name for a in resolve_annotators(annotate.annotators.split(","))} == set(script.POPULATION_ANNOTATORS)  # the three a secretion class needs, and not PHI-base's search

    def test_the_cost_is_the_measured_figures_scaled_to_the_proteins(self, script):
        thousand = script.scaled_cost(1000)
        assert thousand["DeepTMHMM2 (CPU)"] == pytest.approx(6.67, abs=0.01) and thousand["DeepTMHMM2 (wall)"] == pytest.approx(1.75, abs=0.01)
        assert script.scaled_cost(0) == {name: 0.0 for name in script.MEASURED_PER_PROTEIN_SECONDS}

    def test_the_manifest_names_what_the_population_is_where_it_came_from_and_how_redundant_it_is(self, script, tmp_path):
        refs, sequences = synthetic_phibase()
        population = script.effector_population(refs, sequences, lambda taxid: "Ascomycota / Sordariomycetes")
        carried = [item for item in population["items"] if not item["left_out"]]  # P1+P2 and P3
        searched = fake_search(2, [0, 1], [0, 0])  # the two are one family
        script.label_items(population["items"], searched)
        carrier = script.write_carrier({item["locus_tag"]: item["sequence"] for item in carried}, tmp_path / "genome")
        manifest = script.build_manifest(population, searched, carrier, {"release": "4.19"})
        assert manifest["kind"] == "effector_population" and manifest["phibase"] == {"release": "4.19"} and manifest["carrier"]["sha256"] == script.sha256_of(carrier) and manifest["carrier"]["records"] == 2
        assert manifest["population"]["fungi"] == {"accessions": 5, "distinct_sequences": 4, "carried": 2, "left_out": 2, "near_identical_clusters": 2, "family_clusters": 1}
        assert manifest["population"]["pezizomycotina"]["accessions"] == 3 and manifest["population"]["pezizomycotina"]["distinct_sequences"] == 2 and len(manifest["population"]["left_out"]) == 2
        assert manifest["not_fungal"]["proteins"] == 3 and [entry["accession"] for entry in manifest["not_fungal"]["mixed"]] == ["P6"]
        assert manifest["redundancy"]["family"]["clusters"] == 1 and manifest["redundancy"]["family"]["largest"] == 2 and manifest["redundancy"]["near_identical"]["singletons"] == 2
        assert [protein["locus_tag"] for protein in manifest["proteins"]] == ["EFFPOP_00001", "EFFPOP_00002"] and manifest["proteins"][0]["length"] == len(PROTEINS["A"])
        assert "sequence" not in json.dumps(manifest["proteins"]) and str(tmp_path) not in json.dumps(manifest)  # the carrier holds the sequences; the manifest names no path

    @pytest.mark.integration
    def test_the_clusters_are_diamonds_and_the_near_copy_joins_at_both_points(self, script, tmp_path):
        """Five proteins searched by the real DIAMOND: a protein and its copy with two substitutions are one near-identical cluster, a homologue at about 60 % is in the family cluster only, a stranger alone."""
        import random

        from funsuite_bgc_np import phibase_db as pdb

        try:
            pdb.diamond_binary()
        except RuntimeError as exc:
            pytest.skip(str(exc)[:120])
        rng = random.Random(7)
        residues = sorted(script.STANDARD_RESIDUES)
        base = "".join(rng.choice(residues) for _ in range(160))
        near = base[:20] + ("A" if base[20] != "A" else "C") + base[21:90] + ("A" if base[90] != "A" else "C") + base[91:]
        homologue = "".join(c if rng.random() < 0.62 else rng.choice(residues) for c in base)
        sequences = {"base": base, "near": near, "homologue": homologue, "stranger": "".join(rng.choice(residues) for _ in range(170))}
        found = script.cluster_items(sequences, tmp_path, 1)
        near_labels, family_labels = list(found["labels"]["near_identical"]), list(found["labels"]["family"])
        assert near_labels[0] == near_labels[1] != near_labels[2] and near_labels[3] not in near_labels[:3]
        assert family_labels[0] == family_labels[1] == family_labels[2] != family_labels[3]


class TestMeasurementFourOnTheEffectorPopulation:
    """The stratum (``cal.secretome_effector_population``) and its reading of a tree (``cmd_m4 --population``)."""

    @staticmethod
    def rows(spec: list[tuple[str | None, bool, int]]) -> list[dict]:
        return [{"gene": f"g{i}", "secretion_class": klass, "pezizomycotina": pezizo, "cluster": cluster} for i, (klass, pezizo, cluster) in enumerate(spec)]

    def test_each_scope_is_counted_by_sequence_and_by_cluster_and_the_clusters_are_the_primary(self):
        # 6 sequences in 4 clusters: cluster 0 (two Pezizomycotina, one fails, one passes), cluster 1 (one fails), cluster 2 (other fungus, passes), cluster 3 (other fungus, not assessed)
        rows = self.rows([("classical", True, 0), ("not_secreted", True, 0), ("sp_retained", True, 1), ("classical", False, 2), (None, False, 3), ("not_secreted", False, 2)])
        out = cal.secretome_effector_population(rows, passing_classes=["classical"])
        assert out["primary"] == {"scope": "fungi", "view": "clusters"} and tuple(out["scopes"]) == cal.POPULATION_SCOPES and cal.PRIMARY_VIEW == cal.VIEW_CLUSTERS
        fungi, pezizo = out["scopes"]["fungi"], out["scopes"]["pezizomycotina"]
        assert fungi["proteins"] == 6 and (fungi["distinct_sequences"]["assessed"], fungi["distinct_sequences"]["not_assessed"], fungi["distinct_sequences"]["fail_the_gate"]) == (5, 1, 3)
        assert fungi["distinct_sequences"]["by_secretion_class"] == {"classical": 2, "not_secreted": 2, "sp_retained": 1}
        # clusters: 0 fails by one half, 1 fails, 2 fails by one half (classical + not_secreted), 3 is not assessed: 2 of 3 assessed clusters... (0.5 + 1 + 0.5) / 3
        assert (fungi["clusters"]["clusters"], fungi["clusters"]["assessed"], fungi["clusters"]["not_assessed"], fungi["clusters"]["fail_the_gate"], fungi["clusters"]["mixed_clusters"]) == (4, 3, 1, 2.0, 2)
        assert pezizo["proteins"] == 3 and (pezizo["clusters"]["clusters"], pezizo["clusters"]["fail_the_gate"], pezizo["clusters"]["mixed_clusters"]) == (2, 1.5, 1)
        assert "Jones et al. 2021" in out["literature_value"] and out["passing_classes"] == ["classical"]

    def test_the_30_item_rule_holds_each_view_of_each_scope_and_a_cell_under_it_prints_no_number(self):
        # 30 Pezizomycotina sequences in 29 clusters (two share one) and 10 other fungi in 10: sequences reach 30, clusters do not
        spec = [("not_secreted" if i % 3 == 0 else "classical", True, min(i, 28)) for i in range(30)] + [("classical", False, 100 + i) for i in range(10)]
        out = cal.secretome_effector_population(self.rows(spec), passing_classes=["classical"])["scopes"]
        sequences, clusters = out["pezizomycotina"]["distinct_sequences"]["rate"], out["pezizomycotina"]["clusters"]["rate"]
        assert sequences["status"] == "assessed" and sequences["n"] == 30 and sequences["fraction_failing"] == pytest.approx(0.3333, abs=1e-4) and len(sequences["wilson95"]) == 2
        assert clusters["status"] == "not_assessed" and clusters["n"] == 29 and clusters["text"] == "not assessed at this depth" and "fraction_failing" not in clusters and "wilson95" not in clusters
        assert out["fungi"]["clusters"]["rate"]["status"] == "assessed" and out["fungi"]["clusters"]["rate"]["n"] == 39

    def test_a_cluster_is_one_item_so_redundancy_narrows_nothing(self):
        """Thirty identical-outcome sequences of one cluster are one item, not thirty: the interval is of the clusters."""
        spec = [("not_secreted", True, 0)] * 30 + [("classical", True, 1 + i) for i in range(29)]
        out = cal.secretome_effector_population(self.rows(spec), passing_classes=["classical"])["scopes"]["fungi"]
        assert out["distinct_sequences"]["rate"]["n"] == 59 and out["clusters"]["rate"]["n"] == 30
        assert out["distinct_sequences"]["rate"]["fraction_failing"] == pytest.approx(30 / 59, abs=1e-4) and out["clusters"]["rate"]["fraction_failing"] == pytest.approx(1 / 30, abs=1e-4)
        low, high = out["clusters"]["rate"]["wilson95"]
        assert (low, high) == tuple(round(v, 4) for v in cal.wilson_interval(1, 30))

    def test_a_row_with_no_cluster_is_its_own(self):
        out = cal.secretome_effector_population([{"gene": "a", "secretion_class": "classical"}, {"gene": "b", "secretion_class": "not_secreted"}], passing_classes=["classical"])["scopes"]["fungi"]
        assert out["clusters"]["clusters"] == 2 and out["clusters"]["fail_the_gate"] == 1.0

    # ----------------------------------------------------------------------- the script

    def tree(self, root: Path, classes: dict[str, str | None], every_gene: dict | None = None, **kwargs) -> Path:
        """A BGC Annotate tree of a carrier: the gene table and the report, and no PHI-base table (the carrier is annotated without PHI-base's search)."""
        genes = [(tag, klass or "", "none", "") for tag, klass in classes.items()]
        tree = TestTheScript().tree(root, genes=genes, **kwargs)
        (tree / "d_step2_bgc_annotate" / "evidence" / "phibase.tsv").unlink()
        report = tree / "d_step2_bgc_annotate" / "bgc_annotate.json"
        data = json.loads(report.read_text(encoding="utf-8"))
        data["metadata"]["scope"]["every_gene"] = {"sequences": 4, "length_bp": 3 * sum(len(p) + 1 for p in list(PROTEINS.values())[:4]), "genes": len(genes)} | (every_gene or {})  # the carrier of manifest() below
        report.write_text(json.dumps(data), encoding="utf-8")
        return tree

    def manifest(self, script, folder: Path) -> tuple[Path, dict[str, str | None]]:
        """The manifest of a carrier of four proteins (three Pezizomycotina in two clusters, one other fungus), with the classes a tree would give them."""
        refs = {f"Q{i}": phi_ref(("Pezizomycotina" if i <= 3 else "other Fungi", "S", EFFECTOR)) for i in range(1, 5)}
        population = script.effector_population(refs, dict(zip(refs, list(PROTEINS.values())[:4], strict=True)), lambda taxid: "Ascomycota / Sordariomycetes")
        searched = fake_search(4, [0, 1, 2, 3], [0, 0, 1, 2])
        script.label_items(population["items"], searched)
        carrier = script.write_carrier({item["locus_tag"]: item["sequence"] for item in population["items"]}, folder / "genome")
        path = folder / script.POPULATION_FILE
        path.write_text(json.dumps(script.build_manifest(population, searched, carrier, {"release": "4.19", "release_tag": "PHIbase_release_v4.19"})), encoding="utf-8")
        return path, {"EFFPOP_00001": "classical", "EFFPOP_00002": "not_secreted", "EFFPOP_00003": "classical", "EFFPOP_00004": "sp_retained"}

    def namespace(self, **kwargs):
        import argparse

        return argparse.Namespace(**{"tree": None, "min_identity": 0.95, "min_coverage": 0.9, "passing_classes": ["classical"], "write_record": False, **kwargs})

    def test_the_trees_of_the_carrier_are_read_by_the_manifest_and_the_genome_strata_are_unchanged(self, script, tmp_path, capsys):
        manifest, classes = self.manifest(script, tmp_path / "carrier")
        genome = TestTheScript().tree(tmp_path / "genomes", genome="G1")
        assert script.cmd_m4(self.namespace(tree=[genome])) == 0
        without = json.loads(capsys.readouterr().out)
        assert set(without) == {"host_contexts", "passing_classes", "literature_value"}  # no population asked: not one key more
        assert script.cmd_m4(self.namespace(tree=[genome], population=manifest, population_tree=self.tree(tmp_path / "carrier-trees", classes, genome="carrier"))) == 0
        with_population = json.loads(capsys.readouterr().out)
        assert set(with_population) == set(without) | {"effector_population"}
        assert {key: with_population[key] for key in without} == without  # the genome strata are what they were, to the letter
        population = with_population["effector_population"]
        fungi, pezizo = population["scopes"]["fungi"], population["scopes"]["pezizomycotina"]
        assert fungi["proteins"] == 4 and fungi["distinct_sequences"]["fail_the_gate"] == 2 and fungi["clusters"]["clusters"] == 3 and pezizo["proteins"] == 3 and pezizo["distinct_sequences"]["fail_the_gate"] == 1
        assert fungi["distinct_sequences"]["rate"]["status"] == "not_assessed" and population["population"]["fungi"]["carried"] == 4  # four proteins: under the minimum, no rate
        assert "NEVER the per-genome penalty" in population["what_it_is"] and "not a random sample" in population["what_it_is"]

    def test_the_population_alone_is_a_record_that_says_what_it_is_and_names_no_path(self, script, tmp_path, monkeypatch, capsys):
        monkeypatch.setattr(script, "REPO_RESOURCES", tmp_path / "resources")
        manifest, classes = self.manifest(script, tmp_path / "carrier")
        tree = self.tree(tmp_path / "carrier-trees", classes, genome="carrier")
        assert script.cmd_m4(self.namespace(population=manifest, population_tree=tree, write_record=True)) == 0
        assert json.loads(capsys.readouterr().out.split("record written")[0])["host_contexts"] == {}
        text = (tmp_path / "resources" / cal.RECORD_FILES[cal.M4]).read_text(encoding="utf-8")
        record = cal.parse_record(text, cal.M4)  # a record the package reads, with the layout every measurement has
        source = record["source"]
        assert source["trees"] == [] and source["effector_population"]["manifest_sha256"] == script.sha256_of(manifest) and source["effector_population"]["phibase"]["release"] == "4.19"
        assert source["effector_population"]["tree"]["genome"] == "carrier" and set(source["effector_population"]["tree"]) >= {"genes_table_sha256", "report_sha256", "localization_tool_runs"}
        assert "phibase_table_sha256" not in source["effector_population"]["tree"] and str(tmp_path) not in text
        criterion = record["criterion"]["effector_population"]
        assert criterion["primary"] == {"scope": "fungi", "view": "clusters"} and set(criterion["scopes"]) == set(cal.POPULATION_SCOPES) and set(criterion["views"]) == set(cal.POPULATION_VIEWS)
        assert "protein set and never the per-genome penalty" in criterion["text"] and record["title"].startswith("The secretome recall penalty: PHI-base's own fungal effector proteins that fail")

    def test_a_record_of_genomes_and_the_population_keeps_both_titles_and_sources(self, script, tmp_path, monkeypatch, capsys):
        monkeypatch.setattr(script, "REPO_RESOURCES", tmp_path / "resources")
        manifest, classes = self.manifest(script, tmp_path / "carrier")
        args = self.namespace(tree=[TestTheScript().tree(tmp_path / "genomes", genome="G1")], population=manifest, population_tree=self.tree(tmp_path / "carrier-trees", classes, genome="carrier"), write_record=True)
        assert script.cmd_m4(args) == 0
        capsys.readouterr()
        record = cal.parse_record((tmp_path / "resources" / cal.RECORD_FILES[cal.M4]).read_text(encoding="utf-8"), cal.M4)
        assert [tree["genome"] for tree in record["source"]["trees"]] == ["G1"] and "effector_population" in record["source"] and "and the reference proteins of the benchmark genomes" in record["title"]
        assert set(record["criterion"]["strata"]) == set(cal.STRATA)  # the genome strata are described as before

    def test_a_tree_that_is_not_the_carriers_is_refused_naming_what_differs(self, script, tmp_path):
        manifest, classes = self.manifest(script, tmp_path / "carrier")
        short = dict(list(classes.items())[:3]) | {"stray_gene": "classical"}
        with pytest.raises(cal.CalibrationError, match=r"not the tree of the carrier.*1 of its 4 proteins have no gene.*EFFPOP_00004.*1 genes of the tree are no protein.*stray_gene"):
            script.cmd_m4(self.namespace(population=manifest, population_tree=self.tree(tmp_path / "t", short, genome="short")))

    def test_a_tree_made_from_another_carrier_is_refused_by_what_its_report_records(self, script, tmp_path):
        manifest, classes = self.manifest(script, tmp_path / "carrier")
        other = self.tree(tmp_path / "t", classes, genome="old", every_gene={"length_bp": 1234})  # the same genes, a carrier of another length
        with pytest.raises(cal.CalibrationError, match=r"records 4 sequences of 1234 bp.*has 4 of \d+ bp.*another carrier"):
            script.cmd_m4(self.namespace(population=manifest, population_tree=other))
        assert json.loads(manifest.read_text(encoding="utf-8"))["carrier"]["base_pairs"] == 3 * sum(len(p) + 1 for p in list(PROTEINS.values())[:4])

    @pytest.mark.parametrize("missing", ["population", "population_tree"])
    def test_the_population_and_its_tree_go_together_and_one_of_the_two_inputs_is_needed(self, script, tmp_path, missing):
        manifest, classes = self.manifest(script, tmp_path / "carrier")
        given = {"population": manifest, "population_tree": self.tree(tmp_path / "t", classes, genome="carrier")}
        with pytest.raises(cal.CalibrationError, match="go together"):
            script.cmd_m4(self.namespace(**{key: value for key, value in given.items() if key != missing}))
        with pytest.raises(cal.CalibrationError, match="give a genome tree"):
            script.cmd_m4(self.namespace())

    def test_the_tree_of_the_carrier_is_refused_when_no_gene_could_be_classical_and_a_manifest_that_is_none_is_refused(self, script, tmp_path):
        manifest, classes = self.manifest(script, tmp_path / "carrier")
        no_deeptmhmm2 = self.tree(tmp_path / "a", classes, genome="a", localization={"SignalP": "done", "DeepLoc": "done", "DeepTMHMM2": "not_requested", "Phobius": "not_requested"})
        with pytest.raises(cal.CalibrationError, match="DeepTMHMM2 or Phobius"):
            script.cmd_m4(self.namespace(population=manifest, population_tree=no_deeptmhmm2))
        with pytest.raises(cal.CalibrationError, match="not one gene of the tree has the secretion class classical"):
            script.cmd_m4(self.namespace(population=manifest, population_tree=self.tree(tmp_path / "b", {tag: "not_secreted" for tag in classes}, genome="b")))
        other = tmp_path / "other.json"
        other.write_text(json.dumps({"format": "1", "kind": "something else"}), encoding="utf-8")
        with pytest.raises(cal.CalibrationError, match="is not an effector population"):
            script.cmd_m4(self.namespace(population=other, population_tree=self.tree(tmp_path / "c", classes, genome="c")))

    def test_a_missing_file_of_the_carriers_tree_names_the_two_files_to_copy_back(self, script, tmp_path):
        tree = self.tree(tmp_path / "t", {"g": "classical"}, genome="carrier")
        assert script.read_tree(tree, phibase=False).phibase == []  # no PHI-base table, none needed
        with pytest.raises(cal.CalibrationError, match=r"phibase\.tsv.*copy the three files"):
            script.read_tree(tree)
        (tree / "d_step2_bgc_annotate" / "bgc_annotate.json").unlink()
        with pytest.raises(cal.CalibrationError, match=r"bgc_annotate\.json.*copy the two files of the tree back from the host \(fungi_bgc_annotated_genes\.tsv, bgc_annotate\.json\)"):
            script.read_tree(tree, phibase=False)


# --------------------------------------------------------------------------- the records


def record1():
    return cal.load_record(cal.M1)


def record2():
    return cal.load_record(cal.M2)


def record3():
    return cal.load_record(cal.M3)


class TestTheRecords:
    def test_measurements_one_one_b_two_and_three_have_records_and_four_and_five_do_not_yet(self):
        found = cal.recorded_measurements()
        assert sorted(found) == ["1", "1b", "2", "3"], "a record of measurement 4 or 5 appeared: record it in policies.P19.release_gate.measurements and update this test"
        for m, entry in found.items():
            record = cal.load_record(m)
            assert record["measured_on"] == entry["date"] == {"1": "2026-11-20", "1b": "2026-11-20", "2": "2026-11-05", "3": "2026-11-07"}[m] and record["script"] == "tests/benchmark/virulence_calibration.py"
            assert entry["source"] == f"resources/virulence/{cal.RECORD_FILES[m]}" and re.fullmatch(r"[0-9a-f]{64}", entry["record_sha256"])
        assert cal.load_record(cal.M4) is None and cal.record_sha256(cal.M5) is None

    def test_a_record_with_a_wrong_layout_is_refused(self):
        good = cal.record_bytes(cal.M1)
        assert cal.parse_record(good, cal.M1)["measurement"] == "1"
        with pytest.raises(cal.CalibrationError, match="not JSON"):
            cal.parse_record(b"{", cal.M1)
        for key, value in (("format", "2"), ("method", "funsuite-heuristic:other"), ("measurement", "2")):
            bad = json.loads(good)
            bad[key] = value
            with pytest.raises(cal.CalibrationError):
                cal.parse_record(json.dumps(bad), cal.M1)
        bad = json.loads(good)
        del bad["criterion"]
        with pytest.raises(cal.CalibrationError, match="no criterion"):
            cal.parse_record(json.dumps(bad), cal.M1)

    def test_measurement_one_the_defaults_hold_exactly_the_floors_the_rule_chose_on_the_records_own_grid(self):
        record = record1()
        defaults = TOOL_DEFAULTS["bgc_annotate"]["phibase"]
        assert cal.rechoose_phibase(record) == cal.floors_table_from_record(record)
        assert defaults["floors"] == cal.adopted_floors_table(record, cal.load_record(cal.M1B)), "the defaults hold measurement 1's floors, with 1b's for the tracks the policies say it decides"
        assert defaults["measurement"] == {"id": "1", "measured_on": record["measured_on"], "record": f"resources/virulence/{cal.RECORD_FILES[cal.M1]}"}
        PhibaseRules.from_defaults()  # and the table is complete and coherent
        assert record["criterion"]["e2_target"] == cal.E2_TARGET and record["criterion"]["e3_target"] == cal.E3_TARGET and record["criterion"]["min_queries"] == cal.MIN_QUERIES

    def test_measurement_one_every_stratum_is_in_the_record_with_its_grid_and_the_choice_is_reproducible_from_it(self):
        record = record1()
        keys = {cal.stratum_key(s["track"], s["class"], s["relation"]) for s in record["strata"]}
        assert keys == {cal.stratum_key(t, c, r) for t in cal.TRACKS for c in cal.CLASSES for r in cal.RELATIONS} and len(record["strata"]) == 24
        for stratum in record["strata"]:
            assert len(stratum["grid"]["n"]) == len(stratum["grid"]["k"]) == 490
            assert all(k <= n for n, k in zip(stratum["grid"]["n"], stratum["grid"]["k"], strict=True))
            choice = record["chosen"][stratum["track"]][stratum["class"]][stratum["relation"]]
            for level in ("e2", "e3"):
                floors = choice[level]["floors"]
                if floors is None:
                    assert choice[level]["reason"], "a level with no floor says why"
                    continue
                # the point is on the grid, called at least min_queries queries and its lower bounds reach the bar
                cell = {f: (n, k) for f, n, k in zip(cal.grid_floors(), stratum["grid"]["n"], stratum["grid"]["k"], strict=True)}[cal.floors_from_dict(floors)]
                assert cell[0] >= cal.MIN_QUERIES and cal.wilson_lower(cell[1], cell[0]) >= choice[level]["bar"] - 1e-4
                assert choice[level]["bootstrap_lower"] >= choice[level]["bar"] - 1e-4

    def test_measurement_one_says_what_it_found_on_the_plant_and_animal_tracks(self):
        """The findings the docs and the defaults state, from the record: nothing is reliable on the animal track, no tested negative is, E2 is reached only for a copy of the
        query and for a reference outside Pezizomycotina, and the coverage and bit score floors are the search's own."""
        chosen = record1()["chosen"]
        assert all(chosen["animal"][k][r][lv]["floors"] is None for k in cal.CLASSES for r in cal.RELATIONS for lv in ("e2", "e3"))
        assert all(chosen["plant"]["negative"][r][lv]["floors"] is None for r in cal.RELATIONS for lv in ("e2", "e3"))
        e2 = {(k, r) for k in ("strong", "weak") for r in cal.RELATIONS if chosen["plant"][k][r]["e2"]["floors"] is not None}
        assert e2 == {("strong", "outside_pezizomycotina"), ("strong", "near_identical"), ("weak", "outside_pezizomycotina")}
        for track in chosen.values():
            for klass in track.values():
                for relation in klass.values():
                    for level in ("e2", "e3"):
                        if relation[level]["floors"]:
                            assert relation[level]["floors"]["coverage"] == 0.5 and relation[level]["floors"]["bitscore"] == 0.0

    def test_measurement_one_kept_the_hold_out_and_the_near_identical_stratum_apart(self):
        record = record1()
        diamond = record["source"]["diamond"]
        assert "--max-target-seqs" in diamond["options"] and diamond["kept_targets"] == 25 and ">= 95" in diamond["hold_out"]
        for track in cal.TRACKS:
            gold = record["gold"]["tracks"][track]
            assert gold["hits_dropped_self"] >= gold["queries"] * 0.9  # every query finds itself and it is dropped
            assert gold["positive"] + gold["negative"] == gold["queries"] and gold["hits_at_or_above_hold_out_identity_measured_apart"] > 0
        assert record["gold"]["tracks"]["animal"]["mammalian_host"]["queries"] == 255  # T678: 258 mammalian-host proteins, 255 with a virulence-relevant label

    def test_measurement_two_the_classifier_choice_is_the_rule_on_the_records_own_proteins(self):
        record = record2()
        columns = record["proteins"]["columns"]
        rows = [dict(zip(columns, row, strict=True)) for row in record["proteins"]["rows"]]
        assert len(rows) == record["gold"]["positives"] + record["gold"]["negatives"] == 1531
        assert sum(r["label"] for r in rows) == record["gold"]["positives"] and len({r["accession"] for r in rows}) == len(rows)
        held = [r for r in rows if r["overlap"] != "identical_or_near"]
        choice = cal.choose_classifier([r["score"] for r in held], [r["label"] for r in held], cap="E4")
        assert choice.record() == record["classifier_choice"] and record["classifier_choice"]["level"] == "E4"
        # the evaluation is the one the record's proteins give, and it never reports accuracy
        evaluated = cal.evaluate_scores({r["accession"]: r["score"] for r in rows}, {r["accession"]: r["label"] for r in rows}, threshold=0.5)
        assert evaluated == record["evaluation"]["all"] and "accuracy" not in json.dumps(record)
        assert record["evaluation"]["identical_or_near_training"]["pr_auc_average_precision"] > record["evaluation"]["held_out_not_identical_or_near"]["pr_auc_average_precision"]
        assert {r["overlap"] for r in rows} == {"identical_or_near", "homologous", "none"} and all(isinstance(r["in_effectorp_validation_set"], bool) for r in rows)

    def test_measurement_two_the_fungal_mode_was_run_on_the_same_proteins_and_the_cap_stands_in_both(self):
        """T710 item 2: the annotator keeps the default mode; ``-f`` is in the record for the comparison, with the rule applied to it."""
        record = record2()
        fungal = record["fungal_mode"]
        assert fungal["command"][-1] == "-f" and set(fungal["evaluation"]) >= {"all", "held_out_not_identical_or_near"}
        assert fungal["classifier_choice"]["level"] == "E4" and fungal["classifier_choice"]["reason"].startswith("cap_stands")
        assert fungal["evaluation"]["all"]["proteins"] == record["evaluation"]["all"]["proteins"] and TOOL_DEFAULTS["effectorp"]["fungal_mode"] is False
        assert "score_check" in record["source"]["effectorp"] and "0.001" in record["source"]["effectorp"]["score_check"]

    def test_measurement_two_the_policies_hold_the_constant_the_record_chose(self):
        rule = rc.load_resources().virulence
        constant = rule.calibration["effector_prediction"]["plant"]
        record = record2()
        assert (constant.level, constant.min_score, constant.measured, constant.source) == (record["classifier_choice"]["level"], record["classifier_choice"]["min_score"], record["measured_on"], f"resources/virulence/{cal.RECORD_FILES[cal.M2]}")
        assert rule.calibration["effector_prediction"]["animal"] is None, "EffectorP's positive class does not occur on the animal track"

    def test_measurement_three_the_classifier_choice_is_the_rule_on_the_records_own_proteins(self):
        """The rule of measurement 2 applied to the proteins not identical or near to FunVFPred's training set, which are the record's own rows: the cap (E5) stands, and the record says why."""
        record = record3()
        columns = record["proteins"]["columns"]
        rows = [dict(zip(columns, row, strict=True)) for row in record["proteins"]["rows"]]
        assert len(rows) == record["gold"]["proteins"] == record["gold"]["positives"] + record["gold"]["negatives"] == 206 and record["gold"]["unscored"] == 0
        assert sum(r["label"] for r in rows) == record["gold"]["positives"] == 159 and len({r["accession"] for r in rows}) == len(rows)
        held = [r for r in rows if r["overlap"] != "identical_or_near"]
        choice = cal.choose_classifier([r["score"] for r in held], [r["label"] for r in held], cap="E5")
        assert choice.record() == record["classifier_choice"]
        assert record["classifier_choice"]["level"] == "E5" and record["classifier_choice"]["min_score"] is None and record["classifier_choice"]["reason"].startswith("cap_stands")
        assert record["criterion"]["cap"] == "E5" and record["criterion"]["e3_target"] == cal.target_e3() and record["criterion"]["min_queries"] == cal.MIN_QUERIES
        # the prior of this set (0.77) is above the 0.75 target and decides the bar; the cap stands without it too, so the result does not rest on that judgement call
        prevalence = sum(r["label"] for r in rows) / len(rows)
        assert prevalence > cal.target_e3() and record["classifier_choice"]["bar"] == pytest.approx(round(prevalence, 4), abs=1e-4)
        best = max(
            cal.wilson_lower(p["tp"], p["tp"] + p["fp"])
            for p in cal.pr_points([r["score"] for r in held], [r["label"] for r in held])
            if p["tp"] + p["fp"] >= cal.MIN_QUERIES
        )
        assert best < cal.target_e3(), "even against the 0.75 target alone no threshold reaches the bar"

    def test_measurement_three_declares_the_training_overlap_of_every_protein_and_never_reports_accuracy(self):
        record = record3()
        columns = record["proteins"]["columns"]
        rows = [dict(zip(columns, row, strict=True)) for row in record["proteins"]["rows"]]
        assert {r["overlap"] for r in rows} <= {"identical_or_near", "homologous", "none"} and all(r["overlap"] is not None for r in rows)
        assert {k: v for k, v in record["gold"]["training_overlap_counts"].items()} == {
            f"{stratum}/{label}": sum(1 for r in rows if r["overlap"] == stratum and ("positive" if r["label"] else "negative") == label)
            for stratum in ("homologous", "none", "identical_or_near")
            for label in ("positive", "negative")
            if any(r["overlap"] == stratum and ("positive" if r["label"] else "negative") == label for r in rows)
        }
        # a protein "identical or near" a training protein is a protein of its set: the best hit says which, and no hit is claimed for a protein with none
        assert all((r["training_protein"] is None) == (r["identity_percent"] is None) for r in rows)
        for r in rows:
            if r["overlap"] == "identical_or_near":
                assert r["identity_percent"] >= 95.0 and r["coverage_of_shorter"] >= 0.90
            elif r["overlap"] == "homologous":
                assert 40.0 <= r["identity_percent"] and r["coverage_of_shorter"] >= 0.60
        strata = record["evaluation"]
        assert set(strata) == {"all", "held_out_not_identical_or_near", "unseen_no_homolog", "homologous_to_training", "identical_or_near_training"}
        assert strata["identical_or_near_training"]["proteins"] == sum(1 for r in rows if r["overlap"] == "identical_or_near")
        # the evaluation is the one the record's proteins give, at the forest's own call, and it never reports accuracy
        evaluated = cal.evaluate_scores({r["accession"]: r["score"] for r in rows}, {r["accession"]: r["label"] for r in rows}, threshold=0.500001)
        # (the paper's own accuracy and the forest's validation accuracy are in source.funvfpred as provenance, quoted from the tool's run record; this measurement reports none)
        assert evaluated == strata["all"] and "accuracy" not in json.dumps([record["evaluation"], record["roc_auc"], record["classifier_choice"], record["criterion"]])
        assert record["roc_auc"]["all"] == round(cal.roc_auc([r["score"] for r in rows], [r["label"] for r in rows]), 4)
        calls = [r for r in rows if r["prediction"] == "Virulent"]
        assert len(calls) == strata["all"]["at_tool_threshold"]["called"]  # the forest's own calls are the rows the evaluation counts as called
        assert all((r["prediction"] == "Virulent") == (r["score"] > 0.5 + 1e-9) for r in rows)

    def test_measurement_three_says_what_it_found_and_where_the_forest_is_no_better_than_the_prior(self):
        record = record3()
        every = record["evaluation"]["all"]
        # PR-AUC is barely above its baseline (the share of positives), the ROC-AUC (which does not depend on that share) is near one half, and the forest calls more than half of the tested negatives
        assert every["pr_auc_average_precision"] - every["pr_auc_baseline"] < 0.05 and 0.5 <= record["roc_auc"]["all"] < 0.6
        assert every["at_tool_threshold"]["false_positive_rate"] > 0.5 and abs(every["at_tool_threshold"]["mcc"]) < 0.15
        assert every["projected_precision"]["0.01"] < 0.05, "at the prevalence of a proteome a call is a candidate and nothing more"
        source = record["source"]["funvfpred"]
        assert source["model"]["kind"] == "retrained" and re.fullmatch(r"[0-9a-f]{64}", source["model"]["sha256"]) and source["paper_evaluation"]["species"] == "Aspergillus fumigatus"
        assert record["source"]["overlap"]["scope"].startswith("all") and "limits" in record["source"] and re.fullmatch(r"[0-9a-f]{64}", record["source"]["scores"]["sha256"])

    def test_measurement_three_the_policies_hold_the_constant_the_record_chose_and_it_is_the_cap(self):
        rule = rc.load_resources().virulence
        constant = rule.calibration["virulence_prediction"]["animal"]
        record = record3()
        assert (constant.level, constant.min_score, constant.measured, constant.source) == (record["classifier_choice"]["level"], record["classifier_choice"]["min_score"], record["measured_on"], f"resources/virulence/{cal.RECORD_FILES[cal.M3]}")
        assert rule.calibration["virulence_prediction"]["plant"] is None, "FunVFPred is the animal-track classifier: no plant constant"
        assert constant.level == STARTING_CAP, "the constant is the starting cap, so no FunVFPred row rises"


# --------------------------------------------------------------------------- the release gate (item 7 of the card)


def policies_with(measurements: dict[str, str] | None = None, constant: str | None = None) -> str:
    """The shipped policies with the given measurement ids recorded (the shipped dates, sources and shas) and, optionally, another effector constant."""
    text = vtest.unmeasured(vtest.SHIPPED_POLICIES)
    shipped = cal.recorded_measurements()
    lines = "".join(
        '        "%s": {date: "%s", source: "%s", record_sha256: "%s"}\n' % (m, e["date"], e["source"], e["record_sha256"])
        for m, e in shipped.items()
        if measurements is None or m in measurements
    )
    text = text.replace("      measurements: {}\n", "      measurements:\n" + lines if lines else "      measurements: {}\n")
    if constant is not None:
        text = text.replace("      effector_prediction: {plant: null, animal: null}\n", f"      effector_prediction:\n        plant: {constant}\n        animal: null\n")
    return text


def gate_problems_of(text: str) -> list[str]:
    rule = resources_with(policies=text).virulence
    return cal.gate_problems(
        rule.gate.measurements,
        {ft: {t: (None if c is None else {"level": c.level}) for t, c in by.items()} for ft, by in rule.calibration.items()},
        rule.gate.classifier_requires,
        rule.gate.supported_requires,
    )


class TestTheReleaseGate:
    def test_the_shipped_policies_pass_the_gate(self):
        assert gate_problems_of(vtest.SHIPPED_POLICIES) == []
        assert gate_problems_of(policies_with()) == []

    def test_supported_can_be_set_under_a_host_exactly_when_the_measurements_it_needs_have_a_record(self):
        """The test of item 7, derived from the data: for every host context, the shipped rule makes a gene ``supported`` if and only if every measurement the host needs has a valid
        record in the package, and a measurement without a record does not count even when the policies list it."""
        recorded = set(cal.recorded_measurements())
        shipped = rc.load_resources()
        rule = shipped.virulence
        for host in ("plant", "animal", "both", "unknown"):
            needs = set(rule.gate.supported_requires[host])
            found = vtest.block(vtest.axis_run([vtest.phi()], host=host, res=shipped)).association
            assert (found == "supported") == (needs <= recorded), (host, needs, recorded)
        assert vtest.block(vtest.axis_run([vtest.phi()], host="plant", res=shipped)).association == "supported"
        # every host's requirements are recorded since measurement 3 (2026-11-07): the default host (unknown) is open too, and a gate that lacks the record is what keeps `candidate`
        assert recorded == {"1", "1b", "2", "3"} and vtest.block(vtest.axis_run([vtest.phi()], host="animal", res=shipped)).association == "supported"
        without_three = resources_with(policies=policies_with(measurements={"1", "1b", "2"}))
        for host in ("animal", "both", "unknown"):
            assert vtest.block(vtest.axis_run([vtest.phi()], host=host, res=without_three)).association == "candidate", host
        assert vtest.block(vtest.axis_run([vtest.phi()], host="plant", res=without_three)).association == "supported"

    @pytest.mark.parametrize("host", ["plant", "animal", "both", "unknown"])
    def test_a_policies_file_that_lists_a_measurement_with_no_record_fails_the_gate_and_cannot_be_trusted_to_open_it(self, host):
        needs = rc.load_resources().virulence.gate.supported_requires[host]
        missing = [m for m in needs if m not in cal.recorded_measurements()]
        text = vtest.unmeasured(vtest.SHIPPED_POLICIES).replace("      measurements: {}\n", vtest.recorded_measurements(list(needs)))
        problems = gate_problems_of(text)
        # a measurement the package has a record of but whose entry differs from it (a test's date and source) is a problem too
        assert problems, "listing measurements by hand must be caught"
        assert all("record" in p or "date" in p or "source" in p for p in problems)
        if missing:
            assert any(f"measurement {m} is listed as recorded and has no valid record" in p for m in missing for p in problems)

    def test_a_classifier_constant_with_a_missing_measurement_fails_the_gate(self):
        constant = '{level: E3, min_score: 0.8, measured: "2026-12-01", source: "resources/virulence/effectorp_calibration.json"}'
        assert gate_problems_of(policies_with(constant=constant)) == []  # 1 and 2 are recorded: the constant is allowed
        problems = gate_problems_of(policies_with(measurements={"1"}, constant=constant))
        assert any("classifier_calibration.effector_prediction.plant is set while measurement(s) 2 are not recorded" in p for p in problems)
        problems = gate_problems_of(policies_with(measurements=set(), constant=constant))
        assert any("measurement(s) 1, 2 are not recorded" in p for p in problems)
        # and the rule itself ignores a constant whose measurements are not recorded: the row stays at its cap
        resources = resources_with(policies=policies_with(measurements={"1"}, constant=constant))
        row = vtest.classifier(score=0.99)
        assert vtest.block(vtest.axis_run([row], runs=vtest.CLASSIFIER_RUNS, host="plant", res=resources)).association_level == "E4"

    def test_the_sha_of_a_record_is_in_the_policies_so_a_record_edited_by_hand_fails(self):
        shipped = vtest.SHIPPED_POLICIES
        stale = shipped.replace(cal.recorded_measurements()["1"]["record_sha256"], "0" * 64)
        problems = gate_problems_of(stale)
        assert any("measurement 1" in p and "record_sha256" in p for p in problems)
        wrong_date = shipped.replace('"1": {date: "2026-11-20"', '"1": {date: "2026-11-06"')
        assert any("measurement 1" in p and "date" in p for p in gate_problems_of(wrong_date))

    def test_a_requirement_the_card_does_not_define_is_a_problem(self):
        problems = cal.gate_problems({}, {}, {}, {"plant": ["1", "7"]}, records={})
        assert problems == ["supported_requires.plant names measurement(s) 7 that the calibration does not define"]

    def test_the_gate_is_what_the_card_says(self):
        """Plant track: measurements 1 and 2. Animal track: 1 and 3. Both classifiers need their own; measurement 4 before the secretion gate may lower a level."""
        gate = rc.load_resources().virulence.gate
        assert tuple(gate.supported_requires["plant"]) == ("1", "2") and tuple(gate.supported_requires["animal"]) == ("1", "3")
        assert set(gate.supported_requires["both"]) == set(gate.supported_requires["unknown"]) == {"1", "2", "3"}
        assert dict(gate.classifier_requires) == {"effector_prediction": ("1", "2"), "virulence_prediction": ("1", "3")} and gate.secretion_lowering_requires == ("4",)
        assert set(gate.names) == set(cal.MEASUREMENTS)

    def test_what_the_gate_changes_in_a_run_t688_records_measurements_1_2_and_3_and_t716_a_fourth(self):
        """The effect on a run's output, stated. With measurements 1, 1b, 2 and 3 recorded the gate is open under EVERY host context (T688 measurement 3, 2026-11-07): a gene with a phi_hit at E3
        is ``supported`` with no withheld sentence under plant, animal, both and unknown. It is withheld where a record is missing, naming it. A classifier row is never ``supported``, and the gene's
        role, level and class are what they were (the axis is beside the role)."""
        shipped = rc.load_resources()
        for host in ("plant", "animal", "both", "unknown"):
            found = vtest.block(vtest.axis_run([vtest.phi(level="E3")], host=host, res=shipped))
            assert (found.association, found.association_withheld) == ("supported", None), host
            run = vtest.axis_run([vtest.phi(level="E3")], host=host, res=shipped)
            assert run.summary["virulence"]["release_gate"]["open"] is True and run.summary["virulence"]["release_gate"]["recorded"] == ["1", "1b", "2", "3"], host
            assert run.summary["virulence"]["release_gate"]["missing"] == [], host
        # without the record of measurement 3 (what the shipped policies were until 2026-11-07) the three hosts that need it name it
        without_three = resources_with(policies=policies_with(measurements={"1", "1b", "2"}))
        for host in ("animal", "both", "unknown"):
            held = vtest.block(vtest.axis_run([vtest.phi(level="E3")], host=host, res=without_three))
            assert held.association == "candidate" and "3 (FunVFPred on Aspergillus fumigatus)" in held.association_withheld, host
        assert vtest.axis_run([vtest.phi(level="E3")], host="animal", res=without_three).summary["virulence"]["release_gate"]["missing"] == ["3"]
        # the classifier does not rise and is never supported: its constant is its cap
        for feature_type, track, level in (("virulence_prediction", "animal", "E5"), ("effector_prediction", "plant", "E4")):
            row = vtest.classifier(feature_type=feature_type, level=level, score=0.99)
            found = vtest.block(vtest.axis_run([row], runs=vtest.CLASSIFIER_RUNS, host=track, res=shipped))
            assert (found.association, found.association_level) == ("candidate", level), feature_type

    def test_a_measurement_with_no_record_is_listed_by_hand_and_caught(self):
        """The branch the hosts no longer reach: a measurement the package has no record of (4 or 5) listed as recorded is a problem that says so."""
        problems = gate_problems_of(vtest.unmeasured(vtest.SHIPPED_POLICIES).replace("      measurements: {}\n", vtest.recorded_measurements(["4"])))
        assert any("measurement 4 is listed as recorded and has no valid record" in p for p in problems)

    def test_the_funvfpred_constant_with_measurement_three_missing_fails_the_gate(self):
        constant = '{level: E5, min_score: null, measured: "2026-11-07", source: "resources/virulence/funvfpred_calibration.json"}'
        text = policies_with(measurements={"1", "1b", "2"}).replace("      virulence_prediction: {plant: null, animal: null}\n", f"      virulence_prediction:\n        plant: null\n        animal: {constant}\n")
        assert any("classifier_calibration.virulence_prediction.animal is set while measurement(s) 3 are not recorded" in p for p in gate_problems_of(text))
        assert gate_problems_of(policies_with()) == []


# --------------------------------------------------------------------------- measurement 1b: the same strata against realistic negatives (T716)


def make_realistic(*, positives=300, tested=100, negatives=3000, pos_hits=None, neg_hits=None, klass="weak", relation="other_genus", track="plant"):
    """A synthetic ``RealisticStratum``: ``positives`` + ``tested`` gold queries (the first ``positives`` are positive) and ``negatives`` realistic negatives; ``pos_hits`` / ``neg_hits`` are
    ``(count, identity)`` groups: that many queries (the first ones) have one hit of that identity. Each query is its own cluster."""

    def side(total, target, groups):
        queries, identities, start = [], [], 0
        for count, identity in groups or ():
            queries += list(range(start, start + count))
            identities += [identity] * count
            start += count
        return cal.Stratum(track, klass, relation, np.array(queries, dtype=int), np.array(identities, dtype=float), np.full(len(queries), 0.9), np.full(len(queries), 200.0), target, np.arange(total))

    gold = positives + tested
    pos = side(gold, np.array([i < positives for i in range(gold)]), pos_hits)
    neg = side(negatives, np.ones(negatives, dtype=bool), neg_hits)
    return cal.RealisticStratum(track, klass, relation, pos, neg)


class TestMeasurementOneB:
    """T716: the rule of measurement 1 over measurement 1's positives and negatives drawn from outside PHI-base, weighted to a stated positive rate. Synthetic strata only."""

    def test_the_precision_at_a_rate_is_bayes_and_its_lower_bound_combines_two_one_sided_bounds(self):
        assert cal.precision_at_rate(0.5, 0.01, 0.05) == pytest.approx(0.05 * 0.5 / (0.05 * 0.5 + 0.95 * 0.01))
        assert cal.precision_at_rate(0.0, 0.0, 0.05) is None  # a call that reaches nothing has no precision
        assert cal.precision_at_rate(0.4, 0.4, 0.05) == pytest.approx(0.05)  # a call that reaches positives and negatives alike is the prior
        low = cal.precision_lower(80, 100, 1, 1000, 0.05)
        assert low == pytest.approx(cal.precision_at_rate(cal.wilson_lower(80, 100), cal.wilson_interval(1, 1000)[1], 0.05))
        assert cal.precision_lower(80, 100, 2, 1000, 0.05) < low < cal.precision_lower(90, 100, 1, 1000, 0.05)  # more negatives called lowers it, more positives raises it
        assert cal.precision_lower(80, 100, 1, 1000, 0.05) < cal.precision_lower(80, 100, 1, 1000, 0.20)  # a higher rate raises it
        assert cal.precision_lower(0, 100, 0, 1000, 0.05) == pytest.approx(0.0, abs=1e-9) and low < cal.precision_at_rate(0.8, 0.001, 0.05)  # a bound, never the estimate

    def test_a_cell_is_the_set_drawn_at_the_rate(self):
        cell = cal.RealisticCell(cal.Floors(0.3, 0.5, 0.0), tp=40, fp=10, n_pos=400, n_neg=2000, rate=0.05)
        assert cell.weight == pytest.approx(400 * 0.95 / (2000 * 0.05)) == pytest.approx(3.8)  # a set with 400 positives at 5 % holds 7,600 negatives
        assert cell.n == pytest.approx(40 + 3.8 * 10) and cell.k == 40
        assert cell.precision == pytest.approx(40 / cell.n)  # at the rate, the share of the called queries that are positive is the Bayes precision
        assert cal.RealisticCell(cal.Floors(0.3, 0.5, 0.0), 1, 1, 10, 0, 0.05).weight == 0.0  # no negatives: no weight, not a division by zero
        with pytest.raises(cal.CalibrationError, match="axis"):
            cal.axis_cells([0.3, 0.4], [1], [1, 2], 10, 10, 0.05)

    def test_the_rule_picks_the_loosest_floor_whose_lower_bound_reaches_the_bar(self):
        # at 0.70 half of the positives and 3 of 3,000 negatives are called; at 0.40 five sixths and 60 of 3,000
        stratum = make_realistic(pos_hits=[(150, 0.70), (100, 0.40)], neg_hits=[(3, 0.70), (57, 0.40)])
        entry, decisions = cal.evaluate_realistic_stratum(stratum, rate=0.05, resamples=300)
        assert decisions["e3"].floors == cal.Floors(0.45, 0.5, 0.0) and decisions["e3"].reason == "measured" and decisions["e3"].bar == 0.75  # the loosest floor that leaves the 0.40 hits out
        assert decisions["e3"].precision > 0.95 and decisions["e3"].wilson_lower >= 0.75 and decisions["e3"].bootstrap_lower >= 0.75 - 1e-9
        assert decisions["e2"].floors == cal.Floors(0.45, 0.5, 0.0)  # it clears E2's 0.85 too, and E2 may not be looser than E3
        axis = {i: (t, f) for i, t, f in zip(entry["axis"]["identity"], entry["axis"]["positives_called"], entry["axis"]["negatives_called"], strict=True)}
        assert axis[0.7] == (150, 3) and axis[0.4] == (250, 60) and axis[0.3] == (250, 60)  # nested: a looser floor calls a superset
        # the loose floors fail the bar at this rate: 60 of 3,000 negatives is 2 % against 83 % of the positives, a precision of 0.69
        assert cal.precision_at_rate(250 / 300, 60 / 3000, 0.05) < 0.75
        assert entry["candidates"]["e3"] and entry["candidates"]["e3"][-1]["floors"]["identity"] == 0.45  # the candidates the rule tried are listed; the last is the one it kept
        assert entry["negatives"] == 3000 and entry["positives"] == 300 and entry["rate"] == 0.05 and entry["evaluated"] is True

    def test_what_the_gold_set_passes_the_realistic_set_can_fail_and_the_rate_decides(self):
        # 40 % of the positives and 2.5 % of the negatives are called at one floor
        stratum = make_realistic(pos_hits=[(120, 0.5)], neg_hits=[(75, 0.5)])
        at_gold, _ = cal.evaluate_realistic_stratum(stratum, rate=0.636, resamples=200, gold_prevalence=0.636)
        _, low = cal.evaluate_realistic_stratum(stratum, rate=0.05, resamples=200)
        _, high = cal.evaluate_realistic_stratum(stratum, rate=0.20, resamples=200)
        assert low["e3"].floors is None and low["e3"].reason.startswith("below_bar") and "best lower bound" in low["e3"].reason
        assert low["e2"].floors is None and low["e2"].reason.startswith("no_e3")
        assert at_gold["alternatives_lower_bound_only"]["gold/0.75"] is not None  # at the gold set's own prevalence the same hits pass
        assert at_gold["alternatives_lower_bound_only"]["0.05/0.75"] is None and at_gold["alternatives_lower_bound_only"]["0.2/0.75"] is None
        assert high["e3"].floors is None  # and a rate of 0.20 is still not enough: the rate is what the call is read at, stated in the record
        assert at_gold["rates_of_the_alternatives"]["gold"] == 0.636

    def test_the_prior_term_is_the_rate_here(self):
        stratum = make_realistic(pos_hits=[(250, 0.5)], neg_hits=[(0, 0.5)])
        assert cal.bar_for(0.75, 0.05) == 0.75 and cal.bar_for(0.75, 0.9) == 0.9
        _, easy = cal.evaluate_realistic_stratum(stratum, rate=0.05, resamples=100)
        _, prior = cal.evaluate_realistic_stratum(stratum, rate=0.95, resamples=100)  # a set that is 95 % positive: the hit must beat 0.95
        assert easy["e3"].bar == 0.75 and prior["e3"].bar == 0.95

    def test_a_stratum_too_small_has_no_floor(self):
        stratum = make_realistic(positives=40, tested=10, negatives=5000, pos_hits=[(20, 0.9)], neg_hits=[])
        _, decisions = cal.evaluate_realistic_stratum(stratum, rate=0.05, resamples=100)
        assert decisions["e3"].floors is None and decisions["e3"].reason.startswith("insufficient_data")  # 20 positives + no negatives: 20 queries in the set drawn at the rate? under 30

    def test_the_bootstrap_counts_clusters_not_queries(self):
        stratum = make_realistic(pos_hits=[(150, 0.70)], neg_hits=[(3, 0.70)])
        independent = stratum.confirm(cal.Floors(0.70, 0.5, 0.0), 0.05, 300)
        one_family = cal.RealisticStratum(
            "plant", "weak", "other_genus",
            cal.Stratum("plant", "weak", "other_genus", stratum.positives.query, stratum.positives.identity, stratum.positives.coverage, stratum.positives.bitscore, stratum.positives.target, np.arange(400) // 20),
            stratum.negatives,
        )  # the 150 called positives are in 8 families of 20: eight observations of phenotype conservation, not 150
        assert one_family.confirm(cal.Floors(0.70, 0.5, 0.0), 0.05, 300) < independent
        assert independent == stratum.confirm(cal.Floors(0.70, 0.5, 0.0), 0.05, 300)  # seeded
        assert cal.bootstrap_lower_realistic(np.zeros(3), np.ones(3), np.zeros(3), np.ones(3), 0.05) is None  # nothing called, no precision to bound
        assert cal.bootstrap_lower_realistic(np.array([]), np.array([]), np.ones(2), np.ones(2), 0.05) is None

    def test_the_tested_negatives_are_read_at_the_same_rate_and_the_gold_rate_check_is_recorded(self):
        stratum = make_realistic(pos_hits=[(150, 0.70)], neg_hits=[(3, 0.70)])
        tested = {"negatives": 100, "called": [20] * len(cal.REALISTIC_IDENTITIES)}
        entry, _ = cal.evaluate_realistic_stratum(stratum, rate=0.05, resamples=100, gold_prevalence=0.75, tested_negatives=tested)
        assert entry["tested_negatives"]["negatives"] == 100 and len(entry["tested_negatives"]["precision_at_the_rate"]) == len(cal.REALISTIC_IDENTITIES)
        i = entry["axis"]["identity"].index(0.7)
        assert entry["tested_negatives"]["precision_at_the_rate"][i] == round(cal.precision_at_rate(0.5, 0.2, 0.05), 4)
        assert entry["gold_rate_check"]["rate"] == 0.75 and entry["gold_rate_check"]["tested_negatives"][i] == round(cal.precision_at_rate(0.5, 0.2, 0.75), 4)

    def test_a_record_entry_is_reproduced_by_the_rule_from_its_own_axis(self):
        stratum = make_realistic(pos_hits=[(150, 0.70), (100, 0.40)], neg_hits=[(3, 0.70), (57, 0.40)])
        entry, decisions = cal.evaluate_realistic_stratum(stratum, rate=0.05, resamples=200)
        record = {"criterion": {"rate": 0.05, "e2_target": cal.E2_TARGET, "e3_target": cal.E3_TARGET, "min_queries": cal.MIN_QUERIES}, "strata": [entry, {"track": "plant", "class": "negative", "relation": "same_genus", "evaluated": False}]}
        again = cal.rechoose_realistic(record)
        assert again == {"plant": {"weak": {"other_genus": {"e2": decisions["e2"].floors.as_dict(), "e3": decisions["e3"].floors.as_dict()}}}}
        # a record whose choice was edited by hand does not survive the check
        chosen = {"plant": {"weak": {"other_genus": {lv: decisions[lv].record() for lv in ("e2", "e3")}}}}
        assert cal.realistic_floors_table({"chosen": chosen}) == again
        chosen["plant"]["weak"]["other_genus"]["e3"]["floors"]["identity"] = 0.30
        assert cal.realistic_floors_table({"chosen": chosen}) != again

    def test_a_stratum_it_cannot_evaluate_is_said_so_and_keeps_measurement_ones_floors(self):
        choice = cal.not_evaluated_choice("untested, not a tested negative")
        assert choice["floors"] is None and not cal.evaluated(choice) and cal.evaluated({"floors": None, "reason": "below_bar: ..."})
        rec1 = record1()
        one_b = {"chosen": {"animal": {"strong": {"near_identical": {"e2": choice, "e3": choice}}}}}
        assert cal.realistic_floors_table(one_b) == {}  # nothing evaluated, nothing decided
        assert cal.adopted_floors_table(rec1, one_b, decides=["animal"]) == cal.floors_table_from_record(rec1)

    def test_the_tracks_1b_decides_take_its_floors_and_the_others_keep_measurement_ones(self):
        rec1 = record1()
        e3 = {"floors": {"identity": 0.90, "coverage": 0.5, "bitscore": 0.0}, "reason": "measured"}
        none = {"floors": None, "reason": "below_bar: ..."}
        one_b = {"chosen": {"animal": {"weak": {"other_genus": {"e2": none, "e3": e3}}}, "plant": {"weak": {"other_genus": {"e2": none, "e3": e3}}}}}
        shipped = cal.floors_table_from_record(rec1)
        adopted = cal.adopted_floors_table(rec1, one_b, decides=["animal"])
        assert adopted["animal"]["weak"]["other_genus"] == {"e2": None, "e3": {"identity": 0.90, "coverage": 0.5, "bitscore": 0.0}}  # 1b decides the animal track
        assert adopted["plant"] == shipped["plant"]  # and measurement 1 the plant track's, whatever 1b found there
        assert cal.adopted_floors_table(rec1, one_b, decides=[]) == shipped and cal.adopted_floors_table(rec1, None) == shipped
        both = cal.adopted_floors_table(rec1, one_b, decides=["animal", "plant"])
        assert both["plant"]["weak"]["other_genus"]["e3"]["identity"] == 0.90 and both["plant"]["weak"]["same_genus"] == shipped["plant"]["weak"]["same_genus"]

    def test_floors_that_clear_both_sets_are_the_stricter_and_none_where_either_has_none(self):
        rec1 = record1()
        shipped = cal.floors_table_from_record(rec1)
        first = shipped["plant"]["strong"]["other_genus"]["e3"]  # 0.30 in measurement 1
        stricter = {"floors": {"identity": 0.70, "coverage": 0.5, "bitscore": 0.0}, "reason": "measured"}
        none = {"floors": None, "reason": "below_bar: ..."}
        one_b = {"chosen": {"plant": {"strong": {"other_genus": {"e2": none, "e3": stricter}, "same_genus": {"e2": none, "e3": none}}}}}
        both = cal.floors_clearing_both(rec1, one_b)
        assert first["identity"] == 0.30 and both["plant"]["strong"]["other_genus"]["e3"]["identity"] == 0.70
        assert both["plant"]["strong"]["same_genus"] == {"e2": None, "e3": None}  # measurement 1 has an E3 floor there; 1b has none
        assert both["plant"]["weak"] == shipped["plant"]["weak"]  # not evaluated by 1b here: measurement 1's

    def test_the_share_of_proteins_that_reach_a_level_is_counted_over_the_strata_not_summed(self):
        table = {"strong": {"same_genus": {"e2": None, "e3": {"identity": 0.5, "coverage": 0.5, "bitscore": 0.0}}, "other_genus": {"e2": None, "e3": {"identity": 0.5, "coverage": 0.5, "bitscore": 0.0}}}}
        strata = {
            ("strong", "same_genus"): cal.Stratum("plant", "strong", "same_genus", np.array([0, 1]), np.array([0.6, 0.4]), np.full(2, 0.9), np.full(2, 100.0), np.ones(5, dtype=bool), np.arange(5)),
            ("strong", "other_genus"): cal.Stratum("plant", "strong", "other_genus", np.array([0, 2]), np.array([0.7, 0.9]), np.full(2, 0.9), np.full(2, 100.0), np.ones(5, dtype=bool), np.arange(5)),
            ("negative", "same_genus"): cal.Stratum("plant", "negative", "same_genus", np.array([4]), np.array([0.99]), np.full(1, 0.9), np.full(1, 100.0), np.ones(5, dtype=bool), np.arange(5)),
        }
        assert cal.reach_share(strata, table, "e3", 5) == 2  # proteins 0 (both strata) and 2; protein 4's hit is to a tested negative
        assert cal.reach_share(strata, table, "e2", 5) == 0  # no floor, never reached

    def test_the_prior_term_binds_only_on_the_tracks_the_judgement_calls_list(self):
        n = 200
        target = np.array([i < 180 for i in range(n)])  # 90 % positive
        queries = np.arange(n)
        identity = np.full(n, 0.6)
        called = np.array([*range(112), *range(180, 188)])  # 120 queries called, 112 of them positive: precision 0.93, lower bound 0.87, over 0.75 and under the prevalence 0.90
        hit = lambda track: cal.Stratum(track, "weak", "other_genus", queries[called], identity[called], np.full(120, 0.9), np.full(120, 200.0), target, np.arange(n))  # noqa: E731
        entry_on, on = cal.evaluate_stratum(hit("animal"), resamples=100, prior_tracks=["plant", "animal"])
        entry_off, off = cal.evaluate_stratum(hit("animal"), resamples=100, prior_tracks=["plant"])
        assert entry_on["prior_term_binds"] is True and entry_off["prior_term_binds"] is False and entry_on["prevalence"] == entry_off["prevalence"] == 0.9
        assert on["e3"].bar == 0.9 and off["e3"].bar == 0.75
        assert off["e3"].floors is not None and on["e3"].floors is None  # the same hits: a floor without the term, none with it
        record = {"criterion": {"e2_target": 0.85, "e3_target": 0.75, "min_queries": 30, "prior_term_tracks": ["plant"]}, "strata": [entry_off]}
        assert cal.rechoose_phibase(record)["animal"]["weak"]["other_genus"]["e3"] == off["e3"].floors.as_dict()
        old_record = {"criterion": {"e2_target": 0.85, "e3_target": 0.75, "min_queries": 30}, "strata": [entry_on]}  # written before T716: the term binds on both tracks
        assert cal.rechoose_phibase(old_record)["animal"]["weak"]["other_genus"]["e3"] is None


class TestMeasurementOneBRecordAndJudgementCalls:
    def test_the_judgement_calls_are_data_with_their_reasons_and_the_module_reads_them(self):
        calls = cal.judgement_calls()
        assert (cal.E2_TARGET, cal.E3_TARGET, cal.CLASSIFIER_E3_TARGET) == (0.85, 0.75, 0.75) == (calls["targets"]["e2"], calls["targets"]["e3"], calls["targets"]["e3"])
        assert cal.REALISTIC_RATE == calls["realistic_evaluation"]["positive_rate"] == 0.05 and cal.realistic_decides() == ("animal", "plant")
        assert calls["realistic_evaluation"]["decides_set_by"]["by"] == "the user" and calls["realistic_evaluation"]["decides_set_by"]["date"] == "2026-11-05"  # T719 option B, board decision 82
        assert cal.PRIOR_TERM_TRACKS == tuple(calls["prior_term"]["tracks"]) == ("plant", "animal")
        assert all(calls[k]["reason"] for k in cal.JUDGEMENT_CALLS) and calls["decided"]["pi_may_overturn"] is True and "orchestrator" in calls["decided"]["by"] and "not a user or PI decision" in calls["decided"]["by"]
        with pytest.raises(AttributeError):
            cal.NO_SUCH_CALL  # noqa: B018

    def test_an_undeclared_host_needs_every_measurement_any_host_needs(self):
        needs = rc.load_resources().virulence.gate.supported_requires
        assert set(needs["unknown"]) == set(needs["both"]) == set(needs["plant"]) | set(needs["animal"]) and cal.judgement_calls()["unknown_host"]["rule"] == "union_of_the_other_hosts"
        assert "1b" not in {m for ids in needs.values() for m in ids}  # 1b refines measurement 1's floors; no host waits for it

    def test_the_records_were_measured_at_the_judgement_calls(self):
        calls = cal.judgement_calls()
        one, one_b = record1(), cal.load_record(cal.M1B)
        assert one["criterion"]["prior_term_tracks"] == list(calls["prior_term"]["tracks"]) and all(s["prior_term_binds"] for s in one["strata"])
        for record in (one, one_b):
            assert (record["criterion"]["e2_target"], record["criterion"]["e3_target"]) == (calls["targets"]["e2"], calls["targets"]["e3"])
        assert one_b["criterion"]["rate"] == calls["realistic_evaluation"]["positive_rate"] and one_b["criterion"]["decides"] == list(calls["realistic_evaluation"]["decides"])
        assert one_b["inputs"]["measurement_1"]["sha256"] == cal.record_sha256(cal.M1), "measurement 1 was measured again: run m1b again"

    def test_measurement_one_b_is_reproduced_by_the_rule_and_says_what_it_did_and_did_not_evaluate(self):
        record = cal.load_record(cal.M1B)
        assert cal.rechoose_realistic(record) == cal.realistic_floors_table(record)
        assert len(record["strata"]) == 24 and sum(s["evaluated"] for s in record["strata"]) == 12
        for entry in record["strata"]:
            levels = record["chosen"][entry["track"]][entry["class"]][entry["relation"]]
            if entry["evaluated"]:
                assert entry["class"] in cal.REALISTIC_CLASSES and entry["relation"] in cal.REALISTIC_RELATIONS and entry["negatives"] == record["source"]["negatives"]["negatives"]
                assert all(a <= b for a, b in zip(entry["axis"]["positives_called"][1:], entry["axis"]["positives_called"], strict=False)), "nested: a stricter floor calls a subset"
            else:
                assert entry["class"] == "negative" or entry["relation"] == "near_identical"
                assert not cal.evaluated(levels["e3"]) and entry["reason"]
        negatives = record["source"]["negatives"]
        assert negatives["pezizomycotina_entries"] - negatives["removed_as_phibase_accessions"] == negatives["candidates"]
        assert negatives["candidates"] - negatives["removed_as_phibase_copies"] == negatives["negatives"] == 13401
        assert record["gold"]["tracks"]["plant"]["positives"] == 2463 and record["gold"]["tracks"]["animal"]["positives"] == 471

    def test_at_the_stated_rate_no_stratum_of_either_track_clears_the_bar_and_1b_decides_both_tracks(self):
        """What 1b found: against realistic negatives at 0.05 no floor reaches a lower bound of 0.75 on either track. The user decided on 2026-11-05 (T719 option B) that 1b decides the plant track as well, so the
        plant homologue floors are gone from the defaults (E4 and a candidate) and only the near-identical floors, which 1b cannot evaluate and measurement 1 chose, are left."""
        record = cal.load_record(cal.M1B)
        table = cal.realistic_floors_table(record)
        assert all(levels[lv] is None for by_class in table.values() for by_rel in by_class.values() for levels in by_rel.values() for lv in ("e2", "e3"))
        adopted, first = cal.adopted_floors_table(record1(), record), cal.floors_table_from_record(record1())
        assert adopted == TOOL_DEFAULTS["bgc_annotate"]["phibase"]["floors"] != first
        assert adopted["animal"] == first["animal"], "the animal track had no floor before and has none now"
        for klass in ("strong", "weak"):
            assert all(adopted["plant"][klass][r] == {"e2": None, "e3": None} for r in cal.REALISTIC_RELATIONS), "a plant homologue is E4 and a candidate"
            assert adopted["plant"][klass]["near_identical"] == first["plant"][klass]["near_identical"]
        assert adopted["plant"]["negative"] == first["plant"]["negative"]
        assert adopted["plant"]["strong"]["near_identical"] == {"e2": {"identity": 0.95, "coverage": 0.5, "bitscore": 0.0}, "e3": {"identity": 0.95, "coverage": 0.5, "bitscore": 0.0}}
        # measurement 1's plant floors do not clear it either (T719, decided): the floors that clear both sets are the near-identical ones
        both = record["if_both_must_clear"]
        assert [(k, r) for k in ("strong", "weak") for r in cal.REALISTIC_RELATIONS if both["plant"][k][r]["e3"] is not None] == []
        assert both["plant"]["strong"]["near_identical"]["e3"] is not None and both["animal"]["weak"]["other_genus"] == {"e2": None, "e3": None}
        load = record["false_positive_load"]
        assert load["plant"]["share_e3_or_better"] > 0.2 and load["animal"]["reach_e3_or_better"] == 0

    def test_the_tested_negatives_give_a_precision_as_low_at_the_same_rate(self):
        record = cal.load_record(cal.M1B)
        points = [
            p
            for e in record["strata"]
            if e["evaluated"]
            for called, p in zip(e["axis"]["positives_called"], e["tested_negatives"]["precision_at_the_rate"], strict=True)
            if called >= cal.MIN_QUERIES and p is not None
        ]
        assert points and max(points) < 0.5, "against PHI-base's own tested negatives no floor with 30 positives called reaches half at a rate of 0.05"


# --------------------------------------------------------------------------- the report


class TestTheReport:
    def test_the_report_exists_and_quotes_the_records_it_reports(self):
        text = REPORT.read_text(encoding="utf-8")
        for m, entry in cal.recorded_measurements().items():
            assert entry["record_sha256"] in text and entry["source"] in text, f"the report does not quote the record of measurement {m}"
        for needle in ("Measurement 1:", "Measurement 1b:", "Measurement 2:", "Measurement 3:", "Measurements 4 and 5", "FunVFPred", "secretome recall penalty", "false-positive load", "tests/benchmark/virulence_calibration.py"):
            assert needle in text, needle
        assert "accuracy is never reported" in text.lower()  # an imbalanced task: MCC, PR-AUC and the precision at a fixed recall
