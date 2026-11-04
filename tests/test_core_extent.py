"""T443 part (b): the core extent of a consensus BGC, the envelope as an extent, and what a step reads.

The rule (``consolidation/core_extent.py``; board decisions 56 and 57) is a FunSuite heuristic over the tools' own predictions:
the genes with at least ``min_detector_types`` distinct detector types counted as a tier counts them, the genes inside the
tightest prediction that holds a backbone gene (FunBGCeX's, else antiSMASH's kept CASSIS prediction around the gene, else the
first row of ``cassis.pl``'s table around it), and the backbone genes, applied per contiguous run. The cases are synthetic:
twelve genes of 800 bp, 200 bp apart (``g1`` 1000-1799 ... ``g12`` 12000-12799) on a contig of 14,000 bp. The measurement on
the real Af293 run is in ``docs/remediation/tasks/T443-...md``.
"""

from __future__ import annotations

import csv
import io
import json
import random
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord
from pydantic import ValidationError

from funsuite_bgc_np.consolidation import core_extent
from funsuite_bgc_np.consolidation.core_extent import (
    CORE_BASIS_MEANINGS,
    CORE_RULE_VERSION,
    DEFAULT_GENE_SCOPE,
    SCOPE_NO_CORE_RECORDED,
    SOURCE_ORDER,
    CoreParameters,
    apply_core_to_genes,
    backbone_calls,
    compute_core_extent,
    contig_edge,
    core_extent_metadata,
    core_rule_version,
    gene_scope_loci,
    gene_scope_view,
)
from funsuite_bgc_np.consolidation.detector_support import compute_gene_support
from funsuite_bgc_np.consolidation.etl import write_consolidated_tsv
from funsuite_bgc_np.consolidation.merger import ConsensusMerger
from funsuite_bgc_np.consolidation.models import (
    CORE_BASES,
    CORE_EXPORT_FIELDS,
    TIER_EXPORT_FIELDS,
    CassisBoundaryEvidence,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    CoreExtent,
    CoreExtentMetadata,
    CoreRun,
    GeneFeature,
    GeneSupport,
    MobilomeContext,
    StarfishCaptain,
    core_export_facts,
)
from funsuite_bgc_np.consolidation.parsers.base import RawBGC
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS

# Every test pins the FunSuite heuristic funsuite-heuristic:core-extent (the core rule, T443 b)
pytestmark = pytest.mark.heuristic

SCAFFOLD = "chr1"
CONTIG_LENGTH = 14_000
GENES = {f"g{i}": (1000 * i, 1000 * i + 799) for i in range(1, 13)}
ANTISMASH_CASSIS = "upstream:antismash-cassis@8.0.4"
CASSIS_PL = "upstream:cassis@abc1234"


def _span(first: str, last: str) -> tuple[int, int]:
    return GENES[first][0], GENES[last][1]


def _prediction(tool: str, original_id: str, first: str, last: str, *, core: Sequence[str] = (), **kw: Any) -> RawBGC:
    start, end = _span(first, last)
    return RawBGC(tool_name=tool, original_id=original_id, scaffold=SCAFFOLD, start=start, end=end, raw_class="NRPS",
                  core_genes=list(core), **kw)


def _island(anchor: str, first: str, last: str, source_id: str, *, kept: bool | None, abundance: Any = None,
            motif_score: Any = None) -> CassisBoundaryEvidence:
    start, end = _span(first, last)
    metadata: dict[str, Any] = {}
    if abundance is not None:
        metadata["abundance"] = abundance
    if motif_score is not None:
        metadata["motif_score"] = motif_score
    return CassisBoundaryEvidence(
        anchor=anchor, start=start, end=end, first_gene=first, last_gene=last,
        method=ANTISMASH_CASSIS if kept is not None else CASSIS_PL,
        source_tool="antiSMASH_8" if kept is not None else "CASSIS", source_id=source_id, in_antismash_region=kept,
        metadata=metadata,
    )


def _cassis_pl(anchor: str, kept_first: str, kept_last: str, rows: list[dict[str, str]]) -> RawBGC:
    """The standalone ``cassis.pl`` record of an anchor: its kept cluster (T369: the most genes) and the whole table."""
    return _prediction("CASSIS", f"{anchor}:{kept_first}_to_{kept_last}", kept_first, kept_last, core=[anchor],
                       method=CASSIS_PL, metadata={"anchor": anchor, "predictions": rows})


def _genes(predictions: Sequence[RawBGC], names: Sequence[str] = tuple(GENES)) -> list[GeneFeature]:
    return [
        GeneFeature(locus_tag=name, start=GENES[name][0], end=GENES[name][1], strand=1,
                    detector_support=compute_gene_support(name, *GENES[name], predictions))
        for name in names
    ]


def _core(predictions: Sequence[RawBGC], names: Sequence[str] = tuple(GENES), **kw: Any):
    return compute_core_extent(_genes(predictions, names), predictions, contig_length=CONTIG_LENGTH, **kw)


def _in_core(result: core_extent.CoreResult) -> list[str]:
    return [tag for tag, words in result.bases.items() if words]


