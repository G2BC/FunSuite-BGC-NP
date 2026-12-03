"""BGC Annotate: the runner every annotator plugs into (T265; ``docs/bgc_annotate.md`` §1-§3, §8).

The runner reads the scope from the consolidated report BGC Mining wrote (§1: the genes of every consolidated BGC and
no others), the translations of those genes from the GenBank BGC Mining wrote beside it (through
``consolidation.genome_io``: the CDS ``/translation`` of the input, else the one ``derive_cds_translation`` derives),
and gives each translation its sequence key (§1.5). Every annotator then runs once per distinct key and cache key:

- the **cache key** is the sha256 of the annotator, its tool, the tool's version, the databases with their release and
  the parameters (:class:`~funsuite_bgc_np.bgc_annotate.annotator.AnnotatorDescription`); a change in any of them runs
  the annotator again on every protein;
- the proteins are split into **chunks** (``Annotator.chunk_size``), run one after the other with every CPU, or side
  by side when the tool uses one CPU (``Annotator.cpus_per_chunk``);
- each chunk that succeeds is written, whole and atomically, to ``bgc_annotate/cache/<annotator>/chunks/`` with the
  rows of every protein it searched, ``[]`` for a protein with no hit (a "no hit" is recorded, never inferred), and the
  tool's own files go to ``bgc_annotate/raw/<annotator>/<chunk>/``; ``cache/<annotator>/manifest.json`` names the
  versions, databases and parameters of the cache and its chunks;
- an annotator whose rows also read something of each protein that a change of the scope can change gives a digest of
  it per protein (``AnnotatorDescription.protein_digests``, T345: ``localization``, whose rows read the protein's own
  result in the step's InterProScan run): the chunk keeps each protein's digest, and a cached protein is served only
  while its digest is the current one, so a protein whose digest changed is searched again, alone;
- an annotator whose rows are made from its chunks' kept raw files alone may give what decides only the reading of its
  tool's output apart (``AnnotatorDescription.reading_parameters``, T333, decision 42: ``interproscan_ingest``, and ``dbcan`` since T399): they
  make the **reading key**, kept in each chunk beside the cache key, which then holds the tool run alone. A cached chunk
  of the cache key whose reading key is another is **re-read** from its raw files (``Annotator.reread``), the tool not
  run, and written again with this reading; one whose raw files are gone runs again (the log says so). A cache written
  before the annotator had a reading key, whose one key held both, is re-read too when its manifest shows that its tool
  run is this one (:meth:`_AnnotatorRun._legacy_key`); every other annotator's chunks and manifest are as before;
- a chunk that fails leaves nothing behind, the annotator's run is ``failed`` and its evidence table is not written;
  the next run reuses the chunks that succeeded and runs the others again. A run with nothing changed runs no tool.

The evidence tables (§3.1, §3.2) are written from the cache, one row per feature and per locus tag that carries the
protein's key, sorted as §2.6 says, and the report ``bgc_annotate.json`` (``BgcAnnotateReport``) records the tool
runs (one per annotator, or one per tool of an annotator that runs several, T275), with each annotator's notes as
warnings and its own summary of the run (``metadata.annotator_summaries``), which the annotator may make once its rows
are known (``Annotator.finish``), and the derived tables it made then go to ``bgc_annotate/tables/`` (T276: the
transcription-factor family counts). Then reconciliation (§6, T279, :mod:`.reconcile`) turns every row of the annotators
that finished into one role, level and template summary per gene and one summary per BGC, written in the report with the
reconciliation version and its own tool run (``annotation_reconcile``). With no annotator the report says so (status
``no_annotator_run``) and every gene is E5 / ``unknown`` with no annotator run on it: no placeholder evidence. The
exports of the summaries (T280, :mod:`.export`: the BGC table, the GFF3, the gene table and one GenBank per BGC) are
written last, into ``bgc_annotate/exports/``, and recorded in the report's ``metadata.exports``. Nothing downloads, and
the consolidated report and its exports are never written (Chemical Structure reads them while this step runs).

An annotator may read the rows of annotators earlier in the vocabulary's order (``Annotator.reads_rows``, T278: ``p450``
reads ``reference_homology``'s and ``eggnog_mapper``'s): the runner hands it (``AnnotatorContext.rows``) the rows, by
sequence key, of each one that finished in this step run, never a table an earlier step run left.

An annotator that makes a run for the annotators after it (``Annotator.provides_run``, T316: ``interproscan_ingest``'s
InterProScan run of the BGC proteins, ``bgc_annotate/interproscan/``) runs before them (the vocabulary's order); its
directory is removed before it starts and whenever it does not finish, and the run is handed to its readers
(``AnnotatorContext.runs``) only once it finished in this step run. Its cached chunks count only while their raw files
are there (the run is made from them).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from ..annotation_contract import BGC_EVIDENCE_COLUMNS, GENE_EVIDENCE_COLUMNS, NoUsableTranslation, normalize_translation
from ..annotation_contract import sequence_key as protein_sequence_key
from ..annotation_contract import vocabulary
from ..captain_words import STEP_0_INPUT
from ..consolidation.genome_io import GenBankHoldsNoRecord, read_gene_translations
from .. import __version__ as FUNSUITE_VERSION
from .. import ec_nomenclature, go_ontology, provenance
from ..consolidation.models import (
    EVERY_GENE_KEY,
    AnnotationEvidence,
    AnnotationToolRun,
    AnnotationWarning,
    BgcAnnotateReport,
    CaptainProximity,
    ConsolidatedSampleReport,
    GoTermsRecord,
)
from ..host_context import DEFAULT_HOST_CONTEXT, HOST_CONTEXT_OPTION, check_host_context
from .reference_holdout import REFERENCE_HOLDOUT_OPTION, HoldoutRequest, HoldoutTally, kcb_not_applied
from ..pipeline_steps import BGC_ANNOTATE
from ..reporting import CommandStopped, TimeLimit
from ..defaults import TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from ..step_status import annotate_status
from ..results_layout import FOLDERS, ResultsLayout, work_dir
from ..run_record import WEB_SOURCE
from ..weak_gene_model import WEAK_GENE_MODEL_FLAG
from ..step_reports import (
    BGC_ANNOTATE_CACHE_DIR,
    BGC_ANNOTATE_EVIDENCE_DIR,
    BGC_ANNOTATE_RAW_DIR,
    BGC_ANNOTATE_TABLES_DIR,
    BGC_MINING_GENBANK,
    ReportInputError,
    read_report,
    sample_dir_of_report,
)
from . import ko_evidence as ko_ev
from .export import EXPORTS_DIR_NAME, write_annotation_exports
from .funbgcs_entry_similarity import summary_derived as funbgcs_rows_derived
from .funbgcs_entry_similarity import summary_floor_by_bgc as funbgcs_floor_by_bgc
from .kcb_entry_taxon import SOURCE_ANNOTATOR as KCB_SOURCE_ANNOTATOR
from .kcb_entry_taxon import not_stamped as kcb_taxon_not_stamped
from .mibig_entry_similarity import below_floor_by_bgc
from .syntenic_ortholog import stamp_rows as stamp_syntenic_rows
from .syntenic_ortholog import syntenic_genes
from .curated_match import ANNOTATOR as CURATED_MATCH_NAME
from .family_names import FAMILY_NAMES_SUMMARY_KEY, build_family_names
from .go_summary import GO_TERM_FEATURE, GO_TERMS_SUMMARY_KEY, NO_SOURCE_REASON, GoSettings, build_go_terms, groups_of, not_assessed
from .reconcile import RECONCILE_ANNOTATOR, BgcContext, ReconcileResult, reconcile, resource_databases
from .reconcile import GeneInput as ReconcileGene
from .reconcile import load_resources as load_reconcile_resources
from .annotator import (
    ANNOTATORS,
    IDENTITY_FIELDS,
    ROW_FIELDS,
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    BgcInput,
    ProteinInput,
    ToolRunDescription,
    rereads,
)

#: Under the report's directory (``bgc_annotate/``): the runner's cache (one directory per annotator), the tools' own
#: files and the evidence tables (spec §2.1), named in ``step_reports``.
def working_base(step_dir: Path) -> Path:
    """Where the runner keeps its caches and each tool's raw files: the step directory in a layout-1 tree (``bgc_annotate/cache``, ``raw``), ``z_work/d_step2_bgc_annotate/`` in a
    layout-2 one (T623), so the step's folder holds the results and the evidence tables only. ``funsuite results clean-work`` empties it; a later run then searches again."""
    step_dir = Path(step_dir)
    if step_dir.name == FOLDERS["bgc_annotate"] and ResultsLayout(step_dir.parent).version == 2:
        return work_dir(step_dir.parent, step_dir.name)
    return step_dir


CACHE_DIR_NAME = BGC_ANNOTATE_CACHE_DIR.name
RAW_DIR_NAME = BGC_ANNOTATE_RAW_DIR.name
EVIDENCE_DIR_NAME = BGC_ANNOTATE_EVIDENCE_DIR.name
TABLES_DIR_NAME = BGC_ANNOTATE_TABLES_DIR.name
#: The one chunk of an annotator's BGC rows (spec §3.2), beside its protein chunks.
BGC_CHUNK = "bgc"
#: Why a built annotator that is not in a run's list records no row (spec §3.4).
NOT_REQUESTED_REASON = "not in this run's annotator list (tools.bgc_annotate in the config, --annotators on the CLI)"
#: The reason of an opt-in annotator left off (decision 38, following decision 15: "a report states 'not requested'").
OPT_IN_NOT_REQUESTED_REASON = (
    "opt-in, not asked for: funsuite bgc-annotate --{name}, bgc_annotate.{name}.enabled: true in the config, or a web "
    "job's {name} option"
)


#: A default annotator's switch, worded after the generic reason (T527): the three execution paths arrive here as one annotator list, so the reason names all three.
SWITCH_NOT_REQUESTED_REASON = "{generic}, or switched off with {switches}"
#: The reason of a default annotator that reads a BGC Mining tool the job did not run (T436 item 2): the web job's record names the tools it ran, so the reason is exact.
MINING_INPUT_NOT_REQUESTED_REASON = (
    "{generic}; it reads the output of BGC Mining's {tools}, which is not among this job's BGC Mining tools ({run}), and a web job lists it only when {tools} ran"
)


def not_requested_reason(name: str, bgc_mining_tools: Sequence[str] | None = None) -> str:
    """Why the built annotator ``name`` has a ``not_requested`` tool run: an opt-in one was not asked for; a default one was left out of the run's
    list (:data:`NOT_REQUESTED_REASON`), and, when it has a switch of its own (``Annotator.switch``: ``ec_predictor_hitec``, ``contp``), the reason
    names it too (T527). A default annotator that reads a BGC Mining tool (``reads_bgc_mining_tools``: ``antismash_harvest``) says so when
    ``bgc_mining_tools``, the tools the web job's record (``metadata.parameters.bgc_mining.mining_tools``) says it ran, lack that tool (T436 item 2);
    ``None``, a report that records no tools (the CLI, Snakemake), keeps the generic reason. The producer decides; the web prints it unchanged."""
    if not vocabulary().annotators.get(name, {}).get("default"):
        return OPT_IN_NOT_REQUESTED_REASON.format(name=name)
    annotator = ANNOTATORS.get(name)
    if annotator is not None and bgc_mining_tools is not None:
        ran = {str(tool).strip().lower() for tool in bgc_mining_tools}
        missing = [tool for tool in annotator.reads_bgc_mining_tools if tool not in ran]
        if missing:
            return MINING_INPUT_NOT_REQUESTED_REASON.format(generic=NOT_REQUESTED_REASON, tools=", ".join(missing), run=", ".join(sorted(ran)) or "none")
    if annotator is not None and annotator.switch is not None:
        return SWITCH_NOT_REQUESTED_REASON.format(generic=NOT_REQUESTED_REASON, switches=annotator.switch.words())
    return NOT_REQUESTED_REASON


@dataclass(frozen=True)
class GeneInScope:
    """A gene of the scope: its identity from the input (locus tag, protein id), the BGCs that list it (sorted), its
    sequence key, or why it has none (spec §1.5: no annotator runs on it)."""

    locus_tag: str
    protein_id: str | None
    bgc_ids: tuple[str, ...]
    seq_key: str | None
    no_key_reason: str | None
    #: The input file's gene name and product as the consolidation recorded them: identity labels (decisions 34 and 38), read
    #: by reconciliation only to decide the gene's ``product`` (card T475), never as evidence.
    gene_name: str | None = None
    product: str | None = None
    #: The strand the consolidation recorded (``1``, ``-1``, ``0`` or ``None`` for a gene it did not record): reconciliation's
    #: P12 ``possible_split_tf`` compares the strands of adjacent genes (card T484).
    strand: int | None = None
    #: Where the gene lies on the input (the record's id and the 1-based inclusive span the consolidation recorded; ``None`` when the report records none): P12's ``possible_split_tf`` reads the
    #: neighbour on the sequence for a gene of a Gene Prediction input, in a BGC or not (T823, D2).
    scaffold: str | None = None
    start: int | None = None
    end: int | None = None
    #: The flags Gene Prediction recorded on the gene, as the consolidated report carries them (``GeneFeature.gene_prediction_flags``, T783); ``None``: not recorded (the input did not
    #: come from Gene Prediction, or the report was written before them). Read, never recomputed; no role, level, class, flag or name of reconciliation reads it.
    gene_prediction_flags: tuple[str, ...] | None = None


