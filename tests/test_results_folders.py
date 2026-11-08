"""T759: the Home page opens a folder of results that is already on this machine.

``server/results_folders.py`` finds the samples in a folder, checks that this version can load each, remembers the folder and answers
``GET /api/results/folders``, ``POST /api/results/folders`` and ``POST /api/results/folders/remove``; a sample of an opened folder is named
``<folder id>/<name>`` in every endpoint that takes a sample. Every tree is built here (layout 1, layout 2, a Gene Prediction sample, a
whole genome, a tree from before the five steps, a report the contract refuses): a few JSON files, no tool, well under a second each.
"""

from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from gene_prediction_testkit import complete_report
from test_annotation_rows_endpoint import BGC, ENDPOINT, _tree

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.server import FunSuiteHTTPServer, FunSuiteServerHandler, JobManager, results_folders
from funsuite_bgc_np.server.annotation_exports import EXPORT_FLAT_FILES
from funsuite_bgc_np.server.results_folders import (
    FOLDERS_FILE,
    KIND_BAD_NAME,
    KIND_DUPLICATE_NAME,
    KIND_NO_REPORT,
    KIND_OLDER_VERSION,
    KIND_UNREADABLE,
    FolderRefused,
    ResultsFolders,
    SampleKey,
    check_sample,
    forget_registry,
    parse_sample_key,
    real_directory,
    registry_for,
    scan_folder,
)

FLAT_EXPORT = next(iter(EXPORT_FLAT_FILES))

# --------------------------------------------------------------------------- trees built in the test


def _dataset(name: str, organism: str = "Aspergillus fumigatus", *, bgcs: list[dict[str, Any]] | None = None, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"sample_id": name, "organism": organism, "strain": "S1", "created_at": "2026-11-07T00:00:00Z", "bgcs": bgcs or [], "metadata": metadata or {}}


def layout1(root: Path, name: str, organism: str = "Aspergillus fumigatus") -> Path:
    """A whole-genome sample written before the lettered folders: ``consolidated/fungi_bgc_consolidated.json``."""
    sample = root / name
    (sample / "consolidated").mkdir(parents=True)
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(_dataset(name, organism)), encoding="utf-8")
    return sample


def layout2(root: Path, name: str, organism: str = "Penicillium rubens") -> Path:
    """A sample in the lettered layout (T612): the BGC Mining report is ``c_step1_bgc_mining/bgc_mining.json``."""
    sample = root / name
    (sample / "c_step1_bgc_mining").mkdir(parents=True)
    (sample / "c_step1_bgc_mining" / "bgc_mining.json").write_text(json.dumps(_dataset(name, organism)), encoding="utf-8")
    return sample


def starship(root: Path, name: str) -> Path:
    """A Gene Prediction sample: the input is Gene Prediction's output and its report sits beside BGC Mining's."""
    sample = root / name
    (sample / "c_step1_bgc_mining").mkdir(parents=True)
    (sample / "b_step0_gene_prediction").mkdir()
    dataset = _dataset(name, "Fusarium synthetic", metadata={"input_from_step": "gene_prediction"})
    (sample / "c_step1_bgc_mining" / "bgc_mining.json").write_text(json.dumps(dataset), encoding="utf-8")
    (sample / "b_step0_gene_prediction" / "gene_prediction.json").write_text(complete_report().model_dump_json(), encoding="utf-8")
    return sample


def pre_five_step(root: Path, name: str) -> Path:
    """A tree whose Chemical Structure report is under the name the five-step renumbering replaced."""
    sample = layout1(root, name)
    old_report = step_reports.PRE_FIVE_STEP_REPORTS[step_reports.CHEMICAL_STRUCTURE][0]  # the name the five-step renumbering replaced
    (sample / old_report).parent.mkdir()
    (sample / old_report).write_text("{}", encoding="utf-8")
    return sample


def broken_annotate(root: Path, name: str) -> Path:
    """A tree whose BGC Annotate report breaks the current data contract.

    A JSON list, not an object: pydantic gives one error for it, worded the same by every pydantic release the environments
    carry, so the reason the web fixture records does not depend on the order in which a release lists several errors."""
    sample = layout1(root, name)
    (sample / "bgc_annotate").mkdir()
    (sample / step_reports.BGC_ANNOTATE_REPORT).write_text("[]", encoding="utf-8")
    return sample


def no_mining_report(root: Path, name: str) -> Path:
    """A tree that holds a Gene Prediction report and no BGC Mining report."""
    sample = root / name
    (sample / "gene_prediction").mkdir(parents=True)
    (sample / step_reports.GENE_PREDICTION_REPORT).write_text(complete_report().model_dump_json(), encoding="utf-8")
    return sample


def snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


# --------------------------------------------------------------------------- the server


def _start(tmp_path: Path, host: str = "127.0.0.1"):
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir(exist_ok=True)
    (dist_dir / "index.html").write_text("<html></html>", encoding="utf-8")
    results_dir = tmp_path / "results"
    results_dir.mkdir(exist_ok=True)
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(exist_ok=True)
    jm = JobManager()

    def handler(*args, **kwargs):
        return FunSuiteServerHandler(*args, dist_dir=dist_dir, results_dir=results_dir, upload_dir=upload_dir, job_manager=jm, **kwargs)

    httpd = FunSuiteHTTPServer((host, 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}", results_dir, upload_dir


@pytest.fixture
def server(tmp_path):
    httpd, base, results_dir, upload_dir = _start(tmp_path)
    yield base, results_dir, upload_dir
    httpd.shutdown()
    httpd.server_close()
    forget_registry(upload_dir)


def _call(url: str, body: Any = None, headers: dict[str, str] | None = None, method: str | None = None) -> tuple[int, Any, Any]:
    data = None
    sent = dict(headers or {})
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        sent.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, headers=sent, method=method)
    try:
        response = urllib.request.urlopen(request)
    except urllib.error.HTTPError as err:
        response = err
    with response:
        raw = response.read()
        return response.getcode(), (json.loads(raw.decode("utf-8")) if response.headers.get_content_type() == "application/json" else raw), response.headers


