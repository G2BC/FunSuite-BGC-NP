"""T443 part (a): which BGC Mining detectors put each gene of a consensus BGC inside a prediction, by detector type.

The vector is a record and nothing else: the envelope, the tier, ``is_core``, the genes of a BGC and every other field of
the report are what they were (the first test pins it by merging the same input with the vector switched off). Cases
are synthetic; ``docs/remediation/tasks/T443-...md`` has the measurement on the real Af293 run (53 BGCs, 1,066 genes: the
JSON differs from the base's only by the new fields, the TSV, GFF3 and GenBank are byte-identical).
"""

from __future__ import annotations

import itertools
import json
import random
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord
from pydantic import ValidationError

from funsuite_bgc_np.consolidation import detector_support
from funsuite_bgc_np.consolidation.detector_support import (
    DETECTOR_TYPE_BY_TOOL_KEY,
    GENE_SUPPORT_RULE_VERSION,
    MEMBERSHIP_RULE,
    TIER_TYPE_FOLD,
    compute_gene_support,
    detector_type_of,
    gene_support_metadata,
)
from funsuite_bgc_np.consolidation.etl import consolidate_sample
from funsuite_bgc_np.consolidation.merger import ConsensusMerger
from funsuite_bgc_np.consolidation.models import (
    DETECTOR_TYPES,
    GENE_SUPPORT_METHOD,
    CassisBoundaryEvidence,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    DetectorType,
    GeneFeature,
    GeneSupport,
    tool_key,
)
from funsuite_bgc_np.consolidation.parsers.base import RawBGC

# Every test pins the FunSuite heuristic funsuite-heuristic:gene-detector-support (the support rule, T443 a)
pytestmark = pytest.mark.heuristic

SCAFFOLD = "chr1"
# Eight genes of 800 bp, 200 bp apart: g1 1000-1799, g2 2000-2799, ..., g8 8000-8799; g9 straddles the end of the envelope.
GENES = {f"g{i}": (1000 * i, 1000 * i + 799) for i in range(1, 9)}
GENES["g9"] = (9000, 9799)


def _record() -> SeqRecord:
    record = SeqRecord(Seq("A" * 12_000), id=SCAFFOLD, annotations={"molecule_type": "DNA"})
    for tag, (start, end) in GENES.items():
        record.features.append(
            SeqFeature(FeatureLocation(start - 1, end, strand=1), type="CDS", qualifiers={"locus_tag": [tag]})
        )
    return record


def _span(first: str, last: str) -> tuple[int, int]:
    return GENES[first][0], GENES[last][1]


def _prediction(tool: str, original_id: str, first: str, last: str, listed: list[str] | None = None, **kw: Any) -> RawBGC:
    start, end = _span(first, last)
    return RawBGC(
        tool_name=tool,
        original_id=original_id,
        scaffold=SCAFFOLD,
        start=start,
        end=end,
        raw_class="NRPS",
        all_genes=listed or [],
        **kw,
    )


def _cassis_evidence(anchor: str, first: str, last: str, source_id: str, *, kept: bool | None) -> CassisBoundaryEvidence:
    start, end = _span(first, last)
    return CassisBoundaryEvidence(
        anchor=anchor,
        start=start,
        end=end,
        first_gene=first,
        last_gene=last,
        method="upstream:antismash-cassis@8.0.4" if kept is not None else "upstream:cassis@aacb854",
        source_tool="antiSMASH_8" if kept is not None else "CASSIS",
        source_id=source_id,
        in_antismash_region=kept,
    )


def _predictions() -> list[RawBGC]:
    return [
        # antiSMASH region g1-g6 lists its six genes; its CASSIS subregion around g3 (g2-g4) was kept, and one the
        # containment filter dropped (g1-g6) must add nothing
        _prediction(
            "antiSMASH_8",
            "region001",
            "g1",
            "g6",
            listed=["g1", "g2", "g3", "g4", "g5", "g6"],
            cassis_boundary_evidence=[
                _cassis_evidence("g3", "g2", "g4", "region001", kept=True),
                _cassis_evidence("g3", "g1", "g6", "region001", kept=False),
            ],
        ),
        # FunBGCeX lists only the two border genes of its cluster (g3-g7), as its allBGCs.csv does
        _prediction("FunBGCeX", "BGC1", "g3", "g7", listed=["g3", "g7"], core_genes=["g3"]),
        _prediction("f-BGM", "BGC_1", "g4", "g5", listed=["g4", "g5"], core_genes=["g4"]),
        _prediction("icsbgc", "ics_001", "g7", "g7", listed=["g7"], core_genes=["g7"]),
    ]


