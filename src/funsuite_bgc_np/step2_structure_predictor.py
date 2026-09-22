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
import re
from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, ClassVar

from .consolidation.models import (
    METHOD_NOT_COMPUTED,
    ADomainFeature,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    GeneFeature,
    Step2StructureReport,
    TierAStructurePrediction,
    heuristic_method,
)

try:
    import os
    os.environ["MPLBACKEND"] = "Agg"
    try:
        import matplotlib
        matplotlib.use("Agg", force=True)
    except Exception:
        pass

    import raichu
    from pikachu.general import structure_to_smiles
    from raichu.antismash import load_antismash_gbk
    from raichu.representations import (
        ClusterRepresentation,
        DomainRepresentation,
        ModuleRepresentation,
    )
    from raichu.run_raichu import build_cluster

    RAICHU_AVAILABLE = True
except ImportError:
    RAICHU_AVAILABLE = False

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
                                    "start": int(feat.location.start),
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
                            cons = consensus_map.get(did, "mal")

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
                            elif cons == "mal":
                                top_sub = "Malonyl-CoA"
                                conf = 0.90
                            elif cons == "mmal":
                                top_sub = "Methylmalonyl-CoA"
                                conf = 0.90
                            else:
                                top_sub = cons
                                conf = 0.80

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
                                "confidence": round(float(conf), 2),
                                "stachelhaus_code": top_sig or "N/A",
                                "signature_code": top_sig or "N/A",
                                "alternative_substrates": alts,
                                "tool": "antiSMASH_PKSPredictor",
                                "consensus": cons,
                            }
                            domains_by_locus.setdefault(locus, []).append(entry)

            except Exception as json_err:
                logger.debug("Error parsing antiSMASH JSON file %s: %s", jf, json_err)

        # Sort domains per locus collinearly by start coordinate
        for locus in domains_by_locus:
            domains_by_locus[locus].sort(key=lambda d: d.get("start", 0))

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

        # Sort all extracted domains strictly by chromosomal start coordinate
        catalytic_domains.sort(key=lambda d: d.start)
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
# 6. RAICHU INTEGRATION (Reaction Analysis through Imaging of Chemical Units)
# ==============================================================================


