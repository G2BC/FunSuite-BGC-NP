"""Tests for the BGC-MAC / BGC-MAP integration (T43: upstream featurisation, strict loading;
T85: the dedicated environment and its batch driver).

Two layers:

* Unit tests that need neither the upstream clone, the weights nor torch (paths, pre-flight in
  the interpreter of ``FUNSUITE_BGC_MAC_MAP_ENV``, md5 gate, bootstrap and the pinned commit of
  the clone (T297, against a local bare repository: no network), upstream CSV parsing,
  SMILES canonicalisation, the batch driver and its client, warning bookkeeping in Chemical Structure
  and 3, the workflow adapter, the subprocess command).
* Ground-truth tests, skipped unless ``funsuite setup`` installed the assets on this host,
  that run BGC-MAC / BGC-MAP on ``tests/fixtures/bgc_mac/KV441386.1.region001.gbk`` (through
  the driver, and in-process where this interpreter carries torch) and require their numbers
  to equal the CSVs upstream's ``experiment/predict_new.py`` wrote for the same file
  (``tests/fixtures/bgc_mac/README.md``).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import types
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from Bio import SeqIO

from funsuite_bgc_np import bgc_mac_map as mod
from funsuite_bgc_np import bgc_mac_map_driver as driver
from funsuite_bgc_np.bgc_mac_map import (
    ASSET_FILES,
    BGC_MAC_MAP_ENV_VAR,
    BGC_MAC_MAP_PINNED_SHA,
    BIOSYNTHETIC_CLASSES,
    DRIVER_PACKAGES,
    ESM_BATCHING_LENGTH_SORTED,
    ESM_BATCHING_UPSTREAM,
    ESM_DEFAULT_WORKING_SET_MB,
    ESM_MEM_MB_VAR,
    METHOD_BGC_MAC,
    METHOD_BGC_MAP,
    UPSTREAM_MAC_COLUMNS,
    UPSTREAM_TO_FUNSUITE_CLASS,
    BgcMacMapDriverError,
    BgcMacMapRunner,
    EsmBatching,
    EsmMemoryError,
    EsmRegion,
    bootstrap_bgc_mac_map,
    canonical_smiles,
    check_bgc_mac_map_assets,
    esm_batch_bytes,
    esm_working_set_limit,
    get_checkpoint_paths,
    parse_upstream_mac_csv,
    parse_upstream_map_csv,
    plan_esm_calls,
    refuse_protein_too_long,
    run_bgc_mac_map_batch,
    run_upstream_predict,
    verify_asset_checksums,
)
from funsuite_bgc_np.consolidation.models import METHOD_NOT_COMPUTED
from funsuite_bgc_np.defaults import TOOL_TIMEOUTS_MIN, available_cpus

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "bgc_mac"
FIXTURE_GBK = FIXTURES / "KV441386.1.region001.gbk"
FIXTURE_MAC_CSV = FIXTURES / "MAC_KV441386_2026-09-23_07-14.csv"
FIXTURE_MAP_CSV = FIXTURES / "MAP_KV441386_2026-09-23_07-22.csv"
FIXTURE_SMILES = "CC1=CCC2CC1C2(C)C"  # (+/-)-alpha-pinene, the SMILES upstream was given

ASSETS_READY = check_bgc_mac_map_assets()["ready"]
needs_assets = pytest.mark.skipif(
    not ASSETS_READY, reason="BGC-MAC/BGC-MAP assets not installed on this host (funsuite setup)"
)
CLONE_PRESENT = get_checkpoint_paths()["predict_script"].is_file()
needs_clone = pytest.mark.skipif(
    not CLONE_PRESENT, reason="EvoCatalysis/BGC_annotation clone not present (funsuite setup)"
)
#: The in-process runner imports torch: only inside funsuite-bgc-mac-map (T85).
LOCAL_STACK = importlib.util.find_spec("torch") is not None
needs_local_stack = pytest.mark.skipif(
    not LOCAL_STACK,
    reason="torch is not in this interpreter: the in-process runner runs inside funsuite-bgc-mac-map",
)
RDKIT_PRESENT = importlib.util.find_spec("rdkit") is not None


def _md5_bytes(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def _tiny_assets(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    """Replace the asset table with four tiny fake files whose md5/size are known."""
    contents = {name: f"fake {name}".encode() for name in ASSET_FILES}
    table = {
        name: {**spec, "md5": _md5_bytes(contents[name]), "size": len(contents[name])}
        for name, spec in ASSET_FILES.items()
    }
    monkeypatch.setattr(mod, "ASSET_FILES", table)
    return contents


def _all_packages(monkeypatch: pytest.MonkeyPatch, present: bool = True) -> None:
    """Report every driver package as present (or absent), whatever this interpreter carries."""
    monkeypatch.setattr(
        mod, "bgc_mac_map_package_status", lambda: {pip: present for pip in DRIVER_PACKAGES.values()}
    )


#: What the test repositories are committed with (the host's git configuration does not apply).
GIT_CONFIG = (
    "-c", "user.email=t@example.org", "-c", "user.name=t", "-c", "init.defaultBranch=main",
    "-c", "commit.gpgsign=false",
)


def _git(cwd: Path, *args: str) -> str:
    git = shutil.which("git")
    assert git, "git is a prerequisite of the project (funsuite setup clones with it)"
    done = subprocess.run([git, *GIT_CONFIG, *args], cwd=cwd, capture_output=True, text=True, check=True, timeout=60)
    return done.stdout.strip()


def _commit_upstream_tree(root: Path, marker: str) -> str:
    """Commit the files the pre-flight requires (``marker`` in each) and return the commit."""
    for rel in mod.UPSTREAM_REQUIRED_FILES:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(f"# upstream {rel} ({marker})\n")
    (root / ".gitignore").write_text("ckpt/\ndata/\n")  # as upstream's: the assets stay untracked
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", marker)
    return _git(root, "rev-parse", "HEAD")


def _pinned_checkout(root: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Make ``root`` a git checkout of the required files and pin its commit."""
    root.mkdir(parents=True, exist_ok=True)
    _git(root, "init", "-q")
    head = _commit_upstream_tree(root, "pinned")
    monkeypatch.setattr(mod, "BGC_MAC_MAP_PINNED_SHA", head)
    return head


@pytest.fixture
def local_upstream(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> types.SimpleNamespace:
    """A local bare repository playing github.com/EvoCatalysis/BGC_annotation: the pinned commit,
    then a later one on ``main`` (upstream moved on), so a fresh clone's HEAD is not the pin."""
    work = tmp_path / "upstream-work"
    work.mkdir()
    _git(work, "init", "-q")
    pinned = _commit_upstream_tree(work, "pinned")
    later = _commit_upstream_tree(work, "later")
    bare = tmp_path / "BGC_annotation.git"
    _git(tmp_path, "clone", "-q", "--bare", str(work), str(bare))
    monkeypatch.setattr(mod, "UPSTREAM_REPO_URL", str(bare))
    monkeypatch.setattr(mod, "BGC_MAC_MAP_PINNED_SHA", pinned)
    return types.SimpleNamespace(bare=bare, pinned=pinned, later=later)


def _bare_runner(tmp_path: Path) -> BgcMacMapRunner:
    """A runner without the clone (nor torch): only the attributes the scoring methods read."""
    runner = BgcMacMapRunner.__new__(BgcMacMapRunner)
    runner.root = tmp_path
    runner.device = types.SimpleNamespace(type="cpu")
    runner.upstream_commit = None
    runner._cache = {}
    runner._verified = set()
    runner._mac_models = runner._map_models = None
    runner._esm_batching = {}
    runner._esm_refused = {}
    runner._esm_failed = {}
    runner.esm_limit_bytes = esm_working_set_limit({})
    return runner


class _StubBgc:
    """Mimics ``data_preparation.BGC.Bgc(database="new")`` for a given enzyme list."""

    def __init__(self, gbk: str, sequences: list[str], product: list[str] | None = None):
        self.gbk = gbk
        self.bgc_number = Path(gbk).stem
        self.gene_number = len(sequences)
        self._seqs = sequences
        self.product = list(product) if product else [None]

    def get_enzyme_list(self):
        return [types.SimpleNamespace(aa_sequence=s, identifier={"locus_tag": f"L{i}"}) for i, s in enumerate(self._seqs, 1)]

    def get_info(self):
        return [[self.bgc_number, x, None, list(self._seqs), 0] for x in self.product]


# ---------------------------------------------------------------------------------------------
# Vocabulary, paths, pre-flight, checksums, bootstrap
# ---------------------------------------------------------------------------------------------


def test_class_vocabulary_and_upstream_columns() -> None:
    assert BIOSYNTHETIC_CLASSES == ["NRP", "Other", "Polyketide", "RiPP", "Saccharide", "Terpene"]
    assert UPSTREAM_MAC_COLUMNS[2] == "Polyketdie"  # upstream typo, kept for the CSV parser
    assert UPSTREAM_TO_FUNSUITE_CLASS["Polyketdie"] == "Polyketide"
    assert METHOD_BGC_MAC == "upstream:bgc-mac@zenodo-20688675"
    assert METHOD_BGC_MAP == "upstream:bgc-map@zenodo-20688675"


def test_get_checkpoint_paths_are_upstream_layout(tmp_path: Path) -> None:
    paths = get_checkpoint_paths(tmp_path)
    assert paths["mac_ckpt"] == tmp_path / "ckpt/BGC_MAC/MAC_default/MAC_default.ckpt"
    assert paths["map_ckpt"] == tmp_path / "ckpt/BGC_MAP/MAP_default/MAP_default.ckpt"
    # load_model_and_alphabet_local needs the regression head next to the weights, under data/
    assert paths["esm2_weights"].parent == paths["esm2_regression"].parent == tmp_path / "data"
    assert paths["esm2_regression"].name == "esm2_t33_650M_UR50D-contact-regression.pt"
    assert paths["predict_script"] == tmp_path / "experiment" / "predict_new.py"
    assert paths["esm_cache_dir"] == tmp_path / "data" / "esm_cache"


def test_preflight_refuses_an_unusable_esm_memory_limit_before_any_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mod, "bgc_mac_map_root", lambda: tmp_path)
    _all_packages(monkeypatch, present=True)
    monkeypatch.delenv(ESM_MEM_MB_VAR, raising=False)
    assert not any(ESM_MEM_MB_VAR in e for e in check_bgc_mac_map_assets()["errors"])
    monkeypatch.setenv(ESM_MEM_MB_VAR, "8GB")
    status = check_bgc_mac_map_assets()
    assert status["ready"] is False
    assert any(ESM_MEM_MB_VAR in e and "positive whole number" in e for e in status["errors"])


def test_check_assets_reports_every_missing_piece(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "bgc_mac_map_root", lambda: tmp_path)
    _all_packages(monkeypatch, present=False)
    status = check_bgc_mac_map_assets()
    assert status["tool"] == status["name"] == "bgc_mac_map"
    assert status["ready"] is False
    assert status["assets"]["upstream_clone"] is False
    for key in ("mac_default_ckpt", "map_default_ckpt", "esm2_650M_weights", "esm2_650M_contact_regression"):
        assert status["assets"][key] is False
    assert all("funsuite setup" in e for e in status["errors"])
    assert "rdkit" in status["packages"] and "gradnorm-pytorch" in status["packages"]
    assert status["packages"]["funsuite-bgc-np"] is False  # the driver runs `-m funsuite_bgc_np...`
    packages_error = next(e for e in status["errors"] if "Python packages are missing" in e)
    assert BGC_MAC_MAP_ENV_VAR in packages_error and "funsuite-bgc-mac-map" in packages_error


