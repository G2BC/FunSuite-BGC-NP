"""BGC Annotate: CAZyme families and subfamilies with run_dbcan (T272; ``docs/bgc_annotate.md`` §3, §4.1, §5, §7, §8,
§9 and §19).

``funsuite setup --tools dbcan`` (:mod:`funsuite_bgc_np.dbcan`) creates the helper env ``funsuite-dbcan`` (bioconda's
``dbcan`` 5.2.9, pyhmmer 0.11.0, DIAMOND 2.2.6) and runs upstream's own ``run_dbcan database --aws_s3 --no-cgc``, then
checks the four files of the pinned database release against their pinned size and sha256; the annotator ``dbcan``
(:mod:`funsuite_bgc_np.bgc_annotate.cazy`) runs ``run_dbcan CAZyme_annotation`` on every protein of the consolidated BGCs
and writes a ``cazy_family`` row for each CAZy family at least two of its three methods name, a ``cazy_subfamily`` row
for each dbCAN-sub domain of such a family and, since T399 (decision 46), a ``cazy_family_candidate`` row (E4, dbCAN's
vote in reconciliation's CAZy consensus) for each family the dbCAN HMM or dbCAN-sub names where the agreement rule kept no
family row, never for a family only DIAMOND names.

These tests read real data (``tests/fixtures/annotation/dbcan/``, README there): run_dbcan 5.2.9's own tables for
thirteen BGC proteins of A. fumigatus Af293 chromosome 6 (NC_007199.1) against the installed databases, trimmed to those
proteins. The unit tier runs no run_dbcan: the run is a stand-in that writes the fixture's real tables (``FixtureRun``);
the integration tests at the end run the real one.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import dbcan as db
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    annotator_tools,
    annotators_for_bgc_mining,
    default_annotator_names,
    load_scope,
    run_bgc_annotate,
)
from funsuite_bgc_np.bgc_annotate import cazy as annotator
from funsuite_bgc_np.bgc_annotate.annotator import AnnotatorContext
from funsuite_bgc_np.bgc_annotate.cazy import ANNOTATOR, Dbcan, run_cazy
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.reporting import TimeLimit

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "dbcan"
SAMPLE = "NC_007199.1"


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


#: The consolidated BGCs of the test tree (README.md says what each protein shows).
BGCS: dict[str, list[str]] = json.loads((FIXTURE / "bgcs.json").read_text(encoding="utf-8")) if (FIXTURE / "bgcs.json").is_file() else {}
#: Where each table names its protein (run_dbcan's own layout).
KEY_COLUMN = {db.OVERVIEW_FILE: 0, db.HMM_FILE: 2, db.SUB_FILE: 5, db.DIAMOND_FILE: 0}

GH75, GT31, GH3, GH16, AA9, GLIP, GH18, CBM50, CBM67, AA7_FMQ, FMQA, AA7, NO_HIT = (
    "AFUA_6G00500",
    "AFUA_6G00520",
    "AFUA_6G03570",
    "AFUA_6G08510",
    "AFUA_6G09540",
    "AFUA_6G09660",
    "AFUA_6G09780",
    "AFUA_6G09790",
    "AFUA_6G12030",
    "AFUA_6G12070",
    "AFUA_6G12080",
    "AFUA_6G14050",
    "AFUA_6G00380",
)


def _proteins() -> dict[str, str]:
    return {r.id: str(r.seq) for r in SeqIO.parse(str(FIXTURE / "proteins.fasta"), "fasta")}


def _key(tag: str) -> str:
    return sequence_key(_proteins()[tag])


def _tree(root: Path) -> Path:
    """A BGC Mining report and GenBank of :data:`BGCS` (synthetic coordinates; the annotator reads the proteins)."""
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    proteins = _proteins()
    tags = sorted({tag for members in BGCS.values() for tag in members})
    where: dict[str, tuple[int, int]] = {}
    features = []
    for number, tag in enumerate(tags):
        start = 100 * number
        where[tag] = (start + 1, start + 30)
        features.append(
            SeqFeature(FeatureLocation(start, start + 30, strand=1), type="CDS", qualifiers={"locus_tag": [tag], "translation": [proteins[tag]]})
        )
    record = SeqRecord(Seq("N" * (100 * len(tags) + 50)), id=SAMPLE, name=SAMPLE, description="test", features=features)
    record.annotations["molecule_type"] = "DNA"
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    report = {
        "sample_id": SAMPLE,
        "created_at": "2026-10-21T00:00:00Z",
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


def _fixture_table(name: str, keys: set[str]) -> str:
    """The fixture's table ``name`` cut to the proteins of ``keys`` (the header kept)."""
    lines = (FIXTURE / name).read_text(encoding="utf-8").splitlines(keepends=True)
    return lines[0] + "".join(line for line in lines[1:] if line.split("\t")[KEY_COLUMN[name]] in keys)


class FixtureRun:
    """A stand-in for run_dbcan: it writes the fixture's real tables, cut to the proteins asked, into the chunk's
    directory as the real run does, reads them back with the real readers and counts its calls."""

    calls: list[int] = []

    def __call__(self, proteins, workdir: Path, cpus: int, limit, root: Path | None = None) -> db.CazymeRun:
        keys = {name for name, _ in proteins}
        if workdir.exists():
            shutil.rmtree(workdir)
        workdir.mkdir(parents=True)
        for name in KEY_COLUMN:
            (workdir / name).write_text(_fixture_table(name, keys), encoding="utf-8")
        type(self).calls.append(len(keys))
        run = db.read_run(workdir)
        return db.CazymeRun(hmm=run.hmm, sub=run.sub, diamond=run.diamond, overview=run.overview, command=db.display_command(cpus))


@pytest.fixture
def fixture_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> type[FixtureRun]:
    """The annotator and ``funsuite cazy`` with the stand-in run and the versions the real env states."""
    FixtureRun.calls = []
    bin_dir = tmp_path / "env" / "bin"
    bin_dir.mkdir(parents=True)
    monkeypatch.setattr(db, "run_cazyme_annotation", FixtureRun())
    monkeypatch.setattr(db, "env_problem", lambda: None)
    monkeypatch.setattr(db, "dbcan_env_bin", lambda: bin_dir)
    monkeypatch.setattr(db, "dbcan_root", lambda: tmp_path / "dbcan")
    monkeypatch.setattr(db, "asset_problems", lambda root=None: [])
    monkeypatch.setattr(db, "dbcan_version", lambda bin_dir, limit: db.DBCAN_VERSION)
    monkeypatch.setattr(db, "diamond_version", lambda bin_dir, limit: db.DIAMOND_VERSION)
    monkeypatch.setattr(annotator, "distribution_version", lambda python, dist: db.PYHMMER_VERSION)
    return FixtureRun


def _run(sample: Path, cpus: int = 2) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [Dbcan()], cpus=cpus)


def _table(sample: Path) -> list[dict[str, Any]]:
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


def _rows(sample: Path, locus_tag: str, feature_type: str | None = None) -> list[dict[str, Any]]:
    return [r for r in _table(sample) if r["locus_tag"] == locus_tag and feature_type in (None, r["feature_type"])]