def _tags(*names: str) -> list[str]:
    return sorted(names, key=lambda name: int(name[1:]))


# ------------------------------------------------------------------------------
# The numbers and the version
# ------------------------------------------------------------------------------


def test_the_constants_are_provisional_fixed_and_in_the_defaults_table():
    assert TOOL_DEFAULTS["core_extent"] == {"min_detector_types": 2, "run_gap_genes": 2, "backbone_in_core": True}
    assert "core_extent" in FIXED_SECTIONS  # no flag and no config key: a run cannot vary them, the PI edits them here
    assert CoreParameters.from_defaults() == CoreParameters(2, 2, True)


def test_the_version_is_the_rule_and_every_number_so_a_revised_number_is_a_revised_version(monkeypatch: pytest.MonkeyPatch):
    assert core_rule_version() == f"{CORE_RULE_VERSION}:k2g2b1"
    versions = {core_rule_version(CoreParameters(k, gap, b)) for k in (1, 2, 3) for gap in (0, 2, 5) for b in (True, False)}
    assert len(versions) == 18
    monkeypatch.setitem(TOOL_DEFAULTS["core_extent"], "min_detector_types", 3)
    assert core_rule_version() == f"{CORE_RULE_VERSION}:k3g2b1"
    assert core_extent_metadata().parameters == {"min_detector_types": 3, "run_gap_genes": 2, "backbone_in_core": True}
    assert _core([]).core.rule_version == f"{CORE_RULE_VERSION}:k3g2b1"  # the core records the version it ran with


@pytest.mark.parametrize(
    "kwargs",
    [{"min_detector_types": 0, "run_gap_genes": 2}, {"min_detector_types": 2.0, "run_gap_genes": 2},
     {"min_detector_types": True, "run_gap_genes": 2}, {"min_detector_types": 2, "run_gap_genes": -1},
     {"min_detector_types": 2, "run_gap_genes": 2, "backbone_in_core": 1}],
)
def test_a_wrong_number_stops_the_run_naming_the_key(kwargs: dict[str, Any]):
    with pytest.raises(ValueError, match="core_extent"):
        CoreParameters(**kwargs)


def test_the_metadata_says_the_rule_the_numbers_and_the_words():
    metadata = core_extent_metadata()
    assert metadata.method == "funsuite-heuristic:core-extent"
    assert metadata.source_order == list(SOURCE_ORDER) == ["funbgcex_prediction", "antismash_cassis", "cassis_pl"]
    assert tuple(metadata.bases) == CORE_BASES == tuple(CORE_BASIS_MEANINGS)  # every word has its meaning, in order
    assert CoreExtentMetadata.model_validate(metadata.model_dump(mode="json")) == metadata
    report = ConsolidatedSampleReport(sample_id="s", created_at="2026-10-28", metadata={"core_extent": metadata.model_dump(mode="json")})
    assert report.metadata["core_extent"]["rule_version"] == "1:k2g2b1"
    with pytest.raises(ValidationError):
        ConsolidatedSampleReport(sample_id="s", created_at="x", metadata={"core_extent": {"rule_version": "1"}})


# ------------------------------------------------------------------------------
# Clause 1: detector types, counted as a tier counts them (decision 57)
# ------------------------------------------------------------------------------


def test_cassis_is_folded_into_antismash_for_the_two_type_clause_but_a_second_real_type_counts():
    predictions = [
        _prediction("antiSMASH_8", "region1", "g1", "g9",
                    cassis_boundary_evidence=[_island("g5", "g4", "g6", "region1", kept=True)]),
        _prediction("f-BGM", "BGC_1", "g3", "g5"),
    ]
    result = _core(predictions)
    # g3-g5: antiSMASH + f-BGM = two types; g6: antiSMASH + its own CASSIS subregion = one type once folded (two apart)
    assert _in_core(result) == ["g3", "g4", "g5"]
    assert result.bases["g6"] == () and result.bases["g4"] == ("detector_types",)
    g6 = _genes(predictions)[5].detector_support
    assert g6.support_types == ["rule_hmm", "promoter"] and g6.tier_types == ["rule_hmm"]  # the 709 against the 422 of Af293


def test_min_detector_types_is_the_number_asked(monkeypatch: pytest.MonkeyPatch):
    predictions = [_prediction("antiSMASH_8", "r", "g1", "g6"), _prediction("f-BGM", "b", "g2", "g5"),
                   _prediction("FunBGCeX", "c", "g3", "g4")]
    assert _in_core(_core(predictions)) == _tags("g2", "g3", "g4", "g5")  # 2 types (g2, g5) and 3 types (g3, g4)
    three = compute_core_extent(_genes(predictions), predictions, parameters=CoreParameters(3, 2))
    assert [t for t, w in three.bases.items() if w] == ["g3", "g4"]


# ------------------------------------------------------------------------------
# Clause 2: the tightest prediction that holds a backbone gene
# ------------------------------------------------------------------------------


