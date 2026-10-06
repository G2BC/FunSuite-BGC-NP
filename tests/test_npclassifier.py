"""Tests for the NP-Classifier wrapper module (T191): assets, bootstrap and the batch driver.

Upstream is never run here (no TensorFlow, no models): the pre-flight, the installer and the launcher
run against a fake clone whose ``app.py`` is a small stand-in that defines what the driver calls
(``_process_full_classification``, ``classify_structure``, an ``import requests`` and a ``from models
import ClassifyEntity``) and whose ``tensorflow.py`` stands in for the framework, and the driver script
itself runs in a subprocess of the test interpreter. The real run, with the three models and the
helper environment, compared with what the GNPS2 service answered, is
``tests/test_npclassifier_real.py`` (integration).
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from funsuite_bgc_np import npclassifier, npclassifier_driver
from funsuite_bgc_np.consolidation.models import validate_method_label
from funsuite_bgc_np.npclassifier import (
    NPCLASSIFIER_PACKAGES,
    NPClassifierDriver,
    NPClassifierDriverError,
    NPClassifierResult,
    bootstrap_npclassifier,
    check_npclassifier_health,
    missing_npclassifier_assets,
    npclassifier_asset_problems,
    npclassifier_env_python,
    probe_packages,
    run_npclassifier,
    upstream_entry_problem,
    validate_payload,
)
from funsuite_bgc_np.reporting import TimeLimit, ToolTimeoutError

ENDPOINTS = [
    f"http://npclassifier-tf-server:8501/v1/models/{name}:predict" for name in ("SUPERCLASS", "CLASS", "PATHWAY")
]

#: Stand-in for upstream's ``app.py`` (pinned commit): the names the driver calls, the import of
#: ``requests`` it replaces and of ``models`` it stubs, and the three endpoints ``classify_structure``
#: posts to. At import it writes a probe of the process it was imported in to ``$T191_PROBE``.
FAKE_APP = '''\
import json, os, sys
import requests
from models import ClassifyEntity

ENDPOINTS = %(endpoints)r

if os.environ.get("T191_PROBE"):
    with open(os.environ["T191_PROBE"], "w") as handle:
        json.dump({"cwd": os.getcwd(), "path0": sys.path[0], "isolated": sys.flags.isolated,
                   "pid": os.getpid(), "cache": ClassifyEntity.__module__}, handle)
if os.environ.get("T191_CRASH"):
    raise RuntimeError(os.environ["T191_CRASH"])
if os.environ.get("T191_HANG"):
    import time
    time.sleep(300)


def classify_structure(smiles):
    if os.environ.get("T191_PROBE"):
        with open(os.environ["T191_PROBE"] + ".call", "w") as handle:
            handle.write(type(requests).__name__)  # what `requests` is when upstream's function runs
    if smiles == "BAD":
        raise ValueError("cannot parse BAD")
    payload = json.dumps({"instances": [{"input_2048": [0.0] * 4, "input_4096": [1.0] * 4}]})
    answers = {}
    for url in ENDPOINTS:
        response = requests.post(url, data=payload, headers={"content-type": "application/json"})
        answers[url.split("/")[-1].split(":")[0]] = json.loads(response.text)["predictions"][0][0]
    return answers


def _process_full_classification(smiles):
    try:
        ClassifyEntity.get(ClassifyEntity.smiles == smiles)
    except Exception:
        pass
    answers = classify_structure(smiles)
    return {
        "class_results": ["class-%%g" %% answers["CLASS"]],
        "superclass_results": ["super-%%g" %% answers["SUPERCLASS"]] + (["extra"] if smiles == "GLYC" else []),
        "pathway_results": ["path-%%g" %% answers["PATHWAY"]],
        "isglycoside": smiles == "GLYC",
    }
''' % {"endpoints": ENDPOINTS}

#: Stand-in for ``tensorflow``: ``keras.models.load_model`` of a model file named ``NP_classifier_<x>_V1.hdf5``
#: gives a model whose every output is a constant of ``<x>``; the threading setters record the count.
FAKE_TF = """\
import os

__version__ = "0.0-fake"


def _note(kind, count):
    if os.environ.get("T191_THREADS"):
        with open(os.environ["T191_THREADS"], "a") as handle:
            handle.write("%s=%s\\n" % (kind, count))


class _Threading:
    def set_intra_op_parallelism_threads(self, count):
        _note("intra", count)

    def set_inter_op_parallelism_threads(self, count):
        _note("inter", count)


class config:
    threading = _Threading()


class _Output:
    def __init__(self, rows):
        self.rows = rows

    def numpy(self):
        import numpy

        return numpy.array(self.rows)


class _Model:
    input_names = ["input_2048", "input_4096"]

    def __init__(self, value):
        self.value = value

    def __call__(self, batch, training=False):
        assert training is False
        return _Output([[self.value, 0.0] for _ in batch["input_2048"]])


class _Models:
    @staticmethod
    def load_model(path, compile=True):
        assert compile is False
        return _Model({"class": 2.0, "superclass": 1.0, "pathway": 3.0}[os.path.basename(path).split("_")[2]])


class keras:
    models = _Models
"""


def _git(git: str, root: Path, *args: str) -> str:
    res = subprocess.run([git, *args], cwd=root, capture_output=True, text=True, check=True)
    return res.stdout.strip()


def _write_tree(root: Path) -> None:
    """The pinned tree's source files, with the stand-in app and framework."""
    for name in npclassifier.NPCLASSIFIER_SOURCE_FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# fake {name}\n", encoding="utf-8")
    (root / "app.py").write_text(FAKE_APP, encoding="utf-8")
    (root / "tensorflow.py").write_text(FAKE_TF, encoding="utf-8")