@pytest.fixture
def annotated(tmp_path: Path, fixture_run) -> tuple[Path, BgcAnnotateReport]:
    sample = _tree(tmp_path)
    return sample, _run(sample)


# --------------------------------------------------------------------------------------------------------------------
# The pins


class TestThePins:
    def test_the_release_is_the_newest_pinned_in_the_env(self):
        assert (db.DBCAN_VERSION, db.DBCAN_TAG) == ("5.2.9", "v5.2.9")
        assert db.DBCAN_COMMIT == "614c93f896939042ae5bd574b9c6b971e80803f6"
        assert (db.PYHMMER_VERSION, db.DIAMOND_VERSION) == ("0.11.0", "2.2.6")
        env = yaml.safe_load((REPO_ROOT / db.DBCAN_ENV_FILE).read_text(encoding="utf-8"))
        assert env["name"] == db.DBCAN_ENV_NAME and env["channels"] == ["conda-forge", "bioconda"]
        deps = [d for d in env["dependencies"] if isinstance(d, str)]
        assert {"dbcan=5.2.9", f"diamond={db.DIAMOND_VERSION}", f"pyhmmer={db.PYHMMER_VERSION}", "python=3.12.15"} <= set(deps)
        assert not any(isinstance(d, dict) for d in env["dependencies"])  # no pip section: no funsuite package
        assert not (REPO_ROOT / "workflow" / "envs" / "dbcan.post-deploy.sh").exists()

    def test_the_database_release_is_the_one_5_2_9_pins_and_every_file_is_pinned(self):
        # dbcan/constants/databases_constants.py of the tag: S3_DATABASE_RELEASE and DATABASES_CAZYME_S3's file names
        assert db.DATABASE_RELEASE == "db_v5-2-9_5-5-2026"
        assert db.DATABASE_URL == "https://dbcan.s3.us-west-2.amazonaws.com/db_v5-2-9_5-5-2026"
        assert list(db.DATA_FILES) == ["CAZy.dmnd", "dbCAN.hmm", "dbCAN-sub.hmm", "fam-substrate-mapping.tsv"]
        for name, (size, digest) in db.DATA_FILES.items():
            assert size > 0 and len(digest) == 64 and int(digest, 16) > 0, name
        assert 7.4e9 < sum(size for size, _ in db.DATA_FILES.values()) < 7.5e9  # "about 7.4 GB"
        assert set(db.DATABASE_IDENTITY) == set(db.DATA_FILES)
        assert db.DATABASE_IDENTITY["dbCAN.hmm"]["version"].startswith("V14")

    def test_the_options_are_upstreams_defaults_and_the_agreement_threshold(self):
        assert "dbcan" in FIXED_SECTIONS
        assert TOOL_DEFAULTS["dbcan"] == {
            "mode": "protein",
            "methods": ["diamond", "hmm", "dbCANsub"],
            "e_value_threshold": 1e-102,
            "e_value_threshold_dbcan": 1e-15,
            "coverage_threshold_dbcan": 0.35,
            "e_value_threshold_dbsub": 1e-15,
            "coverage_threshold_dbsub": 0.35,
            "min_methods_agree": 2,
        }
        assert "min_methods_agree" not in db.options()
        assert db.option_arguments() == [
            "--mode", "protein", "--methods", "diamond,hmm,dbCANsub", "--e_value_threshold", "1e-102",
            "--e_value_threshold_dbcan", "1e-15", "--coverage_threshold_dbcan", "0.35", "--e_value_threshold_dbsub", "1e-15",
            "--coverage_threshold_dbsub", "0.35", "--no-run_signalp", "--no-run_deeptmhmm",
        ]
        command = db.cazyme_command("run_dbcan", "q.faa", "out", "data", 0)
        assert command[:2] == ["run_dbcan", "CAZyme_annotation"]
        assert command[command.index("--input_raw_data") + 1] == "q.faa" and command[command.index("--output_dir") + 1] == "out"
        assert command[command.index("--db_dir") + 1] == "data" and command[-2:] == ["--threads", "1"]
        assert not {"gff_process", "cgc_finder", "--run_signalp", "--run_deeptmhmm"} & set(command)
        assert db.display_command(4)[db.display_command(4).index("--db_dir") + 1] == "<dbcan>"
        assert TOOL_TIMEOUTS_MIN["cazy"] == 1440
        assert annotator.min_methods_agree() == 2

    def test_a_run_drops_pythonpath_and_puts_the_env_first(self, tmp_path):
        env = db.run_environment(tmp_path / "bin", {"PATH": "/usr/bin", "PYTHONPATH": "/p", "PYTHONHOME": "/h"})
        assert env["PATH"].split(os.pathsep)[0] == str(tmp_path / "bin") and "PYTHONPATH" not in env and "PYTHONHOME" not in env


# --------------------------------------------------------------------------------------------------------------------
# Setup and the pre-flight


def _fake_data(root: Path) -> dict[str, tuple[int, str]]:
    """Four small files in ``root`` and the pins that name them (stand-ins for the 7.4 GB of the release)."""
    root.mkdir(parents=True, exist_ok=True)
    pins = {}
    for name in db.DATA_FILES:
        data = f"{name} of {db.DATABASE_RELEASE}\n".encode()
        (root / name).write_bytes(data)
        pins[name] = (len(data), hashlib.sha256(data).hexdigest())
    return pins