def test_the_tightest_funbgcex_prediction_that_holds_the_backbone_gene_extends_the_core():
    predictions = [
        _prediction("FunBGCeX", "BGC1", "g3", "g8", core=["g5"]),  # six genes
        _prediction("FunBGCeX", "BGC2", "g4", "g6"),  # three genes: the tightest that holds g5
        _prediction("FunBGCeX", "BGC3", "g9", "g10"),  # does not hold it
    ]
    result = _core(predictions)
    assert _in_core(result) == ["g4", "g5", "g6"]
    assert result.bases["g5"] == ("funbgcex_prediction", "backbone_gene") and result.bases["g4"] == ("funbgcex_prediction",)
    [source] = result.core.boundary_sources
    assert (source.backbone_gene, source.basis, source.prediction_id, source.candidates) == ("g5", "funbgcex_prediction", "BGC2", 2)
    assert (source.start, source.end, source.gene_count) == (*_span("g4", "g6"), 3)
    assert result.core.backbone_genes == ["g5"]


def test_ties_go_to_the_shorter_span_then_the_earlier_start():
    long_gene = [GeneFeature(locus_tag="a", start=1000, end=1099, strand=1), GeneFeature(locus_tag="b", start=1200, end=1299, strand=1),
                 GeneFeature(locus_tag="c", start=1400, end=5000, strand=1)]
    # two predictions of the same two genes: the span that ends sooner is the tightest (the test for equal gene counts)
    first = RawBGC(tool_name="FunBGCeX", original_id="wide", scaffold=SCAFFOLD, start=1000, end=1350, raw_class="x", core_genes=["a"])
    second = RawBGC(tool_name="FunBGCeX", original_id="narrow", scaffold=SCAFFOLD, start=1000, end=1300, raw_class="x")
    for gene in long_gene:
        gene.detector_support = compute_gene_support(gene.locus_tag, gene.start, gene.end, [first, second])
    result = compute_core_extent(long_gene, [first, second], contig_length=CONTIG_LENGTH)
    [source] = result.core.boundary_sources
    assert source.prediction_id == "narrow" and source.candidates == 2 and source.gene_count == 2


def test_equal_genes_and_equal_span_go_to_the_earlier_start_then_the_id():
    # g4 is held by two FunBGCeX predictions of two genes and 1,800 bp each: g3-g4 and g4-g5
    predictions = [_prediction("FunBGCeX", "later", "g4", "g5", core=["g4"]), _prediction("FunBGCeX", "earlier", "g3", "g4")]
    [source] = _core(predictions).core.boundary_sources
    assert source.prediction_id == "earlier" and source.candidates == 2


def test_antismash_cassis_is_used_when_funbgcex_does_not_hold_the_gene_and_only_around_its_anchor():
    predictions = [
        _prediction("antiSMASH_8", "region1", "g1", "g10", core=["g5"], cassis_boundary_evidence=[
            _island("g5", "g4", "g7", "region1", kept=True, abundance=[10], motif_score="1.0e-03"),
            _island("g5", "g3", "g8", "region1", kept=True, abundance=[20], motif_score="5.0e-02"),  # antiSMASH's best
            _island("g5", "g5", "g5", "region1", kept=False, abundance=[99]),  # dropped by antiSMASH: evidence only
            _island("g2", "g2", "g6", "region1", kept=True, abundance=[50]),  # around another anchor, holds g5 anyway
        ]),
        _prediction("FunBGCeX", "BGC9", "g11", "g12"),  # a FunBGCeX cluster that does not hold g5
    ]
    result = _core(predictions)
    # not the widest, not the narrowest: antiSMASH's best-ranked kept prediction around g5 (highest abundance)
    assert _in_core(result) == ["g3", "g4", "g5", "g6", "g7", "g8"]
    [source] = result.core.boundary_sources
    assert (source.basis, source.prediction_id, source.candidates, source.method) == ("antismash_cassis", "region1:cassis:g5", 2, ANTISMASH_CASSIS)
    assert (source.start, source.end) == _span("g3", "g8")
    assert set(result.bases["g5"]) == {"antismash_cassis", "backbone_gene"}


def test_funbgcex_wins_over_a_cassis_prediction_that_is_tighter():
    predictions = [
        _prediction("antiSMASH_8", "region1", "g1", "g10", core=["g5"],
                    cassis_boundary_evidence=[_island("g5", "g5", "g6", "region1", kept=True, abundance=[3])]),
        _prediction("FunBGCeX", "BGC1", "g3", "g8"),
    ]
    [source] = _core(predictions).core.boundary_sources
    assert source.basis == "funbgcex_prediction" and source.prediction_id == "BGC1"  # the order of the sources, not the narrowest


def test_antismash_ranks_by_abundance_then_motif_score_and_a_missing_value_sorts_last():
    def best(*islands: CassisBoundaryEvidence) -> str:
        predictions = [_prediction("antiSMASH_8", "r", "g1", "g10", core=["g5"], cassis_boundary_evidence=list(islands))]
        return _core(predictions).core.boundary_sources[0].end.__repr__()

    narrow = _island("g5", "g4", "g6", "r", kept=True, abundance=[7], motif_score="2.0e-01")
    wide = _island("g5", "g3", "g8", "r", kept=True, abundance=[7], motif_score="1.0e-01")
    bare = _island("g5", "g2", "g9", "r", kept=True)  # records neither
    assert best(narrow, wide, bare) == repr(GENES["g8"][1])  # equal abundance: the lower motif score
    assert best(bare, narrow) == repr(GENES["g6"][1])  # a recorded value beats none


