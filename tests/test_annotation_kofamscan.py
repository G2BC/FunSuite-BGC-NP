"""BGC Annotate: KEGG orthologs under KO-specific adaptive thresholds with KofamScan (T492; ``docs/bgc_annotate.md`` §3,
§4.1, §5, §7, §8, §9 and §27).

``funsuite setup --tools kofamscan`` (:mod:`funsuite_bgc_np.kofamscan`) creates the helper env ``funsuite-kofamscan``
(bioconda's ``kofamscan`` 1.3.0, HMMER 3.4, Ruby 3.4.8, GNU parallel) and installs the two files of one dated KOfam release
(the profile HMMs and ``ko_list``), each checked against its pinned size and sha256; the annotator ``kofamscan``
(:mod:`funsuite_bgc_np.bgc_annotate.kofamscan`) runs ``exec_annotation -f detail-tsv`` on every protein of the consolidated BGCs
and writes a ``kegg_ko`` row (E3) for each hit KofamScan marks assigned (its score reaches the KO's own threshold) and a
``kegg_ko_candidate`` row (E4, informs no level) for every other hit.

These tests read real KofamScan output (``tests/fixtures/annotation/kofamscan/``, README there): ``exec_annotation`` 1.3.0's own
detail table for four A. fumigatus Af293 proteins against a tiny KOfam-format database of synthetic profile HMMs (built with the
real ``hmmbuild``; the KO names are not KEGG's), so the files hold no KEGG data. The unit tier runs no KofamScan: the run is a
stand-in that writes the fixture's real table (``FixtureRun``); the integration test at the end runs the real one.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import os
import shutil
import tarfile
import time
from pathlib import Path
from typing import Any

import pytest
import yaml
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import kofamscan as kf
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
from funsuite_bgc_np.bgc_annotate import kofamscan as annotator
from funsuite_bgc_np.bgc_annotate.annotator import AnnotatorContext, ProteinInput
from funsuite_bgc_np.bgc_annotate.kofamscan import ANNOTATOR, Kofamscan, run_kofamscan
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.reporting import TimeLimit

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "kofamscan"
SAMPLE = "NC_007199.1"


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


#: The four proteins of the fixture and what the tiny database says of each (README.md there).
GH75, GH3, CBM50, NO_HIT = "AFUA_6G00500", "AFUA_6G03570", "AFUA_6G09790", "AFUA_6G00380"
BGCS: dict[str, list[str]] = {"BGC_001_NC_007199.1": [NO_HIT, GH75], "BGC_003_NC_007199.1": [GH3], "BGC_007_NC_007199.1": [CBM50]}


def _proteins() -> dict[str, str]:
    return {r.id: str(r.seq) for r in SeqIO.parse(str(FIXTURE / "proteins.faa"), "fasta")}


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


def _fixture_table(keys: set[str]) -> str:
    """The fixture's real detail table, its proteins named by sequence key as the annotator names them, cut to ``keys``."""
    out = []
    for line in (FIXTURE / "expected_detail.tsv").read_text(encoding="utf-8").splitlines(keepends=True):
        if line.startswith("#"):
            out.append(line)
            continue
        mark, tag, rest = line.split("\t", 2)
        if _key(tag) in keys:
            out.append(f"{mark}\t{_key(tag)}\t{rest}")
    return "".join(out)


class FixtureRun:
    """A stand-in for ``exec_annotation``: it writes the fixture's real detail table, cut to the proteins asked, into the
    chunk's directory as the real run does, reads it back with the real reader and counts its calls."""

    calls: list[int] = []

    def __call__(self, proteins, workdir: Path, cpus: int, limit, root: Path | None = None) -> kf.KofamRun:
        keys = {name for name, _ in proteins}
        if workdir.exists():
            shutil.rmtree(workdir)
        workdir.mkdir(parents=True)
        (workdir / kf.DETAIL_FILE).write_text(_fixture_table(keys), encoding="utf-8")
        type(self).calls.append(len(keys))
        return kf.KofamRun(hits=kf.read_detail(workdir / kf.DETAIL_FILE).copy(), command=kf.display_command(cpus))


@pytest.fixture
def fixture_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> type[FixtureRun]:
    """The annotator and ``funsuite kofamscan`` with the stand-in run, the fixture's ``ko_list`` and the versions the real env
    states."""
    FixtureRun.calls = []
    bin_dir = tmp_path / "env" / "bin"
    bin_dir.mkdir(parents=True)
    root = tmp_path / "kofamscan"
    root.mkdir()
    shutil.copy(FIXTURE / "ko_list", root / kf.KO_LIST)
    monkeypatch.setattr(kf, "run_exec_annotation", FixtureRun())
    monkeypatch.setattr(kf, "env_problem", lambda: None)
    monkeypatch.setattr(kf, "kofamscan_env_bin", lambda: bin_dir)
    monkeypatch.setattr(kf, "kofamscan_root", lambda: root)
    monkeypatch.setattr(kf, "asset_problems", lambda root=None: [])
    monkeypatch.setattr(kf, "kofamscan_version", lambda bin_dir, limit: kf.KOFAMSCAN_VERSION)
    monkeypatch.setattr(kf, "hmmer_version", lambda bin_dir, limit: kf.HMMER_VERSION)
    return FixtureRun


