"""What the final output says about each gene beyond BGC Annotate's summary: CoreFinder's label, its status and scope (T636), and the gene coverage check of a Step 0 run (T638).

Read from the merged report and never inferred: CoreFinder's per-gene label is ``GeneFeature.annotations["corefinder_function"]`` (``biosynthetic``, ``biosynthetic-additional``,
``other``, ``regulatory``, ``transport``: BGC-Finder's own words, written by ``etl.apply_corefinder_labels`` on the genes of the BGCs and, with Step 0, on the genes no BGC lists), and
what became of a gene it did not label is ``metadata.corefinder`` (``scope``, ``sequences[]``, ``status``). ``final_output`` imports this module; nothing here writes a file.
"""

from __future__ import annotations

from typing import Any

#: The gene label CoreFinder recorded (``etl.apply_corefinder_labels``).
COREFINDER_LABEL_KEY = "corefinder_function"
#: The GenBank qualifier and GFF3 attribute of the label, beside the ``fs_*`` values of BGC Annotate (``GENE_ANNOTATION_EXPORT_FIELDS``).
COREFINDER_QUALIFIER = "fs_corefinder_label"
#: ``corefinder_scope`` of the label of a gene: what CoreFinder's input was. ``sequence``: the whole Gene Prediction (Step 0) sequence (T614); ``bgc``: one input per consolidated BGC
#: (a genome input, or a report written before T614). T637 will add ``window`` for a sequence labelled in overlapping windows.
SCOPE_SEQUENCE = "sequence"
SCOPE_BGC = "bgc"
STATUS_LABELLED = "labelled"


def _why_not_labelled(corefinder: dict[str, Any], sequence: dict[str, Any] | None, step0: bool) -> str:
    """``<state>: <reason>`` for a gene CoreFinder gave no label, from what the report records (never a guess). A genome input whose report records no CoreFinder run says nothing (CoreFinder is
    opt-in there); a Step 0 input always runs it, so the same absence is ``not_run``."""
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
    run_scope = SCOPE_SEQUENCE if corefinder.get("scope") == SCOPE_SEQUENCE else SCOPE_BGC
    sequences = {run.get("sequence_id"): run for run in corefinder.get("sequences") or [] if isinstance(run, dict)}
    facts: dict[str, dict[str, str]] = {}

    def add(gene: dict[str, Any], scaffold: str | None) -> None:
        tag = gene.get("locus_tag")
        label = (gene.get("annotations") or {}).get(COREFINDER_LABEL_KEY)
        if label:
            facts[tag] = {"label": str(label), "status": STATUS_LABELLED, "scope": run_scope}
        elif tag not in facts:
            facts[tag] = {"label": "", "status": _why_not_labelled(corefinder, sequences.get(scaffold), step0), "scope": ""}

    for bgc in data.get("bgcs") or []:
        for gene in bgc.get("genes") or []:
            add(gene, bgc.get("scaffold"))
    for gene in data.get("genes_outside_bgcs") or []:
        add(gene, gene.get("scaffold"))
    return facts


def readme_lines(data: dict[str, Any]) -> list[str]:
    """The lines of ``README.txt`` about the genes: which genes the final output lists, what the CoreFinder columns and the ``fs_corefinder_label`` qualifier are, and, for a report that
    records no genes outside the BGCs, that it exports the genes of the BGCs alone (T636)."""
    lines = [
        "genes: one row per gene of a BGC (a gene two BGCs list has a row in each) and, for a Step 0 sequence, one row per gene no BGC lists (bgc_id empty, in_bgc no). "
        "corefinder_label is BGC-Finder's label of the gene (biosynthetic, biosynthetic-additional, other, regulatory or transport), empty when CoreFinder gave the gene none; "
        "corefinder_status is 'labelled' or '<state>: <reason>' (not_run, failed, skipped, not_labelled); corefinder_scope is what CoreFinder's input was: 'sequence' (the whole Step 0 sequence) or "
        "'bgc' (one input per BGC), empty without a label.",
        f"GenBank and GFF3: every annotated gene, in a BGC or not, carries BGC Annotate's fs_* qualifiers and attributes (fs_role, fs_class, fs_level, fs_integrity, fs_method ...), its product and, "
        f"when CoreFinder labelled it, {COREFINDER_QUALIFIER}; bgc=<ids> only on a gene of a BGC.",
    ]
    if data.get("genes_outside_bgcs") is None:
        from_step0 = (data.get("metadata") or {}).get("input_from_step") == "gene_prediction"
        lines.append(
            "This report records no genes outside the BGCs"
            + (" (a Step 0 report written before T614)" if from_step0 else " (the input is a genome: BGC Annotate annotates the genes of the BGCs)")
            + ": genes.tsv, the GenBank and the GFF3 carry the annotation of the genes of the BGCs only."
        )
    return lines
