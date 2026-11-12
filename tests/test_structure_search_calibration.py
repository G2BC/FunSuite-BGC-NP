"""T287 split (b): the calibration record of the structure search's label rule (``resources/structure_search/label_calibration.json``).

The record holds the setting the user chose at gate G4 (2026-11-12, "S1B") and the numbers it was chosen on (the study's records and their re-measure with this package's label tables), each rate with its
n and Wilson interval; the maintainer's runs (the study over 9,523 proteins, the replay of this package's rule) are not repeated here. What is tested is the record as a record, as for the TCDB floors
(``tests/test_tcdb_floor_calibration.py``): its layout, its internal consistency, that every interval is the Wilson interval of its counts, that the setting it states is the one in
``TOOL_DEFAULTS["structure_search"]``, and that the plan's criteria for the setting hold in it (precision at least 0.90 at superfamily level, under 1 % of the decoys labelled).
"""

from __future__ import annotations

import json
from importlib import resources
from typing import Any

import pytest

from funsuite_bgc_np.bgc_annotate import structure_label as sl
from funsuite_bgc_np.bgc_annotate.virulence_calibration import wilson_interval
from funsuite_bgc_np.defaults import TOOL_DEFAULTS


def record() -> dict[str, Any]:
    text = (resources.files("funsuite_bgc_np") / "resources" / "structure_search" / "label_calibration.json").read_text(encoding="utf-8")
    return json.loads(text)


def rates(node: Any, path: str = ""):
    """Every ``{"k", "n", "value", "wilson95"}`` cell of the measurements, with its path."""
    if isinstance(node, dict):
        if {"k", "n", "value", "wilson95"} <= set(node):
            yield path, node
        else:
            for key, value in node.items():
                yield from rates(value, f"{path}/{key}")


class TestTheRecord:
    def test_the_setting_is_the_one_the_code_uses(self):
        setting = record()["setting"]
        section = {key: value for key, value in TOOL_DEFAULTS["structure_search"].items() if key not in ("scope", "scopes")}
        assert setting == section
        assert sl.Settings.from_defaults(TOOL_DEFAULTS["structure_search"]).guard_bits == setting["guard_bits"]

    def test_it_names_who_decided_it_and_what_the_study_ran(self):
        found = record()
        assert found["decided"]["by"] == "the user" and found["decided"]["on"] == "2026-11-12" and "S1B" in found["decided"]["words"]
        assert found["setting_in_the_study"] == {"level": "SF or FAM", "dbs": "all4", "e": 0.001, "bits": 150, "cov": 0.3, "cons": 0, "idr": "any", "guard": [0.15, 250]}
        assert found["files"] and found["commands"] and found["limits"]

    def test_every_rate_is_the_wilson_interval_of_its_counts_and_a_cell_under_the_minimum_n_holds_no_rate(self):
        found = record()
        minimum = found["calibration_min_n"]
        assert minimum == TOOL_DEFAULTS["calibration_min_n"]["default"] == 30
        seen = 0
        for path, cell in rates(found["measurements"]):
            seen += 1
            k, n = cell["k"], cell["n"]
            assert 0 <= k <= n, path
            low, high = wilson_interval(k, n)
            assert cell["value"] == pytest.approx(k / n, abs=5e-5), path
            assert cell["wilson95"] == [pytest.approx(low, abs=6e-5), pytest.approx(high, abs=6e-5)], path
            assert n >= minimum, f"{path}: n = {n} is under the minimum a calibration cell needs ({minimum})"
        assert seen == 2 * 2 * 9  # two label tables, two levels, nine rates each

    def test_the_plan_s_criteria_hold_for_the_packages_label_tables(self):
        found = record()["measurements"]["with_this_packages_label_tables"]
        sf = found["superfamily"]
        assert sf["truth_precision"]["wilson95"][0] >= 0.90, "precision at superfamily level"
        assert sf["decoys_labelled"]["value"] < 0.01, "decoys labelled"
        assert (sf["truth_precision"]["k"], sf["truth_precision"]["n"]) == (2244, 2266)
        assert (sf["decoys_labelled"]["k"], sf["decoys_labelled"]["n"]) == (10, 2000)
        assert (sf["dark_representatives_labelled"]["k"], sf["dark_representatives_labelled"]["n"]) == (817, 4997)
        assert (sf["captains_labelled"]["k"], sf["captains_labelled"]["n"]) == (37, 40)
        assert sum(sf["dark_labels_by_winning_database"].values()) == 817
        family = found["family"]
        assert (family["truth_precision"]["k"], family["truth_precision"]["n"]) == (2219, 2270)
        assert (family["dark_representatives_labelled"]["k"], family["decoys_labelled"]["k"]) == (784, 10)

    def test_the_studys_own_label_tables_gave_the_numbers_of_the_decision(self):
        found = record()["measurements"]["with_the_studys_label_tables"]
        assert (found["superfamily"]["truth_precision"]["k"], found["superfamily"]["truth_precision"]["n"]) == (2244, 2265)
        assert (found["superfamily"]["decoys_labelled"]["k"], found["superfamily"]["dark_representatives_labelled"]["k"]) == (11, 828)
        assert (found["family"]["decoys_labelled"]["k"], found["family"]["dark_representatives_labelled"]["k"]) == (10, 784)

    def test_the_replay_is_consistent_and_every_difference_is_a_tie(self):
        replay = record()["replay"]
        assert replay["proteins"] == 9523
        for level in ("superfamily", "family"):
            part = replay[level]
            assert part["identical_label_and_winning_hit"] + part["different"] == replay["proteins"], level
            assert part["same_labelled_ness_and_unit_set"] >= part["identical_label_and_winning_hit"], level
        assert replay["dark_representatives_labelled"] == 817 and replay["decoys_labelled"] == 10
        assert "tie" in replay["cause_of_every_difference"]
