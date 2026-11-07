"""T233: the structure route decides which engines run, and the record holds what that route lets run.

Per route (design ``docs/chemical_structure_routing.md`` section 3.2):

* ``A_ASSEMBLE`` (the locus route): the A-domain predictors on every A and AT domain, RAIChU, BGC-MAP on a whole SMILES;
* ``A_PARTIAL``: the A-domain calls of the NRPS-like cores (``low_confidence``), no SMILES, no RAIChU; a RiPP's
  core-peptide candidates (``test_ripp.py``);
* ``B_HOMOLOGY``, ``B_CLASS``, ``REVIEW``, ``SKIP``: nothing beyond the evidence harvest, except (T237) that a fused
  PKS-NRPS core of a ``B_HOMOLOGY`` locus has the A-domain calls of its NRPS module recorded (``low_confidence``, no SMILES,
  no RAIChU; the PKS part and its AT domains get none).

The route itself (classes, gates, roll-up) is tested in ``test_structure_routing.py`` on real evidence; here it is handed to
the predictor (``routing_testkit``) and the engines are replaced by recorders, so a test fails when an engine runs that the
route does not allow.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from routing_testkit import core, called_domains, evidence, nrps_like, nrps_line, with_calls, with_evidence

from funsuite_bgc_np import structure_routing as routing
from funsuite_bgc_np.consolidation.models import (
    ADomainFeature,
    ConsolidatedBGC,
    GeneFeature,
    MobilomeContext,
    TierAStructurePrediction,
)
from funsuite_bgc_np.chemical_structure import (
    LOW_CONFIDENCE_NRPS_LIKE,
    LOW_CONFIDENCE_NRPS_MODULE,
    RaichuRunner,
    ChemicalStructurePredictor,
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
    predictor = ChemicalStructurePredictor()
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

    @pytest.mark.parametrize(
        "labels",
        [("AS:NRPS", "AS:T1PKS"), ("AS:NRPS", "AS:T1PKS", "FB:PKS-NRPS"), ("FB:PKS-NRPS",), ("FB:NRPS-PKS",), ("FG:PKS-NRPS",), ("FB:HR-PKS", "AS:NRPS-like")],
    )
    def test_a_fused_pks_nrps_asks_the_predictors_for_its_nrps_module_and_nothing_else(self, labels: tuple[str, ...]) -> None:
        """T237: B_HOMOLOGY for the polyketide part, an A_PARTIAL contribution for the NRPS module (the user's decision on
        PKS-NRPS hybrids): the locus route and the mixed flag stay as T228 gave them, and the plan asks for the module's
        A-domain calls: no RAIChU, no AT domain, no other protein."""
        result = self.result([core("F1", *labels)])
        assert result.structure_route == B_HOMOLOGY and not result.mixed_locus
        plan = routing.plan_engines(result)
        assert (plan.route, plan.assemble, plan.record_domains, plan.substrate_loci, plan.module_loci, plan.ripp) == (
            B_HOMOLOGY, False, False, (), ("F1",), False,
        )
        assert plan.runs_an_engine and "NRPS module of the fused PKS-NRPS core(s) F1" in plan.describe() and "RAIChU" not in plan.describe()
        assert result.maspr_loci == ["F1"]  # MASPR, when asked for, is asked about the module's A domain too
        assert routing.nrps_module_loci(result.cores, B_HOMOLOGY) == ("F1",)

    def test_only_the_fused_protein_of_a_homology_locus_is_asked(self) -> None:
        """Another core of the locus gets no call: not an iterative PKS, not an NRPS-like core, and not a second protein that
        is no fused one; two fused proteins are both asked, in genomic order."""
        fused = core("F1", "AS:NRPS", "AS:T1PKS", start=20000)
        for beside in (core("P1", "FB:HR-PKS", start=1000), nrps_like("L1")):
            result = self.result([beside, fused])
            plan = routing.plan_engines(result)
            assert result.structure_route == B_HOMOLOGY, beside.locus_tag
            assert plan.module_loci == ("F1",) and plan.substrate_loci == (), beside.locus_tag
            assert result.maspr_loci == ["F1"], beside.locus_tag
        result = self.result([core("F2", "FB:PKS-NRPS", start=40000), fused])
        assert routing.plan_engines(result).module_loci == ("F1", "F2") and result.maspr_loci == ["F1", "F2"]

    def test_the_nrps_line_of_a_homology_locus_is_asked_beside_the_fused_module(self) -> None:
        """A collinear NRPS line next to a fused PKS-NRPS: the locus is B_HOMOLOGY (the worst route wins), the line is still a
        candidate whose calls gate G5 reads (so MASPR may be asked about it), and the plan adds the fused module only."""
        result = self.result([*nrps_line("N1", "N2"), core("F1", "AS:NRPS", "AS:T1PKS", start=30000)])
        assert result.structure_route == B_HOMOLOGY and result.mixed_locus
        plan = routing.plan_engines(result)
        assert plan.module_loci == ("F1",) and not plan.assemble and plan.substrate_loci == ()
        assert result.maspr_loci == ["F1", "N1", "N2"]

    @pytest.mark.parametrize(
        ("beside", "route"),
        [(core("T1", "FB:TC (Pyr4)", start=30000), B_CLASS), (core("U1", "FB:No Such Label", start=30000), REVIEW)],
    )
    def test_a_fused_core_in_a_class_only_or_review_locus_is_not_asked(self, beside: Any, route: str) -> None:
        """The design (3.2) gives only B_HOMOLOGY the module's calls: a B_CLASS or REVIEW locus runs no engine, as for an
        NRPS-like core there. The core still carries its A_PARTIAL contribution (the evidence is recorded)."""
        result = self.result([core("F1", "AS:NRPS", "AS:T1PKS"), beside])
        assert result.structure_route == route
        assert not routing.plan_engines(result).runs_an_engine and result.maspr_loci == []
        fused = next(c for c in result.cores if c.locus_tag == "F1")
        assert [(c.part, c.structure_route) for c in fused.contributions] == [("protein", B_HOMOLOGY), ("nrps_module", A_PARTIAL)]
        assert routing.nrps_module_loci(result.cores, route) == ()

    def test_the_module_rule_is_written_in_one_place(self) -> None:
        """Only `structure_routing` (the contribution and `nrps_module_loci`) and the model name the part: the predictor reads
        `plan_engines` and never a second decision."""
        root = Path(routing.__file__).resolve().parents[1]
        stray = [
            str(path.relative_to(root))
            for path in sorted(root.rglob("*.py"))
            if path.name not in ("structure_routing.py", "models.py") and "nrps_module" in path.read_text(encoding="utf-8")
        ]
        assert stray == [], stray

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
        # T454: what the SMILES is (no tailoring is modelled), beside the wildcard check, which says only that it has no wildcard atom
        assert (record.structure_scope, record.structure_scope_method, record.tailoring_modelled) == ("core_scaffold", "funsuite-heuristic:structure-scope", False)
        assert record.structure_completeness is not None and record.structure_completeness.wildcard_status == "no_wildcards"
        assert record.predicted_monomer_sequence == ["Leu"] * 4 and len(record.a_domains) == 4
        assert record.metadata["tools_executed"] == ["Stachelhaus-NN", "RAIChU"]

    def test_raichu_failing_or_skipped_leaves_the_source_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        with_evidence(monkeypatch, nrps_line("N1", "N2"))
        with_calls(monkeypatch, "N1", "N2")
        monkeypatch.setattr(RaichuRunner, "predict_structure", lambda self, **kw: {"smiles": None, "details": {"error": "boom"}})
        _, failed = predict(bgc_with_genes("N1", "N2"))
        assert failed.structure_source == "none" and failed.predicted_structure_smiles is None
        assert failed.structure_scope is None and failed.structure_scope_method is None  # nothing assembled, nothing to scope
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
        assert record.structure_scope is None and "structure_scope" not in record.model_dump(mode="json")  # T454: the key is left out, as before
        assert record.predicted_monomer_sequence == [] and record.raichu_details == {} and record.raichu_product_svg is None
        assert {d.locus_tag for d in record.a_domains} == {"L1"}  # not OTHER_GENE
        assert all(d.metadata["low_confidence"] is True and d.metadata["low_confidence_reason"] == LOW_CONFIDENCE_NRPS_LIKE for d in record.a_domains)
        assert record.metadata["tools_executed"] == ["Stachelhaus-NN"] and record.metadata["total_domains_detected"] == 2
        assert record.metadata["total_monomers_predicted"] == 0 and record.metadata["raichu_smiles"] is None

    @staticmethod
    def fused_calls() -> list[ADomainFeature]:
        """What the predictors return for a BGC with a fused PKS-NRPS protein ``F1`` (an AT domain, then the A domain of its
        NRPS module) and a second gene ``OTHER_GENE`` that no routing tool named a core."""
        at = ADomainFeature(domain_id="F1_AT1", locus_tag="F1", domain_type="AT", tool="antiSMASH_NRPSPredictor", predicted_substrate="mal")
        return [at, *called_domains("F1", "OTHER_GENE", per_gene=1)]

    def test_a_fused_pks_nrps_records_the_calls_of_its_nrps_module_and_no_structure(
        self, monkeypatch: pytest.MonkeyPatch, recorder: Recorder, tmp_path: Path
    ) -> None:
        """T237: the A domain of the NRPS module is called by the predictors an assembled locus uses and recorded with its
        calls, flagged low confidence; the AT domain of the PKS part and the other gene's A domain are not; no SMILES, no
        RAIChU; the route, the tier, the status and `structure_source` are the bypassed record's, unchanged."""
        with_evidence(monkeypatch, [core("F1", "AS:NRPS", "AS:T1PKS", "FB:PKS-NRPS")])
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: TestTheRecordPerRoute.fused_calls())
        _, record = predict(bgc_with_genes("F1", "OTHER_GENE", consensus_class="Hybrid PKS-NRPS"))
        assert record.structure_route == B_HOMOLOGY and not record.mixed_locus
        assert (record.tractability_tier, record.status) == ("Bypassed", TractabilityGate.STATUS_BYPASSED)
        assert recorder.raichu_calls == []  # RAIChU never ran
        assert record.predicted_structure_smiles is None and record.structure_source == "none" and record.method is None
        assert record.predicted_monomer_sequence == [] and record.raichu_details == {} and record.structure_completeness is None
        assert record.raichu_pathway_svg is None and record.raichu_product_svg is None and record.structure_alternatives == []
        (module,) = record.a_domains  # not the AT domain, not OTHER_GENE's A domain
        assert (module.domain_id, module.locus_tag, module.domain_type, module.predicted_substrate) == ("F1_A0", "F1", "A", "Leu")
        assert module.metadata["low_confidence"] is True and module.metadata["low_confidence_reason"] == LOW_CONFIDENCE_NRPS_MODULE
        assert [(c.tool, c.substrate) for c in module.predictor_calls] == [("antiSMASH_NRPSPredictor", "Leu")]
        # what ran is said, beside the reason the route gave; the route itself is untouched
        assert record.metadata["reason"].endswith("PKS_NRPS_FUSED: B_HOMOLOGY")
        assert (record.metadata["tools_executed"], record.metadata["engine"], record.metadata["total_domains_detected"]) == (["Stachelhaus-NN"], "ensemble", 1)
        assert [(c.part, c.structure_route) for c in record.cores[0].contributions] == [("protein", B_HOMOLOGY), ("nrps_module", A_PARTIAL)]
        # the report keeps loading, and the table of calls lists the module's A domain (not the AT domain)
        assert TierAStructurePrediction.model_validate_json(record.model_dump_json()) == record
        tsv = ChemicalStructurePredictor.export_specificity_tsv([record], tmp_path / "calls.tsv").read_text(encoding="utf-8").splitlines()
        assert len(tsv) == 2 and tsv[1].startswith("BGC_001_scaffold_1\tF1\tF1_A0\t")

    def test_a_fused_core_beside_a_terpene_synthase_runs_no_predictor(self, monkeypatch: pytest.MonkeyPatch, recorder: Recorder) -> None:
        """The locus is B_CLASS: the design gives it no A-domain call, so nothing is asked and the record is the bypassed one."""
        with_evidence(monkeypatch, [core("F1", "AS:NRPS", "AS:T1PKS"), core("T1", "FB:TC (Pyr4)", start=30000)])
        monkeypatch.setattr(
            ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: (_ for _ in ()).throw(AssertionError("no predictor"))
        )
        _, record = predict(bgc_with_genes("F1", "T1", consensus_class="Hybrid PKS-NRPS"))
        assert record.structure_route == B_CLASS and record.a_domains == [] and "tools_executed" not in record.metadata

    def test_the_pks_part_of_a_homology_locus_without_a_fused_core_gets_no_call(self, monkeypatch: pytest.MonkeyPatch, recorder: Recorder) -> None:
        with_evidence(monkeypatch, [core("P1", "FB:HR-PKS"), core("P2", "AS:T1PKS", start=20000)])
        monkeypatch.setattr(
            ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: (_ for _ in ()).throw(AssertionError("no predictor"))
        )
        _, record = predict(bgc_with_genes("P1", "P2", consensus_class="PKS"))
        assert record.structure_route == B_HOMOLOGY and record.a_domains == [] and "total_domains_detected" not in record.metadata

    @pytest.mark.parametrize("engine", ["ensemble", "antismash", "raichu"])
    def test_every_engine_gives_the_fused_module_its_calls_and_never_an_assembly(
        self, monkeypatch: pytest.MonkeyPatch, recorder: Recorder, engine: str
    ) -> None:
        with_evidence(monkeypatch, [core("F1", "AS:NRPS", "AS:T1PKS")])
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: TestTheRecordPerRoute.fused_calls())
        _, record = predict(bgc_with_genes("F1", "OTHER_GENE", consensus_class="Hybrid PKS-NRPS"), engine=engine)
        assert [d.domain_id for d in record.a_domains] == ["F1_A0"] and record.metadata["engine"] == engine
        assert recorder.raichu_calls == [] and record.predicted_structure_smiles is None

    def test_engine_maspr_asks_about_the_fused_module_only(self, monkeypatch: pytest.MonkeyPatch, recorder: Recorder) -> None:
        """MASPR (opt-in) is asked, as for an NRPS-like core, about the A domain of the module and about no other protein."""
        asked: list[tuple[list[str], list[str]]] = []

        def ask(self: Any, bgc: ConsolidatedBGC, domains: list[ADomainFeature], loci: Any, *args: Any, **kwargs: Any) -> list[ADomainFeature]:
            asked.append((sorted(loci), [d.domain_id for d in domains]))
            return domains

        monkeypatch.setattr(ChemicalStructurePredictor, "_ask_maspr", ask)
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: TestTheRecordPerRoute.fused_calls())
        with_evidence(monkeypatch, [core("F1", "AS:NRPS", "AS:T1PKS"), core("P1", "FB:HR-PKS", start=20000)])
        _, record = predict(bgc_with_genes("F1", "P1", "OTHER_GENE", consensus_class="Hybrid PKS-NRPS"), engine="maspr")
        assert asked == [(["F1"], ["F1_A0"])]
        assert record.metadata["tools_executed"] == ["Stachelhaus-NN", "MASPR"] and record.structure_route == B_HOMOLOGY
        # the pre-pass of `process_sample` and the standalone command ask the router the same question
        predictor = ChemicalStructurePredictor()
        domains = predictor._maspr_domains(
            bgc_with_genes("F1", "P1"), evidence([core("F1", "AS:NRPS", "AS:T1PKS"), core("P1", "FB:HR-PKS", start=20000)]), None, "maspr", None
        )
        assert [d.domain_id for d in domains] == ["F1_A0"]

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
            ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: (_ for _ in ()).throw(AssertionError("no predictor"))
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
        monkeypatch.setattr(ChemicalStructurePredictor, "_specificity_domains", lambda self, *a, **k: called_domains("N1", "N2")[:0])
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
        monkeypatch.setattr(ChemicalStructurePredictor, "_find_bgc_genbank", staticmethod(lambda *a, **k: region))
        predictor = ChemicalStructurePredictor()
        predictor.predict_bgc(bgc_with_genes("N1", "N2"), defer_bgc_map=True)
        assert len(predictor._pending_map) == 1  # the assembled locus's SMILES
        predictor = ChemicalStructurePredictor()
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
