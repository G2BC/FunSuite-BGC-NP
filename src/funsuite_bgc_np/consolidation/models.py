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


class ADomainFeature(BaseModel):
    """Extracted catalytic domain feature (Adenylation or Acyltransferase) for substrate specificity prediction."""

    model_config = ConfigDict(extra="ignore")

    domain_id: str
    locus_tag: str
    domain_type: str = "A"  # "A" for Adenylation (NRPS), "AT" for Acyltransferase (PKS)
    gene_name: str | None = None
    start: int = 0
    end: int = 0
    strand: int = 1
    sequence: str | None = None
    predicted_substrate: str | None = None
    confidence: float | None = None
    signature_code: str | None = None  # Stachelhaus 10-residue code for A, ATSignature for AT
    alternative_substrates: list[dict[str, Any]] = Field(default_factory=list)
    tool: str = "MASPR"
    metadata: dict[str, Any] = Field(default_factory=dict)


class TierAStructurePrediction(BaseModel):
    """Tier A (Tractable Assembly Line) chemical structure prediction for a BGC."""

    model_config = ConfigDict(extra="ignore")

    bgc_id: str
    consensus_class: str
    tractability_tier: str = "Tier A"  # "Tier A" or "Bypassed"
    status: (
        str  # "Eligible - Processed", "Bypassed - Non-tractable assembly line", etc.
    )
    a_domains: list[ADomainFeature] = Field(default_factory=list)
    predicted_monomer_sequence: list[str] = Field(default_factory=list)
    predicted_structure_smiles: str | None = None
    predicted_structure_cyclic_smiles: list[str] = Field(default_factory=list)
    raichu_pathway_svg: str | None = None
    raichu_product_svg: str | None = None
    raichu_details: dict[str, Any] = Field(default_factory=dict)
    bgc_map_match_score: float | None = None  # Cross-attention matching probability P(SMILES | BGC)
    metadata: dict[str, Any] = Field(default_factory=dict)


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
    structure_prediction: TierAStructurePrediction | None = None
    chemical_classification: ChemicalClassification | None = None
    bioactivity_properties: BioactivityProperties | None = None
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


class Step2StructureReport(BaseModel):
    """Top-level database container for Step 2 Structure Prediction results."""

    model_config = ConfigDict(extra="ignore")

    sample_id: str
    created_at: str
    total_bgcs: int = 0
    tier_a_eligible_count: int = 0
    tier_a_bypassed_count: int = 0
    predictions: list[TierAStructurePrediction] = Field(default_factory=list)
    maspr_tsv_path: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ChemicalClassification(BaseModel):
    """Step 3: Chemical taxonomy and scaffold classification for a predicted natural product."""

    model_config = ConfigDict(extra="ignore")

    bgc_id: str
    predicted_structure_smiles: str | None = None
    classyfire_kingdom: str | None = None
    classyfire_superclass: str | None = None
    classyfire_class: str | None = None
    classyfire_subclass: str | None = None
    npclassifier_pathway: str | None = None
    npclassifier_superclass: str | None = None
    npclassifier_class: str | None = None
    mibig_chemical_class: str | None = None
    scaffold_family: str | None = None
    bgc_mac_prediction: str | None = None  # Top BGC-MAC attention class (e.g. NRP, Polyketide, Terpene)
    bgc_mac_probabilities: dict[str, float] | None = None  # Probabilities across 6 BGC-MAC classes
    confidence: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class Step3ClassificationReport(BaseModel):
    """Top-level database container for Step 3 Chemical Classification results."""

    model_config = ConfigDict(extra="ignore")

    sample_id: str
    created_at: str
    total_classified_bgcs: int = 0
    classifications: list[ChemicalClassification] = Field(default_factory=list)
    classification_tsv_path: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class BioactivityProperties(BaseModel):
    """Step 4: Bioactivity propensity and physicochemical/ADMET properties."""

    model_config = ConfigDict(extra="ignore")

    bgc_id: str
    predicted_structure_smiles: str | None = None
    # Physicochemical & drug-likeness properties
    molecular_weight: float | None = None
    logp: float | None = None
    tpsa: float | None = None
    hbd: int | None = None
    hba: int | None = None
    rotatable_bonds: int | None = None
    qed: float | None = None
    lipinski_violations: int = 0
    # Bioactivity propensity scores
    antibacterial_score: float | None = None
    antifungal_score: float | None = None
    cytotoxic_anticancer_score: float | None = None
    antiviral_score: float | None = None
    immunosuppressive_score: float | None = None
    predicted_targets: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Step4BioactivityReport(BaseModel):
    """Top-level database container for Step 4 Bioactivity and Properties results."""

    model_config = ConfigDict(extra="ignore")

    sample_id: str
    created_at: str
    total_evaluated_bgcs: int = 0
    predictions: list[BioactivityProperties] = Field(default_factory=list)
    bioactivity_tsv_path: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

