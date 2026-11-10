"""Chemical Structure: the structure route, AntiSMASH Harvester, MASPR, Stachelhaus-NN and RAIChU.

This module is the Chemical Structure step of the FunSuite-BGC-NP pipeline, translating consolidated biosynthetic gene cluster (BGC)
predictions into what can honestly be said about their chemistry.

Biological Logic (Collinear Assembly Lines):
--------------------------------------------
Non-Ribosomal Peptide Synthetases (NRPS) operate with strict collinear assembly-line logic: the genomic sequence of
enzymatic modules directly dictates the sequence of monomers incorporated into the natural product. Adenylation (A)
domains are the gatekeepers, selecting and activating specific amino acid building blocks (e.g. Leu, Cys, Phe, Val,
Pro, Ala). Where that logic holds, a structure can be assembled. Fungal polyketide synthases are overwhelmingly
iterative (HR-, NR-, PR-PKS and their PKS-NRPS hybrids reuse their active sites), terpene synthases, isocyanide
synthases and the other class-only pathways have no module order at all, and an NRPS-like enzyme has a single module:
nothing can be assembled from them.

The structure route (T228, T233):
---------------------------------
Each core enzyme of a BGC gets a **route** from the evidence the BGC Mining tools left on disk
(:mod:`funsuite_bgc_np.structure_routing`: ``A_ASSEMBLE``, ``A_PARTIAL``, ``B_HOMOLOGY``, ``B_CLASS``, ``REVIEW``,
``SKIP``; the classes, gates G1 to G6 and the roll-up of ``docs/chemical_structure_routing.md``), and the locus route
**decides what runs** (:func:`~funsuite_bgc_np.structure_routing.plan_engines`, :meth:`ChemicalStructurePredictor.predict_bgc`):

* ``A_ASSEMBLE``: the A-domain predictors, RAIChU and, on a whole SMILES, BGC-MAP (only when the *locus* route is
  ``A_ASSEMBLE``: a mixed locus runs no engine);
* ``A_PARTIAL``: the A-domain calls of the NRPS-like cores (substrate only, ``low_confidence``) or, for a fungal RiPP, the
  precursor hunter's core-peptide candidates; **no SMILES** (decisions D11, D12);
* ``B_HOMOLOGY``: nothing but the evidence harvest, except that a fused PKS-NRPS core also carries an ``A_PARTIAL``
  contribution for its NRPS module (the user's decision on PKS-NRPS hybrids), so the A-domain calls of that module are
  recorded (substrate only, ``low_confidence``, no SMILES, no RAIChU; the PKS part of the protein gets none, T237);
* ``B_CLASS``, ``REVIEW``, ``SKIP``: nothing beyond the evidence harvest. The record keeps the route, why, the analog hit
  and the hint.

``tractability_tier`` (``"Tier A"`` for ``A_ASSEMBLE`` and ``A_PARTIAL``, else ``"Bypassed"``) is a **derived alias** of the
route (:func:`~funsuite_bgc_np.structure_routing.tractability_tier_for`), kept until the next minor version (0.2.0). T204's
rule that bypassed an iterative PKS by the raw class of a tool is retired as a gate: an HR-, NR- or PR-PKS and the PKS part
of a fused PKS-NRPS are ``B_HOMOLOGY`` through the approved label mapping, and the record keeps ``metadata.reason``,
``metadata.gate_rule`` and ``metadata.iterative_pks_evidence`` (derived from the route evidence,
:func:`~funsuite_bgc_np.structure_routing.iterative_pks_evidence`) so that the web's bypass note keeps working until the
interface says the route (phase 3).

The routes table (T235): next to ``chemical_structure.json`` every run writes ``structure_routes.tsv`` (one ``locus`` row per BGC
and one ``core`` row per core protein: the route, its reason codes, the module counts and ``contig_edge``,
:func:`~funsuite_bgc_np.structure_routing.routes_table`), from the same predictions as the JSON, with no time or path in it, so
the same report gives the same bytes. :meth:`ChemicalStructurePredictor.process_sample` is the one place that writes the Chemical Structure
outputs; the CLI, the Snakemake rule and the web runner all reach it through ``funsuite chemical-structure``.

Routing evidence (T227): before anything runs, :meth:`ChemicalStructurePredictor.predict_bgc` harvests, for every
BGC, the evidence the structure routing reads (:mod:`funsuite_bgc_np.routing_evidence`: per core protein the
antiSMASH rules, ``aSModule`` records, KS subtype, ``active_site_finder`` checks and ``contig_edge``, FunBGCeX's
per-protein class and domain order, f-BGM's families) and records it in ``TierAStructurePrediction.cores``, and every
predictor that called each A or AT domain in ``ADomainFeature.predictor_calls``.

What a BGC offers in place of a structure (T229): the same harvest reads antiSMASH's own core structure of the BGC's
region from its JSON (``modules["antismash.modules.nrps_pks"].region_predictions``) into ``TierAStructurePrediction.
hint_smiles`` (collinearity assumed, wildcard atoms counted on the structure PIKAChU parses), and
:func:`~funsuite_bgc_np.structure_routing.analog_hits` records the MIBiG KnownClusterBlast top hit and FunBGCeX's
Similar BGC, by name only, in ``analog_hit``. Both are recorded on every record that has one, whatever the route
decides; neither is a prediction: they never fill ``predicted_structure_smiles`` and no engine, scorer or service in
this module is given them. This module reads no curated table and never BGC Annotate (decision 30); the curated compounds of a reliable match, with their
structures, are BGC Annotate's and meet this step's prediction only in the join that runs after both (T602, ``curated_join.py``: the structure of record,
with this prediction kept as a benchmark), which never rewrites this step's report. Once every record is made, ``process_sample`` draws each distinct hint SMILES once with
PIKAChU's ``svg_from_smiles`` (T245, :mod:`funsuite_bgc_np.structure_drawing`) into ``chemical_structure/hints/`` beside the
report and records the file on the hint (``svg``, relative to the results tree): a picture for the Chemical Structure tab, which
decides nothing.

Alternative assemblies (T234, decision D17): where the A-domain predictors of an ``A_ASSEMBLE`` locus disagree about a
substrate, the headline structure is kept as it is and :meth:`ChemicalStructurePredictor._alternative_assemblies` assembles the
other combinations with the same :class:`RaichuRunner`, at most ``assembly_cap`` (``TOOL_DEFAULTS["structure_routing"]``, the
headline included) assemblies per BGC and none above it (:mod:`funsuite_bgc_np.assembly_alternatives` chooses them: the
predictors' own calls first, then each recorded top-k substrate one by one only while the combinations still fit, T238). They are
``structure_alternatives`` and ``alternatives_search`` of the record: recorded for the reader, flagged (T113) and offered to
no scorer or service.

First drawable call (T238, decision D19): where the top call of an A domain is a substrate RAIChU cannot draw (it would be
RAIChU's ``**Unknown**`` sentinel and a wildcard atom, as antiSMASH's ``4clBza``), the **headline** assembly uses the first call
of ``predictor_calls`` (in order) that RAIChU can draw (:func:`~funsuite_bgc_np.assembly_alternatives.first_drawable_call`,
:meth:`RaichuRunner.resolve_substrate`), per domain; the module's ``substrate_source`` is ``chemical-structure-first-drawable-call`` and says
which call it set aside, and the top-call combination stays a ranked alternative. It is FunSuite's choice
(``funsuite-heuristic:first-drawable-call``) over a tool's top call, so the record states it in the module, in
``metadata.first_drawable_calls`` and in the log, and ``predicted_monomer_sequence`` follows what RAIChU drew.

Which call the structure uses (T453, board decision 56, :mod:`funsuite_bgc_np.substrate_selection`): the first drawable call of D19 is now
the *drawn* half of a selection rule. An A domain's calls are put in the order PARAS (while its vote fraction is at or above the provisional
floor 0.60), antiSMASH, Stachelhaus-NN, MASPR; the first call is ``substrate_called``, the first one RAIChU can draw at the domain's module
(:meth:`RaichuRunner.map_substrate_at`: an acid only as the first module) is ``substrate_drawn``, and ``selection_basis`` says why. Every call
carries a ``score_type`` and two types are never compared. The specificity runner's headline (``predicted_substrate``, ``tool``) and every call's
rank are left as they were; PARAS is on by default (``--no-paras``).

Prediction Engines:
-------------------
1. AntiSMASH Specificity Harvester (antiSMASH NRPS/PKS predictors):
   Harvests high-confidence consensus substrates, Stachelhaus 10-residue codes (aa10),
   34-residue signatures (aa34), and PKS Minowa/ATSignature predictions directly from BGC Mining.
2. Stachelhaus-NN matcher (FunSuite heuristic, ``method`` = ``funsuite-heuristic:stachelhaus-nn``):
   Nearest-neighbour matching of an A-domain's 10-residue Stachelhaus code against the
   2293-record A-domain table published with MASPR (``adomain_context_training_data.tsv`` at
   commit ``bf975f7``), which ``funsuite setup`` downloads, sha256-checked, into
   ``third_party/stachelhaus_nn/`` (exact match, else minimum Hamming distance). No sequence
   embedding or neural network runs here (see ``docs/chemical_structure.md`` §4.2).
   Substrates tied at the best similarity are recorded in ``metadata.stachelhaus_ties`` of the
   domain (T110), and the report's ``metadata.stachelhaus_nn`` names the reference table read.
3. MASPR (upstream, ``method`` = ``upstream:maspr@<commit>``, ``--engine maspr``; T37, T190):
   :class:`MasprRunner` sends every gene holding A domains to the upstream predictor
   (Adduri et al. 2025, ``maspr_server.py``'s route function, called in-process by a batch driver
   process of the ``funsuite-maspr`` helper environment: no server, no port) and aligns its
   ranked labels with the isolated A domains (``funsuite_bgc_np.maspr``, §4.3 of the guide).
   ``confidence`` is ``null``: upstream returns a ranking, not probabilities.
   ``funsuite maspr`` writes the same calls to a JSON that ``--maspr-output`` feeds into any engine.
4. Ensemble Engine (Default):
   Uses the antiSMASH NRPSPredictor call for an A-domain when BGC Mining harvested one and the
   Stachelhaus-NN matcher otherwise; AT-domain specificities come only from antiSMASH.
   Every value carries the ``tool`` that produced it and a ``method`` label; a domain no
   producer could call keeps ``null`` values with ``method`` = ``not_computed``.
5. Fungal RiPP precursor hunter (FunSuite heuristic, ``method`` =
   ``funsuite-heuristic:ripp-hunter (unbenchmarked)``):
   Keyword/Pfam scan of the regional GenBank plus regex leader-core boundary guesses
   (``funsuite_bgc_np.ripp``). Its family and cleavage calls are hypotheses, surfaced as
   ``ripp_family_hypothesis`` / ``cleavage_hypothesis``. Since T233 it reports **core-peptide candidates only**
   (decision D11): nothing is assembled from them and the record has no SMILES (the standalone ``funsuite ripp``
   command still draws RAIChU's linear peptide; see ``docs/chemical_structure.md`` §4.7, task T22).

Partial structures (T113, decision 19): a module no predictor called keeps RAIChU's
``**Unknown**`` / ``WILDCARD`` sentinel, and RAIChU draws a wildcard atom (``[*]``) for it, so the
SMILES of that BGC is a fragment, not a compound. Chemical Structure keeps the fragment visible and flags it
(``structure_completeness``: ``status`` ``partial``, the wildcard atoms counted by PIKAChU on the
parsed structure, the unassigned ``module_index`` values, ``method`` =
``funsuite-heuristic:wildcard-atom``; RAIChU's own output is untouched), and withholds it from
BGC-MAP: ``bgc_map_match_score`` stays ``null`` and ``metadata.withheld.bgc_map`` holds the reason
(:mod:`funsuite_bgc_np.structure_completeness` is the one place the rule lives; Chemical Classification and Bioactivity & Properties apply
it to their own scorers and services).

Why a tool gave a record nothing (T430, decision 52): the web must say which tool did not answer and why, so a record says it
in its own ``metadata``, in the way of Chemical Classification's ``<tool>_error`` keys, and only when the tool was meant to run
for it and did not. ``bgc_map_error`` is why an ``A_ASSEMBLE`` record that holds a SMILES has no BGC-MAP score:
``skipped (--skip-bgc-map)``, or the report's ``bgc_map_warnings`` text for this BGC and the run-wide ones (a host that is not ready, a
driver that failed), joined by ``"; "``; a partial structure keeps ``metadata.withheld.bgc_map`` alone, and a miss with no warning
records nothing. ``raichu_error`` says why RAIChU did not run for an ``A_ASSEMBLE`` record (``skipped (--skip-raichu)`` or
``skipped (--engine <engine> runs no RAIChU)``); when it ran and failed, ``raichu_details.error`` is the reason as before.
``ripp_hunter_error`` says why the precursor hunter did not run for a RiPP record the route sent to it (``skipped (--skip-ripp)``,
``skipped (no antiSMASH region: antiSMASH predicted no BGC here)`` for a BGC antiSMASH did not predict (T765, the rule of CHAMOIS and BGC-MAP),
or the ``ripp-hunter`` warning's text when it had no GenBank to read although antiSMASH predicted the BGC or the search could not judge). ``paras_requested`` is ``true`` on every record of a
run that asked for PARAS (``--paras``) and absent from the others, so a report without the flag is byte for byte what it was.

Strand policy (T176, T183): a domain's strand is ``1``, ``-1`` or ``0`` (:data:`STRAND_NOT_RECORDED`),
never a forward strand nobody read. A harvested ``aSDomain`` with no single strand (its parts lie on
both strands) is refused by both GenBank readers (:meth:`AntiSmashHarvester.harvest_domains`,
:meth:`RaichuRunner.harvest_module_domains`) and recorded; a domain the antiSMASH JSON calls but
whose ``aSDomain`` is absent from the GenBank (it then has no position either) takes the strand of its
consolidated gene, which is itself ``0`` when the gene's strand is not recorded. :func:`collinear_order`
puts the domains of a gene with no recorded strand in genomic order, which says nothing of the gene's
direction, and the domain TSV writes ``.`` for such a strand.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib import metadata as importlib_metadata
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, ClassVar, NamedTuple

from Bio import SeqIO

from . import provenance
from .assembly_alternatives import (
    ALTERNATIVE_WITHHELD_CONSUMERS,
    ALTERNATIVE_WITHHELD_REASON,
    DomainCalls,
    choose_options,
    first_drawable_call,
    plan_search,
    search_record,
)
from .bgc_mac_map import BGC_MAP_TRAINING_CAVEAT, ESM_BATCHING_LENGTH_SORTED, METHOD_BGC_MAP
from .consolidation.core_extent import DEFAULT_GENE_SCOPE, gene_scope_view
from .consolidation.genome_io import GenBankHoldsNoRecord, read_gene_translations
from .consolidation.models import (
    CALLED_RULE_PARAS_ABOVE_FLOOR,
    DRAWN_RULE_NONE_DRAWABLE,
    DRAWN_RULE_NOT_DRAWN,
    DRAWN_RULE_REGION_FILE,
    GENE_SCOPES,
    FIRST_DRAWABLE_CALL_METHOD,
    METHOD_NOT_COMPUTED,
    SELECTION_WARNING_DRAWN_DIFFERS,
    SELECTION_WARNING_IMPLAUSIBLE,
    SELECTION_WARNING_UNDRAWABLE_OUTRANKS,
    SUBSTRATE_SELECTION_METHOD,
    ADomainFeature,
    AlternativeChoice,
    AlternativesSearch,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    CoreEvidence,
    DisagreeingDomain,
    FunbgcexRippCall,
    GeneScope,
    HintSmiles,
    PredictorAlternative,
    PredictorCall,
    RoutingProvenance,
    ChemicalStructureReport,
    StructureAlternative,
    StructureCompleteness,
    SubstrateChoice,
    TierAStructurePrediction,
    heuristic_method,
    upstream_method,
    validate_method_label,
)
from .maspr import (
    MASPR_DEFAULT_FLANK,
    MASPR_DEFAULT_K,
    MASPR_PINNED_SHA,
    MASPR_REPO_URL,
    MASPR_TOOL,
    MasprDriver,
    MasprQuery,
    QueryAnswer,
    clone_commit,
    load_upstream_substrate_smiles,
    maspr_env_python,
    maspr_root,
    missing_maspr_assets,
)
from .paras import (
    PARAS_DEFAULT_MODEL,
    PARAS_DEFAULT_TOP_N,
    PARAS_FILES,
    PARAS_MODEL_KEYS,
    PARAS_MODEL_RECORD,
    PARAS_SKLEARN_VERSION,
    PARAS_VERSION,
    SCORE_KINDS,
    ParasDriver,
    ParasDriverError,
    ProteinInput,
    domain_record,
    model_method,
    model_tool,
    paras_root,
)
from .paras_driver import MODELS as PARAS_MODELS
from .pipeline_steps import CHEMICAL_STRUCTURE, step_title
from .antismash_region_comment import AntismashRegionCommentError, read_region_bounds
from .reporting import TimeLimit, configure_step_logger
from .ripp import RaichuUnavailableError, RippInputError
from .results_layout import FOLDERS, ResultsLayout, write_path
from .step_reports import CHEMICAL_STRUCTURE_DIR, sample_dir_of_report
from .routing_mapping import ITERATIVE_LIST_SHA256, MAPPING_SHA256, MAPPING_SOURCE, ROUTES
from .substrate_selection import (
    FungalSubstrateReference,
    SelectionParameters,
    paras_alternatives,
    read_fungal_substrate_table,
    score_type_for,
    select_substrate,
)
from .step_status import structure_status
from .structure_completeness import (
    CONSUMER_BGC_MAP,
    TOOLKIT_PIKACHU,
    WITHHELD_KEY,
    assess_structure,
    is_partial,
)
from .structure_drawing import StructureDrawingError, StructureDrawingUnavailable, draw_smiles_svg, drawing_method
from .structure_routing import (
    A_ASSEMBLE,
    A_PARTIAL,
    ROUTE_METHOD,
    ROUTES_TSV_COLUMNS,
    ROUTES_TSV_NAME,
    SCOPE_METHOD,
    TAILORING_MODELLED,
    EnginePlan,
    RoutingInputs,
    RoutingParameters,
    RoutingResult,
    analog_hits,
    bypass_reason,
    corefinder_votes,
    iterative_pks_evidence,
    nrps_line_loci,
    plan_engines,
    route_locus,
    routes_table,
    structure_scope_for,
    structure_source_for,
    tractability_tier_for,
)
from .tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root

if TYPE_CHECKING:  # routing_evidence imports this module, so the runtime import is local to the methods that use it
    from .routing_evidence import RoutingEvidenceSources

#: Chemical Structure's records go to stderr, once each (T119): ``propagate`` is off, because PIKAChU's own
#: module-level ``logging.info()`` installs a root handler that would print every later record again.
logger = configure_step_logger(f"funsuite.{CHEMICAL_STRUCTURE}", step_title(CHEMICAL_STRUCTURE))

#: The directory, beside ``chemical_structure.json``, where antiSMASH's core structure of every hint is drawn (T245):
#: ``chemical_structure/hints/<bgc>_hint_<n>.svg``, ``<n>`` the place of the SMILES among the BGC's distinct hint SMILES (from 1).
HINT_SVG_DIR_NAME = "hints"

#: A strand no producer recorded (T176, T183): ``0``, the value the consolidation writes for a gene whose
#: strand it does not know. It is never read as forward.
STRAND_NOT_RECORDED = 0


# ==============================================================================
# 1. THE TRACTABILITY ALIAS (the gate it names retired in T233)
# ==============================================================================


class TractabilityGate:
    """The vocabulary of the derived alias ``tractability_tier`` and of ``status``. **The gate is retired** (T233).

    Before T233 a gate read the consolidated class (and T204 the raw class of every tool) and decided, per BGC, between
    "Tier A" (run the engines) and "Bypassed" (run nothing). The structure route replaces it: each core enzyme gets a route
    from the evidence on disk (:mod:`funsuite_bgc_np.structure_routing`), the locus route decides what runs, and
    ``tractability_tier`` is **derived** from it (:func:`~funsuite_bgc_np.structure_routing.tractability_tier_for`: "Tier A"
    for ``A_ASSEMBLE`` and ``A_PARTIAL``, "Bypassed" for the rest) and kept until the next minor version (0.2.0), when the
    class and the alias go. What stays here is what a record is *written with*: the three ``status`` strings (their spelling
    is unchanged, so an older report and a new one read alike) and the two sentences of ``metadata.reason`` that the route's
    own words do not cover. ``status`` is display text only: Python compares it with nothing but these constants.
    """

    STATUS_ELIGIBLE = "Eligible - Processed"
    STATUS_RIPP = "Eligible - RiPP Precursor Assembly"
    STATUS_BYPASSED = "Bypassed - Non-tractable assembly line"

    #: ``metadata.reason`` of a record whose locus holds an iterative PKS core (HR-, NR- or PR-PKS; T204's sentence, now
    #: read from the route evidence): the tools named it, and the guide's section 2.1 says why it has no assembly line.
    REASON_ITERATIVE_PKS = (
        "A tool's class names an iterative PKS (HR-PKS, NR-PKS or PR-PKS), which has no collinear domain order"
    )
    #: ``metadata.reason`` of a record whose structure route could not be computed: nothing ran for it.
    REASON_ROUTE_FAILED = "The structure route could not be computed, so no engine ran for this cluster"

    @classmethod
    def normalize_class(cls, raw_class: str | None) -> str:
        """Normalize a secondary metabolite class string for comparison (the web mirrors it for ``consensus_class``)."""
        if not raw_class:
            return "UNKNOWN"
        cleaned = raw_class.strip().upper()
        cleaned = re.sub(r"[\s_]+", " ", cleaned)
        return cleaned


#: ``metadata.engine`` of an ``A_PARTIAL`` RiPP record whose precursor hunter ran (it reads a GenBank and calls no RAIChU).
RIPP_ENGINE = "ripp_hunter"

#: ``metadata.bgc_map_error`` of an ``A_ASSEMBLE`` record whose run skipped BGC-MAP (T430). Only ``funsuite chemical-structure
#: --skip-bgc-map`` skips it (the web job and the Snakemake rule always run it), so there is no config key to name.
BGC_MAP_SKIPPED_REASON = "skipped (--skip-bgc-map)"
#: ``metadata.raichu_error`` of an ``A_ASSEMBLE`` record whose run skipped RAIChU with ``--skip-raichu`` (T430).
RAICHU_SKIPPED_REASON = "skipped (--skip-raichu)"
#: ``metadata.ripp_hunter_error`` of a RiPP record whose run skipped the precursor hunter with ``--skip-ripp`` (T430).
RIPP_HUNTER_SKIPPED_REASON = "skipped (--skip-ripp)"
#: ``metadata.ripp_hunter_error`` of a RiPP record whose BGC antiSMASH did not predict (T765, the user's answer of 2026-11-08, "Skipped, like CHAMOIS"): the
#: hunter reads an antiSMASH region GenBank only, so there is nothing for it to read and it is not run for the BGC. The proof is CHAMOIS's and BGC-MAP's
#: (:func:`antismash_region_search`, ``antismash_predicted_nothing``) and the text is theirs (``chemical_classification.CHAMOIS_NO_ANTISMASH_REGION_REASON``,
#: which a test keeps equal): it starts ``skipped (``, the producer's word for a tool that was not run, so a reader tells it from a failure by that prefix.
RIPP_HUNTER_NO_ANTISMASH_REGION_REASON = "skipped (no antiSMASH region: antiSMASH predicted no BGC here)"


def raichu_not_run_reason(skip_raichu: bool, engine: str) -> str:
    """``metadata.raichu_error`` of an ``A_ASSEMBLE`` record RAIChU did not run for: the flag, else the engine that carries none (T430)."""
    return RAICHU_SKIPPED_REASON if skip_raichu else f"skipped (--engine {engine} runs no RAIChU)"

#: ``metadata.low_confidence_reason`` of an A-domain call on an NRPS-like core (route ``A_PARTIAL``, decision D12).
LOW_CONFIDENCE_NRPS_LIKE = (
    "NRPS-like core (route A_PARTIAL): the substrate is a building block of an enzyme with no collinear assembly line, "
    "so nothing is assembled from it"
)
#: ``metadata.low_confidence_reason`` of an A-domain call on the NRPS module of a fused PKS-NRPS core (its ``A_PARTIAL``
#: contribution inside a ``B_HOMOLOGY`` locus, T237).
LOW_CONFIDENCE_NRPS_MODULE = (
    "NRPS module of a fused PKS-NRPS core (contribution A_PARTIAL of a B_HOMOLOGY locus): the substrate is the building "
    "block of one module of an enzyme whose polyketide part is not assembled, so nothing is assembled from it"
)


class _Evidence(NamedTuple):
    """The routing evidence of one BGC (:meth:`ChemicalStructurePredictor._routing_evidence`): the cores, antiSMASH's hint, the
    ``routing-evidence`` problems of the BGC's own region file and the copies of the sample-wide ones it inherits, and
    FunBGCeX's own RiPP precursor calls of its clusters (T372; a RiPP record without an antiSMASH region carries them)."""

    cores: list[CoreEvidence]
    hints: list[HintSmiles]
    own: list[dict[str, Any]]
    inherited: list[dict[str, Any]]
    funbgcex_ripp_calls: Sequence[FunbgcexRippCall] = ()

    @property
    def problem_files(self) -> list[str]:
        """The evidence files that were there and could not be read (gate input ``evidence_problem_files``)."""
        return sorted(
            {w["file"] for w in [*self.own, *self.inherited] if w.get("stage") == "routing-evidence" and w.get("file")}
        )


def routing_inputs(
    bgc: ConsolidatedBGC,
    cores: Sequence[CoreEvidence],
    problem_files: Sequence[str],
    a_domains: Callable[[], Sequence[ADomainFeature]],
) -> RoutingInputs:
    """What the router reads for ``bgc``: its cores, MIBiG and FunBGCs hits, CoreFinder's votes and the A-domain calls.

    The one place the inputs are made, shared by ``predict_bgc`` and the MASPR pre-pass and ``funsuite maspr`` (which ask the
    same router which proteins MASPR may be asked about), so no path has a router of its own.
    """
    return RoutingInputs(
        cores=cores,
        mibig_top_hit=bgc.mibig_top_hit,
        funbgcs_similar_bgc=bgc.funbgcs_similar_bgc,
        class_votes=corefinder_votes(bgc.tool_predictions),
        evidence_problem_files=list(problem_files),
        a_domains=a_domains,
        parameters=RoutingParameters.from_defaults(),
    )


# ==============================================================================
# 2. ANTISMASH SPECIFICITY HARVESTER (NRPS & PKS Domains)
# ==============================================================================



def chemical_structure_warning(
    stage: str, message: str, *, bgc_id: str | None = None, file: str | None = None, log: bool = True
) -> dict[str, Any]:
    """One recorded Chemical Structure problem, logged at WARNING (T115); the caller stores the returned entry.

    A failure that leaves a prediction incomplete is never a debug line: the entry goes to the
    affected BGC's ``metadata.chemical_structure_warnings`` and to the report's ``metadata.chemical_structure_warnings``.
    ``stage`` names what failed (``antismash-gbk``, ``antismash-json``, ``region-domains``,
    ``raichu-region``, ``raichu-structure``, ``raichu-cyclic``, ``raichu-svg``, ``ripp-hunter``,
    ``ripp-structure``, ``ripp-svg``). ``log=False`` when the raising module already logged it.
    """
    if log:
        logger.warning("%s%s", f"{bgc_id}: " if bgc_id else "", message)
    return {"stage": stage, "bgc_id": bgc_id, "file": file, "message": message}


#: ``metadata["sequence_note"]`` of a catalytic domain whose ``sequence`` is ``None`` (T167). A domain's
#: sequence is the translation its producer wrote for that domain or nothing: it is never cut out of the
#: gene protein, because a genomic offset is not a protein position (it ignores the strand and the
#: introns) and a consolidated gene keeps only its span and strand, not its exons.
SEQUENCE_NOTE_NO_TRANSLATION = (
    "no sequence: {producer} wrote no translation for this domain, and none is cut out of the gene "
    "protein (an offset in nucleotides ignores the strand and the introns)"
)

#: ``metadata["source"]`` of a catalytic domain whose BGC Mining domain record names no ``source`` (T301, decision 42:
#: named by function, as the persisted names of ``docs/pipeline_five_steps.md`` §3.6 are). It also names the producer in
#: the domain's ``sequence_note``. Reports written before T301 carry a step-numbered value; nothing reads it back.
DEFAULT_DOMAIN_SOURCE = "BgcMining_Domain"


def error_text(exc: BaseException) -> str:
    """``"<type>: <message>"``: the form every recorded failure takes (an empty message stays informative)."""
    return f"{type(exc).__name__}: {exc}"


def asdomain_strand(feature: Any, domain_id: str) -> int:
    """The strand of an antiSMASH ``aSDomain`` feature: ``1`` or ``-1``, or ``ValueError`` (T183).

    A location whose parts lie on both strands has no single strand (Biopython gives it ``None``), and
    ``SeqFeature.extract`` and a GenBank writer would both read it as forward: both GenBank readers of
    this module refuse such a feature instead, and their caller records the reason.
    """
    strand = feature.location.strand
    if strand not in (1, -1):
        raise ValueError(f"aSDomain {domain_id} has no single strand")
    return int(strand)


def antismash_json_files(antismash_dir: Path) -> list[Path]:
    """The antiSMASH result JSON files of a directory: ``*genomic.json``, else any ``*.json``, by name.

    The one place that decides which JSON is read (the NRPS/PKS domain predictions of
    :meth:`AntiSmashHarvester.harvest_domains` and the ``active_site_finder`` checks of
    :mod:`funsuite_bgc_np.routing_evidence`, T227).
    """
    return sorted(list(antismash_dir.glob("*genomic.json")) or list(antismash_dir.glob("*.json")))


class AntiSmashHarvest(dict[str, list[dict[str, Any]]]):
    """The ``{locus_tag: [domain dict]}`` of :meth:`AntiSmashHarvester.harvest_domains`, plus its problems.

    A plain dict for every consumer. ``problems`` lists each antiSMASH file that could not be read
    (:func:`chemical_structure_warning` entries, stage ``antismash-gbk`` or ``antismash-json``, ``file`` = its name;
    ``antismash-dir`` when the named directory does not exist),
    so the caller records them where the reader of the report sees them instead of in a debug line.
    """

    def __init__(self) -> None:
        super().__init__()
        self.problems: list[dict[str, Any]] = []



