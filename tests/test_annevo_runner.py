"""Gene Prediction: ANNEVO's licence notice, installation, opt-out, pre-flight and runner, ``funsuite annevo`` and the strategy ``annevo`` (T557, ``docs/gene_prediction.md`` §4.6).

ANNEVO is under the ANNEVO Non-Commercial License v1.0 (academic institutions and non-profit organizations, non-commercial research). The user decided (2026-10-29, board decision 65
U8 and U18) that it is installed by default, as KOfam is: ``funsuite setup`` prints the licence's grant and commercial-use sentences **before any download**, and
``funsuite setup --skip annevo`` opts out, recorded, so that ``combined`` runs without it and reports ``opted_out`` (T547, T559) and the strategy ``annevo`` refuses to run.

The unit tier installs synthetic files with the real installer (the pins are replaced by the synthetic files' own), runs the pre-flight with stand-in probes and runs FunSuite's side of the
runner's contract against a stand-in ``annotation.py`` in a fake asset root (``tests/gene_prediction_runner_testkit.py``). The integration tier at the end runs the real ANNEVO v2.3.2
(``FUNSUITE_ANNEVO_ENV``, files in ``FUNSUITE_ANNEVO_DIR``) on the T546 synthetic sequence, a poly-A input, an 800 bp input and the 60 kb fragment of *Aspergillus fumigatus* Af293 chromosome
1, shows that a rerun and 1 versus 4 CPUs are byte-identical, shows what changes next to another record, and denies the network to the process by the operating system where the platform allows it.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

import pytest
import yaml

from funsuite_bgc_np import setup_envs, setup_tools
from funsuite_bgc_np.base import STEP_TOOL_ORDER
from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.genome_io import read_gff3_gene_models
from funsuite_bgc_np.consolidation.models import GenePredictorRun
from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.gene_prediction import STRATEGY_TOOLS, annevo as an, strategy_tools
from funsuite_bgc_np.gene_prediction.candidates import candidates_from_models, normalise_gff3
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.runner import CONSOLE_FILE, fasta_text
from funsuite_bgc_np.gene_prediction.strategies import PREDICTOR_RUNNERS, run_single_predictor_strategy, runnable_strategies
from funsuite_bgc_np.pipeline_steps import GENE_PREDICTION
from funsuite_bgc_np.reporting import TimeLimit
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, OPT_OUT_TOOLS, OPTED_OUT, SETUP_STEP_BY_TOOL, required_tools_for_step

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_runner_testkit import (  # noqa: E402
    annevo_gff3,
    policy_at_least,
    fake_annevo_environment,
    make_sequence,
    translate_segments,
    write_scenario,
)

# Gene Prediction always runs starfish's six gene families (T628, board decision 72): the chain is stood in for in every test of this module
pytestmark = pytest.mark.usefixtures("starfish_stand_in")

REPO_ROOT = Path(__file__).resolve().parents[1]
ENVS = REPO_ROOT / "workflow" / "envs"
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "gene_prediction"
REAL = FIXTURES / "real"
SEQID = "SYN000001.1"
SHA256 = re.compile(r"^[0-9a-f]{64}$")
GRANT = "to academic institutions and non-profit organizations to use, copy, and modify this software"


def _conda_pins(spec: Path) -> dict[str, str]:
    pins: dict[str, str] = {}
    for item in yaml.safe_load(spec.read_text(encoding="utf-8"))["dependencies"]:
        if isinstance(item, str) and "=" in item:
            name, version, *_ = item.split("=")
            pins[name] = version
    return pins


# --------------------------------------------------------------------------------------------------------------------
# The pins and the spec say the same thing


class TestThePinsAgreeWithTheSpec:
    def test_conda_pins_equal_the_pre_flight_pins(self):
        pins = _conda_pins(ENVS / "annevo.yaml")
        aliases = {"torch": "pytorch"}
        for dist, wanted in an.ANNEVO_PINNED_VERSIONS.items():
            assert pins.get(aliases.get(dist, dist)) == wanted, dist
        dependencies = yaml.safe_load((ENVS / "annevo.yaml").read_text(encoding="utf-8"))["dependencies"]
        assert pins["python"] == "3.10.22" and "pytorch=2.1.0=cpu_generic_py310*" in dependencies  # the CPU build: Gene Prediction is CPU only (decision T543 D4)
        assert set(an.ANNEVO_PACKAGES) == set(an.ANNEVO_PINNED_VERSIONS)
        assert not (ENVS / "annevo.post-deploy.sh").exists()  # ANNEVO is not a package: its files are fetched by setup

    def test_every_pin_is_a_size_and_a_sha256_and_the_files_are_the_cards(self):
        assert len(an.ANNEVO_FILES) == 13 and an.ANNEVO_MODEL_FILE in an.ANNEVO_FILES and "LICENSE" in an.ANNEVO_FILES and an.ANNEVO_ENTRY_POINT in an.ANNEVO_FILES
        for name, (size, digest) in an.ANNEVO_FILES.items():
            assert isinstance(size, int) and size >= 0 and SHA256.match(digest), name
        # the figures the card recorded, read again at the tag's files on 2026-10-30
        assert an.ANNEVO_FILES[an.ANNEVO_MODEL_FILE] == (58_562_884, "bb0fa9fe9d9dfda3d7c1b8e96560a24bdf1072282bfd14e520c0f1c9c3c80262")
        assert an.ANNEVO_FILES["LICENSE"][1] == "7be49b84b88942a1875d0a02cef455b39a3a31045145babdd53afc7780d7d456"
        assert an.ANNEVO_COMMIT == "37bdd9aa62ddf24fa55941fb827061f7ed49ce53" and an.ANNEVO_TAG == "v2.3.2" == f"v{an.ANNEVO_VERSION}"
        assert an.ANNEVO_RAW_URL.format(path="src/HMM.py") == f"https://raw.githubusercontent.com/xjtu-omics/ANNEVO/{an.ANNEVO_COMMIT}/src/HMM.py"
        # the quirk the card records: the tag is 2.3.2 and the code writes 2.3.1 in its GFF3
        assert an.ANNEVO_SELF_REPORTED_VERSION == "2.3.1" != an.ANNEVO_VERSION

    def test_the_provenance_label_and_the_numbers_a_run_passes(self):
        assert an.annevo_method() == "upstream:annevo@2.3.2"
        assert an.annevo_parameters() == {"lineage": "Fungi", "batch_size": 32, "max_workers": 4, "min_intron_length": 20, "min_prot_length": 100, "genome_size_threshold": 100}
        assert policy_at_least(1, 5, 0) and TOOL_TIMEOUTS_MIN["annevo"] == 1440

    def test_the_notice_quotes_the_licence_and_says_how_to_opt_out(self):
        text = " ".join(an.ANNEVO_NOTICE_LINES)
        assert GRANT in text and "non-commercial research purposes" in text
        assert "may not be used for any commercial purpose" in text and "separate commercial license" in text
        assert "funsuite setup --skip annevo" in text and "never redistributes" in text
        assert "contract research, fee-for-service activities" in text  # the licence's own definition of a commercial use
        # the quoted sentences are the licence's, word for word (the LICENSE the tag carries is pinned by its sha256 above)
        notice = " ".join((REPO_ROOT / "NOTICE").read_text(encoding="utf-8").split())
        assert "ANNEVO Non-Commercial License v1.0" in notice and "pengyuzhang@stu.xjtu.edu.cn" in notice and "funsuite setup --skip annevo" in notice
        licences = " ".join((REPO_ROOT / "docs" / "third_party_licenses.md").read_text(encoding="utf-8").split())
        assert "ANNEVO Non-Commercial License v1.0" in licences and "third_party/annevo/" in licences


# --------------------------------------------------------------------------------------------------------------------
# Registration


class TestTheRegistries:
    def test_a_helper_env_without_the_funsuite_package_built_natively(self):
        spec = TOOL_ENVS["annevo"]
        assert (spec.name, spec.variable, spec.carries_funsuite) == ("funsuite-annevo", "FUNSUITE_ANNEVO_ENV", False)
        assert spec.rosetta is False and spec.macos_file is None and spec.licensed is False  # `licensed` is DTU's own-copy pattern, which this is not
        assert spec.post_deploy is None and spec.path.is_file()
        assert yaml.safe_load(spec.path.read_text(encoding="utf-8"))["name"] == "funsuite-annevo"
        assert (an.ANNEVO_ENV_VAR, an.ANNEVO_ENV_FILE, an.ANNEVO_ENV_NAME) == ("FUNSUITE_ANNEVO_ENV", "workflow/envs/annevo.yaml", "funsuite-annevo")

    def test_a_setup_step_a_pre_flight_name_and_the_opt_out(self):
        assert "annevo" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["annevo"].helpers == ("annevo",)
        assert SETUP_STEP_BY_TOOL["annevo"].licensed is False and OPT_OUT_TOOLS == ("annevo",)
        assert "annevo" in [step.tool for step in setup_tools.setup_plan()] and "annevo" in setup_envs.TOOL_ENVS  # in the default plan: installed by default
        assert setup_tools.DEEP_SHA256_CHECKS["annevo"] is an.annevo_deep_problems

    def test_the_asset_root_follows_its_variable(self, monkeypatch, tmp_path):
        assert an.ANNEVO_DIR_VAR == "FUNSUITE_ANNEVO_DIR"
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "elsewhere"))
        assert an.annevo_root() == (tmp_path / "elsewhere").resolve()
        assert "FUNSUITE_ANNEVO_DIR names this directory" in an.annevo_asset_problems()[0]

    def test_the_variables_have_their_rows_in_the_docs_and_claude_md(self):
        for document in (("docs/installation.md", "docs/setup_assets.md"), ("CLAUDE.md",)):
            text = "".join((REPO_ROOT / name).read_text(encoding="utf-8") for name in document)
            for variable in ("FUNSUITE_ANNEVO_DIR", "FUNSUITE_ANNEVO_ENV"):
                assert variable in text, (document, variable)

    def test_combined_lists_annevo_and_the_single_predictor_strategy_exists(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "root"))
        assert "annevo" in STRATEGY_TOOLS["combined"] and "annevo" in strategy_tools("combined")
        assert strategy_tools("combined")[:4] == ["geneml", "tiberius", "vipsania", "helixer"] and STEP_TOOL_ORDER[GENE_PREDICTION][4] == "annevo"
        assert required_tools_for_step(GENE_PREDICTION, strategy="annevo") == ["annevo", "starfish"] and "annevo" in required_tools_for_step(GENE_PREDICTION, strategy="combined")

    def test_after_an_opt_out_combined_runs_without_annevo_and_the_single_strategy_still_asks_for_it(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "root"))
        an.record_opt_out()
        assert "annevo" not in strategy_tools("combined") and "annevo" not in required_tools_for_step(GENE_PREDICTION, strategy="combined")
        assert required_tools_for_step(GENE_PREDICTION, strategy="annevo") == ["annevo", "starfish"]  # its pre-flight then refuses and says why
        assert "annevo" in STRATEGY_TOOLS["combined"]  # the registry itself is not changed by a host's choice

    def test_bootstrap_annevo_is_a_command_and_setup_takes_skip(self):
        parser = build_parser()
        assert parser.parse_args(["bootstrap-annevo"]).command == "bootstrap-annevo"
        assert parser.parse_args(["setup", "--skip", "annevo"]).skip == "annevo" and parser.parse_args(["setup"]).skip is None


# --------------------------------------------------------------------------------------------------------------------
# No network: the sockets are closed, and nothing a run does before it starts a tool touches one


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError(f"network access attempted: {args!r}")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(urllib.request, "urlopen", refuse)


# --------------------------------------------------------------------------------------------------------------------
# The installation: the notice comes first


@pytest.fixture
def installer(tmp_path, monkeypatch, no_network, capsys):
    """The installer with small pins: thirteen synthetic files served by a stand-in download (no network) that records what had been printed when it was called."""
    files = {name: (b"" if name == "src/__init__.py" else f"synthetic {name}\n".encode() * 3) for name in an.ANNEVO_FILES}

    def pin(data: bytes) -> tuple[int, str]:
        return len(data), hashlib.sha256(data).hexdigest()

    monkeypatch.setattr(an, "ANNEVO_FILES", {name: pin(data) for name, data in files.items()})
    downloads: list[tuple[str, str]] = []

    def download(url, target, size, digest, *, tool, pins_file, reporter=None):  # noqa: ANN001
        downloads.append((url, capsys.readouterr().out))  # what was printed since the last call: the first one holds the notice
        name = url.removeprefix(an.ANNEVO_RAW_URL.format(path=""))
        assert (len(files[name]), hashlib.sha256(files[name]).hexdigest()) == (size, digest) and tool == "annevo"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(files[name])

    monkeypatch.setattr(an, "download_pinned", download)
    return tmp_path / "annevo-root", downloads, files


class TestTheInstallation:
    def test_the_licence_notice_is_printed_before_any_download(self, installer):
        root, downloads, _files = installer
        an.bootstrap_annevo(target_dir=root)
        first_url, printed_before_first = downloads[0]
        assert "NOTICE (ANNEVO licence)" in printed_before_first and GRANT in printed_before_first
        assert "may not be used for any commercial purpose" in printed_before_first and "funsuite setup --skip annevo" in printed_before_first
        assert first_url.startswith("https://raw.githubusercontent.com/xjtu-omics/ANNEVO/37bdd9aa62ddf24fa55941fb827061f7ed49ce53/")

    def test_the_dispatcher_setup_calls_prints_it_too(self, installer, monkeypatch, capsys):
        root, downloads, _files = installer
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(root))
        assert setup_tools.bootstrap_tool("annevo") is True
        assert GRANT in downloads[0][1] and len(downloads) == 13

    def test_bootstrap_installs_the_pinned_files_and_nothing_else(self, installer):
        root, downloads, _files = installer
        assert an.annevo_asset_problems(root) and "funsuite setup --tools annevo" in an.annevo_asset_problems(root)[0]
        an.bootstrap_annevo(target_dir=root)
        assert sorted(url.removeprefix(an.ANNEVO_RAW_URL.format(path="")) for url, _ in downloads) == sorted(an.ANNEVO_FILES)
        assert an.annevo_asset_problems(root, deep=True) == []
        assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()) == sorted([an.ANNEVO_MANIFEST, *an.ANNEVO_FILES])
        manifest = json.loads((root / an.ANNEVO_MANIFEST).read_text())
        assert manifest["commit"] == an.ANNEVO_COMMIT and manifest["tag"] == "v2.3.2" and manifest["self_reported_version"] == "2.3.1" and "Non-Commercial" in manifest["licence"]
        assert an.model_path(root) == root / "saved_model" / "ANNEVO_Fungi.pt"

    def test_bootstrap_is_idempotent_and_repairs_only_what_changed(self, installer):
        root, downloads, _files = installer
        an.bootstrap_annevo(target_dir=root)
        downloads.clear()
        an.bootstrap_annevo(target_dir=root)
        assert downloads == []
        (root / "decoding.py").unlink()
        an.bootstrap_annevo(target_dir=root)
        assert [url.removeprefix(an.ANNEVO_RAW_URL.format(path="")) for url, _ in downloads] == ["decoding.py"] and an.annevo_asset_problems(root, deep=True) == []

    def test_a_run_sizes_the_files_and_setup_compares_the_sha256(self, installer):
        root, _downloads, files = installer
        an.bootstrap_annevo(target_dir=root)
        (root / "src" / "HMM.py").write_bytes(b"x" * len(files["src/HMM.py"]))
        assert an.annevo_asset_problems(root) == []  # a run's pre-flight sizes only
        deep = an.annevo_asset_problems(root, deep=True)
        assert len(deep) == 1 and "does not match the pinned sha256" in deep[0] and "funsuite setup --tools annevo" in deep[0]
        by_key = an.annevo_asset_problems_by_key(root, deep=True)
        assert by_key["code"] and not by_key["model"]

    def test_a_download_that_is_not_the_pinned_file_installs_nothing(self, tmp_path, monkeypatch, no_network):
        from funsuite_bgc_np.gene_prediction import assets

        class Response:
            def __init__(self):
                self.buffer = [b"not the file", b""]

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self, _size):
                return self.buffer.pop(0)

        monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=None: Response())
        monkeypatch.setattr(an, "ANNEVO_FILES", {name: (12, "0" * 64) for name in an.ANNEVO_FILES})
        monkeypatch.setattr(an, "download_pinned", assets.download_pinned)
        with pytest.raises(RuntimeError, match="Review the pins in src/funsuite_bgc_np/gene_prediction/annevo.py"):
            an.bootstrap_annevo(target_dir=tmp_path / "root")
        assert not list((tmp_path / "root").rglob("*.part")) and not an.model_path(tmp_path / "root").exists()


# --------------------------------------------------------------------------------------------------------------------
# The opt-out


class TestTheOptOut:
    def test_the_record_is_written_read_and_cleared(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "root"))
        assert not an.annevo_opted_out() and an.annevo_state() == "not_installed"
        path = an.record_opt_out()
        assert path == tmp_path / "root" / "funsuite_annevo_opted_out.json" and an.annevo_opted_out() and an.annevo_state() == "opted_out"
        record = json.loads(path.read_text())
        assert record["opted_out"] is True and record["recorded_by"] == "funsuite setup --skip annevo" and record["opt_back_in"] == "funsuite setup --tools annevo"
        assert an.clear_opt_out() is True and not an.annevo_opted_out() and an.clear_opt_out() is False

    def test_state_is_installed_when_the_files_pass_and_opted_out_wins_over_it(self, installer, monkeypatch):
        root, _downloads, _files = installer
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(root))
        an.bootstrap_annevo(target_dir=root)
        assert an.annevo_state() == "installed"
        an.record_opt_out()
        assert an.annevo_state() == "opted_out"  # the files stay where they are; they are not used while the record exists

    def test_skip_records_the_choice_and_the_plan_leaves_the_tool_out(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "root"))
        plan = [SETUP_STEP_BY_TOOL["annevo"], SETUP_STEP_BY_TOOL["geneml"]]
        assert setup_tools.resolve_opt_outs(plan, None, ["annevo"], False) == {"annevo"} and an.annevo_opted_out()

    def test_a_plain_setup_keeps_an_earlier_opt_out_and_naming_the_tool_opts_back_in(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "root"))
        plan = [SETUP_STEP_BY_TOOL["annevo"]]
        an.record_opt_out()
        assert setup_tools.resolve_opt_outs(plan, None, None, False) == {"annevo"} and an.annevo_opted_out()  # `funsuite setup`
        assert setup_tools.resolve_opt_outs(plan, ["geneml"], None, False) == {"annevo"} and an.annevo_opted_out()  # `--tools geneml` does not name it
        assert setup_tools.resolve_opt_outs(plan, ["annevo"], None, False) == set() and not an.annevo_opted_out()  # `--tools annevo` asks for it
        assert setup_tools.resolve_opt_outs(plan, None, None, False) == set()

    def test_the_arguments_are_checked(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "root"))
        plan = [SETUP_STEP_BY_TOOL["annevo"]]
        with pytest.raises(ValueError, match="--skip names tiberius, which cannot be opted out of"):
            setup_tools.resolve_opt_outs(plan, None, ["tiberius"], False)
        with pytest.raises(ValueError, match="--skip records a choice: it cannot be combined with --check-only"):
            setup_tools.resolve_opt_outs(plan, None, ["annevo"], True)
        with pytest.raises(ValueError, match="--skip annevo contradicts --tools annevo"):
            setup_tools.resolve_opt_outs(plan, ["annevo"], ["annevo"], False)
        assert not an.annevo_opted_out()  # none of them recorded anything

    def test_a_check_only_audit_reports_but_records_and_clears_nothing(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "root"))
        plan = [SETUP_STEP_BY_TOOL["annevo"]]
        an.record_opt_out()
        assert setup_tools.resolve_opt_outs(plan, ["annevo"], None, True) == set() and an.annevo_opted_out()  # asked for by name, but an audit clears nothing

    def test_setup_with_skip_installs_nothing_records_the_opt_out_and_stays_ok(self, monkeypatch, tmp_path, capsys):
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "root"))
        step = SETUP_STEP_BY_TOOL["annevo"]
        planned: list[Any] = []
        monkeypatch.setattr(setup_tools, "setup_plan", lambda tools=None: [step])
        monkeypatch.setattr(setup_tools, "_setup_tool_envs", lambda active, reporter: planned.append(("envs", [s.tool for s in active])) or {})
        monkeypatch.setattr(setup_tools, "_install_assets", lambda active, report, reporter, **kwargs: planned.append(("assets", [s.tool for s in active])))
        monkeypatch.setattr(setup_tools, "_prebuild_rule_envs", lambda active, reporter: planned.append(("rule_envs", [s.tool for s in active])) or {})
        report = setup_tools.setup_all_tools(skip=["annevo"], snakemake_envs=True)
        out = capsys.readouterr().out
        assert report.ok and report.outcomes["annevo"].state == OPTED_OUT and an.annevo_opted_out()
        assert planned == [("envs", []), ("assets", []), ("rule_envs", [])]  # no environment, no download
        assert "Opted out, skipped: annevo" in out and "Opted out: annevo" in out and "annevo: opted out" in out
        # and a plain run afterwards keeps it
        again = setup_tools.setup_all_tools(check_only=True)
        assert again.ok and again.outcomes["annevo"].state == OPTED_OUT

    def test_setup_with_the_tool_named_installs_it_again(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "root"))
        step = SETUP_STEP_BY_TOOL["annevo"]
        an.record_opt_out()
        seen: list[Any] = []
        monkeypatch.setattr(setup_tools, "setup_plan", lambda tools=None: [step])
        monkeypatch.setattr(setup_tools, "_setup_tool_envs", lambda active, reporter: seen.append([s.tool for s in active]) or {})
        monkeypatch.setattr(setup_tools, "_install_assets", lambda active, report, reporter, **kwargs: seen.append([s.tool for s in active]))
        monkeypatch.setattr(setup_tools, "_prebuild_rule_envs", lambda active, reporter: {})
        monkeypatch.setattr(setup_tools, "_verify_plan", lambda plan, report: None)
        setup_tools.setup_all_tools(tools=["annevo"])
        assert seen == [["annevo"], ["annevo"]] and not an.annevo_opted_out()

    def test_the_cli_passes_skip_to_setup(self, monkeypatch, tmp_path):
        from funsuite_bgc_np import cli

        captured: dict[str, Any] = {}

        def fake(**kwargs: Any):
            captured.update(kwargs)
            return setup_tools.SetupReport(outcomes={})

        monkeypatch.setattr(cli, "setup_all_tools", fake)
        assert main(["setup", "--skip", "annevo", "--log-dir", str(tmp_path / "logs")]) in (0, None)
        assert captured["skip"] == ["annevo"] and captured["tools"] is None
        captured.clear()
        main(["setup", "--log-dir", str(tmp_path / "logs2")])
        assert captured["skip"] is None


# --------------------------------------------------------------------------------------------------------------------
# The pre-flight (stand-in probes)


class TestPreflight:
    def test_without_the_variable_the_message_names_it_and_the_remedy(self, monkeypatch, installer):
        root, _downloads, _files = installer
        monkeypatch.delenv("FUNSUITE_ANNEVO_ENV", raising=False)
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(root))
        an.bootstrap_annevo(target_dir=root)
        status = an.check_annevo_health()
        assert status["ready"] is False and status["binaries"]["annevo_env_python"] is False and all(status["assets"].values())
        assert "FUNSUITE_ANNEVO_ENV" in status["errors"][0] and "funsuite setup --tools annevo" in status["errors"][0]

    def _ready_env(self, monkeypatch, tmp_path, root):
        python = tmp_path / "bin" / "python"
        python.parent.mkdir(exist_ok=True)
        python.write_text("")
        monkeypatch.setenv("FUNSUITE_ANNEVO_ENV", str(tmp_path))
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(root))
        monkeypatch.setattr(an, "module_status", lambda _python, modules: {dist: True for dist in modules.values()})
        monkeypatch.setattr(an, "unmet_requirements", lambda _python, _dist: [])
        monkeypatch.setattr(an, "distribution_version", lambda _python, dist: an.ANNEVO_PINNED_VERSIONS[dist])

    def test_a_ready_installation_passes(self, monkeypatch, tmp_path, installer):
        root, _downloads, _files = installer
        an.bootstrap_annevo(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        status = an.check_annevo_health()
        assert status["ready"] is True and status["errors"] == [] and status["versions"]["torch"] == "2.1.0"

    def test_an_opted_out_user_fails_the_preflight_with_the_opt_out_message(self, monkeypatch, tmp_path, installer):
        root, _downloads, _files = installer
        an.bootstrap_annevo(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        an.record_opt_out()
        status = an.check_annevo_health()
        assert status["ready"] is False and status["opted_out"] is True
        assert "ANNEVO is opted out" in status["errors"][0] and "funsuite setup --tools annevo" in status["errors"][0] and "licence" in status["errors"][0]
        assert an.annevo_deep_problems() == []  # nothing is expected to be installed: setup and --check-only do not report the files of an opted-out tool

    def test_the_gate_of_a_run_refuses_the_opted_out_tool_naming_the_licence(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "root"))
        an.record_opt_out()
        with pytest.raises(RuntimeError, match="ANNEVO is opted out"):
            setup_tools.ensure_tool_ready("annevo")

    def test_a_wrong_version_is_a_failure_naming_the_pin(self, monkeypatch, tmp_path, installer):
        root, _downloads, _files = installer
        an.bootstrap_annevo(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        monkeypatch.setattr(an, "distribution_version", lambda _python, dist: "9.9.9" if dist == "torch" else an.ANNEVO_PINNED_VERSIONS[dist])
        status = an.check_annevo_health()
        assert status["ready"] is False and len(status["errors"]) == 1 and "torch 9.9.9" in status["errors"][0] and "2.1.0 is pinned" in status["errors"][0]

    def test_a_post_release_of_the_pinned_torch_is_the_pinned_release(self, monkeypatch):
        """T658: conda-forge's linux-64 pytorch 2.1.0 (build 3) reports 2.1.0.post3 where the macOS build 0 says 2.1.0: the environment is the pinned one."""
        assert an.same_release("2.1.0", "2.1.0") and an.same_release("2.1.0.post3", "2.1.0") and an.same_release("2.1.0.post12", "2.1.0")
        assert not an.same_release("2.1.1", "2.1.0") and not an.same_release("2.1.0.dev1", "2.1.0") and not an.same_release("2.1.0.post", "2.1.0")
        assert not an.same_release("2.1.00", "2.1.0") and not an.same_release("2.1.0rc1", "2.1.0") and not an.same_release(None, "2.1.0") and not an.same_release("12.1.0.post3", "2.1.0")


    def test_a_deleted_model_fails_the_preflight_with_the_setup_command(self, monkeypatch, tmp_path, installer):
        root, _downloads, _files = installer
        an.bootstrap_annevo(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        an.model_path(root).unlink()
        status = an.check_annevo_health()
        assert status["ready"] is False and status["assets"]["model"] is False and "funsuite setup --tools annevo" in status["errors"][0]

    def test_a_missing_package_and_an_unmet_requirement_are_failures(self, monkeypatch, tmp_path, installer):
        root, _downloads, _files = installer
        an.bootstrap_annevo(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        monkeypatch.setattr(an, "module_status", lambda _python, modules: {dist: dist != "numba" for dist in modules.values()})
        status = an.check_annevo_health()
        assert status["ready"] is False and "numba" in status["errors"][0] and "annevo.yaml" in status["errors"][0]
        monkeypatch.setattr(an, "module_status", lambda _python, modules: {dist: True for dist in modules.values()})
        monkeypatch.setattr(an, "unmet_requirements", lambda _python, _dist: ["pyDeprecate (not installed)"])
        assert "requirements of torchmetrics and bcbio-gff are not met" in an.check_annevo_health()["errors"][0]

    def test_setup_and_check_only_also_compare_the_sha256(self, monkeypatch, tmp_path, installer):
        root, _downloads, files = installer
        an.bootstrap_annevo(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        an.model_path(root).write_bytes(b"x" * len(files[an.ANNEVO_MODEL_FILE]))
        assert setup_tools.check_tool_health("annevo")["ready"] is True  # the run's pre-flight sizes the files
        verified = setup_tools.verify_tool(SETUP_STEP_BY_TOOL["annevo"])  # setup and --check-only compare the bytes
        assert verified["ready"] is False and "does not match the pinned sha256" in verified["errors"][-1]


# --------------------------------------------------------------------------------------------------------------------
# Fixtures of the runner


def _write_fasta(directory: Path, sequence: str, seqid: str = SEQID, name: str = "input.fa") -> Path:
    path = directory / name
    path.write_text(f">{seqid} test input\n{sequence}\n", encoding="utf-8")
    return path


@pytest.fixture
def sequence_and_genes():
    return make_sequence()


@pytest.fixture
def guard(tmp_path, sequence_and_genes):
    sequence, _genes = sequence_and_genes
    return check_single_sequence_input(_write_fasta(tmp_path, sequence), 1_192_580)


@pytest.fixture
def fake(tmp_path, monkeypatch, sequence_and_genes):
    """A fake helper environment (FUNSUITE_ANNEVO_ENV), a fake asset root whose ``annotation.py`` is the stand-in, the files' pins replaced by the fakes' own, and a scenario writer."""
    prefix, root = fake_annevo_environment(tmp_path)
    monkeypatch.setenv("FUNSUITE_ANNEVO_ENV", str(prefix))
    monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(root))
    pins = {}
    for name in an.ANNEVO_FILES:
        path = root / name
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(f"stand-in {name}".encode())
        pins[name] = (path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
    monkeypatch.setattr(an, "ANNEVO_FILES", pins)
    calls = tmp_path / "calls.jsonl"
    scenario_file = tmp_path / "scenario.json"
    monkeypatch.setenv("FAKE_PREDICTOR_SCENARIO", str(scenario_file))
    sequence, genes = sequence_and_genes

    class Fake:
        env = prefix
        asset_root = root
        call_log = calls

        @staticmethod
        def scenario(**changes: Any) -> Path:
            scenario: dict[str, Any] = {
                "tool": "annevo",
                "calls": str(calls),
                "gff3": annevo_gff3(SEQID, len(sequence), genes),
                "console": "Prediction window/flank=(30720, 5120), overlap_pred=False\nModel loading\nThe gene annotation took 0.1 seconds\n",
            }
            scenario.update(changes)
            return write_scenario(scenario_file, **scenario)

        @staticmethod
        def calls_made() -> list[dict[str, Any]]:
            return [json.loads(line) for line in calls.read_text().splitlines()] if calls.is_file() else []

    return Fake


def limit(minutes: float = 5) -> TimeLimit:
    return TimeLimit.start("annevo", minutes, tool="ANNEVO (test)")


def run(guard_result, out: Path, *, cpus: int = 2, minutes: float = 5, required: bool = True):
    return an.run_annevo(guard_result, out, cpus=cpus, limit=limit(minutes), required=required)


# --------------------------------------------------------------------------------------------------------------------
# The command, the header and the candidates


class TestTheCommand:
    def test_the_command_is_the_entry_point_with_the_pinned_model_and_nothing_else(self):
        command = an.annevo_python_command(Path("/env/bin/python"), Path("/out/input/s.fa"), Path("/out/raw/annevo"), Path("/assets"), an.annevo_parameters(), 6)
        assert command == [
            "/env/bin/python", "-I", "/assets/annotation.py", "-g", "/out/input/s.fa", "-m", "/assets/saved_model/ANNEVO_Fungi.pt", "-l", "Fungi",
            "-o", "/out/raw/annevo/annevo.gff3", "-t", "6", "--num_workers", "4", "--tmp_path", "/out/raw/annevo/tmp",
            "--batch_size", "32", "--min_intron_length", "20", "--min_prot_length", "100", "-s", "100",
        ]  # fmt: skip
        assert "--overlap_pred" not in command and "--show_log" not in command

    def test_the_flags_are_the_ones_annotation_py_has(self):
        """Read from ``annotation.py`` at the tag: -g, -m, -l, -o, -t, -s, --tmp_path, --batch_size, --num_workers, --min_intron_length, --min_prot_length."""
        accepted = {"-g", "-m", "-l", "-o", "-t", "-s", "--tmp_path", "--batch_size", "--num_workers", "--min_intron_length", "--min_prot_length"}
        command = an.annevo_python_command(Path("/p"), Path("/s.fa"), Path("/r"), Path("/a"), an.annevo_parameters(), 1)
        assert {part for part in command[3:] if part.startswith("-")} == accepted

    @pytest.mark.parametrize(("cpus", "workers"), [(1, 1), (2, 2), (4, 4), (16, 4)])
    def test_the_workers_follow_the_cpus_up_to_the_cap_and_there_is_always_one(self, cpus, workers):
        """``DataLoader`` is built with ``persistent_workers``, which needs at least one worker (measured: ``--num_workers 0`` is a ValueError)."""
        command = an.annevo_python_command(Path("/p"), Path("/s.fa"), Path("/r"), Path("/a"), an.annevo_parameters(), cpus)
        assert command[command.index("--num_workers") + 1] == str(workers) and command[command.index("-t") + 1] == str(cpus)

    def test_the_temporary_directory_is_short_enough_for_torchs_socket(self, monkeypatch):
        monkeypatch.setattr(an.tempfile, "gettempdir", lambda: "/var/folders/_y/0jmdjc71215bgpf6m_0q3l_w0000gn/T")
        assert str(an.short_temp_directory()) == "/var/folders/_y/0jmdjc71215bgpf6m_0q3l_w0000gn/T"
        monkeypatch.setattr(an.tempfile, "gettempdir", lambda: "/private/tmp/claude-501/-Users-alexandre/" + "x" * 80)
        assert str(an.short_temp_directory()) == "/tmp"
        # the socket path torch_shm_manager makes: <dir>/torch-shm-dir-XXXXXX/manager.sock, under macOS' limit of 104 bytes
        assert len(f"{an.short_temp_directory()}/torch-shm-dir-XXXXXX/manager.sock") < 104


class TestTheGff3:
    def test_a_real_header_is_read(self):
        """The first lines of the GFF3 ANNEVO v2.3.2 wrote for the 60 kb fragment of Af293 chromosome 1 (2026-10-30)."""
        assert an.self_reported_version(REAL / "annevo_real_60kb_head.txt") == "2.3.1"

    def test_a_file_without_the_header_line_has_no_version(self, tmp_path):
        path = tmp_path / "x.gff3"
        path.write_text("# something else\nSEQ\tANNEVO\tgene\t1\t2\t0.9\t+\t.\tID=g\n")
        assert an.self_reported_version(path) is None
        path.write_text("SEQ\tANNEVO\tgene\t1\t2\t0.9\t+\t.\tID=g\n")
        assert an.self_reported_version(path) is None

    def test_the_directive_goes_first_and_nothing_else_changes(self, tmp_path, sequence_and_genes):
        sequence, genes = sequence_and_genes
        raw = tmp_path / "raw.gff3"
        raw.write_text(annevo_gff3(SEQID, len(sequence), genes))
        assert not raw.read_text().startswith("##gff-version")
        fixed = an.gff3_with_version_directive(raw, tmp_path / "fixed.gff3")
        lines = fixed.read_text().splitlines()
        assert lines[0] == "##gff-version 3" and "\n".join(lines[1:]) + "\n" == raw.read_text()

    def test_the_candidates_carry_the_gene_score_and_translate_to_the_known_proteins(self, tmp_path, sequence_and_genes):
        sequence, genes = sequence_and_genes
        raw = tmp_path / "raw.gff3"
        raw.write_text(annevo_gff3(SEQID, len(sequence), genes, score=0.87))
        assert an.transcript_scores(raw) == {f"{SEQID}-g1.t1": 0.87, f"{SEQID}-g2.t1": 0.87}
        directive = an.gff3_with_version_directive(raw, tmp_path / "d.gff3")
        assert len(read_gff3_gene_models(directive).cds_groups) == 4  # as written, every exon is a CDS of its own for FunSuite's reader (T409)
        normalised = normalise_gff3(directive, tmp_path / "annevo.gff3", tool="ANNEVO")
        models = read_gff3_gene_models(normalised.path)
        found = candidates_from_models(models, tool="annevo", method="upstream:annevo@2.3.2", seqid=SEQID, length=len(sequence), source=normalised.path, scores=an.transcript_scores(raw))
        assert [(c.candidate_id, c.gene_id, c.strand, c.score) for c in found] == [(f"{SEQID}-g1.t1", f"{SEQID}-g1", 1, 0.87), (f"{SEQID}-g2.t1", f"{SEQID}-g2", -1, 0.87)]
        for candidate, gene in zip(found, genes, strict=True):
            assert translate_segments(sequence, candidate.strand, [(s.start, s.end) for s in candidate.segments]) == gene.protein


# --------------------------------------------------------------------------------------------------------------------
# The run


class TestTheRun:
    def test_a_run_answers_with_the_candidates_and_the_files(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        result = run(guard, out, cpus=3)
        assert result.answered and result.transcripts == 2 and result.genes == 2 and len(result.candidates) == 2
        raw = out / "raw" / "annevo"
        for name in ("annevo.gff3", CONSOLE_FILE):
            assert (raw / name).is_file(), name
        for name in ("annevo.gff3", "annevo.tsv", "annevo.run.json"):
            assert (out / "candidates" / name).is_file(), name
        assert not (raw / "annevo.gff3").read_text().startswith("##gff-version")  # ANNEVO's own file is kept as written
        normalised = (out / "candidates" / "annevo.gff3").read_text()
        assert normalised.startswith("##gff-version 3\n") and f"ID={SEQID}-g1.t1_CDS;" in normalised
        assert not (raw / "tmp").exists() and not (out / "candidates" / "annevo.directive.gff3").exists()
        assert set(result.files) >= {"sequence", "raw_gff3", "normalised_gff3", "candidates_tsv", "run_json"}
        assert [c.score for c in result.candidates] == [0.9, 0.9]

    def test_the_sequence_is_the_guards_uppercased_one(self, tmp_path, fake, guard):
        fake.scenario()
        run(guard, tmp_path / "out")
        (call,) = fake.calls_made()
        assert call["sequence"]["sequence"].endswith(f"{SEQID}.fa") and call["sequence"]["text"] == fasta_text(guard.record_id, guard.sequence)

    def test_the_run_record_is_the_reports_and_carries_both_versions(self, tmp_path, fake, guard):
        fake.scenario()
        result = run(guard, tmp_path / "out", cpus=3)
        record = result.run
        assert isinstance(record, GenePredictorRun)
        assert (record.tool, record.label, record.role, record.state, record.required) == ("annevo", "ANNEVO", "predictor", "answered", True)
        assert record.method == "upstream:annevo@2.3.2" and record.version == "2.3.2" and record.commit == an.ANNEVO_COMMIT
        assert record.model_name == "ANNEVO_Fungi" and record.model_sha256 == an.ANNEVO_FILES[an.ANNEVO_MODEL_FILE][1]
        assert record.genes_called == 2 and record.raw_dir == "raw/annevo" and record.wall_time_s is not None
        facts = record.parameters
        assert (facts["tag"], facts["self_reported_version"]) == ("v2.3.2", "2.3.1")  # the card: both versions are recorded
        assert (facts["lineage"], facts["batch_size"], facts["min_intron_length"], facts["min_prot_length"], facts["overlap_pred"]) == ("Fungi", 32, 20, 100, False)
        assert (facts["decoding_processes"], facts["num_workers"], facts["transcripts"], facts["genes"], facts["input_format"]) == (3, 3, 2, 2, "fasta")
        assert facts["normalisation"]["gff_version_directive_added"] is True and facts["normalisation"]["cds_lines_given_a_transcript_id"] == 4
        assert "tag v2.3.2 (self-reported v2.3.1)" in (record.note or "")
        assert GenePredictorRun.model_validate(json.loads(json.dumps(record.model_dump(mode="json")))) == record

    def test_the_process_environment(self, tmp_path, fake, guard):
        fake.scenario(tmp_leftover=True)
        out = tmp_path / "out"
        run(guard, out, cpus=3)
        (call,) = fake.calls_made()
        raw = out / "raw" / "annevo"
        env = call["env"]
        assert env["PATH"].split(os.pathsep)[0] == str(fake.env / "bin") and "PYTHONPATH" not in env and "PYTHONHOME" not in env
        assert env["OMP_NUM_THREADS"] == "3" and env["MKL_NUM_THREADS"] == "3" and env["NUMBA_NUM_THREADS"] == "3"
        assert env["TMPDIR"] == str(an.short_temp_directory()) and str(raw) not in env["TMPDIR"]  # never the run directory: torch_shm_manager's socket path
        assert call["argv"][call["argv"].index("--tmp_path") + 1] == str(raw / "tmp") and not (raw / "tmp").exists()  # ANNEVO's intermediate directory is removed
        assert call["cwd"] in (str(raw), str(raw.resolve())) and call["argv"][0] == "-g" and call["argv"][call["argv"].index("-m") + 1] == str(fake.asset_root / "saved_model" / "ANNEVO_Fungi.pt")

    def test_a_rerun_holds_only_its_own_files_and_its_outputs_are_identical(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        run(guard, out)
        first = {p: p.read_bytes() for p in (out / "candidates").glob("annevo.*") if p.suffix != ".json"}
        (out / "raw" / "annevo" / "stale.txt").write_text("from an earlier run")
        assert run(guard, out).answered and not (out / "raw" / "annevo" / "stale.txt").exists()
        assert {p: p.read_bytes() for p in (out / "candidates").glob("annevo.*") if p.suffix != ".json"} == first

    def test_cpus_one_and_many_give_identical_outputs(self, tmp_path, fake, guard):
        """Decision 17: the number of CPUs never changes what is written (the real tool is checked in the integration tier)."""
        fake.scenario()
        outputs = {}
        for cpus in (1, 4):
            out = tmp_path / f"cpus{cpus}"
            run(guard, out, cpus=cpus)
            outputs[cpus] = {
                str(p.relative_to(out)): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file() and p.name not in (CONSOLE_FILE, "annevo.run.json")
            }
        assert outputs[1] == outputs[4]
        assert [call["argv"][call["argv"].index("-t") + 1] for call in fake.calls_made()] == ["1", "4"]

    def test_the_run_opens_no_connection(self, tmp_path, fake, guard, no_network):
        fake.scenario()
        assert run(guard, tmp_path / "out").answered

    def test_no_gene_is_an_answer_a_gff3_with_its_header_only(self, tmp_path, fake, guard):
        fake.scenario(gff3=annevo_gff3(SEQID, 3000, []))
        result = run(guard, tmp_path / "out")
        assert result.answered and result.candidates == () and result.run.genes_called == 0


class TestFailures:
    def _failed(self, result, *needles: str):
        assert not result.answered and result.run.state == "failed" and result.candidates == ()
        for needle in needles:
            assert needle in result.reason, (needle, result.reason)
        assert result.run.required is True and result.run.method == "upstream:annevo@2.3.2" and result.run.genes_called is None
        return result

    def test_an_opted_out_user_gets_a_failed_run_saying_so_and_nothing_starts(self, tmp_path, fake, guard):
        fake.scenario()
        an.record_opt_out()
        self._failed(run(guard, tmp_path / "out"), "ANNEVO is opted out", "funsuite setup --tools annevo")
        assert fake.calls_made() == []

    def test_a_non_zero_exit_fails_the_run_with_the_last_lines(self, tmp_path, fake, guard):
        fake.scenario(exit=1, console="RuntimeError: no response from torch_shm_manager\n")
        self._failed(run(guard, tmp_path / "out"), "exited with status 1", "torch_shm_manager")
        assert json.loads((tmp_path / "out" / "candidates" / "annevo.run.json").read_text())["run"]["state"] == "failed"
        assert not (tmp_path / "out" / "raw" / "annevo" / "tmp").exists()

    def test_the_time_limit_kills_the_run_and_names_its_key(self, tmp_path, fake, guard):
        fake.scenario(sleep=30)
        self._failed(run(guard, tmp_path / "out", minutes=0.02), "did not finish within its time limit", "was stopped")

    def test_a_header_that_names_another_version_fails_the_run(self, tmp_path, fake, guard, sequence_and_genes):
        sequence, genes = sequence_and_genes
        fake.scenario(gff3=annevo_gff3(SEQID, len(sequence), genes, version="2.4.0"))
        result = self._failed(run(guard, tmp_path / "out"), "version '2.4.0'", "the code that ran is not the pinned one")
        assert result.run.parameters["self_reported_version"] == "2.4.0"

    def test_a_gff3_without_the_version_line_fails_the_run(self, tmp_path, fake, guard, sequence_and_genes):
        sequence, genes = sequence_and_genes
        fake.scenario(gff3=annevo_gff3(SEQID, len(sequence), genes, header=False))
        self._failed(run(guard, tmp_path / "out"), "version None")

    def test_a_missing_gff3_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(gff3=None)
        self._failed(run(guard, tmp_path / "out"), "wrote no GFF3")

    def test_a_transcript_on_another_sequence_fails_the_run(self, tmp_path, fake, guard, sequence_and_genes):
        sequence, genes = sequence_and_genes
        fake.scenario(gff3=annevo_gff3("OTHER.1", len(sequence), genes))
        self._failed(run(guard, tmp_path / "out"), "not on the input sequence")

    def test_a_changed_file_fails_the_run_naming_the_setup_command_before_it_starts(self, tmp_path, fake, guard):
        fake.scenario()
        (fake.asset_root / "src" / "HMM.py").write_bytes(b"x" * (fake.asset_root / "src" / "HMM.py").stat().st_size)  # the pinned size, another content
        result = self._failed(run(guard, tmp_path / "out"), "The ANNEVO files are not the pinned ones", "src/HMM.py")
        assert "funsuite setup --tools annevo" in result.reason and fake.calls_made() == []

    def test_a_missing_file_is_a_failed_run_naming_the_setup_command(self, tmp_path, fake, guard):
        fake.scenario()
        an.model_path(fake.asset_root).unlink()
        result = self._failed(run(guard, tmp_path / "out"), "ANNEVO is not installed")
        assert "funsuite setup --tools annevo" in result.reason and fake.calls_made() == []

    def test_an_unset_environment_is_a_failed_run_naming_the_setup_command(self, tmp_path, guard, monkeypatch):
        monkeypatch.delenv("FUNSUITE_ANNEVO_ENV", raising=False)
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "root"))
        result = run(guard, tmp_path / "out")
        assert not result.answered and "funsuite setup --tools annevo" in result.reason and "FUNSUITE_ANNEVO_ENV" in result.reason

    def test_a_required_flag_is_recorded(self, tmp_path, fake, guard):
        fake.scenario(exit=1)
        assert run(guard, tmp_path / "out", required=False).run.required is False


# --------------------------------------------------------------------------------------------------------------------
# The strategy, the command and the Snakemake side


class TestTheStrategy:
    def test_annevo_is_a_single_predictor_strategy_that_can_run(self):
        assert "annevo" in runnable_strategies() and PREDICTOR_RUNNERS["annevo"] is an.run_annevo

    def test_the_strategy_marks_its_predictor_required(self, tmp_path, fake, guard):
        fake.scenario()
        result = run_single_predictor_strategy("annevo", guard, tmp_path / "out", cpus=2, limit=limit())
        assert result.answered and result.run.required is True

    def test_the_strategy_refuses_to_run_when_annevo_is_not_installed(self, tmp_path, guard, monkeypatch):
        monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "empty-root"))
        monkeypatch.setenv("FUNSUITE_ANNEVO_ENV", str(tmp_path / "no-env"))
        result = run_single_predictor_strategy("annevo", guard, tmp_path / "out", cpus=2, limit=limit())
        assert not result.answered and "funsuite setup --tools annevo" in result.reason

    def test_the_strategy_refuses_to_run_after_an_opt_out(self, tmp_path, fake, guard):
        fake.scenario()
        an.record_opt_out()
        result = run_single_predictor_strategy("annevo", guard, tmp_path / "out", cpus=2, limit=limit())
        assert not result.answered and "ANNEVO is opted out" in result.reason and fake.calls_made() == []


class TestTheCommands:
    def _main(self, capsys, tmp_path, *argv: str):
        logs = tmp_path / f"logs{len(list(tmp_path.glob('logs*')))}"
        code = main([*argv, "--log-dir", str(logs)])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    @pytest.fixture
    def _preflight(self, monkeypatch):
        from funsuite_bgc_np import cli

        self.checked: list[str] = []
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, **kwargs: self.checked.append(tool))

    def test_funsuite_annevo_runs_the_predictor_and_writes_the_candidates(self, capsys, tmp_path, fake, _preflight):
        fake.scenario()
        out = tmp_path / "out"
        source = _write_fasta(tmp_path, make_sequence()[0])
        code, stdout, stderr = self._main(capsys, tmp_path, "annevo", "--assembly", str(source), "--output-dir", str(out), "--cpus", "2")
        assert code == 0, stderr
        assert self.checked == ["annevo"]
        assert "Step 0/5 — Gene Prediction" in stdout and "ANNEVO 2.3.2 proposed 2 transcript(s) in 2 gene(s)" in stdout
        assert "tag v2.3.2 (self-reported v2.3.1)" in stdout and "upstream:annevo@2.3.2" in stdout
        assert (out / "candidates" / "annevo.tsv").is_file() and (out / "raw" / "annevo" / "annevo.gff3").is_file()

    def test_gene_prediction_with_the_strategy_annevo_runs_the_same_predictor(self, capsys, tmp_path, fake, _preflight):
        fake.scenario()
        out = tmp_path / "out"
        source = _write_fasta(tmp_path, make_sequence()[0])
        code, stdout, _ = self._main(capsys, tmp_path, "gene-prediction", "--assembly", str(source), "--output-dir", str(out), "--strategy", "annevo", "--sample-id", "Sample7")
        assert code == 0 and self.checked == ["annevo", "starfish"] and "2 transcript(s) in 2 gene(s)" in stdout
        # T551's gate and outputs (the way geneML and Tiberius plug in): one intact representative per gene, locus tags, the files BGC Mining reads and the report
        from Bio import SeqIO

        from funsuite_bgc_np.consolidation.models import GenePredictionReport

        assert "Kept 2 intact gene model(s) of 2 candidate transcript(s) in 2 gene(s); rejected 0 (none)" in stdout and "Step 0/5 complete — Gene Prediction" in stdout
        assert sorted(path.name for path in out.glob("*")) == ["Sample7.faa", "Sample7.gbk", "Sample7.gff3", "candidates", "evidence", "gene_prediction.json", "input", "raw", "rejected_models.tsv", "starfish"]  # starfish always runs (T628)
        report = GenePredictionReport.model_validate_json((out / "gene_prediction.json").read_text(encoding="utf-8"))
        assert report.strategy == "annevo" and [g.locus_tag for g in report.genes] == ["SYN000001.1_g00010", "SYN000001.1_g00020"]
        assert [(r.tool, r.state) for r in report.predictors] == [("annevo", "answered"), ("starfish", "answered")] and report.step_status is not None and report.step_status.level == "complete"
        record = SeqIO.read(str(out / "Sample7.gbk"), "genbank")
        assert sorted(f.qualifiers["translation"][0] for f in record.features if f.type == "CDS") == sorted(gene.protein for gene in make_sequence()[1])

    def test_an_opted_out_user_cannot_run_annevo_and_the_pre_flight_says_why(self, capsys, tmp_path, fake):
        fake.scenario()
        an.record_opt_out()
        source = _write_fasta(tmp_path, make_sequence()[0])
        with pytest.raises(RuntimeError, match="ANNEVO is opted out"):
            main(["annevo", "--assembly", str(source), "--output-dir", str(tmp_path / "out"), "--log-dir", str(tmp_path / "logs")])
        assert fake.calls_made() == []

    def test_the_command_takes_its_time_limit_from_the_table(self):
        assert build_parser().parse_args(["annevo", "f", "--output-dir", "o"]).timeout_min == TOOL_TIMEOUTS_MIN["annevo"]

    def test_the_standalone_command_needs_one_input_and_an_output_dir(self, capsys, tmp_path):
        for argv in (["annevo"], ["annevo", "--assembly", "x.fa"], ["annevo", "folder", "--assembly", "x.fa", "--output-dir", "o"]):
            with pytest.raises(SystemExit) as stop:
                main([*argv, "--log-dir", str(tmp_path / "l")])
            assert stop.value.code == 2
            capsys.readouterr()