def test_packages_are_probed_in_the_interpreter_the_variable_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T85: from any environment, the pre-flight looks where the driver will run."""
    (tmp_path / "funsuite-bgc-mac-map" / "bin").mkdir(parents=True)
    prefix = (tmp_path / "funsuite-bgc-mac-map").resolve()
    monkeypatch.setenv(BGC_MAC_MAP_ENV_VAR, str(prefix))
    status = check_bgc_mac_map_assets()  # no interpreter there yet: strict, never this one
    assert status["interpreter"] == str(prefix / "bin" / "python")
    assert set(status["packages"]) == set(DRIVER_PACKAGES.values())
    assert not any(status["packages"].values())
    assert any(f"no interpreter at {prefix / 'bin' / 'python'}" in e for e in status["errors"])

    (prefix / "bin" / "python").write_text("#!/bin/sh\n")
    probed: list[tuple[Path, dict[str, str]]] = []

    def fake_module_status(python: Path, modules: dict[str, str]) -> dict[str, bool]:
        probed.append((python, dict(modules)))
        return {pip: pip != "torch" for pip in modules.values()}

    monkeypatch.setattr(mod, "module_status", fake_module_status)
    status = check_bgc_mac_map_assets()
    assert probed == [(prefix / "bin" / "python", DRIVER_PACKAGES)]
    assert status["packages"]["torch"] is False and status["packages"]["rdkit"] is True
    error = next(e for e in status["errors"] if "Python packages are missing" in e)
    assert f"missing for {prefix / 'bin' / 'python'}): torch." in error
    assert f"{BGC_MAC_MAP_ENV_VAR} names {prefix / 'bin'}" in error


def test_check_assets_gate_is_the_published_size(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "bgc_mac_map_root", lambda: tmp_path)
    _all_packages(monkeypatch)
    contents = _tiny_assets(monkeypatch)
    _pinned_checkout(tmp_path, monkeypatch)
    for name, spec in mod.ASSET_FILES.items():
        path = tmp_path / spec["relpath"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents[name] + b"x")  # one byte too long
    status = check_bgc_mac_map_assets()
    assert status["ready"] is False
    assert status["assets"]["upstream_clone"] is True
    assert status["assets"]["mac_default_ckpt"] is False

    for name, spec in mod.ASSET_FILES.items():
        (tmp_path / spec["relpath"]).write_bytes(contents[name])
    status = check_bgc_mac_map_assets(verify_checksums=True)
    assert status["errors"] == [] and status["ready"] is True
    assert set(status["checksums"]) == set(mod.ASSET_FILES)


def test_verify_asset_checksums_rejects_a_corrupt_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    contents = _tiny_assets(monkeypatch)
    for name, spec in mod.ASSET_FILES.items():
        path = tmp_path / spec["relpath"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents[name])
    digests = verify_asset_checksums(root=tmp_path)
    assert digests == {name: spec["md5"] for name, spec in mod.ASSET_FILES.items()}

    (tmp_path / mod.ASSET_FILES["MAC_default.ckpt"]["relpath"]).write_bytes(b"corrupt")
    with pytest.raises(RuntimeError) as excinfo:
        verify_asset_checksums(["MAC_default.ckpt"], root=tmp_path)
    assert "MAC_default.ckpt" in str(excinfo.value)
    assert "funsuite setup" in str(excinfo.value)
    with pytest.raises(RuntimeError, match="missing"):
        verify_asset_checksums(["MAP_default.ckpt"], root=tmp_path / "elsewhere")


def test_bootstrap_downloads_links_esm_and_verifies_md5(
    local_upstream: types.SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    contents = _tiny_assets(monkeypatch)
    root, hub = tmp_path / "clone", tmp_path / "hub"
    fetched: list[str] = []

    def fake_download(url: str, dest: Path, reporter: Any = None) -> None:
        fetched.append(url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(contents[dest.name])

    monkeypatch.setattr(mod, "_download", fake_download)
    reporter = MagicMock()
    assert bootstrap_bgc_mac_map(target_dir=root, reporter=reporter, hub_dir=hub) is True

    assert sorted(fetched) == sorted(spec["url"] for spec in mod.ASSET_FILES.values())
    for name in mod.ESM_ASSETS:
        linked = root / mod.ASSET_FILES[name]["relpath"]
        assert linked.is_symlink() and linked.resolve() == (hub / name).resolve()
    assert (root / "ckpt/BGC_MAC/MAC_default/MAC_default.ckpt").read_bytes() == contents["MAC_default.ckpt"]
    assert (root / "data" / "esm_cache").is_dir()
    messages = " ".join(str(c.args[0]) for c in reporter.initialization.call_args_list)
    assert "md5" in messages and "OK" in messages

    # Second run: everything present at the published size, nothing fetched again.
    fetched.clear()
    bootstrap_bgc_mac_map(target_dir=root, reporter=None, hub_dir=hub)
    assert fetched == []

    # A download whose md5 does not match the record fails the setup and is removed.
    def bad_download(url: str, dest: Path, reporter: Any = None) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"x" * len(contents[dest.name]))  # right size, wrong bytes

    (root / "ckpt/BGC_MAC/MAC_default/MAC_default.ckpt").unlink()
    monkeypatch.setattr(mod, "_download", bad_download)
    with pytest.raises(RuntimeError, match="md5"):
        bootstrap_bgc_mac_map(target_dir=root, reporter=None, hub_dir=hub)
    assert not (root / "ckpt/BGC_MAC/MAC_default/MAC_default.ckpt").exists()


def test_the_pin_is_the_commit_the_fixtures_and_the_licence_record_name() -> None:
    """T297: upstream's ``main`` on 2026-10-21 (``git ls-remote``), the commit the ground-truth CSVs
    were written with and the one ``NOTICE`` and the licence record name."""
    assert BGC_MAC_MAP_PINNED_SHA == "d6119811d9c1bab2ea45ef77fc5d20dfb6fc3361"
    short = BGC_MAC_MAP_PINNED_SHA[:7]
    assert f"clone commit `{short}`" in (FIXTURES / "README.md").read_text(encoding="utf-8")
    assert f"EvoCatalysis/BGC_annotation, commit {short}" in (REPO_ROOT / "NOTICE").read_text(encoding="utf-8")
    licences = (REPO_ROOT / "docs" / "third_party_licenses.md").read_text(encoding="utf-8")
    assert f"EvoCatalysis/BGC_annotation `{short}`: **no licence**" in licences


def test_preflight_refuses_a_clone_at_another_commit_and_moves_nothing(
    local_upstream: types.SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", str(local_upstream.bare), str(root))  # upstream's main: the later commit
    monkeypatch.setattr(mod, "bgc_mac_map_root", lambda: root)
    _all_packages(monkeypatch)
    for name in ("_git", "run_installation", "_download"):  # a pre-flight runs nothing and fetches nothing
        monkeypatch.setattr(mod, name, MagicMock(side_effect=AssertionError(f"{name} called by the pre-flight")))

    def clone_errors() -> list[str]:
        return [e for e in check_bgc_mac_map_assets()["errors"] if "BGC_annotation clone" in e]

    status = check_bgc_mac_map_assets()
    assert status["ready"] is False and status["assets"]["upstream_clone"] is False
    (error,) = clone_errors()
    assert f"clone at {root} is at commit {local_upstream.later}, not the pinned {local_upstream.pinned}." in error
    assert "Run 'funsuite setup --tools bgc_mac_map' during installation: it checks out the pinned commit." in error
    assert mod.clone_commit(root) == local_upstream.later  # reported, never moved

    _git(root, "checkout", "-q", "--detach", local_upstream.pinned)
    assert check_bgc_mac_map_assets()["assets"]["upstream_clone"] is True and clone_errors() == []

    # A directory the variable names is named in the message (T89), whatever the commit problem.
    monkeypatch.setenv(mod.BGC_MAC_MAP_DIR_VAR, str(root))
    _git(root, "checkout", "-q", "--detach", local_upstream.later)
    (error,) = clone_errors()
    assert "not the pinned" in error and f"{mod.BGC_MAC_MAP_DIR_VAR} names this directory" in error

    shutil.rmtree(root / ".git")  # the files are there, the commit cannot be read
    status = check_bgc_mac_map_assets()
    assert status["assets"]["upstream_clone"] is False
    (error,) = clone_errors()
    assert "is not a git checkout" in error and local_upstream.pinned in error and "Move it aside" in error


def test_bootstrap_clones_and_checks_out_the_pin_when_upstream_moved_on(
    local_upstream: types.SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    contents = _tiny_assets(monkeypatch)

    def fake_download(url: str, dest: Path, reporter: Any = None) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(contents[dest.name])

    monkeypatch.setattr(mod, "_download", fake_download)
    root, hub = tmp_path / "third_party" / "bgc_mac_map", tmp_path / "hub"
    said: list[str] = []
    assert bootstrap_bgc_mac_map(target_dir=root, reporter=types.SimpleNamespace(initialization=said.append), hub_dir=hub)
    assert mod.clone_commit(root) == local_upstream.pinned
    assert (root / "experiment" / "predict_new.py").read_text() == "# upstream experiment/predict_new.py (pinned)\n"
    assert any(
        f"is at commit {local_upstream.later}, not the pinned {local_upstream.pinned}: checking out" in line
        for line in said
    )
    monkeypatch.setattr(mod, "bgc_mac_map_root", lambda: root)
    _all_packages(monkeypatch)
    status = check_bgc_mac_map_assets()
    assert status["ready"] is True and status["errors"] == []

    # Ready: a second run makes no git call and downloads nothing.
    monkeypatch.setattr(mod, "_git", MagicMock(side_effect=AssertionError("no git call expected")))
    monkeypatch.setattr(mod, "_download", MagicMock(side_effect=AssertionError("no download expected")))
    assert bootstrap_bgc_mac_map(target_dir=root, reporter=None, hub_dir=hub) is True


def test_bootstrap_reports_an_existing_clone_at_another_commit_and_moves_it_to_the_pin(
    local_upstream: types.SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    contents = _tiny_assets(monkeypatch)
    root, hub = tmp_path / "clone", tmp_path / "hub"
    _git(tmp_path, "clone", "-q", str(local_upstream.bare), str(root))
    for name, spec in mod.ASSET_FILES.items():  # installed earlier: untracked, ignored as upstream ignores them
        (root / spec["relpath"]).parent.mkdir(parents=True, exist_ok=True)
        (root / spec["relpath"]).write_bytes(contents[name])
        (hub / name).parent.mkdir(parents=True, exist_ok=True)
        (hub / name).write_bytes(contents[name])
    monkeypatch.setattr(mod, "_download", MagicMock(side_effect=AssertionError("no download expected")))
    said: list[str] = []
    bootstrap_bgc_mac_map(target_dir=root, reporter=types.SimpleNamespace(initialization=said.append), hub_dir=hub)
    assert mod.clone_commit(root) == local_upstream.pinned
    assert any(f"clone at {root} is at commit {local_upstream.later}, not the pinned" in line for line in said)
    assert (root / mod.ASSET_FILES["MAC_default.ckpt"]["relpath"]).read_bytes() == contents["MAC_default.ckpt"]

    # A clone at the pin whose script was deleted is not taken for an installation.
    (root / "experiment" / "predict_new.py").unlink()
    with pytest.raises(RuntimeError, match="has no experiment/predict_new.py at commit"):
        bootstrap_bgc_mac_map(target_dir=root, reporter=None, hub_dir=hub)
    _git(root, "checkout", "--", ".")

    # A pin the repository does not hold fails the setup with git's message; the clone stays where it was.
    monkeypatch.setattr(mod, "BGC_MAC_MAP_PINNED_SHA", "0" * 40)
    with pytest.raises(RuntimeError, match=re.escape(f"Could not check out BGC_annotation commit {'0' * 40} in {root}:")):
        bootstrap_bgc_mac_map(target_dir=root, reporter=None, hub_dir=hub)
    assert mod.clone_commit(root) == local_upstream.pinned

    # A clone that cannot be made fails the setup with git's message.
    monkeypatch.setattr(mod, "UPSTREAM_REPO_URL", str(tmp_path / "nowhere.git"))
    with pytest.raises(RuntimeError, match="Failed to clone BGC_annotation into"):
        bootstrap_bgc_mac_map(target_dir=tmp_path / "fresh", reporter=None, hub_dir=hub)


# ---------------------------------------------------------------------------------------------
# Upstream CSVs, SMILES
# ---------------------------------------------------------------------------------------------


def test_parse_upstream_mac_csv_fixture(tmp_path: Path) -> None:
    rows = parse_upstream_mac_csv(FIXTURE_MAC_CSV)
    assert len(rows) == 1
    row = rows[0]
    assert row["bgc_id"] == "KV441386.1.region001"
    assert row["probabilities"] == {
        "NRP": 0.01,
        "Other": 0.2,
        "Polyketide": 0.15,
        "RiPP": 0.0,
        "Saccharide": 0.0,
        "Terpene": 0.89,
    }
    assert row["top_class"] == "Terpene" and row["confidence"] == 0.89
    assert row["method"] == METHOD_BGC_MAC

    bad = tmp_path / "MAC_bad.csv"
    bad.write_text(",NRP,Other,Polyketide,RiPP,Saccharide,Terpene\nx,0,0,0,0,0,1\n")
    with pytest.raises(ValueError, match="not a BGC-MAC prediction CSV"):
        parse_upstream_mac_csv(bad)

    # A row without one value per class is refused, never read as a shorter class set (T63).
    short = tmp_path / "MAC_short.csv"
    short.write_text(",NRP,Other,Polyketdie,RiPP,Saccharide,Terpene\nx,0.1,0.9\n")
    with pytest.raises(ValueError, match="shorter"):
        parse_upstream_mac_csv(short)


def test_parse_upstream_map_csv_fixture(tmp_path: Path) -> None:
    rows = parse_upstream_map_csv(FIXTURE_MAP_CSV)
    assert len(rows) == 1
    assert rows[0]["smiles"] == FIXTURE_SMILES
    assert rows[0]["match_score"] == pytest.approx(0.274773)
    assert rows[0]["bgc_id"] == "KV441386.1.region001"
    assert rows[0]["method"] == METHOD_BGC_MAP

    bad = tmp_path / "MAP_bad.csv"
    bad.write_text("Gbk_file,Prospective Product,Probability\nx,CCO,0.5\n")
    with pytest.raises(ValueError, match="not a BGC-MAP prediction CSV"):
        parse_upstream_map_csv(bad)


@pytest.mark.skipif(not RDKIT_PRESENT, reason="rdkit not installed (environment.yml, bgcmac extra)")
def test_canonical_smiles_is_rdkit_and_rejects_garbage() -> None:
    assert canonical_smiles("OC(=O)C") == "CC(=O)O"
    assert canonical_smiles(" CCO ") == "CCO"
    with pytest.raises(ValueError, match="could not parse"):
        canonical_smiles("not-a-smiles")
    with pytest.raises(ValueError, match="Empty"):
        canonical_smiles("   ")


# ---------------------------------------------------------------------------------------------
# Runner: None instead of defaults, upstream featurisation, ground truth
# ---------------------------------------------------------------------------------------------


def test_predict_class_and_match_products_return_none_for_empty_cluster(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    gbk = tmp_path / "empty.gbk"
    gbk.write_text("LOCUS empty\n")
    runner = _bare_runner(tmp_path)
    monkeypatch.setattr(runner, "featurise", lambda path, smiles=None: _StubBgc(str(path), [], smiles))
    monkeypatch.setattr(mod, "canonical_smiles", lambda s: s)

    res = runner.predict_class(gbk)
    assert res["top_class"] is None and res["confidence"] is None and res["probabilities"] is None
    assert res["method"] == METHOD_BGC_MAC and res["n_sequences"] == 0
    assert res["warnings"] and "cannot score an empty enzyme list" in res["warnings"][0]

    scored = runner.match_products(gbk, ["CCO", "CCC"])
    assert [r["match_score"] for r in scored] == [None, None]
    assert all("cannot score an empty enzyme list" in r["warnings"][0] for r in scored)
    assert [r["smiles"] for r in scored] == ["CCO", "CCC"]
    assert runner.match_products(gbk, []) == []


def test_runner_scores_through_upstream_predictors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    gbk = tmp_path / "cluster01.gbk"
    gbk.write_text("LOCUS cluster01\n")
    seqs = ["MKV", "MAAA", "MLL"]
    runner = _bare_runner(tmp_path)
    monkeypatch.setattr(runner, "featurise", lambda path, smiles=None: _StubBgc(str(path), seqs, smiles))
    monkeypatch.setattr(mod, "canonical_smiles", lambda s: s.strip())
    embedding = {"cluster01": [[0.0] * 1280 for _ in seqs]}
    monkeypatch.setattr(runner, "get_bgc_embedding", lambda bgc, cache_dir=None: embedding)
    seen: dict[str, Any] = {}

    def fake_mac(frame: Any, esm_rep: dict) -> np.ndarray:
        seen["mac"] = frame
        return np.array([[0.9123456, 0.1, 0.2, 0.0, 0.0, 0.3]])

    def fake_map(frame: Any, esm_rep: dict) -> np.ndarray:
        seen["map"] = frame
        return np.array([0.75, 0.25][: len(frame)])

    monkeypatch.setattr(runner, "_mac_probabilities", fake_mac)
    monkeypatch.setattr(runner, "_map_probabilities", fake_map)

    res = runner.predict_class(gbk)
    assert res["bgc_id"] == "cluster01" and res["top_class"] == "NRP"
    assert res["confidence"] == 0.9123 and res["probabilities"]["Terpene"] == 0.3
    assert res["n_sequences"] == 3 and res["esm_truncated_to_1022"] is False
    assert list(seen["mac"].columns) == ["BGC_number", "product", "biosyn_class", "enzyme_list", "is_product"]
    assert seen["mac"].iloc[0]["enzyme_list"] == seqs

    scored = runner.match_products(gbk, ["CCO ", "CCC"])
    assert [r["match_score"] for r in scored] == [0.75, 0.25]
    assert [r["canonical_smiles"] for r in scored] == ["CCO", "CCC"]
    assert seen["map"]["product"].tolist() == ["CCO", "CCC"]  # one row per SMILES, as upstream
    assert scored[0]["method"] == METHOD_BGC_MAP
    assert runner.match_product(gbk, "CCO")["match_score"] == 0.75


# ---------------------------------------------------------------------------------------------
# ESM-2 batching and its memory on the CPU (T112)
# ---------------------------------------------------------------------------------------------

#: Peak RSS of one ESM-2 batch above the loaded model on the development Mac, measured in T112 with
#: the embedding loop of that day (the same upstream computation as ``generate_embedding``'s batch;
#: psutil, ``docs/chemical_classification.md``): (proteins, residues each, GB).
MEASURED_ESM_PEAKS = [
    (1, 500, 0.07), (1, 1000, 0.22), (1, 2000, 0.67), (1, 3000, 1.76), (1, 4000, 2.99),
    (4, 2000, 3.44), (8, 1000, 2.13), (4, 3000, 7.47), (8, 2000, 7.24),
    (32, 300, 1.16), (32, 600, 4.20), (3, 3839, 8.75),
]
GB = 1_000_000_000


def test_esm_memory_law_covers_every_measured_peak_and_is_not_loose() -> None:
    for proteins, residues, measured in MEASURED_ESM_PEAKS:
        estimate = esm_batch_bytes(proteins, residues + 2) / GB
        assert estimate >= measured, (proteins, residues)  # never under-estimates a measured peak
        if measured >= 2:
            assert estimate <= 1.25 * measured, (proteins, residues)  # and stays near it
    # What made Chemical Classification swap a 32 GB Mac: 15 proteins padded to a 3839-aa one (T102/T112).
    assert 45 < esm_batch_bytes(15, 3841) / GB < 52
    # Quadratic in the padded length, linear in the number of proteins.
    assert esm_batch_bytes(2, 1000) == 2 * esm_batch_bytes(1, 1000)
    assert esm_batch_bytes(1, 2000) > 3 * esm_batch_bytes(1, 1000)  # and superlinear in the padded length


def test_esm_working_set_limit_is_8000_mb_unless_the_variable_names_another() -> None:
    assert ESM_DEFAULT_WORKING_SET_MB == 8000
    assert esm_working_set_limit({}) == 8 * GB
    assert esm_working_set_limit({ESM_MEM_MB_VAR: "  "}) == 8 * GB
    assert esm_working_set_limit({ESM_MEM_MB_VAR: "24000"}) == 24 * GB
    assert esm_working_set_limit({ESM_MEM_MB_VAR: " 3000 "}) == 3 * GB
    for bad in ("lots", "0", "-5", "1.5", "8GB"):
        with pytest.raises(ValueError, match=ESM_MEM_MB_VAR):
            esm_working_set_limit({ESM_MEM_MB_VAR: bad})


def _tokens(*residues: int) -> list[int]:
    return [n + 2 for n in residues]  # the two special tokens, as embed_regions counts them


def test_plan_makes_one_call_in_the_given_order_when_upstream_batches_fit() -> None:
    lengths = _tokens(*([300] * 70))
    plan = plan_esm_calls(lengths, 8 * GB)
    assert plan.strategy == ESM_BATCHING_UPSTREAM
    assert plan.calls == [list(range(70))]  # the frame in the sample's order: nothing reordered
    assert plan.batches == [list(range(0, 32)), list(range(32, 64)), list(range(64, 70))]  # DataLoader(batch_size=32)
    assert plan.peak_bytes == esm_batch_bytes(32, 302)
    # A host with the memory keeps upstream's batches whatever the proteins: the limit is the only input.
    big = _tokens(3839, *([350] * 14))
    assert plan_esm_calls(big, 100 * GB).strategy == ESM_BATCHING_UPSTREAM
    assert plan_esm_calls([], 8 * GB).calls == [] and plan_esm_calls([], 8 * GB).batches == []


def test_plan_sorts_by_length_and_splits_into_calls_when_an_upstream_batch_exceeds_the_limit() -> None:
    # The region of T102: one 3839-aa CDS without domains and 14 ordinary proteins (15 x 3841 ~ 49 GB).
    residues = [358, 549, 1317, 1360, 541, 815, 407, 235, 156, 326, 350, 637, 703, 3839, 279]
    lengths = _tokens(*residues)
    limit = 8 * GB
    assert esm_batch_bytes(15, max(lengths)) > 40 * GB
    plan = plan_esm_calls(lengths, limit)
    assert plan.strategy == ESM_BATCHING_LENGTH_SORTED
    # Two proteins of 3841 tokens fit together (6.5 GB), three do not: the 3839-aa protein leads a
    # call of two; the next head (1317 aa) fits a full batch, so that call takes everything left.
    assert plan.calls[0] == [13, 3] and len(plan.calls) == 2
    assert sorted(i for call in plan.calls for i in call) == list(range(15))  # every protein once
    for batch in plan.batches:
        assert len(batch) <= 32
        assert esm_batch_bytes(len(batch), max(lengths[i] for i in batch)) <= limit
    assert plan.peak_bytes == max(esm_batch_bytes(len(b), max(lengths[i] for i in b)) for b in plan.batches)
    assert plan.peak_bytes <= limit
    # Longest first within and across calls, so the padding a protein sees is that of its own length class.
    flat = [lengths[i] for call in plan.calls for i in call]
    assert flat == sorted(flat, reverse=True)


def test_plan_keeps_ties_in_order_and_takes_everything_left_once_a_full_batch_fits() -> None:
    # 10 proteins of 1400 aa at 4 GB: 7 fit together, so calls of 7 and 3, in the given order.
    same = plan_esm_calls(_tokens(*([1400] * 10)), 4 * GB)
    assert same.strategy == ESM_BATCHING_LENGTH_SORTED and same.calls == [list(range(7)), [7, 8, 9]]
    # One 3000-aa protein among 40 short ones: it goes alone, then a full batch of the short ones fits
    # and one call holds the other 40 (two batches, 32 and 8).
    many = plan_esm_calls(_tokens(*([100] * 20), 3000, *([100] * 20)), 4 * GB)
    assert many.strategy == ESM_BATCHING_LENGTH_SORTED
    assert many.calls[0] == [20] and len(many.calls) == 2 and len(many.calls[1]) == 40
    assert [len(b) for b in many.batches] == [1, 32, 8]
    # A mixed sample: whatever the lengths, every batch of every call fits and every protein is embedded once.
    lengths = _tokens(*[40 + (i * 977) % 2600 for i in range(300)])
    plan = plan_esm_calls(lengths, 6 * GB)
    assert plan.strategy == ESM_BATCHING_LENGTH_SORTED and len(plan.calls) > 1
    assert sorted(i for call in plan.calls for i in call) == list(range(300))
    assert max(len(b) for b in plan.batches) <= 32 and plan.peak_bytes <= 6 * GB
    for batch in plan.batches:
        assert esm_batch_bytes(len(batch), max(lengths[i] for i in batch)) <= 6 * GB


def test_plan_refuses_a_protein_that_does_not_fit_alone_naming_it() -> None:
    lengths = _tokens(300, 12000, 500)
    with pytest.raises(EsmMemoryError) as excinfo:
        plan_esm_calls(lengths, 8 * GB, names=["PECM_1", "PKS_giant", "PECM_3"])
    message = str(excinfo.value)
    assert "PKS_giant" in message and "12000 aa" in message
    assert f"{esm_batch_bytes(1, 12002) / GB:.1f} GB" in message  # the memory it needs
    assert "8.0 GB" in message and ESM_MEM_MB_VAR in message and "CUDA" in message
    assert f"upstream's batch of 3 padded to it, about {esm_batch_bytes(3, 12002) / GB:.0f} GB" in message
    # Without names the position stands in, and the longest of several too-long proteins is named.
    with pytest.raises(EsmMemoryError, match="#3 is 15000 aa"):
        plan_esm_calls(_tokens(12000, 13000, 15000), 8 * GB)
    with pytest.raises(EsmMemoryError, match="#1 is 12000 aa"):
        refuse_protein_too_long(_tokens(12000), 8 * GB)
    refuse_protein_too_long([], 8 * GB)  # nothing to refuse
    # The same protein passes on a host that allows the memory.
    assert plan_esm_calls(lengths, 120 * GB).strategy == ESM_BATCHING_UPSTREAM


def _protein(residues: int, tag: str) -> str:
    """A protein of exactly ``residues`` letters, unique by its ``tag`` (the fake embedding's vector)."""
    return ("A" * residues)[: residues - len(tag)] + tag


class _FakeGenerateEmbedding:
    """Stands in for upstream's ``generate_embedding(df, esm_ckpt)`` without torch.

    It reproduces what the real function does to its input (``Esm_BGC`` flattens the proteins of
    the rows in order, ``DataLoader(batch_size=32, shuffle=False)`` cuts consecutive runs, the batch
    converter pads each to its longest protein, one first-token vector per protein, results grouped
    by the row's ``BGC_number``), records every call and checks every batch against the memory law
    of the limit it was given.
    """

    def __init__(self, limit_bytes: int | None = None, fail_on: str | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.limit_bytes = limit_bytes
        self.fail_on = fail_on

    def __call__(self, frame: Any, esm_ckpt: str) -> dict[Any, list[str]]:
        info = [
            (label, seq)
            for label, seqs in zip(frame["BGC_number"].tolist(), frame["enzyme_list"].tolist(), strict=True)
            for seq in seqs
        ]
        batches = [info[i : i + 32] for i in range(0, len(info), 32)]
        needs = [esm_batch_bytes(len(b), max(len(seq) for _label, seq in b) + 2) for b in batches]
        self.calls.append({"checkpoint": esm_ckpt, "proteins": [seq for _label, seq in info], "bytes": needs})
        if self.limit_bytes is not None:
            assert max(needs) <= self.limit_bytes, f"a batch of {max(needs) / GB:.1f} GB would have swapped the host"
        if self.fail_on and any(self.fail_on in seq for _label, seq in info):
            raise RuntimeError("upstream failed in this call")
        result: dict[Any, list[str]] = {}
        for label, seq in info:
            result.setdefault(label, []).append(f"vec:{seq[-8:]}:{len(seq)}")
        return result


def _vector(seq: str) -> str:
    return f"vec:{seq[-8:]}:{len(seq)}"


def _embedding_runner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake: _FakeGenerateEmbedding) -> BgcMacMapRunner:
    runner = _bare_runner(tmp_path)
    monkeypatch.setattr(runner, "verify_esm_assets", lambda: None)
    monkeypatch.setattr(runner, "upstream_generate_embedding", lambda: fake)
    return runner


def _key(name: str) -> str:
    """The cache key of a region: its resolved GenBank path (what ``_StubBgc(name, ...)`` resolves to)."""
    return str(Path(name).resolve())


def _region(name: str, *residues: int) -> EsmRegion:
    sequences = [_protein(n, f"{name}{i:02d}") for i, n in enumerate(residues)]
    return EsmRegion(_key(name), name, sequences, [f"{name}_g{i}" for i in range(len(sequences))])


def test_embed_regions_makes_one_upstream_call_for_the_whole_sample_when_its_batches_fit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeGenerateEmbedding(limit_bytes=8 * GB)
    runner = _embedding_runner(tmp_path, monkeypatch, fake)
    first, second = _region("r1", 300, 350, 280), _region("r2", 410, 500)
    runner.embed_regions([first, second])

    assert len(fake.calls) == 1  # one call (one model load) for both regions, not one per region
    call = fake.calls[0]
    assert call["proteins"] == [*first.sequences, *second.sequences]  # the sample's own order
    assert call["checkpoint"] == str(get_checkpoint_paths(tmp_path)["esm2_weights"])
    assert runner._cache[_key("r1")] == {"r1": [_vector(seq) for seq in first.sequences]}  # enzyme-list order, keyed by BGC
    assert runner._cache[_key("r2")] == {"r2": [_vector(seq) for seq in second.sequences]}
    assert runner._esm_batching == {
        _key("r1"): EsmBatching(ESM_BATCHING_UPSTREAM, 1),
        _key("r2"): EsmBatching(ESM_BATCHING_UPSTREAM, 1),
    }


def test_embed_regions_splits_the_calls_so_that_no_upstream_batch_exceeds_the_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeGenerateEmbedding(limit_bytes=8 * GB)  # the fake fails the test on any batch above 8 GB
    runner = _embedding_runner(tmp_path, monkeypatch, fake)
    # The region of T102 (a 3839-aa protein among 14) and a larger one of short proteins and a 1500-aa one.
    giant = _region("giant", 358, 549, 1317, 1360, 541, 815, 407, 235, 156, 326, 350, 637, 703, 3839, 279)
    other = _region("other", *([300] * 40), 1500, *([250] * 10))
    runner.embed_regions([giant, other])

    assert len(fake.calls) > 1  # upstream reloads the model per call: a few calls, never one per protein
    assert len(fake.calls) < 6
    assert max(max(call["bytes"]) for call in fake.calls) <= 8 * GB
    in_call_with_giant = next(call for call in fake.calls if giant.sequences[13] in call["proteins"])
    assert len(in_call_with_giant["proteins"]) <= 2  # it shares its padding with at most one other protein
    for region in (giant, other):  # every protein embedded once, put back in enzyme-list order
        assert runner._cache[region.key] == {region.bgc_number: [_vector(seq) for seq in region.sequences]}
        assert runner._esm_batching[region.key].strategy == ESM_BATCHING_LENGTH_SORTED
    assert sum(len(call["proteins"]) for call in fake.calls) == len(giant.sequences) + len(other.sequences)
    assert runner._esm_batching[giant.key].batches >= 2  # its proteins did not share one batch


def test_embed_regions_refuses_a_region_with_a_protein_too_long_and_embeds_the_rest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeGenerateEmbedding(limit_bytes=8 * GB)
    runner = _embedding_runner(tmp_path, monkeypatch, fake)
    huge, fine = _region("huge", 300, 12000, 200), _region("fine", 400, 500)
    runner.embed_regions([huge, fine])

    assert all(huge.sequences[1] not in call["proteins"] and huge.sequences[0] not in call["proteins"] for call in fake.calls)
    assert runner._cache[fine.key] == {"fine": [_vector(seq) for seq in fine.sequences]}
    assert huge.key not in runner._cache and huge.key not in runner._esm_batching
    bgc = _StubBgc("huge", [], None)
    with pytest.raises(EsmMemoryError, match=r"protein huge_g1 is 12000 aa long"):
        runner.get_bgc_embedding(bgc)
    assert fine.key in runner._cache


def test_embed_regions_records_a_failed_call_for_its_regions_and_raises_only_when_all_fail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeGenerateEmbedding(fail_on="BOOM")
    runner = _embedding_runner(tmp_path, monkeypatch, fake)
    runner.esm_limit_bytes = esm_batch_bytes(1, 1002)  # one 1000-aa protein per call
    ok = _region("ok", 1000, 1000)
    bad = EsmRegion(_key("bad"), "bad", [("A" * 996) + "BOOM"], ["bad_g0"])
    runner.embed_regions([ok, bad])

    assert len(fake.calls) == 3
    assert _key("ok") in runner._cache and _key("bad") not in runner._cache  # the other region is embedded
    with pytest.raises(RuntimeError, match="upstream failed in this call"):
        runner.get_bgc_embedding(_StubBgc("bad", [], None))
    assert runner.get_bgc_embedding(_StubBgc("ok", [], None)) == runner._cache[_key("ok")]

    only_bad = _embedding_runner(tmp_path, monkeypatch, _FakeGenerateEmbedding(fail_on="BOOM"))
    with pytest.raises(RuntimeError, match="upstream failed in this call"):
        only_bad.embed_regions([bad])  # no call succeeded: the whole batch fails loudly


def test_on_cuda_upstream_gets_one_call_and_no_limit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeGenerateEmbedding()  # CUDA: upstream truncates to 1022 tokens, which bounds every batch
    runner = _embedding_runner(tmp_path, monkeypatch, fake)
    runner.device = types.SimpleNamespace(type="cuda")
    big = _region("big", 12000, 300)
    runner.embed_regions([big])
    assert len(fake.calls) == 1 and fake.calls[0]["proteins"] == big.sequences
    assert runner._esm_batching[big.key] == EsmBatching(ESM_BATCHING_UPSTREAM, 1) and not runner._esm_refused


def test_prefetch_embeds_every_region_together_and_scoring_reuses_the_embedding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeGenerateEmbedding(limit_bytes=8 * GB)
    runner = _embedding_runner(tmp_path, monkeypatch, fake)
    sequences = {
        "a": [_protein(300, "a0"), _protein(310, "a1")],
        "b": [_protein(320, "b0")],
        "empty": [],
    }
    paths = {name: tmp_path / f"{name}.gbk" for name in (*sequences, "broken")}
    for path in paths.values():
        path.write_text("LOCUS x\n")

    def featurise(path: Any, smiles: Any = None) -> _StubBgc:
        if Path(path).stem == "broken":
            raise TypeError("'NoneType' object is not subscriptable")
        return _StubBgc(str(path), sequences[Path(path).stem], smiles)

    monkeypatch.setattr(runner, "featurise", featurise)
    monkeypatch.setattr(mod, "canonical_smiles", lambda s: s.strip())
    monkeypatch.setattr(runner, "_mac_probabilities", lambda frame, rep: np.array([[0.9, 0.1, 0.0, 0.0, 0.0, 0.0]]))
    monkeypatch.setattr(runner, "_map_probabilities", lambda frame, rep: np.array([0.5]))
    messages: list[str] = []
    runner.prefetch_embeddings([paths["a"], paths["b"], paths["a"], paths["empty"], paths["broken"]], report=messages.append)

    assert len(fake.calls) == 1 and fake.calls[0]["proteins"] == [*sequences["a"], *sequences["b"]]  # a once, no empty
    assert len(messages) == 1 and "generate_embedding call 1/1: 3 protein(s) in 1 batch(es), longest 320 aa" in messages[0]
    res = runner.predict_class(paths["a"])
    assert res["top_class"] == "NRP" and res["esm_batching"] == ESM_BATCHING_UPSTREAM and res["esm_batches"] == 1
    assert runner.match_products(paths["a"], ["CCO"])[0]["esm_batching"] == ESM_BATCHING_UPSTREAM
    assert runner.predict_class(paths["b"])["top_class"] == "NRP"
    assert runner.predict_class(paths["empty"])["top_class"] is None  # nothing to embed: the scoring says so
    assert len(fake.calls) == 1  # scoring never embedded again
    with pytest.raises(TypeError, match="not subscriptable"):  # the parser's error reaches the scoring call
        runner.predict_class(paths["broken"])
    # A region nobody prefetched is embedded on demand, alone, through the same path.
    late = tmp_path / "late.gbk"
    late.write_text("LOCUS x\n")
    sequences["late"] = [_protein(305, "l0")]
    assert runner.predict_class(late)["esm_batching"] == ESM_BATCHING_UPSTREAM
    assert len(fake.calls) == 2 and fake.calls[1]["proteins"] == sequences["late"]


def test_the_esm_disk_cache_keeps_its_format_and_skips_the_embedding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pickle

    fake_torch = types.ModuleType("torch")
    fake_torch.save = lambda obj, path: Path(path).write_bytes(pickle.dumps(obj))  # type: ignore[attr-defined]
    fake_torch.load = lambda path, map_location=None, weights_only=None: pickle.loads(Path(path).read_bytes())  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    gbk = tmp_path / "cluster.gbk"
    gbk.write_text("LOCUS x\n")
    sequences = [_protein(300, "c0"), _protein(310, "c1")]
    cache = tmp_path / "esm cache"

    fake = _FakeGenerateEmbedding()
    runner = _embedding_runner(tmp_path, monkeypatch, fake)
    monkeypatch.setattr(runner, "featurise", lambda path, smiles=None: _StubBgc(str(path), sequences, smiles))
    runner.prefetch_embeddings([gbk], cache_dir=cache)
    stored = pickle.loads((cache / "cluster_esm.pt").read_bytes())  # <bgc_number>_esm.pt = {bgc_number: [vector]}
    assert stored == {"cluster": [_vector(seq) for seq in sequences]} and len(fake.calls) == 1

    again_fake = _FakeGenerateEmbedding()
    again = _embedding_runner(tmp_path, monkeypatch, again_fake)
    monkeypatch.setattr(again, "featurise", lambda path, smiles=None: _StubBgc(str(path), sequences, smiles))
    again.prefetch_embeddings([gbk], cache_dir=cache)
    assert again_fake.calls == [] and again._cache[str(gbk.resolve())] == stored
    assert again.get_bgc_embedding(again.featurise(gbk), cache_dir=cache) == stored
    assert str(gbk.resolve()) not in again._esm_batching  # read from disk: no batching to report


def test_enzyme_names_label_cds_and_domains() -> None:
    bgc = types.SimpleNamespace(
        get_enzyme_list=lambda: [
            types.SimpleNamespace(identifier={"protein_id": "XP_1", "locus_tag": "AFUA_1G1"}, aa_sequence="M"),
            types.SimpleNamespace(identifier={"gene": "pksP"}, aa_sequence="M"),
            types.SimpleNamespace(identifier={}, aa_sequence="M"),
            types.SimpleNamespace(locus_tag="PECM_006578", label="TauD.1", name="x", aa_sequence="M"),
        ]
    )
    assert BgcMacMapRunner.enzyme_names(bgc) == ["AFUA_1G1", "pksP", "sequence #3", "PECM_006578 TauD.1"]


def test_a_protein_too_long_for_the_limit_leaves_the_region_not_computed_with_the_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gbk = tmp_path / "giant.gbk"
    gbk.write_text("LOCUS giant\n")
    runner = _bare_runner(tmp_path)
    monkeypatch.setattr(runner, "featurise", lambda path, smiles=None: _StubBgc(str(path), ["M" * 12000, "MKV"], smiles))
    monkeypatch.setattr(mod, "canonical_smiles", lambda s: s.strip())

    def refuse(bgc: Any, cache_dir: Any = None) -> dict:
        raise EsmMemoryError("protein L1 is 12000 aa long: ESM-2 650M on the CPU needs about 27.4 GB")

    monkeypatch.setattr(runner, "get_bgc_embedding", refuse)
    res = runner.predict_class(gbk)
    assert res["top_class"] is None and res["confidence"] is None and res["probabilities"] is None
    assert res["esm_batching"] is None and res["esm_batches"] is None
    assert len(res["warnings"]) == 1 and res["warnings"][0].startswith("giant.gbk: BGC-MAC not computed: protein L1 is 12000 aa")
    scored = runner.match_products(gbk, ["CCO", "CCC"])
    assert [r["match_score"] for r in scored] == [None, None]
    assert all("BGC-MAP not computed: protein L1 is 12000 aa" in r["warnings"][0] for r in scored)


def test_results_record_how_the_esm_batches_were_formed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    gbk = tmp_path / "cluster01.gbk"
    gbk.write_text("LOCUS cluster01\n")
    runner = _bare_runner(tmp_path)
    monkeypatch.setattr(runner, "featurise", lambda path, smiles=None: _StubBgc(str(path), ["MKV", "MAAA"], smiles))
    monkeypatch.setattr(mod, "canonical_smiles", lambda s: s.strip())
    key = str(gbk.resolve())

    def embed(bgc: Any, cache_dir: Any = None) -> dict:
        runner._esm_batching[key] = EsmBatching(ESM_BATCHING_LENGTH_SORTED, 2)
        return {"cluster01": [[0.0] * 1280, [0.0] * 1280]}

    monkeypatch.setattr(runner, "get_bgc_embedding", embed)
    monkeypatch.setattr(runner, "_mac_probabilities", lambda frame, rep: np.array([[0.9, 0.1, 0.0, 0.0, 0.0, 0.0]]))
    monkeypatch.setattr(runner, "_map_probabilities", lambda frame, rep: np.array([0.5]))
    res = runner.predict_class(gbk)
    assert res["esm_batching"] == ESM_BATCHING_LENGTH_SORTED and res["esm_batches"] == 2
    assert runner.match_products(gbk, ["CCO"])[0]["esm_batching"] == ESM_BATCHING_LENGTH_SORTED


@pytest.mark.integration
@needs_clone
@needs_local_stack
def test_upstream_featurisation_domains_replace_their_parent_cds(tmp_path: Path) -> None:
    """``Bgc.get_enzyme_list``: a CDS with aSDomains contributes its domains, others their CDS."""
    runner = BgcMacMapRunner()
    bgc = runner.featurise(FIXTURE_GBK)
    got = BgcMacMapRunner.enzyme_sequences(bgc)

    expected: list[list[str]] = []
    domains_of_last: list[str] | None = None
    for record in SeqIO.parse(str(FIXTURE_GBK), "genbank"):
        for feat in record.features:
            if feat.type == "CDS":
                expected.append([feat.qualifiers["translation"][0]])
                domains_of_last = []
            elif feat.type == "aSDomain" and domains_of_last is not None:
                domains_of_last.append(feat.qualifiers["translation"][0])
                expected[-1] = domains_of_last
    flat = [seq for group in expected for seq in group]
    assert got == flat
    assert bgc.gene_number == 8 and len(flat) in (8, 9)
    assert runner.featurise(FIXTURE_GBK, smiles=["CCO"]).get_info()[0][1] == "CCO"


@pytest.mark.integration
@needs_assets
@needs_local_stack
def test_in_process_equals_upstream_predict_new_csvs() -> None:
    """FunSuite's probabilities equal the CSVs ``experiment/predict_new.py`` wrote for the same file."""
    runner = BgcMacMapRunner()
    res = runner.predict_class(FIXTURE_GBK)
    assert res["warnings"] == [] and res["method"] == METHOD_BGC_MAC
    expected = parse_upstream_mac_csv(FIXTURE_MAC_CSV)[0]["probabilities"]
    assert {k: round(v, 2) for k, v in res["probabilities"].items()} == expected
    assert res["top_class"] == "Terpene"
    assert set(runner._verified) >= set(mod.ESM_ASSETS) | {"MAC_default.ckpt"}

    match = runner.match_product(FIXTURE_GBK, FIXTURE_SMILES)
    expected_score = parse_upstream_map_csv(FIXTURE_MAP_CSV)[0]["match_score"]
    assert match["match_score"] == pytest.approx(expected_score, abs=1.5e-4)  # 4-decimal rounding
    assert match["canonical_smiles"] == canonical_smiles(FIXTURE_SMILES)
    assert "MAP_default.ckpt" in runner._verified


@pytest.mark.integration
@needs_assets
@needs_local_stack
def test_upstream_generate_embedding_gives_the_same_vectors_and_scores_whatever_the_calls() -> None:
    """T112/T132 on the real model: the runner calls upstream's own ``generate_embedding``; ESM-2's
    first-token vectors do not depend on how the proteins are grouped beyond float rounding (measured
    <= 1.9e-6 absolute; bitwise equal when the padded length is the same), so sorting the proteins
    and splitting them into several calls changes neither the vectors, their order nor the scores;
    a protein above the limit is refused before anything runs."""
    import torch
    from data_preparation.esm2_emb_cal import generate_embedding

    runner = BgcMacMapRunner()
    bgc = runner.featurise(FIXTURE_GBK)
    sequences = BgcMacMapRunner.enzyme_sequences(bgc)
    names = BgcMacMapRunner.enzyme_names(bgc)
    region = EsmRegion("fixture", bgc.bgc_number, sequences, names)

    runner.embed_regions([region])
    upstream = runner._cache["fixture"]
    assert runner._esm_batching["fixture"] == EsmBatching(ESM_BATCHING_UPSTREAM, 1)
    # upstream's own function on upstream's own frame (one row per BGC) gives the very same vectors
    direct = generate_embedding(
        runner._bgc_dataframe(bgc)[["BGC_number", "enzyme_list"]].iloc[:1], str(get_checkpoint_paths()["esm2_weights"])
    )
    assert list(direct) == list(upstream) == [bgc.bgc_number]
    assert len(upstream[bgc.bgc_number]) == len(sequences)
    for mine, theirs in zip(upstream[bgc.bgc_number], direct[bgc.bgc_number], strict=True):
        assert torch.equal(mine, theirs)

    runner._cache.clear()
    runner._esm_batching.clear()
    runner.esm_limit_bytes = esm_batch_bytes(3, max(len(s) for s in sequences) + 2)  # forces small batches and calls
    runner.embed_regions([region])
    packed = runner._cache["fixture"]
    assert runner._esm_batching["fixture"].strategy == ESM_BATCHING_LENGTH_SORTED
    assert runner._esm_batching["fixture"].batches > 1
    assert list(packed) == list(upstream) == [bgc.bgc_number]
    for mine, theirs in zip(packed[bgc.bgc_number], upstream[bgc.bgc_number], strict=True):
        assert torch.allclose(mine, theirs, rtol=0, atol=2e-6)

    # The scores: the same through upstream's predictors, as the driver uses them.
    frame = runner._bgc_dataframe(bgc)
    assert np.allclose(
        runner._mac_probabilities(frame, packed), runner._mac_probabilities(frame, upstream), rtol=0, atol=1e-5
    )

    runner._cache.clear()
    runner.esm_limit_bytes = 10_000_000  # 10 MB: not even the shortest protein fits
    runner.embed_regions([region])
    with pytest.raises(EsmMemoryError, match=ESM_MEM_MB_VAR):
        runner.get_bgc_embedding(bgc)


@pytest.mark.integration
@needs_assets
@pytest.mark.skipif(
    os.environ.get("FUNSUITE_TEST_UPSTREAM_CLI") != "1",
    reason="set FUNSUITE_TEST_UPSTREAM_CLI=1 to rerun upstream predict_new.py (about two minutes)",
)
def test_upstream_cli_mode_reproduces_the_fixture_csvs(tmp_path: Path) -> None:
    mac = run_upstream_predict(FIXTURE_GBK, output_dir=tmp_path / "mac")
    assert mac["rows"][0]["probabilities"] == parse_upstream_mac_csv(FIXTURE_MAC_CSV)[0]["probabilities"]
    mapped = run_upstream_predict(FIXTURE_GBK, smiles=FIXTURE_SMILES, output_dir=tmp_path / "map")
    assert mapped["rows"][0]["match_score"] == pytest.approx(
        parse_upstream_map_csv(FIXTURE_MAP_CSV)[0]["match_score"], abs=1e-6
    )


def test_run_upstream_predict_command_and_parsing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "clone"
    (root / "experiment").mkdir(parents=True)
    (root / "experiment" / "predict_new.py").write_text("# upstream\n")
    monkeypatch.setattr(mod, "get_checkpoint_paths", lambda r=None: _paths(root))
    monkeypatch.setattr(mod, "verify_asset_checksums", lambda names=None, root=None: {})
    monkeypatch.setattr(mod, "upstream_clone_commit", lambda root=None: "abc1234")
    calls: list[dict[str, Any]] = []

    def fake_run(cmd, cwd=None, env=None, capture_output=None, text=None, check=None, limit=None):
        calls.append({"cmd": cmd, "cwd": cwd, "env": env, "limit": limit})
        out_dir = Path(cmd[cmd.index("--output") + 1])
        model = "MAP" if "--smiles" in cmd else "MAC"
        src = FIXTURE_MAP_CSV if model == "MAP" else FIXTURE_MAC_CSV
        (out_dir / f"{model}_x_{len(calls)}.csv").write_text(src.read_text())
        shim = Path(env["PYTHONPATH"].split(os.pathsep)[1]) / "sitecustomize.py"
        assert "tensorboard.compat.notf" in shim.read_text()
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    monkeypatch.setattr(mod, "run_process", fake_run)

    monkeypatch.delenv(BGC_MAC_MAP_ENV_VAR, raising=False)
    mac = run_upstream_predict(FIXTURE_GBK, output_dir=tmp_path / "out")
    cmd = calls[-1]["cmd"]
    assert cmd[0] == sys.executable  # inside funsuite-bgc-mac-map (the variable is unset)
    assert cmd[1:3] == ["predict_new.py", "--gbk"] and cmd[cmd.index("--ckpt") + 1] == "MAC_default"
    assert calls[-1]["cwd"] == str(root / "experiment")
    assert calls[-1]["env"]["PYTHONPATH"].split(os.pathsep)[0] == str(root)
    assert (root / "data" / "esm_cache").is_dir()
    assert mac["rows"][0]["top_class"] == "Terpene" and mac["upstream_commit"] == "abc1234"
    # T88: bounded by the bgc_mac_map budget unless the caller passes its own.
    assert calls[-1]["limit"].minutes == TOOL_TIMEOUTS_MIN["bgc_mac_map"]

    mapped = run_upstream_predict(FIXTURE_GBK, smiles=FIXTURE_SMILES, output_dir=tmp_path / "out")
    cmd = calls[-1]["cmd"]
    assert cmd[cmd.index("--ckpt") + 1] == "MAP_default" and cmd[cmd.index("--smiles") + 1] == FIXTURE_SMILES
    assert mapped["rows"][0]["match_score"] == pytest.approx(0.274773)

    run_upstream_predict(FIXTURE_GBK, smiles=["CCO", "CCC"], output_dir=tmp_path / "out")
    assert calls[-1]["cmd"][calls[-1]["cmd"].index("--smiles") + 1].endswith("smiles.pkl")

    # T85: from another environment, the unmodified script runs with funsuite-bgc-mac-map's
    # interpreter, whose bin/ leads PATH; the clone and the shim are its only PYTHONPATH.
    env_bin = tmp_path / "funsuite-bgc-mac-map" / "bin"
    env_bin.mkdir(parents=True)
    monkeypatch.setenv(BGC_MAC_MAP_ENV_VAR, str(env_bin.parent))
    monkeypatch.setenv("PYTHONPATH", "/somewhere/else")
    run_upstream_predict(FIXTURE_GBK, output_dir=tmp_path / "out")
    assert calls[-1]["cmd"][0] == str(env_bin.resolve() / "python")
    assert calls[-1]["env"]["PATH"].split(os.pathsep)[0] == str(env_bin.resolve())
    assert "/somewhere/else" not in calls[-1]["env"]["PYTHONPATH"]

    monkeypatch.setattr(
        mod,
        "run_process",
        lambda *a, **k: subprocess.CompletedProcess(a[0], 1, stdout="", stderr="Traceback\nboom"),
    )
    with pytest.raises(RuntimeError, match="boom"):
        run_upstream_predict(FIXTURE_GBK, output_dir=tmp_path / "out")


def _paths(root: Path) -> dict[str, Path]:
    return {
        "root": root,
        "mac_ckpt": root / ASSET_FILES["MAC_default.ckpt"]["relpath"],
        "map_ckpt": root / ASSET_FILES["MAP_default.ckpt"]["relpath"],
        "esm2_weights": root / ASSET_FILES["esm2_t33_650M_UR50D.pt"]["relpath"],
        "esm2_regression": root / ASSET_FILES["esm2_t33_650M_UR50D-contact-regression.pt"]["relpath"],
        "predict_script": root / "experiment" / "predict_new.py",
        "esm_cache_dir": root / "data" / "esm_cache",
    }


# ---------------------------------------------------------------------------------------------
# Batch driver (T85): one process in funsuite-bgc-mac-map per sample
# ---------------------------------------------------------------------------------------------


class _FakeRunner:
    """Stands in for BgcMacMapRunner inside the driver: records what was loaded and scored."""

    def __init__(self, fail_on: str | None = None, fail_loading: bool = False) -> None:
        self.loaded: list[str] = []
        self.calls: list[tuple[str, str, Any]] = []
        self.fail_on = fail_on
        self.fail_loading = fail_loading
        self.prefetched: tuple[list[str], Any] | None = None
        self.upstream_commit = "d611981"
        self.device = types.SimpleNamespace(type="cpu")

    def verify_esm_assets(self) -> None:
        if self.fail_loading:
            raise RuntimeError("BGC-MAC/BGC-MAP asset verification failed: esm2 md5 mismatch")
        self.loaded.append("esm")

    def prefetch_embeddings(self, gbk_paths: Any, cache_dir: Any = None, report: Any = None) -> None:
        self.loaded.append("embeddings")
        self.prefetched = (list(gbk_paths), cache_dir)
        if report is not None:
            report("ESM-2 650M, upstream generate_embedding call 1/1: 5 protein(s) in 1 batch(es), longest 300 aa")

    def load_mac_ensemble(self) -> None:
        self.loaded.append("mac")

    def load_map_ensemble(self) -> None:
        self.loaded.append("map")

    def predict_class(self, gbk: str, cache_dir: Any = None) -> dict[str, Any]:
        self.calls.append(("mac", gbk, cache_dir))
        if self.fail_on and gbk.endswith(self.fail_on):
            raise TypeError("'NoneType' object is not subscriptable")
        return {"bgc_id": Path(gbk).stem, "top_class": "Terpene", "confidence": 0.891,
                "probabilities": {"Terpene": 0.891}, "method": METHOD_BGC_MAC, "warnings": []}

    def match_products(self, gbk: str, smiles: list[str], cache_dir: Any = None) -> list[dict[str, Any]]:
        self.calls.append(("map", gbk, list(smiles)))
        if self.fail_on and gbk.endswith(self.fail_on):
            raise ValueError("RDKit could not parse SMILES 'bad'")
        return [{"smiles": s, "match_score": 0.2748, "method": METHOD_BGC_MAP, "warnings": []} for s in smiles]


def test_driver_loads_each_model_once_and_answers_every_region(tmp_path: Path) -> None:
    request = {
        "mac": {"0": "/r/a.region001.gbk", "1": "/r/b.region001.gbk"},
        "map": {"7": {"gbk": "/r/a.region001.gbk", "smiles": ["CCO", "CCC"]}},
        "cache_dir": "/cache",
    }
    runner = _FakeRunner(fail_on="b.region001.gbk")
    (tmp_path / "request.json").write_text(json.dumps(request))
    assert driver.main([str(tmp_path / "request.json"), str(tmp_path / "answer.json")], runner=runner) == 0
    answer = json.loads((tmp_path / "answer.json").read_text())

    assert runner.loaded == ["esm", "mac", "map", "embeddings"]  # once, before the first region
    # every region of the request is embedded together (a region asked for twice is listed twice; the runner dedupes)
    assert runner.prefetched == (["/r/a.region001.gbk", "/r/b.region001.gbk", "/r/a.region001.gbk"], "/cache")
    assert runner.calls == [
        ("mac", "/r/a.region001.gbk", "/cache"),
        ("mac", "/r/b.region001.gbk", "/cache"),
        ("map", "/r/a.region001.gbk", ["CCO", "CCC"]),
    ]
    assert answer["mac"]["0"]["result"]["top_class"] == "Terpene"
    assert answer["mac"]["1"] == {"error": "TypeError: 'NoneType' object is not subscriptable"}
    assert [r["match_score"] for r in answer["map"]["7"]["result"]] == [0.2748, 0.2748]
    assert answer["upstream_commit"] == "d611981" and answer["device"] == "cpu"
    assert answer["python"] == sys.executable
    assert not (tmp_path / "answer.json.part").exists()

    # Only what the batch needs is loaded: a MAC-only batch never reads the 1.2 GB MAP ensemble.
    runner = _FakeRunner()
    driver.run_batch({"mac": {"0": "/r/a.gbk"}}, runner=runner)
    assert runner.loaded == ["esm", "mac", "embeddings"]
    runner = _FakeRunner()
    runner.loaded.clear()
    driver.run_batch({"map": {"1": {"gbk": "/r/c.gbk", "smiles": []}}}, runner=runner)  # nothing to score: not embedded
    assert runner.loaded == ["esm", "map", "embeddings"] and runner.prefetched == ([], None)
    runner = _FakeRunner()
    assert driver.run_batch({}, runner=runner) == {
        "mac": {}, "map": {}, "upstream_commit": "d611981", "device": "cpu", "python": sys.executable
    }
    assert runner.loaded == []


def test_driver_fails_the_whole_batch_when_a_model_cannot_be_loaded(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "request.json").write_text(json.dumps({"mac": {"0": "/r/a.gbk"}}))
    runner = _FakeRunner(fail_loading=True)
    assert driver.main([str(tmp_path / "request.json"), str(tmp_path / "answer.json")], runner=runner) == 1
    assert "esm2 md5 mismatch" in capsys.readouterr().err
    assert not (tmp_path / "answer.json").exists() and runner.calls == []
    assert driver.main(["only-one-argument"]) == 2
    assert driver.main([str(tmp_path / "missing.json"), str(tmp_path / "answer.json")]) == 2


def _stand_in_env(tmp_path: Path, script: str) -> Path:
    """A funsuite-bgc-mac-map prefix whose ``bin/python`` runs ``script`` with this interpreter
    (for real, in a subprocess), in place of ``-m funsuite_bgc_np.bgc_mac_map_driver``."""
    prefix = tmp_path / "funsuite-bgc-mac-map"
    (prefix / "bin").mkdir(parents=True)
    fake_driver = tmp_path / "fake_driver.py"
    fake_driver.write_text(script)
    python = prefix / "bin" / "python"
    python.write_text(f'#!/bin/sh\n[ "$1" = "-m" ] && shift 2\nexec "{sys.executable}" "{fake_driver}" "$@"\n')
    python.chmod(0o755)
    return prefix


def test_batch_client_runs_the_env_interpreter_once_for_the_whole_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    script = """
import json, os, sys
request = json.load(open(sys.argv[1]))
print("BGC-MAC 1/2 a.gbk: Terpene", flush=True)
env = {k: os.environ.get(k) for k in ("PATH", "PYTHONPATH", "PYTHONUNBUFFERED", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")}
answer = {"mac": {k: {"result": {"gbk": v, "env": env}} for k, v in request["mac"].items() if k != "1"},
          "map": {k: {"result": [{"smiles": s, "match_score": 0.5} for s in job["smiles"]]}
                  for k, job in request["map"].items()},
          "upstream_commit": "d611981", "request": request}
json.dump(answer, open(sys.argv[2], "w"))
"""
    prefix = _stand_in_env(tmp_path, script)
    monkeypatch.setenv(BGC_MAC_MAP_ENV_VAR, str(prefix))
    monkeypatch.setenv("PYTHONPATH", "/root/env/src")
    caplog.set_level(logging.INFO, logger="funsuite.bgc_mac_map")
    gbk = tmp_path / "a.region001.gbk"
    gbk.write_text("LOCUS a\n")

    answer = run_bgc_mac_map_batch(
        mac_jobs={"0": gbk, "1": gbk}, map_jobs={"x": (gbk, ["CCO"])}, cache_dir=tmp_path / "cache"
    )
    bin_dir = str((prefix / "bin").resolve())
    env = answer["mac"]["0"]["result"]["env"]
    assert env["PATH"].split(os.pathsep)[0] == bin_dir
    assert env["PYTHONPATH"] is None and env["PYTHONUNBUFFERED"] == "1"
    # No thread count given: the job's allocation is every available CPU (T100), in the request
    # the driver reads and in the OpenMP/BLAS pools torch loads with.
    cpus = available_cpus()
    assert answer["request"] == {
        "mac": {"0": str(gbk.resolve()), "1": str(gbk.resolve())},
        "map": {"x": {"gbk": str(gbk.resolve()), "smiles": ["CCO"]}},
        "cache_dir": str((tmp_path / "cache").resolve()),
        "threads": cpus,
    }
    assert env["OMP_NUM_THREADS"] == env["MKL_NUM_THREADS"] == env["OPENBLAS_NUM_THREADS"] == str(cpus)
    assert answer["mac"]["1"] == {"error": "the driver returned no answer for this region"}
    assert answer["map"]["x"]["result"][0]["match_score"] == 0.5
    assert answer["interpreter"] == str(Path(bin_dir) / "python")
    assert any("BGC-MAC 1/2 a.gbk: Terpene" in r.getMessage() for r in caplog.records)

    # An explicit count wins, and it is the job's allocation for the driver and its thread pools
    # (never a library default below it, whatever OMP_NUM_THREADS the caller carried).
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    answer = run_bgc_mac_map_batch(mac_jobs={"0": gbk}, threads=3)
    env = answer["mac"]["0"]["result"]["env"]
    assert answer["request"]["threads"] == 3
    assert env["OMP_NUM_THREADS"] == env["MKL_NUM_THREADS"] == env["OPENBLAS_NUM_THREADS"] == "3"


def test_batch_client_raises_when_the_driver_fails_as_a_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prefix = _stand_in_env(tmp_path, "import sys\nprint('Traceback: md5 mismatch', flush=True)\nsys.exit(1)\n")
    monkeypatch.setenv(BGC_MAC_MAP_ENV_VAR, str(prefix))
    with pytest.raises(BgcMacMapDriverError, match="exited with 1:\nTraceback: md5 mismatch"):
        run_bgc_mac_map_batch(mac_jobs={"0": tmp_path / "a.gbk"})

    prefix2 = _stand_in_env(tmp_path / "silent", "pass\n")
    monkeypatch.setenv(BGC_MAC_MAP_ENV_VAR, str(prefix2))
    with pytest.raises(BgcMacMapDriverError, match="no readable answer"):
        run_bgc_mac_map_batch(mac_jobs={"0": tmp_path / "a.gbk"})

    monkeypatch.setenv(BGC_MAC_MAP_ENV_VAR, str(tmp_path / "nowhere"))
    with pytest.raises(BgcMacMapDriverError, match="no interpreter at") as excinfo:
        run_bgc_mac_map_batch(mac_jobs={"0": tmp_path / "a.gbk"})
    assert "funsuite setup --tools bgc_mac_map" in str(excinfo.value)


def test_cli_bgc_mac_and_bgc_map_score_through_one_driver_run(tmp_path: Path) -> None:
    """``funsuite bgc-mac`` / ``bgc-map`` hand every file to the driver; an upstream error fails."""
    from funsuite_bgc_np import cli

    regions = tmp_path / "regions"
    regions.mkdir()
    for name in ("a.region001.gbk", "b.region001.gbk"):
        (regions / name).write_text("LOCUS x\n")
    result = {"bgc_id": "a.region001", "top_class": "Terpene", "confidence": 0.891,
              "probabilities": {"Terpene": 0.891}, "gbk_file": "a", "method": METHOD_BGC_MAC, "warnings": []}
    batch = MagicMock(return_value={"mac": {"0": {"result": result}, "1": {"result": result}}, "map": {}})
    with patch.object(cli, "ensure_tool_ready"), patch.object(cli, "run_bgc_mac_map_batch", batch):
        assert cli.main(["bgc-mac", str(regions), "-o", str(tmp_path / "mac.json"),
                         "--log-dir", str(tmp_path / "logs1")]) in (0, None)
        batch.assert_called_once()
        assert [p.name for p in batch.call_args.kwargs["mac_jobs"].values()] == [
            "a.region001.gbk", "b.region001.gbk"
        ]
        assert len(json.loads((tmp_path / "mac.json").read_text())) == 2

        batch.return_value = {"mac": {"0": {"result": result}, "1": {"error": "TypeError: boom"}}, "map": {}}
        with pytest.raises(RuntimeError, match="upstream BGC-MAC failed on b.region001.gbk: TypeError: boom"):
            cli.main(["bgc-mac", str(regions), "--log-dir", str(tmp_path / "logs2")])

        batch.reset_mock()
        batch.return_value = {"mac": {}, "map": {"0": {"result": [
            {"bgc_id": "a.region001", "smiles": "CCO", "match_score": 0.5, "gbk_file": "a",
             "method": METHOD_BGC_MAP, "warnings": []}]}}}
        gbk = regions / "a.region001.gbk"
        assert cli.main(["bgc-map", str(gbk), "--smiles", "CCO", "-o", str(tmp_path / "map.tsv"),
                         "--log-dir", str(tmp_path / "logs3")]) in (0, None)
        assert batch.call_args.kwargs["map_jobs"] == {"0": (gbk.resolve(), ["CCO"])}
        assert "0.5000" in (tmp_path / "map.tsv").read_text()

        batch.return_value = {"mac": {}, "map": {"0": {"error": "ValueError: RDKit could not parse"}}}
        with pytest.raises(RuntimeError, match="upstream BGC-MAP failed on a.region001.gbk"):
            cli.main(["bgc-map", str(gbk), "--smiles", "bad", "--log-dir", str(tmp_path / "logs4")])


@pytest.mark.integration
@needs_assets
def test_driver_equals_upstream_predict_new_csvs() -> None:
    """The batch driver, run with FUNSUITE_BGC_MAC_MAP_ENV's interpreter (else this one), gives
    the numbers ``experiment/predict_new.py`` wrote for the fixture."""
    answer = run_bgc_mac_map_batch(
        mac_jobs={"mac": FIXTURE_GBK}, map_jobs={"map": (FIXTURE_GBK, [FIXTURE_SMILES])}
    )
    mac = answer["mac"]["mac"]["result"]
    assert mac["warnings"] == [] and mac["method"] == METHOD_BGC_MAC and mac["top_class"] == "Terpene"
    expected = parse_upstream_mac_csv(FIXTURE_MAC_CSV)[0]["probabilities"]
    assert {k: round(v, 2) for k, v in mac["probabilities"].items()} == expected
    (match,) = answer["map"]["map"]["result"]
    expected_score = parse_upstream_map_csv(FIXTURE_MAP_CSV)[0]["match_score"]
    assert match["match_score"] == pytest.approx(expected_score, abs=1.5e-4)  # 4-decimal rounding
    assert match["method"] == METHOD_BGC_MAP and answer["upstream_commit"]


# ---------------------------------------------------------------------------------------------
# Chemical Structure and Chemical Classification record every miss as a warning; nothing is skipped at debug level
# ---------------------------------------------------------------------------------------------

READY = {"ready": True, "errors": [], "packages": {}, "assets": {}}


def test_chemical_classification_scores_the_whole_sample_in_one_driver_run_and_records_every_miss(tmp_path: Path) -> None:
    from funsuite_bgc_np.chemical_classification import ChemicalClassifier

    sample_dir = tmp_path / "sample"
    (sample_dir / "chemical_structure").mkdir(parents=True)
    (sample_dir / "antismash").mkdir()
    for n in (1, 3, 4):
        (sample_dir / "antismash" / f"scaffold.BGC_00{n}.region001.gbk").write_text("LOCUS x\n")
    payload = {
        "predictions": [
            {"bgc_id": f"BGC_00{n}", "consensus_class": "Terpene", "predicted_monomer_sequence": []}
            for n in (1, 2, 3, 4)
        ]
    }
    (sample_dir / "chemical_structure" / "chemical_structure.json").write_text(json.dumps(payload))
    classifier = ChemicalClassifier()

    not_ready = {"ready": False, "errors": ["MAC_default.ckpt missing"], "packages": {}, "assets": {}}
    batch = MagicMock()
    with (
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=not_ready),
        patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", batch),
    ):
        report = classifier.process_sample(sample_dir, bgc_mac=True, skip_npclassifier=True, skip_classyfire=True)
    warnings = report.metadata["bgc_mac_warnings"]
    assert len(warnings) == 1 and "BGC-MAC not run" in warnings[0]["message"]
    assert warnings[0]["bgc_id"] is None and warnings[0]["stage"] == "bgc-mac"
    assert report.metadata["bgc_mac_method"] == METHOD_BGC_MAC
    assert report.metadata["bgc_mac_classified"] == 0
    batch.assert_not_called()
    for record in report.classifications:
        assert record.bgc_mac_prediction is None
        assert record.metadata["provenance"]["bgc_mac"] == METHOD_NOT_COMPUTED

    terpene = {
        "top_class": "Terpene",
        "confidence": 0.89,
        "probabilities": {c: 0.0 for c in BIOSYNTHETIC_CLASSES} | {"Terpene": 0.89},
        "method": METHOD_BGC_MAC,
        "warnings": [],
    }
    batch.return_value = {
        "mac": {
            "0": {"result": terpene},
            "2": {"error": "TypeError: 'NoneType' object is not subscriptable"},
            "3": {"result": {"top_class": None, "warnings": ["no CDS translation to embed"],
                             "method": METHOD_BGC_MAC}},
        },
        "map": {},
    }
    with (
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=READY),
        patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", batch),
    ):
        report = classifier.process_sample(sample_dir, bgc_mac=True, skip_npclassifier=True, skip_classyfire=True)
    batch.assert_called_once()  # one driver run for the whole sample
    mac_jobs = batch.call_args.kwargs["mac_jobs"]
    assert {k: v.name for k, v in mac_jobs.items()} == {
        "0": "scaffold.BGC_001.region001.gbk",
        "2": "scaffold.BGC_003.region001.gbk",
        "3": "scaffold.BGC_004.region001.gbk",
    }
    by_id = {w["bgc_id"]: w["message"] for w in report.metadata["bgc_mac_warnings"]}
    # No BGC Mining report here: only files named after a BGC are used, never a scaffold's region
    # (the coordinate lookup of a multi-region scaffold is in tests/test_chemical_classification.py, T102).
    assert by_id["BGC_002"].startswith(
        "no region GenBank file: no consolidated record (consolidated/fungi_bgc_consolidated.json not found)"
    )
    assert by_id["BGC_003"] == (
        "upstream BGC-MAC failed on scaffold.BGC_003.region001.gbk: TypeError: 'NoneType' object "
        "is not subscriptable"
    )
    assert by_id["BGC_004"] == "no CDS translation to embed"
    scored = {c.bgc_id: c for c in report.classifications}
    assert scored["BGC_001"].bgc_mac_prediction == "Terpene"
    assert scored["BGC_001"].bgc_mac_probabilities["Terpene"] == 0.89
    assert scored["BGC_001"].metadata["provenance"]["bgc_mac"] == METHOD_BGC_MAC
    for bgc_id in ("BGC_002", "BGC_003", "BGC_004"):
        assert scored[bgc_id].bgc_mac_prediction is None
        assert scored[bgc_id].metadata["provenance"]["bgc_mac"] == METHOD_NOT_COMPUTED
    assert report.metadata["bgc_mac_classified"] == 1

    batch.reset_mock()
    batch.side_effect = BgcMacMapDriverError("python -m funsuite_bgc_np.bgc_mac_map_driver exited with 1")
    with (
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=READY),
        patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", batch),
    ):
        report = classifier.process_sample(sample_dir, bgc_mac=True, skip_npclassifier=True, skip_classyfire=True)
    driver_failures = [w for w in report.metadata["bgc_mac_warnings"] if w["bgc_id"] is None]
    assert len(driver_failures) == 1 and "BGC-MAC driver failed" in driver_failures[0]["message"]
    assert report.metadata["bgc_mac_classified"] == 0

    batch.reset_mock()
    # BGC-MAC is opt-in (decision 55, T455): a run that does not ask for it never reaches the driver.
    report = classifier.process_sample(
        sample_dir, skip_npclassifier=True, skip_classyfire=True
    )
    assert report.metadata["bgc_mac"] == "not_requested"
    assert report.metadata["bgc_mac_method"] == METHOD_NOT_COMPUTED
    assert report.metadata["bgc_mac_skipped"] is True and report.metadata["bgc_mac_warnings"] == []
    batch.assert_not_called()


