"""T228/T233: Chemical Structure structure routing: classes, gates G1 to G6, the roll-up, and the record the route decides (T233).

``structure_routing.py`` is pure, so most of this is table tests and properties on ``route_locus``. The real cases are
trimmed excerpts of the host's own reports (``tests/fixtures/routing/routing_cases.json``, README there): the cores are
the T227 evidence harvested from the real antiSMASH region GenBank files and FunBGCeX tables, and each case carries the
route the approved appendix (``docs/chemical_structure_routing_impact.md`` section 10) gives its BGC. Nothing here runs a
tool, needs ``funsuite setup`` or opens the network.
"""

from __future__ import annotations

import itertools
import json
import random
from pathlib import Path
from typing import Any
from unittest import mock

import pytest

from funsuite_bgc_np import routing_mapping as mapping
from funsuite_bgc_np import structure_routing as routing
from funsuite_bgc_np.consolidation.models import (
    ADomainFeature,
    ConsolidatedBGC,
    CoreDomain,
    CoreEvidence,
    CoreIntegrity,
    CoreModuleCounts,
    CoreSourceLabel,
    FunbgcsSimilarBgc,
    MobilomeContext,
    PredictorCall,
    TierAStructurePrediction,
    ToolEvidence,
)
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.chemical_structure import STACHELHAUS_NN_TOOL, ChemicalStructurePredictor

from routing_testkit import with_evidence

pytestmark = pytest.mark.heuristic  # the route is FunSuite's reading of the tools' records: funsuite-heuristic:structure-routing

FIXTURES = Path(__file__).parent / "fixtures" / "routing"
A_ASSEMBLE, A_PARTIAL, B_HOMOLOGY, B_CLASS, REVIEW, SKIP = mapping.ROUTES
AS, FB, FG = mapping.TOOL_ANTISMASH, mapping.TOOL_FUNBGCEX, mapping.TOOL_FBGM


# ---------------------------------------------------------------------------------------------------------------------
# builders
# ---------------------------------------------------------------------------------------------------------------------


def label(spec: str) -> CoreSourceLabel:
    tool, name = spec.split(":", 1)
    return CoreSourceLabel(tool={"AS": AS, "FB": FB, "FG": FG}[tool], label=name, original_id="x")


def make_core(
    tag: str,
    *labels: str,
    order: str = "",
    antismash: int | None = None,
    funbgcex: int | None = None,
    region: str | None = "scaf.region001.gbk",
    edge: bool | None = False,
    start: int | None = None,
) -> CoreEvidence:
    """A core with ``labels`` (``"AS:NRPS"``), a FunBGCeX domain order (``"A-T-C-A-T-CT"``) and module counts."""
    tokens = [t for t in order.split("-") if t]
    position = start if start is not None else 100 + 10_000 * (sum(map(ord, tag)) % 50)
    return CoreEvidence(
        locus_tag=tag,
        start=position,
        end=position + 5000,
        strand=1,
        source_labels=[label(spec) for spec in labels],
        domain_architecture=[CoreDomain(source=FB, name=token) for token in tokens],
        module_counts=CoreModuleCounts(
            antismash=antismash,
            funbgcex=funbgcex,
            agree=None if antismash is None or funbgcex is None else antismash == funbgcex,
        ),
        integrity=CoreIntegrity(),
        contig_edge=edge if region else None,
        region_file=region,
    )


def nrps(tag: str, modules: int | None = 2, **kwargs: Any) -> CoreEvidence:
    """A collinear-looking NRPS protein that passes G1/G4 when ``modules`` >= 2 (both sources agree)."""
    kwargs.setdefault("antismash", modules)
    kwargs.setdefault("funbgcex", modules)
    kwargs.setdefault("order", "A-T-C-A-T-CT")
    return make_core(tag, "AS:NRPS", "FB:NRPS", **kwargs)


def a_domains_for(*tags: str, called: bool = True, per_gene: int = 2) -> list[ADomainFeature]:
    out: list[ADomainFeature] = []
    for tag in tags:
        for index in range(per_gene):
            calls = [PredictorCall(tool="antiSMASH_NRPSPredictor", substrate="Leu", rank=1)] if called else []
            out.append(
                ADomainFeature(
                    domain_id=f"{tag}_A{index}",
                    locus_tag=tag,
                    domain_type="A",
                    tool="antiSMASH_NRPSPredictor",
                    predicted_substrate="Leu" if called else None,
                    predictor_calls=calls,
                )
            )
    return out


def run(cores: list[CoreEvidence], **kwargs: Any) -> routing.RoutingResult:
    """``route_locus`` with every A domain of the cores' NRPS called, unless told otherwise."""
    if "a_domains" not in kwargs:
        domains = a_domains_for(*[c.locus_tag for c in cores])
        kwargs["a_domains"] = lambda: domains
    return routing.route_locus(routing.RoutingInputs(cores=cores, **kwargs))


def by_tag(result: routing.RoutingResult) -> dict[str, CoreEvidence]:
    return {core.locus_tag: core for core in result.cores}


def codes(result_or_core: Any) -> list[str]:
    return [reason.code for reason in result_or_core.route_reasons]


def bases(result_or_core: Any) -> list[str]:
    """The reason codes without their ``:detail``."""
    return [code.split(":", 1)[0] for code in codes(result_or_core)]


# ---------------------------------------------------------------------------------------------------------------------
# the real cases
# ---------------------------------------------------------------------------------------------------------------------

CASES = json.loads((FIXTURES / "routing_cases.json").read_text(encoding="utf-8"))
CASE = {case["case"]: case for case in CASES}


def inputs_of(case: dict[str, Any], **overrides: Any) -> routing.RoutingInputs:
    funbgcs = case["funbgcs_similar_bgc"]
    domains = [ADomainFeature.model_validate(d) for d in case["a_domains"]]
    values: dict[str, Any] = {
        "cores": [CoreEvidence.model_validate(c) for c in case["cores"]],
        "mibig_top_hit": case["mibig_top_hit"],
        "funbgcs_similar_bgc": FunbgcsSimilarBgc.model_validate(funbgcs) if funbgcs else None,
        "class_votes": case["class_votes"],
        "a_domains": lambda: domains,
    }
    return routing.RoutingInputs(**(values | overrides))


def route_case(name: str, **overrides: Any) -> routing.RoutingResult:
    return routing.route_locus(inputs_of(CASE[name], **overrides))


def dump(result: routing.RoutingResult) -> str:
    return json.dumps(
        {
            "route": result.structure_route,
            "mixed": result.mixed_locus,
            "reasons": [r.model_dump() for r in result.route_reasons],
            "cores": [c.model_dump() for c in result.cores],
            "unclassified": [vars(u) for u in result.unclassified],
        },
        sort_keys=True,
    )


