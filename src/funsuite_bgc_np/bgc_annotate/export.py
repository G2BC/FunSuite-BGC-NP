"""BGC Annotate's exports and the one reader of its summaries for the steps after it (T280).

``docs/bgc_annotate.md`` §2.1 and §2.5, ``docs/data_dictionary.md`` §8.K. Everything here is written or read from BGC
Annotate's own report (``bgc_annotate/bgc_annotate.json``) and the BGC Mining report of the same results tree: a role,
a class, a level or an integrity is the report's value, as reconciliation (T279) decided it, never derived again, and
the evidence tables (``evidence/``) and the tools' own files (``raw/``) are never read.

**The exports** (:func:`write_annotation_exports`), written by the runner after reconciliation into
``bgc_annotate/exports/`` on every run (from the cache too), and removed when there is no summary to export:

- ``fungi_bgc_annotated.tsv``: the consolidation's BGC table (``fungi_bgc_consolidated.tsv``, its columns and bytes)
  with each BGC's summary in ``BGC_ANNOTATION_EXPORT_FIELDS`` after them;
- ``fungi_bgc_annotated.gff3``: the consolidation's GFF3 with each gene's summary on its ``CDS`` line (its input
  ``protein_id``, its ``product`` and ``product_source``, ``GENE_ANNOTATION_EXPORT_FIELDS`` (``fs_subclass`` the catalytic family of a CAZyme and ``fs_cazy_families`` every CAZy family of the gene, T811) and the template summary as ``Note``); with Gene Prediction
  (T614) also one ``CDS`` line, with no ``Parent``, for each gene no BGC lists;
- ``fungi_bgc_annotated_genes.tsv``: the gene table, one row per gene of each BGC, ``ANNOTATION_FEATURE_COLUMNS``
  (the sample, the BGC, the input ``locus_tag`` and ``protein_id`` first; spec §2.1), and, with Gene Prediction (T614), one row with an empty BGC for each
  gene no BGC lists;
- ``fungi_bgc_curated_compounds.tsv`` (T601): the compounds of the curated match of each BGC, one row per BGC, record and compound (every compound of an S1 to S3 record, none a
  headline), ``CURATED_COMPOUND_COLUMNS``, read from the BGC-level rows ``curated_match:<record id>``;
- ``clusters/<consolidated_id>.gbk``: one GenBank per BGC cut from the consolidation's GenBank with each gene's summary
  on its CDS (``/fs_role`` ... ``/note``, and ``/product``: the input's verbatim when it annotated the gene, else FunSuite's
  name or ``hypothetical protein``, T475), matched by ``/locus_tag`` (``genome_io.export_annotated_bgc_genbanks``),
  the input for clinker and BiG-SCAPE (a gene no BGC lists is in no BGC's GenBank).

The consolidation's own exports (``consolidated/``) are never rewritten: Chemical Structure reads that directory while
BGC Annotate runs (``docs/pipeline_five_steps.md`` §5), and a report without summaries writes them byte for byte as
before. No whole-genome GenBank is exported: it would be a third copy of the genome (9.4 MB for Af293 chromosome 6,
67 to 105 MB for the whole genomes measured) beside ``fungi_bgc_consolidated.gbk``;
the GFF3 carries the summaries at genome coordinates. The summaries' BGC-level evidence rows (``context_rows``, most of the report's bytes)
are in no export: they are ``evidence/<annotator>.bgc.tsv`` (the web gets one BGC's from the server, T350).

**The reader** (:func:`load_annotation_features`) is the only supported way for Chemical Structure, Chemical
Classification and Bioactivity & Properties to read a gene's role, class, level or integrity: typed rows
(:class:`AnnotationFeature`, the gene table's columns; :class:`AnnotationBgcFeature` for a BGC), never the evidence
tables. It never waits and never guesses: a report that is not there is ``not_available`` (BGC Annotate runs beside
Chemical Structure, so it may still be running), one without summaries ``no_summary``, one written for another BGC
Mining result of the sample ``stale``, each with the reason and no row; a report that is there and cannot be read is an
error (:class:`AnnotationReportError`). No step calls it yet: Chemical Structure must not (decision 30: it runs beside
BGC Annotate and does not read it), and Chemical Classification and Bioactivity & Properties have no edge to BGC
Annotate in the DAG (decision 30: they keep their inputs), so a call there would read the report or not depending on
the order the jobs ran in. Card T349 asks the user for that edge.
"""

