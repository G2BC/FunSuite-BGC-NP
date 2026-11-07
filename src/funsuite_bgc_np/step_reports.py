"""The results tree of a sample, which report each step reads, and the error a missing or unreadable one is (T136, T252).

A sample's results tree names every directory and report by the step that writes it (decision 30,
``docs/pipeline_five_steps.md`` §3.6): ``gene_prediction/`` (the opt-in Gene Prediction, T547), ``consolidated/`` (BGC Mining),
``bgc_annotate/``, ``chemical_structure/``, ``chemical_classification/`` and ``bioactivity_properties/``, each step's report
named after its step. This module is the
one place those names live: the writers, the readers and the web server use them, and the Snakemake rules spell the
same paths (``tests/test_report_names.py`` keeps them equal).

Chemical Classification and Bioactivity & Properties read the report of the step before them and fall back to an earlier one (Chemical Classification: the
Chemical Structure report, then BGC Mining's; Bioactivity & Properties: the Chemical Classification report, then the
Chemical Structure report, then BGC Mining's). The fall-back is documented and useful: a BGC Mining report can still be
classified by its MIBiG hit and by BGC-MAC. What it must not be is silent, and a sample with no report at all must not
end in a Python traceback. :class:`ReportInputError` is the one error of all three cases (no report, a file that is not
JSON, JSON of another shape): ``funsuite chemical-classification`` and ``funsuite bioactivity-properties`` report it as a
usage error (exit status 2, the way ``funsuite chemical-structure`` answers a missing input) and name the file or
directory and the command that writes the report.

A tree written before the five-step renumbering is not read (decisions 30 and 39, §4 of the spec): a reader that finds
one of the old step reports and not the report that replaced it stops with one generic message
(:class:`PreFiveStepTreeError`, :func:`require_five_step_layout`). Only whether the old file exists is asked; it is
never opened, and no old name is read in place of a new one.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from .results_layout import ResultsLayout, step_directory_names
from .pipeline_steps import BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE

#: The directory of the Gene Prediction (opt-in) outputs: its report, the annotated GenBank, GFF3 and protein FASTA BGC
#: Mining reads when it is asked to, the rejection tables and each predictor's own files in ``raw/`` (T547, ``docs/gene_prediction.md`` §6).
GENE_PREDICTION_DIR = Path("gene_prediction")
#: The directory of the BGC Mining report (``funsuite bgc-mining`` / ``consolidate``), relative to the sample's directory.
BGC_MINING_DIR = Path("consolidated")
#: The directory of the BGC Annotate evidence and report (T262, T263 name its files).
BGC_ANNOTATE_DIR = Path("bgc_annotate")
#: The directory of the Chemical Structure report, its tables, RAIChU's diagrams (``raichu/``) and the hint drawings
#: (``hints/``).
CHEMICAL_STRUCTURE_DIR = Path("chemical_structure")
#: The directory of the Chemical Classification report, its table and the CHAMOIS run (``chamois/``).
CHEMICAL_CLASSIFICATION_DIR = Path("chemical_classification")
#: The directory of the Bioactivity & Properties report, its table and the ADMET-AI run (``admet_ai/``).
BIOACTIVITY_PROPERTIES_DIR = Path("bioactivity_properties")

#: The Gene Prediction report (T547, the contract is ``GenePredictionReport``; ``docs/gene_prediction.md`` §7, ``docs/data_dictionary.md`` §14). The
#: server's merge puts its summary into the dataset (``metadata.gene_prediction``) and its status level into ``metadata.step_status``.
GENE_PREDICTION_REPORT = GENE_PREDICTION_DIR / "gene_prediction.json"

#: The BGC Mining report of a sample, relative to its directory (``funsuite bgc-mining`` / ``consolidate``).
BGC_MINING_REPORT = BGC_MINING_DIR / "fungi_bgc_consolidated.json"

#: The GenBank BGC Mining writes beside its report: the input's own records, with the consolidated BGCs as features.
#: BGC Annotate reads the translations of the BGC genes from it (``bgc_annotate.runner.load_scope``, T265).
BGC_MINING_GENBANK = BGC_MINING_DIR / "fungi_bgc_consolidated.gbk"

#: The merged dataset (T368, board decision 51): BGC Mining's report with the results of every step that has run merged in
#: (BGC Annotate's gene and BGC summaries, and the Chemical Structure, Chemical Classification and Bioactivity & Properties
#: records), written once after all of them by ``funsuite merge-reports``, the Snakemake rule ``merged_dataset`` and a web job:
#: the dataset ``GET /api/results`` serves, on disk. It is a directory of its own, and ``consolidated/`` is never rewritten: it is
#: an input of Chemical Structure and BGC Annotate, so a rewrite would make Snakemake run both again.
MERGED_DIR = Path("merged")
MERGED_DATASET_REPORT = MERGED_DIR / "fungi_bgc_merged.json"

#: The BGC Mining report with the Chemical Structure records merged in, written beside the Chemical Structure report.
BGC_MINING_WITH_STRUCTURES_REPORT = CHEMICAL_STRUCTURE_DIR / "fungi_bgc_consolidated_with_structures.json"

#: The BGC Annotate report (``funsuite bgc-annotate``, T265; the contract is T263's ``BgcAnnotateReport``): the
#: per-gene and per-BGC summaries, the tool runs, the vocabulary and reconciliation versions and the step's warnings
#: (``docs/bgc_annotate.md`` §2.1). Its summaries reach the dataset through the server's merge; the step never
#: rewrites ``BGC_MINING_REPORT``, which Chemical Structure reads while BGC Annotate runs.
BGC_ANNOTATE_REPORT = BGC_ANNOTATE_DIR / "bgc_annotate.json"
#: The evidence tables of BGC Annotate (spec §3.1, §3.2): :func:`bgc_annotate_evidence_table`.
BGC_ANNOTATE_EVIDENCE_DIR = BGC_ANNOTATE_DIR / "evidence"
#: The upstream tools' own output files, kept unchanged for provenance, one directory per annotator (spec §2.1).
BGC_ANNOTATE_RAW_DIR = BGC_ANNOTATE_DIR / "raw"
#: The runner's cache (T265), one directory per annotator: ``manifest.json`` (the tool's version, the databases and
#: the parameters the cache was made with) and ``chunks/`` (the rows of every protein each chunk searched).
BGC_ANNOTATE_CACHE_DIR = BGC_ANNOTATE_DIR / "cache"
#: The derived tables an annotator writes beside its evidence (spec §2.1), named ``<annotator>.<table>.tsv``: T276's
#: transcription-factor family counts in the PI's workbook layout (``transcription_factors.family_counts.bgc_genes.tsv``).
BGC_ANNOTATE_TABLES_DIR = BGC_ANNOTATE_DIR / "tables"
#: BGC Annotate's exports (T280, ``bgc_annotate.export``): the BGC table and the GFF3 of the consolidation with the
#: summaries added, the gene table and one GenBank per BGC (``clusters/``), written from the report on every run.
BGC_ANNOTATE_EXPORTS_DIR = BGC_ANNOTATE_DIR / "exports"


def bgc_annotate_evidence_table(annotator: str, *, bgc: bool = False) -> Path:
    """An annotator's evidence table, relative to the sample's directory: ``bgc_annotate/evidence/<annotator>.tsv``
    for its gene rows, ``<annotator>.bgc.tsv`` for its BGC rows (``bgc=True``)."""
    return BGC_ANNOTATE_EVIDENCE_DIR / f"{annotator}{'.bgc' if bgc else ''}.tsv"


#: The Chemical Structure report (``funsuite chemical-structure``).
CHEMICAL_STRUCTURE_REPORT = CHEMICAL_STRUCTURE_DIR / "chemical_structure.json"

#: The join of Chemical Structure and BGC Annotate (T602, ``funsuite curated-join``, ``docs/pipeline_five_steps.md`` §5.2): the structure of record of each BGC (``curated``,
#: ``curated_analogue``, ``predicted`` or ``none``), its curated structures and the curated substrate calls. A file of its own, beside Chemical Structure's report, which it never
#: rewrites; the server's merge puts it into the dataset and Chemical Classification and Bioactivity & Properties read it (never a prediction of a curated BGC to an external service).
STRUCTURE_OF_RECORD_REPORT = CHEMICAL_STRUCTURE_DIR / "structure_of_record.json"

#: The benchmark the join writes beside it (T602): for every BGC with both a predicted and a curated structure, the formula, the skeleton and the Morgan-2 Tanimoto of the two.
CURATED_VS_PREDICTED_TABLE = CHEMICAL_STRUCTURE_DIR / "curated_vs_predicted.tsv"

#: The Chemical Classification report (``funsuite chemical-classification``).
CHEMICAL_CLASSIFICATION_REPORT = CHEMICAL_CLASSIFICATION_DIR / "chemical_classification.json"

#: The Bioactivity & Properties report (``funsuite bioactivity-properties``).
BIOACTIVITY_PROPERTIES_REPORT = BIOACTIVITY_PROPERTIES_DIR / "bioactivity_properties.json"

#: The directories a step report sits in: the sample's directory is their parent (:func:`sample_dir_of_report`).
REPORT_DIRECTORIES: frozenset[str] = frozenset(
    directory.name
    for directory in (
        GENE_PREDICTION_DIR,
        BGC_MINING_DIR,
        BGC_ANNOTATE_DIR,
        CHEMICAL_STRUCTURE_DIR,
        CHEMICAL_CLASSIFICATION_DIR,
        BIOACTIVITY_PROPERTIES_DIR,
    )
)

#: Each step report of the layout before the five steps, by the step that writes it now, with the report that replaced
#: it (``docs/pipeline_five_steps.md`` §4). Only whether one exists is asked (:func:`pre_five_step_problem`); none is
#: ever read.
PRE_FIVE_STEP_REPORTS: dict[str, tuple[Path, Path]] = {
    CHEMICAL_STRUCTURE: (Path("structures") / "step2_predictions.json", CHEMICAL_STRUCTURE_REPORT),
    CHEMICAL_CLASSIFICATION: (Path("classification") / "step3_classification.json", CHEMICAL_CLASSIFICATION_REPORT),
    BIOACTIVITY_PROPERTIES: (Path("bioactivity") / "step4_bioactivity.json", BIOACTIVITY_PROPERTIES_REPORT),
}


#: The words every reader says of such a tree (decision 39).
PRE_FIVE_STEP_SENTENCE = "this results tree predates the five-step layout"


def sample_dir_of_report(path: Path) -> Path:
    """The sample directory a report file belongs to: the parent of its step directory (``consolidated/``,
    ``chemical_structure/`` ...), else the file's own directory (a report outside a results tree)."""
    path = Path(path)
    return path.parent.parent if path.parent.name in REPORT_DIRECTORIES or path.parent.name in step_directory_names() else path.parent


