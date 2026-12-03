"""BGC Annotate: orthology, KEGG, COG, GO and EC with eggNOG-mapper v3 and eggNOG 7 (T271, decision 33;
``docs/bgc_annotate.md`` §3, §4.1, §5, §8, §9 and §18).

``funsuite setup --tools eggnog`` (:mod:`funsuite_bgc_np.eggnog`) creates the helper env ``funsuite-eggnog`` (eggNOG-mapper
3.0.0-beta6 from its hash-checked source archive, DIAMOND 2.1.24) and runs upstream's own ``download_eggnog_data.py``, then
checks every file of the eggNOG 7 data against its pinned size and sha256; the annotator ``eggnog_mapper``
(:mod:`funsuite_bgc_np.bgc_annotate.eggnog`) runs ``emapper.py`` on every protein of the consolidated BGCs and writes one row
per orthologous group, KEGG ortholog, COG category, GO term, EC number, KEGG pathway and (T395) CAZy family eggNOG-mapper transfers.

These tests read real data (``tests/fixtures/annotation/eggnog_mapper/``, README there): eggNOG-mapper 3.0.0-beta6's own
output files for a few BGC proteins of A. fumigatus Af293 chromosome 6 (NC_007199.1) against the installed eggNOG 7 data,
trimmed to those proteins, and the GO terms they name from the release's ``go-basic.obo``. The unit tier runs no
eggNOG-mapper: the run is a stand-in that writes the fixture's real files (``FixtureRun``); the integration tests at the
end run the real one.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import sqlite3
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

from funsuite_bgc_np import eggnog as eg
from funsuite_bgc_np import eggnog_fungi as fungi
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
from funsuite_bgc_np.bgc_annotate import eggnog as annotator
from funsuite_bgc_np.bgc_annotate import ko_evidence as ko_ev
from funsuite_bgc_np.bgc_annotate.annotator import AnnotatorContext, ProteinInput
from funsuite_bgc_np.bgc_annotate.eggnog import ANNOTATOR, EggnogMapper, run_eggnog
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.reporting import TimeLimit

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "eggnog_mapper"
SAMPLE = "NC_007199.1"


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


#: The consolidated BGCs of the test tree (README.md says what each protein shows).
BGCS: dict[str, list[str]] = json.loads((FIXTURE / "bgcs.json").read_text(encoding="utf-8")) if (FIXTURE / "bgcs.json").is_file() else {}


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
        "created_at": "2026-10-20T00:00:00Z",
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


def _fixture_lines(name: str, keys: set[str]) -> str:
    """The fixture's file ``emapper.<name>`` cut to the rows of ``keys`` (comment and header lines kept)."""
    lines = (FIXTURE / f"{eg.OUTPUT_PREFIX}{name}").read_text(encoding="utf-8").splitlines(keepends=True)
    return "".join(line for line in lines if line.startswith("#") or line.split("\t", 1)[0] in keys)


class FixtureRun:
    """A stand-in for eggNOG-mapper: it writes the fixture's real output files, cut to the queries asked, into the
    chunk's directory as the real run does, reads them back with the real readers and counts its calls."""

    calls: list[int] = []

    settings: list[Any] = []

    def __call__(self, proteins, workdir: Path, cpus: int, limit, root: Path | None = None, settings=None) -> eg.EmapperRun:
        keys = {name for name, _ in proteins}
        type(self).settings.append(settings)
        workdir.mkdir(parents=True, exist_ok=True)
        for suffix in (eg.ANNOTATIONS_SUFFIX, eg.SEED_ORTHOLOGS_SUFFIX, eg.DROPPED_SUFFIX):
            (workdir / f"{eg.OUTPUT_PREFIX}{suffix}").write_text(_fixture_lines(suffix, keys), encoding="utf-8")
        type(self).calls.append(len(keys))
        return eg.EmapperRun(
            annotations=eg.read_annotations(workdir / f"{eg.OUTPUT_PREFIX}{eg.ANNOTATIONS_SUFFIX}"),
            seeds=eg.read_seed_orthologs(workdir / f"{eg.OUTPUT_PREFIX}{eg.SEED_ORTHOLOGS_SUFFIX}"),
            dropped=eg.read_dropped(workdir / f"{eg.OUTPUT_PREFIX}{eg.DROPPED_SUFFIX}"),
            command=eg.display_command(cpus, settings),
        )


def fungi_block() -> dict[str, Any]:
    """The manifest's record of the Fungi-only database as setup writes it (stand-in file size and sha256), for the pins in force."""
    return {
        **fungi.pins(),
        "diamond_version": eg.DIAMOND_VERSION,
        "source": {name: {"size": eg.DATA_FILES[name][0], "sha256": eg.DATA_FILES[name][1]} for name in fungi.SOURCE_FILES},
    }


@pytest.fixture(autouse=True)
def _stand_in_database_pins(monkeypatch: pytest.MonkeyPatch) -> None:
    """The stand-in database file of these tests is 10 bytes: the pins of its size and sha256 are the stand-in's (the real pins are
    those of the 3.3 GB file, checked in ``test_eggnog_fungi.py``)."""
    monkeypatch.setattr(fungi, "DMND_SIZE", 10)
    monkeypatch.setattr(fungi, "DMND_SHA256", "d" * 64)


@pytest.fixture
def fixture_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> type[FixtureRun]:
    """The annotator and ``funsuite eggnog`` with the stand-in run, the fixture's GO terms as the data directory's and
    the versions the real env and data state."""
    FixtureRun.calls = []
    FixtureRun.settings = []
    bin_dir = tmp_path / "env" / "bin"
    bin_dir.mkdir(parents=True)
    monkeypatch.setattr(eg, "run_emapper", FixtureRun())
    monkeypatch.setattr(eg, "env_problem", lambda: None)
    monkeypatch.setattr(eg, "eggnog_env_bin", lambda: bin_dir)
    monkeypatch.setattr(eg, "eggnog_root", lambda: FIXTURE)
    monkeypatch.setattr(eg, "asset_problems", lambda root=None: [])
    monkeypatch.setattr(eg, "fungi_database_record", lambda root=None: fungi_block())
    monkeypatch.setattr(eg, "emapper_version", lambda python, bin_dir, limit: (eg.EMAPPER_VERSION, eg.EGGNOG_DB_VERSION))
    monkeypatch.setattr(eg, "database_version", lambda root: "7.0.0")
    monkeypatch.setattr(eg, "diamond_version", lambda bin_dir, limit: eg.DIAMOND_VERSION)
    return FixtureRun


def _run(sample: Path, cpus: int = 2, sensitive: bool = False) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(
        scope,
        sample / step_reports.BGC_ANNOTATE_REPORT,
        [EggnogMapper()],
        cpus=cpus,
        annotator_options={ANNOTATOR: {"sensitive": True}} if sensitive else None,
    )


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


class TestThePreReleaseLabel:
    """eggNOG-mapper 3.0.0-beta6 is a pre-release by upstream's own word and is labelled where its version is shown or recorded, as MIBiG 5.0rc1 is (T457, audit C18)."""

    def test_the_pinned_version_is_labelled_and_any_other_is_not(self):
        assert eg.EMAPPER_PRE_RELEASE is True
        assert eg.release_label() == eg.release_label(eg.EMAPPER_VERSION) == "3.0.0-beta6 (pre-release)"
        assert eg.release_label("2.1.15") == "2.1.15" and eg.release_label("3.0.0") == "3.0.0"  # a release that is not the pinned beta is not called one

    def test_the_label_is_not_in_what_the_cache_and_the_rows_are_made_of(self):
        from funsuite_bgc_np.bgc_annotate.annotator import AnnotatorDescription
        from funsuite_bgc_np.bgc_annotate.runner import cache_key_of

        plain = AnnotatorDescription(tool_version="3.0.0-beta6", version_source="live")
        labelled = replace(plain, tool_version_label=eg.release_label("3.0.0-beta6"))
        assert (plain.recorded_version, labelled.recorded_version) == ("3.0.0-beta6", "3.0.0-beta6 (pre-release)")
        assert cache_key_of(EggnogMapper(), plain) == cache_key_of(EggnogMapper(), labelled)  # a tree searched before is served, not searched again
        assert annotator.upstream_method(eg.METHOD_TOOL, "3.0.0-beta6") == "upstream:eggnog-mapper@3.0.0-beta6"

    def test_the_standalone_and_the_help_say_it(self):
        from funsuite_bgc_np.cli import build_parser

        subparsers = next(a for a in build_parser()._actions if a.__class__.__name__ == "_SubParsersAction")
        assert "eggNOG-mapper 3.0.0-beta6 (pre-release)" in " ".join(subparsers.choices["eggnog"].format_help().split())


class TestThePins:
    def test_the_release_is_the_newest_tag_pinned_in_the_env_and_its_post_deploy_script(self):
        assert (eg.EMAPPER_VERSION, eg.EMAPPER_DISTRIBUTION_VERSION, eg.EMAPPER_TAG) == ("3.0.0-beta6", "3.0.0b6", "v3.0.0-beta6")
        assert eg.EMAPPER_COMMIT == "b3757a6d226047527a729546e58ff530d76a5d7d"
        assert (eg.EGGNOG_DB_VERSION, eg.DATA_RELEASE) == ("7.0.0", "3.0")
        assert eg.DATA_URL == "https://data.cgmlab.org/eggnog-mapper/emapper-3.0/data"
        script = (REPO_ROOT / "workflow" / "envs" / "eggnog.post-deploy.sh").read_text(encoding="utf-8")
        assert f"eggnog-mapper @ {eg.EMAPPER_SOURCE_URL}" in script
        assert f"--hash=sha256:{eg.EMAPPER_SOURCE_SHA256}" in script
        assert "--no-deps --no-build-isolation --require-hashes" in script and "pip check" in script
        env = yaml.safe_load((REPO_ROOT / eg.EGGNOG_ENV_FILE).read_text(encoding="utf-8"))
        assert env["name"] == eg.EGGNOG_ENV_NAME
        deps = [d for d in env["dependencies"] if isinstance(d, str)]
        assert f"diamond={eg.DIAMOND_VERSION}" in deps and "python=3.12.15" in deps
        assert not any(isinstance(d, dict) for d in env["dependencies"])  # no pip section: no funsuite package, no Cython
        assert not any(d.split("=")[0] in ("cython", "mmseqs2", "hmmer", "prodigal") for d in deps)

    def test_the_diamond_that_is_not_the_newest_release_is_a_recorded_exception_with_upstreams_own_source(self):
        """T487 (row A16): DIAMOND 2.1.24 is upstream's own container pin, not the newest release; the exception is written
        in the code, the env file, the summary and the spec, and says only what the source shows."""
        exception = eg.DIAMOND_PIN_EXCEPTION
        assert exception["diamond_version"] == eg.DIAMOND_VERSION == "2.1.24"
        assert exception["exception_to"].startswith("the newest release") and "decision" not in exception["exception_to"]
        assert exception["source"] == f"{eg.EMAPPER_REPO_URL}/blob/{eg.EMAPPER_TAG}/apptainer/eggnog-mapper.def"
        assert exception["source_detail"] == "%arguments, line 8: DIAMOND_VERSION=2.1.24"
        assert re.fullmatch(r"[0-9a-f]{64}", exception["source_sha256"]) and exception["read_on"] == "2026-10-29"
        assert "not repeated" in exception["not_measured"]  # the exception does not claim a later DIAMOND would differ
        env = (REPO_ROOT / eg.EGGNOG_ENV_FILE).read_text(encoding="utf-8")
        assert "apptainer/eggnog-mapper.def" in env and "DIAMOND_VERSION=2.1.24" in env
        spec = (REPO_ROOT / "docs" / "bgc_annotate.md").read_text(encoding="utf-8")
        assert "exception to the newest-release rule" in spec and exception["source_sha256"][:12] in spec

    def test_every_data_file_of_the_default_download_is_pinned_by_size_and_sha256(self):
        assert sorted(eg.DATA_FILES) == sorted(
            [
                "eggnog.db",
                "eggnog.db.taxids.bin",
                "eggnog.db.fieldpresence.bin",
                "go-basic.obo",
                "eggnog.taxa.db",
                "eggnog.taxa.db.traverse.pkl",
                "eggnog_proteins.dmnd",
            ]
        )
        for name, (size, digest) in eg.DATA_FILES.items():
            assert size > 0 and re.fullmatch(r"[0-9a-f]{64}", digest), name
        assert sum(size for size, _ in eg.DATA_FILES.values()) > 45e9  # "about 46 GB"

    def test_the_options_are_upstreams_defaults_but_the_fungi_database_at_diamonds_default_sensitivity(self):
        """T594 (the user's decision of 2026-10-30, "Fungi DB + default sens"): the table's search is DIAMOND's default sensitivity on the
        Fungi-only database; the opt-in is T593's sensitive search on the same database; nothing names the whole database."""
        assert "eggnog_mapper" in FIXED_SECTIONS and "eggnog_mapper_sensitive" in FIXED_SECTIONS
        assert TOOL_DEFAULTS["eggnog_mapper"] == {
            "mode": "diamond",
            "itype": "proteins",
            "tax_scope": "auto",
            "target_orthologs": "all",
            "donor_pool": "closest",
            "evalue": 0.001,
            "annot_evalue": 0.001,
            "dmnd_sensmode": "default",  # T594: DIAMOND's default sensitivity, not eggNOG-mapper's `sensitive`
            "dmnd_iterate": "yes",
            "dmnd_algo": "auto",
            "dmnd_block_size": 2.0,
            "dmnd_index_chunks": 1,  # T593: one index chunk, the 4 of DIAMOND's default rebuild the reference seed array 4 times
            "database_scope": "fungi",  # T594: the Fungi-only database derived at setup, the only one searched
            "database_taxid": 4751,
        }
        assert TOOL_DEFAULTS["eggnog_mapper_sensitive"] == {"dmnd_sensmode": "sensitive"}
        assert (fungi.SCOPE, fungi.FUNGI_TAXID) == ("fungi", 4751)
        assert eg.options() == TOOL_DEFAULTS["eggnog_mapper"] and eg.options() is not TOOL_DEFAULTS["eggnog_mapper"]
        assert eg.options(sensitive=True) == {**TOOL_DEFAULTS["eggnog_mapper"], "dmnd_sensmode": "sensitive"}
        assert (eg.search_mode(eg.options()), eg.search_mode(eg.options(sensitive=True))) == ("default", "sensitive")
        assert eg.option_arguments() == [
            "-m", "diamond", "--itype", "proteins", "--tax_scope", "auto", "--target_orthologs", "all",
            "--donor_pool", "closest", "--evalue", "0.001", "--annot_evalue", "0.001", "--dmnd_sensmode", "default",
            "--dmnd_iterate", "yes", "--dmnd_algo", "auto", "--dmnd_block_size", "2", "--dmnd_index_chunks", "1",
            "--report_dropped",
        ]
        assert eg.option_arguments(eg.options(sensitive=True))[eg.option_arguments().index("--dmnd_sensmode") + 1] == "sensitive"
        command = eg.emapper_command("py", "emapper.py", "q.faa", "out", "tmp", "data", 0)
        assert command[:4] == ["py", "emapper.py", "-i", "q.faa"]
        assert command[command.index("--data_dir") + 1] == "data" and command[command.index("--output_dir") + 1] == "out"
        # the Fungi-only database is always named, so emapper never falls back to the whole eggnog_proteins.dmnd
        assert command[command.index("--dmnd_db") + 1] == str(Path("data") / "eggnog_proteins.fungi.dmnd")
        assert "eggnog_proteins.dmnd" not in " ".join(command)
        assert command[command.index("--temp_dir") + 1] == "tmp"
        assert command[command.index("--cpu") + 1] == "1" and command[-1] == "--override"
        assert command[command.index("-o") + 1] == eg.OUTPUT_PREFIX
        assert eg.display_command(4)[eg.display_command(4).index("--data_dir") + 1] == "<eggnog>"
        assert eg.display_command(4)[eg.display_command(4).index("--dmnd_db") + 1] == str(Path("<eggnog>") / "eggnog_proteins.fungi.dmnd")
        sensitive = eg.display_command(4, eg.options(sensitive=True))
        assert sensitive[sensitive.index("--dmnd_sensmode") + 1] == "sensitive" and "--dmnd_db" in sensitive
        assert TOOL_TIMEOUTS_MIN["eggnog"] == 1440

    def test_a_run_never_inherits_upstreams_own_data_variables(self, tmp_path):
        base = {"PATH": "/usr/bin", "EGGNOG_DATA_DIR": "/elsewhere", "EGGNOG_DATA_ROOT": "/x", "EGGNOG_SELFTEST_URL": "u", "PYTHONPATH": "/p"}
        env = eg.run_environment(tmp_path / "bin", base)
        assert env["PATH"].split(os.pathsep)[0] == str(tmp_path / "bin")
        assert not set(eg.UPSTREAM_DATA_VARIABLES) & set(env) and "PYTHONPATH" not in env


