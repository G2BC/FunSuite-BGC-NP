"""T443 part (c): splitting a consensus BGC that holds more than one independent core anchor.

The rule (``consolidation/split.py``; board decisions 56 and 57) is a FunSuite heuristic over the tools' own predictions and
antiSMASH's own protoclusters: an anchor is a core gene of a scaffold-forming class; two anchors are one BGC when one antiSMASH
protocluster, one hybrid candidate cluster of antiSMASH's or one curated entry of its KnownClusterBlast holds both (a FunBGCeX
cluster, an f-BGM prediction, a CASSIS prediction or an icsBGC locus that holds both does not keep them together, by default);
otherwise the BGC is cut between them. The cases are synthetic: twenty genes of 800 bp, 200 bp apart (``g1`` 1000-1799 ...
``g20`` 20000-20799) on a contig of 22,000 bp. The measurement on the real Af293 and Rickiella runs is in
``docs/remediation/tasks/T443-...md``.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord
from pydantic import ValidationError

from funsuite_bgc_np.consolidation import split
from funsuite_bgc_np.consolidation.detector_support import compute_gene_support
from funsuite_bgc_np.consolidation.merger import ConsensusMerger
from funsuite_bgc_np.consolidation.models import (
    AntismashCandidate,
    AntismashDonor,
    AntismashProtocluster,
    AntismashStructure,
    BgcAnchor,
    CassisBoundaryEvidence,
    ConsolidatedBGC,
    FunbgcsSimilarBgc,
    GeneFeature,
    SplitRuleMetadata,
)
from funsuite_bgc_np.consolidation.parsers.antismash import area_structure
from funsuite_bgc_np.consolidation.parsers.base import RawBGC
from funsuite_bgc_np.consolidation.ontology import CANONICAL_CLASSES, standardize_product_class
from funsuite_bgc_np.consolidation.split import (
    ANCHOR_CLASS_LABELS,
    PART_CLASS_METHOD,
    PART_CLASS_RULE_VERSION,
    SPLIT_RULE_VERSION,
    SplitParameters,
    find_anchors,
    holds_anchor,
    part_class,
    part_ids,
    part_letters,
    plan_split,
    split_rule_metadata,
    split_rule_version,
)
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS
from funsuite_bgc_np.routing_mapping import CLASSES

# Every test pins the FunSuite heuristic funsuite-heuristic:split-independent-anchors (the split rule, T443 c)
pytestmark = pytest.mark.heuristic

SCAFFOLD = "chr1"
GENES = {f"g{i}": (1000 * i, 1000 * i + 799) for i in range(1, 21)}
ANTISMASH = "antiSMASH_8"


def _span(first: str, last: str) -> tuple[int, int]:
    return GENES[first][0], GENES[last][1]


def _pc(index: int, product: str, core: tuple[str, str], *, region: str = "region001", pad: int = 3000) -> AntismashProtocluster:
    """A protocluster whose core runs from gene ``core[0]`` to gene ``core[1]`` and whose neighbourhood is ``pad`` bp wider."""
    start, end = _span(*core)
    return AntismashProtocluster(
        region=region, index=index, product=product, category=product, start=max(1, start - pad), end=end + pad, core_start=start, core_end=end
    )


def _candidate(kind: str, members: Sequence[int], *, region: str = "region001") -> AntismashCandidate:
    return AntismashCandidate(region=region, kind=kind, protoclusters=list(members), start=1, end=21_000)


def _donor(accession: str, genes: Sequence[str], *, region: str = "region001") -> AntismashDonor:
    return AntismashDonor(region=region, accession=accession, description=f"entry {accession}", similarity=100.0, genes=list(genes), data_version="4.0")


def _antismash(
    protoclusters: Sequence[AntismashProtocluster] = (),
    candidates: Sequence[AntismashCandidate] = (),
    donors: Sequence[AntismashDonor] = (),
    *,
    core: Sequence[str] = (),
    first: str = "g1",
    last: str = "g20",
    structure: bool = True,
    cassis: Sequence[CassisBoundaryEvidence] = (),
) -> RawBGC:
    start, end = _span(first, last)
    return RawBGC(
        tool_name=ANTISMASH, original_id="region001", scaffold=SCAFFOLD, start=start, end=end, raw_class="NRPS, T1PKS", core_genes=list(core),
        all_genes=[g for g, (s, e) in GENES.items() if start <= s and e <= end], cassis_boundary_evidence=list(cassis),
        antismash_structure=AntismashStructure(protoclusters=list(protoclusters), candidates=list(candidates), donors=list(donors)) if structure else None,
    )


def _funbgcex(first: str, last: str, labels: dict[str, list[str]], original_id: str = "BGC1") -> RawBGC:
    start, end = _span(first, last)
    return RawBGC(
        tool_name="FunBGCeX", original_id=original_id, scaffold=SCAFFOLD, start=start, end=end, raw_class=", ".join(x for v in labels.values() for x in v),
        core_genes=list(labels), metadata={"core_labels": labels},
    )


def _fbgm(first: str, last: str, labels: dict[str, list[str]], original_id: str = "BGC_1") -> RawBGC:
    start, end = _span(first, last)
    return RawBGC(
        tool_name="f-BGM", original_id=original_id, scaffold=SCAFFOLD, start=start, end=end, raw_class="PKS", core_genes=list(labels),
        metadata={"putative_core_enzyme": labels},
    )


def _icsbgc(first: str, last: str, anchor: str, original_id: str = "ics_cluster_01") -> RawBGC:
    start, end = _span(first, last)
    return RawBGC(tool_name="icsbgc", original_id=original_id, scaffold=SCAFFOLD, start=start, end=end, raw_class="Isocyanide", core_genes=[anchor])


def _genes(predictions: Sequence[RawBGC]) -> list[GeneFeature]:
    return [
        GeneFeature(locus_tag=name, start=s, end=e, strand=1, detector_support=compute_gene_support(name, s, e, predictions))
        for name, (s, e) in GENES.items()
    ]


def _plan(predictions: Sequence[RawBGC], parameters: SplitParameters | None = None):
    return plan_split(_genes(predictions), predictions, bgc_id="BGC_001_chr1", parameters=parameters)


def _part_genes(plan: split.SplitPlan) -> list[list[str]]:
    ordered = [f"g{i}" for i in range(1, 21)]
    return [ordered[first : last + 1] for first, last in plan.parts]


def _two_protoclusters(*, nrps: str = "g4", pks: str = "g14") -> list[RawBGC]:
    """An NRPS anchor and a PKS anchor in two protoclusters of one region: the textbook split."""
    return [
        _antismash(
            [_pc(0, "NRPS", (nrps, nrps)), _pc(1, "T1PKS", (pks, pks))],
            [_candidate("neighbouring", [0, 1]), _candidate("single", [0]), _candidate("single", [1])],
            core=[nrps, pks],
        )
    ]


# ------------------------------------------------------------------------------
# The numbers and the version
# ------------------------------------------------------------------------------


def test_the_constants_are_provisional_fixed_and_in_the_defaults_table():
    assert TOOL_DEFAULTS["split_rule"] == {
        "min_anchor_gene_distance": 2, "hybrid_candidate_kinds": ["chemical_hybrid", "interleaved"], "prevented_by_types": [],
    }  # lists, so a copy in a job's record equals what JSON gives back
    assert "split_rule" in FIXED_SECTIONS  # no flag and no config key: a run cannot vary them, the PI edits them here
    assert SplitParameters.from_defaults() == SplitParameters(2, ("chemical_hybrid", "interleaved"), ())


def test_the_version_is_the_rule_and_every_number_so_a_revised_number_is_a_revised_version():
    assert split_rule_version() == f"{SPLIT_RULE_VERSION}:d2:hchemical_hybrid+interleaved:p-"
    versions = {
        split_rule_version(SplitParameters(d, kinds, prevented))
        for d in (1, 2, 3)
        for kinds in (("chemical_hybrid",), ("chemical_hybrid", "interleaved"), ())
        for prevented in ((), ("learned",), ("learned", "promoter"))
    }
    assert len(versions) == 3 * 3 * 3  # nothing is left out of the version


@pytest.mark.parametrize(
    "bad",
    [
        {"min_anchor_gene_distance": 0}, {"min_anchor_gene_distance": True}, {"min_anchor_gene_distance": 1.5},
        {"hybrid_candidate_kinds": ("hybrid",)}, {"prevented_by_types": ("fungal",)},
    ],
)
def test_a_wrong_number_is_refused_before_it_can_reach_a_report(bad: dict[str, Any]):
    arguments: dict[str, Any] = {"min_anchor_gene_distance": 2, "hybrid_candidate_kinds": ("chemical_hybrid",), "prevented_by_types": ()}
    arguments.update(bad)
    with pytest.raises(ValueError):
        SplitParameters(**arguments)


# ------------------------------------------------------------------------------
# Anchors
# ------------------------------------------------------------------------------


def test_an_anchor_is_a_core_gene_of_a_scaffold_forming_class_read_from_the_detectors_labels():
    predictions = [
        _funbgcex("g2", "g12", {"g3": ["NRPS"], "g6": ["PT (UbiA)"], "g9": ["TC (UbiA)"]}),
        _fbgm("g10", "g14", {"g11": ["PKS"]}),
        _icsbgc("g15", "g17", "g16"),
    ]
    anchors, notes = find_anchors(_genes(predictions), predictions)
    assert [(a.locus_tag, a.classes, a.basis) for a in anchors] == [
        ("g3", ["NRPS_MODULAR"], "scaffold"),
        ("g9", ["TERPENE_SYNTHASE"], "scaffold"),  # g6 is a tailoring prenyltransferase: never an anchor
        ("g11", ["PKS_T1_UNRESOLVED"], "scaffold"),
        ("g16", ["ICS"], "scaffold"),
    ]
    assert notes == [] and anchors[0].detectors == ["FunBGCeX"] and anchors[3].detectors == ["icsbgc"]


def test_a_dmats_is_an_anchor_only_when_no_core_gene_forms_a_scaffold():
    only_dmats = [_funbgcex("g2", "g12", {"g3": ["PT (DMATS)"], "g9": ["PT (DMATS)"]})]
    assert [(a.locus_tag, a.basis) for a in find_anchors(_genes(only_dmats), only_dmats)[0]] == [("g3", "sole_core"), ("g9", "sole_core")]
    with_scaffold = [_funbgcex("g2", "g12", {"g3": ["PT (DMATS)"], "g9": ["NRPS"]})]
    assert [(a.locus_tag, a.basis) for a in find_anchors(_genes(with_scaffold), with_scaffold)[0]] == [("g9", "scaffold")]


def test_a_label_the_approved_mapping_does_not_have_gives_no_class_and_a_note_never_a_guess():
    predictions = [_funbgcex("g2", "g8", {"g3": ["NRPS"], "g6": ["mystery synthase"]})]
    anchors, notes = find_anchors(_genes(predictions), predictions)
    assert [a.locus_tag for a in anchors] == ["g3"]
    assert any("mystery synthase" in note for note in notes)


def test_antismash_gives_a_core_gene_the_class_of_the_protocluster_whose_core_holds_it():
    predictions = [
        _antismash([_pc(0, "T1PKS", ("g4", "g6")), _pc(1, "indole", ("g12", "g12"))], core=["g5", "g12"]),
    ]
    anchors, _ = find_anchors(_genes(predictions), predictions)
    assert [(a.locus_tag, a.classes) for a in anchors] == [("g5", ["PKS_T1_UNRESOLVED"])]  # g12 is a DMATS: not an anchor beside a PKS
    assert [(p.region, p.index, p.product) for p in anchors[0].protoclusters] == [("region001", 0, "T1PKS")]


def test_an_anchor_records_the_hybrid_candidates_and_curated_entries_that_hold_it():
    predictions = [
        _antismash(
            [_pc(0, "NRPS", ("g5", "g5")), _pc(1, "T1PKS", ("g5", "g5"))],
            [_candidate("chemical_hybrid", [0, 1]), _candidate("neighbouring", [0, 1])],
            [_donor("BGC0000001", ["g5", "g6"]), _donor("BGC0000002", ["g9"])],
            core=["g5"],
        )
    ]
    (anchor,), _ = find_anchors(_genes(predictions), predictions)
    assert sorted(anchor.classes) == ["NRPS_MODULAR", "PKS_T1_UNRESOLVED"]
    assert [c.kind for c in anchor.candidates] == ["chemical_hybrid"]  # a neighbouring candidate is not "one hybrid rule"
    assert [d.accession for d in anchor.donors] == ["BGC0000001"] and anchor.donors[0].similarity == 100.0


# ------------------------------------------------------------------------------
# What joins two anchors, and the cut
# ------------------------------------------------------------------------------


def test_two_anchors_in_two_protoclusters_a_gene_gap_apart_are_split_at_the_midpoint_between_the_anchor_genes():
    plan = _plan(_two_protoclusters())
    assert plan.is_split and plan.parts == [(0, 8), (9, 19)]
    decision = plan.decision
    assert decision is not None and decision.groups == [["g4"], ["g14"]] and decision.joins == [] and decision.reason is None
    (cut,) = decision.cuts
    # midpoint of g4's end (4799) and g14's start (14000): 9399; g9 (9000-9799, midpoint 9399) goes left, g10 right
    assert (cut.cut_bp, cut.index_distance, cut.intervening_genes, cut.left_gene, cut.right_gene) == (9399, 10, 9, "g9", "g10")
    assert _part_genes(plan)[0][-1] == "g9" and _part_genes(plan)[1][0] == "g10"


def test_a_gene_between_two_anchors_goes_to_the_side_of_its_own_midpoint():
    for anchor_right, expected_first_right in (("g8", "g7"), ("g9", "g7"), ("g10", "g8")):
        predictions = _two_protoclusters(nrps="g4", pks=anchor_right)
        plan = _plan(predictions)
        left, right = _part_genes(plan)
        midpoint = (GENES["g4"][1] + GENES[anchor_right][0]) // 2
        assert all((GENES[g][0] + GENES[g][1]) // 2 <= midpoint for g in left[left.index("g4") :])
        assert all((GENES[g][0] + GENES[g][1]) // 2 > midpoint for g in right[: right.index(anchor_right)])
        assert right[0] == expected_first_right


def test_two_anchors_in_one_protocluster_are_one_bgc():
    predictions = [_antismash([_pc(0, "NRPS", ("g4", "g14"))], [_candidate("single", [0])], core=["g4", "g14"])]
    plan = _plan(predictions)
    assert not plan.is_split and plan.parts == [(0, 19)]
    assert plan.decision is not None and [(j.anchors, j.basis) for j in plan.decision.joins] == [(["g4", "g14"], "protocluster")]
    assert plan.decision.parts == [] and plan.decision.reason == "every anchor is in one antiSMASH protocluster"


@pytest.mark.parametrize(
    ("kind", "joined"),
    [("chemical_hybrid", True), ("interleaved", True), ("neighbouring", False), ("single", False)],
)
def test_one_hybrid_candidate_cluster_of_antismash_holds_its_anchors_together_a_neighbouring_one_does_not(kind: str, joined: bool):
    predictions = [
        _antismash([_pc(0, "NRPS", ("g4", "g4")), _pc(1, "T1PKS", ("g14", "g14"))], [_candidate(kind, [0, 1])], core=["g4", "g14"])
    ]
    plan = _plan(predictions)
    assert plan.is_split is (not joined)
    if joined:
        assert plan.decision is not None and plan.decision.joins[0].basis == "hybrid_candidate"


def test_the_hybrid_kinds_are_a_number_the_pi_can_revise():
    predictions = [
        _antismash([_pc(0, "NRPS", ("g4", "g4")), _pc(1, "T1PKS", ("g14", "g14"))], [_candidate("interleaved", [0, 1])], core=["g4", "g14"])
    ]
    assert _plan(predictions, SplitParameters(2, ("chemical_hybrid",), ())).is_split  # interleaved no longer counts
    assert not _plan(predictions, SplitParameters(2, ("chemical_hybrid", "interleaved"), ())).is_split


def test_a_curated_entry_that_holds_both_anchors_makes_them_one_bgc_an_entry_that_holds_one_does_not():
    base = [_pc(0, "T1PKS", ("g4", "g4")), _pc(1, "terpene", ("g14", "g14"))]
    both = [_antismash(base, donors=[_donor("BGC0001067", ["g4", "g5", "g14"])], core=["g4", "g14"])]
    plan = _plan(both)
    assert not plan.is_split and plan.decision is not None
    assert (plan.decision.joins[0].basis, plan.decision.joins[0].detail) == ("donor", "BGC0001067 (entry BGC0001067)")
    one_each = [_antismash(base, donors=[_donor("BGC1", ["g4"]), _donor("BGC2", ["g14"])], core=["g4", "g14"])]
    assert _plan(one_each).is_split
    # the same accession in two regions' searches is two entries: each holds one anchor
    two_regions = [_antismash(base, donors=[_donor("BGC1", ["g4"]), _donor("BGC1", ["g14"], region="region009")], core=["g4", "g14"])]
    assert _plan(two_regions).is_split


def test_anchors_fewer_genes_apart_than_the_distance_are_one_bgc_the_gap_is_counted_from_anchor_to_anchor():
    # g8 and g10: one gene (g9) between them, an index distance of 2: split (decision 57: fumagillin / pseurotin are 8G00520 / 8G00540)
    assert _plan(_two_protoclusters(nrps="g8", pks="g10")).is_split
    adjacent = _plan(_two_protoclusters(nrps="g8", pks="g9"))
    assert not adjacent.is_split and adjacent.decision is not None and adjacent.decision.joins[0].basis == "adjacent"
    # read as two genes between them, the same pair is one BGC
    assert not _plan(_two_protoclusters(nrps="g8", pks="g10"), SplitParameters(3, ("chemical_hybrid", "interleaved"), ())).is_split


def test_without_an_antismash_protocluster_nothing_splits():
    predictions = [_funbgcex("g2", "g18", {"g4": ["NRPS"], "g14": ["HR-PKS"]})]
    plan = _plan(predictions)
    assert not plan.is_split and plan.decision is not None and plan.decision.joins[0].basis == "no_antismash_protocluster"
    unreadable = [_antismash(core=["g4", "g14"], structure=False), _funbgcex("g2", "g18", {"g4": ["NRPS"], "g14": ["HR-PKS"]})]
    assert not _plan(unreadable).is_split  # a region read without its JSON has no protoclusters: no candidate split point


def test_an_anchor_that_antismash_places_in_no_protocluster_is_independent_of_one_it_places():
    predictions = [_antismash([_pc(0, "NRPS", ("g4", "g4"))], core=["g4"]), _icsbgc("g12", "g16", "g14")]
    plan = _plan(predictions)
    assert plan.is_split and plan.decision is not None and plan.decision.groups == [["g4"], ["g14"]]


def test_groups_whose_gene_ranges_interleave_cannot_be_cut_and_are_one_bgc():
    # protocluster 0 holds g3 and g15, protocluster 1 holds g9 between them
    predictions = [
        _antismash([_pc(0, "NRPS", ("g3", "g15")), _pc(1, "T1PKS", ("g9", "g9"))], core=["g3", "g9", "g15"]),
    ]
    # g9 also lies in protocluster 0's core range, so it joins by protocluster; make it interleave without sharing one
    predictions = [_antismash([_pc(0, "NRPS", ("g3", "g3")), _pc(1, "NRPS", ("g15", "g15")), _pc(2, "T1PKS", ("g9", "g9"))],
                              [_candidate("chemical_hybrid", [0, 1])], core=["g3", "g9", "g15"])]
    plan = _plan(predictions)
    assert not plan.is_split and plan.decision is not None
    assert {j.basis for j in plan.decision.joins} == {"hybrid_candidate", "interleaved"}


def test_three_independent_groups_make_three_parts_in_coordinate_order():
    predictions = [
        _antismash(
            [_pc(0, "NRPS", ("g3", "g3")), _pc(1, "T1PKS", ("g10", "g10")), _pc(2, "terpene", ("g17", "g17"))], core=["g3", "g10", "g17"]
        )
    ]
    plan = _plan(predictions)
    assert len(plan.parts) == 3 and plan.parts[0][0] == 0 and plan.parts[-1][1] == 19
    assert all(plan.parts[k][1] + 1 == plan.parts[k + 1][0] for k in range(2))  # the parts tile the genes
    assert plan.decision is not None and len(plan.decision.cuts) == 2 and sum(len(p) for p in _part_genes(plan)) == 20


# ------------------------------------------------------------------------------
# A prediction that holds both anchors (decision 57: it does not keep them together, unless the PI says so)
# ------------------------------------------------------------------------------


def _spanning_predictions() -> dict[str, RawBGC]:
    labels = {"g4": ["NRPS"], "g14": ["HR-PKS"]}
    return {
        "curated_homology": _funbgcex("g2", "g16", labels),
        "learned": _fbgm("g2", "g16", {"g4": ["NRPS"], "g14": ["PKS"]}),
        "anchor": _icsbgc("g2", "g16", "g4"),
        "promoter": RawBGC(tool_name="CASSIS", original_id="g4:g2_to_g16", scaffold=SCAFFOLD, start=_span("g2", "g16")[0], end=_span("g2", "g16")[1],
                           raw_class="CASSIS", core_genes=["g4"], method="upstream:cassis@abc1234",
                           metadata={"anchor": "g4", "predictions": [{"first_gene": "g2", "last_gene": "g16"}]}),
    }


def test_by_default_no_prediction_that_holds_both_anchors_keeps_them_together():
    for kind, prediction in _spanning_predictions().items():
        plan = _plan([*_two_protoclusters(), prediction])
        assert plan.is_split, kind  # FunBGCeX (decision 57), f-BGM, CASSIS and icsBGC alike (measured on Af293)


@pytest.mark.parametrize("kind", ["curated_homology", "learned", "promoter", "anchor"])
def test_a_detector_type_the_pi_lists_keeps_the_anchors_it_holds_together(kind: str):
    prediction = _spanning_predictions()[kind]
    plan = _plan([*_two_protoclusters(), prediction], SplitParameters(2, ("chemical_hybrid", "interleaved"), (kind,)))
    assert not plan.is_split and plan.decision is not None
    assert [j.basis for j in plan.decision.joins] == ["spanning_prediction"]
    other = next(k for k in _spanning_predictions() if k != kind)
    assert _plan([*_two_protoclusters(), _spanning_predictions()[other]], SplitParameters(2, ("chemical_hybrid", "interleaved"), (kind,))).is_split


def test_antismash_kept_cassis_subregion_holds_both_anchors_only_for_the_promoter_type():
    island = CassisBoundaryEvidence(
        anchor="g4", start=_span("g3", "g15")[0], end=_span("g3", "g15")[1], first_gene="g3", last_gene="g15", method="upstream:antismash-cassis@8.0.4",
        source_tool=ANTISMASH, source_id="region001", in_antismash_region=True,
    )
    dropped = island.model_copy(update={"in_antismash_region": False})
    region = _two_protoclusters()[0].model_copy(update={"cassis_boundary_evidence": [island]})
    promoter = SplitParameters(2, ("chemical_hybrid", "interleaved"), ("promoter",))
    assert not _plan([region], promoter).is_split
    assert _plan([region.model_copy(update={"cassis_boundary_evidence": [dropped]})], promoter).is_split  # a dropped subregion is evidence only


# ------------------------------------------------------------------------------
# Ids, order and the pure function
# ------------------------------------------------------------------------------


def test_part_ids_are_letters_in_coordinate_order_and_never_collide_with_a_whole_bgcs_id():
    assert part_letters(3) == ["a", "b", "c"]
    assert part_letters(28)[-3:] == ["z", "aa", "ab"] and len(set(part_letters(700))) == 700
    assert part_ids(50, "NC_007201.1", 2) == ["BGC_050a_NC_007201.1", "BGC_050b_NC_007201.1"]
    assert "BGC_050_NC_007201.1" not in part_ids(50, "NC_007201.1", 30)


def test_the_plan_does_not_depend_on_the_order_of_the_predictions_or_the_genes():
    predictions = [*_two_protoclusters(), _funbgcex("g2", "g16", {"g4": ["NRPS"]}), _fbgm("g8", "g19", {"g14": ["PKS"]})]
    expected = _plan(predictions)
    assert _plan(list(reversed(predictions))).parts == expected.parts
    genes = list(reversed(_genes(predictions)))
    assert plan_split(genes, predictions, bgc_id="BGC_001_chr1").parts == expected.parts
    assert plan_split(genes, predictions, bgc_id="BGC_001_chr1").decision == expected.decision


def test_a_bgc_with_fewer_than_two_anchors_has_no_decision_and_one_part():
    plan = _plan([_antismash([_pc(0, "NRPS", ("g4", "g4"))], core=["g4"])])
    assert plan.parts == [(0, 19)] and plan.decision is None and len(plan.anchors) == 1
    empty = plan_split([], [], bgc_id="BGC_001_chr1")
    assert empty.decision is None and empty.anchors == []


# ------------------------------------------------------------------------------
# The antiSMASH JSON reader
# ------------------------------------------------------------------------------


def test_the_antismash_reader_converts_the_zero_based_json_to_one_based_inclusive_and_keeps_every_donor():
    area = {
        "start": 0, "end": 164248,
        "protoclusters": {
            "0": {"category": "NRPS", "start": 0, "end": 57489, "core_start": 20853, "core_end": 27489, "product": "NRPS", "tool": "rule-based-clusters"},
            "2": {"category": "PKS", "start": 49284, "end": 116887, "core_start": 79284, "core_end": 86887, "product": "T1PKS", "tool": "rule-based-clusters"},
        },
        "candidates": [{"start": 0, "end": 57489, "kind": "single", "protoclusters": [0]}, {"start": 49284, "end": 116887, "kind": "single", "protoclusters": [2]}],
    }
    ranking = [
        [{"accession": "BGC0001067.5", "description": "Fumagillin"}, {"similarity": 100, "pairings": [["input|c1|[0:1]|+|AFUA_8G00370|x", 0, {}], ["input|c1|[0:1]|+|AFUA_8G00380|x", 1, {}]]}],
        [{"accession": "BGC0000001.1", "description": "none paired"}, {"similarity": 3, "pairings": []}],
    ]
    notes: list[str] = []
    structure = area_structure("region001", area, ranking, method="upstream:antiSMASH@8.0.4", data_version="4.0", notes=notes)
    assert notes == [] and structure.method == "upstream:antiSMASH@8.0.4"
    first = structure.protoclusters[0]
    assert (first.index, first.start, first.end, first.core_start, first.core_end) == (0, 1, 57489, 20854, 27489)
    assert [pc.index for pc in structure.protoclusters] == [0, 2]
    assert [(c.kind, c.protoclusters, c.start) for c in structure.candidates] == [("single", [0], 1), ("single", [2], 49285)]
    assert [(d.accession, d.genes, d.similarity, d.data_version) for d in structure.donors] == [("BGC0001067.5", ["AFUA_8G00370", "AFUA_8G00380"], 100.0, "4.0")]


def test_an_antismash_entry_the_reader_cannot_read_is_a_note_never_dropped_silently():
    area = {"protoclusters": {"0": {"product": "NRPS", "start": 0}, "x": "bad", "1": {"product": "T1PKS", "start": 5, "end": 9, "core_start": 5, "core_end": 5}},
            "candidates": [{"kind": "single"}, "bad"]}
    notes: list[str] = []
    structure = area_structure("region002", area, [["bad"]], method=None, data_version=None, notes=notes)
    assert structure.protoclusters == [] and structure.candidates == [] and structure.donors == []
    assert len(notes) == 6 and all(note.startswith("region002:") for note in notes)


# ------------------------------------------------------------------------------
# The merge: ids, parts, spans, the report
# ------------------------------------------------------------------------------


def _record(length: int = 22_000) -> SeqRecord:
    record = SeqRecord(Seq("A" * length), id=SCAFFOLD, annotations={"molecule_type": "DNA"})
    for tag, (start, end) in GENES.items():
        record.features.append(SeqFeature(FeatureLocation(start - 1, end, strand=1), type="CDS", qualifiers={"locus_tag": [tag]}))
    return record


def _merge(predictions: list[RawBGC], **kw: Any) -> tuple[list[ConsolidatedBGC], ConsensusMerger]:
    merger = ConsensusMerger(**kw)
    return merger.merge(predictions, assembly_record={SCAFFOLD: _record()}), merger


def _merge_predictions() -> list[RawBGC]:
    return [
        *_two_protoclusters(),
        _funbgcex("g2", "g17", {"g4": ["NRPS"], "g14": ["HR-PKS"]}),
        _fbgm("g12", "g16", {"g14": ["PKS"]}),
    ]


def test_a_split_component_becomes_parts_with_their_own_genes_extents_predictions_and_the_split_record():
    bgcs, merger = _merge(_merge_predictions())
    assert [b.consolidated_id for b in bgcs] == ["BGC_001a_chr1", "BGC_001b_chr1"]
    left, right = bgcs
    assert {b.split_from for b in bgcs} == {"BGC_001_chr1"} and {b.split_rule_version for b in bgcs} == {split_rule_version()}
    assert [g.locus_tag for g in left.genes] == [f"g{i}" for i in range(1, 10)] and [g.locus_tag for g in right.genes] == [f"g{i}" for i in range(10, 21)]
    # the whole's span: the first part starts where the BGC starts, the last ends where it ends; the cut is between gene hulls
    assert (left.max_start, left.max_end) == (GENES["g1"][0], GENES["g9"][1]) and (right.max_start, right.max_end) == (GENES["g10"][0], GENES["g20"][1])
    assert left.envelope is not None and right.envelope is not None and (left.envelope.gene_count, right.envelope.gene_count) == (9, 11)
    assert [a.locus_tag for a in left.anchors or []] == ["g4"] and [a.locus_tag for a in right.anchors or []] == ["g14"]
    # a prediction goes to every part it overlaps; f-BGM's cluster lies wholly in the right part
    assert [t.tool_name for t in left.tool_predictions] == [ANTISMASH, "FunBGCeX"]
    assert [t.tool_name for t in right.tool_predictions] == [ANTISMASH, "FunBGCeX", "f-BGM"]
    # each part has its own core, computed on its own genes
    assert left.core is not None and right.core is not None
    assert {g for run in left.core.runs for g in run.genes} <= {g.locus_tag for g in left.genes}
    assert {g for run in right.core.runs for g in run.genes} <= {g.locus_tag for g in right.genes}
    (decision,) = merger.split_decisions
    assert decision.bgc == "BGC_001_chr1" and decision.parts == ["BGC_001a_chr1", "BGC_001b_chr1"]
    assert split_rule_metadata([decision]).model_dump(mode="json")["decisions"][0]["parts"] == decision.parts


def test_an_unsplit_component_keeps_the_id_and_every_field_it_had_and_the_others_do_not_move():
    one_anchor = [_antismash([_pc(0, "NRPS", ("g4", "g4"))], core=["g4"])]
    (bgc,), merger = _merge(one_anchor)
    assert bgc.consolidated_id == "BGC_001_chr1" and bgc.split_from is None and bgc.split_rule_version == split_rule_version()
    assert [a.locus_tag for a in bgc.anchors or []] == ["g4"] and merger.split_decisions == []
    # a second component after a split component keeps the id its counter gives it
    far = RawBGC(tool_name="FunBGCeX", original_id="BGC9", scaffold=SCAFFOLD, start=21_500, end=21_900, raw_class="NRPS")
    bgcs, _ = _merge([*_merge_predictions(), far])
    assert [b.consolidated_id for b in bgcs][-1] == "BGC_002_chr1"


def test_the_gene_records_keep_their_support_vector_and_every_gene_is_in_exactly_one_part():
    bgcs, _ = _merge(_merge_predictions())
    tags = [g.locus_tag for b in bgcs for g in b.genes]
    assert tags == [f"g{i}" for i in range(1, 21)]
    assert all(g.detector_support is not None and g.detector_support.in_core is not None for b in bgcs for g in b.genes)


def test_the_report_carries_the_rule_and_the_decisions_and_an_old_report_without_them_loads():
    _, merger = _merge(_merge_predictions())
    metadata = split_rule_metadata(merger.split_decisions).model_dump(mode="json")
    assert metadata["rule_version"] == split_rule_version() and metadata["parameters"]["prevented_by_types"] == []
    SplitRuleMetadata.model_validate(metadata)
    old = ConsolidatedBGC.model_validate(
        {"consolidated_id": "BGC_001_chr1", "scaffold": SCAFFOLD, "consensus_class": "NRPS", "consensus_tier": "Low", "max_start": 1, "max_end": 2,
         "mobilome": {}}
    )
    assert (old.split_from, old.split_rule_version, old.anchors) == (None, None, None)  # "not recorded", never "no anchors"
    with pytest.raises(ValidationError):
        SplitRuleMetadata.model_validate({**metadata, "decisions": [{"bgc": "x"}]})


def test_a_step_that_reads_the_envelope_of_a_part_of_a_split_bgc_is_told_which_genes_are_the_parts_and_a_whole_bgc_is_read_as_before():
    from funsuite_bgc_np.consolidation.core_extent import gene_scope_loci

    bgcs, _ = _merge(_merge_predictions())
    left, right = bgcs
    assert gene_scope_loci(left, "envelope") == frozenset(g.locus_tag for g in left.genes)
    assert gene_scope_loci(right, "envelope") == frozenset(g.locus_tag for g in right.genes)
    assert not gene_scope_loci(left, "envelope") & gene_scope_loci(right, "envelope")  # the parts share a region, not a gene
    (whole,), _ = _merge([_antismash([_pc(0, "NRPS", ("g4", "g4"))], core=["g4"])])
    assert gene_scope_loci(whole, "envelope") is None  # every gene, no restriction: the bytes of an unsplit BGC's record do not move


def test_a_gene_one_detector_calls_a_scaffold_and_another_a_tailoring_core_is_an_anchor():
    predictions = [_funbgcex("g2", "g8", {"g3": ["NRPS"]}), _fbgm("g2", "g8", {"g3": ["PT"]})]
    (anchor,), _ = find_anchors(_genes(predictions), predictions)
    assert anchor.locus_tag == "g3" and anchor.classes == ["NRPS_MODULAR", "PT_TAILORING"] and anchor.detectors == ["FunBGCeX", "f-BGM"]


def test_the_first_part_starts_and_the_last_part_ends_where_the_whole_bgc_does_the_cut_between_them_is_a_gene_hull():
    wide = _two_protoclusters()[0].model_copy(update={"start": 500, "end": 21_500})  # the envelope reaches past the first and last gene
    bgcs, _ = _merge([wide])
    left, right = bgcs
    assert (left.max_start, right.max_end) == (500, 21_500)
    assert (left.max_end, right.max_start) == (GENES["g9"][1], GENES["g10"][0])  # the border between the parts is the genes' own
    assert left.envelope is not None and (left.envelope.start, right.envelope.end) == (500, 21_500)  # type: ignore[union-attr]


# ------------------------------------------------------------------------------
# The BiG-SCAPE reference family and family of a part (T443 c with T451)
# ------------------------------------------------------------------------------

REFERENCE_RUN = {"method": "upstream:big-scape@2.0.3", "mibig_version": "4.0", "cutoff": 0.3}


def _members(record: str, tool: str, *accessions: str, distance: float = 0.2) -> list[dict[str, Any]]:
    return [
        {"accession": a, "family_id": "FAM_00001", "distance": distance, "jaccard": 0.5, "adjacency": 0.5, "dss": 0.5, "via_record": record, "via_tool": tool}
        for a in accessions
    ]


def _with_family(prediction: RawBGC, members: list[dict[str, Any]], gcf: str | None = None) -> RawBGC:
    metadata = {**prediction.metadata, "reference_family": members, "reference_family_run": REFERENCE_RUN}
    if gcf:
        metadata["gcf_id"] = gcf
    return prediction.model_copy(update={"metadata": metadata})


def _family_predictions() -> list[RawBGC]:
    """The split case with BiG-SCAPE's answers: the region's family holds one entry per anchor (and one nobody paired), f-BGM's cluster in
    the left part its own, and antiSMASH's KnownClusterBlast paired MIBiG 1 with g4 and MIBiG 2 with g14."""
    region = _two_protoclusters()[0]
    region = region.model_copy(
        update={"antismash_structure": region.antismash_structure.model_copy(update={"donors": [_donor("BGC0000001.5", ["g4"]), _donor("BGC0000002.3", ["g14"])]})}
    )
    region = _with_family(
        region,
        [*_members("antiSMASH_8_chr1_region001", ANTISMASH, "BGC0000001", "BGC0000002", "BGC0000003")],
        gcf="FAM_00009",
    )
    left_only = _with_family(_fbgm("g3", "g6", {"g4": ["NRPS"]}, "BGC_7"), _members("f-BGM_chr1_BGC_7", "f-BGM", "BGC0000004"), gcf="FAM_00004")
    return [region, left_only]