def _by_gene(bgc: ConsolidatedBGC) -> dict[str, GeneFeature]:
    return {g.locus_tag: g for g in bgc.genes}


def _merge(predictions: list[RawBGC]) -> ConsolidatedBGC:
    bgcs = ConsensusMerger().merge(predictions, assembly_record={SCAFFOLD: _record()})
    assert len(bgcs) == 1
    return bgcs[0]


# ------------------------------------------------------------------------------
# The types and the fold
# ------------------------------------------------------------------------------


def test_the_tools_have_the_types_of_the_plan():
    assert detector_type_of("antiSMASH_8") == "rule_hmm"
    assert detector_type_of("antiSMASH_9") == "rule_hmm"  # by prefix: the tool's major version does not change its type
    assert detector_type_of("FunBGCeX") == "curated_homology"
    assert detector_type_of("f-BGM") == "learned"
    assert detector_type_of("CASSIS") == "promoter"
    assert detector_type_of("icsbgc") == "anchor"


@pytest.mark.parametrize("name", ["CoreFinder", "BiG-SCAPE", "MIBiG", "starfish", "SMIPS", "Unheard-Of"])
def test_a_tool_that_is_not_a_detector_or_is_unknown_has_no_type(name: str):
    # CoreFinder, BiG-SCAPE and the MIBiG search annotate (T447), starfish calls no BGC, SMIPS runs in BGC Annotate: none is
    # guessed into a type
    assert detector_type_of(name) is None


def test_the_five_types_are_one_list_and_the_table_uses_only_them():
    assert DETECTOR_TYPES == ("rule_hmm", "curated_homology", "learned", "promoter", "anchor")
    assert set(DETECTOR_TYPE_BY_TOOL_KEY.values()) | {"rule_hmm"} == set(DETECTOR_TYPES)
    assert set(DETECTOR_TYPE_BY_TOOL_KEY) == {tool_key(n) for n in ("FunBGCeX", "f-BGM", "CASSIS", "icsbgc")}
    # a tier counts CASSIS as antiSMASH's type (decision 56: antiSMASH seeds it) and nothing else is folded
    assert TIER_TYPE_FOLD == {"promoter": "rule_hmm"}


# ------------------------------------------------------------------------------
# One gene
# ------------------------------------------------------------------------------


def _support(gene: str, predictions: list[RawBGC]) -> GeneSupport:
    start, end = GENES[gene]
    return compute_gene_support(gene, start, end, predictions)


def test_each_gene_gets_the_types_of_the_detectors_that_predicted_it():
    predictions = _predictions()
    expected = {
        "g1": ["rule_hmm"],
        "g2": ["rule_hmm", "promoter"],  # inside the kept CASSIS subregion
        "g3": ["rule_hmm", "curated_homology", "promoter"],
        "g4": ["rule_hmm", "curated_homology", "learned", "promoter"],
        "g5": ["rule_hmm", "curated_homology", "learned"],
        "g6": ["rule_hmm", "curated_homology"],
        "g7": ["curated_homology", "anchor"],
        "g8": [],  # in no prediction
    }
    for gene, types in expected.items():
        assert _support(gene, predictions).support_types == types, gene
    # g1 and g6 are inside the CASSIS subregion antiSMASH dropped: no promoter support from it
    assert "promoter" not in _support("g1", predictions).support_types
    assert "promoter" not in _support("g6", predictions).support_types


def test_a_tier_counts_cassis_as_antismash_and_a_boundary_counts_it_apart():
    support = _support("g3", _predictions())
    assert support.support_types == ["rule_hmm", "curated_homology", "promoter"]
    assert support.tier_types == ["rule_hmm", "curated_homology"]
    # a gene only antiSMASH and its CASSIS predicted is two types for a boundary and one for a tier
    assert _support("g2", _predictions()).support_types == ["rule_hmm", "promoter"]
    assert _support("g2", _predictions()).tier_types == ["rule_hmm"]


