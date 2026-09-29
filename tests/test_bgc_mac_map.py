"""Tests for the BGC-MAC / BGC-MAP integration (T43: upstream featurisation, strict loading;
T85: the dedicated environment and its batch driver).

Two layers:

* Unit tests that need neither the upstream clone, the weights nor torch (paths, pre-flight in
  the interpreter of ``FUNSUITE_BGC_MAC_MAP_ENV``, md5 gate, bootstrap, upstream CSV parsing,
  SMILES canonicalisation, the batch driver and its client, warning bookkeeping in Steps 2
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
    BIOSYNTHETIC_CLASSES,
    DRIVER_PACKAGES,
    METHOD_BGC_MAC,
    METHOD_BGC_MAP,
    UPSTREAM_MAC_COLUMNS,
    UPSTREAM_TO_FUNSUITE_CLASS,
    BgcMacMapDriverError,
    BgcMacMapRunner,
    bootstrap_bgc_annotation,
    canonical_smiles,
    check_bgc_annotation_assets,
    get_checkpoint_paths,
    parse_upstream_mac_csv,
    parse_upstream_map_csv,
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

ASSETS_READY = check_bgc_annotation_assets()["ready"]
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


def _bare_runner(tmp_path: Path) -> BgcMacMapRunner:
    """A runner without the clone (nor torch): only the attributes the scoring methods read."""
    runner = BgcMacMapRunner.__new__(BgcMacMapRunner)
    runner.root = tmp_path
    runner.device = types.SimpleNamespace(type="cpu")
    runner.upstream_commit = None
    runner._cache = {}
    runner._verified = set()
    runner._esm_model = runner._esm_alphabet = None
    runner._mac_models = runner._map_models = None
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
        return [types.SimpleNamespace(aa_sequence=s) for s in self._seqs]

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


def test_check_assets_reports_every_missing_piece(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "bgc_annotation_root", lambda: tmp_path)
    _all_packages(monkeypatch, present=False)
    status = check_bgc_annotation_assets()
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
    status = check_bgc_annotation_assets()  # no interpreter there yet: strict, never this one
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
    status = check_bgc_annotation_assets()
    assert probed == [(prefix / "bin" / "python", DRIVER_PACKAGES)]
    assert status["packages"]["torch"] is False and status["packages"]["rdkit"] is True
    error = next(e for e in status["errors"] if "Python packages are missing" in e)
    assert f"missing for {prefix / 'bin' / 'python'}): torch." in error
    assert f"{BGC_MAC_MAP_ENV_VAR} names {prefix / 'bin'}" in error


def test_check_assets_gate_is_the_published_size(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "bgc_annotation_root", lambda: tmp_path)
    _all_packages(monkeypatch)
    contents = _tiny_assets(monkeypatch)
    for rel in mod.UPSTREAM_REQUIRED_FILES:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("# upstream\n")
    for name, spec in mod.ASSET_FILES.items():
        path = tmp_path / spec["relpath"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents[name] + b"x")  # one byte too long
    status = check_bgc_annotation_assets()
    assert status["ready"] is False
    assert status["assets"]["upstream_clone"] is True
    assert status["assets"]["mac_default_ckpt"] is False

    for name, spec in mod.ASSET_FILES.items():
        (tmp_path / spec["relpath"]).write_bytes(contents[name])
    status = check_bgc_annotation_assets(verify_checksums=True)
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


def test_bootstrap_downloads_links_esm_and_verifies_md5(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    contents = _tiny_assets(monkeypatch)
    root, hub = tmp_path / "clone", tmp_path / "hub"
    (root / "experiment").mkdir(parents=True)
    (root / "experiment" / "predict_new.py").write_text("# upstream\n")  # no git clone needed
    fetched: list[str] = []

    def fake_download(url: str, dest: Path, reporter: Any = None) -> None:
        fetched.append(url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(contents[dest.name])

    monkeypatch.setattr(mod, "_download", fake_download)
    reporter = MagicMock()
    assert bootstrap_bgc_annotation(target_dir=root, reporter=reporter, hub_dir=hub) is True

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
    bootstrap_bgc_annotation(target_dir=root, reporter=None, hub_dir=hub)
    assert fetched == []

    # A download whose md5 does not match the record fails the setup and is removed.
    def bad_download(url: str, dest: Path, reporter: Any = None) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"x" * len(contents[dest.name]))  # right size, wrong bytes

    (root / "ckpt/BGC_MAC/MAC_default/MAC_default.ckpt").unlink()
    monkeypatch.setattr(mod, "_download", bad_download)
    with pytest.raises(RuntimeError, match="md5"):
        bootstrap_bgc_annotation(target_dir=root, reporter=None, hub_dir=hub)
    assert not (root / "ckpt/BGC_MAC/MAC_default/MAC_default.ckpt").exists()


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


@pytest.mark.integration
@needs_clone
@needs_local_stack
def test_upstream_featurisation_domains_replace_their_parent_cds(tmp_path: Path) -> None:
    """``Bgc.get_enzyme_list``: a CDS with aSDomains contributes its domains, others their CDS."""
    runner = BgcMacMapRunner(device="cpu")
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
    runner = BgcMacMapRunner(device="cpu")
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
        self.upstream_commit = "d611981"
        self.device = types.SimpleNamespace(type="cpu")

    def load_esm_model(self) -> None:
        if self.fail_loading:
            raise RuntimeError("BGC-MAC/BGC-MAP asset verification failed: esm2 md5 mismatch")
        self.loaded.append("esm")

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

    assert runner.loaded == ["esm", "mac", "map"]  # once, before the first region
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
    assert runner.loaded == ["esm", "mac"]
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
# Steps 2 and 3 record every miss as a warning; nothing is skipped at debug level
# ---------------------------------------------------------------------------------------------

READY = {"ready": True, "errors": [], "packages": {}, "assets": {}}


def test_step3_scores_the_whole_sample_in_one_driver_run_and_records_every_miss(tmp_path: Path) -> None:
    from funsuite_bgc_np.step3_chemical_classifier import Step3ChemicalClassifier

    sample_dir = tmp_path / "sample"
    (sample_dir / "structures").mkdir(parents=True)
    (sample_dir / "antismash").mkdir()
    for n in (1, 3, 4):
        (sample_dir / "antismash" / f"scaffold.BGC_00{n}.region001.gbk").write_text("LOCUS x\n")
    payload = {
        "predictions": [
            {"bgc_id": f"BGC_00{n}", "consensus_class": "Terpene", "predicted_monomer_sequence": []}
            for n in (1, 2, 3, 4)
        ]
    }
    (sample_dir / "structures" / "step2_predictions.json").write_text(json.dumps(payload))
    classifier = Step3ChemicalClassifier()

    not_ready = {"ready": False, "errors": ["MAC_default.ckpt missing"], "packages": {}, "assets": {}}
    batch = MagicMock()
    with (
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_annotation_assets", return_value=not_ready),
        patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", batch),
    ):
        report = classifier.process_sample(sample_dir, skip_npclassifier=True, skip_classyfire=True)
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
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_annotation_assets", return_value=READY),
        patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", batch),
    ):
        report = classifier.process_sample(sample_dir, skip_npclassifier=True, skip_classyfire=True)
    batch.assert_called_once()  # one driver run for the whole sample
    mac_jobs = batch.call_args.kwargs["mac_jobs"]
    assert {k: v.name for k, v in mac_jobs.items()} == {
        "0": "scaffold.BGC_001.region001.gbk",
        "2": "scaffold.BGC_003.region001.gbk",
        "3": "scaffold.BGC_004.region001.gbk",
    }
    by_id = {w["bgc_id"]: w["message"] for w in report.metadata["bgc_mac_warnings"]}
    # No Step 1 report here: only files named after a BGC are used, never a scaffold's region
    # (the coordinate lookup of a multi-region scaffold is in tests/test_step3.py, T102).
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
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_annotation_assets", return_value=READY),
        patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", batch),
    ):
        report = classifier.process_sample(sample_dir, skip_npclassifier=True, skip_classyfire=True)
    driver_failures = [w for w in report.metadata["bgc_mac_warnings"] if w["bgc_id"] is None]
    assert len(driver_failures) == 1 and "BGC-MAC driver failed" in driver_failures[0]["message"]
    assert report.metadata["bgc_mac_classified"] == 0

    batch.reset_mock()
    report = classifier.process_sample(
        sample_dir, skip_bgc_mac=True, skip_npclassifier=True, skip_classyfire=True
    )
    assert report.metadata["bgc_mac_method"] == METHOD_NOT_COMPUTED
    assert report.metadata["bgc_mac_skipped"] is True and report.metadata["bgc_mac_warnings"] == []
    batch.assert_not_called()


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


def test_step2_scores_every_queued_bgc_in_one_driver_run_and_records_every_miss(tmp_path: Path) -> None:
    from funsuite_bgc_np.step2_structure_predictor import Step2StructurePredictor

    predictor = Step2StructurePredictor()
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
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_annotation_assets", return_value=not_ready),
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
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_annotation_assets", return_value=READY),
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
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_annotation_assets", return_value=READY),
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
