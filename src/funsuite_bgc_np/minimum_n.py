"""The minimum number of items a calibration statistic needs, in one place (T723, T460; board decision 83).

T441's design (board decision 56, Q8) asks every calibration statistic to carry a minimum n: a cell with fewer items prints "not assessed at this depth", never a rate or an interval (a
leave-own-genus-out cell of three genes would otherwise print a precision of 1.00). The user's answer of 2026-11-07 fixed the number: **30 items, one number for every stage, provisional**
(``TOOL_DEFAULTS["calibration_min_n"]``, ``curation_status`` ``provisional``; a Wilson interval at n = 30 is about +-0.15 wide at 0.9). This module is the one reader of that table and the one
place that decides whether a cell has enough items and what it prints when it has not:

* :func:`minimum_for` the number for a stage (a stage the table does not list is an error, never a silent default);
* :func:`cell` a cell: the statistic, or a ``not_assessed`` cell that carries :data:`NOT_ASSESSED_AT_DEPTH`;
* :func:`text_of` the printed form of a statistic that is already a string.

**Who reads it.** ``bgc_annotate/ec_calibration.py`` (stage ``ec_consensus``, its ``min_n`` is this number unless a caller passes another) and ``bgc_annotate/virulence_calibration.py`` (stage
``virulence_floor``: its ``MIN_QUERIES`` is this number, and the shipped records keep ``min_queries: 30``, which a test keeps equal). **Who does not (yet).** ``bgc_annotate/curated_holdout.py``
``Interval.text()`` prints a rate and a Wilson interval for any n >= 1 and writes that text into T607's recorded ``holdout.json``: pointing it here would change recorded text, so it is left for the
card that re-runs T607 on the held-out genomes (T441 part (b)); likewise the TCDB, GPI-proxy and resistance harnesses (precision and recall at a chosen point, or a Wilson interval and a PPV floor), which
do not print a cell by n today. The module is pure: it reads the table and nothing else.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from .defaults import TOOL_DEFAULTS

#: What a cell prints when it has too few items.
NOT_ASSESSED_AT_DEPTH = "not assessed at this depth"
#: ``method`` label of the rule, for a report that wants to say what decided a cell.
METHOD = "funsuite-heuristic:minimum-n"


class MinimumNError(ValueError):
    """An unknown stage, or a table that breaks its own rules."""


def _table(section: Mapping[str, Any] | None = None) -> Mapping[str, Any]:
    table = TOOL_DEFAULTS["calibration_min_n"] if section is None else section
    default = table.get("default")
    if isinstance(default, bool) or not isinstance(default, int) or default < 1:
        raise MinimumNError(f"TOOL_DEFAULTS['calibration_min_n']['default'] is {default!r}: a whole number of at least 1")
    stages = table.get("stages")
    if not isinstance(stages, (list, tuple)) or not stages or len(set(stages)) != len(stages) or not all(isinstance(name, str) and name for name in stages):
        raise MinimumNError(f"TOOL_DEFAULTS['calibration_min_n']['stages'] is {stages!r}: a non-empty list of stage names, each once")
    overrides = table.get("overrides")
    if not isinstance(overrides, Mapping):
        raise MinimumNError(f"TOOL_DEFAULTS['calibration_min_n']['overrides'] is {overrides!r}: a mapping from a stage to its number")
    for name, value in overrides.items():
        if name not in stages:
            raise MinimumNError(f"TOOL_DEFAULTS['calibration_min_n']['overrides'] names the stage {name!r}, which 'stages' does not list")
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise MinimumNError(f"TOOL_DEFAULTS['calibration_min_n']['overrides'][{name!r}] is {value!r}: a whole number of at least 1")
    return table


def stages(section: Mapping[str, Any] | None = None) -> tuple[str, ...]:
    """The stages that read the rule, in the table's order."""
    return tuple(_table(section)["stages"])


def minimum_for(stage: str, section: Mapping[str, Any] | None = None) -> int:
    """The fewest items a cell of ``stage`` needs: the stage's override, else the table's ``default`` (30). A stage the table does not list raises :class:`MinimumNError`: a new stage is added
    to ``TOOL_DEFAULTS["calibration_min_n"]["stages"]`` on purpose, never reached by a silent default."""
    table = _table(section)
    if stage not in table["stages"]:
        raise MinimumNError(f"{stage!r} is no stage of the minimum-n rule (TOOL_DEFAULTS['calibration_min_n']['stages']: {', '.join(table['stages'])}); add it there")
    return int(table["overrides"].get(stage, table["default"]))


def check(minimum: int) -> int:
    """``minimum`` when it is a number a cell can need (a whole number of at least 1), else :class:`MinimumNError`: a caller that passes its own number is held to the table's rules."""
    if isinstance(minimum, bool) or not isinstance(minimum, int) or minimum < 1:
        raise MinimumNError(f"the minimum n is a whole number of at least 1, not {minimum!r}")
    return minimum


def enough(n: int, minimum: int) -> bool:
    """Whether ``n`` items reach the minimum."""
    return n >= check(minimum)


def not_assessed(n: int, minimum: int, *, what: str = "item(s)") -> dict[str, Any]:
    """The cell of a statistic with too few items: no number, the fixed text, and the reason with both counts. ``what`` names what is counted ("gene(s) with a reference EC of 3 fields in the bin")."""
    return {
        "status": "not_assessed",
        "n": n,
        "min_n": check(minimum),
        "text": NOT_ASSESSED_AT_DEPTH,
        "reason": f"{n} {what}, fewer than the {minimum} a cell needs (T723)",
    }


def cell(n: int, minimum: int, statistic: Mapping[str, Any] | Callable[[], Mapping[str, Any]], *, what: str = "item(s)") -> dict[str, Any]:
    """A report cell: ``{"status": "assessed", "n", **statistic}`` when ``n`` reaches ``minimum``, else :func:`not_assessed`. ``statistic`` is the mapping of numbers, or a function that makes it, **called
    only when the cell is assessed** (a cell below the minimum computes no rate, so none can leak into a report)."""
    if n < check(minimum):
        return not_assessed(n, minimum, what=what)
    numbers = statistic() if callable(statistic) else statistic
    return {"status": "assessed", "n": n, **numbers}


def text_of(statistic_text: str, n: int, minimum: int) -> str:
    """The printed form of a statistic whose items number ``n``: ``statistic_text`` at the minimum or above, :data:`NOT_ASSESSED_AT_DEPTH` below it."""
    return statistic_text if enough(n, minimum) else NOT_ASSESSED_AT_DEPTH


__all__ = [
    "METHOD",
    "MinimumNError",
    "NOT_ASSESSED_AT_DEPTH",
    "cell",
    "check",
    "enough",
    "minimum_for",
    "not_assessed",
    "stages",
    "text_of",
]
