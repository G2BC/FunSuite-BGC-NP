"""The calibration of the TCDB transporter floors and its record (T538, the transporter part of T282; spec ``docs/bgc_annotate.md`` §21).

The ``tcdb`` annotator (:mod:`.tcdb`) transfers a TC family from DIAMOND's best hit at three floors, ``tcdb_family_min_identity``,
``tcdb_family_min_q_coverage`` and ``tcdb_family_min_t_coverage`` (``TOOL_DEFAULTS["bgc_annotate"]``). Until T538 they were provisional
(identity and query coverage the annotation pack's, target coverage the *R. edulis* report's). ``tests/benchmark/tcdb_floor_calibration.py``
(a maintainer script, never run by a pipeline) measures what every setting of a grid of the three floors does to fungal proteins whose
transporter status is known independently of FunSuite, chooses the floors by :func:`choose_floors` and writes the measurement to
``resources/tcdb/floor_calibration.json``, the record this module reads. The proteins are the pinned Swiss-Prot Fungi release's: as
positives the reviewed entries TCDB lists as transporters or with experimental transport evidence, and, for the clade the BGC genes come
from (Pezizomycotina), the reviewed entries with a transmembrane helix whose transport function Swiss-Prot curated by similarity; as
negatives the reviewed entries with an experimentally evidenced non-transport function. Each is searched against TCDB with the hold-out of
the script's docstring.

Nothing here runs at annotation time: the floors in ``TOOL_DEFAULTS`` are the numbers the record chose, and
``tests/test_tcdb_floor_calibration.py`` keeps the two equal and the choice reproducible from the record's grid. This module is the
rule and the layout, so that the script and the test share them.

**The rule** (:func:`choose_floors`; the PI's priority, "do not miss a real transporter", as a computation): among the grid's points, those
that call a TC family for at least :data:`TARGET_RECALL` of the *known transporters of the target clade that have a transmembrane helix*
(the proteins that reach the transmembrane check of reconciliation's P7 and of T522's transport rule), and, among those, the one with the
highest *precision of the end-to-end call* (a TC family is called AND the protein has a transmembrane helix) over the experimentally
evidenced gold set; among the points within :data:`PRECISION_TIE` of that precision, the one with the highest recall, then the highest
floors. The target and the tie are stated, not derived: the record keeps the whole grid and the choice for other targets, so a reader who
wants another trade-off reads it from there.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib import resources
from typing import Any

from ..consolidation.models import heuristic_method

#: ``method`` of the calibration record: a FunSuite measurement over DIAMOND's hits to TCDB.
METHOD = heuristic_method("tcdb-floor-calibration")
#: The record's place under the package resources, and the version of its layout.
RECORD_FILE = ("tcdb", "floor_calibration.json")
RECORD_FORMAT = "1"
#: The three family floors, in the order the grid and the record list them, and the ``TOOL_DEFAULTS["bgc_annotate"]`` key of each.
FLOOR_KEYS: tuple[str, ...] = ("identity", "q_coverage", "t_coverage")
TOOL_DEFAULT_KEYS: dict[str, str] = {
    "identity": "tcdb_family_min_identity",
    "q_coverage": "tcdb_family_min_q_coverage",
    "t_coverage": "tcdb_family_min_t_coverage",
}
#: The share of the target clade's known transporters (with a transmembrane helix) that must get a TC family, and how close to the best
#: precision a point must be to compete on recall.
TARGET_RECALL = 0.99
PRECISION_TIE = 0.005


class CalibrationError(ValueError):
    """The calibration record breaks its layout (a maintainer script wrote it wrongly, or it was edited by hand)."""


def end_to_end_sensitivity(counts: Mapping[str, int]) -> float | None:
    """Of the gold transporters with a transmembrane helix, the share a TC family is called for (``None``: there is none)."""
    n = counts["tp_tm"] + counts["fn_tm"]
    return None if n == 0 else counts["tp_tm"] / n


def end_to_end_precision(counts: Mapping[str, int]) -> float | None:
    """Of the gold proteins with a transmembrane helix a TC family is called for, the share that are transporters (``None``: no call)."""
    n = counts["tp_tm"] + counts["fp_tm"]
    return None if n == 0 else counts["tp_tm"] / n


def target_recall(counts: Mapping[str, int]) -> float | None:
    """Of the target clade's known transporters with a transmembrane helix, the share a TC family is called for."""
    n = counts["target_tp"] + counts["target_fn"]
    return None if n == 0 else counts["target_tp"] / n


@dataclass(frozen=True)
class Candidate:
    """A point of the grid as the rule reads it: its floors and the two numbers it ranks them by."""

    floors: tuple[float, float, float]
    recall: float
    precision: float


