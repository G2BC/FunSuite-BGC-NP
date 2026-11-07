"""Base parser classes and raw intermediate representations for BGC Mining tools."""

from __future__ import annotations

import csv
import json
import logging
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..models import (
    AntismashStructure,
    CassisBoundaryEvidence,
    FunbgcsSimilarBgc,
    MethodLabel,
    MibigPredictionSearch,
    StarfishCaptain,
    ToolEvidence,
)
from ..ontology import standardize_product_class

logger = logging.getLogger(__name__)

#: A Biopython parse error quotes the feature it stopped in, which can run to many lines; a value
#: read from a file can be as long. A parser note holds at most this much of either (T149, T166).
_MAX_NOTE_TEXT_CHARS = 200


def one_line(text: str) -> str:
    """``text`` on one line and at most ``_MAX_NOTE_TEXT_CHARS`` long, for a parser note."""
    text = " ".join(text.split())
    if len(text) > _MAX_NOTE_TEXT_CHARS:
        text = text[: _MAX_NOTE_TEXT_CHARS - 3].rstrip() + "..."
    return text


def error_text(exc: BaseException) -> str:
    """``<type>: <message>`` on one line, for a parser note (T149)."""
    return f"{type(exc).__name__}: {one_line(str(exc))}"


@dataclass(frozen=True)
class EvidenceProblem:
    """A file that is there and could not be read (a missing file is not one): what to tell the reader.

    The FunBGCeX analysis reader (:func:`~funsuite_bgc_np.consolidation.parsers.funbgcex.read_funbgcex_table`) returns
    them; Chemical Structure's routing evidence (``routing_evidence.py``, T227) records them as ``routing-evidence``
    warnings and consolidation's FunBGCeX parser as run notes (T327).
    """

    message: str
    file: str | None = None


def read_json_report(file_path: Path) -> tuple[Any, str | None]:
    """``(data, None)``, or ``(None, "<why>")`` for a JSON file that cannot be read (T149, T166).

    ``json.load`` raises ``JSONDecodeError`` for a cut or corrupt file and ``UnicodeDecodeError``
    for bad bytes (both are ``ValueError``), ``OSError`` for an unreadable one; an empty file is a
    ``JSONDecodeError`` too, but is named as what it is. Unlike :func:`safe_read_json`, which logs
    the error and returns ``None``, the reason comes back, so that a parser can say it in
    :meth:`BaseParser.run_notes`.
    """
    try:
        if file_path.stat().st_size == 0:
            return None, "is empty (0 bytes)"
        with open(file_path, encoding="utf-8") as fh:
            return json.load(fh), None
    except (OSError, ValueError) as exc:
        return None, f"cannot be read ({error_text(exc)})"


def read_tabular_report(
    file_path: Path, delimiter: str = "\t"
) -> tuple[list[dict[str, str | None]], str | None]:
    """``(rows, None)``, or ``([], "<why>")`` for a delimited file that cannot be read (T166).

    Reads exactly as :func:`safe_read_tabular` does and, like :func:`read_json_report`, returns the
    reason. A file that holds only its header is ``([], None)``: that is a readable file with no
    row. A row shorter than the header has ``None`` for the columns it lacks (``csv.DictReader``'s
    ``restval``).
    """
    try:
        if file_path.stat().st_size == 0:
            return [], "is empty (0 bytes)"
        with open(file_path, encoding="utf-8", errors="replace") as fh:
            reader = csv.DictReader(fh, delimiter=delimiter)
            return [row for row in reader if row], None
    except (OSError, ValueError, csv.Error) as exc:
        return [], f"cannot be read ({error_text(exc)})"


def integer_field(record: Mapping[str, Any], field: str, default: int) -> tuple[int | None, str | None]:
    """``(int, None)`` for ``int(record.get(field, default))``, or ``(None, "<why>")`` (T166).

    The reason names the field and its value, for a parser note about a record it drops.
    ``int()`` raises ``ValueError`` for a text that is not an integer (``'abc'``, ``''``,
    ``'1.0'``), ``TypeError`` for ``None`` (the column a short row lacks, a JSON ``null``) or a list,
    and ``OverflowError`` for the ``Infinity`` that Python's ``json`` accepts.
    """
    value = record.get(field, default)
    try:
        return int(value), None
    except (ValueError, TypeError, OverflowError):
        if value is None:
            return None, f"{field} is missing"
        return None, f"{field} {one_line(repr(value))} is not an integer"


def safe_read_json(file_path: Path) -> Any | None:
    """Safely read and deserialize a JSON file with error trapping and size checks."""
    if not file_path.is_file() or file_path.stat().st_size == 0:
        return None
    try:
        with open(file_path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError, json.JSONDecodeError) as e:
        logger.warning("Failed to read JSON from %s: %s", file_path, e)
        return None


def safe_read_tabular(file_path: Path, delimiter: str = "\t") -> list[dict[str, str]]:
    """Safely read delimited tabular records with error trapping and empty checks."""
    if not file_path.is_file() or file_path.stat().st_size == 0:
        return []
    try:
        with open(file_path, encoding="utf-8", errors="replace") as fh:
            reader = csv.DictReader(fh, delimiter=delimiter)
            return [row for row in reader if row]
    except (OSError, ValueError, csv.Error) as e:
        logger.warning("Failed to read tabular data from %s: %s", file_path, e)
        return []


