"""T681 (board decision 79): TargetP 2.0 as a licensed tool in ``localization``, the secretion class it adds, the gate rule and the animal track's GPI row.

No copy of TargetP was available when the card was built, and a licensed file never enters the repository, a test or a fixture: everything here runs on a
SYNTHETIC package (a directory laid out as the user's archive extracts, with a stand-in ``bin/targetp`` that is a few lines of Python), on made-up summaries in the format
the program's users document (the layout was checked against DTU's own precomputed proteome predictions, 6,049 proteins of one proteome, outside the test suite), and on synthetic
rows built through the contract's model. ``docs/bgc_annotate.md`` §14.12 says what stayed unverified until the user's copy is run.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from secretion_scenarios import OLD_CLASSES, scenario_facts, scenarios  # noqa: E402
from test_annotation_localization import _key, _proteins, _rows, _run, _runs, _summary, _table, _tree  # noqa: E402
from test_annotation_reconcile import ALL_DONE, done, ev, run as reconcile_run  # noqa: E402
from test_annotation_secretion import SECRETION_RUNS, calibration_record, deeploc, er, helix, lipid, resources, secretion, sp  # noqa: E402
from test_annotation_virulence_families import domain, hits_of, row_of, rows_read  # noqa: E402

from funsuite_bgc_np import licensed_tools, step_reports, targetp
from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, Annotator, load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import gpi_proxy, localization
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate import virulence_family_table as vt
from funsuite_bgc_np.bgc_annotate.localization import Localization, TargetPSetup, targetp_rows
from funsuite_bgc_np.bgc_annotate.virulence_families import VirulenceFamilies
from funsuite_bgc_np.consolidation.models import AnnotationEvidence, GeneAnnotation, upstream_method
from funsuite_bgc_np.licensed_tools import NOT_CHOSEN
from funsuite_bgc_np.reporting import TimeLimit, ToolTimeoutError

REPO_ROOT = Path(__file__).resolve().parents[1]
GOLDEN = json.loads((REPO_ROOT / "tests" / "fixtures" / "annotation" / "secretion" / "golden_without_targetp.json").read_text(encoding="utf-8"))
TARGETP_RUNS = [*SECRETION_RUNS, done("localization", "TargetP")]
REASON = "targetp_disagrees_with_signalp"


# --------------------------------------------------------------------------------------------------
# The synthetic package and the stand-in program
# --------------------------------------------------------------------------------------------------

STAND_IN = r'''#!{python}
import json, os, sys
from pathlib import Path

args = sys.argv[1:]
log = os.environ.get("T681_LOG")
if log:
    with open(log, "a") as handle:
        handle.write(json.dumps(args) + "\n")
if args == ["-version"]:
    print("TargetP version 2.0 (a stand-in, not TargetP)")
    sys.exit(1)
options = dict(zip(args[::2], args[1::2]))
mode = os.environ.get("T681_MODE", "ok")
if mode == "crash":
    print("a stand-in error", file=sys.stderr)
    sys.exit(2)
names, sequences, name = [], {{}}, None
for line in Path(options["-fasta"]).read_text().splitlines():
    if line.startswith(">"):
        name = line[1:].strip()
        names.append(name)
        sequences[name] = ""
    else:
        sequences[name] += line.strip()
calls = json.loads(Path(os.environ["T681_CALLS"]).read_text()) if "T681_CALLS" in os.environ else {{}}
dialect = os.environ.get("T681_DIALECT", "mtp")
header = {{"mtp": ["noTP", "SP", "mTP"], "mt": ["OTHER", "SP", "MT"]}}[dialect]
label = {{"noTP": header[0], "SP": "SP", "mTP": header[2]}}
numbers = {{"noTP": (0.97, 0.02, 0.01), "SP": (0.02, 0.97, 0.01), "mTP": (0.02, 0.01, 0.97)}}
lines = ["# TargetP-2.0\tOrganism: Non-Plant\tTimestamp: 20260101000000", "# ID\tPrediction\t" + "\t".join(header) + "\tCS Position"]
if mode == "badheader":
    lines[1] = "# ID\tPrediction\tnoTP\tSP\tmTP\tcTP\tluTP\tCS Position"
shown = names[1:] if mode == "drop" else names
for protein in shown:
    call = calls.get(sequences[protein], "noTP")
    cut = "CS pos: 22-23. VLA-VT. Pr: 0.6430" if call == "SP" else ("CS pos: 30-31. LRA-AS. Pr: 0.5" if call == "mTP" else "")
    if call == "SP" and mode == "tabs":
        cut = "CS\tpos:\t22-23.\tVLA-VT.\tPr:\t0.6430"
    lines.append("\t".join([protein, "BAD" if mode == "badlabel" else label[call], *map(str, numbers[call]), cut]))
if mode == "extra":
    lines.append("\t".join(["not_sent", label["noTP"], *map(str, numbers["noTP"]), ""]))
if mode == "duplicate":
    lines.append(lines[-1])
if mode != "nosummary":
    Path(options["-prefix"] + "_summary.targetp2").write_text("\n".join(lines) + "\n")
print("a stand-in run, not TargetP")
'''


def make_targetp(parent: Path, *, name: str = "targetp-2.0", executable: bool = True, program: str | None = None, shared: bool = False) -> Path:
    """A synthetic TargetP package: the directory that holds ``targetp-2.0/`` (what ``tar -xzf targetp-2.0.Linux.tar.gz`` makes in ``parent``)."""
    inner = parent / name
    (inner / "bin").mkdir(parents=True)
    (inner / "lib").mkdir()
    (inner / "test").mkdir()
    (inner / "bin" / "targetp").write_text(program if program is not None else STAND_IN.format(python=sys.executable))
    (inner / "bin" / "targetp").chmod(0o755 if executable else 0o644)
    (inner / "lib" / "libtensorflow.so").write_bytes(b"synthetic weights, not TargetP's\n")
    (inner / "lib" / "libtensorflow_framework.so").write_bytes(b"a synthetic library, not TensorFlow's\n")
    (inner / "test" / "example.fsa").write_text(">example\nMKKLLAVVLLAAAGLAAAQ\n")
    (inner / "test" / "example_short_summary.targetp2").write_text("# a stand-in\n")
    (inner / "targetp-2.0.readme").write_text("a stand-in readme\n")
    (inner / ".DS_Store").write_bytes(b"\0\1")
    if shared:
        (parent / "unrelated-download.bin").write_bytes(b"not part of the package")
        (parent / "other").mkdir()
        (parent / "other" / "notes.txt").write_text("not part of the package\n")
    return parent


def summary_text(calls: dict[str, str], dialect: str = "mtp") -> str:
    header = {"mtp": ["noTP", "SP", "mTP"], "mt": ["OTHER", "SP", "MT"]}[dialect]
    label = {"noTP": header[0], "SP": "SP", "mTP": header[2]}
    numbers = {"noTP": (0.97, 0.02, 0.01), "SP": (0.02, 0.97, 0.01), "mTP": (0.02, 0.01, 0.97)}
    cuts = {"noTP": "", "SP": "CS pos: 22-23. VLA-VT. Pr: 0.6430", "mTP": "CS pos: 30-31. LRA-AS. Pr: 0.5000"}
    lines = ["# TargetP-2.0\tOrganism: Non-Plant\tTimestamp: 20260101000000", "# ID\tPrediction\t" + "\t".join(header) + "\tCS Position"]
    lines += ["\t".join([name, label[call], *map(str, numbers[call]), cuts[call]]) for name, call in calls.items()]
    return "\n".join(lines) + "\n"


@pytest.fixture
def program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The stand-in program of a synthetic package, with its log and the calls it makes (by protein sequence) in the test's own directory."""
    package = make_targetp(tmp_path / "pkg")
    path = package / "targetp-2.0" / "bin" / "targetp"
    monkeypatch.setenv("T681_LOG", str(tmp_path / "targetp.log"))
    monkeypatch.delenv("T681_MODE", raising=False)
    monkeypatch.delenv("T681_DIALECT", raising=False)
    monkeypatch.delenv("T681_CALLS", raising=False)
    return path