class AntiSmashHarvester:
    """Automated harvester for antiSMASH NRPS/PKS catalytic domain predictions.

    Scans results/<sample>/antismash/ outputs (*_genomic.json and *.gbk) generated
    during BGC Mining and extracts:
    - Adenylation (A) domains with consensus amino acid substrates and Stachelhaus codes
    - Acyltransferase (AT) domains with Minowa and ATSignature acyl extender predictions
    - Exact genomic coordinates, strand, boundaries, and translated sequences.

    Every coordinate is 1-based inclusive **on the scaffold** (T150). antiSMASH writes the same
    ``aSDomain`` (same ``domain_id``) twice: in the record GenBank, in scaffold coordinates, and in the
    GenBank of the region that holds it (``<record>.regionNNN.gbk``), in coordinates relative to that
    file. A region GenBank is therefore read shifted by its ``Orig. start``
    (:func:`antismash_region_origin`), so both files give the same number whichever is read, and the
    harvest does not depend on the order the file system lists them.
    """

    @staticmethod
    def harvest_domains(
        antismash_dir: Path | str | None,
    ) -> AntiSmashHarvest:
        """Harvest catalytic A and AT domain features from an antiSMASH output directory.

        Args:
            antismash_dir: Path to directory containing antiSMASH results.

        Returns:
            Dictionary mapping locus_tag to lists of extracted domain dictionaries,
            ordered collinearly by genomic start position (:func:`collinear_order`), each with its
            ``strand`` (``1`` / ``-1``; ``0`` for a domain the GenBank holds no ``aSDomain`` for, T183).
            Its ``problems`` attribute lists every
            antiSMASH file that could not be read (``OSError``, malformed content, an empty file),
            each already logged at WARNING; the harvest goes on with the files that can be read.
        """
        harvest = AntiSmashHarvest()
        if not antismash_dir:
            return harvest

        p = Path(antismash_dir).expanduser().resolve()
        if not p.is_dir():
            # A directory the caller named (Chemical Structure auto-detects one only when it exists).
            harvest.problems.append(
                chemical_structure_warning(
                    "antismash-dir",
                    f"antiSMASH directory {p} does not exist, so no antiSMASH domain call, coordinate "
                    "or protein sequence was harvested",
                    file=p.name,
                )
            )
            return harvest

        # 1. Parse GenBank files for exact domain coordinates and translations. Region files are read
        #    first and record-level files last, each group by name: the listing order of the file system
        #    never decides a coordinate, and a record-level (scaffold) value outranks a region file's.
        gbk_files = sorted(
            list(p.glob("*genomic.gbk")) or list(p.glob("*.gbk")),
            key=lambda f: (_REGION_FILE_RE.match(f.name) is None, f.name),
        )
        gbk_domains: dict[str, dict[str, Any]] = {}
        # Parent CDS translation per locus tag. A domain feature carries only its own
        # slice; MASPR's extractor needs the surrounding protein (T37), and nothing else
        # in Chemical Structure has access to it once the GenBank is closed.
        cds_proteins: dict[str, str] = {}

        for gf in gbk_files:
            records_read = 0
            region_without_origin = False
            try:
                for rec in SeqIO.parse(gf, "genbank"):
                    records_read += 1
                    # 0 for a record-level GenBank; a region GenBank's coordinates start at its
                    # `Orig. start` bases into the record (1-based inclusive scaffold coordinates below).
                    origin = antismash_region_origin(rec, gf)
                    if origin is None:
                        origin = 0
                        region_without_origin = region_without_origin or _REGION_FILE_RE.match(gf.name) is not None
                    for feat in rec.features:
                        if feat.type == "CDS":
                            cds_locus = feat.qualifiers.get("locus_tag", [""])[0]
                            cds_translation = feat.qualifiers.get("translation", [""])[0]
                            if cds_locus and cds_translation:
                                cds_proteins[cds_locus] = cds_translation
                        elif feat.type == "aSDomain":
                            did = feat.qualifiers.get("domain_id", [""])[0]
                            if not did:
                                continue
                            strand = asdomain_strand(feat, did)  # ValueError: joined across both strands
                            gbk_domains[did] = {
                                # 1-based inclusive scaffold coordinates (FunSuite contract);
                                # Biopython is 0-based half-open
                                "start": int(feat.location.start) + 1 + origin,
                                "end": int(feat.location.end) + origin,
                                "strand": strand,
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
                if not records_read:  # Biopython yields no record, and no error, for an empty file
                    raise ValueError("no GenBank record found (empty or not a GenBank file)")
                if region_without_origin:
                    harvest.problems.append(
                        chemical_structure_warning(
                            "antismash-gbk",
                            f"antiSMASH region GenBank {gf.name} has no readable 'Orig. start' / 'Orig. end' "
                            "comment, so its domain coordinates are relative to the file, not to the scaffold",
                            file=gf.name,
                        )
                    )
            except (OSError, ValueError) as exc:
                # SeqIO raises OSError (missing or unreadable file) or ValueError (a file cut inside
                # its feature table, bytes that are not UTF-8: UnicodeDecodeError, a score that is
                # not a number); anything else is a bug and propagates.
                harvest.problems.append(
                    chemical_structure_warning(
                        "antismash-gbk",
                        f"antiSMASH GenBank {gf.name} could not be read ({error_text(exc)}); reading "
                        "of the file stopped there, so the domain coordinates and protein sequences "
                        "it holds are missing",
                        file=gf.name,
                    )
                )

        # 2. Parse antiSMASH JSON for nrps_pks module predictions
        json_files = antismash_json_files(p)
        domains_by_locus = harvest

        for jf in json_files:
            try:
                with open(jf, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict) or not isinstance(data.get("records"), list):
                    raise ValueError("not an antiSMASH result: no top-level 'records' list")

                for rec in data["records"]:
                    nrps_pks = rec.get("modules", {}).get(
                        "antismash.modules.nrps_pks", {}
                    )
                    domain_preds = nrps_pks.get("domain_predictions", {})
                    consensus_map = nrps_pks.get("consensus", {})

                    for did, dpred in domain_preds.items():
                        # No aSDomain of this id in the GenBank: the domain has no position (0 / 0) and no
                        # strand (STRAND_NOT_RECORDED, never forward; extract_features takes its gene's, T183)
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
                                "strand": info.get("strand", STRAND_NOT_RECORDED),
                                "sequence": info.get("translation"),
                                "predicted_substrate": top_sub,
                                "confidence": conf,
                                "stachelhaus_code": stach_code,
                                "signature_code": stach_code,
                                "aa34": aa34,
                                "alternative_substrates": alts,
                                "tool": "antiSMASH_NRPSPredictor",
                                "consensus": cons,
                                "protein": cds_proteins.get(locus),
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
                                "strand": info.get("strand", STRAND_NOT_RECORDED),
                                "sequence": info.get("translation"),
                                "predicted_substrate": top_sub,
                                "confidence": round(float(conf), 2) if conf is not None else None,
                                "stachelhaus_code": top_sig or "N/A",
                                "signature_code": top_sig or "N/A",
                                "alternative_substrates": alts,
                                "protein": cds_proteins.get(locus),
                                "tool": "antiSMASH_PKSPredictor",
                                "consensus": cons,
                            }
                            domains_by_locus.setdefault(locus, []).append(entry)

            except (OSError, ValueError) as exc:
                # json.load raises json.JSONDecodeError or UnicodeDecodeError (both ValueError) for
                # a truncated or non-UTF-8 file and OSError for an unreadable one; a score that is
                # not a number is a ValueError too. A layout antiSMASH never writes (AttributeError,
                # KeyError, TypeError) is not classed as "no data": it propagates.
                domains_by_locus.problems.append(
                    chemical_structure_warning(
                        "antismash-json",
                        f"antiSMASH JSON {jf.name} could not be read ({error_text(exc)}); the "
                        "NRPS/PKS domain predictions it holds are missing",
                        file=jf.name,
                    )
                )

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

#: The matcher's A-domain reference table (T72, decision 8 of docs/remediation/README.md): the
#: ``adomain_context_training_data.tsv`` published in the MASPR repository (Adduri et al. 2025),
#: at the commit ``maspr.MASPR_PINNED_SHA`` pins too. 2293 records of 21 tab-separated columns.
#: The MASPR repository declares no licence (no LICENSE file, GitHub reports ``license: null``),
#: so FunSuite does not ship the table: ``funsuite setup`` downloads it for the user
#: (``setup_tools.bootstrap_stachelhaus_nn``) and keeps it only with this sha256, and the
#: ``stachelhaus_nn`` pre-flight requires the same checksum. Nothing is downloaded at run time.
STACHELHAUS_REFERENCE_REPOSITORY = "https://github.com/abhinadduri/MASPR"
STACHELHAUS_REFERENCE_COMMIT = "bf975f77b379245e0a98dbe17079389da80dbe99"
STACHELHAUS_REFERENCE_FILE = "adomain_context_training_data.tsv"
STACHELHAUS_REFERENCE_URL = (
    "https://raw.githubusercontent.com/abhinadduri/MASPR/"
    f"{STACHELHAUS_REFERENCE_COMMIT}/{STACHELHAUS_REFERENCE_FILE}"
)
STACHELHAUS_REFERENCE_SHA256 = "412e2879d9d92ecf40d08372176acc07b96927349e0cc129f63a7aeb3ed93b31"
#: Header + 2293 data rows, 1,881,475 bytes (measured on the download, 2026-09-28).
STACHELHAUS_REFERENCE_RECORDS = 2293
STACHELHAUS_REFERENCE_COLUMNS = 21
#: Overrides the directory the table is downloaded into and read from.
STACHELHAUS_NN_DIR_VAR = asset_dir_variable("stachelhaus_nn")
STACHELHAUS_NN_SETUP_HINT = "run 'funsuite setup --tools stachelhaus_nn'"


def stachelhaus_nn_assets_dir() -> Path:
    """Directory of the reference table: ``FUNSUITE_STACHELHAUS_NN_DIR``, else
    ``third_party/stachelhaus_nn`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root("stachelhaus_nn")


def stachelhaus_reference_tsv() -> Path:
    """Path of the reference table ``funsuite setup`` downloads (it may not exist yet)."""
    return stachelhaus_nn_assets_dir() / STACHELHAUS_REFERENCE_FILE


def file_sha256(path: Path) -> str:
    """Hex sha256 of a file."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stachelhaus_reference_problem(path: Path | None = None) -> str | None:
    """Why the installed reference table cannot be searched, or ``None`` when it can.

    The pre-flight of the ``stachelhaus_nn`` tool id: the file must exist, have the pinned
    sha256 (so a truncated or edited copy is refused) and parse with 21 fields per row.
    """
    table = path or stachelhaus_reference_tsv()
    if not table.is_file():
        return (
            f"Stachelhaus-NN A-domain reference table not found: {table}. It is "
            f"{STACHELHAUS_REFERENCE_FILE} of {STACHELHAUS_REFERENCE_REPOSITORY} (commit "
            f"{STACHELHAUS_REFERENCE_COMMIT[:7]}), downloaded at installation: "
            f"{STACHELHAUS_NN_SETUP_HINT}.{asset_root_hint('stachelhaus_nn')}"
        )
    actual = file_sha256(table)
    if actual != STACHELHAUS_REFERENCE_SHA256:
        return (
            f"Stachelhaus-NN A-domain reference table {table} has sha256 {actual}, not the "
            f"pinned {STACHELHAUS_REFERENCE_SHA256} ({STACHELHAUS_REFERENCE_RECORDS} records "
            f"of {STACHELHAUS_REFERENCE_URL}): {STACHELHAUS_NN_SETUP_HINT} to replace it."
        )
    try:
        load_stachelhaus_reference(table)
    except ValueError as exc:
        return f"Stachelhaus-NN A-domain reference table unusable: {exc}"
    return None


def load_stachelhaus_reference(path: Path | str | None = None) -> list[dict[str, str]]:
    """Load the A-domain reference table (default: :func:`stachelhaus_reference_tsv`), validating every row.

    The table is tab-separated with a 21-column header. A missing file, a header with
    another column count, or a data row whose field count differs from the header raises
    ``ValueError`` naming the offending line, so a truncated or re-vendored table is a
    loud pre-flight failure instead of a silently smaller search space. Blank lines are
    ignored. The checksum is the pre-flight's job (:func:`stachelhaus_reference_problem`).
    """
    p = Path(path).expanduser().resolve() if path else stachelhaus_reference_tsv()
    if not p.is_file():
        raise ValueError(f"A-domain reference table not found: {p} ({STACHELHAUS_NN_SETUP_HINT})")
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
            records.append(dict(zip(header, row, strict=True)))
    return records


#: How the matcher reports a tie and which substrate is the call (T110). Written into every
#: report's ``metadata.stachelhaus_nn.tie_rule``; the rule itself is the one the matcher has always
#: applied (T110 changed no call), and ``docs/chemical_structure.md`` §4.2 states it.
STACHELHAUS_TIE_RULE = (
    "Substrates tied at the best similarity are all listed in stachelhaus_ties (table order). "
    "The call is the first of them: for an exact code match, the substrate of the first table row "
    "carrying that code; for a nearest neighbour, the tied substrate whose first row (any "
    "similarity, code of the query's length) comes first in the table. No probability is invented."
)


@dataclass(frozen=True)
class StachelhausMatch:
    """What :meth:`StachelhausNearestNeighbour.match_a_domain` found for one Stachelhaus code.

    ``substrate`` / ``similarity`` are ``None`` when no code is available or no reference code
    has the query's length. ``alternatives`` are the five best-ranked substrates. ``ties`` lists,
    in table order, every substrate that shares the best similarity (for an exact code match:
    every substrate of the rows carrying that code) and is empty when the best substrate is
    unique; it is not cut at five like ``alternatives``, and ``substrate`` is always its first
    entry when it is not empty (:data:`STACHELHAUS_TIE_RULE`).
    """

    substrate: str | None
    similarity: float | None
    code: str
    alternatives: list[dict[str, Any]]
    ties: list[str]


class StachelhausNearestNeighbour:
    """Nearest-neighbour Stachelhaus-code matcher for NRPS A-domain specificity.

    A FunSuite heuristic (``method`` = ``funsuite-heuristic:stachelhaus-nn``), not an
    upstream tool. The query's 10-residue Stachelhaus code is compared with the 2293
    reference A-domains of MASPR's ``adomain_context_training_data.tsv``, which ``funsuite
    setup`` downloads (:func:`stachelhaus_reference_tsv`): an exact code match returns the
    substrate of the first such row with similarity 1.0, otherwise substrates are ranked by the
    minimum Hamming distance between codes and the similarity is
    ``1 - mismatches / len(code)``. That similarity is not a calibrated probability.

    The table has codes that map to several substrates, and several substrates can share the
    best Hamming distance. Such a tie is never hidden (T110): :meth:`match_a_domain` returns
    every tied substrate, in table order, and the call is the first of them
    (:data:`STACHELHAUS_TIE_RULE`). The rule is the one the matcher applied before the ties were
    reported, so no call changed.
    """

    _instance: ClassVar[StachelhausNearestNeighbour | None] = None

    def __init__(self, ref_tsv_path: Path | str | None = None) -> None:
        self.reference_path = (
            Path(ref_tsv_path).expanduser().resolve()
            if ref_tsv_path
            else stachelhaus_reference_tsv()
        )
        self._ref_data = load_stachelhaus_reference(self.reference_path)
        self.reference_sha256 = file_sha256(self.reference_path)

    @classmethod
    def get_instance(cls) -> StachelhausNearestNeighbour:
        """Shared matcher: the installed table is parsed once per process (again if its location changes)."""
        if cls._instance is None or cls._instance.reference_path != stachelhaus_reference_tsv():
            cls._instance = cls()
        return cls._instance

    @property
    def reference_count(self) -> int:
        """Number of validated reference records."""
        return len(self._ref_data)

    @property
    def reference_rows(self) -> list[dict[str, str]]:
        """The validated reference records (read by the fungal-reference marker of T453; never changed)."""
        return self._ref_data

    @property
    def reference_identity(self) -> dict[str, Any]:
        """Which table this matcher read: the file's own sha256 next to the pinned one, its record
        count and the pinned upstream source (the constants the pre-flight checks, T110)."""
        return {
            "file": STACHELHAUS_REFERENCE_FILE,
            "path": str(self.reference_path),
            "sha256": self.reference_sha256,
            "sha256_pinned": STACHELHAUS_REFERENCE_SHA256,
            "records": self.reference_count,
            "repository": STACHELHAUS_REFERENCE_REPOSITORY,
            "commit": STACHELHAUS_REFERENCE_COMMIT,
            "url": STACHELHAUS_REFERENCE_URL,
        }

    def predict_a_domain(
        self, stachelhaus_code: str | None
    ) -> tuple[str | None, float | None, str, list[dict[str, Any]]]:
        """Return ``(substrate, similarity, code, ranked_alternatives)`` for a Stachelhaus code.

        ``substrate`` and ``similarity`` are ``None`` when no code is available or no
        reference code has the same length; callers then record ``not_computed``. The ties
        are in :meth:`match_a_domain`.
        """
        match = self.match_a_domain(stachelhaus_code)
        return match.substrate, match.similarity, match.code, match.alternatives

    def match_a_domain(self, stachelhaus_code: str | None) -> StachelhausMatch:
        """Match a Stachelhaus code against the table: the call, its alternatives and its ties."""
        code = (stachelhaus_code or "").strip()
        if not code or code == "N/A":
            return StachelhausMatch(None, None, "N/A", [], [])

        exact = list(
            dict.fromkeys(
                row["substrate"]
                for row in self._ref_data
                if row.get("stachelhaus_code") == code and row.get("substrate")
            )
        )
        if exact:
            return StachelhausMatch(
                exact[0],
                1.0,
                code,
                [{"substrate": exact[0], "confidence": 1.0}],
                exact if len(exact) > 1 else [],
            )

        best: dict[str, float] = {}
        for row in self._ref_data:
            rcode = row.get("stachelhaus_code") or ""
            sub = row.get("substrate") or ""
            if not sub or len(rcode) != len(code):
                continue
            mismatches = sum(a != b for a, b in zip(code, rcode, strict=True))
            sim = 1.0 - mismatches / len(code)
            if sim > best.get(sub, -1.0):
                best[sub] = sim
        if not best:
            return StachelhausMatch(None, None, code, [], [])
        # `best` is in the order each substrate first appears in the table and the sort is
        # stable, so substrates with the same similarity stay in that order.
        ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
        alts = [{"substrate": s, "confidence": round(sim, 2)} for s, sim in ranked[:5]]
        tied = [s for s, sim in ranked if sim == ranked[0][1]]
        return StachelhausMatch(
            alts[0]["substrate"], alts[0]["confidence"], code, alts, tied if len(tied) > 1 else []
        )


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
    PKSPredictor values harvested in BGC Mining, or (A domains only) the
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
        """True when the installed reference table is present and every row has 21 fields."""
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

        A domain's ``sequence`` is the translation its producer wrote for it (antiSMASH's
        ``/translation`` of the ``aSDomain``, or the ``sequence`` of a BGC Mining domain entry), or
        ``None`` with ``metadata["sequence_note"]`` saying why (T167): never a slice of the gene
        protein, and never the whole gene protein standing in for a domain. The BGC Mining domain
        entries of antiSMASH, FunBGCeX and f-BGM carry no sequence, so a domain taken from them has
        none. A Pfam accession of the input file is no source (decision 34, T261): the consolidated
        gene carries none.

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
                    seq, seq_meta = self._domain_sequence(
                        h.get("sequence"), SEQUENCE_NOTE_NO_TRANSLATION.format(producer="antiSMASH")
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
                            # the harvester's strand; 0 (its GenBank holds no aSDomain for the domain) leaves
                            # the domain with its gene's, which is 0 itself when the gene's is not recorded
                            strand=int(h.get("strand") or gene.strand),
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
                                **seq_meta,
                            },
                        )
                    )

            # 2. Structured domain annotations in gene.domains (FunBGCeX / BGC Mining)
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
                        dom_source = dom.get("source", DEFAULT_DOMAIN_SOURCE)
                        seq, seq_meta = self._domain_sequence(
                            dom.get("sequence"),
                            SEQUENCE_NOTE_NO_TRANSLATION.format(producer=dom_source),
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
                                    "source": dom_source,
                                    "original_domain": dom_name,
                                    **seq_meta,
                                },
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

    @staticmethod
    def _domain_sequence(own: Any, note: str) -> tuple[str | None, dict[str, str]]:
        """``(sequence, metadata)`` of one catalytic domain: its producer's translation, else ``None`` (T167).

        ``own`` is the amino acid sequence the producer wrote for this domain (antiSMASH's
        ``/translation`` of the ``aSDomain`` feature, or the ``sequence`` of a BGC Mining domain entry):
        returned as written, with no extra key. With none, the sequence is ``None`` and
        ``metadata["sequence_note"]`` (``note``) says why. The sequence is never cut out of the gene
        protein from the domain's coordinates: a genomic offset divided by 3 is not a protein position
        on the minus strand (the N-terminus is at the right end) nor after an intron, and
        :class:`~funsuite_bgc_np.consolidation.models.GeneFeature` keeps no exons to correct it.
        """
        if isinstance(own, str) and own.strip():
            return own, {}
        return None, {"sequence_note": note}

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
                    "method": row.get("method"),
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
                ``'maspr'`` (A domains are left uncalled here for :class:`MasprRunner`,
                which runs next; AT domains keep their antiSMASH value) or
                ``'antismash'`` (antiSMASH values only).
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
            # Set only when the Stachelhaus-NN matcher made this call: the substrates tied with it.
            ties: list[str] | None = None
            # The matcher's answer when it made the headline call (T227: reused for `predictor_calls`).
            nn_match: StachelhausMatch | None = None

            if pred_data:
                substrate = pred_data.get("substrate")
                conf = pred_data.get("confidence")
                alts = pred_data.get("alternative_substrates", [])
                stach = pred_data.get("stachelhaus_code") or stach_in
                tool_label = str(pred_data.get("tool") or "external_predictions")
                raw_method = pred_data.get("method")
                if raw_method:
                    # A file written by `funsuite maspr` carries `upstream:maspr@<commit>`;
                    # an invalid label is a loud error, never rewritten.
                    method = validate_method_label(str(raw_method))
                else:
                    method = None if substrate else METHOD_NOT_COMPUTED
            elif dom.domain_type == "AT" or engine == "antismash":
                # antiSMASH PKSPredictor (AT) / NRPSPredictor (A) values harvested in BGC Mining,
                # or nothing at all: no substrate or confidence is invented here.
                substrate = self._harvested_substrate(dom)
                conf = dom.confidence if substrate else None
                alts = dom.alternative_substrates if substrate else []
                stach = stach_in
                tool_label = dom.tool
                method = None if substrate else METHOD_NOT_COMPUTED
            elif engine == "maspr":
                # A domains belong to MASPR (``MasprRunner`` runs after this runner): no code
                # matching and no antiSMASH value; MASPR relabels every A domain it can call.
                substrate, conf, alts, stach, tool_label = None, None, [], stach_in, dom.tool
                method = METHOD_NOT_COMPUTED
            else:
                harvested = self._harvested_substrate(dom)
                if harvested:
                    substrate = harvested
                    conf = dom.confidence
                    alts = dom.alternative_substrates
                    stach = stach_in
                    tool_label = dom.tool
                else:
                    match = self.matcher.match_a_domain(stach_in)
                    substrate, conf, stach, alts = (
                        match.substrate,
                        match.similarity,
                        match.code,
                        match.alternatives,
                    )
                    tool_label = STACHELHAUS_NN_TOOL
                    method = STACHELHAUS_NN_METHOD if substrate else METHOD_NOT_COMPUTED
                    nn_match = match
                    if substrate:
                        ties = match.ties

            # `stachelhaus_ties` exists exactly on the calls the matcher made in this run: `[]`
            # is a unique best substrate, two or more names the substrates tied with the call.
            predictor_calls = self._predictor_calls(
                dom, engine, stach_in, pred_data, substrate, conf, tool_label, method, nn_match
            )
            metadata: dict[str, Any] = {
                key: value for key, value in dom.metadata.items() if key != "stachelhaus_ties"
            }
            if ties is not None:
                metadata["stachelhaus_ties"] = ties
            updated_domains.append(
                dom.model_copy(
                    update={
                        "predicted_substrate": substrate,
                        "confidence": conf,
                        "signature_code": stach,
                        "alternative_substrates": alts,
                        "tool": tool_label,
                        "method": method,
                        "predictor_calls": predictor_calls,
                        "metadata": {
                            **metadata,
                            "stachelhaus_code": stach,
                            # Provenance the producer wrote alongside the call (a `funsuite maspr`
                            # file carries maspr_ranking / maspr_smiles / maspr_query / maspr_flank):
                            # kept so a round-trip through --maspr-output loses nothing.
                            **(
                                {
                                    key: value
                                    for key, value in pred_data.items()
                                    if key
                                    not in (
                                        "substrate",
                                        "confidence",
                                        "alternative_substrates",
                                        "stachelhaus_code",
                                        "tool",
                                        "method",
                                        "domain_id",
                                        "locus_tag",
                                        "bgc_id",
                                        "stachelhaus_ties",
                                    )
                                }
                                if pred_data
                                else {}
                            ),
                        },
                    }
                )
            )

        return updated_domains

    def _predictor_calls(
        self,
        dom: ADomainFeature,
        engine: str,
        stach_in: str,
        pred_data: dict[str, Any] | None,
        substrate: str | None,
        conf: float | None,
        tool_label: str,
        method: str | None,
        nn_match: StachelhausMatch | None,
    ) -> list[PredictorCall]:
        """Every predictor that called ``dom``, in the order the engine prefers them (T227, decision D17).

        The headline (``predicted_substrate``, ``tool``, ``method``) is unchanged and is the first call. The list adds
        the calls the engine did not need but its predictors made: an external predictions file's call, antiSMASH's
        non-``X`` consensus (an A domain under ``engine="maspr"`` is MASPR's alone) and, for an A domain under
        ``ensemble`` / ``raichu``, the Stachelhaus-NN match (``nn_match`` when it made the headline, else a lookup in
        the table the pre-flight verified; a checkout without the table records no Stachelhaus-NN call). Each
        call keeps the confidence its predictor gave: antiSMASH's constant ``1.0`` for a non-``X`` consensus and
        the Stachelhaus similarity are not probabilities, and a MASPR ranking has none.
        """
        calls: list[tuple[str, str | None, str, float | None]] = []
        file_join: str | None = None
        if pred_data and substrate:
            calls.append((tool_label, method, substrate, conf))
            # T774: a `funsuite maspr` file says how a call was joined to a domain with no sequence of its own (`maspr_join_method`); the call keeps it
            raw_join = pred_data.get("maspr_join_method")
            file_join = validate_method_label(str(raw_join)) if raw_join else None
        harvested = self._harvested_substrate(dom)
        if harvested and dom.tool.startswith("antiSMASH") and not (dom.domain_type == "A" and engine == "maspr"):
            calls.append((dom.tool, None, harvested, dom.confidence))
        if dom.domain_type == "A" and engine in ("ensemble", "raichu"):
            match = nn_match
            if match is None:
                try:
                    match = self.matcher.match_a_domain(stach_in)
                except ValueError:  # no usable reference table: the pre-flight refuses the run before this point
                    match = None
            if match is not None and match.substrate:
                calls.append((STACHELHAUS_NN_TOOL, STACHELHAUS_NN_METHOD, match.substrate, match.similarity))
        return [
            PredictorCall(
                tool=tool,
                method=call_method,
                substrate=call_substrate,
                confidence=call_conf,
                rank=rank,
                score_type=score_type_for(tool),  # T453: what `confidence` is, on every call
                join_method=file_join if rank == 1 and pred_data and substrate else None,
            )
            for rank, (tool, call_method, call_substrate, call_conf) in enumerate(calls, start=1)
        ]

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
# 5b. MASPR RUNNER (upstream deep-learning A-domain predictor, T37)
# ==============================================================================


class MasprGene(NamedTuple):
    """One gene MASPR is asked about (T774): its uncalled A domains and the protein they are read in."""

    locus_tag: str
    domains: list[ADomainFeature]
    #: The gene's whole protein, or ``None`` when neither the antiSMASH harvest nor the BGC Mining GenBank holds one.
    protein: str | None
    #: True when the protein is the GenBank's: the harvest held none, so the domains come from a BGC Mining domain entry (f-BGM, FunBGCeX).
    from_genbank: bool = False
    #: Why the GenBank gave no protein (``None``: no GenBank was named, or the harvest had one).
    why_none: str | None = None


