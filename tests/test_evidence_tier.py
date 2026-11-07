"""T443 part (d): the evidence tier of a consensus BGC, read from the detector types of the genes of its core.

The rule (``consolidation/evidence_tier.py``; board decisions 56 and 77) replaces the tool-count tier (``High`` from four tools, which no
consolidation reached on Af293): ``multi_evidence`` (two or more detector types, CASSIS folded into antiSMASH), ``single_evidence`` (one),
``anchor_only`` (every type an anchor or a promoter one) and ``no_detector`` (no type at all: not a tier, never a detection). The cases are
synthetic: twelve genes of 800 bp, 200 bp apart (``g1`` 1000-1799 ... ``g12`` 12000-12799) on a contig of 14,000 bp. The measurement on the real
Af293 run and on the Starbase batch is in ``docs/remediation/tasks/T443-...md``.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord
from pydantic import ValidationError

from funsuite_bgc_np.consolidation.core_extent import apply_core_to_genes, compute_core_extent
from funsuite_bgc_np.consolidation.detector_support import compute_gene_support
from funsuite_bgc_np.consolidation.etl import write_consolidated_tsv
from funsuite_bgc_np.consolidation.evidence_tier import (
    TIER_MEANINGS,
    TIER_RULE_VERSION,
    TierParameters,
    compute_evidence_tier,
    evidence_tier_metadata,
    evidence_tier_version,
    tier_for_types,
    tier_summary,
)
from funsuite_bgc_np.consolidation.genome_io import export_consolidated_genbank
from funsuite_bgc_np.consolidation.merger import ConsensusMerger
from funsuite_bgc_np.consolidation.models import (
    EVIDENCE_TIERS,
    LEGACY_TIER_WORDS,
    TIER_EXPORT_FIELDS,
    CassisBoundaryEvidence,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    GeneFeature,
    TierBasis,
    TierRuleMetadata,
    detector_tool_names,
    tier_export_facts,
)
from funsuite_bgc_np.consolidation.parsers.base import RawBGC
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS

# Every test pins the FunSuite heuristic funsuite-heuristic:evidence-tier (the tier rule, T443 d)
pytestmark = pytest.mark.heuristic

SCAFFOLD = "chr1"
CONTIG_LENGTH = 14_000
GENES = {f"g{i}": (1000 * i, 1000 * i + 799) for i in range(1, 13)}
CASSIS_PL = "upstream:cassis@abc1234"
ANTISMASH_CASSIS = "upstream:antismash-cassis@8.0.4"


def _span(first: str, last: str) -> tuple[int, int]:
    return GENES[first][0], GENES[last][1]


def _prediction(tool: str, original_id: str, first: str, last: str, *, core: Sequence[str] = (), **kw: Any) -> RawBGC:
    start, end = _span(first, last)
    return RawBGC(tool_name=tool, original_id=original_id, scaffold=SCAFFOLD, start=start, end=end, raw_class="NRPS", core_genes=list(core), **kw)


def _cassis_subregion(anchor: str, first: str, last: str, source_id: str) -> CassisBoundaryEvidence:
    start, end = _span(first, last)
    return CassisBoundaryEvidence(
        anchor=anchor, start=start, end=end, first_gene=first, last_gene=last, method=ANTISMASH_CASSIS, source_tool="antiSMASH_8",
        source_id=source_id, in_antismash_region=True,
    )


def _record() -> SeqRecord:
    record = SeqRecord(Seq("A" * CONTIG_LENGTH), id=SCAFFOLD, annotations={"molecule_type": "DNA"})
    for tag, (start, end) in GENES.items():
        record.features.append(SeqFeature(FeatureLocation(start - 1, end, strand=1), type="CDS", qualifiers={"locus_tag": [tag]}))
    return record


def _merge(predictions: Sequence[RawBGC]) -> list[ConsolidatedBGC]:
    return ConsensusMerger().merge(list(predictions), assembly_record={SCAFFOLD: _record()})


def _one(predictions: Sequence[RawBGC]) -> ConsolidatedBGC:
    (bgc,) = _merge(predictions)
    return bgc


def _tier_of_genes(predictions: Sequence[RawBGC]) -> tuple[str, TierBasis]:
    """The pure function over genes made by hand: each gene's vector, then the core's marks, then the tier."""
    genes = [GeneFeature(locus_tag=n, start=s, end=e, strand=1, detector_support=compute_gene_support(n, s, e, predictions)) for n, (s, e) in GENES.items()]
    apply_core_to_genes(genes, compute_core_extent(genes, predictions, contig_length=CONTIG_LENGTH).bases)
    return compute_evidence_tier(genes, detector_tool_names(p.tool_name for p in predictions))


# ------------------------------------------------------------------------------
# The numbers, the version and the words
# ------------------------------------------------------------------------------


def test_the_constants_are_provisional_fixed_and_in_the_defaults_table():
    assert TOOL_DEFAULTS["evidence_tier"] == {"multi_evidence_min_types": 2, "anchor_only_types": ["anchor", "promoter"]}  # lists: JSON gives them back equal
    assert "evidence_tier" in FIXED_SECTIONS  # no flag and no config key: a run cannot vary them, the PI edits them here
    assert TierParameters.from_defaults() == TierParameters(2, ("anchor", "promoter"))


def test_the_version_is_the_rule_and_every_number_so_a_revised_number_is_a_revised_version(monkeypatch: pytest.MonkeyPatch):
    assert evidence_tier_version() == f"{TIER_RULE_VERSION}:m2:aanchor+promoter"
    versions = {evidence_tier_version(TierParameters(m, kinds)) for m in (1, 2, 3) for kinds in (("anchor",), ("anchor", "promoter"), ())}
    assert len(versions) == 9
    monkeypatch.setitem(TOOL_DEFAULTS["evidence_tier"], "multi_evidence_min_types", 3)
    assert evidence_tier_version() == f"{TIER_RULE_VERSION}:m3:aanchor+promoter"
    assert evidence_tier_metadata().parameters == {"multi_evidence_min_types": 3, "anchor_only_types": ["anchor", "promoter"]}
    # ... and the tier follows the number: two types are no longer enough
    predictions = [_prediction("antiSMASH_8", "r", "g1", "g6"), _prediction("FunBGCeX", "c", "g2", "g5", core=["g3"])]
    assert _one(predictions).consensus_tier == "single_evidence"
    assert _one(predictions).tier_rule_version == f"{TIER_RULE_VERSION}:m3:aanchor+promoter"


@pytest.mark.parametrize(
    "kwargs",
    [{"multi_evidence_min_types": 0, "anchor_only_types": ()}, {"multi_evidence_min_types": 2.0, "anchor_only_types": ()},
     {"multi_evidence_min_types": True, "anchor_only_types": ()}, {"multi_evidence_min_types": 2, "anchor_only_types": ("anchors",)}],
)
def test_a_wrong_number_stops_the_run_naming_the_key(kwargs: dict[str, Any]):
    with pytest.raises(ValueError, match="evidence_tier"):
        TierParameters(**kwargs)


def test_the_four_words_have_their_meanings_and_the_metadata_validates():
    assert tuple(TIER_MEANINGS) == EVIDENCE_TIERS == ("multi_evidence", "single_evidence", "anchor_only", "no_detector")
    assert LEGACY_TIER_WORDS == ("High", "Medium", "Low") and not set(LEGACY_TIER_WORDS) & set(EVIDENCE_TIERS)
    metadata = evidence_tier_metadata()
    assert metadata.method == "funsuite-heuristic:evidence-tier" and metadata.tier_fold == {"promoter": "rule_hmm"}
    assert TierRuleMetadata.model_validate(metadata.model_dump(mode="json")) == metadata
    report = ConsolidatedSampleReport(sample_id="s", created_at="2026-11-04", metadata={"tier_rule": metadata.model_dump(mode="json")})
    assert report.metadata["tier_rule"]["rule_version"] == "1:m2:aanchor+promoter"
    with pytest.raises(ValidationError):
        ConsolidatedSampleReport(sample_id="s", created_at="x", metadata={"tier_rule": {"rule_version": "1"}})


# ------------------------------------------------------------------------------
# The rule: types, not tools
# ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("label", "predictions", "tier", "types"),
    [
        ("antiSMASH alone", [_prediction("antiSMASH_8", "r", "g2", "g8", core=["g4"])], "single_evidence", ["rule_hmm"]),
        ("FunBGCeX alone", [_prediction("FunBGCeX", "c", "g2", "g8", core=["g4"])], "single_evidence", ["curated_homology"]),
        ("f-BGM alone", [_prediction("f-BGM", "b", "g2", "g8", core=["g4"])], "single_evidence", ["learned"]),
        (
            "antiSMASH and FunBGCeX",
            [_prediction("antiSMASH_8", "r", "g1", "g9", core=["g4"]), _prediction("FunBGCeX", "c", "g3", "g7")],
            "multi_evidence", ["rule_hmm", "curated_homology"],
        ),
        (
            "antiSMASH, FunBGCeX and f-BGM",
            [_prediction("antiSMASH_8", "r", "g1", "g9", core=["g4"]), _prediction("FunBGCeX", "c", "g3", "g7"), _prediction("f-BGM", "b", "g4", "g6")],
            "multi_evidence", ["rule_hmm", "curated_homology", "learned"],
        ),
        (
            "antiSMASH and the CASSIS it seeds are one kind of evidence",
            [_prediction("antiSMASH_8", "r", "g1", "g9", core=["g4"], cassis_boundary_evidence=[_cassis_subregion("g4", "g3", "g6", "r")])],
            "single_evidence", ["rule_hmm"],
        ),
        (
            "antiSMASH and a cassis.pl window are one kind of evidence too (CASSIS folded)",
            [_prediction("antiSMASH_8", "r", "g1", "g9", core=["g4"]), _prediction("CASSIS", "g4:g3_to_g6", "g3", "g6", core=["g4"], method=CASSIS_PL)],
            "single_evidence", ["rule_hmm"],
        ),
        ("an icsbgc anchor gene alone", [_prediction("icsbgc", "i", "g4", "g4", core=["g4"])], "anchor_only", ["anchor"]),
        (
            "a cassis.pl window alone",
            [_prediction("CASSIS", "g4:g3_to_g6", "g3", "g6", core=["g4"], method=CASSIS_PL)],
            "anchor_only", ["rule_hmm"],  # the tier fold: its only type is a promoter one, recorded as a boundary counts it in support_types
        ),
        (
            "an icsbgc anchor and a cassis.pl window",
            [_prediction("icsbgc", "i", "g4", "g4", core=["g4"]), _prediction("CASSIS", "g4:g3_to_g6", "g3", "g6", core=["g4"], method=CASSIS_PL)],
            "anchor_only", ["rule_hmm", "anchor"],
        ),
        (
            "an icsbgc anchor inside an antiSMASH region is two kinds of evidence",
            [_prediction("antiSMASH_8", "r", "g1", "g9", core=["g4"]), _prediction("icsbgc", "i", "g4", "g4", core=["g4"])],
            "multi_evidence", ["rule_hmm", "anchor"],
        ),
    ],
)
def test_the_tier_counts_detector_types_not_tools(label: str, predictions: list[RawBGC], tier: str, types: list[str]):
    word, basis = _tier_of_genes(predictions)
    assert (word, basis.types) == (tier, types), label
    assert basis.scope == "core" and basis.genes >= 1
    bgc = _one(predictions)  # the merger gives the same answer through the real path
    assert (bgc.consensus_tier, bgc.tier_basis, bgc.tier_rule_version) == (tier, basis, evidence_tier_version())


def test_an_annotator_is_never_a_type_and_cannot_lift_the_tier():
    base = [_prediction("antiSMASH_8", "r", "g2", "g8", core=["g4"])]
    for annotator in ("CoreFinder", "BiG-SCAPE", "MIBiG", "mibig_blast"):
        bgc = _one([*base, _prediction(annotator, "x", "g2", "g8")])
        assert bgc.consensus_tier == "single_evidence" and bgc.tier_basis.types == ["rule_hmm"], annotator
        assert bgc.metadata["tools"] == ["antiSMASH_8"]


def test_a_tool_the_table_does_not_know_counts_nowhere():
    # SMIPS is no BGC Mining detector since decision 41: it has no type, so two "tools" are one type
    bgc = _one([_prediction("antiSMASH_8", "r", "g2", "g8", core=["g4"]), _prediction("SMIPS", "s", "g3", "g7")])
    assert bgc.metadata["tool_count"] == 2 and bgc.consensus_tier == "single_evidence" and bgc.tier_basis.types == ["rule_hmm"]


def test_the_number_of_tools_decides_nothing_two_tools_of_one_type_and_one_tool_of_two_types():
    # the old tier: 4 tools = High, 2 = Medium, 1 = Low. Here four antiSMASH-flavoured records are one type, and the tier is single
    four = [_prediction("antiSMASH_8", "r1", "g2", "g8", core=["g4"]), _prediction("antismash", "r2", "g3", "g7"),
            _prediction("CASSIS", "g4:g3_to_g6", "g3", "g6", core=["g4"], method=CASSIS_PL), _prediction("CoreFinder", "c", "g2", "g8")]
    assert _one(four).consensus_tier == "single_evidence"
    # one record whose genes are a boundary and a core call is still one type
    assert _one([_prediction("antiSMASH_8", "r", "g2", "g8", core=["g4", "g5"])]).consensus_tier == "single_evidence"


def test_tier_for_types_is_the_one_decision():
    assert tier_for_types([], []) == "no_detector"
    assert tier_for_types(["anchor"], ["anchor"]) == "anchor_only"
    assert tier_for_types(["promoter"], ["rule_hmm"]) == "anchor_only"
    assert tier_for_types(["anchor", "promoter"], ["anchor", "rule_hmm"]) == "anchor_only"
    assert tier_for_types(["rule_hmm"], ["rule_hmm"]) == "single_evidence"
    assert tier_for_types(["rule_hmm", "promoter"], ["rule_hmm"]) == "single_evidence"
    assert tier_for_types(["rule_hmm", "anchor"], ["rule_hmm", "anchor"]) == "multi_evidence"
    assert tier_for_types(["learned", "promoter"], ["rule_hmm", "learned"]) == "multi_evidence"
    assert tier_for_types(["rule_hmm", "learned"], ["rule_hmm", "learned"], TierParameters(3, ("anchor",))) == "single_evidence"
    assert tier_for_types(["anchor"], ["anchor"], TierParameters(2, ())) == "single_evidence"  # the PI may take anchor out of the lowest tier


# ------------------------------------------------------------------------------
# Where the types are read
# ------------------------------------------------------------------------------


def test_the_types_are_those_of_the_genes_of_the_core():
    # antiSMASH g1-g12 with f-BGM on g6-g7 alone: the two genes with two types are the core, its other gene types are antiSMASH's
    predictions = [_prediction("antiSMASH_8", "r", "g1", "g12"), _prediction("f-BGM", "b", "g6", "g7", core=["g6"])]
    bgc = _one(predictions)
    assert bgc.consensus_tier == "multi_evidence"
    basis = bgc.tier_basis
    assert basis.scope == "core" and basis.reason is None
    core_genes = [g.locus_tag for g in bgc.genes if g.detector_support.in_core]
    assert basis.genes == len(core_genes) and basis.types == ["rule_hmm", "learned"]
    assert basis.genes_per_type == {"rule_hmm": len(core_genes), "learned": 2}


def test_two_types_on_different_stretches_of_one_merged_component_are_still_multi_evidence():
    """The literal reading of the decision (the union of the types of the core genes), pinned so a change to per-gene agreement is a decision:
    antiSMASH on g1-g6 and f-BGM on g7-g12 overlap by an intergenic base, so the sweep makes ONE BGC, and no gene carries both types."""
    start_a, end_a = GENES["g1"][0], GENES["g6"][1] + 100
    start_b, end_b = end_a, GENES["g12"][1]
    predictions = [
        RawBGC(tool_name="antiSMASH_8", original_id="r", scaffold=SCAFFOLD, start=start_a, end=end_a, raw_class="NRPS", core_genes=["g3"]),
        RawBGC(tool_name="f-BGM", original_id="b", scaffold=SCAFFOLD, start=start_b, end=end_b, raw_class="NRPS", core_genes=["g9"]),
    ]
    bgc = _one(predictions)
    assert all(len(g.detector_support.tier_types) <= 1 for g in bgc.genes)
    assert bgc.consensus_tier == "multi_evidence" and bgc.tier_basis.genes_per_type == {"rule_hmm": 1, "learned": 1}


def test_an_empty_core_reads_every_gene_of_the_bgc_and_says_so():
    # one antiSMASH prediction with no core gene call and no CASSIS: no gene meets a core rule
    bgc = _one([_prediction("antiSMASH_8", "r", "g2", "g8")])
    assert bgc.core.status == "empty"
    assert bgc.consensus_tier == "single_evidence" and bgc.tier_basis.scope == "envelope"
    assert bgc.tier_basis.genes == len(bgc.genes) and "core" in bgc.tier_basis.reason and "empty" in bgc.tier_basis.reason


def test_a_bgc_with_no_gene_record_reads_the_detectors_of_its_predictions():
    merged = ConsensusMerger().merge([_prediction("antiSMASH_8", "r", "g2", "g8"), _prediction("FunBGCeX", "c", "g3", "g6")])  # no assembly: no gene
    (bgc,) = merged
    assert bgc.genes == [] and bgc.consensus_tier == "multi_evidence"
    assert (bgc.tier_basis.scope, bgc.tier_basis.genes, bgc.tier_basis.genes_per_type) == ("predictions", 0, {})
    assert bgc.tier_basis.types == ["rule_hmm", "curated_homology"] and "no assembly" in bgc.tier_basis.reason


def test_a_bgc_nothing_predicted_is_no_detector_never_a_tier():
    genes = [GeneFeature(locus_tag="g1", start=1000, end=1799, strand=1, detector_support=compute_gene_support("g1", 1000, 1799, []))]
    apply_core_to_genes(genes, compute_core_extent(genes, [], contig_length=CONTIG_LENGTH).bases)
    tier, basis = compute_evidence_tier(genes, [])
    assert tier == "no_detector" and basis.support_types == [] and basis.types == [] and basis.scope == "envelope" and basis.genes == 1
    assert "no BGC Mining tool predicted it" in basis.reason
    assert compute_evidence_tier([], [])[0] == "no_detector" and compute_evidence_tier([], [])[1].scope == "predictions"
    # a gene list without any detector support record at all (an older assembly of genes) is the same
    assert compute_evidence_tier([GeneFeature(locus_tag="g1", start=1, end=9, strand=1)], [])[0] == "no_detector"
    # the whole-sequence BGC of a Gene Prediction Starship goes through the same function (its own test is test_whole_starship_bgc.py)
    whole = ConsensusMerger().whole_sequence_bgcs({SCAFFOLD: _record()})[0][0]
    assert whole.consensus_tier == "no_detector" and whole.tier_basis.support_types == [] and whole.tool_predictions == []


def test_a_tier_basis_without_a_type_is_no_detector_and_a_no_detector_bgc_has_no_type():
    kwargs = {"consolidated_id": "B", "scaffold": SCAFFOLD, "consensus_class": "Other", "max_start": 1, "max_end": 9, "mobilome": {}}
    ConsolidatedBGC(consensus_tier="no_detector", tier_basis=TierBasis(scope="envelope", reason="x"), **kwargs)
    ConsolidatedBGC(consensus_tier="single_evidence", tier_basis=TierBasis(scope="core", support_types=["rule_hmm"], types=["rule_hmm"]), **kwargs)
    with pytest.raises(ValidationError, match="no_detector"):
        ConsolidatedBGC(consensus_tier="no_detector", tier_basis=TierBasis(scope="core", support_types=["rule_hmm"], types=["rule_hmm"]), **kwargs)
    with pytest.raises(ValidationError, match="no_detector"):
        ConsolidatedBGC(consensus_tier="single_evidence", tier_basis=TierBasis(scope="envelope", reason="x"), **kwargs)


def test_a_part_of_a_split_bgc_has_its_own_tier():
    from test_split_anchors import _funbgcex, _merge as split_merge, _two_protoclusters

    # NRPS anchor g4 and PKS anchor g14 in two protoclusters of one antiSMASH region (one gene-rich BGC, cut between them); FunBGCeX covers the left only
    bgcs, _ = split_merge([*_two_protoclusters(), _funbgcex("g2", "g8", {"g4": ["NRPS"]})])
    left, right = bgcs
    assert (left.split_from, right.split_from) == ("BGC_001_chr1", "BGC_001_chr1")
    assert (left.consensus_tier, right.consensus_tier) == ("multi_evidence", "single_evidence")
    assert left.tier_basis.types == ["rule_hmm", "curated_homology"] and right.tier_basis.types == ["rule_hmm"]
    assert left.tier_rule_version == right.tier_rule_version == evidence_tier_version()


# ------------------------------------------------------------------------------
# The report, the exports and an older report
# ------------------------------------------------------------------------------


def test_the_summary_always_has_the_three_tiers_and_no_detector_only_when_a_bgc_has_it():
    assert tier_summary([]) == {"multi_evidence": 0, "single_evidence": 0, "anchor_only": 0}
    assert tier_summary(["multi_evidence", "anchor_only", "multi_evidence"]) == {"multi_evidence": 2, "single_evidence": 0, "anchor_only": 1}
    assert tier_summary(["no_detector"]) == {"multi_evidence": 0, "single_evidence": 0, "anchor_only": 0, "no_detector": 1}
    assert tier_summary(["High"])["High"] == 1  # a word it does not know is counted as written, never dropped


def _report() -> ConsolidatedSampleReport:
    bgcs = _merge([_prediction("antiSMASH_8", "r", "g1", "g9", core=["g4"]), _prediction("FunBGCeX", "c", "g3", "g7")])
    return ConsolidatedSampleReport(
        sample_id="s", created_at="2026-11-04", bgcs=bgcs, tier_summary=tier_summary(b.consensus_tier for b in bgcs),
        metadata={"tier_rule": evidence_tier_metadata().model_dump(mode="json")},
    )


def test_the_tsv_gff3_and_genbank_carry_the_new_words(tmp_path: Path):
    report = _report()
    target = tmp_path / "c.tsv"
    write_consolidated_tsv(report, target)
    [header, row] = list(csv.reader(io.StringIO(target.read_text(encoding="utf-8")), delimiter="\t"))
    cells = dict(zip(header, row, strict=True))
    assert cells["consensus_tier"] == "multi_evidence"
    assert header[-len(TIER_EXPORT_FIELDS):] == list(TIER_EXPORT_FIELDS)
    assert (cells["tier_types"], cells["tier_rule_version"]) == ("rule_hmm,curated_homology", "1:m2:aanchor+promoter")
    from funsuite_bgc_np.consolidation.etl import write_consolidated_gff3

    gff3 = tmp_path / "c.gff3"
    write_consolidated_gff3(report, gff3)
    line = next(ln for ln in gff3.read_text().splitlines() if "\tbiosynthetic_gene_cluster\t" in ln)
    assert "consensus_tier=multi_evidence" in line.split("\t")[8].split(";")
    gbk = tmp_path / "c.gbk"
    export_consolidated_genbank({SCAFFOLD: _record()}, report, gbk)
    region = next(f for r in SeqIO.parse(gbk, "genbank") for f in r.features if f.type == "region")
    assert region.qualifiers["consensus_tier"] == ["multi_evidence"] and "(multi_evidence tier)" in region.qualifiers["note"][0]


def test_a_report_written_before_part_d_loads_and_is_read_as_recorded(tmp_path: Path):
    old = {"consolidated_id": "BGC_001", "scaffold": SCAFFOLD, "consensus_class": "NRPS", "consensus_tier": "Medium", "max_start": 1, "max_end": 9, "mobilome": {}}
    bgc = ConsolidatedBGC.model_validate(old)
    assert (bgc.consensus_tier, bgc.tier_rule_version, bgc.tier_basis) == ("Medium", None, None)  # not recorded, never inferred
    assert tier_export_facts(bgc.tier_basis, bgc.tier_rule_version) == {}
    report = ConsolidatedSampleReport(sample_id="s", created_at="x", bgcs=[bgc], tier_summary={"High": 0, "Medium": 1, "Low": 0})
    target = tmp_path / "old.tsv"
    write_consolidated_tsv(report, target)
    [header, row] = list(csv.reader(io.StringIO(target.read_text(encoding="utf-8")), delimiter="\t"))
    assert not set(TIER_EXPORT_FIELDS) & set(header) and dict(zip(header, row, strict=True))["consensus_tier"] == "Medium"
    assert json.loads(report.model_dump_json())["tier_summary"] == {"High": 0, "Medium": 1, "Low": 0}


def test_the_basis_round_trips_through_the_report_json():
    report = _report()
    raw = json.loads(report.model_dump_json())
    again = ConsolidatedSampleReport.model_validate(raw)
    assert again.model_dump(mode="json") == raw and again.bgcs[0].tier_basis == report.bgcs[0].tier_basis
    assert raw["bgcs"][0]["tier_basis"]["method"] == "funsuite-heuristic:evidence-tier"
