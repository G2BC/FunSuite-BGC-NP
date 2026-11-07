"""A predicted structure without tailoring is a core scaffold, and "complete" says only "no wildcard atom" (T454, board decision 56 Q9.2).

Pure unit tests of the contract (``StructureCompleteness.wildcard_status``, ``structure_scope`` and its carriers), of the one rule that chooses the scope
(``structure_routing.structure_scope_for``) and of what a Chemical Classification or Bioactivity & Properties record carries of it
(``tool_scope.carried_route``). The behaviour of Chemical Structure's records is in ``tests/test_chemical_structure_route_engines.py``; the two later
steps' records and TSVs are in ``tests/test_chemical_classification.py`` and ``tests/test_bioactivity_properties.py``.
"""

from __future__ import annotations

import json
import typing

import pytest
from pydantic import ValidationError

from funsuite_bgc_np import structure_routing, tool_scope
from funsuite_bgc_np.consolidation.models import (
    BioactivityProperties,
    ChemicalClassification,
    CuratedReassembly,
    PredictedBenchmark,
    PredictedProfileBenchmark,
    StructureAlternative,
    StructureCompleteness,
    StructureScope,
    TierAStructurePrediction,
    WildcardStatus,
)
from funsuite_bgc_np.structure_completeness import TOOLKIT_PIKACHU, assess_structure, completeness_from_record, is_partial

WHOLE = "NCC(=O)NC(C)C(=O)O"
FRAGMENT = "OC(=O)C[*]"
OLD_FLAG = {  # a flag as T113 wrote it: no wildcard_status
    "status": "complete", "wildcard_atoms": 0, "reason": None, "unassigned_modules": [], "toolkit": "pikachu-chem@1.1.6",
    "method": "funsuite-heuristic:wildcard-atom",
}


class TestWildcardStatusIsTheStatusInPreciseWords:
    def test_the_flag_a_run_writes_carries_both_words(self) -> None:
        whole, fragment = assess_structure(WHOLE, toolkit=TOOLKIT_PIKACHU), assess_structure(FRAGMENT, toolkit=TOOLKIT_PIKACHU)
        assert whole is not None and fragment is not None
        assert (whole.status, whole.wildcard_status) == ("complete", "no_wildcards")
        assert (fragment.status, fragment.wildcard_status) == ("partial", "has_wildcards")
        assert whole.model_dump()["wildcard_status"] == "no_wildcards"

    def test_a_flag_written_before_t454_is_read_from_its_own_status_and_nothing_else(self) -> None:
        old = StructureCompleteness.model_validate(OLD_FLAG)
        assert old.wildcard_status == "no_wildcards"
        partial = StructureCompleteness.model_validate(
            {**OLD_FLAG, "status": "partial", "wildcard_atoms": 1, "reason": "incomplete structure: the SMILES has 1 wildcard atom(s)"}
        )
        assert partial.wildcard_status == "has_wildcards"

    def test_a_flag_that_contradicts_itself_is_refused(self) -> None:
        with pytest.raises(ValidationError, match="contradicts wildcard_status"):
            StructureCompleteness.model_validate({**OLD_FLAG, "wildcard_status": "has_wildcards"})

    def test_a_complete_flag_is_still_checked_against_the_smiles_and_keeps_its_words(self) -> None:
        assert is_partial(completeness_from_record(OLD_FLAG, FRAGMENT))  # an older report is never scored retroactively
        kept = completeness_from_record(OLD_FLAG, WHOLE)
        assert kept is not None and kept.wildcard_status == "no_wildcards"

    def test_the_values_are_the_two_documented_words(self) -> None:
        assert typing.get_args(WildcardStatus) == ("no_wildcards", "has_wildcards")
        assert typing.get_args(StructureScope) == ("core_scaffold", "tailored_product")


class TestTheScopeRule:
    def test_a_smiles_whose_tailoring_was_not_modelled_is_a_core_scaffold(self) -> None:
        assert structure_routing.TAILORING_MODELLED is False  # the one statement behind every `tailoring_modelled: false`
        assert structure_routing.structure_scope_for(WHOLE) == "core_scaffold"
        assert structure_routing.structure_scope_for(FRAGMENT) == "core_scaffold"  # a fragment of a scaffold: the wildcard check is another fact

    def test_a_structure_whose_tailoring_was_modelled_would_be_a_tailored_product(self) -> None:
        assert structure_routing.structure_scope_for(WHOLE, tailoring_modelled=True) == "tailored_product"

    @pytest.mark.parametrize("smiles", [None, "", "   "])
    def test_a_record_with_no_smiles_has_no_scope(self, smiles: str | None) -> None:
        assert structure_routing.structure_scope_for(smiles) is None
        assert structure_routing.structure_scope_for(smiles, tailoring_modelled=True) is None

    def test_the_words_cover_the_two_scopes_and_nothing_else(self) -> None:
        scopes = set(typing.get_args(StructureScope))
        assert set(structure_routing.SCOPE_WORDS) == set(structure_routing.SCOPE_MEANINGS) == set(tool_scope.SCOPES) == scopes
        assert {structure_routing.SCOPE_CORE_SCAFFOLD, structure_routing.SCOPE_TAILORED_PRODUCT} == scopes
        assert structure_routing.SCOPE_WORDS["core_scaffold"] == "Core scaffold"
        assert "not the final metabolite" in structure_routing.SCOPE_MEANINGS["core_scaffold"]

    @pytest.mark.heuristic
    def test_the_scope_is_labelled_as_funsuite_s_own(self) -> None:
        assert structure_routing.SCOPE_METHOD == "funsuite-heuristic:structure-scope"