def test_the_detectors_name_the_tool_the_type_the_predictions_and_how_the_gene_was_inside():
    predictions = _predictions()
    by_key = {(d.tool_name, d.detector_type): d for d in _support("g3", predictions).detectors}
    assert set(by_key) == {("antiSMASH_8", "rule_hmm"), ("antiSMASH_8", "promoter"), ("FunBGCeX", "curated_homology")}
    assert by_key["antiSMASH_8", "rule_hmm"].prediction_ids == ["region001"]
    assert by_key["antiSMASH_8", "rule_hmm"].membership == ["listed", "span"]
    # the CASSIS subregion is named by its region and anchor; its border genes are g2 and g4, so g3 is inside by span
    assert by_key["antiSMASH_8", "promoter"].prediction_ids == ["region001:cassis:g3"]
    assert by_key["antiSMASH_8", "promoter"].membership == ["span"]
    # FunBGCeX lists g3 (a border gene of its cluster) and its span holds it
    assert by_key["FunBGCeX", "curated_homology"].membership == ["listed", "span"]


def test_funbgcex_interior_genes_are_inside_by_span_alone():
    """FunBGCeX writes the first and last locus tag of a cluster, never the genes between them."""
    (detector,) = [d for d in _support("g5", _predictions()).detectors if d.tool_name == "FunBGCeX"]
    assert detector.membership == ["span"]


def test_a_gene_that_only_overlaps_the_edge_of_a_prediction_is_not_inside_it():
    """The envelope takes every gene that overlaps it by 1 bp; a detector's support needs the gene wholly inside."""
    predictions = [_prediction("antiSMASH_8", "region001", "g1", "g2", listed=["g1", "g2"])]  # 1000-2799
    straddler = compute_gene_support("gX", 2790, 3020, predictions)  # starts inside the region, ends outside it
    assert straddler.support_types == [] and straddler.tier_types == [] and straddler.detectors == []
    assert compute_gene_support("gX", 2790, 2799, predictions).support_types == ["rule_hmm"]  # the same start, wholly inside


def test_a_tool_that_lists_a_gene_outside_its_span_keeps_the_word_listed_alone():
    """Where a tool's list and its coordinates disagree the record shows it: ``listed`` without ``span``."""
    odd = _prediction("f-BGM", "BGC_1", "g1", "g2", listed=["g1", "g2", "g5"])
    (detector,) = _support("g5", [odd]).detectors
    assert detector.membership == ["listed"]


def test_annotators_and_unknown_tools():
    predictions = [
        _prediction("antiSMASH_8", "region001", "g1", "g3", listed=["g1", "g2", "g3"]),
        _prediction("CoreFinder", "cf_1", "g1", "g3", listed=["g1", "g2", "g3"]),  # an annotator that carries a span
        _prediction("BiG-SCAPE", "bs_1", "g1", "g3"),
        _prediction("Unheard-Of", "u_1", "g1", "g3", listed=["g1"]),
    ]
    support = _support("g1", predictions)
    assert [d.tool_name for d in support.detectors] == ["Unheard-Of", "antiSMASH_8"]  # sorted by tool name
    by_tool = {d.tool_name: d for d in support.detectors}
    assert "CoreFinder" not in by_tool and "BiG-SCAPE" not in by_tool
    assert by_tool["Unheard-Of"].detector_type is None  # recorded, counted nowhere, never guessed
    assert support.support_types == ["rule_hmm"] and support.tier_types == ["rule_hmm"]


def test_cassis_pl_counts_through_its_cassis_record_and_not_through_the_clusters_it_did_not_keep():
    """The anchor's one ``CASSIS`` prediction is a ``promoter`` detector; its other clusters stay evidence (T369)."""
    kept = _prediction(
        "CASSIS",
        "g2:g1_to_g3",
        "g1",
        "g3",
        listed=["g1", "g2", "g3"],
        cassis_boundary_evidence=[
            _cassis_evidence("g2", "g1", "g3", "g2:g1_to_g3", kept=None),
            _cassis_evidence("g2", "g4", "g8", "g2:g1_to_g3", kept=None),  # another cluster of the anchor: evidence only
        ],
    )
    assert _support("g2", [kept]).support_types == ["promoter"]
    assert _support("g2", [kept]).tier_types == ["rule_hmm"]
    assert _support("g6", [kept]).support_types == []


def test_the_result_does_not_depend_on_the_order_of_the_predictions():
    predictions = _predictions()
    reference = {g: _support(g, predictions) for g in GENES}
    rng = random.Random(443)
    for _ in range(25):
        shuffled = predictions[:]
        rng.shuffle(shuffled)
        assert {g: _support(g, shuffled) for g in GENES} == reference


