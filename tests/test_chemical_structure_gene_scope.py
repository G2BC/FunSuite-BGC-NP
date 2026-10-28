"""T443 part (b): Chemical Structure reads the core extent of each BGC, with a switch back to the envelope.

``--gene-scope core`` (the default) makes the genes of a BGC's core the proteins the structure step reads: the core proteins
the routing nominates (:func:`~funsuite_bgc_np.routing_evidence.harvest_core_evidence`), the catalytic domains of the A-domain
predictors, the modules of the antiSMASH region RAIChU assembles. ``--gene-scope envelope`` is the whole BGC, as before T443.
A BGC whose report records no core (written before part b) is read whole whatever is asked, and its record says so.

The real Af293 run is in ``docs/remediation/tasks/T443-...md``: the 53 routes are the same under both scopes, because every
protein the routing nominates is a backbone gene and the core holds every backbone gene by construction. The case here is the
one that would differ, the demo's BGC_007 (the gliotoxin region): were its core to leave out the terpene synthase, the locus
would route as one NRPS line (``A_ASSEMBLE``) and not as a mixed locus. Nothing here runs a tool or needs ``funsuite setup``.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from routing_testkit import called_domains
from test_routing_evidence import DEMO, bgc_of, sources_of

from funsuite_bgc_np import chemical_structure
from funsuite_bgc_np import structure_routing as routing
from funsuite_bgc_np.chemical_structure import ChemicalStructurePredictor, RaichuRunner, StachelhausNnRunner
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.consolidation.core_extent import DEFAULT_GENE_SCOPE
from funsuite_bgc_np.consolidation.models import ConsolidatedBGC, CoreExtent, CoreRun
from funsuite_bgc_np.routing_evidence import harvest_core_evidence

TWO_NRPS = ["AFUA_6G09610", "AFUA_6G09660"]  # the gliotoxin NRPS line; the third core of the region is the terpene synthase AFUA_6G09770
ALL_THREE = [*TWO_NRPS, "AFUA_6G09770"]


def _core_of(*tags: str) -> CoreExtent:
    run = CoreRun(start=1, end=9, genes=list(tags))
    return CoreExtent(rule_version="1:k2g2b1", status="defined", start=1, end=9, gene_count=len(tags), runs=[run])


def _bgc(core: CoreExtent | None) -> ConsolidatedBGC:
    return bgc_of(DEMO, "BGC_007").model_copy(update={"core": core})


def _tags(harvest: Any) -> list[str]:
    return sorted(c.locus_tag for c in harvest.cores)


# ------------------------------------------------------------------------------
# The nominations of the routing evidence
# ------------------------------------------------------------------------------


def test_the_nominations_are_restricted_to_the_proteins_of_the_scope_whichever_tool_nominated_them():
    bgc, sources = _bgc(None), sources_of(DEMO)
    assert _tags(harvest_core_evidence(bgc, sources)) == ALL_THREE  # no scope: every nominated protein, as before
    assert _tags(harvest_core_evidence(bgc, sources, loci=None)) == ALL_THREE
    assert _tags(harvest_core_evidence(bgc, sources, loci=set(TWO_NRPS))) == TWO_NRPS
    assert _tags(harvest_core_evidence(bgc, sources, loci=set())) == []  # an empty core: no core protein
    assert _tags(harvest_core_evidence(bgc, sources, loci={"AFUA_6G09610", "not-a-gene"})) == ["AFUA_6G09610"]


def test_the_predictor_reads_the_core_by_default_and_the_envelope_when_asked():
    assert DEFAULT_GENE_SCOPE == "core" and ChemicalStructurePredictor().gene_scope == "core"
    bgc = _bgc(_core_of(*TWO_NRPS))
    sources = sources_of(DEMO)

    def cores(scope: str, b: ConsolidatedBGC = bgc) -> list[str]:
        evidence = ChemicalStructurePredictor(gene_scope=scope)._routing_evidence(b, None, sources)  # type: ignore[arg-type]
        return sorted(c.locus_tag for c in evidence.cores)

    assert cores("core") == TWO_NRPS
    assert cores("envelope") == ALL_THREE
    assert cores("core", _bgc(None)) == ALL_THREE  # no core recorded: the whole BGC, as before
    with pytest.raises(ValueError, match="gene_scope"):
        ChemicalStructurePredictor(gene_scope="extent")  # type: ignore[arg-type]


def test_a_core_that_leaves_out_the_terpene_synthase_routes_the_gliotoxin_region_as_one_nrps_line_and_the_envelope_does_not():
    """The mechanism of CHEM-03: a swept-in terpene synthase makes the locus mixed. (On Af293 the core keeps it: FunBGCeX, f-BGM
    and antiSMASH all put it inside the gliotoxin cluster, so part (c)'s split is what separates it; the T449 regression test.)"""
    bgc, sources = _bgc(_core_of(*TWO_NRPS)), sources_of(DEMO)

    def route(scope: str) -> routing.RoutingResult:
        predictor = ChemicalStructurePredictor(gene_scope=scope)  # type: ignore[arg-type]
        evidence = predictor._routing_evidence(bgc, None, sources)
        return predictor._route(bgc, evidence, None, "ensemble", None, a_domains=lambda: called_domains(*TWO_NRPS))

    core, envelope = route("core"), route("envelope")
    assert (core.structure_route, core.mixed_locus) == (routing.A_ASSEMBLE, False)
    assert (envelope.structure_route, envelope.mixed_locus) == (routing.B_CLASS, True)  # the terpene synthase outranks the line


# ------------------------------------------------------------------------------
# The A-domain predictors' domains and RAIChU's modules
# ------------------------------------------------------------------------------


def test_only_the_domains_of_the_genes_of_the_scope_reach_the_predictors(monkeypatch: pytest.MonkeyPatch):
    seen: list[list[str]] = []

    def extract(self: Any, bgc: ConsolidatedBGC, **kwargs: Any) -> list[Any]:
        return called_domains(*ALL_THREE, per_gene=1)

    def predict(self: Any, **kwargs: Any) -> list[Any]:
        seen.append([d.locus_tag for d in kwargs["domains"]])
        return kwargs["domains"]

    monkeypatch.setattr(StachelhausNnRunner, "extract_features", extract)
    monkeypatch.setattr(StachelhausNnRunner, "predict", predict)
    bgc = _bgc(_core_of(*TWO_NRPS))
    for scope, expected in (("core", TWO_NRPS), ("envelope", ALL_THREE)):
        seen.clear()
        domains = ChemicalStructurePredictor(gene_scope=scope)._specificity_domains(bgc, None, "ensemble", None)  # type: ignore[arg-type]
        assert sorted(d.locus_tag for d in domains) == sorted(expected) == sorted(seen[0])


class RecordingParas:
    """A PARAS runner that records what it is asked about (the driver is never started): its ``annotate`` gets the domains and the
    proteins the structure step offers, and returns the domains unchanged."""

    tool, version, model = "PARAS", "2.0.2", "paras"

    def __init__(self) -> None:
        self.asked: list[tuple[list[str], set[str]]] = []

    def annotate(self, bgc_id: str, domains: list[Any], loci: Any, proteins: Any) -> list[Any]:
        self.asked.append((sorted({d.locus_tag for d in domains}), set(loci)))
        return domains


def _standins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(StachelhausNnRunner, "extract_features", lambda self, bgc, **kw: called_domains(*ALL_THREE, per_gene=1))
    monkeypatch.setattr(StachelhausNnRunner, "predict", lambda self, **kw: kw["domains"])


def test_paras_is_asked_only_about_the_domains_in_scope_and_the_selection_runs_on_those(monkeypatch: pytest.MonkeyPatch):
    """T453 (selection after PARAS, before RAIChU) and T443 b (the genes the step reads): the proteins PARAS is offered, and the
    domains the selection then chooses a substrate for, are the core's, whatever the routing loci name."""
    _standins(monkeypatch)
    bgc = _bgc(_core_of(*TWO_NRPS))
    for scope, expected in (("core", TWO_NRPS), ("envelope", ALL_THREE)):
        paras = RecordingParas()
        predictor = ChemicalStructurePredictor(gene_scope=scope, paras=paras)  # type: ignore[arg-type]
        calls = predictor._substrate_calls(bgc, set(ALL_THREE), "reason", None, "ensemble", None)
        assert paras.asked == [(sorted(expected), set(ALL_THREE))], scope
        assert sorted(d.locus_tag for d in calls) == sorted(expected)  # the selected (called / drawn) domains are the scope's
    old = RecordingParas()
    ChemicalStructurePredictor(paras=old)._substrate_calls(_bgc(None), set(ALL_THREE), "reason", None, "ensemble", None)  # type: ignore[arg-type]
    assert old.asked[0][0] == ALL_THREE  # a report that records no core: every domain, as before


def test_the_paras_prepass_proteins_are_the_cores_and_the_record_carries_both_scope_and_selection(monkeypatch: pytest.MonkeyPatch):
    """``_maspr_domains`` (the pre-pass that picks the proteins PARAS and MASPR are sent) reads the scoped domains."""
    _standins(monkeypatch)
    bgc = _bgc(_core_of(*TWO_NRPS))
    from routing_testkit import evidence, nrps_line

    for scope, expected in (("core", TWO_NRPS), ("envelope", ALL_THREE)):
        predictor = ChemicalStructurePredictor(gene_scope=scope)  # type: ignore[arg-type]
        domains = predictor._maspr_domains(bgc, evidence(nrps_line(*ALL_THREE)), None, "ensemble", None)
        assert sorted({d.locus_tag for d in domains}) == sorted(expected), scope
    # the report metadata names the scope beside the selection rule
    metadata = ChemicalStructurePredictor()._scope_summary([])
    assert metadata["requested"] == "core" and "substrate_selection_metadata" in dir(ChemicalStructurePredictor)


def _fake_raichu(modules: list[Any], monkeypatch: pytest.MonkeyPatch) -> None:
    representation = SimpleNamespace(modules=modules)
    monkeypatch.setattr(chemical_structure, "_require_raichu", lambda: SimpleNamespace(load_antismash_gbk=lambda path: representation))


def _module(gene: str | None, substrate: str = "Gly") -> Any:
    domains = [SimpleNamespace(type="A", gene_name=gene), SimpleNamespace(type="PCP", gene_name=gene)]
    return SimpleNamespace(type="NRPS", domains=domains, substrate=substrate)


def test_raichu_assembles_only_the_modules_of_the_proteins_of_the_scope(monkeypatch: pytest.MonkeyPatch):
    modules = [_module("AFUA_6G09610"), _module("AFUA_6G09660"), _module("AFUA_6G09770"), _module(None)]
    bgc = _bgc(None)

    def kept(loci: Any) -> list[str | None]:
        _fake_raichu(list(modules), monkeypatch)
        build = RaichuRunner().build_cluster_from_region(bgc, [], Path("region.gbk"), gene_loci=loci)
        return None if build is None else [m.domains[0].gene_name for m in build.representation.modules]

    assert kept(None) == [*ALL_THREE, None]  # no scope: every module of the region, as before
    # a module of a protein outside the scope is left out; a module that names no protein is kept, never dropped on a guess
    assert kept(set(TWO_NRPS)) == [*TWO_NRPS, None]
    assert kept({"AFUA_6G09770"}) == ["AFUA_6G09770", None]
    assert kept({"not-a-gene"}) == [None]
    _fake_raichu([_module("AFUA_6G09770")], monkeypatch)
    assert RaichuRunner().build_cluster_from_region(bgc, [], Path("region.gbk"), gene_loci=set(TWO_NRPS)) is None  # nothing left to assemble


# ------------------------------------------------------------------------------
# The record says what was read
# ------------------------------------------------------------------------------


def test_the_record_says_what_the_step_was_asked_to_read_what_it_read_and_why():
    core = ChemicalStructurePredictor()._scope_record(_bgc(_core_of(*TWO_NRPS)))
    assert core == {"requested": "core", "used": "core", "genes": 2, "core_rule_version": "1:k2g2b1", "core_status": "defined", "reason": None}
    whole = ChemicalStructurePredictor(gene_scope="envelope")._scope_record(_bgc(_core_of(*TWO_NRPS)))
    assert whole == {"requested": "envelope", "used": "envelope", "genes": 3, "core_rule_version": None, "core_status": None, "reason": None}
    old = ChemicalStructurePredictor()._scope_record(_bgc(None))
    assert (old["requested"], old["used"], old["genes"]) == ("core", "envelope", 3)
    assert "records no core extent" in old["reason"] and old["core_status"] is None
    empty = CoreExtent(rule_version="1:k2g2b1", status="empty", reason="no gene qualifies")
    nothing = ChemicalStructurePredictor()._scope_record(_bgc(empty))
    assert (nothing["used"], nothing["genes"], nothing["core_status"], nothing["reason"]) == ("core", 0, "empty", "no gene qualifies")


def test_the_report_counts_the_bgcs_by_what_they_read():
    def record(requested: str, used: str, status: str | None) -> Any:
        return SimpleNamespace(metadata={"gene_scope": {"requested": requested, "used": used, "core_status": status}})

    predictions = [record("core", "core", "defined"), record("core", "core", "defined"), record("core", "core", "empty"),
                   record("core", "envelope", None)]
    assert ChemicalStructurePredictor()._scope_summary(predictions) == {  # type: ignore[arg-type]
        "requested": "core", "core": 2, "empty_core": 1, "envelope": 1, "envelope_because_no_core_recorded": 1}
    assert ChemicalStructurePredictor(gene_scope="envelope")._scope_summary([record("envelope", "envelope", None)])["envelope"] == 1  # type: ignore[arg-type]


# ------------------------------------------------------------------------------
# The command line
# ------------------------------------------------------------------------------


def test_the_command_takes_gene_scope_core_by_default_and_refuses_another_word(capsys: pytest.CaptureFixture[str]):
    parser = build_parser()
    assert parser.parse_args(["chemical-structure", "in.json"]).gene_scope == "core"
    assert parser.parse_args(["chemical-structure", "in.json", "--gene-scope", "envelope"]).gene_scope == "envelope"
    with pytest.raises(SystemExit):
        parser.parse_args(["chemical-structure", "in.json", "--gene-scope", "extent"])
    assert "--gene-scope" in capsys.readouterr().err
    # BGC Annotate reads the envelope whatever this says: it has no such option
    with pytest.raises(SystemExit):
        parser.parse_args(["bgc-annotate", "sample", "--gene-scope", "core"])


def test_nothing_else_of_the_fixture_changed_by_loading_it_with_a_core():
    raw = json.loads((Path(__file__).parent / "fixtures" / "routing" / DEMO / "consolidated_excerpt.json").read_text(encoding="utf-8"))
    assert all("core" not in bgc for bgc in raw["bgcs"])  # the fixtures are reports written before part (b): they load, core is null
    assert _bgc(None).core is None


# ------------------------------------------------------------------------------
# Snakemake: the config key, its parse-time check and the three strategies
# ------------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_SCRIPTS = REPO_ROOT / "workflow" / "scripts"


def _strategies() -> Any:
    import sys

    if str(WORKFLOW_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(WORKFLOW_SCRIPTS))
    from strategies import structure_strategies

    return structure_strategies


def test_the_strategies_and_the_workflow_know_the_packages_scopes():
    from funsuite_bgc_np.consolidation.models import GENE_SCOPES

    assert _strategies().GENE_SCOPES == GENE_SCOPES == ("core", "envelope")
    common = (REPO_ROOT / "workflow" / "rules" / "common.smk").read_text(encoding="utf-8")
    assert f"GENE_SCOPES = {tuple(GENE_SCOPES)!r}".replace("'", '"') in common


@pytest.mark.parametrize(
    ("section", "expected"),
    [(None, []), ({}, []), ({"gene_scope": None}, []), ({"gene_scope": ""}, []), ({"gene_scope": "core"}, ["--gene-scope", "core"]),
     ({"gene_scope": "envelope"}, ["--gene-scope", "envelope"])],
)
def test_a_section_that_names_a_scope_passes_it_and_one_that_names_none_keeps_the_commands_default(section: Any, expected: list[str]):
    assert _strategies().gene_scope_cli_options(section) == expected


def test_a_scope_that_is_not_one_is_refused_naming_the_key():
    with pytest.raises(ValueError, match="chemical_structure.gene_scope"):
        _strategies().gene_scope_cli_options({"gene_scope": "extent"})


def test_every_strategy_forwards_the_scope_to_the_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    module = _strategies()
    calls: list[list[str]] = []
    monkeypatch.setattr(module, "run_step_command", lambda cmd, **kwargs: calls.append(cmd))
    for strategy in (module.EnsembleStructureStrategy(), module.RaichuStructureStrategy(), module.MasprStructureStrategy()):
        strategy.predict(tmp_path / "in.json", tmp_path / "out.json", tmp_path / "out.tsv", config={"gene_scope": "envelope"})
    assert len(calls) == 3 and all(cmd[-2:] == ["--gene-scope", "envelope"] for cmd in calls)
    calls.clear()
    module.EnsembleStructureStrategy().predict(tmp_path / "in.json", tmp_path / "out.json", tmp_path / "out.tsv", config={})
    assert "--gene-scope" not in calls[0]  # a section that names none: funsuite chemical-structure's own default, the core


def test_a_misnamed_scope_stops_the_workflow_when_it_is_parsed_and_the_shipped_configs_say_core():
    import yaml
    from test_config_step_keys import _parse_common, _refusal

    message = _refusal({"chemical_structure": {"gene_scope": "extent"}})
    assert "Unknown gene scope 'extent'" in message and "chemical_structure.gene_scope" in message and "[core, envelope]" in message
    for scope in ("core", "envelope", None, ""):
        _parse_common({"chemical_structure": {"gene_scope": scope}})  # accepted
    shipped = yaml.safe_load((REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
    assert shipped["chemical_structure"]["gene_scope"] == DEFAULT_GENE_SCOPE == "core"  # the file states the command's default
