"""Gene Prediction: Helixer + HelixerPost's installation and pre-flight, the runner, ``funsuite helixer`` and the strategy ``helixer`` (T556, ``docs/gene_prediction.md`` §4.5).

``funsuite setup --tools helixer`` creates the helper environment ``funsuite-helixer`` (``workflow/envs/helixer.yaml`` and ``helixer.post-deploy.sh``: Helixer, GeenuFF, dustdas,
tensorflow-addons, keras-layer-normalization and SQLAlchemy installed hash-checked, HelixerPost built against the environment's HDF5 1.12.1 with a pinned ``Cargo.lock``) and downloads the model
``fungi_v0.3_a_0100`` into ``third_party/helixer`` (``FUNSUITE_HELIXER_DIR``), pinned by size and sha256. A run never downloads: ``Helixer.py`` is always started with
``--model-filepath <local file>``, never ``--lineage``, which fetches a model list from GitHub and downloads models.

The unit tier installs a synthetic model with the real installer (the pin is replaced by the synthetic file's own), runs the pre-flight with stand-in probes and runs FunSuite's side of the runner's
contract against a stand-in ``Helixer.py`` in a fake helper environment that writes files in the format of the real tool (``tests/gene_prediction_runner_testkit.py``), including the failure the real
script hides (it exits 0 when HelixerPost fails). The integration tier at the end runs the real Helixer and HelixerPost in their helper environment (``FUNSUITE_HELIXER_ENV``, model in
``FUNSUITE_HELIXER_DIR``) on the T546 synthetic sequence, a poly-A input, an 800 bp input and the 60 kb fragment of *Aspergillus fumigatus* Af293 chromosome 1, shows that a rerun, 1 versus 4
CPUs and another ``--species`` leave the genes unchanged, and denies the network to the process by the operating system where the platform allows it.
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
from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.gene_prediction import STRATEGY_TOOLS, helixer as hx, strategy_tools
from funsuite_bgc_np.gene_prediction.candidates import candidates_from_models, normalise_gff3
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.runner import CONSOLE_FILE, fasta_text
from funsuite_bgc_np.gene_prediction.strategies import PREDICTOR_RUNNERS, run_single_predictor_strategy, runnable_strategies
from funsuite_bgc_np.pipeline_steps import GENE_PREDICTION
from funsuite_bgc_np.reporting import TimeLimit
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL, required_tools_for_step

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_runner_testkit import (  # noqa: E402
    fake_helixer_environment,
    policy_at_least,
    helixer_gff3,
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


def _conda_pins(spec: Path) -> dict[str, str]:
    """``{package: version}`` of the conda dependencies of a spec (``name=version`` and ``name=version=build``)."""
    pins: dict[str, str] = {}
    for item in yaml.safe_load(spec.read_text(encoding="utf-8"))["dependencies"]:
        if isinstance(item, str) and "=" in item:
            name, version, *_ = item.split("=")
            pins[name] = version
    return pins


# --------------------------------------------------------------------------------------------------------------------
# The pins, the specs, the post-deploy script and the lock say the same thing


class TestThePinsAgreeWithTheSpec:
    def test_conda_pins_equal_the_pre_flight_pins(self):
        pins = _conda_pins(ENVS / "helixer.yaml")
        pip_installed = {"helixer", "geenuff", "dustdas", "tensorflow-addons", "keras-layer-normalization", "SQLAlchemy"}  # the post-deploy script's
        aliases = {"scikit-learn": "scikit-learn", "SQLAlchemy": "sqlalchemy"}
        for dist, wanted in hx.HELIXER_PINNED_VERSIONS.items():
            if dist not in pip_installed:
                assert pins.get(aliases.get(dist, dist)) == wanted, dist
        assert pins["python"] == "3.10.14" and pins["hdf5"] == hx.HELIXER_HDF5_VERSION and pins["h5py"] == "3.6.0"
        dependencies = yaml.safe_load((ENVS / "helixer.yaml").read_text(encoding="utf-8"))["dependencies"]
        assert "tensorflow=2.15.0=cpu_py310*" in dependencies and "hdf5=1.12.1=nompi*" in dependencies  # the CPU build of TensorFlow; HDF5 hdf5-sys 0.8.1 accepts
        assert {"coreutils", "git", "rust"} <= set(pins)  # md5sum and git are run by name by Helixer.py; rust builds HelixerPost
        assert set(hx.HELIXER_PACKAGES) == set(hx.HELIXER_PINNED_VERSIONS)

    def test_hdf5_is_the_newest_that_hdf5_sys_0_8_1_accepts(self):
        """hdf5-sys 0.8.1 accepts 1.8.5-1.8.21, 1.10.0-1.10.8 and 1.12.0-1.12.1; the lock names that crate."""
        lock = (ENVS / "helixer_post.Cargo.lock").read_text(encoding="utf-8")
        assert re.search(r'name = "hdf5-sys"\nversion = "0\.8\.1"', lock)
        assert tuple(int(part) for part in hx.HELIXER_HDF5_VERSION.split(".")) == (1, 12, 1)

    def test_the_lock_is_the_pinned_one(self):
        assert hashlib.sha256((ENVS / "helixer_post.Cargo.lock").read_bytes()).hexdigest() == hx.HELIXER_POST_LOCK_SHA256
        script = (ENVS / "helixer.post-deploy.sh").read_text(encoding="utf-8")
        assert f"lock_sha256={hx.HELIXER_POST_LOCK_SHA256}" in script  # in the script's code lines, so the spec fingerprint changes with the lock
        assert "cargo build --release --locked" in script

    def test_post_deploy_installs_every_source_by_hash_without_dependencies(self):
        script = (ENVS / "helixer.post-deploy.sh").read_text(encoding="utf-8")
        assert "--no-deps" in script and "--no-build-isolation" in script and "--require-hashes" in script
        for _name, (_size, digest) in hx.HELIXER_ARCHIVES.items():
            assert digest in script, _name
        assert f"post_sha256={hx.HELIXER_ARCHIVES['HelixerPost v0.3.0'][1]}" in script
        assert hx.HELIXER_COMMIT in script and hx.HELIXER_POST_COMMIT in script
        for requirement in ("tensorflow-addons==0.23.0", "keras-layer-normalization==0.16.0", "SQLAlchemy==1.3.22"):
            assert requirement in script
        hashes = re.findall(r"--hash=sha256:([0-9a-f]{64})", script)
        assert len(hashes) == 7 and len(set(hashes)) == 7  # two wheels of tensorflow-addons, two sdists, three archives
        assert "DISABLE_SQLALCHEMY_CEXT=1" in script and "rpath" in script
        assert hx.HELIXER_PINNED_VERSIONS["helixer"] == hx.HELIXER_VERSION == hx.HELIXER_TAG.lstrip("v")

    def test_every_pin_is_a_size_and_a_sha256(self):
        for size, digest in [hx.HELIXER_MODEL_FILE, *hx.HELIXER_ARCHIVES.values()]:
            assert isinstance(size, int) and size > 0 and SHA256.match(digest)
        # the figures the card recorded, read again at Zenodo and GitHub on 2026-10-30
        assert hx.HELIXER_MODEL_FILE == (25_089_032, "8771f071769931519da8b504216fb16d1a97cc031034419bcf884a2f5d0a52cf")
        assert hx.HELIXER_MODEL_MD5 == "c62d9615e722c2f927a0de3f4fcf5b70" and hx.HELIXER_MODEL_ZENODO == "10836346"
        assert hx.HELIXER_COMMIT == "d17bb496b8842542590644b2437798711c0125d5" and hx.HELIXER_POST_COMMIT == "77e77102d0ab8affa7046ffc3947e5a065d59fe0"
        assert hx.HELIXER_MODEL_FILE_NAME == "fungi/fungi_v0.3_a_0100.h5" and hx.HELIXER_MODEL_URL.startswith("https://zenodo.org/records/10836346/files/")

    def test_the_provenance_label_and_the_numbers_a_run_passes(self):
        assert hx.helixer_method() == "upstream:helixer@0.3.7"
        assert hx.helixer_parameters() == {
            "subsequence_length": 21384, "batch_size": 32, "window_size": 100, "edge_threshold": 0.1, "peak_threshold": 0.8, "min_coding_length": 60,
        }  # fmt: skip
        assert 21384 % 9 == 0  # a multiple of the model's timestep width, which Helixer.py asserts
        assert policy_at_least(1, 5, 0) and TOOL_TIMEOUTS_MIN["helixer"] == 1440


# --------------------------------------------------------------------------------------------------------------------
# Registration


class TestTheRegistries:
    def test_a_helper_env_without_the_funsuite_package_built_natively(self):
        spec = TOOL_ENVS["helixer"]
        assert (spec.name, spec.variable, spec.carries_funsuite) == ("funsuite-helixer", "FUNSUITE_HELIXER_ENV", False)
        assert spec.rosetta is False and spec.macos_file is None and spec.licensed is False  # TensorFlow 2.15 and HDF5 1.12.1 build natively on osx-arm64
        assert spec.post_deploy is not None and spec.post_deploy.is_file() and spec.path.is_file()
        assert yaml.safe_load(spec.path.read_text(encoding="utf-8"))["name"] == "funsuite-helixer"
        assert (hx.HELIXER_ENV_VAR, hx.HELIXER_ENV_FILE, hx.HELIXER_ENV_NAME) == ("FUNSUITE_HELIXER_ENV", "workflow/envs/helixer.yaml", "funsuite-helixer")

    def test_it_is_created_from_the_linux_spec_on_linux_only(self):
        """T658: rust 1.99.1 and hdf5 1.12.1 cannot share an environment on linux-64, so Linux takes ``helixer_linux.yaml``: the same pins but for rust and for matplotlib's Qt-free build."""
        base = next(spec for spec in setup_envs.TOOL_ENV_SPECS if spec.key == "helixer")
        linux, macos = setup_envs.for_host(base, "linux"), setup_envs.for_host(base, "darwin")
        assert linux.file == hx.HELIXER_LINUX_ENV_FILE == "workflow/envs/helixer_linux.yaml" and macos.file == hx.HELIXER_ENV_FILE
        assert macos.post_deploy == ENVS / "helixer.post-deploy.sh" and linux.post_deploy == ENVS / "helixer_linux.post-deploy.sh"
        shared = yaml.safe_load((ENVS / "helixer.yaml").read_text(encoding="utf-8"))
        twin = yaml.safe_load((ENVS / "helixer_linux.yaml").read_text(encoding="utf-8"))
        assert {k: v for k, v in twin.items() if k != "dependencies"} == {k: v for k, v in shared.items() if k != "dependencies"}
        assert [d for d in twin["dependencies"] if d not in shared["dependencies"]] == ["matplotlib-base=3.10.1", "rust=1.77.2"]
        assert [d for d in shared["dependencies"] if d not in twin["dependencies"]] == ["matplotlib=3.10.1", "rust=1.99.1"]
        assert {n: v for n, v in _conda_pins(ENVS / "helixer_linux.yaml").items() if n not in ("rust", "matplotlib-base")} == {
            n: v for n, v in _conda_pins(ENVS / "helixer.yaml").items() if n not in ("rust", "matplotlib")
        }
        assert TOOL_ENVS["helixer"].file == (hx.HELIXER_LINUX_ENV_FILE if sys.platform.startswith("linux") else hx.HELIXER_ENV_FILE)

    def test_the_linux_post_deploy_script_is_the_shared_one_with_its_own_cargo_lock_and_a_private_hdf5_root(self):
        """The twin script is the shared one but for the lock it builds with (version 3: cargo 1.77 cannot read 4; the same crates; its own pinned sha256) and the HDF5 root
        it builds against (conda-forge's linux HDF5 has the Direct VFD, which hdf5-sys 0.8.1 cannot compile against)."""
        shared = (ENVS / "helixer.post-deploy.sh").read_text(encoding="utf-8")
        twin = (ENVS / "helixer_linux.post-deploy.sh").read_text(encoding="utf-8")
        code = lambda text: [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]  # noqa: E731
        lock4 = (ENVS / "helixer_post.Cargo.lock").read_bytes()
        lock3 = (ENVS / "helixer_post_linux.Cargo.lock").read_bytes()
        assert lock4.replace(b"\nversion = 4\n", b"\nversion = 3\n", 1) == lock3
        assert b'source = "registry+' in lock3 and b"git+" not in lock3, "a v3 and a v4 lock differ in the version line alone only for registry crates"
        sha4, sha3 = hashlib.sha256(lock4).hexdigest(), hashlib.sha256(lock3).hexdigest()
        assert f"lock_sha256={sha4}" in shared and f"lock_sha256={sha3}" in twin
        normalised = [line.replace(sha3, sha4).replace("helixer_post_linux.Cargo.lock", "helixer_post.Cargo.lock") for line in code(twin)]
        added = [line for line in normalised if line not in code(shared)]
        assert 'HDF5_DIR="$hdf5_root"' in "\n".join(added) and all("hdf5_root" in line or "H5" in line or line.strip() in {"fi", "done", "exit 1", 'echo "H5pubconf.h still defines H5_HAVE_DIRECT" >&2'} or line.startswith(("    ", "for header", "if grep")) for line in added), added
        assert [line for line in code(shared) if line not in normalised] == ["    CARGO_HOME=\"$work/cargo_home\" HDF5_DIR=\"$prefix\" RUSTFLAGS=\"-C link-arg=-Wl,-rpath,$prefix/lib\" \\"], "the shared script's only line the twin changes is the one that names the HDF5 root"
        assert "H5_HAVE_DIRECT" in twin and "H5_HAVE_DIRECT" not in shared

    def test_a_setup_step_and_a_pre_flight_name(self):
        assert "helixer" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["helixer"].helpers == ("helixer",)
        assert SETUP_STEP_BY_TOOL["helixer"].licensed is False and SETUP_STEP_BY_TOOL["helixer"].rule_envs == ()
        assert "helixer" in [step.tool for step in setup_tools.setup_plan()] and "helixer" in setup_envs.TOOL_ENVS
        assert setup_tools.DEEP_SHA256_CHECKS["helixer"] is hx.helixer_deep_problems

    def test_the_asset_root_follows_its_variable(self, monkeypatch, tmp_path):
        assert hx.HELIXER_DIR_VAR == "FUNSUITE_HELIXER_DIR"
        monkeypatch.setenv("FUNSUITE_HELIXER_DIR", str(tmp_path / "elsewhere"))
        assert hx.helixer_root() == (tmp_path / "elsewhere").resolve()
        assert "FUNSUITE_HELIXER_DIR names this directory" in hx.helixer_asset_problems()[0]

    def test_the_variables_have_their_rows_in_the_docs_and_claude_md(self):
        for document in (("docs/installation.md", "docs/setup_assets.md"), ("CLAUDE.md",)):
            text = "".join((REPO_ROOT / name).read_text(encoding="utf-8") for name in document)
            for variable in ("FUNSUITE_HELIXER_DIR", "FUNSUITE_HELIXER_ENV"):
                assert variable in text, (document, variable)

    def test_combined_lists_helixer_as_a_member(self):
        assert "helixer" in strategy_tools("combined") and strategy_tools("combined")[:3] == ["geneml", "tiberius", "vipsania"]
        assert required_tools_for_step(GENE_PREDICTION, strategy="helixer") == ["helixer", "starfish"]
        assert "helixer" in required_tools_for_step(GENE_PREDICTION, strategy="combined")
        assert STEP_TOOL_ORDER[GENE_PREDICTION][3] == "helixer" and STRATEGY_TOOLS["helixer"] == ("helixer",)

    def test_bootstrap_helixer_is_a_command(self):
        assert build_parser().parse_args(["bootstrap-helixer"]).command == "bootstrap-helixer"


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
# The installation (a synthetic model, the real installer)


