"""The scoping rule of Chemical Classification and Bioactivity & Properties and what they carry of the Chemical Structure route (T230; decisions D1, D4, D11, D12, D14).

Pure unit tests of ``funsuite_bgc_np.tool_scope``. The behaviour of the two steps on top of it is in
``tests/test_chemical_classification.py`` (``TestStructureRouteInChemicalClassification``) and ``tests/test_bioactivity_properties.py`` (``TestStructureRouteInBioactivityProperties``).
"""

from __future__ import annotations

import typing
from collections import Counter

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
    def test_the_six_routes_are_the_ones_chemical_structure_records(self) -> None:
        assert ROUTES == routing_mapping.ROUTES == typing.get_args(StructureRoute)
        assert ROUTE_WITH_STRUCTURE == structure_routing.A_ASSEMBLE == ROUTES[0]

    def test_the_two_sources_are_the_ones_chemical_structure_records(self) -> None:
        from funsuite_bgc_np.consolidation.models import TierAStructurePrediction

        annotation = TierAStructurePrediction.model_fields["structure_source"].annotation
        assert set(tool_scope.SOURCES) == {a for a in typing.get_args(typing.get_args(annotation)[0])}
        assert set(tool_scope.SOURCES) == {structure_routing.STRUCTURE_ASSEMBLED, structure_routing.STRUCTURE_NONE}

    def test_a_record_of_chemical_classification_and_of_bioactivity_properties_has_the_three_fields_with_the_chemical_structure_types(self) -> None:
        for model in (ChemicalClassification, BioactivityProperties):
            fields = model.model_fields
            assert fields["structure_route"].default is None and fields["structure_source"].default is None
            assert fields["structure_route_reason"].default is None
            assert fields["structure_route_reason"].annotation == RouteReason | None


class TestWhichToolsSeeWhat:
    """Compound-level tools run on a non-empty, non-partial SMILES only; BGC-level tools on every route."""

    def test_the_compound_level_consumers_are_the_ones_that_withhold(self) -> None:
        from funsuite_bgc_np import structure_completeness as sc

        assert tool_scope.CHEMICAL_CLASSIFICATION_COMPOUND_TOOLS == (sc.CONSUMER_NPCLASSIFIER, sc.CONSUMER_CLASSYFIRE)
        assert tool_scope.BIOACTIVITY_PROPERTIES_COMPOUND_TOOLS == (sc.CONSUMER_MOLECULAR_WEIGHT, sc.CONSUMER_ADMET_AI, sc.CONSUMER_DEEPPK)

    def test_the_bgc_level_tools_are_chemical_classification_fields_that_no_structure_fills(self) -> None:
        assert set(tool_scope.CHEMICAL_CLASSIFICATION_BGC_TOOLS) <= set(ChemicalClassification.model_fields)
        assert not set(tool_scope.CHEMICAL_CLASSIFICATION_BGC_TOOLS) & {
            "classyfire_kingdom", "classyfire_superclass", "classyfire_class", "classyfire_subclass",
            "npclassifier_pathway", "npclassifier_superclass", "npclassifier_class",
        }
        assert tool_scope.BIOACTIVITY_PROPERTIES_BGC_TOOLS == ()  # Bioactivity & Properties has no BGC-level tool today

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

    def test_a_chemical_structure_record_gives_its_route_its_source_and_the_reason_that_decided_it(self) -> None:
        carry = carried_route(
            {"structure_route": "A_ASSEMBLE", "structure_source": "assembled", "route_reasons": self.REASONS, "mixed_locus": False}
        )
        assert carry.route == "A_ASSEMBLE" and carry.source == "assembled"
        # T240: not the first entry (a fact about the locus) but the class line that ends in the locus route, unchanged
        assert carry.reason == RouteReason.model_validate(self.REASONS[1])
        assert carry.count_key() == "A_ASSEMBLE"

    def test_a_chemical_classification_record_gives_the_same_back(self) -> None:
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


