"""Base parser classes and raw intermediate representations for Step 1 tools."""

from __future__ import annotations

import csv
import json
import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..models import FunbgcsSimilarBgc, MethodLabel, StarfishCaptain, ToolEvidence
from ..ontology import standardize_product_class

logger = logging.getLogger(__name__)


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
