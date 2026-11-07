"""T635: a host model outweighed at a starfish-family locus must not take the place of the host-model step's result inside ``run_combined_strategy``.

The family-site loop of the combined strategy used to rebind the name ``host`` (the :class:`HostModelsResult` of the host-model step) to one site's
:class:`~funsuite_bgc_np.gene_prediction.curation.HostModel`, so the statement after the loop that records the host-annotation defects read ``host.lifted`` on a ``HostModel``
(``AttributeError``, Gene Prediction failed on SSB000684.1) or, when the last conflicting site had no usable host model, on ``None`` (the defects were dropped without a word, and ``CombinedRun.host`` and
``host_models_intact`` were lost with them).

The scene is the synthetic one of ``test_gene_prediction_curation`` (one geneML prediction, the host's spliced version of it, one host model with an annotation error); the Pfam scan and the
family HMM coverage are stand-ins (the host model covers half of the family domain, the prediction all of it); the gate, the curation, the family choice and the report are real.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from funsuite_bgc_np.consolidation.models import FAMILY_DOMAIN_CHOICE_METHOD
from funsuite_bgc_np.gene_prediction import family_loci as fl
from funsuite_bgc_np.gene_prediction import strategies as st
from funsuite_bgc_np.gene_prediction.curation import HostModel
from funsuite_bgc_np.gene_prediction.host_step import HostModelsResult
from funsuite_bgc_np.gene_prediction.step import finish_step

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_family_choice import FakeScorer, contender, pfam_result  # noqa: E402
from test_family_choice import run as run_family_choice  # noqa: E402
from test_gene_prediction_combiners import Recorder, limit  # noqa: E402
from test_gene_prediction_curation import host_result, scene  # noqa: E402,F401
from test_pfam_scan import hit  # noqa: E402


def run_at_a_family_locus(scene_fixture, tmp_path):
    """The combined strategy with a host stage (the spliced host model and a host model with an annotation error) and a family locus over the prediction: the host model's domain coverage
    (0.50) is more than the tolerance below the prediction's (1.00), so the site is a host conflict."""
    guard, world, _ = scene_fixture
    result = host_result(world, guard, candidates=[world.host_spliced], defects=[world.host_defect])
    hits = [hit("PF11917.14", world.start + 50, world.span[1] - 50)]  # a Pfam hit of the tyrosine recombinase family (starfish's `tyr`) inside the gene
    out = tmp_path / "out"
    run = st.run_combined_strategy(
        "combined", guard, out, cpus=1, limit_for=lambda tool: limit(), host_stage=lambda: result, pfam_stage=lambda: pfam_result(guard, hits),
        family_scorer=FakeScorer({"rna-1": 0.50, "pred-1": 1.0}), progress=Recorder(),
    )  # fmt: skip
    return run, result, out


def assert_the_host_stage_result_is_intact(run, result):
    """What the statements after the family-site loop read: the host-model step's result, never a site's host model."""
    assert run.host is result and isinstance(run.host, HostModelsResult)
    assert run.metadata["curation"]["state"] == "applied" and run.metadata["curation"]["host_models_intact"] == 1
    defects = [seed for seed in run.combination.curation if seed.kind == "host_model_defect"]
    assert len(defects) == 1 and defects[0].details["rule"] == "no_start_codon" and defects[0].details["host_locus_tag"] == "AO_3"
    assert run.metadata["curation"]["by_kind"].get("host_model_defect") == 1


class TestAHostModelOutweighedAtAFamilyLocus:
    def test_the_last_conflicting_site_has_a_host_model_so_the_run_returns_and_records_the_defects(self, scene, tmp_path):  # noqa: F811
        run, result, out = run_at_a_family_locus(scene, tmp_path)
        (site,) = run.combination.family_choice.sites
        assert site.choice.host_conflict and site.chosen is not None and site.choice.outcome == "replaced"  # the premise: a host conflict at a family site
        assert_the_host_stage_result_is_intact(run, result)
        # the conflict itself is recorded, with the host model's own identifiers
        (conflict,) = [seed for seed in run.combination.curation if seed.kind == "host_model_conflict"]
        assert conflict.details["method"] == FAMILY_DOMAIN_CHOICE_METHOD and conflict.details["host_locus_tag"] == "AO_1" and conflict.host_source == "refseq"
        assert "domain_incomplete" in conflict.reason
        # and the step finishes on it: the report holds the defect and the conflict
        guard = scene[0]
        outcome = finish_step(
            guard, out, sample_id="S", strategy="combined", members=run.members, runs=run.runs, candidates=run.candidates, labels=st.PREDICTOR_LABELS, lesions=run.lesions, host=run.host,
            pfam=run.pfam, combination=run.combination,
        )  # fmt: skip
        kinds = sorted(record.kind for record in outcome.report.curation)
        assert "host_model_defect" in kinds and "host_model_conflict" in kinds

    def test_the_last_conflicting_site_has_no_usable_host_model_so_the_defects_are_still_recorded(self, scene, tmp_path, monkeypatch):  # noqa: F811
        # `_host_of_site` answers `None` when the site's listing holds no host candidate that took part (a choice record lists at most `max_listed_candidates` of them)
        monkeypatch.setattr(st, "_host_of_site", lambda site, host_by_key: None)
        run, result, _ = run_at_a_family_locus(scene, tmp_path)
        (site,) = run.combination.family_choice.sites
        assert site.choice.host_conflict and site.chosen is not None
        assert_the_host_stage_result_is_intact(run, result)
        assert not [seed for seed in run.combination.curation if seed.kind == "host_model_conflict"]  # no host model, no conflict record: nothing else changes


