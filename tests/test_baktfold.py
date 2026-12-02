"""Baktfold, the structure search (T287 split (a)): the environment, the two pinned downloads, the pre-flight and the standalone ``funsuite baktfold``.

``funsuite setup --tools baktfold`` (:mod:`funsuite_bgc_np.baktfold`) streams the database tarball of Zenodo record 23966802 through ``tarfile`` (never stored) and downloads
ProstT5's weights and five small files from Hugging Face at a pinned commit, each file pinned by size and sha256 in ``resources/baktfold/baktfold_files.tsv``; ``funsuite baktfold``
runs ``baktfold proteins-predict --cpu`` and ``baktfold proteins-compare`` as their own processes in ``funsuite-baktfold``, offline.

The unit tier runs no model and downloads nothing: the installer runs on a synthetic tarball (three database files, two ProstT5 files) served by a stand-in ``urlopen`` with the pins
replaced by the synthetic ones, and the run on a stand-in ``baktfold`` program (a python script in a fake environment's ``bin/``) that writes what Baktfold writes. What stays in the
integration tier at the end: the real pinned tables against the installed Baktfold's own names. The real database and weights were checked by the live run of the card.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import stat
import sys
import tarfile
from pathlib import Path
from typing import Any

import pytest
import yaml

from funsuite_bgc_np import baktfold as bk
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.reporting import TimeLimit, ToolTimeoutError
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL, bootstrap_tool, setup_plan

REPO_ROOT = Path(__file__).resolve().parents[1]
SPEC = REPO_ROOT / "workflow" / "envs" / "baktfold.yaml"


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


#: Baktfold 0.4.0's own names (baktfold/databases/db.py, ``BAKTFOLD_DB_NAMES``, and the ``.version`` files the tarball also holds), copied as literals so that a pin
#: edited by hand is caught without installing Baktfold; the integration test at the end compares them with the installed package.
BAKTFOLD_DB_NAMES = """AFDBClusters AFDBClusters_ca AFDBClusters_ca.dbtype AFDBClusters_ca.index AFDBClusters.dbtype AFDBClusters_h AFDBClusters_h.index AFDBClusters_h.dbtype
AFDBClusters.index AFDBClusters_ss AFDBClusters_ss.dbtype AFDBClusters_ss.index baktfold.db cath cath_ca cath_ca.dbtype cath_ca.index cath.dbtype cath_h cath_h.index cath_h.dbtype
cath.index cath_ss cath_ss.dbtype cath_ss.index pdb pdb_ca pdb_ca.dbtype pdb_ca.index pdb.dbtype pdb_h pdb_h.index pdb_h.dbtype pdb.index pdb_ss pdb_ss.dbtype pdb_ss.index
swissprot swissprot_ca swissprot_ca.dbtype swissprot_ca.index swissprot.dbtype swissprot_h swissprot_h.index swissprot_h.dbtype swissprot.index swissprot_ss
swissprot_ss.dbtype swissprot_ss.index""".split()
VERSION_FILES = ["cath.version", "pdb.version", "swissprot.version"]
#: ``PROSTT5_MD5_DICTIONARY["blobs"]`` of pholdlib 0.1.2 / baktfold 0.4.0: the six files Baktfold checks the md5 of at every run, and ``refs/main``'s md5.
PROSTT5_BLOBS = {
    "2c19eb6e3b583f52d34b903b5978d3d30b6b7682": "8fd03e945174de0818746ecbde1aad8e",
    "60fe6bb247c90b8545d7b73820cd796ce6dcbd59": "ce32377619690072ced051ec7fc6c5f0",
    "6fc7be92c58e238f20a6cdea5a87b123a4ad35e2": "1deb27443d0d9b90b8e5704e752373e2",
    "74da7b4afcde53faa570114b530c726135bdfcdb813dec3abfb27f9d44db7324": "6ad28d9980aaec37d3935072d204e520",
    "b1a9ffcef73280cc57f090ad6446b4116b574b6c75d83ccc32778282f7f00855": "45f066fc3b0d87fb9f98bb0ddb97a3dc",
    "e9322396e6e75ecf8da41a9527e24dfa4eeea505": "b1cdd31ea50a37bf84cc0d7ef11820c8",
}
PROSTT5_REFS_MD5 = "962133e8e2bff04ec1768fa58dd788f3"


# --------------------------------------------------------------------------------------------------------------------
# The real pins


class TestThePins:
    def test_the_table_names_the_52_database_files_baktfold_checks_and_the_three_version_files(self):
        assert sorted(bk.database_pins()) == sorted(BAKTFOLD_DB_NAMES + VERSION_FILES) and len(bk.database_pins()) == 52

    def test_the_prostt5_files_are_the_six_blobs_baktfold_md5_checks(self):
        blobs = {Path(path).name for path in bk.prostt5_pins()}
        assert blobs == set(PROSTT5_BLOBS) and all(path.startswith(f"{bk.PROSTT5_CACHE_DIR}/blobs/") for path in bk.prostt5_pins())
        assert {pin.upstream_name for pin in bk.prostt5_pins().values()} == {
            "added_tokens.json", "config.json", "pytorch_model.bin", "special_tokens_map.json", "spiece.model", "tokenizer_config.json",
        }  # fmt: skip
        # the 6 files Hugging Face does not name pytorch_model.bin's twin: no model.safetensors, no generation_config.json (transformers 5 would fetch the first when online)
        assert "model.safetensors" not in {pin.upstream_name for pin in bk.pinned_files().values()}

    def test_the_weights_are_the_file_the_card_pins(self):
        pin = bk.prostt5_pins()[f"{bk.PROSTT5_CACHE_DIR}/blobs/b1a9ffcef73280cc57f090ad6446b4116b574b6c75d83ccc32778282f7f00855"]
        assert (pin.size, pin.sha256, pin.upstream_name) == (5_637_876_077, "b1a9ffcef73280cc57f090ad6446b4116b574b6c75d83ccc32778282f7f00855", "pytorch_model.bin")

    def test_refs_main_holds_the_commit_and_is_the_file_baktfold_hashes(self):
        pin = bk.refs_main_pin()
        assert pin.path == f"{bk.PROSTT5_CACHE_DIR}/refs/main" and pin.size == 40 == len(bk.PROSTT5_COMMIT)
        assert hashlib.sha256(bk.PROSTT5_COMMIT.encode()).hexdigest() == pin.sha256
        assert hashlib.md5(bk.PROSTT5_COMMIT.encode(), usedforsecurity=False).hexdigest() == PROSTT5_REFS_MD5

    def test_every_row_is_complete_and_unique(self):
        rows = list(csv.DictReader(bk.files_table_text().splitlines(), delimiter="\t"))
        assert len(rows) == 52 + 6 + 1 and len({r["path"] for r in rows}) == len(rows)
        assert all(re.fullmatch(r"[0-9a-f]{64}", r["sha256"]) and int(r["bytes"]) > 0 and r["source"] in ("tarball", "huggingface", "derived") for r in rows)
        assert sum(pin.size for pin in bk.database_pins().values()) == 11_472_102_273

    def test_the_tarball_is_the_zenodo_record_baktfold_names(self):
        assert (bk.TARBALL.size, bk.TARBALL.md5, bk.TARBALL.top_directory) == (8_733_619_674, "350c4d2158ecbb8f411c2ec9519491fa", "baktfold_db")
        assert bk.TARBALL.url == "https://zenodo.org/records/23966802/files/baktfold_db_v0.2.0.tar.gz?download=1"
        assert bk.DATABASE_VERSION == "0.2.0" and bk.DATABASE_DOI == "10.5281/zenodo.23966802" and bk.DATABASE_LICENCE == "CC BY 4.0"

    def test_the_provenance_label_names_the_pinned_release(self):
        assert bk.baktfold_method() == "upstream:baktfold@0.4.0"

    def test_the_options_are_the_defaults_table_and_a_fixed_section(self):
        assert bk.options() == TOOL_DEFAULTS["baktfold"] == {"evalue": 1e-3, "sensitivity": 9.5, "max_seqs": 1000, "batch_size": 1, "mask_threshold": 25}
        assert "baktfold" in FIXED_SECTIONS and TOOL_TIMEOUTS_MIN["baktfold"] == 1440

    def test_the_environment_spec_pins_what_the_preflight_checks(self):
        deps = yaml.safe_load(SPEC.read_text())["dependencies"]
        assert not any(isinstance(d, dict) for d in deps)  # no pip: section, so the explicit list can be pinned
        pinned = {d.split("=")[0]: d.split("=")[1] for d in deps}
        assert pinned["baktfold"] == bk.BAKTFOLD_VERSION and pinned["pholdlib"] == bk.PHOLDLIB_VERSION and pinned["foldseek"] == bk.FOLDSEEK_VERSION
        assert pinned["pytorch"] == bk.BAKTFOLD_PINNED_VERSIONS["torch"] and pinned["transformers"] == bk.BAKTFOLD_PINNED_VERSIONS["transformers"]
        assert next(d for d in deps if d.startswith("pytorch")).endswith("=cpu*")  # a CPU build only
        assert yaml.safe_load(SPEC.read_text())["name"] == bk.BAKTFOLD_ENV_NAME
        assert not any(d.startswith("mmseqs2") for d in deps)  # the study's clustering tool, not Baktfold's

    def test_the_mac_pin_lists_the_packages_of_the_spec(self):
        pin = (REPO_ROOT / "workflow" / "envs" / "baktfold.osx-arm64.pin.txt").read_text()
        for needle in ("/baktfold-0.4.0-", "/pholdlib-0.1.2-", "/foldseek-10.941cd33-", "/pytorch-2.14.1-cpu_", "/transformers-5.22.2-"):
            assert needle in pin

    def test_it_is_a_setup_tool_with_a_helper_env_and_a_deep_check(self):
        from funsuite_bgc_np.setup_tools import DEEP_SHA256_CHECKS

        assert "baktfold" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["baktfold"].helpers == ("baktfold",) and SETUP_STEP_BY_TOOL["baktfold"].requires == ()
        assert TOOL_ENVS["baktfold"].variable == "FUNSUITE_BAKTFOLD_ENV" and TOOL_ENVS["baktfold"].file == "workflow/envs/baktfold.yaml"
        assert TOOL_ENVS["baktfold"].carries_funsuite is False
        assert DEEP_SHA256_CHECKS["baktfold"] is bk.baktfold_deep_problems
        assert [step.tool for step in setup_plan(["baktfold"])] == ["baktfold"]

    def test_no_baktfold_install_is_ever_run(self):
        source = Path(bk.__file__).read_text(encoding="utf-8")
        assert not re.search(r"""["']install["']""", source)  # the subcommand is never an argument of a command this module builds


# --------------------------------------------------------------------------------------------------------------------
# Synthetic pins: three database files, two ProstT5 files


DB_FILES = {"dbA": b"A" * 300, "dbA.index": b"index of A\n", "dbB.version": b"v1.0\n"}
HF_FILES = {"config.json": b'{"model": "tiny"}', "pytorch_model.bin": b"W" * 700}
COMMIT = bk.PROSTT5_COMMIT


def _blob_path(name: str, data: bytes) -> str:
    return f"{bk.PROSTT5_CACHE_DIR}/blobs/blob-{hashlib.sha256(data).hexdigest()[:12]}-{name}"


def _tiny_pins() -> dict[str, bk.FilePin]:
    pins: dict[str, bk.FilePin] = {}
    for name, data in DB_FILES.items():
        pins[name] = bk.FilePin(name, len(data), hashlib.sha256(data).hexdigest(), "tarball", name)
    for name, data in HF_FILES.items():
        path = _blob_path(name, data)
        pins[path] = bk.FilePin(path, len(data), hashlib.sha256(data).hexdigest(), "huggingface", name)
    refs = f"{bk.PROSTT5_CACHE_DIR}/refs/main"
    pins[refs] = bk.FilePin(refs, len(COMMIT), hashlib.sha256(COMMIT.encode()).hexdigest(), "derived", "main")
    return pins


def make_tarball(files: dict[str, bytes], extra: dict[str, bytes] | None = None, top: str = "baktfold_db") -> bytes:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        directory = tarfile.TarInfo(f"{top}/")
        directory.type = tarfile.DIRTYPE
        tar.addfile(directory)
        for name, data in {**files, **(extra or {})}.items():
            info = tarfile.TarInfo(name if name.startswith(("..", "/")) else f"{top}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return gzip.compress(raw.getvalue(), mtime=0)


class Response(io.BytesIO):
    status = 200

    def __enter__(self):  # noqa: ANN204
        return self

    def __exit__(self, *exc):  # noqa: ANN002, ANN204
        return False


class Server:
    """A stand-in ``urlopen``: serves the tarball and the Hugging Face files by URL, answers a Range request, counts what was asked."""

    def __init__(self, tarball: bytes) -> None:
        self.tarball = tarball
        self.requests: list[str] = []
        self.files = {bk.PROSTT5_URL.format(commit=COMMIT, name=name): data for name, data in HF_FILES.items()}

    def __call__(self, request, timeout=None):  # noqa: ANN001, ANN204
        url = request.full_url
        self.requests.append(url)
        if url == bk.TARBALL.url:
            return Response(self.tarball)
        data = self.files[url]
        range_header = request.headers.get("Range")
        if range_header:
            start = int(range_header.split("=")[1].rstrip("-"))
            response = Response(data[start:])
            response.status = 206
            return response
        return Response(data)


@pytest.fixture
def tiny(monkeypatch):
    """The module with the synthetic pins and tarball in place of the real ones; returns the tarball bytes."""
    pins = _tiny_pins()
    monkeypatch.setattr(bk, "pinned_files", lambda: pins)
    monkeypatch.setattr(bk, "files_table_sha256", lambda: "f" * 64)
    tarball = make_tarball(DB_FILES, {"README.txt": b"not pinned"})
    monkeypatch.setattr(
        bk, "TARBALL", bk.TarballPin("tiny.tar.gz", "https://example.org/tiny.tar.gz", len(tarball), hashlib.md5(tarball).hexdigest(), "baktfold_db")
    )
    return tarball


@pytest.fixture
def server(tiny):
    return Server(tiny)


def installed(tmp_path: Path, server: Server) -> Path:
    root = tmp_path / "baktfold"
    bk.bootstrap_baktfold(target_dir=root, opener=server)
    return root


# --------------------------------------------------------------------------------------------------------------------
# The installation


class TestTheInstallation:
    def test_the_database_is_streamed_never_stored_and_checked_file_by_file(self, tmp_path, server, capsys):
        root = installed(tmp_path, server)
        for name, data in DB_FILES.items():
            assert (root / name).read_bytes() == data
        assert not list(root.rglob("*.tar*")) and not list(root.rglob("*.part")) and not (root / bk.INCOMING_DIR).exists()
        assert server.requests[0] == bk.TARBALL.url and len(server.requests) == 1 + len(HF_FILES)
        assert "LICENCE NOTICE" in capsys.readouterr().out

    def test_prostt5_lands_in_a_hugging_face_cache_layout(self, tmp_path, server):
        root = installed(tmp_path, server)
        snapshot = bk.snapshot_directory(root)
        assert snapshot == root / bk.PROSTT5_CACHE_DIR / "snapshots" / COMMIT
        for name, data in HF_FILES.items():
            link = snapshot / name
            assert link.is_symlink() and not os.path.isabs(os.readlink(link)) and os.readlink(link).startswith("../../blobs/")
            assert link.read_bytes() == data
        assert (root / bk.PROSTT5_CACHE_DIR / "refs" / "main").read_text() == COMMIT

    def test_the_manifest_is_written_last_and_names_the_pins(self, tmp_path, server):
        root = installed(tmp_path, server)
        manifest = json.loads((root / bk.BAKTFOLD_MANIFEST).read_text())
        assert manifest["baktfold_version"] == "0.4.0" and manifest["database_version"] == "0.2.0" and manifest["installed_via"] == "download"
        assert manifest["database"]["tarball_md5"] == bk.TARBALL.md5 and manifest["prostt5"]["commit"] == COMMIT and manifest["prostt5"]["device"] == "cpu"
        assert set(manifest["files"]) == set(bk.pinned_files()) and manifest["stream"]["ignored_members"] == 2  # the directory and README.txt
        assert bk.missing_baktfold_assets(root, deep=True) == []

    def test_a_second_setup_downloads_nothing(self, tmp_path, server):
        root = installed(tmp_path, server)
        server.requests.clear()
        bk.bootstrap_baktfold(target_dir=root, opener=server)
        assert server.requests == []

    def test_a_changed_file_is_the_only_one_written_again(self, tmp_path, server):
        root = installed(tmp_path, server)
        before = {name: (root / name).stat().st_ino for name in DB_FILES}
        (root / "dbA").write_bytes(b"B" * 300)  # the right size, another content
        server.requests.clear()
        bk.bootstrap_baktfold(target_dir=root, opener=server)
        assert (root / "dbA").read_bytes() == DB_FILES["dbA"] and server.requests == [bk.TARBALL.url]  # the stream is read whole, ProstT5 is not asked again
        assert (root / "dbA.index").stat().st_ino == before["dbA.index"] and (root / "dbB.version").stat().st_ino == before["dbB.version"]
        assert bk.missing_baktfold_assets(root, deep=True) == []

    def test_a_missing_weights_file_is_downloaded_with_a_range_request_after_a_partial(self, tmp_path, server):
        root = installed(tmp_path, server)
        weights = next(path for path, pin in bk.prostt5_pins().items() if pin.upstream_name == "pytorch_model.bin")
        (root / weights).unlink()
        part = root / (weights + ".part")
        part.write_bytes(HF_FILES["pytorch_model.bin"][:100])
        seen: list[Any] = []

        def opener(request, timeout=None):  # noqa: ANN001, ANN202
            seen.append(request.headers.get("Range"))
            return server(request, timeout)

        bk.bootstrap_baktfold(target_dir=root, opener=opener)
        assert seen == ["bytes=100-"] and (root / weights).read_bytes() == HF_FILES["pytorch_model.bin"] and not part.exists()

    def test_a_wrong_tarball_md5_installs_nothing(self, tmp_path, server, monkeypatch):
        monkeypatch.setattr(bk, "TARBALL", bk.TarballPin("tiny.tar.gz", bk.TARBALL.url, bk.TARBALL.size, "0" * 32, "baktfold_db"))
        root = tmp_path / "baktfold"
        with pytest.raises(bk.BaktfoldError, match="md5"):
            bk.bootstrap_baktfold(target_dir=root, opener=server)
        assert not any((root / name).exists() for name in DB_FILES) and not (root / bk.INCOMING_DIR).exists() and not (root / bk.BAKTFOLD_MANIFEST).exists()

    def test_a_member_that_is_not_the_pinned_file_installs_nothing(self, tmp_path, tiny, monkeypatch):
        tarball = make_tarball({**DB_FILES, "dbA": b"X" * 300})
        monkeypatch.setattr(bk, "TARBALL", bk.TarballPin("tiny.tar.gz", bk.TARBALL.url, len(tarball), hashlib.md5(tarball).hexdigest(), "baktfold_db"))
        root = tmp_path / "baktfold"
        with pytest.raises(bk.BaktfoldError, match="dbA of tiny.tar.gz is not the pinned file"):
            bk.bootstrap_baktfold(target_dir=root, opener=Server(tarball))
        assert not any((root / name).exists() for name in DB_FILES) and not (root / bk.INCOMING_DIR).exists()

    def test_a_tarball_that_lacks_a_pinned_file_installs_nothing(self, tmp_path, tiny, monkeypatch):
        tarball = make_tarball({"dbA": DB_FILES["dbA"], "dbA.index": DB_FILES["dbA.index"]})
        monkeypatch.setattr(bk, "TARBALL", bk.TarballPin("tiny.tar.gz", bk.TARBALL.url, len(tarball), hashlib.md5(tarball).hexdigest(), "baktfold_db"))
        root = tmp_path / "baktfold"
        with pytest.raises(bk.BaktfoldError, match="lacks 1 pinned file"):
            bk.bootstrap_baktfold(target_dir=root, opener=Server(tarball))
        assert not (root / "dbA").exists()

    def test_a_member_outside_the_pinned_names_or_the_top_directory_is_never_written(self, tmp_path, tiny, monkeypatch):
        tarball = make_tarball(DB_FILES, {"../../escape.txt": b"x", "/abs.txt": b"y", "other/dbA": b"z", "baktfold_db/sub/dbA": b"w"})
        monkeypatch.setattr(bk, "TARBALL", bk.TarballPin("tiny.tar.gz", bk.TARBALL.url, len(tarball), hashlib.md5(tarball).hexdigest(), "baktfold_db"))
        root = tmp_path / "deep" / "baktfold"
        bk.bootstrap_baktfold(target_dir=root, opener=Server(tarball))
        assert not (tmp_path / "escape.txt").exists() and not (tmp_path / "deep" / "escape.txt").exists() and not Path("/abs.txt").exists()
        assert (root / "dbA").read_bytes() == DB_FILES["dbA"]
        assert json.loads((root / bk.BAKTFOLD_MANIFEST).read_text())["stream"]["ignored_members"] >= 5

    def test_a_member_listed_twice_is_refused(self, tmp_path, tiny, monkeypatch):
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode="w") as tar:
            for _ in range(2):
                info = tarfile.TarInfo("baktfold_db/dbA")
                info.size = len(DB_FILES["dbA"])
                tar.addfile(info, io.BytesIO(DB_FILES["dbA"]))
        tarball = gzip.compress(raw.getvalue())
        monkeypatch.setattr(bk, "TARBALL", bk.TarballPin("tiny.tar.gz", bk.TARBALL.url, len(tarball), hashlib.md5(tarball).hexdigest(), "baktfold_db"))
        with pytest.raises(bk.BaktfoldError, match="twice"):
            bk.bootstrap_baktfold(target_dir=tmp_path / "baktfold", opener=Server(tarball))

    def test_a_broken_stream_is_one_error_and_installs_nothing(self, tmp_path, tiny, monkeypatch):
        server = Server(tiny[: len(tiny) // 2])  # cut in the middle
        root = tmp_path / "baktfold"
        with pytest.raises(bk.BaktfoldError, match="broke|not the pinned|lacks"):
            bk.bootstrap_baktfold(target_dir=root, opener=server)
        assert not (root / "dbA").exists() and not (root / bk.INCOMING_DIR).exists()
        with pytest.raises(bk.BaktfoldError, match="broke or is not a gzip tar"):
            bk.extract_database(io.BytesIO(b"this is not an archive"), tmp_path / "other")

    def test_a_download_that_cannot_start_names_the_remedy(self, tmp_path, tiny):
        def refuse(request, timeout=None):  # noqa: ANN001, ANN202
            raise bk.urllib.error.URLError("no route")

        with pytest.raises(bk.BaktfoldError, match=r"Failed to download .*funsuite setup --tools baktfold"):
            bk.bootstrap_baktfold(target_dir=tmp_path / "baktfold", opener=refuse)

    def test_a_weights_download_that_is_not_the_pinned_file_is_deleted(self, tmp_path, tiny):
        server = Server(tiny)
        server.files[bk.PROSTT5_URL.format(commit=COMMIT, name="config.json")] = b'{"model": "other"}'  # the same size, another content
        root = tmp_path / "baktfold"
        with pytest.raises(bk.BaktfoldError, match="sha256"):
            bk.bootstrap_baktfold(target_dir=root, opener=server)
        assert not list(root.rglob("*config.json*")) and not (root / bk.BAKTFOLD_MANIFEST).exists()

    def test_too_little_free_space_stops_before_any_download(self, tmp_path, server, monkeypatch):
        monkeypatch.setattr(bk.shutil, "disk_usage", lambda _path: shutil._ntuple_diskusage(10**12, 10**12 - 1000, 1000))
        with pytest.raises(bk.BaktfoldError, match="Not enough free disk space") as error:
            bk.bootstrap_baktfold(target_dir=tmp_path / "baktfold", opener=server)
        assert "FUNSUITE_BAKTFOLD_DIR" in str(error.value) and server.requests == []

    def test_bootstrap_tool_passes_the_registration_directory_on(self, monkeypatch, tmp_path):
        seen: dict[str, Any] = {}
        monkeypatch.setattr("funsuite_bgc_np.setup_tools.bootstrap_baktfold", lambda reporter=None, from_dir=None: seen.update(from_dir=from_dir))
        assert bootstrap_tool("baktfold", baktfold_from_dir=tmp_path) is True and seen == {"from_dir": tmp_path}
        assert bootstrap_tool("baktfold") is True and seen == {"from_dir": None}


class TestRegisteringAnExistingCopy:
    @pytest.fixture
    def source(self, tmp_path, tiny):
        """A directory laid out as ``baktfold install`` leaves it: the database files, and the model in the snapshot with links into blobs (one of them a link of a link)."""
        root = tmp_path / "source"
        root.mkdir()
        for name, data in DB_FILES.items():
            (root / name).write_bytes(data)
        snapshot = root / bk.PROSTT5_CACHE_DIR / "snapshots" / COMMIT
        snapshot.mkdir(parents=True)
        (root / "xet").mkdir()
        for name, data in HF_FILES.items():
            (root / "xet" / name).write_bytes(data)
            blob = root / bk.PROSTT5_CACHE_DIR / "blobs" / f"hf-{name}"
            blob.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(root / "xet" / name, blob)
            os.symlink(os.path.relpath(blob, snapshot), snapshot / name)
        (root / "CACHEDIR.TAG").write_text("Signature: 8a477f597d28d172789f06886806bc55\n")
        return root

    def test_it_verifies_every_file_then_hard_links_them_and_writes_the_manifest(self, tmp_path, source):
        root = tmp_path / "baktfold"
        bk.bootstrap_baktfold(target_dir=root, from_dir=source, opener=None)
        assert bk.missing_baktfold_assets(root, deep=True) == []
        assert os.path.samefile(root / "dbA", source / "dbA") and (root / "dbA").stat().st_nlink >= 2
        manifest = json.loads((root / bk.BAKTFOLD_MANIFEST).read_text())
        assert manifest["installed_via"] == "registered" and manifest["registered_from"] == str(source.resolve())
        assert not (root / "CACHEDIR.TAG").exists()

    def test_nothing_is_downloaded(self, tmp_path, source, monkeypatch):
        def never(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
            raise AssertionError("a request was made")

        monkeypatch.setattr(bk.urllib.request, "urlopen", never)
        bk.bootstrap_baktfold(target_dir=tmp_path / "baktfold", from_dir=source)

    def test_a_file_that_does_not_match_its_pin_installs_nothing(self, tmp_path, source):
        (source / "dbA").write_bytes(b"C" * 300)
        root = tmp_path / "baktfold"
        with pytest.raises(bk.BaktfoldError, match="does not match the pinned sha256"):
            bk.bootstrap_baktfold(target_dir=root, from_dir=source)
        assert not any((root / name).exists() for name in DB_FILES) and not (root / bk.BAKTFOLD_MANIFEST).exists()

    def test_a_file_of_another_size_or_a_missing_file_is_named(self, tmp_path, source):
        (source / "dbA.index").write_bytes(b"short")
        with pytest.raises(bk.BaktfoldError, match="not the pinned"):
            bk.register_existing(source, tmp_path / "r1")
        (source / "dbA.index").unlink()
        with pytest.raises(bk.BaktfoldError, match="has no dbA.index"):
            bk.register_existing(source, tmp_path / "r2")
        with pytest.raises(bk.BaktfoldError, match="is not a directory"):
            bk.register_existing(source / "dbA", tmp_path / "r3")

    def test_without_hard_links_the_files_are_copied(self, tmp_path, source, monkeypatch):
        def no_link(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
            raise OSError("cross-device link")

        monkeypatch.setattr(bk.os, "link", no_link)
        info = bk.register_existing(source, tmp_path / "baktfold")
        assert info["how"]["copied"] == 5 and info["how"]["hard_linked"] == 0
        assert not os.path.samefile(tmp_path / "baktfold" / "dbA", source / "dbA") and (tmp_path / "baktfold" / "dbA").read_bytes() == DB_FILES["dbA"]

    def test_registering_a_root_in_place_changes_nothing(self, tmp_path, server):
        root = installed(tmp_path, server)
        info = bk.register_existing(root, root)
        assert info["how"] == {"in_place": 5, "hard_linked": 0, "copied": 0}
        assert bk.missing_baktfold_assets(root, deep=True) == []

    def test_the_setup_option_needs_the_baktfold_tool(self):
        from funsuite_bgc_np.setup_tools import setup_all_tools

        with pytest.raises(ValueError, match="cannot be combined with --check-only"):
            setup_all_tools(check_only=True, tools=["baktfold"], baktfold_from_dir="x")
        with pytest.raises(ValueError, match="belongs to the 'baktfold' tool"):
            setup_all_tools(tools=["taxdump"], baktfold_from_dir="x")


# --------------------------------------------------------------------------------------------------------------------
# The pre-flight


class TestThePreflight:
    def test_a_complete_root_is_ready_by_size_and_by_sha256(self, tmp_path, server):
        root = installed(tmp_path, server)
        assert bk.baktfold_asset_problems(root) == {"database": [], "prostt5": []}
        assert bk.missing_baktfold_assets(root, deep=True) == []

    def test_an_empty_root_says_to_run_setup(self, tmp_path, tiny):
        problems = bk.baktfold_asset_problems(tmp_path / "nothing")
        assert "Baktfold is not installed" in problems["database"][0] and "funsuite setup --tools baktfold" in problems["database"][0]

    def test_a_manifest_made_from_another_pin_is_refused(self, tmp_path, server):
        root = installed(tmp_path, server)
        manifest = json.loads((root / bk.BAKTFOLD_MANIFEST).read_text())
        manifest["files_table_sha256"] = "0" * 64
        (root / bk.BAKTFOLD_MANIFEST).write_text(json.dumps(manifest))
        assert "another pin" in bk.baktfold_asset_problems(root)["database"][0]

    def test_a_truncated_file_a_changed_file_and_a_missing_link_are_found(self, tmp_path, server):
        root = installed(tmp_path, server)
        (root / "dbA.index").write_bytes(b"x")
        assert "missing or changed" in bk.baktfold_asset_problems(root)["database"][0]
        (root / "dbA.index").write_bytes(b"i" * len(DB_FILES["dbA.index"]))
        assert bk.baktfold_asset_problems(root)["database"] == []  # same size: only the deep check sees it
        assert "does not match the pinned sha256" in bk.baktfold_asset_problems(root, deep=True)["database"][0]
        link = bk.snapshot_directory(root) / "config.json"
        link.unlink()
        assert "snapshot file missing" in bk.baktfold_asset_problems(root)["prostt5"][0]

    def test_refs_main_must_hold_the_commit(self, tmp_path, server):
        root = installed(tmp_path, server)
        (root / bk.PROSTT5_CACHE_DIR / "refs" / "main").write_text(COMMIT + "\n")
        assert "must hold the commit" in bk.baktfold_asset_problems(root)["prostt5"][0]

    def test_the_variable_naming_the_directory_is_named_in_the_message(self, tmp_path, tiny, monkeypatch):
        monkeypatch.setenv("FUNSUITE_BAKTFOLD_DIR", str(tmp_path / "chosen"))
        assert bk.baktfold_root() == (tmp_path / "chosen").resolve()
        assert "FUNSUITE_BAKTFOLD_DIR names this directory" in bk.baktfold_asset_problems()["database"][0]
        monkeypatch.delenv("FUNSUITE_BAKTFOLD_DIR")
        assert bk.baktfold_root().name == "baktfold" and bk.baktfold_root().parent.name == "third_party"

    def _fake_env(self, tmp_path: Path, foldseek: str = bk.FOLDSEEK_VERSION) -> Path:
        env = tmp_path / "env"
        (env / "bin").mkdir(parents=True)
        os.symlink(sys.executable, env / "bin" / "python")
        for name, body in (("baktfold", "#!/bin/sh\necho baktfold\n"), ("foldseek", f"#!/bin/sh\necho {foldseek}\n")):
            (env / "bin" / name).write_text(body)
            (env / "bin" / name).chmod(0o755)
        return env

    def test_without_the_variable_the_message_names_it_and_the_remedy(self, tmp_path, server, monkeypatch):
        root = installed(tmp_path, server)
        monkeypatch.setenv("FUNSUITE_BAKTFOLD_DIR", str(root))
        monkeypatch.delenv("FUNSUITE_BAKTFOLD_ENV", raising=False)
        status = bk.check_baktfold_health()
        assert status["ready"] is False and status["assets"] == {"database": True, "prostt5": True}
        assert "FUNSUITE_BAKTFOLD_ENV" in status["errors"][0] and "funsuite setup --tools baktfold" in status["errors"][0]

    def test_a_ready_environment_passes_and_a_wrong_version_names_the_pin(self, tmp_path, server, monkeypatch):
        root = installed(tmp_path, server)
        env = self._fake_env(tmp_path)
        monkeypatch.setenv("FUNSUITE_BAKTFOLD_DIR", str(root))
        monkeypatch.setenv("FUNSUITE_BAKTFOLD_ENV", str(env))
        monkeypatch.setattr(bk, "distribution_version", lambda _python, dist: bk.BAKTFOLD_PINNED_VERSIONS[dist])
        status = bk.check_baktfold_health()
        assert status["ready"] is True and status["errors"] == [] and status["versions"]["foldseek"] == "10.941cd33" and status["version"] == "0.4.0"
        monkeypatch.setattr(bk, "distribution_version", lambda _python, dist: "5.3.0" if dist == "transformers" else bk.BAKTFOLD_PINNED_VERSIONS[dist])
        status = bk.check_baktfold_health()
        assert status["ready"] is False and len(status["errors"]) == 1 and "transformers 5.3.0" in status["errors"][0] and "5.22.2 is pinned" in status["errors"][0]

    def test_another_foldseek_is_refused(self, tmp_path, server, monkeypatch):
        root = installed(tmp_path, server)
        monkeypatch.setenv("FUNSUITE_BAKTFOLD_DIR", str(root))
        monkeypatch.setenv("FUNSUITE_BAKTFOLD_ENV", str(self._fake_env(tmp_path, foldseek="9.427df8a")))
        monkeypatch.setattr(bk, "distribution_version", lambda _python, dist: bk.BAKTFOLD_PINNED_VERSIONS[dist])
        status = bk.check_baktfold_health()
        assert status["ready"] is False and "Foldseek 9.427df8a" in status["errors"][0] and "10.941cd33 is pinned" in status["errors"][0]

    def test_a_missing_program_is_a_failure(self, tmp_path, server, monkeypatch):
        root = installed(tmp_path, server)
        env = self._fake_env(tmp_path)
        (env / "bin" / "foldseek").unlink()
        monkeypatch.setenv("FUNSUITE_BAKTFOLD_DIR", str(root))
        monkeypatch.setenv("FUNSUITE_BAKTFOLD_ENV", str(env))
        status = bk.check_baktfold_health()
        assert status["ready"] is False and status["binaries"]["foldseek"] is False and status["binaries"]["baktfold"] is True

    def test_the_toolchain_names_the_database(self):
        from funsuite_bgc_np.toolchain import DATABASE_SOURCES

        (source,) = DATABASE_SOURCES["baktfold"]
        assert source.resolve()[1] == bk.BAKTFOLD_MANIFEST


# --------------------------------------------------------------------------------------------------------------------
# The run, on a stand-in baktfold


STANDIN = """#!{python}
import json, os, sys
args = sys.argv[1:]
command = args[0]
def option(name):
    return args[args.index(name) + 1]
with open(os.environ["STANDIN_LOG"], "a") as log:
    log.write(json.dumps({{"command": command, "args": args, "cwd": os.getcwd(), "path": os.environ["PATH"].split(os.pathsep)[0],
                           "env": {{k: os.environ.get(k) for k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HOME", "TMPDIR", "OMP_NUM_THREADS", "PYTHONPATH", "HF_TOKEN",
                                                                   "PYTHONDONTWRITEBYTECODE")}}}}) + "\\n")
if os.environ.get("STANDIN_FAIL") == command:
    print("boom: the model is not where it was expected")
    sys.exit(3)
if os.environ.get("STANDIN_SLEEP"):
    import time
    time.sleep(float(os.environ["STANDIN_SLEEP"]))
def fasta(path):
    out, name = {{}}, None
    for line in open(path):
        if line.startswith(">"):
            name = line[1:].split()[0]
            out[name] = ""
        else:
            out[name] += line.strip()
    return out
proteins = fasta(option("-i"))
if command == "proteins-predict":
    out = option("-o")
    os.makedirs(out, exist_ok=True)
    print("2026-11-12 09:00:00 | INFO | Beginning ProstT5 predictions on device(s): [" + repr(os.environ.get("STANDIN_DEVICE", "cpu")) + "]")
    with open(os.path.join(out, "baktfold_3di.fasta"), "w") as fh:
        for name, seq in proteins.items():
            fh.write(">" + name + "\\n" + "d" * (len(seq) - (1 if os.environ.get("STANDIN_SHORT") else 0)) + "\\n")
    open(os.path.join(out, "baktfold_prostT5_3di_mean_probabilities.csv"), "w").write("ID,mean\\n")
elif command == "proteins-compare":
    out = option("-o")
    os.makedirs(out, exist_ok=True)
    names = list(proteins)
    def row(query, target, bits, fident, evalue):
        return "\\t".join([query, target, str(bits), str(fident), evalue, "1", "50", str(len(proteins[query])), "3", "60", "200"]) + "\\n"
    with open(os.path.join(out, "foldseek_results_swissprot.tsv"), "w") as fh:
        for query in reversed(names):  # not in the input's order, and not best first
            fh.write(row(query, "AF-P00001-F1-model_v6", 200, 0.31, "1.2E-05"))
            fh.write(row(query, "AF-P00002-F1-model_v6", 450, 0.55, "3E-20"))
    with open(os.path.join(out, "foldseek_results_pdb.tsv"), "w") as fh:
        fh.write(row(names[0], "1abc-assembly1.cif.gz_A", 300, 0.2, "2e-09"))
    # no afdb_clusters and no cath table: a database with no hit writes none
"""


@pytest.fixture
def standin(tmp_path, monkeypatch):
    """A fake Baktfold environment (``baktfold`` and ``foldseek`` programs in its ``bin/``) and the asset check stubbed ready; returns ``(env, log file)``."""
    env = tmp_path / "env"
    (env / "bin").mkdir(parents=True)
    os.symlink(sys.executable, env / "bin" / "python")
    (env / "bin" / "baktfold").write_text(STANDIN.format(python=sys.executable))
    (env / "bin" / "foldseek").write_text("#!/bin/sh\necho 10.941cd33\n")
    for name in ("baktfold", "foldseek"):
        (env / "bin" / name).chmod((env / "bin" / name).stat().st_mode | stat.S_IXUSR)
    log = tmp_path / "standin.log"
    monkeypatch.setenv("FUNSUITE_BAKTFOLD_ENV", str(env))
    monkeypatch.setenv("STANDIN_LOG", str(log))
    monkeypatch.setenv("PYTHONPATH", "/should/not/reach/baktfold")
    monkeypatch.setenv("HF_TOKEN", "secret")
    monkeypatch.setattr(bk, "missing_baktfold_assets", lambda root=None, deep=False: [])
    monkeypatch.setattr(bk, "installed_versions", lambda: {"baktfold": "0.4.0", "pholdlib": "0.1.2", "torch": "2.14.1", "transformers": "5.22.2", "foldseek": "10.941cd33"})
    return env, log


PROTEINS = [("q1", "MKVLA" * 4), ("q2", "GGSAT" * 6), ("q3", "WWYYF" * 3)]


class TestTheRun:
    def test_it_runs_the_two_commands_on_the_cpu_with_the_options_written_out(self, tmp_path, standin):
        _env, log = standin
        run = bk.run_baktfold(PROTEINS, tmp_path / "work", fresh_limit(), threads=2, root=tmp_path / "root")
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        assert [c["command"] for c in calls] == ["proteins-predict", "proteins-compare"]
        predict, compare = (c["args"] for c in calls)
        assert "--cpu" in predict and "--gpus" not in predict and "--gpus" not in compare and "install" not in {predict[0], compare[0]}
        assert predict[predict.index("--batch-size") + 1] == "1" and predict[predict.index("--mask-threshold") + 1] == "25"
        assert compare[compare.index("-e") + 1] == "0.001" and compare[compare.index("-s") + 1] == "9.5" and compare[compare.index("--max-seqs") + 1] == "1000"
        assert "--keep-tmp-files" in compare and "--predictions-dir" in compare and "-f" in predict and "-f" in compare
        assert predict[predict.index("-t") + 1] == "2" and compare[compare.index("-d") + 1] == str((tmp_path / "root").resolve())
        assert run.device == "cpu" and run.queries == 3 and run.residues == sum(len(s) for _, s in PROTEINS) and set(run.seconds) == {"proteins-predict", "proteins-compare", "total"}

    def test_it_makes_no_request_and_leaks_nothing_of_the_callers_environment(self, tmp_path, standin):
        _env, log = standin
        bk.run_baktfold(PROTEINS, tmp_path / "work", fresh_limit(), threads=3, root=tmp_path / "root")
        for line in log.read_text().splitlines():
            call = json.loads(line)
            env = call["env"]
            assert env["HF_HUB_OFFLINE"] == "1" and env["TRANSFORMERS_OFFLINE"] == "1" and env["PYTHONDONTWRITEBYTECODE"] == "1"
            assert env["PYTHONPATH"] is None and env["HF_TOKEN"] is None and env["OMP_NUM_THREADS"] == "3"
            assert call["path"].endswith("/env/bin")
            assert env["HF_HOME"].startswith(str((tmp_path / "work").resolve())) and env["TMPDIR"].startswith(str((tmp_path / "work").resolve()))
        assert not (tmp_path / "work" / "scratch").exists()  # the scratch caches are removed after the run

    def test_a_relative_work_directory_works(self, tmp_path, standin, monkeypatch):
        monkeypatch.chdir(tmp_path)
        run = bk.run_baktfold(PROTEINS, Path("rel") / "work", fresh_limit(), threads=1, root=tmp_path / "root")
        assert run.predict_dir.is_absolute() and (tmp_path / "rel" / "work" / "input.faa").is_file()

    def test_the_hit_tables_are_read_sorted_and_a_database_with_no_hit_is_empty(self, tmp_path, standin):
        run = bk.run_baktfold(PROTEINS, tmp_path / "work", fresh_limit(), threads=1, root=tmp_path / "root")
        rows = run.hits["swissprot"]
        assert [r[0] for r in rows] == ["q1", "q1", "q2", "q2", "q3", "q3"]  # the input's order, not the file's
        assert [r[2] for r in rows[:2]] == ["450", "200"]  # best bit score first
        assert rows[0][:5] == ("q1", "AF-P00002-F1-model_v6", "450", "0.55", "3E-20")  # the text Foldseek wrote
        assert run.hits["afdbclusters"] == [] and run.hits["cath"] == [] and len(run.hits["pdb"]) == 1

    @pytest.mark.parametrize(
        ("variable", "value", "message"),
        [
            ("STANDIN_FAIL", "proteins-predict", "proteins-predict exited with 3"),
            ("STANDIN_FAIL", "proteins-compare", "proteins-compare exited with 3"),
            ("STANDIN_DEVICE", "mps", "must run on the CPU only"),
            ("STANDIN_SHORT", "1", "another length than the protein"),
        ],
    )
    def test_a_failure_is_one_error_with_the_end_of_the_log(self, tmp_path, standin, monkeypatch, variable, value, message):
        monkeypatch.setenv(variable, value)
        with pytest.raises(bk.BaktfoldError, match=message) as error:
            bk.run_baktfold(PROTEINS, tmp_path / "work", fresh_limit(), threads=1, root=tmp_path / "root")
        if variable == "STANDIN_FAIL":
            assert "boom: the model is not where it was expected" in str(error.value)

    def test_a_run_past_its_limit_is_killed(self, tmp_path, standin, monkeypatch):
        monkeypatch.setenv("STANDIN_SLEEP", "30")
        with pytest.raises(ToolTimeoutError):
            bk.run_baktfold(PROTEINS, tmp_path / "work", TimeLimit.fixed("baktfold", 0.4, "test"), threads=1, root=tmp_path / "root")

    def test_it_refuses_without_the_environment_the_assets_or_a_protein(self, tmp_path, standin, monkeypatch):
        with pytest.raises(bk.BaktfoldError, match="no protein"):
            bk.run_baktfold([], tmp_path / "work", fresh_limit(), root=tmp_path / "root")
        monkeypatch.setattr(bk, "missing_baktfold_assets", lambda root=None, deep=False: ["Baktfold is not installed: ..."])
        with pytest.raises(bk.BaktfoldError, match="Baktfold is not ready"):
            bk.run_baktfold(PROTEINS, tmp_path / "work", fresh_limit(), root=tmp_path / "root")
        monkeypatch.delenv("FUNSUITE_BAKTFOLD_ENV")
        with pytest.raises(bk.BaktfoldError, match="FUNSUITE_BAKTFOLD_ENV"):
            bk.run_baktfold(PROTEINS, tmp_path / "work", fresh_limit(), root=tmp_path / "root")

    def test_identifiers_must_be_ones_foldseek_keeps(self, tmp_path):
        for bad in ("sp|P1|X", "has space", "", "ünï"):
            with pytest.raises(bk.BaktfoldError, match="cannot be used"):
                bk.write_fasta([(bad, "MK")], tmp_path / "x.faa")
        with pytest.raises(bk.BaktfoldError, match="used twice"):
            bk.write_fasta([("a", "MK"), ("a", "MK")], tmp_path / "x.faa")
        with pytest.raises(bk.BaktfoldError, match="no sequence"):
            bk.write_fasta([("a", "")], tmp_path / "x.faa")
        bk.write_fasta([("SSB000003.1_g00020", "MK"), ("a" * 64, "MK"), ("x:y-z_1.2", "MK")], tmp_path / "ok.faa")

    def test_a_malformed_hit_table_is_an_error_never_a_guess(self, tmp_path):
        table = tmp_path / "t.tsv"
        order = {"q1": 0}
        table.write_text("q1\tt\t100\n")
        with pytest.raises(bk.BaktfoldError, match="3 column"):
            bk.read_hit_table(table, order)
        table.write_text("other\tt\t100\t0.2\t1e-5\t1\t5\t9\t1\t5\t9\n")
        with pytest.raises(bk.BaktfoldError, match="not one of the 1 proteins"):
            bk.read_hit_table(table, order)
        table.write_text("q1\tt\tx\t0.2\t1e-5\t1\t5\t9\t1\t5\t9\n")
        with pytest.raises(bk.BaktfoldError, match="does not parse"):
            bk.read_hit_table(table, order)


class TestTheCommand:
    def test_it_writes_the_tables_the_record_and_baktfolds_own_files(self, tmp_path, standin):
        identities = {"q1": (("tag1", "tag1b"), ("BGC_001",)), "q2": (("tag2",), ())}
        record = bk.run_baktfold_command(PROTEINS, tmp_path / "out", fresh_limit(), threads=2, identities=identities, root=tmp_path / "root")
        out = tmp_path / "out"
        assert sorted(p.name for p in out.iterdir()) == sorted(
            ["baktfold.json", "baktfold.tsv", "raw", *(f"baktfold_hits_{d}.tsv" for d in bk.BAKTFOLD_DATABASES)]
        )
        rows = list(csv.DictReader((out / "baktfold.tsv").open(), delimiter="\t"))
        assert list(rows[0]) == list(bk.STANDALONE_COLUMNS) and [r["query"] for r in rows] == ["q1", "q2", "q3"]
        assert (rows[0]["locus_tags"], rows[0]["bgc_ids"], rows[0]["hits_swissprot"], rows[0]["hits_pdb"], rows[0]["hits_cath"]) == ("tag1;tag1b", "BGC_001", "2", "1", "0")
        assert (rows[2]["locus_tags"], rows[2]["hits_pdb"]) == ("", "0")
        header, *lines = (out / "baktfold_hits_swissprot.tsv").read_text().splitlines()
        assert header.split("\t") == list(bk.HIT_COLUMNS) and len(lines) == 6 and lines[0].startswith("q1\tAF-P00002-F1-model_v6\t450")
        assert (out / "baktfold_hits_cath.tsv").read_text().splitlines() == ["\t".join(bk.HIT_COLUMNS)]
        assert (out / "raw" / "compare" / "foldseek_results_swissprot.tsv").is_file() and (out / "raw" / "predict" / "baktfold_3di.fasta").is_file()
        assert json.loads((out / "baktfold.json").read_text()) == record

    def test_the_record_states_versions_database_device_options_and_that_no_label_is_transferred(self, tmp_path, standin):
        record = bk.run_baktfold_command(PROTEINS, tmp_path / "out", fresh_limit(), threads=2, root=tmp_path / "root")
        assert record["tool_version"] == "0.4.0" and record["method"] == "upstream:baktfold@0.4.0"
        assert record["versions"] == {"baktfold": "0.4.0", "pholdlib": "0.1.2", "torch": "2.14.1", "transformers": "5.22.2", "foldseek": "10.941cd33"}
        assert record["database"]["release"] == "0.2.0" and record["database"]["zenodo_record"] == "23966802" and record["database"]["licence"] == "CC BY 4.0"
        assert record["prostt5"] == {"model": "Rostlab/ProstT5_fp16", "commit": COMMIT, "device": "cpu", "precision": "fp32 (full precision on the CPU)"}
        assert record["options"] == TOOL_DEFAULTS["baktfold"] and record["threads"] == 2 and record["databases"] == list(bk.BAKTFOLD_DATABASES)
        assert record["hit_columns"] == list(bk.HIT_COLUMNS) and record["queries"] == 3 and record["queries_with_a_hit"] == 3
        assert record["hit_tables"]["swissprot"] == {"file": "baktfold_hits_swissprot.tsv", "baktfold_file": "raw/compare/foldseek_results_swissprot.tsv", "rows": 6, "queries_with_hit": 3}
        assert record["hit_tables"]["pdb"]["queries_with_hit"] == 1 and record["hit_tables"]["afdbclusters"]["rows"] == 0
        assert record["label_transfer"].startswith("none") and record["level_hint"] is None and record["network"].startswith("none")
        assert "--cpu" in record["commands"]["proteins-predict"] and record["wall_time_s"]["total"] >= 0

    def test_a_second_run_replaces_the_first_and_writes_the_same_tables(self, tmp_path, standin):
        out = tmp_path / "out"
        bk.run_baktfold_command(PROTEINS, out, fresh_limit(), threads=1, root=tmp_path / "root")
        first = {p.name: p.read_bytes() for p in out.glob("baktfold_hits_*.tsv")} | {"tsv": (out / "baktfold.tsv").read_bytes()}
        bk.run_baktfold_command(PROTEINS, out, fresh_limit(), threads=1, root=tmp_path / "root")
        assert first == {p.name: p.read_bytes() for p in out.glob("baktfold_hits_*.tsv")} | {"tsv": (out / "baktfold.tsv").read_bytes()}


# --------------------------------------------------------------------------------------------------------------------
# The command line, the adapter and the wiring


class TestTheCommandLine:
    def test_the_commands_parse(self):
        from funsuite_bgc_np.cli import build_parser

        parser = build_parser()
        args = parser.parse_args(["baktfold", "--fasta", "p.faa", "-o", "out", "--cpus", "3", "--timeout-min", "9"])
        assert (args.command, args.fasta, args.output_dir, args.cpus, args.timeout_min) == ("baktfold", "p.faa", "out", 3, 9.0)
        assert parser.parse_args(["baktfold", "results/S1"]).timeout_min == TOOL_TIMEOUTS_MIN["baktfold"]
        assert parser.parse_args(["bootstrap-baktfold", "--from-dir", "db"]).baktfold_from_dir == "db"
        assert parser.parse_args(["setup", "--tools", "baktfold", "--baktfold-from-dir", "db"]).baktfold_from_dir == "db"
        assert parser.parse_args(["setup"]).baktfold_from_dir is None
        assert not [o for a in parser._subparsers._group_actions[0].choices["baktfold"]._actions for o in a.option_strings if "gpu" in o or "device" in o]  # no GPU option

    def test_it_needs_one_input_and_an_output_for_a_fasta(self, tmp_path):
        from funsuite_bgc_np import cli

        faa = tmp_path / "p.faa"
        faa.write_text(">a\nMKV\n")
        for argv in (["baktfold"], ["baktfold", str(tmp_path), "--fasta", str(faa)], ["baktfold", "--fasta", str(faa)]):
            with pytest.raises(SystemExit) as error:
                cli.main([*argv, "--log-dir", str(tmp_path / "logs")])
            assert error.value.code == 2

    def test_a_fasta_run_reads_the_proteins_checks_the_preflight_and_prints_the_summary(self, tmp_path, monkeypatch, capsys):
        from funsuite_bgc_np import cli

        faa = tmp_path / "p.faa"
        faa.write_text(">q1 first\nMKVLA\n>q2\nGGSAT\n")
        seen: dict[str, Any] = {}
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, **kwargs: seen.setdefault("ready", (tool, kwargs.get("auto_download"))))

        def fake_command(proteins, out_dir, limit, **kwargs):  # noqa: ANN001, ANN202
            seen.update(proteins=list(proteins), out=out_dir, minutes=limit.minutes, kwargs=kwargs)
            tables = {d: {"rows": 3, "queries_with_hit": 1} for d in bk.BAKTFOLD_DATABASES}
            return {
                "queries_with_a_hit": 1, "queries": 2, "databases": list(bk.BAKTFOLD_DATABASES), "hit_tables": tables, "tool_version": "0.4.0",
                "database": {"release": "0.2.0"}, "prostt5": {"device": "cpu"}, "wall_time_s": {"total": 1.5},
            }  # fmt: skip

        monkeypatch.setattr(cli, "run_baktfold_command", fake_command)
        cli.main(["baktfold", "--fasta", str(faa), "-o", str(tmp_path / "out"), "--cpus", "2", "--timeout-min", "7", "--log-dir", str(tmp_path / "logs")])
        assert seen["ready"] == ("baktfold", False) and seen["proteins"] == [("q1", "MKVLA"), ("q2", "GGSAT")] and seen["minutes"] == 7.0
        assert seen["out"] == (tmp_path / "out").resolve() and seen["kwargs"]["threads"] == 2 and seen["kwargs"]["identities"] is None
        assert "baktfold: 1 of 2 protein(s) have a hit" in capsys.readouterr().out

    def test_the_adapter_runs_funsuite_baktfold(self, tmp_path):
        sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
        try:
            from adapters.baktfold import BaktfoldAdapter
            from factory import ToolAdapterFactory
        finally:
            sys.path.pop(0)
        assert ToolAdapterFactory.get_adapter("baktfold").__class__ is BaktfoldAdapter
        calls: list[list[str]] = []
        adapter = BaktfoldAdapter()
        adapter._execute_command = lambda cmd, log_file=None: calls.append(list(cmd))  # type: ignore[method-assign]
        out = adapter.run(Path("results/S/consolidated/fungi_bgc_consolidated.json"), tmp_path / "o", threads=3, log_file=tmp_path / "l.log")
        assert out == tmp_path / "o" / "baktfold.json"
        assert calls[0][:3] == ["funsuite", "baktfold", "results/S/consolidated/fungi_bgc_consolidated.json"] and "--cpus" in calls[0] and "--log-dir" in calls[0]
        adapter.run(Path("p.faa"), tmp_path / "o2", threads=1, log_file=tmp_path / "l.log")
        assert calls[1][:4] == ["funsuite", "baktfold", "--fasta", "p.faa"]


# --------------------------------------------------------------------------------------------------------------------
# Integration: the pins against the installed Baktfold (skips naming what is missing)


@pytest.mark.integration
class TestTheInstalledPackage:
    def test_the_tables_equal_baktfolds_own_names_and_md5s(self, tmp_path):
        import subprocess

        env = os.environ.get("FUNSUITE_BAKTFOLD_ENV")
        if not env:
            pytest.skip("FUNSUITE_BAKTFOLD_ENV is not set (funsuite setup --tools baktfold creates the helper environment)")
        probe = (
            "import json; from baktfold.databases import db; from pholdlib.databases import prostt5; "
            "print(json.dumps({'names': db.BAKTFOLD_DB_NAMES, 'md5': db.VERSION_DICTIONARY['0.2.0']['md5'], 'url': db.VERSION_DICTIONARY['0.2.0']['db_url'], "
            "'blobs': prostt5.PROSTT5_MD5_DICTIONARY}))"
        )
        python = Path(env) / "bin" / "python"
        result = subprocess.run([str(python), "-I", "-B", "-c", probe], capture_output=True, text=True, check=True)
        found = json.loads(result.stdout)
        assert sorted(found["names"] + VERSION_FILES) == sorted(bk.database_pins())
        assert found["md5"] == [bk.TARBALL.md5] and found["url"] == bk.TARBALL.url
        assert found["blobs"]["blobs"] == PROSTT5_BLOBS and found["blobs"]["refs"]["main"] == PROSTT5_REFS_MD5