# --------------------------------------------------------------------------------------------------------------------
# Setup and the pre-flight


def _fake_data(root: Path) -> dict[str, tuple[int, str]]:
    """Seven small files in ``root`` and the pins that name them (stand-ins for the 46 GB of eggNOG 7)."""
    root.mkdir(parents=True, exist_ok=True)
    pins = {}
    for name in eg.DATA_FILES:
        data = f"{name} of eggNOG 7\n".encode()
        (root / name).write_bytes(data)
        pins[name] = (len(data), hashlib.sha256(data).hexdigest())
    return pins


def _upstream_downloader(root: Path, staged: Path, calls: list[list[str]]):
    """Upstream's downloader as a stand-in: it copies from ``staged`` every pinned file that is not in ``root`` (it skips a file
    that exists), but the DIAMOND database when it is given ``-D``, and lists the commands it was run with."""

    def run(command, *, what, env, check):
        calls.append(list(command))
        for name in eg.DATA_FILES:
            if not (root / name).exists() and not (name == eg.DIAMOND_DB and "-D" in command):
                shutil.copy(staged / name, root / name)
        return type("Done", (), {"returncode": 0})()

    return run


def _cog_bytes(name: str) -> bytes:
    return f"{name} of NCBI COG 2024\n".encode()


@pytest.fixture
def fake_cog(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """NCBI's two COG tables as small stand-in files, pinned by their size, sha256 and md5; ``urlopen`` answers them
    and lists the URLs asked."""
    import io

    pins = {}
    for name in eg.COG_FILES:
        data = _cog_bytes(name)
        pins[name] = (f"https://ncbi.example/{name}", len(data), hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest())
    monkeypatch.setattr(eg, "COG_FILES", pins)
    asked: list[str] = []

    def urlopen(request, timeout):
        asked.append(request.full_url)
        return io.BytesIO(_cog_bytes(request.full_url.rsplit("/", 1)[1]))

    monkeypatch.setattr(eg.urllib.request, "urlopen", urlopen)
    return asked


def _install_cog(root: Path) -> None:
    (root / eg.NCBI_COG_DIR).mkdir(parents=True, exist_ok=True)
    for name in eg.COG_FILES:
        (root / eg.NCBI_COG_DIR / name).write_bytes(_cog_bytes(name))


@pytest.fixture
def fake_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A helper env whose bin/ holds the four programs (empty scripts but ``diamond``, which answers its version)."""
    bin_dir = tmp_path / "funsuite-eggnog" / "bin"
    bin_dir.mkdir(parents=True)
    for name in ("python", "emapper.py", "download_eggnog_data.py"):
        (bin_dir / name).write_text("#!/bin/sh\n", encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    (bin_dir / "diamond").write_text(f"#!/bin/sh\necho 'diamond version {eg.DIAMOND_VERSION}'\n", encoding="utf-8")
    (bin_dir / "diamond").chmod(0o755)
    monkeypatch.setenv(eg.EGGNOG_ENV_VAR, str(bin_dir.parent))
    monkeypatch.setattr(eg, "module_status", lambda python, modules: {dist: True for dist in modules.values()})
    monkeypatch.setattr(eg, "distribution_version", lambda python, dist: eg.EMAPPER_DISTRIBUTION_VERSION)
    return bin_dir


def _sqlite_with_version(path: Path, version: str) -> None:
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE version (version TEXT)")
    connection.execute("INSERT INTO version VALUES (?)", (version,))
    connection.commit()
    connection.close()


@pytest.fixture
def fake_fungi(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Path, Path]]:
    """``eggnog_fungi.build_database`` as a stand-in that writes a small database file and returns the manifest block the real one
    would (the 23 GB database cannot be read in a unit test; :class:`TestTheFungiDatabase` runs the real one on a tiny database)."""
    built: list[tuple[Path, Path]] = []

    def build(root, diamond, diamond_version, source, *, threads, say, expected=None):
        built.append((root, diamond))
        (root / fungi.DATABASE_FILE).write_bytes(b"fungi dmnd")
        return {
            **fungi.pins(),
            "diamond_version": diamond_version,
            "source": {name: dict(source[name]) for name in fungi.SOURCE_FILES},
        }

    monkeypatch.setattr(fungi, "build_database", build)
    return built


def _manifest_with_fungi(root: Path, pins: dict[str, tuple[int, str]]) -> dict[str, Any]:
    """The manifest of a complete installation: the pins, the release and the record of the Fungi-only database (its file written)."""
    (root / fungi.DATABASE_FILE).write_bytes(b"fungi dmnd")
    block = {
        **fungi.pins(),
        "diamond_version": eg.DIAMOND_VERSION,
        "source": {name: {"size": pins[name][0], "sha256": pins[name][1]} for name in fungi.SOURCE_FILES},
    }
    return {**eg.pinned_manifest(), "database_release": "7.0.0", fungi.MANIFEST_KEY: block}


class TestSetup:
    def test_without_the_env_or_the_data_the_preflight_names_setup(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(tmp_path / "eggnog"))
        health = eg.check_eggnog_health()
        assert health["ready"] is False and health["assets"] == {"eggnog_data": False}
        text = " ".join(health["errors"])
        assert "funsuite_eggnog_manifest.json missing" in text and "funsuite setup --tools eggnog" in text
        assert "FUNSUITE_EGGNOG_DIR names this directory" in text  # a wrong override is named, never worked around
        assert "eggNOG-mapper helper environment not configured" in text and "FUNSUITE_EGGNOG_ENV" in text

    def test_setup_runs_upstreams_downloader_checks_every_file_and_writes_the_manifest(self, tmp_path, monkeypatch, fake_env, fake_cog, fake_fungi):
        root = tmp_path / "eggnog"
        monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(root))
        staged = tmp_path / "server"
        pins = _fake_data(staged)
        monkeypatch.setattr(eg, "DATA_FILES", pins)
        root.mkdir()
        (root / "eggnog.db").write_bytes(b"cut short")  # an interrupted download: deleted before the downloader runs
        calls: list[list[str]] = []

        def downloader(command, *, what, env, check):
            calls.append(list(command))
            assert env["PATH"].split(os.pathsep)[0] == str(fake_env) and "EGGNOG_DATA_DIR" not in env
            for name in pins:  # upstream's downloader skips a file that exists
                if not (root / name).exists():
                    shutil.copy(staged / name, root / name)
            return type("Done", (), {"returncode": 0})()

        monkeypatch.setattr(eg, "run_installation", downloader)
        monkeypatch.setattr(eg, "database_version", lambda root: "7.0.0")
        assert eg.bootstrap_eggnog() == root
        assert calls == [[str(fake_env / "python"), str(fake_env / "download_eggnog_data.py"), "-y", "--data_dir", str(root)]]
        manifest = json.loads((root / eg.MANIFEST_FILE).read_text(encoding="utf-8"))
        assert manifest["files"] == {name: {"size": size, "sha256": digest} for name, (size, digest) in pins.items()}
        # NCBI's COG tables, beside the data, each checked against NCBI's md5 and the pinned sha256
        assert fake_cog == [eg.COG_FILES[name][0] for name in eg.COG_FILES]
        assert manifest["ncbi_cog"] == {name: dict(zip(("url", "size", "sha256", "md5"), pin, strict=True)) for name, pin in eg.COG_FILES.items()}
        assert all((root / eg.NCBI_COG_DIR / name).read_bytes() == _cog_bytes(name) for name in eg.COG_FILES)
        assert (manifest["eggnog_mapper"], manifest["data_release"], manifest["database_release"]) == ("3.0.0-beta6", "3.0", "7.0.0")
        # T594: the Fungi-only database is derived from the checked files by the helper env's DIAMOND, then recorded in the manifest
        assert fake_fungi == [(root, fake_env / "diamond")]
        assert manifest[fungi.MANIFEST_KEY]["file"] == "eggnog_proteins.fungi.dmnd" and (root / fungi.DATABASE_FILE).is_file()
        assert manifest[fungi.MANIFEST_KEY]["source"] == {name: {"size": pins[name][0], "sha256": pins[name][1]} for name in fungi.SOURCE_FILES}
        # the whole protein database is deleted once the Fungi-only one is recorded (no run reads it); its pin stays in the manifest
        assert not (root / eg.DIAMOND_DB).exists() and all((root / name).is_file() for name in eg.installed_files())
        assert manifest["files"][eg.DIAMOND_DB] == {"size": pins[eg.DIAMOND_DB][0], "sha256": pins[eg.DIAMOND_DB][1]}
        health = eg.check_eggnog_health()
        assert health["ready"] is True, health["errors"]  # the pre-flight does not ask for it
        assert health["versions"] == {"eggNOG-mapper": "3.0.0-beta6 (pre-release)", "DIAMOND": eg.DIAMOND_VERSION}  # T457: upstream's own word, as MIBiG 5.0rc1 is labelled
        # complete: a second setup downloads and derives nothing
        assert eg.bootstrap_eggnog() == root and len(calls) == 1 and len(fake_cog) == 2 and len(fake_fungi) == 1

    def test_a_file_that_is_not_the_pinned_one_is_deleted_and_setup_fails(self, tmp_path, monkeypatch, fake_env, fake_cog):
        root = tmp_path / "eggnog"
        monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(root))
        pins = _fake_data(tmp_path / "server")
        name = "go-basic.obo"
        pins[name] = (pins[name][0], "0" * 64)  # the server's file changed since the pin
        monkeypatch.setattr(eg, "DATA_FILES", pins)

        def downloader(command, *, what, env, check):
            _fake_data(root)
            return type("Done", (), {"returncode": 0})()

        monkeypatch.setattr(eg, "run_installation", downloader)
        with pytest.raises(eg.EggnogError, match="go-basic.obo has sha256 .* not the pinned 0000"):
            eg.bootstrap_eggnog()
        assert not (root / name).exists() and not (root / eg.MANIFEST_FILE).exists()

    def test_an_ncbi_table_that_is_not_the_pinned_one_installs_nothing(self, tmp_path, monkeypatch, fake_cog):
        name = eg.COG_DEFINITIONS
        url, size, digest, md5 = eg.COG_FILES[name]
        monkeypatch.setitem(eg.COG_FILES, name, (url, size, digest, "0" * 32))  # NCBI's md5 says another file
        with pytest.raises(eg.EggnogError, match="nothing was installed"):
            eg.fetch_cog_files(tmp_path)
        assert not (tmp_path / eg.NCBI_COG_DIR / name).exists()
        assert [p.name for p in (tmp_path / eg.NCBI_COG_DIR).iterdir()] == []

    def test_a_failed_download_or_a_missing_env_installs_nothing(self, tmp_path, monkeypatch, fake_env):
        monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(tmp_path / "eggnog"))
        monkeypatch.setattr(eg, "run_installation", lambda command, **kwargs: type("Failed", (), {"returncode": 1})())
        with pytest.raises(eg.EggnogError, match="download_eggnog_data.py failed"):
            eg.bootstrap_eggnog()
        monkeypatch.delenv(eg.EGGNOG_ENV_VAR)
        with pytest.raises(eg.EggnogError, match="environment is not configured"):
            eg.bootstrap_eggnog()

    def test_the_preflight_refuses_another_release_or_a_file_of_another_size(self, tmp_path, monkeypatch, fake_env, fake_cog):
        root = tmp_path / "eggnog"
        monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(root))
        pins = _fake_data(root)
        _install_cog(root)
        monkeypatch.setattr(eg, "DATA_FILES", pins)
        manifest = _manifest_with_fungi(root, pins)
        (root / eg.MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")
        assert eg.asset_problems(root) == []
        (root / eg.DIAMOND_DB).unlink()  # the whole protein database: setup deletes it and the pre-flight does not ask for it
        assert eg.asset_problems(root) == []
        (root / eg.MANIFEST_FILE).write_text(json.dumps({**manifest, "data_release": "3.1"}), encoding="utf-8")
        assert "another data release" in eg.asset_problems(root)[0]
        (root / eg.MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")
        (root / "eggnog.taxa.db").write_bytes(b"x")
        assert "eggnog.taxa.db has 1 bytes" in eg.asset_problems(root)[0]
        (root / "eggnog.taxa.db").unlink()
        assert "eggnog.taxa.db is missing" in eg.asset_problems(root)[0]
        _fake_data(root)
        (root / eg.NCBI_COG_DIR / eg.COG_FUNCTIONS).unlink()
        assert "ncbi_cog/cog-24.fun.tab is missing" in eg.asset_problems(root)[0]

    def test_the_preflight_refuses_another_eggnog_mapper_or_diamond(self, tmp_path, monkeypatch, fake_env):
        monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(tmp_path / "eggnog"))
        monkeypatch.setattr(eg, "distribution_version", lambda python, dist: "2.1.15")
        (fake_env / "diamond").write_text("#!/bin/sh\necho 'diamond version 2.2.8'\n", encoding="utf-8")
        text = " ".join(eg.check_eggnog_health()["errors"])
        assert "eggnog-mapper 2.1.15" in text and "3.0.0b6 (v3.0.0-beta6) is pinned. Recreate" in text
        assert "DIAMOND 2.2.8" in text and "2.1.24" in text
        (fake_env / "emapper.py").unlink()
        assert "'emapper.py' not found" in " ".join(eg.check_eggnog_health()["errors"])

    def test_the_preflight_requires_the_fungi_only_database_and_names_the_setup_command(self, tmp_path, monkeypatch, fake_env, fake_cog):
        """T594: the Fungi-only database is the only one the annotator searches, so a missing or wrong one fails the pre-flight of
        ``eggnog`` (the annotator's, ``funsuite eggnog``'s, the web job's and the Snakemake gate's) naming the setup command."""
        root = tmp_path / "eggnog"
        monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(root))
        pins = _fake_data(root)
        _install_cog(root)
        monkeypatch.setattr(eg, "DATA_FILES", pins)
        manifest = _manifest_with_fungi(root, pins)
        (root / eg.MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")
        assert eg.asset_problems(root) == [] and eg.fungi_database_record(root)["proteins"] == fungi.FUNGI_PROTEINS
        (root / fungi.DATABASE_FILE).unlink()  # the database file is gone
        (problem,) = eg.asset_problems(root)
        assert "Fungi-only DIAMOND database" in problem and "eggnog_proteins.fungi.dmnd is missing" in problem
        assert "funsuite setup --tools eggnog" in problem and "downloads again (23 GB) when it is no longer there and deletes afterwards" in problem
        assert "the other installed data are kept and not checked again" in problem
        (root / fungi.DATABASE_FILE).write_bytes(b"short")  # not the size setup recorded
        assert "has 5 bytes, not the 10 recorded at setup" in eg.asset_problems(root)[0]
        # an installation made before T594: no record at all
        older = {key: value for key, value in manifest.items() if key != fungi.MANIFEST_KEY}
        (root / eg.MANIFEST_FILE).write_text(json.dumps(older), encoding="utf-8")
        (problem,) = eg.asset_problems(root)
        assert "eggnog_proteins.fungi.dmnd is not built" in problem and "funsuite setup --tools eggnog" in problem
        with pytest.raises(eg.EggnogError, match="holds no record of the Fungi-only database"):
            eg.fungi_database_record(root)
        health = eg.check_eggnog_health()
        assert health["ready"] is False and health["assets"] == {"eggnog_data": False}
        # a derivation of other pins (another taxid, other counts), or from other files, is not this package's database
        for key, wrong in (("taxid", 5), ("proteins", 1), ("fasta_sha256", "0" * 64), ("builder_version", "0")):
            (root / eg.MANIFEST_FILE).write_text(json.dumps({**manifest, fungi.MANIFEST_KEY: {**manifest[fungi.MANIFEST_KEY], key: wrong}}), encoding="utf-8")
            (root / fungi.DATABASE_FILE).write_bytes(b"fungi dmnd")
            assert key.replace("_", " ") in eg.asset_problems(root)[0], key
        block = {**manifest[fungi.MANIFEST_KEY], "source": {**manifest[fungi.MANIFEST_KEY]["source"], "eggnog.db": {"size": 1, "sha256": "0" * 64}}}
        (root / eg.MANIFEST_FILE).write_text(json.dumps({**manifest, fungi.MANIFEST_KEY: block}), encoding="utf-8")
        assert "derived from other eggNOG 7 files" in eg.asset_problems(root)[0]

    def test_an_installation_made_before_t594_gets_the_fungi_database_and_nothing_else(self, tmp_path, monkeypatch, fake_env, fake_cog, fake_fungi):
        root = tmp_path / "eggnog"
        monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(root))
        pins = _fake_data(root)
        _install_cog(root)
        monkeypatch.setattr(eg, "DATA_FILES", pins)
        complete = _manifest_with_fungi(root, pins)
        (root / fungi.DATABASE_FILE).unlink()
        older = {key: value for key, value in complete.items() if key != fungi.MANIFEST_KEY}
        (root / eg.MANIFEST_FILE).write_text(json.dumps({**older, "files": {n: {"size": s, "sha256": d} for n, (s, d) in pins.items()}}), encoding="utf-8")
        calls: list[object] = []
        monkeypatch.setattr(eg, "run_installation", lambda *a, **k: calls.append(a))  # no download, and the 46 GB are not checked again
        monkeypatch.setattr(eg, "verify_files", lambda *a, **k: calls.append("verify"))
        assert eg.bootstrap_eggnog() == root
        assert calls == [] and fake_cog == [] and len(fake_fungi) == 1
        manifest = json.loads((root / eg.MANIFEST_FILE).read_text(encoding="utf-8"))
        assert manifest["files"] == older["files"] and manifest["database_release"] == "7.0.0" and fungi.MANIFEST_KEY in manifest
        assert eg.asset_problems(root) == []
        assert not (root / eg.DIAMOND_DB).exists()  # derived from the whole database that was there, which is then deleted

    def test_setup_deletes_the_whole_database_an_earlier_setup_left(self, tmp_path, monkeypatch, fake_env, fake_cog, fake_fungi):
        """An installation that is complete with the whole protein database still in it loses that file at the next setup; nothing
        is downloaded, checked or derived for it, and the pre-flight passes before and after."""
        root = tmp_path / "eggnog"
        monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(root))
        pins = _fake_data(root)
        _install_cog(root)
        monkeypatch.setattr(eg, "DATA_FILES", pins)
        (root / eg.MANIFEST_FILE).write_text(json.dumps(_manifest_with_fungi(root, pins)), encoding="utf-8")
        calls: list[object] = []
        monkeypatch.setattr(eg, "run_installation", lambda *a, **k: calls.append(a))
        monkeypatch.setattr(eg, "verify_files", lambda *a, **k: calls.append("verify"))
        said: list[str] = []
        monkeypatch.setattr(eg, "_say", lambda message, reporter: said.append(message))
        assert (root / eg.DIAMOND_DB).is_file() and eg.asset_problems(root) == []
        assert eg.bootstrap_eggnog() == root
        assert not (root / eg.DIAMOND_DB).exists() and calls == [] and fake_cog == [] and fake_fungi == []
        assert sorted(p.name for p in root.iterdir() if p.is_file()) == sorted([*eg.installed_files(), fungi.DATABASE_FILE, eg.MANIFEST_FILE])
        assert eg.asset_problems(root) == [] and eg.check_eggnog_health()["ready"] is True
        (deleted,) = [message for message in said if "deleted" in message]
        assert "eggnog_proteins.dmnd deleted" in deleted and "no run reads it" in deleted
        # a setup after that has nothing to delete and says nothing about it
        said.clear()
        assert eg.bootstrap_eggnog() == root and eg.remove_setup_only_files(root) == [] and not any("deleted" in message for message in said)

    def test_a_fungi_database_to_make_again_fetches_only_the_whole_database_then_deletes_it(self, tmp_path, monkeypatch, fake_env, fake_cog, fake_fungi):
        """Setup deleted the whole protein database and the Fungi-only one has to be derived again: setup downloads that one file,
        checks it against its pin, derives from it and deletes it; the other files are neither fetched nor hashed."""
        root = tmp_path / "eggnog"
        monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(root))
        staged = tmp_path / "server"
        pins = _fake_data(staged)
        assert _fake_data(root) == pins
        _install_cog(root)
        monkeypatch.setattr(eg, "DATA_FILES", pins)
        manifest = _manifest_with_fungi(root, pins)
        (root / eg.MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")
        (root / eg.DIAMOND_DB).unlink()  # as setup leaves an installation
        (root / fungi.DATABASE_FILE).unlink()  # the database to make again
        (problem,) = eg.asset_problems(root)
        assert "eggnog_proteins.fungi.dmnd is missing" in problem and "downloads again (23 GB)" in problem
        calls: list[list[str]] = []
        monkeypatch.setattr(eg, "run_installation", _upstream_downloader(root, staged, calls))
        hashed: list[str] = []
        sha256_of = eg.sha256_of
        monkeypatch.setattr(eg, "sha256_of", lambda path, *a, **k: (hashed.append(path.name), sha256_of(path, *a, **k))[1])
        stand_in = fungi.build_database
        there_when_derived: list[bool] = []

        def build(root, *args, **kwargs):
            there_when_derived.append((root / eg.DIAMOND_DB).is_file())
            return stand_in(root, *args, **kwargs)

        monkeypatch.setattr(fungi, "build_database", build)
        assert eg.bootstrap_eggnog() == root
        assert calls == [[str(fake_env / "python"), str(fake_env / "download_eggnog_data.py"), "-y", "--data_dir", str(root)]]
        assert hashed == [eg.DIAMOND_DB] and fake_cog == []  # only the file fetched is checked
        assert there_when_derived == [True] and len(fake_fungi) == 1
        assert not (root / eg.DIAMOND_DB).exists() and eg.asset_problems(root) == []
        assert json.loads((root / eg.MANIFEST_FILE).read_text(encoding="utf-8")) == manifest

    def test_a_whole_database_fetched_again_that_is_not_the_pinned_one_is_deleted_and_nothing_is_derived(self, tmp_path, monkeypatch, fake_env, fake_cog, fake_fungi):
        root = tmp_path / "eggnog"
        monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(root))
        staged = tmp_path / "server"
        pins = _fake_data(staged)
        _fake_data(root)
        _install_cog(root)
        monkeypatch.setattr(eg, "DATA_FILES", pins)
        manifest = _manifest_with_fungi(root, pins)
        (root / eg.MANIFEST_FILE).write_text(json.dumps({k: v for k, v in manifest.items() if k != fungi.MANIFEST_KEY}), encoding="utf-8")
        (root / eg.DIAMOND_DB).unlink()
        (root / fungi.DATABASE_FILE).unlink()
        (staged / eg.DIAMOND_DB).write_bytes(b"x" * pins[eg.DIAMOND_DB][0])  # the server's file changed since the pin (same size)
        monkeypatch.setattr(eg, "run_installation", _upstream_downloader(root, staged, []))
        with pytest.raises(eg.EggnogError, match="eggnog_proteins.dmnd has sha256 .* not the pinned"):
            eg.bootstrap_eggnog()
        assert not (root / eg.DIAMOND_DB).exists() and not (root / fungi.DATABASE_FILE).exists() and fake_fungi == []
        assert all((root / name).is_file() for name in eg.installed_files())  # the files that were right are untouched
        assert "eggnog_proteins.fungi.dmnd is not built" in eg.asset_problems(root)[0]

    def test_a_lost_file_is_fetched_without_the_whole_database_and_the_fungi_database_is_kept(self, tmp_path, monkeypatch, fake_env, fake_cog, fake_fungi):
        """A file a run reads is gone from an installation whose Fungi-only database is the pinned one: setup fetches it with
        upstream's ``-D`` (no DIAMOND database), checks the kept files and keeps the Fungi-only database and its record."""
        root = tmp_path / "eggnog"
        monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(root))
        staged = tmp_path / "server"
        pins = _fake_data(staged)
        _fake_data(root)
        _install_cog(root)
        monkeypatch.setattr(eg, "DATA_FILES", pins)
        manifest = _manifest_with_fungi(root, pins)
        (root / eg.MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")
        (root / eg.DIAMOND_DB).unlink()  # as setup leaves an installation
        (root / "go-basic.obo").unlink()  # lost
        assert "go-basic.obo is missing" in eg.asset_problems(root)[0]
        calls: list[list[str]] = []
        monkeypatch.setattr(eg, "run_installation", _upstream_downloader(root, staged, calls))
        monkeypatch.setattr(eg, "database_version", lambda root: "7.0.0")
        hashed: list[str] = []
        sha256_of = eg.sha256_of
        monkeypatch.setattr(eg, "sha256_of", lambda path, *a, **k: (hashed.append(path.name), sha256_of(path, *a, **k))[1])
        assert eg.bootstrap_eggnog() == root
        assert calls == [[str(fake_env / "python"), str(fake_env / "download_eggnog_data.py"), "-y", "-D", "--data_dir", str(root)]]
        assert fake_fungi == [] and not (root / eg.DIAMOND_DB).exists() and eg.DIAMOND_DB not in hashed
        assert set(eg.installed_files()) <= set(hashed)  # every kept file is checked again before the manifest is written again
        after = json.loads((root / eg.MANIFEST_FILE).read_text(encoding="utf-8"))
        assert after[fungi.MANIFEST_KEY] == manifest[fungi.MANIFEST_KEY] and after["files"] == manifest["files"]
        assert after["command"] == ["download_eggnog_data.py", "-y", "-D", "--data_dir", "<root>"]
        assert eg.asset_problems(root) == []

    def test_a_derivation_that_fails_leaves_no_database_and_says_how_to_rerun(self, tmp_path, monkeypatch, fake_env, fake_cog):
        root = tmp_path / "eggnog"
        monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(root))
        pins = _fake_data(root)
        _install_cog(root)
        monkeypatch.setattr(eg, "DATA_FILES", pins)
        manifest = _manifest_with_fungi(root, pins)
        (root / fungi.DATABASE_FILE).unlink()
        (root / eg.MANIFEST_FILE).write_text(json.dumps({k: v for k, v in manifest.items() if k != fungi.MANIFEST_KEY}), encoding="utf-8")

        def broken(root, diamond, diamond_version, source, *, threads, say, expected=None):
            (root / fungi.DATABASE_FILE).write_bytes(b"half")
            raise fungi.FungiDatabaseError("the proteins of Fungi that diamond getseq yields are not the pinned ones")

        monkeypatch.setattr(fungi, "build_database", broken)
        with pytest.raises(eg.EggnogError, match="could not be derived.*not the pinned ones.*funsuite setup --tools eggnog"):
            eg.bootstrap_eggnog()
        assert not (root / fungi.DATABASE_FILE).exists()
        assert fungi.MANIFEST_KEY not in json.loads((root / eg.MANIFEST_FILE).read_text(encoding="utf-8"))  # still not ready
        assert (root / eg.DIAMOND_DB).is_file()  # the whole database is kept until a derivation succeeds: the rerun downloads nothing

    def test_the_release_is_read_from_the_annotation_databases_own_version_table(self, tmp_path):
        _sqlite_with_version(tmp_path / "eggnog.db", "7.0.0")
        before = (tmp_path / "eggnog.db").read_bytes()
        assert eg.database_version(tmp_path) == "7.0.0"
        assert (tmp_path / "eggnog.db").read_bytes() == before  # read only
        with pytest.raises(eg.EggnogError, match="cannot be read"):
            eg.database_version(tmp_path / "missing")

    def test_the_setup_step_and_the_wiring(self):
        from funsuite_bgc_np.setup_envs import TOOL_ENVS
        from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL

        assert "eggnog" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["eggnog"].helpers == ("eggnog",)
        assert TOOL_ENVS["eggnog"].variable == eg.EGGNOG_ENV_VAR and TOOL_ENVS["eggnog"].carries_funsuite is False
        assert ANNOTATORS[ANNOTATOR] is EggnogMapper and ANNOTATOR in default_annotator_names()
        assert EggnogMapper.reads_bgc_mining_tools == () and EggnogMapper.reads_runs == () and EggnogMapper.provides_run is None
        assert ANNOTATOR in annotators_for_bgc_mining(["funbgcex"]) and "eggnog" in annotator_tools(None)
        assert EggnogMapper.chunk_size == 5000 and EggnogMapper.cpus_per_chunk is None
        for config in ("config/config.yaml", ".tests/integration/config/config.yaml"):
            assert '    - "eggnog_mapper"' in (REPO_ROOT / config).read_text(encoding="utf-8")


