"""Rule variants that would stop a self-resistance candidate being the cluster's own enzyme: the definitions and the counts.

A maintainer module, never run by a pipeline; ``resistance_calibration.py variants`` is its command and ``docs/benchmarks/resistance_calibration.md`` (section 8) its report. It changes no rule,
writes no record and moves no gate: it measures what each variant would cost (candidates removed, documented positives lost) and which of the genes the reference survey graded it would
remove. The survey (:mod:`resistance_reference_survey`) says, for the 220 candidates, which flagged genes a reference states to be a step of the cluster's own pathway (3), which it only
hypothesises (3), which are a bare cluster membership (1) and which are documented resistance genes (2); the variants below were conceived after those three errors were known, so "removes
3 of 3" describes a fit and never a validation, and five verdicts cannot validate a rule. What the counts can show is a variant's cost and whether a signal exists at all.

**The variants** (each one sentence a policy could carry; the fields they read):

* ``D``, detector label: a candidate is excluded when a BGC Mining detector labels its gene biosynthetic: in ``bgc_mining.json`` ``bgcs[].genes[]`` of any BGC that lists the gene, ``function`` is
  ``biosynthetic`` or ``biosynthetic-additional``, or ``is_core`` or ``is_tailoring`` is true.
* ``D-core``, core call only (added after the labels of the eight known genes were read): excluded when ``function == "biosynthetic"`` or ``is_core`` is true.
* ``R-independent``, final role without any reference of the genome's own strain or species: excluded when the gene's role is biosynthetic (``scaffold_biosynthesis``, ``tailoring`` or
  ``precursor_biosynthesis``) in the reconciliation that leaves out the resistance track's rows and every ``ref_hit`` row flagged ``non_independent`` (taxon relations R0 to R2).
* ``R-reference``, the role that exists only through such a reference: excluded when the role is biosynthetic with those rows and is not once they are left out. It is circular against the
  survey's Swiss-Prot verdicts and does nothing in a genome nobody has studied; it is printed apart from ``R-independent`` and never added to it.
* ``E``, control: excluded when the gene's protein class is an enzyme class of the class map or its accepted ``ec`` is not empty. It is there to show why "an enzyme in a cluster" is not the
  criterion (a proteasome subunit, HMG-CoA reductase and IMP dehydrogenase are all enzymes).
* ``+P`` (each variant again): a candidate whose documented-target panel matched (``target_panel_status == "matched"``) stays a candidate.

A variant is decided for a gene only when the fields it reads were recorded: ``D`` and ``D-core`` need the gene in a BGC of the report, the ``R`` and ``E`` variants need an annotation run that
read the gene (the kept eleven-genome trees hold none), ``+P`` needs a panel status other than ``not_read``. A gene a variant cannot decide is counted apart and never as kept or removed.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

import resistance_reference_survey as sv

BIOSYNTHETIC_ROLES: tuple[str, ...] = ("scaffold_biosynthesis", "tailoring", "precursor_biosynthesis")
DETECTOR_FUNCTIONS: tuple[str, ...] = ("biosynthetic", "biosynthetic-additional")
CORE_FUNCTIONS: tuple[str, ...] = ("biosynthetic",)
PANEL_MATCHED, PANEL_NOT_READ = "matched", "not_read"

#: The variants in the order they are printed, with the one sentence of each. ``added`` marks a variant that is not in the list the question started with.
VARIANTS: Mapping[str, dict[str, Any]] = {
    "D": {"added": False, "sentence": "a BGC Mining detector labels the gene biosynthetic (function biosynthetic or biosynthetic-additional, a core call or a tailoring label)"},
    "D-core": {"added": True, "sentence": "a BGC Mining core call (function biosynthetic, is_core); added after the labels of the eight known genes were read"},
    "R-independent": {"added": False, "sentence": "the final role is biosynthetic with every reference hit of the genome's own strain or species left out"},
    "R-reference": {"added": False, "sentence": "the final role is biosynthetic only through a reference hit of the genome's own strain or species (circular against the survey's verdicts)"},
    "E": {"added": False, "sentence": "the protein class is an enzyme class or an EC number is accepted (a control: it is expected to remove documented resistance genes)"},
}

#: How the survey graded a candidate, from the strongest statement to none; ``other_entry`` is a Swiss-Prot entry no sentence grades and ``no_entry`` has none (a homologue at most).
SURVEY_CLASSES: tuple[str, ...] = ("stated_error", "hedged_error", "membership_only_error", "confirmation", "hedged_confirmation", "other_entry", "no_entry")


def detector_labels(listings: Iterable[Mapping[str, Any]]) -> dict[str, Any] | None:
    """What BGC Mining's detectors say of one gene, from every record of it in the BGCs that list it (``None``: no BGC lists it): the set of ``function`` values, and whether any record has
    ``is_core`` or ``is_tailoring``."""
    records = list(listings)
    if not records:
        return None
    return {
        "functions": sorted({str(r.get("function")) for r in records if r.get("function") is not None}),
        "is_core": any(bool(r.get("is_core")) for r in records),
        "is_tailoring": any(bool(r.get("is_tailoring")) for r in records),
    }


def detector_label_rows(bgcs: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """``{locus tag: detector_labels}`` for every gene of the BGCs of a BGC Mining report (a gene two BGCs list has its records combined)."""
    listings: dict[str, list[Mapping[str, Any]]] = {}
    for bgc in bgcs:
        for gene in bgc.get("genes") or []:
            listings.setdefault(str(gene["locus_tag"]), []).append(gene)
    return {tag: labels for tag, records in listings.items() if (labels := detector_labels(records)) is not None}


def survey_class(swissprot: Mapping[str, Any] | None) -> str:
    """The survey's class of a candidate from its Swiss-Prot verdict (``verdict`` of the survey's reference row: ``kind``, ``grade``, ``leans``; ``None`` for a gene with no entry)."""
    if not swissprot or swissprot.get("state") != sv.ENTRY or not swissprot.get("verdict"):
        return "no_entry"
    verdict = swissprot["verdict"]
    kind, grade, leans = verdict.get("kind"), verdict.get("grade"), verdict.get("leans")
    if kind == sv.ERROR and grade == sv.STATED:
        return "stated_error"
    if kind == sv.CONFIRMATION and grade == sv.STATED:
        return "confirmation"
    if kind == sv.UNDETERMINED and grade == sv.HEDGED:
        return "hedged_error" if leans == sv.ERROR else "hedged_confirmation"
    if kind == sv.UNDETERMINED and grade == sv.MEMBERSHIP_ONLY:
        return "membership_only_error"
    return "other_entry"


#: What gave a gene its role, from the sentence "Role from ..." that reconciliation writes into the gene's summary (the first match wins).
ROLE_BASES: tuple[tuple[str, str], ...] = (
    (r"^Role from the class\b", "class"),
    (r"^Role from the core call\b", "core_call"),
    (r"^Role from the characterized reference\b", "characterized_reference"),
    (r"^Role from the syntenic\b", "syntenic_ortholog"),
    (r"^Role from the KofamScan\b", "kofamscan_ortholog"),
    (r"^Role from P4\b", "p4_housekeeping"),
    (r"^Role from enzyme evidence\b", "enzyme_evidence"),
    (r"^Role from no role-giving class\b", "no_role_giving_class"),
)


def role_basis(summary: str | None) -> str:
    """What gave the gene its role, read from its summary: ``class`` (a class of the class map), ``core_call`` (a rule-based miner's call), ``characterized_reference`` (the gene's own reference entry),
    ``syntenic_ortholog``, ``kofamscan_ortholog``, ``p4_housekeeping``, ``enzyme_evidence`` (an accepted EC or a GO sign, no class), ``no_role_giving_class`` (family or orthology evidence only), ``none`` (no evidence: the gene is unknown) or ``other``."""
    match = re.search(r"Role from[^.]*", summary or "")
    if match is None:
        return "none" if (summary or "").startswith("Unknown (E5)") else "other"
    for pattern, name in ROLE_BASES:
        if re.search(pattern, match.group(0)):
            return name
    return "other"


def is_biosynthetic_role(role: str | None) -> bool:
    return role in BIOSYNTHETIC_ROLES


def decide(variant: str, gene: Mapping[str, Any], *, plus_panel: bool = False) -> bool | None:
    """Whether ``variant`` excludes the candidate ``gene`` (``True``), keeps it (``False``) or cannot be decided from what was recorded (``None``).

    ``gene`` carries ``detector`` (:func:`detector_labels`, ``None`` when no BGC lists the gene), ``panel_status`` and, from an annotation run, ``annotation``: ``role``, ``role_independent``
    (``None``: not assessed, an informative reference hit has no recorded taxon relation), ``enzyme_class`` (``None``: no class), ``protein_class`` and ``ec``. With ``plus_panel`` a matched
    panel keeps the candidate, and a panel that was not read leaves the gene undecided where it would otherwise be excluded (it could have matched)."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    decision = _decide(variant, gene)
    if plus_panel and decision:
        status = gene.get("panel_status")
        if status == PANEL_MATCHED:
            return False
        if status in (None, PANEL_NOT_READ):
            return None
    return decision