@pytest.fixture
def fake_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A helper env whose bin/ holds the programs (``diamond`` answers its version)."""
    bin_dir = tmp_path / "funsuite-dbcan" / "bin"
    bin_dir.mkdir(parents=True)
    for name in ("python", "run_dbcan"):
        (bin_dir / name).write_text("#!/bin/sh\n", encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    (bin_dir / "diamond").write_text(f"#!/bin/sh\necho 'diamond version {db.DIAMOND_VERSION}'\n", encoding="utf-8")
    (bin_dir / "diamond").chmod(0o755)
    monkeypatch.setenv(db.DBCAN_ENV_VAR, str(bin_dir.parent))
    monkeypatch.setattr(db, "module_status", lambda python, modules: {dist: True for dist in modules.values()})
    versions = {"dbcan": db.DBCAN_VERSION, "pyhmmer": db.PYHMMER_VERSION}
    monkeypatch.setattr(db, "distribution_version", lambda python, dist: versions[dist])
    return bin_dir


class TestSetup:
    def test_without_the_env_or_the_databases_the_preflight_names_setup(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_DBCAN_DIR", str(tmp_path / "dbcan"))
        health = db.check_dbcan_health()
        assert health["ready"] is False and health["assets"] == {"dbcan_databases": False}
        text = " ".join(health["errors"])
        assert "funsuite_dbcan_manifest.json missing" in text and "funsuite setup --tools dbcan" in text
        assert "FUNSUITE_DBCAN_DIR names this directory" in text  # a wrong override is named, never worked around
        assert "run_dbcan helper environment not configured" in text and "FUNSUITE_DBCAN_ENV" in text

    def test_setup_runs_upstreams_database_command_checks_every_file_and_writes_the_manifest(self, tmp_path, monkeypatch, fake_env):
        root = tmp_path / "dbcan"
        monkeypatch.setenv("FUNSUITE_DBCAN_DIR", str(root))
        staged = tmp_path / "bucket"
        pins = _fake_data(staged)
        monkeypatch.setattr(db, "DATA_FILES", pins)
        calls: list[list[str]] = []

        def downloader(command, *, what, env, check):
            calls.append(list(command))
            assert env["PATH"].split(os.pathsep)[0] == str(fake_env) and "PYTHONPATH" not in env
            for name in pins:
                shutil.copy(staged / name, root / name)
            return type("Done", (), {"returncode": 0})()

        monkeypatch.setattr(db, "run_installation", downloader)
        assert db.bootstrap_dbcan() == root
        assert calls == [[str(fake_env / "run_dbcan"), "database", "--db_dir", str(root), "--aws_s3", "--no-cgc"]]
        manifest = json.loads((root / db.MANIFEST_FILE).read_text(encoding="utf-8"))
        assert manifest["files"] == {name: {"size": size, "sha256": digest} for name, (size, digest) in pins.items()}
        assert (manifest["run_dbcan"], manifest["database_release"]) == ("5.2.9", "db_v5-2-9_5-5-2026")
        assert manifest["identity"] == db.DATABASE_IDENTITY and "--aws_s3" in manifest["command"]
        health = db.check_dbcan_health()
        assert health["ready"] is True, health["errors"]
        assert health["versions"] == {"run_dbcan": "5.2.9", "pyhmmer": "0.11.0", "DIAMOND": db.DIAMOND_VERSION}
        # complete: a second setup downloads nothing
        assert db.bootstrap_dbcan() == root and len(calls) == 1

    def test_a_file_that_is_not_the_pinned_one_is_deleted_and_setup_fails(self, tmp_path, monkeypatch, fake_env):
        root = tmp_path / "dbcan"
        monkeypatch.setenv("FUNSUITE_DBCAN_DIR", str(root))
        pins = _fake_data(tmp_path / "bucket")
        name = "dbCAN.hmm"
        pins[name] = (pins[name][0], "0" * 64)  # the bucket's file changed since the pin
        monkeypatch.setattr(db, "DATA_FILES", pins)

        def downloader(command, *, what, env, check):
            _fake_data(root)
            return type("Done", (), {"returncode": 0})()

        monkeypatch.setattr(db, "run_installation", downloader)
        with pytest.raises(db.DbcanError, match="dbCAN.hmm has sha256 .* not the pinned 0000"):
            db.bootstrap_dbcan()
        assert not (root / name).exists() and not (root / db.MANIFEST_FILE).exists()

    def test_a_failed_download_or_a_missing_env_installs_nothing(self, tmp_path, monkeypatch, fake_env):
        monkeypatch.setenv("FUNSUITE_DBCAN_DIR", str(tmp_path / "dbcan"))
        monkeypatch.setattr(db, "run_installation", lambda command, **kwargs: type("Failed", (), {"returncode": 1})())
        with pytest.raises(db.DbcanError, match="'run_dbcan database' failed"):
            db.bootstrap_dbcan()
        assert not (tmp_path / "dbcan" / db.MANIFEST_FILE).exists()
        monkeypatch.delenv(db.DBCAN_ENV_VAR)
        with pytest.raises(db.DbcanError, match="environment is not configured"):
            db.bootstrap_dbcan()

    def test_the_preflight_refuses_another_release_or_a_file_of_another_size(self, tmp_path, monkeypatch, fake_env):
        root = tmp_path / "dbcan"
        monkeypatch.setenv("FUNSUITE_DBCAN_DIR", str(root))
        pins = _fake_data(root)
        monkeypatch.setattr(db, "DATA_FILES", pins)
        manifest = db.pinned_manifest()
        (root / db.MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")
        assert db.asset_problems(root) == []
        (root / db.MANIFEST_FILE).write_text(json.dumps({**manifest, "database_release": "db_current"}), encoding="utf-8")
        assert "another database release" in db.asset_problems(root)[0]
        (root / db.MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")
        (root / "CAZy.dmnd").write_bytes(b"x")
        assert "CAZy.dmnd has 1 bytes" in db.asset_problems(root)[0]
        (root / "CAZy.dmnd").unlink()
        assert "CAZy.dmnd is missing" in db.asset_problems(root)[0]

    def test_the_preflight_refuses_another_dbcan_pyhmmer_or_diamond(self, tmp_path, monkeypatch, fake_env):
        monkeypatch.setenv("FUNSUITE_DBCAN_DIR", str(tmp_path / "dbcan"))
        monkeypatch.setattr(db, "distribution_version", lambda python, dist: {"dbcan": "5.2.8", "pyhmmer": "0.12.0"}[dist])
        (fake_env / "diamond").write_text("#!/bin/sh\necho 'diamond version 2.2.8'\n", encoding="utf-8")
        text = " ".join(db.check_dbcan_health()["errors"])
        assert "dbcan 5.2.8" in text and "5.2.9 is pinned" in text and "pyhmmer 0.12.0" in text and "0.11.0 is pinned" in text
        assert "DIAMOND 2.2.8" in text and "2.2.6 is pinned" in text
        (fake_env / "run_dbcan").unlink()
        assert "'run_dbcan' not found" in " ".join(db.check_dbcan_health()["errors"])

    def test_the_setup_step_and_the_wiring(self):
        from funsuite_bgc_np.setup_envs import TOOL_ENVS
        from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL

        assert "dbcan" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["dbcan"].helpers == ("dbcan",)
        assert TOOL_ENVS["dbcan"].variable == db.DBCAN_ENV_VAR and TOOL_ENVS["dbcan"].carries_funsuite is False
        assert TOOL_ENVS["dbcan"].rosetta is False and TOOL_ENVS["dbcan"].post_deploy is None
        assert ANNOTATORS[ANNOTATOR] is Dbcan and ANNOTATOR in default_annotator_names()
        assert Dbcan.reads_bgc_mining_tools == () and Dbcan.reads_runs == () and Dbcan.provides_run is None
        assert ANNOTATOR in annotators_for_bgc_mining(["funbgcex"]) and "dbcan" in annotator_tools(None)
        assert Dbcan.chunk_size == 2000 and Dbcan.cpus_per_chunk is None
        for config in ("config/config.yaml", ".tests/integration/config/config.yaml"):
            assert '    - "dbcan"' in (REPO_ROOT / config).read_text(encoding="utf-8")


# --------------------------------------------------------------------------------------------------------------------
# run_dbcan's tables and the rows


class TestTheTables:
    def test_the_four_tables_are_read_in_run_dbcans_own_layout(self):
        run = db.read_run(FIXTURE)
        assert len(run.overview) == 12 and _key(NO_HIT) not in run.overview
        assert run.overview[_key(GH3)]["#ofTools"] == "3" and run.overview[_key(GH3)]["Substrate"] == "beta-glucan"
        (gh16,) = run.hmm[_key(GH16)]
        assert (gh16.model, gh16.q_start, gh16.q_end, gh16.model_length) == ("GH16_18", 68, 222, 158)  # ".hmm" dropped
        sub = {h.model: h for h in run.sub[_key(GH3)]}["GH3_e265"]
        assert sub.substrates == ("beta-glucan",) and sub.ec == (("3.2.1.21", 2),) and sub.composition == (("CBM1", 150), ("GH3", 2778))
        assert [h.q_start for h in run.sub[_key(CBM50)]] == [120, 194]
        (fmqa,) = run.diamond[_key(FMQA)]
        assert fmqa.subject.startswith("GH45_2|CBM1|GH45_2|") and (fmqa.identity, fmqa.length, fmqa.q_start, fmqa.q_end) == (29.2, 3693, 243, 3839)
        assert annotator.diamond_names(run.overview[_key(FMQA)]) == ["GH45_2", "CBM1", "GH45_2"]

    def test_a_table_of_another_layout_or_width_is_refused(self, tmp_path):
        text = (FIXTURE / db.HMM_FILE).read_text(encoding="utf-8")
        bad = tmp_path / "t.tsv"
        bad.write_text(text.replace("i-Evalue", "E-value", 1), encoding="utf-8")
        with pytest.raises(db.DbcanError, match="is not run_dbcan 5.2.9's"):
            db.read_hmm_results(bad)
        lines = text.splitlines(keepends=True)
        bad.write_text(lines[0] + lines[1].replace("\t", "\t\t", 1), encoding="utf-8")
        with pytest.raises(db.DbcanError, match="12 columns where 11 are expected"):
            db.read_hmm_results(bad)
        bad.write_text("", encoding="utf-8")
        with pytest.raises(db.DbcanError, match="empty"):
            db.read_hmm_results(bad)
        with pytest.raises(db.DbcanError, match="wrote no"):
            db.read_hmm_results(tmp_path / "missing.tsv")

    def test_a_header_only_table_is_no_hit(self, tmp_path):
        (tmp_path / db.SUB_FILE).write_text("\t".join(db.SUB_COLUMNS) + "\n", encoding="utf-8")
        assert db.read_sub_results(tmp_path / db.SUB_FILE) == []

    def test_a_family_is_run_dbcans_reading_of_a_name(self):
        assert [annotator.family_of(n) for n in ("GH5_7", "GH5_e12", "CBM1", "GT2", "dockerin")] == ["GH5", "GH5", "CBM1", "GT2", "dockerin"]
        assert db._counted("GH5_7:30;GH5_2:4") == (("GH5_7", 30), ("GH5_2", 4)) and db._counted("-") == ()


class TestTheRows:
    def test_a_family_two_methods_name_is_a_row_with_its_evidence(self, annotated):
        sample, report = annotated
        table = _table(sample)
        run = next(r for r in report.tool_runs if r.annotator == ANNOTATOR)
        assert (run.status, run.tool, run.tool_version, run.version_source) == ("done", "run_dbcan", "5.2.9", "live")
        assert [(d.name, d.version_source) for d in run.databases] == [
            ("CAZy DIAMOND database (CAZy.dmnd)", "pinned"),
            ("dbCAN HMMdb (dbCAN.hmm)", "pinned"),
            ("dbCAN-sub HMMdb (dbCAN-sub.hmm)", "pinned"),
            ("dbCAN-sub substrate mapping (fam-substrate-mapping.tsv)", "pinned"),
        ]
        assert [d.sha256 for d in run.databases] == [digest for _size, digest in db.DATA_FILES.values()]
        assert {r["method"] for r in table} == {"upstream:run_dbcan@5.2.9"}
        assert {r["evidence_class"] for r in table} == {"sequence_model_match"}
        assert {r["level_hint"] for r in table if r["feature_type"] != "cazy_family_candidate"} == {"E3"}
        assert {r["level_hint"] for r in table if r["feature_type"] == "cazy_family_candidate"} == {"E4"}
        assert {(r["db_name"], r["db_version"]) for r in table} == {("dbCAN", "db_v5-2-9_5-5-2026")}
        (gh75,) = _rows(sample, GH75, "cazy_family")
        assert (gh75["feature_id"], gh75["q_start"], gh75["q_end"], gh75["t_coverage"]) == ("GH75", "11", "250", "0.981818")
        assert gh75["qualifiers"]["methods"] == ["hmm", "dbcan_sub", "diamond"] and gh75["qualifiers"]["position_from"] == "hmm"
        assert gh75["qualifiers"]["upstream_tools"] == 3 and gh75["qualifiers"]["upstream_recommendation"] == ["GH75_e13"]
        assert gh75["qualifiers"]["diamond_hit"]["identity"] == 1.0 and gh75["qualifiers"]["min_methods_agree"] == 2

    def test_a_cazy_subfamily_model_names_its_family(self, annotated):
        sample, _ = annotated
        (gh16,) = _rows(sample, GH16, "cazy_family")
        assert gh16["feature_id"] == "GH16" and gh16["qualifiers"]["cazy_subfamilies"] == ["GH16_18"]
        assert gh16["qualifiers"]["hmm_hits"][0]["model"] == "GH16_18"

    def test_a_family_only_diamond_names_has_no_row_of_any_type(self, annotated):
        sample, _ = annotated
        # AA9 and GH18 are named by all three methods; their CBM1 and CBM18 by DIAMOND alone
        assert [r["feature_id"] for r in _rows(sample, AA9, "cazy_family")] == ["AA9"]
        assert [r["feature_id"] for r in _rows(sample, GH18, "cazy_family")] == ["GH18"]
        assert {r["feature_id"] for r in _rows(sample, AA9) + _rows(sample, GH18) if r["feature_type"] != "cazy_subfamily"} == {"AA9", "GH18"}
        # the NRPSs GliP and FmqA: DIAMOND's top hit transfers GT1 and GH45 from multidomain entries, nothing else agrees:
        # DIAMOND alone is no family and no candidate (decision 46)
        assert _rows(sample, GLIP) == [] and _rows(sample, FMQA) == []
        assert _rows(sample, NO_HIT) == []

    def test_a_family_a_profile_method_names_alone_is_a_candidate_with_the_methods_evidence(self, annotated):
        """T399 (decision 46): dbCAN-sub names GT31 on AFUA_6G00520 and DIAMOND names GT0, so the two-method rule kept no
        family row; run_dbcan itself recommends the dbCAN-sub model (#ofTools 2). The candidate is dbCAN's vote."""
        sample, _ = annotated
        assert [r["feature_type"] for r in _rows(sample, GT31)] == ["cazy_family_candidate"]
        (gt31,) = _rows(sample, GT31, "cazy_family_candidate")
        assert (gt31["feature_id"], gt31["q_start"], gt31["q_end"], gt31["level_hint"], gt31["evidence_class"]) == ("GT31", "166", "279", "E4", "sequence_model_match")
        assert gt31["method"] == "upstream:run_dbcan@5.2.9" and (gt31["db_name"], gt31["db_version"]) == ("dbCAN", "db_v5-2-9_5-5-2026")
        q = gt31["qualifiers"]
        assert (q["methods"], q["methods_agreeing"], q["min_methods_agree"]) == (["dbcan_sub"], 1, 2)
        assert (q["position_from"], q["position_model"]) == ("dbcan_sub", "GT31_e197") and "hmm_hits" not in q
        assert q["dbcan_sub_hits"][0]["model"] == "GT31_e197" and "diamond_hit" not in q  # DIAMOND's GT0 is another family
        assert (q["upstream_tools"], q["upstream_recommendation"]) == (2, ["GT31_e197"])  # run_dbcan's own call, unchanged
        assert q["vote_only"].startswith("dbCAN's vote in the CAZy consensus") and "no class alone" in q["vote_only"]
        assert q["candidate_rule"] == annotator.CANDIDATE_RULE and "sm_overlap" not in q
        # a CBM is a candidate too: the class map reads none of it, and no subfamily row is made for a candidate's domain
        (cbm67,) = _rows(sample, CBM67, "cazy_family_candidate")
        assert (cbm67["feature_id"], cbm67["qualifiers"]["methods"]) == ("CBM67", ["dbcan_sub"])
        assert [r["feature_type"] for r in _rows(sample, CBM67)] == ["cazy_family_candidate"]

    def test_a_family_has_a_family_row_or_a_candidate_never_both_and_every_candidate_is_below_the_rule(self, annotated):
        sample, _ = annotated
        table = _table(sample)
        by_gene: dict[str, dict[str, set[str]]] = {}
        for row in table:
            by_gene.setdefault(row["locus_tag"], {}).setdefault(row["feature_type"], set()).add(row["feature_id"])
        for tag, kinds in by_gene.items():
            assert not kinds.get("cazy_family", set()) & kinds.get("cazy_family_candidate", set()), tag
        for row in (r for r in table if r["feature_type"] == "cazy_family_candidate"):
            q = row["qualifiers"]
            assert q["methods_agreeing"] < q["min_methods_agree"] and set(q["methods"]) & {"hmm", "dbcan_sub"}
            assert q["methods"] != ["diamond"]
        assert sorted(r["feature_id"] for r in table if r["feature_type"] == "cazy_family_candidate") == ["CBM67", "GT31"]

    def test_diamond_alone_never_becomes_a_candidate_and_the_test_that_says_so_sees_a_mutant(self, tmp_path, fixture_run, monkeypatch):
        """The mutant that lets DIAMOND count as a profile method gives GliP and FmqA candidate rows; the real rule gives none."""
        sample = _tree(tmp_path / "real")
        _run(sample)
        assert not [r for r in _table(sample) if r["locus_tag"] in (GLIP, FMQA)]
        monkeypatch.setattr(annotator, "CANDIDATE_METHODS", ("hmm", "dbcan_sub", "diamond"))
        mutant = _tree(tmp_path / "mutant")
        _run(mutant)
        got = {(r["locus_tag"], r["feature_id"]) for r in _table(mutant) if r["feature_type"] == "cazy_family_candidate"}
        assert {(GLIP, "GT1"), (FMQA, "GH45"), (FMQA, "CBM1"), (AA9, "CBM1"), (GH18, "CBM18")} <= got

    def test_a_family_a_profile_method_names_is_a_candidate_whatever_the_method_and_never_diamond_alone(self):
        """``protein_rows`` on synthetic hits: the dbCAN HMM alone and dbCAN-sub alone give a candidate, DIAMOND alone
        none; the family with two profile methods and no DIAMOND is kept (it has a row, so no candidate)."""

        def hit(model: str, start: int = 10, end: int = 110, evalue: float = 1e-30) -> db.HmmHit:
            return db.HmmHit(model, "q", start, end, 300, evalue, 150, 1, 100, 0.66)

        diamond = [db.DiamondHit("q", "GH5_7|GH5_7", 40.0, 200, 5, 200, 1, 196, 1e-110, 300.0)]
        overview = {"DIAMOND": "GH5_7", "#ofTools": "1", "Recommend Results": "-"}
        rows = annotator.protein_rows(300, [hit("GT2_1")], [hit("GT4_e9", 130, 230)], diamond, overview, "5.2.9", "rel", 2)
        assert [(r["feature_type"], r["feature_id"], r["level_hint"], r["qualifiers"]["methods"]) for r in rows] == [
            ("cazy_family_candidate", "GT2", "E4", ["hmm"]),
            ("cazy_family_candidate", "GT4", "E4", ["dbcan_sub"]),
        ]  # GH5, named by DIAMOND alone, is neither
        assert rows[0]["qualifiers"]["position_from"] == "hmm" and rows[0]["q_start"] == 10
        both = annotator.protein_rows(300, [hit("AA7")], [hit("AA7_e0")], [], None, "5.2.9", "rel", 2)
        assert [(r["feature_type"], r["feature_id"]) for r in both] == [("cazy_family", "AA7"), ("cazy_subfamily", "AA7_e0")]
        # a stricter agreement rule (3) makes the two-profile family a candidate: it names a profile method and kept no row
        strict = annotator.protein_rows(300, [hit("AA7")], [hit("AA7_e0")], [], None, "5.2.9", "rel", 3)
        assert [(r["feature_type"], r["qualifiers"]["methods"], r["qualifiers"]["methods_agreeing"]) for r in strict] == [
            ("cazy_family_candidate", ["hmm", "dbcan_sub"], 2)
        ]
        assert strict[0]["qualifiers"]["sm_overlap"] is True  # AA7: P8 concerns the label whoever writes it

    def test_dbcan_sub_gives_the_subfamily_with_its_substrate_ec_and_composition(self, annotated):
        sample, _ = annotated
        (gh3,) = _rows(sample, GH3, "cazy_subfamily")
        assert gh3["feature_id"] == "GH3_e265" and gh3["qualifiers"]["family"] == "GH3"
        assert gh3["qualifiers"]["substrates"] == ["beta-glucan"] and gh3["qualifiers"]["ec"] == [{"ec": "3.2.1.21", "count": 2}]
        assert gh3["qualifiers"]["composition"] == [{"subfamily": "CBM1", "count": 150}, {"subfamily": "GH3", "count": 2778}]
        cbm50 = _rows(sample, CBM50)
        assert [(r["feature_type"], r["feature_id"], r["q_start"]) for r in cbm50] == [
            ("cazy_family", "CBM50", "194"),
            ("cazy_subfamily", "CBM50_e1162", "120"),
            ("cazy_subfamily", "CBM50_e1162", "194"),
        ]
        # no dbCAN HMM: the family takes the position of its best dbCAN-sub domain
        assert cbm50[0]["qualifiers"]["methods"] == ["dbcan_sub", "diamond"] and cbm50[0]["qualifiers"]["position_from"] == "dbcan_sub"

    def test_a_subfamily_row_is_labelled_an_ecami_group_of_its_family_and_a_family_row_is_not(self, annotated):
        """T488 (comparison row B07): a label only. The feature type is a dbCAN-sub group, an eCAMI group of a CAZy family, not a
        CAZy subfamily, and the row's label says so; nothing else of the row moves (the feature id is the model, as before)."""
        sample, _ = annotated
        subfamilies = [r for r in _table(sample) if r["feature_type"] == "cazy_subfamily"]
        assert subfamilies and all(r["feature_label"] == f"eCAMI group {r['feature_id']} of {r['qualifiers']['family']}" for r in subfamilies)
        (gh3,) = _rows(sample, GH3, "cazy_subfamily")
        assert (gh3["feature_id"], gh3["feature_label"]) == ("GH3_e265", "eCAMI group GH3_e265 of GH3")
        assert gh3["qualifiers"]["subfamily_kind"] == "dbCAN-sub model: an eCAMI group of a CAZy family"
        assert not [r for r in _table(sample) if r["feature_type"] != "cazy_subfamily" and r["feature_label"]]
        assert annotator.subfamily_label("CBM50_e1162", "CBM50") == "eCAMI group CBM50_e1162 of CBM50"

    def test_aa4_carries_the_sm_overlap_as_aa1_aa3_and_aa7_do(self):
        """T488 (comparison row B04): R. edulis' two AA4 calls are on FAD_binding_4 + FAD-oxidase_C, the fold of the class map's
        vao_bbe_flavin_oxidase, so P8 protects that class from the AA4 label too."""

        def hit(model: str, start: int = 10, end: int = 110) -> db.HmmHit:
            return db.HmmHit(model, "q", start, end, 300, 1e-30, 150, 1, 100, 0.66)

        family = annotator.protein_rows(300, [hit("AA4")], [hit("AA4_e3", 20, 280)], [], None, "5.2.9", "rel", 2)
        assert [(r["feature_type"], r["feature_id"]) for r in family] == [("cazy_family", "AA4"), ("cazy_subfamily", "AA4_e3")]
        assert all(r["qualifiers"]["sm_overlap"] is True and r["qualifiers"]["sm_overlap_policy"].startswith("P8") for r in family)
        assert "AA4" in family[0]["qualifiers"]["sm_overlap_policy"]
        other = annotator.protein_rows(300, [hit("AA9")], [hit("AA9_e1", 20, 280)], [], None, "5.2.9", "rel", 2)
        assert all("sm_overlap" not in r["qualifiers"] for r in other)

    def test_aa1_aa3_and_aa7_carry_the_sm_overlap(self, annotated):
        sample, _ = annotated
        for tag in (AA7, AA7_FMQ):
            rows = _rows(sample, tag)
            assert {r["feature_type"] for r in rows} == {"cazy_family", "cazy_subfamily"}
            assert all(r["qualifiers"]["sm_overlap"] is True and r["qualifiers"]["sm_overlap_policy"].startswith("P8") for r in rows)
        (aa7,) = _rows(sample, AA7, "cazy_family")
        assert aa7["qualifiers"]["methods"] == ["hmm", "dbcan_sub"] and "diamond_hit" not in aa7["qualifiers"]
        assert all("sm_overlap" not in r["qualifiers"] for r in _rows(sample, GH75))

    def test_the_summary_counts_methods_families_and_what_was_left_out(self, annotated):
        sample, report = annotated
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["rows"]["gene_rows"] == len(_table(sample)) == 19
        assert summary["genes"] == 13 and summary["genes_with_row"] == 10
        assert summary["rows_by_feature_type"] == {"cazy_family": 8, "cazy_family_candidate": 2, "cazy_subfamily": 9}
        assert summary["genes_with"] == {"cazy_family": 8, "cazy_family_candidate": 2, "cazy_subfamily": 8}
        assert summary["candidates_by_methods"] == {"dbcan_sub": 2} and summary["candidates"] == {"CBM67": 1, "GT31": 1}
        assert summary["candidate_rule"] == annotator.CANDIDATE_RULE and summary["candidate_level_hint"] == "E4"
        assert summary["methods"] == {
            "hmm": {"genes_with_hit": 7, "gene_hits": 7},
            "dbcan_sub": {"genes_with_hit": 10, "gene_hits": 11},
            "diamond": {"genes_with_hit": 10, "gene_hits": 10},
        }
        assert summary["families_by_methods"] == {"dbcan_sub+diamond": 1, "hmm+dbcan_sub": 2, "hmm+dbcan_sub+diamond": 5}
        assert summary["families_named_by_one_method_only"] == {"hmm": 0, "dbcan_sub": 2, "diamond": 7}
        assert summary["dbcan_sub_hits_left_out"] == 2 and summary["genes_upstream_recommends"] == 10
        assert summary["substrates"] == {"beta-glucan": 1, "chitin": 1, "chitosan": 1} and summary["genes_with_sm_overlap"] == 2
        assert summary["dbcan"]["database_release"] == "db_v5-2-9_5-5-2026" and summary["dbcan"]["pyhmmer_version"] == "0.11.0"
        assert summary["dbcan"]["options"] == db.options()

    def test_a_rerun_reads_the_cache_and_writes_the_same_bytes(self, annotated, fixture_run):
        sample, _ = annotated
        table = sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)
        before = table.read_bytes()
        assert fixture_run.calls == [13]
        report = _run(sample, cpus=1)
        assert table.read_bytes() == before and fixture_run.calls == [13]
        assert report.metadata["cache"][ANNOTATOR]["chunks_reused"] == 1
        # the per-method counts come from the kept raw tables of the cached chunk
        assert report.metadata["annotator_summaries"][ANNOTATOR]["methods"]["diamond"]["genes_with_hit"] == 10

    @pytest.mark.parametrize(
        "minimum, families",
        [
            (3, {GH75: ["GH75"], GH3: ["GH3"], GH16: ["GH16"], AA9: ["AA9"], GH18: ["GH18"]}),
            (1, {GLIP: ["GT1"], FMQA: ["CBM1", "GH45"], GT31: ["GT0", "GT31"], AA9: ["AA9", "CBM1"]}),
        ],
    )
    def test_the_agreement_threshold_is_a_constant_and_part_of_the_cache_key(self, annotated, fixture_run, monkeypatch, minimum, families):
        sample, _ = annotated
        monkeypatch.setitem(TOOL_DEFAULTS, "dbcan", {**TOOL_DEFAULTS["dbcan"], "min_methods_agree": minimum})
        report = _run(sample)
        assert fixture_run.calls == [13, 13] and report.metadata["cache"][ANNOTATOR]["chunks_run"] == 1
        for tag, expected in families.items():
            assert [r["feature_id"] for r in _rows(sample, tag, "cazy_family")] == expected
        if minimum == 1:
            (glip,) = _rows(sample, GLIP, "cazy_family")
            # a family DIAMOND alone names takes the DIAMOND alignment as its evidence
            assert (glip["q_start"], glip["q_end"], glip["score"], glip["identity"]) == ("153", "2058", "443.0", "0.269")
            assert glip["qualifiers"]["position_from"] == "diamond" and glip["qualifiers"]["methods"] == ["diamond"]