from __future__ import annotations

import csv
import shutil
from ..results_layout import locate
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from ..consolidation.etl import write_consolidated_gff3, write_consolidated_tsv
from ..consolidation.genome_io import ANNOTATED_CLUSTERS_DIR, AnnotatedSliceResult, export_annotated_bgc_genbanks, gene_models_from_records
from ..consolidation.models import (
    ANNOTATION_ROLES,
    EVIDENCE_LEVELS,
    BgcAnnotateReport,
    BgcAnnotationSummary,
    CuratedMatchRecord,
    ConsolidatedSampleReport,
    GeneAnnotation,
    cazy_families_text,
    ec_support_words,
    gene_name_and_source,
    host_localization_export_facts,
    self_resistance_export_facts,
)
from ..step_reports import (
    BGC_ANNOTATE_EXPORTS_DIR,
    BGC_ANNOTATE_REPORT,
    BGC_MINING_REPORT,
    ReportInputError,
    read_report,
)

#: The directory of the exports under the report's directory (``bgc_annotate/exports/``).
EXPORTS_DIR_NAME = BGC_ANNOTATE_EXPORTS_DIR.name
#: The BGC table: the consolidation's columns, then each BGC's summary.
ANNOTATED_TSV = "fungi_bgc_annotated.tsv"
#: The GFF3: the consolidation's lines, each gene's summary on its ``CDS`` line.
ANNOTATED_GFF3 = "fungi_bgc_annotated.gff3"
#: The gene table, ``ANNOTATION_FEATURE_COLUMNS``.
ANNOTATED_GENES_TSV = "fungi_bgc_annotated_genes.tsv"

#: The compounds of the curated matches (T601): one row per BGC, record and compound.
CURATED_COMPOUNDS_TSV = "fungi_bgc_curated_compounds.tsv"

#: The columns of the curated-compound table, in order (data dictionary §8.K): the sample, the BGC, the record (``record_id``, its ``label`` S1 to S3 and what the label may ``claim``),
#: the entries (``mibig``, ``funbgcs``), then the compound as the sources curate it. A list is ``;``-joined, a value the sources do not record is the empty cell. An S3 record has names and
#: classes only (``structure_source`` ``not_stored``). ``references`` are every reference of the entries the compound is named in.
CURATED_COMPOUND_COLUMNS: tuple[str, ...] = (
    "sample_id",
    "bgc_id",
    "record_id",
    "label",
    "claim",
    "mibig",
    "funbgcs",
    "compound",
    "synonyms",
    "inchikey",
    "smiles",
    "formula",
    "mass",
    "structure_source",
    "structure_conflict",
    "stereo_discrepancy",
    "database_ids",
    "classes",
    "bioactivities",
    "structure_evidence",
    "named_in",
    "references",
)

#: The columns of the gene table and the fields of :class:`AnnotationFeature`, in order (data dictionary §8.K): the
#: sample, the BGC, the input's ``locus_tag`` and ``protein_id`` (unchanged), the gene's names (T475: the ``gene_name`` (the input's, else the symbol
#: of a characterized gene of the same species, T782) with its ``gene_name_source``, the final ``product`` with its ``product_source``, and the name FunSuite predicted beside it), then the
#: gene's summary as reconciliation decided it. A list is ``;``-joined (``flags``: the flag names; ``conflicts``: the policy of each conflict), a value
#: the summary does not hold is the empty cell.
ANNOTATION_FEATURE_COLUMNS: tuple[str, ...] = (
    "sample_id",
    "bgc_id",
    "locus_tag",
    "protein_id",
    "gene_name",
    "gene_name_source",
    "product",
    "product_source",
    "predicted_product",
    "predicted_product_source",
    "role",
    "protein_class",
    "subclass",
    "cazy_families",
    "level",
    "level_independent",
    "integrity",
    "integrity_kind",
    "integrity_source",
    "reaction_class",
    "ec",
    "ec_support",
    "localization",
    "localization_top",
    "localization_set",
    "localization_fraction_read",
    "localization_partial_sequence",
    "tm_count",
    "gpi_proxy",
    "secretion_class",
    "secretion_reasons",
    "virulence_association",
    "virulence_level",
    "virulence_evidence_kinds",
    "effector_candidate",
    "predicted_virulence_role",
    "self_resistance_candidate",
    "busco_model",
    "target_family",
    # T831: where LOCALIZER predicts the protein would go inside a PLANT cell, and the transit peptide's window in the full protein
    "host_localization",
    "host_localization_window",
    "flags",
    "conflicts",
    "tools_run",
    "evidence_ids",
    "summary",
    "method",
)