class TestTheSeedIdentityDistribution:
    """:func:`annotator.identity_distribution` and :func:`annotator.seed_identity_summary` on made-up identities whose answers
    are worked out by hand (the fixture has only identity 1.0)."""

    EDGES = [0.30, 0.50, 0.70, 0.90, 0.99]

    def test_bands_quartiles_and_the_self_hit_share_of_a_known_list(self):
        values = [0.25, 0.30, 0.49, 0.50, 0.70, 0.89, 0.90, 0.98, 0.99, 1.0]
        found = annotator.identity_distribution(values, self.EDGES)
        assert found["bands"] == {"<0.3": 1, "0.3-0.5": 2, "0.5-0.7": 1, "0.7-0.9": 2, "0.9-0.99": 2, ">=0.99": 2}  # an edge is in the band above
        assert (found["n"], found["no_identity"], found["min"], found["max"]) == (10, 0, 0.25, 1.0)
        assert (found["q1"], found["median"], found["q3"]) == (0.4925, 0.795, 0.96)  # linear interpolation, as numpy's default
        assert found["mean"] == round(sum(values) / 10, 6) == 0.7
        assert found["at_or_above_self_hit"] == 2 and found["self_hit_fraction"] == 0.2

    def test_one_value_none_and_a_missing_identity(self):
        assert annotator.identity_distribution([0.6], self.EDGES)["median"] == 0.6
        empty = annotator.identity_distribution([], self.EDGES)
        assert empty["n"] == 0 and empty["median"] is None and empty["self_hit_fraction"] is None and sum(empty["bands"].values()) == 0
        mixed = annotator.identity_distribution([None, 0.5, None], self.EDGES)  # no identity is counted apart, never as 0
        assert (mixed["n"], mixed["no_identity"], mixed["median"], mixed["min"]) == (3, 2, 0.5, 0.5) and sum(mixed["bands"].values()) == 1

    def test_the_labels_follow_the_edges(self):
        assert annotator.band_labels([0.5, 0.99]) == ["<0.5", "0.5-0.99", ">=0.99"]
        assert annotator.band_labels(self.EDGES)[0] == "<0.3" and len(annotator.band_labels(self.EDGES)) == len(self.EDGES) + 1

    def test_the_p4_pool_is_the_listed_kos_and_rows_count_once_per_gene_row(self):
        def row(feature_type: str, feature_id: str, identity: float | None) -> dict[str, Any]:
            return {"feature_type": feature_type, "feature_id": feature_id, "identity": identity}

        proteins = {
            "a": ProteinInput("a", "M", ("g1",)),
            "b": ProteinInput("b", "M", ("g2", "g3")),  # one protein at two loci: two genes, each counted
            "c": ProteinInput("c", "M", ("g4",)),
            "d": ProteinInput("d", "M", ("g5",)),
        }
        rows = {
            "a": [row("orthology_og", "og1", 1.0), row("kegg_ko", "K00001", 1.0), row("kegg_ko", "K99999", 1.0)],  # self-hit; one listed KO
            "b": [row("kegg_ko", "K00001", 0.42)],  # a listed KO at a weak seed, on two genes
            "c": [row("orthology_og", "og2", 0.8), row("kegg_ko", "K88888", 0.8)],  # a KO that is not listed
            "d": [row("orthology_og", "og3", None)],  # no KO, no identity recorded
            "e": [row("kegg_ko", "K00001", 0.9)],  # a protein that is not in the scope is left out
        }
        found = annotator.seed_identity_summary(rows, proteins, {"K00001"}, self.EDGES)
        assert found["p4_kos_listed"] == 1 and found["edges"] == self.EDGES
        assert found["genes_with_row"]["n"] == 5 and found["genes_with_row"]["no_identity"] == 1
        assert found["genes_with_kegg_ko"]["n"] == 4 and found["genes_with_kegg_ko"]["median"] == 0.61  # g1 1.0, g2 and g3 0.42, g4 0.8: the middle two are 0.42 and 0.8
        assert found["kegg_ko_rows"]["n"] == 5  # a: two rows, b: one row on two genes, c: one row
        assert found["genes_with_p4_kegg_ko"]["n"] == 3 and found["genes_with_p4_kegg_ko"]["min"] == 0.42
        assert found["genes_with_p4_kegg_ko"]["bands"]["0.3-0.5"] == 2 and found["genes_with_p4_kegg_ko"]["at_or_above_self_hit"] == 1
        assert found["p4_kegg_ko_rows"]["n"] == 3 and found["p4_kegg_ko_rows"]["median"] == 0.42
        assert found["p4_kegg_ko_rows"]["self_hit_fraction"] == round(1 / 3, 6)

    def test_summarize_reads_the_listed_kos_from_the_package_unless_given_others(self):
        proteins = {"a": ProteinInput("a", "M", ("g1",))}
        listed = sorted(ko_ev.primary_metabolism_kos())[0]
        rows = {"a": [{"feature_type": "kegg_ko", "feature_id": listed, "identity": 0.6, "qualifiers": {}}]}
        assert annotator.summarize(rows, proteins, {}, {})["seed_identity"]["genes_with_p4_kegg_ko"]["n"] == 1
        assert annotator.summarize(rows, proteins, {}, {}, primary_kos=set())["seed_identity"]["genes_with_p4_kegg_ko"]["n"] == 0
        narrow = annotator.summarize(rows, proteins, {}, {}, edges=[0.5, 0.6])["seed_identity"]
        assert narrow["self_hit_identity"] == 0.6 and narrow["genes_with_kegg_ko"]["bands"] == {"<0.5": 0, "0.5-0.6": 0, ">=0.6": 1}


