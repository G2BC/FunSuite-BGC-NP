"""T723 (T460; board decision 83, the user's answer of 2026-11-07): the minimum n of a calibration statistic, in one module.

A statistic of fewer than 30 items (one number for every stage, provisional) is never printed: its cell says "not assessed at this depth" and carries no rate and no interval. The module
(``funsuite_bgc_np/minimum_n.py``) is the one reader of ``TOOL_DEFAULTS["calibration_min_n"]``; ``ec_calibration`` and ``virulence_calibration`` read it. The toy truths here are a few genes
(AGENTS.md's rule: the smallest data that shows the behaviour); the boundary is 29 and 30 items.
"""

from __future__ import annotations

import inspect
import json
from importlib import resources
from pathlib import Path

import pytest

from funsuite_bgc_np import minimum_n as mn
from funsuite_bgc_np.bgc_annotate import ec_calibration as cal
from funsuite_bgc_np.bgc_annotate import ec_consensus as ec_con
from funsuite_bgc_np.bgc_annotate import virulence_calibration as vc
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS

REPO = Path(__file__).resolve().parents[1]
TABLE = TOOL_DEFAULTS["calibration_min_n"]


class TestTheTable:
    def test_the_number_is_the_users_30_for_every_stage_provisional_and_a_constant_of_the_code(self) -> None:
        assert TABLE["default"] == 30 and TABLE["overrides"] == {} and TABLE["curation_status"] == "provisional"
        assert "calibration_min_n" in FIXED_SECTIONS  # no flag, no config key
        assert mn.stages() == ("ec_consensus", "virulence_floor")
        assert {stage: mn.minimum_for(stage) for stage in mn.stages()} == {"ec_consensus": 30, "virulence_floor": 30}

    def test_an_unknown_stage_raises_and_never_gets_a_silent_default(self) -> None:
        with pytest.raises(mn.MinimumNError, match="no stage of the minimum-n rule"):
            mn.minimum_for("tcdb_floor")
        with pytest.raises(ValueError):  # a ValueError, for a caller that catches that
            mn.minimum_for("")

    def test_an_override_moves_one_stage_and_a_broken_table_is_refused(self) -> None:
        section = {**TABLE, "overrides": {"ec_consensus": 50}}
        assert mn.minimum_for("ec_consensus", section) == 50 and mn.minimum_for("virulence_floor", section) == 30
        for broken in (
            {**TABLE, "default": 0},
            {**TABLE, "default": True},
            {**TABLE, "default": 2.5},
            {**TABLE, "stages": []},
            {**TABLE, "stages": ["a", "a"]},
            {**TABLE, "overrides": {"nowhere": 5}},
            {**TABLE, "overrides": {"ec_consensus": 0}},
            {**TABLE, "overrides": []},
        ):
            with pytest.raises(mn.MinimumNError):
                mn.minimum_for("ec_consensus", broken)

    def test_a_caller_s_own_number_is_held_to_the_same_rules(self) -> None:
        assert mn.check(1) == 1
        for bad in (0, -3, 1.5, True, None):
            with pytest.raises(mn.MinimumNError):
                mn.check(bad)  # type: ignore[arg-type]


class TestTheCell:
    def test_below_the_minimum_a_cell_prints_the_text_and_no_number(self) -> None:
        calls = []

        def statistic():
            calls.append(1)
            return {"precision": 1.0}

        cell = mn.cell(29, 30, statistic, what="gene(s)")
        assert cell == {"status": "not_assessed", "n": 29, "min_n": 30, "text": "not assessed at this depth", "reason": "29 gene(s), fewer than the 30 a cell needs (T723)"}
        assert calls == [], "the statistic of a cell below the minimum is not even computed"

    def test_at_the_minimum_the_statistic_is_the_cell(self) -> None:
        assert mn.cell(30, 30, {"precision": 0.9, "recall": 0.5}) == {"status": "assessed", "n": 30, "precision": 0.9, "recall": 0.5}
        assert mn.cell(31, 30, lambda: {"precision": 0.9}) == {"status": "assessed", "n": 31, "precision": 0.9}

    def test_a_printed_statistic_is_replaced_below_the_minimum(self) -> None:
        assert mn.text_of("0.90 [0.74, 0.97]", 30, 30) == "0.90 [0.74, 0.97]"
        assert mn.text_of("1.00 [0.21, 1.00]", 1, 30) == mn.NOT_ASSESSED_AT_DEPTH == "not assessed at this depth"
        assert mn.enough(30, 30) and not mn.enough(29, 30)

    def test_every_comparison_of_the_module_is_tested(self) -> None:
        """Mutants of the module's two boundaries: ``n < minimum`` and ``n >= minimum`` must each change an answer of this file."""
        source = inspect.getsource(mn)
        for old, new in (("if n < check(minimum):", "if n <= check(minimum):"), ("return n >= check(minimum)", "return n > check(minimum)"), ("return statistic_text if enough(n, minimum)", "return statistic_text if not enough(n, minimum)")):
            assert old in source
            namespace: dict = {"__name__": "mutant"}
            exec(compile("from __future__ import annotations\n" + source.replace("from __future__ import annotations\n", "", 1).replace("from .defaults", "from funsuite_bgc_np.defaults").replace(old, new, 1), "<mutant>", "exec"), namespace)  # noqa: S102 - a test of the test
            m = type("M", (), {k: namespace[k] for k in ("cell", "text_of", "enough")})
            at_minimum = m.cell(30, 30, {"x": 1}) == mn.cell(30, 30, {"x": 1})
            below = m.cell(29, 30, {"x": 1}) == mn.cell(29, 30, {"x": 1})
            printed = m.text_of("s", 30, 30) == "s" and m.text_of("s", 29, 30) == mn.NOT_ASSESSED_AT_DEPTH
            assert not (at_minimum and below and printed and m.enough(30, 30) and not m.enough(29, 30)), f"no test catches {old!r} -> {new!r}"


