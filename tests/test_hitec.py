"""BGC Annotate: EC numbers predicted by HIT-EC 2.0.0, the ML voter of the EC consensus (T471; ``docs/bgc_annotate.md`` §4.1,
§5, §8, §9 and §26; board decision 58).

``funsuite setup --tools hitec`` (:mod:`funsuite_bgc_np.hitec`) downloads the release asset ``model.ckpt`` of HIT-EC v2.0.0 and
four files of the tag's code archive, each pinned by size and sha256; the batch driver (:mod:`funsuite_bgc_np.hitec_driver`)
runs in ``funsuite-hitec``, imports upstream's ``model.model.Model``, loads the checkpoint and scores the proteins; the
annotator ``ec_predictor_hitec`` (:mod:`funsuite_bgc_np.bgc_annotate.hitec`) writes ``ec_prediction`` rows.

The unit tier runs no model: the driver's real ``run_batch`` is called in process with stand-ins for the three places torch is
used (``load``, ``score`` and ``configure``): a deterministic scorer that raises chosen classes of a synthetic label table with
exactly the checkpoint's heads (7, 72, 268 and 4,255 classes), so the windowing, the threshold, the partial-EC rule, the
per-class maximum over windows, the rows, the cache and the report are the real code's. The integration tests at the end run
the real checkpoint in the helper environment on five Swiss-Prot proteins (``FUNSUITE_HITEC_ENV`` and the setup assets needed;
they skip naming what is missing).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import sys
import tarfile
from pathlib import Path
from typing import Any

import pytest
import yaml
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import hitec as ht
from funsuite_bgc_np import hitec_driver as drv
from funsuite_bgc_np import setup_envs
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
from funsuite_bgc_np.bgc_annotate import hitec as annotator
from funsuite_bgc_np.bgc_annotate.hitec import ANNOTATOR, EcPredictorHitec, protein_rows, run_hitec
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.reporting import TimeLimit
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL, required_tools_for_step

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "hitec"
SAMPLE = "NC_TEST.1"


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


# --------------------------------------------------------------------------------------------------------------------
# A synthetic label table with the checkpoint's heads, and a stand-in model


def synthetic_classes() -> list[str]:
    """4,255 four-part EC numbers whose distinct prefixes are exactly 7, 72 and 268 (the heads of the released checkpoint),
    sorted as a ``LabelEncoder`` sorts its classes."""
    level2 = [(a, b) for a, count in zip(range(1, 8), (11, 11, 10, 10, 10, 10, 10), strict=True) for b in range(1, count + 1)]
    assert len(level2) == 72
    level3 = [(a, b, c) for index, (a, b) in enumerate(level2) for c in range(1, (4 if index < 52 else 3) + 1)]
    assert len(level3) == 268
    classes = [f"{a}.{b}.{c}.{d}" for index, (a, b, c) in enumerate(level3) for d in range(1, (16 if index < 235 else 15) + 1)]
    assert len(classes) == 4255
    return sorted(classes)


CLASSES = synthetic_classes()
LABELS = drv.level_labels(CLASSES)
OFFSETS = (0, 7, 79, 347)
#: The vocabulary of the real tokenizer (utils/tokenizer.pickle: a character tokenizer, case-insensitive; U, B, Z, O, J and * are
#: not in it and are dropped).
WORD_INDEX = dict(zip("lagveisdkrtpnfqyhmcwx", range(1, 22), strict=True))
TOKEN_W, TOKEN_C = WORD_INDEX["w"], WORD_INDEX["c"]
#: The classes the stand-in scorer raises: a complete EC for a window that holds a W, a partial one (level 3 only) for a window
#: that holds a C and no W.
COMPLETE_EC = CLASSES[100]
PARTIAL_PREFIX = ".".join(CLASSES[2000].split(".")[:3])


class StubTokenizer:
    """The real tokenizer's behaviour on residues: lower-case, a residue it does not know is dropped."""

    def texts_to_sequences(self, texts: list[str]) -> list[list[int]]:
        return [[WORD_INDEX[c] for c in text.lower() if c in WORD_INDEX] for text in texts]


def raise_class(vector: list[float], level: int, name: str, value: float) -> None:
    vector[OFFSETS[level - 1] + LABELS[level - 1].index(name)] = value


def stub_score(_model: Any, rows: list[list[int]], _batch: int) -> list[list[float]]:
    """The probabilities the stand-in model gives each input row (1,024 positions: the token 22, the residues, zeros)."""
    out = []
    for row in rows:
        assert len(row) == drv.MODEL_POSITIONS and row[0] == drv.BOS_TOKEN
        residues = {token for token in row[1:] if token}
        vector = [0.01] * sum(drv.LEVEL_SIZES)
        if TOKEN_W in residues:
            for level in (1, 2, 3, 4):
                raise_class(vector, level, ".".join(COMPLETE_EC.split(".")[:level]), 0.95 if level < 4 else 0.9)
        elif TOKEN_C in residues:
            for level in (1, 2, 3):
                raise_class(vector, level, ".".join(PARTIAL_PREFIX.split(".")[:level]), 0.8)
            raise_class(vector, 4, CLASSES[2000], 0.3)  # under the threshold: no complete EC
        out.append(vector)
    return out


def stub_load(_request: dict[str, Any]) -> tuple[Any, Any, list[list[str]]]:
    return object(), StubTokenizer(), LABELS


class StubDriver(ht.HitecDriver):
    """The launcher with the real ``run_batch`` in process in place of the subprocess (the model's three places stubbed)."""

    calls: list[int] = []

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("python", "/nonexistent")
        super().__init__(*args, **kwargs)

    def predict(self, sequences, min_probability, max_tokens, stride, batch_size):  # type: ignore[no-untyped-def]
        StubDriver.calls.append(len(sequences))
        request = {
            "version": drv.PROTOCOL_VERSION,
            "sequences": [{"id": name, "sequence": sequence} for name, sequence in sequences],
            "min_probability": min_probability,
            "max_tokens": max_tokens,
            "stride": stride,
            "batch_size": batch_size,
            "threads": 1,
        }
        answer = drv.run_batch(request, load=stub_load, score=stub_score, configure=lambda _threads: "0.0-stub")
        json.loads(json.dumps(answer))  # the answer is JSON
        self.runs += 1
        self.report = {key: answer.get(key) for key in ("torch", "python", "threads", "proteins_scored", "windows", "wall_time_s")}
        return self._proteins(answer, [name for name, _ in sequences])


