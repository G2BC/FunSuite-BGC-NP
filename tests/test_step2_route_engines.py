"""T233: the structure route decides which engines run, and the record holds what that route lets run.

Per route (design ``docs/step_02_structure_routing.md`` section 3.2):

* ``A_ASSEMBLE`` (the locus route): the A-domain predictors on every A and AT domain, RAIChU, BGC-MAP on a whole SMILES;
* ``A_PARTIAL``: the A-domain calls of the NRPS-like cores (``low_confidence``), no SMILES, no RAIChU; a RiPP's
  core-peptide candidates (``test_ripp.py``);
* ``B_HOMOLOGY``, ``B_CLASS``, ``REVIEW``, ``SKIP``: nothing beyond the evidence harvest.

The route itself (classes, gates, roll-up) is tested in ``test_structure_routing.py`` on real evidence; here it is handed to
the predictor (``routing_testkit``) and the engines are replaced by recorders, so a test fails when an engine runs that the
route does not allow.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from routing_testkit import core, called_domains, nrps_like, nrps_line, with_calls, with_evidence

from funsuite_bgc_np import structure_routing as routing
from funsuite_bgc_np.consolidation.models import (
    ADomainFeature,
    ConsolidatedBGC,
    GeneFeature,
    MobilomeContext,
)
from funsuite_bgc_np.step2_structure_predictor import (
    LOW_CONFIDENCE_NRPS_LIKE,
    RaichuRunner,
    Step2StructurePredictor,
    TractabilityGate,
)

A_ASSEMBLE, A_PARTIAL, B_HOMOLOGY, B_CLASS, REVIEW, SKIP = routing.A_ASSEMBLE, routing.A_PARTIAL, routing.B_HOMOLOGY, routing.B_CLASS, routing.REVIEW, routing.SKIP


def bgc_with_genes(*tags: str, consensus_class: str = "NRPS") -> ConsolidatedBGC:
    return ConsolidatedBGC(
        consolidated_id="BGC_001_scaffold_1",
        scaffold="scaffold_1",
        consensus_class=consensus_class,
        consensus_tier="High",
        max_start=1000,
        max_end=40000,
        genes=[
            GeneFeature(locus_tag=tag, start=1000 + 5000 * i, end=5000 + 5000 * i, strand=1, is_core=True)
            for i, tag in enumerate(tags)
        ],
        mobilome=MobilomeContext(),
    )


class Recorder:
    """RAIChU and BGC-MAP stand-ins that count their calls (a call for a route that does not allow it is the failure)."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, smiles: str | None = "NC(C)C(=O)O") -> None:
        self.raichu_calls: list[str] = []
        recorder = self

        def structure(self: Any, bgc: ConsolidatedBGC, domains: Any, **kwargs: Any) -> dict[str, Any]:
            recorder.raichu_calls.append(bgc.consolidated_id)
            return {"smiles": smiles, "details": {}}

        monkeypatch.setattr(RaichuRunner, "predict_structure", structure)


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    return Recorder(monkeypatch)


def predict(bgc: ConsolidatedBGC, **kwargs: Any):
    predictor = Step2StructurePredictor()
    return predictor, predictor.predict_bgc(bgc, defer_bgc_map=True, **({"skip_bgc_map": True} | kwargs))


# ---------------------------------------------------------------------------------------------
# plan_engines: the one place the route is turned into what runs
# ---------------------------------------------------------------------------------------------