def test_a_part_gets_the_reference_entries_of_its_own_records_and_of_the_pairings_that_place_a_spanning_one_never_a_copy_of_the_whole():
    left, right = _merge(_family_predictions())[0]
    assert left.reference_family is not None and right.reference_family is not None
    # left: f-BGM's own record (BGC0000004) and the region's entry that antiSMASH paired with g4 (BGC0000001)
    assert {m.accession for m in left.reference_family.references} == {"BGC0000001", "BGC0000004"}
    assert {m.accession for m in right.reference_family.references} == {"BGC0000002"}  # paired with g14 only
    assert left.reference_family.method == "upstream:big-scape@2.0.3" and left.reference_family.cutoff == 0.3
    # BGC0000003 is in the region's family and no pairing places it in a part: left out of both, and said
    assert left.metadata["reference_family_unplaced"] == ["BGC0000003"] and right.metadata["reference_family_unplaced"] == ["BGC0000003"]


def test_a_whole_bgc_keeps_every_entry_of_its_records_as_before():
    region = _family_predictions()[0]
    region = region.model_copy(update={"antismash_structure": AntismashStructure(protoclusters=[_pc(0, "NRPS", ("g4", "g4"))])})
    (bgc,), merger = _merge([region.model_copy(update={"core_genes": ["g4"]})])
    assert bgc.split_from is None and bgc.reference_family is not None
    assert {m.accession for m in bgc.reference_family.references} == {"BGC0000001", "BGC0000002", "BGC0000003"}
    assert "reference_family_unplaced" not in bgc.metadata and "gcf_id_from" not in bgc.metadata