def _context(root: Path) -> AnnotatorContext:
    return AnnotatorContext(sample_id=SAMPLE, sample_dir=root, consolidated_report=root / "report.json", cpus=1, limit=fresh_limit(), log=lambda line: None)


def _evidence(sample: Path) -> Path:
    return sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)


def _raw_of(sample: Path) -> dict[str, bytes]:
    raw = sample / step_reports.BGC_ANNOTATE_RAW_DIR / ANNOTATOR
    return {path.relative_to(raw).as_posix(): path.read_bytes() for path in sorted(raw.rglob("*")) if path.is_file()}


class TestTheReadingKey:
    """T399: the rows are made from run_dbcan's kept tables alone, so a change of how they are read (this module's rows
    version, the candidate rule, the vocabulary) re-reads each cached chunk's tables (the runner's reading key, T333) and
    runs run_dbcan on nothing: it loads 5.1 GB of models and takes 35 to 54 s on the 177 proteins of a chromosome, per
    chunk of 2,000 proteins."""

    def test_the_reading_is_in_the_reading_key_and_not_in_the_cache_key(self, fixture_run, tmp_path):
        description = Dbcan().describe(_context(tmp_path))
        assert description.reading_parameters == annotator.reading_parameters() == {
            "rows_version": annotator.ROWS_VERSION,
            "candidate_rule": annotator.CANDIDATE_RULE,
            "vocabulary_version": vocabulary().version,
        }
        assert not set(description.reading_parameters) & set(description.parameters)  # a value is in one of the two
        assert "rows_version" not in description.parameters and description.parameters["min_methods_agree"] == 2

    def test_a_change_of_the_reading_re_reads_the_kept_tables_and_runs_no_run_dbcan(self, annotated, fixture_run, monkeypatch):
        sample, first = annotated
        before, raw = _evidence(sample).read_bytes(), _raw_of(sample)
        assert {name.split("/")[1] for name in raw} == set(KEY_COLUMN) and fixture_run.calls == [13]
        monkeypatch.setattr(annotator, "ROWS_VERSION", annotator.ROWS_VERSION + "+")
        report = _run(sample)
        assert fixture_run.calls == [13]  # run_dbcan did not run again
        cache, was = report.metadata["cache"][ANNOTATOR], first.metadata["cache"][ANNOTATOR]
        assert (cache["chunks_run"], cache["chunks_reused"], cache["chunks_reread"], cache["proteins_reread"]) == (0, 0, 1, 13)
        assert cache["cache_key"] == was["cache_key"] and cache["reading_key"] != was["reading_key"]
        assert _evidence(sample).read_bytes() == before and _raw_of(sample) == raw  # the tool's files stay as it wrote them
        again = _run(sample).metadata["cache"][ANNOTATOR]
        assert (again["chunks_reused"], again["chunks_reread"], again["chunks_run"]) == (1, 0, 0) and fixture_run.calls == [13]

    def test_a_re_read_makes_the_rows_a_run_makes_with_the_new_rule(self, annotated, fixture_run, monkeypatch, tmp_path):
        """With the candidate rule narrowed to the dbCAN HMM, the re-read of the kept tables drops the two dbCAN-sub
        candidates, exactly as a run of run_dbcan with that rule would."""
        sample, _ = annotated
        assert len([r for r in _table(sample) if r["feature_type"] == "cazy_family_candidate"]) == 2
        monkeypatch.setattr(annotator, "CANDIDATE_METHODS", ("hmm",))
        monkeypatch.setattr(annotator, "ROWS_VERSION", annotator.ROWS_VERSION + "+")
        report = _run(sample)
        assert fixture_run.calls == [13] and report.metadata["cache"][ANNOTATOR]["chunks_reread"] == 1
        fresh = _tree(tmp_path / "fresh")
        _run(fresh)
        assert fixture_run.calls == [13, 13]
        assert _evidence(sample).read_bytes() == _evidence(fresh).read_bytes()
        assert not [r for r in _table(sample) if r["feature_type"] == "cazy_family_candidate"]

    def test_a_cache_written_before_t399_is_re_read_and_gains_the_candidates(self, tmp_path, fixture_run, monkeypatch):
        """The cache of an earlier run (one key, ``rows_version`` 1 in the parameters, no candidate row) is this tool run's:
        its kept tables are read again, run_dbcan does not run, and the rows are those of a fresh run."""
        sample = _tree(tmp_path / "old")
        original = Dbcan.describe

        def before_t399(self, context):
            described = original(self, context)
            return replace(described, parameters={**described.parameters, "rows_version": "1"}, reading_parameters={})

        with pytest.MonkeyPatch.context() as old:
            old.setattr(Dbcan, "describe", before_t399)
            old.setattr(annotator, "CANDIDATE_METHODS", ())
            first = _run(sample)
        assert "reading_key" not in first.metadata["cache"][ANNOTATOR] and fixture_run.calls == [13]
        assert not [r for r in _table(sample) if r["feature_type"] == "cazy_family_candidate"]
        report = _run(sample)
        cache = report.metadata["cache"][ANNOTATOR]
        assert fixture_run.calls == [13]  # no run_dbcan: an existing tree pays a read of its tables, not 35 to 54 s a chunk
        assert (cache["chunks_run"], cache["chunks_reused"], cache["chunks_reread"], cache["proteins_reread"]) == (0, 0, 1, 13)
        assert cache["cache_key"] != first.metadata["cache"][ANNOTATOR]["cache_key"] and cache["reading_key"]
        fresh = _tree(tmp_path / "fresh")
        _run(fresh)
        assert _evidence(sample).read_bytes() == _evidence(fresh).read_bytes()
        assert sorted(r["feature_id"] for r in _table(sample) if r["feature_type"] == "cazy_family_candidate") == ["CBM67", "GT31"]

    def test_a_chunk_whose_tables_are_gone_runs_again(self, annotated, fixture_run, monkeypatch):
        sample, _ = annotated
        raw = sample / step_reports.BGC_ANNOTATE_RAW_DIR / ANNOTATOR
        for chunk in raw.iterdir():
            shutil.rmtree(chunk)
        monkeypatch.setattr(annotator, "ROWS_VERSION", annotator.ROWS_VERSION + "+")
        report = _run(sample)
        cache = report.metadata["cache"][ANNOTATOR]
        assert fixture_run.calls == [13, 13] and (cache["chunks_run"], cache["chunks_reread"]) == (1, 0)