class TestTheWorkflowSide:
    @pytest.fixture(autouse=True)
    def _scripts_on_the_path(self, monkeypatch):
        monkeypatch.syspath_prepend(str(REPO_ROOT / "workflow" / "scripts"))

    def test_the_adapter_and_the_strategy_are_registered(self):
        from factory import StrategyFactory, ToolAdapterFactory

        assert "annevo" in ToolAdapterFactory.list_tools() and "annevo" in StrategyFactory.list_gene_prediction_strategies()
        assert StrategyFactory.get_gene_prediction_strategy("annevo").name == "annevo"

    def test_the_adapter_runs_funsuite_annevo_and_the_cli_accepts_what_it_emits(self, tmp_path):
        from unittest import mock

        from factory import ToolAdapterFactory

        adapter = ToolAdapterFactory.get_adapter("annevo", timeout_min=45)
        source = tmp_path / "starship.fa"
        source.write_text(">s\nACGT\n")
        with mock.patch.object(adapter, "_execute_command") as execute:
            result = adapter.run(source, tmp_path / "out", config={"max_sequence_bp": 5000}, threads=3, log_file=tmp_path / "logs" / "annevo.log")
        command = execute.call_args.args[0]
        assert command[:3] == ["funsuite", "annevo", "--assembly"] and command[-2:] == ["--log-dir", str(tmp_path / "logs")]
        args = build_parser().parse_args(command[1:])
        assert (args.command, args.cpus, args.timeout_min, args.max_sequence_bp, args.assembly) == ("annevo", 3, 45.0, 5000, str(source))
        assert result == tmp_path / "out" / "candidates" / "annevo.tsv"

    def test_the_strategy_runs_funsuite_gene_prediction_with_its_name(self, tmp_path):
        from unittest import mock

        from factory import StrategyFactory

        strategy = StrategyFactory.get_gene_prediction_strategy("annevo")
        source = tmp_path / "starship.fa"
        source.write_text(">s\nACGT\n")
        with mock.patch("strategies.base.run_logged_command", return_value=0) as run_logged:
            result = strategy.predict(source, tmp_path / "out", config={"timeout_min": 30}, threads=2, log_file=tmp_path / "logs" / "gp.log")
        command = run_logged.call_args.args[0]
        assert command[:3] == ["funsuite", "gene-prediction", "--assembly"] and command[command.index("--strategy") + 1] == "annevo"
        args = build_parser().parse_args(command[1:])
        assert (args.command, args.strategy, args.cpus, args.timeout_min) == ("gene-prediction", "annevo", 2, 30.0)
        assert result == tmp_path / "out" / "candidates" / "annevo.tsv"