def _open(base: str, path: Path | str) -> tuple[int, Any]:
    status, body, _ = _call(f"{base}/api/results/folders", {"path": str(path)})
    return status, body


def _folders(base: str) -> list[dict[str, Any]]:
    status, body, _ = _call(f"{base}/api/results/folders")
    assert status == 200, body
    return body["folders"]


def _key(folder: dict[str, Any], name: str) -> str:
    return f"{folder['id']}/{name}"


def _samples(base: str) -> list[dict[str, Any]]:
    return _call(f"{base}/api/samples")[1]["samples"]


# --------------------------------------------------------------------------- the key of a sample


class TestTheKeyOfASample:
    FOLDER = "0123456789ab"

    def test_a_plain_name_is_the_servers_own_sample_and_a_folder_key_names_the_folder(self):
        assert parse_sample_key("SSB000004.1") == SampleKey("SSB000004.1", None, "SSB000004.1")
        assert parse_sample_key(f"{self.FOLDER}/SSB000004.1") == SampleKey(f"{self.FOLDER}/SSB000004.1", self.FOLDER, "SSB000004.1")

    @pytest.mark.parametrize(
        "raw",
        [
            "", ".", "..", ".hidden", " sample", "sample ", "a\\b", "a\x00b", "a\nb", None, 3,
            "../x", "x/../y", "/x", "x/", "0123456789ab/", "0123456789ab/.", "0123456789ab/..", "0123456789ab/.hidden",
            "0123456789ab/a/b", "0123456789ab//x", "0123456789a/x", "0123456789abc/x", "0123456789AB/x", "0123456789ag/x", "../0123456789ab/x",
        ],
    )
    def test_anything_else_is_no_key(self, raw):
        assert parse_sample_key(raw) is None

    def test_a_mutant_that_reads_the_key_more_loosely_fails_the_oracle(self):
        """The oracle above, run on four readers that each lose one rule: every one is seen."""

        def oracle(parse) -> bool:
            good = parse(f"{self.FOLDER}/x") is not None and parse("x") is not None
            bad = [parse(raw) for raw in (" x", "../x", "x/..", "0123456789ab/..", "0123456789ab/a/b", "0123456789AB/x", "0123456789a/x", "0123456789ab/.hidden", "0123456789ab/ x")]
            return good and all(result is None for result in bad)

        assert oracle(parse_sample_key)

        def no_name_check(raw):  # forgets plain_name on the name part
            folder, _, name = str(raw).partition("/")
            return SampleKey(raw, folder, name) if "/" in str(raw) and len(folder) == 12 else parse_sample_key(raw)

        def any_hex_length(raw):  # accepts any folder id length
            folder, _, name = str(raw).partition("/")
            return parse_sample_key(f"{self.FOLDER}/{name}") if "/" in str(raw) and folder else parse_sample_key(raw)

        def upper_case_ids(raw):  # accepts upper-case ids
            return parse_sample_key(str(raw).lower()) if "/" in str(raw) else parse_sample_key(raw)

        def strips_whitespace(raw):  # trims what plain_name refuses
            return parse_sample_key(str(raw).replace("/ ", "/").strip())

        for mutant in (no_name_check, any_hex_length, upper_case_ids, strips_whitespace):
            assert not oracle(mutant), mutant.__name__


# --------------------------------------------------------------------------- finding the samples