def test_go_terms_are_read_with_their_alternative_ids(tmp_path):
    obo = tmp_path / "go.obo"
    obo.write_text(
        "format-version: 1.2\n\n[Term]\nid: GO:0000001\nname: first\nnamespace: biological_process\nalt_id: GO:0000002\n\n"
        "[Term]\nid: GO:0000003\nname: third\nnamespace: molecular_function\n\n[Typedef]\nid: part_of\nname: part of\n",
        encoding="utf-8",
    )
    assert eg.read_go_terms(obo, ["GO:0000002", "GO:0000003", "GO:9999999", "part_of"]) == {
        "GO:0000002": {"id": "GO:0000001", "name": "first", "namespace": "biological_process"},
        "GO:0000003": {"id": "GO:0000003", "name": "third", "namespace": "molecular_function"},
    }
    assert eg.read_go_terms(tmp_path / "none.obo", ["GO:0000001"]) == {}


# --------------------------------------------------------------------------------------------------------------------
# eggNOG-mapper's tables and the rows


GLIZ, GLIP, GLIG, GLIA, NRPS9, NO_SEED, DROPPED, BGLE, LPMO, CHITINASE = (
    "AFUA_6G09630",
    "AFUA_6G09660",
    "AFUA_6G09690",
    "AFUA_6G09710",
    "AFUA_6G09610",
    "AFUA_6G00380",
    "AFUA_6G09530",
    "AFUA_6G03570",  # a GH3 beta-glucosidase (bglE): one CAZy family
    "AFUA_6G09540",  # an AA9 LPMO: an auxiliary-activity family and a carbohydrate-binding module
    "AFUA_6G09780",  # a GH18 chitinase: a carbohydrate-binding module and a glycoside hydrolase, in one value
)