def test_cassis_pl_is_the_first_row_of_its_table_as_upstream_reads_it_never_the_kept_cluster():
    rows = [{"first_gene": "g3+g4", "last_gene": "g6+g7", "motif": "m1"}, {"first_gene": "g1", "last_gene": "g11", "motif": "m2"}]
    predictions = [_cassis_pl("g5", "g2", "g9", rows)]  # the cluster cassis.pl reported with the most genes (T369) is g2-g9
    result = _core(predictions)
    # first_gene "g3+g4" is g3 (split('+')[0]) and last_gene "g6+g7" is g7 (split('+')[-1])
    assert _in_core(result) == ["g3", "g4", "g5", "g6", "g7"]
    [source] = result.core.boundary_sources
    assert (source.basis, source.prediction_id, source.method) == ("cassis_pl", "g5:g3_to_g7", CASSIS_PL)
    assert result.bases["g5"] == ("cassis_pl", "backbone_gene")
    assert result.bases["g2"] == ()  # the widest cluster is never the choice


def test_a_cassis_pl_prediction_that_names_a_gene_outside_the_bgc_is_not_placed_and_the_note_says_so():
    rows = [{"first_gene": "gX", "last_gene": "g6", "motif": "m1"}]
    result = _core([_cassis_pl("g5", "g4", "g7", rows)])
    assert _in_core(result) == ["g5"]  # the backbone gene alone: the prediction extended nothing
    assert result.core.boundary_sources == []
    assert any("gX" in note and "not placed" in note for note in result.core.notes)
    # a record with no table says it too
    none = _core([_prediction("CASSIS", "g5:g4_to_g7", "g4", "g7", core=["g5"], method=CASSIS_PL, metadata={"anchor": "g5"})])
    assert any("no prediction table" in note for note in none.core.notes)


def test_an_icsbgc_locus_cassis_pl_delimited_is_the_cassis_pl_prediction_and_one_antismash_delimited_is_not():
    def ics(method: str) -> RawBGC:
        return _prediction("icsbgc", "ics_001", "g4", "g6", core=["g5"], method=method, metadata={"boundary_method": method})

    cassis = _core([ics(CASSIS_PL)])
    assert _in_core(cassis) == ["g4", "g5", "g6"] and cassis.core.boundary_sources[0].basis == "cassis_pl"
    antismash = _core([ics(ANTISMASH_CASSIS)])  # antiSMASH's own prediction is the antismash_cassis source, read from antiSMASH's record
    assert _in_core(antismash) == ["g5"] and antismash.core.boundary_sources == []
    anchor_only = _core([_prediction("icsbgc", "ics_002", "g5", "g5", core=["g5"], metadata={"boundary_method": "not_computed"})])
    assert _in_core(anchor_only) == ["g5"]


def test_a_backbone_gene_no_prediction_holds_extends_nothing():
    result = _core([_prediction("f-BGM", "BGC_1", "g3", "g6", core=["g4"])])
    assert _in_core(result) == ["g4"] and result.bases["g4"] == ("backbone_gene",)
    assert result.core.boundary_sources == [] and result.core.status == "defined"


# ------------------------------------------------------------------------------
# Clause 3 and the backbone genes: only what the detectors call, never an annotator
# ------------------------------------------------------------------------------


def test_the_backbone_genes_are_the_core_gene_calls_of_the_detectors_and_never_an_annotators():
    calls = backbone_calls(
        [
            _prediction("antiSMASH_8", "r", "g1", "g9", core=["g5"], gene_annotations={"g6": {"is_core": True}, "g7": {"is_core": False}}),
            _prediction("FunBGCeX", "c", "g3", "g6", core=["g5", "g4"]),
            _prediction("CoreFinder", "cf", "g1", "g9", core=["g2"]),  # an annotator (T447): no detector, no backbone call
        ]
    )
    assert calls == {"g5": ["FunBGCeX", "antiSMASH_8"], "g4": ["FunBGCeX"], "g6": ["antiSMASH_8"]}


def test_backbone_in_core_is_a_constant_and_off_it_gives_an_empty_core_with_its_reason():
    predictions = [_prediction("f-BGM", "BGC_1", "g3", "g6", core=["g4"])]
    off = compute_core_extent(_genes(predictions), predictions, parameters=CoreParameters(2, 2, backbone_in_core=False))
    assert off.core.status == "empty" and off.core.runs == [] and off.core.start is None and off.core.gene_count == 0
    assert "no gene" in off.core.reason and "2 or more detector types" in off.core.reason
    assert off.core.backbone_genes == []  # the field lists what the core holds
    assert all(words == () for words in off.bases.values())


def test_an_empty_core_is_never_the_envelope_and_a_bgc_without_genes_says_why():
    nothing = compute_core_extent(_genes([]), [], contig_length=CONTIG_LENGTH)
    assert nothing.core.status == "empty" and nothing.core.reason and nothing.core.runs == []
    none = compute_core_extent([], [], contig_length=None)
    assert none.core.status == "empty" and "no gene records" in none.core.reason


