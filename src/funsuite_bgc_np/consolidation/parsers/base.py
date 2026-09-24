"""Base parser classes and raw intermediate representations for Step 1 tools."""

from __future__ import annotations

import csv
import json
import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..models import MethodLabel, ToolEvidence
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
    mibig_top_hit: dict[str, Any] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    gbk_path: Path | None = None

    def model_post_init(self, context: Any, /) -> None:
        if not self.standardized_class:
            self.standardized_class = standardize_product_class(self.raw_class)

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


class RawStarship(BaseModel):
    """Raw Starship giant mobile element extracted from Starfish."""

    model_config = ConfigDict(extra="ignore")

    element_id: str
    scaffold: str
    start: int
    end: int
    strand: int = 1
    captain_locus: str | None = None
    captain_family: str | None = None
    dr_sequence: str | None = None
    has_dr: bool = False
    cargo_genes: list[str] = Field(default_factory=list)
    bgc_classes: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class RawStarfishCaptain(BaseModel):
    """Candidate Starship captain from a single-genome ``starfish`` run (T31).

    One ``tyr``-tagged gene of the ``sketch`` BED: a tyrosine-recombinase gene that metaeuk
    predicted and the starfish YR profiles confirmed. It is not an element: starfish delimits
    elements only against empty sites in other genomes, so ``boundaries`` can only be ``None``
    and a neighbourhood span is never an element boundary. Coordinates are 1-based inclusive.
    """

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    tool_name: Literal["starfish"] = "starfish"
    gene_id: str
    contig: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    strand: Literal[1, -1]
    #: ``sketch`` neighbourhood (BED column 7) without the genomeID prefix, e.g. ``s00001``.
    neighbourhood_id: str
    #: Span of every BED row of that neighbourhood: sketch neighbourhood, not element boundaries.
    neighbourhood_start: int = Field(ge=1)
    neighbourhood_end: int = Field(ge=1)
    #: ``predicted``: a new metaeuk gene; ``existing``: the input gene model it was lifted over to.
    gene_origin: Literal["predicted", "existing"]
    #: Profile name of the best ``YRsuperfams.p1-512.hmm`` hit, verbatim; ``None`` without a hit.
    captain_family: str | None = None
    family_evalue: float | None = None
    family_bitscore: float | None = None
    method: MethodLabel
    boundaries: None = None
    boundary_method: Literal["not_computed"] = "not_computed"
    scope: Literal["single-genome"] = "single-genome"

    @model_validator(mode="after")
    def _check_spans(self) -> RawStarfishCaptain:
        if self.start > self.end:
            raise ValueError(f"{self.gene_id}: start {self.start} > end {self.end}")
        if not self.neighbourhood_start <= self.start <= self.end <= self.neighbourhood_end:
            raise ValueError(
                f"{self.gene_id}: {self.start}-{self.end} lies outside its neighbourhood "
                f"{self.neighbourhood_id} ({self.neighbourhood_start}-{self.neighbourhood_end})"
            )
        return self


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
        """Parse raw output artifacts into a list of standardized RawBGCs."""
        ...