def test_a_part_takes_the_family_of_its_own_record_first_and_says_when_it_is_the_regions():
    left, right = _merge(_family_predictions())[0]
    assert left.gcf_id == "FAM_00004" and "gcf_id_from" not in left.metadata  # f-BGM's cluster lies wholly in the left part
    assert right.gcf_id == "FAM_00009" and right.metadata["gcf_id_from"] == f"{ANTISMASH}:region001"  # only the region, which spans the cut


# ------------------------------------------------------------------------------
# What a part says about itself (T473): its class, its MIBiG hit, its FunBGCs entry, its family
# ------------------------------------------------------------------------------


def _anchor(locus: str, *classes: str) -> BgcAnchor:
    return BgcAnchor(locus_tag=locus, basis="scaffold", classes=list(classes))


def test_every_class_of_the_approved_routing_mapping_has_a_row_and_each_row_reads_as_the_class_it_names():
    assert set(ANCHOR_CLASS_LABELS) == {c.name for c in CLASSES}  # a new routing class needs a row, a retired one loses it
    for name, label in ANCHOR_CLASS_LABELS.items():
        assert label in CANONICAL_CLASSES, name
        assert standardize_product_class(label) == label, name  # the synthesis reads the label as the class itself


@pytest.mark.parametrize(
    ("anchors", "expected", "tie"),
    [
        ([_anchor("g4", "NRPS_MODULAR")], "NRPS", False),
        ([_anchor("g4", "TERPENE_SYNTHASE")], "Terpene", False),
        ([_anchor("g4", "ICS")], "Isocyanide", False),
        ([_anchor("g4", "PKS_NRPS_FUSED")], "Hybrid PKS-NRPS", False),
        # an NRPS and a PKS anchor are the synthesis's hybrid, whatever their order
        ([_anchor("g4", "NRPS_MODULAR"), _anchor("g9", "PKS_HR")], "Hybrid PKS-NRPS", False),
        ([_anchor("g4", "PKS_NR"), _anchor("g9", "NRPS_LIKE")], "Hybrid PKS-NRPS", False),
        # one gene of two PKS classes is one PKS vote, so a terpene synthase beside it is a tie, which the first anchor wins
        ([_anchor("g4", "PKS_HR", "PKS_T1_UNRESOLVED"), _anchor("g9", "TERPENE_SYNTHASE")], "PKS", True),
        ([_anchor("g4", "TERPENE_SYNTHASE"), _anchor("g9", "PKS_HR", "PKS_T1_UNRESOLVED")], "Terpene", True),
        # the most frequent class wins, and then it is no tie
        ([_anchor("g2", "TERPENE_SYNTHASE"), _anchor("g4", "PKS_HR"), _anchor("g9", "PKS_PR")], "PKS", False),
        ([_anchor("g4", "INDOLE_DMATS")], "Alkaloid", False),
        ([_anchor("g4", "CDPS")], "Other", False),
        ([], "Other", False),
    ],
)
def test_a_part_class_is_the_synthesis_of_the_classes_of_its_own_anchors_and_says_when_it_chose_by_order(anchors: list[BgcAnchor], expected: str, tie: bool):
    chosen, basis = part_class(anchors)
    assert (chosen, basis["tie"]) == (expected, tie)
    assert basis["method"] == PART_CLASS_METHOD == "funsuite-heuristic:anchor-classes" and basis["rule_version"] == PART_CLASS_RULE_VERSION
    assert basis["anchors"] == {a.locus_tag: a.classes for a in anchors}
    assert chosen in CANONICAL_CLASSES


