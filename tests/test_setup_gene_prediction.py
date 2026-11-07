"""Gene Prediction: the installation and the pre-flight of geneML and Tiberius (T548; ``docs/gene_prediction.md`` §4).

``funsuite setup --tools geneml,tiberius`` creates two helper environments (``funsuite-geneml``, ``funsuite-tiberius``;
``workflow/envs/geneml.yaml`` and ``tiberius.yaml`` with their post-deploy scripts, which install the PyPI-only and GitHub-only
packages hash-checked) and downloads the weights of Tiberius' ``fungi`` model into ``third_party/tiberius``
(``FUNSUITE_TIBERIUS_DIR``), each file pinned by size and sha256. geneML's model is a file of its wheel and is verified inside the
environment. A run never downloads: Tiberius is always started with ``--model <local directory>``, never ``--model_cfg``, whose
``resolve_weight_download`` fetches the weights when it finds none.

The unit tier installs a synthetic archive with the real installer (the pins are replaced by the synthetic files' own) and runs
the pre-flight with stand-in probes; the tests that touch the weights or the arguments of a run do so with the sockets closed
(``no_network``). The integration tier at the end runs the real tools of the helper environments with the network denied by the
operating system (``sandbox-exec`` on macOS), on the T546 synthetic sequence.
"""

from __future__ import annotations

import ast
import hashlib
import inspect
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path
from typing import Any

import pytest
import yaml

from funsuite_bgc_np import setup_envs, setup_tools
from funsuite_bgc_np.base import STEP_TOOL_ORDER
from funsuite_bgc_np.gene_prediction import DEFAULT_STRATEGY, STRATEGY_TOOLS, assets, geneml as gm, strategy_tools, tiberius as tb
from funsuite_bgc_np.pipeline_steps import GENE_PREDICTION
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL, required_tools_for_step
from funsuite_bgc_np.tool_envs import tool_subprocess_env

REPO_ROOT = Path(__file__).resolve().parents[1]
ENVS = REPO_ROOT / "workflow" / "envs"
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "gene_prediction"
SHA256 = re.compile(r"^[0-9a-f]{64}$")

# --------------------------------------------------------------------------------------------------------------------
# The pins, the specs and the post-deploy scripts say the same thing


def _conda_pins(spec: Path) -> dict[str, str]:
    """``{package: version}`` of the conda dependencies of a spec (``name=version`` and ``name=version=build``)."""
    pins: dict[str, str] = {}
    for item in yaml.safe_load(spec.read_text(encoding="utf-8"))["dependencies"]:
        if isinstance(item, str) and "=" in item:
            name, version, *_ = item.split("=")
            pins[name] = version
    return pins


class TestThePinsAgreeWithTheSpecs:
    def test_geneml_conda_pins_equal_the_pre_flight_pins(self):
        pins = _conda_pins(ENVS / "geneml.yaml")
        for dist, wanted in gm.GENEML_PINNED_VERSIONS.items():
            if dist != "geneml":  # the wheel, from the post-deploy script
                assert pins.get(dist) == wanted, dist
        assert pins["python"] == "3.13.18"
        # the CPU build of TensorFlow: the `cpu_` build string keeps a CUDA build out (decision T543 D4: CPU only)
        assert "tensorflow=2.21.0=cpu_py313*" in yaml.safe_load((ENVS / "geneml.yaml").read_text(encoding="utf-8"))["dependencies"]
        assert set(gm.GENEML_PACKAGES) == set(gm.GENEML_PINNED_VERSIONS)

    def test_geneml_post_deploy_installs_the_pinned_wheel_by_hash(self):
        script = (ENVS / "geneml.post-deploy.sh").read_text(encoding="utf-8")
        assert gm.GENEML_WHEEL_URL in script and f"--hash=sha256:{gm.GENEML_WHEEL[1]}" in script
        assert "--no-deps" in script and "--require-hashes" in script and "pip check" in script
        assert f"geneml-{gm.GENEML_VERSION}-py3-none-any.whl" in gm.GENEML_WHEEL_URL
        assert SHA256.match(gm.GENEML_WHEEL[1]) and SHA256.match(gm.GENEML_MODEL[1])

    def test_tiberius_conda_pins_equal_the_pre_flight_pins(self):
        pins = _conda_pins(ENVS / "tiberius.yaml")
        for dist, wanted in tb.TIBERIUS_PINNED_VERSIONS.items():
            if dist not in ("tiberius", "bricks2marble", "hidten"):  # installed by the post-deploy script
                assert pins.get(dist) == wanted, dist
        assert pins["python"] == "3.12.16" and pins["hatchling"]  # the tag's archive is built without build isolation
        assert "tensorflow=2.19.1=cpu_py312*" in yaml.safe_load((ENVS / "tiberius.yaml").read_text(encoding="utf-8"))["dependencies"]
        # Tiberius declares tensorflow >= 2.17, < 2.21 (pyproject.toml at the tag)
        major_minor = tuple(int(part) for part in tb.TIBERIUS_PINNED_VERSIONS["tensorflow"].split(".")[:2])
        assert (2, 17) <= major_minor < (2, 21)
        assert set(tb.TIBERIUS_PACKAGES) == set(tb.TIBERIUS_PINNED_VERSIONS)

    def test_tiberius_post_deploy_installs_three_packages_by_hash(self):
        script = (ENVS / "tiberius.post-deploy.sh").read_text(encoding="utf-8")
        assert tb.TIBERIUS_ARCHIVE_URL in script and f"--hash=sha256:{tb.TIBERIUS_ARCHIVE[1]}" in script
        for name in ("bricks2marble", "hidten"):
            version = tb.TIBERIUS_PINNED_VERSIONS[name]
            assert f"{name}-{version}-py3-none-any.whl" in script, name
        hashes = re.findall(r"--hash=sha256:([0-9a-f]{64})", script)
        assert len(hashes) == 3 and len(set(hashes)) == 3
        assert "--no-deps" in script and "--no-build-isolation" in script and "--require-hashes" in script and "pip check" in script
        assert tb.TIBERIUS_PINNED_VERSIONS["tiberius"] == tb.TIBERIUS_VERSION == tb.TIBERIUS_TAG.lstrip("v")

    def test_every_pin_is_a_size_and_a_sha256(self):
        pins = [gm.GENEML_WHEEL, gm.GENEML_MODEL, tb.TIBERIUS_ARCHIVE, tb.TIBERIUS_MODEL_ARCHIVE]
        pins += list(tb.TIBERIUS_MODEL_FILES.values()) + list(tb.TIBERIUS_TAG_FILES.values())
        for size, digest in pins:
            assert isinstance(size, int) and size > 0 and SHA256.match(digest)
        # the figures the card recorded from the installation of 2026-10-25/26, read again at the upstream sources on 2026-10-29
        assert tb.TIBERIUS_MODEL_ARCHIVE[1] == "4a309a630574f395d82d747dcf64716704dab056db534e427ae0cec1b7410e20"
        assert tb.TIBERIUS_MODEL_FILES[tb.TIBERIUS_WEIGHTS_FILE][1] == "b8be8c45236226aa46efd537fed9a0ef5b0b53066552b5d7ed11e48fc1d58e88"
        assert gm.GENEML_MODEL[1] == "a9d45118c7b06bbe9aea4798f59b4624dd1db142528d577a72054e9433a12fa1"  # 1.3.1's wheel carries the same bytes
        assert tb.TIBERIUS_COMMIT == "2562badaba40f1fbaf76cb3046d09e6cab24aef5" and tb.TIBERIUS_TAG == "v2.0.9"
        assert gm.GENEML_VERSION == "1.3.2" and gm.GENEML_TAG == "v1.3.2"

    def test_the_provenance_labels(self):
        assert gm.geneml_method() == "upstream:geneml@1.3.2"
        assert tb.tiberius_method() == "upstream:tiberius@2.0.9"


