"""Chemical Classification.

Consumes the Chemical Structure predictions (``chemical_structure/chemical_structure.json``) or the BGC Mining
consolidated report and writes one ``ChemicalClassification`` record per BGC. A BGC Mining report is a
fall-back, not a silent one: with no Chemical Structure report in the sample the run logs a WARNING naming the
file it read, the report that is missing, the command that writes it, and what stays null. A
sample with no report, a file that is not JSON and JSON of another shape raise
:class:`~funsuite_bgc_np.step_reports.ReportInputError` (``funsuite chemical-classification`` answers them with
a usage error, exit status 2; T136):

* ``bgc_mac_prediction`` / ``bgc_mac_probabilities``: BGC-MAC ensemble output (upstream
  EvoCatalysis code, ``method: upstream:bgc-mac@zenodo-20688675``), for every region of the
  sample in one run of the batch driver in conda env ``funsuite-bgc-mac-map``
  (``FUNSUITE_BGC_MAC_MAP_ENV``, T85).

  **BGC-MAC is opt-in and a secondary opinion (decision 55, T455):** it runs only with ``bgc_mac=True``
  (``funsuite chemical-classification --bgc-mac``, ``chemical_classification.bgc_mac.enabled: true``); the web
  does not run it and shows nothing of it. The assessment of 2026-10-23 measured it (6 of 21 characterised Af293
  clusters, a top probability that does not predict correctness, trained on MIBiG 4.0:
  :data:`~funsuite_bgc_np.bgc_mac_map.BGC_MAC_CORRECTNESS_NOTE`, worded once and logged by every run that asks for
  it). A record it answered carries ``bgc_mac_top_probability``, ``bgc_mac_role`` (``secondary_opinion``) and that
  note; it **never sets or overrides a class** (the rule-based class, the MIBiG class and the route read nothing
  of it). ``None`` when it was not requested (the report's ``metadata.bgc_mac`` is ``not_requested``, its
  ``metadata.bgc_mac_reason`` says how to ask, and each record's ``metadata.bgc_mac_requested`` is ``False``) or
  whenever upstream produced no value; every such miss of a run that asked (no region GenBank file, host not
  ready, driver failure, upstream error, cluster without CDS translations) is written to
  ``metadata.bgc_mac_warnings`` of the report and logged at WARNING level.
* ``chamois``: the ChemOnt classes CHAMOIS (Larralde & Zeller 2025; ``chamois.py``, T51)
  predicts from the genes of the BGC's region GenBank, for every region of the sample in one
  ``chamois predict --cds`` run in conda env ``funsuite-chamois`` (``FUNSUITE_CHAMOIS_ENV``);
  a region shared by several BGCs is staged and predicted once. It needs no predicted
  structure and is a producer separate from ClassyFire: it never fills the ``classyfire_*``
  fields. Provenance ``method: upstream:chamois@<version>`` in the block and in
  ``metadata.provenance.chamois``; the run (command, predictor checksum, the staged input, the
  HDF5 output) is in the report's ``metadata.chamois``.

  **CHAMOIS is opt-in (decision 15, T101):** it runs only with ``chamois=True``
  (``funsuite chemical-classification --chamois``, ``chemical_classification.chamois.enabled: true``, the web launcher's box).
  ``None`` when it was not requested (``metadata.chamois_skipped`` is ``true``, the report's
  ``metadata.chamois_reason`` says "not requested" and each record's
  ``metadata.chamois_requested`` is ``false``: nothing was missing, nothing was asked) or
  whenever CHAMOIS produced no value; every miss (no region GenBank file located, a record
  without CDS translations, host not ready, a failed run) is one entry of
  ``metadata.chamois_warnings``, is logged at WARNING level and is written into the record it
  concerns as ``metadata.chamois_error``, so a view can tell "not requested" from "requested,
  no answer for this BGC".

  **A BGC antiSMASH did not predict is not a BGC CHAMOIS reads (T631, board decision 73, the user's rule of 2026-11-01: "When no antismash
  BGC is predicted, CHAMOIS must be skipped"):** a BGC with no antiSMASH evidence whose locus no antiSMASH region of its scaffold overlaps
  (:func:`~funsuite_bgc_np.chemical_structure.antismash_region_search`, ``antismash_predicted_nothing``) is not eligible: CHAMOIS is not
  run for it, its record says ``metadata.chamois_error`` = :data:`CHAMOIS_NO_ANTISMASH_REGION_REASON` (it starts ``skipped (``, the
  producer's word for a tool that was not run, never a failure), no ``chamois_warnings`` entry is made for it and it is no eligible item of
  ``step_status`` (CHAMOIS is ``no_items`` when no BGC is eligible, else counted on the eligible BGCs alone). A BGC whose antiSMASH evidence
  names a region whose file is missing, an unreadable region file, a BGC with no consolidated record: those stay misses, with their reason.
  When no BGC of the sample is eligible, CHAMOIS is not started at all (no process; ``metadata.chamois_skipped`` is ``true`` and
  ``metadata.chamois_reason`` is :data:`CHAMOIS_NO_ANTISMASH_REGION_SAMPLE_REASON`, which is not the "not requested" text). The rule is the
  step's own, so the CLI, a web job and Snakemake (which pass ``--chamois`` to the same command) follow it.

  **BGC-MAC follows the same rule (T634, board decision 74, the user's answer of 2026-11-01):** BGC-MAC (opt-in) reads the same region files, so a
  BGC antiSMASH did not predict is skipped for it too, not failed: BGC-MAC is not run for it, its record says ``metadata.bgc_mac_error`` =
  :data:`BGC_MAC_NO_ANTISMASH_REGION_REASON` (the same text, starting ``skipped (``), no ``bgc_mac_warnings`` entry is made for it and it is no
  eligible item of ``step_status``; when no BGC of the sample has an antiSMASH region BGC-MAC is not started at all (no process;
  ``metadata.bgc_mac_skipped`` is ``true`` and ``metadata.bgc_mac_reason`` is :data:`BGC_MAC_NO_ANTISMASH_REGION_SAMPLE_REASON`). The
  count is ``metadata.bgc_mac_no_antismash_region``. One flag per BGC (:meth:`ChemicalClassifier._without_antismash_region`) serves both tools.
* ``curated_compounds`` / ``class_set`` / ``predicted_benchmark`` / ``kcb_cluster_type`` and the ``mibig_chemical_class`` of a joined run
  (T603, board decision 68 D-C1 and D-C5; :mod:`~funsuite_bgc_np.curated_classification`, ``docs/chemical_classification.md``): for a BGC whose
  structure of record is curated this step classifies EACH curated compound (NP-Classifier, local; ClassyFire, which may be sent a curated
  compound: it is a known, published compound; the rule class), beside MIBiG's own classes of it; the BGC's class is the SET of those
  (``class_set``, ``class_disagreement`` when they differ); the superseded prediction's classes are in ``predicted_benchmark`` alone;
  ``mibig_chemical_class`` is MIBiG's ``class:subclass`` of the S1/S2 donor (empty, with the reason, for an S3/S4 or FunBGCs-only donor)
  and KnownClusterBlast's ``cluster_type`` is ``kcb_cluster_type``. A run with no join keeps the T106 meaning below, said by
  ``metadata.mibig_chemical_class_source``.
* ``mibig_chemical_class`` of a run with no join: the ``cluster_type`` of the BGC Mining MIBiG top hit, copied verbatim
  (T106). It is MIBiG's *biosynthetic* class as KnownClusterBlast's ``clusters.txt`` writes it
  (``PKS``, ``NRPS:Type I``, ``terpene``, ``ribosomal:RiPP``, ...), not a ChemOnt or
  NPClassifier class, and no table maps it to one, so nothing is mapped or inferred. ``None``
  when the hit may not name the BGC (T503, board decision 56: the consolidation's
  ``label_eligible`` is ``false``, the reason lists the checks it failed; a hit that records no
  eligibility keeps its class), when the BGC has no MIBiG hit (FunBGCeX's own "Similar BGC" is an entry of the FunBGCs
  database, kept by BGC Mining in ``funbgcs_similar_bgc`` since T134 and never read here; a report
  written before T134 holds it in ``mibig_top_hit``, and it is recognised by its ``FBGC#####`` /
  ``FPROT#####`` accession and gives no class), when the hit carries no ``cluster_type`` or, for
  a Chemical Structure input, when the sample's BGC Mining report cannot supply the hit; each record's
  ``metadata.mibig_chemical_class_reason`` says which, and a hit that could not be read is one
  entry of the report's ``metadata.mibig_chemical_class_warnings``. A Chemical Structure report names its
  BGCs only by id, so their hits are read from ``consolidated/fungi_bgc_consolidated.json``.
* ``funsuite_rule_based_class``: a FunSuite string rule that rewrites the BGC Mining consensus
  class into the MIBiG-style vocabulary (``NRP``, ``Polyketide``, ``Polyketide+NRP``,
  ``Terpene``, ``Alkaloid``). It is labelled ``method: funsuite-heuristic:class-rule`` and is
  not a chemical classification of a structure.
* ``npclassifier_pathway`` / ``_superclass`` / ``_class``: the answer of upstream NP-Classifier
  (Kim et al. 2021), run locally by ``NPClassifierDriver`` in ``npclassifier.py`` (one process of
  the ``funsuite-npclassifier`` environment for the whole sample, T191: upstream's own
  ``_process_full_classification`` on each unique Chemical Structure ``predicted_structure_smiles``; no
  service, no network). Provenance ``method: upstream:npclassifier@<commit>-zenodo-5068687`` (the
  pinned upstream commit and the model record) in ``metadata.provenance.npclassifier``
  and the verbatim lists plus ``isglycoside``, the commit, the model files and the TensorFlow
  version in ``metadata.npclassifier``. ``None`` and ``not_computed`` when the BGC has no SMILES,
  with ``--skip-npclassifier``, or when upstream raised on the SMILES or the driver failed; every
  failure is one entry of the report's ``metadata.npclassifier_warnings`` and is logged at WARNING
  level. Never derived from the consensus class.
* ``classyfire_kingdom`` / ``_superclass`` / ``_class`` / ``_subclass``: the ChemOnt labels
  the ClassyFire REST service (Djoumbou Feunang et al. 2016; ``ClassyFireClient`` in
  ``classyfire.py``) holds for the RDKit InChIKey of the Chemical Structure ``predicted_structure_smiles``
  (lookup on the Fiehn HTTPS mirror, then on the Wishart origin, then a query submission that
  is polled), one lookup per unique SMILES, cached on disk. Provenance
  ``method: upstream:classyfire@<classification_version>`` in ``metadata.provenance.classyfire``
  and the verbatim answer with every ``chemont_id`` in ``metadata.classyfire``. ``None`` and
  ``not_computed`` when the BGC has no SMILES, with ``--skip-classyfire``, or when ClassyFire
  holds no classification for the structure or failed (bounded retries); every miss is one
  entry of the report's ``metadata.classyfire_warnings`` and is logged at WARNING level. Never
  derived from the consensus class. ``metadata.classyfire.matched_on`` (T462, board decision 57) says how the answer was matched
  to the structure: ``exact_inchikey``, or ``stereo_free_inchikey`` when the service answered the entity of the structure
  WITHOUT its stereochemistry for a stereo InChIKey (the first block is the same and the second is ``UHFFFAOYSA``): the labels are
  then that compound's class, flagged, with both keys in ``metadata.classyfire`` (``inchikey`` asked, ``entity_inchikey`` answered)
  and the count in the report's ``metadata.classyfire_stereo_free``; a record written before T462 has no ``matched_on`` (not recorded).
* ``scaffold_family`` and ``confidence``: always ``None`` and declared ``not_computed`` in
  ``metadata.provenance``; no tool produces them.
* ``structure_completeness`` and ``metadata.withheld`` (T113, decision 19): Chemical Structure flags a SMILES
  with a wildcard atom (an unassigned module) as ``partial``. Chemical Classification copies that flag, or, for a
  record without one (a report older than T113) or with a ``complete`` one, checks the SMILES
  itself with RDKit (:func:`~funsuite_bgc_np.structure_completeness.completeness_from_record`), so
  a wildcard SMILES is never sent retroactively. A partial structure keeps its SMILES in the
  record but is not asked of NPClassifier or ClassyFire: the ``npclassifier_*`` / ``classyfire_*``
  slots stay ``None``, ``metadata.withheld.npclassifier`` / ``.classyfire`` hold the reason
  (``incomplete structure: ...``, only for a service the run did not skip), no request is made for
  it and it is counted in neither ``*_unique_smiles`` nor ``*_warnings``; the report counts them in
  ``structures_partial`` / ``npclassifier_withheld`` / ``classyfire_withheld``. BGC-MAC and CHAMOIS
  read the region GenBank file, not the SMILES, and are unaffected.
* ``structure_scope`` (T454, board decision 56 Q9.2): the Chemical Structure record's, copied with the route (:attr:`~funsuite_bgc_np.tool_scope.RouteCarry.scope`) and written to the record, the benchmark and the TSV
  (``wildcard_status`` and ``structure_scope``, the last two columns). ``core_scaffold`` says the NP-Classifier and ClassyFire classes of the record are of the predicted core scaffold (no tailoring is
  modelled), not of the final metabolite; ``structure_completeness`` still says only whether the SMILES has a wildcard atom. ``None`` / ``N/A`` for a record that holds no SMILES and for a Chemical Structure report written
  before T454: the scope is never inferred. The BGC-level classes (BGC-MAC, CHAMOIS, the MIBiG class, the rule-based class) are not of the SMILES and carry no scope.
* ``structure_gene_scope`` (T470, board decision 84, option B): the Chemical Structure record's ``metadata.gene_scope`` (the genes the SMILES was made from: the core extent or the envelope), copied with the route
  (:attr:`~funsuite_bgc_np.tool_scope.RouteCarry.gene_scope`) and written to the record and the TSV (last column, the word ``used``). It is **carried, not chosen**: this step has no ``--gene-scope`` option and cuts no
  core GenBank slice, so BGC-MAC and CHAMOIS read the envelope's region GenBank whatever it says. ``None`` / ``N/A`` for a Chemical Structure report written before T443 part b, never inferred.
* ``structure_route`` / ``structure_source`` / ``structure_route_reason`` and the route-withheld reason (T230,
  decisions D1 and D14; :mod:`~funsuite_bgc_np.tool_scope`): the Chemical Structure record's locus route, where its SMILES came
  from and the reason that decided the route (T240: the first of its ``route_reasons`` that explains the route), copied
  (not judged) into the record and the TSV (the reason only in the record); ``None`` / ``N/A`` for a
  Chemical Structure report written before the route existed, never an inferred route. Since T233 only an ``A_ASSEMBLE`` locus holds
  a SMILES, so on every other route NPClassifier and ClassyFire are not asked, their slots stay ``None`` and
  ``metadata.withheld.npclassifier`` / ``.classyfire`` hold ``route <name>: no structure is predicted for this route``
  (for a service the run did not skip; not repeated in ``metadata.<service>_error``, as for a partial structure; counted
  in the report's ``route_withheld``, apart from ``npclassifier_withheld`` / ``classyfire_withheld``, which count
  partial structures only). The BGC-level producers (BGC-MAC, CHAMOIS, the MIBiG class, the rule-based class) run for
  every route, ``SKIP`` included: the route never decides whether a BGC is classified. It adds nothing to what is
  scored either: a record that holds a SMILES is classified by the SMILES rule alone
  (:func:`~funsuite_bgc_np.tool_scope.reaches_compound_tools`).

* ``metadata.classyfire_error`` / ``metadata.npclassifier_error`` and ``metadata.classyfire_http_status`` (T141):
  why one record has no answer from a service that the run neither skipped nor withheld the
  structure from, in the way of ``chamois_error``, so a view can say it for that BGC instead of a
  generic sentence. The text is the matching entry of the report's ``*_warnings`` (matched by
  SMILES: the service's own failure message, e.g. ``HTTP 500 from ClassyFire ...``, or upstream
  NP-Classifier's own exception text; ``classyfire_http_status`` is that entry's ``http_status``
  and is written only when it has one: NP-Classifier has no HTTP status since T191), or
  ``skipped (--skip-<service>, or <service>.enabled: false in the config)``, or ``no predicted
  SMILES``. A withheld structure keeps its reason in ``metadata.withheld`` only (never duplicated
  here); a record the service answered has neither key; a report written before T141 has none, and
  a view then keeps its generic sentence. Nothing is inferred: a record whose SMILES has no
  warning and no answer gets no key.

* ``metadata.bgc_mac_error`` (T429, T455): why one record has no BGC-MAC prediction, in the way of ``chamois_error``. For a
  run that did not ask for BGC-MAC (``metadata.bgc_mac_requested`` is ``False``) it is the producer's own word for a tool
  the run did not run, which always starts ``skipped (``: :data:`BGC_MAC_NOT_REQUESTED_ERROR` (``skipped (BGC-MAC is
  opt-in: --bgc-mac not given)``), or :data:`BGC_MAC_SKIPPED_REASON` (``skipped (--skip-bgc-mac)``) when the run was
  given the accepted no-op flag. A reader that tells a tool the run did not ask for from one that failed (the web's
  ``isSkippedReason``, T452's step status) reads that prefix and nothing else. For a run that asked for it, it is the
  report's own ``bgc_mac_warnings`` entry for that BGC (``"; "``-joined when it has several) or, for a run-wide failure
  (host not ready, driver failed), that entry. A record BGC-MAC classified has no key, and a record of a run that asked
  whose BGC has no warning gets none: no reason is invented. A report written before T429 has none.

BGC-MAC and CHAMOIS read the same region GenBank file of a BGC, located by the BGC's
coordinates (T102, :meth:`ChemicalClassifier._find_bgc_genbank`): the slice consolidation
cut for it, ``consolidated/clusters/<id>.gbk``, when that file's DEFINITION names this BGC's id,
scaffold and span (T108: a stale file of the same name is refused, never matched by name), else
the antiSMASH region of its scaffold that its consolidated record (scaffold, span, antiSMASH
evidence) falls in, never the first region of the scaffold. Its path is each record's
``metadata.region_genbank_file``.
"""