# ------------------------------------------------------------------------------
# Per contiguous run
# ------------------------------------------------------------------------------


def _typed_genes(types: dict[str, list[str]]) -> list[GeneFeature]:
    return [
        GeneFeature(locus_tag=name, start=GENES[name][0], end=GENES[name][1], strand=1,
                    detector_support=GeneSupport(support_types=types.get(name, []), tier_types=types.get(name, [])))
        for name in GENES
    ]


TWO = ["rule_hmm", "learned"]


def test_two_core_genes_with_up_to_the_run_gap_between_them_are_one_run_and_the_gap_joins_the_core():
    genes = _typed_genes({"g1": TWO, "g2": TWO, "g5": TWO, "g9": TWO})
    result = compute_core_extent(genes, [], contig_length=CONTIG_LENGTH)
    runs = [(run.genes) for run in result.core.runs]
    # g3, g4 (2 unsupported genes) bridge g2 to g5; g6, g7, g8 (3) do not bridge g5 to g9
    assert runs == [["g1", "g2", "g3", "g4", "g5"], ["g9"]]
    assert result.bases["g3"] == result.bases["g4"] == ("gap_bridge",)
    assert result.bases["g1"] == ("detector_types",) and result.bases["g6"] == ()
    assert (result.core.start, result.core.end, result.core.gene_count) == (GENES["g1"][0], GENES["g9"][1], 6)
    assert [(r.start, r.end) for r in result.core.runs] == [(GENES["g1"][0], GENES["g5"][1]), (GENES["g9"][0], GENES["g9"][1])]


def test_the_gap_is_the_number_asked_and_zero_bridges_nothing():
    genes = _typed_genes({"g1": TWO, "g3": TWO, "g6": TWO})
    # g1 to g3 have one unsupported gene between them (g2), g3 to g6 have two (g4, g5)
    whole = [["g1", "g2", "g3", "g4", "g5", "g6"]]
    for gap, expected in ((0, [["g1"], ["g3"], ["g6"]]), (1, [["g1", "g2", "g3"], ["g6"]]), (2, whole), (3, whole)):
        result = compute_core_extent(genes, [], parameters=CoreParameters(2, gap))
        assert [run.genes for run in result.core.runs] == expected, gap


def test_runs_are_independent_each_with_its_own_extent_and_the_contig_edge_of_each():
    genes = _typed_genes({"g1": TWO, "g2": TWO, "g11": TWO, "g12": TWO})
    result = compute_core_extent(genes, [], contig_length=GENES["g12"][1])
    [first, second] = result.core.runs
    assert first.start == 1000 and first.contig_edge is False  # starts after base 1, the contig is longer
    assert second.end == GENES["g12"][1] and second.contig_edge is True  # touches the contig's last base
    assert result.core.contig_edge is True  # any run touches an end
    unknown = compute_core_extent(genes, [], contig_length=None)
    assert [run.contig_edge for run in unknown.core.runs] == [None, None] and unknown.core.contig_edge is None


def test_contig_edge_says_true_false_or_not_known():
    assert contig_edge(1, 500, 10_000) is True and contig_edge(9_501, 10_000, 10_000) is True
    assert contig_edge(2, 9_999, 10_000) is False
    assert contig_edge(2, 9_999, None) is None and contig_edge(1, 9_999, None) is True  # a start at base 1 needs no length


# ------------------------------------------------------------------------------
# Starship captains, order, annotators
# ------------------------------------------------------------------------------


def test_a_starship_captain_gene_is_flagged_and_never_excluded():
    predictions = [_prediction("FunBGCeX", "c", "g3", "g6", core=["g4"])]
    result = _core(predictions, captain_gene_ids={"g4", "g11", "not-in-this-bgc"})
    assert result.core.starship_captain_genes == ["g4", "g11"]  # in coordinate order, genes of this BGC only
    assert "g4" in _in_core(result)  # the captain is a core gene here: the flag changes nothing
    assert "g11" not in _in_core(result)  # and a captain outside the core stays out: the flag excludes nobody


def test_an_annotator_adds_no_support_no_backbone_and_no_prediction():
    base = [_prediction("FunBGCeX", "c", "g3", "g6", core=["g4"])]
    with_annotator = [*base, _prediction("CoreFinder", "cf", "g1", "g12", core=["g1", "g2"])]
    assert _core(with_annotator).bases == _core(base).bases


def test_the_result_does_not_depend_on_the_order_of_the_predictions():
    predictions = [
        _prediction("antiSMASH_8", "r", "g1", "g12", core=["g5", "g9"], cassis_boundary_evidence=[
            _island("g9", "g8", "g11", "r", kept=True, abundance=[4]), _island("g5", "g4", "g6", "r", kept=True, abundance=[9])]),
        _prediction("FunBGCeX", "c1", "g2", "g7", core=["g5"]), _prediction("FunBGCeX", "c2", "g3", "g6"),
        _prediction("f-BGM", "b", "g4", "g9", core=["g9"]), _cassis_pl("g9", "g8", "g12", [{"first_gene": "g9", "last_gene": "g10"}]),
    ]
    reference = _core(predictions)
    rng = random.Random(443)
    for _ in range(20):
        shuffled = predictions[:]
        rng.shuffle(shuffled)
        again = _core(shuffled)
        assert again.bases == reference.bases and again.core == reference.core


