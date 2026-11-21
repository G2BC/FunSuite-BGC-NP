"""A tiny Gene Prediction sample tree for the final output's gene tests (T636, T638): one 150 bp sequence, three genes (``S_g1`` in the BGC, ``S_g2`` and ``S_g3`` outside; CoreFinder reads the
BGC's cluster GenBank only, T823, so only ``S_g1`` carries its label unless ``labelled_outside``), the merged
report the model classes write, BGC Mining's GenBank and Gene Prediction's report. No tool runs; every value is made by the code under test or typed here."""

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
    ToolEvidence,
)

TAGS = ("S_g1", "S_g2", "S_g3")
SPANS = {"S_g1": (1, 30), "S_g2": (41, 70), "S_g3": (81, 110)}
LABELS = {"S_g1": "biosynthetic", "S_g2": "other", "S_g3": "transport"}


def annotation(tag: str, bgc_ids: list[str]) -> GeneAnnotation:
    return GeneAnnotation(
        locus_tag=tag, bgc_ids=bgc_ids, role="unknown", level="E5", integrity="not_applicable", summary=f"BGC Annotate: {tag}.", method="funsuite-heuristic:annotation-reconcile",
        product="hypothetical protein", product_source="none", tools_run=["catalytic_integrity"],
    )


def report(
    *, outside: bool = True, drop_annotation: str | None = None, drop_label: str | None = None, corefinder: dict[str, Any] | None = None, step0: bool = True,
    detectors: tuple[str, ...] = (), evidence: tuple[str, ...] = (), gp_flags: dict[str, list[str]] | None = None, labelled_outside: bool = False, with_bgc: bool = True,
) -> dict[str, Any]:
    """The merged report (as a dict) of the tiny sample: ``S_g1`` in ``BGC_001``, the others in ``genes_outside_bgcs``; ``drop_*`` leave one gene's summary or CoreFinder label out;
    ``detectors`` / ``evidence`` name the tools whose prediction ``BGC_001`` carries (T644: a detector, or an annotator such as CoreFinder); ``gp_flags`` are the flags Gene Prediction
    recorded on each gene (T783: ``GeneFeature.gene_prediction_flags``, by locus tag; ``None`` = not recorded). ``with_bgc=False`` is a Starship no detector called: no BGC, every gene outside."""

    def labels(tag: str) -> dict[str, Any]:
        if tag == drop_label or (tag != "S_g1" and not labelled_outside) or (tag == "S_g1" and not with_bgc):
            return {}
        return {"corefinder_function": LABELS[tag]}

    def feature(tag: str) -> dict[str, Any]:
        start, end = SPANS[tag]
        flags = {} if gp_flags is None or tag not in gp_flags else {"gene_prediction_flags": gp_flags[tag]}
        return {"locus_tag": tag, "start": start, "end": end, "strand": 1, "annotations": labels(tag), "annotation": None if tag == drop_annotation else annotation(tag, [] if tag != "S_g1" else ["BGC_001"]), **flags}

    bgc = ConsolidatedBGC(
        consolidated_id="BGC_001", scaffold="S", consensus_class="Terpene", consensus_tier="Low", max_start=1, max_end=30, mobilome=MobilomeContext(),
        genes=[GeneFeature.model_validate(feature("S_g1"))],
        tool_predictions=[ToolEvidence(tool_name=name, original_id=f"{name}_1", raw_class="Terpene", start=1, end=30) for name in (*detectors, *evidence)],
    )
    model = ConsolidatedSampleReport(
        sample_id="S", created_at="2026-11-01T00:00:00Z", bgcs=[bgc] if with_bgc else [],
        genes_outside_bgcs=[OutsideBgcGene.model_validate({**feature(tag), "scaffold": "S"}) for tag in (TAGS[1:] if with_bgc else TAGS)] if outside else None,
    )
    data = {key: value for key, value in model.model_dump(mode="json").items() if key != "step_status"}  # a report with no step status of its own: the key is absent, as the web's merge leaves it
    data["metadata"] = {
        "input_from_step": "gene_prediction" if step0 else None,
        "step_status": {"bgc_mining": {"level": "complete", "method": "funsuite-heuristic:step-status", "unit": "tool_run", "summary": "s", "tools": []}},
    }
    if corefinder != {} and with_bgc:  # {} is a report that records no CoreFinder run (the key is absent), and CoreFinder does not run on a sequence with no BGC (T823)
        data["metadata"]["corefinder"] = {"status": "completed", "reused": False, "bgcs_enriched": 1} if corefinder is None else corefinder
    return data


def tree(tmp_path: Path, data: dict[str, Any] | None = None, *, step0_genes: tuple[str, ...] | None = TAGS, starbase: bool = False) -> Path:
    """A layout-1 sample tree: the merged report, BGC Mining's GenBank (every gene, no annotation; with ``starbase`` carrying a curated ``Starbase-Data`` comment) and, with ``step0_genes``, Gene Prediction's report listing those kept genes."""
    root = tmp_path / "S"
    (root / "merged").mkdir(parents=True)
    (root / "merged" / "fungi_bgc_merged.json").write_text(json.dumps(data if data is not None else report()), encoding="utf-8")
    (root / "consolidated").mkdir()
    record = SeqRecord(Seq("ATG" + "GCT" * 8 + "TAA" + "A" * 10 + (("ATG" + "GCT" * 8 + "TAA") + "A" * 10) * 2 + "A" * 40), id="S", name="S", description="tiny Gene Prediction sequence")
    record.annotations["molecule_type"] = "DNA"
    if starbase:  # the input's curated Starbase record: the sample then has a Starship block and a starship_summary.tsv
        record.annotations["structured_comment"] = {"Starbase-Data": {"Accession": "S", "StarshipID": "S_s1", "Captain-ID": "S_g1"}}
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