def _hit(accession: str, pairs: Sequence[str], *, total: int = 4, score: int = 20, cluster_type: str = "NRPS") -> dict[str, Any]:
    """An antiSMASH KnownClusterBlast ranking entry as ``antismash._kcb_top_hit`` records it: its pairs are ``(query gene, reference gene)``."""
    return {
        "accession": accession, "description": f"entry {accession}", "cluster_type": cluster_type, "similarity": 100, "score": score,
        "blast_score": 100.0, "core_gene_hits": 1, "ref_genes_total": total, "data_version": "5.0rc1 (pre-release)",
        "method": "upstream:antiSMASH@8.0.4",
        "synteny_genes": [{"source_locus": gene, "target_locus": f"{accession}_r{i}"} for i, gene in enumerate(pairs)],
    }


def _region_with_ranking(ranking: Sequence[dict[str, Any]], *, protoclusters: Sequence[AntismashProtocluster] | None = None) -> RawBGC:
    """The textbook split's antiSMASH region with its whole KnownClusterBlast ranking (``ranking[0]`` is rank 1, as the parser sets it)."""
    region = _two_protoclusters()[0] if protoclusters is None else _antismash(protoclusters, core=["g4", "g14"])
    donors = [
        AntismashDonor(region="region001", accession=hit["accession"], description=hit["description"], similarity=100.0,
                       genes=[pair["source_locus"] for pair in hit["synteny_genes"]], data_version="5.0rc1 (pre-release)", hit=hit)
        for hit in ranking
    ]
    return region.model_copy(
        update={"mibig_top_hit": dict(ranking[0]), "antismash_structure": region.antismash_structure.model_copy(update={"donors": donors})}  # type: ignore[union-attr]
    )