def _residues(length: int, seed: int, extra: str = "") -> str:
    """A deterministic protein of ``length`` residues with no W and no C, then ``extra`` written over its end."""
    alphabet = "AGVLIEDKRTPNFQYHMS"
    state = seed
    out = []
    for _ in range(length):
        state = (state * 1103515245 + 12345) % (2**31)
        out.append(alphabet[state % len(alphabet)])
    text = "".join(out)
    return text[: len(text) - len(extra)] + extra if extra else text


#: Three short proteins (a W: a complete EC; a C: a partial EC; neither: abstains) and one of 2,500 residues whose only W lies in
#: its last 100 residues (the C-terminal window sees it and the first one does not).
PROTEINS = {
    "GENE_W": _residues(300, 1, "W"),
    "GENE_C": _residues(280, 2, "C"),
    "GENE_NONE": _residues(260, 3),
    "GENE_LONG": _residues(2500, 4, "W" + "A" * 90),
}
BGCS = {"BGC_A": ["GENE_W", "GENE_C"], "BGC_B": ["GENE_NONE", "GENE_LONG"]}


#: The real assets check, taken before the autouse stand-in below replaces it.
REAL_MISSING_ASSETS = ht.missing_hitec_assets


@pytest.fixture(autouse=True)
def _stub_the_driver(monkeypatch, tmp_path):
    StubDriver.calls = []
    monkeypatch.setattr(EcPredictorHitec, "driver_class", StubDriver)
    # the annotator's describe() checks the installed assets: a stand-in installation of the right shape
    monkeypatch.setattr(ht, "missing_hitec_assets", lambda root=None: [])
    monkeypatch.setattr(annotator.ht, "missing_hitec_assets", lambda root=None: [])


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
        "created_at": "2026-10-28T00:00:00Z",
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
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [EcPredictorHitec()], cpus=cpus)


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
        assert ht.HITEC_VERSION == "2.0.0" and ht.HITEC_TAG == "v2.0.0"
        assert ht.HITEC_COMMIT == "c4779b6cbd88b90c92f1c4aeaafeee5c16d95645"
        assert ht.HITEC_CHECKPOINT == (445_155_959, "f9e84975d7e06dbd2fd96e218ddad37fdab51c4ff2ee6d10b65b58b8fcbc9da8")
        assert ht.HITEC_CHECKPOINT_URL == "https://github.com/datax-lab/HIT-EC/releases/download/v2.0.0/model.ckpt"
        assert ht.HITEC_ARCHIVE_URL == "https://github.com/datax-lab/HIT-EC/archive/refs/tags/v2.0.0.tar.gz"
        assert ht.HITEC_ARCHIVE[0] == 4_788_982 and len(ht.HITEC_ARCHIVE[1]) == 64
        assert sorted(ht.HITEC_CODE_FILES) == ["LICENSE", "model/model.py", "utils/label_encoder.pkl", "utils/tokenizer.pickle"]
        assert all(len(digest) == 64 for _size, digest in ht.HITEC_CODE_FILES.values())

    def test_the_provenance_labels(self):
        assert ht.hitec_method() == "upstream:hit-ec@2.0.0"
        assert annotator.WINDOWING_METHOD == "funsuite-heuristic:hitec-windowing"
        assert annotator.PARTIAL_METHOD == "funsuite-heuristic:hitec-partial-ec"

    def test_the_threshold_and_the_windows_live_in_the_defaults_table(self):
        assert TOOL_DEFAULTS["bgc_annotate"]["hitec_min_probability"] == 0.4
        assert TOOL_DEFAULTS["hitec"] == {"max_tokens": 1023, "stride": 512, "batch_size": 8}
        assert "hitec" in FIXED_SECTIONS and TOOL_TIMEOUTS_MIN["hitec"] == 1440
        assert drv.MODEL_POSITIONS == 1024 and drv.MODEL_CONFIG == {"ah": 2, "dr": 0.1, "beta": 0.59, "output_dims": [7, 72, 268, 4255]}

    @pytest.mark.parametrize("env_file", [ht.HITEC_ENV_FILE, ht.HITEC_MACOS_ENV_FILE])
    def test_the_environment_spec_pins_what_the_preflight_checks(self, env_file):
        # T497: the macOS spec carries the same pins as the shared one, so the pre-flight is true on either
        spec = yaml.safe_load((REPO_ROOT / env_file).read_text(encoding="utf-8"))
        assert spec["name"] == ht.HITEC_ENV_NAME == "funsuite-hitec" and spec["channels"] == ["conda-forge"]
        pins = {}
        for dependency in spec["dependencies"]:
            name, _, rest = dependency.partition("=")
            pins[name] = rest.split("=")[0]
        for dist, version in ht.HITEC_PINNED_VERSIONS.items():
            assert pins["pytorch" if dist == "torch" else dist] == version, dist  # conda-forge calls torch "pytorch"
        assert pins["python"].startswith("3.12")
        # the CPU build of torch: a CUDA build must never be picked
        assert "pytorch=2.14.1=cpu*" in spec["dependencies"]
        assert set(ht.HITEC_PINNED_VERSIONS) == set(ht.HITEC_PACKAGES)

    def test_the_macos_spec_differs_from_the_shared_one_by_the_accelerate_blas_alone(self):
        shared = yaml.safe_load((REPO_ROOT / ht.HITEC_ENV_FILE).read_text(encoding="utf-8"))
        macos = yaml.safe_load((REPO_ROOT / ht.HITEC_MACOS_ENV_FILE).read_text(encoding="utf-8"))
        assert not any(isinstance(d, dict) for d in macos["dependencies"]), "no pip section"
        assert [d for d in macos["dependencies"] if d not in shared["dependencies"]] == ["libblas=*=*accelerate"]
        assert [d for d in shared["dependencies"] if d not in macos["dependencies"]] == []
        assert {k: v for k, v in macos.items() if k != "dependencies"} == {k: v for k, v in shared.items() if k != "dependencies"}
        # no rule environment: a Snakemake rule would rename its environment (and force every host to run setup again)
        assert not (REPO_ROOT / "workflow/envs/hitec_macos.post-deploy.sh").exists()
        assert not (REPO_ROOT / "workflow/envs/hitec.post-deploy.sh").exists()
        for smk in (REPO_ROOT / "workflow").rglob("*.smk"):
            assert "envs/hitec" not in smk.read_text(encoding="utf-8"), smk.name
        assert "envs/hitec" not in (REPO_ROOT / "workflow/Snakefile").read_text(encoding="utf-8")

    def test_it_is_created_from_the_macos_spec_on_macos_only(self):
        base = next(spec for spec in setup_envs.TOOL_ENV_SPECS if spec.key == "hitec")
        assert setup_envs.for_host(base, "linux").file == ht.HITEC_ENV_FILE
        macos = setup_envs.for_host(base, "darwin")
        assert macos.file == ht.HITEC_MACOS_ENV_FILE and macos.post_deploy is None and macos.rosetta is False
        assert TOOL_ENVS["hitec"].file == (ht.HITEC_MACOS_ENV_FILE if sys.platform == "darwin" else ht.HITEC_ENV_FILE)
        # the pre-flight names both files, so a Mac user is told the file that was used
        assert ht.HITEC_ENV_FILE in ht.HITEC_HELPER_ENV_HINT and ht.HITEC_MACOS_ENV_FILE in ht.HITEC_HELPER_ENV_HINT

    def test_it_is_a_setup_tool_with_a_helper_env_and_a_pre_flight_name(self):
        assert "hitec" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["hitec"].helpers == ("hitec",)
        spec = TOOL_ENVS["hitec"]
        assert (spec.name, spec.variable, spec.carries_funsuite, spec.rosetta) == ("funsuite-hitec", "FUNSUITE_HITEC_ENV", False, False)
        assert ht.HITEC_DIR_VAR == "FUNSUITE_HITEC_DIR"

    def test_it_is_a_default_annotator_the_vocabulary_names(self):
        vocab = vocabulary()
        assert vocab.annotators[ANNOTATOR] == {"card": "T471", "default": True}
        assert ANNOTATOR in ANNOTATORS and ANNOTATOR in default_annotator_names()
        entry = vocab.feature_types["ec_prediction"]
        assert [(e.card, e.annotator, e.evidence_class) for e in entry.emitters] == [("T471", ANNOTATOR, "ml_prediction")]
        assert required_tools_for_step("bgc_annotate", annotators=[ANNOTATOR]) == ["hitec", "enzyme"]  # T474: its ECs are checked against ENZYME
        assert annotator_tools([ANNOTATOR]) == ["hitec", "enzyme"]
        assert [a.name for a in resolve_annotators(["context_ingest", ANNOTATOR])] == ["context_ingest", ANNOTATOR]

    def test_an_ec_prediction_never_informs_a_level(self):
        policies = yaml.safe_load((REPO_ROOT / "src/funsuite_bgc_np/resources/annotation_policies.yaml").read_text(encoding="utf-8"))
        assert "ec_prediction" in policies["never_informs_level"]["feature_types"]
        assert tuple(int(part) for part in policies["version"].split(".")) >= (1, 7, 0)  # T471 bumped it to 1.7.0; later cards bump on