def test_chemical_classification_records_the_bgcs_whose_esm_batches_were_sorted_by_length(tmp_path: Path) -> None:
    """T112: the record says when the driver bounded the memory by repacking ESM-2's batches."""
    from funsuite_bgc_np.chemical_classification import ChemicalClassifier

    sample_dir = tmp_path / "sample"
    (sample_dir / "chemical_structure").mkdir(parents=True)
    (sample_dir / "antismash").mkdir()
    for n in (1, 2):
        (sample_dir / "antismash" / f"scaffold.BGC_00{n}.region001.gbk").write_text("LOCUS x\n")
    payload = {
        "predictions": [
            {"bgc_id": f"BGC_00{n}", "consensus_class": "Terpene", "predicted_monomer_sequence": []}
            for n in (1, 2)
        ]
    }
    (sample_dir / "chemical_structure" / "chemical_structure.json").write_text(json.dumps(payload))
    base = {"top_class": "Terpene", "confidence": 0.89, "probabilities": {"Terpene": 0.89},
            "method": METHOD_BGC_MAC, "warnings": []}
    batch = MagicMock(return_value={
        "mac": {
            "0": {"result": {**base, "esm_batching": ESM_BATCHING_LENGTH_SORTED, "esm_batches": 2}},
            "1": {"result": {**base, "esm_batching": ESM_BATCHING_UPSTREAM, "esm_batches": 1}},
        },
        "map": {},
    })
    with (
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=READY),
        patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", batch),
    ):
        report = ChemicalClassifier().process_sample(sample_dir, bgc_mac=True, skip_npclassifier=True, skip_classyfire=True)
    by_id = {c.bgc_id: c for c in report.classifications}
    assert by_id["BGC_001"].metadata["bgc_mac_esm_batching"] == ESM_BATCHING_LENGTH_SORTED
    assert "bgc_mac_esm_batching" not in by_id["BGC_002"].metadata  # upstream's batches: nothing to say
    assert by_id["BGC_001"].bgc_mac_prediction == by_id["BGC_002"].bgc_mac_prediction == "Terpene"