@pytest.fixture
def installer(tmp_path, monkeypatch, no_network):
    """The installer with a small pin: one synthetic model file, served by a stand-in download (no network)."""
    data = b"m" * 2048
    pin = (len(data), hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(hx, "HELIXER_MODEL_FILE", pin)
    downloads: list[str] = []

    def download(url, target, size, digest, *, tool, pins_file, reporter=None):  # noqa: ANN001
        downloads.append(url)
        assert (url, (size, digest), tool) == (hx.HELIXER_MODEL_URL, pin, "helixer")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    monkeypatch.setattr(hx, "download_pinned", download)
    return tmp_path / "helixer-root", downloads, data


class TestTheInstallation:
    def test_bootstrap_installs_the_pinned_model_and_nothing_else(self, installer):
        root, downloads, _data = installer
        assert hx.helixer_asset_problems(root) and "funsuite setup --tools helixer" in hx.helixer_asset_problems(root)[0]
        hx.bootstrap_helixer(target_dir=root)
        assert downloads == [hx.HELIXER_MODEL_URL] and hx.helixer_asset_problems(root, deep=True) == []
        assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()) == sorted([hx.HELIXER_MANIFEST, hx.HELIXER_MODEL_FILE_NAME])
        manifest = json.loads((root / hx.HELIXER_MANIFEST).read_text())
        assert manifest["commit"] == hx.HELIXER_COMMIT and manifest["helixer_post"]["commit"] == hx.HELIXER_POST_COMMIT and manifest["model"] == "fungi_v0.3_a_0100"
        assert manifest["model_source"]["licence"] == "CC-BY-4.0" and manifest["model_source"]["md5"] == hx.HELIXER_MODEL_MD5
        assert hx.model_path(root) == root / "fungi" / "fungi_v0.3_a_0100.h5"

    def test_bootstrap_prints_the_licence_notice_first(self, installer, capsys):
        root, _downloads, _data = installer
        hx.bootstrap_helixer(target_dir=root)
        out = capsys.readouterr().out
        assert "GPL-3.0" in out and "CC-BY-4.0" in out and out.index("NOTICE") < out.index("assets ready")

    def test_bootstrap_is_idempotent_and_repairs_a_changed_model(self, installer):
        root, downloads, _data = installer
        hx.bootstrap_helixer(target_dir=root)
        downloads.clear()
        hx.bootstrap_helixer(target_dir=root)
        assert downloads == []
        hx.model_path(root).write_bytes(b"x" * 10)
        hx.bootstrap_helixer(target_dir=root)
        assert downloads == [hx.HELIXER_MODEL_URL] and hx.helixer_asset_problems(root, deep=True) == []

    def test_a_deleted_model_is_a_preflight_failure_naming_the_setup_command(self, installer):
        root, _downloads, _data = installer
        hx.bootstrap_helixer(target_dir=root)
        hx.model_path(root).unlink()
        problems = hx.helixer_asset_problems(root)
        assert len(problems) == 1 and "model file missing or changed" in problems[0] and "funsuite setup --tools helixer" in problems[0]

    def test_a_run_sizes_the_file_and_setup_compares_the_sha256(self, installer):
        root, _downloads, data = installer
        hx.bootstrap_helixer(target_dir=root)
        hx.model_path(root).write_bytes(b"x" * len(data))  # the pinned size, another content
        assert hx.helixer_asset_problems(root) == []
        deep = hx.helixer_asset_problems(root, deep=True)
        assert len(deep) == 1 and "does not match the pinned sha256" in deep[0] and "funsuite setup --tools helixer" in deep[0]

    def test_a_download_that_is_not_the_pinned_file_installs_nothing(self, tmp_path, monkeypatch, no_network):
        from funsuite_bgc_np.gene_prediction import assets

        class Response:
            def __init__(self):
                self.buffer = [b"not the model", b""]

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self, _size):
                return self.buffer.pop(0)

        monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=None: Response())
        monkeypatch.setattr(hx, "HELIXER_MODEL_FILE", (13, "0" * 64))
        monkeypatch.setattr(hx, "download_pinned", assets.download_pinned)
        with pytest.raises(RuntimeError, match="Review the pins in src/funsuite_bgc_np/gene_prediction/helixer.py"):
            hx.bootstrap_helixer(target_dir=tmp_path / "root")
        assert not list((tmp_path / "root").rglob("*.part")) and not hx.model_path(tmp_path / "root").exists()