#: The time limit (minutes) of BGC Annotate over every gene of a genome when the command names none: ``TOOL_TIMEOUTS_MIN["interproscan"]``, the hang guard of a whole-genome
#: InterProScan run (53 to 80 hours measured on a laptop), not an estimate of this run. A run over the genes of the BGCs keeps ``TOOL_TIMEOUTS_MIN["bgc_annotate"]``.
EVERY_GENE_TIMEOUT_MIN = TOOL_TIMEOUTS_MIN["interproscan"]


def every_gene_limit_problem(scope: AnnotationScope, timeout_min: float | None) -> str | None:
    """The sentence that refuses a limit of a run over every gene of a genome that is no more than a run over the genes of the BGCs gets (``TOOL_TIMEOUTS_MIN["bgc_annotate"]``,
    24 hours), or ``None``: a genome has 10,000 to 14,000 genes and a whole-genome InterProScan run alone took 53 to 80 hours on a laptop, so such a run would be stopped hours in.
    A caller that names no limit (``None``) gets :data:`EVERY_GENE_TIMEOUT_MIN`; ``funsuite bgc-annotate`` always names one (its option's default is the production limit)."""
    production = TOOL_TIMEOUTS_MIN["bgc_annotate"]
    if not scope.over_every_gene or timeout_min is None or timeout_min > production:
        return None
    return (
        f"BGC Annotate would annotate every gene of this genome ({len(scope.genes)} genes, {len(scope.proteins)} distinct proteins: the consolidated report was made with "
        f"--every-gene) under a time limit of {timeout_min:g} minutes, the limit of a run over the genes of the BGCs. A whole genome takes hours to days (whole-genome InterProScan alone "
        f"took 53 to 80 hours on a laptop) and the step would be stopped hours in: give a larger --timeout-min (the standalone whole-genome InterProScan run is limited to "
        f"{EVERY_GENE_TIMEOUT_MIN} minutes), or timeouts.bgc_annotate in config/config.yaml for a Snakemake run."
    )


@dataclass(frozen=True)
class AnnotationScope:
    """What a BGC Annotate run annotates (spec §1): the genes of every consolidated BGC, by locus tag, the BGCs, and
    the distinct proteins by sequence key (each with every locus tag that carries it)."""

    sample_id: str
    sample_dir: Path
    consolidated_report: Path
    genbank: Path | None
    genes: Mapping[str, GeneInScope]
    bgcs: tuple[BgcInput, ...]
    proteins: Mapping[str, ProteinInput]
    #: Each BGC's ``mobilome.nearest_captain`` as consolidation recorded it (read, never recomputed; decision 36), for
    #: the BGC summaries of reconciliation (spec §2.2).
    nearest_captains: Mapping[str, CaptainProximity | None] = field(default_factory=dict)
    #: What the consolidated report records of the genome's taxon (``tax_id``, ``organism``, ``strain``; ``None`` for one it does not
    #: record): ``reference_homology`` resolves it against the pinned NCBI taxonomy to give every reference hit its taxon relation
    #: (T437). Read, never guessed.
    sample_taxon: Mapping[str, str | None] = field(default_factory=dict)
    #: With Gene Prediction, or for a genome consolidated over every gene, the scope also holds every gene no BGC lists (``genes`` then counts them too): how many the consolidated
    #: report records. ``None``: not recorded, the input did not come from Gene Prediction and was not consolidated over every gene (the scope is the BGC genes, as always) or the report records none (it was written before the genes outside the BGCs were recorded).
    genes_outside_bgcs: int | None = None
    #: ``metadata.input_from_step`` of the consolidated report (``gene_prediction`` for a Gene Prediction input), when it records one.
    input_from_step: str | None = None
    #: The BGC Mining tools a web job ran, as it recorded them (``metadata.parameters.bgc_mining.mining_tools`` of the consolidated report); ``None``: the report records
    #: none (the command line and Snakemake write no job parameters). Read only to word the ``not_requested`` reason of an annotator that reads a tool not among them (T436 item 2).
    bgc_mining_tools: tuple[str, ...] | None = None
    #: What the consolidated report records of a genome consolidated over every gene (``metadata.every_gene``, ``funsuite consolidate --every-gene``): ``sequences``, ``length_bp``
    #: and ``genes``; ``None`` for any other input. The scope then also holds every gene no BGC lists (``genes_outside_bgcs``).
    every_gene: Mapping[str, int] | None = None

    def description(self) -> dict[str, Any]:
        """The scope as the report's ``metadata.scope`` records it. A Gene Prediction input adds ``input_from_step``, ``genes_in_bgcs`` and ``genes_outside_bgcs`` (T614; an input
        whose BGC Mining report does not record the genes outside every BGC says so and keeps the BGC genes); any other input adds nothing."""
        record: dict[str, Any] = {
            "bgcs": len(self.bgcs),
            "genes": len(self.genes),
            "distinct_sequence_keys": len(self.proteins),
            "genbank": _tree_path(self.genbank, self.sample_dir) if self.genbank else None,
            "genes_without_usable_translation": [
                {"locus_tag": gene.locus_tag, "reason": gene.no_key_reason}
                for gene in self.genes.values()
                if gene.seq_key is None
            ],
        }
        if self.input_from_step is not None:
            record["input_from_step"] = self.input_from_step
            if self.genes_outside_bgcs is not None:
                record["genes_in_bgcs"] = sum(1 for gene in self.genes.values() if gene.bgc_ids)
                record["genes_outside_bgcs"] = self.genes_outside_bgcs
            else:
                record["genes_outside_bgcs"] = None
                record["genes_outside_bgcs_reason"] = GENES_OUTSIDE_BGCS_NOT_RECORDED
            # T783: the genes Gene Prediction flagged ``weak_gene_model`` (one predictor, no intact protein alignment, no host-genome model), counted apart; absent when no gene records its flags
            recorded = [gene for gene in self.genes.values() if gene.gene_prediction_flags is not None]
            if recorded:
                record["genes_weak_gene_model"] = sum(1 for gene in recorded if WEAK_GENE_MODEL_FLAG in (gene.gene_prediction_flags or ()))
        elif self.every_gene is not None:
            # a genome consolidated over every gene (consolidate --every-gene): the genes of the BGCs and the genes no BGC lists, and what the genome is (a per-megabase count divides by it)
            record["genes_in_bgcs"] = sum(1 for gene in self.genes.values() if gene.bgc_ids)
            record["genes_outside_bgcs"] = self.genes_outside_bgcs
            record[EVERY_GENE_KEY] = dict(self.every_gene)
        return record

    @property
    def over_every_gene(self) -> bool:
        """Whether this scope is a genome consolidated over every gene (a Gene Prediction input is not: it always records every gene it kept)."""
        return self.every_gene is not None and self.input_from_step is None


#: Why a Gene Prediction input's scope holds the BGC genes alone: its BGC Mining report records no genes outside the BGCs (it was written before T614; never inferred).
GENES_OUTSIDE_BGCS_NOT_RECORDED = (
    "the BGC Mining report of this Gene Prediction sample does not record the genes outside every BGC (it was written before they were recorded), so only the genes of the "
    "BGCs are annotated: run funsuite bgc-mining --from-gene-prediction (or funsuite consolidate --from-gene-prediction) on this sample again to annotate every protein Gene Prediction kept"
)


def _tree_path(path: Path, sample_dir: Path) -> str:
    """``path`` relative to the sample's results tree when it is inside it (a relocatable tree, T138), else as is."""
    try:
        return path.resolve().relative_to(sample_dir.resolve()).as_posix()
    except ValueError:
        return str(path)


def _read_translations(
    genbank: Path, wanted: Mapping[str, tuple[str, int, int]]
) -> dict[str, tuple[str | None, str | None, str | None]]:
    """``locus tag -> (protein_id, translation, why none)`` for the CDS of ``genbank`` that are the genes ``wanted``
    (locus tag -> scaffold, start, end; 1-based inclusive, as the consolidation recorded them). The reader is
    :func:`~funsuite_bgc_np.consolidation.genome_io.read_gene_translations`, shared with Chemical Structure's PARAS join."""
    try:
        return read_gene_translations(genbank, wanted)
    except GenBankHoldsNoRecord as exc:
        raise ReportInputError(f"{genbank} holds no GenBank record: re-run funsuite bgc-mining on this sample.") from exc
    except (OSError, ValueError) as exc:
        raise ReportInputError(f"Cannot read {genbank} as GenBank: {exc}") from exc


def load_scope(consolidated_json: Path) -> AnnotationScope:
    """The scope of a BGC Annotate run on the sample whose BGC Mining report is ``consolidated_json`` (spec §1).

    The genes are those of every ``ConsolidatedBGC.genes`` (no flank), each with the BGCs that list it; their
    translations are read from the GenBank the consolidation wrote beside the report (``fungi_bgc_consolidated.gbk``,
    the input's own records), matched by locus tag, scaffold and coordinates. **With Gene Prediction (T614, decided 2026-10-31) the scope is every
    protein Gene Prediction kept**: the report's ``genes_outside_bgcs`` (the genes no BGC lists) are in it too, each with no BGC (``bgc_ids`` empty); so are they for a
    genome consolidated with ``--every-gene`` (``metadata.every_gene``); any other input keeps the genes of the BGCs alone. A report that is missing, unreadable or
    not a BGC Mining report, and genes without that GenBank, are a :class:`ReportInputError` naming the file.
    """
    path = Path(consolidated_json).expanduser().resolve()
    if not path.is_file():
        raise ReportInputError(f"No BGC Mining report at {path}: run funsuite bgc-mining (or consolidate) on this sample.")
    try:
        report = ConsolidatedSampleReport.model_validate(read_report(path))
    except ValueError as exc:  # pydantic's ValidationError is a ValueError
        if isinstance(exc, ReportInputError):
            raise
        raise ReportInputError(f"{path} is not a BGC Mining report (fungi_bgc_consolidated.json): {exc}") from exc
    sample_dir = sample_dir_of_report(path)
    step_0 = (report.metadata or {}).get("input_from_step")

    where: dict[str, tuple[str, int, int]] = {}
    bgc_ids: dict[str, set[str]] = {}
    labels: dict[str, tuple[str | None, str | None]] = {}
    strands: dict[str, int | None] = {}
    gp_flags: dict[str, tuple[str, ...]] = {}
    bgcs: list[BgcInput] = []
    for bgc in report.bgcs:
        tags: list[str] = []
        for gene in bgc.genes:
            where.setdefault(gene.locus_tag, (bgc.scaffold, gene.start, gene.end))
            # the input's labels (T475): the same gene of two BGCs has the same ones; the first that has a value is kept
            first_name, first_product = labels.get(gene.locus_tag, (None, None))
            labels[gene.locus_tag] = (first_name or gene.gene_name, first_product or gene.product)
            bgc_ids.setdefault(gene.locus_tag, set()).add(bgc.consolidated_id)
            strands.setdefault(gene.locus_tag, gene.strand)
            if gene.gene_prediction_flags is not None:
                gp_flags.setdefault(gene.locus_tag, tuple(gene.gene_prediction_flags))
            if gene.locus_tag not in tags:
                tags.append(gene.locus_tag)
        core_extent = (
            None
            if bgc.core is None
            else tuple(dict.fromkeys(tag for run in bgc.core.runs for tag in run.genes))
        )
        funbgcex = bgc.funbgcs_similar_bgc
        bgcs.append(
            BgcInput(
                bgc.consolidated_id,
                bgc.scaffold,
                bgc.max_start,
                bgc.max_end,
                tuple(tags),
                core_locus_tags=tuple(dict.fromkeys(gene.locus_tag for gene in bgc.genes if gene.is_core)),
                core_extent_locus_tags=core_extent,
                gene_coordinates={gene.locus_tag: (gene.start, gene.end, gene.strand) for gene in bgc.genes},
                consensus_class=bgc.consensus_class,  # T792: the groups of the GO test
                # T598: FunBGCeX's call as the report records it (a part of a split BGC takes the call of the FunBGCeX cluster that holds its anchor, T473)
                funbgcex_similar_bgc=None
                if funbgcex is None
                else {
                    "accession": funbgcex.accession,
                    "metabolite": funbgcex.description or None,
                    "score": funbgcex.similarity,
                    "method": funbgcex.method,
                    "shared_with_other_parts_from": (bgc.metadata or {}).get("funbgcs_similar_bgc_from"),
                },
            )
        )

    # With Gene Prediction (T614) every protein Gene Prediction kept is annotated, the genes of the BGCs and the genes no BGC lists (``bgc_ids`` empty): the consolidated report records the
    # latter (``genes_outside_bgcs``); a report that records none ("not recorded") keeps the BGC genes alone, and the scope says so.
    for gene in report.genes_outside_bgcs or []:
        if gene.locus_tag in where:
            continue  # a locus tag a BGC lists is not outside (never two records of one gene)
        where[gene.locus_tag] = (gene.scaffold, gene.start, gene.end)
        labels[gene.locus_tag] = (gene.gene_name, gene.product)
        strands[gene.locus_tag] = gene.strand
        if gene.gene_prediction_flags is not None:
            gp_flags[gene.locus_tag] = tuple(gene.gene_prediction_flags)

    # The consolidation writes fungi_bgc_consolidated.gbk beside fungi_bgc_consolidated.json (BGC_MINING_GENBANK).
    genbank = path.with_suffix(BGC_MINING_GENBANK.suffix)
    translations: dict[str, tuple[str | None, str | None, str | None]] = {}
    if where:
        if not genbank.is_file():
            raise ReportInputError(
                f"{genbank} is missing: BGC Annotate reads the translations of the BGC genes from the GenBank that "
                "BGC Mining writes beside its report. Re-run funsuite bgc-mining (or consolidate) on this sample."
            )
        translations = _read_translations(genbank, where)

    genes: dict[str, GeneInScope] = {}
    tags_by_key: dict[str, list[str]] = {}
    translation_by_key: dict[str, str] = {}
    for tag in sorted(where):
        scaffold, start, end = where[tag]
        protein_id, translation, why = translations.get(
            tag, (None, None, f"no CDS with locus tag {tag} at {scaffold}:{start}-{end} in {genbank.name}")
        )
        try:
            key: str | None = protein_sequence_key(translation)
            reason = None
        except NoUsableTranslation as exc:
            key, reason = None, why or str(exc)
        genes[tag] = GeneInScope(tag, protein_id, tuple(sorted(bgc_ids.get(tag, ()))), key, reason, *labels[tag], strand=strands.get(tag), scaffold=scaffold, start=start, end=end, gene_prediction_flags=gp_flags.get(tag))
        if key is not None:
            tags_by_key.setdefault(key, []).append(tag)
            translation_by_key[key] = normalize_translation(translation or "")
    proteins = {
        key: ProteinInput(key, translation_by_key[key], tuple(sorted(tags_by_key[key]))) for key in sorted(tags_by_key)
    }
    return AnnotationScope(
        sample_id=report.sample_id,
        sample_dir=sample_dir,
        consolidated_report=path,
        genbank=genbank if where else None,
        genes=genes,
        bgcs=tuple(bgcs),
        proteins=proteins,
        nearest_captains={bgc.consolidated_id: bgc.mobilome.nearest_captain for bgc in report.bgcs},
        sample_taxon={"tax_id": report.tax_id, "organism": report.organism, "strain": report.strain},
        genes_outside_bgcs=None if report.genes_outside_bgcs is None else len(report.genes_outside_bgcs),
        input_from_step=str(step_0) if step_0 else None,
        bgc_mining_tools=_recorded_mining_tools(report.metadata),
        every_gene=_recorded_every_gene(report.metadata) if report.genes_outside_bgcs is not None else None,
    )


