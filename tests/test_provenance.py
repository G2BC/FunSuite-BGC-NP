"""T645: every run records the FunSuite commit it ran and whether the tree had uncommitted changes (tiny git repositories in ``tmp_path``; the host's checkout is never read)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from funsuite_bgc_np import __version__, provenance
from funsuite_bgc_np.provenance import (
    NOT_AVAILABLE,
    Provenance,
    package_checkout,
    read_build_stamp,
    read_provenance,
    write_build_stamp,
)
from funsuite_bgc_np.reporting import PipelineReporter
from funsuite_bgc_np.results_layout import FOLDERS, MANIFEST_NAME, refresh_manifest, write_input_record

SHA = "a" * 40
NO_STAMP = Path("/nonexistent/build_stamp.json")


def _git(cwd: Path, *args: str) -> str:
    git = shutil.which("git")
    assert git, "git is a prerequisite of the project (funsuite setup clones with it)"
    config = ["-c", "user.email=t@example.org", "-c", "user.name=t", "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false"]
    return subprocess.run([git, *config, *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def _repo(path: Path) -> tuple[Path, str]:
    """A repository with two tracked files and one commit; returns it with the commit's hash."""
    path.mkdir(parents=True)
    _git(path, "init", "-q")
    (path / "a.txt").write_text("a\n", encoding="utf-8")
    (path / "b.txt").write_text("b\n", encoding="utf-8")
    _git(path, "add", "a.txt", "b.txt")
    _git(path, "commit", "-q", "-m", "first")
    return path, _git(path, "rev-parse", "HEAD")


# ----- the reader ------------------------------------------------------------------------------------------------------------------------


def test_a_clean_checkout_gives_the_commit_and_no_changes(tmp_path: Path) -> None:
    repo, commit = _repo(tmp_path / "repo")
    found = read_provenance(repo, NO_STAMP)
    assert re.fullmatch(r"[0-9a-f]{40}", found.commit) and found.commit == commit
    assert (found.dirty, found.dirty_files, found.source, found.reason, found.version) == (False, 0, "git", None, __version__)
    assert found.record() == {
        "funsuite_version": __version__, "funsuite_commit": commit, "funsuite_dirty": False, "funsuite_dirty_files": 0,
        "funsuite_provenance_source": "git", "funsuite_provenance_reason": None,
    }
    assert found.columns() == {"funsuite_version": __version__, "funsuite_commit": commit, "funsuite_dirty": "false", "funsuite_dirty_files": "0"}
    assert found.log_line() == f"FunSuite code: version {__version__}, commit {commit}, no uncommitted changes in tracked files"
    assert "WARNING" not in found.readme_text() and commit in found.readme_text()


def test_modified_tracked_files_make_the_tree_dirty_and_are_counted_untracked_ones_are_not(tmp_path: Path) -> None:
    repo, commit = _repo(tmp_path / "repo")
    (repo / "new.txt").write_text("untracked\n", encoding="utf-8")
    assert read_provenance(repo, NO_STAMP).dirty is False  # an untracked file is not a change of the code that ran
    (repo / "a.txt").write_text("changed\n", encoding="utf-8")
    found = read_provenance(repo, NO_STAMP)
    assert (found.commit, found.dirty, found.dirty_files) == (commit, True, 1)
    (repo / "b.txt").unlink()  # a deleted tracked file is a change too
    found = read_provenance(repo, NO_STAMP)
    assert (found.dirty, found.dirty_files) == (True, 2)
    assert found.columns()["funsuite_dirty"] == "true" and found.columns()["funsuite_dirty_files"] == "2"
    assert found.log_line() == (
        f"FunSuite code: version {__version__}, commit {commit}, UNCOMMITTED CHANGES in 2 tracked file(s): the commit alone does not identify the code that ran"
    )
    assert "WARNING: 2 tracked file(s) of the FunSuite checkout had uncommitted changes" in found.readme_text()


def test_a_linked_worktree_whose_dot_git_is_a_file_gives_its_own_commit(tmp_path: Path) -> None:
    repo, first = _repo(tmp_path / "repo")
    linked = tmp_path / "linked"
    _git(repo, "worktree", "add", "-q", "-b", "feature", str(linked))
    (linked / "c.txt").write_text("c\n", encoding="utf-8")
    _git(linked, "add", "c.txt")
    _git(linked, "commit", "-q", "-m", "second")
    assert (linked / ".git").is_file()
    found = read_provenance(linked, NO_STAMP)
    assert found.commit == _git(linked, "rev-parse", "HEAD") != first
    assert (found.dirty, found.dirty_files) == (False, 0)
    assert read_provenance(repo, NO_STAMP).commit == first