# --------------------------------------------------------------------------------------------------------------------
# The local-model form of a run: the network is closed


class TestARunNeverDownloadsTheModel:
    def test_the_arguments_name_the_local_file_and_the_subsequence_length(self, installer):
        root, _downloads, _data = installer
        hx.bootstrap_helixer(target_dir=root)
        arguments = hx.helixer_model_arguments(root)  # the sockets are closed: no_network is part of the fixture
        assert arguments == ["--model-filepath", str(root / "fungi" / "fungi_v0.3_a_0100.h5"), "--subsequence-length", "21384"]
        assert "--lineage" not in arguments

    def test_without_the_model_nothing_is_downloaded_in_its_place(self, installer):
        root, downloads, _data = installer
        with pytest.raises(RuntimeError, match="Helixer is not installed") as caught:
            hx.helixer_model_arguments(root)
        assert "funsuite setup --tools helixer" in str(caught.value) and downloads == []

    def test_the_command_never_names_a_lineage(self):
        """With ``--lineage`` ``Helixer.py`` fetches a model list from GitHub and downloads models (``helixer/core/data.py``)."""
        command = hx.helixer_python_command(
            Path("/env/bin/python"), Path("/in/s.fa"), Path("/out/raw/helixer"), ["--model-filepath", "/m.h5", "--subsequence-length", "21384"], hx.helixer_parameters(), "unknown"
        )
        assert "--lineage" not in command and "--downloaded-model-path" not in command and "--config-path" not in command

    def test_the_source_never_builds_a_lineage_argument(self):
        tree = ast.parse(inspect.getsource(hx))
        docstrings = {ast.get_docstring(node) for node in ast.walk(tree) if isinstance(node, ast.FunctionDef | ast.Module | ast.ClassDef)}
        constants = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
        assert [c for c in constants if c.strip() == "--lineage" and c not in docstrings] == []

    def test_the_preflights_open_no_connection(self, no_network, monkeypatch, tmp_path):
        python = tmp_path / "bin" / "python"
        python.parent.mkdir()
        python.write_text("")
        monkeypatch.setenv("FUNSUITE_HELIXER_ENV", str(tmp_path))
        assert hx.check_helixer_health()["ready"] is False  # no package, no program and no model: it fails, and says so, without a socket


# --------------------------------------------------------------------------------------------------------------------
# The pre-flight (stand-in probes)