#: What the reader found (:attr:`AnnotationFeatures.status`).
AnnotationStatus = Literal["available", "not_available", "no_summary", "stale"]


class AnnotationReportError(ReportInputError):
    """BGC Annotate's report exists and cannot be read as one: an error, never read as "not available"."""


@dataclass(frozen=True)
class AnnotationFeature:
    """One gene of one consolidated BGC with its BGC Annotate summary: a row of the gene table.

    The values are the report's ``GeneAnnotation`` (data dictionary §8.B), lists as tuples: ``level_independent`` the level without the hits to references of the genome's own strain or species (T731: ``None``, an
    empty cell, when not assessed or in a report written before T437), ``cazy_families`` every CAZy family of the gene in the recorded order, the catalytic families first and the carbohydrate-binding modules after them (T811: ``None``, an empty cell, when not assessed or in a report written
    before T810; ``()``, also an empty cell, for a gene that carries none), ``gene_name`` the input's (``gene_name_source`` ``input_annotation``) or, where the input gave none, the symbol of a characterized gene
    of the same species with its source (``swissprot_fungi:<accession>`` or ``funbgcs:<protein id>``, T782), ``product``
    with its ``product_source`` and the ``predicted_product`` beside it (T475; ``None`` in a report written before it), ``ec`` the accepted EC numbers and
    ``ec_support`` each with the method families that support it (``EC:1.14.14.-[ORTH+ML]``, policy P17, card T474), ``flags`` the names of the
    flags reconciliation set, ``conflicts`` the policy of each conflict it recorded. ``tools_run`` tells "searched, no
    hit" (listed, no row) from "not run" (not listed); ``evidence_ids`` are the rows of ``evidence/`` behind the values.
    A gene that two BGCs list has one row in each, the same but for ``bgc_id``. With Gene Prediction (T614) a gene no BGC lists has one row too, with ``bgc_id`` ``""``
    (the empty cell of the gene table): it is annotated like the others and has no BGC context.
    """

    sample_id: str
    bgc_id: str
    locus_tag: str
    protein_id: str | None
    gene_name: str | None
    gene_name_source: str | None
    product: str | None
    product_source: str | None
    predicted_product: str | None
    predicted_product_source: str | None
    role: str
    protein_class: str | None
    subclass: str | None
    cazy_families: tuple[str, ...] | None
    level: str
    level_independent: str | None
    integrity: str | None
    integrity_source: str | None  # T824: residue_rule, antismash_asf, starship_component or pirsr (positive only); None = no verdict or not recorded
    integrity_kind: str | None  # T820: which integrity check the verdict is of (catalytic or domain); None = no check applies, none ran or not recorded
    reaction_class: str | None
    ec: tuple[str, ...]
    ec_support: tuple[str, ...]
    localization: str | None
    localization_top: str | None
    localization_set: str | None
    localization_fraction_read: float | None
    localization_partial_sequence: bool | None
    tm_count: int | None
    gpi_proxy: str | None
    secretion_class: str | None
    secretion_reasons: tuple[str, ...]
    virulence_association: str | None
    virulence_level: str | None
    virulence_evidence_kinds: tuple[str, ...]
    effector_candidate: bool | None
    predicted_virulence_role: str | None
    self_resistance_candidate: str | None
    busco_model: str | None
    target_family: str | None
    host_localization: str | None
    host_localization_window: str | None
    flags: tuple[str, ...]
    conflicts: tuple[str, ...]
    tools_run: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    summary: str
    method: str

    @classmethod
    def of(cls, sample_id: str, bgc_id: str, gene: GeneAnnotation) -> AnnotationFeature:
        return cls(
            sample_id=sample_id,
            bgc_id=bgc_id,
            locus_tag=gene.locus_tag,
            protein_id=gene.protein_id,
            gene_name=gene_name_and_source(gene)[0],
            gene_name_source=gene_name_and_source(gene)[1],
            product=gene.product,
            product_source=gene.product_source,
            predicted_product=gene.predicted_product,
            predicted_product_source=gene.predicted_product_source,
            role=gene.role,
            protein_class=gene.protein_class,
            subclass=gene.subclass,
            cazy_families=None if gene.cazy_families is None else tuple(gene.cazy_families),  # T811: every CAZy family of the gene, modules included; None = not assessed or a report written before T810
            level=gene.level,
            level_independent=gene.level_independent,  # T731 (T437, T535): the level without the hits to references of the same strain or species; empty = not assessed, never a copy of `level`
            integrity=gene.integrity,
            integrity_kind=gene.integrity_kind,
            integrity_source=gene.integrity_source,
            reaction_class=gene.reaction_class,
            ec=tuple(gene.ec),
            ec_support=tuple(ec_support_words(gene)),
            localization=gene.localization,
            localization_top=gene.localization_top,
            localization_set=gene.localization_set,
            localization_fraction_read=gene.localization_fraction_read,
            localization_partial_sequence=gene.localization_partial_sequence,
            tm_count=gene.tm_count,
            gpi_proxy=gene.gpi_proxy,
            secretion_class=gene.secretion_class,
            secretion_reasons=tuple(gene.secretion_reasons),
            # T686 (policy P19): the virulence axis, a property beside the role; empty for an axis that was not assessed and for a report written before the card
            virulence_association=None if gene.virulence is None else gene.virulence.association,
            virulence_level=None if gene.virulence is None else gene.virulence.association_level,
            virulence_evidence_kinds=() if gene.virulence is None else tuple(gene.virulence.evidence_kinds),
            effector_candidate=None if gene.virulence is None else gene.virulence.effector_candidate,
            predicted_virulence_role=None if gene.virulence is None else gene.virulence.predicted_virulence_role,
            # T694 (policy P6): the resistance track's record of the gene, a property beside the role; empty for a gene with none and for a report written before the card.
            # ``true`` / ``false`` for a gene with an R2 row, ``not_assessable`` when the test is undefined for the input (never ``false`` for it)
            self_resistance_candidate=self_resistance_export_facts(gene).get("fs_self_resistance_candidate"),
            busco_model=None if gene.self_resistance is None else gene.self_resistance.busco_model,
            target_family=None if gene.self_resistance is None else gene.self_resistance.target_family,
            # T831: the host-localization record, a property beside the role; empty for a gene with none and for a report written before the card
            host_localization=host_localization_export_facts(gene).get("fs_host_localization"),
            host_localization_window=host_localization_export_facts(gene).get("fs_host_localization_window"),
            flags=tuple(flag.flag for flag in gene.flags),
            conflicts=tuple(conflict.policy for conflict in gene.conflicts),
            tools_run=tuple(gene.tools_run),
            evidence_ids=tuple(gene.evidence_ids),
            summary=gene.summary,
            method=gene.method,
        )

    def cells(self) -> tuple[str, ...]:
        """The row as the cells of the gene table, in the order of ``ANNOTATION_FEATURE_COLUMNS``."""
        cells = []
        for column in ANNOTATION_FEATURE_COLUMNS:
            value = getattr(self, column)
            if value is None:
                cells.append("")
            elif column == "effector_candidate":  # T686: lower case like the GFF3's fs_effector_candidate (the older boolean columns keep Python's spelling)
                cells.append(str(value).lower())
            elif column == "cazy_families":  # T811: comma separated like the GFF3's fs_cazy_families (`GH55,CBM50`), where the other lists of the table are ;-joined
                cells.append(cazy_families_text(value))
            elif isinstance(value, tuple):
                cells.append(";".join(value))
            else:
                cells.append(str(value))
        return tuple(cells)


