"""Target Pydantic data schemas for the FungiBGC Consolidated Database."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ToolEvidence(BaseModel):
    """Lossless provenance tracking of an individual tool's prediction."""

    model_config = ConfigDict(extra="ignore")

    tool_name: str
    original_id: str
    raw_class: str
    start: int
    end: int
    score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class GeneFeature(BaseModel):
    """Consolidated gene feature inside a biosynthetic gene cluster."""

    model_config = ConfigDict(extra="ignore")

    locus_tag: str
    gene_name: str | None = None
    product: str | None = None
    start: int
    end: int
    strand: int
    function: str = "biosynthetic"
    is_core: bool = False
    is_tailoring: bool = False
    ec_numbers: list[str] = Field(default_factory=list)
    busco: list[str] = Field(default_factory=list)
    pfam: list[str] = Field(default_factory=list)
    interpro: list[str] = Field(default_factory=list)
    kegg: list[str] = Field(default_factory=list)
    eggnog: list[str] = Field(default_factory=list)
    cog: list[str] = Field(default_factory=list)
    go_terms: list[str] = Field(default_factory=list)
    secreted: list[str] = Field(default_factory=list)
    membrane: list[str] = Field(default_factory=list)
    protease: list[str] = Field(default_factory=list)
    cazyme: list[str] = Field(default_factory=list)
    db_xrefs: list[str] = Field(default_factory=list)
    annotations: dict[str, Any] = Field(default_factory=dict)
    domains: list[dict[str, Any]] = Field(default_factory=list)
    origins: list[ToolEvidence] = Field(default_factory=list)


class MobilomeContext(BaseModel):
    """Cross-referenced mobile element (Starship) context for a BGC."""

    model_config = ConfigDict(extra="ignore")

    is_starship_linked: bool
    element_id: str | None = None
    captain_gene: str | None = None
    distance_to_bgc: int = -1
    tir_boundaries: tuple[int, int] | None = None


class ConsolidatedBGC(BaseModel):
    """Unified consensus BGC synthesizing predictions from across the tool ensemble."""

    model_config = ConfigDict(extra="ignore")

    consolidated_id: str
    scaffold: str
    consensus_class: str
    consensus_tier: str  # "High", "Medium", "Low"
    max_start: int
    max_end: int
    organism: str | None = None
    strain: str | None = None
    cassis_boundaries: tuple[int, int] | None = None
    genes: list[GeneFeature] = Field(default_factory=list)
    tool_predictions: list[ToolEvidence] = Field(default_factory=list)
    mobilome: MobilomeContext
    gcf_id: str | None = None
    mibig_top_hit: dict[str, Any] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ConsolidatedSampleReport(BaseModel):
    """Top-level database container for a consolidated sample."""

    model_config = ConfigDict(extra="ignore")

    sample_id: str
    assembly_id: str | None = None
    organism: str | None = None
    taxonomy: list[str] = Field(default_factory=list)
    strain: str | None = None
    tax_id: str | None = None
    created_at: str
    tools_detected: list[str] = Field(default_factory=list)
    total_consolidated_bgcs: int = 0
    tier_summary: dict[str, int] = Field(default_factory=dict)
    class_summary: dict[str, int] = Field(default_factory=dict)
    bgcs: list[ConsolidatedBGC] = Field(default_factory=list)
    mobilome_elements: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

