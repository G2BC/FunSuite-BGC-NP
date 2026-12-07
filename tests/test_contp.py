"""BGC Annotate: the TC prototype and substrates ConTP 1.0.0 names for each protein, and the transporter vote it may cast (T540;
``docs/bgc_annotate.md`` §30; the user's answers of 2026-10-29).

``funsuite setup --tools contp`` (:mod:`funsuite_bgc_np.contp`) downloads ten files of the pinned commit of ConTP v1.0.0 and ESM-2 650M,
each pinned by size and sha256; the batch driver (:mod:`funsuite_bgc_np.contp_driver`) runs in ``funsuite-contp``, imports upstream's
``model/ConTP.py`` and the released tensors and scores the proteins; the annotator ``contp`` (:mod:`funsuite_bgc_np.bgc_annotate.contp`)
writes ``transporter_contp`` rows.

The unit tier runs no model: the driver's real ``run_batch`` is called in process with stand-ins for the places torch, numpy and fair-esm are
used (``load``, ``embed``, ``score``, ``configure`` and ``pick_device``): a deterministic scorer whose distance depends on the protein, so the
ceiling, the alphabet check, the batches, the answer's shape, the rows, the cut-off, the cache and its re-reading are the real code's. The
integration test at the end runs the real checkpoints in the helper environment on six Af293 proteins (``FUNSUITE_CONTP_ENV`` and the setup
assets needed; it skips naming what is missing).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import pickle
import sys
import types
from pathlib import Path
from typing import Any

import pytest
import yaml
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from env_spec_testkit import pinned_pypi_packages
from funsuite_bgc_np import contp as cp
from funsuite_bgc_np import contp_driver as drv
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    annotator_tools,
    default_annotator_names,
    load_scope,
    resolve_annotators,
    run_bgc_annotate,
)
from funsuite_bgc_np.bgc_annotate import contp as annotator
from funsuite_bgc_np.bgc_annotate.contp import ANNOTATOR, Contp, protein_rows, run_contp
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.reporting import TimeLimit
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL, required_tools_for_step

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "contp"
SAMPLE = "NC_TEST.1"


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


# --------------------------------------------------------------------------------------------------------------------
# A stand-in model: the distance of a protein to its nearest TC prototype depends on its composition


def _residues(length: int, seed: int, extra: str = "") -> str:
    """A deterministic protein of ``length`` residues over the 18 residues that are neither W nor C, then ``extra`` over its end."""
    alphabet = "AGVLIEDKRTPNFQYHMS"
    state = seed
    out = []
    for _ in range(length):
        state = (state * 1103515245 + 12345) % (2**31)
        out.append(alphabet[state % len(alphabet)])
    text = "".join(out)
    return text[: len(text) - len(extra)] + extra if extra else text


#: A near protein (a W: its prototype is 2.A.1.2 at 0.30), a far one (no W: 8.A.11.1 at 0.88), one with a C (3.A.1.201 at 0.55 exactly:
#: the cut-off is inclusive), one beyond the ceiling and one with a letter the alphabet does not know.
PROTEINS = {
    "GENE_NEAR": _residues(300, 1, "W"),
    "GENE_FAR": _residues(280, 2),
    "GENE_EDGE": _residues(260, 3, "C"),
    "GENE_LONG": _residues(2100, 4),
    "GENE_ODD": _residues(250, 5, "J"),
}
BGCS = {"BGC_A": ["GENE_NEAR", "GENE_FAR"], "BGC_B": ["GENE_EDGE", "GENE_LONG", "GENE_ODD"]}
ALPHABET = {letter: index for index, letter in enumerate("LAGVSERTIDPKQNFYMHWCXBUZO.-") if letter}
NEAR, FAR, EDGE = ("2.A.1.2", 0.30), ("8.A.11.1", 0.88), ("3.A.1.201", 0.55)
TC_LABELS = {
    "2.A.1.2": ("2.A.1", "MFS", "MFS Superfamily", "The Major Facilitator Superfamily (MFS)"),
    "8.A.11.1": ("8.A.11", "FKBP", "FKBP family", "The FK506-binding protein family"),
    "3.A.1.201": ("3.A.1", "ABC", "ABC Superfamily", "The ATP-binding Cassette (ABC) Superfamily"),
}


class StubModels(dict):
    """What ``load`` returns: the alphabet only (the other models are the stand-ins' business)."""

    def __init__(self) -> None:
        super().__init__(alphabet=types.SimpleNamespace(tok_to_idx=ALPHABET))


def stub_load(_request: dict[str, Any], _device: str) -> dict[str, Any]:
    return StubModels()


def stub_embed(_models: Any, sequences: list[str], _layer: int, _device: str) -> list[str]:
    """The 'embedding' of a protein is the protein: the scorer reads it."""
    return list(sequences)


def _prototype(sequence: str) -> tuple[str, float]:
    return NEAR if "W" in sequence else EDGE if "C" in sequence else FAR


def stub_score(_models: Any, embeddings: list[str], top_tc: int, top_substrates: int) -> list[dict[str, Any]]:
    answers = []
    for sequence in embeddings:
        tcid, distance = _prototype(sequence)
        family_id, family, superfamily, description = TC_LABELS[tcid]
        tc = [{"tcid": tcid, "family_id": family_id, "family": family, "superfamily": superfamily, "description": description, "distance": distance}]
        tc.append({"tcid": "9.B.1.1", "family_id": "9.B.1", "family": "X", "superfamily": "X", "description": "X", "distance": distance + 0.1})
        substrates = [
            {"substrate": "sugar:monosaccharide", "probability": 0.05 if distance < 0.5 else 0.021, "distance": distance},
            {"substrate": "others:others", "probability": 0.03, "distance": distance + 0.2},
        ]
        answers.append({"tc": tc[:top_tc], "substrates": substrates[:top_substrates]})
    return answers


class StubDriver(cp.ContpDriver):
    """The launcher with the real ``run_batch`` in process in place of the subprocess (the model's places stubbed)."""

    calls: list[int] = []
    devices: list[str] = []

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("python", "/nonexistent")
        super().__init__(*args, **kwargs)

    def predict(self, sequences, *, device="auto", max_residues, batch_tokens, top_substrates, top_tc):  # type: ignore[no-untyped-def]
        StubDriver.calls.append(len(sequences))
        StubDriver.devices.append(device)
        request = {
            "version": drv.PROTOCOL_VERSION,
            "sequences": [{"id": name, "sequence": sequence} for name, sequence in sequences],
            "device": device,
            "max_residues": max_residues,
            "batch_tokens": batch_tokens,
            "top_substrates": top_substrates,
            "top_tc": top_tc,
            "esm_layer": 33,
            "threads": 1,
        }
        answer = drv.run_batch(
            request, load=stub_load, embed=stub_embed, score=stub_score, configure=lambda _threads: "0.0-stub", pick_device=lambda wanted: "mps" if wanted == "auto" else wanted
        )
        json.loads(json.dumps(answer))  # the answer is JSON
        self.runs += 1
        self.report = {key: answer.get(key) for key in ("device", "device_requested", "torch", "fair_esm", "python", "threads", "proteins_scored", "wall_time_s")}
        return self._proteins(answer, [name for name, _ in sequences])


#: The real assets check, taken before the autouse stand-in below replaces it.
REAL_MISSING_ASSETS = cp.missing_contp_assets


@pytest.fixture(autouse=True)
def _stub_the_driver(monkeypatch):
    StubDriver.calls, StubDriver.devices = [], []
    monkeypatch.setattr(Contp, "driver_class", StubDriver)
    # the annotator's describe() checks the installed assets: a stand-in installation of the right shape
    monkeypatch.setattr(cp, "missing_contp_assets", lambda root=None, hub_dir=None, deep=False: [])
    monkeypatch.setattr(annotator.cp, "missing_contp_assets", lambda root=None, hub_dir=None, deep=False: [])


def _tree(root: Path) -> Path:
    """A BGC Mining report and GenBank of :data:`BGCS` (synthetic coordinates; the annotator reads the proteins)."""
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    tags = sorted({tag for members in BGCS.values() for tag in members})
    where: dict[str, tuple[int, int]] = {}
    features = []
    for number, tag in enumerate(tags):
        start = 100 * number
        where[tag] = (start + 1, start + 30)
        features.append(
            SeqFeature(FeatureLocation(start, start + 30, strand=1), type="CDS", qualifiers={"locus_tag": [tag], "translation": [PROTEINS[tag]]})
        )
    record = SeqRecord(Seq("N" * (100 * len(tags) + 50)), id=SAMPLE, name=SAMPLE, description="test", features=features)
    record.annotations["molecule_type"] = "DNA"
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    report = {
        "sample_id": SAMPLE,
        "created_at": "2026-10-29T00:00:00Z",
        "bgcs": [
            {
                "consolidated_id": bgc_id,
                "scaffold": SAMPLE,
                "consensus_class": "NRPS",
                "consensus_tier": "Low",
                "max_start": min(where[tag][0] for tag in members),
                "max_end": max(where[tag][1] for tag in members),
                "genes": [{"locus_tag": tag, "start": where[tag][0], "end": where[tag][1], "strand": 1} for tag in members],
                "tool_predictions": [{"tool_name": "FunBGCeX", "original_id": "BGC1", "raw_class": "NRPS", "start": 1, "end": 2}],
                "mobilome": {},
            }
            for bgc_id, members in BGCS.items()
        ],
        "metadata": {"tool_runs": {}},
    }
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


def _run(sample: Path, cpus: int = 2) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [Contp()], cpus=cpus)