class TestTheRealCases:
    def test_the_fixture_holds_the_cases_the_card_names(self) -> None:
        assert len(CASES) == 21
        assert all(case["cores"] is not None for case in CASES)

    @pytest.mark.parametrize("name", sorted(CASE))
    def test_the_locus_route_and_mixed_flag_equal_the_approved_appendix(self, name: str) -> None:
        result = route_case(name)
        approved = CASE[name]["approved"]
        assert (result.structure_route, result.mixed_locus) == (approved["structure_route"], approved["mixed_locus"]), name
        assert result.unclassified == []  # no label of the 116 BGCs is unmapped

    def test_demo_bgc_008_is_the_one_genuine_assembly(self) -> None:
        result = route_case("demo_BGC_008_collinear_nrps")
        assert result.structure_route == A_ASSEMBLE and not result.mixed_locus
        assert [(c.canonical_class, c.structure_route, c.iterative_risk) for c in result.cores] == [
            ("NRPS_MODULAR", A_ASSEMBLE, "unknown")
        ] * 2
        assert {"integrity_not_assessed", "iterative_risk_unknown", "tailoring_not_modelled"} <= set(codes(result))
        assert all(c.tailoring_modelled is False and c.route_method == routing.ROUTE_METHOD for c in result.cores)

    def test_demo_bgc_007_has_two_assembled_cores_in_a_class_only_locus(self) -> None:
        result = route_case("demo_BGC_007_nrps_and_terpene")
        assert result.structure_route == B_CLASS and result.mixed_locus
        assert [(c.canonical_class, c.structure_route) for c in result.cores] == [
            ("NRPS_MODULAR", A_ASSEMBLE),
            ("NRPS_MODULAR", A_ASSEMBLE),
            ("TERPENE_SYNTHASE", B_CLASS),
        ]

    @pytest.mark.parametrize("name", ["rick_BGC_027_metallophore", "gcf_BGC_019_metallophore"])
    def test_the_metallophore_label_sends_the_siderophore_nrps_to_homology(self, name: str) -> None:
        result = route_case(name)
        assert result.structure_route == B_HOMOLOGY
        assert "iterative_nrps_signature:label:NRP-metallophore" in codes(result)
        routed = [c for c in result.cores if c.structure_route is not None]
        (nrps_core,) = routed
        assert (nrps_core.canonical_class, nrps_core.iterative_risk) == ("NRPS_MODULAR", "signature")
        (component,) = [c for c in result.cores if c.structure_route is None]  # the siderophore enzyme: no route at all
        assert component.canonical_class is None and component.contributions == [] and "metallophore_component" in codes(component)

    def test_gcf_bgc_052_is_caught_by_the_funbgcs_list_and_records_the_module_count_disagreement(self) -> None:
        case = CASE["gcf_BGC_052_sidd_orthologue"]
        result = route_case("gcf_BGC_052_sidd_orthologue")
        assert result.structure_route == B_HOMOLOGY
        assert codes(result)[:2] == ["iterative_nrps_signature:funbgcs:FBGC00374", "module_count_sources_disagree"]
        # the MIBiG top hit is an active accession (IT-06) but the NRPS gene is not among its synteny genes: no MIBiG match
        assert case["mibig_top_hit"]["accession"].startswith("BGC0002710")
        (core,) = [c for c in inputs_of(case).cores]
        nominators = routing.g3_nominators([core], [core.locus_tag], case["mibig_top_hit"], None)
        assert nominators == []
        assert [n.code for n in routing.g3_nominators([core], [core.locus_tag], case["mibig_top_hit"], FunbgcsSimilarBgc(**case["funbgcs_similar_bgc"]))] == [
            "iterative_nrps_signature:funbgcs:FBGC00374"
        ]

    def test_gcf_bgc_054_is_an_nrps_like_enzyme_by_its_domain_order(self) -> None:
        result = route_case("gcf_BGC_054_nrps_vs_nrps_like")
        (core,) = result.cores
        assert result.structure_route == A_PARTIAL and core.canonical_class == "NRPS_LIKE"
        assert "tool_disagreement" in codes(core)
        assert {label.tool for label in core.source_labels} == {FB, FG}  # FunBGCeX NRPS-like against f-BGM NRPS

    def test_the_fused_pks_nrps_is_homology_with_a_partial_nrps_module_and_is_not_mixed(self) -> None:
        result = route_case("rick_BGC_007_fused_pks_nrps")
        (core,) = result.cores
        assert (result.structure_route, result.mixed_locus, core.structure_route) == (B_HOMOLOGY, False, B_HOMOLOGY)
        assert [(c.canonical_class, c.structure_route, c.part) for c in core.contributions] == [
            ("PKS_NRPS_FUSED", B_HOMOLOGY, "protein"),
            ("PKS_NRPS_FUSED", A_PARTIAL, "nrps_module"),
        ]

    def test_an_hr_pks_and_a_ripp_precursor_make_a_mixed_homology_locus(self) -> None:
        result = route_case("rick_BGC_014_hrpks_ripp")
        assert (result.structure_route, result.mixed_locus) == (B_HOMOLOGY, True)
        assert sorted((c.canonical_class, c.structure_route) for c in result.cores) == [
            ("PKS_HR", B_HOMOLOGY),
            ("RIPP_FUNGAL", A_PARTIAL),
        ]

    def test_dmats_and_a_prenyltransferase_are_left_out_of_the_roll_up_beside_a_pks_and_a_terpene_synthase(self) -> None:
        result = route_case("gcf_BGC_014_dmats_pt_excluded")
        assert (result.structure_route, result.mixed_locus) == (B_CLASS, True)
        (both,) = [c for c in result.cores if c.canonical_class in ("INDOLE_DMATS", "PT_TAILORING")]
        assert {c.canonical_class for c in both.contributions} == {"INDOLE_DMATS", "PT_TAILORING"}
        assert not any(c.scaffold_forming for c in both.contributions) and "excluded_from_roll_up" in codes(both)

    def test_the_demo_pt_ubia_is_excluded_beside_scaffold_cores_and_review_alone(self) -> None:
        beside = route_case("demo_BGC_009_hrpks_terpene_pt")
        (pt,) = [c for c in beside.cores if c.locus_tag == "AFUA_6G13980"]
        assert beside.structure_route == B_CLASS and "excluded_from_roll_up" in codes(pt)
        alone = route_case("demo_BGC_005_lone_pt_ubia")
        assert alone.structure_route == REVIEW and "lone_tailoring_prenyltransferase" in codes(alone)

    def test_a_lone_prenyl_diphosphate_synthase_is_skip_and_a_lone_betalactone_rule_is_review(self) -> None:
        for name in ("gcf_BGC_049_terpene_precursor_ppps", "rick_BGC_008_ppps_only"):
            result = route_case(name)
            assert result.structure_route == SKIP and "no_scaffold_forming_core" in codes(result), name
        betalactone = route_case("gcf_BGC_015_betalactone")
        assert betalactone.structure_route == REVIEW and "bacterial_type_profile" in codes(betalactone)

    def test_isocyanide_nrp_is_an_ics_core_and_an_nrps_like_core_on_one_protein(self) -> None:
        result = route_case("gcf_BGC_028_ics_and_nrps_like")
        (core,) = result.cores
        assert (result.structure_route, result.mixed_locus) == (B_CLASS, True)
        assert [(c.canonical_class, c.structure_route) for c in core.contributions] == [("ICS", B_CLASS), ("NRPS_LIKE", A_PARTIAL)]
        assert core.canonical_class == "ICS" and core.structure_route == B_CLASS
        assert "class_vote_conflict" in codes(result)  # CoreFinder named Terpene: a flag, the route is unchanged

    def test_a_locus_with_no_core_is_skip_and_a_corefinder_class_only_notes_a_vote(self) -> None:
        for name in ("demo2_BGC_001_icsbgc_only", "gcf_BGC_003_corefinder_only"):
            result = route_case(name)
            assert (result.structure_route, result.cores, result.mixed_locus) == (SKIP, [], False), name
            assert "no_core_enzyme" in codes(result)
        assert "class_vote_noted" in codes(route_case("gcf_BGC_003_corefinder_only"))  # Polyketide: it routes nothing (D10)
        assert "class_vote_noted" not in codes(route_case("demo2_BGC_001_icsbgc_only"))

    @pytest.mark.parametrize("name", sorted(CASE))
    def test_the_same_protein_found_by_several_tools_is_one_routed_core(self, name: str) -> None:
        result = route_case(name)
        tags = [c.locus_tag for c in result.cores]
        assert len(tags) == len(set(tags)) == len(CASE[name]["cores"])
        multi = [c for c in result.cores if len({label.tool for label in c.source_labels}) > 1]
        for core in multi:
            assert len(core.contributions) <= 2  # one contribution per class (or per part), never one per tool

    @pytest.mark.parametrize("name", sorted(CASE))
    def test_routing_is_deterministic_idempotent_and_independent_of_the_order_of_the_cores(self, name: str) -> None:
        first = route_case(name)
        assert dump(route_case(name)) == dump(first)
        again = routing.route_locus(inputs_of(CASE[name], cores=first.cores))  # the routed cores in: the route fields are ignored
        assert dump(again) == dump(first)
        cores = list(inputs_of(CASE[name]).cores)
        random.Random(7).shuffle(cores)
        assert dump(routing.route_locus(inputs_of(CASE[name], cores=cores))) == dump(first)

    @pytest.mark.parametrize("name", sorted(CASE))
    def test_the_corefinder_votes_of_the_real_cases_change_no_route(self, name: str) -> None:
        """A vote only raises a flag (decision D10); no real case is an assembly candidate with a contradicting vote."""
        with_votes = route_case(name)
        assert route_case(name, class_votes=[]).structure_route == with_votes.structure_route
        assert route_case(name, class_votes=["Other"]).structure_route == route_case(name, class_votes=[]).structure_route


# ---------------------------------------------------------------------------------------------------------------------
# classes
# ---------------------------------------------------------------------------------------------------------------------


class TestTheClassOfAProtein:
    def classes(self, *labels: str, order: str = "") -> list[str]:
        return routing.classify_core(make_core("P", *labels, order=order)).classes

    def test_the_union_rule_a_protein_named_by_any_tool_is_routed(self) -> None:
        assert self.classes("AS:T1PKS") == ["PKS_T1_UNRESOLVED"]
        assert self.classes("FB:HR-PKS") == ["PKS_HR"]
        assert self.classes("FG:TC") == ["TERPENE_SYNTHASE"]

    def test_a_specific_pks_class_replaces_the_unresolved_one(self) -> None:
        assert self.classes("AS:T1PKS", "FB:HR-PKS", "FG:PKS") == ["PKS_HR"]
        assert self.classes("AS:T1PKS", "FB:NR-PKS") == ["PKS_NR"]
        assert self.classes("AS:T1PKS", "FB:PR-PKS") == ["PKS_PR"]
        assert self.classes("AS:T1PKS", "FB:PKS-like") == ["PKS_T1_UNRESOLVED"]

    def test_a_ks_and_an_a_domain_on_one_protein_make_a_fused_pks_nrps(self) -> None:
        assert self.classes("AS:NRPS", "AS:T1PKS", "FB:PKS-NRPS") == ["PKS_NRPS_FUSED"]
        assert self.classes("AS:T1PKS", "AS:NRPS") == ["PKS_NRPS_FUSED"]
        assert self.classes("FB:NRPS-PKS") == ["PKS_NRPS_FUSED"]
        assert self.classes("FB:HR-PKS", "AS:NRPS-like") == ["PKS_NRPS_FUSED"]

    def test_a_protein_with_two_classes_keeps_both(self) -> None:
        assert self.classes("AS:isocyanide-nrp", "FB:ICS", "FB:NRPS-like") == ["ICS", "NRPS_LIKE"]
        assert self.classes("AS:indole", "FB:PT (DMATS)", "FG:PT") == ["INDOLE_DMATS", "PT_TAILORING"]

    def test_the_domain_order_settles_an_nrps_against_an_nrps_like_call(self) -> None:
        like = routing.classify_core(make_core("P", "FB:NRPS-like", "FG:NRPS", order="A-T-R"))
        assert like.classes == ["NRPS_LIKE"] and "tool_disagreement" in [r.code for r in like.reasons]
        modular = routing.classify_core(make_core("P", "FB:NRPS-like", "FG:NRPS", order="A-T-C-A-T"))
        assert modular.classes == ["NRPS_MODULAR"] and not modular.unresolved
        by_ct = routing.classify_core(make_core("P", "FB:NRPS-like", "FG:NRPS", order="C-A-T"))  # a C domain: modular
        assert by_ct.classes == ["NRPS_MODULAR"]

    def test_without_a_domain_order_the_disagreement_is_review(self) -> None:
        item = routing.classify_core(make_core("P", "FB:NRPS-like", "FG:NRPS", order=""))
        assert item.unresolved and [r.code.split(":")[0] for r in item.reasons] == ["tools_disagree"]
        result = run([make_core("P", "FB:NRPS-like", "FG:NRPS", order="")])
        (core,) = result.cores
        assert result.structure_route == REVIEW and core.structure_route == REVIEW
        assert [c.structure_route for c in core.contributions] == [REVIEW, REVIEW]
        assert any(code.startswith("tools_disagree:") for code in codes(result))

    def test_a_protein_only_the_metallophore_rule_named_without_an_a_or_c_domain_is_a_component(self) -> None:
        item = routing.classify_core(make_core("E", "AS:NRP-metallophore", order=""))
        assert item.component and item.classes == []
        # with an adenylation or condensation domain it is the NRPS the rule describes
        modular = routing.classify_core(make_core("N", "AS:NRP-metallophore", order="C-A-T"))
        assert not modular.component and modular.classes == ["NRPS_MODULAR"]
        both = routing.classify_core(make_core("N", "AS:NRP-metallophore", "AS:NRPS"))
        assert both.classes == ["NRPS_MODULAR"]

    def test_a_locus_whose_only_protein_is_a_metallophore_component_needs_review(self) -> None:
        result = run([make_core("E", "AS:NRP-metallophore")])
        assert result.structure_route == REVIEW and "component_without_core" in codes(result)

    def test_an_unclassified_label_is_review_with_the_reason_and_is_reported(self) -> None:
        result = run([make_core("U", "AS:a-new-rule", "FB:HR-PKS")])
        (core,) = result.cores
        assert result.structure_route == REVIEW and core.structure_route == REVIEW
        assert [c.canonical_class for c in core.contributions] == ["PKS_HR", "OTHER"]
        assert "unclassified_label:antiSMASH:a-new-rule" in codes(result)
        assert result.unclassified == [routing.UnclassifiedLabel("U", AS, "a-new-rule")]
        # the unclassified core reaches the roll-up although the table marks OTHER as no scaffold: an unknown label is never silent
        assert core.contributions[1].scaffold_forming
        beside_a_pks = run([make_core("U", "AS:a-new-rule"), make_core("K", "FB:HR-PKS")])
        assert beside_a_pks.structure_route == REVIEW

    def test_every_class_name_the_logic_uses_is_a_row_of_the_approved_table(self) -> None:
        for name in (
            routing.NRPS_MODULAR, routing.NRPS_LIKE, routing.NRPS_ITERATIVE, routing.PKS_NRPS_FUSED, routing.RIPP_FUNGAL,
            routing.OTHER, *routing._PKS_CLASSES,
        ):
            assert name in mapping.CLASS_BY_NAME, name

    def test_each_route_class_has_the_route_the_approval_decided(self) -> None:
        expected = {
            "NRPS_ITERATIVE": B_HOMOLOGY, "NRPS_LIKE": A_PARTIAL, "NRPS_BACTERIAL_TYPE": REVIEW, "PKS_HR": B_HOMOLOGY,
            "PKS_PR": B_HOMOLOGY, "PKS_NR": B_HOMOLOGY, "PKS_T1_UNRESOLVED": B_HOMOLOGY, "PKS_T3": B_HOMOLOGY,
            "PKS_NRPS_MODULAR": REVIEW, "PKS_BACTERIAL_TYPE": REVIEW, "TERPENE_SYNTHASE": B_CLASS, "TERPENE_PRECURSOR": SKIP,
            "INDOLE_DMATS": B_CLASS, "PT_TAILORING": REVIEW, "RIPP_BACTERIAL_TYPE": REVIEW, "ICS": B_CLASS, "CDPS": B_CLASS,
            "PHOSPHONATE": B_CLASS, "OTHER_FUNGAL_REPORTED": B_CLASS, "OTHER_BACTERIAL_TYPE": REVIEW,
            "PRIMARY_OR_ACCESSORY": SKIP, "NO_CORE": SKIP, "OTHER": REVIEW,
        }
        assert {name: mapping.class_of(name).route for name in expected} == expected
        # and a lone core of each class (a scaffold-forming one, or a non-scaffold one alone) gets that route
        sample_label = {
            "NRPS_ITERATIVE": "AS:NAPAA", "NRPS_BACTERIAL_TYPE": "AS:thioamide-NRP", "PKS_T3": "FB:T3PKS", "PKS_BACTERIAL_TYPE": "AS:T2PKS",
            "TERPENE_PRECURSOR": "FB:PPPS", "INDOLE_DMATS": "FB:PT (DMATS)", "PT_TAILORING": "FB:PT (UbiA)",
            "RIPP_BACTERIAL_TYPE": "AS:lanthipeptide-class-i", "ICS": "FB:ICS", "CDPS": "AS:CDPS", "PHOSPHONATE": "FB:PEPM",
            "OTHER_FUNGAL_REPORTED": "AS:cytokinin", "OTHER_BACTERIAL_TYPE": "AS:betalactone", "PRIMARY_OR_ACCESSORY": "AS:fatty_acid",
            "TERPENE_SYNTHASE": "FB:TC (Tri5)", "PKS_HR": "FB:HR-PKS", "PKS_NR": "FB:NR-PKS", "PKS_PR": "FB:PR-PKS",
        }
        for name, spec in sample_label.items():
            result = run([make_core("P", spec)])
            assert result.structure_route == expected[name], (name, spec, result.structure_route)


