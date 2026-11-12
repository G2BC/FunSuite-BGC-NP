"""BGC-Merge-ETL Engine: Extract, Transform, Merge, and Load."""

from __future__ import annotations

import csv
import inspect
import os
import json
import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .. import provenance, toolchain
from ..base import NON_MINING_RESULT_DIRS, declared_directories, extract_sample_name
from ..bigscape import (
    BIGSCAPE_HASH_SEED,
    BIGSCAPE_NUMPY_SEED,
    CANDIDATES_LABEL,
    GCF_MIN_GENOMES,
    MIBIG_REFERENCE_SET,
    MIBIG_VERSION,
    annotate_raw_bgcs_with_bigscape,
    parse_bigscape_results,
    reference_family_members,
    run_bigscape,
    split_reference_edges,
    stage_predicted_bgcs,
    staged_record_stem,
)
from ..defaults import TOOL_DEFAULTS
from ..mibig_blast import (
    KCB_METHOD,
    KCB_MIN_PERC_IDENTITY,
    KCB_MIN_QUERY_HITS,
    KCB_MIN_SEQ_COVERAGE,
    MIN_QUERY_PROTEIN_LENGTH,
    annotate_raw_bgcs_with_mibig,
    describe_mibig_search,
    mibig_summary_paths,
)
from ..pipeline_steps import BGC_MINING
from ..reporting import PipelineReporter, TimeLimit
from ..results_layout import FOLDERS, TOOLS_DIR, ResultsLayout, write_input_record, write_path
from ..run_record import agreed_cpus, command_parameters, recorded_tool_methods
from .core_extent import core_extent_metadata
from .detector_support import gene_support_metadata
from .evidence_tier import evidence_tier_metadata, tier_summary
from ..step_status import mining_status
from .genome_io import (
    CLUSTERS_DIR,
    SEQUENCES_DIR,
    GeneModel,
    cds_phases,
    assembly_record_ids,
    export_cluster_genbanks,
    export_consolidated_genbank,
    export_sequence_genbanks,
    extract_taxonomic_metadata,
    gene_models_from_records,
    gff3_attribute_value,
    load_or_synthesize_genome_records,
    resolve_sample_genome_sources,
)
from .merger import CORE_GENE_KIND, TAILORING_GENE_KIND, ConsensusMerger, gene_kind_after_label
from .mibig_label import KNOWN_CLUSTER_EXPORT_FIELD, hit_known_cluster, mibig_label_rule_metadata
from .split import split_rule_metadata
from .corefinder_evidence import (
    COREFINDER_EVIDENCE_KEY,
    bgc_annotator_names,
    corefinder_evidence_record,
    evidence_only_bgc_ids,
    evidence_only_reason,
)
from .corefinder_windows import WINDOW_RULE, WINDOW_RULE_VERSION, SequenceWindow, window_cds_max
from ..single_source_model import flags_by_locus_tag
from ..starship import candidate_records as starship_candidate_records
from ..starship import component_records as starship_component_records
from .fbgm_evidence import (
    FBGM_EVIDENCE_KEY,
    evidence_note,
    fbgm_evidence_metadata,
    fbgm_evidence_only_enabled,
    set_aside_fbgm_calls,
)
from .whole_sequence import from_step_0, rule_record, whole_sequence_enabled
from .models import (
    BGC_ANNOTATION_EXPORT_FIELDS,
    BGC_CURATED_GFF3_FIELDS,
    BGC_RESISTANCE_GFF3_FIELDS,
    BGC_STARSHIP_GFF3_FIELDS,
    CAPTAIN_EXPORT_FIELDS,
    CORE_EXPORT_FIELDS,
    TIER_EXPORT_FIELDS,
    COREFINDER_WHOLE_SEQUENCE_SCOPE,
    COREFINDER_WINDOW_SCOPE,
    BigscapeMetadata,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    CorefinderSequenceRun,
    CorefinderWindow,
    GeneFeature,
    MibigBlastMetadata,
    StarfishCaptain,
    ToolEvidence,
    bgc_annotation_export_facts,
    captain_export_facts,
    core_export_facts,
    tier_export_facts,
    detector_tool_names,
    gene_annotation_export_facts,
    gene_annotation_note,
    gene_product_export_facts,
    gene_symbol_export_facts,
)
from .ontology import standardize_scaffold_name
from .parsers import (
    AntiSMASHParser,
    CASSISParser,
    CoreFinderParser,
    FBGMParser,
    FunBGCeXParser,
    ICSBGCParser,
    RawBGC,
    StarfishParser,
)

#: SO type of a BGC line in the GFF3 (T624, the user's decision of 2026-10-31: SO release 2026-08-07's SO:0002357); files written before wrote ``gene_cluster``, which is no SO term
BGC_GFF3_TYPE = "biosynthetic_gene_cluster"
#: the type older GFF3 files give a BGC line; a reader of an existing file accepts both
LEGACY_BGC_GFF3_TYPES = ("gene_cluster",)

logger = logging.getLogger(__name__)

def _warn(reporter: PipelineReporter | None, message: str, log_file: Path | None = None) -> None:
    """``message`` as a reporter warning, or on this module's logger when there is none (Snakemake)."""
    if reporter:
        reporter.warning(message, log_file=log_file)
    else:
        logger.warning(message)


#: What a consolidation calls each stage it runs when it reports it to the reporter as a tool
#: (``start_tool`` / ``complete_tool``, T153). ``JobPipelineReporter`` maps a name to the web
#: card of the same tool by what it contains, so the four (``mibig_blast``, ``bigscape``, ``consensus``,
#: ``corefinder``) turn ``running`` when that stage starts and ``completed``, with their own run time,
#: when it ends (the MIBiG search has its own card since T168, so a BGC Mining card reads ``running`` while
#: DIAMOND runs). A test keeps the names and the cards together.
STAGE_MIBIG = "MIBiG DIAMOND search (KnownClusterBlast scoring)"
STAGE_BIGSCAPE = "BiG-SCAPE Clustering"
STAGE_MERGE = "FunSuite consensus merge"
STAGE_COREFINDER = "CoreFinder"


class ConsolidationStages:
    """The stages of one consolidation (the MIBiG search, BiG-SCAPE, the consensus merge, CoreFinder)
    reported to ``reporter`` as its tools, in the order they run (T153).

    ``planned`` lists the stages the options and the candidates say will run, so the reporter's
    ``Tool i/n`` counts this consolidation's own stages; a stage that is planned and then does not run
    (BiG-SCAPE with nothing it can stage, CoreFinder with a reusable run) is simply never started.
    ``tools_before`` is how many tools of the same step already ran when this consolidation began
    (``discover_bgcs`` passes its mining tools, T168): the numbers continue after them
    (``Tool 1/1: ANTISMASH``, ``Tool 2/4: MIBiG DIAMOND search``, ...), so a ``funsuite bgc-mining`` run does
    not seem to start again at 1; ``0`` (``funsuite consolidate``, the Snakemake rule) numbers the
    consolidation's own stages from 1. Only the numbers change: no reporter is asked for anything new.
    Each stage is started right before its program runs and completed right after it succeeded:
    a failure ends the consolidation (BiG-SCAPE, MIBiG) or is recorded in ``metadata`` (CoreFinder)
    and is never reported as completed. With no reporter every call does nothing, as for the
    Snakemake path that has none of its own (its rule scripts reach this through ``funsuite
    consolidate``, whose reporter is a :class:`~funsuite_bgc_np.reporting.PipelineReporter`).
    """

    STEP = BGC_MINING

    def __init__(
        self, reporter: PipelineReporter | None, planned: Sequence[str] = (), tools_before: int = 0
    ) -> None:
        if tools_before < 0:
            raise ValueError(f"tools_before must be 0 or more, got {tools_before}")
        self.reporter = reporter
        self.planned = list(planned)
        self.tools_before = tools_before

    def _position(self, name: str) -> int:
        if name not in self.planned:
            self.planned.append(name)
        return self.tools_before + self.planned.index(name) + 1

    def _count(self) -> int:
        return self.tools_before + len(self.planned)

    def start(self, name: str) -> Path | None:
        """Report ``name`` as started; the path of its tool log (``None`` without a reporter)."""
        if self.reporter is None:
            return None
        return self.reporter.start_tool(self.STEP, self._position(name), self._count(), name)

    def complete(self, name: str) -> None:
        """Report ``name`` as completed: it ran and succeeded."""
        if self.reporter is not None:
            self.reporter.complete_tool(self.STEP, self._position(name), self._count(), name)


class CoreFinderSummaryError(ValueError):
    """A CoreFinder summary (JSON, TSV or ``*_annotations.pkl``) that exists and cannot be read (T114).

    The message names the file and what failed. :meth:`ConsolidationEngine.run_and_integrate_corefinder`
    records it as ``metadata.corefinder.status == "failed"``; it is never "CoreFinder annotated nothing".
    """


#: The columns :func:`~funsuite_bgc_np.corefinder.annotate_with_corefinder` writes to its TSV summary
#: and that integration reads.
_COREFINDER_TSV_COLUMNS = ("region", "locus_tag", "is_core", "is_tailoring")


def _read_corefinder_json(path: Path) -> tuple[dict[str, Any], str | None]:
    """``(regions, method)`` of a ``<sample>_corefinder_summary.json``; ``CoreFinderSummaryError`` if unreadable."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:  # json.JSONDecodeError and UnicodeDecodeError are ValueErrors
        raise CoreFinderSummaryError(f"CoreFinder summary {path} cannot be read: {exc}") from exc
    regions = data.get("regions") if isinstance(data, dict) else None
    if not isinstance(regions, dict):
        raise CoreFinderSummaryError(f"CoreFinder summary {path} cannot be read: it holds no 'regions' object")
    return regions, data.get("method")


def _read_corefinder_tsv(path: Path) -> dict[str, dict[str, Any]]:
    """The regions of a ``<sample>_corefinder_summary.tsv``; ``CoreFinderSummaryError`` if unreadable.

    An empty file, a header without the columns integration reads and a row with fewer or more
    columns than the header (a truncated write) are unreadable, not an empty summary.
    """
    regions: dict[str, dict[str, Any]] = {}
    try:
        with open(path, encoding="utf-8") as fh:
            reader = csv.DictReader(fh, delimiter="\t")
            header = reader.fieldnames or []
            missing = [column for column in _COREFINDER_TSV_COLUMNS if column not in header]
            if missing:
                raise CoreFinderSummaryError(
                    f"CoreFinder summary {path} cannot be read: its header lacks {', '.join(missing)}"
                )
            for row in reader:
                if None in row or None in row.values():
                    raise CoreFinderSummaryError(
                        f"CoreFinder summary {path} cannot be read: line {reader.line_num} does not "
                        f"have the header's {len(header)} columns"
                    )
                reg = row["region"]
                if not reg:
                    continue
                entry = regions.setdefault(
                    reg,
                    {
                        "product": row.get("product") or "Other",
                        "core_genes": [],
                        "tailoring_genes": [],
                        "genes": [],
                    },
                )
                locus = row["locus_tag"]
                is_core = row["is_core"].lower() == "true"
                is_tailoring = row["is_tailoring"].lower() == "true"
                if locus:
                    if is_core and locus not in entry["core_genes"]:
                        entry["core_genes"].append(locus)
                    if is_tailoring and locus not in entry["tailoring_genes"]:
                        entry["tailoring_genes"].append(locus)
                    entry["genes"].append(
                        {
                            "locus_tag": locus,
                            "gene_function": row.get("gene_function", ""),
                            "is_core": is_core,
                            "is_tailoring": is_tailoring,
                        }
                    )
    except (OSError, csv.Error, UnicodeDecodeError) as exc:
        raise CoreFinderSummaryError(f"CoreFinder summary {path} cannot be read: {exc}") from exc
    return regions


def _read_corefinder_pickles(directory: Path) -> dict[str, dict[str, Any]]:
    """The regions of the ``*_annotations.pkl`` files of ``directory``; ``CoreFinderSummaryError`` if one is unreadable.

    Each is checked against the upstream output contract by
    :func:`~funsuite_bgc_np.corefinder.read_corefinder_predictions`, which names the file.
    """
    from ..corefinder import read_corefinder_predictions

    regions: dict[str, dict[str, Any]] = {}
    for pkl in sorted(directory.glob("*_annotations.pkl")):
        try:
            preds = read_corefinder_predictions(pkl)
        except RuntimeError as exc:
            raise CoreFinderSummaryError(str(exc)) from exc
        names, funcs = preds["gene_name"], preds["gene_function"]
        region_id = pkl.name.replace(".gbk_annotations.pkl", "").replace("_annotations.pkl", "")
        regions[region_id] = {
            "product": str(preds["product"]),
            "core_genes": [n for n, f in zip(names, funcs, strict=True) if f == "biosynthetic"],
            "tailoring_genes": [n for n, f in zip(names, funcs, strict=True) if f == "biosynthetic-additional"],
            "genes": [
                {
                    "locus_tag": n,
                    "gene_function": f,
                    "is_core": f == "biosynthetic",
                    "is_tailoring": f == "biosynthetic-additional",
                }
                for n, f in zip(names, funcs, strict=True)
            ],
        }
    return regions


def _in_bgc_gene_order(tags: Iterable[str], bgc: ConsolidatedBGC) -> list[str]:
    """Each of ``tags`` once, in the order of ``bgc.genes``, then any the BGC does not hold, sorted (T328).

    ``bgc.genes`` is in genome order (by start coordinate, as :class:`ConsensusMerger` builds it), so a list written
    this way reads along the cluster, beside its ``genes``; a tag that names no gene of the BGC has no coordinate here
    and goes after them, by locus tag. The result depends on the tags and the BGC only, never on the order of a set or
    of the source, so two consolidations of the same inputs write the same bytes.
    """
    wanted = set(tags)
    ordered = list(dict.fromkeys(gene.locus_tag for gene in bgc.genes if gene.locus_tag in wanted))
    return ordered + sorted(wanted.difference(ordered), key=str)


#: ``GeneFeature.annotations`` key of the window (1-based) of a long Gene Prediction sequence that labelled the gene (T637); absent for a gene of a sequence read as one input and of a genome input.
COREFINDER_WINDOW_KEY = "corefinder_window"


def apply_corefinder_labels(
    genes: Iterable[GeneFeature], core: set[str], tailoring: set[str], function_of: Mapping[str, str], window: int | None = None
) -> int:
    """Record CoreFinder's label of each gene of ``genes`` it names, as the consolidation always has (T358): ``is_tailoring`` for a tailoring call, ``annotations``
    (``corefinder_role``, ``corefinder_function``) and the gene kind in ``is_core`` / ``function`` by the merger's rule,
    :func:`~funsuite_bgc_np.consolidation.merger.gene_kind_after_label`: this run is the last label read, so its tailoring, transport or regulatory call
    replaces an earlier tool's kind. A gene CoreFinder names no label for is left as it is. Returns the number of genes labelled. The one place both a BGC's genes
    (a run over a cluster) and the genes of a whole Gene Prediction sequence (T614, BGC genes and the genes no BGC lists) are labelled. ``window`` (T637, the 1-based index of the
    window of a long sequence whose answer this is) is recorded on each gene it labels as ``annotations["corefinder_window"]``: the window that labelled the gene."""
    labelled = 0
    for gene in genes:
        lt = gene.locus_tag
        if lt in core:
            gene.annotations["corefinder_role"] = CORE_GENE_KIND
            gene.annotations["corefinder_function"] = CORE_GENE_KIND
        elif lt in tailoring:
            gene.is_tailoring = True
            gene.annotations["corefinder_role"] = TAILORING_GENE_KIND
            gene.annotations["corefinder_function"] = TAILORING_GENE_KIND
        elif lt in function_of:
            gene.annotations["corefinder_function"] = function_of[lt]
        else:
            continue
        if window is not None:
            gene.annotations[COREFINDER_WINDOW_KEY] = window
        gene.is_core, gene.function = gene_kind_after_label(
            gene.function,
            gene.is_core,
            label_is_core=lt in core,
            label_is_tailoring=lt in tailoring,
            label_kind=function_of.get(lt),
        )
        labelled += 1
    return labelled


@dataclass(frozen=True)
class _CorefinderInput:
    """CoreFinder's answer for one input it read (a region of its summary): the whole sequence (``window`` ``None``) or one window of a long one (T637)."""

    window: SequenceWindow | None
    product: str
    mapped: str
    core: frozenset[str]
    tailoring: frozenset[str]
    function_of: Mapping[str, str]
    cds_count: int

    def record(self) -> CorefinderWindow:
        """The window as ``metadata.corefinder.sequences[].windows[]`` records it: the CDS CoreFinder labelled in it (its own order: the input's CDS order) and its class."""
        window = self.window
        assert window is not None
        tags = list(self.function_of) or list(window.locus_tags)
        return CorefinderWindow(
            index=window.index,
            input=window.path.name,
            first_locus_tag=tags[0],
            last_locus_tag=tags[-1],
            start=window.start,
            end=window.end,
            cds_count=self.cds_count,
            locus_tags=tags,
            raw_class=self.product,
            mapped_class=self.mapped,
            core_genes=sorted(self.core),
            tailoring_genes=sorted(self.tailoring),
        )