def test_funsuite_cazy_writes_its_table_and_record(tmp_path, fixture_run):
    query = tmp_path / "q.faa"
    query.write_text("".join(f">{sequence_key(seq)} {tag}\n{seq}\n" for tag, seq in _proteins().items()), encoding="utf-8")
    from funsuite_bgc_np.bgc_annotate.refhits import read_query_fasta

    proteins, skipped = read_query_fasta(query)
    record = run_cazy(proteins, tmp_path / "out", 2, fresh_limit())
    assert (record["queries"], record["queries_with_hit"], record["queries_with_family"], record["queries_with_candidate"]) == (13, 12, 8, 2)
    assert record["method"] == "upstream:run_dbcan@5.2.9" and record["database_release"] == "db_v5-2-9_5-5-2026"
    assert record["values_by_feature_type"] == {"cazy_family": 8, "cazy_family_candidate": 2, "cazy_subfamily": 9}
    assert record["min_methods_agree"] == 2 and record["candidate_rule"] == annotator.CANDIDATE_RULE
    rows = list(csv.DictReader((tmp_path / "out" / annotator.STANDALONE_TABLE).open(), delimiter="\t"))
    assert len(rows) == 13 and list(rows[0]) == list(annotator.STANDALONE_COLUMNS)
    gh3 = next(r for r in rows if r["query"] == _key(GH3))
    assert gh3["cazy_families"] == "GH3" and gh3["dbcan_subfamilies"] == "GH3_e265" and gh3["substrates"] == "beta-glucan"
    assert gh3["cazy_family_candidates"] == ""
    gt31 = next(r for r in rows if r["query"] == _key(GT31))
    assert gt31["cazy_families"] == "" and gt31["cazy_family_candidates"] == "GT31:dbcan_sub" and gt31["upstream_recommendation"] == "GT31_e197"
    assert gh3["ec"] == "3.2.1.21" and gh3["methods_by_family"] == "GH3:hmm+dbcan_sub+diamond" and gh3["upstream_tools"] == "3"
    fmqa = next(r for r in rows if r["query"] == _key(FMQA))
    assert fmqa["cazy_families"] == "" and fmqa["diamond"] == "GH45_2;CBM1;GH45_2"
    assert next(r for r in rows if r["query"] == _key(AA7))["sm_overlap"] == "true"
    assert sorted(p.name for p in (tmp_path / "out" / "raw").iterdir()) == sorted(KEY_COLUMN)
    assert json.loads((tmp_path / "out" / annotator.STANDALONE_RECORD).read_text()) == record