class TestFindingTheSamples:
    def test_a_sample_tree_is_told_by_its_reports_in_either_layout_and_is_not_entered(self, tmp_path):
        folder = tmp_path / "batch"
        layout1(folder, "G1")
        layout2(folder, "G2")
        starship(folder, "S1")
        (folder / "G1" / "nested").mkdir()
        layout1(folder / "G1" / "nested", "INSIDE")  # inside a sample tree: never looked at
        scan = scan_folder(folder)
        assert [s.name for s in scan.samples] == ["G1", "G2", "S1"]
        assert all(s.loadable for s in scan.samples)
        assert [s.relative for s in scan.samples] == ["G1", "G2", "S1"]
        assert scan.samples[1].organism == "Penicillium rubens" and scan.samples[2].organism == "Fusarium synthetic"

    def test_the_folder_itself_is_the_sample_when_it_is_a_results_tree(self, tmp_path):
        sample = layout2(tmp_path, "GCF_1")
        scan = scan_folder(sample)
        assert [(s.name, s.relative) for s in scan.samples] == [("GCF_1", ".")]

    def test_a_batch_folder_holds_its_samples_two_levels_down(self, tmp_path):
        batch = tmp_path / "starbase-batch"
        for name in ("SSB000001.1", "SSB000002.1"):
            starship(batch / "results", name)
        (batch / "uploads" / "SSB000001.1").mkdir(parents=True)
        (batch / "uploads" / "SSB000001.1" / "SSB000001.1.gbk").write_text("LOCUS", encoding="utf-8")
        (batch / "status.tsv").write_text("x\n", encoding="utf-8")
        scan = scan_folder(batch)
        assert [s.relative for s in scan.samples] == ["results/SSB000001.1", "results/SSB000002.1"]

    def test_the_depth_cap_stops_the_descent(self, tmp_path, monkeypatch):
        folder = tmp_path / "deep"
        layout1(folder / "a" / "b" / "c", "TOO_DEEP")  # four levels below the folder
        layout1(folder / "a" / "b", "JUST_IN")  # three levels below it
        assert [s.name for s in scan_folder(folder).samples] == ["JUST_IN"]
        monkeypatch.setattr(results_folders, "MAX_SCAN_DEPTH", 4)
        assert sorted(s.name for s in scan_folder(folder).samples) == ["JUST_IN", "TOO_DEEP"]

    def test_the_sample_cap_says_so_and_keeps_what_it_found(self, tmp_path, monkeypatch):
        for name in ("S1", "S2", "S3"):
            layout1(tmp_path / "f", name)
        monkeypatch.setattr(results_folders, "MAX_SCAN_SAMPLES", 2)
        scan = scan_folder(tmp_path / "f")
        assert [s.name for s in scan.samples] == ["S1", "S2"]
        assert scan.note and "2 samples" in scan.note and "narrower folder" in scan.note

    def test_the_directory_cap_says_so(self, tmp_path, monkeypatch):
        for index in range(5):
            (tmp_path / "f" / f"d{index}").mkdir(parents=True)
        monkeypatch.setattr(results_folders, "MAX_SCAN_DIRECTORIES", 3)
        scan = scan_folder(tmp_path / "f")
        assert scan.directories == 3 and scan.note and "3 directories" in scan.note

    def test_the_time_cap_says_so(self, tmp_path):
        for name in ("S1", "S2", "S3"):
            layout1(tmp_path / "f", name)
        ticks = iter(range(0, 1000, 40))  # 40 s per look at the clock: the second directory is past the 60 s limit
        scan = scan_folder(tmp_path / "f", clock=lambda: float(next(ticks)))
        assert scan.note and "60 s" in scan.note and len(scan.samples) < 3

    def test_no_link_is_followed_and_a_hidden_directory_is_not_looked_in(self, tmp_path):
        outside = tmp_path / "outside"
        layout1(outside, "OUTSIDE")
        folder = tmp_path / "f"
        layout1(folder, "REAL")
        (folder / "link").symlink_to(outside / "OUTSIDE", target_is_directory=True)
        layout1(folder / ".hidden", "HIDDEN")
        assert [s.name for s in scan_folder(folder).samples] == ["REAL"]

    def test_a_folder_with_nothing_in_it_has_no_sample(self, tmp_path):
        (tmp_path / "empty" / "x").mkdir(parents=True)
        (tmp_path / "empty" / "notes.txt").write_text("hello", encoding="utf-8")
        scan = scan_folder(tmp_path / "empty")
        assert scan.samples == [] and scan.note is None


# --------------------------------------------------------------------------- a sample that cannot be loaded


class TestASampleThatCannotBeLoaded:
    def test_a_tree_from_before_the_five_steps_says_it_was_written_by_an_older_version(self, tmp_path):
        organism, strain, problem, kind = check_sample(pre_five_step(tmp_path, "OLD"))
        assert kind == KIND_OLDER_VERSION
        assert problem.startswith("Written by an older FunSuite-BGC-NP") and "predates the five-step layout" in problem and "re-run" in problem

    def test_the_version_the_tree_records_is_named(self, tmp_path):
        sample = pre_five_step(tmp_path, "OLD")
        (sample / "results_manifest.json").write_text(json.dumps({"layout_version": 1, "funsuite_version": "0.1.0"}), encoding="utf-8")
        assert check_sample(sample)[2].startswith("Written by FunSuite-BGC-NP 0.1.0:")
        (sample / "results_manifest.json").write_text(json.dumps({"funsuite_version": "not_available"}), encoding="utf-8")
        assert check_sample(sample)[2].startswith("Written by an older FunSuite-BGC-NP:")

    def test_a_report_the_contract_refuses_says_why_and_is_not_loaded(self, tmp_path):
        sample = broken_annotate(tmp_path, "BROKEN")
        organism, strain, problem, kind = check_sample(sample)
        assert kind == KIND_UNREADABLE and organism == ""
        assert "cannot read its results" in problem and "BGC Annotate" in problem and str(sample) not in problem
        assert "errors.pydantic.dev" not in problem and len(problem) < 520

    def test_a_dataset_that_is_not_json_is_not_loaded(self, tmp_path):
        sample = layout1(tmp_path, "CUT")
        (sample / step_reports.BGC_MINING_REPORT).write_text('{"bgcs": [', encoding="utf-8")
        assert check_sample(sample)[3] == KIND_UNREADABLE

    def test_a_tree_with_no_bgc_mining_report_is_listed_with_that_reason(self, tmp_path):
        assert check_sample(no_mining_report(tmp_path, "PARTIAL"))[3] == KIND_NO_REPORT

    def test_a_readable_tree_loads_and_names_its_organism(self, tmp_path):
        assert check_sample(layout1(tmp_path, "OK", "Aspergillus nidulans")) == ("Aspergillus nidulans", "S1", None, None)
        assert check_sample(starship(tmp_path, "SS"))[2:] == (None, None)

    def test_the_names_a_request_cannot_carry_and_a_second_sample_of_a_name_are_listed_and_not_loaded(self, tmp_path):
        folder = tmp_path / "f"
        layout1(folder / "one", "SAME")
        layout1(folder / "two", "SAME")
        scan = scan_folder(folder)
        by_relative = {s.relative: s for s in scan.samples}
        assert by_relative["one/SAME"].loadable
        assert by_relative["two/SAME"].kind == KIND_DUPLICATE_NAME and "one/SAME" not in by_relative["two/SAME"].problem
        assert "two/SAME" in by_relative["two/SAME"].problem
        sample = layout1(tmp_path, "x")
        renamed = sample.rename(tmp_path / "plain")
        assert scan_folder(renamed).samples[0].name == "plain"
        odd = layout1(tmp_path / "g", "ok")
        odd.rename(tmp_path / "g" / "bad\nname")
        assert scan_folder(tmp_path / "g").samples[0].kind == KIND_BAD_NAME

    def test_a_check_that_ignores_the_old_tree_or_the_bad_report_fails_the_oracle(self, tmp_path, monkeypatch):
        """Two mutants of ``check_sample``: it forgets the pre-five-step test, and it forgets that a merge failure is a failure."""

        runs = iter(range(10))

        def oracle() -> bool:
            root = tmp_path / f"run{next(runs)}"
            old = check_sample(pre_five_step(root, "OLD"))
            bad = check_sample(broken_annotate(root, "BAD"))
            good = check_sample(layout1(root, "GOOD"))
            return old[3] == KIND_OLDER_VERSION and bad[3] == KIND_UNREADABLE and good[2] is None

        assert oracle()
        monkeypatch.setattr(results_folders, "pre_five_step_problem", lambda *args, **kwargs: None)
        assert not oracle()
        monkeypatch.undo()
        original = results_folders.load_merged_dataset

        def ignores_failures(path):
            enrichment = original(path)
            enrichment.failures = []
            return enrichment

        monkeypatch.setattr(results_folders, "load_merged_dataset", ignores_failures)
        assert not oracle()