def _recorded_every_gene(metadata: Mapping[str, Any] | None) -> dict[str, int] | None:
    """``metadata.every_gene`` of the consolidated report (the sequences, their length and the genes), or ``None`` when it records none or a malformed one: a report is never
    read as consolidated over every gene by a guess."""
    record = (metadata or {}).get(EVERY_GENE_KEY)
    if not isinstance(record, Mapping) or not all(isinstance(record.get(key), int) and not isinstance(record.get(key), bool) for key in ("sequences", "length_bp", "genes")):
        return None
    return {key: int(record[key]) for key in ("sequences", "length_bp", "genes")}


def _recorded_mining_tools(metadata: Mapping[str, Any] | None) -> tuple[str, ...] | None:
    """``metadata.parameters.bgc_mining.mining_tools`` (the web job's record, T126), or ``None`` when the report holds no such list.

    A CLI or Snakemake consolidation records the same list since T448 (``source`` ``funsuite-cli`` / ``funsuite-snakemake``), but the reason built from it names
    the web job, and the CLI's and Snakemake's annotator lists are their own: only the web job's record is read here, so their reports keep the generic reason.
    """
    parameters = (metadata or {}).get("parameters")
    if not isinstance(parameters, Mapping) or parameters.get("source") != WEB_SOURCE:
        return None
    mining = parameters.get("bgc_mining") if isinstance(parameters, Mapping) else None
    tools = mining.get("mining_tools") if isinstance(mining, Mapping) else None
    if not isinstance(tools, (list, tuple)) or not all(isinstance(tool, str) for tool in tools):
        return None
    return tuple(tools)


# --------------------------------------------------------------------------- the cache


def _sha256_of(payload: Mapping[str, Any]) -> str:
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _key_of(name: str, tool: str, tool_version: Any, databases: Sequence[Any], parameters: Mapping[str, Any]) -> str:
    """The cache key of these values (``databases`` as their JSON records): one formula, so a key recorded in a
    manifest can be computed again from the manifest's own values."""
    return _sha256_of(
        {"annotator": name, "tool": tool, "tool_version": tool_version, "databases": list(databases), "parameters": dict(parameters)}
    )


def cache_key_of(annotator: Annotator, description: AnnotatorDescription) -> str:
    """The sha256 of what an annotator's rows depend on besides the protein: the annotator, its tool, the tool's
    version, the databases (name, release, pinned sha256) and the parameters. For an annotator with a reading key
    (:func:`reading_key_of`, T333) it is the key of the tool run alone: the reading parameters are not in it."""
    return _key_of(
        annotator.name,
        annotator.tool,
        description.tool_version,
        [database.model_dump(mode="json") for database in description.databases],
        description.parameters,
    )


def reading_key_of(annotator: Annotator, description: AnnotatorDescription) -> str | None:
    """The sha256 of what decides only how an annotator reads its tool's output (the annotator and its
    ``reading_parameters``, T333), or ``None`` for an annotator that gives none (its cache key decides alone)."""
    if not description.reading_parameters:
        return None
    return _sha256_of({"annotator": annotator.name, "reading_parameters": dict(description.reading_parameters)})


def _chunk_id(cache_key: str, keys: Sequence[str]) -> str:
    return hashlib.sha256("\n".join((cache_key, *keys)).encode("utf-8")).hexdigest()[:20]


