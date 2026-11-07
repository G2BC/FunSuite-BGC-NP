"""Which FunSuite code made a result (T645): its commit, whether the tree had uncommitted changes, and its version.

``funsuite_version`` (``pyproject.toml``) does not move between commits, so until T645 a result could not be traced to the code that made
it. :func:`current_provenance` answers once per process:

* ``funsuite_commit``: the 40 hex digits of ``HEAD`` of the checkout the package runs from (``git rev-parse HEAD``; where git cannot run,
  the checkout's own ``.git`` is read, as for the upstream clones below), or ``not_available``;
* ``funsuite_dirty`` and ``funsuite_dirty_files``: whether tracked files differ from that commit (``git status --porcelain
  --untracked-files=no``) and how many, or ``not_available`` where git cannot say;
* ``funsuite_version``.

A **build stamp** (``build_stamp.json`` beside this module, written by ``python -m funsuite_bgc_np.build_stamp PATH`` at
the install of a copy that has no ``.git``) is read first when it exists; a checkout never has one (a stale stamp would hide the commit
it moved to). Without a stamp and without a git checkout the answer is ``not_available`` with the reason. It never fails a run: every
failure of git (not installed, the Xcode shim, a hang, an unborn branch) is a reason in the answer.

The same git reader serves the upstream clones CASSIS, SMIPS and InterProScan record (:func:`commit_record`, :func:`git_commit_or_reason`;
moved here from ``cassis.py``). Every git call is a bounded :func:`~funsuite_bgc_np.reporting.run_process`.
"""

from __future__ import annotations

import functools
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .reporting import TimeLimit, ToolTimeoutError, run_process

NOT_AVAILABLE = "not_available"
BUILD_STAMP_NAME = "build_stamp.json"
#: The keys a step report carries in its ``metadata`` (T651): the code of the step that wrote it (:func:`stamp_step`). ``funsuite_provenance_source`` and the
#: reason stay in the manifest and ``final_report``, which are written once per tree; a step report says only which code wrote it.
STEP_PROVENANCE_KEYS = ("funsuite_commit", "funsuite_dirty", "funsuite_dirty_files")
#: Where a dataset (the server's merge, T651) lists the code of each step's report, by step id: ``metadata.step_provenance``.
STEP_PROVENANCE_KEY = "step_provenance"
#: The columns the summary tables add (``<sample>.genome_summary.tsv`` and ``<sample>.starship_summary.tsv``; the version is theirs or the first of the three).
PROVENANCE_COLUMNS = ("funsuite_commit", "funsuite_dirty", "funsuite_dirty_files")

#: A full object name: 40 hex digits (SHA-1 repositories) or 64 (SHA-256 ones).
_GIT_OBJECT_NAME = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_GIT_TIMEOUT_SECONDS = 30
#: Longest git message kept in a manifest: the Xcode shim's one-line error is about 500 characters.
_GIT_MESSAGE_LIMIT = 600