def set_calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, calls: dict[str, str]) -> None:
    """The stand-in answers ``calls`` (a protein sequence -> noTP | SP | mTP) and noTP for every other protein."""
    target = tmp_path / "calls.json"
    target.write_text(json.dumps(calls))
    monkeypatch.setenv("T681_CALLS", str(target))


def invocations(tmp_path: Path) -> list[list[str]]:
    log = tmp_path / "targetp.log"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


# --------------------------------------------------------------------------------------------------
# The summary format
# --------------------------------------------------------------------------------------------------


class TestTheSummary:
    def test_both_spellings_of_the_labels_read_as_the_same_classes(self):
        for dialect in ("mtp", "mt"):
            calls = targetp.parse_summary(summary_text({"P1": "SP", "P2": "mTP", "P3": "noTP"}, dialect), ["P1", "P2", "P3"])
            assert [c.prediction for c in calls] == ["SP", "mTP", "noTP"]
            assert calls[0].probabilities == {"noTP": 0.02, "SP": 0.97, "mTP": 0.01} and calls[0].probability == 0.97
            assert (calls[0].label, calls[1].label, calls[2].label) == (("SP", "mTP", "noTP") if dialect == "mtp" else ("SP", "MT", "OTHER"))

    def test_the_cleavage_site_is_read_and_a_protein_without_one_has_none(self):
        sp_call, mtp, other = targetp.parse_summary(summary_text({"P1": "SP", "P2": "mTP", "P3": "noTP"}), ["P1", "P2", "P3"])
        assert sp_call.cleavage == targetp.Cleavage(left=22, right=23, motif="VLA-VT", probability=0.643)
        assert (mtp.cleavage.left, mtp.cleavage.motif) == (30, "LRA-AS") and other.cleavage is None and other.cleavage_text == ""

    def test_a_probable_fragment_has_no_site_and_says_so(self):
        text = summary_text({"P1": "mTP"}).replace("CS pos: 30-31. LRA-AS. Pr: 0.5000", "CS pos: ?. Probable protein fragment")
        [call] = targetp.parse_summary(text, ["P1"])
        assert (call.cleavage, call.fragment, call.cleavage_text) == (None, True, "CS pos: ?. Probable protein fragment")

    def test_a_cleavage_cell_split_by_tabs_is_one_cell(self):
        # DTU's own proteome files write some cells this way
        text = summary_text({"P1": "SP"}).replace("CS pos: 22-23. VLA-VT. Pr: 0.6430", "CS\tpos:\t22-23.\tVLA-VT.\tPr:\t0.6430")
        [call] = targetp.parse_summary(text, ["P1"])
        assert call.cleavage == targetp.Cleavage(22, 23, "VLA-VT", 0.643)

    def test_the_proteins_come_back_in_the_order_they_were_sent(self):
        calls = targetp.parse_summary(summary_text({"B": "SP", "A": "noTP"}), ["A", "B"])
        assert [c.protein for c in calls] == ["A", "B"]
        assert targetp.count_calls(calls) == {"noTP": 1, "SP": 1, "mTP": 0}

    @pytest.mark.parametrize(
        "edit, expected",
        [
            (lambda t: t.replace("\tCS Position", "\tCleavage"), "header line is"),
            (lambda t: t.replace("# ID\tPrediction", "# Name\tPrediction"), "comes before the header line"),
            (lambda t: t.replace("\tnoTP\tSP\tmTP\t", "\tnoTP\tSP\tcTP\t"), "probability column 'cTP'"),
            (lambda t: t.replace("\tnoTP\tSP\tmTP\t", "\tnoTP\tSP\tSP\t"), "gives the classes"),
            (lambda t: "\n".join(line for line in t.splitlines() if not line.startswith("# ID")) + "\n", "comes before the header line"),
            (lambda t: t.replace("\tSP\t0.02", "\tXX\t0.02"), "calls 'XX'"),
            (lambda t: t.replace("0.97\t0.01\tCS pos: 22", "high\t0.01\tCS pos: 22"), "not a number"),
            (lambda t: t.replace("CS pos: 22-23. VLA-VT. Pr: 0.6430", "CS somewhere"), "cleavage-site cell"),
            (lambda t: t + "P1\tnoTP\t0.9\t0.05\t0.05\t\n", "second time"),
            (lambda t: t + "P3\tnoTP\n", "has 2 cells"),
        ],
    )
    def test_anything_unexpected_is_refused_not_read_around(self, edit, expected):
        text = edit(summary_text({"P1": "SP", "P2": "noTP"}))
        with pytest.raises(targetp.TargetPFormatError, match=expected):
            targetp.parse_summary(text, ["P1", "P2"])

    def test_a_protein_with_no_answer_and_an_answer_for_a_protein_not_sent_are_refused(self):
        text = summary_text({"P1": "SP", "P3": "noTP"})
        with pytest.raises(targetp.TargetPFormatError, match=r"answered 2 protein\(s\) for the 2 sent \(no answer for \['P2'\].*not sent: \['P3'\]"):
            targetp.parse_summary(text, ["P1", "P2"])

    def test_an_empty_summary_is_refused(self):
        with pytest.raises(targetp.TargetPFormatError, match="no header line"):
            targetp.parse_summary("", ["P1"])


# --------------------------------------------------------------------------------------------------
# The licensed package
# --------------------------------------------------------------------------------------------------