def test_a_tree_without_git_is_not_available_with_the_reason_and_never_raises(tmp_path: Path) -> None:
    copy = tmp_path / "copied-tree"
    copy.mkdir()
    found = read_provenance(copy, NO_STAMP)
    assert (found.commit, found.dirty, found.dirty_files, found.source) == (NOT_AVAILABLE, None, None, NOT_AVAILABLE)
    assert found.reason == f"{copy} is not a git checkout (it has no .git)"
    assert found.record()["funsuite_dirty"] is None and found.record()["funsuite_provenance_reason"] == found.reason
    assert found.columns() == {"funsuite_version": __version__, "funsuite_commit": NOT_AVAILABLE, "funsuite_dirty": NOT_AVAILABLE, "funsuite_dirty_files": NOT_AVAILABLE}
    assert found.log_line() == f"FunSuite code: version {__version__}, commit not_available ({found.reason})"
    assert "WARNING" not in found.readme_text()


def test_the_default_checkout_is_the_one_the_package_is_imported_from(tmp_path: Path) -> None:
    package = tmp_path / "checkout" / "src" / "funsuite_bgc_np"
    package.mkdir(parents=True)
    with patch.object(provenance, "__file__", str(package / "provenance.py")):
        assert package_checkout() is None  # no .git and no pyproject.toml: an installed copy, or a copied tree
        (tmp_path / "checkout" / ".git").mkdir()
        assert package_checkout() is None  # .git alone is not a FunSuite checkout (an enclosing repository would answer with its own HEAD)
        (tmp_path / "checkout" / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        assert package_checkout() == (tmp_path / "checkout").resolve()
        with patch.object(provenance, "git_commit_or_reason", return_value=(None, "stub")) as asked:
            assert read_provenance(stamp=NO_STAMP).reason == "stub"
        assert asked.call_args.args[0] == (tmp_path / "checkout").resolve()  # git is asked about the package's own checkout and no other directory
    with patch.object(provenance, "__file__", str(tmp_path / "site-packages" / "funsuite_bgc_np" / "provenance.py")):
        found = read_provenance(stamp=NO_STAMP)
    assert found.commit == NOT_AVAILABLE and "is not inside a git checkout" in str(found.reason)


@pytest.mark.parametrize(
    "failure",
    [
        pytest.param(FileNotFoundError("git"), id="no-git-on-path"),
        pytest.param(PermissionError("denied"), id="git-not-executable"),
    ],
)
def test_where_git_cannot_run_the_commit_is_read_from_dot_git_and_the_dirty_flag_is_not_known(tmp_path: Path, failure: BaseException) -> None:
    repo, commit = _repo(tmp_path / "repo")
    with patch("funsuite_bgc_np.provenance.run_process", side_effect=failure):
        found = read_provenance(repo, NO_STAMP)
    assert (found.commit, found.dirty, found.dirty_files, found.source) == (commit, None, None, "git")
    assert found.reason is not None and "could not be compared with the commit" in found.reason
    assert found.columns()["funsuite_dirty"] == NOT_AVAILABLE
    assert "uncommitted changes not checked" in found.log_line() and "WARNING" not in found.readme_text()


def test_a_git_that_exits_nonzero_is_a_reason_for_the_dirty_flag_only(tmp_path: Path) -> None:
    repo, commit = _repo(tmp_path / "repo")

    def answers(command, **kwargs):
        if "status" in command:
            return subprocess.CompletedProcess(command, 128, "", "fatal: detected dubious ownership in repository\n")
        return subprocess.run(command, capture_output=True, text=True, check=False)

    with patch("funsuite_bgc_np.provenance.run_process", side_effect=answers):
        found = read_provenance(repo, NO_STAMP)
    assert (found.commit, found.dirty) == (commit, None)
    assert "exited 128: fatal: detected dubious ownership in repository" in str(found.reason)


def test_the_answer_is_read_once_per_process_and_a_failure_to_read_is_a_reason_not_an_error() -> None:
    unavailable = Provenance(NOT_AVAILABLE, None, None, __version__, NOT_AVAILABLE, "x")
    provenance._read_once.cache_clear()
    try:
        with patch.object(provenance, "read_provenance", return_value=unavailable) as read:
            assert provenance._read_once() is provenance._read_once() is unavailable
            assert read.call_count == 1
        provenance._read_once.cache_clear()
        with patch.object(provenance, "read_provenance", side_effect=RuntimeError("boom")):
            found = provenance._read_once()
        assert (found.commit, found.source) == (NOT_AVAILABLE, NOT_AVAILABLE) and found.reason == "reading the provenance failed: boom"
    finally:
        provenance._read_once.cache_clear()


# ----- the build stamp ---------------------------------------------------------------------------------------------------------------------


def test_a_build_stamp_is_read_first_and_only_a_valid_one(tmp_path: Path) -> None:
    repo, commit = _repo(tmp_path / "repo")
    stamp = tmp_path / "build_stamp.json"
    assert read_build_stamp(stamp) is None  # none
    write_build_stamp(stamp, Provenance(SHA, False, 0, __version__, "git"))
    stamped = read_build_stamp(stamp)
    assert stamped is not None and (stamped.commit, stamped.dirty, stamped.dirty_files, stamped.source) == (SHA, False, 0, "build_stamp")
    assert json.loads(stamp.read_text(encoding="utf-8"))["method"] == "funsuite-heuristic:build-stamp"
    found = read_provenance(repo, stamp)  # the stamp wins over the checkout git would describe
    assert found.commit == SHA != commit and found.source == "build_stamp"
    assert "(from the build stamp)" in found.log_line()
    for broken in ("not json", json.dumps({"commit": "abc"}), json.dumps({"commit": SHA, "dirty": "yes"}), json.dumps(["x"])):
        stamp.write_text(broken, encoding="utf-8")
        assert read_build_stamp(stamp) is None
        assert read_provenance(repo, stamp).commit == commit  # a stamp that is not one is ignored: git answers
    with pytest.raises(ValueError, match="no build stamp written"):
        write_build_stamp(stamp, Provenance(NOT_AVAILABLE, None, None, __version__, NOT_AVAILABLE, "no git"))


# ----- where it is recorded ----------------------------------------------------------------------------------------------------------------


DIRTY = Provenance("b" * 40, True, 3, __version__, "git")
CLEAN = Provenance("c" * 40, False, 0, __version__, "git")


def test_a_run_log_starts_with_the_commit_and_says_a_dirty_tree_in_one_line(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(provenance, "current_provenance", lambda: DIRTY)
    reporter = PipelineReporter(tmp_path / "dirty")
    lines = reporter.initialization_log.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("FunSuite run started: ") and lines[1] == DIRTY.log_line() and lines[2].startswith("Python: ")
    assert "UNCOMMITTED CHANGES in 3 tracked file(s)" in capsys.readouterr().out

    monkeypatch.setattr(provenance, "current_provenance", lambda: CLEAN)
    reporter = PipelineReporter(tmp_path / "clean")
    assert reporter.initialization_log.read_text(encoding="utf-8").splitlines()[1] == CLEAN.log_line()
    assert "UNCOMMITTED" not in capsys.readouterr().out  # a clean tree says nothing on the terminal, its commit is in the log


@pytest.mark.layout2
def test_the_manifest_a_run_ends_with_records_the_commit(tmp_path: Path, monkeypatch) -> None:
    genome = tmp_path / "g.gbk"
    genome.write_text("LOCUS x\n", encoding="utf-8")
    fresh = tmp_path / "fresh"
    write_input_record(fresh, [genome], entry="bgc_mining")
    monkeypatch.setattr(provenance, "current_provenance", lambda: DIRTY)
    assert refresh_manifest(fresh) == fresh / MANIFEST_NAME  # what the end of BGC Mining and of the export call
    manifest = json.loads((fresh / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert manifest["funsuite_commit"] == "b" * 40 and manifest["funsuite_dirty"] is True and manifest["funsuite_dirty_files"] == 3
    assert (manifest["funsuite_version"], manifest["funsuite_provenance_source"], manifest["funsuite_provenance_reason"]) == (__version__, "git", None)
    assert any(f["path"] == f"{FOLDERS['input']}/input_record.json" for f in manifest["files"])

    monkeypatch.setattr(provenance, "current_provenance", lambda: Provenance(NOT_AVAILABLE, None, None, __version__, NOT_AVAILABLE, "no git here"))
    refresh_manifest(fresh)
    manifest = json.loads((fresh / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert (manifest["funsuite_commit"], manifest["funsuite_dirty"], manifest["funsuite_provenance_reason"]) == (NOT_AVAILABLE, None, "no git here")


def test_the_stamp_command_prints_the_record_and_writes_the_stamp_that_is_then_read(tmp_path: Path, monkeypatch, capsys) -> None:
    from funsuite_bgc_np import build_stamp

    monkeypatch.setattr(provenance, "current_provenance", lambda: CLEAN)
    target = tmp_path / "build_stamp.json"
    assert build_stamp.main([str(target)]) == 0
    out = capsys.readouterr().out
    assert json.loads(out[: out.index("}") + 1])["funsuite_commit"] == "c" * 40 and f"Wrote {target}" in out
    assert read_build_stamp(target).commit == "c" * 40
    monkeypatch.setattr(provenance, "current_provenance", lambda: Provenance(NOT_AVAILABLE, None, None, __version__, NOT_AVAILABLE, "no git"))
    assert build_stamp.main([str(tmp_path / "other.json")]) == 2 and not (tmp_path / "other.json").exists()
    assert build_stamp.main([]) == 0  # no path: print only
