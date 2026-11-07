"""Bioactivity & Properties.

What this step computes
-----------------------
* ``molecular_weight`` for every BGC that carries a predicted SMILES (RAIChU, Chemical Structure).
  The SMILES is parsed with PIKAChU (``pikachu.general.read_smiles``, explicit
  hydrogens) and the average molecular mass is the sum of PIKAChU's
  ``element_to_amu`` table over the parsed atoms. PIKAChU 1.x has no dedicated
  mass function, so this summation is the only PIKAChU-derived descriptor and it is
  labelled ``upstream:pikachu-chem@<version>``. It is an average mass, not a
  monoisotopic ("exact") mass.
* ``logp``, ``tpsa``, ``hbd``, ``hba``, ``qed`` and ``lipinski_violations`` from ADMET-AI
  (Swanson et al. 2024, Bioinformatics, doi:10.1093/bioinformatics/btae416; T40). The unique
  predicted SMILES of the sample are written to a CSV and the upstream ``admet_predict``
  command (admet_ai 2.0.1, ``workflow/envs/admet_ai.yaml``; see ``admet_ai.py`` for the
  verified contract) is run once; its RDKit physicochemical block fills those fields
  (``lipinski_violations`` is ``4 - Lipinski``, ADMET-AI counting the rule-of-five
  conditions *satisfied*) with provenance ``upstream:admet-ai@<version>``. The rest of the
  upstream row (stereo centres, PAINS / BRENK / NIH alert counts, ADMET-AI's own molecular
  weight, the TDC ADMET endpoints and the DrugBank percentiles) is kept verbatim under
  ``metadata["admet_ai"]``. The raw ``admet_ai_input.csv`` / ``admet_ai_predictions.csv``
  stay in ``<bioactivity dir>/admet_ai/``.

  A missing ``admet_predict`` is a pre-flight failure (``required_tools_for_step("bioactivity_properties")``) and,
  inside the step, :class:`~funsuite_bgc_np.admet_ai.AdmetAiUnavailableError`; nothing is
  installed at run time. ``--skip-admet-ai`` (``bioactivity_properties.admet_ai.enabled: false``) is the only
  way to run without it, and then those six fields stay ``null`` / ``not_computed`` and each record that would have
  reached it (a whole structure) says so in ``metadata.admet_ai_error`` (``skipped (--skip-admet-ai / ...)``, T429, in
  the way of ``classyfire_error``: a view then names the reason for that BGC). A SMILES
  ADMET-AI cannot parse also stays ``null`` with the reason in ``metadata.admet_ai_error``.
* ``deeppk``: the Deep-PK web service's own answer (Myung et al. 2024, NAR,
  doi:10.1093/nar/gkae254; T91; see ``deeppk.py``) for the same unique SMILES, submitted as one
  job to the University of Queensland server: per endpoint its category, name, task,
  prediction, probability and interpretation, with provenance
  ``upstream:deep-pk@<retrieval date>``. It sits beside the ADMET-AI fields and never fills or
  overrides one, even where the two cover the same property (e.g. BBB, hERG, solubility). A
  molecule the service refuses or cannot process keeps ``deeppk: null`` with the reason in
  ``metadata.deeppk_error``. So does every molecule left without an answer when the service cannot be
  reached, keeps failing, outlives its job deadline or answers in a shape the adapter does not know
  (:class:`~funsuite_bgc_np.deeppk.DeepPKError`; T433, decision 53): the failure is recorded, never
  fatal, the step still writes its report with the PIKAChU and ADMET-AI values (as Chemical
  Classification does when ClassyFire cannot answer), and ``metadata.deeppk.error`` holds the error's
  message once for the run. The same on the CLI, in Snakemake and in a web job: they share this code.

  **Deep-PK is opt-in (decision 15, T95).** The SMILES leave the machine, so nothing is sent
  unless the run asks for it: ``funsuite bioactivity-properties --deeppk``, ``deeppk.enabled: true`` in
  ``config/config.yaml`` or the web launcher's Deep-PK box. Without it every ``deeppk`` block is
  ``null``, ``metadata.deeppk`` is ``{"enabled": false, "reason": "not requested ..."}`` and each
  record's ``metadata.deeppk_requested`` is ``false``: a report that says "not requested", never
  one that looks like missing data.

Partial structures (T113, decision 19)
---------------------------------------
A SMILES with a wildcard atom (Chemical Structure flags it ``structure_completeness.status == "partial"``: an
unassigned module that RAIChU drew as ``[*]``) is a fragment, not a compound, so a molecular
weight, a QED or a toxicity endpoint of it is not a property of any compound. The record keeps
the SMILES and the flag but nothing is computed or sent for it: ``molecular_weight``, the
ADMET-AI fields and ``deeppk`` stay ``null`` and ``metadata.withheld.molecular_weight`` /
``.admet_ai`` / ``.deeppk`` hold the reason (``incomplete structure: ...``; ``admet_ai`` only when
the run did not skip it, ``deeppk`` only when it was requested). The partial SMILES is left out of
the ADMET-AI CSV and of the Deep-PK job, so no value and no request exists for it; the report
counts them in ``structures_partial`` / ``molecular_weights_withheld`` / ``admet_ai_withheld`` /
``deeppk_withheld``. The flag is the one the input record carries (a Chemical Classification record copies Chemical Structure's);
a record without it (a report older than T113) or with ``complete`` is checked against its SMILES
with RDKit here (:func:`~funsuite_bgc_np.structure_completeness.completeness_from_record`), so a
wildcard SMILES is never scored retroactively.

The Chemical Structure route (T230, decisions D1 and D14)
---------------------------------------------
Each record also carries the Chemical Structure record's ``structure_scope`` (T454, board decision 56 Q9.2), copied the same way (:attr:`~funsuite_bgc_np.tool_scope.RouteCarry.scope`) and written into the TSV as its last two columns
(``wildcard_status``, ``structure_scope``): ``core_scaffold`` says the molecular weight, logP, TPSA, QED and every ADMET-AI and Deep-PK value are of the predicted core scaffold, not of the final metabolite (no
tailoring is modelled); ``None`` / ``N/A`` for a record with no SMILES and for a report written before T454, never inferred.

Each record also carries ``structure_gene_scope`` (T470, board decision 84, option B): the Chemical Structure record's ``metadata.gene_scope``, copied the same way (:attr:`~funsuite_bgc_np.tool_scope.RouteCarry.gene_scope`), the
genes the SMILES was made from (the core extent or the envelope; the TSV's last column holds the word ``used``). This step reads no gene and has no scope option; ``None`` / ``N/A`` when the report records none, never inferred.

Each record carries the Chemical Structure record's ``structure_route``, ``structure_source`` and ``structure_route_reason`` (the reason
that decided the route, T240: the first of its ``route_reasons`` that explains the route), copied as the record Bioactivity & Properties reads has them (a Chemical Classification record carries them from Chemical Structure, a Chemical Structure
record and a BGC Mining report's ``structure_prediction`` are the source) and written into the TSV as its last two columns
(``structure_route``, ``structure_source``; ``N/A`` for a report written before the route existed, never an inferred route).
The route is carried, not judged (:mod:`~funsuite_bgc_np.tool_scope`). Since T233 only an ``A_ASSEMBLE`` locus holds a
SMILES, so on every other route the molecular weight, the ADMET-AI fields and ``deeppk`` stay ``null`` and
``metadata.withheld.molecular_weight`` / ``.admet_ai`` / ``.deeppk`` hold ``route <name>: no structure is predicted for
this route`` (``admet_ai`` only when the run did not skip it, ``deeppk`` only when it was requested, as for a partial
structure). The report counts them apart from the partial structures, in ``route_withheld``, and the routes in
``route_counts``. A record that holds a SMILES is scored by the SMILES rule alone
(:func:`~funsuite_bgc_np.tool_scope.reaches_compound_tools`): the route adds and removes nothing. Bioactivity & Properties has no BGC-level tool
today (its bioactivity scores and targets are ``null``), so there is no value the route lets through for a ``SKIP`` locus.

What this step does NOT compute (``null``, provenance ``not_computed``)
--------------------------------------------------------------------
* ``rotatable_bonds``: ADMET-AI has no such column and no other descriptor tool is wired.
* The five bioactivity propensity scores and ``predicted_targets``: no bioactivity
  predictor is wired. The former per-class constants were removed (T11), as were the
  hand-written logP / TPSA / QED approximations and the ``MonomerFallback`` /
  ``ClassFallback`` guesses that preceded ADMET-AI.

The record-level ``method`` names the tool that produced the drug-likeness profile:
``upstream:admet-ai@<version>`` when ADMET-AI predicted the SMILES, else PIKAChU's label
when only the molecular weight was computed, else ``not_computed``; ``metadata.provenance``
states the source of every field.

A missing ``pikachu-chem`` package is a loud failure (``PikachuUnavailableError``),
never a silent empty result; ``funsuite setup`` verifies it and the Bioactivity & Properties pre-flight
checks it before any work starts.

Input report (T136)
-------------------
Bioactivity & Properties reads ``chemical_classification/chemical_classification.json``, else ``chemical_structure/chemical_structure.json``,
else ``chemical_structure/fungi_bgc_consolidated_with_structures.json``, else
``consolidated/fungi_bgc_consolidated.json``. Only the SMILES, the class string and the structure flag
of each record matter to it, so a Chemical Structure report gives the same values as a Chemical Classification report; a BGC Mining report
usually holds no SMILES. A run that read an earlier step's report while the previous step's is missing
logs a WARNING naming the file, the missing report, the command that writes it and what stays null.
A sample with no report, a file that is not JSON and JSON of another shape raise
:class:`~funsuite_bgc_np.step_reports.ReportInputError` (``funsuite bioactivity-properties`` answers them with a
usage error, exit status 2).
"""

