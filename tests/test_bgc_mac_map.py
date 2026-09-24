"""Tests for the BGC-MAC / BGC-MAP integration (T43: upstream featurisation, strict loading).

Two layers:

* Unit tests that need neither the upstream clone nor the weights (paths, pre-flight, md5
  gate, bootstrap, upstream CSV parsing, SMILES canonicalisation, warning bookkeeping in
  Steps 2 and 3, the workflow adapter, the subprocess command).
* Ground-truth tests, skipped unless ``funsuite setup`` installed the assets on this host,
  that run the in-process runner on ``tests/fixtures/bgc_mac/KV441386.1.region001.gbk`` and
  require its numbers to equal the CSVs upstream's ``experiment/predict_new.py`` wrote for the
  same file (``tests/fixtures/bgc_mac/README.md``).
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import types
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import torch
from Bio import SeqIO

from funsuite_bgc_np import bgc_mac_map as mod
from funsuite_bgc_np.bgc_mac_map import (
    ASSET_FILES,
    BIOSYNTHETIC_CLASSES,
    METHOD_BGC_MAC,
    METHOD_BGC_MAP,
    UPSTREAM_MAC_COLUMNS,
    UPSTREAM_TO_FUNSUITE_CLASS,
    BgcMacMapRunner,
    bootstrap_bgc_annotation,
    canonical_smiles,
    check_bgc_annotation_assets,
    get_checkpoint_paths,
    parse_upstream_mac_csv,
    parse_upstream_map_csv,
    run_upstream_predict,
    verify_asset_checksums,
)
from funsuite_bgc_np.consolidation.models import METHOD_NOT_COMPUTED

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
RDKIT_PRESENT = mod.importlib.util.find_spec("rdkit") is not None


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


def _bare_runner(tmp_path: Path) -> BgcMacMapRunner:
    """A runner without the clone: only the attributes the scoring methods read."""
    runner = BgcMacMapRunner.__new__(BgcMacMapRunner)
    runner.root = tmp_path
    runner.device = torch.device("cpu")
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
    status = check_bgc_annotation_assets()
    assert status["tool"] == status["name"] == "bgc_mac_map"
    assert status["ready"] is False
    assert status["assets"]["upstream_clone"] is False
    for key in ("mac_default_ckpt", "map_default_ckpt", "esm2_650M_weights", "esm2_650M_contact_regression"):
        assert status["assets"][key] is False
    assert all("funsuite setup" in e for e in status["errors"] if "Missing Python package" not in e)
    assert "rdkit" in status["packages"] and "gradnorm-pytorch" in status["packages"]


def test_check_assets_gate_is_the_published_size(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "bgc_annotation_root", lambda: tmp_path)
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
    assert [e for e in status["errors"] if "Missing Python package" not in e] == []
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


@pytest.mark.skipif(not RDKIT_PRESENT, reason="rdkit not installed (bgcmac extra)")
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
    embedding = {"cluster01": [torch.zeros(1280) for _ in seqs]}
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

    def fake_run(cmd, cwd=None, env=None, capture_output=None, text=None, timeout=None, check=None):
        calls.append({"cmd": cmd, "cwd": cwd, "env": env})
        out_dir = Path(cmd[cmd.index("--output") + 1])
        model = "MAP" if "--smiles" in cmd else "MAC"
        src = FIXTURE_MAP_CSV if model == "MAP" else FIXTURE_MAC_CSV
        (out_dir / f"{model}_x_{len(calls)}.csv").write_text(src.read_text())
        shim = Path(env["PYTHONPATH"].split(os.pathsep)[1]) / "sitecustomize.py"
        assert "tensorboard.compat.notf" in shim.read_text()
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    monkeypatch.setattr(mod.subprocess, "run", fake_run)

    mac = run_upstream_predict(FIXTURE_GBK, output_dir=tmp_path / "out")
    cmd = calls[-1]["cmd"]
    assert cmd[1:3] == ["predict_new.py", "--gbk"] and cmd[cmd.index("--ckpt") + 1] == "MAC_default"
    assert calls[-1]["cwd"] == str(root / "experiment")
    assert calls[-1]["env"]["PYTHONPATH"].split(os.pathsep)[0] == str(root)
    assert (root / "data" / "esm_cache").is_dir()
    assert mac["rows"][0]["top_class"] == "Terpene" and mac["upstream_commit"] == "abc1234"

    mapped = run_upstream_predict(FIXTURE_GBK, smiles=FIXTURE_SMILES, output_dir=tmp_path / "out")
    cmd = calls[-1]["cmd"]
    assert cmd[cmd.index("--ckpt") + 1] == "MAP_default" and cmd[cmd.index("--smiles") + 1] == FIXTURE_SMILES
    assert mapped["rows"][0]["match_score"] == pytest.approx(0.274773)

    run_upstream_predict(FIXTURE_GBK, smiles=["CCO", "CCC"], output_dir=tmp_path / "out")
    assert calls[-1]["cmd"][calls[-1]["cmd"].index("--smiles") + 1].endswith("smiles.pkl")

    monkeypatch.setattr(
        mod.subprocess,
        "run",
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
# Steps 2 and 3 record every miss as a warning; nothing is skipped at debug level
# ---------------------------------------------------------------------------------------------


def test_step3_records_bgc_mac_warnings_and_not_computed(tmp_path: Path) -> None:
    import json

    from funsuite_bgc_np.step3_chemical_classifier import Step3ChemicalClassifier

    sample_dir = tmp_path / "sample"
    (sample_dir / "structures").mkdir(parents=True)
    (sample_dir / "antismash").mkdir()
    (sample_dir / "antismash" / "scaffold.BGC_001.region001.gbk").write_text("LOCUS x\n")
    payload = {
        "predictions": [
            {"bgc_id": "BGC_001", "consensus_class": "Terpene", "predicted_monomer_sequence": []},
            {"bgc_id": "BGC_002", "consensus_class": "NRPS", "predicted_monomer_sequence": []},
        ]
    }
    (sample_dir / "structures" / "step2_predictions.json").write_text(json.dumps(payload))
    classifier = Step3ChemicalClassifier()

    not_ready = {"ready": False, "errors": ["MAC_default.ckpt missing"], "packages": {}, "assets": {}}
    with patch("funsuite_bgc_np.bgc_mac_map.check_bgc_annotation_assets", return_value=not_ready):
        report = classifier.process_sample(sample_dir)
    warnings = report.metadata["bgc_mac_warnings"]
    assert len(warnings) == 1 and "BGC-MAC not run" in warnings[0]["message"]
    assert warnings[0]["bgc_id"] is None and warnings[0]["stage"] == "bgc-mac"
    assert report.metadata["bgc_mac_method"] == METHOD_BGC_MAC
    assert report.metadata["bgc_mac_classified"] == 0
    for record in report.classifications:
        assert record.bgc_mac_prediction is None
        assert record.metadata["provenance"]["bgc_mac"] == METHOD_NOT_COMPUTED

    ready = {"ready": True, "errors": [], "packages": {}, "assets": {}}
    runner = MagicMock()
    runner.predict_class.side_effect = [
        RuntimeError("TypeError: 'NoneType' object is not subscriptable"),
    ]
    with (
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_annotation_assets", return_value=ready),
        patch("funsuite_bgc_np.bgc_mac_map.BgcMacMapRunner", return_value=runner),
    ):
        report = classifier.process_sample(sample_dir)
    by_id = {w["bgc_id"]: w["message"] for w in report.metadata["bgc_mac_warnings"]}
    assert "upstream BGC-MAC failed" in by_id["BGC_001"]
    assert "no regional GenBank file" in by_id["BGC_002"]
    runner.predict_class.assert_called_once()

    runner.predict_class.side_effect = None
    runner.predict_class.return_value = {
        "top_class": "Terpene",
        "confidence": 0.89,
        "probabilities": {c: 0.0 for c in BIOSYNTHETIC_CLASSES} | {"Terpene": 0.89},
        "method": METHOD_BGC_MAC,
        "warnings": [],
    }
    with (
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_annotation_assets", return_value=ready),
        patch("funsuite_bgc_np.bgc_mac_map.BgcMacMapRunner", return_value=runner),
    ):
        report = classifier.process_sample(sample_dir)
    scored = {c.bgc_id: c for c in report.classifications}
    assert scored["BGC_001"].bgc_mac_prediction == "Terpene"
    assert scored["BGC_001"].metadata["provenance"]["bgc_mac"] == METHOD_BGC_MAC
    assert scored["BGC_002"].metadata["provenance"]["bgc_mac"] == METHOD_NOT_COMPUTED
    assert report.metadata["bgc_mac_classified"] == 1

    report = classifier.process_sample(sample_dir, skip_bgc_mac=True)
    assert report.metadata["bgc_mac_method"] == METHOD_NOT_COMPUTED
    assert report.metadata["bgc_mac_skipped"] is True and report.metadata["bgc_mac_warnings"] == []


def test_step2_records_bgc_map_warnings_and_not_computed(tmp_path: Path) -> None:
    from funsuite_bgc_np.step2_structure_predictor import Step2StructurePredictor

    predictor = Step2StructurePredictor()
    bgc = types.SimpleNamespace(consolidated_id="BGC_001_scaffold_1")
    gbk = tmp_path / "region001.gbk"
    gbk.write_text("LOCUS x\n")

    assert predictor._score_bgc_map(bgc, "CCO", gbk, skip=True) == (None, METHOD_NOT_COMPUTED)
    assert predictor._score_bgc_map(bgc, None, gbk, skip=False) == (None, METHOD_NOT_COMPUTED)
    assert predictor.bgc_map_warnings == []

    assert predictor._score_bgc_map(bgc, "CCO", None, skip=False) == (None, METHOD_NOT_COMPUTED)
    assert "no region GenBank file" in predictor.bgc_map_warnings[-1]["message"]

    not_ready = {"ready": False, "errors": ["MAP_default.ckpt missing"], "packages": {}, "assets": {}}
    with patch("funsuite_bgc_np.bgc_mac_map.check_bgc_annotation_assets", return_value=not_ready):
        assert predictor._score_bgc_map(bgc, "CCO", gbk, skip=False) == (None, METHOD_NOT_COMPUTED)
        assert predictor._score_bgc_map(bgc, "CCO", gbk, skip=False) == (None, METHOD_NOT_COMPUTED)
    not_run = [w for w in predictor.bgc_map_warnings if "BGC-MAP not run" in w["message"]]
    assert len(not_run) == 1 and not_run[0]["bgc_id"] is None  # recorded once, not per BGC

    predictor.bgc_map_warnings, predictor._map_unavailable = [], False
    ready = {"ready": True, "errors": [], "packages": {}, "assets": {}}
    runner = MagicMock()
    runner.match_product.side_effect = [
        ValueError("RDKit could not parse SMILES"),
        {"match_score": None, "warnings": ["no CDS translation to embed"], "method": METHOD_BGC_MAP},
        {"match_score": 0.2748, "warnings": [], "method": METHOD_BGC_MAP},
    ]
    with (
        patch("funsuite_bgc_np.bgc_mac_map.check_bgc_annotation_assets", return_value=ready),
        patch("funsuite_bgc_np.bgc_mac_map.BgcMacMapRunner", return_value=runner),
    ):
        assert predictor._score_bgc_map(bgc, "bad", gbk, skip=False) == (None, METHOD_NOT_COMPUTED)
        assert predictor._score_bgc_map(bgc, "CCO", gbk, skip=False) == (None, METHOD_NOT_COMPUTED)
        assert predictor._score_bgc_map(bgc, "CCO", gbk, skip=False) == (0.2748, METHOD_BGC_MAP)
    messages = [w["message"] for w in predictor.bgc_map_warnings]
    assert any("upstream BGC-MAP failed" in m and "RDKit" in m for m in messages)
    assert any("no CDS translation" in m for m in messages)
    assert all(w["bgc_id"] == "BGC_001_scaffold_1" for w in predictor.bgc_map_warnings)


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
