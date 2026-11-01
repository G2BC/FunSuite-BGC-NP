"""A tiny Step 0 sample tree for the final output's gene tests (T636, T638): one 150 bp sequence, three genes (``S_g1`` in the BGC, ``S_g2`` and ``S_g3`` outside), the merged
report the model classes write, BGC Mining's GenBank and Step 0's report. No tool runs; every value is made by the code under test or typed here."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.consolidation.models import (
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    GeneAnnotation,
    GeneFeature,
    MobilomeContext,
    OutsideBgcGene,
)

TAGS = ("S_g1", "S_g2", "S_g3")
SPANS = {"S_g1": (1, 30), "S_g2": (41, 70), "S_g3": (81, 110)}
LABELS = {"S_g1": "biosynthetic", "S_g2": "other", "S_g3": "transport"}


def annotation(tag: str, bgc_ids: list[str]) -> GeneAnnotation:
    return GeneAnnotation(
        locus_tag=tag, bgc_ids=bgc_ids, role="unknown", level="E5", integrity="not_applicable", summary=f"BGC Annotate: {tag}.", method="funsuite-heuristic:annotation-reconcile",
        product="hypothetical protein", product_source="none", tools_run=["catalytic_integrity"],
    )


def report(*, outside: bool = True, drop_annotation: str | None = None, drop_label: str | None = None, corefinder: dict[str, Any] | None = None, step0: bool = True) -> dict[str, Any]:
    """The merged report (as a dict) of the tiny sample: ``S_g1`` in ``BGC_001``, the others in ``genes_outside_bgcs``; ``drop_*`` leave one gene's summary or CoreFinder label out."""

    def labels(tag: str) -> dict[str, Any]:
        return {} if tag == drop_label else {"corefinder_function": LABELS[tag]}

    def feature(tag: str) -> dict[str, Any]:
        start, end = SPANS[tag]
        return {"locus_tag": tag, "start": start, "end": end, "strand": 1, "annotations": labels(tag), "annotation": None if tag == drop_annotation else annotation(tag, [] if tag != "S_g1" else ["BGC_001"])}

    bgc = ConsolidatedBGC(
        consolidated_id="BGC_001", scaffold="S", consensus_class="Terpene", consensus_tier="Low", max_start=1, max_end=30, mobilome=MobilomeContext(),
        genes=[GeneFeature.model_validate(feature("S_g1"))],
    )
    model = ConsolidatedSampleReport(
        sample_id="S", created_at="2026-11-01T00:00:00Z", bgcs=[bgc],
        genes_outside_bgcs=[OutsideBgcGene.model_validate({**feature(tag), "scaffold": "S"}) for tag in TAGS[1:]] if outside else None,
    )
    data = model.model_dump(mode="json")
    sequence_run = {"sequence_id": "S", "cds_count": 3, "cap": 127, "status": "ran", "raw_class": "Terpene", "mapped_class": "Terpene", "genes_labelled": 3}
    data["metadata"] = {
        "input_from_step": "gene_prediction" if step0 else None,
        "step_status": {"bgc_mining": {"level": "complete", "method": "funsuite-heuristic:step-status", "unit": "tool_run", "summary": "s", "tools": []}},
    }
    if corefinder != {}:  # {} is a report that records no CoreFinder run (the key is absent)
        data["metadata"]["corefinder"] = {"status": "completed", "scope": "sequence", "sequences": [sequence_run]} if corefinder is None else corefinder
    return data


def tree(tmp_path: Path, data: dict[str, Any] | None = None, *, step0_genes: tuple[str, ...] | None = TAGS) -> Path:
    """A layout-1 sample tree: the merged report, BGC Mining's GenBank (every gene, no annotation) and, with ``step0_genes``, Step 0's report listing those kept genes."""
    root = tmp_path / "S"
    (root / "merged").mkdir(parents=True)
    (root / "merged" / "fungi_bgc_merged.json").write_text(json.dumps(data if data is not None else report()), encoding="utf-8")
    (root / "consolidated").mkdir()
    record = SeqRecord(Seq("ATG" + "GCT" * 8 + "TAA" + "A" * 10 + (("ATG" + "GCT" * 8 + "TAA") + "A" * 10) * 2 + "A" * 40), id="S", name="S", description="tiny Step 0 sequence")
    record.annotations["molecule_type"] = "DNA"
    for tag in TAGS:
        start, end = SPANS[tag]
        location = FeatureLocation(start - 1, end, strand=1)
        record.features.append(SeqFeature(location, type="gene", qualifiers={"locus_tag": [tag]}))
        record.features.append(SeqFeature(location, type="CDS", qualifiers={"locus_tag": [tag], "codon_start": ["1"], "transl_table": ["1"], "translation": [str(record.seq[start - 1 : end].translate())]}))
    SeqIO.write([record], str(root / "consolidated" / "fungi_bgc_consolidated.gbk"), "genbank")
    if step0_genes is not None:
        (root / "gene_prediction").mkdir()
        step0 = {"sample_id": "S", "input": {"record_id": "S", "length_bp": len(record.seq)}, "genes": [{"locus_tag": tag} for tag in step0_genes], "rejected": [], "unsupported_candidates": []}
        (root / "gene_prediction" / "gene_prediction.json").write_text(json.dumps(step0), encoding="utf-8")
    return root