# ---------------------------------------------------------------------------------------------------------------------
# gates
# ---------------------------------------------------------------------------------------------------------------------


class TestG1TheNumberOfModules:
    @pytest.mark.parametrize(
        ("antismash", "funbgcex", "route", "reason"),
        [
            (2, 2, A_ASSEMBLE, None),
            (3, 3, A_ASSEMBLE, None),
            (None, 2, A_ASSEMBLE, None),  # one source alone is enough
            (2, None, A_ASSEMBLE, None),
            (1, 1, REVIEW, "module_count_below_min"),
            (0, 0, REVIEW, "module_count_below_min"),
            (None, 1, REVIEW, "module_count_below_min"),
            (1, 2, REVIEW, "module_count_sources_disagree"),
            (3, 2, REVIEW, "module_count_sources_disagree"),
            (None, None, REVIEW, "no_module_evidence"),
        ],
    )
    def test_the_least_number_of_a_t_modules_and_the_two_sources(self, antismash: int | None, funbgcex: int | None, route: str, reason: str | None) -> None:
        result = run([nrps("N", antismash=antismash, funbgcex=funbgcex)])
        assert result.structure_route == route
        assert (reason in codes(result)) if reason else ("module_count_below_min" not in codes(result))

    def test_the_modules_of_all_the_nrps_proteins_of_a_locus_are_summed(self) -> None:
        one = run([nrps("N1", 1), nrps("N2", 1)])
        assert one.structure_route == A_ASSEMBLE  # 1 + 1 = 2: two proteins are one assembly line (decision item 3)
        assert run([nrps("N1", 1)]).structure_route == REVIEW
        # a None count is "not seen", not zero: antiSMASH saw one protein of the line (1) and FunBGCeX both (2), so they disagree
        partial = run([nrps("N1", antismash=1, funbgcex=1), nrps("N2", antismash=None, funbgcex=1)])
        assert partial.structure_route == REVIEW and "module_count_sources_disagree" in codes(partial)
        # a source that saw neither protein is absent, and the other one decides alone
        assert run([nrps("N1", antismash=None, funbgcex=1), nrps("N2", antismash=None, funbgcex=1)]).structure_route == A_ASSEMBLE

    def test_the_minimum_is_the_constant_of_the_table_and_a_parameter_of_the_function(self) -> None:
        assert TOOL_DEFAULTS["structure_routing"] == {"min_at_modules": 2, "assembly_cap": 8}
        assert routing.RoutingParameters.from_defaults() == routing.RoutingParameters(2, 8)
        core = nrps("N", 2)
        assert run([core], parameters=routing.RoutingParameters(3, 8)).structure_route == REVIEW
        assert run([core], parameters=routing.RoutingParameters(1, 8)).structure_route == A_ASSEMBLE


class TestG2Integrity:
    def test_an_nrps_passes_with_integrity_not_assessed_as_a_visible_reason(self) -> None:
        result = run([nrps("N")])
        assert result.structure_route == A_ASSEMBLE
        reason = next(r for r in result.route_reasons if r.code == "integrity_not_assessed")
        assert reason.gate == "G2" and "not assessed" in reason.message

    def test_a_failed_pks_integrity_flag_does_not_change_a_route(self) -> None:
        core = make_core("K", "FB:HR-PKS")
        failed = core.model_copy(update={"integrity": CoreIntegrity(flag="failed")})
        assert run([failed]).structure_route == run([core]).structure_route == B_HOMOLOGY


class TestG3TheIterativeSignature:
    ACTIVE = sorted(mapping.active_mibig_accessions())

    def hit(self, accession: str, *loci: str) -> dict[str, Any]:
        return {"accession": accession, "synteny_genes": [{"source_locus": locus, "target_locus": "x", "identity": 50} for locus in loci]}

    @pytest.mark.parametrize("accession", ACTIVE)
    def test_an_active_accession_whose_hit_holds_the_core_fails_g3_whatever_its_version(self, accession: str) -> None:
        for written in (accession, f"{accession}.4", f"{accession}.12"):
            result = run([nrps("N")], mibig_top_hit=self.hit(written, "N", "other"))
            assert result.structure_route == B_HOMOLOGY, written
            assert f"iterative_nrps_signature:accession:{accession}" in codes(result)
            (core,) = result.cores
            assert core.iterative_risk == "signature"

    def test_the_hit_must_hold_the_cores_own_locus_tag(self) -> None:
        result = run([nrps("N")], mibig_top_hit=self.hit("BGC0000342.4", "somebody-else"))
        assert result.structure_route == A_ASSEMBLE and result.cores[0].iterative_risk == "unknown"
        assert "iterative_risk_unknown" in codes(result)

    def test_there_is_no_cluster_similarity_threshold(self) -> None:
        hit = self.hit("BGC0000342.4", "N") | {"similarity": 12}
        assert run([nrps("N")], mibig_top_hit=hit).structure_route == B_HOMOLOGY
        assert run([nrps("N")], mibig_top_hit=hit | {"similarity": 100}).structure_route == B_HOMOLOGY

    @pytest.mark.parametrize("accession", ["BGC0002884", "BGC0003130", "BGC0003047", "BGC0000900", "BGC0000901", "BGC0000361", "BGC0000355"])
    def test_an_inactive_excluded_or_unlisted_accession_never_matches(self, accession: str) -> None:
        result = run([nrps("N")], mibig_top_hit=self.hit(f"{accession}.2", "N"))
        assert result.structure_route == A_ASSEMBLE, accession

    def test_a_funbgcs_id_of_table_g3b_fails_g3_and_the_sida_only_entry_does_not(self) -> None:
        for funbgcs_id in sorted(mapping.active_funbgcs_ids()):
            similar = FunbgcsSimilarBgc(accession=funbgcs_id, similarity=50.0)
            assert run([nrps("N")], funbgcs_similar_bgc=similar).structure_route == B_HOMOLOGY, funbgcs_id
        sida = FunbgcsSimilarBgc(accession="FBGC00372", similarity=53.1)
        assert run([nrps("N")], funbgcs_similar_bgc=sida).structure_route == A_ASSEMBLE
        assert run([nrps("N")], funbgcs_similar_bgc=FunbgcsSimilarBgc(accession="FPROT00007")).structure_route == A_ASSEMBLE

    def test_a_report_older_than_t134_keeps_a_funbgcs_id_in_the_mibig_hit_and_is_read_as_one(self) -> None:
        old = {"accession": "FBGC00374", "description": "SidD", "similarity": 52.5}
        result = run([nrps("N")], mibig_top_hit=old)
        assert result.structure_route == B_HOMOLOGY and "iterative_nrps_signature:funbgcs:FBGC00374" in codes(result)
        assert nrps_never_reads_it_as_mibig(result)

    def test_the_metallophore_label_fails_g3_on_any_core_of_the_locus(self) -> None:
        cores = [nrps("N"), make_core("E", "AS:NRP-metallophore")]
        result = run(cores)
        assert result.structure_route == B_HOMOLOGY and "iterative_nrps_signature:label:NRP-metallophore" in codes(result)

    def test_g3_decides_when_another_gate_fails_too_and_the_other_codes_are_recorded(self) -> None:
        core = nrps("N", antismash=1, funbgcex=2, edge=True)
        result = run([core], funbgcs_similar_bgc=FunbgcsSimilarBgc(accession="FBGC00374"), class_votes=["Terpene"])
        assert result.structure_route == B_HOMOLOGY
        assert {"iterative_nrps_signature", "module_count_sources_disagree", "contig_edge", "class_vote_conflict"} <= set(bases(result))

    def test_the_active_funbgcs_list_names_cluster_hits_not_genes(self) -> None:
        """G3b is cluster level: the FunBGCs hit has no gene list, so it applies to every NRPS core of the cluster."""
        result = run([nrps("N1"), nrps("N2")], funbgcs_similar_bgc=FunbgcsSimilarBgc(accession="FBGC00384"))
        assert [c.structure_route for c in result.cores] == [B_HOMOLOGY, B_HOMOLOGY]