def test_the_support_carries_its_method_and_leaves_the_core_to_the_core_rule():
    support = _support("g4", _predictions())
    assert support.method == GENE_SUPPORT_METHOD == "funsuite-heuristic:gene-detector-support"
    # the support rule never says whether a gene is in the core extent: that is core_extent's (T443 part b), written after
    assert set(support.model_dump()) == {"method", "support_types", "tier_types", "detectors", "in_core", "core_basis"}
    assert support.in_core is None and support.core_basis is None


# ------------------------------------------------------------------------------
# The merge: a record, and only a record
# ------------------------------------------------------------------------------


def test_every_gene_of_the_envelope_has_a_vector_and_nothing_else_moved(monkeypatch: pytest.MonkeyPatch):
    bgc = _merge(_predictions())
    assert (bgc.max_start, bgc.max_end) == (1000, 7799)
    assert bgc.metadata["tools"] == ["FunBGCeX", "antiSMASH_8", "f-BGM", "icsbgc"] and bgc.consensus_tier == "multi_evidence"
    genes = _by_gene(bgc)
    assert set(genes) == {f"g{i}" for i in range(1, 8)}  # g8 starts after the envelope
    assert all(isinstance(g.detector_support, GeneSupport) for g in genes.values())
    assert genes["g4"].detector_support.support_types == ["rule_hmm", "curated_homology", "learned", "promoter"]
    assert genes["g7"].detector_support.support_types == ["curated_homology", "anchor"]

    # the same merge with the vector switched off is the same report but for that one field
    monkeypatch.setattr("funsuite_bgc_np.consolidation.merger.compute_gene_support", lambda *a, **k: None)
    off = _merge(_predictions())
    assert all(not g.detector_support.support_types for g in off.genes)  # the core rule alone wrote an empty record
    # ... and the core is made from the vector (a gene with two detector types is in it), so it goes with it, and the tier is read from the
    # core's genes' vectors (T443 d): its basis says where the types came from, so it goes too (the word is the same: four types either way)
    assert off.consensus_tier == bgc.consensus_tier and off.tier_basis.scope == "predictions" and bgc.tier_basis.scope == "core"
    with_vector = bgc.model_dump()
    without = off.model_dump()
    for dump in (with_vector, without):
        del dump["core"], dump["tier_basis"]
        for gene in dump["genes"]:
            del gene["detector_support"]
    assert with_vector == without


def test_a_gene_that_straddles_the_envelope_edge_is_a_gene_of_it_with_an_empty_vector():
    # g1-g2 predicted; g3 (3000-3799) is not, and an edge-straddling prediction end puts g3 into the envelope by 1 bp
    predictions = [
        RawBGC(tool_name="antiSMASH_8", original_id="r1", scaffold=SCAFFOLD, start=1000, end=3000, raw_class="NRPS",
               all_genes=["g1", "g2"]),
    ]
    bgc = _merge(predictions)
    genes = _by_gene(bgc)
    assert "g3" in genes  # overlaps the envelope by one base: today's rule, unchanged by this card
    assert genes["g3"].detector_support is not None
    assert genes["g3"].detector_support.support_types == [] and genes["g3"].detector_support.detectors == []
    assert genes["g2"].detector_support.support_types == ["rule_hmm"]


# ------------------------------------------------------------------------------
# The report: the rule and the contract
# ------------------------------------------------------------------------------


def test_the_report_metadata_says_which_rule_the_vectors_followed():
    metadata = gene_support_metadata(_predictions() + [_prediction("CoreFinder", "cf", "g1", "g2"), _prediction("Unheard-Of", "u", "g1", "g2")])
    assert metadata.rule_version == GENE_SUPPORT_RULE_VERSION == "1"
    assert metadata.method == GENE_SUPPORT_METHOD
    assert metadata.detector_types == {
        "FunBGCeX": "curated_homology",
        "Unheard-Of": None,  # an unknown detector is named with a null type, never given one
        "antiSMASH_8": "rule_hmm",
        "f-BGM": "learned",
        "icsbgc": "anchor",
    }
    assert metadata.tier_fold == {"promoter": "rule_hmm"}
    assert metadata.membership == MEMBERSHIP_RULE
    assert "CoreFinder" not in metadata.detector_types  # an annotator is not a detector (T447)


def test_the_report_validates_the_metadata_and_refuses_an_unknown_type():
    good = gene_support_metadata(_predictions()).model_dump(mode="json")
    ConsolidatedSampleReport(sample_id="s", created_at="2026-10-28", metadata={"gene_support": good})
    bad = {**good, "detector_types": {"antiSMASH_8": "magic"}}
    with pytest.raises(ValidationError):
        ConsolidatedSampleReport(sample_id="s", created_at="2026-10-28", metadata={"gene_support": bad})
    with pytest.raises(ValidationError):
        GeneSupport(support_types=["rule_hmm", "promoter_hmm"])