def test_chemical_structure_records_the_bgcs_whose_esm_batches_were_sorted_by_length(tmp_path: Path) -> None:
    from funsuite_bgc_np.chemical_structure import ChemicalStructurePredictor

    predictor = ChemicalStructurePredictor()
    gbk = tmp_path / "region001.gbk"
    gbk.write_text("LOCUS x\n")
    bgcs = [types.SimpleNamespace(consolidated_id=f"BGC_00{n}_scaffold_1") for n in (1, 2)]
    preds = [_queued_prediction(b.consolidated_id) for b in bgcs]
    batch = MagicMock(return_value={
        "map": {
            "0": {"result": [{"match_score": 0.3, "warnings": [], "method": METHOD_BGC_MAP,
                              "esm_batching": ESM_BATCHING_LENGTH_SORTED}]},
            "1": {"result": [{"match_score": 0.4, "warnings": [], "method": METHOD_BGC_MAP,
                              "esm_batching": ESM_BATCHING_UPSTREAM}]},
        },
        "mac": {},
    })
    with (
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=READY),
        patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", batch),
    ):
        for pred, bgc in zip(preds, bgcs, strict=True):
            predictor._queue_bgc_map(pred, bgc, "CCO", gbk, skip=False)
        assert predictor.score_pending_bgc_map() == 2
    assert preds[0].metadata["bgc_map_esm_batching"] == ESM_BATCHING_LENGTH_SORTED
    assert "bgc_map_esm_batching" not in preds[1].metadata
    assert [p.bgc_map_match_score for p in preds] == [0.3, 0.4]