# ----- the answer ----------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Provenance:
    """What is known of the code that runs: ``commit`` (a full hash or ``not_available``), ``dirty`` and ``dirty_files`` (``None``: not known)."""

    commit: str
    dirty: bool | None
    dirty_files: int | None
    version: str
    source: str  # "git", "build_stamp" or "not_available"
    reason: str | None = None  # why the commit or the dirty flag is not known

    def record(self) -> dict[str, Any]:
        """The keys ``final_report`` and ``results_manifest.json`` carry (``null`` is "not known", the reason beside it)."""
        return {
            "funsuite_version": self.version,
            "funsuite_commit": self.commit,
            "funsuite_dirty": self.dirty,
            "funsuite_dirty_files": self.dirty_files,
            "funsuite_provenance_source": self.source,
            "funsuite_provenance_reason": self.reason,
        }

    def columns(self) -> dict[str, str]:
        """The cells of :data:`PROVENANCE_COLUMNS` (``not_available`` where not known) and ``funsuite_version``."""
        return {
            "funsuite_version": self.version,
            "funsuite_commit": self.commit,
            "funsuite_dirty": NOT_AVAILABLE if self.dirty is None else ("true" if self.dirty else "false"),
            "funsuite_dirty_files": NOT_AVAILABLE if self.dirty_files is None else str(self.dirty_files),
        }

    def log_line(self) -> str:
        """One line for a run log: the commit, and whether the tree had uncommitted changes."""
        head = f"FunSuite code: version {self.version}, commit {self.commit}"
        if self.source == "build_stamp":
            head += " (from the build stamp)"
        if self.commit == NOT_AVAILABLE:
            return f"{head} ({self.reason})"
        if self.dirty:
            return (
                f"{head}, UNCOMMITTED CHANGES in {self.dirty_files} tracked file(s): the commit alone does not identify the code that ran"
            )
        if self.dirty is None:
            return f"{head}, uncommitted changes not checked ({self.reason})"
        return f"{head}, no uncommitted changes in tracked files"

    def readme_text(self) -> str:
        """The provenance paragraph of ``README.txt`` (a dirty tree is said in a line of its own)."""
        lines = [f"Code provenance: {self.log_line().removeprefix('FunSuite code: ')}."]
        if self.dirty:
            lines.append(
                f"WARNING: {self.dirty_files} tracked file(s) of the FunSuite checkout had uncommitted changes when this output was written; "
                "this output cannot be reproduced from the commit alone."
            )
        return "\n".join(lines) + "\n"


def _version() -> str:
    from . import __version__  # imported here: this module is loaded while the package's __init__ is still running

    return __version__


def _unavailable(reason: str) -> Provenance:
    return Provenance(NOT_AVAILABLE, None, None, _version(), NOT_AVAILABLE, reason)


def package_checkout() -> Path | None:
    """The git checkout this package is imported from (``<checkout>/src/funsuite_bgc_np``), or ``None`` for an installed copy.

    Only a directory that holds its own ``.git`` (a directory, or the file of a linked worktree) beside ``pyproject.toml`` is a checkout:
    ``git`` alone would answer with the enclosing repository's HEAD (an environment under somebody's home repository).
    """
    candidate = Path(__file__).resolve().parents[2]
    if (candidate / ".git").exists() and (candidate / "pyproject.toml").is_file() and (candidate / "src" / "funsuite_bgc_np").is_dir():
        return candidate
    return None


def read_build_stamp(path: Path | None = None) -> Provenance | None:
    """The provenance a build stamp records, or ``None`` when there is none or it is not a stamp this module wrote."""
    path = Path(__file__).with_name(BUILD_STAMP_NAME) if path is None else path
    try:
        stamp = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(stamp, dict) or not isinstance(stamp.get("commit"), str) or not _GIT_OBJECT_NAME.fullmatch(stamp["commit"]):
        return None
    dirty, files = stamp.get("dirty"), stamp.get("dirty_files")
    if not (dirty is None or isinstance(dirty, bool)) or not (files is None or (isinstance(files, int) and not isinstance(files, bool))):
        return None
    return Provenance(stamp["commit"], dirty, files, _version(), "build_stamp", None if dirty is not None else "the stamp records no dirty flag")


def read_provenance(checkout: Path | None = None, stamp: Path | None = None) -> Provenance:
    """The provenance of ``checkout`` (default: the package's own, :func:`package_checkout`), the build stamp ``stamp`` (default: beside this module) first."""
    from_stamp = read_build_stamp(stamp)
    if from_stamp is not None:
        return from_stamp
    checkout = package_checkout() if checkout is None else checkout
    if checkout is None:
        return _unavailable(
            f"the package at {Path(__file__).resolve().parent} is not inside a git checkout (no .git beside pyproject.toml) and has no {BUILD_STAMP_NAME}"
        )
    commit, reason = git_commit_or_reason(checkout)
    if commit is None:
        return _unavailable(str(reason))
    output, why = _run_git(checkout, "status", "--porcelain", "--untracked-files=no")
    if output is None:
        return Provenance(commit, None, None, _version(), "git", f"the tracked files could not be compared with the commit: {why}")
    changed = len([line for line in output.splitlines() if line.strip()])
    return Provenance(commit, changed > 0, changed, _version(), "git")