class TestTheTables:
    def test_the_annotations_are_read_with_their_confidence_from_the_files_own_legend(self):
        found = eg.read_annotations(FIXTURE / f"{eg.OUTPUT_PREFIX}{eg.ANNOTATIONS_SUFFIX}")
        assert len(found) == 11 and _key(NO_SEED) not in found and _key(DROPPED) not in found
        glig = found[_key(GLIG)]
        assert glig.values["Preferred_name"] == "gliG" and glig.values["COG_category"] == "COG0625"
        assert glig.items("EC") == ["ec:2.5.1.18"] and glig.items("KEGG_ko") == ["K22119"]
        assert glig.confidence == {
            "Preferred_name": "high", "GOs": "high", "EC": "low", "KEGG_ko": "high", "KEGG_Pathway": "low", "BRITE": "high", "PFAMs": "high"
        }
        assert glig.items("eggNOG_OGs") == ["GST_C@2759|OF-15", "GST_C@131567|CY-10!", "GST_N_2@131567|R-5"]

    def test_a_table_of_another_layout_is_refused(self, tmp_path):
        text = (FIXTURE / f"{eg.OUTPUT_PREFIX}{eg.ANNOTATIONS_SUFFIX}").read_text(encoding="utf-8")
        bad = tmp_path / "a.tsv"
        bad.write_text(text.replace("\tCOG_category\t", "\tCOG_cat\t"), encoding="utf-8")
        with pytest.raises(eg.EggnogError, match="is not eggNOG-mapper 3.0.0-beta6's"):
            eg.read_annotations(bad)
        lines = text.splitlines(keepends=True)
        row = next(line for line in lines if not line.startswith("#"))
        bad.write_text("".join(lines) + row, encoding="utf-8")
        with pytest.raises(eg.EggnogError, match="has two rows"):
            eg.read_annotations(bad)
        bad.write_text("".join(lines).replace(row, row.replace("\t", "\t\t", 1)), encoding="utf-8")
        with pytest.raises(eg.EggnogError, match="23 columns where 22 are expected"):
            eg.read_annotations(bad)

    def test_the_seeds_and_the_dropped_queries(self):
        seeds = eg.read_seed_orthologs(FIXTURE / f"{eg.OUTPUT_PREFIX}{eg.SEED_ORTHOLOGS_SUFFIX}")
        assert len(seeds) == 12 and _key(NO_SEED) not in seeds and _key(DROPPED) in seeds
        assert (seeds[_key(GLIZ)]["qstart"], seeds[_key(GLIZ)]["qend"], seeds[_key(GLIZ)]["pident"]) == (1, 489, 100.0)
        assert eg.read_dropped(FIXTURE / f"{eg.OUTPUT_PREFIX}{eg.DROPPED_SUFFIX}") == {_key(DROPPED): "no_donor_orthologs"}

    def test_a_group_name_is_split_in_both_of_its_forms(self):
        assert annotator.og_parts("GST_C@131567|CY-10!") == {"cluster": "GST_C", "taxid": "131567", "clade": "CY-10", "mark": "!"}
        assert annotator.og_parts("Zn_clus@2759|CTq-25") == {"cluster": "Zn_clus", "taxid": "2759", "clade": "CTq-25", "mark": None}
        assert annotator.og_parts("AMP-binding|5O3RR1@131567") == {"cluster": "AMP-binding|5O3RR1", "taxid": "131567", "clade": None, "mark": None}
        assert annotator.og_parts("no level") == {"cluster": None, "taxid": None, "clade": None, "mark": None}

    def test_the_levels_and_the_cog_tables_are_read_from_the_installed_files(self):
        levels = eg.read_levels(FIXTURE, ["4751", "2759", "5042", "x"])
        assert levels["4751"] == {"name": "Fungi", "rank": "kingdom", "depth": 5}
        assert levels["5042"]["name"] == "Eurotiales" and levels["5042"]["depth"] > levels["4751"]["depth"] > levels["2759"]["depth"]
        categories, cogs = eg.read_cog_tables(FIXTURE, ["COG1020", "COG9999"])
        assert len(categories) == 26 and categories["Q"] == "Secondary metabolites biosynthesis, transport and catabolism"
        assert categories["X"] == "Mobilome: prophages, transposons"  # the line without a colour
        assert cogs == {"COG1020": {"categories": ["Q"], "name": cogs["COG1020"]["name"], "gene": "EntF"}}