RIGHT_HIT = _hit("BGC0000002.5", ["g13", "g14", "g15", "g16"], score=40)  # rank 1: pairs the right part's genes alone
LEFT_HIT = _hit("BGC0000001.5", ["g3", "g4", "g5", "g6"], score=30)  # rank 2: pairs the left part's genes alone
MIXED_HIT = _hit("BGC0000003.5", ["g4", "g15"], score=10)  # rank 3: one pair in each part


def test_a_part_chooses_its_own_mibig_hit_among_the_whole_ranking_of_the_region_never_the_rank_1_hit_of_another_part():
    left, right = _merge([_region_with_ranking([RIGHT_HIT, LEFT_HIT, MIXED_HIT]), _funbgcex("g2", "g17", {"g4": ["NRPS"], "g14": ["HR-PKS"]})])[0]
    assert left.mibig_top_hit is not None and right.mibig_top_hit is not None
    assert (left.mibig_top_hit["accession"], right.mibig_top_hit["accession"]) == ("BGC0000001.5", "BGC0000002.5")
    # each judged by the label rule on the part's own genes: the whole ranking's rank 1 names the right part alone
    assert right.mibig_top_hit["label_eligible"] is True and right.mibig_top_hit["known_cluster"] == "curated_match"
    assert left.mibig_top_hit["label_eligible"] is True and left.mibig_top_hit["known_cluster"] == "curated_match"
    assert left.mibig_top_hit["method"] == "upstream:antiSMASH@8.0.4"  # antiSMASH's own entry, unchanged
    assert left.mibig_top_hit["score"] == 30 and left.mibig_top_hit["similarity"] == 100  # upstream's numbers are not recomputed


