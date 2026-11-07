"""T234, T238: where the predictors of an ``A_ASSEMBLE`` locus disagree about a substrate, the alternatives are assembled up to the cap.

Decision D17 (``docs/chemical_structure_routing.md``, gate G5): "where predictors disagree keep the top-k alternatives and the
assembly cap of 8"; above the cap the top assembly stands and the record says so (``combinatorial_cap_exceeded``). The
alternatives are RAIChU's output for the other substrate combinations, ranked from 2, flagged (T113) and offered to no scorer.
Decision D19 (T238) refines two things: the predictors' own calls come first and a recorded top-k substrate is added only
while the combinations still fit the cap; and the headline uses, for an A domain whose top call RAIChU cannot draw, the first
call it can (the top-call combination is then a ranked alternative).

The choice of combinations is pure (:mod:`funsuite_bgc_np.assembly_alternatives`) and tested on synthetic records: 0, 1, 2, 8
and 9 combinations, predictors that agree, one predictor alone, a domain with no call, the exceed flag, determinism,
idempotence, ordering, the top-k that fit and the ones that do not (in what order they are tried), the first drawable call
(drawable top call, undrawable top + drawable second, none drawable, one predictor, per domain, MASPR first). The
orchestration is tested with a stand-in for RAIChU that builds a peptide SMILES from the substrates it is given and takes its
choice of substrate from the real :meth:`RaichuRunner.resolve_substrate` (so a test fails when an alternative is assembled
from a substrate it was not asked for); one integration class runs the real RAIChU on the trimmed region of the demo BGC_008
(``-m integration``, ``funsuite-raichu``). Nothing here needs ``funsuite setup`` or the network.
"""

from __future__ import annotations

import ast
import importlib.util
import itertools
import json
import math
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from routing_testkit import nrps_line, with_evidence

from funsuite_bgc_np import assembly_alternatives as alt
from funsuite_bgc_np.consolidation.models import (
    ASSEMBLY_ALTERNATIVES_METHOD,
    ADomainFeature,
    AlternativesSearch,
    ConsolidatedBGC,
    DisagreeingDomain,
    GeneFeature,
    MobilomeContext,
    PredictorCall,
    ChemicalStructureReport,
    SubstrateOption,
    TierAStructurePrediction,
)
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.routing_evidence import RoutingEvidenceSources
from funsuite_bgc_np.chemical_structure import (
    RAICHU_NRPS_UNKNOWN,
    RAICHU_PKS_WILDCARD,
    RaichuRunner,
    ChemicalStructurePredictor,
)
from funsuite_bgc_np.structure_routing import RoutingParameters

pytestmark = pytest.mark.heuristic  # the choice of combinations is FunSuite's: funsuite-heuristic:assembly-alternatives

SRC = Path(__file__).resolve().parent.parent / "src" / "funsuite_bgc_np"
FIXTURES = Path(__file__).parent / "fixtures" / "routing"
AS, NN, MASPR = "antiSMASH_NRPSPredictor", "Stachelhaus-NN", "MASPR"
NO_RAICHU = importlib.util.find_spec("raichu") is None

#: What the stand-in RAIChU draws for a substrate, one residue each, so that a different substrate is a different SMILES.
RESIDUES = {
    "alanine": "N[C@@H](C)C(=O)",
    "leucine": "N[C@@H](CC(C)C)C(=O)",
    "isoleucine": "N[C@@H]([C@@H](C)CC)C(=O)",
    "valine": "N[C@@H](C(C)C)C(=O)",
    "serine": "N[C@@H](CO)C(=O)",
    "glycine": "NCC(=O)",
    "tryptophan": "N[C@@H](CC1=CNc2c1cccc2)C(=O)",
    "phenylalanine": "N[C@@H](Cc1ccccc1)C(=O)",
    "proline": "N1CCC[C@H]1C(=O)",
    "anthranilic acid": "Nc1ccccc1C(=O)",  # an acid: RAIChU draws it only as the first module (T453)
    RAICHU_NRPS_UNKNOWN: "NC([*])C(=O)",  # RAIChU's wildcard atom
}


# ---------------------------------------------------------------------------------------------
# builders
# ---------------------------------------------------------------------------------------------


def a_domain(tag: str, index: int, calls: list[tuple[str, str]], alternatives: tuple[str, ...] = (), *, domain_id: str | None = None) -> ADomainFeature:
    """An A domain whose predictors made ``calls`` (``(tool, substrate)``, the first is the headline's, rank 1)."""
    first_tool, first_substrate = calls[0]
    return ADomainFeature(
        domain_id=domain_id or f"{tag}_A{index}",
        locus_tag=tag,
        domain_type="A",
        start=1000 + 5000 * (ord(tag[-1]) - ord("0")) + 1000 * index,
        end=1900 + 5000 * (ord(tag[-1]) - ord("0")) + 1000 * index,
        strand=1,
        predicted_substrate=first_substrate,
        tool=first_tool,
        alternative_substrates=[{"substrate": s, "confidence": None} for s in alternatives],
        predictor_calls=[PredictorCall(tool=tool, substrate=sub, rank=rank) for rank, (tool, sub) in enumerate(calls, start=1)],
    )


def to_raichu(substrate: str) -> str | None:
    return RaichuRunner.map_substrate(substrate)


ROOMY = 10**6  # a cap no test of the options' order and merging comes near: the cap pressure on the top-k has its own tests


def calls_of(domain: ADomainFeature, headline: tuple[str, str] | None = None) -> alt.DomainCalls:
    return alt.DomainCalls(domain.domain_id, domain.locus_tag, domain.predictor_calls, domain.alternative_substrates, headline)


def options_of(domain: ADomainFeature, headline: tuple[str, str] | None = None, cap: int = ROOMY) -> list[SubstrateOption]:
    """The options one domain offers (``[]`` when its predictors do not disagree); the cap defaults to one that never bites."""
    chosen = alt.choose_options([calls_of(domain, headline)], cap, to_raichu, RAICHU_NRPS_UNKNOWN)
    return chosen[0].options if chosen else []


def disagreeing(*sizes: int) -> list[DisagreeingDomain]:
    """Domains offering ``sizes[i]`` options each, for the plan."""
    return [
        DisagreeingDomain(
            domain_id=f"D{i}",
            locus_tag="L",
            options=[SubstrateOption(substrate=f"S{j}", raichu_substrate=f"substrate-{j}") for j in range(size)],
        )
        for i, size in enumerate(sizes)
    ]


class FakeRaichu:
    """Stands in for ``RaichuRunner.predict_structure``: a peptide of the substrates it is handed, one module per A domain.

    ``region`` maps a ``domain_id`` to the RAIChU substrate an antiSMASH region file would already hold for its module: an unforced
    domain is drawn with it (RAIChU never overwrites what it resolved), a forced one with the call it is handed. ``tail`` adds the
    module RAIChU reads from antiSMASH's C-terminal condensation domain (no A domain, drawn as a wildcard atom), ``same`` maps a
    substrate to another's residue (two substrates, one molecule), ``fail`` makes a combination that contains one of these
    substrates unassemblable, ``ignore_forced`` makes the stand-in draw the headline substrate whatever it is told (a module that
    kept antiSMASH's value), ``drop_modules`` leaves a domain out of RAIChU's record of the assembly.
    """

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        *,
        region: dict[str, str] | None = None,
        tail: bool = False,
        same: dict[str, str] | None = None,
        fail: set[str] | None = None,
        ignore_forced: bool = False,
        drop_modules: set[str] | None = None,
    ) -> None:
        self.calls: list[dict[str, Any]] = []
        self.region, self.tail, self.same, self.fail = region or {}, tail, same or {}, fail or set()
        self.ignore_forced, self.drop_modules = ignore_forced, drop_modules or set()
        self.headline: dict[str, str] = {}
        fake = self

        def structure(self_: Any, bgc: ConsolidatedBGC, domains: Any, **kwargs: Any) -> dict[str, Any]:
            return fake.assemble(domains, **kwargs)

        monkeypatch.setattr(RaichuRunner, "predict_structure", structure)

    def assemble(self, domains: Any, *, forced_domains: Any = (), output_svg_dir: Any = None, **kwargs: Any) -> dict[str, Any]:
        forced = set(forced_domains)
        modules, residues, names = [], [], []
        first_call = not self.calls
        for dom in domains:
            # the real rule (RaichuRunner.resolve_substrate): the top call, or for an unforced A domain whose top call RAIChU cannot
            # draw the first call it can (T238); a region-resolved module keeps the region's substrate, as RAIChU does
            called, provenance = RaichuRunner.resolve_substrate(
                dom, is_pks=dom.domain_type != "A", is_starter=not modules, first_drawable=dom.domain_id not in forced
            )
            resolved = dom.domain_id in self.region and dom.domain_id not in forced
            key = called if dom.domain_id in forced else self.region.get(dom.domain_id, called)
            if first_call:
                self.headline[dom.domain_id] = key
            elif self.ignore_forced and dom.domain_id in forced:
                key = self.headline[dom.domain_id]
            if dom.domain_type == "A":  # an AT domain is a module of the record too, but this stand-in draws no residue for it
                names.append(key)
                residues.append(RESIDUES[self.same.get(key, key)])
            if dom.domain_id not in self.drop_modules:
                module = {"module_index": len(modules), "domain_id": dom.domain_id, "raichu_substrate": key, "predicted_substrate": dom.predicted_substrate}
                modules.append(module if resolved else {**module, **provenance, "raichu_substrate": key, "module_index": len(modules)})
        if self.tail:
            modules.append({"module_index": len(modules), "domain_id": None, "raichu_substrate": RAICHU_NRPS_UNKNOWN})
            residues.append(RESIDUES[RAICHU_NRPS_UNKNOWN])
        self.calls.append({"substrates": names, "forced": sorted(forced), "svg": output_svg_dir})
        if any(name in self.fail for name in names):
            return {"smiles": None, "details": {"source_mode": "antismash_region", "modules": modules, "error": "ValueError: could not release the chain"}}
        return {"smiles": "".join(residues) + "O", "cyclic_smiles": [], "details": {"source_mode": "antismash_region", "modules": modules}}


def bgc_with_genes(*tags: str) -> ConsolidatedBGC:
    return ConsolidatedBGC(
        consolidated_id="BGC_001_scaffold_1",
        scaffold="scaffold_1",
        consensus_class="NRPS",
        consensus_tier="High",
        max_start=1000,
        max_end=40000,
        genes=[GeneFeature(locus_tag=tag, start=1000 + 5000 * i, end=5000 + 5000 * i, strand=1, is_core=True) for i, tag in enumerate(tags)],
        mobilome=MobilomeContext(),
    )


