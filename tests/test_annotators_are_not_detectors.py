"""T447 (audit C10): CoreFinder, BiG-SCAPE and the MIBiG search annotate a BGC; they never count as tools that detected it.

A BGC that antiSMASH and f-BGM predicted and that CoreFinder annotated afterwards (its evidence is appended to
``tool_predictions``) has ``tool_count`` 2 and tier Medium in the JSON, the TSV, the GFF3 and the GenBank region, with
CoreFinder named apart as an annotator. Before the fix the exports counted the evidence entries: 3, on the real Af293
run 53 of 53 TSV rows were the JSON's count plus one.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.consolidation.etl import write_consolidated_gff3, write_consolidated_tsv
from funsuite_bgc_np.consolidation.genome_io import export_consolidated_genbank
from funsuite_bgc_np.consolidation.merger import ConsensusMerger
from funsuite_bgc_np.consolidation.models import (
    ConsolidatedSampleReport,
    ToolEvidence,
    annotator_tool_names,
    detector_tool_names,
    is_annotator_tool,
)
from funsuite_bgc_np.consolidation.parsers.base import RawBGC


def _raw(tool: str, start: int = 100, end: int = 1000) -> RawBGC:
    return RawBGC(tool_name=tool, original_id=f"{tool}_1", scaffold="scaf1", start=start, end=end, raw_class="PKS")


def _report(*raw: RawBGC) -> ConsolidatedSampleReport:
    bgcs = ConsensusMerger().merge(list(raw))
    assert len(bgcs) == 1
    # what ConsolidationEngine.integrate_corefinder_results appends after the merge
    bgcs[0].tool_predictions.append(
        ToolEvidence(tool_name="CoreFinder", original_id=bgcs[0].consolidated_id, start=100, end=1000, raw_class="PKS")
    )
    return ConsolidatedSampleReport(sample_id="s", created_at="2026-10-23", bgcs=bgcs)


def test_the_annotator_set_is_named_once():
    for name in ("CoreFinder", "BiG-SCAPE", "bigscape", "MIBiG", "mibig_blast"):
        assert is_annotator_tool(name)
    for name in ("antiSMASH_8", "f-BGM", "FunBGCeX", "CASSIS", "SMIPS", "icsbgc", "starfish"):
        assert not is_annotator_tool(name)
    assert detector_tool_names(["f-BGM", "CoreFinder", "antiSMASH_8", "f-BGM"]) == ["antiSMASH_8", "f-BGM"]
    assert annotator_tool_names(["f-BGM", "CoreFinder", "BiG-SCAPE"]) == ["BiG-SCAPE", "CoreFinder"]


def test_every_export_counts_the_two_detectors_and_not_corefinder(tmp_path: Path):
    report = _report(_raw("antiSMASH_8"), _raw("f-BGM", 120, 980))
    bgc = report.bgcs[0]
    assert [e.tool_name for e in bgc.tool_predictions].count("CoreFinder") == 1  # the annotation stays in the JSON

    # JSON: the merge's own record
    assert bgc.metadata["tool_count"] == 2
    assert bgc.metadata["tools"] == ["antiSMASH_8", "f-BGM"]
    assert bgc.consensus_tier == "multi_evidence"  # antiSMASH rule_hmm and f-BGM learned: two types

    # TSV
    tsv = tmp_path / "c.tsv"
    write_consolidated_tsv(report, tsv)
    with open(tsv, newline="", encoding="utf-8") as fh:
        row = next(csv.DictReader(fh, delimiter="\t"))
    assert row["tool_count"] == "2"
    assert row["tools"] == "antiSMASH_8,f-BGM"
    assert row["consensus_tier"] == "multi_evidence"
    assert (row["tier_types"], row["tier_rule_version"]) == ("rule_hmm,learned", "1:m2:aanchor+promoter")

    # GFF3: tools without CoreFinder, CoreFinder in its own attribute
    gff3 = tmp_path / "c.gff3"
    write_consolidated_gff3(report, gff3)
    cluster_line = next(ln for ln in gff3.read_text().splitlines() if "\tbiosynthetic_gene_cluster\t" in ln)
    attrs = dict(a.split("=", 1) for a in cluster_line.split("\t")[8].split(";"))
    assert attrs["tools"] == "antiSMASH_8,f-BGM"
    assert attrs["annotators"] == "CoreFinder"

    # GenBank region qualifiers
    record = SeqRecord(Seq("A" * 3000), id="scaf1", name="scaf1", description="d", annotations={"molecule_type": "DNA"})
    gbk = tmp_path / "c.gbk"
    export_consolidated_genbank({"scaf1": record}, report, gbk)
    region = next(f for r in SeqIO.parse(gbk, "genbank") for f in r.features if f.type == "region")
    assert region.qualifiers["tool_count"] == ["2"]
    assert region.qualifiers["tools"] == ["antiSMASH_8, f-BGM"]
    assert region.qualifiers["annotators"] == ["CoreFinder"]
    assert "supported by 2 tool(s): antiSMASH_8, f-BGM" in region.qualifiers["note"][0]


@pytest.mark.parametrize("annotator", ["CoreFinder", "BiG-SCAPE", "MIBiG"])
def test_an_annotator_with_a_span_adds_no_tool_and_no_tier(annotator: str):
    one = ConsensusMerger().merge([_raw("antiSMASH_8"), _raw(annotator)])[0]
    assert one.metadata["tool_count"] == 1
    assert one.metadata["tools"] == ["antiSMASH_8"]
    assert one.consensus_tier == "single_evidence"
    two = ConsensusMerger().merge([_raw("antiSMASH_8"), _raw("f-BGM"), _raw(annotator)])[0]
    assert two.metadata["tool_count"] == 2
    assert two.consensus_tier == "multi_evidence"