class TestG3ReadsTheMibigVerdict:
    """T524 (the user's decision of 2026-10-29): a MIBiG hit the consolidation judged ``label_eligible`` ``false`` may not name its BGC,
    so it nominates nothing at gate G3. ``true``, ``"borderline"`` (the rule's pass exactly on the floor, as ``label_allows`` reads
    it everywhere) and a hit that records no eligibility nominate as they always did."""

    ACCESSION = "BGC0000342.4"  # an active entry of table G3a

    def hit(self, **verdict: Any) -> dict[str, Any]:
        return {"accession": self.ACCESSION, "synteny_genes": [{"source_locus": "N", "target_locus": "x", "identity": 50}], **verdict}

    @pytest.mark.parametrize("accession", sorted(mapping.active_mibig_accessions()))
    def test_an_ineligible_hit_nominates_nothing_for_every_active_accession(self, accession: str) -> None:
        refused = {**TestG3TheIterativeSignature().hit(f"{accession}.3", "N"), "label_eligible": False, "label_reason": "weak_small_reference"}
        result = run([nrps("N")], mibig_top_hit=refused)
        assert result.structure_route == A_ASSEMBLE and result.cores[0].iterative_risk == "unknown"
        assert nrps_never_reads_it_as_mibig(result)
        assert routing.g3_nominators([nrps("N")], ["N"], refused, None) == []

    @pytest.mark.parametrize("verdict", [{"label_eligible": True}, {"label_eligible": "borderline"}, {}, {"label_eligible": None}])
    def test_an_eligible_borderline_unrecorded_or_unassessed_hit_nominates_as_it_always_did(self, verdict: dict[str, Any]) -> None:
        result = run([nrps("N")], mibig_top_hit=self.hit(**verdict))
        assert result.structure_route == B_HOMOLOGY and "iterative_nrps_signature:accession:BGC0000342" in codes(result)
        assert result.cores[0].iterative_risk == "signature"

    def test_borderline_is_read_by_the_one_function_every_other_reader_uses(self) -> None:
        from funsuite_bgc_np.consolidation.mibig_label import label_allows

        for value, allowed in ((True, True), ("borderline", True), (False, False), (None, None)):
            hit = self.hit(label_eligible=value)
            assert label_allows(hit) is allowed
            assert bool(routing.g3_nominators([nrps("N")], ["N"], hit, None)) is (allowed is not False)

    def test_the_ineligible_hit_is_set_aside_in_words_on_the_unknown_risk_reason_and_nowhere_else(self) -> None:
        refused = self.hit(label_eligible=False, label_reason="weak_small_reference", label_failed=["reference_below_min_genes"])
        result = run([nrps("N")], mibig_top_hit=refused)
        (unknown,) = [r for r in result.route_reasons if r.code == "iterative_risk_unknown"]
        assert unknown.gate == "G3" and unknown.message.startswith("no curated iterative NRPS matches this assembly line (the MIBiG hit BGC0000342.4")
        assert "holds N, but it may not name this BGC (weak_small_reference: the reference cluster has too few genes (reference_below_min_genes))" in unknown.message
        assert unknown.message.endswith("so it nominates nothing)")
        # a hit that is not set aside leaves the sentence byte for byte what it was
        for hit in (None, self.hit(), self.hit(label_eligible=True), {"accession": "BGC0000342.4", "label_eligible": False, "synteny_genes": []}):
            (plain,) = [r for r in run([nrps("N")], mibig_top_hit=hit).route_reasons if r.code == "iterative_risk_unknown"] or [None]
            if plain is not None:
                assert plain.message == "no curated iterative NRPS matches this assembly line"
        # an unlisted accession or one holding none of the group's genes is not "set aside": it never matched
        assert routing.g3_set_aside(["N"], {"accession": "BGC0000900.2", "label_eligible": False, "synteny_genes": [{"source_locus": "N"}]}) is None
        assert routing.g3_set_aside(["M"], refused) is None

    def test_the_other_nominators_are_not_judged_by_the_mibig_rule(self) -> None:
        """FunBGCeX's Similar BGC and the metallophore label are other sources: an ineligible MIBiG hit beside them changes nothing."""
        refused = self.hit(label_eligible=False)
        assert run([nrps("N")], mibig_top_hit=refused, funbgcs_similar_bgc=FunbgcsSimilarBgc(accession="FBGC00374")).structure_route == B_HOMOLOGY
        assert run([nrps("N"), make_core("E", "AS:NRP-metallophore")], mibig_top_hit=refused).structure_route == B_HOMOLOGY
        old = {"accession": "FBGC00374", "description": "SidD", "label_eligible": False}  # a pre-T134 FunBGCs entry in mibig_top_hit
        assert run([nrps("N")], mibig_top_hit=old).structure_route == B_HOMOLOGY

    #: The NRPS cores of the two Af293 BGCs whose top hit is an active entry of table G3a (read from the real Chemical Structure report
    #: of the 61-BGC consolidation: `cores[]` with `canonical_class` NRPS_MODULAR). Both BGCs route B_HOMOLOGY by the FunBGCs list (G3b).
    AF293_NRPS_CORES_UNDER_AN_ACTIVE_HIT = {"BGC_005_NC_007194.1": ["AFUA_1G17200"], "BGC_014_NC_007196.1": ["AFUA_3G03350", "AFUA_3G03420"]}

    def test_the_real_af293_hits_cannot_change_a_route(self) -> None:
        """The card's A/B on Af293's 27 top hits (``tests/fixtures/mibig_label``, each hit carrying the verdict of the rule as built).
        Two name an active entry (BGC0002710.2, both judged ``weak_small_reference``); the NRPS cores of those two BGCs are not among
        the hit's synteny genes, so the MIBiG nominator never fired for them with or without the verdict: no Af293 route moves."""
        from funsuite_bgc_np.consolidation.mibig_label import LabelRule, annotate_hit

        tops = json.loads((Path(__file__).parent / "fixtures" / "mibig_label" / "af293_top_hits.json").read_text(encoding="utf-8"))
        rule = LabelRule.from_defaults()
        assert len(tops) == 27
        active: dict[str, dict[str, Any]] = {}
        for top in tops:
            judged = annotate_hit(top["hit"], bgc_genes=top["genes"], core_genes=top["core_genes"], core_extent_genes=top["core_extent_genes"], rule=rule)
            if str(top["hit"]["accession"]).split(".")[0] in mapping.active_mibig_accessions():
                active[top["bgc_id"]] = judged
        assert sorted(active) == sorted(self.AF293_NRPS_CORES_UNDER_AN_ACTIVE_HIT)
        for bgc_id, judged in active.items():
            assert judged["accession"] == "BGC0002710.2" and judged["label_eligible"] is False and judged["label_reason"] == "weak_small_reference"
            paired = {gene["source_locus"] for gene in judged["synteny_genes"]}
            for core_tag in self.AF293_NRPS_CORES_UNDER_AN_ACTIVE_HIT[bgc_id]:
                assert core_tag not in paired, (bgc_id, core_tag)
                for hit in (judged, {k: v for k, v in judged.items() if not k.startswith("label_")}):
                    assert routing.g3_nominators([nrps(core_tag)], [core_tag], hit, None) == []
                    assert routing.g3_set_aside([core_tag], hit) is None  # it never matched: nothing to set aside

    def test_an_af293_ineligible_hit_with_its_genes_set_to_an_active_accession_is_set_aside(self) -> None:
        """The counterfactual on the same real records: give the weak sesterfisherol hit of BGC_044 an active accession and it is set aside."""
        from funsuite_bgc_np.consolidation.mibig_label import LabelRule, annotate_hit

        tops = {t["bgc_id"]: t for t in json.loads((Path(__file__).parent / "fixtures" / "mibig_label" / "af293_top_hits.json").read_text(encoding="utf-8"))}
        top = tops["BGC_044_NC_007199.1"]
        hit = {**top["hit"], "accession": "BGC0002710.2"}
        judged = annotate_hit(hit, bgc_genes=top["genes"], core_genes=top["core_genes"], core_extent_genes=top["core_extent_genes"], rule=LabelRule.from_defaults())
        assert judged["label_eligible"] is False
        paired = sorted({g["source_locus"] for g in judged["synteny_genes"]})
        assert paired and routing.g3_nominators([nrps(paired[0])], [paired[0]], hit, None)  # no verdict: nominates, as before T524
        assert routing.g3_nominators([nrps(paired[0])], [paired[0]], judged, None) == []
        assert "may not name this BGC" in (routing.g3_set_aside([paired[0]], judged) or "")


def nrps_never_reads_it_as_mibig(result: routing.RoutingResult) -> bool:
    return not any(code.startswith("iterative_nrps_signature:accession") for code in codes(result))


class TestG4TheRegion:
    def test_a_contig_edge_is_review(self) -> None:
        result = run([nrps("N", edge=True)])
        assert result.structure_route == REVIEW and "contig_edge" in codes(result)

    def test_no_antismash_region_is_review_because_the_edge_cannot_be_assessed(self) -> None:
        result = run([nrps("N", region=None)])
        assert result.structure_route == REVIEW and "no_antismash_region" in codes(result)
        assert "contig_edge" not in codes(result)

    def test_a_region_file_that_could_not_be_read_leaves_the_edge_unknown_and_is_review_too(self) -> None:
        core = nrps("N").model_copy(update={"contig_edge": None})  # region_file named, contig_edge unset: the file was unreadable
        result = run([core])
        assert result.structure_route == REVIEW and "no_antismash_region" in codes(result)

    def test_an_nrps_like_core_is_not_gated_by_g4(self) -> None:
        core = make_core("L", "FB:NRPS-like", order="A-T-R", region=None)
        assert run([core]).structure_route == A_PARTIAL
        assert run([make_core("L", "FB:NRPS-like", order="A-T-R", edge=True)]).structure_route == A_PARTIAL


