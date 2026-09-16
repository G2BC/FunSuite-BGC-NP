"""Step 2: Structure Prediction — Tier A Tractability Gate & MASPR Integration.

This module initiates Step 2 of the FunSuite-BGC-NP pipeline, translating consolidated
biosynthetic gene cluster (BGC) predictions into candidate chemical structures.

Biological Logic (The Tractability Gate):
----------------------------------------
Non-Ribosomal Peptide Synthetases (NRPS) and Type I Polyketide Synthases (T1PKS)
function as modular assembly-line multi-enzymes. Their catalytic domains operate
with strict collinear logic: the sequence of enzymatic modules in the genomic coding
sequence directly dictates the sequence of monomers incorporated into the chemical
product. In NRPS assembly lines, Adenylation (A) domains serve as the gatekeepers,
specifically recognizing and activating individual amino acid building blocks.

Because this collinear assembly-line logic provides a deterministic mapping between
domain sequence and chemical monomer sequence, these pathways are computationally
"tractable" (designated as Tier A).

Conversely, other fungal secondary metabolite classes (such as terpenes, iterative
polyketides like HR-PKS/NR-PKS that reuse catalytic domains cyclically, indole
alkaloids, ribosomally synthesized peptides, and tailoring-dominated pathways) do not
adhere to collinear domain-to-monomer collinearity. Attempting direct linear monomer
assembly on these non-assembly-line pathways results in biological hallucinations.
Therefore, the Tractability Gate automatically routes only collinear assembly lines
(NRPS, T1PKS, and Hybrid PKS-NRPS) to Tier A structure prediction, while gracefully
bypassing all other classes with explicit provenance tagging.

Architecture & Modularity:
-------------------------
External prediction engines (such as MASPR for A-domain substrate specificity,
and future additions like RAIChU, RODEO, or PRISM) are integrated using the Strategy
Pattern via the `BaseTierATool` abstract base class. This allows future contributors
to plug and play new structure prediction tools without modifying the core routing
logic or data contracts.
"""

from __future__ import annotations

import csv
import json
import logging
import re
import shutil
from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, ClassVar

from .consolidation.models import (
    ADomainFeature,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    GeneFeature,
    Step2StructureReport,
    TierAStructurePrediction,
)

logger = logging.getLogger("funsuite.step2")
if not logger.handlers:
    handler = logging.StreamHandler()
    formatter = logging.Formatter("[%(asctime)s] [%(levelname)s] [Step 2] %(message)s")
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


# ==============================================================================
# 1. THE TRACTABILITY GATE (Routing Engine)
# ==============================================================================