# --------------------------------------------------------------------------------------------------------------------
# Registration: environments, setup steps, pre-flight names, the step's tool order


class TestTheRegistries:
    def test_two_helper_envs_without_the_funsuite_package_built_natively(self):
        for key, name, variable in (("geneml", "funsuite-geneml", "FUNSUITE_GENEML_ENV"), ("tiberius", "funsuite-tiberius", "FUNSUITE_TIBERIUS_ENV")):
            spec = TOOL_ENVS[key]
            assert (spec.name, spec.variable, spec.carries_funsuite) == (name, variable, False)
            assert spec.rosetta is False and spec.macos_file is None and spec.licensed is False  # TensorFlow builds natively on osx-arm64
            assert spec.post_deploy is not None and spec.post_deploy.is_file() and spec.path.is_file()
            assert yaml.safe_load(spec.path.read_text(encoding="utf-8"))["name"] == name
        assert (gm.GENEML_ENV_VAR, tb.TIBERIUS_ENV_VAR) == ("FUNSUITE_GENEML_ENV", "FUNSUITE_TIBERIUS_ENV")
        assert (gm.GENEML_ENV_FILE, tb.TIBERIUS_ENV_FILE) == ("workflow/envs/geneml.yaml", "workflow/envs/tiberius.yaml")

    def test_two_setup_steps_and_pre_flight_names(self):
        for tool in ("geneml", "tiberius"):
            assert tool in KNOWN_TOOLS and SETUP_STEP_BY_TOOL[tool].helpers == (tool,)
            assert SETUP_STEP_BY_TOOL[tool].licensed is False and SETUP_STEP_BY_TOOL[tool].rule_envs == ()
            assert tool in [step.tool for step in setup_tools.setup_plan()]
        # the card's two environments are created in the first phase, before the tools are installed and verified
        assert {"geneml", "tiberius"} <= set(setup_envs.TOOL_ENVS)

    def test_the_asset_root_of_tiberius_follows_its_variable_and_geneml_has_none(self, monkeypatch, tmp_path):
        assert tb.TIBERIUS_DIR_VAR == "FUNSUITE_TIBERIUS_DIR"
        monkeypatch.setenv("FUNSUITE_TIBERIUS_DIR", str(tmp_path / "elsewhere"))
        assert tb.tiberius_root() == (tmp_path / "elsewhere").resolve()
        assert "FUNSUITE_TIBERIUS_DIR names this directory" in tb.tiberius_asset_problems()[0]
        # geneML's model is a file of its wheel: no asset directory, so no row for a FUNSUITE_GENEML_DIR (CLAUDE.md)
        assert gm.GENEML_DIR_VAR not in (REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8")

    def test_the_variables_have_their_rows_in_the_docs_and_claude_md(self):
        for document in (("docs/installation.md", "docs/setup_assets.md"), ("CLAUDE.md",)):
            text = "".join((REPO_ROOT / name).read_text(encoding="utf-8") for name in document)
            for variable in ("FUNSUITE_TIBERIUS_DIR", "FUNSUITE_TIBERIUS_ENV", "FUNSUITE_GENEML_ENV"):
                assert variable in text, (document, variable)

    def test_the_step_lists_its_predictors_in_order(self):
        assert STEP_TOOL_ORDER[GENE_PREDICTION] == ["geneml", "tiberius", "vipsania", "helixer", "annevo"]

    def test_a_strategy_verifies_the_predictors_it_runs(self):
        assert required_tools_for_step("gene_prediction", strategy="geneml") == ["geneml", "starfish"]
        assert required_tools_for_step("gene_prediction", strategy="tiberius") == ["tiberius", "starfish"]
        assert required_tools_for_step("gene_prediction", strategy="vipsania") == ["vipsania", "starfish"]
        assert required_tools_for_step("gene_prediction", strategy="helixer") == ["helixer", "starfish"]
        # T563: the default strategy also searches the protein evidence with MetaEuk (the helper environment and the evidence database);
        # T558: and aligns it with miniprot, which also reads the OrthoDB partition (each tool once)
        # T559: and the consensus, TSEBRA (`combined`) or EVidenceModeler (`combined_evm`)
        combined = ["geneml", "tiberius", "vipsania", "helixer", "annevo", "metaeuk", "gene_evidence", "miniprot", "orthodb_pezizomycotina", "taxdump", "pfam", "tsebra"]  # T567: the Pfam domain scan's database
        assert required_tools_for_step("gene_prediction", strategy="combined") == [*combined, "starfish"]
        assert required_tools_for_step("gene_prediction", strategy="combined_evm") == [*combined[:-1], "evm", "starfish"]
        assert DEFAULT_STRATEGY in STRATEGY_TOOLS and strategy_tools(DEFAULT_STRATEGY) == combined
        # a guard-only run names no strategy: nothing to verify (T546's behaviour is unchanged)
        assert required_tools_for_step("gene_prediction") == [] and strategy_tools(None) == []
        with pytest.raises(ValueError, match="Unknown gene-prediction strategy 'nope'. Known strategies: annevo, combined, combined_evm, geneml, helixer, tiberius, vipsania"):
            required_tools_for_step("gene_prediction", strategy="nope")
        # every predictor a strategy names is a setup step with a pre-flight
        assert {tool for tools in STRATEGY_TOOLS.values() for tool in tools} <= set(SETUP_STEP_BY_TOOL) & KNOWN_TOOLS

    def test_the_sha256_check_of_setup_is_registered_for_every_predictor_with_weights(self):
        assert {"geneml", "tiberius", "vipsania", "helixer", "annevo"} <= set(setup_tools.DEEP_SHA256_CHECKS)  # T562 adds the evidence sets

    def test_bootstrap_tiberius_is_a_command_and_geneml_has_none(self):
        from funsuite_bgc_np.cli import build_parser

        parser = build_parser()
        assert parser.parse_args(["bootstrap-tiberius"]).command == "bootstrap-tiberius"
        with pytest.raises(SystemExit):  # nothing to download for geneML: its model is a file of the wheel
            parser.parse_args(["bootstrap-geneml"])

    def test_the_bootstrap_command_installs_through_the_reporter(self, installer, monkeypatch):
        from funsuite_bgc_np import cli

        root, downloads, _members = installer
        monkeypatch.setenv("FUNSUITE_TIBERIUS_DIR", str(root))
        assert cli.main(["bootstrap-tiberius", "--log-dir", str(root.parent / "logs")]) in (0, None)
        assert downloads and tb.tiberius_asset_problems(root, deep=True) == []


# --------------------------------------------------------------------------------------------------------------------
# No network: the sockets are closed, and nothing a run does before it starts a tool touches one


@pytest.fixture
def no_network(monkeypatch):
    """Every way into the network from Python raises: a connection, a DNS lookup, ``urlopen``."""

    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError(f"network access attempted: {args!r}")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(urllib.request, "urlopen", refuse)


# --------------------------------------------------------------------------------------------------------------------
# The installation (a synthetic archive, the real installer)

CONFIG_TEXT = (
    "target_species: \"Fungi\"\nncbi_tax_id: 4751\nweights_url: \"https://example.invalid/models/fungi.tar.gz\"\n"
    "softmasking: False\nclamsa: False\ndefault_seq_len: 100_080\n"
)


def _model_archive(directory: Path, members: dict[str, bytes]) -> Path:
    """A weights archive as the authors make it (``fungi/…``), with a member that would write outside the target if its own path
    were used."""
    path = directory / "fungi.tar.gz"
    with tarfile.open(path, "w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        evil = tarfile.TarInfo("fungi/../../evil.txt")
        evil.size = 4
        tar.addfile(evil, io.BytesIO(b"evil"))
    return path


@pytest.fixture
def installer(tmp_path, monkeypatch, no_network):
    """The installer with small pins: a synthetic weights archive and tag files, served by a stand-in download (no network)."""
    members = {
        "fungi/weights.h5": b"w" * 2048,
        "fungi/model_config.json": b'{"units": 1}\n',
        "fungi/model_layers.json": b"[]\n",
    }
    tag_files = {"model_cfg/fungi.yaml": CONFIG_TEXT.encode(), "LICENSE": b"MIT License\n"}
    archive = _model_archive(tmp_path, members)

    def pin(data: bytes) -> tuple[int, str]:
        return len(data), hashlib.sha256(data).hexdigest()

    monkeypatch.setattr(tb, "TIBERIUS_MODEL_ARCHIVE", pin(archive.read_bytes()))
    monkeypatch.setattr(tb, "TIBERIUS_MODEL_FILES", {name: pin(data) for name, data in members.items()})
    monkeypatch.setattr(tb, "TIBERIUS_TAG_FILES", {name: pin(data) for name, data in tag_files.items()})
    served = {tb.TIBERIUS_MODEL_ARCHIVE_URL: archive.read_bytes()}
    for name, data in tag_files.items():
        served[tb.TIBERIUS_RAW_URL.format(commit=tb.TIBERIUS_COMMIT, path=name)] = data
    downloads: list[str] = []

    def download(url, target, size, digest, *, tool, pins_file, reporter=None):  # noqa: ANN001
        downloads.append(url)
        data = served[url]
        assert (len(data), hashlib.sha256(data).hexdigest()) == (size, digest) and tool == "tiberius"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    monkeypatch.setattr(tb, "download_pinned", download)
    return tmp_path / "tiberius-root", downloads, members


class TestTheInstallation:
    def test_bootstrap_installs_the_pinned_files_and_nothing_else(self, installer, tmp_path):
        root, downloads, _members = installer
        assert tb.tiberius_asset_problems(root)  # nothing there yet, and the message says how to fix it
        assert "funsuite setup --tools tiberius" in tb.tiberius_asset_problems(root)[0]
        tb.bootstrap_tiberius(target_dir=root)
        assert downloads == [tb.TIBERIUS_MODEL_ARCHIVE_URL, *[tb.TIBERIUS_RAW_URL.format(commit=tb.TIBERIUS_COMMIT, path=n) for n in tb.TIBERIUS_TAG_FILES]]
        assert tb.tiberius_asset_problems(root, deep=True) == []
        assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()) == sorted(
            [tb.TIBERIUS_MANIFEST, *tb.TIBERIUS_MODEL_FILES, *tb.TIBERIUS_TAG_FILES]
        )
        assert not (tmp_path / "evil.txt").exists() and not (root / "evil.txt").exists()
        manifest = json.loads((root / tb.TIBERIUS_MANIFEST).read_text())
        assert manifest["commit"] == tb.TIBERIUS_COMMIT and manifest["tag"] == "v2.0.9" and manifest["model"] == "fungi"
        assert "not stated" in manifest["licence"]
        assert tb.weights_path(root).is_file() and tb.model_dir(root) == root / "fungi"

    def test_bootstrap_prints_the_licence_notice_first(self, installer, capsys):
        root, _downloads, _members = installer
        tb.bootstrap_tiberius(target_dir=root)
        out = capsys.readouterr().out
        assert "licence is not stated" in out and out.index("NOTICE") < out.index("Installed 3 model files")

    def test_bootstrap_is_idempotent(self, installer):
        root, downloads, _members = installer
        tb.bootstrap_tiberius(target_dir=root)
        downloads.clear()
        tb.bootstrap_tiberius(target_dir=root)
        assert downloads == []

    def test_a_deleted_weights_file_is_a_preflight_failure_naming_the_setup_command(self, installer):
        root, downloads, _members = installer
        tb.bootstrap_tiberius(target_dir=root)
        tb.weights_path(root).unlink()
        problems = tb.tiberius_asset_problems(root)
        assert len(problems) == 1 and "weights file missing or changed" in problems[0] and "funsuite setup --tools tiberius" in problems[0]
        status_problems = tb.tiberius_asset_problems_by_key(root)
        assert status_problems["weights"] and not status_problems["model_files"] and not status_problems["config"]
        downloads.clear()
        tb.bootstrap_tiberius(target_dir=root)  # repaired from the archive, nothing else fetched
        assert downloads == [tb.TIBERIUS_MODEL_ARCHIVE_URL] and tb.tiberius_asset_problems(root, deep=True) == []

    def test_a_run_sizes_the_files_and_setup_compares_the_sha256(self, installer):
        root, _downloads, members = installer
        tb.bootstrap_tiberius(target_dir=root)
        weights = tb.weights_path(root)
        weights.write_bytes(b"x" * len(members["fungi/weights.h5"]))  # the pinned size, another content
        assert tb.tiberius_asset_problems(root) == []  # a run's pre-flight sizes only
        deep = tb.tiberius_asset_problems(root, deep=True)  # funsuite setup and --check-only compare the bytes
        assert len(deep) == 1 and "does not match the pinned sha256" in deep[0] and "funsuite setup --tools tiberius" in deep[0]
        weights.write_bytes(b"x" * 10)
        assert "missing or changed" in tb.tiberius_asset_problems(root)[0]

    def test_an_archive_member_that_is_not_the_pinned_file_installs_nothing(self, installer, monkeypatch):
        root, _downloads, _members = installer
        monkeypatch.setitem(tb.TIBERIUS_MODEL_FILES, "fungi/weights.h5", (5, "0" * 64))
        with pytest.raises(RuntimeError, match="not the pinned file"):
            tb.bootstrap_tiberius(target_dir=root)
        assert not (root / "fungi" / "weights.h5").exists() and not list(root.rglob("*.part"))

    def test_an_archive_without_a_pinned_member_installs_nothing(self, installer, monkeypatch):
        root, _downloads, _members = installer
        monkeypatch.setitem(tb.TIBERIUS_MODEL_FILES, "fungi/other.bin", (5, "0" * 64))
        with pytest.raises(RuntimeError, match="has no fungi/other.bin"):
            tb.bootstrap_tiberius(target_dir=root)


class TestThePinnedDownload:
    """``assets.download_pinned`` is what every download of Gene Prediction's setup goes through; it refuses any size or hash but the pinned
    ones and leaves nothing behind."""

    class _Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def _serve(self, monkeypatch, data: bytes) -> None:
        monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=None: self._Response(data))

    def test_a_file_that_matches_its_pin_is_installed(self, tmp_path, monkeypatch):
        data = b"weights" * 100
        self._serve(monkeypatch, data)
        target = tmp_path / "sub" / "f.bin"
        assets.download_pinned("https://example.invalid/f", target, len(data), hashlib.sha256(data).hexdigest(), tool="tiberius", pins_file="x.py")
        assert target.read_bytes() == data and not list(tmp_path.rglob("*.part"))

    @pytest.mark.parametrize("wrong", ["size", "sha256"])
    def test_a_file_that_does_not_match_its_pin_is_deleted_and_refused(self, tmp_path, monkeypatch, wrong):
        data = b"weights" * 100
        self._serve(monkeypatch, data)
        size, digest = (len(data) + 1, hashlib.sha256(data).hexdigest()) if wrong == "size" else (len(data), "0" * 64)
        target = tmp_path / "f.bin"
        with pytest.raises(RuntimeError, match="Review the pins in x.py") as caught:
            assets.download_pinned("https://example.invalid/f", target, size, digest, tool="tiberius", pins_file="x.py")
        assert "funsuite setup --tools tiberius" in str(caught.value)
        assert not target.exists() and not list(tmp_path.rglob("*.part"))

    def test_a_failed_connection_names_the_file_to_fetch_by_hand(self, tmp_path, monkeypatch):
        def fail(request, timeout=None):  # noqa: ANN001
            raise OSError("no route")

        monkeypatch.setattr(urllib.request, "urlopen", fail)
        with pytest.raises(RuntimeError, match="Failed to download https://example.invalid/f: no route. Download .* by hand"):
            assets.download_pinned("https://example.invalid/f", tmp_path / "f.bin", 1, "0" * 64, tool="tiberius", pins_file="x.py")


