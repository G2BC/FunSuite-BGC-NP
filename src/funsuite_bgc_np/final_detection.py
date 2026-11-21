"""What the final output's summaries say about detection: the BGCs a BGC Mining detector called (T644, narrowed by T823).

A BGC exists only when a BGC Mining detector called it (T823, the user's rule of 2026-11-21): a Starship no detector called has no BGC, it is a sequence with genes to be annotated. The summary columns
(``bgcs``, ``tier_*``, ``classes``, ``genes_in_bgcs``; ``bgc_count``, ``bgc_classes``) therefore count detected BGCs only, and the columns here say it too. A BGC is *detected* when at least one detecting tool
predicted it (``detector_tool_names``: CoreFinder, BiG-SCAPE and the MIBiG search annotate and never detect, T447). ``no_bgc_detected`` (``yes`` / ``no``, and the bool of ``final_report``) is the flag the
user reads: ``yes`` exactly when no BGC is detected, which for a Gene Prediction input is exactly when the report has no BGC. Read from the merged report, never inferred.
"""

from __future__ import annotations

from typing import Any

from .consolidation.models import detector_tool_names

#: The columns of ``genome_summary.tsv``, after the older ones; ``no_bgc_detected`` first, the one the user reads.
DETECTION_COLUMNS = ("no_bgc_detected", "bgcs_detected", "classes_detected", "genes_in_detected_bgcs")
#: The columns ``starship_summary.tsv`` gains: its older ``bgc_count`` / ``bgc_classes`` have no gene count to pair with ``genes_in_detected_bgcs``.
STARSHIP_DETECTION_COLUMNS = tuple(c for c in DETECTION_COLUMNS if c != "genes_in_detected_bgcs")


def is_detected(bgc: dict[str, Any]) -> bool:
    """A BGC at least one BGC Mining detector predicted."""
    return bool(detector_tool_names(p["tool_name"] for p in bgc.get("tool_predictions") or [] if isinstance(p, dict) and p.get("tool_name")))


def no_bgc_detected(data: dict[str, Any]) -> bool:
    """``True`` when no BGC of the report was detected (a genome or a Gene Prediction sequence with no BGC)."""
    return not any(is_detected(bgc) for bgc in data.get("bgcs") or [])


def detection_cells(data: dict[str, Any]) -> dict[str, Any]:
    """The cells of :data:`DETECTION_COLUMNS` for the report (``classes_detected`` in the format of ``classes``: ``Terpene=1;NRPS=2``)."""
    bgcs = data.get("bgcs") or []
    detected = [bgc for bgc in bgcs if is_detected(bgc)]
    classes: dict[str, int] = {}
    for bgc in detected:
        classes[bgc.get("consensus_class")] = classes.get(bgc.get("consensus_class"), 0) + 1
    return {
        "no_bgc_detected": "yes" if not detected else "no", "bgcs_detected": len(detected),
        "classes_detected": ";".join(f"{name}={count}" for name, count in sorted(classes.items())),
        "genes_in_detected_bgcs": sum(len(bgc.get("genes") or []) for bgc in detected),
    }


def readme_lines() -> list[str]:
    return [
        "detection: a BGC exists only when a BGC Mining detector called it, so a sequence no detector called has no BGC and its genes are listed with an empty bgc_id. no_bgc_detected (yes / no; also "
        "final_report.no_bgc_detected) is yes exactly when no BGC Mining detector called a BGC; bgcs_detected counts the BGCs at least one detector predicted (CoreFinder, BiG-SCAPE and the MIBiG search "
        "annotate and never detect), classes_detected and genes_in_detected_bgcs (genome_summary) count only those BGCs.",
    ]
