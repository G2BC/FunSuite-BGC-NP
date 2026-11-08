"""T767: a kept gene's ``support`` is made by ONE function whatever stage kept the gene (``gene_prediction/strategies.py`` ``_support_of`` / ``_assessment_of``,
``rescue.assess``; ``docs/gene_prediction.md`` §4.11).

T766 counted the genes a miniprot alignment supports from ``support.protein_alignments_intact`` and found that a gene the family-domain choice put in place records no
count (``_family_extra`` made only ``predictors_agreeing``). The pure helpers are tested on hand-built contenders (a host model, a projection, a repaired projection, a predictor's
model, miniprot not answering); the whole path runs inside ``run_combined_strategy`` and ``finish_step`` on the synthetic scene of T566 (the predictors, MetaEuk, miniprot and TSEBRA are
stand-ins; the combination, the projection, the family-domain choice, the gate and the report are real). Four mutants of the producer are run through the same checks.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from funsuite_bgc_np.consolidation.models import GenePredictorRun, PredictedGeneSupport, StepStatusReason
from funsuite_bgc_np.gene_prediction import family_loci as fl
from funsuite_bgc_np.gene_prediction import strategies as st
from funsuite_bgc_np.gene_prediction.candidates import CandidateSegment, GeneCandidate
from funsuite_bgc_np.gene_prediction.gate import GateModel
from funsuite_bgc_np.gene_prediction.related_species import PROJECTED_TOOL
from funsuite_bgc_np.gene_prediction.rescue import Assessment, RescueParameters, assess, contender_of, make_footprint

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_family_choice import pfam_result  # noqa: E402
from test_pfam_scan import hit  # noqa: E402
from test_related_species_projection import run_strategy, scene  # noqa: E402,F401

PARAMS = RescueParameters.from_defaults()


def contender(tool: str, start: int, end: int, *, cid: str | None = None, order: int = 0):
    """A gate-kept model by hand: a one-part CDS of ``start``-``end`` on the forward strand."""
    candidate = GeneCandidate(
        tool=tool, method=f"upstream:{tool}@1", candidate_id=cid or f"{tool}-{start}", gene_id=cid or f"{tool}-{start}", seqid="S", start=start, end=end, strand=1,
        segments=(CandidateSegment(start, end, 0),),
    )  # fmt: skip
    model = GateModel(candidate=candidate, protein="M" + "A" * ((end - start + 1) // 3 - 2), protein_key="0" * 64, codon_start=1, partial_5=False, partial_3=False, flags=(), rank=0)
    return contender_of(model, order)


def footprint(start: int, end: int):
    return make_footprint([(start, end)], 1, 0)


# ---------------------------------------------------------------------------------------------
# The helpers
# ---------------------------------------------------------------------------------------------


class TestTheOneFunction:
    predictor = contender("geneml", 100, 399)
    alignments = [footprint(100, 399), footprint(100, 399), footprint(1000, 1299)]  # two on the gene, one elsewhere
    lesions = [footprint(130, 300)]

    def made(self, chosen, assessments=None):
        return st._assessment_of(chosen, {} if assessments is None else assessments, [self.predictor], self.alignments, self.lesions, PARAMS)

    def test_a_host_model_is_assessed_against_the_same_pool_and_alignments(self):
        host = contender("host", 100, 399, order=300)  # the host annotation has the structure the predictor proposed
        found = self.made(host)
        assert found.identical_tools == ("geneml",) and (found.protein_alignments, found.lesion_alignments) == (2, 1)
        support = st._support_of(found, protein_evidence=True)
        assert (support.predictors_agreeing, support.protein_alignments_intact, support.protein_alignments_lesion) == (1, 2, 1)
        assert support.method == "funsuite-heuristic:gene-prediction-support"

    def test_a_model_no_alignment_bears_on_has_a_count_of_zero_not_none(self):
        found = self.made(contender("host", 2000, 2299, order=300))
        support = st._support_of(found, protein_evidence=True)
        assert (support.predictors_agreeing, support.protein_alignments_intact, support.protein_alignments_lesion) == (0, 0, 0)

    def test_a_projected_model_keeps_the_references_of_its_alignments_when_the_run_lists_fewer(self):
        # the NCBI fallback's alignments are a separate miniprot search of the same step: the model rests on 3, the run's own list holds one that bears on it
        found = self.made(contender(PROJECTED_TOOL, 1000, 1299, cid="proj:x", order=200))
        assert found.protein_alignments == 1
        assert st._support_of(found, protein_evidence=True, at_least=3).protein_alignments_intact == 3
        assert st._support_of(found, protein_evidence=True, at_least=0).protein_alignments_intact == 1  # the larger of the two, never the sum
        assert st._support_of(found, protein_evidence=True, at_least=1).protein_alignments_intact == 1

    def test_a_repaired_projection_rests_on_at_least_the_alignment_it_was_made_from(self):
        found = self.made(contender(fl.REPAIRED_TOOL, 3000, 3299, cid="rep:y", order=300))
        assert found.protein_alignments == 0
        origins = {}
        assert st._alignments_behind(contender(fl.REPAIRED_TOOL, 3000, 3299, cid="rep:y"), origins) == 1
        assert st._support_of(found, protein_evidence=True, at_least=1).protein_alignments_intact == 1

    def test_the_alignments_behind_a_projected_model_are_the_references_of_its_provenance(self):
        chosen = contender(PROJECTED_TOOL, 1000, 1299, cid="proj:x")
        assert st._alignments_behind(chosen, {f"{PROJECTED_TOOL}|proj:x": SimpleNamespace(references=4)}) == 4
        assert st._alignments_behind(chosen, {f"{PROJECTED_TOOL}|proj:x": SimpleNamespace(references=None)}) == 0
        assert st._alignments_behind(chosen, {}) == 0
        assert st._alignments_behind(contender("geneml", 100, 399), {}) == 0 and st._alignments_behind(contender("host", 100, 399), {}) == 0

    def test_when_miniprot_gave_no_alignments_the_counts_are_not_recorded_not_zero(self):
        found = st._assessment_of(contender("host", 100, 399), {}, [self.predictor], [], [], PARAMS)
        support = st._support_of(found, protein_evidence=False)
        assert (support.predictors_agreeing, support.protein_alignments_intact, support.protein_alignments_lesion) == (1, None, None)
        # what a model is known to rest on stays (a projection's references from the fallback's own miniprot search), the lesion count is still unknown
        support = st._support_of(found, protein_evidence=False, at_least=3)
        assert (support.protein_alignments_intact, support.protein_alignments_lesion) == (3, None)

    def test_the_combinations_own_assessment_is_reused_and_a_new_one_is_kept(self):
        own = assess([self.predictor], [self.predictor], self.alignments, self.lesions, PARAMS)
        kept: dict[tuple[str, str], Assessment] = dict(own)
        assert self.made(self.predictor, kept) is own[self.predictor.key]
        host = contender("host", 100, 399)
        first = self.made(host, kept)
        assert kept[host.key] is first and self.made(host, kept) is first


# ---------------------------------------------------------------------------------------------
# Inside the strategy and the step
# ---------------------------------------------------------------------------------------------


class ByLength:
    """Domain coverage by protein length: the longest candidate of a family locus is the most complete."""

    def coverage(self, proteins, families):
        longest = max(len(p) for p in proteins.values())
        return {name: fl.Coverage(round(len(p) / longest, 4), "duf3723") for name, p in proteins.items()}


def family_run(scene, tmp_path):  # noqa: F811
    """The scene with a family-domain choice that puts the longer model of the empty locus in place of the projection the combination adopted."""
    guard, world = scene
    inner = world.empty_far.candidate
    return run_strategy(scene, tmp_path, pfam_stage=lambda: pfam_result(guard, [hit("PF12520.15", inner.start + 10, inner.end - 10, name="DUF3723")]), family_scorer=ByLength())


def counts(report):
    """``{start: (curation, predictors_agreeing, intact, lesion)}`` of the kept genes."""
    return {g.start: (g.curation, g.support.predictors_agreeing, g.support.protein_alignments_intact, g.support.protein_alignments_lesion) for g in report.genes}


class TestEveryKeptGeneRecordsItsCounts:
    def test_a_plain_combined_run_records_both_alignment_counts_for_every_gene(self, scene, tmp_path):  # noqa: F811
        guard, world = scene
        _, outcome = run_strategy(scene, tmp_path)
        found = counts(outcome.report)
        a, far, lone = world.a.candidate.start, world.empty_far.candidate.start, world.lone.candidate.start
        # the predictors' gene, the shorter model of the empty locus (its own alignment and the longer model's, which shares its introns) and the lone projection
        assert found == {a: (None, 1, 1, 0), far: ("homology_projected", 0, 2, 0), lone: ("homology_projected", 0, 1, 0)}
        assert {r.tool: r.genes_supported for r in outcome.report.predictors}["miniprot"] == 3

    def test_the_gene_the_family_domain_choice_put_in_place_gets_its_miniprot_support(self, scene, tmp_path):  # noqa: F811
        guard, world = scene
        _, outcome = family_run(scene, tmp_path)
        report = outcome.report
        full = world.empty_close.candidate.start
        gene = next(g for g in report.genes if g.start == full)
        assert gene.curation == "family_domain_choice" and gene.family is not None and gene.family.choice == "replaced"
        # the longer model's own alignment and the shorter model's, which lies inside it with no intron of its own
        assert (gene.support.predictors_agreeing, gene.support.protein_alignments_intact, gene.support.protein_alignments_lesion) == (0, 2, 0)
        assert next(c for c in report.curation if c.kind == "family_domain_choice").intact_alignments == 2
        assert all(g.support.protein_alignments_intact is not None and g.support.protein_alignments_lesion is not None for g in report.genes)
        # T766's count of the genes miniprot supports sees it: all three kept genes
        assert {r.tool: r.genes_supported for r in report.predictors}["miniprot"] == 3

    def test_a_run_whose_miniprot_gave_no_alignments_records_no_count_not_zero(self, scene, tmp_path, monkeypatch):  # noqa: F811
        check_failed_miniprot(scene, tmp_path, monkeypatch)


def check_failed_miniprot(scene, tmp_path, monkeypatch):  # noqa: F811
    """A miniprot that did not answer: no gene records an alignment count (``None``, not ``0``), and T766's count of the genes it supports is not recorded."""

    class Failed:
        answered = False
        reason = "miniprot exited with status 1"
        run = GenePredictorRun(tool="miniprot", label="miniprot", role="protein_evidence", state="failed", reasons=[StepStatusReason(reason="miniprot exited with status 1", count=1)])
        alignments = ()
        classes: dict = {}
        candidates = ()
        lesion_alignments = ()
        files: dict = {}

    monkeypatch.setattr(st, "run_miniprot", lambda *a, **k: Failed)
    guard, world = scene
    _, outcome = run_strategy(scene, tmp_path)
    gene = next(g for g in outcome.report.genes if g.start == world.a.candidate.start)
    assert (gene.support.predictors_agreeing, gene.support.protein_alignments_intact, gene.support.protein_alignments_lesion) == (1, None, None)
    assert {r.tool: r.genes_supported for r in outcome.report.predictors}["miniprot"] is None