class TestTheLicensedPackage:
    def test_it_is_a_licensed_dtu_package_with_the_layout_the_archive_extracts(self):
        spec = licensed_tools.PACKAGES["targetp"]
        assert (spec.label, spec.licensor, spec.licence_terms, spec.url) == (
            "TargetP 2.0", "DTU Health Tech", "academic licence", "https://services.healthtech.dtu.dk/services/TargetP-2.0/"
        )
        assert spec.executable == ("targetp-2.0/bin/targetp",) and spec.inner_dir == "targetp-2.0" and spec.only_inner
        # the readme: keep bin/ and lib/ side by side, so the program finds its two libraries (read from the user's archive, 2026-11-05)
        assert spec.required == ("targetp-2.0/bin/targetp", "targetp-2.0/lib/libtensorflow.so", "targetp-2.0/lib/libtensorflow_framework.so")
        assert list(licensed_tools.PACKAGES) == list(licensed_tools.LICENSED_TOOLS) and "targetp" in licensed_tools.LICENSED_TOOLS

    def test_the_version_is_the_one_the_directory_states_and_a_file_is_never_guessed_at(self, tmp_path):
        package = make_targetp(tmp_path / "ok")
        assert licensed_tools.layout_problems("targetp", package) == [] and licensed_tools.package_version("targetp", package) == "2.0"
        other = make_targetp(tmp_path / "v3", name="targetp-3.0")
        assert licensed_tools.package_version("targetp", other) is None
        assert licensed_tools.layout_problems("targetp", other)[0].startswith("missing targetp-2.0/bin/targetp")

    def test_a_package_that_is_not_the_one_wrapped_is_refused_naming_the_problem(self, tmp_path):
        with pytest.raises(licensed_tools.LicensedPackageError, match="is not the package FunSuite expects"):
            licensed_tools.resolve_source("targetp", make_targetp(tmp_path / "a", name="targetp-3.0"))
        with pytest.raises(licensed_tools.LicensedPackageError, match=r"targetp-2\.0/bin/targetp is not executable"):
            licensed_tools.resolve_source("targetp", make_targetp(tmp_path / "b", executable=False))
        with pytest.raises(licensed_tools.LicensedPackageError, match="is a file; extract the archive"):
            archive = tmp_path / "targetp-2.0.Linux.tar.gz"
            archive.write_bytes(b"x")
            licensed_tools.resolve_source("targetp", archive)

    def test_either_directory_is_accepted_and_only_the_inner_one_is_copied(self, tmp_path):
        package = make_targetp(tmp_path / "dl", shared=True)
        assert licensed_tools.resolve_source("targetp", package / "targetp-2.0") == package.resolve()
        manifest = licensed_tools.install_package("targetp", package, root=tmp_path / "installed", say=lambda _m: None)
        paths = {record["path"] for record in manifest["files"]}
        assert paths == {
            "targetp-2.0/bin/targetp", "targetp-2.0/lib/libtensorflow.so", "targetp-2.0/lib/libtensorflow_framework.so", "targetp-2.0/test/example.fsa",
            "targetp-2.0/test/example_short_summary.targetp2", "targetp-2.0/targetp-2.0.readme",
        }  # nothing beside the directory, and no Finder droppings
        assert manifest["version"] == "2.0" and manifest["licence_files"] == [] and manifest["licence_statement"]["verified"] is False
        assert "release" not in manifest  # FunSuite has not read an archive of TargetP: no release is recorded
        assert os.access(tmp_path / "installed" / "targetp-2.0" / "bin" / "targetp", os.X_OK)

    def test_an_installed_copy_is_checked_by_size_and_sha256_and_the_program_by_name(self, tmp_path, monkeypatch):
        root = tmp_path / "installed"
        monkeypatch.setenv("FUNSUITE_TARGETP_DIR", str(root))
        licensed_tools.install_package("targetp", make_targetp(tmp_path / "dl"), say=lambda _m: None)
        licensed_tools.record_choice("targetp", True, decided_by="test")
        health = targetp.check_targetp_health(deep=True)
        assert health["ready"] is True and health["version"] == "2.0" and health["assets"]["program"] is True
        assert targetp.targetp_program() == root / "targetp-2.0" / "bin" / "targetp"
        (root / "targetp-2.0" / "lib" / "libtensorflow.so").write_bytes(b"synthetic weights, not TargetP's!\n")  # a different size
        assert targetp.check_targetp_health()["ready"] is False
        (root / "targetp-2.0" / "lib" / "libtensorflow.so").write_bytes(b"synthetic weights, not TargetP'S\n")  # the same size, another content
        assert targetp.check_targetp_health()["ready"] is True and targetp.check_targetp_health(deep=True)["ready"] is False

    def test_not_chosen_is_not_requested_and_chosen_but_missing_fails_naming_setup(self):
        status = targetp.check_targetp_health()
        assert status["optional"] is True and status["ready"] is False and status["errors"][0].startswith(NOT_CHOSEN) and "not installed" not in status["errors"][0]
        licensed_tools.record_choice("targetp", True, decided_by="test")
        status = targetp.check_targetp_health()
        assert status["optional"] is False and status["ready"] is False and "funsuite setup" in status["errors"][0] and "chosen at setup but is not installed" in status["errors"][0]

    def test_setup_has_a_licensed_step_for_it_and_no_other_wiring(self):
        from funsuite_bgc_np.setup_tools import SETUP_STEP_BY_TOOL, check_tool_health

        step = SETUP_STEP_BY_TOOL["targetp"]
        assert step.licensed and step.env is None and step.helpers == () and step.rule_envs == ()
        assert check_tool_health("targetp")["optional"] is True  # a fresh checkout has not chosen it

    def test_naming_a_copy_chooses_it_and_a_plan_of_targetp_alone_leaves_the_other_tools_choices(self, tmp_path):
        from funsuite_bgc_np.setup_tools import resolve_licensed_choices, setup_plan

        package = make_targetp(tmp_path / "dl")
        choices = resolve_licensed_choices(setup_plan(["targetp"]), ["targetp"], {"targetp": str(package)}, None)
        assert choices.answers == {"targetp": (True, "--licensed-package")} and choices.failures == {}
        none = resolve_licensed_choices(setup_plan(["targetp"]), ["all"], None, None)
        assert set(none.failures) == {"targetp"} and "--licensed-package targetp=" in none.failures["targetp"]  # chosen, no files: setup stops naming the command

    def test_the_pre_flight_requires_it_only_when_chosen(self, monkeypatch):
        from funsuite_bgc_np.pipeline_steps import BGC_ANNOTATE
        from funsuite_bgc_np.setup_tools import required_tools_for_step

        assert "targetp" not in required_tools_for_step(BGC_ANNOTATE)
        licensed_tools.record_choice("targetp", True, decided_by="test")
        assert "targetp" in required_tools_for_step(BGC_ANNOTATE)


# --------------------------------------------------------------------------------------------------
# Running the program
# --------------------------------------------------------------------------------------------------




def fresh_limit() -> TimeLimit:
    """A fresh limit for each call: a ``TimeLimit`` is a deadline that starts when it is made, so one made at import would be over before a late test of a long run uses it."""
    return TimeLimit.probe("a stand-in TargetP", 60)


PROTEINS = [("P1", "MKKLLAVVLLAAAGLAAAQ"), ("P2", "MLRAASRLAKAGGRAYSTA"), ("P3", "MSTEQQPLKKQHVELAA")]


class TestRunningTheProgram:
    def test_the_command_is_the_documented_one_and_the_summary_is_read_against_what_was_sent(self, program, tmp_path, monkeypatch):
        set_calls(tmp_path, monkeypatch, {"MKKLLAVVLLAAAGLAAAQ": "SP", "MLRAASRLAKAGGRAYSTA": "mTP"})
        run = targetp.run_targetp(PROTEINS, program=program, limit=fresh_limit(), cpus=2)
        assert [c.prediction for c in run.calls] == ["SP", "mTP", "noTP"]
        [args] = invocations(tmp_path)
        assert args[0] == "-fasta" and args[2:4] == ["-org", "non-pl"] and args[4:6] == ["-format", "short"] and args[6] == "-tmp" and args[8] == "-prefix"
        assert len(args) == 10  # no other option: -plot, -mature, -gff3, -batch and -stdout are not asked for
        assert run.summary.startswith("# TargetP-2.0") and run.command[0] == str(program) and "a stand-in run" in run.console

    def test_the_fasta_names_each_protein_by_its_id_alone_and_drops_a_terminal_stop(self):
        assert targetp.fasta_text([("P1", "MKKL*"), ("P2", "MA")]) == ">P1\nMKKL\n>P2\nMA\n"

    def test_the_scratch_files_are_removed_with_the_run(self, program, tmp_path, monkeypatch):
        run = targetp.run_targetp(PROTEINS, program=program, limit=fresh_limit())
        [args] = invocations(tmp_path)
        assert not Path(args[1]).exists() and not Path(args[7]).exists() and run.calls

    @pytest.mark.parametrize(
        "mode, expected",
        [
            ("crash", r"exited with 2:\na stand-in error"),
            ("nosummary", "wrote no targetp_summary.targetp2"),
            ("drop", r"no answer for \['P1'\]"),
            ("extra", r"not sent: \['not_sent'\]"),
            ("duplicate", "second time"),
            ("badlabel", "calls 'BAD'"),
            ("badheader", "probability column 'cTP'"),
        ],
    )
    def test_a_program_that_fails_or_answers_something_else_is_a_loud_error(self, program, monkeypatch, mode, expected):
        monkeypatch.setenv("T681_MODE", mode)
        with pytest.raises(targetp.TargetPError, match=expected):
            targetp.run_targetp(PROTEINS, program=program, limit=fresh_limit())

    def test_a_missing_program_and_no_protein_are_refused_without_a_process(self, tmp_path):
        with pytest.raises(targetp.TargetPError, match="does not exist: run 'funsuite setup --tools targetp"):
            targetp.run_targetp(PROTEINS, program=tmp_path / "nowhere" / "targetp", limit=fresh_limit())
        with pytest.raises(targetp.TargetPError, match="no protein sequence"):
            targetp.run_targetp([], program=tmp_path / "targetp", limit=fresh_limit())

    def test_a_program_that_cannot_start_is_one_error(self, tmp_path):
        broken = tmp_path / "targetp"
        broken.write_text("#!/nonexistent/interpreter\n")
        broken.chmod(0o755)
        with pytest.raises(targetp.TargetPError, match="cannot run"):
            targetp.run_targetp(PROTEINS, program=broken, limit=fresh_limit())

    def test_a_run_past_its_limit_is_stopped(self, tmp_path):
        slow = tmp_path / "targetp"
        slow.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(30)\n")
        slow.chmod(0o755)
        with pytest.raises(ToolTimeoutError):
            targetp.run_targetp(PROTEINS, program=slow, limit=TimeLimit.probe("a slow stand-in", 0.5))

    def test_the_version_probe_records_the_text_and_the_status_and_never_judges_them(self, program, tmp_path):
        found = targetp.probe_version(program, limit=fresh_limit())
        assert found == {"text": "TargetP version 2.0 (a stand-in, not TargetP)", "returncode": 1, "problem": None}  # Predector accepts exit status 1
        silent = tmp_path / "silent"
        silent.write_text("#!/bin/sh\nexit 0\n")
        silent.chmod(0o755)
        assert targetp.probe_version(silent, limit=fresh_limit()) == {"text": None, "returncode": 0, "problem": None}
        missing = targetp.probe_version(tmp_path / "missing", limit=fresh_limit())
        assert missing["text"] is None and missing["returncode"] is None and "missing" in missing["problem"]