# --------------------------------------------------------------------------------------------------------------------
# The integration tier: the real ANNEVO v2.3.2 in its helper environment
#
# `FUNSUITE_ANNEVO_ENV` names the environment `funsuite setup --tools annevo` creates and `FUNSUITE_ANNEVO_DIR` the files it installs. The sequences are small on purpose (the 6 kb
# synthetic fixture, a poly-A input, an 800 bp input, and the 60 kb fragment of Af293 chromosome 1, about 20 s).


@pytest.fixture(scope="module")
def real_annevo():
    if not os.environ.get("FUNSUITE_ANNEVO_ENV"):
        pytest.skip("FUNSUITE_ANNEVO_ENV is not set: run `funsuite setup --tools annevo` and activate the environment afresh")
    from funsuite_bgc_np.setup_tools import check_tool_health

    health = check_tool_health("annevo")
    if not health["ready"]:
        pytest.skip(f"ANNEVO is not ready: {health['errors']}")


def _guard_of(path: Path):
    result = check_single_sequence_input(path, 1_192_580)
    assert result.accepted, result.messages()
    return result


def _outputs(out: Path) -> dict[str, bytes]:
    names = [out / "raw" / "annevo" / "annevo.gff3", out / "candidates" / "annevo.gff3", out / "candidates" / "annevo.tsv"]
    return {p.name + ("" if p.parent.name == "annevo" else ".normalised"): p.read_bytes() for p in names if p.is_file()}