def _commit(git: str, root: Path, message: str = "pinned") -> str:
    _git(git, root, "init", "-q")
    _git(git, root, "config", "user.email", "t@example.org")
    _git(git, root, "config", "user.name", "t")
    _git(git, root, "add", "-A")
    _git(git, root, "commit", "-q", "-m", message)
    return _git(git, root, "rev-parse", "HEAD")


MODEL_BYTES = {
    "NP_classifier_class_V1.hdf5": b"c" * 2048,
    "NP_classifier_pathway_V1.hdf5": b"p" * 1024,
    "NP_classifier_superclass_V1.hdf5": b"s" * 512,
}


@pytest.fixture
def fake_clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """A git checkout shaped like the pinned NP-Classifier tree, every size/sha pin pointed at it."""
    git = shutil.which("git")
    if git is None:
        pytest.skip("git not on PATH")
    root = tmp_path / "third_party" / "npclassifier"
    root.mkdir(parents=True)
    _write_tree(root)
    models_dir = root / npclassifier_driver.MODELS_SUBDIR
    models_dir.mkdir(parents=True, exist_ok=True)
    for name, data in MODEL_BYTES.items():
        (models_dir / name).write_bytes(data)
    (root / ".gitignore").write_text("Classifier/models_folder/models/*.hdf5\n", encoding="utf-8")  # as upstream's
    head = _commit(git, root)

    monkeypatch.setenv("FUNSUITE_NPCLASSIFIER_DIR", str(root))
    monkeypatch.delenv("FUNSUITE_NPCLASSIFIER_ENV", raising=False)
    monkeypatch.setattr(npclassifier, "NPCLASSIFIER_PINNED_SHA", head)
    monkeypatch.setattr(
        npclassifier,
        "NPCLASSIFIER_MODELS",
        {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in MODEL_BYTES.items()},
    )
    return SimpleNamespace(root=root, models_dir=models_dir, head=head, git=git)


# ---------------------------------------------------------------------------------------------
# What the pins say
# ---------------------------------------------------------------------------------------------


def test_the_pins_name_the_upstream_commit_and_the_zenodo_models() -> None:
    assert len(npclassifier.NPCLASSIFIER_PINNED_SHA) == 40
    assert npclassifier.NPCLASSIFIER_VERSION == f"{npclassifier.NPCLASSIFIER_PINNED_SHA[:12]}-zenodo-5068687"
    assert npclassifier.NPCLASSIFIER_REPO_URL == "https://github.com/mwang87/NP-Classifier"
    # the file get_models.sh downloads, and the three it holds (upstream's file names)
    assert npclassifier.NPCLASSIFIER_MODELS_ZIP_URL.startswith("https://zenodo.org/record/5068687/files/model.zip")
    assert set(npclassifier.NPCLASSIFIER_MODELS) == set(npclassifier_driver.MODEL_FILES.values())
    assert set(npclassifier_driver.MODEL_FILES) == {"SUPERCLASS", "CLASS", "PATHWAY"}
    for size, digest in npclassifier.NPCLASSIFIER_MODELS.values():
        assert size > 100_000_000 and len(digest) == 64
    assert len(npclassifier.NPCLASSIFIER_MODELS_ZIP_SHA256) == 64 and len(npclassifier.NPCLASSIFIER_MODELS_ZIP_MD5) == 32
    # the endpoints classify_structure posts to are the ones the driver answers, and no other
    for url in ENDPOINTS:
        assert npclassifier_driver.SERVING_URL.match(url)
    assert not npclassifier_driver.SERVING_URL.match("http://npclassifier.gnps2.org/classify?smiles=C")
    assert not npclassifier_driver.SERVING_URL.match("http://npclassifier-tf-server:8501/v1/models/OTHER:predict")


def test_the_provenance_label_is_the_commit_and_the_model_record() -> None:
    result = NPClassifierResult("C", ("P",), ("S",), ("K",), False, tensorflow="2.10.0")
    assert result.method == f"upstream:npclassifier@{npclassifier.NPCLASSIFIER_PINNED_SHA[:12]}-zenodo-5068687"
    assert validate_method_label(result.method) == result.method
    verbatim = result.to_dict()
    assert verbatim["upstream_commit"] == npclassifier.NPCLASSIFIER_PINNED_SHA
    assert verbatim["models"] == sorted(npclassifier.NPCLASSIFIER_MODELS) and verbatim["tensorflow"] == "2.10.0"
    assert not {"endpoint", "retrieved_at", "from_cache"} & set(verbatim)
    assert NPClassifierResult.join(("A", "B")) == "A; B" and NPClassifierResult.join(()) is None


def test_validate_payload_accepts_only_upstreams_four_fields() -> None:
    good = {"pathway_results": ["P"], "superclass_results": [], "class_results": ["K"], "isglycoside": False, "key": "0"}
    assert validate_payload(good) == {
        "pathway_results": ["P"], "superclass_results": [], "class_results": ["K"], "isglycoside": False
    }
    for bad in (
        None,
        [],
        {**good, "isglycoside": "Input_error"},  # upstream's string for an SMILES RDKit cannot parse
        {**good, "isglycoside": 1},
        {**good, "pathway_results": "P"},
        {**good, "class_results": [1]},
        {k: v for k, v in good.items() if k != "class_results"},
    ):
        with pytest.raises((TypeError, ValueError)):
            validate_payload(bad)


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def test_the_asset_root_is_third_party_or_the_strict_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from funsuite_bgc_np import tool_assets

    monkeypatch.delenv("FUNSUITE_NPCLASSIFIER_DIR", raising=False)
    assert npclassifier.npclassifier_root() == (tool_assets.third_party_dir() / "npclassifier").resolve()
    monkeypatch.setenv("FUNSUITE_NPCLASSIFIER_DIR", str(tmp_path / "elsewhere"))
    assert npclassifier.npclassifier_root() == (tmp_path / "elsewhere").resolve()
    assert npclassifier.npclassifier_models_dir() == (tmp_path / "elsewhere" / "Classifier" / "models_folder" / "models").resolve()