def test_driver_says_which_regions_had_their_esm_batches_sorted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    class _Sorting(_FakeRunner):
        esm_limit_bytes = 8 * GB

        def predict_class(self, gbk: str, cache_dir: Any = None) -> dict[str, Any]:
            result = super().predict_class(gbk, cache_dir)
            return {**result, "esm_batching": ESM_BATCHING_LENGTH_SORTED, "esm_batches": 2}

    answer = driver.run_batch({"mac": {"0": "/r/a.gbk"}, "map": {"1": {"gbk": "/r/b.gbk", "smiles": ["CCO"]}}}, runner=_Sorting())
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("ESM-2 working set per batch on the CPU: at most 8.0 GB") and ESM_MEM_MB_VAR in lines[0]
    assert lines[1].startswith("ESM-2 650M, upstream generate_embedding call 1/1")  # the runner's progress line
    assert lines[2] == "BGC-MAC 1/1 a.gbk: Terpene [ESM-2 proteins sorted by length for the memory limit: 2 batch(es)]"
    assert lines[3] == "BGC-MAP 1/1 b.gbk: 0.2748"  # upstream's batches: no suffix
    assert answer["mac"]["0"]["result"]["esm_batching"] == ESM_BATCHING_LENGTH_SORTED


def _queued_prediction(bgc_id: str) -> Any:
    from funsuite_bgc_np.consolidation.models import TierAStructurePrediction

    return TierAStructurePrediction(
        bgc_id=bgc_id,
        consensus_class="NRPS",
        tractability_tier="Tier A",
        status="eligible",
        a_domains=[],
        predicted_monomer_sequence=[],
        metadata={"bgc_map_match_score": None, "bgc_map_method": METHOD_NOT_COMPUTED},
    )


