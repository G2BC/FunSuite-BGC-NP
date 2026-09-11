"""Base parser classes and raw intermediate representations for Step 1 tools."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..models import ToolEvidence
from ..ontology import standardize_product_class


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


class BaseParser(ABC):
    """Abstract base parser for tool output directories."""

    tool_name: str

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