# --------------------------------------------------------------------------- the path


class TestThePath:
    def test_a_path_is_made_absolute_with_the_home_expanded_and_links_followed(self, tmp_path, monkeypatch):
        real = tmp_path / "real"
        real.mkdir()
        (tmp_path / "link").symlink_to(real, target_is_directory=True)
        monkeypatch.setenv("HOME", str(tmp_path))
        assert real_directory(str(tmp_path / "link")) == real.resolve()
        assert real_directory("~/real") == real.resolve()
        monkeypatch.chdir(tmp_path)
        assert real_directory("real/../real") == real.resolve()

    @pytest.mark.parametrize(
        ("text", "status"),
        [(None, 400), ("", 400), ("   ", 400), ("a\x00b", 400), ("x" * 5000, 400), (3, 400), ({"a": 1}, 400)],
    )
    def test_not_a_path_is_refused(self, text, status):
        with pytest.raises(FolderRefused) as caught:
            real_directory(text)
        assert caught.value.status == status

    def test_a_missing_path_and_a_file_are_refused_with_their_sentence(self, tmp_path):
        with pytest.raises(FolderRefused) as missing:
            real_directory(str(tmp_path / "nope"))
        assert missing.value.status == 404 and "does not exist" in missing.value.message
        (tmp_path / "file.txt").write_text("x", encoding="utf-8")
        with pytest.raises(FolderRefused) as file:
            real_directory(str(tmp_path / "file.txt"))
        assert file.value.status == 400 and "is a file" in file.value.message

    @pytest.mark.skipif(os.geteuid() == 0, reason="root reads every directory")
    def test_a_folder_the_server_cannot_read_is_refused(self, tmp_path):
        locked = tmp_path / "locked"
        locked.mkdir()
        locked.chmod(0)
        try:
            with pytest.raises(FolderRefused) as caught:
                real_directory(str(locked))
            assert caught.value.status == 403
        finally:
            locked.chmod(0o700)

    def test_two_paths_to_one_folder_are_one_folder(self, tmp_path):
        layout1(tmp_path / "f", "S")
        (tmp_path / "alias").symlink_to(tmp_path / "f", target_is_directory=True)
        registry = ResultsFolders(tmp_path)
        first, refreshed, _ = registry.open(str(tmp_path / "f"))
        second, again, _ = registry.open(str(tmp_path / "alias"))
        assert first["id"] == second["id"] and not refreshed and again
        assert len(registry.listing()) == 1


# --------------------------------------------------------------------------- the registry and its file