# ---------------------------------------------------------------------------------------------------------------------
# T240: the reason that decided the route
# ---------------------------------------------------------------------------------------------------------------------


def _reason(code: str, core: str | None = None, message: str = "", gate: str | None = None) -> dict:
    return {"code": code, "gate": gate, "core": core, "message": message or code}


def _line(tag: str, labels: str, klass: str, route: str) -> dict:
    """A ``class_route`` line as Chemical Structure writes it."""
    return _reason("class_route", tag, f"{labels} -> {klass}: {route}")


_NRPS_FACTS = [
    _reason("integrity_not_assessed", gate="G2"),
    _reason("iterative_risk_unknown", gate="G3"),
    _reason("tailoring_not_modelled"),
]
_FLAG = _reason(
    "class_vote_conflict",
    gate="G6",
    message="CoreFinder named Terpene, which no routed class of this locus matches (a flag; the route is unchanged)",
)


def _stored(route: str, locus: list[dict], *cores: tuple[str, str | None, list[dict]], mixed: bool = False) -> dict:
    """A Chemical Structure record as ``chemical_structure.json`` holds it: ``route_reasons`` is the locus-level reasons and then those of
    each core in order, a repeat once (``structure_routing._unique``); ``cores`` repeat the cores' own reasons."""
    listed: list[dict] = []
    for reason in [*locus, *(r for _, _, reasons in cores for r in reasons)]:
        if reason not in listed:
            listed.append(reason)
    return {
        "structure_route": route,
        "structure_source": "assembled" if route == "A_ASSEMBLE" else "none",
        "mixed_locus": mixed,
        "route_reasons": listed,
        "cores": [{"locus_tag": tag, "structure_route": core_route, "route_reasons": reasons} for tag, core_route, reasons in cores],
    }