def _bgc_fingerprint(bgcs: Sequence[BgcInput]) -> str:
    text = json.dumps([[b.bgc_id, b.scaffold, b.start, b.end, list(b.locus_tags)] for b in bgcs], separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _write_text_atomic(path: Path, text: str) -> None:
    """Write ``path`` whole or not at all: a temporary file beside it, then a rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _write_json_atomic(path: Path, data: Any) -> None:
    _write_text_atomic(path, json.dumps(data, sort_keys=True, indent=1, ensure_ascii=False) + "\n")


@dataclass(frozen=True)
class _Chunk:
    """A chunk in the cache: the subjects it searched (sequence keys, or the BGC ids of the BGC chunk) and their rows,
    and, for an annotator that gives them (``AnnotatorDescription.protein_digests``, T345), each protein's digest;
    ``key`` the cache key it was stored under and ``reading_key`` the reading its rows were made with (T333; ``None``:
    a chunk of an annotator without a reading key, or one stored before it had one)."""

    subjects: tuple[str, ...]
    rows: Mapping[str, list[dict[str, Any]]]
    fingerprint: str | None = None
    digests: Mapping[str, str] | None = None
    key: str = ""
    reading_key: str | None = None

    def current(self, digests: Mapping[str, str]) -> _Chunk:
        """The chunk without the proteins whose digest is not the current one (``digests``, by sequence key): their
        rows read what changed since, so they are searched again; a protein ``digests`` does not name is kept as it is
        (no digest: its rows depend on its sequence and the cache key only). The file is left as it is."""
        if not digests:
            return self
        held = self.digests or {}
        stale = {key for key in self.subjects if key in digests and held.get(key) != digests[key]}
        if not stale:
            return self
        return replace(
            self,
            subjects=tuple(key for key in self.subjects if key not in stale),
            rows={key: rows for key, rows in self.rows.items() if key not in stale},
            digests={key: digest for key, digest in held.items() if key not in stale},
        )


def _read_chunk(path: Path, *cache_keys: str) -> _Chunk | None:
    """The chunk stored in ``path`` when it belongs to one of ``cache_keys``, else ``None``."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("cache_key") not in cache_keys or not isinstance(data.get("rows"), dict):
        return None
    digests = data.get("digests")
    reading_key = data.get("reading_key")
    return _Chunk(
        tuple(data.get("subjects") or ()),
        data["rows"],
        data.get("fingerprint"),
        digests if isinstance(digests, dict) else None,
        key=str(data["cache_key"]),
        reading_key=reading_key if isinstance(reading_key, str) else None,
    )


def _chunk_payload(
    cache_key: str, reading_key: str | None, subjects: Sequence[str], rows: Mapping[str, Any], **extra: Any
) -> dict[str, Any]:
    """A chunk file's content: the reading key only for an annotator that has one (T333), so every other annotator's
    file is the one it always wrote."""
    payload: dict[str, Any] = {"cache_key": cache_key, "subjects": list(subjects), "rows": dict(rows), **extra}
    if reading_key is not None:
        payload["reading_key"] = reading_key
    return payload


def _remove(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


def _failure_words(exc: Exception) -> str:
    """A chunk's failure as its tool run records it: a :class:`ChunkFailed` is already worded, any other exception is its type and message."""
    return str(exc) if isinstance(exc, ChunkFailed) else f"{type(exc).__name__}: {exc}"


#: The prefix of a failed chunk's kept work directory under ``raw/<annotator>/`` (T761): ``.failed-<chunk id>``. Nothing reads it; the
#: next run of the annotator removes it with every other entry that is not a kept chunk (:meth:`_AnnotatorRun._prune_raw`).
FAILED_WORK_PREFIX = ".failed-"


class ChunkFailed(Exception):
    """A chunk that failed, its work directory kept (T761): ``str()`` is the reason as it is recorded, the type and message of the
    failure with every path into the temporary directory pointed at the kept one, and where that is; ``kept`` is the directory,
    ``None`` when the chunk wrote nothing."""

    def __init__(self, reason: str, kept: Path | None) -> None:
        super().__init__(reason)
        self.kept = kept


def _keep_failed_work(exc: Exception, workdir: Path, kept: Path) -> ChunkFailed:
    """What a chunk's failure leaves (T761): the tool's files of the failed chunk (InterProScan's Nextflow log, its trace with each task's
    peak memory, the failed tasks' directories) are what says why, and an error that names them must find them. ``workdir`` is moved to
    ``kept`` (an older failure of the same chunk is replaced) and the reason names the kept paths; an empty one is removed."""
    reason = f"{type(exc).__name__}: {exc}"
    _remove(kept)
    if not workdir.is_dir() or not any(workdir.iterdir()):
        _remove(workdir)
        return ChunkFailed(reason, None)
    spellings = {str(workdir), str(workdir.resolve())}  # a tool may name its files by either (macOS: /tmp is /private/tmp)
    try:
        workdir.rename(kept)
    except OSError:  # the evidence is kept where it is rather than lost, and the reason says where
        kept = workdir
    for spelling in sorted(spellings, key=len, reverse=True):
        reason = reason.replace(spelling, str(kept))
    return ChunkFailed(f"{reason} (the chunk's files are kept in {kept} until the next run of this annotator)", kept)


# --------------------------------------------------------------------------- one annotator


@dataclass
class _Outcome:
    """One annotator's run: its tool runs (one, or one per tool of an annotator that runs several), its rows, its
    cache record, notes, summary and derived tables; ``failure`` is why it failed (``None`` when it did not)."""

    runs: list[AnnotationToolRun]
    gene_rows: list[AnnotationEvidence]
    bgc_rows: list[AnnotationEvidence] | None
    cache: dict[str, Any]
    notes: tuple[str, ...] = ()
    summary: Mapping[str, Any] | None = None
    failure: str | None = None
    tables: Mapping[str, str] = field(default_factory=dict)
    rows_by_key: Mapping[str, list[dict[str, Any]]] = field(default_factory=dict)


class _AnnotatorRun:
    """One annotator's run on a scope: the cache, the chunks, the rows."""

    def __init__(
        self,
        annotator: Annotator,
        scope: AnnotationScope,
        output_dir: Path,
        context: AnnotatorContext,
    ) -> None:
        self.annotator = annotator
        self.name = annotator.name
        self.scope = scope
        self.context = context
        base = working_base(output_dir)
        self.cache_dir = base / CACHE_DIR_NAME / self.name
        self.chunks_dir = self.cache_dir / "chunks"
        self.raw_dir = base / RAW_DIR_NAME / self.name

    # The identity of a row, which the runner sets (the annotator fills ROW_FIELDS only).
    def _gene_identity(self, seq_key: str) -> dict[str, Any]:
        gene = self.scope.genes[self.scope.proteins[seq_key].locus_tags[0]]
        return {
            "locus_tag": gene.locus_tag,
            "protein_id": gene.protein_id,
            "bgc_ids": list(gene.bgc_ids),
            "seq_key": seq_key,
            "annotator": self.name,
        }

    def _bgc_identity(self, bgc_id: str) -> dict[str, Any]:
        return {"bgc_id": bgc_id, "bgc_ids": [bgc_id], "annotator": self.name}

    def _checked(
        self, result: Any, subjects: Sequence[str], identity: Callable[[str], dict[str, Any]]
    ) -> dict[str, list[dict[str, Any]]]:
        """The rows an annotator returned for ``subjects``, each validated as an evidence row of the contract (one
        locus tag stands in for every tag of the key) and kept as its :data:`ROW_FIELDS`. Rows for a subject it was
        not given, a field it does not own, two rows with one evidence id or a cell that would break the TSV fail
        the chunk."""
        if not isinstance(result, Mapping):
            raise TypeError(f"{self.name} returned {type(result).__name__}, not rows by subject")
        unknown = sorted(set(result) - set(subjects))
        if unknown:
            raise ValueError(f"{self.name} returned rows for {unknown[0]!r}, which it was not given")
        checked: dict[str, list[dict[str, Any]]] = {}
        for subject in subjects:
            rows = result.get(subject) or []
            kept: list[dict[str, Any]] = []
            seen: set[str] = set()
            for row in rows:
                if not isinstance(row, Mapping):
                    raise TypeError(f"{self.name}: a row of {subject} is {type(row).__name__}, not a mapping")
                foreign = sorted(set(row) - ROW_FIELDS)
                if foreign:
                    owned = "the runner sets" if set(foreign) & IDENTITY_FIELDS else "no row has"
                    raise ValueError(f"{self.name}: a row sets {', '.join(foreign)}, which {owned}")
                evidence = AnnotationEvidence.create(**dict(row), **identity(subject))
                if any(any(c in cell for c in "\t\n\r") for cell in evidence.tsv_values()):
                    raise ValueError(f"{self.name}: a cell of a row of {subject} holds a tab or a line break")
                if evidence.evidence_id in seen:
                    raise ValueError(f"{self.name}: two rows of {subject} are one feature (evidence id {evidence.evidence_id})")
                seen.add(evidence.evidence_id)
                kept.append(evidence.model_dump(mode="json", include=set(ROW_FIELDS)))
            checked[subject] = kept
        return checked

    def _commit(
        self, chunk_id: str, workdir: Path, path: Path, payload: dict[str, Any]
    ) -> None:
        """Keep a chunk that succeeded: the tool's files under ``raw/<annotator>/<chunk>/`` (none kept when it wrote
        none), then the chunk file, which is what makes the chunk count as done."""
        final = self.raw_dir / chunk_id
        _remove(final)
        if any(workdir.iterdir()):
            workdir.rename(final)
        else:
            workdir.rmdir()
        _write_json_atomic(path, payload)

    def _run_chunk(
        self,
        keys: tuple[str, ...],
        cache_key: str,
        context: AnnotatorContext,
        digests: Mapping[str, str],
        reading_key: str | None = None,
    ) -> tuple[str, _Chunk]:
        chunk_id = _chunk_id(cache_key, keys)
        workdir = self.raw_dir / f".tmp-{chunk_id}-{os.getpid()}-{threading.get_ident()}"
        _remove(workdir)
        workdir.mkdir(parents=True)
        try:
            if context.limit.remaining_s() <= 0:
                raise TimeoutError(f"the time limit of {context.limit.tool} was reached before this chunk started")
            proteins = [self.scope.proteins[key] for key in keys]
            rows = self._checked(self.annotator.annotate(proteins, workdir, context), keys, self._gene_identity)
            payload = _chunk_payload(cache_key, reading_key, keys, rows, chunk_id=chunk_id)
            held = {key: digests[key] for key in keys if key in digests} if digests else None
            if held is not None:
                payload["digests"] = held  # only for an annotator that gives digests: the others' files are unchanged
            chunk = _Chunk(keys, rows, digests=held, key=cache_key, reading_key=reading_key)
            self._commit(chunk_id, workdir, self.chunks_dir / f"{chunk_id}.json", payload)
            return chunk_id, chunk
        except CommandStopped:  # stopped by the job (a cancel, the other branch's failure): nothing to explain
            _remove(workdir)
            raise
        except Exception as exc:  # T761: the files that say why are kept, and the reason points at them
            raise _keep_failed_work(exc, workdir, self.raw_dir / f"{FAILED_WORK_PREFIX}{chunk_id}") from exc
        except BaseException:
            _remove(workdir)
            raise

    def _reread_chunk(
        self,
        old_id: str,
        keys: tuple[str, ...],
        cache_key: str,
        reading_key: str | None,
        context: AnnotatorContext,
        digests: Mapping[str, str],
    ) -> tuple[str, _Chunk]:
        """A cached chunk of this cache key that another reading made (or a cache stored before the annotator had a
        reading key, :meth:`_legacy_key`), made again with this run's reading from its kept raw files
        (``Annotator.reread``, T333), the tool not run: ``keys`` are its proteins the scope holds. The raw files stay as
        they are, under the chunk id of this cache key and these proteins (moved there when the id changes: a cache
        stored before the reading key, or a chunk some of whose proteins left the scope), and the chunk file is written
        whole for that id, then the old one is removed. A failure leaves the old chunk and its raw files as they were."""
        if context.limit.remaining_s() <= 0:
            raise TimeoutError(f"the time limit of {context.limit.tool} was reached before this chunk was re-read")
        raw = self.raw_dir / old_id
        proteins = [self.scope.proteins[key] for key in keys]
        rows = self._checked(self.annotator.reread(proteins, raw, context), keys, self._gene_identity)
        chunk_id = _chunk_id(cache_key, keys)
        payload = _chunk_payload(cache_key, reading_key, keys, rows, chunk_id=chunk_id)
        held = {key: digests[key] for key in keys if key in digests} if digests else None
        if held is not None:
            payload["digests"] = held  # as _run_chunk writes them: the digests the proteins were served under
        if chunk_id != old_id:
            _remove(self.raw_dir / chunk_id)
            raw.rename(self.raw_dir / chunk_id)
        _write_json_atomic(self.chunks_dir / f"{chunk_id}.json", payload)
        if chunk_id != old_id:
            _remove(self.chunks_dir / f"{old_id}.json")
        return chunk_id, _Chunk(keys, rows, digests=held, key=cache_key, reading_key=reading_key)

    def _run_bgc_chunk(self, cache_key: str, fingerprint: str, reading_key: str | None = None) -> _Chunk:
        subjects = tuple(bgc.bgc_id for bgc in self.scope.bgcs)
        workdir = self.raw_dir / f".tmp-{BGC_CHUNK}-{os.getpid()}"
        _remove(workdir)
        workdir.mkdir(parents=True)
        try:
            result = self.annotator.annotate_bgcs(self.scope.bgcs, workdir, self.context)
            rows = self._checked(result, subjects, self._bgc_identity)
            payload = _chunk_payload(cache_key, reading_key, subjects, rows, fingerprint=fingerprint)
            self._commit(BGC_CHUNK, workdir, self.cache_dir / f"{BGC_CHUNK}.json", payload)
            return _Chunk(subjects, rows, fingerprint, key=cache_key, reading_key=reading_key)
        except CommandStopped:
            _remove(workdir)
            raise
        except Exception as exc:  # T761, as for a protein chunk
            raise _keep_failed_work(exc, workdir, self.raw_dir / f"{FAILED_WORK_PREFIX}{BGC_CHUNK}") from exc
        except BaseException:
            _remove(workdir)
            raise

    def _legacy_key(self, description: AnnotatorDescription, cache_key: str) -> str | None:
        """The one key of a cache stored before this annotator had a reading key (T333), whose key held the tool run
        and its reading together, when that cache's tool run is this run's: its ``manifest.json`` names the values it
        was made with, they give the key it records again, and without the parameters this run reads by
        (``reading_parameters``) they give this run's cache key. ``None`` otherwise (no such manifest, one written with a
        reading key, another tool run), and then such a cache's chunks belong to no key of this run and are removed."""
        if not description.reading_parameters or not rereads(self.annotator):
            return None
        try:
            manifest = json.loads((self.cache_dir / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(manifest, dict) or "reading_key" in manifest:
            return None
        if (manifest.get("annotator"), manifest.get("tool")) != (self.name, self.annotator.tool):
            return None
        recorded, parameters, databases = manifest.get("cache_key"), manifest.get("parameters"), manifest.get("databases")
        if not isinstance(recorded, str) or not isinstance(parameters, dict) or not isinstance(databases, list):
            return None
        version = manifest.get("tool_version")
        if _key_of(self.name, self.annotator.tool, version, databases, parameters) != recorded or recorded == cache_key:
            return None
        tool_run = {name: value for name, value in parameters.items() if name not in description.reading_parameters}
        if _key_of(self.name, self.annotator.tool, version, databases, tool_run) != cache_key:
            return None
        return recorded

    def _cached_chunks(
        self, cache_key: str, digests: Mapping[str, str], reading_key: str | None = None, legacy_key: str | None = None
    ) -> tuple[dict[str, _Chunk], dict[str, _Chunk]]:
        """The protein chunks of this cache key that still cover a protein of the scope, each without the proteins
        whose digest is not the current one (``digests``, T345: :meth:`_Chunk.current`): those of this reading, served
        as they are, and those of another reading (T333: another reading key, or ``legacy_key``'s cache), to re-read
        from their raw files. Every other file of the cache (another key, a chunk the scope no longer needs, a temporary
        file) is removed, with its raw files, and so is a chunk to re-read that has no raw files or whose annotator
        cannot re-read: its proteins run again (the log says so)."""
        valid: dict[str, _Chunk] = {}
        stale: dict[str, _Chunk] = {}
        unreadable: list[_Chunk] = []
        keys = (cache_key,) if legacy_key is None else (cache_key, legacy_key)
        if self.chunks_dir.is_dir():
            for path in sorted(self.chunks_dir.iterdir()):
                chunk = _read_chunk(path, *keys) if path.suffix == ".json" and not path.name.startswith(".") else None
                if chunk is None or path.stem != _chunk_id(chunk.key, chunk.subjects):
                    _remove(path)
                    continue
                chunk = chunk.current(digests)
                raw = (self.raw_dir / path.stem).is_dir()
                if not set(chunk.subjects) & set(self.scope.proteins):
                    _remove(path)
                elif chunk.key != cache_key or chunk.reading_key != reading_key:
                    if raw and rereads(self.annotator):
                        stale[path.stem] = chunk
                    else:
                        _remove(path)  # read by another reading, and nothing to read it again from: it runs again
                        unreadable.append(chunk)
                elif self.annotator.provides_run and not raw:
                    _remove(path)  # the run is made from the chunk's raw files: without them the chunk runs again
                else:
                    valid[path.stem] = chunk
        if unreadable:
            proteins = len({key for chunk in unreadable for key in chunk.subjects if key in self.scope.proteins})
            why = "their raw files are gone" if rereads(self.annotator) else f"{self.name} cannot re-read raw files"
            self.context.log(
                f"{self.name}: {len(unreadable)} cached chunk(s) were read by another reading and {why}: their "
                f"{proteins} protein(s) are searched again"
            )
        return valid, stale

    def _prune_raw(self, keep: set[str]) -> None:
        if self.raw_dir.is_dir():
            for entry in self.raw_dir.iterdir():
                if entry.name not in keep:
                    _remove(entry)

    def run(self, cpus: int) -> _Outcome:
        started = time.monotonic()
        try:
            description = self.annotator.describe(self.context)
        except Exception as exc:  # an annotator's failure is recorded in its tool run, never a traceback of the step
            return self._failed(None, f"its versions and parameters could not be read: {type(exc).__name__}: {exc}", started, {})
        cache_key = cache_key_of(self.annotator, description)
        reading_key = reading_key_of(self.annotator, description)
        digests = dict(description.protein_digests)
        legacy_key = self._legacy_key(description, cache_key)
        chunks, stale = self._cached_chunks(cache_key, digests, reading_key, legacy_key)
        reused = len(chunks)
        errors: list[str] = []
        covered = {key for chunk in chunks.values() for key in chunk.subjects}

        # T333: a chunk of this tool run that another reading made is read again from its raw files, never run again.
        kept_raw: set[str] = set()
        chunks_reread = proteins_reread = 0
        if stale:
            self.context.log(
                f"{self.name}: {len(stale)} cached chunk(s) of this tool run were read by another reading"
                + (" (a cache stored before its reading key)" if legacy_key is not None else "")
                + f": re-read from their raw files, {self.annotator.tool} not run on their proteins"
            )
        for old_id, chunk in sorted(stale.items()):
            keys = tuple(key for key in chunk.subjects if key in self.scope.proteins and key not in covered)
            if not keys:
                _remove(self.chunks_dir / f"{old_id}.json")
                continue
            try:
                chunk_id, reread = self._reread_chunk(old_id, keys, cache_key, reading_key, self.context, digests)
            except Exception as exc:  # recorded: the chunk and its raw files are kept, and the next run reads them again
                kept_raw.add(old_id)
                errors.append(
                    f"a cached chunk of {len(keys)} protein(s) could not be re-read from its raw files "
                    f"({_tree_path(self.raw_dir / old_id, self.scope.sample_dir)}): {type(exc).__name__}: {exc}. The "
                    f"chunk and its raw files are kept and the next run reads them again; remove that directory to run "
                    f"{self.annotator.tool} again on its proteins"
                )
            else:
                chunks[chunk_id] = reread
                chunks_reread += 1
                proteins_reread += len(keys)
            covered.update(keys)

        missing = [key for key in self.scope.proteins if key not in covered]
        size = max(1, int(self.annotator.chunk_size))
        to_run = [tuple(missing[i : i + size]) for i in range(0, len(missing), size)]
        per_chunk = max(1, min(cpus, self.annotator.cpus_per_chunk or cpus))
        workers = max(1, min(len(to_run), cpus // per_chunk))
        chunk_context = replace(self.context, cpus=per_chunk)
        protein_chunks_run = 0

        bgc_chunk: _Chunk | None = None
        fingerprint = _bgc_fingerprint(self.scope.bgcs)
        if self.annotator.bgc_rows:
            bgc_chunk = _read_chunk(self.cache_dir / f"{BGC_CHUNK}.json", cache_key)
            # BGC rows are never re-read (no annotator with a reading key writes them yet): another reading runs them again
            if bgc_chunk is None or bgc_chunk.fingerprint != fingerprint or bgc_chunk.reading_key != reading_key:
                _remove(self.cache_dir / f"{BGC_CHUNK}.json")
                bgc_chunk = None
        else:
            _remove(self.cache_dir / f"{BGC_CHUNK}.json")
        self._prune_raw(set(chunks) | kept_raw | ({BGC_CHUNK} if bgc_chunk is not None else set()))

        if to_run:
            self.context.log(
                f"{self.name}: {len(missing)} of {len(self.scope.proteins)} protein(s) to search in {len(to_run)} chunk(s) "
                f"({workers} at a time, {per_chunk} CPU(s) each); {reused} chunk(s) reused from the cache"
                + (f", {chunks_reread} re-read from their raw files" if chunks_reread else "")
            )
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(self._run_chunk, keys, cache_key, chunk_context, digests, reading_key): keys for keys in to_run
            }
            for future in as_completed(futures):
                keys = futures[future]
                try:
                    chunk_id, chunk = future.result()
                except Exception as exc:  # recorded: the chunk left no cache entry (its files, if any, are kept apart: T761) and the next run retries it
                    errors.append(f"a chunk of {len(keys)} protein(s) failed: {_failure_words(exc)}")
                else:
                    chunks[chunk_id] = chunk
                    protein_chunks_run += 1
        bgc_run = False
        if self.annotator.bgc_rows and bgc_chunk is None and not errors:
            try:
                bgc_chunk = self._run_bgc_chunk(cache_key, fingerprint, reading_key)
                bgc_run = True
            except Exception as exc:  # recorded as for a protein chunk
                errors.append(f"the BGC rows failed: {_failure_words(exc)}")

        cache: dict[str, Any] = {
            "cache_key": cache_key,
            "chunks_run": protein_chunks_run + (1 if bgc_run else 0),
            "chunks_reused": reused + (1 if bgc_chunk is not None and not bgc_run else 0),
            "proteins_searched_now": len(missing),
            "proteins_from_cache": len(self.scope.proteins) - len(missing),
        }
        if reading_key is not None:  # only for an annotator with a reading key: the others' records are as before
            cache.update(reading_key=reading_key, chunks_reread=chunks_reread, proteins_reread=proteins_reread)
        if not any(stale[old_id].key == legacy_key for old_id in kept_raw):
            # A cache stored before the reading key that could not be re-read keeps its manifest: it is what shows the
            # next run that the cache's tool run is that run's (_legacy_key), so it is read again, never run again.
            self._write_manifest(description, cache_key, chunks, bgc_chunk, reading_key)
        if errors:
            reason = (
                f"{len(errors)} chunk(s) failed and no evidence table was written; the chunks that succeeded are kept "
                f"in the cache and the next run searches only the others. First failure: {errors[0]}"
            )
            return self._failed(description, reason, started, cache)
        try:
            chunks, ec_summary = self._ec_checked(chunks)
        except Exception as exc:  # recorded in the annotator's tool run; the cache is as it was (the stamps are never stored in it)
            return self._failed(description, f"its EC numbers could not be checked against ENZYME: {type(exc).__name__}: {exc}", started, cache)
        try:
            chunks, go_summary = self._go_checked(chunks)
        except Exception as exc:  # recorded in the annotator's tool run; the cache is as it was (the stamps are never stored in it)
            return self._failed(description, f"its GO terms could not be checked against the Gene Ontology: {type(exc).__name__}: {exc}", started, cache)
        try:
            gene_rows = self._expand(chunks)
            bgc_rows = self._expand_bgcs(bgc_chunk) if self.annotator.bgc_rows else None
        except ValueError as exc:  # a cache file that no longer validates: removed, searched again next run
            shutil.rmtree(self.cache_dir, ignore_errors=True)
            return self._failed(description, f"its cache held a row that breaks the contract and was removed: {exc}", started, cache)
        if self.annotator.derives_bgc_rows:
            # T480: BGC rows that are a function of the annotator's own gene rows are made again on every run, never cached.
            try:
                subjects = tuple(bgc.bgc_id for bgc in self.scope.bgcs)
                derived = self._checked(
                    self.annotator.derive_bgc_rows(self._rows_by_key(chunks), self.scope.bgcs, self.context), subjects, self._bgc_identity
                )
                bgc_rows = self._expand_bgcs(_Chunk(subjects, derived, None))
            except Exception as exc:  # recorded in the annotator's tool run, as a chunk's failure is
                return self._failed(description, f"its BGC rows could not be derived from its gene rows: {type(exc).__name__}: {exc}", started, cache)
        try:
            # The annotator's account of the run, now that every row is known (``Annotator.finish``): its notes, its
            # summary and its tool runs; the cache key was taken before any chunk.
            chunk_dirs = tuple(self.raw_dir / chunk_id for chunk_id in sorted(chunks))
            rows_by_key = self._rows_by_key(chunks)
            finished = self.annotator.finish(description, rows_by_key, replace(self.context, chunk_dirs=chunk_dirs))
            runs = self._tool_runs(finished, gene_rows, started)
            tables = self._tables(finished)
        except Exception as exc:  # recorded in the annotator's tool run, as a chunk's failure is
            return self._failed(description, f"its run could not be summarised: {type(exc).__name__}: {exc}", started, cache)
        notes, summary = finished.notes, dict(finished.summary) or None
        if ec_summary is not None:
            summary = {**(summary or {}), "ec_nomenclature": ec_summary}
        if go_summary is not None:
            summary = {**(summary or {}), "go_hygiene": go_summary}
        if notes:
            self.context.log(f"{self.name}: {len(notes)} note(s): " + " | ".join(notes[:5]))
        return _Outcome(runs, gene_rows, bgc_rows, cache, notes, summary, tables=tables, rows_by_key=rows_by_key)

    def _ec_checked(self, chunks: Mapping[str, _Chunk]) -> tuple[dict[str, _Chunk], dict[str, Any] | None]:
        """``chunks`` with the EC numbers of the annotator's rows checked against the pinned ENZYME release (T489:
        ``Annotator.ec_fields``), and the account of the check for the annotator's summary (``None``: the annotator carries no EC,
        or no row of this run names one). The check is a function of the row and the release, made each time the rows are
        assembled, cached chunks included: the cache holds what the tool said and is never rewritten, so a new release or a new
        reading of the ECs costs no tool run. A missing installation is an error naming ``funsuite setup --tools enzyme`` (the
        pre-flight verifies it before any work)."""
        fields = self.annotator.ec_fields
        if not fields:
            return dict(chunks), None
        nomenclature: ec_nomenclature.Nomenclature | None = None
        checks: list[ec_nomenclature.EcCheck] = []
        rows_with_ec = 0
        stamped: dict[str, _Chunk] = {}
        for chunk_id, chunk in chunks.items():
            rows: dict[str, list[dict[str, Any]]] = {}
            for key, key_rows in chunk.rows.items():
                kept: list[dict[str, Any]] = []
                for row in key_rows:
                    places = fields.get(str(row.get("feature_type")))
                    if places is not None and ec_nomenclature.row_ecs(row, places):
                        if nomenclature is None:
                            nomenclature = ec_nomenclature.open_installed()
                        row, row_checks = ec_nomenclature.stamp_row(row, places, nomenclature)
                        checks.extend(row_checks)
                        rows_with_ec += 1
                    kept.append(row)
                rows[key] = kept
            stamped[chunk_id] = replace(chunk, rows=rows)
        if nomenclature is None:
            return stamped, None
        return stamped, ec_nomenclature.check_summary(nomenclature, rows_with_ec, checks)

    def _go_checked(self, chunks: Mapping[str, _Chunk]) -> tuple[dict[str, _Chunk], dict[str, Any] | None]:
        """``chunks`` with the GO terms of the annotator's rows checked against the pinned Gene Ontology release and tagged by
        the over-propagation rules (T483: ``Annotator.go_terms``), and the account of the check for the annotator's summary
        (``None``: the annotator carries no GO term, or no row of this run is one). Like the EC check, a function of the row and
        the release made each time the rows are assembled, cached chunks included: the cache holds what the tool said and is
        never rewritten, so a new release, new rules or a new threshold cost no tool run. A missing installation is an error
        naming ``funsuite setup --tools go`` (the pre-flight verifies it before any work)."""
        types = self.annotator.go_terms
        if not types:
            return dict(chunks), None
        max_terms = int(TOOL_DEFAULTS["bgc_annotate"]["go_bulk_transfer_max_terms"]) if self.annotator.go_bulk_transfer else None
        opened: tuple[go_ontology.GoOntology, go_ontology.GoRules] | None = None
        results: list[go_ontology.StampedRow] = []
        bulk_proteins = 0
        stamped: dict[str, _Chunk] = {}
        for chunk_id, chunk in chunks.items():
            rows: dict[str, list[dict[str, Any]]] = {}
            for key, key_rows in chunk.rows.items():
                if not any(row.get("feature_type") in types for row in key_rows):
                    rows[key] = key_rows
                    continue
                if opened is None:
                    ontology, rules = go_ontology.open_installed(), go_ontology.load_rules()
                    problems = go_ontology.rules_problems(ontology, rules)
                    if problems:
                        raise go_ontology.GoFormatError("the over-propagation rules do not fit the installed release: " + "; ".join(problems))
                    opened = (ontology, rules)
                new_rows, checks, bulk_count = go_ontology.stamp_rows(key_rows, types, *opened, bulk_max_terms=max_terms)
                results.extend(checks)
                if max_terms is not None and bulk_count is not None and bulk_count > max_terms:
                    bulk_proteins += 1
                rows[key] = new_rows
            stamped[chunk_id] = replace(chunk, rows=rows)
        if opened is None:
            return stamped, None
        return stamped, go_ontology.stamp_summary(*opened, len(results), results, bulk_proteins, max_terms)

    def _tables(self, description: AnnotatorDescription) -> dict[str, str]:
        """The derived tables of a finished run, checked: each is named ``<annotator>.<table>.tsv`` and is text whose
        lines end with a line break."""
        tables: dict[str, str] = {}
        for name, text in sorted(description.tables.items()):
            if not re.fullmatch(rf"{re.escape(self.name)}\.[A-Za-z0-9_.-]+\.tsv", name) or ".." in name:
                raise ValueError(f"{self.name} names a derived table {name!r}, not {self.name}.<table>.tsv")
            if not isinstance(text, str) or (text and not text.endswith("\n")):
                raise ValueError(f"{self.name}'s derived table {name} is not text ending with a line break")
            tables[name] = text
        return tables

    def _rows_by_key(self, chunks: Mapping[str, _Chunk]) -> dict[str, list[dict[str, Any]]]:
        """The rows of every protein of the scope by sequence key, as the chunks hold them (``[]``: searched, no row)."""
        rows: dict[str, list[dict[str, Any]]] = {}
        for chunk in chunks.values():
            for key in chunk.subjects:
                if key in self.scope.proteins:
                    rows[key] = [dict(row) for row in chunk.rows.get(key) or []]
        return {key: rows.get(key, []) for key in self.scope.proteins}

    def _tool_runs(
        self, description: AnnotatorDescription, gene_rows: Sequence[AnnotationEvidence], started: float
    ) -> list[AnnotationToolRun]:
        """The tool runs of an annotator that is done: one under its ``tool`` (the description's versions), or one per
        tool it names (``tool_runs``), each counting the proteins with a row of that tool and ``not_requested`` with its
        reason when the tool did not run in this sample (spec §3.4, data dictionary §8.F)."""
        elapsed = round(time.monotonic() - started, 3)
        if not description.tool_runs:
            return [
                AnnotationToolRun(
                    annotator=self.name,
                    tool=self.annotator.tool,
                    tool_version=description.recorded_version,
                    version_source=description.version_source,
                    databases=list(description.databases),
                    command=list(description.command),
                    inputs=list(description.inputs),
                    keys_searched=len(self.scope.proteins),
                    keys_with_rows=len({row.seq_key for row in gene_rows}),
                    wall_time_s=elapsed,
                    status="done",
                )
            ]
        tools = [entry.tool for entry in description.tool_runs]
        if len(tools) != len(set(tools)):
            raise ValueError(f"{self.name} names a tool twice in its tool runs: {', '.join(tools)}")
        foreign = sorted({row.tool for row in gene_rows} - set(tools))
        if foreign:
            raise ValueError(f"{self.name} wrote rows of {', '.join(foreign)}, which none of its tool runs names")
        runs = []
        for entry in description.tool_runs:
            if entry.not_run_reason:
                rowed = sorted({row.locus_tag or "" for row in gene_rows if row.tool == entry.tool})
                if rowed:
                    raise ValueError(f"{self.name}: {entry.tool} did not run, yet {len(rowed)} gene(s) have its rows")
                runs.append(self._not_run(entry))
                continue
            runs.append(
                AnnotationToolRun(
                    annotator=self.name,
                    tool=entry.tool,
                    tool_version=entry.tool_version,
                    version_source=entry.version_source,
                    databases=list(entry.databases),
                    command=list(entry.command),
                    inputs=list(entry.inputs),
                    keys_searched=len(self.scope.proteins),
                    keys_with_rows=len({row.seq_key for row in gene_rows if row.tool == entry.tool}),
                    wall_time_s=entry.wall_time_s,
                    status="done",
                )
            )
        return runs

    def _not_run(self, entry: ToolRunDescription) -> AnnotationToolRun:
        """A tool of the annotator that did not run in this sample (``not_requested``, with its reason)."""
        return AnnotationToolRun(
            annotator=self.name,
            tool=entry.tool,
            tool_version=entry.tool_version if entry.version_source else None,
            version_source=entry.version_source if entry.tool_version else None,
            databases=list(entry.databases),
            inputs=list(entry.inputs),
            status="not_requested",
            reason=entry.not_run_reason,
        )

    def _expand(self, chunks: Mapping[str, _Chunk]) -> list[AnnotationEvidence]:
        """One row per feature and per locus tag that carries the protein's key (spec §1.5, §3.1)."""
        rows_by_key: dict[str, list[dict[str, Any]]] = {}
        for chunk in chunks.values():
            for key in chunk.subjects:
                rows_by_key[key] = list(chunk.rows.get(key) or [])
        rows: list[AnnotationEvidence] = []
        for key, protein in self.scope.proteins.items():
            for tag in protein.locus_tags:
                gene = self.scope.genes[tag]
                identity = {
                    "locus_tag": tag,
                    "protein_id": gene.protein_id,
                    "bgc_ids": list(gene.bgc_ids),
                    "seq_key": key,
                    "annotator": self.name,
                }
                rows.extend(AnnotationEvidence.create(**row, **identity) for row in rows_by_key.get(key, []))
        return rows

    def _expand_bgcs(self, chunk: _Chunk | None) -> list[AnnotationEvidence]:
        if chunk is None:
            return []
        return [
            AnnotationEvidence.create(**row, **self._bgc_identity(bgc.bgc_id))
            for bgc in self.scope.bgcs
            for row in chunk.rows.get(bgc.bgc_id) or []
        ]

    def _write_manifest(
        self,
        description: AnnotatorDescription,
        cache_key: str,
        chunks: Mapping[str, _Chunk],
        bgc_chunk: _Chunk | None,
        reading_key: str | None = None,
    ) -> None:
        """``cache/<annotator>/manifest.json``: the versions, databases and parameters of the cache and its chunks, and,
        for an annotator with a reading key (T333), the reading parameters and their key (absent for the others, whose
        manifest is the one it always was)."""
        manifest: dict[str, Any] = {
            "annotator": self.name,
            "tool": self.annotator.tool,
            "cache_key": cache_key,
            "tool_version": description.tool_version,
            "version_source": description.version_source,
            "databases": [database.model_dump(mode="json") for database in description.databases],
            "parameters": json.loads(json.dumps(dict(description.parameters), default=str)),
            "chunks": {
                chunk_id: {
                    "proteins": len(chunk.subjects),
                    "proteins_with_rows": sum(1 for key in chunk.subjects if chunk.rows.get(key)),
                }
                for chunk_id, chunk in sorted(chunks.items())
            },
            "bgc_chunk": None
            if bgc_chunk is None
            else {"bgcs": len(bgc_chunk.subjects), "bgcs_with_rows": sum(1 for b in bgc_chunk.subjects if bgc_chunk.rows.get(b))},
        }
        if reading_key is not None:
            manifest["reading_key"] = reading_key
            manifest["reading_parameters"] = json.loads(json.dumps(dict(description.reading_parameters), default=str))
        _write_json_atomic(self.cache_dir / "manifest.json", manifest)

    def _failed(
        self, description: AnnotatorDescription | None, reason: str, started: float, cache: dict[str, Any]
    ) -> _Outcome:
        """A failed run: one ``failed`` tool run, or, for an annotator that names its tools, one per tool that was to
        run (a tool that did not run in this sample stays ``not_requested`` with its reason). With no tool that was to
        run, or a tool named twice, the one ``failed`` run is the annotator's own ``tool``."""
        self.context.log(f"{self.name} failed: {reason}")
        elapsed = round(time.monotonic() - started, 3)
        entries = list(description.tool_runs) if description else []
        to_run = [entry for entry in entries if not entry.not_run_reason]
        if not to_run or len({entry.tool for entry in entries}) != len(entries):
            run = AnnotationToolRun(
                annotator=self.name,
                tool=self.annotator.tool,
                tool_version=description.recorded_version if description else None,
                version_source=description.version_source if description else None,
                databases=list(description.databases) if description else [],
                command=list(description.command) if description else [],
                inputs=list(description.inputs) if description else [],
                wall_time_s=elapsed,
                status="failed",
                reason=reason,
            )
            return _Outcome([run], [], None, cache, failure=reason)
        runs = [
            self._not_run(entry)
            if entry.not_run_reason
            else AnnotationToolRun(
                annotator=self.name,
                tool=entry.tool,
                tool_version=entry.tool_version,
                version_source=entry.version_source,
                databases=list(entry.databases),
                command=list(entry.command),
                inputs=list(entry.inputs),
                wall_time_s=elapsed,
                status="failed",
                reason=reason,
            )
            for entry in entries
        ]
        return _Outcome(runs, [], None, cache, failure=reason)


# --------------------------------------------------------------------------- the step


def replace_run_failed(run: AnnotationToolRun, reason: str) -> AnnotationToolRun:
    """``run`` as ``failed`` with ``reason`` (a ``done`` tool run of an annotator whose run then failed)."""
    if run.status != "done":
        return run
    return run.model_copy(update={"status": "failed", "reason": reason})


def _write_table(path: Path, rows: Sequence[AnnotationEvidence], columns: Sequence[str]) -> None:
    """An evidence table (spec §3.1, §3.2): the header, then the rows in the order of §2.6 (the evidence id breaks a
    tie), so a re-run on the same inputs writes the same bytes."""
    ordered = sorted(rows, key=lambda row: (row.sort_key(), row.evidence_id))
    lines = ["\t".join(columns), *("\t".join(row.tsv_values()) for row in ordered)]
    _write_text_atomic(path, "\n".join(lines) + "\n")


def run_bgc_annotate(
    scope: AnnotationScope,
    output_json: Path,
    annotators: Sequence[Annotator],
    *,
    cpus: int,
    timeout_min: float | None = None,
    log: Callable[[str], None] | None = None,
    annotator_options: Mapping[str, Mapping[str, Any]] | None = None,
    host_context: str = DEFAULT_HOST_CONTEXT,
    reference_holdout: HoldoutRequest | None = None,
) -> BgcAnnotateReport:
    """Run ``annotators`` on ``scope`` and write the step's outputs beside ``output_json`` (``bgc_annotate.json``).

    ``annotator_options`` are the options asked of an annotator by name (T594: ``{"eggnog_mapper": {"sensitive": True}}``), handed to
    it as ``AnnotatorContext.options``; an annotator that reads one puts what changes its rows in its cache key. ``host_context`` (T677
    D2, decision 79: ``plant`` | ``animal`` | ``both`` | ``unknown``, :mod:`funsuite_bgc_np.host_context`) is the sample-level input every
    annotator is handed in those options, under ``host_context``; it is validated before anything runs and recorded in
    ``metadata.host_context``. The runner itself gates nothing on it: an annotator of the virulence track reads it
    (:func:`~funsuite_bgc_np.host_context.host_context_of`) and records itself ``not_requested`` when its positive class needs a host.
    ``reference_holdout`` (T441 part (a), :class:`~funsuite_bgc_np.bgc_annotate.reference_holdout.HoldoutRequest`: ``--holdout`` and
    ``--exclude-reference-taxon``) is handed to every annotator under ``AnnotatorContext.options["reference_holdout"]`` when it asks for one, and
    ``None`` or the default request is production: no key is added. ``reference_homology`` leaves the hits out when it reads its kept tables (its
    reading key) and ``curated_match`` follows the mode; the request is recorded in ``metadata.reference_holdout`` whatever it is.

    Each annotator runs as the module says (cache, chunks, ``cpus`` CPUs in all); one that fails is a ``failed``
    tool run and writes no table, the others go on. A built annotator not in ``annotators`` is a ``not_requested``
    tool run. The evidence directory holds the tables of this run only. The report validates against
    ``BgcAnnotateReport``: ``annotated`` when an annotator is done, else ``no_annotator_run``; it carries every gene and
    BGC summary of reconciliation (T279), which runs last on the rows of the annotators that finished, with its own tool
    run; a reconciliation that fails is a ``failed`` tool run, a warning and no summary. ``timeout_min`` bounds the whole
    step (``timeouts.bgc_annotate``).
    """
    host_context = check_host_context(host_context)  # before anything is written: a typo is a usage error, never a silent "unknown"
    reference_holdout = reference_holdout or HoldoutRequest()
    output_json = Path(output_json).expanduser().resolve()
    output_dir = output_json.parent
    output_dir.mkdir(parents=True, exist_ok=True)
    lock = threading.Lock()

    def say(line: str) -> None:
        if log is not None:
            with lock:
                log(line)

    problem = every_gene_limit_problem(scope, timeout_min)
    if problem:
        raise ValueError(problem)  # before the first annotator, not hours into the run
    # A genome annotated over every gene (10,000 to 14,000 genes) is hours to days of InterProScan and the other annotators: a caller that names no limit gets that of a
    # whole-genome InterProScan run (a hang guard, never an estimate), and the log says so before the first annotator.
    limit = TimeLimit.start(
        BGC_ANNOTATE, EVERY_GENE_TIMEOUT_MIN if scope.over_every_gene and timeout_min is None else timeout_min, tool=f"BGC Annotate of {scope.sample_id}"
    )
    if scope.over_every_gene:
        say(f"BGC Annotate over every gene of the genome: {len(scope.genes)} gene(s), {len(scope.proteins)} distinct protein(s); time limit {limit.minutes:g} min (--timeout-min)")
    context = AnnotatorContext(
        sample_id=scope.sample_id,
        sample_dir=scope.sample_dir,
        consolidated_report=scope.consolidated_report,
        cpus=cpus,
        limit=limit,
        log=say,
        proteins=scope.proteins,
        bgcs=scope.bgcs,
        step_dir=output_dir,
        sample_taxon=scope.sample_taxon,
        input_from_step=scope.input_from_step,
        gene_prediction_flags={tag: gene.gene_prediction_flags for tag, gene in scope.genes.items()},
    )
    order = {name: index for index, name in enumerate(vocabulary().annotators)}
    # The runs the annotators of this step run made for the ones after them (T316), by name, and the rows of the ones a
    # later annotator reads (T278, ``Annotator.reads_rows``), by annotator and sequence key.
    made: dict[str, Path] = {}
    read_rows = {name for annotator in annotators for name in annotator.reads_rows}
    read_bgc_rows = {name for annotator in annotators for name in annotator.reads_bgc_rows}  # T600
    finished_rows: dict[str, Mapping[str, list[dict[str, Any]]]] = {}
    finished_bgc_rows: dict[str, dict[str, list[AnnotationEvidence]]] = {}
    finished_summaries: dict[str, Mapping[str, Any]] = {}
    runs: list[AnnotationToolRun] = []
    warnings: list[AnnotationWarning] = []
    caches: dict[str, Any] = {}
    summaries: dict[str, Any] = {}
    tables: set[Path] = set()
    derived: set[Path] = set()
    # What reconciliation reads (T279): the gene rows of every annotator that finished, by sequence key (one row per
    # evidence id: the rows of a key at several locus tags are one fact), and the BGC rows by annotator.
    rows_by_key: dict[str, dict[str, AnnotationEvidence]] = {}
    bgc_rows_by_annotator: dict[str, list[AnnotationEvidence]] = {}
    bgc_searchers: set[str] = set()
    completed: list[tuple[Annotator, _Outcome]] = []
    evidence_dir = output_dir / EVIDENCE_DIR_NAME
    tables_dir = output_dir / TABLES_DIR_NAME
    for annotator in sorted(annotators, key=lambda a: order[a.name]):
        product = output_dir / annotator.provides_run if annotator.provides_run else None
        if product is not None:
            _remove(product)  # a run left by an earlier step run is never read
        handed = {name: finished_rows[name] for name in annotator.reads_rows if name in finished_rows}
        handed_bgc = {name: finished_bgc_rows[name] for name in annotator.reads_bgc_rows if name in finished_bgc_rows}
        handed_summaries = {name: finished_summaries[name] for name in annotator.reads_bgc_rows if name in finished_summaries}
        asked = {**dict((annotator_options or {}).get(annotator.name) or {}), HOST_CONTEXT_OPTION: host_context}
        if reference_holdout.active:
            asked[REFERENCE_HOLDOUT_OPTION] = reference_holdout
        outcome = _AnnotatorRun(
            annotator, scope, output_dir, replace(context, runs=dict(made), rows=handed, bgc_rows=handed_bgc, summaries=handed_summaries, options=asked)
        ).run(cpus)
        if outcome.failure is None and product is not None:
            if product.is_dir():
                made[str(annotator.provides_run)] = product
            else:
                outcome.failure = f"{annotator.name} finished without writing its {annotator.provides_run} run ({product})"
                outcome.runs = [replace_run_failed(run, outcome.failure) for run in outcome.runs]
        runs.extend(outcome.runs)
        caches[annotator.name] = outcome.cache
        warnings.extend(AnnotationWarning(annotator=annotator.name, message=note) for note in outcome.notes)
        if outcome.summary:
            summaries[annotator.name] = json.loads(json.dumps(outcome.summary, default=str))
        if outcome.failure is not None:
            warnings.append(AnnotationWarning(annotator=annotator.name, message=outcome.failure))
            continue
        if annotator.name in read_rows:
            finished_rows[annotator.name] = outcome.rows_by_key
        if annotator.name in read_bgc_rows:
            grouped: dict[str, list[AnnotationEvidence]] = {}
            for row in outcome.bgc_rows or []:
                grouped.setdefault(str(row.bgc_id), []).append(row)
            finished_bgc_rows[annotator.name] = grouped
            finished_summaries[annotator.name] = dict(outcome.summary or {})
        for row in outcome.gene_rows:
            rows_by_key.setdefault(str(row.seq_key), {}).setdefault(row.evidence_id, row)
        if outcome.bgc_rows is not None:
            bgc_rows_by_annotator[annotator.name] = list(outcome.bgc_rows)
            bgc_searchers.add(annotator.name)
        completed.append((annotator, outcome))
    # T493: the KEGG ortholog rows get their specificity and support qualifiers once every annotator is done (a row of one
    # annotator is supported by a row of another), before any table is written; the evidence ids do not hash qualifiers.
    _stamp_ko_evidence(completed, runs, say)
    # T605: the ref_hit rows that are a pair of an S1 or S2 curated match get the syntenic_ortholog qualifier, after every annotator is done (the match is made from the rows of two of them).
    _stamp_syntenic_evidence(completed, scope, say)
    # T535: the KnownClusterBlast rows of context_ingest get the taxon relation of the MIBiG entry they name, once curated_match (which holds the curated MIBiG table and the genome's taxon) is done
    # T731 item 4: under a hold-out, the rows of an excluded relation or taxon are then left out of the tables and of what reconciliation reads (the same rows curated_match did not read)
    held_out_kcb = _stamp_kcb_entry_taxa(completed, summaries, say, scope, reference_holdout)
    if held_out_kcb and KCB_SOURCE_ANNOTATOR in bgc_rows_by_annotator:
        bgc_rows_by_annotator[KCB_SOURCE_ANNOTATOR] = [row for row in bgc_rows_by_annotator[KCB_SOURCE_ANNOTATOR] if row.evidence_id not in held_out_kcb]
    for annotator, outcome in completed:
        table = evidence_dir / f"{annotator.name}.tsv"
        _write_table(table, outcome.gene_rows, GENE_EVIDENCE_COLUMNS)
        tables.add(table)
        if outcome.bgc_rows is not None:
            table = evidence_dir / f"{annotator.name}.bgc.tsv"
            _write_table(table, outcome.bgc_rows, BGC_EVIDENCE_COLUMNS)
            tables.add(table)
        for name, text in outcome.tables.items():
            _write_text_atomic(tables_dir / name, text)
            derived.add(tables_dir / name)
    for cls in ANNOTATORS.values():
        if cls.provides_run and str(cls.provides_run) not in made:
            _remove(output_dir / str(cls.provides_run))  # not made in this step run: nothing stale stays to be read
    ran = {annotator.name for annotator in annotators}
    for name in sorted(set(ANNOTATORS) - ran, key=order.__getitem__):
        runs.append(AnnotationToolRun(annotator=name, tool=ANNOTATORS[name].tool, status="not_requested", reason=not_requested_reason(name, scope.bgc_mining_tools)))
    runs.sort(key=lambda run: order[run.annotator])  # stable: an annotator's tool runs keep its own order
    if evidence_dir.is_dir():
        for stale in evidence_dir.iterdir():
            if stale not in tables:
                _remove(stale)
    if tables_dir.is_dir():
        for stale in tables_dir.iterdir():
            if stale not in derived:
                _remove(stale)

    done = any(run.status == "done" for run in runs)
    below_floor = below_floor_by_bgc(summaries.get("reference_homology", {}).get("mibig_entry_similarity"))
    funbgcs_summary = summaries.get("reference_homology", {}).get("funbgcs_entry_similarity")  # T598: the third source of the analogue
    reconciled = _reconcile(
        scope,
        runs,
        rows_by_key,
        bgc_rows_by_annotator,
        bgc_searchers,
        say,
        below_floor,
        funbgcs_floor_by_bgc(funbgcs_summary),
        funbgcs_rows_derived(funbgcs_summary),
        host_context,
    )
    runs.append(reconciled.run)
    if reconciled.warning:
        warnings.append(AnnotationWarning(annotator=RECONCILE_ANNOTATOR, message=reconciled.warning))
    result = reconciled.result
    report = BgcAnnotateReport(
        sample_id=scope.sample_id,
        created_at=datetime.now(timezone.utc).isoformat(),
        status="annotated" if done else "no_annotator_run",
        vocabulary_version=vocabulary().version,
        reconciliation_version=result.version if result else None,
        tool_runs=runs,
        genes=result.genes if result else [],
        bgcs=result.bgcs if result else [],
        bgc_annotate_warnings=warnings,
        metadata={
            "consolidated_report": _tree_path(scope.consolidated_report, scope.sample_dir),
            "annotators": [annotator.name for annotator in sorted(annotators, key=lambda a: order[a.name])],
            "cpus": cpus,
            # T677 D2: the host the run was told about (`unknown`: nothing declared, so an annotator whose positive class needs a host records why it did not run)
            HOST_CONTEXT_OPTION: host_context,
            # T441 (a): the hold-out of the reference databases the run was asked for (`none` and no taxon: production, the mode of every web job)
            REFERENCE_HOLDOUT_OPTION: reference_holdout.asked(),
            "scope": scope.description(),
            "cache": caches,
            "annotator_summaries": summaries,
            "reconciliation": result.summary if result else {"status": "failed", "reason": reconciled.warning},
            **provenance.step_record(BGC_ANNOTATE),  # T651: the code that wrote this report; T745: and what its pre-flight verified
        },
    )
    report = _export(report, scope, output_dir / EXPORTS_DIR_NAME, say)
    # The step's status level (T452): complete, degraded or failed, from the tool runs and exports recorded above.
    report = report.model_copy(update={"step_status": annotate_status(report)})
    _write_text_atomic(output_json, report.model_dump_json(indent=2) + "\n")
    return report


def _stamp_ko_evidence(
    completed: Sequence[tuple[Annotator, _Outcome]], runs: Sequence[AnnotationToolRun], say: Callable[[str], None]
) -> None:
    """Write ``ko_specificity`` and, on the rows that are checked, ``ko_support`` on the ``kegg_ko`` rows of the annotators that
    finished (T493, :func:`.ko_evidence.stamp_qualifiers`): in place, on the rows that are about to be written, never in an
    annotator's cache. Reconciliation computes the same facts from the same rows, so a stamp that fails (a resource that breaks
    its rules) leaves the tables as the annotators wrote them and reconciliation reports the failure itself."""
    try:
        resources_ = load_reconcile_resources()
        assert resources_.ko_rule is not None and resources_.ko_specificity is not None
        rule = resources_.ko_rule
        # the KO rows, and the support annotator's candidate rows they are checked against (a candidate is stamped with nothing)
        kinds = {rule.feature_type, rule.candidate_feature_type}
        rows = [row for _annotator, outcome in completed for row in outcome.gene_rows if row.feature_type in kinds]
        if not any(row.feature_type == rule.feature_type for row in rows):
            return
        tools_done = {run.annotator for run in runs if run.status == "done"}
        summary = ko_ev.stamp_qualifiers(
            rows,
            rule,
            resources_.ko_specificity,
            min_ratio=float(TOOL_DEFAULTS["bgc_annotate"][rule.min_ratio_key]),
            support_ran=rule.support_annotator in tools_done,
        )
    except Exception as exc:  # the stamps are an account of the rows, not the rows: never fail the step on them
        say(f"KO evidence qualifiers not written: {type(exc).__name__}: {exc}")
        return
    say(summary.line())


def _stamp_syntenic_evidence(completed: Sequence[tuple[Annotator, _Outcome]], scope: AnnotationScope, say: Callable[[str], None]) -> None:
    """Write ``syntenic_ortholog`` on the ``ref_hit`` rows of ``reference_homology`` that are a pair of an S1 or S2 curated match (T605, :func:`.syntenic_ortholog.stamp_rows`): in
    place, on the rows that are about to be written, never in an annotator's cache. Nothing is written when ``curated_match`` or ``reference_homology`` did not finish in this run.
    Reconciliation reads the pairs from the same BGC-level rows, so a stamp that fails leaves the tables as the annotators wrote them and changes no name or role."""
    by_name = {annotator.name: outcome for annotator, outcome in completed}
    curated, references = by_name.get(CURATED_MATCH_NAME), by_name.get("reference_homology")
    if curated is None or references is None or curated.bgc_rows is None or references.bgc_rows is None:
        return
    try:
        floor = float(TOOL_DEFAULTS["bgc_annotate"]["syntenic_min_pair_identity"])
        by_bgc: dict[str, list[AnnotationEvidence]] = {}
        for row in [*curated.bgc_rows, *references.bgc_rows]:
            by_bgc.setdefault(str(row.bgc_id), []).append(row)
        pairs_by_key: dict[str, list[Any]] = {}
        pairs = 0
        for bgc in scope.bgcs:
            for pair in syntenic_genes(by_bgc.get(bgc.bgc_id, ()), bgc.bgc_id, min_identity=floor):
                gene = scope.genes.get(pair.locus_tag)
                if gene is not None and gene.seq_key is not None:
                    pairs_by_key.setdefault(gene.seq_key, []).append(pair)
                    pairs += 1
        stamped = stamp_syntenic_rows(references.gene_rows, pairs_by_key)
    except Exception as exc:  # the stamp is an account of the rows, not the rows: never fail the step on it
        say(f"syntenic_ortholog qualifiers not written: {type(exc).__name__}: {exc}")
        return
    if pairs:
        say(f"syntenic_ortholog: {pairs} pair(s) of S1 and S2 curated matches, {stamped} ref_hit row(s) stamped")


def _stamp_kcb_entry_taxa(
    completed: Sequence[tuple[Annotator, _Outcome]],
    summaries: dict[str, Any],
    say: Callable[[str], None],
    scope: AnnotationScope | None = None,
    reference_holdout: HoldoutRequest | None = None,
) -> frozenset[str]:
    """Write the taxon relation of the MIBiG entry on the KnownClusterBlast rows (``mibig_hit``) of ``context_ingest`` (T535 item 2, :mod:`.kcb_entry_taxon`): in place, on the rows that are about
    to be written, never in an annotator's cache. ``curated_match`` makes it (it holds the curated MIBiG table and the genome's taxon); a run without it leaves the rows as they were. Reconciliation
    reads the qualifiers from the same rows when it chooses the BGC's analogue, so a stamp that fails leaves the analogue's relation "not recorded" and the step's summary says why.
    ``context_ingest``'s summary records what was done (``mibig_hit_taxon_relation``). The genome's own record ids (T731 item 3) are the scaffolds of the scope's BGCs: a hit to an entry curated
    on one of them is the genome's own cluster (``R0``, ``same_locus_record``).

    **The hold-out (T731 item 4, board decision 83).** When the run asked for one, the rows of an excluded relation or taxon are then removed from ``context_ingest``'s rows (in place), by the rule of
    :mod:`.reference_holdout` through ``curated_match``'s filter, and the summary records it (``mibig_hit_holdout``: the request, the tally, the BGCs left with no row, what is not held out). The result is the
    evidence ids removed (empty in production), which the caller takes out of the rows reconciliation reads. A hold-out that could not be applied is recorded as not applied, with the reason, and the rows stay."""
    by_name = {annotator.name: (annotator, outcome) for annotator, outcome in completed}
    ingest = by_name.get(KCB_SOURCE_ANNOTATOR)
    if ingest is None or ingest[1].bgc_rows is None:
        return frozenset()
    curated = by_name.get(CURATED_MATCH_NAME)
    stamp = getattr(curated[0], "stamp_kcb_hit_taxa", None) if curated is not None else None
    genome_records = None if scope is None else sorted({bgc.scaffold for bgc in scope.bgcs if bgc.scaffold})
    if stamp is None:
        record = kcb_taxon_not_stamped(
            f"{CURATED_MATCH_NAME} did not finish in this step run: the taxon relation of a KnownClusterBlast hit's entry is made where the curated MIBiG table and the genome's taxon are "
            "held, so it is not recorded"
        )
    else:
        try:
            tally = stamp(ingest[1].bgc_rows, genome_records)
        except Exception as exc:  # the stamp is an account of the rows, not the rows: never fail the step on it
            say(f"taxon relation of the KnownClusterBlast hits not written: {type(exc).__name__}: {exc}")
            record = kcb_taxon_not_stamped(f"{type(exc).__name__}: {exc}")
        else:
            record = tally.record()
            if tally.rows:
                say(
                    f"KnownClusterBlast hits: {tally.rows} row(s) given the taxon relation of their MIBiG entry "
                    f"({', '.join(f'{code} {n}' for code, n in sorted(tally.by_relation.items()))}; {tally.non_independent} non-independent)"
                )
    summary = {**summaries.get(KCB_SOURCE_ANNOTATOR, {}), "mibig_hit_taxon_relation": record}
    removed: frozenset[str] = frozenset()
    if reference_holdout is not None and reference_holdout.active:
        holdout_record, removed = _hold_out_kcb_rows(ingest[1].bgc_rows, curated[0] if curated is not None else None, genome_records, say)
        summary["mibig_hit_holdout"] = holdout_record
    summaries[KCB_SOURCE_ANNOTATOR] = summary
    return removed


def _hold_out_kcb_rows(
    rows: list[AnnotationEvidence], curated: Annotator | None, genome_records: Sequence[str] | None, say: Callable[[str], None]
) -> tuple[dict[str, Any], frozenset[str]]:
    """``(the record of the KnownClusterBlast hold-out, the evidence ids removed)``; ``rows`` (``context_ingest``'s BGC rows) lose the removed ones in place (T731 item 4)."""
    hold = getattr(curated, "hold_out_kcb_rows", None)
    if hold is None:
        reason = (
            f"{CURATED_MATCH_NAME} did not finish in this step run: the taxon relation of a KnownClusterBlast hit's entry is made where the curated MIBiG table and the genome's taxon are held, "
            "so the hits could not be held out and stay as they were made"
        )
        say(f"HOLD-OUT NOT APPLIED to the KnownClusterBlast hits: {reason}")
        return kcb_not_applied(reason), frozenset()
    tally = HoldoutTally()
    try:
        kept = hold(rows, genome_records, tally)
    except Exception as exc:  # recorded, never silent: a benchmark that quotes a held-out MIBiG result must know the hits stayed
        reason = f"{type(exc).__name__}: {exc}"
        say(f"HOLD-OUT NOT APPLIED to the KnownClusterBlast hits: {reason}")
        return kcb_not_applied(reason), frozenset()
    kept_ids = {id(row) for row in kept}
    removed = frozenset(row.evidence_id for row in rows if id(row) not in kept_ids)
    before = {str(row.bgc_id) for row in rows if row.feature_type == "mibig_hit"}
    rows[:] = kept
    after = {str(row.bgc_id) for row in rows if row.feature_type == "mibig_hit"}
    record = curated.kcb_holdout_record(tally, len(before - after))  # type: ignore[union-attr]
    say(
        f"HOLD-OUT of the KnownClusterBlast hits: {tally.hits_removed} of {tally.hits_read} hit row(s) left out "
        f"({', '.join(f'{reason} {count}' for reason, count in tally.removed.items() if count) or 'none'}), {len(before - after)} BGC(s) left with no hit row, "
        f"{tally.kept_taxon_not_assessed} kept for want of a taxon; Chemical Structure's analog hit (BGC Mining's mibig_top_hit) is not held out"
    )
    return record, removed


def _export(
    report: BgcAnnotateReport, scope: AnnotationScope, exports_dir: Path, say: Callable[[str], None]
) -> BgcAnnotateReport:
    """Write the exports of ``report`` (T280, :func:`.export.write_annotation_exports`) and record them in its
    ``metadata.exports``: ``status`` ``written`` with the files, or ``not_written`` (no summary: reconciliation did not
    finish) or ``failed`` (the reason, also a warning of the step), and then no exports directory is left."""
    directory = _tree_path(exports_dir, scope.sample_dir)
    warnings = list(report.bgc_annotate_warnings)
    if report.reconciliation_version is None:
        _remove(exports_dir)
        exports: dict[str, Any] = {
            "status": "not_written",
            "dir": directory,
            "reason": "no gene or BGC summary to export: reconciliation did not finish",
        }
    else:
        try:
            exports = {"dir": directory, **write_annotation_exports(report, scope.consolidated_report, scope.genbank, exports_dir)}
        except Exception as exc:  # recorded and warned, as a failed annotator is; the summaries stand
            _remove(exports_dir)
            reason = f"exports not written: {type(exc).__name__}: {exc}"
            exports = {"status": "failed", "dir": directory, "reason": reason}
            warnings.append(AnnotationWarning(annotator=None, message=reason))
            say(reason)
    return report.model_copy(update={"metadata": {**report.metadata, "exports": exports}, "bgc_annotate_warnings": warnings})


def _ec_names(runs: Sequence[AnnotationToolRun], say: Callable[[str], None]) -> ec_nomenclature.Nomenclature | None:
    """The pinned ENZYME release that names the ECs of the EC consensus (P17, T474), when an annotator that carries ECs finished in
    this step run (the pre-flight verified the release before it ran); ``None`` otherwise, and the votes then carry no name. A
    release that cannot be read now is said and costs the names only, never the step."""
    done = {run.annotator for run in runs if run.status == "done"}
    if not any(ANNOTATORS[name].ec_fields for name in done if name in ANNOTATORS):
        return None
    try:
        return ec_nomenclature.open_installed()
    except ec_nomenclature.EnzymeError as exc:
        say(f"EC names not written: {exc}")
        return None


def _go_ontology(runs: Sequence[AnnotationToolRun], say: Callable[[str], None]) -> go_ontology.GoOntology | None:
    """The pinned Gene Ontology that P20's GO sign and its kinase check read (card T825), when an annotator that carries GO terms finished in this step run (the pre-flight verified the release
    before it ran); ``None`` otherwise, and reconciliation then does not assess that sign and says so. A release that cannot be read now is said and costs that sign only, never the step."""
    done = {run.annotator for run in runs if run.status == "done"}
    if not any(ANNOTATORS[name].go_terms for name in done if name in ANNOTATORS):
        return None
    try:
        return go_ontology.open_installed()
    except go_ontology.GoError as exc:
        say(f"The Gene Ontology is not read for the enzyme rule: {exc}")
        return None


@dataclass
class _Reconciled:
    """Reconciliation's account of a step run: its tool run, its result (``None`` when it failed) and the warning."""

    run: AnnotationToolRun
    result: ReconcileResult | None
    warning: str | None = None


def _go_terms(scope: AnnotationScope, runs: Sequence[AnnotationToolRun], rows_by_key: Mapping[str, Mapping[str, AnnotationEvidence]]) -> GoTermsRecord:
    """The record of ``metadata.reconciliation.go_terms`` (T792, ``bgc_annotate/go_summary.py``): the stamped ``go_term`` rows of the annotators that finished in this run, by gene, against the pinned
    Gene Ontology. **Not assessed, with its reason, when no annotator that carries GO terms finished** (``Annotator.go_terms``: a run that left them out or failed them says nothing of GO) **or the
    ontology cannot be read**; a run whose sources finished and found no term is assessed with no annotated gene. Each row is read once for every gene that carries its protein."""
    settings = GoSettings.from_defaults()
    kind: Literal["genome", "starship"] = "starship" if scope.input_from_step == STEP_0_INPUT else "genome"
    sources = sorted({run.annotator for run in runs if run.status == "done" and run.annotator in ANNOTATORS and ANNOTATORS[run.annotator].go_terms})
    if not sources:
        return not_assessed(kind, NO_SOURCE_REASON, settings)
    try:
        ontology = go_ontology.open_installed()
    except go_ontology.GoError as exc:  # the run's own GO check opened it already: this is a release that vanished or no longer reads
        return not_assessed(kind, f"the pinned Gene Ontology cannot be read: {exc}", settings, sources)
    rows_by_gene: dict[str, list[AnnotationEvidence]] = {}
    for key, rows in rows_by_key.items():
        go_rows = [row for row in rows.values() if row.feature_type == GO_TERM_FEATURE]
        protein = scope.proteins.get(key)
        if go_rows and protein is not None:
            for locus_tag in protein.locus_tags:
                rows_by_gene.setdefault(locus_tag, []).extend(go_rows)
    return build_go_terms(ontology, kind, sources, rows_by_gene, scope.genes.keys(), groups_of(kind, scope.bgcs), settings)


def _reconcile(
    scope: AnnotationScope,
    runs: Sequence[AnnotationToolRun],
    rows_by_key: Mapping[str, Mapping[str, AnnotationEvidence]],
    bgc_rows: Mapping[str, Sequence[AnnotationEvidence]],
    bgc_searchers: set[str],
    say: Callable[[str], None],
    mibig_below_floor: Mapping[str, int] | None = None,
    funbgcs_below_floor: Mapping[str, int] | None = None,
    funbgcs_derived: bool = False,
    host_context: str = DEFAULT_HOST_CONTEXT,
) -> _Reconciled:
    """Run reconciliation (spec §6, T279) on the rows of the annotators that finished and record its tool run
    (``annotation_reconcile``, ``tool`` ``funsuite``, the package's version, the three resources as its databases;
    ``keys_searched`` the proteins summarised, ``keys_with_rows`` those whose summary rests on at least one row). A
    failure (a resource that breaks its rules, a summary that breaks the contract) is a ``failed`` run with the reason
    and leaves the report without summaries; the annotators' tables stand."""
    started = time.monotonic()
    try:
        resources_ = load_reconcile_resources()
        result = reconcile(
            [
                ReconcileGene(
                    gene.locus_tag,
                    gene.protein_id,
                    gene.bgc_ids,
                    gene.seq_key,
                    gene.no_key_reason,
                    gene.gene_name,
                    gene.product,
                    len(scope.proteins[gene.seq_key].translation) if gene.seq_key in scope.proteins else None,
                    gene.strand,
                    gene.scaffold,
                    gene.start,
                    gene.end,
                )
                for gene in scope.genes.values()
            ],
            [BgcContext(bgc.bgc_id, bgc.locus_tags, scope.nearest_captains.get(bgc.bgc_id)) for bgc in scope.bgcs],
            {key: list(rows.values()) for key, rows in rows_by_key.items()},
            bgc_rows,
            runs,
            bgc_searchers=bgc_searchers,
            res=resources_,
            nomenclature=_ec_names(runs, say),
            mibig_below_floor=mibig_below_floor,
            funbgcs_below_floor=funbgcs_below_floor,
            funbgcs_derived=funbgcs_derived,
            step_0=scope.input_from_step == STEP_0_INPUT,  # T634: a starfish YR call is a captain on a Starship sequence, a candidate captain on a genome
            host_context=host_context,  # T686: the virulence axis copies it (host_track); it changes no role, class or level
            ontology=_go_ontology(runs, say),  # T825: P20's GO sign and kinase check
        )
        # T791: the names of the families the summaries cite, read from every row of the run and the PI's list of regulator families; derived on every run, never cached, and no gene or BGC summary changes
        from .tf import load_tf_list  # here, not at the top: importing an annotator's module registers it, and the registry's order is the run's (the package's __init__ imports them in order)

        result.summary[FAMILY_NAMES_SUMMARY_KEY] = build_family_names(
            result.genes,
            result.bgcs,
            (row for rows in rows_by_key.values() for row in rows.values()),
            {entry.id: entry.subclass_from for entry in resources_.classes if entry.subclass_from},
            load_tf_list(),
        ).model_dump(mode="json")
        # T792: the GO terms of the genes counted by GO slim and tested for over-representation; derived on every run, never cached; it informs nothing (no summary above reads it)
        result.summary[GO_TERMS_SUMMARY_KEY] = _go_terms(scope, runs, rows_by_key).model_dump(mode="json")
    except Exception as exc:  # recorded in reconciliation's tool run, as an annotator's failure is
        reason = f"reconciliation failed: {type(exc).__name__}: {exc}"
        say(reason)
        return _Reconciled(
            AnnotationToolRun(
                annotator=RECONCILE_ANNOTATOR,
                tool="funsuite",
                tool_version=FUNSUITE_VERSION,
                version_source="live",
                wall_time_s=round(time.monotonic() - started, 3),
                status="failed",
                reason=reason,
            ),
            None,
            reason,
        )
    by_level = result.summary["by_level"]
    say(
        f"{RECONCILE_ANNOTATOR}: {len(result.genes)} gene(s) and {len(result.bgcs)} BGC(s) summarised; levels "
        + ", ".join(f"{level} {count}" for level, count in by_level.items())
        + f"; {result.summary['p4']['note']}"
    )
    donors = result.summary["donor_independence"]  # T437, decision 56: both numbers are shown
    if donors["assessed"]:
        e1 = donors["e1"]
        say(
            f"{RECONCILE_ANNOTATOR}: E1 {e1['all_genes']} gene(s); of the {e1['assessed_genes']} assessed, {e1['without_same_strain_or_species_donors']} stay E1 "
            f"without hits to same-strain or same-species references ({e1['not_assessed_genes']} E1 gene(s) not assessed); {donors['genes_with_lower_level_without_donors']} "
            f"gene(s) have a lower level without them"
        )
    else:
        say(f"{RECONCILE_ANNOTATOR}: donor independence not assessed: {donors['reason']}")
    run = AnnotationToolRun(
        annotator=RECONCILE_ANNOTATOR,
        tool="funsuite",
        tool_version=FUNSUITE_VERSION,
        version_source="live",
        databases=resource_databases(resources_),
        keys_searched=result.keys_summarised,
        keys_with_rows=result.keys_with_evidence,
        wall_time_s=round(time.monotonic() - started, 3),
        status="done",
    )
    return _Reconciled(run, result)