def test_a_part_hit_lists_only_the_pairs_on_its_own_genes_and_counts_the_rest():
    left, right = _merge([_region_with_ranking([MIXED_HIT, RIGHT_HIT])])[0]
    left_genes = {g.locus_tag for g in left.genes}
    right_genes = {g.locus_tag for g in right.genes}
    # rank 1 pairs g4 (left) and g15 (right): each part keeps its own pair, the other is counted
    assert [p["source_locus"] for p in left.mibig_top_hit["synteny_genes"]] == ["g4"] and left.mibig_top_hit["pairs_outside_bgc"] == 1  # type: ignore[index]
    assert {p["source_locus"] for p in right.mibig_top_hit["synteny_genes"]} <= right_genes  # type: ignore[index]
    assert all(p["source_locus"] in left_genes for t in left.tool_predictions for h in t.metadata.get("mibig_hits", []) for p in h["synteny_genes"])


def test_a_prediction_evidence_holds_the_ranked_hits_that_paired_a_gene_of_the_part_in_ranking_order():
    left, right = _merge([_region_with_ranking([RIGHT_HIT, LEFT_HIT, MIXED_HIT])])[0]
    accessions = lambda bgc: [h["accession"] for h in bgc.tool_predictions[0].metadata["mibig_hits"]]  # noqa: E731
    assert accessions(left) == ["BGC0000001.5", "BGC0000003.5"] and accessions(right) == ["BGC0000002.5", "BGC0000003.5"]