def test_npclassifier_env_python_accepts_prefix_or_bin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    prefix = tmp_path / "env"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "bin" / "python").write_text("", encoding="utf-8")
    monkeypatch.setenv("FUNSUITE_NPCLASSIFIER_ENV", str(prefix))
    assert npclassifier_env_python() == prefix / "bin" / "python"
    monkeypatch.setenv("FUNSUITE_NPCLASSIFIER_ENV", str(prefix / "bin"))
    assert npclassifier_env_python() == prefix / "bin" / "python"
    monkeypatch.setenv("FUNSUITE_NPCLASSIFIER_ENV", str(tmp_path / "other"))
    assert npclassifier_env_python() == tmp_path / "other" / "bin" / "python"  # strict: reported missing, never replaced
    monkeypatch.delenv("FUNSUITE_NPCLASSIFIER_ENV")
    with patch("funsuite_bgc_np.npclassifier.importlib.util.find_spec", return_value=object()):
        assert npclassifier_env_python() == Path(sys.executable)  # inside the helper env itself
    for missing in ("tensorflow", "rdkit", "dash"):
        with patch(
            "funsuite_bgc_np.npclassifier.importlib.util.find_spec",
            side_effect=lambda name, _m=missing: None if name == _m else object(),
        ):
            assert npclassifier_env_python() is None, missing


def test_probe_packages_runs_inside_the_given_interpreter() -> None:
    found = probe_packages(Path(sys.executable), {"json": "json", "no_such_module_xyz": "nsm"})
    assert found == {"json": True, "nsm": False}
    assert probe_packages(Path("/no/such/python"), {"json": "json"}) == {"json": False}
    assert {"tensorflow", "rdkit", "dash", "dash_core_components"} <= set(NPCLASSIFIER_PACKAGES)


# ---------------------------------------------------------------------------------------------
# Pre-flight
# ---------------------------------------------------------------------------------------------