class TestG5TheSubstrateCalls:
    def test_every_a_domain_needs_a_call_from_some_predictor(self) -> None:
        core = nrps("N")
        assert run([core], a_domains=lambda: a_domains_for("N", called=True)).structure_route == A_ASSEMBLE
        result = run([core], a_domains=lambda: a_domains_for("N", called=False))
        assert result.structure_route == REVIEW and "a_domain_uncalled" in codes(result)
        partly = a_domains_for("N", called=True)
        partly[1] = a_domains_for("N", called=False)[1]
        assert run([core], a_domains=lambda: partly).structure_route == REVIEW

    @pytest.mark.parametrize("tool", ["antiSMASH_NRPSPredictor", "Stachelhaus-NN", "MASPR"])
    def test_any_predictor_counts_and_its_confidence_is_not_read(self, tool: str) -> None:
        domain = ADomainFeature(
            domain_id="N_A0", locus_tag="N", domain_type="A", tool=tool, predicted_substrate=None,
            predictor_calls=[PredictorCall(tool=tool, substrate="Leu", confidence=None, rank=1)],
        )
        domains = [domain, domain.model_copy(update={"domain_id": "N_A1"})]
        assert run([nrps("N")], a_domains=lambda: domains).structure_route == A_ASSEMBLE

    def test_a_record_older_than_t227_is_read_by_its_headline_substrate(self) -> None:
        old = [
            ADomainFeature(domain_id="N_A0", locus_tag="N", domain_type="A", tool="antiSMASH_NRPSPredictor", predicted_substrate="Leu"),
            ADomainFeature(domain_id="N_A1", locus_tag="N", domain_type="A", tool="antiSMASH_NRPSPredictor", predicted_substrate="Unknown"),
        ]
        assert run([nrps("N")], a_domains=lambda: old).structure_route == REVIEW

    def test_the_domains_of_other_genes_and_pks_at_domains_are_not_this_lines(self) -> None:
        domains = a_domains_for("N") + a_domains_for("elsewhere", called=False)
        domains.append(ADomainFeature(domain_id="N_AT0", locus_tag="N", domain_type="AT", tool="antiSMASH_PKSPredictor"))
        assert run([nrps("N")], a_domains=lambda: domains).structure_route == A_ASSEMBLE

    def test_no_a_domain_record_at_all_is_uncalled_and_the_domains_are_fetched_only_when_g5_must_decide(self) -> None:
        assert "a_domain_uncalled" in codes(run([nrps("N")], a_domains=lambda: []))
        asked: list[int] = []

        def provider() -> list[ADomainFeature]:
            asked.append(1)
            return a_domains_for("N")

        run([nrps("N", 1)], a_domains=provider)  # G1 fails: nothing to decide
        run([nrps("N", edge=True)], a_domains=provider)  # G4 fails
        run([nrps("N")], a_domains=provider, mibig_top_hit={"accession": "BGC0000342.4", "synteny_genes": [{"source_locus": "N"}]})  # G3
        run([make_core("L", "FB:NRPS-like", order="A-T-R")], a_domains=provider)  # not an NRPS line
        run([make_core("K", "FB:HR-PKS")], a_domains=provider)
        assert asked == []
        run([nrps("N")], a_domains=provider)
        assert asked == [1]


class TestG6TheClassVote:
    @pytest.mark.parametrize(
        ("vote", "labels", "conflict"),
        [
            ("NRP", ["FB:NRPS-like"], False),
            ("NRP", ["AS:CDPS"], False),
            ("Terpene", ["FB:NRPS-like"], True),
            ("Terpene", ["FB:TC (Tri5)"], False),
            ("Terpene", ["FB:PPPS"], False),
            ("Polyketide", ["FB:HR-PKS"], False),
            ("Polyketide", ["FB:PKS-NRPS"], False),
            ("Polyketide", ["AS:betalactone"], True),
            ("RiPP", ["FB:RiPP PP"], False),
            ("RiPP", ["FB:HR-PKS"], True),
            ("Alkaloid", ["FB:PT (DMATS)"], False),
            ("Alkaloid", ["FB:ICS"], False),
            ("Saccharide", ["AS:oligosaccharide"], False),
            ("Saccharide", ["FB:HR-PKS"], True),
            ("Other", ["FB:HR-PKS"], False),
            ("Unknown-class", ["FB:HR-PKS"], False),
        ],
    )
    def test_a_vote_with_no_counterpart_among_the_routed_classes_is_flagged(self, vote: str, labels: list[str], conflict: bool) -> None:
        result = run([make_core("P", *labels, order="A-T-R" if "NRPS-like" in labels[0] else "")], class_votes=[vote])
        assert ("class_vote_conflict" in codes(result)) == conflict

    def test_a_conflict_is_review_for_an_assembly_candidate_and_only_a_flag_elsewhere(self) -> None:
        assert run([nrps("N")], class_votes=["Terpene"]).structure_route == REVIEW
        assert run([nrps("N")], class_votes=["NRP"]).structure_route == A_ASSEMBLE
        flagged = run([make_core("K", "FB:HR-PKS")], class_votes=["Terpene"])
        assert flagged.structure_route == B_HOMOLOGY and "class_vote_conflict" in codes(flagged)
        assert run([make_core("K", "FB:HR-PKS")], class_votes=["Terpene"]).structure_route == run([make_core("K", "FB:HR-PKS")]).structure_route

    def test_corefinder_votes_are_read_from_the_corefinder_evidence_only(self) -> None:
        def evidence(name: str, raw: str) -> ToolEvidence:
            return ToolEvidence(tool_name=name, original_id="r", start=1, end=2, raw_class=raw)

        votes = routing.corefinder_votes(
            [evidence("CoreFinder", "NRP"), evidence("antiSMASH_8", "NRPS"), evidence("corefinder", "Terpene, NRP"), evidence("FunBGCeX", "")]
        )
        assert votes == ["NRP", "Terpene"]


# ---------------------------------------------------------------------------------------------------------------------
# the failure-to-route table and the roll-up
# ---------------------------------------------------------------------------------------------------------------------


def candidate(**flaws: Any) -> routing.RoutingResult:
    """An NRPS line that passes every gate except the ones named in ``flaws``."""
    cores = [nrps("N", antismash=flaws.get("antismash", 2), funbgcex=flaws.get("funbgcex", 2), edge=flaws.get("edge", False),
                  region=None if flaws.get("no_region") else "scaf.region001.gbk")]
    kwargs: dict[str, Any] = {"class_votes": ["Terpene"] if flaws.get("vote") else []}
    if flaws.get("g3"):
        kwargs["funbgcs_similar_bgc"] = FunbgcsSimilarBgc(accession="FBGC00374")
    if flaws.get("uncalled"):
        kwargs["a_domains"] = lambda: a_domains_for("N", called=False)
    if flaws.get("unreadable"):
        kwargs["evidence_problem_files"] = ["scaf.region001.gbk"]
    return run(cores, **kwargs)


class TestFromFailuresToARoute:
    FLAWS = [
        ("g1_below", {"antismash": 1, "funbgcex": 1}, "module_count_below_min"),
        ("g1_disagree", {"antismash": 1, "funbgcex": 3}, "module_count_sources_disagree"),
        ("g1_none", {"antismash": None, "funbgcex": None}, "no_module_evidence"),
        ("g4_edge", {"edge": True}, "contig_edge"),
        ("g4_region", {"no_region": True}, "no_antismash_region"),
        ("g5", {"uncalled": True}, "a_domain_uncalled"),
        ("g6", {"vote": True}, "class_vote_conflict"),
        ("unreadable", {"unreadable": True}, "evidence_missing"),
    ]

    def test_nothing_wrong_is_a_candidate_for_assembly_with_the_three_facts_recorded(self) -> None:
        result = candidate()
        assert result.structure_route == A_ASSEMBLE
        assert bases(result)[:3] == ["integrity_not_assessed", "iterative_risk_unknown", "tailoring_not_modelled"]

    @pytest.mark.parametrize(("name", "flaw", "code"), FLAWS)
    def test_any_failed_gate_other_than_g3_is_review_with_its_code(self, name: str, flaw: dict[str, Any], code: str) -> None:
        result = candidate(**flaw)
        assert result.structure_route == REVIEW, name
        assert code in bases(result) and "iterative_nrps_signature" not in bases(result)

    @pytest.mark.parametrize(("name", "flaw", "code"), FLAWS)
    def test_g3_decides_over_any_other_failure_and_the_other_code_is_recorded(self, name: str, flaw: dict[str, Any], code: str) -> None:
        result = candidate(g3=True, **flaw)
        assert result.structure_route == B_HOMOLOGY, name
        assert "iterative_nrps_signature" in bases(result)
        if name not in ("g5", "unreadable"):  # G5 is read only when the other gates leave a route to decide
            assert code in bases(result), name

    def test_every_failing_code_is_recorded_not_only_the_first(self) -> None:
        result = candidate(antismash=1, funbgcex=1, edge=True, vote=True)
        assert {"module_count_below_min", "contig_edge", "class_vote_conflict"} <= set(bases(result))

    def test_the_reasons_name_their_gate(self) -> None:
        result = candidate(antismash=1, funbgcex=1, edge=True, vote=True)
        gates = {r.code.split(":")[0]: r.gate for r in result.route_reasons}
        assert (gates["module_count_below_min"], gates["contig_edge"], gates["class_vote_conflict"]) == ("G1", "G4", "G6")


def one_core_of(route: str) -> list[CoreEvidence]:
    return {
        A_ASSEMBLE: [nrps("N")],
        A_PARTIAL: [make_core("L", "FB:NRPS-like", order="A-T-R")],
        B_HOMOLOGY: [make_core("K", "FB:HR-PKS")],
        B_CLASS: [make_core("T", "FB:TC (Tri5)")],
        REVIEW: [make_core("B", "AS:betalactone")],
    }[route]


class TestTheRollUp:
    PRECEDENCE = [REVIEW, B_CLASS, B_HOMOLOGY, A_PARTIAL, A_ASSEMBLE]

    def test_every_subset_of_core_routes_rolls_up_to_the_first_of_the_precedence(self) -> None:
        for size in range(1, 6):
            for subset in itertools.combinations(self.PRECEDENCE, size):
                cores = [core for route in subset for core in one_core_of(route)]
                result = run(cores)
                expected = next(route for route in self.PRECEDENCE if route in subset)
                assert result.structure_route == expected, subset
                assert result.mixed_locus == (len(subset) > 1), subset
                assert sorted(c.structure_route for c in result.cores) == sorted(subset)

    def test_an_a_partial_core_never_raises_the_locus_and_lowers_an_assembly(self) -> None:
        assert run(one_core_of(B_HOMOLOGY) + one_core_of(A_PARTIAL)).structure_route == B_HOMOLOGY
        assert run(one_core_of(A_ASSEMBLE) + one_core_of(A_PARTIAL)).structure_route == A_PARTIAL

    def test_a_class_only_core_outranks_a_homology_core_the_meroterpenoid_pattern(self) -> None:
        result = run(one_core_of(B_HOMOLOGY) + one_core_of(B_CLASS))
        assert result.structure_route == B_CLASS and result.mixed_locus

    def test_a_locus_with_no_core_is_skip(self) -> None:
        result = run([])
        assert (result.structure_route, result.cores, result.mixed_locus, codes(result)) == (SKIP, [], False, ["no_core_enzyme"])


