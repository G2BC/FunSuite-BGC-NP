"""The GPI-anchor proxy and its calibration (T481, annotation pack of 2026-10-28, comparison row C06; spec
``docs/bgc_annotate.md`` §14.10).

No GPI predictor is available to FunSuite (NetGPI is a web service only), so the classical-secretion rule of
reconciliation (:mod:`.reconcile`, ``secretion_class``) rests on a **proxy**: the protein has a SignalP 6 Sec/SPI signal
peptide **and** DeepLoc 2.1 called the membrane type "Lipid anchor" for it (``funsuite-heuristic:gpi-proxy-deeploc-lipid-anchor``).
In the *R. edulis* comparison that call matched NetGPI with sensitivity 0.90 and PPV 0.93, but under DeepLoc's Accurate
model; FunSuite runs the Fast model only (board decision 58, U6), so the proxy is **measured under Fast before it is used**:

* ``tests/benchmark/gpi_proxy_calibration.py`` (a maintainer script, never run by a pipeline) builds a reference set from the
  pinned Swiss-Prot Fungi file the ``refhits`` setup downloads, runs DeepLoc 2.1 Fast on it through FunSuite's own driver and
  writes the measurement to ``resources/localization/gpi_proxy_calibration.json``.
* reconciliation reads that record (:func:`load_calibration`), and the proxy decides a gene's secretion class only while it is
  *usable* (:func:`proxy_usability`): the record exists, was made with the DeepLoc model and release that wrote the gene's rows,
  and its PPV is at least ``TOOL_DEFAULTS["bgc_annotate"]["gpi_proxy_min_ppv"]``. Otherwise the proxy is **recorded on the gene
  and not used**, and a protein that would be classical says ``gpi_not_assessed``. A proxy that was not measured is never used.

This module is the statistics and the record; it imports nothing heavy so that the maintainer script and reconciliation share it.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from typing import Any

from ..consolidation.models import heuristic_method

#: ``method`` of the proxy's reading and of the calibration record: a FunSuite rule over two upstream tools' answers.
GPI_PROXY_METHOD = heuristic_method("gpi-proxy-deeploc-lipid-anchor")
#: DeepLoc 2.1's membrane type that stands for a lipid-anchored protein (``deeploc2.MEMBRANE_TYPES``).
LIPID_ANCHOR = "Lipid anchor"
#: The record's place under the package resources, and the version of its layout.
CALIBRATION_FILE = ("localization", "gpi_proxy_calibration.json")
CALIBRATION_FORMAT = "1"
#: z of a two-sided 95 % interval.
Z95 = 1.959963984540054


def wilson_interval(successes: int, n: int, z: float = Z95) -> dict[str, float | int | None]:
    """The Wilson score interval of a proportion (``estimate``, ``low``, ``high``, ``successes``, ``n``); every value but the
    counts is ``None`` for ``n == 0``. Wilson's interval stays inside [0, 1] and is defined at 0 and ``n`` successes."""
    if n < 0 or successes < 0 or successes > n:
        raise ValueError(f"{successes} successes of {n} is not a proportion")
    if n == 0:
        return {"estimate": None, "low": None, "high": None, "successes": successes, "n": n}
    p = successes / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return {
        "estimate": round(p, 6),
        "low": round(max(0.0, centre - half), 6),
        "high": round(min(1.0, centre + half), 6),
        "successes": successes,
        "n": n,
    }


def confusion_statistics(tp: int, fn: int, fp: int, tn: int, *, negative_weight: float = 1.0) -> dict[str, Any]:
    """Sensitivity, specificity and PPV of a proxy from its confusion counts, each with its Wilson interval.

    ``negative_weight`` is the number of negatives of the pool each sampled negative stands for (pool / sampled): the PPV
    at the pool's own prevalence is ``tp / (tp + fp * negative_weight)``, the weighted counts giving its interval (counts
    rounded to integers for the interval only). With the default weight 1 the PPV is the one of the set as it is."""
    if min(tp, fn, fp, tn) < 0 or negative_weight <= 0:
        raise ValueError("counts and the weight are not negative")
    weighted_fp = fp * negative_weight
    ppv_n = tp + weighted_fp
    ppv_interval = wilson_interval(tp, int(round(ppv_n))) if ppv_n else wilson_interval(0, 0)
    ppv: dict[str, Any] = {**ppv_interval}
    if ppv_n:
        ppv["estimate"] = round(tp / ppv_n, 6)
    return {
        "sensitivity": wilson_interval(tp, tp + fn),
        "specificity": wilson_interval(tn, tn + fp),
        "ppv": ppv,
        "ppv_unweighted": wilson_interval(tp, tp + fp),
        "negative_weight": negative_weight,
    }


