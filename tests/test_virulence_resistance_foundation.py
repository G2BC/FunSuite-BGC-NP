"""T677 + T689 (board decision 79): the foundation of the virulence and resistance pack.

One vocabulary bump (1.24.0) declares every annotator and feature type of both tracks, one policies bump (1.34.0) rewrites P6 and keeps the new
rows beside the role, and ``host_context`` reaches every path. The annotators of either track are built by their lane cards (``vocabulary().unbuilt_annotators`` lists the ones still to build), so these tests build rows through the
contract's own model (``AnnotationEvidence.create``, which only accepts what the vocabulary declares) and stand-ins for the runner. Nothing runs
a tool, downloads or reads a results tree of a real sample.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

from funsuite_bgc_np import host_context as hc
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import VocabularyError, check_feature_type, check_not_retired, parse_vocabulary, vocabulary
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, Annotator, AnnotatorDescription, default_annotator_names, load_scope, resolve_annotators, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.server import pipeline_runner

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_annotation_reconcile import ALL_DONE, done, ev, run  # noqa: E402
from test_annotation_runner import _parse_common, _WorkflowError, _write_tree  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
SPEC = (REPO_ROOT / "docs" / "bgc_annotate.md").read_text(encoding="utf-8")
DICTIONARY = (REPO_ROOT / "docs" / "data_dictionary.md").read_text(encoding="utf-8")
RESOURCES = REPO_ROOT / "src" / "funsuite_bgc_np" / "resources"

#: Feature type -> (scopes, [(emitter card, annotator, evidence class)], the level hint the owning card gives it first)
NEW_TYPES: dict[str, tuple[tuple[str, ...], list[tuple[str, str, str]], str]] = {
    "phi_hit": (("gene",), [("T679", "phibase", "sequence_similarity")], "E3"),
    "virulence_family": (("gene",), [("T680", "virulence_families", "sequence_model_match")], "E3"),
    "effector_prediction": (("gene",), [("T682", "effector_predict", "ml_prediction")], "E4"),
    "virulence_prediction": (("gene",), [("T683", "funvfpred", "ml_prediction")], "E5"),
    # an existing annotator writes these two (T685): the emitter's card is that annotator's
    "starship_cargo_position": (("gene",), [("T269", "context_ingest", "genomic_context")], "E5"),
    "starship_cargo_bgc": (("bgc",), [("T269", "context_ingest", "genomic_context")], "E5"),
    "bacterial_amr_model_hit": (("gene",), [("T267", "antismash_harvest", "imported_tool_output")], "E5"),
    "self_resistance_candidate": (("gene",), [("T692", "self_resistance", "genomic_context")], "E3"),
    "bgc_colocation": (("gene",), [("T692", "self_resistance", "genomic_context")], "E4"),
}
NEW_ANNOTATORS = {"phibase": "T679", "virulence_families": "T680", "effector_predict": "T682", "funvfpred": "T683", "self_resistance": "T692"}
GENE_TYPES = [name for name, (scopes, _, _) in NEW_TYPES.items() if scopes == ("gene",)]


class TestTheVocabularyDeclaresBothTracks:
    def test_the_version_and_every_new_type_with_its_scope_owner_and_evidence_class(self):
        vocab = vocabulary()
        assert tuple(int(part) for part in vocab.version.split(".")) >= (1, 24, 0)
        for name, (scopes, emitters, _hint) in NEW_TYPES.items():
            entry = vocab.feature_types[name]
            assert entry.scopes == scopes, name
            assert [(e.card, e.annotator, e.evidence_class) for e in entry.emitters] == emitters, name
            assert entry.retired is None, name

    def test_the_five_new_annotators_are_declared_defaults_with_their_cards(self):
        vocab = vocabulary()
        for name, card in NEW_ANNOTATORS.items():
            # a card that builds its annotator registers it and deletes the `built: false` line (below): the declaration is then the plain default
            assert vocab.annotators[name] == {"card": card, "default": True, **({"built": False} if name in vocab.unbuilt_annotators else {})}, name
        assert vocab.unbuilt_annotators <= set(NEW_ANNOTATORS)
        # after contp and before curated_match, so each may read the rows of the annotators before it (localization, interproscan_ingest, merops)
        order = list(vocab.annotators)
        assert order.index("contp") < order.index("phibase") < order.index("self_resistance") < order.index("curated_match") < order.index("annotation_reconcile")
        # T831 put host_localization between effector_predict and funvfpred, inside this span: the five keep their order, others may sit between them
        span = order[order.index("phibase") : order.index("self_resistance") + 1]
        assert [name for name in span if name in NEW_ANNOTATORS] == list(NEW_ANNOTATORS)
        assert set(span) - set(NEW_ANNOTATORS) == {"host_localization"}
        assert order.index("localization") < order.index("effector_predict") and order.index("merops") < order.index("virulence_families")

    def test_the_registry_and_the_file_agree_on_what_is_built(self):
        """The card that builds an annotator registers it AND deletes its `built: false` line: either alone fails here."""
        vocab = vocabulary()
        declared_built = {name for name in vocab.annotators if name not in vocab.unbuilt_annotators and name not in vocab.reconciliation_annotators}
        assert set(ANNOTATORS) == declared_built

    def test_the_key_is_checked_when_the_vocabulary_is_read(self):
        raw = copy.deepcopy(yaml.safe_load((REPO_ROOT / "src" / "funsuite_bgc_np" / "annotation_vocab.yaml").read_text(encoding="utf-8")))
        raw["annotators"]["phibase"]["built"] = True
        with pytest.raises(VocabularyError, match="annotator phibase: `built` is `false`"):
            parse_vocabulary(raw)
        raw["annotators"]["phibase"]["built"] = False
        raw["annotators"]["annotation_reconcile"]["built"] = False
        with pytest.raises(VocabularyError, match="annotator annotation_reconcile: reconciliation is part of the step"):
            parse_vocabulary(raw)

    def test_an_unbuilt_one_is_not_registered_and_the_runner_says_so_by_name_and_card(self):
        unbuilt = vocabulary().unbuilt_annotators
        assert not unbuilt & set(ANNOTATORS)
        assert not unbuilt & set(default_annotator_names())  # a run lists the built ones only
        built = set(NEW_ANNOTATORS) - unbuilt
        assert built <= set(ANNOTATORS) and built <= set(default_annotator_names())  # T692: and a built one is registered, a default
        for name in NEW_ANNOTATORS:
            if name not in unbuilt:
                continue
            with pytest.raises(ValueError, match=rf"{name} is an annotator of the BGC Annotate specification that is not built yet\."):
                resolve_annotators([name])

    def test_a_row_is_valid_only_from_its_annotator_with_its_evidence_class_and_scope(self):
        for name, (scopes, emitters, _hint) in NEW_TYPES.items():
            (_, annotator, evidence_class) = emitters[0]
            check_feature_type(annotator=annotator, feature_type=name, evidence_class=evidence_class, scope=scopes[0])
            with pytest.raises(ValueError):
                check_feature_type(annotator="interproscan_ingest", feature_type=name, evidence_class=evidence_class, scope=scopes[0])
            wrong = "rule_based_inference" if evidence_class != "rule_based_inference" else "ml_prediction"
            with pytest.raises(ValueError):
                check_feature_type(annotator=annotator, feature_type=name, evidence_class=wrong, scope=scopes[0])
            other = "bgc" if scopes[0] == "gene" else "gene"
            with pytest.raises(ValueError):
                check_feature_type(annotator=annotator, feature_type=name, evidence_class=evidence_class, scope=other)

    def test_resistance_candidate_is_retired_by_t689_and_no_new_row_can_be_written(self):
        entry = vocabulary().feature_types["resistance_candidate"]
        assert entry.retired == "T689"
        with pytest.raises(ValueError, match="resistance_candidate was retired by T689"):
            check_not_retired("resistance_candidate")
        # it never had an annotator (FunARTS was never wrapped): the contract could not validate a row of it, so no report holds one
        assert [e.annotator for e in entry.emitters] == [None]
        for name in vocabulary().annotators:
            if name != "annotation_reconcile":
                with pytest.raises(ValueError):
                    check_feature_type(annotator=name, feature_type="resistance_candidate", evidence_class="genomic_context", scope="gene")
        check_not_retired("self_resistance_candidate")  # the types that replace it are in use

    def test_the_spec_and_the_dictionary_name_every_new_annotator_and_type(self):
        for name in NEW_ANNOTATORS:
            assert f"| `{name}` | yes" in DICTIONARY and any(line.startswith(f"| `{name}` | ") for line in SPEC.splitlines()), name
        for name in NEW_TYPES:
            assert f"| `{name}` |" in DICTIONARY and f"| `{name}` |" in SPEC, name
        assert "| `resistance_candidate` | gene | not named yet" in DICTIONARY and "**Retired** in vocabulary 1.24.0" in DICTIONARY
        # nothing is described as built before its card is done, and nothing as unbuilt after
        for name in NEW_ANNOTATORS:
            row = next(line for line in DICTIONARY.splitlines() if line.startswith(f"| `{name}` | yes"))
            assert ("not built yet" in row) == (name in vocabulary().unbuilt_annotators), name


class TestThePoliciesKeepBothAxesBesideTheRole:
    def test_p6_names_no_funarts_support_and_no_computed_signal_sets_the_role(self):
        policies = rc.load_resources().policies
        p6 = policies["policies"]["P6"]
        text = " ".join(p6["rule"].split())
        assert p6["role"] == "resistance_immunity"
        # The role still comes from a reference alone; since policies 1.67.0 the rule names the two references that carry it.
        assert text.startswith("resistance_immunity needs a confirmed E1 reference whose own role is resistance: a MIBiG gene function filed under Resistance/immunity")
        assert "a reviewed Swiss-Prot entry whose FUNCTION statement documents self-protection" in text and "uniprot:self-protection" in text
        assert "or FunARTS support" not in text and "T288" not in text
        assert "No computational duplication, proximity or AMR-model signal sets this role" in text
        assert "never the role" in text
        assert tuple(int(part) for part in rc.load_resources().versions["policies"].split(".")) >= (1, 34, 0)
        spec = " ".join(SPEC.split())
        assert "`resistance_immunity` needs a confirmed E1 reference whose own role is" in spec
        assert "**No computational duplication, proximity or AMR-model signal sets this role**" in spec

    def test_every_new_gene_type_never_informs_a_level_and_no_class_names_one(self):
        res = rc.load_resources()
        listed = set(res.policies["never_informs_level"]["feature_types"])
        assert set(NEW_TYPES) <= listed
        class_map = (RESOURCES / "annotation_class_map.yaml").read_text(encoding="utf-8")
        for name in NEW_TYPES:
            assert name not in class_map, f"{name} is named by a class of the class map: it could give a role"
            row = rc.Row.of(ev(_annotator_of(name), name, "X", level_hint="E3")) if name in GENE_TYPES else None
            if row is not None:
                assert rc.informs_level(row, "E3", res) is False, name

    def test_the_starting_caps(self):
        res = rc.load_resources()
        caps = {(cap["feature_type"], cap["max"]) for cap in res.policies["caps"] if cap.get("feature_type") in NEW_TYPES}
        assert caps == {
            ("virulence_prediction", "E5"),
            ("bacterial_amr_model_hit", "E5"),
            ("starship_cargo_position", "E5"),
            ("starship_cargo_bgc", "E5"),
            ("self_resistance_candidate", "E3"),
            ("bgc_colocation", "E4"),
        }
        values = TOOL_DEFAULTS["bgc_annotate"]
        # a row hinted above its cap counts at the cap; effector_prediction, an ml_prediction, is held at E4 by P3
        for name, hint, expected in (
            ("virulence_prediction", "E3", "E5"),
            ("bacterial_amr_model_hit", "E3", "E5"),
            ("starship_cargo_position", "E3", "E5"),
            ("self_resistance_candidate", "E3", "E3"),
            ("bgc_colocation", "E3", "E4"),
            ("effector_prediction", "E3", "E4"),
            ("phi_hit", "E3", "E3"),
            ("virulence_family", "E2", "E3"),
        ):
            row = rc.Row.of(ev(_annotator_of(name), name, "X", level_hint=hint))
            assert rc.row_level(row, res, values)[0] == expected, name

    @pytest.mark.parametrize("name", GENE_TYPES)
    def test_a_gene_with_only_a_row_of_the_new_types_keeps_its_level_and_only_a_supported_family_gives_it_a_role(self, name):
        hint = NEW_TYPES[name][2]
        annotator = _annotator_of(name)
        with_row = run([ev(annotator, name, "X", level_hint=hint)], tool_runs=[*ALL_DONE, done(annotator)]).genes[0]
        without = run([ev("interproscan_ingest", "domain", "PF99999", "G1", level_hint="E5", qualifiers={"member": "Pfam"})]).genes[0]
        # T826: a row of the virulence track informs no level; a virulence_family row at E3 makes the association `supported` (the shipped gate is open), which gives the role `virulence` (P19 role_move) and
        # nothing else; every other new type changes nothing of the gene
        assert (with_row.level, with_row.flags, with_row.conflicts) == (without.level, without.flags, without.conflicts)
        assert with_row.level == "E5" and without.role == "unknown"
        assert with_row.role == ("virulence" if name == "virulence_family" else "unknown")

    def test_the_guard_is_the_list_without_it_a_row_would_give_the_gene_a_level(self):
        res = rc.load_resources()
        policies = copy.deepcopy(dict(res.policies))
        policies["never_informs_level"]["feature_types"].remove("phi_hit")
        weak = dataclasses.replace(res, policies=policies)
        gene = run([ev("phibase", "phi_hit", "X", level_hint="E3")], tool_runs=[*ALL_DONE, done("phibase")], res=weak).genes[0]
        assert gene.level == "E3" and gene.role == "unknown_conserved"

    def test_a_reference_that_names_resistance_still_needs_a_confirmed_e1_reference(self):
        # the existing guard, unchanged: only P6's confirmed-E1 path gives the role (tests/test_annotation_reconcile.py holds the full case)
        reader = (REPO_ROOT / "src" / "funsuite_bgc_np" / "bgc_annotate" / "reconcile.py").read_text(encoding="utf-8")
        assert reader.count('res.policy("P6")["role"]') == 2 and "which only a confirmed E1 reference gives (P6)" in reader


def _annotator_of(feature_type: str) -> str:
    return NEW_TYPES[feature_type][1][0][1]


# --------------------------------------------------------------------------- host context


class TestHostContext:
    def test_the_values_the_default_and_the_validator(self):
        assert hc.HOST_CONTEXTS == ("unknown", "plant", "animal", "both") and hc.DEFAULT_HOST_CONTEXT == "unknown"
        for value in hc.HOST_CONTEXTS:
            assert hc.check_host_context(value) == value
        for bad in ("Plant", "plants", "", None, True, 1, ["plant"], "plant "):
            with pytest.raises(ValueError, match="host_context must be one of unknown, plant, animal, both"):
                hc.check_host_context(bad)

    def test_an_annotator_reads_it_from_its_options(self):
        assert hc.host_context_of(None) == hc.host_context_of({}) == hc.host_context_of({"sensitive": True}) == "unknown"
        assert hc.host_context_of({hc.HOST_CONTEXT_OPTION: "animal"}) == "animal"
        with pytest.raises(ValueError):
            hc.host_context_of({hc.HOST_CONTEXT_OPTION: "mars"})

    def test_the_tracks_each_value_declares_and_who_may_run(self):
        assert [hc.host_tracks(value) for value in hc.HOST_CONTEXTS] == [(), ("plant",), ("animal",), ("plant", "animal")]
        allowed = {
            ("plant",): {"plant": True, "animal": False, "both": True, "unknown": False},
            ("animal",): {"plant": False, "animal": True, "both": True, "unknown": False},
            ("plant", "animal"): {"plant": True, "animal": True, "both": True, "unknown": False},
        }
        for tracks, by_host in allowed.items():
            for host, expected in by_host.items():
                assert hc.host_allows(host, tracks) is expected, (tracks, host)
        with pytest.raises(ValueError, match="a host track is one of plant, animal"):
            hc.host_allows("plant", ("fish",))

    def test_the_reason_is_one_wording_for_every_gated_annotator(self):
        assert hc.host_gate_reason("plant", ("plant",), "EffectorP's positive class") is None
        assert hc.host_gate_reason("both", ("animal",), "FunVFPred's positive class") is None
        undeclared = hc.host_gate_reason("unknown", ("plant",), "EffectorP's positive class")
        assert undeclared is not None and undeclared.startswith("host context undeclared (") and "--host-context" in undeclared
        assert hc.host_gate_reason("animal", ("plant",), "EffectorP's positive class") == (
            "host context is animal; EffectorP's positive class does not occur in this input"
        )

    def test_the_workflow_list_is_the_package_list(self):
        assert _parse_common({})["BGC_ANNOTATE_HOST_CONTEXTS"] == hc.HOST_CONTEXTS

    def test_the_web_helper_is_the_package_list(self):
        text = (REPO_ROOT / "web" / "src" / "utils" / "hostContext.ts").read_text(encoding="utf-8")
        listed = re.search(r"HOST_CONTEXTS: readonly HostContext\[\] = \[([^\]]*)\]", text)
        assert listed and tuple(re.findall(r"'(\w+)'", listed.group(1))) == hc.HOST_CONTEXTS


class _HostProbe(Annotator):
    """A stand-in BGC-row annotator (``context_ingest``'s id, in tests only) that records the options it was handed."""

    name = "context_ingest"
    tool = "standin"
    bgc_rows = True
    seen: list[dict[str, Any]] = []

    def describe(self, context):
        return AnnotatorDescription(tool_version="1.0", version_source="pinned")

    def annotate(self, proteins, workdir, context):
        self.seen.append(dict(context.options))
        return {}

    def annotate_bgcs(self, bgcs, workdir, context):
        return {}


@pytest.fixture
def registry():
    saved = dict(ANNOTATORS)
    ANNOTATORS.clear()
    yield ANNOTATORS
    ANNOTATORS.clear()
    ANNOTATORS.update(saved)


class TestTheRunnerHandsAndRecordsIt:
    def _run(self, tmp_path: Path, **kwargs: Any):
        sample = _write_tree(tmp_path)
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        probe = type("Probe", (_HostProbe,), {"seen": []})
        report = run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [probe()], cpus=1, **kwargs)
        return report, probe.seen

    def test_default_unknown_is_recorded_and_handed_to_the_annotator(self, tmp_path, registry):
        report, seen = self._run(tmp_path)
        assert report.metadata["host_context"] == "unknown"
        assert seen and all(options == {"host_context": "unknown"} for options in seen)

    def test_a_declared_host_is_recorded_and_handed_to_every_annotator_beside_its_own_options(self, tmp_path, registry):
        report, seen = self._run(tmp_path, host_context="both", annotator_options={"context_ingest": {"sensitive": True}})
        assert report.metadata["host_context"] == "both"
        assert seen and all(options == {"sensitive": True, "host_context": "both"} for options in seen)

    def test_a_typo_is_a_value_error_before_anything_is_written(self, tmp_path, registry):
        sample = _write_tree(tmp_path)
        scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
        with pytest.raises(ValueError, match="host_context must be one of"):
            run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [], cpus=1, host_context="Plant")
        assert not (sample / step_reports.BGC_ANNOTATE_DIR).exists()

    def test_a_run_with_no_annotator_records_it_too(self, tmp_path, registry):
        report, _ = self._run(tmp_path, host_context="animal")
        assert report.metadata["host_context"] == "animal"
        stored = json.loads((tmp_path / "NC_TEST.1" / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"))
        assert stored["metadata"]["host_context"] == "animal"


class TestTheCliOption:
    def _main(self, monkeypatch, tmp_path, *argv: str) -> dict[str, Any]:
        from funsuite_bgc_np import cli

        sample = _write_tree(tmp_path)
        seen: dict[str, Any] = {}

        def fake_run(scope, out, annotators, **kwargs):
            seen["kwargs"] = kwargs
            return SimpleNamespace(status="annotated", tool_runs=[], metadata={}, step_status=None)

        monkeypatch.setattr(cli, "run_bgc_annotate", fake_run)
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: None)
        cli.main(["bgc-annotate", str(sample), "--annotators", "", "--log-dir", str(tmp_path / "logs"), *argv])
        return seen

    def test_the_default_is_unknown_and_the_flag_reaches_the_runner(self, monkeypatch, tmp_path):
        assert build_parser().parse_args(["bgc-annotate", "x"]).host_context == "unknown"
        assert self._main(monkeypatch, tmp_path / "a")["kwargs"]["host_context"] == "unknown"
        for value in ("plant", "animal", "both", "unknown"):
            assert self._main(monkeypatch, tmp_path / value, "--host-context", value)["kwargs"]["host_context"] == value

    def test_anything_else_is_a_usage_error(self, capsys):
        for value in ("Plant", "mars", ""):
            with pytest.raises(SystemExit) as error:
                build_parser().parse_args(["bgc-annotate", "x", "--host-context", value])
            assert error.value.code == 2
        assert "invalid choice" in capsys.readouterr().err

    def test_the_help_says_what_it_is_and_that_it_is_never_inferred(self):
        parser = build_parser()
        subparsers = next(a for a in parser._actions if a.__class__.__name__ == "_SubParsersAction")
        text = " ".join(subparsers.choices["bgc-annotate"].format_help().split())
        assert "--host-context" in text and "never inferred from the organism or the genome" in text and "humans included" in text
        assert "host context undeclared" in text


class TestTheWebJob:
    KWARGS: dict[str, Any] = dict(
        mining_tools=["antismash"], cpus=2, skip_corefinder=True, skip_bigscape=True, skip_mibig_blast=True,
        starfish_sketch_merge_bp=100, icsbgc_skip_cassis=False, deeppk=False, chamois=False,
    )

    def test_the_job_records_the_host_in_its_parameters(self):
        assert pipeline_runner.job_parameters(**self.KWARGS)["bgc_annotate"]["host_context"] == "unknown"
        for value in hc.HOST_CONTEXTS:
            assert pipeline_runner.job_parameters(**self.KWARGS, host_context=value)["bgc_annotate"]["host_context"] == value
        with pytest.raises(ValueError, match="host_context must be one of"):
            pipeline_runner.job_parameters(**self.KWARGS, host_context="mars")

    def test_the_command_passes_the_flag_only_when_a_host_is_declared(self, tmp_path):
        plain = pipeline_runner.bgc_annotate_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path / "logs", 3, ["context_ingest"])
        unknown = pipeline_runner.bgc_annotate_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path / "logs", 3, ["context_ingest"], host_context="unknown")
        assert "--host-context" not in plain and unknown == plain
        for value in ("plant", "animal", "both"):
            asked = pipeline_runner.bgc_annotate_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path / "logs", 3, ["context_ingest"], host_context=value)
            assert asked[-2:] == ["--host-context", value] and asked[:-2] == plain
        with pytest.raises(ValueError):
            pipeline_runner.bgc_annotate_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path / "logs", 3, [], host_context="mars")

    def test_the_branch_hands_it_to_the_command(self):
        text = (REPO_ROOT / "src" / "funsuite_bgc_np" / "server" / "pipeline_runner.py").read_text(encoding="utf-8")
        assert "host_context=host_context," in text and "self.host_context = host_context" in text and '"host_context": host_context,' in text