NON_SCAFFOLD = {
    "dmats": ("FB:PT (DMATS)", B_CLASS),
    "pt": ("FB:PT (UbiA)", REVIEW),
    "ppps": ("FB:PPPS", SKIP),
    "primary": ("AS:fatty_acid", SKIP),
}


class TestNonScaffoldCores:
    @pytest.mark.parametrize("scaffold", [A_ASSEMBLE, A_PARTIAL, B_HOMOLOGY, B_CLASS])
    def test_beside_a_scaffold_forming_core_they_are_left_out_of_the_roll_up(self, scaffold: str) -> None:
        base = run(one_core_of(scaffold))
        for names in itertools.chain.from_iterable(itertools.combinations(NON_SCAFFOLD, n) for n in range(1, 5)):
            extra = [make_core(f"X{i}", NON_SCAFFOLD[name][0]) for i, name in enumerate(names)]
            result = run(one_core_of(scaffold) + extra)
            assert result.structure_route == base.structure_route, names
            assert result.mixed_locus is False
            routed = {c.locus_tag: c for c in result.cores}
            for i, name in enumerate(names):
                assert "excluded_from_roll_up" in codes(routed[f"X{i}"]), name
                assert not routed[f"X{i}"].contributions[0].scaffold_forming

    def test_alone_each_gives_the_locus_its_own_route(self) -> None:
        for name, (spec, route) in NON_SCAFFOLD.items():
            assert run([make_core("X", spec)]).structure_route == route, name

    def test_several_lone_kinds_combine_as_review_then_class_only_then_skip(self) -> None:
        """The approved text leaves this case open (none of the 116 BGCs has it); T228 takes the roll-up's precedence."""
        for names in itertools.chain.from_iterable(itertools.combinations(NON_SCAFFOLD, n) for n in range(2, 5)):
            routes = [NON_SCAFFOLD[name][1] for name in names]
            expected = next(r for r in (REVIEW, B_CLASS, SKIP) if r in routes)
            result = run([make_core(f"X{i}", NON_SCAFFOLD[name][0]) for i, name in enumerate(names)])
            assert result.structure_route == expected, names
            assert result.mixed_locus is False


class TestRiPP:
    def test_a_precursor_orf_gives_a_partial_route_and_none_gives_review(self) -> None:
        precursor = make_core("P", "FB:RiPP PP")
        assert run([precursor]).structure_route == A_PARTIAL
        enzymes = make_core("E", "AS:fungal-RiPP")
        alone = run([enzymes])
        assert alone.structure_route == REVIEW and "no_precursor_orf" in codes(alone)
        together = run([precursor, enzymes])
        assert together.structure_route == A_PARTIAL and {c.structure_route for c in together.cores} == {A_PARTIAL}

    def test_the_bacterial_type_ripp_rules_are_review_even_beside_a_precursor(self) -> None:
        assert run([make_core("R", "AS:RiPP-like")]).structure_route == REVIEW
        assert run([make_core("R", "AS:lassopeptide"), make_core("P", "FB:RiPP PP")]).structure_route == REVIEW


# ---------------------------------------------------------------------------------------------------------------------
# properties
# ---------------------------------------------------------------------------------------------------------------------


