"""Gene Prediction: Vipsania's installation and pre-flight, its runner, ``funsuite vipsania`` and the strategy ``vipsania`` (T555, ``docs/gene_prediction.md`` §4.4).

``funsuite setup --tools vipsania`` creates the helper environment ``funsuite-vipsania`` (``workflow/envs/vipsania.yaml`` and ``vipsania.post-deploy.sh``, which install the three
PyPI wheels hash-checked) and downloads the two files of the ``fh1kg88z`` model into ``third_party/vipsania`` (``FUNSUITE_VIPSANIA_DIR``), each pinned by size and sha256. A run
never downloads: Vipsania is always started with ``--model_dir <local directory>``, without which it fetches the model into ``~/.cache/vipsania``.

The unit tier installs synthetic files with the real installer (the pins are replaced by the synthetic files' own), runs the pre-flight with stand-in probes and runs FunSuite's side of the
runner's contract against a stand-in ``python`` in a fake helper environment that writes files in the format of the real tool (``tests/gene_prediction_runner_testkit.py``). The
integration tier at the end runs the real Vipsania 1.1.0 in its helper environment (``FUNSUITE_VIPSANIA_ENV``, model in ``FUNSUITE_VIPSANIA_DIR``) on the T546 synthetic sequence, on a
poly-A input, on a 800 bp input and on the 60 kb fragment of *Aspergillus fumigatus* Af293 chromosome 1, shows that a rerun and 1 versus 4 CPUs are byte-identical, shows what changes
next to another record, and denies the network to the process by the operating system where the platform allows it.
"""

from __future__ import annotations

import ast
import hashlib
import inspect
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
from funsuite_bgc_np.defaults import TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.gene_prediction import STRATEGY_TOOLS, strategy_tools, vipsania as vp
from funsuite_bgc_np.gene_prediction.candidates import candidates_from_models, normalise_gff3
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.runner import CONSOLE_FILE, PredictorError, fasta_text, read_fasta
from funsuite_bgc_np.gene_prediction.strategies import PREDICTOR_RUNNERS, run_single_predictor_strategy, runnable_strategies
from funsuite_bgc_np.pipeline_steps import GENE_PREDICTION
from funsuite_bgc_np.reporting import TimeLimit
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL, required_tools_for_step

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_runner_testkit import (  # noqa: E402
    fake_vipsania_environment,
    policy_at_least,
    make_sequence,
    tiberius_gff3,
    tiberius_proteins,
    translate_segments,
    vipsania_log,
    write_scenario,
)

# Gene Prediction always runs starfish's six gene families (T628, board decision 72): the chain is stood in for in every test of this module
pytestmark = pytest.mark.usefixtures("starfish_stand_in")

REPO_ROOT = Path(__file__).resolve().parents[1]
ENVS = REPO_ROOT / "workflow" / "envs"
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "gene_prediction"
REAL = FIXTURES / "real"
SEQID = "SYN000001.1"
CONTEXT = 200_000
SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _conda_pins(spec: Path) -> dict[str, str]:
    """``{package: version}`` of the conda dependencies of a spec (``name=version`` and ``name=version=build``)."""
    pins: dict[str, str] = {}
    for item in yaml.safe_load(spec.read_text(encoding="utf-8"))["dependencies"]:
        if isinstance(item, str) and "=" in item:
            name, version, *_ = item.split("=")
            pins[name] = version
    return pins


# --------------------------------------------------------------------------------------------------------------------
# The pins, the specs and the post-deploy script say the same thing


class TestThePinsAgreeWithTheSpec:
    def test_conda_pins_equal_the_pre_flight_pins(self):
        pins = _conda_pins(ENVS / "vipsania.yaml")
        for dist, wanted in vp.VIPSANIA_PINNED_VERSIONS.items():
            if dist not in ("vipsania", "bricks2marble", "hidten"):  # installed by the post-deploy script
                assert pins.get(dist) == wanted, dist
        # Vipsania declares python >= 3.12, < 3.13 and tensorflow < 2.20 (pyproject.toml at the tag)
        assert pins["python"] == "3.12.16"
        assert "tensorflow=2.19.1=cpu_py312*" in yaml.safe_load((ENVS / "vipsania.yaml").read_text(encoding="utf-8"))["dependencies"]
        major_minor = tuple(int(part) for part in vp.VIPSANIA_PINNED_VERSIONS["tensorflow"].split(".")[:2])
        assert major_minor < (2, 20)
        assert set(vp.VIPSANIA_PACKAGES) == set(vp.VIPSANIA_PINNED_VERSIONS)

    def test_post_deploy_installs_three_wheels_by_hash_without_dependencies(self):
        script = (ENVS / "vipsania.post-deploy.sh").read_text(encoding="utf-8")
        assert vp.VIPSANIA_WHEEL_URL in script and f"--hash=sha256:{vp.VIPSANIA_WHEEL[1]}" in script
        for name in ("bricks2marble", "hidten", "vipsania"):
            version = vp.VIPSANIA_PINNED_VERSIONS[name]
            assert f"{name}-{version}-py3-none-any.whl" in script, name
        hashes = re.findall(r"--hash=sha256:([0-9a-f]{64})", script)
        assert len(hashes) == 3 and len(set(hashes)) == 3
        # `bricks2marble[tf]` -> `hidten[tensorflow]` -> `tensorflow[and-cuda]` would pull Linux-only nvidia-*-cu12 wheels: no dependency resolution
        assert "--no-deps" in script and "--require-hashes" in script and "pip check" in script
        assert vp.VIPSANIA_PINNED_VERSIONS["vipsania"] == vp.VIPSANIA_VERSION == vp.VIPSANIA_TAG.lstrip("v")

    def test_every_pin_is_a_size_and_a_sha256(self):
        for size, digest in [vp.VIPSANIA_WHEEL, *vp.VIPSANIA_MODEL_FILES.values()]:
            assert isinstance(size, int) and size > 0 and SHA256.match(digest)
        # the figures the card recorded, read again at the authors' server on 2026-10-29
        assert vp.VIPSANIA_MODEL_FILES[vp.VIPSANIA_WEIGHTS_FILE] == (100_848_920, "c317ee1b55a5ac632e10449a48d5b82cb4f7e6329e5734761d6c686ae78ba51c")
        assert vp.VIPSANIA_MODEL_FILES[vp.VIPSANIA_CONFIG_FILE][1] == "aea10aa2eeebdb81c55e3b0e96e93bc2e65124c7f53ce6886c2706631e8b48e6"
        assert vp.VIPSANIA_COMMIT == "62a49aa1e2aa139ed09f2bfecd890720682bd0cd" and vp.VIPSANIA_TAG == "v1.1.0"
        assert vp.VIPSANIA_MODEL == "fh1kg88z" and vp.VIPSANIA_WEIGHTS_FILE == "fh1kg88z/latest_checkpoint.weights.h5"

    def test_the_provenance_label(self):
        assert vp.vipsania_method() == "upstream:vipsania@1.1.0"

    def test_the_numbers_a_run_passes_are_in_the_defaults(self):
        assert vp.vipsania_parameters() == {"batch_size": 1, "context": CONTEXT}
        assert policy_at_least(1, 5, 0)
        assert TOOL_TIMEOUTS_MIN["vipsania"] == 1440


# --------------------------------------------------------------------------------------------------------------------
# Registration