class ReportInputError(ValueError):
    """The report a step reads is missing, is not JSON, or is not a FunSuite report (T136)."""


class PreFiveStepTreeError(ReportInputError):
    """A results tree written before the five-step renumbering: it is not read (decisions 30 and 39, T252).

    The message is :func:`pre_five_step_problem`'s, the same for every reader (the CLI steps, the web server).
    """


def pre_five_step_problem(sample_dir: Path, steps: Iterable[str] | None = None, *, detail: bool = True) -> str | None:
    """Why ``sample_dir`` cannot be read: it holds the report of one of ``steps`` (default: every step) under its name
    before the five-step renumbering and not under its new one; ``None`` when it does not.

    The one generic message of decision 39, keyed on the missing new name: the old file is only looked for, never
    opened. A tree that holds both (re-run on the five-step layout, the old files left on disk) is read from the new
    names. ``steps`` lets a reader ask only about the reports it reads, so a tree being re-run step by step is not
    refused by the reports of the steps that have not run again yet. ``detail=False`` gives the sentence alone, without
    the tree's path and the two file names, for a place that names the sample already and has little room (the server's
    sample list, which the web shows in a row of buttons).
    """
    sample_dir = Path(sample_dir)
    for step in PRE_FIVE_STEP_REPORTS if steps is None else steps:
        old, new = PRE_FIVE_STEP_REPORTS[step]
        layout = ResultsLayout(sample_dir)
        if (sample_dir / old).is_file() and not layout.locate(new).is_file():
            if not detail:
                return f"{PRE_FIVE_STEP_SENTENCE[0].upper()}{PRE_FIVE_STEP_SENTENCE[1:]}; re-run the pipeline on this sample."
            return (
                f"{sample_dir}: {PRE_FIVE_STEP_SENTENCE} ({old.as_posix()} found, {new.as_posix()} missing); "
                "re-run the pipeline on this sample."
            )
    return None