# ---------------------------------------------------------------------------------------------
# Mutants of the producer: the checks above must fail on each
# ---------------------------------------------------------------------------------------------


def run_checks(scene, tmp_path):  # noqa: F811
    """The assertions of the class above, in one place, for the mutants: raises ``AssertionError`` when the report is wrong."""
    guard, world = scene
    _, outcome = family_run(scene, tmp_path / "family")
    full = next(g for g in outcome.report.genes if g.start == world.empty_close.candidate.start)
    assert (full.support.protein_alignments_intact, full.support.protein_alignments_lesion) == (2, 0)
    assert {r.tool: r.genes_supported for r in outcome.report.predictors}["miniprot"] == 3
    _, plain = run_strategy(scene, tmp_path / "plain")
    assert counts(plain.report) == {
        world.a.candidate.start: (None, 1, 1, 0),
        world.empty_far.candidate.start: ("homology_projected", 0, 2, 0),
        world.lone.candidate.start: ("homology_projected", 0, 1, 0),
    }


def test_the_unmutated_producer_passes_the_checks(scene, tmp_path):  # noqa: F811
    run_checks(scene, tmp_path)


def test_a_family_gene_that_skips_the_count_is_caught(scene, tmp_path, monkeypatch):  # noqa: F811
    real = st._family_extra  # the code before T767: only the predictors that agree are recorded
    monkeypatch.setattr(st, "_family_extra", lambda chosen, index, host, origins, info, support: real(chosen, index, host, origins, info, PredictedGeneSupport(predictors_agreeing=support.predictors_agreeing)))
    with pytest.raises(AssertionError):
        run_checks(scene, tmp_path)