def _table(sample: Path) -> list[dict[str, Any]]:
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


@pytest.fixture
def annotated(tmp_path: Path) -> tuple[Path, BgcAnnotateReport]:
    sample = _tree(tmp_path)
    return sample, _run(sample)


# --------------------------------------------------------------------------------------------------------------------
# The pins, the environment and the registration


class TestThePins:
    def test_the_release_is_pinned_by_size_and_sha256(self):
        assert cp.CONTP_VERSION == "1.0.0" and cp.CONTP_TAG == "v1.0.0"
        assert cp.CONTP_COMMIT == "943033b4b312380402db0a0edf983d48483aa613"
        assert sorted(cp.CONTP_FILES) == sorted(
            [
                "LICENSE",
                "model/ConTP.py",
                "ckpt/lightning_logs/substrate/checkpoints/last.ckpt",
                "ckpt/lightning_logs/tc/checkpoints/last.ckpt",
                "temp/inference_substrate/class_embeddings.pth",
                "temp/inference_substrate/select_cluster.npy",
                "temp/inference_tc/class_embeddings.pth",
                "temp/inference_tc/select_cluster.npy",
                "data/substrate_mapping.csv",
                "data/tc_mapping.csv",
            ]
        )
        assert all(size > 0 and len(digest) == 64 for size, digest in cp.CONTP_FILES.values())
        assert cp.CONTP_FILES["ckpt/lightning_logs/tc/checkpoints/last.ckpt"][0] == 5_768_824
        assert cp.CONTP_RAW_URL.format(commit=cp.CONTP_COMMIT, path="LICENSE") == (
            "https://raw.githubusercontent.com/Wonka1999/ConTP/943033b4b312380402db0a0edf983d48483aa613/LICENSE"
        )

    def test_esm2_650m_is_pinned_by_size_and_sha256_and_by_the_url_fair_esm_uses(self):
        assert cp.ESM2_MODEL == "esm2_t33_650M_UR50D" and cp.ESM2_LAYER == 33
        assert cp.ESM2_FILES["esm2_t33_650M_UR50D.pt"] == (2_604_537_549, "ea9d0522b335a8778dea6535a65301f10208dece28cd5865482b0b1fc446168c")
        assert cp.ESM2_URLS["esm2_t33_650M_UR50D.pt"] == "https://dl.fbaipublicfiles.com/fair-esm/models/esm2_t33_650M_UR50D.pt"
        # the same sizes BGC-MAC/BGC-MAP and MASPR pin (by md5): one file serves the three
        from funsuite_bgc_np import bgc_mac_map

        for name, (size, _digest) in cp.ESM2_FILES.items():
            assert bgc_mac_map.ASSET_FILES[name]["size"] == size

    def test_the_provenance_labels_and_the_licence_notice(self):
        assert cp.contp_method() == "upstream:contp@1.0.0"
        assert annotator.CALL_METHOD == "funsuite-heuristic:contp-distance-cutoff"
        assert "NOT permitted" in cp.LICENCE_NOTICE and "Non-Commercial" in cp.LICENCE_NOTICE and "--no-contp" in cp.LICENCE_NOTICE
        notice = (REPO_ROOT / "NOTICE").read_text(encoding="utf-8")
        assert "ConTP" in notice and "Non-Commercial" in notice
        licences = (REPO_ROOT / "docs" / "third_party_licenses.md").read_text(encoding="utf-8")
        assert "ConTP" in licences and "Non-Commercial" in licences and "a commercial user leaves it out or asks the copyright holder" in licences

    def test_the_cutoff_and_the_options_live_in_the_defaults_table(self):
        assert TOOL_DEFAULTS["bgc_annotate"]["contp_max_distance"] == 0.55
        assert TOOL_DEFAULTS["bgc_annotate"]["contp_substrate_min_probability"] == 0.034
        assert TOOL_DEFAULTS["contp"] == {"max_residues": 2000, "batch_tokens": 6000, "device": "auto", "top_substrates": 5, "top_tc": 2}
        assert "contp" in FIXED_SECTIONS and TOOL_TIMEOUTS_MIN["contp"] == 1440

    def test_the_environment_spec_pins_what_the_preflight_checks(self):
        spec = yaml.safe_load((REPO_ROOT / cp.CONTP_ENV_FILE).read_text(encoding="utf-8"))
        assert spec["name"] == cp.CONTP_ENV_NAME == "funsuite-contp" and spec["channels"] == ["conda-forge"]
        pins = {}
        assert not [d for d in spec["dependencies"] if isinstance(d, dict)], "no pip: section: fair-esm is in the post-deploy script"
        for dependency in spec["dependencies"]:
            name, _, rest = dependency.partition("=")
            pins[name] = rest.split("=")[0]
        assert pins["pytorch"] == cp.CONTP_PINNED_VERSIONS["torch"] and pins["numpy"] == cp.CONTP_PINNED_VERSIONS["numpy"]
        assert pins["python"].startswith("3.12") and pinned_pypi_packages(cp.CONTP_ENV_FILE) == {"fair-esm": cp.CONTP_PINNED_VERSIONS["fair-esm"]}
        assert set(cp.CONTP_PINNED_VERSIONS) == set(cp.CONTP_PACKAGES)
        # torch below 2.6: fair-esm 2.0.0's own torch.load of the ESM-2 checkpoint
        assert tuple(int(part) for part in cp.CONTP_PINNED_VERSIONS["torch"].split(".")) < (2, 6)
        # no rule environment: a Snakemake rule would rename its environment (and force every host to run setup again)
        assert (REPO_ROOT / "workflow/envs/contp.post-deploy.sh").is_file()  # fair-esm, pinned and hash-checked: not a rule's script
        for smk in (REPO_ROOT / "workflow").rglob("*.smk"):
            assert "envs/contp" not in smk.read_text(encoding="utf-8"), smk.name
        assert "envs/contp" not in (REPO_ROOT / "workflow/Snakefile").read_text(encoding="utf-8")

    def test_it_is_a_setup_tool_with_a_helper_env_and_a_pre_flight_name(self):
        assert "contp" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["contp"].helpers == ("contp",)
        assert set(SETUP_STEP_BY_TOOL["contp"].after) == {"bgc_mac_map", "maspr"}  # the ESM-2 download they make first
        spec = TOOL_ENVS["contp"]
        assert (spec.name, spec.variable, spec.carries_funsuite, spec.rosetta) == ("funsuite-contp", "FUNSUITE_CONTP_ENV", False, False)
        assert cp.CONTP_DIR_VAR == "FUNSUITE_CONTP_DIR"

    def test_it_is_a_default_annotator_the_vocabulary_names(self):
        vocab = vocabulary()
        assert vocab.annotators[ANNOTATOR] == {"card": "T540", "default": True}
        assert ANNOTATOR in ANNOTATORS and ANNOTATOR in default_annotator_names()
        entry = vocab.feature_types["transporter_contp"]
        assert [(e.card, e.annotator, e.evidence_class) for e in entry.emitters] == [("T540", ANNOTATOR, "ml_prediction")]
        assert required_tools_for_step("bgc_annotate", annotators=[ANNOTATOR]) == ["contp"]
        assert annotator_tools([ANNOTATOR]) == ["contp"]
        assert [a.name for a in resolve_annotators(["context_ingest", ANNOTATOR])] == ["context_ingest", ANNOTATOR]
        assert tuple(int(part) for part in vocab.version.split(".")) >= (1, 18, 0)

    def test_a_transporter_row_never_informs_a_level(self):
        policies = yaml.safe_load((REPO_ROOT / "src/funsuite_bgc_np/resources/annotation_policies.yaml").read_text(encoding="utf-8"))
        assert "transporter_contp" in policies["never_informs_level"]["feature_types"]
        assert tuple(int(part) for part in policies["version"].split(".")) >= (1, 28, 0)


