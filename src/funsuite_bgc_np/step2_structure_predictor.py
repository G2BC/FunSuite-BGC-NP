"""Step 2: Structure Prediction — Tier A Tractability Gate, AntiSMASH Harvester & Stachelhaus-NN matcher.

This module initiates Step 2 of the FunSuite-BGC-NP pipeline, translating consolidated
biosynthetic gene cluster (BGC) predictions into candidate chemical structures.

Biological Logic (The Tractability Gate & Collinear Assembly Lines):
--------------------------------------------------------------------
Non-Ribosomal Peptide Synthetases (NRPS), Type I Polyketide Synthases (T1PKS),
and Hybrid PKS-NRPS multi-enzymes operate with strict collinear assembly-line logic:
the genomic sequence of enzymatic modules directly dictates the sequence of monomers
incorporated into the natural product.
- In NRPS systems, Adenylation (A) domains serve as the gatekeepers, selecting and activating
  specific amino acid building blocks (e.g. Leu, Cys, Phe, Val, Pro, Ala).
- In PKS systems, Acyltransferase (AT) domains select and load starter/extender acyl units
  (e.g. Malonyl-CoA, Methylmalonyl-CoA, Methoxymalonyl-CoA).
- In Hybrid PKS-NRPS systems, both AT and A domains function in an interleaved, order-preserving
  assembly line producing hybrid peptide-polyketide scaffolds.

Because this collinear assembly-line logic provides a deterministic mapping between
catalytic domain order and chemical monomer sequence, these pathways are computationally
tractable (Tier A). Conversely, iterative polyketides (HR-PKS/NR-PKS), terpenes, indole alkaloids,
and tailoring-dominated pathways do not follow collinear domain-to-monomer logic and are
gracefully bypassed by the Tractability Gate with explicit provenance tagging.

Prediction Engines:
-------------------
1. AntiSMASH Specificity Harvester (antiSMASH NRPS/PKS predictors):
   Harvests high-confidence consensus substrates, Stachelhaus 10-residue codes (aa10),
   34-residue signatures (aa34), and PKS Minowa/ATSignature predictions directly from Step 1.
2. Stachelhaus-NN matcher (FunSuite heuristic, ``method`` = ``funsuite-heuristic:stachelhaus-nn``):
   Nearest-neighbour matching of an A-domain's 10-residue Stachelhaus code against the
   891-record A-domain reference table bundled as ``data/maspr/adomain_reference_data.tsv``
   (exact match, else minimum Hamming distance). No sequence embedding or neural network
   runs; the upstream deep-learning predictor is not wired (see
   ``docs/step_02_structure_prediction.md`` §4.2, remediation task T37).
3. Ensemble Engine (Default):
   Uses the antiSMASH NRPSPredictor call for an A-domain when Step 1 harvested one and the
   Stachelhaus-NN matcher otherwise; AT-domain specificities come only from antiSMASH.
   Every value carries the ``tool`` that produced it and a ``method`` label; a domain no
   producer could call keeps ``null`` values with ``method`` = ``not_computed``.
4. Fungal RiPP precursor hunter (FunSuite heuristic, ``method`` =
   ``funsuite-heuristic:ripp-hunter (unbenchmarked)``):
   Keyword/Pfam scan of the regional GenBank plus regex leader-core boundary guesses
   (``funsuite_bgc_np.ripp``). Its family and cleavage calls are hypotheses, surfaced as
   ``ripp_family_hypothesis`` / ``cleavage_hypothesis``; RAIChU then assembles only the
   **linear** core peptide, because nothing determines the macrocyclisation atoms
   (see ``docs/step_02_structure_prediction.md`` §4.6, remediation task T22).
"""

from __future__ import annotations

import csv
import json
import logging
import os
import re
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib import metadata as importlib_metadata
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar

from .bgc_mac_map import METHOD_BGC_MAP
from .consolidation.models import (
    METHOD_NOT_COMPUTED,
    ADomainFeature,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    GeneFeature,
    Step2StructureReport,
    TierAStructurePrediction,
    heuristic_method,
    upstream_method,
)
from .ripp import RaichuUnavailableError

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
        "PKS",
        "RIPP",
    }

    STATUS_ELIGIBLE = "Eligible - Processed"
    STATUS_RIPP = "Eligible - RiPP Precursor Assembly"
    STATUS_BYPASSED = "Bypassed - Non-tractable assembly line"

    @classmethod
    def normalize_class(cls, raw_class: str | None) -> str:
        """Normalize secondary metabolite class string for consistent evaluation."""
        if not raw_class:
            return "UNKNOWN"
        cleaned = raw_class.strip().upper()
        cleaned = re.sub(r"[\s_]+", " ", cleaned)
        return cleaned

    @classmethod
    def is_tier_a_eligible(cls, consensus_class: str | None) -> bool:
        """Determine whether a consensus BGC product class is eligible for Tier A."""
        if not consensus_class:
            return False

        norm = cls.normalize_class(consensus_class)

        # 1. Direct match against canonical Tier A classes
        if norm in cls.TIER_A_CLASSES or "RIPP" in norm:
            return True

        # 2. Check for explicit NRPS, PKS, or Hybrid tokens while excluding non-collinear classes
        is_hybrid = ("PKS" in norm and "NRPS" in norm) or "HYBRID" in norm
        is_nrps = "NRPS" in norm and not any(
            neg in norm for neg in ("NRPS-LIKE", "TERPENE")
        )
        is_t1pks = bool(re.search(r"\b(T1PKS|TYPE\s*I\s*PKS|MODULAR\s*PKS)\b", norm))
        is_pks = "PKS" in norm and not any(
            neg in norm for neg in ("HR-PKS", "NR-PKS", "PKS-OTHER", "TERPENE", "INDOLE")
        )

        if is_hybrid or is_nrps or is_t1pks or is_pks:
            return norm not in {"HR-PKS", "NR-PKS", "PKS-OTHER", "TERPENE", "INDOLE"}

        return False

    @classmethod
    def route_bgc(cls, bgc: ConsolidatedBGC) -> tuple[bool, str]:
        """Route a consolidated BGC through the Tractability Gate."""
        norm = cls.normalize_class(bgc.consensus_class)
        if norm == "RIPP" or "RIPP" in norm:
            return True, cls.STATUS_RIPP

        eligible = cls.is_tier_a_eligible(bgc.consensus_class)
        status = cls.STATUS_ELIGIBLE if eligible else cls.STATUS_BYPASSED
        return eligible, status


# ==============================================================================
# 2. ANTISMASH SPECIFICITY HARVESTER (NRPS & PKS Domains)
# ==============================================================================


class AntiSmashHarvester:
    """Automated harvester for antiSMASH NRPS/PKS catalytic domain predictions.

    Scans results/<sample>/antismash/ outputs (*_genomic.json and *.gbk) generated
    during Step 1 and extracts:
    - Adenylation (A) domains with consensus amino acid substrates and Stachelhaus codes
    - Acyltransferase (AT) domains with Minowa and ATSignature acyl extender predictions
    - Exact genomic coordinates, strand, boundaries, and translated sequences.
    """

    @staticmethod
    def harvest_domains(
        antismash_dir: Path | str | None,
    ) -> dict[str, list[dict[str, Any]]]:
        """Harvest catalytic A and AT domain features from an antiSMASH output directory.

        Args:
            antismash_dir: Path to directory containing antiSMASH results.

        Returns:
            Dictionary mapping locus_tag to lists of extracted domain dictionaries,
            ordered collinearly by genomic start position.
        """
        if not antismash_dir:
            return {}

        p = Path(antismash_dir).expanduser().resolve()
        if not p.is_dir():
            logger.debug("antiSMASH directory not found: %s", p)
            return {}

        # 1. Parse GenBank files for exact domain coordinates and translations
        gbk_files = list(p.glob("*genomic.gbk")) or list(p.glob("*.gbk"))
        gbk_domains: dict[str, dict[str, Any]] = {}

        try:
            from Bio import SeqIO

            for gf in gbk_files:
                try:
                    for rec in SeqIO.parse(gf, "genbank"):
                        for feat in rec.features:
                            if feat.type == "aSDomain":
                                did = feat.qualifiers.get("domain_id", [""])[0]
                                if not did:
                                    continue
                                gbk_domains[did] = {
                                    # 1-based inclusive (FunSuite contract); Biopython
                                    # is 0-based half-open
                                    "start": int(feat.location.start) + 1,
                                    "end": int(feat.location.end),
                                    "strand": int(feat.location.strand),
                                    "translation": feat.qualifiers.get(
                                        "translation", [""]
                                    )[0],
                                    "locus_tag": feat.qualifiers.get(
                                        "locus_tag", [""]
                                    )[0],
                                    "score": (
                                        float(feat.qualifiers.get("score", [0])[0])
                                        if feat.qualifiers.get("score")
                                        else None
                                    ),
                                    "evalue": feat.qualifiers.get("evalue", [""])[0],
                                }
                except Exception as gbk_err:
                    logger.debug("Error reading antiSMASH GBK file %s: %s", gf, gbk_err)
        except ImportError:
            logger.debug("BioPython not available; relying on antiSMASH JSON records.")

        # 2. Parse antiSMASH JSON for nrps_pks module predictions
        json_files = list(p.glob("*genomic.json")) or list(p.glob("*.json"))
        domains_by_locus: dict[str, list[dict[str, Any]]] = {}

        for jf in json_files:
            try:
                with open(jf, "r", encoding="utf-8") as f:
                    data = json.load(f)

                records = data.get("records", [])
                for rec in records:
                    nrps_pks = rec.get("modules", {}).get(
                        "antismash.modules.nrps_pks", {}
                    )
                    domain_preds = nrps_pks.get("domain_predictions", {})
                    consensus_map = nrps_pks.get("consensus", {})

                    for did, dpred in domain_preds.items():
                        info = gbk_domains.get(did, {})
                        parts = did.replace("nrpspksdomains_", "")
                        if "_AMP-binding" in parts:
                            fallback_locus = parts.split("_AMP-binding")[0]
                        elif "_PKS_AT" in parts:
                            fallback_locus = parts.split("_PKS_AT")[0]
                        else:
                            fallback_locus = parts.rsplit("_", 1)[0]
                        locus = info.get("locus_tag") or fallback_locus

                        # A. Adenylation (A) domain
                        if "AMP-binding" in did and "AMP-binding_C" not in did:
                            nrpys = dpred.get("nrpys", {})
                            aa10 = nrpys.get("aa10", "")
                            aa34 = nrpys.get("aa34", "")
                            cons = consensus_map.get(did, "X")
                            stach_matches = nrpys.get("stachelhaus_matches", [])

                            alts: list[dict[str, Any]] = []
                            for m in stach_matches:
                                for s in m.get("substrates", []):
                                    sname = s.get("short") or s.get("long")
                                    sc = m.get("aa10_score")
                                    if sname and sc is not None:
                                        alts.append(
                                            {
                                                "substrate": sname,
                                                "confidence": round(float(sc), 2),
                                            }
                                        )

                            # Determine substrate
                            if cons != "X":
                                top_sub = cons
                                conf = 1.0
                            elif alts:
                                top_sub = alts[0]["substrate"]
                                conf = alts[0]["confidence"]
                            else:
                                top_sub = "Unassigned"
                                conf = 0.5

                            stach_code = (
                                aa10
                                if aa10 and not aa10.startswith("---")
                                else "N/A"
                            )

                            entry = {
                                "domain_id": did,
                                "locus_tag": locus,
                                "domain_type": "A",
                                "start": info.get("start", 0),
                                "end": info.get("end", 0),
                                "strand": info.get("strand", 1),
                                "sequence": info.get("translation"),
                                "predicted_substrate": top_sub,
                                "confidence": conf,
                                "stachelhaus_code": stach_code,
                                "signature_code": stach_code,
                                "aa34": aa34,
                                "alternative_substrates": alts,
                                "tool": "antiSMASH_NRPSPredictor",
                                "consensus": cons,
                            }
                            domains_by_locus.setdefault(locus, []).append(entry)

                        # B. Acyltransferase (AT) domain (PKS & Hybrids)
                        elif "PKS_AT" in did and not any(
                            neg in did for neg in ("SAT", "cAT", "inactive")
                        ):
                            minowa = dpred.get("minowa_at", {}).get("predictions", [])
                            sig_dict = dpred.get("signature", {}).get(
                                "predictions", {}
                            )
                            # antiSMASH's own consensus, or nothing: a missing entry is
                            # not a malonyl-CoA call (it used to default to "mal" at a
                            # made-up 0.90 confidence).
                            cons = consensus_map.get(did, "")

                            alts = []
                            for m in minowa:
                                alts.append(
                                    {
                                        "substrate": m[0],
                                        "confidence": round(float(m[1]) / 100.0, 2),
                                    }
                                )

                            if minowa:
                                top_sub = minowa[0][0]
                                conf = minowa[0][1] / 100.0
                            elif cons:
                                # The consensus carries no score of its own.
                                top_sub = cons
                                conf = None
                            else:
                                top_sub = "Unassigned"
                                conf = None

                            top_sig = ""
                            for _, v in sig_dict.items():
                                if isinstance(v, list) and len(v) >= 2:
                                    top_sig = str(v[1])
                                    break

                            entry = {
                                "domain_id": did,
                                "locus_tag": locus,
                                "domain_type": "AT",
                                "start": info.get("start", 0),
                                "end": info.get("end", 0),
                                "strand": info.get("strand", 1),
                                "sequence": info.get("translation"),
                                "predicted_substrate": top_sub,
                                "confidence": round(float(conf), 2) if conf is not None else None,
                                "stachelhaus_code": top_sig or "N/A",
                                "signature_code": top_sig or "N/A",
                                "alternative_substrates": alts,
                                "tool": "antiSMASH_PKSPredictor",
                                "consensus": cons,
                            }
                            domains_by_locus.setdefault(locus, []).append(entry)

            except Exception as json_err:
                logger.debug("Error parsing antiSMASH JSON file %s: %s", jf, json_err)

        # Order domains per locus as the protein reads them (strand-aware)
        for locus in domains_by_locus:
            domains_by_locus[locus] = order_domain_dicts(domains_by_locus[locus])

        total_a = sum(
            1
            for doms in domains_by_locus.values()
            for d in doms
            if d.get("domain_type") == "A"
        )
        total_at = sum(
            1
            for doms in domains_by_locus.values()
            for d in doms
            if d.get("domain_type") == "AT"
        )
        logger.info(
            "Harvested %d catalytic domains from antiSMASH (%d A-domains, %d AT-domains across %d loci)",
            total_a + total_at,
            total_a,
            total_at,
            len(domains_by_locus),
        )
        return domains_by_locus