def _class_kept_as_evidence(biosynthetic_units: Sequence[_CorefinderInput]) -> str | None:
    """Why CoreFinder's class may not name a BGC's class (T642, T637), or ``None`` when it may: ``biosynthetic_units`` are the inputs (the whole sequence, or the windows)
    that hold a gene of the BGC CoreFinder labelled exactly ``biosynthetic``. None: it labelled no gene of the BGC so; several with different classes: no class is named."""
    if not biosynthetic_units:
        return CLASS_KEPT_NO_BIOSYNTHETIC_GENE
    if len({unit.mapped for unit in biosynthetic_units}) > 1:
        answers = "; ".join(f"window {unit.window.index}: {unit.product}" for unit in biosynthetic_units if unit.window)
        return f"the windows holding this BGC's biosynthetic genes answered different classes ({answers})"
    return None


def _corefinder_region_name(file: Path) -> str:
    """The region of CoreFinder's summary an input GenBank is: its stem, as ``annotate_with_corefinder`` names it (a window is ``<record id>__w<k>``)."""
    return Path(file).stem.replace(".region", "_region")


def _evidence_only_count(report: ConsolidatedSampleReport) -> dict[str, int]:
    """``{"bgcs_evidence_only": n}`` when CoreFinder's answer for ``n`` BGCs no detector called was kept as evidence only (T611), else ``{}``."""
    kept = len(evidence_only_bgc_ids(report.bgcs))
    return {"bgcs_evidence_only": kept} if kept else {}


def corefinder_names_the_class(bgc: ConsolidatedBGC, product: str, basis_extra: Mapping[str, Any] | None = None) -> bool:
    """Let CoreFinder's ``product`` name the class of ``bgc`` when its detectors said ``Other`` (T42, T473); ``True`` when it did.

    The one rule of both runs (a run over a cluster, :meth:`ConsolidationEngine.integrate_corefinder_results`, and, with Gene Prediction, a run over the whole sequence,
    :meth:`ConsolidationEngine.integrate_corefinder_sequence_results`, T614): a class other than ``Other`` replaces ``consensus_class`` ``Other`` and never one a
    detector named. A part of a split BGC (T473) keeps its ``metadata.class_basis`` true about where the class came from, with ``basis_extra`` added to it (the
    sequence run says which sequence the class is the answer for).
    """
    from .ontology import standardize_product_class

    if bgc.consensus_class != "Other" or not product or product.lower() == "other":
        return False
    mapped = standardize_product_class(product)
    if mapped == "Other":
        return False
    basis = bgc.metadata.get("class_basis")
    if isinstance(basis, dict):  # a part of a split BGC (T473): its record must stay true about where the class came from
        bgc.metadata["class_basis"] = {**basis, "anchor_class": bgc.consensus_class, "replaced_by": "CoreFinder", **dict(basis_extra or {})}
    bgc.consensus_class = mapped
    return True


#: Why CoreFinder's class of an input larger than the BGC (a whole Gene Prediction sequence, T614; a window of it, T637) did not name a BGC's class (T642, the user's decision of
#: 2026-11-01, D1 = B "Only with a biosynthetic gene"): the answer is kept as evidence, in the tool prediction's ``metadata.class_kept_as_evidence``.
CLASS_KEPT_NO_BIOSYNTHETIC_GENE = "CoreFinder labelled no gene of this BGC biosynthetic"


def _record_corefinder_failure(
    report: ConsolidatedSampleReport,
    cf_dir: Path,
    exc: Exception,
    reporter: PipelineReporter | None,
    log_file: Path | None,
) -> None:
    """``metadata.corefinder`` for a run that failed or whose output could not be read, with the message."""
    report.metadata["corefinder"] = {"status": "failed", "output_dir": str(cf_dir), "error": str(exc)}
    _warn(
        reporter,
        f"CoreFinder failed; consolidated output written without CoreFinder evidence: {exc}",
        log_file,
    )


def link_bigscape_edges(bgcs: list[ConsolidatedBGC], edges: list[dict[str, Any]]) -> None:
    """Add ``source_bgc`` / ``target_bgc``: the consolidated BGC holding each edge end.

    An edge end is the staged record of one tool prediction (``staged_record_stem``); it
    maps to the consolidated BGC whose ``tool_predictions`` include that prediction, or
    ``None`` when no consolidated BGC does.
    """
    # A prediction that overlaps several parts of a split BGC (T443 c) is in each part's ``tool_predictions``; an edge end is one BGC,
    # so it names the first part (the one a tool's prediction starts in, in coordinate order).
    owner: dict[str, str] = {}
    for bgc in bgcs:
        for ev in bgc.tool_predictions:
            owner.setdefault(staged_record_stem(ev.tool_name, bgc.scaffold, ev.original_id), bgc.consolidated_id)
    for edge in edges:
        edge["source_bgc"] = owner.get(edge["source"])
        edge["target_bgc"] = owner.get(edge["target"])


def report_has_annotation(report: ConsolidatedSampleReport) -> bool:
    """Whether any BGC or gene of ``report`` carries BGC Annotate's summary (T280): only then do the exports write it."""
    return any(b.annotation is not None or any(g.annotation is not None for g in b.genes) for b in report.bgcs)


def write_consolidated_tsv(report: ConsolidatedSampleReport, output_file: Path) -> None:
    """Write tabular summary of consolidated BGCs.

    The first 17 columns are the original ones, in their order; the nearest candidate captain's
    facts (``CAPTAIN_EXPORT_FIELDS``, T195) follow them, so a reader that takes columns by position
    does not shift. A BGC with no captain within the threshold has empty cells there, never ``0``.

    A report whose BGCs record a core extent (T443 part b) has ``CORE_EXPORT_FIELDS`` after the captain's, and before BGC Annotate's
    when it has those too, so the annotated TSV is still the consolidated one with the summary's columns appended; a report
    without a core (written before part (b)) writes the same bytes as before.

    A report whose BGCs record a tier basis (T443 part d) has ``TIER_EXPORT_FIELDS`` after the core's: the detector types the tier counted and the
    tier rule's version (``consensus_tier`` is the column it always was, with the words ``multi_evidence``, ``single_evidence``, ``anchor_only`` or
    ``no_detector``); a report written before part (d) writes the same bytes as before.

    A report whose MIBiG top hits record a ``known_cluster`` status (T479 judged them; T503, board decision 61) has one more column,
    ``mibig_known_cluster``, after the core's: ``curated_match`` when the hit in ``top_mibig_hit`` may name the BGC, ``weak_similarity``
    when it is kept as evidence only (it names nothing), empty for a BGC with no hit. ``top_mibig_hit`` itself still names the best hit
    as evidence; a report written before T479 has no such column and writes the same bytes as before.

    A report that carries BGC Annotate's summaries (T280: the merged report BGC Annotate exports, never the one the
    consolidation writes) has ``BGC_ANNOTATION_EXPORT_FIELDS`` after those, the cells of each BGC's summary
    (``bgc_annotation_export_facts``; empty for a BGC with none). A report without them writes the same bytes as before.
    """
    annotated = report_has_annotation(report)
    headers = [
        "consolidated_id",
        "organism",
        "strain",
        "scaffold",
        "start",
        "end",
        "length_bp",
        "consensus_class",
        "consensus_tier",
        "gcf_id",
        "tool_count",
        "tools",
        "gene_count",
        "core_genes",
        "cassis_refined_bounds",
        "top_mibig_hit",
        "funbgcs_similar_bgc",
        *CAPTAIN_EXPORT_FIELDS,
    ]
    with_core = any(b.core is not None for b in report.bgcs)
    if with_core:
        headers.extend(CORE_EXPORT_FIELDS)
    with_tier = any(b.tier_basis is not None for b in report.bgcs)
    if with_tier:
        headers.extend(TIER_EXPORT_FIELDS)
    with_known = any(hit_known_cluster(b.mibig_top_hit) for b in report.bgcs)
    if with_known:
        headers.append(KNOWN_CLUSTER_EXPORT_FIELD)
    if annotated:
        headers.extend(BGC_ANNOTATION_EXPORT_FIELDS)
    with open(output_file, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, delimiter="\t")
        writer.writerow(headers)
        for b in report.bgcs:
            tools = detector_tool_names(ev.tool_name for ev in b.tool_predictions)
            core_genes = [g.locus_tag for g in b.genes if g.is_core]
            cassis_str = f"{b.cassis_boundaries[0]}-{b.cassis_boundaries[1]}" if b.cassis_boundaries else "None"
            mibig_desc = (
                f"{b.mibig_top_hit.get('accession')}: {b.mibig_top_hit.get('description')}"
                if b.mibig_top_hit
                else "None"
            )
            # FunBGCeX's own FunBGCs entry, apart from the MIBiG hit (T134)
            funbgcs_desc = (
                f"{b.funbgcs_similar_bgc.accession}: {b.funbgcs_similar_bgc.description}"
                if b.funbgcs_similar_bgc
                else "None"
            )
            captain = captain_export_facts(b.mobilome.nearest_captain)
            annotation = bgc_annotation_export_facts(b.annotation)
            core_facts = core_export_facts(b.core)
            tier_facts = tier_export_facts(b.tier_basis, b.tier_rule_version)
            writer.writerow(
                [
                    b.consolidated_id,
                    b.organism or report.organism or "None",
                    b.strain or report.strain or "None",
                    b.scaffold,
                    b.max_start,
                    b.max_end,
                    b.max_end - b.max_start + 1,
                    b.consensus_class,
                    b.consensus_tier,
                    b.gcf_id or "None",
                    len(tools),
                    ",".join(tools),
                    len(b.genes),
                    ",".join(core_genes) if core_genes else "None",
                    cassis_str,
                    mibig_desc,
                    funbgcs_desc,
                    *(captain.get(name, "") for name in CAPTAIN_EXPORT_FIELDS),
                    *((core_facts.get(name, "") for name in CORE_EXPORT_FIELDS) if with_core else ()),
                    *((tier_facts.get(name, "") for name in TIER_EXPORT_FIELDS) if with_tier else ()),
                    *((hit_known_cluster(b.mibig_top_hit) or "",) if with_known else ()),
                    *((annotation.get(name, "") for name in BGC_ANNOTATION_EXPORT_FIELDS) if annotated else ()),
                ]
            )


def _gff3_columns(seqid: str, source: str, feature: str, start: int, end: int, strand: str, phase: str, attributes: list[str]) -> str:
    """One GFF3 line. An attribute with no value (``tools=``) is left out: GFF3 1.26 has none, and ``gt gff3validator`` refuses it (T627)."""
    kept = [attribute for attribute in attributes if not attribute.endswith("=")]
    return f"{seqid}\t{source}\t{feature}\t{start}\t{end}\t.\t{strand}\t{phase}\t{';'.join(kept)}\n"


def _gene_gff3_lines(
    gene: Any, *, base_id: str, parent: str | None, scaffold: str, source: str, models: Mapping[str, GeneModel] | None
) -> list[str]:
    """The lines of one gene: ``gene``, ``mRNA``, one ``exon`` and one phased ``CDS`` per segment of its model (T627).

    The identity (``locus_tag``, ``function``, ``is_core``) is on the ``gene`` line and BGC Annotate's summary (``protein_id``, ``product``, the ``fs_*`` facts and
    ``Note``) on the first ``CDS`` segment, as the final GFF3 writes it. A gene with no model in ``models`` (or one whose strand or span the report does not
    share) has no ``CDS`` line, since its span alone does not say where its exons and phases are: the summary is then on the ``gene`` line, which
    stays valid GFF3 (an ``mRNA`` of the span follows it, with no children). A strand the report does not record is ``.``, never ``+`` (T176).
    """
    strand = {1: "+", -1: "-"}.get(gene.strand, ".")
    model = (models or {}).get(gene.locus_tag)
    if model is not None and (
        model.strand != gene.strand or min(a for a, _ in model.cds) != gene.start or max(b for _, b in model.cds) != gene.end
    ):
        model = None
    summary: list[str] = []
    if gene.annotation is not None:
        # Identity and the consolidation's own role only: no functional annotation of the input file is exported (decision 34, T261);
        # BGC Annotate's summary when the report carries it (T280)
        if gene.annotation.protein_id:
            summary.append(f"protein_id={gff3_attribute_value(gene.annotation.protein_id)}")
        # the product (T475): the input's verbatim when it annotated the gene, else FunSuite's name or none
        summary.extend(f"{name}={gff3_attribute_value(value)}" for name, value in gene_product_export_facts(gene.annotation).items())
        # the gene symbol of a characterized gene (T782), where the input gave the gene no name
        summary.extend(f"{name}={gff3_attribute_value(value)}" for name, value in gene_symbol_export_facts(gene.annotation).items())
        summary.extend(f"{name}={gff3_attribute_value(value)}" for name, value in gene_annotation_export_facts(gene.annotation).items())
        summary.append(f"Note={gff3_attribute_value(gene_annotation_note(gene.annotation))}")
    identity = ([f"Parent={parent}"] if parent else []) + [
        f"locus_tag={gene.locus_tag}", f"function={gene.function}", f"is_core={gene.is_core}"
    ]
    gene_attrs = [f"ID={base_id}", *identity] + ([] if model is not None else summary)
    lines = [_gff3_columns(scaffold, source, "gene", gene.start, gene.end, strand, ".", gene_attrs)]
    mrna_id = f"{base_id}.mRNA"
    if model is None:
        lines.append(_gff3_columns(scaffold, source, "mRNA", gene.start, gene.end, strand, ".", [f"ID={mrna_id}", f"Parent={base_id}", f"locus_tag={gene.locus_tag}"]))
        return lines
    lows = [a for a, _ in (*model.exons, *model.cds)]
    highs = [b for _, b in (*model.exons, *model.cds)]
    lines.append(_gff3_columns(scaffold, source, "mRNA", min(lows), max(highs), strand, ".", [f"ID={mrna_id}", f"Parent={base_id}", f"locus_tag={gene.locus_tag}"]))
    for number, (start, end) in enumerate(model.exons, 1):
        lines.append(_gff3_columns(scaffold, source, "exon", start, end, strand, ".", [f"ID={base_id}.exon{number}", f"Parent={mrna_id}"]))
    for number, ((start, end), phase) in enumerate(zip(model.cds, cds_phases(model.cds, model.codon_start), strict=True)):
        attrs = [f"ID={base_id}.cds", f"Parent={mrna_id}"] + (summary if number == 0 else [])
        lines.append(_gff3_columns(scaffold, source, "CDS", start, end, strand, str(phase), attrs))
    return lines