@dataclass(frozen=True)
class AnnotationBgcFeature:
    """One consolidated BGC's BGC Annotate summary (data dictionary §8.E) without its evidence rows: its genes, their
    counts per role and per level (every key, ``0`` for none), the two fractions (``None`` when the report has none),
    the tailoring profile, the TF and TC families, the annotators that searched it and the method."""

    sample_id: str
    bgc_id: str
    locus_tags: tuple[str, ...]
    role_counts: Mapping[str, int]
    level_counts: Mapping[str, int]
    integrity_fraction: float | None
    unknown_fraction: float | None
    tailoring_profile: Mapping[str, int]
    tf_families: tuple[str, ...]
    tc_families: tuple[str, ...]
    tools_run: tuple[str, ...]
    method: str

    @classmethod
    def of(cls, sample_id: str, summary: BgcAnnotationSummary) -> AnnotationBgcFeature:
        return cls(
            sample_id=sample_id,
            bgc_id=summary.bgc_id,
            locus_tags=tuple(summary.locus_tags),
            role_counts={role: summary.role_counts[role] for role in ANNOTATION_ROLES},
            level_counts={level: summary.level_counts[level] for level in EVIDENCE_LEVELS},
            integrity_fraction=summary.integrity_fraction,
            unknown_fraction=summary.unknown_fraction,
            tailoring_profile=dict(sorted(summary.tailoring_profile.items())),
            tf_families=tuple(summary.tf_families),
            tc_families=tuple(summary.tc_families),
            tools_run=tuple(summary.tools_run),
            method=summary.method,
        )


