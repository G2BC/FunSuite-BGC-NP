"""The scoping rule of Steps 3 and 4 and what they carry of the Step 2 route (T230; decisions D1, D4, D11, D12, D14).

Pure unit tests of ``funsuite_bgc_np.tool_scope``. The behaviour of the two steps on top of it is in
``tests/test_step3.py`` (``TestStructureRouteInStep3``) and ``tests/test_step4.py`` (``TestStructureRouteInStep4``).
"""

from __future__ import annotations

import typing

import pytest

from funsuite_bgc_np import routing_mapping, structure_routing, tool_scope
from funsuite_bgc_np.consolidation.models import (
    BioactivityProperties,
    ChemicalClassification,
    RouteReason,
    StructureCompleteness,
    StructureRoute,
)
from funsuite_bgc_np.structure_completeness import TOOLKIT_PIKACHU, assess_structure
from funsuite_bgc_np.tool_scope import (
    NOT_RECORDED,
    ROUTE_WITH_STRUCTURE,
    ROUTES,
    RouteCarry,
    carried_route,
    count_route_withheld,
    reaches_compound_tools,
    route_withheld_reason,
)

WHOLE = "NCC(=O)NC(C)C(=O)O"
FRAGMENT = "OC(=O)C[*]"


def _flag(smiles: str) -> StructureCompleteness:
    flag = assess_structure(smiles, toolkit=TOOLKIT_PIKACHU)
    assert flag is not None
    return flag


class TestTheVocabularyIsTheStepTwoOne:
    def test_the_six_routes_are_the_ones_step_2_records(self) -> None:
        assert ROUTES == routing_mapping.ROUTES == typing.get_args(StructureRoute)
        assert ROUTE_WITH_STRUCTURE == structure_routing.A_ASSEMBLE == ROUTES[0]

    def test_the_two_sources_are_the_ones_step_2_records(self) -> None:
        from funsuite_bgc_np.consolidation.models import TierAStructurePrediction

        annotation = TierAStructurePrediction.model_fields["structure_source"].annotation
        assert set(tool_scope.SOURCES) == {a for a in typing.get_args(typing.get_args(annotation)[0])}
        assert set(tool_scope.SOURCES) == {structure_routing.STRUCTURE_ASSEMBLED, structure_routing.STRUCTURE_NONE}

    def test_a_record_of_step_3_and_of_step_4_has_the_three_fields_with_the_step_2_types(self) -> None:
        for model in (ChemicalClassification, BioactivityProperties):
            fields = model.model_fields
            assert fields["structure_route"].default is None and fields["structure_source"].default is None
            assert fields["structure_route_reason"].default is None
            assert fields["structure_route_reason"].annotation == RouteReason | None


class TestWhichToolsSeeWhat:
    """Compound-level tools run on a non-empty, non-partial SMILES only; BGC-level tools on every route."""

    def test_the_compound_level_consumers_are_the_ones_that_withhold(self) -> None:
        from funsuite_bgc_np import structure_completeness as sc

        assert tool_scope.STEP3_COMPOUND_TOOLS == (sc.CONSUMER_NPCLASSIFIER, sc.CONSUMER_CLASSYFIRE)
        assert tool_scope.STEP4_COMPOUND_TOOLS == (sc.CONSUMER_MOLECULAR_WEIGHT, sc.CONSUMER_ADMET_AI, sc.CONSUMER_DEEPPK)

    def test_the_bgc_level_tools_are_step_3_fields_that_no_structure_fills(self) -> None:
        assert set(tool_scope.STEP3_BGC_TOOLS) <= set(ChemicalClassification.model_fields)
        assert not set(tool_scope.STEP3_BGC_TOOLS) & {
            "classyfire_kingdom", "classyfire_superclass", "classyfire_class", "classyfire_subclass",
            "npclassifier_pathway", "npclassifier_superclass", "npclassifier_class",
        }
        assert tool_scope.STEP4_BGC_TOOLS == ()  # Step 4 has no BGC-level tool today

    @pytest.mark.parametrize("smiles", [None, "", "   ", "\n"])
    def test_a_missing_or_blank_smiles_reaches_no_compound_tool(self, smiles: str | None) -> None:
        assert reaches_compound_tools(smiles, None) is False

    def test_a_whole_smiles_reaches_them_with_a_complete_flag_or_none(self) -> None:
        assert reaches_compound_tools(WHOLE, None) is True
        assert reaches_compound_tools(WHOLE, _flag(WHOLE)) is True
        assert reaches_compound_tools(WHOLE, {"status": "complete"}) is True

    def test_a_partial_structure_reaches_none(self) -> None:
        assert reaches_compound_tools(FRAGMENT, _flag(FRAGMENT)) is False
        assert reaches_compound_tools(FRAGMENT, {"status": "partial"}) is False

    def test_the_route_is_not_an_input_of_the_rule(self) -> None:
        import inspect

        assert list(inspect.signature(reaches_compound_tools).parameters) == ["smiles", "completeness"]