# --------------------------------------------------------------------------------------------------------------------
# The installation (synthetic files, the real installer) and the pre-flight


@pytest.fixture
def installer(tmp_path, monkeypatch):
    """The installer with small pins: synthetic files for the ten ConTP files and the two ESM-2 files, served by a stand-in download."""
    files = {name: f"content of {name}\n".encode() for name in cp.CONTP_FILES}
    esm = {name: f"esm {name}\n".encode() for name in cp.ESM2_FILES}
    monkeypatch.setattr(cp, "CONTP_FILES", {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in files.items()})
    monkeypatch.setattr(cp, "ESM2_FILES", {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in esm.items()})
    served = {cp.CONTP_RAW_URL.format(commit=cp.CONTP_COMMIT, path=name): data for name, data in files.items()}
    served |= {cp.ESM2_URLS[name]: data for name, data in esm.items()}
    downloads: list[str] = []

    def download(url, target, size, digest, reporter=None):  # noqa: ANN001
        downloads.append(url)
        data = served[url]
        assert (len(data), hashlib.sha256(data).hexdigest()) == (size, digest)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    monkeypatch.setattr(cp, "_download", download)
    return tmp_path / "contp-root", tmp_path / "hub", downloads


@pytest.fixture
def real_assets_check(monkeypatch):
    monkeypatch.setattr(cp, "missing_contp_assets", REAL_MISSING_ASSETS)