class TractabilityGate:
    """Biological routing engine for assembly-line chemical structure prediction.

    Evaluates whether a biosynthetic gene cluster operates via a collinear
    assembly-line mechanism (NRPS, Type I PKS, or Hybrid PKS-NRPS) suitable for
    deterministic monomer-by-monomer structure prediction (Tier A).
    """

    # Canonical classes eligible for collinear assembly-line structure prediction
    TIER_A_CLASSES: ClassVar[set[str]] = {
        "NRPS",
        "T1PKS",
        "TYPE I PKS",
        "TYPE 1 PKS",
        "HYBRID PKS-NRPS",
        "PKS-NRPS",
        "NRPS-PKS",
        "PKS/NRPS",
        "NRPS/PKS",
    }

    STATUS_ELIGIBLE = "Eligible - Processed"
    STATUS_BYPASSED = "Bypassed - Non-tractable assembly line"

    @classmethod
    def normalize_class(cls, raw_class: str | None) -> str:
        """Normalize secondary metabolite class string for consistent evaluation.

        Args:
            raw_class: Raw classification string (e.g., 'Hybrid PKS-NRPS', 'nrps').

        Returns:
            Normalized uppercase string with unified delimiters.
        """
        if not raw_class:
            return "UNKNOWN"
        cleaned = raw_class.strip().upper()
        # Normalize separators: underscores, slashes, and excess spaces to single dash
        cleaned = re.sub(r"[\s_]+", " ", cleaned)
        return cleaned

    @classmethod
    def is_tier_a_eligible(cls, consensus_class: str | None) -> bool:
        """Determine whether a consensus BGC product class is eligible for Tier A.

        Args:
            consensus_class: Secondary metabolite class from Step 1 consolidation.

        Returns:
            True if the BGC is an NRPS, Type I PKS, or Hybrid assembly line.
        """
        if not consensus_class:
            return False

        norm = cls.normalize_class(consensus_class)

        # 1. Direct match against canonical Tier A classes
        if norm in cls.TIER_A_CLASSES:
            return True

        # 2. Check for explicit NRPS or T1PKS tokens while excluding non-tractable variants
        # e.g., HR-PKS (Highly Reducing PKS) and NR-PKS (Non-Reducing PKS) are iterative
        # and non-collinear, whereas T1PKS (modular) is collinear.
        is_hybrid = ("PKS" in norm and "NRPS" in norm) or "HYBRID" in norm
        is_nrps = "NRPS" in norm and not any(
            neg in norm for neg in ("NRPS-LIKE", "RIPP", "TERPENE")
        )
        is_t1pks = bool(re.search(r"\b(T1PKS|TYPE\s*I\s*PKS|MODULAR\s*PKS)\b", norm))

        if is_hybrid or is_nrps or is_t1pks:
            # Exclude standalone iterative PKS classes
            return norm not in {"HR-PKS", "NR-PKS", "PKS-OTHER", "TERPENE", "INDOLE"}

        return False

    @classmethod
    def route_bgc(cls, bgc: ConsolidatedBGC) -> tuple[bool, str]:
        """Route a consolidated BGC through the Tractability Gate.

        Args:
            bgc: The ConsolidatedBGC instance to inspect.

        Returns:
            Tuple of (is_eligible, status_message).
        """
        eligible = cls.is_tier_a_eligible(bgc.consensus_class)
        status = cls.STATUS_ELIGIBLE if eligible else cls.STATUS_BYPASSED
        return eligible, status


# ==============================================================================
# 2. STRATEGY PATTERN: BASE TIER A TOOL INTERFACE
# ==============================================================================


class BaseTierATool(ABC):
    """Abstract Base Class for Tier A structure prediction tools.

    Implements the Strategy Pattern, allowing modular integration of diverse
    downstream engines (e.g., MASPR for A-domain specificity, RAIChU for enzymatic
    tailoring assembly, RODEO, PRISM) without altering core routing logic.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the prediction tool."""
        ...

    @property
    @abstractmethod
    def version(self) -> str:
        """Version of the prediction tool."""
        ...

    @abstractmethod
    def extract_features(self, bgc: ConsolidatedBGC) -> list[ADomainFeature]:
        """Extract catalytic domain features required by this tool from a BGC.

        Args:
            bgc: Eligible ConsolidatedBGC.

        Returns:
            List of domain feature objects.
        """
        ...

    @abstractmethod
    def predict(
        self,
        bgc: ConsolidatedBGC,
        domains: list[ADomainFeature],
        precomputed_file: Path | str | None = None,
        **kwargs: Any,
    ) -> list[ADomainFeature]:
        """Run or parse predictions and attach results to domain features.

        Args:
            bgc: The target ConsolidatedBGC.
            domains: Extracted domain features from this BGC.
            precomputed_file: Optional path to external tool output file.
            **kwargs: Extra parameters for tool execution.

        Returns:
            List of updated ADomainFeature instances with predicted substrates.
        """
        ...

    @abstractmethod
    def parse_output(self, output_path: Path | str) -> dict[str, dict[str, Any]]:
        """Parse pre-generated or newly executed tool output files.

        Args:
            output_path: Path to tool result file (TSV, CSV, or JSON).

        Returns:
            Dictionary mapping domain_id or locus_tag to prediction dictionaries.
        """
        ...


# ==============================================================================
# 3. MASPR INTEGRATION (A-Domain Substrate Specificity Prediction)
# ==============================================================================