#: ``name -> (stored record, (code, core) of the reason that decides it, whether the T230 build carried that same entry, the
#: first one)``. The first nine are the BGCs of the card's table (the reasons, cores and messages are the real ones of the
#: author's host, trimmed to what the rule reads), then the three mixed loci whose first ``class_route`` line is a lower-route
#: core's (the card counted them among the 107 that keep their first reason: under its own rule they do not), then the
#: patterns of the other 104, whose first reason already explains the route.
ORACLE: dict[str, tuple[dict, tuple[str, str | None], bool]] = {
    "demo BGC_008, A_ASSEMBLE, first reason integrity_not_assessed": (
        _stored(
            "A_ASSEMBLE",
            [],
            ("AFUA_6G12050", "A_ASSEMBLE", [*_NRPS_FACTS, _line("AFUA_6G12050", "antiSMASH NRPS, FunBGCeX NRPS", "NRPS_MODULAR", "A_ASSEMBLE")]),
            ("AFUA_6G12080", "A_ASSEMBLE", [*_NRPS_FACTS, _line("AFUA_6G12080", "antiSMASH NRPS, FunBGCeX NRPS", "NRPS_MODULAR", "A_ASSEMBLE")]),
        ),
        ("class_route", "AFUA_6G12050"),
        False,
    ),
    "demo BGC_007, B_CLASS, first reason integrity_not_assessed": (
        _stored(
            "B_CLASS",
            [],
            ("AFUA_6G09610", "A_ASSEMBLE", [*_NRPS_FACTS, _line("AFUA_6G09610", "antiSMASH NRPS, FunBGCeX NRPS", "NRPS_MODULAR", "A_ASSEMBLE")]),
            ("AFUA_6G09660", "A_ASSEMBLE", [*_NRPS_FACTS, _line("AFUA_6G09660", "antiSMASH NRPS, FunBGCeX NRPS, f-BGM NRPS", "NRPS_MODULAR", "A_ASSEMBLE")]),
            ("AFUA_6G09770", "B_CLASS", [_line("AFUA_6G09770", "antiSMASH terpene, FunBGCeX chimeric TS", "TERPENE_SYNTHASE", "B_CLASS")]),
            mixed=True,
        ),
        ("class_route", "AFUA_6G09770"),  # the two NRPS lines end in A_ASSEMBLE: they explain their cores, not the locus
        False,
    ),
    "GCF BGC_025, A_PARTIAL, first reason class_vote_conflict (flag)": (
        _stored("A_PARTIAL", [_FLAG], ("A1O5_04348", "A_PARTIAL", [_line("A1O5_04348", "antiSMASH NRPS-like", "NRPS_LIKE", "A_PARTIAL")])),
        ("class_route", "A1O5_04348"),
        False,
    ),
    "GCF BGC_050, A_PARTIAL, first reason class_vote_conflict (flag)": (
        _stored("A_PARTIAL", [_FLAG], ("A1O5_11679", "A_PARTIAL", [_line("A1O5_11679", "antiSMASH NRPS-like", "NRPS_LIKE", "A_PARTIAL")])),
        ("class_route", "A1O5_11679"),
        False,
    ),
    "GCF BGC_038, B_HOMOLOGY, first reason class_vote_conflict (flag)": (
        _stored("B_HOMOLOGY", [_FLAG], ("A1O5_08091", "B_HOMOLOGY", [_line("A1O5_08091", "antiSMASH T1PKS, FunBGCeX HR-PKS", "PKS_HR", "B_HOMOLOGY")])),
        ("class_route", "A1O5_08091"),
        False,
    ),
    "GCF BGC_045, B_HOMOLOGY, first reason class_vote_conflict (flag)": (
        _stored("B_HOMOLOGY", [_FLAG], ("A1O5_09430", "B_HOMOLOGY", [_line("A1O5_09430", "antiSMASH T3PKS, FunBGCeX T3PKS", "PKS_T3", "B_HOMOLOGY")])),
        ("class_route", "A1O5_09430"),
        False,
    ),
    "GCF BGC_028, B_CLASS, first reason class_vote_conflict (flag), one core with two lines": (
        _stored(
            "B_CLASS",
            [_FLAG],
            (
                "A1O5_05364",
                "B_CLASS",
                [
                    _line("A1O5_05364", "antiSMASH isocyanide-nrp, FunBGCeX ICS, FunBGCeX NRPS-like", "ICS", "B_CLASS"),
                    _line("A1O5_05364", "antiSMASH isocyanide-nrp, FunBGCeX ICS, FunBGCeX NRPS-like", "NRPS_LIKE", "A_PARTIAL"),
                ],
            ),
            mixed=True,
        ),
        ("class_route", "A1O5_05364"),
        False,
    ),
    "GCF BGC_017, REVIEW, first reason class_vote_conflict (flag), decided by the bacterial-type profile": (
        _stored(
            "REVIEW",
            [_FLAG],
            ("A1O5_02061", "REVIEW", [_reason("bacterial_type_profile", "A1O5_02061", "antiSMASH betalactone -> OTHER_BACTERIAL_TYPE: REVIEW")]),
            ("A1O5_02067", "REVIEW", [_reason("bacterial_type_profile", "A1O5_02067", "antiSMASH betalactone -> OTHER_BACTERIAL_TYPE: REVIEW")]),
        ),
        ("bacterial_type_profile", "A1O5_02061"),
        False,
    ),
    "GCF BGC_054, A_PARTIAL, first reason tool_disagreement": (
        _stored(
            "A_PARTIAL",
            [],
            (
                "A1O5_11141",
                "A_PARTIAL",
                [
                    _reason("tool_disagreement", "A1O5_11141", "the tools disagree on this protein (FunBGCeX NRPS-like, f-BGM NRPS)"),
                    _line("A1O5_11141", "FunBGCeX NRPS-like, f-BGM NRPS", "NRPS_LIKE", "A_PARTIAL"),
                ],
            ),
        ),
        ("class_route", "A1O5_11141"),
        False,
    ),
    # three of the 107 "anything else" BGCs: a mixed locus whose first class line is a core with a lower route
    "demo BGC_009, B_CLASS, an HR-PKS (B_HOMOLOGY) before the terpene synthase": (
        _stored(
            "B_CLASS",
            [],
            ("AFUA_6G13930", "B_HOMOLOGY", [_line("AFUA_6G13930", "antiSMASH T1PKS, FunBGCeX HR-PKS, f-BGM PKS", "PKS_HR", "B_HOMOLOGY")]),
            ("AFUA_6G13950", "B_CLASS", [_line("AFUA_6G13950", "antiSMASH terpene, FunBGCeX TC (Pyr4), f-BGM TC", "TERPENE_SYNTHASE", "B_CLASS")]),
            ("AFUA_6G13980", "REVIEW", [_reason("excluded_from_roll_up", "AFUA_6G13980", "PT_TAILORING is left out of the roll-up")]),
            mixed=True,
        ),
        ("class_route", "AFUA_6G13950"),
        False,
    ),
    "Rickiella BGC_014, B_HOMOLOGY, a RiPP precursor (A_PARTIAL) before the HR-PKS": (
        _stored(
            "B_HOMOLOGY",
            [],
            ("RICKED_003351", "A_PARTIAL", [_line("RICKED_003351", "FunBGCeX RiPP PP", "RIPP_FUNGAL", "A_PARTIAL")]),
            ("RICKED_003353", "B_HOMOLOGY", [_line("RICKED_003353", "antiSMASH T1PKS, FunBGCeX HR-PKS", "PKS_HR", "B_HOMOLOGY")]),
            mixed=True,
        ),
        ("class_route", "RICKED_003353"),
        False,
    ),
    "GCF BGC_014, B_CLASS, an NR-PKS (B_HOMOLOGY) before the terpene synthase, a core excluded": (
        _stored(
            "B_CLASS",
            [],
            ("A1O5_01363", "B_HOMOLOGY", [_line("A1O5_01363", "antiSMASH T1PKS, FunBGCeX NR-PKS, f-BGM PKS", "PKS_NR", "B_HOMOLOGY")]),
            ("A1O5_01366", "REVIEW", [_reason("excluded_from_roll_up", "A1O5_01366", "INDOLE_DMATS is left out of the roll-up")]),
            ("A1O5_01371", "B_CLASS", [_line("A1O5_01371", "antiSMASH terpene, FunBGCeX TC (SHC/OSC)", "TERPENE_SYNTHASE", "B_CLASS")]),
            mixed=True,
        ),
        ("class_route", "A1O5_01371"),
        False,
    ),
    # the patterns of the other 104: the first reason already explains the route and stays
    "a single class line": (
        _stored("B_CLASS", [], ("G", "B_CLASS", [_line("G", "antiSMASH terpene", "TERPENE_SYNTHASE", "B_CLASS")])),
        ("class_route", "G"),
        True,
    ),
    "SKIP, no core enzyme, the vote only noted": (
        _stored(
            "SKIP",
            [_reason("no_core_enzyme", message="no core enzyme was named"), _reason("class_vote_noted", gate="G6", message="CoreFinder named Terpene")],
        ),
        ("no_core_enzyme", None),
        True,
    ),
    "SKIP, no scaffold-forming core, then the core's SKIP line": (
        _stored(
            "SKIP",
            [_reason("no_scaffold_forming_core")],
            ("P", "SKIP", [_line("P", "antiSMASH terpene-precursor", "TERPENE_PRECURSOR", "SKIP")]),
        ),
        ("no_scaffold_forming_core", None),
        True,
    ),
    "REVIEW, a lone tailoring prenyltransferase": (
        _stored("REVIEW", [], ("T", "REVIEW", [_reason("lone_tailoring_prenyltransferase", "T", "FunBGCeX PT (UbiA) -> PT_TAILORING: REVIEW")])),
        ("lone_tailoring_prenyltransferase", "T"),
        True,
    ),
    "B_HOMOLOGY, an iterative-NRPS signature before the failing gates": (
        _stored(
            "B_HOMOLOGY",
            [],
            (
                "N",
                "B_HOMOLOGY",
                [
                    _reason("iterative_nrps_signature:funbgcs:FBGC00374", gate="G3"),
                    _reason("module_count_sources_disagree", gate="G1"),
                    _line("N", "antiSMASH NRPS, FunBGCeX NRPS", "NRPS_MODULAR", "B_HOMOLOGY"),
                ],
            ),
        ),
        ("iterative_nrps_signature:funbgcs:FBGC00374", None),
        True,
    ),
    "REVIEW, a failed gate before the class line": (
        _stored(
            "REVIEW",
            [],
            (
                "N",
                "REVIEW",
                [_reason("module_count_below_min", gate="G1"), _line("N", "antiSMASH NRPS, FunBGCeX NRPS", "NRPS_MODULAR", "REVIEW")],
            ),
        ),
        ("module_count_below_min", None),
        True,
    ),
    "REVIEW, the vote conflict is the gate that failed (it is listed by the assembly line's cores)": (
        _stored(
            "REVIEW",
            [],
            (
                "N",
                "REVIEW",
                [
                    _reason("class_vote_conflict", gate="G6", message="CoreFinder named Terpene, which no routed class of this locus matches"),
                    _line("N", "antiSMASH NRPS, FunBGCeX NRPS", "NRPS_MODULAR", "REVIEW"),
                ],
            ),
        ),
        ("class_vote_conflict", None),
        True,
    ),
}