def test_a_count_that_is_only_the_references_is_caught(scene, tmp_path, monkeypatch):  # noqa: F811
    real = st._support_of  # the projection's own count where the same function should give the run's
    monkeypatch.setattr(st, "_support_of", lambda assessment, *, protein_evidence, at_least=0: PredictedGeneSupport(
        predictors_agreeing=real(assessment, protein_evidence=protein_evidence).predictors_agreeing,
        protein_alignments_intact=at_least or real(assessment, protein_evidence=protein_evidence).protein_alignments_intact,
        protein_alignments_lesion=real(assessment, protein_evidence=protein_evidence).protein_alignments_lesion,
    ))  # fmt: skip
    with pytest.raises(AssertionError):
        run_checks(scene, tmp_path)


def test_a_lesion_count_left_out_of_a_projection_is_caught(scene, tmp_path, monkeypatch):  # noqa: F811
    real = st._support_of
    monkeypatch.setattr(st, "_support_of", lambda assessment, *, protein_evidence, at_least=0: (
        lambda s: PredictedGeneSupport(predictors_agreeing=s.predictors_agreeing, protein_alignments_intact=s.protein_alignments_intact) if at_least else s
    )(real(assessment, protein_evidence=protein_evidence, at_least=at_least)))  # fmt: skip
    with pytest.raises(AssertionError):
        run_checks(scene, tmp_path)


def test_a_zero_where_miniprot_gave_nothing_is_caught(scene, tmp_path, monkeypatch):  # noqa: F811
    real = st._support_of
    monkeypatch.setattr(st, "_support_of", lambda assessment, *, protein_evidence, at_least=0: real(assessment, protein_evidence=True, at_least=at_least))
    with pytest.raises(AssertionError):
        check_failed_miniprot(scene, tmp_path, monkeypatch)