@functools.lru_cache(maxsize=1)
def _read_once() -> Provenance:
    try:
        return read_provenance()
    except Exception as exc:  # a run is never failed by its provenance: the failure is the reason
        return _unavailable(f"reading the provenance failed: {exc}")


def current_provenance() -> Provenance:
    """The provenance of the running code, read once per process. Callers reach it through the module (``provenance.current_provenance()``) so that a test can patch it."""
    return _read_once()


def step_record(step: str | None = None) -> dict[str, Any]:
    """The code that is writing a step report (T651): ``funsuite_commit``, ``funsuite_dirty``, ``funsuite_dirty_files`` of :func:`current_provenance`.

    ``not_available`` and ``None`` where the commit or the flag is not known; it never fails a step. With ``step`` (a step id) the record of the environments and databases
    that step's pre-flight verified in this process is added under ``toolchain`` (T745, :mod:`~funsuite_bgc_np.toolchain`), when it has one."""
    record = current_provenance().record()
    stamped: dict[str, Any] = {key: record[key] for key in STEP_PROVENANCE_KEYS}
    if step is not None:
        from . import toolchain  # imported here: setup_tools imports toolchain, and this module is loaded early

        stamped.update(toolchain.toolchain_record(step))
    return stamped


def stamp_step(metadata: dict[str, Any], step: str | None = None) -> None:
    """Add the code that wrote a step report to the report's ``metadata`` (T651), in the one place the step builds it, so a tree whose steps were run at different
    commits (a resumed Snakemake run, one step re-run alone) says which code wrote which step. ``step`` (T745) adds the environments and databases it ran with, from its pre-flight."""
    metadata.update(step_record(step))


