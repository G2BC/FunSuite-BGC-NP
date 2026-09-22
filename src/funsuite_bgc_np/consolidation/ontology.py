"""Ontology mapping and coordinate standardization for BGC consolidation."""

from __future__ import annotations

import re

# Canonical FungiBGC product classes
CANONICAL_CLASSES = (
    "PKS",
    "NRPS",
    "Hybrid PKS-NRPS",
    "Terpene",
    "RiPP",
    "Isocyanide",
    "Saccharide",
    "Alkaloid",
    "Other",
)

# Rule-based ontology translation mapping.
# Keys are raw tool labels after `standardize_product_class` normalisation (lower-case,
# runs of whitespace/underscores collapsed to one space). Every value is one of
# CANONICAL_CLASSES. The vocabulary is documented in docs/data_dictionary.md §10.C.
CLASS_MAP = {
    # PKS variants
    "pks": "PKS",
    "t1pks": "PKS",
    "t2pks": "PKS",
    "t3pks": "PKS",
    "hr-pks": "PKS",
    "nr-pks": "PKS",
    "pr-pks": "PKS",
    "pks-like": "PKS",
    "polyketide": "PKS",
    "transat-pks": "PKS",
    "otherks": "PKS",
    "iterative-pks": "PKS",
    "mod_ks": "PKS",
    "ene_ks": "PKS",
    # NRPS variants
    "nrps": "NRPS",
    "nrps-like": "NRPS",
    "nrp": "NRPS",
    # Hybrids
    "t1pks,nrps": "Hybrid PKS-NRPS",
    "t1pks-nrps": "Hybrid PKS-NRPS",
    "pks-nrps": "Hybrid PKS-NRPS",
    "nrps-pks": "Hybrid PKS-NRPS",
    "hybrid": "Hybrid PKS-NRPS",
    "pks/nrps": "Hybrid PKS-NRPS",
    # Terpenes
    "terpene": "Terpene",
    "tc": "Terpene",
    "tc (ubia)": "Terpene",
    "tc (tri5)": "Terpene",
    "ppps": "Terpene",
    "diterpene": "Terpene",
    "sesquiterpene": "Terpene",
    "monoterpene": "Terpene",
    "triterpene": "Terpene",
    # RiPPs
    "ripp": "RiPP",
    "ripps": "RiPP",
    "fungal-ripp": "RiPP",
    "fungal-ripp-like": "RiPP",
    "dikaritin": "RiPP",
    "borosin": "RiPP",
    "amatoxin": "RiPP",
    "phallotoxin": "RiPP",
    "ustiloxin": "RiPP",
    "lanthipeptide": "RiPP",
    "thiopeptide": "RiPP",
    "lassopeptide": "RiPP",
    "proteusin": "RiPP",
    "cyanobactin": "RiPP",
    # Isocyanides
    "isocyanide": "Isocyanide",
    "pf05141": "Isocyanide",
    "dit1_pvca": "Isocyanide",
    # Saccharides
    "saccharide": "Saccharide",
    "oligosaccharide": "Saccharide",
    "aminoglycoside": "Saccharide",
    # Alkaloid. DMATS-type (dimethylallyltryptophan synthase) aromatic prenyltransferases
    # are the core enzymes of fungal indole alkaloid clusters (SMIPS/CASSIS "DMATS",
    # antiSMASH fungal "indole"); they are not terpene enzymes. Terpene-side prenyl
    # enzymes keep their own keys above ("ppps", "tc (ubia)").
    "alkaloid": "Alkaloid",
    "indole": "Alkaloid",
    "dmats": "Alkaloid",
    "prenyltransferase": "Alkaloid",
    # Other
    "other": "Other",
    "unclassified": "Other",
    "biosynthetic-tailoring": "Other",
    "putative": "Other",
    # Starship labels come from Starfish and describe a mobile genetic element (or its
    # cargo), not a biosynthetic pathway. They are listed explicitly so they resolve
    # deterministically to "Other" instead of falling through the substring rules;
    # the mobilome relationship is carried by MobilomeContext, not by the class.
    "starship": "Other",
    "starship-unclassified": "Other",
    "starship unclassified": "Other",
    "starship-cargo": "Other",
    "starship cargo": "Other",
}


def standardize_product_class(raw_class: str | None) -> str:
    """Map any raw tool product classification to canonical FungiBGC ontology."""
    if not raw_class:
        return "Other"

    cleaned = raw_class.strip().lower()
    cleaned = re.sub(r"[\s_]+", " ", cleaned).strip()

    # Exact match in mapping
    if cleaned in CLASS_MAP:
        return CLASS_MAP[cleaned]

    # Check for compound/hybrid patterns
    has_pks = any(term in cleaned for term in ("pks", "polyketide"))
    has_nrps = any(term in cleaned for term in ("nrps", "nrp"))
    if has_pks and has_nrps:
        return "Hybrid PKS-NRPS"
    if has_pks:
        return "PKS"
    if has_nrps:
        return "NRPS"
    if any(t in cleaned for t in ("terpene", "ubia", "tri5", "polyprenyl")):
        return "Terpene"
    if "ripp" in cleaned or "peptide" in cleaned:
        return "RiPP"
    if "isocyanide" in cleaned or "pf05141" in cleaned:
        return "Isocyanide"
    if "saccharide" in cleaned or "sugar" in cleaned:
        return "Saccharide"
    if any(t in cleaned for t in ("alkaloid", "indole", "dmats", "prenyl")):
        return "Alkaloid"

    return "Other"


def synthesize_consensus_class(classes: list[str]) -> str:
    """Synthesize a single consensus class from multiple tool classes."""
    std_classes = [standardize_product_class(c) for c in classes if c]
    if not std_classes:
        return "Other"

    unique_classes = set(std_classes)
    if len(unique_classes) == 1:
        return std_classes[0]

    # Check for Hybrid PKS-NRPS
    has_pks = any("PKS" in c for c in unique_classes)
    has_nrps = any("NRPS" in c for c in unique_classes)
    if has_pks and has_nrps:
        return "Hybrid PKS-NRPS"

    # Prioritize non-"Other" classes by frequency
    meaningful = [c for c in std_classes if c != "Other"]
    if not meaningful:
        return "Other"

    # Majority vote
    from collections import Counter

    counts = Counter(meaningful)
    top_class, _ = counts.most_common(1)[0]
    return top_class


def standardize_scaffold_name(scaffold: str, known_scaffolds: set[str] | None = None) -> str:
    """Ensure scaffold name matches assembly coordinate space (resolving version dots)."""
    clean = scaffold.strip()
    if not known_scaffolds:
        return clean

    if clean in known_scaffolds:
        return clean

    # Match ignoring dot versions (e.g. NC_007194 -> NC_007194.1)
    clean_stem = clean.split(".")[0]
    for candidate in known_scaffolds:
        if candidate.split(".")[0] == clean_stem:
            return candidate

    return clean


def calculate_interval_overlap(s1: int, e1: int, s2: int, e2: int) -> int:
    """Calculate 1-based inclusive base pair overlap length between two genomic intervals."""
    return max(0, min(e1, e2) - max(s1, s2) + 1)

