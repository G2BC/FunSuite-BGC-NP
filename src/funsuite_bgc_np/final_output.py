"""``h_final_output/``: the deliverables of a sample, built once from the merged report (T620, T612 part c; board decision 70).

``funsuite export <sample dir>`` (and the end of a run) reads the dataset the web serves (``merge_step_reports``'s result, on disk as
``merged/fungi_bgc_merged.json`` in layout 1) through :class:`~funsuite_bgc_np.results_layout.ResultsLayout` and writes, in
``<sample dir>/h_final_output/``:

* ``<sample>.json``: that report plus ``final_report`` (schema version, layout, the step statuses and the other files with their sha256;
  ``resources/schema/final_report.schema.json``);
* ``<sample>.gbk``: the whole input sequence(s) of BGC Mining's GenBank with each BGC's ``region`` (class, tier, tools, MIBiG hit and the curated
  label, structure basis and SMILES, classes, headline properties) and, on every annotated CDS (a Gene Prediction gene no BGC lists too, T636), BGC Annotate's ``/fs_*`` qualifiers, CoreFinder's
  ``/fs_corefinder_label``, ``/product`` with its source and the other genes' identity; a ``##FunSuite-Data##`` structured comment records the versions and the step statuses (antiSMASH feature
  keys, D-O3: an analysis GenBank, not an INSDC submission file);
* ``<sample>.gff3``: the BGCs (the consolidation's ``biosynthetic_gene_cluster`` lines) and every gene of the sequence with its ``mRNA``, ``exon`` and ``CDS`` lines from the final GenBank's gene models
  (:mod:`~funsuite_bgc_np.final_gff3`), BGC Annotate's ``fs_*`` attributes and ``bgc=<ids>`` on a BGC gene: valid GFF3 1.26;
* ``<sample>.bgc_summary.tsv``: one row per BGC across all five steps (the curated-match label and the structure of record included);
* ``<sample>.compounds.tsv``: one row per BGC and structure, curated (the join's ``structure_of_record.json``) or predicted;
* ``<sample>.genes.tsv``: one row per gene of a BGC and, for a Gene Prediction sequence, one row per gene no BGC lists (T636), each with CoreFinder's label and status (T823: CoreFinder labels only the genes of a BGC a detector called), the gene's name with where it comes from (``gene_name_source``: the input's, or the symbol of a characterized gene of the same species, T782) and its CAZy families (``cazy_families``, T811);
* ``<sample>.genome_summary.tsv``: one wide row (D-O4 = A), so a cohort's files concatenate;
* ``README.txt`` (what each file and column is) and ``manifest.tsv`` (every file with size and sha256).

Every number in a TSV is read from the report and never computed again (``tests/test_final_output.py`` checks the round trip). The
whole-sequence GenBank and GFF3 and the Starship elements are T621.
"""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path
from typing import Any

from . import __version__, provenance
from .consolidation.corefinder_evidence import COREFINDER_EVIDENCE_KEY, COREFINDER_NAME
from .consolidation.etl import BGC_GFF3_TYPE, LEGACY_BGC_GFF3_TYPES
from .consolidation.models import (
    HOST_LOCALIZATION_NONE,
    HOST_LOCALIZATION_NOT_ASSESSED,
    HOST_LOCALIZATION_SEPARATOR,
    annotator_tool_names,
    cazy_families_text,
    detector_tool_names,
    tool_key,
)
from .final_detection import DETECTION_COLUMNS, STARSHIP_DETECTION_COLUMNS, detection_cells, no_bgc_detected
from .final_detection import readme_lines as detection_readme_lines
from .final_genes import (
    COREFINDER_QUALIFIER,
    GENE_COVERAGE_COLUMNS,
    corefinder_facts,
    coverage_cells,
    coverage_readme_lines,
    gene_coverage,
    is_step0_input,
    readme_lines,
    weak_gene_model_cell,
    weak_gene_model_cells,
    step0_kept_genes,
)
from .final_gff3 import gene_lines, read_antismash_domains, read_interproscan_matches
from .genbank_writer import write_genbank
from .weak_gene_model import WEAK_GENE_MODEL_COUNT_COLUMN, WEAK_GENE_MODEL_GENE_COLUMN
from .results_layout import FOLDERS, ResultsLayout, refresh_manifest
from .starship import COMPONENT_COLUMNS as STARSHIP_COMPONENT_COLUMNS
from .starship import SUMMARY_COLUMNS as STARSHIP_BASE_COLUMNS
from .starship import component_rows as starship_component_rows
from .starship import gene_attributes as starship_gene_attributes
from .starship import genbank_features as starship_genbank_features
from .starship import gff3_lines as starship_gff3_lines
from .starship import starbase_comment_of, starship_block, summary_row
from .step_reports import BGC_MINING_GENBANK, MERGED_DATASET_REPORT, STRUCTURE_OF_RECORD_REPORT

SCHEMA_VERSION = "1"
METHOD = "funsuite-heuristic:final-output"
FINAL_DIR = FOLDERS["final"]