def test_funsuite_cazy_on_a_sample_names_the_locus_tags_and_bgcs(tmp_path, fixture_run, capsys):
    from funsuite_bgc_np.cli import main

    sample = _tree(tmp_path)
    monkeypatch_ready = pytest.MonkeyPatch()
    monkeypatch_ready.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *args, **kwargs: None)
    try:
        assert main(["cazy", str(sample), "--cpus", "2", "--log-dir", str(tmp_path / "logs")]) in (0, None)
    finally:
        monkeypatch_ready.undo()
    rows = list(csv.DictReader((sample / db.CAZY_DIR / annotator.STANDALONE_TABLE).open(), delimiter="\t"))
    gh18 = next(r for r in rows if r["query"] == _key(GH18))
    assert gh18["locus_tags"] == GH18 and gh18["bgc_ids"] == "BGC_007_NC_007199.1"
    assert "8 of 13 protein(s) with a CAZy family named by at least 2 methods" in capsys.readouterr().out


# --------------------------------------------------------------------------------------------------------------------
# The standalone command and the adapter


@pytest.mark.parametrize(
    "argv, says",
    [
        (["cazy"], "one of the two"),
        (["cazy", "results/S", "--fasta", "x.faa"], "one of the two"),
        (["cazy", "--fasta", "x.faa"], "--fasta needs --output"),
    ],
)
def test_the_command_asks_for_one_input(argv, says, capsys):
    from funsuite_bgc_np.cli import main

    with pytest.raises(SystemExit) as stop:
        main(argv)
    assert stop.value.code == 2 and says in capsys.readouterr().err