# ==============================================================================
# 3. STACHELHAUS NEAREST-NEIGHBOUR MATCHER (FunSuite heuristic)
# ==============================================================================

STACHELHAUS_NN_TOOL = "Stachelhaus-NN"
STACHELHAUS_NN_METHOD = heuristic_method("stachelhaus-nn")
#: Bundled A-domain reference table (891 records, 21 tab-separated columns).
STACHELHAUS_REFERENCE_TSV = (
    Path(__file__).parent / "data" / "maspr" / "adomain_reference_data.tsv"
)
STACHELHAUS_REFERENCE_COLUMNS = 21


def load_stachelhaus_reference(
    path: Path | str = STACHELHAUS_REFERENCE_TSV,
) -> list[dict[str, str]]:
    """Load the A-domain reference table, validating every row.

    The table is tab-separated with a 21-column header. A missing file, a header with
    another column count, or a data row whose field count differs from the header raises
    ``ValueError`` naming the offending line, so a truncated or re-vendored table is a
    loud pre-flight failure instead of a silently smaller search space. Blank lines are
    ignored.
    """
    p = Path(path).expanduser().resolve()
    if not p.is_file():
        raise ValueError(f"A-domain reference table not found: {p}")
    with open(p, "r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f, delimiter="\t")
        header = next(reader, None)
        if header is None:
            raise ValueError(f"A-domain reference table is empty: {p}")
        if len(header) != STACHELHAUS_REFERENCE_COLUMNS or not {
            "stachelhaus_code",
            "substrate",
        } <= set(header):
            raise ValueError(
                f"A-domain reference table {p} has {len(header)} header columns; expected "
                f"{STACHELHAUS_REFERENCE_COLUMNS} including 'stachelhaus_code' and 'substrate'"
            )
        records: list[dict[str, str]] = []
        for line_no, row in enumerate(reader, start=2):
            if not any(cell.strip() for cell in row):
                continue
            if len(row) != len(header):
                raise ValueError(
                    f"A-domain reference table {p} line {line_no} has {len(row)} fields; "
                    f"expected {len(header)}"
                )
            records.append(dict(zip(header, row)))
    return records


class StachelhausNearestNeighbour:
    """Nearest-neighbour Stachelhaus-code matcher for NRPS A-domain specificity.

    A FunSuite heuristic (``method`` = ``funsuite-heuristic:stachelhaus-nn``), not an
    upstream tool. The query's 10-residue Stachelhaus code is compared with the 891
    reference A-domains in ``data/maspr/adomain_reference_data.tsv``: an exact code match
    returns that substrate with similarity 1.0, otherwise substrates are ranked by the
    minimum Hamming distance between codes and the similarity is
    ``1 - mismatches / len(code)``. That similarity is not a calibrated probability.
    """

    _instance: ClassVar[StachelhausNearestNeighbour | None] = None

    def __init__(self, ref_tsv_path: Path | str | None = None) -> None:
        self.reference_path = (
            Path(ref_tsv_path).expanduser().resolve()
            if ref_tsv_path
            else STACHELHAUS_REFERENCE_TSV
        )
        self._ref_data = load_stachelhaus_reference(self.reference_path)

    @classmethod
    def get_instance(cls) -> StachelhausNearestNeighbour:
        """Singleton accessor (the reference table is parsed once per process)."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @property
    def reference_count(self) -> int:
        """Number of validated reference records."""
        return len(self._ref_data)

    def predict_a_domain(
        self, stachelhaus_code: str | None
    ) -> tuple[str | None, float | None, str, list[dict[str, Any]]]:
        """Return ``(substrate, similarity, code, ranked_alternatives)`` for a Stachelhaus code.

        ``substrate`` and ``similarity`` are ``None`` when no code is available or no
        reference code has the same length; callers then record ``not_computed``.
        """
        code = (stachelhaus_code or "").strip()
        if not code or code == "N/A":
            return None, None, "N/A", []

        for row in self._ref_data:
            if row.get("stachelhaus_code") == code and row.get("substrate"):
                sub = row["substrate"]
                return sub, 1.0, code, [{"substrate": sub, "confidence": 1.0}]

        best: dict[str, float] = {}
        for row in self._ref_data:
            rcode = row.get("stachelhaus_code") or ""
            sub = row.get("substrate") or ""
            if not sub or len(rcode) != len(code):
                continue
            mismatches = sum(a != b for a, b in zip(code, rcode))
            sim = 1.0 - mismatches / len(code)
            if sim > best.get(sub, -1.0):
                best[sub] = sim
        if not best:
            return None, None, code, []
        ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)[:5]
        alts = [{"substrate": s, "confidence": round(sim, 2)} for s, sim in ranked]
        return alts[0]["substrate"], alts[0]["confidence"], code, alts


# ==============================================================================
# 4. STRATEGY PATTERN: BASE TIER A TOOL INTERFACE
# ==============================================================================


class BaseTierATool(ABC):
    """Abstract Base Class for Tier A structure prediction tools.

    Implements the Strategy Pattern, allowing modular integration of diverse
    downstream engines (e.g., the Stachelhaus-NN specificity runner, RAIChU for enzymatic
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
        """Extract catalytic domain features required by this tool from a BGC."""
        ...

    @abstractmethod
    def predict(
        self,
        bgc: ConsolidatedBGC,
        domains: list[ADomainFeature],
        precomputed_file: Path | str | None = None,
        **kwargs: Any,
    ) -> list[ADomainFeature]:
        """Run or parse predictions and attach results to domain features."""
        ...

    @abstractmethod
    def parse_output(self, output_path: Path | str) -> dict[str, dict[str, Any]]:
        """Parse pre-generated or newly executed tool output files."""
        ...


# ==============================================================================
# 5. A/AT-DOMAIN SPECIFICITY RUNNER (antiSMASH harvest + Stachelhaus-NN)
# ==============================================================================


class StachelhausNnRunner(BaseTierATool):
    """Catalytic-domain specificity runner: antiSMASH harvest plus the Stachelhaus-NN matcher.

    Isolates Adenylation (A) and Acyltransferase (AT) domains in eligible NRPS, PKS and
    Hybrid clusters and attaches a substrate to each one from, in order of preference,
    an external predictions file (``precomputed_file``), the antiSMASH NRPSPredictor /
    PKSPredictor values harvested in Step 1, or (A domains only) the
    :class:`StachelhausNearestNeighbour` heuristic. A domain no producer could call keeps
    ``predicted_substrate`` / ``confidence`` = ``None`` with ``method`` = ``not_computed``;
    no default substrate or confidence is invented.
    """

    A_DOMAIN_SIGNATURES: tuple[str, ...] = (
        "AMP-binding",
        "A-domain",
        "A_domain",
        "Adenylation",
        "PF00501",
    )

    AT_DOMAIN_SIGNATURES: tuple[str, ...] = (
        "PKS_AT",
        "Acyl_transf_1",
        "PF00698",
    )

    @property
    def name(self) -> str:
        """Tool name identifier."""
        return STACHELHAUS_NN_TOOL

    @property
    def version(self) -> str:
        """FunSuite package version: the matcher is FunSuite code, not an upstream release."""
        from . import __version__

        return __version__

    @property
    def matcher(self) -> StachelhausNearestNeighbour:
        """The shared Stachelhaus-NN matcher (parses the reference table on first use)."""
        return StachelhausNearestNeighbour.get_instance()

    def is_available(self) -> bool:
        """True when the bundled reference table is present and every row has 21 fields."""
        try:
            return self.matcher.reference_count > 0
        except ValueError as exc:
            logger.error("Stachelhaus-NN reference table unusable: %s", exc)
            return False

    def extract_features(
        self,
        bgc: ConsolidatedBGC,
        antismash_data: dict[str, list[dict[str, Any]]] | None = None,
    ) -> list[ADomainFeature]:
        """Scan genes in an eligible BGC and isolate A and AT catalytic domains.

        Sorts genes and domains collinearly by genomic start coordinate to preserve
        the modular assembly-line order across NRPS, PKS, and Hybrids.

        Args:
            bgc: Eligible ConsolidatedBGC instance.
            antismash_data: Optional dictionary of pre-harvested antiSMASH domains.

        Returns:
            List of ADomainFeature instances ordered collinearly along the chromosome.
        """
        catalytic_domains: list[ADomainFeature] = []

        # Sort genes collinearly by genomic start coordinate
        sorted_genes = sorted(bgc.genes, key=lambda g: g.start)

        for gene in sorted_genes:
            gene_domains: list[ADomainFeature] = []

            # 1. Use pre-harvested antiSMASH domain annotations if available for this locus
            if antismash_data and gene.locus_tag in antismash_data:
                harvested = antismash_data[gene.locus_tag]
                for idx, h in enumerate(harvested, start=1):
                    dtype = h.get("domain_type", "A")
                    dom_id = h.get("domain_id") or f"{gene.locus_tag}_{dtype}{idx}"
                    seq = h.get("sequence") or self._extract_subsequence(
                        gene, int(h.get("start", gene.start)), int(h.get("end", gene.end))
                    )

                    stach_code = h.get("stachelhaus_code") or "N/A"

                    gene_domains.append(
                        ADomainFeature(
                            domain_id=dom_id,
                            locus_tag=gene.locus_tag,
                            domain_type=dtype,
                            gene_name=gene.gene_name,
                            start=int(h.get("start", gene.start)),
                            end=int(h.get("end", gene.end)),
                            strand=int(h.get("strand", gene.strand)),
                            sequence=seq,
                            predicted_substrate=h.get("predicted_substrate"),
                            confidence=h.get("confidence"),
                            signature_code=stach_code,
                            alternative_substrates=h.get("alternative_substrates", []),
                            tool=h.get("tool", self.name),
                            metadata={
                                "source": "antiSMASH_Harvester",
                                "stachelhaus_code": stach_code,
                                "consensus": h.get("consensus"),
                            },
                        )
                    )

            # 2. Structured domain annotations in gene.domains (FunBGCeX / Step 1)
            if not gene_domains and gene.domains:
                a_count = 0
                at_count = 0
                for dom in gene.domains:
                    dom_name = str(
                        dom.get("domain", "")
                        or dom.get("name", "")
                        or dom.get("id", "")
                    )

                    # Explicitly ignore non-catalytic subdomains
                    if "amp-binding_c" in dom_name.lower():
                        continue

                    is_a = any(
                        sig.lower() in dom_name.lower()
                        for sig in self.A_DOMAIN_SIGNATURES
                    )
                    is_at = any(
                        sig.lower() in dom_name.lower()
                        for sig in self.AT_DOMAIN_SIGNATURES
                    ) and not any(
                        neg in dom_name.lower() for neg in ("sat", "cat", "inactive")
                    )

                    if is_a or is_at:
                        dtype = "A" if is_a else "AT"
                        if is_a:
                            a_count += 1
                            dom_id = f"{gene.locus_tag}_A{a_count}"
                        else:
                            at_count += 1
                            dom_id = f"{gene.locus_tag}_AT{at_count}"

                        d_start = int(dom.get("start", gene.start))
                        d_end = int(dom.get("end", gene.end))
                        seq = dom.get("sequence") or self._extract_subsequence(
                            gene, d_start, d_end
                        )

                        gene_domains.append(
                            ADomainFeature(
                                domain_id=dom_id,
                                locus_tag=gene.locus_tag,
                                domain_type=dtype,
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

            # 3. Check Pfam accessions (PF00501 for A, PF00698 for AT)
            if not gene_domains and gene.pfam:
                has_pf00501 = any("PF00501" in p.upper() for p in gene.pfam)
                has_pf00698 = any("PF00698" in p.upper() for p in gene.pfam)
                if has_pf00501:
                    seq = self._extract_gene_translation(gene)
                    gene_domains.append(
                        ADomainFeature(
                            domain_id=f"{gene.locus_tag}_A1",
                            locus_tag=gene.locus_tag,
                            domain_type="A",
                            gene_name=gene.gene_name,
                            start=gene.start,
                            end=gene.end,
                            strand=gene.strand,
                            sequence=seq,
                            tool=self.name,
                            metadata={"source": "Pfam_PF00501"},
                        )
                    )
                elif has_pf00698:
                    seq = self._extract_gene_translation(gene)
                    gene_domains.append(
                        ADomainFeature(
                            domain_id=f"{gene.locus_tag}_AT1",
                            locus_tag=gene.locus_tag,
                            domain_type="AT",
                            gene_name=gene.gene_name,
                            start=gene.start,
                            end=gene.end,
                            strand=gene.strand,
                            sequence=seq,
                            tool=self.name,
                            metadata={"source": "Pfam_PF00698"},
                        )
                    )

            catalytic_domains.extend(gene_domains)

        # Genes in genomic order, domains within a gene in protein order
        catalytic_domains = order_domain_features(catalytic_domains)
        logger.debug(
            "Isolated %d catalytic domain(s) from BGC %s (%s)",
            len(catalytic_domains),
            bgc.consolidated_id,
            bgc.consensus_class,
        )
        return catalytic_domains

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
        if start >= gene.start and end <= gene.end:
            rel_start = max(0, (start - gene.start) // 3)
            rel_end = min(len(full_seq), (end - gene.start + 1) // 3)
            if rel_end > rel_start:
                return full_seq[rel_start:rel_end]
        return full_seq

    def parse_output(self, output_path: Path | str) -> dict[str, dict[str, Any]]:
        """Parse an external specificity predictions file (TSV, CSV or JSON)."""
        p = Path(output_path).expanduser().resolve()
        if not p.is_file():
            raise FileNotFoundError(f"External specificity predictions file not found: {p}")

        results: dict[str, dict[str, Any]] = {}

        if p.suffix.lower() == ".json":
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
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

        delimiter = "\t" if p.suffix.lower() in {".tsv", ".tab"} else ","
        with open(p, "r", encoding="utf-8") as f:
            first_line = f.readline()
            f.seek(0)
            if "\t" in first_line:
                delimiter = "\t"
            elif "," in first_line:
                delimiter = ","

            reader = csv.DictReader(f, delimiter=delimiter)
            for row in reader:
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
                    or None
                )

                conf_raw = row.get("confidence") or row.get("score") or row.get("prob")
                try:
                    conf = float(conf_raw) if conf_raw is not None else None
                except ValueError:
                    conf = None

                alt_raw = (
                    row.get("alternative_substrates") or row.get("alternatives") or ""
                )
                alternatives: list[dict[str, Any]] = []
                if alt_raw:
                    alt_delims = ";" if ";" in alt_raw else ","
                    for alt_part in alt_raw.split(alt_delims):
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
                    "substrate": substrate.strip() if substrate else None,
                    "confidence": conf,
                    "stachelhaus_code": row.get("stachelhaus_code"),
                    "alternative_substrates": alternatives,
                    "tool": row.get("tool"),
                }

        logger.debug("Parsed %d prediction records from %s", len(results), p.name)
        return results

    def predict(
        self,
        bgc: ConsolidatedBGC,
        domains: list[ADomainFeature],
        precomputed_file: Path | str | None = None,
        engine: str = "ensemble",
        **kwargs: Any,
    ) -> list[ADomainFeature]:
        """Attach a substrate, its producer (``tool``) and a ``method`` label to each domain.

        Args:
            bgc: The target ConsolidatedBGC.
            domains: Extracted catalytic domains (A and AT).
            precomputed_file: Optional external predictions file (TSV/CSV/JSON), used first.
            engine: ``'ensemble'`` (antiSMASH value when harvested, else Stachelhaus-NN),
                ``'maspr'`` (Stachelhaus-NN only; the id is kept for the CLI/config contract)
                or ``'antismash'`` (antiSMASH values only).
            **kwargs: Extra parameters.

        Returns:
            List of ADomainFeature instances. ``predicted_substrate`` and ``confidence``
            are ``None`` with ``method`` = ``not_computed`` when no producer supplied a value.
        """
        if not domains:
            return []

        predictions: dict[str, dict[str, Any]] = {}
        if precomputed_file:
            predictions = self.parse_output(precomputed_file)

        updated_domains: list[ADomainFeature] = []

        for dom in domains:
            pred_data = predictions.get(dom.domain_id) or predictions.get(dom.locus_tag)
            stach_in = dom.signature_code or dom.metadata.get("stachelhaus_code") or "N/A"
            method: str | None = None

            if pred_data:
                substrate = pred_data.get("substrate")
                conf = pred_data.get("confidence")
                alts = pred_data.get("alternative_substrates", [])
                stach = pred_data.get("stachelhaus_code") or stach_in
                tool_label = str(pred_data.get("tool") or "external_predictions")
                method = None if substrate else METHOD_NOT_COMPUTED
            elif dom.domain_type == "AT" or engine == "antismash":
                # antiSMASH PKSPredictor (AT) / NRPSPredictor (A) values harvested in Step 1,
                # or nothing at all: no substrate or confidence is invented here.
                substrate = self._harvested_substrate(dom)
                conf = dom.confidence if substrate else None
                alts = dom.alternative_substrates if substrate else []
                stach = stach_in
                tool_label = dom.tool
                method = None if substrate else METHOD_NOT_COMPUTED
            else:
                harvested = None if engine == "maspr" else self._harvested_substrate(dom)
                if harvested:
                    substrate = harvested
                    conf = dom.confidence
                    alts = dom.alternative_substrates
                    stach = stach_in
                    tool_label = dom.tool
                else:
                    substrate, conf, stach, alts = self.matcher.predict_a_domain(stach_in)
                    tool_label = STACHELHAUS_NN_TOOL
                    method = STACHELHAUS_NN_METHOD if substrate else METHOD_NOT_COMPUTED

            updated_domains.append(
                dom.model_copy(
                    update={
                        "predicted_substrate": substrate,
                        "confidence": conf,
                        "signature_code": stach,
                        "alternative_substrates": alts,
                        "tool": tool_label,
                        "method": method,
                        "metadata": {**dom.metadata, "stachelhaus_code": stach},
                    }
                )
            )

        return updated_domains

    @staticmethod
    def _harvested_substrate(dom: ADomainFeature) -> str | None:
        """The antiSMASH-harvested substrate of ``dom``, or ``None`` when antiSMASH made no call."""
        consensus = dom.metadata.get("consensus")
        if consensus and consensus != "X":
            return str(consensus)
        if dom.predicted_substrate and dom.predicted_substrate not in {"Unassigned", "Unknown", "X"}:
            return dom.predicted_substrate
        return None


# ==============================================================================
# 6. RAICHU INTEGRATION (Reaction Analysis through Illustrating Chemical Units)
# ==============================================================================

#: RAIChU's own "no call" sentinels. ``raichu.antismash.make_raichu_cluster`` (raichu
#: 1.0.2) writes ``**Unknown**`` for an NRPS module (and for a PKS starter loaded by a
#: CAL domain) and ``WILDCARD`` for a PKS module whose substrate antiSMASH left
#: unassigned; RAIChU then draws a wildcard atom (``[*]``). FunSuite keeps both
#: sentinels: an unassigned module is never filled with a monomer no predictor called.
RAICHU_NRPS_UNKNOWN = "**Unknown**"
RAICHU_PKS_WILDCARD = "WILDCARD"
RAICHU_SENTINELS = frozenset({RAICHU_NRPS_UNKNOWN, RAICHU_PKS_WILDCARD})

#: The RAIChU release this integration is written against; ``pyproject.toml`` documents
#: it and ``workflow/envs/raichu.post-deploy.sh`` installs exactly this version
#: (1.0.3/1.0.4 require Python < 3.10 and cannot be used here).
RAICHU_PINNED_VERSION = "1.0.2"

#: ``substrate_source`` values recorded for each module in ``raichu_details["modules"]``.
#: Every module carries one, so every SMILES states where each of its substrates came from.
SUBSTRATE_SOURCE_REGION_GBK = "antismash-region-gbk"  # RAIChU's own parse of the region file
SUBSTRATE_SOURCE_DOMAIN_CALL = "step2-domain-call"  # a Step 2 domain call; see substrate_tool
SUBSTRATE_SOURCE_UNMAPPED = "unmapped-domain-call"  # a call RAIChU has no substrate for
SUBSTRATE_SOURCE_NONE = METHOD_NOT_COMPUTED  # sentinel kept: nothing predicted a substrate

_REGION_ID_RE = re.compile(r"region0*(\d+)$", re.IGNORECASE)


def collinear_order(
    items: Sequence[Any],
    *,
    locus: Callable[[Any], Any],
    start: Callable[[Any], int],
    strand: Callable[[Any], int | None],
) -> list[Any]:
    """Order domains as the assembly line reads them.

    Genes keep their genomic order; within a gene, domains follow protein position:
    ascending start on the plus strand, descending on the minus strand, where the
    N-terminal module carries the highest coordinate. Sorting everything by genomic
    start (the previous behaviour) reversed every minus-strand multi-module gene.
    """
    groups: dict[str, list[Any]] = {}
    for item in items:
        groups.setdefault(str(locus(item) or ""), []).append(item)
    ordered: list[Any] = []
    for group in sorted(groups.values(), key=lambda g: min(int(start(i)) for i in g)):
        minus = any(int(strand(i) or 1) < 0 for i in group)
        ordered.extend(sorted(group, key=lambda i: int(start(i)), reverse=minus))
    return ordered


def order_domain_features(domains: Sequence[ADomainFeature]) -> list[ADomainFeature]:
    """:func:`collinear_order` for :class:`ADomainFeature` records."""
    return collinear_order(
        domains,
        locus=lambda d: d.locus_tag,
        start=lambda d: d.start,
        strand=lambda d: d.strand,
    )


def order_domain_dicts(domains: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """:func:`collinear_order` for the harvester's domain dictionaries."""
    return collinear_order(
        domains,
        locus=lambda d: d.get("locus_tag"),
        start=lambda d: d.get("start", 0),
        strand=lambda d: d.get("strand", 1),
    )


def antismash_region_span(region_gbk: Path | str) -> tuple[int, int] | None:
    """The ``Orig. start`` / ``Orig. end`` antiSMASH wrote into the region GenBank.

    antiSMASH records them in the ``##antiSMASH-Data-START##`` structured comment
    (``antismash/common/secmet/record.py``). ``None`` when the file has no such comment.
    """
    try:
        from Bio import SeqIO

        record = next(SeqIO.parse(str(region_gbk), "genbank"))
    except (OSError, ValueError, StopIteration) as exc:  # unreadable, malformed or empty
        logger.debug("Could not read %s: %s", region_gbk, exc)
        return None
    comment = record.annotations.get("structured_comment", {}).get("antiSMASH-Data", {})
    try:
        return int(comment["Orig. start"]), int(comment["Orig. end"])
    except (KeyError, TypeError, ValueError):
        return None


def locate_antismash_region(
    bgc: ConsolidatedBGC, antismash_dir: Path | str | None
) -> Path | None:
    """Find the antiSMASH region GenBank that contains ``bgc``, or ``None``.

    1. The antiSMASH evidence on the BGC names its region (``original_id`` =
       ``regionNNN``, set by the antiSMASH parser); the file antiSMASH wrote for it is
       ``<record.id>.region<NNN>.gbk``. When its ``Orig.`` span is readable it must
       overlap the BGC.
    2. Without such evidence, the candidates for the scaffold are read and the one whose
       ``Orig.`` span overlaps the BGC the most is chosen.

    A first-match glob is never used: on a scaffold with several regions it handed every
    BGC ``region001`` (82 of 99 BGCs on a real *A. fumigatus* run).
    """
    if not antismash_dir:
        return None
    as_path = Path(antismash_dir).expanduser().resolve()
    if not as_path.is_dir():
        return None

    scaffold = bgc.scaffold
    base_scaffold = scaffold.split(".")[0]
    # A directory listing, not Path.is_file(): a case-insensitive filesystem must not
    # pass off a differently-cased record id as this scaffold.
    region_files = sorted(
        p
        for p in as_path.iterdir()
        if p.is_file() and ".region" in p.name and p.suffix == ".gbk"
    )
    for_scaffold = [p for p in region_files if scaffold in p.name] or [
        p for p in region_files if base_scaffold in p.name
    ]
    if not for_scaffold:
        return None

    def overlap(span: tuple[int, int]) -> int:
        return min(span[1], bgc.max_end) - max(span[0], bgc.max_start) + 1

    # 1. The region antiSMASH itself assigned to this BGC. A consolidated BGC that
    #    merges several antiSMASH regions carries one evidence per region; the region
    #    overlapping the BGC the most is drawn (RAIChU reads one region file).
    named_regions: list[tuple[int, Path]] = []
    for evidence in bgc.tool_predictions:
        if not evidence.tool_name.lower().startswith("antismash"):
            continue
        match = _REGION_ID_RE.search(str(evidence.original_id))
        if not match:
            continue
        suffix = f".region{int(match.group(1)):03d}.gbk"
        named = [p for p in for_scaffold if p.name.endswith(suffix)]
        if len(named) != 1:
            continue
        span = antismash_region_span(named[0])
        if span is None:
            named_regions.append((0, named[0]))
        elif overlap(span) > 0:
            named_regions.append((overlap(span), named[0]))
        else:
            logger.debug(
                "antiSMASH evidence %s of %s names %s, whose span %s does not overlap "
                "%d-%d; ignoring it",
                evidence.original_id,
                bgc.consolidated_id,
                named[0].name,
                span,
                bgc.max_start,
                bgc.max_end,
            )
    if named_regions:
        return max(named_regions, key=lambda item: item[0])[1]

    # 2. Coordinate overlap with the region files of this scaffold.
    best: tuple[int, Path] | None = None
    unreadable: list[Path] = []
    for candidate in for_scaffold:
        span = antismash_region_span(candidate)
        if span is None:
            unreadable.append(candidate)
            continue
        shared = overlap(span)
        if shared > 0 and (best is None or shared > best[0]):
            best = (shared, candidate)
    if best:
        return best[1]
    # A lone region file without an antiSMASH span (e.g. a sliced GenBank) is not
    # ambiguous; several are, and none of them is guessed.
    if len(for_scaffold) == 1 and unreadable:
        return unreadable[0]
    return None


def _require_raichu() -> SimpleNamespace:
    """Return the RAIChU/PIKAChU entry points, or raise :class:`RaichuUnavailableError`.

    RAIChU is never optional at the point of use: ``funsuite structure`` pre-flights the
    ``raichu`` entry before any work starts (``ensure_tool_ready``), and ``--skip-raichu``
    or ``--engine maspr`` are the supported ways to run Step 2 without it. A missing
    install is therefore an installation failure, not a reason to return empty results.
    """
    try:
        os.environ.setdefault("MPLBACKEND", "Agg")
        try:
            import matplotlib

            matplotlib.use("Agg", force=True)
        except ImportError:  # drawing is optional; SMILES synthesis is not
            pass

        from pikachu.general import structure_to_smiles
        from raichu.antismash import load_antismash_gbk
        from raichu.domain.domain_types import KRDomainSubtype
        from raichu.representations import (
            ClusterRepresentation,
            DomainRepresentation,
            ModuleRepresentation,
        )
        from raichu.run_raichu import build_cluster
    except ImportError as exc:
        raise RaichuUnavailableError(
            "RAIChU/PIKAChU are not importable, so no chemical structure can be "
            f"assembled ({exc}). Nothing is installed at run time: create and use the "
            "'funsuite-raichu' environment (workflow/envs/raichu.yaml) or run "
            "'funsuite setup', then retry. Pass --skip-raichu or --engine maspr to run "
            "Step 2 without structure synthesis."
        ) from exc

    return SimpleNamespace(
        build_cluster=build_cluster,
        load_antismash_gbk=load_antismash_gbk,
        structure_to_smiles=structure_to_smiles,
        ClusterRepresentation=ClusterRepresentation,
        DomainRepresentation=DomainRepresentation,
        ModuleRepresentation=ModuleRepresentation,
        KRDomainSubtype=KRDomainSubtype,
    )


@dataclass
class _ClusterBuild:
    """A RAIChU ``ClusterRepresentation`` plus the provenance of every module substrate."""

    representation: Any
    source_mode: str
    module_sources: list[dict[str, Any]]


class RaichuRunner:
    """RAIChU driver: turns a collinear module architecture into SMILES and SVG diagrams.

    RAIChU (*Reaction Analysis through Illustrating Chemical Units*) depicts the
    biosynthetic transformations of PKS, NRPS and hybrid PKS/NRPS systems from a module
    architecture and its domain substrate specificities. It is not a specificity
    predictor and not a tailoring predictor: it only performs the reactions the caller
    declares. FunSuite declares no ``TailoringRepresentation`` and no
    ``MacrocyclizationRepresentation``, because no tool in this pipeline localises
    tailoring or ring-closure atoms, so the structures below come from the collinear
    assembly line alone. Modules whose substrate no predictor called keep RAIChU's
    ``**Unknown**`` / ``WILDCARD`` sentinel and are drawn with a wildcard atom.

    This class is deliberately not a :class:`BaseTierATool`: it contributes no domain
    features and no substrate calls, so it implements none of that interface.

    Reference: Terlouw et al., "RAIChU: automating the visualisation of natural product
    biosynthesis", *J. Cheminform.* 2024, DOI: 10.1186/s13321-024-00898-x.
    """

    #: Domain types that open a new module in the collinear assembly line.
    MODULE_DEFINING: ClassVar[set[str]] = {"A", "AT"}

    #: Ketoreduction / dehydration / enoylreduction domains, harvested from antiSMASH's
    #: ``aSDomain`` features and placed in the module they follow.
    REDUCTION_DOMAINS: ClassVar[set[str]] = {"KR", "DH", "ER"}

    #: Release domains, harvested the same way and appended to the module they follow.
    TERMINATION_DOMAINS: ClassVar[set[str]] = {"TE", "TD"}

    #: antiSMASH ``/aSDomain`` names to RAIChU domain types, per RAIChU's own
    #: ``antiSMASH_DOMAIN_TO_RAICHU_DOMAIN`` table (raichu 1.0.2, ``raichu/antismash.py``).
    ANTISMASH_MODULE_DOMAINS: ClassVar[dict[str, str]] = {
        "PKS_KR": "KR",
        "PKS_DH": "DH",
        "PKS_DH2": "DH",
        "PKS_DHt": "DH",
        "PKS_ER": "ER",
        "Thioesterase": "TE",
        "TD": "TD",
    }

    #: Drawing order of the reductive loop inside a cis-AT PKS module (KS-AT-DH-ER-KR-ACP).
    REDUCTION_DOMAIN_ORDER: ClassVar[tuple[str, ...]] = ("DH", "ER", "KR")

    #: Amino-acid substrate names accepted by RAIChU (``raichu/data/metadata.txt``),
    #: keyed by the spellings antiSMASH and the Stachelhaus-NN matcher emit. Exact
    #: lookups only: a substring match would silently strip modifications such as the
    #: hydroxyl of ``3-hydroxyleucine``.
    SUBSTRATE_MAP: ClassVar[dict[str, str]] = {
        "ala": "alanine",
        "alanine": "alanine",
        "arg": "arginine",
        "arginine": "arginine",
        "asn": "asparagine",
        "asparagine": "asparagine",
        "asp": "aspartic acid",
        "aspartic acid": "aspartic acid",
        "aspartate": "aspartic acid",
        "cys": "cysteine",
        "cysteine": "cysteine",
        "gln": "glutamine",
        "glutamine": "glutamine",
        "glu": "glutamic acid",
        "glutamic acid": "glutamic acid",
        "glutamate": "glutamic acid",
        "gly": "glycine",
        "glycine": "glycine",
        "his": "histidine",
        "histidine": "histidine",
        "ile": "isoleucine",
        "isoleucine": "isoleucine",
        "leu": "leucine",
        "leucine": "leucine",
        "lys": "lysine",
        "lysine": "lysine",
        "met": "methionine",
        "methionine": "methionine",
        "phe": "phenylalanine",
        "phenylalanine": "phenylalanine",
        "pro": "proline",
        "proline": "proline",
        "ser": "serine",
        "serine": "serine",
        "thr": "threonine",
        "threonine": "threonine",
        "trp": "tryptophan",
        "tryptophan": "tryptophan",
        "tyr": "tyrosine",
        "tyrosine": "tyrosine",
        "val": "valine",
        "valine": "valine",
        "orn": "ornithine",
        "ornithine": "ornithine",
        "3-ohleu": "3-hydroxyleucine",
        "3-hydroxyleucine": "3-hydroxyleucine",
        "ndodec": "2S-aminododecanoic acid",
        "2s-aminododecanoic acid": "2S-aminododecanoic acid",
        "pipecolic acid": "pipecolic acid",
        "pip": "pipecolic acid",
        "d-ala": "D-alanine",
        "d-alanine": "D-alanine",
        "d-leu": "D-leucine",
        "d-leucine": "D-leucine",
    }

    #: PKS starter units, keyed by the spellings antiSMASH's Minowa/ATSignature output
    #: uses. Values are ``raichu.substrate.PksStarterSubstrate`` members.
    PKS_STARTER_MAP: ClassVar[dict[str, str]] = {
        "ac": "ACETYL_COA",
        "acetyl": "ACETYL_COA",
        "acetyl-coa": "ACETYL_COA",
        "prop": "PROPIONYL_COA",
        "propionyl": "PROPIONYL_COA",
        "propionyl-coa": "PROPIONYL_COA",
        "benz": "BENZOYL_COA",
        "benzoyl": "BENZOYL_COA",
        "benzoyl-coa": "BENZOYL_COA",
        "isobut": "ISOBUTYRYL_COA",
        "isobutyryl": "ISOBUTYRYL_COA",
        "isobutyryl-coa": "ISOBUTYRYL_COA",
        "phenylacetyl-coa": "PHENYLACETYLCOA",
        "lactyl-coa": "LACTYL_COA",
        "cyclohexanecarbonyl-coa": "CYCLOHEXANE_CARBOXYL_COA",
    }

    #: PKS extender units. ``mal``/``mmal``/``mxmal``/``emal`` are antiSMASH's consensus
    #: codes and match RAIChU's own ``AS_TO_PKS`` table; the long spellings are what
    #: antiSMASH's Minowa predictions report.
    PKS_EXTENDER_MAP: ClassVar[dict[str, str]] = {
        "mal": "MALONYL_COA",
        "malonyl": "MALONYL_COA",
        "malonyl-coa": "MALONYL_COA",
        "mmal": "METHYLMALONYL_COA",
        "methylmalonyl": "METHYLMALONYL_COA",
        "methylmalonyl-coa": "METHYLMALONYL_COA",
        "mxmal": "METHOXYMALONYL_COA",
        "methoxymalonyl": "METHOXYMALONYL_COA",
        "methoxymalonyl-coa": "METHOXYMALONYL_COA",
        "emal": "ETHYLMALONYL_COA",
        "ethylmalonyl": "ETHYLMALONYL_COA",
        "ethylmalonyl-coa": "ETHYLMALONYL_COA",
    }

    @property
    def name(self) -> str:
        return "RAIChU"

    @property
    def version(self) -> str:
        """The installed RAIChU version, or the pinned expectation when it is absent."""
        try:
            return importlib_metadata.version("raichu")
        except importlib_metadata.PackageNotFoundError:
            return RAICHU_PINNED_VERSION

    @classmethod
    def map_substrate(
        cls, substrate: str | None, is_pks: bool = False, is_starter: bool = False
    ) -> str | None:
        """Translate a predicted substrate into a RAIChU substrate name.

        Returns ``None`` when the value is missing or has no RAIChU equivalent: the
        caller then keeps RAIChU's ``**Unknown**`` / ``WILDCARD`` sentinel. No monomer
        is ever substituted for an absent or unrecognised prediction.
        """
        if not substrate:
            return None

        cleaned = str(substrate).strip().lower()
        if not cleaned or cleaned in {"x", "unknown", "unassigned", "none"}:
            return None

        if is_pks:
            table = cls.PKS_STARTER_MAP if is_starter else cls.PKS_EXTENDER_MAP
            return table.get(cleaned)

        return cls.SUBSTRATE_MAP.get(cleaned)

    @classmethod
    def resolve_substrate(
        cls, domain: ADomainFeature | None, is_pks: bool, is_starter: bool = False
    ) -> tuple[str, dict[str, Any]]:
        """Return ``(raichu_substrate, provenance)`` for one assembly-line module.

        ``provenance`` always names a ``substrate_source``:

        - ``step2-domain-call``: a Step 2 producer called a substrate RAIChU knows;
          ``substrate_tool`` / ``substrate_method`` name that producer.
        - ``unmapped-domain-call``: a producer called something RAIChU has no substrate
          for (antiSMASH's generic ``pk``, ``hydrophobic-aliphatic``, ...). The call and
          its producer are kept; the module is drawn with the sentinel.
        - ``not_computed``: no producer called anything; the sentinel is kept.
        """
        sentinel = RAICHU_PKS_WILDCARD if is_pks else RAICHU_NRPS_UNKNOWN
        predicted = domain.predicted_substrate if domain else None
        mapped = cls.map_substrate(predicted, is_pks=is_pks, is_starter=is_starter)
        called = bool(predicted) and str(predicted).strip().lower() not in {
            "x",
            "unknown",
            "unassigned",
            "none",
        }

        provenance: dict[str, Any] = {
            "predicted_substrate": predicted,
            "raichu_substrate": mapped or sentinel,
            "domain_id": domain.domain_id if domain else None,
        }
        if mapped is not None:
            provenance["substrate_source"] = SUBSTRATE_SOURCE_DOMAIN_CALL
            provenance["substrate_tool"] = domain.tool if domain else None
            provenance["substrate_method"] = domain.method if domain else None
            return mapped, provenance

        if called and domain is not None:
            provenance["substrate_source"] = SUBSTRATE_SOURCE_UNMAPPED
            provenance["substrate_tool"] = domain.tool
            provenance["substrate_method"] = domain.method
            return sentinel, provenance

        provenance["substrate_source"] = SUBSTRATE_SOURCE_NONE
        provenance["substrate_tool"] = None
        provenance["substrate_method"] = METHOD_NOT_COMPUTED
        return sentinel, provenance

    @classmethod
    def find_antismash_region_file(
        cls, bgc: ConsolidatedBGC, antismash_dir: Path | str | None
    ) -> Path | None:
        """The antiSMASH region GenBank containing ``bgc``; see :func:`locate_antismash_region`."""
        return locate_antismash_region(bgc, antismash_dir)

    @classmethod
    def harvest_module_domains(
        cls, region_gbk: Path | str | None
    ) -> list[dict[str, Any]]:
        """Read KR/DH/ER and TE/TD domains from an antiSMASH region GenBank.

        Reads antiSMASH's own ``aSDomain`` features (``/aSDomain="PKS_KR"``,
        ``"Thioesterase"`` and friends); nothing is inferred. KR stereochemistry subtypes
        are deliberately not read: no verified mapping from antiSMASH's output to
        RAIChU's ``KRDomainSubtype`` is wired here, so RAIChU applies its own default
        rather than a guessed subtype. Coordinates are 1-based inclusive and each record
        carries its ``strand`` so it can be placed in protein order.
        """
        if not region_gbk:
            return []
        gbk_path = Path(region_gbk)
        if not gbk_path.is_file():
            return []

        try:
            from Bio import SeqIO
        except ImportError:  # pragma: no cover - biopython is a hard dependency
            logger.debug("BioPython unavailable; cannot harvest module domains.")
            return []

        harvested: list[dict[str, Any]] = []
        try:
            for rec in SeqIO.parse(str(gbk_path), "genbank"):
                for feat in rec.features:
                    if feat.type != "aSDomain":
                        continue
                    as_name = feat.qualifiers.get("aSDomain", [""])[0]
                    raichu_type = cls.ANTISMASH_MODULE_DOMAINS.get(as_name)
                    if not raichu_type:
                        continue
                    harvested.append(
                        {
                            "domain_id": feat.qualifiers.get("domain_id", [""])[0],
                            "locus_tag": feat.qualifiers.get("locus_tag", [""])[0],
                            "domain_type": raichu_type,
                            "antismash_domain": as_name,
                            # 1-based inclusive, matching the FunSuite coordinate contract
                            "start": int(feat.location.start) + 1,
                            "end": int(feat.location.end),
                            "strand": int(feat.location.strand or 1),
                        }
                    )
        except Exception as exc:
            logger.debug("Could not read aSDomain features from %s: %s", gbk_path, exc)
            return []

        return order_domain_dicts(harvested)

    def build_synthetic_cluster(
        self,
        bgc: ConsolidatedBGC,
        domains: list[ADomainFeature],
        module_domains: Sequence[dict[str, Any]] | None = None,
    ) -> _ClusterBuild | None:
        """Build a ``ClusterRepresentation`` from collinearly ordered catalytic domains.

        Each A or AT domain opens a module; the KR/DH/ER and TE/TD domains harvested from
        antiSMASH (``module_domains``) fall into the module they follow, in protein
        order. No termination domain is invented: a TE/TD appears only when antiSMASH
        annotated one. Modules whose substrate no predictor called keep RAIChU's sentinel.
        """
        if not domains:
            return None
        api = _require_raichu()

        entries: list[dict[str, Any]] = [
            {
                "locus_tag": dom.locus_tag,
                "start": dom.start,
                "strand": dom.strand,
                "domain_type": dom.domain_type.upper(),
                "feature": dom,
            }
            for dom in domains
        ]
        entries += [
            {
                "locus_tag": red.get("locus_tag"),
                "start": int(red.get("start", 0)),
                "strand": red.get("strand", 1),
                "domain_type": str(red.get("domain_type", "")).upper(),
                "feature": None,
            }
            for red in (module_domains or [])
        ]

        modules: list[Any] = []
        module_sources: list[dict[str, Any]] = []
        pending_reductions: list[list[str]] = []
        pending_terminations: list[list[str]] = []

        for entry in order_domain_dicts(entries):
            dtype = entry["domain_type"]
            if dtype in self.MODULE_DEFINING:
                dom = entry["feature"]
                gene = dom.gene_name or dom.locus_tag or f"gene_{len(modules) + 1}"
                is_first = not modules
                if dtype == "A":
                    substrate, provenance = self.resolve_substrate(dom, is_pks=False)
                    reps = [] if is_first else [api.DomainRepresentation(gene, "C")]
                    reps += [
                        api.DomainRepresentation(gene, "A"),
                        api.DomainRepresentation(gene, "PCP"),
                    ]
                    modules.append(
                        api.ModuleRepresentation("NRPS", None, substrate, reps)
                    )
                else:
                    substrate, provenance = self.resolve_substrate(
                        dom, is_pks=True, is_starter=is_first
                    )
                    reps = [] if is_first else [api.DomainRepresentation(gene, "KS")]
                    reps += [
                        api.DomainRepresentation(gene, "AT"),
                        api.DomainRepresentation(gene, "ACP"),
                    ]
                    modules.append(
                        api.ModuleRepresentation("PKS", "PKS_CIS", substrate, reps)
                    )
                provenance.update(
                    {
                        "module_index": len(modules) - 1,
                        "module_type": modules[-1].type,
                        "gene": gene,
                    }
                )
                module_sources.append(provenance)
                pending_reductions.append([])
                pending_terminations.append([])
            elif dtype in self.REDUCTION_DOMAINS and modules:
                pending_reductions[-1].append(dtype)
            elif dtype in self.TERMINATION_DOMAINS and modules:
                pending_terminations[-1].append(dtype)

        if not modules:
            return None

        # The reductive loop goes before the carrier protein that closes the module (its
        # drawing order); a release domain goes after it.
        for module, reductions, terminations, source in zip(
            modules, pending_reductions, pending_terminations, module_sources, strict=True
        ):
            present = [d for d in self.REDUCTION_DOMAIN_ORDER if d in set(reductions)]
            source["reduction_domains"] = present or None
            source["termination_domains"] = sorted(set(terminations)) or None
            gene = module.domains[-1].gene_name
            if present:
                carrier = module.domains.pop()
                module.domains.extend(
                    api.DomainRepresentation(gene, dtype) for dtype in present
                )
                module.domains.append(carrier)
            module.domains.extend(
                api.DomainRepresentation(gene, dtype) for dtype in sorted(set(terminations))
            )

        return _ClusterBuild(
            representation=api.ClusterRepresentation(modules=modules),
            source_mode="synthetic",
            module_sources=module_sources,
        )

    def build_cluster_from_region(
        self,
        bgc: ConsolidatedBGC,
        domains: list[ADomainFeature],
        region_gbk: Path,
    ) -> _ClusterBuild | None:
        """Let RAIChU parse the antiSMASH region file, filling only the gaps it left.

        RAIChU's ``load_antismash_gbk`` already reads antiSMASH's module architecture,
        domain order and substrate calls. Its ``**Unknown**`` / ``WILDCARD`` sentinels
        mark the modules antiSMASH left unassigned, and only those are offered a Step 2
        domain call (the Stachelhaus-NN matcher, or an external predictions file). A
        substrate RAIChU already resolved is never overwritten, and no termination
        domain is injected.

        A Step 2 domain is matched to a RAIChU module by gene (RAIChU names every domain
        with its locus tag) and by position within that gene in protein order, which is
        how RAIChU orders modules on either strand. A gene RAIChU has that Step 2 did not
        harvest gets no call and keeps its sentinel.
        """
        api = _require_raichu()
        c_repr = api.load_antismash_gbk(str(region_gbk))
        functional_mods = [
            m
            for m in c_repr.modules
            if any(
                d.type in ("A", "AT", "KS", "C", "PCP", "ACP", "TE", "TD")
                for d in m.domains
            )
        ]
        if not functional_mods:
            return None

        # Step 2 domains per (gene, type) in protein order.
        by_gene: dict[tuple[str, str], list[ADomainFeature]] = {}
        for dom in order_domain_features(domains):
            dtype = dom.domain_type.upper()
            if dtype in self.MODULE_DEFINING:
                by_gene.setdefault((dom.locus_tag, dtype), []).append(dom)
        seen: dict[tuple[str, str], int] = {}
        module_sources: list[dict[str, Any]] = []

        for index, module in enumerate(functional_mods):
            is_pks = module.type == "PKS"
            wanted = "AT" if is_pks else "A"
            loading = next((d for d in module.domains if d.type == wanted), None)
            dom: ADomainFeature | None = None
            if loading is not None and loading.gene_name:
                key = (str(loading.gene_name), wanted)
                position = seen.get(key, 0)
                seen[key] = position + 1
                candidates = by_gene.get(key, [])
                dom = candidates[position] if position < len(candidates) else None

            reduction_domains = [
                d.type for d in module.domains if d.type in self.REDUCTION_DOMAINS
            ] or None
            termination_domains = [
                d.type for d in module.domains if d.type in self.TERMINATION_DOMAINS
            ] or None

            if module.substrate not in RAICHU_SENTINELS:
                module_sources.append(
                    {
                        "module_index": index,
                        "module_type": module.type,
                        "gene": loading.gene_name if loading else None,
                        "raichu_substrate": module.substrate,
                        "predicted_substrate": module.substrate,
                        "substrate_source": SUBSTRATE_SOURCE_REGION_GBK,
                        "substrate_tool": "antiSMASH",
                        "substrate_method": None,
                        "domain_id": dom.domain_id if dom else None,
                        "reduction_domains": reduction_domains,
                        "termination_domains": termination_domains,
                    }
                )
                continue

            substrate, provenance = self.resolve_substrate(
                dom, is_pks=is_pks, is_starter=index == 0
            )
            if provenance["substrate_source"] == SUBSTRATE_SOURCE_DOMAIN_CALL:
                module.substrate = substrate
            else:
                # Nothing to fill it with: keep RAIChU's own sentinel (``**Unknown**``
                # for a CAL-loaded PKS starter), never substitute FunSuite's.
                provenance["raichu_substrate"] = module.substrate
            provenance.update(
                {
                    "module_index": index,
                    "module_type": module.type,
                    "gene": loading.gene_name if loading else None,
                    "reduction_domains": reduction_domains,
                    "termination_domains": termination_domains,
                }
            )
            module_sources.append(provenance)

        c_repr.modules = functional_mods
        return _ClusterBuild(
            representation=c_repr,
            source_mode="antismash_region",
            module_sources=module_sources,
        )

    def predict_structure(
        self,
        bgc: ConsolidatedBGC,
        domains: list[ADomainFeature],
        antismash_dir: Path | str | None = None,
        output_svg_dir: Path | str | None = None,
    ) -> dict[str, Any]:
        """Assemble the collinear product with RAIChU and render its SVG diagrams.

        Raises:
            RaichuUnavailableError: RAIChU / PIKAChU are not installed.
        """
        api = _require_raichu()

        result: dict[str, Any] = {
            "smiles": None,
            "linear_smiles": None,
            "cyclic_smiles": [],
            "pathway_svg": None,
            "product_svg": None,
            "details": {},
        }

        build: _ClusterBuild | None = None
        region_parse_error: str | None = None
        as_region = self.find_antismash_region_file(bgc, antismash_dir)

        if as_region and as_region.is_file():
            try:
                build = self.build_cluster_from_region(bgc, domains, as_region)
            except Exception as exc:
                region_parse_error = f"{type(exc).__name__}: {exc}"
                logger.debug(
                    "RAIChU could not parse antiSMASH region %s for %s: %s; "
                    "assembling from the harvested catalytic domains instead",
                    as_region.name,
                    bgc.consolidated_id,
                    exc,
                )
                build = None

        if build is None:
            build = self.build_synthetic_cluster(
                bgc, domains, module_domains=self.harvest_module_domains(as_region)
            )

        if build is None or not build.representation.modules:
            result["details"] = {
                "source_mode": "none",
                "region_file": as_region.name if as_region else None,
                "region_parse_error": region_parse_error,
                "modules": [],
                "error": "no collinear module could be assembled from the available domains",
            }
            return result

        details: dict[str, Any] = {
            "source_mode": build.source_mode,
            "region_file": as_region.name if as_region else None,
            "region_parse_error": region_parse_error,
            "modules": build.module_sources,
            "modules_count": len(build.module_sources),
            "substrates_called": sum(
                1
                for m in build.module_sources
                if m.get("substrate_source")
                in (SUBSTRATE_SOURCE_REGION_GBK, SUBSTRATE_SOURCE_DOMAIN_CALL)
            ),
            "termination_domain_present": any(
                d.type in self.TERMINATION_DOMAINS
                for module in build.representation.modules
                for d in module.domains
            ),
            "raichu_version": self.version,
            # RAIChU only performs the tailoring and macrocyclisation the caller
            # declares, and FunSuite declares none (no tool localises those atoms).
            "tailoring_reactions_declared": 0,
            "macrocyclisations_declared": 0,
        }
        result["details"] = details

        try:
            cluster = api.build_cluster(build.representation, strict=False)
            cluster.compute_structures(compute_cyclic_products=True)

            linear_mol = cluster.linear_product or cluster.chain_intermediate
            linear_smiles = api.structure_to_smiles(linear_mol) if linear_mol else None

            cyclic_smiles: list[str] = []
            for cyclic_prod in cluster.cyclic_products or []:
                try:
                    s = api.structure_to_smiles(cyclic_prod)
                except Exception as draw_exc:
                    logger.debug(
                        "RAIChU could not serialise a cyclic product of %s: %s",
                        bgc.consolidated_id,
                        draw_exc,
                    )
                    continue
                if s and s not in cyclic_smiles:
                    cyclic_smiles.append(s)

            result["smiles"] = cyclic_smiles[0] if cyclic_smiles else linear_smiles
            result["linear_smiles"] = linear_smiles
            result["cyclic_smiles"] = cyclic_smiles
            details["cyclisation_type"] = getattr(cluster, "cyclisation_type", None)
            details["cyclic_products_count"] = len(cyclic_smiles)

            if output_svg_dir:
                svg_dir = Path(output_svg_dir).expanduser().resolve()
                svg_dir.mkdir(parents=True, exist_ok=True)

                p_svg = svg_dir / f"{bgc.consolidated_id}_raichu_pathway.svg"
                try:
                    cluster.draw_cluster(as_string=False, out_file=str(p_svg))
                    if p_svg.is_file() and p_svg.stat().st_size > 0:
                        result["pathway_svg"] = str(p_svg)
                except Exception as exc:
                    logger.debug(
                        "Failed rendering pathway SVG for %s: %s",
                        bgc.consolidated_id,
                        exc,
                    )

                prod_svg = svg_dir / f"{bgc.consolidated_id}_raichu_product.svg"
                try:
                    cluster.draw_product(as_string=False, out_file=str(prod_svg))
                    if prod_svg.is_file() and prod_svg.stat().st_size > 0:
                        result["product_svg"] = str(prod_svg)
                except Exception as exc:
                    logger.debug(
                        "Failed rendering product SVG for %s: %s",
                        bgc.consolidated_id,
                        exc,
                    )

        except Exception as exc:
            logger.debug(
                "RAIChU structure computation failed for %s: %s",
                bgc.consolidated_id,
                exc,
            )
            details["error"] = str(exc)

        return result


# ==============================================================================
# 7. STEP 2 STRUCTURE PREDICTOR ORCHESTRATOR
# ==============================================================================


class Step2StructurePredictor:
    """Orchestrator for Step 2 Structure Prediction.

    Coordinates the Tractability Gate routing, execution of active Tier A tools,
    harvesting of antiSMASH NRPS/PKS specificities, and synthesis of collinear
    chemical monomer sequences across NRPS, PKS, and Hybrids.
    """

    def __init__(self, tools: Sequence[BaseTierATool] | None = None) -> None:
        """Initialize Step 2 Structure Predictor.

        ``tools`` holds the specificity runners (the Strategy plug-in point). RAIChU is
        not one of them: it calls no substrate and extracts no domain feature, it only
        assembles what the runners decided, so it is held separately.
        """
        self._tools: list[BaseTierATool] = (
            list(tools) if tools else [StachelhausNnRunner()]
        )
        self._raichu = RaichuRunner()
        # BGC-MAP (upstream EvoCatalysis code, T43): one runner per predictor, created on first
        # use; every skip or failure is recorded here and written into the report metadata.
        self._map_runner: Any = None
        self._map_unavailable: bool = False
        self.bgc_map_warnings: list[dict[str, Any]] = []

    def register_tool(self, tool: BaseTierATool) -> None:
        """Register a new Tier A structure prediction tool plugin."""
        self._tools.append(tool)
        logger.info("Registered Tier A tool plugin: %s (%s)", tool.name, tool.version)

    @property
    def registered_tools(self) -> list[BaseTierATool]:
        """List of all registered Tier A tools."""
        return list(self._tools)

    @staticmethod
    def _find_bgc_genbank(
        bgc: ConsolidatedBGC,
        antismash_dir: Path | str | None = None,
        clusters_dir: Path | str | None = None,
    ) -> Path | None:
        """Locate regional or sliced GenBank file for the BGC."""
        if clusters_dir:
            c_path = Path(clusters_dir).expanduser().resolve()
            direct = c_path / f"{bgc.consolidated_id}.gbk"
            if direct.is_file():
                return direct
            matches = list(c_path.glob(f"*{bgc.consolidated_id}*.gbk"))
            if matches:
                return matches[0]

        if antismash_dir:
            region = locate_antismash_region(bgc, antismash_dir)
            if region is not None:
                return region
            as_path = Path(antismash_dir).expanduser().resolve()
            if as_path.is_dir():
                # A file named after this BGC is unambiguous; a scaffold-wide glob is
                # not (it handed every BGC the scaffold's first region) and is gone.
                named = sorted(as_path.glob(f"*{bgc.consolidated_id}*.gbk"))
                if len(named) == 1:
                    return named[0]

        if bgc.metadata and "gbk_path" in bgc.metadata:
            meta_gbk = Path(bgc.metadata["gbk_path"])
            if meta_gbk.is_file():
                return meta_gbk

        return None

    def predict_bgc(
        self,
        bgc: ConsolidatedBGC,
        maspr_file: Path | str | None = None,
        engine: str = "ensemble",
        antismash_data: dict[str, list[dict[str, Any]]] | None = None,
        antismash_dir: Path | str | None = None,
        output_svg_dir: Path | str | None = None,
        skip_raichu: bool = False,
        skip_bgc_map: bool = False,
        **kwargs: Any,
    ) -> TierAStructurePrediction:
        """Process a single consolidated BGC through Step 2 structure prediction.

        Args:
            bgc: The ConsolidatedBGC instance to evaluate.
            maspr_file: Optional external specificity predictions file (TSV/CSV/JSON).
            engine: Prediction engine ('ensemble', 'maspr', 'antismash', 'raichu').
            antismash_data: Harvested antiSMASH catalytic domains.
            antismash_dir: Optional antiSMASH directory for region GBK extraction.
            output_svg_dir: Optional destination directory for RAIChU SVG diagrams.
            skip_raichu: Whether to skip chemical structure synthesis and SVG rendering.
            **kwargs: Extra arguments forwarded to tool prediction methods.

        Returns:
            TierAStructurePrediction containing status, domains, and collinear monomer sequence.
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

        # 2. RiPP Precursor Assembly branch
        if status == TractabilityGate.STATUS_RIPP:
            logger.info(
                "Routing RiPP BGC %s (%s) to RiPP precursor structure prediction...",
                bgc.consolidated_id,
                bgc.consensus_class,
            )
            from .ripp import (
                RIPP_HUNTER_METHOD,
                FungalRippPrecursorHunter,
                RaichuRippRunner,
                RaichuUnavailableError,
            )

            predicted_smiles = None
            cyclic_smiles_list = []
            product_svg_path = None
            raichu_details = {}
            monomers = []

            gbk_file = self._find_bgc_genbank(bgc, antismash_dir=antismash_dir)
            if gbk_file and gbk_file.is_file() and not kwargs.get("skip_ripp", False) and not skip_raichu:
                try:
                    hunt_res = FungalRippPrecursorHunter.hunt(gbk_file)
                    top_cand = hunt_res.get("top_candidate")
                    if top_cand and top_cand.get("core_peptide"):
                        core_pep = top_cand["core_peptide"]
                        full_pep = top_cand.get("sequence", core_pep)
                        gene_name = top_cand.get("locus_tag", bgc.consolidated_id)

                        prod_svg = None
                        if output_svg_dir:
                            svg_dir = Path(output_svg_dir).expanduser().resolve()
                            svg_dir.mkdir(parents=True, exist_ok=True)
                            prod_svg = str(svg_dir / f"{bgc.consolidated_id}_ripp_product.svg")

                        synth_res = RaichuRippRunner.synthesize_structure(
                            core_peptide=core_pep,
                            full_peptide=full_pep,
                            gene_name=gene_name,
                            output_svg_path=prod_svg,
                        )
                        predicted_smiles = synth_res.get("smiles")
                        cyclic_smiles_list = synth_res.get("cyclic_smiles", [])
                        product_svg_path = synth_res.get("svg_path")
                        monomers = list(core_pep)
                        raichu_details = {
                            "source_mode": "fungal_ripp_hunter",
                            "core_peptide": core_pep,
                            "full_precursor": full_pep,
                            "ripp_family_hypothesis": top_cand.get("ripp_family_hypothesis"),
                            "cleavage_hypothesis": top_cand.get("cleavage_hypothesis"),
                            "ripp_hunter_method": RIPP_HUNTER_METHOD,
                            "machinery": hunt_res.get("machinery", []),
                            "is_cyclic": synth_res.get("is_cyclic", False),
                            # The residues RAIChU assembled are the hunter's hypothesis,
                            # not a call by any published predictor.
                            "substrate_source": RIPP_HUNTER_METHOD,
                            "raichu_version": self._raichu.version,
                            "tailoring_reactions_declared": 0,
                            "macrocyclisations_declared": 0,
                        }
                except RaichuUnavailableError:
                    # Missing RAIChU is an installation failure; never degrade silently.
                    raise
                except Exception as ripp_exc:
                    logger.debug("RiPP structure prediction failed for %s: %s", bgc.consolidated_id, ripp_exc)

            # Cross-modal structure matching with BGC-MAP (upstream code; misses are recorded)
            bgc_map_score, bgc_map_method = self._score_bgc_map(
                bgc, predicted_smiles, gbk_file, skip_bgc_map
            )

            prediction = TierAStructurePrediction(
                bgc_id=bgc.consolidated_id,
                consensus_class=bgc.consensus_class,
                tractability_tier="Tier A",
                status=status,
                a_domains=[],
                predicted_monomer_sequence=monomers,
                predicted_structure_smiles=predicted_smiles,
                predicted_structure_cyclic_smiles=cyclic_smiles_list,
                raichu_product_svg=product_svg_path,
                raichu_details=raichu_details,
                bgc_map_match_score=bgc_map_score,
                # RAIChU assembled the peptide; raichu_details names where the peptide
                # itself came from (the unbenchmarked FunSuite hunter).
                method=(
                    upstream_method("raichu", self._raichu.version)
                    if predicted_smiles
                    else None
                ),
                metadata={
                    "engine": "ripp_hunter_raichu",
                    "ripp_hunter_method": RIPP_HUNTER_METHOD,
                    "total_monomers_predicted": len(monomers),
                    "raichu_smiles": predicted_smiles,
                    "bgc_map_match_score": bgc_map_score,
                    "bgc_map_method": bgc_map_method,
                },
            )
            bgc.structure_prediction = prediction
            return prediction

        # 3. Collinear Assembly Line Tier A: Extract catalytic building block domains (A and AT)
        logger.info(
            "Routing BGC %s (%s) to Tier A structure prediction...",
            bgc.consolidated_id,
            bgc.consensus_class,
        )

        all_catalytic_domains: list[ADomainFeature] = []
        for tool in self._tools:
            if isinstance(tool, StachelhausNnRunner):
                tool_domains = tool.extract_features(bgc, antismash_data=antismash_data)
            else:
                tool_domains = tool.extract_features(bgc)
            if tool_domains:
                all_catalytic_domains.extend(tool_domains)

        if not all_catalytic_domains:
            default_runner = StachelhausNnRunner()
            all_catalytic_domains = default_runner.extract_features(
                bgc, antismash_data=antismash_data
            )

        # Execute prediction / transformation pipeline across all registered tools
        for tool in self._tools:
            if isinstance(tool, StachelhausNnRunner):
                all_catalytic_domains = tool.predict(
                    bgc=bgc,
                    domains=all_catalytic_domains,
                    precomputed_file=maspr_file,
                    engine=engine,
                    **kwargs,
                )
            else:
                all_catalytic_domains = tool.predict(
                    bgc=bgc,
                    domains=all_catalytic_domains,
                    precomputed_file=maspr_file,
                    **kwargs,
                )

        # Genes in genomic order, domains within a gene in protein order
        all_catalytic_domains = order_domain_features(all_catalytic_domains)

        # 3. Assemble collinear predicted monomer sequence across NRPS, PKS, and Hybrids
        monomers = [
            dom.predicted_substrate
            for dom in all_catalytic_domains
            if dom.predicted_substrate
            and dom.predicted_substrate not in {"Unknown", "Unassigned", "X"}
        ]

        # 4. Synthesize chemical structure and SVG diagrams with RAIChU
        predicted_smiles: str | None = None
        cyclic_smiles_list: list[str] = []
        pathway_svg_path: str | None = None
        product_svg_path: str | None = None
        raichu_details: dict[str, Any] = {}

        structure_method: str | None = None
        raichu_used = not skip_raichu and engine in ("ensemble", "raichu")
        if raichu_used:
            raichu_res = self._raichu.predict_structure(
                bgc=bgc,
                domains=all_catalytic_domains,
                antismash_dir=antismash_dir,
                output_svg_dir=output_svg_dir,
            )
            predicted_smiles = raichu_res.get("smiles")
            cyclic_smiles_list = raichu_res.get("cyclic_smiles", [])
            pathway_svg_path = raichu_res.get("pathway_svg")
            product_svg_path = raichu_res.get("product_svg")
            raichu_details = raichu_res.get("details", {})
            if predicted_smiles:
                structure_method = upstream_method("raichu", self._raichu.version)

        # 5. Cross-modal structure matching with BGC-MAP (upstream code; misses are recorded)
        bgc_map_score: float | None = None
        bgc_map_method = METHOD_NOT_COMPUTED
        if not skip_bgc_map and predicted_smiles:
            gbk_file = self._find_bgc_genbank(bgc, antismash_dir=antismash_dir)
            bgc_map_score, bgc_map_method = self._score_bgc_map(
                bgc, predicted_smiles, gbk_file, skip_bgc_map
            )

        prediction = TierAStructurePrediction(
            bgc_id=bgc.consolidated_id,
            consensus_class=bgc.consensus_class,
            tractability_tier="Tier A",
            status=status,
            a_domains=all_catalytic_domains,
            predicted_monomer_sequence=monomers,
            predicted_structure_smiles=predicted_smiles,
            predicted_structure_cyclic_smiles=cyclic_smiles_list,
            raichu_pathway_svg=pathway_svg_path,
            raichu_product_svg=product_svg_path,
            raichu_details=raichu_details,
            bgc_map_match_score=bgc_map_score,
            method=structure_method,
            metadata={
                "tools_executed": [t.name for t in self._tools]
                + ([self._raichu.name] if raichu_used else []),
                "engine": engine,
                "total_domains_detected": len(all_catalytic_domains),
                "total_monomers_predicted": len(monomers),
                "raichu_smiles": predicted_smiles,
                "bgc_map_match_score": bgc_map_score,
                "bgc_map_method": bgc_map_method,
            },
        )
        bgc.structure_prediction = prediction
        return prediction

    # -- BGC-MAP (upstream EvoCatalysis code, T43) -------------------------------------------

    def _map_warning(self, bgc_id: str | None, message: str) -> None:
        """Log a BGC-MAP warning and record it for the report metadata."""
        logger.warning("BGC-MAP: %s%s", f"{bgc_id}: " if bgc_id else "", message)
        self.bgc_map_warnings.append({"stage": "bgc-map", "bgc_id": bgc_id, "message": message})

    def _bgc_map_runner(self) -> Any:
        """The predictor's BGC-MAP runner; a host that is not ready is recorded once, not hidden."""
        if self._map_runner is not None or self._map_unavailable:
            return self._map_runner
        from .bgc_mac_map import BgcMacMapRunner, check_bgc_annotation_assets

        health = check_bgc_annotation_assets()
        if not health["ready"]:
            self._map_unavailable = True
            self._map_warning(None, "BGC-MAP not run: " + "; ".join(health["errors"]))
            return None
        try:
            self._map_runner = BgcMacMapRunner(lazy_load=True)
        except Exception as exc:  # noqa: BLE001  (recorded in the report, not hidden)
            self._map_unavailable = True
            self._map_warning(None, f"BGC-MAP runner could not start: {exc}")
        return self._map_runner

    def _score_bgc_map(
        self,
        bgc: ConsolidatedBGC,
        smiles: str | None,
        gbk_file: Path | str | None,
        skip: bool,
    ) -> tuple[float | None, str]:
        """BGC-MAP ``(match_score, method)`` of ``smiles`` against the BGC's region GenBank.

        The score is ``None`` and the method ``not_computed`` whenever BGC-MAP produced no value
        (skipped, no SMILES, no region file, host not ready, upstream cannot score the cluster,
        upstream raised); every such miss except an explicit skip is appended to
        ``bgc_map_warnings`` and logged at WARNING level.
        """
        if skip or not smiles:
            return None, METHOD_NOT_COMPUTED
        if not (gbk_file and Path(gbk_file).is_file()):
            self._map_warning(bgc.consolidated_id, "no region GenBank file found for BGC-MAP")
            return None, METHOD_NOT_COMPUTED
        runner = self._bgc_map_runner()
        if runner is None:
            return None, METHOD_NOT_COMPUTED
        try:
            res = runner.match_product(gbk_file, smiles)
        except Exception as exc:  # noqa: BLE001  (recorded in the report, not hidden)
            self._map_warning(
                bgc.consolidated_id,
                f"upstream BGC-MAP failed on {Path(gbk_file).name}: {type(exc).__name__}: {exc}",
            )
            return None, METHOD_NOT_COMPUTED
        for message in res.get("warnings", []):
            self._map_warning(bgc.consolidated_id, message)
        if res.get("match_score") is None:
            return None, METHOD_NOT_COMPUTED
        logger.info("BGC-MAP match score for %s: %s", bgc.consolidated_id, res["match_score"])
        return res["match_score"], res.get("method", METHOD_BGC_MAP)

    @staticmethod
    def export_specificity_tsv(
        predictions: Sequence[TierAStructurePrediction],
        output_tsv_path: Path | str,
    ) -> Path:
        """Export every isolated catalytic domain with its producer (``tool``) and ``method``."""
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
            "method",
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
                    stachelhaus = (
                        dom.signature_code
                        or dom.metadata.get("stachelhaus_code")
                        or "N/A"
                    )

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
                            dom.predicted_substrate or "N/A",
                            conf_str,
                            stachelhaus,
                            alt_str,
                            dom.tool,
                            dom.method or "N/A",
                        ]
                    )

        logger.info("Delivered catalytic domain predictions TSV to %s", tsv_p)
        return tsv_p

    def process_sample(
        self,
        input_path: Path | str,
        output_path: Path | str | None = None,
        maspr_file: Path | str | None = None,
        output_tsv_path: Path | str | None = None,
        engine: str = "ensemble",
        antismash_dir: Path | str | None = None,
        output_svg_dir: Path | str | None = None,
        skip_raichu: bool = False,
        skip_bgc_map: bool = False,
        skip_ripp: bool = False,
        **kwargs: Any,
    ) -> Step2StructureReport:
        """Ingest Step 1 consolidated database and generate Step 2 structure predictions.

        Args:
            input_path: Path to fungi_bgc_consolidated.json.
            output_path: Optional destination path for output JSON report.
            maspr_file: Optional external specificity predictions file (TSV/CSV/JSON).
            output_tsv_path: Optional destination path for stachelhaus_nn_predictions.tsv.
            engine: Prediction engine mode ('ensemble', 'maspr', 'antismash', 'raichu').
            antismash_dir: Optional path to antiSMASH directory. Auto-detected if omitted.
            output_svg_dir: Optional destination directory for RAIChU SVG diagrams.
            skip_raichu: Whether to skip chemical structure synthesis and SVG rendering.
            skip_bgc_map: Whether to skip BGC-MAP cross-modal structure matching.
            skip_ripp: Whether to skip RiPP precursor hunting and structure prediction.
            **kwargs: Extra parameters.

        Returns:
            Step2StructureReport detailing all predictions and summary metrics.
        """
        in_p = Path(input_path).expanduser().resolve()
        if not in_p.is_file():
            raise FileNotFoundError(f"Step 1 consolidated database not found: {in_p}")

        # Auto-detect antiSMASH directory if not explicitly provided
        if not antismash_dir:
            sample_dir = (
                in_p.parent.parent
                if in_p.parent.name == "consolidated"
                else in_p.parent
            )
            candidate_as = sample_dir / "antismash"
            if candidate_as.is_dir():
                antismash_dir = candidate_as

        antismash_data = AntiSmashHarvester.harvest_domains(antismash_dir)

        # Resolve output SVG directory for RAIChU diagrams
        svg_target: Path | None = None
        if not skip_raichu:
            if output_svg_dir:
                svg_target = Path(output_svg_dir).expanduser().resolve()
            elif output_path:
                svg_target = Path(output_path).expanduser().resolve().parent / "raichu"
            else:
                sample_dir = (
                    in_p.parent.parent
                    if in_p.parent.name == "consolidated"
                    else in_p.parent
                )
                svg_target = sample_dir / "structures" / "raichu"

        logger.info("Ingesting Step 1 database: %s", in_p)
        with open(in_p, "r", encoding="utf-8") as f:
            raw_data = json.load(f)

        report = ConsolidatedSampleReport.model_validate(raw_data)
        predictions: list[TierAStructurePrediction] = []
        self.bgc_map_warnings = []
        self._map_unavailable = False

        eligible_count = 0
        bypassed_count = 0

        for bgc in report.bgcs:
            pred = self.predict_bgc(
                bgc,
                maspr_file=maspr_file,
                engine=engine,
                antismash_data=antismash_data,
                antismash_dir=antismash_dir,
                output_svg_dir=svg_target,
                skip_raichu=skip_raichu,
                skip_bgc_map=skip_bgc_map,
                skip_ripp=skip_ripp,
                **kwargs,
            )
            predictions.append(pred)
            if pred.tractability_tier == "Tier A":
                eligible_count += 1
            else:
                bypassed_count += 1

        # Automatically resolve and export stachelhaus_nn_predictions.tsv
        tsv_target: Path | None = None
        if output_tsv_path:
            tsv_target = Path(output_tsv_path).expanduser().resolve()
        elif output_path:
            tsv_target = (
                Path(output_path).expanduser().resolve().parent
                / "stachelhaus_nn_predictions.tsv"
            )

        if tsv_target:
            self.export_specificity_tsv(predictions, tsv_target)

        raichu_smiles_count = sum(
            1 for p in predictions if p.predicted_structure_smiles
        )

        step2_report = Step2StructureReport(
            sample_id=report.sample_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            total_bgcs=len(report.bgcs),
            tier_a_eligible_count=eligible_count,
            tier_a_bypassed_count=bypassed_count,
            predictions=predictions,
            specificity_tsv_path=str(tsv_target) if tsv_target else None,
            metadata={
                "source_file": str(in_p),
                "engine": engine,
                "antismash_dir": str(antismash_dir) if antismash_dir else None,
                "tools": [f"{t.name} ({t.version})" for t in self._tools]
                + (
                    [f"{self._raichu.name} ({self._raichu.version})"]
                    if not skip_raichu and engine in ("ensemble", "raichu")
                    else []
                ),
                "specificity_tsv": str(tsv_target) if tsv_target else None,
                "raichu_structures_predicted": raichu_smiles_count,
                "raichu_svg_dir": str(svg_target) if svg_target else None,
                "bgc_map_method": METHOD_NOT_COMPUTED if skip_bgc_map else METHOD_BGC_MAP,
                "bgc_map_scored": sum(
                    1 for p in predictions if p.bgc_map_match_score is not None
                ),
                "bgc_map_skipped": skip_bgc_map,
                "bgc_map_warnings": list(self.bgc_map_warnings),
            },
        )

        if output_path:
            out_p = Path(output_path).expanduser().resolve()
            out_p.parent.mkdir(parents=True, exist_ok=True)
            with open(out_p, "w", encoding="utf-8") as f:
                f.write(step2_report.model_dump_json(indent=2))
            logger.info("Saved Step 2 structure prediction report to %s", out_p)

            updated_db_path = (
                out_p.parent / "fungi_bgc_consolidated_with_structures.json"
            )
            with open(updated_db_path, "w", encoding="utf-8") as f:
                f.write(report.model_dump_json(indent=2))
            logger.info("Saved augmented consolidated database to %s", updated_db_path)

        return step2_report
