"""Command-line interface for FunSuite-BGC-NP."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

# Force headless non-GUI matplotlib backend (Agg) to prevent macOS thread crash
os.environ["MPLBACKEND"] = "Agg"
try:
    import matplotlib
    matplotlib.use("Agg")
except ImportError:
    pass

from .results_layout import FOLDERS
from .results_layout import locate as locate_in_tree
from .results_layout import refresh_manifest, sample_root_of, write_path
from .admet_ai import AdmetAiError, run_admet_ai_payload
from .chamois import ChamoisError, run_chamois_payload
from .base import declared_directories, extract_sample_name, registry, sample_root_dir, tool_output_path
from .bgc_mac_map import (
    BGC_MAC_CORRECTNESS_NOTE,
    BGC_MAP_TRAINING_CAVEAT,
    bootstrap_bgc_mac_map,
    run_bgc_mac_map_batch,
)
from .bgc_annotate import load_scope, resolve_annotators, run_bgc_annotate, with_opt_in
from .bgc_annotate.reconcile import RECONCILE_ANNOTATOR, reconciliation_line
from .bgc_annotate.runner import every_gene_limit_problem
from .bgc_annotate.annotator import (
    ANNOTATORS,
    default_annotator_names,
    tools_left_out_for_host,
    tools_left_out_for_input,
    unrequested_licensed_tools,
)
from .bgc_annotate.cazy import run_cazy
from .bgc_annotate.cupp_groups import run_cupp_groups
from .bgc_annotate.hitec import EcPredictorHitec, run_hitec
from .bgc_annotate.contp import Contp, run_contp
from .bgc_annotate.interproscan_ingest import InterProScanIngest
from .bgc_annotate.eggnog import run_eggnog
from .bgc_annotate.kofamscan import run_kofamscan
from .bgc_annotate.merops import run_merops
from .bgc_annotate.phibase import run_phibase
from .bgc_annotate.structure_search import DEFAULT_SCOPE as STRUCTURE_SEARCH_DEFAULT_SCOPE
from .bgc_annotate.structure_search import SCOPES as STRUCTURE_SEARCH_SCOPES
from .bgc_annotate.structure_search import StructureSearch
from .bgc_annotate.structure_search import scope_problem as structure_search_scope_problem
from .baktfold import (
    BAKTFOLD_VERSION,
    BaktfoldError,
    DATABASE_VERSION as BAKTFOLD_DATABASE_VERSION,
    PROSTT5_COMMIT,
    SAMPLE_DIR as BAKTFOLD_SAMPLE_DIR,
    bootstrap_baktfold,
    run_baktfold_command,
)
from .bgc_annotate.effector_predict import run_effectorp_command
from .bgc_annotate.funvfpred import run_funvfpred_command
from .bgc_annotate.host_localization import run_localizer_command
from .bgc_annotate.tcdb import run_tcdb
from .bgc_annotate.refhits import ReferenceHomology, read_query_fasta, run_refhits
from .bgc_annotate.reference_holdout import DEFAULT_SEARCH_DEPTH, HOLDOUT_MODES, NEIGHBOUR_MIN_IDENTITY, HoldoutError, HoldoutFilter, HoldoutRequest, depth_words
from .bigscape import run_bigscape, stage_sample_inputs
from .cassis import (
    CASSIS_DEFAULT_FIMO_PVALUE,
    CASSIS_DEFAULT_FREQUENCY,
    CASSIS_DEFAULT_GAP_LENGTH,
    CASSIS_DEFAULT_MEME_EVALUE,
    SMIPS_APPLICATIONS,
    bootstrap_cassis,
    prepare_cassis,
    prepare_smips,
    run_cassis,
    run_smips,
)
from .classyfire import (
    DEFAULT_ENDPOINT as CLASSYFIRE_DEFAULT_ENDPOINT,
)
from .classyfire import (
    DEFAULT_MIRROR as CLASSYFIRE_DEFAULT_MIRROR,
)
from .classyfire import (
    ClassyFireClient,
    ClassyFireConfig,
    check_classyfire_health,
    run_classyfire,
)
from .consolidation import consolidate_sample
from .consolidation.core_extent import DEFAULT_GENE_SCOPE
from .consolidation.etl import BIGSCAPE_STEP_0_REFUSAL, EVERY_GENE_STEP_0_REFUSAL
from .consolidation.models import GENE_SCOPES, GenePredictionMember
from .interproscan import INTERPROSCAN_ENGINE_CHOICES, INTERPROSCAN_TOOL, prepare_interproscan, run_interproscan
from .corefinder import (
    annotate_with_corefinder,
    bootstrap_corefinder,
    prepare_corefinder,
)
from .deeppk import (
    DEFAULT_ENDPOINT as DEEPPK_DEFAULT_ENDPOINT,
)
from .deeppk import (
    PRED_TYPES as DEEPPK_PRED_TYPES,
)
from .deeppk import (
    DeepPKClient,
    DeepPKConfig,
    DeepPKError,
    check_deeppk_health,
    run_deeppk,
)
from .defaults import TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN, available_cpus
from .fbgm import bootstrap_fbgm, prepare_fbgm, run_fbgm
from .funbgcex import check_funbgcex_query, funbgcex_launches_package, prepare_funbgcex, run_funbgcex
from .gene_prediction import DEFAULT_STRATEGY, METAEUK_TOOLS, MINIPROT_TOOLS, GuardResult, check_single_sequence_input
from .gene_prediction.annevo import bootstrap_annevo
from .gene_prediction.candidates import GeneCandidate
from .gene_prediction.evidence_sets import bootstrap_orthodb_pezizomycotina
from .gene_prediction.metaeuk import run_metaeuk_search
from .gene_prediction.miniprot import run_miniprot
from .gene_prediction.runner import safe_file_name
from .gene_prediction.pfam_scan import LABEL as PFAM_STEP_LABEL, PfamScanResult, run_pfam_scan
from .gene_prediction.starfish_families import LABEL as STARFISH_STEP_LABEL, STARFISH_ALWAYS_ON_NOTE, StarfishFamiliesResult, run_starfish_families
from .gene_prediction.step import StepOutcome, finish_step
from .gene_prediction.related_species import RelatedSpeciesOptions
from .gene_prediction.strategies import PREDICTOR_LABELS, is_combining, run_combined_strategy, run_single_predictor_strategy, runnable_strategies, stage_count
from .gene_prediction.hand_off import HandOffRefused, resolve_for_genome, resolve_hand_off
from .gene_prediction.helixer import bootstrap_helixer
from .gene_prediction.host_step import HostModelsResult, HostOptions, run_host_models
from .gene_prediction.tiberius import bootstrap_tiberius
from .gene_prediction.vipsania import bootstrap_vipsania
from .icsbgc import bootstrap_icsbgc, prepare_icsbgc, run_icsbgc
from .maspr import (
    MASPR_DEFAULT_FLANK,
    MASPR_DEFAULT_K,
    MASPR_ENV_VAR,
    RETIRED_STARTUP_TIMEOUT_MESSAGE,
    bootstrap_maspr,
)
from .deeploc2 import (
    ACCURATE_REFUSAL,
    DEEPLOC2_MODEL,
    DEEPLOC2_MODELS,
    DeepLoc2Driver,
    DeepLoc2Error,
    deeploc2_root,
    read_proteins,
    run_deeploc2,
)
from .licensed_tools import LICENSED_TOOLS, not_chosen_note
from .host_context import DEFAULT_HOST_CONTEXT, HOST_CONTEXT_HOW, HOST_CONTEXT_UNDECLARED_REASON, HOST_CONTEXTS
from . import taxon_relation as taxrel
from .taxonomy import TOOL as TAXONOMY_TOOL
from .taxonomy import Taxonomy
from .mining import ANTISMASH_PROFILES, discover_bgcs, prepare_antismash
from .step_status import MINING_PRODUCER_LABELS
from .npclassifier import (
    RETIRED_REST_MESSAGE,
    NPClassifierDriver,
    bootstrap_npclassifier,
    run_npclassifier,
    smiles_from_input,
)
from .dbcan import CAZY_DIR, DATABASE_RELEASE as DBCAN_DATABASE_RELEASE
from .dbcan import DBCAN_VERSION
from .cupp import CUPP_DIR, CUPP_VERSION, ZENODO_RECORD as CUPP_ZENODO_RECORD
from .hitec import HITEC_COMMIT, HITEC_VERSION, SAMPLE_DIR as HITEC_SAMPLE_DIR, bootstrap_hitec
from .contp import CONTP_COMMIT, CONTP_VERSION, LICENCE_NOTICE as CONTP_LICENCE_NOTICE, SAMPLE_DIR as CONTP_SAMPLE_DIR, bootstrap_contp
from .cupp import LIBRARY_VERSION as CUPP_LIBRARY_VERSION
from .eggnog import DATA_RELEASE as EGGNOG_DATA_RELEASE
from .eggnog import EGGNOG_DIR, release_label as eggnog_release_label
from .eggnog_fungi import SCOPE_NOTE as EGGNOG_FUNGI_NOTE
from .kofamscan import DATABASE_RELEASE as KOFAM_DATABASE_RELEASE
from .kofamscan import KOFAMSCAN_DIR, KOFAMSCAN_VERSION
from .merops_db import MEROPS_DIR
from .merops_db import RELEASE as MEROPS_RELEASE
from .tcdb_db import SNAPSHOT_DATE as TCDB_SNAPSHOT_DATE
from .tcdb_db import TCDB_DIR
from .effectorp import (
    EFFECTORP_COMMIT,
    EFFECTORP_VERSION,
    SAMPLE_DIR as EFFECTORP_SAMPLE_DIR,
    bootstrap_effectorp,
)
from .funvfpred import (
    FUNVFPRED_COMMIT,
    FUNVFPRED_VERSION,
    MODEL_KINDS as FUNVFPRED_MODEL_KINDS,
    OVERLAP_SCOPES as FUNVFPRED_OVERLAP_SCOPES,
    SAMPLE_DIR as FUNVFPRED_SAMPLE_DIR,
    bootstrap_funvfpred,
)
from .localizer import (
    LOCALIZER_COMMIT,
    LOCALIZER_VERSION,
    SAMPLE_DIR as LOCALIZER_SAMPLE_DIR,
    WEKA_VERSION as LOCALIZER_WEKA_VERSION,
    bootstrap_localizer,
)
from .phibase_db import PHIBASE_DIR
from .phibase_db import RELEASE as PHIBASE_RELEASE
from .refhits_db import REFHITS_DIR, check_search_depth
from .refhits_db import SOURCES as REFHITS_SOURCES
from .paras import (
    PARAS_DEFAULT_MODEL,
    PARAS_DEFAULT_TOP_N,
    PARAS_MODEL_KEYS,
    ParasDriver,
    ParasError,
    bootstrap_paras,
    collect_proteins,
    paras_root,
    run_paras,
)
from .pipeline_steps import (
    BGC_ANNOTATE,
    BGC_MINING,
    BIOACTIVITY_PROPERTIES,
    CHEMICAL_CLASSIFICATION,
    CHEMICAL_STRUCTURE,
    GENE_PREDICTION,
    step_title,
)
from .reporting import LOG_DIR_VARIABLE, PipelineReporter, TimeLimit, resolve_log_root, stop_commands_on_sigterm
from .server import DEFAULT_SOURCE_URL, run_server, validate_source_url
from .setup_tools import (
    bootstrap_bigscape,
    ensure_tool_ready,
    required_tools_for_consolidation,
    required_tools_for_step,
    setup_all_tools,
)
from .starfish import (
    STARFISH_DEFAULT_SKETCH_MERGE_BP,
    bootstrap_starfish,
    prepare_starfish,
    run_starfish,
    verify_starfish_dependencies,
)
from .chemical_structure import (
    HINT_SVG_DIR_NAME,
    MasprRunner,
    ParasRunner,
    ChemicalStructurePredictor,
    predict_sample_with_maspr,
)
from .chemical_classification import ChemicalClassifier
from .bioactivity_properties import BioactivityPropertiesPredictor, read_bioactivity_properties_input
from .step_reports import (
    BGC_ANNOTATE_DIR,
    BGC_ANNOTATE_EXPORTS_DIR,
    BGC_ANNOTATE_REPORT,
    BGC_MINING_DIR,
    BGC_MINING_REPORT,
    CHEMICAL_STRUCTURE_DIR,
    CHEMICAL_STRUCTURE_REPORT,
    CURATED_VS_PREDICTED_TABLE,
    MERGED_DATASET_REPORT,
    MERGED_DIR,
    STRUCTURE_OF_RECORD_REPORT,
    ReportInputError,
    pre_five_step_problem,
    sample_dir_of_report,
)
from .structure_routing import ROUTES_TSV_NAME, no_structure_words, route_count_words, scope_words

SAMPLE_METADATA_FLAGS = ("organism", "strain", "taxonomy", "tax_id")


def _add_sample_metadata_args(parser: argparse.ArgumentParser) -> None:
    """Explicit taxonomic metadata flags shared by `bgc-mining` and `mine-consolidate`."""
    group = parser.add_argument_group(
        "sample metadata",
        "Organism metadata for the consolidated report. These values take precedence over the "
        "GenBank ORGANISM/source fields; nothing is scraped from FASTA headers or GFF3 pragmas, "
        "so a FASTA+GFF3 sample reports null organism fields without them.",
    )
    group.add_argument(
        "--organism", default=None, help="Scientific organism name, e.g. 'Aspergillus fumigatus'."
    )
    group.add_argument("--strain", default=None, help="Strain or isolate code, e.g. 'Af293'.")
    group.add_argument(
        "--taxonomy",
        default=None,
        help="Semicolon-separated lineage, e.g. 'Eukaryota; Fungi; Dikarya; Ascomycota'.",
    )
    group.add_argument(
        "--tax-id",
        dest="tax_id",
        default=None,
        help="NCBI Taxonomy ID, e.g. 746128 or taxon:746128.",
    )


def _sample_metadata_from_args(args: argparse.Namespace) -> dict[str, str] | None:
    """Collect the --organism/--strain/--taxonomy/--tax-id flags; None when none was given."""
    meta = {key: getattr(args, key, None) for key in SAMPLE_METADATA_FLAGS}
    meta = {key: value for key, value in meta.items() if value}
    return meta or None


BIGSCAPE_CLASSIFY_CHOICES = ("category", "class", "legacy")


def _positive_minutes(value: str) -> float:
    minutes = float(value)
    if not minutes > 0:
        raise argparse.ArgumentTypeError(f"must be a positive number of minutes, got {value}")
    return minutes


def _positive_cpus(value: str) -> int:
    """``--cpus`` / ``--threads``: a whole number of CPUs, at least 1."""
    try:
        count = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be a positive whole number of CPUs, got {value}") from None
    if count < 1:
        raise argparse.ArgumentTypeError(f"must be a positive whole number of CPUs, got {value}")
    return count


def _non_negative_bp(value: str) -> int:
    """``--captain-max-distance-bp``: a whole number of bp, 0 or more."""
    try:
        bp = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be a whole number of bp, 0 or more, got {value}") from None
    if bp < 0:
        raise argparse.ArgumentTypeError(f"must be a whole number of bp, 0 or more, got {value}")
    return bp


def _positive_bp(value: str) -> int:
    """``--max-sequence-bp``: a whole number of bp, 1 or more."""
    try:
        bp = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be a whole number of bp, 1 or more, got {value}") from None
    if bp < 1:
        raise argparse.ArgumentTypeError(f"must be a whole number of bp, 1 or more, got {value}")
    return bp


def _add_every_gene_option(parser: argparse.ArgumentParser) -> None:
    """The switch that puts every gene of a genome in BGC Annotate's scope (`bgc-mining`, `consolidate`; the `consolidation.every_gene` value of config/config.yaml)."""
    parser.add_argument(
        "--every-gene",
        action="store_true",
        default=False,
        help=(
            "Record every gene of a genome input that no BGC lists (genes_outside_bgcs, with the number of sequences, their length and the genes in metadata.every_gene), so that "
            "BGC Annotate annotates every gene of the genome, not the genes of the BGCs alone. Off by default: the report is then what it always was. It changes no BGC and "
            "nothing else of the report, and it is refused with --from-gene-prediction, which records every gene it kept. A genome has 10,000 to 14,000 genes: BGC Annotate then "
            "runs for hours to days (docs/benchmarks/calibration_campaign.md section 2) and refuses its default --timeout-min of 1440 for such a scope."
        ),
    )


def _add_captain_distance_option(parser: argparse.ArgumentParser) -> None:
    """The distance threshold of the nearest candidate captain (T192; `bgc-mining`, `consolidate`).

    The `consolidation.captain_max_distance_bp` value of config/config.yaml. A threshold is a
    filter: a BGC with no starfish candidate captain within it has no `mobilome.nearest_captain`.
    """
    parser.add_argument(
        "--captain-max-distance-bp",
        type=_non_negative_bp,
        default=TOOL_DEFAULTS["consolidation"]["captain_max_distance_bp"],
        metavar="BP",
        help=(
            "Farthest a starfish candidate captain may lie from a BGC, in bp between the two "
            "intervals (0 = overlapping or touching), to be reported as its nearest candidate "
            "captain, with its orientation against the BGC's first gene; the boundary is "
            "inclusive. A BGC with none within it has no captain. A value larger than the contig "
            "reports the nearest one at any distance (default: %(default)s)."
        ),
    )


def _add_cpus_option(
    parser: argparse.ArgumentParser | argparse._ArgumentGroup,
    what: str,
    *flags: str,
    dest: str = "cpus",
) -> None:
    """The CPU-count option of a command (T100, decision 17): its default is every CPU this
    process may use (``defaults.available_cpus()``: affinity and cgroup limits honoured), so no
    command carries a thread number of its own. ``N`` caps it; ``what`` names what gets the CPUs."""
    parser.add_argument(
        *(flags or ("--cpus",)),
        dest=dest,
        type=_positive_cpus,
        default=available_cpus(),
        metavar="N",
        help=f"CPUs {what} (default: every available CPU, %(default)s here; N caps it).",
    )


def _source_url(value: str) -> str:
    """``funsuite view --source-url``: an http(s) address (AGPL-3.0 section 13 source offer)."""
    try:
        return validate_source_url(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


@dataclass(frozen=True)
class LogHome:
    """Where one command's run logs go when neither ``--log-dir`` nor ``FUNSUITE_LOG_DIR`` says (T129).

    ``beside`` maps the parsed arguments to the directory whose ``logs/`` holds the run: the
    sample's results directory, or the output directory of a command that works on no sample;
    ``None`` is a command with nothing to be beside (or whose input does not exist: a mistyped
    sample name makes no results directory), which logs to ``logs/`` in the current directory.
    ``where`` says so in ``--help``. Every subcommand with ``--log-dir`` declares one
    (``_add_log_dir_option``), and a test fails for a command that does not.
    """

    where: str
    beside: Callable[[argparse.Namespace], Path | None]


def _no_directory(args: argparse.Namespace) -> Path | None:
    return None


def _report_sample_dir(raw: str) -> Path:
    """The sample directory of a Chemical Structure, Chemical Classification and Bioactivity & Properties input: the directory itself, or the one a report in a step
    directory (``consolidated/``, ``chemical_structure/`` ...) belongs to (as the steps resolve it)."""
    path = Path(raw).expanduser().resolve()
    if not (path.is_file() or path.suffix.lower() == ".json"):
        return path
    return sample_dir_of_report(path)


def _existing(path: Path) -> Path | None:
    """``path`` when it exists, else ``None``: an input that is not there (a mistyped sample name)
    gives the run nothing to be beside, so it never makes a results directory of its own."""
    return path if path.exists() else None


def _beside_report(args: argparse.Namespace) -> Path | None:
    """``chemical-structure``, ``maspr``, ``chemical-classification``, ``bioactivity-properties``: the sample the report belongs to."""
    raw = next(
        (
            getattr(args, name)
            for name in ("input_path", "sample_dir_or_json", "sample_dir_or_input", "input_file")
            if getattr(args, name, None)
        ),
        "results",  # `funsuite chemical-classification` / `bioactivity-properties` without an input read the results directory
    )
    return _existing(_report_sample_dir(raw))


def _beside_output_file(args: argparse.Namespace) -> Path | None:
    """The tool commands that print their result (``-o`` writes it): the directory of ``-o``, else
    the ``--workdir`` of ``admet-ai`` / ``chamois``, else nothing to be beside."""
    output = getattr(args, "output", None)
    if output:
        return Path(output).expanduser().resolve().parent
    workdir = getattr(args, "workdir", None)
    return Path(workdir).expanduser().resolve() if workdir else None


def _beside_mining_sample(args: argparse.Namespace) -> Path | None:
    """``bgc-mining``, ``antismash``: ``<output-dir>/<sample>``, where ``discover_bgcs`` writes the sample."""
    if _existing(Path(args.genome_folder).expanduser()) is None:
        return None
    return sample_root_dir(args.output_dir, extract_sample_name(args.genome_folder))


def _beside_output_dir(args: argparse.Namespace) -> Path | None:
    return Path(args.output_dir).expanduser().resolve()


def _logs_beside_argument(name: str) -> LogHome:
    """``consolidate``, ``bigscape``, ``mibig-blast``: the sample directory the command is given as ``name``."""

    def beside(args: argparse.Namespace) -> Path | None:
        sample = Path(getattr(args, name)).expanduser().resolve()
        return sample if sample.is_dir() else None

    return LogHome(f"<{name}>/logs, in the sample's results directory", beside)


def _logs_beside_tool_sample(tool: str, input_name: str = "genome_folder") -> LogHome:
    """A single BGC Mining tool command: the sample directory its output ``<sample>/<tool>`` is in."""

    def beside(args: argparse.Namespace) -> Path | None:
        given = getattr(args, input_name)
        if _existing(Path(given).expanduser()) is None:
            return None
        return sample_root_of(tool_output_path(given, args.output_dir, tool))

    return LogHome("<output-dir>/<sample>/logs, beside the sample's results", beside)


def _beside_paras_input(args: argparse.Namespace) -> Path | None:
    """``paras``: the sample of a sample directory, its ``antismash`` directory or one of its reports;
    for a FASTA or GenBank file, as the tools that print their result (the ``-o`` file's directory)."""
    given = Path(args.input_path).expanduser().resolve()
    if given.is_dir() or given.suffix.lower() == ".json":
        sample = _report_sample_dir(args.input_path)
        return _existing(sample.parent if sample.name == "antismash" else sample)
    return _beside_output_file(args)


LOGS_IN_CWD = LogHome("logs/ in the current directory", _no_directory)
LOGS_BESIDE_MINING = LogHome("<output-dir>/<sample>/logs, beside the sample's results", _beside_mining_sample)
LOGS_BESIDE_REPORT = LogHome("<sample>/logs, beside the report's sample directory", _beside_report)
LOGS_BESIDE_OUTPUT_DIR = LogHome("<output-dir>/logs", _beside_output_dir)


def _beside_gene_prediction_output(args: argparse.Namespace) -> Path | None:
    """``gene-prediction``: the ``--output-dir``, once the input exists (a mistyped input makes no results directory, as for the
    other commands); ``--check-input`` may run without one (logs/ in the current directory)."""
    given = args.assembly or args.sample_dir
    if not args.output_dir or not given or _existing(Path(given).expanduser()) is None:
        return None
    return Path(args.output_dir).expanduser().resolve()


LOGS_BESIDE_GENE_PREDICTION_OUTPUT = LogHome(
    "<output-dir>/logs (with --check-input and no --output-dir, logs/ in the current directory)", _beside_gene_prediction_output
)
LOGS_BESIDE_GENE_PREDICTOR_OUTPUT = LogHome("<output-dir>/logs", _beside_gene_prediction_output)
LOGS_PER_WEB_JOB = LogHome("<results>/<sample>/logs for each web job it runs", _no_directory)
LOGS_BESIDE_PARAS_INPUT = LogHome(
    "<sample>/logs for a sample directory, its antismash directory or one of its reports, else logs/ "
    "beside the -o file (with neither, logs/ in the current directory)",
    _beside_paras_input,
)
LOGS_BESIDE_OUTPUT_FILE = LogHome(
    "logs/ beside the -o file (else the --workdir; with neither, logs/ in the current directory)",
    _beside_output_file,
)


def _beside_refhits_input(args: argparse.Namespace) -> Path | None:
    """``refhits``: the sample of a sample directory or its consolidated report, else the ``--output`` directory of
    a FASTA search."""
    if getattr(args, "sample_dir_or_json", None):
        return _beside_report(args)
    output = getattr(args, "output_dir", None)
    return Path(output).expanduser().resolve() if output else None


LOGS_BESIDE_REFHITS_INPUT = LogHome(
    "<sample>/logs for a sample directory or its consolidated report, else <output-dir>/logs",
    _beside_refhits_input,
)
#: ``eggnog`` (T271) takes the same input as ``refhits``: a sample (its BGC proteins) or a FASTA with ``--output``.
LOGS_BESIDE_EGGNOG_INPUT = LOGS_BESIDE_REFHITS_INPUT
#: ``kofamscan`` (T492) takes the same input too.
LOGS_BESIDE_KOFAMSCAN_INPUT = LOGS_BESIDE_REFHITS_INPUT
#: ``cazy`` (T272) takes the same input too.
LOGS_BESIDE_CAZY_INPUT = LOGS_BESIDE_REFHITS_INPUT
#: ``cupp`` (T339) takes the same input too.
LOGS_BESIDE_CUPP_INPUT = LOGS_BESIDE_REFHITS_INPUT
#: ``hitec`` (T471) takes the same input too.
LOGS_BESIDE_HITEC_INPUT = LOGS_BESIDE_REFHITS_INPUT
#: ``contp`` (T540) takes the same input too.
LOGS_BESIDE_CONTP_INPUT = LOGS_BESIDE_REFHITS_INPUT
#: ``merops`` (T273) takes the same input too.
LOGS_BESIDE_MEROPS_INPUT = LOGS_BESIDE_REFHITS_INPUT
#: ``tcdb`` (T274) takes the same input too.
LOGS_BESIDE_TCDB_INPUT = LOGS_BESIDE_REFHITS_INPUT
#: ``phibase`` (T679) takes the same input too.
LOGS_BESIDE_PHIBASE_INPUT = LOGS_BESIDE_REFHITS_INPUT
#: ``effectorp`` (T682) takes the same input too.
LOGS_BESIDE_EFFECTORP_INPUT = LOGS_BESIDE_REFHITS_INPUT
#: ``baktfold`` (T287) takes the same input too.
LOGS_BESIDE_BAKTFOLD_INPUT = LOGS_BESIDE_REFHITS_INPUT
#: ``funvfpred`` (T683) takes the same input too.
LOGS_BESIDE_FUNVFPRED_INPUT = LOGS_BESIDE_REFHITS_INPUT
#: ``localizer`` (T831) takes the same input too.
LOGS_BESIDE_LOCALIZER_INPUT = LOGS_BESIDE_REFHITS_INPUT


def _positive_taxid(text: str) -> int:
    """``--exclude-reference-taxon`` / ``--tax-id``: an NCBI taxid, a positive whole number (whether the pinned taxonomy knows it is checked when the run starts)."""
    if not text.strip().isascii() or not text.strip().isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError(f"{text!r} is not an NCBI taxid (a positive whole number)")
    return int(text)


def _search_depth(text: str) -> int:
    """``--reference-search-depth``: DIAMOND's ``--max-target-seqs`` of the reference search, a whole number of at least production's 25 or ``all`` (0 is what ``all`` is)."""
    try:
        return check_search_depth(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _add_holdout_options(parser: argparse.ArgumentParser) -> None:
    """``--holdout`` and ``--exclude-reference-taxon`` of ``bgc-annotate`` and ``refhits`` (T441 part (a), board decision 56 Q8; T535 item 1): the hold-out of the reference databases."""
    # ``--reference-search-depth`` below is the depth of the search the hold-out reads.
    parser.add_argument(
        "--holdout",
        choices=HOLDOUT_MODES,
        default=HOLDOUT_MODES[0],
        help="Hold-out of the characterized-reference databases (bgc_annotate.holdout in config/config.yaml; no web option: a web job runs production): "
        "'species' leaves out of reference_homology's four databases (MIBiG, MITE, Swiss-Prot Fungi, FunBGCs) the hits to references of the genome's own record, strain and species "
        "(taxon relations R0 to R2), 'genus' also those of its genus (R3), and either also every hit at "
        f"{NEIGHBOUR_MIN_IDENTITY * 100:.0f} %% identity or more (the neighbour rule of the <db>_benchmark databases applied to the genome's proteins). A hit whose reference has no resolvable taxon is kept "
        "and counted. The genome's NCBI taxon must be recorded (sample sheet, GenBank /db_xref taxon, --tax-id): without it the mode is refused, never run as 'none'. TCDB, MEROPS, "
        "eggNOG-mapper and PHI-base are not held out. BGC Annotate's KnownClusterBlast rows (context_ingest's mibig_hit rows) of an excluded relation or taxon are also left out, before the analogue is chosen and "
        "before curated_match reads them; BGC Mining's own mibig_top_hit, which Chemical Structure's analog hit reads, cannot be held out and is not. It is applied when the kept DIAMOND tables are read (the annotator's reading key): a change of "
        "the mode searches nothing, and the report records it (metadata.reference_holdout). Default: none (production).",
    )
    parser.add_argument(
        "--exclude-reference-taxon",
        dest="exclude_reference_taxon",
        action="append",
        type=_positive_taxid,
        default=[],
        metavar="TAXID",
        help="Leave out the hits whose reference's lineage contains this NCBI taxid (repeatable; with or without --holdout). The taxid must be in the pinned NCBI taxonomy. "
        "Same reading, same record, same limits as --holdout.",
    )
    parser.add_argument(
        "--reference-search-depth",
        dest="reference_search_depth",
        type=_search_depth,
        default=check_search_depth(DEFAULT_SEARCH_DEPTH),
        metavar="N|all",
        help="How many targets DIAMOND keeps per query and database when a hold-out reads them (bgc_annotate.reference_search_depth in config/config.yaml; DIAMOND's --max-target-seqs): "
        f"{DEFAULT_SEARCH_DEPTH} (the default: production's) or more, or 'all' (every target that passes the e-value and coverage floors). Production keeps {DEFAULT_SEARCH_DEPTH} targets, so "
        "once a hold-out has left out the genome's own references a reference that ranked next is not in the table; a deeper search keeps it, the hold-out then keeps the best "
        f"{DEFAULT_SEARCH_DEPTH} hits that stay of each query and database as its rows (what a search of the databases without those references returns), and the report says "
        "whether any query's table could still have been full (exact, queries_possibly_depleted). It is part of the annotator's cache key: a deeper search is searched in the tree it is asked in, "
        "and that tree's production tables are replaced (copy the tree first). Only with --holdout or --exclude-reference-taxon: refused otherwise. The kept tables are larger.",
    )


def _holdout_request(parser: argparse.ArgumentParser, args: argparse.Namespace) -> HoldoutRequest:
    """The hold-out the command line asked for (a usage error when it is not one)."""
    try:
        return HoldoutRequest(args.holdout, tuple(args.exclude_reference_taxon or ()), args.reference_search_depth)
    except HoldoutError as exc:
        parser.error(str(exc))
        raise  # unreachable: parser.error exits


def _add_log_dir_option(parser: argparse.ArgumentParser, home: LogHome) -> None:
    """``--log-dir`` of one command (T129): no default of its own, the command resolves it.

    The order is the one :func:`~funsuite_bgc_np.reporting.resolve_log_root` applies: this option,
    then ``FUNSUITE_LOG_DIR``, then ``home``. ``--help`` says which directory ``home`` is.
    """
    parser.add_argument(
        "--log-dir",
        default=None,
        metavar="DIR",
        help=(
            f"Directory for structured run logs (a run-<timestamp>-<pid>/ directory is made in it). "
            f"Default: ${LOG_DIR_VARIABLE} if set, else {home.where}."
        ),
    )
    parser.set_defaults(log_home=home)


def _log_root(args: argparse.Namespace) -> Path:
    """The directory the run logs of this command go in: ``--log-dir``, else ``FUNSUITE_LOG_DIR``,
    else the command's :class:`LogHome` (T129)."""
    home: LogHome = args.log_home
    return resolve_log_root(args.log_dir, beside=home.beside(args))


#: The reporter of the command that is running (:func:`main` reads its ``current_step`` when the command raises, T452).
_STEP_IN_PROGRESS: dict[str, PipelineReporter] = {}


def _reporter(args: argparse.Namespace, stage: str = "Initialization") -> PipelineReporter:
    """The ``PipelineReporter`` of this command, its run directory made in :func:`_log_root`."""
    reporter = PipelineReporter(_log_root(args), stage=stage)
    _STEP_IN_PROGRESS["reporter"] = reporter
    return reporter


def _add_timeout_option(parser: argparse.ArgumentParser, key: str | None, what: str) -> None:
    """``--timeout-min`` of one command (T88), its default read from ``TOOL_TIMEOUTS_MIN[key]``.

    ``key=None`` is ``funsuite bgc-mining`` (T117): it runs several tools, and ``TOOL_TIMEOUTS_MIN``
    has one limit per tool and none for the command, so the option has no default of its own
    (``None``: every tool and the consolidation keep their own limit). A value is one limit
    *per tool run*, the same number for each, which is how ``funsuite consolidate --timeout-min``
    covers each of the consolidation's DIAMOND, BiG-SCAPE and CoreFinder runs: ``what`` names them.
    """
    if key is None:
        default = None
        ending = "(default: each tool's own limit, timeouts.<tool> in config/config.yaml)."
    else:
        default = TOOL_TIMEOUTS_MIN[key]
        ending = f"(default: %(default)s; timeouts.{key} in config/config.yaml)."
    parser.add_argument(
        "--timeout-min",
        type=_positive_minutes,
        default=default,
        help=f"Stop {what} past this many minutes, killing every process it started, and fail {ending}",
    )


def _add_consolidation_search_args(parser: argparse.ArgumentParser) -> None:
    """Settings of the BiG-SCAPE run and MIBiG search inside consolidation (`bgc-mining`, `consolidate`).

    They are the `bigscape:` and `mibig_blast:` values of config/config.yaml, the same ones
    `funsuite bigscape` and `funsuite mibig-blast` take, so one config value sets both (T62).
    """
    group = parser.add_argument_group(
        "searches inside consolidation",
        "The BiG-SCAPE run and the MIBiG DIAMOND search that consolidation makes over the "
        "candidate BGCs (skipped with --skip-bigscape / --skip-mibig-blast). The BiG-SCAPE run "
        "also compares the candidates with the MIBiG 4.0 set that `funsuite setup --tools bigscape` "
        "installs: one genome reports each BGC's MIBiG reference family and no gcf_id. With --from-gene-prediction "
        "BiG-SCAPE is never run: the report records it as skipped, so --bigscape-cutoff / --bigscape-classify have no effect.",
    )
    group.add_argument(
        "--bigscape-cutoff",
        type=float,
        default=TOOL_DEFAULTS["bigscape"]["cutoff"],
        help="BiG-SCAPE --gcf-cutoffs of that run, as `funsuite bigscape --cutoff` (default: %(default)s).",
    )
    group.add_argument(
        "--bigscape-classify",
        choices=BIGSCAPE_CLASSIFY_CHOICES,
        default=TOOL_DEFAULTS["bigscape"]["classify"],
        help="BiG-SCAPE --classify of that run, as `funsuite bigscape --classify` (default: %(default)s).",
    )
    group.add_argument(
        "--mibig-evalue",
        type=float,
        default=TOOL_DEFAULTS["mibig_blast"]["evalue"],
        help=(
            "DIAMOND E-value of that MIBiG search, as `funsuite mibig-blast --evalue` "
            "(default: %(default)s, antiSMASH's fixed value)."
        ),
    )
    group.add_argument(
        "--mibig-dir",
        default=None,
        help=(
            "KnownClusterBlast database of that MIBiG search, as `funsuite mibig-blast "
            "--mibig-dir` (mibig_blast.database_dir): used alone, never replaced by a default. "
            "Default: FUNSUITE_MIBIG_DIR, else the antiSMASH database root 'funsuite setup' filled."
        ),
    )


#: The five settings of the REST call NP-Classifier no longer makes (T191): ``(dest suffix, option
#: suffix)``. They are declared hidden, only so that an old command line fails loudly naming the new
#: behaviour (:data:`~funsuite_bgc_np.npclassifier.RETIRED_REST_MESSAGE`), never read as an alias.
_NPCLASSIFIER_RETIRED_OPTIONS: tuple[tuple[str, str], ...] = (
    ("endpoint", "endpoint"),
    ("timeout", "timeout"),
    ("retries", "retries"),
    ("rate", "rate"),
    ("cache_dir", "cache-dir"),
)


def _add_npclassifier_options(parser: argparse.ArgumentParser, prefix: str) -> None:
    """The retired REST options of ``funsuite chemical-classification`` (``--npclassifier-*``) and ``funsuite npclassifier`` (``--*``).

    NP-Classifier runs locally since T191 (``funsuite-npclassifier``, ``FUNSUITE_NPCLASSIFIER_ENV``),
    so it has no endpoint, timeout, retries, request rate or answer cache: the old flags stay hidden
    and are refused by :func:`_refuse_retired_npclassifier_options`.
    """
    for key, option in _NPCLASSIFIER_RETIRED_OPTIONS:
        parser.add_argument(
            f"{prefix}{option}",
            dest=f"npclassifier_retired_{key}",
            default=None,
            help=argparse.SUPPRESS,
        )


def _refuse_retired_npclassifier_options(
    parser: argparse.ArgumentParser, args: argparse.Namespace, prefix: str
) -> None:
    """``parser.error`` naming every retired NP-Classifier option the command line carries (T191)."""
    given = [
        f"{prefix}{option}"
        for key, option in _NPCLASSIFIER_RETIRED_OPTIONS
        if getattr(args, f"npclassifier_retired_{key}", None) is not None
    ]
    if given:
        parser.error(RETIRED_REST_MESSAGE.format(setting=", ".join(given)))


def _add_deeppk_options(parser: argparse.ArgumentParser, prefix: str) -> None:
    """Deep-PK REST options of ``funsuite bioactivity-properties`` (``--deeppk-*``) and ``funsuite deeppk`` (``--*``)."""
    group = parser.add_argument_group(
        "Deep-PK REST service (Myung et al. 2024; default: the University of Queensland server)"
    )
    group.add_argument(
        f"{prefix}endpoint",
        dest="deeppk_endpoint",
        default=None,
        help=f"Job submission/polling URL (default {DEEPPK_DEFAULT_ENDPOINT}).",
    )
    group.add_argument(
        f"{prefix}pred-type",
        dest="deeppk_pred_type",
        default=None,
        type=str.lower,
        choices=DEEPPK_PRED_TYPES,
        help="Deep-PK prediction mode (default admet: all 73 endpoints; sent in lower case, the only "
        "spelling the service accepts).",
    )
    group.add_argument(
        f"{prefix}timeout",
        dest="deeppk_timeout",
        type=float,
        default=None,
        help="Per-request timeout in seconds (default 60).",
    )
    group.add_argument(
        f"{prefix}retries",
        dest="deeppk_retries",
        type=int,
        default=None,
        help="Attempts per HTTP request on a network error, 5xx or 429 (default 3).",
    )
    group.add_argument(
        f"{prefix}poll-interval",
        dest="deeppk_poll_interval",
        type=float,
        default=None,
        help="Seconds between two polls of a job (default 30; a job took 1-2 minutes on 2026-09-28).",
    )
    group.add_argument(
        f"{prefix}job-timeout",
        dest="deeppk_job_timeout",
        type=float,
        default=None,
        help="Deadline of one job, from submission to answer, in seconds (default 1800).",
    )
    group.add_argument(
        f"{prefix}cache-dir",
        dest="deeppk_cache_dir",
        default=None,
        help="On-disk cache of service answers (default ~/.funsuite/deeppk/cache): a molecule is "
        "sent once across samples and runs.",
    )


def _deeppk_config_from_args(args: argparse.Namespace) -> DeepPKConfig:
    """``DeepPKConfig`` from the ``_add_deeppk_options`` flags (unset flags keep the defaults)."""
    return DeepPKConfig.from_mapping(
        {
            "endpoint": getattr(args, "deeppk_endpoint", None),
            "pred_type": getattr(args, "deeppk_pred_type", None),
            "timeout_s": getattr(args, "deeppk_timeout", None),
            "max_retries": getattr(args, "deeppk_retries", None),
            "poll_interval_s": getattr(args, "deeppk_poll_interval", None),
            "job_timeout_s": getattr(args, "deeppk_job_timeout", None),
            "cache_dir": getattr(args, "deeppk_cache_dir", None),
        }
    )


def _ensure_deeppk_ready(config: DeepPKConfig) -> None:
    """Pre-flight of the Deep-PK REST adapter with the settings actually given (no network)."""
    health = check_deeppk_health(config)
    if not health["ready"]:
        errors_str = "\n  - ".join(health["errors"])
        raise RuntimeError(
            f"Tool 'deeppk' failed pre-flight verification:\n  - {errors_str}\n\n"
            "Fix the --deeppk-* flags (or the deeppk: section of config/config.yaml), "
            "or leave --deeppk out to send nothing to Deep-PK (it is off by default)."
        )


def _add_classyfire_options(parser: argparse.ArgumentParser, prefix: str) -> None:
    """ClassyFire REST options of ``funsuite chemical-classification`` (``--classyfire-*``) and ``funsuite classyfire`` (``--*``)."""
    group = parser.add_argument_group(
        "ClassyFire REST service (Djoumbou Feunang et al. 2016; entity lookup by RDKit InChIKey "
        "on the Fiehn HTTPS mirror, then the Wishart origin, then a query submission)"
    )
    group.add_argument(
        f"{prefix}mirror",
        dest="classyfire_mirror",
        default=None,
        help=f"HTTPS mirror asked first for entities (default {CLASSYFIRE_DEFAULT_MIRROR}); "
        'pass "" to skip it.',
    )
    group.add_argument(
        f"{prefix}endpoint",
        dest="classyfire_endpoint",
        default=None,
        help=f"ClassyFire origin (default {CLASSYFIRE_DEFAULT_ENDPOINT}; HTTP only, it refuses HTTPS): "
        'entity fallback and the only host that accepts query submissions; pass "" to skip it.',
    )
    group.add_argument(
        f"{prefix}lookup-only",
        dest="classyfire_lookup_only",
        action="store_true",
        default=False,
        help="Never submit a query: a structure neither host holds is reported as unclassified "
        "(fields stay null).",
    )
    group.add_argument(
        f"{prefix}timeout",
        dest="classyfire_timeout",
        type=float,
        default=None,
        help="Per-request timeout in seconds (default 30).",
    )
    group.add_argument(
        f"{prefix}retries",
        dest="classyfire_retries",
        type=int,
        default=None,
        help="Total attempts per request before it is reported as failed (default 3).",
    )
    group.add_argument(
        f"{prefix}rate",
        dest="classyfire_rate",
        type=float,
        default=None,
        help="Maximum requests per second (default 1; 0 = no spacing). ClassyFire allows 10 GET/s "
        "and 12 POST/min (its own 429 message); query submissions are 5 s apart on top.",
    )
    group.add_argument(
        f"{prefix}poll-interval",
        dest="classyfire_poll_interval",
        type=float,
        default=None,
        help="Seconds between two polls of a submitted query (default 10).",
    )
    group.add_argument(
        f"{prefix}poll-timeout",
        dest="classyfire_poll_timeout",
        type=float,
        default=None,
        help="Seconds after which a submitted query is given up (default 600).",
    )
    group.add_argument(
        f"{prefix}cache-dir",
        dest="classyfire_cache_dir",
        default=None,
        help="On-disk cache of service answers keyed by InChIKey (default "
        "~/.funsuite/classyfire/cache): a structure is looked up once across samples and runs.",
    )


def _classyfire_config_from_args(args: argparse.Namespace) -> ClassyFireConfig:
    """``ClassyFireConfig`` from the ``_add_classyfire_options`` flags (unset flags keep the defaults)."""
    lookup_only = getattr(args, "classyfire_lookup_only", False)
    return ClassyFireConfig.from_mapping(
        {
            "mirror": getattr(args, "classyfire_mirror", None),
            "endpoint": getattr(args, "classyfire_endpoint", None),
            "submit_queries": False if lookup_only else None,
            "timeout_s": getattr(args, "classyfire_timeout", None),
            "max_retries": getattr(args, "classyfire_retries", None),
            "requests_per_second": getattr(args, "classyfire_rate", None),
            "poll_interval_s": getattr(args, "classyfire_poll_interval", None),
            "poll_timeout_s": getattr(args, "classyfire_poll_timeout", None),
            "cache_dir": getattr(args, "classyfire_cache_dir", None),
        }
    )


def _ensure_classyfire_ready(config: ClassyFireConfig) -> None:
    """Pre-flight of the ClassyFire REST adapter with the settings actually given (no network)."""
    health = check_classyfire_health(config)
    if not health["ready"]:
        errors_str = "\n  - ".join(health["errors"])
        raise RuntimeError(
            f"Tool 'classyfire' failed pre-flight verification:\n  - {errors_str}\n\n"
            "Fix the --classyfire-* flags (or the classyfire: section of config/config.yaml), "
            "or pass --skip-classyfire to make no request."
        )


def _add_gene_prediction_input_options(parser: argparse.ArgumentParser, *, check_input: bool = True) -> None:
    """The input of Gene Prediction and of its standalone predictor commands (T546, T549): one sample folder or one file, where the outputs go and the
    length limit of the guard. ``check_input``: the command has ``--check-input``, the one run that needs no ``--output-dir``."""
    parser.add_argument(
        "sample_dir",
        nargs="?",
        default=None,
        help="A sample folder holding exactly ONE GenBank (.gbk, .gbff, .genbank) or FASTA (.fasta, .fa, .fna) file; the first file of "
        "a folder is never picked. Or name the file with --assembly.",
    )
    parser.add_argument(
        "--assembly",
        default=None,
        metavar="FILE",
        help="The one GenBank or FASTA file to predict genes on (exactly one record), in place of a sample folder.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        metavar="DIR",
        help="Directory the outputs are written to (required" + (", except with --check-input)." if check_input else ")."),
    )
    parser.add_argument(
        "--max-sequence-bp",
        type=_positive_bp,
        default=TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"],
        metavar="N",
        help="Longest sequence accepted, in bp (default: %(default)s = ceil(1.5 x 795,053 bp), 1.5 times the largest Starship, "
        "SSB002339.1 of Starbase 0.4.0-pre). There is no ceiling above the value used, and the report records it.",
    )


def _add_host_model_options(parser: argparse.ArgumentParser, *, lookup_flag: bool) -> None:
    """The host-genome model options of Gene Prediction (T564): ``--host-assembly``, ``--host-models``, ``--offline`` and, for ``gene-prediction``,
    ``--use-host-models`` (``funsuite host-models`` always runs the host step)."""
    if lookup_flag:
        parser.add_argument(
            "--use-host-models",
            action="store_true",
            help="Look up the host genome of the sequence at NCBI (DBLINK Assembly:, the Starbase comment, then the organism name), place the "
            "sequence on it, lift its annotation (RefSeq before GenBank) and judge it with the intact-model gate; the models and their "
            "provenance go into the report and host_model_defects.tsv. This is the decided exception to 'no download at run time': every fetch is "
            "cached (FUNSUITE_NCBI_CACHE_DIR, default ~/.cache/funsuite/ncbi), recorded and loud on failure. The strategies `combined` and `combined_evm` "
            "curate the consensus with the intact host models: they retrieve genes the predictors missed, correct predictions the protein evidence does not "
            "defend and record host annotation errors (host_model_conflicts.tsv, host_model_defects.tsv); `--host-assembly` and `--host-models` imply this.",
        )
    parser.add_argument(
        "--host-assembly",
        default=None,
        metavar="ACC",
        help="The host genome assembly (a GCA_ or GCF_ accession), in place of DBLINK Assembly:, the Starbase comment and the organism name. "
        "A host named here is final: if it cannot be used, no other is looked for. A GCA assembly with a current annotated paired GCF "
        "assembly uses the RefSeq annotation.",
    )
    parser.add_argument(
        "--host-models",
        default=None,
        metavar="FILE",
        help="A GFF3 of host-genome gene models in the coordinates of the sequence (seqid = the record id), in place of the NCBI lookup. Its "
        "optional provenance sidecar is FILE.provenance.json (annotation_source refseq|genbank|user_supplied, assembly_accession, "
        "annotation_name, provider, pipeline, release_date); without it the source tier is user_supplied. The file is never found in the "
        "sample folder. `host_models/host_models.gff3` of an earlier run is in this format.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Make no request to NCBI: the cache (FUNSUITE_NCBI_CACHE_DIR, default ~/.cache/funsuite/ncbi) is read and an entry it lacks is "
        "host_models: unavailable (the step is degraded). A --host-models FILE still works. The related-species projection (combining strategies) fetches "
        "the protein sets of the nearest annotated assemblies only when the OrthoDB partition holds no organism of the input's genus; with --offline an entry the "
        "cache lacks is recorded (related_species.ncbi_fallback: unavailable) and the projection goes on with the partition.",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="funsuite",
        description="Fungal BGC mining and chemical bioactivity prediction pipeline.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Gene Prediction (T546, board decision 65): opt-in Gene Prediction, one small genomic sequence per input file. The input guard and the single-predictor
    # strategies exist so far (T549 geneML, T550 Tiberius); the gate, the outputs and the default strategy come with the cards after them.
    gene_prediction_parser = subparsers.add_parser(
        "gene-prediction",
        help=f"{step_title(GENE_PREDICTION)}: predict the protein-coding genes of ONE small genomic sequence (a GenBank or FASTA file "
        "with exactly one record, typically one Starship) before BGC Mining. Opt-in; never a whole genome or a multi-sequence file. "
        "The default strategy `combined` runs the five ab initio predictors (geneML, Tiberius, Vipsania, Helixer, ANNEVO) one after the other, "
        "searches the protein evidence with MetaEuk and miniprot, lets TSEBRA choose among the predictors' intact models by the miniprot hints, then rescues in "
        "the loci left empty (a model from one predictor that no other overlaps is kept, flagged single_source; where models overlap, two agreeing "
        "predictors or intact protein support win), and finally adopts intact projections of related species' proteins (closest relative first) in the loci still empty; `combined_evm` uses EVidenceModeler in TSEBRA's place; the single-predictor strategies "
        f"({', '.join(name for name in runnable_strategies() if not is_combining(name))}) are for tests and comparison. The kept models are the intact ones (one "
        "representative transcript per gene; start and stop codon, no internal stop or frameshift, introns of at least 20 nt with a GT-AG, GC-AG or AT-AC splice "
        "class; a model cut by the sequence's end is kept as partial), they get locus tags (<record id>_g<NNNNN>) and the step writes "
        "<sample>.gbk, <sample>.gff3, <sample>.faa, rejected_models.tsv, unsupported_candidates.tsv (combining strategies) and gene_prediction.json. "
        "--check-input runs the input guard alone.",
    )
    _add_gene_prediction_input_options(gene_prediction_parser)
    gene_prediction_parser.add_argument(
        "--sample-id",
        default=None,
        metavar="NAME",
        help="The sample the outputs are named after (<NAME>.gbk, .gff3, .faa) and the report belongs to; letters, digits, '.', '-' and '_' "
        "(default: the name of the sample folder, or the stem of the --assembly file). The Snakemake rule passes the sheet's sample_id, "
        "which `funsuite bgc-mining --from-gene-prediction` and `funsuite consolidate --from-gene-prediction` read the GenBank by.",
    )
    gene_prediction_parser.add_argument(
        "--strategy",
        default=DEFAULT_STRATEGY,
        metavar="NAME",
        help="The gene-prediction strategy to run (default: %(default)s, the decided default of Gene Prediction: the five predictors, the protein evidence, TSEBRA and the rescue). "
        f"Strategies that can run: {', '.join(runnable_strategies())} (`combined_evm`: EVidenceModeler in place of TSEBRA; the others are one predictor each, for tests and comparison).",
    )
    _add_cpus_option(gene_prediction_parser, "the predictors and tools may use (one sequence at a time, one tool at a time)")
    _add_timeout_option(gene_prediction_parser, "gene_prediction", "each predictor and tool run of the strategy")
    gene_prediction_parser.add_argument(
        "--check-input",
        action="store_true",
        help="Run the input guard alone and exit 0 (accepted) or 1 (refused, each reason named): the file, the value measured, the "
        "limit and the option that changes it. Nothing is written but the run log.",
    )
    _add_host_model_options(gene_prediction_parser, lookup_flag=True)
    gene_prediction_parser.add_argument(
        "--starfish",
        action="store_true",
        help="Accepted and does nothing: Gene Prediction ALWAYS runs starfish's gene finder for its six gene families (YR captains, DUF3723, FRE, MYB, NLR, PLP) on the "
        "sequence: one upstream `starfish annotate` for each family finds its "
        "loci (starfish's models are evidence, never written as genes, and `starfish consolidate` is never run), `starfish sketch` plus the family `hmmsearch` of "
        "BGC Mining then name the candidate captains and their family on Gene Prediction's own genes, and every family locus becomes a Starship component with its state "
        "(intact, disrupted, truncated or remnant: report.starship_components, evidence/starship_components.tsv). Also report.starfish, report.starfish_captains, "
        "<output-dir>/starfish/ and evidence/starfish_family_loci.tsv. `funsuite bgc-mining --from-gene-prediction` then skips starfish and reads this result. "
        "No option turns starfish off.",
    )
    _add_log_dir_option(gene_prediction_parser, LOGS_BESIDE_GENE_PREDICTION_OUTPUT)

    # Host-genome models standalone command (T564): the host step of Gene Prediction without the predictors around it
    host_models_parser = subparsers.add_parser(
        "host-models",
        help="Gene Prediction's host-genome models (minimap2 2.31 and GenomeTools 1.6.6 in funsuite-minimap2; NCBI at run time): find the host "
        "assembly of ONE small genomic sequence (--host-assembly, DBLINK Assembly:, the Starbase comment, the organism name), choose its "
        "annotation (a GenBank assembly with a current annotated paired RefSeq assembly uses RefSeq), place the sequence on it "
        "(coordinates, contig or assembly route, accepted at a full-length identity of 0.99), lift the host models onto it and judge them "
        "with the intact-model gate (host annotation errors, lift artefacts and intact models are told apart). Writes "
        "<output-dir>/host_model_defects.tsv and <output-dir>/host_models/ (host_models.gff3, lifted.tsv, host_models.json, the PAF). Every NCBI "
        "fetch is cached, recorded and loud on failure; --offline makes none.",
    )
    _add_gene_prediction_input_options(host_models_parser, check_input=False)
    _add_host_model_options(host_models_parser, lookup_flag=False)
    _add_cpus_option(host_models_parser, "minimap2 may use (-t; the placement does not depend on it)")
    _add_timeout_option(host_models_parser, "gene_prediction", "each minimap2 and GenomeTools run")
    _add_log_dir_option(host_models_parser, LOGS_BESIDE_GENE_PREDICTOR_OUTPUT)

    # geneML standalone command (T549): the single-predictor strategy `geneml` without the step around it
    geneml_parser = subparsers.add_parser(
        "geneml",
        help="geneML (Vader et al. 2026, 1.3.2; GPL-3.0, run only as its own process in the funsuite-geneml environment): predict the "
        "protein-coding genes of ONE small genomic sequence (the same single-sequence guard as `funsuite gene-prediction`; geneML's score "
        "threshold depends on its input, so one sequence is one process). Keeps geneML's own files under <output-dir>/raw/geneml/ and "
        "writes every transcript it proposed as a candidate (candidates/geneml.tsv, a normalised candidates/geneml.gff3 and "
        "candidates/geneml.run.json). It stops there: `funsuite gene-prediction --strategy geneml` gates the candidates and writes the genes.",
    )
    _add_gene_prediction_input_options(geneml_parser, check_input=False)
    _add_cpus_option(geneml_parser, "geneML may use (-c; one sequence is one contig, so it is one process)")
    _add_timeout_option(geneml_parser, "geneml", "the geneML run")
    _add_log_dir_option(geneml_parser, LOGS_BESIDE_GENE_PREDICTOR_OUTPUT)

    # Tiberius standalone command (T550): the single-predictor strategy `tiberius` without the step around it
    tiberius_parser = subparsers.add_parser(
        "tiberius",
        help="Tiberius (Gabriel et al. 2024, v2.0.9, model fungi; MIT code, weights of an unstated licence, run only as its own process in the "
        "funsuite-tiberius environment with the local weights `funsuite setup` installed): predict the protein-coding genes of ONE small genomic "
        "sequence (the same single-sequence guard as `funsuite gene-prediction`). The sequence is given to Tiberius gzip-compressed, because Tiberius "
        "clamps its chunk length to the longest contig of a plain file shorter than the model's 100,080 bp (issue #115) and the run fails if it clamped "
        "anyway. Keeps Tiberius' own files under <output-dir>/raw/tiberius/ and writes every transcript it proposed as a candidate (candidates/tiberius.tsv, a "
        "normalised candidates/tiberius.gff3 and candidates/tiberius.run.json). It stops there: `funsuite gene-prediction --strategy tiberius` gates the candidates and writes the genes.",
    )
    _add_gene_prediction_input_options(tiberius_parser, check_input=False)
    _add_cpus_option(tiberius_parser, "Tiberius may use (OMP and TensorFlow thread pools; the output does not depend on it)")
    _add_timeout_option(tiberius_parser, "tiberius", "the Tiberius run")
    _add_log_dir_option(tiberius_parser, LOGS_BESIDE_GENE_PREDICTOR_OUTPUT)

    # Vipsania standalone command (T555): the single-predictor strategy `vipsania` without the step around it
    vipsania_parser = subparsers.add_parser(
        "vipsania",
        help="Vipsania (Krieg and Stanke 2026, 1.1.0, model fh1kg88z of the clade Fungi; MIT code, weights of an unstated licence, run only as its own process in the "
        "funsuite-vipsania environment with the local weights `funsuite setup` installed): predict the protein-coding genes of ONE small genomic sequence (the same "
        "single-sequence guard as `funsuite gene-prediction`). The slowest predictor of Gene Prediction (about 1.5 minutes for a 60 kb sequence at 4 CPUs: from 20,000 bp up it is predicted at a chunk of "
        "200,000 bp whatever its length) and the hungriest in memory (about 3.4 to 4.8 GiB for a sequence of one chunk). Keeps Vipsania's own files under <output-dir>/raw/vipsania/ and writes every "
        "transcript it proposed as a candidate (candidates/vipsania.tsv, a normalised candidates/vipsania.gff3 and candidates/vipsania.run.json).",
    )
    _add_gene_prediction_input_options(vipsania_parser, check_input=False)
    _add_cpus_option(vipsania_parser, "Vipsania may use (OMP and TensorFlow thread pools; the output does not depend on it)")
    _add_timeout_option(vipsania_parser, "vipsania", "the Vipsania run")
    _add_log_dir_option(vipsania_parser, LOGS_BESIDE_GENE_PREDICTOR_OUTPUT)

    # Helixer standalone command (T556): the single-predictor strategy `helixer` without the step around it
    helixer_parser = subparsers.add_parser(
        "helixer",
        help="Helixer v0.3.7 + HelixerPost v0.3.0 (Holst et al. 2025, model fungi_v0.3_a_0100; GPL-3.0 programs run only as their own processes in the funsuite-helixer "
        "environment, CC-BY-4.0 model `funsuite setup` installed): predict the protein-coding genes of ONE small genomic sequence (the same single-sequence guard as "
        "`funsuite gene-prediction`). Always run with the local model file (--model-filepath; Helixer's --lineage would download models). The quickest predictor of Gene Prediction and "
        "the lowest in precision in benchmark v1. Keeps Helixer's own files under <output-dir>/raw/helixer/ and writes every transcript it proposed as a candidate "
        "(candidates/helixer.tsv, a normalised candidates/helixer.gff3 and candidates/helixer.run.json).",
    )
    _add_gene_prediction_input_options(helixer_parser, check_input=False)
    _add_cpus_option(helixer_parser, "Helixer may use (OMP and TensorFlow thread pools; the output does not depend on it)")
    _add_timeout_option(helixer_parser, "helixer", "the Helixer run")
    _add_log_dir_option(helixer_parser, LOGS_BESIDE_GENE_PREDICTOR_OUTPUT)

    # ANNEVO standalone command (T557): the single-predictor strategy `annevo` without the step around it
    annevo_parser = subparsers.add_parser(
        "annevo",
        help="ANNEVO v2.3.2 (Zhang et al. 2026, lineage Fungi; ANNEVO Non-Commercial License v1.0: academic institutions and non-profit organizations, non-commercial research only; run only as "
        "its own process in the funsuite-annevo environment with the files `funsuite setup` fetched from the pinned commit): predict the protein-coding genes of ONE small genomic sequence "
        "(the same single-sequence guard as `funsuite gene-prediction`). Refuses to run for a user who opted out (`funsuite setup --skip annevo`). Keeps ANNEVO's own files under "
        "<output-dir>/raw/annevo/ and writes every transcript it proposed as a candidate (candidates/annevo.tsv, a normalised candidates/annevo.gff3 and candidates/annevo.run.json).",
    )
    _add_gene_prediction_input_options(annevo_parser, check_input=False)
    _add_cpus_option(annevo_parser, "ANNEVO may use (its decoding processes, data-loading workers and library thread pools; the output does not depend on it)")
    _add_timeout_option(annevo_parser, "annevo", "the ANNEVO run")
    _add_log_dir_option(annevo_parser, LOGS_BESIDE_GENE_PREDICTOR_OUTPUT)

    # MetaEuk standalone command (T563): the protein search of Gene Prediction over the evidence database, without the step around it
    metaeuk_parser = subparsers.add_parser(
        "metaeuk",
        help="MetaEuk (Levy Karin et al. 2020, 7.bba0d80; GPL-3.0, run only as its own process in the funsuite-metaeuk environment): search ONE small genomic "
        "sequence (the same single-sequence guard as `funsuite gene-prediction`) against Gene Prediction's protein evidence (the light set and the OrthoDB v13.0 "
        "Pezizomycotina partition that `funsuite setup --tools gene_evidence` built) at MetaEuk's own default settings. Writes the OrthoDB proteins miniprot "
        "aligns (evidence/metaeuk_preselection.tsv), every hit (evidence/metaeuk_hits.tsv), MetaEuk's predictions as an EVidenceModeler protein-alignment track "
        "(evidence/metaeuk_protein_alignments.gff3), its own files under <output-dir>/raw/metaeuk/ and evidence/metaeuk.run.json. MetaEuk's models are "
        "evidence: no gene is kept and no lesion is called from them.",
    )
    _add_gene_prediction_input_options(metaeuk_parser, check_input=False)
    _add_cpus_option(metaeuk_parser, "MetaEuk may use (--threads; the output does not depend on it)")
    _add_timeout_option(metaeuk_parser, "metaeuk", "the MetaEuk search")
    _add_log_dir_option(metaeuk_parser, LOGS_BESIDE_GENE_PREDICTOR_OUTPUT)

    # miniprot standalone command (T558): the protein-to-genome alignment of Gene Prediction's evidence, without the step around it. It reads what `funsuite metaeuk` left in the same --output-dir.
    miniprot_parser = subparsers.add_parser(
        "miniprot",
        help="miniprot (Li 2023, 0.18-r281; MIT, run only as its own process in the funsuite-miniprot environment): align Gene Prediction's protein evidence to ONE small genomic sequence "
        "(the same single-sequence guard as `funsuite gene-prediction`) with splicing, frameshifts and in-frame stops: the light set in full and the OrthoDB proteins that "
        "`funsuite metaeuk` selected (read from evidence/metaeuk_preselection.tsv of the same --output-dir, which that command must have written; they are extracted from the "
        "partition `funsuite setup --tools orthodb_pezizomycotina` installed). Writes miniprot's own GFF3 under <output-dir>/raw/miniprot/, every alignment with its class "
        "(evidence/miniprot_alignments.tsv: intact, partial, lesion_called, lesion_unconfirmed), the flagged frameshifts and in-frame stops with the lesion calls (a call needs two "
        "references of different organisms within 10 nt: evidence/miniprot_lesions.tsv), the intact alignments as an EVidenceModeler protein-alignment track "
        "(evidence/miniprot_protein_alignments.gff3), candidates/miniprot.tsv and evidence/miniprot.run.json. The alignments are evidence: no gene is kept from them.",
    )
    _add_gene_prediction_input_options(miniprot_parser, check_input=False)
    _add_cpus_option(miniprot_parser, "miniprot may use (-t; the output does not depend on it)")
    _add_timeout_option(miniprot_parser, "miniprot", "the miniprot alignment")
    _add_log_dir_option(miniprot_parser, LOGS_BESIDE_GENE_PREDICTOR_OUTPUT)

    # BGC Mining (decision 30: the step commands are named by function, T251)
    mine_parser = subparsers.add_parser(
        "bgc-mining",
        help=f"{step_title(BGC_MINING)}: identify candidate BGCs across 6 mining tools and merge them by consensus consolidation.",
    )
    mine_parser.add_argument(
        "genome_folder",
        help="Folder containing either a GenBank/GBFF/GBK file, or one FASTA/FNA file and one GFF/GFF3 file.",
    )
    mine_parser.add_argument(
        "--from-gene-prediction",
        action="store_true",
        default=False,
        help="Read Gene Prediction's annotated GenBank, <output-dir>/<sample>/gene_prediction/<sample>.gbk, in place of the genome folder's own file "
        "(opt-in Gene Prediction: run `funsuite gene-prediction <genome_folder> --output-dir <output-dir>/<sample>/gene_prediction` first). The "
        "folder is the Gene Prediction input, one GenBank or FASTA file, and must still be the file Gene Prediction read: a missing, failed, edited or stale "
        "Gene Prediction output is refused before any tool runs, naming `funsuite gene-prediction`. The report records metadata.input_from_step. "
        "With it BiG-SCAPE is never run (recorded as skipped; naming bigscape in --tools is refused), and a Starship no detector called has no BGC "
        "(every gene is outside every BGC and BGC Annotate still annotates it). Without the flag nothing changes.",
    )
    mine_parser.add_argument(
        "--tools",
        default="antismash",
        help="Comma-separated BGC Mining tools to run ('antismash', 'fbgm', 'funbgcex', 'cassis', 'icsbgc', 'starfish', or 'all'). Default: antismash. InterProScan and SMIPS are no BGC Mining tools: BGC Annotate runs them on the proteins of the consolidated BGCs (funsuite bgc-annotate). Note: CoreFinder is an optional post-consolidation token classifier (enable via --run-corefinder or by including 'corefinder' in --tools).",
    )
    mine_parser.add_argument(
        "--output-dir", default="results", help="Root directory for the BGC Mining outputs."
    )
    mine_parser.add_argument(
        "--no-consolidate",
        action="store_true",
        default=False,
        help="Skip consensus merging / data consolidation step after mining tools finish.",
    )
    mine_parser.add_argument(
        "--run-corefinder",
        "--corefinder",
        dest="run_corefinder",
        action="store_true",
        default=False,
        help="Run optional post-consolidation CoreFinder analysis over consolidated BGCs: one cluster GenBank for each BGC a detector called (with or without --from-gene-prediction; "
        "with no BGC it does not run).",
    )
    mine_parser.add_argument(
        "--skip-corefinder",
        action="store_true",
        default=False,
        help="Skip post-consolidation CoreFinder analysis over consolidated BGCs (the default, unless --run-corefinder is given).",
    )
    mine_parser.add_argument(
        "--skip-bigscape",
        action="store_true",
        default=False,
        help="Skip pre-consolidation BiG-SCAPE 2 GCF clustering across candidate BGCs. With --from-gene-prediction BiG-SCAPE is never run "
        "(recorded as skipped, with the rule as its reason): the flag then changes nothing.",
    )
    mine_parser.add_argument(
        "--skip-mibig-blast",
        action="store_true",
        default=False,
        help="Skip pre-consolidation DIAMOND BLAST against MIBiG database across candidate BGCs.",
    )
    _add_sample_metadata_args(mine_parser)
    _add_consolidation_search_args(mine_parser)
    _add_captain_distance_option(mine_parser)
    _add_every_gene_option(mine_parser)
    _add_cpus_option(
        mine_parser,
        "given to every mining tool, the BiG-SCAPE and DIAMOND runs of the consolidation and CoreFinder",
    )
    mine_parser.add_argument(
        "--antismash-annotation-profile",
        choices=list(ANTISMASH_PROFILES),
        default=TOOL_DEFAULTS["antismash"]["annotation_profile"],
        help=(
            "Automated annotation profile for antiSMASH: 'full' (10 of the 13 analysis toggles of antiSMASH 8.0.4, "
            "all but the bacterial-only --cb-subclusters, --rre and --tfbs; CASSIS included with the MEME Suite "
            "4.11.2 of $FUNSUITE_MEME_DIR), 'comprehensive', 'standard' or "
            "'minimal'; every profile runs --hmmdetection-strictness relaxed. Default: %(default)s."
        ),
    )
    mine_parser.add_argument(
        "--antismash-fullhmmer",
        action="store_true",
        default=False,
        help=(
            "Run whole-genome Pfam HMMER scanning instead of cluster-limited scanning (comprehensive, "
            "standard, minimal; 'full' runs both)."
        ),
    )
    mine_parser.add_argument(
        "--antismash-no-clusterblast",
        action="store_true",
        default=False,
        help="Leave out antiSMASH's general ClusterBlast (--cb-general) from the profile.",
    )
    mine_parser.add_argument(
        "--cassis-anchor",
        action="append",
        dest="cassis_anchors",
        default=None,
        metavar="GENE_ID",
        help="CASSIS anchor gene ID (repeatable; comma-separated lists allowed). cassis.pl runs once per anchor and needs at least one.",
    )
    mine_parser.add_argument(
        "--cassis-anchors-file",
        default=None,
        help="Text file with one CASSIS anchor gene ID per line (first column of a TSV/CSV; '#' lines are comments).",
    )
    mine_parser.add_argument(
        "--cassis-gap-length",
        type=int,
        default=CASSIS_DEFAULT_GAP_LENGTH,
        help="cassis.pl --gap-length: promoters without binding sites allowed in a row inside a cluster, 0-5 (upstream default: 2).",
    )
    mine_parser.add_argument(
        "--cassis-frequency",
        type=int,
        default=CASSIS_DEFAULT_FREQUENCY,
        help="cassis.pl --frequency: skip motifs with binding sites in more than this percentage of all promoters, 1-99 (upstream default: 14).",
    )
    mine_parser.add_argument(
        "--cassis-max-frequency",
        type=float,
        default=None,
        help="Legacy fraction spelling of --cassis-frequency (0.14 = 14 percent); converted to the upstream integer percentage and wins when given.",
    )
    mine_parser.add_argument(
        "--cassis-meme-evalue",
        type=float,
        default=CASSIS_DEFAULT_MEME_EVALUE,
        help="cassis.pl --meme: MEME motif E-value cut-off (upstream default: 1.0e+005).",
    )
    mine_parser.add_argument(
        "--cassis-fimo-pvalue",
        type=float,
        default=CASSIS_DEFAULT_FIMO_PVALUE,
        help="cassis.pl --fimo: FIMO binding-site p-value cut-off (upstream default: 0.00006).",
    )
    mine_parser.add_argument(
        "--cassis-meme-bin-dir",
        default=None,
        help="Directory holding the MEME Suite binaries (bin/ of the funsuite-meme env, workflow/envs/meme.yaml) when meme/fimo are not on PATH; used by cassis, by the icsbgc boundary calling and by antiSMASH's CASSIS (profile 'full'). Default: $FUNSUITE_MEME_DIR.",
    )
    mine_parser.add_argument(
        "--icsbgc-evalue",
        type=float,
        default=TOOL_DEFAULTS["icsbgc"]["evalue"],
        help="icsbgc: E-value threshold for the PF05141 HMM search, as 'funsuite icsbgc --evalue' (default: %(default)s).",
    )
    mine_parser.add_argument(
        "--icsbgc-skip-cassis",
        action="store_true",
        help="icsbgc: do not run cassis.pl per PF05141 anchor; emit anchor-only loci with boundary_method=not_computed (perl, the CASSIS clone and MEME/FIMO are then not required).",
    )
    mine_parser.add_argument(
        "--starfish-sketch-merge-bp",
        type=int,
        default=STARFISH_DEFAULT_SKETCH_MERGE_BP,
        help=f"starfish sketch -m: candidate captains closer than this many bp form one neighbourhood (default: {STARFISH_DEFAULT_SKETCH_MERGE_BP}, the upstream tutorial value). A neighbourhood is not an element boundary; starfish uses --cpus threads.",
    )
    mine_parser.add_argument(
        "--pred-score-top-ratio",
        type=float,
        default=TOOL_DEFAULTS["fbgm"]["pred_score_top_ratio"],
        help="f-BGM top ratio threshold (default: %(default)s).",
    )
    mine_parser.add_argument(
        "--pred-score-threshold",
        type=float,
        default=TOOL_DEFAULTS["fbgm"]["pred_score_threshold"],
        help="f-BGM prediction threshold; takes precedence over the top ratio (default: %(default)s).",
    )
    mine_parser.add_argument(
        "--n-submodel",
        type=int,
        default=TOOL_DEFAULTS["fbgm"]["n_submodel"],
        help="f-BGM submodel count (default: %(default)s).",
    )
    mine_parser.add_argument(
        "--funbgcex-mode",
        default=TOOL_DEFAULTS["funbgcex"]["mode"],
        help="FunBGCeX mode: all, ripps, target, pfam, sre, human (default: %(default)s).",
    )
    mine_parser.add_argument(
        "--funbgcex-fasta",
        help="FunBGCeX target protein FASTA file (target mode; it must exist, checked before any tool runs).",
    )
    mine_parser.add_argument(
        "--funbgcex-pfam",
        help=(
            "FunBGCeX protein family name (pfam mode): one of the NAME lines of the funbgcex "
            "package's fungalSM.hmm, e.g. PKS_KS (case-sensitive); any other name is refused "
            "before any tool runs, with the closest names."
        ),
    )
    mine_parser.add_argument(
        "--funbgcex-gap",
        type=int,
        default=TOOL_DEFAULTS["funbgcex"]["gap"],
        help="FunBGCeX max allowed gap between adjacent genes (default: %(default)s).",
    )
    mine_parser.add_argument(
        "--funbgcex-bgc-gap",
        type=int,
        default=TOOL_DEFAULTS["funbgcex"]["bgc_gap"],
        help="FunBGCeX max allowed gap with weak correlation (default: %(default)s).",
    )
    mine_parser.add_argument(
        "--funbgcex-min-length",
        type=int,
        default=TOOL_DEFAULTS["funbgcex"]["min_length"],
        help="FunBGCeX min protein length (default: %(default)s).",
    )
    mine_parser.add_argument(
        "--funbgcex-num-checked",
        type=int,
        default=TOOL_DEFAULTS["funbgcex"]["num_checked"],
        help="FunBGCeX number of genes checked around core (default: %(default)s).",
    )
    mine_parser.add_argument(
        "--funbgcex-min-identity",
        type=int,
        default=TOOL_DEFAULTS["funbgcex"]["min_identity"],
        help="FunBGCeX min identity for duplication (default: %(default)s).",
    )
    mine_parser.add_argument(
        "--funbgcex-additional-genes",
        type=int,
        default=TOOL_DEFAULTS["funbgcex"]["additional_genes"],
        help="FunBGCeX additional genes outside BGC (default: %(default)s).",
    )
    mine_parser.add_argument(
        "--funbgcex-no-core",
        action="store_true",
        help="FunBGCeX extract BGCs without core enzyme.",
    )
    mine_parser.add_argument(
        "--funbgcex-no-usty",
        action="store_true",
        help="FunBGCeX extract RiPPs without UstY homologue.",
    )
    mine_parser.add_argument(
        "--funbgcex-no-kexb",
        action="store_true",
        help="FunBGCeX extract RiPPs without KexB cleavage.",
    )
    # No --funbgcex-workers (T74): upstream always runs with -w 1, see run_funbgcex.
    mine_parser.add_argument(
        "--funbgcex-script", help="Custom path to funbgcex executable or main.py."
    )
    mine_parser.add_argument(
        "--corefinder-script", help="Custom path to BGC-Finder/CoreFinder main.py."
    )
    mine_parser.add_argument(
        "--corefinder-model-dir",
        help="Custom path to CoreFinder pre-trained model directory.",
    )
    _add_log_dir_option(mine_parser, LOGS_BESIDE_MINING)

    # Dedicated tool commands for maximum isolation & replaceability
    antismash_parser = subparsers.add_parser(
        "antismash", help=f"{step_title(BGC_MINING)}, Tool: identify BGCs with antiSMASH."
    )
    antismash_parser.add_argument(
        "genome_folder", help="Folder containing genome sequences."
    )
    antismash_parser.add_argument(
        "--output-dir",
        default="results",
        help="Directory for antiSMASH output.",
    )
    _add_cpus_option(antismash_parser, "passed to antiSMASH (--cpus)")
    antismash_parser.add_argument(
        "--annotation-profile",
        choices=list(ANTISMASH_PROFILES),
        default=TOOL_DEFAULTS["antismash"]["annotation_profile"],
        help=(
            "Automated annotation depth: 'full' (10 of the 13 analysis toggles of antiSMASH 8.0.4: --cb-general "
            "--cb-knownclusters --cc-mibig --asf --clusterhmmer --fullhmmer --tigrfam --pfam2go --smcog-trees "
            "--cassis, CASSIS with the MEME Suite 4.11.2 of $FUNSUITE_MEME_DIR; the bacterial-only "
            "--cb-subclusters, --rre and --tfbs are left out), "
            "'comprehensive' (8 toggles: full without --fullhmmer and --cassis), 'standard' "
            "(comprehensive without the general 4.7 GB clusterblast), or 'minimal' (detection only). No profile "
            "passes a bacterial-only toggle, and every profile runs --hmmdetection-strictness relaxed. "
            "Default: %(default)s."
        ),
    )
    antismash_parser.add_argument(
        "--fullhmmer",
        action="store_true",
        default=False,
        help=(
            "Run whole-genome Pfam HMMER scanning instead of cluster-limited scanning (comprehensive, "
            "standard, minimal; 'full' runs both)."
        ),
    )
    antismash_parser.add_argument(
        "--no-clusterblast",
        dest="clusterblast",
        action="store_false",
        default=True,
        help="Leave out the general ClusterBlast against the 4.7 GB antiSMASH database (--cb-general).",
    )
    antismash_parser.add_argument(
        "--no-smcog-trees",
        dest="smcog_trees",
        action="store_false",
        default=True,
        help="Leave out smCOG phylogenetic tree inference (--smcog-trees).",
    )
    _add_log_dir_option(antismash_parser, LOGS_BESIDE_MINING)

    fbgm_parser = subparsers.add_parser(
        "fbgm", help=f"{step_title(BGC_MINING)}, Tool: identify BGCs with f-BGM (deep learning)."
    )
    fbgm_parser.add_argument(
        "genome_folder", help="Folder containing genome sequences."
    )
    fbgm_parser.add_argument(
        "--output-dir", default="results", help="Directory for f-BGM output."
    )
    fbgm_parser.add_argument("--fbgm-script", help="Path to f-bgm.py script.")
    fbgm_parser.add_argument(
        "--pred-score-top-ratio",
        type=float,
        default=TOOL_DEFAULTS["fbgm"]["pred_score_top_ratio"],
        help="Top ratio threshold for putative BGCs (default: %(default)s).",
    )
    fbgm_parser.add_argument(
        "--pred-score-threshold",
        type=float,
        default=TOOL_DEFAULTS["fbgm"]["pred_score_threshold"],
        help="Score threshold for putative BGCs; takes precedence over the top ratio (default: %(default)s).",
    )
    fbgm_parser.add_argument(
        "--n-submodel",
        type=int,
        default=TOOL_DEFAULTS["fbgm"]["n_submodel"],
        help="Submodel number for prediction, 1-16 (default: %(default)s).",
    )
    _add_cpus_option(fbgm_parser, "for f-BGM's HMMER and AUGUSTUS steps (--n_thread_hmmer / --n_thread_augustus)")
    _add_log_dir_option(fbgm_parser, _logs_beside_tool_sample("fbgm"))

    bootstrap_fbgm_parser = subparsers.add_parser(
        "bootstrap-fbgm",
        help="Download f-BGM source and Figshare model files into third_party/fbgm.",
    )
    bootstrap_fbgm_parser.add_argument(
        "--assets-dir", help="Directory for f-BGM managed assets."
    )
    bootstrap_fbgm_parser.add_argument(
        "--no-models", action="store_true", help="Skip downloading Figshare models."
    )
    _add_log_dir_option(bootstrap_fbgm_parser, LOGS_IN_CWD)

    funbgcex_parser = subparsers.add_parser(
        "funbgcex",
        help=f"{step_title(BGC_MINING)}, Tool: identify BGCs with FunBGCeX (manually curated fungal BGC database).",
    )
    funbgcex_parser.add_argument(
        "genome_folder", help="Folder containing genome sequences (GenBank format)."
    )
    funbgcex_parser.add_argument(
        "--output-dir",
        default="results",
        help="Directory for FunBGCeX output.",
    )
    funbgcex_parser.add_argument(
        "-m",
        "--mode",
        default=TOOL_DEFAULTS["funbgcex"]["mode"],
        help="Search mode: all, ripps, target, pfam, sre, human (default: %(default)s).",
    )
    funbgcex_parser.add_argument(
        "-f", "--fasta", help="FASTA query file for target mode (it must exist, checked before the run)."
    )
    funbgcex_parser.add_argument(
        "-p",
        "--pfam",
        help=(
            "Protein family name for pfam mode: one of the NAME lines of the funbgcex package's "
            "fungalSM.hmm, e.g. PKS_KS (case-sensitive); any other name is refused before the run, "
            "with the closest names."
        ),
    )
    funbgcex_parser.add_argument(
        "-g",
        "--gap",
        type=int,
        default=TOOL_DEFAULTS["funbgcex"]["gap"],
        help="Max gap between adjacent genes in cluster (bp) (default: %(default)s).",
    )
    funbgcex_parser.add_argument(
        "-bg",
        "--bgc-gap",
        type=int,
        default=TOOL_DEFAULTS["funbgcex"]["bgc_gap"],
        help="Max gap with weak correlation (bp) (default: %(default)s).",
    )
    funbgcex_parser.add_argument(
        "-ml",
        "--min-length",
        type=int,
        default=TOOL_DEFAULTS["funbgcex"]["min_length"],
        help="Min protein length considered (default: %(default)s).",
    )
    funbgcex_parser.add_argument(
        "-n",
        "--num-checked",
        type=int,
        default=TOOL_DEFAULTS["funbgcex"]["num_checked"],
        help="Number of genes checked around core (default: %(default)s).",
    )
    funbgcex_parser.add_argument(
        "-mi",
        "--min-identity",
        type=int,
        default=TOOL_DEFAULTS["funbgcex"]["min_identity"],
        help="Min identity for duplication (percentage) (default: %(default)s).",
    )
    funbgcex_parser.add_argument(
        "-ag",
        "--additional-genes",
        type=int,
        default=TOOL_DEFAULTS["funbgcex"]["additional_genes"],
        help="Additional genes outside predicted BGC (default: %(default)s).",
    )
    funbgcex_parser.add_argument(
        "--no-core", action="store_true", help="Extract BGCs without core enzyme."
    )
    funbgcex_parser.add_argument(
        "--no-usty", action="store_true", help="Extract RiPPs without UstY."
    )
    funbgcex_parser.add_argument(
        "--no-kexb", action="store_true", help="Extract RiPPs without KexB cleavage."
    )
    # No -w/--workers (T74): one GenBank file is staged, and upstream 1.0.1 drops a genome
    # whose analysis raises when -w > 1, so run_funbgcex always passes -w 1.
    funbgcex_parser.add_argument(
        "--funbgcex-script", help="Custom path to funbgcex executable or main.py."
    )
    funbgcex_parser.add_argument(
        "--no-csv",
        action="store_true",
        help="Do not include analysis CSV files in output.",
    )
    _add_log_dir_option(funbgcex_parser, _logs_beside_tool_sample("funbgcex"))
    # No bootstrap-funbgcex (T74): FunBGCeX has nothing to download (its databases ship in
    # the pinned wheel); `funsuite setup --tools funbgcex` creates its environment.

    icsbgc_parser = subparsers.add_parser(
        "icsbgc",
        help=(
            f"{step_title(BGC_MINING)}: scan for isocyanide synthase (ICS) anchor genes (PF05141, pyhmmer) and "
            "delimit each with the upstream cassis.pl (MEME/FIMO), as Fungal_ICSBGCs does: "
            "--meme 1.0e+005 --fimo 0.00006 --frequency 14 --gap-length 2, one run per anchor "
            "in results/<sample>/icsbgc/boundaries/."
        ),
    )
    icsbgc_parser.add_argument(
        "genome_folder",
        help="Folder containing either a GenBank/GBFF/GBK file, or one FASTA/FNA file and one GFF/GFF3 file.",
    )
    icsbgc_parser.add_argument(
        "--output-dir", default="results", help="Directory for ICS BGC output."
    )
    icsbgc_parser.add_argument(
        "--evalue",
        type=float,
        default=TOOL_DEFAULTS["icsbgc"]["evalue"],
        help="E-value threshold for PF05141 HMM search (default: %(default)s).",
    )
    icsbgc_parser.add_argument(
        "--skip-cassis",
        action="store_true",
        help=(
            "Do not run cassis.pl: emit anchor-only loci with boundary_method=not_computed "
            "(perl, the CASSIS clone and MEME/FIMO are then not required)."
        ),
    )
    _add_cpus_option(icsbgc_parser, "for cassis.pl --num-cpus: parallel MEME/FIMO processes per anchor")
    icsbgc_parser.add_argument(
        "--antismash-dir",
        default=None,
        help=(
            "The sample's antiSMASH output directory (<output-dir>/<sample>/antismash, with its JSON report). CASSIS runs once per anchor gene: an anchor that is a core gene of an antiSMASH run with --cassis (profile 'full') was already delimited by antiSMASH's own CASSIS, so cassis.pl skips it and records why; its locus takes antiSMASH's CASSIS borders (boundary_method upstream:antismash-cassis@<version>), a recorded deviation from Fungal_ICSBGCs. Not read with --skip-cassis. 'funsuite bgc-mining', the Snakemake rule and a web job name it themselves when antiSMASH is part of the run. Default: none (cassis.pl delimits every anchor)."
        ),
    )
    icsbgc_parser.add_argument(
        "--standalone-cassis-dir",
        default=None,
        help=(
            "The sample's standalone CASSIS output directory (<output-dir>/<sample>/cassis, written by 'funsuite cassis' on the same genome). CASSIS runs once per anchor gene: an anchor that run already gave to cassis.pl, with the same cut-offs (icsbgc's are cassis.pl's defaults), is not run again; its locus is read from that run's <anchor>_all_predictions.csv and the skip is recorded (skipped_anchors, reason delimited_by_standalone_cassis). A named directory without a finished run is an error. Not read with --skip-cassis. 'funsuite bgc-mining', the Snakemake rule and a web job name it themselves when CASSIS is part of the run. Default: none."
        ),
    )
    icsbgc_parser.add_argument(
        "--meme-bin-dir",
        default=None,
        help="Directory holding the MEME Suite binaries (bin/ of the funsuite-meme env, workflow/envs/meme.yaml) when meme/fimo are not on PATH. Default: $FUNSUITE_MEME_DIR.",
    )
    _add_log_dir_option(icsbgc_parser, _logs_beside_tool_sample("icsbgc"))

    bootstrap_ics_parser = subparsers.add_parser(
        "bootstrap-icsbgc",
        help="Configure PF05141 HMM and biosynthetic domain assets for the ICS BGC miner.",
    )
    bootstrap_ics_parser.add_argument(
        "--assets-dir", help="Directory for ICS BGC managed assets."
    )
    _add_log_dir_option(bootstrap_ics_parser, LOGS_IN_CWD)

    cassis_parser = subparsers.add_parser(
        "cassis",
        help=f"{step_title(BGC_MINING)}: promoter-motif BGC borders around anchor genes with the upstream cassis.pl (MEME/FIMO), run once per anchor (--anchor, --anchors-file, --anchors-from-smips); borders come only from cassis.pl, read by the consolidation parser.",
    )
    cassis_parser.add_argument(
        "genome_folder",
        help="Folder containing either a GenBank file (.gbff/.gbk), or FASTA (.fna) and GFF (.gff3) files.",
    )
    cassis_parser.add_argument(
        "--output-dir", default="results", help="Directory for CASSIS output (results/<sample>/cassis/)."
    )
    cassis_parser.add_argument(
        "--anchor",
        action="append",
        dest="anchors",
        default=None,
        metavar="GENE_ID",
        help="Anchor gene ID as in the genome annotation (locus_tag / gene); repeatable, comma-separated lists allowed. At least one anchor (or --anchors-file) is required: cassis.pl has no genome-wide mode.",
    )
    cassis_parser.add_argument(
        "--anchors-file",
        default=None,
        help="Text file with one anchor gene ID per line (first column of a TSV/CSV; '#' lines are comments).",
    )
    cassis_parser.add_argument(
        "--anchors-from-smips",
        action="store_true",
        help="Also take the anchors a standalone 'funsuite smips' run listed for this sample (<output-dir>/<sample>/smips/<sample>_smips_anchors.txt); run it first. SMIPS is no BGC Mining tool.",
    )
    cassis_parser.add_argument(
        "--gap-length",
        type=int,
        default=CASSIS_DEFAULT_GAP_LENGTH,
        help="cassis.pl --gap-length: promoters without binding sites allowed in a row inside a cluster, 0-5 (upstream default: 2).",
    )
    cassis_parser.add_argument(
        "--frequency",
        type=int,
        default=CASSIS_DEFAULT_FREQUENCY,
        help="cassis.pl --frequency: skip motifs with binding sites in more than this percentage of all promoters, 1-99 (upstream default: 14).",
    )
    cassis_parser.add_argument(
        "--max-frequency",
        type=float,
        default=None,
        help="Legacy fraction spelling of --frequency (0.14 = 14 percent); converted to the upstream integer percentage and wins when given.",
    )
    cassis_parser.add_argument(
        "--meme-evalue",
        type=float,
        default=CASSIS_DEFAULT_MEME_EVALUE,
        help="cassis.pl --meme: MEME motif E-value cut-off (upstream default: 1.0e+005).",
    )
    cassis_parser.add_argument(
        "--fimo-pvalue",
        type=float,
        default=CASSIS_DEFAULT_FIMO_PVALUE,
        help="cassis.pl --fimo: FIMO binding-site p-value cut-off (upstream default: 0.00006).",
    )
    _add_cpus_option(
        cassis_parser,
        "for cassis.pl --num-cpus: parallel MEME/FIMO processes (about 40 min per anchor with 2 CPUs upstream)",
    )
    cassis_parser.add_argument(
        "--antismash-dir",
        default=None,
        help="The sample's antiSMASH output directory (<output-dir>/<sample>/antismash, with its JSON report). CASSIS runs once per anchor gene: an anchor that is a core gene of an antiSMASH run with --cassis (profile 'full') was already delimited by antiSMASH's own CASSIS, so cassis.pl skips it and records why in <sample>_cassis_runs.json (skipped_anchors). 'funsuite bgc-mining', the Snakemake rule and a web job name it themselves when antiSMASH is part of the run. Default: none (cassis.pl delimits every anchor).",
    )
    cassis_parser.add_argument(
        "--meme-bin-dir",
        default=None,
        help="Directory holding the MEME Suite binaries (bin/ of the funsuite-meme env, workflow/envs/meme.yaml) when meme/fimo are not on PATH. Default: $FUNSUITE_MEME_DIR.",
    )
    _add_log_dir_option(cassis_parser, _logs_beside_tool_sample("cassis"))

    bootstrap_cassis_parser = subparsers.add_parser(
        "bootstrap-cassis",
        help="Clone the upstream CASSIS & SMIPS repositories (cassis.pl / smips.pl) into third_party/ (or FUNSUITE_CASSIS_CLONE_DIR / FUNSUITE_SMIPS_CLONE_DIR).",
    )
    _add_log_dir_option(bootstrap_cassis_parser, LOGS_IN_CWD)

    smips_parser = subparsers.add_parser(
        "smips",
        help="Standalone: secondary metabolite anchor genes (PKS, NRPS, DMATS, hybrids) of a genome with the upstream smips.pl on InterProScan 6 output: the run of 'funsuite interproscan' on the genome (--interproscan-run), a TSV computed elsewhere (--interproscan-tsv), or InterProScan run here on SMIPS's five members (funsuite-smips env: Nextflow + a container engine). In the pipeline SMIPS runs in BGC Annotate on the InterProScan run of the BGC proteins and adds no BGC.",
    )
    smips_parser.add_argument(
        "genome_folder",
        help="Folder containing either a GenBank file (.gbff/.gbk), or FASTA (.fna) and GFF (.gff3) files.",
    )
    smips_parser.add_argument(
        "--output-dir", default="results", help="Directory for SMIPS output."
    )
    smips_parser.add_argument(
        "--interproscan",
        default=None,
        help="InterProScan 6 install directory made by 'funsuite setup' (holding pipeline/, data/ and funsuite_install.json). Default: $FUNSUITE_INTERPROSCAN_DIR, else third_party/interproscan-6.0.3.0.",
    )
    smips_parser.add_argument(
        "--interproscan-tsv",
        default=None,
        help="InterProScan TSV computed elsewhere for this genome's proteins (IDs = locus tags, e.g. from proteins.fasta of a previous run); skips the InterProScan step.",
    )
    smips_parser.add_argument(
        "--interproscan-run",
        action="store_true",
        help="Read the InterProScan run of this sample's genome (<output-dir>/<sample>/interproscan/, written by 'funsuite interproscan' for the same --output-dir) instead of running InterProScan: the rows of the --applications members for this genome's proteins. The run must have finished on this genome's proteome with those members.",
    )
    smips_parser.add_argument(
        "--applications",
        default=",".join(SMIPS_APPLICATIONS),
        help="Comma-separated InterProScan member databases smips.pl reads (InterProScan 5 spellings are accepted): the --applications of the run made here, or the members whose rows are read from --interproscan-run. Default: the smips.pl set, %(default)s; 'funsuite setup --tools interproscan' installs every free member, and a member it did not install is refused.",
    )
    smips_parser.add_argument(
        "--precalc-lookup",
        action="store_true",
        help="Allow InterProScan's online Matches API lookup of precalculated matches (default: off, --no-matches-api, fully local).",
    )
    _add_cpus_option(smips_parser, "for InterProScan: the most tasks run in parallel (--max-workers)")
    _add_log_dir_option(smips_parser, _logs_beside_tool_sample("smips"))

    interproscan_parser = subparsers.add_parser(
        "interproscan",
        help="Standalone: InterProScan 6.0.3.0 once over every protein of a genome: the installed member set (every free member, plus SignalP 6 and Phobius when your licensed copies are installed), GO terms and pathways, JSON and TSV in <output-dir>/<sample>/interproscan/; 'funsuite smips --interproscan-run' can read it. In the pipeline BGC Annotate runs InterProScan on the proteins of the consolidated BGCs only. Needs the install of 'funsuite setup --tools interproscan', Nextflow (funsuite-smips env) and the container engine it pulled the images with (or, for a native install on Linux x86_64, the member-tool conda environments: no DeepTMHMM2 there, so name --applications without it); nothing is downloaded.",
    )
    interproscan_parser.add_argument(
        "genome_folder",
        help="Folder containing either a GenBank file (.gbff/.gbk), or FASTA (.fna) and GFF (.gff3) files.",
    )
    interproscan_parser.add_argument(
        "--output-dir", default="results", help="Root directory of the results (<output-dir>/<sample>/interproscan/)."
    )
    interproscan_parser.add_argument(
        "--applications",
        default=None,
        help="Comma-separated members to run (default: every member 'funsuite setup' installed). A member the install lacks is refused.",
    )
    interproscan_parser.add_argument(
        "--skip-deep-learning",
        action="store_true",
        help="Leave out the deep-learning members (DeepTMHMM2 and SignalP 6; FunSuite does not run TMbed), which take hours per thousand proteins on a CPU (docs/bgc_mining.md 2.1.2). The run records them as not run.",
    )
    interproscan_parser.add_argument(
        "--precalc-lookup",
        action="store_true",
        help="Allow InterProScan's online Matches API lookup of precalculated matches (default: off, --no-matches-api, fully local).",
    )
    interproscan_parser.add_argument(
        "--install-dir",
        default=None,
        help="InterProScan 6 install directory made by 'funsuite setup' (holding pipeline/, data/ and funsuite_install.json). Default: $FUNSUITE_INTERPROSCAN_DIR, else third_party/interproscan-6.0.3.0.",
    )
    _add_cpus_option(interproscan_parser, "for InterProScan: the threads of each task (--cpus) and the CPUs its tasks share (--max-workers)")
    _add_log_dir_option(interproscan_parser, _logs_beside_tool_sample("interproscan"))

    starfish_parser = subparsers.add_parser(
        "starfish",
        help=f"{step_title(BGC_MINING)}: candidate Starship captains (YR genes), their family and sketch neighbourhoods in one genome with the upstream starfish Gene Finder chain (annotate -> consolidate -> sketch + family hmmsearch); no element boundaries.",
    )
    starfish_parser.add_argument(
        "genome_folder",
        help="Folder holding one genome: a GenBank file (.gbk/.gbff), or one FASTA (.fna/.fa/.fasta) with an optional GFF3 (.gff3/.gff) of its gene models. More than one assembly is refused.",
    )
    starfish_parser.add_argument(
        "--output-dir",
        default="results",
        help="Root output directory; starfish writes to <output-dir>/<sample>/starfish/.",
    )
    _add_cpus_option(
        starfish_parser,
        "for starfish annotate (-T) and the family hmmsearch (--cpu)",
        "--threads",
        "--cpus",
        dest="threads",
    )
    starfish_parser.add_argument(
        "--sketch-merge-bp",
        type=int,
        default=STARFISH_DEFAULT_SKETCH_MERGE_BP,
        help=f"starfish sketch -m: candidate captains closer than this many bp form one neighbourhood (default: {STARFISH_DEFAULT_SKETCH_MERGE_BP}, the upstream tutorial value). A neighbourhood is not an element boundary.",
    )
    _add_log_dir_option(starfish_parser, _logs_beside_tool_sample("starfish"))

    bootstrap_starfish_parser = subparsers.add_parser(
        "bootstrap-starfish",
        help="Install the starfish db/ assets (YR profile HMMs and references) and clone the upstream repository; the starfish binaries come from the egluckthaler::starfish conda package or its container.",
    )
    bootstrap_starfish_parser.add_argument(
        "--assets-dir",
        help="Directory for the starfish db/ assets (default: $FUNSUITE_STARFISH_DIR, else ~/.funsuite/starfish). "
        "The upstream clone they are copied from goes to third_party/starfish, or $FUNSUITE_STARFISH_CLONE_DIR.",
    )
    _add_log_dir_option(bootstrap_starfish_parser, LOGS_IN_CWD)

    corefinder_parser = subparsers.add_parser(
        "corefinder", help=f"{step_title(BGC_MINING)}, Tool: annotate BGC regions with CoreFinder."
    )
    corefinder_parser.add_argument(
        "input_path", help="antiSMASH result directory or a GenBank region file."
    )
    corefinder_parser.add_argument(
        "--output-dir",
        default="results",
        help="Directory for CoreFinder output.",
    )
    corefinder_parser.add_argument(
        "--corefinder-script", help="Path to BGC-Finder's main.py entry point."
    )
    corefinder_parser.add_argument(
        "--model-dir", help="Path to the downloaded CoreFinder model directory."
    )
    _add_log_dir_option(corefinder_parser, _logs_beside_tool_sample("corefinder", "input_path"))

    bootstrap_cf_parser = subparsers.add_parser(
        "bootstrap-corefinder",
        help="Pre-download CoreFinder source code and model into third_party/corefinder.",
    )
    _add_log_dir_option(bootstrap_cf_parser, LOGS_IN_CWD)

    consolidate_parser = subparsers.add_parser(
        "mine-consolidate",
        aliases=["consolidate"],
        help=f"{step_title(BGC_MINING)}: Consolidate heterogeneous BGC predictions into a unified consensus JSON database.",
    )
    consolidate_parser.add_argument(
        "sample_dir",
        help="Path to sample results directory containing tool outputs (e.g. results/NC_007194.1).",
    )
    consolidate_parser.add_argument(
        "--output-dir",
        default=None,
        help="Output directory for consolidated reports (defaults to <sample_dir>/consolidated).",
    )
    consolidate_parser.add_argument(
        "--assembly",
        default=None,
        help="Path to primary GenBank assembly file, or genome directory containing GBK or FASTA+GFF3.",
    )
    consolidate_parser.add_argument(
        "--fasta",
        default=None,
        help="Path to genome FASTA file (used with --gff when GenBank is absent).",
    )
    consolidate_parser.add_argument(
        "--gff",
        default=None,
        help="Path to genome GFF/GFF3 file (used with --fasta when GenBank is absent).",
    )
    consolidate_parser.add_argument(
        "--from-gene-prediction",
        action="store_true",
        default=False,
        help="The assembly is Gene Prediction's annotated GenBank, <sample_dir>/gene_prediction/<sample>.gbk (opt-in Gene Prediction), read by name and "
        "refused when it is missing, failed or not the file Gene Prediction wrote; the report records metadata.input_from_step. Not with "
        "--assembly, --fasta or --gff. With it BiG-SCAPE is never run (recorded as skipped, with the rule as its reason). "
        "The Snakemake bgc_consolidation rule passes it when gene_prediction.enabled is true.",
    )
    consolidate_parser.add_argument(
        "--sample-input",
        default=None,
        metavar="PATH",
        help="With --from-gene-prediction: the sample's own input (the folder with one sequence file, or the file) Gene Prediction read; its sha256 "
        "must equal the one Gene Prediction's report recorded, else Gene Prediction's output is stale and refused. Without it the report records that the "
        "input was not compared.",
    )
    consolidate_parser.add_argument(
        "--min-overlap-bp",
        type=int,
        default=TOOL_DEFAULTS["consolidation"]["min_overlap_bp"],
        help="Minimum base-pair overlap to cluster predictions (default: %(default)s).",
    )
    consolidate_parser.add_argument(
        "--min-overlap-fraction",
        type=float,
        default=TOOL_DEFAULTS["consolidation"]["min_overlap_fraction"],
        help="Minimum reciprocal overlap fraction to cluster predictions (default: %(default)s).",
    )
    consolidate_parser.add_argument(
        "--run-corefinder",
        "--corefinder",
        dest="run_corefinder",
        action="store_true",
        default=False,
        help="Run optional post-consolidation CoreFinder analysis over consolidated BGCs: one cluster GenBank for each BGC a detector called (with or without --from-gene-prediction; "
        "with no BGC it does not run).",
    )
    consolidate_parser.add_argument(
        "--skip-corefinder",
        action="store_true",
        default=False,
        help="Skip post-consolidation CoreFinder analysis over consolidated BGCs (the default, unless --run-corefinder is given).",
    )
    consolidate_parser.add_argument(
        "--skip-bigscape",
        action="store_true",
        default=False,
        help="Skip pre-consolidation BiG-SCAPE 2 GCF clustering across candidate BGCs. With --from-gene-prediction BiG-SCAPE is never run "
        "(recorded as skipped, with the rule as its reason): the flag then changes nothing.",
    )
    consolidate_parser.add_argument(
        "--skip-mibig-blast",
        action="store_true",
        default=False,
        help="Skip pre-consolidation DIAMOND BLAST against MIBiG database across candidate BGCs.",
    )
    consolidate_parser.add_argument(
        "--only",
        default=None,
        metavar="DIR[,DIR...]",
        help=(
            "Read the tool predictions only from these directories of sample_dir (names or paths "
            "relative to it, e.g. antismash,funbgcex); every other directory of sample_dir is left "
            "unread. The Snakemake bgc_consolidation rule passes the directories it declares, so a "
            "tool that is no longer active but whose directory an earlier run left on disk is not "
            "read as a current result. Directories of other steps and of consolidation itself "
            "(consolidated/, corefinder/, ...) are never read as predictions, named or not. A named "
            "directory that does not exist is an error. The names are recorded as metadata.only of "
            "the report. Default: every tool directory of sample_dir."
        ),
    )
    consolidate_parser.add_argument(
        "--asked-tools",
        default=None,
        metavar="TOOL[,TOOL...]",
        help=(
            "The BGC Mining tools the run asked for, as tokens (antismash,fbgm,funbgcex,icsbgc,cassis,starfish). A tool listed that left "
            "no output makes the step degraded. The Snakemake bgc_consolidation rule passes tools.bgc_mining. Default: none named "
            "(the tools detected are listed, by their display names, and no tool is said to be missing)."
        ),
    )
    _add_cpus_option(
        consolidate_parser,
        "for the BiG-SCAPE run (--cores), the DIAMOND search (--threads) and CoreFinder made inside the consolidation",
    )
    _add_sample_metadata_args(consolidate_parser)
    _add_consolidation_search_args(consolidate_parser)
    _add_captain_distance_option(consolidate_parser)
    _add_every_gene_option(consolidate_parser)
    _add_log_dir_option(consolidate_parser, _logs_beside_argument("sample_dir"))

    view_parser = subparsers.add_parser(
        "view",
        aliases=["serve", "server"],
        help="Launch interactive FunSuite-BGC-NP client-server platform with REST API and web UI.",
    )
    view_parser.add_argument(
        "results_path",
        nargs="?",
        default="results",
        help="Path to sample results directory, consolidated directory, or fungi_bgc_consolidated.json.",
    )
    view_parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Port for local web server and REST API (default: 8080).",
    )
    view_parser.add_argument(
        "--host",
        default="127.0.0.1",
        help=(
            "Address to bind the server (default: 127.0.0.1, this machine only). The server has "
            "no authentication: 0.0.0.0 or a network address lets every client that reaches the "
            "port upload files and start runs. The Home page's 'Open a results folder' (a path on "
            "this machine) is refused on any other address than a loopback one."
        ),
    )
    view_parser.add_argument(
        "--upload-dir",
        default="uploads",
        help=(
            "Directory for staging uploaded genome files (default: uploads). It also holds "
            ".results_folders.json, the results folders opened from the Home page, which are "
            "remembered until removed there (a Remove button forgets the entry and never touches a "
            "file of the folder)."
        ),
    )
    view_parser.add_argument(
        "--source-url",
        type=_source_url,
        default=DEFAULT_SOURCE_URL,
        help=(
            "Address of the source code of the version being served, shown in the banner, in "
            "GET /api/health and in the web footer (default: the project repository). "
            "FunSuite-BGC-NP is AGPL-3.0-or-later (section 13): if you modify it and let other "
            "people use it through a network, point this at where they can get your modified "
            "source."
        ),
    )
    view_parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open browser.",
    )
    _add_log_dir_option(view_parser, LOGS_PER_WEB_JOB)

    # BGC Annotate (T265, decision 30): the runner every annotator plugs into (docs/bgc_annotate.md)
    annotate_parser = subparsers.add_parser(
        "bgc-annotate",
        help=f"{step_title(BGC_ANNOTATE)}: annotate every gene of the consolidated BGCs (with Gene Prediction, every protein it kept: "
        "the genes no BGC lists too; so for a genome consolidated with --every-gene, which refuses the default --timeout-min: hours to days) with the evidence of each annotator, "
        "run once per distinct protein (sequence key) and cached. Writes bgc_annotate.json and, per annotator, "
        "evidence/<annotator>.tsv. Built: antismash_harvest (every annotation of the BGC Mining antiSMASH run) and "
        "context_ingest (the CoreFinder, BiG-SCAPE, MIBiG, FunBGCeX, miner core-gene and starfish captain context of "
        "the consolidated report), which run no tool, reference_homology (DIAMOND against the characterized references "
        "MIBiG, MITE, Swiss-Prot Fungi and FunBGCs, the E1 path; needs 'funsuite setup --tools refhits'), "
        "eggnog_mapper (eggNOG-mapper v3 with the eggNOG 7 data, searched on the Fungi-only DIAMOND database at DIAMOND's default "
        "sensitivity: orthologous groups, KEGG orthologs and pathways, COG categories, GO terms and EC numbers by orthology; "
        "needs 'funsuite setup --tools eggnog'; --eggnog-sensitive is the slower opt-in), "
        "kofamscan (KofamScan 1.3.0 with the KOfam profile HMMs: KEGG orthologs at each KO's own score threshold, the hits "
        "below it kept as support for the KO corroboration; needs 'funsuite setup --tools kofamscan'), "
        "dbcan (run_dbcan 5.2.9 with its pinned dbCAN databases: CAZy families named by at least two of its three methods, "
        "the families one profile method names as candidates (dbCAN's vote in the CAZy consensus) and dbCAN-sub subfamilies "
        "with their substrates; needs 'funsuite setup --tools dbcan'), "
        "merops (DIAMOND against the MEROPS 12.5 peptidase and inhibitor units: one peptidase family per protein from its "
        "best hit, with the clan, the catalytic type and the second-best target; needs 'funsuite setup --tools merops'), "
        "tcdb (DIAMOND against the TCDB proteins: the TC family, subfamily and substrates of each protein's best hit, each "
        "at its own identity and coverage thresholds; needs 'funsuite setup --tools tcdb'), "
        "interproscan_ingest (InterProScan 6 with every installed member, "
        "GO terms and pathways, then SMIPS, on the proteins of the consolidated BGCs: needs a container "
        "engine; its run is written to interproscan/ and read by the next four), localization (signal peptides and "
        "topology from the InterProScan run, the "
        "PTS1/PTS2 rules and, when your licensed copy is installed, DeepLoc 2.1 on the BGC genes), "
        "transcription_factors (the curated TF domain list on the InterProScan run, the Zn2Cys6 subtype rules and DIAMOND "
        "against the known regulators; writes tables/transcription_factors.family_counts.bgc_genes.tsv), catalytic_integrity "
        "(the integrity check: the cited residue rules on hmmalign alignments of the run's Pfam domains, catalytic integrity for "
        "an enzyme and domain integrity for a domain that is no enzyme's: competent, degraded, "
        "truncated_model or not_assessed per domain; needs 'funsuite setup --tools catalytic_integrity') and p450 (the "
        "P450s of the run: their PANTHER family, and subfamily when InterProScan assigns one; project groups of the "
        "sample's P450s by MMseqs2 at 40 and 55 percent identity, with stable ids; the CYP51/CYP61 housekeeping classes "
        "and the secondary-metabolite clusters from the rows of reference_homology and eggnog_mapper; P450-reductase "
        "fusions; writes tables/p450.candidates.tsv; needs 'funsuite setup --tools mmseqs2') and "
        f"ec_predictor_hitec (HIT-EC {HITEC_VERSION}, the ML voter of the EC consensus: a complete EC for each level-4 class above "
        "its threshold, else a partial EC from the deepest level above it; never sets a level or a role; needs 'funsuite setup "
        "--tools hitec'; --no-hitec turns it off) and "
        f"contp (ConTP {CONTP_VERSION}, a non-commercial licence: the nearest TC prototype and the substrates of each protein, called a transporter "
        "within a distance cut-off, a FunSuite rule; a vote of the role transport, never a level; needs 'funsuite setup --tools contp'; "
        "--no-contp turns it off) and "
        "phibase (DIAMOND against the host-track partitions of PHI-base 4.19, chosen by --host-context: a phi_hit row transfers a virulence "
        "phenotype of a mutant, never a function, and informs no role or level; needs 'funsuite setup --tools phibase') and "
        "virulence_families (the curated effector- and virulence-associated Pfam / InterPro / MEROPS families a protein carries, read from the "
        "domain and peptidase_family rows of interproscan_ingest and merops of the same run; runs no tool and downloads nothing; the plant-track "
        "families are written only under --host-context plant or both; evidence beside the role, it sets no role, class or level) and "
        "effector_predict (EffectorP 3.0 on the same proteins, run only under --host-context plant or both: an effector_prediction row is a classifier's call "
        "trained on plant-pathogen effectors, E4 at most and never a role; under any other host context it records itself not requested, with the reason; "
        "needs 'funsuite setup --tools effectorp') and "
        "funvfpred (FunVFPred, a random forest on the composition and the UniRep embedding of each protein, trained on Candida virulence factors, run only under "
        "--host-context animal or both: a virulence_prediction row is a classifier's call, E5 until it is measured here, and never a role; under any other host context it "
        "records itself not requested, with the reason; needs 'funsuite setup --tools funvfpred') and "
        f"host_localization (LOCALIZER {LOCALIZER_VERSION} (WEKA {LOCALIZER_WEKA_VERSION}) on the proteins the localization annotator found a signal peptide for, cut at its cleavage site, run only "
        "under --host-context plant or both: a host_localization_prediction row says where the protein would go INSIDE A PLANT CELL (a chloroplast or mitochondrial transit peptide, a nuclear "
        "localization signal), never where it goes in the fungal cell, which is the localization annotator's; E4 at most and never a role; under any other host context it records itself "
        "not requested, with the reason; needs 'funsuite setup --tools localizer') and "
        "self_resistance (the two-allele duplicated-core-gene test of the resistance submodule: HMMER 3.4 searches the whole proteome of the "
        "consolidated GenBank with the profiles and score cutoffs of the BUSCO odb12.2 dataset of the sample's lineage (one of eight: a Pezizomycotina class, the order Agaricales, the phyla Ascomycota or Basidiomycota, else the kingdom Fungi); a gene of a BGC with a further copy of the same "
        "conserved single-copy marker outside every BGC is a self_resistance_candidate (E3), one with none a bgc_colocation (E4); it flags the cluster and never "
        "sets a role; not assessable on a Gene Prediction single sequence, which needs no dataset installed; a genome needs 'funsuite setup --tools busco_lineages' and 'taxdump') and "
        "curated_match (what a BGC's match to a curated reference, an entry of MIBiG 5.0rc1 or of FunBGCs, may claim, S1 same_cluster to S4 weak, "
        "one consolidated record per locus; runs no tool, reads the BGC rows of reference_homology and context_ingest and the tables "
        "'funsuite setup --tools curated_bgc' installs; similarity and a label, never an identification or a novelty claim). "
        "Reconciliation then gives each gene one role, level and summary, and the exports carry them: "
        "exports/fungi_bgc_annotated.tsv (the BGC table), .gff3, fungi_bgc_annotated_genes.tsv (the gene table) and "
        "one GenBank per BGC in exports/clusters/ (for clinker and BiG-SCAPE). "
        "With no annotator the report says that none ran.",
    )
    annotate_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="Path to sample results directory (e.g. results/NC_007199.1) or its consolidated JSON file.",
    )
    annotate_parser.add_argument(
        "-i",
        "--input",
        dest="input_path",
        default=None,
        help="Explicit path to fungi_bgc_consolidated.json or sample directory.",
    )
    annotate_parser.add_argument(
        "-o",
        "--output",
        dest="output_path",
        default=None,
        help="Output path for bgc_annotate.json (defaults to <sample_dir>/bgc_annotate/bgc_annotate.json). The evidence "
        "tables (evidence/), the tools' own files (raw/), the runner's cache (cache/) and the exports (exports/) are "
        "written beside it.",
    )
    annotate_parser.add_argument(
        "--annotators",
        default=None,
        metavar="NAME[,NAME...]",
        help="Comma-separated annotators to run (tools.bgc_annotate in config/config.yaml); an empty value runs none. "
        "Default: the built annotators the specification runs by default (antismash_harvest, interproscan_ingest, "
        "context_ingest, reference_homology, eggnog_mapper, kofamscan, dbcan, merops, tcdb, localization, transcription_factors, "
        "catalytic_integrity, p450, ec_predictor_hitec, contp, phibase, virulence_families, effector_predict, host_localization, funvfpred, self_resistance, curated_match). Reconciliation (annotation_reconcile, spec §6) then runs on every run and is never "
        "listed: it gives each gene one role, level and summary and each BGC its counts. An opt-in annotator (cupp, structure_search) runs "
        "when listed here or asked for by its own flag.",
    )
    annotate_parser.add_argument(
        "--cupp",
        action="store_true",
        help=f"Also run the opt-in cupp annotator (off by default; bgc_annotate.cupp.enabled in config/config.yaml): CUPP "
        f"{CUPP_VERSION} with its {CUPP_LIBRARY_VERSION} library (Zenodo record {CUPP_ZENODO_RECORD}, CC BY 4.0), the CUPP "
        "group, CAZy family, subfamily and EC numbers of each annotation it marks significant, offline; needs 'funsuite setup "
        "--tools cupp' and about 11 GB of memory while its library is loaded (about 40 s per run). Added to the default "
        "annotators, or to --annotators.",
    )
    annotate_parser.add_argument(
        "--structure-search",
        action="store_true",
        help="Also run the opt-in structure_search annotator (off by default; bgc_annotate.structure_search.enabled in config/config.yaml, the launcher's box): "
        f"Baktfold {BAKTFOLD_VERSION} predicts the 3Di structure string of each protein of 100 residues or more with ProstT5 ON THE CPU and searches it with Foldseek in Swiss-Prot, "
        "AFDBClusters, PDB and CATH, offline; a protein whose best informative hit has a family or superfamily label gets a structure_hit row (evidence E4: a class and a name, never a "
        "role; a dark gene whose structural neighbour is a transposon protein also carries the review flag structure_te_like, which changes no role, class or name). Needs 'funsuite setup --tools baktfold_labels' (which also installs baktfold: 17 GB, explicit-only) and about 8 GB of memory; one chunk loads the databases in about "
        "50 s and ProstT5 takes about 7 ms a residue on 8 threads. Added to the default annotators, or to --annotators.",
    )
    annotate_parser.add_argument(
        "--structure-search-scope",
        choices=STRUCTURE_SEARCH_SCOPES,
        default=STRUCTURE_SEARCH_DEFAULT_SCOPE,
        help="Which proteins the structure search covers (bgc_annotate.structure_search.scope in config/config.yaml, the launcher's list). 'all' (the default): every protein "
        "of 100 residues or more. 'dark': only the proteins the InterProScan rows of the same run leave unnamed (no informative domain of any member but COILS and MobiDB-lite); it needs "
        "interproscan_ingest in --annotators. Every protein not searched is counted in the report's summary with its reason. An error without --structure-search.",
    )
    annotate_parser.add_argument(
        "--eggnog-sensitive",
        action="store_true",
        help="Search eggNOG-mapper's DIAMOND database at the sensitive sensitivity with --iterate (opt-in; "
        "bgc_annotate.eggnog_mapper.sensitive: true in config/config.yaml, the launcher's box). The search is always of the "
        "Fungi-only database `funsuite setup --tools eggnog` derives; by default DIAMOND's default sensitivity runs on it "
        "(measured: 2.2 to 2.7 times less CPU than sensitive on the whole database, and the Fungi-only database 5.8 to 6.3 "
        "times less than the whole one at sensitive). "
        f"Both are in the cache key, so a tree annotated with the other search is searched again. {EGGNOG_FUNGI_NOTE}.",
    )
    annotate_parser.add_argument(
        "--no-hitec",
        action="store_true",
        help=f"Do not run the ec_predictor_hitec annotator (default on, as bgc_annotate.hitec.enabled: true in "
        f"config/config.yaml): HIT-EC {HITEC_VERSION}, the ML voter of the EC consensus, and its checkpoint, code and "
        "helper environment (`funsuite setup --tools hitec`) are then not required. Removed from the default annotators; "
        "naming ec_predictor_hitec in --annotators together with it is an error.",
    )
    annotate_parser.add_argument(
        "--no-contp",
        action="store_true",
        help=f"Do not run the contp annotator (default on, as bgc_annotate.contp.enabled: true in config/config.yaml): ConTP "
        f"{CONTP_VERSION}, under a non-commercial licence ({CONTP_LICENCE_NOTICE[:150]}...), its transporter vote for the role transport, and its "
        "files, ESM-2 650M and helper environment (`funsuite setup --tools contp`) are then not required. Removed from the default annotators; "
        "naming contp in --annotators together with it is an error.",
    )
    annotate_parser.add_argument(
        "--no-deeptmhmm2",
        action="store_true",
        help="Leave DeepTMHMM2 out of the InterProScan run of the interproscan_ingest annotator (default on, as "
        "bgc_annotate.deeptmhmm2.enabled: true in config/config.yaml; the launcher's box). Measured on a laptop (six Starships, 2026-11-01) it is "
        "the critical path of the run: its image is amd64-only and runs under emulation, one CPU a protein at about 20 s a protein, while every "
        "other member took under 10 minutes. Without it no DeepTMHMM2 topology is made: a gene's transmembrane count is not assessed (null) unless "
        "Phobius ran, a TCDB family of a membrane class is capped and flagged tm_unchecked, and its engine-memory floor (8 GB) is not demanded. The "
        "member list is in the cache key, so a tree annotated with it is annotated again. An error when interproscan_ingest is not in --annotators.",
    )
    annotate_parser.add_argument(
        "--host-context",
        choices=HOST_CONTEXTS,
        default=DEFAULT_HOST_CONTEXT,
        help="Where the host of this organism lives (bgc_annotate.host_context in config/config.yaml; the launcher's list): "
        "plant, animal (humans included), both, or unknown (the default: nothing declared). The host is never inferred from the organism or the genome. "
        "An annotator whose positive class needs a declared host (the virulence track's EffectorP and LOCALIZER for plants, FunVFPred for animals) runs "
        "only under a host it fits, and under unknown records itself not_requested, 'host context undeclared'; its tools are then not verified by the pre-flight either "
        "(a run that declares no host needs neither installed); the host-agnostic annotators ignore it. "
        "It is handed to every annotator as AnnotatorContext.options['host_context'] and recorded in the report's metadata.host_context.",
    )
    _add_holdout_options(annotate_parser)
    _add_log_dir_option(annotate_parser, LOGS_BESIDE_REPORT)

    # Chemical Structure
    structure_parser = subparsers.add_parser(
        "chemical-structure",
        help=f"{step_title(CHEMICAL_STRUCTURE)}: route each core enzyme of the consolidated BGCs (structure routing: Assembled, Partial, Homology analog, Class only, Needs review, Skipped) and run the engines the route allows. Writes chemical_structure.json, stachelhaus_nn_predictions.tsv and structure_routes.tsv.",
    )
    structure_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="Path to sample results directory (e.g. results/GCA_014839625.1) or consolidated JSON file.",
    )
    structure_parser.add_argument(
        "-i",
        "--input",
        dest="input_path",
        default=None,
        help="Explicit path to fungi_bgc_consolidated.json or sample directory.",
    )
    structure_parser.add_argument(
        "-o",
        "--output",
        dest="output_path",
        default=None,
        help="Output path for chemical_structure.json (defaults to <sample_dir>/chemical_structure/chemical_structure.json). structure_routes.tsv (one row per BGC and one per core enzyme, with the structure route) is written beside it.",
    )
    structure_parser.add_argument(
        "--output-tsv",
        dest="output_tsv",
        default=None,
        help="Custom output path for stachelhaus_nn_predictions.tsv (defaults to <sample_dir>/chemical_structure/stachelhaus_nn_predictions.tsv).",
    )
    structure_parser.add_argument(
        "--maspr-output",
        dest="maspr_output",
        default=None,
        help="Path to an external A/AT-domain specificity predictions file (TSV/CSV/JSON), applied before the built-in engines.",
    )
    structure_parser.add_argument(
        "--engine",
        choices=["ensemble", "maspr", "antismash", "raichu"],
        default="ensemble",
        help="Prediction engine: 'ensemble' (antiSMASH values, else Stachelhaus-NN code matching, plus RAIChU [default]), 'maspr' (A-domain substrates from upstream MASPR, run by a local batch driver in the funsuite-maspr helper env, no server; AT domains from antiSMASH; no RAIChU), 'antismash' (antiSMASH NRPS/PKS predictors), or 'raichu' (RAIChU enzymatic synthesis).",
    )
    structure_parser.add_argument(
        "--antismash-dir",
        dest="antismash_dir",
        default=None,
        help="Custom path to directory containing antiSMASH outputs (*_genomic.json, *.gbk). Defaults to <sample_dir>/antismash.",
    )
    structure_parser.add_argument(
        "--svg-dir",
        dest="svg_dir",
        default=None,
        help="Custom output directory for RAIChU pathway and product SVG diagrams (defaults to <sample_dir>/chemical_structure/raichu).",
    )
    structure_parser.add_argument(
        "--skip-raichu",
        action="store_true",
        default=False,
        help="Skip chemical structure synthesis and SVG diagram rendering with RAIChU.",
    )
    structure_parser.add_argument(
        "--skip-bgc-map",
        action="store_true",
        default=False,
        help="Skip BGC-MAP cross-modal structure matching against RAIChU synthesized SMILES. " + BGC_MAP_TRAINING_CAVEAT,
    )
    structure_parser.add_argument(
        "--gene-scope",
        dest="gene_scope",
        choices=GENE_SCOPES,
        default=DEFAULT_GENE_SCOPE,
        help="The genes of each BGC the step reads: 'core' (default) is the core extent BGC Mining recorded, the "
        "genes its detectors agree on; 'envelope' is the whole BGC, the union of every prediction (the earlier behaviour). A BGC whose "
        "report records no core is read whole and its record says so (metadata.gene_scope). BGC Annotate always annotates the envelope.",
    )
    structure_parser.add_argument(
        "--skip-ripp",
        action="store_true",
        default=False,
        help="Skip fungal RiPP precursor hunting and chemical structure prediction.",
    )
    flank_help_text = (
        "Residues appended after an antiSMASH AMP-binding feature when a domain is retried on "
        f"its own window of the parent protein (default {MASPR_DEFAULT_FLANK}). aden_predict "
        "aligns only a complete adenylation domain (~550 aa), which antiSMASH's ~300-400 aa "
        "feature is too short to be."
    )
    structure_parser.add_argument(
        "--maspr-env",
        dest="maspr_env",
        default=None,
        help=f"MASPR helper environment (prefix or bin/ of conda env 'funsuite-maspr', workflow/envs/maspr.yaml) whose interpreter runs the MASPR batch driver (upstream's maspr_server.py predictor, called in-process) for --engine maspr. Default: ${MASPR_ENV_VAR}.",
    )
    structure_parser.add_argument(
        "--maspr-k",
        dest="maspr_k",
        type=int,
        default=MASPR_DEFAULT_K,
        help=f"--engine maspr: ranked substrate labels requested per A-domain (upstream default {MASPR_DEFAULT_K}); the first is the call, the rest are alternative_substrates.",
    )
    structure_parser.add_argument(
        "--maspr-flank",
        dest="maspr_flank",
        type=int,
        default=MASPR_DEFAULT_FLANK,
        help=f"--engine maspr: {flank_help_text}",
    )
    # Removed in T190: MASPR runs no server, so there is no start-up to wait for. The hidden flag
    # stays only so that an old command line fails loudly, naming --timeout-min.
    structure_parser.add_argument(
        "--maspr-startup-timeout",
        dest="maspr_startup_timeout_removed",
        type=float,
        default=None,
        help=argparse.SUPPRESS,
    )
    # PARAS / PARASECT as a predictor of the A domains (T243; default on since T453, board decision 56 of 2026-10-28: FunSuite is
    # a fungal pipeline and PARAS reached about 70 % observed accuracy on fungal A domains).
    paras_switch = structure_parser.add_mutually_exclusive_group()
    paras_switch.add_argument(
        "--paras",
        dest="paras",
        action="store_true",
        default=True,
        help="Ask upstream PARAS (Terlouw et al. 2026; run locally by a batch driver in the funsuite-paras env on the models "
        "`funsuite setup --tools paras` installs, no network) about the whole proteins whose A domains the structure route lets a "
        "predictor read (the ones MASPR is sent). ON BY DEFAULT: the flag is kept so that an older command line still works. "
        "Its call is the first of the order PARAS, antiSMASH, Stachelhaus-NN, MASPR while its vote fraction is at or above the "
        "provisional floor of 0.60 (TOOL_DEFAULTS['substrate_selection']); the structure uses the call that order chooses "
        "(substrate_called / substrate_drawn of each A domain).",
    )
    paras_switch.add_argument(
        "--no-paras",
        dest="paras",
        action="store_false",
        help="Do not ask PARAS: the A domains keep antiSMASH's, the Stachelhaus-NN and MASPR's calls only, and PARAS's driver and "
        "environment are not required.",
    )
    structure_parser.add_argument(
        "--paras-model",
        dest="paras_model",
        choices=PARAS_MODEL_KEYS,
        default=None,
        help=f"The PARAS model asked (default {PARAS_DEFAULT_MODEL}, PARAS trained on 37 substrates; "
        "paras-all-substrates: 249 substrates, about 7 GB of memory; parasect / parasect-bacterial: PARASECT, its calls "
        "labelled PARASECT, an interaction probability per substrate, which the vote-fraction floor does not apply to). "
        "Not with --no-paras.",
    )
    structure_parser.add_argument(
        "--tools",
        default="maspr,raichu",
        help="Comma-separated engine ids, kept for the config contract; the runners that execute are chosen by --engine.",
    )
    _add_log_dir_option(structure_parser, LOGS_BESIDE_REPORT)

    # MASPR Standalone Command (T37)
    maspr_parser = subparsers.add_parser(
        "maspr",
        help="MASPR (upstream): predict NRPS A-domain substrates for the A domains the structure route allows (the NRPS assembly line that passed gates G1, G3, G4 and G6, and the NRPS-like cores) of a BGC Mining sample with upstream's predictor (maspr_server.py's route function, called by a local batch driver in the funsuite-maspr env: no server, no port); writes a predictions JSON that `funsuite chemical-structure --maspr-output` consumes.",
    )
    maspr_parser.add_argument(
        "sample_dir_or_json",
        help="Path to sample results directory (e.g. results/GCA_014839625.1) or fungi_bgc_consolidated.json.",
    )
    maspr_parser.add_argument(
        "-o",
        "--output",
        dest="output_path",
        default=None,
        help="Output JSON path (defaults to <sample_dir>/chemical_structure/maspr_predictions.json).",
    )
    maspr_parser.add_argument(
        "--antismash-dir",
        dest="antismash_dir",
        default=None,
        help="antiSMASH output directory used to isolate the A domains exactly as `funsuite chemical-structure` does (default: <sample_dir>/antismash).",
    )
    maspr_parser.add_argument(
        "--k",
        dest="k",
        type=int,
        default=MASPR_DEFAULT_K,
        help=f"Ranked substrate labels requested per A-domain (upstream default {MASPR_DEFAULT_K}).",
    )
    maspr_parser.add_argument(
        "--maspr-env",
        dest="maspr_env",
        default=None,
        help=f"MASPR helper environment (prefix or bin/ of conda env 'funsuite-maspr'). Default: ${MASPR_ENV_VAR}.",
    )
    maspr_parser.add_argument(
        "--maspr-flank",
        dest="maspr_flank",
        type=int,
        default=MASPR_DEFAULT_FLANK,
        help=flank_help_text,
    )
    # Removed in T190 (see the same flag of `chemical-structure`).
    maspr_parser.add_argument(
        "--maspr-startup-timeout",
        dest="maspr_startup_timeout_removed",
        type=float,
        default=None,
        help=argparse.SUPPRESS,
    )
    _add_log_dir_option(maspr_parser, LOGS_BESIDE_REPORT)

    bootstrap_maspr_parser = subparsers.add_parser(
        "bootstrap-maspr",
        help="Clone MASPR at its pinned commit into third_party/maspr and prefetch the ESM-2 650M weights (installation only).",
    )
    _add_log_dir_option(bootstrap_maspr_parser, LOGS_IN_CWD)

    # PARAS / PARASECT Standalone Command (T232)
    paras_parser = subparsers.add_parser(
        "paras",
        help="PARAS / PARASECT (upstream, Terlouw et al. 2026): predict the substrate of the NRPS adenylation "
        "domains found in the proteins of a sample's antiSMASH region files, a GenBank file or a protein FASTA, "
        "with upstream's predictor run in the funsuite-paras environment (one driver process, the model loaded "
        "from third_party/paras, no network); writes a JSON of the A domains with the ranked substrates and "
        "upstream's own numbers.",
    )
    paras_parser.add_argument(
        "input_path",
        help="A sample results directory (its antismash/*.region*.gbk files) or one of its reports, an antiSMASH "
        "region or other GenBank file (the CDS translations), or a protein FASTA (whole proteins; upstream finds "
        "the A domains itself).",
    )
    paras_parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output JSON path (default: <sample_dir>/chemical_structure/paras_predictions.json for a sample, else stdout).",
    )
    paras_parser.add_argument(
        "--model",
        choices=PARAS_MODEL_KEYS,
        default=PARAS_DEFAULT_MODEL,
        help="paras: PARAS trained on the 37 common substrates (upstream's default); paras-all-substrates: PARAS "
        "trained on all 249 (about 7 GB of memory); parasect: PARASECT, 38 substrates, a per-substrate "
        "interaction probability; parasect-bacterial: PARASECT trained on bacterial domains only "
        "(default: %(default)s).",
    )
    paras_parser.add_argument(
        "--top-n",
        dest="top_n",
        type=int,
        default=PARAS_DEFAULT_TOP_N,
        metavar="N",
        help="Ranked substrates reported per A domain, the first being the call (default: %(default)s; upstream's own "
        "default is 3).",
    )
    paras_parser.add_argument(
        "--profile-alignment",
        dest="profile_alignment",
        action="store_true",
        help="Extract the active-site signature with the structure-guided profile alignment (muscle) instead of the "
        "HMM (upstream's -p; about 2 s per A domain instead of milliseconds).",
    )
    _add_log_dir_option(paras_parser, LOGS_BESIDE_PARAS_INPUT)

    # DeepLoc 2.1 Standalone Command (T293): the user's own licensed copy, Fast model only
    deeploc2_parser = subparsers.add_parser(
        "deeploc2",
        help="DeepLoc 2.1 (DTU Health Tech, Odum et al. 2024; licensed, installed from your own copy by `funsuite "
        "setup --tools deeploc2 --licensed-package deeploc2=<dir>`): predict the subcellular localization(s), "
        "sorting signals and membrane type(s) of the proteins of a FASTA with upstream's Fast model (ESM-1b), run "
        "in the funsuite-deeploc2 environment (one driver process, no network). Writes upstream's own table "
        "(deeploc2_results.csv) and deeploc2_predictions.json into --output.",
    )
    deeploc2_parser.add_argument(
        "--fasta",
        "-f",
        required=True,
        help="Protein FASTA (the first word of each header is the identifier; no commas: upstream writes an "
        "unquoted comma-separated table).",
    )
    deeploc2_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        required=True,
        help="Output directory (created): deeploc2_results.csv, deeploc2_predictions.json.",
    )
    deeploc2_parser.add_argument(
        "--model",
        "-m",
        choices=DEEPLOC2_MODELS,
        default=DEEPLOC2_MODEL,
        help="Upstream's model (default: %(default)s, ESM-1b). Accurate (ProtT5, about 32 GB of memory) is refused: "
        "its weights would download at run time.",
    )
    _add_log_dir_option(deeploc2_parser, LOGS_BESIDE_OUTPUT_DIR)

    # Characterized references (T270): DIAMOND against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs, standalone; BGC Annotate's
    # reference_homology annotator runs the same search on every protein of the consolidated BGCs.
    refhits_parser = subparsers.add_parser(
        "refhits",
        help="Search proteins against the characterized-reference databases `funsuite setup --tools refhits` installs "
        "(MIBiG 5.0rc1, a pre-release, its fungal entries; MITE 1.32, Swiss-Prot Fungi 2026_03, FunBGCs; one DIAMOND database each): diamond blastp "
        "--ultra-sensitive --evalue 1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50. Given a "
        "sample directory (or its fungi_bgc_consolidated.json) it searches the proteins of the consolidated BGCs, as "
        "BGC Annotate's reference_homology annotator does, and writes refhits/ in the sample; given --fasta, the "
        "proteins of the FASTA. Writes refhits.tsv (one line per hit with the reference's name, function, EC, MIBiG "
        "accession and category, MITE reactions, taxon_is_fungal, experimental and the level hint), refhits.json and "
        "DIAMOND's own tables (raw/).",
    )
    refhits_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are searched.",
    )
    refhits_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to search instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    refhits_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{REFHITS_DIR}/.",
    )
    refhits_parser.add_argument(
        "--benchmark",
        action="store_true",
        help="Search the benchmark databases (each without the gold set's leakage proteins and their >= 95 %% identity "
        "neighbours, spec docs/bgc_annotate.md §5 rule 5) instead of the full ones.",
    )
    _add_holdout_options(refhits_parser)
    refhits_parser.add_argument(
        "--tax-id",
        dest="tax_id",
        default=None,
        metavar="TAXID",
        help="With --fasta: the NCBI taxid of the genome the proteins come from (e.g. 330879 or taxon:330879). It gives every hit the taxon relation of its reference to that genome "
        "(taxon_relation R0 to R5, taxon_relation_name, taxon_relation_basis, non_independent, ref_taxid, ref_taxid_source and ref_taxon_name columns of refhits.tsv, and taxon_relation in "
        "refhits.json; needs 'funsuite setup --tools taxdump', and a taxid the pinned NCBI taxonomy does not know is refused) and is the taxon --holdout species|genus tells the genome's own "
        "references by. Without it a FASTA has no genome and those columns are empty. A sample directory records its own taxon (its report's tax_id, else its organism), which gives the same "
        "columns, so --tax-id is for --fasta only.",
    )
    _add_log_dir_option(refhits_parser, LOGS_BESIDE_REFHITS_INPUT)

    # eggNOG-mapper (T271, decision 33): orthology, KEGG, COG, GO and EC, standalone; BGC Annotate's eggnog_mapper annotator
    # runs the same search on every protein of the consolidated BGCs.
    eggnog_help = (
        f"Annotate proteins with eggNOG-mapper {eggnog_release_label()} and the eggNOG 7 data (release "
        f"emapper-{EGGNOG_DATA_RELEASE}) `funsuite setup --tools eggnog` installs: emapper.py -m diamond --itype proteins "
        "with upstream's defaults (--tax_scope auto ...; DIAMOND block size 2 and one index chunk) on the Fungi-only DIAMOND database "
        "`funsuite setup --tools eggnog` derives, at DIAMOND's default sensitivity (--sensitive: the opt-in sensitive search), "
        f"offline. {EGGNOG_FUNGI_NOTE}. Given a "
        "sample directory (or its fungi_bgc_consolidated.json) it annotates the proteins of the consolidated BGCs, as "
        f"BGC Annotate's eggnog_mapper annotator does, and writes {EGGNOG_DIR}/ in the sample; given --fasta, the "
        "proteins of the FASTA. Writes eggnog.tsv (one line per protein: seed ortholog, orthologous groups, COG "
        "category, KEGG orthologs and pathways, EC numbers, GO terms), eggnog.json and eggNOG-mapper's own files (raw/)."
    )
    eggnog_parser = subparsers.add_parser("eggnog", help=eggnog_help, description=eggnog_help)
    eggnog_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are annotated.",
    )
    eggnog_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to annotate instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    eggnog_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{EGGNOG_DIR}/.",
    )
    eggnog_parser.add_argument(
        "--sensitive",
        action="store_true",
        help="Search at DIAMOND's sensitive sensitivity with --iterate (opt-in; the default is its default sensitivity), still on the "
        "Fungi-only database: it costs more CPU and finds the weakest seed orthologs.",
    )
    _add_log_dir_option(eggnog_parser, LOGS_BESIDE_EGGNOG_INPUT)

    # KofamScan (T492, decision 58): KEGG orthologs under KO-specific thresholds, standalone; BGC Annotate's kofamscan annotator
    # runs the same search on every protein of the consolidated BGCs.
    kofamscan_parser = subparsers.add_parser(
        "kofamscan",
        help=f"Assign KEGG orthologs with KofamScan {KOFAMSCAN_VERSION} and the KOfam profile HMMs {KOFAM_DATABASE_RELEASE} "
        "`funsuite setup --tools kofamscan` installs: exec_annotation -f detail-tsv, HMMER's hmmsearch of every KOfam profile, "
        "offline. A hit is assigned when its score reaches the KO's own threshold (ko_list); the hits below it are kept. Given a "
        "sample directory (or its fungi_bgc_consolidated.json) it annotates the proteins of the consolidated BGCs, as BGC "
        f"Annotate's kofamscan annotator does, and writes {KOFAMSCAN_DIR}/ in the sample; given --fasta, the proteins of the "
        "FASTA. Writes kofamscan.tsv (one line per protein: assigned KOs and definitions, the EC numbers of the definitions, "
        "the best unassigned hit), kofamscan.json and KofamScan's own table (raw/).",
    )
    kofamscan_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are annotated.",
    )
    kofamscan_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to annotate instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    kofamscan_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{KOFAMSCAN_DIR}/.",
    )
    _add_log_dir_option(kofamscan_parser, LOGS_BESIDE_KOFAMSCAN_INPUT)

    # run_dbcan (T272): CAZyme families and subfamilies, standalone; BGC Annotate's dbcan annotator runs the same search on
    # every protein of the consolidated BGCs.
    cazy_parser = subparsers.add_parser(
        "cazy",
        help=f"Annotate CAZymes with run_dbcan {DBCAN_VERSION} and the dbCAN databases {DBCAN_DATABASE_RELEASE} "
        "`funsuite setup --tools dbcan` installs: run_dbcan CAZyme_annotation --mode protein with its three methods (CAZy "
        "DIAMOND, dbCAN HMM, dbCAN-sub HMM) and upstream's thresholds, no SignalP, no topology, no CAZyme gene clusters, "
        "offline. A CAZy family is kept when at least two of the three methods name it. Given a sample directory (or its "
        "fungi_bgc_consolidated.json) it annotates the proteins of the consolidated BGCs, as BGC Annotate's dbcan "
        f"annotator does, and writes {CAZY_DIR}/ in the sample; given --fasta, the proteins of the FASTA. Writes cazy.tsv "
        "(one line per protein: families, dbCAN-sub subfamilies, substrates, EC numbers, each method's hits), cazy.json "
        "and run_dbcan's own tables (raw/).",
    )
    cazy_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are annotated.",
    )
    cazy_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to annotate instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    cazy_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{CAZY_DIR}/.",
    )
    _add_log_dir_option(cazy_parser, LOGS_BESIDE_CAZY_INPUT)

    # CUPP (T339): CUPP groups of the CAZymes, standalone; BGC Annotate's opt-in cupp annotator runs the same search on
    # every protein of the consolidated BGCs.
    cupp_parser = subparsers.add_parser(
        "cupp",
        help=f"Annotate CAZymes with CUPP {CUPP_VERSION} (Conserved Unique Peptide Patterns) and its {CUPP_LIBRARY_VERSION} "
        f"library, the CUPP 2023 release of Zenodo record {CUPP_ZENODO_RECORD} that `funsuite setup --tools cupp` installs: "
        "cupp --query <proteins> --library <lib> with upstream's defaults, offline. Each annotation CUPP marks significant "
        "gives its CUPP group, CAZy family, subfamily and EC numbers; one it marks '!' is listed apart. Given a sample "
        "directory (or its fungi_bgc_consolidated.json) it annotates the proteins of the consolidated BGCs, as BGC "
        f"Annotate's opt-in cupp annotator does, and writes {CUPP_DIR}/ in the sample; given --fasta, the proteins of the "
        "FASTA. Writes cupp.tsv (one line per protein), cupp.json and CUPP's own table and log (raw/). Loading the library "
        "takes about 40 s and 11 GB of memory.",
    )
    cupp_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are annotated.",
    )
    cupp_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to annotate instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    cupp_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{CUPP_DIR}/.",
    )
    _add_log_dir_option(cupp_parser, LOGS_BESIDE_CUPP_INPUT)

    # HIT-EC (T471): EC numbers, standalone; BGC Annotate's ec_predictor_hitec annotator scores every protein of the consolidated
    # BGCs the same way.
    hitec_parser = subparsers.add_parser(
        "hitec",
        help=f"Predict EC numbers with HIT-EC {HITEC_VERSION} (Dumontet et al., Nat. Commun. 17:1146, 2026; tag v2.0.0, commit "
        f"{HITEC_COMMIT[:10]}), the released checkpoint and code `funsuite setup --tools hitec` installs, run on a CPU in "
        "funsuite-hitec: one sigmoid per EC class at each of the four levels of the EC hierarchy. A complete EC for each level-4 "
        "class above 0.4, else a partial EC from the deepest level with a class above it; a protein of more than 1,023 residues "
        "is scored in windows of 1,023 residues (stride 512) and each class keeps its maximum. Given a sample directory (or its "
        f"fungi_bgc_consolidated.json) it scores the proteins of the consolidated BGCs, as BGC Annotate's ec_predictor_hitec "
        f"annotator does, and writes {HITEC_SAMPLE_DIR}/ in the sample; given --fasta, the proteins of the FASTA. Writes "
        "hitec.tsv (one line per EC), hitec.json and the driver's whole answer (raw/).",
    )
    hitec_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are scored.",
    )
    hitec_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to score instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    hitec_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{HITEC_SAMPLE_DIR}/.",
    )
    _add_log_dir_option(hitec_parser, LOGS_BESIDE_HITEC_INPUT)

    # ConTP (T540): the TC prototype and substrates of a protein, standalone; BGC Annotate's contp annotator scores every protein of the
    # consolidated BGCs the same way.
    contp_parser = subparsers.add_parser(
        "contp",
        help=f"Name the nearest TC family prototype and the substrates of proteins with ConTP {CONTP_VERSION} (Feng, He, ..., Gao, Commun. Biol. 2026; tag "
        f"v1.0.0, commit {CONTP_COMMIT[:10]}; a NON-COMMERCIAL licence: {CONTP_LICENCE_NOTICE[:120]}...), the released checkpoints `funsuite setup "
        "--tools contp` installs, run in funsuite-contp on ESM-2 650M's mean embedding: the GPU when there is one (CUDA, Apple's MPS), else the CPU. ConTP "
        "has no non-transporter output: every protein gets a nearest prototype, and the table says whether its distance is within the cut-off (0.55, a "
        "FunSuite rule); a protein of more than 2,000 residues is not assessed. Given a sample directory (or its fungi_bgc_consolidated.json) it scores the "
        f"proteins of the consolidated BGCs, as BGC Annotate's contp annotator does, and writes {CONTP_SAMPLE_DIR}/ in the sample; given --fasta, the "
        "proteins of the FASTA. Writes contp.tsv (one line per protein), contp.json and the driver's whole answer (raw/).",
    )
    contp_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are scored.",
    )
    contp_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to score instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    contp_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{CONTP_SAMPLE_DIR}/.",
    )
    contp_parser.add_argument(
        "--device",
        choices=("auto", "cpu", "mps", "cuda"),
        default=None,
        help="Where ESM-2 runs: auto (default: CUDA when there is one, else Apple's MPS, else the CPU), or one of them; the record says which ran.",
    )
    _add_log_dir_option(contp_parser, LOGS_BESIDE_CONTP_INPUT)

    # MEROPS (T273): peptidase families, standalone; BGC Annotate's merops annotator runs the same search on every protein of
    # the consolidated BGCs.
    merops_parser = subparsers.add_parser(
        "merops",
        help=f"Assign MEROPS peptidase families with DIAMOND against the MEROPS {MEROPS_RELEASE} peptidase and inhibitor units "
        "`funsuite setup --tools merops` installs (meropsscan.lib, the units of the family type examples and holotypes): "
        "diamond blastp --sensitive --evalue 1e-5 --max-target-seqs 5 --max-hsps 1, offline. One family per protein from "
        "its best hit, with the clan, the catalytic type, whether the unit is an inhibitor's and the second-best target. "
        "Given a sample directory (or its fungi_bgc_consolidated.json) it searches the proteins of the consolidated BGCs, as "
        f"BGC Annotate's merops annotator does, and writes {MEROPS_DIR}/ in the sample; given --fasta, the proteins of the "
        "FASTA. Writes merops.tsv (one line per protein with a family), merops.json and DIAMOND's own table (raw/).",
    )
    merops_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are searched.",
    )
    merops_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to search instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    merops_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{MEROPS_DIR}/.",
    )
    _add_log_dir_option(merops_parser, LOGS_BESIDE_MEROPS_INPUT)

    # TCDB (T274): transporter classes, standalone; BGC Annotate's tcdb annotator runs the same search on every protein of
    # the consolidated BGCs.
    tcdb_parser = subparsers.add_parser(
        "tcdb",
        help="Assign transporter classes with DIAMOND against the TCDB proteins `funsuite setup --tools tcdb` installs (TCDB "
        f"as it was on {TCDB_SNAPSHOT_DATE}: every protein with its TC number, the family names, the substrates and the class "
        "and subclass names): diamond blastp --more-sensitive --evalue 1e-5 --max-target-seqs 10 --max-hsps 1, offline. "
        "Each protein's best hit gives its TC family at identity >= 0.25, query coverage >= 0.60 and target coverage >= 0.40, its subfamily at "
        "identity >= 0.40 and both coverages >= 0.70 and its system's substrates at identity >= 0.60 and both coverages "
        ">= 0.80. Given a sample directory (or its fungi_bgc_consolidated.json) it searches the proteins of the "
        f"consolidated BGCs, as BGC Annotate's tcdb annotator does, and writes {TCDB_DIR}/ in the sample; given --fasta, "
        "the proteins of the FASTA. Writes tcdb.tsv (one line per protein with a TC family), tcdb.json and DIAMOND's own "
        "table (raw/).",
    )
    tcdb_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are searched.",
    )
    tcdb_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to search instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    tcdb_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{TCDB_DIR}/.",
    )
    tcdb_parser.add_argument(
        "--benchmark",
        action="store_true",
        help="Search the benchmark copy (TCDB without the gold set's leakage proteins and their >= 95 %% identity "
        "neighbours, spec docs/bgc_annotate.md §5 rule 5) instead of the full one.",
    )
    _add_log_dir_option(tcdb_parser, LOGS_BESIDE_TCDB_INPUT)

    # PHI-base (T679, board decision 79): virulence-phenotype homology transfer, standalone; BGC Annotate's phibase annotator runs the same search on every
    # protein of the scope.
    phibase_parser = subparsers.add_parser(
        "phibase",
        help=f"Search proteins against the host-track partitions of PHI-base {PHIBASE_RELEASE} `funsuite setup --tools phibase` installs (the plant-host and the "
        "animal-host proteins; one DIAMOND database each): diamond blastp --ultra-sensitive --evalue 1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 "
        "--subject-cover 50, offline. A hit is a virulence PHENOTYPE of a mutant (loss of pathogenicity, reduced or increased virulence, effector, or a tested "
        "negative: the gene was assayed and did not matter), never a function. Given a sample directory (or its fungi_bgc_consolidated.json) it searches the proteins "
        f"of the consolidated BGCs, as BGC Annotate's phibase annotator does, and writes {PHIBASE_DIR}/ in the sample; given --fasta, the proteins of the FASTA "
        "(--organism or --tax-id then names the genome, for the same-genus verdict that earns E2). --host-context chooses the partition: plant, animal, or both "
        "(also under unknown, the default). Writes phibase.tsv (one line per claim of each hit), phibase.json and DIAMOND's own tables (raw/).",
    )
    phibase_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are searched, and its genome taxon gives the genus verdict.",
    )
    phibase_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to search instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    phibase_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{PHIBASE_DIR}/.",
    )
    phibase_parser.add_argument(
        "--host-context",
        choices=HOST_CONTEXTS,
        default=DEFAULT_HOST_CONTEXT,
        help="Where the host of this organism lives (as for bgc-annotate): plant searches the plant-host partition only, animal the animal-host partition "
        "only, both and unknown (the default) both; the partition not searched is said in phibase.json with the reason.",
    )
    phibase_parser.add_argument(
        "--organism",
        default=None,
        help="With --fasta: the genome's organism (an NCBI scientific name, e.g. 'Fusarium graminearum'), resolved against the pinned NCBI Taxonomy for the same-genus "
        "verdict. A sample's taxon is its report's.",
    )
    phibase_parser.add_argument(
        "--tax-id",
        default=None,
        help="With --fasta: the genome's NCBI taxid (e.g. 5518), taking precedence over --organism. A sample's taxon is its report's.",
    )
    _add_log_dir_option(phibase_parser, LOGS_BESIDE_PHIBASE_INPUT)

    # EffectorP 3.0 (T682, board decision 79): the effector classifier, standalone; BGC Annotate's effector_predict annotator runs it on every protein of the scope
    # under --host-context plant or both.
    effectorp_parser = subparsers.add_parser(
        "effectorp",
        help=f"Run EffectorP {EFFECTORP_VERSION} (Sperschneider & Dodds 2022; two ensembles of WEKA 3.8.4 classifiers trained on apoplastic and on cytoplasmic effectors of "
        "plant-pathogenic fungi and oomycetes) on proteins, offline, with the files and the helper environment `funsuite setup --tools effectorp` installs. Given a sample "
        f"directory (or its fungi_bgc_consolidated.json) it runs on the proteins of the consolidated BGCs, as BGC Annotate's effector_predict annotator does, and writes "
        f"{EFFECTORP_SAMPLE_DIR}/ in the sample; given --fasta, on the proteins of the FASTA. EffectorP is NOT a secretome predictor: run it on secreted proteins, its "
        "cytoplasmic ensemble also fires on intracellular ones. It was trained on plant-pathogen effectors, so a call on any other input is uncalibrated; the command "
        "does not apply the annotator's host gate (host context plant or both) and says so in effectorp.json. Writes effectorp.tsv (the probabilities EffectorP "
        "prints: a class's only when it reaches 0.5), effectorp.json and EffectorP's own files (raw/).",
    )
    effectorp_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are run.",
    )
    effectorp_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to run instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    effectorp_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{EFFECTORP_SAMPLE_DIR}/.",
    )
    _add_log_dir_option(effectorp_parser, LOGS_BESIDE_EFFECTORP_INPUT)

    bootstrap_effectorp_parser = subparsers.add_parser(
        "bootstrap-effectorp",
        help=f"Download the source archive of EffectorP {EFFECTORP_VERSION} at its pinned commit ({EFFECTORP_COMMIT[:10]}, 67 MB) and install EffectorP.py, functions.py, "
        "its 90 WEKA models, WEKA 3.8.4's weka.jar and the licences (14 MB) into third_party/effectorp, each verified against its pinned size and sha256 "
        "(installation only; the environment comes from `funsuite setup --tools effectorp`).",
    )
    _add_log_dir_option(bootstrap_effectorp_parser, LOGS_IN_CWD)

    # LOCALIZER (T831): where a protein would go INSIDE A PLANT CELL, standalone; BGC Annotate's host_localization annotator runs it on the proteins the localization
    # annotator found a signal peptide for, under --host-context plant or both.
    localizer_parser = subparsers.add_parser(
        "localizer",
        help=f"Run LOCALIZER {LOCALIZER_VERSION} (Sperschneider et al. 2017, doi:10.1038/srep44598; WEKA {LOCALIZER_WEKA_VERSION} support vector machines and a motif scan) on proteins, offline, "
        "with the files and the helper environment `funsuite setup --tools localizer` installs. It predicts, for a protein INSIDE A PLANT CELL, a chloroplast transit peptide, "
        "a mitochondrial transit peptide or a nuclear localization signal; it is NOT the fungal cell's localization (fungi have no chloroplast): that is the localization annotator's. "
        "Given a sample directory (or its fungi_bgc_consolidated.json) it runs on the proteins of the consolidated BGCs and writes "
        f"{LOCALIZER_SAMPLE_DIR}/ in the sample; given --fasta, on the proteins of the FASTA. The sequences are taken as given and passed as mature (-M): this command cuts no signal "
        "peptide, while BGC Annotate's host_localization annotator cuts at the cleavage site the localization annotator recorded and runs only those proteins. A protein with an "
        "ambiguous residue (B, Z, X) is refused, because upstream draws a random residue for it and the answer would change at every run. LOCALIZER is serial and starts several "
        "programs for every protein (about one second each). It was trained on plant and plant-pathogen proteins, so a call on any other input is uncalibrated; the command does not "
        "apply the annotator's host gate (host context plant or both) and says so in localizer.json. Writes localizer.tsv, localizer.json and LOCALIZER's own files (raw/).",
    )
    localizer_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are run.",
    )
    localizer_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to run instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    localizer_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{LOCALIZER_SAMPLE_DIR}/.",
    )
    _add_log_dir_option(localizer_parser, LOGS_BESIDE_LOCALIZER_INPUT)

    bootstrap_localizer_parser = subparsers.add_parser(
        "bootstrap-localizer",
        help=f"Download the source archive of LOCALIZER {LOCALIZER_VERSION} at its pinned commit ({LOCALIZER_COMMIT[:10]}, 123 MB) and install LOCALIZER.py, its python modules, "
        f"NLStradamus, the two WEKA models, WEKA {LOCALIZER_WEKA_VERSION}'s weka.jar and the licences into third_party/localizer, each verified against its pinned size and sha256 "
        "(installation only; the environment comes from `funsuite setup --tools localizer`).",
    )
    _add_log_dir_option(bootstrap_localizer_parser, LOGS_IN_CWD)

    # Baktfold (T287 split (a)): the structure search, standalone; split (b), BGC Annotate's annotator, is not built.
    baktfold_parser = subparsers.add_parser(
        "baktfold",
        help=f"Search the structures of proteins with Baktfold {BAKTFOLD_VERSION} (Bouras et al.): ProstT5 predicts each protein's 3Di structural alphabet on the CPU and Foldseek searches it against "
        f"the Baktfold database {BAKTFOLD_DATABASE_VERSION} (the AlphaFold models of Swiss-Prot, AFDBClusters, the PDB and CATH), offline, with the files and the helper environment `funsuite setup "
        f"--tools baktfold` installs. Given a sample directory (or its fungi_bgc_consolidated.json) it runs on the proteins of the consolidated BGCs and writes {BAKTFOLD_SAMPLE_DIR}/ in the sample; given "
        "--fasta, on the proteins of the FASTA (identifiers of letters, digits and . _ : - only). It keeps every hit at E <= 1e-3 (up to 1000 a query and database) and transfers no label: a hit is a "
        "similar fold, not an annotation, and no threshold, class or level is applied. ProstT5 always runs on the CPU (about 7 ms a residue on 8 threads, 6 GB resident; the four searches 0.46 s a "
        "query, 7 GB). Writes baktfold.tsv (one line a protein with its hit counts), baktfold_hits_{swissprot,afdbclusters,pdb,cath}.tsv (every hit, sorted), baktfold.json (versions, database, "
        "options, commands, times) and Baktfold's own files (raw/).",
    )
    baktfold_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are searched.",
    )
    baktfold_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to search instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    baktfold_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{BAKTFOLD_SAMPLE_DIR}/.",
    )
    _add_log_dir_option(baktfold_parser, LOGS_BESIDE_BAKTFOLD_INPUT)

    bootstrap_baktfold_parser = subparsers.add_parser(
        "bootstrap-baktfold",
        help=f"Install the Baktfold database {BAKTFOLD_DATABASE_VERSION} (the Zenodo tarball, 8.7 GB, streamed and never stored: 52 files, 11.5 GB) and ProstT5's weights (Rostlab/ProstT5_fp16 at "
        f"{PROSTT5_COMMIT[:10]}, 5.6 GB) into third_party/baktfold, each file verified against its pinned size and sha256 (installation only; never `baktfold install`; the environment comes from "
        "`funsuite setup --tools baktfold`). --from-dir registers an existing copy instead and downloads nothing.",
    )
    bootstrap_baktfold_parser.add_argument(
        "--from-dir",
        dest="baktfold_from_dir",
        default=None,
        metavar="DIR",
        help="Register an existing Baktfold database directory (the one `baktfold install` made, or another asset root) after every file matches its pinned size and sha256; nothing is downloaded. "
        "Files are hard-linked when on the same disk, else copied.",
    )
    _add_log_dir_option(bootstrap_baktfold_parser, LOGS_IN_CWD)

    # FunVFPred (T683, board decision 79): the animal / human-track virulence classifier, standalone; BGC Annotate's funvfpred annotator runs it on every protein of the scope
    # under --host-context animal or both.
    funvfpred_parser = subparsers.add_parser(
        "funvfpred",
        help=f"Run FunVFPred {FUNVFPRED_VERSION} (Kaur & Acharya, iScience 2026; a random forest of 100 trees on the amino-acid composition, a dipeptide deviation and the UniRep "
        "embedding of a protein, trained on virulence factors of eight Candida species) on proteins, offline, with the files and the helper environment `funsuite setup --tools "
        "funvfpred` installs. Given a sample directory (or its fungi_bgc_consolidated.json) it runs on the proteins of the consolidated BGCs, as BGC Annotate's funvfpred "
        f"annotator does, and writes {FUNVFPRED_SAMPLE_DIR}/ in the sample; given --fasta, on the proteins of the FASTA. FunVFPred was trained on Candida (Saccharomycotina) and "
        "evaluated on one Pezizomycotina species, Aspergillus fumigatus, at a 1:1 class ratio: its probability is not a probability at natural prevalence and a call is evidence of "
        "a candidate, never a finding. The command does not apply the annotator's host gate (host context animal or both) and says so in funvfpred.json. About 7 ms a residue on "
        "one CPU. Answers with the forest FunSuite retrained at setup from the repository's MIT-licensed feature matrix (--model authors: the file the authors publish without a "
        "licence). Writes funvfpred.tsv (the forest's label and probabilities), funvfpred_scores.tsv (accession and probability, the table the virulence calibration reads with "
        "--scores), funvfpred.json and the driver's whole answer (raw/).",
    )
    funvfpred_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="A sample results directory (e.g. results/NC_007199.1) or its consolidated JSON: its BGC proteins are run.",
    )
    funvfpred_parser.add_argument(
        "--fasta",
        "-f",
        default=None,
        help="A protein FASTA to run instead of a sample (the first word of each header is the identifier); needs --output.",
    )
    funvfpred_parser.add_argument(
        "--output",
        "-o",
        dest="output_dir",
        default=None,
        help=f"Output directory (created). Default for a sample: <sample>/{FUNVFPRED_SAMPLE_DIR}/.",
    )
    funvfpred_parser.add_argument(
        "--model",
        choices=FUNVFPRED_MODEL_KINDS,
        default=None,
        help="The forest that answers: 'retrained' (the default: the forest FunSuite fits at setup from the MIT-licensed feature matrix of the FunVFPred repository, the one the "
        "pipeline uses) or 'authors' (the rf_model.joblib the authors publish in FunVFPred-GUI, which states no licence; kept installed for comparison). The record, "
        "funvfpred.json, names the forest, its sha256 and its licence.",
    )
    funvfpred_parser.add_argument(
        "--training-overlap",
        choices=FUNVFPRED_OVERLAP_SCOPES,
        default=None,
        help="Also declare, for each protein, whether it is identical or close to a protein FunVFPred was trained on (stratum identical_or_near: >= 95 %% identity and >= 90 %% "
        "coverage of both proteins (the smaller of the two); homologous: >= 40 %% and >= 60 %%; none), and write funvfpred_training_overlap.tsv, the table the virulence calibration reads with --overlap. "
        "'all' compares with the authors' 1,232 proteins, 'training' with the 862 the forests were fitted on. Searches with the DIAMOND of funsuite-mibig-blast; needs no download.",
    )
    _add_log_dir_option(funvfpred_parser, LOGS_BESIDE_FUNVFPRED_INPUT)

    bootstrap_funvfpred_parser = subparsers.add_parser(
        "bootstrap-funvfpred",
        help=f"Download FunVFPred's code (commit {FUNVFPRED_COMMIT[:10]} of its repository), the authors' trained random forest (their FunVFPred-GUI repository), the UniRep "
        "babbler-1900 files TAPE would otherwise download at run time and the repository's training material (the feature matrix, the authors' split and the training script; "
        "90 MB in all) into third_party/funvfpred, each verified against its pinned size and sha256, and retrain the forest from the MIT-licensed feature matrix in the helper "
        "environment (installation only; the environment comes from `funsuite setup --tools funvfpred`).",
    )
    _add_log_dir_option(bootstrap_funvfpred_parser, LOGS_IN_CWD)

    bootstrap_paras_parser = subparsers.add_parser(
        "bootstrap-paras",
        help="Download the PARAS / PARASECT models of Zenodo record 18682178 into third_party/paras and verify their "
        "sha256 (installation only; the environment comes from `funsuite setup --tools paras`).",
    )
    _add_log_dir_option(bootstrap_paras_parser, LOGS_IN_CWD)

    bootstrap_contp_parser = subparsers.add_parser(
        "bootstrap-contp",
        help="Download the ten files of ConTP v1.0.0 (two 5.7 MB checkpoints, the class prototypes, the label maps, upstream's model class and the licence) into "
        "third_party/contp and ESM-2 650M into torch's hub cache, each verified against its pinned size and sha256, and print ConTP's non-commercial "
        "licence notice (installation only; the environment comes from `funsuite setup --tools contp`).",
    )
    _add_log_dir_option(bootstrap_contp_parser, LOGS_IN_CWD)

    # No bootstrap-geneml (as for FunBGCeX, T74): geneML has nothing to download, its trained model is a file of the wheel the helper
    # environment installs (hash-checked by geneml.post-deploy.sh); `funsuite setup --tools geneml` verifies it.
    bootstrap_tiberius_parser = subparsers.add_parser(
        "bootstrap-tiberius",
        help="Download the Tiberius `fungi` weights (fungi.tar.gz, 29,803,826 bytes) and two files of the v2.0.9 tag (model_cfg/fungi.yaml and the "
        "MIT LICENSE) into third_party/tiberius, each verified against its pinned size and sha256, and print the notice that the weight file's "
        "licence is not stated (installation only; the environment comes from `funsuite setup --tools tiberius`).",
    )
    _add_log_dir_option(bootstrap_tiberius_parser, LOGS_IN_CWD)

    bootstrap_vipsania_parser = subparsers.add_parser(
        "bootstrap-vipsania",
        help="Download the Vipsania `fh1kg88z` model (latest_checkpoint.weights.h5, 100,848,920 bytes, and config.json) into third_party/vipsania, each verified against "
        "its pinned size and sha256, and print the notice that the weights' licence is not stated (installation only; the environment comes from "
        "`funsuite setup --tools vipsania`).",
    )
    _add_log_dir_option(bootstrap_vipsania_parser, LOGS_IN_CWD)

    bootstrap_helixer_parser = subparsers.add_parser(
        "bootstrap-helixer",
        help="Download the Helixer fungi_v0.3_a_0100 model (Zenodo record 10836346, 25,089,032 bytes, CC-BY-4.0) into third_party/helixer, verified against its pinned size and sha256 "
        "(installation only; the environment, HelixerPost included, comes from `funsuite setup --tools helixer`).",
    )
    _add_log_dir_option(bootstrap_helixer_parser, LOGS_IN_CWD)

    bootstrap_annevo_parser = subparsers.add_parser(
        "bootstrap-annevo",
        help="Fetch ANNEVO v2.3.2's code and Fungi model (13 files, 59 MB) from the pinned commit of xjtu-omics/ANNEVO into third_party/annevo, each verified against its pinned size and sha256, "
        "after printing its licence (ANNEVO Non-Commercial License v1.0: academic institutions and non-profit organizations, non-commercial research) (installation only; the environment comes "
        "from `funsuite setup --tools annevo`; `funsuite setup --skip annevo` opts out).",
    )
    _add_log_dir_option(bootstrap_annevo_parser, LOGS_IN_CWD)

    bootstrap_orthodb_parser = subparsers.add_parser(
        "bootstrap-orthodb-pezizomycotina",
        help="Build Gene Prediction's OrthoDB v13.0 Pezizomycotina partition (1,425 organisms, 16,547,483 proteins, 8,269,117,541 bytes, md5 "
        "b5c7a3ed8ab185401e76dc6c11089494) in third_party/orthodb (FUNSUITE_ORTHODB_DIR): stream the official odb13v0_aa_fasta.gz (39.2 GB) through "
        "md5, gunzip and the pinned organism list in one pass, or register an existing file with --from-file (installation only; CC-BY-4.0).",
    )
    bootstrap_orthodb_parser.add_argument(
        "--from-file",
        default=None,
        metavar="PATH",
        help="Register an existing Pezizomycotina_odb13.fa after its md5 check (b5c7a3ed8ab185401e76dc6c11089494); nothing is downloaded.",
    )
    bootstrap_orthodb_parser.add_argument(
        "--keep-source",
        action="store_true",
        help="Store the 39.2 GB archive (resumable) instead of streaming it without writing it. Needs 39.2 GB more free disk space.",
    )
    _add_log_dir_option(bootstrap_orthodb_parser, LOGS_IN_CWD)

    bootstrap_hitec_parser = subparsers.add_parser(
        "bootstrap-hitec",
        help="Download the HIT-EC v2.0.0 checkpoint (model.ckpt, 445,155,959 bytes) and keep four files of the tag's code archive in "
        "third_party/hitec, each verified against its pinned size and sha256 (installation only; the environment comes from "
        "`funsuite setup --tools hitec`).",
    )
    _add_log_dir_option(bootstrap_hitec_parser, LOGS_IN_CWD)

    bootstrap_npclassifier_parser = subparsers.add_parser(
        "bootstrap-npclassifier",
        help="Clone NP-Classifier at its pinned commit into third_party/npclassifier and download its three Keras models from Zenodo (installation only).",
    )
    _add_log_dir_option(bootstrap_npclassifier_parser, LOGS_IN_CWD)

    # Chemical Classification
    classify_parser = subparsers.add_parser(
        "chemical-classification",
        help=f"{step_title(CHEMICAL_CLASSIFICATION)}: NPClassifier pathway/superclass/class (upstream NP-Classifier, run locally in funsuite-npclassifier) and ClassyFire ChemOnt kingdom/superclass/class/subclass (REST service, RDKit InChIKey) of the predicted SMILES, MIBiG-hit chemical class and a FunSuite rule-based class label per BGC, plus, only when asked for (both opt-in), the CHAMOIS ChemOnt classes predicted from the genes of each region (--chamois; upstream chamois predict, run locally) and the BGC-MAC secondary opinion (--bgc-mac; its measured correctness is in that option's help).",
    )
    classify_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="Path to sample results directory (e.g. results/GCA_014839625.1), chemical_structure.json, or consolidated JSON.",
    )
    classify_parser.add_argument(
        "-i",
        "--input",
        dest="input_path",
        default=None,
        help="Explicit path to chemical_structure.json, fungi_bgc_consolidated.json, or sample directory.",
    )
    classify_parser.add_argument(
        "-o",
        "--output",
        dest="output_path",
        default=None,
        help="Output path for chemical_classification.json (defaults to <sample_dir>/chemical_classification/chemical_classification.json).",
    )
    classify_parser.add_argument(
        "--output-tsv",
        dest="output_tsv",
        default=None,
        help="Custom output path for chemical_classification.tsv (defaults to <sample_dir>/chemical_classification/chemical_classification.tsv).",
    )
    classify_parser.add_argument(
        "--bgc-mac",
        dest="bgc_mac",
        action="store_true",
        default=False,
        help="Also run BGC-MAC, the attention-ensemble biosynthetic class (opt-in, off by default; "
        "upstream's code in the funsuite-bgc-mac-map env that FUNSUITE_BGC_MAC_MAP_ENV names, the web never runs it). "
        "Measured correctness: "
        + BGC_MAC_CORRECTNESS_NOTE
        + " Without this flag no BGC-MAC run happens, every bgc_mac_* field stays null and the report says "
        "metadata.bgc_mac = not_requested.",
    )
    # BGC-MAC was on by default until decision 55 (T455). The flag stays as an accepted no-op that says so, so that a
    # script written for the old default does not break; asking for both is a contradiction and is refused.
    classify_parser.add_argument(
        "--skip-bgc-mac",
        action="store_true",
        default=False,
        help="Accepted and ignored: BGC-MAC is off unless --bgc-mac asks for it, so there is nothing to skip. "
        "Kept so that existing command lines keep working.",
    )
    classify_parser.add_argument(
        "--skip-npclassifier",
        action="store_true",
        default=False,
        help="Do not run NP-Classifier; the npclassifier_* fields stay null.",
    )
    _add_npclassifier_options(classify_parser, prefix="--npclassifier-")
    classify_parser.add_argument(
        "--skip-classyfire",
        action="store_true",
        default=False,
        help="Make no ClassyFire request (offline hosts); the classyfire_* fields stay null.",
    )
    _add_classyfire_options(classify_parser, prefix="--classyfire-")
    classify_parser.add_argument(
        "--chamois",
        dest="chamois",
        action="store_true",
        default=False,
        help="Also predict ChemOnt classes from the genes of each region with CHAMOIS (opt-in, off "
        "by default; upstream `chamois predict --cds`, run locally in the funsuite-chamois env that "
        "FUNSUITE_CHAMOIS_ENV names: nothing is sent anywhere). Without this flag no CHAMOIS run "
        "happens, every chamois block stays null and the report says 'not requested'.",
    )
    # Removed in T101 (decision 15): CHAMOIS is off unless asked for. The hidden flag stays only so
    # that an old command line fails loudly, naming --chamois, instead of silently changing meaning.
    classify_parser.add_argument(
        "--skip-chamois",
        dest="skip_chamois_removed",
        action="store_true",
        default=False,
        help=argparse.SUPPRESS,
    )
    _add_log_dir_option(classify_parser, LOGS_BESIDE_REPORT)

    # Bioactivity & Properties
    bioactivity_parser = subparsers.add_parser(
        "bioactivity-properties",
        help=(
            f"{step_title(BIOACTIVITY_PROPERTIES)}: ADMET-AI (upstream admet_predict: logP, TPSA, "
            "HBD/HBA, QED, Lipinski and the TDC ADMET endpoints) and PIKAChU molecular weight per "
            "predicted SMILES, plus, only with --deeppk, the Deep-PK web service's 73 "
            "pharmacokinetic and toxicity endpoints (opt-in: the SMILES are sent to the University "
            "of Queensland server; nothing is sent without it). The bioactivity propensity scores "
            "are null (not_computed): no predictor is wired."
        ),
    )
    bioactivity_parser.add_argument(
        "sample_dir_or_input",
        nargs="?",
        default=None,
        help="Path to a sample results directory or to its BGC Mining, Chemical Structure or Chemical Classification JSON report.",
    )
    bioactivity_parser.add_argument(
        "-i",
        "--input",
        dest="input_path",
        default=None,
        help="Explicit input file or directory.",
    )
    bioactivity_parser.add_argument(
        "-o",
        "--output",
        dest="output_path",
        default=None,
        help="Output path for bioactivity_properties.json or predictions.tsv.",
    )
    bioactivity_parser.add_argument(
        "--output-tsv",
        dest="output_tsv",
        default=None,
        help="Custom output path for bioactivity_predictions.tsv.",
    )
    bioactivity_parser.add_argument(
        "--skip-admet-ai",
        dest="skip_admet_ai",
        action="store_true",
        help="Do not run ADMET-AI (e.g. without the funsuite-admet-ai env that FUNSUITE_ADMET_AI_ENV "
        "names): logP, TPSA, HBD/HBA, "
        "QED and Lipinski stay null (not_computed); only the PIKAChU molecular weight is computed.",
    )
    bioactivity_parser.add_argument(
        "--deeppk",
        dest="deeppk",
        action="store_true",
        help="Also predict the 73 pharmacokinetic and toxicity endpoints with the Deep-PK web "
        "service (opt-in, off by default). This SENDS the unique predicted SMILES to the "
        "University of Queensland server (biosig.lab.uq.edu.au/deeppk), which keeps submitted "
        "molecules for 7 days; without this flag nothing is sent and every deeppk block stays "
        "null, reported as 'not requested'. The --deeppk-* options need it.",
    )
    # Removed in T95 (decision 15): Deep-PK is off unless asked for. The hidden flag stays only so
    # that an old command line fails loudly, naming --deeppk, instead of silently changing meaning.
    bioactivity_parser.add_argument(
        "--skip-deeppk",
        dest="skip_deeppk_removed",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    _add_deeppk_options(bioactivity_parser, prefix="--deeppk-")
    _add_log_dir_option(bioactivity_parser, LOGS_BESIDE_REPORT)

    # The merged dataset (T368, board decision 51): the one write of what `GET /api/results` serves, for a CLI tree
    merge_parser = subparsers.add_parser(
        "merge-reports",
        help=(
            f"Merge the reports of the steps that have run into one dataset: {step_title(BGC_MINING)}'s consolidated report with "
            f"the gene and BGC summaries of {step_title(BGC_ANNOTATE)} and the records of {step_title(CHEMICAL_STRUCTURE)}, "
            f"{step_title(CHEMICAL_CLASSIFICATION)} and {step_title(BIOACTIVITY_PROPERTIES)} (the reports that exist in the "
            f"sample's directory; a step that has not run is skipped), written to {MERGED_DATASET_REPORT.as_posix()} in the "
            "sample directory: the dataset the web app serves, on disk. A web job and the Snakemake rule merged_dataset write the "
            "same file. consolidated/ is never rewritten. No tool runs."
        ),
    )
    merge_parser.add_argument(
        "sample_dir_or_json",
        nargs="?",
        default=None,
        help="Path to a sample results directory (e.g. results/NC_007199.1) or its consolidated JSON file.",
    )
    merge_parser.add_argument(
        "-i",
        "--input",
        dest="input_path",
        default=None,
        help="Explicit path to fungi_bgc_consolidated.json or sample directory.",
    )
    merge_parser.add_argument(
        "-o",
        "--output",
        dest="output_path",
        default=None,
        help=f"Output path for the merged dataset (defaults to <sample_dir>/{MERGED_DATASET_REPORT.as_posix()}).",
    )
    _add_log_dir_option(merge_parser, LOGS_BESIDE_REPORT)

    # The layout of a results tree (T612, board decision 70): the manifest and the move of a finished tree into layout 2
    results_parser = subparsers.add_parser(
        "results",
        help=(
            "Work on a results tree: `results migrate <sample dir>` moves a finished tree written in the earlier layout into the sortable layout 2 "
            "(a_input ... h_final_output, results_manifest.json; nothing is deleted, a second copy goes to trash_to_review/), "
            "`results manifest <sample dir>` writes results_manifest.json (sha256 of every file outside z_work/ and trash_to_review/; `--verify` checks it). No tool runs."
        ),
    )
    results_parser.add_argument("action", choices=("migrate", "manifest", "clean-work"), help="migrate: move the tree into layout 2; manifest: write results_manifest.json; clean-work: empty z_work/ (working data a step left; nothing else is touched).")
    results_parser.add_argument("sample_dir", help="A sample results directory (e.g. results/NC_007199.1).")
    results_parser.add_argument("--dry-run", action="store_true", help="migrate: print the moves and change nothing.")
    results_parser.add_argument("--verify", action="store_true", help="manifest: write nothing; compare the tree with its results_manifest.json (sizes and sha256 outside z_work/ and trash_to_review/) and exit 1 on a missing, changed or added file.")

    # The deliverables of a sample (T620, T612 part c)
    export_parser = subparsers.add_parser(
        "export",
        help=(
            "Write <sample dir>/h_final_output/ from the merged report: <sample>.json (the report plus final_report), bgc_summary.tsv (one row per BGC across the steps, with the curated-match "
            "label and compounds), compounds.tsv, genes.tsv, genome_summary.tsv (one wide row), README.txt and manifest.tsv. Reads the tree through the layout resolver; no tool runs."
        ),
    )
    export_parser.add_argument("sample_dir", help="A sample results directory (e.g. results/NC_007199.1) that holds the merged report (`funsuite merge-reports`).")
    export_parser.add_argument("--clean-work", action="store_true", help="After the export, empty z_work/ (the working data steps kept: f-BGM's staging ...). Kept by default; never exported or zipped.")

    # The join of Chemical Structure and BGC Annotate (T602, board decision 68 D-C1, the user's decision of 2026-10-31, "join after both")
    join_parser = subparsers.add_parser(
        "curated-join",
        help=(
            f"Join {step_title(CHEMICAL_STRUCTURE)} and {step_title(BGC_ANNOTATE)} once both have ended: the structure of record of each BGC (the curated compound set of an S1 match, the reference "
            f"compound of an S2 match as an analogue, else the predicted structure), the curated structures with their origin and the curated A-domain substrates, written to "
            f"{STRUCTURE_OF_RECORD_REPORT.as_posix()}, and the benchmark of the prediction against the curated compounds ({CURATED_VS_PREDICTED_TABLE.as_posix()}: formula, skeleton and Morgan Tanimoto). "
            f"{step_title(CHEMICAL_STRUCTURE)}'s own report is never rewritten; {step_title(CHEMICAL_CLASSIFICATION)} and {step_title(BIOACTIVITY_PROPERTIES)} wait for the join and never send "
            "the predicted scaffold of a curated BGC to an external service. A BGC whose curated A-domain architecture matched is also re-assembled with MIBiG's substrates by RAIChU (one subprocess "
            "of funsuite-raichu, a ranked alternative; --skip-reassembly leaves it out). Nothing is downloaded."
        ),
    )
    join_parser.add_argument(
        "sample_dir_or_json",
        help=f"A sample results directory (e.g. results/NC_007199.1) holding {CHEMICAL_STRUCTURE_REPORT.as_posix()} and {BGC_ANNOTATE_REPORT.as_posix()}.",
    )
    join_parser.add_argument(
        "--skip-reassembly",
        action="store_true",
        help=(
            "Do not re-assemble the structure of a BGC whose curated A-domain architecture matched with MIBiG's substrates. By default the join runs RAIChU once, as a subprocess of the "
            "funsuite-raichu environment (FUNSUITE_RAICHU_ENV), for every such BGC and records the result as a ranked alternative (`curated_reassembly`, never the headline, never scored); "
            "a missing environment stops the join before anything is written. With this option each due BGC records `not_requested`."
        ),
    )
    _add_log_dir_option(join_parser, LOGS_BESIDE_REPORT)

    bigscape_parser = subparsers.add_parser(
        "bigscape",
        help="Run BiG-SCAPE 2 GCF clustering on the GenBank files of a directory or sample.",
    )
    bigscape_parser.add_argument(
        "input_path",
        help=(
            "Directory containing BGC GenBank (.gbk) files, or a sample results directory. Every "
            ".gbk below it is read except those in the results directories of other steps "
            "(consolidated/, bigscape/, predicted_bgcs/, mibig_blast/, corefinder/, logs/, bgc_annotate/, "
            "chemical_structure/, chemical_classification/, bioactivity_properties/, and the last three's names before "
            "the five-step renumbering: structures/, classification/, bioactivity/), antiSMASH's combined GenBank of the "
            "annotated input (its name is the input file's; BiG-SCAPE refuses it when it holds "
            "several regions and reads its first record only), and any file whose bytes equal "
            "those of one already selected (FunBGCeX writes each BGC twice); the files read are "
            "copied to <output-dir>/funsuite_input/."
        ),
    )
    bigscape_parser.add_argument(
        "--only",
        default=None,
        metavar="DIR[,DIR...]",
        help=(
            "Read only the .gbk files below these directories of input_path (names or paths "
            "relative to it, e.g. antismash,funbgcex); every other directory of input_path is "
            "left out and reported. The Snakemake bigscape_clustering rule passes the mining "
            "directories it declares, so a tool that is no longer active but whose directory an "
            "earlier run left on disk is not read. A named directory that does not exist is an error. "
            "Default: every directory of input_path."
        ),
    )
    bigscape_parser.add_argument(
        "--output-dir",
        default=None,
        help="Directory for BiG-SCAPE output (default: <input_path>/bigscape).",
    )
    bigscape_parser.add_argument(
        "--pfam-path",
        default=None,
        help=(
            "Pressed Pfam-A.hmm to use instead of the installed one. Used alone, never replaced "
            "by a default; exported as FUNSUITE_PFAM_PATH for the pre-flight check."
        ),
    )
    _add_cpus_option(bigscape_parser, "for BiG-SCAPE (--cores)")
    bigscape_parser.add_argument(
        "--cutoff",
        type=float,
        default=TOOL_DEFAULTS["bigscape"]["cutoff"],
        help="Clustering cutoff distance, BiG-SCAPE --gcf-cutoffs (default: %(default)s).",
    )
    bigscape_parser.add_argument(
        "--classify",
        choices=BIGSCAPE_CLASSIFY_CHOICES,
        default=TOOL_DEFAULTS["bigscape"]["classify"],
        help="BiG-SCAPE --classify binning mode (default: %(default)s; category is the upstream default).",
    )
    bigscape_parser.add_argument(
        "--label",
        default="funsuite",
        help=(
            "BiG-SCAPE run label; the run is written to "
            "output_files/<label>_<YYYY-MM-DD_HH-MM-SS>_c<cutoff>/ (default: funsuite)."
        ),
    )
    _add_log_dir_option(bigscape_parser, _logs_beside_argument("input_path"))

    bootstrap_bs_parser = subparsers.add_parser(
        "bootstrap-bigscape",
        help="Verify and configure BiG-SCAPE 2 binary and Pfam database assets.",
    )
    _add_log_dir_option(bootstrap_bs_parser, LOGS_IN_CWD)

    mibig_parser = subparsers.add_parser(
        "mibig-blast",
        help=(
            "DIAMOND blastp of candidate BGCs against antiSMASH's KnownClusterBlast MIBiG "
            "database, ranked with antiSMASH 8.0.4's KnownClusterBlast scoring "
            "(upstream:antismash-kcb-algorithm@8.0.4)."
        ),
    )
    mibig_parser.add_argument(
        "input_path",
        help="Directory containing candidate BGCs or sample results.",
    )
    mibig_parser.add_argument(
        "--output-dir",
        default=None,
        help=(
            "Directory that receives the summary <sample>_mibig_blast.tsv and .json, and nothing "
            "else (default: <input_path>/mibig_blast). No consensus merge is run: use "
            "`funsuite consolidate` for the consolidated/ set."
        ),
    )
    mibig_parser.add_argument(
        "--mibig-dir",
        default=None,
        help=(
            "KnownClusterBlast database: the directory holding proteins.dmnd and clusters.txt, "
            "or an antiSMASH database root (antiSMASH's --databases; the newest "
            "knownclusterblast/<version> is used). It is used alone, never replaced by a default. "
            "Default: FUNSUITE_MIBIG_DIR, else the antiSMASH database root 'funsuite setup' "
            "filled."
        ),
    )
    mibig_parser.add_argument(
        "--only",
        default=None,
        metavar="DIR[,DIR...]",
        help=(
            "Search only the candidate BGCs of the tool predictions in these directories of "
            "input_path (names or paths relative to it, e.g. antismash,funbgcex), as "
            "`funsuite consolidate --only` reads them; every other directory of input_path is left "
            "unread. The Snakemake mibig_blast rule passes the directories it declares, so a tool "
            "that is no longer active but whose directory an earlier run left on disk is not "
            "searched as a current result, and the summary matches the search consolidation makes "
            "(which then reuses it). Directories of other steps and of consolidation itself "
            "(consolidated/, corefinder/, ...) are never read as predictions, named or not. A named "
            "directory that does not exist is an error. The names are recorded as search.only of "
            "the summary. Default: every tool directory of input_path."
        ),
    )
    _add_cpus_option(mibig_parser, "for DIAMOND BLAST (--threads)")
    mibig_parser.add_argument(
        "--evalue",
        type=float,
        default=TOOL_DEFAULTS["mibig_blast"]["evalue"],
        help=(
            "E-value threshold for DIAMOND BLAST (default: %(default)s, antiSMASH's fixed value; "
            "another value makes the ranking differ from antiSMASH's)."
        ),
    )
    _add_log_dir_option(mibig_parser, _logs_beside_argument("input_path"))
    # Fungal RiPP Precursor & Structure Predictor Command
    ripp_parser = subparsers.add_parser(
        "ripp",
        help=(
            "Fungal RiPP precursor hunter (FunSuite heuristic, unbenchmarked: family and "
            "cleavage are hypotheses) plus RAIChU linear core-peptide assembly (SMILES/SVG)."
        ),
    )
    ripp_parser.add_argument(
        "gbk",
        help="Path to regional GenBank file (.gbk, .gbff).",
    )
    ripp_parser.add_argument(
        "--svg-dir",
        dest="svg_dir",
        default=None,
        help="Optional directory to save rendered vector SVG diagrams.",
    )
    ripp_parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Optional output JSON path. Defaults to stdout.",
    )
    _add_log_dir_option(ripp_parser, LOGS_BESIDE_OUTPUT_FILE)

    # BGC-MAC Standalone Command
    mac_parser = subparsers.add_parser(
        "bgc-mac",
        help="BGC-MAC: Attention-based classification of BGCs into 6 biosynthetic classes. Measured correctness: " + BGC_MAC_CORRECTNESS_NOTE,
        description="BGC-MAC: Attention-based classification of BGCs into 6 biosynthetic classes. Measured correctness: "
        + BGC_MAC_CORRECTNESS_NOTE,
    )
    mac_parser.add_argument(
        "gbk",
        help="Path to BGC GenBank file (.gbk) or directory containing .gbk files.",
    )
    mac_parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Optional output file path (JSON or TSV). Defaults to stdout.",
    )
    mac_parser.add_argument(
        "--cache-dir",
        default=None,
        help="Directory to store/load cached ESM-2 embeddings.",
    )
    mac_parser.add_argument(
        "--upstream-cli",
        action="store_true",
        help="Ground-truth mode: run upstream's experiment/predict_new.py as a subprocess and parse "
        "its MAC_*.csv instead of scoring through the batch driver (both run with the interpreter "
        "of FUNSUITE_BGC_MAC_MAP_ENV, conda env funsuite-bgc-mac-map).",
    )
    _add_log_dir_option(mac_parser, LOGS_BESIDE_OUTPUT_FILE)

    # BGC-MAP Standalone Command
    map_parser = subparsers.add_parser(
        "bgc-map",
        help="BGC-MAP: Cross-modal biosynthetic gene cluster to chemical structure matching. " + BGC_MAP_TRAINING_CAVEAT,
        description="BGC-MAP: Cross-modal biosynthetic gene cluster to chemical structure matching. " + BGC_MAP_TRAINING_CAVEAT,
    )
    map_parser.add_argument(
        "gbk",
        help="Path to BGC GenBank file (.gbk).",
    )
    map_parser.add_argument(
        "--smiles",
        default=None,
        help="Candidate chemical structure SMILES string.",
    )
    map_parser.add_argument(
        "--smiles-file",
        default=None,
        help="Path to text/TSV file containing candidate SMILES strings (one per line).",
    )
    map_parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Optional output file path (JSON or TSV). Defaults to stdout.",
    )
    map_parser.add_argument(
        "--cache-dir",
        default=None,
        help="Directory to store/load cached ESM-2 embeddings.",
    )
    map_parser.add_argument(
        "--upstream-cli",
        action="store_true",
        help="Ground-truth mode: run upstream's experiment/predict_new.py (--ckpt MAP_default) as a "
        "subprocess and parse its MAP_*.csv instead of scoring through the batch driver (both run "
        "with the interpreter of FUNSUITE_BGC_MAC_MAP_ENV, conda env funsuite-bgc-mac-map).",
    )
    _add_log_dir_option(map_parser, LOGS_BESIDE_OUTPUT_FILE)

    # NPClassifier Standalone Command (T38)
    np_parser = subparsers.add_parser(
        "npclassifier",
        help="NPClassifier: natural-product pathway/superclass/class of SMILES with upstream "
        "NP-Classifier (Kim et al. 2021), run locally in the funsuite-npclassifier environment "
        "(one driver process, models loaded once; no service, no network).",
    )
    np_parser.add_argument(
        "--smiles",
        default=None,
        help="One SMILES string to classify.",
    )
    np_parser.add_argument(
        "-i",
        "--input",
        dest="input_path",
        default=None,
        help="Chemical Structure predictions JSON, BGC Mining consolidated JSON, Chemical Classification report, or a text file "
        "with one SMILES per line (first token; '#' lines ignored).",
    )
    np_parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output JSON path (results + failures). Defaults to stdout.",
    )
    _add_npclassifier_options(np_parser, prefix="--")
    _add_log_dir_option(np_parser, LOGS_BESIDE_OUTPUT_FILE)

    # ClassyFire Standalone Command (T39)
    cf_parser = subparsers.add_parser(
        "classyfire",
        help="ClassyFire: ChemOnt kingdom/superclass/class/subclass of SMILES from the ClassyFire REST "
        "service (Djoumbou Feunang et al. 2016): RDKit InChIKey, entity lookup on the Fiehn HTTPS "
        "mirror then the Wishart origin, query submission on a miss; cached on disk.",
    )
    cf_parser.add_argument(
        "--smiles",
        default=None,
        help="One SMILES string to classify.",
    )
    cf_parser.add_argument(
        "-i",
        "--input",
        dest="input_path",
        default=None,
        help="Chemical Structure predictions JSON, BGC Mining consolidated JSON, Chemical Classification report, or a text file "
        "with one SMILES per line (first token; '#' lines ignored).",
    )
    cf_parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output JSON path (results + failures). Defaults to stdout.",
    )
    _add_classyfire_options(cf_parser, prefix="--")
    _add_log_dir_option(cf_parser, LOGS_BESIDE_OUTPUT_FILE)

    # Deep-PK Standalone Command (T91)
    deeppk_parser = subparsers.add_parser(
        "deeppk",
        help="Deep-PK: 73 pharmacokinetic and toxicity endpoints (64 ADMET, 9 general properties) of "
        "SMILES from the Deep-PK web service (Myung et al. 2024): one job over the unique SMILES, "
        "polled to a deadline, cached on disk. The SMILES are sent to the University of Queensland.",
    )
    deeppk_parser.add_argument(
        "--smiles",
        default=None,
        help="One SMILES string to profile.",
    )
    deeppk_parser.add_argument(
        "-i",
        "--input",
        dest="input_path",
        default=None,
        help="Chemical Structure predictions JSON, BGC Mining consolidated JSON, Chemical Classification report, or a text file "
        "with one SMILES per line (first token; '#' lines ignored).",
    )
    deeppk_parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output JSON path (results + failures + jobs). Defaults to stdout.",
    )
    _add_deeppk_options(deeppk_parser, prefix="--")
    _add_log_dir_option(deeppk_parser, LOGS_BESIDE_OUTPUT_FILE)

    # ADMET-AI Standalone Command (T40)
    admet_parser = subparsers.add_parser(
        "admet-ai",
        help="ADMET-AI: RDKit physicochemical block (MW, logP, HBA/HBD, Lipinski, QED, stereo centres, "
        "TPSA, PAINS/BRENK/NIH alerts), TDC ADMET endpoints and DrugBank percentiles of SMILES from "
        "the upstream admet_predict command (Swanson et al. 2024; runs in workflow/envs/admet_ai.yaml).",
    )
    admet_parser.add_argument(
        "--smiles",
        default=None,
        help="One SMILES string to profile.",
    )
    admet_parser.add_argument(
        "-i",
        "--input",
        dest="input_path",
        default=None,
        help="Chemical Structure predictions JSON, BGC Mining consolidated JSON, Chemical Classification report, or a text file "
        "with one SMILES per line (first token; '#' lines ignored).",
    )
    admet_parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output JSON path (results + failures). Defaults to stdout.",
    )
    admet_parser.add_argument(
        "--workdir",
        default=None,
        help="Directory that keeps admet_predict's input/output CSVs (admet_ai_input.csv, "
        "admet_ai_predictions.csv). Default: a temporary directory.",
    )
    admet_parser.add_argument(
        "--num-workers",
        dest="num_workers",
        type=int,
        default=None,
        help="Forwarded as admet_predict --num_workers (data-loader workers; upstream default: 0 on CPU).",
    )
    _add_log_dir_option(admet_parser, LOGS_BESIDE_OUTPUT_FILE)

    # CHAMOIS Standalone Command (T51)
    chamois_parser = subparsers.add_parser(
        "chamois",
        help="CHAMOIS: ChemOnt classes of BGCs predicted from their genes by the upstream "
        "`chamois predict --cds` command (Larralde & Zeller 2025; runs in workflow/envs/chamois.yaml "
        "through FUNSUITE_CHAMOIS_ENV). Every GenBank record is one BGC; every CDS must carry a "
        "/translation (antiSMASH regions do).",
    )
    chamois_parser.add_argument(
        "gbk",
        nargs="+",
        help="Region GenBank file(s), e.g. results/<sample>/antismash/*.region*.gbk.",
    )
    chamois_parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output JSON path (results + failures). Defaults to stdout.",
    )
    chamois_parser.add_argument(
        "--workdir",
        default=None,
        help="Directory that keeps the staged GenBank input, CHAMOIS' HDF5 output and its JSON "
        "export (chamois_input.gbk, chamois_predictions.hdf5, chamois_predictions.json). "
        "Default: a temporary directory.",
    )
    _add_cpus_option(
        chamois_parser,
        "for chamois --jobs (the threads of its HMMER search) and its OpenMP/BLAS pools",
        "--cpus",
        "--jobs",
    )
    _add_log_dir_option(chamois_parser, LOGS_BESIDE_OUTPUT_FILE)

    # Bootstrap BGC-MAC/BGC-MAP Command
    bootstrap_mac_parser = subparsers.add_parser(
        "bootstrap-bgc-mac-map",
        aliases=["bootstrap-bgc-mac", "bootstrap-bgc-map"],
        help="Download and install BGC-MAC/BGC-MAP ensemble checkpoints and ESM-2 weights.",
    )
    _add_log_dir_option(bootstrap_mac_parser, LOGS_IN_CWD)

    setup_parser = subparsers.add_parser(
        "setup",
        help=(
            "Installation: create the tool conda environments, download and configure every "
            "database, model and upstream clone in dependency order, pre-build the Snakemake "
            "rule environments and verify each tool where it runs. Exits 1 if a tool is not ready."
        ),
    )
    setup_parser.add_argument(
        "--check-only",
        action="store_true",
        help="Audit dependencies and assets without downloading or installing (each tool is checked in its own conda env).",
    )
    setup_parser.add_argument(
        "--tools",
        default=None,
        help=(
            "Comma-separated tools to install or check, plus the tools they require "
            "(e.g. 'icsbgc' also installs 'cassis'). Pipeline steps 'structure', 'classify' and "
            "'bioactivity' expand to their tools. Default: every tool. A plain setup skips the "
            "antiSMASH database download when antiSMASH's own `--check-prereqs` passes; naming "
            "'antismash' here always runs the downloader (a checksum pass of every file)."
        ),
    )
    setup_parser.add_argument(
        "--licensed",
        default=None,
        metavar="TOOLS",
        help=(
            "Which licensed tools to use: "
            + ", ".join(LICENSED_TOOLS)
            + " (comma-separated), 'all', 'none', or 'ask' (ask again at the terminal). Setup asks this before it installs anything; "
            "this is the answer when there is no terminal (a script, the Linux host) and it replaces a choice recorded earlier. The tools "
            "listed are the ones you use: the others are not chosen. A tool you choose is required: setup stops, before it installs anything, "
            "if you give no files for it (--licensed-package, FUNSUITE_<TOOL>_PACKAGE or the prompt) and none is installed. The choice is "
            "recorded beside each tool's assets and a later plain 'funsuite setup' keeps it. With no choice recorded, no terminal and no "
            "--licensed, setup stops and names this option. Cannot be combined with --check-only, which prints the recorded choice."
        ),
    )
    setup_parser.add_argument(
        "--licensed-package",
        dest="licensed_packages",
        action="append",
        default=[],
        metavar="TOOL=DIR",
        help=(
            "Give the files of a licensed tool you use: your own copy (repeatable): "
            + ", ".join(LICENSED_TOOLS)
            + ". DIR is the directory you extracted from the licensor's archive (SignalP 6: the one holding "
            "signalp-6-package/; DeepLoc 2.1: deeploc2_package; Phobius 1.01: the one holding phobius/, which "
            "'tar -zxf phobius101_linux.tgz' makes; TargetP 2.0: the one holding targetp-2.0/, which 'tar -xzf targetp-2.0.Linux.tar.gz' makes: the Linux build, also on a Mac, where it runs in a container; put DTU's emailed targetp-2.0_license.txt beside targetp-2.0/ to have it recorded). It is copied into third_party/<tool> with a "
            "manifest; never shipped or downloaded by FunSuite. Default: FUNSUITE_<TOOL>_PACKAGE if set. Naming a copy "
            "chooses the tool (the same as --licensed <tool>). A licensed tool you do not choose is 'not chosen at setup' and "
            "setup still succeeds. Name interproscan in --tools too, so that its licensed.conf names the copy."
        ),
    )
    setup_parser.add_argument(
        "--interproscan-engine",
        dest="interproscan_engine",
        default=None,
        choices=INTERPROSCAN_ENGINE_CHOICES,
        metavar="{" + ",".join(INTERPROSCAN_ENGINE_CHOICES) + "}",
        help=(
            "How the member tools of InterProScan 6 are installed (tool 'interproscan'). 'native': conda environments, no containers (Linux x86_64 "
            "only: refused elsewhere; meant for a host with no usable container engine; DeepTMHMM2 gets its own conda "
            "environment: python 3.12, torch 2.10.0, the package, its checkpoints and ESM-2 650M, about 2.7 GB of downloads). 'docker', 'podman', 'apptainer' or 'singularity': the pinned images, pulled with that "
            "engine (it must answer). 'auto' (the default): what an existing install says; otherwise native on Linux x86_64 and the first usable "
            "container engine elsewhere. The choice is recorded in funsuite_install.json (execution) and choosing another reinstalls the member tools "
            "(the pipeline and the data are kept). Cannot be combined with --check-only."
        ),
    )
    setup_parser.add_argument(
        "--skip",
        default=None,
        metavar="TOOLS",
        help=(
            "Comma-separated tools to opt out of (installed by default; only 'annevo' today: ANNEVO's licence grants use to academic institutions and non-profit organizations "
            "for non-commercial research only). The choice is recorded: Gene Prediction's default strategy then runs without the tool and its report says so, and a later plain "
            "'funsuite setup' keeps it. 'funsuite setup --tools annevo' opts back in. Cannot be combined with --check-only."
        ),
    )
    setup_parser.add_argument(
        "--skip-snakemake-envs",
        action="store_true",
        help=(
            "Do not pre-build Snakemake's rule environments (<repo>/.snakemake/conda). Only for "
            "hosts that never run the Snakemake workflow: 'snakemake --use-conda' would otherwise "
            "build them on its first run."
        ),
    )
    setup_parser.add_argument(
        "--from-file",
        dest="orthodb_from_file",
        default=None,
        metavar="PATH",
        help=(
            "Register an existing OrthoDB v13.0 Pezizomycotina partition (Pezizomycotina_odb13.fa, 8,269,117,541 bytes) for Gene Prediction's protein "
            "evidence instead of building it (tool 'orthodb_pezizomycotina'): its md5 must be b5c7a3ed8ab185401e76dc6c11089494; nothing is "
            "downloaded. It is hard-linked into third_party/orthodb (FUNSUITE_ORTHODB_DIR) when on the same disk, else copied."
        ),
    )
    setup_parser.add_argument(
        "--baktfold-from-dir",
        dest="baktfold_from_dir",
        default=None,
        metavar="DIR",
        help=(
            "Register an existing Baktfold database directory (the one `baktfold install` made, or another asset root; tool 'baktfold') instead of downloading "
            "the 8.7 GB database tarball and the 5.6 GB ProstT5 weights: every file must match its pinned size and sha256; nothing is downloaded. Files are "
            "hard-linked into third_party/baktfold (FUNSUITE_BAKTFOLD_DIR) when on the same disk, else copied."
        ),
    )
    setup_parser.add_argument(
        "--keep-source",
        action="store_true",
        help=(
            "Store the 39.2 GB OrthoDB archive odb13v0_aa_fasta.gz (resumable) while building the Pezizomycotina partition, instead of "
            "streaming it through md5, gunzip and the selection in one pass without ever writing it (the default; tool "
            "'orthodb_pezizomycotina'). Needs 39.2 GB more free disk space."
        ),
    )
    _add_log_dir_option(setup_parser, LOGS_IN_CWD)

    # One time limit per command (T88): it bounds every external program the command runs.
    for command_parser, key, what in (
        (
            mine_parser,
            None,
            "any one tool of this command: each BGC Mining tool run (antiSMASH, f-BGM, FunBGCeX, icsBGC, "
            "CASSIS with all its anchors, SMIPS, starfish) and each of the consolidation's DIAMOND, "
            "BiG-SCAPE and CoreFinder runs gets this limit, it is not one limit for the whole command",
        ),
        (antismash_parser, "antismash", "antiSMASH"),
        (fbgm_parser, "fbgm", "f-BGM"),
        (funbgcex_parser, "funbgcex", "FunBGCeX"),
        (icsbgc_parser, "icsbgc", "the cassis.pl runs of every anchor"),
        (cassis_parser, "cassis", "the cassis.pl runs of every anchor"),
        (smips_parser, "smips", "InterProScan and smips.pl"),
        (interproscan_parser, "interproscan", "the genome-wide InterProScan run"),
        (starfish_parser, "starfish", "the starfish chain"),
        (corefinder_parser, "corefinder", "CoreFinder"),
        (consolidate_parser, "consolidation", "the DIAMOND, BiG-SCAPE and CoreFinder runs of the consolidation"),
        (bigscape_parser, "bigscape", "BiG-SCAPE"),
        (mibig_parser, "mibig_blast", "the DIAMOND search"),
        (annotate_parser, "bgc_annotate", "every annotator run of BGC Annotate"),
        (structure_parser, "chemical_structure", "the BGC-MAP runs of Chemical Structure and, with --engine maspr, its MASPR driver runs"),
        (classify_parser, "chemical_classification", "the BGC-MAC, CHAMOIS and NP-Classifier runs of Chemical Classification (each)"),
        (bioactivity_parser, "bioactivity_properties", "the ADMET-AI run of Bioactivity & Properties"),
        (mac_parser, "bgc_mac_map", "BGC-MAC"),
        (map_parser, "bgc_mac_map", "BGC-MAP"),
        (admet_parser, "admet_ai", "admet_predict"),
        (chamois_parser, "chamois", "chamois predict"),
        (maspr_parser, "maspr", "the MASPR driver run"),
        (np_parser, "npclassifier", "the NP-Classifier driver run"),
        (paras_parser, "paras", "the PARAS driver run"),
        (deeploc2_parser, "deeploc2", "the DeepLoc 2.1 driver run"),
        (refhits_parser, "refhits", "the DIAMOND searches"),
        (eggnog_parser, "eggnog", "the eggNOG-mapper run"),
        (kofamscan_parser, "kofamscan", "the KofamScan run"),
        (cazy_parser, "cazy", "the run_dbcan run"),
        (cupp_parser, "cupp", "the CUPP run"),
        (hitec_parser, "hitec", "the HIT-EC driver run"),
        (contp_parser, "contp", "the ConTP driver run"),
        (merops_parser, "merops", "the DIAMOND search"),
        (tcdb_parser, "tcdb", "the DIAMOND search"),
        (phibase_parser, "phibase", "the DIAMOND searches"),
        (effectorp_parser, "effectorp", "the EffectorP run"),
        (localizer_parser, "localizer", "the LOCALIZER run"),
        (funvfpred_parser, "funvfpred", "the FunVFPred driver run"),
        (baktfold_parser, "baktfold", "the Baktfold run (ProstT5 and the Foldseek searches together)"),
    ):
        _add_timeout_option(command_parser, key, what)

    # The CPU count of the commands that run a torch/BLAS program with no thread option of its
    # own (T100): the count reaches its OpenMP/BLAS pools (and torch's own) instead of a library
    # default below the allocation.
    for command_parser, what in (
        (
            annotate_parser,
            "for the annotators: each chunk of proteins gets every CPU, or one each when its tool runs on one CPU and the chunks run side by side",
        ),
        (corefinder_parser, "for CoreFinder's torch/OpenMP thread pools"),
        (
            structure_parser,
            "for the BGC-MAP driver's and the MASPR driver's torch pools (RAIChU and Stachelhaus-NN are single-threaded Python)",
        ),
        (classify_parser, "for the BGC-MAC driver's torch pools, the NP-Classifier driver's TensorFlow pools and CHAMOIS --jobs"),
        (bioactivity_parser, "for ADMET-AI's torch/OpenMP pools (--num-workers is data-loader processes, not this)"),
        (mac_parser, "for the BGC-MAC driver's torch pools"),
        (map_parser, "for the BGC-MAP driver's torch pools"),
        (admet_parser, "for ADMET-AI's torch/OpenMP pools (--num-workers is data-loader processes, not this)"),
        (maspr_parser, "for the MASPR driver's torch pools"),
        (np_parser, "for the NP-Classifier driver's TensorFlow pools"),
        (paras_parser, "for the PARAS driver's BLAS pools (the forests run on one thread and a fixed seed)"),
        (refhits_parser, "for DIAMOND's --threads"),
        (eggnog_parser, "for eggNOG-mapper's --cpu (DIAMOND's threads and its annotation workers)"),
        (kofamscan_parser, "for KofamScan's --cpu (the number of hmmsearch processes GNU parallel runs at once)"),
        (cazy_parser, "for run_dbcan's --threads (DIAMOND's threads and pyhmmer's CPUs)"),
        (cupp_parser, "for CUPP's --nproc"),
        (hitec_parser, "for the HIT-EC driver's torch pools"),
        (contp_parser, "for the ConTP driver's torch pools"),
        (merops_parser, "for DIAMOND's --threads"),
        (tcdb_parser, "for DIAMOND's --threads"),
        (phibase_parser, "for DIAMOND's --threads"),
        (funvfpred_parser, "for the FunVFPred driver's torch pools (the UniRep recurrence is sequential: 3 threads run 1.7 times as fast as 1)"),
        (baktfold_parser, "for ProstT5's torch pools and Foldseek's --threads (Baktfold's -t; two jobs of 4 threads run 1.3 times as fast as one of 8)"),
    ):
        _add_cpus_option(command_parser, what)
    _add_cpus_option(deeploc2_parser, "for the DeepLoc 2.1 driver's torch pools", "--threads", "--cpus", dest="threads")

    return parser


def run_view(
    results_path: str = "results",
    port: int = 8080,
    host: str = "127.0.0.1",
    upload_dir: str = "uploads",
    no_browser: bool = False,
    source_url: str = DEFAULT_SOURCE_URL,
) -> int:
    """Start local web server and REST API for FunSuite-BGC-NP."""
    return run_server(
        port=port,
        host=host,
        results_dir=results_path,
        upload_dir=upload_dir,
        no_browser=no_browser,
        source_url=source_url,
    )


def _apply_meme_bin_dir(value: str | None) -> None:
    """Make ``--meme-bin-dir`` visible to the shared health gate and the CASSIS wrapper.

    Both resolve the MEME Suite through ``FUNSUITE_MEME_DIR`` (``cassis.meme_bin_dir``),
    so the flag is exported into the environment of this process only; nothing is
    installed or downloaded.
    """
    if value:
        os.environ["FUNSUITE_MEME_DIR"] = str(Path(value).expanduser().resolve())


def _apply_maspr_env(value: str | None) -> None:
    """Make ``--maspr-env`` visible to the shared health gate and the MASPR runner.

    Both resolve the helper environment through ``FUNSUITE_MASPR_ENV`` (``chemical_structure.maspr_env``),
    so the flag is exported into the environment of this process only; nothing is installed
    or downloaded.
    """
    if value:
        os.environ[MASPR_ENV_VAR] = str(Path(value).expanduser().resolve())


def _apply_mibig_dir(value: str | None) -> None:
    """Make ``--mibig-dir`` visible to the shared health gate and the MIBiG search.

    Both resolve the KnownClusterBlast database through ``FUNSUITE_MIBIG_DIR``, so the
    flag is exported into the environment of this process only; nothing is installed or
    downloaded.
    """
    if value:
        os.environ["FUNSUITE_MIBIG_DIR"] = str(Path(value).expanduser().resolve())


def _apply_pfam_path(value: str | None) -> None:
    """Make ``funsuite bigscape --pfam-path`` visible to the shared health gate (T99).

    The gate resolves the Pfam-A.hmm through ``FUNSUITE_PFAM_PATH``, so the flag is exported into
    the environment of this process only; the gate then checks that file (present and pressed)
    rather than the installed default. Nothing is installed or downloaded.
    """
    if value:
        os.environ["FUNSUITE_PFAM_PATH"] = str(Path(value).expanduser().resolve())


def _mibig_dir_arg(value: str | None) -> Path | None:
    """``--mibig-dir`` as the absolute directory the MIBiG search uses alone, or ``None``."""
    return Path(value).expanduser().resolve() if value else None


def _sample_directory_argument(parser: argparse.ArgumentParser, value: str) -> Path:
    """The sample directory of ``consolidate``, ``bigscape`` and ``mibig-blast``, as an absolute path.

    A path that does not exist (a mistyped sample name) or is not a directory is a usage error
    naming it (exit 2), worded as ``funsuite chemical-structure``, ``chemical-classification`` and ``bioactivity-properties`` word a
    missing input (T136) and raised before the reporter, the pre-flight and any work, so it makes
    nothing: no ``logs/``, no ``<sample>/consolidated/``. Before, ``consolidate`` reported
    "Consolidated 0 BGC(s) across 0 tool(s)." and exited 0 after making the directory, and
    ``bigscape`` and ``mibig-blast`` failed with a traceback after their pre-flight (T160).
    """
    path = Path(value).expanduser().resolve()
    if not path.exists():
        parser.error(f"Input path does not exist: {path}")
    if not path.is_dir():
        parser.error(f"Input path is not a directory: {path}")
    return path


def _only_argument(
    parser: argparse.ArgumentParser, value: str | None, input_dir: Path, label: str
) -> list[str] | None:
    """``--only DIR[,DIR...]`` (``funsuite bigscape``, ``consolidate`` and ``mibig-blast``) as a list of names.

    ``None`` when the option is absent: every directory is read. A wrong one (nothing named, a
    directory that is missing or outside ``input_dir``) is a usage error naming it, raised here so
    it fails before the pre-flight, a reporter or any work (T133, T146, T148).
    """
    if value is None:
        return None
    names = [name for name in value.split(",") if name.strip()]
    try:
        declared_directories(input_dir, names, label)
    except (ValueError, FileNotFoundError) as exc:
        parser.error(str(exc))
    return names


def _resolve_consolidated_input(
    parser: argparse.ArgumentParser, raw_input: str, step_dir: Path = CHEMICAL_STRUCTURE_DIR
) -> tuple[Path, Path]:
    """``(fungi_bgc_consolidated.json, <sample>/<step_dir>)`` for a sample directory or a JSON path (``step_dir``:
    the directory of the step that reads it, ``chemical_structure`` or ``bgc_annotate``)."""
    in_p = Path(raw_input).expanduser().resolve()
    if in_p.is_dir():
        for candidate in (locate_in_tree(in_p, BGC_MINING_REPORT), in_p / BGC_MINING_REPORT.name):
            if candidate.is_file():
                return candidate, write_path(in_p, step_dir)
        parser.error(f"Could not locate fungi_bgc_consolidated.json in {in_p}")
    if in_p.is_file():
        sample_dir = in_p.parent.parent if in_p.parent.name in (BGC_MINING_DIR.name, FOLDERS["bgc_mining"]) else in_p.parent
        return in_p, write_path(sample_dir, step_dir)
    parser.error(f"Input path does not exist: {in_p}")
    raise AssertionError("unreachable")  # parser.error exits


def _apply_interproscan(value: str | None) -> None:
    """Make ``--interproscan`` visible to the shared health gate and the SMIPS wrapper.

    Both resolve the InterProScan 6 install through ``FUNSUITE_INTERPROSCAN_DIR``, so the flag is
    exported into the environment of this process only; nothing is installed or downloaded.
    """
    if value:
        os.environ["FUNSUITE_INTERPROSCAN_DIR"] = str(Path(value).expanduser().resolve())


def _gene_prediction_sample_id(args: argparse.Namespace) -> str:
    """The sample a Gene Prediction run belongs to: ``--sample-id`` when given (T552), else the name of the sample folder, else the stem of the ``--assembly`` file
    (``SSB000001.1.gbk`` is ``SSB000001.1``)."""
    if getattr(args, "sample_id", None) is not None:
        return args.sample_id  # named by the caller (T552: the Snakemake sheet's sample_id); `_gene_prediction_command` checked it
    source = Path(args.sample_dir) if args.sample_dir else Path(args.assembly)
    name = source.expanduser().resolve().name if args.sample_dir else source.expanduser().resolve().stem
    return safe_file_name(name)


def _gene_prediction_command(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """``funsuite gene-prediction`` and the standalone ``funsuite geneml`` / ``funsuite tiberius`` (T546, T549, T550, T551): the input guard, the strategy's
    predictor and, for ``gene-prediction``, the intact-model gate that keeps genes.

    ``funsuite geneml`` and ``funsuite tiberius`` are the predictor alone: it runs on the guarded sequence, its own files stay unchanged and every
    transcript it proposed is written as a candidate, and nothing is gated or kept. ``funsuite gene-prediction --strategy geneml|tiberius`` then
    gates the candidates (:mod:`~funsuite_bgc_np.gene_prediction.gate`), gives the kept models their locus tags and writes the GenBank, the GFF3, the
    proteins, the rejections and ``gene_prediction.json`` (:func:`~funsuite_bgc_np.gene_prediction.step.finish_step`). The strategies ``combined`` and ``combined_evm`` (T559) run the stages of
    :func:`~funsuite_bgc_np.gene_prediction.strategies.run_combined_strategy` (:func:`_combined_command`); a registered strategy with no runner fails after the guard. Exit 1: the input was refused, the strategy cannot run or the
    step failed (the predictor failed: the report is written and says so); exit 2 (a usage error): the arguments are inconsistent or the strategy is unknown.
    """
    standalone = args.command != "gene-prediction"  # `funsuite geneml`: the strategy is the predictor's own
    strategy = args.command if standalone else args.strategy
    check_input = bool(getattr(args, "check_input", False))
    # T564: the host-genome models are looked up when the run asks for them (the explicit host, a model file or --use-host-models)
    host_requested = not standalone and bool(args.host_assembly or args.host_models or args.use_host_models)
    # T569/T628: Gene Prediction always runs starfish's six gene families (board decision 72, D1; `--starfish` is accepted and changes nothing: no switch turns it off)
    starfish_requested = not standalone
    if getattr(args, "starfish", False) and not standalone:
        print(STARFISH_ALWAYS_ON_NOTE, file=sys.stderr)
    if bool(args.sample_dir) == bool(args.assembly):
        parser.error("give a sample folder with exactly one GenBank or FASTA file, or --assembly FILE: one of the two")
    if not check_input and not args.output_dir:
        parser.error("--output-dir is required" + ("" if standalone else " (--check-input is the one run that needs none)"))
    sample_id_option = getattr(args, "sample_id", None)
    if sample_id_option is not None and (not sample_id_option or safe_file_name(sample_id_option) != sample_id_option):
        parser.error(
            f"--sample-id {sample_id_option!r}: a sample id names the output files, so it holds letters, digits, '.', '-' and '_' only "
            f"(not {safe_file_name(sample_id_option)!r} instead: a name the step would change is never silently changed)"
        )
    try:
        tools = [] if check_input else required_tools_for_step(GENE_PREDICTION, strategy=strategy, host_models=host_requested, starfish=starfish_requested)
    except ValueError as exc:
        parser.error(str(exc))
    runnable = strategy in runnable_strategies()
    combining = not standalone and is_combining(strategy)
    reporter = _reporter(args)
    # Pre-flight (verify only, no downloads): the predictors of a strategy that can run (setup_tools.required_tools_for_step).
    for tool in tools if runnable else []:
        ensure_tool_ready(tool, reporter=reporter, auto_download=False)
    if starfish_requested and runnable:
        # starfish's six families read every pinned file of its db/, not only BGC Mining's YR pair (T569): a missing one stops the run here, naming `funsuite setup`
        try:
            verify_starfish_dependencies(families=True)
        except RuntimeError as exc:
            parser.exit(1, f"error: {exc}\n")
    reporter.complete_initialization()
    guard_name = "Input guard (one small sequence per file)"
    tool_count = 1 if check_input or not runnable else (2 if standalone else 3 + int(host_requested) + int(starfish_requested))
    if combining and not check_input:
        tool_count = 2 + stage_count(strategy, host_requested=host_requested, starfish_requested=starfish_requested)  # the input guard, the stages of the strategy and the final gate
    log = reporter.start_tool(GENE_PREDICTION, 1, tool_count, guard_name)
    guard = check_single_sequence_input(args.assembly or args.sample_dir, args.max_sequence_bp)
    if not guard.accepted:
        for message in guard.messages():
            print(f"error: {message}", file=sys.stderr)
            reporter.record(log, f"REFUSED: {message}")
        reporter.fail_step(
            GENE_PREDICTION,
            f"the input is refused ({len(guard.refusals)} reason(s): {', '.join(r.code for r in guard.refusals)}); max_sequence_bp={guard.max_sequence_bp}",
        )
        reporter.close(ok=False)
        return 1
    organism = (guard.organism or {}).get("organism")
    reporter.progress(
        f"Input: {guard.sequence_file} ({guard.file_format}), record {guard.record_id}, {guard.length:,} bp "
        f"(limit {guard.max_sequence_bp:,} bp; {guard.non_acgt_bp:,} bp are N or an ambiguity code); organism: {organism or 'not recorded'}; "
        f"sequence sha256 {guard.sequence_sha256}",
        log_file=log,
    )
    if check_input:
        reporter.complete_tool(GENE_PREDICTION, 1, 1, guard_name, details=f"accepted: {guard.record_id}, {guard.length:,} bp")
        reporter.close()
        return 0
    reporter.complete_tool(GENE_PREDICTION, 1, tool_count, guard_name, details=f"accepted: {guard.record_id}, {guard.length:,} bp")
    if combining and runnable:
        return _combined_command(args, reporter, guard, strategy, host_requested=host_requested, starfish_requested=starfish_requested, tool_count=tool_count)
    if not runnable:
        # The strategy has no runner (a registered strategy whose card is not built): the input passed the guard, and the run stops here with nothing
        # predicted and nothing written.
        reason = (
            f"the strategy {strategy!r} cannot run: it has no runner (strategies that can run: {', '.join(runnable_strategies())}). "
            "The input passed the guard; nothing was predicted or written"
        )
        print(f"error: {reason}", file=sys.stderr)
        reporter.record(log, f"FAILED: {reason}")
        reporter.fail_step(GENE_PREDICTION, reason)
        reporter.close(ok=False)
        return 1

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    label = PREDICTOR_LABELS[strategy]
    name = f"{label} gene prediction (upstream predictor, own process)"
    plog = reporter.start_tool(GENE_PREDICTION, 2, tool_count, name)
    reporter.progress(
        f"Running {label} on the guarded sequence ({guard.length:,} bp, one sequence per process) with {args.cpus} CPU(s); its own files stay "
        f"unchanged under {output_dir / 'raw' / strategy}...",
        log_file=plog,
    )
    limit = TimeLimit.start(strategy if standalone else "gene_prediction", args.timeout_min, tool=f"{label} (funsuite {args.command})")
    result = run_single_predictor_strategy(strategy, guard, output_dir, cpus=args.cpus, limit=limit)
    run = result.run
    sample_id = _gene_prediction_sample_id(args)
    host: HostModelsResult | None = None
    starfish_result: StarfishFamiliesResult | None = None

    def finish(candidates: Sequence[GeneCandidate]) -> StepOutcome:
        return finish_step(
            guard,
            output_dir,
            sample_id=sample_id,
            strategy=strategy,
            members=[GenePredictionMember(tool=strategy, label=label, role="predictor", installed=True, run=True)],
            runs=[run],
            candidates=candidates,
            labels=PREDICTOR_LABELS,
            metadata={"cpus": args.cpus, "command": f"funsuite {args.command}"},
            host=host,
            starfish=starfish_result,
        )

    if not result.answered:
        reason = f"{run.label} failed: {result.reason}"
        print(f"error: {reason}", file=sys.stderr)
        reporter.record(plog, f"FAILED: {reason}")
        if standalone:
            reporter.fail_step(GENE_PREDICTION, reason.splitlines()[0])
        else:  # the report says it (no gene file is written) and ends the step with its status
            reporter.complete_step(GENE_PREDICTION, finish(()).report.step_status)
        reporter.close(ok=False)
        return 1
    reporter.progress(
        f"{run.label} {run.version} proposed {result.transcripts} transcript(s) in {result.genes} gene(s) in {run.wall_time_s:.1f} s; "
        f"{run.note}; method {run.method}",
        log_file=plog,
    )
    reporter.progress(f"Candidates: {result.files['candidates_tsv']}; run record: {result.files['run_json']}", log_file=plog)
    reporter.complete_tool(GENE_PREDICTION, 2, tool_count, name, details=f"{result.transcripts} candidate transcript(s) in {result.genes} gene(s)")
    if standalone:
        print(
            f"{run.label} alone stops at its candidates: nothing is gated or kept. `funsuite gene-prediction --strategy {strategy}` gates them "
            "(the intact-model gate), gives the kept models their locus tags and writes the GenBank, the GFF3, the proteins and gene_prediction.json.",
            file=sys.stderr,
        )
        reporter.close()
        return 0

    # funsuite gene-prediction: starfish's gene families (T569, when the run asks for them), the host-genome models (T564, likewise), then the gate, the locus tags,
    # the files and the report (T551)
    if starfish_requested:
        starfish_result = _run_starfish_families_step(reporter, args, guard, output_dir, index=3, tool_count=tool_count)
    if host_requested:
        host = _run_host_models_step(reporter, args, guard, output_dir, index=3 + int(starfish_requested), tool_count=tool_count, limit=limit)
    gate_name = "Intact-model gate, locus tags and outputs"
    glog = reporter.start_tool(GENE_PREDICTION, tool_count, tool_count, gate_name)
    reporter.progress(
        f"Gating {len(result.candidates)} candidate transcript(s): one intact representative per gene (start and stop codon, no internal stop or "
        "frameshift, introns of at least 20 nt with a GT-AG, GC-AG or AT-AC splice class, no same-strand overlap); a model cut by the end of the "
        "sequence is kept as partial.",
        log_file=glog,
    )
    outcome = finish(result.candidates)
    gate = outcome.gate
    reasons = ", ".join(f"{count} {rule}" for rule, count in gate.rejected_by_rule().items()) or "none"
    reporter.progress(
        f"Kept {len(gate.kept)} intact gene model(s) of {gate.candidates} candidate transcript(s) in {gate.genes} gene(s); rejected "
        f"{len(gate.rejected)} ({reasons}); locus tags {outcome.report.metadata['locus_tags']['scheme']}.",
        log_file=glog,
    )
    curation = outcome.report.metadata.get("combination", {}).get("curation", {})
    if curation.get("state") == "applied":
        by_kind = ", ".join(f"{count} {kind}" for kind, count in curation.get("by_kind", {}).items()) or "no change"
        reporter.progress(
            f"Host-model curation: {curation['host_models_used']} intact host model(s) took part ({by_kind}); {curation['predictions_replaced']} prediction(s) replaced; "
            "host_model_conflicts.tsv lists the host models the protein evidence outweighed and host_model_defects.tsv the host annotation errors.",
            log_file=glog,
        )
    elif curation.get("state") == "skipped":
        reporter.progress(f"Host-model curation skipped: {curation.get('reason')}", log_file=glog)
    for role, path in outcome.files.items():
        reporter.progress(f"{role}: {path}", log_file=glog)
    reporter.complete_tool(GENE_PREDICTION, tool_count, tool_count, gate_name, details=f"{len(gate.kept)} gene(s) kept, {len(gate.rejected)} rejected")
    reporter.complete_step(GENE_PREDICTION, outcome.report.step_status)
    reporter.close(ok=not outcome.failed)
    return 1 if outcome.failed else 0


class _StageReporter:
    """The terminal and log lines of the stages of a combining strategy: ``begin`` announces tool ``n`` of ``tool_count``, ``end`` completes it (a stage that did not answer prints a
    warning, its reason, and is recorded in the report), ``reserve`` takes an index for a stage another function reports (the host-model step)."""

    def __init__(self, reporter: PipelineReporter, tool_count: int, *, first: int) -> None:
        self.reporter = reporter
        self.tool_count = tool_count
        self.index = first - 1
        self.name = ""
        self.log: Path | None = None

    def reserve(self) -> int:
        self.index += 1
        return self.index

    def begin(self, name: str) -> None:
        self.name = name
        self.log = self.reporter.start_tool(GENE_PREDICTION, self.reserve(), self.tool_count, name)

    def note(self, message: str) -> None:
        self.reporter.progress(message, log_file=self.log)

    def end(self, details: str) -> None:
        if details.startswith("FAILED"):
            self.reporter.warn(details, log_file=self.log)
            details = "did not answer (recorded in the report; the step is degraded)"
        self.reporter.complete_tool(GENE_PREDICTION, self.index, self.tool_count, self.name, details=details)


def _combined_command(
    args: argparse.Namespace, reporter: PipelineReporter, guard: GuardResult, strategy: str, *, host_requested: bool, starfish_requested: bool, tool_count: int
) -> int:
    """``funsuite gene-prediction --strategy combined|combined_evm`` after the input guard (T559): the stages of
    :func:`~funsuite_bgc_np.gene_prediction.strategies.run_combined_strategy` (the predictors, the protein evidence, the consensus, the host-model step when asked for, the rescue),
    then the intact-model gate, the locus tags and the files (:func:`~funsuite_bgc_np.gene_prediction.step.finish_step`). Exit 1 when the step failed (no predictor answered or the
    consensus failed: the report is written and says so); a degraded step (a predictor or evidence tool failed, the rest ran) exits 0."""
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    sample_id = _gene_prediction_sample_id(args)
    progress = _StageReporter(reporter, tool_count, first=2)

    def limit_for(tool: str) -> TimeLimit:
        return TimeLimit.start("gene_prediction", args.timeout_min, tool=f"{tool} (funsuite gene-prediction --strategy {strategy})")

    def host_stage() -> HostModelsResult:
        return _run_host_models_step(reporter, args, guard, output_dir, index=progress.reserve(), tool_count=tool_count, limit=limit_for("host-genome models"))

    def starfish_stage() -> StarfishFamiliesResult:
        return _run_starfish_families_step(reporter, args, guard, output_dir, index=progress.reserve(), tool_count=tool_count)

    def pfam_stage() -> PfamScanResult:
        return _run_pfam_step(reporter, guard, output_dir, cpus=args.cpus, index=progress.reserve(), tool_count=tool_count)

    reporter.progress(
        f"Strategy {strategy}: the predictors one after the other, then MetaEuk and miniprot, the Pfam domain scan, the consensus, the rescue, the related-species projection, the gate; {args.cpus} CPU(s); one tool at a time.",
        log_file=None,
    )
    run = run_combined_strategy(
        strategy,
        guard,
        output_dir,
        cpus=args.cpus,
        limit_for=limit_for,
        progress=progress,
        host_stage=host_stage if host_requested else None,
        starfish_stage=starfish_stage if starfish_requested else None,
        pfam_stage=pfam_stage,
        related_species=RelatedSpeciesOptions(offline=bool(getattr(args, "offline", False))),
    )
    gate_name = "Intact-model gate, locus tags and outputs"
    glog = reporter.start_tool(GENE_PREDICTION, tool_count, tool_count, gate_name)
    reporter.progress(
        f"Gating the {len(run.candidates)} model(s) the combination chose (intact: start and stop codon, no internal stop or frameshift, introns of at least 20 nt with a "
        "GT-AG, GC-AG or AT-AC splice class; a model cut by the sequence's end is kept as partial) with miniprot's lesion calls.",
        log_file=glog,
    )
    outcome = finish_step(
        guard,
        output_dir,
        sample_id=sample_id,
        strategy=strategy,
        members=run.members,
        runs=run.runs,
        candidates=run.candidates,
        labels=PREDICTOR_LABELS,
        lesions=run.lesions,
        lesions_assessed=run.lesions_assessed,
        metadata={"cpus": args.cpus, "command": f"funsuite {args.command}"},
        host=run.host,
        starfish=run.starfish,
        pfam=run.pfam,
        combination=run.combination,
    )
    gate = outcome.gate
    reasons = ", ".join(f"{count} {rule}" for rule, count in gate.rejected_by_rule().items()) or "none"
    reporter.progress(
        f"Kept {len(gate.kept)} intact gene model(s); {len(gate.rejected)} candidate(s) rejected by the gate in all ({reasons}); "
        f"{len(outcome.report.unsupported_candidates)} intact model(s) not kept (unsupported_candidates.tsv); locus tags {outcome.report.metadata['locus_tags']['scheme']}.",
        log_file=glog,
    )
    for role, path in outcome.files.items():
        reporter.progress(f"{role}: {path}", log_file=glog)
    reporter.complete_tool(GENE_PREDICTION, tool_count, tool_count, gate_name, details=f"{len(gate.kept)} gene(s) kept, {len(gate.rejected)} rejected")
    reporter.complete_step(GENE_PREDICTION, outcome.report.step_status)
    reporter.close(ok=not outcome.failed)
    return 1 if outcome.failed else 0


def _metaeuk_command(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """``funsuite metaeuk`` (T563): the input guard, then the MetaEuk search over the evidence database.

    The search is evidence, not a predictor: it leaves ``evidence/`` and ``raw/metaeuk/`` and no candidate, and Gene Prediction keeps no gene from it. Exit 1: the
    input was refused or the search failed; exit 2 (a usage error): the arguments are inconsistent.
    """
    if bool(args.sample_dir) == bool(args.assembly):
        parser.error("give a sample folder with exactly one GenBank or FASTA file, or --assembly FILE: one of the two")
    if not args.output_dir:
        parser.error("--output-dir is required")
    reporter = _reporter(args)
    # Pre-flight (verify only, no downloads): the MetaEuk environment and the evidence database.
    for tool in METAEUK_TOOLS:
        ensure_tool_ready(tool, reporter=reporter, auto_download=False)
    reporter.complete_initialization()
    guard_name = "Input guard (one small sequence per file)"
    log = reporter.start_tool(GENE_PREDICTION, 1, 2, guard_name)
    guard = check_single_sequence_input(args.assembly or args.sample_dir, args.max_sequence_bp)
    if not guard.accepted:
        for message in guard.messages():
            print(f"error: {message}", file=sys.stderr)
            reporter.record(log, f"REFUSED: {message}")
        reporter.fail_step(
            GENE_PREDICTION,
            f"the input is refused ({len(guard.refusals)} reason(s): {', '.join(r.code for r in guard.refusals)}); max_sequence_bp={guard.max_sequence_bp}",
        )
        reporter.close(ok=False)
        return 1
    organism = (guard.organism or {}).get("organism")
    reporter.progress(
        f"Input: {guard.sequence_file} ({guard.file_format}), record {guard.record_id}, {guard.length:,} bp "
        f"(limit {guard.max_sequence_bp:,} bp; {guard.non_acgt_bp:,} bp are N or an ambiguity code); organism: {organism or 'not recorded'}; "
        f"sequence sha256 {guard.sequence_sha256}",
        log_file=log,
    )
    reporter.complete_tool(GENE_PREDICTION, 1, 2, guard_name, details=f"accepted: {guard.record_id}, {guard.length:,} bp")

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    name = "MetaEuk protein search (upstream tool, own process)"
    slog = reporter.start_tool(GENE_PREDICTION, 2, 2, name)
    reporter.progress(
        f"Running MetaEuk on the guarded sequence ({guard.length:,} bp) against the light set and the OrthoDB partition with {args.cpus} thread(s); "
        f"its own files stay unchanged under {output_dir / 'raw' / 'metaeuk'}. The search takes minutes (about 14 min for 100 kb at 4 threads)...",
        log_file=slog,
    )
    limit = TimeLimit.start("metaeuk", args.timeout_min, tool="MetaEuk (funsuite metaeuk)")
    result = run_metaeuk_search(guard, output_dir, cpus=args.cpus, limit=limit, required=True)
    run = result.run
    if not result.answered:
        reason = f"{run.label} failed: {result.reason}"
        print(f"error: {reason}", file=sys.stderr)
        reporter.record(slog, f"FAILED: {reason}")
        reporter.fail_step(GENE_PREDICTION, reason.splitlines()[0])
        reporter.close(ok=False)
        return 1
    parameters = run.parameters
    peak = parameters.get("peak_rss_bytes")
    reporter.progress(
        f"{run.label} {run.version}: {run.note} in {run.wall_time_s:.1f} s"
        + (f", peak {peak / 1024**3:.1f} GB resident" if peak else "")
        + f"; calls by set {parameters['calls_by_set']}; method {run.method}",
        log_file=slog,
    )
    reporter.progress(
        f"Pre-selection: {result.files['preselection_tsv']}; hits: {result.files['hits_tsv']}; EVM protein-alignment track: {result.files['evm_track_gff3']}; "
        f"run record: {result.files['run_json']}",
        log_file=slog,
    )
    reporter.complete_tool(
        GENE_PREDICTION,
        2,
        2,
        name,
        details=f"{parameters['calls']} call(s), {parameters['predictions']} prediction(s), {parameters['preselected_orthodb_proteins']} OrthoDB protein(s) pre-selected",
    )
    print(
        "MetaEuk's models are evidence for miniprot and EVM, never genes: the intact-model gate, the locus tags, the annotated GenBank and "
        "gene_prediction.json are made by `funsuite gene-prediction`, so no gene is kept or annotated by this command.",
        file=sys.stderr,
    )
    reporter.close()
    return 0


def _run_pfam_step(reporter: PipelineReporter, guard: GuardResult, output_dir: Path, *, cpus: int, index: int, tool_count: int) -> PfamScanResult:
    """The Pfam domain scan of the combining strategies (T567): the six-frame translation of the guarded sequence searched against Pfam-A 38.2 with pyhmmer at each family's gathering
    thresholds. It finds domains and **never makes a gene**; the domain loci follow once the genes are final. A failure is recorded (the step is degraded), never fatal: the scan is
    evidence, not a predictor."""
    name = "Pfam domain scan (pyhmmer, in process)"
    plog = reporter.start_tool(GENE_PREDICTION, index, tool_count, name)
    reporter.progress(
        f"Translating the guarded sequence ({guard.length:,} bp) in six frames, stop to stop, and searching Pfam-A against the segments with {cpus} CPU(s) at each family's gathering thresholds; "
        "a domain is never made a gene, and the domain loci (evidence/domain_loci.tsv, .gff3) follow once the genes are final...",
        log_file=plog,
    )
    result = run_pfam_scan(guard, output_dir, cpus=cpus)
    if not result.answered:
        reporter.record(plog, f"FAILED: {result.reason}")
        print(f"error: {PFAM_STEP_LABEL} failed: {result.reason}", file=sys.stderr)
        reporter.complete_tool(GENE_PREDICTION, index, tool_count, name, details="failed (the step is degraded)")
        return result
    reporter.progress(f"{result.run.note}; method {result.run.method}", log_file=plog)
    reporter.complete_tool(GENE_PREDICTION, index, tool_count, name, details=f"{len(result.hits)} domain(s)")
    return result


def _run_starfish_families_step(
    reporter: PipelineReporter, args: argparse.Namespace, guard: GuardResult, output_dir: Path, *, index: int, tool_count: int
) -> StarfishFamiliesResult:
    """starfish's gene-family finder of ``funsuite gene-prediction --starfish`` (T569, phase 1): one upstream ``starfish annotate`` for each of the six families on
    the guarded sequence, and what it found in the run log. A failure is recorded (the step is degraded), never fatal: starfish is a supporting member."""
    name = "starfish gene families (upstream tool, own process)"
    slog = reporter.start_tool(GENE_PREDICTION, index, tool_count, name)
    reporter.progress(
        f"Running starfish annotate for its six gene families on the guarded sequence ({guard.length:,} bp) with {args.cpus} thread(s); its models are evidence and "
        f"are never written as genes, and starfish consolidate is not run. The captain calls follow once the genes are final...",
        log_file=slog,
    )
    limit = TimeLimit.start("starfish", args.timeout_min, tool=f"{STARFISH_STEP_LABEL} (funsuite gene-prediction)")
    result = run_starfish_families(guard, output_dir, cpus=args.cpus, limit=limit)
    if not result.answered:
        reporter.record(slog, f"FAILED: {result.reason}")
        print(f"error: {STARFISH_STEP_LABEL} failed: {result.reason}", file=sys.stderr)
        reporter.complete_tool(GENE_PREDICTION, index, tool_count, name, details="failed (the step is degraded)")
        return result
    toolkit = {name: result.versions.get(name) for name in ("starfish", "metaeuk", "hmmer", "bedtools")}
    reporter.progress(f"{result.run.note}; {toolkit}; method {result.run.method}", log_file=slog)
    reporter.progress(f"Family loci: {result.files.get('loci_tsv')}; run directory: {result.starfish_dir}", log_file=slog)
    reporter.complete_tool(GENE_PREDICTION, index, tool_count, name, details=f"{len(result.loci)} family locus/loci")
    return result


def _miniprot_command(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """``funsuite miniprot`` (T558): the input guard, then the miniprot alignment of the protein evidence.

    The alignment is evidence, not a predictor: it leaves ``evidence/``, ``raw/miniprot/`` and ``candidates/miniprot.tsv`` and Gene Prediction keeps no gene from it. It needs the MetaEuk
    run of the same sequence in ``--output-dir`` (its pre-selection). Exit 1: the input was refused or the alignment failed; exit 2 (a usage error): the arguments are inconsistent.
    """
    if bool(args.sample_dir) == bool(args.assembly):
        parser.error("give a sample folder with exactly one GenBank or FASTA file, or --assembly FILE: one of the two")
    if not args.output_dir:
        parser.error("--output-dir is required")
    reporter = _reporter(args)
    # Pre-flight (verify only, no downloads): the miniprot environment, the OrthoDB partition and the light set.
    for tool in MINIPROT_TOOLS:
        ensure_tool_ready(tool, reporter=reporter, auto_download=False)
    reporter.complete_initialization()
    guard_name = "Input guard (one small sequence per file)"
    log = reporter.start_tool(GENE_PREDICTION, 1, 2, guard_name)
    guard = check_single_sequence_input(args.assembly or args.sample_dir, args.max_sequence_bp)
    if not guard.accepted:
        for message in guard.messages():
            print(f"error: {message}", file=sys.stderr)
            reporter.record(log, f"REFUSED: {message}")
        reporter.fail_step(
            GENE_PREDICTION,
            f"the input is refused ({len(guard.refusals)} reason(s): {', '.join(r.code for r in guard.refusals)}); max_sequence_bp={guard.max_sequence_bp}",
        )
        reporter.close(ok=False)
        return 1
    organism = (guard.organism or {}).get("organism")
    reporter.progress(
        f"Input: {guard.sequence_file} ({guard.file_format}), record {guard.record_id}, {guard.length:,} bp "
        f"(limit {guard.max_sequence_bp:,} bp; {guard.non_acgt_bp:,} bp are N or an ambiguity code); organism: {organism or 'not recorded'}; "
        f"sequence sha256 {guard.sequence_sha256}",
        log_file=log,
    )
    reporter.complete_tool(GENE_PREDICTION, 1, 2, guard_name, details=f"accepted: {guard.record_id}, {guard.length:,} bp")

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    name = "miniprot protein alignment (upstream tool, own process)"
    slog = reporter.start_tool(GENE_PREDICTION, 2, 2, name)
    reporter.progress(
        f"Running miniprot on the guarded sequence ({guard.length:,} bp) against the light set and the OrthoDB proteins MetaEuk selected in {output_dir} with {args.cpus} thread(s); "
        f"its own files stay unchanged under {output_dir / 'raw' / 'miniprot'}. The alignment takes seconds to minutes...",
        log_file=slog,
    )
    limit = TimeLimit.start("miniprot", args.timeout_min, tool="miniprot (funsuite miniprot)")
    result = run_miniprot(guard, output_dir, cpus=args.cpus, limit=limit, required=True)
    run = result.run
    if not result.answered:
        reason = f"{run.label} failed: {result.reason}"
        print(f"error: {reason}", file=sys.stderr)
        reporter.record(slog, f"FAILED: {reason}")
        reporter.fail_step(GENE_PREDICTION, reason.splitlines()[0])
        reporter.close(ok=False)
        return 1
    parameters = run.parameters
    peak = parameters.get("peak_rss_bytes")
    reporter.progress(
        f"{run.label} {run.version}: {run.note} in {run.wall_time_s:.1f} s"
        + (f", peak {peak / 1024**3:.2f} GB resident" if peak else "")
        + f"; method {run.method}",
        log_file=slog,
    )
    reporter.progress(
        f"Alignments: {result.files['alignments_tsv']}; lesions: {result.files['lesions_tsv']}; EVM protein-alignment track: {result.files['evm_track_gff3']}; "
        f"candidates: {result.files['candidates_tsv']}; run record: {result.files['run_json']}",
        log_file=slog,
    )
    reporter.complete_tool(
        GENE_PREDICTION,
        2,
        2,
        name,
        details=(
            f"{parameters['alignments']} alignment(s) of {parameters['proteins_aligned']} protein(s): "
            f"{parameters['alignments_by_class']['intact']} intact, {len(parameters['lesions']['calls'])} lesion call(s)"
        ),
    )
    print(
        "miniprot's alignments are evidence for the gate's lesion rules, the support classes and the combiners, never genes: nothing is kept or annotated by this command.",
        file=sys.stderr,
    )
    reporter.close()
    return 0


def _run_host_models_step(
    reporter: PipelineReporter,
    args: argparse.Namespace,
    guard: GuardResult,
    output_dir: Path,
    *,
    index: int,
    tool_count: int,
    limit: TimeLimit,
) -> HostModelsResult:
    """The host-genome model step of ``funsuite gene-prediction`` and ``funsuite host-models`` (T564): find the host at NCBI (or read ``--host-models``),
    place the sequence, lift and judge the models, and say what happened in the run log. NCBI is reached at run time, the decided exception to "no
    download at run time" (cached, recorded, loud on failure; ``--offline`` makes no request)."""
    name = "Host-genome models (NCBI at run time; minimap2 placement, intact-model gate)"
    log = reporter.start_tool(GENE_PREDICTION, index, tool_count, name)
    options = HostOptions(
        host_assembly=args.host_assembly,
        host_models_file=Path(args.host_models).expanduser().resolve() if args.host_models else None,
        offline=bool(args.offline),
    )
    result = run_host_models(
        guard,
        output_dir,
        options=options,
        cpus=args.cpus,
        limit=limit,
        progress=lambda message: reporter.progress(message, log_file=log),
    )
    record = result.record
    detail = (
        f"{record.assembly_accession} ({record.annotation_source}), {record.models_lifted} lifted, {record.models_intact} intact"
        if record.status == "used"
        else f"{record.status}: {record.reason}"
    )
    if record.status != "used":
        print(f"warning: host_models: {record.status} ({record.reason})", file=sys.stderr)
    reporter.complete_tool(GENE_PREDICTION, index, tool_count, name, details=detail)
    return result


def _host_models_command(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """``funsuite host-models`` (T564): the host-genome model step of Gene Prediction alone, on the guarded sequence. Exit 0 when the models were used, or
    when the lookup found no usable host on its own (``no_host``, ``no_annotation``: the result is the report, and the related-species route of
    T566 is for that case); exit 1 when the input was refused, NCBI could not be reached or the cache lacked an entry, the sequence did not place on
    the host, or a host the person named could not be used."""
    if bool(args.sample_dir) == bool(args.assembly):
        parser.error("give a sample folder with exactly one GenBank or FASTA file, or --assembly FILE: one of the two")
    if not args.output_dir:
        parser.error("--output-dir is required")
    reporter = _reporter(args)
    for tool in required_tools_for_step(GENE_PREDICTION, host_models=True):
        ensure_tool_ready(tool, reporter=reporter, auto_download=False)
    reporter.complete_initialization()
    guard_name = "Input guard (one small sequence per file)"
    log = reporter.start_tool(GENE_PREDICTION, 1, 2, guard_name)
    guard = check_single_sequence_input(args.assembly or args.sample_dir, args.max_sequence_bp)
    if not guard.accepted:
        for message in guard.messages():
            print(f"error: {message}", file=sys.stderr)
            reporter.record(log, f"REFUSED: {message}")
        reporter.fail_step(GENE_PREDICTION, f"the input is refused ({len(guard.refusals)} reason(s): {', '.join(r.code for r in guard.refusals)})")
        reporter.close(ok=False)
        return 1
    reporter.complete_tool(GENE_PREDICTION, 1, 2, guard_name, details=f"accepted: {guard.record_id}, {guard.length:,} bp")
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    limit = TimeLimit.start("gene_prediction", args.timeout_min, tool="funsuite host-models")
    result = _run_host_models_step(reporter, args, guard, output_dir, index=2, tool_count=2, limit=limit)
    record = result.record
    summary = output_dir / "host_models" / "host_models.json"
    summary.parent.mkdir(parents=True, exist_ok=True)
    summary.write_text(
        json.dumps({"host_models": record.model_dump(mode="json"), "run": result.run.model_dump(mode="json")}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    for role, path in result.files.items():
        reporter.progress(f"{role}: {path}")
    reporter.progress(f"host_models.json: {summary}")
    failed = result.run.state == "failed"
    reporter.close(ok=not failed)
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    """Run one ``funsuite`` command. A SIGTERM while it runs stops the tools it started before it ends (T305,
    :func:`~funsuite_bgc_np.reporting.stop_commands_on_sigterm`): a web job's cancel, a time limit or a Snakemake adapter
    that terminates the command never leaves its tools running."""
    with stop_commands_on_sigterm():
        try:
            return _main(argv)
        except Exception as exc:
            # A step that stops before it writes its report ends with the ``failed`` line (T452); the exception and the exit status are
            # the command's own.
            reporter = _STEP_IN_PROGRESS.get("reporter")
            step = getattr(reporter, "current_step", None)
            if reporter is not None and step is not None:
                reporter.fail_step(step, f"{type(exc).__name__}: {exc}")
            raise
        finally:
            _STEP_IN_PROGRESS.clear()


def _main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "bgc-mining":
        tool_names = [t.strip().lower() for t in args.tools.split(",") if t.strip()]
        # InterProScan and SMIPS left BGC Mining (decision 41, T316): BGC Annotate runs them on the BGC proteins.
        moved = sorted({"interproscan", "smips"} & set(tool_names))
        if moved:
            parser.error(
                f"--tools: {', '.join(moved)} no longer run in BGC Mining: BGC Annotate runs InterProScan "
                "and SMIPS on the proteins of the consolidated BGCs (funsuite bgc-annotate); 'funsuite interproscan' "
                "and 'funsuite smips' run them alone on a genome."
            )
        step_0_ran_starfish = False
        if args.every_gene and args.from_gene_prediction:
            parser.error(EVERY_GENE_STEP_0_REFUSAL)
        if args.from_gene_prediction:
            # Gene Prediction's annotated GenBank is read by name, never found (T552): a missing, failed, edited or stale output is refused here, before
            # the reporter, the pre-flight or any tool, and makes nothing.
            try:
                step_0_hand_off = resolve_for_genome(args.genome_folder, args.output_dir)
            except HandOffRefused as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 1
            # starfish ran in Gene Prediction on this input (T569): BGC Mining skips it, so its toolkit is not part of this run's pre-flight
            step_0_ran_starfish = step_0_hand_off.starfish is not None
        reporter = _reporter(args)
        if len(tool_names) == 1 and tool_names[0] == "all":
            tool_names = [t.name for t in registry.list_tools(step=BGC_MINING) if t.name != "corefinder"]

        # CoreFinder is an optional post-consolidation token classifier (not run by default), switched on and off as for a genome whether or not the input came from
        # Gene Prediction (T823: it runs only over the cluster GenBank of a BGC a detector called, and is never forced on)
        run_cf = (getattr(args, "run_corefinder", False) or ("corefinder" in tool_names)) and not getattr(args, "skip_corefinder", False)
        if args.from_gene_prediction:
            # BiG-SCAPE is never run with --from-gene-prediction (T616, decided 2026-10-31): the consolidation records it as skipped, naming the rule.
            # --skip-bigscape stays accepted (it says the same), and naming bigscape in --tools is an explicit request, refused here.
            if "bigscape" in tool_names:
                parser.error(f"--tools: {BIGSCAPE_STEP_0_REFUSAL}")
        # Filter out corefinder from initial pre-consolidation tool_names
        tool_names = [t for t in tool_names if t != "corefinder"]

        _apply_meme_bin_dir(getattr(args, "cassis_meme_bin_dir", None))
        icsbgc_skip_cassis = bool(getattr(args, "icsbgc_skip_cassis", False))

        # cassis.pl runs once per anchor gene and has no genome-wide mode: refuse before any
        # tool runs, instead of failing after the others (run_cassis still validates the IDs).
        if "cassis" in tool_names and not (
            getattr(args, "cassis_anchors", None) or getattr(args, "cassis_anchors_file", None)
        ):
            parser.error("cassis needs anchor genes: --cassis-anchor or --cassis-anchors-file.")

        # Pre-flight check: ensure all requested tools are verified (no downloads during initialization)
        for t in tool_names:
            if t == "icsbgc" and icsbgc_skip_cassis:
                # cassis.pl is not run: prepare_icsbgc below verifies the PF05141 assets alone.
                continue
            if t == "starfish" and step_0_ran_starfish:
                continue  # skipped: Gene Prediction ran it on this input (T569)
            if t == "antismash":
                # The MEME Suite of antiSMASH's CASSIS is verified only for a profile that runs it.
                ensure_tool_ready(
                    t,
                    reporter=reporter,
                    auto_download=False,
                    annotation_profile=args.antismash_annotation_profile,
                )
                continue
            ensure_tool_ready(t, reporter=reporter, auto_download=False)
        if not args.no_consolidate:
            # The searches the consolidation makes after the mining tools (MIBiG DIAMOND,
            # BiG-SCAPE, CoreFinder when asked) are verified now, against the database directory
            # the run will use, instead of failing after hours of mining (T118).
            _apply_mibig_dir(args.mibig_dir)
            for t in required_tools_for_consolidation(
                skip_mibig_blast=args.skip_mibig_blast,
                skip_bigscape=args.skip_bigscape,
                run_corefinder=run_cf,
                from_gene_prediction=args.from_gene_prediction,
            ):
                ensure_tool_ready(t, reporter=reporter, auto_download=False)

        if "antismash" in tool_names:
            prepare_antismash(reporter=reporter, annotation_profile=args.antismash_annotation_profile)
        if not args.no_consolidate and run_cf:
            prepare_corefinder(reporter=reporter)
        if "fbgm" in tool_names:
            prepare_fbgm(reporter=reporter)
        if "funbgcex" in tool_names:
            funbgcex_cmd = prepare_funbgcex(reporter=reporter, explicit_path=args.funbgcex_script)
            # A `target` FASTA or `pfam` name upstream would refuse fails here, before any tool
            # has run (T117), not after hours of antiSMASH.
            check_funbgcex_query(
                args.funbgcex_mode,
                fasta=args.funbgcex_fasta,
                pfam=args.funbgcex_pfam,
                check_pfam_names=funbgcex_launches_package(funbgcex_cmd),
            )
        if "icsbgc" in tool_names:
            prepare_icsbgc(reporter=reporter, skip_cassis=icsbgc_skip_cassis)
        if "cassis" in tool_names:
            prepare_cassis(reporter=reporter)
        if "starfish" in tool_names and not step_0_ran_starfish:
            prepare_starfish(reporter=reporter)

        reporter.complete_initialization()

        output_dir = Path(args.output_dir)

        discover_bgcs(
            [args.genome_folder],
            output_dir=output_dir,
            cpus=args.cpus,
            tools=args.tools,
            reporter=reporter,
            corefinder_script=getattr(args, "corefinder_script", None),
            model_dir=getattr(args, "corefinder_model_dir", None),
            cassis_anchors=getattr(args, "cassis_anchors", None),
            cassis_anchors_file=getattr(args, "cassis_anchors_file", None),
            cassis_gap_length=getattr(args, "cassis_gap_length", CASSIS_DEFAULT_GAP_LENGTH),
            cassis_frequency=getattr(args, "cassis_frequency", CASSIS_DEFAULT_FREQUENCY),
            cassis_max_frequency=getattr(args, "cassis_max_frequency", None),
            cassis_meme_evalue=getattr(args, "cassis_meme_evalue", CASSIS_DEFAULT_MEME_EVALUE),
            cassis_fimo_pvalue=getattr(args, "cassis_fimo_pvalue", CASSIS_DEFAULT_FIMO_PVALUE),
            icsbgc_evalue=args.icsbgc_evalue,
            icsbgc_skip_cassis=icsbgc_skip_cassis,
            starfish_sketch_merge_bp=getattr(
                args, "starfish_sketch_merge_bp", STARFISH_DEFAULT_SKETCH_MERGE_BP
            ),
            pred_score_top_ratio=args.pred_score_top_ratio,
            pred_score_threshold=args.pred_score_threshold,
            n_submodel=args.n_submodel,
            mode=args.funbgcex_mode,
            fasta=args.funbgcex_fasta,
            pfam=args.funbgcex_pfam,
            gap=args.funbgcex_gap,
            bgc_gap=args.funbgcex_bgc_gap,
            min_length=args.funbgcex_min_length,
            num_checked=args.funbgcex_num_checked,
            min_identity=args.funbgcex_min_identity,
            additional_genes=args.funbgcex_additional_genes,
            no_core=args.funbgcex_no_core,
            no_usty=args.funbgcex_no_usty,
            no_kexb=args.funbgcex_no_kexb,
            funbgcex_script=args.funbgcex_script,
            annotation_profile=args.antismash_annotation_profile,
            fullhmmer=getattr(args, "antismash_fullhmmer", False),
            clusterblast=not getattr(args, "antismash_no_clusterblast", False),
            consolidate=not args.no_consolidate,
            from_gene_prediction=args.from_gene_prediction,
            # One spelling per consolidation switch: discover_bgcs resolves run_/skip_ once (T104).
            run_corefinder=run_cf,
            skip_bigscape=args.skip_bigscape,
            skip_mibig_blast=args.skip_mibig_blast,
            bigscape_cutoff=args.bigscape_cutoff,
            bigscape_classify=args.bigscape_classify,
            mibig_evalue=args.mibig_evalue,
            mibig_db_dir=_mibig_dir_arg(args.mibig_dir),
            captain_max_distance_bp=args.captain_max_distance_bp,
            every_gene=args.every_gene,
            sample_metadata=_sample_metadata_from_args(args),
            # None: every tool and the consolidation run on their own limit (TOOL_TIMEOUTS_MIN).
            timeout_min=args.timeout_min,
        )
        reporter.complete_step(BGC_MINING)
        reporter.close()

    elif args.command in ("gene-prediction", "geneml", "tiberius", "vipsania", "helixer", "annevo"):
        return _gene_prediction_command(parser, args)

    elif args.command == "metaeuk":
        return _metaeuk_command(parser, args)
    elif args.command == "miniprot":
        return _miniprot_command(parser, args)
    elif args.command == "host-models":
        return _host_models_command(parser, args)

    elif args.command == "antismash":
        reporter = _reporter(args)
        ensure_tool_ready(
            "antismash", reporter=reporter, auto_download=False, annotation_profile=args.annotation_profile
        )
        prepare_antismash(reporter=reporter, annotation_profile=args.annotation_profile)
        reporter.complete_initialization()
        # Single-tool command: run antiSMASH only. Consensus merging across tools is
        # what `funsuite bgc-mining` / `funsuite consolidate` are for, and running it here
        # would silently pull in MIBiG BLAST and BiG-SCAPE as well.
        discover_bgcs(
            [args.genome_folder],
            output_dir=Path(args.output_dir),
            cpus=args.cpus,
            tools=["antismash"],
            reporter=reporter,
            consolidate=False,
            annotation_profile=args.annotation_profile,
            fullhmmer=args.fullhmmer,
            clusterblast=args.clusterblast,
            smcog_trees=args.smcog_trees,
            timeout_min=args.timeout_min,
        )
        reporter.complete_step(BGC_MINING)
        reporter.close()

    elif args.command == "fbgm":
        reporter = _reporter(args)
        ensure_tool_ready("fbgm", reporter=reporter, auto_download=False)
        prepare_fbgm(reporter=reporter, script=args.fbgm_script)
        reporter.complete_initialization()
        run_fbgm(
            args.genome_folder,
            output_dir=Path(args.output_dir),
            fbgm_script=args.fbgm_script,
            pred_score_top_ratio=args.pred_score_top_ratio,
            pred_score_threshold=args.pred_score_threshold,
            n_submodel=args.n_submodel,
            threads=args.cpus,
            reporter=reporter,
            timeout_min=args.timeout_min,
        )
        reporter.complete_step(BGC_MINING)
        reporter.close()

    elif args.command == "bootstrap-fbgm":
        reporter = _reporter(args, stage="Installation")
        bootstrap_fbgm(
            assets_dir=args.assets_dir,
            reporter=reporter,
            download_models=not args.no_models,
        )
        reporter.close()

    elif args.command == "funbgcex":
        reporter = _reporter(args)
        ensure_tool_ready("funbgcex", reporter=reporter, auto_download=False)
        prepare_funbgcex(reporter=reporter, explicit_path=args.funbgcex_script)
        reporter.complete_initialization()
        run_funbgcex(
            args.genome_folder,
            output_dir=Path(args.output_dir),
            funbgcex_script=args.funbgcex_script,
            mode=args.mode,
            fasta=args.fasta,
            pfam=args.pfam,
            gap=args.gap,
            bgc_gap=args.bgc_gap,
            min_length=args.min_length,
            num_checked=args.num_checked,
            min_identity=args.min_identity,
            additional_genes=args.additional_genes,
            no_core=args.no_core,
            no_usty=args.no_usty,
            no_kexb=args.no_kexb,
            csv=not args.no_csv,
            reporter=reporter,
            timeout_min=args.timeout_min,
        )
        reporter.complete_step(BGC_MINING)
        reporter.close()

    elif args.command == "icsbgc":
        reporter = _reporter(args)
        _apply_meme_bin_dir(args.meme_bin_dir)
        if not args.skip_cassis:
            ensure_tool_ready("icsbgc", reporter=reporter, auto_download=False)
        # With --skip-cassis the CASSIS stack is not needed: prepare_icsbgc verifies the
        # PF05141 assets and packages alone (nothing is downloaded either way).
        prepare_icsbgc(reporter=reporter, skip_cassis=args.skip_cassis, meme_dir=args.meme_bin_dir)
        reporter.complete_initialization()
        run_icsbgc(
            args.genome_folder,
            output_dir=Path(args.output_dir),
            evalue_threshold=args.evalue,
            reporter=reporter,
            skip_cassis=args.skip_cassis,
            cpus=args.cpus,
            meme_dir=args.meme_bin_dir,
            timeout_min=args.timeout_min,
            antismash_dir=args.antismash_dir,
            standalone_cassis_dir=args.standalone_cassis_dir,
        )
        reporter.complete_step(BGC_MINING)
        reporter.close()

    elif args.command == "bootstrap-icsbgc":
        reporter = _reporter(args, stage="Installation")
        bootstrap_icsbgc(
            assets_dir=Path(args.assets_dir) if args.assets_dir else None,
            reporter=reporter,
        )
        reporter.close()

    elif args.command == "cassis":
        reporter = _reporter(args)
        _apply_meme_bin_dir(args.meme_bin_dir)
        ensure_tool_ready("cassis", reporter=reporter, auto_download=False)
        prepare_cassis(reporter=reporter)
        reporter.complete_initialization()
        run_cassis(
            args.genome_folder,
            output_dir=Path(args.output_dir),
            anchors=args.anchors,
            anchors_file=args.anchors_file,
            anchors_from_smips=args.anchors_from_smips,
            gap_length=args.gap_length,
            frequency=args.frequency,
            max_frequency=args.max_frequency,
            meme_evalue=args.meme_evalue,
            fimo_pvalue=args.fimo_pvalue,
            cpus=args.cpus,
            reporter=reporter,
            timeout_min=args.timeout_min,
            antismash_dir=args.antismash_dir,
        )
        reporter.complete_step(BGC_MINING)
        reporter.close()

    elif args.command == "bootstrap-cassis":
        reporter = _reporter(args, stage="Installation")
        bootstrap_cassis(reporter=reporter)
        reporter.close()

    elif args.command == "smips":
        reporter = _reporter(args)
        _apply_interproscan(args.interproscan)
        if args.interproscan_tsv is None and not args.interproscan_run:
            # InterProScan runs here (SMIPS's five members): its install, images and Nextflow too.
            ensure_tool_ready("smips", reporter=reporter, auto_download=False)
        # With a supplied TSV InterProScan is not needed: the pre-flight verifies perl, the
        # smips.pl clone and the TSV instead (nothing is downloaded either way).
        prepare_smips(
            reporter=reporter,
            interproscan=args.interproscan,
            interproscan_tsv=args.interproscan_tsv,
            applications=args.applications,
            interproscan_run=args.interproscan_run,
        )
        reporter.complete_initialization()
        run_smips(
            args.genome_folder,
            output_dir=Path(args.output_dir),
            interproscan=args.interproscan,
            interproscan_tsv=args.interproscan_tsv,
            interproscan_run=args.interproscan_run,
            applications=args.applications,
            precalc_lookup=args.precalc_lookup,
            cpus=args.cpus,
            reporter=reporter,
            timeout_min=args.timeout_min,
        )
        reporter.complete_step(BGC_MINING)
        reporter.close()

    elif args.command == "interproscan":
        reporter = _reporter(args)
        _apply_interproscan(args.install_dir)
        # The members this run asks for, checked against the install, its images in the engine `funsuite setup`
        # used (which must answer) and Nextflow; nothing is downloaded (T256).
        prepare_interproscan(reporter, args.applications, skip_deep_learning=args.skip_deep_learning)
        reporter.complete_initialization()
        run_interproscan(
            args.genome_folder,
            output_dir=Path(args.output_dir),
            applications=args.applications,
            skip_deep_learning=args.skip_deep_learning,
            precalc_lookup=args.precalc_lookup,
            cpus=args.cpus,
            reporter=reporter,
            timeout_min=args.timeout_min,
        )
        reporter.complete_step(BGC_MINING)
        reporter.close()

    elif args.command == "starfish":
        reporter = _reporter(args)
        ensure_tool_ready("starfish", reporter=reporter, auto_download=False)
        prepare_starfish(reporter=reporter)
        reporter.complete_initialization()
        run_starfish(
            args.genome_folder,
            output_dir=Path(args.output_dir),
            threads=args.threads,
            sketch_merge_bp=args.sketch_merge_bp,
            reporter=reporter,
            timeout_min=args.timeout_min,
        )
        reporter.complete_step(BGC_MINING)
        reporter.close()

    elif args.command == "bootstrap-starfish":
        reporter = _reporter(args, stage="Installation")
        bootstrap_starfish(
            assets_dir=Path(args.assets_dir) if args.assets_dir else None,
            reporter=reporter,
        )
        reporter.close()

    elif args.command == "corefinder":
        reporter = _reporter(args)
        ensure_tool_ready("corefinder", reporter=reporter, auto_download=False)
        prepare_corefinder(reporter=reporter)
        reporter.complete_initialization()
        # Only CoreFinder, into <output>/<sample>/corefinder/ (the corefinder_annotation rule's
        # output), whether or not the sample was consolidated: CoreFinder over the consolidated
        # clusters runs inside the consolidation (`funsuite consolidate --run-corefinder`), whose
        # output this command never rewrites (T105).
        annotate_with_corefinder(
            args.input_path,
            output_dir=Path(args.output_dir),
            corefinder_script=args.corefinder_script,
            model_dir=args.model_dir,
            reporter=reporter,
            timeout_min=args.timeout_min,
            threads=args.cpus,
        )
        reporter.complete_step(BGC_MINING)
        reporter.close()

    elif args.command == "setup":
        reporter = _reporter(
            args, stage="Pre-flight" if args.check_only else "Installation"
        )
        tools = [t.strip() for t in args.tools.split(",") if t.strip()] if args.tools else None
        packages: dict[str, str] = {}
        for item in args.licensed_packages:
            tool_name, sep, directory = item.partition("=")
            if not sep or not tool_name.strip() or not directory.strip():
                parser.error(f"--licensed-package takes TOOL=DIR, got {item!r}")
            packages[tool_name.strip().lower()] = directory.strip()
        try:
            report = setup_all_tools(
                reporter=reporter,
                check_only=args.check_only,
                tools=tools,
                snakemake_envs=not args.skip_snakemake_envs,
                licensed_packages=packages or None,
                skip=[t.strip() for t in args.skip.split(",") if t.strip()] if args.skip else None,
                orthodb_from_file=args.orthodb_from_file,
                keep_source=args.keep_source,
                interproscan_engine=args.interproscan_engine,
                licensed=[t.strip() for t in args.licensed.split(",") if t.strip()] if args.licensed else None,
                baktfold_from_dir=args.baktfold_from_dir,
            )
        except ValueError as exc:
            parser.error(str(exc))
        reporter.close(ok=report.ok)
        if not report.ok:
            return 1

    elif args.command == "bootstrap-corefinder":
        reporter = _reporter(args, stage="Installation")
        bootstrap_corefinder(reporter=reporter)
        reporter.close()

    elif args.command in ("mine-consolidate", "consolidate"):
        # A sample directory that is not there (T160) and a wrong --only (T146) fail before the
        # reporter and any work, naming the path
        sample_dir = _sample_directory_argument(parser, args.sample_dir)
        only = _only_argument(parser, args.only, sample_dir, "consolidate --only")
        asked_tools = None
        if args.asked_tools is not None:
            asked_tools = [name.strip().lower() for name in args.asked_tools.split(",") if name.strip()]
            unknown = sorted(set(asked_tools) - set(MINING_PRODUCER_LABELS))
            if unknown:
                parser.error(f"--asked-tools: unknown BGC Mining tool(s) {', '.join(unknown)}; the tools are {', '.join(MINING_PRODUCER_LABELS)}")
        assembly_path = Path(args.assembly) if args.assembly else None
        input_from_step = None
        starfish_dir = None
        if args.sample_input and not args.from_gene_prediction:
            parser.error("--sample-input belongs to --from-gene-prediction: it names the input Gene Prediction's output is compared with")
        if args.every_gene and args.from_gene_prediction:
            parser.error(EVERY_GENE_STEP_0_REFUSAL)
        if args.from_gene_prediction:
            # Gene Prediction's annotated GenBank is the assembly, named and checked (T552): refused before the reporter and any work.
            if args.assembly or args.fasta or args.gff:
                parser.error("--from-gene-prediction names the assembly itself (Gene Prediction's GenBank): do not give --assembly, --fasta or --gff")
            try:
                hand_off = resolve_hand_off(sample_dir, sample_input=Path(args.sample_input).expanduser() if args.sample_input else None)
            except HandOffRefused as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 1
            assembly_path, input_from_step = hand_off.genbank, hand_off.metadata()
            starfish_dir = hand_off.starfish.directory if hand_off.starfish is not None else None  # Gene Prediction ran starfish on this input (T569)
        reporter = _reporter(args)
        run_cf = getattr(args, "run_corefinder", False) and not getattr(args, "skip_corefinder", False)
        # Pre-flight: every search this consolidation will run (MIBiG DIAMOND, BiG-SCAPE, CoreFinder
        # when asked), against the database directory it will use, before the first prediction is
        # read: a missing DIAMOND, KnownClusterBlast database, Pfam file or BiG-SCAPE env used to
        # surface mid-run, after the MIBiG search (T118). A skipped search is not verified.
        _apply_mibig_dir(args.mibig_dir)
        # With --from-gene-prediction BiG-SCAPE is never run (T616, decided 2026-10-31): it is not verified, and the consolidation records it as skipped
        for tool in required_tools_for_consolidation(
            skip_mibig_blast=args.skip_mibig_blast,
            skip_bigscape=args.skip_bigscape,
            run_corefinder=run_cf,
            from_gene_prediction=args.from_gene_prediction,
        ):
            ensure_tool_ready(tool, reporter=reporter, auto_download=False)
        if run_cf:
            prepare_corefinder(reporter=reporter)
        reporter.complete_initialization()
        log = reporter.start_tool(BGC_MINING, 1, 1, "Consensus Consolidation")
        reporter.progress(
            f"Consolidating BGC Mining multi-tool predictions in {args.sample_dir}...",
            log_file=log,
        )
        report = consolidate_sample(
            sample_dir=Path(args.sample_dir),
            output_dir=Path(args.output_dir) if args.output_dir else None,
            assembly_path=assembly_path,
            fasta_path=Path(args.fasta) if args.fasta else None,
            gff_path=Path(args.gff) if args.gff else None,
            input_from_step=input_from_step,
            starfish_dir=starfish_dir,
            reporter=reporter,
            log_file=log,
            min_overlap_bp=args.min_overlap_bp,
            min_overlap_fraction=args.min_overlap_fraction,
            captain_max_distance_bp=args.captain_max_distance_bp,
            every_gene=args.every_gene,
            run_corefinder=run_cf,
            skip_corefinder=not run_cf,
            skip_bigscape=args.skip_bigscape,
            skip_mibig_blast=args.skip_mibig_blast,
            bigscape_cutoff=args.bigscape_cutoff,
            bigscape_classify=args.bigscape_classify,
            mibig_evalue=args.mibig_evalue,
            mibig_db_dir=_mibig_dir_arg(args.mibig_dir),
            mibig_threads=args.cpus,
            bigscape_cores=args.cpus,
            corefinder_threads=args.cpus,
            timeout_min=args.timeout_min,
            sample_metadata=_sample_metadata_from_args(args),
            only=only,
            asked_tools=asked_tools,
        )
        reporter.progress(
            f"Consolidated {len(report.bgcs)} BGC(s) across {len(report.tools_detected)} tool(s).",
            log_file=log,
        )
        reporter.complete_tool(
            BGC_MINING, 1, 1, "Consensus Consolidation", details=str(args.sample_dir)
        )
        reporter.complete_step(BGC_MINING)
        # the end of BGC Mining on the Snakemake path (the `bgc_consolidation` rule): the tree's manifest, as `funsuite bgc-mining` and a web job write
        # it (T627; a layout-2 tree only)
        refresh_manifest(sample_dir)
        reporter.close()

    elif args.command == "bigscape":
        # a sample directory that is not there (T160) and a wrong --only (T133) fail before anything
        # else, naming the path
        in_p = _sample_directory_argument(parser, args.input_path)
        only = _only_argument(parser, args.only, in_p, "BiG-SCAPE --only")
        reporter = _reporter(args)
        _apply_pfam_path(args.pfam_path)
        ensure_tool_ready("bigscape", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        out_dir = (
            Path(args.output_dir).expanduser().resolve()
            if args.output_dir
            else write_path(in_p, "bigscape")
        )
        log = reporter.start_tool(BGC_MINING, 1, 1, "BiG-SCAPE Clustering")
        # Only the selected files reach BiG-SCAPE (T108): the same set before and after the
        # sample was consolidated, whatever else lies under the directory; with --only, only the
        # directories the rule declared (T133).
        staged = stage_sample_inputs(in_p, out_dir, reporter=reporter, log_file=log, only=only)
        bs_run = run_bigscape(
            input_dir=staged,
            output_dir=out_dir,
            pfam_path=Path(args.pfam_path).expanduser().resolve() if args.pfam_path else None,
            cores=args.cpus,
            cutoff=args.cutoff,
            classify=args.classify,
            label=args.label,
            reporter=reporter,
            log_file=log,
            timeout_min=args.timeout_min,
        )
        reporter.complete_tool(BGC_MINING, 1, 1, "BiG-SCAPE Clustering", details=str(bs_run.cutoff_dir))
        reporter.complete_step(BGC_MINING)
        reporter.close()

    elif args.command == "bootstrap-bigscape":
        reporter = _reporter(args, stage="Installation")
        bootstrap_bigscape(reporter=reporter)
        reporter.close()

    elif args.command == "mibig-blast":
        # A sample directory that is not there (T160) and a wrong --only (T148) fail before the
        # reporter, the pre-flight and any work, naming the path
        in_p = _sample_directory_argument(parser, args.input_path)
        only = _only_argument(parser, args.only, in_p, "mibig-blast --only")
        reporter = _reporter(args)
        _apply_mibig_dir(args.mibig_dir)
        ensure_tool_ready("mibig_blast", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        out_dir = (
            Path(args.output_dir).expanduser().resolve()
            if args.output_dir
            else write_path(in_p, "mibig_blast")
        )
        log = reporter.start_tool(BGC_MINING, 1, 1, "MIBiG DIAMOND search (KnownClusterBlast scoring)")
        from .consolidation import ConsolidationEngine

        # Single-tool command (T73): parse the raw predictions, search and write only the
        # MIBiG summary into out_dir. No consensus merge and no consolidated/ set, which is
        # the declared output of `funsuite consolidate` and the bgc_consolidation rule. Any
        # MIBiG error propagates and fails the command.
        summary_json = ConsolidationEngine().mibig_blast_sample(
            sample_results_dir=in_p,
            output_dir=out_dir,
            reporter=reporter,
            log_file=log,
            mibig_db_dir=_mibig_dir_arg(args.mibig_dir),
            mibig_evalue=args.evalue,
            mibig_threads=args.cpus,
            timeout_min=args.timeout_min,
            only=only,
        )
        reporter.complete_tool(
            BGC_MINING, 1, 1, "MIBiG DIAMOND search (KnownClusterBlast scoring)", details=str(summary_json)
        )
        reporter.complete_step(BGC_MINING)
        reporter.close()

    elif args.command in ("view", "serve", "server"):
        # The server writes no run log of its own: a web job's reporter resolves its directory
        # when it starts, so the flag reaches the jobs as FUNSUITE_LOG_DIR (T129; before, ignored).
        if args.log_dir is not None:
            os.environ[LOG_DIR_VARIABLE] = str(Path(args.log_dir).expanduser().resolve())
        return run_view(
            results_path=args.results_path,
            port=args.port,
            host=getattr(args, "host", "127.0.0.1"),
            upload_dir=getattr(args, "upload_dir", "uploads"),
            no_browser=args.no_browser,
            source_url=getattr(args, "source_url", DEFAULT_SOURCE_URL),
        )

    elif args.command == "bgc-annotate":
        raw_input = args.input_path or args.sample_dir_or_json
        if not raw_input:
            parser.error(
                "Please provide a sample directory (e.g. results/NC_007199.1) "
                "or explicit path to fungi_bgc_consolidated.json"
            )
        consolidated_json, annotate_dir = _resolve_consolidated_input(parser, raw_input, BGC_ANNOTATE_DIR)
        out_p = Path(args.output_path).expanduser().resolve() if args.output_path else annotate_dir / BGC_ANNOTATE_REPORT.name
        names = None if args.annotators is None else [name for name in args.annotators.split(",") if name.strip()]
        # an opt-in annotator asked for by its own flag (decision 38, following decision 15) joins the list (T339)
        names = with_opt_in(names, [*(["cupp"] if args.cupp else []), *([StructureSearch.name] if args.structure_search else [])])
        explicit_names = names
        # the HIT-EC EC predictor is a default annotator that --no-hitec turns off (T471, decision 58)
        if args.no_hitec:
            if explicit_names is not None and EcPredictorHitec.name in explicit_names:
                parser.error(f"--no-hitec: --annotators names {EcPredictorHitec.name}, which it turns off; drop one of the two")
            names = [name for name in (default_annotator_names() if names is None else names) if name != EcPredictorHitec.name]
        # the ConTP transporter annotator is a default annotator that --no-contp turns off (T540, the user's answers of 2026-10-29)
        if args.no_contp:
            if explicit_names is not None and Contp.name in explicit_names:
                parser.error(f"--no-contp: --annotators names {Contp.name}, which it turns off; drop one of the two")
            names = [name for name in (default_annotator_names() if names is None else names) if name != Contp.name]
        try:
            annotators = resolve_annotators(names)
        except ValueError as exc:
            parser.error(f"--annotators: {exc}")
        # the hold-out of the reference databases (T441 a) is an option of reference_homology (curated_match follows it): asked for with it left out is an error
        reference_holdout = _holdout_request(parser, args)
        if reference_holdout.active and ReferenceHomology.name not in {annotator.name for annotator in annotators}:
            parser.error(f"--holdout / --exclude-reference-taxon: the {ReferenceHomology.name} annotator is not in this run (--annotators)")
        # the opt-in sensitive eggNOG-mapper search (T594) is an option of that annotator: asked for with it left out is an error
        annotator_options: dict[str, dict[str, object]] = {}
        # the structure search's scope (T287 split (b)) is an option of that annotator: asked for with it left out is an error, and 'dark' needs the InterProScan rows of the same run
        if StructureSearch.name in {annotator.name for annotator in annotators}:
            problem = structure_search_scope_problem(args.structure_search_scope, [annotator.name for annotator in annotators])
            if problem:
                parser.error(f"--structure-search-scope: {problem}")
            annotator_options[StructureSearch.name] = {"scope": args.structure_search_scope}
        elif args.structure_search_scope != STRUCTURE_SEARCH_DEFAULT_SCOPE:
            parser.error("--structure-search-scope: the structure_search annotator is not in this run (add --structure-search or list it in --annotators)")
        if args.eggnog_sensitive:
            if "eggnog_mapper" not in {annotator.name for annotator in annotators}:
                parser.error("--eggnog-sensitive: the eggnog_mapper annotator is not in this run (--annotators)")
            annotator_options["eggnog_mapper"] = {"sensitive": True}
        # DeepTMHMM2 left out of the InterProScan run (T655) is an option of that annotator too: asked for with it left out is an error
        if args.no_deeptmhmm2:
            if InterProScanIngest.name not in {annotator.name for annotator in annotators}:
                parser.error(f"--no-deeptmhmm2: the {InterProScanIngest.name} annotator is not in this run (--annotators)")
            annotator_options[InterProScanIngest.name] = {"deeptmhmm2": False}
        # A missing or unreadable BGC Mining report or GenBank is a usage error (exit 2), raised before the reporter,
        # the pre-flight or any work, as for the other steps (T136).
        try:
            scope = load_scope(consolidated_json)
        except ReportInputError as exc:
            parser.error(str(exc))
        # a genome annotated over every gene under the limit of a run over the genes of the BGCs is refused now, not stopped hours in
        limit_problem = every_gene_limit_problem(scope, args.timeout_min)
        if limit_problem:
            parser.error(f"--timeout-min: {limit_problem}")
        if reference_holdout.needs_genome_taxon and not any(scope.sample_taxon.get(key) for key in ("tax_id", "organism")):
            parser.error(
                f"--holdout {reference_holdout.mode} needs the genome's NCBI taxon to tell which references are its own, and the BGC Mining report records neither a tax_id nor an organism "
                "(sample sheet, GenBank /db_xref taxon, --tax-id of funsuite bgc-mining)"
            )
        reporter = _reporter(args)
        # Pre-flight: the tools of every annotator this run will use are verified before any work starts (no
        # downloads during initialization), a licensed tool only when the user chose it at `funsuite setup` (T668: DeepLoc 2.1,
        # SignalP 6, Phobius; a tool chosen must work); one that was not chosen is said so, and the run goes on without it.
        annotator_names = [annotator.name for annotator in annotators]
        # The input's kind decides what is verified (T701, decision 80): a Gene Prediction single-sequence input leaves out the assets an annotator reads nothing of for it.
        for tool in tools_left_out_for_input(annotator_names, scope.input_from_step):
            reporter.initialization(f"{tool}: not verified, the input is a Gene Prediction single sequence and no annotator of this run reads it")
        # The host context decides what is verified too (T683, decision 79): a host-gated annotator (EffectorP and LOCALIZER for plant or both, FunVFPred for animal or both) that does not run under
        # it records itself not requested and needs its files and environment installed no more than a tool the run never calls; a host that declares none (the curated-Starship batch)
        # needs neither.
        for tool, why in tools_left_out_for_host(annotator_names, args.host_context, scope.input_from_step):
            reporter.initialization(f"{tool}: not verified, {why}")
        for tool in required_tools_for_step(
            BGC_ANNOTATE, annotators=annotator_names, input_from_step=scope.input_from_step, host_context=args.host_context
        ):
            # InterProScan is verified for the run that is made: without DeepTMHMM2 its data, image and engine-memory floor are not demanded (T655)
            ensure_tool_ready(tool, reporter=reporter, auto_download=False, **({"deeptmhmm2": False} if args.no_deeptmhmm2 and tool == INTERPROSCAN_TOOL else {}))
        for tool in unrequested_licensed_tools(annotator_names):
            reporter.initialization(f"{tool}: {not_chosen_note(tool)}")
        reporter.complete_initialization()
        label = (
            f"Annotation runner ({', '.join(annotator.name for annotator in annotators)})"
            if annotators
            else "Annotation runner (no annotator)"
        )
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, label)
        reporter.progress(
            f"Scope: {len(scope.bgcs)} consolidated BGC(s), {len(scope.genes)} gene(s), {len(scope.proteins)} distinct "
            f"protein(s) (sequence keys); {sum(1 for gene in scope.genes.values() if gene.seq_key is None)} gene(s) "
            "without a usable translation are annotated by no annotator.",
            log_file=log,
        )
        reporter.progress(
            f"Host context: {args.host_context}"
            + (
                ""
                if args.host_context != DEFAULT_HOST_CONTEXT
                else f" ({HOST_CONTEXT_UNDECLARED_REASON}: an annotator whose positive class needs a host records itself not requested; {HOST_CONTEXT_HOW})"
            ),
            log_file=log,
        )
        if reference_holdout.active:
            reporter.progress(
                f"Reference hold-out ({reference_holdout.mode}): reference_homology (and curated_match, which follows it) leave out {reference_holdout.words()} "
                "when the kept DIAMOND tables are read, and the KnownClusterBlast rows of the same entries are left out of context_ingest's rows; "
                + (
                    f"the search keeps {depth_words(reference_holdout.search_depth)} per query and database (--reference-search-depth), so it is searched again unless this tree's kept tables are as deep."
                    if reference_holdout.deeper
                    else "no search is repeated."
                ),
                log_file=log,
            )
        if not annotators:
            why = (
                f"none was listed (built: {', '.join(sorted(ANNOTATORS))}; default: {', '.join(default_annotator_names()) or 'none'})"
                if ANNOTATORS
                else "none is built"
            )
            reporter.progress(f"No annotator runs: {why}. The report records that no annotator ran.", log_file=log)
        report = run_bgc_annotate(
            scope,
            out_p,
            annotators,
            cpus=args.cpus,
            timeout_min=args.timeout_min,
            log=lambda line: reporter.progress(line, log_file=log),
            annotator_options=annotator_options,
            host_context=args.host_context,
            reference_holdout=reference_holdout,
        )
        ran = {annotator.name for annotator in annotators}
        reasons: dict[str, str] = {}
        for run in report.tool_runs:
            if run.annotator == RECONCILE_ANNOTATOR:
                # reconciliation searches nothing: its line says what it decided (T279), or why it failed
                if run.status == "done":
                    reporter.progress(reconciliation_line(report), log_file=log)
                else:
                    reasons.setdefault(run.annotator, run.reason or "failed")
                continue
            if run.status == "done":
                reporter.progress(
                    f"{run.annotator} ({run.tool} {run.tool_version}): {run.keys_with_rows} of {run.keys_searched} "
                    "protein(s) with at least one row.",
                    log_file=log,
                )
            elif run.status == "failed":
                reasons.setdefault(run.annotator, run.reason or "failed")
            elif run.annotator in ran:
                # a tool of an annotator this run used that did not run here (a licensed tool not chosen at setup, a member
                # the InterProScan run left out, T275): said, never replaced by a row
                reporter.progress(f"{run.annotator} ({run.tool}): not run: {run.reason}", log_file=log)
        for name, reason in reasons.items():
            reporter.warn(f"{name} failed: {reason}", log_file=log)
        reporter.progress(f"BGC Annotate report: {out_p} (status {report.status}).", log_file=log)
        # T280: the exports of the summaries (bgc_annotate/exports/), or why there are none
        exports = report.metadata.get("exports") or {}
        exports_dir = out_p.parent / BGC_ANNOTATE_EXPORTS_DIR.name
        if exports.get("status") == "written":
            reporter.progress(
                f"Exports: {exports_dir} (BGC table, GFF3 and gene table; {exports.get('genbank_files', 0)} GenBank "
                f"file(s) in {exports_dir.name}/clusters/, {exports.get('gene_rows', 0)} gene row(s)).",
                log_file=log,
            )
        elif exports.get("status") == "failed":
            reporter.warn(str(exports.get("reason")), log_file=log)
        failed = list(reasons)
        if failed:
            reporter.warn(
                f"{len(failed)} annotator(s) failed ({', '.join(failed)}): their chunks that succeeded are cached, so a "
                "re-run searches only the others.",
                log_file=log,
            )
            # The level line (T452): the report is degraded (or failed, when no annotator answered); the exit status stays 1.
            reporter.complete_step(BGC_ANNOTATE, report.step_status)
            reporter.close(ok=False)
            return 1
        if exports.get("status") == "failed":
            reporter.complete_step(BGC_ANNOTATE, report.step_status)
            reporter.close(ok=False)
            return 1
        reporter.complete_tool(BGC_ANNOTATE, 1, 1, label, details=out_p.name)
        reporter.complete_step(BGC_ANNOTATE, report.step_status)
        reporter.close()

    elif args.command == "chemical-structure":
        if getattr(args, "maspr_startup_timeout_removed", None) is not None:
            parser.error(RETIRED_STARTUP_TIMEOUT_MESSAGE)
        raw_input = args.input_path or args.sample_dir_or_json
        if not raw_input:
            parser.error(
                "Please provide a sample directory (e.g. results/GCA_014839625.1) "
                "or explicit path to fungi_bgc_consolidated.json"
            )

        consolidated_json, chemical_structure_dir = _resolve_consolidated_input(parser, raw_input)
        default_out = chemical_structure_dir / CHEMICAL_STRUCTURE_REPORT.name

        out_p = (
            Path(args.output_path).expanduser().resolve()
            if args.output_path
            else default_out
        )
        tsv_p = (
            Path(args.output_tsv).expanduser().resolve()
            if getattr(args, "output_tsv", None)
            else out_p.parent / "stachelhaus_nn_predictions.tsv"
        )
        maspr_p = (
            Path(args.maspr_output).expanduser().resolve()
            if args.maspr_output
            else None
        )

        paras_asked = bool(getattr(args, "paras", True))
        paras_model = getattr(args, "paras_model", None)
        if paras_model is not None and not paras_asked:
            parser.error("--paras-model chooses the model PARAS asks: it cannot be combined with --no-paras")
        reporter = _reporter(args)
        engine = getattr(args, "engine", "ensemble")
        skip_raichu = getattr(args, "skip_raichu", False)
        skip_bgc_map = getattr(args, "skip_bgc_map", False)
        _apply_maspr_env(getattr(args, "maspr_env", None))
        chemical_structure_label = (
            "Structure Prediction (routed: MASPR)"
            if engine == "maspr"
            else "Structure Prediction (routed: Stachelhaus-NN & RAIChU)"
        )
        # Pre-flight: every engine this run will call is verified before any work starts
        # (no downloads during initialization).
        for tool in required_tools_for_step(
            CHEMICAL_STRUCTURE, engine=engine, skip_raichu=skip_raichu, skip_bgc_map=skip_bgc_map, paras=paras_asked
        ):
            ensure_tool_ready(tool, reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        log = reporter.start_tool(CHEMICAL_STRUCTURE, 1, 1, chemical_structure_label)
        paras_runner = (
            ParasRunner(
                model=paras_model or PARAS_DEFAULT_MODEL,
                threads=args.cpus,
                on_line=lambda line: reporter.progress(f"[paras driver] {line}", log_file=log, stdout=False),
            )
            if paras_asked
            else None
        )
        if paras_runner is not None:
            reporter.progress(
                f"PARAS (on by default; --no-paras turns it off): upstream's {paras_runner.model} model (one driver process in the "
                f"funsuite-paras env, the model from {paras_root()}, no network) on the proteins the routes let an A-domain "
                "predictor read; its call is added to their predictor_calls and is the first of the order while its vote fraction "
                "is at or above the provisional floor.",
                log_file=log,
            )
        reporter.progress(
            f"Routing the cores and predicting the structures the routes allow for {consolidated_json.name}...",
            log_file=log,
        )

        svg_dir = getattr(args, "svg_dir", None)

        maspr_runner = (
            MasprRunner(
                k=getattr(args, "maspr_k", MASPR_DEFAULT_K),
                flank=getattr(args, "maspr_flank", MASPR_DEFAULT_FLANK),
                env=getattr(args, "maspr_env", None),
                threads=args.cpus,
                on_line=lambda line: reporter.progress(f"[maspr driver] {line}", log_file=log, stdout=False),
            )
            if engine == "maspr"
            else None
        )
        predictor = ChemicalStructurePredictor(
            maspr=maspr_runner,
            timeout_min=args.timeout_min,
            cpus=args.cpus,
            paras=paras_runner,
            gene_scope=getattr(args, "gene_scope", DEFAULT_GENE_SCOPE),
        )
        report = predictor.process_sample(
            input_path=consolidated_json,
            output_path=out_p,
            maspr_file=maspr_p,
            output_tsv_path=tsv_p,
            engine=engine,
            antismash_dir=getattr(args, "antismash_dir", None),
            output_svg_dir=svg_dir,
            skip_raichu=skip_raichu,
            skip_bgc_map=skip_bgc_map,
            skip_ripp=getattr(args, "skip_ripp", False),
        )

        # The routes in plain words (decision D3; the codes are in chemical_structure.json and structure_routes.tsv), then how
        # many records carry a structure and why the others carry none.
        reporter.progress(f"{step_title(CHEMICAL_STRUCTURE)} complete: {report.total_bgcs} BGC(s) evaluated.", log_file=log)
        reporter.progress(
            f"Structure routes: {route_count_words(report.route_counts, report.total_bgcs)}. The route decides the engines: "
            "RAIChU runs for Assembled only; Partial records building blocks without a SMILES; the other routes run no engine.",
            log_file=log,
        )
        reporter.progress(f"Structures: {no_structure_words(report.predictions)}.", log_file=log)
        raichu_count = sum(1 for p in report.predictions if p.predicted_structure_smiles)
        if raichu_count:
            reporter.progress(
                f"RAIChU synthesized {raichu_count} chemical structure(s) (SMILES and SVG diagrams).",
                log_file=log,
            )
        if scope_line := scope_words((p.structure_scope for p in report.predictions), "structures"):
            reporter.progress(scope_line, log_file=log)
        partial_count = int(report.metadata.get("raichu_structures_partial", 0) or 0)
        if partial_count:
            reporter.progress(
                f"{partial_count} of them are partial (a wildcard atom for an unassigned module): kept and "
                "flagged in structure_completeness, and withheld from BGC-MAP (metadata.withheld.bgc_map).",
                log_file=log,
            )
        paras_meta = report.metadata.get("paras")
        if isinstance(paras_meta, dict):
            reporter.progress(
                f"{paras_meta['tool']} ({paras_meta['model']}, {paras_meta['score_kind']}): {paras_meta['proteins_asked']} "
                f"protein(s) asked in {paras_meta['driver_runs']} driver run(s), {paras_meta['domains_found']} A domain(s) "
                f"found; joined to {paras_meta['domains_joined']} of Chemical Structure's A domains, {paras_meta['domains_not_joined']} "
                f"could not be joined (metadata.chemical_structure_warnings, stage paras); {paras_meta['calls_recorded']} A-domain "
                "record(s) carry its call.",
                log_file=log,
            )
        selection_meta = report.metadata.get("substrate_selection")
        if isinstance(selection_meta, dict) and selection_meta.get("domains_selected"):
            reporter.progress(
                f"Substrate selection (rule version {selection_meta['version']}, order {', '.join(selection_meta['order'])}, PARAS "
                f"first from a vote fraction of {selection_meta['paras_vote_fraction_floor']}, provisional): "
                f"{selection_meta['domains_selected']} A domain(s); {selection_meta['called_by_paras_above_floor']} called by PARAS "
                f"above the floor; {selection_meta['drawn_differs_from_called']} drawn with another call than the called one "
                f"(stage substrate-selection of chemical_structure_warnings); {selection_meta['implausible_for_taxon']} with a "
                "substrate not met in fungi in the references (implausible_for_taxon, a review marker, never a veto).",
                log_file=log,
            )
        map_scored = sum(1 for p in report.predictions if getattr(p, "bgc_map_match_score", None) is not None)
        if map_scored:
            reporter.progress(
                f"BGC-MAP scored {map_scored} synthesized structure(s) via cross-attention matching.",
                log_file=log,
            )
        reporter.progress(
            f"Delivered catalytic domain predictions TSV: {tsv_p.name}",
            log_file=log,
        )
        reporter.progress(
            f"Delivered structure routes TSV: {ROUTES_TSV_NAME} (one row per BGC and one per core enzyme, beside {out_p.name}).",
            log_file=log,
        )
        hints_drawn = int(report.metadata.get("hint_svgs_drawn", 0) or 0)
        hints_failed = int(report.metadata.get("hint_svgs_failed", 0) or 0)
        if hints_drawn or hints_failed:
            # T245: antiSMASH's core structure of each hint, drawn by PIKAChU for the Chemical Structure tab (a hint, never a prediction).
            reporter.progress(
                f"antiSMASH's core structure hints drawn by PIKAChU: {hints_drawn} of {hints_drawn + hints_failed} hint "
                f"entries, in {HINT_SVG_DIR_NAME}/ beside {out_p.name} (recorded as the svg of each hint; a hint is never scored)"
                + (f"; {hints_failed} could not be drawn (metadata.chemical_structure_warnings, stage routing-evidence)" if hints_failed else "")
                + ".",
                log_file=log,
            )
        reporter.complete_tool(
            CHEMICAL_STRUCTURE,
            1,
            1,
            chemical_structure_label,
            details=f"{out_p.name}, {tsv_p.name}, {ROUTES_TSV_NAME}",
        )
        reporter.complete_step(CHEMICAL_STRUCTURE, report.step_status)
        reporter.close()

    elif args.command == "chemical-classification":
        raw_input = getattr(args, "input_path", None) or getattr(args, "sample_dir_or_json", None) or "results"
        in_p = Path(raw_input).expanduser().resolve()
        if not in_p.exists():
            parser.error(f"Input path does not exist: {in_p}")

        if getattr(args, "skip_chamois_removed", False):
            parser.error(
                "--skip-chamois was removed: CHAMOIS is off unless you ask for it, so there is "
                "nothing to skip. Drop the flag to run no CHAMOIS, or pass --chamois to predict "
                "ChemOnt classes from the genes of each region (it runs locally in the "
                "funsuite-chamois env and sends nothing anywhere)."
            )
        # A sample with no report, a file that is not JSON and JSON of another shape are usage
        # errors (exit 2, as `funsuite chemical-structure` answers a missing input), raised before the
        # reporter, the pre-flight or any work (T136).
        try:
            chemical_classification_input = ChemicalClassifier.read_input(in_p)
        except ReportInputError as exc:
            parser.error(str(exc))
        bgc_mac = bool(getattr(args, "bgc_mac", False))
        if bgc_mac and getattr(args, "skip_bgc_mac", False):
            parser.error(
                "--bgc-mac and --skip-bgc-mac contradict each other: BGC-MAC is opt-in, so --skip-bgc-mac "
                "has no effect; drop it (or drop --bgc-mac)."
            )
        reporter = _reporter(args)
        if getattr(args, "skip_bgc_mac", False):
            reporter.warn(
                "--skip-bgc-mac has no effect: BGC-MAC is opt-in and runs only with --bgc-mac. "
                "It was not requested here, so no BGC-MAC run happens."
            )
        skip_npclassifier = getattr(args, "skip_npclassifier", False)
        skip_classyfire = getattr(args, "skip_classyfire", False)
        chamois = bool(getattr(args, "chamois", False))
        _refuse_retired_npclassifier_options(parser, args, "--npclassifier-")
        try:
            cf_config = _classyfire_config_from_args(args)
        except ValueError as exc:
            parser.error(str(exc))
        # Pre-flight: NP-Classifier (clone, models, helper environment), the ClassyFire settings and, only with
        # --bgc-mac (opt-in, decision 55) the BGC-MAC assets and, only with --chamois (opt-in, T101), CHAMOIS
        # (FUNSUITE_CHAMOIS_ENV) are verified before any work starts (no downloads at runtime).
        # The ClassyFire REST adapter is checked with the flags given here rather than with the
        # package defaults.
        for tool in required_tools_for_step(
            CHEMICAL_CLASSIFICATION,
            bgc_mac=bgc_mac,
            skip_npclassifier=skip_npclassifier,
            skip_classyfire=skip_classyfire,
            chamois=chamois,
        ):
            if tool == "classyfire":
                _ensure_classyfire_ready(cf_config)
            else:
                ensure_tool_ready(tool, reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        tool_label = (
            "Chemical Classification ("
            + ("BGC-MAC / " if bgc_mac else "")
            + ("CHAMOIS / " if chamois else "")
            + "NPClassifier / ClassyFire / FunSuite class rule)"
        )
        log = reporter.start_tool(CHEMICAL_CLASSIFICATION, 1, 1, tool_label)
        not_asked = [
            f"{name} not requested: pass {flag} to add it"
            for name, flag, asked in (("BGC-MAC", "--bgc-mac", bgc_mac), ("CHAMOIS", "--chamois", chamois))
            if not asked
        ]
        reporter.progress(
            "Assigning "
            + ("BGC-MAC, " if bgc_mac else "")
            + ("CHAMOIS, " if chamois else "")
            + f"NPClassifier, ClassyFire, MIBiG-hit and rule-based class labels for {in_p.name}"
            + (f" ({'; '.join(not_asked)})" if not_asked else "")
            + "...",
            log_file=log,
        )

        classifier = ChemicalClassifier(timeout_min=args.timeout_min, cpus=args.cpus)
        report = classifier.process_sample(
            input_path=in_p,
            output_path=Path(args.output_path).expanduser().resolve() if args.output_path else None,
            output_tsv=Path(args.output_tsv).expanduser().resolve() if getattr(args, "output_tsv", None) else None,
            log_file=log,
            bgc_mac=bgc_mac,
            skip_bgc_mac=bool(getattr(args, "skip_bgc_mac", False)),
            skip_npclassifier=skip_npclassifier,
            skip_classyfire=skip_classyfire,
            classyfire_client=None if skip_classyfire else ClassyFireClient(cf_config),
            chamois=chamois,
        )

        raichu_classified = int(report.metadata.get("raichu_structures_classified", 0) or 0)
        no_bgc = report.total_classified_bgcs == 0
        chemical_classification_msg = (
            f"0 BGCs in {chemical_classification_input.source_json}: nothing to classify (a genome with no BGC is a result, "
            "not an error: exit status 0)."
            if no_bgc
            else f"{step_title(CHEMICAL_CLASSIFICATION)} complete: {report.total_classified_bgcs} BGC(s) processed."
        )
        if raichu_classified > 0:
            chemical_classification_msg += f" ({raichu_classified} RAIChU synthesized structure(s) parsed)"
        partial_count = int(report.metadata.get("structures_partial", 0) or 0)
        if partial_count > 0:
            chemical_classification_msg += (
                f" ({partial_count} partial structure(s) with a wildcard atom: sent to no service, "
                "see metadata.withheld)"
            )
        if scope_line := scope_words((c.structure_scope for c in report.classifications), "classes"):
            chemical_classification_msg += f" {scope_line}"
        mac_count = sum(1 for c in report.classifications if c.bgc_mac_prediction)
        if mac_count > 0:
            chemical_classification_msg += f" ({mac_count} BGC-MAC classified: a secondary opinion that sets no class)"
        mac_no_region = int(report.metadata.get("bgc_mac_no_antismash_region", 0) or 0)
        if mac_no_region > 0:
            chemical_classification_msg += f" ({mac_no_region} BGC-MAC skipped: antiSMASH predicted no BGC there)"
        chamois_count = int(report.metadata.get("chamois_classified", 0) or 0)
        chamois_missed = len(report.metadata.get("chamois_warnings", []) or [])
        if chamois_count > 0:
            chemical_classification_msg += f" ({chamois_count} CHAMOIS predicted)"
        if chamois_missed > 0:
            chemical_classification_msg += (
                f" ({chamois_missed} CHAMOIS miss(es): blocks left null, see "
                "metadata.chamois_warnings)"
            )
        chamois_no_region = int(report.metadata.get("chamois_no_antismash_region", 0) or 0)
        if chamois_no_region > 0:
            chemical_classification_msg += f" ({chamois_no_region} CHAMOIS skipped: antiSMASH predicted no BGC there)"
        np_count = int(report.metadata.get("npclassifier_classified", 0) or 0)
        np_failed = len(report.metadata.get("npclassifier_warnings", []) or [])
        if np_count > 0:
            chemical_classification_msg += f" ({np_count} NPClassifier classified)"
        if np_failed > 0:
            chemical_classification_msg += (
                f" ({np_failed} NPClassifier failure(s): fields left null, see "
                "metadata.npclassifier_warnings)"
            )
        cf_count = int(report.metadata.get("classyfire_classified", 0) or 0)
        cf_failed = len(report.metadata.get("classyfire_warnings", []) or [])
        if cf_count > 0:
            chemical_classification_msg += f" ({cf_count} ClassyFire classified)"
        if cf_failed > 0:
            chemical_classification_msg += (
                f" ({cf_failed} ClassyFire miss(es)/failure(s): fields left null, see "
                "metadata.classyfire_warnings)"
            )
        reporter.progress(
            chemical_classification_msg,
            log_file=log,
        )
        services = [
            name for name, skipped in (("NPClassifier", skip_npclassifier), ("ClassyFire", skip_classyfire)) if not skipped
        ]
        if not no_bgc and not raichu_classified and not partial_count:
            reporter.progress(
                f"0 of {report.total_classified_bgcs} BGC(s) have a predicted structure"
                + (f": {' and '.join(services)} had nothing to classify" if services else ""),
                log_file=log,
            )
        reporter.complete_tool(
            CHEMICAL_CLASSIFICATION,
            1,
            1,
            tool_label,
            details=(
                f"0 BGCs in {chemical_classification_input.source_json.name}"
                if no_bgc
                else f"Processed {report.total_classified_bgcs} BGCs"
            ),
        )
        reporter.complete_step(CHEMICAL_CLASSIFICATION, report.step_status)
        reporter.close()

    elif args.command == "bioactivity-properties":
        raw_input = (
            getattr(args, "input_path", None)
            or getattr(args, "sample_dir_or_input", None)
            or getattr(args, "input_file", None)
            or "results"
        )
        in_p = Path(raw_input).expanduser().resolve()
        if not in_p.exists():
            parser.error(f"Input path does not exist: {in_p}")

        if not (in_p.is_dir() or in_p.suffix == ".json"):
            # Bioactivity & Properties has no feature-file mode: it only reads the JSON reports of BGC Mining, Chemical Structure and Chemical Classification.
            parser.error(
                f"Bioactivity & Properties expects a sample results directory or a BGC Mining, Chemical Structure or Chemical Classification JSON report, got: {in_p}"
            )

        if getattr(args, "skip_deeppk_removed", False):
            parser.error(
                "--skip-deeppk was removed: Deep-PK is off unless you ask for it, so there is nothing "
                "to skip. Drop the flag to send nothing, or pass --deeppk to predict with Deep-PK "
                "(it sends the predicted SMILES to the University of Queensland server)."
            )
        skip_admet_ai = bool(getattr(args, "skip_admet_ai", False))
        deeppk = bool(getattr(args, "deeppk", False))
        stray = sorted(
            f"--{name.replace('_', '-')}"
            for name in vars(args)
            if name.startswith("deeppk_") and getattr(args, name) is not None
        )
        if stray and not deeppk:
            parser.error(
                f"{', '.join(stray)} only apply with --deeppk: Deep-PK is off by default and sends "
                "nothing. Add --deeppk to run it, or drop the option."
            )
        try:
            deeppk_config = _deeppk_config_from_args(args) if deeppk else None
        except ValueError as exc:
            parser.error(str(exc))
        # No report, a file that is not JSON or JSON of another shape: a usage error (exit 2), raised
        # before the reporter, the pre-flight or any work (T136).
        try:
            bioactivity_properties_input = read_bioactivity_properties_input(in_p)
        except ReportInputError as exc:
            parser.error(str(exc))
        reporter = _reporter(args)
        # Pre-flight: PIKAChU and, unless skipped, the upstream admet_predict command are verified
        # before any work starts, and the Deep-PK settings only when --deeppk asks for it (no
        # network); nothing is installed at run time.
        for tool in required_tools_for_step(BIOACTIVITY_PROPERTIES, skip_admet_ai=skip_admet_ai, deeppk=deeppk):
            if tool == "deeppk":
                _ensure_deeppk_ready(deeppk_config)
                continue
            ensure_tool_ready(tool, reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        engines = ["PIKAChU"]
        if not skip_admet_ai:
            engines.insert(0, "ADMET-AI")
        if deeppk:
            engines.append("Deep-PK")
        tool_label = f"Bioactivity and Properties ({' + '.join(engines)})"
        log = reporter.start_tool(BIOACTIVITY_PROPERTIES, 1, 1, tool_label)
        reporter.progress(
            f"Profiling the predicted SMILES in {in_p.name}: PIKAChU molecular weight"
            + (
                " (ADMET-AI skipped: logP/TPSA/HBD/HBA/QED/Lipinski stay null)"
                if skip_admet_ai
                else " and ADMET-AI physicochemical/ADMET profile"
            )
            + (
                f"; Deep-PK endpoints from {deeppk_config.endpoint} (--deeppk: the SMILES leave this "
                f"machine; one job, polled every {deeppk_config.poll_interval_s:.0f} s)"
                if deeppk
                else "; Deep-PK not requested (nothing sent; pass --deeppk to add it)"
            )
            + " (bioactivity scores are not computed)...",
            log_file=log,
        )

        predictor = BioactivityPropertiesPredictor(
            skip_admet_ai=skip_admet_ai,
            deeppk=deeppk,
            deeppk_client=DeepPKClient(deeppk_config) if deeppk_config is not None else None,
            timeout_min=args.timeout_min,
            cpus=args.cpus,
        )
        out_p = Path(args.output_path).expanduser().resolve() if getattr(args, "output_path", None) else None
        tsv_p = (
            Path(args.output_tsv).expanduser().resolve()
            if getattr(args, "output_tsv", None)
            else (Path(args.output).expanduser().resolve() if getattr(args, "output", None) else None)
        )
        try:
            report = predictor.process_sample(
                input_path=in_p,
                output_path=out_p,
                output_tsv=tsv_p,
                log_file=log,
            )
        except AdmetAiError as exc:
            # Deep-PK is not here: its failure is recorded per BGC and the report still written (T433, decision 53).
            reporter.progress(f"{step_title(BIOACTIVITY_PROPERTIES)} aborted: {exc}", log_file=log)
            reporter.fail_step(BIOACTIVITY_PROPERTIES, str(exc))
            reporter.close()
            print(f"error: {exc}", file=sys.stderr)
            return 1
        mw_computed = sum(1 for p in report.predictions if p.molecular_weight is not None)
        deeppk_info = report.metadata.get("deeppk") or {}
        if not deeppk:
            deeppk_msg = "Deep-PK not requested (nothing sent; deeppk blocks are null; add --deeppk to run it)"
        elif not deeppk_info.get("smiles_submitted"):
            deeppk_msg = "Deep-PK not called (no predicted SMILES)"
        else:
            deeppk_msg = (
                f"{report.metadata.get('deeppk_profiles', 0)} Deep-PK profile(s) "
                f"({deeppk_info.get('smiles_predicted')}/{deeppk_info.get('smiles_submitted')} unique SMILES, "
                f"{len(deeppk_info.get('failures') or [])} failed, {deeppk_info.get('cache_hits', 0)} cached, "
                f"{len(deeppk_info.get('jobs') or [])} job(s))"
            )
            if deeppk_info.get("error"):
                # A failed service is not a failed step (T433, decision 53): said here, recorded in each record.
                deeppk_msg += (
                    f"; DEEP-PK FAILED, so the report holds no Deep-PK answer for the SMILES it did not reach "
                    f"(each record's metadata.deeppk_error): {str(deeppk_info['error']).rstrip('.')}"
                )
        admet_info = report.metadata.get("admet_ai") or {}
        if skip_admet_ai:
            admet_msg = "ADMET-AI skipped (logP/TPSA/HBD/HBA/QED/Lipinski are null)"
        elif not admet_info.get("smiles_submitted"):
            admet_msg = "ADMET-AI not run (no predicted SMILES)"
        else:
            admet_msg = (
                f"{report.metadata.get('admet_ai_profiles', 0)} ADMET-AI {admet_info.get('version')} "
                f"profile(s) ({admet_info.get('smiles_predicted')}/{admet_info.get('smiles_submitted')} "
                f"unique SMILES; raw CSV: {admet_info.get('output_csv')})"
            )
        partial_count = int(report.metadata.get("structures_partial", 0) or 0)
        partial_msg = (
            f" {partial_count} partial structure(s) with a wildcard atom: nothing computed or sent for "
            "them (metadata.withheld)."
            if partial_count
            else ""
        )
        if scope_line := scope_words((p.structure_scope for p in report.predictions), "values"):
            partial_msg += f" {scope_line}"
        no_bgc = report.total_evaluated_bgcs == 0
        bioactivity_properties_msg = (
            f"0 BGCs in {bioactivity_properties_input.source_json}: nothing to profile (a genome with no BGC is a result, "
            "not an error: exit status 0)."
            if no_bgc
            else (
                f"{step_title(BIOACTIVITY_PROPERTIES)} complete: {report.total_evaluated_bgcs} BGC(s) processed; "
                f"{mw_computed} PIKAChU molecular weight(s); {admet_msg}; {deeppk_msg}."
                f"{partial_msg} Bioactivity propensity scores are not computed (null)."
            )
        )
        reporter.progress(
            bioactivity_properties_msg,
            log_file=log,
        )
        if (
            not no_bgc
            and not int(report.metadata.get("raichu_structures_profiled", 0) or 0)
            and not partial_count
        ):
            engine_names = engines[0] if len(engines) == 1 else f"{', '.join(engines[:-1])} and {engines[-1]}"
            reporter.progress(
                f"0 of {report.total_evaluated_bgcs} BGC(s) have a predicted structure: "
                f"{engine_names} had nothing to profile",
                log_file=log,
            )

        reporter.complete_tool(BIOACTIVITY_PROPERTIES, 1, 1, tool_label, details=str(in_p))
        reporter.complete_step(BIOACTIVITY_PROPERTIES, report.step_status)
        reporter.close()

    elif args.command == "curated-join":
        from .curated_join import run_curated_join

        sample_dir = Path(args.sample_dir_or_json).expanduser().resolve()
        if not sample_dir.is_dir():
            parser.error(f"The sample directory does not exist: {sample_dir}")
        problem = pre_five_step_problem(sample_dir)
        if problem:
            parser.error(problem)
        for report_file, command in ((CHEMICAL_STRUCTURE_REPORT, "chemical-structure"), (BGC_ANNOTATE_REPORT, "bgc-annotate")):
            if not locate_in_tree(sample_dir, report_file).is_file():
                parser.error(f"No report in {sample_dir}: {report_file.as_posix()} is missing; run `funsuite {command} {sample_dir}` first (the join waits for both steps).")
        reporter = _reporter(args)
        reporter.complete_initialization(
            "Nothing to verify up front: RAIChU's environment is checked, before anything is written, only when a BGC is due for the curated re-assembly"
            if not args.skip_reassembly
            else "Nothing to verify: the join runs no tool and downloads nothing"
        )
        label = "Join Chemical Structure and BGC Annotate"
        log = reporter.start_tool(None, 1, 1, label)
        from .curated_reassembly import ReassemblyError

        try:
            join_report = run_curated_join(sample_dir, reassemble=not args.skip_reassembly)
        except (ReportInputError, ReassemblyError) as exc:
            reporter.warn(str(exc), log_file=log)
            reporter.close(ok=False)
            return 1
        reassembly = join_report.reassembly
        reporter.progress(
            f"Curated re-assembly ({reassembly.get('status')}): {reassembly.get('assembled', 0)} assembled, {reassembly.get('not_assembled', 0)} not assembled, {reassembly.get('not_requested', 0)} not requested.",
            log_file=log,
        )
        reporter.progress(
            "Structure of record by BGC: " + ", ".join(f"{basis} {count}" for basis, count in join_report.counts.items()) + ".", log_file=log
        )
        reporter.progress(f"Benchmark of the prediction against the curated structures: {join_report.benchmark['rows']} row(s) in {CURATED_VS_PREDICTED_TABLE.as_posix()}.", log_file=log)
        reporter.progress(f"Joined report: {locate_in_tree(sample_dir, STRUCTURE_OF_RECORD_REPORT)}", log_file=log)
        reporter.complete_tool(None, 1, 1, label, details=str(locate_in_tree(sample_dir, STRUCTURE_OF_RECORD_REPORT)))
        reporter.close()

    elif args.command == "results":
        from .results_layout import MANIFEST_NAME, ResultsLayout, build_manifest, manifest_run_block, migrate_tree, plan_migration, write_manifest

        tree = Path(args.sample_dir).expanduser().resolve()
        if not tree.is_dir():
            parser.error(f"Not a directory: {tree}")
        if args.action == "manifest" and args.verify:
            from .results_layout import verify_manifest

            try:
                problems = verify_manifest(tree)
            except FileNotFoundError as exc:
                print(f"✗ {exc}", file=sys.stderr)
                return 2
            for kind, names in problems.items():
                for name in names:
                    print(f"{kind}: {name}")
            print(f"{tree.name}: " + ("matches its manifest" if not any(problems.values()) else ", ".join(f"{len(v)} {k}" for k, v in problems.items() if v)))
            return 1 if any(problems.values()) else 0
        if args.action == "manifest":
            path = write_manifest(tree, build_manifest(tree, legacy_map=None, run=manifest_run_block(tree)))
            print(f"Wrote {path}")
        elif args.action == "clean-work":
            from .results_layout import clean_work

            print(f"{tree.name}: removed {clean_work(tree)} file(s) from z_work/")
        elif args.dry_run or ResultsLayout(tree).version >= 2:
            moves = plan_migration(tree)
            print(f"{tree.name}: layout {ResultsLayout(tree).version}; {len(moves)} move(s) planned" + ("" if moves else " (nothing to do)"))
            for move in moves:
                print(f"  {move.source} -> {move.target} ({move.reason})")
        else:
            manifest = migrate_tree(tree)
            print(f"{tree.name}: moved into layout 2; {len(manifest['files'])} file(s) in {MANIFEST_NAME}; nothing deleted (second copies are in trash_to_review/).")

    elif args.command == "export":
        from .final_output import FinalOutputError, export_final_output

        tree = Path(args.sample_dir).expanduser().resolve()
        if not tree.is_dir():
            parser.error(f"Not a directory: {tree}")
        try:
            final = export_final_output(tree)
        except FinalOutputError as exc:
            print(f"✗ {exc}", file=sys.stderr)
            return 2
        print(f"{tree.name}: wrote {len(final['files'])} file(s) and {tree.name}.json to {tree / 'h_final_output'}")
        if final.get("funsuite_dirty"):  # T645: the output says so in README.txt and final_report; the terminal says it once
            print(f"  ⚠ the FunSuite checkout had uncommitted changes in {final['funsuite_dirty_files']} tracked file(s): commit {final['funsuite_commit']} alone does not identify this code")
        if args.clean_work:
            from .results_layout import clean_work

            print(f"{tree.name}: removed {clean_work(tree)} file(s) from z_work/")
        coverage = final.get("gene_coverage")  # T638: a Gene Prediction input whose genes are not all annotated and exported; every file is written, the level says what is missing
        if coverage is not None and coverage["status"] != "complete":
            from .final_genes import coverage_line

            print(coverage_line(coverage))
            if coverage["status"] == "failed":
                return 1

    elif args.command == "merge-reports":
        from .server.pipeline_runner import (
            EnrichmentError,
            merged_counts_words,
            read_consolidated_dataset,
            sample_dir_of,
            write_merged_dataset,
        )

        raw_input = args.input_path or args.sample_dir_or_json
        if not raw_input:
            parser.error(
                "Please provide a sample directory (e.g. results/NC_007199.1) "
                "or explicit path to fungi_bgc_consolidated.json"
            )
        consolidated_json, merged_dir = _resolve_consolidated_input(parser, raw_input, MERGED_DIR)
        out_p = Path(args.output_path).expanduser().resolve() if args.output_path else merged_dir / MERGED_DATASET_REPORT.name
        # A tree from before the five steps and a consolidated report that cannot be read are usage errors (exit 2), raised
        # before the reporter makes a log directory, as for the other steps (T136, T252).
        problem = pre_five_step_problem(sample_dir_of(consolidated_json))
        if problem:
            parser.error(problem)
        try:
            read_consolidated_dataset(consolidated_json)
        except EnrichmentError as exc:
            parser.error(str(exc))
        reporter = _reporter(args)
        reporter.complete_initialization("Nothing to verify: merging reports runs no tool and downloads nothing")
        label = "Merge the step reports"
        log = reporter.start_tool(None, 1, 1, label)
        enrichment = write_merged_dataset(consolidated_json, output_path=out_p)
        for message in enrichment.warnings:
            reporter.warn(message, log_file=log)
        problems = [*enrichment.failures, *([enrichment.save_error] if enrichment.save_error else [])]
        if problems:
            for message in problems:
                reporter.warn(message, log_file=log)
            reporter.progress(f"No merged dataset was written: {out_p}", log_file=log)
            reporter.close(ok=False)
            return 1
        reporter.progress(
            f"BGCs with a record of each step: {merged_counts_words(enrichment.data)} (a step that has not run holds none).",
            log_file=log,
        )
        reporter.progress(f"Merged dataset: {out_p}", log_file=log)
        reporter.complete_tool(None, 1, 1, label, details=str(out_p))
        reporter.close()

    elif args.command == "admet-ai":
        admet_smiles: list[str] = []
        if getattr(args, "smiles", None):
            admet_smiles = [args.smiles.strip()]
        elif getattr(args, "input_path", None):
            in_file = Path(args.input_path).expanduser().resolve()
            if not in_file.is_file():
                parser.error(f"Input file does not exist: {in_file}")
            try:
                admet_smiles = smiles_from_input(in_file)
            except (ValueError, json.JSONDecodeError) as exc:
                parser.error(f"Cannot read SMILES from {in_file}: {exc}")
        else:
            parser.error("Either --smiles or --input must be provided for admet-ai.")
        if not admet_smiles:
            parser.error("No SMILES to profile in the input.")

        reporter = _reporter(args)
        # Pre-flight: the upstream admet_predict command and the bundled weights must be present.
        ensure_tool_ready("admet_ai", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        admet_workdir = (
            Path(args.workdir).expanduser().resolve()
            if getattr(args, "workdir", None)
            else Path(tempfile.mkdtemp(prefix="funsuite-admet-ai-"))
        )
        log = reporter.start_tool(BIOACTIVITY_PROPERTIES, 1, 1, "ADMET-AI (admet_predict)")
        reporter.progress(
            f"Profiling {len(admet_smiles)} unique SMILES with admet_predict (work directory {admet_workdir})...",
            log_file=log,
        )
        try:
            payload = run_admet_ai_payload(
                admet_smiles,
                admet_workdir,
                log_file=log,
                num_workers=getattr(args, "num_workers", None),
                threads=args.cpus,
                timeout_min=args.timeout_min,
            )
        except AdmetAiError as exc:
            reporter.progress(f"ADMET-AI failed: {exc}", log_file=log)
            reporter.close()
            print(f"error: {exc}", file=sys.stderr)
            return 1

        out_p = getattr(args, "output", None)
        if out_p:
            out_path = Path(out_p).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as jf:
                json.dump(payload, jf, indent=2)
            for r in payload["results"]:
                pc = r["physchem"]
                print(
                    f"[{r['smiles']}] MW {pc['molecular_weight']:.2f} | logP {pc['logP']:.2f} | "
                    f"TPSA {pc['tpsa']:.1f} | HBA/HBD {int(pc['hydrogen_bond_acceptors'])}/"
                    f"{int(pc['hydrogen_bond_donors'])} | Lipinski {int(pc['Lipinski'])}/4 | "
                    f"QED {pc['QED']:.2f} | {len(r['admet'])} ADMET endpoint(s) ({r['method']})"
                )
            for smi, msg in payload["failures"].items():
                print(f"[{smi}] FAILED: {msg}")
            for smi, msg in payload["withheld"].items():
                print(f"[{smi}] WITHHELD: {msg}")
            reporter.progress(f"Saved ADMET-AI results to: {out_path}", log_file=log)
        else:
            print(json.dumps(payload, indent=2))

        n_ok, n_failed = len(payload["results"]), len(payload["failures"])
        reporter.complete_tool(
            BIOACTIVITY_PROPERTIES,
            1,
            1,
            "ADMET-AI (admet_predict)",
            details=f"{n_ok} profiled, {n_failed} failed, admet_ai {payload['version']}, {payload['output_csv']}",
        )
        reporter.close()
        if n_ok == 0:
            return 1

    elif args.command == "chamois":
        gbk_files = [Path(p).expanduser().resolve() for p in args.gbk]
        absent = [str(p) for p in gbk_files if not p.is_file()]
        if absent:
            parser.error(f"GenBank file(s) not found: {', '.join(absent)}")
        reporter = _reporter(args)
        # Pre-flight: the upstream chamois command, its packages and its bundled model and HMMs.
        ensure_tool_ready("chamois", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        chamois_workdir = (
            Path(args.workdir).expanduser().resolve()
            if getattr(args, "workdir", None)
            else Path(tempfile.mkdtemp(prefix="funsuite-chamois-"))
        )
        log = reporter.start_tool(CHEMICAL_CLASSIFICATION, 1, 1, "CHAMOIS (chamois predict)")
        reporter.progress(
            f"Predicting ChemOnt classes for {len(gbk_files)} GenBank file(s) with chamois predict "
            f"(work directory {chamois_workdir})...",
            log_file=log,
        )
        try:
            payload = run_chamois_payload(
                gbk_files,
                chamois_workdir,
                log_file=log,
                jobs=args.cpus,
                timeout_min=args.timeout_min,
            )
        except (ChamoisError, OSError, ValueError) as exc:
            reporter.progress(f"CHAMOIS failed: {exc}", log_file=log)
            reporter.close()
            print(f"error: {exc}", file=sys.stderr)
            return 1

        out_p = getattr(args, "output", None)
        if out_p:
            out_path = Path(out_p).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as jf:
                json.dump(payload, jf, indent=2)
            for r in payload["results"]:
                top = ", ".join(c["name"] for c in r["classes"][:5])
                print(
                    f"[{r['genbank_file']}:{r['record_name']}] {len(r['classes'])} ChemOnt class(es) at probability >= {r['probability_threshold']}, "
                    f"ic {r['information_content']} ({r['method']}): {top}"
                )
            for name, msg in payload["failures"].items():
                print(f"[{name}] NOT PREDICTED: {msg}")
            reporter.progress(f"Saved CHAMOIS results to: {out_path}", log_file=log)
        else:
            print(json.dumps(payload, indent=2))

        n_ok, n_failed = len(payload["results"]), len(payload["failures"])
        reporter.complete_tool(
            CHEMICAL_CLASSIFICATION,
            1,
            1,
            "CHAMOIS (chamois predict)",
            details=f"{n_ok} predicted, {n_failed} not predicted, chamois {payload['version']}, {payload['output_hdf5']}",
        )
        reporter.close()
        if n_ok == 0:
            return 1

    elif args.command == "npclassifier":
        _refuse_retired_npclassifier_options(parser, args, "--")
        smiles_list: list[str] = []
        if getattr(args, "smiles", None):
            smiles_list = [args.smiles.strip()]
        elif getattr(args, "input_path", None):
            in_file = Path(args.input_path).expanduser().resolve()
            if not in_file.is_file():
                parser.error(f"Input file does not exist: {in_file}")
            try:
                smiles_list = smiles_from_input(in_file)
            except (ValueError, json.JSONDecodeError) as exc:
                parser.error(f"Cannot read SMILES from {in_file}: {exc}")
        else:
            parser.error("Either --smiles or --input must be provided for npclassifier.")

        reporter = _reporter(args)
        ensure_tool_ready("npclassifier", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        log = reporter.start_tool(CHEMICAL_CLASSIFICATION, 1, 1, "NPClassifier (upstream, local driver)")
        reporter.progress(
            f"Classifying {len(smiles_list)} unique SMILES with upstream NP-Classifier in the "
            "funsuite-npclassifier env (one driver process, no service, no network)...",
            log_file=log,
        )
        driver = NPClassifierDriver(
            threads=args.cpus,
            time_limit=TimeLimit.start(
                "npclassifier", args.timeout_min, tool="the NP-Classifier driver (funsuite npclassifier)"
            ),
            on_line=lambda line: reporter.progress(f"[npclassifier driver] {line}", log_file=log, stdout=False),
        )
        payload = run_npclassifier(smiles_list, driver)

        out_p = getattr(args, "output", None)
        if out_p:
            out_path = Path(out_p).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as jf:
                json.dump(payload, jf, indent=2)
            for r in payload["results"]:
                print(
                    f"[{r['smiles']}] pathway: {'; '.join(r['pathway_results']) or 'none'} | "
                    f"superclass: {'; '.join(r['superclass_results']) or 'none'} | "
                    f"class: {'; '.join(r['class_results']) or 'none'} | "
                    f"glycoside: {r['isglycoside']} ({r['method']})"
                )
            for f_rec in payload["failures"]:
                print(f"[{f_rec['smiles']}] {'WITHHELD' if f_rec.get('withheld') else 'FAILED'}: {f_rec['message']}")
            reporter.progress(f"Saved NPClassifier results to: {out_path}", log_file=log)
        else:
            print(json.dumps(payload, indent=2))

        n_ok, n_failed = len(payload["results"]), len(payload["failures"])
        n_withheld = sum(1 for f_rec in payload["failures"] if f_rec.get("withheld"))
        reporter.complete_tool(
            CHEMICAL_CLASSIFICATION,
            1,
            1,
            "NPClassifier (upstream, local driver)",
            details=f"{n_ok} classified, {n_failed - n_withheld} failed, {n_withheld} withheld (wildcard atom), "
            f"{payload['driver_runs']} driver run(s)",
        )
        reporter.close()
        if smiles_list and n_ok == 0:
            return 1

    elif args.command == "paras":
        if args.top_n < 1:
            parser.error("--top-n must be a positive number of substrates")
        input_p = Path(args.input_path).expanduser().resolve()
        try:
            proteins = collect_proteins(input_p)
        except ParasError as exc:
            parser.error(str(exc))
        if args.output:
            out_p: Path | None = Path(args.output).expanduser().resolve()
        elif proteins.kind == "sample":
            out_p = _report_sample_dir(args.input_path)
            out_p = write_path(out_p.parent if out_p.name == "antismash" else out_p, CHEMICAL_STRUCTURE_DIR) / "paras_predictions.json"
        else:
            out_p = None
        reporter = _reporter(args)
        ensure_tool_ready("paras", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        log = reporter.start_tool(CHEMICAL_STRUCTURE, 1, 1, "PARAS / PARASECT A-domain specificity (upstream predictor, local driver)")
        reporter.progress(
            f"Running upstream's {args.model} model in the funsuite-paras env (one driver process, the model from "
            f"{paras_root()}, no network) on {len(proteins.proteins)} protein(s) from {input_p.name}...",
            log_file=log,
        )
        driver = ParasDriver(
            threads=args.cpus,
            time_limit=TimeLimit.start("paras", args.timeout_min, tool="the PARAS driver (funsuite paras)"),
            on_line=lambda line: reporter.progress(f"[paras driver] {line}", log_file=log, stdout=False),
        )
        payload = run_paras(
            proteins,
            driver,
            model=args.model,
            top_n=args.top_n,
            profile_alignment=args.profile_alignment,
            source=input_p,
        )
        if out_p is not None:
            out_p.parent.mkdir(parents=True, exist_ok=True)
            with open(out_p, "w", encoding="utf-8") as jf:
                json.dump(payload, jf, indent=2)
            for dom in payload["domains"]:
                print(
                    f"{dom['protein']} domain {dom['domain_nr']} ({dom['domain_start']}-{dom['domain_end']}): "
                    f"{dom['predicted_substrate']} {dom['confidence']:.3f} | "
                    + ", ".join(f"{a['substrate']} {a['confidence']:.3f}" for a in dom["alternative_substrates"][1:])
                )
            reporter.progress(f"Saved PARAS results to: {out_p}", log_file=log)
        else:
            print(json.dumps(payload, indent=2))
        reporter.complete_tool(
            CHEMICAL_STRUCTURE,
            1,
            1,
            "PARAS / PARASECT A-domain specificity (upstream predictor, local driver)",
            details=f"{len(payload['domains'])} A domain(s) in {payload['proteins_with_domains']} protein(s), "
            f"{payload['driver_runs']} driver run(s)",
        )
        reporter.close()
        if payload["note"]:
            # Upstream's own words, as a fact about this input (a sample with no NRPS has no A domain):
            # the file holds the empty list and the note, and the exit status is 0.
            print(f"PARAS: {payload['note']} in {input_p.name}", file=sys.stderr)

    elif args.command == "deeploc2":
        if args.model != DEEPLOC2_MODEL:
            parser.error(ACCURATE_REFUSAL)
        try:
            proteins = read_proteins(args.fasta)
        except DeepLoc2Error as exc:
            parser.error(str(exc))
        out_dir = Path(args.output_dir).expanduser().resolve()
        reporter = _reporter(args)
        ensure_tool_ready("deeploc2", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = "DeepLoc 2.1 subcellular localization (your licensed copy, local driver)"
        # Logged under BGC Mining, as before T251, until T275 makes it BGC Annotate's localization evidence.
        log = reporter.start_tool(BGC_MINING, 1, 1, name)
        reporter.progress(
            f"Running DeepLoc 2.1 ({DEEPLOC2_MODEL} model, ESM-1b) from {deeploc2_root()} in the funsuite-deeploc2 env "
            f"(one driver process, no network) on {len(proteins.proteins)} protein(s) from {proteins.path}...",
            log_file=log,
        )
        driver = DeepLoc2Driver(
            threads=args.threads,
            time_limit=TimeLimit.start("deeploc2", args.timeout_min, tool="the DeepLoc 2.1 driver (funsuite deeploc2)"),
            on_line=lambda line: reporter.progress(f"[deeploc2 driver] {line}", log_file=log, stdout=False),
        )
        payload = run_deeploc2(proteins, driver, out_dir)
        for record in payload["proteins"]:
            print(
                f"{record['protein']}: {', '.join(record['localizations'])} | signals: "
                f"{', '.join(record['signals']) or '-'} | membrane: {', '.join(record['membrane_types'])}"
            )
        for skipped in proteins.skipped:
            print(f"DeepLoc 2.1: skipped {skipped}", file=sys.stderr)
        reporter.progress(f"Saved DeepLoc 2.1 results to: {out_dir}", log_file=log)
        reporter.complete_tool(BGC_MINING, 1, 1, name, details=f"{len(payload['proteins'])} protein(s), 1 driver run")
        reporter.close()

    elif args.command == "refhits":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        refhits_holdout = _holdout_request(parser, args)
        refhits_taxon: dict[str, object] = {}
        if args.tax_id is not None and not args.fasta:
            parser.error("--tax-id names the genome of a --fasta search; a sample's taxon is the one its report records")
        if args.fasta and refhits_holdout.needs_genome_taxon and args.tax_id is None:
            parser.error(f"--holdout {refhits_holdout.mode} with --fasta needs --tax-id: the genome's NCBI taxon tells which references are its own")
        identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        skipped: list[str] = []
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                proteins, skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(proteins)} protein(s) of {args.fasta}"
            if args.tax_id is not None:
                refhits_taxon = {"tax_id": args.tax_id}
        else:
            consolidated_json, refhits_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(REFHITS_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else refhits_dir
            what = f"{len(proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
            refhits_taxon = dict(scope.sample_taxon)
        reporter = _reporter(args)
        ensure_tool_ready("refhits", reporter=reporter, auto_download=False)
        refhits_filter: HoldoutFilter | None = None
        refhits_relations: taxrel.RelationContext | None = None
        refhits_taxonomy: Taxonomy | None = None
        if refhits_holdout.active or any(refhits_taxon.get(key) for key in ("tax_id", "organism")):
            # The relation of each reference to the genome (T535 item 5, as the annotator gives it) and the hold-out (T441 a) are read against the genome's taxon and the pinned taxonomy:
            # verified here, never downloaded. A genome that records no taxon has no relation to give: the columns are empty and the record says so.
            ensure_tool_ready(TAXONOMY_TOOL, reporter=reporter, auto_download=False)
            refhits_taxonomy = Taxonomy.open_installed()
            refhits_relations = taxrel.RelationContext.build(refhits_taxonomy, refhits_taxon)
            if args.tax_id is not None and not refhits_relations.sample.resolved:
                refhits_taxonomy.close()
                parser.error(f"--tax-id {args.tax_id}: {refhits_relations.sample.reason}")
            if refhits_holdout.active:
                try:
                    refhits_filter = HoldoutFilter(refhits_holdout, refhits_relations, refhits_taxonomy)
                except HoldoutError as exc:
                    refhits_taxonomy.close()
                    parser.error(str(exc))
        reporter.complete_initialization()
        name = "Characterized references (DIAMOND: " + ", ".join(source.title for source in REFHITS_SOURCES) + ")"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(
            f"Searching {what} against the {'benchmark ' if args.benchmark else ''}reference databases...", log_file=log
        )
        for line in skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        record = run_refhits(
            proteins,
            out_dir,
            threads=args.cpus,
            limit=TimeLimit.start("refhits", args.timeout_min, tool="DIAMOND (funsuite refhits)"),
            benchmark=args.benchmark,
            identities=identities,
            holdout=refhits_filter,
            relations=refhits_relations,
        )
        if refhits_taxonomy is not None:
            refhits_taxonomy.close()
        if refhits_filter is not None:
            held = record["holdout"]["tally"]
            reporter.progress(
                f"Hold-out {refhits_holdout.mode}: {held['hits_removed']} of {held['hits_read']} hit(s) left out ({held['hits_removed_by_reason']}); the tables in raw/ are whole.",
                log_file=log,
            )
        print(
            f"refhits: {record['hits']} hit(s) on {record['queries_with_hit']} of {record['queries']} protein(s) "
            f"(DIAMOND {record['tool_version']}; level hints {record['level_hints']})"
        )
        reporter.progress(f"Saved the characterized-reference hits to: {out_dir}", log_file=log)
        reporter.complete_tool(BGC_ANNOTATE, 1, 1, name, details=f"{record['hits']} hit(s), {record['wall_time_s']} s")
        reporter.close()

    elif args.command == "eggnog":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        eggnog_identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        eggnog_skipped: list[str] = []
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                eggnog_proteins, eggnog_skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(eggnog_proteins)} protein(s) of {args.fasta}"
        else:
            consolidated_json, eggnog_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(EGGNOG_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            eggnog_proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            eggnog_identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else eggnog_dir
            what = f"{len(eggnog_proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
        reporter = _reporter(args)
        ensure_tool_ready("eggnog", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = f"eggNOG-mapper {eggnog_release_label()} (eggNOG 7, emapper-{EGGNOG_DATA_RELEASE})"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(
            f"Annotating {what} with eggNOG-mapper ({'sensitive' if args.sensitive else 'default'} sensitivity, Fungi-only database). "
            f"{EGGNOG_FUNGI_NOTE}.",
            log_file=log,
        )
        for line in eggnog_skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        record = run_eggnog(
            eggnog_proteins,
            out_dir,
            threads=args.cpus,
            limit=TimeLimit.start("eggnog", args.timeout_min, tool="eggNOG-mapper (funsuite eggnog)"),
            identities=eggnog_identities,
            sensitive=args.sensitive,
        )
        print(
            f"eggnog: {record['queries_annotated']} of {record['queries']} protein(s) annotated, "
            f"{record['queries_with_seed_ortholog']} with a seed ortholog (eggNOG-mapper {record['tool_version_label']}, eggNOG "
            f"{record['database_release']}; values {record['values_by_feature_type']})"
        )
        reporter.progress(f"Saved the eggNOG-mapper annotations to: {out_dir}", log_file=log)
        reporter.complete_tool(BGC_ANNOTATE, 1, 1, name, details=f"{record['queries_annotated']} protein(s) annotated, {record['wall_time_s']} s")
        reporter.close()

    elif args.command == "kofamscan":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        kofamscan_identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        kofamscan_skipped: list[str] = []
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                kofamscan_proteins, kofamscan_skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(kofamscan_proteins)} protein(s) of {args.fasta}"
        else:
            consolidated_json, kofamscan_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(KOFAMSCAN_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            kofamscan_proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            kofamscan_identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else kofamscan_dir
            what = f"{len(kofamscan_proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
        reporter = _reporter(args)
        ensure_tool_ready("kofamscan", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = f"KofamScan {KOFAMSCAN_VERSION} (KOfam {KOFAM_DATABASE_RELEASE})"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(f"Annotating {what} with KofamScan...", log_file=log)
        for line in kofamscan_skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        record = run_kofamscan(
            kofamscan_proteins,
            out_dir,
            threads=args.cpus,
            limit=TimeLimit.start("kofamscan", args.timeout_min, tool="KofamScan (funsuite kofamscan)"),
            identities=kofamscan_identities,
        )
        print(
            f"kofamscan: {record['queries_with_assigned_ko']} of {record['queries']} protein(s) with a KO at its own threshold, "
            f"{record['queries_with_hit']} with any KOfam hit (KofamScan {record['tool_version']}, KOfam {record['database_release']}; "
            f"values {record['values_by_feature_type']})"
        )
        reporter.progress(f"Saved the KofamScan annotations to: {out_dir}", log_file=log)
        reporter.complete_tool(
            BGC_ANNOTATE, 1, 1, name, details=f"{record['queries_with_assigned_ko']} protein(s) with a KO, {record['wall_time_s']} s"
        )
        reporter.close()

    elif args.command == "cazy":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        cazy_identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        cazy_skipped: list[str] = []
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                cazy_proteins, cazy_skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(cazy_proteins)} protein(s) of {args.fasta}"
        else:
            consolidated_json, cazy_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(CAZY_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            cazy_proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            cazy_identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else cazy_dir
            what = f"{len(cazy_proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
        reporter = _reporter(args)
        ensure_tool_ready("dbcan", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = f"run_dbcan {DBCAN_VERSION} (dbCAN databases {DBCAN_DATABASE_RELEASE})"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(f"Annotating {what} with run_dbcan...", log_file=log)
        for line in cazy_skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        record = run_cazy(
            cazy_proteins,
            out_dir,
            threads=args.cpus,
            limit=TimeLimit.start("cazy", args.timeout_min, tool="run_dbcan (funsuite cazy)"),
            identities=cazy_identities,
        )
        print(
            f"cazy: {record['queries_with_family']} of {record['queries']} protein(s) with a CAZy family named by at least "
            f"{record['min_methods_agree']} methods, {record['queries_with_candidate']} with a candidate family (one profile "
            f"method names it: dbCAN's vote in the CAZy consensus), {record['queries_with_hit']} with any run_dbcan hit (run_dbcan "
            f"{record['tool_version']}, databases {record['database_release']}; values {record['values_by_feature_type']})"
        )
        reporter.progress(f"Saved the run_dbcan annotations to: {out_dir}", log_file=log)
        reporter.complete_tool(BGC_ANNOTATE, 1, 1, name, details=f"{record['queries_with_family']} protein(s) with a family, {record['wall_time_s']} s")
        reporter.close()

    elif args.command == "cupp":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        cupp_identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        cupp_skipped: list[str] = []
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                cupp_proteins, cupp_skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(cupp_proteins)} protein(s) of {args.fasta}"
        else:
            consolidated_json, cupp_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(CUPP_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            cupp_proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            cupp_identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else cupp_dir
            what = f"{len(cupp_proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
        reporter = _reporter(args)
        ensure_tool_ready("cupp", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = f"CUPP {CUPP_VERSION} (library {CUPP_LIBRARY_VERSION})"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(f"Annotating {what} with CUPP...", log_file=log)
        for line in cupp_skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        record = run_cupp_groups(
            cupp_proteins,
            out_dir,
            threads=args.cpus,
            limit=TimeLimit.start("cupp", args.timeout_min, tool="CUPP (funsuite cupp)"),
            identities=cupp_identities,
        )
        print(
            f"cupp: {record['queries_with_row']} of {record['queries']} protein(s) with a significant CUPP group "
            f"({record['rows']} annotation(s); {record['not_significant']} marked not significant, listed apart) "
            f"(CUPP {record['tool_version']}, library {record['library_version']})"
        )
        reporter.progress(f"Saved the CUPP annotations to: {out_dir}", log_file=log)
        reporter.complete_tool(BGC_ANNOTATE, 1, 1, name, details=f"{record['queries_with_row']} protein(s) with a group, {record['wall_time_s']} s")
        reporter.close()

    elif args.command == "hitec":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        hitec_identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        hitec_skipped: list[str] = []
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                hitec_proteins, hitec_skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(hitec_proteins)} protein(s) of {args.fasta}"
        else:
            consolidated_json, hitec_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(HITEC_SAMPLE_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            hitec_proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            hitec_identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else hitec_dir
            what = f"{len(hitec_proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
        reporter = _reporter(args)
        ensure_tool_ready("hitec", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = f"HIT-EC {HITEC_VERSION}"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(f"Scoring {what} with HIT-EC...", log_file=log)
        for line in hitec_skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        record = run_hitec(
            hitec_proteins,
            out_dir,
            threads=args.cpus,
            limit=TimeLimit.start("hitec", args.timeout_min, tool="HIT-EC (funsuite hitec)"),
            identities=hitec_identities,
        )
        print(
            f"hitec: {record['queries_with_complete_ec']} of {record['queries']} protein(s) with a complete EC and "
            f"{record['queries_with_partial_ec_only']} with a partial EC only (HIT-EC {record['tool_version']}; "
            f"{record['windowed_queries']} windowed, {record['windows']} window(s) scored in {record['wall_time_s']} s)"
        )
        reporter.progress(f"Saved the HIT-EC predictions to: {out_dir}", log_file=log)
        reporter.complete_tool(
            BGC_ANNOTATE, 1, 1, name, details=f"{record['queries_with_complete_ec']} protein(s) with a complete EC, {record['wall_time_s']} s"
        )
        reporter.close()

    elif args.command == "contp":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        contp_identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        contp_skipped: list[str] = []
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                contp_proteins, contp_skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(contp_proteins)} protein(s) of {args.fasta}"
        else:
            consolidated_json, contp_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(CONTP_SAMPLE_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            contp_proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            contp_identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else contp_dir
            what = f"{len(contp_proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
        reporter = _reporter(args)
        ensure_tool_ready("contp", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = f"ConTP {CONTP_VERSION}"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(f"Scoring {what} with ConTP...", log_file=log)
        reporter.progress(CONTP_LICENCE_NOTICE, log_file=log)
        for line in contp_skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        record = run_contp(
            contp_proteins,
            out_dir,
            threads=args.cpus,
            limit=TimeLimit.start("contp", args.timeout_min, tool="ConTP (funsuite contp)"),
            identities=contp_identities,
            device=args.device,
        )
        print(
            f"contp: {record['queries_within_cutoff']} of {record['queries']} protein(s) within {record['max_distance']:g} of a TC prototype, "
            f"{record['queries_not_assessed']} not assessed (ConTP {record['tool_version']}; device {record['driver'].get('device')}, {record['wall_time_s']} s)"
        )
        reporter.progress(f"Saved the ConTP predictions to: {out_dir}", log_file=log)
        reporter.complete_tool(
            BGC_ANNOTATE, 1, 1, name, details=f"{record['queries_within_cutoff']} protein(s) within the cut-off, {record['wall_time_s']} s"
        )
        reporter.close()

    elif args.command == "merops":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        merops_identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        merops_skipped: list[str] = []
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                merops_proteins, merops_skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(merops_proteins)} protein(s) of {args.fasta}"
        else:
            consolidated_json, merops_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(MEROPS_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            merops_proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            merops_identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else merops_dir
            what = f"{len(merops_proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
        reporter = _reporter(args)
        ensure_tool_ready("merops", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = f"MEROPS {MEROPS_RELEASE} (DIAMOND)"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(f"Searching {what} against the MEROPS peptidase and inhibitor units...", log_file=log)
        for line in merops_skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        record = run_merops(
            merops_proteins,
            out_dir,
            threads=args.cpus,
            limit=TimeLimit.start("merops", args.timeout_min, tool="DIAMOND (funsuite merops)"),
            identities=merops_identities,
        )
        print(
            f"merops: {record['queries_with_family']} of {record['queries']} protein(s) with a MEROPS family (DIAMOND "
            f"{record['tool_version']}, MEROPS {record['release']}; families {record['families']})"
        )
        reporter.progress(f"Saved the MEROPS families to: {out_dir}", log_file=log)
        reporter.complete_tool(BGC_ANNOTATE, 1, 1, name, details=f"{record['queries_with_family']} protein(s) with a family, {record['wall_time_s']} s")
        reporter.close()

    elif args.command == "tcdb":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        tcdb_identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        tcdb_skipped: list[str] = []
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                tcdb_proteins, tcdb_skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(tcdb_proteins)} protein(s) of {args.fasta}"
        else:
            consolidated_json, tcdb_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(TCDB_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            tcdb_proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            tcdb_identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else tcdb_dir
            what = f"{len(tcdb_proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
        reporter = _reporter(args)
        ensure_tool_ready("tcdb", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = f"TCDB as of {TCDB_SNAPSHOT_DATE} (DIAMOND)"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(f"Searching {what} against the {'benchmark copy of the ' if args.benchmark else ''}TCDB proteins...", log_file=log)
        for line in tcdb_skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        record = run_tcdb(
            tcdb_proteins,
            out_dir,
            threads=args.cpus,
            limit=TimeLimit.start("tcdb", args.timeout_min, tool="DIAMOND (funsuite tcdb)"),
            identities=tcdb_identities,
            benchmark=args.benchmark,
        )
        print(
            f"tcdb: {record['queries_with_family']} of {record['queries']} protein(s) with a TC family, "
            f"{record['queries_with_subfamily']} with a subfamily, {record['queries_with_substrate']} with substrates (DIAMOND "
            f"{record['tool_version']}, {record['database']} as of {record['snapshot_date']}; families {record['families']})"
        )
        reporter.progress(f"Saved the TCDB transporter classes to: {out_dir}", log_file=log)
        reporter.complete_tool(BGC_ANNOTATE, 1, 1, name, details=f"{record['queries_with_family']} protein(s) with a family, {record['wall_time_s']} s")
        reporter.close()

    elif args.command == "phibase":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        phibase_identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        phibase_skipped: list[str] = []
        phibase_taxon: dict[str, str | None] | None = None
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                phibase_proteins, phibase_skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(phibase_proteins)} protein(s) of {args.fasta}"
            if args.organism or args.tax_id:
                phibase_taxon = {"tax_id": args.tax_id, "organism": args.organism, "strain": None}
        else:
            if args.organism or args.tax_id:
                parser.error("--organism and --tax-id name the genome of a --fasta search; a sample's taxon is the one its report records")
            consolidated_json, phibase_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(PHIBASE_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            phibase_proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            phibase_identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            phibase_taxon = dict(scope.sample_taxon)
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else phibase_dir
            what = f"{len(phibase_proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
        reporter = _reporter(args)
        ensure_tool_ready("phibase", reporter=reporter, auto_download=False)
        if phibase_taxon is not None:
            ensure_tool_ready("taxdump", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = f"PHI-base {PHIBASE_RELEASE} (DIAMOND)"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(f"Searching {what} against PHI-base (host context {args.host_context})...", log_file=log)
        for line in phibase_skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        record = run_phibase(
            phibase_proteins,
            out_dir,
            threads=args.cpus,
            limit=TimeLimit.start("phibase", args.timeout_min, tool="DIAMOND (funsuite phibase)"),
            host_context=args.host_context,
            identities=phibase_identities,
            sample_taxon=phibase_taxon,
        )
        print(
            f"phibase: {record['rows']} claim(s) on {record['queries_with_hit']} of {record['queries']} protein(s) (DIAMOND {record['tool_version']}, "
            f"partitions {', '.join(record['partitions_searched'])} of PHI-base {PHIBASE_RELEASE}; level hints {record['level_hints']})"
        )
        reporter.progress(f"Saved the PHI-base hits to: {out_dir}", log_file=log)
        reporter.complete_tool(BGC_ANNOTATE, 1, 1, name, details=f"{record['rows']} claim(s), {record['wall_time_s']} s")
        reporter.close()

    elif args.command == "effectorp":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        effectorp_identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        effectorp_skipped: list[str] = []
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                effectorp_proteins, effectorp_skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(effectorp_proteins)} protein(s) of {args.fasta}"
        else:
            consolidated_json, effectorp_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(EFFECTORP_SAMPLE_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            effectorp_proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            effectorp_identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else effectorp_dir
            what = f"{len(effectorp_proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
        reporter = _reporter(args)
        ensure_tool_ready("effectorp", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = f"EffectorP {EFFECTORP_VERSION} (WEKA)"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(
            f"Running EffectorP on {what} (trained on plant-pathogen effectors and meant for secreted proteins; the host gate of the annotator is not applied here)...",
            log_file=log,
        )
        for line in effectorp_skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        record = run_effectorp_command(
            effectorp_proteins,
            out_dir,
            TimeLimit.start("effectorp", args.timeout_min, tool="EffectorP (funsuite effectorp)"),
            identities=effectorp_identities,
        )
        print(
            f"effectorp: {record['queries_called_effector']} of {record['queries']} protein(s) called an effector ({record['by_prediction']}; EffectorP "
            f"{record['tool_version']}, {record['mode']} mode; level hint {record['level_hint']})"
        )
        reporter.progress(f"Saved the EffectorP calls to: {out_dir}", log_file=log)
        reporter.complete_tool(BGC_ANNOTATE, 1, 1, name, details=f"{record['queries_called_effector']} effector call(s), {record['wall_time_s']} s")
        reporter.close()

    elif args.command == "localizer":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        localizer_identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        localizer_skipped: list[str] = []
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                localizer_proteins, localizer_skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(localizer_proteins)} protein(s) of {args.fasta}"
        else:
            consolidated_json, localizer_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(LOCALIZER_SAMPLE_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            localizer_proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            localizer_identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else localizer_dir
            what = f"{len(localizer_proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
        reporter = _reporter(args)
        ensure_tool_ready("localizer", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = f"LOCALIZER {LOCALIZER_VERSION} (WEKA {LOCALIZER_WEKA_VERSION})"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(
            f"Running LOCALIZER on {what}, as given (mature, -M; no signal peptide is cut here) and one protein at a time, about a second each (it predicts where a protein "
            "would go inside a plant cell; the host gate of the annotator is not applied here)...",
            log_file=log,
        )
        for line in localizer_skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        record = run_localizer_command(
            localizer_proteins,
            out_dir,
            TimeLimit.start("localizer", args.timeout_min, tool="LOCALIZER (funsuite localizer)"),
            identities=localizer_identities,
        )
        print(
            f"localizer: {record['queries_with_a_compartment']} of {record['queries']} protein(s) called a plant-cell compartment ({record['by_compartment']}; LOCALIZER "
            f"{record['tool_version']}, plant cell, not the fungal cell; level hint {record['level_hint']})"
        )
        reporter.progress(f"Saved the LOCALIZER calls to: {out_dir}", log_file=log)
        reporter.complete_tool(
            BGC_ANNOTATE, 1, 1, name, details=f"{record['queries_with_a_compartment']} compartment call(s), {record['wall_time_s']} s"
        )
        reporter.close()

    elif args.command == "funvfpred":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        funvfpred_identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        funvfpred_skipped: list[str] = []
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                funvfpred_proteins, funvfpred_skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(funvfpred_proteins)} protein(s) of {args.fasta}"
        else:
            consolidated_json, funvfpred_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(FUNVFPRED_SAMPLE_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            funvfpred_proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            funvfpred_identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else funvfpred_dir
            what = f"{len(funvfpred_proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
        if args.training_overlap:
            from .phibase_db import diamond_problem

            overlap_problem = diamond_problem()
            if overlap_problem:
                parser.error(f"--training-overlap needs DIAMOND, which is not available: {overlap_problem}")
        reporter = _reporter(args)
        ensure_tool_ready("funvfpred", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = f"FunVFPred {FUNVFPRED_VERSION}"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(
            f"Running FunVFPred on {what} (trained on Candida virulence factors; the host gate of the annotator is not applied here; about 7 ms a residue on one CPU)...",
            log_file=log,
        )
        for line in funvfpred_skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        record = run_funvfpred_command(
            funvfpred_proteins,
            out_dir,
            threads=args.cpus,
            limit=TimeLimit.start("funvfpred", args.timeout_min, tool="FunVFPred (funsuite funvfpred)"),
            identities=funvfpred_identities,
            model=args.model,
            overlap_scope=args.training_overlap,
        )
        print(
            f"funvfpred: {record['queries_called_virulent']} of {record['queries']} protein(s) called virulent ({record['by_prediction']}; FunVFPred "
            f"{record['tool_version']}, the {record['model']['kind']} forest {record['model']['sha256'][:12]}; level hint {record['level_hint']}, not locally calibrated)"
        )
        reporter.progress(f"Saved the FunVFPred calls to: {out_dir}", log_file=log)
        reporter.complete_tool(BGC_ANNOTATE, 1, 1, name, details=f"{record['queries_called_virulent']} virulent call(s), {record['wall_time_s']} s")
        reporter.close()

    elif args.command == "bootstrap-funvfpred":
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap FunVFPred Assets")
        reporter.progress(
            "Downloading FunVFPred's code, the authors' forest, the UniRep files and the training material at their pinned commits and checksums, and retraining the forest...",
            log_file=log,
        )
        bootstrap_funvfpred(reporter=reporter)
        reporter.progress("FunVFPred verified and ready (the retrained forest is installed).", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap FunVFPred Assets")
        reporter.close()

    elif args.command == "baktfold":
        if bool(args.sample_dir_or_json) == bool(args.fasta):
            parser.error("give a sample directory (or its fungi_bgc_consolidated.json) or --fasta, one of the two")
        baktfold_identities: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] | None = None
        baktfold_skipped: list[str] = []
        if args.fasta:
            if not args.output_dir:
                parser.error("--fasta needs --output (the directory the results are written to)")
            try:
                baktfold_proteins, baktfold_skipped = read_query_fasta(Path(args.fasta).expanduser().resolve())
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            out_dir = Path(args.output_dir).expanduser().resolve()
            what = f"{len(baktfold_proteins)} protein(s) of {args.fasta}"
        else:
            consolidated_json, baktfold_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json, Path(BAKTFOLD_SAMPLE_DIR))
            try:
                scope = load_scope(consolidated_json)
            except ReportInputError as exc:
                parser.error(str(exc))
            baktfold_proteins = [(key, protein.translation) for key, protein in scope.proteins.items()]
            baktfold_identities = {
                key: (
                    protein.locus_tags,
                    tuple(sorted({bgc for tag in protein.locus_tags for bgc in scope.genes[tag].bgc_ids})),
                )
                for key, protein in scope.proteins.items()
            }
            out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else baktfold_dir
            what = f"{len(baktfold_proteins)} distinct protein(s) of the {len(scope.bgcs)} consolidated BGC(s) of {scope.sample_id}"
        reporter = _reporter(args)
        ensure_tool_ready("baktfold", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        name = f"Baktfold {BAKTFOLD_VERSION}"
        log = reporter.start_tool(BGC_ANNOTATE, 1, 1, name)
        reporter.progress(
            f"Searching the structures of {what} (ProstT5 on the CPU, about 7 ms a residue on 8 threads, then Foldseek against the four Baktfold databases; no label is transferred)...",
            log_file=log,
        )
        for line in baktfold_skipped:
            reporter.progress(f"Skipped {line}", log_file=log)
        try:
            record = run_baktfold_command(
                baktfold_proteins,
                out_dir,
                TimeLimit.start("baktfold", args.timeout_min, tool="Baktfold (funsuite baktfold)"),
                threads=args.cpus,
                identities=baktfold_identities,
            )
        except BaktfoldError as exc:
            parser.error(str(exc))
        tables = record["hit_tables"]
        print(
            f"baktfold: {record['queries_with_a_hit']} of {record['queries']} protein(s) have a hit ("
            + ", ".join(f"{database} {tables[database]['rows']} hit(s) for {tables[database]['queries_with_hit']}" for database in record["databases"])
            + f"; Baktfold {record['tool_version']}, database {record['database']['release']}, ProstT5 on the {record['prostt5']['device']}; no label transferred)"
        )
        reporter.progress(f"Saved the Baktfold hits to: {out_dir}", log_file=log)
        reporter.complete_tool(BGC_ANNOTATE, 1, 1, name, details=f"{record['queries_with_a_hit']} protein(s) with a hit, {record['wall_time_s']['total']} s")
        reporter.close()

    elif args.command == "bootstrap-baktfold":
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap Baktfold Assets")
        reporter.progress(
            "Installing the Baktfold database (streamed from its Zenodo tarball) and ProstT5's weights at their pinned checksums, or registering an existing copy...",
            log_file=log,
        )
        try:
            bootstrap_baktfold(reporter=reporter, from_dir=args.baktfold_from_dir)
        except BaktfoldError as exc:
            parser.error(str(exc))
        reporter.progress("Baktfold verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap Baktfold Assets")
        reporter.close()

    elif args.command == "bootstrap-effectorp":
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap EffectorP Assets")
        reporter.progress("Downloading EffectorP 3.0 at its pinned commit and installing it with WEKA 3.8.4...", log_file=log)
        bootstrap_effectorp(reporter=reporter)
        reporter.progress("EffectorP and WEKA verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap EffectorP Assets")
        reporter.close()

    elif args.command == "bootstrap-localizer":
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap LOCALIZER Assets")
        reporter.progress(f"Downloading LOCALIZER {LOCALIZER_VERSION} at its pinned commit and installing it with WEKA {LOCALIZER_WEKA_VERSION}...", log_file=log)
        bootstrap_localizer(reporter=reporter)
        reporter.progress("LOCALIZER and WEKA verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap LOCALIZER Assets")
        reporter.close()

    elif args.command == "bootstrap-paras":
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap PARAS / PARASECT Assets")
        reporter.progress("Downloading the four PARAS / PARASECT models of Zenodo record 18682178...", log_file=log)
        bootstrap_paras(reporter=reporter)
        reporter.progress("PARAS / PARASECT models verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap PARAS / PARASECT Assets")
        reporter.close()

    elif args.command == "bootstrap-contp":
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap ConTP Assets")
        reporter.progress("Downloading the ConTP v1.0.0 files and ESM-2 650M (non-commercial licence: the notice follows)...", log_file=log)
        bootstrap_contp(reporter=reporter)
        reporter.progress("ConTP files and ESM-2 650M verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap ConTP Assets")
        reporter.close()

    elif args.command == "bootstrap-tiberius":
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap Tiberius Assets")
        reporter.progress("Downloading the Tiberius `fungi` weights and two files of the v2.0.9 tag (the weight file's licence is not stated: the notice follows)...", log_file=log)
        bootstrap_tiberius(reporter=reporter)
        reporter.progress("Tiberius weights and tag files verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap Tiberius Assets")
        reporter.close()

    elif args.command == "bootstrap-vipsania":
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap Vipsania Assets")
        reporter.progress("Downloading the Vipsania `fh1kg88z` weights and configuration (the weights' licence is not stated: the notice follows)...", log_file=log)
        bootstrap_vipsania(reporter=reporter)
        reporter.progress("Vipsania weights and configuration verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap Vipsania Assets")
        reporter.close()

    elif args.command == "bootstrap-helixer":
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap Helixer Assets")
        reporter.progress("Downloading the Helixer fungi_v0.3_a_0100 model (CC-BY-4.0)...", log_file=log)
        bootstrap_helixer(reporter=reporter)
        reporter.progress("Helixer model verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap Helixer Assets")
        reporter.close()

    elif args.command == "bootstrap-annevo":
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap ANNEVO Assets")
        reporter.progress("Fetching ANNEVO's code and Fungi model (the licence notice follows first)...", log_file=log)
        bootstrap_annevo(reporter=reporter)
        reporter.progress("ANNEVO files verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap ANNEVO Assets")
        reporter.close()

    elif args.command == "bootstrap-orthodb-pezizomycotina":
        if args.from_file and args.keep_source:
            parser.error("--from-file downloads nothing, so --keep-source has nothing to keep: use one of them")
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap OrthoDB Pezizomycotina Partition")
        reporter.progress(
            "Registering the OrthoDB Pezizomycotina partition..." if args.from_file else "Streaming the OrthoDB v13.0 archive and selecting the Pezizomycotina organisms (39.2 GB; about an hour)...",
            log_file=log,
        )
        bootstrap_orthodb_pezizomycotina(reporter=reporter, from_file=args.from_file, keep_source=args.keep_source)
        reporter.progress("OrthoDB Pezizomycotina partition verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap OrthoDB Pezizomycotina Partition")
        reporter.close()

    elif args.command == "bootstrap-hitec":
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap HIT-EC Assets")
        reporter.progress("Downloading the HIT-EC v2.0.0 checkpoint and keeping four files of the tag's code archive...", log_file=log)
        bootstrap_hitec(reporter=reporter)
        reporter.progress("HIT-EC checkpoint and code verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap HIT-EC Assets")
        reporter.close()

    elif args.command == "bootstrap-npclassifier":
        reporter = _reporter(args)
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap NP-Classifier Assets")
        reporter.progress("Cloning NP-Classifier at its pinned commit and downloading its three Zenodo models...", log_file=log)
        bootstrap_npclassifier(reporter=reporter)
        reporter.progress("NP-Classifier assets verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap NP-Classifier Assets")
        reporter.close()

    elif args.command == "deeppk":
        dp_smiles: list[str] = []
        if getattr(args, "smiles", None):
            dp_smiles = [args.smiles.strip()]
        elif getattr(args, "input_path", None):
            in_file = Path(args.input_path).expanduser().resolve()
            if not in_file.is_file():
                parser.error(f"Input file does not exist: {in_file}")
            try:
                dp_smiles = smiles_from_input(in_file)
            except (ValueError, json.JSONDecodeError) as exc:
                parser.error(f"Cannot read SMILES from {in_file}: {exc}")
        else:
            parser.error("Either --smiles or --input must be provided for deeppk.")
        try:
            dp_config = _deeppk_config_from_args(args)
        except ValueError as exc:
            parser.error(str(exc))
        _ensure_deeppk_ready(dp_config)

        reporter = _reporter(args)
        reporter.complete_initialization()
        log = reporter.start_tool(BIOACTIVITY_PROPERTIES, 1, 1, "Deep-PK (REST service)")
        reporter.progress(
            f"Sending {len(dp_smiles)} unique SMILES to Deep-PK at {dp_config.endpoint} "
            f"(pred_type {dp_config.pred_type}, poll every {dp_config.poll_interval_s:.0f} s, "
            f"cache {dp_config.cache_dir})...",
            log_file=log,
        )
        try:
            dp_payload = run_deeppk(dp_smiles, DeepPKClient(dp_config))
        except DeepPKError as exc:
            reporter.progress(f"Deep-PK aborted: {exc}", log_file=log)
            reporter.close()
            print(f"error: {exc}", file=sys.stderr)
            return 1

        out_p = getattr(args, "output", None)
        if out_p:
            out_path = Path(out_p).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as jf:
                json.dump(dp_payload, jf, indent=2)
            for r in dp_payload["results"]:
                cached = ", cached" if r["from_cache"] else ""
                print(f"[{r['smiles']}] {len(r['endpoints'])} endpoint(s), job {r['job_id']} ({r['method']}{cached})")
            for f_rec in dp_payload["failures"]:
                print(f"[{f_rec['smiles']}] {'WITHHELD' if f_rec.get('withheld') else 'FAILED'}: {f_rec['message']}")
            reporter.progress(f"Saved Deep-PK results to: {out_path}", log_file=log)
        else:
            print(json.dumps(dp_payload, indent=2))

        n_ok, n_failed = len(dp_payload["results"]), len(dp_payload["failures"])
        n_withheld = sum(1 for f_rec in dp_payload["failures"] if f_rec.get("withheld"))
        reporter.complete_tool(
            BIOACTIVITY_PROPERTIES,
            1,
            1,
            "Deep-PK (REST service)",
            details=f"{n_ok} profiled, {n_failed - n_withheld} failed, {n_withheld} withheld (wildcard atom), "
            f"{len(dp_payload['jobs'])} job(s), "
            f"{dp_payload['cache_hits']} cache hit(s)",
        )
        reporter.close()
        if dp_smiles and n_ok == 0:
            return 1

    elif args.command == "classyfire":
        cf_smiles: list[str] = []
        if getattr(args, "smiles", None):
            cf_smiles = [args.smiles.strip()]
        elif getattr(args, "input_path", None):
            in_file = Path(args.input_path).expanduser().resolve()
            if not in_file.is_file():
                parser.error(f"Input file does not exist: {in_file}")
            try:
                cf_smiles = smiles_from_input(in_file)
            except (ValueError, json.JSONDecodeError) as exc:
                parser.error(f"Cannot read SMILES from {in_file}: {exc}")
        else:
            parser.error("Either --smiles or --input must be provided for classyfire.")
        try:
            cf_config = _classyfire_config_from_args(args)
        except ValueError as exc:
            parser.error(str(exc))
        _ensure_classyfire_ready(cf_config)

        reporter = _reporter(args)
        reporter.complete_initialization()
        log = reporter.start_tool(CHEMICAL_CLASSIFICATION, 1, 1, "ClassyFire (REST service)")
        reporter.progress(
            f"Looking up {len(cf_smiles)} unique SMILES on {', '.join(cf_config.hosts())} "
            f"(query submission {'on' if cf_config.submit_queries else 'off'}, cache {cf_config.cache_dir})...",
            log_file=log,
        )
        cf_client = ClassyFireClient(cf_config)
        cf_payload = run_classyfire(cf_smiles, cf_client)

        out_p = getattr(args, "output", None)
        if out_p:
            out_path = Path(out_p).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as jf:
                json.dump(cf_payload, jf, indent=2)
            for r in cf_payload["results"]:
                cached = ", cached" if r["from_cache"] else ""
                levels = " > ".join(
                    f"{r[level]['name']} [{r[level]['chemont_id']}]"
                    for level in ("kingdom", "superclass", "class", "subclass")
                    if r[level]
                )
                parent = r["direct_parent"]
                parent_txt = f"{parent['name']} [{parent['chemont_id']}]" if parent else "none"
                print(
                    f"[{r['smiles']}] {r['inchikey']}: {levels or 'no level'} | direct parent: "
                    f"{parent_txt} ({r['method']}, via {r['via']}{cached})"
                )
            for f_rec in cf_payload["failures"]:
                print(f"[{f_rec['smiles']}] {'WITHHELD' if f_rec.get('withheld') else 'FAILED'}: {f_rec['message']}")
            reporter.progress(f"Saved ClassyFire results to: {out_path}", log_file=log)
        else:
            print(json.dumps(cf_payload, indent=2))

        n_ok, n_failed = len(cf_payload["results"]), len(cf_payload["failures"])
        n_withheld = sum(1 for f_rec in cf_payload["failures"] if f_rec.get("withheld"))
        reporter.complete_tool(
            CHEMICAL_CLASSIFICATION,
            1,
            1,
            "ClassyFire (REST service)",
            details=f"{n_ok} classified, {n_failed - n_withheld} failed, {n_withheld} withheld (wildcard atom), "
            f"{cf_payload['requests_sent']} request(s), "
            f"{cf_payload['queries_submitted']} quer(y/ies) submitted, {cf_payload['cache_hits']} cache hit(s)",
        )
        reporter.close()
        if cf_smiles and n_ok == 0:
            return 1

    elif args.command == "bgc-mac":
        gbk_p = Path(args.gbk).expanduser().resolve()
        if not gbk_p.exists():
            parser.error(f"Input GenBank path does not exist: {gbk_p}")

        ensure_tool_ready("bgc_mac_map")

        reporter = _reporter(args)
        reporter.complete_initialization()
        log = reporter.start_tool(CHEMICAL_CLASSIFICATION, 1, 1, "BGC-MAC Biosynthetic Classification")
        reporter.progress(BGC_MAC_CORRECTNESS_NOTE, log_file=log)

        cache_dir = getattr(args, "cache_dir", None)
        upstream_cli = getattr(args, "upstream_cli", False)

        if gbk_p.is_file():
            files = [gbk_p]
        else:
            files = sorted(list(gbk_p.glob("*.gbk")) + list(gbk_p.glob("*.gb")))

        mode = "upstream predict_new.py" if upstream_cli else "BGC-MAC"
        reporter.progress(f"Evaluating {len(files)} GenBank file(s) with {mode}...", log_file=log)
        results = []
        limit = TimeLimit.start("bgc_mac_map", args.timeout_min, tool=mode)
        if upstream_cli:
            from .bgc_mac_map import run_upstream_predict

            for f in files:
                run = run_upstream_predict(f, time_limit=limit, threads=args.cpus)
                reporter.progress(f"Upstream CSV: {run['csv']}", log_file=log)
                results.extend(run["rows"])
        else:
            # One driver process in funsuite-bgc-mac-map for every file (T85).
            answer = run_bgc_mac_map_batch(
                mac_jobs={str(i): f for i, f in enumerate(files)},
                cache_dir=cache_dir,
                time_limit=limit,
                threads=args.cpus,
            )
            failures = []
            for i, f in enumerate(files):
                entry = answer["mac"][str(i)]
                if "error" in entry:
                    failures.append(f"{f.name}: {entry['error']}")
                else:
                    results.append(entry["result"])
            if failures:
                raise RuntimeError("upstream BGC-MAC failed on " + "; ".join(failures))
        for res in results:
            if res.get("top_class") is None:
                print(f"[{res['bgc_id']}] Top Class: none ({'; '.join(res.get('warnings', []))})")
            else:
                print(f"[{res['bgc_id']}] Top Class: {res['top_class']} ({res['confidence']:.4f})")

        out_p = getattr(args, "output", None)
        if out_p:
            out_path = Path(out_p).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            if out_path.suffix == ".tsv":
                import csv
                with open(out_path, "w", newline="", encoding="utf-8") as tf:
                    writer = csv.writer(tf, delimiter="\t")
                    writer.writerow(["bgc_id", "top_class", "confidence", "probabilities", "gbk_file", "method"])
                    for r in results:
                        writer.writerow([
                            r["bgc_id"],
                            r["top_class"] if r["top_class"] is not None else "N/A",
                            f"{r['confidence']:.4f}" if r["confidence"] is not None else "N/A",
                            json.dumps(r["probabilities"]) if r["probabilities"] is not None else "N/A",
                            r["gbk_file"],
                            r["method"] if r["top_class"] is not None else "not_computed",
                        ])
            else:
                with open(out_path, "w", encoding="utf-8") as jf:
                    json.dump(results, jf, indent=2)
            reporter.progress(f"Saved BGC-MAC predictions to: {out_path}", log_file=log)

        reporter.complete_tool(CHEMICAL_CLASSIFICATION, 1, 1, "BGC-MAC Biosynthetic Classification", details=f"{len(results)} clusters evaluated")
        reporter.close()

    elif args.command == "bgc-map":
        gbk_p = Path(args.gbk).expanduser().resolve()
        if not gbk_p.is_file():
            parser.error(f"Input GenBank file does not exist: {gbk_p}")

        smiles_list = []
        if getattr(args, "smiles", None):
            smiles_list.append(args.smiles.strip())
        elif getattr(args, "smiles_file", None):
            s_file = Path(args.smiles_file).expanduser().resolve()
            if not s_file.is_file():
                parser.error(f"SMILES file does not exist: {s_file}")
            with open(s_file, "r", encoding="utf-8") as sf:
                for line in sf:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        smiles_list.append(line.split()[0])
        else:
            parser.error("Either --smiles or --smiles-file must be provided for bgc-map.")

        if getattr(args, "upstream_cli", False):
            from .structure_completeness import split_wildcard

            # predict_new.py would canonicalise a wildcard fragment and score it (T113).
            _, fragments = split_wildcard(smiles_list)
            if fragments:
                parser.error(
                    "--upstream-cli runs upstream's predict_new.py unchanged and cannot withhold a "
                    "fragment; BGC-MAP is not run on a SMILES with a wildcard atom. "
                    + "; ".join(f"{smi}: {why}" for smi, why in fragments.items())
                    + " Drop --upstream-cli to have the driver report it as withheld."
                )

        ensure_tool_ready("bgc_mac_map")

        reporter = _reporter(args)
        reporter.complete_initialization()
        log = reporter.start_tool(CHEMICAL_STRUCTURE, 1, 1, "BGC-MAP Cross-Modal Structure Matching")
        reporter.progress(f"Scoring {len(smiles_list)} candidate structure(s) against {gbk_p.name} with BGC-MAP...", log_file=log)
        reporter.progress(BGC_MAP_TRAINING_CAVEAT, log_file=log)

        cache_dir = getattr(args, "cache_dir", None)
        limit = TimeLimit.start("bgc_mac_map", args.timeout_min, tool="BGC-MAP")
        if getattr(args, "upstream_cli", False):
            from .bgc_mac_map import run_upstream_predict

            run = run_upstream_predict(
                gbk_p,
                smiles=smiles_list[0] if len(smiles_list) == 1 else smiles_list,
                time_limit=limit,
                threads=args.cpus,
            )
            reporter.progress(f"Upstream CSV: {run['csv']}", log_file=log)
            results = run["rows"]
        else:
            # The driver process in funsuite-bgc-mac-map (T85).
            answer = run_bgc_mac_map_batch(
                map_jobs={"0": (gbk_p, smiles_list)},
                cache_dir=cache_dir,
                time_limit=limit,
                threads=args.cpus,
            )
            entry = answer["map"]["0"]
            if "error" in entry:
                raise RuntimeError(f"upstream BGC-MAP failed on {gbk_p.name}: {entry['error']}")
            results = entry["result"]

        for r in results:
            if r.get("match_score") is None:
                print(f"[{r['bgc_id']}] Match Score P(SMILES|BGC): none ({'; '.join(r.get('warnings', []))})  |  SMILES: {r['smiles']}")
            else:
                print(f"[{r['bgc_id']}] Match Score P(SMILES|BGC): {r['match_score']:.4f}  |  SMILES: {r['smiles']}")

        out_p = getattr(args, "output", None)
        if out_p:
            out_path = Path(out_p).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            if out_path.suffix == ".tsv":
                import csv
                with open(out_path, "w", newline="", encoding="utf-8") as tf:
                    writer = csv.writer(tf, delimiter="\t")
                    writer.writerow(["bgc_id", "smiles", "match_score", "gbk_file", "method"])
                    for r in results:
                        writer.writerow([
                            r["bgc_id"],
                            r["smiles"],
                            f"{r['match_score']:.4f}" if r["match_score"] is not None else "N/A",
                            r["gbk_file"],
                            r["method"] if r["match_score"] is not None else "not_computed",
                        ])
            else:
                with open(out_path, "w", encoding="utf-8") as jf:
                    json.dump(results, jf, indent=2)
            reporter.progress(f"Saved BGC-MAP results to: {out_path}", log_file=log)

        reporter.complete_tool(CHEMICAL_STRUCTURE, 1, 1, "BGC-MAP Cross-Modal Structure Matching", details=f"{len(results)} SMILES matched")
        reporter.close()

    elif args.command == "ripp":
        reporter = _reporter(args)
        reporter.complete_initialization()
        log = reporter.start_tool(
            CHEMICAL_STRUCTURE, 1, 1, "Fungal RiPP precursor hunter (heuristic) & RAIChU linear assembly"
        )

        gbk_p = Path(args.gbk).expanduser().resolve()
        if not gbk_p.is_file():
            parser.error(f"GenBank file not found: {gbk_p}")

        reporter.progress(
            f"Hypothesising fungal RiPP precursors & assembling linear structures for {gbk_p.name}...",
            log_file=log,
        )
        from .ripp import RippInputError, predict_ripp_from_genbank

        try:
            res = predict_ripp_from_genbank(gbk_p, output_svg_dir=getattr(args, "svg_dir", None))
        except RippInputError as exc:  # an unreadable GenBank is the user's input: stop with the reason (T115)
            reporter.close(ok=False)
            parser.error(f"cannot read the GenBank file: {exc}")

        out_p = getattr(args, "output", None)
        if out_p:
            out_path = Path(out_p).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as jf:
                json.dump(res, jf, indent=2)
            reporter.progress(f"Saved RiPP predictions to: {out_path}", log_file=log)
        else:
            print(json.dumps(res, indent=2))

        reporter.complete_tool(
            CHEMICAL_STRUCTURE, 1, 1, "Fungal RiPP precursor hunter", details=f"Status: {res.get('status')}"
        )
        reporter.close()

    elif args.command in ("bootstrap-bgc-mac-map", "bootstrap-bgc-mac", "bootstrap-bgc-map"):
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap BGC-MAC and BGC-MAP Assets")
        reporter.progress("Bootstrapping BGC-MAC and BGC-MAP ensemble checkpoints & ESM-2 weights...", log_file=log)
        bootstrap_bgc_mac_map(reporter=reporter)
        reporter.progress("BGC-MAC and BGC-MAP assets verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap BGC-MAC and BGC-MAP Assets")
        reporter.close()

    elif args.command == "maspr":
        if getattr(args, "maspr_startup_timeout_removed", None) is not None:
            parser.error(RETIRED_STARTUP_TIMEOUT_MESSAGE)
        consolidated_json, chemical_structure_dir = _resolve_consolidated_input(parser, args.sample_dir_or_json)
        out_p = (
            Path(args.output_path).expanduser().resolve()
            if args.output_path
            else chemical_structure_dir / "maspr_predictions.json"
        )
        _apply_maspr_env(getattr(args, "maspr_env", None))
        reporter = _reporter(args)
        ensure_tool_ready("maspr", reporter=reporter, auto_download=False)
        reporter.complete_initialization()
        log = reporter.start_tool(CHEMICAL_STRUCTURE, 1, 1, "MASPR A-domain specificity (upstream predictor, local driver)")
        reporter.progress(
            f"Running upstream's MASPR predictor in the funsuite-maspr env (batch driver, no server) on every "
            f"A-domain the structure route allows in {consolidated_json.name} (k={args.k})...",
            log_file=log,
        )
        result = predict_sample_with_maspr(
            input_path=consolidated_json,
            output_path=out_p,
            k=args.k,
            flank=getattr(args, "maspr_flank", MASPR_DEFAULT_FLANK),
            env=getattr(args, "maspr_env", None),
            antismash_dir=getattr(args, "antismash_dir", None),
            threads=args.cpus,
            timeout_min=args.timeout_min,
            on_line=lambda line: reporter.progress(f"[maspr driver] {line}", log_file=log, stdout=False),
        )
        reporter.progress(
            f"MASPR called {len(result['predictions'])} A-domain(s); {len(result['uncalled'])} left uncalled "
            f"(method {result['method']}). Saved {out_p}",
            log_file=log,
        )
        for warning in result["warnings"]:
            reporter.progress(f"  warning: {warning['domain_id']}: {warning['message']}", log_file=log)
        reporter.complete_tool(CHEMICAL_STRUCTURE, 1, 1, "MASPR A-domain specificity (upstream predictor, local driver)", details=out_p.name)
        reporter.close()
        print(
            f"MASPR: {len(result['predictions'])} A-domain call(s), {len(result['uncalled'])} uncalled -> {out_p}\n"
            f"Feed them into Chemical Structure with: funsuite chemical-structure {consolidated_json} --maspr-output {out_p}"
        )

    elif args.command == "bootstrap-maspr":
        reporter = _reporter(args, stage="Installation")
        reporter.complete_initialization()
        log = reporter.start_tool(None, 1, 1, "Bootstrap MASPR Assets")
        reporter.progress("Cloning MASPR at its pinned commit and prefetching ESM-2 650M...", log_file=log)
        bootstrap_maspr(reporter=reporter)
        reporter.progress("MASPR assets verified and ready.", log_file=log)
        reporter.complete_tool(None, 1, 1, "Bootstrap MASPR Assets")
        reporter.close()

    else:
        parser.error(f"Unsupported command: {args.command}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
