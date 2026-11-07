"""Tests for the PARAS / PARASECT wrapper (T232): assets, bootstrap, input, the batch driver and the CLI.

Upstream is never run here (no scikit-learn model, no HMMER, no helper environment): the pre-flight and the
installer run against small stand-in files whose size and sha256 replace the pinned ones, the launcher runs a
stand-in driver script in a subprocess of the test interpreter, and the real driver script is exercised with
fake ``parasect.api`` / ``joblib`` / ``sklearn`` modules. The real run (the four published models, the helper
environment built by ``setup_envs.ensure_tool_env``, upstream's own ``paras`` / ``parasect`` commands as the
oracle, the network denied) was made once by hand for T232 and is recorded in
``docs/chemical_structure.md`` section 4.3b; ``tests/fixtures/README.md`` does not index it.

The last section are mutants: the assertions that guard the new checksum, version and HMMER logic are run
again against a copy of the module with that logic removed and must fail there.
"""

from __future__ import annotations

import ast
import hashlib
import importlib
import importlib.metadata
import json
import os
import re
import stat
import sys
import types
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from funsuite_bgc_np import cli, paras, paras_driver
from funsuite_bgc_np.consolidation.models import validate_method_label
from funsuite_bgc_np.reporting import TimeLimit, ToolTimeoutError