BGC_SUMMARY_COLUMNS = (
    "sample", "bgc_id", "scaffold", "start", "end", "genes", "consensus_class", "tier", "core_start", "core_end", "core_status", "tools",
    "evidence_tools", "split_from", "mibig_accession", "mibig_similarity", "mibig_analogue_status", "known_cluster", "curated_label",
    "curated_label_name", "curated_record", "curated_compounds", "nearest_captain", "starship_element", "starship_family", "starship_containment", "resistance_candidate_state", "resistance_candidates", "host_localization_assessed", "host_localization_compartments", "host_localization_genes", "annotation_role_counts", "annotation_level_counts", "annotation_level_counts_independent",
    "structure_route", "structure_source", "structure_of_record", "structure_of_record_reason", "smiles", "structure_completeness",
    "wildcard_status", "structure_scope", "classyfire_class", "npclassifier_pathway", "mibig_chemical_class", "funsuite_rule_based_class", "molecular_weight", "logp", "qed",
    "antibacterial_score", "antifungal_score", "cytotoxic_anticancer_score",
)
COMPOUND_COLUMNS = ("sample", "bgc_id", "basis", "name", "key", "smiles", "inchikey", "formula", "mass", "origin", "curated_label", "record_id")
GENE_COLUMNS = (
    "sample", "bgc_id", "locus_tag", "gene_name", "gene_name_source", "product", "product_source", "start", "end", "strand", "role", "level", "level_independent", "protein_class",
    "cazy_families", "ec", "localization", "secretion_class", "virulence_association", "virulence_level", "virulence_evidence_kinds", "effector_candidate", "predicted_virulence_role", "self_resistance_candidate", "busco_model", "target_family", "host_localization", "host_localization_window", "integrity", "integrity_kind", "integrity_source", "flags", WEAK_GENE_MODEL_GENE_COLUMN, "origins", "in_bgc", "corefinder_label", "corefinder_status",
)
GENOME_COLUMNS = (
    "sample", "organism", "strain", "tax_id", "assembly_id", "bgcs", "tier_multi_evidence", "tier_single_evidence", "tier_anchor_only", "classes",
    "genes_in_bgcs",
    "known_cluster_counts", "structure_of_record_counts", "starfish_captains", "step_status", "funsuite_version", "layout_version",
)
#: The coverage columns ``starship_summary.tsv`` gains (T638); its ``genes_kept`` is Gene Prediction's own count, already a column.
STARSHIP_COVERAGE_COLUMNS = tuple(c for c in GENE_COVERAGE_COLUMNS if c not in STARSHIP_BASE_COLUMNS)
# The written column order of the two summaries, in one place: the original columns, the gene coverage (T638), the detected BGCs
# with the no-BGC flag first (T644), and LAST the FunSuite code that made the output (T645; `funsuite_version` is the genome summary's own)
# T783 puts `genes_weak_gene_model` in front of the coverage columns, so those and the detection ones stay one run at the end
GENOME_SUMMARY_COLUMNS = (*GENOME_COLUMNS, WEAK_GENE_MODEL_COUNT_COLUMN, *GENE_COVERAGE_COLUMNS, *DETECTION_COLUMNS, *provenance.PROVENANCE_COLUMNS)
STARSHIP_SUMMARY_COLUMNS = (
    *STARSHIP_BASE_COLUMNS, WEAK_GENE_MODEL_COUNT_COLUMN, *STARSHIP_COVERAGE_COLUMNS, *STARSHIP_DETECTION_COLUMNS, "funsuite_version", *provenance.PROVENANCE_COLUMNS
)

ROLES = {
    "json": "the merged report of every step that ran, with final_report",
    "bgc_summary": "one row per BGC across all five steps",
    "compounds": "one row per BGC and structure (curated or predicted)",
    "genes": "one row per gene of a BGC and, for a Gene Prediction sequence, one row per gene no BGC lists",
    "genome_summary": "one wide row for the sample",
    "gbk": "the whole sequence with the BGCs and every step's qualifiers",
    "gff3": "the BGCs and every gene with its mRNA, exon and CDS lines",
    "starship_summary": "one row per Starship element (curated Starbase record, every starfish captain call with its family and state, the components by family and state)",
    "starship_components": "one row per Starship component: a locus of one of starfish's six gene families with its gene, profiles, domain coverage and state (intact, disrupted, truncated, remnant)",
    "readme": "this folder's description",
    "manifest": "every file here with its size and sha256",
}


def clean_gff3(text: str, lengths: dict[str, int] | None = None) -> str:
    """The GFF3 text GFF3 1.26 accepts: no attribute without a value (``tools=``) and a ``##sequence-region`` line for each sequence (``lengths``)."""
    lines = []
    for line in text.splitlines():
        fields = line.split("\t")
        if not line.startswith("#") and len(fields) == 9:
            fields[8] = ";".join(a for a in fields[8].split(";") if not a.endswith("=") and a)
            line = "\t".join(fields)
        lines.append(line)
        if line.startswith("##gff-version"):
            lines.extend(f"##sequence-region {name} 1 {length}" for name, length in sorted((lengths or {}).items()))
    return "\n".join(lines) + "\n"