class MasprRunner(BaseTierATool):
    """MASPR (Modeling A-domain Specificity using Protein Representations) Runner.

    Identifies and isolates Adenylation (A) domains in eligible NRPS and Hybrid
    clusters, predicts their activated amino acid substrates, and maps predictions
    back to the structured Pydantic schema.
    """

    A_DOMAIN_SIGNATURES: tuple[str, ...] = (
        "AMP-binding",
        "A-domain",
        "A_domain",
        "Adenylation",
        "PF00501",
    )

    def __init__(self, executable_path: str | Path | None = None) -> None:
        """Initialize MasprRunner.

        Args:
            executable_path: Optional path to the MASPR CLI executable.
        """
        self._executable = Path(executable_path) if executable_path else None

    @property
    def name(self) -> str:
        """Tool name identifier."""
        return "MASPR"

    @property
    def version(self) -> str:
        """Tool version identifier."""
        return "v1.0.0"

    def is_available(self) -> bool:
        """Check if MASPR executable is available on PATH or configured."""
        if self._executable and self._executable.is_file():
            return True
        return shutil.which("maspr") is not None

    def extract_features(self, bgc: ConsolidatedBGC) -> list[ADomainFeature]:
        """Scan genes in an eligible BGC and isolate Adenylation (A) domains.

        Sorts genes by genomic start position to preserve collinear assembly-line order.
        Identifies A-domains via Pfam (PF00501), domain annotations (AMP-binding),
        and gene product descriptors.

        Args:
            bgc: Eligible ConsolidatedBGC instance.

        Returns:
            List of ADomainFeature instances ordered collinearly.
        """
        a_domains: list[ADomainFeature] = []

        # Sort genes collinearly by genomic start coordinate
        sorted_genes = sorted(bgc.genes, key=lambda g: g.start)

        for gene in sorted_genes:
            gene_a_count = 0

            # 1. Check structured domain annotations from Step 1 tools
            if gene.domains:
                for idx, dom in enumerate(gene.domains, start=1):
                    dom_name = str(
                        dom.get("domain", "")
                        or dom.get("name", "")
                        or dom.get("id", "")
                    )
                    if any(
                        sig.lower() in dom_name.lower()
                        for sig in self.A_DOMAIN_SIGNATURES
                    ):
                        gene_a_count += 1
                        dom_id = f"{gene.locus_tag}_A{gene_a_count}"
                        d_start = int(dom.get("start", gene.start))
                        d_end = int(dom.get("end", gene.end))
                        seq = dom.get("sequence") or self._extract_subsequence(
                            gene, d_start, d_end
                        )

                        a_domains.append(
                            ADomainFeature(
                                domain_id=dom_id,
                                locus_tag=gene.locus_tag,
                                gene_name=gene.gene_name,
                                start=d_start,
                                end=d_end,
                                strand=gene.strand,
                                sequence=seq,
                                tool=self.name,
                                metadata={
                                    "source": dom.get("source", "Step1_Domain"),
                                    "original_domain": dom_name,
                                },
                            )
                        )

            # 2. Check Pfam accessions (PF00501 is AMP-binding / Adenylation)
            if gene_a_count == 0 and gene.pfam:
                has_pf00501 = any("PF00501" in p.upper() for p in gene.pfam)
                if has_pf00501:
                    gene_a_count += 1
                    dom_id = f"{gene.locus_tag}_A{gene_a_count}"
                    seq = self._extract_gene_translation(gene)
                    a_domains.append(
                        ADomainFeature(
                            domain_id=dom_id,
                            locus_tag=gene.locus_tag,
                            gene_name=gene.gene_name,
                            start=gene.start,
                            end=gene.end,
                            strand=gene.strand,
                            sequence=seq,
                            tool=self.name,
                            metadata={"source": "Pfam_PF00501"},
                        )
                    )

            # 3. Fallback: Check gene functional annotations or product descriptors
            if (
                gene_a_count == 0
                and gene.product
                and any(
                    t in gene.product.lower()
                    for t in ("non-ribosomal peptide", "nrps", "synthetase")
                )
                and (gene.is_core or gene.function in {"core", "biosynthetic"})
            ):
                gene_a_count += 1
                dom_id = f"{gene.locus_tag}_A{gene_a_count}"
                seq = self._extract_gene_translation(gene)
                a_domains.append(
                    ADomainFeature(
                        domain_id=dom_id,
                        locus_tag=gene.locus_tag,
                        gene_name=gene.gene_name,
                        start=gene.start,
                        end=gene.end,
                        strand=gene.strand,
                        sequence=seq,
                        tool=self.name,
                        metadata={"source": "Product_Heuristic"},
                    )
                )

        logger.debug(
            "Isolated %d A-domain(s) from BGC %s (%s)",
            len(a_domains),
            bgc.consolidated_id,
            bgc.consensus_class,
        )
        return a_domains

    def _extract_gene_translation(self, gene: GeneFeature) -> str | None:
        """Extract amino acid sequence translation from gene annotations if present."""
        if not gene.annotations:
            return None
        trans = gene.annotations.get("translation")
        if isinstance(trans, list) and trans:
            return str(trans[0]).strip()
        if isinstance(trans, str):
            return trans.strip()
        return None

    def _extract_subsequence(
        self, gene: GeneFeature, start: int, end: int
    ) -> str | None:
        """Extract subsequence corresponding to domain coordinates if full translation exists."""
        full_seq = self._extract_gene_translation(gene)
        if not full_seq:
            return None
        # Approximate amino acid coordinate translation if domain coordinates are genomic
        if start >= gene.start and end <= gene.end:
            rel_start = max(0, (start - gene.start) // 3)
            rel_end = min(len(full_seq), (end - gene.start + 1) // 3)
            if rel_end > rel_start:
                return full_seq[rel_start:rel_end]
        return full_seq

    def parse_output(self, output_path: Path | str) -> dict[str, dict[str, Any]]:
        """Parse MASPR output file (TSV, CSV, or JSON format).

        Expected TSV/CSV format:
            domain_id   predicted_substrate confidence  alternative_substrates
            PECM_000174_A1  Val 0.92    Leu:0.05,Ala:0.02
            ...

        Args:
            output_path: Path to the MASPR prediction file.

        Returns:
            Dictionary mapping domain_id (or locus_tag) to parsed substrate predictions.
        """
        p = Path(output_path).expanduser().resolve()
        if not p.is_file():
            raise FileNotFoundError(f"MASPR output file not found: {p}")

        results: dict[str, dict[str, Any]] = {}

        # 1. Parse JSON format
        if p.suffix.lower() == ".json":
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                # May be a direct map { "domain_id": { "substrate": "Val", ... } }
                # or { "predictions": [...] }
                pred_list = data.get("predictions", data)
                if isinstance(pred_list, list):
                    for item in pred_list:
                        k = (
                            item.get("domain_id")
                            or item.get("locus_tag")
                            or item.get("id")
                        )
                        if k:
                            results[str(k)] = item
                elif isinstance(pred_list, dict):
                    for k, v in pred_list.items():
                        if isinstance(v, dict):
                            results[str(k)] = v
                        elif isinstance(v, str):
                            results[str(k)] = {"substrate": v, "confidence": 1.0}
            return results

        # 2. Parse Delimited Format (TSV / CSV)
        delimiter = "\t" if p.suffix.lower() in {".tsv", ".tab"} else ","
        with open(p, "r", encoding="utf-8") as f:
            # Peek for delimiter if unsure
            first_line = f.readline()
            f.seek(0)
            if "\t" in first_line:
                delimiter = "\t"
            elif "," in first_line:
                delimiter = ","

            reader = csv.DictReader(f, delimiter=delimiter)
            for row in reader:
                # Find key: domain_id, locus_tag, or id
                key = (
                    row.get("domain_id")
                    or row.get("domain")
                    or row.get("locus_tag")
                    or row.get("gene_id")
                    or row.get("id")
                )
                if not key:
                    continue

                substrate = (
                    row.get("predicted_substrate")
                    or row.get("substrate")
                    or row.get("amino_acid")
                    or row.get("prediction")
                    or "Unknown"
                )

                conf_raw = row.get("confidence") or row.get("score") or row.get("prob")
                try:
                    conf = float(conf_raw) if conf_raw is not None else None
                except ValueError:
                    conf = None

                # Parse alternative substrates if present (e.g. "Leu:0.05,Ala:0.02")
                alt_raw = (
                    row.get("alternative_substrates") or row.get("alternatives") or ""
                )
                alternatives: list[dict[str, Any]] = []
                if alt_raw:
                    for alt_part in alt_raw.split(","):
                        alt_part = alt_part.strip()
                        if ":" in alt_part:
                            s_name, s_score = alt_part.split(":", 1)
                            try:
                                alternatives.append(
                                    {
                                        "substrate": s_name.strip(),
                                        "confidence": float(s_score.strip()),
                                    }
                                )
                            except ValueError:
                                alternatives.append(
                                    {"substrate": s_name.strip(), "confidence": None}
                                )
                        elif alt_part:
                            alternatives.append(
                                {"substrate": alt_part, "confidence": None}
                            )

                results[key.strip()] = {
                    "substrate": substrate.strip(),
                    "confidence": conf,
                    "alternative_substrates": alternatives,
                }

        logger.debug(
            "Parsed %d MASPR prediction record(s) from %s", len(results), p.name
        )
        return results

    def predict(
        self,
        bgc: ConsolidatedBGC,
        domains: list[ADomainFeature],
        precomputed_file: Path | str | None = None,
        **kwargs: Any,
    ) -> list[ADomainFeature]:
        """Predict or map substrate specificity for A-domains in this BGC.

        Args:
            bgc: The target ConsolidatedBGC.
            domains: Extracted A-domain features.
            precomputed_file: Optional path to pre-generated MASPR prediction file.
            **kwargs: Extra parameters.

        Returns:
            List of ADomainFeature instances populated with predicted substrates.
        """
        if not domains:
            return []

        predictions: dict[str, dict[str, Any]] = {}
        if precomputed_file:
            predictions = self.parse_output(precomputed_file)

        # Map predictions to domains by domain_id or locus_tag
        updated_domains: list[ADomainFeature] = []
        for idx, dom in enumerate(domains, start=1):
            pred_data = predictions.get(dom.domain_id) or predictions.get(dom.locus_tag)

            if pred_data:
                substrate = pred_data.get("substrate", "Unknown")
                conf = pred_data.get("confidence")
                alts = pred_data.get("alternative_substrates", [])
            else:
                # Default fallback when running without precomputed file or binary
                substrate = dom.predicted_substrate or "Unassigned"
                conf = dom.confidence
                alts = dom.alternative_substrates

            updated_dom = dom.model_copy(
                update={
                    "predicted_substrate": substrate,
                    "confidence": conf,
                    "alternative_substrates": alts,
                    "tool": self.name,
                }
            )
            updated_domains.append(updated_dom)

        return updated_domains


# ==============================================================================
# 4. STEP 2 STRUCTURE PREDICTOR ORCHESTRATOR
# ==============================================================================


class Step2StructurePredictor:
    """Orchestrator for Step 2 Structure Prediction.

    Coordinates the Tractability Gate routing, execution of active Tier A tools,
    and synthesis of standardized TierAStructurePrediction results.
    """

    def __init__(self, tools: Sequence[BaseTierATool] | None = None) -> None:
        """Initialize Step 2 Structure Predictor.

        Args:
            tools: Optional custom sequence of BaseTierATool instances.
                   Defaults to [MasprRunner()].
        """
        self._tools: list[BaseTierATool] = list(tools) if tools else [MasprRunner()]

    def register_tool(self, tool: BaseTierATool) -> None:
        """Register a new Tier A structure prediction tool plugin.

        Args:
            tool: BaseTierATool implementation.
        """
        self._tools.append(tool)
        logger.info("Registered Tier A tool plugin: %s (%s)", tool.name, tool.version)

    @property
    def registered_tools(self) -> list[BaseTierATool]:
        """List of all registered Tier A tools."""
        return list(self._tools)

    def predict_bgc(
        self,
        bgc: ConsolidatedBGC,
        maspr_file: Path | str | None = None,
        **kwargs: Any,
    ) -> TierAStructurePrediction:
        """Process a single consolidated BGC through Step 2 structure prediction.

        Args:
            bgc: The ConsolidatedBGC instance to evaluate.
            maspr_file: Optional pre-generated MASPR prediction output file.
            **kwargs: Extra arguments forwarded to tool prediction methods.

        Returns:
            TierAStructurePrediction containing status, A-domains, and monomer sequence.
        """
        # 1. Evaluate through the Tractability Gate
        eligible, status = TractabilityGate.route_bgc(bgc)

        if not eligible:
            logger.debug(
                "BGC %s (%s) bypassed by Tractability Gate: %s",
                bgc.consolidated_id,
                bgc.consensus_class,
                status,
            )
            prediction = TierAStructurePrediction(
                bgc_id=bgc.consolidated_id,
                consensus_class=bgc.consensus_class,
                tractability_tier="Bypassed",
                status=status,
                a_domains=[],
                predicted_monomer_sequence=[],
                metadata={
                    "reason": "Class does not follow collinear assembly-line logic"
                },
            )
            bgc.structure_prediction = prediction
            return prediction

        # 2. Eligible for Tier A: Run registered tools in sequence (Strategy Pattern)
        logger.info(
            "Routing BGC %s (%s) to Tier A structure prediction...",
            bgc.consolidated_id,
            bgc.consensus_class,
        )

        all_a_domains: list[ADomainFeature] = []
        for tool in self._tools:
            tool_domains = tool.extract_features(bgc)
            if tool_domains:
                all_a_domains.extend(tool_domains)

        # If tools did not extract domains (or extension tools don't extract A-domains),
        # ensure default A-domain isolation
        if not all_a_domains:
            default_runner = MasprRunner()
            all_a_domains = default_runner.extract_features(bgc)

        # Execute prediction / transformation pipeline across all registered tools
        for tool in self._tools:
            all_a_domains = tool.predict(
                bgc=bgc,
                domains=all_a_domains,
                precomputed_file=maspr_file if isinstance(tool, MasprRunner) else None,
                **kwargs,
            )

        # 3. Assemble collinear predicted monomer sequence
        monomers = [
            dom.predicted_substrate
            for dom in all_a_domains
            if dom.predicted_substrate
            and dom.predicted_substrate not in {"Unknown", "Unassigned"}
        ]

        prediction = TierAStructurePrediction(
            bgc_id=bgc.consolidated_id,
            consensus_class=bgc.consensus_class,
            tractability_tier="Tier A",
            status=status,
            a_domains=all_a_domains,
            predicted_monomer_sequence=monomers,
            metadata={
                "tools_executed": [t.name for t in self._tools],
                "total_a_domains_detected": len(all_a_domains),
                "total_monomers_predicted": len(monomers),
            },
        )
        bgc.structure_prediction = prediction
        return prediction

    @staticmethod
    def export_maspr_tsv(
        predictions: Sequence[TierAStructurePrediction],
        output_tsv_path: Path | str,
    ) -> Path:
        """Export all isolated A-domains and their MASPR predictions to a TSV file.

        Args:
            predictions: Sequence of TierAStructurePrediction objects.
            output_tsv_path: Destination path for maspr_predictions.tsv.

        Returns:
            Resolved Path to the exported TSV file.
        """
        tsv_p = Path(output_tsv_path).expanduser().resolve()
        tsv_p.parent.mkdir(parents=True, exist_ok=True)

        headers = [
            "bgc_id",
            "locus_tag",
            "domain_id",
            "gene_name",
            "start",
            "end",
            "strand",
            "predicted_substrate",
            "confidence",
            "stachelhaus_code",
            "alternative_substrates",
            "tool",
        ]

        with open(tsv_p, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter="\t")
            writer.writerow(headers)

            for pred in predictions:
                for dom in pred.a_domains:
                    strand_str = "+" if dom.strand >= 0 else "-"
                    conf_str = (
                        f"{dom.confidence:.4f}" if dom.confidence is not None else "N/A"
                    )
                    stachelhaus = dom.metadata.get("stachelhaus_code") or "N/A"

                    # Format alternatives if present
                    if dom.alternative_substrates:
                        alts = []
                        for alt in dom.alternative_substrates:
                            if isinstance(alt, dict):
                                sub = alt.get("substrate", "")
                                p = (
                                    alt.get("confidence")
                                    if alt.get("confidence") is not None
                                    else alt.get("score")
                                )
                                if p is not None:
                                    alts.append(f"{sub}:{p}")
                                else:
                                    alts.append(str(sub))
                            else:
                                alts.append(str(alt))
                        alt_str = ";".join(alts) if alts else "N/A"
                    else:
                        alt_str = "N/A"

                    writer.writerow(
                        [
                            pred.bgc_id,
                            dom.locus_tag,
                            dom.domain_id,
                            dom.gene_name or "N/A",
                            dom.start,
                            dom.end,
                            strand_str,
                            dom.predicted_substrate or "Unassigned",
                            conf_str,
                            stachelhaus,
                            alt_str,
                            dom.tool or "MASPR",
                        ]
                    )

        logger.info("Delivered MASPR predictions TSV to %s", tsv_p)
        return tsv_p

    def process_sample(
        self,
        input_path: Path | str,
        output_path: Path | str | None = None,
        maspr_file: Path | str | None = None,
        output_tsv_path: Path | str | None = None,
        **kwargs: Any,
    ) -> Step2StructureReport:
        """Ingest Step 1 consolidated database and generate Step 2 structure predictions.

        Args:
            input_path: Path to fungi_bgc_consolidated.json.
            output_path: Optional destination path for output JSON report.
            maspr_file: Optional path to pre-generated MASPR output file.
            output_tsv_path: Optional destination path for maspr_predictions.tsv.
            **kwargs: Extra parameters.

        Returns:
            Step2StructureReport detailing all predictions and summary metrics.
        """
        in_p = Path(input_path).expanduser().resolve()
        if not in_p.is_file():
            raise FileNotFoundError(f"Step 1 consolidated database not found: {in_p}")

        logger.info("Ingesting Step 1 database: %s", in_p)
        with open(in_p, "r", encoding="utf-8") as f:
            raw_data = json.load(f)

        report = ConsolidatedSampleReport.model_validate(raw_data)
        predictions: list[TierAStructurePrediction] = []

        eligible_count = 0
        bypassed_count = 0

        for bgc in report.bgcs:
            pred = self.predict_bgc(bgc, maspr_file=maspr_file, **kwargs)
            predictions.append(pred)
            if pred.tractability_tier == "Tier A":
                eligible_count += 1
            else:
                bypassed_count += 1

        # Automatically resolve and export maspr_predictions.tsv
        tsv_target: Path | None = None
        if output_tsv_path:
            tsv_target = Path(output_tsv_path).expanduser().resolve()
        elif output_path:
            tsv_target = (
                Path(output_path).expanduser().resolve().parent
                / "maspr_predictions.tsv"
            )

        if tsv_target:
            self.export_maspr_tsv(predictions, tsv_target)

        step2_report = Step2StructureReport(
            sample_id=report.sample_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            total_bgcs=len(report.bgcs),
            tier_a_eligible_count=eligible_count,
            tier_a_bypassed_count=bypassed_count,
            predictions=predictions,
            maspr_tsv_path=str(tsv_target) if tsv_target else None,
            metadata={
                "source_file": str(in_p),
                "tools": [f"{t.name} ({t.version})" for t in self._tools],
                "maspr_tsv": str(tsv_target) if tsv_target else None,
            },
        )

        # Write output JSON if path supplied
        if output_path:
            out_p = Path(output_path).expanduser().resolve()
            out_p.parent.mkdir(parents=True, exist_ok=True)
            with open(out_p, "w", encoding="utf-8") as f:
                f.write(step2_report.model_dump_json(indent=2))
            logger.info("Saved Step 2 structure prediction report to %s", out_p)

            # Also optionally save an updated consolidated database with structure_prediction
            updated_db_path = (
                out_p.parent / "fungi_bgc_consolidated_with_structures.json"
            )
            with open(updated_db_path, "w", encoding="utf-8") as f:
                f.write(report.model_dump_json(indent=2))
            logger.info("Saved augmented consolidated database to %s", updated_db_path)

        return step2_report