from __future__ import annotations

import csv
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any

from . import provenance
from .admet_ai import AdmetAiPrediction, AdmetAiRun, run_admet_predict
from .consolidation.models import (
    METHOD_NOT_COMPUTED,
    BioactivityProperties,
    RouteReason,
    BioactivityPropertiesReport,
    CuratedCompoundProfile,
    CuratedStructure,
    DeepPKProfile,
    StructureCompleteness,
    StructureGeneScope,
    upstream_method,
)
from .curated_bioactivity import compare as compare_with_curated
from .curated_bioactivity import observations as curated_observations
from .curated_bioactivity import predicted_benchmark
from .curated_join import EXTERNAL_SERVICE_WITHHELD, ensure_join
from .deeppk import DeepPKClient, DeepPKConfig, DeepPKResult
from .npclassifier import unique_smiles
from .pipeline_steps import BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE, step_title
from .reporting import TimeLimit, configure_step_logger
from .results_layout import locate, write_path
from .step_reports import (
    BGC_MINING_REPORT,
    BGC_MINING_WITH_STRUCTURES_REPORT,
    BIOACTIVITY_PROPERTIES_DIR,
    BIOACTIVITY_PROPERTIES_REPORT,
    CHEMICAL_STRUCTURE_REPORT,
    CHEMICAL_CLASSIFICATION_REPORT,
    first_report,
    require_five_step_layout,
    sample_dir_of_report,
    read_report,
    require_object_list,
)
from .structure_completeness import (
    CONSUMER_ADMET_AI,
    CONSUMER_DEEPPK,
    CONSUMER_MOLECULAR_WEIGHT,
    WITHHELD_KEY,
    completeness_from_record,
    is_partial,
)
from .step_status import bioactivity_status
from .tool_scope import (
    BIOACTIVITY_PROPERTIES_COMPOUND_TOOLS,
    carried_route,
    count_route_withheld,
    reaches_compound_tools,
    route_withheld_reason,
)

logger = logging.getLogger(f"funsuite.{BIOACTIVITY_PROPERTIES}")

PIKACHU_TOOL = "pikachu-chem"

try:
    from pikachu.chem.atom_properties import ATOM_PROPERTIES as _PIKACHU_ATOM_PROPERTIES
    from pikachu.general import read_smiles as _pikachu_read_smiles

    _PIKACHU_IMPORT_ERROR: ImportError | None = None
except ImportError as exc:  # pragma: no cover - exercised through monkeypatching in tests
    _PIKACHU_ATOM_PROPERTIES = None
    _pikachu_read_smiles = None
    _PIKACHU_IMPORT_ERROR = exc

# Physicochemical fields of ``BioactivityProperties`` beyond ``molecular_weight``.
PHYSCHEM_FIELDS: tuple[str, ...] = (
    "logp",
    "tpsa",
    "hbd",
    "hba",
    "rotatable_bonds",
    "qed",
    "lipinski_violations",
)

# The subset ADMET-AI fills (T40); see ``AdmetAiPrediction.bioactivity_fields``.
ADMET_AI_FIELDS: tuple[str, ...] = ("logp", "tpsa", "hbd", "hba", "qed", "lipinski_violations")

# Physicochemical fields no wired tool produces: ADMET-AI has no rotatable-bonds column.
NEVER_COMPUTED_PHYSCHEM_FIELDS: tuple[str, ...] = tuple(f for f in PHYSCHEM_FIELDS if f not in ADMET_AI_FIELDS)

# Bioactivity propensity fields of ``BioactivityProperties`` that Bioactivity & Properties never fills (T11).
BIOACTIVITY_SCORE_FIELDS: tuple[str, ...] = (
    "antibacterial_score",
    "antifungal_score",
    "cytotoxic_anticancer_score",
    "antiviral_score",
    "immunosuppressive_score",
)

#: The TSV of the curated compounds' properties, beside ``bioactivity_predictions.tsv`` (T604): one row per curated compound.
CURATED_COMPOUNDS_TSV = "curated_compound_properties.tsv"

#: Directory under the bioactivity output directory that keeps ADMET-AI's raw CSVs.
ADMET_AI_WORKDIR_NAME = "admet_ai"

#: ``metadata.admet_ai.reason`` of a run that skipped ADMET-AI, and (T429) the ``metadata.admet_ai_error`` of each record
#: that would have reached it.
ADMET_AI_SKIPPED_REASON = "skipped (--skip-admet-ai / bioactivity_properties.admet_ai.enabled: false)"

#: ``metadata.deeppk.reason`` of a report whose run did not ask for Deep-PK (T95).
DEEPPK_NOT_REQUESTED_REASON = (
    "not requested (opt-in: --deeppk / deeppk.enabled: true / the web launcher's Deep-PK box): "
    "no SMILES was sent"
)


#: Why the properties of the predicted scaffold of a curated BGC are not the BGC's own (T604): they are in ``predicted_benchmark`` alone.
SUPERSEDED_LOCAL_WITHHELD = (
    "curated structure of record ({basis}): the properties of the predicted scaffold are computed locally for the benchmark only (predicted_benchmark), never as the properties of the BGC (board decision 68)"
)


class PikachuUnavailableError(RuntimeError):
    """Raised when a SMILES must be parsed but ``pikachu-chem`` is not importable."""


def pikachu_version() -> str:
    """Installed ``pikachu-chem`` distribution version, or ``unknown`` when not installed."""
    try:
        return importlib_metadata.version(PIKACHU_TOOL)
    except importlib_metadata.PackageNotFoundError:
        return "unknown"