class MasprRunner(BaseTierATool):
    """A-domain substrates from upstream MASPR (``--engine maspr``, ``funsuite maspr``), run locally by a driver.

    Extracts nothing itself: it relabels the A domains :class:`StachelhausNnRunner` isolated.

    **What is sent.** Upstream's documented input is a gene protein sequence ("all A-domains
    in a given gene sequence", upstream ``README.md``): its ``aden_predict`` binary aligns the
    query against its reference adenylation domain and returns one A-domain per hit, and
    upstream answers one ranked label list per hit, in protein order. So each gene's protein is
    sent once and the answers are aligned by position with Chemical Structure's A domains of that gene.
    The protein is the parent CDS translation harvested from the antiSMASH GenBank (the
    harvest's ``protein``, :meth:`harvested_proteins`); the consolidated gene carries none (T356).
    **A gene the harvest holds none of (T774, the user's answer of 2026-11-10: "yes")** has its ``/translation`` in the GenBank BGC Mining
    wrote beside its report, read through the same :class:`GenbankProteins` as PARAS's (:func:`gene_proteins`, once per sample), so MASPR and
    PARAS are asked about the same whole proteins again. The domains of such a gene come from a BGC Mining domain entry (f-BGM, FunBGCeX):
    they have no sequence of their own, so no window and no place in the protein. Such a domain takes the whole-protein answer **only when
    the protein holds exactly one A domain both for MASPR and for Chemical Structure**, and the call has ``join_method``
    :data:`MASPR_SINGLE_A_DOMAIN_JOIN` (the substrate's ``method`` stays ``upstream:maspr@<commit>``); any other count joins nothing and the
    note gives both counts. A gene the harvest covers is joined as before (by position, then by window).

    **Why a window is the fallback.** ``aden_predict`` only recognises a *complete* adenylation
    domain: on MASPR's own training records it reproduces their published Stachelhaus codes
    from sequences of ~550-575 aa, while antiSMASH's ``AMP-binding`` feature covers only
    ~300-400 aa and is rejected with "no alignment to a domain found". Upstream's extractor is
    also lossy on long multi-modular fungal NRPS proteins (it found 1 of 5 annotated A domains
    in a 5,714 aa protein of *P. cf. maximae*). When the whole-protein answer does not match
    the domains Chemical Structure isolated, each domain is therefore retried on its own **window of the
    same protein**: the antiSMASH feature extended downstream by :attr:`flank` residues
    (default :data:`MASPR_DEFAULT_FLANK`), which is what makes the domain complete enough for
    upstream to align; the answer is accepted only when exactly one A-domain comes back. This
    selects *which slice of the protein upstream sees* and computes nothing itself.

    A domain with no protein at all falls back to its own antiSMASH sub-sequence, which
    upstream usually rejects as too short. Anything upstream did not call keeps
    ``predicted_substrate = null`` and ``method = not_computed``, with the reason in
    ``metadata.maspr_note`` and in :attr:`warnings`. AT domains are never touched.

    Every value MASPR produced is labelled ``tool = "MASPR"`` and
    ``method = upstream:maspr@<commit of the clone>``. ``confidence`` is always ``None``,
    because upstream returns a ranking and no probability; the ranking is kept in
    ``metadata.maspr_ranking`` (labels 2..k also in ``alternative_substrates``) and the
    upstream SMILES of the top label in ``metadata.maspr_smiles``.

    **How upstream is run (T190, T194).** No server: a :class:`~funsuite_bgc_np.maspr.MasprDriver`
    starts one batch driver process with the helper environment's interpreter (``env`` /
    ``FUNSUITE_MASPR_ENV``), which loads ESM-2 650M once and answers every sequence of its batch
    by calling upstream's route function. The window retry depends on the whole-protein answer,
    so :meth:`prepare` sends each gene's protein **with the windows of its domains as follow-up
    queries** (:class:`~funsuite_bgc_np.maspr.MasprQuery`): the driver asks them only when its
    answer for the protein is a refusal or ranks another number of A-domains than Chemical Structure isolated,
    which is the test :meth:`_whole_protein_rankings` applies afterwards. A sample therefore takes
    **one** driver process, one load of the model, whether or not its genes match.
    :meth:`predict` runs :meth:`prepare` for its own BGC first (a no-op for what is answered), so
    the orchestrator that prepares the whole sample up front makes no further process; the
    answers are kept per sequence until :meth:`close`. A ``driver`` (and ``smiles_table``) can be
    injected instead, which is how the tests mock the process.
    """

    def __init__(
        self,
        k: int = MASPR_DEFAULT_K,
        flank: int = MASPR_DEFAULT_FLANK,
        env: str | Path | None = None,
        root: Path | str | None = None,
        driver: MasprDriver | None = None,
        smiles_table: dict[str, str] | None = None,
        threads: int | None = None,
        time_limit: TimeLimit | None = None,
        on_line: Callable[[str], None] | None = None,
    ) -> None:
        if int(k) < 1:
            raise ValueError(f"MASPR k must be >= 1, got {k!r}")
        if int(flank) < 0:
            raise ValueError(f"MASPR flank must be >= 0, got {flank!r}")
        self.k = int(k)
        self.flank = int(flank)
        self.env = env
        self.root = Path(root).expanduser().resolve() if root else maspr_root()
        self.threads = threads
        #: Bounds every driver process this runner starts (``None``: each gets a fresh
        #: ``TOOL_TIMEOUTS_MIN["maspr"]`` budget); Chemical Structure and ``funsuite maspr`` set one budget.
        self.time_limit = time_limit
        #: Receives every output line of the driver (the caller's run log); they also go to the logger.
        self.on_line = on_line
        self._driver = driver
        self._smiles_table = smiles_table
        self._version: str | None = None
        #: Upstream's answer per protein sequence sent so far (``k`` is fixed per runner).
        self._answers: dict[str, QueryAnswer] = {}
        self.warnings: list[dict[str, Any]] = []
        #: ``domain_id`` of every A domain that took the whole-protein answer by the single-A-domain rule (T774); kept, like
        #: :attr:`warnings`, until the report is written (``close`` forgets the answers, not what the report counts).
        self.joined_single_a_domain: set[str] = set()

    @property
    def name(self) -> str:
        return MASPR_TOOL

    @property
    def version(self) -> str:
        """Commit of the upstream clone that serves the predictions (the pinned SHA when unreadable)."""
        if self._version is None:
            self._version = clone_commit(self.root) or MASPR_PINNED_SHA
        return self._version

    @property
    def method_label(self) -> str:
        return upstream_method("maspr", self.version)

    def is_available(self) -> bool:
        """True when a driver is injected, or the assets and the helper environment are present."""
        if self._driver is not None:
            return True
        python = maspr_env_python(self.env)
        return not missing_maspr_assets(self.root) and python is not None and python.is_file()

    def extract_features(self, bgc: ConsolidatedBGC) -> list[ADomainFeature]:
        """MASPR extracts no domains: the Stachelhaus-NN runner isolates them."""
        return []

    def parse_output(self, output_path: Path | str) -> dict[str, dict[str, Any]]:
        """Rows of a ``funsuite maspr`` JSON keyed by ``domain_id`` (the ``--maspr-output`` format)."""
        p = Path(output_path).expanduser().resolve()
        if not p.is_file():
            raise FileNotFoundError(f"MASPR predictions file not found: {p}")
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        rows = data.get("predictions", []) if isinstance(data, dict) else []
        return {str(r["domain_id"]): r for r in rows if isinstance(r, dict) and r.get("domain_id")}

    # -- driver -------------------------------------------------------------------------------

    def driver(self) -> MasprDriver:
        """The batch driver of the helper environment (made on first use; nothing starts yet)."""
        if self._driver is None:
            self._driver = MasprDriver(
                root=self.root,
                python=maspr_env_python(self.env),
                threads=self.threads,
                time_limit=self.time_limit,
                log=logger,
                on_line=self.on_line,
            )
        return self._driver

    def close(self) -> None:
        """Forget the answers kept for this sample (no process outlives a driver run)."""
        self._answers.clear()

    # -- prediction ---------------------------------------------------------------------------

    @property
    def smiles_table(self) -> dict[str, str]:
        """Upstream ``sub_to_smiles`` (imported from the clone's ``substrate_smiles.py``)."""
        if self._smiles_table is None:
            self._smiles_table = load_upstream_substrate_smiles(self.root)
        return self._smiles_table

    def _warn(self, bgc_id: str | None, domain_id: str | None, message: str) -> None:
        logger.warning("MASPR: %s%s", f"{domain_id}: " if domain_id else "", message)
        self.warnings.append(
            {"stage": "maspr", "bgc_id": bgc_id, "domain_id": domain_id, "message": message}
        )

    @staticmethod
    def _unplaced_note(dom: ADomainFeature, locus_tag: str, found: int, isolated: int) -> str:
        """Why a domain with no sequence of its own, in a gene whose protein is the GenBank's, took no call (T774): both counts."""
        return (
            f"MASPR found {found} A-domain(s) in {locus_tag}, Chemical Structure isolated {isolated}, and the A domain {dom.domain_id} has no "
            "sequence of its own, so it cannot be placed in the protein: a domain with no sequence is joined only when each count is "
            "exactly one (its domains are never paired by order)"
        )

    @staticmethod
    def harvested_proteins(
        antismash_data: dict[str, list[dict[str, Any]]] | None,
    ) -> dict[str, str]:
        """``{locus_tag: parent CDS translation}`` from a BGC Mining antiSMASH harvest: the one source of a gene's protein.

        The protein MASPR and PARAS are sent. The consolidated gene carries no translation (decision 34:
        ``GeneFeature.annotations`` holds CoreFinder's labels only), so none is read from it (T356). Read
        straight from the harvest, never stored on the domain records: a multi-modular NRPS protein is
        thousands of residues and would be repeated into ``chemical_structure.json`` once per domain of
        every BGC that holds the gene.
        """
        proteins: dict[str, str] = {}
        for locus, entries in (antismash_data or {}).items():
            for entry in entries:
                protein = entry.get("protein")
                if isinstance(protein, str) and protein.strip():
                    proteins[locus] = protein.strip()
                    break
        return proteins

    def _domain_query(
        self, dom: ADomainFeature, protein: str | None
    ) -> tuple[str | None, str]:
        """``(sequence, mode)`` to retry one domain with: a protein window, else its own slice.

        The window starts at the antiSMASH domain inside ``protein`` and extends
        :attr:`flank` residues past its end, because ``aden_predict`` aligns only a complete
        adenylation domain (see the class docstring). Falls back to the domain's own
        sub-sequence when it cannot be located in the protein.
        """
        sub_seq = (dom.sequence or "").strip()
        if protein and sub_seq and sub_seq != protein:
            start = protein.find(sub_seq)
            if start >= 0:
                end = min(len(protein), start + len(sub_seq) + self.flank)
                return protein[start:end], "window"
        if not sub_seq or sub_seq == protein:
            return None, "none"
        return sub_seq, "domain"

    def _ensure(self, sequences: Iterable[str]) -> None:
        """Have upstream's answer for every sequence: one driver process for those not answered yet.

        :meth:`prepare` answers everything :meth:`predict` asks, so this is the safety net of a
        sequence nobody prepared, or whose follow-up the driver judged unnecessary while
        :meth:`_whole_protein_rankings` did not (the two tests disagree): it costs one more load of
        the model, so it says so.
        """
        missing = [seq for seq in dict.fromkeys(sequences) if seq not in self._answers]
        if missing:
            logger.warning(
                "MASPR: %d sequence(s) were not in the prepared batch; asking them in a driver "
                "process of their own (one more load of the model)",
                len(missing),
            )
            self._answers.update(self.driver().ask([MasprQuery(seq) for seq in missing], self.k))

    def _query(self, sequence: str) -> QueryAnswer:
        """Ranked labels per A-domain of ``sequence``, or upstream's own message when it refused it.

        A refusal (``No A-domains found in the input sequence.``, ``Error in 'aden_predict': ...``)
        is data about that sequence and is returned as text; a driver that fails as a whole raises
        ``MasprDriverError`` and aborts the run. The answer was normally fetched by :meth:`prepare`;
        a sequence nobody prepared is sent now, alone, in a process of its own.
        """
        self._ensure([sequence])
        return self._answers[sequence]

    def _gene_groups(
        self,
        bgc: ConsolidatedBGC,
        domains: Sequence[ADomainFeature],
        antismash_data: dict[str, list[dict[str, Any]]] | None,
        genbank: GenbankProteins | None = None,
    ) -> list[MasprGene]:
        """The genes of ``bgc`` that hold some of ``domains``' uncalled A domains, each with its protein.

        The protein is the gene's parent CDS translation in the antiSMASH harvest (:meth:`harvested_proteins`), else, for a gene the
        harvest holds none of, its ``/translation`` in the GenBank BGC Mining wrote (``genbank``, T774: :func:`gene_proteins`, the one place
        PARAS finds its proteins too), else ``None`` (with the GenBank's reason when ``genbank`` was asked).

        A domain that already carries a substrate was supplied by an external predictions file
        (``--maspr-output``), which every engine applies first: it is never re-queried and never
        overwritten. Under ``engine="maspr"`` the specificity runner has set every other A domain
        to ``None``, so what is left here is exactly what the file did not cover.
        """
        by_gene: dict[str, list[ADomainFeature]] = {}
        for dom in domains:
            if dom.domain_type == "A" and not dom.predicted_substrate:
                by_gene.setdefault(dom.locus_tag, []).append(dom)
        found = gene_proteins(bgc, list(by_gene), antismash_data, genbank)
        return [
            MasprGene(
                locus_tag,
                doms,
                found.proteins.get(locus_tag),
                locus_tag in found.from_genbank,
                found.why_none.get(locus_tag),
            )
            for locus_tag, doms in by_gene.items()
        ]

    def _whole_protein_rankings(
        self, doms: Sequence[ADomainFeature], protein: str | None
    ) -> list[list[str]] | None:
        """The whole-protein answer when upstream found exactly the A domains Chemical Structure isolated, else ``None``."""
        answer = self._answers.get(protein) if protein else None
        return answer if isinstance(answer, list) and len(answer) == len(doms) else None

    def _retries(
        self, doms: Sequence[ADomainFeature], protein: str | None
    ) -> list[tuple[ADomainFeature, str | None, str]]:
        """``(domain, sequence, mode)`` of each domain retried on its own slice of the protein."""
        return [(dom, *self._domain_query(dom, protein)) for dom in doms]

    def _plan(
        self,
        items: Iterable[tuple[ConsolidatedBGC, Sequence[ADomainFeature]]],
        antismash_data: dict[str, list[dict[str, Any]]] | None,
        genbank: GenbankProteins | None = None,
    ) -> list[MasprQuery]:
        """The driver queries :meth:`predict` over ``items`` needs and nobody has answered yet.

        Per gene with a protein: the protein, expecting as many A-domains as Chemical Structure isolated, with
        the slice of each of those domains as its follow-ups (:meth:`_retries`). Per gene with no
        protein: its domains' own slices, asked outright (nothing to compare them with). A gene
        shared by overlapping BGCs gives the same query, kept once (key: protein, expected count,
        slices); sequences already answered are left out.
        """
        plan: dict[tuple[str, int | None, tuple[str, ...]], MasprQuery] = {}
        for bgc, domains in items:
            for gene in self._gene_groups(bgc, domains, antismash_data, genbank):
                doms, protein = gene.domains, gene.protein
                slices = tuple(
                    dict.fromkeys(
                        query
                        for _dom, query, _mode in self._retries(doms, protein)
                        if query and query not in self._answers
                    )
                )
                if protein and protein not in self._answers:
                    plan.setdefault((protein, len(doms), slices), MasprQuery(protein, len(doms), slices))
                elif slices and self._whole_protein_rankings(doms, protein) is None:
                    # no protein to compare with, or one answered earlier that did not match while
                    # its slices were never asked: the slices are asked outright
                    plan.update({(piece, None, ()): MasprQuery(piece) for piece in slices})
        return list(plan.values())

    def prepare(
        self,
        items: Iterable[tuple[ConsolidatedBGC, Sequence[ADomainFeature]]],
        antismash_data: dict[str, list[dict[str, Any]]] | None = None,
        genbank: GenbankProteins | None = None,
    ) -> None:
        """Fetch upstream's answers for every query :meth:`predict` will make over ``items``.

        ``items`` are ``(bgc, domains)`` pairs as :meth:`predict` takes them. One driver process,
        which loads the model once (T194): it is asked every gene's protein and, as that protein's
        follow-ups, the windows (or own slices) of its domains, which it asks only for a gene whose
        answer did not match the A domains Chemical Structure isolated, the case in which :meth:`predict` would
        ask for them next. What is already answered is not sent again, so calling this twice, or
        per BGC, costs nothing (and no process when nothing is missing).
        """
        plan = self._plan(items, antismash_data, genbank)
        if plan:
            self._answers.update(self.driver().ask(plan, self.k))

    def predict(
        self,
        bgc: ConsolidatedBGC,
        domains: list[ADomainFeature],
        precomputed_file: Path | str | None = None,
        antismash_data: dict[str, list[dict[str, Any]]] | None = None,
        genbank: GenbankProteins | None = None,
        **kwargs: Any,
    ) -> list[ADomainFeature]:
        """Relabel every uncalled A domain MASPR can call; leave the rest ``not_computed``.

        Domains an external predictions file already filled keep that file's values.
        ``antismash_data`` is the BGC Mining harvest, whose parent CDS translations are the protein
        sequences sent to upstream (the consolidated gene carries none); ``genbank`` (T774) is the BGC Mining GenBank,
        the protein of a gene the harvest holds none of.
        """
        if not domains:
            return []
        a_domains = [
            d for d in domains if d.domain_type == "A" and not d.predicted_substrate
        ]
        if not a_domains:
            return list(domains)

        self.prepare([(bgc, domains)], antismash_data, genbank)
        groups = self._gene_groups(bgc, domains, antismash_data, genbank)
        # What the answers call for and the driver did not ask (the safety net: the driver's test and
        # `_whole_protein_rankings` agree, so this finds everything answered) goes in one process.
        self._ensure(
            query
            for gene in groups
            if self._whole_protein_rankings(gene.domains, gene.protein) is None
            for _dom, query, _mode in self._retries(gene.domains, gene.protein)
            if query
        )
        calls: dict[str, tuple[list[str], str]] = {}
        notes: dict[str, str] = {}
        single_a_domain: set[str] = set()
        for gene in groups:
            locus_tag, doms, protein = gene.locus_tag, gene.domains, gene.protein
            gene_result: QueryAnswer | None = self._query(protein) if protein else None
            whole = self._whole_protein_rankings(doms, protein)
            if whole is not None:
                for dom, ranking in zip(doms, whole, strict=True):
                    if gene.from_genbank and not _own_sequence(dom):
                        # T774: a domain of a BGC Mining domain entry has no place in the protein; it takes the answer
                        # only as the one A domain of a protein in which MASPR found one (the counts are equal here)
                        if len(doms) == 1:
                            calls[dom.domain_id] = (ranking, "gene")
                            single_a_domain.add(dom.domain_id)
                        else:
                            notes[dom.domain_id] = self._unplaced_note(dom, locus_tag, len(whole), len(doms))
                        continue
                    calls[dom.domain_id] = (ranking, "gene")
                continue
            for dom, query, mode in self._retries(doms, protein):
                if not query:
                    if isinstance(gene_result, list):
                        notes[dom.domain_id] = (
                            self._unplaced_note(dom, locus_tag, len(gene_result), len(doms))
                            if gene.from_genbank and not _own_sequence(dom)
                            else f"MASPR found {len(gene_result)} A-domain(s) in {locus_tag}, Chemical Structure "
                            f"isolated {len(doms)}, and the domain has no sequence to retry with"
                        )
                    elif isinstance(gene_result, str):
                        notes[dom.domain_id] = gene_result
                    elif gene.why_none:
                        notes[dom.domain_id] = (
                            f"no protein sequence for {locus_tag}: the antiSMASH harvest holds none and {gene.why_none}: MASPR was not asked about it"
                        )
                    else:
                        notes[dom.domain_id] = f"no protein sequence for {locus_tag}"
                    continue
                result = self._query(query)
                if isinstance(result, str):
                    notes[dom.domain_id] = result
                elif len(result) == 1:
                    calls[dom.domain_id] = (result[0], mode)
                else:
                    notes[dom.domain_id] = (
                        f"MASPR found {len(result)} A-domain(s) in the {mode} sequence of "
                        f"{dom.domain_id}; expected exactly 1"
                    )

        queried = {d.domain_id for d in a_domains}
        updated: list[ADomainFeature] = []
        for dom in domains:
            if dom.domain_type != "A" or dom.domain_id not in queried:
                updated.append(dom)
                continue
            ranking, mode = calls.get(dom.domain_id, ([], ""))
            if not ranking:
                note = notes.get(dom.domain_id, "MASPR returned an empty ranking")
                self._warn(bgc.consolidated_id, dom.domain_id, note)
                updated.append(
                    dom.model_copy(
                        update={
                            "predicted_substrate": None,
                            "confidence": None,
                            "alternative_substrates": [],
                            "method": METHOD_NOT_COMPUTED,
                            "metadata": {**dom.metadata, "maspr_note": note},
                        }
                    )
                )
                continue
            top = ranking[0]
            if dom.domain_id in single_a_domain:
                self.joined_single_a_domain.add(dom.domain_id)
            smiles = self.smiles_table.get(top)
            if smiles is None:
                self._warn(
                    bgc.consolidated_id,
                    dom.domain_id,
                    f"label {top!r} is not in the upstream substrate_smiles.py table",
                )
            updated.append(
                dom.model_copy(
                    update={
                        "predicted_substrate": top,
                        "confidence": None,
                        "alternative_substrates": [
                            {"substrate": label, "confidence": None, "rank": rank}
                            for rank, label in enumerate(ranking[1:], start=2)
                        ],
                        "tool": MASPR_TOOL,
                        "method": self.method_label,
                        "predictor_calls": [
                            PredictorCall(
                                tool=MASPR_TOOL,
                                method=self.method_label,
                                substrate=top,
                                confidence=None,
                                rank=1,
                                score_type=score_type_for(MASPR_TOOL),
                                join_method=MASPR_SINGLE_A_DOMAIN_JOIN if dom.domain_id in single_a_domain else None,
                            )
                        ],
                        "metadata": {
                            **dom.metadata,
                            "maspr_ranking": list(ranking),
                            "maspr_smiles": smiles,
                            "maspr_query": mode,
                            "maspr_k": self.k,
                            "maspr_flank": self.flank if mode == "window" else None,
                            # T774: only a domain joined by the single-A-domain rule says so (every other call is what it was)
                            **({"maspr_join_method": MASPR_SINGLE_A_DOMAIN_JOIN} if dom.domain_id in single_a_domain else {}),
                        },
                    }
                )
            )
        return updated


# ==============================================================================
# 5c. PARAS / PARASECT RUNNER (upstream random-forest A-domain predictors, T232, T243)
# ==============================================================================


def locus_proteins(
    loci: Collection[str],
    antismash_data: dict[str, list[dict[str, Any]]] | None,
) -> dict[str, str]:
    """``{locus_tag: protein}`` for the genes ``loci`` that have one: the parent CDS translation of the antiSMASH harvest
    (:meth:`MasprRunner.harvested_proteins`). For a gene the harvest holds none of, :func:`gene_proteins` adds the GenBank BGC Mining
    wrote (T765, :class:`GenbankProteins`): the one place PARAS and MASPR find a gene's protein (T774)."""
    harvested = MasprRunner.harvested_proteins(antismash_data)
    return {locus_tag: harvested[locus_tag] for locus_tag in sorted(set(loci)) if locus_tag in harvested}


def gene_places(bgc: ConsolidatedBGC, loci: Collection[str]) -> dict[str, tuple[str, int, int]]:
    """``{locus_tag: (scaffold, start, end)}`` of the genes ``loci`` of ``bgc`` (1-based inclusive, as the consolidation recorded them)."""
    wanted = set(loci)
    return {gene.locus_tag: (bgc.scaffold, gene.start, gene.end) for gene in bgc.genes if gene.locus_tag in wanted}


class GeneProteins(NamedTuple):
    """What :func:`gene_proteins` found for some genes of one BGC."""

    #: ``{locus_tag: protein}`` of the genes that have one, wherever it came from.
    proteins: dict[str, str]
    #: The locus tags whose protein is the GenBank's (the antiSMASH harvest held none).
    from_genbank: frozenset[str]
    #: ``{locus_tag: why}`` of the genes the GenBank was asked about and gave no protein for.
    why_none: dict[str, str]


def gene_proteins(
    bgc: ConsolidatedBGC,
    loci: Collection[str],
    antismash_data: dict[str, list[dict[str, Any]]] | None,
    genbank: GenbankProteins | None,
) -> GeneProteins:
    """The whole proteins of the genes ``loci`` of ``bgc``: the one place PARAS and MASPR get theirs (T765, T774).

    The parent CDS translation of the antiSMASH harvest when it has one (:func:`locus_proteins`), else, for a gene the harvest holds none of,
    its ``/translation`` in the GenBank BGC Mining wrote (``genbank``, one :class:`GenbankProteins` per sample, read once). A gene with
    neither keeps the GenBank's reason. With no GenBank named (``genbank`` is ``None`` or names no file) the harvest's proteins alone are
    returned and nothing is said about the others.
    """
    proteins = locus_proteins(loci, antismash_data)
    missing = sorted(set(loci) - set(proteins))
    if not missing or genbank is None or genbank.genbank is None:
        return GeneProteins(proteins, frozenset(), {})
    genbank.load(gene_places(bgc, missing))
    from_genbank: set[str] = set()
    why_none: dict[str, str] = {}
    for locus_tag in missing:
        protein, why = genbank.protein_of(locus_tag)
        if protein:
            proteins[locus_tag] = protein
            from_genbank.add(locus_tag)
        elif why:
            why_none[locus_tag] = why
    return GeneProteins(proteins, frozenset(from_genbank), why_none)


def _own_sequence(dom: ADomainFeature) -> bool:
    """Does the domain carry the sequence its producer wrote for it (antiSMASH's translation of the ``aSDomain``)? A BGC Mining domain entry (f-BGM, FunBGCeX) does not."""
    return bool((dom.sequence or "").strip())


class GenbankProteins:
    """The proteins of genes the antiSMASH harvest holds none of, read from the GenBank BGC Mining wrote beside its report (T765, the user's answer
    of 2026-11-08: "give PARAS the protein"; MASPR reads it too since T774, the user's answer of 2026-11-10: one instance per sample, shared).

    The harvest keeps the translation of a gene only when antiSMASH's region file holds the gene. A gene a BGC Mining domain entry (f-BGM, FunBGCeX)
    names, in a BGC antiSMASH did not predict, has none, although the GenBank BGC Mining wrote holds its ``/translation``: the input's own, identity
    data, the very one BGC Annotate reads (:func:`~funsuite_bgc_np.consolidation.genome_io.read_gene_translations`, matched by locus tag, record and
    span). Read once for all the genes asked, in one pass; a gene it has no protein for keeps the reason, so PARAS's and MASPR's note says why. With
    no GenBank named (a library call that gave none) nothing is read and nothing is said.
    """

    def __init__(self, genbank: Path | str | None = None) -> None:
        self.genbank: Path | None = Path(genbank) if genbank else None
        self._asked: set[str] = set()
        self._found: dict[str, tuple[str | None, str | None]] = {}
        #: Why the file itself could not give any gene (missing, unreadable, no record); ``None`` when it was read.
        self.problem: str | None = None

    def load(self, wanted: Mapping[str, tuple[str, int, int]]) -> None:
        """Read the proteins of the genes ``wanted`` (locus tag -> scaffold, start, end; 1-based inclusive) not read yet, in one pass."""
        todo = {tag: place for tag, place in wanted.items() if tag not in self._asked}
        if not todo or self.genbank is None:
            return
        self._asked.update(todo)
        try:
            if not self.genbank.is_file():
                raise OSError(f"{self.genbank.name} is not there")
            found = read_gene_translations(self.genbank, todo)
        except GenBankHoldsNoRecord:
            self.problem = f"{self.genbank.name} holds no GenBank record"
            return
        except (OSError, ValueError) as exc:
            self.problem = f"{self.genbank.name} could not be read ({error_text(exc)})"
            return
        for tag in todo:
            _protein_id, translation, why = found.get(tag, (None, None, f"it has no CDS with locus tag {tag} at that place"))
            self._found[tag] = (translation.strip() if translation and translation.strip() else None, why)

    def protein_of(self, locus_tag: str) -> tuple[str | None, str | None]:
        """``(protein, None)``, or ``(None, why there is none)``; ``(None, None)`` when nothing was asked or no GenBank is named."""
        if self.genbank is None or locus_tag not in self._asked:
            return None, None
        if self.problem is not None:
            return None, self.problem
        protein, why = self._found.get(locus_tag, (None, None))
        if protein:
            return protein, None
        return None, f"{self.genbank.name} has no protein for it ({why or 'no /translation'})"