def write_consolidated_gff3(
    report: ConsolidatedSampleReport,
    output_file: Path,
    *,
    include_outside_genes: bool = False,
    gene_models: Mapping[str, GeneModel] | None = None,
) -> None:
    """Write GFF3 feature track for genome browsers.

    ``include_outside_genes`` (T614, BGC Annotate's export only: ``consolidated/`` keeps its bytes) adds, after the BGCs, the genes of
    ``report.genes_outside_bgcs`` (a gene of a Gene Prediction sequence no BGC lists), with no ``Parent``, written as a gene of a BGC is: its ``ID`` is its locus tag, and
    BGC Annotate's summary is on it when the report carries one.

    A BGC is one ``biosynthetic_gene_cluster`` line and each of its genes the lines of :func:`_gene_gff3_lines` (T627): ``gene``, ``mRNA``, and, for a gene whose
    exon structure ``gene_models`` gives (:func:`~.genome_io.gene_models_from_records`, from the GenBank the caller read), ``exon`` and phased ``CDS`` lines. A
    gene that carries BGC Annotate's summary (T280: the merged report BGC Annotate exports) has its input ``protein_id``, its ``product`` and ``product_source``
    (T475), the ``GENE_ANNOTATION_EXPORT_FIELDS`` it holds and its template summary as ``Note`` on its first ``CDS`` line (on its ``gene`` line when it has
    no model), each value percent-escaped (:func:`gff3_attribute_value`).
    """
    with open(output_file, "w", encoding="utf-8") as fh:
        fh.write("##gff-version 3\n")
        if report.organism:
            fh.write(f"##species {report.organism}\n")
        if report.strain:
            fh.write(f"# strain: {report.strain}\n")
        for b in report.bgcs:
            tools_str = ",".join(detector_tool_names(ev.tool_name for ev in b.tool_predictions))
            attrs = [
                f"ID={b.consolidated_id}",
                f"Name={b.consolidated_id}",
                f"consensus_class={b.consensus_class}",
                f"consensus_tier={b.consensus_tier}",
                f"tools={tools_str}",
            ]
            # CoreFinder, BiG-SCAPE and the MIBiG search annotate the BGC; they are not in ``tools`` (T447)
            annotators = bgc_annotator_names(b)
            if annotators:
                attrs.append(f"annotators={','.join(annotators)}")
            if b.organism or report.organism:
                attrs.append(f"organism={b.organism or report.organism}")
            if b.strain or report.strain:
                attrs.append(f"strain={b.strain or report.strain}")
            if b.gcf_id:
                attrs.append(f"gcf_id={b.gcf_id}")
            if b.mibig_top_hit:
                attrs.append(f"mibig_hit={b.mibig_top_hit.get('accession', '')}")
                # whether that hit may name the BGC (T503): `weak_similarity` is evidence only, never a name
                if hit_known_cluster(b.mibig_top_hit):
                    attrs.append(f"{KNOWN_CLUSTER_EXPORT_FIELD}={hit_known_cluster(b.mibig_top_hit)}")
            if b.funbgcs_similar_bgc:
                attrs.append(f"funbgcs_similar_bgc={b.funbgcs_similar_bgc.accession}")
            # the nearest candidate captain's recorded facts, only when there is one (T195)
            attrs.extend(
                f"{name}={gff3_attribute_value(value)}"
                for name, value in captain_export_facts(b.mobilome.nearest_captain).items()
            )
            if b.annotation is not None:  # T601: BGC Annotate's export only; a report with no summary writes the same bytes as before
                curated = bgc_annotation_export_facts(b.annotation)
                # a list is comma-separated in GFF3 (each value escaped alone, so a comma in a compound name is %2C and the list is not ambiguous)
                attrs.extend(
                    f"{name}={','.join(gff3_attribute_value(item) for item in curated[column].split(';'))}"
                    for name, column in (*BGC_CURATED_GFF3_FIELDS, *BGC_STARSHIP_GFF3_FIELDS, *BGC_RESISTANCE_GFF3_FIELDS)  # T686: the BGC's Starship cargo position beside the curated match; T694: its resistance-candidate block
                    if curated.get(column)
                )
            fh.write(_gff3_columns(b.scaffold, "FungiBGC-Consolidate", BGC_GFF3_TYPE, b.max_start, b.max_end, "+", ".", attrs))
            for g in b.genes:
                fh.writelines(
                    _gene_gff3_lines(
                        g, base_id=f"{b.consolidated_id}_{g.locus_tag}", parent=b.consolidated_id, scaffold=b.scaffold,
                        source="FungiBGC-Consolidate", models=gene_models,
                    )
                )
        if include_outside_genes:
            for g in report.genes_outside_bgcs or []:
                fh.writelines(
                    _gene_gff3_lines(g, base_id=g.locus_tag, parent=None, scaffold=g.scaffold, source="FungiBGC-Consolidate", models=gene_models)
                )


#: Why a run of one genome writes no ``gcf_id`` (T451, decision 56): in ``metadata["bigscape"]["gcf_reason"]`` and in the web.
SINGLE_GENOME_GCF_REASON = (
    "BiG-SCAPE compared the tool predictions of one genome with one another: its families hold the same locus seen by "
    f"two tools, not gene cluster families, so no gcf_id is reported (a cohort of at least {GCF_MIN_GENOMES} genomes has "
    f"them). Each BGC reports instead the MIBiG {MIBIG_VERSION} entries in its BiG-SCAPE family (reference_family)."
)
#: Why ``metadata["mibig_blast"]`` / ``metadata["bigscape"]`` say ``skipped`` when the caller asked for no search / no clustering (T431).
MIBIG_SKIPPED_REASON = "the MIBiG search was skipped on request (--skip-mibig-blast)"
BIGSCAPE_SKIPPED_REASON = "BiG-SCAPE was skipped on request (--skip-bigscape)"
#: Why ``metadata["bigscape"]`` says ``skipped`` for an input that came from Gene Prediction (T616, the user's rule of 2026-10-31: "when execute Gene Prediction,
#: always skip big-scape"). One rule for every path (the CLI, ``discover_bgcs``, the Snakemake workflow, the web job): the consolidation applies it itself from
#: ``input_from_step``, so a report of a Gene Prediction input never holds a BiG-SCAPE run, whatever the caller asked. The web words the recorded reason unchanged.
BIGSCAPE_STEP_0_REASON = "BiG-SCAPE is not run on a Gene Prediction input: BGC Mining always skips it when it reads Gene Prediction's output"
#: The refusal of an explicit request for BiG-SCAPE together with Gene Prediction (``funsuite bgc-mining --from-gene-prediction --tools ...,bigscape``,
#: ``discover_bgcs(from_gene_prediction=True, run_bigscape=True)``, a web job's ``run_bigscape`` or ``bigscape`` in its tools): naming the rule, as the
#: mirror of T614's refusal of ``--skip-corefinder`` with Gene Prediction. ``skip_bigscape=False`` is never read as a request: every caller passes it as the default.
BIGSCAPE_STEP_0_REFUSAL = (
    "BiG-SCAPE cannot be asked for together with Gene Prediction: with Gene Prediction BGC Mining always skips BiG-SCAPE (it is recorded as skipped in "
    "metadata.bigscape). Drop the request for BiG-SCAPE, or run BGC Mining without Gene Prediction."
)


def mibig_blast_record(diagnostics: Mapping[str, Any], ranked: int) -> dict[str, Any]:
    """The ``metadata["mibig_blast"]`` record of a search that ran (T431), from its ``search.diagnostics`` block.

    ``summary`` is the sentence the run log prints (:func:`~funsuite_bgc_np.mibig_blast.describe_mibig_search`), so the web
    words the search in the producer's own text; the counts are the block's. ``outcome`` names where the search ended
    (``ranked``, ``nothing_queried``, ``diamond_returned_no_rows``, ``all_rows_filtered``, ``all_references_dropped``,
    ``not_recorded``). A search that returned no block (a stand-in in a test) is recorded with ``ranked`` BGCs and
    ``outcome: not_recorded``, never with invented counts.
    """
    if not diagnostics:
        return {
            "status": "completed",
            "method": KCB_METHOD,
            "summary": f"MIBiG search: {ranked} candidate BGC(s) ranked by antiSMASH KnownClusterBlast scoring",
            "outcome": "not_recorded",
            "bgcs_ranked": ranked,
        }
    bgcs = diagnostics["bgcs"]
    return {
        "status": "completed",
        "method": KCB_METHOD,
        "summary": describe_mibig_search(diagnostics),
        "outcome": diagnostics["outcome"],
        "bgcs_seen": bgcs["seen"],
        "bgcs_searched": bgcs["searched"],
        "bgcs_ranked": bgcs["ranked"],
        "bgcs_skipped_parser_hit": bgcs["skipped_parser_hit"]["count"],
        "bgcs_no_query_proteins": bgcs["no_query_proteins"]["count"],
        "query_proteins": diagnostics["query_proteins"]["queried"],
    }


def attach_gene_prediction_flags(report: ConsolidatedSampleReport, flags: Mapping[str, Sequence[str]] | None) -> int:
    """Put Gene Prediction's flags (``gene_prediction.json`` ``genes[].flags``, T783; :func:`~funsuite_bgc_np.single_source_model.flags_by_locus_tag`) on every gene of a Gene Prediction input:
    the genes of the BGCs and ``genes_outside_bgcs``. A gene the report lists with no flag gets ``[]`` (recorded, none); a gene it does not list, and every gene when Gene Prediction's report is
    not in the tree (``flags`` ``None``), keeps ``None`` (not recorded, never "no flag"). Returns how many gene records were given a list."""
    if flags is None:
        return 0
    given = 0
    for gene in [*(gene for bgc in report.bgcs for gene in bgc.genes), *(report.genes_outside_bgcs or [])]:
        found = flags.get(gene.locus_tag)
        if found is not None:
            gene.gene_prediction_flags = list(found)  # type: ignore[assignment]
            given += 1
    return given