def pikachu_method_label() -> str:
    """Provenance label for values derived from PIKAChU: ``upstream:pikachu-chem@<version>``."""
    return upstream_method(PIKACHU_TOOL, pikachu_version())


def molecular_weight_from_smiles(smiles: str) -> tuple[float | None, str | None]:
    """Average molecular mass of ``smiles`` from PIKAChU, as ``(mass, error)``.

    ``mass`` is rounded to two decimals; ``error`` is a human-readable reason when the
    SMILES could not be parsed or contains an element PIKAChU has no mass for, in
    which case ``mass`` is ``None``. A missing ``pikachu-chem`` package raises
    :class:`PikachuUnavailableError` instead of returning an empty result.
    """
    if _PIKACHU_IMPORT_ERROR is not None or _pikachu_read_smiles is None or _PIKACHU_ATOM_PROPERTIES is None:
        raise PikachuUnavailableError(
            "Bioactivity & Properties needs the 'pikachu-chem' package to parse predicted SMILES "
            f"(import failed: {_PIKACHU_IMPORT_ERROR}). Run 'funsuite setup' during installation."
        )
    try:
        structure = _pikachu_read_smiles(smiles)
    except Exception as exc:  # noqa: BLE001 - PIKAChU raises assorted types (KeyError, its own errors)
        return None, f"PIKAChU could not parse the SMILES: {exc}"
    if structure is None or not structure.atoms:
        # PIKAChU is lenient: e.g. "1" parses to a structure without atoms, whose mass would be 0.0.
        return None, "PIKAChU returned no atoms for the SMILES"

    element_to_amu = _PIKACHU_ATOM_PROPERTIES.element_to_amu
    total = 0.0
    for atom in structure.atoms.values():
        mass = element_to_amu.get(atom.type)
        if mass is None:
            return None, f"element {atom.type!r} has no mass in PIKAChU's element_to_amu table"
        total += mass
    return round(total, 2), None


def setup_logger(log_file: Path | None = None) -> logging.Logger:
    """Configure the logger of Bioactivity & Properties: stderr and ``log_file``, each record once (T119).

    Deep-PK's logger is a child of it (``funsuite.bioactivity_properties.deeppk``), so the job id and the other
    Deep-PK records reach the same terminal and file.
    """
    return configure_step_logger(f"funsuite.{BIOACTIVITY_PROPERTIES}", step_title(BIOACTIVITY_PROPERTIES), log_file)


@dataclass(frozen=True)
class BioactivityPropertiesInput:
    """The report Bioactivity & Properties reads (:func:`read_bioactivity_properties_input`)."""

    #: The JSON file that was read.
    source_json: Path
    #: The sample directory the output goes into.
    sample_dir: Path
    #: One dict per BGC (:func:`_records_from_report`).
    records: list[dict[str, Any]]
    #: ``classifications``, ``predictions`` or ``bgcs``: the list that was read.
    kind: str


def read_bioactivity_properties_input(input_path: Path) -> BioactivityPropertiesInput:
    """Find and read the report of a sample directory or a JSON file (T136).

    A directory gives ``chemical_classification/chemical_classification.json``, else
    ``chemical_structure/chemical_structure.json``, else
    ``chemical_structure/fungi_bgc_consolidated_with_structures.json``, else
    ``consolidated/fungi_bgc_consolidated.json``. A missing report, an unreadable file and a
    document that is not a BGC Mining, Chemical Structure or Chemical Classification report raise
    :class:`~funsuite_bgc_np.step_reports.ReportInputError`, each naming the file or directory (and,
    for a missing report, the command that writes it). A tree written before the five-step renumbering (its
    classification or structure report under the old name only) raises
    :class:`~funsuite_bgc_np.step_reports.PreFiveStepTreeError` (T252). Nothing is written.
    """
    read_steps = (CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE)
    in_p = Path(input_path).expanduser().resolve()
    if in_p.is_dir():
        sample_dir = in_p
        require_five_step_layout(sample_dir, read_steps)
        source_json = first_report(
            sample_dir,
            (CHEMICAL_CLASSIFICATION_REPORT, CHEMICAL_STRUCTURE_REPORT, BGC_MINING_WITH_STRUCTURES_REPORT, BGC_MINING_REPORT),
            next_command=(
                f"Run `funsuite chemical-classification {sample_dir}` first (Chemical Classification writes the report Bioactivity & Properties reads; "
                f"it needs the Chemical Structure report that `funsuite chemical-structure {sample_dir}` writes)."
            ),
        )
    else:
        source_json = in_p
        sample_dir = sample_dir_of_report(in_p)
        # The tree the file sits in, whatever its directory is called: an old report named on the command line is
        # refused like an old tree, never read (T252).
        for tree in dict.fromkeys((sample_dir, in_p.parent.parent)):
            require_five_step_layout(tree, read_steps)
    raw_data = read_report(source_json)
    records = _records_from_report(raw_data, source_json)
    kind = next(k for k in ("classifications", "predictions", "bgcs") if isinstance(raw_data.get(k), list))
    return BioactivityPropertiesInput(source_json, sample_dir, records, kind)


def _records_from_report(raw_data: Any, source_json: Path) -> list[dict[str, Any]]:
    """One ``{bgc_id, consensus_class, monomers, smiles, structure_completeness, route}`` per BGC of a BGC Mining, Chemical Structure or Chemical Classification report.

    ``route`` is the :class:`~funsuite_bgc_np.tool_scope.RouteCarry` of the record read (T230): empty for a report
    written before the route existed.

    A document of another shape raises :class:`~funsuite_bgc_np.step_reports.ReportInputError`.
    """
    records: list[dict[str, Any]] = []
    kind = require_object_list(
        raw_data,
        ("classifications", "predictions", "bgcs"),
        source_json,
        reports="a Chemical Classification report with a `classifications` list, a Chemical Structure report with a `predictions` "
        "list or a BGC Mining report with a `bgcs` list",
    )
    # Case 0: Chemical Classification Report
    if kind == "classifications":
        for item in raw_data["classifications"]:
            meta = item.get("metadata", {}) if isinstance(item.get("metadata"), dict) else {}
            # Chemical Classification always writes metadata.consensus_class. The Chemical Classification `mibig_chemical_class`
            # is never a fallback here: it is a MIBiG biosynthetic class (`PKS`, `terpene`, ...),
            # not the BGC Mining consensus class this field records (T106).
            records.append(
                {
                    "bgc_id": item.get("bgc_id", "unknown"),
                    "consensus_class": (
                        item.get("consensus_class")
                        or meta.get("consensus_class")
                        or item.get("funsuite_rule_based_class")
                        or "Unknown"
                    ),
                    "monomers": meta.get("monomers", []),
                    "smiles": item.get("predicted_structure_smiles"),
                    "structure_completeness": item.get("structure_completeness"),
                    "route": carried_route(item),
                }
            )
    # Case 1: Chemical Structure Report
    elif kind == "predictions":
        for pred in raw_data["predictions"]:
            records.append(
                {
                    "bgc_id": pred.get("bgc_id", "unknown"),
                    "consensus_class": pred.get("consensus_class", "Unknown"),
                    "monomers": pred.get("predicted_monomer_sequence", []),
                    "smiles": pred.get("predicted_structure_smiles"),
                    "structure_completeness": pred.get("structure_completeness"),
                    "route": carried_route(pred),
                }
            )
    # Case 2: BGC Mining Consolidated Sample Report (optionally augmented with structures)
    else:
        for bgc in raw_data["bgcs"]:
            struct_pred = bgc.get("structure_prediction") or {}
            records.append(
                {
                    "bgc_id": bgc.get("consolidated_id") or bgc.get("bgc_id", "unknown"),
                    "consensus_class": bgc.get("consensus_class", "Unknown"),
                    "monomers": struct_pred.get("predicted_monomer_sequence", []),
                    "smiles": struct_pred.get("predicted_structure_smiles") or bgc.get("predicted_structure_smiles"),
                    "structure_completeness": struct_pred.get("structure_completeness"),
                    "route": carried_route(struct_pred),
                }
            )
    return records