# --------------------------------------------------------------------------------------------------
# The annotator
# --------------------------------------------------------------------------------------------------

SP_GENE, MTP_GENE = "AFUA_6G14060", "AFUA_6G03540"


@pytest.fixture
def chosen(program, tmp_path, monkeypatch):
    """TargetP 'chosen and installed': the setup says so, the program is the stand-in; the stand-in calls ``SP_GENE`` SP and ``MTP_GENE`` mTP."""
    proteins = _proteins()
    set_calls(tmp_path, monkeypatch, {proteins[SP_GENE]: "SP", proteins[MTP_GENE]: "mTP"})

    def setup(limit=None):
        return TargetPSetup(
            installed=True, root=tmp_path / "pkg", program=program, version="2.0", manifest_sha256="b" * 64,
            version_output=targetp.probe_version(program, limit=fresh_limit()),
        )

    monkeypatch.setattr(localization, "targetp_setup", setup)
    return program


class TestTheAnnotator:
    def test_an_sp_call_is_one_signal_peptide_row_and_the_other_calls_make_none(self, tmp_path, chosen):
        sample = _tree(tmp_path / "tree")
        report = _run(sample)
        [row] = _rows(sample, SP_GENE, "signal_peptide", tool="TargetP")
        assert (row["feature_id"], row["feature_label"], row["q_start"], row["q_end"], row["score"], row["level_hint"]) == (
            "TargetP:SP", "signal peptide (TargetP 2.0)", "1", "22", "0.97", "E4"
        )
        assert (row["tool"], row["tool_version"], row["method"]) == ("TargetP", "2.0", "upstream:targetp@2.0")
        q = row["qualifiers"]
        assert q["probabilities"] == {"noTP": 0.02, "SP": 0.97, "mTP": 0.01} and q["organism_group"] == "non-pl" and q["protein_fragment"] is False
        assert q["cleavage_site"] == {"presequence_ends": 22, "mature_starts": 23, "residues": "VLA-VT", "probability": 0.643}
        assert [r for r in _rows(sample, tool="TargetP")] == [row]  # the mTP gene and the five noTP genes have no TargetP row
        runs = _runs(report)
        assert (runs["TargetP"].status, runs["TargetP"].tool_version, runs["TargetP"].version_source) == ("done", "2.0", "pinned")
        assert runs["TargetP"].keys_with_rows == 1 and runs["TargetP"].keys_searched == 7

    def test_the_summary_counts_every_call_from_the_summaries_the_chunks_keep(self, tmp_path, chosen):
        sample = _tree(tmp_path / "tree")
        summary = _summary(_run(sample))["targetp"]
        assert summary["status"] == "run" and summary["version"] == "2.0" and summary["method"] == "upstream:targetp@2.0"
        assert summary["calls"] == {"noTP": 5, "SP": 1, "mTP": 1} and summary["genes_by_call"] == {"noTP": 5, "SP": 1, "mTP": 1}
        assert (summary["proteins_predicted_now"], summary["proteins_from_cache"], summary["process_runs"], summary["proteins_answered"]) == (7, 0, 1, 7)
        assert summary["version_output"]["text"].startswith("TargetP version 2.0") and summary["unreadable_summaries"] == []
        # the mTP call is information the rows do not carry: it is in the summary the chunk keeps, as the program wrote it
        [kept] = list((sample / step_reports.BGC_ANNOTATE_RAW_DIR / "localization").glob("*/targetp_summary.targetp2"))
        assert "\tmTP\t" in kept.read_text() and kept.read_text().startswith("# TargetP-2.0")

    def test_a_rerun_reads_the_cache_and_runs_no_second_process_and_writes_the_same_bytes(self, tmp_path, chosen):
        sample = _tree(tmp_path / "tree")
        _run(sample)
        first = (sample / step_reports.bgc_annotate_evidence_table("localization")).read_bytes()
        report = _run(sample)
        assert sum(1 for args in invocations(tmp_path) if args[0] == "-fasta") == 1
        assert (sample / step_reports.bgc_annotate_evidence_table("localization")).read_bytes() == first
        summary = _summary(report)["targetp"]
        assert (summary["proteins_predicted_now"], summary["proteins_from_cache"], summary["process_runs"]) == (0, 7, 0)
        assert summary["calls"] == {"noTP": 5, "SP": 1, "mTP": 1}  # counted from the kept summaries, cache included

    def test_a_new_reading_of_the_rules_re_reads_the_kept_summary_and_runs_no_second_process(self, tmp_path, chosen, monkeypatch):
        # T330: the PTS rules are the reading, not the tool run: the chunk's kept summary is read again, TargetP is not started
        sample = _tree(tmp_path / "tree")
        first = _run(sample)
        table = (sample / step_reports.bgc_annotate_evidence_table("localization")).read_bytes()
        monkeypatch.setattr(localization, "PTS_ROWS_VERSION", "3")
        second = _run(sample)
        assert sum(1 for args in invocations(tmp_path) if args[0] == "-fasta") == 1
        cache = second.metadata["cache"]["localization"]
        assert cache["cache_key"] == first.metadata["cache"]["localization"]["cache_key"] and (cache["chunks_reread"], cache["chunks_run"]) == (1, 0)
        assert (sample / step_reports.bgc_annotate_evidence_table("localization")).read_bytes() == table  # the TargetP row among the same bytes
        assert [r["feature_id"] for r in _rows(sample, SP_GENE, "signal_peptide", tool="TargetP")] == ["TargetP:SP"]
        assert _summary(second)["targetp"]["calls"] == {"noTP": 5, "SP": 1, "mTP": 1}

    def test_choosing_it_changes_the_cache_key_and_not_choosing_it_leaves_the_key_as_it_was(self, tmp_path, chosen, monkeypatch):
        with_targetp = _run(_tree(tmp_path / "a")).metadata["cache"]["localization"]["cache_key"]
        monkeypatch.setattr(localization, "targetp_setup", lambda limit=None: TargetPSetup(installed=False, note=f"{NOT_CHOSEN}: x"))
        without = _run(_tree(tmp_path / "b")).metadata["cache"]["localization"]["cache_key"]
        assert with_targetp != without
        assert without == GOLDEN["_localization_default_run"]["cache_key"]  # the key the code without TargetP writes for the same tree (T330 moved the PTS rules to the reading key, so it is no longer the one T681's base wrote)

    def test_without_it_the_rows_and_the_cache_key_are_the_bases(self, tmp_path):
        sample = _tree(tmp_path / "tree")
        report = _run(sample)
        golden = GOLDEN["_localization_default_run"]
        table = (sample / step_reports.bgc_annotate_evidence_table("localization")).read_bytes()
        assert report.metadata["cache"]["localization"]["cache_key"] == golden["cache_key"]
        assert hashlib.sha256(table).hexdigest() == golden["table_sha256"] and len(_table(sample)) == golden["rows"]
        assert not any(row["tool"] == "TargetP" for row in _table(sample))

    def test_not_chosen_it_is_a_not_requested_tool_run_with_the_reason_and_no_row(self, tmp_path):
        sample = _tree(tmp_path / "tree")
        report = _run(sample)
        run_ = _runs(report)["TargetP"]
        assert run_.status == "not_requested" and run_.reason.startswith(NOT_CHOSEN) and "not installed" not in run_.reason
        assert "funsuite setup --tools targetp --licensed-package" in run_.reason
        summary = _summary(report)["targetp"]
        assert summary["status"] == NOT_CHOSEN and summary["why"] == run_.reason

    def test_a_failing_program_fails_the_chunk_with_what_it_printed_and_leaves_no_table(self, tmp_path, chosen, monkeypatch):
        sample = _tree(tmp_path / "tree")
        monkeypatch.setenv("T681_MODE", "crash")
        report = _run(sample)
        failed = [r for r in report.tool_runs if r.annotator == "localization" and r.status == "failed"]
        assert failed and "exited with 2" in failed[0].reason and "a stand-in error" in failed[0].reason
        assert not (sample / step_reports.bgc_annotate_evidence_table("localization")).exists()
        monkeypatch.delenv("T681_MODE")
        assert _runs(_run(sample))["TargetP"].status == "done"  # the next run redoes the chunk

    def test_a_change_of_the_scope_runs_targetp_on_the_protein_it_adds_alone(self, tmp_path, chosen):
        from test_annotation_localization import _without

        sample = _tree(tmp_path / "tree")
        _without(sample, SP_GENE)
        _run(sample)
        _without(sample)
        report = _run(sample)
        fasta_runs = [args for args in invocations(tmp_path) if args[0] == "-fasta"]
        assert len(fasta_runs) == 2
        summary = _summary(report)["targetp"]
        assert (summary["proteins_predicted_now"], summary["proteins_from_cache"]) == (1, 6)
        assert [r["feature_id"] for r in _rows(sample, SP_GENE, "signal_peptide", tool="TargetP")] == ["TargetP:SP"]

    def test_the_other_spelling_of_the_labels_gives_the_same_rows(self, tmp_path, chosen, monkeypatch):
        first = _tree(tmp_path / "a")
        _run(first)
        by_mtp = _rows(first, tool="TargetP")
        monkeypatch.setenv("T681_DIALECT", "mt")
        second = _tree(tmp_path / "b")
        _run(second)
        by_mt = _rows(second, tool="TargetP")
        assert [(r["feature_id"], r["score"], r["qualifiers"]["prediction"]) for r in by_mtp] == [(r["feature_id"], r["score"], r["qualifiers"]["prediction"]) for r in by_mt]
        assert by_mtp[0]["qualifiers"]["label_in_summary"] == "SP" and by_mt[0]["qualifiers"]["label_in_summary"] == "SP"

    def test_a_chosen_copy_that_is_not_ready_fails_loudly_and_a_declined_one_is_not_checked(self, monkeypatch):
        monkeypatch.setattr(localization, "is_requested", lambda tool: True)
        monkeypatch.setattr(localization, "check_targetp_health", lambda: {"ready": False, "errors": ["targetp-2.0/bin/targetp is not executable"]})
        with pytest.raises(RuntimeError, match="was chosen at setup but is not ready: targetp-2.0/bin/targetp is not executable"):
            localization.targetp_setup()
        monkeypatch.setattr(localization, "is_requested", lambda tool: False)
        setup = localization.targetp_setup()
        assert setup.installed is False and setup.note.startswith(NOT_CHOSEN)

    def test_the_wiring(self):
        assert Localization.optional_licensed_tools == ("deeploc2", "targetp")
        assert vocabulary().feature_types["signal_peptide"].emitters[0].annotator == "localization"  # no new feature type: the vocabulary is not changed
        assert localization.TARGETP_SP_FEATURE_ID == "TargetP:SP"

    def test_a_row_is_valid_and_a_non_sp_call_makes_none(self):
        [call_sp, call_mtp, call_no] = targetp.parse_summary(summary_text({"P1": "SP", "P2": "mTP", "P3": "noTP"}), ["P1", "P2", "P3"])
        [row] = targetp_rows(call_sp, "2.0")
        AnnotationEvidence.create(**row, locus_tag="G1", bgc_ids=["BGC_1"], seq_key=_key("AFUA_6G14060"), annotator="localization")
        assert targetp_rows(call_mtp, "2.0") == [] and targetp_rows(call_no, "2.0") == []
        fragment = dataclasses.replace(call_sp, cleavage=None, fragment=True, cleavage_text="CS pos: ?. Probable protein fragment")
        [row] = targetp_rows(fragment, "2.0")
        assert (row["q_start"], row["q_end"], row["qualifiers"]["protein_fragment"]) == (None, None, True)


