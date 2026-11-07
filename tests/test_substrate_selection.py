"""T453 (board decision 56, audit C25 / C29, CHEM-01 / CHEM-02): which of an A domain's calls the structure uses.

The pure rule (``substrate_selection``) is tested on the call sets measured on the Af293 run of 2026-10-23 (FmqA, BGC_035's alanine,
the eight PARAS calls under 0.30), the orchestration on stand-ins for RAIChU and PARAS (the live run is in the card's Outcome), and
the contract on the models: every call carries a ``score_type``, no code path compares a constant with a probability, and a report
written before T453 loads and serialises as it was.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_chemical_structure_assembly_alternatives import AS, NN, FakeRaichu, a_domain, bgc_with_genes, peptide, run

from funsuite_bgc_np import substrate_selection as sel
from funsuite_bgc_np.chemical_structure import ChemicalStructurePredictor, RaichuRunner
from funsuite_bgc_np.consolidation.models import (
    CALLED_RULE_NO_CALL,
    CALLED_RULE_PARAS_ABOVE_FLOOR,
    CALLED_RULE_PREDICTOR_ORDER,
    DRAWN_RULE_CALLED,
    DRAWN_RULE_FIRST_DRAWABLE,
    DRAWN_RULE_NONE_DRAWABLE,
    DRAWN_RULE_NOT_DRAWN,
    SCORE_TYPES,
    ADomainFeature,
    PredictorCall,
)
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS

pytestmark = pytest.mark.heuristic  # the choice is FunSuite's: funsuite-heuristic:substrate-selection

PARAS, PARASECT, MASPR = "PARAS", "PARASECT", "MASPR"
PARAMS = sel.SelectionParameters.from_defaults()


def call(tool: str, substrate: str, confidence: float | None, rank: int, **extra: Any) -> PredictorCall:
    return PredictorCall(tool=tool, substrate=substrate, confidence=confidence, rank=rank, score_type=sel.score_type_for(tool), **extra)


def starter(text: str) -> str | None:
    return RaichuRunner.map_substrate_at(text, True)


def later(text: str) -> str | None:
    return RaichuRunner.map_substrate_at(text, False)


# FmqA (AFUA_6G12080 .1, BGC_045): antiSMASH 4clBza at 1.0, Stachelhaus-NN Ala, PARAS anthranilic acid at 0.915
FMQA = [call(AS, "4clBza", 1.0, 1), call(NN, "Ala", 0.5, 2), call(PARAS, "anthranilic acid", 0.915, 3)]


class TestTheRuleOnTheCallSetsOfAf293:
    def test_fmqa_is_called_anthranilic_acid_and_drawn_with_it_where_it_opens_the_line(self) -> None:
        chosen = sel.select_substrate(FMQA, starter, PARAMS)
        assert chosen.called is not None and (chosen.called.substrate, chosen.called.tool) == ("anthranilic acid", PARAS)
        assert chosen.drawn is not None and chosen.drawn.substrate == "anthranilic acid" and chosen.drawn.raichu_substrate == "anthranilic acid"
        assert chosen.basis.called_rule == CALLED_RULE_PARAS_ABOVE_FLOOR and chosen.basis.drawn_rule == DRAWN_RULE_CALLED
        assert chosen.basis.warnings == [] and chosen.basis.paras_vote_fraction == 0.915 and chosen.basis.floor == 0.60
        assert chosen.basis.order == [PARAS, AS, NN]

    def test_fmqa_in_the_assembly_of_af293_is_the_second_module_so_the_called_acid_is_not_drawn_and_the_record_says_why(self) -> None:
        """RAIChU draws an acid only as the first module (an AssertionError otherwise, measured): FmqC (AFUA_6G12050) opens the line."""
        chosen = sel.select_substrate(FMQA, later, PARAMS, lambda text: RaichuRunner.why_not_drawable(text, False))
        assert chosen.called is not None and chosen.called.substrate == "anthranilic acid" and chosen.called.raichu_substrate is None
        assert chosen.drawn is not None and (chosen.drawn.substrate, chosen.drawn.tool, chosen.drawn.rank) == ("Ala", NN, 3)
        assert chosen.basis.drawn_rule == DRAWN_RULE_FIRST_DRAWABLE
        assert chosen.basis.warnings == ["drawn_differs_from_called", "non_drawable_call_outranks_drawable"]
        assert "RAIChU draws anthranilic acid only as the first module of a line, and this module is not the first" in chosen.basis.reason
        # without the why, the sentence still says RAIChU cannot draw it there
        assert "RAIChU cannot draw anthranilic acid at this module (RAIChU has no name for it)" in sel.select_substrate(FMQA, later, PARAMS).basis.reason

    def test_a_paras_call_at_0_653_wins_over_antismashs_proline_and_the_loser_stays_a_call(self) -> None:
        """BGC_035_NC_007198.1: alanine 0.653 against the chosen Pro (the audit's second review case)."""
        calls = [call(AS, "Pro", 1.0, 1), call(PARAS, "alanine", 0.653, 2)]
        chosen = sel.select_substrate(calls, later, PARAMS)
        assert chosen.called is not None and (chosen.called.substrate, chosen.called.tool) == ("alanine", PARAS)
        assert [c.tool for c in chosen.ordered] == [PARAS, AS]  # Pro is still a call, second in the order

    @pytest.mark.parametrize("vote", [0.10, 0.14, 0.26, 0.5999])
    def test_the_eight_paras_calls_under_the_floor_leave_the_present_order_alone(self, vote: float) -> None:
        calls = [call(AS, "Pro", 1.0, 1), call(NN, "Leu", 0.8, 2), call(PARAS, "leucine", vote, 3)]
        chosen = sel.select_substrate(calls, later, PARAMS)
        assert chosen.called is not None and (chosen.called.substrate, chosen.called.tool) == ("Pro", AS)
        assert chosen.basis.called_rule == CALLED_RULE_PREDICTOR_ORDER and "under the provisional floor" in chosen.basis.reason

    def test_the_floor_is_inclusive(self) -> None:
        calls = [call(AS, "Pro", 1.0, 1), call(PARAS, "leucine", 0.60, 2)]
        assert sel.select_substrate(calls, later, PARAMS).called.tool == PARAS  # type: ignore[union-attr]


class TestTheOrder:
    def test_paras_antismash_stachelhaus_maspr(self) -> None:
        calls = [call(MASPR, "Trp", None, 1), call(NN, "Ala", 0.5, 2), call(AS, "Ile", 1.0, 3), call(PARAS, "valine", 0.9, 4)]
        assert [c.tool for c in sel.order_calls(calls, PARAMS)] == [PARAS, AS, NN, MASPR]

    def test_a_paras_call_under_the_floor_and_every_parasect_call_go_last(self) -> None:
        calls = [call(PARASECT, "Trp", 0.99, 1), call(PARAS, "valine", 0.3, 2), call(MASPR, "Ile", None, 3), call(AS, "Ala", 1.0, 4)]
        assert [c.tool for c in sel.order_calls(calls, PARAMS)] == [AS, MASPR, PARASECT, PARAS] or [c.tool for c in sel.order_calls(calls, PARAMS)] == [
            AS, MASPR, PARAS, PARASECT
        ]
        # both go after the predictors the floor does not apply to; their own order is the specificity runner's rank
        assert [c.tool for c in sel.order_calls(calls, PARAMS)][:2] == [AS, MASPR]

    def test_the_vote_fraction_floor_does_not_apply_to_parasect_whatever_its_number(self) -> None:
        chosen = sel.select_substrate([call(AS, "Ala", 1.0, 1), call(PARASECT, "Trp", 0.99, 2)], later, PARAMS)
        assert chosen.called is not None and chosen.called.tool == AS and chosen.basis.paras_vote_fraction is None
        assert "interaction_probability" in sel.select_substrate([call(PARASECT, "Trp", 0.99, 1)], later, PARAMS).basis.reason

    def test_a_predictions_file_the_user_gave_keeps_its_place_before_all_of_them(self) -> None:
        calls = [call(AS, "Ala", 1.0, 2), call("my_predictions", "Trp", None, 1), call(PARAS, "valine", 0.9, 3)]
        assert [c.tool for c in sel.order_calls(calls, PARAMS)] == ["my_predictions", PARAS, AS]

    def test_a_substrate_nobody_named_is_no_call(self) -> None:
        chosen = sel.select_substrate([call(AS, "X", 1.0, 1), call(NN, "Unknown", None, 2)], later, PARAMS)
        assert chosen.called is None and chosen.drawn is None
        assert (chosen.basis.called_rule, chosen.basis.drawn_rule) == (CALLED_RULE_NO_CALL, DRAWN_RULE_NONE_DRAWABLE)

    def test_no_drawable_call_keeps_the_called_substrate_and_names_the_wildcard(self) -> None:
        chosen = sel.select_substrate([call(AS, "4clBza", 1.0, 1), call(NN, "2clBza", 0.4, 2)], later, PARAMS)
        assert chosen.called is not None and chosen.called.substrate == "4clBza" and chosen.drawn is None
        assert chosen.basis.drawn_rule == DRAWN_RULE_NONE_DRAWABLE and "wildcard" in chosen.basis.reason


class TestScoresAreNeverComparedAcrossTypes:
    def test_every_producer_has_a_score_type_and_none_is_unknown(self) -> None:
        assert {t: sel.score_type_for(t) for t in (AS, "antiSMASH_PKSPredictor", NN, MASPR, PARAS, PARASECT, "my_predictions")} == {
            AS: "none", "antiSMASH_PKSPredictor": "none", NN: "match_rank", MASPR: "none", PARAS: "vote_fraction",
            PARASECT: "interaction_probability", "my_predictions": "none",
        }  # fmt: skip
        assert set(SCORE_TYPES) == {"none", "match_rank", "vote_fraction", "interaction_probability"}

    def test_a_constant_of_1_0_never_beats_a_vote_fraction_and_a_vote_fraction_never_beats_a_rank_by_its_size(self) -> None:
        """antiSMASH's 1.0 is bigger than any vote fraction and Stachelhaus-NN's 0.9 bigger than PARAS's 0.61: only the order and the floor decide."""
        chosen = sel.select_substrate([call(AS, "Pro", 1.0, 1), call(NN, "Leu", 0.9, 2), call(PARAS, "alanine", 0.61, 3)], later, PARAMS)
        assert chosen.called is not None and chosen.called.tool == PARAS
        under = sel.select_substrate([call(NN, "Leu", 0.1, 1), call(AS, "Pro", None, 2), call(PARAS, "alanine", 0.59, 3)], later, PARAMS)
        assert under.called is not None and under.called.tool == AS  # a rank of 0.1 and no number at all: the order decides

    def test_only_a_call_typed_vote_fraction_meets_the_floor(self) -> None:
        legacy = PredictorCall(tool=PARAS, substrate="alanine", confidence=0.99, rank=2)  # a call of a report with no score_type
        chosen = sel.select_substrate([call(AS, "Pro", 1.0, 1), legacy], later, PARAMS)
        assert chosen.called is not None and chosen.called.tool == AS and sel.paras_vote_fraction(legacy) is None
        assert sel.paras_vote_fraction(call(NN, "Ala", 0.99, 1)) is None and sel.paras_vote_fraction(call(PARASECT, "Ala", 0.99, 1)) is None

    def test_the_selection_source_compares_no_confidence_but_the_vote_fraction_with_its_floor(self) -> None:
        source = (Path(__file__).resolve().parents[1] / "src" / "funsuite_bgc_np" / "substrate_selection.py").read_text(encoding="utf-8")
        code = "\n".join(line for line in source.splitlines() if not line.lstrip().startswith(("#", '"', "*", "1.", "2.", "3.", "4.")))
        assert "paras_vote_fraction_floor" in code and "confidence >" not in code and "confidence <" not in code and ".confidence >=" not in code


class TestPlausibilityIsAMarkerNeverAVeto:
    ROWS = [
        {"substrate": "Ala", "kingdom": "Fungi"}, {"substrate": "Aad", "kingdom": "Fungi"}, {"substrate": "Hpg", "kingdom": "Bacillota"},
        {"substrate": "Dhpg", "kingdom": "Actinomycetota"}, {"substrate": "Ala", "kingdom": "Bacillota"}, {"substrate": "", "kingdom": "Fungi"},
    ]  # fmt: skip

    def reference(self) -> sel.FungalSubstrateReference:
        return sel.FungalSubstrateReference.from_stachelhaus_rows(self.ROWS, RaichuRunner.map_substrate, "test")

    def test_fungal_other_taxa_only_and_unknown(self) -> None:
        ref = self.reference()
        assert ref.judge("alanine") is False and ref.judge("Ala") is False  # a fungal entry names it (and bacterial ones too)
        assert ref.judge("hpg") is True and ref.judge("4-hydroxyphenylglycine") is True  # only other taxa name it (one key for both spellings)
        assert ref.judge("Aad") is False and ref.judge("2-aminoadipic acid") is False  # the table's code and PARAS's word are one substrate
        assert ref.judge("anthranilic acid") is None and ref.judge("4clBza") is None  # the reference names them nowhere
        assert ref.counts("Hpg") == (0, 1) and ref.counts("Ala") == (1, 1)

    def test_the_flag_changes_no_call_and_no_order_and_gives_a_warning(self) -> None:
        flagged = [call(AS, "dHpg", 0.8, 1, implausible_for_taxon=True), call(NN, "Ala", 0.5, 2, implausible_for_taxon=False)]
        chosen = sel.select_substrate(flagged, later, PARAMS)
        assert chosen.called is not None and chosen.called.substrate == "dHpg" and chosen.called.implausible_for_taxon is True
        assert chosen.drawn is not None and chosen.drawn.substrate == "Ala"  # dHpg has no RAIChU name in Chemical Structure's mapping: the order, not the flag
        assert "implausible_for_taxon" in chosen.basis.warnings
        plain = sel.select_substrate([c.model_copy(update={"implausible_for_taxon": None}) for c in flagged], later, PARAMS)
        assert [c.tool for c in plain.ordered] == [c.tool for c in chosen.ordered]  # the order is the same with and without the flag

    def test_the_record_of_the_reference_says_what_it_is(self) -> None:
        record = self.reference().record()
        assert record["fungal_entries"] == 2 and record["other_entries"] == 3 and record["method"] == "funsuite-heuristic:substrate-selection"
        assert "never a veto" in record["rule"]


class TestParasAlternatives:
    RANKED = [{"substrate": s, "confidence": c, "rank": r} for r, (s, c) in enumerate(
        (("leucine", 0.20), ("valine", 0.15), ("serine", 0.09), ("alanine", 0.07), ("glycine", 0.01)), start=2)]  # fmt: skip

    def test_under_0_05_is_dropped_and_the_top_3_kept(self) -> None:
        assert [a["substrate"] for a in sel.paras_alternatives(self.RANKED, "vote_fraction", PARAMS)] == ["leucine", "valine", "serine"]
        assert [a["substrate"] for a in sel.paras_alternatives(self.RANKED[:1] + self.RANKED[4:], "vote_fraction", PARAMS)] == ["leucine"]

    def test_the_floor_of_the_alternatives_is_inclusive(self) -> None:
        ranked = [{"substrate": "a", "confidence": 0.05, "rank": 2}, {"substrate": "b", "confidence": 0.0499, "rank": 3}]
        assert [a["substrate"] for a in sel.paras_alternatives(ranked, "vote_fraction", PARAMS)] == ["a"]

    def test_parasects_independent_probabilities_are_all_kept(self) -> None:
        assert len(sel.paras_alternatives(self.RANKED, "interaction_probability", PARAMS)) == 5


class TestTheDefaults:
    def test_the_rule_is_a_versioned_constant_of_the_code(self) -> None:
        values = TOOL_DEFAULTS["substrate_selection"]
        assert "substrate_selection" in FIXED_SECTIONS
        assert values == {
            "version": "1", "order": ["PARAS", "antiSMASH", "Stachelhaus-NN", "MASPR"], "paras_vote_fraction_floor": 0.60,
            "paras_alternative_min_vote_fraction": 0.05, "paras_alternatives_kept": 3,
        }  # fmt: skip
        record = PARAMS.record()
        assert record["floor_status"].startswith("provisional") and record["version"] == "1"

    def test_the_record_follows_the_table(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(TOOL_DEFAULTS["substrate_selection"], "paras_vote_fraction_floor", 0.8)
        assert sel.SelectionParameters.from_defaults().paras_vote_fraction_floor == 0.8
        chosen = sel.select_substrate([call(AS, "Pro", 1.0, 1), call(PARAS, "alanine", 0.7, 2)], later, sel.SelectionParameters.from_defaults())
        assert chosen.called is not None and chosen.called.tool == AS


class TestTheOneMappingKnowsPositions:
    def test_an_acid_opens_a_line_and_never_continues_one(self) -> None:
        for acid in ("anthranilic acid", "2,3-dihydroxybenzoic acid"):
            assert starter(acid) == acid and later(acid) is None
        for amino in ("beta-alanine", "homoserine", "4-hydroxyphenylglycine", "alanine", "Pro"):
            assert starter(amino) is not None and later(amino) == starter(amino)

    @pytest.mark.integration  # RAIChU lives in funsuite-raichu only: run with that env's interpreter
    def test_the_acids_are_the_substrates_of_the_map_whose_raichu_type_is_acid(self) -> None:
        raichu = pytest.importorskip("raichu", reason="RAIChU lives in funsuite-raichu only")
        metadata = Path(raichu.__file__).parent / "data" / "metadata.txt"
        types = {row.split("\t")[0]: row.split("\t")[3] for row in metadata.read_text(encoding="utf-8").splitlines()[1:]}
        names = set(RaichuRunner.SUBSTRATE_MAP.values())
        assert names <= set(types), f"not in RAIChU's metadata.txt: {sorted(names - set(types))}"
        assert {name for name in names if types[name] == "acid"} == RaichuRunner.STARTER_ONLY_SUBSTRATES


class TestTheRegionFileSubstrate:
    """``RaichuRunner.region_substrate_set_aside``: what the selection overrides in a module antiSMASH's region file resolved."""

    @staticmethod
    def domain(calls: list[PredictorCall], starter_module: bool = False) -> ADomainFeature:
        chosen = sel.select_substrate(calls, starter if starter_module else later, PARAMS)
        return ADomainFeature(
            domain_id="D", locus_tag="L", tool=AS, predictor_calls=calls, substrate_called=chosen.called,
            substrate_drawn=chosen.drawn, selection_basis=chosen.basis,
        )  # fmt: skip

    def test_a_drawable_called_substrate_that_differs_sets_the_region_substrate_aside(self) -> None:
        dom = self.domain([call(AS, "Pro", 1.0, 1), call(PARAS, "alanine", 0.653, 2)])
        assert RaichuRunner.region_substrate_set_aside(dom, "proline", False) == "proline"

    def test_the_same_substrate_an_undrawable_called_one_a_forced_domain_and_a_domain_with_no_selection_leave_it_alone(self) -> None:
        same = self.domain([call(AS, "Pro", 1.0, 1), call(PARAS, "proline", 0.7, 2)])
        assert RaichuRunner.region_substrate_set_aside(same, "proline", False) is None
        undrawable = self.domain([call(AS, "dab", 1.0, 1), call(NN, "Ala", 0.5, 2)])  # antiSMASH's dab: RAIChU's own parser names it
        assert RaichuRunner.region_substrate_set_aside(undrawable, "2,4-diaminobutyric acid", False) is None
        assert RaichuRunner.region_substrate_set_aside(same, "leucine", True) is None  # forced: the alternative asks for its own call
        plain = ADomainFeature(domain_id="D", locus_tag="L", tool=AS)
        assert RaichuRunner.region_substrate_set_aside(plain, "leucine", False) is None and RaichuRunner.region_substrate_set_aside(None, "leucine", False) is None
        assert RaichuRunner.region_substrate_set_aside(same, "**Unknown**", False) is None  # a sentinel is no resolved substrate


class TestTheContract:
    def test_a_report_written_before_t453_loads_and_serialises_as_it_was(self) -> None:
        old = {
            "domain_id": "D", "locus_tag": "L", "domain_type": "A", "tool": AS, "predicted_substrate": "Pro",
            "predictor_calls": [{"tool": AS, "substrate": "Pro", "confidence": 1.0, "rank": 1, "method": None}],
        }  # fmt: skip
        domain = ADomainFeature.model_validate(old)
        assert domain.substrate_called is None and domain.substrate_drawn is None and domain.selection_basis is None
        written = json.loads(domain.model_dump_json())
        assert not {"substrate_called", "substrate_drawn", "selection_basis"} & set(written)
        assert written["predictor_calls"] == old["predictor_calls"] and "score_type" not in written["predictor_calls"][0]

    def test_a_selected_domain_round_trips(self) -> None:
        chosen = sel.select_substrate(FMQA, later, PARAMS)
        domain = ADomainFeature(
            domain_id="D", locus_tag="L", tool=AS, predictor_calls=FMQA, substrate_called=chosen.called, substrate_drawn=chosen.drawn,
            selection_basis=chosen.basis,
        )  # fmt: skip
        assert ADomainFeature.model_validate_json(domain.model_dump_json()) == domain


# ---------------------------------------------------------------------------------------------
# The orchestration: what the record says, with a stand-in for RAIChU
# ---------------------------------------------------------------------------------------------


def paras_domain(tag: str, index: int, calls: list[tuple[str, str, float | None]]) -> ADomainFeature:
    """A domain whose calls carry their numbers and score types, as the runners write them."""
    domain = a_domain(tag, index, [(tool, substrate) for tool, substrate, _ in calls])
    typed = [
        PredictorCall(tool=tool, substrate=substrate, confidence=conf, rank=rank, score_type=sel.score_type_for(tool))
        for rank, (tool, substrate, conf) in enumerate(calls, start=1)
    ]
    return domain.model_copy(update={"predictor_calls": typed})


class TestTheRecord:
    def test_the_structure_uses_the_call_the_selection_prefers_and_says_which(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [paras_domain("N1", 1, [(AS, "Leu", 1.0), (PARAS, "isoleucine", 0.9)]), paras_domain("N2", 1, [(AS, "Ala", 1.0)])]
        fake, _, record = run(monkeypatch, domains)
        assert record.predicted_structure_smiles == peptide("isoleucine", "alanine")  # PARAS at 0.9 wins at N1
        assert [c["substrates"] for c in fake.calls][0] == ["isoleucine", "alanine"]
        first, second = record.a_domains
        assert first.substrate_called is not None and (first.substrate_called.substrate, first.substrate_called.tool) == ("isoleucine", PARAS)
        assert first.substrate_drawn is not None and first.substrate_drawn.substrate == "isoleucine"
        assert first.selection_basis is not None and first.selection_basis.called_rule == CALLED_RULE_PARAS_ABOVE_FLOOR
        assert (first.predicted_substrate, first.tool) == ("Leu", AS)  # the specificity runner's headline is not rewritten
        assert second.selection_basis is not None and second.selection_basis.called_rule == CALLED_RULE_PREDICTOR_ORDER
        assert record.predicted_monomer_sequence == ["isoleucine", "Ala"]  # what RAIChU drew
        assert all(c.score_type for d in record.a_domains for c in d.predictor_calls)  # every call carries one
        assert "first_drawable_calls" not in record.metadata

    def test_a_called_substrate_raichu_cannot_draw_is_a_warning_and_the_drawn_one_is_the_next_call(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [paras_domain("N1", 1, [(AS, "4clBza", 1.0), (NN, "Ala", 0.5)]), paras_domain("N2", 1, [(AS, "Ile", 1.0)])]
        _, _, record = run(monkeypatch, domains)
        assert record.predicted_structure_smiles == peptide("alanine", "isoleucine")
        first = record.a_domains[0]
        assert first.selection_basis is not None and first.selection_basis.drawn_rule == DRAWN_RULE_FIRST_DRAWABLE
        assert first.selection_basis.warnings == ["drawn_differs_from_called", "non_drawable_call_outranks_drawable"]
        stages = [w for w in record.metadata["chemical_structure_warnings"] if w["stage"] == "substrate-selection"]
        assert len(stages) == 1 and "N1_A1" in stages[0]["message"] and "drawn_differs_from_called" in stages[0]["message"]
        assert "first_drawable_calls" in record.metadata  # D19's record stays true: the called call set aside, the drawn one used

    def test_the_first_a_domain_opens_the_line_and_may_be_drawn_with_an_acid_the_others_may_not(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [
            paras_domain("N1", 1, [(AS, "Ala", 1.0), (PARAS, "anthranilic acid", 0.9)]),
            paras_domain("N2", 1, [(AS, "Ile", 1.0), (PARAS, "anthranilic acid", 0.9)]),
        ]
        _, _, record = run(monkeypatch, domains)
        first, second = record.a_domains
        assert first.substrate_drawn is not None and first.substrate_drawn.substrate == "anthranilic acid"
        assert second.substrate_called is not None and second.substrate_called.substrate == "anthranilic acid"
        assert second.substrate_drawn is not None and second.substrate_drawn.substrate == "Ile"  # not an acid at module 2

    def test_a_record_that_holds_no_structure_records_the_called_substrate_and_draws_nothing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from funsuite_bgc_np.chemical_structure import ChemicalStructurePredictor as Predictor

        domains = [paras_domain("N1", 1, [(AS, "Leu", 1.0), (PARAS, "isoleucine", 0.9)])]
        selected = Predictor()._select_substrates(domains)  # noqa: SLF001
        undrawn = Predictor._not_drawn(selected, "no structure is drawn on this route")  # noqa: SLF001
        (dom,) = undrawn
        assert dom.substrate_called is not None and dom.substrate_called.tool == PARAS and dom.substrate_drawn is None
        assert dom.selection_basis is not None and dom.selection_basis.drawn_rule == DRAWN_RULE_NOT_DRAWN
        assert dom.selection_basis.warnings == [] and dom.selection_basis.reason.endswith("no structure is drawn on this route")

    def test_an_at_domain_is_not_selected(self) -> None:
        at = ADomainFeature(domain_id="AT1", locus_tag="L", domain_type="AT", tool="antiSMASH_PKSPredictor", predicted_substrate="mal")
        (out,) = ChemicalStructurePredictor()._select_substrates([at])  # noqa: SLF001
        assert out == at and out.selection_basis is None

    def test_the_report_records_the_rule_and_what_it_did(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        domains = [paras_domain("N1", 1, [(AS, "Leu", 1.0), (PARAS, "isoleucine", 0.9)]), paras_domain("N2", 1, [(AS, "Ala", 1.0)])]
        from funsuite_bgc_np.consolidation.models import ConsolidatedSampleReport
        from routing_testkit import nrps_line, with_evidence

        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: list(domains))
        FakeRaichu(monkeypatch)
        source = tmp_path / "fungi_bgc_consolidated.json"
        source.write_text(
            ConsolidatedSampleReport(sample_id="s", created_at="now", bgcs=[bgc_with_genes("N1", "N2")]).model_dump_json(), encoding="utf-8"
        )
        report = ChemicalStructurePredictor().process_sample(source, output_path=tmp_path / "out" / "chemical_structure.json", skip_bgc_map=True)
        meta = report.metadata["substrate_selection"]
        assert (meta["version"], meta["order"], meta["paras_vote_fraction_floor"]) == ("1", ["PARAS", "antiSMASH", "Stachelhaus-NN", "MASPR"], 0.6)
        assert meta["domains_selected"] == 2 and meta["called_by_paras_above_floor"] == 1 and meta["drawn_differs_from_called"] == 0
        assert meta["method"] == "funsuite-heuristic:substrate-selection" and "provisional" in meta["floor_status"]
        assert meta["taxon_reference"] is None or meta["taxon_reference"]["method"] == "funsuite-heuristic:substrate-selection"  # the installed table, or why none
        written = json.loads((tmp_path / "out" / "chemical_structure.json").read_text(encoding="utf-8"))
        assert written["metadata"]["substrate_selection"]["domains_selected"] == 2
        assert written["predictions"][0]["a_domains"][0]["substrate_called"]["tool"] == PARAS