def test_the_core_is_always_inside_the_envelope_and_in_coordinate_order():
    predictions = [_prediction("FunBGCeX", "c", "g3", "g6", core=["g4"]), _prediction("f-BGM", "b", "g8", "g9", core=["g9"])]
    genes = _genes(predictions, ["g3", "g4", "g5", "g6", "g7", "g8", "g9"])
    result = compute_core_extent(list(reversed(genes)), predictions, contig_length=CONTIG_LENGTH)  # the genes arrive unordered
    seen = [tag for run in result.core.runs for tag in run.genes]
    assert seen == sorted(seen, key=lambda t: int(t[1:])) and set(seen) <= {g.locus_tag for g in genes}


# ------------------------------------------------------------------------------
# The contract: the models, the validators, the old report
# ------------------------------------------------------------------------------


def test_in_core_and_core_basis_are_recorded_together_and_agree():
    GeneSupport()  # not recorded: both null
    GeneSupport(in_core=True, core_basis=["backbone_gene"])
    GeneSupport(in_core=False, core_basis=[])
    for kwargs in ({"in_core": True}, {"core_basis": []}, {"in_core": True, "core_basis": []}, {"in_core": False, "core_basis": ["gap_bridge"]}):
        with pytest.raises(ValidationError):
            GeneSupport(**kwargs)
    with pytest.raises(ValidationError):
        GeneSupport(in_core=True, core_basis=["because I said so"])


def test_a_core_validates_its_status_runs_and_count():
    run = CoreRun(start=1, end=10, genes=["a", "b"])
    CoreExtent(rule_version="1", status="defined", start=1, end=10, gene_count=2, runs=[run])
    CoreExtent(rule_version="1", status="empty", reason="no gene qualifies")
    for kwargs in (
        {"status": "defined"},  # a defined core has runs and an extent
        {"status": "defined", "start": 1, "end": 10, "gene_count": 3, "runs": [run]},  # the count is the genes of the runs
        {"status": "empty"},  # an empty core says why
        {"status": "empty", "reason": "r", "runs": [run]},
        {"status": "empty", "reason": "r", "gene_count": 2},
    ):
        with pytest.raises(ValidationError):
            CoreExtent(rule_version="1", **kwargs)
    with pytest.raises(ValidationError):
        CoreRun(start=1, end=10, genes=[])


def test_apply_writes_both_fields_on_every_gene_including_one_with_no_support_record():
    genes = [GeneFeature(locus_tag="a", start=1, end=9, strand=1), GeneFeature(locus_tag="b", start=20, end=29, strand=1, detector_support=GeneSupport())]
    apply_core_to_genes(genes, {"a": ("backbone_gene",), "b": ()})
    assert (genes[0].detector_support.in_core, genes[0].detector_support.core_basis) == (True, ["backbone_gene"])
    assert (genes[1].detector_support.in_core, genes[1].detector_support.core_basis) == (False, [])
    assert genes[0].detector_support.support_types == []  # a gene no detector predicts: the same words as part (a)


# ------------------------------------------------------------------------------
# The merge: the envelope as an extent, the core, every gene
# ------------------------------------------------------------------------------


def _record(length: int = CONTIG_LENGTH, first_start: int | None = None) -> SeqRecord:
    record = SeqRecord(Seq("A" * length), id=SCAFFOLD, annotations={"molecule_type": "DNA"})
    for tag, (start, end) in GENES.items():
        if first_start is not None and tag == "g1":
            start = first_start
        record.features.append(SeqFeature(FeatureLocation(start - 1, end, strand=1), type="CDS", qualifiers={"locus_tag": [tag]}))
    return record


def _merge(predictions: list[RawBGC], captains: Sequence[StarfishCaptain] | None = None, **record: Any) -> ConsolidatedBGC:
    bgcs = ConsensusMerger().merge(predictions, assembly_record={SCAFFOLD: _record(**record)}, captains=captains)
    assert len(bgcs) == 1
    return bgcs[0]


def _merge_predictions() -> list[RawBGC]:
    return [
        _prediction("antiSMASH_8", "region1", "g2", "g10", core=["g5"]),
        _prediction("FunBGCeX", "BGC1", "g3", "g7"),
        _prediction("f-BGM", "BGC_1", "g4", "g6", core=["g5"]),
    ]