def ppv_at_prevalence(sensitivity: float, specificity: float, prevalence: float) -> float | None:
    """The PPV a proxy of this sensitivity and specificity has where a share ``prevalence`` of the proteins is GPI-anchored."""
    denominator = sensitivity * prevalence + (1 - specificity) * (1 - prevalence)
    return None if denominator <= 0 else sensitivity * prevalence / denominator


@dataclass(frozen=True)
class GpiCalibration:
    """The measurement of the proxy under one DeepLoc model and release: the counts and statistics of the set the gate
    reads (``gate_set``), and the record's sha256 (reconciliation's version holds it)."""

    deeploc_model: str
    deeploc_version: str
    gate_set: str
    ppv: float | None
    sensitivity: float | None
    positives: int
    negatives: int
    sha256: str
    record: Mapping[str, Any]


class CalibrationError(ValueError):
    """The calibration record breaks its layout (a maintainer script wrote it wrongly, or it was edited by hand)."""


def parse_calibration(raw: bytes | str) -> GpiCalibration:
    """The calibration record as reconciliation reads it. Raises :class:`CalibrationError` when the layout is wrong."""
    data = raw if isinstance(raw, bytes) else raw.encode("utf-8")
    try:
        record = json.loads(data.decode("utf-8"))
    except ValueError as exc:
        raise CalibrationError(f"the GPI proxy calibration is not JSON: {exc}") from exc
    if not isinstance(record, dict) or record.get("format") != CALIBRATION_FORMAT:
        raise CalibrationError(f"the GPI proxy calibration is not format {CALIBRATION_FORMAT}")
    if record.get("method") != GPI_PROXY_METHOD:
        raise CalibrationError(f"the GPI proxy calibration's method is {record.get('method')!r}, not {GPI_PROXY_METHOD}")
    deeploc = record.get("deeploc")
    if not isinstance(deeploc, dict) or not deeploc.get("model") or not deeploc.get("version"):
        raise CalibrationError("the GPI proxy calibration names no DeepLoc model and version")
    gate_set = record.get("gate_set")
    sets = record.get("sets")
    if not isinstance(sets, dict) or gate_set not in sets or not isinstance(sets[gate_set], dict):
        raise CalibrationError("the GPI proxy calibration's gate_set is not one of its sets")
    chosen = sets[gate_set]
    for key in ("ppv", "sensitivity"):
        entry = chosen.get(key)
        if not isinstance(entry, dict) or "estimate" not in entry:
            raise CalibrationError(f"the GPI proxy calibration's set {gate_set!r} has no {key} estimate")
    return GpiCalibration(
        deeploc_model=str(deeploc["model"]),
        deeploc_version=str(deeploc["version"]),
        gate_set=str(gate_set),
        ppv=chosen["ppv"]["estimate"],
        sensitivity=chosen["sensitivity"]["estimate"],
        positives=int(chosen.get("positives") or 0),
        negatives=int(chosen.get("negatives") or 0),
        sha256=hashlib.sha256(data).hexdigest(),
        record=record,
    )


def calibration_bytes() -> bytes | None:
    """The package's calibration record as written, or ``None`` when there is none (the proxy was never measured)."""
    node = resources.files("funsuite_bgc_np").joinpath("resources")
    for part in CALIBRATION_FILE:
        node = node.joinpath(part)
    return node.read_bytes() if node.is_file() else None


def load_calibration() -> GpiCalibration | None:
    """The package's calibration record, parsed, or ``None`` when there is none."""
    data = calibration_bytes()
    return None if data is None else parse_calibration(data)