from __future__ import annotations

import csv
import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from . import provenance
from .bgc_mac_map import BGC_MAC_CORRECTNESS_NOTE, BGC_MAC_ROLE, ESM_BATCHING_LENGTH_SORTED, METHOD_BGC_MAC
from .classyfire import MATCH_STEREO_FREE, ClassyFireClient, ClassyFireConfig, ClassyFireResult
from .consolidation.genome_io import CLUSTERS_DIR, cluster_slice_mismatch
from .consolidation.mibig_label import label_refusal
from .consolidation.models import (
    METHOD_NOT_COMPUTED,
    ChamoisPrediction,
    ChemicalClassification,
    ConsolidatedBGC,
    RouteReason,
    ChemicalClassificationReport,
    StructureCompleteness,
    StructureGeneScope,
    heuristic_method,
    is_funbgcs_accession,
)
from .npclassifier import (
    NPCLASSIFIER_MODEL_RECORD,
    NPCLASSIFIER_PINNED_SHA,
    NPClassifierDriver,
    NPClassifierResult,
)
from .pipeline_steps import CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE, step_title
from .reporting import TimeLimit, configure_step_logger
from .chemical_structure import antismash_region_lookup, antismash_region_search
from .results_layout import locate, write_path
from .step_reports import (
    BGC_MINING_REPORT,
    BGC_MINING_WITH_STRUCTURES_REPORT,
    CHEMICAL_CLASSIFICATION_DIR,
    CHEMICAL_CLASSIFICATION_REPORT,
    CHEMICAL_STRUCTURE_REPORT,
    first_report,
    require_five_step_layout,
    sample_dir_of_report,
    read_report,
    require_object_list,
)
from .structure_completeness import (
    CONSUMER_CLASSYFIRE,
    CONSUMER_NPCLASSIFIER,
    WITHHELD_KEY,
    completeness_from_record,
    flag_as_written,
    is_partial,
)
from .curated_classification import class_set_of, compound_record, predicted_benchmark
from .curated_join import EXTERNAL_SERVICE_WITHHELD, ensure_join
from .step_status import classification_status
from .tool_scope import (
    CHEMICAL_CLASSIFICATION_COMPOUND_TOOLS,
    carried_route,
    count_route_withheld,
    reaches_compound_tools,
    route_withheld_reason,
)

logger = logging.getLogger(f"funsuite.{CHEMICAL_CLASSIFICATION}")

#: Why NP-Classifier's answer for the predicted scaffold of a curated BGC is not the BGC's class (T603): it is kept in ``predicted_benchmark`` alone.
BENCHMARK_ONLY_WITHHELD = (
    "curated structure of record ({basis}): the predicted scaffold is classified locally for the benchmark only (predicted_benchmark), never as the class of the BGC (board decision 68)"
)

#: Provenance label of ``funsuite_rule_based_class`` (see ``rule_based_class``).
CLASS_RULE_METHOD = heuristic_method("class-rule")

#: The BGC Mining report of a sample, relative to its directory: the scaffold, span and tool
#: evidence of each BGC a Chemical Structure report names only by id.
CONSOLIDATED_REPORT = BGC_MINING_REPORT

#: Where consolidation writes the sliced GenBank of each BGC (``<id>.gbk``, T108), relative to
#: the sample directory: ``consolidated/clusters/``, the directory the writer owns
#: (``genome_io.CLUSTERS_DIR``); nothing writes ``<sample>/clusters/``.
CLUSTER_SLICES_DIR = CONSOLIDATED_REPORT.parent / CLUSTERS_DIR

#: ``(region GenBank file, None)`` or ``(None, why there is none)`` for one BGC.
RegionLookup = tuple[Path | None, str | None]

#: ``metadata.chamois_reason`` of a report whose run did not ask for CHAMOIS (T101).
CHAMOIS_NOT_REQUESTED_REASON = (
    "not requested (opt-in: --chamois / chemical_classification.chamois.enabled: true / the web launcher's CHAMOIS "
    "box): no CHAMOIS run happened"
)

#: ``metadata.chamois_error`` of a record whose BGC antiSMASH did not predict (T631, board decision 73): CHAMOIS reads antiSMASH's region
#: GenBank, so there is nothing for it to read and it is not run for the BGC. It starts ``skipped (``, the producer's word for a tool that
#: was not run (``step_status.SKIPPED_PREFIX``, the web's ``isSkippedReason``): a reader tells a skip from a failure by that prefix alone.
CHAMOIS_NO_ANTISMASH_REGION_REASON = "skipped (no antiSMASH region: antiSMASH predicted no BGC here)"

#: ``metadata.chamois_reason`` of a report whose run asked for CHAMOIS but no BGC of the sample has an antiSMASH region (T631): CHAMOIS was not
#: started. Not the "not requested" text: the run asked.
CHAMOIS_NO_ANTISMASH_REGION_SAMPLE_REASON = (
    "skipped (no antiSMASH region: antiSMASH predicted no BGC in this sample): requested, but no CHAMOIS run happened"
)


#: ``metadata.<service>_error`` of a record with no SMILES to ask a service about (T141).
NO_SMILES_REASON = "no predicted SMILES"

#: ``metadata.bgc_mac_error`` of a record whose BGC antiSMASH did not predict (T634, board decision 74): the same rule and the same text as CHAMOIS's
#: (:data:`CHAMOIS_NO_ANTISMASH_REGION_REASON`), so a reader tells the skip from a failure by the ``skipped (`` prefix alone.
BGC_MAC_NO_ANTISMASH_REGION_REASON = CHAMOIS_NO_ANTISMASH_REGION_REASON

#: ``metadata.bgc_mac_reason`` of a report whose run asked for BGC-MAC but no BGC of the sample has an antiSMASH region (T634): BGC-MAC was not started.
#: Not the "not requested" text: the run asked.
BGC_MAC_NO_ANTISMASH_REGION_SAMPLE_REASON = (
    "skipped (no antiSMASH region: antiSMASH predicted no BGC in this sample): requested, but no BGC-MAC run happened"
)

#: ``metadata.bgc_mac_reason`` of a report whose run did not ask for BGC-MAC (decision 55, T455): the three ways to ask,
#: in the way of ``CHAMOIS_NOT_REQUESTED_REASON``. The web job has none: it never runs BGC-MAC.
#: ``metadata.bgc_mac_error`` of every record of a run that did not ask for BGC-MAC (T455): it starts ``skipped (``, the
#: producer's word for a tool the run did not run (the prefix the web reads as ``SKIPPED_PREFIX`` in
#: ``utils/serviceReasons.ts``, like ``skipped_reason()`` below); a reader tells it from a failure by that prefix, never
#: by the rest of the sentence.
BGC_MAC_NOT_REQUESTED_ERROR = "skipped (BGC-MAC is opt-in: --bgc-mac not given)"

#: The same key for a run given the accepted no-op ``--skip-bgc-mac`` (decision 55): the form BGC-MAC's records had before T455.
BGC_MAC_SKIPPED_REASON = "skipped (--skip-bgc-mac)"

BGC_MAC_NOT_REQUESTED_REASON = (
    "not requested (opt-in since decision 55: --bgc-mac / chemical_classification.bgc_mac.enabled: true; the web does not "
    "run it): no BGC-MAC run happened"
)

#: ``metadata.bgc_mac`` of a report (T455): ``requested`` for a run that asked for BGC-MAC, ``not_requested`` for the others.
BGC_MAC_REQUESTED = "requested"
BGC_MAC_NOT_REQUESTED = "not_requested"


def skipped_reason(service: str) -> str:
    """``metadata.<service>_error`` of a run that skipped the service (T141): the CLI flag and the
    config key that say so on the three execution paths."""
    return f"skipped (--skip-{service}, or {service}.enabled: false in the config)"


def service_miss(
    smiles: str | None,
    *,
    service: str,
    skipped: bool,
    withheld: bool,
    answered: bool,
    warnings_of: dict[str, dict[str, Any]],
) -> tuple[str | None, int | None]:
    """``(why, http_status)`` of a record that has no answer from ``service`` (T141), or ``(None, None)``.

    ``why`` is, in this order: ``skipped (...)`` when the run skipped the service; nothing for a
    structure the service was not asked about because it is partial (``metadata.withheld`` already
    holds that reason, and is not repeated), nor for a record the service answered; ``no predicted
    SMILES``; else the ``message`` of the report's warning for this SMILES (``warnings_of`` is
    :func:`warnings_by_smiles` of the service's warnings) and its ``http_status``. A SMILES with no
    warning, which the clients never produce, yields nothing: no reason is invented.
    """
    if skipped:
        return skipped_reason(service), None
    if withheld or answered:
        return None, None
    if not (smiles and smiles.strip()):
        return NO_SMILES_REASON, None
    warning = warnings_of.get(smiles.strip())
    if not warning:
        return None, None
    status = warning.get("http_status")
    return str(warning.get("message") or "").strip() or None, status if isinstance(status, int) else None