class ParasRunner:
    """PARAS / PARASECT calls on the A domains Chemical Structure isolated: a fourth predictor of ``predictor_calls`` (T243, D13, D17, D19).

    **On by default since T453** (board decision 56; ``funsuite chemical-structure --no-paras``, ``chemical_structure.paras.enabled: false``, the launcher's
    box unticked turn it off): a run that does not ask for it makes no :class:`ParasRunner`; it was opt-in at T243. The model is ``paras`` (the standard PARAS model, 37
    substrates) unless ``--paras-model`` names another of :data:`~funsuite_bgc_np.paras.PARAS_MODEL_KEYS`.

    **What is asked.** Whole proteins, never a cut domain (a partial domain reads differently on its own: guide §4.3b): the
    proteins of the cores the structure route lets an A-domain predictor read (:attr:`RoutingResult.maspr_loci`, the ones
    MASPR is sent), with the protein MASPR is sent (:func:`locus_proteins`). :meth:`prepare` sends every protein of the sample
    to **one** driver process (:class:`~funsuite_bgc_np.paras.ParasDriver`, the model loaded once, no network); a protein
    asked again is answered from what was kept, and a protein nobody prepared is sent in a process of its own.

    **The join.** Upstream finds the A domains of a protein itself and numbers them from the N terminus (``domain_nr``). They
    are joined to Chemical Structure's A domains of that protein by ``(locus_tag, domain_nr)``: Chemical Structure's domains are numbered by where their
    own sequence (antiSMASH's translation of the ``aSDomain``) lies in the protein, and every pair must overlap in the protein
    (1-based inclusive residues, the check). A protein whose PARAS domains are not exactly Chemical Structure's (another count, a domain
    that cannot be placed in the protein, a pair that does not overlap) gets **no** PARAS call on any of its domains, never a
    pairing by order alone: each of them carries the reason in ``metadata.paras_note`` and the BGC a ``paras`` entry of
    ``chemical_structure_warnings``.

    **The protein, and a domain with no sequence of its own (T765, the user's answer of 2026-11-08: "give PARAS the protein").** The
    protein is the gene's translation in the antiSMASH harvest, else, for a gene the harvest holds none of, its ``/translation`` in the
    GenBank BGC Mining wrote beside its report (:class:`GenbankProteins`). A domain taken from a BGC Mining domain entry (f-BGM, FunBGCeX)
    has no sequence and its coordinates are the gene's, which place nothing in a protein (an offset in nucleotides ignores the strand
    and the introns), so the usual join cannot place it. Such a domain joins **only when the protein holds exactly one A domain both for
    PARAS and for Chemical Structure**: the only A domain of the protein is the only one PARAS found. The call then has
    ``join_method`` :data:`PARAS_SINGLE_A_DOMAIN_JOIN` (``funsuite-heuristic:paras-single-a-domain-join``) and the domain's
    ``paras_domain`` has no Chemical Structure residues and the same method. Any other count joins nothing and the note says the counts.

    **The call.** ``PredictorCall(tool="PARAS", method="upstream:paras@2.0.2-zenodo-18682178", substrate, confidence,
    rank)``, ranked **after** every call the run already made (antiSMASH's consensus, the Stachelhaus-NN match, a
    ``--maspr-output`` file's or MASPR's call): it never displaces another predictor's rank in ``predictor_calls``; the structure's own
    order (:mod:`~funsuite_bgc_np.substrate_selection`) puts it first while its vote fraction is at or above the floor. ``substrate`` is PARAS's own word (``proline``,
    ``anthranilic acid``), ``confidence`` its own number for the call, never rescaled, and ``score_type`` says which number it is
    (``vote_fraction`` for PARAS, ``interaction_probability`` for PARASECT); ``alternatives`` holds the substrates of its top
    ``top_n`` that a vote fraction of 0.05 or more allows, at most 3 (the whole ranking is in ``metadata.paras_domain.ranked``), which D19 adds
    to the alternative assemblies only while the combinations fit the cap. Which call the structure *uses* is the selection rule's. A domain
    no other predictor called takes PARAS's call as its headline (``tool = PARAS``), as it takes the Stachelhaus-NN match
    when antiSMASH has none. ``metadata.paras_domain`` keeps what upstream said about the domain (its number, its residues,
    the matched Chemical Structure residues, its signatures and the SMILES of the call).
    """

    def __init__(
        self,
        model: str = PARAS_DEFAULT_MODEL,
        top_n: int = PARAS_DEFAULT_TOP_N,
        root: Path | str | None = None,
        driver: ParasDriver | None = None,
        threads: int | None = None,
        time_limit: TimeLimit | None = None,
        on_line: Callable[[str], None] | None = None,
    ) -> None:
        if model not in PARAS_MODEL_KEYS:
            raise ValueError(f"unknown PARAS model {model!r}: expected one of {', '.join(PARAS_MODEL_KEYS)}")
        if int(top_n) < 1:
            raise ValueError(f"PARAS top_n must be >= 1, got {top_n!r}")
        self.model = model
        self.top_n = int(top_n)
        self.root = Path(root).expanduser().resolve() if root else paras_root()
        self.threads = threads
        #: Bounds every driver process this runner starts (``None``: each gets a fresh ``TOOL_TIMEOUTS_MIN["paras"]``
        #: budget); Chemical Structure gives it its own budget, ``timeouts.chemical_structure``.
        self.time_limit = time_limit
        #: Receives every output line of the driver (the caller's run log); they also go to the logger.
        self.on_line = on_line
        self._driver = driver
        self.reset()

    def reset(self) -> None:
        """Forget every answer, warning and count: the state of a new sample."""
        #: The protein each locus tag was asked with.
        self._asked: dict[str, str] = {}
        #: Upstream's A domains per locus tag (``funsuite paras``'s domain records), in ``domain_nr`` order.
        self._domains: dict[str, list[dict[str, Any]]] = {}
        #: Upstream's own note of a batch in which no protein held an A domain.
        self.notes: list[str] = []
        self.runs = 0
        self.versions: dict[str, str | None] = {}
        #: ``domain_id`` of every A domain that received a PARAS call, and of every one that could not be joined.
        self.called: set[str] = set()
        self.not_called: set[str] = set()
        #: The A domains joined by the single-A-domain rule (T765): a subset of ``called``.
        self.called_single_a_domain: set[str] = set()
        #: Why a gene has no protein (T765): the antiSMASH harvest holds none and the BGC Mining GenBank gave none either.
        self._no_protein: dict[str, str] = {}
        self._warnings: dict[str, list[dict[str, Any]]] = {}
        self._said: set[tuple[str | None, str]] = set()

    # -- identity -----------------------------------------------------------------------------

    @property
    def tool(self) -> str:
        """``PARAS`` or ``PARASECT``: the ``tool`` its calls carry."""
        return model_tool(self.model)

    @property
    def method_label(self) -> str:
        return model_method(self.model)

    @property
    def version(self) -> str:
        return PARAS_VERSION

    @property
    def score_type(self) -> str:
        """``vote_fraction`` (PARAS) or ``interaction_probability`` (PARASECT): the ``score_type`` of its calls (T453)."""
        return SCORE_KINDS[PARAS_MODELS[self.model][2]][0]

    def driver(self) -> ParasDriver:
        """The batch driver of the helper environment (made on first use; nothing starts yet)."""
        if self._driver is None:
            self._driver = ParasDriver(
                root=self.root, threads=self.threads, time_limit=self.time_limit, log=logger, on_line=self.on_line
            )
        elif self.time_limit is not None:
            self._driver.time_limit = self.time_limit  # the budget Chemical Structure set after the driver was made
        return self._driver

    # -- asking -------------------------------------------------------------------------------

    def prepare(self, proteins: Mapping[str, str]) -> None:
        """Have upstream's answer for every protein of ``proteins`` (``{locus_tag: sequence}``): one driver process for those
        not asked yet, none when every one is. A locus tag already asked with another sequence is not asked again (the join
        then refuses it, naming why)."""
        missing = {tag: seq for tag, seq in proteins.items() if seq and tag not in self._asked}
        if not missing:
            return
        driver = self.driver()
        rows, note = driver.predict(
            ProteinInput(proteins=sorted(missing.items()), kind=CHEMICAL_STRUCTURE), model=self.model, top_n=self.top_n
        )
        self.runs += 1
        self.versions = dict(getattr(driver, "versions", {}) or {})
        if note:
            self.notes.append(note)
        for tag, sequence in missing.items():
            self._asked[tag] = sequence
            self._domains.setdefault(tag, [])
        for row in rows:
            tag = row["protein"]
            if tag not in missing:
                raise ParasDriverError(f"the PARAS driver answered a protein it was not asked about: {tag!r}")
            self._domains[tag].append(domain_record(row, self.model))
        for tag in missing:
            self._domains[tag].sort(key=lambda record: record["domain_nr"])

    def note_no_protein(self, locus_tag: str, why: str) -> None:
        """Remember why ``locus_tag`` has no protein to ask PARAS about (the antiSMASH harvest holds none and ``why`` is what the BGC Mining GenBank said)."""
        self._no_protein[locus_tag] = (
            f"no protein sequence for {locus_tag}: the antiSMASH harvest holds none and {why}: PARAS was not asked about it"
        )

    def take_warnings(self, bgc_id: str) -> list[dict[str, Any]]:
        """The ``paras`` warnings of ``bgc_id`` not yet handed out (each problem is reported once per BGC)."""
        return self._warnings.pop(bgc_id, [])

    def _warn(self, bgc_id: str | None, message: str) -> None:
        key = (bgc_id, message)
        if key in self._said:
            return
        self._said.add(key)
        self._warnings.setdefault(bgc_id or "", []).append(chemical_structure_warning("paras", message, bgc_id=bgc_id))

    # -- the join -----------------------------------------------------------------------------

    @staticmethod
    def _placed(dom: ADomainFeature, protein: str) -> tuple[int, int] | None:
        """``(start, end)`` of ``dom``'s own sequence in ``protein`` (1-based inclusive residues), or ``None`` when the domain
        has no sequence or it is not found exactly once."""
        sequence = (dom.sequence or "").strip().upper().rstrip("*")
        if not sequence:
            return None
        start = protein.find(sequence)
        if start < 0 or protein.find(sequence, start + 1) >= 0:
            return None
        return start + 1, start + len(sequence)

    def _join(
        self, locus_tag: str, protein: str | None, doms: Sequence[ADomainFeature]
    ) -> tuple[dict[str, tuple[dict[str, Any], tuple[int, int] | None]], str | None]:
        """``({domain_id: (PARAS record, Chemical Structure residues)}, None)`` when every A domain of the protein pairs with one of
        upstream's, else ``({}, why not)``. The residues are ``None`` for the one domain of a protein joined by the single-A-domain
        rule (T765): its source wrote no sequence, so it has no place in the protein."""
        if not protein:
            return {}, self._no_protein.get(locus_tag) or f"no protein sequence for {locus_tag}: PARAS was not asked about it"
        protein = protein.strip().upper().rstrip("*")
        if self._asked.get(locus_tag, protein) != protein:
            return {}, (
                f"{locus_tag} was asked about with another protein sequence in this run, so PARAS's answer cannot be "
                "checked against these domains"
            )
        if locus_tag not in self._asked and self.runs:
            logger.warning(
                "PARAS: %s was not in the prepared batch; asking it in a driver process of its own (one more load of the model)",
                locus_tag,
            )
        self.prepare({locus_tag: protein})
        rows = self._domains.get(locus_tag, [])
        unsequenced = [dom for dom in doms if not (dom.sequence or "").strip()]
        if unsequenced:
            # T765: a domain whose source wrote no sequence (f-BGM, FunBGCeX) has no place in the protein. It is joined only when it is the one
            # A domain of the protein for Chemical Structure and PARAS found exactly one too: then nothing else it could be, and the call says so.
            if len(doms) == 1 and len(rows) == 1:
                return {doms[0].domain_id: (rows[0], None)}, None
            return {}, (
                f"the A domain {unsequenced[0].domain_id} has no sequence of its own, so it cannot be placed in the protein of {locus_tag}; "
                f"PARAS found {len(rows)} A domain(s) in it and Chemical Structure isolated {len(doms)}, and a domain with no sequence is joined "
                "only when each count is exactly one (its domains are never paired by order): no PARAS call is recorded for this protein"
            )
        places: list[tuple[tuple[int, int], ADomainFeature]] = []
        for dom in doms:
            place = self._placed(dom, protein)
            if place is None:
                return {}, (
                    f"the A domain {dom.domain_id} has no sequence that lies exactly once in the protein of {locus_tag}, so "
                    "PARAS's domains cannot be checked against Chemical Structure's: no PARAS call is recorded for this protein"
                )
            places.append((place, dom))
        places.sort(key=lambda item: item[0])
        if len(rows) != len(places):
            return {}, (
                f"PARAS found {len(rows)} A domain(s) in {locus_tag}, Chemical Structure isolated {len(places)}: no PARAS call is "
                "recorded for this protein (its domains are never paired by order alone)"
            )
        joined: dict[str, tuple[dict[str, Any], tuple[int, int] | None]] = {}
        for number, (((start, end), dom), row) in enumerate(zip(places, rows, strict=True), start=1):
            overlap = min(end, row["domain_end"]) - max(start, row["domain_start"]) + 1
            if row["domain_nr"] != number or overlap <= 0:
                return {}, (
                    f"PARAS's A domain {row['domain_nr']} of {locus_tag} (residues {row['domain_start']}-{row['domain_end']}) "
                    f"does not overlap Chemical Structure's A domain {number}, {dom.domain_id} (residues {start}-{end}): no PARAS call "
                    "is recorded for this protein"
                )
            joined[dom.domain_id] = (row, (start, end))
        return joined, None

    def annotate(
        self,
        bgc_id: str,
        domains: Sequence[ADomainFeature],
        loci: Collection[str],
        proteins: Mapping[str, str],
    ) -> list[ADomainFeature]:
        """``domains`` with PARAS's call added to every A domain of the proteins ``loci`` it joins (the others unchanged)."""
        wanted = set(loci)
        by_locus: dict[str, list[ADomainFeature]] = {}
        for dom in domains:
            if dom.domain_type == "A" and dom.locus_tag in wanted:
                by_locus.setdefault(dom.locus_tag, []).append(dom)
        updates: dict[str, ADomainFeature] = {}
        for locus_tag, doms in by_locus.items():
            joined, note = self._join(locus_tag, proteins.get(locus_tag), doms)
            if note is not None:
                self._warn(bgc_id, note)
                for dom in doms:
                    self.not_called.add(dom.domain_id)
                    updates[dom.domain_id] = dom.model_copy(update={"metadata": {**dom.metadata, "paras_note": note}})
                continue
            for dom in doms:
                record, place = joined[dom.domain_id]
                self.called.add(dom.domain_id)
                if place is None:
                    self.called_single_a_domain.add(dom.domain_id)
                updates[dom.domain_id] = self._with_call(dom, record, place)
        return [updates.get(dom.domain_id, dom) if dom.domain_type == "A" else dom for dom in domains]

    def _with_call(self, dom: ADomainFeature, record: dict[str, Any], place: tuple[int, int] | None) -> ADomainFeature:
        """``dom`` with PARAS's call last in ``predictor_calls`` (and as its headline when no other predictor called it). ``place`` is where the
        domain's own sequence lies in the protein; ``None`` for the domain the single-A-domain rule joined (T765)."""
        start, end = place if place is not None else (None, None)
        if any(call.tool == self.tool for call in dom.predictor_calls):
            return dom  # already joined in this run (the route's pass and the record's read the same answer)
        ranked = record["alternative_substrates"][: self.top_n]
        # Decision 56 (Q7, T453): of the substrates PARAS ranked below its call those under a vote fraction of 0.05 are dropped
        # and at most 3 are kept; the whole ranking stays in `metadata.paras_domain.ranked`.
        below = paras_alternatives(
            [
                {"substrate": entry["substrate"], "confidence": entry["confidence"], "rank": rank}
                for rank, entry in enumerate(ranked[1:], start=2)
            ],
            self.score_type,
        )
        call = PredictorCall(
            tool=self.tool,
            method=self.method_label,
            substrate=record["predicted_substrate"],
            confidence=record["confidence"],
            rank=max((c.rank for c in dom.predictor_calls), default=0) + 1,
            score_type=self.score_type,
            alternatives=[
                PredictorAlternative(substrate=entry["substrate"], confidence=entry["confidence"], rank=entry["rank"])
                for entry in below
            ],
            join_method=PARAS_SINGLE_A_DOMAIN_JOIN if place is None else None,
        )
        update: dict[str, Any] = {
            "predictor_calls": [*dom.predictor_calls, call],
            "metadata": {
                **dom.metadata,
                "paras_domain": {
                    "model": self.model,
                    "protein": record["protein"],
                    "domain_nr": record["domain_nr"],
                    "domain_start": record["domain_start"],
                    "domain_end": record["domain_end"],
                    "chemical_structure_start": start,
                    "chemical_structure_end": end,
                    **({"join_method": PARAS_SINGLE_A_DOMAIN_JOIN} if place is None else {}),
                    "signature": record["signature"],
                    "extended_signature": record["extended_signature"],
                    "substrate_smiles": record["substrate_smiles"],
                    # upstream's whole top n, the call first (the call's `alternatives` keep the ones a vote fraction of 0.05 allows)
                    "ranked": [dict(entry, rank=rank) for rank, entry in enumerate(ranked, start=1)],
                },
            },
        }
        if not dom.predictor_calls and not _called_substrate(dom.predicted_substrate):
            # No other predictor called it: PARAS's call is rank 1, so it is the headline (T227: rank 1 is the headline).
            update.update(
                predicted_substrate=call.substrate,
                confidence=call.confidence,
                tool=call.tool,
                method=call.method,
                alternative_substrates=[
                    {"substrate": alt.substrate, "confidence": alt.confidence, "rank": alt.rank} for alt in call.alternatives
                ],
            )
        return dom.model_copy(update=update)

    # -- the record ---------------------------------------------------------------------------

    def report_metadata(self, predictions: Sequence[TierAStructurePrediction] = ()) -> dict[str, Any]:
        """``metadata.paras`` of the Chemical Structure report: which model, file, checksum and versions answered, and what came of it.

        ``domains_joined`` / ``domains_not_joined`` count the distinct A domains PARAS's answer was (or could not be) joined
        to in this run, the ones only the route's gate G5 read included; ``calls_recorded`` counts the A-domain records of
        ``predictions`` that carry its call (a domain of two overlapping BGCs counts twice, as it is written twice)."""
        kind, note = SCORE_KINDS[PARAS_MODELS[self.model][2]]
        model_file = PARAS_MODELS[self.model][0]
        return {
            "tool": self.tool,
            "model": self.model,
            "method": self.method_label,
            "upstream_version": PARAS_VERSION,
            "model_record": PARAS_MODEL_RECORD,
            "model_file": model_file,
            "model_sha256": PARAS_FILES[model_file][1],
            "sklearn": self.versions.get("sklearn") or PARAS_SKLEARN_VERSION,
            "score_kind": kind,  # = the `score_type` of the calls
            "score_note": note,
            "top_n": self.top_n,
            "rank_rule": PARAS_RANK_RULE,
            "proteins_asked": len(self._asked),
            "domains_found": sum(len(rows) for rows in self._domains.values()),
            "domains_joined": len(self.called),
            "domains_not_joined": len(self.not_called - self.called),
            "calls_recorded": sum(
                1 for p in predictions for d in p.a_domains if any(c.tool == self.tool for c in d.predictor_calls)
            ),
            "driver_runs": self.runs,
            "notes": list(dict.fromkeys(self.notes)),
            # T765: only a run that joined a domain by the single-A-domain rule says so (a report without one is byte for byte what it was)
            **({"domains_joined_single_a_domain": len(self.called_single_a_domain)} if self.called_single_a_domain else {}),
        }


#: ``PredictorCall.join_method`` of a PARAS call joined to a domain that has no sequence of its own (T765): the protein holds exactly one A domain both for
#: PARAS and for Chemical Structure. A FunSuite rule, not PARAS's: the call itself is upstream's.
PARAS_SINGLE_A_DOMAIN_JOIN = heuristic_method("paras-single-a-domain-join")

#: ``PredictorCall.join_method`` of a MASPR call joined to a domain that has no sequence of its own, in a gene whose protein is the GenBank's (T774):
#: the protein holds exactly one A domain both for MASPR and for Chemical Structure. A FunSuite rule, not MASPR's: the call itself is upstream's.
MASPR_SINGLE_A_DOMAIN_JOIN = heuristic_method("maspr-single-a-domain-join")

#: How a PARAS call is ranked (T243, the user's decision 3), recorded in ``metadata.paras.rank_rule``.
PARAS_RANK_RULE = (
    "PARAS's call is ranked after every call the run already made (antiSMASH's consensus, the Stachelhaus-NN match, MASPR's "
    "or a --maspr-output file's call) in predictor_calls, and is the headline of a domain no other predictor called; the "
    "structure uses the call of the selection rule (metadata.substrate_selection): PARAS first while its vote fraction is at "
    "or above the provisional floor, then antiSMASH, Stachelhaus-NN, MASPR"
)


def _called_substrate(substrate: object) -> bool:
    """A substrate field that holds a call (not empty, ``X``, ``Unknown``, ``Unassigned`` or ``None``)."""
    return isinstance(substrate, str) and substrate.strip().lower() not in {"", "x", "unknown", "unassigned", "none"}


def _default_sample_subdir(consolidated_json: Path, name: str) -> Path | None:
    """``<sample>/<name>`` next to a BGC Mining report, when it exists."""
    sample_dir = (
        consolidated_json.parent.parent
        if consolidated_json.parent.name in ("consolidated", FOLDERS["bgc_mining"])
        else consolidated_json.parent
    )
    candidate = ResultsLayout(sample_dir).locate(name)  # a BGC Mining tool's folder: tools/<name> in layout 2 (T620)
    return candidate if candidate.is_dir() else None


def _default_antismash_dir(consolidated_json: Path) -> Path | None:
    """``<sample>/antismash`` next to a BGC Mining report, when it exists."""
    return _default_sample_subdir(consolidated_json, "antismash")


def _default_funbgcex_dir(consolidated_json: Path) -> Path | None:
    """``<sample>/funbgcex`` next to a BGC Mining report, when it exists (T227: the per-protein routing evidence)."""
    return _default_sample_subdir(consolidated_json, "funbgcex")


def _maspr_loci_for(bgc: ConsolidatedBGC, sources: RoutingEvidenceSources) -> set[str]:
    """The proteins of ``bgc`` MASPR may be asked about, from the routing evidence ``sources`` hold (``funsuite maspr``).

    No A-domain call exists yet (the calls are what gate G5 reads, and MASPR is what is being asked for), so the router
    sees none and reports the proteins that passed G1, G3, G4 and G6 (the NRPS assembly line) and the NRPS-like cores of an
    ``A_PARTIAL`` locus: :attr:`RoutingResult.maspr_loci`. The same router ``funsuite chemical-structure`` uses, on the same files.
    """
    from .routing_evidence import harvest_core_evidence

    harvest = harvest_core_evidence(bgc, sources)
    problem_files = sorted({p.file for p in [*harvest.problems, *harvest.shared] if p.file})
    return set(route_locus(routing_inputs(bgc, harvest.cores, problem_files, lambda: [])).maspr_loci)


def predict_sample_with_maspr(
    input_path: Path | str,
    output_path: Path | str | None = None,
    k: int = MASPR_DEFAULT_K,
    flank: int = MASPR_DEFAULT_FLANK,
    env: str | Path | None = None,
    antismash_dir: Path | str | None = None,
    runner: MasprRunner | None = None,
    threads: int | None = None,
    timeout_min: float | None = None,
    on_line: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Standalone ``funsuite maspr``: MASPR calls for the A domains the structure route allows (T233).

    Each BGC is routed first, by the router ``funsuite chemical-structure`` uses (the same routing evidence read from the same
    files); MASPR is asked only about the proteins the route allows (design 5.2): the NRPS assembly line that passed
    G1, G3, G4 and G6, and the NRPS-like cores. A BGC with no such protein (a PKS, a terpene synthase, a RiPP, a locus a
    gate sent to review, a locus with no core) sends MASPR nothing.

    The A domains are isolated exactly as ``funsuite chemical-structure`` isolates them (same extractor,
    same antiSMASH harvest), so the ``domain_id`` values match and the written JSON is the
    external-predictions format ``funsuite chemical-structure --maspr-output`` reads. Domains MASPR
    could not call are listed under ``uncalled`` and left out of ``predictions``, so a later
    ensemble run can still fill them from antiSMASH or the Stachelhaus-NN matcher.

    Upstream runs in one driver process for the whole sample (T194: the proteins of every gene,
    each with the windows the driver asks only when that protein's answer does not match the A
    domains Chemical Structure isolated). ``timeout_min`` (``--timeout-min``; default
    ``TOOL_TIMEOUTS_MIN["maspr"]``) bounds it; ``on_line`` receives the driver's output lines (the
    run log).
    """
    in_p = Path(input_path).expanduser().resolve()
    if not in_p.is_file():
        raise FileNotFoundError(f"BGC Mining consolidated database not found: {in_p}")
    as_dir = Path(antismash_dir).expanduser().resolve() if antismash_dir else _default_antismash_dir(in_p)
    antismash_data = AntiSmashHarvester.harvest_domains(as_dir)

    with open(in_p, "r", encoding="utf-8") as f:
        report = ConsolidatedSampleReport.model_validate(json.load(f))

    from .routing_evidence import RoutingEvidenceSources

    sources = RoutingEvidenceSources(antismash_dir=as_dir, funbgcex_dir=_default_funbgcex_dir(in_p))
    extractor = StachelhausNnRunner()
    # T774: the proteins of the genes the antiSMASH harvest holds none of come from the GenBank BGC Mining wrote beside the report, as in Chemical Structure
    genbank = GenbankProteins(in_p.with_suffix(".gbk"))
    runner = runner or MasprRunner(k=k, flank=flank, env=env, threads=threads, on_line=on_line)
    if timeout_min is not None or runner.time_limit is None:
        runner.time_limit = TimeLimit.start("maspr", timeout_min, tool="the MASPR driver (funsuite maspr)")
    rows: list[dict[str, Any]] = []
    uncalled: list[dict[str, Any]] = []
    # Consolidated BGCs overlap, so the same gene appears in several of them. Without this the
    # same protein is sent once per BGC and the file holds duplicate domain_ids.
    seen_domains: set[str] = set()
    batches: list[tuple[ConsolidatedBGC, list[ADomainFeature]]] = []
    try:
        for bgc in report.bgcs:
            # The route first: no call exists yet, so the router is asked which proteins MASPR may be asked about.
            loci = _maspr_loci_for(bgc, sources)
            if not loci:
                continue
            domains = extractor.extract_features(bgc, antismash_data=antismash_data)
            a_domains = [
                d
                for d in domains
                if d.domain_type == "A" and d.locus_tag in loci and d.domain_id not in seen_domains
            ]
            if not a_domains:
                continue
            seen_domains.update(d.domain_id for d in a_domains)
            # This command reports MASPR's own calls, so the antiSMASH values the extractor
            # carried over are cleared first: a domain that still held one would be treated as
            # already supplied (the `--maspr-output` rule) and never sent to MASPR.
            batches.append(
                (
                    bgc,
                    [
                        d.model_copy(
                            update={
                                "predicted_substrate": None,
                                "confidence": None,
                                "alternative_substrates": [],
                            }
                        )
                        for d in a_domains
                    ],
                )
            )
        places: dict[str, tuple[str, int, int]] = {}
        for bgc, a_domains in batches:
            loci = {dom.locus_tag for dom in a_domains}
            for locus_tag, place in gene_places(bgc, loci - set(locus_proteins(loci, antismash_data))).items():
                places.setdefault(locus_tag, place)
        genbank.load(places)  # read once, whichever BGC asks
        # Every query of the sample goes to the driver up front (one process).
        runner.prepare(batches, antismash_data=antismash_data, genbank=genbank)
        for bgc, a_domains in batches:
            for dom in runner.predict(bgc, a_domains, antismash_data=antismash_data, genbank=genbank):
                if dom.tool == MASPR_TOOL and dom.predicted_substrate:
                    rows.append(
                        {
                            "bgc_id": bgc.consolidated_id,
                            "locus_tag": dom.locus_tag,
                            "domain_id": dom.domain_id,
                            "substrate": dom.predicted_substrate,
                            "confidence": None,
                            "alternative_substrates": dom.alternative_substrates,
                            "smiles": dom.metadata.get("maspr_smiles"),
                            "maspr_ranking": dom.metadata.get("maspr_ranking"),
                            "maspr_query": dom.metadata.get("maspr_query"),
                            "maspr_flank": dom.metadata.get("maspr_flank"),
                            # T774: only a call joined by the single-A-domain rule says so
                            **({"maspr_join_method": dom.metadata["maspr_join_method"]} if dom.metadata.get("maspr_join_method") else {}),
                            "tool": MASPR_TOOL,
                            "method": dom.method,
                        }
                    )
                else:
                    uncalled.append(
                        {
                            "bgc_id": bgc.consolidated_id,
                            "locus_tag": dom.locus_tag,
                            "domain_id": dom.domain_id,
                            "note": dom.metadata.get("maspr_note", "MASPR made no call"),
                        }
                    )
    finally:
        runner.close()

    if not rows and (uncalled or runner.warnings):
        logger.warning(
            "MASPR called none of the %d A-domain(s) of %s. Every answer is upstream's own, but a "
            "whole sample calling nothing can also mean the install is unusable on this host "
            "(aden_predict is x86-64: Apple silicon needs Rosetta 2). Verify with "
            "'funsuite setup --check-only'.",
            len(uncalled),
            report.sample_id,
        )

    result: dict[str, Any] = {
        "tool": MASPR_TOOL,
        "method": runner.method_label,
        "k": runner.k,
        "flank": runner.flank,
        "upstream": {"repository": MASPR_REPO_URL, "commit": runner.version},
        "sample_id": report.sample_id,
        "source_file": str(in_p),
        "antismash_dir": str(as_dir) if as_dir else None,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "predictions": rows,
        "uncalled": uncalled,
        # antiSMASH files that could not be read (T115) come first: they are why domains may be missing
        "warnings": [*getattr(antismash_data, "problems", []), *runner.warnings],
    }
    if output_path:
        out_p = Path(output_path).expanduser().resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        with open(out_p, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        logger.info("Saved %d MASPR call(s) (%d uncalled) to %s", len(rows), len(uncalled), out_p)
    return result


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
SUBSTRATE_SOURCE_DOMAIN_CALL = "chemical-structure-domain-call"  # a Chemical Structure domain call; see substrate_tool
SUBSTRATE_SOURCE_UNMAPPED = "unmapped-domain-call"  # a call RAIChU has no substrate for
#: The top call is one RAIChU has no substrate for and the headline used the first call that RAIChU can draw (T238, D19);
#: ``selection_method`` / ``top_call`` / ``selection_reason`` of the module record say which call was set aside and why.
SUBSTRATE_SOURCE_FIRST_DRAWABLE = "chemical-structure-first-drawable-call"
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

    A gene none of whose domains has a recorded strand (``0`` or ``None``, :data:`STRAND_NOT_RECORDED`)
    has an unknown protein direction, so its domains stay in genomic order (ascending start). That is a
    statement about the order of the list only: the gene is not read as a forward gene, and nothing
    else takes its strand from here (T183). One domain on the minus strand is enough to order its gene
    descending, as before.
    """
    groups: dict[str, list[Any]] = {}
    for item in items:
        groups.setdefault(str(locus(item) or ""), []).append(item)
    ordered: list[Any] = []
    for group in sorted(groups.values(), key=lambda g: min(int(start(i)) for i in g)):
        minus = any(int(strand(i) or STRAND_NOT_RECORDED) < 0 for i in group)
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
        strand=lambda d: d.get("strand", STRAND_NOT_RECORDED),
    )


def antismash_region_origin(record: Any, source: Path | str | None = None) -> int | None:
    """The bases of its scaffold that precede an antiSMASH region GenBank record: ``Orig. start``, or ``None``.

    A coordinate of a region GenBank is relative to the file; adding this number gives the coordinate on
    the scaffold (1-based inclusive stays 1-based inclusive), the coordinate system of the record-level
    GenBank and of FunSuite's data contract (T150). antiSMASH writes ``Orig. start`` / ``Orig. end`` into the
    region files only, so ``None`` means a record-level GenBank (no shift). A fuzzy bound (``<2273972``) is
    the number without its marker; a comment that is there and cannot be read raises
    :class:`~funsuite_bgc_np.antismash_region_comment.AntismashRegionCommentError` naming ``source`` (T442),
    never an origin of 0 (:func:`~funsuite_bgc_np.antismash_region_comment.read_region_bounds`).
    """
    bounds = read_region_bounds(record, source)
    return None if bounds is None else bounds.start


def antismash_region_span(region_gbk: Path | str) -> tuple[int, int] | None:
    """The 1-based inclusive span of an antiSMASH region GenBank in its parent record.

    antiSMASH records it in the ``##antiSMASH-Data-START##`` structured comment
    (``antismash/common/secmet/features/region/helpers.py:_build_annotations``) as
    ``Orig. start`` / ``Orig. end``, the region's Biopython location: the start is 0-based
    and the end exclusive, so the span is ``Orig. start + 1`` .. ``Orig. end`` (a real
    region of GCA_014839625.1 says ``Orig. start :: 205244`` for a region that starts at
    base 205245). ``None`` when the file has no such comment; a comment that cannot be read raises
    :class:`~funsuite_bgc_np.antismash_region_comment.AntismashRegionCommentError` (T442).
    """
    try:
        from Bio import SeqIO

        record = next(SeqIO.parse(str(region_gbk), "genbank"))
    except (OSError, ValueError, StopIteration) as exc:  # unreadable, malformed or empty
        logger.debug("Could not read %s: %s", region_gbk, exc)
        return None
    bounds = read_region_bounds(record, region_gbk)
    return None if bounds is None else bounds.span


#: The name antiSMASH gives a region GenBank, ``<record.id>.region<NNN>.gbk``
#: (``antismash/common/secmet/features/region/structures.py``, ``Region.write_to_genbank``).
_REGION_FILE_RE = re.compile(r"^(?P<record>.+)\.region(?P<number>\d+)\.gbk$")


def locate_antismash_region(
    bgc: ConsolidatedBGC, antismash_dir: Path | str | None
) -> Path | None:
    """Find the antiSMASH region GenBank that contains ``bgc``, or ``None``.

    See :func:`antismash_region_lookup`, which also says why no region was found.
    """
    return antismash_region_lookup(bgc, antismash_dir)[0]


class AntismashRegionSearch(NamedTuple):
    """What :func:`antismash_region_search` found: the region GenBank (or ``None``), why not, and whether antiSMASH predicted nothing there.

    ``antismash_predicted_nothing`` is ``True`` only when the search PROVED there is no antiSMASH BGC at the consolidated BGC's locus: the BGC
    has no antiSMASH evidence AND the antiSMASH output holds no region file of its scaffold, or none that overlaps its span (every candidate
    region's span readable). It is ``False`` when a region was found, when the BGC's own antiSMASH evidence names a region (a file that is
    missing then is a miss of the results tree, not "antiSMASH predicted nothing"), and whenever the search could not judge (no directory
    given, a region file whose header cannot be read, a region file with no span among several): a miss that is not a proof of absence.
    """

    region: Path | None
    reason: str | None
    antismash_predicted_nothing: bool = False


def antismash_region_lookup(
    bgc: ConsolidatedBGC, antismash_dir: Path | str | None
) -> tuple[Path | None, str | None]:
    """The antiSMASH region GenBank that contains ``bgc`` and ``None``, or ``None`` and why.

    The answer of :func:`antismash_region_search` without its third part (whether antiSMASH predicted nothing there).
    """
    found = antismash_region_search(bgc, antismash_dir)
    return found.region, found.reason


def antismash_region_search(bgc: ConsolidatedBGC, antismash_dir: Path | str | None) -> AntismashRegionSearch:
    """The antiSMASH region GenBank that contains ``bgc``, or why none, and whether antiSMASH predicted nothing there (T631).

    The candidates are the region files of the BGC's scaffold: ``<scaffold>.regionNNN.gbk``,
    else, for a scaffold named without its version (FunBGCeX writes ``NC_007198`` where
    antiSMASH writes ``NC_007198.1``), the files whose record id without the version is the
    scaffold's. The record id must equal the scaffold: ``scaffold_1`` never takes
    ``scaffold_10.region001.gbk``. Then:

    1. The antiSMASH evidence on the BGC names its region (``original_id`` =
       ``regionNNN``, set by the antiSMASH parser); the file antiSMASH wrote for it is
       ``<record.id>.region<NNN>.gbk``. When its ``Orig.`` span is readable it must
       overlap the BGC.
    2. Without such evidence, the candidates for the scaffold are read and the one whose
       ``Orig.`` span (:func:`antismash_region_span`) overlaps the BGC the most is chosen.

    A first-match glob is never used: on a scaffold with several regions it handed every
    BGC ``region001`` (82 of 99 BGCs on a real *A. fumigatus* run). The reason names the
    directory, the scaffold, the BGC's span, every candidate's span and the BGC's antiSMASH
    evidence (or its absence).
    """
    evidence_ids = [
        str(e.original_id) for e in bgc.tool_predictions if e.tool_name.lower().startswith("antismash")
    ]
    # Nothing is proved absent for a BGC antiSMASH's own evidence names (a missing file is then a defect of the tree).
    no_evidence = not evidence_ids
    if not antismash_dir:
        return AntismashRegionSearch(None, "no antiSMASH directory given")
    as_path = Path(antismash_dir).expanduser().resolve()
    if not as_path.is_dir():
        return AntismashRegionSearch(None, f"no antiSMASH directory {as_path}", no_evidence)

    scaffold = bgc.scaffold
    base_scaffold = scaffold.split(".")[0]
    # A directory listing, not Path.is_file(): a case-insensitive filesystem must not
    # pass off a differently-cased record id as this scaffold.
    region_files: list[tuple[str, Path]] = []
    for p in sorted(as_path.iterdir()):
        name_match = _REGION_FILE_RE.match(p.name)
        if name_match and p.is_file():
            region_files.append((name_match.group("record"), p))
    for_scaffold = [p for record_id, p in region_files if record_id == scaffold] or [
        p for record_id, p in region_files if record_id.split(".")[0] == base_scaffold
    ]
    evidence_note = (
        f"its antiSMASH evidence names {', '.join(evidence_ids)}"
        if evidence_ids
        else "it has no antiSMASH evidence"
    )
    if not for_scaffold:
        return AntismashRegionSearch(
            None, f"no antiSMASH region file of scaffold {scaffold} in {as_path} ({evidence_note})", no_evidence
        )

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
        try:
            span = antismash_region_span(named[0])
        except AntismashRegionCommentError as exc:  # T442: named, never read from an origin of 0
            return AntismashRegionSearch(None, str(exc))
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
        return AntismashRegionSearch(max(named_regions, key=lambda item: item[0])[1], None)

    # 2. Coordinate overlap with the region files of this scaffold.
    best: tuple[int, Path] | None = None
    unreadable: list[Path] = []
    spans: list[str] = []
    for candidate in for_scaffold:
        try:
            span = antismash_region_span(candidate)
        except AntismashRegionCommentError as exc:  # T442: named, never read from an origin of 0
            return AntismashRegionSearch(None, str(exc))
        if span is None:
            unreadable.append(candidate)
            spans.append(f"{candidate.name} without Orig. start/end")
            continue
        spans.append(f"{candidate.name} {span[0]}-{span[1]}")
        shared = overlap(span)
        if shared > 0 and (best is None or shared > best[0]):
            best = (shared, candidate)
    if best:
        return AntismashRegionSearch(best[1], None)
    # A lone region file without an antiSMASH span (e.g. a sliced GenBank) is not
    # ambiguous; several are, and none of them is guessed.
    if len(for_scaffold) == 1 and unreadable:
        return AntismashRegionSearch(unreadable[0], None)
    return AntismashRegionSearch(
        None,
        f"no antiSMASH region of scaffold {scaffold} overlaps the BGC's span "
        f"{bgc.max_start}-{bgc.max_end} ({'; '.join(spans)}; {evidence_note})",
        # a region file whose span cannot be read could be the one: only a full set of readable spans proves the locus empty
        no_evidence and not unreadable,
    )