@dataclass(frozen=True)
class AnnotationFeatures:
    """What :func:`load_annotation_features` found for a sample.

    ``status`` is ``available`` (the summaries, matching the sample's BGC Mining report: ``genes`` and ``bgcs`` hold
    them), ``not_available`` (no BGC Annotate report: it has not finished, or was not run), ``no_summary`` (its report
    has none: reconciliation did not finish in that run) or ``stale`` (its report was written for another BGC Mining
    result of the sample); every status but ``available`` comes with ``reason`` and no row. ``report_status`` is the
    report's own (``annotated``, or ``no_annotator_run``: then every gene is ``E5`` / ``unknown`` with no annotator run
    on it), ``None`` without a report.
    """

    status: AnnotationStatus
    source: Path
    reason: str | None = None
    sample_id: str | None = None
    report_status: str | None = None
    vocabulary_version: str | None = None
    reconciliation_version: str | None = None
    genes: tuple[AnnotationFeature, ...] = ()
    bgcs: tuple[AnnotationBgcFeature, ...] = ()
    _by_gene: dict[tuple[str, str], AnnotationFeature] = field(default_factory=dict, repr=False, compare=False)

    def __post_init__(self) -> None:
        for gene in self.genes:
            self._by_gene.setdefault((gene.bgc_id, gene.locus_tag), gene)
            self._by_gene.setdefault(("", gene.locus_tag), gene)

    @property
    def available(self) -> bool:
        return self.status == "available"

    def for_bgc(self, bgc_id: str) -> tuple[AnnotationFeature, ...]:
        """The rows of one BGC's genes, in the BGC's gene order (``()`` for a BGC the summaries do not hold)."""
        return tuple(gene for gene in self.genes if gene.bgc_id == bgc_id)

    def outside_bgcs(self) -> tuple[AnnotationFeature, ...]:
        """The rows of the genes no BGC lists (``bgc_id`` ``""``, T614: with Gene Prediction every protein Gene Prediction kept is annotated), in the BGC Mining report's order."""
        return self.for_bgc("")

    def gene(self, locus_tag: str, bgc_id: str | None = None) -> AnnotationFeature | None:
        """The row of a gene (of ``bgc_id`` when given: a gene two BGCs list has a row in each), or ``None``."""
        return self._by_gene.get((bgc_id or "", locus_tag))

    def bgc(self, bgc_id: str) -> AnnotationBgcFeature | None:
        """A BGC's summary, or ``None``."""
        return next((bgc for bgc in self.bgcs if bgc.bgc_id == bgc_id), None)


def _membership_problem(report: BgcAnnotateReport, consolidated: ConsolidatedSampleReport) -> str | None:
    """Why ``report``'s summaries are not those of ``consolidated``'s BGCs and genes, or ``None`` when they are: the
    same sample, the same BGC ids and, for each BGC, the same genes in the same order."""
    if report.sample_id != consolidated.sample_id:
        return f"its sample is {report.sample_id}, the BGC Mining report's is {consolidated.sample_id}"
    mined = {bgc.consolidated_id: list(dict.fromkeys(gene.locus_tag for gene in bgc.genes)) for bgc in consolidated.bgcs}
    annotated = {bgc.bgc_id: list(bgc.locus_tags) for bgc in report.bgcs}
    for bgc_id, tags in mined.items():
        if bgc_id not in annotated:
            return f"it has no summary of {bgc_id}"
        if annotated[bgc_id] != tags:
            return f"its summary of {bgc_id} lists other genes than the BGC Mining report"
    extra = sorted(set(annotated) - set(mined))
    if extra:
        return f"it summarises {extra[0]}, which the BGC Mining report does not hold"
    # the genes no BGC lists (T614): the same genes, summarised with no BGC, as the BGC Mining report records them
    outside_mined = {gene.locus_tag for gene in consolidated.genes_outside_bgcs or []}
    outside_annotated = {gene.locus_tag for gene in report.genes if not gene.bgc_ids}
    if outside_mined - outside_annotated:
        return f"it has no summary of {sorted(outside_mined - outside_annotated)[0]}, a gene outside every BGC that the BGC Mining report records"
    if outside_annotated - outside_mined:
        return f"it summarises {sorted(outside_annotated - outside_mined)[0]}, a gene outside every BGC that the BGC Mining report does not record"
    return None


