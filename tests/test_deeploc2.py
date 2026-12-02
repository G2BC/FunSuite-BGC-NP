"""Tests for the DeepLoc 2.1 wrapper (T293, decision 40): spec, pre-flight, ESM-1b fetch, input, driver, CLI.

DeepLoc 2.1 is licensed (DTU Health Tech) and never in the repository: every package here is a synthetic
stand-in written by the test (its layout, a few bytes per file, a ``DeepLoc2/deeploc2.py`` whose ``main`` writes
a made-up table), the ESM-1b weights are stand-in files whose size and sha256 replace the pinned ones and are
"downloaded" from ``file://`` URLs, and torch is a fake module. The real run (the user's copy installed in
``third_party/deeploc2``, the ``funsuite-deeploc2`` environment, the package's own reference output reproduced
with the network denied) is recorded in the T293 card.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import types
from pathlib import Path

import pytest
import yaml

from env_spec_testkit import pinned_pypi_packages, script_of
from funsuite_bgc_np import cli, deeploc2, deeploc2_driver, licensed_tools
from funsuite_bgc_np.consolidation.models import validate_method_label
from funsuite_bgc_np.reporting import TimeLimit, ToolTimeoutError
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.setup_tools import check_tool_health

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing reaches the network: the ESM-1b fetch is driven through file:// URLs."""
    import socket

    def refuse(*args, **kwargs):
        raise AssertionError("a unit test of the DeepLoc 2.1 wrapper opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


STAND_IN_MAIN = '''
import json, os
from pathlib import Path


def main(args):
    """Stand-in for upstream's main: records its arguments and writes the table the test asked for."""
    out = Path(args.output)
    (out.parent / "args.json").write_text(json.dumps(vars(args)))
    (out / "results_20260101-000000.csv").write_text(os.environ.get("T293_TABLE", ""))
'''


def make_deeploc2(parent: Path, *, readme: str = "DeepLoc 2.1\n===========\n") -> Path:
    """A synthetic DeepLoc 2.1 package in the layout of DTU's archive (no upstream code or weight)."""
    package = parent / "deeploc2_package"
    for name in licensed_tools.DEEPLOC2.required:
        path = package / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# stand-in {name}\n")
    (package / "DeepLoc2" / "__init__.py").write_text("")
    (package / "DeepLoc2" / "deeploc2.py").write_text(STAND_IN_MAIN)
    (package / "README.md").write_text(readme)
    (package / "deeploc-2.1_license.txt").write_text("stand-in licence\n")
    return package


def table(*rows: tuple[str, str, str, str, list[float]]) -> str:
    """A table in upstream's format: the header and one line per protein (made-up numbers)."""
    lines = [",".join(deeploc2.UPSTREAM_HEADER)]
    for name, localizations, signals, membranes, numbers in rows:
        lines.append(",".join([name, localizations, signals, membranes, *map(str, numbers)]))
    return "\n".join(lines) + "\n"


NUMBERS_A = [0.1, 0.2, 0.9, 0.05, 0.1, 0.01, 0.7, 0.3, 0.2, 0.0, 0.3, 0.06, 0.1, 0.8]
NUMBERS_B = [0.6, 0.55, 0.01, 0.02, 0.1, 0.0, 0.02, 0.03, 0.04, 0.05, 0.2, 0.1, 0.1, 0.9]


def proteins(*pairs: tuple[str, str]) -> deeploc2.DeepLoc2Input:
    return deeploc2.DeepLoc2Input(proteins=list(pairs), path=Path("/in.fasta"))


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A fresh checkout's ``third_party/`` and a torch hub cache under ``tmp_path``."""
    import funsuite_bgc_np.tool_assets as tool_assets

    base = tmp_path / "checkout" / "third_party"
    monkeypatch.setattr(tool_assets, "third_party_dir", lambda: base)
    monkeypatch.setenv("TORCH_HOME", str(tmp_path / "torch"))
    return base


@pytest.fixture
def esm_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    """Stand-in ESM-1b files: their pins replace the real ones, their URLs are file:// URLs."""
    served = tmp_path / "served"
    served.mkdir()
    contents = {name: f"stand-in {name}\n".encode() for name in deeploc2.ESM1B_FILES}
    pins, urls = {}, {}
    for name, data in contents.items():
        (served / name).write_bytes(data)
        pins[name] = (len(data), hashlib.sha256(data).hexdigest())
        urls[name] = (served / name).as_uri()
    monkeypatch.setattr(deeploc2, "ESM1B_FILES", pins)
    monkeypatch.setattr(deeploc2, "ESM1B_URLS", urls)
    return contents


@pytest.fixture
def fake_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    prefix = tmp_path / "envs" / "funsuite-deeploc2"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "bin" / "python").symlink_to(sys.executable)
    monkeypatch.setenv(deeploc2.DEEPLOC2_ENV_VAR, str(prefix))
    return prefix