def run(
    monkeypatch: pytest.MonkeyPatch, domains: list[ADomainFeature], predict: dict[str, Any] | None = None, **raichu: Any
) -> tuple[FakeRaichu, ChemicalStructurePredictor, TierAStructurePrediction]:
    """Predict an ``A_ASSEMBLE`` locus (N1, N2) whose A domains are ``domains``, RAIChU replaced by the stand-in."""
    with_evidence(monkeypatch, nrps_line("N1", "N2"))
    monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: list(domains))
    fake = FakeRaichu(monkeypatch, **raichu)
    predictor = ChemicalStructurePredictor()
    record = predictor.predict_bgc(bgc_with_genes("N1", "N2"), skip_bgc_map=True, defer_bgc_map=True, **(predict or {}))
    assert record.structure_route == "A_ASSEMBLE"
    return fake, predictor, record


def peptide(*keys: str) -> str:
    return "".join(RESIDUES[k] for k in keys) + "O"


# ---------------------------------------------------------------------------------------------
# which domains disagree, and what they offer
# ---------------------------------------------------------------------------------------------


class TestWhichDomainsDisagree:
    def test_predictors_that_agree_offer_nothing(self) -> None:
        assert options_of(a_domain("N1", 1, [(AS, "Leu"), (NN, "Leu")], ("Leu", "Ile", "Val"))) == []

    def test_two_spellings_of_one_amino_acid_agree(self) -> None:
        assert options_of(a_domain("N1", 1, [(AS, "Ala"), (NN, "alanine")])) == []

    def test_one_predictor_alone_disagrees_with_nobody_however_many_alternatives_it_recorded(self) -> None:
        assert options_of(a_domain("N1", 1, [(AS, "Leu")], ("Leu", "Ile", "Val", "Gly", "Ala"))) == []

    def test_a_domain_no_predictor_called_offers_nothing(self) -> None:
        domain = a_domain("N1", 1, [(AS, "Leu")]).model_copy(update={"predictor_calls": [], "predicted_substrate": None})
        assert options_of(domain) == []
        placeholders = a_domain("N1", 1, [(AS, "X"), (NN, "Unknown")])
        assert options_of(placeholders) == []  # X and Unknown are no call

    def test_two_predictors_that_differ_offer_both_in_the_order_of_preference(self) -> None:
        options = options_of(a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]))
        assert [(o.substrate, o.raichu_substrate) for o in options] == [("Leu", "leucine"), ("Ile", "isoleucine")]
        assert [[p.tool for p in o.predictors] for o in options] == [[AS], [NN]]
        assert [p.rank for o in options for p in o.predictors] == [1, 2]

    def test_the_recorded_top_k_follows_the_calls_and_merges_with_an_option_it_repeats(self) -> None:
        domain = a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")], ("Leu", "Val", "isoleucine", "ile", "Gly"))
        options = options_of(domain)
        assert [o.substrate for o in options] == ["Leu", "Ile", "Val", "Gly"]  # 'isoleucine' is Ile's other spelling: no fifth option
        assert [o.also_spelled for o in options] == [[], ["isoleucine"], [], []]  # 'ile' differs from 'Ile' by case only
        assert [o.predictors == [] for o in options] == [False, False, True, True]  # Val and Gly come from the top-k alone

    def test_substrates_raichu_cannot_name_are_one_option(self) -> None:
        """antiSMASH's 4clBza and 2clBza are both drawn as the sentinel: assembling both would repeat one structure."""
        domain = a_domain("N1", 1, [(AS, "4clBza"), (NN, "Ala")], ("4clBza", "2clBza"))
        options = options_of(domain)
        assert [(o.substrate, o.raichu_substrate, o.also_spelled) for o in options] == [
            ("4clBza", RAICHU_NRPS_UNKNOWN, ["2clBza"]),
            ("Ala", "alanine", []),
        ]

    def test_predictors_that_differ_only_among_unmappable_substrates_offer_one_option_so_nothing(self) -> None:
        assert options_of(a_domain("N1", 1, [(AS, "4clBza"), (NN, "2clBza")])) == []

    def test_the_substrate_the_headline_used_is_option_zero_whoever_called_it(self) -> None:
        """RAIChU keeps antiSMASH's substrate for a module its region file resolved, so the headline may use the second call."""
        domain = a_domain("N1", 1, [(MASPR, "Val"), (AS, "Leu"), (NN, "Ile")])
        options = options_of(domain, headline=("leucine", "leucine"))
        assert [o.raichu_substrate for o in options] == ["leucine", "valine", "isoleucine"]
        assert [o.predictors[0].tool for o in options] == [AS, MASPR, NN]

    def test_a_headline_substrate_nobody_called_is_option_zero_too(self) -> None:
        domain = a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")])
        options = options_of(domain, headline=("serine", "serine"))
        assert [(o.substrate, o.predictors) for o in options][0] == ("serine", [])
        assert [o.raichu_substrate for o in options] == ["serine", "leucine", "isoleucine"]

    def test_the_order_of_the_input_changes_nothing(self) -> None:
        domain = a_domain("N1", 1, [(MASPR, "Val"), (AS, "Leu"), (NN, "Ile")], ("Val", "Gly", "Ser"))
        reference = options_of(domain)
        for order in itertools.permutations(domain.predictor_calls):
            shuffled = domain.model_copy(update={"predictor_calls": list(order)})
            assert options_of(shuffled) == reference

    def test_options_are_a_record_of_the_input_never_a_set_iteration(self) -> None:
        domain = a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")], ("Val", "Gly"))
        assert options_of(domain) == options_of(domain.model_copy(deep=True))


# ---------------------------------------------------------------------------------------------
# the recorded top-k against the cap (T238, decision D19)
# ---------------------------------------------------------------------------------------------


def chosen(cap: int, *domains: ADomainFeature, headlines: dict[str, tuple[str, str]] | None = None) -> list[DisagreeingDomain]:
    inputs = [calls_of(d, (headlines or {}).get(d.domain_id)) for d in domains]
    return alt.choose_options(inputs, cap, to_raichu, RAICHU_NRPS_UNKNOWN)


def product(found: list[DisagreeingDomain]) -> int:
    out = 1
    for entry in found:
        out *= len(entry.options)
    return out