class TestTheRouteReasonForAMissingStructure:
    @pytest.mark.parametrize("route", [r for r in ROUTES if r != ROUTE_WITH_STRUCTURE])
    def test_a_route_that_holds_no_structure_names_itself(self, route: str) -> None:
        assert route_withheld_reason(route, None) == f"route {route}: no structure is predicted for this route"
        assert route_withheld_reason(route, "") == route_withheld_reason(route, None)
        assert route_withheld_reason(route, "  ") == route_withheld_reason(route, None)

    def test_an_assembled_locus_without_a_smiles_is_not_explained_by_its_route(self) -> None:
        assert route_withheld_reason("A_ASSEMBLE", None) is None

    @pytest.mark.parametrize("route", ROUTES)
    def test_a_record_that_holds_a_smiles_has_nothing_withheld_by_route(self, route: str) -> None:
        # the structure rule decides, not the route: a SMILES on any route is scored by the SMILES rule
        assert route_withheld_reason(route, WHOLE) is None

    @pytest.mark.parametrize("route", [None, "", "a_assemble", "TIER_A", "Bypassed", 7])
    def test_an_unknown_or_missing_route_gets_no_reason(self, route: object) -> None:
        assert route_withheld_reason(route, None) is None  # type: ignore[arg-type]

    def test_the_counter_counts_route_reasons_only(self) -> None:
        maps = [
            {"npclassifier": route_withheld_reason("SKIP", None), "classyfire": route_withheld_reason("SKIP", None)},
            {"npclassifier": "incomplete structure: the SMILES has 1 wildcard atom(s)"},
            {"npclassifier": route_withheld_reason("B_CLASS", None)},
            None,
            {},
            {"npclassifier": 3},
        ]
        assert count_route_withheld(maps, ("npclassifier", "classyfire")) == {"npclassifier": 2, "classyfire": 1}


class TestCarryingTheRouteOfAStepTwoRecord:
    REASONS = [
        {"code": "integrity_not_assessed", "gate": "G2", "core": None, "message": "catalytic integrity is not assessed"},
        {"code": "class_route", "gate": None, "core": "g1", "message": "antiSMASH NRPS -> NRPS_MODULAR: A_ASSEMBLE"},
    ]

    def test_a_step_2_record_gives_its_route_its_source_and_its_first_reason(self) -> None:
        carry = carried_route(
            {"structure_route": "A_ASSEMBLE", "structure_source": "assembled", "route_reasons": self.REASONS, "mixed_locus": False}
        )
        assert carry.route == "A_ASSEMBLE" and carry.source == "assembled"
        assert carry.reason == RouteReason.model_validate(self.REASONS[0])  # the first, unchanged (gate and core too)
        assert carry.count_key() == "A_ASSEMBLE"

    def test_a_step_3_record_gives_the_same_back(self) -> None:
        record = {"structure_route": "B_CLASS", "structure_source": "none", "structure_route_reason": self.REASONS[1]}
        carry = carried_route(record)
        assert carry == RouteCarry("B_CLASS", "none", RouteReason.model_validate(self.REASONS[1]))
        assert carried_route({**record, "route_reasons": self.REASONS}).reason == carry.reason  # the carried one wins

    def test_an_older_report_gives_nothing_and_never_an_inferred_route(self) -> None:
        for record in (
            {},
            {"bgc_id": "B", "tractability_tier": "Tier A", "status": "Eligible - Processed", "predicted_structure_smiles": WHOLE},
            {"bgc_id": "B", "tractability_tier": "Bypassed"},
            {"structure_route": None, "structure_source": None, "route_reasons": []},
            None,
            "not a record",
            [],
        ):
            carry = carried_route(record)  # type: ignore[arg-type]
            assert carry == RouteCarry(None, None, None), record
            assert carry.count_key() == NOT_RECORDED

    def test_a_value_of_another_spelling_is_not_carried(self) -> None:
        carry = carried_route(
            {"structure_route": "Tier A", "structure_source": "homology_transfer", "route_reasons": ["class_route"]}
        )
        assert carry == RouteCarry(None, None, None)
        assert carried_route({"structure_route": "SKIP", "route_reasons": [{"message": "no code"}]}).reason is None

    def test_a_reason_the_model_cannot_hold_is_dropped_not_raised(self) -> None:
        assert carried_route({"structure_route": "SKIP", "structure_route_reason": {"code": 7}}).reason is None
        assert carried_route({"structure_route": "SKIP", "route_reasons": "oops"}).reason is None