def _site_with_two_host_models(tmp_path, *, table=None):
    """T652: a family site (real :func:`run_family_choice`, hand-built contenders) with the kept prediction (coverage 1.00) and two host models, both more than the tolerance below it: ``rna-1``
    (100-390, coverage 0.30) first in position order and ``rna-2`` (100-393, coverage 0.60) second. ``pick`` outweighs the host model with the higher coverage, ``rna-2``."""
    kept = contender("geneml", 100, 399, cid="kept")
    first = contender(fl.HOST_TOOL, 100, 390, cid="rna-1", order=2)
    second = contender(fl.HOST_TOOL, 100, 393, cid="rna-2", order=2)
    result = run_family_choice(
        [kept], [kept], table=table or {"kept": 1.0, "rna-1": 0.30, "rna-2": 0.60}, loci_hits=[hit("PF11917.14", 150, 300)], host=[first, second], tmp_path=tmp_path
    )  # fmt: skip
    (site,) = result.sites
    return site, {item.key: HostModel(item, "refseq") for item in (first, second)}


class TestTheConflictNamesTheHostModelTheChoiceOutweighed:
    """T652: ``_host_of_site`` used to return the first host candidate of the choice record's listing (position order, at most ``max_listed_candidates`` candidates), which is not the host model the
    choice outweighed (``SiteResult.host``) and is missing when the listing is cut."""

    def test_the_outweighed_host_model_is_the_second_in_position_order_and_the_conflict_names_it(self, tmp_path):
        site, host_by_key = _site_with_two_host_models(tmp_path)
        assert site.choice.host_conflict and [c.candidate_id for c in site.choice.candidates if c.source == "host"] == ["rna-1", "rna-2"]  # the premise
        assert site.host is not None and site.host.candidate_id == "rna-2"
        assert st._host_of_site(site, host_by_key).candidate.candidate_id == "rna-2"  # was: rna-1, the first host candidate listed
        seed = st._host_conflict_seed(site, host_by_key)
        assert seed is not None and seed.kind == "host_model_conflict" and (seed.start, seed.end) == (100, 393) and seed.key == site.chosen.key
        assert seed.details["method"] == FAMILY_DOMAIN_CHOICE_METHOD and "rna-2" in seed.reason and "domain_incomplete" in seed.reason

    def test_a_listing_cut_by_max_listed_candidates_still_gives_the_conflict_its_host_model(self, tmp_path, monkeypatch):
        monkeypatch.setitem(st.TOOL_DEFAULTS["gene_prediction"]["family_choice"], "max_listed_candidates", 1)  # the listing keeps the chosen and the kept model, nothing else
        site, host_by_key = _site_with_two_host_models(tmp_path)
        assert site.choice.host_conflict and not [c for c in site.choice.candidates if c.source == "host"]  # the premise: no host candidate is listed
        seed = st._host_conflict_seed(site, host_by_key)  # was: None, so no host_model_conflict record for a site host_conflict flagged
        assert seed is not None and (seed.start, seed.end) == (100, 393) and "rna-2" in seed.reason

    def test_no_seed_without_a_conflict_a_chosen_model_or_a_host_model_of_the_step(self, tmp_path):
        site, host_by_key = _site_with_two_host_models(tmp_path)
        assert st._host_conflict_seed(site, {}) is None  # the step holds no such host model
        assert st._host_of_site(SimpleNamespace(host=None), host_by_key) is None  # no host model was outweighed
        near, _ = _site_with_two_host_models(tmp_path, table={"kept": 1.0, "rna-1": 0.95, "rna-2": 0.30})  # a host model within the tolerance wins: no conflict
        assert not near.choice.host_conflict and st._host_conflict_seed(near, host_by_key) is None

    @pytest.mark.parametrize("name", ["host", "gated"])
    def test_a_name_has_one_meaning_inside_the_strategy(self, name):
        """A source scan: inside ``run_combined_strategy`` ``gated`` is assigned only from ``apply_gate`` (the predictors' and the consensus's candidates; the adopted projection's model is
        ``adopted_model``) and ``host`` only twice (its annotated default and the host stage's result)."""
        import ast
        import inspect

        tree = ast.parse(inspect.getsource(st.run_combined_strategy).lstrip())
        values = [n.value for n in ast.walk(tree) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
        if name == "gated":
            assert values and all(isinstance(v, ast.Call) and getattr(v.func, "id", "") == "apply_gate" for v in values)
        else:
            assert len(values) + sum(1 for n in ast.walk(tree) if isinstance(n, ast.AnnAssign) and getattr(n.target, "id", "") == name) == 2


def test_the_host_of_a_site_is_a_host_model_or_none():
    """The helper's answer is typed ``HostModel | None``: a caller cannot mistake it for the host-model step's result."""
    import typing

    from funsuite_bgc_np.gene_prediction.curation import HostModel

    hints = typing.get_type_hints(st._host_of_site)
    assert hints["return"] == typing.Optional[HostModel]  # noqa: UP007


def test_host_is_bound_only_to_the_host_stage_result_inside_the_strategy():
    """A source scan: inside ``run_combined_strategy`` the name ``host`` is assigned twice (its annotated default and the host stage's result); the per-site model is ``site_host``, bound in ``_host_conflict_seed``."""
    import ast
    import inspect

    tree = ast.parse(inspect.getsource(st.run_combined_strategy).lstrip())

    def stores(name: str) -> int:
        return sum(1 for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Store))

    assert stores("host") == 2 and stores("site_host") == 0  # T652: the per-site model is bound in `_host_conflict_seed`, not in the strategy
    seed_tree = ast.parse(inspect.getsource(st._host_conflict_seed).lstrip())
    assert sum(1 for n in ast.walk(seed_tree) if isinstance(n, ast.Name) and n.id == "site_host" and isinstance(n.ctx, ast.Store)) == 1