@pytest.mark.usefixtures("real_assets_check")
class TestTheInstallation:
    def test_bootstrap_installs_the_pinned_files_prints_the_notice_and_writes_a_manifest(self, installer, capsys):
        root, hub, downloads = installer
        assert cp.bootstrap_contp(target_dir=root, hub_dir=hub) == root
        assert len(downloads) == len(cp.CONTP_FILES) + len(cp.ESM2_FILES)
        assert all((root / name).is_file() for name in cp.CONTP_FILES) and all((hub / name).is_file() for name in cp.ESM2_FILES)
        assert cp.missing_contp_assets(root, hub, deep=True) == []
        manifest = json.loads((root / cp.CONTP_MANIFEST).read_text())
        assert manifest["commit"] == cp.CONTP_COMMIT and manifest["tool"] == "ConTP" and "Non-Commercial" in manifest["licence"]
        assert sorted(manifest["files"]) == sorted(cp.CONTP_FILES) and sorted(manifest["esm2"]["files"]) == sorted(cp.ESM2_FILES)
        assert "LICENCE NOTICE" in capsys.readouterr().out

    def test_bootstrap_is_idempotent_and_repairs_a_changed_file(self, installer):
        root, hub, downloads = installer
        cp.bootstrap_contp(target_dir=root, hub_dir=hub)
        downloads.clear()
        cp.bootstrap_contp(target_dir=root, hub_dir=hub)
        assert downloads == []
        (root / cp.MODEL_SOURCE).write_bytes(b"altered")
        (hub / "esm2_t33_650M_UR50D.pt").write_bytes(b"short")
        cp.bootstrap_contp(target_dir=root, hub_dir=hub)
        assert len(downloads) == 2 and cp.missing_contp_assets(root, hub, deep=True) == []

    def test_a_truncated_or_altered_file_fails_the_preflight(self, installer):
        root, hub, _ = installer
        cp.bootstrap_contp(target_dir=root, hub_dir=hub)
        checkpoint = root / cp.CHECKPOINT_FILES["tc"]
        original = checkpoint.read_bytes()
        checkpoint.write_bytes(original[:-3])
        problems = cp.contp_asset_problems(root, hub)
        assert len(problems["files"]) == 1 and "missing or changed" in problems["files"][0] and "funsuite setup --tools contp" in problems["files"][0]
        checkpoint.write_bytes(b"x" * len(original))  # the right size, another content
        assert "does not match the pinned sha256" in cp.contp_asset_problems(root, hub)["files"][0]
        (hub / "esm2_t33_650M_UR50D.pt").unlink()
        assert "ESM-2 650M file missing" in cp.contp_asset_problems(root, hub)["esm2_weights"][0]

    def test_a_download_that_is_not_the_pinned_file_installs_nothing(self, tmp_path, monkeypatch):
        data = b"served"

        class Response(io.BytesIO):
            def __enter__(self):  # noqa: ANN204
                return self

            def __exit__(self, *exc):  # noqa: ANN002, ANN204
                return False

        monkeypatch.setattr(cp.urllib.request, "urlopen", lambda *a, **k: Response(data))
        target = tmp_path / "x" / "file"
        with pytest.raises(RuntimeError, match="nothing was installed"):
            cp._download("https://example.org/f", target, len(data) + 1, hashlib.sha256(data).hexdigest())
        with pytest.raises(RuntimeError, match="sha256"):
            cp._download("https://example.org/f", target, len(data), "0" * 64)
        assert not target.exists() and not list(target.parent.glob("*.part"))
        cp._download("https://example.org/f", target, len(data), hashlib.sha256(data).hexdigest())
        assert target.read_bytes() == data

    def test_the_asset_root_follows_the_variable(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FUNSUITE_CONTP_DIR", str(tmp_path / "elsewhere"))
        assert cp.contp_root() == (tmp_path / "elsewhere").resolve()
        monkeypatch.delenv("FUNSUITE_CONTP_DIR")
        assert cp.contp_root().name == "contp" and cp.contp_root().parent.name == "third_party"


class TestThePreflight:
    def test_without_the_variable_the_message_names_it_and_the_remedy(self, monkeypatch):
        monkeypatch.delenv("FUNSUITE_CONTP_ENV", raising=False)
        monkeypatch.setattr(cp, "contp_asset_problems", lambda root=None, hub_dir=None, deep=False: {"files": [], "esm2_weights": []})
        status = cp.check_contp_health()
        assert status["ready"] is False and status["binaries"]["contp_env_python"] is False
        assert "FUNSUITE_CONTP_ENV" in status["errors"][0] and "funsuite setup --tools contp" in status["errors"][0]

    def test_a_wrong_version_is_a_failure_naming_the_pin(self, monkeypatch, tmp_path):
        python = tmp_path / "bin" / "python"
        python.parent.mkdir()
        python.write_text("")
        monkeypatch.setenv("FUNSUITE_CONTP_ENV", str(tmp_path))
        monkeypatch.setattr(cp, "contp_asset_problems", lambda root=None, hub_dir=None, deep=False: {"files": [], "esm2_weights": []})
        monkeypatch.setattr(cp, "module_status", lambda _python, modules: {dist: True for dist in modules.values()})
        monkeypatch.setattr(cp, "distribution_version", lambda _python, dist: "2.6.0" if dist == "torch" else cp.CONTP_PINNED_VERSIONS[dist])
        status = cp.check_contp_health()
        assert status["ready"] is False and len(status["errors"]) == 1
        assert "torch 2.6.0" in status["errors"][0] and "2.5.1 is pinned" in status["errors"][0]
        monkeypatch.setattr(cp, "distribution_version", lambda _python, dist: cp.CONTP_PINNED_VERSIONS[dist])
        assert cp.check_contp_health()["ready"] is True

    def test_the_launcher_refuses_without_an_environment_or_assets(self, monkeypatch, tmp_path):
        monkeypatch.delenv("FUNSUITE_CONTP_ENV", raising=False)
        kwargs = dict(max_residues=2000, batch_tokens=6000, top_substrates=5, top_tc=2)
        with pytest.raises(cp.ContpDriverError, match="helper environment not configured"):
            cp.ContpDriver(root=tmp_path, python=None).predict([("a", "AAA")], **kwargs)
        python = tmp_path / "python"
        python.write_text("")
        monkeypatch.setattr(cp, "missing_contp_assets", REAL_MISSING_ASSETS)  # the real check refuses an empty root
        with pytest.raises(cp.ContpDriverError, match="ConTP is not ready"):
            cp.ContpDriver(root=tmp_path / "empty", python=python, hub_dir=tmp_path / "hub").predict([("a", "AAA")], **kwargs)


# --------------------------------------------------------------------------------------------------------------------
# The driver's pure functions and its batch


class TestThePureFunctions:
    def test_a_protein_is_not_assessed_when_it_is_empty_too_long_or_has_an_unknown_letter(self):
        letters = set("ACDEFGHIKLMNPQRSTVWYXBUZO")
        assert drv.not_assessed_reason("MAAK", 2000, letters) is None
        code, why = drv.not_assessed_reason("", 2000, letters)
        assert code == "empty" and "no residue" in why
        code, reason = drv.not_assessed_reason("A" * 2001, 2000, letters)
        assert code == "too_long" and "2001 residues, more than the ceiling of 2000" in reason and "1,049" in reason
        assert drv.not_assessed_reason("A" * 2000, 2000, letters) is None  # the ceiling is inclusive
        assert drv.not_assessed_reason("MA*J", 2000, letters)[0] == "unknown_residue"
        assert "does not know: *J" in drv.not_assessed_reason("MA*J", 2000, letters)[1]
        assert drv.not_assessed_reason("MA*", 2000, None) is None  # the alphabet is not known: nothing is guessed

    def test_batches_group_similar_lengths_and_respect_the_token_budget(self):
        lengths = [900, 100, 120, 110, 105]
        groups = drv.batches(lengths, 400)
        assert sorted(i for group in groups for i in group) == [0, 1, 2, 3, 4]
        assert groups[0] == [1, 4, 3] and groups[-1] == [0]  # short ones first, the long one alone (over the budget)
        assert all(len(group) == 1 or (len(group) * (max(lengths[i] for i in group) + 2)) <= 400 for group in groups)
        assert drv.batches([], 400) == []

    def test_the_softmax_of_the_negative_distances_is_a_distribution_that_favours_the_nearest(self):
        probabilities = drv.softmax_negative([0.2, 0.5, 0.9])
        assert abs(sum(probabilities) - 1.0) < 1e-12 and probabilities[0] > probabilities[1] > probabilities[2]
        assert abs(drv.softmax_negative([0.5] * 70)[0] - 1 / 70) < 1e-12  # upstream's uniform 0.0143 over 70 substrates

    def test_the_checkpoint_reader_allows_tensors_and_inert_omegaconf_containers_and_nothing_else(self):
        module = types.ModuleType("omegaconf.dictconfig")
        DictConfig = type("DictConfig", (), {})
        DictConfig.__module__ = "omegaconf.dictconfig"
        module.DictConfig = DictConfig
        sys.modules["omegaconf"] = types.ModuleType("omegaconf")
        sys.modules["omegaconf.dictconfig"] = module
        try:
            data = pickle.dumps({"hyper": DictConfig(), "plain": {"a": [1, 2]}})
            loaded = drv._RestrictedUnpickler(io.BytesIO(data)).load()
            assert isinstance(loaded["hyper"], drv._Inert) and loaded["plain"] == {"a": [1, 2]}
        finally:
            sys.modules.pop("omegaconf.dictconfig", None)
            sys.modules.pop("omegaconf", None)

        evil = pickle.dumps(types.SimpleNamespace(), protocol=2)  # a plain object is refused too: only the allow-listed globals load
        with pytest.raises(pickle.UnpicklingError, match="does not allow"):
            drv._RestrictedUnpickler(io.BytesIO(evil)).load()
        with pytest.raises(pickle.UnpicklingError, match="does not allow"):
            drv._RestrictedUnpickler(io.BytesIO(b"cos\nsystem\n(S'echo never'\ntR.")).load()

    def test_the_label_table_reads_the_columns_by_class_id(self, tmp_path):
        path = tmp_path / "labels.csv"
        path.write_text("tcid,id,family_id,family\n2.A.1.2,5,2.A.1,MFS\n1.A.1.1,0,1.A.1,VIC\n", encoding="utf-8")
        table = drv.label_table(path, ("tcid", "family"))
        assert table == {5: {"tcid": "2.A.1.2", "family": "MFS"}, 0: {"tcid": "1.A.1.1", "family": "VIC"}}


class TestTheDriverBatch:
    def _answer(self, **overrides: Any) -> dict[str, Any]:
        request = {
            "version": 1,
            "sequences": [{"id": name, "sequence": sequence} for name, sequence in PROTEINS.items()],
            "device": "auto",
            "max_residues": 2000,
            "batch_tokens": 6000,
            "top_substrates": 5,
            "top_tc": 2,
            "esm_layer": 33,
            "threads": 3,
            **overrides,
        }
        return drv.run_batch(request, load=stub_load, embed=stub_embed, score=stub_score, configure=lambda _t: "0.0-stub", pick_device=lambda wanted: "mps" if wanted == "auto" else wanted)

    def test_the_answer_has_an_entry_per_sequence_in_order_with_the_status_and_the_distances(self):
        answer = self._answer()
        entries = {entry["id"]: entry for entry in answer["proteins"]}
        assert [entry["id"] for entry in answer["proteins"]] == list(PROTEINS)
        assert answer["device"] == "mps" and answer["device_requested"] == "auto" and answer["torch"] == "0.0-stub" and answer["threads"] == 3
        assert answer["proteins_scored"] == 3
        assert (entries["GENE_NEAR"]["status"], entries["GENE_NEAR"]["tc"][0]["tcid"], entries["GENE_NEAR"]["tc"][0]["distance"]) == ("scored", "2.A.1.2", 0.30)
        assert entries["GENE_FAR"]["tc"][0]["distance"] == 0.88 and entries["GENE_EDGE"]["tc"][0]["distance"] == 0.55
        assert entries["GENE_NEAR"]["length"] == len(PROTEINS["GENE_NEAR"])

    def test_a_protein_over_the_ceiling_or_with_an_unknown_letter_is_not_assessed_never_scored(self):
        entries = {entry["id"]: entry for entry in self._answer()["proteins"]}
        long, odd = entries["GENE_LONG"], entries["GENE_ODD"]
        assert (long["status"], long["tc"], long["substrates"], long["reason_code"]) == ("not_assessed", None, None, "too_long")
        assert "2100 residues, more than the ceiling of 2000" in long["reason"]
        assert odd["status"] == "not_assessed" and "J" in odd["reason"] and odd["tc"] is None and odd["reason_code"] == "unknown_residue"
        raised = {entry["id"]: entry for entry in self._answer(max_residues=4000)["proteins"]}
        assert raised["GENE_LONG"]["status"] == "scored"  # a ceiling is a setting, not a guess

    def test_an_explicit_device_is_passed_on_and_a_request_of_a_newer_format_is_refused(self):
        assert self._answer(device="cpu")["device"] == "cpu"
        with pytest.raises(drv.BatchError, match="format version 9"):
            self._answer(version=9)

    def test_main_writes_the_answer_whole_or_not_at_all(self, tmp_path, monkeypatch):
        request, response = tmp_path / "req.json", tmp_path / "res.json"
        request.write_text(json.dumps({"version": 1, "sequences": []}), encoding="utf-8")
        monkeypatch.setattr(drv, "run_batch", lambda req: {"version": 1, "proteins": []})
        assert drv.main([str(request), str(response)]) == 0 and json.loads(response.read_text()) == {"version": 1, "proteins": []}
        response.unlink()

        def refuse(_request):  # noqa: ANN001, ANN202
            raise drv.BatchError("no")

        monkeypatch.setattr(drv, "run_batch", refuse)
        assert drv.main([str(request), str(response)]) == 1 and not response.exists() and not list(tmp_path.glob("*.partial"))
        assert drv.main([str(request)]) == 2  # usage


# --------------------------------------------------------------------------------------------------------------------
# The rows


def _entry(distance: float = 0.3, tcid: str = "2.A.1.2", probabilities: tuple[float, ...] = (0.05, 0.03, 0.02)) -> dict[str, Any]:
    return {
        "id": "k",
        "length": 300,
        "status": "scored",
        "reason": None,
        "tc": [
            {"tcid": tcid, "family_id": ".".join(tcid.split(".")[:3]), "family": "MFS", "superfamily": "MFS Superfamily", "description": "The Major Facilitator Superfamily (MFS)", "distance": distance},
            {"tcid": "2.A.1.3", "family_id": "2.A.1", "family": "MFS", "superfamily": "MFS Superfamily", "description": "x", "distance": distance + 0.05},
        ],
        "substrates": [{"substrate": f"s{i}", "probability": p, "distance": 0.5} for i, p in enumerate(probabilities)],
    }


class TestTheRows:
    def test_a_protein_within_the_cutoff_is_a_called_row_with_upstreams_method_and_the_prototype(self):
        (row,) = protein_rows(_entry(0.307), 0.55, 0.034)
        assert (row["feature_type"], row["feature_id"], row["method"], row["tool"], row["level_hint"]) == ("transporter_contp", "2.A.1.2", "upstream:contp@1.0.0", "ConTP", "E4")
        assert (row["score"], row["score_kind"], row["evidence_class"]) == (0.307, "distance", "ml_prediction")
        q = row["qualifiers"]
        assert (q["status"], q["tc_class"], q["tc_family"], q["tc_family_name"], q["distance"]) == ("called", "2", "2.A.1", "MFS", 0.307)
        assert (q["second_tcid"], q["second_distance"]) == ("2.A.1.3", 0.357)
        assert q["cutoff"] == 0.55 and q["call_method"] == "funsuite-heuristic:contp-distance-cutoff" and "FunSuite" in q["cutoff_rule"]
        assert row["feature_label"].startswith("MFS The Major Facilitator")

    def test_the_cutoff_is_inclusive_and_a_protein_beyond_it_has_no_row(self):
        assert len(protein_rows(_entry(0.55), 0.55, 0.034)) == 1
        assert protein_rows(_entry(0.5501), 0.55, 0.034) == []
        assert len(protein_rows(_entry(0.7), 0.75, 0.034)) == 1  # the cut-off is a parameter

    def test_the_substrates_are_upstreams_multi_label_rule_with_a_top_one_fallback(self):
        q = protein_rows(_entry(0.3, probabilities=(0.05, 0.034, 0.02)), 0.55, 0.034)[0]["qualifiers"]
        assert [s["substrate"] for s in q["substrates"]] == ["s0", "s1"]  # 0.034 itself counts: "at least"
        q = protein_rows(_entry(0.3, probabilities=(0.021, 0.02)), 0.55, 0.034)[0]["qualifiers"]
        assert [s["substrate"] for s in q["substrates"]] == ["s0"]  # none above: the top one, as upstream's fallback

    def test_a_protein_not_assessed_has_a_row_that_says_so_and_never_a_distance(self):
        entry = {"id": "k", "length": 2100, "status": "not_assessed", "reason_code": "too_long", "reason": "the protein has 2100 residues, more than the ceiling of 2000", "tc": None, "substrates": None}
        (row,) = protein_rows(entry, 0.55, 0.034)
        assert (row["feature_id"], row["level_hint"], row["score"], row["score_kind"]) == ("not_assessed", "E5", None, None)
        assert row["qualifiers"]["status"] == "not_assessed" and "2100 residues" in row["qualifiers"]["reason"] and row["qualifiers"]["max_residues"] == 2000
        assert row["qualifiers"]["reason_code"] == "too_long"

    def test_a_row_validates_against_the_contract(self, annotated):
        sample, _report = annotated
        table = _table(sample)  # the runner built each row through AnnotationEvidence.create: the vocabulary accepted them
        assert {r["feature_type"] for r in table} == {"transporter_contp"}


# --------------------------------------------------------------------------------------------------------------------
# The annotator


class TestTheAnnotator:
    def test_the_run_writes_the_rows_and_the_summary(self, annotated):
        sample, report = annotated
        assert report.status == "annotated"
        by_gene = {r["locus_tag"]: r for r in _table(sample)}
        assert sorted(by_gene) == ["GENE_EDGE", "GENE_LONG", "GENE_NEAR", "GENE_ODD"] and "GENE_FAR" not in by_gene  # searched, no call
        assert (by_gene["GENE_NEAR"]["feature_id"], by_gene["GENE_NEAR"]["qualifiers"]["status"]) == ("2.A.1.2", "called")
        assert by_gene["GENE_EDGE"]["qualifiers"]["distance"] == 0.55
        assert by_gene["GENE_LONG"]["qualifiers"]["status"] == by_gene["GENE_ODD"]["qualifiers"]["status"] == "not_assessed"
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["genes"] == 5 and summary["genes_with_call"] == 2 and summary["genes_not_assessed"] == 2
        assert summary["proteins"] == {"in_scope": 5, "scored": 3, "called": 2, "not_assessed": 2, "beyond_cutoff": 1}
        assert summary["called_by_tc_class"] == {"2": 1, "3": 1} and summary["called_by_tc_family"] == {"2.A.1": 1, "3.A.1": 1}
        assert summary["not_assessed_reasons"] == {"too_long": 1, "unknown_residue": 1}
        assert summary["distance_histogram"] == {"0.3-0.4": 1, "0.5-0.6": 1, "0.8-0.9": 1}
        assert summary["max_distance"] == 0.55 and summary["call_method"] == "funsuite-heuristic:contp-distance-cutoff"
        assert summary["contp"]["version"] == "1.0.0" and summary["contp"]["device"] == "mps" and summary["contp"]["device_requested"] == "auto"
        assert summary["contp"]["proteins_scored_now"] == 5 and "Non-Commercial" in summary["contp"]["licence"]

    def test_the_tool_run_records_the_model_and_the_files(self, annotated):
        sample, report = annotated
        run = next(r for r in report.tool_runs if r.annotator == ANNOTATOR)
        assert (run.status, run.tool, run.tool_version, run.version_source) == ("done", "ConTP", "1.0.0", "pinned")
        assert (run.keys_searched, run.keys_with_rows) == (5, 4)
        names = [d.name for d in run.databases]
        assert "ConTP TC checkpoint" in names and any(n.startswith("ESM-2 650M") for n in names)
        manifest = json.loads((sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())
        parameters = manifest["parameters"]
        assert parameters["max_residues"] == 2000 and parameters["code_commit"] == cp.CONTP_COMMIT and parameters["esm2_sha256"] == cp.ESM2_FILES["esm2_t33_650M_UR50D.pt"][1]
        assert "contp_max_distance" not in json.dumps(parameters) and "max_distance" not in parameters  # the cut-off is the reading key's
        assert parameters["device"] == "recorded, not keyed"

    def test_a_transporter_row_changes_no_level_and_no_role(self, annotated):
        """The rows are a vote read only by P7's rule: alone they leave every gene at E5 / unknown."""
        _sample, report = annotated
        assert {g.level for g in report.genes} == {"E5"} and {g.role for g in report.genes} == {"unknown"}

    def test_a_rerun_reads_the_cache_and_writes_the_same_bytes(self, annotated):
        sample, _report = annotated
        table = sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)
        first = table.read_bytes()
        assert StubDriver.calls == [5]
        raw = sorted(p.name for p in (sample / "bgc_annotate" / "raw" / ANNOTATOR).glob("*/*"))
        assert raw == [annotator.ANSWER_FILE]
        report = _run(sample)
        assert StubDriver.calls == [5] and table.read_bytes() == first
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["contp"]["proteins_from_cache"] == 5 and summary["proteins"]["scored"] == 3

    def test_a_new_cutoff_re_reads_the_kept_answers_and_runs_no_model(self, tmp_path, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        key = json.loads((sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())["cache_key"]
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "contp_max_distance", 0.95)
        report = _run(sample)
        assert StubDriver.calls == [5]  # the driver did not run again
        assert json.loads((sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())["cache_key"] == key
        assert {r["locus_tag"] for r in _table(sample) if r["qualifiers"]["status"] == "called"} == {"GENE_NEAR", "GENE_FAR", "GENE_EDGE"}
        assert report.metadata["annotator_summaries"][ANNOTATOR]["max_distance"] == 0.95
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "contp_max_distance", 0.2)
        _run(sample)
        assert StubDriver.calls == [5] and [r for r in _table(sample) if r["qualifiers"]["status"] == "called"] == []

    def test_the_options_are_part_of_the_cache_key(self, tmp_path, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        manifest = sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json"
        key = json.loads(manifest.read_text())["cache_key"]
        monkeypatch.setitem(TOOL_DEFAULTS["contp"], "max_residues", 3000)
        _run(sample)
        assert json.loads(manifest.read_text())["cache_key"] != key and StubDriver.calls == [5, 5]

    def test_chunks_give_the_rows_one_run_gives(self, tmp_path, monkeypatch):
        whole = _tree(tmp_path / "one")
        _run(whole)
        monkeypatch.setattr(Contp, "chunk_size", 2)
        split = _tree(tmp_path / "two")
        _run(split, cpus=1)
        assert sorted(StubDriver.calls) == [1, 2, 2, 5]
        read = lambda s: (s / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()  # noqa: E731
        assert read(whole) == read(split)

    def test_a_missing_file_stops_the_annotator_before_any_work(self, tmp_path, monkeypatch):
        monkeypatch.setattr(annotator.cp, "missing_contp_assets", lambda root=None, hub_dir=None, deep=False: ["ConTP file missing or changed: x"])
        sample = _tree(tmp_path)
        report = _run(sample)
        run = next(r for r in report.tool_runs if r.annotator == ANNOTATOR)
        assert run.status == "failed" and "ConTP file missing" in (run.reason or "") and StubDriver.calls == []

    def test_the_device_is_the_defaults_table_s_and_is_passed_to_the_driver(self, tmp_path, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        assert StubDriver.devices == ["auto"]
        monkeypatch.setitem(TOOL_DEFAULTS["contp"], "device", "cpu")
        _run(_tree(tmp_path / "again"))
        assert StubDriver.devices == ["auto", "cpu"]


# --------------------------------------------------------------------------------------------------------------------
# The standalone command, the adapter, the switches


def test_funsuite_contp_writes_its_table_and_record(tmp_path):
    proteins = [(sequence_key(seq), seq) for seq in PROTEINS.values()]
    identities = {sequence_key(seq): ((tag,), ("BGC_X",)) for tag, seq in PROTEINS.items()}
    record = run_contp(proteins, tmp_path / "out", 2, fresh_limit(), identities=identities, driver=StubDriver(), device="cpu")
    assert record["queries"] == 5 and record["queries_scored"] == 3 and record["queries_not_assessed"] == 2 and record["queries_within_cutoff"] == 2
    assert record["method"] == "upstream:contp@1.0.0" and record["max_distance"] == 0.55 and record["commit"] == cp.CONTP_COMMIT
    assert record["driver"]["device"] == "cpu" and "Non-Commercial" in record["licence"]
    rows = list(csv.DictReader((tmp_path / "out" / annotator.STANDALONE_TABLE).open(), delimiter="\t"))
    assert len(rows) == 5 and list(rows[0]) == list(annotator.STANDALONE_COLUMNS)
    by = {r["locus_tags"]: r for r in rows}
    assert (by["GENE_NEAR"]["tc_prototype"], by["GENE_NEAR"]["distance"], by["GENE_NEAR"]["within_cutoff"], by["GENE_NEAR"]["tc_class"]) == ("2.A.1.2", "0.3", "true", "2")
    assert (by["GENE_FAR"]["within_cutoff"], by["GENE_EDGE"]["within_cutoff"]) == ("false", "true")
    assert by["GENE_LONG"]["status"] == "not_assessed" and "ceiling" in by["GENE_LONG"]["reason"] and by["GENE_LONG"]["distance"] == ""
    assert [p.name for p in (tmp_path / "out" / "raw").iterdir()] == [annotator.ANSWER_FILE]
    assert json.loads((tmp_path / "out" / annotator.STANDALONE_RECORD).read_text()) == record


class TestTheSwitches:
    def _main(self, monkeypatch, tmp_path, *argv: str) -> list[str]:
        """Run ``funsuite bgc-annotate`` with the runner stubbed; return the annotators it was given."""
        from types import SimpleNamespace

        from funsuite_bgc_np import cli

        sample = _tree(tmp_path)
        seen: list[list[str]] = []

        def fake_run(scope, out, annotators, **kwargs):  # noqa: ANN001
            seen.append([a.name for a in annotators])
            return SimpleNamespace(status="annotated", tool_runs=[], metadata={}, step_status=None)

        monkeypatch.setattr(cli, "run_bgc_annotate", fake_run)
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: None)
        cli.main(["bgc-annotate", str(sample), "--log-dir", str(tmp_path / "logs"), *argv])
        return seen[0]

    def test_no_contp_removes_it_from_the_defaults(self, monkeypatch, tmp_path):
        assert self._main(monkeypatch, tmp_path / "a") == default_annotator_names()
        assert self._main(monkeypatch, tmp_path / "b", "--no-contp") == [n for n in default_annotator_names() if n != ANNOTATOR]
        both = self._main(monkeypatch, tmp_path / "c", "--no-contp", "--no-hitec")
        assert both == [n for n in default_annotator_names() if n not in (ANNOTATOR, "ec_predictor_hitec")]

    def test_no_contp_with_an_explicit_list_keeps_the_rest(self, monkeypatch, tmp_path):
        assert self._main(monkeypatch, tmp_path, "--annotators", "context_ingest", "--no-contp") == ["context_ingest"]

    def test_no_contp_with_the_annotator_named_is_an_error(self, monkeypatch, tmp_path):
        with pytest.raises(SystemExit) as error:
            self._main(monkeypatch, tmp_path, "--annotators", f"context_ingest,{ANNOTATOR}", "--no-contp")
        assert error.value.code == 2

    def test_the_commands_parse(self):
        from funsuite_bgc_np.cli import build_parser

        parser = build_parser()
        assert parser.parse_args(["contp", "x", "--cpus", "3"]).command == "contp"
        args = parser.parse_args(["contp", "--fasta", "p.faa", "-o", "out", "--device", "cpu"])
        assert (args.fasta, args.output_dir, args.device) == ("p.faa", "out", "cpu") and parser.parse_args(["contp", "x"]).device is None
        assert parser.parse_args(["bootstrap-contp"]).command == "bootstrap-contp"
        assert parser.parse_args(["bgc-annotate", "x", "--no-contp"]).no_contp is True
        assert parser.parse_args(["bgc-annotate", "x"]).no_contp is False
        assert parser.parse_args(["contp", "x"]).timeout_min == TOOL_TIMEOUTS_MIN["contp"]


class TestTheWebJob:
    def test_a_job_runs_it_by_default_and_records_it(self):
        from funsuite_bgc_np.server.pipeline_runner import job_parameters

        kwargs = dict(
            mining_tools=["antismash"], cpus=2, skip_corefinder=True, skip_bigscape=True, skip_mibig_blast=True,
            starfish_sketch_merge_bp=100, icsbgc_skip_cassis=False, deeppk=False, chamois=False,
        )
        on = job_parameters(**kwargs)["bgc_annotate"]
        assert ANNOTATOR in on["annotators"]
        assert on["contp"]["requested"] is True and on["contp"]["version"] == "1.0.0" and on["contp"]["commit"] == cp.CONTP_COMMIT
        assert on["contp"]["options"] == TOOL_DEFAULTS["contp"] and sorted(on["contp"]["checkpoint_sha256"]) == ["substrate", "tc"]
        assert on["thresholds"]["contp_max_distance"] == 0.55
        off = job_parameters(**kwargs, contp=False)["bgc_annotate"]
        assert ANNOTATOR not in off["annotators"] and off["contp"] == {"requested": False} and "ec_predictor_hitec" in off["annotators"]
        both = job_parameters(**kwargs, contp=False, hitec=False)["bgc_annotate"]
        assert ANNOTATOR not in both["annotators"] and "ec_predictor_hitec" not in both["annotators"]


class TestTheWorkflow:
    @staticmethod
    def _common(config: dict) -> dict:
        from test_annotation_runner import _parse_common

        return _parse_common(config)

    def test_the_default_list_holds_it_and_the_off_switch_removes_it(self):
        assert ANNOTATOR in self._common({})["BGC_ANNOTATE_DEFAULT_ANNOTATORS"]
        listed = self._common({})["_bgc_annotate_annotators"]()
        assert listed.index(ANNOTATOR) < listed.index("curated_match")  # T600: curated_match is registered after it (T680 virulence_families, T682 effector_predict and T692 self_resistance come between)
        for off in (False, "false", "No", "off", "0"):
            names = self._common({"bgc_annotate": {"contp": {"enabled": off}}})["_bgc_annotate_annotators"]()
            assert ANNOTATOR not in names and names == [n for n in listed if n != ANNOTATOR], off
        for on in (True, "true", None, "yes"):
            assert self._common({"bgc_annotate": {"contp": {"enabled": on}}})["_bgc_annotate_annotators"]() == listed, on

    def test_naming_it_while_it_is_switched_off_stops_the_parse(self):
        from test_annotation_runner import _WorkflowError

        with pytest.raises(_WorkflowError, match="contp"):
            self._common({"tools": {"bgc_annotate": [ANNOTATOR]}, "bgc_annotate": {"contp": {"enabled": False}}})
        names = self._common({"tools": {"bgc_annotate": [ANNOTATOR]}})["_bgc_annotate_annotators"]()
        assert names == [ANNOTATOR]

    def test_the_adapter_runs_funsuite_contp(self, tmp_path):
        sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
        try:
            from adapters.contp import ContpAdapter
            from factory import ToolAdapterFactory
        finally:
            sys.path.pop(0)
        assert ToolAdapterFactory.get_adapter("contp").__class__ is ContpAdapter
        calls: list[list[str]] = []
        adapter = ContpAdapter()
        adapter._execute_command = lambda cmd, log_file=None: calls.append(list(cmd))  # type: ignore[method-assign]
        out = adapter.run(Path("results/S/consolidated/fungi_bgc_consolidated.json"), tmp_path / "o", threads=3, log_file=tmp_path / "l.log")
        assert out == tmp_path / "o" / "contp.json"
        assert calls[0][:3] == ["funsuite", "contp", "results/S/consolidated/fungi_bgc_consolidated.json"] and "--cpus" in calls[0]
        adapter.run(Path("p.faa"), tmp_path / "o2", threads=1, log_file=tmp_path / "l.log")
        assert calls[1][:4] == ["funsuite", "contp", "--fasta", "p.faa"]


# --------------------------------------------------------------------------------------------------------------------
# Integration: the real checkpoints in the helper environment (skips naming what is missing)


@pytest.mark.integration
class TestTheRealModel:
    def _ready(self) -> None:
        if not os.environ.get("FUNSUITE_CONTP_ENV"):
            pytest.skip("FUNSUITE_CONTP_ENV is not set (funsuite setup --tools contp creates the helper environment)")
        status = cp.check_contp_health()
        if not status["ready"]:
            pytest.skip("ConTP is not installed: " + "; ".join(status["errors"])[:300])

    def test_six_af293_proteins_name_the_known_tc_prototypes(self, tmp_path):
        self._ready()
        proteins = [(r.id, str(r.seq)) for r in SeqIO.parse(str(FIXTURE / "af293_six.fasta"), "fasta")]
        expected = {row["locus_tag"]: row for row in csv.DictReader((FIXTURE / "af293_six.tsv").open(), delimiter="\t")}
        assert len(proteins) == 6 and set(expected) == {name for name, _ in proteins}
        record = run_contp(proteins, tmp_path / "out", 2, TimeLimit.fixed("test", 1200, "test"))
        rows = {r["query"]: r for r in csv.DictReader((tmp_path / "out" / annotator.STANDALONE_TABLE).open(), delimiter="\t")}
        for tag, want in expected.items():
            got = rows[tag]
            assert got["tc_prototype"] == want["tc_prototype"], tag
            assert abs(float(got["distance"]) - float(want["distance"])) < 0.005, tag  # the CPU and the GPU agree to 1e-5; 0.005 is a margin
            assert got["within_cutoff"] == want["within_0_55"], tag
        assert record["tool_version"] == "1.0.0" and record["driver"]["torch"] == cp.CONTP_PINNED_VERSIONS["torch"]
        assert record["driver"]["device"] in ("cpu", "mps", "cuda")