def test_a_part_whose_ranking_names_none_of_its_genes_has_no_hit_and_no_ranking_in_its_evidence():
    left, right = _merge([_region_with_ranking([RIGHT_HIT])])[0]
    assert left.mibig_top_hit is None and "mibig_hits" not in left.tool_predictions[0].metadata
    assert right.mibig_top_hit is not None and right.mibig_top_hit["accession"] == RIGHT_HIT["accession"]


def test_a_part_with_no_hit_that_may_name_it_keeps_the_best_hit_as_evidence_only():
    weak = _hit("BGC0000004.5", ["g4"], total=8, score=5)  # one pair of eight reference genes: below the one-to-one floor
    left, _right = _merge([_region_with_ranking([weak, RIGHT_HIT])])[0]
    assert left.mibig_top_hit is not None and left.mibig_top_hit["accession"] == "BGC0000004.5"
    assert left.mibig_top_hit["label_eligible"] is False and left.mibig_top_hit["known_cluster"] == "weak_similarity"


def test_a_whole_bgc_keeps_the_rank_1_hit_of_its_prediction_and_every_pair_as_before():
    region = _region_with_ranking([RIGHT_HIT, LEFT_HIT], protoclusters=[_pc(0, "NRPS", ("g4", "g4"))])
    (bgc,), _ = _merge([region])
    assert bgc.split_from is None and bgc.mibig_top_hit is not None and bgc.mibig_top_hit["accession"] == RIGHT_HIT["accession"]
    assert len(bgc.mibig_top_hit["synteny_genes"]) == 4  # nothing cut: a whole BGC lists every pair the tool gave
    assert [h["accession"] for h in bgc.tool_predictions[0].metadata["mibig_hits"]] == [RIGHT_HIT["accession"]]  # rank 1 alone, as before


def test_the_antismash_reader_keeps_every_ranking_entry_as_a_hit_record_with_its_pairs():
    area = {"protoclusters": {}, "candidates": []}
    ranking = [
        [{"accession": "BGC0001067.5", "description": "Fumagillin", "tags": ["a", "b", "c"], "cluster_type": "Polyketide"},
         {"similarity": 100, "hits": 2, "core_gene_hits": 1, "blast_score": 10.0, "synteny_score": 1, "core_bonus": 3,
          "pairings": [["input|c1|[0:1]|+|AFUA_8G00370|x", 0, {"name": "r1"}], ["input|c1|[0:1]|+|AFUA_8G00380|x", 1, {"name": "r2"}]]}],
    ]
    (donor,) = area_structure("region001", area, ranking, method="upstream:antiSMASH@8.0.4", data_version="5.0rc1", notes=[]).donors
    assert donor.hit is not None and donor.hit["accession"] == "BGC0001067.5" and donor.hit["ref_genes_total"] == 3
    assert donor.hit["method"] == "upstream:antiSMASH@8.0.4" and donor.hit["data_version"] == "5.0rc1" and donor.hit["score"] == 2 + 3 + 1 + 1
    assert [p["source_locus"] for p in donor.hit["synteny_genes"]] == ["AFUA_8G00370", "AFUA_8G00380"]
    assert AntismashDonor(region="region001", accession="BGC0000001.1").hit is None  # a donor written before T473 loads as it was


def test_the_parts_of_a_split_component_take_the_class_of_their_own_anchors_and_say_how_it_was_made():
    left, right = _merge(_merge_predictions())[0]
    assert (left.consensus_class, right.consensus_class) == ("NRPS", "PKS")  # the region says "NRPS, T1PKS" for both
    assert left.metadata["class_basis"] == {
        "method": PART_CLASS_METHOD, "rule_version": PART_CLASS_RULE_VERSION, "anchors": {"g4": ["NRPS_MODULAR"]}, "labels": ["NRPS"], "tie": False
    }
    assert right.metadata["class_basis"]["anchors"] == {"g14": ["PKS_HR", "PKS_T1_UNRESOLVED"]} and right.metadata["class_basis"]["labels"] == ["PKS"]


def test_a_whole_bgc_keeps_the_class_of_its_predictions_and_records_no_class_basis():
    (bgc,), _ = _merge([_antismash([_pc(0, "NRPS", ("g4", "g4"))], core=["g4"]), _funbgcex("g2", "g6", {"g4": ["NRPS"]})])
    # antiSMASH's region says "NRPS, T1PKS": a whole BGC's class is the synthesis of its predictions' labels, not of its one NRPS anchor
    assert bgc.split_from is None and bgc.consensus_class == "Hybrid PKS-NRPS" and "class_basis" not in bgc.metadata


def _with_funbgcs(prediction: RawBGC, accession: str, similarity: float) -> RawBGC:
    return prediction.model_copy(update={"funbgcs_similar_bgc": FunbgcsSimilarBgc(accession=accession, description=f"entry {accession}", similarity=similarity)})