_REAL_RUNS: dict[int, Path] = {}


def _real_run(tmp_path_factory, cpus: int) -> Path:
    if cpus not in _REAL_RUNS:
        out = tmp_path_factory.mktemp(f"annevo_cpus{cpus}") / "out"
        result = an.run_annevo(_guard_of(REAL / "af293_chr1_frag60k.fasta"), out, cpus=cpus, limit=limit(30))
        assert result.answered, result.reason
        _REAL_RUNS[cpus] = out
    return _REAL_RUNS[cpus]


@pytest.mark.integration
class TestTheRealAnnevo:
    def test_the_60_kb_fragment_runs_and_its_candidates_translate_with_the_pinned_version(self, tmp_path_factory, real_annevo):
        out = _real_run(tmp_path_factory, 4)
        record = json.loads((out / "candidates" / "annevo.run.json").read_text())
        facts = record["run"]["parameters"]
        assert (facts["tag"], facts["self_reported_version"], facts["lineage"]) == ("v2.3.2", "2.3.1", "Fungi")
        assert facts["genes"] == 16 and facts["transcripts"] == 16 and record["candidates"] == 16
        assert record["run"]["method"] == "upstream:annevo@2.3.2" and record["run"]["model_sha256"] == an.ANNEVO_FILES[an.ANNEVO_MODEL_FILE][1]
        guard_result = _guard_of(REAL / "af293_chr1_frag60k.fasta")
        raw = (out / "raw" / "annevo" / "annevo.gff3").read_text()
        assert not raw.startswith("##gff-version") and (out / "candidates" / "annevo.gff3").read_text().startswith("##gff-version 3\n")
        models = read_gff3_gene_models(out / "candidates" / "annevo.gff3")
        found = candidates_from_models(
            models, tool="annevo", method="upstream:annevo@2.3.2", seqid=guard_result.record_id, length=guard_result.length, source=out / "candidates" / "annevo.gff3",
            scores=an.transcript_scores(out / "raw" / "annevo" / "annevo.gff3"),
        )  # fmt: skip
        assert len(found) == 16 and all(0 < c.score <= 1 for c in found if c.score is not None) and all(c.score is not None for c in found)
        assert not (out / "raw" / "annevo" / "tmp").exists()

    def test_a_rerun_is_identical_and_so_are_one_and_four_cpus(self, tmp_path_factory, real_annevo):
        four = _outputs(_real_run(tmp_path_factory, 4))
        one = _outputs(_real_run(tmp_path_factory, 1))
        again = tmp_path_factory.mktemp("annevo_again") / "out"
        assert an.run_annevo(_guard_of(REAL / "af293_chr1_frag60k.fasta"), again, cpus=4, limit=limit(30)).answered
        assert set(four) == {"annevo.gff3", "annevo.gff3.normalised", "annevo.tsv.normalised"}
        assert one == four, "1 CPU differs from 4 (decision 17)"
        assert _outputs(again) == four, "a rerun differs"

    def test_a_run_dir_with_a_long_path_does_not_break_torchs_shared_memory_socket(self, tmp_path, real_annevo):
        """The first real run failed with ``no response from torch_shm_manager`` because TMPDIR was the run directory: the socket path exceeded macOS' 104 bytes."""
        deep = tmp_path.joinpath(*["a-directory-with-a-long-name"] * 4)
        deep.mkdir(parents=True)
        result = an.run_annevo(_guard_of(FIXTURES / "synthetic_single.fasta"), deep / "out", cpus=2, limit=limit(10))
        assert result.answered, result.reason
        assert len(str(deep / "out" / "raw" / "annevo" / "tmp")) > 100

    def test_the_genes_of_a_record_do_not_change_next_to_another_record(self, tmp_path_factory, tmp_path, real_annevo):
        from Bio.Seq import Seq

        from funsuite_bgc_np.gene_prediction.runner import predictor_environment

        fragment = _guard_of(REAL / "af293_chr1_frag60k.fasta")
        two = tmp_path / "two.fa"
        two.write_text(fasta_text(fragment.record_id, fragment.sequence) + fasta_text("other_record", str(Seq(fragment.sequence[:30_000]).reverse_complement())))
        raw = tmp_path / "raw"
        (raw / "tmp").mkdir(parents=True)
        python = an.annevo_env_python()
        assert python is not None
        command = an.annevo_python_command(python, two, raw, an.annevo_root(), an.annevo_parameters(), 4)
        done = subprocess.run(
            command, env=predictor_environment(python.parent, 4, {"TMPDIR": str(an.short_temp_directory())}), cwd=raw, capture_output=True, text=True, timeout=1800
        )  # fmt: skip
        assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]

        def structures(gff3: Path, seqid: str) -> list[tuple]:
            rows = [line.split("\t") for line in gff3.read_text().splitlines() if line and not line.startswith("#")]
            return [(c[2], int(c[3]), int(c[4]), c[6], c[7]) for c in rows if c[0] == seqid and c[2] in ("gene", "mRNA", "CDS")]

        alone = structures(_real_run(tmp_path_factory, 4) / "raw" / "annevo" / "annevo.gff3", fragment.record_id)
        together = structures(raw / "annevo.gff3", fragment.record_id)
        assert alone and structures(raw / "annevo.gff3", "other_record")
        assert together == alone, "the genes of a record changed next to another record"

    def test_a_sequence_without_a_gene_is_an_answer_and_so_is_a_short_one(self, tmp_path, real_annevo):
        polya = tmp_path / "polya.fa"
        polya.write_text(">polyA\n" + "A" * 3000 + "\n")
        result = an.run_annevo(_guard_of(polya), tmp_path / "polya_out", cpus=1, limit=limit(10))
        assert result.answered, result.reason
        assert result.candidates == () and result.run.genes_called == 0
        tiny = tmp_path / "tiny.fa"
        tiny.write_text(">tiny\n" + "ACGTTGCAAC" * 80 + "\n")
        short = an.run_annevo(_guard_of(tiny), tmp_path / "tiny_out", cpus=1, limit=limit(10))
        assert short.answered and short.candidates == ()

    def test_the_run_needs_no_network(self, tmp_path, real_annevo):
        if sys.platform != "darwin" or not shutil.which("sandbox-exec"):
            pytest.skip("the operating system's network sandbox (sandbox-exec) is available on macOS only")
        profile = tmp_path / "deny-net.sb"
        # IP traffic is denied; unix sockets stay (torch_shm_manager, which every DataLoader starts, talks to its parent through one: `(deny network*)` stops the run for that reason)
        profile.write_text("(version 1)\n(allow default)\n(deny network-outbound (remote ip))\n(deny network-inbound (local ip))\n(deny network-bind (local ip))\n")
        probe = subprocess.run(
            ["sandbox-exec", "-f", str(profile), sys.executable, "-c", "import socket; socket.create_connection(('1.1.1.1', 53), timeout=3)"], capture_output=True, text=True, timeout=60
        )  # fmt: skip
        assert probe.returncode != 0 and "Operation not permitted" in probe.stderr, "the sandbox profile does not deny IP connections: the test would prove nothing"
        out = tmp_path / "out"
        out.mkdir()
        script = tmp_path / "inner.py"
        script.write_text(
            "import sys\nfrom pathlib import Path\n"
            "from funsuite_bgc_np.gene_prediction import annevo\nfrom funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input\n"
            "from funsuite_bgc_np.reporting import TimeLimit\n"
            "g = check_single_sequence_input(Path(sys.argv[1]), 1192580)\n"
            "r = annevo.run_annevo(g, Path(sys.argv[2]), cpus=1, limit=TimeLimit.start('annevo', 10, tool='ANNEVO'))\n"
            "print('ANSWERED' if r.answered else 'FAILED: ' + r.reason)\n"
        )
        done = subprocess.run(
            ["sandbox-exec", "-f", str(profile), sys.executable, str(script), str(FIXTURES / "synthetic_single.fasta"), str(out)],
            capture_output=True, text=True, timeout=900, env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
        )  # fmt: skip
        assert "ANSWERED" in done.stdout, done.stdout + done.stderr