class TestTheRows:
    def test_every_value_is_one_row_and_every_row_rests_on_the_seed_alignment(self, annotated):
        sample, report = annotated
        table = _table(sample)
        run = next(r for r in report.tool_runs if r.annotator == ANNOTATOR)
        # T457: the run record says the release is a pre-release; the rows keep the bare version, which their method names and their evidence id hashes
        assert (run.status, run.tool, run.tool_version, run.version_source) == ("done", "eggNOG-mapper", "3.0.0-beta6 (pre-release)", "live")
        assert {row["tool_version"] for row in table} == {"3.0.0-beta6"} and {row["method"] for row in table} == {"upstream:eggnog-mapper@3.0.0-beta6"}
        assert [(db.name, db.version, db.version_source) for db in run.databases] == [
            ("eggNOG", "7.0.0", "live"),
            ("eggNOG proteins (DIAMOND, Fungi only, eggnog_proteins.fungi.dmnd)", "7.0.0", "pinned"),  # T594: the only protein database searched
        ]
        assert run.databases[1].sha256 == fungi.FUNGI_FASTA_SHA256 and "--dmnd_db" in " ".join(run.command)
        assert {r["method"] for r in table} == {"upstream:eggnog-mapper@3.0.0-beta6"}
        assert {r["evidence_class"] for r in table} == {"orthology_transfer"} and {r["level_hint"] for r in table} == {"E3"}
        assert {(r["db_name"], r["db_version"]) for r in table} == {("eggNOG", "7.0.0")}
        assert {r["feature_type"] for r in table} == set(annotator.FEATURE_TYPES)
        for r in _rows(sample, GLIZ):
            assert (r["q_start"], r["q_end"], r["identity"], r["q_coverage"], r["t_coverage"]) == ("1", "489", "1.0", "1.0", "1.0")
            assert r["qualifiers"]["seed_ortholog"] == "330879.Q4WMK0" and r["qualifiers"]["basis"] == "seed_ortholog_alignment"
            assert r["qualifiers"]["tax_ceiling"] == "Eukaryota"

    def test_the_narrowest_group_by_taxonomy_is_primary_whatever_the_order(self, annotated):
        sample, _ = annotated
        groups = {r["feature_id"]: r for r in _rows(sample, GLIZ, "orthology_og")}
        assert groups["Zn_clus@2759|CTq-25"]["qualifiers"]["primary"] is True
        assert groups["Zn_clus@2759|CTq-25"]["feature_label"] == "Eukaryota" and groups["Zn_clus@2759|CTq-25"]["qualifiers"]["preferred_name"] == "gliZ"
        assert groups["Zn_clus@131567|A-1*"]["qualifiers"]["primary"] is False and groups["Zn_clus@131567|A-1*"]["qualifiers"]["mark"] == "*"
        # gliG lists its deepest group first: eggNOG-mapper's order is not the levels' order
        glig = [r for r in _rows(sample, GLIG, "orthology_og")]
        assert [r["qualifiers"]["primary"] for r in sorted(glig, key=lambda r: r["qualifiers"]["position"])] == [True, False, False]
        # the NRPS gliP: three domain families, each at cellular organisms: all three are the narrowest
        assert sorted(r["qualifiers"]["primary"] for r in _rows(sample, GLIP, "orthology_og")) == [True, True, True]
        nrps9 = [r for r in _rows(sample, NRPS9, "orthology_og") if r["qualifiers"]["primary"]]
        assert [(r["feature_id"], r["feature_label"]) for r in nrps9] == [("PP-binding@716546|fji-37", "leotiomyceta")]

    def test_a_cog_accession_gives_ncbis_categories_and_eggnog_7s_s_says_no_cog_was_assigned(self, annotated):
        """T478 (comparison row A06): ``S`` is what eggNOG 7 writes for every group it maps to no COG, functional groups included
        (GliZ, a Zn(2)Cys(6) regulator of the gliotoxin cluster), so it is not NCBI's "Function unknown"; a COG accession
        still gives its NCBI categories, unchanged."""
        sample, _ = annotated
        (glip,) = _rows(sample, GLIP, "cog_category")
        assert (glip["feature_id"], glip["feature_label"]) == ("Q", "Secondary metabolites biosynthesis, transport and catabolism")
        assert glip["qualifiers"]["value"] == "COG1020" and glip["qualifiers"]["from"] == "ncbi_cog_definition"
        assert glip["qualifiers"]["cog_gene"] == "EntF" and glip["qualifiers"]["rank"] == 1
        assert "cog_assigned" not in glip["qualifiers"]  # a real COG's row is as it was
        (gliz,) = _rows(sample, GLIZ, "cog_category")
        assert (gliz["feature_id"], gliz["feature_label"], gliz["qualifiers"]["from"]) == ("S", "no COG assigned (eggNOG 7 'S')", "eggnog_category")
        assert gliz["qualifiers"]["cog_assigned"] is False and gliz["qualifiers"]["value"] == "S"
        assert gliz["level_hint"] == "E3" and gliz["method"] == "upstream:eggnog-mapper@3.0.0-beta6"  # the row's own hint is unchanged
        # every `S` the run wrote is relabelled, and no row anywhere says "Function unknown"
        assert {r["feature_label"] for r in _table(sample) if r["feature_type"] == "cog_category" and r["feature_id"] == "S"} == {annotator.NO_COG_LABEL}
        assert not [r for r in _table(sample) if r["feature_label"] == "Function unknown"]

    def test_cog_rows_of_a_value(self):
        categories = {"Q": "Secondary metabolites biosynthesis, transport and catabolism", "S": "Function unknown", "K": "Transcription"}
        cogs = {"COG1020": {"categories": ["Q", "S"], "name": "NRPS", "gene": "EntF"}, "COG0001": {"categories": ["S"], "name": "x", "gene": None}}
        rows = annotator.cog_rows_values
        assert rows("-", categories, cogs) == rows("", categories, cogs) == []
        assert rows("COG9999", categories, cogs) == []  # an accession NCBI does not define gives no row
        assert rows("S", categories, cogs) == [("S", "no COG assigned (eggNOG 7 'S')", {"value": "S", "from": "eggnog_category", "cog_assigned": False})]
        assert rows(" S ", categories, cogs) == rows("S", categories, cogs)
        # a COG accession gives NCBI's categories in order: NCBI's own category S is a real category, "Function unknown"
        (q, s_row) = rows("COG1020", categories, cogs)
        assert (q[0], q[1], q[2]["rank"]) == ("Q", categories["Q"], 1) and (s_row[0], s_row[1], s_row[2]["rank"]) == ("S", "Function unknown", 2)
        assert not any("cog_assigned" in r[2] for r in (q, s_row)) and q[2]["from"] == s_row[2]["from"] == "ncbi_cog_definition"
        (only_s,) = rows("COG0001", categories, cogs)
        assert (only_s[0], only_s[1], only_s[2]["from"]) == ("S", "Function unknown", "ncbi_cog_definition") and "cog_assigned" not in only_s[2]
        # any other letters of a value are as eggNOG-mapper wrote them (eggNOG 7 writes none, spec §18 item 9)
        assert [(r[0], r[1], r[2]["from"]) for r in rows("KQ", categories, cogs)] == [("K", "Transcription", "eggnog_category"), ("Q", categories["Q"], "eggnog_category")]

    def test_kegg_go_ec_and_pathways(self, annotated):
        sample, _ = annotated
        assert [r["feature_id"] for r in _rows(sample, GLIP, "kegg_ko")] == ["K22118"]
        terms = {r["feature_id"]: r for r in _rows(sample, GLIP, "go_term")}
        assert terms["GO:2001310"]["feature_label"] == "gliotoxin biosynthetic process"
        assert terms["GO:2001310"]["qualifiers"]["namespace"] == "biological_process" and terms["GO:2001310"]["qualifiers"]["confidence"] == "high"
        (ec,) = _rows(sample, GLIG, "ec_number")
        assert ec["feature_id"] == "EC:2.5.1.18" and ec["qualifiers"]["value"] == "ec:2.5.1.18" and ec["qualifiers"]["confidence"] == "low"
        assert "never raises a level" in ec["qualifiers"]["supporting_only"]
        assert sorted((r["feature_id"], r["qualifiers"]["value"] if "value" in r["qualifiers"] else None) for r in _rows(sample, GLIG, "pathway")) == [
            ("map00480", None),
            ("map01100", None),
        ]
        assert sorted(r["qualifiers"]["kegg_ids"] for r in _rows(sample, GLIG, "pathway")) == [["00480"], ["01100"]]

    def test_the_cazy_column_is_one_row_per_family_a_vote_and_never_a_class(self, annotated):
        """T395 (decision 45): eggNOG-mapper's ``CAZy`` column, as the real run wrote it for three BGC proteins, is one
        ``orthology_cazy`` row per family, orthology evidence at E3 that rests on the seed ortholog's alignment, and
        reconciliation takes no class from it alone: with eggNOG-mapper the only annotator, a GH3 protein stays at the
        E3 its orthology rows give, with no class."""
        sample, report = annotated
        genes = {gene.locus_tag: gene for gene in report.genes}
        for tag in (BGLE, LPMO, CHITINASE):
            assert (genes[tag].protein_class, genes[tag].role, genes[tag].level) == (None, "unknown_conserved", "E3"), tag
            assert "CAZy family" not in genes[tag].summary
        (gh3,) = _rows(sample, BGLE, "orthology_cazy")
        assert (gh3["feature_id"], gh3["feature_label"]) == ("GH3", "Glycoside Hydrolase Family 3.")
        assert (gh3["evidence_class"], gh3["level_hint"], gh3["method"]) == ("orthology_transfer", "E3", "upstream:eggnog-mapper@3.0.0-beta6")
        assert gh3["qualifiers"]["value"] == "GH3|Glycoside Hydrolase Family 3." and gh3["qualifiers"]["family"] == "GH3"
        assert gh3["qualifiers"]["confidence"] == "low" and gh3["qualifiers"]["basis"] == "seed_ortholog_alignment"
        assert "no class alone" in gh3["qualifiers"]["vote_only"] and "sm_overlap" not in gh3["qualifiers"]
        assert (gh3["q_start"], gh3["q_end"]) != ("", "") and float(gh3["identity"]) > 0  # the seed alignment, as every row
        # one value of two families is two rows; the carbohydrate-binding modules are families too
        assert {r["feature_id"]: r["feature_label"] for r in _rows(sample, CHITINASE, "orthology_cazy")} == {
            "CBM14": "Carbohydrate-Binding Module Family 14.",
            "GH18": "Glycoside Hydrolase Family 18.",
        }
        lpmo = {r["feature_id"]: r for r in _rows(sample, LPMO, "orthology_cazy")}
        assert sorted(lpmo) == ["AA9", "CBM1"]
        assert "sm_overlap" not in lpmo["AA9"]["qualifiers"]  # AA9 is no SM-oxidoreductase overlap (P8: AA1, AA3, AA7)
        # a protein whose CAZy column is "-" has no such row
        assert _rows(sample, GLIP, "orthology_cazy") == [] and _rows(sample, GLIZ, "orthology_cazy") == []

    def test_a_cazy_value_is_read_as_family_and_description_and_anything_else_is_an_error(self):
        def annotation(value: str) -> eg.Annotation:
            return eg.Annotation(query="q", values={"CAZy": value})

        assert annotator.cazy_values(annotation("-")) == [] and annotator.cazy_values(annotation("")) == []
        assert annotator.cazy_values(annotation("GT31|Glycosyltransferase Family 31.,GT31|Glycosyltransferase Family 31.")) == [
            ("GT31", "Glycosyltransferase Family 31.", "GT31|Glycosyltransferase Family 31.")
        ]
        assert [f for f, _, _ in annotator.cazy_values(annotation("AA7|Auxiliary Activities 7.,GH5_7|Glycoside Hydrolase Family 5."))] == ["AA7", "GH5_7"]
        for bad in ("GH3", "Glycoside Hydrolase|GH3", "|GH3"):
            with pytest.raises(eg.EggnogError, match="is not '<family>\\|<description>'"):
                annotator.cazy_values(annotation(bad))

    def test_an_aa1_aa3_or_aa7_family_carries_the_sm_overlap_of_p8_and_a_subfamily_name_is_read_at_the_family_level(self):
        seed = {"bitscore": 10.0, "evalue": 1e-5, "qstart": 1, "qend": 9, "pident": 50.0, "qcov": 90.0, "scov": 80.0, "sstart": 1, "send": 9}
        values = {"seed_ortholog": "1.x", "tax_ceiling": "Fungi", "CAZy": "AA7|Auxiliary Activities 7.,GH5_7|Glycoside Hydrolase Family 5.,AA4|Auxiliary Activities 4."}
        rows = annotator.protein_rows(eg.Annotation(query="q", values=values, confidence={"CAZy": "high"}), seed, {}, "3.0.0-beta6", "7.0.0")
        by_id = {r["feature_id"]: r for r in rows if r["feature_type"] == "orthology_cazy"}
        assert by_id["AA4"]["qualifiers"]["sm_overlap"] is True  # T488: AA4 is one of P8's families too
        assert by_id["AA7"]["qualifiers"]["sm_overlap"] is True and by_id["AA7"]["qualifiers"]["sm_overlap_policy"].startswith("P8")
        assert by_id["GH5_7"]["qualifiers"]["family"] == "GH5" and "sm_overlap" not in by_id["GH5_7"]["qualifiers"]
        assert by_id["AA7"]["qualifiers"]["confidence"] == "high"

    def test_a_protein_with_no_seed_or_no_donor_is_searched_and_has_no_row(self, annotated):
        sample, report = annotated
        assert _rows(sample, NO_SEED) == [] and _rows(sample, DROPPED) == []
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["genes"] == 13 and summary["genes_with_seed_ortholog"] == 12 and summary["genes_with_row"] == 11
        assert summary["genes_dropped"] == {"no_donor_orthologs": 1}
        run = next(r for r in report.tool_runs if r.annotator == ANNOTATOR)
        assert (run.keys_searched, run.keys_with_rows) == (13, 11)

    def test_the_summary_counts_the_rows_and_genes_of_each_feature_type(self, annotated):
        sample, report = annotated
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        table = _table(sample)
        assert summary["rows"]["gene_rows"] == len(table) == sum(summary["rows_by_feature_type"].values())
        assert summary["genes_with"]["kegg_ko"] == 11 and summary["genes_with"]["ec_number"] == 8
        assert summary["genes_with"]["orthology_cazy"] == 3
        assert summary["cazy_families"] == {"AA9": 1, "CBM1": 1, "CBM14": 1, "GH18": 1, "GH3": 1}
        assert summary["genes_with_cog_category_from"] == {"eggnog_category": 8, "ncbi_cog_definition": 3}
        assert summary["genes_no_cog_assigned"] == 8 and summary["genes_with"]["cog_category"] == 11  # eight of the eleven say 'S'
        assert summary["narrowest_group_level"]["4751 Fungi"] == 7
        assert summary["eggnog_mapper"]["version"] == "3.0.0-beta6" and summary["eggnog_mapper"]["options"] == TOOL_DEFAULTS["eggnog_mapper"]
        assert summary["eggnog_mapper"]["version_label"] == "3.0.0-beta6 (pre-release)"  # T457: beside the bare version
        assert set(summary["columns_not_rows"]) == {"PFAMs", "KEGG_Module", "KEGG_Reaction", "KEGG_rclass", "BRITE", "KEGG_TC", "BiGG_Reaction"}

    def test_the_summary_says_the_seed_identity_beside_the_ko_and_p4_statistics(self, annotated):
        """T487 (rows A21 and A16): every KEGG-ortholog statistic of the summary has the seed identity beside it. The fixture is
        eggNOG-mapper's real output for twelve Af293 proteins, every one of them an eggNOG seed itself (identity 1.0): the
        best case the card names, and the distribution says so instead of leaving the counts to look like transfers."""
        _sample, report = annotated
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        seed = summary["seed_identity"]
        assert seed["method"] == "funsuite-heuristic:seed-identity-distribution" and "pident" in seed["basis"]
        assert seed["edges"] == TOOL_DEFAULTS["bgc_annotate"]["eggnog_seed_identity_edges"] and seed["self_hit_identity"] == 0.99
        assert seed["p4_kos_listed"] == len(ko_ev.primary_metabolism_kos()) == 2900
        # beside genes_with / rows_by_feature_type: the same counts, with the identity of each
        assert seed["genes_with_row"]["n"] == summary["genes_with_row"] == 11
        assert seed["genes_with_kegg_ko"]["n"] == summary["genes_with"]["kegg_ko"] == 11
        assert seed["kegg_ko_rows"]["n"] == summary["rows_by_feature_type"]["kegg_ko"] == 17
        for name in ("genes_with_row", "genes_with_kegg_ko", "kegg_ko_rows"):
            found = seed[name]
            assert (found["min"], found["median"], found["max"]) == (1.0, 1.0, 1.0) and found["no_identity"] == 0
            assert found["at_or_above_self_hit"] == found["n"] and found["self_hit_fraction"] == 1.0
            assert found["bands"][">=0.99"] == found["n"] and sum(found["bands"].values()) == found["n"]
        # none of the twelve proteins has a KEGG ortholog of P4's list: the P4 pool is empty and says so (not 0.0 or 1.0)
        for name in ("genes_with_p4_kegg_ko", "p4_kegg_ko_rows"):
            assert seed[name]["n"] == 0 and seed[name]["median"] is None and seed[name]["self_hit_fraction"] is None
        assert "metadata.reconciliation.ko_evidence" in seed["note"]
        # the DIAMOND exception is in the same summary as the DIAMOND version
        block = summary["eggnog_mapper"]
        assert block["diamond_version"] == "2.1.24" and block["diamond_pin"] == eg.DIAMOND_PIN_EXCEPTION

    def test_the_seed_identity_is_made_from_the_rows_and_changes_neither_the_cache_nor_the_reading_key(self, annotated, fixture_run):
        """The distribution is a summary only: no new run of eggNOG-mapper, no new reading of its files, the same evidence table."""
        sample, _ = annotated
        table = sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)
        before = table.read_bytes()
        assert annotator.ROWS_VERSION == "5" and fixture_run.calls == [13]
        report = _run(sample, cpus=1)
        assert fixture_run.calls == [13] and table.read_bytes() == before
        assert report.metadata["cache"][ANNOTATOR]["chunks_reused"] == 1
        assert report.metadata["annotator_summaries"][ANNOTATOR]["seed_identity"]["genes_with_kegg_ko"]["n"] == 11

    def test_a_rerun_reads_the_cache_and_writes_the_same_bytes(self, annotated, fixture_run):
        sample, _ = annotated
        table = sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)
        before = table.read_bytes()
        assert fixture_run.calls == [13]
        report = _run(sample, cpus=1)
        assert table.read_bytes() == before and fixture_run.calls == [13]
        assert report.metadata["cache"][ANNOTATOR]["chunks_reused"] == 1
        # the counts that read eggNOG-mapper's own files come from the kept raw files of the cached chunk
        assert report.metadata["annotator_summaries"][ANNOTATOR]["genes_with_seed_ortholog"] == 12

    def test_another_option_runs_every_protein_again(self, annotated, fixture_run, monkeypatch):
        sample, _ = annotated
        monkeypatch.setitem(TOOL_DEFAULTS, "eggnog_mapper", {**TOOL_DEFAULTS["eggnog_mapper"], "dmnd_block_size": 4.0})
        report = _run(sample)
        assert fixture_run.calls == [13, 13] and report.metadata["cache"][ANNOTATOR]["chunks_run"] == 1

    def test_the_index_chunks_are_in_the_cache_key(self, annotated, fixture_run, monkeypatch):
        """T593: the number of DIAMOND index chunks is a speed setting that still decides a rare weak hit (measured: one more
        seed in 27 proteins, none in 1,061), so it is in the cache key: a tree searched with the 4 chunks of DIAMOND's
        default is searched again, once, with the 1 of the table."""
        sample, _ = annotated
        monkeypatch.setitem(TOOL_DEFAULTS, "eggnog_mapper", {**TOOL_DEFAULTS["eggnog_mapper"], "dmnd_index_chunks": 4})
        report = _run(sample)
        assert fixture_run.calls == [13, 13] and report.metadata["cache"][ANNOTATOR]["chunks_run"] == 1