class TestTheRegistry:
    def test_an_opened_folder_is_remembered_in_a_versioned_file_and_read_again_by_a_new_server(self, tmp_path):
        layout1(tmp_path / "f", "S1")
        uploads = tmp_path / "uploads"
        uploads.mkdir()
        registry = registry_for(uploads)
        view, _, warning = registry.open(str(tmp_path / "f"))
        assert warning is None and view["sample_count"] == 1
        saved = json.loads((uploads / FOLDERS_FILE).read_text(encoding="utf-8"))
        assert saved["version"] == 1 and [f["path"] for f in saved["folders"]] == [str((tmp_path / "f").resolve())]
        assert not list(uploads.glob("*.tmp")), "the write is atomic: no temporary file is left"
        forget_registry(uploads)  # a restart
        again = registry_for(uploads)
        assert [f["id"] for f in again.listing()] == [view["id"]]
        assert again.sample(view["id"], "S1") is not None
        forget_registry(uploads)

    def test_a_remembered_folder_that_is_gone_is_listed_as_missing_and_is_not_loaded(self, tmp_path):
        import shutil

        layout1(tmp_path / "f", "S1")
        uploads = tmp_path / "uploads"
        uploads.mkdir()
        registry = registry_for(uploads)
        view, _, _ = registry.open(str(tmp_path / "f"))
        forget_registry(uploads)
        shutil.rmtree(tmp_path / "f")
        again = registry_for(uploads)
        [folder] = again.listing()
        assert folder["state"] == "missing" and folder["samples"] == [] and "not loaded" in folder["message"]
        assert again.sample(view["id"], "S1") is None
        assert again.samples() == []
        forget_registry(uploads)

    def test_a_remembered_folder_is_scanned_when_first_asked_for_not_at_start(self, tmp_path, monkeypatch):
        layout1(tmp_path / "f", "S1")
        uploads = tmp_path / "uploads"
        uploads.mkdir()
        registry_for(uploads).open(str(tmp_path / "f"))
        forget_registry(uploads)
        calls = []
        real = results_folders.scan_folder
        monkeypatch.setattr(results_folders, "scan_folder", lambda *a, **k: calls.append(a) or real(*a, **k))
        again = registry_for(uploads)
        assert calls == []
        again.listing()
        again.listing()
        assert len(calls) == 1, "one scan, remembered"
        forget_registry(uploads)

    @pytest.mark.parametrize("content", ["not json", "[]", '{"version": 2, "folders": []}', '{"version": 1, "folders": 3}', ""])
    def test_a_file_that_is_not_this_schema_is_ignored_and_replaced_by_the_next_save(self, tmp_path, content):
        (tmp_path / FOLDERS_FILE).write_text(content, encoding="utf-8")
        layout1(tmp_path / "f", "S1")
        registry = ResultsFolders(tmp_path)
        assert registry.listing() == []
        registry.open(str(tmp_path / "f"))
        assert json.loads((tmp_path / FOLDERS_FILE).read_text(encoding="utf-8"))["version"] == 1

    def test_a_relative_or_malformed_remembered_path_is_not_read(self, tmp_path):
        (tmp_path / FOLDERS_FILE).write_text(json.dumps({"version": 1, "folders": [{"path": "relative/x"}, {"path": 3}, "text", {"path": ""}]}), encoding="utf-8")
        assert ResultsFolders(tmp_path).listing() == []

    def test_remove_forgets_the_entry_and_touches_no_file_of_the_folder(self, tmp_path):
        layout1(tmp_path / "f", "S1")
        before = snapshot(tmp_path / "f")
        registry = ResultsFolders(tmp_path)
        view, _, _ = registry.open(str(tmp_path / "f"))
        assert registry.remove(view["id"]) is True
        assert registry.remove(view["id"]) is False and registry.remove(None) is False and registry.remove("../x") is False
        assert registry.listing() == [] and snapshot(tmp_path / "f") == before
        assert json.loads((tmp_path / FOLDERS_FILE).read_text(encoding="utf-8"))["folders"] == []

    def test_a_folder_with_no_loadable_sample_is_not_added_and_says_why(self, tmp_path):
        pre_five_step(tmp_path / "old", "OLD1")
        pre_five_step(tmp_path / "old", "OLD2")
        registry = ResultsFolders(tmp_path)
        with pytest.raises(FolderRefused) as caught:
            registry.open(str(tmp_path / "old"))
        assert caught.value.status == 422
        assert "2 samples found" in caught.value.message and "none can be loaded" in caught.value.message
        assert "OLD1 (and 1 more)" in caught.value.message and "Written by an older FunSuite-BGC-NP" in caught.value.message
        assert registry.listing() == [] and not (tmp_path / FOLDERS_FILE).exists()
        (tmp_path / "plain").mkdir()
        with pytest.raises(FolderRefused) as nothing:
            registry.open(str(tmp_path / "plain"))
        assert nothing.value.status == 422 and "No FunSuite results found" in nothing.value.message

    def test_a_mixed_folder_is_added_with_its_unloadable_samples_listed(self, tmp_path):
        layout1(tmp_path / "f", "GOOD")
        pre_five_step(tmp_path / "f", "OLD")
        broken_annotate(tmp_path / "f", "BROKEN")
        view, _, _ = ResultsFolders(tmp_path).open(str(tmp_path / "f"))
        assert (view["sample_count"], view["loadable_count"]) == (3, 1)
        states = {s["name"]: (s["loadable"], s["kind"]) for s in view["samples"]}
        assert states == {"BROKEN": (False, KIND_UNREADABLE), "GOOD": (True, None), "OLD": (False, KIND_OLDER_VERSION)}

    def test_the_servers_own_results_directory_is_not_opened_again(self, tmp_path):
        results = tmp_path / "results"
        layout1(results, "S1")
        with pytest.raises(FolderRefused) as caught:
            ResultsFolders(tmp_path).open(str(results), own_results=results)
        assert "already listed" in caught.value.message

    def test_the_number_of_open_folders_is_capped(self, tmp_path, monkeypatch):
        monkeypatch.setattr(results_folders, "MAX_OPENED_FOLDERS", 1)
        layout1(tmp_path / "a", "S")
        layout1(tmp_path / "b", "S")
        registry = ResultsFolders(tmp_path)
        registry.open(str(tmp_path / "a"))
        with pytest.raises(FolderRefused) as caught:
            registry.open(str(tmp_path / "b"))
        assert caught.value.status == 409
        registry.open(str(tmp_path / "a"))  # opening an open one again is a refresh, not a second folder


# --------------------------------------------------------------------------- over HTTP