class TestPreflight:
    def test_without_the_variable_the_message_names_it_and_the_remedy(self, monkeypatch, installer):
        root, _downloads, _data = installer
        monkeypatch.delenv("FUNSUITE_HELIXER_ENV", raising=False)
        monkeypatch.setenv("FUNSUITE_HELIXER_DIR", str(root))
        hx.bootstrap_helixer(target_dir=root)
        status = hx.check_helixer_health()
        assert status["ready"] is False and status["binaries"]["helixer_env_python"] is False and all(status["assets"].values())
        assert "FUNSUITE_HELIXER_ENV" in status["errors"][0] and "funsuite setup --tools helixer" in status["errors"][0]

    def _ready_env(self, monkeypatch, tmp_path, root):
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir(exist_ok=True)
        for name in ("python", *hx.HELIXER_BINARIES):
            (bin_dir / name).write_text("")
        monkeypatch.setenv("FUNSUITE_HELIXER_ENV", str(tmp_path))
        monkeypatch.setenv("FUNSUITE_HELIXER_DIR", str(root))
        monkeypatch.setattr(hx, "module_status", lambda _python, modules: {dist: True for dist in modules.values()})
        monkeypatch.setattr(hx, "unmet_requirements", lambda _python, _dist: [])
        monkeypatch.setattr(hx, "distribution_version", lambda _python, dist: hx.HELIXER_PINNED_VERSIONS[dist])
        monkeypatch.setattr(hx, "_hdf5_version", lambda _python: hx.HELIXER_HDF5_VERSION)
        monkeypatch.setattr(hx, "_post_binary_prints_usage", lambda _binary: True)

    def test_a_ready_environment_passes(self, monkeypatch, tmp_path, installer):
        root, _downloads, _data = installer
        hx.bootstrap_helixer(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        status = hx.check_helixer_health()
        assert status["ready"] is True and status["errors"] == [] and status["versions"]["helixer"] == "0.3.7" and status["versions"]["hdf5"] == "1.12.1"
        assert all(status["binaries"].values())

    def test_a_wrong_version_is_a_failure_naming_the_pin(self, monkeypatch, tmp_path, installer):
        root, _downloads, _data = installer
        hx.bootstrap_helixer(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        monkeypatch.setattr(hx, "distribution_version", lambda _python, dist: "9.9.9" if dist == "tensorflow" else hx.HELIXER_PINNED_VERSIONS[dist])
        status = hx.check_helixer_health()
        assert status["ready"] is False and len(status["errors"]) == 1 and "tensorflow 9.9.9" in status["errors"][0] and "2.15.0 is pinned" in status["errors"][0]

    def test_another_hdf5_than_the_one_helixerpost_is_built_against_is_a_failure(self, monkeypatch, tmp_path, installer):
        root, _downloads, _data = installer
        hx.bootstrap_helixer(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        monkeypatch.setattr(hx, "_hdf5_version", lambda _python: "1.14.6")
        (error,) = hx.check_helixer_health()["errors"]
        assert "HDF5 1.14.6" in error and "built against 1.12.1" in error and "hdf5-sys 0.8.1" in error

    def test_a_missing_program_is_a_failure_naming_it(self, monkeypatch, tmp_path, installer):
        root, _downloads, _data = installer
        hx.bootstrap_helixer(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        (tmp_path / "bin" / "md5sum").unlink()
        status = hx.check_helixer_health()
        assert status["ready"] is False and status["binaries"]["md5sum"] is False
        assert "md5sum is missing from the Helixer helper environment's bin/" in status["errors"][0]

    def test_a_helixerpost_that_does_not_run_is_a_failure(self, monkeypatch, tmp_path, installer):
        root, _downloads, _data = installer
        hx.bootstrap_helixer(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        monkeypatch.setattr(hx, "_post_binary_prints_usage", lambda _binary: False)
        (error,) = hx.check_helixer_health()["errors"]
        assert "does not print its usage and exit 1" in error and "helixer.post-deploy.sh" in error

    def test_a_deleted_model_fails_the_preflight_with_the_setup_command(self, monkeypatch, tmp_path, installer):
        root, _downloads, _data = installer
        hx.bootstrap_helixer(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        hx.model_path(root).unlink()
        status = hx.check_helixer_health()
        assert status["ready"] is False and status["assets"]["model"] is False and "funsuite setup --tools helixer" in status["errors"][0]

    def test_a_missing_package_and_an_unmet_requirement_are_failures_but_htseq_is_not(self, monkeypatch, tmp_path, installer):
        root, _downloads, _data = installer
        hx.bootstrap_helixer(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        monkeypatch.setattr(hx, "module_status", lambda _python, modules: {dist: dist != "geenuff" for dist in modules.values()})
        status = hx.check_helixer_health()
        assert status["ready"] is False and "geenuff" in status["errors"][0] and "helixer.post-deploy.sh" in status["errors"][0]
        monkeypatch.setattr(hx, "module_status", lambda _python, modules: {dist: True for dist in modules.values()})
        monkeypatch.setattr(hx, "unmet_requirements", lambda _python, _dist: ["HTSeq (not installed)"])  # declared by Helixer, imported by its RNA-seq evaluation only
        assert hx.check_helixer_health()["ready"] is True
        monkeypatch.setattr(hx, "unmet_requirements", lambda _python, _dist: ["HTSeq (not installed)", "SQLAlchemy==1.3.22 (installed 2.0.0)"])
        assert "requirements of helixer are not met" in hx.check_helixer_health()["errors"][0]

    def test_setup_and_check_only_also_compare_the_sha256(self, monkeypatch, tmp_path, installer):
        root, _downloads, data = installer
        hx.bootstrap_helixer(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        hx.model_path(root).write_bytes(b"x" * len(data))
        assert setup_tools.check_tool_health("helixer")["ready"] is True  # the run's pre-flight sizes the file
        verified = setup_tools.verify_tool(SETUP_STEP_BY_TOOL["helixer"])  # setup and --check-only compare the bytes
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
    """A fake helper environment (FUNSUITE_HELIXER_ENV), a fake model with its own pin, and a scenario writer."""
    prefix = fake_helixer_environment(tmp_path)
    monkeypatch.setenv("FUNSUITE_HELIXER_ENV", str(prefix))
    model = tmp_path / "fungi" / "fungi_v0.3_a_0100.h5"
    model.parent.mkdir()
    model.write_bytes(b"stand-in model")
    monkeypatch.setattr(hx, "model_path", lambda root=None: model)
    monkeypatch.setattr(hx, "HELIXER_MODEL_FILE", (model.stat().st_size, hashlib.sha256(model.read_bytes()).hexdigest()))
    monkeypatch.setattr(hx, "helixer_model_arguments", lambda root=None: ["--model-filepath", str(model), "--subsequence-length", "21384"])
    monkeypatch.setattr(hx, "distribution_version", lambda python, distribution: hx.HELIXER_VERSION)
    calls = tmp_path / "calls.jsonl"
    scenario_file = tmp_path / "scenario.json"
    monkeypatch.setenv("FAKE_PREDICTOR_SCENARIO", str(scenario_file))
    sequence, genes = sequence_and_genes

    class Fake:
        env = prefix
        model_file = model
        call_log = calls

        @staticmethod
        def scenario(**changes: Any) -> Path:
            scenario: dict[str, Any] = {
                "tool": "helixer",
                "calls": str(calls),
                "gff3": helixer_gff3(SEQID, len(sequence), genes, species="unknown"),
                "console": "2026-10-30 00:33:35, I: Testing whether helixer_post_bin is correctly installed\n",
            }
            scenario.update(changes)
            return write_scenario(scenario_file, **scenario)

        @staticmethod
        def calls_made() -> list[dict[str, Any]]:
            return [json.loads(line) for line in calls.read_text().splitlines()] if calls.is_file() else []

    return Fake


def limit(minutes: float = 5) -> TimeLimit:
    return TimeLimit.start("helixer", minutes, tool="Helixer (test)")


def run(guard_result, out: Path, *, cpus: int = 2, minutes: float = 5, required: bool = True):
    return hx.run_helixer(guard_result, out, cpus=cpus, limit=limit(minutes), required=required)


# --------------------------------------------------------------------------------------------------------------------
# The console and the configuration


class TestTheConsole:
    def test_a_real_console_is_read(self):
        """The configuration and the success line Helixer.py printed for the 60 kb fragment of Af293 chromosome 1 (2026-10-30; the neural network's 500 log lines left out)."""
        text = (REAL / "helixer_real_60kb_console.txt").read_text(encoding="utf-8")
        config = hx.parse_helixer_config(text)
        assert (config["batch_size"], config["subsequence_length"], config["window_size"], config["edge_threshold"], config["peak_threshold"], config["min_coding_length"]) == (
            "32", "21384", "100", "0.1", "0.8", "60",
        )  # fmt: skip
        assert (config["overlap"], config["overlap_offset"], config["overlap_core_length"], config["no_multiprocess"], config["species"]) == ("True", "10692", "16038", "True", "unknown")
        assert hx.SUCCESS_LINE in text and hx.POST_FAILURE_LINE not in text
        expected = {**hx.helixer_parameters(), "overlap": True, "no_multiprocess": True, "species": "unknown"}
        assert hx.config_problems(config, expected) == []

    def test_a_console_without_the_block_is_not_accounted_for(self):
        assert hx.parse_helixer_config("nothing here\n") == {}
        (problem,) = hx.config_problems({}, {"batch_size": 32})
        assert "no 'Helixer.py config:' block" in problem

    def test_a_value_other_than_the_one_asked_for_is_a_problem(self):
        problems = hx.config_problems({"batch_size": "16", "window_size": "100"}, {"batch_size": 32, "window_size": 100, "peak_threshold": 0.8})
        assert problems == ["Helixer used batch_size = 16, not the 32 the run asked for", "Helixer's configuration has no 'peak_threshold'"]

    @pytest.mark.parametrize(
        ("organism", "label"),
        [(None, "unknown"), ("", "unknown"), ("Aspergillus fumigatus Af293", "Aspergillus_fumigatus_Af293"), ("a/b:c", "a_b_c"), ("...", "unknown"), ("x" * 100, "x" * 60)],
    )
    def test_the_species_label_is_safe_in_a_file_name_and_an_id(self, organism, label):
        class FakeGuard:
            pass

        guard_like = FakeGuard()
        guard_like.organism = {"organism": organism} if organism is not None else None  # type: ignore[attr-defined]
        assert hx.species_label(guard_like) == label  # type: ignore[arg-type]


# --------------------------------------------------------------------------------------------------------------------
# The command line


class TestTheCommand:
    def test_the_command_is_the_local_model_form(self):
        command = hx.helixer_python_command(
            Path("/env/bin/python"), Path("/out/input/s.fa"), Path("/out/raw/helixer"), ["--model-filepath", "/m.h5", "--subsequence-length", "21384"], hx.helixer_parameters(), "unknown"
        )
        assert command == [
            "/env/bin/python", "-I", "/env/bin/Helixer.py", "--model-filepath", "/m.h5", "--subsequence-length", "21384",
            "--batch-size", "32", "--window-size", "100", "--edge-threshold", "0.1", "--peak-threshold", "0.8", "--min-coding-length", "60",
            "--no-multiprocess", "--species", "unknown", "--fasta-path", "/out/input/s.fa",
            "--gff-output-path", "/out/raw/helixer/helixer.gff3", "--temporary-dir", "/out/raw/helixer/tmp",
        ]  # fmt: skip

    def test_the_flags_are_the_ones_helixer_py_has(self):
        """Read from ``Helixer.py --help`` and ``Helixer.py`` at v0.3.7."""
        accepted = {
            "--model-filepath", "--subsequence-length", "--batch-size", "--window-size", "--edge-threshold", "--peak-threshold", "--min-coding-length",
            "--no-multiprocess", "--species", "--fasta-path", "--gff-output-path", "--temporary-dir",
        }  # fmt: skip
        command = hx.helixer_python_command(Path("/p"), Path("/s.fa"), Path("/r"), ["--model-filepath", "/m", "--subsequence-length", "21384"], hx.helixer_parameters(), "u")
        assert {part for part in command if part.startswith("--")} == accepted


# --------------------------------------------------------------------------------------------------------------------
# The candidates


class TestTheCandidates:
    def test_utr_lines_and_separate_cds_ids_read_as_one_cds_per_transcript(self, tmp_path, sequence_and_genes):
        sequence, genes = sequence_and_genes
        raw = tmp_path / "raw.gff3"
        raw.write_text(helixer_gff3(SEQID, len(sequence), genes), encoding="utf-8")
        assert len(read_gff3_gene_models(raw).cds_groups) == 4  # as written, every exon is a CDS of its own for FunSuite's reader (T409)
        normalised = normalise_gff3(raw, tmp_path / "helixer.gff3", tool="Helixer")
        models = read_gff3_gene_models(normalised.path)
        assert sorted(models.cds_groups) == ["unknown_SYN000001.1_000001.1_CDS", "unknown_SYN000001.1_000002.1_CDS"]
        assert normalised.scores == {} and normalised.shared_cds_ids == 4  # Helixer gives no score
        found = candidates_from_models(models, tool="helixer", method="upstream:helixer@0.3.7", seqid=SEQID, length=len(sequence), source=normalised.path)
        assert [(c.candidate_id, c.strand, c.score, c.protein) for c in found] == [
            ("unknown_SYN000001.1_000001.1", 1, None, None),
            ("unknown_SYN000001.1_000002.1", -1, None, None),
        ]
        for candidate, gene in zip(found, genes, strict=True):
            assert [(s.start, s.end) for s in candidate.segments] == list(gene.segments)
            assert translate_segments(sequence, candidate.strand, [(s.start, s.end) for s in candidate.segments]) == gene.protein


# --------------------------------------------------------------------------------------------------------------------
# The run


class TestTheRun:
    def test_a_run_answers_with_the_candidates_and_the_files(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        result = run(guard, out, cpus=3)
        assert result.answered and result.transcripts == 2 and result.genes == 2 and len(result.candidates) == 2
        raw = out / "raw" / "helixer"
        for name in ("helixer.gff3", CONSOLE_FILE):
            assert (raw / name).is_file(), name
        for name in ("helixer.gff3", "helixer.tsv", "helixer.run.json"):
            assert (out / "candidates" / name).is_file(), name
        assert "ID=unknown_SYN000001.1_000001.1.CDS.1" in (raw / "helixer.gff3").read_text()  # Helixer's own file is kept as written
        assert "ID=unknown_SYN000001.1_000001.1_CDS;" in (out / "candidates" / "helixer.gff3").read_text()
        assert not (raw / "tmp").exists()
        assert set(result.files) >= {"sequence", "raw_gff3", "normalised_gff3", "candidates_tsv", "run_json"}

    def test_the_sequence_is_the_guards_uppercased_one_and_the_species_the_inputs_organism_or_unknown(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        run(guard, out)
        (call,) = fake.calls_made()
        assert call["sequence"]["sequence"].endswith(f"{SEQID}.fa") and call["sequence"]["text"] == fasta_text(guard.record_id, guard.sequence)
        assert call["argv"][call["argv"].index("--species") + 1] == "unknown"
        organism_guard = check_single_sequence_input(_write_gbk(tmp_path, guard.sequence), 1_192_580)
        fake.scenario(gff3=helixer_gff3(SEQID, len(guard.sequence), make_sequence()[1], species="Aspergillus_fumigatus"))
        assert run(organism_guard, tmp_path / "out2").answered
        assert fake.calls_made()[1]["argv"][fake.calls_made()[1]["argv"].index("--species") + 1] == "Aspergillus_fumigatus"

    def test_the_run_record_is_the_reports_and_carries_the_provenance(self, tmp_path, fake, guard):
        fake.scenario()
        result = run(guard, tmp_path / "out", cpus=3)
        record = result.run
        assert isinstance(record, GenePredictorRun)
        assert (record.tool, record.label, record.role, record.state, record.required) == ("helixer", "Helixer", "predictor", "answered", True)
        assert record.method == "upstream:helixer@0.3.7" and record.version == "0.3.7" and record.commit == hx.HELIXER_COMMIT
        assert record.model_name == "fungi_v0.3_a_0100" and record.model_sha256 == hashlib.sha256(fake.model_file.read_bytes()).hexdigest()
        assert record.genes_called == 2 and record.raw_dir == "raw/helixer" and record.wall_time_s is not None
        assert record.argv[1:3] == ["-I", str(fake.env / "bin" / "Helixer.py")] and "--lineage" not in record.argv
        facts = record.parameters
        assert (facts["subsequence_length"], facts["batch_size"], facts["window_size"], facts["edge_threshold"], facts["peak_threshold"], facts["min_coding_length"]) == (
            21384, 32, 100, 0.1, 0.8, 60,
        )  # fmt: skip
        assert (facts["overlap"], facts["overlap_offset"], facts["overlap_core_length"], facts["species"], facts["input_format"]) == (True, "10692", "16038", "unknown", "fasta")
        assert facts["transcripts"] == 2 and facts["genes"] == 2 and facts["helixer_post"] == "0.3.0 (77e7710)"
        assert facts["normalisation"]["cds_lines_given_a_transcript_id"] == 4
        assert "subsequence length 21384" in (record.note or "") and "HelixerPost 0.3.0" in (record.note or "")
        assert GenePredictorRun.model_validate(json.loads(json.dumps(record.model_dump(mode="json")))) == record

    def test_the_process_environment(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        run(guard, out, cpus=3)
        (call,) = fake.calls_made()
        raw = out / "raw" / "helixer"
        env = call["env"]
        assert env["PATH"].split(os.pathsep)[0] == str(fake.env / "bin")  # helixer_post_bin, md5sum and git are the environment's
        assert "PYTHONPATH" not in env and "PYTHONHOME" not in env
        assert env["OMP_NUM_THREADS"] == "3" and env["TF_NUM_INTRAOP_THREADS"] == "3" and env["TF_NUM_INTEROP_THREADS"] == "3"
        assert env["TMPDIR"] == str(raw / "tmp") and call["cwd"] in (str(raw), str(raw.resolve()))
        assert not (raw / "config").exists()  # Helixer.py reads config/helixer_config.yaml of its working directory: there is none

    def test_a_rerun_holds_only_its_own_files_and_its_outputs_are_identical(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        run(guard, out)
        first = {p: p.read_bytes() for p in (out / "candidates").glob("helixer.*") if p.suffix != ".json"}
        (out / "raw" / "helixer" / "stale.txt").write_text("from an earlier run")
        (out / "candidates" / "helixer.old").write_text("from an earlier run")
        assert run(guard, out).answered
        assert not (out / "raw" / "helixer" / "stale.txt").exists() and not (out / "candidates" / "helixer.old").exists()
        assert {p: p.read_bytes() for p in (out / "candidates").glob("helixer.*") if p.suffix != ".json"} == first

    def test_cpus_one_and_many_give_identical_outputs(self, tmp_path, fake, guard):
        """Decision 17: the number of CPUs never changes what is written (the real tool is checked in the integration tier)."""
        fake.scenario()
        outputs = {}
        for cpus in (1, 4):
            out = tmp_path / f"cpus{cpus}"
            run(guard, out, cpus=cpus)
            outputs[cpus] = {
                str(p.relative_to(out)): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file() and p.name not in (CONSOLE_FILE, "helixer.run.json")
            }
        assert outputs[1] == outputs[4]
        assert [call["env"]["TF_NUM_INTRAOP_THREADS"] for call in fake.calls_made()] == ["1", "4"]

    def test_the_run_opens_no_connection(self, tmp_path, fake, guard, no_network):
        fake.scenario()
        assert run(guard, tmp_path / "out").answered

    def test_no_gene_is_an_answer_a_gff3_with_its_header_only(self, tmp_path, fake, guard):
        fake.scenario(gff3="##gff-version 3.2.1\n##species unknown\n")
        result = run(guard, tmp_path / "out")
        assert result.answered and result.candidates == () and result.run.genes_called == 0


def _write_gbk(directory: Path, sequence: str) -> Path:
    """A one-record GenBank file (as Starbase exports a Starship) whose source feature names the organism."""
    lines = [f"LOCUS       {SEQID}   {len(sequence)} bp    DNA     linear   UNK 01-JAN-2026", "DEFINITION  test.", f"ACCESSION   {SEQID}", "SOURCE      Aspergillus fumigatus",
             "  ORGANISM  Aspergillus fumigatus", "FEATURES             Location/Qualifiers", f"     source          1..{len(sequence)}",
             '                     /organism="Aspergillus fumigatus"', '                     /db_xref="taxon:746128"', "ORIGIN"]  # fmt: skip
    for start in range(0, len(sequence), 60):
        chunk = sequence[start : start + 60].lower()
        lines.append(f"{start + 1:>9} " + " ".join(chunk[i : i + 10] for i in range(0, len(chunk), 10)))
    lines.append("//")
    path = directory / "organism.gbk"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


class TestFailures:
    def _failed(self, result, *needles: str):
        assert not result.answered and result.run.state == "failed" and result.candidates == ()
        for needle in needles:
            assert needle in result.reason, (needle, result.reason)
        assert result.run.required is True and result.run.method == "upstream:helixer@0.3.7" and result.run.genes_called is None
        return result

    def test_a_non_zero_exit_fails_the_run_with_the_last_lines(self, tmp_path, fake, guard):
        fake.scenario(exit=1, console="MemoryError: unable to allocate 11.2 GiB\n")
        self._failed(run(guard, tmp_path / "out"), "exited with status 1", "unable to allocate")
        assert json.loads((tmp_path / "out" / "candidates" / "helixer.run.json").read_text())["run"]["state"] == "failed"
        assert not (tmp_path / "out" / "raw" / "helixer" / "tmp").exists()

    def test_helixer_py_exits_0_when_helixerpost_fails_and_the_run_fails_anyway(self, tmp_path, fake, guard):
        """The real script prints 'An error occurred during post processing. Exiting.' and returns 0 (``Helixer.py``, last lines of ``main``)."""
        fake.scenario(post_fails=True)
        result = self._failed(run(guard, tmp_path / "out"), "did not report success", "exits 0 even when HelixerPost fails", "post processing")
        assert result.run.parameters["subsequence_length"] == 21384  # what was asked is recorded

    def test_a_console_without_the_success_line_fails_the_run_even_with_a_gff3(self, tmp_path, fake, guard):
        fake.scenario(success=False)
        self._failed(run(guard, tmp_path / "out"), "did not report success")

    def test_the_time_limit_kills_the_run_and_names_its_key(self, tmp_path, fake, guard):
        fake.scenario(sleep=30)
        self._failed(run(guard, tmp_path / "out", minutes=0.02), "did not finish within its time limit", "was stopped")

    def test_a_configuration_other_than_the_one_asked_for_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(config={"peak_threshold": 0.5})
        self._failed(run(guard, tmp_path / "out"), "Helixer used peak_threshold = 0.5, not the 0.8 the run asked for")

    def test_a_missing_gff3_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(gff3=None)
        self._failed(run(guard, tmp_path / "out"), "wrote no GFF3")

    def test_a_transcript_on_another_sequence_fails_the_run(self, tmp_path, fake, guard, sequence_and_genes):
        sequence, genes = sequence_and_genes
        fake.scenario(gff3=helixer_gff3("OTHER.1", len(sequence), genes))
        self._failed(run(guard, tmp_path / "out"), "not on the input sequence")

    def test_the_model_is_checked_by_its_sha256(self, tmp_path, fake, guard):
        fake.scenario()
        fake.model_file.write_bytes(b"other model!!!!")
        result = self._failed(run(guard, tmp_path / "out"), "not the pinned")
        assert "funsuite setup --tools helixer" in result.reason and fake.calls_made() == []

    def test_a_different_version_than_the_pinned_one_fails_the_run(self, tmp_path, fake, guard, monkeypatch):
        fake.scenario()
        monkeypatch.setattr(hx, "distribution_version", lambda python, distribution: "0.3.6")
        result = self._failed(run(guard, tmp_path / "out"), "0.3.6 is in the helper environment, but 0.3.7 is pinned")
        assert result.run.version == "0.3.6" and fake.calls_made() == []

    def test_a_missing_program_fails_the_run_naming_it(self, tmp_path, fake, guard):
        fake.scenario()
        (fake.env / "bin" / "helixer_post_bin").unlink()
        self._failed(run(guard, tmp_path / "out"), "helixer_post_bin is missing from the Helixer helper environment's bin/")
        assert fake.calls_made() == []

    def test_a_missing_model_is_a_failed_run_naming_the_setup_command(self, tmp_path, fake, guard, monkeypatch):
        def refuse(root=None):
            raise RuntimeError("Helixer is not installed:\n  - The Helixer model file missing or changed. Run 'funsuite setup --tools helixer'")

        monkeypatch.setattr(hx, "helixer_model_arguments", refuse)
        self._failed(run(guard, tmp_path / "out"), "funsuite setup --tools helixer")
        assert fake.calls_made() == []

    def test_an_unset_environment_is_a_failed_run_naming_the_setup_command(self, tmp_path, guard, monkeypatch):
        monkeypatch.delenv("FUNSUITE_HELIXER_ENV", raising=False)
        result = run(guard, tmp_path / "out")
        assert not result.answered and "funsuite setup --tools helixer" in result.reason and "FUNSUITE_HELIXER_ENV" in result.reason

    def test_a_required_flag_is_recorded(self, tmp_path, fake, guard):
        fake.scenario(exit=1)
        assert run(guard, tmp_path / "out", required=False).run.required is False


# --------------------------------------------------------------------------------------------------------------------
# The strategy, the command and the Snakemake side


class TestTheStrategy:
    def test_helixer_is_a_single_predictor_strategy_that_can_run(self):
        assert "helixer" in runnable_strategies() and PREDICTOR_RUNNERS["helixer"] is hx.run_helixer

    def test_the_strategy_marks_its_predictor_required(self, tmp_path, fake, guard):
        fake.scenario()
        result = run_single_predictor_strategy("helixer", guard, tmp_path / "out", cpus=2, limit=limit())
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

    def test_funsuite_helixer_runs_the_predictor_and_writes_the_candidates(self, capsys, tmp_path, fake):
        fake.scenario()
        out = tmp_path / "out"
        source = _write_fasta(tmp_path, make_sequence()[0])
        code, stdout, stderr = self._main(capsys, tmp_path, "helixer", "--assembly", str(source), "--output-dir", str(out), "--cpus", "2")
        assert code == 0, stderr
        assert self.checked == ["helixer"]
        assert "Step 0/5 — Gene Prediction" in stdout and "Helixer 0.3.7 proposed 2 transcript(s) in 2 gene(s)" in stdout
        assert "subsequence length 21384" in stdout and "upstream:helixer@0.3.7" in stdout
        assert (out / "candidates" / "helixer.tsv").is_file() and (out / "raw" / "helixer" / "helixer.gff3").is_file()

    def test_gene_prediction_with_the_strategy_helixer_runs_the_same_predictor(self, capsys, tmp_path, fake):
        fake.scenario()
        out = tmp_path / "out"
        source = _write_fasta(tmp_path, make_sequence()[0])
        code, stdout, _ = self._main(capsys, tmp_path, "gene-prediction", "--assembly", str(source), "--output-dir", str(out), "--strategy", "helixer", "--sample-id", "Sample7")
        assert code == 0 and self.checked == ["helixer", "starfish"] and "2 transcript(s) in 2 gene(s)" in stdout
        assert (out / "candidates" / "helixer.tsv").is_file()
        # T551's gate and outputs (the way geneML and Tiberius plug in): one intact representative per gene, locus tags, the files BGC Mining reads and the report
        from Bio import SeqIO

        from funsuite_bgc_np.consolidation.models import GenePredictionReport

        assert "Kept 2 intact gene model(s) of 2 candidate transcript(s) in 2 gene(s); rejected 0 (none)" in stdout and "Step 0/5 complete — Gene Prediction" in stdout
        assert sorted(path.name for path in out.glob("*")) == ["Sample7.faa", "Sample7.gbk", "Sample7.gff3", "candidates", "evidence", "gene_prediction.json", "input", "raw", "rejected_models.tsv", "starfish"]  # starfish always runs (T628)
        report = GenePredictionReport.model_validate_json((out / "gene_prediction.json").read_text(encoding="utf-8"))
        assert report.strategy == "helixer" and [g.locus_tag for g in report.genes] == ["SYN000001.1_g00010", "SYN000001.1_g00020"]
        assert [(r.tool, r.state) for r in report.predictors] == [("helixer", "answered"), ("starfish", "answered")] and report.step_status is not None and report.step_status.level == "complete"
        record = SeqIO.read(str(out / "Sample7.gbk"), "genbank")
        assert sorted(f.qualifiers["translation"][0] for f in record.features if f.type == "CDS") == sorted(gene.protein for gene in make_sequence()[1])

    def test_a_run_whose_helixerpost_failed_fails_the_step_with_exit_1_and_the_reason(self, capsys, tmp_path, fake):
        fake.scenario(post_fails=True)
        out = tmp_path / "out"
        code, stdout, stderr = self._main(capsys, tmp_path, "helixer", "--assembly", str(_write_fasta(tmp_path, make_sequence()[0])), "--output-dir", str(out))
        assert code == 1 and "Helixer failed" in stderr and "did not report success" in stderr
        assert "Step 0/5 failed — Gene Prediction" in stdout

    def test_the_command_takes_its_time_limit_from_the_table(self):
        assert build_parser().parse_args(["helixer", "f", "--output-dir", "o"]).timeout_min == TOOL_TIMEOUTS_MIN["helixer"]

    def test_the_standalone_command_needs_one_input_and_an_output_dir(self, capsys, tmp_path):
        for argv in (["helixer"], ["helixer", "--assembly", "x.fa"], ["helixer", "folder", "--assembly", "x.fa", "--output-dir", "o"]):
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

        assert "helixer" in ToolAdapterFactory.list_tools() and "helixer" in StrategyFactory.list_gene_prediction_strategies()
        assert StrategyFactory.get_gene_prediction_strategy("helixer").name == "helixer"

    def test_the_adapter_runs_funsuite_helixer_and_the_cli_accepts_what_it_emits(self, tmp_path):
        from unittest import mock

        from factory import ToolAdapterFactory

        adapter = ToolAdapterFactory.get_adapter("helixer", timeout_min=45)
        source = tmp_path / "starship.fa"
        source.write_text(">s\nACGT\n")
        with mock.patch.object(adapter, "_execute_command") as execute:
            result = adapter.run(source, tmp_path / "out", config={"max_sequence_bp": 5000}, threads=3, log_file=tmp_path / "logs" / "helixer.log")
        command = execute.call_args.args[0]
        assert command[:3] == ["funsuite", "helixer", "--assembly"] and command[-2:] == ["--log-dir", str(tmp_path / "logs")]
        args = build_parser().parse_args(command[1:])
        assert (args.command, args.cpus, args.timeout_min, args.max_sequence_bp, args.assembly) == ("helixer", 3, 45.0, 5000, str(source))
        assert result == tmp_path / "out" / "candidates" / "helixer.tsv"

    def test_the_strategy_runs_funsuite_gene_prediction_with_its_name(self, tmp_path):
        from unittest import mock

        from factory import StrategyFactory

        strategy = StrategyFactory.get_gene_prediction_strategy("helixer")
        source = tmp_path / "starship.fa"
        source.write_text(">s\nACGT\n")
        with mock.patch("strategies.base.run_logged_command", return_value=0) as run_logged:
            result = strategy.predict(source, tmp_path / "out", config={"timeout_min": 30}, threads=2, log_file=tmp_path / "logs" / "gp.log")
        command = run_logged.call_args.args[0]
        assert command[:3] == ["funsuite", "gene-prediction", "--assembly"] and command[command.index("--strategy") + 1] == "helixer"
        args = build_parser().parse_args(command[1:])
        assert (args.command, args.strategy, args.cpus, args.timeout_min) == ("gene-prediction", "helixer", 2, 30.0)
        assert result == tmp_path / "out" / "candidates" / "helixer.tsv"


# --------------------------------------------------------------------------------------------------------------------
# The integration tier: the real Helixer v0.3.7 and HelixerPost v0.3.0 in their helper environment
#
# `FUNSUITE_HELIXER_ENV` names the environment `funsuite setup --tools helixer` creates and `FUNSUITE_HELIXER_DIR` the model it installs. The sequences are small on purpose (the 6 kb
# synthetic fixture, a poly-A input, an 800 bp input, and the 60 kb fragment of Af293 chromosome 1, about 30 s at 4 CPUs).


@pytest.fixture(scope="module")
def real_helixer():
    if not os.environ.get("FUNSUITE_HELIXER_ENV"):
        pytest.skip("FUNSUITE_HELIXER_ENV is not set: run `funsuite setup --tools helixer` and activate the environment afresh")
    from funsuite_bgc_np.setup_tools import check_tool_health

    health = check_tool_health("helixer")
    if not health["ready"]:
        pytest.skip(f"Helixer is not ready: {health['errors']}")


def _guard_of(path: Path):
    result = check_single_sequence_input(path, 1_192_580)
    assert result.accepted, result.messages()
    return result


def _outputs(out: Path) -> dict[str, bytes]:
    """The files a run's content is judged by: Helixer's GFF3, the normalised copy and the candidates table."""
    names = [out / "raw" / "helixer" / "helixer.gff3", out / "candidates" / "helixer.gff3", out / "candidates" / "helixer.tsv"]
    return {p.name + ("" if p.parent.name == "helixer" else ".normalised"): p.read_bytes() for p in names if p.is_file()}


def _coordinates(gff3: Path, seqid: str | None = None) -> list[tuple]:
    """The gene, mRNA and CDS lines of a GFF3 (of one sequence, when named) without their ids (which carry the species) and sequence name: type, coordinates, strand and phase."""
    rows = [line.split("\t") for line in gff3.read_text().splitlines() if line and not line.startswith("#")]
    return [(c[2], int(c[3]), int(c[4]), c[6], c[7]) for c in rows if c[2] in ("gene", "mRNA", "CDS") and (seqid is None or c[0] == seqid)]


_REAL_RUNS: dict[tuple[int, str], Path] = {}


def _real_run(tmp_path_factory, cpus: int) -> Path:
    """The real run on the 60 kb fragment, once per CPU count for the whole module (about 30 s at 4 CPUs)."""
    key = (cpus, "default")
    if key not in _REAL_RUNS:
        out = tmp_path_factory.mktemp(f"helixer_cpus{cpus}") / "out"
        result = hx.run_helixer(_guard_of(REAL / "af293_chr1_frag60k.fasta"), out, cpus=cpus, limit=limit(30))
        assert result.answered, result.reason
        _REAL_RUNS[key] = out
    return _REAL_RUNS[key]


@pytest.mark.integration
class TestTheRealHelixer:
    def test_the_60_kb_fragment_runs_and_its_candidates_are_the_gff3_s_genes(self, tmp_path_factory, real_helixer):
        out = _real_run(tmp_path_factory, 4)
        record = json.loads((out / "candidates" / "helixer.run.json").read_text())
        facts = record["run"]["parameters"]
        assert (facts["subsequence_length"], facts["batch_size"], facts["overlap"], facts["species"]) == (21384, 32, True, "unknown")
        assert facts["genes"] == 27 and facts["transcripts"] == 27 and record["candidates"] == 27
        assert record["run"]["method"] == "upstream:helixer@0.3.7" and record["run"]["model_sha256"] == hx.HELIXER_MODEL_FILE[1]
        console = (out / "raw" / "helixer" / CONSOLE_FILE).read_text()
        assert hx.SUCCESS_LINE in console and hx.POST_FAILURE_LINE not in console
        guard_result = _guard_of(REAL / "af293_chr1_frag60k.fasta")
        models = read_gff3_gene_models(out / "candidates" / "helixer.gff3")
        found = candidates_from_models(
            models, tool="helixer", method="upstream:helixer@0.3.7", seqid=guard_result.record_id, length=guard_result.length, source=out / "candidates" / "helixer.gff3"
        )
        assert len(found) == 27
        for candidate in found:  # every CDS part lies on the guarded sequence, and 1-based inclusive, the CDS has a codon-sized length in total or is partial
            assert candidate.start >= 1 and candidate.end <= guard_result.length and candidate.strand in (1, -1)
        assert not (out / "raw" / "helixer" / "tmp").exists()

    def test_a_rerun_is_identical_and_so_are_one_and_four_cpus(self, tmp_path_factory, real_helixer):
        four = _outputs(_real_run(tmp_path_factory, 4))
        one = _outputs(_real_run(tmp_path_factory, 1))
        again = tmp_path_factory.mktemp("helixer_again") / "out"
        assert hx.run_helixer(_guard_of(REAL / "af293_chr1_frag60k.fasta"), again, cpus=4, limit=limit(30)).answered
        assert set(four) == {"helixer.gff3", "helixer.gff3.normalised", "helixer.tsv.normalised"}
        assert one == four, "1 CPU differs from 4 (decision 17)"
        assert _outputs(again) == four, "a rerun differs"

    def test_the_species_label_changes_the_ids_and_not_the_genes(self, tmp_path_factory, tmp_path, real_helixer):
        """The card's check: ``--species`` is written from the input's organism; the gene and CDS coordinates must not depend on it."""
        fragment = _guard_of(REAL / "af293_chr1_frag60k.fasta")
        gbk = _write_gbk(tmp_path, fragment.sequence)
        out = tmp_path / "named"
        named = check_single_sequence_input(gbk, 1_192_580)
        assert (named.organism or {}).get("organism") == "Aspergillus fumigatus"
        result = hx.run_helixer(named, out, cpus=4, limit=limit(30))
        assert result.answered, result.reason
        assert result.run.parameters["species"] == "Aspergillus_fumigatus"
        default = _real_run(tmp_path_factory, 4) / "raw" / "helixer" / "helixer.gff3"
        label = out / "raw" / "helixer" / "helixer.gff3"
        assert "ID=Aspergillus_fumigatus_" in label.read_text() and "ID=unknown_" in default.read_text()  # the ids carry the label
        assert _coordinates(label) and _coordinates(label) == _coordinates(default)  # and the genes do not

    def test_the_genes_of_a_record_do_not_change_next_to_another_record(self, tmp_path_factory, tmp_path, real_helixer):
        """The contig-independence check of the card: the fragment alone against the same record in a two-record file (test-only: the guard accepts one record). The other record is the
        reverse complement of the fragment's first 30 kb."""
        from Bio.Seq import Seq

        from funsuite_bgc_np.gene_prediction.runner import fasta_text, predictor_environment

        fragment = _guard_of(REAL / "af293_chr1_frag60k.fasta")
        two = tmp_path / "two.fa"
        two.write_text(fasta_text(fragment.record_id, fragment.sequence) + fasta_text("other_record", str(Seq(fragment.sequence[:30_000]).reverse_complement())))
        raw = tmp_path / "raw"
        (raw / "tmp").mkdir(parents=True)
        python = hx.helixer_env_python()
        assert python is not None
        done = subprocess.run(
            hx.helixer_python_command(python, two, raw, hx.helixer_model_arguments(), hx.helixer_parameters(), "unknown"),
            env=predictor_environment(python.parent, 4, {"TMPDIR": str(raw / "tmp"), "TF_NUM_INTRAOP_THREADS": "4", "TF_NUM_INTEROP_THREADS": "4"}),
            cwd=raw, capture_output=True, text=True, timeout=1800,
        )  # fmt: skip
        assert done.returncode == 0 and hx.SUCCESS_LINE in done.stdout + done.stderr, done.stdout[-2000:] + done.stderr[-2000:]
        alone = _coordinates(_real_run(tmp_path_factory, 4) / "raw" / "helixer" / "helixer.gff3", fragment.record_id)
        together = _coordinates(raw / "helixer.gff3", fragment.record_id)
        assert alone and _coordinates(raw / "helixer.gff3", "other_record")
        assert together == alone, "the genes of a record changed next to another record"

    def test_a_sequence_without_a_gene_is_an_answer_and_so_is_a_short_one(self, tmp_path, real_helixer):
        polya = tmp_path / "polya.fa"
        polya.write_text(">polyA\n" + "A" * 3000 + "\n")
        result = hx.run_helixer(_guard_of(polya), tmp_path / "polya_out", cpus=1, limit=limit(10))
        assert result.answered, result.reason
        assert result.candidates == () and result.run.genes_called == 0
        tiny = tmp_path / "tiny.fa"
        tiny.write_text(">tiny\n" + "ACGTTGCAAC" * 80 + "\n")
        short = hx.run_helixer(_guard_of(tiny), tmp_path / "tiny_out", cpus=1, limit=limit(10))
        assert short.answered and short.candidates == ()  # 800 bp: Helixer predicts (a few chunks of padding) and finds no gene

    def test_the_run_needs_no_network(self, tmp_path, real_helixer):
        if sys.platform != "darwin" or not shutil.which("sandbox-exec"):
            pytest.skip("the operating system's network sandbox (sandbox-exec) is available on macOS only")
        profile = tmp_path / "deny-net.sb"
        profile.write_text("(version 1)\n(allow default)\n(deny network*)\n")
        out = tmp_path / "out"
        out.mkdir()
        script = tmp_path / "inner.py"
        script.write_text(
            "import sys\nfrom pathlib import Path\n"
            "from funsuite_bgc_np.gene_prediction import helixer\nfrom funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input\n"
            "from funsuite_bgc_np.reporting import TimeLimit\n"
            "g = check_single_sequence_input(Path(sys.argv[1]), 1192580)\n"
            "r = helixer.run_helixer(g, Path(sys.argv[2]), cpus=1, limit=TimeLimit.start('helixer', 10, tool='Helixer'))\n"
            "print('ANSWERED' if r.answered else 'FAILED: ' + r.reason)\n"
        )
        done = subprocess.run(
            ["sandbox-exec", "-f", str(profile), sys.executable, str(script), str(FIXTURES / "synthetic_single.fasta"), str(out)],
            capture_output=True, text=True, timeout=900, env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
        )  # fmt: skip
        assert "ANSWERED" in done.stdout, done.stdout + done.stderr