class TestTheReasonThatDecidedTheRoute:
    """T240, option 2 of the card (answered 2026-10-16): Chemical Classification and Bioactivity & Properties carry the reason that decided the route."""

    @pytest.mark.parametrize("name", sorted(ORACLE))
    def test_the_carried_reason_is_the_one_that_decides(self, name: str) -> None:
        record, (code, core), _ = ORACLE[name]
        carry = carried_route(record)
        assert carry.route == record["structure_route"]
        assert carry.reason is not None
        assert (carry.reason.code, carry.reason.core) == (code, core), name
        assert carry.reason.model_dump() in record["route_reasons"]  # an entry of the record, code/gate/core/message unchanged
        # the T230 build carried the first entry: the same one for the patterns that need no change, another for 12
        assert (carry.reason == RouteReason.model_validate(record["route_reasons"][0])) is ORACLE[name][2], name

    def test_the_oracle_holds_the_cards_table_and_the_three_mixed_loci_that_change_with_it(self) -> None:
        changed = {name: ORACLE[name][0] for name, (_, _, kept) in ORACLE.items() if not kept}
        # the card's table: 2 + 6 + 1 BGCs whose first reason is a fact or a flag; the 3 more have a lower-route core's class line
        assert Counter(r["route_reasons"][0]["code"] for r in changed.values()) == {
            "integrity_not_assessed": 2,
            "class_vote_conflict": 6,
            "tool_disagreement": 1,
            "class_route": 3,
        }
        conflicts = [r["structure_route"] for r in changed.values() if r["route_reasons"][0]["code"] == "class_vote_conflict"]
        assert Counter(conflicts) == {"B_HOMOLOGY": 2, "A_PARTIAL": 2, "REVIEW": 1, "B_CLASS": 1}
        assert len(ORACLE) - len(changed) == 7  # patterns that already name the route in their first reason

    def test_a_vote_flag_never_decides_and_a_vote_failure_of_the_line_does(self) -> None:
        flagged = ORACLE["GCF BGC_017, REVIEW, first reason class_vote_conflict (flag), decided by the bacterial-type profile"][0]
        failed = ORACLE["REVIEW, the vote conflict is the gate that failed (it is listed by the assembly line's cores)"][0]
        assert carried_route(flagged).reason.code == "bacterial_type_profile"  # type: ignore[union-attr]
        assert carried_route(failed).reason.code == "class_vote_conflict"  # type: ignore[union-attr]
        # a record that lists no cores cannot tell the two: the conflict is read as the flag and never invented as a cause
        assert carried_route({**failed, "cores": None}).reason.code == "class_route"  # type: ignore[union-attr]

    def test_a_record_with_no_cores_still_picks_the_class_line_that_ends_in_the_locus_route(self) -> None:
        record, (code, core), _ = ORACLE["demo BGC_007, B_CLASS, first reason integrity_not_assessed"]
        without_cores = {k: v for k, v in record.items() if k != "cores"}
        assert (carried_route(without_cores).reason.code, carried_route(without_cores).reason.core) == (code, core)  # type: ignore[union-attr]

    def test_the_first_listed_reason_is_the_fallback_and_is_never_none_for_a_non_empty_list(self) -> None:
        only_facts = {"structure_route": "SKIP", "route_reasons": [_reason("integrity_not_assessed"), _reason("tailoring_not_modelled")]}
        assert carried_route(only_facts).reason == RouteReason.model_validate(only_facts["route_reasons"][0])  # type: ignore[index]
        no_route = {"structure_route": None, "route_reasons": [_reason("integrity_not_assessed"), _reason("no_core_enzyme")]}
        assert carried_route(no_route).reason.code == "integrity_not_assessed"  # type: ignore[union-attr]  # a route is never inferred
        wrong_end = {"structure_route": "SKIP", "route_reasons": [_line("A", "x", "C", "B_CLASS")]}
        assert carried_route(wrong_end).reason.code == "class_route"  # type: ignore[union-attr]  # nothing explains it: the first

    def test_a_core_left_out_of_the_roll_up_explains_nothing_even_when_its_own_route_is_the_locus_route(self) -> None:
        # a lone-prenyltransferase-like core is REVIEW on its own but excluded beside a scaffold-forming core: its reasons are
        # about itself and not about the locus (the same rule `bypass_reason` has always applied)
        record = _stored(
            "REVIEW",
            [],
            ("X", "REVIEW", [_reason("excluded_from_roll_up", "X", "PT_TAILORING is left out"), _reason("unclassified_label:AS:odd", "X", "odd")]),
            ("Y", "REVIEW", [_reason("bacterial_type_profile", "Y", "antiSMASH betalactone -> OTHER_BACTERIAL_TYPE: REVIEW")]),
        )
        assert carried_route(record).reason.code == "bacterial_type_profile"  # type: ignore[union-attr]

    def test_an_older_report_still_gives_none(self) -> None:
        for record in ({}, {"structure_route": "SKIP"}, {"structure_route": "SKIP", "route_reasons": []}, {"tractability_tier": "Bypassed"}):
            assert carried_route(record).reason is None, record

    def test_entries_that_are_not_reasons_are_skipped_not_raised(self) -> None:
        record = {
            "structure_route": "A_PARTIAL",
            "route_reasons": ["class_route", {"message": "no code"}, _reason("tool_disagreement"), _line("A", "x", "NRPS_LIKE", "A_PARTIAL")],
            "cores": ["oops", {"structure_route": "A_PARTIAL", "route_reasons": "oops"}, {"route_reasons": [7]}],
        }
        assert carried_route(record).reason == RouteReason.model_validate(_line("A", "x", "NRPS_LIKE", "A_PARTIAL"))

    def test_a_chemical_classification_record_carries_what_it_was_given_and_the_record_is_not_recomputed(self) -> None:
        record, _, _ = ORACLE["demo BGC_008, A_ASSEMBLE, first reason integrity_not_assessed"]
        chemical_classification = {"structure_route": "A_ASSEMBLE", "structure_source": "assembled", "structure_route_reason": record["route_reasons"][0]}
        # a report written by the T230 build holds the first entry; Bioactivity & Properties copies it as it is (it cannot know better)
        assert carried_route({**chemical_classification, **{k: record[k] for k in ("route_reasons", "cores")}}).reason == RouteReason.model_validate(record["route_reasons"][0])