class TestOverHttp:
    def test_open_list_samples_and_results(self, server, tmp_path):
        base, results_dir, _ = server
        layout1(results_dir, "OWN", "Own organism")
        folder_root = tmp_path / "external"
        layout1(folder_root, "GENOME", "Aspergillus fumigatus")
        starship(folder_root, "SHIP")
        status, body = _open(base, folder_root)
        assert status == 200 and body["refreshed"] is False and body["warning"] is None
        folder = body["folder"]
        assert (folder["sample_count"], folder["loadable_count"], folder["state"]) == (2, 2, "ok")
        assert [f["id"] for f in _folders(base)] == [folder["id"]]
        listed = _samples(base)
        assert [s["id"] for s in listed] == ["OWN", _key(folder, "GENOME"), _key(folder, "SHIP")]
        entry = listed[2]
        assert entry["name"] == "SHIP" and entry["folder"] == folder["id"] and entry["folder_path"] == str(folder_root.resolve())
        assert entry["loadable"] is True and entry["unreadable"] is False and entry["organism"] == "Fusarium synthetic"
        status, data, _ = _call(f"{base}/api/results?sample={urllib.parse.quote(_key(folder, 'SHIP'), safe='')}")
        assert status == 200 and data["sample_id"] == "SHIP"
        assert data["metadata"]["gene_prediction"] is not None, "the Gene Prediction summary is merged as for the server's own results"
        status, data, _ = _call(f"{base}/api/results?sample={urllib.parse.quote(_key(folder, 'GENOME'), safe='')}")
        assert status == 200 and data["organism"] == "Aspergillus fumigatus"
        assert _call(f"{base}/api/results?sample=OWN")[1]["organism"] == "Own organism", "the server's own results are as before"

    def test_opening_again_scans_again(self, server, tmp_path):
        base, _, _ = server
        folder_root = tmp_path / "external"
        layout1(folder_root, "S1")
        _open(base, folder_root)
        layout1(folder_root, "S2")
        assert _folders(base)[0]["sample_count"] == 1, "a listing does not scan again"
        status, body = _open(base, folder_root)
        assert status == 200 and body["refreshed"] is True and body["folder"]["sample_count"] == 2

    def test_two_folders_may_hold_samples_of_the_same_name(self, server, tmp_path):
        base, _, _ = server
        layout1(tmp_path / "one", "SAME", "Organism one")
        layout1(tmp_path / "two", "SAME", "Organism two")
        one = _open(base, tmp_path / "one")[1]["folder"]
        two = _open(base, tmp_path / "two")[1]["folder"]
        assert one["id"] != two["id"]
        for folder, organism in ((one, "Organism one"), (two, "Organism two")):
            data = _call(f"{base}/api/results?sample={urllib.parse.quote(_key(folder, 'SAME'), safe='')}")[1]
            assert data["organism"] == organism
        assert [s["name"] for s in _samples(base)] == ["SAME", "SAME"]

    def test_a_sample_that_cannot_be_loaded_is_listed_with_its_message_and_every_endpoint_refuses_it(self, server, tmp_path):
        base, _, _ = server
        folder_root = tmp_path / "mixed"
        layout1(folder_root, "GOOD")
        pre_five_step(folder_root, "OLD")
        broken_annotate(folder_root, "BROKEN")
        folder = _open(base, folder_root)[1]["folder"]
        by_name = {s["name"]: s for s in _samples(base)}
        assert by_name["OLD"]["loadable"] is False and by_name["OLD"]["error"].startswith("Written by an older FunSuite-BGC-NP")
        for name in ("OLD", "BROKEN"):
            key = urllib.parse.quote(_key(folder, name), safe="")
            problem = by_name[name]["error"]
            for path in ("/api/results", "/api/results/annotation-exports", "/api/results/final-output", "/api/results/gene-prediction-files", "/api/results/download"):
                status, body, _ = _call(f"{base}{path}?sample={key}")
                assert status == 409, (name, path, body)
                assert problem in body["error"], (name, path)
            status, body, _ = _call(f"{base}{ENDPOINT}?sample={key}&bgc={BGC}")
            assert status == 409 and problem in body["error"]
        assert _call(f"{base}/api/results?sample={urllib.parse.quote(_key(folder, 'GOOD'), safe='')}")[0] == 200

    def test_a_folder_with_only_old_trees_is_refused_with_the_message_and_not_added(self, server, tmp_path):
        base, _, upload_dir = server
        pre_five_step(tmp_path / "old", "OLD")
        status, body = _open(base, tmp_path / "old")
        assert status == 422 and "Written by an older FunSuite-BGC-NP" in body["error"]
        assert _folders(base) == [] and not (upload_dir / FOLDERS_FILE).exists()

    def test_the_other_endpoints_read_a_sample_of_an_opened_folder(self, server, tmp_path):
        base, _, _ = server
        _tree(tmp_path / "ext", "NC_007199.1")
        folder = _open(base, tmp_path / "ext")[1]["folder"]
        key = urllib.parse.quote(_key(folder, "NC_007199.1"), safe="")
        status, body, _ = _call(f"{base}{ENDPOINT}?sample={key}&bgc={BGC}")
        assert status == 200 and body["bgc_id"] == BGC
        status, body, _ = _call(f"{base}/api/results/annotation-exports?sample={key}")
        assert status == 200 or status == 404  # the exports directory is not part of this synthetic tree: the answer is the endpoint's own
        status, body, _ = _call(f"{base}/api/results/download?sample={key}")
        assert status == 200 and body[:2] == b"PK", "the ZIP of the sample"
        import io
        import zipfile

        names = zipfile.ZipFile(io.BytesIO(body)).namelist()
        assert names and all(n.startswith("NC_007199.1/") for n in names)

    def test_a_file_is_read_only_inside_the_samples_tree(self, server, tmp_path):
        base, _, _ = server
        sample = _tree(tmp_path / "ext", "S")
        outside = tmp_path / "secret"
        outside.mkdir()
        (outside / FLAT_EXPORT).write_text("secret\n", encoding="utf-8")
        (sample / "bgc_annotate" / "exports").symlink_to(outside, target_is_directory=True)
        folder = _open(base, tmp_path / "ext")[1]["folder"]
        key = urllib.parse.quote(_key(folder, "S"), safe="")
        status, body, _ = _call(f"{base}/api/results/annotation-exports?sample={key}&file={FLAT_EXPORT}")
        assert status == 403 and "secret" not in json.dumps(body)
        outside_report = tmp_path / "outside_report.json"
        outside_report.write_text((sample / step_reports.BGC_ANNOTATE_REPORT).read_text(encoding="utf-8"), encoding="utf-8")
        (sample / step_reports.BGC_ANNOTATE_REPORT).unlink()
        (sample / step_reports.BGC_ANNOTATE_REPORT).symlink_to(outside_report)
        status, body, _ = _call(f"{base}{ENDPOINT}?sample={key}&bgc={BGC}")
        assert status == 403

    def test_a_name_that_leaves_the_folder_or_names_no_folder_is_refused(self, server, tmp_path):
        base, results_dir, _ = server
        layout1(tmp_path / "ext", "S")
        folder = _open(base, tmp_path / "ext")[1]["folder"]
        for raw in (f"{folder['id']}/../S", f"{folder['id']}/S/x", "../S", f"{folder['id']}/.hidden", "0" * 12 + "/S", f"{folder['id']}/missing"):
            for path in ("/api/results", "/api/results/final-output", "/api/results/annotation-exports"):
                status, _, _ = _call(f"{base}{path}?sample={urllib.parse.quote(raw, safe='')}")
                assert status in (400, 404), (raw, path, status)

    def test_remove_over_http_forgets_the_folder_and_its_samples_stop_resolving(self, server, tmp_path):
        base, _, upload_dir = server
        layout1(tmp_path / "ext", "S")
        before = snapshot(tmp_path / "ext")
        folder = _open(base, tmp_path / "ext")[1]["folder"]
        status, body, _ = _call(f"{base}/api/results/folders/remove", {"id": folder["id"]})
        assert status == 200 and body == {"removed": True, "id": folder["id"]}
        assert _folders(base) == [] and _samples(base) == []
        assert _call(f"{base}/api/results?sample={urllib.parse.quote(_key(folder, 'S'), safe='')}")[0] == 404
        assert _call(f"{base}/api/results/folders/remove", {"id": folder["id"]})[0] == 404
        assert _call(f"{base}/api/results/folders/remove", {"id": 3})[0] == 404
        assert snapshot(tmp_path / "ext") == before
        assert json.loads((upload_dir / FOLDERS_FILE).read_text(encoding="utf-8"))["folders"] == []

    def test_a_restarted_server_lists_the_remembered_folder_and_marks_a_vanished_one_missing(self, server, tmp_path):
        import shutil

        base, _, upload_dir = server
        layout1(tmp_path / "ext", "S")
        layout1(tmp_path / "gone", "S")
        _open(base, tmp_path / "ext")
        gone = _open(base, tmp_path / "gone")[1]["folder"]
        forget_registry(upload_dir)  # the server restarts: the file is read again
        shutil.rmtree(tmp_path / "gone")
        folders = {f["path"]: f for f in _folders(base)}
        assert folders[str((tmp_path / "ext").resolve())]["state"] == "ok"
        missing = folders[str((tmp_path / "gone").resolve())]
        assert missing["state"] == "missing" and missing["samples"] == [] and "not loaded" in missing["message"]
        assert [s["name"] for s in _samples(base)] == ["S"]
        assert _call(f"{base}/api/results?sample={urllib.parse.quote(_key(gone, 'S'), safe='')}")[0] == 404

    def test_the_request_is_checked_like_every_state_changing_request(self, server, tmp_path):
        base, _, upload_dir = server
        layout1(tmp_path / "ext", "S")
        host = base.removeprefix("http://")
        assert _call(f"{base}/api/results/folders", {"path": str(tmp_path / "ext")}, {"Origin": "http://evil.example"})[0] == 403
        assert _call(f"{base}/api/results/folders/remove", {"id": "x"}, {"Origin": "http://evil.example"})[0] == 403
        assert _call(f"{base}/api/results/folders", {"path": str(tmp_path / "ext")}, {"Origin": f"http://{host}"})[0] == 200
        assert _call(f"{base}/api/results/folders", None, {"Host": "evil.example"})[0] == 403, "a Host that is not a loopback name (DNS rebinding)"
        assert _call(f"{base}/api/samples", None, {"Host": "evil.example"})[0] == 403
        request = urllib.request.Request(f"{base}/api/results/folders", data=b'{"path": "x"}', headers={"Content-Type": "text/plain"})
        with pytest.raises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request)
        assert caught.value.code == 415
        for body in ([], "text", 3):
            assert _call(f"{base}/api/results/folders", body)[0] == 400
        assert _call(f"{base}/api/results/folders", {})[0] == 400
        assert _call(f"{base}/api/results/folders", {"path": 3})[0] == 400
        assert _call(f"{base}/api/results/folders", {"path": str(tmp_path / "nope")})[0] == 404
        assert _call(f"{base}/api/results/folders/remove", {})[0] == 404
        _, _, headers = _call(f"{base}/api/results/folders")
        assert headers.get("Access-Control-Allow-Origin") is None, "no CORS header, ever"

    def test_a_server_not_bound_to_a_loopback_address_refuses_all_of_it(self, tmp_path):
        httpd, base, results_dir, upload_dir = _start(tmp_path, host="0.0.0.0")
        try:
            layout1(tmp_path / "ext", "S")
            layout1(results_dir, "OWN")
            # a request that reaches it by the machine's loopback name is still served by a server bound to every address: the BIND decides
            for method_body in (None, {"path": str(tmp_path / "ext")}):
                status, body, _ = _call(f"{base}/api/results/folders", method_body)
                assert status == 403 and "loopback" in body["error"]
            assert _call(f"{base}/api/results/folders/remove", {"id": "x"})[0] == 403
            assert not (upload_dir / FOLDERS_FILE).exists()
            # a folder remembered by an earlier loopback run is not served either: its samples are neither listed nor read
            registry = registry_for(upload_dir)
            view, _, _ = registry.open(str(tmp_path / "ext"))
            assert [s["id"] for s in _samples(base)] == ["OWN"]
            key = urllib.parse.quote(f"{view['id']}/S", safe="")
            for path in ("/api/results", "/api/results/annotation-exports", "/api/results/final-output", "/api/results/gene-prediction-files", "/api/results/download"):
                assert _call(f"{base}{path}?sample={key}")[0] == 403, path
            assert _call(f"{base}{ENDPOINT}?sample={key}&bgc={BGC}")[0] == 403
            assert _call(f"{base}/api/results?sample=OWN")[0] == 200, "the server's own results are as before"
        finally:
            httpd.shutdown()
            httpd.server_close()
            forget_registry(upload_dir)

    def test_a_handler_that_forgets_the_loopback_test_is_seen(self, tmp_path, monkeypatch):
        """The oracle of the previous test, run on a server whose loopback test always says yes: it fails."""
        monkeypatch.setattr(FunSuiteServerHandler, "_folders_allowed", lambda self: True)
        httpd, base, _, upload_dir = _start(tmp_path, host="0.0.0.0")
        try:
            assert _call(f"{base}/api/results/folders")[0] == 200, "the mutant answers where the real server refuses"
        finally:
            httpd.shutdown()
            httpd.server_close()
            forget_registry(upload_dir)


