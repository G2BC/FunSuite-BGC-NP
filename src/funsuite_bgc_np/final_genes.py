"""What the final output says about each gene beyond BGC Annotate's summary: CoreFinder's label, its status and scope (T636), and the gene coverage check of a Gene Prediction run (T638).

Read from the merged report and never inferred: CoreFinder's per-gene label is ``GeneFeature.annotations["corefinder_function"]`` (``biosynthetic``, ``biosynthetic-additional``,
``other``, ``regulatory``, ``transport``: BGC-Finder's own words, written by ``etl.apply_corefinder_labels`` on the genes of the BGCs and, with Gene Prediction, on the genes no BGC lists), and
what became of a gene it did not label is ``metadata.corefinder`` (``scope``, ``sequences[]``, ``status``). ``final_output`` imports this module; nothing here writes a file.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .results_layout import ResultsLayout
from .consolidation.models import COREFINDER_WINDOW_SCOPE
from .weak_gene_model import (
    WEAK_GENE_MODEL_COUNT_COLUMN,
    WEAK_GENE_MODEL_FLAG,
    flagged_gene_tags,
)
from .step_reports import GENE_PREDICTION_REPORT

#: The gene label CoreFinder recorded (``etl.apply_corefinder_labels``).
COREFINDER_LABEL_KEY = "corefinder_function"
#: The GenBank qualifier and GFF3 attribute of the label, beside the ``fs_*`` values of BGC Annotate (``GENE_ANNOTATION_EXPORT_FIELDS``).
COREFINDER_QUALIFIER = "fs_corefinder_label"
#: ``corefinder_scope`` of the label of a gene is the scope the report records for CoreFinder's run (``metadata.corefinder.scope``), printed as written: ``sequence`` (the whole Gene Prediction
#: sequence, T614); a run that records none is the per-BGC run (a genome input, or a report written before T614): ``bgc``. A gene a window of a longer sequence labelled
#: (T637: ``annotations.corefinder_window``, the window's index) is ``window`` (``COREFINDER_WINDOW_SCOPE``), whatever the run's scope.
SCOPE_BGC = "bgc"
STATUS_LABELLED = "labelled"


def _why_not_labelled(corefinder: dict[str, Any], sequence: dict[str, Any] | None, step0: bool) -> str:
    """``<state>: <reason>`` for a gene CoreFinder gave no label, from what the report records (never a guess). A genome input whose report records no CoreFinder run says nothing (CoreFinder is
    opt-in there); a Gene Prediction input always runs it, so the same absence is ``not_run``."""
    if not corefinder:
        return "not_run: the report records no CoreFinder run" if step0 else ""
    if corefinder.get("status") == "failed":
        return f"failed: {corefinder.get('error') or 'the record gives no reason'}"
    if sequence and sequence.get("status") == "skipped":
        return f"skipped: {sequence.get('reason') or 'the record gives no reason'}"
    if corefinder.get("status") == "skipped":
        return f"skipped: {corefinder.get('reason') or 'the record gives no reason'}"
    return "not_labelled: CoreFinder named no label for the gene"


def corefinder_facts(data: dict[str, Any]) -> dict[str, dict[str, str]]:
    """CoreFinder's facts by locus tag for every gene of the report (the genes of the BGCs and ``genes_outside_bgcs``): ``label`` (empty when none), ``status`` (``labelled`` or
    ``<state>: <reason>``) and ``scope`` (empty when the gene has no label)."""
    corefinder = (data.get("metadata") or {}).get("corefinder") or {}
    step0 = (data.get("metadata") or {}).get("input_from_step") == "gene_prediction"
    run_scope = corefinder.get("scope") or SCOPE_BGC
    sequences = {run.get("sequence_id"): run for run in corefinder.get("sequences") or [] if isinstance(run, dict)}
    facts: dict[str, dict[str, str]] = {}

    def add(gene: dict[str, Any], scaffold: str | None) -> None:
        tag = gene.get("locus_tag")
        label = (gene.get("annotations") or {}).get(COREFINDER_LABEL_KEY)
        if label:
            window = (gene.get("annotations") or {}).get("corefinder_window")
            facts[tag] = {"label": str(label), "status": STATUS_LABELLED, "scope": COREFINDER_WINDOW_SCOPE if window else run_scope}
        elif tag not in facts:
            facts[tag] = {"label": "", "status": _why_not_labelled(corefinder, sequences.get(scaffold), step0), "scope": ""}

    for bgc in data.get("bgcs") or []:
        for gene in bgc.get("genes") or []:
            add(gene, bgc.get("scaffold"))
    for gene in data.get("genes_outside_bgcs") or []:
        add(gene, gene.get("scaffold"))
    return facts


def weak_gene_model_cell(gene: dict[str, Any]) -> str:
    """The ``weak_gene_model`` cell of ``genes.tsv`` for a gene record of the merged report (T783): ``yes`` when Gene Prediction flagged the gene (one predictor proposed its model and neither an intact
    protein alignment nor a host-genome model supports it), ``no`` when the report records the gene's Gene Prediction flags and it is not among them, empty when it records none (a genome input, or a report written before
    the flags: not recorded, never ``no``)."""
    flags = gene.get("gene_prediction_flags")
    if not isinstance(flags, list):
        return ""
    return "yes" if WEAK_GENE_MODEL_FLAG in flags else "no"


def weak_gene_model_cells(data: dict[str, Any]) -> dict[str, Any]:
    """The ``genes_weak_gene_model`` cell of the two summaries (T783): how many distinct genes of the report (the genes of the BGCs and ``genes_outside_bgcs``) Gene Prediction flagged
    ``weak_gene_model``; empty when no gene records its Gene Prediction flags."""
    genes = [*(g for bgc in data.get("bgcs") or [] for g in bgc.get("genes") or []), *(data.get("genes_outside_bgcs") or [])]
    recorded, flagged = flagged_gene_tags(genes)
    return {WEAK_GENE_MODEL_COUNT_COLUMN: len(flagged) if recorded else None}


def readme_lines(data: dict[str, Any]) -> list[str]:
    """The lines of ``README.txt`` about the genes: which genes the final output lists, what the CoreFinder columns and the ``fs_corefinder_label`` qualifier are, and, for a report that
    records no genes outside the BGCs, that it exports the genes of the BGCs alone (T636)."""
    lines = [
        "genes: one row per gene of a BGC (a gene two BGCs list has a row in each) and, for a Gene Prediction sequence, one row per gene no BGC lists (bgc_id empty, in_bgc no). "
        "corefinder_label is BGC-Finder's label of the gene (biosynthetic, biosynthetic-additional, other, regulatory or transport), empty when CoreFinder gave the gene none; "
        "corefinder_status is 'labelled' or '<state>: <reason>' (not_run, failed, skipped, not_labelled); corefinder_scope is what CoreFinder's input was: 'sequence' (the whole Gene Prediction sequence), "
        "'window' (one of the non-overlapping windows of a Gene Prediction sequence of more than 127 CDS) or 'bgc' (one input per BGC), empty without a label.",
        "weak_gene_model (genes.tsv; genes_weak_gene_model in genome_summary and starship_summary): 'yes' for a gene Gene Prediction flagged weak_gene_model, a weak gene model: one predictor proposed it "
        "and neither an intact protein alignment nor a host-genome model supports it; 'no' for a gene it recorded without the flag; empty when the report records no Gene Prediction flags for the gene. The flag removes no gene and changes no role, level, class or name.",
        "cazy_families (genes.tsv; fs_cazy_families in the GenBank and the GFF3): every CAZy family BGC Annotate recorded for the gene, comma separated in the recorded order, the catalytic families "
        "(GH, CE, PL, AA, GT) first and the carbohydrate-binding modules (CBM) after them (GH55,CBM50); empty when the gene carries no CAZy family or none was assessed. fs_subclass is the catalytic family alone.",
        f"GenBank and GFF3: every annotated gene, in a BGC or not, carries BGC Annotate's fs_* qualifiers and attributes (fs_role, fs_class, fs_level, fs_integrity, fs_method ...), its product and, "
        f"when CoreFinder labelled it, {COREFINDER_QUALIFIER}; bgc=<ids> only on a gene of a BGC.",
    ]
    if data.get("genes_outside_bgcs") is None:
        from_step0 = (data.get("metadata") or {}).get("input_from_step") == "gene_prediction"
        lines.append(
            "This report records no genes outside the BGCs"
            + (" (a Gene Prediction report written before T614)" if from_step0 else " (the input is a genome: BGC Annotate annotates the genes of the BGCs)")
            + ": genes.tsv, the GenBank and the GFF3 carry the annotation of the genes of the BGCs only."
        )
    return lines


# ---------------------------------------------------------------------------
# T638: every gene Gene Prediction kept is annotated (BGC Annotate and CoreFinder) and exported
# ---------------------------------------------------------------------------

GENE_COVERAGE_METHOD = "funsuite-heuristic:gene-coverage"
GENE_COVERAGE_RULE_VERSION = "1"
#: The level of a final output whose coverage is short (``final_report.gene_coverage.status``): ``degraded``, the user's decision of 2026-11-01 (T638 item 3; the user first answered ``failed``, then said
#: the question was misread, and the recommended ``degraded`` applies): every other result of the run is valid, every file is written, and ``funsuite export`` exits 0 after printing the ``⚠`` line.
#: The one word to change if the decision changes. ``failed`` already makes ``funsuite export`` exit 1 (after writing every file); Snakemake's ``final_output`` rule would then also have to keep the
#: files, because Snakemake removes the declared output of a job that fails: that is not built.
GENE_COVERAGE_SHORTFALL_LEVEL = "degraded"
#: The coverage columns of ``genome_summary.tsv`` and ``starship_summary.tsv`` (the latter already has ``genes_kept``, Gene Prediction's count): empty for an input that did not come from Gene Prediction.
GENE_COVERAGE_COLUMNS = ("genes_kept", "genes_annotated", "genes_corefinder_labelled", "gene_coverage_complete")
#: How many locus tags of a count's shortfall the one-sentence summary names; the whole list is ``missing`` of the record.
SUMMARY_NAMED_TAGS = 8
#: ``missing`` keys, in the order of the record's counts.
COUNTS = ("step2_annotated", "corefinder_labelled", "genes_tsv", "gbk_annotated", "gff3_annotated")


def is_step0_input(data: dict[str, Any]) -> bool:
    return (data.get("metadata") or {}).get("input_from_step") == "gene_prediction"


def step0_kept_genes(sample_dir: Path) -> list[str] | None:
    """The locus tags Gene Prediction kept, from its own report (``gene_prediction.json`` ``genes``); ``None`` when the report is not in the tree or cannot be read."""
    path = ResultsLayout(sample_dir).locate(GENE_PREDICTION_REPORT)
    if not path.is_file():
        return None
    try:
        genes = json.loads(path.read_text(encoding="utf-8")).get("genes")
    except (OSError, ValueError):
        return None
    return [g["locus_tag"] for g in genes if isinstance(g, dict) and g.get("locus_tag")] if isinstance(genes, list) else None


def _keys_in_genbank(path: Path | None) -> dict[str, set[str]]:
    """The qualifier names of each CDS of the written GenBank, by locus tag (empty for a file that was not written)."""
    if path is None or not path.is_file():
        return {}
    from Bio import SeqIO

    found: dict[str, set[str]] = {}
    for record in SeqIO.parse(str(path), "genbank"):
        for feature in record.features:
            if feature.type == "CDS" and feature.qualifiers.get("locus_tag"):
                found.setdefault(feature.qualifiers["locus_tag"][0], set()).update(feature.qualifiers)
    return found


def _keys_in_gff3(path: Path | None) -> dict[str, set[str]]:
    """The attribute names of each gene's ``CDS`` lines of the written GFF3, by locus tag (the ``ID`` is ``<locus tag>.cds``)."""
    if path is None or not path.is_file():
        return {}
    found: dict[str, set[str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if line.startswith("#") or len(fields) != 9 or fields[2] != "CDS":
            continue
        attributes = dict(a.split("=", 1) for a in fields[8].split(";") if "=" in a)
        found.setdefault(attributes.get("ID", "").removesuffix(".cds"), set()).update(attributes)
    return found


def _named(tags: list[str]) -> str:
    shown = ", ".join(tags[:SUMMARY_NAMED_TAGS])
    return shown + (f" and {len(tags) - SUMMARY_NAMED_TAGS} more" if len(tags) > SUMMARY_NAMED_TAGS else "")


def gene_coverage(
    data: dict[str, Any], kept: list[str] | None, rows: list[dict[str, Any]], gbk: Path | None, gff3: Path | None
) -> dict[str, Any] | None:
    """The record of ``final_report.gene_coverage`` (T638): how many of Gene Prediction's kept genes (``kept``, from :func:`step0_kept_genes`) BGC Annotate annotated, CoreFinder labelled, ``genes.tsv``
    lists (``rows``) and the written GenBank and GFF3 carry annotated, each with the locus tags that lack it. ``None`` for an input that did not come from Gene Prediction (not applicable).

    Nothing is inferred: the annotation is the report's ``GeneAnnotation`` with a role, the label is :func:`corefinder_facts`', and the two files are read back (a CDS counts as
    annotated when it carries ``fs_role`` and, for a gene CoreFinder labelled, ``fs_corefinder_label``). ``kept`` ``None`` (Gene Prediction's report is not in the tree) is not complete.
    """
    if not is_step0_input(data):
        return None
    genes = [*(g for bgc in data.get("bgcs") or [] for g in bgc.get("genes") or []), *(data.get("genes_outside_bgcs") or [])]
    facts = corefinder_facts(data)
    labelled = {tag for tag, fact in facts.items() if fact["label"]}
    sets = {
        "step2_annotated": {g.get("locus_tag") for g in genes if (g.get("annotation") or {}).get("role")},
        "corefinder_labelled": labelled,
        "genes_tsv": {row.get("locus_tag") for row in rows},
    }
    for name, keys in (("gbk_annotated", _keys_in_genbank(gbk)), ("gff3_annotated", _keys_in_gff3(gff3))):
        sets[name] = {tag for tag, found in keys.items() if "fs_role" in found and (tag not in labelled or COREFINDER_QUALIFIER in found)}
    expected = set(kept or [])
    record: dict[str, Any] = {"method": GENE_COVERAGE_METHOD, "rule_version": GENE_COVERAGE_RULE_VERSION, "step0_kept": len(expected) if kept is not None else None}
    missing: dict[str, list[str]] = {}
    for name in COUNTS:
        record[name] = len(sets[name] & expected) if kept is not None else len(sets[name])
        missing[name] = sorted(expected - sets[name])
    record["missing"] = missing
    reasons: dict[str, int] = {}
    for tag in missing["corefinder_labelled"]:
        reason = facts.get(tag, {}).get("status") or "not_recorded: the report holds no record of the gene"
        reasons[reason] = reasons.get(reason, 0) + 1
    record["corefinder_reasons"] = [{"reason": reason, "genes": count} for reason, count in sorted(reasons.items(), key=lambda item: (-item[1], item[0]))]
    complete = kept is not None and all(record[name] == len(expected) for name in COUNTS)
    record["complete"] = complete
    record["status"] = "complete" if complete else GENE_COVERAGE_SHORTFALL_LEVEL
    if kept is None:
        record["summary"] = "Gene coverage cannot be checked: Gene Prediction's report (gene_prediction.json) is not in the tree, so the genes cannot be counted against the genes Gene Prediction kept."
    elif complete:
        record["summary"] = f"Gene coverage complete: all {len(expected)} gene(s) Gene Prediction kept have a BGC Annotate summary and a CoreFinder label and are in genes.tsv, the GenBank and the GFF3."
    else:
        parts = [f"{record[name]} {words}" for name, words in (
            ("step2_annotated", "annotated by BGC Annotate"), ("corefinder_labelled", "labelled by CoreFinder"), ("genes_tsv", "in genes.tsv"), ("gbk_annotated", "annotated in the GenBank"),
            ("gff3_annotated", "annotated in the GFF3"))]
        grouped: dict[tuple[str, ...], list[str]] = {}  # counts that lack the same genes are named once
        for name, tags in missing.items():
            if tags:
                grouped.setdefault(tuple(tags), []).append(name)
        lacking = "; ".join(f"{', '.join(names)}: {_named(list(tags))}" for tags, names in grouped.items())
        why = " CoreFinder: " + "; ".join(f"{r['reason']} ({r['genes']} gene(s))" for r in record["corefinder_reasons"]) + "." if record["corefinder_reasons"] else ""
        record["summary"] = f"Gene coverage incomplete: of the {len(expected)} gene(s) Gene Prediction kept, {', '.join(parts)}. Missing: {lacking}.{why}"
    return record


def coverage_cells(coverage: dict[str, Any] | None) -> dict[str, Any]:
    """The cells of :data:`GENE_COVERAGE_COLUMNS` for a summary row (empty for an input that did not come from Gene Prediction)."""
    if coverage is None:
        return {}
    return {
        "genes_kept": coverage["step0_kept"], "genes_annotated": coverage["step2_annotated"], "genes_corefinder_labelled": coverage["corefinder_labelled"],
        "gene_coverage_complete": coverage["complete"],
    }


def coverage_readme_lines(coverage: dict[str, Any] | None) -> list[str]:
    if coverage is None:
        return ["gene_coverage: not applicable (the input did not come from Gene Prediction); genome_summary and starship_summary leave genes_annotated, genes_corefinder_labelled and gene_coverage_complete empty."]
    return [
        "gene_coverage (final_report.gene_coverage of the .json; genes_kept, genes_annotated, genes_corefinder_labelled and gene_coverage_complete in genome_summary and starship_summary): the genes Gene Prediction kept, "
        "and how many of them BGC Annotate annotated, CoreFinder labelled, genes.tsv lists and the GenBank and the GFF3 carry annotated (fs_role, and fs_corefinder_label for a labelled gene), "
        "with the locus tags that lack each; complete when every count equals the genes kept, else the final output is " + GENE_COVERAGE_SHORTFALL_LEVEL + ".",
        "This run: " + coverage["summary"],
    ]


def coverage_line(coverage: dict[str, Any]) -> str:
    """The one line the terminal, the run log and the web job's log print for a final output whose coverage is short: ``✗ Final output failed — gene coverage: <summary>`` (the icon of
    :data:`~funsuite_bgc_np.step_status.STEP_STATUS_ICONS`, the shape of the end-of-step lines)."""
    from .step_status import STEP_STATUS_ICONS

    return f"{STEP_STATUS_ICONS[coverage['status']]} Final output {coverage['status']} — {coverage['summary']}"