class TestSnakemake:
    def test_the_key_is_known_defaults_to_unknown_and_a_bad_value_stops_the_parse(self):
        assert "host_context" in _parse_common({})["BGC_ANNOTATE_CONFIG_KEYS"]
        assert _parse_common({})["_host_context"]() == "unknown"
        for value in hc.HOST_CONTEXTS:
            namespace = _parse_common({"bgc_annotate": {"host_context": value}})
            assert namespace["_host_context"]() == value
            namespace["_check_bgc_annotate"]()
        for bad in ("Plant", "mars", True, 1, ["plant"]):
            with pytest.raises(_WorkflowError, match=r"Unknown host context .*bgc_annotate\.host_context.*Valid choices: \[unknown, plant, animal, both\]"):
                _parse_common({"bgc_annotate": {"host_context": bad}})["_check_bgc_annotate"]()

    def test_the_rule_the_script_and_the_strategy_pass_it_only_when_declared(self, tmp_path, monkeypatch):
        rule = (REPO_ROOT / "workflow" / "rules" / "bgc_annotate.smk").read_text(encoding="utf-8")
        assert "host_context=lambda wildcards: _host_context()," in rule
        script = (REPO_ROOT / "workflow" / "scripts" / "run_bgc_annotate.py").read_text(encoding="utf-8")
        assert 'host_context=str(_param(params, "host_context", "unknown"))' in script and '"--host-context"' in script
        sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
        try:
            from strategies.annotation_strategies import EnsembleAnnotationStrategy
        finally:
            sys.path.pop(0)
        seen: list[list[str]] = []
        monkeypatch.setattr("strategies.annotation_strategies.run_step_command", lambda cmd, **kwargs: seen.append(list(cmd)))
        out = tmp_path / "s" / "bgc_annotate.json"
        for config in ({"timeout_min": 5}, {"timeout_min": 5, "host_context": "unknown"}, {"timeout_min": 5, "host_context": "plant"}):
            EnsembleAnnotationStrategy().annotate(tmp_path / "c.json", out, ["context_ingest"], config=config)
        assert "--host-context" not in seen[0] and seen[1] == seen[0]
        assert seen[2][-2:] == ["--host-context", "plant"] and seen[2][:-2] == seen[0]

    def test_the_shipped_config_names_it_unknown(self):
        config = yaml.safe_load((REPO_ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
        assert config["bgc_annotate"]["host_context"] == "unknown"
        readme = (REPO_ROOT / "config" / "README.md").read_text(encoding="utf-8")
        assert "- `host_context`: where the host of this organism lives" in readme