def test_a_part_takes_the_funbgcs_entry_of_the_cluster_that_holds_its_anchor_and_says_when_other_parts_share_it():
    both = _with_funbgcs(_funbgcex("g2", "g17", {"g4": ["NRPS"], "g14": ["HR-PKS"]}, "BGC1"), "FBGC00001", 90.0)
    left, right = _merge([*_two_protoclusters(), both])[0]
    assert left.funbgcs_similar_bgc is not None and right.funbgcs_similar_bgc is not None
    assert left.funbgcs_similar_bgc.accession == right.funbgcs_similar_bgc.accession == "FBGC00001"
    assert left.metadata["funbgcs_similar_bgc_from"] == right.metadata["funbgcs_similar_bgc_from"] == "FunBGCeX:BGC1"  # one cluster, two parts

    own = _with_funbgcs(_funbgcex("g12", "g16", {"g14": ["HR-PKS"]}, "BGC2"), "FBGC00002", 50.0)
    left, right = _merge([*_two_protoclusters(), both, own])[0]
    assert right.funbgcs_similar_bgc is not None and right.funbgcs_similar_bgc.accession == "FBGC00001"  # the higher similarity
    assert "funbgcs_similar_bgc_from" in right.metadata and left.funbgcs_similar_bgc is not None and left.funbgcs_similar_bgc.accession == "FBGC00001"

    left, right = _merge([*_two_protoclusters(), own])[0]
    assert left.funbgcs_similar_bgc is None  # the cluster holds no anchor of the left part
    assert right.funbgcs_similar_bgc is not None and right.funbgcs_similar_bgc.accession == "FBGC00002"
    assert "funbgcs_similar_bgc_from" not in right.metadata  # the cluster holds the right part's anchors alone


def test_a_funbgcex_cluster_that_only_overlaps_a_part_gives_it_no_entry():
    straddling = _with_funbgcs(_funbgcex("g8", "g11", {"g9": ["PT (DMATS)"]}, "BGC3"), "FBGC00003", 80.0)  # holds neither anchor, spans the cut
    left, right = _merge([*_two_protoclusters(), straddling])[0]
    assert left.funbgcs_similar_bgc is None and right.funbgcs_similar_bgc is None


def test_a_whole_bgc_keeps_the_highest_funbgcs_entry_of_any_prediction_it_holds():
    one = _antismash([_pc(0, "NRPS", ("g4", "g4"))], core=["g4"])
    (bgc,), _ = _merge([one, _with_funbgcs(_funbgcex("g2", "g6", {"g4": ["NRPS"]}, "A"), "FBGC00005", 40.0), _with_funbgcs(_funbgcex("g3", "g5", {"g4": ["NRPS"]}, "B"), "FBGC00006", 70.0)])
    assert bgc.split_from is None and bgc.funbgcs_similar_bgc is not None and bgc.funbgcs_similar_bgc.accession == "FBGC00006"
    assert "funbgcs_similar_bgc_from" not in bgc.metadata


def test_a_spanning_record_names_the_family_of_a_part_only_when_it_holds_one_of_the_parts_anchors():
    # a record that overlaps both parts and holds neither anchor says nothing about either part's family
    straddling = _with_family(_funbgcex("g8", "g11", {"g9": ["PT (DMATS)"]}, "BGC3"), [], gcf="FAM_00007")
    left, right = _merge([*_two_protoclusters(), straddling])[0]
    assert left.gcf_id is None and right.gcf_id is None and "gcf_id_from" not in left.metadata
    # one that holds an anchor of each still gives both its family, said as the record's
    holding = _with_family(_funbgcex("g2", "g17", {"g4": ["NRPS"], "g14": ["HR-PKS"]}, "BGC1"), [], gcf="FAM_00008")
    left, right = _merge([*_two_protoclusters(), holding])[0]
    assert left.gcf_id == right.gcf_id == "FAM_00008" and left.metadata["gcf_id_from"] == right.metadata["gcf_id_from"] == "FunBGCeX:BGC1"


def test_a_prediction_holds_an_anchor_when_it_lists_the_gene_or_the_gene_lies_wholly_inside_its_span():
    anchor = _anchor("g4", "NRPS_MODULAR")
    gene = GeneFeature(locus_tag="g4", start=GENES["g4"][0], end=GENES["g4"][1], strand=1)
    assert holds_anchor(_funbgcex("g2", "g6", {}), anchor, gene)  # inside the span, listed by nobody (FunBGCeX lists its border genes only)
    assert not holds_anchor(_funbgcex("g8", "g11", {}), anchor, gene)
    listing = _fbgm("g8", "g11", {}).model_copy(update={"all_genes": ["g4"]})
    assert holds_anchor(listing, anchor, gene)  # a tool's list is membership too, whatever its span


def test_a_part_keeps_no_ranking_of_a_prediction_whose_every_hit_lies_in_another_part():
    searched = _funbgcex("g2", "g17", {"g4": ["NRPS"], "g14": ["HR-PKS"]}, "BGC1").model_copy(
        update={"mibig_top_hit": dict(RIGHT_HIT), "metadata": {"core_labels": {"g4": ["NRPS"], "g14": ["HR-PKS"]}, "mibig_hits": [dict(RIGHT_HIT)]}}
    )  # FunSuite's own search of the cluster ranked a hit that pairs the right part's genes alone
    left, right = _merge([*_two_protoclusters(), searched])[0]
    evidence = lambda bgc: next(t for t in bgc.tool_predictions if t.tool_name == "FunBGCeX")  # noqa: E731
    assert "mibig_hits" not in evidence(left).metadata  # not a copy of the cluster's whole ranking
    assert [h["accession"] for h in evidence(right).metadata["mibig_hits"]] == [RIGHT_HIT["accession"]]
    assert left.mibig_top_hit is None and right.mibig_top_hit is not None and right.mibig_top_hit["accession"] == RIGHT_HIT["accession"]


def test_a_corefinder_class_that_replaces_the_other_class_of_a_part_is_recorded_in_its_class_basis():
    from funsuite_bgc_np.consolidation.etl import ConsolidationEngine
    from funsuite_bgc_np.consolidation.models import ConsolidatedSampleReport, MobilomeContext, ToolEvidence

    chosen, basis = part_class([_anchor("g4", "CDPS")])
    assert chosen == "Other"
    bgc = ConsolidatedBGC(
        consolidated_id="BGC_001a_chr1", scaffold=SCAFFOLD, consensus_class=chosen, consensus_tier="Low", max_start=1, max_end=9_000,
        genes=[GeneFeature(locus_tag="g4", start=4000, end=4799, strand=1)], mobilome=MobilomeContext(), metadata={"class_basis": basis},
        # a part of a split BGC always holds the predictions that overlap it: a BGC with none would be one no detector called, whose CoreFinder
        # answer is evidence only and replaces no class (T611, tests/test_a_bgc_needs_a_detector.py)
        tool_predictions=[ToolEvidence(tool_name="antiSMASH_8", original_id="r1", raw_class="T1PKS", start=1, end=9_000)],
    )
    report = ConsolidatedSampleReport(
        sample_id="S", created_at="2026-10-29T00:00:00Z", tools_detected=[], total_consolidated_bgcs=1, tier_summary={"Low": 1}, class_summary={"Other": 1}, bgcs=[bgc]
    )
    summary = {"regions": {"BGC_001a_chr1": {"product": "Polyketide", "core_genes": ["g4"], "tailoring_genes": [], "genes": []}}}
    assert ConsolidationEngine().integrate_corefinder_results(report, summary) == 1
    assert bgc.consensus_class == "PKS" and bgc.metadata["class_basis"]["replaced_by"] == "CoreFinder" and bgc.metadata["class_basis"]["anchor_class"] == "Other"
    assert bgc.metadata["class_basis"]["labels"] == ["Other"]  # what the anchors said is still there