def _run(sample: Path, cpus: int = 2) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [Kofamscan()], cpus=cpus)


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
    def test_the_release_is_the_newest_tag_and_the_env_pins_what_it_runs_on(self):
        assert (kf.KOFAMSCAN_VERSION, kf.KOFAMSCAN_TAG) == ("1.3.0", "v1.3.0")
        assert kf.KOFAMSCAN_COMMIT == "62cee3943aa28b96f498150f5e0bb2d7c498e648"
        assert (kf.HMMER_VERSION, kf.RUBY_VERSION, kf.PARALLEL_VERSION) == ("3.4", "3.4.8", "20260922")
        env = yaml.safe_load((REPO_ROOT / kf.KOFAMSCAN_ENV_FILE).read_text(encoding="utf-8"))
        assert env["name"] == kf.KOFAMSCAN_ENV_NAME and env["channels"] == ["conda-forge", "bioconda"]
        assert set(env["dependencies"]) == {
            f"kofamscan={kf.KOFAMSCAN_VERSION}",
            f"hmmer={kf.HMMER_VERSION}",
            f"ruby={kf.RUBY_VERSION}",
            f"parallel={kf.PARALLEL_VERSION}",
        }
        assert not (REPO_ROOT / "workflow" / "envs" / "kofamscan.post-deploy.sh").exists()

    def test_the_kofam_release_is_a_dated_archive_directory_and_both_files_are_pinned(self):
        # the top-level files of /ftp/db/kofam/ are replaced every month; an archive directory is not
        assert kf.DATABASE_RELEASE == "2026-09-01"
        assert kf.DATABASE_URL == "https://www.genome.jp/ftp/db/kofam/archives/2026-09-01"
        assert list(kf.ARCHIVES) == ["profiles.tar.gz", "ko_list.gz"]
        for name, (size, digest) in kf.ARCHIVES.items():
            assert size > 0 and len(digest) == 64 and int(digest, 16) > 0, name
        assert 1.5e9 < kf.ARCHIVES["profiles.tar.gz"][0] < 1.6e9  # "1.5 GB"
        assert len(kf.KO_LIST_SHA256) == 64 and kf.KO_LIST_SIZE > 2e6
        assert kf.PROFILE_COUNT > 25_000 and len(kf.PROFILES_LISTING_SHA256) == 64

    def test_the_options_are_kofamscans_defaults_written_out(self):
        assert "kofamscan" in FIXED_SECTIONS
        assert TOOL_DEFAULTS["kofamscan"] == {
            "format": "detail-tsv",
            "profiles": "all",
            "e_value": None,
            "threshold_scale": None,
            "hmmsearch_score_threshold": 0,
            "report_unannotated": False,
        }
        command = kf.exec_command("exec_annotation", "q.faa", "out.tsv", "/kofam", "/tmp/run", 0)
        assert command == [
            "exec_annotation", "-f", "detail-tsv", "-o", "out.tsv", "-p", "/kofam/profiles", "-k", "/kofam/ko_list",
            "--cpu", "1", "--tmp-dir", "/tmp/run", "q.faa",
        ]
        assert not {"-E", "-T", "-r", "--create-alignment"} & set(command)  # no cut-off, no scale: KofamScan's own threshold decides
        assert kf.display_command(4)[kf.display_command(4).index("-p") + 1] == "<kofamscan>/profiles"
        assert TOOL_TIMEOUTS_MIN["kofamscan"] == 1440

    def test_a_run_drops_pythonpath_and_puts_the_env_first(self, tmp_path):
        env = kf.run_environment(tmp_path / "bin", {"PATH": "/usr/bin", "PYTHONPATH": "/p", "PYTHONHOME": "/h"})
        assert env["PATH"].split(os.pathsep)[0] == str(tmp_path / "bin") and "PYTHONPATH" not in env and "PYTHONHOME" not in env

    def test_the_licence_notice_says_what_kegg_requires(self):
        assert "MIT" in kf.LICENCE_NOTICE and "Kanehisa Laboratories" in kf.LICENCE_NOTICE
        assert "commercial users must obtain authorization from KEGG" in kf.LICENCE_NOTICE and "never redistributes" in kf.LICENCE_NOTICE


# --------------------------------------------------------------------------------------------------------------------
# Setup and the pre-flight


class _Response:
    """A stand-in for the object ``urlopen`` returns: a body, a status and the context-manager protocol."""

    def __init__(self, body: bytes, status: int = 200) -> None:
        self._body, self.status = io.BytesIO(body), status

    def read(self, size: int = -1) -> bytes:
        return self._body.read(size)

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc: object) -> None:
        return None


def _tar_gz(members: dict[str, bytes], *, extra: list[tarfile.TarInfo] | None = None) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for info in extra or []:
            tar.addfile(info)
    return buffer.getvalue()