def healthy_probes(monkeypatch: pytest.MonkeyPatch, **versions: str | None) -> None:
    monkeypatch.setattr(deeploc2, "module_status", lambda python, modules: {dist: True for dist in modules.values()})
    pins = {**deeploc2.DEEPLOC2_PINS, **{k.replace("_", "-"): v for k, v in versions.items()}}
    monkeypatch.setattr(deeploc2, "distribution_version", lambda python, dist: pins.get(dist))


# --------------------------------------------------------------------------------------------------
# Spec, pins and labels
# --------------------------------------------------------------------------------------------------


def test_the_environment_spec_pins_the_stack_the_code_checks() -> None:
    spec = TOOL_ENVS["deeploc2"]
    assert (spec.name, spec.file, spec.variable) == ("funsuite-deeploc2", "workflow/envs/deeploc2.yaml", "FUNSUITE_DEEPLOC2_ENV")
    assert spec.licensed and not spec.carries_funsuite and not spec.rosetta
    data = yaml.safe_load((REPO_ROOT / spec.file).read_text())
    conda = {str(d).split("=")[0]: str(d).split("=", 1)[1] for d in data["dependencies"] if isinstance(d, str) and "=" in str(d)}
    assert not [d for d in data["dependencies"] if isinstance(d, dict)], "no pip: section: fair-esm is in the post-deploy script"
    assert conda["pytorch"] == deeploc2.DEEPLOC2_PINS["torch"]
    assert conda["pytorch-lightning"] == deeploc2.DEEPLOC2_PINS["pytorch-lightning"]
    assert pinned_pypi_packages(spec.file) == {"fair-esm": deeploc2.DEEPLOC2_PINS["fair-esm"]}
    assert int(conda["setuptools"].split(".")[0]) < 81  # upstream reads its files with pkg_resources
    script = script_of(spec.file).read_text(encoding="utf-8")
    assert "DeepLoc" not in script.split("set -eu", 1)[1] and " -e " not in script  # the licensed package is never installed, and nor is the funsuite package


def test_the_labels_and_the_refusal_say_what_runs() -> None:
    assert deeploc2.DEEPLOC2_METHOD == "upstream:deeploc@2.1" == validate_method_label(deeploc2.DEEPLOC2_METHOD)
    assert deeploc2.DEEPLOC2_MODEL == "Fast" and deeploc2.DEEPLOC2_MODELS == ("Fast", "Accurate")
    assert "downloads its weights from Hugging Face" in deeploc2.ACCURATE_REFUSAL
    assert len(deeploc2.UPSTREAM_HEADER) == 4 + 10 + 4
    assert set(deeploc2.ESM1B_URLS) == set(deeploc2.ESM1B_FILES)
    for name, (size, digest) in deeploc2.ESM1B_FILES.items():
        assert size > 0 and len(digest) == 64 and deeploc2.ESM1B_URLS[name].startswith("https://dl.fbaipublicfiles.com/fair-esm/")
    assert licensed_tools.DEEPLOC2.version_prefix == deeploc2.DEEPLOC2_VERSION


