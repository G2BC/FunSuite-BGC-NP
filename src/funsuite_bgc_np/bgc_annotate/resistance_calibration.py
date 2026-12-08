"""The calibration of the resistance submodule and its records (T696, board decision 79; the T282 pattern; spec ``docs/bgc_annotate.md`` §33.12).

The R-track (T690-T695) shipped with constants that are starting values, not measurements: the two-allele rule's ``min_outside_copies`` and
``count_fragmented_matches`` (``TOOL_DEFAULTS["self_resistance"]``), BUSCO's 85 % filter that T692 chose not to apply, the lineage set (T691) and the absence of any family-level
suppression. The review that built the pack (``resistance_review.md`` §8.3 and §10.3) found **no tool in the lineage that reports a precision figure or uses a negative set** and
asked for six measurements before a resistance call counts for anything. This module is the statistics, the rules and the layout of the records those measurements write; the
maintainer script ``tests/benchmark/resistance_calibration.py`` runs them (never a pipeline), each writes a record under ``resources/resistance/``, and everything the pipeline
reads is a constant that **traces to one of those records**. The statistics are T688's (:mod:`.virulence_calibration`: Wilson, MCC, PR-AUC, the cluster bootstrap), imported and not
written again.

* **Measurement 1, precision on a fungal decoy set** (:data:`M1`): the 427 Ascomycota MIBiG entries. A gene the two-allele criterion flags that MIBiG curates as ``Scaffold
  biosynthesis``, ``Tailoring`` or ``Precursor biosynthesis`` is an **error by construction** (:data:`BIOSYNTHETIC_CATEGORIES`). MIBiG curates a function for only a small share of its
  genes, so the error rate this gives is a **floor** (the uncurated flagged genes are of unknown status) and the record says so; it also reports the rate among the curated flagged genes.
* **Measurement 2, recall on the documented fungal pairs** (:data:`M2`): T693's cases, each on its producer's annotated assembly, with the stage at which the criterion fired
  (:data:`STAGES`): the target gene is a BUSCO marker match, has a second allele outside every BGC, or neither.
* **Measurement 3, background yield per genome** (:data:`M3`), with the distribution by gene family and the rule that says when a family dominates (:func:`dominance`).
* **Measurement 4, boundary sensitivity** (:data:`M4`), from the ``boundary_distance_bp`` that T692 records on every row.
* **Measurement 5, separation from the clinical markers** (:data:`M5`), on an *A. fumigatus* genome that is not Af293.
* **Measurement 6, the lineage-set choice** (:data:`M6`): the class set against ``ascomycota_odb12.2``.

**The release gate** (``policies.P6.release_gate``, enforced by :func:`gate_problems` and ``tests/test_resistance_calibration.py``). Two things are fixed by T689 and are not weakened here: no
resistance call contributes to role reconciliation (a contract of T694's loader and ``tests/test_resistance_block.py``), and **the BGC-level ``resistance_candidates`` block is not surfaced as
a prioritisation signal in the web until measurements 1, 2 and 3 are recorded AND the error rate of measurement 1 has been approved to be stated in print.** The approval is a decision of the
project's, not of a threshold this code could invent: ``release_gate.error_rate.approved`` is ``null`` until the user gives it, and it names the sha256 of the record whose rate was approved, so a
re-measurement closes the gate again until the new rate is approved.

Nothing here runs at annotation time but :func:`gate_state`, which :mod:`.resistance_block` writes into ``metadata.reconciliation.resistance``.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from importlib import resources
from typing import Any

import yaml

from ..consolidation.models import heuristic_method
from .virulence_calibration import CalibrationError, wilson_interval

#: ``method`` of every record: a FunSuite measurement over the annotator's own output, MIBiG's curation and the assemblies named in the panel.
METHOD = heuristic_method("resistance-calibration")
RECORD_FORMAT = "1"
M1, M2, M3, M4, M5, M6 = "1", "2", "3", "4", "5", "6"
MEASUREMENTS: tuple[str, ...] = (M1, M2, M3, M4, M5, M6)
#: The file each measurement's record is, under ``resources/resistance/``.
RECORD_FILES: Mapping[str, str] = {
    M1: "decoy_precision.json",
    M2: "positive_recall.json",
    M3: "background_yield.json",
    M4: "boundary_sensitivity.json",
    M5: "clinical_marker_separation.json",
    M6: "lineage_set_choice.json",
}
RECORD_DIR = ("resistance",)
PANEL_FILE = "calibration_panel.yaml"
#: The review of the panel: it names the panel file by sha256 (the panel keeps the bytes the records name, so its own status is the proposal's).
PANEL_REVIEW_FILE = "calibration_panel_review.yaml"
#: The measurements that must be recorded before the BGC-level block may be surfaced as a prioritisation signal (the card's release gate), and the one whose error rate must be approved.
SURFACE_REQUIRES: tuple[str, ...] = (M1, M2, M3)
ERROR_RATE_MEASUREMENT = M1

# --------------------------------------------------------------------------- measurement 1: the decoy set

#: MIBiG's ``Gene function`` categories that mean the gene is part of the cluster's biosynthesis and is NOT, as curated, a self-resistance determinant: a gene the criterion flags with one of
#: them is an error by construction (``resistance_review.md`` §10.3 item 1). ``Resistance/immunity`` is the positive category (no fungal entry carries it); the others are neutral.
BIOSYNTHETIC_CATEGORIES: tuple[str, ...] = ("Scaffold biosynthesis", "Tailoring", "Precursor biosynthesis")
RESISTANCE_CATEGORY = "Resistance/immunity"


def decoy_counts(flagged: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Measurement 1's counts over flagged genes (rows: ``categories``, the MIBiG function categories of the gene, an empty list when MIBiG curates none).

    ``errors`` are flagged genes with at least one of :data:`BIOSYNTHETIC_CATEGORIES`; ``curated_other`` flagged genes curated with another function only; ``uncurated`` flagged genes MIBiG
    curates no function for. **The error rate is a floor** (``errors / flagged``): an uncurated flagged gene may be an error nobody labelled. ``error_rate_among_curated`` leaves the uncurated out
    and is the rate among the genes whose status MIBiG states. Both carry a Wilson 95 % interval."""
    errors = other = uncurated = flagged_total = resistance = 0
    for row in flagged:
        flagged_total += 1
        categories = set(row.get("categories") or ())
        if categories & set(BIOSYNTHETIC_CATEGORIES):
            errors += 1
        elif RESISTANCE_CATEGORY in categories:
            resistance += 1
        elif categories:
            other += 1
        else:
            uncurated += 1
    curated = errors + other + resistance

    def rate(k: int, n: int) -> dict[str, Any]:
        low, high = wilson_interval(k, n)
        return {"k": k, "n": n, "rate": None if n == 0 else round(k / n, 4), "wilson95": [round(low, 4), round(high, 4)]}

    return {
        "flagged": flagged_total,
        "errors": errors,
        "curated_other": other,
        "curated_resistance": resistance,
        "uncurated": uncurated,
        "curated": curated,
        "error_rate_floor": rate(errors, flagged_total),
        "error_rate_among_curated": rate(errors, curated),
        "uncurated_share": rate(uncurated, flagged_total),
    }