class BioactivityPropertiesPredictor:
    """Bioactivity & Properties orchestrator: ADMET-AI profile, Deep-PK endpoints and PIKAChU molecular weight.

    ``skip_admet_ai=True`` (``funsuite bioactivity-properties --skip-admet-ai``) never calls
    ``admet_predict``; the ADMET-AI fields then stay ``None`` and are declared
    ``not_computed`` in ``metadata["provenance"]`` (see the module docstring).
    ``deeppk=True`` (``funsuite bioactivity-properties --deeppk``) sends the unique SMILES to the Deep-PK
    web service; it is off by default and nothing is sent without it (decision 15, T95).
    ``deeppk_client`` defaults to a client on the public service with the default settings and is
    used only when ``deeppk`` is true.
    """

    def __init__(
        self,
        logger_instance: logging.Logger | None = None,
        *,
        skip_admet_ai: bool = False,
        deeppk: bool = False,
        deeppk_client: DeepPKClient | None = None,
        timeout_min: float | None = None,
        cpus: int | None = None,
    ) -> None:
        """``timeout_min`` (``funsuite bioactivity-properties --timeout-min``; default
        ``TOOL_TIMEOUTS_MIN["bioactivity_properties"]``) bounds the ADMET-AI run of each sample (T88); Deep-PK is
        bounded by its own request and job timeouts. ``cpus`` (``funsuite bioactivity-properties --cpus``;
        ``None``: every available CPU, T100) is the job's allocation: ADMET-AI's torch/BLAS pools
        run with that many threads."""
        self.logger = logger_instance or logger
        self.skip_admet_ai = skip_admet_ai
        self.deeppk_requested = bool(deeppk)
        self.deeppk_client = deeppk_client
        self.timeout_min = timeout_min
        self.cpus = cpus

    def predict_for_bgc(
        self,
        bgc_id: str,
        consensus_class: str,
        monomers: list[str] | None = None,
        smiles: str | None = None,
        admet: AdmetAiPrediction | None = None,
        admet_error: str | None = None,
        deeppk: DeepPKResult | None = None,
        deeppk_error: str | None = None,
        structure_completeness: StructureCompleteness | dict[str, Any] | None = None,
        structure_route: str | None = None,
        structure_source: str | None = None,
        structure_route_reason: RouteReason | None = None,
        structure_scope: str | None = None,
        structure_gene_scope: StructureGeneScope | None = None,
        curated_superseded: str | None = None,
    ) -> BioactivityProperties:
        """Build the Bioactivity & Properties record for one BGC.

        ``molecular_weight`` is filled when ``smiles`` is given and PIKAChU parses it;
        ``logp``/``tpsa``/``hbd``/``hba``/``qed``/``lipinski_violations`` when ``admet`` (the
        ADMET-AI row for that SMILES) is given. ``admet_error`` is ADMET-AI's reason for not
        predicting the SMILES. ``deeppk`` (Deep-PK's answer for that SMILES) fills the
        ``deeppk`` block only; ``deeppk_error`` is the service's reason for not predicting it.
        ``consensus_class`` and ``monomers`` are recorded in ``metadata`` for traceability;
        they drive no value.

        ``structure_completeness`` is the flag of ``smiles`` as the input record carries it (T113);
        it is honoured when ``partial`` and otherwise checked against the SMILES itself
        (:func:`~funsuite_bgc_np.structure_completeness.completeness_from_record`). A partial
        structure gets no molecular weight, and an ADMET-AI row or a Deep-PK answer passed for it is
        a caller error (``ValueError``): the record states under ``metadata.withheld`` that nothing
        was computed or sent.

        ``structure_route``, ``structure_source`` and ``structure_route_reason`` (T230) are the Chemical Structure
        record's, written into the record as they are (``tool_scope.carried_route``). A record whose
        route is known and is not ``A_ASSEMBLE`` and that holds no SMILES records
        ``route <name>: no structure is predicted for this route`` under ``metadata.withheld`` for the
        consumers that would otherwise have run, as a partial structure does; no value changes.

        ``structure_scope`` (T454) is the Chemical Structure record's too: ``core_scaffold`` says every value of the record is of the predicted core scaffold, not of the final metabolite; it changes no value.

        ``structure_gene_scope`` (T470) is the Chemical Structure record's ``metadata.gene_scope``, carried through the Chemical Classification record like the route: the genes the SMILES was made from (the core extent or the envelope); this step reads no gene and has no scope option, and it changes no value.

        ``curated_superseded`` (T602, board decision 68 D-C1) is the basis (``curated`` or ``curated_analogue``) of a BGC whose structure of record is curated: its predicted scaffold is kept as a
        benchmark, profiled locally (PIKAChU, ADMET-AI) and never sent to Deep-PK, an external service: ``metadata.withheld.deeppk`` says so and a Deep-PK answer passed for it is a caller error.
        """
        monomers = list(monomers or [])
        completeness = completeness_from_record(structure_completeness, smiles)
        partial = is_partial(completeness)
        withheld: dict[str, str] = {}
        if partial:
            assert completeness is not None and completeness.reason is not None
            if admet is not None or deeppk is not None:
                raise ValueError(
                    f"{bgc_id}: a profile was passed for a partial structure ({completeness.reason})"
                )
            withheld[CONSUMER_MOLECULAR_WEIGHT] = completeness.reason
            if not self.skip_admet_ai:
                withheld[CONSUMER_ADMET_AI] = completeness.reason
            if self.deeppk_requested:
                withheld[CONSUMER_DEEPPK] = completeness.reason
            admet_error = deeppk_error = None
        route_reason = route_withheld_reason(structure_route, smiles)
        if route_reason:
            # No SMILES on a route that holds none: the same pattern, the route as the reason.
            withheld[CONSUMER_MOLECULAR_WEIGHT] = route_reason
            if not self.skip_admet_ai:
                withheld[CONSUMER_ADMET_AI] = route_reason
            if self.deeppk_requested:
                withheld[CONSUMER_DEEPPK] = route_reason

        if curated_superseded and reaches_compound_tools(smiles, completeness):
            if deeppk is not None:
                raise ValueError(f"{bgc_id}: a Deep-PK answer was passed for the predicted scaffold of a BGC whose structure of record is curated")
            if self.deeppk_requested:
                withheld[CONSUMER_DEEPPK] = EXTERNAL_SERVICE_WITHHELD.format(basis=curated_superseded)
                deeppk_error = None

        mw: float | None = None
        mw_error: str | None = None
        if smiles is not None and reaches_compound_tools(smiles, completeness):
            mw, mw_error = molecular_weight_from_smiles(smiles)
            if mw_error:
                self.logger.warning("%s: molecular weight not computed: %s", bgc_id, mw_error)
        if admet_error:
            self.logger.warning("%s: ADMET-AI profile not computed: %s", bgc_id, admet_error)
        if deeppk_error:
            self.logger.warning("%s: Deep-PK profile not computed: %s", bgc_id, deeppk_error)
        if self.skip_admet_ai and admet is None and not admet_error and reaches_compound_tools(smiles, completeness):
            # A run that skipped ADMET-AI says so on each record it would have profiled (T429); not a warning: it was asked for.
            admet_error = ADMET_AI_SKIPPED_REASON
        if deeppk is not None and deeppk.smiles != (smiles or "").strip():
            raise ValueError(f"{bgc_id}: Deep-PK answer is for {deeppk.smiles!r}, not for {smiles!r}")

        mw_method = pikachu_method_label() if mw is not None else METHOD_NOT_COMPUTED
        admet_values: dict[str, float | int] = admet.bioactivity_fields() if admet is not None else {}
        provenance: dict[str, str] = {"molecular_weight": mw_method}
        for field_name in PHYSCHEM_FIELDS:
            provenance[field_name] = admet.method if (admet is not None and field_name in admet_values) else METHOD_NOT_COMPUTED
        provenance["deeppk"] = deeppk.method if deeppk is not None else METHOD_NOT_COMPUTED
        # Whether this run asked for Deep-PK: the record alone tells "not requested" (nothing was
        # sent) from "requested, no answer for this SMILES" (T95).
        deeppk_requested = self.deeppk_requested or deeppk is not None
        provenance["bioactivity_scores"] = METHOD_NOT_COMPUTED
        provenance["predicted_targets"] = METHOD_NOT_COMPUTED
        method = admet.method if admet is not None else mw_method

        metadata: dict[str, Any] = {
            "source": "BioactivityPropertiesPredictor",
            "chemoinformatics_engine": f"{PIKACHU_TOOL}@{pikachu_version()}" if mw is not None else None,
            "admet_ai": (
                {
                    "method": admet.method,
                    "physchem": dict(admet.physchem),
                    "admet": dict(admet.admet),
                    "drugbank_percentiles": dict(admet.drugbank_percentiles),
                }
                if admet is not None
                else None
            ),
            "consensus_class": consensus_class,
            "monomer_count": len(monomers),
            "deeppk_requested": deeppk_requested,
            "provenance": provenance,
        }
        if withheld:
            metadata[WITHHELD_KEY] = withheld
        if mw_error:
            metadata["molecular_weight_error"] = mw_error
        if admet_error:
            metadata["admet_ai_error"] = admet_error
        if deeppk_error:
            metadata["deeppk_error"] = deeppk_error

        benchmark = None
        if curated_superseded and smiles and smiles.strip():
            # The prediction of a curated BGC is a benchmark (T604): its local values move out of the BGC's own fields, which are null, and the record says why.
            benchmark = predicted_benchmark(
                smiles.strip(),
                completeness,
                values={"molecular_weight": mw, **admet_values},
                admet=metadata["admet_ai"],
                withheld=withheld,
                method=method,
                structure_scope=structure_scope,
            )
            reason = SUPERSEDED_LOCAL_WITHHELD.format(basis=curated_superseded)
            withheld[CONSUMER_MOLECULAR_WEIGHT] = reason
            if not self.skip_admet_ai:
                withheld[CONSUMER_ADMET_AI] = reason
            metadata[WITHHELD_KEY] = withheld
            metadata["admet_ai"] = None
            for key in ("molecular_weight_error", "admet_ai_error"):
                metadata.pop(key, None)
            for field_name in ("molecular_weight", *PHYSCHEM_FIELDS):
                provenance[field_name] = METHOD_NOT_COMPUTED
            mw, admet_values, method = None, {}, METHOD_NOT_COMPUTED
            metadata["chemoinformatics_engine"] = None

        return BioactivityProperties(
            bgc_id=bgc_id,
            predicted_structure_smiles=smiles,
            structure_completeness=completeness,
            structure_route=structure_route,
            structure_source=structure_source,
            structure_route_reason=structure_route_reason,
            structure_scope=structure_scope,  # type: ignore[arg-type]
            structure_gene_scope=structure_gene_scope,
            molecular_weight=mw,
            deeppk=deeppk.profile() if deeppk is not None else None,
            predicted_benchmark=benchmark,
            method=method,
            metadata=metadata,
            **admet_values,
        )

    def profile_curated_compound(
        self,
        structure: CuratedStructure,
        *,
        completeness: StructureCompleteness | None,
        admet: AdmetAiPrediction | None = None,
        admet_error: str | None = None,
        deeppk: DeepPKResult | None = None,
        deeppk_error: str | None = None,
    ) -> CuratedCompoundProfile:
        """The record of ONE curated compound (T604): its predicted properties (PIKAChU mass, ADMET-AI, Deep-PK) with their provenance, MIBiG's curated bioactivities beside them as
        ``observed (curated)`` and the comparison of the two (:func:`~funsuite_bgc_np.curated_bioactivity.compare`). A fragment (T113) is listed and nothing is computed or sent for it."""
        smiles = structure.smiles.strip()
        partial = is_partial(completeness)
        withheld: dict[str, str] = {}
        mw: float | None = None
        mw_error: str | None = None
        if partial:
            assert completeness is not None and completeness.reason is not None
            withheld[CONSUMER_MOLECULAR_WEIGHT] = completeness.reason
            if not self.skip_admet_ai:
                withheld[CONSUMER_ADMET_AI] = completeness.reason
            if self.deeppk_requested:
                withheld[CONSUMER_DEEPPK] = completeness.reason
            admet = deeppk = None
            admet_error = deeppk_error = None
        else:
            mw, mw_error = molecular_weight_from_smiles(smiles)
        if self.skip_admet_ai and admet is None and not admet_error and not partial:
            admet_error = ADMET_AI_SKIPPED_REASON
        if deeppk is not None and deeppk.smiles != smiles:
            raise ValueError(f"{structure.name}: Deep-PK answer is for {deeppk.smiles!r}, not for {smiles!r}")
        values: dict[str, float | int] = admet.bioactivity_fields() if admet is not None else {}
        mw_method = pikachu_method_label() if mw is not None else METHOD_NOT_COMPUTED
        provenance: dict[str, str] = {"molecular_weight": mw_method}
        for field_name in ADMET_AI_FIELDS:
            provenance[field_name] = admet.method if (admet is not None and field_name in values) else METHOD_NOT_COMPUTED
        provenance["deeppk"] = deeppk.method if deeppk is not None else METHOD_NOT_COMPUTED
        metadata: dict[str, Any] = {
            "deeppk_requested": self.deeppk_requested or deeppk is not None,
            "provenance": provenance,
            "admet_ai": (
                {"method": admet.method, "physchem": dict(admet.physchem), "admet": dict(admet.admet), "drugbank_percentiles": dict(admet.drugbank_percentiles)} if admet is not None else None
            ),
        }
        for key, value in (("molecular_weight_error", mw_error), ("admet_ai_error", admet_error), ("deeppk_error", deeppk_error)):
            if value:
                metadata[key] = value
        if withheld:
            metadata[WITHHELD_KEY] = withheld
        observed = curated_observations(structure.bioactivities)
        profile = deeppk.profile() if deeppk is not None else None
        contradicts, contradictions, comparison = compare_with_curated(observed, DeepPKProfile.model_validate(profile) if profile is not None else None)
        return CuratedCompoundProfile(
            key=structure.key,
            name=structure.name,
            smiles=smiles,
            structure_origin=structure.structure_origin,
            structure_source=structure.structure_source,
            record_id=structure.record_id,
            label=structure.label,
            claim=structure.claim,
            structure_completeness=completeness,
            molecular_weight=mw,
            deeppk=profile,
            curated_bioactivities=observed,
            contradicts_curated=contradicts,
            contradictions=contradictions,
            activity_comparison=comparison,
            method=admet.method if admet is not None else mw_method,
            metadata=metadata,
            **values,
        )

    @staticmethod
    def _warn_if_earlier_report_missing(log: logging.Logger, step_input: BioactivityPropertiesInput) -> None:
        """One WARNING when the report read is not Chemical Classification's and Chemical Classification's does not exist (T136).

        A Snakemake run hands Bioactivity & Properties the Chemical Structure report with Chemical Classification's beside it: the normal path,
        which says nothing. The warning is for a sample Chemical Classification has not run on.
        """
        sample_dir, records = step_input.sample_dir, step_input.records
        if step_input.kind == "classifications" or locate(sample_dir, CHEMICAL_CLASSIFICATION_REPORT).is_file():
            return
        if step_input.kind == "predictions":
            log.warning(
                "Bioactivity & Properties read %s, a Chemical Structure report: %s is missing (run `funsuite chemical-classification %s` to write it). "
                "Bioactivity & Properties needs only the predicted SMILES, which the Chemical Structure report carries, so its values do "
                "not change; the sample has no Chemical Classification classification.",
                step_input.source_json, locate(sample_dir, CHEMICAL_CLASSIFICATION_REPORT).as_posix(), sample_dir,
            )
            return
        with_structure = sum(1 for rec in records if rec.get("smiles"))
        structure_first = "" if locate(sample_dir, CHEMICAL_STRUCTURE_REPORT).is_file() else f"`funsuite chemical-structure {sample_dir}`, then "
        log.warning(
            "Bioactivity & Properties read %s, a BGC Mining report: %s is missing (run %s`funsuite chemical-classification %s` to write it). "
            "%d of %d BGC(s) carry a predicted structure in it; the molecular weight, the ADMET-AI "
            "profile and the Deep-PK endpoints (they need a structure) stay null for the other %d.",
            step_input.source_json, locate(sample_dir, CHEMICAL_CLASSIFICATION_REPORT).as_posix(), structure_first, sample_dir,
            with_structure, len(records), len(records) - with_structure,
        )

    def process_sample(
        self,
        input_path: Path,
        output_path: Path | None = None,
        output_tsv: Path | None = None,
        log_file: Path | None = None,
    ) -> BioactivityPropertiesReport:
        """Process a sample results directory or JSON file through Bioactivity & Properties.

        Raises :class:`~funsuite_bgc_np.step_reports.ReportInputError` (before anything is
        written) when the sample has no report, the file is not JSON or it is not a report.
        """
        log = setup_logger(log_file)
        step_input = read_bioactivity_properties_input(input_path)
        source_json, sample_dir, records = step_input.source_json, step_input.sample_dir, step_input.records

        sample_id = sample_dir.name
        out_dir = write_path(sample_dir, BIOACTIVITY_PROPERTIES_DIR)
        out_dir.mkdir(parents=True, exist_ok=True)

        out_json = output_path or write_path(sample_dir, BIOACTIVITY_PROPERTIES_REPORT)
        out_tsv = output_tsv or out_dir / "bioactivity_predictions.tsv"

        log.info("Executing %s for sample: %s", step_title(BIOACTIVITY_PROPERTIES), sample_id)
        log.info("Reading input data from: %s", source_json)
        self._warn_if_earlier_report_missing(log, step_input)

        # The join of Chemical Structure and BGC Annotate (T602, board decision 68 D-C1): a BGC whose structure of record is curated keeps its predicted scaffold as a benchmark, profiled
        # locally and never sent to Deep-PK, an external service.
        join = ensure_join(sample_dir, log=log)
        join_of = {e.bgc_id: e for e in join.entries} if join is not None else {}
        superseded = {bgc_id for bgc_id, entry in join_of.items() if entry.superseded_by_curated}

        # Partial structures (T113): a SMILES with a wildcard atom gets no value and is sent to no
        # tool. The input record's flag is honoured; without it (an older report) or with
        # "complete" the SMILES is checked here, so nothing is scored retroactively.
        for record in records:
            record["structure_completeness"] = completeness_from_record(
                record.get("structure_completeness"), record.get("smiles")
            )
        partial_smiles = {
            r["smiles"].strip() for r in records if r.get("smiles") and is_partial(r["structure_completeness"])
        }
        if partial_smiles:
            log.info(
                "%d BGC(s) have a partial structure (a wildcard atom: an unassigned module): their SMILES "
                "is kept, but no molecular weight, ADMET-AI profile or Deep-PK request is made for it",
                sum(1 for r in records if is_partial(r["structure_completeness"])),
            )

        # The curated compounds of the BGCs whose structure of record is curated (T604): each is profiled on its own, its unique SMILES joining the runs below once.
        curated_flags: dict[str, StructureCompleteness | None] = {}
        for entry in join_of.values():
            for structure in entry.curated_structures:
                curated_flags[structure.smiles.strip()] = completeness_from_record(None, structure.smiles)
        curated_whole = [smi for smi, flag in curated_flags.items() if reaches_compound_tools(smi, flag)]

        # ADMET-AI: one admet_predict run over the unique SMILES of the sample (T40).
        smiles_list = unique_smiles(
            [r["smiles"] for r in records if reaches_compound_tools(r["smiles"], r["structure_completeness"])] + curated_whole
        )
        admet_run: AdmetAiRun | None = None
        admet_meta: dict[str, Any] = {
            "enabled": not self.skip_admet_ai,
            "smiles_submitted": 0,
            "smiles_predicted": 0,
            "failures": {},
        }
        if self.skip_admet_ai:
            admet_meta["reason"] = ADMET_AI_SKIPPED_REASON
            log.info("ADMET-AI skipped: logP/TPSA/HBD/HBA/QED/Lipinski stay null (not_computed)")
        elif not smiles_list:
            admet_meta["reason"] = "no predicted SMILES to submit" + (
                f" ({len(partial_smiles)} partial structure(s) withheld)" if partial_smiles else ""
            )
            log.info("ADMET-AI not run: no whole predicted SMILES in %s", source_json.name)
        else:
            workdir = Path(out_json).parent / ADMET_AI_WORKDIR_NAME
            log.info("Running ADMET-AI (admet_predict) on %d unique SMILES in %s", len(smiles_list), workdir)
            admet_run = run_admet_predict(
                smiles_list,
                workdir,
                log_file=log_file,
                threads=self.cpus,
                time_limit=TimeLimit.start(
                    "bioactivity_properties", self.timeout_min, tool="ADMET-AI (Bioactivity & Properties, funsuite bioactivity-properties)"
                ),
            )
            admet_meta.update(admet_run.summary())
            log.info(
                "ADMET-AI %s: %d of %d SMILES profiled (%s)",
                admet_run.version,
                len(admet_run.results),
                len(smiles_list),
                admet_run.output_csv,
            )

        # Deep-PK: opt-in (T95), one job over the unique SMILES of the sample (T91). A molecule the
        # service refuses and, since T433 (decision 53), an unreachable service, a job past its deadline
        # or a malformed answer are recorded per molecule (and the last once in metadata.deeppk.error),
        # never filled and never fatal: ADMET-AI and PIKAChU values are still written.
        deeppk_smiles = unique_smiles(
            [
                r["smiles"]
                for r in records
                if reaches_compound_tools(r["smiles"], r["structure_completeness"]) and r["bgc_id"] not in superseded
            ]
            + curated_whole
        )
        if self.deeppk_requested and superseded and any(
            reaches_compound_tools(r["smiles"], r["structure_completeness"]) and r["bgc_id"] in superseded for r in records
        ):
            log.info(
                "%d BGC(s) have a curated structure of record: their predicted scaffold is not sent to Deep-PK (board decision 68 D-C1)",
                len(superseded),
            )
        deeppk_results: dict[str, DeepPKResult] = {}
        deeppk_failures: dict[str, str] = {}
        deeppk_meta: dict[str, Any] = {
            "enabled": self.deeppk_requested,
            "smiles_submitted": 0,
            "smiles_predicted": 0,
        }
        if not self.deeppk_requested:
            deeppk_meta["reason"] = DEEPPK_NOT_REQUESTED_REASON
            log.info("Deep-PK not requested: no SMILES sent, every deeppk block stays null")
        elif not deeppk_smiles:
            deeppk_meta["reason"] = "no predicted SMILES to submit" + (
                f" ({len(partial_smiles)} partial structure(s) withheld)" if partial_smiles else ""
            ) + (f" ({len(superseded)} BGC(s) with a curated structure of record: their prediction is a benchmark)" if superseded else "")
            log.info("Deep-PK not called: no whole predicted SMILES in %s", source_json.name)
        else:
            client = self.deeppk_client or DeepPKClient(DeepPKConfig())
            log.info(
                "Sending %d unique SMILES to Deep-PK (%s, pred_type %s; cache %s)",
                len(deeppk_smiles), client.config.endpoint, client.config.pred_type, client.config.cache_dir,
            )
            deeppk_results, failure_list = client.predict_many(deeppk_smiles, record_service_errors=True)
            deeppk_failures = {f["smiles"]: f["message"] for f in failure_list}
            deeppk_meta.update(
                endpoint=client.config.endpoint,
                pred_type=client.config.pred_type,
                smiles_submitted=len(deeppk_smiles),
                smiles_predicted=len(deeppk_results),
                methods=sorted({r.method for r in deeppk_results.values()}),
                jobs=client.jobs,
                requests_sent=client.requests_sent,
                cache_hits=client.cache_hits,
                failures=failure_list,
            )
            if client.service_error:
                deeppk_meta["error"] = client.service_error
                log.warning(
                    "Deep-PK failed: %s -- the report is still written; the %d SMILES without a Deep-PK answer "
                    "carry the reason in metadata.deeppk_error, and PIKAChU and ADMET-AI are not affected.",
                    client.service_error.rstrip("."), len(failure_list),
                )
            log.info(
                "Deep-PK: %d of %d SMILES predicted (%d cache hit(s), %d job(s), %d failure(s))",
                len(deeppk_results), len(deeppk_smiles), client.cache_hits, len(client.jobs), len(failure_list),
            )

        predictions: list[BioactivityProperties] = []
        for record in records:
            smiles = record["smiles"]
            compound_input = reaches_compound_tools(smiles, record["structure_completeness"])
            admet = admet_run.results.get(smiles) if (admet_run is not None and compound_input) else None
            admet_error = admet_run.failures.get(smiles) if (admet_run is not None and compound_input) else None
            key = smiles.strip() if compound_input and record["bgc_id"] not in superseded else None
            of_record = join_of.get(record["bgc_id"])
            predictions.append(
                self.predict_for_bgc(
                    bgc_id=record["bgc_id"],
                    consensus_class=record["consensus_class"],
                    monomers=record["monomers"],
                    smiles=smiles,
                    admet=admet,
                    admet_error=admet_error,
                    deeppk=deeppk_results.get(key) if key else None,
                    deeppk_error=deeppk_failures.get(key) if key else None,
                    structure_completeness=record["structure_completeness"],
                    structure_route=record["route"].route,
                    structure_source=record["route"].source,
                    structure_route_reason=record["route"].reason,
                    structure_scope=record["route"].scope,
                    structure_gene_scope=record["route"].gene_scope,
                    curated_superseded=of_record.structure_of_record.basis if record["bgc_id"] in superseded and of_record is not None else None,
                )
            )
            if of_record is not None:
                # What the join said of this BGC (T602) and its consequence for the profile (T604, board decision 68: one record per curated compound)
                predictions[-1].metadata["structure_of_record"] = {
                    "basis": of_record.structure_of_record.basis,
                    "record_id": of_record.structure_of_record.record_id,
                    "superseded_by_curated": of_record.superseded_by_curated,
                }
                if of_record.curated_structures:
                    compounds = []
                    for cs in of_record.curated_structures:
                        key = cs.smiles.strip()
                        flag = curated_flags[key]
                        whole = reaches_compound_tools(key, flag)
                        compounds.append(
                            self.profile_curated_compound(
                                cs,
                                completeness=flag,
                                admet=admet_run.results.get(key) if (admet_run is not None and whole) else None,
                                admet_error=admet_run.failures.get(key) if (admet_run is not None and whole) else None,
                                deeppk=deeppk_results.get(key) if whole else None,
                                deeppk_error=deeppk_failures.get(key) if whole else None,
                            )
                        )
                    predictions[-1].curated_compounds = compounds

        route_counts: dict[str, int] = {}
        for record in records:
            key = record["route"].count_key()
            route_counts[key] = route_counts.get(key, 0) + 1
        with_smiles = sum(
            1 for p in predictions if p.predicted_structure_smiles and not is_partial(p.structure_completeness)
        )
        with_mw = sum(1 for p in predictions if p.molecular_weight is not None)
        with_admet = sum(1 for p in predictions if p.metadata.get("admet_ai"))
        with_deeppk = sum(1 for p in predictions if p.deeppk is not None)
        never_computed = list(NEVER_COMPUTED_PHYSCHEM_FIELDS) if admet_run is not None else list(PHYSCHEM_FIELDS)
        report = BioactivityPropertiesReport(
            sample_id=sample_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            total_evaluated_bgcs=len(predictions),
            predictions=predictions,
            bioactivity_tsv_path=str(out_tsv),
            metadata={
                "source_file": str(source_json),
                "chemoinformatics_engine": f"{PIKACHU_TOOL}@{pikachu_version()}",
                "admet_ai": admet_meta,
                "deeppk": deeppk_meta,
                "raichu_structures_profiled": with_smiles,
                # BGCs whose SMILES has a wildcard atom (T113): kept, nothing computed or sent for
                # them; each record's metadata.withheld says which values were not computed.
                "structures_partial": sum(1 for p in predictions if is_partial(p.structure_completeness)),
                "molecular_weights_withheld": sum(
                    1
                    for p in predictions
                    if is_partial(p.structure_completeness) and CONSUMER_MOLECULAR_WEIGHT in p.metadata.get(WITHHELD_KEY, {})
                ),
                "admet_ai_withheld": sum(
                    1
                    for p in predictions
                    if is_partial(p.structure_completeness) and CONSUMER_ADMET_AI in p.metadata.get(WITHHELD_KEY, {})
                ),
                "deeppk_withheld": sum(
                    1
                    for p in predictions
                    if is_partial(p.structure_completeness) and CONSUMER_DEEPPK in p.metadata.get(WITHHELD_KEY, {})
                ),
                # The Chemical Structure route of each BGC as the input carried it (T230): a count per route, and
                # `not_recorded` for a report written before the route existed. A route that holds no
                # structure withholds the compound-level consumers (`metadata.withheld`): the number of
                # records per consumer, apart from the partial structures counted above.
                "route_counts": route_counts,
                "route_withheld": count_route_withheld(
                    (p.metadata.get(WITHHELD_KEY) for p in predictions), BIOACTIVITY_PROPERTIES_COMPOUND_TOOLS
                ),
                "curated_join": {"rule_version": join.rule_version, "basis_counts": join.counts} if join is not None else None,
                "curated_compounds": {
                    "bgcs": sum(1 for p in predictions if p.curated_compounds),
                    "compounds": sum(len(p.curated_compounds or []) for p in predictions),
                    "unique_smiles": len(curated_whole),
                    "with_curated_bioactivities": sum(1 for p in predictions for c in p.curated_compounds or [] if c.curated_bioactivities),
                    "contradicting": sum(1 for p in predictions for c in p.curated_compounds or [] if c.contradicts_curated),
                    "predicted_benchmarks": sum(1 for p in predictions if p.predicted_benchmark is not None),
                },
                "molecular_weights_computed": with_mw,
                "admet_ai_profiles": with_admet,
                "deeppk_profiles": with_deeppk,
                "not_computed": never_computed + list(BIOACTIVITY_SCORE_FIELDS) + ["predicted_targets"],
            },
        )

        # The step's status level (T452): complete, degraded or failed, from what this run recorded above.
        report.step_status = bioactivity_status(report)
        provenance.stamp_step(report.metadata, BIOACTIVITY_PROPERTIES)  # T651: the code that wrote this report; T745: and what its pre-flight verified
        log.log(
            logging.INFO if report.step_status.level == "complete" else logging.WARNING,
            "Bioactivity & Properties %s: %s", report.step_status.level, report.step_status.summary,
        )

        # Write JSON report
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(report.model_dump(), f, indent=2)
        log.info("Saved %s JSON to: %s", step_title(BIOACTIVITY_PROPERTIES), out_json)

        # Write TSV report
        self.export_tsv(predictions, out_tsv)
        log.info("Saved %s TSV to: %s", step_title(BIOACTIVITY_PROPERTIES), out_tsv)
        if any(p.curated_compounds for p in predictions):
            compounds_tsv = self.export_curated_tsv(predictions, out_tsv.with_name(CURATED_COMPOUNDS_TSV))
            log.info("Saved the curated compounds' properties (one row per compound) to: %s", compounds_tsv)

        return report

    @staticmethod
    def export_curated_tsv(predictions: list[BioactivityProperties], tsv_path: Path) -> Path:
        """One row per curated compound (T604): its predicted properties (``N/A`` where no tool gave one), then MIBiG's curated bioactivities as ``name=observed|tested, not observed [refs]`` (the
        label of the column says they are observations) and ``contradicts_curated`` (``N/A``: nothing could be compared)."""
        tsv_path.parent.mkdir(parents=True, exist_ok=True)
        headers = [
            "bgc_id", "compound", "structure_origin", "smiles", "molecular_weight", "logp", "tpsa", "hbd", "hba", "qed", "lipinski_violations",
            "deeppk_endpoints", "curated_bioactivities_observed", "contradicts_curated",
        ]

        def number(value: float | int | None, digits: int) -> str:
            return "N/A" if value is None else (f"{value:.{digits}f}" if isinstance(value, float) else str(value))

        def observed_text(c: CuratedCompoundProfile) -> str:
            if not c.curated_bioactivities:
                return "N/A"
            return "; ".join(
                f"{o.name}={'observed' if o.observed else 'tested, not observed' if o.observed is False else 'not stated'}" + (f" [{', '.join(o.references)}]" if o.references else "")
                for o in c.curated_bioactivities
            )

        with open(tsv_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter="\t")
            writer.writerow(headers)
            for p in predictions:
                for c in p.curated_compounds or []:
                    writer.writerow([
                        p.bgc_id, c.name, c.structure_origin, c.smiles, number(c.molecular_weight, 2), number(c.logp, 2), number(c.tpsa, 1), number(c.hbd, 0), number(c.hba, 0),
                        number(c.qed, 2), number(c.lipinski_violations, 0), len(c.deeppk.endpoints) if c.deeppk is not None else "N/A", observed_text(c),
                        "N/A" if c.contradicts_curated is None else str(c.contradicts_curated).lower(),
                    ])
        return tsv_path

    @staticmethod
    def export_tsv(predictions: list[BioactivityProperties], tsv_path: Path) -> Path:
        """Export the Bioactivity & Properties records as the 19-column TSV; every value Bioactivity & Properties does not compute is ``N/A``.

        ``structure_completeness`` (T113) is ``complete`` or ``partial`` (a wildcard atom: every
        value column is then ``N/A`` because nothing was computed, the reason is in the JSON
        record's ``metadata.withheld``) or ``N/A`` (no SMILES, or not assessed). The last two
        columns, ``structure_route`` and ``structure_source`` (T230), are the Chemical Structure record's,
        copied: the route (``A_ASSEMBLE`` ... ``SKIP``) and where the SMILES came from
        (``assembled`` or ``none``), each ``N/A`` for a report written before the route existed.
        Appended after the columns of earlier versions, which keep their place and name. The last two columns, ``wildcard_status`` (T454: ``no_wildcards`` or ``has_wildcards``, the precise
        word of ``structure_completeness``, which is kept) and ``structure_scope`` (``core_scaffold``: the values of the row are of the predicted core scaffold, not of the final metabolite), are
        the record's, each ``N/A`` for a record with no SMILES and for a report written before T454 (never inferred). The last column, ``structure_gene_scope`` (T470), is ``core`` or ``envelope``: the genes Chemical
        Structure read to make the SMILES (carried through Chemical Classification), ``N/A`` when not recorded (never inferred).
        """
        tsv_path.parent.mkdir(parents=True, exist_ok=True)
        headers = [
            "bgc_id",
            "predicted_structure_smiles",
            "molecular_weight",
            "logp",
            "tpsa",
            "hbd",
            "hba",
            "rotatable_bonds",
            "qed",
            "lipinski_violations",
            "antibacterial_score",
            "antifungal_score",
            "cytotoxic_anticancer_score",
            "antiviral_score",
            "immunosuppressive_score",
            "predicted_targets",
            "structure_completeness",
            "structure_route",
            "structure_source",
            "wildcard_status",
            "structure_scope",
            "structure_gene_scope",
        ]
        with open(tsv_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter="\t")
            writer.writerow(headers)
            for p in predictions:
                writer.writerow([
                    p.bgc_id,
                    p.predicted_structure_smiles or "N/A",
                    f"{p.molecular_weight:.2f}" if p.molecular_weight is not None else "N/A",
                    f"{p.logp:.2f}" if p.logp is not None else "N/A",
                    f"{p.tpsa:.1f}" if p.tpsa is not None else "N/A",
                    p.hbd if p.hbd is not None else "N/A",
                    p.hba if p.hba is not None else "N/A",
                    p.rotatable_bonds if p.rotatable_bonds is not None else "N/A",
                    f"{p.qed:.2f}" if p.qed is not None else "N/A",
                    p.lipinski_violations if p.lipinski_violations is not None else "N/A",
                    f"{p.antibacterial_score:.2f}" if p.antibacterial_score is not None else "N/A",
                    f"{p.antifungal_score:.2f}" if p.antifungal_score is not None else "N/A",
                    f"{p.cytotoxic_anticancer_score:.2f}" if p.cytotoxic_anticancer_score is not None else "N/A",
                    f"{p.antiviral_score:.2f}" if p.antiviral_score is not None else "N/A",
                    f"{p.immunosuppressive_score:.2f}" if p.immunosuppressive_score is not None else "N/A",
                    "; ".join(p.predicted_targets) if p.predicted_targets else "N/A",
                    p.structure_completeness.status if p.structure_completeness is not None else "N/A",
                    p.structure_route or "N/A",
                    p.structure_source or "N/A",
                    p.structure_completeness.wildcard_status if p.structure_completeness is not None else "N/A",
                    p.structure_scope or "N/A",
                    p.structure_gene_scope.used if p.structure_gene_scope is not None else "N/A",
                ])
        return tsv_path