def annotation_features(
    report: BgcAnnotateReport, consolidated: ConsolidatedSampleReport, *, source: Path
) -> AnnotationFeatures:
    """The summaries of ``report`` as the reader's rows, checked against ``consolidated`` (the BGC Mining report of the
    same tree): one :class:`AnnotationFeature` per gene of each BGC, in the BGC Mining report's BGC and gene order, and
    one :class:`AnnotationBgcFeature` per BGC; ``no_summary`` or ``stale`` (with the reason, no row) otherwise."""
    common: dict[str, Any] = {
        "source": source,
        "sample_id": report.sample_id,
        "report_status": report.status,
        "vocabulary_version": report.vocabulary_version,
        "reconciliation_version": report.reconciliation_version,
    }
    if report.reconciliation_version is None:
        recorded = report.metadata.get("reconciliation") if isinstance(report.metadata.get("reconciliation"), dict) else {}
        why = recorded.get("reason") or "the report records no reason"
        return AnnotationFeatures(
            status="no_summary",
            reason=f"{source} holds no gene or BGC summary: reconciliation did not finish in that run ({why}).",
            **common,
        )
    problem = _membership_problem(report, consolidated)
    if problem:
        return AnnotationFeatures(
            status="stale",
            reason=(
                f"{source} was written for another BGC Mining result of this sample ({problem}); "
                "re-run BGC Annotate (funsuite bgc-annotate) on it. No summary is read from it."
            ),
            **common,
        )
    genes = {gene.locus_tag: gene for gene in report.genes}
    summaries = {bgc.bgc_id: bgc for bgc in report.bgcs}
    rows = (
        *(
            AnnotationFeature.of(report.sample_id, bgc.consolidated_id, genes[tag])
            for bgc in consolidated.bgcs
            for tag in summaries[bgc.consolidated_id].locus_tags
        ),
        *(  # the genes no BGC lists, after the BGCs' (T614)
            AnnotationFeature.of(report.sample_id, "", genes[gene.locus_tag])
            for gene in consolidated.genes_outside_bgcs or []
        ),
    )
    bgcs = tuple(AnnotationBgcFeature.of(report.sample_id, summaries[bgc.consolidated_id]) for bgc in consolidated.bgcs)
    return AnnotationFeatures(status="available", genes=rows, bgcs=bgcs, **common)


def _read_consolidated(path: Path) -> ConsolidatedSampleReport:
    """The BGC Mining report at ``path``; a missing or unreadable one is a :class:`ReportInputError` naming it."""
    if not path.is_file():
        raise ReportInputError(f"No BGC Mining report at {path}: run funsuite bgc-mining (or consolidate) on this sample.")
    try:
        return ConsolidatedSampleReport.model_validate(read_report(path))
    except ValueError as exc:  # pydantic's ValidationError is a ValueError
        if isinstance(exc, ReportInputError):
            raise
        raise ReportInputError(f"{path} is not a BGC Mining report (fungi_bgc_consolidated.json): {exc}") from exc