class TestThePlan:
    def result(self, cores: list, calls: list[ADomainFeature] | None = None) -> routing.RoutingResult:
        domains = calls if calls is not None else called_domains(*[c.locus_tag for c in cores])
        return routing.route_locus(routing.RoutingInputs(cores=cores, a_domains=lambda: domains))

    def test_an_assembled_locus_runs_every_engine(self) -> None:
        plan = routing.plan_engines(self.result(nrps_line("N1", "N2")))
        assert (plan.route, plan.assemble, plan.record_domains, plan.substrate_loci, plan.ripp) == (A_ASSEMBLE, True, True, (), False)
        assert plan.runs_an_engine and "RAIChU" in plan.describe()

    def test_a_partial_locus_records_the_nrps_like_substrates_and_assembles_nothing(self) -> None:
        plan = routing.plan_engines(self.result([nrps_like("L1"), nrps_like("L2")]))
        assert (plan.route, plan.assemble, plan.record_domains, plan.substrate_loci, plan.ripp) == (A_PARTIAL, False, False, ("L1", "L2"), False)
        assert "RAIChU" not in plan.describe()

    def test_a_fungal_ripp_runs_the_hunter_and_nothing_else(self) -> None:
        plan = routing.plan_engines(self.result([core("R1", "FB:RiPP PP")]))
        assert (plan.route, plan.assemble, plan.substrate_loci, plan.ripp) == (A_PARTIAL, False, (), True)

    @pytest.mark.parametrize(
        ("labels", "route"),
        [("FB:HR-PKS", B_HOMOLOGY), ("FB:TC (Pyr4)", B_CLASS), ("FB:PT (UbiA)", REVIEW), ("AS:terpene-precursor", SKIP)],
    )
    def test_the_other_routes_run_nothing(self, labels: str, route: str) -> None:
        plan = routing.plan_engines(self.result([core("C1", labels)]))
        assert plan.route == route and not plan.runs_an_engine
        assert (plan.assemble, plan.record_domains, plan.substrate_loci, plan.ripp) == (False, False, (), False)
        assert plan.describe() == "no engine runs (the evidence harvest only)"

    def test_a_route_that_could_not_be_computed_runs_nothing(self) -> None:
        assert not routing.plan_engines(None).runs_an_engine

    def test_a_mixed_locus_runs_no_engine_on_its_assembled_core(self) -> None:
        """Decision item 5: two A_ASSEMBLE NRPS cores beside a terpene synthase is a B_CLASS locus."""
        result = self.result([*nrps_line("N1", "N2"), core("T1", "FB:TC (Pyr4)", start=30000)])
        assert result.structure_route == B_CLASS and result.mixed_locus
        assert [c.structure_route for c in result.cores if c.locus_tag.startswith("N")] == [A_ASSEMBLE, A_ASSEMBLE]
        assert not routing.plan_engines(result).runs_an_engine

    def test_a_core_excluded_from_the_roll_up_keeps_its_own_route_and_changes_no_engine(self) -> None:
        """The T228 follow-up: a tailoring prenyltransferase beside an NRPS-like core is left out of the roll-up (reason
        `excluded_from_roll_up`), keeps the REVIEW its class gets alone, and neither raises the locus nor adds an engine."""
        result = self.result([nrps_like("L1"), core("PT1", "FB:PT (UbiA)", start=20000)])
        assert result.structure_route == A_PARTIAL and not result.mixed_locus
        tailoring = next(c for c in result.cores if c.locus_tag == "PT1")
        assert tailoring.structure_route == REVIEW and tailoring.canonical_class == "PT_TAILORING"
        assert "excluded_from_roll_up" in [r.code for r in tailoring.route_reasons]
        plan = routing.plan_engines(result)
        assert plan.substrate_loci == ("L1",) and not plan.assemble
        assert result.maspr_loci == ["L1"]  # MASPR is never asked about the tailoring core
        # alone it is the locus: REVIEW, no engine
        alone = self.result([core("PT1", "FB:PT (UbiA)")])
        assert alone.structure_route == REVIEW and not routing.plan_engines(alone).runs_an_engine

    def test_maspr_may_be_asked_about_the_line_that_passed_g1_g3_g4_g6_and_the_nrps_like_cores_of_a_partial_locus(self) -> None:
        assert self.result(nrps_line("N1", "N2")).maspr_loci == ["N1", "N2"]
        assert self.result([nrps_like("L1")]).maspr_loci == ["L1"]
        # a line that fails G1 (one module), a PKS, a terpene synthase: nothing to ask
        assert self.result(nrps_line("N1", modules=1)).maspr_loci == []
        assert self.result([core("P1", "FB:HR-PKS")]).maspr_loci == []
        # an NRPS-like core in a class-only locus is not asked: its calls are never recorded there
        assert self.result([nrps_like("L1"), core("T1", "FB:TC (Pyr4)", start=30000)]).maspr_loci == []

    def test_the_reason_of_a_bypassed_record_is_the_route_reasons_that_explain_the_locus_route(self) -> None:
        """`metadata.reason` is the route's own words: for a fused PKS-NRPS only the line that ends in the locus route
        (B_HOMOLOGY), not the A_PARTIAL line of its NRPS module; a SKIP locus says why it has no core."""
        fused = routing.bypass_reason(self.result([core("F1", "AS:NRPS", "AS:T1PKS", "FB:PKS-NRPS")]))
        assert fused.endswith("PKS_NRPS_FUSED: B_HOMOLOGY") and "A_PARTIAL" not in fused
        assert routing.bypass_reason(self.result([])).startswith("no core enzyme was named by antiSMASH, FunBGCeX or f-BGM")
        # facts and flags are no reason: the integrity and tailoring notes of an assembled line never reach a bypass reason
        informative = routing.bypass_reason(self.result([*nrps_line("N1", "N2"), core("T1", "FB:TC (Pyr4)", start=30000)]))
        assert "TERPENE_SYNTHASE: B_CLASS" in informative and "integrity" not in informative and "tailoring" not in informative

    def test_the_alias_and_the_source_are_derived_in_one_place(self) -> None:
        assert [routing.tractability_tier_for(r) for r in (A_ASSEMBLE, A_PARTIAL, B_HOMOLOGY, B_CLASS, REVIEW, SKIP, None)] == [
            "Tier A", "Tier A", "Bypassed", "Bypassed", "Bypassed", "Bypassed", "Bypassed",
        ]
        assert routing.structure_source_for("CC(=O)O") == "assembled" and routing.structure_source_for(None) == "none"
        assert routing.structure_source_for("") == "none"


