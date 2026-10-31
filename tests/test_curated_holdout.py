"""T607: hold-out filter and metrics, on tiny synthetic records."""

import math

import pytest

from funsuite_bgc_np.bgc_annotate import curated_holdout as h
from funsuite_bgc_np.bgc_annotate import curated_match as cm
from funsuite_bgc_np.defaults import TOOL_DEFAULTS


def test_modes_remove_nested_relations_and_default_removes_nothing():
    assert h.excluded_relations("none") == frozenset()
    assert h.excluded_relations("exclude_strain") == {"R0", "R1"}
    assert h.excluded_relations("exclude_species") == {"R0", "R1", "R2"}
    assert h.excluded_relations("exclude_genus") == {"R0", "R1", "R2", "R3"}
    assert h.excluded_relations("exclude_strain") < h.excluded_relations("exclude_species") < h.excluded_relations("exclude_genus")
    with pytest.raises(ValueError):
        h.excluded_relations("exclude_family")


def test_decide_bgc_defaults_to_no_holdout():
    import inspect

    assert inspect.signature(cm.decide_bgc).parameters["excluded_relations"].default == frozenset()


def test_record_names_mode_and_run():
    r = h.holdout_record("exclude_species", run_id="run1", kept_not_assessed=2)
    assert r["excluded_taxon_relations"] == ["R0", "R1", "R2"] and r["run_id"] == "run1" and r["entries_kept_taxon_not_assessed"] == 2


def test_wilson_oracle_and_edges():
    w = h.wilson(8, 10)
    assert round(w.low, 3) == 0.490 and round(w.high, 3) == 0.943  # standard Wilson 95 % values for 8/10
    assert h.wilson(0, 0).rate is None and "n/a" in h.wilson(0, 0).text()
    assert h.wilson(5, 5).high == 1.0 and h.wilson(0, 5).low == 0.0
    assert math.isclose(h.wilson(5, 10).rate, 0.5)
    with pytest.raises(ValueError):
        h.wilson(3, 2)


def test_skeleton_first_block():
    assert h.skeleton("ABCDEFGHIJKLMN-OPQRSTUVWX-Y") == "ABCDEFGHIJKLMN"
    assert h.skeleton(None) is None and h.skeleton("short-XXX") is None


def _o(label, attached=(), truth=("T",), congener=False):
    return h.ClusterOutcome("c", label, frozenset(attached), frozenset(truth), congener)


def test_score_mode_counts():
    s = h.score_mode([
        _o("S1", ["T"]), _o("S1", ["X"]),  # one right one wrong
        _o("S2", ["X"], congener=True), _o("S2", ["X"]),  # congener counts only in the lenient figure
        _o("S3"), _o(None),
        _o("S1", ["Q"], truth=()),  # no truth: unscored
    ])
    assert (s["s1_precision"].k, s["s1_precision"].n) == (1, 2)
    assert (s["s2_precision"].k, s["s2_precision"].n) == (1, 2) and s["s2_precision_strict"].k == 0
    assert (s["recall"].k, s["recall"].n) == (1, 6)
    assert (s["s3_s4_rate"].k, s["s3_s4_rate"].n) == (2, 6)
    assert s["s1_unscored"] == 1 and s["clusters_with_truth"] == 6
    assert s["labels"]["S1"] == 3 and s["labels"]["none"] == 1


def test_s2_claim_check_reports_and_never_changes_policy():
    low = h.score_mode([_o("S2", ["X"]), _o("S2", ["T"])])
    c = h.s2_claim_check(low)
    assert c["status"] == "condition_met_decision_required" and c["changes_policy"] is False
    ok = h.score_mode([_o("S2", ["T"])] * 4)
    assert h.s2_claim_check(ok)["status"] == "condition_not_met"
    assert h.s2_claim_check(h.score_mode([]))["status"] == "not_measurable"
    assert TOOL_DEFAULTS["curated_match"]["s2_claim"] == "curated_analogue"  # only a recorded decision moves it


def test_threshold_is_the_decision_number():
    assert h.S2_REVERT_MIN_PRECISION == 0.80


# ---- the filter itself, on the synthetic world of the curated-match tests -------------------------------------------------------------------------------------------------------------
import curated_match_testkit as kit
from funsuite_bgc_np.bgc_annotate import curated_match as cm2

RULE = cm2.MatchRule.from_defaults()


def _label(taxid, mode):
    world = kit.catalog(mibig=[kit.mibig_entry("BGC9000001", kit.SIX, taxid=taxid)])
    rows = [kit.mibig_row("BGC9000001", kit.all_pairs(6), 6)]
    records = cm2.decide_bgc(kit.bgc(), rows, catalog=world, rule=RULE, relations=kit.FixedRelations(), excluded_relations=h.excluded_relations(mode))
    return records[0].label if records else None


@pytest.mark.parametrize(
    "taxid, relation, mode, left_out",
    [
        (1004, "R1", "exclude_strain", True),
        (1000, "R2", "exclude_strain", False),
        (1000, "R2", "exclude_species", True),
        (1001, "R3", "exclude_species", False),
        (1001, "R3", "exclude_genus", True),
        (1002, "R4", "exclude_genus", False),
        (999999, "not_assessed", "exclude_genus", False),  # no taxon: kept, never guessed
    ],
)
def test_entries_of_the_excluded_relations_are_left_out(taxid, relation, mode, left_out):
    assert _label(taxid, "none") is not None  # present without a hold-out
    assert (_label(taxid, mode) is None) is left_out


def test_mutants_of_the_modes_are_caught():
    # a mode that removed one relation too few or too many changes at least one case above
    assert _label(1004, "exclude_strain") is None and _label(1000, "exclude_strain") is not None
    assert _label(1001, "exclude_species") is not None and _label(1001, "exclude_genus") is None