# --------------------------------------------------------------------------- measurement 2: the documented pairs

#: The stages at which a documented target gene can fall out of the criterion, in the order the test makes them, and the words of each.
NOT_MEASURABLE = "not_measurable"
LOCUS_NOT_FOUND = "locus_not_found"
TARGET_NOT_FOUND = "target_not_found"
NOT_A_MARKER = "not_a_marker_match"
COLOCATION_ONLY = "colocation_only"
CANDIDATE = "candidate"
STAGES: Mapping[str, str] = {
    NOT_MEASURABLE: "the producer has no annotated assembly, so the genome cannot be searched",
    LOCUS_NOT_FOUND: "the curated cluster's proteins are not in the assembly (another strain, or not sequenced)",
    TARGET_NOT_FOUND: "the cluster is in the assembly but the documented gene could not be told in it",
    NOT_A_MARKER: "the gene is in the cluster and matches no conserved single-copy BUSCO marker above its cutoff: the criterion cannot reach it",
    COLOCATION_ONLY: "the gene is a marker match inside the cluster and the assembly holds no second allele outside every BGC (a co-location, not a candidate)",
    CANDIDATE: "the gene is a marker match inside the cluster with a second allele outside every BGC: the criterion fires",
}
#: The stages at which the criterion was run on the gene (a recall is computed over these only; the others are reported apart, never as misses of the criterion).
MEASURED_STAGES: tuple[str, ...] = (NOT_A_MARKER, COLOCATION_ONLY, CANDIDATE)
#: The number to beat (``resistance_review.md`` §8.2): FunARTS's strict recall on its 13 positive controls (2 of 13).
FUNARTS_STRICT_RECALL = {"hits": 2, "controls": 13}