def test_the_merge_writes_the_envelope_the_core_and_every_genes_place_in_it():
    bgc = _merge(_merge_predictions())
    assert (bgc.max_start, bgc.max_end) == _span("g2", "g10")  # the envelope is unchanged: today's union
    assert bgc.envelope is not None and (bgc.envelope.start, bgc.envelope.end, bgc.envelope.gene_count) == (*_span("g2", "g10"), 9)
    assert bgc.envelope.contig_edge is False  # inside a 14,000 bp contig, touching neither end
    core = bgc.core
    assert core is not None and core.status == "defined" and core.rule_version == core_rule_version()
    # g3-g7: antiSMASH + FunBGCeX (two types); g4-g6 add f-BGM; g8-g10 are antiSMASH alone
    assert [tag for run in core.runs for tag in run.genes] == ["g3", "g4", "g5", "g6", "g7"]
    assert (core.start, core.end, core.gene_count) == (*_span("g3", "g7"), 5)
    flags = {g.locus_tag: g.detector_support for g in bgc.genes}
    assert all(s.in_core is not None and s.core_basis is not None for s in flags.values())  # recorded on every gene
    assert [t for t, s in flags.items() if s.in_core] == ["g3", "g4", "g5", "g6", "g7"]
    assert flags["g5"].core_basis == ["detector_types", "funbgcex_prediction", "backbone_gene"] and flags["g9"].core_basis == []


def test_the_merge_gives_the_envelope_the_contig_edge_of_the_assembly():
    at_start = _merge(_merge_predictions(), first_start=1)  # g1 now starts at base 1, the antiSMASH region does not hold it
    assert at_start.envelope.contig_edge is False
    ends = [_prediction("FunBGCeX", "c", "g10", "g12", core=["g12"])]
    edge = _merge(ends, length=GENES["g12"][1])
    assert edge.envelope.contig_edge is True and edge.core.contig_edge is True  # both reach the contig's last base
    inside = _merge([_prediction("FunBGCeX", "c", "g10", "g12", core=["g10"])], length=GENES["g12"][1])
    assert inside.core.runs[0].end == GENES["g12"][1] and inside.core.contig_edge is True  # the FunBGCeX cluster holds g12 too
    start_edge = [RawBGC(tool_name="antiSMASH_8", original_id="r", scaffold=SCAFFOLD, start=1, end=3000, raw_class="NRPS")]
    assert _merge(start_edge).envelope.contig_edge is True  # an envelope that starts at base 1


def test_the_merge_flags_the_starfish_captain_genes_of_the_contig_only():
    def captain(gene: str, contig: str) -> StarfishCaptain:
        start, end = GENES[gene]
        return StarfishCaptain(gene_id=gene, contig=contig, start=start, end=end, strand=1, neighbourhood_id="n1",
                               neighbourhood_start=start, neighbourhood_end=end, gene_origin="predicted", captain_family="tyr",
                               method="upstream:starfish@1.1.0")

    captains = [captain("g5", SCAFFOLD), captain("g6", "other")]
    core = _merge(_merge_predictions(), captains=captains).core
    assert core.starship_captain_genes == ["g5"]  # g6 is a gene of another contig's captain: not this BGC's


def test_the_merge_gives_a_bgc_without_support_an_empty_core_with_the_reason_not_the_envelope():
    bgc = _merge([_prediction("antiSMASH_8", "region1", "g2", "g4")])  # one detector, no backbone call, no second type
    assert bgc.core.status == "empty" and bgc.core.reason and bgc.core.runs == []
    assert bgc.envelope.gene_count == 3 and all(g.detector_support.in_core is False for g in bgc.genes)


def test_the_envelope_and_every_older_field_are_what_part_a_wrote(monkeypatch: pytest.MonkeyPatch):
    bgc = _merge(_merge_predictions())
    monkeypatch.setattr("funsuite_bgc_np.consolidation.merger.compute_core_extent",
                        lambda genes, predictions, **kw: core_extent.CoreResult(
                            CoreExtent(rule_version="x", status="empty", reason="off"), {}))
    off = _merge(_merge_predictions())
    keep = lambda b: {k: v for k, v in b.model_dump().items() if k not in {"core", "genes", "tier_basis"}}  # the tier is read from the core's genes (T443 d)
    assert keep(bgc) == keep(off)
    gene = lambda b: [{k: v for k, v in g.model_dump().items() if k != "detector_support"} for g in b.genes]
    assert gene(bgc) == gene(off)  # the genes differ by their detector_support alone


def test_a_report_written_before_part_b_loads_and_says_not_recorded():
    bgc = ConsolidatedBGC.model_validate(
        {"consolidated_id": "BGC_001", "scaffold": SCAFFOLD, "consensus_class": "NRPS", "consensus_tier": "Low", "max_start": 1,
         "max_end": 9, "mobilome": {},
         "genes": [{"locus_tag": "g1", "start": 1, "end": 9, "strand": 1,
                    "detector_support": {"method": "funsuite-heuristic:gene-detector-support", "support_types": ["rule_hmm"],
                                        "tier_types": ["rule_hmm"], "detectors": []}}]}
    )
    assert bgc.core is None and bgc.envelope is None  # not recorded, never inferred from the genes
    assert bgc.genes[0].detector_support.in_core is None and bgc.genes[0].detector_support.core_basis is None
    # a step asked for the core reads the whole BGC and says why (never a core inferred from the genes)
    view = gene_scope_view(bgc, "core")
    assert (view.requested, view.used, view.loci, view.reason) == ("core", "envelope", None, SCOPE_NO_CORE_RECORDED)