def _decide(variant: str, gene: Mapping[str, Any]) -> bool | None:
    if variant in ("D", "D-core"):
        labels = gene.get("detector")
        if labels is None:
            return None
        functions = set(labels["functions"])
        if variant == "D-core":
            return bool(functions & set(CORE_FUNCTIONS)) or bool(labels["is_core"])
        return bool(functions & set(DETECTOR_FUNCTIONS)) or bool(labels["is_core"]) or bool(labels["is_tailoring"])
    annotation = gene.get("annotation")
    if not annotation:
        return None
    if variant == "E":
        return bool(annotation.get("enzyme_class")) or bool(annotation.get("ec"))
    role = annotation.get("role")
    independent = annotation.get("role_independent", "unset")
    if variant == "R-independent":
        if independent is None or independent == "unset":
            return None
        return is_biosynthetic_role(independent)
    if variant == "R-reference":
        if independent is None or independent == "unset":
            return None
        return is_biosynthetic_role(role) and not is_biosynthetic_role(independent)
    raise ValueError(variant)


def tally(genes: Sequence[Mapping[str, Any]], variant: str, *, plus_panel: bool = False) -> dict[str, Any]:
    """What one variant does to a set of candidates: how many it can decide, how many stay, the genes it removes by the survey's class and family, and which documented positives stay.

    ``genes`` rows carry ``genome``, ``locus_tag``, ``flagged`` (one of the 16 genes of measurement 1), ``survey`` (:func:`survey_class`), ``family``, ``documented`` (the documented pair the gene
    is a target of, or ``None``) and ``strict`` (the gene is one of the strict recalls of measurement 2)."""
    rows = [(gene, decide(variant, gene, plus_panel=plus_panel)) for gene in genes]
    decided = [(g, d) for g, d in rows if d is not None]
    removed = [g for g, d in decided if d]
    kept = [g for g, d in decided if not d]
    undecided = [g for g, d in rows if d is None]
    by_class: dict[str, list[str]] = {c: [] for c in SURVEY_CLASSES}
    for gene in removed:
        by_class[gene["survey"]].append(f"{gene['genome']}|{gene['locus_tag']}")
    documented = [g for g in genes if g.get("documented")]
    return {
        "variant": variant,
        "plus_panel": plus_panel,
        "candidates": len(genes),
        "decided": len(decided),
        "undecided": len(undecided),
        "excluded": len(removed),
        "left": len(kept),
        "left_by_genome": dict(sorted(Counter(g["genome"] for g in kept).items())),
        "flagged_left": sorted(f"{g['genome']}|{g['locus_tag']}" for g in kept if g.get("flagged")),
        "flagged_excluded": sorted(f"{g['genome']}|{g['locus_tag']}" for g in removed if g.get("flagged")),
        "removed_by_survey_class": {c: genes_ for c, genes_ in by_class.items()},
        "removed_families": dict(sorted(Counter(g.get("family") or "other" for g in removed).items(), key=lambda kv: (-kv[1], kv[0]))),
        "documented": {
            f"{g['genome']}|{g['locus_tag']}": {"case": g["documented"], "strict": bool(g.get("strict")), "decision": next((d for gg, d in rows if gg is g), None)}
            for g in documented
        },
        "documented_kept": sorted(f"{g['genome']}|{g['locus_tag']}" for g, d in decided if not d and g.get("documented")),
        "documented_excluded": sorted(f"{g['genome']}|{g['locus_tag']}" for g, d in decided if d and g.get("documented")),
        "documented_undecided": sorted(f"{g['genome']}|{g['locus_tag']}" for g, d in rows if d is None and g.get("documented")),
    }


def documented_genes(record: Mapping[str, Any], candidate_keys: Iterable[str]) -> dict[str, dict[str, Any]]:
    """The documented positives among the candidates, from the record of measurement 2: ``{genome|locus tag: {case, strict}}``. ``strict`` is the case the criterion recalled at its first stage
    (the strict recall's numerator); a documented pair whose gene the pipeline flags without recalling it (the mycophenolic acid gene, whose curated cluster could not be mapped) is documented
    and not strict."""
    keys = set(candidate_keys)
    found: dict[str, dict[str, Any]] = {}
    for case in record.get("cases") or []:
        genome = case.get("genome")
        for tag in sorted(set(case.get("target_tags") or [])):
            key = f"{genome}|{tag}"
            if key in keys:
                found[key] = {"case": case["case"], "strict": case.get("stage") == "candidate"}
    return found
