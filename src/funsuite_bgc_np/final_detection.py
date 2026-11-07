"""What the final output's summaries say about detection: the BGCs a BGC Mining detector called, apart from the whole-sequence BGC of a Gene Prediction sequence (T644).

The whole-sequence BGC (T589, ``ConsolidatedBGC.whole_sequence``) is a unit of analysis made by a FunSuite rule when no detector called a BGC on a Gene Prediction sequence: no tool prediction, class
``Other``, tier ``Low``. The existing summary columns (``bgcs``, ``tier_*``, ``classes``, ``genes_in_bgcs``; ``bgc_count``, ``bgc_classes``) keep their meaning and include it (the user's decision of
2026-11-01, T644 D1 = A); the columns here say what a detector found. A BGC is *detected* when at least one detecting tool predicted it (``detector_tool_names``: CoreFinder, BiG-SCAPE and the MIBiG
search annotate and never detect, T447), so an evidence-only CoreFinder answer at sequence scope (T611, T614) does not make one. ``no_bgc_detected`` (``yes`` / ``no``, and the bool of
``final_report``) is the flag the user reads: ``yes`` exactly when no BGC is detected. Read from the merged report, never inferred; ``tests/test_final_output_detection.py`` keeps it equal to the
consolidation's own record (``metadata.whole_starship_bgc`` ``applied``) for a Gene Prediction input.
"""

from __future__ import annotations

from typing import Any

from .consolidation.models import detector_tool_names

#: The columns of ``genome_summary.tsv``, after the older ones; ``no_bgc_detected`` first, the one the user reads.
DETECTION_COLUMNS = ("no_bgc_detected", "bgcs_detected", "whole_sequence_bgc", "classes_detected", "genes_in_detected_bgcs")
#: The columns ``starship_summary.tsv`` gains: its older ``bgc_count`` / ``bgc_classes`` have no gene count to pair with ``genes_in_detected_bgcs``.
STARSHIP_DETECTION_COLUMNS = tuple(c for c in DETECTION_COLUMNS if c != "genes_in_detected_bgcs")


def is_detected(bgc: dict[str, Any]) -> bool:
    """A BGC at least one BGC Mining detector predicted (the whole-sequence BGC has no tool prediction and is never detected)."""
    if bgc.get("whole_sequence"):
        return False
    return bool(detector_tool_names(p["tool_name"] for p in bgc.get("tool_predictions") or [] if isinstance(p, dict) and p.get("tool_name")))


def no_bgc_detected(data: dict[str, Any]) -> bool:
    """``True`` when no BGC of the report was detected (a genome with no BGC, or a Gene Prediction sequence whose only BGC is the whole-sequence one)."""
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
        "whole_sequence_bgc": "yes" if any(bgc.get("whole_sequence") for bgc in bgcs) else "no",
        "classes_detected": ";".join(f"{name}={count}" for name, count in sorted(classes.items())),
        "genes_in_detected_bgcs": sum(len(bgc.get("genes") or []) for bgc in detected),
    }


def readme_lines() -> list[str]:
    return [
        "detection: the older counts (genome_summary bgcs, tier_multi_evidence / tier_single_evidence / tier_anchor_only / tier_no_detector, classes, genes_in_bgcs; starship_summary bgc_count, bgc_ids, bgc_classes) include the whole-sequence BGC of a Gene Prediction "
        "sequence (a unit of analysis FunSuite makes when no detector called a BGC: class Other, tier no_detector, no tool prediction). no_bgc_detected (yes / no; also final_report.no_bgc_detected) is yes exactly when "
        "no BGC Mining detector called a BGC; bgcs_detected counts the BGCs at least one detector predicted (CoreFinder, BiG-SCAPE and the MIBiG search annotate and never detect), whole_sequence_bgc says "
        "whether the report holds the whole-sequence BGC, classes_detected and genes_in_detected_bgcs (genome_summary) count only the detected BGCs.",
    ]