def _region_extras(bgc: dict[str, Any], entry: dict[str, Any]) -> dict[str, str]:
    """The qualifiers BGC Annotate, Chemical Structure, Chemical Classification and Bioactivity & Properties add to a BGC's ``region`` feature (empty values left out)."""
    annotation = bgc.get("annotation") or {}
    match = annotation.get("curated_match") or {}
    cargo = annotation.get("starship_cargo") or {}
    resistance = annotation.get("resistance_candidates") or {}
    record = entry.get("structure_of_record") or {}
    structure = bgc.get("structure_prediction") or {}
    classification = bgc.get("chemical_classification") or {}
    bioactivity = bgc.get("bioactivity_properties") or {}
    extras = {
        "curated_match_label": match.get("label"), "curated_match_record": _get(match, "best", "record_id"),
        "curated_compounds": _join(record.get("compound_names")), "structure_of_record": record.get("basis"),
        "structure_route": structure.get("structure_route"), "structure_source": structure.get("structure_source"),
        "structure_smiles": structure.get("predicted_structure_smiles"), "classyfire_class": classification.get("classyfire_class"),
        "npclassifier_pathway": classification.get("npclassifier_pathway"), "molecular_weight": bioactivity.get("molecular_weight"),
        "qed": bioactivity.get("qed"),
        # T686: where the BGC lies in its Starship element (T685's row): a position, empty for a BGC with no row
        "starship_element": cargo.get("element"), "starship_family": cargo.get("family"), "starship_containment": cargo.get("containment"),
        # T694 (policy P6): whether the two-allele test could be made for the BGC and which genes passed it; a statement about the cluster, no role. Empty for a BGC with no block (not recorded)
        "resistance_candidate_state": resistance.get("status"), "resistance_candidates": _resistance_genes(resistance),
        # T831: what LOCALIZER found among the cluster's secreted proteins, inside a PLANT cell; empty for a BGC with no block (not recorded)
        **_host_localization_cells_of_bgc(annotation.get("host_localization") or {}),
    }
    return {name: str(value) for name, value in extras.items() if value not in (None, "")}


def _host_localization_cells_of_bgc(block: dict[str, Any]) -> dict[str, str]:
    """The BGC's host-localization columns (T831): the secreted proteins asked about, the compartments of the HOST PLANT cell with
    the genes counted per compartment, and the genes with a call. ``{}`` for a BGC with no block (not recorded, or the host gate),
    never a zero."""
    if not block:
        return {}
    return {
        "host_localization_assessed": str(block.get("genes_assessed", "")),
        # the same string the annotated BGC table writes (`chloroplast:1;nucleus:1`), so one column name means one format everywhere
        "host_localization_compartments": ";".join(f"{name}:{count}" for name, count in sorted((block.get("by_compartment") or {}).items())),
        "host_localization_genes": _join([g.get("locus_tag") for g in block.get("genes") or [] if isinstance(g, dict)]),
    }


def _resistance_genes(block: dict[str, Any]) -> str:
    """The locus tags of a BGC's resistance candidates, ``;``-joined: empty for a BGC with none, for a test that is not assessable and for a BGC with no block (the state column tells them apart)."""
    return _join([c.get("locus_tag") for c in block.get("candidates") or [] if isinstance(c, dict)])


def write_final_genbank_and_gff3(
    sample_dir: Path, data: dict[str, Any], curated: dict[str, dict[str, Any]], out: Path, sample: str, versions: dict[str, Any], block: dict[str, Any] | None = None
) -> list[Path]:
    """``<sample>.gbk`` and ``<sample>.gff3`` from BGC Mining's GenBank and the merged report; ``[]`` when the tree has no BGC Mining GenBank (no BGC has a gene)."""
    from Bio import SeqIO

    from .consolidation.etl import write_consolidated_gff3
    from .consolidation.genome_io import export_consolidated_genbank
    from .consolidation.models import ConsolidatedSampleReport

    source = ResultsLayout(sample_dir).locate(BGC_MINING_GENBANK)
    if not source.is_file():
        return []
    report = ConsolidatedSampleReport.model_validate(data)
    records = {}
    for record in SeqIO.parse(str(source), "genbank"):  # BGC Mining's own region and cand_cluster features are made again from the report
        record.features = [
            f for f in record.features
            if not (f.type == "region" and "region_id" in f.qualifiers) and not (f.type == "cand_cluster" and "parent_cluster" in f.qualifiers)
        ]
        records[record.id] = record
    gbk = out / f"{sample}.gbk"
    export_consolidated_genbank(records, report, gbk)
    written = list(SeqIO.parse(str(gbk), "genbank"))
    starship_genes = starship_gene_attributes(block)  # the genes that are Starship components (T628): their family, state and, when degraded, the note
    extras = {bgc.get("consolidated_id"): _region_extras(bgc, curated.get(bgc.get("consolidated_id")) or {}) for bgc in data.get("bgcs", [])}
    labels = {tag: fact["label"] for tag, fact in corefinder_facts(data).items() if fact["label"]}  # CoreFinder's label of every gene it labelled (T636; only a gene of a BGC a detector called has one, T823)
    for record in written:
        for feature in record.features:
            if feature.type == "CDS" and (feature.qualifiers.get("locus_tag") or [None])[0] in labels:
                feature.qualifiers[COREFINDER_QUALIFIER] = [labels[feature.qualifiers["locus_tag"][0]]]
            if feature.type == "region":
                for name, value in extras.get((feature.qualifiers.get("region_id") or [None])[0], {}).items():
                    feature.qualifiers[name] = [value]
            elif feature.type == "CDS" and (feature.qualifiers.get("locus_tag") or [None])[0] in starship_genes:
                said = starship_genes[feature.qualifiers["locus_tag"][0]]
                feature.qualifiers["starship_component"] = [said["starship_component"]]
                feature.qualifiers["starship_component_state"] = [said["starship_component_state"]]
                if "starship_component_note" in said:  # a disrupted or truncated component says its state and the lesion in the note, never in the product name
                    feature.qualifiers["note"] = [*feature.qualifiers.get("note", []), said["starship_component_note"]]
        if block is not None:
            record.features.extend(starship_genbank_features(block, record.id, len(record.seq), str(record.seq)))
            record.features.sort(key=lambda f: (int(f.location.start), int(f.location.end)))
        comment = dict(record.annotations.get("structured_comment") or {})
        comment["FunSuite-Data"] = {key: str(value) for key, value in versions.items()}  # short values: Biopython wraps a long one into its neighbour
        record.annotations["structured_comment"] = comment
    write_genbank(written, gbk)
    gff3 = out / f"{sample}.gff3"
    write_consolidated_gff3(report, gff3, include_outside_genes=True)
    # the BGC lines are the consolidation writer's; every gene comes from the final GenBank's own gene models (final_gff3)
    membership: dict[str, list[str]] = {}
    for bgc in data.get("bgcs", []):
        for gene in bgc.get("genes") or []:
            membership.setdefault(gene.get("locus_tag"), []).append(bgc.get("consolidated_id"))
    bgc_lines = [line for line in gff3.read_text(encoding="utf-8").splitlines() if len(line.split("\t")) > 2 and line.split("\t")[2] in (BGC_GFF3_TYPE, *LEGACY_BGC_GFF3_TYPES)]
    # (no blank line when there is no BGC line: a Starship no detector called has none, T823)
    text = clean_gff3("##gff-version 3\n" + "".join(line + "\n" for line in bgc_lines), {r.id: len(r.seq) for r in written})
    matches = read_interproscan_matches(ResultsLayout(sample_dir).locate("bgc_annotate/interproscan/interproscan.tsv"))
    domains = read_antismash_domains(ResultsLayout(sample_dir).tool_dir("bgc_mining", "antismash"))
    text += "".join(line + "\n" for record in written for line in gene_lines(record, membership, matches, domains, starship_genes))
    if block is not None:
        for record in written[:1]:  # the Starship record is the one sequence Gene Prediction handed over
            text += "".join(line + "\n" for line in starship_gff3_lines(block, record.id, len(record.seq), str(record.seq)))
    gff3.write_text(text, encoding="utf-8")
    return [gbk, gff3]