class ConsolidationEngine:
    """End-to-end BGC Data Consolidation Engine for FungiBGC-View."""

    def __init__(
        self,
        min_overlap_bp: int = TOOL_DEFAULTS["consolidation"]["min_overlap_bp"],
        min_overlap_fraction: float = TOOL_DEFAULTS["consolidation"]["min_overlap_fraction"],
        captain_max_distance_bp: int = TOOL_DEFAULTS["consolidation"]["captain_max_distance_bp"],
    ) -> None:
        self.merger = ConsensusMerger(
            min_overlap_bp=min_overlap_bp,
            min_overlap_fraction=min_overlap_fraction,
            captain_max_distance_bp=captain_max_distance_bp,
        )
        # The producers of candidate BGCs. CoreFinder is not one: its summaries label the genes
        # of antiSMASH regions and locate nothing (T108), so they are read separately by
        # extract_corefinder_annotations and only set gene roles. SMIPS is not one any more
        # (decision 41, T316): it runs in BGC Annotate on the BGC proteins and adds no BGC.
        self.parsers = [
            AntiSMASHParser(),
            FBGMParser(),
            FunBGCeXParser(),
            CASSISParser(),
            ICSBGCParser(),
            StarfishParser(),
        ]

    def consolidate_sample(
        self,
        sample_results_dir: str | Path,
        output_dir: str | Path | None = None,
        assembly_path: str | Path | None = None,
        fasta_path: str | Path | None = None,
        gff_path: str | Path | None = None,
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
        run_mibig_blast: bool = True,
        skip_mibig_blast: bool = False,
        mibig_db_dir: str | Path | None = None,
        mibig_evalue: float = TOOL_DEFAULTS["mibig_blast"]["evalue"],
        mibig_threads: int | None = None,
        run_bigscape: bool = True,
        skip_bigscape: bool = False,
        bigscape_cores: int | None = None,
        bigscape_cutoff: float = TOOL_DEFAULTS["bigscape"]["cutoff"],
        bigscape_classify: str = TOOL_DEFAULTS["bigscape"]["classify"],
        run_corefinder: bool = False,
        skip_corefinder: bool = False,
        corefinder_script: str | Path | None = None,
        model_dir: str | Path | None = None,
        corefinder_threads: int | None = None,
        sample_metadata: Mapping[str, Any] | None = None,
        timeout_min: float | None = None,
        only: Iterable[str | Path] | None = None,
        tools_before: int = 0,
        asked_tools: Sequence[str] | None = None,
        input_from_step: Mapping[str, Any] | None = None,
        starfish_dir: str | Path | None = None,
    ) -> ConsolidatedSampleReport:
        """Execute consensus merging ETL across all available tool results for a sample.

        ``timeout_min`` (``funsuite consolidate --timeout-min``; default
        ``TOOL_TIMEOUTS_MIN["consolidation"]``) is one budget for the DIAMOND, BiG-SCAPE and
        CoreFinder runs made here; past it the running program's process group is killed and
        the consolidation fails (T88). ``bigscape_cores``, ``mibig_threads`` and
        ``corefinder_threads`` are the CPU counts of BiG-SCAPE, DIAMOND and CoreFinder (``None``:
        every available CPU, T100).

        ``bigscape_cutoff`` / ``bigscape_classify`` (``funsuite consolidate --bigscape-cutoff /
        --bigscape-classify``) set the BiG-SCAPE run and default to ``TOOL_DEFAULTS["bigscape"]``;
        ``corefinder_script`` / ``model_dir`` locate CoreFinder when ``run_corefinder`` is set.
        Every option is a named parameter (T97): a misspelt keyword is a ``TypeError``, never
        silently ignored.

        ``sample_metadata`` carries the explicit ``organism`` / ``strain`` / ``taxonomy`` /
        ``tax_id`` values from the sample sheet or CLI flags; they take precedence over the
        GenBank ORGANISM/source fields (see :func:`extract_taxonomic_metadata`).

        ``only`` (``funsuite consolidate --only DIR[,DIR...]``, T146) limits the tool predictions
        that are read to the directories it names below ``sample_results_dir`` (names or paths
        relative to it): the ``bgc_consolidation`` rule passes the directories it declares, so a
        tool that is no longer active but whose directory an earlier run left on disk is not read
        as a current result. A directory that is missing or lies outside the sample is an error
        naming it, raised before anything is written. ``None`` (the default, and what ``funsuite
        mine`` and the web runner pass) reads every tool directory present. The names are recorded
        as ``metadata["only"]`` of the report; without ``only`` the key is absent.

        ``tools_before`` (T168) is how many tools of BGC Mining the caller already ran: ``discover_bgcs``
        passes its mining tools so the stages' ``Tool i/n`` lines continue their numbers
        (:class:`ConsolidationStages`). It is a keyword of the calling code and never a user option:
        ``funsuite bgc-mining`` refuses it (``mining.CONSOLIDATION_ARGUMENTS``) and ``funsuite consolidate``
        and the ``bgc_consolidation`` rule leave it at ``0``. With several genomes every
        consolidation continues from the same mining tools.

        ``asked_tools`` (T452) are the mining tools the caller asked for (``discover_bgcs`` passes the tools it ran): the
        report's ``step_status`` marks one of them whose output the consolidation did not find as ``failed``, which a report
        cannot say alone (a tool nobody asked for is absent too). It is a keyword of the calling code and never a user option;
        ``None`` (``funsuite consolidate`` and the ``bgc_consolidation`` rule, which do not know) lists only the tools found.

        ``input_from_step`` (T552) is what the caller records of an input that came from an earlier step instead of the
        sample's own file: ``funsuite bgc-mining --from-gene-prediction`` and ``funsuite consolidate --from-gene-prediction``
        pass :meth:`~funsuite_bgc_np.gene_prediction.hand_off.HandOff.metadata` (``input_from_step``, the sha256 of Gene Prediction's
        report and of the original input), and the keys are written to the report's ``metadata`` as given. It is a keyword of the
        calling code and never a user option (``mining.CONSOLIDATION_ARGUMENTS``); ``None`` records nothing, as before.
        An input that came from Gene Prediction never runs BiG-SCAPE (T616, decided 2026-10-31): whatever ``run_bigscape`` / ``skip_bigscape`` say, the
        report records ``metadata["bigscape"]`` as ``skipped`` with :data:`BIGSCAPE_STEP_0_REASON`; an input of a genome is unchanged.

        ``starfish_dir`` (T569) is the single-genome starfish run directory Gene Prediction made on this input
        (``<results>/<sample>/gene_prediction/starfish/``, checked by :func:`~funsuite_bgc_np.gene_prediction.hand_off.resolve_hand_off`): BGC Mining
        skipped starfish and the consolidation reads the candidate captains from it with the same parser, ``StarfishParser``, as from a run of its own
        (``tool_runs['starfish']`` says ``ran_in_step`` ``gene_prediction``). A ``starfish/`` directory of an earlier BGC Mining run in the sample is not read
        then. It is a keyword of the calling code and never a user option (``mining.CONSOLIDATION_ARGUMENTS``); ``None`` reads the sample's own, as before.

        ``mibig_db_dir`` / ``mibig_evalue`` / ``mibig_threads`` are forwarded to
        :func:`~funsuite_bgc_np.mibig_blast.annotate_raw_bgcs_with_mibig` (``funsuite
        consolidate --mibig-dir / --mibig-evalue / --cpus``, the ``mibig_blast.database_dir`` /
        ``mibig_blast.evalue`` values and ``threads`` of the ``bgc_consolidation`` rule). The
        MIBiG summary ``<sample>_mibig_blast.tsv`` / ``.json`` is written into the consolidated
        output directory, never into ``<sample>/mibig_blast/``, the output of ``funsuite
        mibig-blast`` and the ``mibig_blast`` rule; a summary there is reused instead of
        searching again when it records the same search (same query proteins, database content
        and E-value; T98).

        The BiG-SCAPE run (staged records in ``predicted_bgcs/``, the run in ``bigscape/``) and
        the CoreFinder run (``clusters/`` read, the run in ``corefinder/``) go to the consolidated
        output directory too, never into ``<sample>/bigscape/`` or ``<sample>/corefinder/``, the
        outputs of the ``bigscape_clustering`` and ``corefinder_annotation`` rules (T105). A run
        is reused only when its record matches the run about to be made
        (:meth:`run_and_integrate_bigscape`, :meth:`run_and_integrate_corefinder`).
        """
        sample_dir = Path(sample_results_dir).expanduser().resolve()
        # A wrong `only` fails before any work is done or anything is written (T146).
        only_names = self._only_names(sample_dir, only)
        sample_name = extract_sample_name(sample_dir)
        limit = TimeLimit.start("consolidation", timeout_min, tool=f"Consolidation of {sample_name}")

        if output_dir is None:
            target_out = write_path(sample_dir, "consolidated")
        else:
            out_p = Path(output_dir).expanduser().resolve()
            target_out = out_p if out_p.name in ("consolidated", FOLDERS["bgc_mining"]) else write_path(out_p, "consolidated")

        target_out.mkdir(parents=True, exist_ok=True)

        if reporter:
            reporter.progress(
                f"Starting BGC Consensus Merging for sample {sample_name}...",
                log_file=log_file,
            )

        # 1. Locate primary assembly / GenBank for scaffold and gene models, or synthesize from FASTA + GFF3
        sources = resolve_sample_genome_sources(
            sample_dir=sample_dir,
            sample_name=sample_name,
            assembly_path=assembly_path,
            fasta_path=fasta_path,
            gff_path=gff_path,
        )
        assembly_recs, _orig_name, was_synthesized = load_or_synthesize_genome_records(sources)
        write_input_record(sample_dir, [p for p in (sources.gbk_path, sources.fasta_path, sources.gff_path) if p], entry="bgc_mining", input_from_step=dict(input_from_step) if input_from_step else None)
        # The record ids, not the dictionary's keys: those also hold each record's unversioned
        # lookup alias, which would make ``NC_007198`` a "known" scaffold next to ``NC_007198.1``
        # and split one locus into two BGCs (T107).
        known_scaffolds = assembly_record_ids(assembly_recs) or {sample_name}

        tax_meta = extract_taxonomic_metadata(assembly_recs, sample_metadata=sample_metadata)
        if tax_meta.get("organism") and reporter:
            strain_info = f" strain {tax_meta['strain']}" if tax_meta.get("strain") else ""
            reporter.progress(
                f"Identified assembly taxonomy: {tax_meta['organism']}{strain_info}",
                log_file=log_file,
            )

        if was_synthesized and reporter:
            reporter.progress(
                f"GenBank missing from input: synthesized new GenBank collection from {sources.fasta_path.name if sources.fasta_path else 'FASTA'} and {sources.gff_path.name if sources.gff_path else 'GFF3'}",
                log_file=log_file,
            )
        elif sources.gbk_path and reporter:
            reporter.progress(
                f"Loaded primary genomic assembly from {sources.gbk_path.name}",
                log_file=log_file,
            )

        # 2. Extract: parse all tool predictions, and the gene roles CoreFinder annotated (never
        # candidates: T108). A prediction without a span is not a candidate either, so only the
        # placed ones are searched against MIBiG, staged for BiG-SCAPE and merged as BGCs.
        tool_runs: dict[str, dict[str, Any]] = {}
        tool_dirs: dict[str, Path] = {}  # where each parser read its results (T748: the record of the tool's own pre-flight is beside them)
        raw_bgcs, captains, tools_detected = self.extract_predictions(
            sample_dir, sample_name, known_scaffolds, reporter=reporter, log_file=log_file, only=only_names,
            tool_runs=tool_runs, starfish_dir=Path(starfish_dir).expanduser().resolve() if starfish_dir else None, tool_dirs=tool_dirs,
        )
        annotations = self.extract_corefinder_annotations(
            sample_dir, sample_name, known_scaffolds, reporter=reporter, log_file=log_file
        )
        # An input that came from Gene Prediction (T614): BGC Annotate annotates every protein Gene Prediction kept and CoreFinder always runs, over each whole sequence (decided by the user, 2026-10-31).
        step_0 = from_step_0(input_from_step)
        # ... and an f-BGM call no other detector supports and that names no putative core enzyme is kept as evidence, not made a BGC (T641, decided 2026-11-01): set aside
        # before anything searches or merges the predictions, so no BGC id, search or sweep ever sees it (f-BGM's relative top-1 % threshold calls the best gene of a short Starship)
        fbgm_enabled = fbgm_evidence_only_enabled()
        fbgm_set_aside: list[Any] = []
        if step_0 and fbgm_enabled:
            raw_bgcs, fbgm_set_aside = set_aside_fbgm_calls(
                raw_bgcs, min_overlap_bp=self.merger.min_overlap_bp, min_overlap_fraction=self.merger.min_overlap_fraction
            )
            if fbgm_set_aside:
                note = evidence_note(fbgm_set_aside)
                tool_runs.setdefault("f-BGM", {"predictions": len(fbgm_set_aside), "notes": []}).setdefault("notes", []).append(note)
                if reporter:
                    reporter.progress(note, log_file=log_file)
                else:
                    logger.info(note)
        candidates = self._span_candidates(raw_bgcs, reporter, log_file)
        # ... and BiG-SCAPE is never run on it (T616, decided 2026-10-31): the rule is applied here, whatever the caller's run_bigscape / skip_bigscape said
        bigscape_runs = run_bigscape and not skip_bigscape and not step_0
        if step_0 and run_bigscape and not skip_bigscape and reporter:
            reporter.progress(BIGSCAPE_STEP_0_REASON, log_file=log_file)

        # The stages this consolidation runs, told to the reporter as they start and end (T153): the
        # web job's cards of BiG-SCAPE, the consensus merge and CoreFinder turn running and completed
        # from these calls, not from the end of BGC Mining.
        stages = ConsolidationStages(
            reporter,
            [
                *([STAGE_MIBIG] if run_mibig_blast and not skip_mibig_blast and candidates else []),
                *([STAGE_BIGSCAPE] if bigscape_runs and candidates else []),
                STAGE_MERGE,
                *([STAGE_COREFINDER] if (step_0 or (run_corefinder and not skip_corefinder)) and (step_0 or raw_bgcs) else []),
            ],
            tools_before=tools_before,
        )

        # 2.5 Pre-Consolidation Enrichment:
        # A. MIBiG DIAMOND search + antiSMASH KnownClusterBlast scoring across all raw_bgcs
        # Its failures propagate, as BiG-SCAPE's do: the hits were asked for, so consolidation
        # stops rather than writing a dataset without them (``skip_mibig_blast`` skips the search).
        # The summary goes to this consolidation's own output directory (T98). The sample's
        # mibig_blast/ directory belongs to `funsuite mibig-blast` (the `mibig_blast` rule): it
        # is only read, and its summary reused when it records the same search.
        # What the search did is recorded as ``metadata["mibig_blast"]`` (T431), so a BGC with no hit is told apart
        # from a search that was not made.
        mibig_meta: dict[str, Any]
        if not run_mibig_blast or skip_mibig_blast:
            mibig_meta = {"status": "skipped", "reason": MIBIG_SKIPPED_REASON}
        elif not candidates:
            mibig_meta = {"status": "skipped", "reason": "no candidate BGCs to search"}
        if run_mibig_blast and not skip_mibig_blast and candidates:
            _tsv, rule_summary = mibig_summary_paths(ResultsLayout(sample_dir).tool_dir("bgc_mining", "mibig_blast"), sample_name)
            mibig_diagnostics: dict[str, Any] = {}
            mibig_log = stages.start(STAGE_MIBIG)
            mibig_count = annotate_raw_bgcs_with_mibig(
                raw_bgcs=candidates,
                assembly_records=assembly_recs,
                output_dir=target_out,
                sample_name=sample_name,
                reporter=reporter,
                custom_db_dir=Path(mibig_db_dir) if mibig_db_dir else None,
                evalue=mibig_evalue,
                threads=mibig_threads,
                time_limit=limit,
                reuse_summary=rule_summary,
                diagnostics=mibig_diagnostics,
            )
            if reporter:
                # Names what the number counts (T109): the BGCs that received a ranking, out of those
                # searched; with zero ranked it also shows where the search ended (nothing queried,
                # DIAMOND returned nothing, everything filtered).
                reporter.progress(
                    describe_mibig_search(mibig_diagnostics)
                    if mibig_diagnostics
                    else f"MIBiG search: {mibig_count} candidate BGC(s) ranked by antiSMASH KnownClusterBlast scoring",
                    log_file=log_file or mibig_log,
                )
            mibig_meta = mibig_blast_record(mibig_diagnostics, mibig_count)
            stages.complete(STAGE_MIBIG)

        # B. BiG-SCAPE 2 GCF clustering across all candidate BGCs. Its failures propagate:
        # the GCFs were asked for, so consolidation stops rather than writing a dataset
        # without them (``skip_bigscape`` consolidates without BiG-SCAPE). The staging and the
        # run go under this consolidation's own output directory (T105).
        bigscape_meta: dict[str, Any] | None = None
        if bigscape_runs:
            if candidates:
                bigscape_meta = self.run_and_integrate_bigscape(
                    output_dir=target_out,
                    raw_bgcs=candidates,
                    assembly_records=assembly_recs,
                    sample_name=sample_name,
                    reporter=reporter,
                    log_file=log_file,
                    bigscape_cores=bigscape_cores,
                    bigscape_cutoff=bigscape_cutoff,
                    bigscape_classify=bigscape_classify,
                    time_limit=limit,
                    stages=stages,
                )
            else:
                bigscape_meta = {"status": "skipped", "reason": "no candidate BGCs to cluster"}
        else:
            # Recorded since T431 (it was left out): a view says "skipped on request" and not "no run recorded". An input that came from Gene Prediction
            # names the rule instead (T616), whether or not the caller also asked to skip it.
            bigscape_meta = {"status": "skipped", "reason": BIGSCAPE_STEP_0_REASON if step_0 else BIGSCAPE_SKIPPED_REASON}

        # 3. Transform & Merge: FunSuite consensus sweep (method = funsuite-heuristic:consensus-sweep),
        # plus each BGC's nearest candidate captain (funsuite-heuristic:captain-proximity)
        stages.start(STAGE_MERGE)
        consolidated = self.merger.merge(
            raw_bgcs=raw_bgcs,
            assembly_record=assembly_recs,
            captains=captains,
            annotations=annotations,
        )
        # 3.5 A Gene Prediction Starship no tool called is analysed as one BGC spanning the whole sequence (T589, the user's rule of 2026-10-30).
        # Only for an input that came from Gene Prediction, only when no tool called a BGC, and only while TOOL_DEFAULTS says so; the report records
        # the rule whether or not it applied. The BGC is no detection: it has no tool prediction, so the MIBiG search and BiG-SCAPE above
        # (which read predictions) did not see it.
        if from_step_0(input_from_step):
            whole_enabled = whole_sequence_enabled()
            whole_applied = False
            if not whole_enabled:
                whole_reason = "the rule is switched off (TOOL_DEFAULTS['whole_starship_bgc']['enabled'] is false)"
            elif consolidated:
                whole_reason = f"{len(consolidated)} BGC(s) were called by BGC Mining tools, so no whole-sequence BGC is made"
            else:
                whole_bgcs, why_not = self.merger.whole_sequence_bgcs(
                    assembly_recs, captains, detectors_asked=list(asked_tools or tools_detected), fbgm_evidence_only=len(fbgm_set_aside)
                )
                if whole_bgcs:
                    consolidated = whole_bgcs
                    whole_applied = True
                    whole_reason = whole_bgcs[0].whole_sequence.reason  # type: ignore[union-attr]
                    # (BiG-SCAPE is never run on a Gene Prediction input, T616: its record already says why, so only the MIBiG search's reason is completed here)
                    if isinstance(mibig_meta, dict) and mibig_meta.get("status") == "skipped" and str(mibig_meta.get("reason", "")).startswith("no candidate BGCs"):
                        mibig_meta["reason"] = f"{mibig_meta['reason']}: the whole-sequence BGC of a Gene Prediction sequence is a unit of analysis, not a prediction"
                    whole_note = (
                        f"No BGC Mining tool called a BGC on sample {sample_name}: it is analysed as ONE BGC spanning the whole sequence "
                        f"({whole_bgcs[0].max_end:,} bp, {len(whole_bgcs[0].genes)} gene(s); {whole_bgcs[0].method}), so the steps after BGC Mining run on it. "
                        "This BGC is no detection."
                    )
                    if reporter:
                        reporter.progress(whole_note, log_file=log_file)
                    else:
                        logger.info(whole_note)
                else:
                    whole_reason = why_not or "no whole-sequence BGC was made"
            whole_record: dict[str, Any] | None = rule_record(enabled=whole_enabled, applied=whole_applied, reason=whole_reason).model_dump(mode="json")
        else:
            whole_record = None
        stages.complete(STAGE_MERGE)
        if captains and reporter:
            # The threshold decides which BGCs carry a captain, so say what it did: with the default
            # 1000 bp a genome whose captains lie far from every BGC reports none.
            near = [bgc for bgc in consolidated if bgc.mobilome.nearest_captain is not None]
            reporter.progress(
                f"Candidate captains: {len(captains)} read; {len(near)} of {len(consolidated)} BGC(s) have one "
                f"within {self.merger.captain_max_distance_bp:,} bp "
                f"({sum(1 for bgc in near if bgc.mobilome.nearest_captain.strand_relation == 'same')} oriented "
                "like the BGC's first gene; --captain-max-distance-bp)",
                log_file=log_file,
            )
        # A tool that only annotated (CoreFinder) is listed as detected when its gene roles
        # reached a BGC, as integrate_corefinder_results lists it once it enriched one.
        annotated_by = {a.tool_name for a in annotations} & {
            ev.tool_name for bgc in consolidated for gene in bgc.genes for ev in gene.origins
        }
        tools_detected = [*tools_detected, *sorted(annotated_by)]

        # 4. Summary metrics
        tier_counts = tier_summary(bgc.consensus_tier for bgc in consolidated)
        class_counts: dict[str, int] = {}
        for bgc in consolidated:
            class_counts[bgc.consensus_class] = class_counts.get(bgc.consensus_class, 0) + 1

        primary_assembly_id = next(iter(assembly_recs.keys())) if assembly_recs else sample_name

        report = ConsolidatedSampleReport(
            sample_id=sample_name,
            assembly_id=primary_assembly_id,
            organism=tax_meta.get("organism"),
            taxonomy=tax_meta.get("taxonomy") or [],
            strain=tax_meta.get("strain"),
            tax_id=tax_meta.get("tax_id"),
            created_at=datetime.now(timezone.utc).isoformat(),
            tools_detected=sorted(set(tools_detected)),
            total_consolidated_bgcs=len(consolidated),
            tier_summary=tier_counts,
            class_summary=class_counts,
            bgcs=consolidated,
            # The genes of the Gene Prediction sequence no BGC lists (T614): BGC Annotate annotates them too; ``None`` (not recorded) for any other input
            genes_outside_bgcs=self.merger.genes_outside_bgcs(assembly_recs, consolidated) if step_0 else None,
            starfish_captains=captains,
            # Gene Prediction's captain-family genes with their Pfam / starfish evidence (T621): the BGC Annotate role starship_machinery reads them
            starship_captain_candidates=starship_candidate_records(sample_dir, [c.gene_id for c in captains]) if step_0 else [],
            # Gene Prediction's Starship components, one per family locus of starfish's six families, each with its state (T628, board decision 72); ``None`` = not recorded
            starship_components=starship_component_records(sample_dir) if step_0 else None,
            # tool_runs (T141): what each parser that ran produced, so a tool that ran and called
            # nothing is not only a name in tools_detected.
            # captain_max_distance_bp (T192): the threshold `mobilome.nearest_captain` was kept under,
            # whichever path ran this (CLI, Snakemake, web), so the report says why a BGC has no captain.
            metadata={
                "total_raw_predictions": len(candidates),
                "tool_runs": tool_runs,
                "captain_max_distance_bp": self.merger.captain_max_distance_bp,
            },
        )
        if only_names is not None:
            report.metadata["only"] = only_names  # the scope of the read; absent: every directory
        if input_from_step:
            report.metadata.update(input_from_step)  # the input was an earlier step's output (T552): which step, and the hashes

        # Propagate sample organism and strain to every BGC: explicit sample metadata wins,
        # otherwise the report value only fills BGCs whose assembly record declared none.
        explicit = sample_metadata or {}
        for b in report.bgcs:
            if report.organism and (explicit.get("organism") or not b.organism):
                b.organism = report.organism
            if report.strain and (explicit.get("strain") or not b.strain):
                b.strain = report.strain

        if bigscape_meta is not None:
            link_bigscape_edges(report.bgcs, bigscape_meta.get("edges", []))
            if bigscape_meta.get("status") == "completed" and bigscape_meta.get("mibig_version"):
                bigscape_meta["bgcs_with_reference_family"] = sum(1 for b in report.bgcs if b.reference_family is not None)
            BigscapeMetadata.model_validate(bigscape_meta)  # the record the web reads (T64)
            report.metadata["bigscape"] = bigscape_meta
        MibigBlastMetadata.model_validate(mibig_meta)  # the record the web reads (T431)
        report.metadata["mibig_blast"] = mibig_meta
        # The rule every gene's ``detector_support`` followed and the type of each detector merged (T443 a)
        report.metadata["gene_support"] = gene_support_metadata(candidates).model_dump(mode="json")
        # The rule every BGC's core extent followed, with the two numbers it ran with (T443 b)
        report.metadata["core_extent"] = core_extent_metadata().model_dump(mode="json")
        # The rule every BGC's evidence tier followed, with the numbers it ran with (T443 part d)
        report.metadata["tier_rule"] = evidence_tier_metadata().model_dump(mode="json")
        if whole_record is not None:  # the rule of a Gene Prediction input and what it did (T589); absent for an input that did not come from Gene Prediction
            report.metadata["whole_starship_bgc"] = whole_record
        if step_0:  # the f-BGM calls of a Gene Prediction input kept as evidence (T641); absent for an input that did not come from Gene Prediction
            report.metadata[FBGM_EVIDENCE_KEY] = fbgm_evidence_metadata(fbgm_set_aside, enabled=fbgm_enabled).model_dump(mode="json")
        # The rule that decided which MIBiG hit may name a BGC, with the numbers it ran with (T479)
        report.metadata["mibig_label_rule"] = mibig_label_rule_metadata()
        # The rule every BGC's split followed and what it decided for each BGC that held two or more anchors (T443 c)
        report.metadata["split_rule"] = split_rule_metadata(
            self.merger.split_decisions, self.merger.split_parameters
        ).model_dump(mode="json")

        if step_0:  # Gene Prediction's flags on every gene of the input, in a BGC or not (T783); a genome input's genes keep ``None``
            attach_gene_prediction_flags(report, flags_by_locus_tag(sample_dir))
        if reporter and report.genes_outside_bgcs is not None:
            listed = sum(len(bgc.genes) for bgc in report.bgcs)
            reporter.progress(
                f"Gene Prediction sequence: {len(report.genes_outside_bgcs)} gene(s) outside every BGC besides the {listed} gene(s) the BGC(s) list; "
                "BGC Annotate annotates all of them",
                log_file=log_file,
            )

        # 4.5 Post-Consolidation CoreFinder execution: over all consolidated BGCs (one cluster GenBank each) or, with Gene Prediction, over each whole sequence (T614: always, whatever
        # the flags say; a sequence with more than 127 CDS is skipped with the reason recorded)
        if step_0 or (run_corefinder and not skip_corefinder and len(report.bgcs) > 0):
            self.run_and_integrate_corefinder(
                report=report,
                assembly_records=assembly_recs,
                sample_dir=sample_dir,
                target_out=target_out,
                sample_name=sample_name,
                reporter=reporter,
                log_file=log_file,
                corefinder_script=corefinder_script,
                model_dir=model_dir,
                threads=corefinder_threads,
                time_limit=limit,
                stages=stages,
                sequence_scope=step_0,
            )
            tier_counts = tier_summary(bgc.consensus_tier for bgc in report.bgcs)
            class_counts = {}
            for bgc in report.bgcs:
                class_counts[bgc.consensus_class] = class_counts.get(bgc.consensus_class, 0) + 1
            report.tier_summary = tier_counts
            report.class_summary = class_counts

        # The step's status level (T452): complete, degraded or failed, from the tool runs and the records of the MIBiG search,
        # BiG-SCAPE and CoreFinder above.
        report.step_status = mining_status(report, asked_tools)
        provenance.stamp_step(report.metadata, BGC_MINING)  # T651: the code that wrote this report; T745: and the environments and databases its pre-flight verified
        # T748: the mining tools whose rule is another process (Snakemake) recorded their own pre-flight beside their results; read here, nothing is probed
        toolchain.add_recorded_tools(report.metadata, BGC_MINING, [toolchain.read_tool_record(directory) for directory in tool_dirs.values()])
        # What this command was asked for, in the shape of a web job's record (T448); a web job replaces it with its own, written right after BGC Mining.
        report.metadata["parameters"] = self._command_parameters(
            report,
            asked_tools=asked_tools,
            mibig_run=run_mibig_blast and not skip_mibig_blast,
            mibig_evalue=mibig_evalue,
            bigscape_run=bigscape_runs,
            bigscape_cutoff=bigscape_cutoff,
            bigscape_classify=bigscape_classify,
            corefinder_run=run_corefinder and not skip_corefinder,
            step_0=step_0,
            cpus=agreed_cpus(mibig_threads, bigscape_cores, corefinder_threads),
        )
        if reporter:
            note = getattr(reporter, "note_status", None)  # the step's end line says it (PipelineReporter.complete_step)
            if note is not None:
                note(BGC_MINING, report.step_status)
            if log_file is not None and hasattr(reporter, "record"):
                reporter.record(log_file, f"BGC Mining {report.step_status.level}: {report.step_status.summary}")

        # 5. Load / Serialize: JSON, TSV, GFF3, and GenBank outputs
        # The file names follow the folder: `bgc_mining.<ext>` in layout 2's `c_step1_bgc_mining/` (T623), `fungi_bgc_consolidated.<ext>` in `consolidated/`.
        stem = "bgc_mining" if target_out.name == FOLDERS["bgc_mining"] else "fungi_bgc_consolidated"

        def mining_file(extension: str) -> Path:
            return target_out / f"{stem}.{extension}"

        self._export_json(report, mining_file("json"))
        self._export_tsv(report, mining_file("tsv"))
        self._export_gff3(report, mining_file("gff3"), gene_models_from_records((assembly_recs or {}).values()))

        if assembly_recs:
            gbk_out = mining_file("gbk")
            export_consolidated_genbank(assembly_recs, report, gbk_out)
            # One copy of each file (T620, T612 b): the byte-identical `<input stem>_consolidated.gbk` this once copied beside it is gone; nothing read it.
            if reporter:
                reporter.progress(
                    f"Exported augmented GenBank assembly with BGC Mining annotations to {gbk_out.name}",
                    log_file=log_file,
                )

        if reporter:
            reporter.progress(
                f"Consolidated {len(consolidated)} consensus BGC(s) ({tier_counts['multi_evidence']} multi_evidence, "
                f"{tier_counts['single_evidence']} single_evidence, {tier_counts['anchor_only']} anchor_only"
                + (f", {tier_counts['no_detector']} no_detector" if tier_counts.get("no_detector") else "")
                + f") in {target_out}",
                log_file=log_file,
            )

        return report

    def _command_parameters(
        self,
        report: ConsolidatedSampleReport,
        *,
        asked_tools: Sequence[str] | None,
        mibig_run: bool,
        mibig_evalue: float,
        bigscape_run: bool,
        bigscape_cutoff: float,
        bigscape_classify: str,
        corefinder_run: bool,
        step_0: bool,
        cpus: int | None,
    ) -> dict[str, Any]:
        """``metadata.parameters`` of a CLI or Snakemake consolidation (T448): the keys of a web job's ``bgc_mining`` section for what this command knows, with the values it ran with.

        A stage it did not run says so and carries no number (none was in force), as the web job's record does; an input that came from Gene Prediction never runs BiG-SCAPE
        and always runs CoreFinder over each whole sequence (T616, T614), and the record says that too.
        """
        mibig: dict[str, Any] = {"run": mibig_run}
        if mibig_run:
            mibig.update(
                evalue=mibig_evalue,
                min_perc_identity_exclusive=KCB_MIN_PERC_IDENTITY,
                min_seq_coverage_exclusive=KCB_MIN_SEQ_COVERAGE,
                min_query_hits_multi_gene_reference=KCB_MIN_QUERY_HITS,
                min_query_protein_length=MIN_QUERY_PROTEIN_LENGTH,
            )
        bigscape: dict[str, Any] = {"run": bigscape_run}
        if step_0:
            bigscape = {"run": False, "skipped_with_step_0": True, "reason": BIGSCAPE_STEP_0_REASON}
        elif bigscape_run:
            bigscape.update(
                cutoff=bigscape_cutoff,
                classify=bigscape_classify,
                hash_seed=BIGSCAPE_HASH_SEED,
                numpy_seed=BIGSCAPE_NUMPY_SEED,
                mibig_version=MIBIG_VERSION,
                gcf_min_genomes=GCF_MIN_GENOMES,
            )
        corefinder: dict[str, Any] = {"run": corefinder_run}
        if step_0:
            corefinder = {"run": True, "always_with_step_0": True, "scope": "sequence", "max_cds_per_input": window_cds_max()}
        return command_parameters(
            mining_tools=None if asked_tools is None else [str(tool) for tool in asked_tools],
            consolidation={
                "min_overlap_bp": self.merger.min_overlap_bp,
                "min_overlap_fraction": self.merger.min_overlap_fraction,
                "captain_max_distance_bp": self.merger.captain_max_distance_bp,
            },
            mibig_blast=mibig,
            bigscape=bigscape,
            corefinder=corefinder,
            cpus=cpus,
            tool_methods=recorded_tool_methods(report.bgcs, report.metadata),
        )

    @staticmethod
    def _only_names(
        sample_dir: Path, only: Iterable[str | Path] | None, label: str = "consolidate --only"
    ) -> list[str] | None:
        """``only`` as the names of its directories relative to ``sample_dir``, checked (T146).

        ``None`` stays ``None`` (no restriction). Raises what
        :func:`~funsuite_bgc_np.base.declared_directories` raises for a name that is missing,
        outside ``sample_dir`` or empty; ``label`` names the option in those messages
        (``mibig-blast --only``, T148).
        """
        if only is None:
            return None
        root = sample_dir.expanduser().resolve()
        return [
            directory.relative_to(root).as_posix()
            for directory in declared_directories(root, only, label)
        ]

    @staticmethod
    def _span_candidates(
        raw_bgcs: list[RawBGC], reporter: PipelineReporter | None, log_file: Path | None
    ) -> list[RawBGC]:
        """The predictions that locate a BGC on its scaffold: the candidates (T108).

        A prediction without a span is not a candidate BGC (:attr:`RawBGC.has_span`), so it is not
        searched against MIBiG, staged for BiG-SCAPE or merged; a warning names each one. Both
        consumers of the MIBiG search take their queries from this list, consolidation and
        :meth:`mibig_blast_sample`, so the summary of the second stands for the search of the
        first (T148: the query proteins must be the same).
        """
        candidates = [bgc for bgc in raw_bgcs if bgc.has_span]
        if len(candidates) < len(raw_bgcs):
            spanless = ", ".join(
                f"{bgc.tool_name}:{bgc.original_id}" for bgc in raw_bgcs if not bgc.has_span
            )
            _warn(
                reporter,
                f"{len(raw_bgcs) - len(candidates)} prediction(s) carry no span and are not "
                f"candidate BGCs (not searched against MIBiG, not staged for BiG-SCAPE): {spanless}.",
                log_file,
            )
        return candidates

    def extract_predictions(
        self,
        sample_dir: Path,
        sample_name: str,
        known_scaffolds: set[str],
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
        only: Iterable[str | Path] | None = None,
        tool_runs: dict[str, dict[str, Any]] | None = None,
        starfish_dir: Path | None = None,
        tool_dirs: dict[str, Path] | None = None,
    ) -> tuple[list[RawBGC], list[StarfishCaptain], list[str]]:
        """Extract: parse the predictions of every tool whose output lies under ``sample_dir``.

        Returns the raw BGCs, the starfish candidate captains and the names of the tools
        detected. Nothing is written.

        ``tool_runs``, when given, is filled with what each parser that ran produced (T141), by
        tool name: ``{"predictions": <number of raw predictions the parser returned>, "notes":
        [<sentence>, ...]}``. A tool is detected when its output was found and parsed, so one
        that predicted nothing is listed with ``predictions: 0``; the notes are the parser's own
        (:meth:`~funsuite_bgc_np.consolidation.parsers.base.BaseParser.run_notes`, e.g. the CASSIS
        anchors that gave no cluster) and, for starfish, how many candidate captains were read,
        since starfish calls no BGC. The values are counted here, from what the parsers returned:
        nothing is estimated.

        Only the mining tools' directories are read: the directories
        of other steps and of consolidation's own outputs (``base.NON_MINING_RESULT_DIRS``) are
        skipped, and so is ``corefinder/``, whose gene-role summaries locate no BGC and are read
        by :meth:`extract_corefinder_annotations` (T108).

        ``only`` names the directories below ``sample_dir`` to look in (T146,
        :func:`~funsuite_bgc_np.base.declared_directories`): each one and, as without ``only``, its
        immediate subdirectories are the candidates, so a tool directory the run does not declare
        is not read even when an earlier run left it there. The exclusions above still apply to a
        named directory (naming ``corefinder`` reads nothing from it). ``None`` reads every
        directory under ``sample_dir``. A directory that is missing or outside ``sample_dir`` is a
        ``FileNotFoundError`` / ``ValueError`` naming it.

        ``starfish_dir`` (T569) replaces the sample's own ``starfish/`` directory: the candidate captains are read from Gene Prediction's run with
        ``StarfishParser`` and the sample's own ``starfish/`` (an earlier BGC Mining run's) is not read.

        ``tool_dirs``, when given, is filled with the directory each parser read its results from, by tool name (T748): the consolidation reads the
        record of the tool's own pre-flight there (:func:`~funsuite_bgc_np.toolchain.read_tool_record`).

        ``known_scaffolds`` is the set of the assembly's record ids
        (:func:`~funsuite_bgc_np.consolidation.genome_io.assembly_record_ids`). Whatever spelling
        a tool wrote, every BGC's ``scaffold`` and every captain's ``contig`` leaves this method
        as the id of the record it belongs to (T107), resolved by
        :func:`~funsuite_bgc_np.consolidation.ontology.standardize_scaffold_name`, so two tools
        reporting one record can no longer end up on two "scaffolds". A name that matches no
        record stays as the tool wrote it, and so does one that matches several (with a warning).
        """
        raw_bgcs: list[RawBGC] = []
        captains: list[StarfishCaptain] = []
        tools_detected: list[str] = []

        # Find tool directories under sample_dir
        # Can be sample_dir/<tool>/ or sample_dir itself if tools are subfolders
        # Or nested under a sample subfolder (e.g. sample_dir/<subfolder>/<tool>)
        ignored_names = NON_MINING_RESULT_DIRS  # results of other steps and consolidation's own (T108)
        candidate_dirs: list[Path] = []
        # A layout-2 tree keeps the tools' folders in `c_step1_bgc_mining/tools/` (T623): that is where an unrestricted scan looks.
        scan_root = sample_dir / FOLDERS["bgc_mining"] / TOOLS_DIR if ResultsLayout(sample_dir).version == 2 else sample_dir
        top_level = (
            (scan_root.iterdir() if scan_root.is_dir() else iter(()))
            if only is None
            else declared_directories(sample_dir, only, "consolidate --only")
        )
        for d in top_level:
            if d.is_dir() and d.name.lower() not in ignored_names:
                candidate_dirs.append(d)
                try:
                    for sub in d.iterdir():
                        if sub.is_dir() and sub.name.lower() not in ignored_names:
                            candidate_dirs.append(sub)
                except OSError:
                    pass

        for parser in self.parsers:
            if isinstance(parser, StarfishParser) and starfish_dir is not None:
                # BGC Mining skipped starfish: Gene Prediction ran it on this input (T569). Same parser, Gene Prediction's run directory.
                if not parser.can_parse(starfish_dir):
                    raise FileNotFoundError(
                        f"Gene Prediction's starfish run directory {starfish_dir} holds no single-genome starfish manifest; run `funsuite gene-prediction --starfish` again"
                    )
                run_captains = [
                    StarfishCaptain.model_validate(c.model_dump())
                    for c in parser.parse_candidate_captains(starfish_dir, sample_name, known_scaffolds=known_scaffolds)
                ]
                captains.extend(run_captains)
                tools_detected.append(parser.tool_name)
                run_dir = os.path.relpath(starfish_dir, sample_dir)  # relative to the sample's results directory (a results tree is relocatable, T138)
                note = (
                    f"skipped in BGC Mining: starfish ran in Gene Prediction on this input; {len(run_captains)} candidate captain(s) read from "
                    f"{run_dir} (a single-genome run delimits no Starship element and calls no BGC)"
                )
                if tool_runs is not None:
                    tool_runs[parser.tool_name] = {"predictions": 0, "notes": [note], "ran_in_step": "gene_prediction", "run_dir": run_dir}
                if reporter:
                    reporter.progress(f"Read {len(run_captains)} starfish candidate captain(s) from Gene Prediction (starfish was skipped in BGC Mining)", log_file=log_file)
                continue
            # Check candidate directories by the parser's tool name and by any legacy result
            # directory name it declares (``BaseParser.output_dir_names``).
            names = [parser.tool_name.lower(), *(n.lower() for n in parser.output_dir_names)]
            matching_dirs = [d for d in candidate_dirs if any(n in d.name.lower() or d.name.lower() in n for n in names)]
            if not matching_dirs:
                # Also check direct folder name mapping
                slugs = [n.replace("-", "").replace("_", "") for n in names]
                matching_dirs = [d for d in candidate_dirs if any(s in d.name.lower().replace("-", "").replace("_", "") for s in slugs)]

            # Filter to directories that actually contain valid, parsable outputs
            valid_dirs = [d for d in matching_dirs if parser.can_parse(d)]
            if valid_dirs:
                # Prefer directories with more files / latest modification time
                valid_dirs.sort(key=lambda d: (len(list(d.iterdir())), d.stat().st_mtime), reverse=True)
                target_dir = valid_dirs[0]

                tools_detected.append(parser.tool_name)
                if tool_dirs is not None:
                    tool_dirs[parser.tool_name] = target_dir
                parsed = parser.parse(target_dir, sample_name, known_scaffolds=known_scaffolds)
                raw_bgcs.extend(parsed)
                run_record: dict[str, Any] = {"predictions": len(parsed), "notes": parser.run_notes()}
                if tool_runs is not None:
                    tool_runs[parser.tool_name] = run_record

                if reporter:
                    reporter.progress(
                        f"Parsed {len(parsed)} prediction(s) from {parser.tool_name}",
                        log_file=log_file,
                    )

                if isinstance(parser, StarfishParser):
                    # Candidate captains only: a single-genome run delimits no Starship element.
                    run_captains = [
                        StarfishCaptain.model_validate(c.model_dump())
                        for c in parser.parse_candidate_captains(
                            target_dir, sample_name, known_scaffolds=known_scaffolds
                        )
                    ]
                    captains.extend(run_captains)
                    # starfish calls no BGC, so "0 predictions" is its normal result: say what it read.
                    run_record["notes"].append(
                        f"{len(run_captains)} candidate captain(s) read (a single-genome run delimits "
                        "no Starship element and calls no BGC)"
                    )
                    if reporter:
                        reporter.progress(
                            f"Read {len(captains)} starfish candidate captain(s) (single-genome: "
                            "no Starship element boundaries)",
                            log_file=log_file,
                        )

        # The invariant, whichever parsers ran: one spelling per assembly record. Parsers resolve
        # names themselves (some also read them from file names); this is the single place that
        # guarantees the outcome.
        for bgc in raw_bgcs:
            bgc.scaffold = standardize_scaffold_name(bgc.scaffold, known_scaffolds)
        for captain in captains:
            captain.contig = standardize_scaffold_name(captain.contig, known_scaffolds)

        return raw_bgcs, captains, tools_detected

    def extract_corefinder_annotations(
        self,
        sample_dir: Path,
        sample_name: str,
        known_scaffolds: set[str],
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
    ) -> list[RawBGC]:
        """The gene roles of ``<sample_dir>/corefinder/``, the ``corefinder_annotation`` rule's output.

        That directory annotates the antiSMASH regions of the sample (``funsuite corefinder``):
        one summary record per region with the role of each of its genes, and no coordinates. Its
        records are annotations, not predictions, so they are returned apart from
        :meth:`extract_predictions`' candidates and reach only the merger, which sets the role
        of a gene a consolidated BGC holds (``ConsensusMerger.merge(annotations=...)``). In the
        Snakemake route consolidation does not run CoreFinder itself
        (``consolidate_sample(run_corefinder=False)``), so this is the only way the rule's output
        reaches the report; ``funsuite consolidate --run-corefinder`` integrates its own run
        instead (:meth:`integrate_corefinder_results`).

        A run that is not the annotation of the regions ``<sample_dir>/antismash/`` holds now (made
        from other files, or from none, or written before T105) is a stale file: it is reported
        with the reason and not read (:func:`~funsuite_bgc_np.corefinder.corefinder_annotation_problem`).
        """
        from ..corefinder import corefinder_annotation_problem

        cf_dir = ResultsLayout(sample_dir).tool_dir("bgc_mining", "corefinder")
        parser = CoreFinderParser()
        if not parser.can_parse(cf_dir):
            return []
        problem = corefinder_annotation_problem(cf_dir, sample_name, sample_dir)
        if problem is not None:
            _warn(reporter, f"Not reading the CoreFinder annotation in {cf_dir}: {problem}.", log_file)
            return []
        records = parser.parse(cf_dir, sample_name, known_scaffolds=known_scaffolds)
        if reporter:
            reporter.progress(
                f"Read the CoreFinder gene roles of {len(records)} antiSMASH region(s) from {cf_dir} "
                "(annotations: not candidate BGCs)",
                log_file=log_file,
            )
        return records

    def mibig_blast_sample(
        self,
        sample_results_dir: str | Path,
        output_dir: str | Path,
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
        mibig_db_dir: str | Path | None = None,
        mibig_evalue: float = TOOL_DEFAULTS["mibig_blast"]["evalue"],
        mibig_threads: int | None = None,
        timeout_min: float | None = None,
        only: Iterable[str | Path] | None = None,
    ) -> Path:
        """``funsuite mibig-blast`` / the ``mibig_blast`` rule: the MIBiG search alone.

        ``timeout_min`` (``--timeout-min``; default ``TOOL_TIMEOUTS_MIN["mibig_blast"]``) bounds
        the DIAMOND run (T88).

        Parses the sample's tool predictions and locates its genome as
        :meth:`consolidate_sample` does, runs
        :func:`~funsuite_bgc_np.mibig_blast.annotate_raw_bgcs_with_mibig` and writes only its
        summary (``<sample>_mibig_blast.tsv`` / ``.json``) into ``output_dir`` itself: no
        consensus merge and no ``consolidated/`` set. Every MIBiG error propagates.

        The candidates searched are those :meth:`consolidate_sample` searches: the same directories
        (``only``) and, of the predictions read, the ones that carry a span
        (:meth:`_span_candidates`). Both must hold for consolidation to reuse this summary (its
        ``queries_sha256`` is that of the query proteins).

        ``only`` (``funsuite mibig-blast --only DIR[,DIR...]``, T148) has the meaning it has for
        :meth:`consolidate_sample` (T146): only the named directories below ``sample_results_dir``
        (names or paths relative to it) are read for tool predictions, so a tool directory an
        earlier run left there and the ``mibig_blast`` rule does not declare is not searched as a
        current result. A directory that is missing or lies outside the sample is an error naming
        it, raised before the genome is loaded and before anything is written. ``None`` (the
        default) reads every tool directory present. The names are recorded as ``search["only"]``
        of the summary (:func:`~funsuite_bgc_np.mibig_blast.annotate_raw_bgcs_with_mibig`).

        Returns:
            Path: the summary JSON.
        """
        sample_dir = Path(sample_results_dir).expanduser().resolve()
        # A wrong `only` fails before the genome is loaded or anything is written (T148).
        only_names = self._only_names(sample_dir, only, "mibig-blast --only")
        sample_name = extract_sample_name(sample_dir)
        out_dir = Path(output_dir).expanduser().resolve()

        sources = resolve_sample_genome_sources(sample_dir=sample_dir, sample_name=sample_name)
        assembly_recs, _orig_name, _was_synthesized = load_or_synthesize_genome_records(sources)
        known_scaffolds = assembly_record_ids(assembly_recs) or {sample_name}
        raw_bgcs, _captains, _tools = self.extract_predictions(
            sample_dir, sample_name, known_scaffolds, reporter=reporter, log_file=log_file, only=only_names
        )
        candidates = self._span_candidates(raw_bgcs, reporter, log_file)

        diagnostics: dict[str, Any] = {}
        count = annotate_raw_bgcs_with_mibig(
            raw_bgcs=candidates,
            assembly_records=assembly_recs,
            output_dir=out_dir,
            sample_name=sample_name,
            reporter=reporter,
            custom_db_dir=Path(mibig_db_dir) if mibig_db_dir else None,
            evalue=mibig_evalue,
            threads=mibig_threads,
            time_limit=TimeLimit.start("mibig_blast", timeout_min, tool=f"DIAMOND (MIBiG search of {sample_name})"),
            diagnostics=diagnostics,
            only=only_names,
        )
        _tsv, summary_json = mibig_summary_paths(out_dir, sample_name)
        if reporter:
            found = (
                describe_mibig_search(diagnostics)
                if diagnostics
                else f"MIBiG search: {count} of {len(candidates)} candidate BGC(s) ranked"
            )
            reporter.progress(f"{found}; summary written to {summary_json}", log_file=log_file)
        return summary_json

    def _export_json(self, report: ConsolidatedSampleReport, output_file: Path) -> None:
        """Write validated JSON database strictly matching schema."""
        with open(output_file, "w", encoding="utf-8") as fh:
            fh.write(report.model_dump_json(indent=2))

    def _export_tsv(self, report: ConsolidatedSampleReport, output_file: Path) -> None:
        """Write tabular summary of consolidated BGCs (:func:`write_consolidated_tsv`)."""
        write_consolidated_tsv(report, output_file)

    def _export_gff3(self, report: ConsolidatedSampleReport, output_file: Path, gene_models: Mapping[str, GeneModel] | None = None) -> None:
        """Write GFF3 feature track for genome browsers (:func:`write_consolidated_gff3`)."""
        write_consolidated_gff3(report, output_file, gene_models=gene_models)

    def run_and_integrate_bigscape(
        self,
        output_dir: Path,
        raw_bgcs: list[RawBGC],
        assembly_records: dict[str, Any] | None,
        sample_name: str,
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
        bigscape_cores: int | None = None,
        bigscape_cutoff: float = TOOL_DEFAULTS["bigscape"]["cutoff"],
        bigscape_classify: str = TOOL_DEFAULTS["bigscape"]["classify"],
        time_limit: TimeLimit | None = None,
        stages: ConsolidationStages | None = None,
        genomes: int = 1,
    ) -> dict[str, Any]:
        """Stage candidate BGCs, execute BiG-SCAPE 2, and annotate raw_bgcs with their family.

        ``genomes`` is how many genomes the staged candidates come from: one, here, because a consolidation reads one
        assembly (T451, decision 56). Below :data:`~funsuite_bgc_np.bigscape.GCF_MIN_GENOMES` the families are not written
        as ``gcf_id``; the run is compared with the pinned MIBiG set and every BGC gets the entries of its family as
        ``reference_family``.


        ``output_dir`` is the consolidation's own output directory (``consolidated/``): the
        candidates are staged into ``<output_dir>/predicted_bgcs/`` and BiG-SCAPE writes into
        ``<output_dir>/bigscape/`` (T105), never into ``<sample>/bigscape/``, the output of
        ``funsuite bigscape`` and the ``bigscape_clustering`` rule. A finished run there is
        reused only when its manifest records the same run (:func:`run_bigscape`'s cache key: label,
        cutoff, classify mode, mix and singleton flags, Pfam and reference paths, BiG-SCAPE version
        and the SHA-256 of every staged record). The rule's runs (label ``funsuite``, the whole
        sample directory as input) can never be that run, so its directory is not read.

        Returns the ``report.metadata["bigscape"]`` record: ``status: "completed"`` with the
        run (label, cutoff, classify mode, version, ``output_dir``), the family count and the
        below-cutoff edges of the run's network files, or ``status: "skipped"`` with a reason
        when no candidate could be staged. Errors of BiG-SCAPE or of its output contract propagate.

        ``stages`` (what :meth:`consolidate_sample` passes) is told when the BiG-SCAPE run starts, once
        something was staged for it, and when it and its results' integration have succeeded (T153).
        """
        stages = stages or ConsolidationStages(None)
        staging_dir = output_dir / "predicted_bgcs"
        staging = stage_predicted_bgcs(
            raw_bgcs=raw_bgcs,
            assembly_records=assembly_records,
            staging_dir=staging_dir,
        )
        staged_files = staging.files
        if reporter:
            for stem, skipped in staging.skipped_cds.items():
                reporter.warning(
                    f"{stem}: {len(skipped)} CDS left out of the BiG-SCAPE input: {'; '.join(skipped)}",
                    log_file=log_file,
                )
        if not staged_files:
            reason = "no candidate BGC has a GenBank file or an assembly scaffold to stage"
            if reporter:
                reporter.warning(f"BiG-SCAPE skipped: {reason}.", log_file=log_file)
            return {"status": "skipped", "reason": reason}

        # The stage's own tool log takes the lines of the run unless the caller (``funsuite
        # consolidate``) gave one, as a mining tool's log takes its own.
        stage_log = stages.start(STAGE_BIGSCAPE)
        log_file = log_file or stage_log
        run = run_bigscape(
            input_dir=staging_dir,
            output_dir=output_dir / "bigscape",
            cores=bigscape_cores,
            cutoff=bigscape_cutoff,
            classify=bigscape_classify,
            label=CANDIDATES_LABEL,
            reporter=reporter,
            log_file=log_file,
            time_limit=time_limit,
            mibig_version=MIBIG_VERSION,
        )
        gcf_map, edges = parse_bigscape_results(
            run.output_dir, cutoff=run.cutoff, run_label=run.run_label, mix=run.mix
        )
        staged_stems = [path.stem for path in staged_files]
        own_edges, reference_edges = split_reference_edges(edges, staged_stems)
        report_gcf = genomes >= GCF_MIN_GENOMES
        method = f"upstream:big-scape@{run.version}"
        reference_members = reference_family_members(gcf_map, reference_edges, staged_stems) if run.mibig_version else {}
        annotated = annotate_raw_bgcs_with_bigscape(
            raw_bgcs,
            gcf_map,
            report_gcf=report_gcf,
            reference_members=reference_members,
            reference_run={"method": method, "mibig_version": run.mibig_version, "cutoff": run.cutoff},
        )
        gcf_count = len({gcf_map[stem] for stem in staged_stems if stem in gcf_map})
        reference_entries = len({m["accession"] for members in reference_members.values() for m in members})
        if reporter:
            reporter.progress(
                f"BiG-SCAPE {run.version} placed {annotated} of {len(staged_files)} candidate BGC(s) "
                f"in {gcf_count} famil{'y' if gcf_count == 1 else 'ies'} at cutoff {run.cutoff}; the rest are singletons. "
                + (
                    f"{len(reference_members)} candidate(s) share a family with {reference_entries} MIBiG {run.mibig_version} "
                    "entr" + ("y" if reference_entries == 1 else "ies") + "."
                    if run.mibig_version
                    else "No MIBiG references were compared."
                )
                + ("" if report_gcf else " One genome: no gcf_id is reported."),
                log_file=log_file,
            )
        stages.complete(STAGE_BIGSCAPE)
        return {
            "status": "completed",
            "method": method,
            "reused": run.reused,
            "output_dir": str(run.output_dir),
            "run_label": run.run_label,
            "cutoff": run.cutoff,
            "classify": run.classify,
            "mix": run.mix,
            "records_staged": len(staged_files),
            "cds_skipped": staging.cds_skipped,
            "records_in_gcfs": annotated,
            "gcf_count": gcf_count,
            "edges": own_edges,
            "genomes": genomes,
            "gcf_reported": report_gcf,
            "gcf_reason": None if report_gcf else SINGLE_GENOME_GCF_REASON,
            "mibig_version": run.mibig_version,
            "reference_set": MIBIG_REFERENCE_SET if run.mibig_version else None,
            "reference_entries": reference_entries if run.mibig_version else None,
        }

    def run_and_integrate_corefinder(
        self,
        report: ConsolidatedSampleReport,
        assembly_records: dict[str, Any],
        sample_dir: Path,
        target_out: Path,
        sample_name: str,
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
        corefinder_script: str | Path | None = None,
        model_dir: str | Path | None = None,
        threads: int | None = None,
        time_limit: TimeLimit | None = None,
        stages: ConsolidationStages | None = None,
        sequence_scope: bool = False,
    ) -> None:
        """Export CoreFinder's inputs and run it post-consolidation: one cluster GenBank per consolidated BGC, or, with ``sequence_scope``, the whole Gene Prediction sequence.

        **Cluster scope (the default; a genome input).** The clusters go to ``<target_out>/clusters/`` and the run to ``<target_out>/corefinder/``,
        the consolidation's own output, never to ``<sample_dir>/corefinder/``, the output of
        ``funsuite corefinder`` and the ``corefinder_annotation`` rule (T105). A completed run is
        reused only when its summary records the run about to be made
        (:func:`~funsuite_bgc_np.corefinder.reusable_corefinder_run`: the same cluster files by
        name and SHA-256, BGC-Finder commit, classifier and ESM-2 revisions): this
        consolidation's earlier run first, then one in ``<sample_dir>/corefinder/``, which is
        only read. A completed run that records another run (or none, written before T105) is
        reported with the reason and not used.

        **Sequence scope (T614: with Gene Prediction CoreFinder always runs, and its input is the sequence).** One input per sequence of the assembly, the whole record with
        every CDS (``<target_out>/sequences/<record id>.gbk``, :func:`~funsuite_bgc_np.consolidation.genome_io.export_sequence_genbanks`), run into the same
        ``<target_out>/corefinder/`` and reused by the same rule (only this consolidation's own earlier run: the ``corefinder_annotation`` rule's run is of
        antiSMASH regions). **A sequence with more than** :data:`~funsuite_bgc_np.corefinder.MAX_CDS_PER_INPUT` **CDS (the published classifier scores at most 127) is read in
        non-overlapping windows** (T637, the user's decision of 2026-11-01: ``<record id>__w<k>.gbk``, ``ceil(n / 127)`` windows of consecutive CDS as equal as possible,
        :mod:`~funsuite_bgc_np.consolidation.corefinder_windows`), each window one input, so every gene is labelled once by its window; the run record's input list then
        names the windows, and the reuse rule covers them. CoreFinder's labels reach every gene of the sequence, the genes of the BGCs and the
        genes no BGC lists (:meth:`integrate_corefinder_sequence_results`); the product class of a sequence read as one input is the sequence's (of a windowed one, each
        window's, as evidence of that window), and a BGC a detector called takes the answer of the input(s) its genes lie in as one ``CoreFinder`` tool prediction
        (``metadata.scope`` ``whole_sequence`` or ``window``) and, when its detectors said ``Other``, as its class only when CoreFinder labelled one of its genes
        ``biosynthetic`` (T642; with windows, the windows holding them agree); the BGC no detector called keeps it as evidence only (T611). No cluster is exported.

        The outcome is recorded in ``report.metadata["corefinder"]`` as ``{"status":
        "completed" | "skipped" | "failed", ...}``; a completed one names the run it integrated
        in ``output_dir`` and, when it was reused rather than made here, in ``reused_from``; the sequence scope adds ``scope`` ``sequence`` and
        ``sequences`` (what became of each sequence). Missing packages or assets are a pre-flight failure and propagate (never a silent
        fallback). A failure of the upstream run itself (or of its output contract) and a summary
        the run wrote that cannot be read (:class:`CoreFinderSummaryError`, T114: truncated or
        corrupt) are recorded as ``failed`` with the message, and the consolidated output is
        written without CoreFinder evidence. ``bgcs_evidence_only`` (only when above 0) counts the
        BGCs no detector called, whose CoreFinder answer is kept as evidence only (T611).

        ``stages`` (what :meth:`consolidate_sample` passes) is told when the CoreFinder run starts,
        after the checks that can end the stage without running it (nothing to classify, a reusable run),
        and when the run and the reading of its summary have succeeded: a failure recorded as ``failed``
        is never reported as completed (T153).
        """
        stages = stages or ConsolidationStages(None)
        if not sequence_scope and not report.bgcs:
            return

        import subprocess

        from ..corefinder import (
            MAX_CDS_PER_INPUT,
            annotate_with_corefinder,
            corefinder_run_record,
            corefinder_summary_paths,
            find_corefinder_inputs,
            is_corefinder_complete,
            locate_corefinder_assets,
            reusable_corefinder_run,
            verify_corefinder_dependencies,
        )

        scope_record: dict[str, Any] = {}
        sequence_inputs: dict[str, str] = {}
        windows: dict[str, SequenceWindow] = {}
        sequence_lengths: dict[str, int] = {record.id: len(record.seq) for record in assembly_records.values()} if sequence_scope else {}
        skipped_sequences: list[CorefinderSequenceRun] = []
        if sequence_scope:
            # 1. One GenBank per sequence of the assembly (T614), the whole record: CoreFinder's input is the sequence, never a cluster
            sequence_export = export_sequence_genbanks(assembly_records, target_out)
            if reporter:
                for record_id, dropped in sequence_export.dropped_cds.items():
                    reporter.warning(
                        f"{record_id}: {len(dropped)} CDS without a derivable translation removed from CoreFinder input: {'; '.join(dropped)}",
                        log_file=log_file,
                    )
            for record_id, why in sequence_export.excluded.items():
                skipped_sequences.append(
                    CorefinderSequenceRun(sequence_id=record_id, cds_count=0, cap=MAX_CDS_PER_INPUT, status="skipped", reason=f"{why}; CoreFinder is not run on it")
                )
            cluster_files = []
            for file, record_id in sequence_export.files.items():
                cluster_files.append(file)
                sequence_inputs[_corefinder_region_name(file)] = record_id
            windows = {_corefinder_region_name(window.path): window for record_windows in sequence_export.windows.values() for window in record_windows}
            scope_record = {"scope": "sequence"}
            if not cluster_files:
                reason = "; ".join(run.reason or "" for run in skipped_sequences) or "no sequence carries a CDS with a translation"
                report.metadata["corefinder"] = {
                    "status": "skipped",
                    "reason": reason,
                    **scope_record,
                    "sequences": [run.model_dump(mode="json") for run in skipped_sequences],
                }
                if reporter:
                    reporter.warning(f"CoreFinder skipped: {reason}.", log_file=log_file)
                return
            clusters_dir = target_out / SEQUENCES_DIR
        else:
            # 1. Export individual cluster GenBanks for all consolidated BGCs
            clusters_dir = target_out / CLUSTERS_DIR
            export = export_cluster_genbanks(
                assembly_records=assembly_records,
                bgcs=report.bgcs,
                output_dir=target_out,
            )
            cluster_files = export.usable
            if reporter:
                for excluded_file, why in export.excluded.items():
                    reporter.warning(
                        f"{excluded_file.stem} excluded from CoreFinder input ({why}); "
                        f"written to {excluded_file.parent.name}/ for inspection only",
                        log_file=log_file,
                    )
                for cluster_id, dropped in export.dropped_cds.items():
                    reporter.warning(
                        f"{cluster_id}: {len(dropped)} CDS without a derivable translation removed "
                        f"from CoreFinder input: {'; '.join(dropped)}",
                        log_file=log_file,
                    )
            if not cluster_files:
                reason = "no cluster GenBank carries a CDS with a translation"
                report.metadata["corefinder"] = {"status": "skipped", "reason": reason}
                if reporter:
                    reporter.warning(f"CoreFinder skipped: {reason}.", log_file=log_file)
                return

        cf_dir = target_out / "corefinder"

        # 2. Pre-flight: packages and assets must be present (verification only, no downloads)
        verify_corefinder_dependencies()
        assets = locate_corefinder_assets(corefinder_script, model_dir)
        # What BGC-Finder reads (clusters/, or the sequence files), as annotate_with_corefinder finds it
        inputs = list(cluster_files) if sequence_scope else find_corefinder_inputs(clusters_dir)
        record = corefinder_run_record(inputs, assets)

        # 3. Reuse a completed run only when it records this very run (T105): this
        # consolidation's own earlier run, else one in the corefinder_annotation rule's output,
        # which is only read (a run over a sequence is never one of antiSMASH's regions).
        for candidate in ((cf_dir,) if sequence_scope else (cf_dir, ResultsLayout(sample_dir).tool_dir("bgc_mining", "corefinder"))):
            if not is_corefinder_complete(candidate, sample_name):
                continue
            earlier, why = reusable_corefinder_run(candidate, sample_name, record)
            if earlier is None:
                _warn(reporter, f"Not reusing the CoreFinder run in {candidate}: {why}.", log_file)
                continue
            if reporter:
                reporter.progress(
                    f"Reused the CoreFinder run in {candidate}: same {len(record['inputs'])} "
                    f"{'sequence' if sequence_scope else 'cluster'} GenBank file(s), BGC-Finder commit, classifier and ESM-2 revisions",
                    log_file=log_file,
                )
            if sequence_scope:
                sequence_runs = self.integrate_corefinder_sequence_results(
                    report, earlier, sequence_inputs, sequence_lengths=sequence_lengths, windows=windows, reporter=reporter, log_file=log_file
                )
                enriched = sum(1 for run in sequence_runs if run.status == "ran")
                report.metadata["corefinder"] = {
                    "status": "completed",
                    "reused": True,
                    "reused_from": str(candidate),
                    "output_dir": str(candidate),
                    "bgcs_enriched": enriched,
                    **_evidence_only_count(report),
                    **scope_record,
                    "sequences": [run.model_dump(mode="json") for run in [*sequence_runs, *skipped_sequences]],
                }
                return
            enriched = self.integrate_corefinder_results(
                report, earlier, reporter=reporter, log_file=log_file
            )
            report.metadata["corefinder"] = {
                "status": "completed",
                "reused": True,
                "reused_from": str(candidate),
                "output_dir": str(candidate),
                "bgcs_enriched": enriched,
                **_evidence_only_count(report),
            }
            return

        # With a log of its own ``annotate_with_corefinder`` does not start a tool of its own (it did,
        # as "CoreFinder (<sample>)", whenever it was given none): this stage is the job's CoreFinder
        # tool (T153).
        stage_log = stages.start(STAGE_COREFINDER)
        log_file = log_file or stage_log
        if reporter and log_file:
            reporter.progress(
                f"Running post-consolidation CoreFinder across {len(cluster_files)} "
                f"{'sequence' if sequence_scope else 'cluster'}(s) into {cf_dir}...",
                log_file=log_file,
            )

        # 4. Run the upstream tool; its own failures are recorded, not hidden. The output
        # directory given is target_out: annotate_with_corefinder resolves it to
        # <target_out>/corefinder (a path already ending in corefinder/ under a sample directory
        # would be redirected to <sample>/corefinder/).
        try:
            manifest = annotate_with_corefinder(
                clusters_dir,
                output_dir=target_out,
                corefinder_script=corefinder_script,
                model_dir=model_dir,
                reporter=reporter,
                log_file=log_file,
                time_limit=time_limit,
                threads=threads,
                sample_name=sample_name,
                reuse_completed=False,
                inputs=inputs if sequence_scope else None,
            )
        except (RuntimeError, subprocess.CalledProcessError, FileNotFoundError) as exc:
            _record_corefinder_failure(report, cf_dir, exc, reporter, log_file)
            if sequence_scope:
                report.metadata["corefinder"].update(scope_record)
            return
        if Path(manifest).parent != cf_dir:
            raise RuntimeError(f"CoreFinder wrote its run to {Path(manifest).parent}, not to {cf_dir}.")
        _tsv, summary_json = corefinder_summary_paths(cf_dir, sample_name)
        # A summary the run just wrote that cannot be read (truncated, corrupt) is a failed run
        # with its message, not a completed one with nothing to enrich (T114).
        try:
            if sequence_scope:
                sequence_runs = self.integrate_corefinder_sequence_results(
                    report, summary_json, sequence_inputs, sequence_lengths=sequence_lengths, windows=windows, reporter=reporter, log_file=log_file
                )
                enriched = sum(1 for run in sequence_runs if run.status == "ran")
            else:
                enriched = self.integrate_corefinder_results(
                    report, summary_json, reporter=reporter, log_file=log_file
                )
        except CoreFinderSummaryError as exc:
            _record_corefinder_failure(report, cf_dir, exc, reporter, log_file)
            if sequence_scope:
                report.metadata["corefinder"].update(scope_record)
            return
        report.metadata["corefinder"] = {
            "status": "completed",
            "reused": False,
            "reused_from": None,
            "output_dir": str(cf_dir),
            "bgcs_enriched": enriched,
            **_evidence_only_count(report),
            **scope_record,
            **({"sequences": [run.model_dump(mode="json") for run in [*sequence_runs, *skipped_sequences]]} if sequence_scope else {}),
        }
        stages.complete(STAGE_COREFINDER)

    @staticmethod
    def _corefinder_regions(
        corefinder_source: Path | dict[str, Any],
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
    ) -> tuple[dict[str, dict[str, Any]], str | None]:
        """``(regions, method)`` of a CoreFinder summary given as :meth:`integrate_corefinder_results` takes it (a summary dict, a ``.json`` / ``.tsv`` file or a
        directory); ``regions`` is empty, after a warning, when there is nothing to integrate. ``CoreFinderSummaryError`` for a source that cannot be read."""
        regions_data: dict[str, dict[str, Any]] = {}
        # Provenance written by annotate_with_corefinder (upstream:bgc-finder@<commit>);
        # absent for TSV/pickle inputs, which carry no version.
        method_label: str | None = None
        nothing_to_integrate = "it lists no region"

        if isinstance(corefinder_source, dict):
            regions_data = corefinder_source.get("regions", corefinder_source)
            if "regions" in corefinder_source:
                method_label = corefinder_source.get("method")
            source_name = "the CoreFinder summary"
        else:
            p = Path(corefinder_source).expanduser().resolve()
            source_name = str(p)
            if p.is_file():
                suffix = p.suffix.lower()
                if suffix == ".json":
                    regions_data, method_label = _read_corefinder_json(p)
                elif suffix == ".tsv":
                    regions_data = _read_corefinder_tsv(p)
                else:
                    raise CoreFinderSummaryError(
                        f"CoreFinder source {p} is not a summary: expected a .json or .tsv file, or a directory"
                    )
            elif p.is_dir():
                json_files = sorted(p.glob("*_corefinder_summary.json"))
                tsv_files = sorted(p.glob("*_corefinder_summary.tsv"))
                pkl_files = sorted(p.glob("*_annotations.pkl"))
                if json_files:
                    regions_data, method_label = _read_corefinder_json(json_files[0])
                if not regions_data and tsv_files:
                    regions_data = _read_corefinder_tsv(tsv_files[0])
                if not regions_data and pkl_files:
                    regions_data = _read_corefinder_pickles(p)
                if not (json_files or tsv_files or pkl_files):
                    nothing_to_integrate = (
                        "it holds no *_corefinder_summary.json / .tsv and no *_annotations.pkl"
                    )
            else:
                raise CoreFinderSummaryError(f"CoreFinder source {p} does not exist")

        if not regions_data:
            _warn(
                reporter,
                f"CoreFinder: nothing to integrate from {source_name}: {nothing_to_integrate}",
                log_file,
            )

        return regions_data, method_label

    def integrate_corefinder_sequence_results(
        self,
        report: ConsolidatedSampleReport,
        corefinder_source: Path | dict[str, Any],
        inputs: Mapping[str, str],
        *,
        sequence_lengths: Mapping[str, int],
        windows: Mapping[str, SequenceWindow] | None = None,
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
    ) -> list[CorefinderSequenceRun]:
        """Merge a CoreFinder run over Gene Prediction sequences into ``report`` (T614): one :class:`CorefinderSequenceRun` per sequence it labelled.

        ``inputs`` maps a region of the summary (the stem of an input's GenBank) to the id of the record, ``sequence_lengths`` the id to the record's length in bp, and
        ``windows`` (T637) the region of each window of a long sequence to its :class:`SequenceWindow`: a sequence of at most 127 CDS is one input (its region has no
        window), a longer one is several, each read by CoreFinder as one sequence of at most 127 CDS. CoreFinder's labels reach **every gene of the sequence**
        (:func:`apply_corefinder_labels`: the genes of the consolidated BGCs on it, and the genes no BGC lists, ``report.genes_outside_bgcs``), each by the input that holds it
        (a gene of a windowed sequence records its window in ``annotations["corefinder_window"]``).

        Its product class is a property of **the input**: the sequence's, or, for a windowed sequence, each window's (evidence of that window; no class is derived for the
        sequence, T637 D3). Each BGC on the sequence takes the answer of the input(s) it lies in as a BGC of a genome input takes the answer of its own cluster (the user's
        decisions of 2026-10-31, "Yes, for detector BGCs", and 2026-11-01, T642 D1 = B; the same rule as :meth:`integrate_corefinder_results`,
        :func:`evidence_only_reason`, :func:`corefinder_names_the_class`):

        * a BGC a detector called gets one ``CoreFinder`` entry in ``tool_predictions``. **Its input is the whole sequence, or, with windows, the window(s) holding the BGC's
          ``biosynthetic`` genes (else the windows holding any of its genes)**, so ``raw_class`` is that input's class (the classes of several windows, each once, joined by
          ``", "``) and the span is that input's. When its detectors said ``Other`` the class replaces ``Other`` **only when CoreFinder labelled at least one gene of the BGC
          exactly** ``biosynthetic`` **and the windows holding those genes agree on the class** (T642: the input is larger than the BGC, so its class describes genes the BGC
          does not hold); otherwise the entry stays evidence, ``class_replaced`` ``false`` and ``class_kept_as_evidence`` the reason, and the BGC keeps its detectors'
          class. The entry says it is not a per-BGC call: its ``original_id`` is the sequence's id, its span is the input's (the sequence's ``1`` to the record's length, or the
          window(s)': the span CoreFinder read; the BGC's span would say CoreFinder delimited the BGC, which it never does) and ``metadata`` carries ``scope``
          ``whole_sequence`` or ``window`` (with ``windows``, the indices of the windows it is the answer of, and ``window_count``), ``sequence_id``, ``sequence_length`` and
          ``class_replaced``; its ``core_genes`` / ``tailoring_genes`` are the BGC's own genes it labelled;
        * a BGC no detector called (the whole-sequence BGC, or any BGC with no detector among its predictions) keeps the answer as evidence only (T611), as its
          ``metadata["corefinder_evidence"]`` record with the sequence's id: no prediction, no class.

        A region of the summary that is no sequence of this run is left out with a warning.
        """
        from ..corefinder import MAX_CDS_PER_INPUT
        from .ontology import standardize_product_class

        regions_data, method_label = self._corefinder_regions(corefinder_source, reporter, log_file)
        windows = windows or {}
        by_record: dict[str, list[_CorefinderInput]] = {}
        for region_name, entry in regions_data.items():
            record_id = inputs.get(region_name)
            if record_id is None:
                _warn(reporter, f"CoreFinder: the region {region_name} of its summary is no sequence of this run; not integrated.", log_file)
                continue
            product = str(entry.get("product", "Other"))
            function_of = {
                g.get("locus_tag"): g.get("gene_function", "")
                for g in entry.get("genes", [])
                if isinstance(g, dict) and g.get("locus_tag")
            }
            by_record.setdefault(record_id, []).append(
                _CorefinderInput(
                    window=windows.get(region_name),
                    product=product,
                    mapped=standardize_product_class(product) if product else "Other",
                    core=frozenset(entry.get("core_genes", [])),
                    tailoring=frozenset(entry.get("tailoring_genes", [])),
                    function_of=function_of,
                    cds_count=int(entry.get("cds_count") or 0),
                )
            )
        runs: list[CorefinderSequenceRun] = []
        predicted = replaced = kept_as_evidence = 0
        for record_id, units in by_record.items():
            units.sort(key=lambda unit: unit.window.index if unit.window else 0)
            windowed = any(unit.window is not None for unit in units)
            scope = COREFINDER_WINDOW_SCOPE if windowed else COREFINDER_WHOLE_SEQUENCE_SCOPE
            core = set().union(*(unit.core for unit in units))
            tailoring = set().union(*(unit.tailoring for unit in units))
            function_of = {tag: label for unit in units for tag, label in unit.function_of.items()}
            on_sequence = [bgc for bgc in report.bgcs if bgc.scaffold == record_id]
            outside = [gene for gene in report.genes_outside_bgcs or [] if gene.scaffold == record_id]
            in_bgcs = outside_labelled = 0
            for unit in units:  # each gene is labelled by the input that holds it (a locus tag is in one window only)
                index = unit.window.index if unit.window else None
                in_bgcs += sum(apply_corefinder_labels(bgc.genes, set(unit.core), set(unit.tailoring), unit.function_of, index) for bgc in on_sequence)
                outside_labelled += apply_corefinder_labels(outside, set(unit.core), set(unit.tailoring), unit.function_of, index)
            sequence_length = int(sequence_lengths[record_id])
            for bgc in on_sequence:
                # one CoreFinder answer per BGC, whatever an earlier run left
                bgc.tool_predictions[:] = [p for p in bgc.tool_predictions if p.tool_name.lower() != "corefinder"]
                bgc.metadata.pop(COREFINDER_EVIDENCE_KEY, None)
                bgc_tags = {g.locus_tag for g in bgc.genes}
                core_genes = _in_bgc_gene_order(core & bgc_tags, bgc)
                tailoring_genes = _in_bgc_gene_order(tailoring & bgc_tags, bgc)
                # The input(s) the answer is of: the whole sequence, or the window(s) holding the BGC's biosynthetic genes, else those holding any of its genes (T637)
                biosynthetic_units = [unit for unit in units if unit.core & bgc_tags]
                answered = biosynthetic_units or [unit for unit in units if unit.function_of.keys() & bgc_tags] or units
                raw_class = ", ".join(dict.fromkeys(unit.product for unit in answered))
                mapped_class = ", ".join(dict.fromkeys(unit.mapped for unit in answered))
                span = (min(u.window.start for u in answered if u.window), max(u.window.end for u in answered if u.window)) if windowed else (1, sequence_length)
                why_evidence_only = evidence_only_reason(bgc)
                if why_evidence_only is not None:
                    kept_as_evidence += 1
                    bgc.metadata[COREFINDER_EVIDENCE_KEY] = corefinder_evidence_record(
                        bgc,
                        reason=why_evidence_only,
                        raw_class=raw_class,
                        mapped_class=mapped_class,
                        core_genes=core_genes,
                        tailoring_genes=tailoring_genes,
                        method=method_label,
                        original_id=record_id,
                        span=span,
                    ).model_dump(mode="json")
                    continue
                # T642 (the user's decision of 2026-11-01, D1 = B): the input is larger than the BGC, so its class names the BGC's class only when CoreFinder labelled at least
                # one gene of the BGC exactly ``biosynthetic``, and, with windows, only when the windows holding those genes agree; otherwise the answer stays evidence
                # (below) and the BGC keeps its detectors' class
                class_kept = _class_kept_as_evidence(biosynthetic_units)
                basis_extra: dict[str, Any] = {"corefinder_scope": scope, "corefinder_sequence": record_id}
                if windowed:
                    basis_extra["corefinder_windows"] = [unit.window.index for unit in biosynthetic_units if unit.window]
                named = class_kept is None and corefinder_names_the_class(bgc, biosynthetic_units[0].product, basis_extra)
                predicted += 1
                replaced += int(named)
                bgc.tool_predictions.append(
                    ToolEvidence(
                        tool_name="CoreFinder",
                        original_id=record_id,
                        start=span[0],
                        end=span[1],
                        raw_class=raw_class,
                        # BGC-Finder emits labels only (argmax of the logits); no confidence is produced upstream, so none is recorded.
                        score=None,
                        method=method_label,
                        metadata={
                            "core_genes": core_genes,
                            "tailoring_genes": tailoring_genes,
                            "scope": scope,
                            "sequence_id": record_id,
                            "sequence_length": sequence_length,
                            "class_replaced": named,
                            **({"windows": [unit.window.index for unit in answered if unit.window], "window_count": len(units)} if windowed else {}),
                            **({"class_kept_as_evidence": class_kept} if class_kept else {}),
                        },
                    )
                )
            labelled_genes = len({g for g in function_of} & ({g.locus_tag for bgc in on_sequence for g in bgc.genes} | {g.locus_tag for g in outside}))
            product, mapped = units[0].product, units[0].mapped
            runs.append(
                CorefinderSequenceRun(
                    sequence_id=record_id,
                    cds_count=sum(unit.cds_count for unit in units),
                    cap=MAX_CDS_PER_INPUT,
                    status="ran",
                    # a sequence read as one input has the sequence's class; a windowed one has none (T637 D3): each window's class is evidence of the window
                    raw_class=None if windowed else product,
                    mapped_class=None if windowed else mapped,
                    core_genes=sorted(core),
                    tailoring_genes=sorted(tailoring),
                    genes_labelled=labelled_genes,
                    genes_labelled_in_bgcs=in_bgcs,
                    genes_labelled_outside_bgcs=outside_labelled,
                    method=method_label,
                    **(
                        {
                            "windows": [unit.record() for unit in units],
                            "window_cds_max": window_cds_max(),
                            "window_rule": WINDOW_RULE,
                            "window_rule_version": WINDOW_RULE_VERSION,
                        }
                        if windowed
                        else {}
                    ),
                )
            )
        if runs and "CoreFinder" not in report.tools_detected:
            report.tools_detected.append("CoreFinder")
            report.tools_detected.sort()
        if reporter and log_file:
            reporter.progress(
                f"Integrated CoreFinder's labels of {sum(run.genes_labelled or 0 for run in runs)} gene(s) on {len(runs)} sequence(s) "
                f"({sum(len(run.windows or []) for run in runs)} window(s) of the sequences longer than {window_cds_max()} CDS; "
                f"{sum(run.genes_labelled_in_bgcs or 0 for run in runs)} gene(s) in BGCs, {sum(run.genes_labelled_outside_bgcs or 0 for run in runs)} outside every BGC); "
                f"its product class of the input is one tool prediction of each BGC a detector called on it ({predicted}; it named the class of {replaced} whose "
                f"detectors said Other) and evidence only for the {kept_as_evidence} BGC(s) no detector called",
                log_file=log_file,
            )
        return runs

    def integrate_corefinder_results(
        self,
        report: ConsolidatedSampleReport,
        corefinder_source: Path | dict[str, Any],
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
    ) -> int:
        """Merge CoreFinder annotations into an existing ConsolidatedSampleReport.

        Adds CoreFinder as ToolEvidence for matching BGCs **a detector called**; for a BGC no detector called (the whole-sequence
        BGC of a Gene Prediction input, :func:`~funsuite_bgc_np.consolidation.corefinder_evidence.evidence_only_reason`, T611) its answer is
        kept as evidence only, ``metadata["corefinder_evidence"]``: no ``tool_predictions`` entry, no change of class or tier. For every
        matching BGC it records CoreFinder's label of each
        gene it names: ``is_tailoring`` for a tailoring call, ``annotations`` (``corefinder_role``,
        ``corefinder_function``), and the gene kind in ``is_core`` / ``function`` by the merger's rule,
        :func:`~funsuite_bgc_np.consolidation.merger.gene_kind_after_label` (a core call is
        ``biosynthetic``; a tailoring call ``biosynthetic-additional`` and a ``transport`` or
        ``regulatory`` kind that kind, unless the gene is core; ``other`` changes nothing; T358).
        Returns the number of BGCs enriched with CoreFinder evidence.

        ``corefinder_source`` is the summary dict, a ``<sample>_corefinder_summary.json`` or
        ``.tsv`` file, or a directory holding one of those (else ``*_annotations.pkl`` files). A
        source that exists but cannot be read raises :class:`CoreFinderSummaryError` (a
        ``ValueError``) naming the file and the error, never ``0`` (T114), and so does a path that
        does not exist or is no summary. A directory with no summary at all, or a summary without
        a region, has nothing to integrate: it returns ``0`` after a warning that says so.
        """
        regions_data, method_label = self._corefinder_regions(corefinder_source, reporter, log_file)
        if not regions_data:
            return 0

        # Standardize keys in regions_data for matching
        norm_cf: dict[str, dict[str, Any]] = {}
        for k, v in regions_data.items():
            norm_cf[k] = v
            norm_cf[k.lower()] = v
            norm_cf[k.replace("_", "-")] = v
            norm_cf[k.replace("-", "_")] = v
            norm_cf[k.replace(".region", "_region")] = v
            norm_cf[k.replace("_region", "")] = v

        enriched_count = 0
        for bgc in report.bgcs:
            bid = bgc.consolidated_id
            cf_match = (
                norm_cf.get(bid)
                or norm_cf.get(bid.lower())
                or norm_cf.get(bid.replace("-", "_").lower())
                or norm_cf.get(bid.replace("_", "-").lower())
            )

            if not cf_match:
                for ev in bgc.tool_predictions:
                    orig = ev.original_id
                    if orig in norm_cf:
                        cf_match = norm_cf[orig]
                        break
                    orig_clean = orig.replace(".region", "_region")
                    if orig_clean in norm_cf:
                        cf_match = norm_cf[orig_clean]
                        break

            if not cf_match:
                bgc_tags = {g.locus_tag for g in bgc.genes}
                best_overlap = 0
                best_entry = None
                for rdata in regions_data.values():
                    cf_tags = {
                        g.get("locus_tag")
                        for g in rdata.get("genes", [])
                        if isinstance(g, dict) and g.get("locus_tag")
                    }
                    overlap = len(bgc_tags & cf_tags)
                    if overlap > best_overlap and overlap >= 2:
                        best_overlap = overlap
                        best_entry = rdata
                if best_entry:
                    cf_match = best_entry

            if cf_match:
                enriched_count += 1
                cf_product = cf_match.get("product", "Other")
                cf_core = set(cf_match.get("core_genes", []))
                cf_tailoring = set(cf_match.get("tailoring_genes", []))
                # Written in genome order, never in set order (T328: the order of a set of strings follows the
                # process's hash seed, so two runs on the same inputs wrote different bytes).
                core_genes = _in_bgc_gene_order(cf_core, bgc)
                tailoring_genes = _in_bgc_gene_order(cf_tailoring, bgc)
                gene_func_map = {
                    g.get("locus_tag"): g.get("gene_function", "")
                    for g in cf_match.get("genes", [])
                    if isinstance(g, dict) and g.get("locus_tag")
                }

                # A BGC no detector called (the whole-sequence BGC of a Gene Prediction input, T589) keeps CoreFinder's answer as evidence only (T611):
                # no tool prediction, no class, no tier; its labels of the genes below reach the genes as for any BGC.
                evidence_only = evidence_only_reason(bgc)
                existing_ev = next(
                    (p for p in bgc.tool_predictions if p.tool_name.lower() == "corefinder"),
                    None,
                )
                if evidence_only is not None:
                    from .ontology import standardize_product_class

                    bgc.tool_predictions[:] = [p for p in bgc.tool_predictions if p.tool_name.lower() != "corefinder"]
                    bgc.metadata[COREFINDER_EVIDENCE_KEY] = corefinder_evidence_record(
                        bgc,
                        reason=evidence_only,
                        raw_class=cf_product,
                        mapped_class=standardize_product_class(cf_product) if cf_product else "Other",
                        core_genes=core_genes,
                        tailoring_genes=tailoring_genes,
                        method=method_label,
                    ).model_dump(mode="json")
                elif existing_ev:
                    existing_ev.raw_class = cf_product
                    existing_ev.metadata["core_genes"] = core_genes
                    existing_ev.metadata["tailoring_genes"] = tailoring_genes
                    if method_label:
                        existing_ev.method = method_label
                else:
                    bgc.tool_predictions.append(
                        ToolEvidence(
                            tool_name="CoreFinder",
                            original_id=bid,
                            start=bgc.max_start,
                            end=bgc.max_end,
                            raw_class=cf_product,
                            # BGC-Finder emits labels only (argmax of the logits); no
                            # confidence is produced upstream, so none is recorded.
                            score=None,
                            method=method_label,
                            metadata={
                                "core_genes": core_genes,
                                "tailoring_genes": tailoring_genes,
                            },
                        )
                    )

                apply_corefinder_labels(bgc.genes, cf_core, cf_tailoring, gene_func_map)

                if evidence_only is None:
                    corefinder_names_the_class(bgc, cf_product)

        if enriched_count > 0 and "CoreFinder" not in report.tools_detected:
            report.tools_detected.append("CoreFinder")
            report.tools_detected.sort()

        if reporter and log_file:
            reporter.progress(
                f"Integrated CoreFinder results across {enriched_count} consolidated BGC(s)",
                log_file=log_file,
            )
            kept = evidence_only_bgc_ids(report.bgcs)
            if kept:
                reporter.progress(
                    f"CoreFinder's product class of {len(kept)} BGC(s) that no BGC Mining detector called ({', '.join(kept)}) is kept as evidence only: "
                    "no tool prediction and no class change; its labels of their genes are kept",
                    log_file=log_file,
                )

        return enriched_count