class TestTheFungiDatabaseSearch:
    """T594 (the user's decision of 2026-10-30): every search is of the Fungi-only database; the default is DIAMOND's default
    sensitivity and the opt-in is the sensitive one; both are in the cache key, on every row and in the run record, and the cost is
    said wherever the rows are."""

    def test_every_row_says_the_database_and_the_sensitivity_of_the_search(self, annotated):
        sample, _ = annotated
        table = _table(sample)
        assert table
        for r in table:
            q = r["qualifiers"]
            assert (q["search_database"], q["search_database_method"], q["dmnd_sensmode"], q["dmnd_iterate"]) == (
                "fungi",
                "funsuite-heuristic:eggnog-fungi-subset",
                "default",
                "yes",
            )
            assert r["method"] == "upstream:eggnog-mapper@3.0.0-beta6"  # the rows are eggNOG-mapper's, the subset is the database's own method

    def test_the_summary_and_the_run_record_say_the_search_and_what_it_costs(self, annotated):
        sample, report = annotated
        summary = report.metadata["annotator_summaries"][ANNOTATOR]["eggnog_mapper"]
        assert summary["options"] == eg.options()
        search = summary["search"]
        assert (search["mode"], search["dmnd_sensmode"], search["dmnd_iterate"]) == ("default", "default", "yes")
        assert (search["database_scope"], search["database_taxid"], search["whole_database_searched"]) == ("fungi", 4751, False)
        assert search["database"]["proteins"] == fungi.FUNGI_PROTEINS and search["database"]["fasta_sha256"] == fungi.FUNGI_FASTA_SHA256
        assert search["database"]["method"] == fungi.METHOD and search["database"]["derived_from"] == sorted(fungi.SOURCE_FILES)
        assert search["cost"] == fungi.SCOPE_NOTE
        for words in ("non-fungal ortholog is not found", "1 of 22 proteins of SSB000029.1", "9 KEGG orthologs and 24 GO terms", "lost none", "E-value is that of the smaller database"):
            assert words in fungi.SCOPE_NOTE
        run = next(r for r in report.tool_runs if r.annotator == ANNOTATOR)
        assert "--dmnd_sensmode" in run.command and run.command[run.command.index("--dmnd_sensmode") + 1] == "default"
        assert run.command[run.command.index("--dmnd_db") + 1].endswith("eggnog_proteins.fungi.dmnd")

    def test_the_opt_in_is_the_sensitive_search_on_the_same_database_and_runs_every_protein_again(self, annotated, fixture_run):
        sample, first = annotated
        report = _run(sample, sensitive=True)
        assert fixture_run.calls == [13, 13] and report.metadata["cache"][ANNOTATOR]["chunks_run"] == 1  # another search: another cache key
        assert report.metadata["cache"][ANNOTATOR]["cache_key"] != first.metadata["cache"][ANNOTATOR]["cache_key"]
        assert fixture_run.settings[-1] == eg.options(sensitive=True) and fixture_run.settings[0] == eg.options()
        for r in _table(sample):
            assert (r["qualifiers"]["search_database"], r["qualifiers"]["dmnd_sensmode"], r["qualifiers"]["dmnd_iterate"]) == ("fungi", "sensitive", "yes")
        search = report.metadata["annotator_summaries"][ANNOTATOR]["eggnog_mapper"]["search"]
        assert (search["mode"], search["dmnd_sensmode"], search["database_scope"], search["whole_database_searched"]) == ("sensitive", "sensitive", "fungi", False)
        run = next(r for r in report.tool_runs if r.annotator == ANNOTATOR)
        assert run.command[run.command.index("--dmnd_sensmode") + 1] == "sensitive" and run.command[run.command.index("--dmnd_db") + 1].endswith("eggnog_proteins.fungi.dmnd")
        # and back: the default's key is the default's, so the default is searched again (one cache key is kept at a time)
        again = _run(sample)
        assert again.metadata["cache"][ANNOTATOR]["cache_key"] == first.metadata["cache"][ANNOTATOR]["cache_key"]
        assert fixture_run.calls == [13, 13, 13]

    def test_the_database_is_in_the_cache_key(self, annotated, fixture_run, monkeypatch):
        """A new derivation of the subset (another FASTA) is another database: its record is in the cache key."""
        sample, _ = annotated
        monkeypatch.setattr(eg, "fungi_database_record", lambda root=None: {**fungi_block(), "fasta_sha256": "e" * 64})
        report = _run(sample)
        assert fixture_run.calls == [13, 13] and report.metadata["cache"][ANNOTATOR]["chunks_run"] == 1

    def test_the_default_options_are_the_tables_and_add_nothing_to_the_default_key(self, fixture_run, tmp_path):
        """What the cache key of the default search is made of has one source, ``TOOL_DEFAULTS["eggnog_mapper"]``: a run that asks
        for nothing and one that asks for ``sensitive: False`` key alike."""
        plain = EggnogMapper().describe(_context(tmp_path))
        asked = EggnogMapper().describe(replace(_context(tmp_path), options={"sensitive": False}))
        assert plain.parameters == asked.parameters and plain.parameters["options"] == TOOL_DEFAULTS["eggnog_mapper"]
        sensitive = EggnogMapper().describe(replace(_context(tmp_path), options={"sensitive": True}))
        assert sensitive.parameters["options"]["dmnd_sensmode"] == "sensitive" and sensitive.parameters != plain.parameters


class TestTheOptInSensitiveSearchIsWiredInEveryPath:
    """T594: ``--eggnog-sensitive`` (CLI), ``bgc_annotate.eggnog_mapper.sensitive`` (Snakemake) and the web job's ``eggnog_sensitive``
    JSON boolean ask for DIAMOND's sensitive sensitivity on the Fungi-only database; each is off by default."""

    def _main(self, monkeypatch, tmp_path, *argv: str) -> dict[str, Any]:
        """Run ``funsuite bgc-annotate`` with the runner stubbed; return what it was given."""
        from types import SimpleNamespace

        from funsuite_bgc_np import cli

        sample = _tree(tmp_path)
        seen: dict[str, Any] = {}

        def fake_run(scope, out, annotators, **kwargs):
            seen["annotators"], seen["kwargs"] = [a.name for a in annotators], kwargs
            return SimpleNamespace(status="annotated", tool_runs=[], metadata={}, step_status=None)

        monkeypatch.setattr(cli, "run_bgc_annotate", fake_run)
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda *a, **k: None)
        cli.main(["bgc-annotate", str(sample), "--log-dir", str(tmp_path / "logs"), *argv])
        return seen

    def test_the_cli_flag_reaches_the_runner_as_an_option_of_the_annotator(self, monkeypatch, tmp_path):
        from funsuite_bgc_np.cli import build_parser

        assert build_parser().parse_args(["bgc-annotate", "x"]).eggnog_sensitive is False
        assert build_parser().parse_args(["bgc-annotate", "x", "--eggnog-sensitive"]).eggnog_sensitive is True
        assert build_parser().parse_args(["eggnog", "x"]).sensitive is False and build_parser().parse_args(["eggnog", "x", "--sensitive"]).sensitive is True
        assert self._main(monkeypatch, tmp_path / "a")["kwargs"]["annotator_options"] == {}
        asked = self._main(monkeypatch, tmp_path / "b", "--eggnog-sensitive")
        assert asked["kwargs"]["annotator_options"] == {"eggnog_mapper": {"sensitive": True}} and "eggnog_mapper" in asked["annotators"]

    def test_asking_for_it_without_the_annotator_is_a_usage_error(self, monkeypatch, tmp_path):
        with pytest.raises(SystemExit) as error:
            self._main(monkeypatch, tmp_path, "--annotators", "context_ingest", "--eggnog-sensitive")
        assert error.value.code == 2

    def test_the_help_states_the_cost_and_that_the_database_is_the_fungi_one(self):
        from funsuite_bgc_np.cli import build_parser

        parser = build_parser()
        subparsers = next(a for a in parser._actions if a.__class__.__name__ == "_SubParsersAction")
        for command in ("bgc-annotate", "eggnog"):
            text = " ".join(subparsers.choices[command].format_help().split()).replace("non- fungal", "non-fungal")  # argparse breaks a line after a hyphen
            assert "Fungi-only" in text and "non-fungal ortholog is not found" in text and "E-value is that of the smaller database" in text, command

    def test_the_standalone_command_passes_it_to_the_search_and_records_it(self, tmp_path, fixture_run):
        query = tmp_path / "q.faa"
        query.write_text("".join(f">{sequence_key(seq)} {tag}\n{seq}\n" for tag, seq in _proteins().items()), encoding="utf-8")
        from funsuite_bgc_np.bgc_annotate.refhits import read_query_fasta

        proteins, _skipped = read_query_fasta(query)
        default = run_eggnog(proteins, tmp_path / "default", 2, fresh_limit())
        sensitive = run_eggnog(proteins, tmp_path / "sensitive", 2, fresh_limit(), sensitive=True)
        assert fixture_run.settings == [eg.options(), eg.options(sensitive=True)]
        assert (default["search"]["mode"], sensitive["search"]["mode"]) == ("default", "sensitive")
        assert sensitive["options"]["dmnd_sensmode"] == "sensitive" and default["options"]["dmnd_sensmode"] == "default"
        assert default["search"]["whole_database_searched"] is False and default["search"]["database_scope"] == "fungi"
        assert "--dmnd_db" in default["command"] and "<eggnog>" in default["command"][default["command"].index("--dmnd_db") + 1]
        assert default["search"]["cost"] == fungi.SCOPE_NOTE

    def test_the_web_job_records_the_search_and_passes_the_flag_only_when_ticked(self, tmp_path):
        from funsuite_bgc_np.server import pipeline_runner

        kwargs = dict(
            mining_tools=["antismash"], cpus=2, skip_corefinder=True, skip_bigscape=True, skip_mibig_blast=True,
            starfish_sketch_merge_bp=100, icsbgc_skip_cassis=False, deeppk=False, chamois=False,
        )
        default = pipeline_runner.job_parameters(**kwargs)["bgc_annotate"]["eggnog_mapper"]
        sensitive = pipeline_runner.job_parameters(**kwargs, eggnog_sensitive=True)["bgc_annotate"]["eggnog_mapper"]
        assert default["sensitive"] is False and default["options"] == TOOL_DEFAULTS["eggnog_mapper"]
        assert sensitive["sensitive"] is True and sensitive["options"] == {**TOOL_DEFAULTS["eggnog_mapper"], "dmnd_sensmode": "sensitive"}
        assert default["database"]["scope"] == sensitive["database"]["scope"] == "fungi" and default["database"]["file"] == "eggnog_proteins.fungi.dmnd"
        plain = pipeline_runner.bgc_annotate_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path / "logs", 3, ["eggnog_mapper"])
        asked = pipeline_runner.bgc_annotate_command(Path("python"), tmp_path / "c.json", tmp_path, tmp_path / "logs", 3, ["eggnog_mapper"], True)
        assert "--eggnog-sensitive" not in plain and asked[-1] == "--eggnog-sensitive" and asked[:-1] == plain

    def test_snakemake_reads_the_switch_and_refuses_it_without_the_annotator(self):
        from test_annotation_runner import _parse_common, _WorkflowError

        assert _parse_common({})["_eggnog_sensitive"]() is False
        assert _parse_common({"bgc_annotate": {"eggnog_mapper": {"sensitive": False}}})["_eggnog_sensitive"]() is False
        for on in (True, "true", "Yes", "on", "1"):
            namespace = _parse_common({"bgc_annotate": {"eggnog_mapper": {"sensitive": on}}})
            assert namespace["_eggnog_sensitive"]() is True, on
            namespace["_check_bgc_annotate"]()  # eggnog_mapper is a default annotator
        with pytest.raises(_WorkflowError, match="eggnog_mapper.sensitive.*does not list eggnog_mapper"):
            _parse_common({"tools": {"bgc_annotate": ["context_ingest"]}, "bgc_annotate": {"eggnog_mapper": {"sensitive": True}}})["_check_bgc_annotate"]()

    def test_the_strategy_and_the_rule_script_pass_the_flag_only_when_set(self, tmp_path, monkeypatch):
        sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
        try:
            from strategies.annotation_strategies import EnsembleAnnotationStrategy
        finally:
            sys.path.pop(0)
        seen: list[list[str]] = []
        monkeypatch.setattr("strategies.annotation_strategies.run_step_command", lambda cmd, **kwargs: seen.append(list(cmd)))
        out = tmp_path / "s" / "bgc_annotate.json"
        EnsembleAnnotationStrategy().annotate(tmp_path / "c.json", out, ["eggnog_mapper"], config={"timeout_min": 5})
        EnsembleAnnotationStrategy().annotate(tmp_path / "c.json", out, ["eggnog_mapper"], config={"timeout_min": 5, "eggnog_sensitive": True})
        assert "--eggnog-sensitive" not in seen[0] and seen[1][-1] == "--eggnog-sensitive" and seen[1][:-1] == seen[0]
        rule = (REPO_ROOT / "workflow" / "rules" / "bgc_annotate.smk").read_text(encoding="utf-8")
        assert "eggnog_sensitive=lambda wildcards: _eggnog_sensitive()," in rule
        script = (REPO_ROOT / "workflow" / "scripts" / "run_bgc_annotate.py").read_text(encoding="utf-8")
        assert 'eggnog_sensitive=bool(_param(params, "eggnog_sensitive", False))' in script and '"--eggnog-sensitive"' in script

    def test_the_shipped_config_names_the_switch_off(self):
        import yaml as _yaml

        for path in ("config/config.yaml",):
            config = _yaml.safe_load((REPO_ROOT / path).read_text(encoding="utf-8"))
            assert config["bgc_annotate"]["eggnog_mapper"] == {"sensitive": False}


def _raw_of(sample: Path) -> dict[str, bytes]:
    raw = sample / step_reports.BGC_ANNOTATE_RAW_DIR / ANNOTATOR
    return {path.relative_to(raw).as_posix(): path.read_bytes() for path in sorted(raw.rglob("*")) if path.is_file()}


def _evidence(sample: Path) -> Path:
    return sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)


def _context(root: Path) -> AnnotatorContext:
    return AnnotatorContext(sample_id=SAMPLE, sample_dir=root, consolidated_report=root / "report.json", cpus=1, limit=fresh_limit(), log=lambda line: None)