def stage_of(*, genome: bool, locus_found: bool, target_found: bool, marker: bool, outside_copies: int, min_outside_copies: int) -> str:
    """The stage a documented gene reaches (:data:`STAGES`)."""
    if not genome:
        return NOT_MEASURABLE
    if not locus_found:
        return LOCUS_NOT_FOUND
    if not target_found:
        return TARGET_NOT_FOUND
    if not marker:
        return NOT_A_MARKER
    return CANDIDATE if outside_copies >= min_outside_copies else COLOCATION_ONLY


def recall_summary(stages: Iterable[str]) -> dict[str, Any]:
    """Recall of the criterion over the cases it was run on, and the figures that make it readable: ``fired`` (candidates), ``reached`` (the gene is a marker match: candidate or co-location) and
    ``measured`` (the criterion was run on the gene), each against ``measured`` and against all cases. A case that was not measured is counted by its stage and is no miss."""
    counts: dict[str, int] = {stage: 0 for stage in STAGES}
    for stage in stages:
        counts[stage] += 1
    measured = sum(counts[s] for s in MEASURED_STAGES)
    fired = counts[CANDIDATE]
    reached = counts[CANDIDATE] + counts[COLOCATION_ONLY]

    def rate(k: int, n: int) -> dict[str, Any]:
        low, high = wilson_interval(k, n)
        return {"k": k, "n": n, "rate": None if n == 0 else round(k / n, 4), "wilson95": [round(low, 4), round(high, 4)]}

    return {
        "cases": sum(counts.values()),
        "by_stage": counts,
        "measured": measured,
        "strict_recall": rate(fired, measured),
        "reachable_by_markers": rate(reached, measured),
        "fires_given_reachable": rate(fired, reached),
        "funarts_strict_recall": {**FUNARTS_STRICT_RECALL, "rate": round(FUNARTS_STRICT_RECALL["hits"] / FUNARTS_STRICT_RECALL["controls"], 4)},
    }


# --------------------------------------------------------------------------- measurement 3: the background yield and the families

#: How a candidate gene is assigned to a family for the distribution: the first entry whose pattern (case-insensitive, searched in the text) matches. The text is the OrthoDB description of the
#: candidate's BUSCO marker AND the assembly's own product label for the gene, joined; both are descriptions and neither is evidence of function (T692: the marker's description names the group, not
#: each member). The four families the review names come first; ``other`` holds the rest and is itemised by the marker description in the record, so no hidden classification decides the result.
FAMILY_PATTERNS: tuple[tuple[str, str], ...] = (
    ("CYP51", r"sterol 14|14-?alpha.?demethylase|lanosterol 14|\bCYP ?51\b|\bERG ?11\b"),
    ("SDH", r"succinate dehydrogenase|succinate[- ]ubiquinone|complex II\b|\bSDH[A-D]?\b"),
    ("HMGCR", r"hydroxy-?3-?methylglutaryl|\bHMG[- ]?CoA reductase|\bHMGR\b|\bHMG1\b|\bHMG2\b"),
    ("transporter", r"transporter|permease|\bABC\b|\bMFS\b|major facilitator|efflux|exporter|\bPDR\b|\bCDR\b|symporter|antiporter|\bchannel\b"),
    ("cytochrome P450 (other)", r"cytochrome p-?450|\bp450\b"),
    ("tubulin", r"tubulin"),
    ("ribosomal protein", r"ribosomal protein|\bL\d+\b ribosomal"),
    ("proteasome", r"proteasome"),
    ("tRNA synthetase", r"tRNA ligase|tRNA synthetase|aminoacyl"),
)
OTHER_FAMILY = "other"
#: The families the review names (``resistance_review.md`` §10.3 item 3): if they dominate the criterion is reporting paralogy, not chemistry.
REVIEW_FAMILIES: tuple[str, ...] = ("CYP51", "SDH", "HMGCR", "transporter")
#: "Dominate" is read as a majority: the four review families together are more than this share of the pooled candidates. Named, recorded and applied by :func:`dominance`; if the PI reads
#: "dominate" differently the record keeps every count, and this is the one constant to change.
DOMINANCE_SHARE = 0.5