def _require_raichu() -> SimpleNamespace:
    """Return the RAIChU/PIKAChU entry points, or raise :class:`RaichuUnavailableError`.

    RAIChU is never optional at the point of use: ``funsuite chemical-structure`` pre-flights the
    ``raichu`` entry before any work starts (``ensure_tool_ready``), and ``--skip-raichu``
    or ``--engine maspr`` are the supported ways to run Chemical Structure without it. A missing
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
            "Chemical Structure without structure synthesis."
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
        # The names PARAS writes (T453: decision 56 makes PARAS a default predictor and first in the order, so its words must be
        # drawable): the substrates of its standard model (``parasect/data/included_substrates/paras.txt``) that RAIChU's
        # ``metadata.txt`` lists under exactly that name. Exact names only, as above; PARAS's 2-aminoisobutyric acid is in none.
        "2,3-diaminopropionic acid": "2,3-diaminopropionic acid",
        "2,3-dihydroxybenzoic acid": "2,3-dihydroxybenzoic acid",
        "2,4-diaminobutyric acid": "2,4-diaminobutyric acid",
        "2-aminoadipic acid": "2-aminoadipic acid",
        "3,5-dihydroxyphenylglycine": "3,5-dihydroxyphenylglycine",
        "4-hydroxyphenylglycine": "4-hydroxyphenylglycine",
        "4r-hydroxyproline": "4R-hydroxyproline",
        "n5-acetyl-n5-hydroxyornithine": "N5-acetyl-N5-hydroxyornithine",
        "n5-formyl-n5-hydroxyornithine": "N5-formyl-N5-hydroxyornithine",
        "n5-hydroxyornithine": "N5-hydroxyornithine",
        "r-beta-hydroxytyrosine": "R-beta-hydroxytyrosine",
        "anthranilic acid": "anthranilic acid",
        "beta-alanine": "beta-alanine",
        "homoserine": "homoserine",
    }

    #: The RAIChU substrates of :attr:`SUBSTRATE_MAP` whose ``aa_type`` in ``raichu/data/metadata.txt`` is ``acid`` (an acid with no
    #: free amine of its own to the chain): RAIChU draws them only as the first module of a line and raises an ``AssertionError``
    #: when one is the substrate of any later module (measured, raichu 1.0.2: ``anthranilic acid`` and ``2,3-dihydroxybenzoic acid``
    #: after an alanine module; the amino acids PARAS names, ``beta-alanine``, ``homoserine``, ``4-hydroxyphenylglycine`` ..., draw
    #: anywhere). Such a call is drawable at the head of the line only (:meth:`map_substrate_at`, T453).
    STARTER_ONLY_SUBSTRATES: ClassVar[frozenset[str]] = frozenset({"anthranilic acid", "2,3-dihydroxybenzoic acid"})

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
    def map_substrate_at(cls, substrate: str | None, starter: bool) -> str | None:
        """:meth:`map_substrate` for an NRPS module that opens the line (``starter``) or continues it (T453): ``None`` for an acid
        RAIChU draws only as a starter (:attr:`STARTER_ONLY_SUBSTRATES`) when the module is not the first, which RAIChU would
        otherwise refuse with an ``AssertionError`` and leave the BGC with no structure."""
        mapped = cls.map_substrate(substrate)
        if mapped is not None and not starter and mapped in cls.STARTER_ONLY_SUBSTRATES:
            return None
        return mapped

    @classmethod
    def why_not_drawable(cls, substrate: str, starter: bool) -> str:
        """Why RAIChU has no name for ``substrate`` at a module that opens the line (``starter``) or continues it (T453)."""
        if not starter and cls.map_substrate(substrate) in cls.STARTER_ONLY_SUBSTRATES:
            return f"RAIChU draws {cls.map_substrate(substrate)} only as the first module of a line, and this module is not the first"
        return "RAIChU has no name for it"

    @classmethod
    def resolve_substrate(
        cls,
        domain: ADomainFeature | None,
        is_pks: bool,
        is_starter: bool = False,
        first_drawable: bool = True,
    ) -> tuple[str, dict[str, Any]]:
        """Return ``(raichu_substrate, provenance)`` for one assembly-line module.

        ``provenance`` always names a ``substrate_source``:

        - ``chemical-structure-domain-call``: a Chemical Structure producer called a substrate RAIChU knows;
          ``substrate_tool`` / ``substrate_method`` name that producer.
        - ``chemical-structure-first-drawable-call`` (T238, decision D19): the domain's top call is a substrate
          RAIChU has no name for and another call of ``predictor_calls`` is one it has, so the headline
          takes the **first** such call (:func:`~funsuite_bgc_np.assembly_alternatives.first_drawable_call`,
          ``map_substrate`` being the one test of "RAIChU can draw it"). ``predicted_substrate`` and
          ``substrate_tool`` / ``substrate_method`` are that call's; ``top_call`` names the call set aside
          (substrate, producer, method, confidence), ``selection_method`` is
          ``funsuite-heuristic:first-drawable-call`` and ``selection_reason`` says why. It applies to an
          NRPS module (an A domain) only, per domain, and never to a domain whose substrate the caller
          forces (``first_drawable=False``: an alternative assembly asks for the exact call it names).
        - ``unmapped-domain-call``: a producer called something RAIChU has no substrate
          for (antiSMASH's generic ``pk``, ``hydrophobic-aliphatic``, ...) and no other call can be drawn.
          The call and its producer are kept; the module is drawn with the sentinel.
        - ``not_computed``: no producer called anything; the sentinel is kept.
        """
        sentinel = RAICHU_PKS_WILDCARD if is_pks else RAICHU_NRPS_UNKNOWN
        if domain is not None and domain.selection_basis is not None and not is_pks and first_drawable:
            return cls._resolve_selected(domain, sentinel, is_starter)
        predicted = domain.predicted_substrate if domain else None
        mapped = (
            cls.map_substrate(predicted, is_pks=True, is_starter=is_starter)
            if is_pks
            else cls.map_substrate_at(predicted, is_starter)
        )
        called = bool(predicted) and str(predicted).strip().lower() not in {
            "x",
            "unknown",
            "unassigned",
            "none",
        }

        if mapped is None and called and domain is not None and first_drawable and not is_pks:
            chosen = first_drawable_call(domain.predictor_calls, lambda text: cls.map_substrate_at(text, is_starter))
            if chosen is not None:
                drawn = cls.map_substrate_at(chosen.substrate, is_starter)
                assert drawn is not None  # first_drawable_call only returns a call map_substrate names
                top = {
                    "substrate": predicted,
                    "tool": domain.tool,
                    "method": domain.method,
                    "confidence": domain.confidence,
                }
                return drawn, {
                    "predicted_substrate": chosen.substrate,
                    "raichu_substrate": drawn,
                    "domain_id": domain.domain_id,
                    "substrate_source": SUBSTRATE_SOURCE_FIRST_DRAWABLE,
                    "substrate_tool": chosen.tool,
                    "substrate_method": chosen.method,
                    "selection_method": FIRST_DRAWABLE_CALL_METHOD,
                    "selection_rank": chosen.rank,
                    "top_call": top,
                    "selection_reason": (
                        f"the top call {predicted} ({domain.tool}) is a substrate RAIChU has no name for and would be "
                        f"drawn as a wildcard atom; the headline assembly uses the first call RAIChU can draw, "
                        f"{chosen.substrate} ({chosen.tool}, rank {chosen.rank}); the top call stays an alternative"
                    ),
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

    @staticmethod
    def region_substrate_set_aside(dom: ADomainFeature | None, region_substrate: str, forced: bool) -> str | None:
        """The substrate antiSMASH's region file resolved for a module, **when the selection sets it aside** (T453), else ``None``.

        RAIChU's parse of the region file already holds a substrate for the module (``region_substrate``, not a sentinel) and Chemical Structure never
        overwrote it. Under the selection rule it is set aside only where the domain's **called** substrate is one RAIChU can draw at that
        module and is another (PARAS at a vote fraction of 0.60 or more against antiSMASH's call): a called substrate RAIChU cannot draw,
        a domain with no selection and an alternative assembly's forced domain leave the region's substrate alone.
        """
        if forced or dom is None or dom.selection_basis is None or region_substrate in RAICHU_SENTINELS:
            return None
        called = dom.substrate_called
        if called is None or called.raichu_substrate is None or called.raichu_substrate == region_substrate:
            return None
        return region_substrate

    @classmethod
    def _resolve_selected(cls, domain: ADomainFeature, sentinel: str, is_starter: bool) -> tuple[str, dict[str, Any]]:
        """``(raichu_substrate, provenance)`` of an A domain whose substrate the selection chose (T453).

        The choice is :mod:`funsuite_bgc_np.substrate_selection`'s, made when the calls were all in (``domain.substrate_called`` and
        ``substrate_drawn``); this only tells RAIChU what it chose. A drawn call that is the called one is
        ``chemical-structure-domain-call``; one that is not (the called substrate has no RAIChU name) is D19's
        ``chemical-structure-first-drawable-call``, with the call set aside as ``top_call`` and the selection's reason; a domain with
        no drawable call keeps RAIChU's sentinel (``unmapped-domain-call`` when it has a called substrate, else ``not_computed``).
        """
        called, drawn = domain.substrate_called, domain.substrate_drawn
        if drawn is not None and cls.map_substrate_at(drawn.substrate, is_starter) is None:
            # The selection drew an acid that only opens a line, and this module does not (the first A domain of the record is not
            # the first module of the assembly): RAIChU would refuse it, so the module is drawn as the wildcard, and says why.
            return sentinel, {
                "predicted_substrate": drawn.substrate,
                "raichu_substrate": sentinel,
                "domain_id": domain.domain_id,
                "substrate_source": SUBSTRATE_SOURCE_UNMAPPED,
                "substrate_tool": drawn.tool,
                "substrate_method": drawn.method,
                "unmapped_reason": f"{drawn.substrate} is an acid RAIChU draws only as the first module of a line",
            }
        if drawn is not None:
            mapped = cls.map_substrate(drawn.substrate)
            assert mapped is not None  # the selection only draws a call RAIChU has a name for
            provenance: dict[str, Any] = {
                "predicted_substrate": drawn.substrate,
                "raichu_substrate": mapped,
                "domain_id": domain.domain_id,
                "substrate_tool": drawn.tool,
                "substrate_method": drawn.method,
                "selection_rank": drawn.rank,
            }
            if called is None or drawn.rank == 1:
                provenance["substrate_source"] = SUBSTRATE_SOURCE_DOMAIN_CALL
                provenance["selection_method"] = SUBSTRATE_SELECTION_METHOD
                return mapped, provenance
            provenance.update(
                substrate_source=SUBSTRATE_SOURCE_FIRST_DRAWABLE,
                selection_method=FIRST_DRAWABLE_CALL_METHOD,
                top_call={"substrate": called.substrate, "tool": called.tool, "method": called.method, "confidence": called.confidence},
                selection_reason=(domain.selection_basis.reason if domain.selection_basis else ""),
            )
            return mapped, provenance
        if called is not None:
            return sentinel, {
                "predicted_substrate": called.substrate,
                "raichu_substrate": sentinel,
                "domain_id": domain.domain_id,
                "substrate_source": SUBSTRATE_SOURCE_UNMAPPED,
                "substrate_tool": called.tool,
                "substrate_method": called.method,
            }
        return sentinel, {
            "predicted_substrate": None,
            "raichu_substrate": sentinel,
            "domain_id": domain.domain_id,
            "substrate_source": SUBSTRATE_SOURCE_NONE,
            "substrate_tool": None,
            "substrate_method": METHOD_NOT_COMPUTED,
        }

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
        rather than a guessed subtype. Coordinates are 1-based inclusive **on the scaffold**
        (the region file's own numbers shifted by its ``Orig. start``,
        :func:`antismash_region_origin`), the system of :meth:`AntiSmashHarvester.harvest_domains`:
        the synthetic assembly orders these domains together with the harvested A/AT domains
        (T150). Each record carries its ``strand`` (``1`` / ``-1``) so it can be placed in protein order.

        No file (``None`` or a path that is not a file) gives no domain, as before. A file that
        exists and cannot be read raises (T115): the caller records it with its reason. So does a
        KR/DH/ER or TE/TD ``aSDomain`` with no single strand, as :meth:`harvest_domains` refuses one
        (:func:`asdomain_strand`, T183): it is never read as forward.

        Raises:
            OSError: the file cannot be read.
            ValueError: the file is cut inside its feature table, is not UTF-8, holds no GenBank
                record (``SeqIO.parse`` yields none, without an error, for an empty file) or holds a
                module domain whose location has no single strand.
        """
        if not region_gbk:
            return []
        gbk_path = Path(region_gbk)
        if not gbk_path.is_file():
            return []

        harvested: list[dict[str, Any]] = []
        records_read = 0
        for rec in SeqIO.parse(str(gbk_path), "genbank"):
            records_read += 1
            origin = antismash_region_origin(rec, gbk_path) or 0  # no `Orig. start`: the file is read as written
            for feat in rec.features:
                if feat.type != "aSDomain":
                    continue
                as_name = feat.qualifiers.get("aSDomain", [""])[0]
                raichu_type = cls.ANTISMASH_MODULE_DOMAINS.get(as_name)
                if not raichu_type:
                    continue
                domain_id = feat.qualifiers.get("domain_id", [""])[0]
                strand = asdomain_strand(feat, domain_id)
                harvested.append(
                    {
                        "domain_id": domain_id,
                        "locus_tag": feat.qualifiers.get("locus_tag", [""])[0],
                        "domain_type": raichu_type,
                        "antismash_domain": as_name,
                        # 1-based inclusive scaffold coordinates, matching the FunSuite coordinate contract
                        "start": int(feat.location.start) + 1 + origin,
                        "end": int(feat.location.end) + origin,
                        "strand": strand,
                    }
                )
        if not records_read:
            raise ValueError("no GenBank record found (empty or not a GenBank file)")

        return order_domain_dicts(harvested)

    def build_synthetic_cluster(
        self,
        bgc: ConsolidatedBGC,
        domains: list[ADomainFeature],
        module_domains: Sequence[dict[str, Any]] | None = None,
        forced: Collection[str] = (),
    ) -> _ClusterBuild | None:
        """Build a ``ClusterRepresentation`` from collinearly ordered catalytic domains.

        Each A or AT domain opens a module; the KR/DH/ER and TE/TD domains harvested from
        antiSMASH (``module_domains``) fall into the module they follow, in protein
        order. No termination domain is invented: a TE/TD appears only when antiSMASH
        annotated one. Modules whose substrate no predictor called keep RAIChU's sentinel.
        ``forced`` (T238) names the domains (``domain_id``) whose call is exactly the one asked for: the first-drawable rule
        (:meth:`resolve_substrate`) does not apply to them, as in :meth:`build_cluster_from_region`.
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
                "strand": red.get("strand", STRAND_NOT_RECORDED),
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
                    substrate, provenance = self.resolve_substrate(
                        dom, is_pks=False, is_starter=is_first, first_drawable=dom.domain_id not in forced
                    )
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
        forced: Collection[str] = (),
        gene_loci: Collection[str] | None = None,
    ) -> _ClusterBuild | None:
        """Let RAIChU parse the antiSMASH region file, filling only the gaps it left.

        ``gene_loci`` (T443 part b): the locus tags of the BGC's scope. A module of a protein outside it is left out of the
        assembly; a module that names no protein is kept (never dropped on a guess); ``None`` keeps every module.

        RAIChU's ``load_antismash_gbk`` already reads antiSMASH's module architecture,
        domain order and substrate calls. Its ``**Unknown**`` / ``WILDCARD`` sentinels
        mark the modules antiSMASH left unassigned, and only those are offered a Chemical Structure
        domain call (the Stachelhaus-NN matcher, or an external predictions file). A
        substrate RAIChU already resolved is never overwritten, and no termination
        domain is injected.

        A Chemical Structure domain is matched to a RAIChU module by gene (RAIChU names every domain
        with its locus tag) and by position within that gene in protein order, which is
        how RAIChU orders modules on either strand. A gene RAIChU has that Chemical Structure did not
        harvest gets no call and keeps its sentinel.

        ``forced`` (T234) names the domains (``domain_id``) whose Chemical Structure call must win over
        the region file's substrate: the alternative assemblies of an A domain on which the
        predictors disagree assemble the substrate each predictor called, not antiSMASH's
        again. The module then takes the call's RAIChU substrate, or the sentinel when RAIChU
        has none for it (never the region file's value under a call it did not make). The
        headline assembly passes none.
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
        if gene_loci is not None:
            wanted = set(gene_loci)
            functional_mods = [
                m
                for m in functional_mods
                if not (names := {str(d.gene_name) for d in m.domains if getattr(d, "gene_name", None)}) or names & wanted
            ]
        if not functional_mods:
            return None

        # Chemical Structure domains per (gene, type) in protein order.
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

            forced_call = dom is not None and dom.domain_id in forced
            # T453: the substrate the region file already resolved is kept, unless the selection's called substrate is one RAIChU can
            # draw and is another (PARAS at a vote fraction of 0.60 or more against antiSMASH's call): that call is used and the
            # region file's substrate is recorded as set aside.
            set_aside = self.region_substrate_set_aside(dom, str(module.substrate), forced_call)
            if module.substrate not in RAICHU_SENTINELS and not forced_call and set_aside is None:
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
                dom, is_pks=is_pks, is_starter=index == 0, first_drawable=not forced_call
            )
            if forced_call or provenance["substrate_source"] in (
                SUBSTRATE_SOURCE_DOMAIN_CALL,
                SUBSTRATE_SOURCE_FIRST_DRAWABLE,
            ):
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
            if set_aside is not None:
                provenance["region_substrate_set_aside"] = set_aside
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
        forced_domains: Collection[str] = (),
        gene_loci: Collection[str] | None = None,
    ) -> dict[str, Any]:
        """Assemble the collinear product with RAIChU and render its SVG diagrams.

        ``gene_loci`` (T443 part b) are the proteins of the BGC's scope: RAIChU parses the whole antiSMASH region file, and the
        modules of a protein outside the scope are left out of the assembly (:meth:`build_cluster_from_region`); ``None``
        assembles every module of the region, as before.

        ``forced_domains`` (T234) are the ``domain_id`` of the domains whose call in ``domains`` must be assembled even where the
        antiSMASH region file already resolved that module (:meth:`build_cluster_from_region`); only the alternative
        assemblies of a core whose predictors disagree pass any.

        Every failure of the RAIChU/PIKAChU calls is recorded, never swallowed (T115): the result's
        ``warnings`` holds one :func:`chemical_structure_warning` entry per problem (already logged at WARNING),
        and ``details`` carries the reason where it belongs: ``region_parse_error`` (the region
        file RAIChU could not parse; the structure then comes from the harvested domains),
        ``error`` (no structure: the assembly failed, or nothing could be assembled),
        ``cyclic_products_failed`` (the reasons of the cyclic products that did not serialise) and
        ``svg_error`` (a diagram that was not drawn; the SMILES is kept).

        RAIChU and PIKAChU have no exception contract (raichu 1.0.2 and pikachu-chem 1.1.6 raise
        ``ValueError``, ``RuntimeError``, ``StructureError``, ``DrawingError`` and, for input
        conditions such as a region with no module, a bare ``Exception``), so the catches around
        their calls stay broad; each one records the type and message it caught.

        Raises:
            RaichuUnavailableError: RAIChU / PIKAChU are not installed.
        """
        api = _require_raichu()

        warnings: list[dict[str, Any]] = []
        result: dict[str, Any] = {
            "smiles": None,
            "linear_smiles": None,
            "cyclic_smiles": [],
            "pathway_svg": None,
            "product_svg": None,
            "details": {},
            "warnings": warnings,
        }

        build: _ClusterBuild | None = None
        region_parse_error: str | None = None
        as_region = self.find_antismash_region_file(bgc, antismash_dir)

        if as_region and as_region.is_file():
            try:
                build = self.build_cluster_from_region(
                    bgc, domains, as_region, forced=frozenset(forced_domains), gene_loci=gene_loci
                )
            except RaichuUnavailableError:
                raise
            # RAIChU's load_antismash_gbk raises a bare Exception ("Cluster is empty", e.g. Type III PKS),
            # ValueError (a cut file) or UnicodeDecodeError; the failure is recorded, never dropped
            except Exception as exc:
                region_parse_error = error_text(exc)
                warnings.append(
                    chemical_structure_warning(
                        "raichu-region",
                        f"RAIChU could not parse antiSMASH region {as_region.name} ({region_parse_error}); "
                        "the structure is assembled from the harvested catalytic domains instead",
                        bgc_id=bgc.consolidated_id,
                        file=as_region.name,
                    )
                )
                build = None

        if build is None:
            module_domains: list[dict[str, Any]] = []
            try:
                module_domains = self.harvest_module_domains(as_region)
            except (OSError, ValueError) as exc:
                warnings.append(
                    chemical_structure_warning(
                        "region-domains",
                        f"KR/DH/ER and TE/TD domains could not be read from {as_region.name if as_region else 'the region file'} "
                        f"({error_text(exc)}); the assembled modules lack them",
                        bgc_id=bgc.consolidated_id,
                        file=as_region.name if as_region else None,
                    )
                )
            build = self.build_synthetic_cluster(
                bgc, domains, module_domains=module_domains, forced=frozenset(forced_domains)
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
                in (
                    SUBSTRATE_SOURCE_REGION_GBK,
                    SUBSTRATE_SOURCE_DOMAIN_CALL,
                    SUBSTRATE_SOURCE_FIRST_DRAWABLE,
                )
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

        cluster = None
        try:
            cluster = api.build_cluster(build.representation, strict=False)
            cluster.compute_structures(compute_cyclic_products=True)

            linear_mol = cluster.linear_product or cluster.chain_intermediate
            linear_smiles = api.structure_to_smiles(linear_mol) if linear_mol else None

            cyclic_smiles: list[str] = []
            cyclic_failures: list[str] = []
            for cyclic_prod in cluster.cyclic_products or []:
                try:
                    s = api.structure_to_smiles(cyclic_prod)
                # PIKAChU's GraphToSmiles raises a bare Exception ("Cycle should contain the current atom.")
                except Exception as draw_exc:
                    cyclic_failures.append(error_text(draw_exc))
                    continue
                if s and s not in cyclic_smiles:
                    cyclic_smiles.append(s)

            result["smiles"] = cyclic_smiles[0] if cyclic_smiles else linear_smiles
            result["linear_smiles"] = linear_smiles
            result["cyclic_smiles"] = cyclic_smiles
            details["cyclisation_type"] = getattr(cluster, "cyclisation_type", None)
            details["cyclic_products_count"] = len(cyclic_smiles)
            if cyclic_failures:
                details["cyclic_products_failed"] = cyclic_failures
                warnings.append(
                    chemical_structure_warning(
                        "raichu-cyclic",
                        f"{len(cyclic_failures)} cyclic product(s) could not be written as SMILES "
                        f"({cyclic_failures[0]}); the other product(s) are kept",
                        bgc_id=bgc.consolidated_id,
                    )
                )
        # RAIChU's compute_structures and PIKAChU raise ValueError, RuntimeError, StructureError, a bare Exception...
        except Exception as exc:
            cluster = None
            details["error"] = error_text(exc)
            warnings.append(
                chemical_structure_warning(
                    "raichu-structure",
                    f"RAIChU could not assemble the structure ({details['error']}); the BGC has no SMILES",
                    bgc_id=bgc.consolidated_id,
                )
            )

        if cluster is not None and output_svg_dir:
            svg_dir = Path(output_svg_dir).expanduser().resolve()
            svg_dir.mkdir(parents=True, exist_ok=True)  # our own output directory: an OSError is loud
            svg_errors: list[str] = []

            p_svg = svg_dir / f"{bgc.consolidated_id}_raichu_pathway.svg"
            try:
                cluster.draw_cluster(as_string=False, out_file=str(p_svg))
                if p_svg.is_file() and p_svg.stat().st_size > 0:
                    result["pathway_svg"] = str(p_svg)
                else:
                    svg_errors.append(f"pathway SVG: RAIChU wrote no {p_svg.name}")
            # RAIChU's drawers raise ValueError, KeyError, DrawingError, a bare Exception...
            except Exception as exc:
                svg_errors.append(f"pathway SVG: {error_text(exc)}")

            prod_svg = svg_dir / f"{bgc.consolidated_id}_raichu_product.svg"
            try:
                cluster.draw_product(as_string=False, out_file=str(prod_svg))
                if prod_svg.is_file() and prod_svg.stat().st_size > 0:
                    result["product_svg"] = str(prod_svg)
                else:
                    svg_errors.append(f"product SVG: RAIChU wrote no {prod_svg.name}")
            # the same drawers as above
            except Exception as exc:
                svg_errors.append(f"product SVG: {error_text(exc)}")

            if svg_errors:
                details["svg_error"] = "; ".join(svg_errors)
                warnings.append(
                    chemical_structure_warning(
                        "raichu-svg",
                        f"{details['svg_error']}; the SMILES is kept",
                        bgc_id=bgc.consolidated_id,
                    )
                )

        return result


# ==============================================================================
# 7. CHEMICAL STRUCTURE PREDICTOR ORCHESTRATOR
# ==============================================================================


class ChemicalStructurePredictor:
    """Orchestrator for the Chemical Structure step.

    Coordinates the Tractability Gate routing, execution of active Tier A tools,
    harvesting of antiSMASH NRPS/PKS specificities, and synthesis of collinear
    chemical monomer sequences across NRPS, PKS, and Hybrids.
    """

    def __init__(
        self,
        tools: Sequence[BaseTierATool] | None = None,
        maspr: MasprRunner | None = None,
        timeout_min: float | None = None,
        cpus: int | None = None,
        paras: ParasRunner | None = None,
        gene_scope: GeneScope = DEFAULT_GENE_SCOPE,
    ) -> None:
        """Initialize the Chemical Structure predictor.

        ``gene_scope`` (T443 part b, ``funsuite chemical-structure --gene-scope``): the genes of each BGC the step reads, the
        ``core`` extent (the default: the genes the detectors agree on) or the whole ``envelope`` (today's union of every
        prediction). A BGC whose report records no core is read whole whatever is asked, and its record says so
        (``metadata.gene_scope``).

        ``timeout_min`` (``funsuite chemical-structure --timeout-min``; default
        ``TOOL_TIMEOUTS_MIN["chemical_structure"]``) bounds the BGC-MAP driver runs and, under
        ``engine="maspr"``, the MASPR driver runs (T190) of each :meth:`process_sample` together
        (T88). ``cpus`` (``funsuite chemical-structure --cpus``; ``None``: every available CPU, T100) is the
        job's allocation: the torch/BLAS pools of the BGC-MAP driver and of the MASPR driver this
        predictor starts run with that many threads. RAIChU and the Stachelhaus-NN matcher are
        single-threaded Python and take no count.

        ``tools`` holds the specificity runners (the Strategy plug-in point). RAIChU is
        not one of them: it calls no substrate and extracts no domain feature, it only
        assembles what the runners decided, so it is held separately. ``maspr`` is the
        :class:`MasprRunner` used by ``engine="maspr"`` (created with the environment
        defaults on first use when omitted); it starts the MASPR batch driver processes, at most
        two per sample, and :meth:`close` forgets what they answered. ``paras`` is the :class:`ParasRunner` of
        ``--paras`` (opt-in, T243): given, PARAS (or PARASECT) is asked about the proteins the route lets an A-domain
        predictor read, in one driver process per sample, and its call is added last to their ``predictor_calls``;
        ``None`` (the default) runs no PARAS and changes nothing in the report.
        """
        self._tools: list[BaseTierATool] = (
            list(tools) if tools else [StachelhausNnRunner()]
        )
        self._maspr: MasprRunner | None = maspr
        self._paras: ParasRunner | None = paras
        # T765: the proteins of the genes the antiSMASH harvest holds none of, from the GenBank BGC Mining wrote (named by `process_sample`)
        self._gene_proteins = GenbankProteins()
        if gene_scope not in GENE_SCOPES:
            raise ValueError(f"gene_scope must be one of {', '.join(GENE_SCOPES)}, not {gene_scope!r}")
        self.gene_scope: GeneScope = gene_scope
        self._raichu = RaichuRunner()
        # T453: the rule that chooses, per A domain, the call the structure uses, and the fungal-reference marker (read on first use)
        self._selection = SelectionParameters.from_defaults()
        self._taxon_reference: FungalSubstrateReference | None = None
        self._taxon_reference_note: str | None = None
        self._taxon_reference_read = False
        # BGC-MAP (upstream EvoCatalysis code, T43) runs in funsuite-bgc-mac-map through the batch
        # driver (T85): every (prediction, SMILES, region) waits here until one driver run scores
        # them all; every skip or failure is recorded here and written into the report metadata.
        self._pending_map: list[tuple[TierAStructurePrediction, str, str, Path]] = []
        self._map_unavailable: bool = False
        self.bgc_map_warnings: list[dict[str, Any]] = []
        # Every antiSMASH, RAIChU and RiPP problem of the sample (T115), written to the report's
        # `metadata.chemical_structure_warnings`; each BGC's own are also in its `metadata.chemical_structure_warnings`.
        self.chemical_structure_warnings: list[dict[str, Any]] = []
        # The routing-evidence problems of a file the whole sample depends on, already listed once (T227).
        self._routing_shared: set[tuple[str | None, str]] = set()
        self.timeout_min = timeout_min
        self.cpus = cpus
        self._time_limit: TimeLimit | None = None

    def time_limit(self) -> TimeLimit:
        """The Chemical Structure budget: started by :meth:`process_sample`, else on first use."""
        if self._time_limit is None:
            self._time_limit = TimeLimit.start(
                "chemical_structure", self.timeout_min, tool="the BGC-MAP, MASPR and PARAS driver runs (Chemical Structure, funsuite chemical-structure)"
            )
        return self._time_limit

    def _scope_loci(self, bgc: ConsolidatedBGC) -> frozenset[str] | None:
        """The locus tags of the genes of ``bgc`` this step reads (``None``: every gene), by ``gene_scope`` (T443 part b)."""
        return gene_scope_view(bgc, self.gene_scope).loci

    def _scope_record(self, bgc: ConsolidatedBGC) -> dict[str, Any]:
        """``metadata.gene_scope`` of a record: what the step was asked to read, what it read and why they differ.

        ``genes`` is the number of genes of the BGC the step read (the core's, or the envelope's); ``core_rule_version`` is the
        rule that made the core read (``null`` when the envelope was read); ``reason`` names why the envelope was read when the
        core was asked for (the BGC records no core), ``null`` otherwise. An **empty** core is read as empty: ``genes`` is 0 and
        ``core_status`` ``empty`` carries the core's own reason, so a BGC with no core protein says why it has none.
        """
        view = gene_scope_view(bgc, self.gene_scope)
        core = bgc.core if view.used == "core" else None
        return {
            "requested": view.requested,
            "used": view.used,
            "genes": len(view.loci) if view.loci is not None else len(bgc.genes),
            "core_rule_version": core.rule_version if core is not None else None,
            "core_status": core.status if core is not None else None,
            "reason": view.reason or (core.reason if core is not None and core.status == "empty" else None),
        }

    def _scope_summary(self, predictions: Sequence[TierAStructurePrediction]) -> dict[str, Any]:
        """``metadata.gene_scope`` of the report: the scope asked for and the BGCs by what each record read."""
        records = [p.metadata.get("gene_scope") or {} for p in predictions]
        return {
            "requested": self.gene_scope,
            "core": sum(1 for r in records if r.get("used") == "core" and r.get("core_status") == "defined"),
            "empty_core": sum(1 for r in records if r.get("used") == "core" and r.get("core_status") == "empty"),
            "envelope": sum(1 for r in records if r.get("used") == "envelope"),
            "envelope_because_no_core_recorded": sum(
                1 for r in records if r.get("requested") == "core" and r.get("used") == "envelope"
            ),
        }

    def register_tool(self, tool: BaseTierATool) -> None:
        """Register a new Tier A structure prediction tool plugin."""
        self._tools.append(tool)
        logger.info("Registered Tier A tool plugin: %s (%s)", tool.name, tool.version)

    def maspr_runner(self) -> MasprRunner:
        """The MASPR runner of ``engine="maspr"`` (its driver starts on the first query)."""
        if self._maspr is None:
            self._maspr = MasprRunner(threads=self.cpus)
        return self._maspr

    def close(self) -> None:
        """Release what the MASPR runner kept (the answers of the sample; no process outlives a run) and the proteins read from the GenBank."""
        if self._maspr is not None:
            self._maspr.close()
        self._gene_proteins = GenbankProteins()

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

    def _specificity_domains(
        self,
        bgc: ConsolidatedBGC,
        maspr_file: Path | str | None,
        engine: str,
        antismash_data: dict[str, list[dict[str, Any]]] | None,
        **kwargs: Any,
    ) -> list[ADomainFeature]:
        """The catalytic A and AT domains of a Tier A ``bgc`` with every registered tool's call on them.

        What :meth:`predict_bgc` hands :class:`MasprRunner` under ``engine="maspr"`` (and what
        :meth:`process_sample` hands it up front to fetch the whole sample's answers in one go):
        the domains the registered tools extracted, then each tool's prediction, the external
        ``--maspr-output`` file applied first.
        """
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

        # Only the genes of the scope (T443 part b): a domain of a gene outside the core is no domain of this BGC's core
        loci = self._scope_loci(bgc)
        if loci is not None:
            all_catalytic_domains = [dom for dom in all_catalytic_domains if dom.locus_tag in loci]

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
        return all_catalytic_domains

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
        defer_bgc_map: bool = False,
        routing_sources: RoutingEvidenceSources | None = None,
        routing_evidence: _Evidence | None = None,
        **kwargs: Any,
    ) -> TierAStructurePrediction:
        """Process a single consolidated BGC through Chemical Structure: harvest the evidence, route it, run what the route allows.

        The structure route (T228, :mod:`funsuite_bgc_np.structure_routing`) is computed first, from the evidence of the
        BGC's core proteins, and **it decides what runs** (T233, :func:`~funsuite_bgc_np.structure_routing.plan_engines`):
        RAIChU only when the locus route is ``A_ASSEMBLE``; the A-domain predictors' calls are recorded for an ``A_ASSEMBLE``
        locus, for the NRPS-like cores of an ``A_PARTIAL`` one and for the NRPS module of a fused PKS-NRPS core of a
        ``B_HOMOLOGY`` one (substrate only, no SMILES); the RiPP precursor hunter runs for an ``A_PARTIAL`` RiPP
        (core-peptide candidates only, no SMILES); the rest of ``B_HOMOLOGY``, ``B_CLASS``, ``REVIEW`` and ``SKIP`` run
        nothing beyond the evidence harvest. ``tractability_tier`` is derived from the route
        (:func:`~funsuite_bgc_np.structure_routing.tractability_tier_for`).

        Args:
            bgc: The ConsolidatedBGC instance to evaluate.
            maspr_file: Optional external specificity predictions file (TSV/CSV/JSON).
            engine: Prediction engine ('ensemble', 'maspr', 'antismash', 'raichu').
            antismash_data: Harvested antiSMASH catalytic domains.
            antismash_dir: Optional antiSMASH directory for region GBK extraction.
            output_svg_dir: Optional destination directory for RAIChU SVG diagrams.
            skip_raichu: Whether to skip chemical structure synthesis and SVG rendering.
            skip_bgc_map: Whether to skip BGC-MAP cross-modal structure matching.
            defer_bgc_map: Queue the BGC-MAP score instead of computing it now; the caller runs
                :meth:`score_pending_bgc_map` once for every queued BGC (``process_sample``).
            routing_sources: The sample's BGC Mining files the routing evidence is read from (T227);
                ``process_sample`` passes one for the whole sample, a lone call reads ``antismash_dir`` only.
            routing_evidence: The evidence ``process_sample`` already harvested for this BGC (it routes the whole
                sample up front when MASPR is asked); omitted, it is harvested here.
            **kwargs: Extra arguments forwarded to tool prediction methods.

        Returns:
            TierAStructurePrediction: the route, why, and what the route let run (domains, monomers, SMILES).
        """
        evidence = routing_evidence or self._routing_evidence(bgc, antismash_dir, routing_sources, antismash_data)
        return self._predict_routed(
            bgc,
            evidence,
            maspr_file=maspr_file,
            engine=engine,
            antismash_data=antismash_data,
            antismash_dir=antismash_dir,
            output_svg_dir=output_svg_dir,
            skip_raichu=skip_raichu,
            skip_bgc_map=skip_bgc_map,
            defer_bgc_map=defer_bgc_map,
            **kwargs,
        )

    def _route(
        self,
        bgc: ConsolidatedBGC,
        evidence: _Evidence,
        maspr_file: Path | str | None,
        engine: str,
        antismash_data: dict[str, list[dict[str, Any]]] | None,
        a_domains: Callable[[], Sequence[ADomainFeature]] | None = None,
        **kwargs: Any,
    ) -> RoutingResult:
        """The structure route of ``bgc`` from its evidence (T228). Pure but for the in-process A-domain predictors.

        Gate G5 reads the calls on the A domains of the NRPS assembly line, and only when G1, G3, G4 and G6 left it a
        candidate (design 5.2): ``a_domains`` is called then, and only then. The calls are the ones this run's engine makes
        (antiSMASH's consensus, the Stachelhaus-NN match, an external ``--maspr-output`` file; under ``engine="maspr"`` MASPR's,
        asked about the line alone), so a route never depends on a predictor the run did not ask. Decision D17: any
        predictor's call counts. ``a_domains`` replaces them (the MASPR pre-pass asks which proteins MASPR may be asked
        about, before any call exists).
        """
        line = set(nrps_line_loci(evidence.cores))

        def calls() -> list[ADomainFeature]:
            domains = self._specificity_domains(bgc, maspr_file, engine, antismash_data, **kwargs)
            if engine == "maspr":
                domains = self._ask_maspr(bgc, domains, line, antismash_data, **kwargs)
            # PARAS (opt-in, T243) last: a domain only PARAS calls passes G5 (decision D17: any predictor's call counts).
            return self._ask_paras(bgc, domains, line, antismash_data)

        return route_locus(routing_inputs(bgc, evidence.cores, evidence.problem_files, a_domains or calls))

    def _maspr_domains(
        self,
        bgc: ConsolidatedBGC,
        evidence: _Evidence,
        maspr_file: Path | str | None,
        engine: str,
        antismash_data: dict[str, list[dict[str, Any]]] | None,
        **kwargs: Any,
    ) -> list[ADomainFeature]:
        """The A domains MASPR may be asked about for ``bgc`` before any call exists (the pre-pass of ``--engine maspr``).

        The route is asked which proteins MASPR may be asked about (:attr:`RoutingResult.maspr_loci`: the NRPS line once
        G1, G3, G4 and G6 pass, and the NRPS-like cores), with no A-domain calls, which gate G5 alone reads; the A domains
        of those proteins are returned.
        """
        loci = set(self._route(bgc, evidence, maspr_file, engine, antismash_data, a_domains=lambda: [], **kwargs).maspr_loci)
        if not loci:
            return []
        return [
            dom
            for dom in self._specificity_domains(bgc, maspr_file, engine, antismash_data, **kwargs)
            if dom.domain_type == "A" and dom.locus_tag in loci
        ]

    def _ask_maspr(
        self,
        bgc: ConsolidatedBGC,
        domains: list[ADomainFeature],
        loci: Collection[str],
        antismash_data: dict[str, list[dict[str, Any]]] | None,
        **kwargs: Any,
    ) -> list[ADomainFeature]:
        """``domains`` with MASPR's calls on the A domains of the proteins in ``loci`` only (T233: MASPR is asked about the
        cores the route allows, never about another protein of the BGC, which keeps the specificity runner's answer)."""
        chosen = [i for i, dom in enumerate(domains) if dom.locus_tag in loci]
        if not chosen:
            return domains
        called = self.maspr_runner().predict(
            bgc=bgc, domains=[domains[i] for i in chosen], antismash_data=antismash_data, genbank=self._gene_proteins, **kwargs
        )
        merged = list(domains)
        for index, dom in zip(chosen, called, strict=True):
            merged[index] = dom
        return merged

    def _ask_paras(
        self,
        bgc: ConsolidatedBGC,
        domains: list[ADomainFeature],
        loci: Collection[str],
        antismash_data: dict[str, list[dict[str, Any]]] | None,
    ) -> list[ADomainFeature]:
        """``domains`` with PARAS's call added last on the A domains of the proteins in ``loci`` (T243; unchanged without
        ``--paras``). The same proteins MASPR is asked about, answered by the driver run :meth:`process_sample` made up front."""
        if self._paras is None or not loci:
            return domains
        return self._paras.annotate(bgc.consolidated_id, domains, loci, self._paras_proteins(bgc, loci, antismash_data))

    def _paras_proteins(
        self, bgc: ConsolidatedBGC, loci: Collection[str], antismash_data: dict[str, list[dict[str, Any]]] | None
    ) -> dict[str, str]:
        """``{locus_tag: protein}`` PARAS is asked about for the genes ``loci`` of ``bgc``: the antiSMASH harvest's translation (the protein MASPR is
        sent), else, for a gene the harvest holds none of, its ``/translation`` in the GenBank BGC Mining wrote (T765, :func:`gene_proteins`, the same
        source MASPR reads since T774). A gene with neither keeps the reason, which PARAS's note and warning give (the GenBank's, not "no protein
        sequence" alone)."""
        if self._paras is None:
            return locus_proteins(loci, antismash_data)
        found = gene_proteins(bgc, loci, antismash_data, self._gene_proteins)
        for locus_tag, why in found.why_none.items():
            self._paras.note_no_protein(locus_tag, why)
        return found.proteins

    # -- Which call the structure uses (T453, decision 56) -----------------------------------

    def _fungal_reference(self) -> FungalSubstrateReference | None:
        """The references ``implausible_for_taxon`` is read from, read once per predictor: the A-domain substrates of MIBiG 5.0rc1's
        active entries (T469: the table committed with the package, so it is always there) and the fungal and other-taxa domains of
        the pinned Stachelhaus table.

        A source that cannot be read is left out and said in ``metadata.substrate_selection.taxon_reference_note`` (an engine that
        does not use the matcher does not pre-flight the Stachelhaus table, so it has none): never a silent guess, and the marker is
        then read from the sources that were; ``None`` (no call carries a marker) only when neither could be read.
        """
        if self._taxon_reference_read:
            return self._taxon_reference
        self._taxon_reference_read = True
        parts: list[FungalSubstrateReference] = []
        notes: list[str] = []
        try:
            rows, record = read_fungal_substrate_table()
            parts.append(FungalSubstrateReference.from_mibig_table(rows, record, RaichuRunner.map_substrate))
        except (ValueError, OSError) as exc:
            notes.append(f"the A-domain substrates of MIBiG could not be read ({error_text(exc)})")
        runner = next((t for t in self._tools if isinstance(t, StachelhausNnRunner)), None)
        if runner is None:
            notes.append("no Stachelhaus-NN runner is registered, so the Stachelhaus table was not read")
        else:
            try:
                matcher = runner.matcher
                parts.append(
                    FungalSubstrateReference.from_stachelhaus_rows(
                        matcher.reference_rows,
                        RaichuRunner.map_substrate,
                        f"{STACHELHAUS_REFERENCE_FILE} (sha256 {matcher.reference_sha256}): the domains whose kingdom column is Fungi",
                    )
                )
            except (ValueError, OSError) as exc:
                notes.append(f"the Stachelhaus-NN reference table could not be read ({error_text(exc)})")
        self._taxon_reference = FungalSubstrateReference.combined(parts) if parts else None
        self._taxon_reference_note = "; ".join(notes) or None
        return self._taxon_reference

    def _select_substrates(self, domains: Sequence[ADomainFeature]) -> list[ADomainFeature]:
        """``domains`` with, on every A domain, the call the structure uses (T453, decision 56).

        Each call gets its ``score_type`` (when a producer wrote none) and its ``implausible_for_taxon`` marker, then
        :func:`~funsuite_bgc_np.substrate_selection.select_substrate` chooses ``substrate_called`` (the first call of the order PARAS
        above its floor, antiSMASH, Stachelhaus-NN, MASPR, ...), ``substrate_drawn`` (the first call in that order RAIChU has a name
        for) and ``selection_basis``. The specificity runner's headline (``predicted_substrate`` ...) and every call's rank are left
        as they are. AT domains are not selected. Pure but for reading the reference table once; the drawing is
        :meth:`_finalize_drawing`'s.
        """
        reference = self._fungal_reference()
        # the first A domain of the record opens the line: RAIChU draws an acid (anthranilic acid ...) there and nowhere else
        starter_id = next((d.domain_id for d in domains if d.domain_type == "A"), None)

        def marked(call: PredictorCall) -> PredictorCall:
            plausible = reference.judge(call.substrate) if reference is not None and _called_substrate(call.substrate) else None
            return call.model_copy(
                update={"score_type": call.score_type or score_type_for(call.tool), "implausible_for_taxon": plausible}
            )

        out: list[ADomainFeature] = []
        for dom in domains:
            if dom.domain_type != "A":
                out.append(dom)
                continue
            if dom.predictor_calls:
                calls = [marked(call) for call in dom.predictor_calls]
            elif _called_substrate(dom.predicted_substrate):
                # a domain made outside the runners (a test, an external flow) holds its headline only: it is its one call
                calls = [
                    marked(
                        PredictorCall(
                            tool=dom.tool,
                            method=dom.method,
                            substrate=str(dom.predicted_substrate).strip(),
                            confidence=dom.confidence,
                            rank=1,
                        )
                    )
                ]
            else:
                calls = []
            starter = dom.domain_id == starter_id
            selection = select_substrate(
                calls,
                lambda text, starter=starter: RaichuRunner.map_substrate_at(text, starter),
                self._selection,
                lambda text, starter=starter: RaichuRunner.why_not_drawable(text, starter),
            )
            update: dict[str, Any] = {
                "substrate_called": selection.called,
                "substrate_drawn": selection.drawn,
                "selection_basis": selection.basis,
            }
            if dom.predictor_calls:  # a headline call made up above is not written back
                update["predictor_calls"] = calls
            out.append(dom.model_copy(update=update))
        return out

    @staticmethod
    def _not_drawn(domains: Sequence[ADomainFeature], why: str) -> list[ADomainFeature]:
        """``domains`` for a record that holds no structure: nothing was drawn, so ``substrate_drawn`` is ``None`` and the selection's
        drawing sentences go (``why`` says why nothing was drawn); the called substrate and the plausibility marker stay."""
        out: list[ADomainFeature] = []
        for dom in domains:
            basis = dom.selection_basis
            if dom.domain_type != "A" or basis is None:
                out.append(dom)
                continue
            kept = [w for w in basis.warnings if w == SELECTION_WARNING_IMPLAUSIBLE]
            reason = basis.reason.split("; RAIChU cannot draw", 1)[0]
            out.append(
                dom.model_copy(
                    update={
                        "substrate_drawn": None,
                        "selection_basis": basis.model_copy(
                            update={"drawn_rule": DRAWN_RULE_NOT_DRAWN, "warnings": kept, "reason": f"{reason}; {why}"}
                        ),
                    }
                )
            )
        return out

    def _finalize_drawing(self, domains: Sequence[ADomainFeature], raichu_details: dict[str, Any]) -> list[ADomainFeature]:
        """``domains`` with ``substrate_drawn`` set from what RAIChU drew for each module of the headline assembly (T453).

        ``raichu_details.modules`` (:meth:`RaichuRunner.resolve_substrate`, :meth:`RaichuRunner.build_cluster_from_region`) is the
        record of the module each domain opens: the selection's drawn call where it was told to RAIChU, antiSMASH's region-file
        substrate where RAIChU kept it (the selection had none to put in its place), nothing where the module was drawn as a
        wildcard. A domain that opens no module of the assembly was not drawn.
        """
        modules = {
            module["domain_id"]: module
            for module in raichu_details.get("modules", [])
            if isinstance(module, dict) and module.get("domain_id")
        }
        out: list[ADomainFeature] = []
        for dom in domains:
            basis = dom.selection_basis
            if dom.domain_type != "A" or basis is None:
                out.append(dom)
                continue
            module = modules.get(dom.domain_id)
            if module is None:
                out.extend(self._not_drawn([dom], "this domain opens no module of the assembled structure"))
                continue
            source = module.get("substrate_source")
            if source in (SUBSTRATE_SOURCE_DOMAIN_CALL, SUBSTRATE_SOURCE_FIRST_DRAWABLE):
                out.append(dom)  # the drawn call the selection made, as told to RAIChU
            elif source == SUBSTRATE_SOURCE_REGION_GBK:
                kept = dom.substrate_drawn
                if kept is not None and kept.raichu_substrate == module.get("raichu_substrate"):
                    out.append(dom)  # RAIChU kept a substrate that is the selection's own
                    continue
                antismash_called = dom.substrate_called is not None and dom.substrate_called.tool.casefold().startswith("antismash")
                warnings = [w for w in basis.warnings if w != SELECTION_WARNING_UNDRAWABLE_OUTRANKS and w != SELECTION_WARNING_DRAWN_DIFFERS]
                if not antismash_called:
                    warnings.append(SELECTION_WARNING_DRAWN_DIFFERS)
                region = str(module.get("raichu_substrate"))
                out.append(
                    dom.model_copy(
                        update={
                            "substrate_drawn": SubstrateChoice(
                                substrate=region,
                                tool="antiSMASH",
                                raichu_substrate=region,
                            ),
                            "selection_basis": basis.model_copy(
                                update={
                                    "drawn_rule": DRAWN_RULE_REGION_FILE,
                                    "warnings": warnings,
                                    "reason": basis.reason.split("; RAIChU cannot draw", 1)[0]
                                    + f"; RAIChU kept {region}, the substrate antiSMASH's region file resolved, for this module",
                                }
                            ),
                        }
                    )
                )
            else:  # drawn as RAIChU's wildcard: no call has a RAIChU name
                out.append(
                    dom.model_copy(
                        update={
                            "substrate_drawn": None,
                            "selection_basis": basis.model_copy(update={"drawn_rule": DRAWN_RULE_NONE_DRAWABLE}),
                        }
                    )
                )
        return out

    def _selection_warnings(self, bgc: ConsolidatedBGC, domains: Sequence[ADomainFeature]) -> list[dict[str, Any]]:
        """One ``substrate-selection`` entry of ``chemical_structure_warnings`` per A domain whose selection says a reader must look
        at something (:data:`~funsuite_bgc_np.consolidation.models.SELECTION_WARNING_DRAWN_DIFFERS` and the other two codes): the
        drawn substrate is not the called one, a call RAIChU cannot draw outranks one it can, or a substrate is not in the fungal
        references (a marker, never a veto). The sentence is the selection's own reason, with the codes."""
        out: list[dict[str, Any]] = []
        for dom in domains:
            basis = dom.selection_basis
            if dom.domain_type != "A" or basis is None or not basis.warnings:
                continue
            out.append(
                chemical_structure_warning(
                    "substrate-selection",
                    f"A domain {dom.domain_id} ({', '.join(basis.warnings)}): {basis.reason}",
                    bgc_id=bgc.consolidated_id,
                )
            )
        return out

    def substrate_selection_metadata(self, predictions: Sequence[TierAStructurePrediction]) -> dict[str, Any]:
        """The report's ``metadata.substrate_selection`` (T453): the rule in force (decision 56's order and provisional floor, with
        its version), the fungal reference read (or why none was) and what the rule did in this run, counted from the records."""
        selected = [
            dom for pred in predictions for dom in pred.a_domains if dom.domain_type == "A" and dom.selection_basis is not None
        ]
        reference = self._fungal_reference()
        return {
            **self._selection.record(),
            "taxon_reference": reference.record() if reference is not None else None,
            "taxon_reference_note": self._taxon_reference_note,
            "domains_selected": len(selected),
            "called_by_paras_above_floor": sum(1 for d in selected if d.selection_basis and d.selection_basis.called_rule == CALLED_RULE_PARAS_ABOVE_FLOOR),
            "drawn_differs_from_called": sum(1 for d in selected if d.selection_basis and SELECTION_WARNING_DRAWN_DIFFERS in d.selection_basis.warnings),
            "implausible_for_taxon": sum(1 for d in selected if d.selection_basis and SELECTION_WARNING_IMPLAUSIBLE in d.selection_basis.warnings),
        }

    def _paras_tools(self) -> list[str]:
        """The tool name PARAS adds to a record's ``tools_executed`` (``[]`` without ``--paras``)."""
        return [self._paras.tool] if self._paras is not None else []

    def _predict_routed(
        self,
        bgc: ConsolidatedBGC,
        evidence: _Evidence,
        maspr_file: Path | str | None,
        engine: str,
        antismash_data: dict[str, list[dict[str, Any]]] | None,
        antismash_dir: Path | str | None,
        output_svg_dir: Path | str | None,
        skip_raichu: bool,
        skip_bgc_map: bool,
        defer_bgc_map: bool,
        **kwargs: Any,
    ) -> TierAStructurePrediction:
        """Route ``bgc`` from ``evidence`` and build the record the route allows (see :meth:`predict_bgc`)."""
        result: RoutingResult | None = None
        routing_error: str | None = None
        try:
            result = self._route(bgc, evidence, maspr_file, engine, antismash_data, **kwargs)
        except Exception as exc:  # the route could not be computed: nothing runs for it, and the record says so
            routing_error = error_text(exc)
        plan = plan_engines(result)
        logger.info(
            "BGC %s (%s): structure route %s, %s",
            bgc.consolidated_id,
            bgc.consensus_class,
            result.structure_route if result else "not computed",
            plan.describe(),
        )

        if plan.assemble:
            prediction = self._assembled_record(
                bgc, evidence, result, maspr_file, engine, antismash_data, antismash_dir, output_svg_dir, skip_raichu, **kwargs
            )
        elif plan.route == A_PARTIAL:
            prediction = self._partial_record(bgc, evidence, result, plan, maspr_file, engine, antismash_data, antismash_dir, **kwargs)
        else:
            # B_HOMOLOGY, B_CLASS, REVIEW, SKIP hold no structure; a fused PKS-NRPS core of a B_HOMOLOGY locus still has its
            # NRPS module's A-domain calls recorded (T237, the same predictors as an NRPS-like core's).
            module_calls = (
                self._substrate_calls(
                    bgc, plan.module_loci, LOW_CONFIDENCE_NRPS_MODULE, maspr_file, engine, antismash_data, **kwargs
                )
                if plan.module_loci
                else []
            )
            prediction = self._bypassed_record(
                bgc, evidence, result, routing_error, module_calls, engine, antismash_data, antismash_dir
            )
        bgc.structure_prediction = prediction
        # The genes this record was made from (T443 part b): the core extent, or the envelope where it was asked for or the
        # BGC records no core
        prediction.metadata["gene_scope"] = self._scope_record(bgc)
        if self._paras is not None:
            # PARAS is opt-in: only a run that asked for it writes the key, so a report without `--paras` is what it was (T430).
            prediction.metadata["paras_requested"] = True
        self._warn_unrouted(bgc, prediction, result, routing_error)
        if self._paras is not None and (paras_warnings := self._paras.take_warnings(bgc.consolidated_id)):
            # What PARAS could not be joined to (T243): on the record and in the report, once per BGC.
            self._append_warnings(prediction, paras_warnings)

        # Cross-modal structure matching with BGC-MAP (upstream code; misses are recorded). Only a SMILES RAIChU assembled is
        # scored, so only an A_ASSEMBLE locus can reach it; a partial structure (a wildcard atom) is not scored and
        # `_queue_bgc_map` records why (T113).
        if plan.assemble and not skip_bgc_map and prediction.predicted_structure_smiles:
            gbk_file = self._find_bgc_genbank(bgc, antismash_dir=antismash_dir)
            self._queue_bgc_map(prediction, bgc, prediction.predicted_structure_smiles, gbk_file, skip_bgc_map)
            if not defer_bgc_map:
                self.score_pending_bgc_map()
        return prediction

    @staticmethod
    def _route_fields(result: RoutingResult | None, evidence: _Evidence) -> dict[str, Any]:
        """The route fields of a record: the routed cores, the locus route and why. A route that could not be computed
        leaves the evidence as harvested and every route field empty."""
        if result is None:
            return {"cores": evidence.cores}
        return {
            "cores": result.cores,
            "structure_route": result.structure_route,
            "route_reasons": result.route_reasons,
            "mixed_locus": result.mixed_locus,
            "tailoring_modelled": TAILORING_MODELLED,
            "route_method": ROUTE_METHOD,
        }

    def _warn_unrouted(
        self,
        bgc: ConsolidatedBGC,
        prediction: TierAStructurePrediction,
        result: RoutingResult | None,
        routing_error: str | None,
    ) -> None:
        """Record what the route could not do: a label the approved mapping has no row for makes its core ``REVIEW`` and adds a
        ``routing-mapping`` entry; a route that could not be computed adds a ``routing`` entry and no engine ran for it."""
        if result is None:
            self._append_warnings(
                prediction,
                [
                    chemical_structure_warning(
                        "routing",
                        f"the structure route of {bgc.consolidated_id} was not computed ({routing_error}); "
                        "no engine ran for it",
                        bgc_id=bgc.consolidated_id,
                    )
                ],
            )
            return
        if result.unclassified:
            self._append_warnings(
                prediction,
                [
                    chemical_structure_warning(
                        "routing-mapping",
                        f"{label.tool} wrote {label.label!r} for {label.locus_tag}, which the approved mapping "
                        f"({MAPPING_SOURCE}) has no row for: the core is routed REVIEW",
                        bgc_id=bgc.consolidated_id,
                    )
                    for label in result.unclassified
                ],
            )

    # -- The records the route allows (T233) -------------------------------------------------

    def _substrate_calls(
        self,
        bgc: ConsolidatedBGC,
        loci: Collection[str],
        reason: str,
        maspr_file: Path | str | None,
        engine: str,
        antismash_data: dict[str, list[dict[str, Any]]] | None,
        **kwargs: Any,
    ) -> list[ADomainFeature]:
        """The A-domain calls on the proteins ``loci`` of an ``A_PARTIAL`` contribution: the substrate only, no structure.

        The same predictors as an assembled locus's (antiSMASH's consensus, the Stachelhaus-NN match, an external
        ``--maspr-output`` file; MASPR when ``engine`` is ``maspr``, asked about these proteins alone), on the A domains of
        ``loci`` only, so no AT domain of a PKS is ever recorded and the A domain of another protein of the BGC is dropped.
        Each call is flagged ``low_confidence`` with ``reason`` (the NRPS-like core's, or the NRPS module of a fused
        PKS-NRPS's), in protein order. Used by :meth:`_partial_record` and, since T237, by the bypassed record of a
        ``B_HOMOLOGY`` locus with a fused PKS-NRPS core.
        """
        wanted = set(loci)
        isolated = [
            dom
            for dom in self._specificity_domains(bgc, maspr_file, engine, antismash_data, **kwargs)
            if dom.domain_type == "A" and dom.locus_tag in wanted
        ]
        if engine == "maspr":
            isolated = self._ask_maspr(bgc, isolated, wanted, antismash_data, **kwargs)
        isolated = self._ask_paras(bgc, isolated, wanted, antismash_data)
        # T453: the call the selection prefers is recorded (substrate_called); no structure is drawn on this route
        isolated = self._not_drawn(
            self._select_substrates(order_domain_features(isolated)),
            "this record holds the A-domain calls only: no structure is drawn on its route",
        )
        return [
            dom.model_copy(update={"metadata": {**dom.metadata, "low_confidence": True, "low_confidence_reason": reason}})
            for dom in isolated
        ]

    def _bypassed_record(
        self,
        bgc: ConsolidatedBGC,
        evidence: _Evidence,
        result: RoutingResult | None,
        routing_error: str | None,
        domains: Sequence[ADomainFeature] = (),
        engine: str = "ensemble",
        antismash_data: dict[str, list[dict[str, Any]]] | None = None,
        antismash_dir: Path | str | None = None,
    ) -> TierAStructurePrediction:
        """The record of a BGC whose locus route holds no structure engine (``B_HOMOLOGY``, ``B_CLASS``, ``REVIEW``, ``SKIP``).

        It holds the route and why, the cores' evidence, the analog hit and the hint (all recorded whatever the route),
        no monomer, SMILES or SVG, and ``metadata.reason``: the route's own words (:func:`bypass_reason`). A
        locus with an iterative PKS core also keeps T204's ``gate_rule`` and ``iterative_pks_evidence``, derived from the
        route evidence, which the web's bypass note reads until phase 3. ``domains`` are the A-domain calls of the NRPS
        module of a fused PKS-NRPS core (T237; empty for every other record): they are the record's ``a_domains`` and the
        record then says, in ``metadata``, which tools made them. Nothing else changes: it is still a bypassed record, with
        no structure and ``structure_source`` ``none``.
        """
        if result is None:
            metadata: dict[str, Any] = {"reason": TractabilityGate.REASON_ROUTE_FAILED}
        else:
            iterative = iterative_pks_evidence(result.cores, bgc.tool_predictions)
            if iterative:
                metadata = {
                    "reason": TractabilityGate.REASON_ITERATIVE_PKS,
                    "gate_rule": ROUTE_METHOD,
                    "iterative_pks_evidence": [entry.model_dump() for entry in iterative],
                }
                logger.info(
                    "BGC %s (%s) holds no structure: %s",
                    bgc.consolidated_id,
                    bgc.consensus_class,
                    "; ".join(f"{e.tool_name} {e.original_id} wrote {e.raw_class!r}" for e in iterative),
                )
            else:
                metadata = {"reason": bypass_reason(result)}
        if domains:
            metadata["tools_executed"] = (
                [t.name for t in self._tools] + ([MASPR_TOOL] if engine == "maspr" else []) + self._paras_tools()
            )
            metadata["engine"] = engine
            metadata["total_domains_detected"] = len(domains)
        prediction = TierAStructurePrediction(
            bgc_id=bgc.consolidated_id,
            consensus_class=bgc.consensus_class,
            tractability_tier=tractability_tier_for(result.structure_route if result else None),
            status=TractabilityGate.STATUS_BYPASSED,
            a_domains=list(domains),
            predicted_monomer_sequence=[],
            structure_source=structure_source_for(None),
            hint_smiles=evidence.hints,
            analog_hit=analog_hits(bgc.mibig_top_hit, bgc.funbgcs_similar_bgc),
            metadata=metadata,
            **self._route_fields(result, evidence),
        )
        # What could not be read for this BGC (T115): the antiSMASH files the recorded domains come from, listed once in the
        # report and inherited here (a record with no domain depends on none of them).
        inherited = self._antismash_problems_for(bgc, antismash_data, antismash_dir) if domains else []
        self._attach_warnings(
            prediction,
            self._not_already_said(evidence.own, inherited),
            inherited=[*inherited, *self._not_already_said(evidence.inherited, inherited)],
        )
        return prediction

    def _partial_record(
        self,
        bgc: ConsolidatedBGC,
        evidence: _Evidence,
        result: RoutingResult | None,
        plan: EnginePlan,
        maspr_file: Path | str | None,
        engine: str,
        antismash_data: dict[str, list[dict[str, Any]]] | None,
        antismash_dir: Path | str | None,
        **kwargs: Any,
    ) -> TierAStructurePrediction:
        """The record of an ``A_PARTIAL`` locus: building blocks only, **no SMILES** (decisions D11 and D12).

        * NRPS-like cores: the A-domain calls of those cores (antiSMASH's consensus, the Stachelhaus-NN match, MASPR when
          asked), each flagged ``low_confidence`` in its ``metadata``; the monomer sequence stays empty because an
          NRPS-like enzyme has no assembly line to order the calls in, and RAIChU does not run.
        * A fungal RiPP core: the precursor hunter's core-peptide candidates (``raichu_details`` keeps the hunter's
          fields under the key the page reads; RAIChU assembled nothing), a hypothesis of ``funsuite-heuristic:ripp-hunter``.
          When no antiSMASH region GenBank is found for the BGC, the hunter has nothing to read (T355's ``ripp-hunter``
          warning) and the record carries FunBGCeX's own RiPP precursor call instead (T372, ``funbgcex_ripp_calls``: read
          from FunBGCeX's analysis file by the routing evidence, nothing computed; also under ``--skip-ripp``).
        """
        assert result is not None
        domains: list[ADomainFeature] = []
        if plan.substrate_loci:
            domains = self._substrate_calls(
                bgc, plan.substrate_loci, LOW_CONFIDENCE_NRPS_LIKE, maspr_file, engine, antismash_data, **kwargs
            )

        warnings: list[dict[str, Any]] = []
        raichu_details: dict[str, Any] = {}
        ripp_ran = False
        ripp_error: str | None = None  # why the hunter did not run for a RiPP record (T430)
        funbgcex_ripp_calls: list[FunbgcexRippCall] | None = None
        if plan.ripp:
            logger.info(
                "Routing RiPP BGC %s (%s) to the precursor hunter (core-peptide candidates, no structure)...",
                bgc.consolidated_id,
                bgc.consensus_class,
            )
            from .ripp import RIPP_HUNTER_METHOD, FungalRippPrecursorHunter

            gbk_file = self._find_bgc_genbank(bgc, antismash_dir=antismash_dir)
            # The hunter reads the region GenBank and assembles nothing: no RAIChU, so no engine test and no `skip_raichu`.
            if gbk_file and gbk_file.is_file() and not kwargs.get("skip_ripp", False):
                ripp_ran = True
                try:
                    hunt_res: dict[str, Any] | None = FungalRippPrecursorHunter.hunt(gbk_file)
                except RippInputError as exc:
                    # The region file cannot be read: no precursor was searched. Recorded on the BGC
                    # (its raichu_details.error) and in the report, not a "no candidate" result.
                    hunt_res = None
                    raichu_details = {"source_mode": "none", "region_file": gbk_file.name, "error": str(exc)}
                    warnings.append(
                        chemical_structure_warning(
                            "ripp-hunter",
                            f"RiPP precursor search skipped, its GenBank could not be read: {exc}",
                            bgc_id=bgc.consolidated_id,
                            file=gbk_file.name,
                        )
                    )
                for note in (hunt_res or {}).get("warnings", []):
                    warnings.append(chemical_structure_warning("ripp-hunter", note, bgc_id=bgc.consolidated_id, file=gbk_file.name))
                top_cand = (hunt_res or {}).get("top_candidate")
                if hunt_res is not None and top_cand and top_cand.get("core_peptide"):
                    core_pep = top_cand["core_peptide"]
                    raichu_details = {
                        "source_mode": "fungal_ripp_hunter",
                        "core_peptide": core_pep,
                        "full_precursor": top_cand.get("sequence", core_pep),
                        "ripp_family_hypothesis": top_cand.get("ripp_family_hypothesis"),
                        "cleavage_hypothesis": top_cand.get("cleavage_hypothesis"),
                        "ripp_hunter_method": RIPP_HUNTER_METHOD,
                        "machinery": hunt_res.get("machinery", []),
                    }
            elif not kwargs.get("skip_ripp", False):
                # T355: the route planned the hunter and it has no GenBank to read (it reads an antiSMASH region only). Said
                # with the region lookup's own reason, never skipped in silence; `ripp_hunter_method` stays not_computed.
                search = antismash_region_search(bgc, antismash_dir)
                if search.antismash_predicted_nothing and search.region is None:
                    # T765 (as T631 for CHAMOIS, T634 for BGC-MAC): the search PROVED antiSMASH predicted nothing at this locus (no antiSMASH
                    # evidence, no region file of the scaffold over its span), so the hunter is not asked about it: a skip, not a failure,
                    # and no warning. A BGC whose own antiSMASH evidence names a region the tree lacks, a region file that cannot be read
                    # and a search that could not judge stay failures, below.
                    ripp_error = RIPP_HUNTER_NO_ANTISMASH_REGION_REASON
                    logger.info("%s: no antiSMASH region, so the RiPP precursor hunter is skipped for it (%s)", bgc.consolidated_id, search.reason)
                else:
                    why = search.reason or "no GenBank file was found for it"
                    ripp_error = f"RiPP precursor search not run, no antiSMASH region GenBank to read: {why}"
                    warnings.append(chemical_structure_warning("ripp-hunter", ripp_error, bgc_id=bgc.consolidated_id))
            else:
                ripp_error = RIPP_HUNTER_SKIPPED_REASON
            if not (gbk_file and gbk_file.is_file()):
                # T372 (decision 42): with no region for the hunter, the record carries FunBGCeX's own RiPP precursor call, as
                # FunBGCeX wrote it (the routing evidence read it from its analysis file); FunSuite computes nothing from it.
                funbgcex_ripp_calls = list(evidence.funbgcex_ripp_calls)
                logger.info(
                    "BGC %s: no antiSMASH region for the precursor hunter; FunBGCeX's own RiPP precursor call recorded (%d cluster(s))",
                    bgc.consolidated_id,
                    len(funbgcex_ripp_calls),
                )

        metadata: dict[str, Any] = {}
        if plan.substrate_loci:
            metadata["tools_executed"] = (
                [t.name for t in self._tools] + ([MASPR_TOOL] if engine == "maspr" else []) + self._paras_tools()
            )
            metadata["engine"] = engine
            metadata["total_domains_detected"] = len(domains)
        else:
            # Only the branch that ran may be named: the hunter reads a GenBank and calls no RAIChU, and with `skip_ripp`
            # (or no region file) it did not run at all.
            metadata["engine"] = RIPP_ENGINE if ripp_ran else engine
        if plan.ripp:
            from .ripp import RIPP_HUNTER_METHOD

            metadata["ripp_hunter_method"] = RIPP_HUNTER_METHOD if ripp_ran else METHOD_NOT_COMPUTED
            if ripp_error:
                metadata["ripp_hunter_error"] = ripp_error
        metadata.update(
            {
                "total_monomers_predicted": 0,
                "raichu_smiles": None,
                "bgc_map_match_score": None,
                "bgc_map_method": METHOD_NOT_COMPUTED,
            }
        )
        prediction = TierAStructurePrediction(
            bgc_id=bgc.consolidated_id,
            consensus_class=bgc.consensus_class,
            tractability_tier=tractability_tier_for(result.structure_route),
            status=TractabilityGate.STATUS_RIPP if plan.ripp else TractabilityGate.STATUS_ELIGIBLE,
            a_domains=domains,
            predicted_monomer_sequence=[],
            raichu_details=raichu_details,
            structure_source=structure_source_for(None),
            hint_smiles=evidence.hints,
            analog_hit=analog_hits(bgc.mibig_top_hit, bgc.funbgcs_similar_bgc),
            funbgcex_ripp_calls=funbgcex_ripp_calls,
            metadata=metadata,
            **self._route_fields(result, evidence),
        )
        # What could not be read for this BGC (T115): the antiSMASH files its domains come from (listed once in the report,
        # inherited here) and what the hunter failed on (the BGC's own).
        inherited = self._antismash_problems_for(bgc, antismash_data, antismash_dir) if domains else []
        said = [*inherited, *warnings]
        self._attach_warnings(
            prediction,
            [*self._not_already_said(evidence.own, said), *warnings],
            inherited=[*inherited, *self._not_already_said(evidence.inherited, said)],
        )
        return prediction

    def _assembled_record(
        self,
        bgc: ConsolidatedBGC,
        evidence: _Evidence,
        result: RoutingResult | None,
        maspr_file: Path | str | None,
        engine: str,
        antismash_data: dict[str, list[dict[str, Any]]] | None,
        antismash_dir: Path | str | None,
        output_svg_dir: Path | str | None,
        skip_raichu: bool,
        **kwargs: Any,
    ) -> TierAStructurePrediction:
        """The record of an ``A_ASSEMBLE`` locus: a collinear NRPS that passed G1 to G6 (the only route RAIChU runs for).

        Extract the catalytic A and AT domains, call them, assemble the monomer sequence and, with RAIChU, the structure.
        Under ``engine="maspr"`` MASPR is asked about the A domains of the NRPS assembly line only.
        """
        assert result is not None
        logger.info(
            "Routing BGC %s (%s) to collinear structure assembly...",
            bgc.consolidated_id,
            bgc.consensus_class,
        )

        all_catalytic_domains = self._specificity_domains(bgc, maspr_file, engine, antismash_data, **kwargs)

        # MASPR engine: upstream MASPR relabels every A domain of the assembly line it can call (T37, T190)
        if engine == "maspr":
            all_catalytic_domains = self._ask_maspr(
                bgc, all_catalytic_domains, set(result.maspr_loci), antismash_data, **kwargs
            )
        # PARAS (opt-in, T243): its call goes last in predictor_calls, after antiSMASH's, the Stachelhaus-NN match's and MASPR's
        all_catalytic_domains = self._ask_paras(bgc, all_catalytic_domains, set(result.maspr_loci), antismash_data)
        # T453 (decision 56): the call each A domain's structure uses, chosen among every call (PARAS above its floor, antiSMASH,
        # Stachelhaus-NN, MASPR); RAIChU is told the drawn one, and `substrate_drawn` is finalised from what it drew below.
        # Genes in genomic order, domains within a gene in protein order (the first A domain opens the line)
        all_catalytic_domains = self._select_substrates(order_domain_features(all_catalytic_domains))

        # 3. Synthesize chemical structure and SVG diagrams with RAIChU
        predicted_smiles: str | None = None
        cyclic_smiles_list: list[str] = []
        pathway_svg_path: str | None = None
        product_svg_path: str | None = None
        raichu_details: dict[str, Any] = {}

        structure_method: str | None = None
        raichu_used = not skip_raichu and engine in ("ensemble", "raichu")
        alternatives: list[StructureAlternative] = []
        search: AlternativesSearch | None = None
        # What could not be read for this BGC (T115): the antiSMASH files its domains come from
        # (listed once in the report, inherited here) and what RAIChU failed on (the BGC's own).
        inherited = self._antismash_problems_for(bgc, antismash_data, antismash_dir)
        warnings: list[dict[str, Any]] = []
        if raichu_used:
            raichu_res = self._raichu.predict_structure(
                bgc=bgc,
                domains=all_catalytic_domains,
                antismash_dir=antismash_dir,
                output_svg_dir=output_svg_dir,
                gene_loci=self._scope_loci(bgc),
            )
            warnings = list(raichu_res.get("warnings", []))
            predicted_smiles = raichu_res.get("smiles")
            cyclic_smiles_list = raichu_res.get("cyclic_smiles", [])
            pathway_svg_path = raichu_res.get("pathway_svg")
            product_svg_path = raichu_res.get("product_svg")
            raichu_details = raichu_res.get("details", {})
            if predicted_smiles:
                structure_method = upstream_method("raichu", self._raichu.version)
            # Where the predictors disagree about an A domain: the other assemblies, up to the cap (T234, decision D17).
            # The headline above is unchanged; the alternatives are recorded beside it and offered to no scorer.
            alternatives, search, alternative_warnings = self._alternative_assemblies(
                bgc, all_catalytic_domains, raichu_res, antismash_dir
            )
            warnings.extend(alternative_warnings)
            if (raichu_details.get("source_mode") or "none") != "none":
                all_catalytic_domains = self._finalize_drawing(all_catalytic_domains, raichu_details)
            else:
                all_catalytic_domains = self._not_drawn(all_catalytic_domains, "RAIChU assembled no structure for this record")
        else:
            all_catalytic_domains = self._not_drawn(
                all_catalytic_domains, f"RAIChU did not run for this record ({raichu_not_run_reason(skip_raichu, engine)})"
            )
        warnings.extend(self._selection_warnings(bgc, all_catalytic_domains))

        # 4. The collinear predicted monomer sequence across NRPS, PKS, and Hybrids: the building blocks of the structure above
        # (a domain whose module took the first drawable call is listed by that call, T238), or the top calls without one.
        first_drawable = self._first_drawable_calls(all_catalytic_domains, raichu_details)
        monomers = self._monomer_sequence(all_catalytic_domains, first_drawable)
        for note in first_drawable:
            logger.info(
                "BGC %s: A domain %s: the top call %s (%s) is a substrate RAIChU cannot draw; the headline assembly uses the "
                "first call it can, %s (%s, rank %d)",
                bgc.consolidated_id,
                note["domain_id"],
                note["top_call"]["substrate"],
                note["top_call"]["tool"],
                note["used_call"]["substrate"],
                note["used_call"]["tool"],
                note["used_call"]["rank"],
            )

        structure_scope = structure_scope_for(predicted_smiles)  # T454: a core scaffold while no tailoring is modelled
        prediction = TierAStructurePrediction(
            bgc_id=bgc.consolidated_id,
            consensus_class=bgc.consensus_class,
            tractability_tier=tractability_tier_for(result.structure_route),
            status=TractabilityGate.STATUS_ELIGIBLE,
            a_domains=all_catalytic_domains,
            predicted_monomer_sequence=monomers,
            predicted_structure_smiles=predicted_smiles,
            predicted_structure_cyclic_smiles=cyclic_smiles_list,
            structure_completeness=self.assess_structure_completeness(
                predicted_smiles, raichu_details
            ),
            raichu_pathway_svg=pathway_svg_path,
            raichu_product_svg=product_svg_path,
            raichu_details=raichu_details,
            method=structure_method,
            structure_source=structure_source_for(predicted_smiles),
            structure_scope=structure_scope,
            structure_scope_method=SCOPE_METHOD if structure_scope else None,
            hint_smiles=evidence.hints,
            analog_hit=analog_hits(bgc.mibig_top_hit, bgc.funbgcs_similar_bgc),
            structure_alternatives=alternatives,
            alternatives_search=search,
            metadata={
                "tools_executed": [t.name for t in self._tools]
                + ([MASPR_TOOL] if engine == "maspr" else [])
                + self._paras_tools()
                + ([self._raichu.name] if raichu_used else []),
                "engine": engine,
                "total_domains_detected": len(all_catalytic_domains),
                "total_monomers_predicted": len(monomers),
                "raichu_smiles": predicted_smiles,
                "bgc_map_match_score": None,
                "bgc_map_method": METHOD_NOT_COMPUTED,
                # The A domains whose headline substrate is the first call RAIChU can draw and not the top call (T238,
                # decision D19), each with the call it set aside and why; absent when the headline took every top call.
                **({"first_drawable_calls": first_drawable} if first_drawable else {}),
                # Why RAIChU did not run for a locus the route sent to it (T430); a RAIChU that ran and failed says so in
                # `raichu_details.error`, as before.
                **({} if raichu_used else {"raichu_error": raichu_not_run_reason(skip_raichu, engine)}),
            },
            **self._route_fields(result, evidence),
        )
        said = [*inherited, *warnings]
        self._attach_warnings(
            prediction,
            [*self._not_already_said(evidence.own, said), *warnings],
            inherited=[*inherited, *self._not_already_said(evidence.inherited, said)],
        )
        return prediction

    @staticmethod
    def _first_drawable_calls(domains: Sequence[ADomainFeature], raichu_details: dict[str, Any]) -> list[dict[str, Any]]:
        """The A domains whose module RAIChU drew with the first drawable call and not the top call (T238, decision D19).

        Read from RAIChU's own record of the headline assembly (``raichu_details.modules``, written by
        :meth:`RaichuRunner.resolve_substrate`), in the order of ``domains``; one entry per domain: ``domain_id``,
        ``locus_tag``, ``top_call`` (the call set aside), ``used_call`` (the call drawn, with its ``rank``), ``method``
        (``funsuite-heuristic:first-drawable-call``) and ``reason``. ``[]`` when there is none.
        """
        modules = {
            module["domain_id"]: module
            for module in raichu_details.get("modules", [])
            if isinstance(module, dict)
            and module.get("substrate_source") == SUBSTRATE_SOURCE_FIRST_DRAWABLE
            and module.get("domain_id")
        }
        return [
            {
                "domain_id": dom.domain_id,
                "locus_tag": dom.locus_tag,
                "top_call": modules[dom.domain_id]["top_call"],
                "used_call": {
                    "substrate": modules[dom.domain_id]["predicted_substrate"],
                    "tool": modules[dom.domain_id]["substrate_tool"],
                    "method": modules[dom.domain_id]["substrate_method"],
                    "rank": modules[dom.domain_id]["selection_rank"],
                },
                "method": FIRST_DRAWABLE_CALL_METHOD,
                "reason": modules[dom.domain_id]["selection_reason"],
            }
            for dom in domains
            if dom.domain_id in modules
        ]

    @staticmethod
    def _monomer_sequence(domains: Sequence[ADomainFeature], first_drawable: Sequence[dict[str, Any]]) -> list[str]:
        """``predicted_monomer_sequence``: the substrate of each catalytic domain, in assembly order, that someone called.

        A domain whose module took the first drawable call (``first_drawable``, :meth:`_first_drawable_calls`) is listed by
        that call, what RAIChU drew, so that the monomers and the SMILES say the same thing; every other domain is listed by
        its own (top) call, as before. The domain record (``a_domains``) keeps the predictors' calls untouched.
        """
        used = {note["domain_id"]: note["used_call"]["substrate"] for note in first_drawable}

        def monomer(dom: ADomainFeature) -> str | None:
            if dom.domain_type == "A" and dom.selection_basis is not None:
                # T453: the substrate RAIChU drew; a domain nothing was drawn for is listed by its called substrate, as it was by its top call
                chosen = dom.substrate_drawn or dom.substrate_called
                return chosen.substrate if chosen is not None else None
            return used.get(dom.domain_id, dom.predicted_substrate)

        monomers = [monomer(dom) for dom in domains]
        return [m for m in monomers if m and m not in {"Unknown", "Unassigned", "X"}]

    def _alternative_assemblies(
        self,
        bgc: ConsolidatedBGC,
        domains: Sequence[ADomainFeature],
        headline: dict[str, Any],
        antismash_dir: Path | str | None,
    ) -> tuple[list[StructureAlternative], AlternativesSearch | None, list[dict[str, Any]]]:
        """Assemble the alternatives of an ``A_ASSEMBLE`` locus where its predictors disagree about an A domain (T234, D17).

        ``headline`` is :meth:`RaichuRunner.predict_structure`'s result for the structure the record keeps; it is never changed.
        For every A domain whose ``predictor_calls`` hold two different substrates (:func:`~funsuite_bgc_np.assembly_alternatives.domain_options`)
        the options are the substrates RAIChU is told (the headline's own first). The combinations are their product; up to
        ``assembly_cap`` (``TOOL_DEFAULTS["structure_routing"]``, 8) every one is assembled with the **same**
        :meth:`RaichuRunner.predict_structure`, one call per alternative, no SVG drawn, so a BGC costs at most ``assembly_cap``
        RAIChU assemblies; above it none is, the record says so (``combinatorial_cap_exceeded``) and the headline stands alone.
        Returns the alternatives (ranked from 2), the search record and the ``chemical_structure_warnings`` entries of the alternatives RAIChU
        could not assemble. ``None`` for the search when there is no headline assembly to vary (RAIChU assembled nothing).
        """
        details = headline.get("details") or {}
        if details.get("source_mode") == "none":
            return [], None, []
        by_domain = {
            module["domain_id"]: module
            for module in details.get("modules", [])
            if isinstance(module, dict) and module.get("domain_id")
        }
        cap = RoutingParameters.from_defaults().assembly_cap

        inputs: list[DomainCalls] = []
        starter_id = next((d.domain_id for d in order_domain_features(list(domains)) if d.domain_type == "A"), None)
        for dom in order_domain_features(list(domains)):
            if dom.domain_type != "A":  # A_ASSEMBLE is an NRPS line; an AT domain has one antiSMASH call
                continue
            module = by_domain.get(dom.domain_id)
            if by_domain and module is None:
                continue  # not a module of the headline assembly: varying its substrate would change nothing
            used = (str(module.get("predicted_substrate") or ""), str(module["raichu_substrate"])) if module else None
            starter = dom.domain_id == starter_id
            inputs.append(
                DomainCalls(
                    dom.domain_id,
                    dom.locus_tag,
                    dom.predictor_calls,
                    dom.alternative_substrates,
                    used,
                    # an acid is a substrate of the first module only (T453): elsewhere RAIChU draws it as the wildcard
                    lambda text, starter=starter: RaichuRunner.map_substrate_at(text, starter),
                )
            )
        by_id = {dom.domain_id: dom for dom in domains}
        disagreeing: list[tuple[ADomainFeature, DisagreeingDomain]] = [
            (by_id[entry.domain_id], entry)
            for entry in choose_options(inputs, cap, RaichuRunner.map_substrate, RAICHU_NRPS_UNKNOWN)
        ]

        plan = plan_search([entry for _dom, entry in disagreeing], cap)
        if not disagreeing:
            return [], search_record(plan, 0, 0), []
        logger.info(
            "BGC %s: the predictors disagree on %d A domain(s) (%s): %d substrate combination(s), assembly cap %d%s%s",
            bgc.consolidated_id,
            len(disagreeing),
            ", ".join(entry.domain_id for _dom, entry in disagreeing),
            plan.combinations,
            cap,
            f": above it, only the top assembly is kept ({plan.combinations - 1} not tried)" if plan.exceeded else "",
            "".join(
                f"; recorded top-k not added (it would exceed the cap) for {entry.domain_id}: {', '.join(entry.top_k_skipped)}"
                for _dom, entry in disagreeing
                if entry.top_k_skipped
            ),
        )

        alternatives: list[StructureAlternative] = []
        warnings: list[dict[str, Any]] = []
        seen = {headline.get("smiles")} - {None}
        duplicates = 0
        for picks in plan.selected:
            result = self._raichu.predict_structure(
                bgc=bgc,
                domains=self._with_choices(domains, disagreeing, picks),
                antismash_dir=antismash_dir,
                output_svg_dir=None,
                forced_domains=[dom.domain_id for (dom, _entry), pick in zip(disagreeing, picks, strict=True) if pick],
                gene_loci=self._scope_loci(bgc),
            )
            alt_details = result.get("details") or {}
            choices = [
                AlternativeChoice(
                    domain_id=entry.domain_id,
                    locus_tag=entry.locus_tag,
                    option=pick,
                    substrate=entry.options[pick].substrate,
                    raichu_substrate=entry.options[pick].raichu_substrate,
                    predictors=entry.options[pick].predictors,
                )
                for (_dom, entry), pick in zip(disagreeing, picks, strict=True)
            ]
            smiles = result.get("smiles")
            if smiles:
                error = self._unrealised_choices(result, choices)
            else:
                error = alt_details.get("error") or "RAIChU produced no SMILES for this combination"
            if error:
                smiles = None  # never a structure under a combination it is not
            elif smiles in seen:
                duplicates += 1  # RAIChU drew the same molecule as the headline or an earlier alternative
                continue
            if smiles:
                seen.add(smiles)
            rank = len(alternatives) + 2
            alternatives.append(
                StructureAlternative(
                    rank=rank,
                    choices=choices,
                    smiles=smiles,
                    cyclic_smiles=list(result.get("cyclic_smiles") or []) if smiles else [],
                    structure_completeness=self.assess_structure_completeness(smiles, alt_details),
                    structure_scope=structure_scope_for(smiles),
                    method=upstream_method("raichu", self._raichu.version) if smiles else None,
                    error=error,
                    withheld=dict.fromkeys(ALTERNATIVE_WITHHELD_CONSUMERS, ALTERNATIVE_WITHHELD_REASON),
                )
            )
            if error:
                warnings.append(
                    chemical_structure_warning(
                        "raichu-alternative",
                        f"alternative assembly {rank} of {bgc.consolidated_id} ("
                        + ", ".join(f"{c.domain_id} = {c.substrate}" for c in choices)
                        + f") has no structure: {error}",
                        bgc_id=bgc.consolidated_id,
                    )
                )
        return alternatives, search_record(plan, len(plan.selected), duplicates), warnings

    @staticmethod
    def _with_choices(
        domains: Sequence[ADomainFeature],
        disagreeing: Sequence[tuple[ADomainFeature, DisagreeingDomain]],
        picks: Sequence[int],
    ) -> list[ADomainFeature]:
        """``domains`` with each disagreeing domain carrying the call of its chosen option (``0``: the domain as it is).

        The copy names the first predictor behind the option (else the domain's own tool) as the producer of the call, so that
        ``raichu_details.modules`` of the assembly says who called what, as it does for the headline.
        """
        chosen = {
            dom.domain_id: (dom, entry.options[pick]) for (dom, entry), pick in zip(disagreeing, picks, strict=True) if pick
        }
        out: list[ADomainFeature] = []
        for dom in domains:
            if dom.domain_id not in chosen:
                out.append(dom)
                continue
            _original, option = chosen[dom.domain_id]
            first = option.predictors[0] if option.predictors else None
            out.append(
                dom.model_copy(
                    update={
                        "predicted_substrate": option.substrate,
                        "confidence": first.confidence if first else None,
                        "tool": first.tool if first else dom.tool,
                        "method": first.method if first else dom.method,
                    }
                )
            )
        return out

    @staticmethod
    def _unrealised_choices(result: dict[str, Any], choices: Sequence[AlternativeChoice]) -> str | None:
        """Why ``result`` is not the combination ``choices`` asked for, or ``None`` when it is (or RAIChU recorded no modules).

        RAIChU's record of the assembly (``details.modules``) names, per module, the ``domain_id`` and the substrate it drew. A
        changed domain that no module carries, or that RAIChU drew with another substrate, means the SMILES is not the
        combination it is filed under; it is then recorded as an error and not kept (never a structure under a false label).
        """
        modules = {
            module.get("domain_id"): module
            for module in (result.get("details") or {}).get("modules", [])
            if isinstance(module, dict)
        }
        if not modules:
            return None
        for choice in choices:
            if not choice.option:
                continue
            module = modules.get(choice.domain_id)
            if module is None:
                return f"RAIChU's assembly has no module for {choice.domain_id}, so the choice {choice.substrate} was not applied"
            if module.get("raichu_substrate") != choice.raichu_substrate:
                return (
                    f"RAIChU drew {choice.domain_id} with {module.get('raichu_substrate')!r}, "
                    f"not {choice.raichu_substrate!r}"
                )
        return None

    def _append_warnings(self, prediction: TierAStructurePrediction, entries: Sequence[dict[str, Any]]) -> None:
        """Add ``entries`` to the warnings the record already holds (``_attach_warnings`` replaces them) and to the report's."""
        prediction.metadata["chemical_structure_warnings"] = [*prediction.metadata.get("chemical_structure_warnings", []), *entries]
        self.chemical_structure_warnings.extend(entries)

    # -- Drawings of antiSMASH's core structure (T245) ---------------------------------------

    def _draw_hints(self, predictions: Sequence[TierAStructurePrediction], report_path: Path) -> tuple[int, int]:
        """Draw antiSMASH's core structure of every hint with PIKAChU, beside the report (T245); ``(drawn, failed)`` entries.

        Each distinct SMILES is drawn once for the run (:func:`~funsuite_bgc_np.structure_drawing.draw_smiles_svg`, which wraps
        PIKAChU's ``svg_from_smiles``: upstream's drawing, never FunSuite's) and written once for the run, as
        ``<report dir>/hints/<bgc>_hint_<n>.svg`` (``<n>``: the place of the SMILES among the BGC's distinct hint SMILES, from
        1; the entries of one region that carry one structure share the file, and so do the BGCs: one file per distinct SMILES, T620). ``HintSmiles.svg`` records that file relative
        to the sample's results tree (the parent of the report's directory, T138) and ``svg_method`` who drew it. A SMILES
        PIKAChU cannot draw keeps ``svg`` ``None`` with a ``routing-evidence`` entry in the record's and the report's
        ``chemical_structure_warnings``; a PIKAChU that cannot be imported is one entry for the sample, copied to each record that has a
        hint. This runs after the routes and the engines: a drawing decides nothing, and the hint is still never scored.
        """
        hints_dir = report_path.parent / HINT_SVG_DIR_NAME
        tree_root = report_path.parent.parent
        svgs: dict[str, str] = {}  # SMILES -> the SVG text PIKAChU wrote: each distinct SMILES is drawn once for the run
        first_file: dict[str, Path] = {}  # SMILES -> the one file its drawing is in
        failures: dict[str, str] = {}  # SMILES -> why PIKAChU could not draw it
        unavailable: dict[str, Any] | None = None  # the sample's entry when PIKAChU cannot be imported
        method: str | None = None
        drawn = failed = 0

        def draw(smiles: str, target: Path) -> str | None:
            """``None`` once ``target`` holds PIKAChU's drawing of ``smiles``, else why it does not."""
            if smiles in failures:
                return f"PIKAChU could not draw it: {failures[smiles]}"
            if smiles in svgs:  # drawn for another BGC already: that file is the one copy (T620, T612 b), the record points at it
                return None
            hints_dir.mkdir(parents=True, exist_ok=True)  # our own output directory: an OSError is loud
            try:
                svgs[smiles] = draw_smiles_svg(smiles, target)
                first_file[smiles] = target
            except StructureDrawingError as exc:
                failures[smiles] = str(exc)
                return f"PIKAChU could not draw it: {exc}"
            return None

        for prediction in predictions:
            files: dict[str, str | None] = {}  # this BGC's distinct hint SMILES -> its recorded drawing (None: not drawn)
            entries: list[dict[str, Any]] = []
            for hint in prediction.hint_smiles:
                if hint.smiles not in files:
                    files[hint.smiles] = None
                    target = hints_dir / f"{prediction.bgc_id}_hint_{len(files)}.svg"
                    reason: str | None = None
                    if unavailable is None:
                        try:
                            reason = draw(hint.smiles, target)
                        except StructureDrawingUnavailable as exc:
                            unavailable = chemical_structure_warning(
                                "routing-evidence",
                                f"no hint_smiles could be drawn: {exc}; their svg is null and the Chemical Structure tab shows them as text",
                            )
                            self.chemical_structure_warnings.append(unavailable)
                    if unavailable is None:
                        if reason is None:
                            files[hint.smiles] = first_file[hint.smiles].relative_to(tree_root).as_posix()
                            method = method or drawing_method()
                        else:
                            entries.append(
                                chemical_structure_warning(
                                    "routing-evidence",
                                    f"the hint_smiles {hint.smiles} of {hint.region} was not drawn ({reason}); its svg is "
                                    "null and the Chemical Structure tab shows it as text",
                                    bgc_id=prediction.bgc_id,
                                )
                            )
                hint.svg = files[hint.smiles]
                hint.svg_method = method if hint.svg else None
                if hint.svg:
                    drawn += 1
                else:
                    failed += 1
            if entries:
                self._append_warnings(prediction, entries)
            if unavailable is not None and prediction.hint_smiles:  # listed once for the sample, copied to the record
                prediction.metadata["chemical_structure_warnings"] = [
                    *prediction.metadata.get("chemical_structure_warnings", []),
                    {**unavailable, "bgc_id": prediction.bgc_id},
                ]
        return drawn, failed

    # -- Routing evidence (T227) -------------------------------------------------------------

    def _routing_evidence(
        self,
        bgc: ConsolidatedBGC,
        antismash_dir: Path | str | None,
        routing_sources: RoutingEvidenceSources | None,
        antismash_data: dict[str, list[dict[str, Any]]] | None = None,
    ) -> _Evidence:
        """``(cores, hints, own, inherited)``: the BGC's routing evidence, its ``hint_smiles`` and the ``routing-evidence`` problems it met.

        ``own`` concern this BGC alone (its region GenBank); ``inherited`` are copies, carrying this BGC's id, of the
        problems of a file the whole sample depends on (the FunBGCeX analysis table, the antiSMASH JSON), each of
        which is listed once in the report's ``chemical_structure_warnings``. A file that is not there is no problem (the
        evidence is empty); one that is there and cannot be read is (see :mod:`funsuite_bgc_np.routing_evidence`).
        A problem is listed once: a file the antiSMASH harvest has already reported (``antismash_data.problems``)
        is not reported again here.
        """
        from .routing_evidence import RoutingEvidenceSources, harvest_core_evidence

        sources = routing_sources or RoutingEvidenceSources(antismash_dir=antismash_dir)
        harvest = harvest_core_evidence(bgc, sources, loci=self._scope_loci(bgc))
        reported = {p.get("file") for p in getattr(antismash_data, "problems", []) if p.get("file")}
        own = [
            chemical_structure_warning("routing-evidence", problem.message, bgc_id=bgc.consolidated_id, file=problem.file)
            for problem in harvest.problems
            if problem.file not in reported
        ]
        inherited: list[dict[str, Any]] = []
        for problem in harvest.shared:
            if problem.file in reported:
                continue
            key = (problem.file, problem.message)
            if key not in self._routing_shared:
                self._routing_shared.add(key)
                self.chemical_structure_warnings.append(chemical_structure_warning("routing-evidence", problem.message, file=problem.file))
            inherited.append(
                chemical_structure_warning("routing-evidence", problem.message, bgc_id=bgc.consolidated_id, file=problem.file, log=False)
            )
        return _Evidence(harvest.cores, harvest.hints, own, inherited, harvest.funbgcex_ripp_calls)

    @staticmethod
    def _not_already_said(entries: Sequence[dict[str, Any]], said: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        """``entries`` about a file that no entry of ``said`` is about: a problem is recorded once per record (T115)."""
        files = {w.get("file") for w in said if w.get("file")}
        return [w for w in entries if not (w.get("file") and w["file"] in files)]

    # -- Recorded failures (T115) ------------------------------------------------------------

    def _antismash_problems_for(
        self,
        bgc: ConsolidatedBGC,
        antismash_data: dict[str, list[dict[str, Any]]] | None,
        antismash_dir: Path | str | None,
    ) -> list[dict[str, Any]]:
        """The unreadable antiSMASH files (``antismash_data.problems``) this BGC's domains depend on.

        The JSON holds every record's NRPS/PKS calls and a whole-genome or whole-record GenBank
        holds every region's coordinates and proteins, so theirs concern every BGC; a region
        GenBank (``<record>.regionNNN.gbk``) concerns only the BGC it was chosen for
        (:func:`locate_antismash_region`). Copies carrying ``bgc_id``, so the report lists each
        problem once (with ``bgc_id`` ``None``) and each BGC shows the ones it is affected by.
        """
        problems = getattr(antismash_data, "problems", None)
        if not problems:
            return []
        region = locate_antismash_region(bgc, antismash_dir)
        region_name = region.name if region else None
        return [
            {**problem, "bgc_id": bgc.consolidated_id}
            for problem in problems
            if not (
                problem.get("file")
                and _REGION_FILE_RE.match(problem["file"])
                and problem["file"] != region_name
            )
        ]

    def _attach_warnings(
        self,
        prediction: TierAStructurePrediction,
        own: Sequence[dict[str, Any]],
        inherited: Sequence[dict[str, Any]] = (),
    ) -> None:
        """Put this BGC's problems in ``prediction.metadata["chemical_structure_warnings"]``.

        ``own`` are also appended to the sample's :attr:`chemical_structure_warnings` (the report's
        ``metadata.chemical_structure_warnings``); ``inherited`` are copies of problems listed there already.
        """
        if not own and not inherited:
            return
        prediction.metadata["chemical_structure_warnings"] = [*inherited, *own]
        self.chemical_structure_warnings.extend(own)

    # -- Partial structures (T113) -----------------------------------------------------------

    @staticmethod
    def assess_structure_completeness(
        smiles: str | None, raichu_details: dict[str, Any] | None = None
    ) -> StructureCompleteness | None:
        """FunSuite's flag for ``smiles`` (:func:`structure_completeness.assess_structure`).

        The wildcard atoms are counted on the structure PIKAChU parses (``funsuite-raichu`` carries
        PIKAChU, the toolkit that wrote the SMILES, and no RDKit), never by looking for ``*`` in
        the string. ``raichu_details["modules"]`` names the modules whose substrate stayed one of
        RAIChU's sentinels (``**Unknown**`` / ``WILDCARD``); they are recorded as
        ``unassigned_modules``. ``None`` when there is no SMILES or PIKAChU cannot parse it.
        """
        modules = [
            m["module_index"]
            for m in (raichu_details or {}).get("modules", [])
            if isinstance(m, dict)
            and m.get("raichu_substrate") in RAICHU_SENTINELS
            and isinstance(m.get("module_index"), int)
        ]
        return assess_structure(smiles, toolkit=TOOLKIT_PIKACHU, unassigned_modules=modules)

    # -- BGC-MAP (upstream EvoCatalysis code, T43) -------------------------------------------

    def _map_warning(self, bgc_id: str | None, message: str) -> None:
        """Log a BGC-MAP warning and record it for the report metadata."""
        logger.warning("BGC-MAP: %s%s", f"{bgc_id}: " if bgc_id else "", message)
        self.bgc_map_warnings.append({"stage": "bgc-map", "bgc_id": bgc_id, "message": message})

    def _queue_bgc_map(
        self,
        prediction: TierAStructurePrediction,
        bgc: ConsolidatedBGC,
        smiles: str | None,
        gbk_file: Path | str | None,
        skip: bool,
    ) -> None:
        """Queue ``smiles`` against the BGC's region GenBank for :meth:`score_pending_bgc_map`.

        Nothing is queued when BGC-MAP is skipped or there is no SMILES; a missing region file
        is recorded in ``bgc_map_warnings`` (the score stays ``None``, ``not_computed``). A
        partial structure (a wildcard atom, T113) is never queued: the score stays ``None``,
        ``not_computed``, and ``metadata.withheld.bgc_map`` holds the reason (it is a fragment, not
        a compound, so a match probability would mean nothing); it is not a BGC-MAP failure and
        adds no ``bgc_map_warnings`` entry.
        """
        if skip or not smiles:
            return
        if is_partial(prediction.structure_completeness):
            assert prediction.structure_completeness is not None
            prediction.metadata.setdefault(WITHHELD_KEY, {})[CONSUMER_BGC_MAP] = (
                prediction.structure_completeness.reason
            )
            logger.info(
                "BGC-MAP not run for %s: %s", bgc.consolidated_id, prediction.structure_completeness.reason
            )
            return
        if not (gbk_file and Path(gbk_file).is_file()):
            self._map_warning(bgc.consolidated_id, "no region GenBank file found for BGC-MAP")
            return
        self._pending_map.append((prediction, bgc.consolidated_id, smiles, Path(gbk_file)))

    def record_bgc_map_misses(self, predictions: Sequence[TierAStructurePrediction], *, skip_bgc_map: bool) -> None:
        """``metadata.bgc_map_error`` (T430): why an ``A_ASSEMBLE`` record that holds a SMILES has no BGC-MAP score.

        Written after :meth:`score_pending_bgc_map`, from what the run already recorded: ``skipped (--skip-bgc-map)`` when it was
        skipped, else the ``bgc_map_warnings`` text for this BGC and the run-wide ones (a host that is not ready, a driver that
        failed), in the order recorded and joined by ``"; "``. A structure BGC-MAP was not asked about because it is partial keeps
        ``metadata.withheld.bgc_map`` alone, and a record with no score and no warning gets no key: no reason is invented. The
        report-level ``bgc_map_warnings`` is not part of the dataset the web loads, so the record carries its own.
        """
        run_wide = [w["message"] for w in self.bgc_map_warnings if w.get("bgc_id") is None]
        for prediction in predictions:
            if (
                prediction.structure_route != A_ASSEMBLE
                or not prediction.predicted_structure_smiles
                or prediction.bgc_map_match_score is not None
            ):
                continue
            if skip_bgc_map:
                prediction.metadata["bgc_map_error"] = BGC_MAP_SKIPPED_REASON
                continue
            if CONSUMER_BGC_MAP in prediction.metadata.get(WITHHELD_KEY, {}):
                continue
            own = [w["message"] for w in self.bgc_map_warnings if w.get("bgc_id") == prediction.bgc_id]
            messages = list(dict.fromkeys([*own, *run_wide]))
            if messages:
                prediction.metadata["bgc_map_error"] = "; ".join(messages)

    def score_pending_bgc_map(self) -> int:
        """Score every queued BGC with one BGC-MAP driver run; returns how many were scored.

        The driver runs in ``funsuite-bgc-mac-map`` (``bgc_mac_map.run_bgc_mac_map_batch``): the
        MAP ensemble is loaded once per sample and the proteins of every queued region are embedded
        together by upstream's ``generate_embedding`` (T132). A score upstream produced is
        written to ``bgc_map_match_score`` and ``metadata`` (``bgc_map_method`` becomes the
        BGC-MAP label); every miss (host not ready, driver failure, upstream error or warning,
        a cluster upstream cannot score) leaves it ``None`` / ``not_computed`` and is appended to
        ``bgc_map_warnings`` and logged at WARNING level. A host that is not ready is recorded
        once, not per BGC.
        """
        pending, self._pending_map = self._pending_map, []
        if not pending or self._map_unavailable:
            return 0
        from .bgc_mac_map import (
            BgcMacMapDriverError,
            check_bgc_mac_map_assets,
            run_bgc_mac_map_batch,
        )

        health = check_bgc_mac_map_assets()
        if not health["ready"]:
            self._map_unavailable = True
            self._map_warning(None, "BGC-MAP not run: " + "; ".join(health["errors"]))
            return 0
        jobs = {str(i): (gbk, [smiles]) for i, (_, _, smiles, gbk) in enumerate(pending)}
        # The score is shown with its training-set caveat wherever it appears (the user's decision of 2026-10-28, T455).
        logger.info("BGC-MAP: %s", BGC_MAP_TRAINING_CAVEAT)
        try:
            answer = run_bgc_mac_map_batch(
                map_jobs=jobs, log=logger, time_limit=self.time_limit(), threads=self.cpus
            )
        except BgcMacMapDriverError as exc:
            self._map_warning(None, f"BGC-MAP driver failed: {exc}")
            return 0
        scored = 0
        for i, (prediction, bgc_id, _smiles, gbk) in enumerate(pending):
            entry = answer["map"][str(i)]
            if "error" in entry:
                self._map_warning(bgc_id, f"upstream BGC-MAP failed on {gbk.name}: {entry['error']}")
                continue
            res = entry["result"][0]
            if res.get("withheld"):
                # The driver's own check found a wildcard atom this step's flag did not (PIKAChU
                # could not parse the SMILES): not a BGC-MAP failure, and not scored (T113).
                prediction.metadata.setdefault(WITHHELD_KEY, {})[CONSUMER_BGC_MAP] = res["withheld"]
                continue
            for message in res.get("warnings", []):
                self._map_warning(bgc_id, message)
            if res.get("match_score") is None:
                continue
            logger.info("BGC-MAP match score for %s: %s", bgc_id, res["match_score"])
            prediction.bgc_map_match_score = res["match_score"]
            prediction.metadata["bgc_map_match_score"] = res["match_score"]
            prediction.metadata["bgc_map_method"] = res.get("method", METHOD_BGC_MAP)
            if res.get("esm_batching") == ESM_BATCHING_LENGTH_SORTED:
                # The sample's proteins were sorted by length to bound the memory of upstream's
                # generate_embedding (T112, T132): the score is upstream's up to float rounding;
                # say so in the record.
                prediction.metadata["bgc_map_esm_batching"] = ESM_BATCHING_LENGTH_SORTED
            scored += 1
        return scored

    def stachelhaus_nn_metadata(
        self, predictions: Sequence[TierAStructurePrediction], engine: str
    ) -> dict[str, Any] | None:
        """The report's ``metadata.stachelhaus_nn`` (T110): what the matcher did in this run.

        ``None`` when the run cannot have used the matcher (``engine`` ``maspr`` or ``antismash``,
        or no :class:`StachelhausNnRunner` registered). Otherwise the number of calls the matcher
        made (the domains carrying ``metadata.stachelhaus_ties``), how many of them had a tie, the
        tie rule and, when there was at least one call, the identity of the reference table it
        read (:attr:`StachelhausNearestNeighbour.reference_identity`; ``None`` without a call, as
        no result then came from the table). Counted from the domain records, so nothing carries
        over from another sample.
        """
        runner = next((t for t in self._tools if isinstance(t, StachelhausNnRunner)), None)
        if runner is None or engine in ("maspr", "antismash"):
            return None
        calls = [
            dom.metadata["stachelhaus_ties"]
            for pred in predictions
            for dom in pred.a_domains
            if "stachelhaus_ties" in dom.metadata
        ]
        return {
            "method": STACHELHAUS_NN_METHOD,
            "calls": len(calls),
            "calls_with_ties": sum(1 for tied in calls if tied),
            "tie_rule": STACHELHAUS_TIE_RULE,
            "reference_table": runner.matcher.reference_identity if calls else None,
        }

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
            "stachelhaus_ties",
        ]

        with open(tsv_p, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter="\t")
            writer.writerow(headers)

            for pred in predictions:
                for dom in pred.a_domains:
                    # '.' for a strand that is not recorded (0): never '+' for a strand nobody read (T183)
                    strand_str = {1: "+", -1: "-"}.get(dom.strand, ".")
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
                            ";".join(dom.metadata.get("stachelhaus_ties") or []) or "N/A",
                        ]
                    )

        logger.info("Delivered catalytic domain predictions TSV to %s", tsv_p)
        return tsv_p

    @staticmethod
    def export_routes_tsv(
        predictions: Sequence[TierAStructurePrediction],
        output_tsv_path: Path | str,
    ) -> Path:
        """Write ``structure_routes.tsv``: one ``locus`` row per BGC and one ``core`` row per core protein (T235).

        The rows are :func:`~funsuite_bgc_np.structure_routing.routes_table`'s; the file has the header
        ``ROUTES_TSV_COLUMNS``, tab-separated like ``stachelhaus_nn_predictions.tsv`` (same writer, ``N/A`` for no value) and
        carries nothing that varies from run to run.
        """
        tsv_p = Path(output_tsv_path).expanduser().resolve()
        tsv_p.parent.mkdir(parents=True, exist_ok=True)
        with open(tsv_p, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter="\t")
            writer.writerow(ROUTES_TSV_COLUMNS)
            writer.writerows(routes_table(predictions))
        logger.info("Delivered structure routes TSV to %s", tsv_p)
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
        funbgcex_dir: Path | str | None = None,
        **kwargs: Any,
    ) -> ChemicalStructureReport:
        """Ingest BGC Mining consolidated database and generate Chemical Structure structure predictions.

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
            funbgcex_dir: Path to the FunBGCeX output directory the per-protein routing evidence is read from
                (T227). Auto-detected as ``<sample>/funbgcex`` if omitted; none is needed to run.
            **kwargs: Extra parameters.

        Returns:
            ChemicalStructureReport detailing all predictions and summary metrics.
        """
        in_p = Path(input_path).expanduser().resolve()
        if not in_p.is_file():
            raise FileNotFoundError(f"BGC Mining consolidated database not found: {in_p}")
        self._time_limit = None
        self.time_limit()  # the budget of this sample starts now

        # Auto-detect antiSMASH directory if not explicitly provided
        if not antismash_dir:
            antismash_dir = _default_antismash_dir(in_p)

        antismash_data = AntiSmashHarvester.harvest_domains(antismash_dir)
        self.chemical_structure_warnings = list(getattr(antismash_data, "problems", []))

        # The files the routing evidence of every BGC is read from (T227), each read once for the sample.
        from .routing_evidence import RoutingEvidenceSources

        routing_sources = RoutingEvidenceSources(
            antismash_dir=antismash_dir, funbgcex_dir=funbgcex_dir or _default_funbgcex_dir(in_p)
        )
        self._routing_shared = set()

        # Resolve output SVG directory for RAIChU diagrams
        svg_target: Path | None = None
        if not skip_raichu:
            if output_svg_dir:
                svg_target = Path(output_svg_dir).expanduser().resolve()
            elif output_path:
                svg_target = Path(output_path).expanduser().resolve().parent / "raichu"
            else:
                svg_target = write_path(sample_dir_of_report(in_p), CHEMICAL_STRUCTURE_DIR) / "raichu"

        logger.info("Ingesting BGC Mining database: %s", in_p)
        with open(in_p, "r", encoding="utf-8") as f:
            raw_data = json.load(f)

        report = ConsolidatedSampleReport.model_validate(raw_data)
        predictions: list[TierAStructurePrediction] = []
        self.bgc_map_warnings = []
        self._map_unavailable = False
        self._pending_map = []

        eligible_count = 0
        bypassed_count = 0

        # The evidence of every BGC is harvested up front: the route needs it before anything runs, and MASPR (opt-in, a model
        # load) is asked about the proteins the routes allow in one go.
        evidences = {
            bgc.consolidated_id: self._routing_evidence(bgc, antismash_dir, routing_sources, antismash_data)
            for bgc in report.bgcs
        }
        if self._paras is not None:
            self._paras.reset()
        try:
            # The A domains each BGC's route lets a predictor read (the pre-pass of MASPR and PARAS, both opt-in): the NRPS line
            # that passed G1, G3, G4 and G6, the NRPS-like cores and the NRPS module of a fused PKS-NRPS (design 5.2).
            prepass = (
                {
                    bgc.consolidated_id: self._maspr_domains(
                        bgc, evidences[bgc.consolidated_id], maspr_file, engine, antismash_data, **kwargs
                    )
                    for bgc in report.bgcs
                }
                if engine == "maspr" or self._paras is not None
                else {}
            )
            if prepass:
                # T765, T774: the genes the antiSMASH harvest holds no protein of are read once from the GenBank BGC Mining wrote beside its
                # report, for MASPR and for PARAS alike (one read of the file, whichever asks)
                self._gene_proteins = GenbankProteins(in_p.with_suffix(".gbk"))
                places: dict[str, tuple[str, int, int]] = {}
                for bgc in report.bgcs:
                    loci = {dom.locus_tag for dom in prepass[bgc.consolidated_id]}
                    for locus_tag, place in gene_places(bgc, loci - set(locus_proteins(loci, antismash_data))).items():
                        places.setdefault(locus_tag, place)
                self._gene_proteins.load(places)
            if engine == "maspr":
                # One go for the whole sample (one driver process, loading the model once): predict_bgc then finds
                # every answer it needs already fetched. Only the A domains of the proteins the route allows are asked
                # (design 5.2): the NRPS line that passed G1, G3, G4 and G6, and the NRPS-like cores.
                maspr = self.maspr_runner()
                maspr.time_limit = self.time_limit()
                maspr.prepare(
                    [(bgc, domains) for bgc in report.bgcs if (domains := prepass[bgc.consolidated_id])],
                    antismash_data=antismash_data,
                    genbank=self._gene_proteins,
                )
            if self._paras is not None:
                # PARAS (T243): every protein of those domains in one driver process (the model loaded once), whole proteins,
                # the ones MASPR is sent. predict_bgc joins the answers to the domains and adds the calls.
                self._paras.time_limit = self.time_limit()
                proteins: dict[str, str] = {}
                for bgc in report.bgcs:
                    loci = {dom.locus_tag for dom in prepass[bgc.consolidated_id]}
                    for locus_tag, protein in self._paras_proteins(bgc, loci, antismash_data).items():
                        proteins.setdefault(locus_tag, protein)
                self._paras.prepare(proteins)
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
                    defer_bgc_map=True,
                    routing_sources=routing_sources,
                    routing_evidence=evidences[bgc.consolidated_id],
                    skip_ripp=skip_ripp,
                    **kwargs,
                )
                predictions.append(pred)
                if pred.tractability_tier == "Tier A":
                    eligible_count += 1
                else:
                    bypassed_count += 1
        finally:
            # What MASPR answered (engine "maspr") never outlives the sample it served.
            self.close()

        # BGC-MAP: one driver run in funsuite-bgc-mac-map scores every queued SMILES (T85).
        self.score_pending_bgc_map()
        self.record_bgc_map_misses(predictions, skip_bgc_map=skip_bgc_map)

        # antiSMASH's core structure of every hint, drawn by PIKAChU beside the report, once per distinct SMILES (T245). Only a
        # run that writes a report draws: the drawings are recorded relative to its results tree. Nothing reads them to decide.
        hint_svgs_drawn, hint_svgs_failed = (
            self._draw_hints(predictions, Path(output_path).expanduser().resolve()) if output_path else (0, 0)
        )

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

        # structure_routes.tsv (T235): beside chemical_structure.json, whatever --output-tsv says about the other table. It is
        # written here, with the other Chemical Structure outputs, so the CLI, Snakemake and the web job all produce it the same way.
        routes_target: Path | None = None
        if output_path:
            routes_target = Path(output_path).expanduser().resolve().parent / ROUTES_TSV_NAME
            self.export_routes_tsv(predictions, routes_target)

        raichu_smiles_count = sum(
            1 for p in predictions if p.predicted_structure_smiles
        )
        # BGC-MAP scores a RAIChU SMILES, so it can only have run for an engine that carries
        # RAIChU; `required_tools_for_step("chemical_structure", engine=...)` gates it on exactly this condition.
        bgc_map_possible = (
            not skip_bgc_map and not skip_raichu and engine in ("ensemble", "raichu")
        )

        routing_parameters = RoutingParameters.from_defaults()
        chemical_structure_report = ChemicalStructureReport(
            sample_id=report.sample_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            total_bgcs=len(report.bgcs),
            tier_a_eligible_count=eligible_count,
            tier_a_bypassed_count=bypassed_count,
            predictions=predictions,
            specificity_tsv_path=str(tsv_target) if tsv_target else None,
            # The structure routing, recorded beside the old gate (T228): BGCs per route, and which table and
            # parameters routed them. A BGC whose route could not be computed (a `routing` warning) is in no count.
            route_counts={route: sum(1 for p in predictions if p.structure_route == route) for route in ROUTES},
            routing=RoutingProvenance(
                mapping_sha256=MAPPING_SHA256,
                iterative_list_sha256=ITERATIVE_LIST_SHA256,
                mapping_source=MAPPING_SOURCE,
                min_at_modules=routing_parameters.min_at_modules,
                assembly_cap=routing_parameters.assembly_cap,
                method=ROUTE_METHOD,
            ),
            metadata={
                "source_file": str(in_p),
                "engine": engine,
                # The genes each BGC was read from (T443 part b): what was asked and how many BGCs read the core, the envelope
                # (asked for, or no core recorded) and an empty core; each record's `metadata.gene_scope` says which and why.
                "gene_scope": self._scope_summary(predictions),
                "antismash_dir": str(antismash_dir) if antismash_dir else None,
                "tools": [f"{t.name} ({t.version})" for t in self._tools]
                + (
                    [f"{MASPR_TOOL} ({self.maspr_runner().version})"]
                    if engine == "maspr"
                    else []
                )
                + ([f"{self._paras.tool} ({self._paras.version})"] if self._paras is not None else [])
                + (
                    [f"{self._raichu.name} ({self._raichu.version})"]
                    if not skip_raichu and engine in ("ensemble", "raichu")
                    else []
                ),
                "stachelhaus_nn": self.stachelhaus_nn_metadata(predictions, engine),
                # The rule that chose each A domain's called and drawn substrate, and what it did (T453, decision 56).
                "substrate_selection": self.substrate_selection_metadata(predictions),
                "maspr": (
                    {
                        "k": self.maspr_runner().k,
                        "flank": self.maspr_runner().flank,
                        "commit": self.maspr_runner().version,
                        "warnings": list(self.maspr_runner().warnings),
                        # T774: only a run that joined a domain by the single-A-domain rule says so (a report without one is what it was)
                        **(
                            {"domains_joined_single_a_domain": len(self.maspr_runner().joined_single_a_domain)}
                            if self.maspr_runner().joined_single_a_domain
                            else {}
                        ),
                    }
                    if engine == "maspr"
                    else None
                ),
                # PARAS / PARASECT (opt-in, T243): which model, file and versions answered and what came of it; the key is
                # absent from a run that did not ask for it, so such a report is what it was before T243.
                **({"paras": self._paras.report_metadata(predictions)} if self._paras is not None else {}),
                "specificity_tsv": str(tsv_target) if tsv_target else None,
                "routes_tsv": str(routes_target) if routes_target else None,
                "raichu_structures_predicted": raichu_smiles_count,
                # BGCs RAIChU has no structure for because its assembly raised (T115); a BGC with
                # nothing to assemble has `raichu_details.error` too but is no failure and is not counted.
                "raichu_structures_failed": sum(
                    1 for p in predictions if p.raichu_details.get("source_mode") != "none" and p.raichu_details.get("error")
                ),
                # Every antiSMASH, RAIChU and RiPP problem of the run, each once, with the file and the
                # reason (T115); `stage` counts say what failed. The affected BGC's own record lists the
                # ones that concern it in its `metadata.chemical_structure_warnings`.
                "chemical_structure_warnings": list(self.chemical_structure_warnings),
                "chemical_structure_warnings_by_stage": dict(Counter(w["stage"] for w in self.chemical_structure_warnings)),
                # SMILES with a wildcard atom (an unassigned module): kept and flagged, never
                # scored; each record's metadata.withheld says what was not run on it (T113).
                "raichu_structures_partial": sum(
                    1 for p in predictions if is_partial(p.structure_completeness)
                ),
                # Where an A_ASSEMBLE locus's predictors disagree about a substrate (T234, decision D17): the extra RAIChU
                # assemblies made for the alternatives (at most `assembly_cap` - 1 per BGC), and the BGCs whose combinations
                # exceeded the cap, which keep the headline assembly alone.
                "raichu_alternatives_attempted": sum(
                    p.alternatives_search.attempted for p in predictions if p.alternatives_search
                ),
                "raichu_alternatives_cap_exceeded": sum(
                    1 for p in predictions if p.alternatives_search and p.alternatives_search.combinatorial_cap_exceeded
                ),
                # A domains whose headline substrate is the first call RAIChU can draw and not the top call (T238, D19).
                "raichu_first_drawable_calls": sum(len(p.metadata.get("first_drawable_calls", [])) for p in predictions),
                "raichu_svg_dir": str(svg_target) if svg_target else None,
                # antiSMASH's core structure hints drawn by PIKAChU (T245; hint_smiles[].svg), and the ones it could not draw (a
                # routing-evidence warning each), counted in hint entries.
                "hint_svgs_drawn": hint_svgs_drawn,
                "hint_svgs_failed": hint_svgs_failed,
                # `--engine maspr` and `--engine antismash` synthesise no SMILES, so BGC-MAP has
                # nothing to score and is not pre-flighted either: the report says so rather than
                # naming a tool that never ran.
                "bgc_map_method": METHOD_BGC_MAP if bgc_map_possible else METHOD_NOT_COMPUTED,
                "bgc_map_scored": sum(
                    1 for p in predictions if p.bgc_map_match_score is not None
                ),
                "bgc_map_skipped": skip_bgc_map or not bgc_map_possible,
                "bgc_map_withheld": sum(
                    1 for p in predictions if CONSUMER_BGC_MAP in p.metadata.get(WITHHELD_KEY, {})
                ),
                "bgc_map_warnings": list(self.bgc_map_warnings),
            },
        )
        # The step's status level (T452): complete, degraded or failed, from what this run recorded above.
        chemical_structure_report.step_status = structure_status(chemical_structure_report)
        provenance.stamp_step(chemical_structure_report.metadata, CHEMICAL_STRUCTURE)  # T651: the code that wrote this report; T745: and what its pre-flight verified
        (logger.info if chemical_structure_report.step_status.level == "complete" else logger.warning)(
            "Chemical Structure %s: %s", chemical_structure_report.step_status.level, chemical_structure_report.step_status.summary
        )

        if output_path:
            out_p = Path(output_path).expanduser().resolve()
            out_p.parent.mkdir(parents=True, exist_ok=True)
            with open(out_p, "w", encoding="utf-8") as f:
                f.write(chemical_structure_report.model_dump_json(indent=2))
            logger.info("Saved %s report to %s", step_title(CHEMICAL_STRUCTURE), out_p)

            # A layout-2 tree keeps one copy of each file (T623): this augmented copy of BGC Mining's report is written in a layout-1 tree only (a layout-2 reader
            # takes the step's own report first, and Chemical Classification and Bioactivity & Properties never need the copy when that one exists).
            if ResultsLayout(out_p.parent.parent).version != 2:
                updated_db_path = (
                    out_p.parent / "fungi_bgc_consolidated_with_structures.json"
                )
                with open(updated_db_path, "w", encoding="utf-8") as f:
                    f.write(report.model_dump_json(indent=2))
                logger.info("Saved augmented consolidated database to %s", updated_db_path)

        return chemical_structure_report
