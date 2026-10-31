"""The consolidation's own GFF3 is valid GFF3 (T627): a phased ``CDS`` line per exon segment, no attribute without a value.

``gt gff3validator`` refused the file written until T620: a gene's whole span was one ``CDS`` line with no phase, and the BGC line held an empty ``tools=``.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from funsuite_bgc_np.consolidation.etl import write_consolidated_gff3
from funsuite_bgc_np.consolidation.genome_io import GeneModel, cds_phases, gene_models_from_records
from funsuite_bgc_np.consolidation.models import ConsolidatedBGC, ConsolidatedSampleReport, GeneFeature, MobilomeContext


def _report(genes: list[GeneFeature]) -> ConsolidatedSampleReport:
    bgc = ConsolidatedBGC(
        consolidated_id="BGC_001", scaffold="s", consensus_class="Other", consensus_tier="Low", max_start=1, max_end=400, genes=genes, mobilome=MobilomeContext()
    )
    return ConsolidatedSampleReport(
        sample_id="S", assembly_id="s", created_at="2026-10-31T00:00:00Z", tools_detected=[], total_consolidated_bgcs=1, bgcs=[bgc],
        tier_summary={"Low": 1}, class_summary={"Other": 1},
    )


def _gene(tag: str, start: int, end: int, strand: int) -> GeneFeature:
    return GeneFeature(locus_tag=tag, start=start, end=end, strand=strand)


def _rows(path: Path) -> list[list[str]]:
    return [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")]


MODELS = {
    "plus": GeneModel(cds=((10, 40), (60, 90)), exons=((10, 40), (60, 90)), strand=1, codon_start=1),  # 31 bases in the first exon: phase 2 in the second
    "minus": GeneModel(cds=((300, 330), (200, 220)), exons=((300, 330), (200, 220)), strand=-1, codon_start=1),
}


def test_a_cds_line_per_exon_with_its_phase_and_the_attributes_once(tmp_path: Path) -> None:
    out = tmp_path / "x.gff3"
    write_consolidated_gff3(_report([_gene("plus", 10, 90, 1), _gene("minus", 200, 330, -1)]), out, gene_models=MODELS)
    rows = _rows(out)
    assert [r[2] for r in rows] == ["biosynthetic_gene_cluster", "gene", "mRNA", "exon", "exon", "CDS", "CDS", "gene", "mRNA", "exon", "exon", "CDS", "CDS"]
    assert [(r[3], r[4], r[6], r[7]) for r in rows if r[2] == "CDS"] == [("10", "40", "+", "0"), ("60", "90", "+", "2"), ("300", "330", "-", "0"), ("200", "220", "-", "2")]
    assert cds_phases(MODELS["plus"].cds) == [0, 2]
    assert not any(attribute.endswith("=") for r in rows for attribute in r[8].split(";")), "no attribute without a value (the BGC has no tool: no tools=)"
    parents = {r[8].split(";")[0].removeprefix("ID="): r[8] for r in rows}
    assert "Parent=BGC_001_plus.mRNA" in parents["BGC_001_plus.cds"] and "Parent=BGC_001;" in parents["BGC_001_plus"]


def test_a_gene_with_no_model_has_no_cds_line_and_a_disagreeing_model_is_not_used(tmp_path: Path) -> None:
    out = tmp_path / "x.gff3"
    # "plus" is listed on the other strand, "minus" with another span: the report's gene and the GenBank's model are not the same gene
    write_consolidated_gff3(_report([_gene("plus", 10, 90, -1), _gene("minus", 200, 331, -1), _gene("none", 100, 150, 0)]), out, gene_models=MODELS)
    rows = _rows(out)
    assert [r[2] for r in rows] == ["biosynthetic_gene_cluster", "gene", "mRNA", "gene", "mRNA", "gene", "mRNA"]
    assert [r[6] for r in rows if r[2] == "gene"] == ["-", "-", "."]  # a strand the report does not record is "." (T176)
    write_consolidated_gff3(_report([_gene("plus", 10, 90, 1)]), out)  # no GenBank was read: the same
    assert [r[2] for r in _rows(out)] == ["biosynthetic_gene_cluster", "gene", "mRNA"]


def test_the_models_come_from_the_records_genbank_exons_and_codon_start() -> None:
    from Bio.Seq import Seq
    from Bio.SeqFeature import CompoundLocation, FeatureLocation, SeqFeature
    from Bio.SeqRecord import SeqRecord

    cds = SeqFeature(
        CompoundLocation([FeatureLocation(9, 40, strand=1), FeatureLocation(59, 90, strand=1)]), type="CDS", qualifiers={"locus_tag": ["a"], "codon_start": ["2"]}
    )
    mixed = SeqFeature(CompoundLocation([FeatureLocation(0, 9, strand=1), FeatureLocation(20, 29, strand=-1)]), type="CDS", qualifiers={"locus_tag": ["b"]})
    record = SeqRecord(Seq("A" * 100), id="s", features=[cds, mixed])
    models = gene_models_from_records([record])
    assert set(models) == {"a"} and models["a"].cds == ((10, 40), (60, 90)) and models["a"].codon_start == 2  # a CDS on both strands has none
    assert cds_phases(models["a"].cds, 2) == [1, 0]  # /codon_start=2 skips one base, then 31 bases end on a codon


@pytest.mark.integration
def test_gt_gff3validator_accepts_the_file(tmp_path: Path) -> None:
    env = os.environ.get("FUNSUITE_MINIMAP2_ENV")
    gt = shutil.which("gt", path=str(Path(env) / "bin")) if env else None
    if gt is None:
        pytest.skip("GenomeTools' gt (the funsuite-minimap2 environment, FUNSUITE_MINIMAP2_ENV) is not installed")
    out = tmp_path / "x.gff3"
    write_consolidated_gff3(_report([_gene("plus", 10, 90, 1), _gene("minus", 200, 330, -1), _gene("none", 100, 150, 0)]), out, gene_models=MODELS)
    result = subprocess.run([gt, "gff3validator", str(out)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