class FinalOutputError(RuntimeError):
    """The final output cannot be made (no merged report); the message names the command that writes it."""


def _self_resistance_cell(block: dict[str, Any]) -> str | None:
    """``true`` / ``false`` for a gene with an R2 row, ``not_assessable`` when the test is undefined for the input (never ``false`` for it), empty for a gene with no record (T694)."""
    if block.get("candidate") is not None:
        return str(block["candidate"]).lower()
    return "not_assessable" if block.get("not_assessable_reason") else None


def _host_localization_cells(block: dict[str, Any]) -> tuple[str | None, str | None]:
    """The compartments of the HOST PLANT cell LOCALIZER called for the gene and the transit peptide's window in the full protein (T831).

    ``chloroplast(0.999);nucleus`` and ``chloroplast:120-141``; ``none`` when LOCALIZER was asked and called nothing (a result) and
    ``not_assessed`` when it was not asked; both empty for a gene with no record (never ``none``).
    """
    if not block:
        return None, None
    if block.get("status") != "assessed":
        return HOST_LOCALIZATION_NOT_ASSESSED, None
    calls = block.get("calls") or []
    if not calls:
        return HOST_LOCALIZATION_NONE, None
    parts = [c["compartment"] if c.get("probability") is None else f"{c['compartment']}({c['probability']})" for c in calls]
    windows = [f"{c['compartment']}:{c['start']}-{c['end']}" for c in calls if c.get("start") is not None and c.get("end") is not None]
    return HOST_LOCALIZATION_SEPARATOR.join(parts), (HOST_LOCALIZATION_SEPARATOR.join(windows) or None)


def _join(values: Any) -> str:
    if values is None:
        return ""
    if isinstance(values, (list, tuple)):
        return ";".join(str(v) for v in values)
    if isinstance(values, dict):
        return ";".join(f"{k}={v}" for k, v in values.items())
    return str(values)