def candidates(points: Sequence[Mapping[str, Any]]) -> list[Candidate]:
    """The grid's points that have both numbers, in the record's order."""
    out = []
    for point in points:
        recall, precision = target_recall(point["counts"]), end_to_end_precision(point["counts"])
        if recall is not None and precision is not None:
            out.append(Candidate(tuple(float(point["floors"][key]) for key in FLOOR_KEYS), recall, precision))  # type: ignore[arg-type]
    return out


def choose(grid: Sequence[Candidate], recall_target: float = TARGET_RECALL) -> Candidate:
    """The rule over ``grid`` (see the module docstring). Raises :class:`CalibrationError` when no point reaches ``recall_target``."""
    eligible = [c for c in grid if c.recall >= recall_target - 1e-12]
    if not eligible:
        raise CalibrationError(f"no point of the grid calls a TC family for {recall_target:.3f} of the target clade's known transporters")
    best = max(c.precision for c in eligible)
    contenders = [c for c in eligible if c.precision >= best - PRECISION_TIE - 1e-12]
    # equal recall too: the strictest floors (identity first, then query coverage, then target coverage)
    return max(contenders, key=lambda c: (round(c.recall, 12), c.floors))


def choose_floors(points: Sequence[Mapping[str, Any]], recall_target: float = TARGET_RECALL) -> dict[str, float]:
    """The floors the rule chooses on a record's ``grid.points`` (each ``{"floors": {...}, "counts": {...}}``)."""
    chosen = choose(candidates(points), recall_target)
    return dict(zip(FLOOR_KEYS, chosen.floors, strict=True))


# --------------------------------------------------------------------------- the record


@dataclass(frozen=True)
class FloorCalibration:
    """The record as the tests and the docs read it: the floors it chose, the ones it replaced, the size of the gold set, the
    record's sha256."""

    chosen: Mapping[str, float]
    provisional: Mapping[str, float]
    positives: int
    negatives: int
    sha256: str
    record: Mapping[str, Any]


def parse_record(raw: bytes | str) -> FloorCalibration:
    """The record as written. Raises :class:`CalibrationError` when the layout is wrong."""
    data = raw if isinstance(raw, bytes) else raw.encode("utf-8")
    try:
        record = json.loads(data.decode("utf-8"))
    except ValueError as exc:
        raise CalibrationError(f"the TCDB floor calibration is not JSON: {exc}") from exc
    if not isinstance(record, dict) or record.get("format") != RECORD_FORMAT:
        raise CalibrationError(f"the TCDB floor calibration is not format {RECORD_FORMAT}")
    if record.get("method") != METHOD:
        raise CalibrationError(f"the TCDB floor calibration's method is {record.get('method')!r}, not {METHOD}")
    for key in ("chosen", "provisional"):
        floors = record.get(key)
        if not isinstance(floors, dict) or set(floors) != set(FLOOR_KEYS) or not all(isinstance(v, (int, float)) for v in floors.values()):
            raise CalibrationError(f"the TCDB floor calibration's {key} does not give the floors {FLOOR_KEYS}")
    grid = (record.get("grid") or {}).get("points")
    if not isinstance(grid, list) or not grid:
        raise CalibrationError("the TCDB floor calibration has no grid")
    gold = record.get("gold") or {}
    return FloorCalibration(
        chosen={key: float(record["chosen"][key]) for key in FLOOR_KEYS},
        provisional={key: float(record["provisional"][key]) for key in FLOOR_KEYS},
        positives=int((gold.get("counts") or {}).get("positives") or 0),
        negatives=int((gold.get("counts") or {}).get("negatives") or 0),
        sha256=hashlib.sha256(data).hexdigest(),
        record=record,
    )


def record_bytes() -> bytes | None:
    """The package's calibration record as written, or ``None`` when there is none."""
    node = resources.files("funsuite_bgc_np").joinpath("resources")
    for part in RECORD_FILE:
        node = node.joinpath(part)
    return node.read_bytes() if node.is_file() else None


def load_record() -> FloorCalibration | None:
    """The package's calibration record, parsed, or ``None`` when there is none."""
    data = record_bytes()
    return None if data is None else parse_record(data)


def record_problems(calibration: FloorCalibration) -> list[str]:
    """What is inconsistent inside the record (empty: nothing): the floors it chose are the rule's choice on its own grid, and are
    on the grid."""
    problems: list[str] = []
    points = calibration.record["grid"]["points"]
    try:
        rule = choose_floors(points, float((calibration.record.get("criterion") or {}).get("target_recall", TARGET_RECALL)))
    except CalibrationError as exc:
        return [str(exc)]
    if any(abs(rule[key] - calibration.chosen[key]) > 1e-9 for key in FLOOR_KEYS):
        problems.append(f"the rule chooses {rule} on the record's grid, the record says {dict(calibration.chosen)}")
    return problems