# --------------------------------------------------------------------------------------------------
# The secretion class
# --------------------------------------------------------------------------------------------------


def targetp_sp(gene: str = "G1", end: int = 22) -> AnnotationEvidence:
    """TargetP 2.0's signal-peptide call, as ``localization`` writes it."""
    return ev(
        "localization", "signal_peptide", "TargetP:SP", gene, tool="TargetP", q_start=1, q_end=end, score=0.97, score_kind="probability", level_hint="E4",
        qualifiers={"prediction": "SP", "organism_group": "non-pl"},
    )


class TestTheSecretionClass:
    def test_a_protein_signalp_finds_no_signal_peptide_for_and_targetp_does_is_targetp_only(self):
        gene = secretion([targetp_sp(), deeploc("G1", "Cytoplasm")], tool_runs=TARGETP_RUNS)
        assert (gene.secretion_class, gene.secretion_reasons, gene.gpi_proxy) == ("targetp_only", [REASON], None)
        assert (gene.role, gene.level) == ("unknown", "E5")  # a hint: it sets no role and no level
        assert "Secretion class targetp_only (targetp_disagrees_with_signalp)" in gene.summary and "it sets no role" in gene.summary

    def test_the_targetp_row_is_the_evidence_of_the_class(self):
        row = targetp_sp()
        assert row.evidence_id in secretion([row, deeploc("G1", "Cytoplasm")], tool_runs=TARGETP_RUNS).evidence_ids

    def test_a_signal_peptide_only_one_tool_finds_is_never_classical_and_no_check_is_made_of_it(self):
        # a helix after the TargetP signal peptide, an ER signal or a lipid anchor: none of that is read for a signal peptide SignalP did not find
        gene = secretion([targetp_sp(end=20), helix(start=60, end=80), er(), lipid(), deeploc("G1", "Cell membrane")], tool_runs=TARGETP_RUNS)
        assert (gene.secretion_class, gene.secretion_reasons) == ("targetp_only", [REASON])

    def test_targetp_only_wins_over_deeploc_s_extracellular_which_stays_in_the_evidence(self):
        gene = secretion([targetp_sp(), deeploc("G1", "Extracellular")], tool_runs=TARGETP_RUNS)
        assert gene.secretion_class == "targetp_only"

    def test_both_calling_a_signal_peptide_agree_and_the_class_is_what_signalp_s_rules_give(self):
        gene = secretion([sp(), targetp_sp(), deeploc("G1", "Extracellular")], tool_runs=TARGETP_RUNS)
        assert (gene.secretion_class, gene.secretion_reasons) == ("classical", [])
        retained = secretion([sp(end=20), targetp_sp(), helix(start=60, end=80), deeploc("G1", "Cell membrane")], tool_runs=TARGETP_RUNS)
        assert (retained.secretion_class, retained.secretion_reasons) == ("sp_retained", ["tm_helix_after_signal_peptide"])

    def test_neither_calling_one_agree_too_and_the_class_does_not_move(self):
        for rows, expected in (([deeploc("G1", "Cytoplasm")], "not_secreted"), ([deeploc("G1", "Extracellular")], "deeploc_extracellular_only")):
            gene = secretion(rows, tool_runs=TARGETP_RUNS)
            assert (gene.secretion_class, gene.secretion_reasons) == (expected, [])

    def test_a_signal_peptide_targetp_does_not_call_keeps_its_class_and_carries_the_reason_last(self):
        classical = secretion([sp(), deeploc("G1", "Extracellular")], tool_runs=TARGETP_RUNS)
        assert (classical.secretion_class, classical.secretion_reasons) == ("classical", [REASON])
        retained = secretion([sp(), helix(), er(), lipid(), deeploc("G1", "Cell membrane")], tool_runs=TARGETP_RUNS)
        assert (retained.secretion_class, retained.secretion_reasons) == (
            "sp_retained", ["tm_helix_after_signal_peptide", "er_retention_signal", "gpi_anchor_proxy", REASON]
        )
        topology = secretion([sp(), deeploc("G1", "Extracellular")], tool_runs=[r for r in TARGETP_RUNS if r.tool != "DeepTMHMM2"])
        assert (topology.secretion_class, topology.secretion_reasons) == ("topology_not_assessed", ["no_tm_source_run", REASON])
        gpi = secretion([sp(), deeploc("G1", "Extracellular")], tool_runs=TARGETP_RUNS, res=resources(None))
        assert (gpi.secretion_class, gpi.secretion_reasons) == ("gpi_not_assessed", ["gpi_proxy_not_used", REASON])

    def test_signalp_not_run_gives_no_class_even_when_targetp_ran(self):
        runs = [*ALL_DONE, done("localization", "TargetP")]
        gene = secretion([targetp_sp(), deeploc("G1", "Extracellular")], tool_runs=runs)
        assert (gene.secretion_class, gene.secretion_reasons) == (None, [])  # TargetP is a second opinion beside SignalP, never in its place

    def test_targetp_not_run_reads_no_targetp_row(self):
        # a stray row of a tool that did not run (a tree annotated with it and read without it) is not read
        gene = secretion([targetp_sp(), deeploc("G1", "Cytoplasm")])
        assert (gene.secretion_class, gene.secretion_reasons) == ("not_secreted", [])
        gene = secretion([sp(), deeploc("G1", "Extracellular")])
        assert (gene.secretion_class, gene.secretion_reasons) == ("classical", [])

    def test_the_summary_counts_the_disagreements_in_each_direction(self):
        rows = [
            sp("A"), targetp_sp("A"), deeploc("A", "Extracellular"),  # agree: a signal peptide
            sp("B"), deeploc("B", "Extracellular"),  # SignalP only
            targetp_sp("C"), deeploc("C", "Cytoplasm"),  # TargetP only
            deeploc("D", "Cytoplasm"),  # agree: none
        ]
        result = reconcile_run(rows, ["A", "B", "C", "D"], tool_runs=TARGETP_RUNS, res=resources())
        summary = result.summary["secretion"]
        assert summary["genes_by_class"]["targetp_only"] == 1 and summary["genes_by_reason"] == {REASON: 2}
        targetp_summary = summary["targetp"]
        assert (targetp_summary["tool"], targetp_summary["ran"], targetp_summary["class"], targetp_summary["reason"]) == ("TargetP", True, "targetp_only", REASON)
        assert (targetp_summary["genes_compared"], targetp_summary["agree_signal_peptide"], targetp_summary["agree_none"]) == (4, 1, 1)
        assert (targetp_summary["signalp_only"], targetp_summary["targetp_only"], targetp_summary["genes_in_disagreement"]) == (1, 1, 2)
        assert (targetp_summary["signalp_only_locus_tags"], targetp_summary["targetp_only_locus_tags"]) == (["B"], ["C"])

    def test_without_targetp_the_summary_says_not_assessed_never_zero(self):
        result = reconcile_run([sp(), deeploc("G1", "Extracellular")], tool_runs=SECRETION_RUNS, res=resources())
        targetp_summary = result.summary["secretion"]["targetp"]
        assert targetp_summary["ran"] is False and targetp_summary["genes_compared"] is None and targetp_summary["genes_in_disagreement"] is None
        assert result.summary["secretion"]["genes_by_class"]["targetp_only"] == 0

    def test_the_model_accepts_the_new_value_and_reason_and_keeps_its_rules(self):
        base = {
            "locus_tag": "G1", "bgc_ids": ["BGC_1"], "role": "unknown", "level": "E5", "summary": "Unknown (E5).",
            "method": "funsuite-heuristic:annotation-reconcile", "tools_run": ["localization"],
        }
        GeneAnnotation.model_validate({**base, "secretion_class": "targetp_only", "secretion_reasons": [REASON]})
        GeneAnnotation.model_validate({**base, "secretion_class": "classical", "secretion_reasons": [REASON]})
        GeneAnnotation.model_validate({**base, "secretion_class": "sp_retained", "secretion_reasons": ["er_retention_signal", REASON]})
        for bad, says in (
            ({"secretion_class": "targetp_only", "secretion_reasons": []}, "targetp_only gene's one reason"),
            ({"secretion_class": "targetp_only", "secretion_reasons": ["er_retention_signal"]}, "targetp_only gene's one reason"),
            ({"secretion_class": "classical", "secretion_reasons": ["er_retention_signal"]}, "classical gene has no secretion reason"),
            ({"secretion_class": "not_secreted", "secretion_reasons": [REASON]}, "not_secreted gene has no secretion reason"),
            ({"secretion_class": "deeploc_extracellular_only", "secretion_reasons": [REASON]}, "has no secretion reason"),
            ({"secretion_class": "sp_retained", "secretion_reasons": [REASON]}, "sp_retained gene says why"),
            ({"secretion_class": "gpi_not_assessed", "secretion_reasons": [REASON]}, "gpi_not_assessed gene says why"),
        ):
            with pytest.raises(ValueError, match=says):
                GeneAnnotation.model_validate({**base, **bad})

    def test_the_policies_state_the_class_the_reason_and_the_tool(self):
        res = rc.load_resources()
        assert tuple(int(part) for part in res.versions["policies"].split(".")) >= (1, 35, 0)  # T681 made 1.35.0; T686's P19 made 1.36.0
        policy = res.policies["secretion"]
        assert policy["targetp"] == {
            "tool": "TargetP",
            "signal_peptide": {"feature_type": "signal_peptide", "feature_ids": ["TargetP:SP"]},
            "only_class": "targetp_only",
            "disagreement_reason": REASON,
        }
        assert policy["targetp"]["tool"] == targetp.TARGETP_TOOL and policy["targetp"]["signal_peptide"]["feature_ids"] == [localization.TARGETP_SP_FEATURE_ID]
        assert policy["classes"] == ["classical", "sp_retained", "topology_not_assessed", "gpi_not_assessed", "targetp_only", "deeploc_extracellular_only", "not_secreted"]

    def test_the_resource_check_refuses_a_policy_without_the_section_or_with_a_class_the_model_does_not_know(self):
        from test_annotation_reconcile import RESOURCES, resources_with

        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        start = text.index("  targetp:\n    tool: TargetP")
        without = text[:start] + text[text.index("  # Its classes, strongest claim first"):]
        with pytest.raises(rc.ReconciliationResourceError, match="no targetp section"):
            resources_with(policies=without)
        with pytest.raises(rc.ReconciliationResourceError):
            resources_with(policies=text.replace("only_class: targetp_only", "only_class: targetp_alone"))
        with pytest.raises(rc.ReconciliationResourceError):
            resources_with(policies=text.replace("disagreement_reason: targetp_disagrees_with_signalp", "disagreement_reason: they_differ"))