def warnings_by_smiles(warnings: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The entries of a service's ``*_warnings`` by their SMILES (the clients report each SMILES once)."""
    return {
        w["smiles"].strip(): w for w in warnings if isinstance(w.get("smiles"), str) and w["smiles"].strip()
    }


def setup_logger(log_file: Path | None = None) -> logging.Logger:
    """Configure the logger of Chemical Classification: stderr and ``log_file``, each record once (T119)."""
    return configure_step_logger(f"funsuite.{CHEMICAL_CLASSIFICATION}", step_title(CHEMICAL_CLASSIFICATION), log_file)


def mibig_class_of_hit(
    mibig_hit: dict[str, Any] | None, unread: str | None = None
) -> tuple[str | None, str | None]:
    """``(class, None)`` or ``(None, why there is none)`` for a BGC Mining MIBiG top hit (T106).

    The class is the hit's ``cluster_type``, unchanged: the fourth column of KnownClusterBlast's
    ``clusters.txt`` (antiSMASH's own record and ``mibig_blast.py``'s both carry it). It is a
    MIBiG *biosynthetic* class, and no table from it to ChemOnt or NPClassifier classes exists,
    so no mapping is written here. No other key of the hit is read (before T106 this looked for
    two keys no producer writes, so the field was ``null`` everywhere), and a hit without
    ``cluster_type`` yields no class: nothing is inferred from its accession or description.
    ``unread`` is why the hit could not be read at all (Chemical Structure input without a usable BGC Mining
    report); it is returned as the reason.

    Since T134 ``mibig_top_hit`` holds MIBiG hits only, so a BGC FunBGCeX matched to an entry of
    the FunBGCs database and that MIBiG never ranked has no hit (``no MIBiG hit``). A report
    written before T134 holds that entry in ``mibig_top_hit``; its ``FBGC#####`` / ``FPROT#####``
    accession says so, and the reason names it instead of calling it a MIBiG hit.

    Since T503 (board decision 56) a hit propagates a class only when it may name the BGC: a hit whose ``label_eligible`` is
    ``false`` (the consolidation's rule, ``consolidation.mibig_label``: a reference of too few genes, no core gene hit, too
    little of the BGC's core covered, too small a one-to-one share) gives no class, and the reason says which checks it
    failed. A hit that records no eligibility (a report written before T479, or one the rule could not assess) is read as it
    always was: nothing is inferred for it.
    """
    if unread:
        return None, unread
    if not mibig_hit:
        return None, "no MIBiG hit"
    refusal = label_refusal(mibig_hit)
    if refusal is not None:
        hit = f"{mibig_hit.get('accession') or 'unnamed'} ({mibig_hit.get('description') or 'no description'})"
        return None, (
            f"the MIBiG top hit {hit} may not name this BGC ({refusal}); it is kept as evidence and gives no class "
            "(board decision 56)"
        )
    cluster_type = mibig_hit.get("cluster_type")
    if isinstance(cluster_type, str) and cluster_type.strip():
        return cluster_type, None
    hit = f"{mibig_hit.get('accession') or 'unnamed'} ({mibig_hit.get('method') or 'no method'})"
    if is_funbgcs_accession(mibig_hit.get("accession")):
        return None, (
            f"the entry {hit} in mibig_top_hit is a FunBGCs-database entry (FunBGCeX's Similar BGC, "
            "stored there by a report written before T134), not a MIBiG hit; no class is inferred "
            "from it"
        )
    if cluster_type is None:
        return None, (
            f"the MIBiG hit {hit} carries no cluster_type; no class is inferred from its "
            "accession or description"
        )
    return None, f"the MIBiG hit {hit} has cluster_type {cluster_type!r}, not a non-empty string"


def rule_based_class(consensus_class: str | None) -> str | None:
    """Rewrite a BGC Mining consensus class into the MIBiG-style biosynthetic class vocabulary.

    This is a string rule over the antiSMASH-style consensus label only (``NRPS``,
    ``T1PKS``, ``HR-PKS``, ``Hybrid PKS-NRPS``, ``Terpene``, ``Indole`` ...). It never looks at
    monomers or SMILES, and it returns ``None`` for any class outside the five labels below
    instead of echoing the input back as a "class".
    """
    c_class = (consensus_class or "").upper().strip()
    if not c_class:
        return None
    if "NRPS" in c_class and "PKS" not in c_class:
        return "NRP"
    if "HYBRID" in c_class or ("PKS" in c_class and "NRPS" in c_class):
        return "Polyketide+NRP"
    if "PKS" in c_class or "POLYKETIDE" in c_class:
        return "Polyketide"
    if "TERPENE" in c_class:
        return "Terpene"
    if "INDOLE" in c_class or "ALKALOID" in c_class:
        return "Alkaloid"
    return None


@dataclass(frozen=True)
class ChemicalClassificationInput:
    """The report Chemical Classification reads (:meth:`ChemicalClassifier.read_input`)."""

    #: The JSON file that was read.
    source_json: Path
    #: The sample directory the output goes into and the BGC Mining / region files are looked up in.
    sample_dir: Path
    #: One dict per BGC (:meth:`ChemicalClassifier._record_inputs`).
    records: list[dict[str, Any]]
    #: ``True`` when the records come from a BGC Mining (``bgcs``) report, not a Chemical Structure one.
    from_bgc_mining: bool


class ChemicalClassifier:
    """Chemical Classification orchestrator: NPClassifier and ClassyFire answers plus MIBiG-hit and rule-based labels and,
    only when asked for (opt-in), the BGC-MAC secondary opinion and CHAMOIS."""

    def __init__(
        self,
        logger_instance: logging.Logger | None = None,
        timeout_min: float | None = None,
        cpus: int | None = None,
    ) -> None:
        """``timeout_min`` (``funsuite chemical-classification --timeout-min``; default
        ``TOOL_TIMEOUTS_MIN["chemical_classification"]``) bounds the BGC-MAC driver run (when asked for), the CHAMOIS run and the
        NP-Classifier driver run of each :meth:`process_sample`, each with its own budget (T88, T191). ``cpus``
        (``funsuite chemical-classification --cpus``; ``None``: every available CPU, T100) is the job's allocation: the
        BGC-MAC driver's torch/BLAS pools, the NP-Classifier driver's TensorFlow pools and CHAMOIS'
        ``--jobs`` run with that many threads."""
        self.logger = logger_instance or logger
        self.timeout_min = timeout_min
        self.cpus = cpus

    def classify_bgc(
        self,
        bgc_id: str,
        consensus_class: str,
        monomers: list[str] | None = None,
        mibig_hit: dict[str, Any] | None = None,
        smiles: str | None = None,
        cyclic_smiles: list[str] | None = None,
        raichu_details: dict[str, Any] | None = None,
        bgc_mac_prediction: str | None = None,
        bgc_mac_probabilities: dict[str, float] | None = None,
        bgc_mac_method: str | None = None,
        npclassifier: NPClassifierResult | None = None,
        classyfire: ClassyFireResult | None = None,
        chamois: ChamoisPrediction | None = None,
        chamois_requested: bool = False,
        chamois_error: str | None = None,
        bgc_mac_requested: bool = False,
        bgc_mac_error: str | None = None,
        mibig_hit_unread: str | None = None,
        structure_completeness: StructureCompleteness | None = None,
        withheld: dict[str, str] | None = None,
        classyfire_error: str | None = None,
        classyfire_http_status: int | None = None,
        npclassifier_error: str | None = None,
        structure_route: str | None = None,
        structure_source: str | None = None,
        structure_route_reason: RouteReason | None = None,
        structure_scope: str | None = None,
        structure_gene_scope: StructureGeneScope | None = None,
    ) -> ChemicalClassification:
        """Build the Chemical Classification record for one BGC.

        Six sources fill the record: the BGC-MAC prediction and the CHAMOIS prediction
        (``chamois``, from ``chamois.run_chamois_predict``) passed in by the caller, the
        chemical class of the BGC Mining MIBiG top hit, ``funsuite_rule_based_class`` from
        ``rule_based_class``, the NPClassifier answer for ``smiles`` (``npclassifier``,
        obtained by the caller from ``NPClassifierDriver``) and the ClassyFire answer for the
        same SMILES (``classyfire``, from ``ClassyFireClient``); each service answer is ``None``
        when there is no SMILES, the service was skipped or it failed. ``scaffold_family`` and
        ``confidence`` stay ``None`` and ``not_computed`` in ``metadata["provenance"]``.
        ``chamois_requested`` (whether the run asked for CHAMOIS, T101; opt-in) and ``chamois_error``
        (why a requested run gave this BGC no prediction) are written into ``metadata``, so the
        record alone tells "not requested" from "requested, no answer".
        ``bgc_mac_requested`` (whether the run asked for BGC-MAC, decision 55, T455; opt-in) and ``bgc_mac_error``
        (T429: why this BGC has no prediction; for a run that did not ask, a text that starts ``skipped (``) are written
        into ``metadata``, so the record alone tells "not requested" from "requested, no answer"; the error is written
        only when no prediction is given, so a record never holds both. A prediction gives the record its ``bgc_mac_role``
        (``secondary_opinion``), its ``bgc_mac_top_probability`` (the probability of the predicted class) and the
        measured-correctness note; BGC-MAC sets no class (nothing below reads the prediction).
        ``bgc_mac_method`` is the provenance label of the BGC-MAC values
        (``upstream:bgc-mac@zenodo-<record>``); it defaults to that label when a prediction
        is given and to ``not_computed`` otherwise. ``mibig_hit_unread`` is why the MIBiG hit
        could not be read at all (:func:`mibig_class_of_hit`); ``mibig_chemical_class`` is then
        ``None`` and ``metadata.mibig_chemical_class_reason`` holds that text.
        ``structure_completeness`` is the flag of ``smiles`` (T113) and ``withheld`` the
        ``{service: reason}`` of the services the caller did not ask because the structure is
        partial; both are written into the record (``metadata.withheld``), and a service answer
        for a partial structure is a caller error (``ValueError``).
        ``classyfire_error`` / ``npclassifier_error`` (:func:`service_miss`, T141) are why the
        record has no answer from that service, with the ``*_http_status`` of the failure when it
        had one; they are written into ``metadata`` only when the service gave no answer, so a
        record never holds both.
        ``structure_route``, ``structure_source`` and ``structure_route_reason`` (T230) are the Chemical Structure
        record's, written into the record as they are (``tool_scope.carried_route``): they change
        no value; ``withheld`` is where a route that holds no structure says so.
        ``structure_scope`` (T454) is the Chemical Structure record's too (:attr:`~funsuite_bgc_np.tool_scope.RouteCarry.scope`): ``core_scaffold`` says the NP-Classifier and ClassyFire
        classes are of the predicted core scaffold, not of the final metabolite; it changes no value.
        ``structure_gene_scope`` (T470, board decision 84) is the Chemical Structure record's ``metadata.gene_scope``, carried (:attr:`~funsuite_bgc_np.tool_scope.RouteCarry.gene_scope`): the genes the
        SMILES was made from. It is carried, not chosen (no option here), and it changes no value; BGC-MAC and CHAMOIS read the envelope's region GenBank whatever it says.
        """
        monomers = monomers or []
        if is_partial(structure_completeness) and (npclassifier is not None or classyfire is not None):
            raise ValueError(
                f"{bgc_id}: a service answer was passed for a partial structure "
                f"({structure_completeness.reason if structure_completeness else ''})"
            )
        is_cyclic = bool(cyclic_smiles) or (
            raichu_details is not None
            and raichu_details.get("cyclic_products_count", 0) > 0
        )

        # The MIBiG top hit's cluster_type, verbatim, or why there is none. Never filled from a rule.
        mibig_chem_class, mibig_class_reason = mibig_class_of_hit(mibig_hit, mibig_hit_unread)

        rule_class = rule_based_class(consensus_class)
        rule_method = CLASS_RULE_METHOD if rule_class else METHOD_NOT_COMPUTED
        if bgc_mac_method is None:
            bgc_mac_method = METHOD_BGC_MAC if bgc_mac_prediction else METHOD_NOT_COMPUTED
        answer_mismatch = npclassifier is not None and npclassifier.smiles != (smiles or "").strip()
        if answer_mismatch:
            raise ValueError(
                f"{bgc_id}: NPClassifier answer is for {npclassifier.smiles!r}, not for the "
                f"record's SMILES {smiles!r}"
            )
        np_method = npclassifier.method if npclassifier is not None else METHOD_NOT_COMPUTED
        cf_mismatch = classyfire is not None and classyfire.smiles != (smiles or "").strip()
        if cf_mismatch:
            raise ValueError(
                f"{bgc_id}: ClassyFire answer is for {classyfire.smiles!r}, not for the "
                f"record's SMILES {smiles!r}"
            )
        cf_method = classyfire.method if classyfire is not None else METHOD_NOT_COMPUTED
        # A prediction proves the run asked for CHAMOIS, whatever the caller passed (T101); the same for BGC-MAC (T455).
        chamois_requested = bool(chamois_requested) or chamois is not None
        bgc_mac_requested = bool(bgc_mac_requested) or bgc_mac_prediction is not None
        # The probability of the class BGC-MAC named: upstream's own `confidence` (`prob_dict[top_class]`), read from the
        # probabilities it returned and never recomputed; None when the caller passed no probabilities.
        bgc_mac_top_probability = (
            bgc_mac_probabilities.get(bgc_mac_prediction) if bgc_mac_prediction is not None and bgc_mac_probabilities else None
        )

        meta: dict[str, Any] = {
            "source": "ChemicalClassifier",
            "consensus_class": consensus_class,
            "monomer_count": len(monomers),
            "monomers": monomers,
            "chamois_requested": chamois_requested,
            "bgc_mac_requested": bgc_mac_requested,
            "provenance": {
                "classyfire": cf_method,
                "npclassifier": np_method,
                "scaffold_family": METHOD_NOT_COMPUTED,
                "funsuite_rule_based_class": rule_method,
                "bgc_mac": bgc_mac_method,
                "chamois": chamois.method if chamois is not None else METHOD_NOT_COMPUTED,
            },
        }
        if mibig_class_reason:
            meta["mibig_chemical_class_reason"] = mibig_class_reason
        if smiles:
            meta["predicted_structure_smiles"] = smiles
            meta["is_cyclic"] = is_cyclic
        if cyclic_smiles:
            meta["cyclic_smiles_count"] = len(cyclic_smiles)
        if raichu_details:
            meta["raichu_details"] = raichu_details
        if withheld:
            meta[WITHHELD_KEY] = dict(withheld)
        if chamois_requested and chamois is None and chamois_error:
            meta["chamois_error"] = chamois_error
        if bgc_mac_prediction is None and bgc_mac_error:
            meta["bgc_mac_error"] = bgc_mac_error
        for service, answer, error, status in (
            (CONSUMER_NPCLASSIFIER, npclassifier, npclassifier_error, None),
            (CONSUMER_CLASSYFIRE, classyfire, classyfire_error, classyfire_http_status),
        ):
            if answer is None and error:
                meta[f"{service}_error"] = error
                if status is not None:
                    meta[f"{service}_http_status"] = status
        if npclassifier is not None:
            # Verbatim upstream answer: the schema fields below are its "; "-joined scalar form.
            meta["npclassifier"] = npclassifier.to_dict()
        if classyfire is not None:
            # Verbatim service answer: every level with its chemont_id, classification_version,
            # the host that answered and whether it came from the cache.
            meta["classyfire"] = classyfire.to_dict()

        return ChemicalClassification(
            bgc_id=bgc_id,
            predicted_structure_smiles=smiles,
            structure_completeness=structure_completeness,
            structure_route=structure_route,
            structure_source=structure_source,
            structure_route_reason=structure_route_reason,
            structure_scope=structure_scope,
            structure_gene_scope=structure_gene_scope,
            # ChemOnt labels exactly as ClassyFire returned them (ids in metadata.classyfire).
            classyfire_kingdom=classyfire.label("kingdom") if classyfire else None,
            classyfire_superclass=classyfire.label("superclass") if classyfire else None,
            classyfire_class=classyfire.label("class") if classyfire else None,
            classyfire_subclass=classyfire.label("subclass") if classyfire else None,
            npclassifier_pathway=(
                NPClassifierResult.join(npclassifier.pathway_results) if npclassifier else None
            ),
            npclassifier_superclass=(
                NPClassifierResult.join(npclassifier.superclass_results) if npclassifier else None
            ),
            npclassifier_class=(
                NPClassifierResult.join(npclassifier.class_results) if npclassifier else None
            ),
            mibig_chemical_class=mibig_chem_class,
            funsuite_rule_based_class=rule_class,
            scaffold_family=None,
            confidence=None,
            bgc_mac_prediction=bgc_mac_prediction,
            bgc_mac_probabilities=bgc_mac_probabilities,
            bgc_mac_top_probability=bgc_mac_top_probability,
            bgc_mac_role=BGC_MAC_ROLE if bgc_mac_prediction is not None else None,
            bgc_mac_correctness_note=BGC_MAC_CORRECTNESS_NOTE if bgc_mac_prediction is not None else None,
            chamois=chamois,
            method=rule_method,
            metadata=meta,
        )

    @staticmethod
    def _find_bgc_genbank(
        sample_dir: Path,
        bgc_id: str,
        bgc: ConsolidatedBGC | None = None,
        no_record: str = "no consolidated record",
    ) -> RegionLookup:
        """The regional or sliced GenBank file of a BGC in the sample directory, or why none.

        1. With the BGC's consolidated record ``bgc``: ``consolidated/clusters/<bgc_id>.gbk``,
           the slice consolidation cut for it, when its DEFINITION names this BGC's id, scaffold
           and span (:func:`~funsuite_bgc_np.consolidation.genome_io.cluster_slice_mismatch`).
           Ids are renumbered on every consolidation, so a file of that name from an earlier run
           can describe another locus: it is never taken by its name, only by what it says, and
           the refusal (with its reason) is appended to the reason of a BGC left without a region.
        2. With ``bgc``: the antiSMASH region of ``antismash/`` its coordinates fall in (Step
           2's ``antismash_region_lookup``: the region its antiSMASH evidence names when that
           region's span overlaps the BGC, else the region of its scaffold that overlaps it the
           most).
        3. Without one (``no_record`` says why): the one file of ``antismash/`` whose name
           holds the id. A slice of ``clusters/`` cannot be checked without the record and is
           not used.

        A scaffold-wide glob is never used: its first match handed every BGC of a scaffold
        with several antiSMASH regions the scaffold's first region (6 of 30 BGCs of
        GCA_014839625.1 before T51; T51 made it refuse several matches, T102 removed it).
        """
        slice_file = locate(sample_dir, CLUSTER_SLICES_DIR / f"{bgc_id}.gbk")
        slice_note = ""
        if slice_file.is_file():
            shown = f"{CLUSTER_SLICES_DIR.as_posix()}/{slice_file.name}"
            if bgc is None:
                slice_note = f"; {shown} cannot be checked without the BGC's consolidated record"
            else:
                mismatch = cluster_slice_mismatch(slice_file, bgc_id, bgc.scaffold, bgc.max_start, bgc.max_end)
                if mismatch is None:
                    return slice_file, None
                slice_note = f"; {shown} is not this BGC's region: {mismatch}"

        if bgc is not None:
            region, reason = antismash_region_lookup(bgc, locate(sample_dir, "antismash"))
            if region is not None:
                return region, None
            return None, f"no region GenBank file located by its coordinates: {reason}{slice_note}"

        as_dir = locate(sample_dir, "antismash")
        if as_dir.is_dir():
            matches = sorted(as_dir.glob(f"*{bgc_id}*.gbk"))
            if len(matches) == 1:
                return matches[0], None
        return None, (
            f"no region GenBank file: {no_record}, so its region cannot be located by its "
            f"coordinates, and no single file of antismash/ is named after it{slice_note}"
        )

    @staticmethod
    def _bgc_mining_entries(sample_dir: Path) -> tuple[dict[str, Any] | None, str | None]:
        """``({consolidated_id: entry}, None)`` of the sample's BGC Mining report, or ``(None, why not)``."""
        try:
            with open(locate(sample_dir, CONSOLIDATED_REPORT), encoding="utf-8") as fh:
                bgc_mining_data = json.load(fh)
            return {
                str(entry.get("consolidated_id")): entry
                for entry in bgc_mining_data.get("bgcs", [])
                if isinstance(entry, dict)
            }, None
        except FileNotFoundError:
            return None, f"no consolidated record ({CONSOLIDATED_REPORT} not found)"
        except (OSError, ValueError, AttributeError) as exc:
            return None, f"no consolidated record ({CONSOLIDATED_REPORT} is not readable: {exc})"

    @classmethod
    def _join_mibig_hits(cls, records: list[dict[str, Any]], sample_dir: Path) -> None:
        """Give each record of a Chemical Structure report its BGC Mining MIBiG top hit (T106).

        A Chemical Structure report holds no MIBiG field and names its BGCs only by id, so the hit is read from
        the sample's BGC Mining report by ``consolidated_id``, as :meth:`_consolidated_records` reads
        it for the region lookup. A record read from a consolidated report already carries its own
        hit and is left alone. A report that is absent or unreadable, or holds no entry for the
        BGC, is written into the record as ``mibig_hit_unread`` (the reason ``mibig_class_of_hit``
        returns and ``classify_bgc`` records), never a silent ``None``.
        """
        pending = [rec for rec in records if "consolidated" not in rec]
        if not pending:
            return
        entries, problem = cls._bgc_mining_entries(sample_dir)
        for rec in pending:
            if entries is None:
                rec["mibig_hit_unread"] = f"MIBiG hit not read: {problem}"
            elif rec["bgc_id"] not in entries:
                rec["mibig_hit_unread"] = (
                    f"MIBiG hit not read: no consolidated record for it in {CONSOLIDATED_REPORT}"
                )
            else:
                hit = entries[rec["bgc_id"]].get("mibig_top_hit")
                if hit is None or isinstance(hit, dict):
                    rec["mibig_hit"] = hit
                else:
                    rec["mibig_hit_unread"] = (
                        f"MIBiG hit not read: its mibig_top_hit in {CONSOLIDATED_REPORT} is not an object"
                    )

    @classmethod
    def _consolidated_records(
        cls, records: list[dict[str, Any]], sample_dir: Path
    ) -> list[ConsolidatedBGC | str]:
        """Each record's ``ConsolidatedBGC`` (scaffold, span, tool evidence), or why it has none.

        A record read from a consolidated report (with or without structures) carries its own
        entry; a Chemical Structure report names its BGCs only by id, so they are looked up in the sample's
        BGC Mining report (``consolidated/fungi_bgc_consolidated.json``). An entry that does not
        validate as a ``ConsolidatedBGC`` is a reason, not an error: only the region lookup
        needs it.
        """
        bgc_mining_entries: dict[str, Any] | None = None
        bgc_mining_problem: str | None = None
        if any("consolidated" not in rec for rec in records):
            bgc_mining_entries, bgc_mining_problem = cls._bgc_mining_entries(sample_dir)

        out: list[ConsolidatedBGC | str] = []
        for rec in records:
            if "consolidated" in rec:
                entry, source = rec["consolidated"], "its consolidated record"
            elif bgc_mining_entries is None:
                out.append(str(bgc_mining_problem))
                continue
            else:
                entry, source = bgc_mining_entries.get(rec["bgc_id"]), f"its record in {CONSOLIDATED_REPORT}"
                if entry is None:
                    out.append(f"no consolidated record for it in {CONSOLIDATED_REPORT}")
                    continue
            try:
                out.append(ConsolidatedBGC.model_validate(entry))
            except ValidationError as exc:
                first = exc.errors()[0]
                where = ".".join(str(part) for part in first["loc"])
                out.append(f"{source} is not a valid ConsolidatedBGC ({where}: {first['msg']})")
        return out

    def _locate_regions(self, records: list[dict[str, Any]], sample_dir: Path) -> list[RegionLookup]:
        """The region GenBank file of every record (:meth:`_find_bgc_genbank`), or why none.

        BGC-MAC and CHAMOIS read the same file for a BGC; each records a miss in its own
        warnings.
        """
        found: list[RegionLookup] = []
        for rec, bgc in zip(records, self._consolidated_records(records, sample_dir), strict=True):
            if isinstance(bgc, str):
                found.append(self._find_bgc_genbank(sample_dir, rec["bgc_id"], no_record=bgc))
            else:
                found.append(self._find_bgc_genbank(sample_dir, rec["bgc_id"], bgc))
        return found

    def _without_antismash_region(self, records: list[dict[str, Any]], sample_dir: Path, log: logging.Logger) -> list[bool]:
        """For each record, whether antiSMASH predicted no BGC at it (T631, T634): the BGCs CHAMOIS and BGC-MAC are not run for.

        ``True`` only on proof (:func:`~funsuite_bgc_np.chemical_structure.antismash_region_search`): the BGC has a consolidated record, no antiSMASH
        evidence, and no antiSMASH region of its scaffold overlaps its span (or the antiSMASH output holds none). A BGC with no consolidated record, one
        whose antiSMASH evidence names a region, or a region file that cannot be read is ``False``: it stays an eligible BGC whose miss is recorded
        with its reason, never a quiet skip. The slice consolidation cut for a BGC (``consolidated/clusters/<id>.gbk``) is no antiSMASH region: a BGC
        only f-BGM or FunBGCeX called has one and is skipped all the same (the lookup that finds the file BGC-MAC reads is :meth:`_locate_regions`).
        """
        antismash_dir = locate(sample_dir, "antismash")
        found: list[bool] = []
        for rec, bgc in zip(records, self._consolidated_records(records, sample_dir), strict=True):
            absent = False
            if not isinstance(bgc, str):
                search = antismash_region_search(bgc, antismash_dir)
                absent = search.antismash_predicted_nothing and search.region is None
                if absent:
                    log.info("%s: no antiSMASH region, so CHAMOIS and BGC-MAC are skipped for it: antiSMASH predicted no BGC here (%s)", rec["bgc_id"], search.reason)
            found.append(absent)
        return found

    @staticmethod
    def _mac_warning(bgc_id: str | None, message: str, log: logging.Logger) -> dict[str, Any]:
        """Log a BGC-MAC warning and return the record written into the report metadata."""
        log.warning("BGC-MAC: %s%s", f"{bgc_id}: " if bgc_id else "", message)
        return {"stage": "bgc-mac", "bgc_id": bgc_id, "message": message}

    def _run_bgc_mac_batch(
        self,
        records: list[dict[str, Any]],
        regions: list[RegionLookup],
        warnings: list[dict[str, Any]],
        log: logging.Logger,
        esm_batching: dict[int, str] | None = None,
        no_antismash_region: Sequence[bool] | None = None,
    ) -> dict[int, tuple[str, dict[str, float] | None, str]]:
        """BGC-MAC ``{record index: (top_class, probabilities, method)}`` for the whole sample.

        Every region GenBank file found (``regions``, from :meth:`_locate_regions`) goes to one
        run of the batch driver in ``funsuite-bgc-mac-map`` (``bgc_mac_map.run_bgc_mac_map_batch``),
        so the ensemble is loaded once and the proteins of every region are embedded together by
        upstream's ``generate_embedding`` (T132); a region located for several BGCs (an
        antiSMASH region and a FunBGCeX BGC inside it) is scored once and its answer given to
        each. A record is left out, and the reason appended to ``warnings`` (and logged at
        WARNING level), when the host is not ready, no regional GenBank file was located, the
        driver fails, upstream raises or upstream cannot score the cluster; nothing is swallowed.
        ``esm_batching`` receives ``{record index: "length-sorted"}`` for every BGC whose proteins
        the driver sorted by length, to bound the memory of upstream's embedding calls (T112,
        T132); a region embedded with upstream's own batches adds nothing. A BGC flagged in ``no_antismash_region`` (T634: antiSMASH predicted none
        there) is not eligible: it is left out with no warning, its record says why (:data:`BGC_MAC_NO_ANTISMASH_REGION_REASON`).
        """
        from .bgc_mac_map import (
            BgcMacMapDriverError,
            check_bgc_mac_map_assets,
            run_bgc_mac_map_batch,
        )

        # The CLI, web and Snakemake gates fail loudly before this point when BGC-MAC is not
        # ready; here a host that is not ready is recorded in the report, never skipped silently.
        health = check_bgc_mac_map_assets()
        if not health["ready"]:
            warnings.append(
                self._mac_warning(None, "BGC-MAC not run: " + "; ".join(health["errors"]), log)
            )
            return {}
        # One driver job per distinct file, keyed by the index of its first record.
        jobs: dict[str, Path] = {}
        job_of: dict[int, str] = {}
        job_of_file: dict[Path, str] = {}
        for index, (rec, (gbk_file, reason)) in enumerate(zip(records, regions, strict=True)):
            if no_antismash_region is not None and no_antismash_region[index]:
                continue
            if gbk_file is None:
                warnings.append(self._mac_warning(rec["bgc_id"], str(reason), log))
                continue
            key = job_of_file.setdefault(gbk_file, str(index))
            jobs[key] = gbk_file
            job_of[index] = key
        if not jobs:
            return {}
        try:
            answer = run_bgc_mac_map_batch(
                mac_jobs=jobs,
                log=log,
                time_limit=TimeLimit.start("chemical_classification", self.timeout_min, tool="BGC-MAC (Chemical Classification, funsuite chemical-classification)"),
                threads=self.cpus,
            )
        except BgcMacMapDriverError as exc:
            warnings.append(self._mac_warning(None, f"BGC-MAC driver failed: {exc}", log))
            return {}
        results: dict[int, tuple[str, dict[str, float] | None, str]] = {}
        for index, key in job_of.items():
            gbk_file = jobs[key]
            bgc_id = records[index]["bgc_id"]
            entry = answer["mac"][key]
            if "error" in entry:
                warnings.append(
                    self._mac_warning(
                        bgc_id, f"upstream BGC-MAC failed on {gbk_file.name}: {entry['error']}", log
                    )
                )
                continue
            res = entry["result"]
            for message in res.get("warnings", []):
                warnings.append(self._mac_warning(bgc_id, message, log))
            if res.get("top_class") is None:
                continue
            log.info(
                "BGC-MAC classified %s as %s (%s) from %s",
                bgc_id, res["top_class"], res.get("confidence"), gbk_file.name,
            )
            results[index] = (
                res["top_class"],
                res.get("probabilities"),
                res.get("method", METHOD_BGC_MAC),
            )
            if esm_batching is not None and res.get("esm_batching") == ESM_BATCHING_LENGTH_SORTED:
                esm_batching[index] = ESM_BATCHING_LENGTH_SORTED
        return results

    @staticmethod
    def _chamois_warning(bgc_id: str | None, message: str, log: logging.Logger) -> dict[str, Any]:
        """Log a CHAMOIS warning and return the record written into the report metadata."""
        log.warning("CHAMOIS: %s%s", f"{bgc_id}: " if bgc_id else "", message)
        return {"stage": "chamois", "bgc_id": bgc_id, "message": message}

    def _run_chamois_batch(
        self,
        records: list[dict[str, Any]],
        regions: list[RegionLookup],
        workdir: Path,
        warnings: list[dict[str, Any]],
        log: logging.Logger,
        log_file: Path | None = None,
        no_antismash_region: Sequence[bool] | None = None,
    ) -> tuple[dict[int, ChamoisPrediction], dict[str, Any] | None]:
        """CHAMOIS ``({record index: prediction}, run summary)`` for the whole sample.

        The region GenBank record of every BGC (``regions``, from :meth:`_locate_regions`, the
        files BGC-MAC reads) goes to one ``chamois predict --cds`` run in ``funsuite-chamois``
        (``chamois.run_chamois_predict``), its files kept in ``workdir``. A region file located
        for several BGCs (an antiSMASH region and a FunBGCeX BGC inside it) is read, staged and
        predicted once, under the key of the first BGC that uses it, and its prediction is given
        to each of them (a copy per BGC: the results are identical to a run per BGC, minus the
        repeated staging). A BGC is left out, and the reason appended to ``warnings`` (and logged
        at WARNING level), when the host is not ready, no region GenBank file was located, the
        file does not hold exactly one readable record, a CDS lacks its ``/translation``, the run
        fails or its output has no row for the record; nothing is swallowed. A BGC flagged in
        ``no_antismash_region`` (T631: antiSMASH predicted none there) is not eligible: it is left
        out with no warning, its record says why (:data:`CHAMOIS_NO_ANTISMASH_REGION_REASON`).
        """
        from .chamois import (
            ChamoisError,
            ChamoisInput,
            check_chamois_health,
            read_genbank_records,
            record_input_problem,
            run_chamois_predict,
        )

        # The CLI and Snakemake gates fail loudly before this point when CHAMOIS is not ready;
        # here a host that is not ready is recorded in the report, never skipped silently.
        health = check_chamois_health()
        if not health["ready"]:
            warnings.append(
                self._chamois_warning(None, "CHAMOIS not run: " + "; ".join(health["errors"]), log)
            )
            return {}, None
        inputs: list[ChamoisInput] = []
        # One staged record per distinct region file: key -> every BGC index that reads it.
        indices_of: dict[str, list[int]] = {}
        key_of_file: dict[Path, str] = {}
        # A file found unusable is judged once; each BGC that reads it still gets its own warning.
        problem_of_file: dict[Path, str] = {}
        for index, (rec, (gbk_file, reason)) in enumerate(zip(records, regions, strict=True)):
            bgc_id = rec["bgc_id"]
            if no_antismash_region is not None and no_antismash_region[index]:
                continue
            if gbk_file is None:
                warnings.append(self._chamois_warning(bgc_id, str(reason), log))
                continue
            file_id = gbk_file.resolve()
            if file_id in key_of_file:
                indices_of[key_of_file[file_id]].append(index)
                continue
            if file_id in problem_of_file:
                warnings.append(self._chamois_warning(bgc_id, problem_of_file[file_id], log))
                continue
            try:
                gbk_records = read_genbank_records(gbk_file)
            except (OSError, ValueError) as exc:
                problem_of_file[file_id] = f"{gbk_file.name} is not readable GenBank: {exc}"
                warnings.append(self._chamois_warning(bgc_id, problem_of_file[file_id], log))
                continue
            if len(gbk_records) != 1:
                problem_of_file[file_id] = (
                    f"{gbk_file.name} holds {len(gbk_records)} records; CHAMOIS predicts one BGC "
                    "per record, so the region of this BGC is ambiguous"
                )
                warnings.append(self._chamois_warning(bgc_id, problem_of_file[file_id], log))
                continue
            problem = record_input_problem(gbk_records[0])
            if problem:
                problem_of_file[file_id] = f"{gbk_file.name}: {problem}"
                warnings.append(self._chamois_warning(bgc_id, problem_of_file[file_id], log))
                continue
            key = f"bgc{index + 1:05d}"
            key_of_file[file_id] = key
            indices_of[key] = [index]
            inputs.append(ChamoisInput(key=key, genbank_file=gbk_file, record=gbk_records[0]))
        if not inputs:
            return {}, None
        shared = sum(len(indices) - 1 for indices in indices_of.values())
        if shared:
            log.info(
                "CHAMOIS: %d region file(s) serve %d BGC(s); each shared region is staged and "
                "predicted once", len(inputs), len(inputs) + shared,
            )
        try:
            run = run_chamois_predict(
                inputs,
                workdir,
                log_file=log_file,
                jobs=self.cpus,
                time_limit=TimeLimit.start("chemical_classification", self.timeout_min, tool="CHAMOIS (Chemical Classification, funsuite chemical-classification)"),
            )
        except ChamoisError as exc:
            warnings.append(self._chamois_warning(None, f"CHAMOIS run failed: {exc}", log))
            return {}, None
        for key, reason in run.failures.items():
            for index in indices_of[key]:
                warnings.append(self._chamois_warning(records[index]["bgc_id"], reason, log))
        results: dict[int, ChamoisPrediction] = {}
        for key, prediction in run.predictions.items():
            for index in indices_of[key]:
                results[index] = prediction.model_copy(deep=True)
                log.info(
                    "CHAMOIS predicted %d ChemOnt class(es) at probability >= %s for %s (%s)",
                    len(prediction.classes), prediction.probability_threshold, records[index]["bgc_id"], prediction.genbank_file,
                )
        return results, run.summary()

    @staticmethod
    def _record_inputs(raw_data: Any, source_json: Path) -> list[dict[str, Any]]:
        """Per-BGC inputs of ``classify_bgc`` from a Chemical Structure report or a BGC Mining consolidated report.

        A document of another shape raises :class:`~funsuite_bgc_np.step_reports.ReportInputError`.
        """
        records: list[dict[str, Any]] = []
        kind = require_object_list(
            raw_data,
            ("predictions", "bgcs"),
            source_json,
            reports="a Chemical Structure report with a `predictions` list or a BGC Mining report with a `bgcs` list",
        )
        if kind == "predictions":
            # Case 1: Chemical Structure structure report.
            for pred in raw_data["predictions"]:
                records.append(
                    {
                        "bgc_id": pred.get("bgc_id", "unknown"),
                        "consensus_class": pred.get("consensus_class", "Unknown"),
                        "monomers": pred.get("predicted_monomer_sequence", []),
                        # A Chemical Structure report has no MIBiG field: process_sample joins the hit from
                        # the BGC Mining report (_join_mibig_hits).
                        "mibig_hit": None,
                        "smiles": pred.get("predicted_structure_smiles"),
                        "cyclic_smiles": pred.get("predicted_structure_cyclic_smiles", []),
                        "raichu_details": pred.get("raichu_details", {}),
                        "structure_completeness": pred.get("structure_completeness"),
                        "route": carried_route(pred),
                    }
                )
        else:
            # Case 2: BGC Mining consolidated report (optionally augmented with structures).
            for bgc in raw_data["bgcs"]:
                struct_pred = bgc.get("structure_prediction") or {}
                records.append(
                    {
                        "bgc_id": bgc.get("consolidated_id") or bgc.get("bgc_id", "unknown"),
                        "consensus_class": bgc.get("consensus_class", "Unknown"),
                        "monomers": struct_pred.get("predicted_monomer_sequence", []),
                        "mibig_hit": bgc.get("mibig_top_hit"),
                        "smiles": struct_pred.get("predicted_structure_smiles"),
                        "cyclic_smiles": struct_pred.get("predicted_structure_cyclic_smiles", []),
                        "raichu_details": struct_pred.get("raichu_details", {}),
                        "structure_completeness": struct_pred.get("structure_completeness"),
                        "route": carried_route(struct_pred),
                        # Its coordinates and tool evidence locate its region GenBank.
                        "consolidated": bgc,
                    }
                )
        return records

    @classmethod
    def read_input(cls, input_path: Path) -> ChemicalClassificationInput:
        """Find and read the report of a sample directory or a JSON file (T136).

        A directory gives ``chemical_structure/chemical_structure.json``, else
        ``chemical_structure/fungi_bgc_consolidated_with_structures.json``, else
        ``consolidated/fungi_bgc_consolidated.json``. A missing report, an unreadable file and a
        document that is not a Chemical Structure or BGC Mining report raise
        :class:`~funsuite_bgc_np.step_reports.ReportInputError`, each naming the file or
        directory (and, for a missing report, the command that writes it). A tree written before the five-step
        renumbering (its structure report under the old name only) raises
        :class:`~funsuite_bgc_np.step_reports.PreFiveStepTreeError` (T252). Nothing is written.
        """
        in_p = Path(input_path).expanduser().resolve()
        if in_p.is_dir():
            sample_dir = in_p
            require_five_step_layout(sample_dir, (CHEMICAL_STRUCTURE,))
            source_json = first_report(
                sample_dir,
                (CHEMICAL_STRUCTURE_REPORT, BGC_MINING_WITH_STRUCTURES_REPORT, BGC_MINING_REPORT),
                next_command=(
                    f"Run `funsuite chemical-structure {sample_dir}` first (Chemical Structure writes the report Chemical Classification reads; "
                    f"its own input, {BGC_MINING_REPORT.as_posix()}, is written by `funsuite bgc-mining` or `funsuite consolidate`)."
                ),
            )
        else:
            source_json = in_p
            sample_dir = sample_dir_of_report(in_p)
            # The tree the file sits in, whatever its directory is called: an old report named on the command line is
            # refused like an old tree, never read (T252).
            for tree in dict.fromkeys((sample_dir, in_p.parent.parent)):
                require_five_step_layout(tree, (CHEMICAL_STRUCTURE,))
        raw_data = read_report(source_json)
        records = cls._record_inputs(raw_data, source_json)
        # `_record_inputs` prefers a `predictions` list and otherwise reads `bgcs`.
        return ChemicalClassificationInput(source_json, sample_dir, records, from_bgc_mining=not isinstance(raw_data.get("predictions"), list))

    def process_sample(
        self,
        input_path: Path,
        output_path: Path | None = None,
        output_tsv: Path | None = None,
        log_file: Path | None = None,
        bgc_mac: bool = False,
        skip_bgc_mac: bool = False,
        skip_npclassifier: bool = False,
        npclassifier_driver: NPClassifierDriver | None = None,
        skip_classyfire: bool = False,
        classyfire_client: ClassyFireClient | None = None,
        chamois: bool = False,
    ) -> ChemicalClassificationReport:
        """Process a sample results directory or JSON file through Chemical Classification.

        ``bgc_mac`` (opt-in, off by default; decision 55, T455) runs BGC-MAC, one batch-driver run over the distinct
        region GenBank files of the sample, and logs its measured correctness
        (:data:`~funsuite_bgc_np.bgc_mac_map.BGC_MAC_CORRECTNESS_NOTE`); its answer is a secondary opinion that sets no
        class. Left out, no BGC-MAC run happens, every ``bgc_mac_*`` field stays ``None``, the report says
        ``metadata.bgc_mac = "not_requested"`` and every record's ``metadata.bgc_mac_error`` starts ``skipped (``.
        ``skip_bgc_mac`` is the accepted no-op of ``--skip-bgc-mac`` (BGC-MAC is off unless ``bgc_mac=True``): it only
        changes that error to ``skipped (--skip-bgc-mac)``, and with ``bgc_mac=True`` it is a ``ValueError``.
        ``chamois`` (opt-in, off by default; decision 15, T101) runs CHAMOIS, one run over the
        distinct region GenBank files of the sample, its staged input, HDF5 output and JSON
        export kept in ``chamois/`` next to the JSON report; left out, no CHAMOIS run happens and
        the report says "not requested" (``metadata.chamois_skipped``, ``metadata.chamois_reason``).
        ``npclassifier_driver`` defaults to an :class:`NPClassifierDriver` on the
        ``funsuite-npclassifier`` environment (``FUNSUITE_NPCLASSIFIER_ENV``) with this
        orchestrator's ``cpus`` and ``timeout_min`` (T191); ``classyfire_client`` defaults to a
        client on the Fiehn mirror plus the Wishart origin (``ClassyFireConfig()``); pass a client
        built from ``config/config.yaml`` or the CLI flags to change hosts, timeouts, retries,
        request rate or cache directory. ``skip_npclassifier`` makes no NP-Classifier run and
        ``skip_classyfire`` no request to that service at all (offline hosts).

        Raises :class:`~funsuite_bgc_np.step_reports.ReportInputError` (before anything is
        written) when the sample has no report, the file is not JSON or it is not a report.
        """
        if bgc_mac and skip_bgc_mac:
            raise ValueError("bgc_mac=True and skip_bgc_mac=True contradict each other: BGC-MAC is opt-in (decision 55)")
        log = setup_logger(log_file)
        step_input = self.read_input(input_path)
        source_json, sample_dir, records = step_input.source_json, step_input.sample_dir, step_input.records

        sample_id = sample_dir.name
        out_dir = write_path(sample_dir, CHEMICAL_CLASSIFICATION_DIR)
        out_dir.mkdir(parents=True, exist_ok=True)

        out_json = output_path or write_path(sample_dir, CHEMICAL_CLASSIFICATION_REPORT)
        out_tsv = output_tsv or out_dir / "chemical_classification.tsv"

        log.info("Executing %s for sample: %s", step_title(CHEMICAL_CLASSIFICATION), sample_id)
        log.info("Reading input data from: %s", source_json)
        if step_input.from_bgc_mining and not locate(sample_dir, CHEMICAL_STRUCTURE_REPORT).is_file():
            # A BGC Mining report with no Chemical Structure report beside it (T136): the run goes on, and says so.
            with_structure = sum(1 for rec in records if rec.get("smiles"))
            log.warning(
                "Chemical Classification read %s, a BGC Mining report: %s is missing (run `funsuite chemical-structure %s` to write it). "
                "%d of %d BGC(s) carry a predicted structure in it; the NPClassifier and ClassyFire fields "
                "(they classify a structure) stay null for the other %d. The MIBiG-hit class, the "
                "FunSuite rule class (and BGC-MAC, when asked for) do not need one.",
                source_json, locate(sample_dir, CHEMICAL_STRUCTURE_REPORT).as_posix(), sample_dir,
                with_structure, len(records), len(records) - with_structure,
            )

        self._join_mibig_hits(records, sample_dir)

        # The join of Chemical Structure and BGC Annotate (T602, board decision 68 D-C1): this step runs on the structure of record. A BGC whose structure of record is
        # curated keeps its predicted scaffold as a benchmark: NP-Classifier (local) still reads it, and it is never sent to ClassyFire, an external service.
        join = ensure_join(sample_dir, log=log)
        join_of = {e.bgc_id: e for e in join.entries} if join is not None else {}
        # The curated compounds (T603, decision 68 D-C5): each is classified on its own. A curated compound is a known, published compound, so it MAY go to ClassyFire (the predicted scaffold of a
        # curated BGC may not); a fragment (a wildcard atom, T113) is listed and never scored.
        curated_flags: dict[str, StructureCompleteness | None] = {}
        for entry in join_of.values():
            for cs in entry.curated_structures:
                if cs.smiles not in curated_flags:
                    curated_flags[cs.smiles] = completeness_from_record(None, cs.smiles) if not (skip_npclassifier and skip_classyfire) else None
        curated_whole = [smi for smi, flag in curated_flags.items() if reaches_compound_tools(smi, flag)]

        # The region GenBank file of each BGC, located by its coordinates (T102); BGC-MAC and
        # CHAMOIS read the same file.
        regions: list[RegionLookup] = (
            self._locate_regions(records, sample_dir) if bgc_mac or chamois else [(None, None)] * len(records)
        )
        # A BGC antiSMASH did not predict is not one BGC-MAC or CHAMOIS reads (T631 for CHAMOIS, T634 for BGC-MAC, board decisions 73 and 74): not run
        # for it, no warning, its record says why. One flag per BGC serves both tools.
        no_antismash_region: list[bool] = [False] * len(records)
        if bgc_mac or chamois:
            no_antismash_region = self._without_antismash_region(records, sample_dir, log)

        # BGC-MAC (upstream EvoCatalysis code, T43), opt-in since decision 55 (T455): one driver run in
        # funsuite-bgc-mac-map for every region of the sample (T85); every miss is recorded, never skipped silently.
        mac_warnings: list[dict[str, Any]] = []
        mac_esm_batching: dict[int, str] = {}
        mac_results: dict[int, tuple[str, dict[str, float] | None, str]] = {}
        # True when BGC-MAC was asked for and not started: no BGC of the sample has an antiSMASH region (T634).
        mac_not_started = False
        if not bgc_mac:
            log.info("BGC-MAC not requested (pass --bgc-mac to run it); every bgc_mac block stays null")
        else:
            log.info("BGC-MAC requested (opt-in, a secondary opinion that sets no class). %s", BGC_MAC_CORRECTNESS_NOTE)
            if not records or all(no_antismash_region):  # no BGC at all (T823: a sample no detector called a BGC on) is the same case: nothing for BGC-MAC to read
                mac_not_started = True
                log.info("BGC-MAC requested but not started: %s", BGC_MAC_NO_ANTISMASH_REGION_SAMPLE_REASON)
            else:
                if any(no_antismash_region):
                    log.info(
                        "BGC-MAC: %d of %d BGC(s) have no antiSMASH region and are skipped",
                        sum(no_antismash_region), len(records),
                    )
                mac_results = self._run_bgc_mac_batch(records, regions, mac_warnings, log, mac_esm_batching, no_antismash_region)

        # CHAMOIS (T51), opt-in (T101): one `chamois predict --cds` run in funsuite-chamois for
        # every distinct region of the sample; ChemOnt classes from the genes, beside (never into)
        # ClassyFire's fields.
        chamois_warnings: list[dict[str, Any]] = []
        chamois_results: dict[int, ChamoisPrediction] = {}
        chamois_run: dict[str, Any] | None = None
        # A BGC antiSMASH did not predict is not one CHAMOIS reads (T631, board decision 73): not run for it, no warning, its record says why.
        chamois_no_region: list[bool] = no_antismash_region if chamois else [False] * len(records)
        # True when CHAMOIS was asked for and not started: no BGC of the sample has an antiSMASH region (T631).
        chamois_not_started = False
        if not chamois:
            log.info("CHAMOIS not requested (pass --chamois to run it); every chamois block stays null")
        else:
            if not records or all(chamois_no_region):  # no BGC at all (T823) is the same case: nothing for CHAMOIS to read
                chamois_not_started = True
                log.info("CHAMOIS requested but not started: %s", CHAMOIS_NO_ANTISMASH_REGION_SAMPLE_REASON)
            else:
                if any(chamois_no_region):
                    log.info(
                        "CHAMOIS: %d of %d BGC(s) have no antiSMASH region and are skipped",
                        sum(chamois_no_region), len(records),
                    )
                chamois_results, chamois_run = self._run_chamois_batch(
                    records, regions, Path(out_json).parent / "chamois", chamois_warnings, log, log_file, chamois_no_region
                )

        # NP-Classifier (T38, T191): upstream's classifier on every unique Chemical Structure SMILES, one
        # driver process of funsuite-npclassifier. A failed or skipped call leaves the
        # npclassifier_* fields None; the reason is recorded, never hidden.
        np_results: dict[str, NPClassifierResult] = {}
        np_warnings: list[dict[str, Any]] = []
        np_driver: NPClassifierDriver | None = None

        # Partial structures (T113): a SMILES with a wildcard atom is a fragment and is sent to no
        # service. The flag Chemical Structure wrote is honoured; a record without it, or with "complete", is
        # checked here against its SMILES (so an older report is never scored retroactively). The
        # check is only needed when a service would be asked.
        check_structures = not (skip_npclassifier and skip_classyfire)
        for rec in records:
            rec["structure_completeness"] = (
                completeness_from_record(rec.get("structure_completeness"), rec.get("smiles"))
                if check_structures
                else flag_as_written(rec.get("structure_completeness"))
            )
        partial_smiles = {
            rec["smiles"].strip() for rec in records if rec.get("smiles") and is_partial(rec["structure_completeness"])
        }
        route_counts: dict[str, int] = {}
        for rec in records:
            key = rec["route"].count_key()
            route_counts[key] = route_counts.get(key, 0) + 1
        if partial_smiles and check_structures:
            log.info(
                "%d BGC(s) have a partial structure (a wildcard atom: an unassigned module): their "
                "SMILES is kept, but it is given to neither NPClassifier nor ClassyFire",
                sum(1 for r in records if is_partial(r["structure_completeness"])),
            )
        unique_smiles = list(
            dict.fromkeys(
                r["smiles"] for r in records if reaches_compound_tools(r.get("smiles"), r["structure_completeness"])
            )
        )
        # ClassyFire is an external service (T602): the predicted scaffold of a BGC whose structure of record is curated is not sent to it
        superseded = {bgc_id for bgc_id, entry in join_of.items() if entry.superseded_by_curated}
        classyfire_smiles = list(
            dict.fromkeys(
                [
                    *(
                        r["smiles"]
                        for r in records
                        if reaches_compound_tools(r.get("smiles"), r["structure_completeness"]) and r["bgc_id"] not in superseded
                    ),
                    *curated_whole,
                ]
            )
        )
        # NP-Classifier is local: it also reads the superseded predictions (the benchmark) and the curated compounds
        unique_smiles = list(dict.fromkeys([*unique_smiles, *curated_whole]))
        if superseded:
            log.info(
                "%d BGC(s) have a curated structure of record: their predicted scaffold is classified locally (NP-Classifier) for the benchmark only and is not sent to ClassyFire (board decision 68 D-C1); "
                "%d curated compound(s) with a whole structure are classified (a curated compound is a known, published compound: it may be sent to ClassyFire)",
                len(superseded), len(curated_whole),
            )
        if skip_npclassifier:
            log.info("NPClassifier skipped (--skip-npclassifier); npclassifier_* fields stay null")
        elif not unique_smiles:
            log.info(
                "NPClassifier not called: no whole predicted SMILES in %s (%d partial structure(s) withheld)",
                source_json.name, len(partial_smiles),
            )
        else:
            np_driver = npclassifier_driver or NPClassifierDriver(
                threads=self.cpus,
                time_limit=TimeLimit.start("chemical_classification", self.timeout_min, tool="NP-Classifier (Chemical Classification, funsuite chemical-classification)"),
                log=log,
            )
            log.info(
                "NPClassifier: classifying %d unique SMILES locally (upstream %s, models %s)",
                len(unique_smiles), NPCLASSIFIER_PINNED_SHA[:12], NPCLASSIFIER_MODEL_RECORD,
            )
            np_results, np_warnings = np_driver.classify_many(unique_smiles)
            log.info(
                "NPClassifier: %d classified, %d failed, %d driver run(s)",
                len(np_results), len(np_warnings), np_driver.runs,
            )

        # ClassyFire (T39): RDKit InChIKey per unique SMILES, entity lookup on the mirror then the
        # origin, query submission on a miss; cached on disk. A missing or failed answer leaves the
        # classyfire_* fields None with the reason recorded, never hidden.
        cf_results: dict[str, ClassyFireResult] = {}
        cf_warnings: list[dict[str, Any]] = []
        cf_client: ClassyFireClient | None = None
        if skip_classyfire:
            log.info("ClassyFire skipped (--skip-classyfire); classyfire_* fields stay null")
        elif not classyfire_smiles:
            log.info(
                "ClassyFire not called: no whole predicted SMILES in %s (%d partial structure(s) withheld, %d BGC(s) with a curated structure of record)",
                source_json.name, len(partial_smiles), len(superseded),
            )
        else:
            cf_client = classyfire_client or ClassyFireClient(ClassyFireConfig())
            log.info(
                "ClassyFire: looking up %d unique SMILES on %s (query submission %s, cache %s)",
                len(classyfire_smiles), ", ".join(cf_client.config.hosts()),
                "on" if cf_client.config.submit_queries else "off", cf_client.config.cache_dir,
            )
            cf_results, cf_warnings = cf_client.classify_many(classyfire_smiles)
            log.info(
                "ClassyFire: %d classified, %d failed, %d request(s) sent, %d quer(y/ies) submitted, %d cache hit(s)",
                len(cf_results), len(cf_warnings), cf_client.requests_sent,
                cf_client.queries_submitted, cf_client.cache_hits,
            )

        # Why a requested run gave a BGC no prediction: its own warning, else the run-wide one
        # (host not ready, run failed), so each record can say it (T101).
        np_warning_of = warnings_by_smiles(np_warnings)
        cf_warning_of = warnings_by_smiles(cf_warnings)
        chamois_miss_of = {w["bgc_id"]: w["message"] for w in chamois_warnings if w["bgc_id"]}
        # Why a record has no BGC-MAC prediction (T429): the report's own warnings, per BGC and run-wide.
        mac_miss_of: dict[str, list[str]] = {}
        for w in mac_warnings:
            if w["bgc_id"]:
                mac_miss_of.setdefault(w["bgc_id"], []).append(w["message"])
        mac_run_wide = "; ".join(w["message"] for w in mac_warnings if not w["bgc_id"]) or None
        chamois_run_wide = "; ".join(w["message"] for w in chamois_warnings if not w["bgc_id"]) or None

        classifications: list[ChemicalClassification] = []
        for index, rec in enumerate(records):
            mac_pred, mac_probs, mac_method = mac_results.get(
                index, (None, None, METHOD_NOT_COMPUTED)
            )
            smiles = rec.get("smiles")
            completeness = rec["structure_completeness"]
            partial = is_partial(completeness)
            route = rec["route"]
            skipped = {CONSUMER_NPCLASSIFIER: skip_npclassifier, CONSUMER_CLASSYFIRE: skip_classyfire}
            withheld: dict[str, str] = {}
            if partial and completeness is not None and completeness.reason:
                for service in CHEMICAL_CLASSIFICATION_COMPOUND_TOOLS:
                    if not skipped[service]:
                        withheld[service] = completeness.reason
            # The route that holds no structure (T230): the same pattern, for a record with no SMILES.
            route_reason = route_withheld_reason(route.route, smiles)
            if route_reason:
                for service in CHEMICAL_CLASSIFICATION_COMPOUND_TOOLS:
                    if not skipped[service]:
                        withheld[service] = route_reason
            compound_input = reaches_compound_tools(smiles, completeness)
            curated_superseded = compound_input and rec["bgc_id"] in superseded
            if curated_superseded and not skip_classyfire:
                withheld[CONSUMER_CLASSYFIRE] = EXTERNAL_SERVICE_WITHHELD.format(basis=join_of[rec["bgc_id"]].structure_of_record.basis)
            if curated_superseded and not skip_npclassifier:
                withheld[CONSUMER_NPCLASSIFIER] = BENCHMARK_ONLY_WITHHELD.format(basis=join_of[rec["bgc_id"]].structure_of_record.basis)
            # The local answer for a superseded prediction is the benchmark's, never the BGC's class (T603)
            benchmark_np = np_results.get(smiles.strip()) if curated_superseded else None
            np_result = np_results.get(smiles.strip()) if compound_input and not curated_superseded else None
            cf_result = cf_results.get(smiles.strip()) if compound_input and not curated_superseded else None
            # Why a record has no answer from a service (T141); a withheld structure, partial or of a route
            # that holds none, keeps its reason in `withheld` alone.
            np_error, _ = service_miss(
                smiles, service=CONSUMER_NPCLASSIFIER, skipped=skip_npclassifier,
                withheld=partial or bool(route_reason) or curated_superseded, answered=np_result is not None, warnings_of=np_warning_of,
            )
            cf_error, cf_status = service_miss(
                smiles, service=CONSUMER_CLASSYFIRE, skipped=skip_classyfire,
                withheld=partial or bool(route_reason) or curated_superseded, answered=cf_result is not None, warnings_of=cf_warning_of,
            )
            if bgc_mac:
                # a BGC antiSMASH did not predict says so (T634), whatever the rest of the run did
                mac_error: str | None = (
                    BGC_MAC_NO_ANTISMASH_REGION_REASON
                    if no_antismash_region[index]
                    else "; ".join(mac_miss_of.get(rec["bgc_id"], [])) or mac_run_wide
                )
            else:
                mac_error = BGC_MAC_SKIPPED_REASON if skip_bgc_mac else BGC_MAC_NOT_REQUESTED_ERROR
            classification = self.classify_bgc(
                bgc_id=rec["bgc_id"],
                consensus_class=rec["consensus_class"],
                monomers=rec["monomers"],
                mibig_hit=rec.get("mibig_hit"),
                mibig_hit_unread=rec.get("mibig_hit_unread"),
                smiles=smiles,
                cyclic_smiles=rec["cyclic_smiles"],
                raichu_details=rec["raichu_details"],
                bgc_mac_prediction=mac_pred,
                bgc_mac_probabilities=mac_probs,
                bgc_mac_method=mac_method,
                npclassifier=np_result,
                classyfire=cf_result,
                chamois=chamois_results.get(index),
                chamois_requested=chamois,
                # a BGC antiSMASH did not predict says so (T631), whatever the rest of the run did
                chamois_error=(
                    CHAMOIS_NO_ANTISMASH_REGION_REASON
                    if chamois_no_region[index]
                    else chamois_miss_of.get(rec["bgc_id"]) or chamois_run_wide
                ),
                bgc_mac_requested=bgc_mac,
                bgc_mac_error=mac_error,
                structure_completeness=completeness,
                withheld=withheld,
                classyfire_error=cf_error,
                classyfire_http_status=cf_status,
                npclassifier_error=np_error,
                structure_route=route.route,
                structure_source=route.source,
                structure_route_reason=route.reason,
                structure_scope=route.scope,
                structure_gene_scope=route.gene_scope,
            )
            if bgc_mac or chamois:
                # The file BGC-MAC and CHAMOIS read for this BGC (null: none was located; the
                # reason is in their warnings).
                # (a BGC both tools skipped has no file that was read: T631, T634)
                region = None if no_antismash_region[index] else regions[index][0]
                classification.metadata["region_genbank_file"] = (
                    None
                    if region is None
                    else str(region.relative_to(sample_dir) if region.is_relative_to(sample_dir) else region)
                )
            if index in mac_esm_batching:
                # The sample's proteins were sorted by length to bound the memory of upstream's
                # generate_embedding (T112, T132): the values are upstream's up to float
                # rounding; say so in the record.
                classification.metadata["bgc_mac_esm_batching"] = mac_esm_batching[index]
            of_record = join_of.get(rec["bgc_id"])
            hit = rec.get("mibig_hit")
            kcb = hit.get("cluster_type") if isinstance(hit, dict) else None
            classification.kcb_cluster_type = kcb.strip() if isinstance(kcb, str) and kcb.strip() else None
            classification.metadata["mibig_chemical_class_source"] = "kcb_cluster_type" if classification.mibig_chemical_class else None
            if of_record is not None:
                # What the join said of this BGC (T602) and its consequences for the class (T603, board decision 68)
                classification.metadata["structure_of_record"] = {
                    "basis": of_record.structure_of_record.basis,
                    "record_id": of_record.structure_of_record.record_id,
                    "superseded_by_curated": of_record.superseded_by_curated,
                }
                donor = of_record.mibig_class
                if donor is not None:
                    # `mibig_chemical_class` is MIBiG's class of the S1/S2 donor; KnownClusterBlast's own cluster_type stays `kcb_cluster_type`
                    classification.mibig_chemical_class = "; ".join(donor.classes) or None
                    classification.metadata.pop("mibig_chemical_class_reason", None)
                    classification.metadata["mibig_chemical_class_source"] = "mibig_biosynthesis_classes" if donor.classes else None
                    if donor.classes:
                        classification.metadata["mibig_chemical_class_entry"] = donor.entry
                    else:
                        classification.metadata["mibig_chemical_class_reason"] = donor.reason
                if of_record.curated_structures:
                    compounds = []
                    for cs in of_record.curated_structures:
                        flag = curated_flags.get(cs.smiles)
                        cwhole = reaches_compound_tools(cs.smiles, flag)
                        cwithheld: dict[str, str] = {}
                        if not cwhole and flag is not None and flag.reason:
                            cwithheld = {service: flag.reason for service in CHEMICAL_CLASSIFICATION_COMPOUND_TOOLS if not skipped[service]}
                        c_np, c_cf = np_results.get(cs.smiles) if cwhole else None, cf_results.get(cs.smiles) if cwhole else None
                        np_err, _ = service_miss(cs.smiles, service=CONSUMER_NPCLASSIFIER, skipped=skip_npclassifier, withheld=not cwhole, answered=c_np is not None, warnings_of=np_warning_of)
                        cf_err, cf_stat = service_miss(cs.smiles, service=CONSUMER_CLASSYFIRE, skipped=skip_classyfire, withheld=not cwhole, answered=c_cf is not None, warnings_of=cf_warning_of)
                        compounds.append(
                            compound_record(
                                cs, completeness=flag, np_result=c_np, cf_result=c_cf, rule_class=classification.funsuite_rule_based_class,
                                withheld=cwithheld, np_error=np_err, cf_error=cf_err, cf_http_status=cf_stat,
                            )
                        )
                    classification.curated_compounds = compounds
                    classification.class_set = class_set_of(of_record.structure_of_record.basis, compounds)
                if of_record.superseded_by_curated and smiles and smiles.strip():
                    classification.predicted_benchmark = predicted_benchmark(smiles.strip(), completeness, benchmark_np, withheld, route.scope)
            classifications.append(classification)

        # A Chemical Structure input whose BGC Mining hit could not be read: one warning per BGC, as BGC-MAC does.
        mibig_warnings = [
            {"stage": "mibig-class", "bgc_id": rec["bgc_id"], "message": rec["mibig_hit_unread"]}
            for rec in records
            if rec.get("mibig_hit_unread")
        ]
        for warning in mibig_warnings:
            log.warning("MIBiG class: %s: %s", warning["bgc_id"], warning["message"])

        smiles_count = sum(
            1 for c in classifications if c.predicted_structure_smiles and not is_partial(c.structure_completeness)
        )
        np_classified = sum(1 for c in classifications if c.metadata.get("npclassifier"))
        cf_classified = sum(1 for c in classifications if c.metadata.get("classyfire"))
        # How many of those classes are of the compound without stereochemistry (T462): the service answered the flat entity.
        cf_stereo_free = sum(
            1 for c in classifications if (c.metadata.get("classyfire") or {}).get("matched_on") == MATCH_STEREO_FREE
        )

        report = ChemicalClassificationReport(
            sample_id=sample_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            total_classified_bgcs=len(classifications),
            classifications=classifications,
            classification_tsv_path=str(out_tsv),
            metadata={
                "source_file": str(source_json),
                "raichu_structures_classified": smiles_count,
                # BGCs whose SMILES has a wildcard atom (T113): kept, never sent to a service;
                # each record's metadata.withheld says which services were not asked.
                "structures_partial": sum(1 for c in classifications if is_partial(c.structure_completeness)),
                "npclassifier_withheld": sum(
                    1
                    for c in classifications
                    if is_partial(c.structure_completeness) and CONSUMER_NPCLASSIFIER in c.metadata.get(WITHHELD_KEY, {})
                ),
                "classyfire_withheld": sum(
                    1
                    for c in classifications
                    if is_partial(c.structure_completeness) and CONSUMER_CLASSYFIRE in c.metadata.get(WITHHELD_KEY, {})
                ),
                # The Chemical Structure route of each BGC as the input carried it (T230): a count per route, and
                # `not_recorded` for a Chemical Structure report written before the route existed. A route that holds
                # no structure withholds the compound-level services (`metadata.withheld`): the number
                # of records per service, apart from the partial structures counted above.
                "route_counts": route_counts,
                # The join of Chemical Structure and BGC Annotate (T602): whether it was made, the BGCs per structure-of-record basis and how many predicted scaffolds
                # were therefore not sent to ClassyFire (a curated BGC's prediction is a benchmark: board decision 68 D-C1).
                "curated_join": {
                    "made": join is not None,
                    "basis_counts": dict(join.counts) if join is not None else None,
                    "predicted_not_sent_to_classyfire": sum(1 for r in records if r["bgc_id"] in superseded and reaches_compound_tools(r.get("smiles"), r["structure_completeness"])),
                },
                # The curated compounds classified (T603): BGCs with curated compounds, compounds, and how many each tool answered
                "curated_compounds": {
                    "bgcs": sum(1 for c in classifications if c.curated_compounds),
                    "compounds": sum(len(c.curated_compounds or []) for c in classifications),
                    "npclassifier_answered": sum(1 for c in classifications for k in (c.curated_compounds or []) if k.metadata.get("npclassifier")),
                    "classyfire_answered": sum(1 for c in classifications for k in (c.curated_compounds or []) if k.metadata.get("classyfire")),
                    "class_disagreement": sum(1 for c in classifications if c.class_set is not None and c.class_set.class_disagreement),
                    "predicted_benchmarks": sum(1 for c in classifications if c.predicted_benchmark is not None),
                },
                "route_withheld": count_route_withheld(
                    (c.metadata.get(WITHHELD_KEY) for c in classifications), CHEMICAL_CLASSIFICATION_COMPOUND_TOOLS
                ),
                # BGCs whose MIBiG top hit carries a cluster_type (T106); each other record's
                # metadata.mibig_chemical_class_reason says why it has none.
                "mibig_chemical_class_classified": sum(1 for c in classifications if c.mibig_chemical_class),
                "mibig_chemical_class_warnings": mibig_warnings,
                # BGC-MAC is opt-in (decision 55, T455): `not_requested` for a run that did not ask for it, with the
                # way to ask in `bgc_mac_reason`; `requested` for one that did, with its role and measured
                # correctness. `bgc_mac_skipped` keeps its older meaning (BGC-MAC did not run because the run
                # did not ask for it).
                "bgc_mac": BGC_MAC_REQUESTED if bgc_mac else BGC_MAC_NOT_REQUESTED,
                "bgc_mac_reason": (
                    BGC_MAC_NO_ANTISMASH_REGION_SAMPLE_REASON if mac_not_started else None if bgc_mac else BGC_MAC_NOT_REQUESTED_REASON
                ),
                "bgc_mac_role": BGC_MAC_ROLE if bgc_mac else None,
                "bgc_mac_correctness_note": BGC_MAC_CORRECTNESS_NOTE if bgc_mac else None,
                "bgc_mac_method": METHOD_BGC_MAC if bgc_mac else METHOD_NOT_COMPUTED,
                "bgc_mac_classified": sum(1 for c in classifications if c.bgc_mac_prediction),
                # BGCs BGC-MAC was not run for because antiSMASH predicted no BGC there (T634): each record's `bgc_mac_error` says so. `bgc_mac_skipped` is
                # true when BGC-MAC did not run: the run did not ask for it, or it asked and no BGC has an antiSMASH region.
                "bgc_mac_no_antismash_region": sum(no_antismash_region) if bgc_mac else 0,
                "bgc_mac_skipped": not bgc_mac or mac_not_started,
                "bgc_mac_warnings": mac_warnings,
                "chamois": chamois_run,
                "chamois_classified": len(chamois_results),
                # BGCs CHAMOIS was not run for because antiSMASH predicted no BGC there (T631): each record's `chamois_error` says so.
                "chamois_no_antismash_region": sum(chamois_no_region),
                # True when CHAMOIS did not run: the run did not ask for it (opt-in, T101), or it asked and no BGC has an antiSMASH region (T631).
                "chamois_skipped": not chamois or chamois_not_started,
                "chamois_reason": (
                    CHAMOIS_NOT_REQUESTED_REASON
                    if not chamois
                    else CHAMOIS_NO_ANTISMASH_REGION_SAMPLE_REASON if chamois_not_started else None
                ),
                "chamois_warnings": chamois_warnings,
                # Local run (T191): the pinned upstream code and model record that answered, or
                # null when no run happened (skipped, or no whole SMILES to classify).
                "npclassifier_upstream_commit": NPCLASSIFIER_PINNED_SHA if np_driver else None,
                "npclassifier_model_record": NPCLASSIFIER_MODEL_RECORD if np_driver else None,
                "npclassifier_skipped": skip_npclassifier,
                "npclassifier_unique_smiles": len(unique_smiles),
                "npclassifier_classified": np_classified,
                "npclassifier_driver_runs": np_driver.runs if np_driver else 0,
                "npclassifier_warnings": np_warnings,
                "classyfire_mirror": (cf_client.config.mirror or None) if cf_client else None,
                "classyfire_endpoint": (cf_client.config.endpoint or None) if cf_client else None,
                "classyfire_submit_queries": cf_client.config.submit_queries if cf_client else None,
                "classyfire_skipped": skip_classyfire,
                "classyfire_unique_smiles": len(classyfire_smiles),
                "classyfire_classified": cf_classified,
                "classyfire_stereo_free": cf_stereo_free,
                "classyfire_requests_sent": cf_client.requests_sent if cf_client else 0,
                "classyfire_queries_submitted": cf_client.queries_submitted if cf_client else 0,
                "classyfire_cache_hits": cf_client.cache_hits if cf_client else 0,
                "classyfire_warnings": cf_warnings,
            },
        )

        # The step's status level (T452): complete, degraded or failed, from what this run recorded above.
        report.step_status = classification_status(report)
        provenance.stamp_step(report.metadata, CHEMICAL_CLASSIFICATION)  # T651: the code that wrote this report; T745: and what its pre-flight verified
        log.log(
            logging.INFO if report.step_status.level == "complete" else logging.WARNING,
            "Chemical Classification %s: %s", report.step_status.level, report.step_status.summary,
        )

        # Write JSON report
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(report.model_dump(), f, indent=2)
        log.info("Saved %s JSON to: %s", step_title(CHEMICAL_CLASSIFICATION), out_json)

        # Write TSV report
        self.export_tsv(classifications, out_tsv)
        log.info("Saved %s TSV to: %s", step_title(CHEMICAL_CLASSIFICATION), out_tsv)

        return report

    @staticmethod
    def export_tsv(classifications: list[ChemicalClassification], tsv_path: Path) -> Path:
        """Export chemical classifications into a standardized TSV table.

        The ``classyfire_*`` columns hold the ChemOnt label names ClassyFire returned (their
        ``chemont_id`` is in the JSON record's ``metadata.classyfire``) or ``N/A``; the
        ``npclassifier_*`` columns hold the "; "-joined service answer or ``N/A``;
        ``mibig_chemical_class`` holds the MIBiG hit's ``cluster_type`` (a biosynthetic class) or
        ``N/A`` (the JSON record's ``metadata.mibig_chemical_class_reason`` says why);
        ``chamois_classes`` holds the ChemOnt classes CHAMOIS predicted at probability >= 0.9 (``chamois.MIN_PROBABILITY``), "; "-joined as
        ``<CHEMONTID> <name> (<probability>)``, or ``N/A`` when CHAMOIS gave no value (an empty
        string when it predicted no class); ``method`` carries the provenance of the rule-based
        class (per-source provenance is in the JSON record's ``metadata.provenance``);
        ``structure_completeness`` is ``complete`` or ``partial`` (a wildcard atom: the
        ``classyfire_*`` and ``npclassifier_*`` columns are then ``N/A`` because nothing was asked,
        the reason is in the JSON record's ``metadata.withheld``) or ``N/A`` (no SMILES, or not
        assessed). The last two columns, ``structure_route`` and ``structure_source`` (T230), are the
        Chemical Structure record's, copied: the route (``A_ASSEMBLE`` ... ``SKIP``) and where the SMILES came from
        (``assembled`` or ``none``), each ``N/A`` for a Chemical Structure report written before the route existed.
        Appended after the columns of earlier versions, which keep their place and name. ``bgc_mac_top_probability`` and
        ``bgc_mac_role`` (T455) are BGC-MAC's secondary-opinion fields (``N/A`` when BGC-MAC was not run: it is opt-in). The last column,
        ``classyfire_matched_on`` (T462), says how ClassyFire's answer was matched: ``exact_inchikey`` or ``stereo_free_inchikey`` (the
        ``classyfire_*`` labels are then the class of the compound without stereochemistry), and ``N/A`` when ClassyFire gave no answer
        for the BGC or the record does not say (never inferred). The last three columns (T603) are ``kcb_cluster_type`` (KnownClusterBlast's own class of the MIBiG top hit, evidence),
        ``curated_class_set`` (the set of the curated compounds' classes, ``<vocabulary>=<label>|<label>`` ``; ``-joined) and ``class_disagreement`` (``true`` when two compounds differ), each ``N/A``
        for a BGC with no curated compound. ``mibig_chemical_class`` is MIBiG's ``class:subclass`` of the S1/S2 donor when the run was joined. The last two columns (T454) are ``wildcard_status``
        (``no_wildcards`` or ``has_wildcards``, the precise word of ``structure_completeness``, which is kept) and ``structure_scope`` (``core_scaffold``: the NP-Classifier and ClassyFire columns are the
        classes of the predicted core scaffold, not of the final metabolite), each ``N/A`` for a record with no SMILES and for a report written before T454 (never inferred). The last column, ``structure_gene_scope``
        (T470), is ``core`` or ``envelope``: the genes Chemical Structure read to make the SMILES, ``N/A`` for a report written before T443 part b (never inferred).
        """
        tsv_path.parent.mkdir(parents=True, exist_ok=True)
        headers = [
            "bgc_id",
            "predicted_structure_smiles",
            "classyfire_kingdom",
            "classyfire_superclass",
            "classyfire_class",
            "classyfire_subclass",
            "npclassifier_pathway",
            "npclassifier_superclass",
            "npclassifier_class",
            "mibig_chemical_class",
            "funsuite_rule_based_class",
            "scaffold_family",
            "confidence",
            "bgc_mac_prediction",
            "bgc_mac_probabilities",
            "chamois_classes",
            "method",
            "structure_completeness",
            "structure_route",
            "structure_source",
            "bgc_mac_top_probability",
            "bgc_mac_role",
            "classyfire_matched_on",
            "kcb_cluster_type",
            "curated_class_set",
            "class_disagreement",
            "wildcard_status",
            "structure_scope",
            "structure_gene_scope",
        ]
        with open(tsv_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter="\t")
            writer.writerow(headers)
            for c in classifications:
                writer.writerow([
                    c.bgc_id,
                    c.predicted_structure_smiles or "N/A",
                    c.classyfire_kingdom or "N/A",
                    c.classyfire_superclass or "N/A",
                    c.classyfire_class or "N/A",
                    c.classyfire_subclass or "N/A",
                    c.npclassifier_pathway or "N/A",
                    c.npclassifier_superclass or "N/A",
                    c.npclassifier_class or "N/A",
                    c.mibig_chemical_class or "N/A",
                    c.funsuite_rule_based_class or "N/A",
                    c.scaffold_family or "N/A",
                    f"{c.confidence:.4f}" if c.confidence is not None else "N/A",
                    c.bgc_mac_prediction or "N/A",
                    json.dumps(c.bgc_mac_probabilities) if c.bgc_mac_probabilities else "N/A",
                    (
                        "; ".join(f"{k.chemont_id} {k.name} ({k.probability:.3f})" for k in c.chamois.classes)
                        if c.chamois is not None
                        else "N/A"
                    ),
                    c.method or "N/A",
                    c.structure_completeness.status if c.structure_completeness is not None else "N/A",
                    c.structure_route or "N/A",
                    c.structure_source or "N/A",
                    f"{c.bgc_mac_top_probability:.4f}" if c.bgc_mac_top_probability is not None else "N/A",
                    c.bgc_mac_role or "N/A",
                    (c.metadata.get("classyfire") or {}).get("matched_on") or "N/A",
                    c.kcb_cluster_type or "N/A",
                    (
                        "; ".join(f"{vocab}={'|'.join(labels)}" for vocab, labels in c.class_set.classes.items()) or "N/A"
                        if c.class_set is not None
                        else "N/A"
                    ),
                    str(c.class_set.class_disagreement).lower() if c.class_set is not None else "N/A",
                    c.structure_completeness.wildcard_status if c.structure_completeness is not None else "N/A",
                    c.structure_scope or "N/A",
                    c.structure_gene_scope.used if c.structure_gene_scope is not None else "N/A",
                ])
        return tsv_path