class RawBGC(BaseModel):
    """Raw BGC prediction extracted from an individual mining tool."""

    model_config = ConfigDict(extra="ignore")

    tool_name: str
    original_id: str
    scaffold: str
    start: int
    end: int
    raw_class: str
    standardized_class: str = ""
    score: float | None = None
    method: MethodLabel | None = None
    core_genes: list[str] = Field(default_factory=list)
    all_genes: list[str] = Field(default_factory=list)
    domains: list[dict[str, Any]] = Field(default_factory=list)
    gene_annotations: dict[str, dict[str, Any]] = Field(default_factory=dict)
    #: A MIBiG reference cluster only (antiSMASH's KnownClusterBlast, or FunSuite's search in
    #: ``mibig_blast.py``); the search skips a BGC that already carries one (T134).
    mibig_top_hit: dict[str, Any] | None = None
    #: FunBGCeX's own "Similar BGC", an entry of the FunBGCs database (not MIBiG): kept apart so
    #: that the MIBiG search still covers the BGC (T134).
    funbgcs_similar_bgc: FunbgcsSimilarBgc | None = None
    #: What the MIBiG search did for this prediction (T444): set by ``mibig_blast.annotate_raw_bgcs_with_mibig`` on every candidate it saw, ``None`` when
    #: no search ran. The merger rolls it up into ``ConsolidatedBGC.mibig_search``; ``to_evidence`` leaves it out of the record's ``ToolEvidence``.
    mibig_search: MibigPredictionSearch | None = None
    #: The CASSIS predictions that come with this record (T259): the subregions antiSMASH's own CASSIS predicted
    #: inside an antiSMASH region, or the one cluster a ``CASSIS`` (``cassis.pl``) record is. Boundary evidence
    #: only: the merger lists them on the consolidated BGC (``ConsolidatedBGC.cassis_boundary_evidence``) and never
    #: counts them as a tool prediction; ``to_evidence`` leaves them out of the record's ``ToolEvidence``.
    cassis_boundary_evidence: list[CassisBoundaryEvidence] = Field(default_factory=list)
    #: An antiSMASH region only (T443 part c): its protoclusters, candidate clusters and the curated entries its KnownClusterBlast
    #: paired genes with, read from the JSON. ``None`` for any other tool, and for a region read from its GenBank because the JSON could
    #: not be (the GenBank carries neither the candidate clusters' members nor the pairings). The split rule reads it; ``to_evidence``
    #: leaves it out of the record's ``ToolEvidence``.
    antismash_structure: AntismashStructure | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    gbk_path: Path | None = None

    def model_post_init(self, context: Any, /) -> None:
        if not self.standardized_class:
            self.standardized_class = standardize_product_class(self.raw_class)

    @property
    def has_span(self) -> bool:
        """True when the record locates a BGC on its scaffold (1-based inclusive ``start <= end``).

        A record without a span (``start`` or ``end`` of 0, as CoreFinder's gene-role summaries
        are) is never a candidate BGC: it is not merged, staged for BiG-SCAPE or searched against
        MIBiG, and only contributes gene roles (T108).
        """
        return self.start > 0 and self.end >= self.start

    def to_evidence(self) -> ToolEvidence:
        """Convert to lossless ToolEvidence schema."""
        meta = dict(self.metadata)
        if self.core_genes:
            meta["core_genes"] = self.core_genes
        if self.all_genes:
            meta["all_genes"] = self.all_genes
        return ToolEvidence(
            tool_name=self.tool_name,
            original_id=self.original_id,
            raw_class=self.raw_class,
            start=self.start,
            end=self.end,
            score=self.score,
            method=self.method,
            metadata=meta,
        )


class RawStarfishCaptain(StarfishCaptain):
    """Candidate Starship captain from a single-genome ``starfish`` run (T31).

    One ``tyr``-tagged gene of the ``sketch`` BED: a tyrosine-recombinase gene that metaeuk
    predicted and the starfish YR profiles confirmed. It is not an element: starfish delimits
    elements only against empty sites in other genomes, so ``boundaries`` can only be ``None``
    and a neighbourhood span is never an element boundary. Coordinates are 1-based inclusive.

    The fields are the report's :class:`~funsuite_bgc_np.consolidation.models.StarfishCaptain`
    (T77); the parser's record only rejects unknown keys and validates every assignment.
    """

    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class BaseParser(ABC):
    """Abstract base parser for tool output directories."""

    tool_name: str
    #: Result-directory names this parser also owns when they differ from ``tool_name`` (the
    #: ETL matches directories by name before calling :meth:`can_parse`).
    output_dir_names: tuple[str, ...] = ()

    @abstractmethod
    def can_parse(self, tool_dir: Path) -> bool:
        """Return True if tool_dir contains complete results for this tool."""
        ...

    @abstractmethod
    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        """Parse raw output artifacts into a list of standardized RawBGCs.

        ``known_scaffolds`` is the set of the assembly's record ids, never the keys of the
        loaded record dictionary (those include unversioned lookup aliases, T107). A parser
        names each record by ``standardize_scaffold_name(name, known_scaffolds)``.
        """
        ...

    def run_notes(self) -> list[str]:
        """What the last :meth:`parse` call has to say about a run that gave fewer predictions than
        its output suggests (T141): one sentence per anchor, record or cluster the parser read and
        did not turn into a :class:`RawBGC`. Recorded by consolidation in
        ``metadata.tool_runs[<tool>].notes``. A parser with nothing to say keeps this default, ``[]``.
        """
        return []