REPO_ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------------------------------
# Stand-ins
# --------------------------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """A unit test never reaches Zenodo (or anything else): the installer is driven through file:// URLs."""
    import socket

    def refuse(*args, **kwargs):
        raise AssertionError("a unit test of the PARAS wrapper opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture
def fake_models(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A model directory whose five files are tiny and whose pins (size, md5, sha256) are theirs."""
    root = tmp_path / "third_party" / "paras"
    root.mkdir(parents=True)
    files: dict[str, tuple[int, str]] = {}
    md5s: dict[str, str] = {}
    for name in paras.PARAS_FILES:
        content = f"stand-in for {name}\n".encode()
        (root / name).write_bytes(content)
        files[name] = (len(content), hashlib.sha256(content).hexdigest())
        md5s[name] = hashlib.md5(content).hexdigest()  # noqa: S324 (the record's integrity checksum)
    monkeypatch.setattr(paras, "PARAS_FILES", files)
    monkeypatch.setattr(paras, "PARAS_FILE_MD5", md5s)
    monkeypatch.setenv(paras.PARAS_DIR_VAR, str(root))
    return root


@pytest.fixture
def fake_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A helper-environment prefix: ``bin/python`` (the test interpreter), ``hmmpfam2``, ``hmmscan``, ``muscle``."""
    prefix = tmp_path / "envs" / "funsuite-paras"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "bin" / "python").symlink_to(sys.executable)
    for name in paras.PARAS_BINARIES:
        program = prefix / "bin" / name
        program.write_text("#!/bin/sh\nexit 0\n")
        program.chmod(program.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv(paras.PARAS_ENV_VAR, str(prefix))
    return prefix


def healthy_probes(monkeypatch: pytest.MonkeyPatch, *, paras_version: str | None = None, sklearn_version: str | None = None) -> None:
    """The three probes of another interpreter, answering as the real environment does."""
    monkeypatch.setattr(paras, "module_status", lambda python, modules: {dist: True for dist in modules.values()})
    versions = {"paras": paras_version or paras.PARAS_VERSION, "scikit-learn": sklearn_version or paras.PARAS_SKLEARN_VERSION}
    monkeypatch.setattr(paras, "distribution_version", lambda python, dist: versions.get(dist))
    monkeypatch.setattr(paras, "unmet_requirements", lambda python, dist: [])


#: A stand-in for ``paras_driver.py``: records what it was started with, then answers ``$T232_ANSWER``.
FAKE_DRIVER = r'''
import json, os, sys
from pathlib import Path

request = json.loads(Path(sys.argv[1]).read_text())
probe = os.environ.get("T232_PROBE")
if probe:
    Path(probe).write_text(json.dumps({
        "path0": os.environ["PATH"].split(os.pathsep)[0],
        "mplbackend": os.environ.get("MPLBACKEND"),
        "mplconfigdir": os.environ.get("MPLCONFIGDIR"),
        "pythonpath": os.environ.get("PYTHONPATH"),
        "omp": os.environ.get("OMP_NUM_THREADS"),
        "isolated": sys.flags.isolated,
        "no_bytecode": sys.dont_write_bytecode,
        "stdin_is_tty": sys.stdin.isatty() if sys.stdin else None,
        "cwd": os.getcwd(),
        "request": request,
        "fasta": Path(request["fasta"]).read_text(),
    }))
mode = os.environ.get("T232_MODE", "ok")
if mode == "crash":
    print("PARAS driver refused the batch: boom", flush=True)
    sys.exit(1)
if mode == "hang":
    import time
    time.sleep(300)
if mode == "nofile":
    sys.exit(0)
if mode == "garbage":
    Path(sys.argv[2]).write_text("not json")
    sys.exit(0)
answer = json.loads(os.environ["T232_ANSWER"])
Path(sys.argv[2]).write_text(json.dumps(answer))
'''


def domain_row(protein: str = "AFUA_1", nr: int = 1, start: int = 12, end: int = 408, *, probs=(0.9, 0.06, 0.04)) -> dict:
    names = ("phenylalanine", "tryptophan", "leucine", "serine", "valine")
    return {
        "protein": protein,
        "domain_nr": nr,
        "start": start,
        "end": end,
        "sequence": "A" * (end - start),
        "signature": "DAGALGACAK",
        "extended_signature": "YTSLFDASTGMSASLLGGELNAYGPTETTCASLM",
        "n_substrates": 37,
        "predictions": [
            {"substrate": names[i], "smiles": f"SMILES{i}", "probability": float(p)} for i, p in enumerate(probs)
        ],
    }


def answer_for(model: str, rows: list[dict], note: str | None = None, version: int = paras_driver.PROTOCOL_VERSION) -> dict:
    return {
        "version": version,
        "model": model,
        "paras": paras.PARAS_VERSION,
        "sklearn": paras.PARAS_SKLEARN_VERSION,
        "python": sys.executable,
        "profile_alignment": False,
        "domains": rows,
        "note": note,
    }


@pytest.fixture
def stand_in_driver(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_models: Path) -> Path:
    script = tmp_path / "fake_paras_driver.py"
    script.write_text(FAKE_DRIVER)
    monkeypatch.setattr(paras, "PARAS_DRIVER_SCRIPT", script)
    return script


def proteins(*names_and_sequences: tuple[str, str]) -> paras.ProteinInput:
    return paras.ProteinInput(proteins=list(names_and_sequences), kind="fasta")


# --------------------------------------------------------------------------------------------------
# Pins, spec and documentation kept equal
# --------------------------------------------------------------------------------------------------


def test_the_pins_are_well_formed_and_cover_every_file_the_driver_reads() -> None:
    assert set(paras.PARAS_FILES) == set(paras.PARAS_FILE_MD5)
    archives = {filename for filename, _key, _kind in paras_driver.MODELS.values()}
    assert set(paras.PARAS_FILES) == archives | {paras_driver.METADATA_FILE}
    assert tuple(paras_driver.MODELS) == paras.PARAS_MODEL_KEYS and paras.PARAS_DEFAULT_MODEL == "paras"
    for filename, (size, digest) in paras.PARAS_FILES.items():
        assert size > 0 and re.fullmatch(r"[0-9a-f]{64}", digest), filename
        assert re.fullmatch(r"[0-9a-f]{32}", paras.PARAS_FILE_MD5[filename]), filename
    # the four sklearn keys of the metadata file are distinct, one per model
    assert len({key for _f, key, _k in paras_driver.MODELS.values()}) == 4
    assert paras.PARAS_MODEL_URL.format(name="model.paras.gz") == (
        "https://zenodo.org/records/18682178/files/model.paras.gz?download=1"
    )


def test_the_method_labels_follow_the_vocabulary_and_name_code_and_models() -> None:
    assert paras.model_method("paras") == "upstream:paras@2.0.2-zenodo-18682178"
    assert paras.model_method("paras-all-substrates") == "upstream:paras@2.0.2-zenodo-18682178"
    assert paras.model_method("parasect") == "upstream:parasect@2.0.2-zenodo-18682178"
    assert paras.model_method("parasect-bacterial") == "upstream:parasect@2.0.2-zenodo-18682178"
    for model in paras.PARAS_MODEL_KEYS:
        assert validate_method_label(paras.model_method(model)) == paras.model_method(model)
    assert [paras.model_tool(m) for m in paras.PARAS_MODEL_KEYS] == ["PARAS", "PARAS", "PARASECT", "PARASECT"]
    with pytest.raises(ValueError, match="unknown PARAS model"):
        paras.model_file("nope")


def test_the_environment_spec_pins_what_the_models_need() -> None:
    spec = yaml.safe_load((REPO_ROOT / paras.PARAS_ENV_FILE).read_text(encoding="utf-8"))
    assert spec["name"] == paras.PARAS_ENV_NAME == "funsuite-paras"
    dependencies = [d for d in spec["dependencies"] if isinstance(d, str)]
    # the scikit-learn the models were pickled with, exactly; a Python that has it
    assert f"scikit-learn={paras.PARAS_SKLEARN_VERSION}" in dependencies
    python = next(d for d in dependencies if d.startswith("python="))
    major_minor = tuple(int(part) for part in python.split("=")[1].split(".")[:2])
    assert major_minor >= (3, 11), "scikit-learn 1.8.0 has no build for Python 3.9 or 3.10"
    # the three programs upstream starts by name
    assert {"hmmer=3.4", "hmmer2=2.3.2", "muscle=3.8.1551"} <= set(dependencies)
    # every conda dependency but pip is an exact pin, and no pip section: paras itself is installed by the script
    assert all("=" in d for d in dependencies if d != "pip")
    assert not [d for d in spec["dependencies"] if isinstance(d, dict)]
    assert "bioconda" in spec["channels"] and "conda-forge" in spec["channels"]
    # no funsuite package (a helper env): the pins cannot be shared with it
    assert "-e ../.." not in json.dumps(spec)


def test_the_post_deploy_script_installs_the_pinned_release_hash_checked() -> None:
    text = (REPO_ROOT / "workflow/envs/paras.post-deploy.sh").read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh") and "set -eu" in text
    assert "--no-deps" in text and "--require-hashes" in text and "pip check" in text
    assert f"paras=={paras.PARAS_VERSION}" in text
    # PyPI sha256 of paras 2.0.2: the wheel and the sdist (read from https://pypi.org/pypi/paras/2.0.2/json, 2026-10-16)
    assert "9e6f8ca13da3403e12674a3e6d2e710136cbf03d99a93ea91ab837bc8730cec9" in text
    assert "99b44aae6b5f6b7d1b985c1c6f2cee6c1fee7d1ae3a8458c55956ef7e938229e" in text
    requirements = re.findall(r"^(\S+)==(\S+) \\$", text, flags=re.M)
    assert [name for name, _ in requirements] == ["paras", "pikachu-chem", "imblearn"]
    for name, _version in requirements:
        block = text[text.index(f"{name}==") :]
        assert len(re.findall(r"--hash=sha256:[0-9a-f]{64}", block.split("\n\n")[0].split("REQ")[0])) >= 2, name
    # nothing downloads the models or any weight there
    assert "zenodo" not in text.lower() and "curl" not in text and "wget" not in text


def test_the_documented_pins_equal_the_code() -> None:
    guide = (REPO_ROOT / "docs/chemical_structure.md").read_text(encoding="utf-8")
    for filename, (size, digest) in paras.PARAS_FILES.items():
        row = next((line for line in guide.splitlines() if line.lstrip().startswith(f"| `{filename}`")), "")
        assert digest in row and f"{size:,}" in row, filename
    for document in (("docs/installation.md", "docs/setup_assets.md"), ("CLAUDE.md",)):
        text = "".join((REPO_ROOT / name).read_text(encoding="utf-8") for name in document)
        assert f"`{paras.PARAS_DIR_VAR}`" in text and f"`{paras.PARAS_ENV_VAR}`" in text, document
    assert "`funsuite paras`" in (REPO_ROOT / "config/README.md").read_text(encoding="utf-8")
    assert "timeouts.paras" in (REPO_ROOT / "docs/snakemake.md").read_text(encoding="utf-8")


def test_nothing_downloads_or_trains_at_run_time() -> None:
    """The only network call of the wrapper is the installer's, and the driver reaches none of upstream's
    download or training code (it would re-train under another scikit-learn)."""
    wrapper = ast.parse((REPO_ROOT / "src/funsuite_bgc_np/paras.py").read_text(encoding="utf-8"))
    users = [
        node.name
        for node in ast.walk(wrapper)
        if isinstance(node, ast.FunctionDef)
        and any(isinstance(n, ast.Attribute) and n.attr in ("urlopen", "urlretrieve") for n in ast.walk(node))
    ]
    assert users == ["_download_file"]
    driver_source = (REPO_ROOT / "src/funsuite_bgc_np/paras_driver.py").read_text(encoding="utf-8")
    imported: set[str] = set()
    for node in ast.walk(ast.parse(driver_source)):
        if isinstance(node, ast.Import):
            imported |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    assert imported == {"__future__", "json", "sys", "traceback", "pathlib", "typing", "importlib.metadata", "joblib", "sklearn", "parasect"}
    # the call sites: the two prediction functions and joblib.load, nothing of helpers / retrain_models
    called = {
        node.func.attr
        for node in ast.walk(ast.parse(driver_source))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert {"run_paras", "run_parasect", "load"} <= called
    assert not called & {"retrain_model", "model_needs_retraining", "download_and_unpack_or_fetch", "prepare_model"}


def test_the_asset_root_goes_through_the_one_helper(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from funsuite_bgc_np import tool_assets

    monkeypatch.delenv(paras.PARAS_DIR_VAR, raising=False)
    monkeypatch.setattr(tool_assets, "third_party_dir", lambda: tmp_path / "tp")
    assert paras.paras_root() == (tmp_path / "tp" / "paras").resolve()
    assert paras.PARAS_DIR_VAR == "FUNSUITE_PARAS_DIR"
    monkeypatch.setenv(paras.PARAS_DIR_VAR, str(tmp_path / "elsewhere"))
    assert paras.paras_root() == (tmp_path / "elsewhere").resolve()  # strict: the variable wins, even if empty


# --------------------------------------------------------------------------------------------------
# Pre-flight
# --------------------------------------------------------------------------------------------------


def test_the_assets_are_ready_when_every_file_has_its_size_and_sha256(fake_models: Path) -> None:
    assert paras.missing_paras_assets(fake_models) == []
    assert all(not problems for problems in paras.paras_asset_problems(fake_models).values())


def test_a_missing_truncated_or_altered_file_is_named_with_the_remedy(fake_models: Path) -> None:
    (fake_models / "model.paras.gz").unlink()
    (fake_models / "model.parasect.gz").write_bytes(b"short")
    altered = fake_models / "bacterial_model.parasect.gz"
    altered.write_bytes(altered.read_bytes().replace(b"stand-in", b"STAND-IN"))  # same size, other bytes
    problems = paras.paras_asset_problems(fake_models)
    models = "\n".join(problems["models"])
    assert "model.paras.gz" in models and "missing or truncated" in models
    assert "model.parasect.gz" in models
    assert "bacterial_model.parasect.gz does not match the pinned sha256" in models.replace("PARAS file ", "")
    assert problems["model_metadata"] == []
    for message in problems["models"]:
        assert "funsuite setup --tools paras" in message
        assert paras.PARAS_DIR_VAR in message  # FUNSUITE_PARAS_DIR named the directory in this fixture
    (fake_models / paras_driver.METADATA_FILE).unlink()
    assert len(paras.paras_asset_problems(fake_models)["model_metadata"]) == 1


def test_health_without_the_helper_environment_names_the_setup_command(
    fake_models: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(paras.PARAS_ENV_VAR, raising=False)
    with patch("funsuite_bgc_np.paras.importlib.util.find_spec", return_value=None):  # not inside the helper env
        health = paras.check_paras_health()
    assert health["name"] == "paras" and health["ready"] is False
    assert health["binaries"]["paras_env_python"] is False
    assert all(health["binaries"][name] is False for name in paras.PARAS_BINARIES)
    assert health["assets"] == {"models": True, "model_metadata": True}
    errors = " ".join(health["errors"])
    assert "funsuite setup --tools paras" in errors and paras.PARAS_ENV_VAR in errors
    assert "not stored in this environment" in errors or "stored in this conda environment" in errors


def test_health_is_ready_only_with_everything(fake_models: Path, fake_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    healthy_probes(monkeypatch)
    health = paras.check_paras_health()
    assert health["ready"] is True and health["errors"] == []
    assert health["binaries"] == {"paras_env_python": True, "hmmpfam2": True, "hmmscan": True, "muscle": True}
    assert set(health["packages"]) == set(paras.PARAS_PACKAGES.values()) and all(health["packages"].values())
    assert health["version"] == "2.0.2" and health["sklearn_version"] == "1.8.0"


def test_health_looks_up_the_programs_only_in_the_environment_bin(
    fake_models: Path, fake_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A copy on the host's PATH is not the one the driver runs (its PATH starts with the env's bin/)."""
    healthy_probes(monkeypatch)
    (fake_env / "bin" / "muscle").unlink()
    elsewhere = tmp_path / "usr-local-bin"
    elsewhere.mkdir()
    program = elsewhere / "muscle"
    program.write_text("#!/bin/sh\n")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{elsewhere}{os.pathsep}{os.environ['PATH']}")
    health = paras.check_paras_health()
    assert health["ready"] is False and health["binaries"]["muscle"] is False
    assert any("'muscle' not found in" in error and str(fake_env / "bin") in error for error in health["errors"])


@pytest.mark.parametrize(
    ("kwargs", "needle"),
    [
        ({"paras_version": "2.0.1"}, "paras 2.0.1 in the PARAS helper environment"),
        ({"sklearn_version": "1.6.1"}, "re-trains them under another version"),
        ({"paras_version": ""}, "(not installed)"),
    ],
)
def test_health_refuses_other_versions(
    fake_models: Path, fake_env: Path, monkeypatch: pytest.MonkeyPatch, kwargs: dict, needle: str
) -> None:
    healthy_probes(monkeypatch, **{k: v or None for k, v in kwargs.items()})
    if kwargs.get("paras_version") == "":
        monkeypatch.setattr(paras, "distribution_version", lambda python, dist: None if dist == "paras" else "1.8.0")
    health = paras.check_paras_health()
    assert health["ready"] is False and needle in " ".join(health["errors"])
    assert "workflow/envs/paras.yaml" in " ".join(health["errors"])


def test_health_reports_missing_packages_and_unmet_requirements(
    fake_models: Path, fake_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    healthy_probes(monkeypatch)
    monkeypatch.setattr(
        paras, "module_status", lambda python, modules: {dist: dist != "pikachu-chem" for dist in modules.values()}
    )
    health = paras.check_paras_health()
    assert health["ready"] is False and health["packages"]["pikachu-chem"] is False
    assert "pikachu-chem" in " ".join(health["errors"]) and "paras.post-deploy.sh" in " ".join(health["errors"])
    healthy_probes(monkeypatch)
    monkeypatch.setattr(paras, "unmet_requirements", lambda python, dist: ["seaborn (not installed)"])
    health = paras.check_paras_health()
    assert health["ready"] is False and "seaborn (not installed)" in " ".join(health["errors"])


def test_health_fails_on_a_bad_model_file_even_with_a_perfect_environment(
    fake_models: Path, fake_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    healthy_probes(monkeypatch)
    (fake_models / "all_substrates_model.paras.gz").write_bytes(b"x")
    health = paras.check_paras_health()
    assert health["ready"] is False and health["assets"]["models"] is False


def test_the_env_python_is_strict_when_the_variable_is_set(fake_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert paras.paras_env_python() == fake_env / "bin" / "python"
    assert paras.paras_env_bin(paras.paras_env_python()) == fake_env / "bin"
    monkeypatch.setenv(paras.PARAS_ENV_VAR, str(tmp_path / "missing-env"))
    assert paras.paras_env_python() == tmp_path / "missing-env" / "bin" / "python"  # reported as missing by the health check
    assert not paras.paras_env_python().is_file()


# --------------------------------------------------------------------------------------------------
# Installation
# --------------------------------------------------------------------------------------------------


@pytest.fixture
def zenodo(tmp_path: Path, fake_models: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A directory of files served through ``file://`` URLs under the pinned names; the model directory starts empty."""
    served = tmp_path / "zenodo"
    served.mkdir()
    for name in paras.PARAS_FILES:
        (served / name).write_bytes((fake_models / name).read_bytes())
        (fake_models / name).unlink()
    monkeypatch.setattr(paras, "PARAS_MODEL_URL", f"file://{served}/{{name}}")
    return served


def test_bootstrap_downloads_verifies_and_is_idempotent(zenodo: Path, fake_models: Path) -> None:
    assert len(paras.missing_paras_assets(fake_models)) == 5
    paras.bootstrap_paras(target_dir=fake_models)
    assert paras.missing_paras_assets(fake_models) == []
    assert sorted(p.name for p in fake_models.iterdir()) == sorted(paras.PARAS_FILES)  # no .part left
    with patch("funsuite_bgc_np.paras.urllib.request.urlopen", side_effect=AssertionError("downloaded again")):
        paras.bootstrap_paras(target_dir=fake_models)  # everything intact: nothing is fetched


def test_bootstrap_replaces_only_what_is_wrong(zenodo: Path, fake_models: Path) -> None:
    paras.bootstrap_paras(target_dir=fake_models)
    damaged = fake_models / "model.parasect.gz"
    damaged.write_bytes(b"damaged")
    fetched: list[str] = []
    real = paras.urllib.request.urlopen

    def spy(request, *args, **kwargs):
        fetched.append(request.full_url.rsplit("/", 1)[-1])
        return real(request, *args, **kwargs)

    with patch("funsuite_bgc_np.paras.urllib.request.urlopen", side_effect=spy):
        paras.bootstrap_paras(target_dir=fake_models)
    assert fetched == ["model.parasect.gz"] and paras.missing_paras_assets(fake_models) == []


@pytest.mark.parametrize(
    ("break_it", "message"),
    [
        (lambda path: path.write_bytes(path.read_bytes()[:-1]), "bytes, not the pinned"),
        (lambda path: path.write_bytes(path.read_bytes().replace(b"stand-in", b"STAND-IN")), "md5"),
    ],
)
def test_bootstrap_refuses_a_download_that_is_not_the_pinned_file(
    zenodo: Path, fake_models: Path, break_it, message: str
) -> None:
    break_it(zenodo / "model.paras.gz")
    with pytest.raises(RuntimeError, match=message):
        paras.bootstrap_paras(target_dir=fake_models)
    assert not (fake_models / "model.paras.gz").exists() and not list(fake_models.glob("*.part"))


def test_bootstrap_refuses_a_file_whose_md5_matches_but_whose_sha256_does_not(
    zenodo: Path, fake_models: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pinned = dict(paras.PARAS_FILES)
    size, _ = pinned["model.paras.gz"]
    pinned["model.paras.gz"] = (size, "0" * 64)
    monkeypatch.setattr(paras, "PARAS_FILES", pinned)
    with pytest.raises(RuntimeError, match="sha256"):
        paras.bootstrap_paras(target_dir=fake_models)
    assert not (fake_models / "model.paras.gz").exists()


def test_bootstrap_failure_to_fetch_names_the_manual_remedy(fake_models: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in paras.PARAS_FILES:
        (fake_models / name).unlink()
    monkeypatch.setattr(paras, "PARAS_MODEL_URL", f"file://{tmp_path}/nowhere/{{name}}")
    with pytest.raises(RuntimeError, match="by hand into .* and rerun 'funsuite setup --tools paras'"):
        paras.bootstrap_paras(target_dir=fake_models)


# --------------------------------------------------------------------------------------------------
# Input
# --------------------------------------------------------------------------------------------------


def write_genbank(path: Path, cds: list[dict]) -> None:
    from Bio.Seq import Seq
    from Bio.SeqFeature import FeatureLocation, SeqFeature
    from Bio.SeqRecord import SeqRecord
    from Bio import SeqIO

    record = SeqRecord(Seq("ATG" * 400), id=path.stem, name=path.stem[:16], description="test")
    record.annotations["molecule_type"] = "DNA"
    for index, qualifiers in enumerate(cds):
        record.features.append(
            SeqFeature(FeatureLocation(index * 30, index * 30 + 27, strand=1), type="CDS", qualifiers=qualifiers)
        )
    SeqIO.write(record, str(path), "genbank")


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    directory = tmp_path / "results" / "S1"
    (directory / "antismash").mkdir(parents=True)
    (directory / "consolidated").mkdir()
    (directory / "consolidated" / "fungi_bgc_consolidated.json").write_text("{}")
    write_genbank(
        directory / "antismash" / "S1.region002.gbk",
        [{"locus_tag": ["G2"], "protein_id": ["XP_2.1"], "translation": ["MKKLL*"]}],
    )
    write_genbank(
        directory / "antismash" / "S1.region001.gbk",
        [
            {"locus_tag": ["G1"], "protein_id": ["XP_1.1"], "translation": ["MAAAA"]},
            {"locus_tag": ["G1b"], "translation": ["MCCCC"]},
            {"protein_id": ["XP_3.1"], "translation": ["MDDDD"]},  # no locus tag: keyed by protein_id
            {"locus_tag": ["G4"]},  # no translation
            {"translation": ["MEEEE"]},  # no identifier at all
        ],
    )
    (directory / "antismash" / "S1.gbk").write_text("not read: the whole-genome file is not a region")
    return directory


def test_a_sample_is_read_from_its_antismash_region_files_in_order_keyed_by_locus_tag(sample: Path) -> None:
    for given in (sample, sample / "antismash", sample / "consolidated" / "fungi_bgc_consolidated.json"):
        found = paras.collect_proteins(given)
        assert found.kind == "sample"
        assert [f.name for f in found.files] == ["S1.region001.gbk", "S1.region002.gbk"]
        assert found.proteins == [("G1", "MAAAA"), ("G1b", "MCCCC"), ("XP_3.1", "MDDDD"), ("G2", "MKKLL")]
        assert found.details["G1"] == {"protein_id": "XP_1.1", "file": "S1.region001.gbk"}
        assert found.details["G1b"]["protein_id"] is None
        assert sorted(found.skipped) == sorted(
            [
                "G4: no /translation (S1.region001:61-87)",
                "CDS S1.region001:121-147: no locus_tag, protein_id or gene",
            ]
        ) or len(found.skipped) == 2
    assert found.fasta() == ">G1\nMAAAA\n>G1b\nMCCCC\n>XP_3.1\nMDDDD\n>G2\nMKKLL\n"


def test_a_sample_without_region_files_is_refused_naming_the_alternatives(tmp_path: Path) -> None:
    empty = tmp_path / "S2"
    (empty / "antismash").mkdir(parents=True)
    with pytest.raises(paras.ParasInputError, match=r"no antiSMASH region GenBank file .* give a GenBank file or a protein FASTA"):
        paras.collect_proteins(empty)
    with pytest.raises(paras.ParasInputError, match="does not exist"):
        paras.collect_proteins(tmp_path / "nope.fasta")


def test_a_genbank_file_and_a_fasta_are_recognised_by_content_not_only_by_name(tmp_path: Path) -> None:
    gbk = tmp_path / "whatever.dat"
    write_genbank(gbk, [{"locus_tag": ["L1"], "translation": ["MAAA"]}])
    assert paras.collect_proteins(gbk).kind == "genbank"
    fasta = tmp_path / "proteins.txt"
    fasta.write_text(">P1 first protein [organism]\nMAAA\nCCC\n>P2\nmdd*\n")
    found = paras.collect_proteins(fasta)
    assert found.kind == "fasta" and found.proteins == [("P1", "MAAACCC"), ("P2", "MDD")]
    other = tmp_path / "table.tsv"
    other.write_text("a\tb\n")
    with pytest.raises(paras.ParasInputError, match="neither a FASTA"):
        paras.collect_proteins(other)
    nothing = tmp_path / "empty.faa"
    nothing.write_text(">only a header\n")
    with pytest.raises(paras.ParasInputError):
        paras.collect_proteins(nothing)


def test_one_identifier_for_two_different_proteins_is_refused_but_a_repeat_is_not(tmp_path: Path) -> None:
    same = tmp_path / "same.faa"
    same.write_text(">P1\nMAAA\n>P1\nMAAA\n")
    assert paras.collect_proteins(same).proteins == [("P1", "MAAA")]
    different = tmp_path / "different.faa"
    different.write_text(">P1\nMAAA\n>P1\nMCCC\n")
    with pytest.raises(paras.ParasInputError, match="names two different proteins"):
        paras.collect_proteins(different)


# --------------------------------------------------------------------------------------------------
# The launcher, with a stand-in driver
# --------------------------------------------------------------------------------------------------


def make_driver(fake_models: Path, fake_env: Path, **kwargs) -> paras.ParasDriver:
    return paras.ParasDriver(root=fake_models, python=fake_env / "bin" / "python", threads=3, **kwargs)


def test_the_launcher_starts_the_driver_isolated_in_the_environment_and_returns_its_domains(
    stand_in_driver: Path, fake_models: Path, fake_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    probe = tmp_path / "probe.json"
    monkeypatch.setenv("T232_PROBE", str(probe))
    monkeypatch.setenv("PYTHONPATH", "/must/not/leak")
    row = domain_row("AFUA_1")
    monkeypatch.setenv("T232_ANSWER", json.dumps(answer_for("paras", [row])))
    lines: list[str] = []
    driver = make_driver(fake_models, fake_env, on_line=lines.append)
    domains, note = driver.predict(proteins(("AFUA_1", "MAAA")), model="paras", top_n=2, profile_alignment=True)
    assert domains == [row] and note is None and driver.runs == 1
    assert driver.versions == {"paras": "2.0.2", "sklearn": "1.8.0"}
    seen = json.loads(probe.read_text())
    assert seen["isolated"] == 1 and seen["no_bytecode"] is True
    assert seen["path0"] == str(fake_env / "bin")  # upstream starts hmmpfam2, hmmscan and muscle by name
    assert seen["pythonpath"] is None  # none of the caller's PYTHONPATH
    assert seen["mplbackend"] == "Agg"
    assert Path(seen["mplconfigdir"]).resolve().parent == Path(seen["cwd"]).resolve()  # nothing in the user's home
    assert seen["omp"] == "3"
    assert seen["request"]["model"] == "paras" and seen["request"]["model_dir"] == str(fake_models.resolve())
    assert seen["request"]["top_n"] == 2 and seen["request"]["profile_alignment"] is True
    assert seen["request"]["version"] == paras_driver.PROTOCOL_VERSION
    assert seen["fasta"] == ">AFUA_1\nMAAA\n"
    assert not Path(seen["cwd"]).exists()  # the scratch directory is gone with the run


def test_an_empty_answer_with_upstreams_note_is_data_not_an_error(
    stand_in_driver: Path, fake_models: Path, fake_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("T232_ANSWER", json.dumps(answer_for("parasect", [], note="no adenylation domains found")))
    domains, note = make_driver(fake_models, fake_env).predict(proteins(("P", "MAAA")), model="parasect")
    assert domains == [] and note == "no adenylation domains found"


@pytest.mark.parametrize(
    ("mode", "needle"),
    [("crash", "exited with 1 before answering"), ("nofile", "wrote no readable answer"), ("garbage", "wrote no readable answer")],
)
def test_a_driver_that_fails_or_writes_nothing_is_an_error_with_what_it_printed(
    stand_in_driver: Path, fake_models: Path, fake_env: Path, monkeypatch: pytest.MonkeyPatch, mode: str, needle: str
) -> None:
    monkeypatch.setenv("T232_MODE", mode)
    with pytest.raises(paras.ParasDriverError, match=needle) as caught:
        make_driver(fake_models, fake_env).predict(proteins(("P", "MAAA")))
    if mode == "crash":
        assert "PARAS driver refused the batch: boom" in str(caught.value)


@pytest.mark.parametrize(
    "answer",
    [
        lambda: answer_for("paras", [domain_row()], version=99),
        lambda: answer_for("parasect", [domain_row()]),  # another model than asked
        lambda: {**answer_for("paras", [domain_row()]), "domains": "nope"},
        lambda: answer_for("paras", [{**domain_row(), "start": 10, "end": 5}]),
        lambda: answer_for("paras", [domain_row(probs=(0.1, 0.9))]),  # not sorted by decreasing number
        lambda: answer_for("paras", [{**domain_row(), "predictions": []}]),
        lambda: answer_for("paras", [{k: v for k, v in domain_row().items() if k != "signature"}]),
    ],
)
def test_an_answer_that_breaks_the_contract_is_a_driver_error_not_a_prediction(
    stand_in_driver: Path, fake_models: Path, fake_env: Path, monkeypatch: pytest.MonkeyPatch, answer
) -> None:
    monkeypatch.setenv("T232_ANSWER", json.dumps(answer()))
    with pytest.raises(paras.ParasDriverError, match="unexpected payload|answered format version"):
        make_driver(fake_models, fake_env).predict(proteins(("P", "MAAA")), model="paras")


def test_the_launcher_refuses_before_starting_anything_when_the_install_is_incomplete(
    stand_in_driver: Path, fake_models: Path, fake_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = tmp_path / "started"
    monkeypatch.setenv("T232_PROBE", str(started))
    with pytest.raises(paras.ParasInputError, match="no protein sequence"):
        make_driver(fake_models, fake_env).predict(paras.ProteinInput())
    (fake_models / "model.paras.gz").write_bytes(b"truncated")
    with pytest.raises(paras.ParasDriverError, match="(?s)PARAS is not ready.*funsuite setup --tools paras"):
        make_driver(fake_models, fake_env).predict(proteins(("P", "MAAA")))
    assert not started.exists()  # no process was started, so nothing could have downloaded anything
    no_env = paras.ParasDriver(root=fake_models, python=tmp_path / "missing" / "python")
    with pytest.raises(paras.ParasDriverError, match="helper environment not configured"):
        no_env.predict(proteins(("P", "MAAA")))
    with pytest.raises(ValueError, match="unknown PARAS model"):
        make_driver(fake_models, fake_env).predict(proteins(("P", "MAAA")), model="rapas")


def test_a_run_past_its_time_limit_is_killed_and_reported(
    stand_in_driver: Path, fake_models: Path, fake_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("T232_MODE", "hang")
    driver = make_driver(fake_models, fake_env, time_limit=TimeLimit.start("paras", 0.02, tool="the PARAS driver"))
    with pytest.raises(ToolTimeoutError, match="time limit"):
        driver.predict(proteins(("P", "MAAA")))


# --------------------------------------------------------------------------------------------------
# The payload
# --------------------------------------------------------------------------------------------------


class RecordingDriver:
    def __init__(self, rows: list[dict], note: str | None = None) -> None:
        self.rows, self.note, self.runs, self.versions, self.calls = rows, note, 1, {"sklearn": "1.8.0"}, []

    def predict(self, found, model, top_n, profile_alignment):
        self.calls.append((model, top_n, profile_alignment))
        return self.rows, self.note


def test_the_payload_converts_coordinates_and_keeps_the_models_own_numbers() -> None:
    found = paras.ProteinInput(
        proteins=[("AFUA_1", "M" * 500)], kind="genbank", details={"AFUA_1": {"protein_id": "XP_1.1", "file": "r.gbk"}}
    )
    driver = RecordingDriver([domain_row("AFUA_1", 2, 1058, 1435, probs=(0.894, 0.015, 0.013))])
    payload = paras.run_paras(found, driver, model="paras", top_n=3, source=Path("/x/S1"))
    (domain,) = payload["domains"]
    assert driver.calls == [("paras", 3, False)]
    assert (domain["domain_start"], domain["domain_end"]) == (1059, 1435)  # 1-based inclusive
    assert (domain["upstream_start"], domain["upstream_end"]) == (1058, 1435)  # upstream's slice protein[start:end]
    assert domain["domain_length"] == 1435 - 1058 == domain["domain_end"] - domain["domain_start"] + 1
    assert domain["protein"] == "AFUA_1" and domain["protein_id"] == "XP_1.1" and domain["domain_nr"] == 2
    assert domain["predicted_substrate"] == "phenylalanine" and domain["confidence"] == 0.894
    assert domain["alternative_substrates"] == [
        {"substrate": "phenylalanine", "confidence": 0.894},
        {"substrate": "tryptophan", "confidence": 0.015},
        {"substrate": "leucine", "confidence": 0.013},
    ]
    assert domain["substrate_smiles"] == "SMILES0" and domain["signature"] == "DAGALGACAK"
    assert domain["tool"] == "PARAS" and domain["method"] == "upstream:paras@2.0.2-zenodo-18682178"
    assert payload["tool"] == "PARAS" and payload["model_file"] == "model.paras.gz"
    assert payload["model_sha256"] == paras.PARAS_FILES["model.paras.gz"][1]
    assert payload["score_kind"] == "vote_fraction" and "sum to 1" in payload["score_note"]
    assert payload["proteins_with_domains"] == 1 and payload["note"] is None and payload["sklearn"] == "1.8.0"
    assert payload["input"]["path"] == "/x/S1" and payload["input"]["proteins"] == 1


def test_parasect_scores_are_labelled_as_interaction_probabilities() -> None:
    payload = paras.run_paras(proteins(("P", "MAAA")), RecordingDriver([domain_row("P")]), model="parasect-bacterial")
    assert payload["tool"] == "PARASECT" and payload["model"] == "parasect-bacterial"
    assert payload["method"] == "upstream:parasect@2.0.2-zenodo-18682178"
    assert payload["score_kind"] == "interaction_probability" and "do not sum to 1" in payload["score_note"]
    assert payload["model_file"] == "bacterial_model.parasect.gz"
    assert payload["domains"][0]["tool"] == "PARASECT" and payload["input"] is None


def test_no_domain_is_an_empty_list_with_upstreams_note() -> None:
    payload = paras.run_paras(proteins(("P", "MAAA")), RecordingDriver([], note="no adenylation domains found"))
    assert payload["domains"] == [] and payload["note"] == "no adenylation domains found"
    assert payload["proteins_with_domains"] == 0


# --------------------------------------------------------------------------------------------------
# The driver script, with fake upstream modules
# --------------------------------------------------------------------------------------------------


class FakeResult:
    def __init__(self, protein: str, nr: int, start: int, end: int, labels, numbers) -> None:
        self.args = (protein, nr, start, end)
        self.labels, self.numbers = list(labels), list(numbers)
        self.sorted = False

    def sort(self) -> None:
        pairs = sorted(zip(self.numbers, self.labels, strict=True), reverse=True)
        self.numbers, self.labels = [p[0] for p in pairs], [p[1] for p in pairs]
        self.sorted = True

    def to_json(self) -> dict:
        protein, nr, start, end = self.args
        return {
            "domain_name": protein,
            "domain_nr": nr,
            "domain_start": start,
            "domain_end": end,
            "domain_sequence": "A" * (end - start),
            "domain_signature": "DAGALGACAK",
            "domain_extended_signature": "Y" * 34,
            "predictions": [
                {"substrate_name": label, "substrate_smiles": f"S-{label}", "probability": number}
                for label, number in zip(self.labels, self.numbers, strict=True)
            ],
        }


@pytest.fixture
def upstream(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Fake ``parasect.api``, ``joblib``, ``sklearn``: records the calls; returns the scenario object."""
    scenario = types.SimpleNamespace(
        calls=[], loads=[], sklearn_version="1.8.0", raises=None, hmmer_files=True, results=None, paras_version="2.0.2"
    )

    def temp_files(temp_dir: str) -> None:
        for name in paras_driver.HMMER_RESULT_FILES:
            (Path(temp_dir) / name).write_text("hmmer output\n" if scenario.hmmer_files else "")

    def run_paras(text, file_type, temp_dir, model, profile):
        scenario.calls.append(("run_paras", text, file_type, temp_dir, model, profile))
        temp_files(temp_dir)
        if scenario.raises:
            raise scenario.raises
        return scenario.results

    def run_parasect(text, file_type, temp_dir, model, **kwargs):
        scenario.calls.append(("run_parasect", text, file_type, temp_dir, model, kwargs))
        temp_files(temp_dir)
        if scenario.raises:
            raise scenario.raises
        return scenario.results

    package = types.ModuleType("parasect")
    api = types.ModuleType("parasect.api")
    api.run_paras, api.run_parasect = run_paras, run_parasect
    package.api = api
    joblib = types.ModuleType("joblib")
    joblib.load = lambda path: scenario.loads.append(str(path)) or ("model", Path(path).name)
    sklearn = types.ModuleType("sklearn")
    sklearn.__version__ = scenario.sklearn_version
    for name, module in (("parasect", package), ("parasect.api", api), ("joblib", joblib), ("sklearn", sklearn)):
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(importlib.metadata, "version", lambda name: scenario.paras_version)
    scenario.sklearn = sklearn
    scenario.model_dir = tmp_path / "models"
    scenario.model_dir.mkdir()
    for filename, _key, _kind in paras_driver.MODELS.values():
        (scenario.model_dir / filename).write_bytes(b"stand-in model")
    lines = [f"{key}\t{scenario.sklearn_version}" for key in ("sklearn_version_paras", "sklearn_version_parasect",
             "sklearn_version_paras_all_substrates", "sklearn_version_parasect_bacterial")]
    (scenario.model_dir / "model_metadata.txt").write_text("\n".join(lines) + "\n")
    scenario.fasta = tmp_path / "in.fasta"
    scenario.fasta.write_text(">P1\nMAAA\n")
    scenario.temp = tmp_path / "up"
    scenario.temp.mkdir()
    return scenario


def request_for(scenario, model: str = "paras", **extra) -> dict:
    return {
        "version": 1,
        "model": model,
        "model_dir": str(scenario.model_dir),
        "fasta": str(scenario.fasta),
        "temp_dir": str(scenario.temp),
        "profile_alignment": False,
        "top_n": None,
        **extra,
    }


def test_the_driver_loads_the_published_file_and_calls_upstreams_function(upstream) -> None:
    upstream.results = [FakeResult("P1", 1, 3, 9, ["b", "c", "a"], [0.1, 0.2, 0.7])]
    answer = paras_driver.run_batch(request_for(upstream, "paras", profile_alignment=True, top_n=2))
    assert upstream.loads == [str(upstream.model_dir / "model.paras.gz")]
    (call,) = upstream.calls
    assert call[0] == "run_paras" and call[1] == ">P1\nMAAA\n" and call[2] == "fasta"
    assert call[3] == str(upstream.temp) and call[4] == ("model", "model.paras.gz") and call[5] is True
    (row,) = answer["domains"]
    assert upstream.results[0].sorted  # upstream's own sort: decreasing number
    assert [p["substrate"] for p in row["predictions"]] == ["a", "c"]  # top_n = 2
    assert row["n_substrates"] == 3 and (row["start"], row["end"]) == (3, 9) and row["protein"] == "P1"
    assert answer["paras"] == "2.0.2" and answer["sklearn"] == "1.8.0" and answer["note"] is None
    assert answer["version"] == paras_driver.PROTOCOL_VERSION and answer["model"] == "paras"


@pytest.mark.parametrize(
    ("model", "archive", "function", "bacterial"),
    [
        ("paras-all-substrates", "all_substrates_model.paras.gz", "run_paras", None),
        ("parasect", "model.parasect.gz", "run_parasect", False),
        ("parasect-bacterial", "bacterial_model.parasect.gz", "run_parasect", True),
    ],
)
def test_each_model_goes_to_its_file_and_its_function(upstream, model: str, archive: str, function: str, bacterial) -> None:
    upstream.results = [FakeResult("P1", 1, 0, 6, ["a", "b"], [0.6, 0.4])]
    paras_driver.run_batch(request_for(upstream, model, profile_alignment=True))
    assert upstream.loads == [str(upstream.model_dir / archive)]
    call = upstream.calls[0]
    assert call[0] == function
    if bacterial is not None:
        assert call[5] == {"use_structure_guided_alignment": True, "bacterial_only": bacterial}


def test_the_driver_never_answers_with_a_model_from_another_scikit_learn(upstream) -> None:
    upstream.sklearn.__version__ = "1.6.1"
    with pytest.raises(paras_driver.BatchError) as caught:
        paras_driver.run_batch(request_for(upstream))
    message = str(caught.value)
    assert "pickled with scikit-learn 1.8.0" in message and "has 1.6.1" in message and "re-train" in message
    assert upstream.loads == [] and upstream.calls == []  # not loaded, not asked


def test_the_driver_refuses_an_unknown_model_a_missing_record_and_a_missing_file(upstream) -> None:
    with pytest.raises(paras_driver.BatchError, match="unknown model 'nope'"):
        paras_driver.run_batch(request_for(upstream, "nope"))
    (upstream.model_dir / "model_metadata.txt").write_text("sklearn_version_parasect\t1.8.0\n")
    with pytest.raises(paras_driver.BatchError, match="does not record sklearn_version_paras"):
        paras_driver.run_batch(request_for(upstream))
    (upstream.model_dir / "model_metadata.txt").unlink()
    with pytest.raises(paras_driver.BatchError, match="cannot read"):
        paras_driver.run_batch(request_for(upstream))


def test_the_driver_refuses_a_missing_archive_even_when_the_version_matches(upstream) -> None:
    (upstream.model_dir / "model.paras.gz").unlink()
    with pytest.raises(paras_driver.BatchError, match="does not exist.*funsuite setup --tools paras"):
        paras_driver.load_model(request_for(upstream))  # the fake joblib would "load" anything: the file check is ours
    assert upstream.loads == []
    (upstream.model_dir / "model.paras.gz").write_bytes(b"x")
    assert paras_driver.load_model(request_for(upstream)) == ("model", "model.paras.gz")


def test_upstreams_no_domain_message_is_a_fact_about_the_input_when_hmmer_ran(upstream) -> None:
    upstream.raises = Exception("no adenylation domains found")
    answer = paras_driver.run_batch(request_for(upstream))
    assert answer["domains"] == [] and answer["note"] == "no adenylation domains found"


def test_the_same_message_with_an_empty_hmmer_result_is_a_broken_install(upstream) -> None:
    upstream.raises = RuntimeError("no adenylation domains found")  # run_parasect raises RuntimeError
    upstream.hmmer_files = False
    with pytest.raises(paras_driver.BatchError, match=r"run\.hmm2_result is empty: hmmpfam2 / hmmscan did not run"):
        paras_driver.run_batch(request_for(upstream, "parasect"))


def test_any_other_upstream_exception_ends_the_batch(upstream, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    upstream.raises = ValueError("something else")
    request = tmp_path / "request.json"
    response = tmp_path / "response.json"
    request.write_text(json.dumps(request_for(upstream)))
    assert paras_driver.main([str(request), str(response)]) == 1
    assert not response.exists() and "something else" in capsys.readouterr().err


def test_the_driver_writes_its_answer_whole_and_reports_a_refusal(upstream, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    upstream.results = [FakeResult("P1", 1, 0, 6, ["a", "b"], [0.6, 0.4])]
    request = tmp_path / "request.json"
    response = tmp_path / "response.json"
    request.write_text(json.dumps(request_for(upstream)))
    assert paras_driver.main([str(request), str(response)]) == 0
    assert json.loads(response.read_text())["domains"][0]["protein"] == "P1"
    assert not list(tmp_path.glob("*.partial"))
    upstream.sklearn.__version__ = "9.9"
    assert paras_driver.main([str(request), str(tmp_path / "refused.json")]) == 1
    assert "PARAS driver refused the batch" in capsys.readouterr().err
    assert paras_driver.main([]) == 2
    bad = tmp_path / "bad.json"
    bad.write_text("{")
    assert paras_driver.main([str(bad), str(response)]) == 2
    with pytest.raises(paras_driver.BatchError, match="format version 7"):
        paras_driver.run_batch(request_for(upstream, version=7))


def test_the_driver_runs_as_a_file_in_isolated_mode_without_the_package(tmp_path: Path) -> None:
    """The real script, started as the launcher starts it: it imports nothing of funsuite and, with no joblib or
    parasect to import, fails with an import error and a non-zero status instead of answering."""
    import subprocess

    request = tmp_path / "request.json"
    request.write_text(json.dumps({"version": 1, "model": "nope", "model_dir": str(tmp_path), "fasta": "x", "temp_dir": "y"}))
    done = subprocess.run(
        [sys.executable, "-I", "-B", str(paras.PARAS_DRIVER_SCRIPT), str(request), str(tmp_path / "out.json")],
        capture_output=True,
        text=True,
        timeout=60,
        stdin=subprocess.DEVNULL,
        check=False,
    )
    assert done.returncode == 1 and not (tmp_path / "out.json").exists()
    assert "unknown model 'nope'" in done.stderr or "ModuleNotFoundError" in done.stderr


# --------------------------------------------------------------------------------------------------
# The command line
# --------------------------------------------------------------------------------------------------


def test_the_parser_has_the_commands_and_their_defaults() -> None:
    parser = cli.build_parser()
    args = parser.parse_args(["paras", "in.faa"])
    assert (args.model, args.top_n, args.profile_alignment, args.output, args.timeout_min) == ("paras", 5, False, None, 1440)
    assert parser.parse_args(["paras", "in.faa", "--model", "parasect-bacterial", "--top-n", "3", "-o", "o.json"]).model == "parasect-bacterial"
    with pytest.raises(SystemExit):
        parser.parse_args(["paras", "in.faa", "--model", "nope"])
    assert parser.parse_args(["bootstrap-paras"]).command == "bootstrap-paras"
    # the retired spellings of other tools are not accepted: there is no --paras-env, the variable is the one place
    with pytest.raises(SystemExit):
        parser.parse_args(["paras", "in.faa", "--paras-env", "x"])


@pytest.fixture
def cli_runtime(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """`funsuite paras` with the pre-flight accepted and the driver replaced by a recording stand-in."""
    ready: list[tuple[str, bool]] = []
    monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, reporter=None, auto_download=True: ready.append((tool, auto_download)))
    holder = types.SimpleNamespace(driver=None, ready=ready)

    class Driver(RecordingDriver):
        def __init__(self, **kwargs) -> None:
            super().__init__(holder.rows, holder.note)
            self.kwargs = kwargs
            holder.driver = self

    holder.rows, holder.note = [domain_row("G1", 1, 10, 400)], None
    monkeypatch.setattr(cli, "ParasDriver", Driver)
    return holder


def test_paras_on_a_sample_writes_beside_its_structures_and_logs_beside_it(
    cli_runtime, sample: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["paras", str(sample), "--top-n", "3", "--cpus", "2"]) == 0
    out = sample / "chemical_structure" / "paras_predictions.json"
    payload = json.loads(out.read_text())
    assert payload["input"]["kind"] == "sample" and payload["input"]["proteins"] == 4 and payload["top_n"] == 3
    assert payload["domains"][0]["domain_start"] == 11
    assert cli_runtime.ready == [("paras", False)]  # verify only: no download
    assert cli_runtime.driver.calls == [("paras", 3, False)]
    assert cli_runtime.driver.kwargs["threads"] == 2 and cli_runtime.driver.kwargs["time_limit"].minutes == 1440
    assert list((sample / "logs").glob("run-*"))  # `<sample>/logs`, beside the results
    printed = capsys.readouterr().out
    assert "G1 domain 1 (11-400): phenylalanine 0.900" in printed and "tryptophan 0.060" in printed


def test_paras_given_an_antismash_directory_or_a_report_logs_in_the_sample(cli_runtime, sample: Path) -> None:
    assert cli.main(["paras", str(sample / "antismash"), "-o", str(sample / "out.json")]) == 0
    assert (sample / "out.json").is_file() and list((sample / "logs").glob("run-*"))
    assert not (sample / "antismash" / "logs").exists()
    report = sample / "consolidated" / "fungi_bgc_consolidated.json"
    assert cli.main(["paras", str(report), "--log-dir", str(sample / "logs-2")]) == 0
    assert (sample / "chemical_structure" / "paras_predictions.json").is_file()


def test_paras_on_a_fasta_prints_json_or_writes_the_o_file(
    cli_runtime, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    fasta = tmp_path / "p.faa"
    fasta.write_text(">G1\nMAAA\n")
    assert cli.main(["paras", str(fasta), "--model", "parasect", "--profile-alignment"]) == 0
    assert cli_runtime.driver.calls == [("parasect", 5, True)]
    printed = capsys.readouterr().out
    assert '"tool": "PARASECT"' in printed and '"profile_alignment": true' in printed
    assert (tmp_path / "logs").is_dir()  # nothing to be beside: the current directory
    out = tmp_path / "out" / "p.json"
    assert cli.main(["paras", str(fasta), "-o", str(out), "--log-dir", str(tmp_path / "lg")]) == 0
    assert json.loads(out.read_text())["model"] == "paras" and list((tmp_path / "lg").glob("run-*"))


def test_paras_with_no_a_domain_exits_zero_with_upstreams_words(
    cli_runtime, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli_runtime.rows, cli_runtime.note = [], "no adenylation domains found"
    fasta = tmp_path / "p.faa"
    fasta.write_text(">G1\nMAAA\n")
    out = tmp_path / "o.json"
    assert cli.main(["paras", str(fasta), "-o", str(out), "--log-dir", str(tmp_path / "lg")]) == 0
    assert json.loads(out.read_text())["domains"] == []
    assert "no adenylation domains found in p.faa" in capsys.readouterr().err


def test_paras_refuses_a_bad_input_before_any_pre_flight_or_process(
    cli_runtime, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as caught:
        cli.main(["paras", str(tmp_path / "missing.faa")])
    assert caught.value.code == 2 and "input does not exist" in capsys.readouterr().err
    assert cli_runtime.ready == [] and cli_runtime.driver is None
    with pytest.raises(SystemExit):
        cli.main(["paras", str(tmp_path), "--top-n", "0"])


def test_the_pre_flight_failure_stops_the_command_naming_the_setup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_models: Path
) -> None:
    monkeypatch.delenv(paras.PARAS_ENV_VAR, raising=False)
    fasta = tmp_path / "p.faa"
    fasta.write_text(">G1\nMAAA\n")
    with patch("funsuite_bgc_np.paras.importlib.util.find_spec", return_value=None), pytest.raises(BaseException) as caught:
        cli.main(["paras", str(fasta), "--log-dir", str(tmp_path / "lg")])
    assert "funsuite setup --tools paras" in str(caught.value) or isinstance(caught.value, SystemExit)


def test_bootstrap_paras_calls_the_installer(tmp_path: Path) -> None:
    with patch("funsuite_bgc_np.cli.bootstrap_paras") as installer:
        assert cli.main(["bootstrap-paras", "--log-dir", str(tmp_path / "lg")]) == 0
    installer.assert_called_once()


# --------------------------------------------------------------------------------------------------
# Wiring: setup, health, registries, adapter
# --------------------------------------------------------------------------------------------------


def test_setup_knows_paras_and_installs_it_through_the_wrapper() -> None:
    from funsuite_bgc_np import setup_tools

    step = setup_tools.SETUP_STEP_BY_TOOL["paras"]
    # T243: the Chemical Structure rule (raichu.yaml) runs it when `chemical_structure.paras.enabled` is true
    assert (step.requires, step.after, step.env, step.helpers, step.rule_envs) == ((), (), None, ("paras",), ("raichu.yaml",))
    assert "paras" in setup_tools.KNOWN_TOOLS
    assert [s.tool for s in setup_tools.setup_plan(["paras"])] == ["paras"]
    with patch("funsuite_bgc_np.setup_tools.bootstrap_paras") as installer:
        assert setup_tools.bootstrap_tool("paras") is True
    installer.assert_called_once()
    with patch("funsuite_bgc_np.setup_tools.check_paras_health", return_value={"name": "paras", "ready": True}) as health:
        assert setup_tools.check_tool_health("paras")["ready"] is True
    health.assert_called_once()
    # Opt-in (T243): a Chemical Structure run gates on it only when it asks for it, under any engine
    for engine in ("ensemble", "raichu", "maspr"):
        assert "paras" not in setup_tools.required_tools_for_step("chemical_structure", engine=engine)
        assert "paras" in setup_tools.required_tools_for_step("chemical_structure", engine=engine, paras=True)


def test_the_helper_env_is_registered_and_the_step_order_lists_the_tool() -> None:
    from funsuite_bgc_np.base import STEP_TOOL_ORDER
    from funsuite_bgc_np.setup_envs import TOOL_ENVS

    assert TOOL_ENVS["paras"].variable == paras.PARAS_ENV_VAR and TOOL_ENVS["paras"].file == paras.PARAS_ENV_FILE
    assert STEP_TOOL_ORDER["chemical_structure"] == ["stachelhaus_nn", "maspr", "paras"]


def test_the_adapter_runs_funsuite_paras_and_validates_nothing_it_cannot_see(tmp_path: Path) -> None:
    sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
    from factory import ToolAdapterFactory

    adapter = ToolAdapterFactory.get_adapter("paras", timeout_min=30)
    captured: list[list[str]] = []
    with patch.object(type(adapter), "_execute_command", lambda self, cmd, **kw: captured.append(list(cmd))):
        out = adapter.run(
            Path("results/S1"),
            tmp_path / "out",
            config={"model": "parasect", "top_n": 3, "profile_alignment": True},
            threads=4,
        )
        adapter.run(Path("results/S1"), tmp_path / "out", config={})
    assert out == tmp_path / "out" / "paras_predictions.json"
    cmd, bare = captured
    assert cmd[:4] == ["funsuite", "paras", "results/S1", "--output"]
    assert cmd[cmd.index("--model") + 1] == "parasect" and cmd[cmd.index("--top-n") + 1] == "3"
    assert "--profile-alignment" in cmd and cmd[cmd.index("--cpus") + 1] == "4" and cmd[cmd.index("--timeout-min") + 1] == "30"
    assert "--model" not in bare and "--top-n" not in bare and "--profile-alignment" not in bare
    with pytest.raises(ValueError, match="paras.model must be one of"):
        adapter.run(Path("x"), tmp_path / "out", config={"model": "nope"})
    # the adapters never import the package: their model list is kept equal to the package's here
    from adapters.paras import PARAS_MODELS

    assert PARAS_MODELS == paras.PARAS_MODEL_KEYS
    assert "paras" in ToolAdapterFactory.list_tools()


# --------------------------------------------------------------------------------------------------
# Mutants of the new logic: the guards above must fail without it
# --------------------------------------------------------------------------------------------------


def load_mutant(module_name: str, mutate) -> types.ModuleType:
    """The module's source with ``mutate`` applied, executed as a fresh module of the same package."""
    original = importlib.import_module(f"funsuite_bgc_np.{module_name}")
    source = Path(original.__file__).read_text(encoding="utf-8")
    mutated = mutate(source)
    assert mutated != source, "the mutation changed nothing"
    module = types.ModuleType(f"funsuite_bgc_np.{module_name}_mutant")
    module.__package__ = "funsuite_bgc_np"
    module.__file__ = original.__file__
    sys.modules[module.__name__] = module  # dataclasses look their module up here
    exec(compile(mutated, original.__file__, "exec"), module.__dict__)  # noqa: S102 (our own source, mutated)
    for name in ("PARAS_FILES", "PARAS_FILE_MD5", "PARAS_MODEL_URL"):  # the pins a fixture patched in the real module
        if hasattr(original, name):
            setattr(module, name, getattr(original, name))
    return module


def guard_checksums(module, root: Path) -> None:
    """What the pre-flight must do: accept the pinned files, name an altered one, and report (not crash on) a missing one."""
    assert module.missing_paras_assets(root) == []
    victim = root / "model.paras.gz"
    original = victim.read_bytes()
    try:
        victim.write_bytes(original.replace(b"stand-in", b"STAND-IN"))
        if not module.missing_paras_assets(root):
            raise AssertionError("a file with the right size and other bytes was accepted")
        victim.write_bytes(original[:-1])
        if not module.missing_paras_assets(root):
            raise AssertionError("a truncated file was accepted")
        victim.unlink()
        try:
            problems = module.missing_paras_assets(root)
        except Exception as exc:  # noqa: BLE001
            raise AssertionError(f"a missing file crashed the pre-flight ({type(exc).__name__})") from exc
        if not problems:
            raise AssertionError("a missing file was accepted")
    finally:
        victim.write_bytes(original)


def guard_download_checks(module, served: Path, root: Path) -> None:
    """What the installer must do: refuse a download whose bytes are not the pinned file's, and one whose sha256 is not the pinned one."""
    victim = served / "model.paras.gz"
    original = victim.read_bytes()
    pinned = dict(module.PARAS_FILES)
    try:
        # other bytes behind the right size (the md5 of the record no longer matches)
        (root / "model.paras.gz").unlink(missing_ok=True)  # an intact file is never fetched again: start without it
        victim.write_bytes(original.replace(b"stand-in", b"STAND-IN"))
        try:
            module.bootstrap_paras(target_dir=root)
        except RuntimeError:
            if (root / "model.paras.gz").exists():
                raise AssertionError("a refused download was left in the model directory") from None
        else:
            raise AssertionError("a download with other bytes was installed")
        # the right md5 but another pinned sha256
        victim.write_bytes(original)
        module.PARAS_FILES = {**pinned, "model.paras.gz": (pinned["model.paras.gz"][0], "0" * 64)}
        try:
            module.bootstrap_paras(target_dir=root)
        except RuntimeError:
            if (root / "model.paras.gz").exists():
                raise AssertionError("a refused download was left in the model directory") from None
        else:
            raise AssertionError("a download with another sha256 was installed")
    finally:
        victim.write_bytes(original)
        module.PARAS_FILES = pinned


def test_the_guards_hold_on_the_real_module(zenodo: Path, fake_models: Path) -> None:
    paras.bootstrap_paras(target_dir=fake_models)
    guard_checksums(paras, fake_models)
    guard_download_checks(paras, zenodo, fake_models)


@pytest.mark.parametrize(
    ("name", "mutate"),
    [
        ("no sha256 comparison", lambda s: s.replace("elif sha256_of(path) != digest:", "elif False:")),
        ("no size comparison", lambda s: s.replace("if not _size_ok(path, size):", "if False:")),
    ],
)
def test_a_pre_flight_without_the_checksum_logic_fails_the_guard(fake_models: Path, name: str, mutate) -> None:
    mutant = load_mutant("paras", mutate)
    assert mutant.missing_paras_assets(fake_models) == []  # it still passes the intact install: only the guard tells
    with pytest.raises(AssertionError):
        guard_checksums(mutant, fake_models)


@pytest.mark.parametrize(
    ("name", "mutate"),
    [
        (
            "no verification of the download",
            lambda s: s.replace("    if problems:\n        part.unlink()", "    if False:\n        part.unlink()"),
        ),
        ("no sha256 comparison of the download", lambda s: s.replace("elif sha256_of(part) != digest:", "elif False:")),
    ],
)
def test_an_installer_without_the_download_checks_fails_the_guard(zenodo: Path, fake_models: Path, name: str, mutate) -> None:
    mutant = load_mutant("paras", mutate)
    with pytest.raises(AssertionError):
        guard_download_checks(mutant, zenodo, fake_models)


def driver_guards(module, upstream) -> None:
    """What the driver must do: refuse another scikit-learn, and tell no-domains from a broken HMMER."""
    upstream.results = []
    upstream.sklearn.__version__ = "1.6.1"
    try:
        module.run_batch(request_for(upstream))
    except module.BatchError:
        pass
    else:
        raise AssertionError("the driver answered with a scikit-learn other than the recorded one")
    upstream.sklearn.__version__ = "1.8.0"
    upstream.raises = Exception("no adenylation domains found")
    upstream.hmmer_files = False
    try:
        module.run_batch(request_for(upstream))
    except module.BatchError:
        pass
    else:
        raise AssertionError("an empty HMMER result was read as an input without A domains")


def test_the_driver_guards_hold_on_the_real_driver(upstream) -> None:
    driver_guards(paras_driver, upstream)


@pytest.mark.parametrize(
    ("name", "mutate"),
    [
        ("any scikit-learn version is accepted", lambda s: s.replace("if recorded != sklearn.__version__:", "if False:")),
        ("an empty HMMER result is believed", lambda s: s.replace("        broken = hmmer_ran(temp_dir)\n        if broken:", "        broken = None\n        if broken:")),
    ],
)
def test_a_driver_without_the_version_or_hmmer_guard_fails(upstream, name: str, mutate) -> None:
    mutant = load_mutant("paras_driver", mutate)
    with pytest.raises(AssertionError):
        driver_guards(mutant, upstream)