class TestWhatACommandPrints:
    def test_only_core_scaffolds_are_counted_and_each_step_names_what_is_of_the_scaffold(self) -> None:
        scopes = ["core_scaffold", None, "core_scaffold", "tailored_product"]
        assert structure_routing.scope_words(scopes, "structures") == (
            "2 structure(s) are the predicted core scaffold: no tailoring reaction is modelled, so it is not the final metabolite (structure_scope: core_scaffold)."
        )
        assert structure_routing.scope_words(scopes, "classes").startswith("The classes of 2 record(s) are those of the predicted core scaffold")
        assert structure_routing.scope_words(scopes, "values").startswith("The values of 2 record(s) are those of the predicted core scaffold")

    def test_nothing_is_said_when_no_record_holds_a_scope(self) -> None:
        assert structure_routing.scope_words([], "structures") is None
        assert structure_routing.scope_words([None, "tailored_product"], "values") is None  # an older report: none is inferred


class TestTheStepTwoRecord:
    BASE = {"bgc_id": "B", "consensus_class": "NRPS", "status": "Eligible - Processed", "predicted_structure_smiles": WHOLE}

    def test_a_record_with_a_scope_serialises_it_with_its_method(self) -> None:
        record = TierAStructurePrediction(**self.BASE, structure_scope="core_scaffold", structure_scope_method=structure_routing.SCOPE_METHOD)
        data = json.loads(record.model_dump_json())
        assert data["structure_scope"] == "core_scaffold" and data["structure_scope_method"] == "funsuite-heuristic:structure-scope"
        assert TierAStructurePrediction.model_validate(data).structure_scope == "core_scaffold"

    def test_a_record_without_one_leaves_both_keys_out_so_the_report_is_byte_for_byte_what_it_was(self) -> None:
        record = TierAStructurePrediction(**self.BASE)
        assert record.structure_scope is None and record.structure_scope_method is None
        data = json.loads(record.model_dump_json())
        assert "structure_scope" not in data and "structure_scope_method" not in data

    def test_an_older_report_loads_with_no_scope_and_none_is_inferred_from_tailoring_modelled(self) -> None:
        stored = {**self.BASE, "tractability_tier": "Tier A", "tailoring_modelled": False, "structure_route": "A_ASSEMBLE", "structure_source": "assembled"}
        record = TierAStructurePrediction.model_validate(stored)
        assert record.tailoring_modelled is False and record.structure_scope is None

    def test_a_scope_of_another_spelling_is_refused(self) -> None:
        with pytest.raises(ValidationError):
            TierAStructurePrediction(**self.BASE, structure_scope="whole_metabolite")  # type: ignore[arg-type]

    def test_the_ranked_assemblies_and_the_benchmarks_can_carry_it_and_default_to_none(self) -> None:
        for model in (StructureAlternative, CuratedReassembly, ChemicalClassification, BioactivityProperties, PredictedBenchmark, PredictedProfileBenchmark):
            field = model.model_fields["structure_scope"]
            assert field.default is None and field.annotation == StructureScope | None, model.__name__


class TestWhatTheLaterStepsCarry:
    def test_the_scope_is_carried_with_the_route(self) -> None:
        carry = tool_scope.carried_route({"structure_route": "A_ASSEMBLE", "structure_source": "assembled", "structure_scope": "core_scaffold"})
        assert carry.scope == "core_scaffold" and carry.route == "A_ASSEMBLE"

    def test_a_chemical_classification_record_gives_it_back(self) -> None:
        record = json.loads(ChemicalClassification(bgc_id="B", structure_scope="core_scaffold").model_dump_json())
        assert tool_scope.carried_route(record).scope == "core_scaffold"

    @pytest.mark.parametrize("record", [{}, {"structure_scope": None}, {"structure_scope": "whole_metabolite"}, {"structure_scope": ["core_scaffold"]}, None, "oops"])
    def test_an_older_report_or_a_value_of_another_spelling_carries_none(self, record: object) -> None:
        assert tool_scope.carried_route(record).scope is None  # type: ignore[arg-type]

    def test_the_scope_changes_nothing_that_is_scored(self) -> None:
        for scope in ("core_scaffold", "tailored_product", None):
            assert tool_scope.reaches_compound_tools(WHOLE, None) is True
            assert tool_scope.RouteCarry(scope=scope).count_key() == tool_scope.NOT_RECORDED  # type: ignore[arg-type]