# --------------------------------------------------------------------------------------------------
# Acceptance: without TargetP every existing class is what it was
# --------------------------------------------------------------------------------------------------


class TestWithoutTargetPNothingChanges:
    @pytest.mark.parametrize("name", sorted(scenarios()))
    def test_every_scenario_is_what_the_base_said_of_it(self, name):
        """The golden file is what the code the card branched from said of the same rows (policies 1.34.0), written by running ``tests/secretion_scenarios.py`` on it."""
        assert json.loads(json.dumps(scenario_facts(scenarios()[name]), sort_keys=True, default=str)) == GOLDEN[name]

    def test_the_scenarios_cover_every_class_and_reason_that_existed(self):
        classes = {facts["secretion_class"] for name, facts in GOLDEN.items() if not name.startswith("_")}
        reasons = {reason for name, facts in GOLDEN.items() if not name.startswith("_") for reason in facts["secretion_reasons"]}
        assert classes == {*OLD_CLASSES, None}
        assert reasons == {
            "tm_helix_after_signal_peptide", "er_retention_signal", "gpi_anchor_proxy", "no_tm_source_run", "deeptmhmm2_no_full_length_topology", "deeploc_not_run", "gpi_proxy_not_used",
        }

    def test_the_real_af293_records_the_web_tests_use_load_unchanged_under_the_new_model(self):
        """Real served Af293 genes (BGC_038, BGC_043, BGC_044 and the ER-retention gene of BGC_004; written before the card): their classes and reasons validate."""
        records = json.loads((REPO_ROOT / "web" / "src" / "tests" / "localizationSecretion.records.json").read_text(encoding="utf-8"))
        genes = [GeneAnnotation.model_validate(gene["annotation"]) for bgc in records["bgcs"] for gene in bgc["genes"] if gene.get("annotation")]
        assert len(genes) == 93
        assert {g.secretion_class for g in genes} == {"not_secreted", "classical", "sp_retained", "deeploc_extracellular_only"}
        assert {tuple(g.secretion_reasons) for g in genes} == {(), ("gpi_anchor_proxy",), ("er_retention_signal",), ("tm_helix_after_signal_peptide",)}
        assert all(REASON not in g.secretion_reasons and g.secretion_class != "targetp_only" for g in genes)
        old = records["metadata"]["reconciliation"]["secretion"]["genes_by_class"]
        assert set(old) == set(OLD_CLASSES)  # a report written before the card has no targetp_only count: the web reads it as it did

    def test_the_policies_text_keeps_the_old_sections_and_adds_only_the_new_ones(self):
        base = (REPO_ROOT / "src" / "funsuite_bgc_np" / "resources" / "annotation_policies.yaml").read_text(encoding="utf-8")
        secretion_section = base[base.index("\nsecretion:\n"):base.index("\nvirulence:\n")]
        assert "classes: [classical, sp_retained, topology_not_assessed, gpi_not_assessed, targetp_only, deeploc_extracellular_only, not_secreted]" in secretion_section
        for old in ("gpi_proxy_min_ppv: gpi_proxy_min_ppv", "er_retention: {feature_type: er_retention_signal, qualifier: classical_basis, value: true}", "extracellular_label: Extracellular"):
            assert old in secretion_section