# --------------------------------------------------------------------------------------------------------------------
# The local-weights form of a run: the network is closed


class TestARunNeverDownloadsTheWeights:
    def test_the_arguments_name_the_local_directory_the_models_length_and_never_model_cfg(self, installer):
        root, _downloads, _members = installer
        tb.bootstrap_tiberius(target_dir=root)
        arguments = tb.tiberius_model_arguments(root)  # the sockets are closed: no_network is part of the fixture
        assert arguments == ["--model", str(root / "fungi"), "--seq_len", "100080", "--no_softmasking"]
        assert "--model_cfg" not in arguments and (root / "fungi" / "weights.h5").is_file()
        assert tb.read_model_config(root) == {
            "default_seq_len": 100080,
            "softmasking": False,
            "clamsa": False,
            "weights_url": "https://example.invalid/models/fungi.tar.gz",
        }

    def test_a_softmasked_model_is_not_told_to_ignore_the_mask(self, installer, monkeypatch):
        root, _downloads, _members = installer
        tb.bootstrap_tiberius(target_dir=root)
        data = CONFIG_TEXT.replace("softmasking: False", "softmasking: True").encode()
        tb.config_path(root).write_bytes(data)
        monkeypatch.setitem(tb.TIBERIUS_TAG_FILES, "model_cfg/fungi.yaml", (len(data), hashlib.sha256(data).hexdigest()))
        assert "--no_softmasking" not in tb.tiberius_model_arguments(root)

    def test_without_the_weights_nothing_is_downloaded_in_their_place(self, installer):
        root, downloads, _members = installer
        with pytest.raises(RuntimeError, match="Tiberius is not installed") as caught:
            tb.tiberius_model_arguments(root)
        assert "funsuite setup --tools tiberius" in str(caught.value) and downloads == []  # and the closed sockets saw no attempt

    def test_a_configuration_without_the_sequence_length_is_refused_not_guessed(self, installer, monkeypatch):
        root, _downloads, _members = installer
        tb.bootstrap_tiberius(target_dir=root)
        broken = b"softmasking: False\nclamsa: False\nweights_url: x\n"
        tb.config_path(root).write_bytes(broken)
        monkeypatch.setitem(tb.TIBERIUS_TAG_FILES, "model_cfg/fungi.yaml", (len(broken), hashlib.sha256(broken).hexdigest()))
        with pytest.raises(RuntimeError, match="has no 'default_seq_len'"):
            tb.tiberius_model_arguments(root)

    def test_the_source_never_builds_a_model_cfg_argument(self):
        """``--model_cfg`` is the form whose ``resolve_weight_download`` downloads: no string constant of this module's code
        (docstrings aside) is that option."""
        tree = ast.parse(inspect.getsource(tb))
        constants = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                constants.append(node.value)
        docstrings = {ast.get_docstring(node) for node in ast.walk(tree) if isinstance(node, ast.FunctionDef | ast.Module | ast.ClassDef)}
        offenders = [c for c in constants if c.strip() == "--model_cfg" and c not in docstrings]
        assert offenders == []

    def test_the_preflights_open_no_connection(self, no_network, monkeypatch, tmp_path):
        python = tmp_path / "bin" / "python"
        python.parent.mkdir()
        python.write_text("")
        monkeypatch.setenv("FUNSUITE_TIBERIUS_ENV", str(tmp_path))
        monkeypatch.setenv("FUNSUITE_GENEML_ENV", str(tmp_path))
        # with no environment, no package and no weights the checks fail, and say so, without a socket
        assert tb.check_tiberius_health()["ready"] is False
        assert gm.check_geneml_health()["ready"] is False