def test_the_core_round_trips_through_the_report_json():
    bgc = _merge(_merge_predictions())
    report = ConsolidatedSampleReport(sample_id="s", created_at="2026-10-28", bgcs=[bgc])
    raw = json.loads(report.model_dump_json())
    again = ConsolidatedSampleReport.model_validate(raw)
    assert again.model_dump(mode="json") == raw and again.bgcs[0].core == bgc.core and again.bgcs[0].envelope == bgc.envelope


# ------------------------------------------------------------------------------
# What a step reads
# ------------------------------------------------------------------------------


def test_a_step_reads_the_core_the_envelope_or_the_envelope_with_the_reason_where_no_core_is_recorded():
    bgc = _merge(_merge_predictions())
    assert DEFAULT_GENE_SCOPE == "core"  # decision 56: the steps after BGC Mining read the core unless asked otherwise
    core = gene_scope_view(bgc, "core")
    assert (core.requested, core.used, core.reason) == ("core", "core", None)
    assert core.loci == frozenset({"g3", "g4", "g5", "g6", "g7"}) == gene_scope_loci(bgc, "core")
    whole = gene_scope_view(bgc, "envelope")
    assert (whole.requested, whole.used, whole.loci, whole.reason) == ("envelope", "envelope", None, None)
    with pytest.raises(ValueError, match="gene scope"):
        gene_scope_view(bgc, "extent")  # type: ignore[arg-type]


def test_an_empty_core_is_read_as_empty_not_widened_to_the_envelope():
    bgc = _merge([_prediction("antiSMASH_8", "region1", "g2", "g4")])
    view = gene_scope_view(bgc, "core")
    assert (view.used, view.loci, view.reason) == ("core", frozenset(), None)  # no core gene: the step finds no core protein


# ------------------------------------------------------------------------------
# The TSV: six columns after the captain's, before the annotation's, only where a core is recorded
# ------------------------------------------------------------------------------


def _tsv(report: ConsolidatedSampleReport, tmp_path: Path) -> list[list[str]]:
    target = tmp_path / "out.tsv"
    write_consolidated_tsv(report, target)
    return list(csv.reader(io.StringIO(target.read_text(encoding="utf-8")), delimiter="\t"))


def test_the_tsv_adds_the_core_columns_after_the_captains_and_only_for_a_report_that_records_a_core(tmp_path: Path):
    bgc = _merge(_merge_predictions())
    report = ConsolidatedSampleReport(sample_id="s", created_at="x", bgcs=[bgc])
    [header, row] = _tsv(report, tmp_path)
    assert header[-len(CORE_EXPORT_FIELDS) - len(TIER_EXPORT_FIELDS) : -len(TIER_EXPORT_FIELDS)] == list(CORE_EXPORT_FIELDS)
    assert header[-len(TIER_EXPORT_FIELDS):] == list(TIER_EXPORT_FIELDS)  # the evidence tier's two follow the core's (T443 d)
    cells = dict(zip(header, row, strict=True))
    assert (cells["core_status"], cells["core_start"], cells["core_end"], cells["core_gene_count"], cells["core_runs"]) == (
        "defined", str(_span("g3", "g7")[0]), str(_span("g3", "g7")[1]), "5", "1")
    assert cells["core_rule_version"] == core_rule_version()
    old = bgc.model_copy(update={"core": None, "tier_basis": None, "tier_rule_version": None})
    [old_header, old_row] = _tsv(ConsolidatedSampleReport(sample_id="s", created_at="x", bgcs=[old]), tmp_path)
    assert old_header == header[: -len(CORE_EXPORT_FIELDS) - len(TIER_EXPORT_FIELDS)] and len(old_row) == len(old_header)  # the bytes of before


def test_the_annotated_tsv_is_still_the_consolidated_one_with_the_summarys_columns_appended(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from funsuite_bgc_np.consolidation.models import BGC_ANNOTATION_EXPORT_FIELDS

    report = ConsolidatedSampleReport(sample_id="s", created_at="x", bgcs=[_merge(_merge_predictions())])
    [plain, _] = _tsv(report, tmp_path)
    monkeypatch.setattr("funsuite_bgc_np.consolidation.etl.report_has_annotation", lambda r: True)
    [annotated, _] = _tsv(report, tmp_path)
    # the core's six stay before BGC Annotate's columns, so the annotated header starts with the consolidated one
    assert annotated == [*plain, *BGC_ANNOTATION_EXPORT_FIELDS]
    assert plain[-len(CORE_EXPORT_FIELDS) - len(TIER_EXPORT_FIELDS) : -len(TIER_EXPORT_FIELDS)] == list(CORE_EXPORT_FIELDS)


def test_an_empty_core_exports_its_status_and_a_bgc_with_no_record_exports_nothing():
    empty = _merge([_prediction("antiSMASH_8", "region1", "g2", "g4")]).core
    assert core_export_facts(empty) == {"core_status": "empty", "core_rule_version": core_rule_version()}
    assert core_export_facts(None) == {}


def test_mobilome_context_is_untouched_by_the_core():
    assert MobilomeContext().model_dump() == {"nearest_captain": None, "captains": None}