class TestTheRegistries:
    def test_a_helper_env_without_the_funsuite_package_built_natively(self):
        spec = TOOL_ENVS["vipsania"]
        assert (spec.name, spec.variable, spec.carries_funsuite) == ("funsuite-vipsania", "FUNSUITE_VIPSANIA_ENV", False)
        assert spec.rosetta is False and spec.macos_file is None and spec.licensed is False  # TensorFlow builds natively on osx-arm64
        assert spec.post_deploy is not None and spec.post_deploy.is_file() and spec.path.is_file()
        assert yaml.safe_load(spec.path.read_text(encoding="utf-8"))["name"] == "funsuite-vipsania"
        assert (vp.VIPSANIA_ENV_VAR, vp.VIPSANIA_ENV_FILE, vp.VIPSANIA_ENV_NAME) == ("FUNSUITE_VIPSANIA_ENV", "workflow/envs/vipsania.yaml", "funsuite-vipsania")

    def test_a_setup_step_and_a_pre_flight_name(self):
        assert "vipsania" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["vipsania"].helpers == ("vipsania",)
        assert SETUP_STEP_BY_TOOL["vipsania"].licensed is False and SETUP_STEP_BY_TOOL["vipsania"].rule_envs == ()
        assert "vipsania" in [step.tool for step in setup_tools.setup_plan()]
        assert "vipsania" in setup_envs.TOOL_ENVS
        assert setup_tools.DEEP_SHA256_CHECKS["vipsania"] is vp.vipsania_deep_problems

    def test_the_asset_root_follows_its_variable(self, monkeypatch, tmp_path):
        assert vp.VIPSANIA_DIR_VAR == "FUNSUITE_VIPSANIA_DIR"
        monkeypatch.setenv("FUNSUITE_VIPSANIA_DIR", str(tmp_path / "elsewhere"))
        assert vp.vipsania_root() == (tmp_path / "elsewhere").resolve()
        assert "FUNSUITE_VIPSANIA_DIR names this directory" in vp.vipsania_asset_problems()[0]

    def test_the_variables_have_their_rows_in_the_docs_and_claude_md(self):
        for document in (("docs/installation.md", "docs/setup_assets.md"), ("CLAUDE.md",)):
            text = "".join((REPO_ROOT / name).read_text(encoding="utf-8") for name in document)
            for variable in ("FUNSUITE_VIPSANIA_DIR", "FUNSUITE_VIPSANIA_ENV"):
                assert variable in text, (document, variable)

    def test_combined_lists_vipsania_as_a_member_and_it_is_the_steps_third_predictor(self):
        assert "vipsania" in strategy_tools("combined")
        assert strategy_tools("combined")[:3] == ["geneml", "tiberius", "vipsania"]
        assert required_tools_for_step(GENE_PREDICTION, strategy="vipsania") == ["vipsania", "starfish"]
        assert STEP_TOOL_ORDER[GENE_PREDICTION][2] == "vipsania" and STRATEGY_TOOLS["vipsania"] == ("vipsania",)

    def test_bootstrap_vipsania_is_a_command(self):
        assert build_parser().parse_args(["bootstrap-vipsania"]).command == "bootstrap-vipsania"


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
# The installation (synthetic files, the real installer)


@pytest.fixture
def installer(tmp_path, monkeypatch, no_network):
    """The installer with small pins: two synthetic model files, served by a stand-in download (no network)."""
    files = {vp.VIPSANIA_CONFIG_FILE: b'{"model": {"d_hidden": 1}}\n', vp.VIPSANIA_WEIGHTS_FILE: b"w" * 2048}

    def pin(data: bytes) -> tuple[int, str]:
        return len(data), hashlib.sha256(data).hexdigest()

    monkeypatch.setattr(vp, "VIPSANIA_MODEL_FILES", {name: pin(data) for name, data in files.items()})
    served = {f"{vp.VIPSANIA_MODEL_URL}/{Path(name).name}": data for name, data in files.items()}
    downloads: list[str] = []

    def download(url, target, size, digest, *, tool, pins_file, reporter=None):  # noqa: ANN001
        downloads.append(url)
        data = served[url]
        assert (len(data), hashlib.sha256(data).hexdigest()) == (size, digest) and tool == "vipsania"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    monkeypatch.setattr(vp, "download_pinned", download)
    return tmp_path / "vipsania-root", downloads, files


class TestTheInstallation:
    def test_bootstrap_installs_the_two_pinned_files_and_nothing_else(self, installer):
        root, downloads, _files = installer
        assert vp.vipsania_asset_problems(root) and "funsuite setup --tools vipsania" in vp.vipsania_asset_problems(root)[0]
        vp.bootstrap_vipsania(target_dir=root)
        assert sorted(downloads) == sorted(f"{vp.VIPSANIA_MODEL_URL}/{Path(name).name}" for name in vp.VIPSANIA_MODEL_FILES)
        assert all(url.startswith("https://bioinf.uni-greifswald.de/bioinf/vipsania/models/fh1kg88z/") for url in downloads)
        assert vp.vipsania_asset_problems(root, deep=True) == []
        assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()) == sorted([vp.VIPSANIA_MANIFEST, *vp.VIPSANIA_MODEL_FILES])
        manifest = json.loads((root / vp.VIPSANIA_MANIFEST).read_text())
        assert manifest["commit"] == vp.VIPSANIA_COMMIT and manifest["tag"] == "v1.1.0" and manifest["model"] == "fh1kg88z" and manifest["clade"] == "Fungi"
        assert "not stated" in manifest["licence"] and manifest["wheel"]["sha256"] == vp.VIPSANIA_WHEEL[1]
        assert vp.weights_path(root).is_file() and vp.model_dir(root) == root / "fh1kg88z"

    def test_bootstrap_prints_the_licence_notice_first(self, installer, capsys):
        root, _downloads, _files = installer
        vp.bootstrap_vipsania(target_dir=root)
        out = capsys.readouterr().out
        assert "licence is not stated" in out and out.index("NOTICE") < out.index("assets ready")

    def test_bootstrap_is_idempotent_and_repairs_only_what_changed(self, installer):
        root, downloads, _files = installer
        vp.bootstrap_vipsania(target_dir=root)
        downloads.clear()
        vp.bootstrap_vipsania(target_dir=root)
        assert downloads == []
        vp.weights_path(root).unlink()
        vp.bootstrap_vipsania(target_dir=root)
        assert downloads == [f"{vp.VIPSANIA_MODEL_URL}/latest_checkpoint.weights.h5"] and vp.vipsania_asset_problems(root, deep=True) == []

    def test_a_deleted_weights_file_is_a_preflight_failure_naming_the_setup_command(self, installer):
        root, _downloads, _files = installer
        vp.bootstrap_vipsania(target_dir=root)
        vp.weights_path(root).unlink()
        problems = vp.vipsania_asset_problems(root)
        assert len(problems) == 1 and "weights file missing or changed" in problems[0] and "funsuite setup --tools vipsania" in problems[0]
        by_key = vp.vipsania_asset_problems_by_key(root)
        assert by_key["weights"] and not by_key["config"]

    def test_a_run_sizes_the_files_and_setup_compares_the_sha256(self, installer):
        root, _downloads, files = installer
        vp.bootstrap_vipsania(target_dir=root)
        vp.weights_path(root).write_bytes(b"x" * len(files[vp.VIPSANIA_WEIGHTS_FILE]))  # the pinned size, another content
        assert vp.vipsania_asset_problems(root) == []  # a run's pre-flight sizes only
        deep = vp.vipsania_asset_problems(root, deep=True)  # funsuite setup and --check-only compare the bytes
        assert len(deep) == 1 and "does not match the pinned sha256" in deep[0] and "funsuite setup --tools vipsania" in deep[0]

    def test_a_download_that_is_not_the_pinned_file_installs_nothing(self, tmp_path, monkeypatch, no_network):
        """The real ``download_pinned`` with a stand-in server: a wrong sha256 is deleted and refused, naming the pins."""
        from funsuite_bgc_np.gene_prediction import assets

        data = b"not the weights"

        class Response:
            def __init__(self):
                self.buffer = [data, b""]

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self, _size):
                return self.buffer.pop(0)

        monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=None: Response())
        monkeypatch.setattr(vp, "VIPSANIA_MODEL_FILES", {vp.VIPSANIA_CONFIG_FILE: (len(data), "0" * 64), vp.VIPSANIA_WEIGHTS_FILE: (len(data), "0" * 64)})
        monkeypatch.setattr(vp, "download_pinned", assets.download_pinned)
        with pytest.raises(RuntimeError, match="Review the pins in src/funsuite_bgc_np/gene_prediction/vipsania.py"):
            vp.bootstrap_vipsania(target_dir=tmp_path / "root")
        assert not list((tmp_path / "root").rglob("*.part")) and not vp.weights_path(tmp_path / "root").exists()