class RaichuRunner(BaseTierATool):
    """RAIChU runner for modular enzymatic assembly, tailoring, and structure prediction.

    Translates collinear catalytic domain modules and predicted specificities into
    stereochemically resolved chemical structures (SMILES), cyclic products, and
    vector SVG pathway and product diagrams.
    Reference: Terlouw et al., J. Cheminform. 2024, DOI: 10.1186/s13321-024-00898-x
    """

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

    @property
    def name(self) -> str:
        return "RAIChU"

    @property
    def version(self) -> str:
        return "1.0.2"

    def extract_features(self, bgc: ConsolidatedBGC) -> list[ADomainFeature]:
        return []

    def predict(
        self,
        bgc: ConsolidatedBGC,
        domains: list[ADomainFeature],
        precomputed_file: Path | str | None = None,
        **kwargs: Any,
    ) -> list[ADomainFeature]:
        return domains

    def parse_output(self, output_path: Path | str) -> dict[str, dict[str, Any]]:
        return {}

    @classmethod
    def map_substrate(
        cls, substrate: str | None, is_pks: bool = False, is_starter: bool = False
    ) -> str:
        """Map substrate name to RAIChU-compatible substrate name."""
        if not substrate:
            if is_pks:
                return "ACETYL_COA" if is_starter else "MALONYL_COA"
            return "alanine"

        cleaned = str(substrate).strip().lower()
        if is_pks:
            if is_starter:
                if "prop" in cleaned:
                    return "PROPIONYL_COA"
                if "isobut" in cleaned:
                    return "ISOBUTYRYL_COA"
                if "benz" in cleaned:
                    return "BENZOYL_COA"
                return "ACETYL_COA"
            else:
                if "methyl" in cleaned and "methoxy" not in cleaned:
                    return "METHYLMALONYL_COA"
                elif "methoxy" in cleaned:
                    return "METHOXYMALONYL_COA"
                elif "ethyl" in cleaned:
                    return "ETHYLMALONYL_COA"
                return "MALONYL_COA"

        if cleaned in cls.SUBSTRATE_MAP:
            return cls.SUBSTRATE_MAP[cleaned]
        for k, v in cls.SUBSTRATE_MAP.items():
            if k in cleaned:
                return v
        return "alanine"

    @classmethod
    def find_antismash_region_file(
        cls, bgc: ConsolidatedBGC, antismash_dir: Path | str | None
    ) -> Path | None:
        """Locate corresponding antiSMASH region GenBank file for a consolidated BGC."""
        if not antismash_dir:
            return None
        as_path = Path(antismash_dir).expanduser().resolve()
        if not as_path.is_dir():
            return None

        scaffold = bgc.scaffold
        candidates = list(as_path.glob(f"*{scaffold}*.region*.gbk"))
        if not candidates:
            base_scaffold = scaffold.split(".")[0]
            candidates = list(as_path.glob(f"*{base_scaffold}*.region*.gbk"))

        if not candidates:
            return None

        if len(candidates) == 1:
            return candidates[0]

        return candidates[0]

    def build_synthetic_cluster(
        self, bgc: ConsolidatedBGC, domains: list[ADomainFeature]
    ) -> ClusterRepresentation | None:
        """Build synthetic ClusterRepresentation directly from ordered catalytic domains."""
        if not domains or not RAICHU_AVAILABLE:
            return None

        modules: list[ModuleRepresentation] = []
        for i, dom in enumerate(domains):
            is_first = i == 0
            is_last = i == len(domains) - 1
            gene = dom.gene_name or dom.locus_tag or f"gene_{i+1}"
            dtype = dom.domain_type.upper()

            if dtype == "A":
                sub = self.map_substrate(dom.predicted_substrate, is_pks=False)
                dom_reps: list[DomainRepresentation] = []
                if not is_first:
                    dom_reps.append(DomainRepresentation(gene, "C"))
                dom_reps.append(DomainRepresentation(gene, "A"))
                dom_reps.append(DomainRepresentation(gene, "PCP"))
                if is_last:
                    dom_reps.append(DomainRepresentation(gene, "TE"))
                modules.append(ModuleRepresentation("NRPS", None, sub, dom_reps))

            elif dtype == "AT":
                dom_reps = []
                if is_first:
                    sub = self.map_substrate(
                        dom.predicted_substrate, is_pks=True, is_starter=True
                    )
                    dom_reps.append(DomainRepresentation(gene, "AT"))
                    dom_reps.append(DomainRepresentation(gene, "ACP"))
                else:
                    sub = self.map_substrate(
                        dom.predicted_substrate, is_pks=True, is_starter=False
                    )
                    dom_reps.append(DomainRepresentation(gene, "KS"))
                    dom_reps.append(DomainRepresentation(gene, "AT"))
                    dom_reps.append(DomainRepresentation(gene, "ACP"))
                if is_last:
                    dom_reps.append(DomainRepresentation(gene, "TE"))
                modules.append(ModuleRepresentation("PKS", "PKS_CIS", sub, dom_reps))

        if not modules:
            return None

        return ClusterRepresentation(modules=modules)

    def predict_structure(
        self,
        bgc: ConsolidatedBGC,
        domains: list[ADomainFeature],
        antismash_dir: Path | str | None = None,
        output_svg_dir: Path | str | None = None,
    ) -> dict[str, Any]:
        """Synthesize chemical structure (SMILES) and render SVG diagrams using RAIChU."""
        result: dict[str, Any] = {
            "smiles": None,
            "linear_smiles": None,
            "cyclic_smiles": [],
            "pathway_svg": None,
            "product_svg": None,
            "details": {},
        }

        if not RAICHU_AVAILABLE:
            logger.debug(
                "RAIChU package is not installed; skipping chemical structure synthesis."
            )
            return result

        cluster_repr: ClusterRepresentation | None = None
        source_mode = "synthetic"

        # 1. Try antiSMASH region GenBank if available
        as_region = self.find_antismash_region_file(bgc, antismash_dir)
        if as_region and as_region.is_file():
            try:
                c_repr = load_antismash_gbk(str(as_region))
                functional_mods = [
                    m
                    for m in c_repr.modules
                    if any(
                        d.type in ("A", "AT", "KS", "C", "PCP", "ACP", "TE", "TD")
                        for d in m.domains
                    )
                ]
                if functional_mods:
                    a_doms = [d for d in domains if d.domain_type.upper() == "A"]
                    at_doms = [d for d in domains if d.domain_type.upper() == "AT"]
                    a_idx = 0
                    at_idx = 0

                    for i, m in enumerate(functional_mods):
                        if m.type == "NRPS":
                            if a_idx < len(a_doms):
                                m.substrate = self.map_substrate(
                                    a_doms[a_idx].predicted_substrate, is_pks=False
                                )
                                a_idx += 1
                            else:
                                m.substrate = "alanine"
                        elif m.type == "PKS":
                            is_starter = i == 0
                            if at_idx < len(at_doms):
                                m.substrate = self.map_substrate(
                                    at_doms[at_idx].predicted_substrate,
                                    is_pks=True,
                                    is_starter=is_starter,
                                )
                                at_idx += 1
                            else:
                                m.substrate = (
                                    "ACETYL_COA" if is_starter else "MALONYL_COA"
                                )

                    if not any(
                        any(d.type in ("TE", "TD") for d in m.domains)
                        for m in functional_mods
                    ):
                        last_gene = (
                            functional_mods[-1].domains[0].gene_name or "term"
                        )
                        functional_mods[-1].domains.append(
                            DomainRepresentation(last_gene, "TE")
                        )

                    c_repr.modules = functional_mods
                    cluster_repr = c_repr
                    source_mode = "antismash_region"
            except Exception as exc:
                logger.debug(
                    "antiSMASH region parsing in RAIChU failed for %s (%s): %s; falling back to synthetic cluster",
                    bgc.consolidated_id,
                    as_region.name,
                    exc,
                )
                cluster_repr = None

        # 2. Fallback to synthetic cluster builder from ordered domains
        if cluster_repr is None:
            cluster_repr = self.build_synthetic_cluster(bgc, domains)
            source_mode = "synthetic"

        if cluster_repr is None or not cluster_repr.modules:
            return result

        # 3. Build RAIChU cluster, compute intermediates, tailoring, and cyclic products
        try:
            cluster = build_cluster(cluster_repr, strict=False)
            cluster.compute_structures(compute_cyclic_products=True)
            cluster.do_tailoring()

            linear_mol = (
                cluster.linear_product
                if cluster.linear_product
                else cluster.chain_intermediate
            )
            linear_smiles = (
                structure_to_smiles(linear_mol) if linear_mol else None
            )

            cyclic_smiles: list[str] = []
            if cluster.cyclic_products:
                for cyclic_prod in cluster.cyclic_products:
                    try:
                        s = structure_to_smiles(cyclic_prod)
                        if s and s not in cyclic_smiles:
                            cyclic_smiles.append(s)
                    except Exception:
                        pass

            primary_smiles = cyclic_smiles[0] if cyclic_smiles else linear_smiles

            result["smiles"] = primary_smiles
            result["linear_smiles"] = linear_smiles
            result["cyclic_smiles"] = cyclic_smiles
            result["details"] = {
                "source_mode": source_mode,
                "cyclisation_type": getattr(cluster, "cyclisation_type", None),
                "modules_count": len(cluster.modules),
                "cyclic_products_count": len(cluster.cyclic_products),
            }

            # 4. Generate SVG visualizations if output directory provided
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
                "RAIChU enzymatic structure computation failed for %s: %s",
                bgc.consolidated_id,
                exc,
            )
            result["details"]["error"] = str(exc)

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
        """Initialize Step 2 Structure Predictor."""
        self._tools: list[BaseTierATool] = (
            list(tools) if tools else [StachelhausNnRunner(), RaichuRunner()]
        )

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
            as_path = Path(antismash_dir).expanduser().resolve()
            scaffold = bgc.scaffold
            matches = list(as_path.glob(f"*{scaffold}*.region*.gbk"))
            if not matches:
                base_scaffold = scaffold.split(".")[0]
                matches = list(as_path.glob(f"*{base_scaffold}*.region*.gbk"))
            if not matches:
                matches = list(as_path.glob(f"*{scaffold}*.gbk"))
            if not matches:
                matches = list(as_path.glob(f"*{bgc.consolidated_id}*.gbk"))
            if matches:
                return matches[0]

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
                        }
                except RaichuUnavailableError:
                    # Missing RAIChU is an installation failure; never degrade silently.
                    raise
                except Exception as ripp_exc:
                    logger.debug("RiPP structure prediction failed for %s: %s", bgc.consolidated_id, ripp_exc)

            # Cross-modal structure matching with BGC-MAP
            bgc_map_score = None
            if not skip_bgc_map and predicted_smiles and gbk_file and gbk_file.is_file():
                try:
                    from .bgc_mac_map import BgcMacMapRunner, check_bgc_annotation_assets

                    health = check_bgc_annotation_assets()
                    if health["ready"]:
                        map_runner = BgcMacMapRunner(lazy_load=True)
                        map_res = map_runner.match_product(gbk_file, predicted_smiles)
                        bgc_map_score = map_res.get("match_score")
                        logger.info("BGC-MAP match score for %s: %s", bgc.consolidated_id, bgc_map_score)
                except Exception as map_exc:
                    logger.debug("BGC-MAP scoring failed for %s: %s", bgc.consolidated_id, map_exc)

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
                metadata={
                    "engine": "ripp_hunter_raichu",
                    "ripp_hunter_method": RIPP_HUNTER_METHOD,
                    "total_monomers_predicted": len(monomers),
                    "raichu_smiles": predicted_smiles,
                    "bgc_map_match_score": bgc_map_score,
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
            elif not isinstance(tool, RaichuRunner):
                all_catalytic_domains = tool.predict(
                    bgc=bgc,
                    domains=all_catalytic_domains,
                    precomputed_file=maspr_file,
                    **kwargs,
                )

        # Ensure all domains remain collinearly sorted by genomic start position
        all_catalytic_domains.sort(key=lambda d: d.start)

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

        if not skip_raichu and engine in ("ensemble", "raichu"):
            raichu_runner = next(
                (t for t in self._tools if isinstance(t, RaichuRunner)),
                RaichuRunner(),
            )
            raichu_res = raichu_runner.predict_structure(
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

        # 5. Cross-modal structure matching with BGC-MAP
        bgc_map_score: float | None = None
        if not skip_bgc_map and predicted_smiles:
            gbk_file = self._find_bgc_genbank(bgc, antismash_dir=antismash_dir)
            if gbk_file and gbk_file.is_file():
                try:
                    from .bgc_mac_map import (
                        BgcMacMapRunner,
                        check_bgc_annotation_assets,
                    )

                    health = check_bgc_annotation_assets()
                    if health["ready"]:
                        map_runner = BgcMacMapRunner(lazy_load=True)
                        map_res = map_runner.match_product(gbk_file, predicted_smiles)
                        bgc_map_score = map_res.get("match_score")
                        logger.info(
                            "BGC-MAP match score for %s: %s",
                            bgc.consolidated_id,
                            bgc_map_score,
                        )
                except Exception as exc:
                    logger.debug(
                        "BGC-MAP scoring failed for %s: %s",
                        bgc.consolidated_id,
                        exc,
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
            metadata={
                "tools_executed": [t.name for t in self._tools],
                "engine": engine,
                "total_domains_detected": len(all_catalytic_domains),
                "total_monomers_predicted": len(monomers),
                "raichu_smiles": predicted_smiles,
                "bgc_map_match_score": bgc_map_score,
            },
        )
        bgc.structure_prediction = prediction
        return prediction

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
                "tools": [f"{t.name} ({t.version})" for t in self._tools],
                "specificity_tsv": str(tsv_target) if tsv_target else None,
                "raichu_structures_predicted": raichu_smiles_count,
                "raichu_svg_dir": str(svg_target) if svg_target else None,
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