def test_assets_ready_then_every_single_failure_is_named(
    fake_clone: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert missing_npclassifier_assets() == []
    assert set(npclassifier_asset_problems()) == set(npclassifier.NPCLASSIFIER_ASSET_KEYS)

    (fake_clone.root / "Classifier" / "prediction_voting.py").unlink()
    (msg,) = npclassifier_asset_problems()["upstream_clone"]
    assert "prediction_voting.py" in msg and "funsuite setup --tools npclassifier" in msg
    (fake_clone.root / "Classifier" / "prediction_voting.py").write_text("# back\n", encoding="utf-8")

    monkeypatch.setattr(npclassifier, "NPCLASSIFIER_PINNED_SHA", "0" * 40)
    (msg,) = npclassifier_asset_problems()["upstream_clone"]
    assert fake_clone.head in msg and "not the pinned" in msg
    monkeypatch.setattr(npclassifier, "NPCLASSIFIER_PINNED_SHA", fake_clone.head)

    # the file the driver imports must define what it calls (read as text, never imported)
    app = fake_clone.root / "app.py"
    app.write_text("import requests\nfrom models import ClassifyEntity\ndef other(): pass\n", encoding="utf-8")
    (msg,) = npclassifier_asset_problems()["upstream_clone"]
    assert "_process_full_classification, classify_structure" in msg and "batch driver" in msg
    assert all(f"the endpoint of {name}" in msg for name in npclassifier_driver.MODEL_FILES)
    app.write_text(FAKE_APP, encoding="utf-8")
    assert npclassifier_asset_problems()["upstream_clone"] == []

    model = fake_clone.models_dir / "NP_classifier_class_V1.hdf5"
    model.write_bytes(b"x" * len(MODEL_BYTES[model.name]))  # same size, other content
    (msg,) = npclassifier_asset_problems()["models"]
    assert "sha256" in msg and model.name in msg
    model.write_bytes(b"short")
    (msg,) = npclassifier_asset_problems()["models"]
    assert "truncated" in msg and "Zenodo record 5068687" in msg
    model.unlink()
    (msg,) = npclassifier_asset_problems()["models"]
    assert "missing or truncated" in msg


def test_a_wrong_asset_root_override_is_named_and_never_replaced(
    fake_clone: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FUNSUITE_NPCLASSIFIER_DIR", str(tmp_path / "nowhere"))
    problems = npclassifier_asset_problems()
    assert all("FUNSUITE_NPCLASSIFIER_DIR names this directory" in msgs[0] for msgs in problems.values())
    assert all(str(tmp_path / "nowhere") in msgs[0] for msgs in problems.values())


def test_a_clone_without_git_metadata_cannot_be_pinned(fake_clone: SimpleNamespace) -> None:
    shutil.rmtree(fake_clone.root / ".git")
    (msg,) = npclassifier_asset_problems()["upstream_clone"]
    assert "not a git checkout" in msg and npclassifier.NPCLASSIFIER_PINNED_SHA in msg


def test_upstream_entry_problem_reads_the_file_without_importing_it(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(FAKE_APP, encoding="utf-8")
    assert upstream_entry_problem(tmp_path) is None
    (tmp_path / "app.py").write_text("raise SystemExit('would run if imported')\n", encoding="utf-8")
    assert "lacks _process_full_classification" in upstream_entry_problem(tmp_path)
    (tmp_path / "app.py").write_text("def (:\n", encoding="utf-8")
    assert "cannot be read as Python" in upstream_entry_problem(tmp_path)
    (tmp_path / "app.py").unlink()
    assert "cannot be read as Python" in upstream_entry_problem(tmp_path)


def test_check_npclassifier_health_reports_env_packages_and_assets(
    fake_clone: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    health = check_npclassifier_health()
    assert health["name"] == "npclassifier" and health["ready"] is False
    assert health["assets"] == {key: True for key in npclassifier.NPCLASSIFIER_ASSET_KEYS}
    assert health["binaries"] == {"npclassifier_env_python": False}
    assert set(NPCLASSIFIER_PACKAGES.values()) <= set(health["packages"])
    # CLAUDE.md: an unset variable names the cause and the remedy (setup, then a fresh activation)
    assert "FUNSUITE_NPCLASSIFIER_ENV" in health["errors"][-1] and "npclassifier.yaml" in health["errors"][-1]
    assert "is not set here" in health["errors"][-1] and "funsuite setup" in health["errors"][-1]

    env = tmp_path / "env"
    (env / "bin").mkdir(parents=True)
    (env / "bin" / "python").write_text("", encoding="utf-8")
    monkeypatch.setenv("FUNSUITE_NPCLASSIFIER_ENV", str(env))
    all_ok = {pip: True for pip in NPCLASSIFIER_PACKAGES.values()}
    with patch("funsuite_bgc_np.npclassifier.probe_packages", return_value=all_ok) as probe:
        health = check_npclassifier_health()
    probe.assert_called_once_with(env / "bin" / "python")
    assert health["ready"] is True and health["errors"] == []
    assert health["binaries"] == {"npclassifier_env_python": True}

    with patch(
        "funsuite_bgc_np.npclassifier.probe_packages", return_value={**all_ok, "tensorflow": False, "dash": False}
    ):
        health = check_npclassifier_health()
    assert health["ready"] is False
    assert "tensorflow, dash" in health["errors"][0] and "npclassifier.yaml" in health["errors"][0]

    monkeypatch.setattr(npclassifier, "NPCLASSIFIER_MODELS", {n: (1, "0" * 64) for n in MODEL_BYTES})
    with patch("funsuite_bgc_np.npclassifier.probe_packages", return_value=all_ok):
        health = check_npclassifier_health()
    assert health["ready"] is False and health["assets"]["models"] is False


def test_setup_tools_route_the_npclassifier_id_to_the_module_check() -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    fake = {"name": "npclassifier", "ready": False, "binaries": {}, "packages": {}, "assets": {}, "errors": ["x"]}
    with patch("funsuite_bgc_np.setup_tools.check_npclassifier_health", return_value=fake) as check:
        assert check_tool_health("npclassifier") is fake
    check.assert_called_once_with()


# ---------------------------------------------------------------------------------------------
# Installation: the clone and the three models, at setup time only
# ---------------------------------------------------------------------------------------------


@pytest.fixture
def local_upstream(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """A local git repository playing github.com/mwang87/NP-Classifier and a local zip playing Zenodo."""
    git = shutil.which("git")
    if git is None:
        pytest.skip("git not on PATH")
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    _write_tree(upstream)
    head = _commit(git, upstream)
    archive = tmp_path / "zenodo" / "model.zip"
    archive.parent.mkdir()
    with zipfile.ZipFile(archive, "w") as bundle:
        for name, data in MODEL_BYTES.items():
            bundle.writestr(name, data)
    data = archive.read_bytes()
    monkeypatch.setattr(npclassifier, "NPCLASSIFIER_REPO_URL", str(upstream))
    monkeypatch.setattr(npclassifier, "NPCLASSIFIER_PINNED_SHA", head)
    monkeypatch.setattr(npclassifier, "NPCLASSIFIER_MODELS_ZIP_URL", archive.as_uri())
    monkeypatch.setattr(npclassifier, "NPCLASSIFIER_MODELS_ZIP_SIZE", len(data))
    monkeypatch.setattr(npclassifier, "NPCLASSIFIER_MODELS_ZIP_MD5", hashlib.md5(data).hexdigest())
    monkeypatch.setattr(npclassifier, "NPCLASSIFIER_MODELS_ZIP_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(
        npclassifier,
        "NPCLASSIFIER_MODELS",
        {name: (len(blob), hashlib.sha256(blob).hexdigest()) for name, blob in MODEL_BYTES.items()},
    )
    target = tmp_path / "third_party" / "npclassifier"
    monkeypatch.setenv("FUNSUITE_NPCLASSIFIER_DIR", str(target))
    return SimpleNamespace(target=target, head=head, archive=archive, upstream=upstream, git=git, data=data)


def test_bootstrap_clones_at_the_pin_downloads_the_models_and_deletes_the_zip(local_upstream: SimpleNamespace) -> None:
    said: list[str] = []
    reporter = SimpleNamespace(initialization=said.append)
    assert bootstrap_npclassifier(reporter=reporter) == local_upstream.target
    assert npclassifier.clone_commit(local_upstream.target) == local_upstream.head
    models = npclassifier.npclassifier_models_dir()
    assert {p.name for p in models.glob("*.hdf5")} == set(MODEL_BYTES)
    assert all((models / name).read_bytes() == data for name, data in MODEL_BYTES.items())
    assert not (models / "models.zip").exists() and not list(models.glob("*.part"))  # the zip is not kept
    assert missing_npclassifier_assets() == []
    assert any("Downloading" in line for line in said) and any("assets ready" in line for line in said)


def test_bootstrap_is_idempotent_and_downloads_nothing_when_ready(local_upstream: SimpleNamespace) -> None:
    bootstrap_npclassifier()
    with (
        patch("funsuite_bgc_np.npclassifier._download_models_zip", side_effect=AssertionError("no download expected")),
        patch("funsuite_bgc_np.npclassifier._git", side_effect=AssertionError("no git call expected")),
    ):
        assert bootstrap_npclassifier() == local_upstream.target


def test_bootstrap_checks_out_the_pinned_commit_and_replaces_a_tampered_model(local_upstream: SimpleNamespace) -> None:
    bootstrap_npclassifier()
    root = local_upstream.target
    _git(local_upstream.git, root, "config", "user.email", "t@example.org")
    _git(local_upstream.git, root, "config", "user.name", "t")
    (root / "README.md").write_text("later\n", encoding="utf-8")
    _git(local_upstream.git, root, "add", "README.md")
    _git(local_upstream.git, root, "commit", "-q", "-m", "later")
    assert npclassifier.clone_commit(root) != local_upstream.head
    assert any("not the pinned" in p for p in missing_npclassifier_assets())
    (npclassifier.npclassifier_models_dir() / "NP_classifier_class_V1.hdf5").write_bytes(b"c" * 2048 + b"!")

    bootstrap_npclassifier()
    assert npclassifier.clone_commit(root) == local_upstream.head
    assert missing_npclassifier_assets() == []


def test_a_download_with_the_wrong_size_md5_or_sha256_is_deleted_and_nothing_is_installed(
    local_upstream: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = local_upstream.target / npclassifier_driver.MODELS_SUBDIR
    for pin, value, wanted in (
        ("NPCLASSIFIER_MODELS_ZIP_SIZE", len(local_upstream.data) + 1, "bytes, not the pinned"),
        ("NPCLASSIFIER_MODELS_ZIP_MD5", "0" * 32, "not the one Zenodo publishes"),
        ("NPCLASSIFIER_MODELS_ZIP_SHA256", "0" * 64, "not the pinned"),
    ):
        with monkeypatch.context() as patched:
            patched.setattr(npclassifier, pin, value)
            with pytest.raises(RuntimeError, match="nothing was installed") as info:
                bootstrap_npclassifier()
        assert wanted in str(info.value), pin
        assert not list(models.glob("*.part")) and not (models / "models.zip").exists()
        assert not list(models.glob("*.hdf5"))


def test_extraction_takes_only_the_three_pinned_members_and_verifies_each(
    local_upstream: SimpleNamespace, tmp_path: Path
) -> None:
    models_dir = tmp_path / "models"
    archive = tmp_path / "evil.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        for name, data in MODEL_BYTES.items():
            bundle.writestr(name, data)
        bundle.writestr("../escaped.txt", b"zip slip")
        bundle.writestr("other/anything.hdf5", b"not a model")
    npclassifier._extract_models(archive, models_dir)
    assert {p.name for p in models_dir.iterdir()} == set(MODEL_BYTES)  # nothing else was extracted
    assert not (tmp_path / "escaped.txt").exists()

    broken = tmp_path / "broken.zip"
    with zipfile.ZipFile(broken, "w") as bundle:
        bundle.writestr("NP_classifier_class_V1.hdf5", b"c" * 2048)
        bundle.writestr("NP_classifier_pathway_V1.hdf5", b"corrupt")
        bundle.writestr("NP_classifier_superclass_V1.hdf5", b"s" * 512)
    shutil.rmtree(models_dir)
    with pytest.raises(RuntimeError, match="NP_classifier_pathway_V1.hdf5 extracted from broken.zip does not match"):
        npclassifier._extract_models(broken, models_dir)
    assert not (models_dir / "NP_classifier_pathway_V1.hdf5").exists() and not list(models_dir.glob("*.part"))

    short = tmp_path / "short.zip"
    with zipfile.ZipFile(short, "w") as bundle:
        bundle.writestr("NP_classifier_class_V1.hdf5", b"c" * 2048)
    with pytest.raises(RuntimeError, match="does not hold NP_classifier_pathway_V1.hdf5"):
        npclassifier._extract_models(short, tmp_path / "models2")


def test_bootstrap_fails_when_the_clone_cannot_be_made_or_an_asset_is_still_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "absent" / "npclassifier"
    monkeypatch.setenv("FUNSUITE_NPCLASSIFIER_DIR", str(root))
    calls: list[list[str]] = []

    def fake_git(args: list[str], cwd: Path | None = None):
        calls.append(args)
        return SimpleNamespace(returncode=1, stderr="offline")

    with patch("funsuite_bgc_np.npclassifier._git", side_effect=fake_git), pytest.raises(RuntimeError, match="Failed to clone"):
        bootstrap_npclassifier()
    assert calls[0][:2] == ["clone", npclassifier.NPCLASSIFIER_REPO_URL]


def test_bootstrap_final_gate_names_what_is_still_wrong(
    fake_clone: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The final gate is what makes `funsuite setup` fail instead of reporting a broken install."""
    (fake_clone.root / "Classifier" / "dict" / "index_v1.json").unlink()
    with (
        patch("funsuite_bgc_np.npclassifier._download_models_zip", side_effect=AssertionError("no download expected")),
        pytest.raises(RuntimeError, match="NP-Classifier bootstrap incomplete"),
    ):
        bootstrap_npclassifier()


# ---------------------------------------------------------------------------------------------
# The batch driver: upstream's function called in-process, no server, no port, no cache
# ---------------------------------------------------------------------------------------------


def _driver(fake_clone: SimpleNamespace, **kwargs) -> NPClassifierDriver:
    """A driver whose "helper environment" is the test interpreter and whose clone is the fake one."""
    return NPClassifierDriver(root=fake_clone.root, python=Path(sys.executable), **kwargs)


@pytest.fixture
def probes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Where the stand-ins of upstream's module and ``tensorflow`` record what they saw."""
    probe, threads = tmp_path / "probe.json", tmp_path / "threads.txt"
    monkeypatch.setenv("T191_PROBE", str(probe))
    monkeypatch.setenv("T191_THREADS", str(threads))
    return SimpleNamespace(probe=probe, threads=threads)


def test_the_driver_classifies_a_batch_in_one_process_by_calling_upstreams_function(
    fake_clone: SimpleNamespace, probes: SimpleNamespace
) -> None:
    lines: list[str] = []
    driver = _driver(fake_clone, threads=3, on_line=lines.append)
    results, failures = driver.classify_many(["CCO", "BAD", "GLYC", "CCO", " "])
    assert failures == [
        {
            "stage": "npclassifier",
            "smiles": "BAD",
            "message": "upstream NP-Classifier raised on this SMILES: ValueError: cannot parse BAD",
        }
    ]
    assert list(results) == ["CCO", "GLYC"]  # unique, in first-seen order; the blank is not asked
    cco, glyc = results["CCO"], results["GLYC"]
    # every value came from upstream's function, which got its predictions from the (fake) models
    assert (cco.pathway_results, cco.superclass_results, cco.class_results) == (("path-3",), ("super-1",), ("class-2",))
    assert cco.isglycoside is False and glyc.isglycoside is True and glyc.superclass_results == ("super-1", "extra")
    assert cco.tensorflow == "0.0-fake" and cco.method.startswith("upstream:npclassifier@")
    assert driver.runs == 1  # one process: the models load once for the whole batch
    assert [line.split(":")[0] for line in lines] == ["NPClassifier 1/3", "NPClassifier 2/3", "NPClassifier 3/3"]
    assert "cannot parse BAD" in lines[1]
    # what the process looked like: upstream imported from the clone (its relative paths resolve
    # there), in isolated mode, its cache stubbed and its transport the in-process model server
    probe = json.loads(probes.probe.read_text(encoding="utf-8"))
    assert Path(probe["cwd"]).resolve() == fake_clone.root.resolve()
    assert Path(probe["path0"]).resolve() == fake_clone.root.resolve()
    assert probe["isolated"] == 1 and probe["pid"] != os.getpid()
    assert not list(fake_clone.root.rglob("__pycache__"))  # the clone stays as git left it (-B)
    assert Path(str(probes.probe) + ".call").read_text(encoding="utf-8") == "ModelServer"  # `requests`, replaced
    assert probe["cache"] == "__main__"  # upstream's `models` is the driver's stub, not upstream's SQLite file
    assert probes.threads.read_text(encoding="utf-8").split() == ["intra=3", "inter=3"]
    assert driver.classify_many([]) == ({}, []) and driver.runs == 1  # nothing to ask, no process


def test_a_wildcard_smiles_is_never_given_to_upstream(fake_clone: SimpleNamespace, probes: SimpleNamespace) -> None:
    """T113 / decision 19: a fragment is withheld by the wrapper, not classified, and costs no process."""
    driver = _driver(fake_clone)
    results, failures = driver.classify_many(["OC(=O)C[*]"])
    assert results == {} and driver.runs == 0 and not probes.probe.exists()
    (failure,) = failures
    assert failure["withheld"] is True and failure["message"].endswith("; it was not given to NP-Classifier")
    assert failure["message"].startswith("incomplete structure")
    results, failures = driver.classify_many(["OC(=O)C[*]", "CCO"])
    assert list(results) == ["CCO"] and [f["smiles"] for f in failures] == ["OC(=O)C[*]"] and driver.runs == 1


def test_the_driver_command_runs_a_file_by_path_and_has_no_server_in_it(
    fake_clone: SimpleNamespace, probes: SimpleNamespace
) -> None:
    started: list[dict] = []
    real_popen = subprocess.Popen

    def recording(cmd, **kwargs):
        started.append({"cmd": list(cmd), **kwargs})
        return real_popen(cmd, **kwargs)

    with patch("funsuite_bgc_np.npclassifier.subprocess.Popen", side_effect=recording):
        _driver(fake_clone).classify_many(["CCO"])
    (call,) = [c for c in started if str(npclassifier.NPCLASSIFIER_DRIVER_SCRIPT) in c["cmd"]]
    cmd = call["cmd"]
    assert cmd[:4] == [sys.executable, "-I", "-B", str(npclassifier.NPCLASSIFIER_DRIVER_SCRIPT)]
    assert Path(cmd[4]).name == "request.json" and Path(cmd[5]).name == "response.json"
    assert not any("--port" in part or part.startswith("http") for part in cmd)
    assert Path(call["cwd"]) == fake_clone.root
    assert call["stdin"] == subprocess.DEVNULL  # a driver reads its request from a file (T117)
    assert call["start_new_session"] is True  # the time limit kills the whole group
    assert call["env"]["PATH"].split(os.pathsep)[0] == str(Path(sys.executable).parent)
    assert "PYTHONPATH" not in call["env"] and call["env"]["TF_CPP_MIN_LOG_LEVEL"] == "2"


def test_the_driver_file_imports_nothing_of_the_package_and_opens_no_connection() -> None:
    """funsuite-npclassifier carries no funsuite package: the driver is a file run by path (stdlib,
    numpy, tensorflow, upstream's module), and nothing in it can reach a network."""
    source = Path(npclassifier_driver.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    top_level = {
        alias.name.split(".")[0] for node in tree.body if isinstance(node, ast.Import) for alias in node.names
    } | {node.module.split(".")[0] for node in tree.body if isinstance(node, ast.ImportFrom) and node.module}
    assert top_level <= set(sys.stdlib_module_names)
    assert not any(isinstance(node, ast.ImportFrom) and node.level for node in ast.walk(tree))
    deferred = {
        alias.name
        for func in ast.walk(tree)
        if isinstance(func, ast.FunctionDef)
        for node in ast.walk(func)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert deferred == {"numpy", "tensorflow", "types"}
    assert not {"urllib", "socket", "http", "requests", "ssl"} & ({alias for alias in top_level} | deferred)


def test_the_model_server_answers_only_the_three_endpoints_and_never_opens_a_socket(
    fake_clone: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    import socket

    monkeypatch.syspath_prepend(str(fake_clone.root))  # the stand-in tensorflow
    monkeypatch.delitem(sys.modules, "tensorflow", raising=False)

    def no_socket(*args, **kwargs):
        raise AssertionError("the model server opened a socket")

    monkeypatch.setattr(socket, "socket", no_socket)
    server = npclassifier_driver.ModelServer(fake_clone.models_dir, threads=2)
    body = json.dumps({"instances": [{"input_2048": [0.0] * 4, "input_4096": [1.0] * 4}] * 2})
    answer = server.post(ENDPOINTS[1], data=body, headers={"content-type": "application/json"})
    assert json.loads(answer.text) == {"predictions": [[2.0, 0.0], [2.0, 0.0]]}  # CLASS model, one row per instance
    assert json.loads(server.post(ENDPOINTS[0], data=body).text)["predictions"][0][0] == 1.0  # SUPERCLASS
    assert json.loads(server.post(ENDPOINTS[2], data=body).text)["predictions"][0][0] == 3.0  # PATHWAY
    assert server.calls == 3 and server.tensorflow_version == "0.0-fake"
    for url in (
        "https://npclassifier.gnps2.org/classify?smiles=C",
        "http://npclassifier-tf-server:8501/v1/models/OTHER:predict",
        "http://localhost:8501/v1/models/CLASS:predict",
    ):
        with pytest.raises(ConnectionError, match="answers only TensorFlow Serving predict calls in-process"):
            server.post(url, data=body)
    with pytest.raises(ConnectionError):
        server.post(ENDPOINTS[0], data=body, timeout=5)  # an option a real transport would take


def test_the_stub_cache_never_hits_and_stores_nothing() -> None:
    cache = npclassifier_driver._empty_cache_module()
    entity = cache.ClassifyEntity
    with pytest.raises(LookupError, match="no response cache"):
        entity.get(entity.smiles == "CCO")
    assert entity.create(smiles="CCO", classification_json="{}") is None


def test_a_driver_that_fails_fails_the_batch_loudly_never_as_no_class(
    fake_clone: SimpleNamespace, probes: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("T191_CRASH", "models cannot be loaded")
    lines: list[str] = []
    results, failures = _driver(fake_clone, log=npclassifier.logger).classify_many(["CCO", "GLYC"])
    assert results == {}
    assert [f["smiles"] for f in failures] == ["CCO", "GLYC"]
    assert all("not classified: npclassifier_driver.py exited with 1 before answering" in f["message"] for f in failures)
    assert all("models cannot be loaded" in f["message"] for f in failures)  # upstream's traceback comes back
    assert not lines and all("withheld" not in f for f in failures)


def test_a_driver_past_its_time_limit_is_killed(
    fake_clone: SimpleNamespace, probes: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("T191_HANG", "1")
    limit = TimeLimit.fixed("the NP-Classifier driver", 2, "--timeout-min, or timeouts.npclassifier in config/config.yaml")
    with pytest.raises(ToolTimeoutError, match="timeouts.npclassifier"):
        _driver(fake_clone, time_limit=limit).classify_many(["CCO"])
    probe = json.loads(probes.probe.read_text(encoding="utf-8"))
    with pytest.raises(ProcessLookupError):
        os.kill(probe["pid"], 0)  # the process (group) is gone


def test_the_driver_refuses_to_start_without_env_or_assets(
    fake_clone: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(NPClassifierDriverError, match="FUNSUITE_NPCLASSIFIER_ENV"):
        NPClassifierDriver(root=fake_clone.root, python=tmp_path / "nope")._run(["CCO"])
    results, failures = NPClassifierDriver(root=fake_clone.root, python=tmp_path / "nope").classify_many(["CCO"])
    assert results == {} and "FUNSUITE_NPCLASSIFIER_ENV" in failures[0]["message"]
    monkeypatch.setattr(npclassifier, "NPCLASSIFIER_MODELS", {n: (1, "0" * 64) for n in MODEL_BYTES})
    with pytest.raises(NPClassifierDriverError, match="model missing or truncated"):
        _driver(fake_clone)._run(["CCO"])


def test_an_answer_that_breaks_the_contract_is_a_driver_error_not_a_refusal() -> None:
    driver = NPClassifierDriver(python="/not/used")
    four = {"pathway_results": ["P"], "superclass_results": [], "class_results": [], "isglycoside": False}
    good = {"answers": [{"key": "0", **four}, {"key": "1", "error": "ArgumentError: x"}], "tensorflow": "2.10.0"}
    answers = driver._answers(["a", "b"], good)
    assert answers == [four, "ArgumentError: x"] and driver.tensorflow == "2.10.0"
    for bad in (
        None,
        {"answers": "nope"},
        {"answers": [{"key": "0", **four}]},  # one answer short
        {"answers": [{"key": "1", **four}, {"key": "0", "error": "x"}]},  # out of order
        {"answers": [{"key": "0", **{**four, "isglycoside": "Input_error"}}, {"key": "1", "error": "x"}]},
        {"answers": [{"key": "0", "pathway_results": "P"}, {"key": "1", "error": "x"}]},
        {"answers": [{"key": "0"}, {"key": "1", "error": "x"}]},
    ):
        with pytest.raises(NPClassifierDriverError):
            driver._answers(["a", "b"], bad)


def test_the_driver_script_calls_upstream_and_returns_its_exception_text(tmp_path: Path) -> None:
    """``run_batch`` / ``main`` on a stand-in module: upstream's exception is data about that SMILES for
    anything it raises while classifying; a failure of the whole batch ends it."""
    calls: list[str] = []

    def classify(smiles: str):
        calls.append(smiles)
        if smiles == "BAD":
            raise TypeError("Python argument types in\n    rdkit.Chem.rdmolops.AddHs(NoneType)\ndid not match")
        return {
            "class_results": ["K"],
            "superclass_results": ("S",),
            "pathway_results": ["P"],
            "isglycoside": True,
        }

    upstream = SimpleNamespace(_process_full_classification=classify)
    request = {"queries": [{"key": "a", "smiles": "CCO"}, {"key": "b", "smiles": "BAD"}]}
    answer = npclassifier_driver.run_batch(request, upstream=upstream)
    assert answer["answers"] == [
        {"key": "a", "pathway_results": ["P"], "superclass_results": ["S"], "class_results": ["K"], "isglycoside": True},
        {"key": "b", "error": "TypeError: Python argument types in rdkit.Chem.rdmolops.AddHs(NoneType) did not match"},
    ]
    assert calls == ["CCO", "BAD"]

    req, resp = tmp_path / "req.json", tmp_path / "resp.json"
    req.write_text(json.dumps(request), encoding="utf-8")
    assert npclassifier_driver.main([str(req), str(resp)], upstream=upstream) == 0
    assert json.loads(resp.read_text(encoding="utf-8"))["answers"][1]["key"] == "b"
    assert not (tmp_path / "resp.json.partial").exists()

    resp.unlink()
    with patch.object(npclassifier_driver, "run_batch", side_effect=RuntimeError("models cannot be loaded")):
        assert npclassifier_driver.main([str(req), str(resp)], upstream=upstream) == 1  # the batch fails: no answer
    assert not resp.exists()
    assert npclassifier_driver.main([str(req)], upstream=upstream) == 2
    assert npclassifier_driver.main([str(tmp_path / "missing.json"), str(resp)], upstream=upstream) == 2


def test_numpy_values_of_upstreams_answer_become_plain_json() -> None:
    import numpy

    assert npclassifier_driver._plain(numpy.array(["a", "b"])) == ["a", "b"]
    assert npclassifier_driver._plain([numpy.str_("x"), ("y",)]) == ["x", ["y"]]
    assert npclassifier_driver._plain(numpy.bool_(True)) is True
    assert npclassifier_driver._plain(None) is None and npclassifier_driver._plain(object).startswith("<class")


def test_run_npclassifier_payload_names_the_pinned_code_and_the_runs(fake_clone: SimpleNamespace, probes: SimpleNamespace) -> None:
    driver = _driver(fake_clone)
    payload = run_npclassifier(["CCO", "CCO", "BAD", "OC(=O)C[*]"], driver)
    assert payload["tool"] == "npclassifier" and payload["driver_runs"] == 1
    assert payload["upstream_commit"] == npclassifier.NPCLASSIFIER_PINNED_SHA
    assert payload["model_record"] == "zenodo-5068687" and payload["models"] == sorted(npclassifier.NPCLASSIFIER_MODELS)
    assert payload["method"] == npclassifier.upstream_method("npclassifier", npclassifier.NPCLASSIFIER_VERSION)
    assert [r["smiles"] for r in payload["results"]] == ["CCO"]
    assert [(f["smiles"], f.get("withheld", False)) for f in payload["failures"]] == [("OC(=O)C[*]", True), ("BAD", False)]
    assert not {"endpoint", "requests_sent", "cache_hits"} & set(payload)


# ---------------------------------------------------------------------------------------------
# No service, no network
# ---------------------------------------------------------------------------------------------


def test_nothing_of_the_classification_path_imports_urllib_or_names_the_service() -> None:
    """T191: the REST client is gone. ``urllib`` appears in ``npclassifier.py`` only in the installer's
    download of the Zenodo zip (``_download_models_zip``, run by `funsuite setup`), and no source file
    names ``gnps2.org`` outside a comment or docstring that says it was removed."""
    package = Path(npclassifier.__file__).parent
    tree = ast.parse(Path(npclassifier.__file__).read_text(encoding="utf-8"))
    uses = {
        func.name
        for func in ast.walk(tree)
        if isinstance(func, ast.FunctionDef)
        for node in ast.walk(func)
        if isinstance(node, ast.Name) and node.id == "urllib"
    }
    assert uses == {"_download_models_zip"}
    for module in (npclassifier_driver, ):
        assert "urllib" not in Path(module.__file__).read_text(encoding="utf-8")
    offenders = []
    for path in sorted(package.rglob("*.py")):
        module = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = {
            id(node.body[0].value)
            for node in ast.walk(module)
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef))
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
        }
        for node in ast.walk(module):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and "gnps2.org" in node.value
                and id(node) not in docstrings
            ):
                offenders.append(f"{path.name}: {node.value[:80]!r}")  # a docstring may say what was removed
    assert offenders == []
    removed = ("DEFAULT_ENDPOINT", "NPClassifierClient", "NPClassifierConfig", "urllib_transport", "parse_classify_response")
    assert [name for name in removed if hasattr(npclassifier, name)] == []