def _cell(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(value)


def _get(obj: Any, *path: str) -> Any:
    for key in path:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def _write_tsv(path: Path, columns: tuple[str, ...], rows: list[dict[str, Any]]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow([_cell(row.get(column)) for column in columns])


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _curated_entries(sample_dir: Path) -> dict[str, dict[str, Any]]:
    """The join's entries by BGC id (an empty dict when the tree has none: a tree made before T602, or a run whose join was not made)."""
    path = ResultsLayout(sample_dir).locate(STRUCTURE_OF_RECORD_REPORT)
    if not path.is_file():
        return {}
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {entry.get("bgc_id"): entry for entry in report.get("entries", []) if isinstance(entry, dict)}


def _evidence_tools(bgc: dict[str, Any], predicted: list[str]) -> list[str]:
    """The annotators of the BGC (CoreFinder, BiG-SCAPE, the MIBiG search: T447), apart from its detectors: the names of ``bgc_annotator_names`` of the consolidation, read from the dict.
    CoreFinder is listed when its answer is kept as evidence only (T611: no ``tool_predictions`` entry) as well as when it is a prediction."""
    names = set(annotator_tool_names(predicted))
    if (bgc.get("metadata") or {}).get(COREFINDER_EVIDENCE_KEY) and not any(tool_key(name) == tool_key(COREFINDER_NAME) for name in names):
        names.add(COREFINDER_NAME)
    return sorted(names)


def bgc_summary_rows(data: dict[str, Any], curated: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    sample = data.get("sample_id", "")
    rows = []
    for bgc in data.get("bgcs", []):
        bid = bgc.get("consolidated_id")
        annotation = bgc.get("annotation") or {}
        match = annotation.get("curated_match") or {}
        analogue = annotation.get("mibig_analogue") or {}
        cargo = annotation.get("starship_cargo") or {}
        resistance = annotation.get("resistance_candidates") or {}
        entry = curated.get(bid) or {}
        record = entry.get("structure_of_record") or {}
        structure = bgc.get("structure_prediction") or {}
        classification = bgc.get("chemical_classification") or {}
        bioactivity = bgc.get("bioactivity_properties") or {}
        hit = bgc.get("mibig_top_hit") or {}
        core = bgc.get("core") or {}
        predicted = [p["tool_name"] for p in bgc.get("tool_predictions") or [] if isinstance(p, dict) and p.get("tool_name")]
        row = {
            "sample": sample, "bgc_id": bid, "scaffold": bgc.get("scaffold"), "start": bgc.get("max_start"), "end": bgc.get("max_end"),
            "genes": len(bgc.get("genes") or []), "consensus_class": bgc.get("consensus_class"), "tier": bgc.get("consensus_tier"),
            "core_start": core.get("start"), "core_end": core.get("end"), "core_status": core.get("status"),
            "tools": _join(detector_tool_names(predicted)), "evidence_tools": _join(_evidence_tools(bgc, predicted)),
            "split_from": bgc.get("split_from"),
            "mibig_accession": hit.get("accession") or hit.get("mibig_accession"), "mibig_similarity": hit.get("similarity"),
            "mibig_analogue_status": analogue.get("status"), "known_cluster": match.get("known_cluster") or analogue.get("known_cluster"),
            "curated_label": match.get("label"), "curated_label_name": match.get("label_name"),
            "curated_record": _get(match, "best", "record_id"), "curated_compounds": _join(record.get("compound_names")),
            "nearest_captain": _get(bgc, "mobilome", "nearest_captain", "gene_id") or _get(bgc, "mobilome", "nearest_captain", "locus_tag"),
            "starship_element": cargo.get("element"), "starship_family": cargo.get("family"), "starship_containment": cargo.get("containment"),
            "resistance_candidate_state": resistance.get("status"), "resistance_candidates": _resistance_genes(resistance) or None,
            **{k: v or None for k, v in _host_localization_cells_of_bgc(annotation.get("host_localization") or {}).items()},
            "annotation_role_counts": _join({k: v for k, v in (annotation.get("role_counts") or {}).items() if v}),
            "annotation_level_counts": _join({k: v for k, v in (annotation.get("level_counts") or {}).items() if v}),
            # T731 (T437, T535): the same counts over each gene's level without the hits to references of the same strain or species; empty = not assessed (the BGC has a gene that was not), never a copy
            "annotation_level_counts_independent": _join({k: v for k, v in (annotation.get("level_counts_independent") or {}).items() if v}) if annotation.get("level_counts_independent") is not None else None,
            "structure_route": structure.get("structure_route"), "structure_source": structure.get("structure_source"),
            "structure_of_record": record.get("basis"), "structure_of_record_reason": record.get("reason"),
            "smiles": structure.get("predicted_structure_smiles"), "structure_completeness": _get(structure, "structure_completeness", "status"),
            "wildcard_status": _get(structure, "structure_completeness", "wildcard_status"), "structure_scope": structure.get("structure_scope"),
            "classyfire_class": classification.get("classyfire_class"), "npclassifier_pathway": classification.get("npclassifier_pathway"),
            "mibig_chemical_class": _get(classification, "mibig_chemical_class", "class") if isinstance(classification.get("mibig_chemical_class"), dict) else classification.get("mibig_chemical_class"),
            "funsuite_rule_based_class": classification.get("funsuite_rule_based_class"),
            "molecular_weight": bioactivity.get("molecular_weight"), "logp": bioactivity.get("logp"), "qed": bioactivity.get("qed"),
            "antibacterial_score": bioactivity.get("antibacterial_score"), "antifungal_score": bioactivity.get("antifungal_score"),
            "cytotoxic_anticancer_score": bioactivity.get("cytotoxic_anticancer_score"),
        }
        rows.append(row)
    return rows


def compound_rows(data: dict[str, Any], curated: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    sample = data.get("sample_id", "")
    rows = []
    for bgc in data.get("bgcs", []):
        bid = bgc.get("consolidated_id")
        entry = curated.get(bid) or {}
        for compound in entry.get("curated_structures") or []:
            rows.append({
                "sample": sample, "bgc_id": bid, "basis": _get(entry, "structure_of_record", "basis"), "name": compound.get("name"),
                "key": compound.get("key"), "smiles": compound.get("smiles"), "inchikey": compound.get("inchikey"),
                "formula": compound.get("formula"), "mass": compound.get("mass"), "origin": compound.get("structure_origin"),
                "curated_label": compound.get("label"), "record_id": compound.get("record_id"),
            })
        smiles = _get(bgc, "structure_prediction", "predicted_structure_smiles")
        if smiles:
            rows.append({"sample": sample, "bgc_id": bid, "basis": "predicted", "smiles": smiles, "origin": f"funsuite:{_get(bgc, 'structure_prediction', 'method') or 'chemical_structure'}"})
    return rows


def gene_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per gene of a BGC (a gene two BGCs list has a row in each) and, for a Gene Prediction sequence, one row per gene no BGC lists (``genes_outside_bgcs``: empty ``bgc_id``,
    ``in_bgc`` ``no``), then CoreFinder's label, status and scope of the gene (:func:`~funsuite_bgc_np.final_genes.corefinder_facts`). A report with no ``genes_outside_bgcs``
    (a genome input, or a Gene Prediction report written before T614) gives the BGC genes alone."""
    sample = data.get("sample_id", "")
    facts = corefinder_facts(data)
    rows = []

    def row(gene: dict[str, Any], bgc_id: str | None) -> dict[str, Any]:
        ann = gene.get("annotation") or {}
        axis = ann.get("virulence") or {}  # T686 (policy P19): the virulence axis, a property beside the role; empty cells where it was not assessed
        resistant = ann.get("self_resistance") or {}  # T694 (policy P6): the resistance track's record of the gene, a property beside the role; empty cells where there is none
        cf = facts.get(gene.get("locus_tag")) or {}
        # the gene's name (T782): the input's, else the symbol of a characterized gene of the same species with its source (swissprot_fungi:<accession> or funbgcs:<protein id>)
        name, name_source = ann.get("gene_name") or gene.get("gene_name"), "input_annotation"
        if not name:
            name, name_source = ann.get("gene_symbol"), ann.get("gene_symbol_source")
        return {
            "sample": sample, "bgc_id": bgc_id, "locus_tag": gene.get("locus_tag"),
            "gene_name": name, "gene_name_source": name_source, "product": ann.get("product") or gene.get("product"),
            "product_source": ann.get("product_source"), "start": gene.get("start"), "end": gene.get("end"), "strand": gene.get("strand"),
            "role": ann.get("role"), "level": ann.get("level"), "level_independent": ann.get("level_independent"), "protein_class": ann.get("protein_class"),
            "cazy_families": cazy_families_text(ann.get("cazy_families")),  # T811: every CAZy family of the gene in the recorded order, comma separated (`GH55,CBM50`); empty for none and for not assessed
            "ec": _join(ann.get("ec")),
            "localization": ann.get("localization"), "secretion_class": ann.get("secretion_class"),
            "virulence_association": axis.get("association"), "virulence_level": axis.get("association_level"), "virulence_evidence_kinds": _join(axis.get("evidence_kinds")),
            "effector_candidate": None if axis.get("effector_candidate") is None else str(axis["effector_candidate"]).lower(), "predicted_virulence_role": axis.get("predicted_virulence_role"),
            "self_resistance_candidate": _self_resistance_cell(resistant), "busco_model": resistant.get("busco_model"), "target_family": resistant.get("target_family"),
            # T831: where LOCALIZER predicts the protein would go inside a PLANT cell (never the fungal cell's localization, which is the `localization` column)
            "host_localization": _host_localization_cells(ann.get("host_localization") or {})[0],
            "host_localization_window": _host_localization_cells(ann.get("host_localization") or {})[1],
            "integrity": ann.get("integrity"),
            "integrity_kind": ann.get("integrity_kind"),
            "integrity_source": ann.get("integrity_source"),  # T824: where the verdict comes from (pirsr: InterProScan's PIRSR, positive only)  # T820: which integrity check the verdict is of (catalytic or domain); empty where no check applies or the report records none
            "flags": _join([f.get("flag") for f in ann.get("flags") or []]),
            WEAK_GENE_MODEL_GENE_COLUMN: weak_gene_model_cell(gene),  # T783: Gene Prediction's flag, apart from BGC Annotate's flags
            "origins": _join(sorted({o.get("tool") for o in gene.get("origins") or [] if isinstance(o, dict) and o.get("tool")})),
            "in_bgc": "yes" if bgc_id else "no", "corefinder_label": cf.get("label"), "corefinder_status": cf.get("status"),
        }

    for bgc in data.get("bgcs", []):
        rows.extend(row(gene, bgc.get("consolidated_id")) for gene in bgc.get("genes") or [])
    rows.extend(row(gene, None) for gene in data.get("genes_outside_bgcs") or [])
    return rows


def genome_row(data: dict[str, Any], curated: dict[str, dict[str, Any]], layout_version: int, block: dict[str, Any] | None = None) -> dict[str, Any]:
    tiers = data.get("tier_summary") or {}
    known: dict[str, int] = {}
    for bgc in data.get("bgcs", []):
        label = _get(bgc, "annotation", "curated_match", "known_cluster") or _get(bgc, "annotation", "mibig_analogue", "known_cluster") or "not_recorded"
        known[label] = known.get(label, 0) + 1
    basis: dict[str, int] = {}
    for entry in curated.values():
        b = _get(entry, "structure_of_record", "basis")
        basis[b] = basis.get(b, 0) + 1
    by_step = (data.get("metadata") or {}).get("step_status") or {}
    status = {step: value.get("level") if isinstance(value, dict) else value for step, value in by_step.items()}
    return {
        "sample": data.get("sample_id"), "organism": data.get("organism"), "strain": data.get("strain"), "tax_id": data.get("tax_id"),
        "assembly_id": data.get("assembly_id"), "bgcs": len(data.get("bgcs") or []), "tier_multi_evidence": tiers.get("multi_evidence"),
        "tier_single_evidence": tiers.get("single_evidence"), "tier_anchor_only": tiers.get("anchor_only"),
        "classes": _join(data.get("class_summary")),
        "genes_in_bgcs": sum(len(b.get("genes") or []) for b in data.get("bgcs", [])), "known_cluster_counts": _join(known),
        "structure_of_record_counts": _join(basis),
        # every starfish YR call, whichever step made it (T628): Gene Prediction's own, else BGC Mining's (the starship block reads both), else the dataset's
        "starfish_captains": len((block or {}).get("starfish_captains") or data.get("starfish_captains") or []),
        "step_status": _join(status), "funsuite_version": __version__, "layout_version": layout_version,
    }


def _readme(sample: str, present: set[str], notes: list[str] | None = None) -> str:
    lines = [f"FunSuite-BGC-NP final output of {sample} (funsuite {__version__}, method {METHOD}, schema {SCHEMA_VERSION}).", ""]
    files = {
        f"{sample}.json": ROLES["json"], f"{sample}.gbk": ROLES["gbk"], f"{sample}.gff3": ROLES["gff3"], f"{sample}.bgc_summary.tsv": ROLES["bgc_summary"], f"{sample}.compounds.tsv": ROLES["compounds"],
        f"{sample}.genes.tsv": ROLES["genes"], f"{sample}.genome_summary.tsv": ROLES["genome_summary"], f"{sample}.starship_summary.tsv": ROLES["starship_summary"], f"{sample}.starship_components.tsv": ROLES["starship_components"], "manifest.tsv": ROLES["manifest"],
    }
    lines += [f"{name}: {role}" for name, role in files.items() if name in present or name == "manifest.tsv" or name.endswith(".json")]
    lines += ["", "Every value is read from the report (docs/data_dictionary.md defines the fields); an empty cell is 'not recorded' or 'none'.", ""]
    for title, columns in (("bgc_summary", BGC_SUMMARY_COLUMNS), ("compounds", COMPOUND_COLUMNS), ("genes", GENE_COLUMNS), ("genome_summary", GENOME_SUMMARY_COLUMNS)):
        lines.append(f"{title} columns: " + ", ".join(columns))
    if f"{sample}.starship_summary.tsv" in present:
        lines.append("starship_summary columns: " + ", ".join(STARSHIP_SUMMARY_COLUMNS))
        lines.append(
            "starship_summary: starfish_captains lists every starfish YR call (none is 'the' captain) and starfish_captain_details gives each with its family, score, E-value, domain coverage, state and span; "
            "components counts the Starship components by family and state (tyr:intact=1,disrupted=1;myb:intact=1)."
        )
    if f"{sample}.starship_components.tsv" in present:
        lines.append("starship_components columns: " + ", ".join(STARSHIP_COMPONENT_COLUMNS))
        lines.append(
            "starship_components: one row per locus of starfish's six gene families (tyr, duf3723, fre, myb, nlr, plp); state is intact, disrupted (a called frameshift or in-frame stop in the gene's CDS, "
            "in one of its introns or at its terminal stop codon), truncated (its protein covers too little of the family profile) or remnant (domain hits and no gene); profiles are source:accession:bitscore:evalue "
            "joined by '|', lesions are call:signal:start-end:where joined by '|'."
        )
    lines += notes or []
    lines.append(
        "bgc_summary: tools lists the BGC's detectors (the set of the BGC's metadata.tools and tool_count: antiSMASH, f-BGM, FunBGCeX, CASSIS, icsBGC ...); evidence_tools lists the annotators that "
        "gave it evidence only (CoreFinder, BiG-SCAPE, the MIBiG search): they never count as detecting the BGC."
    )
    lines += ["", "GFF3 domain lines (protein_match) are InterProScan's matches on the BGC proteins, placed through the CDS segments. Lists inside a cell are separated by ';'."]
    return "\n".join(lines) + "\n"


def _readme_with_provenance(readme: str, code: provenance.Provenance, steps: dict[str, Any] | None = None) -> str:
    """The README with the code provenance (T645) right under its title line, a dirty tree's warning included, and, when the steps of the tree were written by
    different commits or with uncommitted changes, which (T651)."""
    title, _, rest = readme.partition("\n")
    return f"{title}\n{code.readme_text()}{provenance.steps_readme_text(steps)}{rest}"


def export_final_output(sample_dir: Path | str) -> dict[str, Any]:
    """Write ``h_final_output/`` for the sample and return ``final_report``. Raises :class:`FinalOutputError` without a merged report."""
    sample_dir = Path(sample_dir)
    layout = ResultsLayout(sample_dir)
    merged = layout.locate(MERGED_DATASET_REPORT)
    if not merged.is_file():
        raise FinalOutputError(f"{sample_dir}: no merged report ({merged}); run `funsuite merge-reports {sample_dir}` first.")
    try:
        data = json.loads(merged.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FinalOutputError(f"{merged} cannot be read: {exc}") from exc
    sample = str(data.get("sample_id") or sample_dir.name)
    curated = _curated_entries(sample_dir)
    out = sample_dir / FINAL_DIR
    out.mkdir(parents=True, exist_ok=True)
    block = starship_block(sample_dir, data, starbase_comment_of(sample_dir))

    genes = gene_rows(data)
    tables = {
        "bgc_summary": (f"{sample}.bgc_summary.tsv", BGC_SUMMARY_COLUMNS, bgc_summary_rows(data, curated)),
        "compounds": (f"{sample}.compounds.tsv", COMPOUND_COLUMNS, compound_rows(data, curated)),
        "genes": (f"{sample}.genes.tsv", GENE_COLUMNS, genes),
    }
    code = provenance.current_provenance()  # T645
    written = []
    for role, (name, columns, rows) in tables.items():
        _write_tsv(out / name, columns, rows)
        written.append({"name": name, "role": role, "bytes": (out / name).stat().st_size, "sha256": _sha256(out / name), "rows": len(rows)})
    versions = {"Funsuite-Version": __version__, "Layout-Version": layout.version, "Schema-Version": SCHEMA_VERSION, "Method": METHOD}
    versions.update({"Funsuite-Commit": code.commit, "Funsuite-Dirty": code.columns()["funsuite_dirty"]})  # T645
    for step, value in ((data.get("metadata") or {}).get("step_status") or {}).items():
        versions[f"Status-{step.replace('_', '-')}"] = value.get("level") if isinstance(value, dict) else value
    for path in write_final_genbank_and_gff3(sample_dir, data, curated, out, sample, versions, block):
        written.append({"name": path.name, "role": path.suffix[1:], "bytes": path.stat().st_size, "sha256": _sha256(path)})
    # T638: a Gene Prediction input's kept genes counted against what the two written files and genes.tsv hold (the files are read back), so the summaries below carry the result
    coverage = gene_coverage(
        data, step0_kept_genes(sample_dir) if is_step0_input(data) else None, genes, out / f"{sample}.gbk", out / f"{sample}.gff3"
    )
    name = f"{sample}.genome_summary.tsv"
    detection = detection_cells(data)  # T644: what a detector found
    _write_tsv(
        out / name, GENOME_SUMMARY_COLUMNS, [{**genome_row(data, curated, layout.version, block), **code.columns(), **coverage_cells(coverage), **weak_gene_model_cells(data), **detection}]
    )
    written.append({"name": name, "role": "genome_summary", "bytes": (out / name).stat().st_size, "sha256": _sha256(out / name), "rows": 1})
    if block is not None:
        name = f"{sample}.starship_summary.tsv"
        _write_tsv(
            out / name, STARSHIP_SUMMARY_COLUMNS,
            [{
                **summary_row(sample, block, versions.get("Status-bgc-mining", "")), **code.columns(),
                **{k: v for k, v in coverage_cells(coverage).items() if k in STARSHIP_COVERAGE_COLUMNS}, **weak_gene_model_cells(data), **detection,
            }],
        )
        written.append({"name": name, "role": "starship_summary", "bytes": (out / name).stat().st_size, "sha256": _sha256(out / name), "rows": 1})
        if block.get("components"):  # one row per component, in the manifest, the README and the allow-list of GET /api/results/final-output (T628)
            name = f"{sample}.starship_components.tsv"
            rows = starship_component_rows(sample, block)
            _write_tsv(out / name, STARSHIP_COMPONENT_COLUMNS, rows)
            written.append({"name": name, "role": "starship_components", "bytes": (out / name).stat().st_size, "sha256": _sha256(out / name), "rows": len(rows)})
    notes = [*readme_lines(data), *coverage_readme_lines(coverage), *detection_readme_lines()]
    step_code = (data.get("metadata") or {}).get(provenance.STEP_PROVENANCE_KEY)  # T651: the code that wrote each step's report, as the merge copied it
    step_code = step_code if isinstance(step_code, dict) else None
    (out / "README.txt").write_text(_readme_with_provenance(_readme(sample, {entry["name"] for entry in written}, notes), code, step_code), encoding="utf-8")
    written.append({"name": "README.txt", "role": "readme", "bytes": (out / "README.txt").stat().st_size, "sha256": _sha256(out / "README.txt")})

    final_report = {
        "schema_version": SCHEMA_VERSION, "layout_version": layout.version,
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "method": METHOD, "sample": sample,
        "step_status": (data.get("metadata") or {}).get("step_status") or data.get("step_status") or {}, "files": written,
    }
    final_report.update(code.record())  # T645: the commit that made the output, and whether the tree had uncommitted changes
    if step_code is not None:  # T651: which code wrote each step, whether more than one commit did, and which steps were written with uncommitted changes; absent: no step recorded it
        final_report["step_provenance"] = step_code
        final_report.update(provenance.commits_summary(step_code))
    final_report["no_bgc_detected"] = no_bgc_detected(data)  # T644: true exactly when no BGC Mining detector called a BGC
    if coverage is not None:  # a Gene Prediction input only (T638); the key is absent for any other input and in a report written before it
        final_report["gene_coverage"] = coverage
    report = dict(data)
    if block is not None:
        report["starship"] = block
    report["final_report"] = final_report
    (out / f"{sample}.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")

    with open(out / "manifest.tsv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(("file", "role", "bytes", "sha256"))
        for entry in [*written, {"name": f"{sample}.json", "role": "json", "bytes": (out / f"{sample}.json").stat().st_size, "sha256": _sha256(out / f"{sample}.json")}]:
            writer.writerow((entry["name"], entry["role"], entry["bytes"], entry["sha256"]))
    refresh_manifest(sample_dir, data)  # the end of a run: the tree's own manifest, its `run` block read from the merged report held here (a layout-2 tree only)
    return final_report


def final_report_schema() -> dict[str, Any]:
    return json.loads(resources.files("funsuite_bgc_np").joinpath("resources/schema/final_report.schema.json").read_text(encoding="utf-8"))