def family_of(*texts: str | None) -> str:
    """The family of a candidate gene from the texts that describe it (:data:`FAMILY_PATTERNS`), or :data:`OTHER_FAMILY`."""
    joined = " | ".join(t for t in texts if t)
    for family, pattern in FAMILY_PATTERNS:
        if re.search(pattern, joined, flags=re.IGNORECASE):
            return family
    return OTHER_FAMILY


def distribution(families: Iterable[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for family in families:
        counts[family] = counts.get(family, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def dominance(counts: Mapping[str, int]) -> dict[str, Any]:
    """Whether the review's families dominate the pooled candidates (:data:`DOMINANCE_SHARE`): the rule that decides whether the criterion needs family-level suppression (the card's item 3).
    ``suppression_needed`` is the conclusion; the shares of every family are kept so a reader can apply another reading of "dominate"."""
    total = sum(counts.values())
    review = sum(n for family, n in counts.items() if family in REVIEW_FAMILIES)
    share = 0.0 if total == 0 else review / total
    return {
        "candidates": total,
        "review_families": list(REVIEW_FAMILIES),
        "review_families_count": review,
        "review_families_share": round(share, 4),
        "review_families_by_family": {family: counts.get(family, 0) for family in REVIEW_FAMILIES},
        "dominance_share": DOMINANCE_SHARE,
        "review_families_dominate": total > 0 and share > DOMINANCE_SHARE,
        "shares": {family: round(n / total, 4) for family, n in counts.items()} if total else {},
        "suppression_needed": total > 0 and share > DOMINANCE_SHARE,
    }


# --------------------------------------------------------------------------- measurement 4: the boundary


#: The distances (bp) from the nearer boundary of the BGC at which measurement 4 reports the share of candidates and the count without them. ``0`` is a gene that touches or overruns the edge.
BOUNDARY_GRID_BP: tuple[int, ...] = (0, 1_000, 5_000, 10_000, 20_000)


def boundary_sensitivity(distances: Sequence[int | None], grid: Sequence[int] = BOUNDARY_GRID_BP) -> dict[str, Any]:
    """The share of candidates within ``d`` bp of the BGC's nearer boundary and the candidates left when they are excluded, for each ``d`` of the grid (a distance of ``None`` is not recorded and is counted apart)."""
    known = [int(d) for d in distances if d is not None]
    total = len(known)
    rows = []
    for edge in grid:
        near = sum(1 for d in known if d <= edge)
        low, high = wilson_interval(near, total)
        rows.append({"within_bp": edge, "near": near, "share": None if total == 0 else round(near / total, 4), "wilson95": [round(low, 4), round(high, 4)], "remaining_if_excluded": total - near})
    return {"candidates": len(distances), "with_distance": total, "without_distance": len(distances) - total, "grid": rows}


# --------------------------------------------------------------------------- the records


def record_bytes(measurement: str) -> bytes | None:
    """The package's record of ``measurement`` as written, or ``None`` when it has not been run."""
    node = resources.files("funsuite_bgc_np").joinpath("resources")
    for part in (*RECORD_DIR, RECORD_FILES[measurement]):
        node = node.joinpath(part)
    return node.read_bytes() if node.is_file() else None


def parse_record(raw: bytes | str, measurement: str) -> dict[str, Any]:
    """A record as written. Raises :class:`CalibrationError` when its layout is wrong."""
    data = raw if isinstance(raw, bytes) else raw.encode("utf-8")
    try:
        record = json.loads(data.decode("utf-8"))
    except ValueError as exc:
        raise CalibrationError(f"the record of measurement {measurement} is not JSON: {exc}") from exc
    if not isinstance(record, dict) or record.get("format") != RECORD_FORMAT:
        raise CalibrationError(f"the record of measurement {measurement} is not format {RECORD_FORMAT}")
    if record.get("method") != METHOD or str(record.get("measurement")) != measurement:
        raise CalibrationError(f"the record of measurement {measurement} says method {record.get('method')!r}, measurement {record.get('measurement')!r}")
    for key in ("measured_on", "script", "criterion", "source", "panel_sha256"):
        if not record.get(key):
            raise CalibrationError(f"the record of measurement {measurement} has no {key}")
    return record


def load_record(measurement: str) -> dict[str, Any] | None:
    data = record_bytes(measurement)
    return None if data is None else parse_record(data, measurement)


def record_sha256(measurement: str) -> str | None:
    data = record_bytes(measurement)
    return None if data is None else hashlib.sha256(data).hexdigest()


def panel_bytes() -> bytes:
    node = resources.files("funsuite_bgc_np").joinpath("resources")
    for part in (*RECORD_DIR, PANEL_FILE):
        node = node.joinpath(part)
    return node.read_bytes()


def panel_sha256() -> str:
    return hashlib.sha256(panel_bytes()).hexdigest()


def panel_review() -> dict[str, Any]:
    """The review of the panel (``calibration_panel_review.yaml``): its status, the sha256 of the panel it reviewed and what the reading found."""
    node = resources.files("funsuite_bgc_np").joinpath("resources")
    for part in (*RECORD_DIR, PANEL_REVIEW_FILE):
        node = node.joinpath(part)
    data = yaml.safe_load(node.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("resource") != "resistance_calibration_panel_review":
        raise CalibrationError(f"{PANEL_REVIEW_FILE} is not the review of the calibration panel")
    return data


def recorded_measurements() -> dict[str, dict[str, Any]]:
    """The measurements that have a valid record in the package, with the entry ``policies.P6.release_gate.recorded`` carries for each (date, source, sha256)."""
    found = {}
    for measurement in MEASUREMENTS:
        data = record_bytes(measurement)
        if data is None:
            continue
        record = parse_record(data, measurement)
        found[measurement] = {
            "date": record["measured_on"],
            "source": f"resources/resistance/{RECORD_FILES[measurement]}",
            "record_sha256": hashlib.sha256(data).hexdigest(),
        }
    return found


# --------------------------------------------------------------------------- the release gate


def error_statement(record: Mapping[str, Any]) -> str:
    """The sentence the project would state in print about measurement 1, written from the record's own numbers (never typed): the gate asks that it be approved, word for word.
    It says what MIBiG can and cannot tell: the whole criterion on the curated clusters of the panel genomes (``headline``) and the marker-match half over every Ascomycota entry
    (``a_marker_match_half``)."""
    headline, half = record["headline"], record["a_marker_match_half"]
    floor, curated = headline["error_rate_floor"], headline["error_rate_among_curated"]
    pct = lambda r: "n/a" if r["rate"] is None else f"{100 * r['rate']:.1f} %"  # noqa: E731
    interval = lambda r: f"{100 * r['wilson95'][0]:.1f}-{100 * r['wilson95'][1]:.1f} %"  # noqa: E731
    whole = (
        f"Of {floor['n']} genes the two-allele criterion flagged in curated fungal BGCs, {floor['k']} ({pct(floor)}; 95 % interval {interval(floor)}) are curated by MIBiG as scaffold biosynthesis, "
        f"tailoring or precursor biosynthesis genes, which is an error by construction, and {headline['uncurated']} have no curated function, so MIBiG cannot say whether they are errors and the rate is a floor."
    )
    among = f" Among the {curated['n']} flagged genes MIBiG curates a function for, {curated['k']} are such genes." if curated["n"] else " None of the flagged genes carries a curated function."
    marker = (
        f" Of the {half['flagged']} genes of {half['entries']} Ascomycota MIBiG entries that match a conserved single-copy marker, {half['curated']} carry a curated function and "
        f"{half['errors']} of those are biosynthesis genes."
    )
    return whole + among + marker


def error_statement_sha256(record: Mapping[str, Any]) -> str:
    return hashlib.sha256(error_statement(record).encode("utf-8")).hexdigest()


def gate_state(gate: Mapping[str, Any]) -> dict[str, Any]:
    """The state of the release gate from ``policies.P6.release_gate`` alone (what reconciliation writes into the report and the web reads): ``open`` only when every measurement of
    ``surface_requires`` is listed as recorded AND the error rate has been approved; otherwise ``closed`` with ``missing`` (the measurements) and ``awaiting`` (what else)."""
    measurements = gate.get("recorded") or {}
    requires = [str(m) for m in gate.get("surface_requires") or ()]
    missing = [m for m in requires if m not in measurements]
    approval = (gate.get("error_rate") or {}).get("approved")
    awaiting = []
    if approval is None:
        awaiting.append("approval of the error rate of measurement 1")
    state = "open" if not missing and not awaiting else "closed"
    return {
        "state": state,
        "surfaced_as_prioritisation": state == "open",
        "requires": requires,
        "recorded": sorted(str(m) for m in measurements),
        "missing_measurements": missing,
        "awaiting": awaiting,
        "error_rate_approved": approval is not None,
        "no_role_effect": "a resistance call never contributes to role reconciliation, open or closed (policy P6)",
    }


def gate_problems(
    gate: Mapping[str, Any],
    *,
    records: Mapping[str, Mapping[str, Any]] | None = None,
    error_rate_record: Mapping[str, Any] | None = None,
) -> list[str]:
    """What breaks the release gate (empty: nothing). ``records`` are the entries of :func:`recorded_measurements` (the package's, by default).

    * a measurement listed as recorded has a valid record in the package whose date, source and sha256 are the ones the entry names;
    * ``surface_requires`` names measurements this module defines, and the error rate is approved only if measurement 1 is recorded;
    * an approval names the sha256 of the statement it approved (:func:`error_statement_sha256`) and the sha256 of the record, and both equal the package's NOW: a re-measured rate is not approved by an
      old approval, and the gate is open only if the approval is current;
    * a decline (``error_rate.declined``, the user's answer of 2026-11-05, board decision 82) names who, when, why and the sha256 of the record it declined, is never set beside an approval, and goes stale
      with a new measurement exactly as an approval does. A declined rate leaves the gate closed (``approved`` stays ``null``): the decline is a record, not a state.
    """
    found = recorded_measurements() if records is None else dict(records)
    problems: list[str] = []
    listed = gate.get("recorded") or {}
    for measurement, entry in listed.items():
        record = found.get(str(measurement))
        if record is None:
            problems.append(f"measurement {measurement} is listed as recorded and has no valid record in resources/resistance/")
            continue
        for key in ("date", "source", "record_sha256"):
            if entry.get(key) != record[key]:
                problems.append(f"measurement {measurement}: the policies say {key} {entry.get(key)!r}, the record's is {record[key]!r}")
    for measurement in gate.get("surface_requires") or ():
        if str(measurement) not in MEASUREMENTS:
            problems.append(f"surface_requires names measurement {measurement}, which the release gate does not define")
    approval = (gate.get("error_rate") or {}).get("approved")
    if approval is not None:
        if ERROR_RATE_MEASUREMENT not in listed:
            problems.append("the error rate is approved while measurement 1 is not recorded")
        else:
            for key in ("by", "date", "record_sha256", "statement_sha256"):
                if not approval.get(key):
                    problems.append(f"error_rate.approved has no {key}")
            record = found.get(ERROR_RATE_MEASUREMENT)
            if record is not None and approval.get("record_sha256") != record["record_sha256"]:
                problems.append("error_rate.approved names a record that is not the current record of measurement 1: a new measurement needs a new approval")
            if error_rate_record is not None and approval.get("statement_sha256") != error_statement_sha256(error_rate_record):
                problems.append("error_rate.approved names a statement that is not the one measurement 1's record gives now")
    declined = (gate.get("error_rate") or {}).get("declined")
    if declined is not None:
        for key in ("by", "date", "record_sha256", "reason"):
            if not declined.get(key):
                problems.append(f"error_rate.declined has no {key}")
        if approval is not None:
            problems.append("the error rate is both approved and declined")
        record = found.get(ERROR_RATE_MEASUREMENT)
        if record is not None and declined.get("record_sha256") != record["record_sha256"]:
            problems.append("error_rate.declined names a record that is not the current record of measurement 1: a new measurement needs a new answer")
    state = gate_state(gate)
    for measurement in state["missing_measurements"]:
        if state["state"] == "open":
            problems.append(f"the gate is open while measurement {measurement} is not recorded")
    return problems


__all__ = [
    "BIOSYNTHETIC_CATEGORIES",
    "CalibrationError",
    "METHOD",
    "MEASUREMENTS",
    "RECORD_FILES",
    "decoy_counts",
    "dominance",
    "family_of",
    "gate_problems",
    "gate_state",
    "recall_summary",
    "stage_of",
]