# --------------------------------------------------------------------------------------------------
# The gate rule (item 3)
# --------------------------------------------------------------------------------------------------


class TestTheSecretionClassGatesStrengthNeverExistence:
    def test_the_rule_is_written_as_data_in_the_virulence_section_of_the_policies(self):
        gate = rc.load_resources().policies["virulence"]["secretion_gate"]
        assert gate["never_decides_existence"] is True and gate["reads"] == "secretion_class"
        assert "never its existence" in gate["rule"] and "raise or lower" in gate["rule"] and "None" in gate["rule"]
        assert set(gate["applies_to_feature_types"]) <= set(vocabulary().feature_types)
        assert gate["raises"] == {"classes": ["classical"], "feature_type": "virulence_family", "family_class": "effector_specific", "from": "E3", "to": "E2"}
        assert vt.CLASSICAL in gate["raises"]["classes"] and vt.family_level("effector_specific", "classical") == gate["raises"]["to"]
        assert vt.family_level("effector_specific", None) == gate["raises"]["from"]

    @pytest.mark.parametrize("secretion_class", [None, "classical", "sp_retained", "topology_not_assessed", "gpi_not_assessed", "targetp_only", "deeploc_extracellular_only", "not_secreted"])
    @pytest.mark.parametrize("family_class", ["effector_specific", "virulence_associated", "context_only"])
    def test_no_secretion_class_removes_a_row_it_only_sets_the_level(self, family_class, secretion_class):
        level = vt.family_level(family_class, secretion_class)  # an answer for every class: there is no class for which a row has no level
        assert level in vt.LEVELS
        # only `classical` moves a level today; `targetp_only` (a signal peptide one tool of two finds) leaves it where it is without the class
        assert level == vt.family_level(family_class, "classical" if secretion_class == "classical" else None)

    def test_a_protein_that_is_not_secreted_and_carries_toxa_still_has_its_row_at_the_lower_level(self):
        """The card's acceptance: PF11584 on a protein with no signal peptide at all (DeepLoc: Cytoplasm) gets its row, at E3, with the E2 it would have if classical."""
        cytoplasmic = [{**deeploc_row("Cytoplasm"), "feature_type": "subcellular_location"}]
        [hit] = hits_of(rows_read(interproscan_ingest=[domain("PF11584")], localization=cytoplasmic))
        row = row_of(hit)
        assert row["feature_id"] == "PF11584" and row["level_hint"] == "E3"
        assert row["qualifiers"]["level_if_classically_secreted"] == "E2" and row["qualifiers"]["secretion_class_read"] is False


# --------------------------------------------------------------------------------------------------
# The track-dependent GPI call (item 4)
# --------------------------------------------------------------------------------------------------


def signalp_row(end: int = 22) -> dict[str, Any]:
    """SignalP 6's Sec/SPI signal peptide as ``localization`` writes it (a row dict of ``Annotator.reads_rows``)."""
    return {
        "tool": "SignalP", "tool_version": "6.0i", "method": upstream_method("signalp", "6.0i"), "db_name": None, "db_version": None,
        "feature_type": "signal_peptide", "feature_id": "SignalP:SignalP-Sec-SPI", "feature_label": "Sec/SPI", "q_start": 1, "q_end": end,
        "evidence_class": "ml_prediction", "level_hint": "E3", "qualifiers": {"member": "SignalP-Euk"},
    }


def deeploc_row(label: str, *, call: str = "localization", model: str = "Fast", version: str = "2.1") -> dict[str, Any]:
    """A DeepLoc 2.1 row as ``localization`` writes it."""
    prefix = "DeepLoc:" if call == "localization" else "DeepLoc:membrane_type:"
    return {
        "tool": "DeepLoc", "tool_version": version, "method": upstream_method("deeploc", version), "db_name": None, "db_version": None,
        "feature_type": "subcellular_location", "feature_id": prefix + "_".join(label.split()), "feature_label": label, "q_start": None, "q_end": None,
        "evidence_class": "ml_prediction", "level_hint": "E4", "qualifiers": {"call": call, "model": model},
    }


LIPID = deeploc_row("Lipid anchor", call="membrane_type")
CYTOPLASM = deeploc_row("Cytoplasm")
CALIBRATION = gpi_proxy.parse_calibration(calibration_record(0.90))


def gpi_hits(rows: list[dict[str, Any]], calibration: gpi_proxy.GpiCalibration | None = CALIBRATION, min_ppv: float = 0.80):
    index = vt.FamilyIndex.of(vt.load_table().families)
    return vt.protein_hits(index, {"localization": {"P1": rows}}, "P1", vt.GpiContext(calibration, min_ppv))