def test_the_command_verifies_the_tool_before_any_work(tmp_path, monkeypatch, capsys):
    from funsuite_bgc_np.cli import main

    sample = _tree(tmp_path)
    monkeypatch.setenv("FUNSUITE_DBCAN_DIR", str(tmp_path / "no-data"))
    with pytest.raises(RuntimeError, match="Tool 'dbcan' failed pre-flight verification") as stop:
        main(["cazy", str(sample), "--log-dir", str(tmp_path / "logs")])
    assert "funsuite setup --tools dbcan" in str(stop.value)
    assert not (sample / db.CAZY_DIR).exists()


def test_the_adapter_runs_the_command(tmp_path, monkeypatch):
    sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
    try:
        from factory import ToolAdapterFactory
    finally:
        sys.path.remove(str(REPO_ROOT / "workflow" / "scripts"))
    adapter = ToolAdapterFactory.get_adapter("cazy", timeout_min=30)
    seen: list[list[str]] = []
    monkeypatch.setattr(adapter, "_execute_command", lambda cmd, log_file=None: seen.append(cmd))
    assert adapter.run(tmp_path / "S1", tmp_path / "out", threads=3).name == "cazy.json"
    assert adapter.run(tmp_path / "p.faa", tmp_path / "out", threads=3)
    assert seen[0][:3] == ["funsuite", "cazy", str(tmp_path / "S1")]
    assert seen[1][:4] == ["funsuite", "cazy", "--fasta", str(tmp_path / "p.faa")]
    assert seen[1][seen[1].index("--output") + 1] == str(tmp_path / "out")
    assert seen[1][seen[1].index("--cpus") + 1] == "3" and seen[1][seen[1].index("--timeout-min") + 1] == "30"


