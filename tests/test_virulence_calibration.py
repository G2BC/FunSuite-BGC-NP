"""T688 (board decision 79; the T282 pattern): the calibration of the virulence submodule, its records and the release gate.

``tests/benchmark/virulence_calibration.py`` (a maintainer script) measures; ``bgc_annotate/virulence_calibration.py`` holds the statistics, the rules and the layout of the records;
``resources/virulence/*.json`` are the records. What is tested here, with SYNTHETIC data only (the searches of the maintainer's run are not repeated):

* the statistics (Wilson, MCC, PR-AUC, precision at fixed recall, the cluster bootstrap) against known values and scikit-learn;
* the rule that chooses the floors of measurement 1 and the level of a classifier (measurement 2), on strata built to show each case (a floor that is the loosest that passes, a stratum
  too small, a prior that is not beaten, a candidate the bootstrap does not confirm, an E2 that may not be looser than E3, a tested negative that has no E2, the near-identical stratum);
* the records as records: their layout, that the rule reproduces their choice from their own grid, that ``TOOL_DEFAULTS`` holds exactly the floors measurement 1 chose and that P19 holds the
  measurements and the classifier constant measurement 2 chose;
* **the release gate (item 7 of the card)**: ``association: supported`` can be set under a host context only when the measurements that context needs have a record in the package, a
  classifier constant exists only while the measurements it needs are recorded, and a policies file that lists a measurement with no record, or a constant with no measurement, fails here;
* the harness of measurements 3 to 5 (the gold set's labels, the evaluation of a score table, the secretome penalty and the candidates per megabase) on small tables.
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


class TestTheHarnessOfMeasurementsThreeToFive:
    def test_the_secretome_penalty_counts_the_reference_proteins_that_fail_the_gate_and_not_the_unassessed(self):
        rows = [{"gene": f"g{i}", "secretion_class": c} for i, c in enumerate(["classical", "classical", "not_secreted", "sp_retained", None, "classical", "topology_not_assessed", "gpi_not_assessed"])]
        out = cal.secretome_penalty(rows, passing_classes=["classical"])
        assert (out["reference_proteins"], out["assessed"], out["not_assessed"], out["fail_the_gate"]) == (8, 7, 1, 4)
        assert out["fraction_failing"] == pytest.approx(0.5714, abs=1e-4) and "Jones et al. 2021" in out["literature_value"]
        assert cal.secretome_penalty([], passing_classes=["classical"])["fraction_failing"] is None

    def test_the_candidates_per_megabase(self):
        genes = [{"virulence_association": a, "virulence_level": lv} for a, lv in [("supported", "E3"), ("supported", "E2"), ("candidate", "E4"), ("tested_negative", ""), ("none", ""), (None, None)]]
        out = cal.candidates_per_megabase(genes, 2_000_000)
        assert (out["genes"], out["candidates"], out["candidates_per_megabase"], out["supported_per_megabase"]) == (6, 3, 1.5, 1.0)
        assert out["by_association"]["not_assessed"] == 1 and out["by_association_and_level"] == {"candidate/E4": 1, "supported/E2": 1, "supported/E3": 1}
        with pytest.raises(cal.CalibrationError):
            cal.candidates_per_megabase(genes, 0)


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

    def test_the_record_writer_puts_records_in_the_packages_resources(self, script):
        assert script.REPO_RESOURCES == REPO / "src" / "funsuite_bgc_np" / "resources" / "virulence"
        assert set(cal.RECORD_FILES.values()) >= {p.name for p in script.REPO_RESOURCES.glob("*calibration.json")}


    def tree(self, tmp_path):
        """A BGC Annotate tree as the harness of measurements 4 and 5 reads it (the gene table and the PHI-base evidence table), five genes, three of them PHI-base reference proteins."""
        exports = tmp_path / "bgc_annotate" / "exports"
        evidence = tmp_path / "bgc_annotate" / "evidence"
        exports.mkdir(parents=True)
        evidence.mkdir(parents=True)
        genes = [("g1", "classical", "supported", "E3"), ("g2", "not_secreted", "supported", "E2"), ("g3", "", "candidate", "E4"), ("g4", "classical", "tested_negative", ""), ("g5", "sp_retained", "none", "")]
        header = ["locus_tag", "secretion_class", "virulence_association", "virulence_level"]
        (exports / "fungi_bgc_annotated_genes.tsv").write_text("\n".join("\t".join(row) for row in [header, *genes]) + "\n", encoding="utf-8")
        columns = ["locus_tag", "feature_type", "identity", "q_coverage", "t_coverage", "qualifiers"]  # the columns the harness reads, in the order of the evidence table
        rows = [
            ("g1", "phi_hit", "0.99", "1.0", "1.0", {"polarity": "positive", "phenotype": "loss of pathogenicity"}),
            ("g2", "phi_hit", "0.97", "0.95", "0.96", {"polarity": "positive", "phenotype": "reduced virulence"}),
            ("g3", "phi_hit", "0.60", "0.90", "0.90", {"polarity": "positive", "phenotype": "reduced virulence"}),  # not a copy: under the identity floor
            ("g4", "phi_hit", "0.99", "1.0", "1.0", {"polarity": "negative", "phenotype": "unaffected pathogenicity"}),  # a tested negative is no virulence reference
            ("g5", "ref_hit", "0.99", "1.0", "1.0", {}),
        ]
        lines = ["\t".join(columns)] + ["\t".join([*map(str, row[:5]), json.dumps(row[5])]) for row in rows]
        (evidence / "phibase.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return tmp_path

    def test_the_harness_of_measurement_four_reads_a_tree(self, script, tmp_path, capsys):
        import argparse

        args = argparse.Namespace(tree=self.tree(tmp_path), min_identity=0.95, min_coverage=0.90, passing_classes=["classical"], write_record=False)
        assert script.cmd_m4(args) == 0
        result = json.loads(capsys.readouterr().out)
        # g1 and g2 are the genome's copies of PHI-base proteins with a virulence phenotype; g2 does not pass the gate (not secreted); g3 is no copy; g4 is a tested negative
        assert (result["reference_proteins"], result["assessed"], result["fail_the_gate"], result["by_secretion_class"]) == (2, 2, 1, {"classical": 1, "not_secreted": 1})
        assert result["fraction_failing"] == 0.5

    def test_the_harness_of_measurement_five_reads_a_tree(self, script, tmp_path, capsys):
        import argparse

        args = argparse.Namespace(tree=self.tree(tmp_path), genome_length_bp=2_000_000, write_record=False)
        assert script.cmd_m5(args) == 0
        result = json.loads(capsys.readouterr().out)
        assert (result["genes"], result["candidates"], result["candidates_per_megabase"], result["supported_per_megabase"]) == (5, 3, 1.5, 1.0)


# --------------------------------------------------------------------------- the records


def record1():
    return cal.load_record(cal.M1)


def record2():
    return cal.load_record(cal.M2)


class TestTheRecords:
    def test_measurements_one_and_two_have_records_and_three_to_five_do_not_yet(self):
        found = cal.recorded_measurements()
        assert sorted(found) == ["1", "2"], "a record of measurement 3, 4 or 5 appeared: record it in policies.P19.release_gate.measurements and update this test"
        for m, entry in found.items():
            record = cal.load_record(m)
            assert record["measured_on"] == entry["date"] == "2026-11-05" and record["script"] == "tests/benchmark/virulence_calibration.py"
            assert entry["source"] == f"resources/virulence/{cal.RECORD_FILES[m]}" and re.fullmatch(r"[0-9a-f]{64}", entry["record_sha256"])
        assert cal.load_record(cal.M3) is None and cal.record_sha256(cal.M5) is None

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
        assert cal.rechoose_phibase(record) == cal.floors_table_from_record(record) == defaults["floors"]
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
        assert rule.calibration["effector_prediction"]["animal"] is None and all(c is None for c in rule.calibration["virulence_prediction"].values())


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
        assert vtest.block(vtest.axis_run([vtest.phi()], host="animal", res=shipped)).association == "candidate"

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
        wrong_date = shipped.replace('"1": {date: "2026-11-05"', '"1": {date: "2026-11-06"')
        assert any("measurement 1" in p and "date" in p for p in gate_problems_of(wrong_date))

    def test_a_requirement_the_card_does_not_define_is_a_problem(self):
        problems = cal.gate_problems({}, {}, {}, {"plant": ["1", "7"]}, records={})
        assert problems == ["supported_requires.plant names measurement(s) 7 that T688 does not define"]

    def test_the_gate_is_what_the_card_says(self):
        """Plant track: measurements 1 and 2. Animal track: 1 and 3. Both classifiers need their own; measurement 4 before the secretion gate may lower a level."""
        gate = rc.load_resources().virulence.gate
        assert tuple(gate.supported_requires["plant"]) == ("1", "2") and tuple(gate.supported_requires["animal"]) == ("1", "3")
        assert set(gate.supported_requires["both"]) == set(gate.supported_requires["unknown"]) == {"1", "2", "3"}
        assert dict(gate.classifier_requires) == {"effector_prediction": ("1", "2"), "virulence_prediction": ("1", "3")} and gate.secretion_lowering_requires == ("4",)
        assert set(gate.names) == set(cal.MEASUREMENTS)

    def test_what_the_gate_changes_in_a_run_t688_records_two_measurements(self):
        """The effect on a run's output, stated: under ``plant`` a gene with a phi_hit at E3 is ``supported`` with no withheld sentence; under every other host it stays a candidate
        that names the measurement it waits for; the gene's role, level and class are what they were (the axis is beside the role)."""
        shipped = rc.load_resources()
        plant = vtest.block(vtest.axis_run([vtest.phi(level="E3")], host="plant", res=shipped))
        assert (plant.association, plant.association_withheld) == ("supported", None)
        for host in ("animal", "both", "unknown"):
            held = vtest.block(vtest.axis_run([vtest.phi(level="E3")], host=host, res=shipped))
            assert held.association == "candidate" and "3 (FunVFPred on Aspergillus fumigatus)" in held.association_withheld, host
        run = vtest.axis_run([vtest.phi(level="E3")], host="plant", res=shipped)
        assert run.summary["virulence"]["release_gate"]["open"] is True and run.summary["virulence"]["release_gate"]["recorded"] == ["1", "2"]
        assert vtest.axis_run([vtest.phi(level="E3")], host="animal", res=shipped).summary["virulence"]["release_gate"]["missing"] == ["3"]


# --------------------------------------------------------------------------- the report


class TestTheReport:
    def test_the_report_exists_and_quotes_the_records_it_reports(self):
        text = REPORT.read_text(encoding="utf-8")
        for m, entry in cal.recorded_measurements().items():
            assert entry["record_sha256"] in text and entry["source"] in text, f"the report does not quote the record of measurement {m}"
        for needle in ("Measurement 1:", "Measurement 2:", "Measurements 3, 4 and 5", "FunVFPred", "secretome recall penalty", "false-positive load", "tests/benchmark/virulence_calibration.py"):
            assert needle in text, needle
        assert "accuracy is never reported" in text.lower()  # an imbalanced task: MCC, PR-AUC and the precision at a fixed recall