def test_chemical_structure_scores_every_queued_bgc_in_one_driver_run_and_records_every_miss(tmp_path: Path) -> None:
    from funsuite_bgc_np.chemical_structure import ChemicalStructurePredictor

    predictor = ChemicalStructurePredictor()
    gbk = tmp_path / "region001.gbk"
    gbk.write_text("LOCUS x\n")
    bgcs = [types.SimpleNamespace(consolidated_id=f"BGC_00{n}_scaffold_1") for n in (1, 2, 3, 4, 5)]
    preds = [_queued_prediction(b.consolidated_id) for b in bgcs]

    # Nothing is queued for a skip or a missing SMILES; a missing region is a warning.
    predictor._queue_bgc_map(preds[0], bgcs[0], "CCO", gbk, skip=True)
    predictor._queue_bgc_map(preds[0], bgcs[0], None, gbk, skip=False)
    assert predictor._pending_map == [] and predictor.bgc_map_warnings == []
    predictor._queue_bgc_map(preds[0], bgcs[0], "CCO", None, skip=False)
    assert "no region GenBank file" in predictor.bgc_map_warnings[-1]["message"]
    assert predictor._pending_map == []

    not_ready = {"ready": False, "errors": ["MAP_default.ckpt missing"], "packages": {}, "assets": {}}
    batch = MagicMock()
    with (
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=not_ready),
        patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", batch),
    ):
        predictor._queue_bgc_map(preds[0], bgcs[0], "CCO", gbk, skip=False)
        assert predictor.score_pending_bgc_map() == 0
        predictor._queue_bgc_map(preds[1], bgcs[1], "CCO", gbk, skip=False)
        assert predictor.score_pending_bgc_map() == 0
    not_run = [w for w in predictor.bgc_map_warnings if "BGC-MAP not run" in w["message"]]
    assert len(not_run) == 1 and not_run[0]["bgc_id"] is None  # recorded once, not per BGC
    batch.assert_not_called()
    assert preds[0].bgc_map_match_score is None

    predictor.bgc_map_warnings, predictor._map_unavailable = [], False
    batch.return_value = {
        "map": {
            "0": {"error": "ValueError: RDKit could not parse SMILES 'bad'"},
            "1": {"result": [{"match_score": None, "warnings": ["no CDS translation to embed"],
                              "method": METHOD_BGC_MAP}]},
            "2": {"result": [{"match_score": 0.2748, "warnings": [], "method": METHOD_BGC_MAP}]},
        },
        "mac": {},
    }
    with (
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=READY),
        patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", batch),
    ):
        for pred, bgc, smiles in zip(preds[2:], bgcs[2:], ("bad", "CCO", "CC1=CCC2CC1C2(C)C"), strict=True):
            predictor._queue_bgc_map(pred, bgc, smiles, gbk, skip=False)
        assert predictor.score_pending_bgc_map() == 1
        assert predictor.score_pending_bgc_map() == 0  # the queue is empty: no second run
    batch.assert_called_once()
    assert batch.call_args.kwargs["map_jobs"] == {
        "0": (gbk, ["bad"]), "1": (gbk, ["CCO"]), "2": (gbk, ["CC1=CCC2CC1C2(C)C"])
    }
    messages = {w["bgc_id"]: w["message"] for w in predictor.bgc_map_warnings}
    assert messages["BGC_003_scaffold_1"] == (
        "upstream BGC-MAP failed on region001.gbk: ValueError: RDKit could not parse SMILES 'bad'"
    )
    assert messages["BGC_004_scaffold_1"] == "no CDS translation to embed"
    assert preds[2].bgc_map_match_score is None and preds[3].bgc_map_match_score is None
    assert preds[2].metadata["bgc_map_method"] == METHOD_NOT_COMPUTED
    assert preds[4].bgc_map_match_score == 0.2748
    assert preds[4].metadata["bgc_map_match_score"] == 0.2748
    assert preds[4].metadata["bgc_map_method"] == METHOD_BGC_MAP

    batch.reset_mock()
    batch.side_effect = BgcMacMapDriverError("exited with 1")
    with (
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value=READY),
        patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", batch),
    ):
        predictor._queue_bgc_map(preds[0], bgcs[0], "CCO", gbk, skip=False)
        assert predictor.score_pending_bgc_map() == 0
    assert predictor.bgc_map_warnings[-1] == {
        "stage": "bgc-map", "bgc_id": None, "message": "BGC-MAP driver failed: exited with 1"
    }