def test_nothing_downloads_at_run_time_in_the_driver() -> None:
    """The driver never imports a downloader and never calls from_pretrained: the network it could reach is
    fair-esm's (blocked by the files being there) and Hugging Face's (offline variables, Accurate refused)."""
    text = Path(deeploc2_driver.__file__).read_text()
    for forbidden in ("urllib", "requests", "from_pretrained", "load_model_and_alphabet", "hf_hub_download"):
        assert forbidden not in text.split('"""', 2)[2], forbidden


# --------------------------------------------------------------------------------------------------
# Pre-flight and installation
# --------------------------------------------------------------------------------------------------


def test_absent_it_is_optional_and_nothing_else_is_probed(checkout: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(deeploc2, "module_status", lambda *a: pytest.fail("probed an environment"))
    health = check_tool_health("deeploc2")
    assert health["ready"] is False and health["optional"] is True
    assert health["errors"][0].startswith("not chosen at setup: no choice is recorded for DeepLoc 2.1. It is licensed")


def test_ready_with_the_copy_the_environment_and_esm1b(
    checkout: Path, esm_files, fake_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    licensed_tools.install_package("deeploc2", make_deeploc2(tmp_path / "dl"), say=lambda _m: None)
    deeploc2.fetch_esm1b()
    healthy_probes(monkeypatch)
    health = check_tool_health("deeploc2")
    assert health["ready"] is True, health["errors"]
    assert health["version"] == "2.1" and health["versions"] == deeploc2.DEEPLOC2_PINS
    assert health["assets"] == {"package": True, "esm1b_weights": True}


def test_each_missing_part_is_named(
    checkout: Path, esm_files, fake_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    licensed_tools.install_package("deeploc2", make_deeploc2(tmp_path / "dl"), say=lambda _m: None)
    healthy_probes(monkeypatch)
    health = check_tool_health("deeploc2")  # no ESM-1b in the hub cache
    assert health["ready"] is False and "ESM-1b file missing or truncated in the torch hub cache" in health["errors"][0]
    assert str(tmp_path / "torch" / "hub" / "checkpoints") in health["errors"][0]
    deeploc2.fetch_esm1b()
    healthy_probes(monkeypatch, torch="2.6.0")
    health = check_tool_health("deeploc2")
    assert health["ready"] is False and "torch 2.6.0 in the DeepLoc 2.1 helper environment" in health["errors"][0]
    monkeypatch.setenv(deeploc2.DEEPLOC2_ENV_VAR, str(tmp_path / "nowhere"))
    health = check_tool_health("deeploc2")
    assert health["ready"] is False and "helper environment not configured" in health["errors"][0]
    monkeypatch.delenv(deeploc2.DEEPLOC2_ENV_VAR)
    monkeypatch.setattr(deeploc2.importlib.util, "find_spec", lambda name: None)
    assert "FUNSUITE_DEEPLOC2_ENV" in check_tool_health("deeploc2")["errors"][0]


def test_a_readme_of_another_version_is_refused(checkout: Path, tmp_path: Path) -> None:
    with pytest.raises(licensed_tools.LicensedPackageError, match="states version 2.0; FunSuite wraps DeepLoc 2.1"):
        licensed_tools.install_package("deeploc2", make_deeploc2(tmp_path / "dl", readme="DeepLoc 2.0\n"), say=lambda _m: None)


def test_the_esm1b_fetch_verifies_and_is_idempotent(checkout: Path, esm_files, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hub = deeploc2.fetch_esm1b()
    assert hub == tmp_path / "torch" / "hub" / "checkpoints"
    assert {p.name: p.read_bytes() for p in hub.iterdir()} == esm_files
    monkeypatch.setattr(deeploc2, "_download_file", lambda *a, **k: pytest.fail("downloaded an intact file again"))
    deeploc2.fetch_esm1b()
    assert deeploc2.esm1b_problems(deep=True) == []


def test_a_download_that_is_not_the_pinned_file_is_deleted(checkout: Path, esm_files, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = next(iter(deeploc2.ESM1B_FILES))
    size, _digest = deeploc2.ESM1B_FILES[name]
    monkeypatch.setitem(deeploc2.ESM1B_FILES, name, (size, "0" * 64))
    with pytest.raises(RuntimeError, match="not the pinned"):
        deeploc2.fetch_esm1b()
    hub = tmp_path / "torch" / "hub" / "checkpoints"
    assert not (hub / name).exists() and not (hub / f"{name}.part").exists()


def test_bootstrap_installs_the_copy_and_the_weights_and_refuses_nothing_to_install(
    checkout: Path, esm_files, tmp_path: Path
) -> None:
    with pytest.raises(licensed_tools.LicensedPackageError, match="DeepLoc 2.1 is not installed"):
        deeploc2.bootstrap_deeploc2(None)
    root = deeploc2.bootstrap_deeploc2(make_deeploc2(tmp_path / "dl"))
    assert root == checkout / "deeploc2" and (root / licensed_tools.MANIFEST_NAME).is_file()
    assert deeploc2.esm1b_problems(deep=True) == []
    deeploc2.bootstrap_deeploc2(None)  # installed: verified, nothing copied


# --------------------------------------------------------------------------------------------------
# Input and results
# --------------------------------------------------------------------------------------------------


def test_the_fasta_is_read_as_upstream_keys_it(tmp_path: Path) -> None:
    fasta = tmp_path / "in.fasta"
    fasta.write_text(">P1 first protein\nmkv\nLL*\n>EMPTY\n\n>P2\nMAAA\n>P1 again\nMKVLL\n")
    found = deeploc2.read_proteins(fasta)
    assert found.proteins == [("P1", "MKVLL"), ("P2", "MAAA")]
    assert found.skipped == ["EMPTY: empty sequence"] and found.fasta() == ">P1\nMKVLL\n>P2\nMAAA\n"


@pytest.mark.parametrize(
    ("text", "needle"),
    [
        (">a,b\nMKV\n", "holds a comma"),
        (">P\nMKV\n>P\nMAA\n", "names two different proteins"),
        (">E\n\n", "no protein sequence"),
    ],
)
def test_an_input_upstream_would_misread_is_refused(tmp_path: Path, text: str, needle: str) -> None:
    fasta = tmp_path / "in.fasta"
    fasta.write_text(text)
    with pytest.raises(deeploc2.DeepLoc2InputError, match=needle):
        deeploc2.read_proteins(fasta)
    with pytest.raises(deeploc2.DeepLoc2InputError, match="is not a file"):
        deeploc2.read_proteins(tmp_path / "missing.fasta")


def test_the_table_becomes_one_record_per_protein_in_input_order() -> None:
    text = table(
        ("P2", "Cytoplasm|Nucleus", "", "Soluble", NUMBERS_B),
        ("P1", "Extracellular", "Signal peptide", "Peripheral|Soluble", NUMBERS_A),
    )
    records = deeploc2.parse_results(text, proteins(("P1", "M" * 1100), ("P2", "MAAA")))
    assert [r["protein"] for r in records] == ["P1", "P2"]
    first = records[0]
    assert first["localizations"] == ["Extracellular"] and first["signals"] == ["Signal peptide"]
    assert first["membrane_types"] == ["Peripheral", "Soluble"] and first["sequence_length"] == 1100
    assert first["localization_probabilities"]["Extracellular"] == 0.9
    assert list(first["localization_probabilities"]) == list(deeploc2.LOCALIZATIONS)
    assert first["membrane_type_probabilities"] == dict(zip(deeploc2.MEMBRANE_TYPES, NUMBERS_A[10:], strict=True))
    assert first["method"] == "upstream:deeploc@2.1"
    assert records[1]["signals"] == [] and records[1]["localizations"] == ["Cytoplasm", "Nucleus"]


@pytest.mark.parametrize(
    ("text", "needle"),
    [
        ("Protein_ID,Localizations\nP1,Nucleus\n", "unexpected header"),
        (table(("P1", "Nucleus", "", "Soluble", NUMBERS_A[:-1])), "a row of 17 fields"),
        (table(("P1", "Nucleus", "", "Soluble", NUMBERS_A), ("P1", "Nucleus", "", "Soluble", NUMBERS_A)), "twice"),
        (table(("P9", "Nucleus", "", "Soluble", NUMBERS_A)), "does not match the input"),
    ],
)
def test_a_table_that_breaks_the_contract_is_a_driver_error(text: str, needle: str) -> None:
    with pytest.raises(deeploc2.DeepLoc2DriverError, match=needle):
        deeploc2.parse_results(text, proteins(("P1", "MKV")))


class RecordingDriver:
    """A launcher stand-in: returns a made-up table, as the driver would."""

    def __init__(self, text: str, root: Path) -> None:
        self.text, self.root, self.runs = text, root, 1
        self.answer = {"versions": {"torch": "2.5.1", "fair-esm": "2.0.0"}, "torch_threads": 3}

    def predict(self, found):
        self.found = found
        return self.text


def test_the_run_writes_upstreams_table_unchanged_and_the_json(tmp_path: Path) -> None:
    text = table(("P1", "Extracellular", "Signal peptide", "Soluble", NUMBERS_A))
    payload = deeploc2.run_deeploc2(proteins(("P1", "MKV")), RecordingDriver(text, tmp_path), tmp_path / "out")
    assert (tmp_path / "out" / "deeploc2_results.csv").read_text() == text
    assert json.loads((tmp_path / "out" / "deeploc2_predictions.json").read_text()) == payload
    assert payload["method"] == "upstream:deeploc@2.1" and payload["model"] == "Fast"
    assert payload["embedding"] == "esm1b_t33_650M_UR50S" and payload["fast_max_residues"] == 1022
    assert payload["versions"]["torch"] == "2.5.1" and payload["threads"] == 3
    assert payload["package_manifest_sha256"] is None  # no installed copy in this stand-in's root
    assert payload["upstream_table"] == "deeploc2_results.csv" and payload["input"]["proteins"] == 1


# --------------------------------------------------------------------------------------------------
# The launcher (a stand-in driver script) and the real driver (fake torch, stand-in package)
# --------------------------------------------------------------------------------------------------


FAKE_DRIVER = r'''
import json, os, sys
from pathlib import Path

request = json.loads(Path(sys.argv[1]).read_text())
probe = os.environ.get("T293_PROBE")
if probe:
    Path(probe).write_text(json.dumps({
        "path0": os.environ["PATH"].split(os.pathsep)[0],
        "pythonpath": os.environ.get("PYTHONPATH"),
        "mplconfigdir": os.environ.get("MPLCONFIGDIR"),
        "hf": [os.environ.get("HF_HUB_OFFLINE"), os.environ.get("TRANSFORMERS_OFFLINE")],
        "omp": os.environ.get("OMP_NUM_THREADS"),
        "isolated": sys.flags.isolated,
        "no_bytecode": sys.dont_write_bytecode,
        "cwd": os.getcwd(),
        "request": request,
        "fasta": Path(request["fasta"]).read_text(),
    }))
mode = os.environ.get("T293_MODE", "ok")
if mode == "crash":
    print("DeepLoc 2.1 driver refused the batch: boom", flush=True)
    sys.exit(1)
if mode == "hang":
    import time
    time.sleep(300)
if mode == "nofile":
    sys.exit(0)
out = Path(request["output_dir"])
out.mkdir(parents=True)
(out / "results_20260101-000000.csv").write_text(os.environ.get("T293_TABLE", ""))
Path(sys.argv[2]).write_text(json.dumps({"version": 1, "model": "Fast", "results_csv": "results_20260101-000000.csv",
                                         "versions": {"torch": "2.5.1"}, "torch_threads": 3}))
'''


@pytest.fixture
def stand_in_driver(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    script = tmp_path / "fake_deeploc2_driver.py"
    script.write_text(FAKE_DRIVER)
    monkeypatch.setattr(deeploc2, "DEEPLOC2_DRIVER_SCRIPT", script)
    return script


def make_launcher(fake_env: Path, tmp_path: Path, **kwargs) -> deeploc2.DeepLoc2Driver:
    return deeploc2.DeepLoc2Driver(
        root=tmp_path / "copy", python=fake_env / "bin" / "python", threads=3, hub_dir=tmp_path / "hub", **kwargs
    )


def test_the_launcher_starts_the_driver_isolated_offline_and_returns_upstreams_table(
    stand_in_driver: Path, fake_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    probe = tmp_path / "probe.json"
    text = table(("P1", "Nucleus", "", "Soluble", NUMBERS_B))
    monkeypatch.setenv("T293_PROBE", str(probe))
    monkeypatch.setenv("T293_TABLE", text)
    monkeypatch.setenv("PYTHONPATH", "/must/not/leak")
    lines: list[str] = []
    launcher = make_launcher(fake_env, tmp_path, on_line=lines.append)
    assert launcher.predict(proteins(("P1", "MKV"))) == text
    assert launcher.runs == 1 and launcher.answer["torch_threads"] == 3
    seen = json.loads(probe.read_text())
    assert seen["isolated"] == 1 and seen["no_bytecode"] is True and seen["pythonpath"] is None
    assert seen["path0"] == str(fake_env / "bin") and seen["omp"] == "3" and seen["hf"] == ["1", "1"]
    assert Path(seen["mplconfigdir"]).resolve().parent == Path(seen["cwd"]).resolve()
    request = seen["request"]
    assert request["model"] == "Fast" and request["threads"] == 3 and request["version"] == 1
    assert request["package_dir"] == str((tmp_path / "copy").resolve())
    assert request["hub_checkpoints"] == str(tmp_path / "hub") and request["esm_files"] == list(deeploc2.ESM1B_FILES)
    assert seen["fasta"] == ">P1\nMKV\n" and not Path(seen["cwd"]).exists()


@pytest.mark.parametrize(("mode", "needle"), [("crash", "exited with 1 before answering"), ("nofile", "wrote no readable answer")])
def test_a_driver_that_fails_is_an_error_with_what_it_printed(
    stand_in_driver: Path, fake_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, needle: str
) -> None:
    monkeypatch.setenv("T293_MODE", mode)
    with pytest.raises(deeploc2.DeepLoc2DriverError, match=needle) as caught:
        make_launcher(fake_env, tmp_path).predict(proteins(("P1", "MKV")))
    if mode == "crash":
        assert "refused the batch: boom" in str(caught.value)


def test_the_launcher_refuses_before_starting_anything(stand_in_driver: Path, fake_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    started = tmp_path / "started"
    monkeypatch.setenv("T293_PROBE", str(started))
    with pytest.raises(deeploc2.DeepLoc2Error, match="Accurate model .* is not installed"):
        make_launcher(fake_env, tmp_path).predict(proteins(("P1", "MKV")), model="Accurate")
    with pytest.raises(deeploc2.DeepLoc2InputError, match="no protein sequence"):
        make_launcher(fake_env, tmp_path).predict(deeploc2.DeepLoc2Input())
    with pytest.raises(deeploc2.DeepLoc2DriverError, match="helper environment not configured"):
        deeploc2.DeepLoc2Driver(root=tmp_path, python=tmp_path / "missing" / "python").predict(proteins(("P1", "MKV")))
    assert not started.exists()


def test_a_run_past_its_time_limit_is_killed(stand_in_driver: Path, fake_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("T293_MODE", "hang")
    launcher = make_launcher(fake_env, tmp_path, time_limit=TimeLimit.start("deeploc2", 0.02, tool="the DeepLoc 2.1 driver"))
    with pytest.raises(ToolTimeoutError, match="time limit"):
        launcher.predict(proteins(("P1", "MKV")))


@pytest.fixture
def upstream(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """The real driver's ``run_batch`` in this process: a fake ``torch``, a stand-in package and hub cache."""
    hub = tmp_path / "torch-hub"
    (hub / "checkpoints").mkdir(parents=True)
    for name in deeploc2.ESM1B_FILES:
        (hub / "checkpoints" / name).write_bytes(b"stand-in")
    threads: list[int] = []
    torch = types.ModuleType("torch")
    torch.hub = types.SimpleNamespace(get_dir=lambda: str(hub))
    torch.set_num_threads = threads.append
    torch.get_num_threads = lambda: threads[-1]
    monkeypatch.setitem(sys.modules, "torch", torch)
    for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"):
        monkeypatch.setenv(name, "0")
    monkeypatch.setattr(sys, "path", list(sys.path))
    package = make_deeploc2(tmp_path / "pkg")
    monkeypatch.setenv("T293_TABLE", "the stand-in's table\n")
    yield types.SimpleNamespace(hub=hub, package=package, threads=threads, tmp=tmp_path)
    for module in [m for m in sys.modules if m == "DeepLoc2" or m.startswith("DeepLoc2.")]:
        del sys.modules[module]


def request_for(scenario, **extra) -> dict:
    return {
        "version": 1,
        "package_dir": str(scenario.package),
        "fasta": str(scenario.tmp / "in.fasta"),
        "output_dir": str(scenario.tmp / "work" / "out"),
        "model": "Fast",
        "threads": 4,
        "hub_checkpoints": str(scenario.hub / "checkpoints"),
        "esm_files": list(deeploc2.ESM1B_FILES),
        **extra,
    }


def test_the_driver_calls_upstreams_main_with_the_fast_model_offline(upstream) -> None:
    import os

    answer = deeploc2_driver.run_batch(request_for(upstream))
    assert answer["results_csv"] == "results_20260101-000000.csv" and answer["model"] == "Fast"
    assert answer["upstream_module"] == str((upstream.package / "DeepLoc2" / "deeploc2.py").resolve())
    assert (upstream.tmp / "work" / "out" / answer["results_csv"]).read_text() == "the stand-in's table\n"
    args = json.loads((upstream.tmp / "work" / "args.json").read_text())
    assert args == {"fasta": str(upstream.tmp / "in.fasta"), "output": str(upstream.tmp / "work" / "out"),
                    "model": "Fast", "plot": False, "device": "cpu"}
    assert upstream.threads == [4] and answer["torch_threads"] == 4
    assert os.environ["HF_HUB_OFFLINE"] == "1" and os.environ["TRANSFORMERS_OFFLINE"] == "1"


@pytest.mark.parametrize(
    ("change", "needle"),
    [
        ({"model": "Accurate"}, "only DeepLoc 2.1's Fast model"),
        ({"version": 9}, "format version 9"),
        ({"esm_files": ["esm1b_missing.pt"]}, "fair-esm would download it now"),
        ({"hub_checkpoints": "/elsewhere/checkpoints"}, "TORCH_HOME / XDG_CACHE_HOME differ"),
        ({"package_dir": "/nowhere"}, "holds no DeepLoc2/deeploc2.py"),
    ],
)
def test_the_driver_refuses_what_would_download_or_is_not_the_copy(upstream, change: dict, needle: str) -> None:
    with pytest.raises(deeploc2_driver.BatchError, match=needle):
        deeploc2_driver.run_batch(request_for(upstream, **change))


def test_the_driver_refuses_an_output_directory_that_is_not_empty(upstream) -> None:
    out = upstream.tmp / "work" / "out"
    out.mkdir(parents=True)
    (out / "results_old.csv").write_text("old\n")
    with pytest.raises(deeploc2_driver.BatchError, match="is not empty"):
        deeploc2_driver.run_batch(request_for(upstream))


def test_the_real_driver_file_runs_isolated_and_refuses_accurate_before_importing_anything(tmp_path: Path) -> None:
    request = tmp_path / "request.json"
    request.write_text(json.dumps({"version": 1, "model": "Accurate", "package_dir": str(tmp_path)}))
    done = subprocess.run(
        [sys.executable, "-I", "-B", str(deeploc2.DEEPLOC2_DRIVER_SCRIPT), str(request), str(tmp_path / "out.json")],
        capture_output=True,
        text=True,
        timeout=60,
        stdin=subprocess.DEVNULL,
        check=False,
    )
    assert done.returncode == 1 and not (tmp_path / "out.json").exists()
    assert "model 'Accurate' refused" in done.stderr


# --------------------------------------------------------------------------------------------------
# The command line
# --------------------------------------------------------------------------------------------------


def test_the_parser_has_the_command_and_its_defaults() -> None:
    parser = cli.build_parser()
    args = parser.parse_args(["deeploc2", "--fasta", "in.faa", "--output", "out"])
    assert (args.fasta, args.output_dir, args.model, args.timeout_min) == ("in.faa", "out", "Fast", 1440)
    assert args.threads >= 1
    assert parser.parse_args(["deeploc2", "-f", "a", "-o", "b", "--threads", "2"]).threads == 2
    assert parser.parse_args(["deeploc2", "-f", "a", "-o", "b", "--cpus", "3"]).threads == 3
    with pytest.raises(SystemExit):
        parser.parse_args(["deeploc2", "-f", "a", "-o", "b", "--model", "Slow"])


def test_accurate_is_refused_with_the_reason(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["deeploc2", "-f", str(tmp_path / "in.faa"), "-o", str(tmp_path / "out"), "-m", "Accurate"])
    assert exit_info.value.code == 2
    assert "Accurate model (ProtT5-XL-UniRef50, about 32 GB of memory) is not installed" in capsys.readouterr().err


def test_the_command_runs_the_preflight_then_writes_both_files_and_logs_beside_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fasta = tmp_path / "in.faa"
    fasta.write_text(">P1\nMKV\n>P2\nMAAA\n")
    ready: list[str] = []
    monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, reporter=None, auto_download=True: ready.append(tool))
    text = table(("P1", "Extracellular", "Signal peptide", "Soluble", NUMBERS_A), ("P2", "Nucleus", "", "Soluble", NUMBERS_B))
    made: list[dict] = []

    class Driver(RecordingDriver):
        def __init__(self, **kwargs) -> None:
            super().__init__(text, tmp_path / "copy")
            made.append(kwargs)

    monkeypatch.setattr(cli, "DeepLoc2Driver", Driver)
    out = tmp_path / "out"
    cli.main(["deeploc2", "--fasta", str(fasta), "--output", str(out), "--threads", "2"])
    assert ready == ["deeploc2"] and made[0]["threads"] == 2
    assert (out / "deeploc2_results.csv").read_text() == text
    payload = json.loads((out / "deeploc2_predictions.json").read_text())
    assert [p["protein"] for p in payload["proteins"]] == ["P1", "P2"]
    assert list((out / "logs").glob("run-*")), "the run logs go beside the results (<output>/logs)"
    printed = capsys.readouterr().out
    assert "P1: Extracellular | signals: Signal peptide | membrane: Soluble" in printed
    assert "P2: Nucleus | signals: - | membrane: Soluble" in printed


def test_a_bad_input_is_refused_before_any_preflight(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: pytest.fail("pre-flight ran"))
    fasta = tmp_path / "in.faa"
    fasta.write_text(">a,b\nMKV\n")
    with pytest.raises(SystemExit):
        cli.main(["deeploc2", "--fasta", str(fasta), "--output", str(tmp_path / "out")])