# --------------------------------------------------------------------------------------------------------------------
# The local-model form of a run: the network is closed


class TestARunNeverDownloadsTheModel:
    def test_the_arguments_name_the_model_and_the_local_directory(self, installer):
        root, _downloads, _files = installer
        vp.bootstrap_vipsania(target_dir=root)
        arguments = vp.vipsania_model_arguments(root)  # the sockets are closed: no_network is part of the fixture
        assert arguments == ["fh1kg88z", "--model_dir", str(root)]

    def test_without_the_model_nothing_is_downloaded_in_its_place(self, installer):
        root, downloads, _files = installer
        with pytest.raises(RuntimeError, match="Vipsania is not installed") as caught:
            vp.vipsania_model_arguments(root)
        assert "funsuite setup --tools vipsania" in str(caught.value) and downloads == []

    def test_the_command_always_names_model_dir(self):
        """Without ``--model_dir`` Vipsania looks in ``~/.cache/vipsania/models`` and downloads the model on a miss (``hub.resolve``)."""
        command = vp.vipsania_python_command(Path("/env/bin/python"), Path("/in/s.fa"), Path("/out/raw/vipsania"), ["fh1kg88z", "--model_dir", "/assets"], {"batch_size": 1, "context": CONTEXT})
        assert "--model_dir" in command and command[command.index("--model_dir") + 1] == "/assets"
        assert "--finetune" not in command and "--weights" not in command

    def test_the_preflights_open_no_connection(self, no_network, monkeypatch, tmp_path):
        python = tmp_path / "bin" / "python"
        python.parent.mkdir()
        python.write_text("")
        monkeypatch.setenv("FUNSUITE_VIPSANIA_ENV", str(tmp_path))
        assert vp.check_vipsania_health()["ready"] is False  # no package and no model: it fails, and says so, without a socket


# --------------------------------------------------------------------------------------------------------------------
# The pre-flight (stand-in probes)