def test_a_report_written_before_the_vector_loads_and_says_not_recorded():
    bgc = _merge(_predictions())
    raw = json.loads(ConsolidatedSampleReport(sample_id="s", created_at="2026-10-28", bgcs=[bgc]).model_dump_json())
    for gene in raw["bgcs"][0]["genes"]:
        assert gene["detector_support"] is not None
        del gene["detector_support"]  # what a report written before T443 holds
    assert "gene_support" not in raw["metadata"]
    old = ConsolidatedSampleReport.model_validate(raw)
    assert all(g.detector_support is None for g in old.bgcs[0].genes)  # null is "not recorded", never "no detector"
    # and a report that has the vector survives a round trip unchanged
    again = ConsolidatedSampleReport.model_validate_json(
        ConsolidatedSampleReport(sample_id="s", created_at="2026-10-28", bgcs=[bgc]).model_dump_json()
    )
    assert again.bgcs[0].genes[3].detector_support == bgc.genes[3].detector_support


def test_the_detector_type_literal_and_the_module_share_one_list():
    from typing import get_args

    assert tuple(get_args(DetectorType)) == DETECTOR_TYPES
    assert detector_support.DETECTOR_TYPES == DETECTOR_TYPES


# ------------------------------------------------------------------------------
# End to end: consolidate_sample writes the vectors and the rule
# ------------------------------------------------------------------------------


def test_consolidate_sample_writes_the_vectors_and_the_rule(tmp_path: Path):
    sample = tmp_path / "SAMPLE_T443"
    (sample / "icsbgc").mkdir(parents=True)
    genome = sample / "genome.gbk"
    record = _record()
    SeqIO.write(record, genome, "genbank")
    (sample / "icsbgc" / "SAMPLE_ics_summary.json").write_text(
        json.dumps(
            [
                {
                    "cluster_id": "ics_001",
                    "contig": SCAFFOLD,
                    "start": GENES["g2"][0],
                    "end": GENES["g4"][1],
                    "anchor_locus_tag": "g3",
                    "gene_locus_tags": ["g2", "g3", "g4"],
                }
            ]
        ),
        encoding="utf-8",
    )
    report = consolidate_sample(sample_dir=sample, assembly_path=genome, run_mibig_blast=False, run_bigscape=False)
    assert report.metadata["gene_support"]["rule_version"] == GENE_SUPPORT_RULE_VERSION
    assert report.metadata["gene_support"]["detector_types"] == {"icsbgc": "anchor"}
    bgc = report.bgcs[0]
    assert [g.locus_tag for g in bgc.genes] == ["g2", "g3", "g4"]
    assert all(g.detector_support.support_types == ["anchor"] for g in bgc.genes)
    assert all(g.detector_support.tier_types == ["anchor"] for g in bgc.genes)
    on_disk = json.loads((sample / "consolidated" / "fungi_bgc_consolidated.json").read_text("utf-8"))
    assert on_disk["metadata"]["gene_support"] == report.metadata["gene_support"]
    assert on_disk["bgcs"][0]["genes"][0]["detector_support"]["support_types"] == ["anchor"]
    loaded = ConsolidatedSampleReport.model_validate(on_disk)
    assert loaded.bgcs[0].genes[1].detector_support.detectors[0].prediction_ids == ["ics_001"]
    # the exports are the ones the consolidation always wrote: the vector is in the JSON alone
    tsv = (sample / "consolidated" / "fungi_bgc_consolidated.tsv").read_text("utf-8")
    gff3 = (sample / "consolidated" / "fungi_bgc_consolidated.gff3").read_text("utf-8")
    assert "detector_support" not in tsv + gff3 and "support_types" not in tsv + gff3


def test_every_pair_of_predictions_gives_the_union_of_their_types():
    """The vector of a gene is the union over the predictions that hold it: two predictions of one tool add one type."""
    first = _prediction("f-BGM", "BGC_1", "g1", "g3", listed=["g1", "g2", "g3"])
    second = _prediction("f-BGM", "BGC_2", "g2", "g4", listed=["g2", "g3", "g4"])
    for a, b in itertools.permutations([first, second]):
        support = _support("g2", [a, b])
        assert support.support_types == ["learned"]
        (detector,) = support.detectors
        assert detector.prediction_ids == ["BGC_1", "BGC_2"]