# ---------------------------------------------------------------------------------------------
# predict_bgc: what each route lets run, in the record
# ---------------------------------------------------------------------------------------------


class TestTheRecordPerRoute:
    def test_an_assembled_locus_runs_the_predictors_and_raichu_and_records_the_structure(
        self, monkeypatch: pytest.MonkeyPatch, recorder: Recorder
    ) -> None:
        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        with_calls(monkeypatch, "N1", "N2")
        _, record = predict(bgc_with_genes("N1", "N2"))
        assert record.structure_route == A_ASSEMBLE and (record.tractability_tier, record.status) == ("Tier A", TractabilityGate.STATUS_ELIGIBLE)
        assert recorder.raichu_calls == ["BGC_001_scaffold_1"]
        assert record.predicted_structure_smiles == "NC(C)C(=O)O" and record.structure_source == "assembled"
        assert record.predicted_monomer_sequence == ["Leu"] * 4 and len(record.a_domains) == 4
        assert record.metadata["tools_executed"] == ["Stachelhaus-NN", "RAIChU"]

    def test_raichu_failing_or_skipped_leaves_the_source_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        with_calls(monkeypatch, "N1", "N2")
        monkeypatch.setattr(RaichuRunner, "predict_structure", lambda self, **kw: {"smiles": None, "details": {"error": "boom"}})
        _, failed = predict(bgc_with_genes("N1", "N2"))
        assert failed.structure_source == "none" and failed.predicted_structure_smiles is None
        _, skipped = predict(bgc_with_genes("N1", "N2"), skip_raichu=True)
        assert skipped.structure_source == "none" and skipped.structure_route == A_ASSEMBLE
        assert skipped.metadata["tools_executed"] == ["Stachelhaus-NN"]

    def test_an_nrps_like_locus_records_the_substrate_only_flagged_low_confidence(
        self, monkeypatch: pytest.MonkeyPatch, recorder: Recorder
    ) -> None:
        """Decision D12: building blocks, no SMILES, no RAIChU; the A domain of a gene no routing tool named a core is dropped."""
        with_evidence(monkeypatch, [nrps_like("L1")])
        with_calls(monkeypatch, "L1", "OTHER_GENE")
        _, record = predict(bgc_with_genes("L1", "OTHER_GENE", consensus_class="NRPS"))
        assert record.structure_route == A_PARTIAL and (record.tractability_tier, record.status) == ("Tier A", TractabilityGate.STATUS_ELIGIBLE)
        assert recorder.raichu_calls == []  # RAIChU never ran
        assert record.predicted_structure_smiles is None and record.structure_source == "none" and record.method is None
        assert record.predicted_monomer_sequence == [] and record.raichu_details == {} and record.raichu_product_svg is None
        assert {d.locus_tag for d in record.a_domains} == {"L1"}  # not OTHER_GENE
        assert all(d.metadata["low_confidence"] is True and d.metadata["low_confidence_reason"] == LOW_CONFIDENCE_NRPS_LIKE for d in record.a_domains)
        assert record.metadata["tools_executed"] == ["Stachelhaus-NN"] and record.metadata["total_domains_detected"] == 2
        assert record.metadata["total_monomers_predicted"] == 0 and record.metadata["raichu_smiles"] is None

    @pytest.mark.parametrize(
        ("labels", "route"),
        [("FB:HR-PKS", B_HOMOLOGY), ("FB:TC (Pyr4)", B_CLASS), ("FB:PT (UbiA)", REVIEW), ("AS:terpene-precursor", SKIP)],
    )
    def test_the_other_routes_run_no_engine_and_hold_nothing_an_engine_writes(
        self, monkeypatch: pytest.MonkeyPatch, recorder: Recorder, labels: str, route: str
    ) -> None:
        with_evidence(monkeypatch, [core("C1", labels)])
        # an engine called for a route that does not allow it fails the test
        monkeypatch.setattr(
            Step2StructurePredictor, "_specificity_domains", lambda self, *a, **k: (_ for _ in ()).throw(AssertionError("no predictor"))
        )
        _, record = predict(bgc_with_genes("C1"))
        assert record.structure_route == route and (record.tractability_tier, record.status) == ("Bypassed", TractabilityGate.STATUS_BYPASSED)
        assert recorder.raichu_calls == []
        assert record.a_domains == [] and record.predicted_monomer_sequence == [] and record.predicted_structure_smiles is None
        assert record.structure_source == "none" and record.cores and record.metadata["reason"]
        assert "tools_executed" not in record.metadata and record.structure_completeness is None

    def test_an_nrps_line_in_a_mixed_locus_reads_its_calls_but_records_and_draws_nothing(
        self, monkeypatch: pytest.MonkeyPatch, recorder: Recorder
    ) -> None:
        with_evidence(monkeypatch, [*nrps_line("N1", "N2"), core("T1", "FB:TC (Pyr4)", start=30000)])
        with_calls(monkeypatch, "N1", "N2")
        _, record = predict(bgc_with_genes("N1", "N2", "T1"))
        assert record.structure_route == B_CLASS and record.mixed_locus
        assert recorder.raichu_calls == [] and record.a_domains == [] and record.predicted_structure_smiles is None
        assert {c.locus_tag: c.structure_route for c in record.cores or []} == {"N1": A_ASSEMBLE, "N2": A_ASSEMBLE, "T1": B_CLASS}

    def test_a_line_whose_domains_nobody_called_is_review_not_assembled(self, monkeypatch: pytest.MonkeyPatch, recorder: Recorder) -> None:
        """Gate G5: no predictor called a substrate, so no structure is assembled from guesses (decision D17)."""
        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        monkeypatch.setattr(Step2StructurePredictor, "_specificity_domains", lambda self, *a, **k: called_domains("N1", "N2")[:0])
        _, record = predict(bgc_with_genes("N1", "N2"))
        assert record.structure_route == REVIEW and recorder.raichu_calls == [] and record.tractability_tier == "Bypassed"
        assert "a_domain_uncalled" in [r.code for r in record.route_reasons]

    def test_bgc_map_scores_only_a_smiles_an_assembled_locus_made(
        self, monkeypatch: pytest.MonkeyPatch, recorder: Recorder, tmp_path: Path
    ) -> None:
        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        with_calls(monkeypatch, "N1", "N2")
        region = tmp_path / "region001.gbk"
        region.write_text("LOCUS x\n", encoding="utf-8")
        monkeypatch.setattr(Step2StructurePredictor, "_find_bgc_genbank", staticmethod(lambda *a, **k: region))
        predictor = Step2StructurePredictor()
        predictor.predict_bgc(bgc_with_genes("N1", "N2"), defer_bgc_map=True)
        assert len(predictor._pending_map) == 1  # the assembled locus's SMILES
        predictor = Step2StructurePredictor()
        with_evidence(monkeypatch, [core("P1", "FB:HR-PKS")])
        predictor.predict_bgc(bgc_with_genes("P1"), defer_bgc_map=True)
        assert predictor._pending_map == []  # a bypassed locus has nothing to score

    @pytest.mark.parametrize("engine", ["ensemble", "antismash", "raichu"])
    def test_every_engine_follows_the_route(self, monkeypatch: pytest.MonkeyPatch, recorder: Recorder, engine: str) -> None:
        """`--engine ensemble|antismash|raichu`: RAIChU runs for the first and third on an assembled locus only; the
        antiSMASH-only engine has no RAIChU; a bypassed locus runs nothing under any of them."""
        with_calls(monkeypatch, "N1", "N2")
        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        _, assembled = predict(bgc_with_genes("N1", "N2"), engine=engine)
        assert assembled.structure_route == A_ASSEMBLE
        assert bool(recorder.raichu_calls) == (engine != "antismash")
        recorder.raichu_calls.clear()
        with_evidence(monkeypatch, [core("P1", "FB:HR-PKS")])
        _, bypassed = predict(bgc_with_genes("P1"), engine=engine)
        assert bypassed.structure_route == B_HOMOLOGY and recorder.raichu_calls == [] and bypassed.a_domains == []


class TestOlderReports:
    def test_an_older_record_keeps_its_tier_and_its_smiles_as_stored(self) -> None:
        """Nothing is recomputed on load: a Tier A record of a report written before T233 keeps its tier and SMILES, with no route."""
        from funsuite_bgc_np.consolidation.models import TierAStructurePrediction

        stored = {"bgc_id": "B", "consensus_class": "NRPS", "tractability_tier": "Tier A", "status": "Eligible - Processed",
                  "predicted_structure_smiles": "NC(C)C(=O)O", "a_domains": [], "predicted_monomer_sequence": ["Ala"]}
        record = TierAStructurePrediction.model_validate(stored)
        assert (record.tractability_tier, record.predicted_structure_smiles, record.structure_route, record.structure_source) == (
            "Tier A", "NC(C)C(=O)O", None, None,
        )
        assert TierAStructurePrediction.model_validate_json(record.model_dump_json()).structure_source is None