class TestTheRecordedTopKAgainstTheCap:
    """The predictors' own calls first; each recorded top-k substrate one by one, only while the product still fits."""

    def test_the_top_k_that_fits_is_added_in_the_order_recorded(self) -> None:
        (only,) = chosen(8, a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")], ("Leu", "Val", "Gly", "Ser")))
        assert [o.substrate for o in only.options] == ["Leu", "Ile", "Val", "Gly", "Ser"] and only.top_k_skipped == []

    def test_a_domain_alone_stops_at_the_cap_and_names_what_it_skipped_in_the_order_recorded(self) -> None:
        recorded = tuple(("Val", "Gly", "Ser", "Thr", "Cys", "Met", "His", "Lys", "Arg"))  # nine more than the two calls
        (only,) = chosen(8, a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")], recorded))
        assert [o.substrate for o in only.options] == ["Leu", "Ile", "Val", "Gly", "Ser", "Thr", "Cys", "Met"]  # exactly 8
        assert only.top_k_skipped == ["His", "Lys", "Arg"]

    def test_zero_one_and_two_disagreeing_domains(self) -> None:
        agree = a_domain("N1", 1, [(AS, "Leu"), (NN, "Leu")], ("Val",))
        one = a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly")], ("Ser",))
        two = a_domain("N3", 1, [(AS, "Cys"), (NN, "Met")])
        assert chosen(8, agree) == []
        assert [d.domain_id for d in chosen(8, agree, one)] == ["N2_A1"]  # the domain that agrees offers no top-k either
        assert [d.domain_id for d in chosen(8, agree, one, two)] == ["N2_A1", "N3_A1"]

    def test_the_candidates_are_taken_one_recorded_rank_at_a_time_across_the_domains(self) -> None:
        """Rank-major, not domain-major: with cap 9, N1's first and N2's first are added (3 x 3 = 9) before N1's second (4 x 3)
        is tried; a domain-major order would give N1 both and leave N2 with none (4 x 2 = 8, then 4 x 3 = 12)."""
        first = a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")], ("Val", "Gly"))
        second = a_domain("N2", 1, [(AS, "Ala"), (NN, "Ser")], ("Cys", "Met"))
        one, two = chosen(9, first, second)
        assert [o.substrate for o in one.options] == ["Leu", "Ile", "Val"] and one.top_k_skipped == ["Gly"]
        assert [o.substrate for o in two.options] == ["Ala", "Ser", "Cys"] and two.top_k_skipped == ["Met"]
        assert product([one, two]) == 9

    def test_a_candidate_that_does_not_fit_is_skipped_and_the_next_is_tried_if_it_fits(self) -> None:
        """N1 has 2 options and N2 has 4: adding to N1 makes 3 x 4 = 12 > 11 (skipped); adding to N2 makes 2 x 5 = 10 (fits)."""
        small = a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")], ("Val",))
        large = a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly"), (MASPR, "Ser"), ("PARAS", "Thr")], ("Cys",))
        one, two = chosen(11, small, large)
        assert one.top_k_skipped == ["Val"] and [o.substrate for o in one.options] == ["Leu", "Ile"]
        assert two.top_k_skipped == [] and [o.substrate for o in two.options] == ["Ala", "Gly", "Ser", "Thr", "Cys"]
        assert product([one, two]) == 10

    def test_once_a_domain_has_a_skipped_candidate_none_of_its_later_ones_is_added(self) -> None:
        """The product only grows, so what did not fit cannot fit later: the skipped list is a suffix of the recorded list."""
        small = a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")], ("Val", "Gly", "Ser"))
        large = a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly"), (MASPR, "Ser")], ("Cys", "Met"))
        one, two = chosen(9, small, large)
        for entry, recorded in ((one, ["Val", "Gly", "Ser"]), (two, ["Cys", "Met"])):
            kept = [o.substrate for o in entry.options if o.substrate in recorded]
            assert recorded == kept + entry.top_k_skipped  # a prefix was added, the rest skipped, in the order recorded

    def test_the_predictors_own_calls_alone_above_the_cap_skip_every_candidate(self) -> None:
        a = a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile"), (MASPR, "Val")], ("Gly",))
        b = a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly"), (MASPR, "Ser")], ("Thr",))
        one, two = chosen(8, a, b)
        assert (len(one.options), len(two.options), one.top_k_skipped, two.top_k_skipped) == (3, 3, ["Gly"], ["Thr"])
        plan = alt.plan_search([one, two], 8)
        assert plan.combinations == 9 and plan.exceeded and plan.selected == ()

    def test_a_recorded_substrate_that_is_an_option_already_is_folded_in_and_costs_nothing_even_at_the_cap(self) -> None:
        domain = a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")], ("isoleucine", "Leucine", "Val"))
        (only,) = chosen(2, domain)  # the calls alone already make 2 = the cap
        assert [o.substrate for o in only.options] == ["Leu", "Ile"] and only.options[1].also_spelled == ["isoleucine"]
        assert only.top_k_skipped == ["Val"]  # the only real candidate; 'Leucine' differs from 'Leu' by case: not listed twice

    def test_substrates_raichu_cannot_name_are_one_candidate_and_one_slot(self) -> None:
        domain = a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")], ("hydrophobic-aliphatic", "Val", "4clBza"))
        (only,) = chosen(4, domain)
        assert [o.raichu_substrate for o in only.options] == ["leucine", "isoleucine", RAICHU_NRPS_UNKNOWN, "valine"]
        assert only.options[2].substrate == "hydrophobic-aliphatic" and only.options[2].also_spelled == ["4clBza"]
        (tight,) = chosen(3, domain)  # one slot left: the unnameable pair takes it (recorded first), Val is skipped
        assert [o.substrate for o in tight.options] == ["Leu", "Ile", "hydrophobic-aliphatic"] and tight.top_k_skipped == ["Val"]
        (none,) = chosen(2, domain)
        assert none.top_k_skipped == ["hydrophobic-aliphatic", "4clBza", "Val"]  # both spellings of a skipped candidate are named

    def test_the_result_is_deterministic_whatever_the_order_of_the_calls(self) -> None:
        first = a_domain("N1", 1, [(MASPR, "Val"), (AS, "Leu"), (NN, "Ile")], ("Gly", "Ser", "Thr"))
        second = a_domain("N2", 1, [(AS, "Ala"), (NN, "Cys")], ("Met", "His"))
        reference = chosen(8, first, second)
        assert chosen(8, first, second) == reference
        for order in itertools.permutations(first.predictor_calls):
            assert chosen(8, first.model_copy(update={"predictor_calls": list(order)}), second) == reference
        assert first == a_domain("N1", 1, [(MASPR, "Val"), (AS, "Leu"), (NN, "Ile")], ("Gly", "Ser", "Thr"))  # the input is not touched

    def test_the_options_never_exceed_the_cap_unless_the_calls_alone_do(self) -> None:
        """For every cap from 1 to 39: the product fits the cap, or the calls alone exceeded it and then nothing was added."""
        specs = [("Leu", "Ile", ("Val", "Gly", "Ser")), ("Ala", "Cys", ("Met", "His")), ("Tyr", "Phe", ("Trp",)), ("Arg", "Lys", ())]
        domains = [a_domain(f"N{i}", 1, [(AS, a), (NN, b)], rest) for i, (a, b, rest) in enumerate(specs, start=1)]
        calls_alone = math.prod(len(options_of(d.model_copy(update={"alternative_substrates": []}))) for d in domains)
        assert calls_alone == 16
        for cap in range(1, 40):
            found = chosen(cap, *domains)
            if calls_alone > cap:
                assert all(len(entry.options) == 2 for entry in found)  # nothing fits when the calls alone do not
            else:
                assert product(found) <= cap


# ---------------------------------------------------------------------------------------------
# the first drawable call (T238, decision D19)
# ---------------------------------------------------------------------------------------------


def call(tool: str, substrate: str, rank: int) -> PredictorCall:
    return PredictorCall(tool=tool, substrate=substrate, rank=rank)


class TestTheFirstDrawableCall:
    def test_the_top_call_when_it_is_drawable(self) -> None:
        chosen_call = alt.first_drawable_call([call(AS, "Leu", 1), call(NN, "Ile", 2)], to_raichu)
        assert chosen_call is not None and (chosen_call.tool, chosen_call.substrate) == (AS, "Leu")

    def test_the_second_call_when_the_top_one_cannot_be_drawn(self) -> None:
        chosen_call = alt.first_drawable_call([call(AS, "4clBza", 1), call(NN, "Ala", 2)], to_raichu)
        assert chosen_call is not None and (chosen_call.tool, chosen_call.substrate, chosen_call.rank) == (NN, "Ala", 2)

    def test_the_first_of_several_drawable_calls_and_never_a_later_one(self) -> None:
        calls = [call(MASPR, "Hyv-d", 1), call(AS, "hydrophobic-aliphatic", 2), call(NN, "Val", 3), call("other", "Ala", 4)]
        chosen_call = alt.first_drawable_call(calls, to_raichu)
        assert chosen_call is not None and (chosen_call.tool, chosen_call.substrate) == (NN, "Val")

    def test_none_when_no_call_can_be_drawn(self) -> None:
        assert alt.first_drawable_call([call(AS, "4clBza", 1), call(NN, "2clBza", 2)], to_raichu) is None
        assert alt.first_drawable_call([], to_raichu) is None
        assert alt.first_drawable_call([call(AS, "X", 1), call(NN, "Unknown", 2)], to_raichu) is None  # a placeholder is no call

    def test_the_order_is_the_rank_not_the_order_of_the_list(self) -> None:
        calls = [call(NN, "Ala", 2), call(AS, "4clBza", 1), call(MASPR, "Val", 3)]
        chosen_call = alt.first_drawable_call(calls, to_raichu)
        assert chosen_call is not None and chosen_call.substrate == "Ala"
        assert alt.first_drawable_call(list(reversed(calls)), to_raichu) == chosen_call

    def test_only_what_the_one_mapping_names_is_drawable(self) -> None:
        """Not a list of this module's own: whatever ``RaichuRunner.map_substrate`` names is, and nothing else."""
        names = {"Leu": "leucine", "Ala": "alanine", "Orn": "ornithine"}
        assert alt.first_drawable_call([call(AS, "4clBza", 1), call(NN, "Orn", 2)], names.get) is not None
        assert alt.first_drawable_call([call(AS, "4clBza", 1), call(NN, "Orn", 2)], {}.get) is None
        assert RaichuRunner.map_substrate("Orn") == "ornithine" and RaichuRunner.map_substrate("dab") is None  # the Chemical Structure mapping


class TestResolveSubstrateAppliesTheRule:
    """``RaichuRunner.resolve_substrate``: the one place a module's substrate is chosen (no RAIChU import needed)."""

    def test_a_drawable_top_call_is_used_as_before(self) -> None:
        domain = a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")])
        substrate, provenance = RaichuRunner.resolve_substrate(domain, is_pks=False)
        assert substrate == "leucine" and provenance["substrate_source"] == "chemical-structure-domain-call"
        assert provenance["substrate_tool"] == AS and "selection_method" not in provenance and "top_call" not in provenance

    def test_an_undrawable_top_call_with_a_drawable_second_uses_the_second_and_says_why(self) -> None:
        domain = a_domain("N1", 1, [(AS, "4clBza"), (NN, "Ala")]).model_copy(update={"confidence": 1.0})
        substrate, provenance = RaichuRunner.resolve_substrate(domain, is_pks=False)
        assert substrate == "alanine"
        assert provenance["substrate_source"] == "chemical-structure-first-drawable-call" == provenance["substrate_source"]
        assert (provenance["predicted_substrate"], provenance["raichu_substrate"]) == ("Ala", "alanine")
        assert (provenance["substrate_tool"], provenance["selection_rank"]) == (NN, 2)
        assert provenance["selection_method"] == "funsuite-heuristic:first-drawable-call"
        assert provenance["top_call"] == {"substrate": "4clBza", "tool": AS, "method": None, "confidence": 1.0}
        assert "4clBza" in provenance["selection_reason"] and AS in provenance["selection_reason"] and "Ala" in provenance["selection_reason"]
        assert provenance["domain_id"] == domain.domain_id

    def test_no_drawable_call_keeps_the_top_call_and_the_sentinel(self) -> None:
        domain = a_domain("N1", 1, [(AS, "4clBza"), (NN, "2clBza")])
        substrate, provenance = RaichuRunner.resolve_substrate(domain, is_pks=False)
        assert substrate == RAICHU_NRPS_UNKNOWN and provenance["substrate_source"] == "unmapped-domain-call"
        assert provenance["predicted_substrate"] == "4clBza" and "top_call" not in provenance

    def test_one_predictor_alone_changes_nothing(self) -> None:
        domain = a_domain("N1", 1, [(AS, "4clBza")], ("4clBza", "2clBza", "Ala"))  # a recorded top-k is no second call
        substrate, provenance = RaichuRunner.resolve_substrate(domain, is_pks=False)
        assert substrate == RAICHU_NRPS_UNKNOWN and provenance["substrate_source"] == "unmapped-domain-call"

    def test_a_forced_call_is_exactly_the_call_asked_for(self) -> None:
        domain = a_domain("N1", 1, [(AS, "4clBza"), (NN, "Ala")])
        substrate, provenance = RaichuRunner.resolve_substrate(domain, is_pks=False, first_drawable=False)
        assert substrate == RAICHU_NRPS_UNKNOWN and provenance["substrate_source"] == "unmapped-domain-call"

    def test_a_pks_module_is_never_switched(self) -> None:
        """Even with a second call the NRPS mapping could name (``Ala``: the rule must not be what keeps an AT domain alone)."""
        domain = a_domain("N1", 1, [(AS, "pk"), (NN, "Ala")]).model_copy(update={"domain_type": "AT"})
        substrate, provenance = RaichuRunner.resolve_substrate(domain, is_pks=True, is_starter=False)
        assert substrate == RAICHU_PKS_WILDCARD and provenance["substrate_source"] == "unmapped-domain-call"

    def test_a_domain_nobody_called_is_not_computed(self) -> None:
        substrate, provenance = RaichuRunner.resolve_substrate(None, is_pks=False)
        assert substrate == RAICHU_NRPS_UNKNOWN and provenance["substrate_source"] == "not_computed"

    def test_the_rule_is_per_domain_and_reads_that_domains_calls_only(self) -> None:
        one = a_domain("N1", 1, [(AS, "4clBza"), (NN, "Ala")])
        other = a_domain("N2", 1, [(AS, "Trp"), (NN, "Ala")])
        third = a_domain("N3", 1, [(AS, "hydrophobic-aliphatic"), (NN, "Val")])
        assert [RaichuRunner.resolve_substrate(d, is_pks=False)[0] for d in (one, other, third)] == ["alanine", "tryptophan", "valine"]
        assert [RaichuRunner.resolve_substrate(d, is_pks=False)[1]["substrate_source"] for d in (one, other, third)] == [
            "chemical-structure-first-drawable-call", "chemical-structure-domain-call", "chemical-structure-first-drawable-call"
        ]


# ---------------------------------------------------------------------------------------------
# how many combinations, which ones, in which order
# ---------------------------------------------------------------------------------------------


class TestThePlan:
    @pytest.mark.parametrize(
        ("sizes", "combinations", "exceeded"),
        [((), 1, False), ((2,), 2, False), ((2, 2), 4, False), ((2, 2, 2), 8, False), ((3, 3), 9, True), ((2, 2, 2, 2), 16, True), ((9,), 9, True), ((8,), 8, False)],
    )
    def test_the_combinations_and_the_cap(self, sizes: tuple[int, ...], combinations: int, exceeded: bool) -> None:
        plan = alt.plan_search(disagreeing(*sizes), cap=8)
        assert (plan.combinations, plan.exceeded) == (combinations, exceeded)
        assert len(plan.selected) == (0 if exceeded else combinations - 1)  # the headline is the other one; above the cap, none

    def test_no_domain_is_one_combination_and_nothing_to_assemble(self) -> None:
        plan = alt.plan_search([], cap=8)
        assert (plan.combinations, plan.exceeded, plan.selected) == (1, False, ())

    def test_eight_combinations_are_all_assembled_and_nine_none(self) -> None:
        assert len(alt.plan_search(disagreeing(2, 2, 2), cap=8).selected) == 7
        nine = alt.plan_search(disagreeing(3, 3), cap=8)
        assert nine.exceeded and nine.selected == ()

    def test_the_cap_is_a_parameter_not_a_literal(self) -> None:
        assert alt.plan_search(disagreeing(2, 2), cap=3).exceeded
        assert not alt.plan_search(disagreeing(2, 2), cap=4).exceeded

    def test_the_headline_is_never_selected_and_every_other_combination_once(self) -> None:
        plan = alt.plan_search(disagreeing(3, 2, 2), cap=12)
        assert (0, 0, 0) not in plan.selected and len(plan.selected) == len(set(plan.selected)) == 11
        assert set(plan.selected) == set(itertools.product(range(3), range(2), range(2))) - {(0, 0, 0)}

    def test_closest_to_the_headline_first_then_in_domain_order(self) -> None:
        plan = alt.plan_search(disagreeing(3, 2), cap=8)
        assert plan.selected == ((0, 1), (1, 0), (2, 0), (1, 1), (2, 1))
        three = alt.plan_search(disagreeing(2, 2, 2), cap=8)
        assert three.selected == ((0, 0, 1), (0, 1, 0), (1, 0, 0), (0, 1, 1), (1, 0, 1), (1, 1, 0), (1, 1, 1))

    def test_the_plan_is_deterministic_and_idempotent(self) -> None:
        domains = disagreeing(3, 2, 2)
        first = alt.plan_search(domains, cap=12)
        assert alt.plan_search(domains, cap=12) == first
        assert alt.plan_search(list(domains), cap=12) == first and domains == disagreeing(3, 2, 2)  # the input is not touched

    def test_the_search_record_adds_up(self) -> None:
        plan = alt.plan_search(disagreeing(2, 2), cap=8)
        record = alt.search_record(plan, attempted=3, duplicates_dropped=1)
        assert (record.combinations, record.attempted, record.not_tried, record.duplicates_dropped) == (4, 3, 0, 1)
        assert record.method == ASSEMBLY_ALTERNATIVES_METHOD == "funsuite-heuristic:assembly-alternatives"
        over = alt.search_record(alt.plan_search(disagreeing(3, 3), cap=8), attempted=0, duplicates_dropped=0)
        assert (over.combinations, over.combinatorial_cap_exceeded, over.attempted, over.not_tried) == (9, True, 0, 8)


# ---------------------------------------------------------------------------------------------
# the record: what Chemical Structure does with the plan
# ---------------------------------------------------------------------------------------------


class TestTheRecord:
    def test_predictors_that_agree_assemble_once_and_record_no_alternative(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Leu")]), a_domain("N2", 1, [(AS, "Ile"), (NN, "Ile")])]
        fake, _, record = run(monkeypatch, domains)
        assert len(fake.calls) == 1 and record.structure_alternatives == []
        assert record.predicted_structure_smiles == peptide("leucine", "isoleucine")
        search = record.alternatives_search
        assert search is not None and (search.domains, search.combinations, search.attempted, search.not_tried) == ([], 1, 0, 0)
        assert not search.combinatorial_cap_exceeded and search.cap == 8

    def test_one_predictor_alone_assembles_once(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu")], ("Leu", "Ile", "Val")), a_domain("N2", 1, [(AS, "Ile")])]
        fake, _, record = run(monkeypatch, domains)
        assert len(fake.calls) == 1 and record.structure_alternatives == [] and record.alternatives_search.combinations == 1  # type: ignore[union-attr]

    def test_a_domain_with_no_call_is_gate_g5_and_never_reaches_the_search(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu")]).model_copy(update={"predictor_calls": [], "predicted_substrate": None})]
        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: domains)
        fake = FakeRaichu(monkeypatch)
        record = ChemicalStructurePredictor().predict_bgc(bgc_with_genes("N1", "N2"), skip_bgc_map=True)
        assert record.structure_route == "REVIEW" and fake.calls == []
        assert record.structure_alternatives == [] and record.alternatives_search is None

    def test_two_predictors_that_differ_on_one_domain_give_one_alternative(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala"), (NN, "Ala")])]
        fake, _, record = run(monkeypatch, domains)
        assert len(fake.calls) == 2  # the headline and the alternative: 2 combinations, 2 assemblies
        assert record.predicted_structure_smiles == peptide("leucine", "alanine")  # the headline is the top call, unchanged
        (only,) = record.structure_alternatives
        assert only.rank == 2 and only.smiles == peptide("isoleucine", "alanine") and only.error is None
        assert [(c.domain_id, c.option, c.substrate, c.raichu_substrate) for c in only.choices] == [("N1_A1", 1, "Ile", "isoleucine")]
        assert [p.tool for p in only.choices[0].predictors] == [NN]
        assert only.method is not None and only.method.startswith("upstream:raichu@")
        assert only.structure_completeness is not None and only.structure_completeness.status == "complete"
        assert only.structure_scope == "core_scaffold" and record.structure_scope == "core_scaffold"  # T454: RAIChU models no tailoring for either
        search = record.alternatives_search
        assert search is not None and (search.combinations, search.attempted, search.not_tried) == (2, 1, 0)
        assert [d.domain_id for d in search.domains] == ["N1_A1"] and [o.substrate for o in search.domains[0].options] == ["Leu", "Ile"]

    def test_the_alternative_is_assembled_with_the_same_runner_once_each_forcing_only_the_changed_domain(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly")])]
        fake, _, _ = run(monkeypatch, domains, predict={"output_svg_dir": tmp_path / "svg", "antismash_dir": tmp_path})
        assert [c["forced"] for c in fake.calls] == [[], ["N2_A1"], ["N1_A1"], ["N1_A1", "N2_A1"]]
        assert [c["substrates"] for c in fake.calls] == [
            ["leucine", "alanine"], ["leucine", "glycine"], ["isoleucine", "alanine"], ["isoleucine", "glycine"],
        ]
        assert fake.calls[0]["svg"] == tmp_path / "svg"  # the headline draws its diagrams where it always did
        assert all(c["svg"] is None for c in fake.calls[1:])  # an alternative draws none

    def test_three_disagreeing_domains_make_eight_combinations_and_all_are_assembled(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [
            a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]),
            a_domain("N1", 2, [(AS, "Ala"), (NN, "Gly")]),
            a_domain("N2", 1, [(AS, "Ser"), (NN, "Val")]),
        ]
        fake, _, record = run(monkeypatch, domains)
        assert len(fake.calls) == 8  # the cap, the headline included
        assert [a.rank for a in record.structure_alternatives] == [2, 3, 4, 5, 6, 7, 8]
        assert len({a.smiles for a in record.structure_alternatives} | {record.predicted_structure_smiles}) == 8
        search = record.alternatives_search
        assert search is not None and (search.combinations, search.attempted, search.not_tried) == (8, 7, 0)
        assert not search.combinatorial_cap_exceeded
        # closest to the headline first: the three single changes, then the three double ones, then all three
        assert [sum(c.option > 0 for c in a.choices) for a in record.structure_alternatives] == [1, 1, 1, 2, 2, 2, 3]

    def test_nine_combinations_keep_the_headline_alone_and_say_so(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [
            a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile"), (MASPR, "Val")]),
            a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly"), (MASPR, "Ser")]),
        ]
        fake, _, record = run(monkeypatch, domains)
        assert len(fake.calls) == 1  # no alternative is assembled above the cap
        assert record.structure_alternatives == [] and record.predicted_structure_smiles == peptide("leucine", "alanine")
        search = record.alternatives_search
        assert search is not None and search.combinatorial_cap_exceeded
        assert (search.combinations, search.cap, search.attempted, search.not_tried) == (9, 8, 0, 8)
        assert [len(d.options) for d in search.domains] == [3, 3]  # the options are still recorded: the reader sees what was not tried

    def test_the_recorded_top_k_is_added_only_while_it_fits_the_cap(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """T238 (decision D19). Two predictors on each of two domains and four recorded top-k substrates on the first:
        T234 counted (2 + 4) x 2 = 12 combinations and assembled none; now the calls come first (2 x 2 = 4) and each recorded
        substrate is added one by one while the product fits: Val (3 x 2 = 6), Gly (4 x 2 = 8), then Ser (10) and Ala (10) do not."""
        domains = [
            a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")], ("Leu", "Val", "Gly", "Ser", "Ala")),
            a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly")]),
        ]
        fake, _, record = run(monkeypatch, domains)
        assert len(fake.calls) == 8  # the cap, the headline included: all of the 8 combinations are assembled
        search = record.alternatives_search
        assert search is not None and not search.combinatorial_cap_exceeded
        assert (search.combinations, search.attempted, search.not_tried) == (8, 7, 0)
        first, second = search.domains
        assert [o.substrate for o in first.options] == ["Leu", "Ile", "Val", "Gly"] and first.top_k_skipped == ["Ser", "Ala"]
        assert [o.substrate for o in second.options] == ["Ala", "Gly"] and second.top_k_skipped == []
        assert [o.predictors == [] for o in first.options] == [False, False, True, True]  # Val and Gly come from the top-k alone
        assert len(record.structure_alternatives) == 7
        # nothing was assembled with a substrate the rule skipped
        assert all(s not in {"serine"} for call in fake.calls for s in call["substrates"])

    def test_the_predictors_own_calls_alone_above_the_cap_stay_as_t234_had_them(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Three calls on each of two domains make 9 combinations before any top-k: no enumeration, the headline alone, every
        recorded substrate skipped (nothing fits when the calls alone do not)."""
        domains = [
            a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile"), (MASPR, "Val")], ("Gly",)),
            a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly"), (MASPR, "Ser")], ("Thr", "Tyr")),
        ]
        fake, _, record = run(monkeypatch, domains)
        assert len(fake.calls) == 1 and record.structure_alternatives == []
        search = record.alternatives_search
        assert search is not None and search.combinatorial_cap_exceeded
        assert (search.combinations, search.attempted, search.not_tried) == (9, 0, 8)
        assert [len(d.options) for d in search.domains] == [3, 3]
        assert [d.top_k_skipped for d in search.domains] == [["Gly"], ["Thr", "Tyr"]]

    def test_the_cap_is_read_from_tool_defaults(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(TOOL_DEFAULTS["structure_routing"], "assembly_cap", 2)
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly")])]
        fake, _, record = run(monkeypatch, domains)
        assert len(fake.calls) == 1 and record.alternatives_search is not None
        assert (record.alternatives_search.cap, record.alternatives_search.combinations, record.alternatives_search.combinatorial_cap_exceeded) == (2, 4, True)
        monkeypatch.setitem(TOOL_DEFAULTS["structure_routing"], "assembly_cap", 4)
        fake, _, record = run(monkeypatch, domains)
        assert len(fake.calls) == 4 and len(record.structure_alternatives) == 3

    def test_an_alternative_that_is_a_fragment_is_kept_flagged_and_withheld(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Decision 19 (T113): a wildcard atom marks a fragment, not a compound; it stays visible and nothing scores it."""
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "hydrophobic-aliphatic")]), a_domain("N2", 1, [(AS, "Ala")])]
        _, _, record = run(monkeypatch, domains)
        (fragment,) = record.structure_alternatives
        assert fragment.smiles == peptide(RAICHU_NRPS_UNKNOWN, "alanine")
        assert fragment.choices[0].raichu_substrate == RAICHU_NRPS_UNKNOWN
        flag = fragment.structure_completeness
        assert flag is not None and flag.status == "partial" and flag.wildcard_atoms == 1
        assert flag.unassigned_modules == [0] and flag.method == "funsuite-heuristic:wildcard-atom"
        assert set(fragment.withheld) == {"bgc_map", "npclassifier", "classyfire", "molecular_weight", "admet_ai", "deeppk"}
        assert record.structure_completeness is not None and record.structure_completeness.status == "complete"  # the headline is whole

    def test_an_alternative_raichu_cannot_assemble_is_recorded_with_its_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly")])]
        fake, predictor, record = run(monkeypatch, domains, fail={"glycine"})
        failed = [a for a in record.structure_alternatives if a.smiles is None]
        assert len(failed) == 2 and len(record.structure_alternatives) == 3  # Gly at N2, with and without Ile at N1
        assert all(a.error == "ValueError: could not release the chain" and a.method is None and a.structure_completeness is None for a in failed)
        assert all(a.cyclic_smiles == [] for a in failed)
        warnings = [w for w in record.metadata["chemical_structure_warnings"] if w["stage"] == "raichu-alternative"]
        assert len(warnings) == 2 and all(w["bgc_id"] == "BGC_001_scaffold_1" and "could not release" in w["message"] for w in warnings)
        assert [w["stage"] for w in predictor.chemical_structure_warnings].count("raichu-alternative") == 2  # the report lists them too
        assert record.alternatives_search is not None and record.alternatives_search.attempted == 3
        assert len(fake.calls) == 4
        # the failure of an alternative leaves the headline as it was
        assert record.predicted_structure_smiles == peptide("leucine", "alanine") and record.raichu_details.get("error") is None

    def test_two_combinations_that_draw_one_molecule_are_listed_once_and_counted(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala")])]
        fake, _, record = run(monkeypatch, domains, same={"isoleucine": "leucine"})
        assert len(fake.calls) == 2 and record.structure_alternatives == []  # the molecule is the headline's
        search = record.alternatives_search
        assert search is not None and (search.combinations, search.attempted, search.not_tried, search.duplicates_dropped) == (2, 1, 0, 1)

    def test_ranks_stay_contiguous_after_a_duplicate_is_dropped(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile"), (MASPR, "Val")], ("Gly",)), a_domain("N2", 1, [(AS, "Ala")])]
        _, _, record = run(monkeypatch, domains, same={"isoleucine": "leucine"})  # Ile repeats the headline's molecule
        assert [(a.rank, a.choices[0].substrate) for a in record.structure_alternatives] == [(2, "Val"), (3, "Gly")]
        assert record.alternatives_search is not None and record.alternatives_search.duplicates_dropped == 1
        assert (record.alternatives_search.combinations, record.alternatives_search.attempted) == (4, 3)

    def test_a_smiles_that_does_not_apply_a_choice_is_an_error_not_an_alternative(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """RAIChU kept antiSMASH's substrate for a module it had resolved: the SMILES is the headline's under another label."""
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala")])]
        _, _, record = run(monkeypatch, domains, ignore_forced=True)
        (alternative,) = record.structure_alternatives
        assert alternative.smiles is None and alternative.error is not None and "isoleucine" in alternative.error
        assert alternative.structure_completeness is None and alternative.method is None

    def test_the_headline_may_use_a_later_call_and_the_alternatives_vary_from_it(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """An external MASPR call is rank 1 but RAIChU keeps antiSMASH's region substrate: option 0 is what RAIChU drew."""
        domains = [a_domain("N1", 1, [(MASPR, "Val"), (AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala")])]
        fake, _, record = run(monkeypatch, domains, region={"N1_A1": "leucine"})
        search = record.alternatives_search
        assert search is not None
        assert [o.raichu_substrate for o in search.domains[0].options] == ["leucine", "valine", "isoleucine"]
        assert [(a.rank, a.choices[0].substrate) for a in record.structure_alternatives] == [(2, "Val"), (3, "Ile")]
        assert record.predicted_structure_smiles == peptide("leucine", "alanine")
        assert [c["substrates"][0] for c in fake.calls] == ["leucine", "valine", "isoleucine"]

    def test_a_domain_that_is_no_module_of_the_headline_assembly_is_left_out(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly")])]
        _, _, record = run(monkeypatch, domains, drop_modules={"N2_A1"})
        assert record.alternatives_search is not None and [d.domain_id for d in record.alternatives_search.domains] == ["N1_A1"]
        assert record.alternatives_search.combinations == 2

    def test_the_cterminal_wildcard_module_is_untouched_by_the_search(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """RAIChU draws a module with no A domain (the C-terminal condensation domain) as a wildcard atom, in every assembly."""
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala")])]
        _, _, record = run(monkeypatch, domains, tail=True)
        (alternative,) = record.structure_alternatives
        assert record.structure_completeness is not None and record.structure_completeness.unassigned_modules == [2]
        assert alternative.structure_completeness is not None and alternative.structure_completeness.unassigned_modules == [2]

    def test_a_pks_at_domain_is_never_varied(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """An AT domain whose calls differ (and that RAIChU could vary: names it knows) is left alone: a PKS never assembles."""
        at = a_domain("N2", 1, [(AS, "Leu"), (NN, "Ile")]).model_copy(update={"domain_type": "AT"})
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Leu")]), at]
        fake, _, record = run(monkeypatch, domains)
        assert len(fake.calls) == 1 and record.alternatives_search is not None and record.alternatives_search.domains == []
        assert record.alternatives_search.combinations == 1

    def test_the_search_is_deterministic_and_idempotent(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [
            a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile"), (MASPR, "Val")]),
            a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly")]),
        ]
        _, _, first = run(monkeypatch, domains)
        _, _, second = run(monkeypatch, domains)
        assert first.model_dump_json() == second.model_dump_json()
        reversed_calls = [d.model_copy(update={"predictor_calls": list(reversed(d.predictor_calls))}) for d in domains]
        _, _, third = run(monkeypatch, reversed_calls)
        assert [a.choices for a in third.structure_alternatives] == [a.choices for a in first.structure_alternatives]
        assert [a.smiles for a in third.structure_alternatives] == [a.smiles for a in first.structure_alternatives]

    def test_the_headline_is_byte_for_byte_what_it_was_without_the_search(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Only the two new keys differ between a locus whose predictors disagree and the same record without the search."""
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly")])]
        _, _, with_search = run(monkeypatch, domains)
        monkeypatch.setattr(ChemicalStructurePredictor, "_alternative_assemblies", lambda self, *a, **k: ([], None, []))
        _, _, without = run(monkeypatch, domains)
        new = ("structure_alternatives", "alternatives_search")
        keep = lambda record: {k: v for k, v in json.loads(record.model_dump_json()).items() if k not in new}  # noqa: E731
        assert keep(with_search) == keep(without)
        assert with_search.structure_alternatives and without.structure_alternatives == []

    def test_a_locus_where_predictors_agree_differs_from_the_old_record_by_the_two_keys_only(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Leu")]), a_domain("N2", 1, [(AS, "Ala")])]
        _, _, record = run(monkeypatch, domains)
        stored = json.loads(record.model_dump_json())
        assert stored["structure_alternatives"] == [] and stored["alternatives_search"]["domains"] == []
        assert stored["predicted_structure_smiles"] == peptide("leucine", "alanine")

    def test_the_report_counts_what_the_search_cost(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly")])]
        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: list(domains))
        FakeRaichu(monkeypatch)
        source = tmp_path / "fungi_bgc_consolidated.json"
        from funsuite_bgc_np.consolidation.models import ConsolidatedSampleReport

        source.write_text(
            ConsolidatedSampleReport(sample_id="s", created_at="now", bgcs=[bgc_with_genes("N1", "N2")]).model_dump_json(), encoding="utf-8"
        )
        report = ChemicalStructurePredictor().process_sample(source, output_path=tmp_path / "out" / "chemical_structure.json", skip_bgc_map=True)
        assert report.metadata["raichu_alternatives_attempted"] == 3 and report.metadata["raichu_alternatives_cap_exceeded"] == 0
        assert report.routing is not None and report.routing.assembly_cap == 8
        written = json.loads((tmp_path / "out" / "chemical_structure.json").read_text(encoding="utf-8"))
        assert len(written["predictions"][0]["structure_alternatives"]) == 3
        assert ChemicalStructureReport.model_validate(written) == report


class TestTheHeadlineUsesTheFirstDrawableCall:
    """T238, decision D19: where the top call of an A domain is one RAIChU cannot draw, the headline uses the first call it can."""

    @staticmethod
    def unmappable_top() -> list[ADomainFeature]:
        """N1: antiSMASH ``4clBza`` (RAIChU has no substrate for it) against Stachelhaus-NN ``Ala``; N2: both say ``Ile``."""
        return [a_domain("N1", 1, [(AS, "4clBza"), (NN, "Ala")], ("4clBza", "2clBza")), a_domain("N2", 1, [(AS, "Ile"), (NN, "Ile")])]

    def test_a_drawable_top_call_leaves_everything_as_it_was(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala"), (NN, "Ala")])]
        _, _, record = run(monkeypatch, domains)
        assert record.predicted_structure_smiles == peptide("leucine", "alanine") and record.predicted_monomer_sequence == ["Leu", "Ala"]
        assert "first_drawable_calls" not in record.metadata
        assert all(m["substrate_source"] != "chemical-structure-first-drawable-call" for m in record.raichu_details["modules"])

    def test_an_undrawable_top_call_with_a_drawable_second_makes_a_whole_headline_and_a_ranked_fragment(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake, _, record = run(monkeypatch, self.unmappable_top())
        assert record.predicted_structure_smiles == peptide("alanine", "isoleucine")  # the Ala reading, not the wildcard one
        assert record.structure_completeness is not None and record.structure_completeness.status == "complete"
        assert record.structure_completeness.unassigned_modules == []
        assert record.predicted_monomer_sequence == ["Ala", "Ile"]  # what RAIChU drew, not 4clBza
        (fragment,) = record.structure_alternatives
        assert fragment.rank == 2 and fragment.smiles == peptide(RAICHU_NRPS_UNKNOWN, "isoleucine")  # the top-call combination
        assert fragment.structure_completeness is not None and fragment.structure_completeness.status == "partial"
        assert [(c.substrate, c.raichu_substrate, [p.tool for p in c.predictors]) for c in fragment.choices] == [
            ("4clBza", RAICHU_NRPS_UNKNOWN, [AS])
        ]
        search = record.alternatives_search
        assert search is not None and [(o.substrate, o.raichu_substrate) for o in search.domains[0].options] == [
            ("Ala", "alanine"),
            ("4clBza", RAICHU_NRPS_UNKNOWN),
        ]
        assert search.domains[0].options[1].also_spelled == ["2clBza"] and (search.combinations, search.attempted) == (2, 1)
        assert [c["substrates"] for c in fake.calls] == [["alanine", "isoleucine"], [RAICHU_NRPS_UNKNOWN, "isoleucine"]]
        assert [c["forced"] for c in fake.calls] == [[], ["N1_A1"]]  # the top call is asked for explicitly, the first drawable is not

    def test_the_choice_is_recorded_in_the_module_and_in_the_record(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _, _, record = run(monkeypatch, self.unmappable_top())
        module = record.raichu_details["modules"][0]
        assert module["substrate_source"] == "chemical-structure-first-drawable-call"
        assert module["selection_method"] == "funsuite-heuristic:first-drawable-call"
        assert (module["predicted_substrate"], module["raichu_substrate"], module["substrate_tool"]) == ("Ala", "alanine", NN)
        assert module["top_call"]["substrate"] == "4clBza" and module["top_call"]["tool"] == AS and module["selection_rank"] == 2
        # T453: the reason is the selection's own (substrate_selection.select_substrate), built from the calls
        assert "RAIChU cannot draw 4clBza" in module["selection_reason"] and "Ala (Stachelhaus-NN)" in module["selection_reason"]
        assert record.raichu_details["modules"][1]["substrate_source"] == "chemical-structure-domain-call"  # the other module took its top call
        (note,) = record.metadata["first_drawable_calls"]
        assert (note["domain_id"], note["locus_tag"], note["method"]) == ("N1_A1", "N1", "funsuite-heuristic:first-drawable-call")
        assert note["top_call"] == module["top_call"]
        assert (note["used_call"]["substrate"], note["used_call"]["tool"], note["used_call"]["rank"]) == ("Ala", NN, 2)
        assert note["reason"] == module["selection_reason"]

    def test_the_domain_record_keeps_what_the_predictors_called(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = self.unmappable_top()
        _, _, record = run(monkeypatch, domains)
        # T453: the specificity runner's headline and every call are untouched (the selection is recorded beside them, in
        # substrate_called / substrate_drawn / selection_basis, and each call gains its score_type)
        for got, want in zip(record.a_domains, domains, strict=True):
            assert (got.predicted_substrate, got.confidence, got.tool, got.method, got.alternative_substrates) == (
                want.predicted_substrate, want.confidence, want.tool, want.method, want.alternative_substrates
            )
            assert [(c.tool, c.substrate, c.confidence, c.rank, c.method) for c in got.predictor_calls] == [
                (c.tool, c.substrate, c.confidence, c.rank, c.method) for c in want.predictor_calls
            ]
        first = record.a_domains[0]
        assert first.substrate_called is not None and (first.substrate_called.substrate, first.substrate_called.tool) == ("4clBza", AS)
        assert first.substrate_drawn is not None and (first.substrate_drawn.substrate, first.substrate_drawn.tool) == ("Ala", NN)
        assert (first.predicted_substrate, first.tool, first.method) == ("4clBza", AS, None)
        assert [(c.tool, c.substrate, c.rank) for c in first.predictor_calls] == [(AS, "4clBza", 1), (NN, "Ala", 2)]

    def test_no_drawable_call_keeps_the_top_call_and_the_wildcard(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "4clBza"), (NN, "2clBza")]), a_domain("N2", 1, [(AS, "Ile"), (NN, "Ile")])]
        _, _, record = run(monkeypatch, domains)
        assert record.predicted_structure_smiles == peptide(RAICHU_NRPS_UNKNOWN, "isoleucine")
        assert record.structure_completeness is not None and record.structure_completeness.status == "partial"
        assert record.predicted_monomer_sequence == ["4clBza", "Ile"] and "first_drawable_calls" not in record.metadata
        assert record.raichu_details["modules"][0]["substrate_source"] == "unmapped-domain-call"
        assert record.structure_alternatives == []  # 4clBza and 2clBza are one thing to RAIChU: nothing to vary

    def test_one_predictor_alone_is_not_replaced_by_its_own_recorded_top_k(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "4clBza")], ("4clBza", "Ala")), a_domain("N2", 1, [(AS, "Ile")])]
        _, _, record = run(monkeypatch, domains)
        assert record.predicted_structure_smiles == peptide(RAICHU_NRPS_UNKNOWN, "isoleucine")
        assert "first_drawable_calls" not in record.metadata and record.structure_alternatives == []

    def test_each_domain_is_decided_alone(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [
            a_domain("N1", 1, [(AS, "4clBza"), (NN, "Ala")]),  # switched
            a_domain("N1", 2, [(AS, "Trp"), (NN, "Ala")]),  # a drawable top call: kept although the second call differs
            a_domain("N2", 1, [(AS, "hydrophobic-aliphatic"), (NN, "Val")]),  # switched
        ]
        fake, _, record = run(monkeypatch, domains)
        assert record.predicted_structure_smiles == peptide("alanine", "tryptophan", "valine")
        assert [n["domain_id"] for n in record.metadata["first_drawable_calls"]] == ["N1_A1", "N2_A1"]  # not N1_A2
        assert [m["substrate_source"] for m in record.raichu_details["modules"]] == [
            "chemical-structure-first-drawable-call", "chemical-structure-domain-call", "chemical-structure-first-drawable-call"
        ]
        assert record.predicted_monomer_sequence == ["Ala", "Trp", "Val"]
        # all three still disagree, so all three are searched: 2 x 2 x 2 = 8 combinations, the cap
        assert record.alternatives_search is not None and record.alternatives_search.combinations == 8 and len(fake.calls) == 8

    def test_an_alternative_that_changes_another_domain_keeps_the_first_drawable_call_of_this_one(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        domains = [a_domain("N1", 1, [(AS, "4clBza"), (NN, "Ala")]), a_domain("N2", 1, [(AS, "Leu"), (NN, "Ile")])]
        fake, _, record = run(monkeypatch, domains)
        assert [c["substrates"] for c in fake.calls] == [
            ["alanine", "leucine"],  # the headline
            ["alanine", "isoleucine"],  # rank 2: only N2 changed, N1 is still the first drawable call
            [RAICHU_NRPS_UNKNOWN, "leucine"],  # rank 3: only N1 changed, to the top call
            [RAICHU_NRPS_UNKNOWN, "isoleucine"],
        ]
        assert [c["forced"] for c in fake.calls] == [[], ["N2_A1"], ["N1_A1"], ["N1_A1", "N2_A1"]]
        assert [[c.option for c in a.choices] for a in record.structure_alternatives] == [[0, 1], [1, 0], [1, 1]]

    def test_maspr_comes_after_antismash_and_the_stachelhaus_match_in_the_order_of_decision_56(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """T453, board decision 56: the order is PARAS, antiSMASH, Stachelhaus-NN, MASPR. MASPR's Trp (the old rank 1) is the last call:
        antiSMASH's 4clBza is called, it cannot be drawn, so the first call after it that can (Stachelhaus-NN's Ala) is drawn."""
        domains = [a_domain("N1", 1, [(MASPR, "Trp"), (AS, "4clBza"), (NN, "Ala")], ("Phe", "Pro")), a_domain("N2", 1, [(AS, "Ile"), (NN, "Ile")])]
        _, _, record = run(monkeypatch, domains)
        assert record.predicted_structure_smiles == peptide("alanine", "isoleucine")
        (note,) = record.metadata["first_drawable_calls"]
        assert (note["top_call"]["substrate"], note["top_call"]["tool"]) == ("4clBza", AS)
        assert (note["used_call"]["substrate"], note["used_call"]["tool"], note["used_call"]["rank"]) == ("Ala", NN, 2)

    def test_an_undrawable_maspr_call_is_the_last_call_and_its_runner_ups_are_alternatives_only(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """T453: MASPR's Hyv-d (the old rank 1, which RAIChU cannot draw) is the last call of the order, so antiSMASH's Val is called and
        drawn: nothing is set aside. MASPR's recorded top-k (Phe, Pro) are not calls: they stay alternatives, after the calls."""
        domains = [a_domain("N1", 1, [(MASPR, "Hyv-d"), (AS, "Val"), (NN, "Ala")], ("Phe", "Pro")), a_domain("N2", 1, [(AS, "Ile"), (NN, "Ile")])]
        _, _, record = run(monkeypatch, domains)
        assert record.predicted_structure_smiles == peptide("valine", "isoleucine")
        assert "first_drawable_calls" not in record.metadata
        first = record.a_domains[0]
        assert first.substrate_called is not None and (first.substrate_called.substrate, first.substrate_called.tool) == ("Val", AS)
        assert first.substrate_drawn is not None and first.substrate_drawn.substrate == "Val"
        options = record.alternatives_search.domains[0].options  # type: ignore[union-attr]
        assert [o.substrate for o in options] == ["Val", "Hyv-d", "Ala", "Phe", "Pro"]  # the runner-ups are alternatives, after the calls

    def test_a_module_raichu_resolved_from_the_region_file_is_drawable_by_its_own_mapping_and_is_left_alone(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """antiSMASH's ``dab`` has no name in Chemical Structure's mapping but RAIChU's own region parser draws it: no override."""
        domains = [a_domain("N1", 1, [(AS, "dab"), (NN, "Ala")]), a_domain("N2", 1, [(AS, "Ile"), (NN, "Ile")])]
        _, _, record = run(monkeypatch, domains, region={"N1_A1": "serine"})  # stands for the substrate RAIChU parsed for `dab`
        assert record.predicted_structure_smiles == peptide("serine", "isoleucine")
        assert "first_drawable_calls" not in record.metadata
        assert record.raichu_details["modules"][0].get("substrate_source") != "chemical-structure-first-drawable-call"

    def test_without_raichu_nothing_is_drawn_so_the_monomers_are_the_top_calls(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = self.unmappable_top()
        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: list(domains))
        fake = FakeRaichu(monkeypatch)
        record = ChemicalStructurePredictor().predict_bgc(bgc_with_genes("N1", "N2"), skip_bgc_map=True, skip_raichu=True)
        assert fake.calls == [] and record.predicted_structure_smiles is None
        assert record.predicted_monomer_sequence == ["4clBza", "Ile"] and "first_drawable_calls" not in record.metadata

    def test_the_record_is_deterministic_and_the_report_counts_the_override(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        domains = self.unmappable_top()
        _, _, first = run(monkeypatch, domains)
        _, _, second = run(monkeypatch, domains)
        assert first.model_dump_json() == second.model_dump_json()
        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: list(domains))
        FakeRaichu(monkeypatch)
        source = tmp_path / "fungi_bgc_consolidated.json"
        from funsuite_bgc_np.consolidation.models import ConsolidatedSampleReport

        source.write_text(
            ConsolidatedSampleReport(sample_id="s", created_at="now", bgcs=[bgc_with_genes("N1", "N2")]).model_dump_json(), encoding="utf-8"
        )
        report = ChemicalStructurePredictor().process_sample(source, output_path=tmp_path / "out" / "chemical_structure.json", skip_bgc_map=True)
        assert report.metadata["raichu_first_drawable_calls"] == 1 and report.metadata["raichu_alternatives_attempted"] == 1
        written = json.loads((tmp_path / "out" / "chemical_structure.json").read_text(encoding="utf-8"))
        assert ChemicalStructureReport.model_validate(written) == report

    def test_the_headline_is_queued_for_bgc_map_whole_and_the_fragment_is_not(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        """The reason the user wants the rule: the whole reading is the one BGC-MAP can score; the fragment alternative never is."""
        domains = self.unmappable_top()
        region = tmp_path / "region001.gbk"
        region.write_text("LOCUS x\n", encoding="utf-8")
        monkeypatch.setattr(ChemicalStructurePredictor, "_find_bgc_genbank", staticmethod(lambda *a, **k: region))
        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: list(domains))
        FakeRaichu(monkeypatch)
        predictor = ChemicalStructurePredictor()
        record = predictor.predict_bgc(bgc_with_genes("N1", "N2"), defer_bgc_map=True)
        assert [smiles for _r, _id, smiles, _gbk in predictor._pending_map] == [peptide("alanine", "isoleucine")]
        assert record.structure_completeness is not None and record.structure_completeness.status == "complete"
        assert "bgc_map" not in record.metadata.get("withheld", {})


class TestNoOtherRouteAndNoSkippedEngineSearches:
    def test_skipping_raichu_or_an_engine_without_it_searches_nothing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala")])]
        for options in ({"skip_raichu": True}, {"engine": "antismash"}):
            with_evidence(monkeypatch, nrps_line("N1", "N2"))
            monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: list(domains))
            fake = FakeRaichu(monkeypatch)
            record = ChemicalStructurePredictor().predict_bgc(bgc_with_genes("N1", "N2"), skip_bgc_map=True, **options)
            assert fake.calls == [] and record.structure_alternatives == [] and record.alternatives_search is None

    def test_a_raichu_that_assembled_nothing_has_nothing_to_vary(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala")])]
        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: list(domains))
        calls: list[Any] = []

        def nothing(self_: Any, bgc: Any, domains: Any, **kwargs: Any) -> dict[str, Any]:
            calls.append(kwargs)
            return {"smiles": None, "details": {"source_mode": "none", "modules": [], "error": "no collinear module could be assembled"}}

        monkeypatch.setattr(RaichuRunner, "predict_structure", nothing)
        record = ChemicalStructurePredictor().predict_bgc(bgc_with_genes("N1", "N2"), skip_bgc_map=True)
        assert len(calls) == 1 and record.alternatives_search is None and record.structure_alternatives == []

    @pytest.mark.parametrize("labels", ["FB:HR-PKS", "FB:TC (Pyr4)", "FB:PT (UbiA)", "AS:terpene-precursor"])
    def test_a_route_that_does_not_assemble_has_no_search(self, monkeypatch: pytest.MonkeyPatch, labels: str) -> None:
        from routing_testkit import core

        with_evidence(monkeypatch, [core("C1", labels)])
        fake = FakeRaichu(monkeypatch)
        record = ChemicalStructurePredictor().predict_bgc(bgc_with_genes("C1"), skip_bgc_map=True)
        assert fake.calls == [] and record.structure_alternatives == [] and record.alternatives_search is None


# ---------------------------------------------------------------------------------------------
# no scorer, classifier or service ever receives an alternative
# ---------------------------------------------------------------------------------------------


class TestNothingScoresAnAlternative:
    def test_bgc_map_is_queued_for_the_headline_alone(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        domains = [a_domain("N1", 1, [(AS, "Leu"), (NN, "Ile")]), a_domain("N2", 1, [(AS, "Ala"), (NN, "Gly")])]
        region = tmp_path / "region001.gbk"
        region.write_text("LOCUS x\n", encoding="utf-8")
        monkeypatch.setattr(ChemicalStructurePredictor, "_find_bgc_genbank", staticmethod(lambda *a, **k: region))
        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: list(domains))
        FakeRaichu(monkeypatch)
        predictor = ChemicalStructurePredictor()
        record = predictor.predict_bgc(bgc_with_genes("N1", "N2"), defer_bgc_map=True)
        assert len(record.structure_alternatives) == 3
        assert [smiles for _record, _bgc_id, smiles, _gbk in predictor._pending_map] == [record.predicted_structure_smiles]

    def test_only_the_models_and_chemical_structure_name_the_alternatives(self) -> None:
        """No scorer, service, exporter, classifier or CLI module mentions them: none can receive one."""
        named = sorted(
            path.relative_to(SRC).as_posix()
            for path in SRC.rglob("*.py")
            if re.search(r"structure_alternatives|alternatives_search|StructureAlternative", path.read_text(encoding="utf-8"))
        )
        assert named == ["assembly_alternatives.py", "chemical_structure.py", "consolidation/models.py"]

    def test_chemical_classification_and_bioactivity_properties_read_no_alternative(self, tmp_path: Path) -> None:
        from funsuite_bgc_np.chemical_classification import ChemicalClassifier
        from funsuite_bgc_np.bioactivity_properties import _records_from_report

        record = TierAStructurePrediction(bgc_id="B", consensus_class="NRPS", status="x", predicted_structure_smiles="NC(C)C(=O)O")
        stored = json.loads(record.model_copy(update={"structure_alternatives": [_alternative("CCCCCCCCCCO")]}).model_dump_json())
        report = {"sample_id": "s", "predictions": [stored]}
        source = tmp_path / "chemical_structure.json"
        for records in (ChemicalClassifier._record_inputs(report, source), _records_from_report(report, source)):
            (item,) = records
            assert item["smiles"] == "NC(C)C(=O)O" and "CCCCCCCCCCO" not in json.dumps(item, default=str)

    def test_the_withheld_consumers_are_the_six_the_hint_names(self) -> None:
        from funsuite_bgc_np.routing_evidence import HINT_WITHHELD_CONSUMERS

        assert alt.ALTERNATIVE_WITHHELD_CONSUMERS == HINT_WITHHELD_CONSUMERS


class TestTheCapIsOneConstant:
    def test_defaults_holds_the_cap_and_the_router_reads_it_from_there(self) -> None:
        assert TOOL_DEFAULTS["structure_routing"]["assembly_cap"] == 8
        assert RoutingParameters.from_defaults().assembly_cap == 8

    def test_no_module_spells_the_cap(self) -> None:
        """The number 8 stands next to ``cap`` in ``defaults.py`` only: every other module reads it through ``RoutingParameters``."""
        pattern = re.compile(r"(?:cap\w*\s*(?:=|==|!=|<|>|<=|>=|:)\s*8\b|\b8\s*(?:==|!=|<|>|<=|>=)\s*\w*cap)", re.IGNORECASE)
        offenders = sorted(
            f"{path.relative_to(SRC).as_posix()}:{number}"
            for path in SRC.rglob("*.py")
            if path.name != "defaults.py"
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
            if pattern.search(line) and not line.lstrip().startswith("#")
        )
        assert offenders == []

    def test_the_search_code_holds_no_integer_literal_that_could_be_a_cap(self) -> None:
        for name in ("assembly_alternatives.py",):
            tree = ast.parse((SRC / name).read_text(encoding="utf-8"))
            literals = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and type(n.value) is int}
            assert 8 not in literals and 9 not in literals, f"{name} spells a cap-sized number"


# ---------------------------------------------------------------------------------------------
# the contract
# ---------------------------------------------------------------------------------------------


def _alternative(smiles: str | None, rank: int = 2, **kwargs: Any):
    from funsuite_bgc_np.consolidation.models import AlternativeChoice, StructureAlternative

    return StructureAlternative(
        rank=rank,
        choices=[AlternativeChoice(domain_id="D", locus_tag="L", option=1, substrate="Ile", raichu_substrate="isoleucine")],
        smiles=smiles,
        **kwargs,
    )


class TestTheContract:
    def test_a_record_with_alternatives_round_trips(self) -> None:
        plan = alt.plan_search(disagreeing(2), cap=8)
        search = alt.search_record(plan, attempted=1, duplicates_dropped=0)
        record = TierAStructurePrediction(
            bgc_id="B", consensus_class="NRPS", status="x", structure_alternatives=[_alternative("NC(C)C(=O)O")], alternatives_search=search
        )
        report = ChemicalStructureReport(sample_id="s", created_at="now", predictions=[record])
        assert ChemicalStructureReport.model_validate_json(report.model_dump_json()) == report

    def test_the_counts_of_a_search_must_add_up(self) -> None:
        base = {"cap": 8, "domains": [], "method": ASSEMBLY_ALTERNATIVES_METHOD, "duplicates_dropped": 0}
        AlternativesSearch.model_validate({**base, "combinations": 4, "combinatorial_cap_exceeded": False, "attempted": 3, "not_tried": 0})
        with pytest.raises(ValidationError):  # 9 combinations are above the cap whatever the flag says
            AlternativesSearch.model_validate({**base, "combinations": 9, "combinatorial_cap_exceeded": False, "attempted": 8, "not_tried": 0})
        with pytest.raises(ValidationError):  # above the cap no alternative is assembled
            AlternativesSearch.model_validate({**base, "combinations": 9, "combinatorial_cap_exceeded": True, "attempted": 2, "not_tried": 6})
        with pytest.raises(ValidationError):  # the headline is the one combination that is neither tried nor not tried
            AlternativesSearch.model_validate({**base, "combinations": 4, "combinatorial_cap_exceeded": False, "attempted": 2, "not_tried": 2})

    def test_a_disagreeing_domain_has_at_least_two_options_and_an_alternative_ranks_from_two(self) -> None:
        with pytest.raises(ValidationError):
            DisagreeingDomain(domain_id="D", locus_tag="L", options=[SubstrateOption(substrate="Leu", raichu_substrate="leucine")])
        with pytest.raises(ValidationError):
            _alternative("C", rank=1)  # rank 1 is the headline, never repeated in the list

    def test_the_method_labels(self) -> None:
        ok = _alternative("NC(C)C(=O)O", method="upstream:raichu@1.0.2")
        assert ok.method == "upstream:raichu@1.0.2"
        with pytest.raises(ValidationError):
            _alternative("C", method="raichu")


# ---------------------------------------------------------------------------------------------
# the real RAIChU on the trimmed region of the demo BGC_008
# ---------------------------------------------------------------------------------------------


def demo_bgc_008() -> ConsolidatedBGC:
    excerpt = json.loads((FIXTURES / "NC_007199.1" / "consolidated_excerpt.json").read_text(encoding="utf-8"))
    (record,) = [b for b in excerpt["bgcs"] if b["consolidated_id"].startswith("BGC_008_")]
    return ConsolidatedBGC.model_validate(record)


def demo_bgc_008_domains() -> list[ADomainFeature]:
    """The four A domains of the demo BGC_008 as a run records them: antiSMASH and Stachelhaus-NN agree on three; on the second
    antiSMASH says ``4clBza`` (RAIChU has no substrate for it) and Stachelhaus-NN ``Ala`` (similarity 0.6)."""
    spec = [("AFUA_6G12050", 1, 3014355, 1, "Ala", "Ala"), ("AFUA_6G12080", 1, 3033235, -1, "4clBza", "Ala"),
            ("AFUA_6G12080", 2, 3029989, -1, "Trp", "Trp"), ("AFUA_6G12080", 3, 3025335, -1, "Ala", "Ala")]
    return [
        a_domain(tag, number, [(AS, as_call), (NN, nn_call)], domain_id=f"nrpspksdomains_{tag}_AMP-binding.{number}").model_copy(
            update={"start": start, "end": start + 1300, "strand": strand}
        )
        for tag, number, start, strand, as_call, nn_call in spec
    ]


@pytest.mark.integration
@pytest.mark.skipif(NO_RAICHU, reason="RAIChU is installed only in the funsuite-raichu env (workflow/envs/raichu.yaml)")
class TestRealRaichu:
    """The demo BGC_008 (``region005``, four A domains): the real RAIChU assembles the headline and the alternative."""

    ANTISMASH = FIXTURES / "NC_007199.1" / "antismash"

    def test_a_forced_call_wins_over_the_region_file_and_the_headline_uses_the_first_drawable_call(self) -> None:
        runner, bgc, domains = RaichuRunner(), demo_bgc_008(), demo_bgc_008_domains()
        headline = runner.predict_structure(bgc, domains, antismash_dir=self.ANTISMASH)
        again = runner.predict_structure(bgc, domains, antismash_dir=self.ANTISMASH, forced_domains=())
        assert headline["smiles"] == again["smiles"] and headline["details"]["modules"] == again["details"]["modules"]
        # T238: antiSMASH's 4clBza is a substrate RAIChU cannot draw, so the headline uses Stachelhaus-NN's Ala for that module
        assert headline["smiles"] and "[*]" not in headline["smiles"]
        first = next(m for m in headline["details"]["modules"] if m["domain_id"] == domains[1].domain_id)
        assert (first["substrate_source"], first["raichu_substrate"], first["substrate_tool"]) == ("chemical-structure-first-drawable-call", "alanine", NN)
        assert first["top_call"]["substrate"] == "4clBza" and first["selection_method"] == "funsuite-heuristic:first-drawable-call"
        assert headline["details"]["substrates_called"] == 4  # a drawn first-drawable call is a called substrate
        # forcing a domain that is already resolved and unchanged, or one that was never in the region, leaves the structure alone
        same = runner.predict_structure(bgc, domains, antismash_dir=self.ANTISMASH, forced_domains=[domains[0].domain_id])
        assert same["smiles"] == headline["smiles"]

        # forcing the top call itself asks for exactly that call: the sentinel and a wildcard atom, the old headline
        target = domains[1]
        asked = runner.predict_structure(bgc, domains, antismash_dir=self.ANTISMASH, forced_domains=[target.domain_id])
        module = next(m for m in asked["details"]["modules"] if m["domain_id"] == target.domain_id)
        assert module["raichu_substrate"] == RAICHU_NRPS_UNKNOWN and module["substrate_source"] == "unmapped-domain-call"
        assert asked["smiles"] and "[*]" in asked["smiles"] and asked["smiles"] != headline["smiles"]

        # a forced call RAIChU can draw overrides the region's value
        resolved = domains[2]
        other = [d.model_copy(update={"predicted_substrate": "Phe", "tool": MASPR}) if d is resolved else d for d in domains]
        drawn = runner.predict_structure(bgc, other, antismash_dir=self.ANTISMASH, forced_domains=[resolved.domain_id])
        module = next(m for m in drawn["details"]["modules"] if m["domain_id"] == resolved.domain_id)
        assert module["raichu_substrate"] == "phenylalanine" and module["substrate_tool"] == MASPR

        # and a forced call RAIChU has no substrate for overrides it with the sentinel
        unmappable = [d.model_copy(update={"predicted_substrate": "4clBza"}) if d is resolved else d for d in domains]
        drawn = runner.predict_structure(bgc, unmappable, antismash_dir=self.ANTISMASH, forced_domains=[resolved.domain_id])
        module = next(m for m in drawn["details"]["modules"] if m["domain_id"] == resolved.domain_id)
        assert module["raichu_substrate"] == RAICHU_NRPS_UNKNOWN and "[*]" in drawn["smiles"]

    def test_the_synthetic_path_applies_the_rule_too_and_a_forced_domain_is_exempt(self) -> None:
        """No region file (or one RAIChU cannot parse): the modules come from the harvested domains alone."""
        runner, bgc, domains = RaichuRunner(), demo_bgc_008(), demo_bgc_008_domains()
        build = runner.build_synthetic_cluster(bgc, domains)
        assert build is not None
        sources = {m["domain_id"]: m for m in build.module_sources}
        assert sources[domains[1].domain_id]["substrate_source"] == "chemical-structure-first-drawable-call"
        assert sources[domains[1].domain_id]["raichu_substrate"] == "alanine"
        assert sources[domains[0].domain_id]["substrate_source"] == "chemical-structure-domain-call"
        forced = runner.build_synthetic_cluster(bgc, domains, forced=[domains[1].domain_id])
        assert forced is not None
        asked = {m["domain_id"]: m for m in forced.module_sources}[domains[1].domain_id]
        assert asked["substrate_source"] == "unmapped-domain-call" and asked["raichu_substrate"] == RAICHU_NRPS_UNKNOWN

    def test_the_orchestrator_records_the_whole_headline_beside_the_fragment_alternative(self, monkeypatch: pytest.MonkeyPatch) -> None:
        domains = demo_bgc_008_domains()
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: list(domains))
        sources = RoutingEvidenceSources(antismash_dir=self.ANTISMASH, funbgcex_dir=FIXTURES / "NC_007199.1" / "funbgcex")
        record = ChemicalStructurePredictor().predict_bgc(
            demo_bgc_008(), antismash_dir=self.ANTISMASH, routing_sources=sources, skip_bgc_map=True
        )
        assert record.structure_route == "A_ASSEMBLE"
        assert record.structure_completeness is not None and record.structure_completeness.status == "complete"
        assert record.predicted_structure_smiles and "[*]" not in record.predicted_structure_smiles
        assert record.predicted_monomer_sequence == ["Ala", "Ala", "Trp", "Ala"]  # what RAIChU drew: not "4clBza"
        assert record.a_domains[1].predicted_substrate == "4clBza"  # the predictors' call is untouched
        (note,) = record.metadata["first_drawable_calls"]
        assert note["domain_id"] == domains[1].domain_id and note["used_call"]["substrate"] == "Ala"
        (fragment,) = record.structure_alternatives
        assert fragment.rank == 2 and fragment.error is None and fragment.smiles and "[*]" in fragment.smiles
        assert fragment.structure_completeness is not None and fragment.structure_completeness.status == "partial"
        assert [(c.domain_id.rsplit("_", 1)[-1], c.substrate, c.raichu_substrate, [p.tool for p in c.predictors]) for c in fragment.choices] == [
            ("AMP-binding.1", "4clBza", RAICHU_NRPS_UNKNOWN, [AS])
        ]
        search = record.alternatives_search
        assert search is not None and (search.combinations, search.attempted, search.not_tried) == (2, 1, 0)
        assert [(o.substrate, o.raichu_substrate) for o in search.domains[0].options] == [("Ala", "alanine"), ("4clBza", RAICHU_NRPS_UNKNOWN)]