def step_provenance_of(metadata: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The code a step report records in its ``metadata`` (:data:`STEP_PROVENANCE_KEYS`), or ``None`` for a report written before T651 ("not recorded", never inferred)."""
    if not isinstance(metadata, Mapping) or "funsuite_commit" not in metadata:
        return None
    return {key: metadata.get(key) for key in STEP_PROVENANCE_KEYS}


def commits_summary(by_step: Mapping[str, Mapping[str, Any]] | None) -> dict[str, Any]:
    """What the code of the steps of one tree says as a whole (T651). ``by_step`` is the code of each step that recorded one, by step id.

    * ``commits``: the distinct commits the steps record, in the order of the steps (``not_available`` is no commit);
    * ``mixed_commits``: ``True`` when the steps were written by more than one commit, ``False`` when every step that recorded one names the same, ``None`` when none
      names a commit (nothing recorded, or ``not_available`` everywhere): never inferred;
    * ``dirty_steps``: the steps written with uncommitted changes in the checkout (``funsuite_dirty`` true), whose commit alone does not identify the code.
    """
    ordered = sorted(by_step or {}, key=_step_rank)
    commits: list[str] = []
    for step in ordered:
        commit = (by_step or {}).get(step, {}).get("funsuite_commit")
        if isinstance(commit, str) and commit != NOT_AVAILABLE and commit not in commits:
            commits.append(commit)
    return {
        "commits": commits,
        "mixed_commits": None if not commits else len(commits) > 1,
        "dirty_steps": [step for step in ordered if (by_step or {}).get(step, {}).get("funsuite_dirty") is True],
    }


def steps_readme_text(by_step: Mapping[str, Mapping[str, Any]] | None) -> str:
    """The lines of ``README.txt`` about the code of the steps (T651): empty when the steps were written by one commit with no uncommitted changes, or record none.

    A tree whose steps were run at different commits (a resumed Snakemake run after a code change, one step run again alone) says which commit wrote which step;
    a step written with uncommitted changes says that its commit alone does not identify its code.
    """
    summary = commits_summary(by_step)
    lines: list[str] = []
    if summary["mixed_commits"]:
        lines.append("WARNING: the steps of this tree were written by different FunSuite commits (a resumed run, or a step run again alone):")
        lines.extend(
            f"  {step}: {record.get('funsuite_commit')}" for step, record in sorted((by_step or {}).items(), key=lambda item: _step_rank(item[0])) if record.get("funsuite_commit")
        )
    if summary["dirty_steps"]:
        lines.append(
            f"WARNING: {', '.join(summary['dirty_steps'])} {'was' if len(summary['dirty_steps']) == 1 else 'were'} written with uncommitted changes in the FunSuite checkout: "
            "the commit alone does not identify the code that wrote it."
        )
    return "".join(f"{line}\n" for line in lines)


def _step_rank(step: str) -> int:
    from .pipeline_steps import STEP_IDS

    return STEP_IDS.index(step) if step in STEP_IDS else len(STEP_IDS)


def write_build_stamp(path: Path, provenance: Provenance) -> Path:
    """Write ``provenance`` as a build stamp (refused when the commit is not known: a stamp that says nothing would hide the checkout's git)."""
    if provenance.commit == NOT_AVAILABLE:
        raise ValueError(f"no build stamp written: {provenance.reason}")
    path.write_text(
        json.dumps(
            {
                "commit": provenance.commit,
                "dirty": provenance.dirty,
                "dirty_files": provenance.dirty_files,
                "stamped": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "method": "funsuite-heuristic:build-stamp",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return path


# ----- git ----------------------------------------------------------------------------------------------------------------------------


def _run_git(directory: Path, *args: str) -> tuple[str | None, str]:
    """``(stdout, "")`` of ``git -C <directory> <args>``, else ``(None, why it failed)``: a bounded run, never an exception."""
    what = " ".join(("git", *args))
    limit = TimeLimit.fixed("git", _GIT_TIMEOUT_SECONDS, "nothing: git calls have a fixed limit (_GIT_TIMEOUT_SECONDS in funsuite_bgc_np/provenance.py)")
    try:
        proc = run_process(["git", "-C", str(directory), *args], limit=limit, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return None, "git is not on the PATH"
    except ToolTimeoutError:
        return None, f"{what} timed out after {_GIT_TIMEOUT_SECONDS} s"
    except OSError as exc:
        return None, f"git could not be run ({exc})"
    if proc.returncode != 0:
        lines = (proc.stderr or proc.stdout or "").strip().splitlines()
        message = (lines[0] if lines else "no message")[:_GIT_MESSAGE_LIMIT].rstrip(". ")
        return None, f"{what} exited {proc.returncode}: {message}"
    return proc.stdout or "", ""


def git_commit(directory: Path) -> str | None:
    """The commit the clone in ``directory`` is at, or ``None`` (:func:`git_commit_or_reason`)."""
    return git_commit_or_reason(directory)[0]


def git_commit_or_reason(directory: Path) -> tuple[str | None, str | None]:
    """``(commit, None)``, or ``(None, why the commit could not be read)`` (T139).

    ``git rev-parse HEAD`` answers first. It fails where ``git`` is the Xcode shim and the process
    is x86_64 (the osx-64 rule envs run under Rosetta 2 with a PATH that has no other ``git``), or
    where there is no ``git`` at all; the clone's own ``.git`` is then read without a subprocess
    (:func:`commit_from_git_directory`). Only a directory that holds its own ``.git`` is a
    checkout: ``git`` alone would answer with the enclosing repository's HEAD (FunSuite's own,
    for a copy of an upstream tree under ``third_party/``).
    """
    if not (directory / ".git").exists():
        return None, f"{directory} is not a git checkout (it has no .git)"
    commit, git_reason = _commit_from_git(directory)
    if commit:
        return commit, None
    commit, file_reason = commit_from_git_directory(directory)
    if commit:
        return commit, None
    return None, f"{git_reason}; reading .git directly: {file_reason}"


def _commit_from_git(directory: Path) -> tuple[str | None, str]:
    """``(commit, "")`` from ``git rev-parse HEAD``, else ``(None, git's failure)``."""
    output, why = _run_git(directory, "rev-parse", "HEAD")
    if output is None:
        return None, why
    commit = output.strip()
    return (commit, "") if commit else (None, "git rev-parse HEAD printed nothing")


def commit_from_git_directory(directory: Path) -> tuple[str | None, str]:
    """``(commit, "")`` read from the checkout's own metadata, else ``(None, why not)``.

    Not a reimplementation of git, only a read of what a checkout records: ``HEAD`` holds the
    commit (``funsuite setup`` detaches the clone at its pin) or ``ref: refs/heads/<branch>``,
    which is a loose file under ``refs/`` or a line of ``packed-refs``. ``.git`` may be a file
    ``gitdir: <path>`` (a linked worktree, a submodule); a worktree keeps its refs in the
    directory its ``commondir`` names. Left to git: the reftable ref format, and a tag object a
    ref points at when no peeled line says which commit it is.
    """
    dot_git = directory / ".git"
    try:
        git_dir = dot_git
        if dot_git.is_file():
            pointer = dot_git.read_text(encoding="utf-8", errors="replace").strip()
            if not pointer.startswith("gitdir:"):
                return None, f"{dot_git} is a file without a 'gitdir:' line"
            git_dir = dot_git.parent / pointer[len("gitdir:") :].strip()
        common_dir = git_dir
        if (git_dir / "commondir").is_file():
            common_dir = git_dir / (git_dir / "commondir").read_text(encoding="utf-8").strip()
        head = (git_dir / "HEAD").read_text(encoding="utf-8", errors="replace").strip()
        if _GIT_OBJECT_NAME.fullmatch(head):
            return head, ""
        if not head.startswith("ref:"):
            return None, f"{git_dir / 'HEAD'} holds neither a commit nor a ref"
        return _commit_from_git_ref(head[len("ref:") :].strip(), git_dir, common_dir)
    except OSError as exc:
        return None, f"cannot read {exc.filename or dot_git} ({exc.strerror or exc})"


def _commit_from_git_ref(
    ref: str, git_dir: Path, common_dir: Path, depth: int = 0
) -> tuple[str | None, str]:
    """Resolve ``ref`` through its loose file (the worktree's own directory first), then ``packed-refs``."""
    if depth > 5 or not ref.startswith("refs/") or ".." in ref.split("/"):
        return None, f"HEAD names {ref!r}, which is not a ref this reader follows"
    if (common_dir / "reftable").is_dir():
        return None, "the checkout keeps its refs in git's reftable format, which only git can read"
    is_tag = ref.startswith("refs/tags/")
    for base in dict.fromkeys((git_dir, common_dir)):
        loose = base / ref
        if not loose.is_file():
            continue
        value = loose.read_text(encoding="utf-8", errors="replace").strip()
        if value.startswith("ref:"):
            return _commit_from_git_ref(value[len("ref:") :].strip(), git_dir, common_dir, depth + 1)
        if not _GIT_OBJECT_NAME.fullmatch(value):
            return None, f"{loose} holds neither a commit nor a ref"
        if is_tag:
            return None, f"HEAD is attached to the tag {ref}, which may be a tag object that only git can peel"
        return value, ""
    packed = common_dir / "packed-refs"
    if packed.is_file():
        lines = packed.read_text(encoding="utf-8", errors="replace").splitlines()
        for index, line in enumerate(lines):
            value, _, name = line.partition(" ")
            if name.strip() != ref or not _GIT_OBJECT_NAME.fullmatch(value):
                continue
            # an annotated tag is followed by "^<commit>": the commit, not the tag object
            following = lines[index + 1] if index + 1 < len(lines) else ""
            peeled = following[1:].strip() if following.startswith("^") else ""
            return (peeled if _GIT_OBJECT_NAME.fullmatch(peeled) else value), ""
    return None, f"HEAD names {ref}, which is neither a loose ref nor in packed-refs (a branch with no commit yet?)"


def commit_record(directory: Path, key: str) -> dict[str, str | None]:
    """``{key: commit, f"{key}_error": None}``, or the commit ``None`` with the reason beside it."""
    commit, reason = git_commit_or_reason(directory)
    return {key: commit, f"{key}_error": None if commit else reason}