def _truth(count: int, *, ec: str = "1.14.14.1", identity: float = 0.82) -> tuple[list, dict]:
    """``count`` genes of one identity bin, each with the reference EC ``ec`` and a decision that names it (so every assessed cell has a precision of 1.0)."""
    truth = [cal.Truth(f"G{i}", frozenset({ec}), identity) for i in range(count)]
    decisions = {t.gene: ec_con.EcDecision(ec=(ec,), votes=()) for t in truth}
    return truth, decisions


class TestTheEcCalibrationReadsIt:
    def test_the_default_is_the_rule_a_cell_of_29_genes_is_not_assessed_and_one_of_30_is(self) -> None:
        truth, decisions = _truth(29)
        report = cal.calibrate(decisions, truth)
        cell = report["cells"]["consensus"][">=0.70"]["4"]
        assert report["min_n"] == 30
        assert cell["status"] == "not_assessed" and cell["text"] == "not assessed at this depth" and cell["n"] == 29 and cell["min_n"] == 30
        assert not {"precision", "recall", "predicted", "targets", "true_positives"} & set(cell), "no rate leaks out of a cell below the minimum"
        truth, decisions = _truth(30)
        cell = cal.calibrate(decisions, truth)["cells"]["consensus"][">=0.70"]["4"]
        assert cell["status"] == "assessed" and cell["n"] == 30 and cell["precision"] == 1.0 and cell["recall"] == 1.0 and "text" not in cell

    def test_every_cell_of_a_small_truth_is_not_assessed_and_an_empty_bin_too(self) -> None:
        truth, decisions = _truth(3)
        report = cal.calibrate(decisions, truth)
        statuses = {cell["status"] for by_bin in report["cells"].values() for by_depth in by_bin.values() for cell in by_depth.values()}
        assert statuses == {"not_assessed"}
        assert report["cells"]["consensus"]["<0.30"]["3"]["n"] == 0  # a bin with no gene is not assessed either, never a rate of 0 / 0

    def test_a_caller_may_pass_a_number_and_the_sweep_follows_the_rule(self) -> None:
        truth, decisions = _truth(3)
        assert cal.calibrate(decisions, truth, min_n=3)["cells"]["consensus"][">=0.70"]["4"]["status"] == "assessed"
        with pytest.raises(ValueError, match="minimum n"):
            cal.calibrate(decisions, truth, min_n=0)
        assert inspect.signature(cal.sweep).parameters["min_n"].default is None
        assert cal.STAGE == "ec_consensus"


class TestTheVirulenceCalibrationReadsIt:
    def test_its_floor_is_the_rule_and_the_shipped_records_still_say_30(self) -> None:
        assert vc.MIN_QUERIES == mn.minimum_for("virulence_floor") == 30
        records = sorted((resources.files("funsuite_bgc_np") / "resources" / "virulence").iterdir(), key=lambda path: path.name)
        found = {}
        for path in records:
            if path.name.endswith("_calibration.json"):
                data = json.loads(path.read_text(encoding="utf-8"))
                if "min_queries" in data.get("criterion", {}):
                    found[path.name] = data["criterion"]["min_queries"]
        assert found and set(found.values()) == {vc.MIN_QUERIES}, found  # no record moves: a change of the rule is a change of every record


class TestTheDocsSayIt:
    @pytest.mark.parametrize("path", ["docs/bgc_annotate.md", "CLAUDE.md"])
    def test_the_rule_is_documented(self, path: str) -> None:
        text = (REPO / path).read_text(encoding="utf-8")
        assert "minimum_n" in text and "not assessed at this depth" in text