class TestPreflight:
    def test_without_the_variable_the_message_names_it_and_the_remedy(self, monkeypatch, installer):
        root, _downloads, _files = installer
        monkeypatch.delenv("FUNSUITE_VIPSANIA_ENV", raising=False)
        monkeypatch.setenv("FUNSUITE_VIPSANIA_DIR", str(root))
        vp.bootstrap_vipsania(target_dir=root)
        status = vp.check_vipsania_health()
        assert status["ready"] is False and status["binaries"]["vipsania_env_python"] is False
        assert all(status["assets"].values())  # the model is fine; the environment is what is missing
        assert "FUNSUITE_VIPSANIA_ENV" in status["errors"][0] and "funsuite setup --tools vipsania" in status["errors"][0]

    def _ready_env(self, monkeypatch, tmp_path, root):
        python = tmp_path / "bin" / "python"
        python.parent.mkdir(exist_ok=True)
        python.write_text("")
        monkeypatch.setenv("FUNSUITE_VIPSANIA_ENV", str(tmp_path))
        monkeypatch.setenv("FUNSUITE_VIPSANIA_DIR", str(root))
        monkeypatch.setattr(vp, "module_status", lambda _python, modules: {dist: True for dist in modules.values()})
        monkeypatch.setattr(vp, "unmet_requirements", lambda _python, _dist: [])
        monkeypatch.setattr(vp, "distribution_version", lambda _python, dist: vp.VIPSANIA_PINNED_VERSIONS[dist])

    def test_a_ready_environment_passes(self, monkeypatch, tmp_path, installer):
        root, _downloads, _files = installer
        vp.bootstrap_vipsania(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        status = vp.check_vipsania_health()
        assert status["ready"] is True and status["errors"] == [] and status["versions"]["vipsania"] == "1.1.0"

    def test_a_wrong_version_is_a_failure_naming_the_pin(self, monkeypatch, tmp_path, installer):
        root, _downloads, _files = installer
        vp.bootstrap_vipsania(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        monkeypatch.setattr(vp, "distribution_version", lambda _python, dist: "9.9.9" if dist == "tensorflow" else vp.VIPSANIA_PINNED_VERSIONS[dist])
        status = vp.check_vipsania_health()
        assert status["ready"] is False and len(status["errors"]) == 1
        assert "tensorflow 9.9.9" in status["errors"][0] and "2.19.1 is pinned" in status["errors"][0]

    def test_vipsanias_own_version_string_is_checked(self, monkeypatch, tmp_path, installer):
        root, _downloads, _files = installer
        vp.bootstrap_vipsania(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        monkeypatch.setattr(vp, "distribution_version", lambda _python, dist: "1.0.2" if dist == "vipsania" else vp.VIPSANIA_PINNED_VERSIONS[dist])
        errors = vp.check_vipsania_health()["errors"]
        assert len(errors) == 1 and "vipsania 1.0.2" in errors[0] and "1.1.0 is pinned" in errors[0]

    def test_a_deleted_weights_file_fails_the_preflight_with_the_setup_command(self, monkeypatch, tmp_path, installer):
        root, _downloads, _files = installer
        vp.bootstrap_vipsania(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        vp.weights_path(root).unlink()
        status = vp.check_vipsania_health()
        assert status["ready"] is False and status["assets"]["weights"] is False and "funsuite setup --tools vipsania" in status["errors"][0]

    def test_a_missing_package_and_an_unmet_requirement_are_failures(self, monkeypatch, tmp_path, installer):
        root, _downloads, _files = installer
        vp.bootstrap_vipsania(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        monkeypatch.setattr(vp, "module_status", lambda _python, modules: {dist: dist != "hidten" for dist in modules.values()})
        status = vp.check_vipsania_health()
        assert status["ready"] is False and "hidten" in status["errors"][0] and "vipsania.post-deploy.sh" in status["errors"][0]
        monkeypatch.setattr(vp, "module_status", lambda _python, modules: {dist: True for dist in modules.values()})
        monkeypatch.setattr(vp, "unmet_requirements", lambda _python, _dist: ["wandb (not installed)"])
        assert "requirements of vipsania are not met" in vp.check_vipsania_health()["errors"][0]

    def test_setup_and_check_only_also_compare_the_sha256(self, monkeypatch, tmp_path, installer):
        root, _downloads, files = installer
        vp.bootstrap_vipsania(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        vp.weights_path(root).write_bytes(b"x" * len(files[vp.VIPSANIA_WEIGHTS_FILE]))
        assert setup_tools.check_tool_health("vipsania")["ready"] is True  # the run's pre-flight sizes the file
        verified = setup_tools.verify_tool(SETUP_STEP_BY_TOOL["vipsania"])  # setup and --check-only compare the bytes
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
    """A fake helper environment (FUNSUITE_VIPSANIA_ENV), fake weights with their own pin, and a scenario writer."""
    prefix = fake_vipsania_environment(tmp_path)
    monkeypatch.setenv("FUNSUITE_VIPSANIA_ENV", str(prefix))
    weights = tmp_path / "fh1kg88z" / "latest_checkpoint.weights.h5"
    weights.parent.mkdir()
    weights.write_bytes(b"stand-in weights")
    monkeypatch.setattr(vp, "weights_path", lambda root=None: weights)
    pins = dict(vp.VIPSANIA_MODEL_FILES)
    pins[vp.VIPSANIA_WEIGHTS_FILE] = (weights.stat().st_size, hashlib.sha256(weights.read_bytes()).hexdigest())
    monkeypatch.setattr(vp, "VIPSANIA_MODEL_FILES", pins)
    monkeypatch.setattr(vp, "vipsania_model_arguments", lambda root=None: ["fh1kg88z", "--model_dir", str(tmp_path)])
    monkeypatch.setattr(vp, "distribution_version", lambda python, distribution: vp.VIPSANIA_VERSION)
    calls = tmp_path / "calls.jsonl"
    scenario_file = tmp_path / "scenario.json"
    monkeypatch.setenv("FAKE_PREDICTOR_SCENARIO", str(scenario_file))
    sequence, genes = sequence_and_genes

    class Fake:
        env = prefix
        weights_file = weights
        call_log = calls

        @staticmethod
        def scenario(**changes: Any) -> Path:
            scenario: dict[str, Any] = {
                "tool": "vipsania",
                "calls": str(calls),
                "gff3": tiberius_gff3(SEQID, genes, "Vipsania"),
                "faa": tiberius_proteins(SEQID, genes),
                "fna": ">g1_t1\nATG\n",
                "console": "!! No GPU found. Vipsania will run on the CPU, which is far slower and not\n!! practical for annotating or training on whole genomes.\n",
                "log": vipsania_log(genes=2, nucleotides=len(sequence), seqid=SEQID),
            }
            scenario.update(changes)
            return write_scenario(scenario_file, **scenario)

        @staticmethod
        def calls_made() -> list[dict[str, Any]]:
            return [json.loads(line) for line in calls.read_text().splitlines()] if calls.is_file() else []

    return Fake


def limit(minutes: float = 5) -> TimeLimit:
    return TimeLimit.start("vipsania", minutes, tool="Vipsania (test)")


def run(guard_result, out: Path, *, cpus: int = 2, minutes: float = 5, required: bool = True):
    return vp.run_vipsania(guard_result, out, cpus=cpus, limit=limit(minutes), required=required)


# --------------------------------------------------------------------------------------------------------------------
# The log


class TestTheLog:
    def test_a_finished_run_gives_its_settings_and_counts(self):
        log = vp.parse_vipsania_log(vipsania_log(genes=13, nucleotides=50_000))
        assert (log.maximal_chunk_length, log.chunk_length, log.clamped_chunk_length) == (CONTEXT, None, None)  # Vipsania never clamps
        assert (log.batch_size, log.minimum_sequence_length, log.hmm_parallel_factor) == (1, 1000, None)
        assert (log.genes_predicted, log.genes_after_postprocessing, log.annotated_sequences, log.annotated_nt) == (13, 13, 1, 50_000)
        assert log.group_chunk_lengths == (CONTEXT,) and log.peak_memory_gib == 3.39
        assert log.settings["Vipsania total parameters"] == "25047166" and log.settings["forced divisors of the chunk length"] == "[400]"

    def test_a_short_sequence_has_a_shorter_group_chunk(self):
        """Under a tenth of the context a sequence is predicted at a chunk of its own length (a multiple of the parallel factor, 400)."""
        log = vp.parse_vipsania_log(vipsania_log(genes=0, nucleotides=6000, group_chunk=6000))
        assert log.group_chunk_lengths == (6000,) and log.maximal_chunk_length == CONTEXT
        assert vp.context_problems(log, CONTEXT) == []

    def test_a_skipped_sequence_is_zero_annotated_sequences(self):
        log = vp.parse_vipsania_log(vipsania_log(sequences=0, nucleotides=0))
        assert (log.annotated_sequences, log.annotated_nt, log.genes_after_postprocessing, log.group_chunk_lengths) == (0, 0, 0, ())

    @pytest.mark.parametrize("text", [vipsania_log(finished=False), "", "> maximal chunk length: 200000\n"])
    def test_a_log_that_is_not_a_finished_run_is_refused(self, text):
        with pytest.raises(PredictorError, match="Vipsania's log is not that of a finished run"):
            vp.parse_vipsania_log(text)

    def test_a_real_log_is_read(self):
        """The log of the real run on the 60 kb fragment of Af293 chromosome 1 (2026-10-29), as Vipsania 1.1.0 wrote it through the runner (the run's paths replaced by /run)."""
        log = vp.parse_vipsania_log((REAL / "vipsania_real_60kb_log.txt").read_text(encoding="utf-8"))
        assert (log.maximal_chunk_length, log.group_chunk_lengths, log.batch_size) == (CONTEXT, (CONTEXT,), 1)
        assert (log.genes_predicted, log.genes_after_postprocessing, log.annotated_sequences, log.annotated_nt) == (18, 18, 1, 60_000)
        assert vp.context_problems(log, CONTEXT) == []

    def test_a_context_other_than_the_one_asked_for_is_a_problem(self):
        log = vp.parse_vipsania_log(vipsania_log(genes=2, maximal_chunk=100_000, group_chunk=100_000))
        (problem,) = vp.context_problems(log, CONTEXT)
        assert "maximal chunk length of 100000, not the context 200000" in problem
        longer = vp.parse_vipsania_log(vipsania_log(genes=2, group_chunk=250_000))
        assert "longer than the context 200000" in vp.context_problems(longer, CONTEXT)[0]


# --------------------------------------------------------------------------------------------------------------------
# The command line


class TestTheCommand:
    def test_the_command_is_the_local_model_form(self):
        command = vp.vipsania_python_command(
            Path("/env/bin/python"), Path("/out/input/s.fa"), Path("/out/raw/vipsania"), ["fh1kg88z", "--model_dir", "/assets"], {"batch_size": 1, "context": CONTEXT}
        )
        assert command == [
            "/env/bin/python", "-I", "-m", "vipsania", "annotate", "fh1kg88z", "/out/input/s.fa",
            "-o", "/out/raw/vipsania/vipsania.gff3", "--model_dir", "/assets", "-T", "200000", "-B", "1",
            "--protein", "/out/raw/vipsania/vipsania.faa", "--coding", "/out/raw/vipsania/vipsania.cds.fna",
        ]  # fmt: skip

    def test_the_flags_are_the_ones_vipsania_1_1_0_has(self):
        """Read from ``vipsania annotate --help`` and ``vipsania/cli/annotate.py`` at v1.1.0: -o, --model_dir, -T/--context, -B/--batch_size, --protein, --coding."""
        accepted = {"-o", "--model_dir", "-T", "-B", "--protein", "--coding"}
        command = vp.vipsania_python_command(Path("/p"), Path("/s.fa"), Path("/r"), ["fh1kg88z", "--model_dir", "/m"], {"batch_size": 1, "context": CONTEXT})
        assert {part for part in command[5:] if part.startswith("-")} == accepted

    def test_the_batch_size_and_the_context_come_from_the_defaults(self):
        command = vp.vipsania_python_command(Path("/p"), Path("/s.fa"), Path("/r"), ["fh1kg88z", "--model_dir", "/m"], vp.vipsania_parameters())
        assert command[command.index("-B") + 1] == str(TOOL_DEFAULTS["gene_prediction"]["vipsania"]["batch_size"])
        assert command[command.index("-T") + 1] == str(TOOL_DEFAULTS["gene_prediction"]["vipsania"]["context"])


# --------------------------------------------------------------------------------------------------------------------
# The candidates


class TestTheCandidates:
    def test_the_candidates_translate_to_the_proteins_the_tool_reported(self, tmp_path, sequence_and_genes):
        sequence, genes = sequence_and_genes
        raw = tmp_path / "raw.gff3"
        raw.write_text(tiberius_gff3(SEQID, genes, "Vipsania"), encoding="utf-8")
        assert len(read_gff3_gene_models(raw).cds_groups) == 4  # as written, every exon is a CDS of its own for FunSuite's reader (T409)
        normalised = normalise_gff3(raw, tmp_path / "vipsania.gff3", tool="Vipsania")
        models = read_gff3_gene_models(normalised.path)
        assert sorted(models.cds_groups) == ["g1_t1_CDS", "g2_t1_CDS"] and normalised.scores == {}  # Vipsania gives no score
        proteins_file = tmp_path / "vipsania.faa"
        proteins_file.write_text(tiberius_proteins(SEQID, genes))
        proteins = read_fasta(proteins_file, key=vp.transcript_key)
        found = candidates_from_models(
            models, tool="vipsania", method="upstream:vipsania@1.1.0", seqid=SEQID, length=len(sequence), source=normalised.path, proteins=proteins
        )
        assert [(c.candidate_id, c.gene_id, c.strand, c.score) for c in found] == [("g1_t1", "g1", 1, None), ("g2_t1", "g2", -1, None)]
        for candidate, gene in zip(found, genes, strict=True):
            derived = translate_segments(sequence, candidate.strand, [(s.start, s.end) for s in candidate.segments])
            assert derived == candidate.protein == gene.protein


# --------------------------------------------------------------------------------------------------------------------
# The run


class TestTheRun:
    def test_a_run_answers_with_the_candidates_and_the_files(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        result = run(guard, out, cpus=3)
        assert result.answered and result.transcripts == 2 and result.genes == 2 and len(result.candidates) == 2
        raw = out / "raw" / "vipsania"
        for name in ("vipsania.gff3", "vipsania.faa", "vipsania.cds.fna", "vipsania.log", CONSOLE_FILE):
            assert (raw / name).is_file(), name
        for name in ("vipsania.gff3", "vipsania.tsv", "vipsania.run.json"):
            assert (out / "candidates" / name).is_file(), name
        assert "ID=g1_t1.CDS.1" in (raw / "vipsania.gff3").read_text()  # Vipsania's own file is kept as written
        assert "ID=g1_t1_CDS;" in (out / "candidates" / "vipsania.gff3").read_text()
        assert not (raw / "tmp").exists()
        assert set(result.files) >= {"sequence", "raw_gff3", "raw_proteins", "raw_coding", "raw_log", "normalised_gff3", "candidates_tsv", "run_json"}

    def test_the_sequence_is_the_guards_uppercased_one_and_the_same_every_time(self, tmp_path, fake, guard):
        """Vipsania reads lowercase as repeat masking: the input is the guard's uppercase sequence, written as a plain FASTA file."""
        fake.scenario()
        out = tmp_path / "out"
        run(guard, out)
        run(guard, out)
        first, second = fake.calls_made()
        info = first["sequence"]
        assert info["sequence"].endswith(f"{SEQID}.fa") and info["text"] == fasta_text(guard.record_id, guard.sequence)
        assert info["text"].split("\n", 1)[1].replace("\n", "") == info["text"].split("\n", 1)[1].replace("\n", "").upper()
        assert second["sequence"]["sha256"] == info["sha256"]

    def test_the_run_record_is_the_reports_and_carries_the_provenance(self, tmp_path, fake, guard):
        fake.scenario()
        result = run(guard, tmp_path / "out", cpus=3)
        record = result.run
        assert isinstance(record, GenePredictorRun)
        assert (record.tool, record.label, record.role, record.state, record.required) == ("vipsania", "Vipsania", "predictor", "answered", True)
        assert record.method == "upstream:vipsania@1.1.0" and record.version == "1.1.0" and record.commit == vp.VIPSANIA_COMMIT
        assert record.model_name == "fh1kg88z" and record.model_sha256 == hashlib.sha256(fake.weights_file.read_bytes()).hexdigest()
        assert record.genes_called == 2 and record.raw_dir == "raw/vipsania" and record.wall_time_s is not None
        assert record.argv[1:5] == ["-I", "-m", "vipsania", "annotate"]
        facts = record.parameters
        assert (facts["context"], facts["maximal_chunk_length"], facts["group_chunk_lengths"], facts["batch_size"]) == (CONTEXT, CONTEXT, [CONTEXT], 1)
        assert (facts["genes_after_postprocessing"], facts["annotated_sequences"], facts["transcripts"], facts["input_format"]) == (2, 1, 2, "fasta")
        assert facts["normalisation"]["cds_lines_given_a_transcript_id"] == 4 and facts["input_sha256"] == hashlib.sha256((tmp_path / "out" / "input" / f"{SEQID}.fa").read_bytes()).hexdigest()
        assert "chunk length 200000" in (record.note or "") and "batch size 1" in (record.note or "")
        assert GenePredictorRun.model_validate(json.loads(json.dumps(record.model_dump(mode="json")))) == record

    def test_the_candidates_translate_to_the_proteins_of_the_run(self, tmp_path, fake, guard, sequence_and_genes):
        sequence, genes = sequence_and_genes
        fake.scenario()
        result = run(guard, tmp_path / "out")
        for candidate, gene in zip(result.candidates, genes, strict=True):
            assert translate_segments(sequence, candidate.strand, [(s.start, s.end) for s in candidate.segments]) == candidate.protein == gene.protein

    def test_the_process_environment(self, tmp_path, fake, guard):
        fake.scenario(tmp_leftover=True)
        out = tmp_path / "out"
        run(guard, out, cpus=3)
        (call,) = fake.calls_made()
        raw = out / "raw" / "vipsania"
        env = call["env"]
        assert env["PATH"].split(os.pathsep)[0] == str(fake.env / "bin")
        assert "PYTHONPATH" not in env and "PYTHONHOME" not in env
        assert env["OMP_NUM_THREADS"] == "3" and env["TF_NUM_INTRAOP_THREADS"] == "3" and env["TF_NUM_INTEROP_THREADS"] == "3"
        assert env["WANDB_MODE"] == "disabled"
        assert env["TMPDIR"] == str(raw / "tmp") and not (raw / "tmp" / "leftover.tmp").exists()
        assert call["cwd"] in (str(raw), str(raw.resolve()))
        assert call["argv"][:4] == ["-I", "-m", "vipsania", "annotate"] and "--model_dir" in call["argv"]

    def test_a_rerun_holds_only_its_own_files_and_its_outputs_are_identical(self, tmp_path, fake, guard):
        """Vipsania refuses an output file that exists (``FileExistsError``): a rerun first removes the earlier run's files."""
        fake.scenario()
        out = tmp_path / "out"
        run(guard, out)
        first = {p: p.read_bytes() for p in (out / "candidates").glob("vipsania.*") if p.suffix != ".json"}
        (out / "raw" / "vipsania" / "stale.txt").write_text("from an earlier run")
        (out / "candidates" / "vipsania.old").write_text("from an earlier run")
        assert run(guard, out).answered
        assert not (out / "raw" / "vipsania" / "stale.txt").exists() and not (out / "candidates" / "vipsania.old").exists()
        assert {p: p.read_bytes() for p in (out / "candidates").glob("vipsania.*") if p.suffix != ".json"} == first

    def test_cpus_one_and_many_give_identical_outputs(self, tmp_path, fake, guard):
        """Decision 17: the number of CPUs never changes what is written (the real tool is checked in the integration tier)."""
        fake.scenario()
        outputs = {}
        for cpus in (1, 4):
            out = tmp_path / f"cpus{cpus}"
            run(guard, out, cpus=cpus)
            outputs[cpus] = {
                str(p.relative_to(out)): p.read_bytes()
                for p in sorted(out.rglob("*"))
                if p.is_file() and p.name not in (CONSOLE_FILE, "vipsania.run.json")
            }
        assert outputs[1] == outputs[4]
        assert [call["env"]["TF_NUM_INTRAOP_THREADS"] for call in fake.calls_made()] == ["1", "4"]

    def test_the_run_opens_no_connection(self, tmp_path, fake, guard, no_network):
        fake.scenario()
        assert run(guard, tmp_path / "out").answered

    def test_no_gene_is_an_answer_a_gff3_with_its_header_only(self, tmp_path, fake, guard):
        fake.scenario(gff3="##gff-version 3\n", faa="", fna="", log=vipsania_log(genes=0, nucleotides=3000, group_chunk=3200))
        result = run(guard, tmp_path / "out")
        assert result.answered and result.candidates == () and result.run.genes_called == 0
        assert result.run.parameters["group_chunk_lengths"] == [3200]


class TestFailures:
    def _failed(self, result, *needles: str):
        assert not result.answered and result.run.state == "failed" and result.candidates == ()
        for needle in needles:
            assert needle in result.reason, (needle, result.reason)
        assert result.run.required is True and result.run.method == "upstream:vipsania@1.1.0" and result.run.genes_called is None
        return result

    def test_a_non_zero_exit_fails_the_run_with_the_last_lines(self, tmp_path, fake, guard):
        fake.scenario(exit=1, console="MemoryError: unable to allocate 11.2 GiB\n")
        self._failed(run(guard, tmp_path / "out"), "exited with status 1", "unable to allocate")
        assert json.loads((tmp_path / "out" / "candidates" / "vipsania.run.json").read_text())["run"]["state"] == "failed"
        assert not (tmp_path / "out" / "raw" / "vipsania" / "tmp").exists()

    def test_the_time_limit_kills_the_run_and_names_its_key(self, tmp_path, fake, guard):
        fake.scenario(sleep=30)
        self._failed(run(guard, tmp_path / "out", minutes=0.02), "did not finish within its time limit", "was stopped")

    def test_a_context_other_than_the_one_asked_for_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(log=vipsania_log(genes=2, maximal_chunk=100_000, group_chunk=100_000, nucleotides=guard.length))
        result = self._failed(run(guard, tmp_path / "out"), "maximal chunk length of 100000, not the context 200000")
        assert result.run.parameters["maximal_chunk_length"] == 100_000

    def test_a_sequence_vipsania_skipped_is_not_an_answer(self, tmp_path, fake, guard):
        """Under its minimum size (1000 bp) Vipsania exits 0, writes no GFF3 and logs ``annotated sequences: 0``."""
        fake.scenario(gff3=None, faa=None, log=vipsania_log(sequences=0, nucleotides=0))
        self._failed(run(guard, tmp_path / "out"), "annotated 0 sequence(s)", "minimum size of 1,000 bp", "was not predicted on")

    def test_a_log_that_cannot_be_accounted_for_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(log=vipsania_log(genes=2, finished=False))
        self._failed(run(guard, tmp_path / "out"), "not that of a finished run")

    def test_a_missing_log_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(log=None)
        self._failed(run(guard, tmp_path / "out"), "wrote no log")

    def test_counts_that_disagree_with_the_gff3_fail_the_run(self, tmp_path, fake, guard):
        fake.scenario(log=vipsania_log(genes=5, after=5, nucleotides=guard.length))
        self._failed(run(guard, tmp_path / "out"), "reports 5 genes after postprocessing", "holds 2 genes with 2 transcripts")

    def test_a_missing_gff3_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(gff3=None, log=vipsania_log(genes=2, nucleotides=guard.length))
        self._failed(run(guard, tmp_path / "out"), "wrote no GFF3")

    def test_a_transcript_on_another_sequence_fails_the_run(self, tmp_path, fake, guard, sequence_and_genes):
        _, genes = sequence_and_genes
        fake.scenario(gff3=tiberius_gff3("OTHER.1", genes, "Vipsania"))
        self._failed(run(guard, tmp_path / "out"), "not on the input sequence")

    def test_the_weights_are_checked_by_their_sha256(self, tmp_path, fake, guard):
        fake.scenario()
        fake.weights_file.write_bytes(b"other weights!!!!")
        result = self._failed(run(guard, tmp_path / "out"), "not the pinned")
        assert "funsuite setup --tools vipsania" in result.reason and fake.calls_made() == []

    def test_a_different_version_than_the_pinned_one_fails_the_run(self, tmp_path, fake, guard, monkeypatch):
        fake.scenario()
        monkeypatch.setattr(vp, "distribution_version", lambda python, distribution: "1.0.2")
        result = self._failed(run(guard, tmp_path / "out"), "1.0.2 is in the helper environment, but 1.1.0 is pinned")
        assert result.run.version == "1.0.2" and fake.calls_made() == []

    def test_a_missing_model_is_a_failed_run_naming_the_setup_command(self, tmp_path, fake, guard, monkeypatch):
        def refuse(root=None):
            raise RuntimeError("Vipsania is not installed:\n  - The Vipsania weights file missing or changed. Run 'funsuite setup --tools vipsania'")

        monkeypatch.setattr(vp, "vipsania_model_arguments", refuse)
        self._failed(run(guard, tmp_path / "out"), "funsuite setup --tools vipsania")
        assert fake.calls_made() == []

    def test_an_unset_environment_is_a_failed_run_naming_the_setup_command(self, tmp_path, guard, monkeypatch):
        monkeypatch.delenv("FUNSUITE_VIPSANIA_ENV", raising=False)
        result = run(guard, tmp_path / "out")
        assert not result.answered and "funsuite setup --tools vipsania" in result.reason and "FUNSUITE_VIPSANIA_ENV" in result.reason

    def test_a_required_flag_is_recorded(self, tmp_path, fake, guard):
        fake.scenario(exit=1)
        assert run(guard, tmp_path / "out", required=False).run.required is False


# --------------------------------------------------------------------------------------------------------------------
# The strategy, the command and the Snakemake side


class TestTheStrategy:
    def test_vipsania_is_a_single_predictor_strategy_that_can_run(self):
        assert "vipsania" in runnable_strategies() and PREDICTOR_RUNNERS["vipsania"] is vp.run_vipsania

    def test_the_strategy_marks_its_predictor_required(self, tmp_path, fake, guard):
        fake.scenario()
        result = run_single_predictor_strategy("vipsania", guard, tmp_path / "out", cpus=2, limit=limit())
        assert result.answered and result.run.required is True


class TestTheCommands:
    def _main(self, capsys, tmp_path, *argv: str):
        logs = tmp_path / f"logs{len(list(tmp_path.glob('logs*')))}"
        code = main([*argv, "--log-dir", str(logs)])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    @pytest.fixture(autouse=True)
    def _preflight(self, monkeypatch):
        from funsuite_bgc_np import cli

        self.checked: list[str] = []
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, **kwargs: self.checked.append(tool))

    def test_funsuite_vipsania_runs_the_predictor_and_writes_the_candidates(self, capsys, tmp_path, fake):
        fake.scenario()
        out = tmp_path / "out"
        source = _write_fasta(tmp_path, make_sequence()[0])
        code, stdout, stderr = self._main(capsys, tmp_path, "vipsania", "--assembly", str(source), "--output-dir", str(out), "--cpus", "2")
        assert code == 0, stderr
        assert self.checked == ["vipsania"]
        assert "Step 0/5 — Gene Prediction" in stdout and "Vipsania 1.1.0 proposed 2 transcript(s) in 2 gene(s)" in stdout
        assert "chunk length 200000" in stdout and "batch size 1" in stdout and "upstream:vipsania@1.1.0" in stdout
        assert (out / "candidates" / "vipsania.tsv").is_file() and (out / "raw" / "vipsania" / "vipsania.gff3").is_file()

    def test_gene_prediction_with_the_strategy_vipsania_runs_the_same_predictor(self, capsys, tmp_path, fake):
        fake.scenario()
        out = tmp_path / "out"
        source = _write_fasta(tmp_path, make_sequence()[0])
        code, stdout, _ = self._main(capsys, tmp_path, "gene-prediction", "--assembly", str(source), "--output-dir", str(out), "--strategy", "vipsania", "--sample-id", "Sample7")
        assert code == 0 and self.checked == ["vipsania", "starfish"] and "2 transcript(s) in 2 gene(s)" in stdout
        assert (out / "candidates" / "vipsania.tsv").is_file()
        # T551's gate and outputs (the way geneML and Tiberius plug in): one intact representative per gene, locus tags, the files BGC Mining reads and the report
        from Bio import SeqIO

        from funsuite_bgc_np.consolidation.models import GenePredictionReport

        assert "Kept 2 intact gene model(s) of 2 candidate transcript(s) in 2 gene(s); rejected 0 (none)" in stdout and "Step 0/5 complete — Gene Prediction" in stdout
        assert sorted(path.name for path in out.glob("*")) == ["Sample7.faa", "Sample7.gbk", "Sample7.gff3", "candidates", "evidence", "gene_prediction.json", "input", "raw", "rejected_models.tsv", "starfish"]  # starfish always runs (T628)
        report = GenePredictionReport.model_validate_json((out / "gene_prediction.json").read_text(encoding="utf-8"))
        assert report.strategy == "vipsania" and [g.locus_tag for g in report.genes] == ["SYN000001.1_g00010", "SYN000001.1_g00020"]
        assert [(r.tool, r.state) for r in report.predictors] == [("vipsania", "answered"), ("starfish", "answered")] and report.step_status is not None and report.step_status.level == "complete"
        record = SeqIO.read(str(out / "Sample7.gbk"), "genbank")
        assert sorted(f.qualifiers["translation"][0] for f in record.features if f.type == "CDS") == sorted(gene.protein for gene in make_sequence()[1])

    def test_a_context_other_than_the_one_asked_for_fails_the_step_with_exit_1_and_the_reason(self, capsys, tmp_path, fake):
        sequence = make_sequence()[0]
        fake.scenario(log=vipsania_log(genes=2, maximal_chunk=100_000, group_chunk=100_000, nucleotides=len(sequence)))
        out = tmp_path / "out"
        code, stdout, stderr = self._main(capsys, tmp_path, "vipsania", "--assembly", str(_write_fasta(tmp_path, sequence)), "--output-dir", str(out))
        assert code == 1 and "Vipsania failed" in stderr and "not the context 200000" in stderr
        assert "Step 0/5 failed — Gene Prediction" in stdout

    def test_the_command_takes_its_time_limit_from_the_table(self):
        assert build_parser().parse_args(["vipsania", "f", "--output-dir", "o"]).timeout_min == TOOL_TIMEOUTS_MIN["vipsania"]

    def test_the_standalone_command_needs_one_input_and_an_output_dir(self, capsys, tmp_path):
        for argv in (["vipsania"], ["vipsania", "--assembly", "x.fa"], ["vipsania", "folder", "--assembly", "x.fa", "--output-dir", "o"]):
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

        assert "vipsania" in ToolAdapterFactory.list_tools()
        assert "vipsania" in StrategyFactory.list_gene_prediction_strategies()
        assert StrategyFactory.get_gene_prediction_strategy("vipsania").name == "vipsania"

    def test_the_adapter_runs_funsuite_vipsania_and_the_cli_accepts_what_it_emits(self, tmp_path):
        from unittest import mock

        from factory import ToolAdapterFactory

        adapter = ToolAdapterFactory.get_adapter("vipsania", timeout_min=45)
        source = tmp_path / "starship.fa"
        source.write_text(">s\nACGT\n")
        with mock.patch.object(adapter, "_execute_command") as execute:
            result = adapter.run(source, tmp_path / "out", config={"max_sequence_bp": 5000}, threads=3, log_file=tmp_path / "logs" / "vipsania.log")
        command = execute.call_args.args[0]
        assert command[:3] == ["funsuite", "vipsania", "--assembly"] and command[-2:] == ["--log-dir", str(tmp_path / "logs")]
        args = build_parser().parse_args(command[1:])
        assert (args.command, args.cpus, args.timeout_min, args.max_sequence_bp, args.assembly) == ("vipsania", 3, 45.0, 5000, str(source))
        assert result == tmp_path / "out" / "candidates" / "vipsania.tsv"

    def test_the_strategy_runs_funsuite_gene_prediction_with_its_name(self, tmp_path):
        from unittest import mock

        from factory import StrategyFactory

        strategy = StrategyFactory.get_gene_prediction_strategy("vipsania")
        source = tmp_path / "starship.fa"
        source.write_text(">s\nACGT\n")
        with mock.patch("strategies.base.run_logged_command", return_value=0) as run_logged:
            result = strategy.predict(source, tmp_path / "out", config={"timeout_min": 30}, threads=2, log_file=tmp_path / "logs" / "gp.log")
        command = run_logged.call_args.args[0]
        assert command[:3] == ["funsuite", "gene-prediction", "--assembly"] and command[command.index("--strategy") + 1] == "vipsania"
        args = build_parser().parse_args(command[1:])
        assert (args.command, args.strategy, args.cpus, args.timeout_min) == ("gene-prediction", "vipsania", 2, 30.0)
        assert result == tmp_path / "out" / "candidates" / "vipsania.tsv"


class TestTheSource:
    def test_the_run_never_calls_the_hub_or_names_a_cache(self):
        """Vipsania's default is to download the model; the runner passes ``--model_dir`` and sets no cache, download URL or hub option."""
        tree = ast.parse(inspect.getsource(vp))
        constants = {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        assert not {"VIPSANIA_CACHE", "VIPSANIA_MODEL_URL", "download", "--finetune"} & constants


# --------------------------------------------------------------------------------------------------------------------
# The integration tier: the real Vipsania 1.1.0 in its helper environment
#
# `FUNSUITE_VIPSANIA_ENV` names the environment `funsuite setup --tools vipsania` creates and `FUNSUITE_VIPSANIA_DIR` the model it installs. The sequences are small on purpose
# (the 6 kb synthetic fixture, a poly-A input, an 800 bp input, and the 60 kb fragment of Af293 chromosome 1, about 90 s at 4 CPUs).


@pytest.fixture(scope="module")
def real_vipsania():
    if not os.environ.get("FUNSUITE_VIPSANIA_ENV"):
        pytest.skip("FUNSUITE_VIPSANIA_ENV is not set: run `funsuite setup --tools vipsania` and activate the environment afresh")
    from funsuite_bgc_np.setup_tools import check_tool_health

    health = check_tool_health("vipsania")
    if not health["ready"]:
        pytest.skip(f"Vipsania is not ready: {health['errors']}")


def _guard_of(path: Path):
    result = check_single_sequence_input(path, 1_192_580)
    assert result.accepted, result.messages()
    return result


def _outputs(out: Path) -> dict[str, bytes]:
    """The files a run's content is judged by: Vipsania's GFF3, proteins and coding sequences, the normalised copy and the candidates table (not its log, which has times)."""
    names = [out / "raw" / "vipsania" / n for n in ("vipsania.gff3", "vipsania.faa", "vipsania.cds.fna")]
    names += [out / "candidates" / n for n in ("vipsania.gff3", "vipsania.tsv")]
    return {p.name + ("" if p.parent.name == "vipsania" else ".normalised"): p.read_bytes() for p in names if p.is_file()}


_REAL_RUNS: dict[int, Path] = {}


def _real_run(tmp_path_factory, cpus: int) -> Path:
    """The real run on the 60 kb fragment, once per CPU count for the whole module (about 90 s at 4 CPUs)."""
    if cpus not in _REAL_RUNS:
        out = tmp_path_factory.mktemp(f"vipsania_cpus{cpus}") / "out"
        result = vp.run_vipsania(_guard_of(REAL / "af293_chr1_frag60k.fasta"), out, cpus=cpus, limit=limit(30))
        assert result.answered, result.reason
        _REAL_RUNS[cpus] = out
    return _REAL_RUNS[cpus]


@pytest.mark.integration
class TestTheRealVipsania:
    def test_the_60_kb_fragment_runs_at_the_contexts_chunk_length_and_translates_to_vipsanias_proteins(self, tmp_path_factory, real_vipsania):
        out = _real_run(tmp_path_factory, 4)
        record = json.loads((out / "candidates" / "vipsania.run.json").read_text())
        facts = record["run"]["parameters"]
        # 60 kb is under the context and over a tenth of it: it is predicted at the whole context, padded
        assert (facts["context"], facts["maximal_chunk_length"], facts["group_chunk_lengths"], facts["batch_size"]) == (CONTEXT, CONTEXT, [CONTEXT], 1)
        assert facts["annotated_sequences"] == 1 and facts["genes_after_postprocessing"] == 18 and record["candidates"] == 18
        assert record["run"]["method"] == "upstream:vipsania@1.1.0" and record["run"]["model_sha256"] == vp.VIPSANIA_MODEL_FILES[vp.VIPSANIA_WEIGHTS_FILE][1]
        guard_result = _guard_of(REAL / "af293_chr1_frag60k.fasta")
        normalised = out / "candidates" / "vipsania.gff3"
        models = read_gff3_gene_models(normalised)
        proteins = read_fasta(out / "raw" / "vipsania" / "vipsania.faa", key=vp.transcript_key)
        found = candidates_from_models(
            models, tool="vipsania", method="upstream:vipsania@1.1.0", seqid=guard_result.record_id, length=guard_result.length, source=normalised, proteins=proteins
        )
        assert len(found) == 18
        for candidate in found:
            derived = translate_segments(guard_result.sequence, candidate.strand, [(s.start, s.end) for s in candidate.segments])
            assert derived == candidate.protein, candidate.candidate_id
        assert not (out / "raw" / "vipsania" / "tmp").exists()

    def test_a_rerun_is_identical_and_so_are_one_and_four_cpus(self, tmp_path_factory, real_vipsania):
        four = _outputs(_real_run(tmp_path_factory, 4))
        one = _outputs(_real_run(tmp_path_factory, 1))
        again = tmp_path_factory.mktemp("vipsania_again") / "out"
        assert vp.run_vipsania(_guard_of(REAL / "af293_chr1_frag60k.fasta"), again, cpus=4, limit=limit(30)).answered
        assert set(four) == {"vipsania.gff3", "vipsania.faa", "vipsania.cds.fna", "vipsania.gff3.normalised", "vipsania.tsv.normalised"}
        assert one == four, "1 CPU differs from 4 (decision 17)"
        assert _outputs(again) == four, "a rerun differs"

    def test_the_genes_of_a_record_do_not_change_next_to_another_record(self, tmp_path_factory, tmp_path, real_vipsania):
        """The contig-independence check of the card: the fragment alone against the same record in a two-record file (test-only: the guard accepts one record). The other record is the
        reverse complement of the fragment's first 30 kb. Both are over a tenth of the context, so they share one group and are predicted at the whole context, one chunk each."""
        fragment = _guard_of(REAL / "af293_chr1_frag60k.fasta")
        from Bio.Seq import Seq

        other = str(Seq(fragment.sequence[:30_000]).reverse_complement())
        two = tmp_path / "two.fa"
        two.write_text(fasta_text(fragment.record_id, fragment.sequence) + fasta_text("other_record", other))
        raw = tmp_path / "raw"
        raw.mkdir()
        python = vp.vipsania_env_python()
        assert python is not None
        from funsuite_bgc_np.gene_prediction.runner import predictor_environment

        done = subprocess.run(
            vp.vipsania_python_command(python, two, raw, vp.vipsania_model_arguments(), vp.vipsania_parameters()),
            env=predictor_environment(python.parent, 4, {"TMPDIR": str(raw), "TF_NUM_INTRAOP_THREADS": "4", "TF_NUM_INTEROP_THREADS": "4", "WANDB_MODE": "disabled"}),
            cwd=raw, capture_output=True, text=True, timeout=1800,
        )  # fmt: skip
        assert done.returncode == 0, done.stdout + done.stderr
        log = vp.parse_vipsania_log((raw / "vipsania.log").read_text())
        assert log.annotated_sequences == 2 and log.group_chunk_lengths == (CONTEXT,)

        def structures(gff3: Path, seqid: str) -> list[tuple]:
            lines = [line.split("\t") for line in gff3.read_text().splitlines() if line and not line.startswith("#")]
            return [(c[2], int(c[3]), int(c[4]), c[6], c[7]) for c in lines if c[0] == seqid and c[2] in ("gene", "CDS")]

        alone = structures(_real_run(tmp_path_factory, 4) / "raw" / "vipsania" / "vipsania.gff3", fragment.record_id)
        together = structures(raw / "vipsania.gff3", fragment.record_id)
        assert alone and structures(raw / "vipsania.gff3", "other_record")
        assert together == alone, "the genes of a record changed next to another record"

    def test_a_sequence_without_a_gene_is_an_answer_and_a_sequence_under_1000_bp_is_not(self, tmp_path, real_vipsania):
        polya = tmp_path / "polya.fa"
        polya.write_text(">polyA\n" + "A" * 3000 + "\n")
        result = vp.run_vipsania(_guard_of(polya), tmp_path / "polya_out", cpus=1, limit=limit(10))
        assert result.answered and result.candidates == () and result.run.genes_called == 0
        assert result.run.parameters["group_chunk_lengths"] == [3200]  # a sequence under a tenth of the context: a chunk of its own length, a multiple of 400
        tiny = tmp_path / "tiny.fa"
        tiny.write_text(">tiny\n" + "ACGTTGCAAC" * 80 + "\n")
        skipped = vp.run_vipsania(_guard_of(tiny), tmp_path / "tiny_out", cpus=1, limit=limit(10))
        assert not skipped.answered and "annotated 0 sequence(s)" in skipped.reason and "minimum size of 1,000 bp" in skipped.reason

    def test_the_run_needs_no_network(self, tmp_path, real_vipsania):
        if sys.platform != "darwin" or not shutil.which("sandbox-exec"):
            pytest.skip("the operating system's network sandbox (sandbox-exec) is available on macOS only")
        profile = tmp_path / "deny-net.sb"
        profile.write_text("(version 1)\n(allow default)\n(deny network*)\n")
        out = tmp_path / "out"
        out.mkdir()
        script = tmp_path / "inner.py"
        script.write_text(
            "import sys\nfrom pathlib import Path\n"
            "from funsuite_bgc_np.gene_prediction import vipsania\nfrom funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input\n"
            "from funsuite_bgc_np.reporting import TimeLimit\n"
            "g = check_single_sequence_input(Path(sys.argv[1]), 1192580)\n"
            "r = vipsania.run_vipsania(g, Path(sys.argv[2]), cpus=1, limit=TimeLimit.start('vipsania', 10, tool='Vipsania'))\n"
            "print('ANSWERED' if r.answered else 'FAILED: ' + r.reason)\n"
        )
        done = subprocess.run(
            ["sandbox-exec", "-f", str(profile), sys.executable, str(script), str(FIXTURES / "synthetic_single.fasta"), str(out)],
            capture_output=True, text=True, timeout=900, env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
        )  # fmt: skip
        assert "ANSWERED" in done.stdout, done.stdout + done.stderr