# --------------------------------------------------------------------------------------------------------------------
# Integration: the real run_dbcan (FUNSUITE_DBCAN_ENV and the databases of `funsuite setup --tools dbcan`)


@pytest.mark.integration
def test_every_option_is_a_flag_of_the_installed_run_dbcan():
    """Each flag FunSuite passes is one the pinned ``run_dbcan`` declares (its ``--help``), for ``CAZyme_annotation`` and
    ``database``, and the installed program says it is 5.2.9."""
    if db.env_problem():
        pytest.skip(f"run_dbcan is not installed: {db.env_problem()}")
    bin_dir = db.dbcan_env_bin()
    assert bin_dir is not None
    limit = TimeLimit.fixed("run_dbcan --help", 300, "test")
    for subcommand, words in (
        ("CAZyme_annotation", db.cazyme_command("r", "q", "o", "d", 1)),
        ("database", ["--db_dir", "--aws_s3", "--no-cgc"]),
    ):
        # rich-click wraps its help to the terminal: a wide one keeps every option's name whole
        env = {**db.run_environment(bin_dir), "COLUMNS": "250"}
        result = db.run_process([str(bin_dir / "run_dbcan"), subcommand, "--help"], limit=limit, capture_output=True, text=True, env=env)
        assert result.returncode == 0
        flags = {word for word in words if word.startswith("--")}
        missing = sorted(flag for flag in flags if flag not in result.stdout)
        assert flags and not missing, missing
    assert db.dbcan_version(bin_dir, limit) == db.DBCAN_VERSION


@pytest.mark.integration
def test_the_installed_databases_answer_like_the_fixture(tmp_path):
    """run_dbcan on the fixture's proteins alone against the installed databases writes the fixture's tables: the same
    rows (DIAMOND's in its own order), so a protein's rows do not depend on the chunk it is searched in (about a minute:
    the CAZy DIAMOND database and the 5.1 GB of dbCAN-sub models are read once)."""
    problem = db.env_problem() or next(iter(db.asset_problems()), None)
    if problem:
        pytest.skip(f"run_dbcan or the dbCAN databases are not installed: {problem}")
    proteins = [(sequence_key(seq), seq) for seq in _proteins().values()]
    db.run_cazyme_annotation(proteins, tmp_path / "run", 4, TimeLimit.fixed("run_dbcan", 1800, "test"))
    for name in (db.OVERVIEW_FILE, db.HMM_FILE, db.SUB_FILE):
        assert (tmp_path / "run" / name).read_text(encoding="utf-8") == (FIXTURE / name).read_text(encoding="utf-8"), name
    found = (tmp_path / "run" / db.DIAMOND_FILE).read_text(encoding="utf-8").splitlines()
    fixture = (FIXTURE / db.DIAMOND_FILE).read_text(encoding="utf-8").splitlines()
    assert found[0] == fixture[0] and sorted(found[1:]) == sorted(fixture[1:])