def proxy_usability(
    calibration: GpiCalibration | None, min_ppv: float, deeploc_model: str | None, deeploc_version: str | None
) -> tuple[bool, str]:
    """Whether the proxy may decide a secretion class for rows written by DeepLoc ``deeploc_model`` ``deeploc_version``, and the
    sentence that says why (or why not). Used only when the record exists, was measured under that model and release and
    its PPV reaches ``min_ppv``; every other case is a reason, never a fallback."""
    if calibration is None:
        return False, "the proxy was never measured against a reference set (no calibration record)"
    if calibration.ppv is None:
        return False, "the calibration measured no PPV (no protein was called a lipid anchor)"
    if deeploc_model is None or deeploc_version is None:
        return False, "no DeepLoc row says which model and release made the proxy's lipid-anchor call"
    if (calibration.deeploc_model, calibration.deeploc_version) != (deeploc_model, deeploc_version):
        return False, (
            f"the proxy was measured under DeepLoc {calibration.deeploc_version} {calibration.deeploc_model}, "
            f"the rows come from DeepLoc {deeploc_version} {deeploc_model}"
        )
    if calibration.ppv < min_ppv:
        return False, f"the measured PPV {calibration.ppv:.2f} is under the minimum {min_ppv:.2f} (gpi_proxy_min_ppv)"
    return True, f"the measured PPV {calibration.ppv:.2f} reaches the minimum {min_ppv:.2f} (gpi_proxy_min_ppv)"


# --------------------------------------------------------------------------------------------------------------------
# The proxy read from the rows of ``localization`` (T681, decision 79)
#
# Reconciliation reads the proxy from a gene's evidence rows to decide its secretion class (``reconcile._secretion``). The ``virulence_families`` annotator
# (T680) reads the same two rows of ``localization`` to write the animal track's ``gpi_anchored_cell_wall`` row, so the reading is stated here once more for the
# row dicts an annotator is handed (``Annotator.reads_rows``), and a test keeps the two readings equal on the same rows.


@dataclass(frozen=True)
class ProxyRows:
    """The proxy as one protein's rows say it: ``positive`` (a SignalP signal peptide and a DeepLoc Lipid anchor call), the signal-peptide and lipid-anchor rows,
    whether the proxy may be used for rows written by the DeepLoc model and release of the protein's DeepLoc rows (``usable``) and the sentence that says why."""

    positive: bool
    signal_peptides: tuple[Mapping[str, Any], ...]
    lipid_anchors: tuple[Mapping[str, Any], ...]
    usable: bool
    why: str


@lru_cache(maxsize=1)
def secretion_policy() -> Mapping[str, Any]:
    """The ``secretion`` and ``localization`` sections of ``resources/annotation_policies.yaml`` (the file reconciliation applies), read with the standard
    library's YAML loader: the feature ids and tool names of the proxy's two rows."""
    import yaml

    text = resources.files("funsuite_bgc_np").joinpath("resources").joinpath("annotation_policies.yaml").read_text(encoding="utf-8")
    document = yaml.safe_load(text)
    return {"secretion": document["secretion"], "localization": document["localization"]}


def read_proxy(rows: Sequence[Mapping[str, Any]], calibration: GpiCalibration | None, min_ppv: float) -> ProxyRows:
    """The GPI proxy of one protein from its ``localization`` rows (row dicts: ``tool``, ``tool_version``, ``feature_type``, ``feature_id``,
    ``qualifiers``), by the same rule as reconciliation's: positive when the protein has a SignalP Sec/SPI signal peptide and DeepLoc called its membrane type
    "Lipid anchor"; usable by :func:`proxy_usability` for the model and release of the protein's first DeepLoc row (no DeepLoc row: not usable). A protein with
    no signal peptide or no DeepLoc row is not positive, whatever else its rows say."""
    policy, loc_rule = secretion_policy()["secretion"], secretion_policy()["localization"]
    sp_cfg, deeploc = policy["signal_peptide"], policy["deeploc"]
    signal_peptides = tuple(
        row
        for row in rows
        if row.get("feature_type") == sp_cfg["feature_type"] and row.get("tool") == sp_cfg["tool"] and row.get("feature_id") in set(sp_cfg["feature_ids"])
    )
    deeploc_rows = [row for row in rows if row.get("tool") == deeploc["tool"] and row.get("feature_type") == loc_rule["feature_type"]]
    if not deeploc_rows:
        return ProxyRows(False, signal_peptides, (), False, "DeepLoc made no row for this protein")
    lipid_id = f"{deeploc['tool']}:{deeploc['membrane_call']}:{'_'.join(deeploc['membrane_type'].split())}"
    lipid = tuple(
        row
        for row in deeploc_rows
        if row.get("feature_id") == lipid_id and (row.get("qualifiers") or {}).get(loc_rule["call_qualifier"]) == deeploc["membrane_call"]
    )
    first = deeploc_rows[0]
    usable, why = proxy_usability(calibration, min_ppv, (first.get("qualifiers") or {}).get("model"), first.get("tool_version"))
    return ProxyRows(bool(signal_peptides and lipid), signal_peptides, lipid, usable, why)
