"""Which report Step 3 and Step 4 read, and the error a missing or unreadable one is (T136).

Steps 3 and 4 read the report of the step before them and fall back to an earlier one (Step 3:
Step 2's, then Step 1's; Step 4: Step 3's, then Step 2's, then Step 1's). The fall-back is
documented and useful: a Step 1 report can still be classified by its MIBiG hit and by BGC-MAC. What
it must not be is silent, and a sample with no report at all must not end in a Python traceback.
:class:`ReportInputError` is the one error of all three cases (no report, a file that is not JSON,
JSON of another shape): ``funsuite chemical-classification`` and ``funsuite bioactivity-properties`` report it as a usage
error (exit status 2, the way ``funsuite chemical-structure`` answers a missing input) and name the file or
directory and the command that writes the report.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

#: The Step 1 report of a sample, relative to its directory (``funsuite bgc-mining`` / ``consolidate``).
BGC_MINING_REPORT = Path("consolidated") / "fungi_bgc_consolidated.json"

#: The Step 1 report with Step 2's structures merged in, written beside Step 2's report.
BGC_MINING_WITH_STRUCTURES_REPORT = Path("structures") / "fungi_bgc_consolidated_with_structures.json"

#: The Step 2 report (``funsuite chemical-structure``).
CHEMICAL_STRUCTURE_REPORT = Path("structures") / "step2_predictions.json"

#: The Step 3 report (``funsuite chemical-classification``).
CHEMICAL_CLASSIFICATION_REPORT = Path("classification") / "step3_classification.json"


class ReportInputError(ValueError):
    """The report a step reads is missing, is not JSON, or is not a FunSuite report (T136)."""


def first_report(sample_dir: Path, chain: Sequence[Path], *, next_command: str) -> Path:
    """The first file of ``chain`` (relative to ``sample_dir``) that exists.

    Raises :class:`ReportInputError` naming ``sample_dir``, every file looked for and
    ``next_command``, the command that writes the report the step expects.
    """
    for relative in chain:
        if (sample_dir / relative).is_file():
            return sample_dir / relative
    looked_for = ", ".join(relative.as_posix() for relative in chain)
    raise ReportInputError(f"No report in {sample_dir}: looked for {looked_for}. {next_command}")


def read_report(path: Path) -> Any:
    """The JSON document in ``path``; a file that cannot be read or parsed is a :class:`ReportInputError`."""
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:  # ValueError: JSONDecodeError and UnicodeDecodeError
        raise ReportInputError(f"Cannot read {path} as a JSON report: {exc}") from exc


def require_object_list(raw_data: Any, keys: Sequence[str], source: Path, *, reports: str) -> str:
    """The first of ``keys`` that holds a list of objects in ``raw_data``, the JSON of ``source``.

    ``reports`` names what the step accepts (used in the message). A document that is not an
    object, holds none of the keys, or holds a list with an entry that is not an object, is a
    :class:`ReportInputError` saying what was found instead of raising ``AttributeError`` later.
    """
    if not isinstance(raw_data, dict):
        raise ReportInputError(
            f"{source} is not a FunSuite report: expected a JSON object ({reports}), "
            f"found {type(raw_data).__name__}"
        )
    for key in keys:
        value = raw_data.get(key)
        if isinstance(value, list):
            if any(not isinstance(entry, dict) for entry in value):
                raise ReportInputError(
                    f"{source} is not a FunSuite report: every entry of its `{key}` list must be a JSON object"
                )
            return key
    found = ", ".join(sorted(raw_data)) or "no keys"
    raise ReportInputError(f"{source} is not a FunSuite report: expected {reports}; its keys are: {found}")