# --------------------------------------------------------------------------------------------------------------------
# The installation (a synthetic archive, the real installer) and the pre-flight


def _archive(directory: Path, files: dict[str, bytes], commit: str) -> Path:
    """A tag archive as GitHub makes it: one top directory, a global pax header naming the commit."""
    path = directory / "tag.tar.gz"
    with tarfile.open(path, "w:gz", format=tarfile.PAX_FORMAT, pax_headers={"comment": commit}) as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(f"{ht.HITEC_ARCHIVE_PREFIX}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        # a member that would write outside the target if the archive's own paths were used
        evil = tarfile.TarInfo(f"{ht.HITEC_ARCHIVE_PREFIX}/../../evil.txt")
        evil.size = 4
        tar.addfile(evil, io.BytesIO(b"evil"))
    return path


@pytest.fixture
def installer(tmp_path, monkeypatch):
    """The installer with small pins: a synthetic archive and checkpoint, served by a stand-in download."""
    files = {name: f"content of {name}\n".encode() for name in ht.HITEC_CODE_FILES}
    commit = "a" * 40
    archive = _archive(tmp_path, files, commit)
    checkpoint = b"c" * 1000
    monkeypatch.setattr(ht, "HITEC_COMMIT", commit)
    monkeypatch.setattr(ht, "HITEC_CODE_FILES", {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in files.items()})
    monkeypatch.setattr(ht, "HITEC_ARCHIVE", (archive.stat().st_size, hashlib.sha256(archive.read_bytes()).hexdigest()))
    monkeypatch.setattr(ht, "HITEC_CHECKPOINT", (len(checkpoint), hashlib.sha256(checkpoint).hexdigest()))
    served = {ht.HITEC_ARCHIVE_URL: archive.read_bytes(), ht.HITEC_CHECKPOINT_URL: checkpoint}
    downloads: list[str] = []

    def download(url, target, size, digest, reporter=None):  # noqa: ANN001
        downloads.append(url)
        data = served[url]
        assert (len(data), hashlib.sha256(data).hexdigest()) == (size, digest)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    monkeypatch.setattr(ht, "_download", download)
    return tmp_path / "hitec-root", downloads


@pytest.fixture
def real_assets_check(monkeypatch):
    monkeypatch.setattr(ht, "missing_hitec_assets", REAL_MISSING_ASSETS)


@pytest.mark.usefixtures("real_assets_check")
class TestTheInstallation:
    def test_bootstrap_installs_the_pinned_files_and_nothing_else(self, installer, tmp_path):
        root, downloads = installer
        assert ht.missing_hitec_assets(root)  # nothing there yet, and the message says how to fix it
        assert "funsuite setup --tools hitec" in ht.missing_hitec_assets(root)[0]
        ht.bootstrap_hitec(target_dir=root)
        assert downloads == [ht.HITEC_ARCHIVE_URL, ht.HITEC_CHECKPOINT_URL]
        assert ht.missing_hitec_assets(root) == []
        assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()) == sorted(
            [ht.HITEC_CHECKPOINT_NAME, ht.HITEC_MANIFEST, *(f"code/{name}" for name in ht.HITEC_CODE_FILES)]
        )
        assert not (tmp_path / "evil.txt").exists() and not (root / "evil.txt").exists()
        manifest = json.loads((root / ht.HITEC_MANIFEST).read_text())
        assert manifest["commit"] == ht.HITEC_COMMIT and manifest["tag"] == "v2.0.0" and manifest["licence"].startswith("MIT")

    def test_bootstrap_is_idempotent_and_repairs_a_changed_file(self, installer):
        root, downloads = installer
        ht.bootstrap_hitec(target_dir=root)
        downloads.clear()
        ht.bootstrap_hitec(target_dir=root)
        assert downloads == []
        (root / "code" / "model" / "model.py").write_text("changed")
        problems = ht.missing_hitec_assets(root)
        assert len(problems) == 1 and "model.py" in problems[0]
        ht.bootstrap_hitec(target_dir=root)
        assert downloads == [ht.HITEC_ARCHIVE_URL] and ht.missing_hitec_assets(root) == []

    def test_a_truncated_or_altered_checkpoint_fails_the_preflight(self, installer):
        root, _ = installer
        ht.bootstrap_hitec(target_dir=root)
        checkpoint = ht.checkpoint_path(root)
        checkpoint.write_bytes(b"c" * 999)
        assert "missing or truncated" in ht.missing_hitec_assets(root)[0]
        checkpoint.write_bytes(b"d" * 1000)  # the pinned size, another content
        assert "does not match the pinned sha256" in ht.missing_hitec_assets(root)[0]

    def test_an_archive_of_another_commit_installs_nothing(self, installer, monkeypatch):
        root, _ = installer
        monkeypatch.setattr(ht, "HITEC_COMMIT", "b" * 40)
        with pytest.raises(RuntimeError, match="names the commit"):
            ht.bootstrap_hitec(target_dir=root)
        assert not (root / "code").exists()

    def test_a_member_that_is_not_the_pinned_file_installs_nothing(self, installer, monkeypatch):
        root, _ = installer
        monkeypatch.setitem(ht.HITEC_CODE_FILES, "LICENSE", (5, "0" * 64))
        with pytest.raises(RuntimeError, match="not the pinned file"):
            ht.bootstrap_hitec(target_dir=root)

    def test_the_asset_root_follows_the_variable(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FUNSUITE_HITEC_DIR", str(tmp_path / "elsewhere"))
        assert ht.hitec_root() == (tmp_path / "elsewhere").resolve()
        assert "FUNSUITE_HITEC_DIR names this directory" in ht.missing_hitec_assets()[0]


class TestThePreflight:
    def test_without_the_variable_the_message_names_it_and_the_remedy(self, monkeypatch):
        monkeypatch.delenv("FUNSUITE_HITEC_ENV", raising=False)
        monkeypatch.setattr(ht, "hitec_asset_problems", lambda root=None: {"checkpoint": [], "code": []})
        status = ht.check_hitec_health()
        assert status["ready"] is False and status["binaries"]["hitec_env_python"] is False
        assert "FUNSUITE_HITEC_ENV" in status["errors"][0] and "funsuite setup --tools hitec" in status["errors"][0]

    def test_a_wrong_version_is_a_failure_naming_the_pin(self, monkeypatch, tmp_path):
        python = tmp_path / "bin" / "python"
        python.parent.mkdir()
        python.write_text("")
        monkeypatch.setenv("FUNSUITE_HITEC_ENV", str(tmp_path))
        monkeypatch.setattr(ht, "hitec_asset_problems", lambda root=None: {"checkpoint": [], "code": []})
        monkeypatch.setattr(ht, "module_status", lambda _python, modules: {dist: True for dist in modules.values()})
        monkeypatch.setattr(ht, "unmet_requirements", lambda _python, _dist: [])
        monkeypatch.setattr(ht, "distribution_version", lambda _python, dist: "9.9.9" if dist == "torch" else ht.HITEC_PINNED_VERSIONS[dist])
        status = ht.check_hitec_health()
        assert status["ready"] is False and len(status["errors"]) == 1
        assert "torch 9.9.9" in status["errors"][0] and "2.14.1 is pinned" in status["errors"][0]
        monkeypatch.setattr(ht, "distribution_version", lambda _python, dist: ht.HITEC_PINNED_VERSIONS[dist])
        assert ht.check_hitec_health()["ready"] is True

    def test_the_launcher_refuses_without_an_environment_or_assets(self, monkeypatch, tmp_path):
        monkeypatch.delenv("FUNSUITE_HITEC_ENV", raising=False)
        with pytest.raises(ht.HitecDriverError, match="helper environment not configured"):
            ht.HitecDriver(root=tmp_path, python=None).predict([("a", "AAA")], 0.4, 1023, 512, 8)
        python = tmp_path / "python"
        python.write_text("")
        monkeypatch.setattr(ht, "missing_hitec_assets", REAL_MISSING_ASSETS)  # the real check refuses an empty root
        with pytest.raises(ht.HitecDriverError, match="HIT-EC is not ready"):
            ht.HitecDriver(root=tmp_path / "empty", python=python).predict([("a", "AAA")], 0.4, 1023, 512, 8)


# --------------------------------------------------------------------------------------------------------------------
# The driver's pure functions (the card's rules)


class TestWindowing:
    def test_a_protein_that_fits_is_one_window(self):
        assert drv.window_starts(1, 1023, 512) == [0] and drv.window_starts(1023, 1023, 512) == [0]

    def test_a_longer_protein_has_windows_every_stride_and_a_last_one_anchored_at_the_c_terminus(self):
        assert drv.window_starts(1024, 1023, 512) == [0, 1]
        assert drv.window_starts(1535, 1023, 512) == [0, 512]
        assert drv.window_starts(2500, 1023, 512) == [0, 512, 1024, 1477]
        for n in (1024, 1500, 2047, 2500, 5000, 35_213):
            starts = drv.window_starts(n, 1023, 512)
            assert starts[0] == 0 and starts[-1] == n - 1023 and starts == sorted(set(starts))
            assert all(0 <= start and start + 1023 <= n for start in starts)
            assert all(b - a <= 512 for a, b in zip(starts, starts[1:], strict=False))  # nothing is left unscored between windows

    def test_the_model_input_is_upstreams_row(self):
        row = drv.model_input([5, 6, 7])
        assert len(row) == 1024 and row[:4] == [22, 5, 6, 7] and set(row[4:]) == {0}
        assert len(drv.model_input([1] * 1023)) == 1024
        with pytest.raises(drv.BatchError, match="do not fit"):
            drv.model_input([1] * 1024)

    def test_the_maximum_of_each_class_over_the_windows_is_kept(self):
        assert drv.merge_windows([[0.1, 0.9, 0.2], [0.5, 0.3, 0.2]]) == [0.5, 0.9, 0.2]
        assert drv.merge_windows([[0.1, 0.2]]) == [0.1, 0.2]
        with pytest.raises(ValueError):
            drv.merge_windows([])


class TestTheLabelsAndTheThreshold:
    def test_level_names_are_the_sorted_prefixes_and_the_counts_must_be_the_checkpoints(self):
        assert [len(level) for level in LABELS] == [7, 72, 268, 4255]
        assert LABELS[0] == ["1", "2", "3", "4", "5", "6", "7"] and LABELS[3] == CLASSES
        with pytest.raises(drv.BatchError, match="heads"):
            drv.level_labels(CLASSES[:-1])
        with pytest.raises(drv.BatchError, match="four-part"):
            drv.level_labels(["1.1.1", *CLASSES[1:]])
        with pytest.raises(drv.BatchError, match="not sorted"):
            drv.level_labels(list(reversed(CLASSES)))

    def test_a_class_is_called_strictly_above_the_threshold_and_carries_its_chain(self):
        vector = [0.0] * sum(drv.LEVEL_SIZES)
        ec = CLASSES[7]
        for level in (1, 2, 3, 4):
            raise_class(vector, level, ".".join(ec.split(".")[:level]), (0.99, 0.9, 0.7, 0.41)[level - 1])
        raise_class(vector, 4, CLASSES[8], 0.4)  # exactly the threshold: not called (upstream: probs_l4 > thresh)
        levels = drv.protein_levels(vector, LABELS, 0.4)
        assert [c["ec"] for c in levels["4"]] == [ec] and levels["4"][0]["chain"] == [0.99, 0.9, 0.7, 0.41]
        assert [c["ec"] for c in levels["1"]] == [ec.split(".")[0]] and levels["3"][0]["chain"] == [0.99, 0.9, 0.7]
        raise_class(vector, 4, CLASSES[9], 0.6)
        assert [c["ec"] for c in drv.protein_levels(vector, LABELS, 0.4)["4"]] == [CLASSES[9], ec]  # by decreasing probability


class TestTheDriverBatch:
    def _answer(self, sequences: dict[str, str], **extra: Any) -> dict[str, Any]:
        request = {
            "version": 1,
            "sequences": [{"id": k, "sequence": v} for k, v in sequences.items()],
            "min_probability": 0.4,
            "max_tokens": 1023,
            "stride": 512,
            "batch_size": 8,
            "threads": 2,
            **extra,
        }
        return drv.run_batch(request, load=stub_load, score=stub_score, configure=lambda _threads: "0.0-stub")

    def test_the_four_proteins_complete_partial_abstaining_and_windowed(self):
        answer = self._answer(PROTEINS)
        by_id = {p["id"]: p for p in answer["proteins"]}
        assert [c["ec"] for c in by_id["GENE_W"]["levels"]["4"]] == [COMPLETE_EC] and by_id["GENE_W"]["n_windows"] == 1
        assert by_id["GENE_C"]["levels"]["4"] == [] and [c["ec"] for c in by_id["GENE_C"]["levels"]["3"]] == [PARTIAL_PREFIX]
        assert all(by_id["GENE_NONE"]["levels"][str(level)] == [] for level in (1, 2, 3, 4))
        # 2,500 residues: 4 windows; the W lies in the last 100 residues, so only the C-terminal window scores it and the
        # maximum over the windows keeps it
        assert by_id["GENE_LONG"]["n_windows"] == 4 and by_id["GENE_LONG"]["tokens"] == 2500
        assert [c["ec"] for c in by_id["GENE_LONG"]["levels"]["4"]] == [COMPLETE_EC]
        assert answer["proteins_scored"] == 4 and answer["windows"] == 1 + 1 + 1 + 4

    def test_a_protein_with_no_known_residue_is_skipped_not_scored(self):
        answer = self._answer({"X": "UBZO*"})
        assert answer["proteins"][0]["skipped"] and answer["proteins"][0]["levels"] is None and answer["windows"] == 0

    def test_a_request_of_a_newer_format_is_refused(self):
        with pytest.raises(drv.BatchError, match="format version"):
            self._answer({"A": "AAA"}, version=99)

    def test_a_window_that_leaves_no_room_for_the_start_token_is_refused(self):
        with pytest.raises(drv.BatchError, match="no room"):
            self._answer({"A": "AAA"}, max_tokens=1024)

    def test_main_writes_the_answer_whole_or_not_at_all(self, tmp_path, monkeypatch):
        request = tmp_path / "request.json"
        response = tmp_path / "response.json"
        request.write_text("{not json")
        assert drv.main([str(request), str(response)]) == 2 and not response.exists()
        request.write_text(json.dumps({"version": 1, "code_dir": str(tmp_path), "checkpoint": str(tmp_path / "none"), "sequences": [],
                                       "min_probability": 0.4, "max_tokens": 1023, "stride": 512}))
        monkeypatch.setattr(drv, "configure_torch", lambda _threads: "0.0-stub")
        assert drv.main([str(request), str(response)]) == 1  # the checkpoint is not there: a refusal, no answer
        assert not response.exists() and not response.with_name("response.json.partial").exists()
        assert drv.main([]) == 2


# --------------------------------------------------------------------------------------------------------------------
# The rows


class TestTheRows:
    def _entry(self, **levels: list[tuple[str, list[float]]]) -> dict[str, Any]:
        built = {str(level): [] for level in (1, 2, 3, 4)}
        for key, items in levels.items():
            built[key.removeprefix("l")] = [{"ec": ec, "probability": chain[-1], "chain": chain} for ec, chain in items]
        return {"id": "k", "tokens": 120, "n_windows": 1, "levels": built, "skipped": None}

    def test_a_complete_ec_is_a_row_with_its_chain_and_upstreams_method(self):
        rows = protein_rows(self._entry(l4=[("3.2.1.4", [1.0, 0.99, 0.9, 0.8])]), 0.4)
        assert len(rows) == 1
        row = rows[0]
        assert (row["feature_type"], row["feature_id"], row["method"], row["tool"], row["tool_version"]) == (
            "ec_prediction", "EC:3.2.1.4", "upstream:hit-ec@2.0.0", "HIT-EC", "2.0.0")
        assert (row["evidence_class"], row["level_hint"], row["score"], row["score_kind"]) == ("ml_prediction", "E4", 0.8, "probability")
        assert (row["db_name"], row["db_version"]) == (annotator.CHECKPOINT_DATABASE, "v2.0.0")
        q = row["qualifiers"]
        assert (q["ec"], q["depth"], q["complete"], q["rank"], q["windowed"], q["n_windows"], q["tokens"]) == ("3.2.1.4", 4, True, 1, False, 1, 120)
        assert q["level_probabilities"] == {"1": 1.0, "2": 0.99, "3": 0.9, "4": 0.8}
        assert (q["model"], q["threshold"], q["partial_method"], q["windowing_method"]) == ("HIT-EC 2.0.0", 0.4, None, None)

    def test_without_a_level_4_class_the_deepest_level_with_one_gives_a_partial_ec(self):
        entry = self._entry(l1=[("3", [1.0])], l2=[("3.2", [1.0, 0.9])], l3=[("3.2.1", [1.0, 0.9, 0.5]), ("3.2.2", [1.0, 0.9, 0.45])])
        rows = protein_rows(entry, 0.4)
        assert [r["feature_id"] for r in rows] == ["EC:3.2.1.-", "EC:3.2.2.-"]
        assert all(r["qualifiers"]["depth"] == 3 and r["qualifiers"]["complete"] is False for r in rows)
        assert rows[0]["qualifiers"]["partial_method"] == "funsuite-heuristic:hitec-partial-ec"
        assert protein_rows(self._entry(l2=[("3.2", [1.0, 0.9])]), 0.4)[0]["feature_id"] == "EC:3.2.-.-"
        assert protein_rows(self._entry(l1=[("3", [0.7])]), 0.4)[0]["feature_id"] == "EC:3.-.-.-"

    def test_no_class_above_the_threshold_is_no_row(self):
        assert protein_rows(self._entry(), 0.4) == []
        assert protein_rows({"id": "k", "tokens": 0, "n_windows": 0, "levels": None, "skipped": "no residue"}, 0.4) == []

    def test_a_windowed_protein_says_so(self):
        entry = {**self._entry(l4=[("1.1.1.1", [1.0, 1.0, 1.0, 0.9])]), "n_windows": 4, "tokens": 2500}
        q = protein_rows(entry, 0.4)[0]["qualifiers"]
        assert (q["windowed"], q["n_windows"], q["windowing_method"], q["tokens"]) == (True, 4, "funsuite-heuristic:hitec-windowing", 2500)


# --------------------------------------------------------------------------------------------------------------------
# The annotator in a run


class TestTheAnnotator:
    def test_the_run_writes_the_rows_and_the_summary(self, annotated):
        sample, report = annotated
        assert report.status == "annotated"
        table = _table(sample)
        by_gene = {r["locus_tag"]: r for r in table}
        assert sorted(by_gene) == ["GENE_C", "GENE_LONG", "GENE_W"] and "GENE_NONE" not in by_gene
        assert by_gene["GENE_W"]["feature_id"] == "EC:" + COMPLETE_EC and by_gene["GENE_LONG"]["feature_id"] == "EC:" + COMPLETE_EC
        assert by_gene["GENE_C"]["feature_id"] == f"EC:{PARTIAL_PREFIX}.-"
        assert by_gene["GENE_LONG"]["qualifiers"]["windowed"] is True and by_gene["GENE_LONG"]["qualifiers"]["n_windows"] == 4
        assert by_gene["GENE_W"]["qualifiers"]["windowed"] is False
        assert {r["method"] for r in table} == {"upstream:hit-ec@2.0.0"} and {r["level_hint"] for r in table} == {"E4"}
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["genes"] == 4 and summary["genes_with_row"] == 3 and summary["rows"] == {"gene_rows": 3, "genes": 3}
        assert summary["proteins"] == {"in_scope": 4, "scored": 4, "skipped_no_known_residue": 0, "with_complete_ec": 2,
                                       "with_partial_ec_only": 1, "abstained": 1}
        assert summary["windowed_proteins"] == 1 and summary["windows_scored"] == 7
        assert summary["genes_with_complete_ec"] == 2 and summary["genes_with_partial_ec_only"] == 1
        assert summary["rows_by_depth"] == {"3": 1, "4": 2} and summary["genes_by_complete_ec"] == {"EC:" + COMPLETE_EC: 2}
        assert summary["hitec"]["version"] == "2.0.0" and summary["hitec"]["proteins_scored_now"] == 4
        assert summary["hitec"]["options"] == {**TOOL_DEFAULTS["hitec"], "min_probability": 0.4}

    def test_the_tool_run_records_the_model_and_the_checkpoint(self, annotated):
        _sample, report = annotated
        run = next(r for r in report.tool_runs if r.annotator == ANNOTATOR)
        assert (run.status, run.tool, run.tool_version, run.version_source) == ("done", "HIT-EC", "2.0.0", "pinned")
        assert (run.keys_searched, run.keys_with_rows) == (4, 3)
        assert [(d.name, d.version, d.sha256) for d in run.databases] == [(annotator.CHECKPOINT_DATABASE, "v2.0.0", ht.HITEC_CHECKPOINT[1])]
        # the parameters that make the cache key are kept in the annotator's cache manifest
        manifest = json.loads((_sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text())
        assert manifest["tool_version"] == "2.0.0" and manifest["version_source"] == "pinned"
        parameters = manifest["parameters"]
        assert parameters["min_probability"] == 0.4 and parameters["checkpoint_sha256"] == ht.HITEC_CHECKPOINT[1]
        assert parameters["code_commit"] == ht.HITEC_COMMIT and parameters["max_tokens"] == 1023 and parameters["stride"] == 512
        assert parameters["batch_size"] == 8 and parameters["rows_version"] == annotator.ROWS_VERSION

    def test_an_ec_prediction_changes_no_level_and_no_role(self, annotated):
        """The rows inform nothing until T474: every gene stays at E5 / unknown, the level of a gene with no other evidence."""
        _sample, report = annotated
        assert {(g.role, g.level) for g in report.genes} == {("unknown", "E5")}
        assert {gene.locus_tag: gene.tools_run for gene in report.genes}["GENE_W"] == [ANNOTATOR]

    def test_a_rerun_reads_the_cache_and_writes_the_same_bytes(self, annotated):
        sample, _report = annotated
        table = sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)
        first = table.read_bytes()
        assert StubDriver.calls == [4]
        raw = sorted(p.name for p in (sample / "bgc_annotate" / "raw" / ANNOTATOR).glob("*/*"))
        assert raw == [annotator.ANSWER_FILE]
        report = _run(sample)
        assert StubDriver.calls == [4] and table.read_bytes() == first
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["hitec"]["proteins_from_cache"] == 4 and summary["windowed_proteins"] == 1 and summary["proteins"]["abstained"] == 1

    def test_the_threshold_and_the_windows_are_part_of_the_cache_key(self, tmp_path, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        manifest = sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json"
        key = json.loads(manifest.read_text())["cache_key"]
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "hitec_min_probability", 0.5)
        _run(sample)
        assert json.loads(manifest.read_text())["cache_key"] != key and StubDriver.calls == [4, 4]
        key = json.loads(manifest.read_text())["cache_key"]
        monkeypatch.setitem(TOOL_DEFAULTS["hitec"], "stride", 256)
        _run(sample)
        assert json.loads(manifest.read_text())["cache_key"] != key and StubDriver.calls == [4, 4, 4]

    def test_chunks_give_the_rows_one_run_gives(self, tmp_path, monkeypatch):
        whole = _tree(tmp_path / "one")
        _run(whole)
        monkeypatch.setattr(EcPredictorHitec, "chunk_size", 2)
        split = _tree(tmp_path / "two")
        _run(split, cpus=1)
        assert sorted(StubDriver.calls) == [2, 2, 4]
        read = lambda s: (s / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()  # noqa: E731
        assert read(whole) == read(split)

    def test_a_missing_checkpoint_stops_the_annotator_before_any_work(self, tmp_path, monkeypatch):
        monkeypatch.setattr(annotator.ht, "missing_hitec_assets", lambda root=None: ["HIT-EC checkpoint missing or truncated: x"])
        sample = _tree(tmp_path)
        report = _run(sample)
        run = next(r for r in report.tool_runs if r.annotator == ANNOTATOR)
        assert run.status == "failed" and "HIT-EC checkpoint missing" in (run.reason or "") and StubDriver.calls == []


# --------------------------------------------------------------------------------------------------------------------
# The standalone command, the adapter, the switches


def test_funsuite_hitec_writes_its_table_and_record(tmp_path):
    proteins = [(sequence_key(seq), seq) for seq in PROTEINS.values()]
    identities = {sequence_key(seq): ((tag,), ("BGC_X",)) for tag, seq in PROTEINS.items()}
    record = run_hitec(proteins, tmp_path / "out", 2, fresh_limit(), identities=identities, driver=StubDriver())
    assert record["queries"] == 4 and record["queries_with_complete_ec"] == 2 and record["queries_with_partial_ec_only"] == 1
    assert record["windowed_queries"] == 1 and record["windows"] == 7 and record["method"] == "upstream:hit-ec@2.0.0"
    assert record["checkpoint_sha256"] == ht.HITEC_CHECKPOINT[1] and record["commit"] == ht.HITEC_COMMIT
    rows = list(csv.DictReader((tmp_path / "out" / annotator.STANDALONE_TABLE).open(), delimiter="\t"))
    assert len(rows) == 3 and list(rows[0]) == list(annotator.STANDALONE_COLUMNS)
    long = next(r for r in rows if r["locus_tags"] == "GENE_LONG")
    assert (long["ec"], long["complete"], long["windowed"], long["n_windows"]) == (COMPLETE_EC, "true", "true", "4")
    partial = next(r for r in rows if r["locus_tags"] == "GENE_C")
    assert (partial["ec"], partial["complete"], partial["depth"], partial["level_4_probability"]) == (f"{PARTIAL_PREFIX}.-", "false", "3", "")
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

    def test_no_hitec_removes_it_from_the_defaults(self, monkeypatch, tmp_path):
        assert self._main(monkeypatch, tmp_path / "a") == default_annotator_names()
        assert self._main(monkeypatch, tmp_path / "b", "--no-hitec") == [n for n in default_annotator_names() if n != ANNOTATOR]

    def test_no_hitec_with_an_empty_list_runs_none(self, monkeypatch, tmp_path):
        assert self._main(monkeypatch, tmp_path, "--annotators", "context_ingest", "--no-hitec") == ["context_ingest"]

    def test_no_hitec_with_the_annotator_named_is_an_error(self, monkeypatch, tmp_path):
        with pytest.raises(SystemExit) as error:
            self._main(monkeypatch, tmp_path, "--annotators", f"context_ingest,{ANNOTATOR}", "--no-hitec")
        assert error.value.code == 2

    def test_the_commands_parse(self):
        from funsuite_bgc_np.cli import build_parser

        parser = build_parser()
        assert parser.parse_args(["hitec", "x", "--cpus", "3"]).command == "hitec"
        assert parser.parse_args(["hitec", "--fasta", "p.faa", "-o", "out"]).fasta == "p.faa"
        assert parser.parse_args(["bootstrap-hitec"]).command == "bootstrap-hitec"
        assert parser.parse_args(["bgc-annotate", "x", "--no-hitec"]).no_hitec is True
        assert parser.parse_args(["bgc-annotate", "x"]).no_hitec is False
        assert parser.parse_args(["hitec", "x"]).timeout_min == TOOL_TIMEOUTS_MIN["hitec"]


class TestTheWebJob:
    def test_a_job_runs_it_by_default_and_records_it(self):
        from funsuite_bgc_np.server.pipeline_runner import job_parameters

        kwargs = dict(
            mining_tools=["antismash"], cpus=2, skip_corefinder=True, skip_bigscape=True, skip_mibig_blast=True,
            starfish_sketch_merge_bp=100, icsbgc_skip_cassis=False, deeppk=False, chamois=False,
        )
        on = job_parameters(**kwargs)["bgc_annotate"]
        assert ANNOTATOR in on["annotators"]
        assert on["ec_predictor_hitec"] == {
            "requested": True, "version": "2.0.0", "commit": ht.HITEC_COMMIT, "checkpoint_sha256": ht.HITEC_CHECKPOINT[1],
            "options": TOOL_DEFAULTS["hitec"],
        }
        assert on["thresholds"]["hitec_min_probability"] == 0.4
        off = job_parameters(**kwargs, hitec=False)["bgc_annotate"]
        assert ANNOTATOR not in off["annotators"] and off["ec_predictor_hitec"] == {"requested": False}


class TestTheWorkflow:
    @staticmethod
    def _common(config: dict) -> dict:
        from test_annotation_runner import _parse_common

        return _parse_common(config)

    def test_the_default_list_holds_it_and_the_off_switch_removes_it(self):
        assert ANNOTATOR in self._common({})["BGC_ANNOTATE_DEFAULT_ANNOTATORS"]
        listed = self._common({})["_bgc_annotate_annotators"]()
        assert listed.index(ANNOTATOR) < listed.index("contp") < listed.index("curated_match")  # T540: contp is registered after it, T600: curated_match after contp (T680 virulence_families, T682 effector_predict and T692 self_resistance come in between)
        for off in (False, "false", "No", "off", "0"):
            names = self._common({"bgc_annotate": {"hitec": {"enabled": off}}})["_bgc_annotate_annotators"]()
            assert ANNOTATOR not in names and names == [n for n in listed if n != ANNOTATOR], off
        for on in (True, "true", None, "yes"):
            assert self._common({"bgc_annotate": {"hitec": {"enabled": on}}})["_bgc_annotate_annotators"]() == listed, on

    def test_naming_it_while_it_is_switched_off_stops_the_parse(self):
        from test_annotation_runner import _WorkflowError

        with pytest.raises(_WorkflowError, match="ec_predictor_hitec"):
            self._common({"tools": {"bgc_annotate": [ANNOTATOR]}, "bgc_annotate": {"hitec": {"enabled": False}}})
        names = self._common({"tools": {"bgc_annotate": [ANNOTATOR]}})["_bgc_annotate_annotators"]()
        assert names == [ANNOTATOR]

    def test_the_switch_reads_like_the_setup_tools_one(self):
        from funsuite_bgc_np.setup_tools import _setting_is_false

        common = self._common({})
        for value in (False, True, None, 0, 1, "false", "FALSE", " off ", "no", "0", "true", "yes", "", [], {}):
            assert common["_switched_off"](value) == _setting_is_false(value), repr(value)

    def test_the_adapter_runs_funsuite_hitec(self, tmp_path):
        import sys

        sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
        try:
            from adapters.hitec import HitecAdapter
            from factory import ToolAdapterFactory
        finally:
            sys.path.pop(0)
        assert ToolAdapterFactory.get_adapter("hitec").__class__ is HitecAdapter
        calls: list[list[str]] = []
        adapter = HitecAdapter()
        adapter._execute_command = lambda cmd, log_file=None: calls.append(list(cmd))  # type: ignore[method-assign]
        out = adapter.run(Path("results/S/consolidated/fungi_bgc_consolidated.json"), tmp_path / "o", threads=3, log_file=tmp_path / "l.log")
        assert out == tmp_path / "o" / "hitec.json"
        assert calls[0][:3] == ["funsuite", "hitec", "results/S/consolidated/fungi_bgc_consolidated.json"] and "--cpus" in calls[0]
        adapter.run(Path("p.faa"), tmp_path / "o2", threads=1, log_file=tmp_path / "l.log")
        assert calls[1][:4] == ["funsuite", "hitec", "--fasta", "p.faa"]


# --------------------------------------------------------------------------------------------------------------------
# Integration: the real checkpoint in the helper environment (skips naming what is missing)

FIVE_PROTEINS = FIXTURE / "swissprot_fungi_five.fasta"
FIVE_ECS = FIXTURE / "swissprot_fungi_five.tsv"


@pytest.mark.integration
class TestTheRealModel:
    def _ready(self) -> None:
        if not os.environ.get("FUNSUITE_HITEC_ENV"):
            pytest.skip("FUNSUITE_HITEC_ENV is not set (funsuite setup --tools hitec creates the helper environment)")
        status = ht.check_hitec_health()
        if not status["ready"]:
            pytest.skip("HIT-EC is not installed: " + "; ".join(status["errors"])[:300])

    def test_five_swissprot_fungi_proteins_with_experimental_ecs(self, tmp_path):
        self._ready()
        proteins = [(r.id, str(r.seq)) for r in SeqIO.parse(str(FIVE_PROTEINS), "fasta")]
        expected = {row["accession"]: row["ec"] for row in csv.DictReader(FIVE_ECS.open(), delimiter="\t")}
        assert len(proteins) == 5 and set(expected) == {name for name, _ in proteins}
        record = run_hitec(proteins, tmp_path / "out", 2, TimeLimit.fixed("test", 1200, "test"))
        rows = list(csv.DictReader((tmp_path / "out" / annotator.STANDALONE_TABLE).open(), delimiter="\t"))
        # HIT-EC was trained on Swiss-Prot: in-sample, a smoke test of the whole path and not a benchmark
        called = {r["query"]: [x["ec"] for x in rows if x["query"] == r["query"]] for r in rows}
        assert sum(1 for acc, ec in expected.items() if ec in called.get(acc, [])) >= 4, (called, expected)
        assert record["tool_version"] == "2.0.0" and record["driver"]["torch"] == ht.HITEC_PINNED_VERSIONS["torch"]