# --------------------------------------------------------------------------- what the web is tested against


WEB_RECORDS = Path(__file__).resolve().parents[1] / "web" / "src" / "tests" / "resultsFolders.records.json"
# read at import: the autouse fixture of tests/conftest.py removes every FUNSUITE_* variable before a test runs
WRITE_WEB_RECORDS = bool(os.environ.get("FUNSUITE_WRITE_WEB_FIXTURES"))
WEB_PLACEHOLDER_IDS = {"batch": "b47c4a1e0001", "genome": "b47c4a1e0002"}


def _web_records(tmp_path: Path) -> dict[str, Any]:
    """The server's real answers over a batch folder (a Starship, a lettered whole genome, a tree from before the five steps and a tree whose
    report breaks the contract), a whole-genome results tree opened as a folder of its own and a folder that holds only an old tree, with the
    temporary directory, the folder ids and the times written as fixed text."""
    httpd, base, _, upload_dir = _start(tmp_path)
    try:
        batch = tmp_path / "data" / "batch"
        starship(batch / "results", "SSB000001.1")
        layout2(batch / "results", "SSB000002.1", "Aspergillus nidulans")
        pre_five_step(batch / "results", "OLD_GENOME")
        broken_annotate(batch / "results", "BROKEN_GENOME")
        genome = layout1(tmp_path / "data", "GCF_000002655.1", "Aspergillus fumigatus")
        pre_five_step(tmp_path / "data" / "old", "OLD_ONLY")
        opened = _call(f"{base}/api/results/folders", {"path": str(batch)})
        _call(f"{base}/api/results/folders", {"path": str(genome)})
        refused = _call(f"{base}/api/results/folders", {"path": str(tmp_path / "data" / "old")})
        records = {
            "opened": opened[1],
            "refused": refused[1],
            "folders": _call(f"{base}/api/results/folders")[1],
            "samples": _call(f"{base}/api/samples")[1],
        }
    finally:
        httpd.shutdown()
        httpd.server_close()
        forget_registry(upload_dir)
    text = json.dumps(records, indent=2, sort_keys=True)
    for name, path in (("batch", batch), ("genome", genome)):
        text = text.replace(results_folders.folder_id_of(path.resolve()), WEB_PLACEHOLDER_IDS[name])
    text = text.replace(str((tmp_path / "data").resolve()), "/data")
    recorded = json.loads(text)
    stamps = {"added": "2026-11-07T00:00:00Z", "scanned_at": "2026-11-07T00:00:00Z"}

    def fix(node: Any) -> Any:
        if isinstance(node, dict):
            return {key: (stamps[key] if key in stamps else fix(value)) for key, value in node.items()}
        if isinstance(node, list):
            return [fix(item) for item in node]
        return node

    return fix(recorded)


class TestTheWebFixture:
    def test_the_records_the_web_is_tested_against_are_what_the_server_writes(self, tmp_path):
        """``web/src/tests/resultsFolders.records.json`` is the server's own answer (set FUNSUITE_WRITE_WEB_FIXTURES=1 to write it again)."""
        records = _web_records(tmp_path)
        if WRITE_WEB_RECORDS:
            WEB_RECORDS.write_text(json.dumps(records, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        assert json.loads(WEB_RECORDS.read_text(encoding="utf-8")) == records

    def test_the_records_hold_every_state_the_page_draws(self, tmp_path):
        records = _web_records(tmp_path)
        batch, genome = records["folders"]["folders"]
        assert (batch["sample_count"], batch["loadable_count"]) == (4, 2) and genome["sample_count"] == 1
        assert {s["kind"] for s in batch["samples"]} == {None, KIND_OLDER_VERSION, KIND_UNREADABLE}
        assert records["refused"]["status"] == 422 and records["opened"]["refreshed"] is False
        assert [s["id"] for s in records["samples"]["samples"]][0].startswith(WEB_PLACEHOLDER_IDS["batch"] + "/")