@pytest.fixture
def mirror(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A small KOfam release (two profiles and a ko_list), the pins that name it and an opener that serves it."""
    profiles = {"profiles/K99901.hmm": b"HMMER3/f profile one\n", "profiles/K99902.hmm": b"HMMER3/f profile two\n", "profiles/eukaryote.hal": b"K99901.hmm\n"}
    archive = _tar_gz(profiles)
    ko_list_text = (FIXTURE / "ko_list").read_bytes()
    ko_list_gz = gzip.compress(ko_list_text)
    served = {"profiles.tar.gz": archive, "ko_list.gz": ko_list_gz}
    root = tmp_path / "kofamscan"
    monkeypatch.setenv("FUNSUITE_KOFAMSCAN_DIR", str(root))
    monkeypatch.setattr(kf, "ARCHIVES", {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in served.items()})
    monkeypatch.setattr(kf, "KO_LIST_SIZE", len(ko_list_text))
    monkeypatch.setattr(kf, "KO_LIST_SHA256", hashlib.sha256(ko_list_text).hexdigest())
    names_and_sizes = "\n".join(sorted(f"{Path(n).name}\t{len(d)}" for n, d in profiles.items()))
    monkeypatch.setattr(kf, "PROFILE_COUNT", 2)
    monkeypatch.setattr(kf, "PROFILES_LISTING_SHA256", hashlib.sha256(names_and_sizes.encode()).hexdigest())
    requests: list[tuple[str, str | None]] = []

    def opener(request, timeout=None):
        name = request.full_url.rsplit("/", 1)[1]
        assert request.full_url == f"{kf.DATABASE_URL}/{name}"
        requests.append((name, request.get_header("Range")))
        body = served[name]
        if request.get_header("Range"):
            return _Response(body[int(request.get_header("Range")[len("bytes=") :].rstrip("-")) :], status=206)
        return _Response(body)

    return {"root": root, "served": served, "requests": requests, "opener": opener, "profiles": profiles}


@pytest.fixture
def fake_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A helper env whose bin/ holds the four programs, each answering its version as the real one does."""
    bin_dir = tmp_path / "funsuite-kofamscan" / "bin"
    bin_dir.mkdir(parents=True)
    answers = {
        "exec_annotation": f"echo 'exec_annotation {kf.KOFAMSCAN_VERSION}'",
        "hmmsearch": f"echo '# hmmsearch :: search profile(s) against a sequence database'; echo '# HMMER {kf.HMMER_VERSION} (Aug 2023); http://hmmer.org/'",
        "ruby": f"echo 'ruby {kf.RUBY_VERSION} (2025-12-17 revision 995b59f666) +PRISM [arm64-darwin20]'",
        "parallel": f"echo 'GNU parallel {kf.PARALLEL_VERSION}'",
    }
    for name, line in answers.items():
        (bin_dir / name).write_text(f"#!/bin/sh\n{line}\n", encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    monkeypatch.setenv(kf.KOFAMSCAN_ENV_VAR, str(bin_dir.parent))
    return bin_dir


class TestSetup:
    def test_without_the_env_or_the_files_the_preflight_names_setup(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_KOFAMSCAN_DIR", str(tmp_path / "kofamscan"))
        health = kf.check_kofamscan_health()
        assert health["ready"] is False and health["assets"] == {"kofam_profiles": False}
        text = " ".join(health["errors"])
        assert "funsuite_kofamscan_manifest.json missing" in text and "funsuite setup --tools kofamscan" in text
        assert "FUNSUITE_KOFAMSCAN_DIR names this directory" in text  # a wrong override is named, never worked around
        assert "KofamScan helper environment not configured" in text and "FUNSUITE_KOFAMSCAN_ENV" in text

    def test_setup_downloads_checks_unpacks_and_writes_the_manifest_last(self, mirror, fake_env, capsys):
        root = mirror["root"]
        assert kf.bootstrap_kofamscan(opener=mirror["opener"]) == root
        assert sorted(name for name, _ in mirror["requests"]) == ["ko_list.gz", "profiles.tar.gz"]
        assert all(range_ is None for _, range_ in mirror["requests"])
        assert (root / kf.KO_LIST).read_bytes() == (FIXTURE / "ko_list").read_bytes()
        assert sorted(p.name for p in (root / kf.PROFILES_DIR).iterdir()) == ["K99901.hmm", "K99902.hmm", "eukaryote.hal"]
        assert not (root / "profiles.tar.gz").exists() and not (root / "ko_list.gz").exists()  # the archives are removed
        assert not list(root.glob("*.part")) and not (root / ".profiles.part").exists()
        manifest = json.loads((root / kf.MANIFEST_FILE).read_text(encoding="utf-8"))
        assert manifest["kofamscan"] == "1.3.0" and manifest["database_release"] == "2026-09-01"
        assert manifest["profiles"]["hmm_files"] == 2 and manifest["ko_list"]["sha256"] == kf.KO_LIST_SHA256
        out = capsys.readouterr().out
        assert "commercial users must obtain authorization from KEGG" in out  # said before the download
        health = kf.check_kofamscan_health()
        assert health["ready"] is True, health["errors"]
        assert health["versions"] == {"KofamScan": "1.3.0", "HMMER": "3.4", "Ruby": "3.4.8", "GNU parallel": "20260922"}
        # complete: a second setup downloads nothing
        before = len(mirror["requests"])
        assert kf.bootstrap_kofamscan(opener=mirror["opener"]) == root and len(mirror["requests"]) == before

    def test_an_archive_that_is_already_there_and_matches_its_pin_is_not_downloaded_again(self, mirror, fake_env):
        root = mirror["root"]
        root.mkdir(parents=True)
        (root / "profiles.tar.gz").write_bytes(mirror["served"]["profiles.tar.gz"])
        kf.bootstrap_kofamscan(opener=mirror["opener"])
        assert [name for name, _ in mirror["requests"]] == ["ko_list.gz"]

    def test_a_partial_download_is_resumed_with_a_range_request(self, mirror, fake_env):
        root = mirror["root"]
        root.mkdir(parents=True)
        body = mirror["served"]["profiles.tar.gz"]
        (root / "profiles.tar.gz.part").write_bytes(body[:25])
        kf.bootstrap_kofamscan(opener=mirror["opener"])
        assert ("profiles.tar.gz", "bytes=25-") in mirror["requests"]
        assert (root / kf.PROFILES_DIR / "K99901.hmm").is_file()

    def test_a_server_that_ignores_the_range_header_starts_again(self, mirror, fake_env):
        root = mirror["root"]
        root.mkdir(parents=True)
        body = mirror["served"]["profiles.tar.gz"]
        (root / "profiles.tar.gz.part").write_bytes(b"x" * 10)

        def deaf(request, timeout=None):
            mirror["requests"].append((request.full_url.rsplit("/", 1)[1], request.get_header("Range")))
            return _Response(mirror["served"][request.full_url.rsplit("/", 1)[1]])

        kf.bootstrap_kofamscan(opener=deaf)
        assert (root / kf.PROFILES_DIR / "K99902.hmm").read_bytes() == mirror["profiles"]["profiles/K99902.hmm"]
        assert body  # the archive that was served whole replaced the ten stray bytes

    def test_a_download_that_is_not_the_pinned_file_is_deleted_and_nothing_is_installed(self, mirror, fake_env):
        root = mirror["root"]
        good = mirror["opener"]

        def tampered(request, timeout=None):
            response = good(request, timeout)
            if request.full_url.endswith("ko_list.gz"):
                data = bytearray(response.read())
                data[-1] ^= 1
                return _Response(bytes(data))
            return response

        with pytest.raises(kf.KofamscanError, match=r"ko_list.gz has (sha256 [0-9a-f]+, not the pinned|\d+ bytes)"):
            kf.bootstrap_kofamscan(opener=tampered)
        assert not (root / "ko_list.gz").exists() and not (root / "ko_list.gz.part").exists()
        assert not (root / kf.MANIFEST_FILE).exists() and not (root / kf.KO_LIST).exists()
        # the message gives the manual route
        with pytest.raises(kf.KofamscanError, match="by hand to .*ko_list.gz and rerun 'funsuite setup --tools kofamscan'"):
            kf.bootstrap_kofamscan(opener=tampered)

    def test_a_failed_connection_keeps_the_partial_file_for_the_next_setup(self, mirror, fake_env):
        def broken(request, timeout=None):
            raise OSError("connection reset")

        with pytest.raises(kf.KofamscanError, match="Failed to download .*: connection reset"):
            kf.bootstrap_kofamscan(opener=broken)
        assert not (mirror["root"] / kf.MANIFEST_FILE).exists()

    @pytest.mark.parametrize(
        "bad",
        [
            tarfile.TarInfo("../escape.hmm"),
            tarfile.TarInfo("/etc/passwd"),
            tarfile.TarInfo("other/K1.hmm"),
        ],
    )
    def test_an_archive_with_a_member_outside_profiles_is_refused(self, tmp_path, bad):
        bad.size = 1
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            tar.addfile(bad, io.BytesIO(b"x"))
        archive = tmp_path / "p.tar.gz"
        archive.write_bytes(buffer.getvalue())
        with pytest.raises(kf.KofamscanError, match="which is not under profiles/"):
            kf.unpack_profiles(archive, tmp_path)
        assert not (tmp_path / "profiles").exists() and not (tmp_path / ".profiles.part").exists()

    def test_an_archive_with_a_link_is_refused(self, tmp_path):
        link = tarfile.TarInfo("profiles/K1.hmm")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            tar.addfile(link)
        archive = tmp_path / "p.tar.gz"
        archive.write_bytes(buffer.getvalue())
        with pytest.raises(kf.KofamscanError, match="not a regular file"):
            kf.unpack_profiles(archive, tmp_path)

    def test_the_preflight_refuses_another_release_a_changed_ko_list_or_a_changed_profile(self, mirror, fake_env):
        root = mirror["root"]
        kf.bootstrap_kofamscan(opener=mirror["opener"])
        assert kf.asset_problems(root) == []
        manifest = json.loads((root / kf.MANIFEST_FILE).read_text(encoding="utf-8"))
        (root / kf.MANIFEST_FILE).write_text(json.dumps({**manifest, "database_release": "2026-10-01"}), encoding="utf-8")
        assert "another database release" in kf.asset_problems(root)[0]
        (root / kf.MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")
        (root / kf.PROFILES_DIR / "K99901.hmm").write_bytes(b"changed")
        assert "names and sizes differ" in kf.asset_problems(root)[0]
        (root / kf.PROFILES_DIR / "K99901.hmm").write_bytes(mirror["profiles"]["profiles/K99901.hmm"])
        (root / kf.KO_LIST).write_bytes(b"changed")
        assert "is not the pinned ko_list" in kf.asset_problems(root)[0]
        (root / kf.KO_LIST).unlink()
        assert "ko_list is missing" in kf.asset_problems(root)[0]

    def test_the_preflight_refuses_another_version_of_any_program(self, tmp_path, monkeypatch, fake_env):
        monkeypatch.setenv("FUNSUITE_KOFAMSCAN_DIR", str(tmp_path / "kofamscan"))
        (fake_env / "hmmsearch").write_text("#!/bin/sh\necho '# HMMER 3.3.2 (Nov 2020)'\n", encoding="utf-8")
        (fake_env / "ruby").write_text("#!/bin/sh\necho 'ruby 4.0.9 (2026-01-01)'\n", encoding="utf-8")
        text = " ".join(kf.check_kofamscan_health()["errors"])
        assert "HMMER 3.3.2" in text and "3.4 is pinned" in text and "Ruby 4.0.9" in text and "3.4.8 is pinned" in text
        (fake_env / "parallel").unlink()
        assert "'parallel' not found" in " ".join(kf.check_kofamscan_health()["errors"])

    def test_the_setup_step_and_the_wiring(self):
        from funsuite_bgc_np.setup_envs import TOOL_ENVS
        from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL

        assert "kofamscan" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["kofamscan"].helpers == ("kofamscan",)
        assert TOOL_ENVS["kofamscan"].variable == kf.KOFAMSCAN_ENV_VAR and TOOL_ENVS["kofamscan"].carries_funsuite is False
        assert TOOL_ENVS["kofamscan"].rosetta is False and TOOL_ENVS["kofamscan"].post_deploy is None
        assert ANNOTATORS[ANNOTATOR] is Kofamscan and ANNOTATOR in default_annotator_names()
        names = default_annotator_names()
        assert names.index("eggnog_mapper") < names.index(ANNOTATOR) < names.index("dbcan")  # the vocabulary's order
        assert Kofamscan.reads_bgc_mining_tools == () and Kofamscan.reads_runs == () and Kofamscan.provides_run is None
        assert Kofamscan.reads_rows == ("eggnog_mapper",)
        assert ANNOTATOR in annotators_for_bgc_mining(["funbgcex"]) and "kofamscan" in annotator_tools(None)
        assert Kofamscan.chunk_size == 2000 and Kofamscan.cpus_per_chunk is None
        for config in ("config/config.yaml", ".tests/integration/config/config.yaml"):
            assert '    - "kofamscan"' in (REPO_ROOT / config).read_text(encoding="utf-8")


# --------------------------------------------------------------------------------------------------------------------
# KofamScan's table and ko_list, and the rows


class TestTheTables:
    def test_the_detail_table_is_read_in_kofamscans_own_layout(self):
        hits = kf.read_detail(FIXTURE / "expected_detail.tsv")
        assert sorted(hits) == sorted([GH75, GH3, CBM50])
        a, b = hits[GH75]  # best score first
        assert (a.ko, a.assigned, a.threshold, a.score, a.evalue) == ("K99901", True, 300.0, 363.4, 2.4e-113)
        assert (b.ko, b.assigned, b.threshold, b.score) == ("K99904", False, 800.0, 325.7)
        (quoted,) = hits[GH3]
        assert quoted.definition == 'synthetic "quoted" family two [EC:1.1.1.1 1.1.1.2]'  # KofamScan doubles a quote
        (nothreshold,) = hits[CBM50]
        assert nothreshold.threshold is None and nothreshold.assigned is False and nothreshold.score == 430.1
        assert NO_HIT not in hits  # a protein with no hit has no line (--no-report-unannotated)

    def test_a_line_that_is_not_a_hit_is_an_error_never_a_skipped_hit(self, tmp_path):
        table = tmp_path / "t.tsv"
        table.write_text("# header\n*\tq\tK00001\t1.00\t2.0\tnot-a-number\t\"x\"\n", encoding="utf-8")
        with pytest.raises(kf.KofamscanError, match=r"t.tsv:2: not a KofamScan detail-tsv line .*not-a-number"):
            kf.read_detail(table)
        table.write_text("# header\n\nbroken line\n", encoding="utf-8")
        with pytest.raises(kf.KofamscanError, match=r"t.tsv:3: not a KofamScan detail-tsv line: 'broken line'"):
            kf.read_detail(table)
        with pytest.raises(kf.KofamscanError, match="wrote no"):
            kf.read_detail(tmp_path / "missing.tsv")

    def test_ko_list_gives_the_score_type_of_each_ko(self):
        kos = kf.read_ko_list(FIXTURE / "ko_list")
        assert {ko: (info.score_type, info.profile_type) for ko, info in kos.items()} == {
            "K99901": ("full", "all"),
            "K99902": ("domain", "all"),
            "K99903": (None, None),
            "K99904": ("full", "trim"),
        }
        assert kos["K99903"].f_measure is None and kos["K99901"].f_measure == 0.9

    def test_a_ko_list_line_of_another_width_is_refused(self, tmp_path):
        bad = tmp_path / "ko_list"
        bad.write_text("knum\tthreshold\nK00001\t1.0\tfull\n", encoding="utf-8")
        with pytest.raises(kf.KofamscanError, match=r"ko_list:2: a ko_list line has 12 columns, this has 3"):
            kf.read_ko_list(bad)
        with pytest.raises(kf.KofamscanError, match="is missing"):
            kf.read_ko_list(tmp_path / "none")

    @pytest.mark.parametrize(
        ("definition", "expected"),
        [
            ("alcohol dehydrogenase [EC:1.1.1.1]", ["1.1.1.1"]),
            ("acetyl-CoA C-acyltransferase [EC:2.3.1.16 2.3.1.9]", ["2.3.1.16", "2.3.1.9"]),
            ("synthetic family three [EC:2.4.-.-]", ["2.4.-.-"]),  # an incomplete number stays as KEGG writes it
            ("an enzyme [EC:1.1.1.1] and its partner [EC:1.1.1.1 4.2.1.3]", ["1.1.1.1", "4.2.1.3"]),  # each once, in order
            ("a protein with no number", []),
            ("", []),
        ],
    )
    def test_the_ec_numbers_of_a_definition(self, definition, expected):
        assert annotator.ec_from_definition(definition) == expected


class TestTheRows:
    def _rows(self) -> dict[str, list[dict[str, Any]]]:
        hits = kf.read_detail(FIXTURE / "expected_detail.tsv")
        run = kf.KofamRun(hits=hits, command=[])
        return annotator.rows_from_run(run, kf.read_ko_list(FIXTURE / "ko_list"), kf.KOFAMSCAN_VERSION, kf.DATABASE_RELEASE)

    def test_an_assigned_hit_is_a_kegg_ko_row_at_e3_and_the_rest_are_candidates_at_e4(self):
        rows = self._rows()
        assigned, candidate = rows[GH75]
        assert (assigned["feature_type"], assigned["feature_id"], assigned["level_hint"]) == ("kegg_ko", "K99901", "E3")
        assert (candidate["feature_type"], candidate["feature_id"], candidate["level_hint"]) == ("kegg_ko_candidate", "K99904", "E4")
        for row in (assigned, candidate):
            assert row["tool"] == "kofamscan" and row["tool_version"] == "1.3.0" and row["method"] == "upstream:kofamscan@1.3.0"
            assert (row["db_name"], row["db_version"]) == ("KOfam", "2026-09-01")
            assert row["evidence_class"] == "sequence_model_match" and row["score_kind"] == "bitscore"
            assert row.get("q_start") is None and row.get("evalue") is None  # no position in the table; HMMER's E-value is run-relative
        assert assigned["feature_label"] == "synthetic family one [EC:3.2.1.21]" and candidate["feature_label"] is None

    def test_the_qualifiers_carry_the_score_the_threshold_and_their_ratio(self):
        rows = self._rows()
        assigned, candidate = rows[GH75]
        assert assigned["qualifiers"] == {
            "assigned": True, "score_type": "full", "threshold": 300.0, "score_ratio": round(363.4 / 300.0, 4), "rank_by_score": 1,
            "ko_definition": "synthetic family one [EC:3.2.1.21]", "ec_from_definition": ["3.2.1.21"],
        }
        assert assigned["score"] == 363.4
        assert candidate["qualifiers"]["score_ratio"] == round(325.7 / 800.0, 4) == 0.4071  # under half of the threshold
        assert candidate["qualifiers"]["rank_by_score"] == 2 and candidate["qualifiers"]["assigned"] is False
        (domain,) = rows[GH3]
        assert domain["qualifiers"]["score_type"] == "domain" and domain["qualifiers"]["score_ratio"] == round(347.1 / 500.0, 4)
        assert domain["qualifiers"]["ec_from_definition"] == ["1.1.1.1", "1.1.1.2"]
        (none,) = rows[CBM50]
        assert none["qualifiers"]["threshold"] is None and none["qualifiers"]["score_ratio"] is None
        assert none["qualifiers"]["score_type"] is None and none["feature_type"] == "kegg_ko_candidate"
        assert none["qualifiers"]["ec_from_definition"] == ["2.4.-.-"]

    def test_a_ko_the_installed_ko_list_does_not_hold_is_an_error(self):
        hits = kf.read_detail(FIXTURE / "expected_detail.tsv")
        kos = kf.read_ko_list(FIXTURE / "ko_list")
        del kos["K99904"]
        with pytest.raises(kf.KofamscanError, match="K99904, which the installed ko_list does not hold"):
            annotator.rows_from_run(kf.KofamRun(hits=hits, command=[]), kos, "1.3.0", "2026-09-01")

    def test_the_contract_accepts_both_feature_types_from_this_annotator_only(self):
        vocab = vocabulary()
        assert {e.annotator for e in vocab.feature_types["kegg_ko"].emitters} == {"eggnog_mapper", "kofamscan"}
        assert [(e.annotator, e.evidence_class) for e in vocab.feature_types["kegg_ko_candidate"].emitters] == [("kofamscan", "sequence_model_match")]
        assert vocab.annotators["kofamscan"] == {"card": "T492", "default": True}
        common = dict(
            locus_tag="G1", bgc_ids=["B1"], seq_key=_key(GH75), annotator="kofamscan", tool="kofamscan", tool_version="1.3.0",
            method="upstream:kofamscan@1.3.0", feature_id="K99901", evidence_class="sequence_model_match", level_hint="E4",
        )
        AnnotationEvidence.create(feature_type="kegg_ko_candidate", **common)
        with pytest.raises(ValueError):  # eggNOG-mapper may not write a candidate: only kofamscan does
            AnnotationEvidence.create(**{**common, "annotator": "eggnog_mapper", "evidence_class": "orthology_transfer"}, feature_type="kegg_ko_candidate")


# --------------------------------------------------------------------------------------------------------------------
# The annotator in a run


class TestTheAnnotator:
    def test_one_row_per_hit_in_the_evidence_table_and_nothing_for_a_protein_with_no_hit(self, annotated):
        sample, report = annotated
        run = next(r for r in report.tool_runs if r.annotator == ANNOTATOR)
        assert run.status == "done" and run.tool == "kofamscan" and run.tool_version == "1.3.0" and run.version_source == "live"
        assert (run.keys_searched, run.keys_with_rows) == (4, 3)  # the no-hit protein was searched and has no row
        assert [(d.name, d.version) for d in run.databases] == [
            (f"KOfam profile HMMs ({kf.PROFILES_ARCHIVE})", f"2026-09-01 ({kf.PROFILE_COUNT} profiles)"),
            (f"KOfam KO list with thresholds ({kf.KO_LIST})", "2026-09-01"),
        ]
        assert [d.sha256 for d in run.databases] == [kf.ARCHIVES[kf.PROFILES_ARCHIVE][1], kf.KO_LIST_SHA256]
        assert [(r["feature_type"], r["feature_id"]) for r in _rows(sample, GH75)] == [("kegg_ko", "K99901"), ("kegg_ko_candidate", "K99904")]
        assert [(r["feature_type"], r["feature_id"]) for r in _rows(sample, GH3)] == [("kegg_ko_candidate", "K99902")]
        assert [(r["feature_type"], r["feature_id"]) for r in _rows(sample, CBM50)] == [("kegg_ko_candidate", "K99903")]
        assert _rows(sample, NO_HIT) == []

    def test_the_ecs_of_an_assigned_kos_definition_are_checked_against_enzyme_and_a_candidates_are_not(self, annotated):
        """T489's ``Annotator.ec_fields``: the runner stamps the EC numbers of a ``kegg_ko`` row's definition (the unit tier's
        synthetic release holds none of the fixture's), and a ``kegg_ko_candidate`` row, which informs nothing, is not checked."""
        sample, _report = annotated
        assert Kofamscan.ec_fields == {"kegg_ko": ("qualifiers.ec_from_definition",)} and "enzyme" in Kofamscan.required_tools
        (ko,) = _rows(sample, GH75, "kegg_ko")
        assert ko["qualifiers"]["ec_from_definition"] == ["3.2.1.21"]  # as KEGG wrote it: the stamps are beside it
        assert ko["qualifiers"]["ec_status"] == {"3.2.1.21": "unknown"} and ko["qualifiers"]["ec_normalised"] == {"3.2.1.21": None}
        assert ko["qualifiers"]["enzyme_release"]
        for row in _table(sample):
            if row["feature_type"] == "kegg_ko_candidate":
                assert "ec_status" not in row["qualifiers"] and "enzyme_release" not in row["qualifiers"]

    def test_a_second_run_serves_every_protein_from_the_cache_and_runs_no_tool(self, tmp_path, fixture_run):
        sample = _tree(tmp_path)
        _run(sample)
        assert fixture_run.calls == [4]
        again = _run(sample)
        assert fixture_run.calls == [4]
        assert next(r for r in again.tool_runs if r.annotator == ANNOTATOR).status == "done"

    def test_a_new_reading_of_the_same_table_re_reads_the_kept_file_and_runs_no_tool(self, tmp_path, fixture_run, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        before = [r["evidence_id"] for r in _table(sample)]
        raw = next((sample / "bgc_annotate" / "raw" / ANNOTATOR).iterdir())
        assert (raw / kf.DETAIL_FILE).is_file() and not (raw / kf.QUERY_FILE).exists() and not (raw / kf.TMP_DIR).exists()
        monkeypatch.setattr(annotator, "ROWS_VERSION", "2")
        _run(sample)
        assert fixture_run.calls == [4]  # the tool did not run again
        assert [r["evidence_id"] for r in _table(sample)] == before  # the same rows, read again

    def test_a_cache_written_for_another_tool_run_runs_the_tool_again(self, tmp_path, fixture_run, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        monkeypatch.setattr(kf, "hmmer_version", lambda bin_dir, limit: "3.4.1")  # part of the cache key
        _run(sample)
        assert fixture_run.calls == [4, 4]

    def test_reconciliation_counts_an_assigned_ko_as_e3_and_a_hit_below_its_threshold_as_nothing(self, annotated):
        _sample, report = annotated
        genes = {gene.locus_tag: gene for gene in report.genes}
        assigned = genes[GH75]
        # T825 (P20, A3): the KO KofamScan assigned names an EC in its definition, so the gene is an enzyme and takes other_enzymatic (the same row is its only evidence)
        assert assigned.level == "E3" and assigned.role == "other_enzymatic" and len(assigned.evidence_ids) == 1
        for tag in (GH3, CBM50, NO_HIT):  # a candidate is no ortholog: it informs no level
            assert (genes[tag].level, genes[tag].role) == ("E5", "unknown"), tag
            assert genes[tag].evidence_ids == [], tag

    def test_the_summary_counts_what_the_run_found(self, annotated):
        _sample, report = annotated
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["genes"] == 4 and summary["genes_with_row"] == 3
        assert summary["rows_by_feature_type"] == {"kegg_ko": 1, "kegg_ko_candidate": 3}
        assert summary["genes_with"] == {"kegg_ko": 1, "kegg_ko_candidate": 3}
        assert summary["genes_with_only_unassigned_hits"] == 2 and summary["distinct_assigned_kos"] == 1
        assert summary["genes_by_assigned_ko_count"] == {"0": 3, "1": 1, "2": 0, "3_or_more": 0}
        assert summary["unassigned_hits_by_score_ratio"] == {
            "below_threshold_half_or_more": 1, "below_threshold_under_half": 1, "no_threshold": 1,
        }
        assert summary["genes_per_assigned_ko"] == {"K99901": 1} and "eggnog_comparison" not in summary  # eggnog_mapper did not run
        info = summary["kofamscan"]
        assert (info["version"], info["commit"], info["database_release"]) == ("1.3.0", kf.KOFAMSCAN_COMMIT, "2026-09-01")
        assert info["proteins_searched_now"] == 4 and info["proteins_from_cache"] == 0
        assert "the KO's own threshold" in summary["threshold_rule"]

    def test_the_run_of_a_missing_env_or_installation_is_a_loud_failure(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_KOFAMSCAN_DIR", str(tmp_path / "none"))
        monkeypatch.delenv(kf.KOFAMSCAN_ENV_VAR, raising=False)
        context = AnnotatorContext(
            sample_id="S", sample_dir=tmp_path, consolidated_report=tmp_path / "c.json", cpus=1, limit=fresh_limit(), log=lambda line: None
        )
        with pytest.raises(kf.KofamscanError, match="environment is not configured"):
            Kofamscan().describe(context)


class TestTheEggnogComparison:
    """The summary's account of the two sources of KEGG orthologs, when eggnog_mapper ran in the same step run."""

    @staticmethod
    def _proteins() -> dict[str, ProteinInput]:
        return {f"k{n}": ProteinInput(seq_key=f"k{n}", translation="M", locus_tags=(f"G{n}",)) for n in range(1, 8)}

    @staticmethod
    def _row(feature_type: str, ko: str, ratio: float | None = 1.2) -> dict[str, Any]:
        return {"feature_type": feature_type, "feature_id": ko, "qualifiers": {"score_ratio": ratio}}

    @staticmethod
    def _egg(*kos: str) -> list[dict[str, Any]]:
        return [{"feature_type": "kegg_ko", "feature_id": ko} for ko in kos]

    @pytest.mark.parametrize(
        ("kofam", "egg", "expected"),
        [
            ({"K1"}, {"K1"}, "identical"),
            ({"K1", "K2"}, {"K1", "K3"}, "overlap"),
            ({"K1"}, {"K2"}, "conflict"),
            ({"K1"}, set(), "kofamscan_only"),
            (set(), {"K2"}, "eggnog_only"),
            (set(), set(), "neither"),
        ],
    )
    def test_the_six_relations(self, kofam, egg, expected):
        assert annotator.agreement_class(kofam, egg) == expected

    def test_the_comparison_counts_genes_and_the_support_each_eggnog_ko_has(self):
        proteins = self._proteins()
        rows = {
            "k1": [self._row("kegg_ko", "K1")],  # identical
            "k2": [self._row("kegg_ko", "K1"), self._row("kegg_ko", "K2")],  # overlap with eggNOG {K1, K9}
            "k3": [self._row("kegg_ko", "K5")],  # conflict with {K6}
            "k4": [self._row("kegg_ko", "K7")],  # kofamscan only
            "k5": [self._row("kegg_ko_candidate", "K8", 0.7)],  # eggNOG {K8}: a hit at 0.7 of its threshold
            "k6": [self._row("kegg_ko_candidate", "K8", 0.2), self._row("kegg_ko_candidate", "K9", None)],  # {K8, K9}: under half; no threshold
            "k7": [],  # eggNOG {K4}: no KofamScan hit at all
        }
        eggnog = {
            "k1": self._egg("K1"), "k2": self._egg("K1", "K9"), "k3": self._egg("K6"), "k4": [], "k5": self._egg("K8"),
            "k6": self._egg("K8", "K9"), "k7": self._egg("K4"),
        }
        out = annotator.compare_with_eggnog(rows, proteins, eggnog)
        assert out["genes_compared"] == 7
        assert out["genes_by_agreement"] == {"conflict": 1, "eggnog_only": 3, "identical": 1, "kofamscan_only": 1, "overlap": 1}
        assert out["eggnog_kos_by_kofamscan_support"] == {
            "assigned": 2,  # k1 K1, k2 K1
            "below_threshold_half_or_more": 1,  # k5 K8
            "below_threshold_under_half": 1,  # k6 K8
            "no_threshold": 1,  # k6 K9
            "no_hit": 3,  # k2 K9, k3 K6, k7 K4
        }

    def test_a_protein_eggnog_did_not_search_is_left_out_and_a_gene_counts_once_per_locus_tag(self):
        proteins = {"k1": ProteinInput(seq_key="k1", translation="M", locus_tags=("G1", "G2"))}
        rows = {"k1": [self._row("kegg_ko", "K1")]}
        assert annotator.compare_with_eggnog(rows, proteins, {})["genes_compared"] == 0
        assert annotator.compare_with_eggnog(rows, proteins, {"k1": self._egg("K1")})["genes_by_agreement"] == {"identical": 2}

    def test_finish_adds_the_comparison_only_when_eggnog_rows_were_handed_over(self, annotated):
        _sample, report = annotated
        proteins = {_key(tag): ProteinInput(seq_key=_key(tag), translation=_proteins()[tag], locus_tags=(tag,)) for tag in _proteins()}
        rows = {key: [] for key in proteins}
        assert "eggnog_comparison" not in annotator.summarize(rows, proteins)
        assert annotator.summarize(rows, proteins, {})["eggnog_comparison"]["genes_compared"] == 0


# --------------------------------------------------------------------------------------------------------------------
# funsuite kofamscan


class TestStandalone:
    def test_a_sample_run_writes_the_table_the_record_and_the_kept_detail_table(self, tmp_path, fixture_run):
        proteins = [(_key(tag), seq) for tag, seq in _proteins().items()]
        identities = {_key(GH75): ((GH75,), ("BGC_001_NC_007199.1",))}
        record = run_kofamscan(proteins, tmp_path / "out", 2, fresh_limit(), identities)
        assert record["queries"] == 4 and record["queries_with_hit"] == 3 and record["queries_with_assigned_ko"] == 1
        assert record["values_by_feature_type"] == {"kegg_ko": 1, "kegg_ko_candidate": 3}
        assert record["method"] == "upstream:kofamscan@1.3.0" and record["database_release"] == "2026-09-01"
        assert "the KO's own threshold" in record["threshold_rule"]
        lines = (tmp_path / "out" / annotator.STANDALONE_TABLE).read_text(encoding="utf-8").splitlines()
        assert lines[0].split("\t") == list(annotator.STANDALONE_COLUMNS)
        first = dict(zip(annotator.STANDALONE_COLUMNS, next(l for l in lines if l.startswith(_key(GH75))).split("\t"), strict=True))
        assert first["assigned_kos"] == "K99901" and first["ec_from_definition"] == "3.2.1.21" and first["best_unassigned"] == "K99904:325.7/800.0"
        assert first["locus_tags"] == GH75 and first["bgc_ids"] == "BGC_001_NC_007199.1" and first["hits"] == "2"
        assert (tmp_path / "out" / "raw" / kf.DETAIL_FILE).is_file()
        assert json.loads((tmp_path / "out" / annotator.STANDALONE_RECORD).read_text(encoding="utf-8")) == record

    def test_the_command_is_wired_with_cpus_timeouts_and_the_log_directory(self):
        from funsuite_bgc_np.cli import build_parser

        parser = build_parser()
        args = parser.parse_args(["kofamscan", "results/S1", "--cpus", "3", "--timeout-min", "9"])
        assert (args.command, args.cpus, args.timeout_min, args.sample_dir_or_json) == ("kofamscan", 3, 9, "results/S1")
        assert parser.parse_args(["kofamscan"]).timeout_min == TOOL_TIMEOUTS_MIN["kofamscan"]

    def test_the_adapter_runs_the_command_with_the_sample_or_the_fasta(self, tmp_path):
        import sys

        scripts = REPO_ROOT / "workflow" / "scripts"
        sys.path.insert(0, str(scripts))
        try:
            from adapters.kofamscan import KofamscanAdapter  # type: ignore[import-not-found]
        finally:
            sys.path.remove(str(scripts))
        seen: list[list[str]] = []
        adapter = KofamscanAdapter()
        adapter._execute_command = lambda cmd, log_file=None, **kw: seen.append(list(cmd))  # type: ignore[method-assign]
        out = adapter.run(Path("results/S1"), tmp_path / "o", {}, 3)
        assert out == tmp_path / "o" / "kofamscan.json" and seen[0][:3] == ["funsuite", "kofamscan", "results/S1"]
        assert ["--output", str(tmp_path / "o")] == seen[0][3:5] and "--cpus" in seen[0]
        adapter.run(Path("p.faa"), tmp_path / "o", {}, 3)
        assert seen[1][:4] == ["funsuite", "kofamscan", "--fasta", "p.faa"]


# --------------------------------------------------------------------------------------------------------------------
# The real tool (integration: it needs the funsuite-kofamscan env)


@pytest.mark.integration
class TestTheRealTool:
    def test_the_real_exec_annotation_writes_the_fixtures_table(self, tmp_path, monkeypatch):
        """Run the real KofamScan 1.3.0 (HMMER 3.4) on the fixture's four proteins against its three-profile database and compare
        its detail table with the one the unit tests read: byte for byte (the same query file, so the same HMMER E-values)."""
        if not os.environ.get(kf.KOFAMSCAN_ENV_VAR):
            pytest.skip(f"{kf.KOFAMSCAN_ENV_VAR} is not set: the funsuite-kofamscan environment is not installed here")
        problem = kf.env_problem()
        if problem:
            pytest.skip(problem)
        root = tmp_path / "kofam"
        shutil.copytree(FIXTURE / "profiles", root / kf.PROFILES_DIR)
        shutil.copy(FIXTURE / "ko_list", root / kf.KO_LIST)
        monkeypatch.setattr(kf, "asset_problems", lambda root=None: [])
        proteins = [(r.id, str(r.seq)) for r in SeqIO.parse(str(FIXTURE / "proteins.faa"), "fasta")]
        started = time.monotonic()
        run = kf.run_exec_annotation(proteins, tmp_path / "chunk", 2, fresh_limit(), root)
        assert time.monotonic() - started < 120
        assert (tmp_path / "chunk" / kf.DETAIL_FILE).read_text(encoding="utf-8") == (FIXTURE / "expected_detail.tsv").read_text(encoding="utf-8")
        assert not (tmp_path / "chunk" / kf.TMP_DIR).exists() and not (tmp_path / "chunk" / kf.QUERY_FILE).exists()
        assert {q: [(h.ko, h.assigned) for h in hits] for q, hits in run.hits.items()} == {
            GH75: [("K99901", True), ("K99904", False)],
            GH3: [("K99902", False)],
            CBM50: [("K99903", False)],
        }
        bin_dir = kf.kofamscan_env_bin()
        assert kf.kofamscan_version(bin_dir, fresh_limit()) == kf.KOFAMSCAN_VERSION
        assert kf.hmmer_version(bin_dir, fresh_limit()) == kf.HMMER_VERSION
        assert kf.ruby_version(bin_dir, fresh_limit()) == kf.RUBY_VERSION
        assert kf.parallel_version(bin_dir, fresh_limit()) == kf.PARALLEL_VERSION

    def test_the_real_tool_fails_loudly_on_a_duplicate_protein_name(self, tmp_path, monkeypatch):
        if not os.environ.get(kf.KOFAMSCAN_ENV_VAR) or kf.env_problem():
            pytest.skip("the funsuite-kofamscan environment is not installed here")
        root = tmp_path / "kofam"
        shutil.copytree(FIXTURE / "profiles", root / kf.PROFILES_DIR)
        shutil.copy(FIXTURE / "ko_list", root / kf.KO_LIST)
        monkeypatch.setattr(kf, "asset_problems", lambda root=None: [])
        with pytest.raises(kf.KofamscanError, match="Non-unique query name"):
            kf.run_exec_annotation([("a", "MKV"), ("a", "MKL")], tmp_path / "chunk", 1, fresh_limit(), root)