class TestGpiAnchoredCellWall:
    def test_the_entry_is_t680_s_resource_s_and_fits_its_schema(self):
        [entry] = [f for f in vt.load_table().families if f.id == vt.GPI_FAMILY_ID]
        assert (entry.source, entry.track, entry.klass, entry.annotator) == ("gpi_proxy", "animal", "virulence_associated", "localization")
        assert {r.doi for r in entry.references} == {"10.1128/MMBR.00037-06", "10.1186/1471-2164-12-192"} and entry.caveat
        assert entry.accessions() == {"gpi_proxy": gpi_proxy.GPI_PROXY_METHOD}

    def test_a_positive_usable_proxy_writes_the_row_at_e3_with_both_rows_as_its_evidence(self):
        [hit] = gpi_hits([signalp_row(), LIPID, CYTOPLASM])
        row = row_of(hit)
        assert (row["feature_type"], row["feature_id"], row["feature_label"], row["level_hint"], row["evidence_class"]) == (
            "virulence_family", "gpi_anchored_cell_wall", "GPI-anchored cell-wall protein (adhesin class)", "E3", "sequence_model_match",
        )
        q = row["qualifiers"]
        assert (q["family_class"], q["track"], q["source_annotator"], q["source_feature_type"]) == ("virulence_associated", "animal", "localization", "gpi_proxy")
        assert q["source_feature_ids"] == ["DeepLoc:membrane_type:Lipid_anchor", "SignalP:SignalP-Sec-SPI"] and q["source_row_count"] == 2
        assert q["gpi_proxy"]["reading"] == "positive" and q["gpi_proxy"]["used"] is True and q["gpi_proxy"]["method"] == gpi_proxy.GPI_PROXY_METHOD
        assert "reaches the minimum" in q["gpi_proxy"]["usability"] and q["gpi_proxy"]["calibration_sha256"] == CALIBRATION.sha256
        assert q["level_if_classically_secreted"] == "E3" and q["secretion_class_read"] is False
        assert (row["q_start"], row["q_end"]) == (1, 22)
        AnnotationEvidence.create(**row, locus_tag="G1", bgc_ids=["BGC_1"], seq_key=_key("AFUA_6G14060"), annotator=vt.ANNOTATOR)

    def test_it_is_written_only_when_the_proxy_is_positive(self):
        assert gpi_hits([signalp_row(), CYTOPLASM, deeploc_row("Soluble", call="membrane_type")]) == []  # a signal peptide and no lipid anchor
        assert gpi_hits([LIPID, CYTOPLASM]) == []  # a lipid anchor and no signal peptide
        assert gpi_hits([signalp_row()]) == []  # DeepLoc made no row for it
        assert gpi_hits([]) == []

    @pytest.mark.parametrize(
        "calibration, min_ppv",
        [
            (None, 0.80),  # never measured
            (gpi_proxy.parse_calibration(calibration_record(0.70)), 0.80),  # PPV under the minimum
            (CALIBRATION, 0.95),  # the minimum is the defaults' number
        ],
    )
    def test_the_proxy_usability_gate_of_the_secretion_class_applies_unchanged(self, calibration, min_ppv):
        assert gpi_hits([signalp_row(), LIPID, CYTOPLASM], calibration, min_ppv) == []

    def test_a_calibration_under_another_deeploc_model_or_release_is_not_used(self):
        for model, version in (("Accurate", "2.1"), ("Fast", "2.0")):
            rows = [signalp_row(), deeploc_row("Lipid anchor", call="membrane_type", model=model, version=version), deeploc_row("Cytoplasm", model=model, version=version)]
            assert gpi_hits(rows) == []

    def test_the_reading_is_the_one_reconciliation_makes_of_the_same_rows(self):
        """``read_proxy`` (the annotator's) and ``reconcile._secretion`` (the secretion class's) are two readings of one rule: they agree on every scenario."""
        used = 0
        for name, scenario in scenarios().items():
            rows = [row for row in scenario["rows"] if isinstance(row, AnnotationEvidence)]
            as_dicts = [{**row.model_dump(), "qualifiers": row.qualifiers} for row in rows]
            calibration = None if scenario.get("ppv", 0.90) is None else gpi_proxy.parse_calibration(
                calibration_record(scenario.get("ppv", 0.90))
            )
            reading = gpi_proxy.read_proxy(as_dicts, calibration, 0.80)
            result = reconcile_run(rows, tool_runs=scenario["runs"], res=resources(scenario.get("ppv", 0.90)))
            gene = result.genes[0]
            if gene.secretion_class is None or not reading.signal_peptides:
                continue
            if any(row.get("tool") == "DeepLoc" for row in as_dicts):
                assert (gene.gpi_proxy == "positive") == reading.positive, name
                used += 1 if reading.positive and reading.usable else 0
                assert ("gpi_anchor_proxy" in gene.secretion_reasons) == (reading.positive and reading.usable), name
        assert used >= 2  # the scenarios hold a usable positive proxy

    def test_a_step_run_writes_it_under_an_animal_or_both_host_and_says_why_not_under_the_others(self, tmp_path, monkeypatch):
        from test_annotation_runner import _table_rows, _write_tree
        from test_annotation_virulence_families import runs_of, stand_in

        monkeypatch.setattr("funsuite_bgc_np.bgc_annotate.virulence_families._gpi_context", lambda: vt.GpiContext(CALIBRATION, 0.80))
        saved = dict(ANNOTATORS)
        ANNOTATORS.clear()
        try:
            results = {}
            for host in ("unknown", "plant", "animal", "both"):
                sample = _write_tree(tmp_path / host)
                annotators: list[Annotator] = [
                    stand_in("interproscan_ingest", {"MKLP": [domain("PF05730", 12, 88)]}),
                    stand_in("localization", {"MKLP": [signalp_row(), LIPID, CYTOPLASM]}),
                    VirulenceFamilies(),
                ]
                for annotator in annotators:
                    ANNOTATORS[annotator.name] = type(annotator)
                scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
                report = run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, annotators, cpus=2, host_context=host)
                rows = [r for r in _table_rows(sample, "virulence_families") if r["feature_id"] == "gpi_anchored_cell_wall"]
                results[host] = (rows, runs_of(report))
        finally:
            ANNOTATORS.clear()
            ANNOTATORS.update(saved)
        for host in ("animal", "both"):
            rows, runs = results[host]
            assert {r["locus_tag"] for r in rows} == {"TST_0001", "TST_0003"} and all(r["level_hint"] == "E3" for r in rows), host  # MKLP is two genes
            assert "funsuite (animal track)" not in runs and "funsuite (gpi_proxy rows)" not in runs
        for host in ("unknown", "plant"):
            rows, runs = results[host]
            assert rows == [], host
            assert runs["funsuite (animal track)"].status == "not_requested"
        assert results["plant"][1]["funsuite (animal track)"].reason == "host context is plant; the animal-track family set does not occur in this input"
        assert results["unknown"][1]["funsuite (animal track)"].reason.startswith("host context undeclared (")
        # the existing effect on the secretion class is unchanged: the proxy still makes a signal peptide with a lipid anchor sp_retained
        gene = secretion([sp(), lipid(), deeploc("G1", "Cell membrane")])
        assert (gene.secretion_class, gene.secretion_reasons, gene.gpi_proxy) == ("sp_retained", ["gpi_anchor_proxy"], "positive")

    def test_without_localization_in_the_run_the_entry_is_a_not_requested_part_not_an_absence(self, tmp_path):
        from test_annotation_runner import _write_tree
        from test_annotation_virulence_families import runs_of, stand_in

        saved = dict(ANNOTATORS)
        ANNOTATORS.clear()
        try:
            sample = _write_tree(tmp_path / "s")
            annotators: list[Annotator] = [stand_in("interproscan_ingest", {"MKLP": [domain("PF05730", 12, 88)]}), VirulenceFamilies()]
            for annotator in annotators:
                ANNOTATORS[annotator.name] = type(annotator)
            scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
            report = run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, annotators, cpus=2, host_context="animal")
        finally:
            ANNOTATORS.clear()
            ANNOTATORS.update(saved)
        part = runs_of(report)["funsuite (gpi_proxy rows)"]
        assert part.status == "not_requested" and part.reason == "localization did not finish in this BGC Annotate run, so its gpi_proxy rows were not read"

    def test_the_calibration_and_the_floor_are_in_the_cache_key(self, tmp_path, monkeypatch):
        from test_annotation_runner import _write_tree
        from test_annotation_virulence_families import stand_in

        saved = dict(ANNOTATORS)
        ANNOTATORS.clear()
        keys = []
        try:
            for context in (vt.GpiContext(CALIBRATION, 0.80), vt.GpiContext(CALIBRATION, 0.85), vt.GpiContext(None, 0.80)):
                monkeypatch.setattr("funsuite_bgc_np.bgc_annotate.virulence_families._gpi_context", lambda context=context: context)
                sample = _write_tree(tmp_path / f"k{len(keys)}")
                annotators: list[Annotator] = [
                    stand_in("interproscan_ingest", {"MKLP": [domain("PF05730", 12, 88)]}),
                    stand_in("localization", {"MKLP": [signalp_row(), LIPID, CYTOPLASM]}),
                    VirulenceFamilies(),
                ]
                for annotator in annotators:
                    ANNOTATORS[annotator.name] = type(annotator)
                scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
                report = run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, annotators, cpus=2, host_context="animal")
                keys.append(report.metadata["cache"]["virulence_families"]["cache_key"])
        finally:
            ANNOTATORS.clear()
            ANNOTATORS.update(saved)
        assert len(set(keys)) == 3