# ---------------------------------------------------------------------------------------------
# Workflow adapter
# ---------------------------------------------------------------------------------------------


def test_workflow_adapter_builds_funsuite_commands(tmp_path: Path) -> None:
    scripts_dir = REPO_ROOT / "workflow" / "scripts"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    from adapters.bgc_mac_map import BgcMacMapAdapter
    from factory import ToolAdapterFactory

    adapter = ToolAdapterFactory.get_adapter("bgc_mac_map")
    assert isinstance(adapter, BgcMacMapAdapter) and adapter.name == "bgc_mac_map"
    captured: list[list[str]] = []
    adapter._execute_command = lambda cmd, log_file=None, env=None, cwd=None: captured.append(cmd)  # type: ignore[method-assign]

    out = adapter.run(tmp_path / "region001.gbk", tmp_path / "out")
    assert out == tmp_path / "out" / "bgc_mac_predictions.json"
    assert captured[-1][:3] == ["funsuite", "bgc-mac", str(tmp_path / "region001.gbk")]

    out = adapter.run(
        tmp_path / "region001.gbk",
        tmp_path / "out",
        config={"mode": "map", "smiles": "CCO", "upstream_cli": True, "cache_dir": tmp_path / "c"},
        log_file=tmp_path / "logs" / "map.log",
    )
    cmd = captured[-1]
    assert out == tmp_path / "out" / "bgc_map_scores.json"
    assert cmd[:2] == ["funsuite", "bgc-map"] and cmd[cmd.index("--smiles") + 1] == "CCO"
    assert "--upstream-cli" in cmd and cmd[cmd.index("--log-dir") + 1] == str(tmp_path / "logs")

    with pytest.raises(ValueError, match="needs 'smiles'"):
        adapter.run(tmp_path / "region001.gbk", tmp_path / "out", config={"mode": "map"})
    with pytest.raises(ValueError, match="mode must be"):
        adapter.run(tmp_path / "region001.gbk", tmp_path / "out", config={"mode": "rank"})