def load_annotation_features(sample_dir: str | Path) -> AnnotationFeatures:
    """BGC Annotate's summaries of the sample whose results tree is ``sample_dir``: the one reader the steps after it use.

    It reads ``bgc_annotate/bgc_annotate.json`` and the BGC Mining report beside it (``consolidated/``), nothing else,
    once, and returns at once: it never waits for BGC Annotate to finish, and nothing is read or inferred in place of a
    summary it does not find. Without the report the status is ``not_available``; a report with no summary is
    ``no_summary``; a report written for another BGC Mining result of the sample is ``stale`` (see
    :class:`AnnotationFeatures`). A report that exists and is not a valid ``BgcAnnotateReport`` raises
    :class:`AnnotationReportError`, and a missing or unreadable BGC Mining report :class:`ReportInputError`. A tree
    written before the five-step layout holds no BGC Annotate report, so it is ``not_available`` (neither file read
    here had another name before it).
    """
    sample_dir = Path(sample_dir).expanduser()
    source = locate(sample_dir, BGC_ANNOTATE_REPORT)
    if not source.is_file():
        return AnnotationFeatures(
            status="not_available",
            source=source,
            reason=(
                f"{source} does not exist: BGC Annotate has not written its report for this sample (it runs beside "
                "Chemical Structure after BGC Mining, so it may still be running, or it was not run). No annotation is "
                "read in its place."
            ),
        )
    try:
        report = BgcAnnotateReport.model_validate_json(source.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:  # ValueError: pydantic's ValidationError and UnicodeDecodeError
        raise AnnotationReportError(
            f"{source} cannot be read as a BGC Annotate report: {exc}. Re-run BGC Annotate (funsuite bgc-annotate) on "
            "this sample."
        ) from exc
    return annotation_features(report, _read_consolidated(locate(sample_dir, BGC_MINING_REPORT)), source=source)


def annotated_consolidated_report(
    consolidated: ConsolidatedSampleReport, report: BgcAnnotateReport
) -> ConsolidatedSampleReport:
    """A copy of ``consolidated`` with ``report``'s summaries as each BGC's and gene's ``annotation``, as the server's
    merge places them (``attach_bgc_annotation``): the report's blocks, unchanged, except that the merge leaves a BGC's
    ``context_rows`` out of the dataset (T350, ``BGC_ANNOTATION_NOT_IN_DATASET``) and this copy keeps them, since no export
    reads them. ``consolidated`` is not changed."""
    annotated = consolidated.model_copy(deep=True)
    genes = {gene.locus_tag: gene for gene in report.genes}
    bgcs = {bgc.bgc_id: bgc for bgc in report.bgcs}
    for bgc in annotated.bgcs:
        bgc.annotation = bgcs.get(bgc.consolidated_id)
        for gene in bgc.genes:
            summary = genes.get(gene.locus_tag)
            gene.annotation = summary if summary is not None and bgc.consolidated_id in summary.bgc_ids else None
    for gene in annotated.genes_outside_bgcs or []:  # the genes no BGC lists (T614)
        summary = genes.get(gene.locus_tag)
        gene.annotation = summary if summary is not None and not summary.bgc_ids else None
    return annotated


def write_gene_table(rows: Sequence[AnnotationFeature], output_file: Path) -> None:
    """The gene table: ``ANNOTATION_FEATURE_COLUMNS``, then one line per row, in order (tab-separated, ``\\n`` ends)."""
    with open(output_file, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(ANNOTATION_FEATURE_COLUMNS)
        writer.writerows(row.cells() for row in rows)


def curated_compound_rows(report: BgcAnnotateReport) -> list[tuple[str, ...]]:
    """The rows of the curated-compound table (T601): every compound of every ``curated_match`` record of each BGC, in the BGC order of the report and the records' order (best first).

    Read from the BGC-level rows of the report; a BGC whose records store no compound (S4 only) has none. The ``references`` of a row are those of the entries of its record."""
    rows: list[tuple[str, ...]] = []
    for summary in report.bgcs:
        records = sorted(
            (row for row in summary.context_rows.values() if row.feature_type == "curated_match"),
            key=lambda row: (row.qualifiers.get("record", {}).get("label", "S9"), row.feature_id),
        )
        for row in records:
            record = CuratedMatchRecord.model_validate(row.qualifiers["record"])
            references = ";".join(dict.fromkeys(ref for source in (record.facts.source_facts if record.facts else []) for ref in source.references))
            for compound in record.compounds:
                rows.append(
                    (
                        report.sample_id,
                        summary.bgc_id,
                        record.record_id,
                        record.label,
                        record.claim,
                        record.mibig or "",
                        record.funbgcs or "",
                        compound.name,
                        ";".join(compound.synonyms),
                        compound.inchikey or "",
                        compound.smiles or "",
                        compound.formula or "",
                        "" if compound.mass is None else str(compound.mass),
                        compound.structure_source,
                        "" if compound.structure_conflict is None else str(compound.structure_conflict).lower(),
                        "" if compound.stereo_discrepancy is None else str(compound.stereo_discrepancy).lower(),
                        ";".join(compound.database_ids),
                        ";".join(compound.classes),
                        ";".join(f"{b.name}={'observed' if b.observed else 'not_observed' if b.observed is False else 'not_recorded'}" for b in compound.bioactivities),
                        ";".join(dict.fromkeys(e.method for e in compound.evidence if e.method)),
                        ";".join(compound.sources),
                        references,
                    )
                )
    return rows


def write_curated_compound_table(report: BgcAnnotateReport, output_file: Path) -> int:
    """The curated-compound table: ``CURATED_COMPOUND_COLUMNS``, then :func:`curated_compound_rows` (tab-separated, ``\\n`` ends); the number of rows."""
    rows = curated_compound_rows(report)
    with open(output_file, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(CURATED_COMPOUND_COLUMNS)
        for row in rows:
            writer.writerow([_cell_text(cell) for cell in row])
    return len(rows)


def _cell_text(value: str) -> str:
    """A tab or a line break in a curated value would break a row: they are replaced by a space (the tables of T597 refuse them, MIBiG's free text may hold one)."""
    return value.replace("\t", " ").replace("\r", " ").replace("\n", " ")


def _gene_models(genbank: Path | None):
    """The exon structure of the genes of ``genbank`` (BGC Mining's GenBank), for the GFF3's ``exon`` and phased ``CDS`` lines (T627); none when there is no GenBank."""
    if genbank is None or not Path(genbank).is_file():
        return None
    from Bio import SeqIO

    return gene_models_from_records(SeqIO.parse(str(genbank), "genbank"))


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def write_annotation_exports(
    report: BgcAnnotateReport,
    consolidated_json: Path,
    genbank: Path | None,
    exports_dir: Path,
) -> dict[str, Any]:
    """Write BGC Annotate's exports of ``report`` into ``exports_dir`` (``bgc_annotate/exports/``) and say what was
    written (the report's ``metadata.exports``).

    ``consolidated_json`` is the BGC Mining report the run annotated and ``genbank`` the GenBank beside it (``None``
    when no BGC has a gene: no GenBank is exported then). The files are written into a directory beside
    ``exports_dir`` and put in its place once all are written, so the directory holds one run's exports, whole. A
    report whose summaries are not those of ``consolidated_json`` raises ``ValueError``; nothing is written then.
    """
    consolidated_json = Path(consolidated_json)
    consolidated = _read_consolidated(consolidated_json)
    features = annotation_features(report, consolidated, source=exports_dir.parent / BGC_ANNOTATE_REPORT.name)
    if not features.available:
        raise ValueError(features.reason)
    annotated = annotated_consolidated_report(consolidated, report)
    staging = exports_dir.with_name(f".{exports_dir.name}.partial")
    _remove(staging)
    staging.mkdir(parents=True)
    try:
        write_consolidated_tsv(annotated, staging / ANNOTATED_TSV)
        write_consolidated_gff3(annotated, staging / ANNOTATED_GFF3, include_outside_genes=True, gene_models=_gene_models(genbank))
        write_gene_table(features.genes, staging / ANNOTATED_GENES_TSV)
        curated_compounds = write_curated_compound_table(report, staging / CURATED_COMPOUNDS_TSV)
        if genbank is not None and annotated.bgcs:
            slices = export_annotated_bgc_genbanks(
                Path(genbank),
                annotated.bgcs,
                {gene.locus_tag: gene for gene in report.genes},
                staging / ANNOTATED_CLUSTERS_DIR,
            )
        else:
            slices = AnnotatedSliceResult(
                not_written={bgc.consolidated_id: "no GenBank was read: no BGC has a gene" for bgc in annotated.bgcs}
            )
    except BaseException:
        _remove(staging)
        raise
    _remove(exports_dir)
    staging.rename(exports_dir)
    outside = {} if annotated.genes_outside_bgcs is None else {"genes_outside_bgcs": len(annotated.genes_outside_bgcs)}
    return {
        "status": "written",
        "files": sorted(path.relative_to(exports_dir).as_posix() for path in exports_dir.rglob("*") if path.is_file()),
        "bgcs": len(annotated.bgcs),
        "gene_rows": len(features.genes),
        "curated_compound_rows": curated_compounds,
        **outside,
        "genbank_files": len(slices.written),
        "genbank_cds_annotated": slices.cds_annotated,
        "genbank_not_written": dict(sorted(slices.not_written.items())),
    }