class TestProperties:
    def test_no_core_reaches_a_assemble_without_g1_to_g6(self) -> None:
        """An independent oracle over a grid of every combination of the gate inputs."""
        counts = [None, 0, 1, 2, 3]
        total = 0
        for antismash, funbgcex in itertools.product(counts, counts):
            for edge, region in ((False, True), (True, True), (None, False)):
                for signal in (None, "label", "accession", "funbgcs"):
                    for called in ("all", "some", "none"):
                        for vote in (None, "NRP", "Terpene"):
                            for unreadable in (False, True):
                                total += 1
                                core = nrps("N", antismash=antismash, funbgcex=funbgcex, edge=edge, region="scaf.gbk" if region else None)
                                cores = [core, make_core("E", "AS:NRP-metallophore")] if signal == "label" else [core]
                                domains = a_domains_for("N", called=called != "none")
                                if called == "some":
                                    domains[0] = a_domains_for("N", called=False)[0]
                                result = run(
                                    cores,
                                    a_domains=lambda domains=domains: domains,
                                    mibig_top_hit=({"accession": "BGC0000342.4", "synteny_genes": [{"source_locus": "N"}]} if signal == "accession" else None),
                                    funbgcs_similar_bgc=(FunbgcsSimilarBgc(accession="FBGC00374") if signal == "funbgcs" else None),
                                    class_votes=[vote] if vote else [],
                                    evidence_problem_files=["f"] if unreadable else [],
                                )
                                seen = {antismash, funbgcex} - {None}
                                modules = antismash if antismash is not None else funbgcex
                                g1 = bool(seen) and len(seen) == 1 and (modules or 0) >= 2
                                g4 = region and not edge
                                g5 = called == "all"
                                g6 = vote != "Terpene"
                                everything = g1 and signal is None and g4 and g5 and g6 and not unreadable
                                got = next(c for c in result.cores if c.locus_tag == "N").structure_route
                                assert (got == A_ASSEMBLE) == everything, (antismash, funbgcex, edge, region, signal, called, vote, unreadable, got)
                                if signal is not None:
                                    assert got == B_HOMOLOGY
                                elif not everything:
                                    assert got == REVIEW
        assert total == 5 * 5 * 3 * 4 * 3 * 3 * 2

    def test_routing_never_changes_bgc_type_boundaries_or_consensus_class(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for case in CASES:
            cores = [CoreEvidence.model_validate(c) for c in case["cores"]]
            domains = [ADomainFeature.model_validate(d) for d in case["a_domains"]]
            bgc = ConsolidatedBGC(
                consolidated_id=case["bgc"], scaffold="s", consensus_class=case["consensus_class"], consensus_tier="High",
                max_start=11, max_end=99, mobilome=MobilomeContext(), cassis_boundaries=(12, 98),
            )
            before = bgc.model_dump(exclude={"structure_prediction"})
            with_evidence(monkeypatch, cores)
            with mock.patch.object(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, calls=domains, **k: calls):
                prediction = ChemicalStructurePredictor().predict_bgc(bgc, skip_raichu=True, skip_bgc_map=True)
            assert bgc.model_dump(exclude={"structure_prediction"}) == before, case["case"]
            assert prediction.consensus_class == case["consensus_class"] and prediction.structure_route is not None

    def test_a_core_no_label_names_is_review_not_a_silent_skip(self) -> None:
        """The harvest nominates a core by a label, so this cannot come from it; if it does it is not hidden."""
        result = run([make_core("N")])
        (core,) = result.cores
        assert result.structure_route == REVIEW and core.structure_route == REVIEW and core.canonical_class == "OTHER"
        assert "unclassified_label:none" in codes(result)


# ---------------------------------------------------------------------------------------------------------------------
# the reason that decided the route (T240)
# ---------------------------------------------------------------------------------------------------------------------

#: ``case -> (code, core)`` of the reason that decides its route, on the 21 real cases of the fixture (the real reasons: the
#: other 95 BGCs of the host are covered by the stored-record oracle of ``tests/test_tool_scope.py``). ``CHANGED`` lists the
#: ones whose first reason is not that one.
DECIDING = {
    "demo2_BGC_001_icsbgc_only": ("no_core_enzyme", None),
    "demo_BGC_002_ripp_only": ("class_route", "AFUA_6G00690"),
    "demo_BGC_003_nrps_like": ("class_route", "AFUA_6G03480"),
    "demo_BGC_005_lone_pt_ubia": ("lone_tailoring_prenyltransferase", "AFUA_6G07240"),
    "demo_BGC_007_nrps_and_terpene": ("class_route", "AFUA_6G09770"),
    "demo_BGC_008_collinear_nrps": ("class_route", "AFUA_6G12050"),
    "demo_BGC_009_hrpks_terpene_pt": ("class_route", "AFUA_6G13950"),
    "gcf_BGC_003_corefinder_only": ("no_core_enzyme", None),
    "gcf_BGC_014_dmats_pt_excluded": ("class_route", "A1O5_01371"),
    "gcf_BGC_015_betalactone": ("bacterial_type_profile", "A1O5_01776"),
    "gcf_BGC_019_metallophore": ("iterative_nrps_signature:label:NRP-metallophore", None),
    "gcf_BGC_028_ics_and_nrps_like": ("class_route", "A1O5_05364"),
    "gcf_BGC_049_terpene_precursor_ppps": ("no_scaffold_forming_core", None),
    "gcf_BGC_052_sidd_orthologue": ("iterative_nrps_signature:funbgcs:FBGC00374", None),
    "gcf_BGC_054_nrps_vs_nrps_like": ("class_route", "A1O5_11141"),
    "rick_BGC_003_hrpks_pkslike": ("class_route", "RICKED_000309"),
    "rick_BGC_006_nrpks_terpene": ("class_route", "RICKED_000714"),
    "rick_BGC_007_fused_pks_nrps": ("class_route", "RICKED_000925"),
    "rick_BGC_008_ppps_only": ("no_scaffold_forming_core", None),
    "rick_BGC_014_hrpks_ripp": ("class_route", "RICKED_003353"),
    "rick_BGC_027_metallophore": ("iterative_nrps_signature:label:NRP-metallophore", None),
}
CHANGED = {
    "demo_BGC_007_nrps_and_terpene",
    "demo_BGC_008_collinear_nrps",
    "demo_BGC_009_hrpks_terpene_pt",
    "gcf_BGC_014_dmats_pt_excluded",
    "gcf_BGC_028_ics_and_nrps_like",
    "gcf_BGC_054_nrps_vs_nrps_like",
    "rick_BGC_014_hrpks_ripp",
}


def core_routes(result: routing.RoutingResult) -> list[routing.CoreRoute]:
    return [routing.CoreRoute(core.structure_route, core.route_reasons) for core in result.cores]


def decided_by(result: routing.RoutingResult) -> routing.RouteReason | None:
    return routing.deciding_reason(result.structure_route, result.route_reasons, core_routes(result))


class TestTheReasonThatDecidedTheRoute:
    """T240: ``explains_route`` is the one statement of which reason can be why a locus has its route; ``bypass_reason`` words
    a bypassed record from it, and Chemical Classification and Bioactivity & Properties carry the first of them (``deciding_reason``)."""

    def test_the_table_covers_the_fixture(self) -> None:
        assert set(DECIDING) == set(CASE)

    @pytest.mark.parametrize("name", sorted(DECIDING))
    def test_a_real_case_is_decided_by_the_reason_the_table_names(self, name: str) -> None:
        result = route_case(name)
        reason = decided_by(result)
        assert reason is not None
        assert (reason.code, reason.core) == DECIDING[name], name
        assert reason in result.route_reasons  # one of the record's entries, never a built one
        assert (reason != result.route_reasons[0]) == (name in CHANGED), name

    @pytest.mark.parametrize("name", sorted(DECIDING))
    def test_the_stored_record_gives_the_same_reason_as_the_result(self, name: str) -> None:
        from funsuite_bgc_np import tool_scope

        result = route_case(name)
        stored = json.loads(
            json.dumps(
                {
                    "structure_route": result.structure_route,
                    "route_reasons": [r.model_dump() for r in result.route_reasons],
                    "cores": [c.model_dump() for c in result.cores],
                }
            )
        )
        assert tool_scope.carried_route(stored).reason == decided_by(result)

    @pytest.mark.parametrize("name", sorted(DECIDING))
    def test_bypass_reason_is_the_messages_of_the_same_explaining_reasons(self, name: str) -> None:
        result = route_case(name)
        explaining = routing.explaining_reasons(result.structure_route, result.route_reasons, core_routes(result))
        messages = list(dict.fromkeys(r.message.strip().rstrip(".") for r in explaining if r.message.strip()))
        assert routing.bypass_reason(result) == ("; ".join(messages) if messages else f"Structure route {result.structure_route}")
        # the deciding reason is the first of them (T242: the gate-6 flag is in neither, so no exception is left to make)
        decided = decided_by(result)
        assert decided is not None
        assert decided == (explaining[0] if explaining else result.route_reasons[0])

    @pytest.mark.parametrize("code", sorted(routing.INFORMATIONAL_CODES))
    def test_a_code_that_only_records_a_fact_or_a_flag_explains_no_route(self, code: str) -> None:
        for route in mapping.ROUTES:
            assert not routing.explains_route(routing.RouteReason(code=code, message=f"x: {route}"), route)

    def test_a_class_line_explains_the_route_only_when_it_ends_in_it(self) -> None:
        line = routing.RouteReason(code="class_route", core="G", message="antiSMASH T1PKS -> PKS_HR: B_HOMOLOGY")
        assert routing.explains_route(line, B_HOMOLOGY)
        assert not any(routing.explains_route(line, route) for route in mapping.ROUTES if route != B_HOMOLOGY)
        assert routing.explains_route(routing.RouteReason(code="module_count_below_min", gate="G1", message="1 A-T module"), REVIEW)

    def test_a_vote_that_makes_an_assembly_line_review_decides_and_one_beside_another_route_does_not(self) -> None:
        failed = run([nrps("N")], class_votes=["Terpene"])
        assert failed.structure_route == REVIEW
        decided = decided_by(failed)
        assert decided is not None and decided.code == "class_vote_conflict" and "a flag" not in decided.message
        flagged = run([make_core("K", "FB:HR-PKS")], class_votes=["Terpene"])
        assert flagged.structure_route == B_HOMOLOGY and "class_vote_conflict" in codes(flagged)
        assert flagged.route_reasons[0].code == "class_vote_conflict" and "a flag" in flagged.route_reasons[0].message
        beside = decided_by(flagged)
        assert beside is not None and (beside.code, beside.core) == ("class_route", "K")

    def test_a_flag_beside_a_review_that_another_reason_decided_does_not_decide(self) -> None:
        result = run([make_core("B", "AS:betalactone")], class_votes=["Terpene"])
        assert result.structure_route == REVIEW
        assert result.route_reasons[0].code == "class_vote_conflict"
        decided = decided_by(result)
        assert decided is not None and decided.code == "bacterial_type_profile"

    def test_a_signature_of_a_lower_route_core_does_not_decide_a_higher_route_locus(self) -> None:
        # an iterative NRPS (the metallophore label: B_HOMOLOGY) listed before a terpene synthase (B_CLASS): the locus is B_CLASS,
        # the signature explains the NRPS core only, and the stored cores' routes are what tell it (the flat list alone could not)
        result = run(
            [
                make_core("N1", "AS:NRPS", "AS:NRP-metallophore", order="A-T-C-A-T-CT", antismash=2, funbgcex=2, start=100),
                make_core("T", "AS:terpene", start=50_000),
            ]
        )
        assert result.structure_route == B_CLASS
        assert by_tag(result)["N1"].structure_route == B_HOMOLOGY
        assert result.route_reasons[0].code.startswith("iterative_nrps_signature")  # what the flat reading would carry
        decided = decided_by(result)
        assert decided is not None and (decided.code, decided.core) == ("class_route", "T")

    def test_no_sentence_of_a_real_case_carries_the_locus_level_gate_6_flag(self) -> None:
        """T242 (option 2, answered 2026-10-16): the flag is in the record's `route_reasons`, never in the explaining ones."""
        flag = "a flag; the route is unchanged"
        flagged = [name for name in sorted(DECIDING) if any(flag in r.message for r in route_case(name).route_reasons)]
        assert flagged  # the fixtures hold the flag on GCF BGC_028 (ICS beside CoreFinder's Terpene), so this test reads something
        for name in flagged:
            result = route_case(name)
            assert not any(r.code == "class_vote_conflict" for r in routing.explaining_reasons(result.structure_route, result.route_reasons, core_routes(result)))
            assert flag not in routing.bypass_reason(result) and "CoreFinder named" not in routing.bypass_reason(result), name

    @pytest.mark.parametrize(
        ("cores", "expected"),
        [
            # the class decided: B_HOMOLOGY, B_CLASS and A_PARTIAL loci say their class line only
            ([("K", "FB:HR-PKS")], "FunBGCeX HR-PKS -> PKS_HR: B_HOMOLOGY"),
            ([("T", "AS:terpene")], "antiSMASH terpene -> TERPENE_SYNTHASE: B_CLASS"),
            # the bacterial-type profile decided: REVIEW, with the flag beside it
            ([("B", "AS:betalactone")], "antiSMASH betalactone -> OTHER_BACTERIAL_TYPE: REVIEW"),
        ],
    )
    def test_the_sentence_of_a_locus_beside_the_flag_is_the_class_line_alone(self, cores: list[tuple[str, str]], expected: str) -> None:
        result = run([make_core(tag, label) for tag, label in cores], class_votes=["Terpene"] if cores[0][0] != "T" else ["Polyketide"])
        assert result.route_reasons[0].code == "class_vote_conflict" and "a flag" in result.route_reasons[0].message
        assert routing.bypass_reason(result) == expected

    def test_a_vote_that_failed_the_assembly_line_stays_in_the_sentence(self) -> None:
        failed = run([nrps("N")], class_votes=["Terpene"])
        assert failed.structure_route == REVIEW
        sentence = routing.bypass_reason(failed)
        assert sentence.startswith("CoreFinder named Terpene, which no routed class of this locus matches") and "a flag" not in sentence
        # ... because a core lists it: the same entry is on the line's cores and at the head of the record's list
        assert any(r.code == "class_vote_conflict" for core in failed.cores for r in core.route_reasons)

    def test_the_flag_is_read_by_where_it_stands_and_not_by_its_words(self) -> None:
        flag = routing.RouteReason(code="class_vote_conflict", gate="G6", message="CoreFinder named Terpene (a flag; the route is unchanged)")
        listed = routing.RouteReason(code="class_vote_conflict", gate="G6", core="N", message="CoreFinder named Terpene (a flag; the route is unchanged)")
        plain = routing.RouteReason(code="class_vote_conflict", gate="G6", message="CoreFinder named Terpene")  # no "flag" in its words
        fact = routing.RouteReason(code="no_core_enzyme", message="nothing")
        assert routing.explaining_reasons(REVIEW, [plain], []) == []
        # at the locus level (no core lists it) it explains nothing; with no cores recorded every conflict is read so
        assert routing.explaining_reasons(REVIEW, [flag, fact], []) == [fact]
        assert routing.explaining_reasons(REVIEW, [flag], [routing.CoreRoute(B_CLASS, [])]) == []
        # a core that lists it, whatever its words, is the gate that made the line REVIEW
        assert routing.explaining_reasons(REVIEW, [flag, listed], [routing.CoreRoute(REVIEW, [listed])]) == [listed]
        assert routing.explaining_reasons(B_CLASS, [flag, listed], [routing.CoreRoute(REVIEW, [listed])]) == []  # that core is REVIEW, the locus is not

    def test_no_reason_at_all_gives_none_and_one_that_explains_nothing_gives_the_first(self) -> None:
        assert routing.deciding_reason(SKIP, [], []) is None
        only_facts = [routing.RouteReason(code="integrity_not_assessed", message="a"), routing.RouteReason(code="iterative_risk_unknown", message="b")]
        assert routing.deciding_reason(A_ASSEMBLE, only_facts) is only_facts[0]


# ---------------------------------------------------------------------------------------------------------------------
# the record beside the old gate
# ---------------------------------------------------------------------------------------------------------------------

FIXTURE_SAMPLES = {"NC_007199.1": "NC_007199.1", "GCF_000585535.1": "GCF_000585535.1", "Rickiella_edulis": "Rickiella_edulis"}
ROUTE_KEYS = {"structure_route", "route_reasons", "mixed_locus", "tailoring_modelled", "route_method"}
CORE_ROUTE_KEYS = {"canonical_class", "structure_route", "route_reasons", "contributions", "iterative_risk", "tailoring_modelled", "route_method"}


def fixture_bgc(sample: str, prefix: str) -> ConsolidatedBGC:
    excerpt = json.loads((FIXTURES / sample / "consolidated_excerpt.json").read_text(encoding="utf-8"))
    (record,) = [b for b in excerpt["bgcs"] if b["consolidated_id"].startswith(prefix + "_")]
    return ConsolidatedBGC.model_validate(record)


#: The A-domain carrying genes of the fixture BGCs whose route needs gate G5. The fixtures are excerpts of the region
#: GenBank files and the FunBGCeX table, not of antiSMASH's 10 MB JSON that holds the substrate calls, so these tests
#: stand the calls in (every A domain of these genes called), as the real run has them.
A_DOMAIN_GENES = {
    "BGC_007": ("AFUA_6G09610", "AFUA_6G09660"),
    "BGC_008": ("AFUA_6G12050", "AFUA_6G12080"),
    "BGC_052": ("A1O5_12947",),
    "BGC_027": ("RICKED_008325",),
}


def with_calls(*genes: str):
    """Patch the specificity step so that every A domain of ``genes`` is called by antiSMASH, as in the real JSON."""
    return mock.patch.object(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: a_domains_for(*genes))


def predict(sample: str, prefix: str, **kwargs: Any) -> TierAStructurePrediction:
    with with_calls(*A_DOMAIN_GENES.get(prefix, ())):
        return _predict(sample, prefix, **kwargs)


def _predict(sample: str, prefix: str, **kwargs: Any) -> TierAStructurePrediction:
    from funsuite_bgc_np.routing_evidence import RoutingEvidenceSources

    return ChemicalStructurePredictor().predict_bgc(
        fixture_bgc(sample, prefix),
        antismash_dir=FIXTURES / sample / "antismash",
        routing_sources=RoutingEvidenceSources(FIXTURES / sample / "antismash", FIXTURES / sample / "funbgcex"),
        **({"skip_raichu": True, "skip_bgc_map": True} | kwargs),
    )


def without_route(record: TierAStructurePrediction) -> dict[str, Any]:
    data = record.model_dump()
    for key in ROUTE_KEYS:
        data.pop(key)
    for core in data["cores"] or []:
        for key in CORE_ROUTE_KEYS:
            core.pop(key)
    return data


class TestTheRecordFollowsTheRoute:
    """T233: the route decides the engines; ``tractability_tier`` is its derived alias; the cores and the route are what T228 recorded."""

    @pytest.mark.parametrize(
        ("sample", "prefix", "route", "mixed", "tier"),
        [
            ("NC_007199.1", "BGC_001", B_CLASS, False, "Bypassed"),
            ("NC_007199.1", "BGC_007", B_CLASS, True, "Bypassed"),  # two assembled NRPS cores in a class-only locus: no engine
            ("NC_007199.1", "BGC_008", A_ASSEMBLE, False, "Tier A"),
            ("NC_007199.1", "BGC_009", B_CLASS, True, "Bypassed"),
            ("GCF_000585535.1", "BGC_028", B_CLASS, True, "Bypassed"),
            ("GCF_000585535.1", "BGC_052", B_HOMOLOGY, False, "Bypassed"),  # was Tier A under the gate
            ("Rickiella_edulis", "BGC_008", SKIP, False, "Bypassed"),
            ("Rickiella_edulis", "BGC_027", B_HOMOLOGY, False, "Bypassed"),  # was Tier A under the gate
        ],
    )
    def test_the_route_is_recorded_from_the_real_evidence_and_the_alias_follows_it(
        self, sample: str, prefix: str, route: str, mixed: bool, tier: str
    ) -> None:
        record = predict(sample, prefix)
        assert (record.structure_route, record.mixed_locus, record.tractability_tier) == (route, mixed, tier)
        assert record.tractability_tier == routing.tractability_tier_for(record.structure_route)
        assert record.route_method == routing.ROUTE_METHOD and record.tailoring_modelled is False
        assert record.route_reasons and all(core.route_method == routing.ROUTE_METHOD for core in record.cores or [])
        assert record.status == (
            "Eligible - Processed" if tier == "Tier A" else "Bypassed - Non-tractable assembly line"
        )  # the spelling of the old statuses is kept

    @pytest.mark.parametrize(("sample", "prefix"), [("NC_007199.1", "BGC_007"), ("NC_007199.1", "BGC_009"), ("Rickiella_edulis", "BGC_027")])
    def test_a_record_that_no_engine_ran_for_holds_nothing_an_engine_writes(self, sample: str, prefix: str) -> None:
        """B_CLASS (mixed with two assembled NRPS cores), B_CLASS and B_HOMOLOGY: no domain, monomer, SMILES, SVG or score,
        and the evidence the route read is kept."""
        record = predict(sample, prefix)
        assert record.tractability_tier == "Bypassed" and record.structure_route != A_ASSEMBLE
        assert record.a_domains == [] and record.predicted_monomer_sequence == [] and record.predicted_structure_smiles is None
        assert record.raichu_details == {} and record.raichu_product_svg is None and record.raichu_pathway_svg is None
        assert record.method is None and record.structure_completeness is None and record.bgc_map_match_score is None
        assert record.structure_source == "none" and record.cores
        assert "reason" in record.metadata and "tools_executed" not in record.metadata

    def test_a_mixed_locus_runs_no_engine_on_its_assembled_cores(self) -> None:
        """Decision item 5: demo BGC_007 has two A_ASSEMBLE NRPS cores and a terpene synthase (locus B_CLASS): the A-domain
        calls gate G5 needed are computed in process and are not recorded, and RAIChU is never asked."""
        asked: list[str] = []

        def calls(self: Any, bgc_: Any, mf: Any, engine: str, data: Any, **kw: Any) -> list[ADomainFeature]:
            asked.append(engine)
            return a_domains_for(*A_DOMAIN_GENES["BGC_007"])

        with mock.patch.object(ChemicalStructurePredictor, "_specificity_domains", calls), mock.patch(
            "funsuite_bgc_np.chemical_structure.RaichuRunner.predict_structure",
            side_effect=AssertionError("RAIChU must not run for a mixed locus"),
        ):
            record = _predict("NC_007199.1", "BGC_007", skip_raichu=False)
        assert record.structure_route == B_CLASS and record.mixed_locus
        assert [c.structure_route for c in record.cores or [] if c.canonical_class == "NRPS_MODULAR"] == [A_ASSEMBLE, A_ASSEMBLE]
        assert asked == ["ensemble"]  # G5 read them ...
        assert record.a_domains == [] and record.predicted_structure_smiles is None  # ... and nothing was recorded or drawn

    def test_an_assembled_locus_keeps_every_field_the_gate_wrote(self) -> None:
        """Demo BGC_008, the one A_ASSEMBLE: the A-domain calls, the monomers and the engines are those of the old Tier A record."""
        record = predict("NC_007199.1", "BGC_008")
        assert record.structure_route == A_ASSEMBLE and record.tractability_tier == "Tier A"
        assert [d.locus_tag for d in record.a_domains] == ["AFUA_6G12050"] * 2 + ["AFUA_6G12080"] * 2
        assert record.predicted_monomer_sequence == ["Leu"] * 4
        assert record.metadata["tools_executed"] == [STACHELHAUS_NN_TOOL]  # skip_raichu: RAIChU is not listed
        assert record.structure_source == "none"  # nothing was assembled with --skip-raichu

    def test_the_route_is_independent_of_the_requested_engine_for_the_cheap_predictors(self) -> None:
        records = {
            engine: predict("NC_007199.1", "BGC_008", engine=engine) for engine in ("ensemble", "antismash", "raichu")
        }
        assert {r.structure_route for r in records.values()} == {A_ASSEMBLE}
        assert all(r.cores == records["ensemble"].cores and r.route_reasons == records["ensemble"].route_reasons for r in records.values())

    def test_an_unclassified_label_is_review_with_a_warning_on_the_record_and_the_report(self, monkeypatch: pytest.MonkeyPatch) -> None:
        cores = [CoreEvidence.model_validate(json.loads(c.model_dump_json())) for c in predict("NC_007199.1", "BGC_009").cores or []]
        cores[0].source_labels.append(CoreSourceLabel(tool=AS, label="a-rule-of-antismash-9", original_id="r"))
        with_evidence(monkeypatch, cores)
        predictor = ChemicalStructurePredictor()
        record = predictor.predict_bgc(fixture_bgc("NC_007199.1", "BGC_009"), skip_raichu=True, skip_bgc_map=True)
        assert record.structure_route == REVIEW and record.tractability_tier == "Bypassed"
        (warning,) = record.metadata["chemical_structure_warnings"]
        assert warning["stage"] == "routing-mapping" and "a-rule-of-antismash-9" in warning["message"]
        assert predictor.chemical_structure_warnings == [warning]

    def test_a_failure_of_the_route_is_recorded_and_no_engine_runs_for_it(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from funsuite_bgc_np import chemical_structure

        predictor = ChemicalStructurePredictor()
        bgc = fixture_bgc("NC_007199.1", "BGC_008")
        with_evidence(monkeypatch, [nrps("N1")])
        with mock.patch.object(chemical_structure, "route_locus", side_effect=ValueError("the table is gone")):
            record = predictor.predict_bgc(bgc, skip_bgc_map=True)
        (warning,) = record.metadata["chemical_structure_warnings"]
        assert warning["stage"] == "routing" and "the table is gone" in warning["message"] and "no engine ran" in warning["message"]
        assert record.structure_route is None  # empty, not a wrong value
        assert record.tractability_tier == "Bypassed" and record.a_domains == [] and record.predicted_structure_smiles is None
        assert record.metadata["reason"] == chemical_structure.TractabilityGate.REASON_ROUTE_FAILED
        assert predictor.chemical_structure_warnings == [warning]

    def test_the_report_counts_the_routes_and_names_the_table_and_the_parameters(self, tmp_path: Path) -> None:
        import shutil

        sample = tmp_path / "NC_007199.1"
        (sample / "consolidated").mkdir(parents=True)
        excerpt = json.loads((FIXTURES / "NC_007199.1" / "consolidated_excerpt.json").read_text(encoding="utf-8"))
        excerpt.setdefault("created_at", "2026-10-08T00:00:00+00:00")
        (sample / "consolidated" / "fungi_bgc_consolidated.json").write_text(json.dumps(excerpt), encoding="utf-8")
        shutil.copytree(FIXTURES / "NC_007199.1" / "antismash", sample / "antismash")
        shutil.copytree(FIXTURES / "NC_007199.1" / "funbgcex", sample / "funbgcex")
        report = ChemicalStructurePredictor().process_sample(
            sample / "consolidated" / "fungi_bgc_consolidated.json",
            output_path=sample / "chemical_structure" / "chemical_structure.json",
            skip_raichu=True,
            skip_bgc_map=True,
        )
        assert report.route_counts is not None and set(report.route_counts) == set(mapping.ROUTES)
        assert sum(report.route_counts.values()) == report.total_bgcs == len(report.predictions)
        assert report.route_counts == {r: sum(1 for p in report.predictions if p.structure_route == r) for r in mapping.ROUTES}
        routing_record = report.routing
        assert routing_record is not None
        assert (routing_record.mapping_sha256, routing_record.iterative_list_sha256) == (mapping.MAPPING_SHA256, mapping.ITERATIVE_LIST_SHA256)
        assert (routing_record.min_at_modules, routing_record.assembly_cap) == (2, 8)
        assert routing_record.method == routing.ROUTE_METHOD and routing_record.mapping_source == mapping.MAPPING_SOURCE
        on_disk = json.loads((sample / "chemical_structure" / "chemical_structure.json").read_text(encoding="utf-8"))
        assert on_disk["routing"]["mapping_sha256"] == mapping.MAPPING_SHA256
        assert on_disk["route_counts"] == report.route_counts

    def test_an_unset_route_stays_unset_and_a_report_written_by_this_version_round_trips(self) -> None:
        core = CoreEvidence(locus_tag="L")  # a T227 core: no route field is set
        assert (core.canonical_class, core.structure_route, core.iterative_risk, core.contributions, core.route_reasons) == (None, None, None, [], [])
        # and a report written by this version round-trips with its route
        routed = predict("NC_007199.1", "BGC_007")
        again = TierAStructurePrediction.model_validate_json(routed.model_dump_json())
        assert again == routed
