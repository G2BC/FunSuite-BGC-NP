"""The ``Orig. start`` / ``Orig. end`` of an antiSMASH region GenBank, read in one place (T442, audit C01).

antiSMASH writes the region's Biopython location into the ``##antiSMASH-Data-START##`` structured comment of
``<record>.regionNNN.gbk`` (``antismash/common/secmet/features/region/helpers.py``, ``_build_annotations``). The
numbers are a Biopython location, so they carry its fuzzy markers: a region grown over a CASSIS subregion starts
at a partial gene feature and says ``Orig. start :: <2273972`` (``NC_007199.1.region004`` of *A. fumigatus*
Af293). The marker is not part of the number. ``int("<2273972")`` raised, a reader that swallowed that error
took the file as having no origin and read its domains and CDS relative to the file (16 of the 43 Af293 region
files). Every reader of the comment (BGC Mining consolidation, Chemical Structure region selection and harvest, the routing
evidence) goes through :func:`read_region_bounds`.

A comment that is there and cannot be read raises :class:`AntismashRegionCommentError` naming the file; nothing
falls back to an origin of 0. A record with no ``Orig.`` key at all (a record-level GenBank, or a sliced file)
gives ``None``: it is read as written, which each caller says in its own words.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: Keys of the ``antiSMASH-Data`` block (Biopython parses it into ``annotations["structured_comment"]``).
ORIG_START_KEY = "Orig. start"
ORIG_END_KEY = "Orig. end"
#: A number antiSMASH writes: digits, with at most one leading ``<`` or ``>``, Biopython's fuzzy markers.
_ORIG_VALUE = re.compile(r"^(?P<marker>[<>])?(?P<number>\d+)$")


class AntismashRegionCommentError(ValueError):
    """The ``Orig. start`` / ``Orig. end`` comment of a region GenBank is there and cannot be read."""


@dataclass(frozen=True)
class RegionBounds:
    """The region's Biopython location in its parent record: ``start`` 0-based, ``end`` exclusive.

    ``start_fuzzy`` / ``end_fuzzy`` say that antiSMASH wrote the bound with a ``<`` or ``>`` (a partial feature
    at that end); the number is then the feature's visible bound.
    """

    start: int
    end: int
    start_fuzzy: bool = False
    end_fuzzy: bool = False

    @property
    def span(self) -> tuple[int, int]:
        """The 1-based inclusive span in the parent record: ``Orig. start + 1`` .. ``Orig. end``."""
        return self.start + 1, self.end


def parse_orig_coordinate(value: Any, key: str, source: Path | str | None = None) -> tuple[int, bool]:
    """``(number, fuzzy)`` of one ``Orig.`` value, ``<2273972`` giving ``(2273972, True)``; raises on any other text."""
    text = str(value).strip()
    match = _ORIG_VALUE.match(text)
    if match is None:
        raise AntismashRegionCommentError(
            f"antiSMASH region GenBank {_where(source)}has an unreadable '{key}' value {text!r} in its "
            "antiSMASH-Data comment (expected a whole number, optionally after '<' or '>')"
        )
    return int(match["number"]), match["marker"] is not None


def read_region_bounds(record: Any, source: Path | str | None = None) -> RegionBounds | None:
    """The ``Orig.`` bounds of a parsed antiSMASH record, or ``None`` when it carries neither key.

    ``source`` (the file's name) is only for the error. Raises :class:`AntismashRegionCommentError` when a key
    is there and its value cannot be read, or when only one of the two is.
    """
    block = (record.annotations.get("structured_comment") or {}).get("antiSMASH-Data") or {}
    present = [key for key in (ORIG_START_KEY, ORIG_END_KEY) if key in block]
    if not present:
        return None
    if len(present) == 1:
        raise AntismashRegionCommentError(
            f"antiSMASH region GenBank {_where(source)}has '{present[0]}' but not "
            f"'{ORIG_END_KEY if present[0] == ORIG_START_KEY else ORIG_START_KEY}' in its antiSMASH-Data comment"
        )
    start, start_fuzzy = parse_orig_coordinate(block[ORIG_START_KEY], ORIG_START_KEY, source)
    end, end_fuzzy = parse_orig_coordinate(block[ORIG_END_KEY], ORIG_END_KEY, source)
    return RegionBounds(start, end, start_fuzzy, end_fuzzy)


def _where(source: Path | str | None) -> str:
    return f"{Path(source).name} " if source else ""