# --------------------------------------------------------------------------------------------------------------------
# The pre-flight (stand-in probes)


class TestTiberiusPreflight:
    def test_without_the_variable_the_message_names_it_and_the_remedy(self, monkeypatch, installer):
        root, _downloads, _members = installer
        monkeypatch.delenv("FUNSUITE_TIBERIUS_ENV", raising=False)
        monkeypatch.setenv("FUNSUITE_TIBERIUS_DIR", str(root))
        tb.bootstrap_tiberius(target_dir=root)
        status = tb.check_tiberius_health()
        assert status["ready"] is False and status["binaries"]["tiberius_env_python"] is False
        assert all(status["assets"].values())  # the weights are fine; the environment is what is missing
        assert "FUNSUITE_TIBERIUS_ENV" in status["errors"][0] and "funsuite setup --tools tiberius" in status["errors"][0]

    def _ready_env(self, monkeypatch, tmp_path, root):
        python = tmp_path / "bin" / "python"
        python.parent.mkdir(exist_ok=True)
        python.write_text("")
        monkeypatch.setenv("FUNSUITE_TIBERIUS_ENV", str(tmp_path))
        monkeypatch.setenv("FUNSUITE_TIBERIUS_DIR", str(root))
        monkeypatch.setattr(tb, "module_status", lambda _python, modules: {dist: True for dist in modules.values()})
        monkeypatch.setattr(tb, "unmet_requirements", lambda _python, _dist: [])
        monkeypatch.setattr(tb, "distribution_version", lambda _python, dist: tb.TIBERIUS_PINNED_VERSIONS[dist])

    def test_a_wrong_version_is_a_failure_naming_the_pin(self, monkeypatch, tmp_path, installer):
        root, _downloads, _members = installer
        tb.bootstrap_tiberius(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        assert tb.check_tiberius_health()["ready"] is True
        monkeypatch.setattr(tb, "distribution_version", lambda _python, dist: "9.9.9" if dist == "tensorflow" else tb.TIBERIUS_PINNED_VERSIONS[dist])
        status = tb.check_tiberius_health()
        assert status["ready"] is False and len(status["errors"]) == 1
        assert "tensorflow 9.9.9" in status["errors"][0] and "2.19.1 is pinned" in status["errors"][0]

    def test_tiberius_own_version_string_is_checked(self, monkeypatch, tmp_path, installer):
        root, _downloads, _members = installer
        tb.bootstrap_tiberius(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        monkeypatch.setattr(tb, "distribution_version", lambda _python, dist: "2.0.8" if dist == "tiberius" else tb.TIBERIUS_PINNED_VERSIONS[dist])
        errors = tb.check_tiberius_health()["errors"]
        assert len(errors) == 1 and "tiberius 2.0.8" in errors[0] and "2.0.9 is pinned" in errors[0]

    def test_a_deleted_weights_file_fails_the_preflight_with_the_setup_command(self, monkeypatch, tmp_path, installer):
        root, _downloads, _members = installer
        tb.bootstrap_tiberius(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        assert tb.check_tiberius_health()["ready"] is True
        tb.weights_path(root).unlink()
        status = tb.check_tiberius_health()
        assert status["ready"] is False and status["assets"]["weights"] is False
        assert "funsuite setup --tools tiberius" in status["errors"][0]

    def test_a_missing_package_and_an_unmet_requirement_are_failures(self, monkeypatch, tmp_path, installer):
        root, _downloads, _members = installer
        tb.bootstrap_tiberius(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        monkeypatch.setattr(tb, "module_status", lambda _python, modules: {dist: dist != "hidten" for dist in modules.values()})
        status = tb.check_tiberius_health()
        assert status["ready"] is False and "hidten" in status["errors"][0] and "tiberius.post-deploy.sh" in status["errors"][0]
        monkeypatch.setattr(tb, "module_status", lambda _python, modules: {dist: True for dist in modules.values()})
        monkeypatch.setattr(tb, "unmet_requirements", lambda _python, _dist: ["rich (installed 0)"])
        assert "requirements of tiberius are not met" in tb.check_tiberius_health()["errors"][0]

    def test_setup_and_check_only_also_compare_the_sha256(self, monkeypatch, tmp_path, installer):
        root, _downloads, members = installer
        tb.bootstrap_tiberius(target_dir=root)
        self._ready_env(monkeypatch, tmp_path, root)
        tb.weights_path(root).write_bytes(b"x" * len(members["fungi/weights.h5"]))
        step = SETUP_STEP_BY_TOOL["tiberius"]
        assert setup_tools.check_tool_health("tiberius")["ready"] is True  # the run's pre-flight sizes the file
        verified = setup_tools.verify_tool(step)  # setup and --check-only compare the bytes
        assert verified["ready"] is False and "does not match the pinned sha256" in verified["errors"][-1]
        assert setup_tools.check_tool_health("tiberius")["ready"] is True


@pytest.fixture
def geneml_package(tmp_path, monkeypatch):
    """A stand-in installed geneML package whose model file has small pins of its own."""
    model = b"keras model" * 100
    package = tmp_path / "site" / "geneml"
    (package / "models").mkdir(parents=True)
    (package / gm.GENEML_MODEL_RELATIVE).write_bytes(model)
    python = tmp_path / "env" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("")
    (python.parent / "geneml").write_text("")
    monkeypatch.setenv("FUNSUITE_GENEML_ENV", str(tmp_path / "env"))
    monkeypatch.setattr(gm, "GENEML_MODEL", (len(model), hashlib.sha256(model).hexdigest()))
    monkeypatch.setattr(gm, "module_location", lambda _python, module: package if module == "geneml" else None)
    monkeypatch.setattr(gm, "module_status", lambda _python, modules: {dist: True for dist in modules.values()})
    monkeypatch.setattr(gm, "unmet_requirements", lambda _python, _dist: [])
    monkeypatch.setattr(gm, "distribution_version", lambda _python, dist: gm.GENEML_PINNED_VERSIONS[dist])
    return package, model


class TestGenemlPreflight:
    def test_without_the_variable_the_message_names_it_and_the_remedy(self, monkeypatch):
        monkeypatch.delenv("FUNSUITE_GENEML_ENV", raising=False)
        status = gm.check_geneml_health()
        assert status["ready"] is False and status["binaries"]["geneml_env_python"] is False
        assert "FUNSUITE_GENEML_ENV" in status["errors"][0] and "funsuite setup --tools geneml" in status["errors"][0]

    def test_an_installed_package_with_its_model_is_ready(self, geneml_package):
        status = gm.check_geneml_health()
        assert status["ready"] is True and status["errors"] == [] and status["assets"] == {"model": True}
        assert status["binaries"] == {"geneml_env_python": True, "geneml": True}
        assert status["versions"]["geneml"] == "1.3.2" and status["versions"]["tensorflow"] == "2.21.0"

    def test_the_command_must_exist(self, geneml_package, tmp_path):
        (tmp_path / "env" / "bin" / "geneml").unlink()
        status = gm.check_geneml_health()
        assert status["ready"] is False and "geneML command missing" in status["errors"][0]

    def test_a_wrong_version_is_a_failure_naming_the_pin(self, geneml_package, monkeypatch):
        monkeypatch.setattr(gm, "distribution_version", lambda _python, dist: "1.3.1" if dist == "geneml" else gm.GENEML_PINNED_VERSIONS[dist])
        status = gm.check_geneml_health()
        assert status["ready"] is False and "geneml 1.3.1" in status["errors"][0] and "1.3.2 is pinned" in status["errors"][0]

    def test_a_run_sizes_the_model_and_setup_compares_the_sha256(self, geneml_package):
        package, model = geneml_package
        path = package / gm.GENEML_MODEL_RELATIVE
        path.write_bytes(b"x" * len(model))  # the pinned size, another content
        assert gm.check_geneml_health()["ready"] is True
        deep = gm.geneml_deep_problems()
        assert len(deep) == 1 and "does not match the pinned sha256" in deep[0] and "recreate the environment" in deep[0]
        assert "delete it" not in deep[0]  # the model is a file of the environment's package, not a download
        verified = setup_tools.verify_tool(SETUP_STEP_BY_TOOL["geneml"])
        assert verified["ready"] is False and "does not match the pinned sha256" in verified["errors"][-1]
        path.write_bytes(b"x")
        status = gm.check_geneml_health()
        assert status["ready"] is False and status["assets"] == {"model": False} and "missing or changed" in status["errors"][0]

    def test_a_package_that_cannot_be_found_fails_without_a_model_check(self, geneml_package, monkeypatch):
        monkeypatch.setattr(gm, "module_location", lambda _python, module: None)
        assert "not importable" in gm.geneml_asset_problems()[0]

    def test_bootstrap_downloads_nothing_and_fails_on_a_changed_model(self, geneml_package, no_network, capsys):
        package, model = geneml_package
        gm.bootstrap_geneml()  # the sockets are closed
        assert "nothing to download" in capsys.readouterr().out
        (package / gm.GENEML_MODEL_RELATIVE).write_bytes(b"x" * len(model))
        with pytest.raises(RuntimeError, match="geneML bootstrap incomplete"):
            gm.bootstrap_geneml()


# --------------------------------------------------------------------------------------------------------------------
# The real tools, with the network denied by the operating system (integration: needs the helper environments and the weights)


def _network_denied(argv: list[str], tmp_path: Path) -> list[str]:
    """``argv`` wrapped so that the operating system refuses every network call, or skip when this host cannot."""
    if sys.platform == "darwin" and shutil.which("sandbox-exec"):
        profile = tmp_path / "deny-network.sb"
        profile.write_text("(version 1)\n(allow default)\n(deny network*)\n", encoding="utf-8")
        return ["sandbox-exec", "-f", str(profile), *argv]
    if sys.platform.startswith("linux") and shutil.which("unshare"):
        return ["unshare", "--net", "--map-root-user", *argv]
    pytest.skip("this host has no sandbox-exec or unshare to deny the network")


def _thread_limited(env: dict[str, str]) -> dict[str, str]:
    env.update({"TF_NUM_INTRAOP_THREADS": "2", "TF_NUM_INTEROP_THREADS": "2", "OMP_NUM_THREADS": "2"})
    return env


@pytest.mark.integration
class TestTheRealTools:
    def _tiberius_ready(self) -> Path:
        if not os.environ.get("FUNSUITE_TIBERIUS_ENV"):
            pytest.skip("FUNSUITE_TIBERIUS_ENV is not set (funsuite setup --tools tiberius creates the helper environment)")
        status = tb.check_tiberius_health()
        if not status["ready"]:
            pytest.skip("Tiberius is not installed: " + "; ".join(status["errors"])[:300])
        python = tb.tiberius_env_python()
        assert python is not None
        return python

    def _geneml_ready(self) -> Path:
        if not os.environ.get("FUNSUITE_GENEML_ENV"):
            pytest.skip("FUNSUITE_GENEML_ENV is not set (funsuite setup --tools geneml creates the helper environment)")
        status = gm.check_geneml_health()
        if not status["ready"]:
            pytest.skip("geneML is not installed: " + "; ".join(status["errors"])[:300])
        python = gm.geneml_env_python()
        assert python is not None
        return python

    def test_the_denial_is_real(self, tmp_path):
        """The runs below prove nothing unless the wrapper really refuses a connection a plain run makes."""
        code = "import socket; socket.create_connection(('github.com', 443), timeout=10).close()"
        plain = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
        if plain.returncode != 0:
            pytest.skip("this host cannot reach github.com, so there is no connection to deny")
        denied = subprocess.run(
            _network_denied([sys.executable, "-c", code], tmp_path), capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL
        )
        assert denied.returncode != 0

    def test_both_pass_setups_sha256_check(self):
        self._geneml_ready()
        self._tiberius_ready()
        for tool in ("geneml", "tiberius"):
            verified = setup_tools.verify_tool(SETUP_STEP_BY_TOOL[tool])
            assert verified["ready"] is True, verified["errors"]

    def test_the_installed_tiberius_downloads_only_when_given_a_model_config(self):
        """Read at the pinned tag: ``resolve_weight_download`` is reached only under ``if config:``, which ``--model`` leaves empty."""
        python = self._tiberius_ready()
        from funsuite_bgc_np.tool_envs import module_location

        package = module_location(python, "tiberius")
        assert package is not None
        source = (package / "main.py").read_text(encoding="utf-8")
        assert "if config:\n        model_path = resolve_weight_download(config)" in source
        assert source.count("resolve_weight_download(") == 2  # its definition and that one call

    def test_a_tiberius_run_with_the_local_weights_and_no_network(self, tmp_path):
        python = self._tiberius_ready()
        import gzip

        genome = tmp_path / "sample.fa.gz"
        genome.write_bytes(gzip.compress((FIXTURES / "synthetic_single.fasta").read_bytes()))
        env_dir = python.parent.parent
        before = sorted(p.name for p in env_dir.glob("lib/python*/site-packages/model_weights"))
        command = [str(python), "-m", "tiberius.main", "--genome", str(genome), *tb.tiberius_model_arguments(),
                   "--out", str(tmp_path / "out.gff3"), str(tmp_path / "out.gtf"), "--protseq", str(tmp_path / "out.faa")]
        result = subprocess.run(
            _network_denied(command, tmp_path), cwd=tmp_path, env=_thread_limited(tool_subprocess_env(python.parent)),
            capture_output=True, text=True, timeout=900, check=False, stdin=subprocess.DEVNULL,
        )
        assert result.returncode == 0, result.stderr[-2000:]
        log = (tmp_path / "out.log").read_text(encoding="utf-8")
        assert "maximal chunk length: 100080" in log and "> chunk length: 100080" in log
        assert "clamping seq_len" not in result.stderr and "clamping seq_len" not in log  # gzip input keeps the model's own length
        assert (tmp_path / "out.gff3").is_file() and (tmp_path / "out.gtf").is_file()
        assert sorted(p.name for p in env_dir.glob("lib/python*/site-packages/model_weights")) == before  # nothing was downloaded
        assert not [p for p in tmp_path.iterdir() if p.name.startswith("fungi")]

    def test_a_geneml_run_with_no_network(self, tmp_path):
        python = self._geneml_ready()
        version = subprocess.run([str(python.parent / "geneml"), "--version"], capture_output=True, text=True, check=False,
                                 env=tool_subprocess_env(python.parent), stdin=subprocess.DEVNULL, timeout=120)
        assert version.stdout.strip() == f"geneML {gm.GENEML_VERSION}"
        command = [str(python.parent / "geneml"), str(FIXTURES / "synthetic_single.fasta"), "-o", str(tmp_path / "out.gff3"),
                   "-p", str(tmp_path / "out.faa"), "-c", "1"]
        result = subprocess.run(
            _network_denied(command, tmp_path), cwd=tmp_path, env=_thread_limited(tool_subprocess_env(python.parent)),
            capture_output=True, text=True, timeout=900, check=False, stdin=subprocess.DEVNULL,
        )
        assert result.returncode == 0, result.stderr[-2000:]
        assert (tmp_path / "out.gff3").is_file() and (tmp_path / "out.faa").is_file()