def consolidate_sample(
    sample_dir: str | Path,
    output_dir: str | Path | None = None,
    assembly_path: str | Path | None = None,
    fasta_path: str | Path | None = None,
    gff_path: str | Path | None = None,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    min_overlap_bp: int = TOOL_DEFAULTS["consolidation"]["min_overlap_bp"],
    min_overlap_fraction: float = TOOL_DEFAULTS["consolidation"]["min_overlap_fraction"],
    captain_max_distance_bp: int = TOOL_DEFAULTS["consolidation"]["captain_max_distance_bp"],
    run_mibig_blast: bool = True,
    skip_mibig_blast: bool = False,
    mibig_db_dir: str | Path | None = None,
    mibig_evalue: float = TOOL_DEFAULTS["mibig_blast"]["evalue"],
    mibig_threads: int | None = None,
    run_bigscape: bool = True,
    skip_bigscape: bool = False,
    bigscape_cores: int | None = None,
    bigscape_cutoff: float = TOOL_DEFAULTS["bigscape"]["cutoff"],
    bigscape_classify: str = TOOL_DEFAULTS["bigscape"]["classify"],
    run_corefinder: bool = False,
    skip_corefinder: bool = False,
    corefinder_script: str | Path | None = None,
    model_dir: str | Path | None = None,
    corefinder_threads: int | None = None,
    sample_metadata: Mapping[str, Any] | None = None,
    timeout_min: float | None = None,
    only: Iterable[str | Path] | None = None,
    tools_before: int = 0,
    asked_tools: Sequence[str] | None = None,
    input_from_step: Mapping[str, Any] | None = None,
    starfish_dir: str | Path | None = None,
) -> ConsolidatedSampleReport:
    """Convenience functional interface for sample consolidation.

    The merge thresholds (``min_overlap_bp``, ``min_overlap_fraction``, ``captain_max_distance_bp``)
    configure the :class:`ConsolidationEngine`; every other option is forwarded to its
    ``consolidate_sample`` method by name. Every default reads ``TOOL_DEFAULTS`` and there is
    no ``**kwargs``: a misspelt keyword is a ``TypeError`` (T97).
    """
    engine = ConsolidationEngine(
        min_overlap_bp=min_overlap_bp,
        min_overlap_fraction=min_overlap_fraction,
        captain_max_distance_bp=captain_max_distance_bp,
    )
    return engine.consolidate_sample(
        sample_results_dir=sample_dir,
        output_dir=output_dir,
        assembly_path=assembly_path,
        fasta_path=fasta_path,
        gff_path=gff_path,
        reporter=reporter,
        log_file=log_file,
        run_mibig_blast=run_mibig_blast,
        skip_mibig_blast=skip_mibig_blast,
        mibig_db_dir=mibig_db_dir,
        mibig_evalue=mibig_evalue,
        mibig_threads=mibig_threads,
        run_bigscape=run_bigscape,
        skip_bigscape=skip_bigscape,
        bigscape_cores=bigscape_cores,
        bigscape_cutoff=bigscape_cutoff,
        bigscape_classify=bigscape_classify,
        run_corefinder=run_corefinder,
        skip_corefinder=skip_corefinder,
        corefinder_script=corefinder_script,
        model_dir=model_dir,
        corefinder_threads=corefinder_threads,
        sample_metadata=sample_metadata,
        timeout_min=timeout_min,
        only=only,
        tools_before=tools_before,
        asked_tools=asked_tools,
        input_from_step=input_from_step,
        starfish_dir=starfish_dir,
    )


#: The keyword names :func:`consolidate_sample` accepts. ``mining.discover_bgcs`` receives every
#: BGC Mining tool's options in one ``**kwargs`` and forwards only these to the consolidation.
CONSOLIDATE_SAMPLE_OPTIONS: frozenset[str] = frozenset(inspect.signature(consolidate_sample).parameters)