class TestTheReadingKey:
    """T478: the rows are made from eggNOG-mapper's kept files alone, so a change of how they are read (this module's rows
    version, the vocabulary) re-reads each cached chunk's files (the runner's reading key, T333) and runs eggNOG-mapper on
    nothing: its DIAMOND search of the 23 GB eggNOG database takes about 40 minutes for the 1,065 BGC proteins of Af293."""

    def test_the_reading_is_in_the_reading_key_and_not_in_the_cache_key(self, fixture_run, tmp_path):
        description = EggnogMapper().describe(_context(tmp_path))
        assert description.reading_parameters == annotator.reading_parameters() == {"rows_version": annotator.ROWS_VERSION, "vocabulary_version": vocabulary().version}
        assert annotator.ROWS_VERSION == "5"
        assert not set(description.reading_parameters) & set(description.parameters)  # a value is in one of the two
        assert "rows_version" not in description.parameters

    def test_a_change_of_the_reading_re_reads_the_kept_files_and_runs_no_eggnog_mapper(self, annotated, fixture_run, monkeypatch):
        sample, first = annotated
        before, raw = _evidence(sample).read_bytes(), _raw_of(sample)
        assert fixture_run.calls == [13] and sorted(raw) == [f"{next(iter(raw)).split('/')[0]}/{name}" for name in ("emapper.emapper.annotations", "emapper.emapper.dropped", "emapper.emapper.seed_orthologs")]
        monkeypatch.setattr(annotator, "ROWS_VERSION", annotator.ROWS_VERSION + "+")
        report = _run(sample)
        assert fixture_run.calls == [13]  # eggNOG-mapper did not run again
        cache, was = report.metadata["cache"][ANNOTATOR], first.metadata["cache"][ANNOTATOR]
        assert (cache["chunks_run"], cache["chunks_reused"], cache["chunks_reread"], cache["proteins_reread"]) == (0, 0, 1, 13)
        assert cache["cache_key"] == was["cache_key"] and cache["reading_key"] != was["reading_key"]
        assert _evidence(sample).read_bytes() == before and _raw_of(sample) == raw  # the tool's files stay as it wrote them
        again = _run(sample).metadata["cache"][ANNOTATOR]
        assert (again["chunks_reused"], again["chunks_reread"], again["chunks_run"]) == (1, 0, 0) and fixture_run.calls == [13]
        # the summary still counts the seeds and dropped proteins, from the kept files
        assert report.metadata["annotator_summaries"][ANNOTATOR]["genes_with_seed_ortholog"] == 12

    def test_a_cache_written_before_t478_is_re_read_and_relabels_the_s_rows(self, tmp_path, fixture_run, monkeypatch):
        """The cache of an earlier run (one key, ``rows_version`` 2 in the parameters, eggNOG 7's ``S`` labelled "Function
        unknown") is this tool run's: its kept files are read again, eggNOG-mapper does not run, and the rows are those of a
        fresh run. This is what an Af293 tree written before T478 pays: a read of its files, not 40 minutes of DIAMOND."""
        sample = _tree(tmp_path / "old")
        original = EggnogMapper.describe

        def before_t478(self, context):
            described = original(self, context)
            return replace(described, parameters={**described.parameters, "rows_version": "2"}, reading_parameters={})

        with pytest.MonkeyPatch.context() as old:
            old.setattr(EggnogMapper, "describe", before_t478)
            old.setattr(annotator, "NO_COG_VALUE", "not S")  # the rows of an eggNOG 7 `S` as T271 and T395 wrote them
            first = _run(sample)
        assert "reading_key" not in first.metadata["cache"][ANNOTATOR] and fixture_run.calls == [13]
        (gliz,) = _rows(sample, GLIZ, "cog_category")
        assert (gliz["feature_label"], "cog_assigned" in gliz["qualifiers"]) == ("Function unknown", False)
        report = _run(sample)
        cache = report.metadata["cache"][ANNOTATOR]
        assert fixture_run.calls == [13]  # no eggNOG-mapper: an existing tree pays a read of its files
        assert (cache["chunks_run"], cache["chunks_reused"], cache["chunks_reread"], cache["proteins_reread"]) == (0, 0, 1, 13)
        assert cache["cache_key"] != first.metadata["cache"][ANNOTATOR]["cache_key"] and cache["reading_key"]
        fresh = _tree(tmp_path / "fresh")
        _run(fresh)
        assert _evidence(sample).read_bytes() == _evidence(fresh).read_bytes()
        (gliz,) = _rows(sample, GLIZ, "cog_category")
        assert (gliz["feature_label"], gliz["qualifiers"]["cog_assigned"]) == ("no COG assigned (eggNOG 7 'S')", False)

    def test_a_chunk_whose_files_are_gone_runs_again(self, annotated, fixture_run, monkeypatch):
        sample, _ = annotated
        raw = sample / step_reports.BGC_ANNOTATE_RAW_DIR / ANNOTATOR
        for chunk in raw.iterdir():
            shutil.rmtree(chunk)
        monkeypatch.setattr(annotator, "ROWS_VERSION", annotator.ROWS_VERSION + "+")
        report = _run(sample)
        cache = report.metadata["cache"][ANNOTATOR]
        assert fixture_run.calls == [13, 13] and (cache["chunks_run"], cache["chunks_reread"]) == (1, 0)

    def test_read_run_reads_what_a_run_left_and_names_a_missing_table(self, tmp_path):
        for suffix in (eg.ANNOTATIONS_SUFFIX, eg.SEED_ORTHOLOGS_SUFFIX, eg.DROPPED_SUFFIX):
            (tmp_path / f"{eg.OUTPUT_PREFIX}{suffix}").write_text((FIXTURE / f"{eg.OUTPUT_PREFIX}{suffix}").read_text(encoding="utf-8"), encoding="utf-8")
        run = eg.read_run(tmp_path, 4)
        assert (len(run.annotations), len(run.seeds), run.dropped and len(run.dropped)) == (11, 12, 1) and run.command == eg.display_command(4)
        (tmp_path / f"{eg.OUTPUT_PREFIX}{eg.ANNOTATIONS_SUFFIX}").unlink()
        with pytest.raises(eg.EggnogError, match="wrote no emapper.emapper.annotations"):
            eg.read_run(tmp_path, 1)


def test_funsuite_eggnog_writes_its_table_and_record(tmp_path, fixture_run):
    query = tmp_path / "q.faa"
    query.write_text("".join(f">{sequence_key(seq)} {tag}\n{seq}\n" for tag, seq in _proteins().items()), encoding="utf-8")
    from funsuite_bgc_np.bgc_annotate.refhits import read_query_fasta

    proteins, skipped = read_query_fasta(query)
    record = run_eggnog(proteins, tmp_path / "out", 2, fresh_limit())
    assert (record["queries"], record["queries_with_seed_ortholog"], record["queries_annotated"]) == (13, 12, 11)
    assert record["queries_dropped"] == {"no_donor_orthologs": 1} and record["method"] == "upstream:eggnog-mapper@3.0.0-beta6"
    assert record["database_release"] == "7.0.0" and record["diamond_version"] == eg.DIAMOND_VERSION
    rows = list(csv.DictReader((tmp_path / "out" / annotator.STANDALONE_TABLE).open(), delimiter="\t"))
    assert len(rows) == 13 and list(rows[0]) == list(annotator.STANDALONE_COLUMNS)
    glip = next(r for r in rows if r["query"] == _key(GLIP))
    assert glip["kegg_ko"] == "K22118" and glip["cog_category"] == "Q" and "GO:2001310" in glip["go_terms"].split(";")
    assert glip["narrowest_og"] == "Condensation@131567|CV-10" and glip["preferred_name"] == "gliP"
    assert next(r for r in rows if r["query"] == _key(DROPPED))["dropped"] == "no_donor_orthologs"
    assert sorted(p.name for p in (tmp_path / "out" / "raw").iterdir()) == ["emapper.emapper.annotations", "emapper.emapper.dropped", "emapper.emapper.seed_orthologs"]
    assert json.loads((tmp_path / "out" / annotator.STANDALONE_RECORD).read_text()) == record


def test_funsuite_eggnog_on_a_sample_names_the_locus_tags_and_bgcs(tmp_path, fixture_run, capsys):
    from funsuite_bgc_np.cli import main

    sample = _tree(tmp_path)
    monkeypatch_ready = pytest.MonkeyPatch()
    monkeypatch_ready.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *args, **kwargs: None)
    try:
        assert main(["eggnog", str(sample), "--cpus", "2", "--log-dir", str(tmp_path / "logs")]) in (0, None)
    finally:
        monkeypatch_ready.undo()
    rows = list(csv.DictReader((sample / eg.EGGNOG_DIR / annotator.STANDALONE_TABLE).open(), delimiter="\t"))
    gliz = next(r for r in rows if r["query"] == _key(GLIZ))
    assert gliz["locus_tags"] == GLIZ and gliz["bgc_ids"] == "BGC_007_NC_007199.1"
    assert "11 of 13 protein(s) annotated" in capsys.readouterr().out


# --------------------------------------------------------------------------------------------------------------------
# The standalone command and the adapter


@pytest.mark.parametrize(
    "argv, says",
    [
        (["eggnog"], "one of the two"),
        (["eggnog", "results/S", "--fasta", "x.faa"], "one of the two"),
        (["eggnog", "--fasta", "x.faa"], "--fasta needs --output"),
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
    monkeypatch.setenv("FUNSUITE_EGGNOG_DIR", str(tmp_path / "no-data"))
    with pytest.raises(RuntimeError, match="Tool 'eggnog' failed pre-flight verification") as stop:
        main(["eggnog", str(sample), "--log-dir", str(tmp_path / "logs")])
    assert "funsuite setup --tools eggnog" in str(stop.value)
    assert not (sample / eg.EGGNOG_DIR).exists()


def test_the_adapter_runs_the_command(tmp_path, monkeypatch):
    sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
    try:
        from factory import ToolAdapterFactory
    finally:
        sys.path.remove(str(REPO_ROOT / "workflow" / "scripts"))
    adapter = ToolAdapterFactory.get_adapter("eggnog", timeout_min=30)
    seen: list[list[str]] = []
    monkeypatch.setattr(adapter, "_execute_command", lambda cmd, log_file=None: seen.append(cmd))
    assert adapter.run(tmp_path / "S1", tmp_path / "out", threads=3).name == "eggnog.json"
    assert adapter.run(tmp_path / "p.faa", tmp_path / "out", threads=3)
    assert seen[0][:3] == ["funsuite", "eggnog", str(tmp_path / "S1")]
    assert seen[1][:4] == ["funsuite", "eggnog", "--fasta", str(tmp_path / "p.faa")]
    assert seen[1][seen[1].index("--output") + 1] == str(tmp_path / "out")
    assert seen[1][seen[1].index("--cpus") + 1] == "3" and seen[1][seen[1].index("--timeout-min") + 1] == "30"


# --------------------------------------------------------------------------------------------------------------------
# Integration: the real eggNOG-mapper (FUNSUITE_EGGNOG_ENV and the data of `funsuite setup --tools eggnog`)


def _real_or_skip() -> None:
    problem = eg.env_problem() or next(iter(eg.asset_problems()), None)
    if problem:
        pytest.skip(f"eggNOG-mapper or the eggNOG 7 data is not installed: {problem}")


@pytest.mark.integration
def test_every_option_is_a_flag_of_the_installed_emapper():
    """Each flag FunSuite passes is one the pinned ``emapper.py`` argument parser declares (its ``--help``)."""
    if eg.env_problem():
        pytest.skip(f"eggNOG-mapper is not installed: {eg.env_problem()}")
    bin_dir = eg.eggnog_env_bin()
    assert bin_dir is not None
    result = eg.run_process(
        [str(bin_dir / "python"), str(bin_dir / "emapper.py"), "--help"],
        limit=TimeLimit.fixed("emapper.py --help", 300, "test"),
        capture_output=True,
        text=True,
        env=eg.run_environment(bin_dir),
    )
    assert result.returncode == 0
    flags = {word for word in eg.emapper_command("p", "e", "q", "o", "t", "d", 1) if word.startswith("-")}
    declared = [flag for flag in flags if re.search(rf"(?m)(?:^\s+|, ){re.escape(flag)}[ ,\n]", result.stdout)]
    assert flags and sorted(declared) == sorted(flags), sorted(set(flags) - set(declared))
    assert eg.emapper_version(bin_dir / "python", bin_dir, TimeLimit.fixed("version", 300, "test")) == (
        eg.EMAPPER_VERSION,
        eg.EGGNOG_DB_VERSION,
    )


@pytest.mark.integration
def test_the_installed_data_answers_like_the_fixture(tmp_path):
    """eggNOG-mapper on the fixture's proteins against the installed eggNOG 7 data gives the fixture's annotations and
    seed orthologs, row for row (minutes: one search of the 23 GB DIAMOND database)."""
    _real_or_skip()
    proteins = [(sequence_key(seq), seq) for seq in _proteins().values()]
    run = eg.run_emapper(proteins, tmp_path / "run", 4, TimeLimit.fixed("eggnog", 3600, "test"))
    fixture = eg.read_annotations(FIXTURE / f"{eg.OUTPUT_PREFIX}{eg.ANNOTATIONS_SUFFIX}")
    assert {q: dict(a.values) for q, a in run.annotations.items()} == {q: dict(a.values) for q, a in fixture.items()}
    assert run.seeds == eg.read_seed_orthologs(FIXTURE / f"{eg.OUTPUT_PREFIX}{eg.SEED_ORTHOLOGS_SUFFIX}")