def require_five_step_layout(sample_dir: Path, steps: Iterable[str] | None = None) -> None:
    """Raise :class:`PreFiveStepTreeError` with :func:`pre_five_step_problem`'s message when it finds one."""
    problem = pre_five_step_problem(sample_dir, steps)
    if problem:
        raise PreFiveStepTreeError(problem)


def first_report(sample_dir: Path, chain: Sequence[Path], *, next_command: str) -> Path:
    """The first file of ``chain`` (relative to ``sample_dir``) that exists.

    Raises :class:`ReportInputError` naming ``sample_dir``, every file looked for and
    ``next_command``, the command that writes the report the step expects.
    """
    layout = ResultsLayout(sample_dir)
    for relative in chain:
        if layout.locate(relative).is_file():
            return layout.locate(relative)
    looked_for = ", ".join(relative.as_posix() for relative in chain)
    raise ReportInputError(f"No report in {sample_dir}: looked for {looked_for}. {next_command}")


def read_report(path: Path) -> Any:
    """The JSON document in ``path``; a file that cannot be read or parsed is a :class:`ReportInputError`."""
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:  # ValueError: JSONDecodeError and UnicodeDecodeError
        raise ReportInputError(f"Cannot read {path} as a JSON report: {exc}") from exc


def require_object_list(raw_data: Any, keys: Sequence[str], source: Path, *, reports: str) -> str:
    """The first of ``keys`` that holds a list of objects in ``raw_data``, the JSON of ``source``.

    ``reports`` names what the step accepts (used in the message). A document that is not an
    object, holds none of the keys, or holds a list with an entry that is not an object, is a
    :class:`ReportInputError` saying what was found instead of raising ``AttributeError`` later.
    """
    if not isinstance(raw_data, dict):
        raise ReportInputError(
            f"{source} is not a FunSuite report: expected a JSON object ({reports}), "
            f"found {type(raw_data).__name__}"
        )
    for key in keys:
        value = raw_data.get(key)
        if isinstance(value, list):
            if any(not isinstance(entry, dict) for entry in value):
                raise ReportInputError(
                    f"{source} is not a FunSuite report: every entry of its `{key}` list must be a JSON object"
                )
            return key
    found = ", ".join(sorted(raw_data)) or "no keys"
    raise ReportInputError(f"{source} is not a FunSuite report: expected {reports}; its keys are: {found}")
